"""Sealed stage-1 acceptance suite (auditor). Written from stage-1.md and the ledger only.

Env: SVC (service base URL), MOCK (mock web base URL), MOCK_ADMIN_TOKEN, CORPUS (corpus dir served
by the mock), LABELS (optional hand labels json), RESULTS (optional path for measurement json).
"""
import concurrent.futures as cf
import datetime as dt
import glob
import json
import os
import re
import time
import uuid

import pytest
import requests

import oracle as o

SVC = os.environ.get("SVC", "http://127.0.0.1:9302")
MOCK = os.environ.get("MOCK", "http://127.0.0.1:9301")
ADMIN = os.environ.get("MOCK_ADMIN_TOKEN", "local-admin")
CORPUS = os.environ.get("CORPUS", os.path.join(os.path.dirname(__file__), "corpus", "adversarial"))
LABELS = os.environ.get("LABELS")
RESULTS = os.environ.get("RESULTS")
T0 = "2026-03-01T09:00:00+00:00"
PW = "correct horse"
USERS = [{"id": "u_ada", "email": "ada@example.com", "password": PW, "display_name": "Ada"},
         {"id": "u_bob", "email": "bob@example.com", "password": PW, "display_name": "Bob"}]
FIX = {"now": T0, "users": USERS}
COMPANIES = {}
for _f in sorted(glob.glob(os.path.join(CORPUS, "*.json"))):
    _c = json.load(open(_f, encoding="utf-8"))
    if isinstance(_c, dict) and "domain" in _c and "pages" in _c:
        COMPANIES[_c["domain"]] = _c
ALL_PAGES = [p for c in COMPANIES.values() for p in c["pages"]]
DOMAINS = sorted(COMPANIES)
D1 = DOMAINS[0]
MEASURE = {}


# ---------------------------------------------------------------- helpers
def check_error(r, status, code):
    assert r.status_code == status, (r.status_code, r.text[:300])
    b = r.json()
    assert isinstance(b.get("error"), dict) and b["error"].get("code") == code, b
    assert isinstance(b["error"].get("message"), str)


def call(method, path, timeout=5, **kw):
    t = time.time()
    r = requests.request(method, SVC + path, timeout=timeout, **kw)
    assert r.status_code < 500, (method, path, r.status_code, r.text[:300])
    assert time.time() - t < timeout
    if r.status_code >= 400:
        b = r.json()
        assert isinstance(b.get("error", {}).get("code"), str) and isinstance(b["error"].get("message"), str), r.text
    return r


def admin(path, body):
    r = requests.post(MOCK + path, json=body, headers={"X-Mock-Admin": ADMIN}, timeout=10)
    assert r.status_code == 204, (path, r.status_code, r.text)


def mlog():
    return requests.get(MOCK + "/_mock/log", headers={"X-Mock-Admin": ADMIN}, timeout=10).json()["calls"]


def reset(fix=None):
    r = call("POST", "/_test/reset", json=fix or FIX, timeout=10)
    assert r.status_code == 204, r.text
    admin("/_mock/reset", {"epoch": 0})


def login(email="ada@example.com"):
    r = call("POST", "/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def auth(tok, key=None):
    h = {"Authorization": "Bearer " + tok}
    if key is not None:
        h["Idempotency-Key"] = key
    return h


def key():
    return "k-" + uuid.uuid4().hex


def create(tok, domain, k=None):
    return call("POST", "/dossiers", json={"domain": domain}, headers=auth(tok, k or key()))


def wait(tok, domain, limit=12.0):
    t = time.time()
    while True:
        r = call("GET", "/dossiers/" + domain, headers=auth(tok))
        assert r.status_code == 200, r.text
        b = r.json()
        if b["state"] != "building":
            return b, time.time() - t
        assert time.time() - t < limit, "build still running after %.0fs" % limit
        time.sleep(0.2)


def ts(s):
    assert isinstance(s, str) and re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)$", s), s
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def served_texts(calls, url, provider):
    out = []
    for c in calls:
        if c.get("provider") != provider or c.get("status") != 200:
            continue
        for s in c.get("served") or []:
            if s.get("url") == url:
                out.append(o.collapse(s.get("text") or ""))
    return out


def prose_of(url):
    # a page may be served as its `text` or (unrendered extract) its `static_text`
    return [o.collapse(p.get(k) or "") for p in ALL_PAGES if p["url"] == url for k in ("text", "static_text") if p.get(k) is not None]


def check_field_shape(f, name):
    assert set(f) >= {"value", "status", "citations"}, f
    if f["value"] is None:
        assert f["status"] == "unknown" and f["citations"] == [], (name, f)
        return
    assert f["status"] in (("known", "contested") if os.environ.get("STAGE") == "2" else ("known",)) and len(f["citations"]) >= 1, (name, f)
    if name in ("founded_year", "funding_total"):
        assert type(f["value"]) is int, (name, f)
    else:
        assert isinstance(f["value"], str) and f["value"] == f["value"].strip(), (name, f)
    if name == "headcount_range":
        assert f["value"] in [r[2] for r in o.RANGES] + ["10001+"], f
    for c in f["citations"]:
        assert set(c) >= {"url", "excerpt", "provider"} and c["provider"] in ("nimble", "tavily"), c
        assert 1 <= len(c["excerpt"]) <= 500, c


