"""Structured meeting summaries generated from the real transcript by the local LLM."""
import json
import logging
import re
from typing import Any, Dict, List, Optional

from agents import AGENT_SPECS
from db import Database
from server.errors import BadRequest, Conflict, NotFound
from server.services.common import jloads, one, rows

log = logging.getLogger("meeting.summary")

AGENT_KEYS = list(AGENT_SPECS)
MAX_ITEMS = 8
MAX_TEXT = 300

PROMPT = """\
You are the secretary of a software team meeting. Read the transcript below and return ONLY a \
JSON object with exactly these keys:
{{
  "objective": "one sentence: what the meeting was about",
  "key_points": ["main discussion points"],
  "contributions": {{"pm": "one sentence", "backend": "one sentence", "frontend": "one sentence", "mobile": "one sentence"}},
  "decisions": ["only decisions that were explicitly made"],
  "unresolved": ["open questions nobody answered"],
  "blockers": ["obstacles that were mentioned"],
  "next_steps": ["suggested next steps"],
  "action_items": [{{"text": "task", "role": "pm | backend | frontend | mobile | null"}}]
}}
"key_points" and "contributions" must summarise what the speakers actually said; do not leave them empty \
when the agents gave answers.
Rules: use ONLY information from the transcript. Use [] (or omit the agent from "contributions") \
when something was not discussed. Never invent facts, names, numbers or dates.

Meeting topic: {topic}

Transcript:
{transcript}
"""


