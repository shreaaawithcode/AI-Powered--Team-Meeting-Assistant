"""SQLite persistence for projects, features and update history."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from migrations import migrate
from models import Feature, HistoryEntry, ProgressUpdate

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    name TEXT PRIMARY KEY,
    description TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS features (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_started',
    progress INTEGER NOT NULL DEFAULT 0,
    blockers TEXT NOT NULL DEFAULT '',
    owner TEXT NOT NULL DEFAULT '',
    UNIQUE(project, name)
);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    project TEXT NOT NULL,
    feature TEXT NOT NULL,
    progress INTEGER,
    status TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT ''
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _status_for(progress: int, blockers: str) -> str:
    if progress >= 100:
        return "done"
    if blockers:
        return "blocked"
    return "in_progress" if progress > 0 else "not_started"


class Database:
    def __init__(self, path: Path | str, check_same_thread: bool = True):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, timeout=10, check_same_thread=check_same_thread)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        if self.path != ":memory:":
            self._conn.execute("PRAGMA journal_mode = WAL")  # readers don't block the writer
        self._conn.executescript(SCHEMA)
        self._conn.commit()
        migrate(self._conn)  # additive; safe on databases created by the CLI

    @property
    def conn(self) -> sqlite3.Connection:
        """Raw connection for the service layer (web API)."""
        return self._conn

    @staticmethod
    def now() -> str:
        return _now()

    @staticmethod
    def status_for(progress: int, blockers: str) -> str:
        return _status_for(progress, blockers)

    @contextmanager
    def _tx(self):
        try:
            yield self._conn
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    def close(self) -> None:
        self._conn.close()

    # ---- projects / features -------------------------------------------
    def upsert_project(self, name: str, description: str = "") -> None:
        with self._tx() as c:
            now = _now()
            c.execute(
                "INSERT INTO projects(name, description, created_at, updated_at) VALUES(?, ?, ?, ?) "
                "ON CONFLICT(name) DO UPDATE SET description=excluded.description, "
                "updated_at=excluded.updated_at",
                (name, description, now, now),
            )

    def add_feature(self, f: Feature) -> None:
        with self._tx() as c:
            c.execute(
                "INSERT OR IGNORE INTO features(project, name, status, progress, blockers, owner) "
                "VALUES(?,?,?,?,?,?)",
                (f.project, f.name, f.status, f.progress, f.blockers, f.owner),
            )

    def list_features(self, project: Optional[str] = None) -> List[Feature]:
        q = "SELECT project, name, status, progress, blockers, owner FROM features"
        args: tuple = ()
        if project:
            q += " WHERE project = ?"
            args = (project,)
        q += " ORDER BY project, name"
        return [Feature(**dict(r)) for r in self._conn.execute(q, args)]

    def list_projects(self) -> List[str]:
        return [r["name"] for r in self._conn.execute("SELECT name FROM projects ORDER BY name")]

    def find_feature(self, name: str, project: Optional[str] = None) -> Optional[Feature]:
        """Case-insensitive exact match first, then substring match."""
        feats = self.list_features(project)
        low = name.strip().lower()
        for f in feats:
            if f.name.lower() == low:
                return f
        for f in feats:
            if low and (low in f.name.lower() or f.name.lower() in low):
                return f
        return None

    # ---- updates ---------------------------------------------------------
    def apply_update(self, u: ProgressUpdate) -> bool:
        """Apply an update to a known feature. Returns False if feature unknown."""
        feat = self.find_feature(u.feature, u.project or None)
        if feat is None:
            return False
        progress = feat.progress if u.progress is None else max(0, min(100, u.progress))
        blockers = feat.blockers if u.blocker is None else u.blocker
        status = _status_for(progress, blockers)
        with self._tx() as c:
            c.execute(
                "UPDATE features SET progress=?, blockers=?, status=? WHERE project=? AND name=?",
                (progress, blockers, status, feat.project, feat.name),
            )
            c.execute(
                "INSERT INTO history(ts, project, feature, progress, status, note, source) "
                "VALUES(?,?,?,?,?,?,?)",
                (_now(), feat.project, feat.name, progress, status, u.note or blockers, u.source),
            )
        return True

    def history(self, limit: int = 20) -> List[HistoryEntry]:
        rows = self._conn.execute(
            "SELECT ts, project, feature, progress, status, note, source "
            "FROM history ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        return [HistoryEntry(**dict(r)) for r in rows]

    # ---- summaries -------------------------------------------------------
    def status_text(self) -> str:
        feats = self.list_features()
        if not feats:
            return "(no features tracked yet)"
        lines = []
        for f in feats:
            line = f"- [{f.project}] {f.name}: {f.status}, {f.progress}%"
            if f.blockers:
                line += f" | blocker: {f.blockers}"
            lines.append(line)
        return "\n".join(lines)
