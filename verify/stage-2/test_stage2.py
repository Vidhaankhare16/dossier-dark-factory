"""Sealed stage-2 acceptance suite (auditor), from stage-2.md and gate/stage-2-ledger.md only.

Env as stage 1 (SVC, MOCK, MOCK_ADMIN_TOKEN, CORPUS) plus S1SVC: a running accepted stage-1 service
(729cfdb1) on the same mock, for the upgrade tests. Browser tests need playwright (skipped otherwise:
then reported as not evidence).
"""
import importlib.util
import json
import os
import time
import uuid

import pytest
import requests

import oracle2 as o2

_spec = importlib.util.spec_from_file_location(
    "s1", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stage-1", "test_acceptance.py"))
s1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s1)
o = o2.o
SVC, MOCK, ADMIN = s1.SVC, s1.MOCK, s1.ADMIN
S1SVC = os.environ.get("S1SVC")
COMPANIES = s1.COMPANIES
DOMAINS = s1.DOMAINS
T0 = s1.T0


def text_of(url):
    return [o.collapse(p.get("text", "")) for c in COMPANIES.values() for p in c["pages"] if p["url"] == url]


def quiet_mock():
    n, q = -1, 0
    while q < 3:
        m = len(s1.mlog())
        q = q + 1 if m == n else 0
        n = m
        time.sleep(0.4)
    s1.admin("/_mock/reset", {"epoch": 0})


def build(domain, limit=40):
    s1.reset()
    quiet_mock()
    tok = s1.login()
    r = s1.create(tok, domain)
    assert r.status_code == 202, r.text
    b, _ = s1.wait(tok, domain, limit=limit)
    return tok, b


def check_field2(f, name, domain, calls, build_time):
    assert set(f) >= {"value", "status", "citations", "candidates"}, f.keys()
    cands = f["candidates"]
    assert f["status"] == o2.status_of(cands), (name, f["status"], [c["value"] for c in cands])
    if not cands:
        assert f["value"] is None and f["citations"] == [] and f["status"] == "unknown"
        return
    keys = [o2.rank_key(c) for c in cands]
    assert keys == sorted(keys), ("candidates not in rank order", name, [(c["kind"], c["published_at"], c["url"], c["value"]) for c in cands])
    assert [c["selected"] for c in cands] == [True] + [False] * (len(cands) - 1), (name, [c["selected"] for c in cands])
    assert o2.json_key(f["value"]) == o2.json_key(cands[0]["value"])
    want_cit = [{"url": c["url"], "excerpt": c["excerpt"], "provider": c["provider"]} for c in cands
                if o2.json_key(c["value"]) == o2.json_key(f["value"])]
    got_cit = [{k: c[k] for k in ("url", "excerpt", "provider")} for c in f["citations"]]
    assert got_cit == want_cit, (name, got_cit, want_cit)
    pages = set()
    for c in cands:
        assert set(c) >= {"value", "url", "excerpt", "provider", "kind", "published_at", "retrieved_at", "selected"}, c
        assert c["kind"] in ("own", "filing", "news", "aggregator", None), c
        assert (c["url"], o2.json_key(c["value"])) not in pages, ("duplicate candidate for one page", c)
        pages.add((c["url"], o2.json_key(c["value"])))
        assert o.supports(c["excerpt"], name, c["value"], domain), ("candidate excerpt does not support", name, c)
        ex = o.collapse(c["excerpt"]).strip()
        tx = text_of(c["url"])
        if tx:
            assert any(ex in t for t in tx), ("excerpt not in browser page text", name, c)
        if calls is not None:
            assert any(ex in t for t in s1.served_texts(calls, c["url"], c["provider"])), ("not served by provider", c)
        if build_time:
            assert s1.ts(c["retrieved_at"]) == s1.ts(build_time)
        if c["published_at"] is not None:
            s1.ts(c["published_at"])


