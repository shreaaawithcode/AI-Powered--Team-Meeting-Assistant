"""Seed the SQLite database with sample projects and features.

Run once:  python seed.py      (safe to re-run; existing features are kept)
Edit SAMPLE_FEATURES below to match your real roadmap.
"""
import json

from config import CONTEXT_DIR, DB_PATH
from db import Database
from models import Feature

SAMPLE_FEATURES = [
    Feature("backend", "User authentication", "done", 100, "", "backend"),
    Feature("backend", "Notifications service", "in_progress", 55, "", "backend"),
    Feature("backend", "Payment webhooks", "blocked", 30, "Waiting on payment provider sandbox keys", "backend"),
    Feature("web", "Dashboard redesign", "in_progress", 70, "", "frontend"),
    Feature("web", "Settings page", "not_started", 0, "", "frontend"),
    Feature("app", "Push notifications", "in_progress", 40, "", "mobile"),
    Feature("app", "Offline mode", "not_started", 0, "", "mobile"),
]


def seed(db: Database) -> None:
    for path in sorted(CONTEXT_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        db.upsert_project(data["project"], data.get("description", ""))
    for f in SAMPLE_FEATURES:
        db.add_feature(f)


if __name__ == "__main__":
    database = Database(DB_PATH)
    seed(database)
    print(f"Seeded {DB_PATH}")
    print(database.status_text())
    database.close()
