"""FastAPI application factory for the course-consultation agent."""

from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from . import __version__
from .api import admin, chat, knowledge, meta, sessions
from .config import Settings
from .db import Database
from .services.campus_agent import CampusAgentService
from .services.campus_service import CampusService
from .services.knowledge_sync import build_chunk_map, sync_campus_knowledge
from .services.model_registry import ModelRegistry

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
LOGGER = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.load()
    database = Database(settings)
    database.create_all()
    database.migrate_schema()

    registry = ModelRegistry(settings)
    campus = CampusService(settings, registry)
    campus_agent = CampusAgentService(settings, database, campus, registry)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        with database.session() as db:
            synced = sync_campus_knowledge(db, campus)
            chunk_map = build_chunk_map(db)
            campus_agent.chunk_map.clear()
            campus_agent.chunk_map.update(chunk_map)
        LOGGER.info(
            "Campus knowledge ready: documents=%s chunks=%s mapping=%s synced=%s",
            synced.get("documents"),
            synced.get("chunks"),
            len(chunk_map),
            synced.get("seeded"),
        )
        LOGGER.info(
            "Campus agent ready: default_model=%s profiles=%s db=%s",
            registry.default_id,
            [item.id for item in registry.profiles],
            "mysql" if not settings.is_sqlite else "sqlite",
        )
        try:
            yield
        finally:
            database.dispose()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "西藏大学校园智能问答：LangGraph 编排、版本/权限过滤、RAG 引用溯源、"
            "模型切换与温度分析；MySQL 保存会话、意图、引用与反馈。"
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    application.state.settings = settings
    application.state.db = database
    application.state.agent = campus_agent
    application.state.registry = registry
    application.state.campus = campus

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins) if "*" not in settings.cors_origins else ["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["x-request-id"],
    )

    @application.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or f"req_{uuid.uuid4().hex[:16]}"
        response = await call_next(request)
        response.headers["x-request-id"] = request_id
        response.headers.setdefault("x-content-type-options", "nosniff")
        response.headers.setdefault("referrer-policy", "same-origin")
        return response

    @application.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": f"HTTP_{exc.status_code}", "message": str(exc.detail)}},
        )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        message = first.get("msg", "invalid request")
        location = ".".join(str(part) for part in first.get("loc", []))
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": f"{location}: {message}" if location else message}},
        )

    application.include_router(meta.router)
    application.include_router(chat.router)
    application.include_router(sessions.router)
    application.include_router(knowledge.router)
    application.include_router(admin.router)

    dist = Path(settings.frontend_dist).resolve()
    assets = dist / "assets"
    if dist.is_dir():
        from fastapi.staticfiles import StaticFiles

        if assets.is_dir():
            application.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

        @application.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path in {"api", "docs", "redoc", "openapi.json"}:
                raise HTTPException(status_code=404, detail="not found")
            candidate = (dist / full_path).resolve()
            if candidate.is_file() and dist in candidate.parents:
                return FileResponse(candidate)
            index = dist / "index.html"
            if index.is_file():
                return FileResponse(index, headers={"cache-control": "no-cache"})
            raise HTTPException(status_code=404, detail="frontend not built")

    @application.get("/", include_in_schema=False)
    async def root():
        return {
            "app": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/api/health",
            "chat": "/api/chat/stream",
        }

    return application


app = create_app()
