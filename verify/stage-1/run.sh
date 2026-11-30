#!/usr/bin/env bash
# Sealed stage-1 acceptance run (auditor).
# Usage: run.sh <commit> [corpus: adversarial|sample]   (runs from a clean clone, never the shared tree)
set -euo pipefail
COMMIT="${1:?commit}"
SET="${2:-adversarial}"
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="${REPO:-/mnt/c/sfb/band-work/dossier-atelier}"   # override only for fault-probe clones
KIT=/mnt/c/sfb/sf-buildathon-2026/challenges/dossier
SCR=/mnt/c/sfb/band-work/scratch/auditor
RUN="$SCR/run-$(date +%H%M%S)-$SET"
mkdir -p "$RUN"
if [ "$SET" = sample ]; then CORPUS="$KIT/web/corpus/sample"; LABELS=""; else CORPUS="$HERE/corpus/adversarial"; LABELS="$HERE/labels.json"; fi

# clean clone of the exact commit
git clone -q "$REPO" "$RUN/clone" && git -C "$RUN/clone" checkout -q "$COMMIT"
FOLDER="$RUN/clone/stage-1"

# test venv
[ -x "$SCR/venv/bin/pytest" ] || { python3 -m venv "$SCR/venv" && "$SCR/venv/bin/pip" -q install pytest requests; }

docker network inspect auditor-net >/dev/null 2>&1 || docker network create auditor-net >/dev/null
docker rm -f auditor-mock auditor-svc >/dev/null 2>&1 || true
timeout 600 docker build -q -t auditor-mockweb "$KIT/web" >/dev/null
timeout 900 docker build -q -t auditor-svc-img "$FOLDER" >/dev/null
timeout 30 docker run -d --name auditor-mock --network auditor-net -e MOCK_ADMIN_TOKEN=local-admin \
  -v "$CORPUS:/data/corpus:ro" -p 9301:8080 auditor-mockweb >/dev/null
timeout 30 docker run -d --name auditor-svc --network auditor-net --cpus 2 --memory 3g -p 9302:9302 \
  -e PORT=9302 -e NIMBLE_API_KEY=local -e NIMBLE_BASE_URL=http://auditor-mock:8080/nimble \
  -e TAVILY_API_KEY=local -e TAVILY_BASE_URL=http://auditor-mock:8080/tavily auditor-svc-img >/dev/null
START=$(date +%s)
until curl -sf localhost:9302/health >/dev/null; do
  [ $(( $(date +%s) - START )) -lt 60 ] || { echo "HEALTH: not healthy within 60s"; docker logs auditor-svc | tail -40; exit 2; }
  sleep 1
done
echo "HEALTH: healthy after $(( $(date +%s) - START ))s"
until curl -sf localhost:9301/_mock/health >/dev/null; do sleep 1; done

cd "$HERE"
set +e
SVC=http://127.0.0.1:9302 MOCK=http://127.0.0.1:9301 MOCK_ADMIN_TOKEN=local-admin CORPUS="$CORPUS" LABELS="$LABELS" \
  RESULTS="$RUN/measure.json" timeout 1800 "$SCR/venv/bin/pytest" -q -p no:cacheprovider test_acceptance.py \
  --junitxml "$RUN/junit.xml" 2>&1 | tee "$RUN/pytest.txt"
RC=${PIPESTATUS[0]}
set -e
docker logs auditor-svc > "$RUN/svc.log" 2>&1 || true
docker rm -f auditor-mock auditor-svc >/dev/null 2>&1 || true
echo "MEASURE (units per correct field; baseline: 1 Nimble deep domain search 15 + 1 research 25 = 40 units/company):"
python3 - "$RUN/measure.json" <<'EOF'
import json, sys
try: m = json.load(open(sys.argv[1]))
except Exception: m = {}
tu = sum(v["spent_units"] for v in m.values()); tc = sum(v["correct_fields"] for v in m.values())
for d, v in sorted(m.items()): print(" ", d, v)
print("  total units %d, correct fields %d, units/correct field %s" % (tu, tc, round(tu / tc, 2) if tc else "n/a"))
EOF
echo "RUN DIR $RUN  RC $RC"
exit $RC
