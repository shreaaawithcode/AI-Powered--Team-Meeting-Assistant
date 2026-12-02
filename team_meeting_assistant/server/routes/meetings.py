"""Meetings, summaries and the approval workflow for AI suggestions."""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Request

from db import Database
from server.deps import get_db
from server.schemas import (
    ActionItemApprove, ActionItemOut, DecisionOut, MeetingCreate, MeetingOut, SuggestionOut,
)
from server.services import meetings as svc

router = APIRouter(prefix="/api", tags=["meetings"])


def _manager(request: Request) -> svc.MeetingManager:
    return request.app.state.meetings


@router.post("/meetings", status_code=201, response_model=MeetingOut)
def start_meeting(body: MeetingCreate, request: Request, db: Database = Depends(get_db)):
    return _manager(request).start(db, body)


@router.get("/meetings", response_model=List[MeetingOut])
def list_meetings(project: Optional[str] = None,
                  status: Optional[str] = Query(None, pattern="^(running|completed|stopped|failed)$"),
                  q: Optional[str] = Query(None, max_length=100), db: Database = Depends(get_db)):
    return svc.list_meetings(db, project, status, q)


@router.get("/meetings/{meeting_id}", response_model=MeetingOut)
def get_meeting(meeting_id: int, after: int = Query(-1, description="only messages with seq > after"),
                db: Database = Depends(get_db)):
    return svc.get_meeting(db, meeting_id, after)


@router.post("/meetings/{meeting_id}/stop", response_model=MeetingOut)
def stop_meeting(meeting_id: int, request: Request, db: Database = Depends(get_db)):
    return _manager(request).stop(db, meeting_id)


@router.post("/meetings/{meeting_id}/summary", response_model=MeetingOut)
def regenerate_summary(meeting_id: int, request: Request, db: Database = Depends(get_db)):
    return _manager(request).regenerate_summary(db, meeting_id)


@router.post("/decisions/{decision_id}/approve", response_model=DecisionOut)
def approve_decision(decision_id: int, db: Database = Depends(get_db)):
    return svc.resolve_decision(db, decision_id, True)


@router.post("/decisions/{decision_id}/reject", response_model=DecisionOut)
def reject_decision(decision_id: int, db: Database = Depends(get_db)):
    return svc.resolve_decision(db, decision_id, False)


@router.post("/action-items/{item_id}/approve", response_model=ActionItemOut)
def approve_action_item(item_id: int, body: Optional[ActionItemApprove] = None,
                        db: Database = Depends(get_db)):
    return svc.resolve_action_item(db, item_id, True, body)


@router.post("/action-items/{item_id}/reject", response_model=ActionItemOut)
def reject_action_item(item_id: int, db: Database = Depends(get_db)):
    return svc.resolve_action_item(db, item_id, False)


@router.get("/suggestions", response_model=List[SuggestionOut])
def list_suggestions(status: Optional[str] = Query("pending", pattern="^(pending|approved|rejected)$"),
                     meeting_id: Optional[int] = None, db: Database = Depends(get_db)):
    return svc.list_suggestions(db, status, meeting_id)


@router.post("/suggestions/{suggestion_id}/approve", response_model=SuggestionOut)
def approve_suggestion(suggestion_id: int, db: Database = Depends(get_db)):
    return svc.resolve_suggestion(db, suggestion_id, True)


@router.post("/suggestions/{suggestion_id}/reject", response_model=SuggestionOut)
def reject_suggestion(suggestion_id: int, db: Database = Depends(get_db)):
    return svc.resolve_suggestion(db, suggestion_id, False)
