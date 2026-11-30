# Stage 1 sealed acceptance suite (auditor)

Written from `stage-1.md` and `gate/stage-1-ledger.md` only, before any product code existed.

| File | Purpose |
|---|---|
| `test_acceptance.py` | pytest suite against the running service + mock web (ledger items 1-26) |
| `oracle.py` | independent Appendix A "supports" oracle used to judge every citation |
| `labels.json` | hand labels for the adversarial corpus (cross-checked by `selfcheck_oracle.py`) |
| `corpus/adversarial/` | own mock-web corpus: negations, conflicting values, Facts-header traps, header-only pages, research-only evidence, unsupported research claims, legal-suffix sentence splits, Unicode city, whole-word traps, non-USD and non-whole amounts |
| `run.sh <commit> [adversarial|sample]` | clean clone of the commit, builds mock + service image, 2 vCPU / 3 GiB, health within 60 s, runs the suite, prints units per correct field |
| `selfcheck_oracle.py`, `mockcheck.sh` | oracle and mock-corpus self-checks |

Reading note: expected field support is computed from whole prose sentences. Citations are judged
by the letter of Appendix A, so a cited fragment must itself support the value.
Not covered (needs a fresh container): clock following system time before the first reset.
