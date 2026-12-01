"""Dossier service, stage 1 (stage-1.md). One process, one asyncio loop, one in-memory state."""
from __future__ import annotations

import asyncio
import copy
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import traceback
from datetime import datetime, timezone

from aiohttp import web

import providers as prov
import selection
import stage3
import support

FORMAT_VERSION = 1
STATE_VERSION = 3  # 2: stage-2 export; 1: stage-1 export (no candidates), accepted and migrated
BUILD_LIMIT = 280  # §8: a build ends ready or failed within 300 s


# ---------------------------------------------------------------------------------------------
# errors and JSON
class ApiError(Exception):
    def __init__(self, status, code, message=""):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message or code


def jresp(status, body):
    return web.Response(status=status, text=json.dumps(body, ensure_ascii=False),
                        content_type="application/json", charset="utf-8")


def err(status, code, message=""):
    return jresp(status, {"error": {"code": code, "message": message or code.replace("_", " ")}})


# ---------------------------------------------------------------------------------------------
# clock
RFC3339 = re.compile(r"^\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}:\d{2}(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$")


def parse_ts(v):
    if not isinstance(v, str):
        raise ApiError(400, "malformed_request", "now must be a string")
    if not RFC3339.match(v):
        raise ApiError(422, "validation_failed", "now must be RFC 3339 with an offset")
    try:
        return datetime.fromisoformat(v.replace("z", "Z").replace("Z", "+00:00"))
    except ValueError:
        raise ApiError(422, "validation_failed", "now is not a valid timestamp")


def fmt_ts(dt):
    return dt.isoformat() if dt is not None else None


# ---------------------------------------------------------------------------------------------
# passwords
def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${salt.hex()}${h.hex()}"


def check_password(pw: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, h = stored.split("$")
        got = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
                             dklen=len(bytes.fromhex(h)))
        return hmac.compare_digest(got, bytes.fromhex(h))
    except Exception:  # noqa: BLE001
        return False


async def in_thread(fn, *a):
    return await asyncio.get_running_loop().run_in_executor(None, fn, *a)


# ---------------------------------------------------------------------------------------------
# state
def unknown_fields():
    return {f: {"value": None, "status": "unknown", "citations": [], "candidates": [],
                "true_from": None, "learned_at": None} for f in stage3.ALL_FIELDS}


