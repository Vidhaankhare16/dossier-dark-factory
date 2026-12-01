#!/usr/bin/env bash
# Builder self-check: build image, start mock web + service with timeouts, run smoke tests.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
KIT="${KIT:-/mnt/c/sfb/sf-buildathon-2026/challenges/dossier/web}"
NET=artisan-net; WEB=artisan-web; SVC=artisan-svc; PORT=${PORT:-9231}
cleanup() { docker rm -f "$SVC" "$WEB" >/dev/null 2>&1; docker network rm "$NET" >/dev/null 2>&1; }
cleanup
python3 -B "$HERE/tests/test_support.py" || exit 1
timeout 600 docker build -q -t artisan-dossier-s3 "$HERE" >/dev/null || { echo "build failed"; exit 1; }
timeout 300 docker build -q -t artisan-mockweb "$KIT" >/dev/null || { echo "mock build failed"; exit 1; }
docker network create "$NET" >/dev/null
docker run -d --rm --name "$WEB" --network "$NET" -e MOCK_ADMIN_TOKEN=local \
  -v "$KIT/corpus/sample:/data/corpus:ro" artisan-mockweb >/dev/null
docker run -d --rm --name "$SVC" --network "$NET" -p "$PORT:8080" --cpus 2 --memory 3g \
  -e PORT=8080 -e NIMBLE_API_KEY=local -e NIMBLE_BASE_URL=http://$WEB:8080/nimble \
  artisan-dossier-s3 >/dev/null
for i in $(seq 1 60); do curl -sf "http://localhost:$PORT/health" >/dev/null && break; sleep 1; done
echo "healthy after ${i}s"
timeout 120 python3 "$HERE/tests/smoke.py" "http://localhost:$PORT"; rc=$?
[ $rc -ne 0 ] && docker logs "$SVC" 2>&1 | tail -30
cleanup
exit $rc
