"""Builder's smoke tests (not verification). Usage: python3 smoke.py http://host:port"""
import json
import sys
import time
import urllib.request

BASE = sys.argv[1]
PASS = FAIL = 0


def call(method, path, body=None, token=None, key=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    if key:
        req.add_header("Idempotency-Key", key)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            txt = r.read()
            return r.status, (json.loads(txt) if txt else None)
    except urllib.error.HTTPError as e:
        txt = e.read()
        return e.code, (json.loads(txt) if txt else None)


def check(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print("FAIL", name)


fx = {"now": "2026-03-01T09:00:00+00:00",
      "users": [{"id": "u_ada", "email": "ada@example.com", "password": "correct horse",
                 "display_name": "Ada"}]}
check("health", call("GET", "/health") == (200, {"status": "ok"}))
check("reset", call("POST", "/_test/reset", fx)[0] == 204)
s, b = call("POST", "/auth/login", {"email": "ada@example.com", "password": "correct horse"})
check("login", s == 200 and b["user_id"] == "u_ada")
tok = b["token"]
check("bad login", call("POST", "/auth/login", {"email": "ada@example.com", "password": "x" * 9})[0] == 401)
check("401 before 400", call("POST", "/dossiers", {"domain": "a.test"})[0] == 401)
check("missing key", call("POST", "/dossiers", {"domain": "a.test"}, tok)[0] == 400)
check("bad domain", call("POST", "/dossiers", {"domain": "http://a.test/x"}, tok, "k0")[0] == 422)
check("wrong type", call("POST", "/dossiers", {"domain": 5}, tok, "k0")[0] == 400)
check("null domain 400", call("POST", "/dossiers", {"domain": None}, tok, "k0")[0] == 400)
check("null display_name 400", call("POST", "/auth/signup", {"email": "n@example.com",
      "password": "correct horse", "display_name": None})[0] == 400)
check("clock back", call("POST", "/_test/clock", {"now": "2026-02-01T00:00:00+00:00"})[0] == 422)
s, b = call("POST", "/dossiers", {"domain": " WWW.Acme-Robotics.TEST. "}, tok, "k1")
check("create 202", s == 202 and b["domain"] == "acme-robotics.test" and b["state"] == "building")
s2, b2 = call("POST", "/dossiers", {"domain": " WWW.Acme-Robotics.TEST. ", "x": 1}, tok, "k1")
check("replay 200", s2 == 200 and b2 == b)
check("reuse 409", call("POST", "/dossiers", {"domain": "other.test"}, tok, "k1")[0] == 409)
check("existing 200", call("POST", "/dossiers", {"domain": "acme-robotics.test"}, tok, "k2")[0] == 200)
for _ in range(40):
    s, d = call("GET", "/dossiers/acme-robotics.test", token=tok)
    if d["state"] != "building":
        break
    time.sleep(0.5)
check("ready", d["state"] == "ready")
check("budget", d["spent_units"] <= 80)
check("six fields", sorted(d["fields"]) == sorted(["legal_name", "hq_city", "ceo", "founded_year",
                                                    "headcount_range", "funding_total", "executives"]))
print(json.dumps({k: v["value"] for k, v in d["fields"].items()}), "spent", d["spent_units"])
s, lst = call("GET", "/dossiers?q=ACME&limit=1", token=tok)
check("list", s == 200 and len(lst["dossiers"]) == 1)
check("limit 4.0", call("GET", "/dossiers?limit=4.0", token=tok)[0] == 422)
s, ex = call("GET", "/_test/export")
check("export", s == 200 and ex["track"] == "dossier")
check("import", call("POST", "/_test/import", ex)[0] == 204)
check("token kept", call("GET", "/dossiers/acme-robotics.test", token=tok)[1] == d)
check("bad import", call("POST", "/_test/import", {"track": "x"})[0] == 422)
bad = json.loads(json.dumps(ex))
for dd in bad["state"]["dossiers"].values():
    dd["fields"]["ceo"] = {"value": 5}
check("bad field import 422", call("POST", "/_test/import", bad)[0] == 422)
check("state unchanged", call("GET", "/dossiers/acme-robotics.test", token=tok)[1] == d)
# a sample-corpus company: fields known, every citation's excerpt names the company
s, b = call("POST", "/dossiers", {"domain": "halvorsen-robotics.test"}, tok, "k9")
for _ in range(40):
    s, h = call("GET", "/dossiers/halvorsen-robotics.test", token=tok)
    if h["state"] != "building":
        break
    time.sleep(0.5)
check("halvorsen ready", h["state"] == "ready" and h["spent_units"] <= 80)
known = [f for f, v in h["fields"].items() if v["status"] == "known"]
check("halvorsen known fields", len(known) >= 3)
print("halvorsen", json.dumps({k: v["value"] for k, v in h["fields"].items()}),
      "spent", h["spent_units"])
print(f"smoke: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
