"""Pydantic request/response models (input validation lives here)."""
from datetime import date
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from config import DEFAULT_TURNS, MAX_TURNS

AgentKey = Literal["pm", "backend", "frontend", "mobile"]
TaskStatus = Literal["todo", "in_progress", "blocked", "done"]
Priority = Literal["low", "medium", "high", "critical"]
ProjectStatus = Literal["active", "on_hold", "completed", "archived"]
MilestoneStatus = Literal["open", "achieved", "missed"]

_NAME_RE = r"^[A-Za-z0-9][A-Za-z0-9 _.\-]*$"


def _strip(v: Any) -> Any:
    return v.strip() if isinstance(v, str) else v


class _Base(BaseModel):
    model_config = {"str_strip_whitespace": True}


# ---------------------------------------------------------------- requests
class ProjectCreate(_Base):
    name: str = Field(min_length=2, max_length=60, pattern=_NAME_RE)
    description: str = Field(default="", max_length=2000)
    status: ProjectStatus = "active"
    start_date: Optional[date] = None
    due_date: Optional[date] = None

    @model_validator(mode="after")
    def _dates(self):
        if self.start_date and self.due_date and self.due_date < self.start_date:
            raise ValueError("due_date must not be before start_date")
        return self


class ProjectUpdate(_Base):
    description: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[ProjectStatus] = None
    start_date: Optional[date] = None
    due_date: Optional[date] = None


class FeatureCreate(_Base):
    name: str = Field(min_length=1, max_length=80)
    owner: Optional[AgentKey] = None
    progress: int = Field(default=0, ge=0, le=100)


class FeatureUpdate(_Base):
    progress: Optional[int] = Field(default=None, ge=0, le=100)
    owner: Optional[AgentKey] = None


class MilestoneCreate(_Base):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    due_date: Optional[date] = None


class MilestoneUpdate(_Base):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    due_date: Optional[date] = None
    status: Optional[MilestoneStatus] = None


class TaskCreate(_Base):
    project: str = Field(min_length=1, max_length=60)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    feature: Optional[str] = Field(default=None, max_length=80)
    milestone_id: Optional[int] = None
    status: TaskStatus = "todo"
    priority: Priority = "medium"
    assignee: Optional[AgentKey] = None
    due_date: Optional[date] = None


class TaskUpdate(_Base):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    feature: Optional[str] = Field(default=None, max_length=80)
    milestone_id: Optional[int] = None
    status: Optional[TaskStatus] = None
    priority: Optional[Priority] = None
    assignee: Optional[AgentKey] = None
    due_date: Optional[date] = None


class BlockerCreate(_Base):
    project: str = Field(min_length=1, max_length=60)
    description: str = Field(min_length=3, max_length=500)
    feature: Optional[str] = Field(default=None, max_length=80)
    task_id: Optional[int] = None
    severity: Priority = "medium"


class BlockerResolve(_Base):
    resolution: str = Field(default="", max_length=500)


class MeetingCreate(_Base):
    project: Optional[str] = Field(default=None, max_length=60)
    title: Optional[str] = Field(default=None, max_length=120)
    topic: str = Field(min_length=3, max_length=2000)
    participants: List[AgentKey] = Field(default_factory=list)
    turns: int = Field(default=DEFAULT_TURNS, ge=1, le=MAX_TURNS)
    auto_summary: bool = True

    @field_validator("project", "title")
    @classmethod
    def _blank_to_none(cls, v):
        return v or None


class ActionItemApprove(_Base):
    project: Optional[str] = Field(default=None, max_length=60)
    priority: Priority = "medium"
    due_date: Optional[date] = None


class SettingsUpdate(_Base):
    model: Optional[str] = Field(default=None, min_length=1, max_length=100)
    default_turns: Optional[int] = Field(default=None, ge=1, le=MAX_TURNS)


class InsightRequest(_Base):
    project: Optional[str] = Field(default=None, max_length=60)


# --------------------------------------------------------------- responses
class MilestoneOut(BaseModel):
    id: int
    project: str
    title: str
    description: str
    due_date: Optional[str]
    status: str
    created_at: str


class TaskOut(BaseModel):
    id: int
    project: str
    feature: Optional[str]
    milestone_id: Optional[int]
    milestone_title: Optional[str] = None
    title: str
    description: str
    status: str
    priority: str
    assignee: Optional[str]
    due_date: Optional[str]
    origin: str
    meeting_id: Optional[int]
    created_at: str
    updated_at: str
    completed_at: Optional[str]
    overdue: bool = False


class BlockerOut(BaseModel):
    id: int
    project: str
    feature: Optional[str]
    task_id: Optional[int]
    task_title: Optional[str] = None
    description: str
    severity: str
    status: str
    origin: str
    meeting_id: Optional[int]
    resolution: str
    created_at: str
    resolved_at: Optional[str]


class MessageOut(BaseModel):
    id: int
    seq: int
    speaker: str
    speaker_name: str
    speaker_role: str
    content: str
    created_at: str


class DecisionOut(BaseModel):
    id: int
    meeting_id: int
    text: str
    status: str
    created_at: str
    resolved_at: Optional[str]


class ActionItemOut(BaseModel):
    id: int
    meeting_id: int
    text: str
    role: Optional[str]
    status: str
    task_id: Optional[int]
    created_at: str
    resolved_at: Optional[str]


class SuggestionOut(BaseModel):
    id: int
    meeting_id: Optional[int]
    project: Optional[str]
    kind: str
    feature: str
    value: str
    source: str
    status: str
    created_at: str
    resolved_at: Optional[str]


class SummaryOut(BaseModel):
    objective: str
    key_points: List[str]
    contributions: Dict[str, str]
    unresolved: List[str]
    blockers: List[str]
    next_steps: List[str]
    generation: str
    model: Optional[str]
    generated_at: str


class MeetingOut(BaseModel):
    id: int
    project: Optional[str]
    title: str
    topic: str
    status: str
    participants: List[str]
    turns: int
    model: Optional[str]
    error: Optional[str]
    summary_status: str
    created_at: str
    ended_at: Optional[str]
    message_count: int = 0
    decision_count: int = 0
    action_item_count: int = 0
    messages: Optional[List[MessageOut]] = None
    summary: Optional[SummaryOut] = None
    decisions: Optional[List[DecisionOut]] = None
    action_items: Optional[List[ActionItemOut]] = None
    suggestions: Optional[List[SuggestionOut]] = None
