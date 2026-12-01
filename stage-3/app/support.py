"""Appendix A of stage-1.md: sentences, the support rule, value formats, normalisation."""
from __future__ import annotations

import re

FIELDS = ["legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total"]

RANGES = [(1, 10, "1-10"), (11, 50, "11-50"), (51, 200, "51-200"), (201, 500, "201-500"),
          (501, 1000, "501-1000"), (1001, 5000, "1001-5000"), (5001, 10000, "5001-10000")]
RANGE_NAMES = [r[2] for r in RANGES] + ["10001+"]

STATEMENT = {
    "legal_name": ["legal name", "registered name", "registered as", "registered company",
                   "legal entity", "name of record"],
    "hq_city": ["headquartered in", "headquarters in", "head office in", "based in",
                "registered office in", "registered seat in"],
    "ceo": ["chief executive officer", "chief executive", "CEO"],
    "founded_year": ["founded", "founding", "established", "incorporated"],
    "headcount_range": ["employs", "employees", "staff", "people", "headcount", "workforce"],
    "funding_total": ["raised", "funding", "invested", "investment"],
    "cfo": ["chief financial officer", "CFO"],
    "coo": ["chief operating officer", "COO"],
    "cto": ["chief technology officer", "CTO"],
}
TITLES = ["cfo", "coo", "cto"]
NEGATING = ["in talks to", "plans to", "planning to", "wants to", "expects to", "hopes to",
            "aims to", "seeking", "could", "would", "might", "reportedly", "rumoured", "former",
            "formerly", "will become", "not"]
SUFFIXES = ["Inc.", "Corp.", "LLC", "LLP", "L.P.", "Ltd", "Limited", "Pty Ltd", "plc", "PLC",
            "GmbH", "AG", "KG", "SE", "AS", "A/S", "ASA", "AB", "Oy", "Oyj", "B.V.", "N.V.",
            "S.A.", "S.A.S.", "S.L.", "S.r.l.", "S.p.A.", "s.r.o.", "a.s.", "K.K."]
DOT_SUFFIXES = [s for s in SUFFIXES if s.endswith(".")]
CLOSERS = "\"”’)"
WS = re.compile(r"\s+")
# §4 Pages: the name is a capitalised word (A.4: uppercase letter, then 1+ lowercase) or several
# joined by "-". Letters of any alphabet count, as in A.4.
HEADER_LINE = re.compile(r"^([^\s:]+):(?: .*)?$")


def is_header_line(line: str) -> bool:
    m = HEADER_LINE.match(line)
    if not m:
        return False
    return all(_is_cap_word(p) for p in m.group(1).split("-"))


def _is_cap_word(w: str) -> bool:
    return len(w) >= 2 and w[0].isupper() and all(c.islower() for c in w[1:])


def alnum(ch: str) -> bool:
    return ch.isalnum()


def collapse(text: str) -> str:
    return WS.sub(" ", text)


def prose_of(text: str) -> str:
    """The page's prose: everything after the header (§4 Pages)."""
    lines = text.split("\n")
    if not lines or not is_header_line(lines[0].rstrip("\r")):
        return text
    for i, line in enumerate(lines):
        if line.strip("\r") == "":
            return "\n".join(lines[i + 1:])
    return ""


def _suffix_ends_at(line: str, i: int) -> bool:
    """True when the '.' at index i ends a legal-form suffix written as a whole word."""
    for suf in DOT_SUFFIXES:
        start = i + 1 - len(suf)
        if start >= 0 and line[start:i + 1] == suf and (start == 0 or not alnum(line[start - 1])):
            return True
    return False


def split_line(line: str) -> list[str]:
    out, start, i, n = [], 0, 0, len(line)
    while i < n:
        ch = line[i]
        if ch in ".!?":
            j = i + 1
            while j < n and line[j] in CLOSERS:
                j += 1
            if (j >= n or line[j].isspace()) and not (ch == "." and _suffix_ends_at(line, i)):
                out.append(line[start:j])
                start = j
                i = j
                continue
        i += 1
    out.append(line[start:])
    return [s.strip() for s in out if s.strip()]


def sentences(prose: str) -> list[str]:
    res = []
    for line in re.split(r"\r\n|\r|\n", prose):
        res.extend(split_line(line))
    return res


def is_single_sentence(excerpt: str) -> bool:
    return len(split_line(collapse(excerpt))) == 1


def _phrase_re(phrase: str) -> re.Pattern:
    body = re.escape(phrase).replace(r"\ ", " ")
    return re.compile(r"(?<![^\W_])" + body + r"(?![^\W_])", re.IGNORECASE)


