# Stage 2 round 4 result (auditor)

Commit verified: b1404abe2e57da718cd77652948d1efff1da9a42 (final; contains 863353c0). Commits since bbb2e30: 863353c, b1404ab (artisan, ui.html only, 2 lines each); the net stage-2 diff bbb2e30..b1404ab is empty (b1404ab restores the bbb2e30 contested text).

- Organizer harness `--mode isolated`, out checks/auditor-s2-4: stage 1 122 passed; stage 2 12 passed; stage 3 fail; claimed stage 2.
- Adversarial (s2run-000719): stage-1 suite 58/58; stage-2 suite 12 passed 1 failed (kestrel-ridge founded_year missing the unselected filing candidate, budget-bound, same as bbb2e30). All browser tests pass at 375 and 1280, including the contested list.
- API code unchanged since bbb2e30, so the round-3 sample result stands: stage-1 suite 64/65 (quillmate funding_total unknown at 78 units), candidate tests 9/12 (budget-bound, same-value or unselected).

VERDICT: ACCEPT.
