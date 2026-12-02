"""Meeting orchestration (background thread), persistence and the approval workflow.

A meeting runs in a background thread so the HTTP request returns immediately. Every agent
message is written to SQLite as soon as it is produced; the frontend polls for new messages.
The existing `meeting.run_meeting` generator and `agents.py` personas do the real work.
"""
import json
import logging
import threading
from typing import Any, Callable, Dict, List, Optional

import config
from agents import AGENT_SPECS, make_agents
from cli import parse_mentions
from db import Database
from meeting import rotation_order, run_meeting
from models import ProgressUpdate
from server.errors import BadRequest, Conflict, NotFound, Unavailable
from server.schemas import ActionItemApprove, BlockerCreate, MeetingCreate, TaskCreate
from server.services import blockers as blocker_service
from server.services import settings as settings_service
from server.services import summaries, tasks as task_service
from server.services.common import jloads, log_update, one, require_project, rows
from server.services.context import build_meeting_context
from tracker import parse_updates

log = logging.getLogger("meeting.run")

LLMFactory = Callable[..., Any]  # (model, json_mode=False) -> chat model
Probe = Callable[[], Dict[str, Any]]


def explain_llm_error(exc: Exception, model: str) -> str:
    """Turn low-level exceptions into a message a user can act on."""
    name, text = type(exc).__name__, str(exc)
    if name in ("ConnectError", "ConnectTimeout") or "refused" in text.lower() or "ConnectionError" in name:
        return (f"Cannot reach Ollama at {config.OLLAMA_BASE_URL}. "
                f"Start it with `ollama serve` and try again.")
    if name == "ResponseError" and getattr(exc, "status_code", None) == 404:
        return f"Model '{model}' was not found in Ollama. Install it with `ollama pull {model}`."
    if "Timeout" in name:
        return (f"Ollama did not answer within {int(config.OLLAMA_TIMEOUT)} seconds. The model may be too "
                f"large for this computer - choose a smaller model in Settings.")
    return f"{name}: {text}"[:500]