class State:
    def __init__(self, now=None):
        self.now = now  # None: follow system time
        self.users = {}  # id -> {id, email, password_hash, display_name}
        self.tokens = {}  # token -> user id
        self.dossiers = {}  # domain -> dossier dict
        self.idem = {}  # "user\x00key\x00method path" -> {"body": canon, "status", "response"}
        self.seq = 0
        self.feed = []
        self.feed_seq = 0

    def clock(self):
        if self.now is None:
            return datetime.now(timezone.utc).replace(microsecond=0)
        return self.now

    def next_id(self, prefix):
        self.seq += 1
        return f"{prefix}{self.seq}_{secrets.token_hex(3)}"

    def user_by_email(self, email):
        e = email.lower()
        return next((u for u in self.users.values() if u["email"].lower() == e), None)

    # export / import -----------------------------------------------------------------------
    def export(self):
        ds = {}
        for dom, d in self.dossiers.items():
            if d["state"] == "building":
                base = d["_before"]
                ds[dom] = {**{k: copy.deepcopy(v) for k, v in d.items() if not k.startswith("_")},
                           "state": base["state"], "spent_units": base["spent_units"]}
            else:
                ds[dom] = {k: copy.deepcopy(v) for k, v in d.items() if not k.startswith("_")}
        return {"version": STATE_VERSION, "now": fmt_ts(self.now), "seq": self.seq,
                "users": copy.deepcopy(list(self.users.values())), "tokens": dict(self.tokens),
                "dossiers": ds, "idem": copy.deepcopy(self.idem),
                "feed": copy.deepcopy(self.feed), "feed_seq": self.feed_seq}

    @classmethod
    def load(cls, s):
        if not isinstance(s, dict):
            raise ValueError("state must be an object")
        v = s.get("version")
        if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= STATE_VERSION:
            raise ValueError("unsupported state version")
        st = cls()
        now = s.get("now")
        st.now = datetime.fromisoformat(now) if now is not None else None
        seq = s.get("seq", 0)
        if not isinstance(seq, int):
            raise ValueError("seq")
        st.seq = seq
        users = s.get("users")
        if not isinstance(users, list):
            raise ValueError("users")
        for u in users:
            if not (isinstance(u, dict) and all(isinstance(u.get(k), str) for k in
                                                ("id", "email", "password_hash", "display_name"))):
                raise ValueError("user")
            st.users[u["id"]] = {k: u[k] for k in ("id", "email", "password_hash", "display_name")}
        toks = s.get("tokens")
        if not isinstance(toks, dict) or not all(isinstance(v, str) and v in st.users
                                                 for v in toks.values()):
            raise ValueError("tokens")
        st.tokens = dict(toks)
        ds = s.get("dossiers")
        if not isinstance(ds, dict):
            raise ValueError("dossiers")
        ids = set()
        for dom, d in ds.items():
            _check_dossier(dom, d, v)
            if d["dossier_id"] in ids:
                raise ValueError("duplicate dossier id")
            ids.add(d["dossier_id"])
            d = copy.deepcopy(d)
            if d["state"] not in ("ready", "failed"):
                d["state"] = "failed"
            d.setdefault("evidence", [])
            if v == 1:
                # stage-2 upgrade: candidates from the served text of the last ready build
                d["fields"] = (fields_from_evidence(dom, d["evidence"], d["researched_at"])
                               if d["researched_at"] is not None else unknown_fields())
            if v < 3:
                stage3.migrate(d)  # history: initial entries; one build at researched_at
            else:
                stage3.ensure(d)
            st.dossiers[dom] = d
        idem = s.get("idem")
        if not isinstance(idem, dict):
            raise ValueError("idem")
        for k, rec in idem.items():
            if not (isinstance(rec, dict) and isinstance(rec.get("response"), dict)
                    and isinstance(rec.get("status"), int) and "body" in rec
                    and (rec["body"] is None or isinstance(rec["body"], dict))
                    and len(k.split("\x00")) == 4):
                raise ValueError("idem record")
        st.idem = copy.deepcopy(idem)
        if v >= 3:
            feed, fs = s.get("feed"), s.get("feed_seq")
            if not isinstance(feed, list) or not _is_int(fs):
                raise ValueError("feed")
            st.feed, st.feed_seq = copy.deepcopy(feed), fs
        if len({u["email"].lower() for u in st.users.values()}) != len(st.users):
            raise ValueError("duplicate email")
        return st


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _check_dossier(dom, d, version=STATE_VERSION):
    """Raise ValueError unless d is a dossier this service could have exported (§10)."""
    if not isinstance(d, dict):
        raise ValueError("dossier")
    for k in ("dossier_id", "domain", "state", "fields", "spent_units", "researched_at"):
        if k not in d:
            raise ValueError("dossier field " + k)
    if not isinstance(d["dossier_id"], str) or not 1 <= len(d["dossier_id"]) <= 64:
        raise ValueError("dossier_id")
    if not isinstance(d["domain"], str) or d["domain"] != dom:
        raise ValueError("domain")
    try:
        if normalise_domain(dom) != dom:
            raise ValueError("domain not normalised")
    except ApiError:
        raise ValueError("domain")
    if d["state"] not in ("ready", "failed", "building"):
        raise ValueError("state")
    if not _is_int(d["spent_units"]) or d["spent_units"] < 0:
        raise ValueError("spent_units")
    ra = d["researched_at"]
    if ra is not None and not (isinstance(ra, str) and RFC3339.match(ra)):
        raise ValueError("researched_at")
    if "evidence" in d and not isinstance(d["evidence"], list):
        raise ValueError("evidence")
    fields = d["fields"]
    if not isinstance(fields, dict) or set(fields) != set(
            stage3.ALL_FIELDS if version >= 3 else support.FIELDS):
        raise ValueError("fields")
    for f, fv in fields.items():
        keys = {"value", "status", "citations"} | ({"candidates"} if version >= 2 else set())
        if version >= 3:
            keys = set(fv) if isinstance(fv, dict) and keys <= set(fv) else None
        if not isinstance(fv, dict) or set(fv) != keys:
            raise ValueError("field shape")
        v, status, cits = fv["value"], fv["status"], fv["citations"]
        if not isinstance(cits, list):
            raise ValueError("citations")
        cands = fv.get("candidates", [])
        if not isinstance(cands, list) or not all(
                isinstance(c, dict) and isinstance(c.get("url"), str)
                and isinstance(c.get("excerpt"), str) and "value" in c for c in cands):
            raise ValueError("candidates")
        if v is None:
            if status != "unknown" or cits or cands:
                raise ValueError("unknown field")
            continue
        if status not in (("known",) if version == 1 else ("known", "contested")) or not cits:
            raise ValueError("known field")
        if version >= 2 and not cands:
            raise ValueError("known field without candidates")
        if f in ("founded_year", "funding_total"):
            if not _is_int(v):
                raise ValueError("integer field")
        elif f == "headcount_range":
            if v not in support.RANGE_NAMES:
                raise ValueError("headcount_range")
        elif f == "executives":
            if not isinstance(v, list):
                raise ValueError("executives")
        elif not isinstance(v, str) or not v:
            raise ValueError("string field")
        for c in cits:
            if not (isinstance(c, dict) and isinstance(c.get("url"), str)
                    and isinstance(c.get("excerpt"), str) and 1 <= len(c["excerpt"]) <= 500
                    and c.get("provider") in ("nimble", "tavily")):
                raise ValueError("citation")


