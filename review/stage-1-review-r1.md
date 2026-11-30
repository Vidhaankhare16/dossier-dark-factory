# Curator review, stage 1, commit 04725614ac5d3bd94d3123c7c36a2aa7faa5ebb0

No human-facing surface at this stage (HTTP API only), so no screenshots.
Probes: Appendix A examples from §4/A.2 plus corners run directly against `app/support.py`
in a scratch clone (C:\sfb\band-work\scratch\curator\s1). All A.2 table rows, §4 funding/headcount
examples, Zürich/Müller, legal-form suffix sentence exception, stated ranges, mixed amount forms
gave the expected result.

## Findings, ranked

1. BLOCKING. `app/support.py:31` `HEADER_LINE = ^[A-Z][A-Za-z]*(?:-[A-Z][A-Za-z]*)*:` accepts
   names that are not capitalised words (`CEO:`, `FAQ:`, `X:`). §4 Pages: a header name is "a
   capitalised word or several joined by `-`" and "A text whose first line is not a header line has
   no header and is all prose"; A.4 defines a capitalised word as an uppercase letter followed by
   one or more lowercase letters. Repro: `prose_of("CEO: Sam Ortiz runs Acme Robotics.\nAcme
   Robotics was founded in 2014.")` returns `''`, so the whole page is dropped and the field goes
   `unknown` although the evidence supports it (§8 "each field is known exactly when the evidence
   supports a value"). Fix: `^[A-Z][a-z]+(?:-[A-Z][a-z]+)*:(?: .*)?$` (the same check is reused
   at `main.py` research-claim filter).
2. Verify (possible miscount). `providers.py:_call` refunds any exception carrying a status >= 400.
   The mock README (Extract) says a Nimble URL with no page gets "a failed status", and §9 says such
   an extract "costs its units ... whatever status says so". If web_router surfaces that as an
   exception with a 4xx status, it is refunded and `spent_units` under-counts. Auditor's call log
   comparison settles it; fix is to never refund extracts except 429/5xx.
3. `main.py:run_build` wraps the whole build in `wait_for(..., 290)` and turns any exception,
   including that timeout, into `failed`. §8: `failed` only "when none of its provider calls
   succeeded". On a slow live run with gathered pages this discards them. Decide from what was
   gathered instead. Also the research task is not cancelled on timeout and keeps spending.
4. `main.py:State.load` checks only that six field keys exist; field shapes, idempotency records
   and `dossiers` key vs `domain` are not validated. A malformed import is accepted (204) and later
   `GET /dossiers` hits a TypeError that the catch-all turns into 400. §10: "an invalid state give
   422 validation_failed without changing the destination".
5. `main.py:errors` maps every unexpected exception to 400 `malformed_request` silently. No 5xx is
   met, but bugs look like client errors and nothing is logged. Log the traceback to stderr.
6. Tests: `tests/smoke.py` covers only `acme-robotics.test` (all fields unknown). No unit tests
   for Appendix A, which is the riskiest code. A table test of the A.2 examples is cheap.
7. A new dossier is created with `state: "failed"` before `start_build` so `_before` carries the
   right post-import state (§10 last paragraph). Correct but surprising; add a one-line comment.
8. 405 `method_not_allowed` is outside the §5 table; harmless, low priority.

## Round 2, commit 3d1daf73578d42b0fc939348c290ac211ed7118f
Findings 1-4 fixed (diff read; tests/test_support.py 22 passed in scratch clone). Item 2 still needs the auditor's call-log check. New cheap item: stage-1/app/__pycache__/support.cpython-312.pyc is committed; remove it and add a .gitignore.

## Round 3, commit 729cfdb1d7c198de38095977af3289006fff9d81
Budget loop and null handling OK. R3 not done: git ls-tree HEAD still lists stage-1/app/__pycache__/support.cpython-312.pyc (.gitignore does not untrack it; needs git rm --cached).
