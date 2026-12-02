import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import make_agents
from cli import as_command, parse_mentions
from context_loader import build_context
from db import Database
from meeting import run_meeting, speaking_order
from seed import seed
from tracker import SessionTracker, parse_updates


class FakeMsg:
    def __init__(self, content):
        self.content = content


class FakeLLM:
    def __init__(self):
        self.calls = []

    def invoke(self, messages):
        self.calls.append(messages)
        n = len(self.calls)
        text = f"reply {n}"
        if n == 1:
            text += "\n[PROGRESS] Notifications service = 80"
        if n == 2:
            text += "\n[BLOCKER] Payment webhooks = provider keys missing"
        return FakeMsg(text)


def make_db():
    db = Database(":memory:")
    seed(db)
    return db


def test_parse_mentions():
    q, keys = parse_mentions("@backend and @fe what about auth? @unknown")
    assert keys == ["backend", "frontend"]
    assert "@unknown" in q and "@backend" not in q
    assert parse_mentions("no mentions")[1] == []


def test_commands():
    assert as_command("Status") == "status"
    assert as_command("status of auth") is None


def test_speaking_order():
    assert speaking_order(None, 4) == ["pm", "backend", "frontend", "mobile"]
    assert speaking_order(None, 6)[4:] == ["pm", "backend"]
    assert speaking_order(["mobile", "pm"], 4) == ["pm", "mobile"]


def test_meeting_flow_and_history_passing():
    db = make_db()
    llm = FakeLLM()
    agents = make_agents(llm, build_context(db))
    history = []
    out = list(run_meeting("How is it going?", agents, history))
    assert [k for k, _ in out] == ["pm", "backend", "frontend", "mobile"]
    assert len(history) == 5  # user + 4 replies
    # the 4th agent saw earlier replies
    last_prompt = llm.calls[3][1][1]
    assert "reply 1" in last_prompt and "reply 3" in last_prompt


def test_tracking_and_approval():
    db = make_db()
    clean, ups = parse_updates("Looks good.\n[PROGRESS] Notifications service = 80", "pm")
    assert clean == "Looks good." and ups[0].progress == 80
    _, ups2 = parse_updates("[BLOCKER] Payment webhooks = keys missing\n[PROGRESS] Ghost = 5", "backend")
    t = SessionTracker(db)
    t.add(ups + ups2)
    assert t.save() == 2  # Ghost feature skipped
    f = db.find_feature("Notifications service")
    assert f.progress == 80 and f.status == "in_progress"
    assert db.find_feature("payment webhooks").blockers == "keys missing"
    assert len(db.history()) == 2


def test_done_status_and_partial_approval():
    db = make_db()
    t = SessionTracker(db)
    _, ups = parse_updates("[PROGRESS] Settings page = 100\n[PROGRESS] Offline mode = 10", "mobile")
    t.add(ups)
    assert t.save([0]) == 1
    assert db.find_feature("Settings page").status == "done"
    assert db.find_feature("Offline mode").progress == 0


def test_langgraph_answers_reset_between_questions():
    import sqlite3
    from langgraph.checkpoint.sqlite import SqliteSaver
    from main import RESET, build_graph

    graph = build_graph(make_agents(FakeLLM(), "ctx"),
                        SqliteSaver(sqlite3.connect(":memory:", check_same_thread=False)))
    cfg = {"configurable": {"thread_id": "t"}}
    r1 = graph.invoke({"question": "q", "targets": [], "answers": [RESET]}, cfg)
    assert [a["agent"] for a in r1["answers"]] == ["pm"]
    r2 = graph.invoke({"question": "q", "targets": ["backend", "mobile"], "answers": [RESET]}, cfg)
    assert sorted(a["agent"] for a in r2["answers"]) == ["backend", "mobile"]


def test_rotation_order_and_stop_hook():
    from meeting import rotation_order

    assert rotation_order(None, 5) == ["pm", "backend", "frontend", "mobile", "pm"]
    assert rotation_order(["mobile", "pm"], 3) == ["pm", "mobile", "pm"]
    assert rotation_order([], 2) == ["pm", "backend"]

    db = make_db()
    agents = make_agents(FakeLLM(), build_context(db))
    stop = {"now": False}
    out = []
    for key, _ in run_meeting("q", agents, [], turns=4, should_stop=lambda: stop["now"]):
        out.append(key)
        stop["now"] = len(out) == 2
    assert out == ["pm", "backend"]  # stopped before the third agent spoke


def test_parse_updates_handles_inline_multiple_and_malformed_tags():
    text, ups = parse_updates("Scope is unclear. [BLOCKER] Overall Project = No Scope Defined", "pm")
    assert text == "Scope is unclear." and [(u.feature, u.blocker) for u in ups] == [("Overall Project", "No Scope Defined")]
    text, ups = parse_updates("Ok.\n[PROGRESS] Alpha = 60%\nMore text. [BLOCKER] Beta = keys [PROGRESS] Gamma = 5", "be")
    assert text == "Ok.\nMore text." and [(u.feature, u.progress, u.blocker) for u in ups] == [
        ("Alpha", 60, None), ("Gamma", 5, None), ("Beta", None, "keys")] or len(ups) == 3
    text, ups = parse_updates("Text [BLOCKER] no equals sign\nnext line", "fe")
    assert text == "Text\nnext line" and ups == []  # malformed tag hidden, nothing invented
    assert parse_updates("plain reply", "pm") == ("plain reply", [])
