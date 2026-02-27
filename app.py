
import json
import os
import sqlite3
from datetime import datetime

import requests

# Load .env file if present (for GEMINI_API_KEY, etc.)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
from flask import Flask, g, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")
DEV_BYPASS_LOGIN = os.environ.get("DEV_BYPASS_LOGIN") == "1"
DEV_BYPASS_EMAIL = os.environ.get("DEV_BYPASS_EMAIL", "dev@local")

DB_PATH = os.path.join(os.path.dirname(__file__), "app.db")

DEFAULT_EMAIL_TEMPLATE = """Hi {name},

I hope this finds you well. I'm reaching out because [brief reason - e.g., I'm preparing for consulting interviews and would value your perspective].

Would you have 15 minutes for a quick call in the next week or two? I'd love to learn about your experience at {firm}.

Thanks,
[Your name]"""

DEFAULT_CONSULTING_ROADMAP = {
    "type": "consulting_prep",
    "title": "Consulting Interview Prep",
    "intro": [
        "Anti-burnout roadmap: 45–60 min/day, Mon–Fri. Weekends off.",
    ],
    "daily_tasks": {
        "1": {
            "title": "The \"Pull\" Strategy (Networking)",
            "task": "Networking outreach: send 3–5 cold emails to target contacts.",
        },
        "2": {
            "title": "Business Sense Building",
            "task": "Read WSJ or a business newsletter. Apply the \"So What?\" test.",
        },
        "3": {
            "title": "Behavioral Prep",
            "task": "Draft and refine STAR-L stories.",
        },
        "4": {
            "title": "Case Observation",
            "task": "Listen to expert case interviews (e.g., Victor Cheng).",
        },
        "5": {
            "title": "Mechanics",
            "task": "Drill math and build 5-minute issue trees.",
        },
    },
    "contacts": [],
    "cases": [],
    "stories": [],
    "mechanics_log": [],
    "tell_me_about_yourself": "",
    "email_template": DEFAULT_EMAIL_TEMPLATE,
}


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS habits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            month_key TEXT NOT NULL,
            habits_json TEXT NOT NULL,
            marks_json TEXT NOT NULL,
            notes_json TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(user_id, month_key),
            FOREIGN KEY(user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS roadmaps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            prompt TEXT NOT NULL,
            content_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        """
    )
    db.commit()


def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    db = get_db()
    return db.execute(
        "SELECT id, email FROM users WHERE id = ?", (user_id,)
    ).fetchone()


def require_user():
    user = current_user()
    if user:
        return user, None, 200
    return None, jsonify({"error": "unauthorized"}), 401


def dev_bypass_login_if_enabled():
    if not DEV_BYPASS_LOGIN:
        return
    db = get_db()
    user = db.execute(
        "SELECT id FROM users WHERE email = ?", (DEV_BYPASS_EMAIL,)
    ).fetchone()
    if not user:
        db.execute(
            "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
            (DEV_BYPASS_EMAIL, generate_password_hash("dev"), datetime.utcnow().isoformat()),
        )
        db.commit()
        user = db.execute("SELECT id FROM users WHERE email = ?", (DEV_BYPASS_EMAIL,)).fetchone()

    session["user_id"] = user["id"]

    roadmap_exists = db.execute(
        "SELECT 1 FROM roadmaps WHERE user_id = ? LIMIT 1",
        (user["id"],),
    ).fetchone()
    if not roadmap_exists:
        db.execute(
            "INSERT INTO roadmaps (user_id, title, prompt, content_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (
                user["id"],
                DEFAULT_CONSULTING_ROADMAP["title"],
                "Consulting interview prep (default)",
                json.dumps(DEFAULT_CONSULTING_ROADMAP),
                datetime.utcnow().isoformat(),
            ),
        )
        db.commit()


@app.before_request
def ensure_db():
    init_db()
    dev_bypass_login_if_enabled()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/session")
def session_status():
    user = current_user()
    if not user:
        return jsonify({"logged_in": False})
    return jsonify({"logged_in": True, "email": user["email"]})


@app.route("/api/signup", methods=["POST"])
def signup():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not email or not password:
        return jsonify({"error": "email and password required"}), 400

    db = get_db()
    existing = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    if existing:
        return jsonify({"error": "email already registered"}), 400

    password_hash = generate_password_hash(password)
    db.execute(
        "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
        (email, password_hash, datetime.utcnow().isoformat()),
    )
    db.commit()

    user = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    session["user_id"] = user["id"]

    db.execute(
        "INSERT INTO roadmaps (user_id, title, prompt, content_json, created_at) VALUES (?, ?, ?, ?, ?)",
        (
            user["id"],
            DEFAULT_CONSULTING_ROADMAP["title"],
            "Consulting interview prep (default)",
            json.dumps(DEFAULT_CONSULTING_ROADMAP),
            datetime.utcnow().isoformat(),
        ),
    )
    db.commit()

    return jsonify({"ok": True})


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    db = get_db()
    user = db.execute(
        "SELECT id, email, password_hash FROM users WHERE email = ?", (email,)
    ).fetchone()
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "invalid credentials"}), 401

    session["user_id"] = user["id"]
    return jsonify({"ok": True})


@app.route("/api/logout", methods=["POST"])
def logout():
    session.pop("user_id", None)
    return jsonify({"ok": True})


@app.route("/api/habits/<month_key>", methods=["GET", "PUT"])
def habits(month_key):
    user, error_response, status = require_user()
    if error_response:
        return error_response, status

    db = get_db()
    if request.method == "GET":
        row = db.execute(
            "SELECT habits_json, marks_json, notes_json FROM habits WHERE user_id = ? AND month_key = ?",
            (user["id"], month_key),
        ).fetchone()
        if not row:
            return jsonify({"habits": [], "marks": {}, "notes": {}})
        return jsonify(
            {
                "habits": json.loads(row["habits_json"]),
                "marks": json.loads(row["marks_json"]),
                "notes": json.loads(row["notes_json"]),
            }
        )

    data = request.get_json(silent=True) or {}
    habits_json = json.dumps(data.get("habits", []))
    marks_json = json.dumps(data.get("marks", {}))
    notes_json = json.dumps(data.get("notes", {}))
    now = datetime.utcnow().isoformat()
    db.execute(
        """
        INSERT INTO habits (user_id, month_key, habits_json, marks_json, notes_json, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id, month_key) DO UPDATE SET
            habits_json = excluded.habits_json,
            marks_json = excluded.marks_json,
            notes_json = excluded.notes_json,
            updated_at = excluded.updated_at
        """,
        (user["id"], month_key, habits_json, marks_json, notes_json, now),
    )
    db.commit()
    return jsonify({"ok": True})


@app.route("/api/roadmaps", methods=["GET"])
def roadmaps():
    user, error_response, status = require_user()
    if error_response:
        return error_response, status

    db = get_db()
    rows = db.execute(
        "SELECT id, title, content_json, created_at FROM roadmaps WHERE user_id = ? ORDER BY id DESC",
        (user["id"],),
    ).fetchall()
    return jsonify(
        {
            "roadmaps": [
                {
                    "id": row["id"],
                    "title": row["title"],
                    "content": json.loads(row["content_json"]),
                    "created_at": row["created_at"],
                }
                for row in rows
            ]
        }
    )


@app.route("/api/roadmaps/<int:roadmap_id>", methods=["PATCH"])
def update_roadmap(roadmap_id):
    user, error_response, status = require_user()
    if error_response:
        return error_response, status

    db = get_db()
    row = db.execute(
        "SELECT id, content_json FROM roadmaps WHERE id = ? AND user_id = ?",
        (roadmap_id, user["id"]),
    ).fetchone()
    if not row:
        return jsonify({"error": "roadmap not found"}), 404

    data = request.get_json(silent=True) or {}
    content = json.loads(row["content_json"])
    for key in ("contacts", "cases", "stories", "mechanics_log", "issue_tree", "tell_me_about_yourself", "email_template", "daily_tasks", "completed_sessions"):
        if key in data:
            content[key] = data[key]

    if "title" in data:
        db.execute("UPDATE roadmaps SET title = ? WHERE id = ?", (data["title"], roadmap_id))
    db.execute(
        "UPDATE roadmaps SET content_json = ? WHERE id = ?",
        (json.dumps(content), roadmap_id),
    )
    db.commit()
    return jsonify({"ok": True, "content": content})


if __name__ == "__main__":
    app.run(debug=True)
