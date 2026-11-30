#!/usr/bin/env bash
# Infrastructure check: the mock loads the adversarial corpus and serves it.
set -u
H=/mnt/c/sfb/band-work/dossier-atelier/verify/stage-1
cd "$H" && python3 -m py_compile oracle.py test_acceptance.py && echo COMPILED
timeout 300 docker build -q -t auditor-mockweb /mnt/c/sfb/sf-buildathon-2026/challenges/dossier/web | tail -1
docker rm -f auditor-mock >/dev/null 2>&1
timeout 30 docker run -d --name auditor-mock -e MOCK_ADMIN_TOKEN=local-admin -v "$H/corpus/adversarial:/data/corpus:ro" -p 9301:8080 auditor-mockweb
sleep 5
curl -s localhost:9301/_mock/health; echo
curl -s -X POST localhost:9301/nimble/v2/search -H 'Content-Type: application/json' -d '{"query":"quarry-lane.test","max_results":10}' | head -c 400; echo
curl -s -H 'X-Mock-Admin: local-admin' localhost:9301/_mock/log | head -c 600; echo
docker logs auditor-mock 2>&1 | tail -5
docker rm -f auditor-mock >/dev/null 2>&1