def _clean_list(value: Any) -> List[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out: List[str] = []
    for item in value:
        if isinstance(item, dict):  # model sometimes wraps strings
            item = item.get("text") or next(iter(item.values()), "")
        text = str(item).strip()[:MAX_TEXT]
        if text and text.lower() not in {o.lower() for o in out}:  # small models repeat items
            out.append(text)
    return out[:MAX_ITEMS]


def parse_json_object(raw: str) -> Optional[Dict[str, Any]]:
    """Extract a JSON object from model output (tolerates code fences and chatter)."""
    if not raw:
        return None
    text = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def coerce_summary(data: Dict[str, Any], spoken: List[str]) -> Dict[str, Any]:
    contributions = {}
    raw_contrib = data.get("contributions")
    if isinstance(raw_contrib, dict):
        for key in spoken:
            text = str(raw_contrib.get(key, "")).strip()
            if text:
                contributions[key] = text[:MAX_TEXT * 2]
    actions = []
    raw_actions = data.get("action_items")
    for item in raw_actions if isinstance(raw_actions, list) else []:
        if isinstance(item, str):
            item = {"text": item}
        if not isinstance(item, dict):
            continue
        text = str(item.get("text", "")).strip()
        role = str(item.get("role") or "").strip().lower()
        if text and text[:MAX_TEXT].lower() not in {a["text"].lower() for a in actions}:
            actions.append({"text": text[:MAX_TEXT], "role": role if role in AGENT_KEYS else None})
    return {
        "objective": str(data.get("objective", "")).strip()[:MAX_TEXT * 2],
        "key_points": _clean_list(data.get("key_points")),
        "contributions": contributions,
        "decisions": _clean_list(data.get("decisions")),
        "unresolved": _clean_list(data.get("unresolved")),
        "blockers": _clean_list(data.get("blockers")),
        "next_steps": _clean_list(data.get("next_steps")),
        "action_items": actions[:MAX_ITEMS],
    }


def is_hollow(summary: Dict[str, Any]) -> bool:
    """True when the model returned valid JSON but recorded nothing useful from the discussion."""
    return not (summary["key_points"] or summary["contributions"] or summary["next_steps"]
                or summary["decisions"] or summary["action_items"])


def _sentences(text: str, n: int) -> str:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(parts[:n])[:MAX_TEXT * 2]


def fallback_summary(topic: str, messages: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Deterministic summary built only from the transcript (used when the model's JSON is unusable)."""
    agent_msgs = [m for m in messages if m["speaker"] != "user"]
    contributions: Dict[str, str] = {}
    unresolved: List[str] = []
    for m in agent_msgs:
        contributions.setdefault(m["speaker"], _sentences(m["content"], 2))
        for q in re.findall(r"[^.!?\n]*\?", m["content"]):
            q = q.strip()
            if q:
                unresolved.append(q[:MAX_TEXT])
    return {
        "objective": topic[:MAX_TEXT * 2],
        "key_points": [_sentences(m["content"], 1) for m in agent_msgs][:MAX_ITEMS],
        "contributions": contributions,
        "decisions": [],
        "unresolved": unresolved[:MAX_ITEMS],
        "blockers": [],
        "next_steps": [],
        "action_items": [],
    }


def _transcript(messages: List[Dict[str, Any]]) -> str:
    lines = []
    for m in messages:
        who = "User" if m["speaker"] == "user" else AGENT_SPECS[m["speaker"]].short_title
        lines.append(f"{who}: {m['content']}")
    return "\n".join(lines)


def generate_summary(db: Database, meeting_id: int, llm, model: Optional[str]) -> Dict[str, Any]:
    """Create (or replace) the summary for a meeting. `llm` should be a JSON-mode chat model.

    Raises Conflict if the existing summary's decisions/action items were already reviewed.
    """
    meeting = one(db, "SELECT * FROM meetings WHERE id = ?", (meeting_id,))
    if meeting is None:
        raise NotFound(f"Meeting {meeting_id} not found")
    messages = rows(db.conn.execute(
        "SELECT speaker, content FROM meeting_messages WHERE meeting_id = ? ORDER BY seq", (meeting_id,)))
    spoken = [k for k in AGENT_KEYS if any(m["speaker"] == k for m in messages)]
    if not spoken:
        raise BadRequest("This meeting has no agent messages to summarise")
    reviewed = one(db, "SELECT 1 AS x FROM decisions WHERE meeting_id=? AND status!='proposed' "
                       "UNION SELECT 1 FROM action_items WHERE meeting_id=? AND status!='suggested'",
                   (meeting_id, meeting_id))
    if reviewed:
        raise Conflict("Some decisions/action items from this meeting were already approved or rejected, "
                       "so the summary cannot be regenerated.")

    flagged = rows(db.conn.execute(
        "SELECT feature, value, source FROM suggestions WHERE meeting_id = ? AND kind = 'blocker' ORDER BY id",
        (meeting_id,)))
    transcript = _transcript(messages)
    if flagged:  # blocker tags are hidden from the replies, so give the summary the information back
        transcript += "\n\nBlockers flagged by the team during the meeting:\n" + "\n".join(
            f"- {f['feature']}: {f['value']}" for f in flagged)
    prompt = PROMPT.format(topic=meeting["topic"], transcript=transcript)
    summary: Optional[Dict[str, Any]] = None
    for attempt in (1, 2):
        result = llm.invoke([("human", prompt)])
        data = parse_json_object(getattr(result, "content", str(result)))
        candidate = coerce_summary(data, spoken) if data is not None else None
        if candidate is not None and not is_hollow(candidate):
            summary = candidate
            break
        log.warning("Summary attempt %s for meeting %s was unusable or empty", attempt, meeting_id)

    if summary is None:
        summary, generation = fallback_summary(meeting["topic"], messages), "fallback"
    else:
        generation = "llm"
        if not summary["objective"]:
            summary["objective"] = meeting["topic"][:MAX_TEXT * 2]

    now = db.now()
    with db.conn:
        db.conn.execute("DELETE FROM meeting_summaries WHERE meeting_id = ?", (meeting_id,))
        db.conn.execute("DELETE FROM decisions WHERE meeting_id = ?", (meeting_id,))
        db.conn.execute("DELETE FROM action_items WHERE meeting_id = ?", (meeting_id,))
        db.conn.execute(
            "INSERT INTO meeting_summaries(meeting_id, objective, key_points, contributions, unresolved, "
            "blockers, next_steps, generation, model, generated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (meeting_id, summary["objective"], json.dumps(summary["key_points"]),
             json.dumps(summary["contributions"]), json.dumps(summary["unresolved"]),
             json.dumps(summary["blockers"]), json.dumps(summary["next_steps"]), generation, model, now))
        for text in summary["decisions"]:
            db.conn.execute("INSERT INTO decisions(meeting_id, text, status, created_at) VALUES (?,?,?,?)",
                            (meeting_id, text, "proposed", now))
        for item in summary["action_items"]:
            db.conn.execute(
                "INSERT INTO action_items(meeting_id, text, role, status, created_at) VALUES (?,?,?,?,?)",
                (meeting_id, item["text"], item["role"], "suggested", now))
        db.conn.execute("UPDATE meetings SET summary_status = 'ready' WHERE id = ?", (meeting_id,))
    return get_summary(db, meeting_id)


def get_summary(db: Database, meeting_id: int) -> Optional[Dict[str, Any]]:
    row = one(db, "SELECT * FROM meeting_summaries WHERE meeting_id = ?", (meeting_id,))
    if row is None:
        return None
    return {
        "objective": row["objective"],
        "key_points": jloads(row["key_points"], []),
        "contributions": jloads(row["contributions"], {}),
        "unresolved": jloads(row["unresolved"], []),
        "blockers": jloads(row["blockers"], []),
        "next_steps": jloads(row["next_steps"], []),
        "generation": row["generation"],
        "model": row["model"],
        "generated_at": row["generated_at"],
    }
