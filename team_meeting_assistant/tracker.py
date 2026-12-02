"""Extracts progress/blocker tags from agent replies and holds them until approved."""
import re
from typing import List, Optional, Tuple

from db import Database
from models import ProgressUpdate

# A tag may sit on its own line (as instructed) or, with small models, at the end of a sentence.
_TAG = re.compile(r"\[(PROGRESS|BLOCKER)\]\s*([^=\[\]\n]+?)\s*=\s*([^\[\n]*)", re.IGNORECASE)
_TAG_TOKEN = re.compile(r"\[(?:PROGRESS|BLOCKER)\][^\n]*", re.IGNORECASE)


def parse_updates(text: str, source: str) -> Tuple[str, List[ProgressUpdate]]:
    """Return (text without tags, parsed updates). Tags are internal metadata and never shown.

    Well-formed tags anywhere in a line are parsed. A malformed tag (no `=`) is removed from the
    text but produces no update.
    """
    updates: List[ProgressUpdate] = []
    for m in _TAG.finditer(text):
        kind, feature, value = m.group(1).upper(), m.group(2).strip(), m.group(3).strip()
        if kind == "PROGRESS":
            digits = re.search(r"\d+", value)
            if digits:
                updates.append(ProgressUpdate("", feature, progress=int(digits.group()),
                                              source=source, note="progress reported in meeting"))
        elif value:
            updates.append(ProgressUpdate("", feature, blocker=value, source=source,
                                          note=f"blocker: {value}"))
    kept = []
    for line in text.splitlines():
        had_tag = bool(_TAG_TOKEN.search(line))
        line = _TAG_TOKEN.sub("", line).rstrip()
        if line or not had_tag:  # a line that held only a tag disappears; text before an inline tag stays
            kept.append(line)
    return "\n".join(kept).strip(), updates


class SessionTracker:
    """In-memory store of proposed changes; persisted only when the user approves."""

    def __init__(self, db: Database):
        self.db = db
        self.pending: List[ProgressUpdate] = []

    def add(self, updates: List[ProgressUpdate]) -> None:
        for u in updates:
            # Latest report for same feature+kind wins within a session.
            self.pending = [p for p in self.pending
                            if not (p.feature.lower() == u.feature.lower()
                                    and (p.progress is None) == (u.progress is None))]
            self.pending.append(u)

    def describe(self) -> List[str]:
        out = []
        for u in self.pending:
            what = f"progress -> {u.progress}%" if u.progress is not None else f"blocker -> {u.blocker}"
            known = self.db.find_feature(u.feature) is not None
            out.append(f"{u.feature}: {what} (from {u.source})" + ("" if known else "  [unknown feature, will be skipped]"))
        return out

    def save(self, approved: Optional[List[int]] = None) -> int:
        """Persist pending updates (all, or only the given 0-based indexes). Returns count saved."""
        saved = 0
        for i, u in enumerate(self.pending):
            if approved is not None and i not in approved:
                continue
            if self.db.apply_update(u):
                saved += 1
        self.pending = []
        return saved
