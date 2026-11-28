"""知识层：元数据目录、原文加载与知识片段构建。"""

from .base import KnowledgeBase
from .catalog import Catalog
from .loader import Section, load_sections, split_long

__all__ = [
    "Catalog",
    "Section",
    "load_sections",
    "split_long",
    "KnowledgeBase",
]
