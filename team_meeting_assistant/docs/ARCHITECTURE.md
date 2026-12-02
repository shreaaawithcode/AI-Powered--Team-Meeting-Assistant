# System architecture

## Overview

Team Meeting Assistant is a local web application. A browser talks to a FastAPI server; the server stores everything in SQLite and asks a language model running in Ollama on the same computer to write the team's replies. No data leaves the machine.

```
 Browser (React + Vite + Tailwind)
   │  JSON over HTTP, polling every 1.5 s during a meeting
   ▼
 FastAPI server  ─────────────────────────────────────────────────┐
   routes/     thin HTTP layer, validation (Pydantic)            │
   services/   business rules: projects, tasks, blockers,        │
               meetings, summaries, insights, analytics          │
   MeetingManager: one background thread per running meeting     │
   │                         │                                   │
   ▼                         ▼                                   ▼
 SQLite (data/*.db)     Agent layer (agents.py, meeting.py)   Ollama (localhost:11434)
 15 tables, versioned   LangChain ChatOllama ───────────────▶  local model, e.g. gemma3:4b
 migrations             personas: PM, Backend, Frontend, Mobile
```

The original terminal tools (`main_realtime.py`, `main.py`) still work. They share `agents.py`, `meeting.py`, `db.py`, `config.py` and the `context/` files with the web app, so there is one set of agent prompts and one database.

## Layers

| Layer | Location | Responsibility |
|---|---|---|
| Interface | `frontend/src` | 11 pages (Dashboard, Projects, Project detail, Meeting room, Team, Tasks, Blockers, Meeting history, AI Insights, Analytics, Settings). Calls the API only; holds no business rules. |
| HTTP | `server/routes/*.py`, `server/schemas.py`, `server/errors.py` | Parses and validates requests, returns one error format, maps errors to status codes. |
| Services | `server/services/*.py` | All rules: unique names, allowed status changes, approval workflow, summary parsing, rule-based findings, chart data. |
| Agents | `agents.py`, `meeting.py` | Persona prompts, turn order, calls to the model. |
| Storage | `db.py`, `migrations.py`, `models.py` | SQLite access, schema versions, legacy data models. |
| Context | `context/*.json`, `server/services/context.py` | Project facts given to the agents (capped at 7000 characters per prompt). |

## How a meeting runs

1. `POST /api/meetings` checks that Ollama answers and the model is installed (otherwise `503`), that no other meeting is running (otherwise `409`), then creates a `meetings` row with status `running`, saves the user's question as message 1, and returns immediately.
2. `MeetingManager` starts one thread. For each turn it picks the next speaker (`rotation_order`), builds the prompt, calls the model, strips `[PROGRESS]` and `[BLOCKER]` tag lines, and **saves the reply to `meeting_messages` at once**.
3. The browser calls `GET /api/meetings/{id}?after=<last seq>` every 1.5 seconds and appends new messages. There is no streaming connection to keep alive.
4. Between turns the thread checks a `threading.Event`. `POST /api/meetings/{id}/stop` sets it, so a stop takes effect after the reply that is being written.
5. When the turns end, the status becomes `completed` (or `stopped`, or `failed` with the error). If `auto_summary` is on, the summary step runs next (see [AI_WORKFLOW.md](AI_WORKFLOW.md)).
6. If the server stops in the middle of a meeting, the next start marks every meeting still `running` as `failed` ("server was restarted"). Replies already saved are kept. A real-process test confirms this with `SIGKILL`.

## The approval rule

The model's output is a proposal. It changes project data only after the user clicks Approve.

| Model output | Stored as | After the user approves |
|---|---|---|
| Decision | `decisions` row, `proposed` | Marked `approved` (a record only) |
| Action item | `action_items` row, `suggested` | A `tasks` row is created with `origin = 'ai'` |
| `[PROGRESS] feature = 60` | `suggestions` row, `pending` | Feature progress is updated and the change is recorded in `history` |
| `[BLOCKER] feature = reason` | `suggestions` row, `pending` | A `blockers` row is created with `origin = 'ai'` |
| Insight suggestions | `ai_insight_runs` (display only) | Nothing to approve; the user creates tasks by hand |

Tags may sit on their own line or at the end of a sentence (small models do the latter); both are removed from the visible reply. A blocker that names something that is not a tracked feature (for example "Overall Project") is still kept as a pending suggestion, and approving it creates a project-level blocker. If the meeting has no project, approval is refused with a clear message because a blocker needs a project; reject it or add the blocker by hand. The blockers are also passed to the summary step, since the tags are no longer in the transcript text.

Approving twice returns `409`, so a double click cannot create two tasks. Rejecting leaves everything unchanged.

## Error handling

Every failure uses `{"error": {"code", "message", "details"}}`. The interface shows `message` directly. Ollama problems (not running, model missing, timeout) become `503` with an instruction such as `ollama pull <model>`. Unexpected exceptions are logged and returned as `500` with a generic message, and the robustness tests check that invalid input never reaches that path.

## Configuration

Settings come from environment variables or a `.env` file (see `.env.example`): `OLLAMA_MODEL`, `OLLAMA_BASE_URL`, `OLLAMA_TIMEOUT`, `OLLAMA_TEMPERATURE`, `DEFAULT_TURNS`, `MAX_TURNS`, `MEETING_DB_PATH`, `CHECKPOINT_DB_PATH`, `CORS_ORIGINS`, `LOG_LEVEL`. The model and default number of replies can also be changed on the Settings page; those two values are stored in `app_settings`.

## Deployment shape

One process: `uvicorn server.asgi:app`. It serves the API under `/api` and the built React app from `frontend/dist`. Node is needed only to change the interface. The app has no login, so it is meant for one user on one computer.
