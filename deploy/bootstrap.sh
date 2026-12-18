#!/bin/sh
# Downloads the latest kit from GitHub into the volume, then hands over to start.sh.
# Used as the container command by deploy/docker-compose.yml (Hostinger Docker Manager cannot build images).
set -eu
H="${HERMES_HOME:-/opt/data}"
REPO="${KIT_REPO:-kytham04-debug/space-hermes}"
BRANCH="${KIT_BRANCH:-main}"
python3 - "$H" "$REPO" "$BRANCH" <<'PY'
import io, os, shutil, sys, tarfile, urllib.request
home, repo, branch = sys.argv[1:4]
url = f"https://codeload.github.com/{repo}/tar.gz/refs/heads/{branch}"
data = urllib.request.urlopen(url, timeout=60).read()
dest, tmp = os.path.join(home, "space-kit"), os.path.join(home, ".space-kit.new")
shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
with tarfile.open(fileobj=io.BytesIO(data)) as t:
    for m in t.getmembers():
        parts = m.name.split("/", 1)
        if len(parts) < 2 or not parts[1] or m.issym() or m.islnk() or ".." in parts[1].split("/"):
            continue
        m.name = parts[1]
        t.extract(m, tmp)
shutil.rmtree(dest, ignore_errors=True); os.replace(tmp, dest)
print(f"[space] kit downloaded from {repo}@{branch}")
PY
exec sh "$H/space-kit/deploy/start.sh"
