#!/usr/bin/env bash
set -Eeuo pipefail
REF=317ce63501d779e19a78ff3ad3b75323de54ac57
REPO=hmodydfp-lab/artcraft-web
BASE=/opt/craft
SITE=$BASE/releases/48664795932/site/craft-ai
CFG=$BASE/config/Caddyfile
IMAGE=craft-native:server-1
mountpoint -q "$BASE"
test -f "$SITE/native-runner.mjs"
test -f "$CFG"
sudo docker network inspect craft-network >/dev/null
sudo docker inspect craft-web craft-office craft-https >/dev/null
if sudo docker inspect craft-native >/dev/null 2>&1; then
    echo "craft-native already exists; refusing to replace it automatically"
    exit 1
fi
awk '/MemAvailable:/{if($2<3145728)exit 1; found=1} END{if(!found)exit 1}' /proc/meminfo || { echo "Less than 3 GiB available; deployment stopped to protect Salis"; exit 1; }
docker_root=$(sudo docker info --format '{{.DockerRootDir}}')
avail=$(df -Pk "$docker_root" | awk 'END{print $4}')
test "$avail" -ge 5242880 || { echo "Need 5 GiB free in Docker storage"; exit 1; }

work=$(mktemp -d "$BASE/config/.native-build.XXXXXX")
backup=$(mktemp -d "$BASE/config/native-backup.XXXXXX")
started=0
changed=0
rollback() {
    rc=$?
    if [ "$rc" -ne 0 ]; then
        echo "DEPLOYMENT FAILED; reverting Craft changes"
        if [ "$changed" = 1 ]; then
            for f in app.js index.html sw.js; do
                cp "$backup/$f" "$SITE/$f" || true
            done
            cat "$backup/Caddyfile" > "$CFG" || true
            sudo docker exec craft-https caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile || true
        fi
        if [ "$started" = 1 ]; then sudo docker rm -f craft-native || true; fi
    fi
    rm -rf "$work"
}
trap rollback EXIT
fetch() {
    gh api -H 'Accept: application/vnd.github.raw+json' "repos/$REPO/contents/$1?ref=$REF" > "$2"
    test -s "$2"
}
mkdir "$work/build" "$work/client"
fetch server-native/worker.py "$work/build/worker.py"
fetch server-native/Dockerfile "$work/build/Dockerfile"
for f in app.js index.html sw.js; do
    fetch "craft-ai/$f" "$work/client/$f"
    cp "$SITE/$f" "$backup/$f"
done
cp "$CFG" "$backup/Caddyfile"
grep -q 'runServerNative' "$work/client/app.js"
grep -q 'server-1' "$work/client/index.html"
grep -q 'application/javascript' <(curl -fsSI http://127.0.0.1:8090/craft-ai/native-runner.mjs)
sudo docker build -t "$IMAGE" "$work/build"
limits=(--network craft-network --init --memory=2g --memory-swap=2g --cpus=1 --pids-limit=256 --shm-size=512m --cap-drop=ALL --security-opt=no-new-privileges)
sudo docker run --rm "${limits[@]}" "$IMAGE" --self-test
sudo docker run -d --name craft-native --restart unless-stopped "${limits[@]}" "$IMAGE"
started=1
# Wait for the new HTTP worker to bind its internal port. No public port is published.
for i in $(seq 1 15); do
    if sudo docker exec craft-native python -c "import socket;socket.create_connection(('127.0.0.1',8765),2).close()" 2>/dev/null; then break; fi
    sleep 1
done
sudo docker exec craft-native python -c "import socket;socket.create_connection(('127.0.0.1',8765),2).close()"
python3 - "$backup/Caddyfile" "$work/Caddyfile" <<'PY'
import sys
from pathlib import Path
s=Path(sys.argv[1]).read_text()
old='reverse_proxy craft-web:80'
assert s.count(old)==1 and '/craft-native/execute' not in s, 'Unexpected Caddyfile; no edits applied'
s=s.replace(old, 'handle /craft-native/execute {\n        reverse_proxy craft-native:8765\n    }\n    handle {\n        reverse_proxy craft-web:80\n    }')
Path(sys.argv[2]).write_text(s)
PY
changed=1
cat "$work/Caddyfile" > "$CFG"
sudo docker exec craft-https caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
sudo docker exec craft-https caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
status=$(curl -sS --max-time 20 --resolve mazaji.duckdns.org:443:127.0.0.1 -o /dev/null -w '%{http_code}' -X POST \
  -H 'Origin: https://mazaji.duckdns.org' -H 'Content-Type: application/json' -d '{}' \
  https://mazaji.duckdns.org/craft-native/execute)
test "$status" = 401
for f in app.js index.html sw.js; do
    install -m 644 "$work/client/$f" "$SITE/$f"
done
curl -fsS --resolve mazaji.duckdns.org:443:127.0.0.1 'https://mazaji.duckdns.org/craft-ai/app.js?v=server-1' > "$work/served.js"
cmp "$work/client/app.js" "$work/served.js"
echo "CRAFT SERVER NATIVE ENABLED; WordCraft smoke test PASS; unauthorized request rejected"
echo "Backup: $backup"
