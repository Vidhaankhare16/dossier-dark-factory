# Curator notes, stage 1

## Human-facing surface
None. Stage 1 requires only the HTTP API (stage-1.md §1 "Only the HTTP API is required"; ledger header
"No rendered screen is required at this stage"). No 375 px / desktop captures apply. The human-facing
review covers RUN.md (one command builds and starts the service without manual setup) and the
error `message` texts.

## Review checklist for the DELIVERY (maintainability and hidden-test risk)
1. Appendix A lives in one module with unit tests per rule, not spread through the build code.
   Corners to look for: `.` after legal-form suffixes not ending a sentence; closing quote/paren
   after the terminator; whole-word matching with non-ASCII letters (`Zürich`); `not` inside words
   (`another` must not negate); amount vs number exclusion for founded_year/headcount; ceo name runs
   split by removed company name and CEO phrases; legal_name shortest match; non-whole-dollar amounts.
2. Excerpts come from prose only (header ends at first empty line; Facts JSON never cited), are
   copied verbatim (whitespace collapse only), 1 to 500 chars.
3. Research claims are re-checked with the same support function, never trusted.
4. Budget: one cost table, a pre-call check that the call's cost fits in 80, timeouts charged,
   refused calls free; spent_units summed across builds.
5. Exactly one successful search with query == normalised domain per build; retries of that query
   after an error are allowed, a second success is not.
6. One write path for state (lock or single actor); reset generation token so a stale build cannot
   write after reset; idempotency claim before validation; concurrent same-domain POST yields one build.
7. Export/import: versioned state, validation before replace, running build exported as pre-build state.
8. No 5xx: a catch-all error handler with the §5 body shape.
9. Tests that only replay simulator sample data, or special-case check inputs, are flagged.
10. Dockerfile: pinned `webrouter[search,extract,research]>=0.12.0`, no runtime network fetch,
    healthy within 60 s.

## Commits seen
- b9f985a gate: stage 1 ledger and task note (no product code yet).
