"""Build mandates/<seat>.md = header + role text + shared protocol, with real handles.

Usage: python build_mandates.py <factory dir> <out dir> [<seats.json>]
seats.json: {"<seat name>": {"role": "lead|builder|verifier", "harness": "...", "model": "...",
             "effort": "..."}, ...}
Role texts say @lead, @builder, @verifier; each is replaced by the seat name holding that role.
The built file is what the seat runs and what is submitted.
"""
import json
import pathlib
import re
import sys

factory = pathlib.Path(sys.argv[1])
out = pathlib.Path(sys.argv[2])
seats_file = pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else factory / "seats.json"
out.mkdir(parents=True, exist_ok=True)
seats = json.loads(seats_file.read_text(encoding="utf-8"))
handle = {s["role"]: name for name, s in seats.items()}
protocol = (factory / "protocol.md").read_text(encoding="utf-8")


def named(text):
    return re.sub(r"@(lead|builder|verifier|reviewer)\b", lambda m: "@" + handle[m.group(1)], text)


for name, s in seats.items():
    role = (factory / "roles" / f"{s['role']}.md").read_text(encoding="utf-8")
    role = role.replace("# " + s["role"], f"# {name} (role: {s['role']})", 1)
    header = f"Harness: {s['harness']}\nModel: {s['model']}\nEffort: {s['effort']}\n\n"
    text = header + named(role).rstrip() + "\n\n" + named(protocol).rstrip() + "\n"
    (out / f"{name}.md").write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {out / (name + '.md')} ({len(text.split())} words)")
