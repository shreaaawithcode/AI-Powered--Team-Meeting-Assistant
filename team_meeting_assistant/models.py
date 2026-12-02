"""Plain data models for project, feature, progress and history."""
from dataclasses import dataclass, field
from typing import List, Optional

STATUSES = ("not_started", "in_progress", "blocked", "done")


@dataclass
class Feature:
    project: str
    name: str
    status: str = "not_started"
    progress: int = 0  # 0-100
    blockers: str = ""
    owner: str = ""


@dataclass
class Project:
    name: str
    description: str = ""
    features: List[Feature] = field(default_factory=list)


@dataclass
class ProgressUpdate:
    """A proposed or applied change to a feature."""
    project: str
    feature: str
    progress: Optional[int] = None
    blocker: Optional[str] = None
    source: str = ""  # agent name that reported it
    note: str = ""


@dataclass
class HistoryEntry:
    ts: str
    project: str
    feature: str
    progress: Optional[int]
    status: str
    note: str
    source: str
