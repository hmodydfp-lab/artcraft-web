#!/usr/bin/env bash
set -Eeuo pipefail
REF=6f6695488740431f7fc814315e9f112081653d9f
PHOTO_RUN=48709408086
REPO=hmodydfp-lab/artcraft-web
BASE=/opt/craft
SITE=$BASE/releases/48664795932/site/craft-ai
IMAGE=craft-native:server-2
mountpoint -q "$BASE"
sudo docker inspect craft-native craft-web craft-office craft-https >/dev/null
sudo docker network inspect craft-network >/dev/null
test "$(sudo docker inspect -f '{{.State.Running}}' craft-native)" = true
test -d "$SITE/engines/photocraft"
# The artifact must come from the pinned original-engine rebuild and pass its smoke test.
gh run watch "$PHOTO_RUN" --repo "$REPO" --exit-status --interval 30
test "$(gh run view "$PHOTO_RUN" --repo "$REPO" --json headSha,conclusion --jq '.headSha + " " + .conclusion')" = "$REF success"
awk '/MemAvailable:/{if($2<3145728)exit 1; found=1} END{if(!found)exit 1}' /proc/meminfo || { echo "Less than 3 GiB available; stopped to protect Salis"; exit 1; }
docker_root=$(sudo docker info --format '{{.DockerRootDir}}')
test "$(df -Pk "$docker_root" | awk 'END{print $4}')" -ge 2097152 || { echo "Need 2 GiB free in Docker storage"; exit 1; }

work=$(mktemp -d "$BASE/config/.large-build.XXXXXX")
backup=$(mktemp -d "$BASE/config/large-backup.XXXXXX")
old=craft-native-before-large-$(date +%s)
files=(app.js index.html sw.js native-runner.mjs photo-worker.js)
changed=0
stopped=0
renamed=0
new_started=0
cleanup(){
    rc=$?
    if [ "$rc" -ne 0 ]; then
        echo "UPDATE FAILED; restoring previous Craft version"
        if [ "$new_started" = 1 ]; then sudo docker rm -f craft-native || true; fi
        if [ "$changed" = 1 ]; then
            for f in "${files[@]}"; do cp "$backup/$f" "$SITE/$f" || true; done
            for f in craft_photo_browser.js craft_photo_browser_bg.wasm craft_photo_browser.d.ts craft_photo_browser_bg.wasm.d.ts; do
                cp "$backup/photocraft/$f" "$SITE/engines/photocraft/$f" || true
            done
        fi
        if [ "$renamed" = 1 ]; then sudo docker rename "$old" craft-native || true; fi
        if [ "$stopped" = 1 ]; then sudo docker start craft-native || true; fi
        sudo docker exec craft-https caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile || true
    fi
    rm -rf "$work"
}
trap cleanup EXIT
fetch(){
    gh api -H 'Accept: application/vnd.github.raw+json' "repos/$REPO/contents/$1?ref=$REF" > "$2"
    test -s "$2"
}
mkdir "$work/build" "$work/client" "$work/photo" "$backup/photocraft"
gh run download "$PHOTO_RUN" --repo "$REPO" --name photocraft-browser-verified --dir "$work/photo"
for f in craft_photo_browser.js craft_photo_browser_bg.wasm craft_photo_browser.d.ts craft_photo_browser_bg.wasm.d.ts; do
    test -s "$work/photo/$f"
    cp "$SITE/engines/photocraft/$f" "$backup/photocraft/$f"
done
file "$work/photo/craft_photo_browser_bg.wasm" | grep -q WebAssembly
for f in worker.py Dockerfile; do fetch "server-native/$f" "$work/build/$f"; done
fetch server-native/test-large.py "$work/test-large.py"
for f in "${files[@]}"; do fetch "craft-ai/$f" "$work/client/$f"; cp "$SITE/$f" "$backup/$f"; done
grep -q '100:6' "$work/client/app.js"
grep -q 'server-2' "$work/client/index.html"
sudo docker build -t "$IMAGE" "$work/build"
limits=(--network craft-network --init --memory=2g --memory-swap=2g --cpus=1 --pids-limit=256 --shm-size=512m --cap-drop=ALL --security-opt=no-new-privileges)
# Keep the working image and rollback files until the replacement passes.
sudo docker stop craft-native
stopped=1
changed=1
for f in native-runner.mjs photo-worker.js; do install -m 644 "$work/client/$f" "$SITE/$f"; done
for f in craft_photo_browser.js craft_photo_browser_bg.wasm craft_photo_browser.d.ts craft_photo_browser_bg.wasm.d.ts; do
    install -m 644 "$work/photo/$f" "$SITE/engines/photocraft/$f"
done
sudo docker run --rm "${limits[@]}" "$IMAGE" --self-test
sudo docker run --rm -i "${limits[@]}" --entrypoint python "$IMAGE" -u - < "$work/test-large.py"
sudo docker rename craft-native "$old"
renamed=1
sudo docker run -d --name craft-native --restart unless-stopped "${limits[@]}" "$IMAGE"
new_started=1
for i in $(seq 1 15); do
    if sudo docker exec craft-native python -c "import socket;socket.create_connection(('127.0.0.1',8765),2).close()" 2>/dev/null; then break; fi
    sleep 1
done
sudo docker exec craft-native python -c "import socket;socket.create_connection(('127.0.0.1',8765),2).close()"
sudo docker exec craft-https caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
status=$(curl -sS --max-time 20 --resolve mazaji.duckdns.org:443:127.0.0.1 -o /dev/null -w '%{http_code}' -X POST \
  -H 'Origin: https://mazaji.duckdns.org' -H 'Content-Type: application/json' -d '{}' \
  https://mazaji.duckdns.org/craft-native/execute)
test "$status" = 401
for f in app.js index.html sw.js; do install -m 644 "$work/client/$f" "$SITE/$f"; done
curl -fsS --resolve mazaji.duckdns.org:443:127.0.0.1 'https://mazaji.duckdns.org/craft-ai/app.js?v=server-2' > "$work/served.js"
cmp "$work/client/app.js" "$work/served.js"
echo "CRAFT LARGE FILE UPDATE PASS; 100 MiB upload limit configured; HEIC tests passed"
echo "Previous stopped container: $old; backup: $backup"
