"""Text normalisation, tokenisation and small helpers shared by RAG and API."""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timezone

CJK_CHAR = re.compile(r"[\u3400-\u9fff]")
LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_+#.\-]*|\d+(?:\.\d+)?")
SENTENCE_END = re.compile(r"(?<=[。！？!?；;])\s*|\n+")

STOPWORDS = {
    "的", "了", "是", "在", "和", "与", "及", "或", "有", "我", "你", "他", "她", "它",
    "们", "这", "那", "什么", "怎么", "如何", "为什么", "哪", "吗", "呢", "吧", "啊",
    "请", "想", "要", "能", "可以", "会", "对", "从", "到", "为", "一个", "一下", "我们",
    "the", "a", "an", "is", "are", "of", "to", "and", "or", "for", "in", "on", "with",
    "how", "what", "why", "can", "i", "you", "do", "does", "please", "me",
}

# Domain phrasing -> canonical retrieval tokens.  This keeps BM25 useful for
# colloquial Chinese questions without a segmentation dependency.
QUERY_EXPANSIONS: dict[str, tuple[str, ...]] = {
    "费用": ("学费", "标准学费", "价格"),
    "价钱": ("学费", "标准学费", "价格"),
    "多少钱": ("学费", "标准学费", "价格"),
    "价格": ("学费", "标准学费", "价格"),
    "优惠": ("优惠", "早鸟", "团报", "折扣"),
    "打折": ("优惠", "折扣"),
    "分期": ("分期", "免息", "付款"),
    "付款": ("付款", "支付", "分期"),
    "上课": ("上课", "时间", "直播"),
    "课表": ("课表", "时间", "安排"),
    "几点": ("时间", "安排"),
    "周末": ("周末", "时间"),
    "直播": ("直播", "上课"),
    "录播": ("录播", "回放"),
    "报名": ("报名", "入学", "流程"),
    "入学": ("入学", "报名"),
    "怎么加入": ("报名", "流程"),
    "材料": ("材料", "报名"),
    "退款": ("退款", "退费"),
    "退费": ("退款", "退费"),
    "转班": ("转班", "退款"),
    "证书": ("证书", "认证"),
    "认证": ("证书", "认证"),
    "就业": ("就业", "推荐"),
    "工作": ("就业", "推荐"),
    "基础": ("基础", "前置", "要求"),
    "零基础": ("零基础", "基础", "前置"),
    "要求": ("要求", "前置", "基础"),
    "大纲": ("大纲", "课程内容", "模块"),
    "课程内容": ("大纲", "课程内容", "模块"),
    "学什么": ("课程内容", "大纲"),
    "技术": ("技术", "环境", "支持"),
    "环境": ("环境", "安装", "配置"),
    "账号": ("账号", "登录"),
    "报错": ("报错", "问题", "支持"),
    "人工": ("人工", "客服", "联系"),
    "客服": ("客服", "联系", "电话"),
    "老师": ("老师", "答疑", "联系"),
}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def public_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:24]}"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_text(text: str) -> str:
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def tokenize(text: str, *, expand: bool = False) -> list[str]:
    """CJK unigram + bigram plus latin/number words.

    Chinese has no spaces; character bigrams are a robust, dependency-free
    proxy for terms such as “学费”“直播”“退款”.  Bigrams dominate retrieval,
    unigrams keep short queries recall-friendly.
    """
    value = str(text or "").lower()
    tokens: list[str] = []
    for match in LATIN_WORD.findall(value):
        token = match.lower().strip(".-")
        if token and token not in STOPWORDS:
            tokens.append(token)
    chars = [char for char in value if CJK_CHAR.match(char)]
    for index, char in enumerate(chars):
        if char not in STOPWORDS:
            tokens.append(char)
        if index + 1 < len(chars):
            bigram = char + chars[index + 1]
            if bigram not in STOPWORDS:
                tokens.append(bigram)
    if expand:
        for phrase, additions in QUERY_EXPANSIONS.items():
            if phrase in value:
                tokens.extend(additions)
    return tokens


def expand_query(query: str) -> str:
    """Return query plus canonical synonyms so retrieval sees domain terms."""
    additions: list[str] = []
    for phrase, canonical in QUERY_EXPANSIONS.items():
        if phrase in query:
            additions.extend(canonical)
    return query if not additions else query + " " + " ".join(dict.fromkeys(additions))


def split_sentences(text: str) -> list[str]:
    parts = [part.strip() for part in SENTENCE_END.split(str(text or "")) if part.strip()]
    return parts


def strip_markdown(text: str) -> str:
    value = re.sub(r"```.*?```", " ", str(text or ""), flags=re.S)
    value = re.sub(r"`([^`]*)`", r"\1", value)
    value = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", value)
    value = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", value)
    value = re.sub(r"[#>*_~\-]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def make_snippet(text: str, query: str, length: int = 220) -> str:
    clean = strip_markdown(text)
    if len(clean) <= length:
        return clean
    tokens = [token for token in tokenize(query, expand=True) if len(token) >= 2]
    position = -1
    for token in tokens:
        found = clean.find(token)
        if found >= 0:
            position = found
            break
    if position < 0:
        return clean[:length].rstrip() + "…"
    start = max(0, position - length // 3)
    end = min(len(clean), start + length)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(clean) else ""
    return prefix + clean[start:end].strip() + suffix


def truncate(text: str, limit: int) -> str:
    value = str(text or "")
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 1)].rstrip() + "…"


def message_preview(text: str, limit: int = 48) -> str:
    clean = re.sub(r"\s+", " ", strip_markdown(text)).strip()
    return truncate(clean, limit)


def isoformat(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()
