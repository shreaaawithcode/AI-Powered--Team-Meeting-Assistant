"""Projects, features and milestones."""
from typing import Any, Dict, List, Optional

from db import Database
from models import Feature, ProgressUpdate
from server.errors import BadRequest, Conflict, NotFound
from server.schemas import (
    FeatureCreate, FeatureUpdate, MilestoneCreate, MilestoneUpdate, ProjectCreate, ProjectUpdate,
)
from server.services.common import log_update, one, require_project, rows

_LIST_SQL = """
SELECT p.name, p.description, p.status, p.start_date, p.due_date, p.created_at, p.updated_at,
  (SELECT COUNT(*) FROM features f WHERE f.project = p.name) AS feature_count,
  (SELECT COALESCE(ROUND(AVG(progress)), 0) FROM features f WHERE f.project = p.name) AS avg_progress,
  (SELECT COUNT(*) FROM tasks t WHERE t.project = p.name) AS task_count,
  (SELECT COUNT(*) FROM tasks t WHERE t.project = p.name AND t.status = 'done') AS tasks_done,
  (SELECT COUNT(*) FROM blockers b WHERE b.project = p.name AND b.status = 'active') AS active_blockers,
  (SELECT COUNT(*) FROM meetings m WHERE m.project = p.name) AS meeting_count
FROM projects p
"""


def _with_progress(p: Dict[str, Any]) -> Dict[str, Any]:
    """Project progress = average feature progress; falls back to task completion."""
    if p["feature_count"]:
        p["progress"] = int(p["avg_progress"])
    elif p["task_count"]:
        p["progress"] = round(100 * p["tasks_done"] / p["task_count"])
    else:
        p["progress"] = 0
    return p


def list_projects(db: Database, include_archived: bool = False,
                  q: Optional[str] = None) -> List[Dict[str, Any]]:
    sql, args = _LIST_SQL + " WHERE 1=1", []
    if not include_archived:
        sql += " AND p.status != 'archived'"
    if q:
        sql += " AND (p.name LIKE ? OR p.description LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    sql += " ORDER BY p.name"
    return [_with_progress(r) for r in rows(db.conn.execute(sql, args))]


def get_project(db: Database, name: str) -> Dict[str, Any]:
    p = one(db, _LIST_SQL + " WHERE p.name = ?", (name,))
    if p is None:
        raise NotFound(f"Project '{name}' not found")
    p = _with_progress(p)
    p["features"] = rows(db.conn.execute(
        "SELECT name, status, progress, blockers, owner FROM features WHERE project = ? ORDER BY name",
        (name,)))
    p["milestones"] = list_milestones(db, name)
    return p


def create_project(db: Database, data: ProjectCreate) -> Dict[str, Any]:
    if one(db, "SELECT 1 AS x FROM projects WHERE lower(name) = lower(?)", (data.name,)):
        raise Conflict(f"A project named '{data.name}' already exists")
    now = db.now()
    with db.conn:
        db.conn.execute(
            "INSERT INTO projects(name, description, status, start_date, due_date, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (data.name, data.description, data.status,
             data.start_date.isoformat() if data.start_date else None,
             data.due_date.isoformat() if data.due_date else None, now, now),
        )
        log_update(db, data.name, "project_created", f"Project '{data.name}' created")
    return get_project(db, data.name)


def update_project(db: Database, name: str, data: ProjectUpdate) -> Dict[str, Any]:
    require_project(db, name)
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise BadRequest("Nothing to update")
    for k in ("start_date", "due_date"):
        if k in changes and changes[k] is not None:
            changes[k] = changes[k].isoformat()
    changes["updated_at"] = db.now()
    sets = ", ".join(f"{k} = ?" for k in changes)
    with db.conn:
        db.conn.execute(f"UPDATE projects SET {sets} WHERE name = ?", (*changes.values(), name))
        log_update(db, name, "project_updated", f"Project '{name}' updated")
    return get_project(db, name)


# ----------------------------------------------------------------- features
def create_feature(db: Database, project: str, data: FeatureCreate) -> Dict[str, Any]:
    require_project(db, project)
    if one(db, "SELECT 1 AS x FROM features WHERE project=? AND lower(name)=lower(?)",
           (project, data.name)):
        raise Conflict(f"Feature '{data.name}' already exists in '{project}'")
    status = db.status_for(data.progress, "")
    db.add_feature(Feature(project, data.name, status, data.progress, "", data.owner or ""))
    with db.conn:
        log_update(db, project, "feature_created", f"Feature '{data.name}' added")
    return one(db, "SELECT project, name, status, progress, blockers, owner FROM features "
                   "WHERE project=? AND name=?", (project, data.name))


def update_feature(db: Database, project: str, feature: str, data: FeatureUpdate) -> Dict[str, Any]:
    require_project(db, project)
    feat = db.find_feature(feature, project)
    if feat is None or feat.name.lower() != feature.lower():
        raise NotFound(f"Feature '{feature}' not found in '{project}'")
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise BadRequest("Nothing to update")
    if "owner" in changes:
        with db.conn:
            db.conn.execute("UPDATE features SET owner = ? WHERE project = ? AND name = ?",
                            (changes["owner"] or "", project, feat.name))
    if changes.get("progress") is not None:
        # goes through the existing update path so the history table is written too
        db.apply_update(ProgressUpdate(project, feat.name, progress=changes["progress"],
                                       source="user", note="manual progress update"))
    return one(db, "SELECT project, name, status, progress, blockers, owner FROM features "
                   "WHERE project=? AND name=?", (project, feat.name))


# --------------------------------------------------------------- milestones
def list_milestones(db: Database, project: str) -> List[Dict[str, Any]]:
    return rows(db.conn.execute(
        "SELECT * FROM milestones WHERE project = ? ORDER BY due_date IS NULL, due_date, id", (project,)))


def create_milestone(db: Database, project: str, data: MilestoneCreate) -> Dict[str, Any]:
    require_project(db, project)
    with db.conn:
        cur = db.conn.execute(
            "INSERT INTO milestones(project, title, description, due_date, created_at) VALUES (?,?,?,?,?)",
            (project, data.title, data.description,
             data.due_date.isoformat() if data.due_date else None, db.now()))
        log_update(db, project, "milestone_created", f"Milestone '{data.title}' created")
    return one(db, "SELECT * FROM milestones WHERE id = ?", (cur.lastrowid,))


def update_milestone(db: Database, milestone_id: int, data: MilestoneUpdate) -> Dict[str, Any]:
    m = one(db, "SELECT * FROM milestones WHERE id = ?", (milestone_id,))
    if m is None:
        raise NotFound(f"Milestone {milestone_id} not found")
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise BadRequest("Nothing to update")
    if changes.get("due_date") is not None:
        changes["due_date"] = changes["due_date"].isoformat()
    sets = ", ".join(f"{k} = ?" for k in changes)
    with db.conn:
        db.conn.execute(f"UPDATE milestones SET {sets} WHERE id = ?", (*changes.values(), milestone_id))
        if "status" in changes:
            log_update(db, m["project"], "milestone_updated",
                       f"Milestone '{m['title']}' marked {changes['status']}")
    return one(db, "SELECT * FROM milestones WHERE id = ?", (milestone_id,))
