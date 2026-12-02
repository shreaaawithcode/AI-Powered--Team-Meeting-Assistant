# Role of each technology

| Technology | Where it is used | Role in this project |
|---|---|---|
| **Ollama** | Runs on `localhost:11434` | Runs the language model on the user's computer. It keeps all data local and needs no API key or internet after the model is downloaded. The app only calls its HTTP API. |
| **LangChain** | `agents.py` (`ChatOllama` from `langchain-ollama`, message types from `langchain-core`) | The adapter between Python and Ollama: builds messages, sends them, applies the timeout and temperature, and requests JSON mode for summaries. It is used as a thin client, not for chains or memory. |
| **LangGraph** | `main.py` (terminal runner) | The older flow: a state graph that sends one question to each agent and merges the answers, with checkpoints saved in SQLite (`SqliteSaver`). The web app does not use it, because a meeting is a sequence where each reply depends on the previous one, which `meeting.py` handles with a plain loop. |
| **SQLite** | `db.py`, `migrations.py` | The only database: projects, tasks, blockers, transcripts, summaries and approval state. One file, no server to install, and transactional, so saved replies survive a crash. |
| **FastAPI** | `server/` | The HTTP API: routing, request validation through Pydantic, one error format, generated docs at `/docs`, and serving the built interface. |
| **Pydantic v2** | `server/schemas.py` | Defines and validates every request and response. |
| **uvicorn** | Start command | The server that runs the FastAPI app. |
| **React + Vite** | `frontend/` | The interface. Vite builds it to `frontend/dist`, which FastAPI serves. |
| **Tailwind CSS** | `frontend/` | Styling. |
| **Recharts** | Dashboard, Analytics | Charts. |
| **pytest + httpx** | `tests/` | Test runner and HTTP test client. |

## Why this combination

- Local only: required for private project data and for a project that must run without paid services.
- Few moving parts: one Python process, one database file, one model server.
- Reuse: the agents, context loader and database from the terminal tool are the same code the web app calls.
