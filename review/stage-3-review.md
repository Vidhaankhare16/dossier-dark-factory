# Curator review, stage 3, commit bd456a395689b937e1cc7f9fb3a33cc6e2c4712f
1. BLOCKING (known gap): a stage-2 export imports as one build at researched_at with true_from null; stage-3.md Upgrades: 'State imported from a stage-2 export keeps the builds that the stage-2 service made ... one page version whose true_from follows from that page's Effective and Published lines'.
2. Persistence OK: stage3.save writes temp, fsync, os.replace; called after every POST < 400 (errors middleware) and after builds. Save errors are swallowed silently (stage3.py:225).
3. persist() runs export + json.dump synchronously on the event loop on every POST; with large evidence texts and 50 concurrent requests this risks the 5 s per-request limit. Recommendation: debounce or run in a thread with a snapshot.
4. executives not shown in UI: allowed (stage-3 only says a screen that shows it uses other markup).
