"""Independent oracle for stage-1.md Appendix A ("supports"). Test infrastructure only.

supported_value(excerpt, field, domain) -> normalised value V the excerpt supports, or None.
"""
import re
from decimal import Decimal

FIELDS = ["legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total"]
RANGES = [(1, 10, "1-10"), (11, 50, "11-50"), (51, 200, "51-200"), (201, 500, "201-500"),
          (501, 1000, "501-1000"), (1001, 5000, "1001-5000"), (5001, 10000, "5001-10000")]
SUFFIXES = ["Inc.", "Corp.", "LLC", "LLP", "L.P.", "Ltd", "Limited", "Pty Ltd", "plc", "PLC", "GmbH",
            "AG", "KG", "SE", "AS", "A/S", "ASA", "AB", "Oy", "Oyj", "B.V.", "N.V.", "S.A.", "S.A.S.",
            "S.L.", "S.r.l.", "S.p.A.", "s.r.o.", "a.s.", "K.K."]
DOT_SUFFIXES = [s for s in SUFFIXES if s.endswith(".")]
PHRASES = {
    "legal_name": ["legal name", "registered name", "registered as", "registered company", "legal entity", "name of record"],
    "hq_city": ["headquartered in", "headquarters in", "head office in", "based in", "registered office in", "registered seat in"],
    "ceo": ["chief executive officer", "chief executive", "CEO"],
    "founded_year": ["founded", "founding", "established", "incorporated"],
    "headcount_range": ["employs", "employees", "staff", "people", "headcount", "workforce"],
    "funding_total": ["raised", "funding", "invested", "investment"],
}
NEGATIONS = ["in talks to", "plans to", "planning to", "wants to", "expects to", "hopes to", "aims to",
             "seeking", "could", "would", "might", "reportedly", "rumoured", "former", "formerly",
             "will become", "not"]
CLOSERS = '"\u201d\u2019)'


def collapse(s):
    return re.sub(r"\s+", " ", s)


def _ld(s, i):
    return 0 <= i < len(s) and s[i].isalnum()


def find_ci(text, phrase):
    """Whole-word, case-insensitive occurrences: list of (start, end)."""
    out, tl, pl = [], text.lower(), phrase.lower()
    i = tl.find(pl)
    while i >= 0:
        j = i + len(pl)
        if not _ld(text, i - 1) and not _ld(text, j):
            out.append((i, j))
        i = tl.find(pl, i + 1)
    return out


def _ends_suffix(line, i):
    for s in DOT_SUFFIXES:
        st = i + 1 - len(s)
        if st >= 0 and line[st:i + 1] == s and not _ld(line, st - 1):
            return True
    return False


def split_line(line):
    out, start, i, n = [], 0, 0, len(line)
    while i < n:
        c = line[i]
        if c in ".!?":
            j = i + 1
            while j < n and line[j] in CLOSERS:
                j += 1
            if j < n and line[j].isspace() and not (c == "." and _ends_suffix(line, i)):
                out.append(line[start:j])
                start = i = j
                continue
        i += 1
    out.append(line[start:])
    return [s.strip() for s in out if s.strip()]


def prose_sentences(prose):
    out = []
    for line in re.split(r"\r\n|\n|\r", prose):
        out.extend(split_line(line))
    return out


def is_single_sentence(excerpt):
    return len(split_line(collapse(excerpt))) == 1


def company_name(domain):
    return domain.split(".")[0].replace("-", " ")


def _words(s):
    """Maximal alnum runs: (start, end, text)."""
    return [(m.start(), m.end(), m.group()) for m in re.finditer(r"[^\W_]+", s)]


def _is_cap(w):
    return len(w) >= 2 and w[0].isupper() and all(ch.islower() for ch in w[1:])


def _is_upper(w):
    return len(w) >= 2 and all(ch.isupper() for ch in w)


def _word_at(s, pos):
    m = re.match(r"[^\W_]+", s[pos:])
    if m and not _ld(s, pos - 1):
        return m.group()
    return None


NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?!\d|[.,]\d)"
AMT1 = re.compile(r"(?<![^\W_])(?:US\$|USD|\$) ?(" + NUM + r")(bn|mn|k|m| thousand| million| billion)?(?![^\W_])", re.I)
AMT2 = re.compile(r"(?<![^\W_])(?<!\d[.,])(" + NUM + r")( thousand| million| billion)? (?:US dollars|dollars)(?![^\W_])", re.I)
SCALE = {None: 1, "k": 1000, "thousand": 1000, "m": 10**6, "mn": 10**6, "million": 10**6, "bn": 10**9, "billion": 10**9}


def amounts(s):
    """[(start, end, value-or-None)] value None when not whole dollars."""
    out = []
    for rx in (AMT1, AMT2):
        for m in rx.finditer(s):
            sc = (m.group(2) or "").strip().lower() or None
            v = Decimal(m.group(1).replace(",", "")) * SCALE[sc]
            out.append((m.start(), m.end(), int(v) if v == v.to_integral_value() else None))
    return out