_PHRASES = {f: [_phrase_re(p) for p in ps] for f, ps in STATEMENT.items()}
_NEG = [_phrase_re(p) for p in NEGATING]


def company_name(domain: str) -> str:
    return domain.split(".")[0].replace("-", " ")


def _name_spans(s: str, domain: str) -> list[tuple[int, int]]:
    spans = []
    for rx in (_phrase_re(domain), _phrase_re(company_name(domain))):
        spans += [(m.start(), m.end()) for m in rx.finditer(s)]
    return sorted(spans)


# ---- words -------------------------------------------------------------------------------
_LETTERS = re.compile(r"[^\W\d_]+")


def _words(s: str):
    """Maximal letter runs with no letter or digit directly before or after."""
    out = []
    for m in _LETTERS.finditer(s):
        a, b = m.start(), m.end()
        if (a > 0 and s[a - 1].isdigit()) or (b < len(s) and s[b].isdigit()):
            continue
        out.append((a, b, m.group()))
    return out


def _is_cap(w: str) -> bool:
    return len(w) >= 2 and w[0].isupper() and all(c.islower() for c in w[1:])


def _is_upper(w: str) -> bool:
    return len(w) >= 2 and all(c.isupper() for c in w)


# ---- numbers and amounts -----------------------------------------------------------------
_NUMSPAN = re.compile(r"\d+(?:[.,]\d+)*")
_VALIDNUM = re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$")


def _numbers(s: str):
    """(start, end, text) of every number (A.4)."""
    out = []
    for m in _NUMSPAN.finditer(s):
        a, b = m.start(), m.end()
        t = m.group()
        if not _VALIDNUM.match(t):
            continue
        if (a > 0 and s[a - 1].isalpha()) or (b < len(s) and s[b].isalpha()):
            continue
        out.append((a, b, t))
    return out


_SCALE = {"k": 1000, "thousand": 1000, "m": 10**6, "mn": 10**6, "million": 10**6,
          "bn": 10**9, "billion": 10**9}
_AMT1 = re.compile(r"(US\$|USD|\$) ?(\d+(?:[.,]\d+)*)(mn|bn|k|m| thousand| million| billion)?",
                   re.IGNORECASE)
_AMT2 = re.compile(r"(\d+(?:[.,]\d+)*)( thousand| million| billion)? (US dollars|dollars)",
                   re.IGNORECASE)


def _num_value(t: str):
    from decimal import Decimal
    return Decimal(t.replace(",", ""))


def _amounts(s: str):
    """(start, end, value-or-None) of every amount (A.4); value None when not whole dollars."""
    out, i, n = [], 0, len(s)
    while i < n:
        found = None
        if i == 0 or not alnum(s[i - 1]):
            for rx in (_AMT1, _AMT2):
                m = rx.match(s, i)
                if not m:
                    continue
                num = m.group(2) if rx is _AMT1 else m.group(1)
                if not _VALIDNUM.match(num):
                    continue
                scale_txt = (m.group(3) if rx is _AMT1 else m.group(2)) or ""
                end = m.end()
                if rx is _AMT1 and scale_txt and end < n and alnum(s[end]):
                    # scale letters glued to more letters: retry without the scale
                    end = m.start(3)
                    scale_txt = ""
                if end < n and alnum(s[end]):
                    continue
                scale = _SCALE.get(scale_txt.strip().lower(), 1)
                v = _num_value(num) * scale
                val = int(v) if v == v.to_integral_value() else None
                found = (i, end, val)
                break
        if found:
            out.append(found)
            i = found[1]
        else:
            i += 1
    return out


def _range_of(n: int):
    for lo, hi, name in RANGES:
        if lo <= n <= hi:
            return name
    return "10001+" if n >= 10001 else None


# ---- per-field values ---------------------------------------------------------------------
def _legal_names(s: str, domain: str):
    vals = []
    words = _words(s)
    for a, e in _name_spans(s, domain):
        pos = e
        while True:
            hit = None
            for suf in sorted(SUFFIXES, key=len):
                for pre in (", ", " "):
                    t = pre + suf
                    if s.startswith(t, pos):
                        end = pos + len(t)
                        if end >= len(s) or not alnum(s[end]):
                            if hit is None or end < hit:
                                hit = end
            if hit is not None:
                vals.append(s[a:hit])
                break
            nxt = next((w for w in words if w[0] == pos + 1), None)
            if pos < len(s) and s[pos] == " " and nxt and (_is_cap(nxt[2]) or _is_upper(nxt[2])):
                pos = nxt[1]
                continue
            break
    return vals


