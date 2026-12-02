"""Runtime settings (stored in SQLite) and the Ollama health probe."""
from typing import Any, Dict, List, Optional

import httpx

import config
from db import Database


def get_setting(db: Database, key: str, default: Optional[str] = None) -> Optional[str]:
    row = db.conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(db: Database, key: str, value: str) -> None:
    with db.conn:
        db.conn.execute(
            "INSERT INTO app_settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def current_model(db: Database) -> str:
    return get_setting(db, "model", config.MODEL_NAME) or config.MODEL_NAME


def current_turns(db: Database) -> int:
    try:
        return int(get_setting(db, "default_turns", str(config.DEFAULT_TURNS)))
    except (TypeError, ValueError):
        return config.DEFAULT_TURNS


def probe_ollama(base_url: Optional[str] = None, timeout: float = 3.0) -> Dict[str, Any]:
    """Ask the local Ollama server which models are installed."""
    url = (base_url or config.OLLAMA_BASE_URL).rstrip("/")
    try:
        resp = httpx.get(f"{url}/api/tags", timeout=timeout)
        resp.raise_for_status()
        models: List[str] = [m.get("name", "") for m in resp.json().get("models", [])]
        return {"ok": True, "models": models, "error": None, "base_url": url}
    except Exception as exc:  # connection refused, timeout, bad JSON ...
        return {
            "ok": False,
            "models": [],
            "base_url": url,
            "error": f"Cannot reach Ollama at {url} ({type(exc).__name__}). "
                     f"Start it with `ollama serve` and try again.",
        }


def model_installed(model: str, installed: List[str]) -> bool:
    names = set(installed)
    return model in names or f"{model}:latest" in names or (
        model.endswith(":latest") and model[: -len(":latest")] in names
    )