STATE = State()


# ---------------------------------------------------------------------------------------------
# request helpers
async def read_json(request, required=True):
    raw = await request.read()
    if not raw.strip():
        if required:
            raise ApiError(400, "malformed_request", "body is required")
        return None
    try:
        body = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ApiError(400, "malformed_request", "body is not valid JSON")
    return body


def need_object(body):
    if not isinstance(body, dict):
        raise ApiError(400, "malformed_request", "body must be a JSON object")
    return body


def auth(request):
    h = request.headers.get("Authorization", "")
    m = re.match(r"^Bearer\s+(\S+)\s*$", h)
    if not m or m.group(1) not in STATE.tokens or STATE.tokens[m.group(1)] not in STATE.users:
        raise ApiError(401, "unauthenticated", "a valid bearer token is required")
    return STATE.tokens[m.group(1)]


def idem_key(request):
    k = request.headers.get("Idempotency-Key")
    if k is None or k == "":
        raise ApiError(400, "missing_idempotency_key", "Idempotency-Key header is required")
    if len(k) > 255:
        raise ApiError(422, "validation_failed", "Idempotency-Key is 1 to 255 characters")
    return k


LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def normalise_domain(v):
    if not isinstance(v, str):
        raise ApiError(400, "malformed_request", "domain must be a string")
    d = v.strip().lower()
    if d.endswith("."):
        d = d[:-1]
    if d.startswith("www."):
        d = d[4:]
    labels = d.split(".")
    if len(d) > 253 or len(labels) < 2 or not all(LABEL.match(lb) for lb in labels):
        raise ApiError(422, "validation_failed", "domain is not a valid host name")
    return d


def summary(d):
    return {"dossier_id": d["dossier_id"], "domain": d["domain"], "state": d["state"]}


