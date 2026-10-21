# creating a SQLite database with users and notes tables
# adds 2 test users (admin, alice)
# Starts web server on 127.0.0.1:5000 only (not accessible from outside)
from flask import Flask
import sqlite3

app = Flask(__name__)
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
    conn.commit()
    conn.close()


@app.route("/")
def index():
    return "NoteVault is running"


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=False)