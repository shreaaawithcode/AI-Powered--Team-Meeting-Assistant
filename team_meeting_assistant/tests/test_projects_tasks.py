from datetime import date, timedelta


def test_project_crud_and_validation(client):
    r = client.post("/api/projects", json={"name": "Alpha", "description": "first"})
    assert r.status_code == 201 and r.json()["progress"] == 0
    assert client.post("/api/projects", json={"name": "alpha"}).status_code == 409  # case-insensitive
    bad = client.post("/api/projects", json={"name": "x/y"})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "validation_error"
    assert client.post("/api/projects", json={"name": "Beta", "start_date": "2026-05-02",
                                              "due_date": "2026-05-01"}).status_code == 422
    r = client.patch("/api/projects/Alpha", json={"status": "on_hold", "due_date": "2026-12-01"})
    assert r.json()["status"] == "on_hold" and r.json()["due_date"] == "2026-12-01"
    assert client.get("/api/projects/Nope").status_code == 404
    assert client.patch("/api/projects/Alpha", json={}).status_code == 400
    client.patch("/api/projects/Alpha", json={"status": "archived"})
    assert client.get("/api/projects").json() == []
    assert len(client.get("/api/projects?include_archived=true").json()) == 1


def test_feature_progress_goes_through_history(client):
    client.post("/api/projects", json={"name": "Alpha"})
    r = client.post("/api/projects/Alpha/features", json={"name": "Login", "owner": "backend"})
    assert r.status_code == 201 and r.json()["status"] == "not_started"
    assert client.post("/api/projects/Alpha/features", json={"name": "login"}).status_code == 409
    r = client.patch("/api/projects/Alpha/features/Login", json={"progress": 100})
    assert r.json()["status"] == "done"
    assert client.patch("/api/projects/Alpha/features/Login", json={"progress": 101}).status_code == 422
    assert client.get("/api/projects/Alpha").json()["progress"] == 100
    dash = client.get("/api/dashboard").json()
    assert any("Login" in u["description"] for u in dash["recent_updates"])


def test_task_lifecycle(client):
    client.post("/api/projects", json={"name": "Alpha"})
    client.post("/api/projects/Alpha/features", json={"name": "Login"})
    r = client.post("/api/tasks", json={"project": "Alpha", "title": "Build login", "feature": "login",
                                        "priority": "high", "assignee": "backend", "due_date": "2020-01-01"})
    assert r.status_code == 201
    t = r.json()
    assert t["feature"] == "Login" and t["overdue"] is True and t["origin"] == "user"
    r = client.patch(f"/api/tasks/{t['id']}", json={"status": "done"})
    assert r.json()["completed_at"] and r.json()["overdue"] is False
    r = client.patch(f"/api/tasks/{t['id']}", json={"status": "in_progress", "assignee": None})
    assert r.json()["completed_at"] is None and r.json()["assignee"] is None
    assert client.delete(f"/api/tasks/{t['id']}").status_code == 204
    assert client.get(f"/api/tasks/{t['id']}").status_code == 404


def test_task_validation(client):
    client.post("/api/projects", json={"name": "Alpha"})
    base = {"project": "Alpha", "title": "x"}
    assert client.post("/api/tasks", json={**base, "feature": "ghost"}).status_code == 400
    assert client.post("/api/tasks", json={**base, "priority": "urgent"}).status_code == 422
    assert client.post("/api/tasks", json={**base, "assignee": "ceo"}).status_code == 422
    assert client.post("/api/tasks", json={**base, "title": "  "}).status_code == 422
    assert client.post("/api/tasks", json={"project": "Nope", "title": "x"}).status_code == 404
    assert client.post("/api/tasks", json={**base, "milestone_id": 999}).status_code == 400
    client.post("/api/projects", json={"name": "Beta"})
    m = client.post("/api/projects/Beta/milestones", json={"title": "M1"}).json()
    assert client.post("/api/tasks", json={**base, "milestone_id": m["id"]}).status_code == 400  # wrong project


