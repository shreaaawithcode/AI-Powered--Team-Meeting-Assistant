"""Project insights.

Two layers, deliberately separated:
  1. `compute_findings` - deterministic facts computed from stored data (each carries evidence).
  2. `generate_ai_suggestions` - optional LLM suggestions, validated against real task ids and
     always labelled as suggestions, never as verified facts.
"""
import json
import logging
from datetime import date
from typing import Any, Dict, List, Optional

from db import Database
from server.errors import Unavailable
from server.services.common import PRIORITY_RANK, cluster, date_range, jloads, one, rows, today
from server.services.summaries import parse_json_object

log = logging.getLogger("meeting.insights")
SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}


def _days_between(a: str, b: str) -> int:
    return (date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days


def compute_findings(db: Database, project: Optional[str] = None) -> List[Dict[str, Any]]:
    p_sql, p_args = (" AND project = ?", [project]) if project else ("", [])
    findings: List[Dict[str, Any]] = []
    now = today()

    # 1. delayed tasks
    for t in rows(db.conn.execute(
            f"SELECT id, project, title, priority, assignee, due_date FROM tasks "
            f"WHERE status != 'done' AND due_date IS NOT NULL AND due_date < ?{p_sql} ORDER BY due_date",
            [now] + p_args)):
        late = _days_between(t["due_date"], now)
        findings.append({
            "type": "delayed_task",
            "severity": "high" if t["priority"] in ("critical", "high") else "medium",
            "title": f"Task overdue: {t['title']}",
            "detail": f"Due {t['due_date']} ({late} day{'s' if late != 1 else ''} overdue), "
                      f"{t['priority']} priority, assignee: {t['assignee'] or 'unassigned'}.",
            "project": t["project"], "evidence": {"task_id": t["id"]}})

    # 2. low progress
    for f in rows(db.conn.execute(
            f"SELECT project, name, status, progress, owner FROM features "
            f"WHERE status IN ('in_progress','blocked') AND progress < 30{p_sql} ORDER BY progress", p_args)):
        findings.append({
            "type": "low_progress", "severity": "medium",
            "title": f"Low progress: {f['name']} ({f['progress']}%)",
            "detail": f"Feature is {f['status'].replace('_', ' ')} but only {f['progress']}% complete"
                      + (f"; owner: {f['owner']}." if f["owner"] else "."),
            "project": f["project"], "evidence": {"feature": f["name"], "progress": f["progress"]}})

    # 3. frequently reported blockers (same feature, or similar wording)
    blockers = rows(db.conn.execute(
        f"SELECT id, project, feature, description, status FROM blockers WHERE 1=1{p_sql} ORDER BY id", p_args))
    for group in cluster(blockers, "description", 0.6):
        if len(group) >= 2:
            active = sum(1 for b in group if b["status"] == "active")
            findings.append({
                "type": "frequent_blocker", "severity": "high" if active else "medium",
                "title": f"Similar blocker reported {len(group)} times",
                "detail": f"\"{group[0]['description']}\" - {active} still active.",
                "project": group[0]["project"], "evidence": {"blocker_ids": [b["id"] for b in group]}})
    by_feature: Dict[tuple, List[Dict[str, Any]]] = {}
    for b in blockers:
        if b["feature"]:
            by_feature.setdefault((b["project"], b["feature"]), []).append(b)
    for (proj, feat), group in by_feature.items():
        if len(group) >= 3:
            findings.append({
                "type": "frequent_blocker", "severity": "medium",
                "title": f"{feat} has had {len(group)} blockers",
                "detail": "Repeated blockers on one feature may indicate a deeper problem.",
                "project": proj, "evidence": {"blocker_ids": [b["id"] for b in group]}})

    # 4. stale active blockers
    for b in blockers:
        if b["status"] == "active":
            row = one(db, "SELECT created_at FROM blockers WHERE id = ?", (b["id"],))
            age = _days_between(row["created_at"], now)
            if age >= 7:
                findings.append({
                    "type": "stale_blocker", "severity": "medium",
                    "title": f"Blocker open for {age} days",
                    "detail": b["description"], "project": b["project"], "evidence": {"blocker_id": b["id"]}})

    # 5. repeated unresolved questions across meetings
    m_sql = " AND m.project = ?" if project else ""
    items = []
    for r in rows(db.conn.execute(
            f"SELECT s.meeting_id, s.unresolved, m.project FROM meeting_summaries s "
            f"JOIN meetings m ON m.id = s.meeting_id WHERE 1=1{m_sql}", p_args)):
        for text in jloads(r["unresolved"], []):
            items.append({"text": text, "meeting_id": r["meeting_id"], "project": r["project"]})
    for group in cluster(items, "text", 0.55):
        meetings = sorted({g["meeting_id"] for g in group})
        if len(meetings) >= 2:
            findings.append({
                "type": "repeated_unresolved", "severity": "medium",
                "title": f"Unresolved in {len(meetings)} meetings",
                "detail": group[0]["text"], "project": group[0]["project"],
                "evidence": {"meeting_ids": meetings}})

    findings.sort(key=lambda f: SEVERITY_RANK[f["severity"]])
    return findings


def suggested_priorities(db: Database, project: Optional[str] = None, limit: int = 5) -> List[Dict[str, Any]]:
    """Rule-based ordering of open tasks: overdue first, then blocked, then priority."""
    p_sql, p_args = (" AND project = ?", [project]) if project else ("", [])
    now = today()
    tasks = rows(db.conn.execute(
        f"SELECT id, project, title, status, priority, assignee, due_date FROM tasks "
        f"WHERE status != 'done'{p_sql}", p_args))

    def score(t):
        overdue = bool(t["due_date"] and t["due_date"] < now)
        return (0 if overdue else 1, 0 if t["status"] == "blocked" else 1, PRIORITY_RANK[t["priority"]],
                t["due_date"] or "9999")

    out = []
    for t in sorted(tasks, key=score)[:limit]:
        reasons = []
        if t["due_date"] and t["due_date"] < now:
            reasons.append("overdue")
        if t["status"] == "blocked":
            reasons.append("blocked")
        reasons.append(f"{t['priority']} priority")
        out.append({"task_id": t["id"], "project": t["project"], "title": t["title"],
                    "reason": ", ".join(reasons), "assignee": t["assignee"]})
    return out


def blocked_task_dependencies(db: Database, project: Optional[str] = None) -> List[Dict[str, Any]]:
    """Tasks that are held up by an active blocker which is linked to them (stored fact)."""
    p_sql, p_args = (" AND b.project = ?", [project]) if project else ("", [])
    return rows(db.conn.execute(
        f"SELECT t.id AS task_id, t.title AS task_title, b.id AS blocker_id, b.description "
        f"FROM blockers b JOIN tasks t ON t.id = b.task_id WHERE b.status='active'{p_sql}", p_args))


def latest_ai_run(db: Database, project: Optional[str] = None) -> Optional[Dict[str, Any]]:
    row = one(db, "SELECT * FROM ai_insight_runs WHERE project IS ? ORDER BY id DESC LIMIT 1", (project,))
    if row is None:
        return None
    return {"generated_at": row["generated_at"], "model": row["model"],
            **jloads(row["content"], {"priorities": [], "dependencies": []})}


def get_insights(db: Database, project: Optional[str] = None) -> Dict[str, Any]:
    findings = compute_findings(db, project)
    counts = {
        "tasks": one(db, "SELECT COUNT(*) AS n FROM tasks" + (" WHERE project = ?" if project else ""),
                     [project] if project else [])["n"],
        "blockers": one(db, "SELECT COUNT(*) AS n FROM blockers" + (" WHERE project = ?" if project else ""),
                        [project] if project else [])["n"],
        "meetings": one(db, "SELECT COUNT(*) AS n FROM meetings" + (" WHERE project = ?" if project else ""),
                        [project] if project else [])["n"],
    }
    return {
        "project": project,
        "data_points": counts,
        "findings": findings,
        "priorities": suggested_priorities(db, project),
        "task_dependencies": blocked_task_dependencies(db, project),
        "ai": latest_ai_run(db, project),
    }


AI_PROMPT = """\
You are a project analyst. Below is real project data (JSON). Suggest priorities and possible task \
dependencies. Return ONLY JSON:
{{"priorities": [{{"title": "short", "reason": "why, citing the data", "task_ids": [ids from the data]}}],
  "dependencies": [{{"task_id": id, "depends_on_task_id": id, "reason": "why"}}]}}
Rules: only use task ids that appear in the data; do not invent tasks, metrics or problems; \
if the data is too small to say anything, return empty lists. Maximum 5 items per list.

DATA:
{data}
"""


def generate_ai_suggestions(db: Database, llm, model: str, project: Optional[str] = None) -> Dict[str, Any]:
    p_sql, p_args = (" AND project = ?", [project]) if project else ("", [])
    tasks = rows(db.conn.execute(
        f"SELECT id, project, feature, title, status, priority, assignee, due_date FROM tasks "
        f"WHERE status != 'done'{p_sql} LIMIT 40", p_args))
    if not tasks:
        raise Unavailable("There are no open tasks to analyse yet. Create some tasks first.",
                          code="no_data")
    digest = {
        "today": today(),
        "open_tasks": tasks,
        "active_blockers": rows(db.conn.execute(
            f"SELECT project, feature, task_id, description, severity FROM blockers "
            f"WHERE status='active'{p_sql} LIMIT 20", p_args)),
        "low_progress_features": rows(db.conn.execute(
            f"SELECT project, name, progress FROM features WHERE progress < 30 AND status != 'not_started'{p_sql}",
            p_args)),
    }
    result = llm.invoke([("human", AI_PROMPT.format(data=json.dumps(digest, indent=1)))])
    data = parse_json_object(getattr(result, "content", str(result))) or {}
    valid_ids = {t["id"] for t in tasks}

    def ids(values) -> List[int]:
        return [int(v) for v in (values if isinstance(values, list) else [])
                if isinstance(v, (int, str)) and str(v).isdigit() and int(v) in valid_ids]

    priorities = []
    for p in data.get("priorities", []) if isinstance(data.get("priorities"), list) else []:
        if isinstance(p, dict) and str(p.get("title", "")).strip():
            priorities.append({"title": str(p["title"])[:150], "reason": str(p.get("reason", ""))[:300],
                               "task_ids": ids(p.get("task_ids"))})
    deps = []
    for d in data.get("dependencies", []) if isinstance(data.get("dependencies"), list) else []:
        if not isinstance(d, dict):
            continue
        a, b = ids([d.get("task_id")]), ids([d.get("depends_on_task_id")])
        if a and b and a[0] != b[0]:
            deps.append({"task_id": a[0], "depends_on_task_id": b[0], "reason": str(d.get("reason", ""))[:300]})
    content = {"priorities": priorities[:5], "dependencies": deps[:5]}
    with db.conn:
        db.conn.execute("INSERT INTO ai_insight_runs(project, content, model, generated_at) VALUES (?,?,?,?)",
                        (project, json.dumps(content), model, db.now()))
    return latest_ai_run(db, project)