def full(d):
    return {"dossier_id": d["dossier_id"], "domain": d["domain"], "state": d["state"],
            "researched_at": d["researched_at"], "spent_units": d["spent_units"],
            "fields": copy.deepcopy(d["fields"])}


# ---------------------------------------------------------------------------------------------
# builds
def start_build(st: State, d, build_time):
    d["_before"] = {"state": d["state"], "spent_units": d["spent_units"]}
    d["state"] = "building"
    task = asyncio.get_running_loop().create_task(run_build(st, d, build_time))
    d["_task"] = task


def _current(st, d):
    return st is STATE and STATE.dossiers.get(d["domain"]) is d


async def run_build(st: State, d, build_time):
    ctx = {"ok_any": False, "urls": [], "pages": {}, "research": None, "research_task": None}
    try:
        await asyncio.wait_for(research_company(st, d, build_time, ctx), timeout=BUILD_LIMIT)
    except Exception:  # noqa: BLE001  timeout or provider trouble: decide from what was gathered
        traceback.print_exc(file=sys.stderr)
    rt = ctx["research_task"]
    if rt is not None and not rt.done():
        rt.cancel()
    try:
        result = decide_fields(d["domain"], ctx, fmt_ts(build_time))
    except Exception:  # noqa: BLE001
        traceback.print_exc(file=sys.stderr)
        result = None
    if not _current(st, d):
        return
    before = d.pop("_before", None) or {"spent_units": 0}
    d.pop("_task", None)
    spent = d["spent_units"] - before["spent_units"]
    if result is None:
        d["state"] = "failed"
        stage3.record_failed(d, fmt_ts(build_time), spent)
        persist()
        return
    fields, evidence, pages = result
    stage3.commit_ready(st, d, fields, pages, fmt_ts(build_time), spent)
    d["fields"] = fields
    d["evidence"] = evidence
    d["researched_at"] = fmt_ts(build_time)
    d["state"] = "ready"
    persist()


async def research_company(st: State, d, build_time, ctx):
    """Gather evidence into ctx; decide_fields(ctx) turns whatever was gathered into fields."""
    domain = d["domain"]

    def spend(c):
        d["spent_units"] += c

    budget = prov.Budget(spend)
    research_task = asyncio.ensure_future(prov.research(budget, domain))
    ctx["research_task"] = research_task
    await asyncio.sleep(0)  # let research reserve its units first
    name = support.company_name(domain)
    # Every search costs 1 unit (lite), so all of them run up front: the domain, the name, and
    # one worded for each field. Rendered extracts cost 3 units, so the budget may not cover
    # every page they find: extract the company's own-host pages first (highest authority, they
    # decide selection), then pages research cites, then the rest in search order (ruling R2).
    queries = [domain, name] + [f"{name} {FIELD_QUERY[f]}" for f in support.FIELDS]
    queries = [q for i, q in enumerate(queries) if q not in queries[:i] and (i == 0 or q != domain)]
    results = await asyncio.gather(*(prov.search(budget, q) for q in queries))
    ok3, rr = await research_task
    # rank of each URL: its best position in any search's results (research-cited pages rank 0),
    # so every field-worded search gets its top pages extracted before any search's tail; within
    # a rank, own-host pages first (highest authority), then research-cited ones.
    best = {}
    for ok, r in results:
        if ok:
            ctx["ok_any"] = True
            for i, item in enumerate(r.results[:10]):
                if item.url:
                    best[item.url] = min(best.get(item.url, i), i)
    cited = []
    if ok3:
        ctx["ok_any"] = True
        ctx["research"] = rr
        cited = [c.url for c in rr.citations if c.url]
        for u in cited:
            best[u] = 0
    urls = ctx["urls"]
    pool = sorted(best, key=lambda u: (best[u], 0 if selection.norm_host(u) == domain else 1,
                                       0 if u in cited else 1, u))
    urls.extend(pool)
    sem = asyncio.Semaphore(8)
    pages = ctx["pages"]

    async def get(url):
        async with sem:
            ok, r = await prov.extract(budget, url)
        if ok and r.documents:
            ctx["ok_any"] = True
            pages[url] = r.documents[0].content or ""

    await asyncio.gather(*(get(u) for u in urls))


