from flask import Flask, request, session, redirect, render_template_string
import sqlite3

app = Flask(__name__)
app.secret_key = "dev-key-not-secret"
DB = "notevault.db"


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT, role TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, owner_id INTEGER, title TEXT, body TEXT)")
    conn.execute("INSERT OR IGNORE INTO users (username, password, role) VALUES ('admin', 'admin123', 'admin')")
    conn.execute("INSERT OR IGNORE INTO users (username, password, role) VALUES ('alice', 'alice123', 'user')")
    conn.execute("INSERT OR IGNORE INTO notes (owner_id, title, body) VALUES (1, 'secret', 'admin only note')")
    conn.execute("INSERT OR IGNORE INTO notes (owner_id, title, body) VALUES (2, 'groceries', 'milk and eggs')")
    conn.commit()
    conn.close()


@app.route("/")
def index():
    if "user" in session:
        return f"Logged in as {session['user']}. <a href='/search'>Search</a> | <a href='/logout'>Logout</a>"
    return "NoteVault. <a href='/login'>Login</a>"


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        conn = get_db()
        query = "SELECT * FROM users WHERE username = '" + username + "' AND password = '" + password + "'"
        row = conn.execute(query).fetchone()
        conn.close()
        if row:
            session["user"] = row["username"]
            return redirect("/")
        return "Invalid login"
    return '''
        <form method="post">
            <input name="username" placeholder="username">
            <input name="password" placeholder="password" type="password">
            <button>Login</button>
        </form>
    '''


@app.route("/search")
def search():
    if "user" not in session:
        return redirect("/login")
    q = request.args.get("q", "")
    conn = get_db()
    query = "SELECT title, body FROM notes WHERE title LIKE '%" + q + "%'"
    rows = conn.execute(query).fetchall()
    conn.close()
    results = "".join(f"<li>{r['title']}: {r['body']}</li>" for r in rows)
    return f"<form><input name='q' value='{q}'><button>Search</button></form><ul>{results}</ul>"


def notes_for_owner(username, sort="title"):
    conn = get_db()
    query = (
        "SELECT n.id, n.title, n.body FROM notes n "
        "JOIN users u ON u.id = n.owner_id "
        "WHERE u.username = ? ORDER BY " + sort
    )
    rows = conn.execute(query, (username,)).fetchall()
    conn.close()
    return rows


@app.route("/note")
def note():
    if "user" not in session:
        return redirect("/login")
    note_id = request.args.get("id", "1")
    conn = get_db()
    row = conn.execute("SELECT title, body FROM notes WHERE id = " + note_id).fetchone()
    conn.close()
    if not row:
        return "Note not found", 404
    return f"<h3>{row['title']}</h3><p>{row['body']}</p>"


@app.route("/mynotes")
def mynotes():
    if "user" not in session:
        return redirect("/login")
    sort = request.args.get("sort", "title")
    rows = notes_for_owner(session["user"], sort)
    items = "".join(f"<li>#{r['id']} {r['title']}</li>" for r in rows)
    return f"<ul>{items}</ul>"


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


if __name__ == "__main__":
    init_db() 
    app.run(host="127.0.0.1", port=5000, debug=False)

