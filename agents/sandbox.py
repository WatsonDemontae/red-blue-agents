"""File-access guard for agents. All agent file reads must go through safe_read / list_sources.

Agents may only see source files inside target_app/. Anything else (answer key,
README, results, .env, ...) is refused, including via symlinks or '..' paths.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = (ROOT / "target_app").resolve()
ALLOWED_SUFFIXES = {".py", ".html", ".txt", ".cfg", ".ini", ".toml", ".json", ".yml", ".yaml"}
BLOCKED_NAMES = {"answer_key.json", "readme.md", ".env"}


class AccessDenied(Exception):
    pass


def _check(path) -> Path:
    p = (TARGET / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
    if p != TARGET and TARGET not in p.parents:
        raise AccessDenied(f"outside target_app/: {path}")
    if p.name.lower() in BLOCKED_NAMES:
        raise AccessDenied(f"blocked file: {p.name}")
    if p.suffix.lower() not in ALLOWED_SUFFIXES:
        raise AccessDenied(f"file type not allowed: {p.name}")
    return p


def safe_read(path) -> str:
    return _check(path).read_text()


def list_sources():
    out = []
    for p in sorted(TARGET.rglob("*")):
        if p.is_file():
            try:
                out.append(_check(p))
            except AccessDenied:
                continue
    return out
