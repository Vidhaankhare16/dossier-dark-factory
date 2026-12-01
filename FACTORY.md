# FACTORY

## The story

We gave a four-seat Band factory one message: the dossier track, its four spec file paths, the
repository and a stop time. The lead (`steward`, Claude Code, Sonnet 5.5) wrote a requirements
ledger and sent each Kiro seat its mandate and the complete stage text, copied byte for byte by
a relay tool. The builder (`artisan`) built. The verifier (`auditor`) sealed a spec-derived
suite before reading any code, then tested clean clones in isolated mode. The reviewer
(`curator`) reviewed code and the rendered screens. Nothing was accepted until both were
satisfied. Three stages were accepted in about 95 minutes. Four rejections changed the code.

## Seats

| Seat | Role | Harness | Model / effort | Owns and commits | Never |
|---|---|---|---|---|---|
| `steward` | lead, hub | Claude Code (Band-owned, headless) | claude-sonnet-5-5 / medium | `gate/`: ledger, rulings, gate log | writes product code; accepts without the verifier's evidence |
| `artisan` | builder | Kiro CLI Agent (ACP) | claude-opus-5.5 / high | `stage-N/` | accepts its own work |
| `auditor` | verifier | Kiro CLI Agent (ACP) | claude-opus-5.5 / high | `verify/` | edits product code; tests a working tree |
| `curator` | reviewer | Kiro CLI Agent (ACP) | claude-opus-5.5 / medium | `review/` | decides acceptance |

## How a stage runs

```
dispatch (human, once) -> steward: ledger -> TASK (relay: mandate + full stage text + ledger + task note)
   artisan builds ............ auditor seals suite first ............ curator writes expectations
   artisan DELIVERY -> steward -> VERIFY (auditor) + REVIEW (curator), in parallel
   REJECT / BLOCKING -> steward -> FIX (verbatim) -> artisan -> new DELIVERY   (round cap)
   gate: exact-commit ACCEPT + isolated harness claims + blocking findings closed -> STAGE ACCEPTED
```

## Measured time and catches (judged run)

| Stage | Window (IST) | Rounds | What review caught (verdict message id) |
|---|---|---|---|
| 1 | 04:12–04:51 | 3 | stage-1 validation failures (auditor REJECT `23f886eb`, `b3a731bc`) |
| 2 | 04:52–05:37 | 3 | plain extract instead of rendered page text, missing candidates (`0add876d`); status label in capitals on the dossier screen (`d2127ec7`) |
| 3 | 05:37–05:48 | 1 | curator BLOCKING: stage-2 export imports with `true_from` null; recorded as an exception at the stop time |

Room: 1,300+ events from one human message. Commits: auditor 11, artisan 11, curator 10,
steward 7. Model spend: the Kiro seats used Kiro credits and the steward a Claude Pro
subscription. `band usage` reports Kiro sessions as unattributed.

## Failures and recoveries during the run

- **The guard wrongly blocked the steward's FIX relay** (04:37). Its "human-scoped `band` command"
  rule matched a `band-work` path. The steward moved its rulings into a file and re-sent the FIX
  through the relay within 9 seconds. The rule is fixed in the factory source.
- **An earlier attempt on this factory** (room `dossier-foundry`, not submitted) lost its Kiro
  runtimes when a second `kiro-cli` we ran out of band auto-updated the binary mid-run. This run
  was started fresh, with auto-update disabled.

## Known gaps

- Stage 4 was not reached: the run started late (04:10) against a 05:55 stop.
- From the band's closing summary: a stage-2 export imports into stage 3 with `true_from` null;
  executives are not shown in the UI; the earlier suites were not re-run against `stage-3/`;
  builds use about 78 of 80 units.
- What we would change next: a three-direction UI design step, an explicit cost-per-correct-field
  objective for the builder, and a leaner protocol to cut tokens per turn.

## Design choices, why, and what they cost