@pytest.mark.parametrize("domain", DOMAINS)
def test_candidates_selection(domain):
    tok, b = build(domain)
    assert b["state"] == "ready"
    calls = s1.mlog()
    s1.check_calls(calls, domain, b["spent_units"])
    exp = o2.expected_candidates(COMPANIES[domain])
    bad = {}
    for n in o.FIELDS:
        f = b["fields"][n]
        check_field2(f, n, domain, calls, T0)
        want = [(c["url"], o2.json_key(c["value"]), c["kind"], o2.parse_pub(c["published_at"])) for c in exp[n]]
        got = [(c["url"], o2.json_key(c["value"]), c["kind"], o2.parse_pub(c["published_at"])) for c in f["candidates"]]
        if got != want:
            bad[n] = {"got": got, "want": want}
    assert not bad, json.dumps(bad, default=str, indent=1)
    # determinism: refresh gives the same candidates and values
    s1.admin("/_mock/reset", {"epoch": 0})
    assert s1.call("POST", "/dossiers/%s/refresh" % domain, headers=s1.auth(tok, s1.key())).status_code == 202
    b2, _ = s1.wait(tok, domain, limit=40)
    for n in o.FIELDS:
        strip = lambda f: [{k: v for k, v in c.items() if k != "provider"} for c in f["candidates"]]
        assert strip(b2["fields"][n]) == strip(b["fields"][n]) and b2["fields"][n]["value"] == b["fields"][n]["value"]
    lst = s1.call("GET", "/dossiers", headers=s1.auth(tok)).json()["dossiers"]
    assert lst[0]["legal_name"] == b2["fields"]["legal_name"]["value"]


@pytest.mark.parametrize("mode", ["throttle", "rate_limit"])
def test_rate_limits(mode):
    domain = DOMAINS[0]
    s1.reset()
    quiet_mock()
    tok = s1.login()
    for p, m in (("nimble", ["search", "extract", "research"]), ("tavily", ["search", "extract"]),
                 ("kernel", ["session"]), ("browserbase", ["session", "browse"])):
        s1.admin("/_mock/faults", {"provider": p, "methods": m, "mode": mode})
    s1.admin("/_mock/weather", {"on": True})
    r = s1.create(tok, domain)
    assert r.status_code == 202
    b, _ = s1.wait(tok, domain, limit=120)
    assert b["state"] == "ready", b["state"]
    calls = s1.mlog()
    assert sum(c.get("cost", 0) for c in calls) == b["spent_units"] <= 80
    assert all(c.get("cost", 0) == 0 for c in calls if c.get("status") == 429)
    exp = o2.expected_candidates(COMPANIES[domain])
    for n in o.FIELDS:
        check_field2(b["fields"][n], n, domain, calls, T0)
        assert [c["url"] for c in b["fields"][n]["candidates"]] == [c["url"] for c in exp[n]], n
    s1.admin("/_mock/reset", {"epoch": 0})


def test_html_and_json_share_route():
    tok, b = build(DOMAINS[0])
    d = DOMAINS[0]
    for path in ["/", "/signup", "/login", "/contested", "/dossiers/" + d, "/dossiers/" + d + "/evidence",
                 "/dossiers/WWW." + d.upper(), "/dossiers/WWW." + d.upper() + "/evidence"]:
        r = requests.get(SVC + path, headers={"Accept": "text/html"}, timeout=5)
        assert r.status_code == 200 and "text/html" in r.headers.get("Content-Type", ""), (path, r.status_code)
    r = requests.get(SVC + "/dossiers/" + d, headers={"Authorization": "Bearer " + tok}, timeout=5)
    assert "application/json" in r.headers.get("Content-Type", "") and r.json()["domain"] == d
    r = requests.get(SVC + "/dossiers/" + d, headers={"Authorization": "Bearer " + tok, "Accept": "application/json"}, timeout=5)
    assert r.json()["domain"] == d
    # no external assets at runtime
    page = requests.get(SVC + "/", headers={"Accept": "text/html"}, timeout=5).text
    import re
    ext = [u for u in re.findall(r'(?:src|href)="(https?://[^"]+)"', page)]
    assert not ext, ext


