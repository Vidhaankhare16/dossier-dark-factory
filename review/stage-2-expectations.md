# Curator expectations, stage 2 screens

What a judge should see in each state the stage-2 text names, at 375 px and at desktop (1280 px).
Checked against every route: no horizontal scroll, visible labels, visible focus ring, measured
contrast >= 4.5:1 for text, the same nav on every route, `current-user` when signed in, assets
served from the image (no external fonts or CDNs).

## Global
- Nav: product name, links to List and Contested, `current-user` with display name, `logout-button`.
  At 375 px the nav wraps or collapses without hiding `current-user`.
- Status vocabulary, one consistent treatment everywhere: known (solid, calm), contested (warning
  hue plus a text label and icon, not colour alone), unknown (muted, "Not found on the web" style
  text, no fake value), building (animated or labelled progress), failed (error hue plus message).
- Loading: skeleton or labelled spinner, never a blank page or raw "undefined".
- Refused (4xx): `*-error` with the reason in plain words, input keeps its value.
- Uncertain (lost response): `*-uncertain` distinct from error (neutral/amber, "We could not
  confirm..., retry"), with a retry control that resends the same key and body.

## /signup, /login
- Labelled inputs, primary submit, link to the other form. `auth-error` only when present, next to
  the form, readable. Success navigates to `/`.

## / (list)
- Research form first: labelled `research-domain`, primary `research-submit`. Invalid domain gives
  `research-error` inline. Success opens `/dossiers/{normalised}`.
- `dossier-search` labelled, filters live or on submit.
- `dossier-list`: each item shows domain, legal name when known, state badge (`data-state`),
  researched time formatted, spent units. At 375 px items stack, long domains wrap.
- Empty: `empty-dossiers` with a helpful line pointing to the research form.

## /dossiers/{domain}
- Header: `dossier-domain` exact text, `dossier-state` exact word inside a badge, spent units
  formatted ("41 units"), researched at formatted for people (e.g. "1 Mar 2026, 09:00 UTC").
- Primary `dossier-refresh`, secondary `dossier-reload`, link to evidence.
- Six field cards in §4 order: label in words ("Headquarters", "CEO", "Founded", "Headcount",
  "Total funding", "Legal name"), value biggest on the card, status badge, citations beside (desktop
  two columns, 375 px stacked below). Money as "$12 million"/"$12,000,000", headcount "51–200 people",
  year plain. Citations: quoted excerpt, link showing host, provider and kind labels.
- Building: banner plus progress, fields show previous ready values; polls each <= 2 s.
- Failed: error banner, previous fields kept.
- Not found: `dossier-not-found` with a link back to the list and the research form.

## /dossiers/{domain}/evidence
- Six sections; candidates as rows/cards in rank order: value, quoted excerpt, kind label,
  provider, published date formatted (or "No date"), selected marker clearly visible.
  `evidence-empty-{field}` per empty field. At 375 px rows become cards, no table overflow.

## /contested
- Grouped by domain then field; each item shows the selected value and the other values, links to
  evidence. `empty-contested` with a calm message.
