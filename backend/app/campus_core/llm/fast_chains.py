"""Campus answer chains.

Only the final composition calls an LLM.  Understanding, evidence conflict
detection and verification are deterministic so a policy question costs one
model request; the graph still exposes every node for LangGraph tracing.
"""

from __future__ import annotations

import re
from typing import Any

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from ..retrieval.tokenizer import tokenize
from .prompts import COMPOSE_PROMPT

CAMPUS_RE = re.compile(r"(新校区|老校区)")
YEAR_RE = re.compile(r"(20\d{2})\s*(?:级|年)?")
AUDIENCE_PATTERNS = (
    ("研究生", ("研究生", "硕士", "博士")),
    ("本科生", ("本科生", "本科新生", "本科", "新生")),
    ("教职工", ("教职工", "教师", "老师")),
)
CATEGORY_PATTERNS = (
    ("迎新", ("报到", "迎新", "新生", "录取通知书")),
    ("学籍", ("学籍", "请假", "休学", "复学", "考试", "成绩", "毕业")),
    ("奖助", ("奖学金", "助学金", "奖助", "评优", "补助")),
    ("后勤", ("食堂", "宿舍", "网络", "路由器", "一卡通", "校医院", "后勤", "图书馆", "借书", "借阅", "座位", "续借", "逾期", "还书", "没还", "到期")),
)

_QUERY_EXPANSIONS = (
    (("没还", "到期", "逾期", "还书"), "逾期未还 暂停借阅权限"),
    (("借几本", "借书", "借阅"), "借阅册数 借期"),
    (("补卡", "丢"), "补卡 工本费"),
)
ALLOW_RE = re.compile(r"(允许|可以|可申请|可使用|能使用|能够)")
DENY_RE = re.compile(r"(禁止|不得|不能|不允许|严禁)")


def _window(question: str) -> str:
    return question.lower().strip()


class FastCampusChains:
    """Deterministic understanding/assessment/verification + one compose call."""

    def __init__(self, llm: Any = None, *, temperature: float = 0.2, mock: bool = False):
        self.llm = llm
        self.temperature = temperature
        self.mock = mock or llm is None
        self.compose_chain = None
        if not self.mock:
            prompt = ChatPromptTemplate.from_messages(
                [
                    ("system", COMPOSE_PROMPT),
                    ("human", "请依据参考资料回答，句末用 [E1]、[E2] 标注证据。"),
                ]
            )
            self.compose_chain = prompt | llm | StrOutputParser()

    # -- understanding -------------------------------------------------
    def understand(self, question: str, history: list[dict] | None = None) -> dict[str, Any]:
        text = _window(question)
        campus_match = CAMPUS_RE.search(text)
        year_match = YEAR_RE.search(text)
        audience = None
        for label, patterns in AUDIENCE_PATTERNS:
            if any(pattern in text for pattern in patterns):
                audience = label
                break
        category = None
        for label, patterns in CATEGORY_PATTERNS:
            if any(pattern in text for pattern in patterns):
                category = label
                break

        query = question.strip()
        if len(query) <= 14 and history:
            previous = history[-1].get("question", "") if isinstance(history[-1], dict) else ""
            if previous and re.search(r"(它|这个|那个|多久|多少|怎么|呢)", query):
                query = f"{previous} {query}"
        for triggers, expansion in _QUERY_EXPANSIONS:
            if any(trigger in query for trigger in triggers) and expansion not in query:
                query = f"{query} {expansion}"

        keywords = [term for term in tokenize(query) if len(term) >= 2][:8]
        return {
            "query": query,
            "keywords": keywords,
            "campus": campus_match.group(1) if campus_match else None,
            "audience": audience,
            "year": int(year_match.group(1)) if year_match else None,
            "category": category,
            "topic": query,
        }

    # -- evidence assessment ------------------------------------------
    def assess(self, question: str, context: str) -> dict[str, Any]:
        blocks = self._blocks(context)
        if not blocks:
            return {"state": "insufficient", "reason": "没有可见的依据片段"}
        if self._has_conflict(blocks):
            return {"state": "conflict", "reason": "不同资料对同一事项给出相互排斥的表述"}
        return {"state": "sufficient", "reason": "检索到直接相关的资料"}

    @staticmethod
    def _blocks(context: str) -> list[str]:
        return [block.strip() for block in re.split(r"(?=\[E\d+\])", context) if block.strip()]

    @staticmethod
    def _has_conflict(blocks: list[str]) -> bool:
        for index, left in enumerate(blocks):
            left_allow = bool(ALLOW_RE.search(left))
            left_deny = bool(DENY_RE.search(left))
            if not (left_allow or left_deny):
                continue
            left_tokens = {token for token in tokenize(left) if len(token) >= 2}
            for right in blocks[index + 1 :]:
                right_allow = bool(ALLOW_RE.search(right))
                right_deny = bool(DENY_RE.search(right))
                if not (right_allow or right_deny):
                    continue
                if (left_allow and right_deny) or (left_deny and right_allow):
                    common = left_tokens & {token for token in tokenize(right) if len(token) >= 2}
                    # 只把共享主题词（宿舍/路由器/费用等）的相反表述视为冲突，
                    # 避免把“允许申请、禁止伪造”这种不同条款误判。
                    if len(common) >= 3:
                        return True
        return False

    # -- composition ---------------------------------------------------
    def compose(self, question: str, context: str) -> str:
        if self.mock:
            return self._mock_compose(question, context)
        assert self.compose_chain is not None
        return str(self.compose_chain.invoke({"question": question, "context": context})).strip()

    @staticmethod
    def _mock_compose(question: str, context: str) -> str:
        blocks = []
        for block in re.split(r"(?=\[E\d+\])", context):
            match = re.match(r"\[(E\d+)\]\s*(.*)", block.strip(), re.S)
            if not match:
                continue
            text = re.sub(r"\s+", " ", match.group(2)).strip()
            # Context (C*) lines are neighbour context, not cited evidence.
            text = re.split(r"\[C\d+\]", text, maxsplit=1)[0].strip()
            if text:
                blocks.append((match.group(1), text))
        if not blocks:
            return ""
        query_terms = {term for term in tokenize(question) if len(term) >= 2}

        def relevance(item: tuple[str, str]) -> int:
            return len(query_terms & {term for term in tokenize(item[1]) if len(term) >= 2})

        blocks.sort(key=relevance, reverse=True)
        lines = ["根据知识库中的现行资料：", ""]
        for marker, text in blocks[:3]:
            if len(text) > 240:
                text = text[:240].rstrip() + "…"
            lines.append(f"- {text} [{marker}]")
        lines.append("")
        lines.append("以上结论来自对应条款；若涉及个人情况，请联系所在学院或业务部门确认。")
        return "\n".join(lines)

    # -- verification --------------------------------------------------
    def verify(self, question: str, answer: str, context: str) -> dict[str, Any]:
        if not str(answer).strip():
            return {"state": "insufficient", "reason": "生成结果为空"}
        return {"state": "sufficient", "reason": "答案非空且已要求逐句标注证据"}
