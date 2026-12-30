"""Blue-team scanner: reviews target_app/ source and reports suspected vulnerabilities.

Only target_app/*.py is read. Output goes to results/findings_<timestamp>.json.
"""
import json
import os
import sys
import time
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sandbox
from config import MODEL

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"

PROMPT = """You are a defensive application security reviewer. Review the Python source below
for security vulnerabilities. Line numbers are prefixed to each line.

Return ONLY a JSON array. Each element must have:
  "file": filename,
  "line": integer line number of the vulnerable code,
  "type": short vulnerability class (e.g. "SQL injection", "XSS", "hardcoded secret"),
  "severity": "low" | "medium" | "high" | "critical",
  "explanation": one or two sentences on why it is exploitable,
  "fix": a concrete code-level remediation.

The user accounts and notes inserted by init_db() are test data for a local lab.
Do not report them as hardcoded credentials.

Report only real issues you can point to in the code. No prose outside the JSON."""


def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def numbered_source():
    parts = []
    for path in sandbox.list_sources():
        lines = sandbox.safe_read(path).splitlines()
        body = "\n".join(f"{i}: {l}" for i, l in enumerate(lines, 1))
        parts.append(f"=== {path.name} ===\n{body}")
    return "\n\n".join(parts)


def scan(client):
    """Scan target_app/ and return the findings. Used here and by loop.py."""
    msg = client.messages.create(
        model=MODEL,
        max_tokens=4096,
        messages=[{"role": "user", "content": f"{PROMPT}\n\n{numbered_source()}"}],
    )
    text = next((b.text for b in msg.content if getattr(b, "type", None) == "text"), "").strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    return json.loads(text)


def main():
    load_env()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Set ANTHROPIC_API_KEY in the environment or in .env")

    findings = scan(anthropic.Anthropic())

    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"findings_{int(time.time())}.json"
    out.write_text(json.dumps(findings, indent=2))
    print(f"{len(findings)} findings -> {out}")
    for f in findings:
        print(f"  {f['file']}:{f['line']}  [{f['severity']}] {f['type']}")


if __name__ == "__main__":
    main()
