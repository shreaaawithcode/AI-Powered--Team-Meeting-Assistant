"""Central configuration.

Every value can be overridden with an environment variable or a `.env` file in the
project root (see `.env.example`). Real environment variables win over `.env`.
"""
import os
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_dotenv(path: Path) -> None:
    """Tiny .env reader (KEY=value lines) so no extra dependency is needed."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if value[:1] in ("'", '"') and value[-1:] == value[:1] and len(value) > 1:
            value = value[1:-1]  # quoted value: keep everything inside the quotes
        else:
            value = re.sub(r"\s+#.*$", "", value).strip()  # drop an inline "  # comment"
        os.environ.setdefault(key.strip(), value)


_load_dotenv(BASE_DIR / ".env")

CONTEXT_DIR = BASE_DIR / "context"
DB_PATH = Path(os.getenv("MEETING_DB_PATH", str(BASE_DIR / "data" / "meeting.db")))
CHECKPOINT_DB = Path(os.getenv("CHECKPOINT_DB_PATH", str(BASE_DIR / "data" / "checkpoints.db")))

# --- LLM (local Ollama only) -------------------------------------------------
MODEL_NAME = os.getenv("OLLAMA_MODEL", "gemma3:4b")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "300"))  # seconds per LLM call
TEMPERATURE = float(os.getenv("OLLAMA_TEMPERATURE", "0.4"))

# --- Meeting behaviour ---------------------------------------------------------
DEFAULT_TURNS = int(os.getenv("DEFAULT_TURNS", "4"))
MAX_TURNS = int(os.getenv("MAX_TURNS", "12"))
# Fixed speaking rotation for the sequential meeting.
AGENT_ORDER = ["pm", "backend", "frontend", "mobile"]
# Keep prompts bounded: only the last N conversation messages are sent.
MAX_HISTORY_MESSAGES = 12

# --- Web server ----------------------------------------------------------------
CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
