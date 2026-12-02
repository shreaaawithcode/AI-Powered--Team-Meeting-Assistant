"""Team, insights, analytics and dashboard."""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Request

from db import Database
from server.deps import get_db
from server.errors import Unavailable
from server.schemas import InsightRequest
from server.services import analytics, dashboard, insights, settings as settings_svc, team

router = APIRouter(prefix="/api", tags=["insights"])


@router.get("/dashboard")
def get_dashboard(db: Database = Depends(get_db)) -> Dict[str, Any]:
    return dashboard.build(db)


@router.get("/team")
def list_team(db: Database = Depends(get_db)) -> List[Dict[str, Any]]:
    return team.list_team(db)


@router.get("/team/{key}")
def get_team_member(key: str, db: Database = Depends(get_db)) -> Dict[str, Any]:
    return team.profile(db, key)


@router.get("/analytics")
def get_analytics(days: int = Query(30, ge=7, le=180), project: Optional[str] = None,
                  db: Database = Depends(get_db)) -> Dict[str, Any]:
    return analytics.compute(db, days, project)


@router.get("/insights")
def get_insights(project: Optional[str] = None, db: Database = Depends(get_db)) -> Dict[str, Any]:
    return insights.get_insights(db, project)


@router.post("/insights/ai")
def generate_ai_insights(request: Request, body: InsightRequest = InsightRequest(),
                         db: Database = Depends(get_db)) -> Dict[str, Any]:
    status = request.app.state.ollama_probe()
    if not status["ok"]:
        raise Unavailable(status["error"], code="ollama_unavailable")
    model = settings_svc.current_model(db)
    try:
        llm = request.app.state.llm_factory(model, json_mode=True)
        return insights.generate_ai_suggestions(db, llm, model, body.project)
    except Unavailable:
        raise
    except Exception as exc:
        from server.services.meetings import explain_llm_error
        raise Unavailable("AI suggestions failed: " + explain_llm_error(exc, model), code="llm_failed")