FIELD_QUERY = {"founded_year": "founded established", "funding_total": "raised funding total",
               "hq_city": "headquartered in", "ceo": "CEO chief executive",
               "headcount_range": "employees headcount", "legal_name": "legal name registered"}


def decide_fields(domain, ctx, stamp):
    """Fields and raw evidence from what a build gathered, or None when no call succeeded."""
    if not ctx["ok_any"]:
        return None
    urls, pages, rr = list(ctx["urls"]), dict(ctx["pages"]), ctx["research"]
    evidence = [{"url": u, "provider": "nimble", "method": "extract", "received_at": stamp,
                 "text": pages[u]} for u in urls if u in pages]
    col = selection.Collector(domain, stamp)
    for u in urls:
        if u in pages:
            col.add_page(u, pages[u], "nimble")
    if rr is not None:
        structured = rr.structured if isinstance(rr.structured, dict) else {}
        cits = [{"url": c.url, "snippet": c.snippet, "field": c.field} for c in rr.citations]
        evidence.append({"url": None, "provider": "nimble", "method": "research",
                         "received_at": stamp, "structured": structured, "citations": cits})
        col.add_research(structured, cits, pages)
    return col.fields(), evidence, col.pages()


def fields_from_evidence(domain, evidence, retrieved_at):
    """Candidates re-derived from a stage-1 dossier's stored served text (stage-2 upgrade)."""
    col = selection.Collector(domain, retrieved_at)
    pages = {e["url"]: e.get("text") or "" for e in evidence
             if isinstance(e, dict) and e.get("method") == "extract" and isinstance(e.get("url"), str)}
    for e in evidence:
        if isinstance(e, dict) and e.get("method") == "extract" and e.get("url") in pages:
            col.add_page(e["url"], pages[e["url"]], e.get("provider") or "nimble", imported=True)
    for e in evidence:
        if isinstance(e, dict) and e.get("method") == "research":
            cits = [c for c in (e.get("citations") or []) if isinstance(c, dict)]
            col.add_research(e.get("structured"), cits, pages, imported=True)
    return col.fields()


# ---------------------------------------------------------------------------------------------
# handlers
async def health(request):
    return jresp(200, {"status": "ok"})


def _validate_fixture(body):
    body = need_object(body)
    if "now" not in body:
        raise ApiError(422, "validation_failed", "now is required")
    now = parse_ts(body["now"])
    users = body.get("users", [])
    if not isinstance(users, list):
        raise ApiError(400, "malformed_request", "users must be a list")
    seen_e, seen_id = set(), set()
    for u in users:
        if not isinstance(u, dict):
            raise ApiError(400, "malformed_request", "each user must be an object")
        for k in ("id", "email", "password", "display_name"):
            if k not in u:
                raise ApiError(422, "validation_failed", f"user {k} is required")
            if not isinstance(u[k], str):
                raise ApiError(400, "malformed_request", f"user {k} must be a string")
        if u["email"].lower() in seen_e or u["id"] in seen_id:
            raise ApiError(422, "validation_failed", "duplicate user")
        seen_e.add(u["email"].lower())
        seen_id.add(u["id"])
    return now, users


async def reset(request):
    global STATE
    now, users = _validate_fixture(await read_json(request))
    hashes = await asyncio.gather(*(in_thread(hash_password, u["password"]) for u in users))
    st = State(now)
    for u, h in zip(users, hashes):
        st.users[u["id"]] = {"id": u["id"], "email": u["email"], "password_hash": h,
                             "display_name": u["display_name"]}
    _cancel_builds(STATE)
    STATE = st
    return web.Response(status=204)


