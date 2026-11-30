"""Stage 2: page kind and publication time, candidates, the selection rule and status."""
from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import urlparse

import support

KINDS = ("own", "filing", "news", "aggregator")
AUTHORITY = {"own": 0, "filing": 0, "news": 1, "aggregator": 2, None: 2}
PROVIDER_ORDER = {"nimble": 0, "tavily": 1, "kernel": 2, "browserbase": 3}
RFC3339 = re.compile(r"^\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$")


def parse_rfc3339(v):
    if not isinstance(v, str) or not RFC3339.match(v.strip()):
        return None
    try:
        return datetime.fromisoformat(v.strip().replace("z", "Z").replace("Z", "+00:00"))
    except ValueError:
        return None


def header_lines(text: str) -> dict:
    """Header name -> value (first occurrence), per stage-1 §4 Pages."""
    out = {}
    lines = text.split("\n")
    if not lines or not support.is_header_line(lines[0].rstrip("\r")):
        return out
    for line in lines:
        line = line.rstrip("\r")
        if line == "":
            break
        if support.is_header_line(line):
            name, _, value = line.partition(":")
            out.setdefault(name, value.strip())
    return out


def norm_host(url: str):
    host = (urlparse(url).hostname or "").strip().lower()
    if host.endswith("."):
        host = host[:-1]
    if host.startswith("www."):
        host = host[4:]
    return host


def page_meta(text: str, url: str, domain: str, imported: bool = False):
    """(kind, published_at) of a page. Imported pages keep only what their text records."""
    h = header_lines(text or "")
    kind = h.get("Kind")
    if kind not in KINDS:
        kind = None if imported else ("own" if norm_host(url) == domain else "aggregator")
    pub = parse_rfc3339(h.get("Published"))
    return kind, (pub.isoformat() if pub else None)


def same_value(a, b):
    if isinstance(a, str) and isinstance(b, str):
        return a.strip() == b.strip()
    return a == b and type(a) is type(b)


def _value_key(v):
    if isinstance(v, int) and not isinstance(v, bool):
        return (0, v, "")
    return (1, 0, str(v).strip())


def rank_key(c):
    pub = parse_rfc3339(c.get("published_at")) if c.get("published_at") else None
    return (AUTHORITY.get(c.get("kind"), 2),
            0 if pub else 1,
            -pub.timestamp() if pub else 0.0,
            c["url"],
            PROVIDER_ORDER.get(c.get("provider"), 9),
            _value_key(c["value"]))


def field_from_candidates(cands: list) -> dict:
    """value, status, citations and ranked candidates of one field (Selection rule, Status)."""
    if not cands:
        return {"value": None, "status": "unknown", "citations": [], "candidates": []}
    ranked = sorted((dict(c) for c in cands), key=rank_key)
    top = ranked[0]["value"]
    for i, c in enumerate(ranked):
        c["selected"] = i == 0
    citations = [{"url": c["url"], "excerpt": c["excerpt"], "provider": c["provider"]}
                 for c in ranked if same_value(c["value"], top)]
    status = "known" if all(same_value(c["value"], top) for c in ranked) else "contested"
    return {"value": top, "status": status, "citations": citations, "candidates": ranked}


class Collector:
    """Candidates of one build: one per (field, page, value), first supporting excerpt."""

    def __init__(self, domain, retrieved_at):
        self.domain = domain
        self.retrieved_at = retrieved_at
        self.cands = {f: [] for f in support.FIELDS}
        self.seen = set()

    def _key(self, f, url, v):
        return (f, url, v.strip() if isinstance(v, str) else ("int", v))

    def add(self, f, v, url, excerpt, provider, kind, pub):
        k = self._key(f, url, v)
        if k in self.seen:
            return
        self.seen.add(k)
        self.cands[f].append({"value": v.strip() if isinstance(v, str) else v, "url": url,
                              "excerpt": excerpt, "provider": provider, "kind": kind,
                              "published_at": pub, "retrieved_at": self.retrieved_at})

    def has(self, f, url, v):
        return self._key(f, url, v) in self.seen

    def add_page(self, url, text, provider, imported=False):
        kind, pub = page_meta(text, url, self.domain, imported)
        for sent in support.sentences(support.prose_of(text)):
            ex = support.collapse(sent).strip()
            if not ex or len(ex) > 500:
                continue
            for f in support.FIELDS:
                v = support.supported_value(f, ex, self.domain)
                if v is not None:
                    self.add(f, v, url, ex, provider, kind, pub)

    def add_research(self, structured, citations, pages, imported=False):
        """Research claims whose citation supports the claimed value (stage-1 §4)."""
        structured = structured if isinstance(structured, dict) else {}
        for c in citations:
            url, snippet, fld = c.get("url"), c.get("snippet"), c.get("field")
            f = (fld or "").lstrip("$").lstrip(".").split(".")[0].split("[")[0]
            if f not in support.FIELDS or not snippet or not url:
                continue
            claim = support.normalise_claim(f, structured.get(f))
            if claim is None:
                continue
            ex = support.collapse(snippet).strip()
            if support.is_header_line(ex):
                continue
            if url in pages and ex not in support.collapse(support.prose_of(pages[url])):
                continue
            v = support.supported_value(f, ex, self.domain)
            if v is None or v != claim or self.has(f, url, v):
                continue
            text = pages.get(url, "")
            kind, pub = page_meta(text, url, self.domain, imported) if text else (
                (None, None) if imported else page_meta("", url, self.domain))
            self.add(f, v, url, ex, "nimble", kind, pub)

    def fields(self):
        return {f: field_from_candidates(self.cands[f]) for f in support.FIELDS}
