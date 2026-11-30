"""Oracle self-check: hand labels vs computed support, spec examples, and sample corpus summary.
Usage: python3 selfcheck_oracle.py [sample_corpus_dir]"""
import glob
import json
import os
import sys

import oracle as o

HERE = os.path.dirname(os.path.abspath(__file__))
bad = 0
labels = json.load(open(os.path.join(HERE, "labels.json"), encoding="utf-8"))
for f in sorted(glob.glob(os.path.join(HERE, "corpus/adversarial/*.test.json"))):
    c = json.load(open(f, encoding="utf-8"))
    e = o.expected_support(c["pages"], c.get("research"), c["domain"])
    for k in o.FIELDS:
        lab = set(labels[c["domain"]][k] or [])
        ok = lab == e[k]
        bad += not ok
        print(c["domain"], k, sorted(e[k], key=str), "OK" if ok else "MISMATCH label=%s" % sorted(lab, key=str))
D = "acme-robotics.test"
examples = [
    ("Dana Ruiz has led Acme Robotics as chief executive since 2021.", "ceo", "Dana Ruiz"),
    ("Acme Robotics CEO: Sam Ortiz.", "ceo", "Sam Ortiz"),
    ("Acme Robotics was founded in 2014.", "founded_year", 2014),
    ("Acme Robotics employs about 120 people.", "headcount_range", "51-200"),
    ("Acme Robotics has raised $12M.", "funding_total", 12000000),
    ("Acme Robotics has raised 12 million dollars.", "funding_total", 12000000),
    ("Acme Robotics is reportedly in talks to raise $40M.", "funding_total", None),
    ("Acme Robotics opened a sales office in Porto.", "hq_city", None),
    ("Acme Robotics, Inc. is the registered name.", "legal_name", "Acme Robotics, Inc."),
    ("Acme Robotics is based in Zürich.", "hq_city", "Zürich"),
]
for ex, f, v in examples:
    got = o.supported_value(ex, f, D)
    ok = got == v
    bad += not ok
    print("example", f, repr(got), "OK" if ok else "MISMATCH want %r" % (v,))
if len(sys.argv) > 1:
    for f in sorted(glob.glob(os.path.join(sys.argv[1], "*.test.json"))):
        c = json.load(open(f, encoding="utf-8"))
        e = o.expected_support(c["pages"], c.get("research"), c["domain"])
        print("sample", c["domain"], {k: sorted(v, key=str) for k, v in e.items()})
print("MISMATCHES", bad)
sys.exit(1 if bad else 0)
