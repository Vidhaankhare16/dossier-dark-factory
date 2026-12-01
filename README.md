# Dossier Dark Factory: four agent seats, one dispatch

**BAND Dark Factory Buildathon, track `dossier`.** Team: Vidhaan Khare.

Four Band Desktop seats built this repository's `stage-*` folders from **one human dispatch**, with
no other human input: `steward` (lead), `artisan` (builder), `auditor` (verifier) and `curator`
(reviewer). The factory is in [`mandates/`](mandates/) and [`FACTORY.md`](FACTORY.md). The room
it worked in is [`room.json`](room.json). The live-web result is
[`dossier-runway.com.json`](dossier-runway.com.json).

## Results (judged run, 2026-12-01, dispatch 04:10:49 IST)

| Stage | Accepted commit | Window (IST) | Verification rounds | Isolated harness |
|---|---|---|---|---|
| 1 | `729cfdb` | 04:12–04:51 | 3 | claims stage 1; sealed suite 57/57 + 65/65 |
| 2 | `b1404ab` | 04:52–05:37 | 3 | claims stage 2 |
| 3 | `bd456a3` (accepted with a recorded exception) | 05:37–05:48 | 1 | claims stage 3; 7/7 auditor probes incl. restart |
| 4 | not started (stop time) | — | — | — |

- **Delivery time:** about 95 minutes (first to last seat message).
- **Room:** 1,300+ events; the only human message is the dispatch.
- **Commits:** auditor 11, artisan 11, curator 10, steward 7, plus our factory root commit and this docs commit.
- **Rejections:** 4 verdict REJECTs, each with a reproducer and each fixed by its own commit. They
  covered plain extract text instead of rendered text, missing candidates, a status label in
  capitals, and two stage-1 validation failures.

Known gaps are listed in the closing summary (`gate/closing-summary.md`):
- A stage-2 export imports into stage 3 with `true_from` null. This was a reviewer blocking
  finding the band had no time to fix.
- Executives are not shown in the UI.
- Builds spend about 78 of the 80 units.

## How to read this repository

| Path | What | Written by |
|---|---|---|
| `mandates/` | one mandate per seat: harness, model, effort, role, shared protocol | us, before the run |
| `factory/`, `.githooks/`, `.claude/` | role texts, protocol, relay tool, guard, seat script, path-ownership hook | us, before the run (root commit) |
| `gate/` | requirements ledgers, rulings, gate log, closing summary | `steward` |
| `stage-N/` | the service for stage N: source, `Dockerfile`, `RUN.md` | `artisan` |
| `verify/` | sealed acceptance suites, adversarial corpus, round results | `auditor` |
| `review/` | code and rendered-UI reviews with screenshots | `curator` |
| `room.json` | full-session download of the Band room | Band |
| `dossier-runway.com.json` | `GET /dossiers/runway.com` from `stage-3/`, built against the live web through Nimble | the service |

## Research through Nimble

The service reaches the web only through Nimble, called through the WebRouter package. Every
build stays under the 80-unit cap and records what each call cost. `dossier-runway.com.json` was
built from `stage-3/` against the live web with our own Nimble key: state `ready`, 78 units
spent, but every field `unknown` (saved unedited, as the rules require). A live build of the same
service's `stage-1/` earlier in the run returned all six fields from the live web: Runway AI, Inc.,
New York, Cristóbal Valenzuela, 2018, 1001–5000, funding. So stage 3's selection on live data is a
known gap, reported here rather than hidden.

## Run it

Each `stage-N/RUN.md` builds and starts that stage's service from its `Dockerfile`.
