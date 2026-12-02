"""FastAPI application factory.

Run (from the project root):  uvicorn server.asgi:app --port 8000
"""
import logging
from pathlib import Path
from typing import Callable, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import config
from agents import build_llm
from db import Database
from server.errors import install_handlers
from server.routes import insights, meetings, projects, system, tasks
from server.services.meetings import MeetingManager
from server.services.settings import probe_ollama

log = logging.getLogger("meeting")


def create_app(
    db_path: Optional[Path] = None,
    llm_factory: Optional[Callable] = None,
    ollama_probe: Optional[Callable] = None,
    frontend_dist: Optional[Path] = None,
) -> FastAPI:
    logging.basicConfig(level=config.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = FastAPI(title="AI Team Meeting Assistant", version="1.0.0")

    app.state.db_path = Path(db_path or config.DB_PATH)
    app.state.llm_factory = llm_factory or (lambda model, json_mode=False: build_llm(model, json_mode))
    app.state.ollama_probe = ollama_probe or probe_ollama
    app.state.meetings = MeetingManager(app.state.db_path, app.state.llm_factory, app.state.ollama_probe)

    # Create/upgrade the schema once at startup (additive migrations only) and clean up
    # meetings that were interrupted by a previous shutdown.
    Database(app.state.db_path).close()
    interrupted = app.state.meetings.mark_interrupted()
    if interrupted:
        log.warning("Marked %s interrupted meeting(s) as failed", interrupted)

    app.add_middleware(
        CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_credentials=False,
        allow_methods=["*"], allow_headers=["*"],
    )
    install_handlers(app)
    for module in (system, projects, tasks, meetings, insights):
        app.include_router(module.router)

    _mount_frontend(app, Path(frontend_dist) if frontend_dist else config.FRONTEND_DIST)
    return app


def _mount_frontend(app: FastAPI, dist: Path) -> None:
    """Serve the built React app from the same port (optional; after `npm run build`)."""
    index = dist / "index.html"
    if not index.is_file():
        return
    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/") or path == "api":
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)

