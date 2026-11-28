"""Operational dashboard endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ChatMessage, ChatSession, Feedback
from ..schemas import MetricsOut
from ..services.metrics import build_metrics
from ..services.text import truncate
from .deps import get_db

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/metrics", response_model=MetricsOut, summary="Intent, feedback and latency metrics")
def metrics(db: Session = Depends(get_db)) -> MetricsOut:
    return build_metrics(db)


@router.get("/feedback", summary="Recent feedback records")
def recent_feedback(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.execute(
        select(Feedback, ChatMessage, ChatSession)
        .join(ChatMessage, Feedback.message_id == ChatMessage.id)
        .join(ChatSession, Feedback.session_id == ChatSession.id)
        .order_by(Feedback.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": feedback.id,
            "rating": feedback.rating,
            "reason": feedback.reason,
            "comment": feedback.comment,
            "created_at": feedback.created_at.isoformat() if feedback.created_at else None,
            "session_id": session.public_id,
            "session_title": session.title,
            "message": truncate(message.content, 300),
            "intent": message.intent,
        }
        for feedback, message, session in rows
    ]