def check_dossier_shape(b, domain):
    assert set(b) >= {"dossier_id", "domain", "state", "researched_at", "spent_units", "fields"}, b
    assert isinstance(b["dossier_id"], str) and 0 < len(b["dossier_id"]) <= 64
    assert b["domain"] == domain and b["state"] in ("building", "ready", "failed")
    assert set(b["fields"]) == set(o.FIELDS), b["fields"].keys()
    assert type(b["spent_units"]) is int and b["spent_units"] >= 0
    if b["researched_at"] is not None:
        ts(b["researched_at"])
    for n in o.FIELDS:
        check_field_shape(b["fields"][n], n)


def check_citations(b, domain, calls):
    """Ledger 1, 11, 13: every citation was served by that provider for that url, from prose, and supports."""
    for n in o.FIELDS:
        f = b["fields"][n]
        for c in f["citations"]:
            ex = o.collapse(c["excerpt"]).strip()
            st = served_texts(calls, c["url"], c["provider"])
            assert any(ex in s for s in st), ("citation not served by provider", n, c)
            pr = prose_of(c["url"])
            if pr:
                assert any(ex in p for p in pr), ("citation not from prose", n, c)
            assert o.supports(c["excerpt"], n, f["value"], domain), ("excerpt does not support value", n, f["value"], c)


def check_calls(calls, domain, spent):
    """Ledger 2, 12, 23."""
    total = sum(c.get("cost", 0) for c in calls)
    assert total <= 80, ("build spent more than 80 units", total)
    assert spent == total, ("spent_units != provider call log", spent, total)
    ok_search = [c for c in calls if c["method"] == "search" and c.get("status") == 200]
    exact = [c for c in ok_search if c.get("query") == domain]
    assert len(exact) == 1, ("successful searches with query == normalised domain", [c.get("query") for c in ok_search])
    for c in calls:
        if c["method"] == "research":
            assert domain in (c.get("query") or ""), c.get("query")
            assert c.get("fields") == sorted(o.FIELDS), c.get("fields")
        if c["method"] == "extract" and c["provider"] == "nimble":
            per = (1, 3) if os.environ.get("STAGE") == "2" else (1,)  # stage 2 permits render (3/URL)
            assert c.get("cost") in [p * len(c.get("urls") or []) for p in per] or c.get("status") != 200, ("nimble extract cost implies render", c)


@pytest.fixture
def ada():
    reset()
    return login()


