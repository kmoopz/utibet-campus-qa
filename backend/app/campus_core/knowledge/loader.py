import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Section:
    """一个条款片段：序号、条款号、正文"""
    seq: int
    article: str
    text: str


_ARTICLE_RE = re.compile(r"^(第[一二三四五六七八九十百千万零〇两0-9]+条)\s*(.*)$")


def load_sections(path: Path) -> list[Section]:
    """按 "第x条" 切割文档，返回条款片段列表。

    标题（#）与引用（>）行不进入正文；条款正文可跨行。
    """
    sections: list[Section] = []
    article: str | None = None
    lines: list[str] = []

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(">"):
            continue

        matched = _ARTICLE_RE.match(line)
        if matched:
            if article is not None:
                sections.append(Section(len(sections) + 1, article, "\n".join(lines)))
            article = matched.group(1)
            lines = [matched.group(2)] if matched.group(2) else []
        elif article is not None:
            lines.append(line)

    if article is not None:
        sections.append(Section(len(sections) + 1, article, "\n".join(lines)))

    return sections


_SENTENCE_END_RE = re.compile(r"[^。！？!?；;]+[。！？!?；;]*")
_CLAUSE_RE = re.compile(r"[^，、：:,\n]+[，、：:,\n]*")


def _split_sentences(text: str, chunk_size: int) -> list[str]:
    """按句末标点切句，超过 chunk_size 的句子再按逗号等次级标点细分。"""
    pieces: list[str] = []
    for sentence in _SENTENCE_END_RE.findall(text):
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(sentence) <= chunk_size:
            pieces.append(sentence)
            continue

        buffer = ""
        for clause in (c.strip() for c in _CLAUSE_RE.findall(sentence)):
            if not clause:
                continue
            if len(clause) > chunk_size:
                if buffer:
                    pieces.append(buffer)
                    buffer = ""
                pieces.extend(
                    clause[i:i + chunk_size] for i in range(0, len(clause), chunk_size)
                )
            elif len(buffer) + len(clause) <= chunk_size:
                buffer += clause
            else:
                if buffer:
                    pieces.append(buffer)
                buffer = clause
        if buffer:
            pieces.append(buffer)
    return pieces


def split_long(text: str, chunk_size: int = 300, overlap: int = 50) -> list[str]:
    """按句子边界将长文本切成不超过 chunk_size 的块。

    相邻块保留不超过 overlap 个字符的重叠，重叠以完整句子为单位，
    避免结论被从中间截断。
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须为正整数")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap 必须为非负且小于 chunk_size")

    pieces = _split_sentences(text, chunk_size)
    chunks: list[str] = []
    start = 0
    total = len(pieces)

    while start < total:
        end = start
        length = 0
        while end < total and (length + len(pieces[end]) <= chunk_size or end == start):
            length += len(pieces[end])
            end += 1

        chunks.append("".join(pieces[start:end]))
        if end >= total:
            break

        back = end
        back_len = 0
        while back > start + 1:
            prev = pieces[back - 1]
            if back_len + len(prev) > overlap:
                break
            if back_len + len(prev) + len(pieces[back]) > chunk_size:
                break
            back -= 1
            back_len += len(prev)
        start = back

    return chunks
