"""Small helpers shared by the service modules."""
import json
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence

from db import Database
from server.errors import NotFound

PRIORITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}
_STOP = {
    "the", "a", "an", "and", "or", "to", "of", "for", "on", "in", "is", "are", "be", "we",
    "it", "this", "that", "with", "by", "as", "at", "from", "need", "needs", "still",
}


def rows(cursor) -> List[Dict[str, Any]]:
    return [dict(r) for r in cursor.fetchall()]


def one(db: Database, sql: str, args: Sequence[Any] = ()) -> Optional[Dict[str, Any]]:
    row = db.conn.execute(sql, args).fetchone()
    return dict(row) if row else None


def jloads(text: Optional[str], default: Any) -> Any:
    try:
        return json.loads(text) if text else default
    except (TypeError, ValueError):
        return default


def log_update(db: Database, project: Optional[str], kind: str, description: str,
               actor: str = "user") -> None:
    """Append to the activity feed shown on the dashboard (caller commits)."""
    db.conn.execute(
        "INSERT INTO project_updates(project, kind, description, actor, ts) VALUES (?,?,?,?,?)",
        (project, kind, description, actor, db.now()),
    )


def require_project(db: Database, name: str) -> Dict[str, Any]:
    row = one(db, "SELECT * FROM projects WHERE name = ?", (name,))
    if row is None:
        raise NotFound(f"Project '{name}' not found")
    return row


def today() -> str:
    return date.today().isoformat()


def utc_today() -> date:
    return datetime.now(timezone.utc).date()


def date_range(days: int) -> List[str]:
    end = utc_today()
    return [(end - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]


def tokens(text: str) -> set:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOP and len(t) > 1}


def similar(a: str, b: str, threshold: float = 0.6) -> bool:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return a.strip().lower() == b.strip().lower()
    return len(ta & tb) / len(ta | tb) >= threshold


def cluster(items: Iterable[Dict[str, Any]], key: str, threshold: float = 0.6) -> List[List[Dict[str, Any]]]:
    """Greedy grouping of items whose `key` text is similar."""
    groups: List[List[Dict[str, Any]]] = []
    for item in items:
        for g in groups:
            if similar(g[0][key], item[key], threshold):
                g.append(item)
                break
        else:
            groups.append([item])
    return groups