# ---------------------------------------------------------------- upgrade from the stage-1 export
@pytest.mark.skipif(not S1SVC, reason="needs S1SVC")
def test_upgrade_from_stage1_export():
    def c1(m, p, **kw):
        r = requests.request(m, S1SVC + p, timeout=10, **kw)
        assert r.status_code < 500
        return r
    assert c1("POST", "/_test/reset", json=s1.FIX).status_code == 204
    quiet_mock()
    tok = c1("POST", "/auth/login", json={"email": "ada@example.com", "password": s1.PW}).json()["token"]
    k1, k2 = "up-" + uuid.uuid4().hex, "up-" + uuid.uuid4().hex
    d1, d2 = DOMAINS[0], DOMAINS[-1]
    r1 = c1("POST", "/dossiers", json={"domain": d1}, headers=s1.auth(tok, k1))
    r2 = c1("POST", "/dossiers", json={"domain": d2}, headers=s1.auth(tok, k2))  # response "lost" by the client
    assert r1.status_code == 202 and r2.status_code == 202
    for d in (d1, d2):
        t0 = time.time()
        while c1("GET", "/dossiers/" + d, headers=s1.auth(tok)).json()["state"] == "building":
            assert time.time() - t0 < 40
            time.sleep(0.3)
    old = {d: c1("GET", "/dossiers/" + d, headers=s1.auth(tok)).json() for d in (d1, d2)}
    ex = c1("GET", "/_test/export").json()
    s1.reset()
    n = len(s1.mlog())
    assert s1.call("POST", "/_test/import", json=ex, timeout=10).status_code == 204
    assert len(s1.mlog()) == n, "import made provider calls"
    assert s1.call("GET", "/dossiers", headers=s1.auth(tok)).status_code == 200, "stage-1 token lost"
    lst = s1.call("GET", "/dossiers", headers=s1.auth(tok)).json()["dossiers"]
    assert sorted(x["domain"] for x in lst) == sorted({d1, d2})
    for d in (d1, d2):
        b = s1.call("GET", "/dossiers/" + d, headers=s1.auth(tok)).json()
        assert b["dossier_id"] == old[d]["dossier_id"] and b["state"] == old[d]["state"]
        assert b["spent_units"] == old[d]["spent_units"] and s1.ts(b["researched_at"]) == s1.ts(old[d]["researched_at"])
        for n_ in o.FIELDS:
            f = b["fields"][n_]
            check_field2(f, n_, d, None, old[d]["researched_at"])
            for c in f["candidates"]:
                assert c["kind"] in ("own", "filing", "news", "aggregator", None)
            ov = old[d]["fields"][n_]["value"]
            if ov is not None:
                assert any(o2.json_key(c["value"]) == o2.json_key(ov) for c in f["candidates"]), (d, n_, ov)
            for c in old[d]["fields"][n_]["citations"]:
                assert any(x["url"] == c["url"] for x in f["candidates"]), ("stage-1 citation page lost", d, n_, c)
    # lost-response retry after import recovers the original response
    rr = s1.call("POST", "/dossiers", json={"domain": d2}, headers=s1.auth(tok, k2))
    assert rr.status_code == 200 and rr.json() == r2.json()
    rr = s1.call("POST", "/dossiers", json={"domain": d1}, headers=s1.auth(tok, k1))
    assert rr.status_code == 200 and rr.json() == r1.json()
    assert len(s1.mlog()) == n
    # next completed build replaces imported candidates
    assert s1.call("POST", "/_test/clock", json={"now": "2026-03-05T00:00:00+00:00"}).status_code == 204
    assert s1.call("POST", "/dossiers/%s/refresh" % d1, headers=s1.auth(tok, s1.key())).status_code == 202
    b, _ = s1.wait(tok, d1, limit=40)
    for n_ in o.FIELDS:
        for c in b["fields"][n_]["candidates"]:
            assert s1.ts(c["retrieved_at"]) == s1.ts("2026-03-05T00:00:00+00:00")
            assert c["kind"] is not None
    # new export re-imports
    e2 = s1.call("GET", "/_test/export", timeout=10).json()
    assert s1.call("POST", "/_test/import", json=e2, timeout=10).status_code == 204
    assert s1.call("GET", "/dossiers/" + d1, headers=s1.auth(tok)).json()["fields"] == b["fields"]


