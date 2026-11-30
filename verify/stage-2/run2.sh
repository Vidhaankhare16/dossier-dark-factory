#!/usr/bin/env bash
# Sealed stage-2 run: run2.sh <commit> [adversarial|sample]
# Builds the accepted stage-1 image (729cfdb1) and the stage-2 folder of <commit> from clean clones,
# one mock, runs the stage-1 suite (STAGE=2) and the stage-2 suite against stage 2.
set -euo pipefail
COMMIT="${1:?commit}"; SET="${2:-adversarial}"
S1C=729cfdb1d7c198de38095977af3289006fff9d81
PFX="${PFX:-aud2}"; MP="${MP:-9371}"; SP="${SP:-9372}"; S1P="${S1P:-9373}"
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="${REPO:-/mnt/c/sfb/band-work/dossier-atelier}"
KIT=/mnt/c/sfb/sf-buildathon-2026/challenges/dossier
SCR=/mnt/c/sfb/band-work/scratch/auditor
RUN="$SCR/s2run-$(date +%H%M%S)-$SET"; mkdir -p "$RUN/corpus"
if [ "$SET" = sample ]; then cp "$KIT"/web/corpus/sample/*.json "$RUN/corpus/"; rm -f "$RUN/corpus/key.json"
else cp "$HERE"/../stage-1/corpus/adversarial/*.json "$HERE"/corpus/adversarial/*.json "$RUN/corpus/"; fi
git clone -q "$REPO" "$RUN/clone" && git -C "$RUN/clone" checkout -q "$COMMIT"
S1DIR="$SCR/s1-729cfdb"
[ -d "$S1DIR/stage-1" ] || { git clone -q /mnt/c/sfb/band-work/dossier-atelier "$S1DIR" && git -C "$S1DIR" checkout -q "$S1C"; }
[ "$(git -C "$S1DIR" rev-parse HEAD)" = "$S1C" ] || { echo "stage-1 clone not at $S1C"; exit 2; }
[ -x "$SCR/venv/bin/pytest" ] || { python3 -m venv "$SCR/venv" && "$SCR/venv/bin/pip" -q install pytest requests; }
docker network inspect $PFX-net >/dev/null 2>&1 || docker network create $PFX-net >/dev/null
docker rm -f $PFX-mock $PFX-svc $PFX-s1 >/dev/null 2>&1 || true
timeout 600 docker build -q -t $PFX-mockweb "$KIT/web" >/dev/null
timeout 900 docker build -q -t $PFX-s1-img "$S1DIR/stage-1" >/dev/null
timeout 900 docker build -q -t $PFX-svc-img "$RUN/clone/stage-2" >/dev/null
timeout 30 docker run -d --name $PFX-mock --network $PFX-net -e MOCK_ADMIN_TOKEN=local-admin -v "$RUN/corpus:/data/corpus:ro" -p $MP:8080 $PFX-mockweb >/dev/null
ENVS="-e NIMBLE_API_KEY=local -e NIMBLE_BASE_URL=http://$PFX-mock:8080/nimble -e TAVILY_API_KEY=local -e TAVILY_BASE_URL=http://$PFX-mock:8080/tavily -e KERNEL_API_KEY=local -e KERNEL_BASE_URL=http://$PFX-mock:8080/kernel -e BROWSERBASE_API_KEY=local -e BROWSERBASE_BASE_URL=http://$PFX-mock:8080/browserbase"
timeout 30 docker run -d --name $PFX-svc --network $PFX-net --cpus 2 --memory 3g -p $SP:$SP -e PORT=$SP $ENVS $PFX-svc-img >/dev/null
timeout 30 docker run -d --name $PFX-s1 --network $PFX-net --cpus 2 --memory 3g -p $S1P:$S1P -e PORT=$S1P $ENVS $PFX-s1-img >/dev/null
START=$(date +%s)
until curl -sf localhost:$SP/health >/dev/null && curl -sf localhost:$S1P/health >/dev/null; do
  [ $(( $(date +%s) - START )) -lt 60 ] || { echo "HEALTH: not healthy within 60s"; docker logs $PFX-svc | tail -30; exit 2; }
  sleep 1
done
echo "HEALTH: healthy after $(( $(date +%s) - START ))s"
until curl -sf localhost:$MP/_mock/health >/dev/null; do sleep 1; done
[ -d "$HOME/auditor-libs/root/usr/lib/x86_64-linux-gnu" ] && export LD_LIBRARY_PATH="$HOME/auditor-libs/root/usr/lib/x86_64-linux-gnu"  # libasound2 extracted without root
export SVC=http://127.0.0.1:$SP MOCK=http://127.0.0.1:$MP MOCK_ADMIN_TOKEN=local-admin CORPUS="$RUN/corpus" S1SVC=http://127.0.0.1:$S1P STAGE=2 LABELS=""
set +e
cd "$HERE/../stage-1" && RESULTS="$RUN/measure1.json" timeout 1800 "$SCR/venv/bin/pytest" -q -p no:cacheprovider test_acceptance.py ${PYK:+-k "$PYK"} 2>&1 | tee "$RUN/pytest-s1.txt"
R1=${PIPESTATUS[0]}
cd "$HERE" && timeout 1800 "$SCR/venv/bin/pytest" -q -rs -p no:cacheprovider test_stage2.py ${PYK2:+-k "$PYK2"} 2>&1 | tee "$RUN/pytest-s2.txt"
R2=${PIPESTATUS[0]}
set -e
docker logs $PFX-svc > "$RUN/svc.log" 2>&1 || true
docker rm -f $PFX-mock $PFX-svc $PFX-s1 >/dev/null 2>&1 || true
python3 - "$RUN/measure1.json" <<'EOF'
import json, sys
try: m = json.load(open(sys.argv[1]))
except Exception: m = {}
tu = sum(v["spent_units"] for v in m.values()); tc = sum(v["correct_fields"] for v in m.values())
print("MEASURE total units %d, correct fields %d, units/correct field %s" % (tu, tc, round(tu / tc, 2) if tc else "n/a"))
EOF
echo "RUN DIR $RUN  RC stage1-suite $R1 stage2-suite $R2"
[ $R1 -eq 0 ] && [ $R2 -eq 0 ]
