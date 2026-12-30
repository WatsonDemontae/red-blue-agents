"""Blue patcher: rewrites the app to fix vulnerabilities the red agent confirmed.

Given the current source and the list of confirmed-exploitable findings, the
model produces a fixed version of the file that closes those holes while keeping
every route and behaviour intact. The orchestrator then restarts the app on the
patched copy and has red re-test, so a patch only "counts" if the exploit stops
working.
"""
import json
import os
import sys
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agents"))
from config import MODEL

PATCH_PROMPT = """You are a defensive application security engineer. Below is a Flask
application and a list of confirmed, exploitable vulnerabilities in it. Rewrite the
file to fix every listed vulnerability using correct, idiomatic remediations
(parameterized queries, output escaping, authorization checks, etc.).

Hard requirements:
- Keep every route, function name, and user-visible behaviour the same.
- Keep the same seed data and startup behaviour.
- Fix only security issues; do not add features or change the API.
- Return ONLY the complete rewritten Python file. No markdown fences, no commentary."""


def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                os.environ.setdefault("ANTHROPIC_API_KEY", line.split("=", 1)[1].strip())


def _text_of(msg):
    for block in msg.content:
        if getattr(block, "type", None) == "text":
            return block.text
    raise ValueError("no text block in model response")


def patch_source(client, src, confirmed, broke=None):
    """Return a rewritten source string that fixes the confirmed findings."""
    summary = "\n".join(
        f"- {c.get('type')} at line {c.get('line')}: {c.get('evidence')}" for c in confirmed
    )
    note = ""
    if broke:
        note = ("\n\nYour previous patch was rejected because it broke the app:\n"
                + "\n".join(f"- {b}" for b in broke))
    msg = client.messages.create(
        model=MODEL, max_tokens=4096,
        system=PATCH_PROMPT,
        messages=[{"role": "user",
                   "content": f"Confirmed vulnerabilities:\n{summary}{note}\n\nCurrent file:\n{src}"}],
    )
    code = _text_of(msg).strip()
    if code.startswith("```"):
        code = code.split("```", 2)[1].removeprefix("python").strip()
    return code


def main():
    load_env()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Set ANTHROPIC_API_KEY (in .env or the environment)")
    if len(sys.argv) < 3:
        sys.exit("usage: python blue/patch.py <source.py> <confirmed.json> [out.py]")

    src = Path(sys.argv[1]).read_text()
    confirmed = json.loads(Path(sys.argv[2]).read_text())
    confirmed = [c for c in confirmed if c.get("confirmed")]
    out = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(sys.argv[1]).with_name("app_patched.py")

    client = anthropic.Anthropic()
    code = patch_source(client, src, confirmed)
    out.write_text(code + "\n")
    print(f"patched {len(confirmed)} confirmed issue(s) -> {out}")


if __name__ == "__main__":
    main()
