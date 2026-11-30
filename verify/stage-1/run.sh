#!/usr/bin/env bash
# Sealed stage-1 acceptance run (auditor).
# Usage: run.sh <commit> [corpus: adversarial|sample]   (runs from a clean clone, never the shared tree)
set -euo pipefail
COMMIT="${1:?commit}"
SET="${2:-adversarial}"
PFX="${PFX:-auditor}"; MP="${MP:-9301}"; SP="${SP:-9302}"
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

docker network inspect $PFX-net >/dev/null 2>&1 || docker network create $PFX-net >/dev/null
docker rm -f $PFX-mock $PFX-svc >/dev/null 2>&1 || true
timeout 600 docker build -q -t $PFX-mockweb "$KIT/web" >/dev/null
timeout 900 docker build -q -t $PFX-svc-img "$FOLDER" >/dev/null
timeout 30 docker run -d --name $PFX-mock --network $PFX-net -e MOCK_ADMIN_TOKEN=local-admin \
  -v "$CORPUS:/data/corpus:ro" -p $MP:8080 $PFX-mockweb >/dev/null
timeout 30 docker run -d --name $PFX-svc --network $PFX-net --cpus 2 --memory 3g -p $SP:$SP \
  -e PORT=$SP -e NIMBLE_API_KEY=local -e NIMBLE_BASE_URL=http://$PFX-mock:8080/nimble \
  -e TAVILY_API_KEY=local -e TAVILY_BASE_URL=http://$PFX-mock:8080/tavily $PFX-svc-img >/dev/null
START=$(date +%s)
until curl -sf localhost:$SP/health >/dev/null; do
  [ $(( $(date +%s) - START )) -lt 60 ] || { echo "HEALTH: not healthy within 60s"; docker logs $PFX-svc | tail -40; exit 2; }
  sleep 1
done
echo "HEALTH: healthy after $(( $(date +%s) - START ))s"
until curl -sf localhost:$MP/_mock/health >/dev/null; do sleep 1; done

cd "$HERE"
set +e
SVC=http://127.0.0.1:$SP MOCK=http://127.0.0.1:$MP MOCK_ADMIN_TOKEN=local-admin CORPUS="$CORPUS" LABELS="$LABELS" \
  RESULTS="$RUN/measure.json" timeout 1800 "$SCR/venv/bin/pytest" -q -p no:cacheprovider test_acceptance.py ${PYK:+-k "$PYK"} \
  --junitxml "$RUN/junit.xml" 2>&1 | tee "$RUN/pytest.txt"
RC=${PIPESTATUS[0]}
set -e
docker logs $PFX-svc > "$RUN/svc.log" 2>&1 || true
docker rm -f $PFX-mock $PFX-svc >/dev/null 2>&1 || true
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
