"""Operational metrics for the dashboard and feedback loop."""

from __future__ import annotations

from collections import Counter
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import ChatMessage, ChatSession, Feedback, IntentRecord, KnowledgeChunk, KnowledgeDocument
from ..schemas import MetricsOut
from .campus_intent import INTENT_LABELS
from .text import now_utc, strip_markdown, truncate

ANSWER_STATE_LABELS = {
    "sufficient": "依据充分",
    "condition_missing": "条件不足",
    "conflict": "依据冲突",
    "no_evidence": "未检索到依据",
}


def _percentile(values: list[int], fraction: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * fraction))))
    return int(ordered[index])


def build_metrics(db: Session) -> MetricsOut:
    sessions = int(db.execute(select(func.count(ChatSession.id))).scalar_one())
    messages = int(db.execute(select(func.count(ChatMessage.id))).scalar_one())
    documents = int(
        db.execute(select(func.count(KnowledgeDocument.id)).where(KnowledgeDocument.status == "已发布")).scalar_one()
    )
    if documents == 0:
        documents = int(db.execute(select(func.count(KnowledgeDocument.id))).scalar_one())
    chunks = int(db.execute(select(func.count(KnowledgeChunk.id))).scalar_one())
    feedback_rows = db.execute(select(Feedback)).scalars().all()
    positive = sum(1 for item in feedback_rows if item.rating > 0)
    negative = sum(1 for item in feedback_rows if item.rating < 0)
    total_feedback = positive + negative
    rate = round(positive / total_feedback, 3) if total_feedback else 0.0

    intent_counts = Counter(
        row[0] for row in db.execute(select(IntentRecord.intent)).all() if row[0]
    )
    intent_total = sum(intent_counts.values()) or 1
    intents = [
        {
            "intent": intent,
            "label": INTENT_LABELS.get(intent, intent),
            "count": count,
            "share": round(count / intent_total, 3),
        }
        for intent, count in intent_counts.most_common()
    ]

    assistant_rows = db.execute(
        select(ChatMessage).where(ChatMessage.role == "assistant").order_by(ChatMessage.id.desc()).limit(500)
    ).scalars().all()
    latencies = [int(row.latency_ms) for row in assistant_rows if row.latency_ms is not None]
    needs_human_rows = [row for row in assistant_rows if row.needs_human]
    needs_human = int(
        db.execute(
            select(func.count(ChatMessage.id)).where(
                ChatMessage.role == "assistant", ChatMessage.needs_human.is_(True)
            )
        ).scalar_one()
    )

    session_map: dict[int, ChatSession] = {}
    recent_needs_human = []
    for row in needs_human_rows[:8]:
        session = session_map.get(row.session_id)
        if session is None:
            session = db.get(ChatSession, row.session_id)
            if session is not None:
                session_map[row.session_id] = session
        recent_needs_human.append(
            {
                "message_id": row.id,
                "session_id": session.public_id if session else "",
                "title": session.title if session else "",
                "intent": row.intent,
                "intent_label": row.intent_label or INTENT_LABELS.get(row.intent or "", ""),
                "content": truncate(strip_markdown(row.content), 160),
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
        )

    cutoff = now_utc() - timedelta(days=7)
    daily_counts: Counter[str] = Counter()
    for session in db.execute(select(ChatSession).where(ChatSession.created_at >= cutoff)).scalars().all():
        key = session.created_at.strftime("%Y-%m-%d") if session.created_at else ""
        if key:
            daily_counts[key] += 1
    for offset in range(6, -1, -1):
        key = (now_utc() - timedelta(days=offset)).strftime("%Y-%m-%d")
        daily_counts.setdefault(key, 0)
    daily = [{"date": key, "sessions": daily_counts[key]} for key in sorted(daily_counts)]

    recent_feedback = []
    feedback_query = (
        db.execute(
            select(Feedback, ChatMessage, ChatSession)
            .join(ChatMessage, Feedback.message_id == ChatMessage.id)
            .join(ChatSession, Feedback.session_id == ChatSession.id)
            .order_by(Feedback.id.desc())
            .limit(10)
        ).all()
    )
    for feedback, message, session in feedback_query:
        recent_feedback.append(
            {
                "id": feedback.id,
                "rating": feedback.rating,
                "reason": feedback.reason,
                "comment": feedback.comment,
                "session_id": session.public_id,
                "message": truncate(strip_markdown(message.content), 120),
                "created_at": feedback.created_at.isoformat() if feedback.created_at else None,
            }
        )

    answer_state_counts = Counter((row.answer_state or "sufficient") for row in assistant_rows)
    state_total = sum(answer_state_counts.values()) or 1
    answer_states = [
        {
            "state": state,
            "label": ANSWER_STATE_LABELS.get(state, state),
            "count": count,
            "share": round(count / state_total, 3),
        }
        for state, count in answer_state_counts.most_common()
    ]

    model_groups: dict[str, list[ChatMessage]] = {}
    for row in assistant_rows:
        model_groups.setdefault(row.model or "unknown", []).append(row)
    models = []
    for model, rows in sorted(model_groups.items(), key=lambda item: len(item[1]), reverse=True):
        model_latencies = [int(row.latency_ms) for row in rows if row.latency_ms is not None]
        temps = [float(row.temperature) for row in rows if row.temperature is not None]
        models.append(
            {
                "model": model,
                "count": len(rows),
                "avg_latency_ms": int(sum(model_latencies) / len(model_latencies)) if model_latencies else 0,
                "avg_temperature": round(sum(temps) / len(temps), 2) if temps else None,
            }
        )

    temperature_buckets = [
        ("0.0–0.3（稳定）", 0.0, 0.3),
        ("0.4–0.7（平衡）", 0.3, 0.7),
        ("0.8–1.5（发散）", 0.7, 1.51),
    ]
    temperatures = []
    for label, low, high in temperature_buckets:
        rows = [row for row in assistant_rows if row.temperature is not None and low <= float(row.temperature) < high]
        rows_latency = [int(row.latency_ms) for row in rows if row.latency_ms is not None]
        temperatures.append(
            {
                "label": label,
                "count": len(rows),
                "avg_latency_ms": int(sum(rows_latency) / len(rows_latency)) if rows_latency else 0,
            }
        )

    return MetricsOut(
        totals={
            "sessions": sessions,
            "messages": messages,
            "documents": documents,
            "chunks": chunks,
            "feedback": total_feedback,
        },
        satisfaction={"positive": positive, "negative": negative, "rate": rate},
        intents=intents,
        latency={"avg_ms": int(sum(latencies) / len(latencies)) if latencies else 0, "p95_ms": _percentile(latencies, 0.95)},
        needs_human=needs_human,
        recent_needs_human=recent_needs_human,
        daily=daily,
        recent_feedback=recent_feedback,
        answer_states=answer_states,
        models=models,
        temperatures=temperatures,
    )
