# AI agent workflow

## The four agents

| Key | Title | Focus |
|---|---|---|
| `pm` | Project Manager | Scope, priorities, schedule, risks |
| `backend` | Backend Developer | APIs, data, services |
| `frontend` | Frontend Developer | Web interface |
| `mobile` | Mobile Developer | The mobile app |

Each agent is an `AgentSpec` in `agents.py` (title, focus, responsibilities, expertise) wrapped around the same local model. They differ only in their prompt. The shared prompt contains:

- **Strict rules**: use only facts in the project context; a technology in a list is not finished work; stay on the question; do not repeat what was said; if the context does not say, answer "I don't have that information."
- **Tracking rules**: when a reply learns a feature's progress or a blocker, end with `[PROGRESS] feature = 60` or `[BLOCKER] feature = reason`.
- **Project context**: static facts from `context/*.json` plus live progress and blockers from the database.
- **Recent conversation**: the last 12 messages.

## Meeting turns

1. The user asks a question and picks participants (all four by default) and a number of replies (default 4, maximum 12).
2. `rotation_order` repeats the selected agents in the fixed order PM, Backend, Frontend, Mobile until the number of replies is reached.
3. Each agent sees the question and every earlier reply, so later speakers can build on or disagree with earlier ones.
4. Tag lines are removed from the visible reply and kept as suggestions (see [ARCHITECTURE.md](ARCHITECTURE.md#the-approval-rule)).

The terminal version (`main_realtime.py`) uses `speaking_order`, where each mentioned agent speaks once.

## Summary generation

After a meeting, `server/services/summaries.py` sends the transcript to the model with `format="json"` and asks for: objective, key points, per-role contributions, decisions, action items, unresolved questions, blockers and next steps.

1. The reply is parsed as JSON and each field is checked and trimmed.
2. If the JSON cannot be read, or it is valid but records nothing (every list empty, which small models sometimes return), the request is repeated once. If it still fails, a **fallback summary** is built directly from the transcript (objective from the question, one contribution line per speaker). It is marked `generation = "fallback"` and the interface says so.
3. Decisions and action items are saved as proposals. Nothing becomes a task until approved.

A summary can be regenerated at any time with `POST /api/meetings/{id}/summary`.

## AI insights

The Insights page keeps two kinds of result apart on purpose:

| Kind | Source | Trust |
|---|---|---|
| Findings (overdue tasks, features with little progress, repeated or old blockers) and suggested priorities | Plain code over the database (`server/services/insights.py`) | Verified against stored records |
| AI suggestions (priorities, possible dependencies) | The local model, when the user presses Generate | Ideas to check. Task ids that do not exist are discarded before saving |

## What the AI cannot do

It cannot edit projects, tasks, blockers or milestones by itself, delete anything, or start a meeting. Every change goes through an approval endpoint that a person calls.

## Choosing a model

Small models follow the rules less reliably. `gemma3:4b` is the default because it runs on an ordinary PC. `gemma3:1b` often invents details; larger models such as `gemma4:e4b` are better but may be too slow on a computer without a strong GPU. Use `scripts/verify_real_ollama.py` to see how your model behaves. The automated tests use a fake Ollama server, so they show that the system handles model output correctly, not how good a real model's answers are.
