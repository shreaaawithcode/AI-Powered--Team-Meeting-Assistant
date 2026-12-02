# API reference

The FastAPI backend exposes **40 endpoints**, all under `/api`. Interactive documentation with request and response schemas is generated automatically at `http://localhost:8000/docs` while the server runs.

## Conventions

- Requests and responses are JSON. Dates are `YYYY-MM-DD`; timestamps are ISO 8601 in UTC.
- Every error has the same shape, so the interface can always show the message:
  ```json
  {"error": {"code": "not_found", "message": "Task 5 not found", "details": null}}
  ```
- Status codes: `400` rule broken, `404` not found, `409` conflict (duplicate, already approved, meeting already running), `422` invalid input, `503` Ollama or data unavailable. The server answers invalid input with these codes and does not return `500` for it (see `tests/test_api_robustness.py`).
- AI output is never applied directly. Decisions, action items and suggestions are stored as proposals and change data only through the `approve` endpoints.

## System

| Method | Path | What it does |
|---|---|---|
| `POST` | `/api/admin/demo-data` | Add clearly labelled sample projects, tasks and a blocker. Safe to call twice. |
| `GET` | `/api/health` | Server, database and Ollama status, including whether the configured model is installed. |
| `GET` | `/api/settings` | Current model, default number of replies, installed Ollama models and schema version. |
| `PUT` | `/api/settings` | Change the model (must be installed in Ollama) and/or default replies. Body: `model?`, `default_turns?`. |

## Projects, features and milestones

| Method | Path | What it does |
|---|---|---|
| `PATCH` | `/api/milestones/{milestone_id}` | Edit a milestone or mark it `open`, `achieved` or `missed`. |
| `GET` | `/api/projects` | List projects with progress and task, blocker and meeting counts. Query: `q`, `include_archived`. |
| `POST` | `/api/projects` | Create a project. Body: `name`, `description`, `status`, `start_date`, `due_date`. 409 if the name exists (case-insensitive). |
| `GET` | `/api/projects/{name}` | One project with its features and milestones. |
| `PATCH` | `/api/projects/{name}` | Edit description, status or dates. |
| `POST` | `/api/projects/{name}/features` | Add a feature. Body: `name`, `owner?`, `progress?`. |
| `PATCH` | `/api/projects/{name}/features/{feature}` | Change a feature's progress or owner. A progress change is also written to the `history` table. |
| `GET` | `/api/projects/{name}/milestones` | List a project's milestones. |
| `POST` | `/api/projects/{name}/milestones` | Add a milestone. Body: `title`, `description?`, `due_date?`. |

## Tasks and blockers

| Method | Path | What it does |
|---|---|---|
| `GET` | `/api/blockers` | List blockers. Query: `project`, `status` (`active`/`resolved`), `severity`, `feature`, `q`. |
| `POST` | `/api/blockers` | Report a blocker. Body: `project`, `description`, `feature?`, `task_id?`, `severity?`. A linked feature or task is marked blocked. |
| `POST` | `/api/blockers/{blocker_id}/reopen` | Reopen a resolved blocker. |
| `POST` | `/api/blockers/{blocker_id}/resolve` | Resolve a blocker. Body: `resolution?`. |
| `GET` | `/api/tasks` | List tasks. Query: `project`, `status`, `priority`, `assignee`, `q`, `overdue`, `milestone_id`. |
| `POST` | `/api/tasks` | Create a task. Body: `project`, `title`, `description?`, `feature?`, `milestone_id?`, `status?`, `priority?`, `assignee?`, `due_date?`. |
| `DELETE` | `/api/tasks/{task_id}` | Delete a task (204). |
| `GET` | `/api/tasks/{task_id}` | One task. |
| `PATCH` | `/api/tasks/{task_id}` | Edit any task field. Setting `status` to `done` records the completion time. |

## Meetings and approvals

| Method | Path | What it does |
|---|---|---|
| `POST` | `/api/action-items/{item_id}/approve` | Approve an action item and create a task from it. Body: `project?` (needed when the meeting has none), `priority?`, `due_date?`. |
| `POST` | `/api/action-items/{item_id}/reject` | Reject an action item. |
| `POST` | `/api/decisions/{decision_id}/approve` | Approve a proposed decision. 409 if already resolved. |
| `POST` | `/api/decisions/{decision_id}/reject` | Reject a proposed decision. |
| `GET` | `/api/meetings` | Meeting history. Query: `project`, `status`, `q`. |
| `POST` | `/api/meetings` | Start a meeting. Returns at once; the discussion runs in the background. Body: `topic`, `project?`, `title?`, `participants?`, `turns?`, `auto_summary?`. 503 if Ollama is unreachable or the model is missing; 409 if another meeting is running. |
| `GET` | `/api/meetings/{meeting_id}` | Full record: messages, summary, decisions, action items, suggestions. `?after=<seq>` returns only newer messages (used for live polling). |
| `POST` | `/api/meetings/{meeting_id}/stop` | Stop a running meeting after the reply currently being written. 409 if it is not running. |
| `POST` | `/api/meetings/{meeting_id}/summary` | Generate or regenerate the summary from the saved transcript. |
| `GET` | `/api/suggestions` | Progress and blocker updates the AI spotted. Query: `status` (default `pending`), `meeting_id`. |
| `POST` | `/api/suggestions/{suggestion_id}/approve` | Apply the suggestion: updates feature progress (recorded in `history`) or creates a blocker. |
| `POST` | `/api/suggestions/{suggestion_id}/reject` | Dismiss the suggestion; nothing changes. |

## Dashboard, team, insights and analytics

| Method | Path | What it does |
|---|---|---|
| `GET` | `/api/analytics` | Chart data. Query: `days` (7 to 180), `project`. Each chart has `has_data` for empty states. |
| `GET` | `/api/dashboard` | Totals, recent meetings and updates, rule-based findings, team activity and project progress. |
| `GET` | `/api/insights` | Rule-based findings, suggested priorities, blocked tasks and the latest saved AI suggestions. |
| `POST` | `/api/insights/ai` | Ask the local model for priority and dependency suggestions. Task ids it invents are discarded. 503 `no_data` if there are no open tasks. |
| `GET` | `/api/team` | The four AI team members with tasks, blockers and recent contributions. |
| `GET` | `/api/team/{key}` | One team member (`pm`, `backend`, `frontend`, `mobile`). |
