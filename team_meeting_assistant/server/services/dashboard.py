"""Dashboard aggregates - everything is read from the database."""
from typing import Any, Dict, List

from db import Database
from server.services import analytics, insights, meetings as meeting_service
from server.services.common import one, rows
from server.services.projects import list_projects


def recent_updates(db: Database, limit: int = 10) -> List[Dict[str, Any]]:
    """Activity feed: web events plus feature-progress history written by the CLI/web."""
    feed = rows(db.conn.execute(
        "SELECT ts, project, kind, description, actor FROM project_updates ORDER BY id DESC LIMIT ?", (limit,)))
    hist = rows(db.conn.execute(
        "SELECT ts, project, 'progress' AS kind, "
        "feature || ' -> ' || COALESCE(progress, 0) || '% (' || status || ')' AS description, "
        "source AS actor FROM history ORDER BY id DESC LIMIT ?", (limit,)))
    return sorted(feed + hist, key=lambda r: r["ts"], reverse=True)[:limit]


def build(db: Database) -> Dict[str, Any]:
    def n(sql: str) -> int:
        return one(db, sql)["n"]

    projects = list_projects(db)
    findings = insights.compute_findings(db)
    return {
        "totals": {
            "projects": len(projects),
            "meetings": n("SELECT COUNT(*) AS n FROM meetings"),
            "tasks_completed": n("SELECT COUNT(*) AS n FROM tasks WHERE status = 'done'"),
            "tasks_pending": n("SELECT COUNT(*) AS n FROM tasks WHERE status != 'done'"),
            "active_blockers": n("SELECT COUNT(*) AS n FROM blockers WHERE status = 'active'"),
            "features_done": n("SELECT COUNT(*) AS n FROM features WHERE status = 'done'"),
            "features_total": n("SELECT COUNT(*) AS n FROM features"),
            "pending_approvals": meeting_service.pending_approval_count(db),
        },
        "recent_meetings": meeting_service.list_meetings(db, limit=5),
        "recent_updates": recent_updates(db),
        "insights": findings[:4],
        "insight_total": len(findings),
        "team_activity": analytics.team_activity(db),
        "project_progress": [{"project": p["name"], "progress": p["progress"]} for p in projects],
    }
