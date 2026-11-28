"""Conversation history and feedback endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ChatMessage, ChatSession, Feedback
from ..schemas import CitationOut, FeedbackIn, FeedbackOut, MessageOut, SessionDetail, SessionSummary
from ..services.text import message_preview, truncate
from .deps import get_db

router = APIRouter(prefix="/api", tags=["sessions"])


def _feedback_out(feedback: Feedback | None) -> FeedbackOut | None:
    if feedback is None:
        return None
    return FeedbackOut(
        id=feedback.id,
        message_id=feedback.message_id,
        rating=feedback.rating,
        reason=feedback.reason,
        comment=feedback.comment,
        created_at=feedback.created_at,
    )


def _citations(raw: list | None) -> list[CitationOut]:
    if not raw:
        return []
    results = []
    for item in raw:
        try:
            results.append(CitationOut(**item))
        except Exception:
            continue
    return results


def _message_out(message: ChatMessage, feedback: Feedback | None = None) -> MessageOut:
    return MessageOut(
        id=message.id,
        role=message.role,
        content=message.content,
        intent=message.intent,
        intent_label=message.intent_label,
        confidence=message.confidence,
        structured=message.structured,
        citations=_citations(message.citations),
        needs_human=bool(message.needs_human),
        created_at=message.created_at,
        feedback=_feedback_out(feedback),
    )


def _summary(session: ChatSession, last_message: str = "") -> SessionSummary:
    return SessionSummary(
        public_id=session.public_id,
        title=session.title,
        message_count=int(session.message_count or 0),
        created_at=session.created_at,
        updated_at=session.updated_at,
        last_message=last_message,
    )


@router.get("/sessions", response_model=list[SessionSummary], summary="List conversations")
def list_sessions(
    user_id: str = Query(default="anonymous", max_length=64),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> list[SessionSummary]:
    statement = select(ChatSession).order_by(ChatSession.updated_at.desc()).limit(limit)
    if user_id and user_id != "all":
        statement = statement.where(ChatSession.user_id == user_id)
    sessions = db.execute(statement).scalars().all()
    result = []
    for session in sessions:
        last = db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session.id)
            .order_by(ChatMessage.id.desc())
            .limit(1)
        ).scalar_one_or_none()
        result.append(_summary(session, truncate(last.content, 80) if last else ""))
    return result


@router.get("/sessions/{public_id}", response_model=SessionDetail, summary="Read one conversation")
def get_session(public_id: str, db: Session = Depends(get_db)) -> SessionDetail:
    session = db.execute(select(ChatSession).where(ChatSession.public_id == public_id)).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="session not found")
    messages = db.execute(
        select(ChatMessage).where(ChatMessage.session_id == session.id).order_by(ChatMessage.id.asc())
    ).scalars().all()
    feedback_map = {
        item.message_id: item
        for item in db.execute(
            select(Feedback).where(Feedback.session_id == session.id)
        ).scalars().all()
    }
    summary = _summary(session, truncate(messages[-1].content, 80) if messages else "")
    return SessionDetail(
        **summary.model_dump(),
        messages=[_message_out(message, feedback_map.get(message.id)) for message in messages],
    )


@router.delete("/sessions/{public_id}", summary="Delete one conversation")
def delete_session(public_id: str, db: Session = Depends(get_db)) -> dict:
    session = db.execute(select(ChatSession).where(ChatSession.public_id == public_id)).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="session not found")
    db.delete(session)
    db.commit()
    return {"ok": True}


@router.post("/messages/{message_id}/feedback", response_model=FeedbackOut, summary="Submit or update feedback")
def submit_feedback(message_id: int, payload: FeedbackIn, db: Session = Depends(get_db)) -> FeedbackOut:
    message = db.get(ChatMessage, message_id)
    if message is None:
        raise HTTPException(status_code=404, detail="message not found")
    if message.role != "assistant":
        raise HTTPException(status_code=400, detail="feedback can only target an assistant message")
    feedback = db.execute(select(Feedback).where(Feedback.message_id == message_id)).scalar_one_or_none()
    if feedback is None:
        feedback = Feedback(
            message_id=message.id,
            session_id=message.session_id,
            rating=payload.rating,
            reason=payload.reason,
            comment=payload.comment,
        )
        db.add(feedback)
    else:
        feedback.rating = payload.rating
        feedback.reason = payload.reason
        feedback.comment = payload.comment
    db.commit()
    db.refresh(feedback)
    return FeedbackOut(
        id=feedback.id,
        message_id=feedback.message_id,
        rating=feedback.rating,
        reason=feedback.reason,
        comment=feedback.comment,
        created_at=feedback.created_at,
    )
