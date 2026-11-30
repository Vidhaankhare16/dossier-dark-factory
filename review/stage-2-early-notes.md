# Curator early notes, stage 2, commit ed07234 (before DELIVERY)

Rendered with headless Chromium 159 at 375 px and 1280 px against the kit mock (sample corpus),
scripts in C:\sfb\band-work\scratch\curator\shots.py. Screenshots:
C:\sfb\band-work\scratch\curator\shots-ed07234\ (signup, login, login-error, list-empty,
research-error, research-uncertain, dossier-building, dossier-ready, evidence, contested, list,
list-nomatch, not-found, refresh-uncertain; each at 375 and desk).

Measured: no horizontal overflow on any capture (scrollWidth == clientWidth); every visible text
colour pair >= 4.5:1 (script computes WCAG ratio against the nearest opaque background); focused
buttons show a 3 px solid #0f6e6e outline. Uncertain states (response dropped after commit via
route.fetch + abort) show the purple dashed box, and the retry opened the dossier.

Recommendations (none BLOCKING):
1. Building with no earlier ready build: every card reads "No supported value found", which states
   a result the build has not reached. Show "Waiting for research" while state is building and
   researched_at is null.
2. /contested exposes raw identifiers: "(headcount_range)" and "[1001-5000]" beside the formatted
   values. Drop them (data-value already carries the raw value).
3. Status badges have no space between glyph and word ("●KNOWN", "◆CONTESTED").
4. Evidence meta reads "Published No date"; write "No publication date".
5. Money shows "$48.5M ($48,500,000)"; one form is enough on the card (keep the long one in the
   evidence view if wanted).
