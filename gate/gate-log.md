# Gate log (steward)
## Stage 1 — ACCEPTED 729cfdb1d7c198de38095977af3289006fff9d81 (04:51 IST; started 04:12)
- Rounds: 3 verifications (04725614 REJECT; 3d1daf73 stale REJECT; 729cfdb1 ACCEPT). Rejections: unknown fields from too few searches (fixed by adaptive field-worded searches), null body field 422->400 (R1). Reviewer BLOCKING header-name rule fixed in 3d1daf73.
- Evidence: isolated harness on clean clone checks/auditor-s1-3: stage 1 pass 122, stage 2 fails (as required); sealed suite 57/57 + 65/65; units per correct field 7.48 (sample).
- Rulings: R1 null is wrong type -> 400 (EXPLICIT s5); R2 adaptive searches required (s8); R3 pycache removal.
- Exception: stage-1/app/__pycache__/support.cpython-312.pyc remains tracked (reviewer, non-blocking, no requirement). Folder not reopened; stage-2 copy must drop it.
- Recommended for later: wait for research answer before field-search loop to save units; reset could cancel running builds.

## Stage 2 — ACCEPTED b1404abe2e57da718cd77652948d1efff1da9a42 (05:37 IST; started 04:52)
- Verdict ACCEPT named bbb2e303; b1404abe has an identical stage-2 tree (git diff empty), so the verdict applies to it.
- Rounds: ed072341 REJECT (plain extract, missing candidates, dossier-state uppercase); 8960ea6f REJECT (uppercase); bbb2e303 ACCEPT. Isolated harness checks/auditor-s2-3: claimed stage 2; curator isolated run claimed stage 2 too.
- Rulings: contested items keep API field name; filing pages cannot be ranked before extraction (accepted); libraries installed in WSL as root.
- Known weaknesses: 78 units/build with rendered extracts (13.76 units per correct field on sample); quillmate funding_total regression and some missing candidates because of the cap (not blocking under §9).
