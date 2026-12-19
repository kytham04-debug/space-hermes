#!/usr/bin/env python3
"""Space Studio: a read-only monitoring dashboard for the @galaxy.whatif Hermes team.

Reads (never writes) the Hermes Kanban SQLite board, the director's cron jobs and the
shared calendar, and serves one page plus a JSON API. Standard library only.

Env:
  STUDIO_PORT                              default 8090
  HERMES_HOME                              default /opt/data
  HERMES_DASHBOARD_BASIC_AUTH_USERNAME     required (login)
  HERMES_DASHBOARD_BASIC_AUTH_PASSWORD     required (login)
"""
import base64
import hmac
import json
import re
import os
import sqlite3
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOME = Path(os.environ.get("HERMES_HOME", "/opt/data"))
DB = Path(os.environ.get("STUDIO_DB", HOME / "kanban.db"))
SHARED = Path(os.environ.get("STUDIO_SHARED", HOME / "space-shared"))
PROFILES_DIR = Path(os.environ.get("STUDIO_PROFILES", HOME / "profiles"))
PORT = int(os.environ.get("STUDIO_PORT", "8090"))
USER = os.environ.get("HERMES_DASHBOARD_BASIC_AUTH_USERNAME", "")
PASS = os.environ.get("HERMES_DASHBOARD_BASIC_AUTH_PASSWORD", "")
STATIC = Path(__file__).with_name("index.html")

AGENTS = [
    {"id": "space-director", "name": "Director", "role": "Plans the week, runs the veto window"},
    {"id": "space-writer", "name": "Writer", "role": "Hooks, sourced scripts, captions"},
    {"id": "space-factcheck", "name": "Fact-check", "role": "Checks every claim against sources"},
    {"id": "space-creative", "name": "Creative", "role": "Shot list and video clips"},
    {"id": "space-editor", "name": "Editor", "role": "Voiceover, captions, final cut"},
    {"id": "space-qc", "name": "QC", "role": "Reviews everything before it reaches Ky"},
    {"id": "space-publisher", "name": "Publisher", "role": "Schedules released Reels in Buffer"},
]
TEXT_CAP = 20000
MEDIA_DIR = SHARED / "media"
MEDIA_TOKEN_FILE = HOME / ".media-token"
MEDIA_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.(mp4|jpg|png)$")
MEDIA_TYPES = {"mp4": "video/mp4", "jpg": "image/jpeg", "png": "image/png"}


def _media_token():
    try:
        return MEDIA_TOKEN_FILE.read_text().strip()
    except OSError:
        return ""


def _cap(s):
    if s is None:
        return None
    s = str(s)
    return s if len(s) <= TEXT_CAP else s[:TEXT_CAP] + "\n…(truncated)"


def _connect():
    if not DB.exists():
        return None
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    con.row_factory = sqlite3.Row
    return con


def _rows(con, sql, args=()):
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    except sqlite3.Error:
        return []


def _stage(t, comments):
    """Map a card to a pipeline stage the way the space-workflow skill defines it."""
    title = (t.get("title") or "").lower()
    st = t.get("status") or ""
    who = t.get("assignee") or ""
    if st == "archived":
        return "archived"
    if st in ("blocked", "triage"):
        return "needs_you"
    if title.startswith("[publish]"):
        return "scheduled" if st == "done" else "publishing"
    if st == "done":
        return "released"
    if st == "review":
        return "veto_window" if any("sent to ky" in (c.get("body") or "").lower() for c in comments) else "review"
    if who == "space-qc":
        return "qc"
    if who in ("space-creative", "space-editor"):
        return "video"
    if who == "space-factcheck":
        return "factcheck"
    if who == "space-writer":
        return "writing"
    return "planned"


