"""Health, settings and demo data."""
from typing import Any, Dict

from fastapi import APIRouter, Depends, Request

import config
from db import Database
from migrations import LATEST_VERSION
from server.deps import get_db
from server.errors import BadRequest
from server.schemas import SettingsUpdate
from server.services import demo, settings as svc

router = APIRouter(prefix="/api", tags=["system"])


def _settings_payload(request: Request, db: Database) -> Dict[str, Any]:
    ollama = request.app.state.ollama_probe()
    model = svc.current_model(db)
    return {
        "model": model,
        "model_installed": ollama["ok"] and svc.model_installed(model, ollama["models"]),
        "default_turns": svc.current_turns(db),
        "max_turns": config.MAX_TURNS,
        "ollama": {"ok": ollama["ok"], "base_url": ollama["base_url"], "error": ollama["error"],
                   "installed_models": ollama["models"]},
        "schema_version": LATEST_VERSION,
        "demo_loaded": svc.get_setting(db, "demo_loaded") == "1",
        "env_default_model": config.MODEL_NAME,
    }


@router.get("/health")
def health(request: Request, db: Database = Depends(get_db)) -> Dict[str, Any]:
    ollama = request.app.state.ollama_probe()
    model = svc.current_model(db)
    return {
        "status": "ok",
        "database": "ok",
        "ollama": {"ok": ollama["ok"], "error": ollama["error"],
                   "model": model,
                   "model_installed": ollama["ok"] and svc.model_installed(model, ollama["models"])},
    }


@router.get("/settings")
def get_settings(request: Request, db: Database = Depends(get_db)) -> Dict[str, Any]:
    return _settings_payload(request, db)


@router.put("/settings")
def update_settings(body: SettingsUpdate, request: Request, db: Database = Depends(get_db)) -> Dict[str, Any]:
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise BadRequest("Nothing to update")
    if changes.get("model"):
        ollama = request.app.state.ollama_probe()
        if ollama["ok"] and not svc.model_installed(changes["model"], ollama["models"]):
            raise BadRequest(f"Model '{changes['model']}' is not installed. "
                             f"Installed: {', '.join(ollama['models']) or 'none'}. "
                             f"Install it with `ollama pull {changes['model']}`.")
        svc.set_setting(db, "model", changes["model"])
    if changes.get("default_turns"):
        svc.set_setting(db, "default_turns", str(changes["default_turns"]))
    return _settings_payload(request, db)


@router.post("/admin/demo-data")
def load_demo_data(db: Database = Depends(get_db)) -> Dict[str, Any]:
    return demo.load_demo(db)
