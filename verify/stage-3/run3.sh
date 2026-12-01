#!/usr/bin/env bash
# run3.sh <commit>: clean clone, build stage-3, mock with the sample corpus (has epochs), run the stage-3 probes.
set -uo pipefail
COMMIT="${1:?commit}"
PFX="${PFX:-aud3}"; MP="${MP:-9391}"; SP="${SP:-9392}"
HERE="$(cd "$(dirname "$0")" && pwd)"
KIT=/mnt/c/sfb/sf-buildathon-2026/challenges/dossier
SCR=/mnt/c/sfb/band-work/scratch/auditor
RUN="$SCR/s3run-$(date +%H%M%S)"; mkdir -p "$RUN/corpus"
cp "$KIT"/web/corpus/sample/*.json "$RUN/corpus/"; rm -f "$RUN/corpus/key.json"
git clone -q "${REPO:-/mnt/c/sfb/band-work/dossier-atelier}" "$RUN/clone" && git -C "$RUN/clone" checkout -q "$COMMIT" || exit 2
docker network inspect $PFX-net >/dev/null 2>&1 || docker network create $PFX-net >/dev/null
docker rm -f $PFX-mock $PFX-svc >/dev/null 2>&1
timeout 600 docker build -q -t $PFX-mockweb "$KIT/web" >/dev/null
timeout 900 docker build -q -t $PFX-svc-img "$RUN/clone/stage-3" >/dev/null || exit 2
docker run -d --name $PFX-mock --network $PFX-net -e MOCK_ADMIN_TOKEN=local-admin -v "$RUN/corpus:/data/corpus:ro" -p $MP:8080 $PFX-mockweb >/dev/null
docker run -d --name $PFX-svc --network $PFX-net --cpus 2 --memory 3g -p $SP:$SP -e PORT=$SP \
  -e NIMBLE_API_KEY=local -e NIMBLE_BASE_URL=http://$PFX-mock:8080/nimble -e TAVILY_API_KEY=local -e TAVILY_BASE_URL=http://$PFX-mock:8080/tavily \
  -e KERNEL_API_KEY=local -e KERNEL_BASE_URL=http://$PFX-mock:8080/kernel -e BROWSERBASE_API_KEY=local -e BROWSERBASE_BASE_URL=http://$PFX-mock:8080/browserbase $PFX-svc-img >/dev/null
S=$(date +%s); until curl -sf localhost:$SP/health >/dev/null; do [ $(( $(date +%s) - S )) -lt 60 ] || { echo "not healthy"; exit 2; }; sleep 1; done
until curl -sf localhost:$MP/_mock/health >/dev/null; do sleep 1; done
cd "$HERE"
SVC=http://127.0.0.1:$SP MOCK=http://127.0.0.1:$MP MOCK_ADMIN_TOKEN=local-admin CORPUS="$RUN/corpus" STAGE=2 SVC_CONTAINER=$PFX-svc \
  PROBE_DOMAIN="${PROBE_DOMAIN:-halvorsen-robotics.test}" timeout 900 "$SCR/venv/bin/pytest" -q -p no:cacheprovider test_stage3_probes.py 2>&1 | tee "$RUN/pytest.txt"
RC=${PIPESTATUS[0]}
docker rm -f $PFX-mock $PFX-svc >/dev/null 2>&1
echo "RUN DIR $RUN RC $RC"; exit $RC