def snapshot():
    now = int(time.time())
    out = {"generated_at": now, "agents": AGENTS, "tasks": [], "runs": [], "cron": [],
           "calendar": None, "board_ok": False}
    con = _connect()
    if con is not None:
        with con:
            tasks = _rows(con, "SELECT id,title,body,assignee,status,priority,created_by,created_at,"
                               "started_at,completed_at,result,consecutive_failures,last_failure_error,"
                               "block_kind,last_heartbeat_at,current_run_id FROM tasks "
                               "WHERE status != 'archived' OR completed_at > ? ORDER BY created_at DESC LIMIT 300",
                          (now - 14 * 86400,))
            ids = [t["id"] for t in tasks]
            comments, events, runs, links = {}, {}, [], []
            if ids:
                q = ",".join("?" * len(ids))
                for c in _rows(con, f"SELECT task_id,author,body,created_at FROM task_comments WHERE task_id IN ({q}) ORDER BY created_at", ids):
                    c["body"] = _cap(c["body"])
                    comments.setdefault(c["task_id"], []).append(c)
                for e in _rows(con, f"SELECT task_id,kind,payload,created_at FROM task_events WHERE task_id IN ({q}) ORDER BY created_at", ids):
                    e["payload"] = _cap(e["payload"])
                    events.setdefault(e["task_id"], []).append(e)
                runs = _rows(con, f"SELECT id,task_id,profile,status,started_at,ended_at,outcome,summary,error FROM task_runs WHERE task_id IN ({q}) ORDER BY started_at DESC", ids)
                links = _rows(con, f"SELECT parent_id,child_id FROM task_links WHERE child_id IN ({q})", ids)
            parents = {}
            for l in links:
                parents.setdefault(l["child_id"], []).append(l["parent_id"])
            for t in tasks:
                cs = comments.get(t["id"], [])
                t["body"] = _cap(t["body"])
                t["result"] = _cap(t["result"])
                t["comments"] = cs
                t["events"] = events.get(t["id"], [])[-60:]
                t["parents"] = parents.get(t["id"], [])
                t["stage"] = _stage(t, cs)
            for r in runs:
                r["summary"] = _cap(r["summary"])
                r["error"] = _cap(r["error"])
            out.update(tasks=tasks, runs=runs[:200], board_ok=True)
        con.close()
    jobs_file = PROFILES_DIR / "space-director" / "cron" / "jobs.json"
    try:
        data = json.loads(jobs_file.read_text())
        jobs = data.get("jobs", data) if isinstance(data, dict) else data
        for j in jobs if isinstance(jobs, list) else []:
            out["cron"].append({k: j.get(k) for k in ("id", "name", "schedule_display", "next_run_at",
                                                     "last_run_at", "last_status", "last_error",
                                                     "enabled", "state", "paused")})
            sched = j.get("schedule")
            if not out["cron"][-1].get("schedule_display") and isinstance(sched, dict):
                out["cron"][-1]["schedule_display"] = sched.get("expr") or sched.get("display")
            elif not out["cron"][-1].get("schedule_display") and isinstance(sched, str):
                out["cron"][-1]["schedule_display"] = sched
            if out["cron"][-1].get("last_error"):
                out["cron"][-1]["last_error"] = _cap(out["cron"][-1]["last_error"])[:500]
    except (OSError, ValueError):
        pass
    try:
        out["calendar"] = _cap((SHARED / "calendar.md").read_text())
    except OSError:
        pass
    return out


MOCK = os.environ.get("STUDIO_MOCK") == "1"


def chat_with_director(message, confirmed):
    """Send one message to space-director and return (reply, http_status)."""
    if MOCK:
        m = message.lower()
        if m.startswith("status"):
            return ("Status (sample):\n- Board: 5 cards in progress\n- Needs you: 2\n- Buffer: 1 Reel scheduled tonight 20:00", 200)
        if m.startswith(("approve", "veto", "changes", "skip", "move", "pause", "resume", "ok plan")):
            return (f"Done (sample): {message}. I've noted it on the card and told the team.", 200)
        return ("Sample reply: on the live server this is the director answering, same as on Telegram.", 200)
    import threading, urllib.request, urllib.error
    if not CHAT_LOCK.acquire(timeout=5):
        return ("The director is still answering your last message. Try again in a moment.", 429)
    try:
        key = _api_key()
        if not key:
            return ("Chat isn't connected yet (no director API key). Restart the server once.", 503)
        prefix = "[Space Studio · Ky" + (" · confirmed]" if confirmed else "]")
        body = json.dumps({"model": "hermes-agent", "stream": False,
                           "messages": [{"role": "user", "content": f"{prefix} {message}"}]}).encode()
        req = urllib.request.Request(API_URL, data=body, method="POST", headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {key}",
            "X-Hermes-Session-Id": CHAT_SESSION})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                data = json.loads(r.read())
            reply = (data.get("choices") or [{}])[0].get("message", {}).get("content") or "(no reply)"
        except urllib.error.HTTPError as e:
            return (f"Director API error {e.code}. Check the server logs.", 502)
        except (urllib.error.URLError, TimeoutError, ValueError):
            return ("Can't reach the director right now. Telegram still works.", 502)
        mirror_to_telegram(message, reply, confirmed)
        return (_cap(reply), 200)
    finally:
        CHAT_LOCK.release()


import threading
CHAT_LOCK = threading.Lock()
API_URL = os.environ.get("STUDIO_DIRECTOR_API", "http://127.0.0.1:8643/v1/chat/completions")
CHAT_SESSION = os.environ.get("STUDIO_CHAT_SESSION", "space-studio-chat")


