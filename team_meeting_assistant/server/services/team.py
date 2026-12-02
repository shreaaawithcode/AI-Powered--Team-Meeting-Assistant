"""AI team member profiles built from agent specs + stored activity."""
from typing import Any, Dict, List

from agents import AGENT_SPECS
from db import Database
from server.errors import NotFound
from server.services.common import rows
from server.services.tasks import _decorate


def profile(db: Database, key: str) -> Dict[str, Any]:
    spec = AGENT_SPECS.get(key)
    if spec is None:
        raise NotFound(f"Unknown team member '{key}'")
    tasks = [_decorate(t) for t in rows(db.conn.execute(
        "SELECT * FROM tasks WHERE assignee = ? AND status != 'done' "
        "ORDER BY CASE priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, id "
        "LIMIT 20", (key,)))]
    done = db.conn.execute("SELECT COUNT(*) AS n FROM tasks WHERE assignee = ? AND status = 'done'",
                           (key,)).fetchone()["n"]
    # blockers tied to this member's open tasks or to features they own
    blockers = rows(db.conn.execute(
        "SELECT DISTINCT b.id, b.project, b.feature, b.description, b.severity FROM blockers b "
        "LEFT JOIN tasks t ON t.id = b.task_id "
        "LEFT JOIN features f ON f.project = b.project AND f.name = b.feature "
        "WHERE b.status = 'active' AND (t.assignee = ? OR f.owner = ?) ORDER BY b.id DESC LIMIT 10",
        (key, key)))
    contributions = rows(db.conn.execute(
        "SELECT m.id AS meeting_id, m.title, x.content, x.created_at FROM meeting_messages x "
        "JOIN meetings m ON m.id = x.meeting_id WHERE x.speaker = ? ORDER BY x.id DESC LIMIT 5", (key,)))
    features = rows(db.conn.execute(
        "SELECT project, name, status, progress FROM features WHERE owner = ? ORDER BY project, name", (key,)))
    stats = db.conn.execute(
        "SELECT COUNT(*) AS messages, COUNT(DISTINCT meeting_id) AS meetings FROM agent_activity WHERE agent = ?",
        (key,)).fetchone()
    return {
        "key": key,
        "name": spec.short_title,
        "focus": spec.focus,
        "responsibilities": list(spec.responsibilities),
        "expertise": list(spec.expertise),
        "current_tasks": tasks,
        "completed_tasks": done,
        "owned_features": features,
        "blockers": blockers,
        "recent_contributions": contributions,
        "messages": stats["messages"],
        "meetings": stats["meetings"],
    }


def list_team(db: Database) -> List[Dict[str, Any]]:
    return [profile(db, k) for k in AGENT_SPECS]
