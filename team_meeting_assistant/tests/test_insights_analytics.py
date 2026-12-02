import json
from datetime import date, timedelta

from conftest import run_meeting_and_wait


def _iso(days_ago):
    return (date.today() - timedelta(days=days_ago)).isoformat()


def test_empty_database_shows_empty_states(client):
    a = client.get("/api/analytics").json()
    for key in ("project_completion", "task_status", "meetings_over_time", "blockers_over_time",
                "task_completion_trend", "team_activity"):
        assert a[key]["has_data"] is False, key
    assert len(a["meetings_over_time"]["data"]) == 30
    ins = client.get("/api/insights").json()
    assert ins["findings"] == [] and ins["priorities"] == [] and ins["ai"] is None
    assert ins["data_points"] == {"tasks": 0, "blockers": 0, "meetings": 0}
    d = client.get("/api/dashboard").json()
    assert d["totals"]["projects"] == 0 and d["recent_meetings"] == [] and d["recent_updates"] == []
    assert client.get("/api/analytics?days=3").status_code == 422


def test_dashboard_uses_real_data(make_client):
    client, app = make_client()
    client.post("/api/admin/demo-data")
    run_meeting_and_wait(client, app, project="backend", turns=2)
    d = client.get("/api/dashboard").json()
    t = d["totals"]
    assert t["projects"] == 3 and t["meetings"] == 1 and t["tasks_pending"] == 7 and t["tasks_completed"] == 0
    assert t["active_blockers"] == 1 and t["pending_approvals"] >= 2
    assert d["recent_meetings"][0]["project"] == "backend"
    assert {p["project"] for p in d["project_progress"]} == {"app", "web", "backend"}
    first = client.get("/api/tasks").json()[0]
    client.patch(f"/api/tasks/{first['id']}", json={"status": "done"})
    t = client.get("/api/dashboard").json()["totals"]
    assert t["tasks_completed"] == 1 and t["tasks_pending"] == 6


def test_analytics_reflect_stored_data(make_client):
    client, app = make_client()
    client.post("/api/admin/demo-data")
    run_meeting_and_wait(client, app, project="backend", turns=4)
    t = client.get("/api/tasks?project=backend").json()[0]
    client.patch(f"/api/tasks/{t['id']}", json={"status": "done"})
    a = client.get("/api/analytics").json()
    assert a["task_status"]["total"] == 7
    assert {s["status"]: s["count"] for s in a["task_status"]["data"]}["done"] == 1
    assert sum(x["meetings"] for x in a["meetings_over_time"]["data"]) == 1
    assert a["task_completion_trend"]["data"][-1]["cumulative"] == 1
    assert a["blockers_over_time"]["has_data"]  # migrated blocker is created today
    activity = {x["agent"]: x for x in a["team_activity"]["data"]}
    assert activity["pm"]["messages"] == 1 and activity["backend"]["tasks_assigned"] == 2
    only_web = client.get("/api/analytics?project=web").json()
    assert only_web["meetings_over_time"]["has_data"] is False
    assert [p["project"] for p in only_web["project_completion"]["data"]] == ["web"]


def test_deterministic_findings(client):
    client.post("/api/projects", json={"name": "Alpha"})
    client.post("/api/projects/Alpha/features", json={"name": "Login", "progress": 10})
    client.post("/api/tasks", json={"project": "Alpha", "title": "Late thing", "due_date": _iso(5),
                                    "priority": "critical"})
    client.post("/api/tasks", json={"project": "Alpha", "title": "Future thing", "due_date": _iso(-5)})
    for text in ("Waiting for payment provider keys", "Still waiting on payment provider keys"):
        client.post("/api/blockers", json={"project": "Alpha", "description": text})
    client.post("/api/blockers", json={"project": "Alpha", "description": "Totally different database issue"})
    ins = client.get("/api/insights").json()
    types = [f["type"] for f in ins["findings"]]
    delayed = [f for f in ins["findings"] if f["type"] == "delayed_task"]
    assert len(delayed) == 1 and "Late thing" in delayed[0]["title"] and delayed[0]["severity"] == "high"
    assert "frequent_blocker" in types  # the two similar blockers are grouped
    freq = next(f for f in ins["findings"] if f["type"] == "frequent_blocker")
    assert len(freq["evidence"]["blocker_ids"]) == 2
    assert [p["title"] for p in ins["priorities"]][0] == "Late thing"  # overdue + critical first
    assert "overdue" in ins["priorities"][0]["reason"]
    low = [f for f in ins["findings"] if f["type"] == "low_progress"]
    assert [f["title"] for f in low] == ["Low progress: Login (10%)"]
    assert not [f for f in ins["findings"] if "Future thing" in f["title"]]  # not overdue


def test_low_progress_and_repeated_unresolved(make_client):
    client, app = make_client()
    client.post("/api/admin/demo-data")
    # Push notifications is in_progress at 40% -> not low. Lower it to 10%.
    client.patch("/api/projects/app/features/Push notifications", json={"progress": 10})
    ins = client.get("/api/insights").json()
    low = [f for f in ins["findings"] if f["type"] == "low_progress"]
    assert [f["title"] for f in low] == ["Low progress: Push notifications (10%)"]
    # the same open question in two meetings is flagged; it is read from stored summaries
    run_meeting_and_wait(client, app, topic="first discussion", turns=2)
    assert not [f for f in client.get("/api/insights").json()["findings"] if f["type"] == "repeated_unresolved"]
    run_meeting_and_wait(client, app, topic="second discussion", turns=2)
    rep = [f for f in client.get("/api/insights").json()["findings"] if f["type"] == "repeated_unresolved"]
    assert len(rep) == 1 and "payment provider contact" in rep[0]["detail"]
    assert len(rep[0]["evidence"]["meeting_ids"]) == 2


def test_ai_suggestions_are_validated_against_real_tasks(make_client):
    client, app = make_client()
    r = client.post("/api/insights/ai", json={})
    assert r.status_code == 503 and r.json()["error"]["code"] == "no_data"  # nothing to analyse
    client.post("/api/admin/demo-data")
    r = client.post("/api/insights/ai", json={})
    assert r.status_code == 200
    ai = r.json()
    assert ai["model"] == "gemma3:4b" and ai["generated_at"]
    assert ai["priorities"][0]["task_ids"] == [1]  # invented id 9999 was dropped
    assert ai["dependencies"] == [{"task_id": 1, "depends_on_task_id": 2, "reason": "needs keys"}]
    assert client.get("/api/insights").json()["ai"]["priorities"][0]["title"] == "Unblock payments"
