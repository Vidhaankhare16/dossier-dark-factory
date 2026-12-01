"""Stage-3 probes (auditor; reduced scope per the stage-3 task note). From stage-3.md only.
Env as stage 1 plus SVC_CONTAINER (docker name, for the restart probe)."""
import importlib.util
import os
import subprocess
import time

import pytest

import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stage-1"))
_spec = importlib.util.spec_from_file_location(
    "s1", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stage-1", "test_acceptance.py"))
s1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s1)
F7 = s1.o.FIELDS + ["executives"]
T0, T1 = s1.T0, "2026-04-01T09:00:00+00:00"
D = os.environ.get("PROBE_DOMAIN", s1.DOMAINS[0])
STATE = {}


def get(path, tok, **kw):
    return s1.call("GET", path, headers=s1.auth(tok), **kw)


def two_builds():
    if STATE:
        return STATE
    s1.reset()
    tok = s1.login()
    k1 = s1.key()
    r1 = s1.create(tok, D, k1)
    assert r1.status_code == 202
    b1, _ = s1.wait(tok, D, limit=60)
    assert b1["state"] == "ready"
    h1 = get("/dossiers/%s/history" % D, tok).json()
    c1 = get("/changes", tok).json()
    s1.admin("/_mock/epoch", {"epoch": 1})
    assert s1.call("POST", "/_test/clock", json={"now": T1}).status_code == 204
    assert s1.call("POST", "/dossiers/%s/refresh" % D, headers=s1.auth(tok, s1.key())).status_code == 202
    b2, _ = s1.wait(tok, D, limit=60)
    STATE.update(tok=tok, k1=k1, r1=r1.json(), b1=b1, b2=b2, h1=h1, c1=c1)
    return STATE


def test_fields_have_seven_and_times():
    st = two_builds()
    for b in (st["b1"], st["b2"]):
        assert list(b["fields"]) [:7] == F7 or set(b["fields"]) == set(F7), list(b["fields"])
        for n in F7:
            f = b["fields"][n]
            assert "true_from" in f and "learned_at" in f, (n, f.keys())
            if f["status"] == "unknown":
                assert f["true_from"] is None and f["learned_at"] is None
            for c in f.get("candidates", []):
                assert "true_from" in c and "learned_at" in c
    ex = st["b1"]["fields"]["executives"]
    if ex["value"] is not None:
        assert [m["title"] for m in ex["value"]] == [t for t in ("cfo", "coo", "cto") if t in [m["title"] for m in ex["value"]]]


def test_initial_history_and_empty_feed():
    st = two_builds()
    h = st["h1"]
    assert set(h["fields"]) == set(F7)
    for n in F7:
        known = st["b1"]["fields"][n]["value"] is not None
        assert [e["type"] for e in h["fields"][n]] == (["initial"] if known else []), (n, h["fields"][n])
        if known:
            e = h["fields"][n][0]
            assert e["value"] == st["b1"]["fields"][n]["value"] and s1.ts(e["learned_at"]) == s1.ts(T0)
    assert st["c1"]["changes"] == [] and st["c1"]["has_more"] is False


def test_feed_matches_value_changes_once():
    st = two_builds()
    tok, b1, b2 = st["tok"], st["b1"], st["b2"]
    feed = get("/changes?limit=200", tok).json()["changes"]
    changed = [n for n in F7 if b1["fields"][n]["value"] != b2["fields"][n]["value"]]
    got = [e["field"] for e in feed if e["domain"] == D]
    assert got == changed, (got, changed)
    seqs = [e["seq"] for e in feed]
    assert seqs == sorted(set(seqs)) and all(isinstance(x, int) and x > 0 for x in seqs)
    for e in feed:
        assert e["type"] in ("change", "correction")
        assert e["from"] == b1["fields"][e["field"]]["value"] and e["to"] == b2["fields"][e["field"]]["value"]
        assert s1.ts(e["learned_at"]) == s1.ts(T1)
        if e["from"] is None or e["to"] is None or e["true_from"] is None:
            assert e["type"] == "change", e
    h = get("/dossiers/%s/history" % D, tok).json()
    for n in changed:
        assert len(h["fields"][n]) == len(st["h1"]["fields"][n]) + 1
        assert h["fields"][n][-1]["value"] == b2["fields"][n]["value"]
    if feed:
        p = get("/changes?since=%d&limit=1" % feed[0]["seq"], tok).json()
        assert all(x["seq"] > feed[0]["seq"] for x in p["changes"]) and p["has_more"] == (len(feed) > 2)


