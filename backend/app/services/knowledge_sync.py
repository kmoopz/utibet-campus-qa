"""Synchronise the file-based campus catalog into MySQL metadata tables.

The retrieval graph reads the curated files (version/status/role semantics live
there); MySQL keeps an auditable catalog for the knowledge page and citation
joins.  Files remain the source of truth; this projection never edits them.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..campus_core.domain.models import DocumentVersion, FAQVersion
from ..models import KnowledgeChunk, KnowledgeDocument
from .campus_service import CampusService
from .text import sha256_text, tokenize


def _extra_for(meta: DocumentVersion | FAQVersion) -> dict[str, Any]:
    payload = {
        "engine": "campus",
        "version_id": getattr(meta, "version_id", getattr(meta, "faq_id", "")),
        "doc_id": getattr(meta, "doc_id", ""),
        "dept": meta.dept,
        "category": meta.category,
        "status": meta.status.value if hasattr(meta.status, "value") else str(meta.status),
        "effective_from": meta.effective_from,
        "effective_to": meta.effective_to,
        "scope_campus": meta.scope_campus,
        "scope_audience": meta.scope_audience,
        "allowed_roles": [role.value for role in meta.allowed_roles],
        "doc_no": getattr(meta, "doc_no", ""),
        "site_name": getattr(meta, "site_name", ""),
        "link_checked_at": getattr(meta, "link_checked_at", None),
        "dept_verified_at": getattr(meta, "dept_verified_at", None),
        "source_file": getattr(meta, "source_file", ""),
    }
    if isinstance(meta, FAQVersion):
        payload.update(
            {
                "faq_id": meta.faq_id,
                "standard_question": meta.standard_question,
                "similar_questions": meta.similar_questions,
                "evidence_ref": meta.evidence_ref,
                "source_type": "faq",
            }
        )
    else:
        payload["source_type"] = "document"
    return payload


def build_chunk_map(db: Session) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for chunk in db.execute(select(KnowledgeChunk)).scalars().all():
        chunk_key = (chunk.extra or {}).get("chunk_key")
        if chunk_key:
            mapping[str(chunk_key)] = chunk.id
    return mapping


def sync_campus_knowledge(db: Session, campus: CampusService, *, force: bool = False) -> dict[str, Any]:
    existing = db.execute(select(KnowledgeDocument)).scalars().all()
    has_campus = any((document.extra or {}).get("engine") == "campus" for document in existing)
    if existing and has_campus and not force:
        chunk_count = db.execute(select(KnowledgeChunk)).scalars().all()
        return {"seeded": 0, "documents": len(existing), "chunks": len(chunk_count), "skipped": True}

    # The campus project is replacing the previous course catalogue; remove any
    # old projection before creating the new one.
    db.execute(delete(KnowledgeChunk))
    db.execute(delete(KnowledgeDocument))
    db.flush()

    mapping: dict[str, int] = {}
    documents = 0
    chunks = 0
    records: list[DocumentVersion | FAQVersion] = [*campus.catalog.docs, *campus.catalog.faqs]
    for meta in records:
        source_id = meta.source_id
        title = getattr(meta, "name", None) or getattr(meta, "standard_question", "校园资料")
        extra = _extra_for(meta)
        document = KnowledgeDocument(
            public_id=f"kb_{source_id}"[:40],
            title=title,
            category=meta.category or "校园制度",
            source_type=extra["source_type"],
            source_url=getattr(meta, "official_url", None),
            version=meta.version,
            checksum=sha256_text(f"{source_id}:{meta.version}:{title}"),
            status=extra["status"],
            description=getattr(meta, "doc_no", "") or None,
            extra=extra,
        )
        db.add(document)
        db.flush()
        documents += 1
        for index, chunk in enumerate(campus.kb.get_chunks(source_id)):
            row = KnowledgeChunk(
                document_id=document.id,
                chunk_index=index,
                heading=chunk.article,
                content=chunk.text,
                token_count=len(tokenize(chunk.text)),
                keywords=[],
                extra={
                    **extra,
                    "chunk_key": chunk.chunk_id,
                    "source_id": source_id,
                    "article": chunk.article,
                    "seq": chunk.seq,
                    "is_evidence": True,
                },
            )
            db.add(row)
            db.flush()
            mapping[chunk.chunk_id] = row.id
            chunks += 1
    db.commit()
    return {"seeded": 1, "documents": documents, "chunks": chunks, "mapping": mapping, "skipped": False}
