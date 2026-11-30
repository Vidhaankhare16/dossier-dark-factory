# Stage 1 round 3 result (auditor)

Commit verified: 729cfdb1d7c198de38095977af3289006fff9d81 (clean clone, scratch/auditor/v3). Only stage-1 commit since 3d1daf7: 729cfdb by artisan.

- Organizer harness `--mode isolated`, out checks/auditor-s1-3: stage 1 pass, 122 passed; stage 2 fail (1 failed).
- Sealed suite (run-231802-*): adversarial 57 passed 0 failed; sample 65 passed 0 failed.
  Measure: adversarial 142 units, 15/15 correct; sample 516 units, 69 correct fields, 7.48 units per correct field (baseline 40/company).
- First run (run-231503-*) had 2 call-log mismatches (brindle 30 vs log 49; ashgrove log 135). Cause: builds started by earlier tests keep calling providers after /_test/reset and land in the next test's mock log. The build test now waits for the log to go quiet and clears it; with that, all pass. Service state is unaffected (§3.3 holds).
- Code read of the R2 change: field-worded queries `"{name} {FIELD_QUERY[f]}"`, generic, no check-specific cases.
- Fault probe: removing negation "not" caught.

VERDICT: ACCEPT.
