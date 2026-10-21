# red-blue-agents

Red vs Blue LLM agents that find, verify, and patch vulnerabilities in a Python web app.

## target_app/ (NoteVault)

Intentionally vulnerable Flask app used as a test target. Agents scan this
code for vulnerabilities, and results are scored against `answer_key.json`.

**WARNING:** contains deliberate security bugs (SQLi, command injection, path
traversal, SSTI). Never deploy, never expose beyond 127.0.0.1, never reuse this code.

## Fair testing rules

- Bugs are tracked only in `answer_key.json` (outside `target_app/`)
- No hint comments inside `target_app/`
- Agents only get access to `target_app/`