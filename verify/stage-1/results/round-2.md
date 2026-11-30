# Stage 1 round 2 result (auditor)

Commit verified: 3d1daf73578d42b0fc939348c290ac211ed7118f (clean clone, scratch/auditor/v2).

- Organizer harness `--mode isolated`, out checks/auditor-s1-2: stage 1 pass, 122 passed; stage 2 fail (1 failed).
- Sealed suite, adversarial corpus: 55 passed, 2 failed (null-typed field gives 422). 119 units, 15/15 correct fields, 7.93 units per correct field.
- Sealed suite, sample corpus: 61 passed, 4 failed (null-typed field x2; brightwater-labs founded_year + funding_total and tidemark-energy funding_total unknown although supported by searchable epoch-0 pages). 489 units, 66 correct fields, 7.41 units per correct field.
- An earlier run at this commit was disturbed by another process reusing the auditor container names; run.sh now takes PFX/MP/SP overrides and the clean rerun is the one recorded.
- Fault probes (round 1 base): negation phrase "not" removed -> caught (empty-co hq_city). replay-202 and double-domain-search probes did not run (probe clone checkout failed); not yet evidence.

VERDICT: REJECT.
