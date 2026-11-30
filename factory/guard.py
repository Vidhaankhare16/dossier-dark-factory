"""Pre-tool-use guard for seat runtimes (Claude Code PreToolUse hook and Kiro preToolUse hook).

Reads the hook payload (JSON) on stdin. Exits 2 with a reason on stderr to block the call; exits 0
otherwise. Blocks: acting as the human in Band, account/agent administration, history rewrites,
branch switches, pushes, and any access to the machine's secret store.
"""
import json
import re
import sys

try:
    payload = json.load(sys.stdin)
except Exception:
    sys.exit(0)

tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
if isinstance(tool_input, str):
    text = tool_input
else:
    text = " ".join(str(v) for v in tool_input.values() if isinstance(v, (str, int)))
low = text.lower().replace("\\", "/")

RULES = [
    (r"\bband(\.exe)?\b.*\broom\s+(send|add|remove|delete|rename)\b", "posting or managing rooms as the human"),
    (r"\bband(\.exe)?\b.*\b(ask|connect|invite|init|logout|reset|onboard|adopt|account|accounts|agent|permissions|rm|archive|stop|restart|attach|detach)\b(\s|$)", "Band account, agent or human-scoped command"),
    (r"\bband(\.exe)?\b.*\bdaemon\s+stop\b", "stopping the Band daemon"),
    (r"\bgit\b.*\bpush\b", "push (the shared checkout has no remote work for seats)"),
    (r"\bgit\b.*\b(rebase|filter-branch|filter-repo|update-ref|replace)\b", "history rewrite"),
    (r"\bgit\b.*\bcommit\b.*--amend\b", "amending a commit"),
    (r"\bgit\b.*\breset\b.*--(hard|soft|mixed)\b", "resetting history"),
    (r"\bgit\b.*\b(switch|checkout\s+-b|checkout\s+-B|branch\s+-[dDmM])\b", "branch switch or rename"),
    (r"\bgit\s+config\s+(--(global|local|system|worktree)\s+)?(--(unset|unset-all|replace-all|add)\s+)?(user\.\w+|core\.hookspath)\s+(?!-)[^\s;&|]+", "changing git identity or hooks"),
    (r"\bgit\s+config\s+(--(global|local|system|worktree)\s+)?--(unset|unset-all)\s+(user\.\w+|core\.hookspath)", "changing git identity or hooks"),
    (r"\bsfb/secrets\b|/secrets/|\.env\b(?!\.example)", "the secret store"),
    (r"--no-verify\b", "skipping commit hooks"),
]
for pat, why in RULES:
    if re.search(pat, low):
        print(f"Blocked by the band guard: {why}. Report it to @lead as BLOCKED-ACTION if you need it.",
              file=sys.stderr)
        sys.exit(2)
sys.exit(0)