class MeetingManager:
    def __init__(self, db_path, llm_factory: LLMFactory, probe: Probe):
        self.db_path = db_path
        self.llm_factory = llm_factory
        self.probe = probe
        self._lock = threading.Lock()
        self._stops: Dict[int, threading.Event] = {}
        self._threads: Dict[int, threading.Thread] = {}

    # ------------------------------------------------------------ lifecycle
    def mark_interrupted(self) -> int:
        """On startup: meetings left 'running' by a previous process can never finish."""
        db = Database(self.db_path, check_same_thread=False)
        try:
            with db.conn:
                cur = db.conn.execute(
                    "UPDATE meetings SET status='failed', ended_at=?, "
                    "error='The server was restarted while this meeting was running.' "
                    "WHERE status='running'", (db.now(),))
                db.conn.execute("UPDATE meetings SET summary_status='failed' WHERE summary_status='pending'")
            return cur.rowcount
        finally:
            db.close()

    def is_running(self, meeting_id: Optional[int] = None) -> bool:
        with self._lock:
            return any(t.is_alive() and (meeting_id is None or mid == meeting_id)
                       for mid, t in self._threads.items())

    def join(self, meeting_id: int, timeout: float = 30) -> None:
        t = self._threads.get(meeting_id)
        if t:
            t.join(timeout)

    def start(self, db: Database, req: MeetingCreate) -> Dict[str, Any]:
        if req.project:
            require_project(db, req.project)
        model = settings_service.current_model(db)
        status = self.probe()
        if not status["ok"]:
            raise Unavailable(status["error"], code="ollama_unavailable")
        if not settings_service.model_installed(model, status["models"]):
            raise Unavailable(
                f"Model '{model}' is not installed in Ollama. Run `ollama pull {model}` "
                f"or choose an installed model in Settings.", code="model_missing")

        question, mentioned = parse_mentions(req.topic)
        chosen = [k for k in config.AGENT_ORDER if k in set(req.participants) | set(mentioned)]
        participants = chosen or list(config.AGENT_ORDER)
        order = rotation_order(None if len(participants) == len(config.AGENT_ORDER) else participants,
                               req.turns)
        title = req.title or (req.topic[:60] + ("..." if len(req.topic) > 60 else ""))

        with self._lock:
            if any(t.is_alive() for t in self._threads.values()):
                raise Conflict("Another meeting is still running. Stop it or wait until it finishes.",
                               code="meeting_in_progress")
            now = db.now()
            with db.conn:
                cur = db.conn.execute(
                    "INSERT INTO meetings(project, title, topic, status, participants, turns, model, "
                    "summary_status, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (req.project, title, req.topic, "running", json.dumps(participants),
                     req.turns, model, "pending" if req.auto_summary else "none", now))
                meeting_id = cur.lastrowid
                db.conn.execute(
                    "INSERT INTO meeting_messages(meeting_id, seq, speaker, content, created_at) "
                    "VALUES (?,?,?,?,?)", (meeting_id, 0, "user", req.topic, now))
                log_update(db, req.project, "meeting_started", f"Meeting started: {title}")
            stop = threading.Event()
            self._stops[meeting_id] = stop
            thread = threading.Thread(
                target=self._run, name=f"meeting-{meeting_id}", daemon=True,
                args=(meeting_id, question or req.topic, order, model, req.project, req.auto_summary, stop))
            self._threads[meeting_id] = thread
            thread.start()
        return get_meeting(db, meeting_id)

    def stop(self, db: Database, meeting_id: int) -> Dict[str, Any]:
        m = one(db, "SELECT status FROM meetings WHERE id = ?", (meeting_id,))
        if m is None:
            raise NotFound(f"Meeting {meeting_id} not found")
        ev = self._stops.get(meeting_id)
        if m["status"] != "running" or ev is None:
            raise Conflict("This meeting is not running")
        ev.set()
        return get_meeting(db, meeting_id)

    # ----------------------------------------------------------- the worker
    def _run(self, meeting_id: int, question: str, order: List[str], model: str,
             project: Optional[str], auto_summary: bool, stop: threading.Event) -> None:
        db = Database(self.db_path, check_same_thread=False)
        status, error, spoken = "completed", None, 0
        try:
            context = build_meeting_context(db, project)
            agents = make_agents(self.llm_factory(model), context)
            history: List[tuple] = []
            seq = 1
            for key, reply in run_meeting(question, agents, history, order=order, should_stop=stop.is_set):
                clean, updates = parse_updates(reply, key)
                self._save_message(db, meeting_id, seq, key, clean or reply, updates, project)
                seq += 1
                spoken += 1
            if stop.is_set():
                status = "stopped"
        except Exception as exc:  # LLM unreachable, model missing, timeout ...
            log.exception("Meeting %s failed", meeting_id)
            status, error = "failed", explain_llm_error(exc, model)
        try:
            with db.conn:
                db.conn.execute("UPDATE meetings SET status=?, error=?, ended_at=? WHERE id=?",
                                (status, error, db.now(), meeting_id))
                if spoken == 0 or not auto_summary:
                    db.conn.execute("UPDATE meetings SET summary_status=? WHERE id=?",
                                    ("skipped" if auto_summary else "none", meeting_id))
                m = one(db, "SELECT project, title FROM meetings WHERE id = ?", (meeting_id,))
                log_update(db, m["project"], f"meeting_{status}", f"Meeting {status}: {m['title']}")
            if spoken and auto_summary:
                self._summarise(db, meeting_id, model)
        except Exception:
            log.exception("Could not finalise meeting %s", meeting_id)
        finally:
            db.close()
            self._stops.pop(meeting_id, None)

    def _summarise(self, db: Database, meeting_id: int, model: str) -> None:
        try:
            summaries.generate_summary(db, meeting_id, self.llm_factory(model, json_mode=True), model)
        except Exception as exc:
            log.exception("Summary for meeting %s failed", meeting_id)
            with db.conn:
                db.conn.execute(
                    "UPDATE meetings SET summary_status='failed', error=COALESCE(error, ?) WHERE id=?",
                    ("Summary failed: " + explain_llm_error(exc, model), meeting_id))

    def regenerate_summary(self, db: Database, meeting_id: int) -> Dict[str, Any]:
        m = one(db, "SELECT model, status FROM meetings WHERE id = ?", (meeting_id,))
        if m is None:
            raise NotFound(f"Meeting {meeting_id} not found")
        if m["status"] == "running":
            raise Conflict("Wait for the meeting to finish before summarising it")
        model = settings_service.current_model(db)
        status = self.probe()
        if not status["ok"]:
            raise Unavailable(status["error"], code="ollama_unavailable")
        try:
            summaries.generate_summary(db, meeting_id, self.llm_factory(model, json_mode=True), model)
        except (Conflict, BadRequest, NotFound):
            raise
        except Exception as exc:
            with db.conn:
                db.conn.execute("UPDATE meetings SET summary_status='failed' WHERE id=?", (meeting_id,))
            raise Unavailable("Summary failed: " + explain_llm_error(exc, model), code="summary_failed")
        return get_meeting(db, meeting_id)

    @staticmethod
    def _save_message(db: Database, meeting_id: int, seq: int, speaker: str, content: str,
                      updates, project: Optional[str]) -> None:
        now = db.now()
        with db.conn:
            db.conn.execute(
                "INSERT INTO meeting_messages(meeting_id, seq, speaker, content, created_at) VALUES (?,?,?,?,?)",
                (meeting_id, seq, speaker, content, now))
            db.conn.execute("INSERT INTO agent_activity(agent, action, meeting_id, detail, ts) VALUES (?,?,?,?,?)",
                            (speaker, "spoke", meeting_id, content[:200], now))
            for u in updates:  # progress/blocker tags become *suggestions*, never direct changes
                kind = "progress" if u.progress is not None else "blocker"
                feat = db.find_feature(u.feature, project)
                if feat is None and kind == "progress":
                    log.info("Ignoring progress tag for unknown feature %r", u.feature)
                    continue  # progress needs a real feature to update
                # A blocker about something that is not a tracked feature (e.g. "Overall Project") is
                # kept as a project-level suggestion instead of being lost.
                value = str(u.progress) if kind == "progress" else (u.blocker or "").strip()
                if not value:
                    continue
                name, proj = (feat.name, feat.project) if feat else (u.feature.strip()[:80], project)
                db.conn.execute(
                    "DELETE FROM suggestions WHERE meeting_id=? AND kind=? AND feature=? AND project IS ? "
                    "AND status='pending'", (meeting_id, kind, name, proj))
                db.conn.execute(
                    "INSERT INTO suggestions(meeting_id, project, kind, feature, value, source, created_at) "
                    "VALUES (?,?,?,?,?,?,?)", (meeting_id, proj, kind, name, value, speaker, now))


