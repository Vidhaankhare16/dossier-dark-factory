# Stage 1 round 1 result (auditor)

Commit verified: 04725614ac5d3bd94d3123c7c36a2aa7faa5ebb0 (clean clone in scratch).
Suite: sealed at 4d924ac / 581db94; test-bug fixes at this commit (www path normalisation, static_text served variant, 50-concurrent wait set); strengthened with `{"domain": null}` -> 400.

- Organizer harness `--mode isolated`, out checks/auditor-s1-1: stage 1 pass, 122 passed; stage 2 fail (1 failed), so the folder does not pass the next stage.
- Sealed suite, adversarial corpus: 55 passed, 2 failed (one a suite bug, since fixed; one `display_name: null` -> 422).
  Measure: 119 units, 15 correct fields of 15 supported, 7.93 units per correct field (baseline 40/company).
- Sealed suite, sample corpus: 57 passed, 8 failed. Real failures: brightwater-labs founded_year and funding_total, tidemark-energy funding_total unknown although supported by searchable epoch-0 pages that the build never gathered; null-typed fields give 422.

VERDICT: REJECT.
