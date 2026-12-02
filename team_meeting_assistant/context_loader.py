"""Builds the shared project-context string used in every agent prompt."""
import json
from pathlib import Path
from typing import Dict

from config import CONTEXT_DIR
from db import Database


def load_static_context(context_dir: Path = CONTEXT_DIR) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    for path in sorted(Path(context_dir).glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        out[data.get("project", path.stem)] = data
    return out


def build_context(db: Database, context_dir: Path = CONTEXT_DIR) -> str:
    """Static JSON project details + live feature progress from SQLite."""
    parts = ["## Projects"]
    for key, d in load_static_context(context_dir).items():
        parts.append(f"### {d.get('title', key)} ({key})")
        parts.append(d.get("description", ""))
        if d.get("tech"):
            parts.append("Tech: " + ", ".join(d["tech"]))
        for n in d.get("notes", []):
            parts.append(f"- {n}")
    parts.append("\n## Current feature progress (from database)")
    parts.append(db.status_text())
    return "\n".join(parts)
