# Stage 2 task note
Result repo: C:\sfb\band-work\dossier-atelier (WSL /mnt/c/sfb/band-work/dossier-atelier). Accepted previous folder: stage-1 at commit 729cfdb1d7c198de38095977af3289006fff9d81.
Builder: copy stage-1 to stage-2 (drop stage-1/app/__pycache__ in the copy) and extend the copy. Do not modify stage-1.
Paths: artisan owns stage-2; auditor owns verify (new verify/stage-2); curator owns review; steward owns gate. Scratch C:\sfb\band-work\scratch\<seat>\. Ports and container prefixes as before (artisan 9200-9299, auditor 9300-9399, curator 9400-9499); use your own so runs never collide.
Check: wsl -d Ubuntu -- bash /mnt/c/sfb/bin/harness run --track dossier --repo /mnt/c/sfb/band-work/dossier-atelier --stage 2 --out /mnt/c/sfb/band-work/checks/<seat>-s2-<k> (add --mode isolated for the accepting run, on a clean clone). The claimed stage must be 2.
Time box: stage 2 ends 05:17 IST. Hard stop 05:55 IST, and stages 3 and 4 follow, so send a first DELIVERY early (target 05:05) and keep rounds short.
Artisan: write stage-2/DESIGN.md first and quickly, build, render at 375 px and desktop, critique, revise once, DELIVERY with screenshot paths. Curator reviews the rendered surface and the code. Auditor extends the sealed suite (selection ties, 429 handling, import from the stage-1 export, screens).
Hints from stage 1: wait for the research answer before the per-field search loop; a reset should cancel running builds.
Ledger: gate/stage-2-ledger.md.
