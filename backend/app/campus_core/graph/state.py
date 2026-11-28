"""问答图的状态定义。"""

from pydantic import BaseModel, Field
from langchain_core.documents import Document

from ..domain.models import AnswerState, Role


class QAState(BaseModel):
    """图状态：字段带默认值，节点只需返回发生变化的字段。"""

    question: str = ""

    # 多轮上下文：由服务层从会话历史注入，供问题理解节点补全指代
    history: list[dict] = Field(default_factory=list)

    # 用户上下文：缺省为师生用户 / 新校区 / 本科生
    role: str = Field(default_factory=lambda: Role.STUDENT.value)
    campus: str = ""
    audience: str = "本科生"
    year: int | None = None

    # understand / check_conditions
    understanding: dict = Field(default_factory=dict)
    conditions_ok: bool = False
    missing: list[str] = Field(default_factory=list)

    # retrieve
    documents: list[Document] = Field(default_factory=list)
    context: str = ""

    # assess / compose / verify
    answer_state: AnswerState | None = None
    reason: str = ""
    answer: str = ""
    verified_state: AnswerState | None = None
    final_answer: str = ""
