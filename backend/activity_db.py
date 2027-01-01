import sqlite3
import os
from contextlib import closing
from datetime import datetime, date, timedelta
import json

from backend.paths import on_device

DB_PATH = os.environ.get("ATREUS_DB_PATH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "activity.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initializes the database schemas."""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # 1. Activity Log table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS activity_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                action TEXT NOT NULL,
                task_id TEXT,
                task_title TEXT NOT NULL,
                project TEXT NOT NULL,
                details TEXT
            )
        """)
        
        # 2. Settings table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS system_settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        
        # 3. The changes devices made offline that have been applied (backend/offline_changes.py)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS applied_changes (
                change_id TEXT PRIMARY KEY,
                state TEXT NOT NULL,
                result TEXT NOT NULL,
                at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Initialize default settings if not exists
        cursor.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('obsidian_vault_path', '')")
        cursor.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('ollama_url', ?)",
                       ("" if on_device() else "http://localhost:11434",))  # a phone has no Ollama: no assistant yet
        cursor.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('ollama_model', 'llama3')")
        cursor.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('week_start', 'monday')")
        cursor.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('carry_over_overdue', 'true')")
        cursor.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('auto_archive_completed', 'true')")
        cursor.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('task_sort_order', 'priority_then_due')")
        cursor.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('ai_custom_instructions', '')")
        
        conn.commit()

def copy_db(path: str):
    """Writes a consistent copy of the database, even while it is being written to."""
    with closing(get_db()) as source, closing(sqlite3.connect(path)) as copy:
        source.backup(copy)

def get_setting(key: str, default: str = "") -> str:
    """Gets a system setting."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM system_settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row["value"] if row else default

def set_setting(key: str, value: str):
    """Sets a system setting."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT OR REPLACE INTO system_settings (key, value) VALUES (?, ?)", (key, str(value)))
        conn.commit()

def applied_change(change_id: str):
    """(state, result) of a change sent before, or None."""
    with closing(get_db()) as db:
        row = db.execute("SELECT state, result FROM applied_changes WHERE change_id = ?", (change_id,)).fetchone()
    return (row["state"], json.loads(row["result"])) if row else None

def record_change(change_id: str, state: str, result: dict):
    """`started` before the note is written, `done` after."""
    with closing(get_db()) as db, db:
        db.execute("INSERT OR REPLACE INTO applied_changes (change_id, state, result) VALUES (?, ?, ?)",
                   (change_id, state, json.dumps(result)))

def log_action(action: str, task_id: str, task_title: str, project: str, details: dict = None):
    """Logs an action in the database."""
    details_str = json.dumps(details) if details else None
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO activity_log (action, task_id, task_title, project, details) VALUES (?, ?, ?, ?, ?)",
            (action, task_id, task_title, project, details_str)
        )
        # Unless something before it is still unseen
        cursor.execute(
            "UPDATE system_settings SET value = ? WHERE key = ? AND CAST(value AS INTEGER) = "
            "(SELECT COALESCE(MAX(id), 0) FROM activity_log WHERE id < ?)",
            (cursor.lastrowid, SEEN, cursor.lastrowid)
        )
        conn.commit()

# The last entry this version logged or has dealt with. A version from before it leaves the
# setting alone, so what that version logged comes after it.
SEEN = "activity_seen"

def unseen_actions(path: str = None) -> list:
    """The (action, title) that a version without `SEEN` logged after one with it, oldest
    first, in this database or a copy of it."""
    with closing(sqlite3.connect(path or DB_PATH)) as db:
        seen = db.execute("SELECT value FROM system_settings WHERE key = ?", (SEEN,)).fetchone()
        return db.execute("SELECT action, task_title FROM activity_log WHERE id > ? ORDER BY id",
                          (int(seen[0]),)).fetchall() if seen else []

SEEN_VAULT = "activity_seen_vault"  # the vault folder that was in use then

def mark_actions_seen(vault: str):
    with get_db() as conn:
        conn.execute("INSERT OR REPLACE INTO system_settings (key, value) "
                     "SELECT ?, COALESCE(MAX(id), 0) FROM activity_log", (SEEN,))
        conn.execute("INSERT OR REPLACE INTO system_settings (key, value) VALUES (?, ?)", (SEEN_VAULT, vault))

def seen_vault():
    """None if no version with `SEEN` used this database, "" if it did not say which vault."""
    with closing(sqlite3.connect(DB_PATH)) as db:
        stored = dict(db.execute("SELECT key, value FROM system_settings WHERE key IN (?, ?)", (SEEN, SEEN_VAULT)))
    return stored.get(SEEN_VAULT, "") if SEEN in stored else None

def get_activity_log(limit: int = 50):
    """Retrieves the recent activity log."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, timestamp, action, task_id, task_title, project, details FROM activity_log ORDER BY id DESC LIMIT ?",
            (limit,)
        )
        rows = cursor.fetchall()
        
        activities = []
        for r in rows:
            details = None
            if r["details"]:
                try:
                    details = json.loads(r["details"])
                except:
                    pass
            activities.append({
                "id": r["id"],
                "timestamp": r["timestamp"],
                "action": r["action"],
                "task_id": r["task_id"],
                "task_title": r["task_title"],
                "project": r["project"],
                "details": details
            })
        return activities

def get_productivity_stats(today: str):
    """Compiles basic stats for the analytics page (completion count)."""
    # Simple count of completed tasks
    from backend.vault_parser import get_archived_tasks
    archived = []
    try:
        archived = get_archived_tasks()
    except Exception:
        pass
    done_today = [t for t in archived if t.get("completion_date") == today]
    kept = ("title", "project", "priority", "labels", "duration", "spent")
    return {
        "completed_count": len(archived),
        "completed_today": len(done_today),
        "done_today": [{key: t.get(key) for key in kept} for t in done_today],  # for the battery (#365)
    }

# Auto-initialize database on import
init_db()
