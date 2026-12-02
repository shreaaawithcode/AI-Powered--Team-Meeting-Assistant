"""FastAPI dependencies."""
from typing import Iterator

from fastapi import Request

from db import Database


def get_db(request: Request) -> Iterator[Database]:
    """One short-lived SQLite connection per request (safe across worker threads)."""
    db = Database(request.app.state.db_path, check_same_thread=False)
    try:
        yield db
    finally:
        db.close()