def _cancel_builds(st):
    for d in st.dossiers.values():
        t = d.get("_task")
        if t is not None and not t.done():
            t.cancel()


async def set_clock(request):
    body = need_object(await read_json(request))
    if "now" not in body:
        raise ApiError(422, "validation_failed", "now is required")
    now = parse_ts(body["now"])
    if now < STATE.clock():
        raise ApiError(422, "validation_failed", "now is earlier than the clock")
    STATE.now = now
    return web.Response(status=204)


EMAIL = re.compile(r"^[^@\s]+@[^@\s]+$")


def _str_field(body, k):
    if k not in body:
        raise ApiError(422, "validation_failed", f"{k} is required")
    if not isinstance(body[k], str):  # null included: a field of the wrong JSON type (§5)
        raise ApiError(400, "malformed_request", f"{k} must be a string")
    return body[k]


def _issue(st, uid):
    tok = secrets.token_urlsafe(32)
    st.tokens[tok] = uid
    return tok


async def signup(request):
    body = need_object(await read_json(request))
    email = _str_field(body, "email")
    pw = _str_field(body, "password")
    name = _str_field(body, "display_name")
    if not EMAIL.match(email):
        raise ApiError(422, "validation_failed", "email must be local@domain")
    if len(pw) < 8:
        raise ApiError(422, "validation_failed", "password is at least 8 characters")
    if not name or len(name) > 100:
        raise ApiError(422, "validation_failed", "display_name is 1 to 100 characters")
    if STATE.user_by_email(email):
        raise ApiError(409, "email_taken", "email already registered")
    h = await in_thread(hash_password, pw)
    st = STATE
    if st.user_by_email(email):
        raise ApiError(409, "email_taken", "email already registered")
    uid = "u_" + secrets.token_hex(6)
    st.users[uid] = {"id": uid, "email": email, "password_hash": h, "display_name": name}
    return jresp(201, {"user_id": uid, "display_name": name, "token": _issue(st, uid)})


async def login(request):
    body = need_object(await read_json(request))
    email = _str_field(body, "email")
    pw = _str_field(body, "password")
    st = STATE
    u = st.user_by_email(email)
    if not u or not await in_thread(check_password, pw, u["password_hash"]):
        raise ApiError(401, "unauthenticated", "wrong email or password")
    if STATE is not st or u["id"] not in st.users:
        raise ApiError(401, "unauthenticated", "wrong email or password")
    return jresp(200, {"user_id": u["id"], "display_name": u["display_name"],
                       "token": _issue(st, u["id"])})


def _replay(uid, key, request, canon):
    """Resolve a claimed key: returns a response for a replay, raises 409, or None."""
    rk = "\x00".join([uid, key, request.method, request.path])
    rec = STATE.idem.get(rk)
    if rec is None:
        return rk, None
    if rec["body"] != canon:
        raise ApiError(409, "idempotency_key_reuse", "key already used with a different body")
    return rk, jresp(200, rec["response"])


async def create_dossier(request):
    uid = auth(request)
    key = idem_key(request)
    body = need_object(await read_json(request))
    canon = {"domain": body["domain"]} if "domain" in body else {}
    uid = auth(request)  # state may have been replaced while the body was read
    rk, rep = _replay(uid, key, request, canon)
    if rep is not None:
        return rep
    if "domain" not in body:
        raise ApiError(422, "validation_failed", "domain is required")
    domain = normalise_domain(body["domain"])  # null or non-string: 400 (§5)
    st = STATE
    d = st.dossiers.get(domain)
    if d is None:
        # "failed" is only the pre-build baseline that start_build saves in _before: an export
        # taken during the first build must show the dossier "failed" with every field unknown
        # (§10, last paragraph). start_build sets "building" before anyone can read it.
        d = {"dossier_id": st.next_id("d_"), "domain": domain, "state": "failed",
             "researched_at": None, "spent_units": 0, "fields": unknown_fields(), "evidence": []}
        st.dossiers[domain] = d
        start_build(st, d, st.clock())
        status, resp = 202, summary(d)
    else:
        status, resp = 200, summary(d)
    st.idem[rk] = {"body": canon, "status": status, "response": resp}
    return jresp(status, resp)