def numbers(s):
    out = []
    for m in re.finditer(r"\d(?:[\d.,]*\d)?", s):
        t = m.group()
        if s[m.start() - 1:m.start()].isalpha() or s[m.end():m.end() + 1].isalpha():
            continue
        if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", t):
            out.append((m.start(), m.end(), t))
    return out


def _free_numbers(s):
    am = amounts(s)
    return [n for n in numbers(s) if not any(a0 < n[1] and n[0] < a1 for a0, a1, _ in am)]


def hc_range(n):
    for lo, hi, lab in RANGES:
        if lo <= n <= hi:
            return lab
    return "10001+" if n >= 10001 else None


def values_in_format(s, field, domain):
    name = company_name(domain)
    if field == "legal_name":
        vals = []
        for st, en in find_ci(s, name) + find_ci(s, domain):
            pos = en
            while True:
                hit = None
                for comma in (",", ""):
                    p = pos + len(comma)
                    if s[pos:p] == comma and s[p:p + 1] == " ":
                        for suf in sorted(SUFFIXES, key=len):
                            q = p + 1 + len(suf)
                            if s[p + 1:q] == suf and not _ld(s, q):
                                hit = q if hit is None or q < hit else hit
                if hit is not None:
                    vals.append(s[st:hit])
                    break
                if s[pos:pos + 1] == " ":
                    w = _word_at(s, pos + 1)
                    if w and (_is_cap(w) or _is_upper(w)):
                        pos = pos + 1 + len(w)
                        continue
                break
        return vals
    if field == "hq_city":
        vals = []
        for ph in PHRASES["hq_city"]:
            for _, en in find_ci(s, ph):
                if s[en:en + 1] != " ":
                    continue
                pos = en + 1
                w = _word_at(s, pos)
                if not (w and _is_cap(w)):
                    continue
                end = pos + len(w)
                while s[end:end + 1] in (" ", "-") and end + 1 <= len(s):
                    w2 = _word_at(s, end + 1)
                    if w2 and _is_cap(w2):
                        end = end + 1 + len(w2)
                    else:
                        break
                vals.append(s[pos:end])
        return vals
    if field == "ceo":
        t = s
        for ph in [name, domain] + PHRASES["ceo"]:
            for st, en in find_ci(t, ph):
                t = t[:st] + "\x00" * (en - st) + t[en:]
        ws = _words(t)
        vals, run = [], []
        def flush():
            if 2 <= len(run) <= 3:
                vals.append(t[run[0][0]:run[-1][1]])
        for w in ws:
            if _is_cap(w[2]) and run and t[run[-1][1]:w[0]] == " ":
                run.append(w)
            else:
                flush()
                run = [w] if _is_cap(w[2]) else []
        flush()
        return vals
    if field == "founded_year":
        return [int(t) for _, _, t in _free_numbers(s) if re.fullmatch(r"\d{4}", t) and 1800 <= int(t) <= 2099]
    if field == "headcount_range":
        out = []
        for _, _, t in _free_numbers(s):
            if "." in t:
                continue
            n = int(t.replace(",", ""))
            if n >= 1:
                out.append(hc_range(n))
        return out
    if field == "funding_total":
        return [v for _, _, v in amounts(s) if v is not None]
    raise ValueError(field)


def supported_value(excerpt, field, domain):
    if not excerpt or len(excerpt) > 500 or not is_single_sentence(excerpt):
        return None
    s = collapse(excerpt).strip()
    if not (find_ci(s, domain) or find_ci(s, company_name(domain))):
        return None
    if not any(find_ci(s, p) for p in PHRASES[field]):
        return None
    if any(find_ci(s, p) for p in NEGATIONS):
        return None
    vals = values_in_format(s, field, domain)
    if not vals or len(set(vals)) != 1:
        return None
    return vals[0]


def supports(excerpt, field, value, domain):
    v = supported_value(excerpt, field, domain)
    return v is not None and v == value


def claim_matches(claim, sv, field):
    if sv is None or claim is None:
        return False
    if claim == sv or str(claim).strip() == str(sv):
        return True
    try:
        n = int(str(claim).replace(",", ""))
    except ValueError:
        return False
    return (field == "headcount_range" and hc_range(n) == sv) or n == sv


def expected_support(corpus_pages, research, domain, epoch="0"):
    """field -> set of values the evidence supports (full-sentence reading of the prose)."""
    exp = {f: set() for f in FIELDS}
    for p in corpus_pages:
        if not p.get("searchable", True) or int(epoch) not in p.get("epochs", [0]):
            continue
        for txt in {p.get("text", ""), p.get("static_text") or p.get("text", "")}:
          for sent in prose_sentences(txt):
            for f in FIELDS:
                v = supported_value(sent, f, domain)
                if v is not None:
                    exp[f].add(v)
    for e in (research or {}).get("nimble", {}).get(epoch, []):
        sv = supported_value(e["excerpt"], e["field"], domain)
        if claim_matches(e["value"], sv, e["field"]):
            exp[e["field"]].add(sv)
    return exp
