"""Tasks and blockers."""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response

from db import Database
from server.deps import get_db
from server.schemas import (
    AgentKey, BlockerCreate, BlockerOut, BlockerResolve, Priority, TaskCreate, TaskOut, TaskStatus, TaskUpdate,
)
from server.services import blockers as blocker_svc
from server.services import tasks as task_svc

router = APIRouter(prefix="/api", tags=["tasks"])


@router.get("/tasks", response_model=List[TaskOut])
def list_tasks(project: Optional[str] = None, status: Optional[TaskStatus] = None,
               priority: Optional[Priority] = None, assignee: Optional[str] = None,
               q: Optional[str] = Query(None, max_length=100), overdue: Optional[bool] = None,
               milestone_id: Optional[int] = None, db: Database = Depends(get_db)):
    if assignee and assignee != "unassigned" and assignee not in AgentKey.__args__:
        assignee = "__none__"
    return task_svc.list_tasks(db, project, status, priority, assignee, q, overdue, milestone_id)


@router.post("/tasks", status_code=201, response_model=TaskOut)
def create_task(body: TaskCreate, db: Database = Depends(get_db)):
    return task_svc.create_task(db, body)


@router.get("/tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: int, db: Database = Depends(get_db)):
    return task_svc.get_task(db, task_id)


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(task_id: int, body: TaskUpdate, db: Database = Depends(get_db)):
    return task_svc.update_task(db, task_id, body)


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, db: Database = Depends(get_db)) -> Response:
    task_svc.delete_task(db, task_id)
    return Response(status_code=204)


@router.get("/blockers", response_model=List[BlockerOut])
def list_blockers(project: Optional[str] = None, status: Optional[str] = Query(None, pattern="^(active|resolved)$"),
                  severity: Optional[Priority] = None, feature: Optional[str] = None,
                  q: Optional[str] = Query(None, max_length=100), db: Database = Depends(get_db)):
    return blocker_svc.list_blockers(db, project, status, severity, feature, q)


@router.post("/blockers", status_code=201, response_model=BlockerOut)
def create_blocker(body: BlockerCreate, db: Database = Depends(get_db)):
    return blocker_svc.create_blocker(db, body)


@router.post("/blockers/{blocker_id}/resolve", response_model=BlockerOut)
def resolve_blocker(blocker_id: int, body: BlockerResolve, db: Database = Depends(get_db)):
    return blocker_svc.resolve_blocker(db, blocker_id, body)


@router.post("/blockers/{blocker_id}/reopen", response_model=BlockerOut)
def reopen_blocker(blocker_id: int, db: Database = Depends(get_db)):
    return blocker_svc.reopen_blocker(db, blocker_id)
