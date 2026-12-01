"""Stage 3: learned_at, history, change feed, builds for as_of and /values, persistence."""
from __future__ import annotations

import copy
import json
import os
from datetime import date, datetime

import selection
import support

ALL_FIELDS = support.FIELDS + ["executives"]
STATE_FILE = os.environ.get("DOSSIER_STATE_FILE", "/data/state.json")


def _ts(v):
    return selection.parse_rfc3339(v)


def cand_key(f, c):
    return json.dumps([f, c.get("title"), c["value"], c["url"], c["provider"]], ensure_ascii=False)


def _same(a, b):
    if isinstance(a, list) or isinstance(b, list):
        return a == b
    if a is None or b is None:
        return a is b
    return selection.same_value(a, b)


def _entry_type(f, old, new):
    """change or correction for a differing selected value (Changes and corrections)."""
    ov, nv = old.get("value"), new.get("value")
    if f == "executives":
        om = {m["title"]: m for m in (ov or [])}
        nm = {m["title"]: m for m in (nv or [])}
        otf = {m["title"]: _member_tf(old, m["title"]) for m in (ov or [])}
        ntf = {m["title"]: _member_tf(new, m["title"]) for m in (nv or [])}
        diff = [t for t in support.TITLES if (t in om) != (t in nm)
                or (t in om and om[t]["name"] != nm[t]["name"])]
        for t in diff:
            if not (t in om and t in nm and otf[t] and ntf[t] and ntf[t] <= otf[t]):
                return "change"
        return "correction"
    otf, ntf = old.get("true_from"), new.get("true_from")
    if ov is not None and nv is not None and otf and ntf and ntf <= otf:
        return "correction"
    return "change"


def _member_tf(fv, title):
    for c in fv.get("candidates") or []:
        if c.get("title") == title and c.get("selected"):
            return c.get("true_from")
    return None


def _entry(kind, fv):
    return {"type": kind, "value": copy.deepcopy(fv.get("value")),
            "true_from": fv.get("true_from") if fv.get("value") is not None else None,
            "learned_at": fv.get("learned_at"),
            "citations": copy.deepcopy(fv.get("citations") or []) if fv.get("value") is not None else []}


def ensure(d):
    d.setdefault("history", {f: [] for f in ALL_FIELDS})
    for f in ALL_FIELDS:
        d["history"].setdefault(f, [])
    d.setdefault("builds", [])
    d.setdefault("cand_seen", {})
    d.setdefault("had_ready", bool(d.get("researched_at")))
    if "executives" not in d["fields"]:
        d["fields"]["executives"] = {"value": None, "status": "unknown", "citations": [],
                                     "candidates": [], "true_from": None, "learned_at": None}
    for f, fv in d["fields"].items():
        fv.setdefault("true_from", None)
        fv.setdefault("learned_at", d.get("researched_at") if fv.get("value") is not None else None)
        fv.setdefault("candidates", [])
        for c in fv["candidates"]:
            c.setdefault("true_from", None)
            c.setdefault("learned_at", c.get("retrieved_at"))


def commit_ready(st, d, fields, pages, stamp, spent):
    """Apply a ready build: learned_at, history, feed, build record."""
    ensure(d)
    prev = d["fields"]
    seen = d["cand_seen"]
    for f, fv in fields.items():
        for c in fv.get("candidates") or []:
            c["learned_at"] = seen.setdefault(cand_key(f, c), stamp)
    for p in pages:
        for c in p["cands"]:
            c["learned_at"] = seen.get(cand_key(c["field"], c), stamp)
    first = not d["had_ready"]
    for f in ALL_FIELDS:
        nv, ov = fields[f], prev.get(f) or {"value": None}
        if nv["value"] is None:
            nv["learned_at"] = None
        elif not first and _same(ov.get("value"), nv["value"]) and ov.get("learned_at"):
            nv["learned_at"] = ov["learned_at"]
        else:
            nv["learned_at"] = stamp
        if first:
            if nv["value"] is not None:
                d["history"][f].append(_entry("initial", nv))
            continue
        if _same(ov.get("value"), nv["value"]):
            continue
        if not d["history"][f] and ov.get("value") is None:
            kind = "change"
        else:
            kind = _entry_type(f, ov, nv)
        d["history"][f].append(_entry(kind, nv))
        st.feed_seq += 1
        st.feed.append({"seq": st.feed_seq, "domain": d["domain"], "field": f, "type": kind,
                        "from": copy.deepcopy(ov.get("value")), "to": copy.deepcopy(nv["value"]),
                        "true_from": nv.get("true_from") if nv["value"] is not None else None,
                        "learned_at": stamp})
    d["had_ready"] = True
    d["builds"].append({"time": stamp, "state": "ready", "spent": spent,
                        "fields": copy.deepcopy(fields), "researched_at": stamp, "pages": pages})


