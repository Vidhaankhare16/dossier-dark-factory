# Curator expectations, stage 3 (quick review only)

Surface: stage-2 screens continue; the dossier screen may show `executives` with markup other than
the stage-2 data-testids, and `/contested` counts only the six §4 fields. Expect at 375 px and
desktop: executives as a titled list (CFO, COO, CTO with names and quoted citations), unknown when
none; no new overflow.

Code checklist for the delivery: history/feed written in the same write path as the build result
(no double or missing seq under concurrent refresh); seq persisted and monotonic across restart;
state persisted atomically to disk (write temp + rename) after every write, clock included;
as_of ties resolved by build order and timestamp equality across offsets; page-version replacement
rule implemented once and tested; stage-1 and stage-2 exports both accepted.
