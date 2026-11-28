"""Campus turn orchestration: LangGraph answer -> SSE -> MySQL persistence."""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass
from typing import Any, Iterator

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import ChatMessage, ChatSession, IntentRecord, MessageCitation
from ..schemas import ChatRequest, CitationOut
from .campus_intent import followups_for, intent_for_category
from .campus_service import CampusAnswer, CampusService
from .model_registry import ModelProfile, ModelRegistry
from .text import message_preview, now_utc, public_id, truncate

EVIDENCE_RE = re.compile(r"\[([EC])(\d{1,2})\]")


@dataclass
class PreparedCampusTurn:
    db: Session
    request: ChatRequest
    session: ChatSession
    user_message: ChatMessage
    history: list[dict[str, str]]
    profile: ModelProfile
    temperature: float
    request_id: str
    started_at: float


class CampusAgentService:
    def __init__(
        self,
        settings: Settings,
        db,
        campus: CampusService,
        registry: ModelRegistry,
        chunk_map: dict[str, int] | None = None,
    ):
        self.settings = settings
        self.db = db
        self.campus = campus
        self.registry = registry
        self.chunk_map = chunk_map if chunk_map is not None else {}

    def _resolve_session(self, db: Session, request: ChatRequest) -> tuple[ChatSession, bool]:
        session = None
        if request.session_id:
            session = db.execute(
                select(ChatSession).where(ChatSession.public_id == request.session_id)
            ).scalar_one_or_none()
        if session is not None:
            return session, False
        session = ChatSession(
            public_id=public_id("campus"),
            user_id=(request.user_id or "anonymous")[:64],
            title=truncate(message_preview(request.message, self.settings.session_title_chars), 160) or "校园问答",
            channel=(request.channel or "web")[:32],
            message_count=0,
            extra={"role": request.role, "campus": request.campus, "audience": request.audience},
        )
        db.add(session)
        db.flush()
        return session, True

    def _history(self, db: Session, session: ChatSession) -> list[dict[str, str]]:
        rows = db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session.id)
            .order_by(ChatMessage.id.desc())
            .limit(max(4, self.settings.history_messages))
        ).scalars().all()
        rows = list(reversed(rows))
        pairs: list[dict[str, str]] = []
        pending_question: str | None = None
        for row in rows:
            if row.role == "user":
                pending_question = row.content
            elif row.role == "assistant" and pending_question:
                pairs.append({"question": truncate(pending_question, 1000), "answer": truncate(row.content, 1200)})
                pending_question = None
        return pairs[-5:]

    def _prepare(self, db: Session, request: ChatRequest) -> PreparedCampusTurn:
        message = request.message.strip()
        if not message:
            raise ValueError("message must not be blank")
        if len(message) > self.settings.max_message_chars:
            raise ValueError(f"message is longer than {self.settings.max_message_chars} characters")
        session, _ = self._resolve_session(db, request)
        history = self._history(db, session)
        profile = self.registry.get(request.model)
        default_temperature = profile.default_temperature
        if request.model == "mock":
            default_temperature = 0.1
        temperature = request.temperature
        if temperature is None:
            temperature = default_temperature
        temperature = round(max(0.0, min(1.5, float(temperature))), 2)

        user_message = ChatMessage(
            session_id=session.id,
            role="user",
            content=message,
            intent=None,
            confidence=None,
            request_id=f"req_{uuid.uuid4().hex[:20]}",
        )
        db.add(user_message)
        session.message_count = int(session.message_count or 0) + 1
        session.updated_at = now_utc()
        db.commit()
        db.refresh(user_message)
        db.refresh(session)
        return PreparedCampusTurn(
            db=db,
            request=request,
            session=session,
            user_message=user_message,
            history=history,
            profile=profile,
            temperature=temperature,
            request_id=user_message.request_id or "",
            started_at=time.perf_counter(),
        )

    # -- citation conversion ------------------------------------------
    def _citations(self, answer: CampusAnswer) -> tuple[list[dict[str, Any]], bool, str]:
        sources = list(answer.sources)
        used_markers = [f"{letter}{number}" for letter, number in EVIDENCE_RE.findall(answer.answer)]
        selected_raw: list[str] = []
        if used_markers:
            for marker in used_markers:
                if marker not in selected_raw:
                    selected_raw.append(marker)
        else:
            for index, source in enumerate(sources, start=1):
                raw_id = str(source.get("id") or f"E{index}")
                selected_raw.append(raw_id)

        source_by_marker: dict[str, dict[str, Any]] = {}
        for index, source in enumerate(sources, start=1):
            raw_id = str(source.get("id") or f"E{index}")
            source_by_marker.setdefault(raw_id, source)

        mapping: dict[str, int] = {}
        citations: list[dict[str, Any]] = []
        for marker in selected_raw:
            source = source_by_marker.get(marker)
            if not source:
                continue
            new_marker = len(citations) + 1
            mapping[marker] = new_marker
            chunk_key = source.get("chunk_key")
            citation = CitationOut(
                marker=new_marker,
                chunk_id=self.chunk_map.get(chunk_key) if chunk_key else None,
                document_id=None,
                title=source.get("name") or "校园制度",
                heading=source.get("article") or None,
                snippet=truncate(source.get("snippet") or "", 360),
                source_url=source.get("url") or None,
                source_type=source.get("type") or "document",
                category=source.get("category") or "",
                score=0.0,
                chunk_key=chunk_key,
                article=source.get("article"),
                doc_no=source.get("doc_no"),
                version=source.get("version"),
                dept=source.get("dept"),
                status=source.get("status"),
                effective_from=source.get("effective_from"),
                effective_to=source.get("effective_to"),
                scope_campus=source.get("scope_campus") or [],
                scope_audience=source.get("scope_audience") or [],
                allowed_roles=source.get("allowed_roles") or [],
                verified_at=source.get("verified_at"),
            )
            citations.append(citation.model_dump())

        answer_text = EVIDENCE_RE.sub(
            lambda match: f"[{mapping[f'{match.group(1)}{match.group(2)}']}]"
            if f"{match.group(1)}{match.group(2)}" in mapping
            else "",
            answer.answer,
        )
        return citations, bool(not used_markers and sources), answer_text

    def _intent(self, answer: CampusAnswer) -> tuple[str, str]:
        category = str((answer.understanding or {}).get("category") or "")
        return intent_for_category(category, answer.question)

    # -- streaming turn ------------------------------------------------
    def stream_turn(self, request: ChatRequest) -> Iterator[tuple[str, dict[str, Any]]]:
        with self.db.session() as db:
            try:
                prepared = self._prepare(db, request)
            except Exception as exc:
                yield "error", {"code": "TURN_PREPARE_FAILED", "message": str(exc)[:400]}
                return

            yield "meta", {
                "session_id": prepared.session.public_id,
                "turn_id": prepared.request_id,
                "user_message_id": prepared.user_message.id,
                "model": prepared.profile.model,
                "model_id": prepared.profile.id,
                "mode": prepared.profile.provider,
                "temperature": prepared.temperature,
                "role": prepared.request.role,
                "campus": prepared.request.campus,
                "audience": prepared.request.audience,
                "engine": "LangGraph",
            }

            answer: CampusAnswer | None = None
            try:
                for event, data in self.campus.stream(
                    prepared.request.message,
                    prepared.history,
                    profile=prepared.profile,
                    temperature=prepared.temperature,
                    role=prepared.request.role,
                    campus=prepared.request.campus,
                    audience=prepared.request.audience,
                    year=prepared.request.year,
                ):
                    if event == "node":
                        yield "graph", data
                    elif event == "done":
                        answer = data["answer"]
            except Exception as exc:
                yield "error", {"code": "CAMPUS_AGENT_FAILED", "message": str(exc)[:600]}
                return

            if answer is None:
                yield "error", {"code": "CAMPUS_AGENT_EMPTY", "message": "Agent 没有返回结果"}
                return

            intent_key, intent_label = self._intent(answer)
            yield "intent", {
                "intent": intent_key,
                "label": intent_label,
                "confidence": 0.9 if answer.state.value == "依据充分" else 0.55,
                "method": "rules+graph",
            }

            citations, citation_fallback, answer_text = self._citations(answer)
            for index in range(0, len(answer_text), 16):
                yield "delta", {"text": answer_text[index : index + 16]}

            confidence = {
                "依据充分": 0.92,
                "条件不足": 0.55,
                "依据冲突": 0.45,
                "未检索到依据": 0.25,
            }.get(answer.state.value, 0.4)
            if len(citations) >= 2:
                confidence = min(0.98, confidence + 0.03)
            needs_human = answer.state.value != "依据充分" or not citations
            followups = followups_for(intent_key)
            latency_ms = int((time.perf_counter() - prepared.started_at) * 1000)

            structured = {
                "answer": answer_text,
                "answer_state": answer.state.code,
                "answer_state_label": answer.state.value,
                "intent": {"intent": intent_key, "label": intent_label, "confidence": confidence, "method": "rules+graph"},
                "aspects": [answer.state.value],
                "citations": citations,
                "sources": answer.sources,
                "followups": followups,
                "needs_human": needs_human,
                "confidence": confidence,
                "citation_fallback": citation_fallback,
                "missing": answer.missing,
                "conflict": answer.conflict,
                "trace": answer.trace,
                "understanding": answer.understanding,
                "engine": "LangGraph",
                "model": prepared.profile.model,
                "model_id": prepared.profile.id,
                "temperature": prepared.temperature,
                "role": prepared.request.role,
                "campus": prepared.request.campus,
                "audience": prepared.request.audience,
                "latency_ms": latency_ms,
            }

            assistant = ChatMessage(
                session_id=prepared.session.id,
                role="assistant",
                content=answer_text,
                intent=intent_key,
                intent_label=intent_label,
                confidence=confidence,
                structured=structured,
                citations=citations,
                needs_human=needs_human,
                answer_state=answer.state.code,
                temperature=prepared.temperature,
                latency_ms=latency_ms,
                model=prepared.profile.model,
                request_id=prepared.request_id,
            )
            prepared.db.add(assistant)
            prepared.db.flush()
            for citation in citations:
                prepared.db.add(
                    MessageCitation(
                        message_id=assistant.id,
                        chunk_id=citation.get("chunk_id"),
                        document_id=citation.get("document_id"),
                        marker=int(citation.get("marker", 1)),
                        score=float(citation.get("score", 0.0)),
                        snippet=str(citation.get("snippet", ""))[:800],
                    )
                )
            prepared.db.add(
                IntentRecord(
                    session_id=prepared.session.id,
                    message_id=prepared.user_message.id,
                    intent=intent_key,
                    label=intent_label,
                    confidence=confidence,
                    method="rules+langgraph",
                    reason=str((answer.understanding or {}).get("category") or "")[:200],
                )
            )
            prepared.session.message_count = int(prepared.session.message_count or 0) + 1
            prepared.session.updated_at = now_utc()
            prepared.db.commit()
            prepared.db.refresh(assistant)

            yield "citations", {"citations": citations}
            yield "structured", structured
            yield "done", {
                "session_id": prepared.session.public_id,
                "message_id": assistant.id,
                "latency_ms": latency_ms,
                "needs_human": needs_human,
                "answer_state": answer.state.code,
            }

    def chat_once(self, request: ChatRequest) -> dict[str, Any]:
        collected: dict[str, Any] = {"answer": "", "meta": {}, "intent": {}, "structured": {}, "done": {}}
        for event, data in self.stream_turn(request):
            if event == "delta":
                collected["answer"] += data.get("text", "")
            elif event in {"meta", "intent", "structured", "done"}:
                collected[event] = data
            elif event == "error":
                raise RuntimeError(data.get("message", "对话失败"))
        structured = collected["structured"] or {}
        done = collected["done"] or {}
        meta = collected["meta"] or {}
        return {
            "session_id": done.get("session_id", meta.get("session_id", "")),
            "message_id": done.get("message_id", 0),
            "answer": structured.get("answer", collected["answer"]),
            "intent": collected["intent"] or {"intent": "other", "label": "其他咨询", "confidence": 0.4, "method": "rules"},
            "citations": structured.get("citations", []),
            "followups": structured.get("followups", []),
            "needs_human": bool(done.get("needs_human") or structured.get("needs_human")),
            "confidence": float(structured.get("confidence", 0.4)),
            "latency_ms": int(done.get("latency_ms", 0)),
            "model": meta.get("model", ""),
            "mode": meta.get("mode", "mock"),
            "model_id": meta.get("model_id", "mock"),
            "temperature": float(meta.get("temperature", 0.2)),
            "answer_state": done.get("answer_state", structured.get("answer_state", "no_evidence")),
            "answer_state_label": structured.get("answer_state_label", "未检索到依据"),
            "trace": structured.get("trace", []),
            "missing": structured.get("missing", []),
            "conflict": structured.get("conflict", ""),
            "structured": structured,
            "aspects": structured.get("aspects", []),
            "role": meta.get("role", "师生用户"),
            "campus": meta.get("campus", ""),
            "audience": meta.get("audience", "本科生"),
        }
