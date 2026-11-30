# Stage 2 round 1 result (auditor)

Commit verified: ed0723411fdb6e3302defc34cb6c0830362a7a0a (clean clone scratch/auditor/s2v1).

- Organizer harness `--mode isolated`, out checks/auditor-s2-1: stage 2 pass (12 passed), stage 3 fail; claimed stage 2.
- Stage-1 suite against stage 2 (STAGE=2): adversarial 58/58, sample 65/65.
- Stage-2 suite: adversarial 9 passed 4 failed; sample 11 passed 9 failed (s2run-233510-*).
  Passed: rate limits (throttle, rate_limit + weather), HTML/JSON route sharing, upgrade from the real 729cfdb1 export, lost-response uncertainty + same-key retry.
  Failed: excerpts from unrendered page text (kestrel-ridge, ferncliff, larkspur, ostrava, quillmate); candidates missing for pages of the evidence (brightwater legal_name own page, tidemark ceo); dossier-state renders "READY"/"BUILDING" (text-transform) instead of exactly ready/building.
- Browser: Playwright chromium runs with libasound2 extracted to ~/auditor-libs (LD_LIBRARY_PATH), no root.

VERDICT: REJECT.
