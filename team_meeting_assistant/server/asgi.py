"""ASGI entry point:  uvicorn server.asgi:app --port 8000"""
from server.main import create_app

app = create_app()