# ----------------------------------------------------------------- queries
def _message_out(row: Dict[str, Any]) -> Dict[str, Any]:
    spec = AGENT_SPECS.get(row["speaker"])
    row["speaker_name"] = spec.short_title if spec else "You"
    row["speaker_role"] = spec.key if spec else "user"
    return row


def get_meeting(db: Database, meeting_id: int, after: int = -1) -> Dict[str, Any]:
    m = one(db, "SELECT * FROM meetings WHERE id = ?", (meeting_id,))
    if m is None:
        raise NotFound(f"Meeting {meeting_id} not found")
    m["participants"] = jloads(m["participants"], [])
    msgs = rows(db.conn.execute(
        "SELECT id, seq, speaker, content, created_at FROM meeting_messages "
        "WHERE meeting_id = ? AND seq > ? ORDER BY seq", (meeting_id, after)))
    m["messages"] = [_message_out(r) for r in msgs]
    m["message_count"] = one(db, "SELECT COUNT(*) AS n FROM meeting_messages WHERE meeting_id=?",
                             (meeting_id,))["n"]
    m["summary"] = summaries.get_summary(db, meeting_id)
    m["decisions"] = rows(db.conn.execute("SELECT * FROM decisions WHERE meeting_id=? ORDER BY id", (meeting_id,)))
    m["action_items"] = rows(db.conn.execute("SELECT * FROM action_items WHERE meeting_id=? ORDER BY id", (meeting_id,)))
    m["suggestions"] = rows(db.conn.execute("SELECT * FROM suggestions WHERE meeting_id=? ORDER BY id", (meeting_id,)))
    m["decision_count"], m["action_item_count"] = len(m["decisions"]), len(m["action_items"])
    return m


def list_meetings(db: Database, project: Optional[str] = None, status: Optional[str] = None,
                  q: Optional[str] = None, limit: int = 200) -> List[Dict[str, Any]]:
    where, args = [], []
    if project:
        where.append("m.project = ?"); args.append(project)
    if status:
        where.append("m.status = ?"); args.append(status)
    if q:
        where.append("(m.title LIKE ? OR m.topic LIKE ?)"); args += [f"%{q}%", f"%{q}%"]
    sql = (
        "SELECT m.*, (SELECT COUNT(*) FROM meeting_messages x WHERE x.meeting_id = m.id) AS message_count, "
        "(SELECT COUNT(*) FROM decisions d WHERE d.meeting_id = m.id) AS decision_count, "
        "(SELECT COUNT(*) FROM action_items a WHERE a.meeting_id = m.id) AS action_item_count "
        "FROM meetings m" + (" WHERE " + " AND ".join(where) if where else "") +
        " ORDER BY m.id DESC LIMIT ?")
    out = rows(db.conn.execute(sql, (*args, limit)))
    for m in out:
        m["participants"] = jloads(m["participants"], [])
    return out