async def refresh(request):
    uid = auth(request)
    key = idem_key(request)
    await request.read()  # any body is ignored
    uid = auth(request)
    rk, rep = _replay(uid, key, request, None)
    if rep is not None:
        return rep
    domain = normalise_domain(request.match_info["domain"])
    st = STATE
    d = st.dossiers.get(domain)
    if d is None:
        raise ApiError(404, "not_found", "no dossier for this domain")
    if d["state"] != "building":
        start_build(st, d, st.clock())
    resp = summary(d)
    st.idem[rk] = {"body": None, "status": 202, "response": resp}
    return jresp(202, resp)


def wants_html(request):
    return "text/html" in request.headers.get("Accept", "")


async def ui(request):
    return web.Response(text=UI_HTML, content_type="text/html", charset="utf-8",
                        headers={"Cache-Control": "no-store"})


def persist():
    stage3.save(STATE.export())


def _as_of_param(request, required=False):
    v = request.query.get("as_of")
    if v is None:
        return None
    dt = selection.parse_rfc3339(v)
    if dt is None or not RFC3339.match(v):
        raise ApiError(422, "validation_failed", "as_of must be RFC 3339 with an offset")
    return dt


def _dossier_or_404(request):
    domain = normalise_domain(request.match_info["domain"])
    d = STATE.dossiers.get(domain)
    if d is None:
        raise ApiError(404, "not_found", "no dossier for this domain")
    stage3.ensure(d)
    return d


async def get_values(request):
    auth(request)
    true_at = request.query.get("true_at")
    if not stage3.valid_date(true_at):
        raise ApiError(422, "validation_failed", "true_at must be YYYY-MM-DD")
    as_of = _as_of_param(request)
    d = _dossier_or_404(request)
    at = as_of or STATE.clock()
    out = stage3.values_view(d, true_at, at)
    if out is None:
        raise ApiError(404, "not_found", "no ready build at or before as_of")
    return jresp(200, {"domain": d["domain"], "true_at": true_at, "as_of": fmt_ts(at), "fields": out})


async def get_history(request):
    auth(request)
    d = _dossier_or_404(request)
    return jresp(200, {"domain": d["domain"], "fields": copy.deepcopy(d["history"])})


async def get_changes(request):
    auth(request)
    since = _int_param(request, "since", 0, 0)
    limit = _int_param(request, "limit", 50, 1, 200)
    items = [e for e in STATE.feed if e["seq"] > since]
    return jresp(200, {"changes": items[:limit], "has_more": len(items) > limit})


async def get_dossier(request):
    if wants_html(request):
        return await ui(request)
    auth(request)
    if "as_of" in request.query:
        as_of = _as_of_param(request)
        d = _dossier_or_404(request)
        view = stage3.as_of_view(d, as_of)
        if view is None:
            raise ApiError(404, "not_found", "no ready build at or before as_of")
        return jresp(200, view)
    domain = normalise_domain(request.match_info["domain"])
    d = STATE.dossiers.get(domain)
    if d is None:
        raise ApiError(404, "not_found", "no dossier for this domain")
    return jresp(200, full(d))


def _int_param(request, name, default, lo, hi=None):
    v = request.query.get(name)
    if v is None:
        return default
    if not re.fullmatch(r"[0-9]+", v):
        raise ApiError(422, "validation_failed", f"{name} must be plain decimal digits")
    n = int(v)
    if n < lo or (hi is not None and n > hi):
        raise ApiError(422, "validation_failed", f"{name} is out of range")
    return n


