"""Tasks (user- or AI-originated) with priorities, assignees and due dates."""
from typing import Any, Dict, List, Optional

from db import Database
from server.errors import BadRequest, NotFound
from server.schemas import TaskCreate, TaskUpdate
from server.services.common import log_update, one, require_project, rows, today

_ORDER = (
    "ORDER BY (t.status = 'done'), "
    "CASE t.priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, "
    "t.due_date IS NULL, t.due_date, t.id DESC"
)
_SELECT = ("SELECT t.*, m.title AS milestone_title FROM tasks t "
           "LEFT JOIN milestones m ON m.id = t.milestone_id")


def _decorate(task: Dict[str, Any]) -> Dict[str, Any]:
    task["overdue"] = bool(task["due_date"] and task["status"] != "done" and task["due_date"] < today())
    return task


def get_task(db: Database, task_id: int) -> Dict[str, Any]:
    t = one(db, _SELECT + " WHERE t.id = ?", (task_id,))
    if t is None:
        raise NotFound(f"Task {task_id} not found")
    return _decorate(t)


def list_tasks(db: Database, project: Optional[str] = None, status: Optional[str] = None,
               priority: Optional[str] = None, assignee: Optional[str] = None,
               q: Optional[str] = None, overdue: Optional[bool] = None,
               milestone_id: Optional[int] = None, limit: int = 500) -> List[Dict[str, Any]]:
    where, args = [], []
    if project:
        where.append("t.project = ?"); args.append(project)
    if status:
        where.append("t.status = ?"); args.append(status)
    if priority:
        where.append("t.priority = ?"); args.append(priority)
    if assignee == "unassigned":
        where.append("t.assignee IS NULL")
    elif assignee:
        where.append("t.assignee = ?"); args.append(assignee)
    if milestone_id:
        where.append("t.milestone_id = ?"); args.append(milestone_id)
    if q:
        where.append("(t.title LIKE ? OR t.description LIKE ?)"); args += [f"%{q}%", f"%{q}%"]
    if overdue:
        where.append("t.due_date IS NOT NULL AND t.due_date < ? AND t.status != 'done'"); args.append(today())
    sql = _SELECT + (" WHERE " + " AND ".join(where) if where else "") + f" {_ORDER} LIMIT ?"
    return [_decorate(r) for r in rows(db.conn.execute(sql, (*args, limit)))]


def _check_links(db: Database, project: str, feature: Optional[str], milestone_id: Optional[int]) -> Optional[str]:
    canonical = None
    if feature:
        feat = db.find_feature(feature, project)
        if feat is None or feat.name.lower() != feature.lower():
            raise BadRequest(f"Feature '{feature}' does not exist in project '{project}'")
        canonical = feat.name
    if milestone_id is not None:
        m = one(db, "SELECT project FROM milestones WHERE id = ?", (milestone_id,))
        if m is None or m["project"] != project:
            raise BadRequest(f"Milestone {milestone_id} does not belong to project '{project}'")
    return canonical


def create_task(db: Database, data: TaskCreate, origin: str = "user",
                meeting_id: Optional[int] = None, actor: str = "user") -> Dict[str, Any]:
    require_project(db, data.project)
    feature = _check_links(db, data.project, data.feature, data.milestone_id)
    now = db.now()
    with db.conn:
        cur = db.conn.execute(
            "INSERT INTO tasks(project, feature, milestone_id, title, description, status, priority, "
            "assignee, due_date, origin, meeting_id, created_at, updated_at, completed_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (data.project, feature, data.milestone_id, data.title, data.description, data.status,
             data.priority, data.assignee, data.due_date.isoformat() if data.due_date else None,
             origin, meeting_id, now, now, now if data.status == "done" else None))
        log_update(db, data.project, "task_created", f"Task '{data.title}' created", actor)
    return get_task(db, cur.lastrowid)


def update_task(db: Database, task_id: int, data: TaskUpdate) -> Dict[str, Any]:
    task = get_task(db, task_id)
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise BadRequest("Nothing to update")
    if "title" in changes and changes["title"] is None:
        raise BadRequest("title cannot be empty")
    if "status" in changes and changes["status"] is None:
        raise BadRequest("status cannot be empty")
    if "priority" in changes and changes["priority"] is None:
        raise BadRequest("priority cannot be empty")
    if "feature" in changes or "milestone_id" in changes:
        feature = changes.get("feature", task["feature"])
        milestone = changes.get("milestone_id", task["milestone_id"])
        canonical = _check_links(db, task["project"], feature, milestone)
        if "feature" in changes:
            changes["feature"] = canonical
    if changes.get("due_date") is not None:
        changes["due_date"] = changes["due_date"].isoformat()
    now = db.now()
    completing = changes.get("status") == "done" and task["status"] != "done"
    if "status" in changes:
        changes["completed_at"] = now if changes["status"] == "done" else None
    changes["updated_at"] = now
    sets = ", ".join(f"{k} = ?" for k in changes)
    with db.conn:
        db.conn.execute(f"UPDATE tasks SET {sets} WHERE id = ?", (*changes.values(), task_id))
        if completing:
            log_update(db, task["project"], "task_completed", f"Task '{task['title']}' completed")
        elif "status" in changes and changes["status"] != task["status"]:
            log_update(db, task["project"], "task_updated",
                       f"Task '{task['title']}' moved to {changes['status']}")
    return get_task(db, task_id)


def delete_task(db: Database, task_id: int) -> None:
    task = get_task(db, task_id)
    with db.conn:
        db.conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        log_update(db, task["project"], "task_deleted", f"Task '{task['title']}' deleted")
