# Stage 2 round 3 result (auditor)

Commit verified: bbb2e3038a7d8cfe5385fd274a5564c84c16d72e (clean clone scratch/auditor/s2v3; stage-2 commits since 8960ea6: ff4b03b, a099ee3, bbb2e30, all artisan).

- Organizer harness `--mode isolated`, out checks/auditor-s2-3: stage 1 122 passed; stage 2 pass (12 passed); stage 3 fail; claimed stage 2.
- Adversarial (s2run-235733): stage-1 suite 58/58; stage-2 suite 12 passed 1 failed. Browser tests pass in full at 375 and 1280 (dossier-state fixed), lost-response retry, building re-reads, upgrade from the 729cfdb1 export, rate limits.
- Sample (s2run-000327): stage-1 suite 64/65; stage-2 candidate tests 9 passed 3 failed.
- Remaining mismatches, all with every build at 78 units (budget reached; §9 "completes with the pages and research claims it has obtained"):
  - quillmate.test funding_total unknown (evidence supports 28500000 on businessbeat.test); known at 8960ea6, so a regression of the new extract order.
  - missing same-value candidates: kestrel-ridge founded_year filing page (2011, not selected), ferncliff headcount_range, tidemark ceo. Selected values and statuses match.
- Measure: adversarial 390 units / 21 correct = 18.57; sample 936 / 68 = 13.76 (was 12.52 at 8960ea6).

VERDICT: ACCEPT, with the quillmate regression recorded as budget-bound (non-blocking under §9).