async def list_dossiers(request):
    auth(request)
    limit = _int_param(request, "limit", 50, 1, 200)
    offset = _int_param(request, "offset", 0, 0)
    q = request.query.get("q", "")
    ql = q.lower()
    items = []
    for dom in sorted(STATE.dossiers):
        d = STATE.dossiers[dom]
        ln = d["fields"]["legal_name"]["value"]
        if ql and ql not in dom.lower() and not (isinstance(ln, str) and ql in ln.lower()):
            continue
        items.append({"dossier_id": d["dossier_id"], "domain": dom, "state": d["state"],
                      "legal_name": ln, "researched_at": d["researched_at"],
                      "spent_units": d["spent_units"]})
    page = items[offset:offset + limit]
    return jresp(200, {"dossiers": page, "has_more": offset + limit < len(items)})


async def export_state(request):
    return jresp(200, {"track": "dossier", "format_version": FORMAT_VERSION,
                       "state": STATE.export()})


async def import_state(request):
    global STATE
    body = need_object(await read_json(request))
    if body.get("track") != "dossier":
        raise ApiError(422, "validation_failed", "track must be dossier")
    fv = body.get("format_version")
    if not isinstance(fv, int) or isinstance(fv, bool) or not 1 <= fv <= FORMAT_VERSION:
        raise ApiError(422, "validation_failed", "unsupported format_version")
    try:
        st = State.load(body.get("state"))
    except (ValueError, TypeError, KeyError, AttributeError):
        raise ApiError(422, "validation_failed", "invalid state")
    st.now = STATE.now  # import does not change the clock
    _cancel_builds(STATE)
    STATE = st
    return web.Response(status=204)


@web.middleware
async def errors(request, handler):
    try:
        resp = await handler(request)
        if request.method == "POST" and resp.status < 400:
            persist()  # stage 3: state survives an abrupt restart
        return resp
    except ApiError as e:
        return err(e.status, e.code, e.message)
    except web.HTTPException as e:
        if e.status == 405:
            return err(405, "method_not_allowed", "method not allowed")
        if e.status == 404:
            return err(404, "not_found", "no such resource")
        return err(e.status if e.status >= 400 else 400, "malformed_request", e.reason)
    except Exception:  # noqa: BLE001  never a 5xx (§5); log so a bug is not mistaken for a client error
        traceback.print_exc(file=sys.stderr)
        return err(400, "malformed_request", "request could not be processed")


UI_HTML = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui.html"),
               encoding="utf-8").read()


def make_app():
    app = web.Application(middlewares=[errors], client_max_size=16 * 1024 * 1024)
    app.add_routes([
        web.get("/health", health),
        web.get("/", ui),
        web.get("/signup", ui),
        web.get("/login", ui),
        web.get("/contested", ui),
        web.get("/dossiers/{domain}/evidence", ui),
        web.post("/_test/reset", reset),
        web.post("/_test/clock", set_clock),
        web.get("/_test/export", export_state),
        web.post("/_test/import", import_state),
        web.post("/auth/signup", signup),
        web.post("/auth/login", login),
        web.post("/dossiers", create_dossier),
        web.get("/dossiers", list_dossiers),
        web.get("/dossiers/{domain}", get_dossier),
        web.post("/dossiers/{domain}/refresh", refresh),
        web.get("/dossiers/{domain}/values", get_values),
        web.get("/dossiers/{domain}/history", get_history),
        web.get("/changes", get_changes),
    ])
    return app


def restore():
    global STATE
    saved = stage3.load_saved()
    if saved:
        try:
            STATE = State.load(saved)
        except Exception:  # noqa: BLE001
            traceback.print_exc(file=sys.stderr)


if __name__ == "__main__":
    restore()
    web.run_app(make_app(), host="0.0.0.0", port=int(os.environ.get("PORT", "8080")),
                print=None, backlog=512, access_log=None)
