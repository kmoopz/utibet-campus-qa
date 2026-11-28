"""Campus knowledge catalogue and evidence inspection (read-only projection)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import KnowledgeChunk, KnowledgeDocument
from ..schemas import ChunkDetail, KnowledgeDocOut, KnowledgeSearchHit, KnowledgeSearchIn, ReindexOut
from ..services.knowledge_sync import build_chunk_map, sync_campus_knowledge
from .deps import get_db, require_admin

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


def _doc_out(document: KnowledgeDocument, chunk_count: int) -> KnowledgeDocOut:
    extra = document.extra or {}
    return KnowledgeDocOut(
        public_id=document.public_id,
        title=document.title,
        category=document.category,
        source_type=document.source_type,
        source_url=document.source_url,
        version=document.version,
        status=document.status,
        description=document.description,
        chunk_count=chunk_count,
        created_at=document.created_at,
        updated_at=document.updated_at,
        dept=extra.get("dept"),
        doc_no=extra.get("doc_no"),
        effective_from=extra.get("effective_from"),
        effective_to=extra.get("effective_to"),
        scope_campus=extra.get("scope_campus") or [],
        scope_audience=extra.get("scope_audience") or [],
        allowed_roles=extra.get("allowed_roles") or [],
        verified_at=extra.get("link_checked_at") or extra.get("dept_verified_at"),
        source_file=extra.get("source_file"),
    )


@router.get("/documents", response_model=list[KnowledgeDocOut], summary="List campus documents and FAQ versions")
def list_documents(
    query: str = Query(default="", max_length=200),
    db: Session = Depends(get_db),
) -> list[KnowledgeDocOut]:
    statement = select(KnowledgeDocument).order_by(KnowledgeDocument.category, KnowledgeDocument.title)
    if query.strip():
        pattern = f"%{query.strip()}%"
        statement = statement.where(
            (KnowledgeDocument.title.like(pattern))
            | (KnowledgeDocument.category.like(pattern))
            | (KnowledgeDocument.description.like(pattern))
        )
    documents = db.execute(statement).scalars().all()
    counts = dict(
        db.execute(
            select(KnowledgeChunk.document_id, func.count(KnowledgeChunk.id)).group_by(KnowledgeChunk.document_id)
        ).all()
    )
    return [_doc_out(document, int(counts.get(document.id, 0))) for document in documents]


@router.post("/search", response_model=list[KnowledgeSearchHit], summary="Campus retrieval with role/version filters")
def search(
    payload: KnowledgeSearchIn,
    request: Request,
    db: Session = Depends(get_db),
) -> list[KnowledgeSearchHit]:
    hits = request.app.state.campus.search(
        payload.query,
        role=payload.role,
        campus=payload.campus,
        audience=payload.audience,
        top_k=payload.top_k,
    )
    chunk_map = request.app.state.agent.chunk_map
    results: list[KnowledgeSearchHit] = []
    for hit in hits:
        chunk_key = hit.get("chunk_key")
        chunk_id = chunk_map.get(chunk_key) if chunk_key else None
        row = db.get(KnowledgeChunk, chunk_id) if chunk_id else None
        results.append(
            KnowledgeSearchHit(
                chunk_id=chunk_id,
                chunk_key=chunk_key,
                document_id=row.document_id if row else None,
                document_title=hit.get("document_title") or "",
                heading=hit.get("heading"),
                article=hit.get("article") or hit.get("heading"),
                snippet=hit.get("snippet") or "",
                content=hit.get("content") or "",
                score=float(hit.get("score") or 0.0),
                source_url=hit.get("source_url"),
                source_type=hit.get("source_type") or "document",
                category=hit.get("category") or "",
                version=hit.get("version") or "",
                status=hit.get("status") or "",
                dept=hit.get("dept") or "",
                doc_no=hit.get("doc_no") or "",
                scope_campus=hit.get("scope_campus") or [],
                scope_audience=hit.get("scope_audience") or [],
            )
        )
    return results


@router.get("/chunks/{chunk_id}", response_model=ChunkDetail, summary="Read one cited chunk")
def chunk_detail(chunk_id: int, db: Session = Depends(get_db)) -> ChunkDetail:
    row = db.execute(
        select(KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
        .where(KnowledgeChunk.id == chunk_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="chunk not found")
    chunk, document = row
    extra = chunk.extra or {}
    return ChunkDetail(
        chunk_id=chunk.id,
        document_id=document.id,
        document_title=document.title,
        category=document.category,
        heading=chunk.heading,
        content=chunk.content,
        source_url=document.source_url,
        source_type=document.source_type,
        version=document.version,
        created_at=chunk.created_at,
        chunk_key=extra.get("chunk_key"),
        article=extra.get("article"),
        doc_no=extra.get("doc_no"),
        dept=extra.get("dept"),
        status=extra.get("status"),
        effective_from=extra.get("effective_from"),
        effective_to=extra.get("effective_to"),
        scope_campus=extra.get("scope_campus") or [],
        scope_audience=extra.get("scope_audience") or [],
    )


@router.post(
    "/reindex",
    response_model=ReindexOut,
    summary="Rebuild the MySQL projection from the curated campus files",
    dependencies=[Depends(require_admin)],
)
def reindex(request: Request, db: Session = Depends(get_db)) -> ReindexOut:
    result = sync_campus_knowledge(db, request.app.state.campus, force=True)
    mapping = build_chunk_map(db)
    request.app.state.agent.chunk_map.clear()
    request.app.state.agent.chunk_map.update(mapping)
    return ReindexOut(documents=result["documents"], chunks=result["chunks"])
