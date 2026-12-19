#!/usr/bin/env python3
"""Generate one vertical video clip on Atlas Cloud, with a hard daily spending cap.

Usage:
  $SPACE_PY $SPACE_SCRIPTS/atlas_gen.py --prompt "..." --seconds 5 --out clip01.mp4 [--dry-run]
  $SPACE_PY $SPACE_SCRIPTS/atlas_gen.py --spend          # show today's spend and the cap

Env:
  ATLAS_API_KEY            required (set in hPanel, never in chat or GitHub)
  ATLAS_VIDEO_MODEL        default bytedance/seedance-v1-pro-t2v-720p
  ATLAS_USD_PER_SECOND     price used for the cap, default 0.05 (check the model page; set a bit high)
  ATLAS_DAILY_USD          daily cap in USD, default 3
  SPACE_SHARED             default /opt/data/space-shared (the ledger lives here)

The cap is checked BEFORE a job is sent, using the estimate. A failed job still counts its estimate,
because Atlas may bill it; that keeps the cap on the safe side.
"""
import argparse, datetime, fcntl, json, os, sys, time, urllib.request, urllib.error

API = "https://api.atlascloud.ai/api/v1/model"
SHARED = os.environ.get("SPACE_SHARED", "/opt/data/space-shared")
LEDGER = os.path.join(SHARED, "atlas-spend.json")
MODEL = os.environ.get("ATLAS_VIDEO_MODEL", "bytedance/seedance-v1-pro-t2v-720p")
PRICE = float(os.environ.get("ATLAS_USD_PER_SECOND", "0.05"))
CAP = float(os.environ.get("ATLAS_DAILY_USD", "3"))


def today():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d")


def ledger_update(add=0.0, note=""):
    os.makedirs(SHARED, exist_ok=True)
    with open(LEDGER, "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        try:
            data = json.loads(f.read() or "{}")
        except ValueError:
            data = {}
        day = data.setdefault(today(), {"usd": 0.0, "jobs": []})
        if add:
            day["usd"] = round(day["usd"] + add, 4)
            day["jobs"].append({"usd": add, "note": note[:80], "at": time.strftime("%H:%M:%S")})
            for k in sorted(data)[:-30]:
                data.pop(k)
            f.seek(0); f.truncate(); f.write(json.dumps(data, indent=1))
        return day["usd"]


def call(method, url, key, body=None):
    req = urllib.request.Request(url, method=method, headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        sys.exit(f"Atlas HTTP {e.code}: {e.read()[:400].decode(errors='replace')}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt")
    ap.add_argument("--seconds", type=int, default=5)
    ap.add_argument("--out")
    ap.add_argument("--seed", type=int, default=-1)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--spend", action="store_true")
    a = ap.parse_args()

    spent = ledger_update()
    if a.spend:
        print(json.dumps({"date": today(), "spent_usd": spent, "cap_usd": CAP, "model": MODEL,
                          "usd_per_second": PRICE}))
        return
    if not (a.prompt and a.out):
        sys.exit("--prompt and --out are required")
    secs = max(2, min(12, a.seconds))
    est = round(secs * PRICE, 4)
    if spent + est > CAP:
        sys.exit(f"BUDGET: today's Atlas spend would be ${spent + est:.2f} (cap ${CAP:.2f}). "
                 "Stop and tell the director; do not retry.")
    if a.dry_run:
        print(json.dumps({"would_spend_usd": est, "spent_today": spent, "cap": CAP, "model": MODEL}))
        return
    key = os.environ.get("ATLAS_API_KEY")
    if not key:
        sys.exit("ATLAS_API_KEY is not set yet. Tell the director: Ky must add it in hPanel.")

    body = {"model": MODEL, "prompt": a.prompt[:2000], "aspect_ratio": "9:16",
            "duration": secs, "seed": a.seed}
    ledger_update(est, a.out)  # count it before sending, so the cap can't be overshot
    job = call("POST", f"{API}/generateVideo", key, body)
    pid = (job.get("data") or {}).get("id")
    if not pid:
        sys.exit(f"Atlas did not return a job id: {str(job)[:300]}")

    t0 = time.time()
    while time.time() - t0 < 900:
        time.sleep(6)
        d = call("GET", f"{API}/prediction/{pid}", key).get("data") or {}
        st = (d.get("status") or "").lower()
        if st in ("completed", "succeeded", "success"):
            outs = d.get("outputs") or d.get("output") or []
            url = outs[0] if isinstance(outs, list) and outs else outs
            if not url:
                sys.exit(f"Atlas finished but gave no output: {str(d)[:300]}")
            urllib.request.urlretrieve(url, a.out)
            print(json.dumps({"out": a.out, "seconds": secs, "usd_estimate": est,
                              "spent_today": ledger_update(), "prediction_id": pid}))
            return
        if st in ("failed", "error", "canceled", "cancelled"):
            sys.exit(f"Atlas job failed: {d.get('error') or str(d)[:300]}")
    sys.exit(f"Atlas job {pid} still running after 15 min; check it later, do not resubmit.")


if __name__ == "__main__":
    main()
