"""The web schema must be added to an existing CLI database without losing data."""
import sqlite3

from db import Database
from migrations import LATEST_VERSION

LEGACY = """
CREATE TABLE projects (name TEXT PRIMARY KEY, description TEXT NOT NULL DEFAULT '');
CREATE TABLE features (id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL, name TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'not_started', progress INTEGER NOT NULL DEFAULT 0,
  blockers TEXT NOT NULL DEFAULT '', owner TEXT NOT NULL DEFAULT '', UNIQUE(project, name));
CREATE TABLE history (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, project TEXT NOT NULL,
  feature TEXT NOT NULL, progress INTEGER, status TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT '');
INSERT INTO projects VALUES ('legacy', 'old project');
INSERT INTO features(project, name, status, progress, blockers, owner)
  VALUES ('legacy', 'Login', 'blocked', 30, 'waiting for keys', 'backend'),
         ('legacy', 'Signup', 'done', 100, '', 'frontend');
INSERT INTO history(ts, project, feature, progress, status, note, source)
  VALUES ('2026-01-01T00:00:00+00:00', 'legacy', 'Login', 30, 'blocked', 'n', 'pm');
"""


def _legacy_db(path):
    conn = sqlite3.connect(path)
    conn.executescript(LEGACY)
    conn.commit()
    conn.close()


def test_existing_data_is_preserved(tmp_path):
    path = tmp_path / "legacy.db"
    _legacy_db(path)
    db = Database(path)
    try:
        assert db.conn.execute("PRAGMA user_version").fetchone()[0] == LATEST_VERSION
        assert [f.name for f in db.list_features("legacy")] == ["Login", "Signup"]
        assert db.find_feature("login").blockers == "waiting for keys"
        assert len(db.history()) == 1
        p = db.conn.execute("SELECT * FROM projects WHERE name='legacy'").fetchone()
        assert p["description"] == "old project" and p["status"] == "active" and p["created_at"]
    finally:
        db.close()


def test_feature_blocker_text_becomes_blocker_row_once(tmp_path):
    path = tmp_path / "legacy.db"
    _legacy_db(path)
    for _ in range(3):  # re-opening must not duplicate anything
        Database(path).close()
    db = Database(path)
    rows = db.conn.execute("SELECT * FROM blockers").fetchall()
    assert len(rows) == 1
    assert rows[0]["description"] == "waiting for keys" and rows[0]["origin"] == "migrated"
    db.close()


def test_new_tables_exist_and_constraints_hold(tmp_path):
    db = Database(tmp_path / "new.db")
    names = {r[0] for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for t in ("tasks", "milestones", "blockers", "meetings", "meeting_messages", "meeting_summaries",
              "decisions", "action_items", "suggestions", "project_updates", "agent_activity"):
        assert t in names
    db.upsert_project("p", "d")
    try:
        db.conn.execute("INSERT INTO tasks(project,title,status,created_at,updated_at) "
                        "VALUES ('p','t','bogus','x','x')")
        raised = False
    except sqlite3.IntegrityError:
        raised = True
    assert raised, "CHECK constraint should reject an invalid status"
    try:
        db.conn.execute("INSERT INTO tasks(project,title,created_at,updated_at) VALUES ('missing','t','x','x')")
        fk = False
    except sqlite3.IntegrityError:
        fk = True
    assert fk, "foreign key to projects should be enforced"
    db.close()
