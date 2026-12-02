"""A tiny Ollama-compatible HTTP server for tests.

It speaks just enough of Ollama's REST API (`GET /api/tags`, streaming `POST /api/chat`) for the
real `langchain_ollama.ChatOllama` client to talk to it. The replies are canned test fixtures: this
exists only so the *integration path* (LangChain -> HTTP -> Ollama client) can be tested without a
GPU/model. The application itself never fabricates answers.
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import List

INSTALLED = ["gemma3:4b", "gemma3:1b"]

SUMMARY_JSON = {
    "objective": "Review notification service progress",
    "key_points": ["Notifications service is at 55%", "Payment keys still missing"],
    "contributions": {"pm": "Asked for status.", "backend": "Reported queue work.",
                      "frontend": "Waiting on API.", "mobile": "Needs push format."},
    "decisions": ["Use retry logic for notification workers"],
    "unresolved": ["Who owns the payment provider contact?"],
    "blockers": ["Waiting on payment provider sandbox keys"],
    "next_steps": ["Chase provider for keys"],
    "action_items": [{"text": "Add retry logic to notification workers", "role": "backend"},
                     {"text": "Confirm push payload format", "role": "mobile"}],
}

REPLIES = {
    "Project Manager": "Let's review where we stand and who owns the next step.",
    "Backend Engineer": "The notifications queue work continues.\n[PROGRESS] Notifications service = 70",
    "Frontend (web) Engineer": "I depend on the backend API shape before changing the UI.",
    "Mobile Engineer": "I need the push payload format confirmed.",
}


class _Handler(BaseHTTPRequestHandler):
    server_version = "FakeOllama/1.0"

    def log_message(self, *args):  # keep test output quiet
        pass

    def _json(self, code: int, payload: dict):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/tags"):
            self._json(200, {"models": [{"name": n} for n in INSTALLED]})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        req = json.loads(self.rfile.read(length) or b"{}")
        if not self.path.startswith("/api/chat"):
            return self._json(404, {"error": "not found"})
        self.server.requests.append(req)
        model = req.get("model", "")
        if model not in INSTALLED:
            return self._json(404, {"error": f"model '{model}' not found"})
        time.sleep(self.server.delay)
        text = self._answer(req)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        now = "2026-01-01T00:00:00Z"
        mid = len(text) // 2
        for chunk in (text[:mid], text[mid:]):
            self.wfile.write((json.dumps({"model": model, "created_at": now, "done": False,
                                          "message": {"role": "assistant", "content": chunk}}) + "\n").encode())
        self.wfile.write((json.dumps({"model": model, "created_at": now, "done": True, "done_reason": "stop",
                                      "message": {"role": "assistant", "content": ""},
                                      "total_duration": 1, "eval_count": 1}) + "\n").encode())

    def _answer(self, req: dict) -> str:
        prompt = "\n".join(m.get("content", "") for m in req.get("messages", []))
        if req.get("format") == "json":
            if "project analyst" in prompt:
                return json.dumps({"priorities": [{"title": "Unblock payments", "reason": "overdue",
                                                   "task_ids": [1, 9999]}], "dependencies": []})
            return json.dumps(SUMMARY_JSON)
        for title, reply in REPLIES.items():
            if f"speak as the {title}" in prompt or f"speak as {title}" in prompt:
                return reply
        return "OK."


class FakeOllama(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.requests: List[dict] = []
        self.delay = 0.0
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"