# --------------------------------------------------------- approval workflow
def _pending_row(db: Database, table: str, row_id: int, pending_status: str, label: str) -> Dict[str, Any]:
    row = one(db, f"SELECT * FROM {table} WHERE id = ?", (row_id,))
    if row is None:
        raise NotFound(f"{label} {row_id} not found")
    if row["status"] != pending_status:
        raise Conflict(f"{label} {row_id} was already {row['status']}")
    return row


def resolve_decision(db: Database, decision_id: int, approve: bool) -> Dict[str, Any]:
    d = _pending_row(db, "decisions", decision_id, "proposed", "Decision")
    status = "approved" if approve else "rejected"
    m = one(db, "SELECT project FROM meetings WHERE id = ?", (d["meeting_id"],))
    with db.conn:
        db.conn.execute("UPDATE decisions SET status=?, resolved_at=? WHERE id=?", (status, db.now(), decision_id))
        if approve:
            log_update(db, m["project"] if m else None, "decision_approved", f"Decision approved: {d['text']}")
    return one(db, "SELECT * FROM decisions WHERE id = ?", (decision_id,))


def resolve_action_item(db: Database, item_id: int, approve: bool,
                        body: Optional[ActionItemApprove] = None) -> Dict[str, Any]:
    item = _pending_row(db, "action_items", item_id, "suggested", "Action item")
    if not approve:
        with db.conn:
            db.conn.execute("UPDATE action_items SET status='rejected', resolved_at=? WHERE id=?",
                            (db.now(), item_id))
        return one(db, "SELECT * FROM action_items WHERE id = ?", (item_id,))
    body = body or ActionItemApprove()
    meeting = one(db, "SELECT project FROM meetings WHERE id = ?", (item["meeting_id"],))
    project = (meeting or {}).get("project") or body.project
    if not project:
        raise BadRequest("Choose a project for this task (the meeting is not linked to one).")
    task = task_service.create_task(
        db, TaskCreate(project=project, title=item["text"][:200], priority=body.priority,
                       assignee=item["role"], due_date=body.due_date),
        origin="ai", meeting_id=item["meeting_id"], actor="user")
    with db.conn:
        db.conn.execute("UPDATE action_items SET status='approved', task_id=?, resolved_at=? WHERE id=?",
                        (task["id"], db.now(), item_id))
    return one(db, "SELECT * FROM action_items WHERE id = ?", (item_id,))


def list_suggestions(db: Database, status: Optional[str] = "pending",
                     meeting_id: Optional[int] = None) -> List[Dict[str, Any]]:
    where, args = [], []
    if status:
        where.append("status = ?"); args.append(status)
    if meeting_id:
        where.append("meeting_id = ?"); args.append(meeting_id)
    return rows(db.conn.execute(
        "SELECT * FROM suggestions" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id DESC",
        args))


def resolve_suggestion(db: Database, suggestion_id: int, approve: bool) -> Dict[str, Any]:
    s = _pending_row(db, "suggestions", suggestion_id, "pending", "Suggestion")
    if approve:
        feat = db.find_feature(s["feature"], s["project"]) if s["project"] else None
        if s["kind"] == "progress":
            if feat is None:
                raise BadRequest(f"Feature '{s['feature']}' no longer exists")
            db.apply_update(ProgressUpdate(s["project"], feat.name, progress=int(s["value"]),
                                           source=s["source"] or "ai", note="approved AI suggestion"))
        else:
            if not s["project"]:
                raise BadRequest("This blocker was raised in a meeting without a project. "
                                 "Add it manually on the Blockers page, or reject this suggestion.")
            text = s["value"] if feat else f"{s['feature']}: {s['value']}"  # not a tracked feature: keep its name
            blocker_service.create_blocker(
                db, BlockerCreate(project=s["project"], feature=feat.name if feat else None, description=text[:500]),
                origin="ai", meeting_id=s["meeting_id"], actor="user")
    with db.conn:
        db.conn.execute("UPDATE suggestions SET status=?, resolved_at=? WHERE id=?",
                        ("approved" if approve else "rejected", db.now(), suggestion_id))
    return one(db, "SELECT * FROM suggestions WHERE id = ?", (suggestion_id,))


def pending_approval_count(db: Database) -> int:
    return one(db, "SELECT (SELECT COUNT(*) FROM suggestions WHERE status='pending') + "
                   "(SELECT COUNT(*) FROM decisions WHERE status='proposed') + "
                   "(SELECT COUNT(*) FROM action_items WHERE status='suggested') AS n")["n"]
