"""Additive, non-destructive SQLite migrations.

The schema version is stored in `PRAGMA user_version`:
  0 / 1  original CLI schema (projects, features, history)  -> untouched
  2      web platform tables + a few extra columns on `projects`

Rules: migrations only ADD tables/columns/indexes and copy data forward. They never
drop or rewrite existing rows, so a database created by the CLI keeps working.
"""
import sqlite3
from datetime import datetime, timezone
from typing import Callable, List, Tuple


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _columns(conn: sqlite3.Connection, table: str) -> List[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def _add_column(conn: sqlite3.Connection, table: str, ddl: str) -> None:
    name = ddl.split()[0]
    if name not in _columns(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")


V2_TABLES = """
CREATE TABLE IF NOT EXISTS milestones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL REFERENCES projects(name) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    due_date TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','achieved','missed')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL REFERENCES projects(name) ON DELETE CASCADE,
    feature TEXT,
    milestone_id INTEGER REFERENCES milestones(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('todo','in_progress','blocked','done')),
    priority TEXT NOT NULL DEFAULT 'medium' CHECK (priority IN ('low','medium','high','critical')),
    assignee TEXT CHECK (assignee IS NULL OR assignee IN ('pm','backend','frontend','mobile')),
    due_date TEXT,
    origin TEXT NOT NULL DEFAULT 'user' CHECK (origin IN ('user','ai')),
    meeting_id INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS blockers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL REFERENCES projects(name) ON DELETE CASCADE,
    feature TEXT,
    task_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
    description TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'medium' CHECK (severity IN ('low','medium','high','critical')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','resolved')),
    origin TEXT NOT NULL DEFAULT 'user' CHECK (origin IN ('user','ai','migrated')),
    meeting_id INTEGER,
    resolution TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS meetings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT REFERENCES projects(name) ON DELETE SET NULL,
    title TEXT NOT NULL,
    topic TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running'
        CHECK (status IN ('running','completed','stopped','failed')),
    participants TEXT NOT NULL DEFAULT '[]',
    turns INTEGER NOT NULL,
    model TEXT,
    error TEXT,
    summary_status TEXT NOT NULL DEFAULT 'none'
        CHECK (summary_status IN ('none','pending','ready','failed','skipped')),
    created_at TEXT NOT NULL,
    ended_at TEXT
);

CREATE TABLE IF NOT EXISTS meeting_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    speaker TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (meeting_id, seq)
);

CREATE TABLE IF NOT EXISTS meeting_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL UNIQUE REFERENCES meetings(id) ON DELETE CASCADE,
    objective TEXT NOT NULL DEFAULT '',
    key_points TEXT NOT NULL DEFAULT '[]',
    contributions TEXT NOT NULL DEFAULT '{}',
    unresolved TEXT NOT NULL DEFAULT '[]',
    blockers TEXT NOT NULL DEFAULT '[]',
    next_steps TEXT NOT NULL DEFAULT '[]',
    generation TEXT NOT NULL DEFAULT 'llm' CHECK (generation IN ('llm','fallback')),
    model TEXT,
    generated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed','approved','rejected')),
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS action_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    role TEXT CHECK (role IS NULL OR role IN ('pm','backend','frontend','mobile')),
    status TEXT NOT NULL DEFAULT 'suggested' CHECK (status IN ('suggested','approved','rejected')),
    task_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS suggestions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER REFERENCES meetings(id) ON DELETE CASCADE,
    project TEXT,
    kind TEXT NOT NULL CHECK (kind IN ('progress','blocker')),
    feature TEXT NOT NULL,
    value TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS project_updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT,
    kind TEXT NOT NULL,
    description TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT 'user',
    ts TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent TEXT NOT NULL,
    action TEXT NOT NULL,
    meeting_id INTEGER REFERENCES meetings(id) ON DELETE CASCADE,
    detail TEXT NOT NULL DEFAULT '',
    ts TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_insight_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT,
    content TEXT NOT NULL,
    model TEXT,
    generated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_blockers_status ON blockers(status);
CREATE INDEX IF NOT EXISTS idx_messages_meeting ON meeting_messages(meeting_id, seq);
CREATE INDEX IF NOT EXISTS idx_meetings_created ON meetings(created_at);
CREATE INDEX IF NOT EXISTS idx_activity_agent ON agent_activity(agent);
"""


def _migrate_v2(conn: sqlite3.Connection) -> None:
    conn.executescript(V2_TABLES)
    # Extra project columns (ALTER only adds; existing rows keep their data).
    _add_column(conn, "projects", "status TEXT NOT NULL DEFAULT 'active'")
    _add_column(conn, "projects", "start_date TEXT")
    _add_column(conn, "projects", "due_date TEXT")
    _add_column(conn, "projects", "created_at TEXT")
    _add_column(conn, "projects", "updated_at TEXT")
    now = _now()
    conn.execute("UPDATE projects SET created_at = ? WHERE created_at IS NULL", (now,))
    conn.execute("UPDATE projects SET updated_at = ? WHERE updated_at IS NULL", (now,))
    # Blockers recorded as free text on features by the CLI become blocker rows,
    # so the web UI can manage them. The original text is kept on the feature.
    rows = conn.execute(
        "SELECT project, name, blockers FROM features WHERE blockers != ''"
    ).fetchall()
    for project, feature, text in rows:
        exists = conn.execute(
            "SELECT 1 FROM blockers WHERE project=? AND feature=? AND description=?",
            (project, feature, text),
        ).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO blockers(project, feature, description, status, origin, created_at) "
                "VALUES(?,?,?,?,?,?)",
                (project, feature, text, "active", "migrated", now),
            )


MIGRATIONS: List[Tuple[int, Callable[[sqlite3.Connection], None]]] = [
    (1, lambda conn: None),  # baseline = original CLI schema, created in db.SCHEMA
    (2, _migrate_v2),
]

LATEST_VERSION = MIGRATIONS[-1][0]


def migrate(conn: sqlite3.Connection) -> int:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for target, fn in MIGRATIONS:
        if version < target:
            fn(conn)
            conn.execute(f"PRAGMA user_version = {target}")
            conn.commit()
            version = target
    return version
