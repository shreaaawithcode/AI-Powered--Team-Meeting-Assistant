"""Projects, features and milestones."""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query

from db import Database
from server.deps import get_db
from server.schemas import (
    FeatureCreate, FeatureUpdate, MilestoneCreate, MilestoneOut, MilestoneUpdate,
    ProjectCreate, ProjectUpdate,
)
from server.services import projects as svc

router = APIRouter(prefix="/api", tags=["projects"])


@router.get("/projects")
def list_projects(include_archived: bool = False, q: Optional[str] = Query(None, max_length=100),
                  db: Database = Depends(get_db)) -> List[Dict[str, Any]]:
    return svc.list_projects(db, include_archived, q)


@router.post("/projects", status_code=201)
def create_project(body: ProjectCreate, db: Database = Depends(get_db)) -> Dict[str, Any]:
    return svc.create_project(db, body)


@router.get("/projects/{name}")
def get_project(name: str, db: Database = Depends(get_db)) -> Dict[str, Any]:
    return svc.get_project(db, name)


@router.patch("/projects/{name}")
def update_project(name: str, body: ProjectUpdate, db: Database = Depends(get_db)) -> Dict[str, Any]:
    return svc.update_project(db, name, body)


@router.post("/projects/{name}/features", status_code=201)
def create_feature(name: str, body: FeatureCreate, db: Database = Depends(get_db)) -> Dict[str, Any]:
    return svc.create_feature(db, name, body)


@router.patch("/projects/{name}/features/{feature}")
def update_feature(name: str, feature: str, body: FeatureUpdate,
                   db: Database = Depends(get_db)) -> Dict[str, Any]:
    return svc.update_feature(db, name, feature, body)


@router.get("/projects/{name}/milestones", response_model=List[MilestoneOut])
def list_milestones(name: str, db: Database = Depends(get_db)):
    svc.require_project(db, name)
    return svc.list_milestones(db, name)


@router.post("/projects/{name}/milestones", status_code=201, response_model=MilestoneOut)
def create_milestone(name: str, body: MilestoneCreate, db: Database = Depends(get_db)):
    return svc.create_milestone(db, name, body)


@router.patch("/milestones/{milestone_id}", response_model=MilestoneOut)
def update_milestone(milestone_id: int, body: MilestoneUpdate, db: Database = Depends(get_db)):
    return svc.update_milestone(db, milestone_id, body)
