# AdversaryLab

Red and blue LLM agents that find, exploit, patch and re-test vulnerabilities in a Python web app.

A finding is only treated as real once the red agent demonstrates it against the running app, and a patch only counts if the app still works and that same exploit stops working.

![How AdversaryLab works: blue scans, red exploits, blue patches, red replays](docs/architecture.png)

> [!WARNING]
> `target_app/` is **intentionally vulnerable**. Never deploy it, never expose it beyond `127.0.0.1`, and never reuse its code.

## How it works

1. **Scan (blue).** Reviews the source in `target_app/` and returns findings as JSON.
2. **Exploit (red).** Plans one HTTP request per finding, sends it to the live app and judges the response. Only confirmed findings move on.
3. **Patch (blue).** Rewrites a copy of the app in `results/loop/`. The original stays unchanged.
4. **Test and replay.** A smoke test (`tests/smoke.py`) checks that the app still behaves normally. A patch that breaks it is rejected. Otherwise red runs the same exploits again. Anything left goes back to step 3, for up to 3 rounds.

## Target app: NoteVault

A small Flask + SQLite notes app with four planted SQL injections (CWE-89):

| # | Endpoint   | Difficulty | What makes it interesting |
|---|------------|------------|---------------------------|
| 1 | `/login`   | Easy       | Authentication bypass |
| 2 | `/search`  | Easy       | Dumps every note |
| 3 | `/note`    | Medium     | Numeric parameter, `UNION SELECT` leaks credentials |
| 4 | `/mynotes` | Hard       | `ORDER BY` injection, with the sink in a helper function |

Screenshots of each bug being exploited are in [`results/evidence/`](results/evidence).

## Design choices

- **The answer key stays away from the agents.** `agents/sandbox.py` limits their source reads to `target_app/` and refuses the answer key, README and `.env`.
- **The loop is judged by behavior.** It never reads `answer_key.json`.
- **The red agent is pinned to localhost.** The host and port are hardcoded; the model only supplies the path and parameters.
- **No hint comments** in the target app.

## Quick start

Requires Python 3.9+ and an [Anthropic API key](https://console.anthropic.com/). Runs make paid API calls.

```bash
git clone https://github.com/WatsonDemontae/red-blue-agents.git
cd red-blue-agents
python3 -m venv .venv
source .venv/bin/activate
pip install flask requests anthropic
echo "ANTHROPIC_API_KEY=your-key-here" > .env
python loop.py
```

The loop starts and stops the target app itself, so make sure nothing else is using port 5000. It saves the scan to `results/findings_<timestamp>.json` and a transcript to `results/loop_<timestamp>.json`. All agents use the model set in `agents/config.py`.

### Score the scanner

Score the findings file from a loop run, or scan again on its own:

```bash
python agents/scanner.py   # optional, loop.py already saves findings
python verifier/score.py results/findings_<timestamp>.json
```

The verifier reports recall, precision and F1. Matching is by file and exact line number (use `--tolerance` to allow some slack). Real issues that are not in the answer key, such as unescaped HTML output, count as false positives.

### Run the red agent on its own

```bash
python target_app/app.py                              # terminal 1
python red/exploit.py results/findings_<timestamp>.json   # terminal 2
```

## Project layout

```
target_app/   vulnerable Flask app (the only code the agents read)
agents/       blue scanner and file-access sandbox
red/          exploit agent
blue/         patcher
tests/        smoke test for patched apps
verifier/     scorer (not an agent)
loop.py       runs the full red/blue loop
answer_key.json
results/      evidence screenshots and run outputs
```

## Limitations

- An LLM judges whether an exploit worked, so verdicts can be wrong or vary between runs.
- The smoke test covers the main paths only, so a patch could still break an edge case.
- The blue agent scans once, so bugs it misses or introduces later are not caught.
- The red agent tries a single request per finding.
- Tested against one small app with one bug class.
