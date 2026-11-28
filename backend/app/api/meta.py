"""Health, capability metadata and model/temperature options."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..campus_core.domain.models import Role
from ..config import Settings
from ..models import ChatMessage, ChatSession
from ..schemas import HealthOut, IntentOption, MetaOut, SuggestedQuestion
from ..services.campus_intent import INTENT_OPTIONS, SUGGESTED_QUESTIONS
from .deps import get_db, get_settings

router = APIRouter(prefix="/api", tags=["meta"])

NOTICE = "知识库为校园制度示例文档，仅用于验证交互、版本过滤与检索，不代表西藏大学实际现行规定；请以学校官方文件为准。"


@router.get("/health", response_model=HealthOut, summary="Health and knowledge statistics")
def health(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthOut:
    database_ok = True
    try:
        request.app.state.db.ping()
    except Exception:
        database_ok = False
    campus = request.app.state.campus
    registry = request.app.state.registry
    profile = registry.get(None)
    sessions = int(db.execute(select(func.count(ChatSession.id))).scalar_one())
    messages = int(db.execute(select(func.count(ChatMessage.id))).scalar_one())
    stats = campus.stats
    return HealthOut(
        ok=database_ok,
        app=settings.app_name,
        version=settings.app_version,
        env=settings.env,
        database="ok" if database_ok else "unavailable",
        llm_mode=profile.provider,
        model=profile.model,
        documents=int(stats["published"]),
        chunks=int(stats["chunks"]),
        sessions=sessions,
        messages=messages,
    )


@router.get("/meta", response_model=MetaOut, summary="Branding, roles and client capabilities")
def meta(request: Request, settings: Settings = Depends(get_settings)) -> MetaOut:
    registry = request.app.state.registry
    profile = registry.get(None)
    return MetaOut(
        app_name=settings.app_name,
        brand=settings.course_brand,
        version=settings.app_version,
        llm_mode=profile.provider,
        model=profile.model,
        course_brand=settings.course_brand,
        support_email=settings.support_email,
        support_phone=settings.support_phone,
        suggested_questions=[SuggestedQuestion(**item) for item in SUGGESTED_QUESTIONS],
        intents=[IntentOption(**item) for item in INTENT_OPTIONS],
        admin_enabled=not bool(settings.admin_token),
        embedding_enabled=False,
        notice=NOTICE,
        roles=[role.value for role in Role],
        campuses=["新校区", "老校区", "全校"],
        audiences=["本科生", "研究生", "教职工", "全体"],
        default_model=registry.default_id,
        models=registry.public()["models"],
        temperature=registry.public()["temperature"],
    )


@router.get("/models", summary="Selectable models and temperature guidance")
def models(request: Request) -> dict:
    return request.app.state.registry.public()


@router.get("/intents", response_model=list[IntentOption], summary="Supported intent labels")
def intents() -> list[IntentOption]:
    return [IntentOption(**item) for item in INTENT_OPTIONS]