def test_as_of():
    st = two_builds()
    tok, b1, b2 = st["tok"], st["b1"], st["b2"]
    a = get("/dossiers/%s?as_of=2026-03-01T10:00:00%%2B01:00" % D, tok)  # same instant as T0
    assert a.status_code == 200 and a.json()["fields"]["legal_name"]["value"] == b1["fields"]["legal_name"]["value"]
    assert a.json()["state"] == "ready" and a.json()["spent_units"] == b1["spent_units"]
    a2 = get("/dossiers/%s?as_of=2026-04-01T09:00:00%%2B00:00" % D, tok).json()
    for n in F7:
        assert a2["fields"][n]["value"] == b2["fields"][n]["value"], n
    s1.check_error(get("/dossiers/%s?as_of=2026-03-01T08:59:59%%2B00:00" % D, tok), 404, "not_found")
    for bad in ["2026-03-01", "2026-03-01T09:00:00", "yesterday", ""]:
        s1.check_error(get("/dossiers/%s" % D, tok, params={"as_of": bad}), 422, "validation_failed")
    s1.check_error(get("/dossiers/nope-co.test?as_of=2026-03-01T09:00:00%2B00:00", tok), 404, "not_found")


def test_values_validation_and_shape():
    st = two_builds()
    tok = st["tok"]
    r = get("/dossiers/%s/values" % D, tok, params={"true_at": "2026-03-01"})
    assert r.status_code == 200
    b = r.json()
    assert b["domain"] == D and b["true_at"] == "2026-03-01" and set(b["fields"]) >= set(s1.o.FIELDS)
    for n, f in b["fields"].items():
        assert set(f) >= {"value", "true_from", "citations"}
        if f["value"] is None:
            assert f["true_from"] is None and f["citations"] == []
    for q in [{}, {"true_at": "2026-3-1"}, {"true_at": "2026-02-30"}, {"true_at": "2026-03-01T00:00:00+00:00"},
              {"true_at": "2026-03-01", "as_of": "2026-03-01"}]:
        s1.check_error(get("/dossiers/%s/values" % D, tok, params=q), 422, "validation_failed")
    s1.check_error(get("/dossiers/%s/values" % D, tok, params={"true_at": "2026-03-01", "as_of": "2026-01-01T00:00:00+00:00"}), 404, "not_found")


def test_changes_param_validation():
    tok = two_builds()["tok"]
    for bad in ["limit=0", "limit=201", "since=-1", "since=1.0", "limit=+4"]:
        s1.check_error(get("/changes?" + bad, tok), 422, "validation_failed")
    s1.check_error(s1.call("GET", "/changes"), 401, "unauthenticated")


@pytest.mark.skipif(not os.environ.get("SVC_CONTAINER"), reason="needs SVC_CONTAINER")
def test_restart_survives():
    st = two_builds()
    tok = st["tok"]
    before = {p: get(p, tok).json() for p in ["/dossiers/" + D, "/dossiers/%s/history" % D, "/changes?limit=200", "/dossiers",
                                             "/dossiers/%s?as_of=2026-03-01T09:00:00%%2B00:00" % D]}
    subprocess.run(["docker", "kill", os.environ["SVC_CONTAINER"]], check=True, capture_output=True, timeout=30)
    subprocess.run(["docker", "start", os.environ["SVC_CONTAINER"]], check=True, capture_output=True, timeout=30)
    t = time.time()
    while True:
        try:
            if s1.requests.get(s1.SVC + "/health", timeout=2).status_code == 200:
                break
        except Exception:  # noqa: BLE001
            pass
        assert time.time() - t < 60
        time.sleep(0.5)
    for p, v in before.items():
        assert get(p, tok).json() == v, p
    assert s1.login()
    r = s1.call("POST", "/dossiers", json={"domain": D}, headers=s1.auth(tok, st["k1"]))
    assert r.status_code == 200 and r.json() == st["r1"]
    # clock unchanged: T1 still accepted, earlier rejected
    s1.check_error(s1.call("POST", "/_test/clock", json={"now": "2026-04-01T08:59:59+00:00"}), 422, "validation_failed")
