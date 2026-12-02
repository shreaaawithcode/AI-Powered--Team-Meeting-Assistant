"""End-to-end through the REAL LangChain/Ollama client against a fake Ollama HTTP server."""
from fastapi.testclient import TestClient

from server.main import create_app
from conftest import run_meeting_and_wait


def test_meeting_through_real_langchain_client(tmp_path, fake_ollama):
    app = create_app(db_path=tmp_path / "e2e.db", frontend_dist=tmp_path / "x")  # default factory + probe
    client = TestClient(app)
    client.post("/api/admin/demo-data")
    assert client.get("/api/health").json()["ollama"]["ok"] is True
    m = run_meeting_and_wait(client, app, project="backend", topic="How is the notifications service?")
    assert m["status"] == "completed", m["error"]
    assert m["messages"][1]["content"].startswith("Let's review where we stand")
    assert m["messages"][2]["content"] == "The notifications queue work continues."
    assert m["summary"]["generation"] == "llm" and len(m["action_items"]) == 2
    progress = [s for s in m["suggestions"] if s["kind"] == "progress"]
    assert progress and progress[0]["value"] == "70"
    chats = fake_ollama.requests
    assert any(r.get("format") == "json" for r in chats)  # summary requested JSON mode
    assert all(r["model"] == "gemma3:4b" for r in chats)
    # system prompt reached the model with strict rules and live project context
    first_system = chats[0]["messages"][0]["content"]
    assert "STRICT RULES" in first_system and "Notifications service" in first_system


def test_settings_reject_model_missing_from_real_ollama(tmp_path, fake_ollama):
    """Uses the real probe (HTTP GET /api/tags on the fake server)."""
    client = TestClient(create_app(db_path=tmp_path / "e2e2.db", frontend_dist=tmp_path / "x"))
    r = client.put("/api/settings", json={"model": "ghost:1b"})
    assert r.status_code == 400 and "ollama pull ghost:1b" in r.json()["error"]["message"]
    assert client.put("/api/settings", json={"model": "gemma3:1b"}).json()["model_installed"] is True


def test_real_probe_reports_unreachable_server():
    from server.services.settings import probe_ollama
    res = probe_ollama("http://127.0.0.1:9", timeout=1)
    assert res["ok"] is False and "Cannot reach Ollama" in res["error"]
