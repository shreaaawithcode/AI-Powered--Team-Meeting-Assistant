"""Invalid and hostile requests: the API must answer with a clear 4xx in one error format and
must never crash (5xx) or damage stored data."""
import pytest

H = {"Content-Type": "application/json"}
BIG = "x" * 5000

# (method, url, request kwargs, expected status)
CASES = [
    ("POST", "/api/meetings", {"content": "{bad json", "headers": H}, 422),
    ("POST", "/api/meetings", {"content": "[]", "headers": H}, 422),
    ("POST", "/api/meetings", {"json": {"topic": BIG}}, 422),
    ("POST", "/api/meetings", {"json": {"topic": 12345}}, 422),
    ("POST", "/api/meetings", {"json": {"topic": "valid topic", "turns": "four"}}, 422),
    ("POST", "/api/meetings", {"json": {"topic": "valid topic", "participants": "pm"}}, 422),
    ("POST", "/api/projects", {"json": {"name": "bad/name"}}, 422),
    ("POST", "/api/projects", {"json": {"name": "x" * 61}}, 422),
    ("POST", "/api/projects", {"json": {"name": "ok name", "due_date": "2026-13-45"}}, 422),
    ("POST", "/api/projects", {"json": {"name": "Dates", "start_date": "2026-05-01", "due_date": "2026-01-01"}}, 422),
    ("POST", "/api/projects", {"json": {"name": "backend"}}, 409),
    ("POST", "/api/projects", {"json": {"name": "BACKEND"}}, 409),  # names are unique ignoring case
    ("POST", "/api/projects", {"json": {"name": "Robert'); DROP TABLE tasks;--"}}, 422),
    ("GET", "/api/projects/does-not-exist", {}, 404),
    ("GET", "/api/projects/%27%20OR%201%3D1--", {}, 404),
    ("PATCH", "/api/projects/backend", {"json": {}}, 400),
    ("PATCH", "/api/projects/backend", {"json": {"status": "weird"}}, 422),
    ("POST", "/api/projects/backend/features", {"json": {"name": "Notifications service"}}, 409),
    ("POST", "/api/projects/backend/features", {"json": {"name": "F", "progress": 101}}, 422),
    ("PATCH", "/api/projects/backend/features/Nope", {"json": {"progress": 5}}, 404),
    ("PATCH", "/api/projects/backend/features/Payment webhooks", {"json": {"progress": -1}}, 422),
    ("POST", "/api/tasks", {"json": {"project": "nope", "title": "t"}}, 404),
    ("POST", "/api/tasks", {"json": {"project": "backend", "title": ""}}, 422),
    ("POST", "/api/tasks", {"json": {"project": "backend", "title": "t", "priority": "urgent"}}, 422),
    ("POST", "/api/tasks", {"json": {"project": "backend", "title": "t", "due_date": "tomorrow"}}, 422),
    ("POST", "/api/tasks", {"json": {"project": "backend", "title": "t", "milestone_id": 9999}}, 400),
    ("POST", "/api/tasks", {"json": {"project": "backend", "title": "t", "feature": "Nope"}}, 400),
    ("GET", "/api/tasks/abc", {}, 422),
    ("GET", "/api/tasks/99999", {}, 404),
    ("PATCH", "/api/tasks/99999", {"json": {"status": "done"}}, 404),
    ("DELETE", "/api/tasks/99999", {}, 404),
    ("GET", "/api/tasks?status=bogus", {}, 422),
    ("GET", "/api/tasks?q=" + "a" * 200, {}, 422),
    ("POST", "/api/blockers", {"json": {"project": "backend", "description": "ab"}}, 422),
    ("POST", "/api/blockers", {"json": {"project": "backend", "description": "valid text", "task_id": 99999}}, 400),
    ("POST", "/api/blockers/99999/resolve", {"json": {}}, 404),
    ("POST", "/api/blockers/99999/reopen", {}, 404),
    ("POST", "/api/decisions/99999/approve", {}, 404),
    ("POST", "/api/action-items/99999/approve", {}, 404),
    ("POST", "/api/suggestions/99999/reject", {}, 404),
    ("POST", "/api/meetings/99999/stop", {}, 404),
    ("POST", "/api/meetings/99999/summary", {}, 404),
    ("PUT", "/api/settings", {"json": {}}, 400),
    ("PUT", "/api/settings", {"json": {"default_turns": 500}}, 422),
    ("PUT", "/api/settings", {"json": {"model": "not-installed-model"}}, 400),
    ("GET", "/api/analytics?days=1", {}, 422),
    ("GET", "/api/analytics?days=9999", {}, 422),
    ("GET", "/api/team/ceo", {}, 404),
    ("GET", "/api/nope", {}, 404),
    ("DELETE", "/api/projects/backend", {}, 405),
]


@pytest.mark.parametrize("method,url,kwargs,expected", CASES, ids=[f"{m} {u[:45]}" for m, u, _, _ in CASES])
def test_invalid_request_gets_clear_error(seeded, method, url, kwargs, expected):
    r = seeded.request(method, url, **kwargs)
    assert r.status_code == expected, r.text
    err = r.json()["error"]
    assert err["code"] and err["message"]


def test_hostile_input_did_not_damage_data(seeded):
    before = len(seeded.get("/api/tasks").json())
    for method, url, kwargs, _ in CASES:
        seeded.request(method, url, **kwargs)
    assert len(seeded.get("/api/tasks").json()) == before
    assert {p["name"] for p in seeded.get("/api/projects").json()} == {"app", "backend", "web"}
    assert seeded.get("/api/dashboard").status_code == 200


def test_ai_insights_without_tasks_is_a_clear_message(client):
    r = client.post("/api/insights/ai", json={})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "no_data"
    assert "Create some tasks" in r.json()["error"]["message"]


def test_double_approval_is_rejected(seeded, make_client):
    # approve the same decision twice: the second attempt must be a conflict, not a duplicate change
    client, app = make_client()
    client.post("/api/admin/demo-data")
    from conftest import run_meeting_and_wait
    m = run_meeting_and_wait(client, app, project="backend", turns=2)
    d = m["decisions"][0]["id"]
    assert client.post(f"/api/decisions/{d}/approve").status_code == 200
    assert client.post(f"/api/decisions/{d}/approve").status_code == 409
    a = m["action_items"][0]["id"]
    assert client.post(f"/api/action-items/{a}/approve", json={}).status_code == 200
    assert client.post(f"/api/action-items/{a}/approve", json={}).status_code == 409
    n_tasks = len([t for t in client.get("/api/tasks").json() if t["origin"] == "ai"])
    assert n_tasks == 1  # approving twice created exactly one task
    assert client.post(f"/api/meetings/{m['id']}/stop").status_code == 409  # already finished
