"""Keep docs/API.md honest: it must list exactly the routes the server really has."""
import re
from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "docs" / "API.md"


def _documented():
    return set(re.findall(r"^\| `([A-Z]+)` \| `(/api[^`]*)`", DOC.read_text(encoding="utf-8"), re.M))


def _real(client):
    spec = client.get("/openapi.json").json()
    return {(m.upper(), p) for p, ops in spec["paths"].items() if p.startswith("/api")
            for m in ops if m in {"get", "post", "put", "patch", "delete"}}


def test_every_route_is_documented(client):
    assert _real(client) - _documented() == set()


def test_documentation_lists_no_missing_route(client):
    assert _documented() - _real(client) == set()
