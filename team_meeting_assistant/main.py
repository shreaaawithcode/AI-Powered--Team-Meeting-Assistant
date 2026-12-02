"""Older LangGraph flow: tagged agents answer the question independently.

- Untagged question -> PM answers.
- @tagged question  -> each tagged agent answers in parallel, without seeing the others.
- Conversation state is checkpointed to SQLite so a thread can be resumed.

Usage:  python main.py [--thread default]
"""
import argparse
import sqlite3
from typing import Annotated, Dict, List, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from agents import Agent, build_llm, make_agents
from cli import HELP, as_command, format_reply, parse_mentions
from config import BASE_DIR, DB_PATH
from context_loader import build_context
from db import Database
from seed import seed

CHECKPOINT_DB = BASE_DIR / "data" / "checkpoints.db"


RESET = {"reset": True}


def merge_answers(old: List[dict], new: List[dict]) -> List[dict]:
    """Append parallel agent answers; a leading RESET marker starts a fresh question."""
    if new and new[0].get("reset"):
        return new[1:]
    return (old or []) + new


class State(TypedDict):
    question: str
    targets: List[str]
    answers: Annotated[List[dict], merge_answers]


def build_graph(agents: Dict[str, Agent], checkpointer):
    def route(state: State) -> List[str]:
        return state["targets"] or ["pm"]

    def make_node(key: str):
        def node(state: State) -> dict:
            reply = agents[key].respond([("user", state["question"])])
            return {"answers": [{"agent": key, "text": reply}]}
        return node

    g = StateGraph(State)
    for key in agents:
        g.add_node(key, make_node(key))
    g.add_conditional_edges(START, route, list(agents))
    for key in agents:
        g.add_edge(key, END)
    return g.compile(checkpointer=checkpointer)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--thread", default="default")
    args = ap.parse_args()

    db = Database(DB_PATH)
    if not db.list_projects():
        seed(db)
    agents = make_agents(build_llm(), build_context(db))

    CHECKPOINT_DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(CHECKPOINT_DB), check_same_thread=False)
    graph = build_graph(agents, SqliteSaver(conn))
    config = {"configurable": {"thread_id": args.thread}}

    print("LangGraph Q&A. Untagged questions go to the PM. Type 'help' or 'exit'.")
    while True:
        try:
            text = input("\nYou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        cmd = as_command(text)
        if cmd in ("exit", "quit"):
            break
        if cmd == "help":
            print(HELP)
            continue
        if cmd == "status":
            print(db.status_text())
            continue
        if cmd == "history":
            for h in db.history():
                print(f"{h.ts} [{h.project}] {h.feature}: {h.progress}% ({h.status}) - {h.note}")
            continue
        question, targets = parse_mentions(text)
        result = graph.invoke(
            {"question": question or text, "targets": targets, "answers": [RESET]}, config
        )
        for a in result["answers"]:
            print(format_reply(a["agent"], a["text"]))
    conn.close()
    db.close()


if __name__ == "__main__":
    main()
