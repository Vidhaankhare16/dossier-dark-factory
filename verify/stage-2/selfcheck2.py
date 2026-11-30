import json, os, sys
H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, H)
import oracle2 as o2
c = json.load(open(os.path.join(H, "corpus/adversarial/kestrel-ridge.test.json"), encoding="utf-8"))
e = o2.expected_candidates(c)
want = {"legal_name": ["Kestrel Ridge Group AS", "Kestrel Ridge Holdings AS"],
        "hq_city": ["Bergen", "Tromsø"], "ceo": ["Anya Holt", "Bo Lind"],
        "founded_year": [2013, 2012, 2011], "headcount_range": ["201-500", "201-500", "501-1000"],
        "funding_total": [8000000, 7000000, 9000000]}
bad = 0
for f in o2.o.FIELDS:
    got = [x["value"] for x in e[f]]
    ok = got == want[f]
    bad += not ok
    print(f, o2.status_of(e[f]), [(x["value"], x["kind"], x["published_at"], x["url"]) for x in e[f]], "OK" if ok else "MISMATCH %s" % want[f])
print("MISMATCHES", bad)
sys.exit(1 if bad else 0)
