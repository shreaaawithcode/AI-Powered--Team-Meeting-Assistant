"""Recommended entry point: sequential, conversational team meeting.

Usage:  python main_realtime.py [--turns 4]
"""
import argparse

from agents import build_llm, make_agents
from cli import HELP, as_command, format_reply, parse_mentions
from config import DB_PATH, DEFAULT_TURNS
from context_loader import build_context
from db import Database
from meeting import run_meeting
from seed import seed
from tracker import SessionTracker, parse_updates


def approve_and_save(tracker: SessionTracker) -> None:
    if not tracker.pending:
        return
    print("\nProgress/blockers mentioned in this meeting:")
    lines = tracker.describe()
    for i, line in enumerate(lines, 1):
        print(f"  {i}. {line}")
    answer = input("Save to database? [y]es all / [n]o / numbers like 1,3: ").strip().lower()
    if answer in ("y", "yes", ""):
        print(f"Saved {tracker.save()} update(s).")
    elif answer in ("n", "no"):
        print("Discarded.")
    else:
        try:
            picks = [int(x) - 1 for x in answer.split(",") if x.strip()]
            print(f"Saved {tracker.save(picks)} update(s).")
        except ValueError:
            print("Didn't understand; nothing saved.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--turns", type=int, default=DEFAULT_TURNS)
    args = ap.parse_args()

    db = Database(DB_PATH)
    if not db.list_projects():
        seed(db)  # first run: sample data so the demo works out of the box
    context = build_context(db)
    agents = make_agents(build_llm(), context)
    tracker = SessionTracker(db)
    history = []

    print("Team meeting assistant. Type 'help' for commands, 'exit' to finish.")
    try:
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

            question, mentioned = parse_mentions(text)
            if not question:
                question = text
            for key, reply in run_meeting(question, agents, history, mentioned, args.turns):
                clean, updates = parse_updates(reply, key)
                tracker.add(updates)
                print(format_reply(key, clean))
    finally:
        approve_and_save(tracker)
        db.close()


if __name__ == "__main__":
    main()