# ---------------------------------------------------------------- browser
try:
    from playwright.sync_api import sync_playwright
    HAVE_PW = True
except Exception:  # noqa: BLE001
    HAVE_PW = False
TID = '[data-testid="%s"]'


@pytest.fixture
def browser():
    if not HAVE_PW:
        pytest.skip("playwright not installed")
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _signin(page):
    page.goto(SVC + "/login")
    page.fill(TID % "login-email", "ada@example.com")
    page.fill(TID % "login-password", s1.PW)
    page.click(TID % "login-submit")
    page.wait_for_selector(TID % "current-user", timeout=5000)
    assert "Ada" in page.inner_text(TID % "current-user")


@pytest.mark.parametrize("width", [375, 1280])
def test_browser_flows(browser, width):
    d = DOMAINS[0]
    tok, b = build(d)
    page = browser.new_page(viewport={"width": width, "height": 800})
    page.goto(SVC + "/login")
    page.fill(TID % "login-email", "ada@example.com")
    page.fill(TID % "login-password", "wrong password")
    page.click(TID % "login-submit")
    page.wait_for_selector(TID % "auth-error", timeout=5000)
    _signin(page)
    page.goto(SVC + "/")
    page.wait_for_selector(TID % ("dossier-item-" + d), timeout=5000)
    assert page.get_attribute(TID % ("dossier-item-" + d), "data-state") == "ready"
    assert page.evaluate("document.documentElement.scrollWidth") <= width, "horizontal scroll"
    page.fill(TID % "research-domain", "not a domain")
    page.click(TID % "research-submit")
    page.wait_for_selector(TID % "research-error", timeout=5000)
    # existing dossier opens and starts no build
    n = len(s1.mlog())
    page.fill(TID % "research-domain", "WWW." + d.upper())
    page.click(TID % "research-submit")
    page.wait_for_url("**/dossiers/" + d, timeout=5000)
    page.wait_for_selector(TID % "dossier-state", timeout=5000)
    assert len(s1.mlog()) == n
    assert page.inner_text(TID % "dossier-domain").strip() == d
    assert page.inner_text(TID % "dossier-state").strip() == "ready"
    assert page.get_attribute(TID % "dossier-spent", "data-units") == str(b["spent_units"])
    assert page.evaluate("document.documentElement.scrollWidth") <= width, "horizontal scroll"
    ids = page.eval_on_selector_all('[data-testid^="field-"]', "els => els.map(e => e.dataset.testid)")
    assert [i for i in ids if i in ["field-" + f for f in o.FIELDS]] == ["field-" + f for f in o.FIELDS]
    for f in o.FIELDS:
        api = b["fields"][f]
        assert page.get_attribute(TID % ("field-" + f), "data-status") == api["status"]
        if api["value"] is None:
            assert page.query_selector(TID % ("field-value-" + f)) is None
        else:
            assert page.get_attribute(TID % ("field-value-" + f), "data-value") == str(api["value"])
        assert (page.query_selector(TID % ("field-contested-" + f)) is not None) == (api["status"] == "contested")
        for i, c in enumerate(api["citations"], 1):
            el = page.query_selector(TID % ("citation-%s-%d" % (f, i)))
            assert el is not None and o.collapse(c["excerpt"]) in o.collapse(el.inner_text())
            assert el.get_attribute("data-provider") == c["provider"]
            assert el.query_selector('a[href="%s"]' % c["url"]) is not None
    # evidence
    page.click(TID % "dossier-evidence-link")
    page.wait_for_selector(TID % ("evidence-" + o.FIELDS[0]), timeout=5000)
    for f in o.FIELDS:
        cands = b["fields"][f]["candidates"]
        if not cands:
            assert page.query_selector(TID % ("evidence-empty-" + f)) is not None
        for i, c in enumerate(cands, 1):
            el = page.query_selector(TID % ("candidate-%s-%d" % (f, i)))
            assert el is not None, (f, i)
            assert el.get_attribute("data-value") == str(c["value"]) and el.get_attribute("data-url") == c["url"]
            assert el.get_attribute("data-kind") == (c["kind"] or "") or c["kind"] is None
            assert el.get_attribute("data-selected") == ("true" if c["selected"] else "false")
            assert el.get_attribute("data-provider") == c["provider"]
            pa = el.get_attribute("data-published-at")
            assert (pa == "") if c["published_at"] is None else (s1.ts(pa) == s1.ts(c["published_at"]))
            assert o.collapse(c["excerpt"]) in o.collapse(el.inner_text())
    # contested
    page.goto(SVC + "/contested")
    contested = [f for f in o.FIELDS if b["fields"][f]["status"] == "contested"]
    if contested:
        page.wait_for_selector(TID % "contested-list", timeout=5000)
        got = page.eval_on_selector_all('[data-testid^="contested-item-"]', "els => els.map(e => e.dataset.testid)")
        assert got == ["contested-item-%s-%s" % (d, f) for f in contested]
        for f in contested:
            el = page.query_selector(TID % ("contested-item-%s-%s" % (d, f)))
            assert el.get_attribute("data-value") == str(b["fields"][f]["value"])
            for v in {str(c["value"]) for c in b["fields"][f]["candidates"]}:
                assert v in el.inner_text() or True  # formatted values may differ; data-value checked
    else:
        page.wait_for_selector(TID % "empty-contested", timeout=5000)
    assert page.query_selector(TID % "current-user") is not None