def test_task_filters(seeded):
    assert len(seeded.get("/api/tasks").json()) == 7
    assert len(seeded.get("/api/tasks?project=backend").json()) == 3
    assert len(seeded.get("/api/tasks?assignee=frontend").json()) == 2
    assert [t["title"] for t in seeded.get("/api/tasks?overdue=true").json()] == [
        "Obtain payment provider sandbox keys"]
    assert len(seeded.get("/api/tasks?q=push").json()) == 1
    assert seeded.get("/api/tasks?status=nonsense").status_code == 422
    first = seeded.get("/api/tasks").json()[0]
    assert first["priority"] in ("critical", "high")  # sorted by priority


def test_blockers_sync_task_and_feature(seeded):
    feature_before = next(f for f in seeded.get("/api/projects/web").json()["features"]
                          if f["name"] == "Dashboard redesign")
    assert feature_before["status"] == "in_progress"
    task = next(t for t in seeded.get("/api/tasks?project=web").json() if t["feature"] == "Dashboard redesign")
    r = seeded.post("/api/blockers", json={"project": "web", "feature": "Dashboard redesign",
                                           "task_id": task["id"], "description": "API not ready",
                                           "severity": "high"})
    assert r.status_code == 201
    bid = r.json()["id"]
    feat = next(f for f in seeded.get("/api/projects/web").json()["features"] if f["name"] == "Dashboard redesign")
    assert feat["status"] == "blocked" and feat["blockers"] == "API not ready"
    assert seeded.get(f"/api/tasks/{task['id']}").json()["status"] == "blocked"
    r = seeded.post(f"/api/blockers/{bid}/resolve", json={"resolution": "API shipped"})
    assert r.json()["status"] == "resolved" and r.json()["resolution"] == "API shipped"
    feat = next(f for f in seeded.get("/api/projects/web").json()["features"] if f["name"] == "Dashboard redesign")
    assert feat["status"] == "in_progress" and feat["blockers"] == ""
    assert seeded.get(f"/api/tasks/{task['id']}").json()["status"] == "in_progress"
    assert seeded.post(f"/api/blockers/{bid}/resolve", json={}).status_code == 409
    assert seeded.post(f"/api/blockers/{bid}/reopen").json()["status"] == "active"


def test_blocker_validation(seeded):
    assert seeded.post("/api/blockers", json={"project": "web", "description": "ab"}).status_code == 422
    assert seeded.post("/api/blockers", json={"project": "web", "description": "valid text",
                                              "feature": "ghost"}).status_code == 400
    assert seeded.post("/api/blockers", json={"project": "web", "description": "valid text",
                                              "task_id": 1}).status_code == 400  # task 1 is in backend
    active = seeded.get("/api/blockers?status=active").json()
    assert len(active) == 1 and active[0]["origin"] == "migrated"


def test_milestones(client):
    client.post("/api/projects", json={"name": "Alpha"})
    m = client.post("/api/projects/Alpha/milestones",
                    json={"title": "Beta release", "due_date": (date.today() + timedelta(days=5)).isoformat()}).json()
    r = client.patch(f"/api/milestones/{m['id']}", json={"status": "achieved"})
    assert r.json()["status"] == "achieved"
    assert len(client.get("/api/projects/Alpha/milestones").json()) == 1
    assert client.patch("/api/milestones/999", json={"status": "missed"}).status_code == 404


def test_demo_data_is_idempotent(client):
    assert client.post("/api/admin/demo-data").json() == {"tasks_added": 7}
    assert client.post("/api/admin/demo-data").json() == {"already_loaded": 1}
    assert len(client.get("/api/tasks").json()) == 7


def test_data_survives_restart(tmp_path):
    from fastapi.testclient import TestClient
    from server.main import create_app
    path = tmp_path / "persist.db"
    probe = lambda: {"ok": True, "models": [], "error": None, "base_url": "x"}  # noqa: E731
    c1 = TestClient(create_app(db_path=path, ollama_probe=probe, frontend_dist=tmp_path / "x"))
    c1.post("/api/projects", json={"name": "Alpha"})
    c1.post("/api/tasks", json={"project": "Alpha", "title": "Persist me"})
    c2 = TestClient(create_app(db_path=path, ollama_probe=probe, frontend_dist=tmp_path / "x"))
    assert c2.get("/api/tasks").json()[0]["title"] == "Persist me"
