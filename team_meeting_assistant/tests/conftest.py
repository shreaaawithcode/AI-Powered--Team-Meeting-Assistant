"""Shared test fixtures.

A fake Ollama HTTP server is started before the project's modules are imported so that
`config.OLLAMA_BASE_URL` points at it. Tests never need a real Ollama or model.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from fake_ollama import SUMMARY_JSON, FakeOllama  # noqa: E402

_FAKE = FakeOllama()
_TMP = tempfile.mkdtemp(prefix="meeting-tests-")
os.environ["OLLAMA_BASE_URL"] = _FAKE.url
os.environ["OLLAMA_MODEL"] = "gemma3:4b"
os.environ["MEETING_DB_PATH"] = str(Path(_TMP) / "never-used.db")
os.environ["CHECKPOINT_DB_PATH"] = str(Path(_TMP) / "never-used-checkpoints.db")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from server.main import create_app  # noqa: E402


class FakeMsg:
    def __init__(self, content):
        self.content = content


class ScriptedLLM:
    """Stands in for the chat model. Agent replies are scripted; JSON mode returns a summary."""

    def __init__(self, json_mode=False, delay=0.0, bad_json=False, fail_with=None, log=None, hollow_first=0, inline_tags=False):
        self.json_mode, self.delay, self.bad_json, self.fail_with = json_mode, delay, bad_json, fail_with
        self.inline_tags = inline_tags  # put the tag at the end of the sentence, like gemma3:4b does
        self.hollow_left = hollow_first  # number of summary calls that return valid but empty JSON
        self.log = log if log is not None else []

    def invoke(self, messages):
        import time
        time.sleep(self.delay)
        if self.fail_with:
            raise self.fail_with
        self.log.append(messages)
        if self.json_mode:
            prompt = messages[-1][1]
            if "project analyst" in prompt:
                return FakeMsg(json.dumps({
                    "priorities": [{"title": "Unblock payments", "reason": "overdue", "task_ids": [1, 9999]}],
                    "dependencies": [{"task_id": 1, "depends_on_task_id": 9999, "reason": "bogus"},
                                     {"task_id": 1, "depends_on_task_id": 2, "reason": "needs keys"}]}))
            if self.hollow_left > 0:
                self.hollow_left -= 1
                return FakeMsg(json.dumps({"objective": "Status update", "key_points": [], "contributions": {},
                                           "decisions": [], "unresolved": [], "blockers": [], "next_steps": [],
                                           "action_items": []}))
            return FakeMsg("not json at all" if self.bad_json else json.dumps(SUMMARY_JSON))
        n = len(self.log)
        text = f"reply {n} from agent"
        if self.inline_tags:
            return FakeMsg(text + ". [BLOCKER] Payment webhooks = keys missing")
        if n == 1:
            text += "\n[PROGRESS] Notifications service = 80"
        if n == 2:
            text += "\n[BLOCKER] Payment webhooks = provider keys missing\n[PROGRESS] Ghost feature = 5"
        return FakeMsg(text)


PROBE_OK = lambda: {"ok": True, "models": ["gemma3:4b", "gemma3:1b"], "error": None, "base_url": "x"}  # noqa: E731


@pytest.fixture
def fake_ollama():
    _FAKE.requests.clear()
    _FAKE.delay = 0.0
    yield _FAKE
    _FAKE.delay = 0.0


@pytest.fixture
def make_client(tmp_path):
    """Factory: make_client(llm_factory=..., probe=...) -> (TestClient, app)."""
    def _make(llm_factory=None, probe=PROBE_OK):
        app = create_app(
            db_path=tmp_path / "test.db",
            llm_factory=llm_factory or (lambda model, json_mode=False: ScriptedLLM(json_mode=json_mode)),
            ollama_probe=probe,
            frontend_dist=tmp_path / "no-dist",
        )
        return TestClient(app), app
    return _make


@pytest.fixture
def client(make_client):
    c, _ = make_client()
    return c


@pytest.fixture
def seeded(client):
    """Client with demo data loaded (3 projects, 7 features, 7 tasks, 1 blocker)."""
    assert client.post("/api/admin/demo-data").status_code == 200
    return client


def run_meeting_and_wait(client, app, **body):
    body.setdefault("topic", "How is the notifications service going?")
    resp = client.post("/api/meetings", json=body)
    assert resp.status_code == 201, resp.text
    mid = resp.json()["id"]
    app.state.meetings.join(mid, 30)
    return client.get(f"/api/meetings/{mid}").json()
