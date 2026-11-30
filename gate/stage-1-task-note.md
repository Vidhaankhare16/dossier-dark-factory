# Stage 1 task note
Result repo: C:\sfb\band-work\dossier-atelier (WSL /mnt/c/sfb/band-work/dossier-atelier), branch main.
Paths: artisan owns stage-1; auditor owns verify; curator owns review; steward owns gate. Scratch: C:\sfb\band-work\scratch\<seat>\.
Ports: artisan 9200-9299, auditor 9300-9399, curator 9400-9499. Container name prefix: <seat>-.
Kit (read-only): C:\sfb\sf-buildathon-2026 (read the simulator README under challenges\dossier it points to).
Check command (one run at a time, new --out each time; auditor's accepting run adds --mode isolated on a clean clone of the commit):
 wsl -d Ubuntu -- bash /mnt/c/sfb/bin/harness run --track dossier --repo /mnt/c/sfb/band-work/dossier-atelier --stage 1 --out /mnt/c/sfb/band-work/checks/<seat>-s1-<k>
Layout check: harness check /mnt/c/sfb/band-work/dossier-atelier --track dossier
Time box: stage 1 ends 04:48 IST. Overall hard stop 05:55 IST. Stages 2, 3, 4 get about 20 minutes each after it, so stay fast: the builder ships a first DELIVERY early.
Ledger: gate/stage-1-ledger.md (committed in the commit named in the message following this note).
Flow: artisan builds and sends DELIVERY to steward; auditor writes the sealed suite first (SEALED with hash), then verifies on DELIVERY via VERIFY; curator reviews commits and the DELIVERY via REVIEW. Everyone replies only to steward.