| Choice | Why | Cost |
|---|---|---|
| **The verifier writes a sealed suite from the spec before any code exists**, then tests a clean clone of the exact commit in the organizers' isolated mode | A test written after reading the code tests the code. The shipped checks are 4–57% of each graded suite, and the held-back trap files weigh 3×. Only a suite derived from the spec text reaches them | The verifier is the most expensive seat. It also writes adversarial data for the mock web and runs fault probes |
| **An independent reviewer seat** (code quality, rendered UI at 375 px and desktop width, measured contrast), in parallel with the verifier | In October our UI gap was found only after the run, and our examiner and gatekeeper produced zero product rejections. A second reader catches what checks don't | One more seat. Its BLOCKING findings add review rounds |
| **The lead is a hub.** Builder, verifier and reviewer report only to the lead, which forwards | Kiro over ACP can only reply to the seat that last wrote to it (measured, `notes/failure-log.md`). A hub works for any runtime | The lead sends most messages. The work itself (commits, verdicts, reviews) stays spread across the seats |
| **A relay tool** (`factory/relay.py`): every handoff is assembled from files and message ids and sent byte for byte, with a FINAL PART marker | In the smoke run, a retyped handoff went out without the spec text, and the builder built from the ledger alone. The guide requires the complete spec in every handoff | None. It is faster than retyping; a 52 KB stage-1 handoff takes seconds |
| **One shared checkout, path ownership enforced by a pre-commit hook** (`.githooks/owners`) | Every seat commits its own work under its own identity, and the history shows who did what. In October two of our seats committed nothing | A seat cannot fix another seat's file. It has to ask through the lead |
| **Rulings state their basis** (EXPLICIT, IMPLIED, SILENT → assumption, SUPERSEDED) and cite the clause | Ambiguity is resolved inside the band, never by asking a human, and leaves an audit trail | Lead tokens |
| **Strict acceptance gate:** exact-commit verdict, isolated organizer checks, every explicit ledger item evidenced, every BLOCKING review finding fixed or ruled on | A stage counts only if every earlier stage counts, so a weak early stage costs everything above it | Extra rounds. The cap is 2 rounds per stage, the same worst case as last event's winners (2/1/2/1) |
| **Time box per stage, set by the lead from the time left** | A stage left unstarted scores nothing | Less polish per stage |
| **Model mix:** lead on Claude Code Sonnet 5.5; builder, verifier and reviewer on Kiro Opus 5.5 | One Claude Pro window (~$35 of catalog usage per 5 h, measured) cannot carry four busy seats. Kiro has no window cap | Kiro seats load no instructions over ACP, so their mandate is sent as part 0 of their first TASK |
| **Guards instead of prompts:** a PreToolUse guard (no posting as the human, no history rewrite, no push, no secret store); Band grants with `send_as_owner` off; approvals pre-granted | A headless seat that waits for approval stalls the run. Measured: `pip install` stopped a run dead in our November tests | The guard covers the Claude Code seat. The Kiro seats rely on Band grants and the ownership hook |

## Stand it up yourself

1. Install Band Desktop (0.5.2+), Claude Code, `kiro-cli` (log in), Docker, and the kickoff kit with its harness.
   Disable Kiro auto-update: `kiro-cli settings app.disableAutoupdates true`.
2. Put your seat names, roles, harnesses and models in `factory/seats.json`.
3. Create a fresh result repo with factory files only:
   `bash tools/init-repo.sh <new repo> <factory dir> <seats.json>`.
   It builds `mandates/<seat>.md` from `factory/roles/*.md` and `factory/protocol.md`, installs the
   ownership hook and the guard, and commits.
4. `factory/create-seats.ps1 -Repo <repo> -Prefix <p> -DryRun`, then run it again without `-DryRun`.
5. Create a room containing the seats, then post one dispatch to the lead. The dispatch carries the
   task, spec file paths, repository, paths, checks and stop time; template in `factory/dispatch.md`
   of the source tree. Then hands off.

## Point it at a different problem

Nothing in `mandates/` names this track: no endpoint, field, error code or domain word. The kit's
`harness check` finds no vocabulary in them. Everything track-specific is in the dispatch.
Rehearsal: the same factory ran the kit's unrelated `toy` track (a shared counter). The lead
wrote the ledger, the builder delivered, and the verifier built a sealed suite with mutation
probes.

## What we tried that failed

| Tried | What went wrong | Replaced by |
|---|---|---|
| **October:** five cloud sessions behind a home-made bridge | The room held 70 messages and no tool calls; the lead sent 45 of them; two seats committed nothing; zero product rejections | Native headless Band seats; every seat commits; a verifier and a reviewer that reject with reproducers |
| A lead that retypes the spec into each handoff | Smoke run: the first TASK went out without the spec. The Kiro builder started on that message and built from the ledger | `relay.py`: byte-exact handoffs, and seats act only on messages that hold the FINAL PART line |
| A verifier that builds its own reference implementation to validate its suite | Smoke run: 15+ minutes before sealing, and Kiro posts only at turn end | "Seal early; never build your own version of the deliverable" |
| The path-ownership file generated on Windows | CRLF line endings made every seat commit fail. The lead diagnosed it itself with `od -c` | LF-only generation; the hook strips `\r` |
| Kiro agent profiles or steering files to carry the mandate | Band's ACP launch ignores them; the session ran `kiro_default` | The mandate is sent as part 0 of the first TASK |
| Running a second `kiro-cli` (an out-of-band reviewer) during a run | It auto-updated kiro-cli 3.4 → 3.8, which killed the seats' runtimes mid-turn | Auto-update disabled before seat creation; no second instance of a seat's harness during a run |
