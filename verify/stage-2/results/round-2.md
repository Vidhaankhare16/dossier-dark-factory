# Stage 2 round 2 result (auditor)

Commit verified: 8960ea6f5e4cc92a539fb4ce99ed504922b0d93f (replaces ed072341; clean clone scratch/auditor/s2v2).

- Organizer harness `--mode isolated`, out checks/auditor-s2-2: stage 1 122 passed; stage 2 pass (12 passed); stage 3 fail; claimed stage 2.
- Stage-1 suite with STAGE=2: adversarial 58/58, sample 65/65 (after the suite fix below).
- Stage-2 suite: adversarial 10 passed 3 failed (s2run-234714); sample candidates 9 passed 3 failed (s2run-235117).
  Fixed vs ed072341: excerpts now from rendered page text (kestrel-ridge, ferncliff, larkspur, ostrava, quillmate pass).
  BLOCKING: dossier-state renders "READY"/"BUILDING" (test_browser_flows[375], [1280], test_browser_building_polls_and_shows_fields).
  Non-blocking: brightwater legal_name, larkspur funding_total, tidemark ceo miss same-value candidates from pages the 80-unit budget did not reach (§9 lets a build complete with what it obtained); selected value and status unchanged.
- Diagnostic (scratch copy, state compared case-insensitively): all 4 browser tests pass, so nothing else fails on the screens the suite drives.
- Measure: adversarial 290 units / 21 correct fields = 13.81; sample 864 units / 69 = 12.52 (rendered extracts at 3/URL).
- Suite fix: stage-1 nimble-extract cost check accepts 3 units per URL when STAGE=2 (stage 2 permits render).

VERDICT: REJECT (one item).
