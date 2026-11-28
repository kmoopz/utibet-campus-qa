"""校园问答检索器：LangChain BaseRetriever 标准接口。"""

from pathlib import Path

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import Field

from ..core import settings
from ..domain import Chunk, Role
from ..knowledge import KnowledgeBase
from .bm25 import BM25
from .tokenizer import coverage
from .filters import filter_chunks


class CampusRetriever(BaseRetriever):
    """按权限硬过滤、BM25 相关性、覆盖率门槛与融合排序检索知识片段。"""

    knowledge_base: KnowledgeBase = Field(exclude=True)
    role: Role = Role.STUDENT
    campus: str = "新校区"
    audience: str = "本科生"
    business_date: str = Field(default_factory=lambda: settings.business_date)

    @classmethod
    def build(
        cls,
        data_dir: Path | None = None,
        role: Role = Role.STUDENT,
        campus: str = "新校区",
        audience: str = "本科生",
    ) -> "CampusRetriever":
        """按路径构建知识库并创建检索器。"""
        return cls(
            knowledge_base=KnowledgeBase.build(data_dir or settings.data_dir),
            role=role,
            campus=campus,
            audience=audience,
        )

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager=None,
        role: Role | None = None,
        campus: str | None = None,
        audience: str | None = None,
        year: int | str | None = None,
        category: str | None = None,
    ) -> list[Document]:
        if not query or not query.strip():
            return []

        from datetime import date as _date

        today = _date.fromisoformat(self.business_date) if self.business_date else None
        chunks = self.knowledge_base.all_chunks()
        visible = filter_chunks(
            chunks,
            role or self.role,
            campus or self.campus,
            audience or self.audience,
            today,
            year,
        )
        if category:
            scoped = [chunk for chunk in visible if chunk.category == category]
            if scoped:
                visible = scoped
        if not visible:
            return []

        bm25 = BM25([chunk.text for chunk in visible])
        ranked = sorted(
            enumerate(bm25.scores(query)),
            key=lambda item: item[1],
            reverse=True,
        )[:settings.top_k]

        candidates: list[tuple[float, Chunk, float, int, float]] = []
        for idx, score in ranked:
            if score <= 0:
                continue
            chunk = visible[idx]
            hits, total, ratio = coverage(query, chunk.text)
            if ratio < settings.min_coverage or hits < 1:
                continue
            # 重排：BM25 × 覆盖率 × 版本新近度（生效日期越新越优先）
            recency = 1.0
            if chunk.effective_from:
                try:
                    recency = 1.0 + min(0.3, max(0, (int(chunk.effective_from[:4]) - 2020) * 0.03))
                except ValueError:
                    pass
            fused = score * (1 + ratio) * recency
            candidates.append((fused, chunk, hits, total, ratio))

        candidates.sort(key=lambda item: item[0], reverse=True)

        # 版本去重：同一文号+条款只保留生效日期最新的版本，避免新旧口径并存
        best_by_doc: dict[str, tuple] = {}
        for candidate in candidates:
            chunk = candidate[1]
            key = f"{chunk.source_type}|{chunk.doc_no}|{chunk.name}|{chunk.article}"
            existing = best_by_doc.get(key)
            if existing is None or (chunk.effective_from or "") > (existing[1].effective_from or ""):
                best_by_doc[key] = candidate
        candidates = sorted(best_by_doc.values(), key=lambda item: item[0], reverse=True)

        selected = candidates[:settings.final_top_n]
        if not selected:
            return []

        expanded = self.knowledge_base.siblings([item[1] for item in selected])
        scores_by_id = {item[1].chunk_id: item for item in selected}

        documents: list[Document] = []
        evidence_no = 0
        context_no = 0
        for chunk in expanded:
            match = scores_by_id.get(chunk.chunk_id)
            if match:
                evidence_no += 1
                doc_id = f"E{evidence_no}"
            else:
                context_no += 1
                doc_id = f"C{context_no}"
            metadata = chunk.model_dump(mode="json")
            metadata["evidence_id"] = doc_id
            metadata["is_evidence"] = match is not None
            if match:
                metadata["bm25_score"] = match[0]
                metadata["hit_count"] = match[3]
                metadata["coverage_total"] = match[4]
                metadata["coverage"] = match[4]
            documents.append(
                Document(id=doc_id, page_content=chunk.text, metadata=metadata)
            )
        return documents
