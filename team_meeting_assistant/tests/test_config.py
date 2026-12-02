import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402


def test_dotenv_ignores_inline_comments_and_keeps_quoted_values(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text(
        "# a full-line comment\n"
        "T_MODEL=gemma3:4b            # any model shown by `ollama list`\n"
        "T_PLAIN=value\n"
        'T_QUOTED="has # inside"\n'
        "T_URL=http://localhost:11434\n",
        encoding="utf-8",
    )
    for k in ("T_MODEL", "T_PLAIN", "T_QUOTED", "T_URL"):
        monkeypatch.delenv(k, raising=False)
    config._load_dotenv(env)
    try:
        assert os.environ["T_MODEL"] == "gemma3:4b"
        assert os.environ["T_PLAIN"] == "value"
        assert os.environ["T_QUOTED"] == "has # inside"
        assert os.environ["T_URL"] == "http://localhost:11434"
    finally:
        for k in ("T_MODEL", "T_PLAIN", "T_QUOTED", "T_URL"):
            os.environ.pop(k, None)