def record_failed(d, stamp, spent):
    ensure(d)
    d["builds"].append({"time": stamp, "state": "failed", "spent": spent})


def migrate(d):
    """An imported stage-1/2 dossier: one ready build at researched_at, initial history."""
    ensure(d)
    ra = d.get("researched_at")
    d["history"] = {f: [] for f in ALL_FIELDS}
    if ra is None:
        d["builds"] = []
        return
    for f in ALL_FIELDS:
        fv = d["fields"][f]
        fv["learned_at"] = ra if fv.get("value") is not None else None
        for c in fv.get("candidates") or []:
            c["learned_at"] = c.get("retrieved_at") or ra
            d["cand_seen"].setdefault(cand_key(f, c), c["learned_at"])
        if fv.get("value") is not None:
            d["history"][f].append(_entry("initial", fv))
    pages = {}
    for f in ALL_FIELDS:
        for c in d["fields"][f].get("candidates") or []:
            pages.setdefault(c["url"], {"url": c["url"], "true_from": c.get("true_from"),
                                        "cands": []})["cands"].append({"field": f, **c})
    d["builds"] = [{"time": ra, "state": "ready", "spent": d.get("spent_units", 0),
                    "fields": copy.deepcopy(d["fields"]), "researched_at": ra,
                    "pages": list(pages.values())}]
    d["had_ready"] = True


def builds_at(d, as_of):
    return [b for b in d.get("builds", []) if _ts(b["time"]) and _ts(b["time"]) <= as_of]


def as_of_view(d, as_of):
    bs = builds_at(d, as_of)
    ready = [b for b in bs if b["state"] == "ready"]
    if not ready:
        return None
    b = ready[-1]
    return {"dossier_id": d["dossier_id"], "domain": d["domain"], "state": "ready",
            "researched_at": b["researched_at"], "spent_units": sum(x.get("spent", 0) for x in bs),
            "fields": copy.deepcopy(b["fields"])}


def values_view(d, true_at: str, as_of):
    ready = [b for b in builds_at(d, as_of) if b["state"] == "ready"]
    if not ready:
        return None
    versions = {}  # url -> list of [true_from, end, cands]
    for b in ready:
        for p in b.get("pages") or []:
            vs = versions.setdefault(p["url"], [])
            tf = p.get("true_from")
            if tf is None:
                vs.clear()
            else:
                vs[:] = [v for v in vs if not (v[0] is not None and v[0] >= tf)]
                if vs:
                    last = vs[-1]
                    if last[1] is None or last[1] > tf:
                        last[1] = tf
            vs.append([tf, None, p["cands"]])
    holding = []
    for vs in versions.values():
        for tf, end, cands in vs:
            if tf is not None and tf <= true_at and (end is None or true_at < end):
                holding += cands
    out = {}
    for f in support.FIELDS:
        fv = selection.field_from_candidates([c for c in holding if c["field"] == f])
        out[f] = {"value": fv["value"], "true_from": fv["true_from"] if fv["value"] is not None else None,
                  "citations": fv["citations"]}
    ev = selection.exec_field([c for c in holding if c["field"] == "executives"])
    out["executives"] = {"value": ev["value"], "true_from": ev["true_from"], "citations": ev["citations"]}
    return out


def valid_date(v):
    if not isinstance(v, str) or not selection.DATE.match(v):
        return False
    try:
        date.fromisoformat(v)
        return True
    except ValueError:
        return False


def save(state_obj):
    try:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state_obj, fh, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, STATE_FILE)
    except OSError:
        pass


def load_saved():
    try:
        with open(STATE_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None
