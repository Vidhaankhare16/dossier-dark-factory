"""Scan a file or directory for credential shapes (the shapes `harness check` flags, plus a few).

Usage:
  python scan_secrets.py <path> [<path> ...]            report findings (values masked), exit 1 if any
  python scan_secrets.py --redact <room.json> <out.json> write a copy with each flagged value
                                                         replaced by [REDACTED], nothing else changed
"""
import pathlib
import re
import sys

PATTERNS = [
    ("bearer", re.compile(r"Bearer\s+(?=[A-Za-z0-9._~+/=-]*\d)([A-Za-z0-9._~+/=-]{20,})")),
    ("sk-key", re.compile(r"\b(sk-[A-Za-z0-9_-]{16,})")),
    ("github", re.compile(r"\b((?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("aws", re.compile(r"\b((?:AKIA|ASIA)[A-Z0-9]{16})\b")),
    ("assign", re.compile(r"(?i)\b[A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD)\s*[=:]\s*[\"']?([^\s\"'$<>{}\[\],]{8,})")),
    ("userpass-url", re.compile(r"[a-z][a-z0-9+.-]*://[^/\s:@\"']+:([^/\s:@\"']+)@")),
]
SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__"}
PLACEHOLDERS = {"[REDACTED]", "[redacted]", "unavailable", "placeholder"}


def scan_text(text):
    for name, rx in PATTERNS:
        for m in rx.finditer(text):
            val = m.group(1)
            if val in PLACEHOLDERS or val.startswith("${") or val.startswith("$"):
                continue
            yield name, m.start(1), m.end(1), val


def files(paths):
    for p in map(pathlib.Path, paths):
        if p.is_file():
            yield p
        else:
            for f in p.rglob("*"):
                if f.is_file() and not (SKIP_DIRS & set(f.parts)):
                    yield f


def main():
    if sys.argv[1] == "--redact":
        src, dst = pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
        text = src.read_text(encoding="utf-8")
        spans = sorted({(s, e) for _, s, e, _ in scan_text(text)}, reverse=True)
        for s, e in spans:
            text = text[:s] + "[REDACTED]" + text[e:]
        dst.write_text(text, encoding="utf-8", newline="")
        print(f"redacted {len(spans)} value(s) -> {dst}")
        return 0
    found = 0
    for f in files(sys.argv[1:]):
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for name, s, _, val in scan_text(text):
            line = text.count("\n", 0, s) + 1
            print(f"{f}:{line}: {name}: {val[:4]}…({len(val)} chars)")
            found += 1
    print(f"{found} finding(s)")
    return 1 if found else 0


sys.exit(main())
