"""Red/blue adversarial loop.

Round 0:  blue scans the target -> findings
          red exploits each against the live app -> confirmed set
Each round:
          blue patches the confirmed vulnerabilities
          the patched app is launched and red REPLAYS the same exploits
          a vuln is "fixed" only if its exploit no longer works
          whatever still works is fed back to blue for another round

The answer key is never involved here -- success is decided purely by whether
red can still break the running app. That keeps the loop honest and keeps the
ground truth out of both agents.

    # nothing else needs to be running; the loop starts/stops the app itself
    python loop.py
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import requests
import anthropic

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "agents"))
sys.path.insert(0, str(ROOT / "red"))
sys.path.insert(0, str(ROOT / "blue"))
sys.path.insert(0, str(ROOT / "tests"))
import scanner          # blue static scanner
import exploit          # red agent (importable helpers)
import patch            # blue patcher
import smoke            # functional checks

RESULTS = ROOT / "results"
WORK = RESULTS / "loop"
BASE_URL = exploit.BASE_URL
MAX_ROUNDS = 3
ORIGINAL_APP = ROOT / "target_app" / "app.py"


def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                os.environ.setdefault("ANTHROPIC_API_KEY", line.split("=", 1)[1].strip())


def start_app(app_path, cwd):
    """Launch the Flask app as a subprocess and wait until it answers. Returns the
    process, or None if it never came up (e.g. a patch that doesn't run)."""
    db = Path(cwd) / "notevault.db"
    if db.exists():
        db.unlink()  # fresh seed each launch
    proc = subprocess.Popen(
        [sys.executable, str(app_path)], cwd=str(cwd),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    for _ in range(25):
        try:
            requests.get(BASE_URL, timeout=1)
            return proc
        except requests.exceptions.RequestException:
            if proc.poll() is not None:  # process already exited -> patch is broken
                return None
            time.sleep(0.4)
    proc.terminate()
    return None


def stop_app(proc):
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def replay(client, confirmed):
    """Re-run each confirmed finding's stored exploit against whatever app is up now.
    Returns the subset that still works."""
    still = []
    for c in confirmed:
        if not c.get("plan"):
            continue
        try:
            status, body = exploit.run_exploit(c["plan"], BASE_URL)
            verdict = exploit.judge(client, c["plan"], status, body)
            if verdict.get("confirmed"):
                still.append({**c, "evidence": verdict.get("evidence", c["evidence"])})
        except requests.exceptions.RequestException:
            still.append(c)  # could not test it, so don't call it fixed
    return still


def main():
    load_env()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Set ANTHROPIC_API_KEY (in .env or the environment)")
    WORK.mkdir(parents=True, exist_ok=True)
    client = anthropic.Anthropic()
    transcript = []

    # ---- Round 0: scan, then confirm against the original app -------------
    print("[blue] scanning target...")
    findings = scanner.scan(client)
    stamp = int(time.time())
    findings_out = RESULTS / f"findings_{stamp}.json"
    findings_out.write_text(json.dumps(findings, indent=2))
    print(f"[blue] {len(findings)} findings -> {findings_out}")

    print("[red] confirming against live app...")
    proc = start_app(ORIGINAL_APP, ORIGINAL_APP.parent)
    if not proc:
        sys.exit("could not start the target app")
    broken = smoke.check(BASE_URL)
    if broken:
        stop_app(proc)
        sys.exit(f"smoke test fails on the unpatched app: {broken}")
    src = exploit.app_source()
    confirmed, unconfirmed = [], []
    for f in findings:
        try:
            r = exploit.confirm(client, f, src)
            if r["confirmed"]:
                confirmed.append(r)
                print(f"  [CONFIRMED] {r['type']} (line {r['line']})")
            else:
                unconfirmed.append({"type": r["type"], "line": r["line"],
                                    "reason": r["evidence"]})
        except Exception as e:
            unconfirmed.append({"type": f.get("type"), "line": f.get("line"),
                                "reason": f"error: {type(e).__name__}"})
            print(f"  [error] {f.get('type')}: {type(e).__name__}")
    stop_app(proc)
    transcript.append({"round": 0, "action": "scan+confirm",
                       "confirmed": [c["type"] + f" (line {c['line']})" for c in confirmed],
                       "unconfirmed": unconfirmed})
    print(f"[red] {len(confirmed)} exploitable")
    if unconfirmed:
        print(f"[red] {len(unconfirmed)} not confirmed, will not be patched -- review by hand:")
        for u in unconfirmed:
            print(f"  [UNCONFIRMED] {u['type']} (line {u['line']})")
    print()

    current_src = ORIGINAL_APP.read_text()
    patched_path = WORK / "app.py"

    # ---- Patch / re-test rounds -------------------------------------------
    broke = []  # smoke test failures from a rejected patch
    for rnd in range(1, MAX_ROUNDS + 1):
        if not confirmed:
            break
        print(f"=== round {rnd}: blue patches {len(confirmed)} issue(s) ===")
        candidate = patch.patch_source(client, current_src, confirmed, broke)
        patched_path.write_text(candidate + "\n")

        proc = start_app(patched_path, WORK)
        if not proc:
            print("[blue] patched app failed to start -- discarding this patch")
            transcript.append({"round": rnd, "action": "patch", "result": "patch did not run"})
            broke = ["the app did not start"]
            continue

        broke = smoke.check(BASE_URL)
        if broke:
            stop_app(proc)
            print("[test] patch broke the app -- discarding this patch")
            for b in broke:
                print(f"  [BROKEN] {b}")
            transcript.append({"round": rnd, "action": "patch",
                               "result": "patch broke the app", "failures": broke})
            continue
        current_src = candidate

        print("[red] re-testing patched app...")
        still = replay(client, confirmed)
        stop_app(proc)

        # compare by location: the judge words its evidence differently each run
        open_keys = {(c["line"], c["type"]) for c in still}
        fixed = [c for c in confirmed if (c["line"], c["type"]) not in open_keys]
        for c in fixed:
            print(f"  [FIXED] {c['type']} (line {c['line']})")
        for c in still:
            print(f"  [STILL VULNERABLE] {c['type']} (line {c['line']})")
        transcript.append({"round": rnd, "action": "patch+retest",
                           "fixed": [f"{c['type']} (line {c['line']})" for c in fixed],
                           "still_vulnerable": [f"{c['type']} (line {c['line']})" for c in still]})
        confirmed = still
        print()

    out = RESULTS / f"loop_{int(time.time())}.json"
    out.write_text(json.dumps(transcript, indent=2))
    status = "ALL CONFIRMED VULNS PATCHED" if not confirmed else f"{len(confirmed)} still exploitable"
    print(f"=== done: {status} -> {out} ===")


if __name__ == "__main__":
    main()
