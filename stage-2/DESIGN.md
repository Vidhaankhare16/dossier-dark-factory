# Dossier screens: design note (stage 2)

Character: a calm research ledger. Paper-white surface, ink text, one teal accent for primary
actions. Evidence (quoted excerpts) is set like a citation, so where a value came from reads at a glance.

## Tokens
- Colour: ink `#1d2329`, muted `#5b6670`, line `#dde2e6`, surface `#ffffff`, page `#f5f6f3`,
  accent `#0f6e6e` (primary buttons, links, focus ring).
- Status (text and border; each also has a word and a glyph, so colour is never the only cue):
  known `#1e6b3a` on `#e6f3ea` ●, contested `#8a5300` on `#fdf1dc` ◆, unknown `#5b6670` on
  `#eef0f2` ○, building `#1f4f8f` on `#e5eefa` (pulsing dot), failed `#9b1c1c` on `#fbe9e9` ✕,
  refused (error) `#9b1c1c` solid left border, uncertain `#5b3f99` on `#efeafa` dashed border,
  success `#1e6b3a` toast.
- Type: system UI stack (no web fonts, nothing fetched at run time). 15 px base, 1.5 line height;
  values 20 px/600; headings 24 px/650; labels 12 px uppercase with letter spacing; excerpts serif
  italic (Georgia stack) in a quote block.
- Spacing: 4 px scale (4, 8, 12, 16, 24, 32). Radius 8 px for cards, 6 px for controls.
- Focus: 3 px accent outline with 2 px offset on every interactive element.

## Layout
- Top bar: brand, Dossiers, Contested; on the right the signed-in name (`current-user`) and Sign out.
- Max content width 960 px, centred. At 375 px a single column with 16 px gutters. Field cards
  stack, buttons go full width, long URLs and excerpts wrap (`overflow-wrap:anywhere`), so the
  page never scrolls sideways.
- Dossier: header (domain, state badge, spent units, researched time), then actions (Refresh is
  the primary button, Reload is secondary, Evidence is a link), then six field cards in the
  §4 order. Each card shows the label, a status badge, the formatted value (largest text on the
  card) and the citations right under it.
- Evidence: one section per field; candidates as rows with the value, a "selected" tag, kind,
  provider, published date and the quoted excerpt.
- Contested: rows by domain then field, listing every distinct candidate value; the selected
  value is marked.

## States
Loading (skeleton text "Loading…"), empty (a sentence plus the next step), not found, error
(red bar with the server's message), uncertain (purple dashed box: "We could not confirm…
Retry sends the same request again"), building (blue pulsing badge, auto re-read every 1.5 s),
failed, known, unknown, contested.

## Formatting
Money `$12,000,000` with a short form `$12M`; years plain; headcount `51–200 people`;
timestamps `1 Mar 2026, 09:00 UTC`; kinds as words (Company site, Filing, News, Aggregator);
providers capitalised.
