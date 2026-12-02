"""Blocker management. Keeps the legacy `features.blockers` text in sync for the CLI."""
from typing import Any, Dict, List, Optional

from db import Database
from server.errors import BadRequest, Conflict, NotFound
from server.schemas import BlockerCreate, BlockerResolve
from server.services.common import log_update, one, require_project, rows

_SELECT = ("SELECT b.*, t.title AS task_title FROM blockers b "
           "LEFT JOIN tasks t ON t.id = b.task_id")


def sync_feature(db: Database, project: str, feature: Optional[str]) -> None:
    """Mirror active blockers onto features.blockers and recompute the feature status.

    Caller must commit.
    """
    if not feature:
        return
    feat = one(db, "SELECT progress FROM features WHERE project = ? AND name = ?", (project, feature))
    if feat is None:
        return
    texts = [r["description"] for r in db.conn.execute(
        "SELECT description FROM blockers WHERE project=? AND feature=? AND status='active' ORDER BY id",
        (project, feature))]
    text = "; ".join(texts)
    db.conn.execute(
        "UPDATE features SET blockers = ?, status = ? WHERE project = ? AND name = ?",
        (text, db.status_for(feat["progress"], text), project, feature))


def get_blocker(db: Database, blocker_id: int) -> Dict[str, Any]:
    b = one(db, _SELECT + " WHERE b.id = ?", (blocker_id,))
    if b is None:
        raise NotFound(f"Blocker {blocker_id} not found")
    return b


def list_blockers(db: Database, project: Optional[str] = None, status: Optional[str] = None,
                  severity: Optional[str] = None, feature: Optional[str] = None,
                  q: Optional[str] = None) -> List[Dict[str, Any]]:
    where, args = [], []
    for col, val in (("b.project", project), ("b.status", status),
                     ("b.severity", severity), ("b.feature", feature)):
        if val:
            where.append(f"{col} = ?"); args.append(val)
    if q:
        where.append("b.description LIKE ?"); args.append(f"%{q}%")
    sql = _SELECT + (" WHERE " + " AND ".join(where) if where else "") + (
        " ORDER BY (b.status = 'resolved'), "
        "CASE b.severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, b.id DESC")
    return rows(db.conn.execute(sql, args))


def create_blocker(db: Database, data: BlockerCreate, origin: str = "user",
                   meeting_id: Optional[int] = None, actor: str = "user") -> Dict[str, Any]:
    require_project(db, data.project)
    feature = None
    if data.feature:
        feat = db.find_feature(data.feature, data.project)
        if feat is None or feat.name.lower() != data.feature.lower():
            raise BadRequest(f"Feature '{data.feature}' does not exist in project '{data.project}'")
        feature = feat.name
    if data.task_id is not None:
        t = one(db, "SELECT project FROM tasks WHERE id = ?", (data.task_id,))
        if t is None or t["project"] != data.project:
            raise BadRequest(f"Task {data.task_id} does not belong to project '{data.project}'")
    with db.conn:
        cur = db.conn.execute(
            "INSERT INTO blockers(project, feature, task_id, description, severity, status, origin, "
            "meeting_id, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (data.project, feature, data.task_id, data.description, data.severity, "active",
             origin, meeting_id, db.now()))
        if data.task_id is not None:
            db.conn.execute("UPDATE tasks SET status = 'blocked', updated_at = ? "
                            "WHERE id = ? AND status != 'done'", (db.now(), data.task_id))
        sync_feature(db, data.project, feature)
        log_update(db, data.project, "blocker_reported", f"Blocker reported: {data.description}", actor)
    return get_blocker(db, cur.lastrowid)


def resolve_blocker(db: Database, blocker_id: int, data: BlockerResolve) -> Dict[str, Any]:
    b = get_blocker(db, blocker_id)
    if b["status"] == "resolved":
        raise Conflict("Blocker is already resolved")
    with db.conn:
        db.conn.execute("UPDATE blockers SET status='resolved', resolved_at=?, resolution=? WHERE id=?",
                        (db.now(), data.resolution, blocker_id))
        if b["task_id"] is not None:
            still = one(db, "SELECT 1 AS x FROM blockers WHERE task_id=? AND status='active' AND id!=?",
                        (b["task_id"], blocker_id))
            if not still:
                db.conn.execute("UPDATE tasks SET status='in_progress', updated_at=? "
                                "WHERE id=? AND status='blocked'", (db.now(), b["task_id"]))
        sync_feature(db, b["project"], b["feature"])
        log_update(db, b["project"], "blocker_resolved", f"Blocker resolved: {b['description']}")
    return get_blocker(db, blocker_id)


def reopen_blocker(db: Database, blocker_id: int) -> Dict[str, Any]:
    b = get_blocker(db, blocker_id)
    if b["status"] == "active":
        raise Conflict("Blocker is already active")
    with db.conn:
        db.conn.execute("UPDATE blockers SET status='active', resolved_at=NULL, resolution='' WHERE id=?",
                        (blocker_id,))
        sync_feature(db, b["project"], b["feature"])
        log_update(db, b["project"], "blocker_reopened", f"Blocker reopened: {b['description']}")
    return get_blocker(db, blocker_id)


def import_feature_blockers(db: Database) -> int:
    """Create blocker rows for feature blocker text that has none (CLI data). Returns count."""
    n = 0
    now = db.now()
    with db.conn:
        for f in rows(db.conn.execute("SELECT project, name, blockers FROM features WHERE blockers != ''")):
            if not one(db, "SELECT 1 AS x FROM blockers WHERE project=? AND feature=? AND description=?",
                       (f["project"], f["name"], f["blockers"])):
                db.conn.execute(
                    "INSERT INTO blockers(project, feature, description, status, origin, created_at) "
                    "VALUES (?,?,?,?,?,?)", (f["project"], f["name"], f["blockers"], "active", "migrated", now))
                n += 1
    return n
