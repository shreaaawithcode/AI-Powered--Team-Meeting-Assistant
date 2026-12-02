"""Sequential meeting engine: agents take turns in a fixed rotation."""
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Tuple

from agents import Agent
from config import AGENT_ORDER, DEFAULT_TURNS


def speaking_order(selected: Optional[Sequence[str]], turns: int) -> List[str]:
    """Return the list of agent keys that will speak, in order (CLI behaviour).

    No mentions  -> fixed rotation (pm, backend, frontend, mobile) for `turns` turns.
    With mentions -> only those agents, each speaking once, in rotation order.
    """
    if not selected:
        return [AGENT_ORDER[i % len(AGENT_ORDER)] for i in range(turns)]
    chosen = [k for k in AGENT_ORDER if k in set(selected)]
    return chosen


def rotation_order(selected: Optional[Sequence[str]], turns: int) -> List[str]:
    """Web behaviour: rotate through the selected agents (all four by default) for `turns` turns."""
    pool = [k for k in AGENT_ORDER if not selected or k in set(selected)]
    if not pool:
        pool = list(AGENT_ORDER)
    return [pool[i % len(pool)] for i in range(turns)]


def run_meeting(
    question: str,
    agents: Dict[str, Agent],
    history: List[Tuple[str, str]],
    selected: Optional[Sequence[str]] = None,
    turns: int = DEFAULT_TURNS,
    order: Optional[Sequence[str]] = None,
    should_stop: Optional[Callable[[], bool]] = None,
) -> Iterator[Tuple[str, str]]:
    """Yield (agent_key, reply) one at a time so callers can show/save them as they arrive.

    `history` is mutated: the user question and every reply are appended.
    `order` overrides the speaking order (used by the web app).
    `should_stop` is polled before every turn so a running meeting can be stopped safely
    between agents (a reply that is already being generated is allowed to finish).
    """
    history.append(("user", question))
    for key in (order if order is not None else speaking_order(selected, turns)):
        if should_stop is not None and should_stop():
            return
        reply = agents[key].respond(history)
        history.append((key, reply))
        yield key, reply