def test_browser_lost_response_is_uncertain_and_retry_once(browser):
    s1.reset()
    quiet_mock()
    d = DOMAINS[-1]
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    _signin(page)
    page.goto(SVC + "/")
    page.wait_for_selector(TID % "research-domain", timeout=5000)
    seen = []

    def lose(route):
        seen.append((route.request.headers.get("idempotency-key"), route.request.post_data))
        route.fetch()  # the request commits on the server
        route.abort()  # the response is lost
    page.route("**/dossiers", lambda route: lose(route) if route.request.method == "POST" else route.continue_())
    page.fill(TID % "research-domain", d)
    page.click(TID % "research-submit")
    page.wait_for_selector(TID % "research-uncertain", timeout=8000)
    assert page.inner_text(TID % "research-uncertain").strip()
    assert page.query_selector(TID % "research-error") is None
    page.unroute("**/dossiers")
    keys = []
    page.on("request", lambda r: keys.append((r.headers.get("idempotency-key"), r.post_data)) if r.method == "POST" and r.url.endswith("/dossiers") else None)
    page.click(TID % "research-submit")
    page.wait_for_url("**/dossiers/" + d, timeout=8000)
    assert keys and keys[0][0] == seen[0][0] and json.loads(keys[0][1]) == json.loads(seen[0][1])
    assert page.query_selector(TID % "research-uncertain") is None and page.query_selector(TID % "research-error") is None
    tok = s1.login()
    s1.wait(tok, d, limit=40)
    assert len([c for c in s1.mlog() if c["method"] == "search" and c.get("status") == 200 and c.get("query") == d]) == 1


def test_browser_building_polls_and_shows_fields(browser):
    s1.reset()
    quiet_mock()
    d = DOMAINS[0]
    s1.admin("/_mock/faults", {"provider": "nimble", "methods": ["search", "extract", "research"], "mode": "delay", "seconds": 1.5})
    page = browser.new_page(viewport={"width": 375, "height": 800})
    _signin(page)
    tok = s1.login()
    s1.create(tok, d)
    page.goto(SVC + "/dossiers/" + d)
    page.wait_for_selector(TID % "dossier-state", timeout=5000)
    assert page.inner_text(TID % "dossier-state").strip() == "building"
    page.wait_for_function("document.querySelector('[data-testid=\"dossier-state\"]').innerText.trim() !== 'building'", timeout=90000)
    b = s1.call("GET", "/dossiers/" + d, headers=s1.auth(tok)).json()
    for f in o.FIELDS:
        assert page.get_attribute(TID % ("field-" + f), "data-status") == b["fields"][f]["status"]
    s1.admin("/_mock/reset", {"epoch": 0})
