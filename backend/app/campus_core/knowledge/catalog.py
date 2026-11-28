import json
from pathlib import Path

from ..core import NotFound, get_logger
from ..domain.models import DocumentVersion, FAQVersion, SourceState

logger = get_logger(__name__)

def _read_json(path: Path):
    """读取指定路径下的json文件"""
    if not path.exists():
        raise NotFound(f"数据文件不存在：{path}")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, list):
        return data
    raise ValueError(f"数据文件格式错误：{path}")

class Catalog:
    """文件库 + 日常问答的元数据集合"""
    def __init__(self, docs: list[DocumentVersion], faqs: list[FAQVersion]):
        self.docs = docs
        self.faqs = faqs

    @classmethod
    def load(cls, data_dir: Path):
        """装载文档"""
        docs = _read_json(data_dir / "catalog.json")
        faqs = _read_json(data_dir / "faq.json")
        docs = [DocumentVersion.model_validate(doc) for doc in docs]
        faqs = [FAQVersion.model_validate(faq) for faq in faqs]
        # 记录日志
        logger.info(f"加载文件库数据：{len(docs)} 条文档，{len(faqs)} 条问答")
        return cls(docs, faqs)

    def find(self, source_id: str, version: str):
        """按 source_id 和 version 精确查询定位，查找不到抛出 NotFound"""
        for doc in [*self.docs, *self.faqs]:
            if doc.source_id == source_id and doc.version == version:
                return doc
        raise NotFound(f"未找到匹配的数据：{source_id} {version}")

    def status(self):
        return {
            'doc_versions': len(self.docs),
            'faq_versions': len(self.faqs),
            'published_docs': sum(1 for d in self.docs if d.status == SourceState.PUBLISHED),
            'published_faqs': sum(1 for f in self.faqs if f.status == SourceState.PUBLISHED),
            'total_docs': len(self.docs) + len(self.faqs),
            'total_published': sum(1 for d in self.docs if d.status == SourceState.PUBLISHED) + sum(1 for f in self.faqs if f.status == SourceState.PUBLISHED),
        }