def _cities(s: str):
    vals = []
    words = _words(s)
    by_start = {w[0]: w for w in words}
    by_end = {w[1]: w for w in words}
    for rx in _PHRASES["hq_city"]:
        for m in rx.finditer(s):
            p = m.end()
            if p >= len(s) or s[p] != " ":
                continue
            w = by_start.get(p + 1)
            if not w or not _is_cap(w[2]):
                continue
            # not part of a longer run: the word before must not be a capitalised word joined to it
            prev = by_end.get(p)
            if prev and _is_cap(prev[2]):
                continue
            end = w[1]
            while end < len(s) and s[end] in " -":
                nw = by_start.get(end + 1)
                if nw and _is_cap(nw[2]):
                    end = nw[1]
                else:
                    break
            vals.append(s[p + 1:end])
    return vals


def _ceos(s: str, domain: str, field: str = "ceo"):
    chars = list(s)
    spans = [(m.start(), m.end()) for m in _phrase_re(company_name(domain)).finditer(s)]
    for rx in _PHRASES[field]:
        spans += [(m.start(), m.end()) for m in rx.finditer(s)]
    for a, b in spans:
        for k in range(a, b):
            chars[k] = "\x00"
    t = "".join(chars)
    words = [w for w in _words(t) if _is_cap(w[2])]
    vals, run = [], []

    def flush():
        if 2 <= len(run) <= 3:
            vals.append(t[run[0][0]:run[-1][1]])

    for w in words:
        if run and run[-1][1] + 1 == w[0] and t[run[-1][1]] == " ":
            run.append(w)
        else:
            flush()
            run = [w]
    flush()
    return vals


def _in_amount(a, b, amounts):
    return any(x <= a and b <= y for x, y, _ in amounts)


def values_for(field: str, s: str, domain: str) -> list:
    if field == "legal_name":
        return _legal_names(s, domain)
    if field == "hq_city":
        return _cities(s)
    if field in ("ceo", "cfo", "coo", "cto"):
        return _ceos(s, domain, field)
    amounts = _amounts(s)
    if field == "funding_total":
        return [v for _, _, v in amounts if v is not None]
    nums = [(a, b, t) for a, b, t in _numbers(s) if not _in_amount(a, b, amounts)]
    if field == "founded_year":
        return [int(t) for _, _, t in nums if re.fullmatch(r"\d{4}", t) and 1800 <= int(t) <= 2099]
    if field == "headcount_range":
        out = []
        for _, _, t in nums:
            if "." in t:
                continue
            n = int(t.replace(",", ""))
            if n >= 1:
                out.append(_range_of(n))
        return out
    return []


def supported_value(field: str, excerpt: str, domain: str):
    """The value V the excerpt supports for field of the company at domain, or None (A.2)."""
    s = collapse(excerpt).strip()
    if not s or len(s) > 500 or not is_single_sentence(s):
        return None
    if not any(rx.search(s) for rx in (_phrase_re(domain), _phrase_re(company_name(domain)))):
        return None
    if not any(rx.search(s) for rx in _PHRASES[field]):
        return None
    if any(rx.search(s) for rx in _NEG):
        return None
    vals = values_for(field, s, domain)
    if not vals or any(v != vals[0] for v in vals):
        return None
    return vals[0]


def normalise_claim(field: str, value):
    """A research answer's claimed value in API form, or None when it cannot be read."""
    if value is None or isinstance(value, bool):
        return None
    if field in ("legal_name", "hq_city", "ceo"):
        return value.strip() if isinstance(value, str) else None
    if field == "founded_year":
        if isinstance(value, int):
            return value
        if isinstance(value, str) and re.fullmatch(r"\s*\d{4}\s*", value):
            return int(value)
        return None
    if field == "funding_total":
        if isinstance(value, (int, float)) and float(value).is_integer():
            return int(value)
        if isinstance(value, str):
            t = value.strip()
            if re.fullmatch(r"\d+", t):
                return int(t)
            am = _amounts(t)
            if len(am) == 1 and am[0][2] is not None:
                return am[0][2]
        return None
    if field == "headcount_range":
        if isinstance(value, str) and value.strip() in RANGE_NAMES:
            return value.strip()
        if isinstance(value, int) and value >= 1:
            return _range_of(value)
        if isinstance(value, str) and re.fullmatch(r"\s*[\d,]+\s*", value):
            try:
                return _range_of(int(value.replace(",", "")))
            except ValueError:
                return None
        return None
    return None
