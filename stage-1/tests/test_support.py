"""Table test of app/support.py against the examples in stage-1.md §4 and Appendix A."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import support as s  # noqa: E402

D = "acme-robotics.test"
CASES = [
    ("ceo", "Dana Ruiz has led Acme Robotics as chief executive since 2021.", "Dana Ruiz"),
    ("ceo", "Acme Robotics CEO: Sam Ortiz.", "Sam Ortiz"),
    ("founded_year", "Acme Robotics was founded in 2014.", 2014),
    ("headcount_range", "Acme Robotics employs about 120 people.", "51-200"),
    ("funding_total", "Acme Robotics is reportedly in talks to raise $40M.", None),
    ("hq_city", "Acme Robotics opened a sales office in Porto.", None),
    ("funding_total", "Acme Robotics has raised $12M.", 12000000),
    ("funding_total", "Acme Robotics has raised 12 million dollars.", 12000000),
    ("funding_total", "Acme Robotics has raised EUR 12 million.", None),
    ("funding_total", "Acme Robotics has raised $1.2345k.", None),
    ("legal_name", "The registered name is Acme Robotics, Inc. and nothing else.", "Acme Robotics, Inc."),
    ("hq_city", "Acme Robotics is headquartered in Zürich, Switzerland.", "Zürich"),
    ("hq_city", "Acme Robotics is based in San Francisco.", "San Francisco"),
    ("headcount_range", "Acme Robotics has 51-200 employees.", "51-200"),
    ("headcount_range", "Acme Robotics, founded in 2014, employs 120 people.", None),
    ("founded_year", "Acme Robotics, founded in 2014, employs 120 people.", 2014),
    ("ceo", "Acme Robotics is not led by CEO Dana Ruiz.", None),
    ("founded_year", "Acme Robotics was founded in 2014. It grew.", None),
]
fails = 0
for f, ex, want in CASES:
    got = s.supported_value(f, ex, D)
    if got != want:
        fails += 1
        print("FAIL", f, repr(ex), "got", repr(got), "want", repr(want))
# header rules (§4 Pages)
hdr = [("CEO: Sam Ortiz runs Acme Robotics.\nAcme Robotics was founded in 2014.", True),
       ("Kind: news\nFacts: {}\n\nAcme Robotics was founded in 2014.", True),
       ("Kind: news\nFacts: {}", False)]
for text, has_prose in hdr:
    if bool(s.prose_of(text).strip()) != has_prose:
        fails += 1
        print("FAIL prose_of", repr(text))
if s.prose_of(hdr[0][0]) != hdr[0][0]:
    fails += 1
    print("FAIL CEO: line must not be a header")
n = len(CASES) + len(hdr) + 1
print(f"support: {n - fails} passed, {fails} failed")
sys.exit(1 if fails else 0)
