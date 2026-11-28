"""Application configuration.

Everything is environment driven so the same image works in local development,
Docker Compose and a MySQL-backed deployment.  A small ``.env`` loader keeps
``uvicorn app.main:app`` zero-argument friendly.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = Path(__file__).resolve().parents[1]

load_dotenv(PROJECT_ROOT / ".env")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = os.getenv(name, "")
    if not raw.strip():
        return default
    return tuple(item.strip() for item in raw.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    app_name: str = "西藏大学校园智能问答"
    app_version: str = "2.0.0"
    env: str = "dev"
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"

    # SQLAlchemy URL.  Production: mysql+pymysql://...
    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'data' / 'smart_qa.db').as_posix()}"
    db_echo: bool = False
    seed_on_start: bool = True

    # Comma separated origins; the Vite dev server is included by default.
    cors_origins: tuple[str, ...] = (
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:4173",
        "http://localhost:4173",
        "http://127.0.0.1:8080",
        "http://localhost:8080",
    )

    # LLM.  ``mock`` keeps the whole product demonstrable without a key; any
    # OpenAI-compatible endpoint can be selected with provider=openai.
    llm_provider: str = "mock"
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    llm_timeout_seconds: float = 90.0
    llm_temperature: float = 0.2
    llm_use_for_intent: bool = True
    mock_stream_delay_ms: int = 12

    # Optional embedding rerank.  Leave ``embedding_model`` empty to use the
    # dependency-free BM25 index only.
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_model: str = ""
    embedding_timeout_seconds: float = 30.0

    # Retrieval / chunking.
    rag_top_k: int = 5
    rag_candidate_k: int = 20
    chunk_size: int = 520
    chunk_overlap: int = 80
    min_citation_score: float = 0.03

    # Conversation.
    history_messages: int = 8
    max_message_chars: int = 4000
    session_title_chars: int = 36

    # Knowledge administration.  Empty means "open" (development only).
    admin_token: str = ""

    # Single-port deployment: serve the built Vue app from FastAPI when present.
    frontend_dist: str = str(PROJECT_ROOT / "frontend" / "dist")

    # Demo/course branding.
    course_brand: str = "西藏大学 · 校园问答"
    support_email: str = "xxzx@example.edu.cn"
    support_phone: str = "0891-0000000"
    business_date: str = ""

    extra: dict = field(default_factory=dict)

    @property
    def llm_mode(self) -> str:
        return "mock" if self.llm_provider.strip().lower() == "mock" or not self.llm_api_key else "openai"

    @property
    def embedding_enabled(self) -> bool:
        return bool(self.embedding_model.strip() and self.embedding_base_url.strip())

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @classmethod
    def load(cls) -> "Settings":
        data_dir = PROJECT_ROOT / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        default_db = f"sqlite:///{(data_dir / 'smart_qa.db').as_posix()}"
        provider = os.getenv("LLM_PROVIDER", "mock").strip().lower()
        return cls(
            app_name=os.getenv("APP_NAME", cls.app_name),
            app_version=os.getenv("APP_VERSION", cls.app_version),
            env=os.getenv("APP_ENV", "dev"),
            debug=_env_bool("APP_DEBUG", False),
            host=os.getenv("APP_HOST", "127.0.0.1"),
            port=_env_int("APP_PORT", 8000),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            database_url=os.getenv("DATABASE_URL", default_db),
            db_echo=_env_bool("DB_ECHO", False),
            seed_on_start=_env_bool("SEED_ON_START", True),
            cors_origins=_env_list("CORS_ORIGINS", cls.cors_origins),
            llm_provider=provider,
            llm_base_url=os.getenv("LLM_BASE_URL", cls.llm_base_url).rstrip("/"),
            llm_api_key=os.getenv("LLM_API_KEY", os.getenv("DEEPSEEK_API_KEY", "")),
            llm_model=os.getenv("LLM_MODEL", cls.llm_model),
            llm_timeout_seconds=_env_float("LLM_TIMEOUT_SECONDS", 90.0),
            llm_temperature=_env_float("LLM_TEMPERATURE", 0.2),
            llm_use_for_intent=_env_bool("LLM_USE_FOR_INTENT", True),
            mock_stream_delay_ms=_env_int("MOCK_STREAM_DELAY_MS", 12),
            embedding_base_url=os.getenv("EMBEDDING_BASE_URL", "").rstrip("/"),
            embedding_api_key=os.getenv("EMBEDDING_API_KEY", ""),
            embedding_model=os.getenv("EMBEDDING_MODEL", ""),
            embedding_timeout_seconds=_env_float("EMBEDDING_TIMEOUT_SECONDS", 30.0),
            rag_top_k=_env_int("RAG_TOP_K", 5),
            rag_candidate_k=_env_int("RAG_CANDIDATE_K", 20),
            chunk_size=_env_int("CHUNK_SIZE", 520),
            chunk_overlap=_env_int("CHUNK_OVERLAP", 80),
            min_citation_score=_env_float("MIN_CITATION_SCORE", 0.03),
            history_messages=_env_int("HISTORY_MESSAGES", 8),
            max_message_chars=_env_int("MAX_MESSAGE_CHARS", 4000),
            session_title_chars=_env_int("SESSION_TITLE_CHARS", 36),
            admin_token=os.getenv("ADMIN_TOKEN", ""),
            frontend_dist=os.getenv("FRONTEND_DIST", str(PROJECT_ROOT / "frontend" / "dist")),
            course_brand=os.getenv("COURSE_BRAND", cls.course_brand),
            support_email=os.getenv("SUPPORT_EMAIL", cls.support_email),
            support_phone=os.getenv("SUPPORT_PHONE", cls.support_phone),
            business_date=os.getenv("BUSINESS_DATE", ""),
        )
