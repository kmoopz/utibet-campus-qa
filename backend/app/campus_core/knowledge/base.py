"""知识库：将版本元数据与原文片段合成为按来源分组的知识片段集合。"""

from pathlib import Path

from ..core import settings
from ..domain.models import Chunk, DocumentVersion, FAQVersion, SourceType
from .catalog import Catalog
from .loader import load_sections, split_long


class KnowledgeBase:
    """封装版本元数据目录与按来源分组的知识片段集合。"""

    _META_FIELDS = {
        "version", "category", "dept", "scope_campus", "scope_audience",
        "status", "effective_from", "effective_to", "allowed_roles",
    }

    def __init__(self, catalog: Catalog, chunks: dict[str, list[Chunk]]):
        self.catalog = catalog
        self.chunks = chunks

    @classmethod
    def build(
        cls,
        data_dir: Path,
        chunk_size: int = 300,
        overlap: int = 50,
    ) -> "KnowledgeBase":
        """按路径装载目录元数据并构建知识库，保留来源分组与原文顺序。"""
        catalog = Catalog.load(data_dir)
        chunks: dict[str, list[Chunk]] = {}
        for meta in catalog.docs:
            chunks[meta.source_id] = cls._document_chunks(
                meta, data_dir, chunk_size, overlap
            )
        for meta in catalog.faqs:
            chunks[meta.source_id] = cls._faq_chunks(meta, chunk_size, overlap)
        return cls(catalog, chunks)

    @classmethod
    def _version_meta(cls, meta: DocumentVersion | FAQVersion) -> dict:
        """提取继承自版本基类的元数据字段。"""
        return meta.model_dump(include=cls._META_FIELDS)

    @classmethod
    def _document_chunks(
        cls, meta: DocumentVersion, data_dir: Path, chunk_size: int, overlap: int
    ) -> list[Chunk]:
        """按原文条款顺序构建一个文档版本的知识片段。"""
        chunks: list[Chunk] = []
        seq = 0
        for section in load_sections(data_dir / meta.source_file):
            for part in split_long(section.text, chunk_size, overlap):
                seq += 1
                chunks.append(Chunk(
                    **cls._version_meta(meta),
                    chunk_id=f"{meta.source_id}_{seq:03d}",
                    source_type=SourceType.DOCUMENT,
                    source_id=meta.source_id,
                    doc_no=meta.doc_no,
                    article=section.article,
                    seq=seq,
                    text=part,
                    official_url=meta.official_url or "",
                    site_name=meta.site_name or "",
                    name=meta.name,
                    link_checked_at=meta.link_checked_at,
                ))
        return chunks

    @classmethod
    def _faq_chunks(
        cls, meta: FAQVersion, chunk_size: int, overlap: int
    ) -> list[Chunk]:
        """按答案原文顺序构建一个 FAQ 的知识片段。"""
        chunks: list[Chunk] = []
        for seq, part in enumerate(split_long(meta.answer, chunk_size, overlap), 1):
            chunks.append(Chunk(
                **cls._version_meta(meta),
                chunk_id=f"{meta.source_id}_{seq:03d}",
                source_type=SourceType.FAQ,
                source_id=meta.source_id,
                doc_no="",
                article=meta.standard_question,
                seq=seq,
                text=part,
                official_url="",
                site_name="",
                name=meta.standard_question,
                dept_verified_at=meta.dept_verified_at,
                evidence_ref=meta.evidence_ref,
            ))
        return chunks

    def sources(self) -> list[str]:
        """返回全部来源 ID，保持构建时的顺序。"""
        return list(self.chunks)

    def get_chunks(self, source_id: str) -> list[Chunk]:
        """返回指定来源的知识片段。"""
        return self.chunks.get(source_id, [])

    def all_chunks(self) -> list[Chunk]:
        """按来源顺序展开全部知识片段。"""
        return [chunk for group in self.chunks.values() for chunk in group]

    def find_source(self, source_id: str, version: str):
        """通过目录查找来源的版本元数据。"""
        return self.catalog.find(source_id, version)

    def siblings(
        self,
        chunks: list[Chunk],
        radius: int | None = None,
    ) -> list[Chunk]:
        """补充命中片段在同一来源中的前后相邻条款，用于补全上下文。

        以 article 区分条款，同一条款被切分出的多个片段整体保留；
        前后各取 radius 个条款（默认取配置 neighbor_expand），
        与原片段合并去重后按原文顺序返回。输入来源顺序保持不变。
        """
        if radius is None:
            radius = settings.neighbor_expand
        if radius < 0:
            raise ValueError("radius 必须为非负整数")

        hits_by_source: dict[str, list[Chunk]] = {}
        for chunk in chunks:
            hits_by_source.setdefault(chunk.source_id, []).append(chunk)

        expanded_by_source: dict[str, list[Chunk]] = {}
        for source_id, hits in hits_by_source.items():
            source_chunks = self.get_chunks(source_id)
            if not source_chunks:
                expanded_by_source[source_id] = list(hits)
                continue

            articles: list[str] = []
            by_article: dict[str, list[Chunk]] = {}
            for chunk in source_chunks:
                if chunk.article not in by_article:
                    articles.append(chunk.article)
                    by_article[chunk.article] = []
                by_article[chunk.article].append(chunk)

            selected: set[str] = set()
            for hit in hits:
                if hit.article not in by_article:
                    selected.add(hit.article)
                    continue
                idx = articles.index(hit.article)
                for i in range(max(0, idx - radius), min(len(articles), idx + radius + 1)):
                    selected.add(articles[i])

            expanded_by_source[source_id] = sorted(
                (c for article in selected for c in by_article[article]),
                key=lambda c: c.seq,
            )

        return [c for sid, group in expanded_by_source.items() for c in group]
