"""Terminal helpers: command handling, @mention parsing and output formatting."""
import re
from typing import List, Optional, Tuple

from agents import AGENT_SPECS

COMMANDS = {"status", "history", "help", "exit", "quit"}

# Accepted @aliases -> agent key
ALIASES = {
    "pm": "pm", "manager": "pm",
    "backend": "backend", "be": "backend", "api": "backend",
    "frontend": "frontend", "fe": "frontend", "web": "frontend",
    "mobile": "mobile", "app": "mobile",
}
_MENTION = re.compile(r"@(\w+)")

HELP = """\
Commands:
  status    show feature progress from the database
  history   show recent saved updates
  help      show this message
  exit      end the session (you'll be asked to approve pending updates)

Ask anything. Use @pm, @backend, @frontend, @mobile to address specific people.
"""


def parse_mentions(text: str) -> Tuple[str, List[str]]:
    """Return (question without @mentions, agent keys in mention order, de-duplicated).

    Unknown @words are left in the text untouched.
    """
    keys: List[str] = []

    def repl(m: re.Match) -> str:
        key = ALIASES.get(m.group(1).lower())
        if key is None:
            return m.group(0)
        if key not in keys:
            keys.append(key)
        return ""

    cleaned = _MENTION.sub(repl, text)
    return re.sub(r"\s{2,}", " ", cleaned).strip(), keys


def as_command(text: str) -> Optional[str]:
    word = text.strip().lower()
    return word if word in COMMANDS else None


def format_reply(key: str, text: str) -> str:
    title = AGENT_SPECS[key].title.replace("the ", "").upper()
    return f"\n[{title}]\n{text}"
