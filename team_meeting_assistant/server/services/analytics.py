"""Analytics computed from stored data only. Charts report `has_data` so the UI can show empty states."""
from typing import Any, Dict, List, Optional

from agents import AGENT_SPECS
from db import Database
from server.services.common import date_range, rows
from server.services.projects import list_projects


def _daily(db: Database, sql: str, args: list, days: int) -> Dict[str, int]:
    return {r["d"]: r["n"] for r in db.conn.execute(sql, args)}


def team_activity(db: Database, project: Optional[str] = None) -> List[Dict[str, Any]]:
    out = []
    for key, spec in AGENT_SPECS.items():
        a = [key]
        proj_join, proj_args = ("", [])
        if project:
            proj_join = " AND m.project = ?"
            proj_args = [project]
        msgs = db.conn.execute(
            "SELECT COUNT(*) AS n, COUNT(DISTINCT meeting_id) AS meetings FROM agent_activity a "
            "JOIN meetings m ON m.id = a.meeting_id WHERE a.agent = ?" + proj_join, a + proj_args).fetchone()
        t_args = [key] + ([project] if project else [])
        t_sql = " AND project = ?" if project else ""
        assigned = db.conn.execute(f"SELECT COUNT(*) AS n FROM tasks WHERE assignee = ?{t_sql}", t_args).fetchone()["n"]
        done = db.conn.execute(
            f"SELECT COUNT(*) AS n FROM tasks WHERE assignee = ? AND status = 'done'{t_sql}", t_args).fetchone()["n"]
        out.append({"agent": key, "name": spec.short_title, "messages": msgs["n"],
                    "meetings": msgs["meetings"], "tasks_assigned": assigned, "tasks_done": done})
    return out


def compute(db: Database, days: int = 30, project: Optional[str] = None) -> Dict[str, Any]:
    dates = date_range(days)
    start = dates[0]
    p_sql, p_args = (" AND project = ?", [project]) if project else ("", [])

    # project completion
    completion = [
        {"project": p["name"], "progress": p["progress"], "tasks_done": p["tasks_done"],
         "tasks_total": p["task_count"], "features": p["feature_count"]}
        for p in list_projects(db) if not project or p["name"] == project
    ]

    # task status distribution
    status_counts = {r["status"]: r["n"] for r in db.conn.execute(
        f"SELECT status, COUNT(*) AS n FROM tasks WHERE 1=1{p_sql} GROUP BY status", p_args)}
    statuses = [{"status": s, "count": status_counts.get(s, 0)} for s in ("todo", "in_progress", "blocked", "done")]
    total_tasks = sum(x["count"] for x in statuses)

    # meetings over time
    mt = _daily(db, f"SELECT substr(created_at,1,10) AS d, COUNT(*) AS n FROM meetings "
                    f"WHERE substr(created_at,1,10) >= ?{p_sql} GROUP BY d", [start] + p_args, days)
    meetings = [{"date": d, "meetings": mt.get(d, 0)} for d in dates]

    # blockers over time
    bc = _daily(db, f"SELECT substr(created_at,1,10) AS d, COUNT(*) AS n FROM blockers "
                    f"WHERE substr(created_at,1,10) >= ?{p_sql} GROUP BY d", [start] + p_args, days)
    br = _daily(db, f"SELECT substr(resolved_at,1,10) AS d, COUNT(*) AS n FROM blockers "
                    f"WHERE resolved_at IS NOT NULL AND substr(resolved_at,1,10) >= ?{p_sql} GROUP BY d",
                [start] + p_args, days)
    blockers = [{"date": d, "reported": bc.get(d, 0), "resolved": br.get(d, 0)} for d in dates]

    # task completion trend
    tc = _daily(db, f"SELECT substr(completed_at,1,10) AS d, COUNT(*) AS n FROM tasks "
                    f"WHERE completed_at IS NOT NULL AND substr(completed_at,1,10) >= ?{p_sql} GROUP BY d",
                [start] + p_args, days)
    running = 0
    trend = []
    for d in dates:
        running += tc.get(d, 0)
        trend.append({"date": d, "completed": tc.get(d, 0), "cumulative": running})

    activity = team_activity(db, project)
    return {
        "days": days,
        "project": project,
        "project_completion": {"has_data": bool(completion), "data": completion},
        "task_status": {"has_data": total_tasks > 0, "data": statuses, "total": total_tasks},
        "meetings_over_time": {"has_data": any(x["meetings"] for x in meetings), "data": meetings},
        "blockers_over_time": {"has_data": any(x["reported"] or x["resolved"] for x in blockers), "data": blockers},
        "task_completion_trend": {"has_data": running > 0, "data": trend},
        "team_activity": {"has_data": any(a["messages"] or a["tasks_assigned"] for a in activity), "data": activity},
    }
