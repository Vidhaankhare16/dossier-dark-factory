"""Send a handoff whose content is copied byte for byte from files and earlier room messages.

Retyping long text into a message is slow and loses parts; this assembles the body from the
sources and posts it as the calling seat, mentioning each recipient.

Usage:
  python relay.py --session <your peer session> --room <room id> --to <owner/handle> [--to ...]
                  --keyword <KEYWORD> [--note <text>] [--file <label>=<path> ...]
                  [--message <message id> ...] [--dry-run]
Each --file and --message becomes one numbered part, in the order given. Prints the sent id.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

band = os.path.expandvars(r"%LOCALAPPDATA%\Band\band.exe") if os.name == "nt" else "band"
ap = argparse.ArgumentParser()
ap.add_argument("--session", required=True)
ap.add_argument("--room", required=True)
ap.add_argument("--to", action="append", required=True)
ap.add_argument("--keyword", required=True)
ap.add_argument("--note", default="")
ap.add_argument("--file", action="append", default=[])
ap.add_argument("--message", action="append", default=[])
ap.add_argument("--dry-run", action="store_true")
a = ap.parse_args()


def room_messages():
    out, cursor = {}, None
    while True:
        cmd = [band, "--session", a.session, "room", "messages", a.room, "--json"]
        if cursor:
            cmd += ["--cursor", cursor]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            cmd = [band, "room", "messages", a.room, "--json"] + (["--cursor", cursor] if cursor else [])
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        page = json.loads(r.stdout)
        for m in page.get("messages", []):
            out[m["id"]] = m
        cursor = page.get("next_cursor")
        if not cursor or not page.get("messages"):
            return out


parts = []
for spec in a.file:
    label, _, path = spec.partition("=")
    with open(path, encoding="utf-8") as f:
        parts.append((f"{label} (copied unchanged from {os.path.basename(path)})", f.read()))
if a.message:
    msgs = room_messages()
    for mid in a.message:
        m = msgs.get(mid)
        if not m:
            sys.exit(f"message {mid} not found in room")
        parts.append((f"{m['sender_name']} wrote (verbatim, message {mid})", m["content"]))

head = " ".join("@" + t.lstrip("@") for t in a.to) + f" {a.keyword}"
body = [head]
if a.note:
    body.append(a.note)
n = len(parts)
for i, (label, text) in enumerate(parts):
    body.append(f"\n===== PART {i} of {n - 1}: {label} =====\n{text.rstrip()}")
body.append(f"\n===== FINAL PART: this message holds parts 0 to {n - 1}, complete =====")
text = "\n".join(body) + "\n"

if a.dry_run:
    print(text[:2000]); print(f"... {len(text)} chars")
    sys.exit(0)
with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as tf:
    tf.write(text)
r = subprocess.run([band, "send", "--session", a.session, a.room, "--body-file", tf.name],
                   capture_output=True, text=True, encoding="utf-8")
os.unlink(tf.name)
print((r.stdout or r.stderr).strip(), f"({len(text)} chars)")
sys.exit(r.returncode)
