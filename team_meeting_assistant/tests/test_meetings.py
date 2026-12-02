import time

import httpx

from conftest import PROBE_OK, FakeMsg, ScriptedLLM, run_meeting_and_wait


def test_full_meeting_flow(make_client, seeded=None):
    client, app = make_client()
    client.post("/api/admin/demo-data")
    m = run_meeting_and_wait(client, app, project="backend")
    assert m["status"] == "completed" and m["error"] is None
    assert [x["speaker"] for x in m["messages"]] == ["user", "pm", "backend", "frontend", "mobile"]
    assert all(x["created_at"] for x in m["messages"])
    assert m["messages"][1]["speaker_name"] == "Project Manager"
    # tag lines are stripped from the visible text
    assert "[PROGRESS]" not in m["messages"][1]["content"]
    assert m["summary_status"] == "ready" and m["summary"]["generation"] == "llm"
    assert m["summary"]["objective"] and m["summary"]["contributions"]["backend"]
    assert len(m["decisions"]) == 1 and m["decisions"][0]["status"] == "proposed"
    assert len(m["action_items"]) == 2 and all(a["status"] == "suggested" for a in m["action_items"])
    # only the tag for a *known* feature became a suggestion; "Ghost feature" was ignored
    kinds = sorted((s["kind"], s["feature"]) for s in m["suggestions"])
    assert kinds == [("blocker", "Payment webhooks"), ("progress", "Notifications service")]


def test_ai_suggestions_do_not_change_data_until_approved(make_client):
    client, app = make_client()
    client.post("/api/admin/demo-data")
    m = run_meeting_and_wait(client, app, project="backend")
    feats = {f["name"]: f for f in client.get("/api/projects/backend").json()["features"]}
    assert feats["Notifications service"]["progress"] == 55  # unchanged by the discussion

    prog = next(s for s in m["suggestions"] if s["kind"] == "progress")
    r = client.post(f"/api/suggestions/{prog['id']}/approve")
    assert r.json()["status"] == "approved"
    feats = {f["name"]: f for f in client.get("/api/projects/backend").json()["features"]}
    assert feats["Notifications service"]["progress"] == 80
    assert client.post(f"/api/suggestions/{prog['id']}/approve").status_code == 409  # not twice

    blk = next(s for s in m["suggestions"] if s["kind"] == "blocker")
    before = len(client.get("/api/blockers?status=active").json())
    client.post(f"/api/suggestions/{blk['id']}/approve")
    after = client.get("/api/blockers?status=active").json()
    assert len(after) == before + 1 and any(b["origin"] == "ai" for b in after)

    assert client.get("/api/suggestions").json() == []  # nothing pending any more


def test_rejecting_a_suggestion_changes_nothing(make_client):
    client, app = make_client()
    client.post("/api/admin/demo-data")
    m = run_meeting_and_wait(client, app, project="backend")
    prog = next(s for s in m["suggestions"] if s["kind"] == "progress")
    assert client.post(f"/api/suggestions/{prog['id']}/reject").json()["status"] == "rejected"
    feats = {f["name"]: f for f in client.get("/api/projects/backend").json()["features"]}
    assert feats["Notifications service"]["progress"] == 55


def test_decisions_and_action_items_need_approval(make_client):
    client, app = make_client()
    client.post("/api/admin/demo-data")
    m = run_meeting_and_wait(client, app, project="backend")
    n_tasks = len(client.get("/api/tasks").json())
    item = m["action_items"][0]
    r = client.post(f"/api/action-items/{item['id']}/approve", json={"priority": "high"})
    assert r.status_code == 200 and r.json()["status"] == "approved" and r.json()["task_id"]
    tasks = client.get("/api/tasks").json()
    assert len(tasks) == n_tasks + 1
    created = next(t for t in tasks if t["id"] == r.json()["task_id"])
    assert created["origin"] == "ai" and created["meeting_id"] == m["id"] and created["priority"] == "high"
    assert created["assignee"] == "backend" and created["project"] == "backend"
    rej = client.post(f"/api/action-items/{m['action_items'][1]['id']}/reject").json()
    assert rej["status"] == "rejected" and rej["task_id"] is None
    assert len(client.get("/api/tasks").json()) == n_tasks + 1
    d = m["decisions"][0]
    assert client.post(f"/api/decisions/{d['id']}/approve").json()["status"] == "approved"
    assert client.post(f"/api/decisions/{d['id']}/reject").status_code == 409
    # reviewed items can no longer be regenerated away
    assert client.post(f"/api/meetings/{m['id']}/summary").status_code == 409


