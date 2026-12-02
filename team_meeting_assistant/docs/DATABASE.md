# Database design

SQLite, one file (`data/meeting.db` by default, `MEETING_DB_PATH` to change it). Foreign keys are enabled. The schema version is stored in `PRAGMA user_version` and is currently **2**. `migrations.py` runs at start-up and applies missing versions in order.

- **Version 1** is the original terminal schema: `projects`, `features`, `history`.
- **Version 2** adds the web-app tables and extra `projects` columns (`status`, `start_date`, `due_date`, `created_at`, `updated_at`). It converts any blocker text stored on a feature into a `blockers` row with `origin = 'migrated'`. Existing rows are kept. A test checks a version 1 database upgrades without losing data.

The LangGraph runner keeps its own checkpoints in a separate file (`CHECKPOINT_DB_PATH`).

## Tables

| Table | Purpose | Main columns |
|---|---|---|
| `projects` | A project | `name` (primary key), `description`, `status`, `start_date`, `due_date` |
| `features` | A feature and its progress (legacy, read by the agents) | `project`, `name`, `status`, `progress`, `blockers`, `owner` |
| `history` | Audit trail of progress changes (legacy) | `ts`, `project`, `feature`, `progress`, `status`, `note`, `source` |
| `milestones` | Dated goal in a project | `project`, `title`, `due_date`, `status` (`open`, `achieved`, `missed`) |
| `tasks` | Work item | `project`, `feature`, `milestone_id`, `title`, `status`, `priority`, `assignee`, `due_date`, `origin` (`manual`/`ai`), `meeting_id`, `completed_at` |
| `blockers` | Something stopping work | `project`, `feature`, `task_id`, `description`, `severity`, `status` (`active`/`resolved`), `origin`, `meeting_id`, `resolution` |
| `meetings` | One AI team meeting | `project`, `title`, `topic`, `status` (`running`, `completed`, `stopped`, `failed`), `participants`, `turns`, `model`, `error`, `summary_status` |
| `meeting_messages` | Transcript | `meeting_id`, `seq`, `speaker`, `content` |
| `meeting_summaries` | Structured summary | `objective`, `key_points`, `contributions`, `unresolved`, `blockers`, `next_steps` (JSON text), `generation` (`llm`/`fallback`), `model` |
| `decisions` | Proposed decisions | `meeting_id`, `text`, `status` (`proposed`/`approved`/`rejected`) |
| `action_items` | Proposed tasks | `meeting_id`, `text`, `role`, `status` (`suggested`/`approved`/`rejected`), `task_id` |
| `suggestions` | Proposed progress or blocker updates | `meeting_id`, `project`, `kind` (`progress`/`blocker`), `feature`, `value`, `status` |
| `project_updates` | Activity feed | `project`, `kind`, `description`, `actor`, `ts` |
| `agent_activity` | What each AI member did | `agent`, `action`, `meeting_id`, `detail`, `ts` |
| `ai_insight_runs` | Saved AI insight output | `project`, `content` (JSON), `model`, `generated_at` |
| `app_settings` | Key/value settings | `key`, `value` |

## Relationships

```
projects ─┬─< milestones ─┐
          ├─< tasks >─────┘ (tasks.milestone_id)
          ├─< blockers >── tasks (blockers.task_id)
          └─< meetings ─┬─< meeting_messages
                        ├─< meeting_summaries
                        ├─< decisions
                        ├─< action_items >── tasks (action_items.task_id, set on approval)
                        ├─< suggestions
                        └─< agent_activity
```

`features` and `history` come from the first version and have no foreign keys. `tasks.feature` and `blockers.feature` refer to a feature by name, and the service layer checks that the feature exists before saving.

## Design notes

- Names are unique ignoring case (`Backend` and `backend` conflict), and project names allow only letters, digits, spaces, `-`, `_` and `.`, which keeps URLs simple.
- Every SQL statement uses bound parameters. Tests send SQL-injection text and confirm nothing is damaged.
- The transcript is written one message at a time during a meeting, so a crash loses at most the reply being written.
- `origin` on tasks and blockers (`manual`, `ai`, `migrated`) lets the interface show where a record came from.
- Summary lists are stored as JSON text in one column each. They are read as a whole and never queried by item, so separate tables would add complexity without benefit.
