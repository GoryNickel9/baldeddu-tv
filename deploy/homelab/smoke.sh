#!/usr/bin/env bash
# Test the pair on an isolated Docker network. No production data or exposed ports.
set -euo pipefail
server=$1
web=$2
revision=$3
version=$4
net="th-check-${BASHPID}"
cleanup() {
  docker rm -fv "$net-web" "$net-api" >/dev/null 2>&1 || true
  docker network rm "$net" >/dev/null 2>&1 || true
}
docker network create --internal "$net" >/dev/null
trap cleanup EXIT
for img in "$server" "$web"; do
  test "$(docker image inspect -f '{{.Architecture}}' "$img")" = arm64
  test "$(docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$img")" = "$revision"
done
docker run -d --name "$net-api" --network "$net" --network-alias server -e HT_WARP=0 -e HT_AUTH=none -e TUBEHAUS_AUTH=none "$server" >/dev/null
docker run -d --name "$net-web" --network "$net" -e TUBEHAUS_SERVER=server:3010 -e TUBEHAUS_AUTH=none "$web" >/dev/null
for i in {1..45}; do
  if docker exec "$net-web" wget -qO- http://127.0.0.1:8080/api/p/health >/dev/null; then break; fi
  sleep 1
done
docker exec "$net-api" python3 -c 'import json,sys,urllib.request; h=json.load(urllib.request.urlopen("http://127.0.0.1:3010/api/p/health",timeout=8)); assert h["version"]==sys.argv[1] and h["name"]=="Baldeddu TV" and h["brand_version"]=="1.0.0"' "$version"
docker exec "$net-web" wget -qO- http://127.0.0.1:8080/api/p/health >/dev/null
test "$(docker exec "$net-web" wget -qO- http://127.0.0.1:8080/y/homelab-revision.txt)" = "$revision"
test "$(docker exec "$net-api" cat /app/homelab-revision)" = "$revision"
app_version=$(sed -n 's/^app\.version=//p' gradle.properties | tr -d '\r')
docker exec "$net-web" wget -qO- "http://127.0.0.1:8080/y/th-${revision:0:20}/app-version.js" | grep -Fx "export const APP_VERSION = \"$app_version\";"
for asset in i18n main watch sponsor-report core player playback-metrics performance stats-events buffer pages shorts-preload personal home-mix takeout-history audio-choice; do
  docker exec "$net-web" wget -qO- "http://127.0.0.1:8080/y/th-${revision:0:20}/$asset.js" >/dev/null
done
docker exec "$net-web" wget -qO- http://127.0.0.1:8080/y/manifest.webmanifest | grep -F '"name": "Baldeddu TV"'
echo "ARM64 server, web, health, versioned imports and matching revisions passed"