def test_action_item_needs_project_when_meeting_has_none(make_client):
    client, app = make_client()
    client.post("/api/admin/demo-data")
    m = run_meeting_and_wait(client, app)  # no project
    item = m["action_items"][0]
    assert client.post(f"/api/action-items/{item['id']}/approve", json={}).status_code == 400
    ok = client.post(f"/api/action-items/{item['id']}/approve", json={"project": "web"})
    assert ok.status_code == 200
    assert client.get(f"/api/tasks/{ok.json()['task_id']}").json()["project"] == "web"


def test_participants_mentions_and_turns(make_client):
    client, app = make_client()
    m = run_meeting_and_wait(client, app, topic="@backend what about the API?", turns=3)
    assert m["participants"] == ["backend"]
    assert [x["speaker"] for x in m["messages"]] == ["user", "backend", "backend", "backend"]
    m = run_meeting_and_wait(client, app, topic="status please", participants=["mobile", "pm"], turns=4)
    assert [x["speaker"] for x in m["messages"]][1:] == ["pm", "mobile", "pm", "mobile"]
    m = run_meeting_and_wait(client, app, topic="status please", turns=6)
    assert [x["speaker"] for x in m["messages"]][1:] == ["pm", "backend", "frontend", "mobile", "pm", "backend"]


def test_agents_see_previous_messages(make_client):
    log = []
    client, app = make_client(llm_factory=lambda model, json_mode=False: ScriptedLLM(json_mode, log=log))
    run_meeting_and_wait(client, app)
    last_prompt = log[3][1][1]  # 4th agent's human message
    assert "reply 1" in last_prompt and "reply 3" in last_prompt
    system = log[0][0][1]
    assert "STRICT RULES" in system and "PROJECT CONTEXT" in system


def test_stop_meeting_safely(make_client):
    client, app = make_client(llm_factory=lambda model, json_mode=False: ScriptedLLM(json_mode, delay=0.25))
    resp = client.post("/api/meetings", json={"topic": "long discussion", "turns": 12})
    mid = resp.json()["id"]
    for _ in range(50):
        if client.get(f"/api/meetings/{mid}").json()["message_count"] >= 2:
            break
        time.sleep(0.05)
    assert client.post(f"/api/meetings/{mid}/stop").status_code == 200
    app.state.meetings.join(mid, 30)
    m = client.get(f"/api/meetings/{mid}").json()
    assert m["status"] == "stopped" and 2 <= m["message_count"] < 13
    assert m["summary_status"] == "ready"  # partial meetings are still summarised
    assert client.post(f"/api/meetings/{mid}/stop").status_code == 409  # no longer running


