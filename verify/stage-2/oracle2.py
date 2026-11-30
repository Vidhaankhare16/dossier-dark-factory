"""Stage-2 oracle: page kind, publication time, candidates and the selection rule (stage-2.md)."""
import datetime as dt
import os
import re
import sys
from urllib.parse import urlparse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stage-1"))
import oracle as o  # noqa: E402

AUTH = {"own": 0, "filing": 0, "news": 1, "aggregator": 2, None: 2}
PROV = {"nimble": 0, "tavily": 1, "kernel": 2, "browserbase": 3}
RFC = re.compile(r"^\d{4}-\d\d-\d\d[Tt]\d\d:\d\d:\d\d(\.\d+)?([Zz]|[+-]\d\d:\d\d)$")


def norm_host(url):
    h = (urlparse(url).hostname or "").strip().lower()
    if h.endswith("."):
        h = h[:-1]
    if h.startswith("www."):
        h = h[4:]
    return h


def kind_of(page, domain):
    k = page.get("kind")
    if k in ("own", "filing", "news", "aggregator"):
        return k
    return "own" if norm_host(page["url"]) == domain else "aggregator"


def parse_pub(s):
    if not isinstance(s, str) or not RFC.match(s):
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00").replace("z", "+00:00"))
    except ValueError:
        return None


def rank_key(c):
    """c: dict with value, url, provider, kind, published_at (str or None)."""
    pub = parse_pub(c.get("published_at"))
    v = c["value"]
    vkey = (0, v, "") if isinstance(v, int) else (1, 0, str(v).strip())
    return (AUTH.get(c.get("kind"), 2), 0 if pub else 1, -(pub.timestamp()) if pub else 0,
            c["url"], PROV.get(c.get("provider"), 9), vkey)


def evidence_pages(company, epoch=0):
    cited = {e["url"] for e in (company.get("research") or {}).get("nimble", {}).get(str(epoch), [])}
    return [p for p in company["pages"] if epoch in p.get("epochs", [0])
            and (p.get("searchable", True) or p["url"] in cited)]


def expected_candidates(company, epoch=0):
    """field -> list of {value,url,kind,published_at,excerpt} ranked (provider assumed nimble)."""
    d = company["domain"]
    out = {f: [] for f in o.FIELDS}
    for p in evidence_pages(company, epoch):
        seen = set()
        for s in o.prose_sentences(p.get("text", "")):
            for f in o.FIELDS:
                v = o.supported_value(s, f, d)
                if v is not None and (f, v) not in seen:
                    seen.add((f, v))
                    out[f].append({"value": v, "url": p["url"], "kind": kind_of(p, d),
                                   "published_at": p.get("published_at") if parse_pub(p.get("published_at")) else None,
                                   "provider": "nimble", "excerpt": s})
    for f in o.FIELDS:
        out[f].sort(key=rank_key)
    return out


def status_of(cands):
    vals = {json_key(c["value"]) for c in cands}
    return "unknown" if not cands else ("known" if len(vals) == 1 else "contested")


def json_key(v):
    return ("i", v) if isinstance(v, int) else ("s", str(v).strip())
