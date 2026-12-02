# Team Meeting Assistant

An AI-powered team collaboration and meeting platform that runs entirely on your own computer. Four AI team members (Project Manager, Backend, Frontend and Mobile developers) hold a meeting about your project, write a summary, and propose decisions, tasks and blockers. **Nothing the AI proposes is applied until you approve it.** All data stays in a local SQLite file and the language model runs locally in Ollama.

Final-year project. The original terminal tool is kept and still works (see [Terminal version](#terminal-version)).

## Features

- **Projects** with features, milestones and progress
- **Tasks and blockers** with filters, priorities, due dates and a resolve/reopen flow
- **AI team meetings**: choose participants and number of replies, watch replies appear live, stop at any time
- **Meeting summary**: objective, key points, per-role contributions, decisions, action items, unresolved questions, next steps
- **Approval workflow**: approve or reject every AI decision, action item, progress change and blocker
- **Meeting history** with search and the full transcript
- **Team page** showing each AI member's tasks, blockers and recent contributions
- **Dashboard and Analytics** charts built from your stored data
- **AI Insights**: verified findings computed from the database, kept separate from AI-written suggestions
- **Settings**: pick any installed Ollama model, check the connection, add clearly labelled sample data

## Technology

Python 3.10+ · FastAPI · SQLite · LangChain (`langchain-ollama`) · LangGraph (terminal flow) · Ollama · React 18 · Vite · Tailwind CSS. What each one does: [docs/TECHNOLOGIES.md](docs/TECHNOLOGIES.md).

## Requirements

- Python 3.10 or newer
- [Ollama](https://ollama.com/download) installed
- Node.js 18+ **only** if you want to change the interface (the built interface is included)
- About 4 GB of free RAM for `gemma3:4b`

## Setup

Open a terminal in the project folder.

**1. Python packages**
```bash
python -m venv .venv                 # optional but recommended
.venv\Scripts\activate               # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

**2. Model**
```bash
ollama pull gemma3:4b                # about 3 GB; use `ollama list` to see installed models
```

**3. Settings** (optional; the defaults work with `gemma3:4b`)
```bash
copy .env.example .env               # Windows   (macOS/Linux: cp .env.example .env)
```
Keep each setting on one clean line, for example `OLLAMA_MODEL=gemma3:4b`. Comments go on their own lines.

## Run

```bash
ollama serve                         # skip if Ollama is already running
uvicorn server.asgi:app --port 8000
```

Open **http://localhost:8000**. API documentation: http://localhost:8000/docs.

First use: open **Settings** → **Add sample data** to see the pages filled in, then open **Meeting Room**, ask a question and press Start.

If the sidebar says "Model unavailable", the model in `.env` or Settings is not installed. Run `ollama list`, then either `ollama pull <name>` or choose an installed model in Settings. To see what the app reads: `python -c "import config; print(config.MODEL_NAME)"`.

## Test

```bash
python -m pytest -q                  # 114 tests, no Ollama needed (a fake Ollama server is used)
python scripts/verify_real_ollama.py --turns 3   # with the server and Ollama running: checks your real model
```

The first command proves the software works. The second shows how well *your model* behaves. Details: [docs/TEST_PLAN.md](docs/TEST_PLAN.md).

## Changing the interface

```bash
cd frontend
npm install
npm run dev                          # http://localhost:5173, proxies /api to port 8000
npm run build                        # refreshes frontend/dist, which FastAPI serves
```

## Folder structure

```
team_meeting_assistant/
├── README.md                    this file
├── requirements.txt             Python packages
├── .env.example                 configuration template
├── config.py                    settings from environment / .env
├── agents.py                    agent personas, prompts, Ollama client
├── meeting.py                   turn order and meeting loop
├── db.py  models.py             SQLite access and legacy data models
├── migrations.py                schema versions (current: 2)
├── seed.py                      sample features for the terminal tool
├── context_loader.py  tracker.py  cli.py     terminal tool helpers
├── main_realtime.py             terminal meeting (sequential)
├── main.py                      terminal meeting (LangGraph)
├── context/                     static project descriptions (JSON)
├── server/                      FastAPI backend
│   ├── main.py  asgi.py         app factory and entry point
│   ├── schemas.py  errors.py  deps.py
│   ├── routes/                  system, projects, tasks, meetings, insights
│   └── services/                business rules (projects, tasks, blockers, meetings,
│                                summaries, insights, analytics, dashboard, team, settings,
│                                context, demo)
├── frontend/                    React + Vite + Tailwind
│   ├── src/                     pages, components, api client
│   └── dist/                    built interface served by FastAPI
├── scripts/verify_real_ollama.py   check against your real model
├── tests/                       114 automated tests and the fake Ollama server
└── docs/                        documentation (below)
```

## Documentation

| Document | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Layers, how a meeting runs, the approval rule, error handling |
| [docs/DATABASE.md](docs/DATABASE.md) | All 15 tables, relationships, migrations |
| [docs/API.md](docs/API.md) | All 40 endpoints |
| [docs/AI_WORKFLOW.md](docs/AI_WORKFLOW.md) | The four agents, prompts, summaries, insights |
| [docs/TECHNOLOGIES.md](docs/TECHNOLOGIES.md) | Role of LangChain, LangGraph, Ollama, SQLite, FastAPI and the rest |
| [docs/TEST_PLAN.md](docs/TEST_PLAN.md) | Automated and manual tests |
| [docs/LIMITATIONS_AND_FUTURE.md](docs/LIMITATIONS_AND_FUTURE.md) | Known limitations and future enhancements |

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `OLLAMA_MODEL` | `gemma3:4b` | Model used by the agents |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Where Ollama listens |
| `OLLAMA_TIMEOUT` | `300` | Seconds to wait for one reply |
| `OLLAMA_TEMPERATURE` | `0.4` | Randomness of replies |
| `DEFAULT_TURNS` / `MAX_TURNS` | `4` / `12` | Replies per meeting |
| `MEETING_DB_PATH` | `data/meeting.db` | Database file |
| `CHECKPOINT_DB_PATH` | `data/checkpoints.db` | LangGraph checkpoints (terminal tool) |
| `CORS_ORIGINS` | local dev origins | Allowed browser origins |
| `LOG_LEVEL` | `INFO` | Server log detail |

## Terminal version

```bash
python main_realtime.py              # sequential team meeting (--turns 6 for more replies)
python main.py                       # older LangGraph flow
```
Type a question; use `@pm @backend @frontend @mobile` to choose speakers; commands are `status`, `history`, `help`, `exit`. Progress and blocker tags found in replies are shown for approval before they are saved.

## Known limitations

Real-model answer quality depends on the model and has not been measured by the automated tests; one meeting can run at a time; there is no login (single user, local only). Full list: [docs/LIMITATIONS_AND_FUTURE.md](docs/LIMITATIONS_AND_FUTURE.md).
