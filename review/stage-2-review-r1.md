# Curator review, stage 2, commit ed0723411fdb6e3302defc34cb6c0830362a7a0a

Renders: review/shots-s2-ed07234/ (headless Chromium 159 on Windows, signed in as a seeded user
through the real login form, kit mock with sample corpus, brightwater-labs.test). 14 states x 2
widths. Measured: no horizontal overflow; all visible text pairs >= 4.5:1; 3 px teal focus outline.
Design note followed: tokens, status glyph+word+colour, serif quoted excerpts, 960 px column,
single column at 375 px. The look is restrained and specific to the product (ledger cards, quoted
evidence), not the generic generated dashboard look.

No BLOCKING findings.

Recommendations, ranked:
1. First build: cards read "No supported value found" while state is building and researched_at is
   null; that states a result not yet reached (product direction: building vs unknown distinct).
   Show "Waiting for research" instead.
2. /contested shows raw identifiers "(headcount_range)" and "[1001-5000]" (product direction:
   "expose technical identifiers only where they help").
3. Badges lack a space between glyph and word ("●KNOWN").
4. Evidence meta "Published No date" -> "No publication date".
5. Funding "$48.5M ($48,500,000)" on the card: one form.
6. Code: builds read the plain Nimble extract, not the rendered one. In the mock they are the same
   (README: neither corpus has disclosure controls), but the stage text defines page text as what a
   browser shows; on live pages script-built content may differ. Accept as a recorded assumption
   or use render for the company's own pages.
7. Code: ui.html is one 24 KB file of minified-style one-line functions; hard to maintain. Fine for
   this stage, but split CSS/JS per screen if stage 3 adds screens.

Checked in code: latest-read-wins (seq/applied in dossierScreen.read), building re-read 1.5 s,
uncertain on network failure, abort after 15 s or 5xx with the same key and body kept for retry,
4xx shows the error element and drops the key, dossier-researched-at absent when null, selection
rank key matches the rule (authority, dated before undated, later first, url, provider, value).

WSL Chromium retry after the steward's library install: still fails, missing libasound.so.2
(Ubuntu package libasound2t64, or libasound2 on older releases).

## Commit 8960ea6f5e4cc92a539fb4ce99ed504922b0d93f (replaces ed07234)
Code diff read. No BLOCKING. Rendered extract with render=True at 3 units; budget still reserve-first, cannot pass 80. Recommendations: (a) a research claim whose cited page was not extracted (budget ran out) gets kind from the URL host and no published_at, and its snippet is not checked against page text; since cited pages are priority 2 this is rare, but skip such claims or extract cited pages first. (b) spend about doubled (brightwater 80 units, at the cap); ledger 28 grades spend per correct field, so consider fewer name-search extracts once every field has a candidate. WSL Chromium retry at 05:10: still missing libasound.so.2.

## Commit bbb2e3038a7d8cfe5385fd274a5564c84c16d72e
Polish landed (screens in review/shots-s2-bbb2e30): dossier-state renders lowercase 'ready'/'building' at 375 px; 'Waiting for research...' during first build; single funding form; badge gap; contested values written once. No overflow, all text >= 4.5:1. Harness --mode isolated on a clean clone: stage 1 pass, stage 2 pass, stage 3 fail, claimed stage 2 (/mnt/c/sfb/band-work/checks/curator-s2-1).