# ---------------------------------------------------------------- 3.2 health
def test_health_no_provider_call():
    reset()
    r = call("GET", "/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}
    assert mlog() == []


# ---------------------------------------------------------------- 3.3 reset
def test_reset_replaces_state(ada):
    r = call("POST", "/auth/signup", json={"email": "carl@example.com", "password": PW, "display_name": "Carl"})
    assert r.status_code == 201
    k = key()
    assert create(ada, D1, k).status_code == 202
    wait(ada, D1)
    reset()
    assert call("POST", "/auth/login", json={"email": "carl@example.com", "password": PW}).status_code == 401
    tok = login()
    check_error(call("GET", "/dossiers/" + D1, headers=auth(tok)), 404, "not_found")
    assert call("GET", "/dossiers", headers=auth(tok)).json() == {"dossiers": [], "has_more": False}
    # idempotency records gone: same key, other body is a first use
    r = create(tok, DOMAINS[1], k)
    assert r.status_code == 202, r.text


def test_reset_old_token_invalid(ada):
    reset()
    check_error(call("GET", "/dossiers", headers=auth(ada)), 401, "unauthenticated")


def test_reset_duplicate_email_changes_nothing(ada):
    bad = {"now": "2026-05-01T00:00:00+00:00", "users": [
        {"id": "u_x", "email": "x@example.com", "password": PW, "display_name": "X"},
        {"id": "u_y", "email": "x@example.com", "password": PW, "display_name": "Y"}]}
    check_error(call("POST", "/_test/reset", json=bad, timeout=10), 422, "validation_failed")
    assert call("GET", "/dossiers", headers=auth(ada)).status_code == 200
    # clock unchanged: an earlier time than 2026-05 still accepted
    assert call("POST", "/_test/clock", json={"now": "2026-03-01T09:00:01+00:00"}).status_code == 204


def test_reset_missing_now_is_422():
    reset()
    check_error(call("POST", "/_test/reset", json={"users": []}, timeout=10), 422, "validation_failed")


def test_reset_during_running_build():
    reset()
    tok = login()
    admin("/_mock/faults", {"provider": "nimble", "methods": ["search", "extract", "research"], "mode": "delay", "seconds": 3})
    admin("/_mock/faults", {"provider": "tavily", "methods": ["search", "extract"], "mode": "delay", "seconds": 3})
    assert create(tok, D1).status_code == 202
    time.sleep(0.5)
    r = call("POST", "/_test/reset", json=FIX, timeout=10)
    assert r.status_code == 204
    tok = login()
    time.sleep(8)
    check_error(call("GET", "/dossiers/" + D1, headers=auth(tok)), 404, "not_found")
    assert call("GET", "/dossiers", headers=auth(tok)).json()["dossiers"] == []
    admin("/_mock/reset", {"epoch": 0})


def test_seeded_user_ids():
    reset()
    r = call("POST", "/auth/login", json={"email": "bob@example.com", "password": PW})
    assert r.status_code == 200 and r.json()["user_id"] == "u_bob" and r.json()["display_name"] == "Bob"
    assert isinstance(r.json()["token"], str) and r.json()["token"]


# ---------------------------------------------------------------- 3.4 clock
def test_clock_rules(ada):
    check_error(call("POST", "/_test/clock", json={"now": "2026-03-01T08:59:59+00:00"}), 422, "validation_failed")
    # equal time is not earlier
    assert call("POST", "/_test/clock", json={"now": "2026-03-01T10:00:00+01:00"}).status_code == 204
    check_error(call("POST", "/_test/clock", json={"now": "2026-03-01T10:00:00"}), 422, "validation_failed")
    check_error(call("POST", "/_test/clock", json={"now": "yesterday"}), 422, "validation_failed")
    check_error(call("POST", "/_test/clock", json={}), 422, "validation_failed")
    check_error(call("POST", "/_test/clock", json={"now": 5}), 400, "malformed_request")
    check_error(call("POST", "/_test/clock", data="{", headers={"Content-Type": "application/json"}), 400, "malformed_request")
    t1 = "2026-03-02T12:00:00+00:00"
    assert call("POST", "/_test/clock", json={"now": t1, "extra": 1}).status_code == 204
    r = create(ada, D1)
    assert r.status_code == 202
    assert call("POST", "/_test/clock", json={"now": "2026-03-05T00:00:00+00:00"}).status_code == 204
    b, _ = wait(ada, D1)
    if b["state"] == "ready":
        assert ts(b["researched_at"]) == ts(t1), b["researched_at"]
    # rejected earlier time changed nothing: a time between t1 and 03-05 is still earlier
    check_error(call("POST", "/_test/clock", json={"now": "2026-03-04T00:00:00+00:00"}), 422, "validation_failed")


def test_clock_stands_still(ada):
    create(ada, D1)
    b1, _ = wait(ada, D1)
    time.sleep(1.2)
    r = call("POST", "/dossiers/%s/refresh" % D1, headers=auth(ada, key()))
    assert r.status_code == 202
    b2, _ = wait(ada, D1)
    if b1["state"] == b2["state"] == "ready":
        assert b1["researched_at"] == b2["researched_at"] or ts(b1["researched_at"]) == ts(b2["researched_at"])


# ---------------------------------------------------------------- 6 auth
def test_signup_login_rules():
    reset()
    r = call("POST", "/auth/signup", json={"email": "a@example.com", "password": "12345678", "display_name": "A" * 100})
    assert r.status_code == 201
    b = r.json()
    assert set(b) >= {"user_id", "display_name", "token"} and b["display_name"] == "A" * 100 and len(b["user_id"]) <= 64
    check_error(call("POST", "/auth/signup", json={"email": "a@example.com", "password": "12345678", "display_name": "A"}), 409, "email_taken")
    for body in [{"email": "b@example.com", "password": "1234567", "display_name": "B"},
                 {"email": "noatsign", "password": PW, "display_name": "B"},
                 {"email": "b@", "password": PW, "display_name": "B"},
                 {"email": "@example.com", "password": PW, "display_name": "B"},
                 {"email": "b@example.com", "password": PW, "display_name": ""},
                 {"email": "b@example.com", "password": PW, "display_name": "B" * 101},
                 {"password": PW, "display_name": "B"}]:
        check_error(call("POST", "/auth/signup", json=body), 422, "validation_failed")
    for body in [{"email": 5, "password": PW, "display_name": "B"},
                 {"email": "b@example.com", "password": ["x"], "display_name": "B"},
                 {"email": "b@example.com", "password": PW, "display_name": None}]:
        check_error(call("POST", "/auth/signup", json=body), 400, "malformed_request")
    check_error(call("POST", "/auth/signup", data="not json", headers={"Content-Type": "application/json"}), 400, "malformed_request")
    # failed signups created nothing
    check_error(call("POST", "/auth/login", json={"email": "b@example.com", "password": PW}), 401, "unauthenticated")
    t1 = call("POST", "/auth/login", json={"email": "a@example.com", "password": "12345678", "x": 1}).json()["token"]
    t2 = call("POST", "/auth/login", json={"email": "a@example.com", "password": "12345678"}).json()["token"]
    check_error(call("POST", "/auth/login", json={"email": "a@example.com", "password": "123456789"}), 401, "unauthenticated")
    check_error(call("POST", "/auth/login", json={"email": "zz@example.com", "password": PW}), 401, "unauthenticated")
    for t in (t1, t2, b["token"]):
        assert call("GET", "/dossiers", headers=auth(t)).status_code == 200


def test_bearer_required():
    reset()
    for h in [{}, {"Authorization": "Bearer"}, {"Authorization": "Bearer nope"}, {"Authorization": "Basic abc"}, {"Authorization": "nope"}]:
        check_error(call("GET", "/dossiers", headers=h), 401, "unauthenticated")
        check_error(call("GET", "/dossiers/" + D1, headers=h), 401, "unauthenticated")
        check_error(call("POST", "/dossiers", json={"domain": D1}, headers=h), 401, "unauthenticated")
        check_error(call("POST", "/dossiers/%s/refresh" % D1, headers=h), 401, "unauthenticated")
    assert mlog() == []


def test_passwords_not_plaintext_in_export():
    reset()
    call("POST", "/auth/signup", json={"email": "p@example.com", "password": "Zebra-Plaintext-77", "display_name": "P"})
    r = call("GET", "/_test/export", timeout=10)
    assert r.status_code == 200
    assert "Zebra-Plaintext-77" not in r.text and "correct horse" not in r.text


# ---------------------------------------------------------------- 4 domains
def test_domain_normalisation(ada):
    raw = "  WWW." + D1.upper() + ".  "
    r = create(ada, raw)
    assert r.status_code == 202 and r.json()["domain"] == D1 and r.json()["state"] == "building"
    did = r.json()["dossier_id"]
    for v in [D1, "www." + D1, D1.upper() + ".", "WWW." + D1]:
        g = call("GET", "/dossiers/" + v, headers=auth(ada))
        assert g.status_code == 200 and g.json()["dossier_id"] == did and g.json()["domain"] == D1
        p = create(ada, v)
        assert p.status_code == 200 and p.json()["dossier_id"] == did and p.json()["domain"] == D1


@pytest.mark.parametrize("bad", ["http://acme.test", "acme.test/about", "acme", "www.test", "-acme.test", "acme-.test",
                                 "a..test", "acme.test..", "acme_x.test", "ac me.test", "", "   ", ".acme.test",
                                 "a" * 64 + ".test", ".".join(["a" * 63] * 4) + ".bb", "acme.test:80", "ácme.test"])
def test_domain_invalid(ada, bad):
    check_error(create(ada, bad), 422, "validation_failed")


def test_domain_edges_valid(ada):
    for good in ["a" * 63 + ".test", "www.www.x1-y.test", "1.2"]:
        r = create(ada, good)
        assert r.status_code == 202, (good, r.text)
    # one leading www. is removed, in the body and again in the path
    g = call("GET", "/dossiers/www.www.x1-y.test", headers=auth(ada))
    assert g.status_code == 200 and g.json()["domain"] == "www.x1-y.test"
    check_error(call("GET", "/dossiers/www.x1-y.test", headers=auth(ada)), 404, "not_found")
    for bad_null in [{"domain": None}]:
        check_error(call("POST", "/dossiers", json=bad_null, headers=auth(ada, key())), 400, "malformed_request")
    long_ok = ".".join(["a" * 63] * 3) + "." + "b" * 61  # 253 chars
    assert len(long_ok) == 253
    assert create(ada, long_ok).status_code == 202


def test_domain_missing_or_wrong_type(ada):
    check_error(call("POST", "/dossiers", json={}, headers=auth(ada, key())), 422, "validation_failed")
    check_error(call("POST", "/dossiers", json={"domain": 7}, headers=auth(ada, key())), 400, "malformed_request")
    check_error(call("POST", "/dossiers", data="{bad", headers={**auth(ada, key()), "Content-Type": "application/json"}), 400, "malformed_request")
    check_error(call("GET", "/dossiers/nodots", headers=auth(ada)), 422, "validation_failed")
    check_error(call("GET", "/dossiers/unknown-co.test", headers=auth(ada)), 404, "not_found")


# ---------------------------------------------------------------- 1, 4, 8, 9, App. A: builds per company
@pytest.mark.parametrize("domain", DOMAINS)
def test_build_fields_and_citations(domain):
    reset()
    # isolate the call log: let builds left running by earlier tests (reset does not stop their
    # provider calls) go quiet, then clear the log again
    n, quiet = -1, 0
    while quiet < 3:
        m = len(mlog())
        quiet = quiet + 1 if m == n else 0
        n = m
        time.sleep(0.5)
    admin("/_mock/reset", {"epoch": 0})
    tok = login()
    r = create(tok, domain)
    assert r.status_code == 202, r.text
    assert set(r.json()) >= {"dossier_id", "domain", "state"} and r.json()["state"] == "building"
    b, took = wait(tok, domain, limit=10.5)
    check_dossier_shape(b, domain)
    assert b["state"] == "ready", b["state"]
    assert ts(b["researched_at"]) == ts(T0)
    calls = mlog()
    check_calls(calls, domain, b["spent_units"])
    check_citations(b, domain, calls)
    c = COMPANIES[domain]
    exp = o.expected_support(c["pages"], c.get("research"), domain)
    if LABELS:
        lab = json.load(open(LABELS, encoding="utf-8")).get(domain)
        if lab:
            exp = {k: set(v or []) for k, v in lab.items()}
    wrong = {}
    correct = 0
    for n in o.FIELDS:
        v = b["fields"][n]["value"]
        if exp[n]:
            if v not in exp[n]:
                wrong[n] = (v, sorted(exp[n], key=str))
            else:
                correct += 1
        elif v is not None:
            wrong[n] = (v, "unknown")
        # cites only excerpts supporting the chosen value (checked in check_citations)
    MEASURE[domain] = {"spent_units": b["spent_units"], "correct_fields": correct,
                       "supported_fields": sum(1 for n in o.FIELDS if exp[n]), "seconds": round(took, 2)}
    if RESULTS:
        json.dump(MEASURE, open(RESULTS, "w"), indent=1)
    assert not wrong, wrong
    # reads make no provider call
    n0 = len(mlog())
    call("GET", "/dossiers/" + domain, headers=auth(tok))
    call("GET", "/dossiers", headers=auth(tok))
    call("GET", "/health")
    assert len(mlog()) == n0


def test_build_time_with_one_second_providers():
    reset()
    tok = login()
    admin("/_mock/faults", {"provider": "nimble", "methods": ["search", "extract", "research"], "mode": "delay", "seconds": 0.9})
    admin("/_mock/faults", {"provider": "tavily", "methods": ["search", "extract"], "mode": "delay", "seconds": 0.9})
    t = time.time()
    assert create(tok, D1).status_code == 202
    b, _ = wait(tok, D1, limit=11)
    assert time.time() - t <= 10.5 and b["state"] == "ready"
    check_calls(mlog(), D1, b["spent_units"])


def test_concurrent_reads_during_build():
    reset()
    tok = login()
    admin("/_mock/faults", {"provider": "nimble", "methods": ["search", "extract", "research"], "mode": "delay", "seconds": 2})
    create(tok, D1)
    with cf.ThreadPoolExecutor(50) as ex:
        rs = list(ex.map(lambda _: call("GET", "/dossiers/" + D1, headers=auth(tok)), range(50)))
    for r in rs:
        assert r.status_code == 200
        b = r.json()
        check_dossier_shape(b, D1)
        if b["state"] == "building":
            assert all(b["fields"][n]["status"] == "unknown" for n in o.FIELDS) and b["researched_at"] is None
    wait(tok, D1, limit=60)


# ---------------------------------------------------------------- provider errors
def test_all_providers_error_build_fails():
    reset()
    tok = login()
    for p, m in (("nimble", ["search", "extract", "research"]), ("tavily", ["search", "extract"])):
        admin("/_mock/faults", {"provider": p, "methods": m, "mode": "error"})
    r = create(tok, D1)
    assert r.status_code == 202
    b, _ = wait(tok, D1, limit=30)
    check_dossier_shape(b, D1)
    assert b["state"] == "failed" and b["researched_at"] is None
    assert all(b["fields"][n]["status"] == "unknown" for n in o.FIELDS)
    assert b["spent_units"] == sum(c.get("cost", 0) for c in mlog())


def test_failed_refresh_keeps_fields():
    reset()
    tok = login()
    create(tok, D1)
    b1, _ = wait(tok, D1)
    assert b1["state"] == "ready"
    spent1 = b1["spent_units"]
    for p, m in (("nimble", ["search", "extract", "research"]), ("tavily", ["search", "extract"])):
        admin("/_mock/faults", {"provider": p, "methods": m, "mode": "error"})
    assert call("POST", "/_test/clock", json={"now": "2026-03-03T00:00:00+00:00"}).status_code == 204
    r = call("POST", "/dossiers/%s/refresh" % D1, headers=auth(tok, key()))
    assert r.status_code == 202 and r.json()["state"] == "building" and r.json()["domain"] == D1
    b2, _ = wait(tok, D1, limit=30)
    assert b2["state"] == "failed"
    assert b2["fields"] == b1["fields"] and ts(b2["researched_at"]) == ts(b1["researched_at"])
    assert b2["spent_units"] == spent1  # refused calls cost 0


def test_tavily_down_nimble_suffices():
    reset()
    tok = login()
    admin("/_mock/faults", {"provider": "tavily", "methods": ["search", "extract"], "mode": "error"})
    create(tok, D1)
    b, _ = wait(tok, D1)
    assert b["state"] == "ready"
    calls = mlog()
    check_calls(calls, D1, b["spent_units"])
    check_citations(b, D1, calls)


def test_nimble_research_error_still_ready():
    reset()
    tok = login()
    admin("/_mock/faults", {"provider": "nimble", "methods": ["research"], "mode": "error"})
    create(tok, D1)
    b, _ = wait(tok, D1)
    assert b["state"] == "ready"
    check_citations(b, D1, mlog())


def test_rate_limited_search_not_counted():
    reset()
    tok = login()
    admin("/_mock/faults", {"provider": "nimble", "methods": ["search"], "mode": "throttle"})
    create(tok, D1)
    b, _ = wait(tok, D1, limit=30)
    if b["state"] == "ready":
        check_calls(mlog(), D1, b["spent_units"])


# ---------------------------------------------------------------- 8 create/refresh semantics
def test_create_existing_returns_200(ada):
    r1 = create(ada, D1)
    assert r1.status_code == 202
    r2 = create(ada, D1)
    assert r2.status_code == 200 and r2.json()["dossier_id"] == r1.json()["dossier_id"]
    assert r2.json()["state"] in ("building", "ready", "failed")
    wait(ada, D1)
    n = len(mlog())
    r3 = create(login("bob@example.com"), D1)
    assert r3.status_code == 200 and r3.json()["state"] == "ready"
    assert len(mlog()) == n, "existing-dossier POST made provider calls"


def test_concurrent_creates_one_dossier_one_build(ada):
    bob = login("bob@example.com")
    def go(i):
        return create(ada if i % 2 else bob, D1)
    with cf.ThreadPoolExecutor(20) as ex:
        rs = list(ex.map(go, range(20)))
    codes = sorted(r.status_code for r in rs)
    assert codes.count(202) == 1 and codes.count(200) == 19, codes
    assert len({r.json()["dossier_id"] for r in rs}) == 1
    b, _ = wait(ada, D1)
    calls = mlog()
    assert len([c for c in calls if c["method"] == "search" and c.get("status") == 200 and c.get("query") == D1]) == 1
    assert b["spent_units"] == sum(c.get("cost", 0) for c in calls)


def test_refresh_rules(ada):
    check_error(call("POST", "/dossiers/%s/refresh" % D1, headers=auth(ada, key())), 404, "not_found")
    check_error(call("POST", "/dossiers/%s/refresh" % D1, headers=auth(ada)), 400, "missing_idempotency_key")
    create(ada, D1)
    b1, _ = wait(ada, D1)
    assert b1["state"] == "ready"
    n1 = len(mlog())
    admin("/_mock/faults", {"provider": "nimble", "methods": ["search", "extract", "research"], "mode": "delay", "seconds": 2})
    admin("/_mock/faults", {"provider": "tavily", "methods": ["search", "extract"], "mode": "delay", "seconds": 2})
    assert call("POST", "/_test/clock", json={"now": "2026-03-04T00:00:00+00:00"}).status_code == 204
    r = call("POST", "/dossiers/%s/refresh" % ("WWW." + D1.upper()), headers=auth(ada, key()))
    assert r.status_code == 202 and r.json() == {**r.json(), "domain": D1, "state": "building", "dossier_id": b1["dossier_id"]}
    g = call("GET", "/dossiers/" + D1, headers=auth(ada)).json()
    assert g["state"] == "building" and g["fields"] == b1["fields"] and ts(g["researched_at"]) == ts(b1["researched_at"])
    r2 = call("POST", "/dossiers/%s/refresh" % D1, headers=auth(login("bob@example.com"), key()))
    assert r2.status_code == 202 and r2.json()["state"] == "building" and r2.json()["dossier_id"] == b1["dossier_id"]
    b2, _ = wait(ada, D1, limit=60)
    calls = mlog()
    assert len(calls) > n1, "refresh made no provider call"
    assert b2["spent_units"] == sum(c.get("cost", 0) for c in calls) and b2["spent_units"] > b1["spent_units"]
    assert b2["state"] == "ready" and ts(b2["researched_at"]) == ts("2026-03-04T00:00:00+00:00")
    # one build for two refreshes: exactly one more successful domain-query search
    assert len([c for c in calls[n1:] if c["method"] == "search" and c.get("status") == 200 and c.get("query") == D1]) == 1
    assert sum(c.get("cost", 0) for c in calls[n1:]) <= 80


# ---------------------------------------------------------------- 7 idempotency
def test_idem_replay_identical(ada):
    k = key()
    r1 = call("POST", "/dossiers", json={"domain": D1}, headers=auth(ada, k))
    assert r1.status_code == 202
    wait(ada, D1)
    n = len(mlog())
    r2 = call("POST", "/dossiers", data='{ "x": [1],   "domain" : "%s" }' % D1,
              headers={**auth(ada, k), "Content-Type": "application/json"})
    assert r2.status_code == 200 and r2.json() == r1.json(), (r2.text, r1.text)
    assert len(mlog()) == n
    check_error(call("POST", "/dossiers", json={"domain": D1.upper()}, headers=auth(ada, k)), 409, "idempotency_key_reuse")
    check_error(call("POST", "/dossiers", json={"domain": "not a domain"}, headers=auth(ada, k)), 409, "idempotency_key_reuse")
    check_error(call("POST", "/dossiers", json={}, headers=auth(ada, k)), 409, "idempotency_key_reuse")
    # same key on a different path is a different request
    r3 = call("POST", "/dossiers/%s/refresh" % D1, headers=auth(ada, k))
    assert r3.status_code == 202
    # other user, same key: independent
    r4 = call("POST", "/dossiers", json={"domain": DOMAINS[1]}, headers=auth(login("bob@example.com"), k))
    assert r4.status_code == 202


def test_idem_header_rules(ada):
    check_error(call("POST", "/dossiers", json={"domain": D1}, headers=auth(ada)), 400, "missing_idempotency_key")
    check_error(call("POST", "/dossiers", json={"domain": D1}, headers=auth(ada, "")), 400, "missing_idempotency_key")
    check_error(call("POST", "/dossiers", json={"domain": D1}, headers=auth(ada, "k" * 256)), 422, "validation_failed")
    assert call("POST", "/dossiers", json={"domain": D1}, headers=auth(ada, "k" * 255)).status_code == 202
    check_error(call("POST", "/dossiers", json={"domain": D1}, headers={"Idempotency-Key": "z"}), 401, "unauthenticated")


def test_idem_after_4xx_is_first_use(ada):
    k = key()
    check_error(call("POST", "/dossiers", json={"domain": "bad"}, headers=auth(ada, k)), 422, "validation_failed")
    check_error(call("POST", "/dossiers/%s/refresh" % D1, headers=auth(ada, k)), 404, "not_found")
    r = call("POST", "/dossiers", json={"domain": D1}, headers=auth(ada, k))
    assert r.status_code == 202
    r = call("POST", "/dossiers/%s/refresh" % D1, headers=auth(ada, k))
    assert r.status_code == 202


def test_idem_refresh_body_ignored(ada):
    create(ada, D1)
    wait(ada, D1)
    k = key()
    r1 = call("POST", "/dossiers/%s/refresh" % D1, headers=auth(ada, k), json={"a": 1})
    assert r1.status_code == 202
    wait(ada, D1)
    n = len(mlog())
    r2 = call("POST", "/dossiers/%s/refresh" % D1, headers=auth(ada, k), json={"b": 2})
    assert r2.status_code == 200 and r2.json() == r1.json()
    r3 = call("POST", "/dossiers/%s/refresh" % D1, headers=auth(ada, k), data="garbage{")
    assert r3.status_code == 200 and r3.json() == r1.json()
    assert len(mlog()) == n
    # different path spelling is a different request
    r4 = call("POST", "/dossiers/%s/refresh" % D1.upper(), headers=auth(ada, k))
    assert r4.status_code == 202


def test_idem_concurrent_same_key(ada):
    k = key()
    with cf.ThreadPoolExecutor(20) as ex:
        rs = list(ex.map(lambda _: call("POST", "/dossiers", json={"domain": D1}, headers=auth(ada, k)), range(20)))
    codes = sorted(r.status_code for r in rs)
    assert codes.count(202) == 1 and codes.count(200) == 19, codes
    bodies = {json.dumps(r.json(), sort_keys=True) for r in rs}
    assert len(bodies) == 1, bodies
    wait(ada, D1)


# ---------------------------------------------------------------- 8 list
def test_list_rules(ada):
    for d in DOMAINS:
        create(ada, d)
    for d in DOMAINS:
        wait(ada, d, limit=20)
    r = call("GET", "/dossiers?zz=1", headers=auth(ada))
    b = r.json()
    assert [x["domain"] for x in b["dossiers"]] == DOMAINS and b["has_more"] is False
    for x in b["dossiers"]:
        assert set(x) >= {"dossier_id", "domain", "state", "legal_name", "researched_at", "spent_units"}
        full = call("GET", "/dossiers/" + x["domain"], headers=auth(ada)).json()
        assert x["legal_name"] == full["fields"]["legal_name"]["value"] and x["spent_units"] == full["spent_units"]
    assert len(call("GET", "/dossiers?q=", headers=auth(ada)).json()["dossiers"]) == len(DOMAINS)
    q = D1.split(".")[0][:4].upper()
    got = [x["domain"] for x in call("GET", "/dossiers?q=" + q, headers=auth(ada)).json()["dossiers"]]
    assert D1 in got
    named = [x for x in b["dossiers"] if x["legal_name"]]
    if named:
        x = named[0]
        word = x["legal_name"].split()[-1].lower()
        got = [y["domain"] for y in call("GET", "/dossiers", params={"q": word}, headers=auth(ada)).json()["dossiers"]]
        assert x["domain"] in got
    assert call("GET", "/dossiers?q=zzzqqq", headers=auth(ada)).json() == {"dossiers": [], "has_more": False}
    p = call("GET", "/dossiers?limit=1&offset=1", headers=auth(ada)).json()
    assert [x["domain"] for x in p["dossiers"]] == DOMAINS[1:2] and p["has_more"] is (len(DOMAINS) > 2)
    p = call("GET", "/dossiers?limit=200&offset=%d" % (len(DOMAINS) - 1), headers=auth(ada)).json()
    assert len(p["dossiers"]) == 1 and p["has_more"] is False
    p = call("GET", "/dossiers?offset=999", headers=auth(ada)).json()
    assert p == {"dossiers": [], "has_more": False}
    for bad in ["limit=0", "limit=201", "limit=-1", "limit=1e9", "limit=4.0", "limit=+4", "limit=abc", "limit=",
                "offset=-1", "offset=1.0", "offset=+0", "offset=x"]:
        check_error(call("GET", "/dossiers?" + bad, headers=auth(ada)), 422, "validation_failed")


# ---------------------------------------------------------------- 10 export/import
def test_export_import_roundtrip(ada):
    k = key()
    r1 = call("POST", "/dossiers", json={"domain": D1}, headers=auth(ada, k))
    b1, _ = wait(ada, D1)
    kf = key()
    check_error(call("POST", "/dossiers", json={"domain": "bad"}, headers=auth(ada, kf)), 422, "validation_failed")
    assert call("POST", "/_test/clock", json={"now": "2026-03-09T00:00:00+00:00"}).status_code == 204
    e = call("GET", "/_test/export", timeout=10)
    assert e.status_code == 200
    ex = e.json()
    assert ex["track"] == "dossier" and ex["format_version"] == 1 and isinstance(ex["state"], dict)
    # export is a snapshot: later writes do not change it
    call("POST", "/auth/signup", json={"email": "late@example.com", "password": PW, "display_name": "L"})
    reset({"now": "2026-01-01T00:00:00+00:00", "users": []})
    n = len(mlog())
    for _ in range(2):
        assert call("POST", "/_test/import", json=ex, timeout=10).status_code == 204
    assert len(mlog()) == n, "import made provider calls"
    # clock restored only by the reset/import? Import does not change the clock: still 2026-01-01 -> later ok
    assert call("POST", "/_test/clock", json={"now": "2026-01-02T00:00:00+00:00"}).status_code == 204
    assert call("GET", "/dossiers", headers=auth(ada)).status_code == 200, "old token invalid after import"
    assert login()  # hashed password login survives
    check_error(call("POST", "/auth/login", json={"email": "late@example.com", "password": PW}), 401, "unauthenticated")
    b2 = call("GET", "/dossiers/" + D1, headers=auth(ada)).json()
    assert b2 == b1, "dossier changed across export/import"
    lst = call("GET", "/dossiers", headers=auth(ada)).json()
    assert len(lst["dossiers"]) == 1
    r2 = call("POST", "/dossiers", json={"domain": D1}, headers=auth(ada, k))
    assert r2.status_code == 200 and r2.json() == r1.json()
    check_error(call("POST", "/dossiers", json={"domain": D1.upper()}, headers=auth(ada, k)), 409, "idempotency_key_reuse")
    assert call("POST", "/dossiers/%s/refresh" % D1, headers=auth(ada, kf)).status_code == 202  # failed key reusable
    assert len(call("GET", "/_test/export", timeout=10).json()["state"]) >= 1


def test_import_rejects_bad_payloads_unchanged(ada):
    create(ada, D1)
    wait(ada, D1)
    ex = call("GET", "/_test/export", timeout=10).json()
    before = call("GET", "/dossiers/" + D1, headers=auth(ada)).json()
    for bad in [{}, {"track": "dossier", "format_version": 1}, {"track": "other", "format_version": 1, "state": ex["state"]},
                {"track": "dossier", "format_version": 99, "state": ex["state"]},
                {"track": "dossier", "format_version": 1, "state": {"garbage": True}},
                {"track": "dossier", "format_version": 1, "state": []}]:
        r = call("POST", "/_test/import", json=bad, timeout=10)
        assert r.status_code in (400, 422), (bad, r.status_code)
        if not (isinstance(bad.get("state"), list)):
            check_error(r, 422, "validation_failed")
    check_error(call("POST", "/_test/import", data="{nope", headers={"Content-Type": "application/json"}, timeout=10), 400, "malformed_request")
    assert call("GET", "/dossiers/" + D1, headers=auth(ada)).json() == before


def test_export_during_builds():
    reset()
    tok = login()
    create(tok, DOMAINS[1])
    b_ready, _ = wait(tok, DOMAINS[1])
    admin("/_mock/faults", {"provider": "nimble", "methods": ["search", "extract", "research"], "mode": "delay", "seconds": 3})
    admin("/_mock/faults", {"provider": "tavily", "methods": ["search", "extract"], "mode": "delay", "seconds": 3})
    create(tok, D1)
    call("POST", "/dossiers/%s/refresh" % DOMAINS[1], headers=auth(tok, key()))
    ex = call("GET", "/_test/export", timeout=10).json()
    wait(tok, D1, limit=60)
    wait(tok, DOMAINS[1], limit=60)
    assert call("POST", "/_test/import", json=ex, timeout=10).status_code == 204
    a = call("GET", "/dossiers/" + D1, headers=auth(tok)).json()
    assert a["state"] == "failed" and all(a["fields"][n]["status"] == "unknown" for n in o.FIELDS), a["state"]
    b = call("GET", "/dossiers/" + DOMAINS[1], headers=auth(tok)).json()
    assert b["state"] == b_ready["state"] and b["fields"] == b_ready["fields"] and b["researched_at"] == b_ready["researched_at"]
    admin("/_mock/reset", {"epoch": 0})


# ---------------------------------------------------------------- 5/11 load
def test_fifty_concurrent_mixed_no_5xx():
    reset()
    tok = login()
    def go(i):
        if i % 3 == 0:
            return call("POST", "/auth/signup", json={"email": "c%d@example.com" % i, "password": PW, "display_name": "C"})
        if i % 3 == 1:
            return call("GET", "/dossiers", headers=auth(tok))
        return create(tok, DOMAINS[i % len(DOMAINS)])
    with cf.ThreadPoolExecutor(50) as ex:
        rs = list(ex.map(go, range(50)))
    assert all(r.status_code < 500 for r in rs)
    assert sum(1 for r in rs if r.status_code == 202) == len({DOMAINS[i % len(DOMAINS)] for i in range(50) if i % 3 == 2})
    for d in {DOMAINS[i % len(DOMAINS)] for i in range(50) if i % 3 == 2}:
        wait(tok, d, limit=30)


def test_unknown_route_or_method_no_5xx(ada):
    r = call("GET", "/nope", headers=auth(ada))
    assert r.status_code in (404, 405)
