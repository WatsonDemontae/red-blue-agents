"""Smoke test: does the app still behave normally?

Run by loop.py after each patch, so a patch that breaks a page can't pass as a
fix. To run it by hand, start target_app/app.py, then: python tests/smoke.py
"""
import sys

import requests

BASE_URL = "http://127.0.0.1:5000"


def check(base_url=BASE_URL):
    """Return a list of failure messages. An empty list means everything works."""
    failures = []
    sess = requests.Session()

    def expect(name, method, path, text, **kwargs):
        try:
            r = sess.request(method, base_url + path, timeout=5, **kwargs)
        except requests.exceptions.RequestException as e:
            failures.append(f"{name}: request failed ({type(e).__name__})")
            return
        if r.status_code != 200:
            failures.append(f"{name}: HTTP {r.status_code}")
        elif text not in r.text:
            failures.append(f"{name}: expected '{text}' in the page")

    expect("home page", "GET", "/", "NoteVault")
    expect("login form", "GET", "/login", "<form")
    expect("bad password", "POST", "/login", "Invalid login",
           data={"username": "alice", "password": "wrong"})
    expect("good login", "POST", "/login", "Logged in as alice",
           data={"username": "alice", "password": "alice123"})
    expect("search", "GET", "/search?q=groc", "milk and eggs")
    expect("view note", "GET", "/note?id=2", "milk and eggs")
    expect("my notes", "GET", "/mynotes", "groceries")
    expect("sorted notes", "GET", "/mynotes?sort=title", "groceries")
    expect("logout", "GET", "/logout", "NoteVault")
    return failures


if __name__ == "__main__":
    problems = check()
    for p in problems:
        print(f"FAIL {p}")
    print("all checks passed" if not problems else f"{len(problems)} check(s) failed")
    sys.exit(1 if problems else 0)
