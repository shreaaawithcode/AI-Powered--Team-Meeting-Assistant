"""Check the whole system against your REAL local Ollama model.

The automated tests use a fake model, so they cannot tell you how good the real model's answers
are. Run this once on your own computer (server and Ollama running):

    python scripts/verify_real_ollama.py
    python scripts/verify_real_ollama.py --turns 4 --project backend --base http://127.0.0.1:8000

It starts one real meeting, prints every reply with the time it took, and checks the things that
usually go wrong with small local models. It never changes your projects, tasks or blockers; it only
adds one meeting record to Meeting History. AI suggestions stay "pending" and are not approved.
"""
import argparse
import difflib
import sys
import time

import httpx

OK, WARN, FAIL = "PASS", "WARN", "FAIL"
results = []


def check(status, name, detail=""):
    results.append(status)
    print(f"  [{status}] {name}" + (f": {detail}" if detail else ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--project", default=None, help="project whose context the team should use")
    ap.add_argument("--turns", type=int, default=4)
    ap.add_argument("--topic", default="Give a short status update on our work and name the biggest risk.")
    ap.add_argument("--timeout", type=int, default=900, help="seconds to wait for the meeting")
    a = ap.parse_args()
    c = httpx.Client(base_url=a.base.rstrip("/") + "/api", timeout=30)

    print("1. Server and Ollama")
    try:
        h = c.get("/health").json()
    except httpx.HTTPError as e:
        print(f"  [FAIL] cannot reach the server at {a.base}: {e}\n  Start it with: uvicorn server.asgi:app --port 8000")
        return 2
    o = h["ollama"]
    if not o["ok"]:
        check(FAIL, "Ollama is running", o["error"])
        return 2
    check(OK, "Ollama is running")
    if not o["model_installed"]:
        check(FAIL, f"model '{o['model']}' is installed", f"run: ollama pull {o['model']}")
        return 2
    check(OK, f"model '{o['model']}' is installed")

    print(f"\n2. Meeting with {a.turns} replies (the first reply can take a while)")
    body = {"topic": a.topic, "turns": a.turns, "project": a.project}
    r = c.post("/meetings", json=body)
    if r.status_code != 201:
        check(FAIL, "meeting started", r.json().get("error", {}).get("message", r.text))
        return 2
    mid = r.json()["id"]
    started, seen, last = time.time(), -1, time.time()
    replies = []
    while time.time() - started < a.timeout:
        m = c.get(f"/meetings/{mid}", params={"after": seen}).json()
        for msg in m["messages"]:
            seen = msg["seq"]
            if msg["speaker"] == "user":
                continue
            now = time.time()
            print(f"\n  {msg['speaker_name']} ({now - last:.0f}s):\n    " + msg["content"].replace("\n", "\n    "))
            last = now
            replies.append(msg["content"])
        if m["status"] != "running" and m["summary_status"] != "pending":
            break
        time.sleep(2)
    else:
        check(FAIL, "meeting finished in time", f"still running after {a.timeout}s; try a smaller model in Settings")
        return 2

    print("\n3. Checks")
    if m["status"] != "completed":
        check(FAIL, "meeting completed", f"status={m['status']}: {m.get('error')}")
        return 2
    check(OK, f"meeting completed in {time.time() - started:.0f}s with {len(replies)} replies")

    empty = [i for i, t in enumerate(replies, 1) if len(t.strip()) < 15]
    check(FAIL if empty else OK, "every reply has real content", f"too short: reply {empty}" if empty else "")

    dup = [(i, j) for i in range(len(replies)) for j in range(i + 1, len(replies))
           if difflib.SequenceMatcher(None, replies[i], replies[j]).ratio() > 0.85]
    check(WARN if dup else OK, "replies are different from each other",
          "near-identical replies " + ", ".join(f"{i + 1}&{j + 1}" for i, j in dup) if dup else "")

    leaked = [i for i, t in enumerate(replies, 1) if "[PROGRESS]" in t or "[BLOCKER]" in t]
    check(WARN if leaked else OK, "internal tag lines are hidden from replies", f"visible in reply {leaked}" if leaked else "")

    s = m.get("summary")
    if not s:
        check(FAIL, "summary was written", f"summary_status={m['summary_status']}")
    elif s["generation"] != "llm":
        check(WARN, "model produced a readable summary",
              "the model's JSON could not be parsed, so a basic transcript summary was used. A larger model usually fixes this")
    else:
        check(OK, "model produced a readable summary", f"{len(s['key_points'])} key points, {len(m['decisions'])} decisions, {len(m['action_items'])} action items")
        if not s["objective"].strip():
            check(WARN, "summary has an objective")

    pend = [x for x in m["suggestions"] if x["status"] == "pending"]
    print(f"  [info] {len(pend)} progress/blocker suggestion(s) and {len(m['action_items'])} action item(s) are waiting for your approval in the web app.")
    print(f"\nOpen the full record: {a.base}/history/{mid}")
    bad, warn = results.count(FAIL), results.count(WARN)
    print(f"\nResult: {results.count(OK)} passed, {warn} warning(s), {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
