"""Optional demo data so a fresh install is not empty. Loaded only when the user clicks the button.

It adds sample projects/features (the same ones the CLI seeds), a few tasks and milestones with
dates relative to today. It never creates fake meetings, summaries or analytics.
"""
from datetime import date, timedelta
from typing import Dict

from db import Database
from seed import seed
from server.services import blockers as blocker_service
from server.services.common import one
from server.services.settings import get_setting, set_setting

_TASKS = [
    # project, feature, title, status, priority, assignee, due offset (days)
    ("backend", "Payment webhooks", "Obtain payment provider sandbox keys", "blocked", "high", "pm", -3),
    ("backend", "Notifications service", "Add retry logic to notification workers", "in_progress", "high", "backend", 4),
    ("backend", "Notifications service", "Document notification API", "todo", "low", "backend", 14),
    ("web", "Dashboard redesign", "Implement responsive dashboard grid", "in_progress", "medium", "frontend", 6),
    ("web", "Settings page", "Design settings page wireframes", "todo", "medium", "frontend", 9),
    ("app", "Push notifications", "Integrate push notification SDK", "in_progress", "high", "mobile", 5),
    ("app", "Offline mode", "Prototype 30-day offline cache", "todo", "medium", "mobile", 20),
]


def load_demo(db: Database) -> Dict[str, int]:
    if get_setting(db, "demo_loaded") == "1":
        return {"already_loaded": 1}
    seed(db)
    blocker_service.import_feature_blockers(db)
    now, created = db.now(), 0
    with db.conn:
        for project, feature, title, status, priority, assignee, offset in _TASKS:
            if one(db, "SELECT 1 AS x FROM tasks WHERE project=? AND title=?", (project, title)):
                continue
            due = (date.today() + timedelta(days=offset)).isoformat()
            db.conn.execute(
                "INSERT INTO tasks(project, feature, title, status, priority, assignee, due_date, origin, "
                "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (project, feature, title, status, priority, assignee, due, "user", now, now))
            created += 1
        for project, title, offset in (("backend", "Notifications beta", 21), ("web", "Dashboard launch", 30)):
            if not one(db, "SELECT 1 AS x FROM milestones WHERE project=? AND title=?", (project, title)):
                db.conn.execute(
                    "INSERT INTO milestones(project, title, due_date, created_at) VALUES (?,?,?,?)",
                    (project, title, (date.today() + timedelta(days=offset)).isoformat(), now))
    set_setting(db, "demo_loaded", "1")
    return {"tasks_added": created}
