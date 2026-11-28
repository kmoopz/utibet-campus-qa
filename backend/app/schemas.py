"""Pydantic request/response contracts shared by the API and the Vue client."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer


class UTCModel(BaseModel):
    """Serialize SQLAlchemy naive UTC datetimes with an explicit UTC offset."""

    @field_serializer("created_at", "updated_at", check_fields=False)
    def _serialize_datetime(self, value: datetime | None):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()


class CitationOut(BaseModel):
    marker: int
    chunk_id: int | None = None
    document_id: int | None = None
    title: str = ""
    heading: str | None = None
    snippet: str = ""
    source_url: str | None = None
    source_type: str = "seed"
    category: str = ""
    score: float = 0.0
    chunk_key: str | None = None
    article: str | None = None
    doc_no: str | None = None
    version: str | None = None
    dept: str | None = None
    status: str | None = None
    effective_from: str | None = None
    effective_to: str | None = None
    scope_campus: list[str] = Field(default_factory=list)
    scope_audience: list[str] = Field(default_factory=list)
    allowed_roles: list[str] = Field(default_factory=list)
    verified_at: str | None = None


class IntentOut(BaseModel):
    intent: str
    label: str
    confidence: float = 0.0
    method: str = "rules"


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    message: str = Field(min_length=1, max_length=8000)
    session_id: str | None = Field(default=None, max_length=64)
    user_id: str = Field(default="anonymous", max_length=64)
    channel: str = Field(default="web", max_length=32)
    model: str | None = Field(default=None, max_length=64)
    temperature: float | None = Field(default=None, ge=0.0, le=1.5)
    role: str = Field(default="师生用户", max_length=32)
    campus: str = Field(default="新校区", max_length=32)
    audience: str = Field(default="本科生", max_length=32)
    year: int | None = Field(default=None, ge=2000, le=2100)


class ChatResponse(BaseModel):
    session_id: str
    message_id: int
    answer: str
    intent: IntentOut
    citations: list[CitationOut] = Field(default_factory=list)
    followups: list[str] = Field(default_factory=list)
    needs_human: bool = False
    confidence: float = 0.0
    latency_ms: int = 0
    model: str = "mock"
    mode: str = "mock"
    model_id: str = "mock"
    temperature: float = 0.2
    answer_state: str = "sufficient"
    answer_state_label: str = "依据充分"
    trace: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    conflict: str = ""
    structured: dict[str, Any] = Field(default_factory=dict)
    aspects: list[str] = Field(default_factory=list)
    role: str = "师生用户"
    campus: str = "新校区"
    audience: str = "本科生"


class FeedbackIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    rating: Literal[-1, 1]
    reason: str | None = Field(default=None, max_length=64)
    comment: str | None = Field(default=None, max_length=1200)


class FeedbackOut(UTCModel):
    id: int
    message_id: int
    rating: int
    reason: str | None = None
    comment: str | None = None
    created_at: datetime


class MessageOut(UTCModel):
    id: int
    role: str
    content: str
    intent: str | None = None
    intent_label: str | None = None
    confidence: float | None = None
    structured: dict[str, Any] | None = None
    citations: list[CitationOut] = Field(default_factory=list)
    needs_human: bool = False
    created_at: datetime
    feedback: FeedbackOut | None = None


class SessionSummary(UTCModel):
    public_id: str
    title: str
    message_count: int
    created_at: datetime
    updated_at: datetime
    last_message: str = ""


class SessionDetail(SessionSummary):
    messages: list[MessageOut] = Field(default_factory=list)


class KnowledgeDocIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = Field(min_length=2, max_length=220)
    content: str = Field(min_length=20, max_length=200_000)
    category: str = Field(default="课程咨询", max_length=64)
    source_type: str = Field(default="manual", max_length=32)
    source_url: str | None = Field(default=None, max_length=600)
    version: str = Field(default="v1", max_length=32)
    description: str | None = Field(default=None, max_length=1000)
    replace_public_id: str | None = Field(default=None, max_length=40)


class KnowledgeDocOut(UTCModel):
    public_id: str
    title: str
    category: str
    source_type: str
    source_url: str | None = None
    version: str
    status: str
    description: str | None = None
    chunk_count: int = 0
    created_at: datetime
    updated_at: datetime
    dept: str | None = None
    doc_no: str | None = None
    effective_from: str | None = None
    effective_to: str | None = None
    scope_campus: list[str] = Field(default_factory=list)
    scope_audience: list[str] = Field(default_factory=list)
    allowed_roles: list[str] = Field(default_factory=list)
    verified_at: str | None = None
    source_file: str | None = None


class KnowledgeSearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=5, ge=1, le=20)
    role: str = Field(default="师生用户", max_length=32)
    campus: str = Field(default="", max_length=32)
    audience: str = Field(default="本科生", max_length=32)


class KnowledgeSearchHit(BaseModel):
    chunk_id: int | None = None
    chunk_key: str | None = None
    document_id: int | None = None
    document_title: str
    heading: str | None = None
    article: str | None = None
    snippet: str
    content: str
    score: float
    source_url: str | None = None
    source_type: str = "document"
    category: str = ""
    version: str = ""
    status: str = ""
    dept: str = ""
    doc_no: str = ""
    scope_campus: list[str] = Field(default_factory=list)
    scope_audience: list[str] = Field(default_factory=list)


class ChunkDetail(UTCModel):
    chunk_id: int
    document_id: int
    document_title: str
    category: str
    heading: str | None = None
    content: str
    source_url: str | None = None
    source_type: str = "seed"
    version: str = "v1"
    created_at: datetime
    chunk_key: str | None = None
    article: str | None = None
    doc_no: str | None = None
    dept: str | None = None
    status: str | None = None
    effective_from: str | None = None
    effective_to: str | None = None
    scope_campus: list[str] = Field(default_factory=list)
    scope_audience: list[str] = Field(default_factory=list)


class IntentOption(BaseModel):
    intent: str
    label: str


class SuggestedQuestion(BaseModel):
    question: str
    intent: str


class MetaOut(BaseModel):
    app_name: str
    brand: str
    version: str
    llm_mode: str
    model: str
    course_brand: str
    support_email: str
    support_phone: str
    suggested_questions: list[SuggestedQuestion]
    intents: list[IntentOption]
    admin_enabled: bool
    embedding_enabled: bool
    notice: str = ""
    roles: list[str] = Field(default_factory=list)
    campuses: list[str] = Field(default_factory=list)
    audiences: list[str] = Field(default_factory=list)
    default_model: str = "mock"
    models: list[dict[str, Any]] = Field(default_factory=list)
    temperature: dict[str, Any] = Field(default_factory=dict)


class HealthOut(BaseModel):
    ok: bool
    app: str
    version: str
    env: str
    database: str
    llm_mode: str
    model: str
    documents: int
    chunks: int
    sessions: int
    messages: int


class MetricsOut(BaseModel):
    totals: dict[str, int]
    satisfaction: dict[str, Any]
    intents: list[dict[str, Any]]
    latency: dict[str, Any]
    needs_human: int
    recent_needs_human: list[dict[str, Any]]
    daily: list[dict[str, Any]]
    recent_feedback: list[dict[str, Any]]
    answer_states: list[dict[str, Any]] = Field(default_factory=list)
    models: list[dict[str, Any]] = Field(default_factory=list)
    temperatures: list[dict[str, Any]] = Field(default_factory=list)


class ReindexOut(BaseModel):
    documents: int
    chunks: int
    rebuilt: bool = True
