"""Real-process restart test: run the actual server with uvicorn, kill it with SIGKILL in the
middle of a meeting, start it again on the same database and check what survived."""
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="uses POSIX SIGKILL")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start(port, db, ollama_url):
    env = dict(os.environ, MEETING_DB_PATH=str(db), CHECKPOINT_DB_PATH=str(db) + ".ck",
               OLLAMA_BASE_URL=ollama_url, OLLAMA_MODEL="gemma3:4b", LOG_LEVEL="WARNING")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.asgi:app", "--port", str(port),
                             "--log-level", "warning"], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}/api"
    for _ in range(100):
        try:
            if httpx.get(base + "/health", timeout=1).status_code == 200:
                return proc, httpx.Client(base_url=base, timeout=20)
        except httpx.HTTPError:
            time.sleep(0.1)
    proc.kill()
    raise RuntimeError("server did not start")


def test_sigkill_mid_meeting_then_restart(tmp_path, fake_ollama):
    db = tmp_path / "restart.db"
    port = _free_port()
    proc, c = _start(port, db, fake_ollama.url)
    try:
        c.post("/admin/demo-data")
        task = c.post("/tasks", json={"project": "backend", "title": "Survives restart", "priority": "high"}).json()
        blocker = c.post("/blockers", json={"project": "backend", "description": "Survives restart too"}).json()

        fake_ollama.delay = 1.0  # slow model so we can kill the server between replies
        mid = c.post("/meetings", json={"topic": "Meeting that gets killed", "project": "backend", "turns": 6}).json()["id"]
        for _ in range(100):
            if c.get(f"/meetings/{mid}").json()["message_count"] >= 3:  # question + 2 replies
                break
            time.sleep(0.2)
        proc.send_signal(signal.SIGKILL)
        proc.wait(10)
    finally:
        if proc.poll() is None:
            proc.kill()
        c.close()

    fake_ollama.delay = 0.0
    proc2, c2 = _start(port, db, fake_ollama.url)
    try:
        m = c2.get(f"/meetings/{mid}").json()
        assert m["status"] == "failed"
        assert "restarted" in m["error"]
        assert m["message_count"] >= 3, "replies written before the crash must be kept"
        assert m["messages"][0]["speaker"] == "user"
        # nothing else was lost or duplicated
        assert c2.get(f"/tasks/{task['id']}").json()["title"] == "Survives restart"
        assert any(b["id"] == blocker["id"] for b in c2.get("/blockers").json())
        assert {p["name"] for p in c2.get("/projects").json()} == {"app", "backend", "web"}
        # the crashed meeting does not block new ones
        new = c2.post("/meetings", json={"topic": "A fresh meeting after restart", "turns": 2})
        assert new.status_code == 201, new.text
        for _ in range(100):
            if c2.get(f"/meetings/{new.json()['id']}").json()["status"] != "running":
                break
            time.sleep(0.2)
        assert c2.get(f"/meetings/{new.json()['id']}").json()["status"] == "completed"
    finally:
        proc2.kill()
        proc2.wait(10)
        c2.close()
