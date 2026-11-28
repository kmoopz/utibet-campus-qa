"""检索分词：中文按单字与二元组，英文与数字按整词。"""

import re

_WORD_RE = re.compile(r"[A-Za-z]+|\d+(?:\.\d+)?|[\u4e00-\u9fff]+")
_CJK_RE = re.compile(r"^[\u4e00-\u9fff]+$")


def tokenize(text: str) -> list[str]:
    """将文本切分为检索词项。

    中文连续串先拆为单字，再取相邻二元组；英文与数字保留为完整词项
    并统一小写；标点符号不产生词项。
    """
    tokens: list[str] = []
    for match in _WORD_RE.finditer(text):
        part = match.group()
        if _CJK_RE.match(part):
            tokens.extend(part)
            tokens.extend(part[i:i + 2] for i in range(len(part) - 1))
        else:
            tokens.append(part.lower())
    return tokens


def _effective_terms(text: str) -> set[str]:
    """提取有效检索词项：过滤单字，避免中文单字推高覆盖率。"""
    return {term for term in tokenize(text) if len(term) >= 2}


def hit_count(query: str, text: str) -> int:
    """统计查询有效词项在文本中的命中数。"""
    return len(_effective_terms(query) & set(tokenize(text)))


def coverage(query: str, text: str) -> tuple[int, int, float]:
    """计算查询覆盖率，统一使用有效词项（长度≥2）。

    返回 (命中数, 有效词项总数, 比率)。无有效词项时比率为 0.0。
    """
    query_terms = _effective_terms(query)
    if not query_terms:
        return 0, 0, 0.0
    hits = len(query_terms & set(tokenize(text)))
    return hits, len(query_terms), hits / len(query_terms)


