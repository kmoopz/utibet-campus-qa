"""基于 Okapi BM25 的检索打分，纯 Python 实现，不依赖外部服务。"""

from collections import Counter
from math import log

from .tokenizer import tokenize


class BM25:
    """BM25 检索器：对文档集合建立词频索引，按查询返回相关性分数。"""

    def __init__(
        self,
        corpus: list[str] | None = None,
        k1: float = 1.5,
        b: float = 0.75,
    ):
        self.k1 = k1
        self.b = b
        self._doc_tokens: list[list[str]] = []
        self._doc_len: list[int] = []
        self._avgdl = 0.0
        self._tf: list[Counter[str]] = []
        self._df: Counter[str] = Counter()
        self._idf: dict[str, float] = {}
        if corpus is not None:
            self.fit(corpus)

    def fit(self, corpus: list[str]) -> "BM25":
        """对语料建立或重建索引。"""
        self._doc_tokens = [tokenize(doc) for doc in corpus]
        self._tf = [Counter(tokens) for tokens in self._doc_tokens]
        self._doc_len = [len(tokens) for tokens in self._doc_tokens]

        total = len(corpus)
        self._avgdl = sum(self._doc_len) / total if total else 0.0

        self._df = Counter()
        for tf in self._tf:
            self._df.update(tf.keys())
        self._idf = {
            term: log((total - freq + 0.5) / (freq + 0.5) + 1)
            for term, freq in self._df.items()
        }
        return self

    def scores(self, query: str) -> list[float]:
        """返回语料中每篇文档对查询的 BM25 分数。"""
        result = [0.0] * len(self._doc_tokens)
        q_terms = set(tokenize(query))
        if not q_terms or not self._avgdl:
            return result

        for term in q_terms:
            idf = self._idf.get(term)
            if idf is None:
                continue
            for idx, tf in enumerate(self._tf):
                freq = tf.get(term, 0)
                if not freq:
                    continue
                norm = 1 - self.b + self.b * self._doc_len[idx] / self._avgdl
                result[idx] += idf * freq * (self.k1 + 1) / (freq + self.k1 * norm)
        return result

    def search(self, query: str, top_k: int = 10) -> list[tuple[int, float]]:
        """返回相关性最高的 (文档索引, 分数)，按分数降序，不返回零分文档。"""
        ranked = [
            (idx, score)
            for idx, score in enumerate(self.scores(query))
            if score > 0
        ]
        ranked.sort(key=lambda item: item[1], reverse=True)
        return ranked[:top_k]