def _api_key():
    try:
        return (HOME / ".studio-api-key").read_text().strip()
    except OSError:
        return os.environ.get("API_SERVER_KEY", "")


def mirror_to_telegram(message, reply, confirmed):
    """Copy dashboard chat to Ky's Telegram so there is always a record there."""
    import urllib.request
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat = (os.environ.get("TELEGRAM_HOME_CHANNEL") or os.environ.get("TELEGRAM_ALLOWED_USERS", "")).split(",")[0].strip()
    if not (token and chat):
        return
    text = f"🖥 Dashboard chat{' (confirmed)' if confirmed else ''}\nYou: {message}\n\nDirector: {reply}"[:3900]
    try:
        urllib.request.urlopen(urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=json.dumps({"chat_id": chat, "text": text, "disable_notification": True}).encode(),
            headers={"Content-Type": "application/json"}), timeout=15).read()
    except Exception:
        pass

class Handler(BaseHTTPRequestHandler):
    server_version = "SpaceStudio/1.0"

    def log_message(self, fmt, *args):  # keep container logs quiet
        pass

    def _authed(self):
        h = self.headers.get("Authorization", "")
        if not (USER and PASS and h.startswith("Basic ")):
            return False
        try:
            u, _, p = base64.b64decode(h[6:]).decode("utf-8").partition(":")
        except (ValueError, UnicodeDecodeError):
            return False
        ok_u = hmac.compare_digest(u.encode(), USER.encode())
        ok_p = hmac.compare_digest(p.encode(), PASS.encode())
        return ok_u and ok_p

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _media(self, path):
        """/media/<token>/<file>: finished Reels for Buffer and Ky. No login, but the 64-hex token is required."""
        parts = path.split("/")
        tok = _media_token()
        if len(parts) != 4 or not tok or not hmac.compare_digest(parts[2].encode(), tok.encode()):
            return self._send(404, b"not found", "text/plain")
        name = parts[3]
        f = MEDIA_DIR / name
        if not MEDIA_NAME.match(name) or not f.is_file():
            return self._send(404, b"not found", "text/plain")
        size = f.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", MEDIA_TYPES[name.rsplit(".", 1)[1]])
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "private, max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Robots-Tag", "noindex")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(f, "rb") as fh:
            while True:
                b = fh.read(1 << 16)
                if not b:
                    break
                self.wfile.write(b)

    def do_HEAD(self):
        path = self.path.split("?", 1)[0]
        if path.startswith("/media/"):
            return self._media(path)
        self._send(405, b"", "text/plain")

    def do_GET(self):
        if self.path == "/healthz":
            return self._send(200, b"ok", "text/plain")
        if self.path.startswith("/media/"):
            return self._media(self.path.split("?", 1)[0])
        if not self._authed():
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="Space Studio", charset="UTF-8"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            return self._send(200, STATIC.read_bytes(), "text/html; charset=utf-8")
        if path == "/api/state":
            return self._send(200, json.dumps(snapshot()).encode(), "application/json")
        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        if not self._authed():
            return self._send(401, b"", "text/plain")
        if self.path.split("?", 1)[0] != "/api/chat":
            return self._send(405, b"not allowed", "text/plain")
        # CSRF guard: browsers can't send this custom header cross-site without a CORS preflight we never allow.
        if self.headers.get("X-Studio") != "1" or "application/json" not in self.headers.get("Content-Type", ""):
            return self._send(403, b'{"error":"forbidden"}', "application/json")
        try:
            n = min(int(self.headers.get("Content-Length", "0")), 8000)
            req = json.loads(self.rfile.read(n) or b"{}")
            msg = str(req.get("message", "")).strip()[:4000]
        except (ValueError, TypeError):
            return self._send(400, b'{"error":"bad request"}', "application/json")
        if not msg:
            return self._send(400, b'{"error":"empty message"}', "application/json")
        reply, code = chat_with_director(msg, bool(req.get("confirmed")))
        self._send(code, json.dumps({"reply": reply} if code == 200 else {"error": reply}).encode(), "application/json")

    def do_PUT(self):
        self._send(405, b"read-only", "text/plain")

    do_DELETE = do_PATCH = do_PUT


def main():
    if not (USER and PASS):
        print("[studio] HERMES_DASHBOARD_BASIC_AUTH_USERNAME/PASSWORD not set; dashboard stays off", file=sys.stderr)
        while True:
            time.sleep(3600)
    print(f"[studio] Space Studio listening on :{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