def test_only_one_meeting_at_a_time(make_client):
    client, app = make_client(llm_factory=lambda model, json_mode=False: ScriptedLLM(json_mode, delay=0.2))
    first = client.post("/api/meetings", json={"topic": "first topic", "turns": 3}).json()["id"]
    r = client.post("/api/meetings", json={"topic": "second topic"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "meeting_in_progress"
    app.state.meetings.join(first, 30)
    assert client.post("/api/meetings", json={"topic": "third topic", "turns": 1}).status_code == 201


def test_polling_returns_only_new_messages(make_client):
    client, app = make_client()
    m = run_meeting_and_wait(client, app)
    after = client.get(f"/api/meetings/{m['id']}?after=2").json()
    assert [x["seq"] for x in after["messages"]] == [3, 4]
    assert after["message_count"] == 5


def test_ollama_unavailable_gives_clear_error(make_client):
    down = lambda: {"ok": False, "models": [], "base_url": "http://x", "error": "Cannot reach Ollama at http://x"}  # noqa: E731
    client, _ = make_client(probe=down)
    r = client.post("/api/meetings", json={"topic": "hello team"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "ollama_unavailable"
    assert "Ollama" in r.json()["error"]["message"]
    assert client.get("/api/meetings").json() == []  # nothing half-created


def test_missing_model_gives_clear_error(make_client):
    probe = lambda: {"ok": True, "models": ["other:1b"], "base_url": "x", "error": None}  # noqa: E731
    client, _ = make_client(probe=probe)
    r = client.post("/api/meetings", json={"topic": "hello team"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "model_missing"
    assert "ollama pull gemma3:4b" in r.json()["error"]["message"]


def test_llm_failure_marks_meeting_failed_with_message(make_client):
    boom = httpx.ConnectError("Connection refused")
    client, app = make_client(llm_factory=lambda model, json_mode=False: ScriptedLLM(json_mode, fail_with=boom))
    m = run_meeting_and_wait(client, app)
    assert m["status"] == "failed" and "Cannot reach Ollama" in m["error"]
    assert m["summary_status"] == "skipped"
    assert [x["speaker"] for x in m["messages"]] == ["user"]  # the topic is still recorded


def test_invalid_summary_json_falls_back_to_transcript_summary(make_client):
    client, app = make_client(llm_factory=lambda model, json_mode=False: ScriptedLLM(json_mode, bad_json=True))
    m = run_meeting_and_wait(client, app)
    assert m["summary"]["generation"] == "fallback"
    assert m["summary"]["contributions"]["pm"].startswith("reply 1")
    assert m["decisions"] == [] and m["action_items"] == []  # nothing is invented


def test_validation_errors(client):
    assert client.post("/api/meetings", json={"topic": "x"}).status_code == 422
    assert client.post("/api/meetings", json={"topic": "valid topic", "turns": 0}).status_code == 422
    assert client.post("/api/meetings", json={"topic": "valid topic", "turns": 99}).status_code == 422
    assert client.post("/api/meetings", json={"topic": "valid topic", "participants": ["ceo"]}).status_code == 422
    assert client.post("/api/meetings", json={"topic": "valid topic", "project": "nope"}).status_code == 404
    assert client.get("/api/meetings/999").status_code == 404


def test_history_list_filters_and_persistence(make_client, tmp_path):
    client, app = make_client()
    client.post("/api/admin/demo-data")
    run_meeting_and_wait(client, app, project="backend", topic="backend planning session", turns=2)
    run_meeting_and_wait(client, app, project="web", topic="web dashboard review", turns=2)
    assert len(client.get("/api/meetings").json()) == 2
    assert len(client.get("/api/meetings?project=web").json()) == 1
    assert len(client.get("/api/meetings?q=planning").json()) == 1
    assert client.get("/api/meetings?status=failed").json() == []
    # a brand-new app instance on the same DB still has the full transcript and summary
    from fastapi.testclient import TestClient
    from server.main import create_app
    c2 = TestClient(create_app(db_path=tmp_path / "test.db", ollama_probe=PROBE_OK,
                               frontend_dist=tmp_path / "x"))
    first = c2.get("/api/meetings").json()[-1]
    full = c2.get(f"/api/meetings/{first['id']}").json()
    assert len(full["messages"]) == 3 and full["summary"]["objective"]


def test_interrupted_meetings_are_marked_failed_on_startup(tmp_path):
    from fastapi.testclient import TestClient
    from db import Database
    from server.main import create_app
    path = tmp_path / "crash.db"
    db = Database(path)
    db.conn.execute("INSERT INTO meetings(title, topic, status, participants, turns, created_at) "
                    "VALUES ('t','topic','running','[]',4,'2026-01-01T00:00:00+00:00')")
    db.conn.commit(); db.close()
    c = TestClient(create_app(db_path=path, ollama_probe=PROBE_OK, frontend_dist=tmp_path / "x"))
    m = c.get("/api/meetings/1").json()
    assert m["status"] == "failed" and "restarted" in m["error"]


def test_settings_model_switch(make_client):
    client, app = make_client()
    s = client.get("/api/settings").json()
    assert s["model"] == "gemma3:4b" and s["ollama"]["ok"]
    assert client.put("/api/settings", json={"model": "nope:7b"}).status_code == 400
    s = client.put("/api/settings", json={"model": "gemma3:1b", "default_turns": 6}).json()
    assert s["model"] == "gemma3:1b" and s["default_turns"] == 6
    m = run_meeting_and_wait(client, app, turns=1)
    assert m["model"] == "gemma3:1b"
    assert client.put("/api/settings", json={}).status_code == 400


def test_empty_summary_json_falls_back_instead_of_claiming_ai_wrote_it(make_client):
    # valid JSON with every list empty (seen with small models) must not be labelled as an AI summary
    client, app = make_client(llm_factory=lambda model, json_mode=False: ScriptedLLM(json_mode, hollow_first=5))
    m = run_meeting_and_wait(client, app)
    assert m["summary"]["generation"] == "fallback"
    assert m["summary"]["key_points"] and m["summary"]["contributions"]["pm"].startswith("reply 1")


def test_empty_summary_is_retried_once_and_good_retry_is_kept(make_client):
    client, app = make_client(llm_factory=lambda model, json_mode=False: ScriptedLLM(json_mode, hollow_first=1))
    m = run_meeting_and_wait(client, app)
    assert m["summary"]["generation"] == "llm" and m["summary"]["key_points"]


def test_inline_blocker_tags_are_hidden_for_every_agent_but_blocker_is_kept(make_client):
    # small models put the tag at the end of the sentence instead of on its own line
    client, app = make_client(llm_factory=lambda model, json_mode=False: ScriptedLLM(json_mode, inline_tags=True))
    client.post("/api/admin/demo-data")
    n_before = len(client.get("/api/blockers").json())  # the sample data already contains a blocker
    m = run_meeting_and_wait(client, app, project="backend")
    agent_msgs = [x for x in m["messages"] if x["speaker"] != "user"]
    assert len(agent_msgs) == 4
    for x in agent_msgs:
        assert "[BLOCKER]" not in x["content"] and "[PROGRESS]" not in x["content"]
        assert x["content"].startswith("reply ") and x["content"].endswith("from agent.")  # text preserved
    # the blocker information is still available, as one pending suggestion awaiting approval
    blockers = [s for s in m["suggestions"] if s["kind"] == "blocker"]
    assert [(s["feature"], s["value"], s["status"]) for s in blockers] == [("Payment webhooks", "keys missing", "pending")]
    assert len(client.get("/api/blockers").json()) == n_before  # nothing applied without approval
    assert client.post(f"/api/suggestions/{blockers[0]['id']}/approve").status_code == 200
    assert any(b["description"] == "keys missing" for b in client.get("/api/blockers").json())


def _project_less_blocker_llm(log=None):
    class L(ScriptedLLM):
        def invoke(self, messages):
            if self.json_mode:
                return super().invoke(messages)
            self.log.append(messages)
            return FakeMsg("We should define scope today. [BLOCKER] Overall Project = No Scope Defined")
    return lambda model, json_mode=False: L(json_mode, log=log)


def test_blocker_for_untracked_feature_is_hidden_but_kept_and_approvable(make_client):
    log = []
    client, app = make_client(llm_factory=_project_less_blocker_llm(log))
    client.post("/api/admin/demo-data")
    n_before = len(client.get("/api/blockers").json())
    m = run_meeting_and_wait(client, app, project="backend")
    for x in m["messages"]:
        assert "[BLOCKER]" not in x["content"]
    assert [x["content"] for x in m["messages"][1:]] == ["We should define scope today."] * 4
    # four agents reported it, but there is one pending suggestion, and nothing is applied yet
    pend = [s for s in m["suggestions"] if s["kind"] == "blocker"]
    assert [(s["feature"], s["value"], s["status"]) for s in pend] == [("Overall Project", "No Scope Defined", "pending")]
    assert len(client.get("/api/blockers").json()) == n_before
    # the summary model is told about it (the tag is no longer in the transcript text)
    summary_prompts = [msg[-1][1] for msg in log if "secretary" in msg[-1][1]]
    assert summary_prompts and "Overall Project: No Scope Defined" in summary_prompts[0]
    # approving records a project-level blocker that keeps the original name
    assert client.post(f"/api/suggestions/{pend[0]['id']}/approve").status_code == 200
    b = [x for x in client.get("/api/blockers").json() if x["description"] == "Overall Project: No Scope Defined"]
    assert len(b) == 1 and b[0]["feature"] is None and len(client.get("/api/blockers").json()) == n_before + 1


def test_blocker_from_meeting_without_project_is_kept_but_needs_a_project(make_client):
    client, app = make_client(llm_factory=_project_less_blocker_llm())
    m = run_meeting_and_wait(client, app)  # no project
    pend = [s for s in m["suggestions"] if s["kind"] == "blocker"]
    assert len(pend) == 1 and pend[0]["project"] is None
    r = client.post(f"/api/suggestions/{pend[0]['id']}/approve")
    assert r.status_code == 400 and "without a project" in r.json()["error"]["message"]
    still = client.get(f"/api/meetings/{m['id']}").json()["suggestions"][0]
    assert still["status"] == "pending"  # a refused approval changes nothing
    assert client.post(f"/api/suggestions/{pend[0]['id']}/reject").status_code == 200


def test_regenerating_summary_replaces_instead_of_duplicating(make_client):
    client, app = make_client()
    m = run_meeting_and_wait(client, app, project="backend") if client.post("/api/admin/demo-data") else None
    before = (len(m["decisions"]), len(m["action_items"]), len(m["summary"]["key_points"]))
    for _ in range(2):
        assert client.post(f"/api/meetings/{m['id']}/summary").status_code == 200
    after = client.get(f"/api/meetings/{m['id']}").json()
    assert (len(after["decisions"]), len(after["action_items"]), len(after["summary"]["key_points"])) == before


def test_duplicate_items_in_model_summary_are_collapsed():
    from server.services.summaries import coerce_summary
    out = coerce_summary({"key_points": ["Scope is missing", "scope is missing", "Start data model"],
                          "action_items": [{"text": "Define scope"}, {"text": "define scope"}]}, ["pm"])
    assert out["key_points"] == ["Scope is missing", "Start data model"]
    assert [a["text"] for a in out["action_items"]] == ["Define scope"]


def test_failed_regeneration_keeps_the_existing_summary(make_client):
    state = {"broken": False}

    def factory(model, json_mode=False):
        return ScriptedLLM(json_mode, fail_with=httpx.ConnectError("down") if state["broken"] and json_mode else None)

    client, app = make_client(llm_factory=factory)
    m = run_meeting_and_wait(client, app)
    old = m["summary"]["key_points"]
    state["broken"] = True
    assert client.post(f"/api/meetings/{m['id']}/summary").status_code == 503
    assert client.get(f"/api/meetings/{m['id']}").json()["summary"]["key_points"] == old
