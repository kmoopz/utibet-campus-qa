"""问答图的构建与编译。"""

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from ..domain.models import AnswerState
from ..llm.chains import QAChains
from ..llm.models import get_llm
from ..retrieval import CampusRetriever
from . import nodes
from .state import QAState


def route_conditions(state: QAState) -> str:
    """条件齐全走检索，否则澄清。"""
    return "retrieve" if state.conditions_ok else "clarify"


def route_evidence(state: QAState) -> str:
    """有文档走评估，否则无证据。"""
    return "assess" if state.documents else "no_evidence"


def route_assess(state: QAState) -> str:
    """按评估结果分流到冲突、条件不足、无证据或生成。"""
    answer_state = state.answer_state
    if answer_state == AnswerState.CONFLICT:
        return "conflict"
    if answer_state == AnswerState.SUFFICIENT:
        return "compose"
    if answer_state == AnswerState.CONDITION_MISSING:
        return "insufficient"
    return "no_evidence"


def build_graph(chains: QAChains, retriever: CampusRetriever, checkpointer=None):
    """按流程图构建并编译问答图；默认不挂检查点，由 MySQL 会话负责历史。"""
    builder = StateGraph(QAState)

    builder.add_node("understand", nodes.make_understand(chains))
    builder.add_node("check_conditions", nodes.check_conditions)
    builder.add_node("clarify", nodes.clarify)
    builder.add_node("retrieve", nodes.make_retrieve(retriever))
    builder.add_node("no_evidence", nodes.no_evidence)
    builder.add_node("insufficient", nodes.insufficient)
    builder.add_node("assess", nodes.make_assess(chains))
    builder.add_node("conflict", nodes.conflict)
    builder.add_node("compose", nodes.make_compose(chains))
    builder.add_node("verify", nodes.make_verify(chains))

    builder.add_edge(START, "understand")
    builder.add_edge("understand", "check_conditions")
    builder.add_conditional_edges(
        "check_conditions", route_conditions, {"clarify": "clarify", "retrieve": "retrieve"}
    )
    builder.add_edge("clarify", END)
    builder.add_conditional_edges(
        "retrieve", route_evidence, {"assess": "assess", "no_evidence": "no_evidence"}
    )
    builder.add_edge("no_evidence", END)
    builder.add_edge("insufficient", END)
    builder.add_conditional_edges(
        "assess",
        route_assess,
        {
            "conflict": "conflict",
            "insufficient": "insufficient",
            "no_evidence": "no_evidence",
            "compose": "compose",
        },
    )
    builder.add_edge("conflict", END)
    builder.add_edge("compose", "verify")
    builder.add_edge("verify", END)

    return builder.compile(checkpointer=checkpointer) if checkpointer is not None else builder.compile()


def build_qa_graph(kb, checkpointer=None):
    """使用默认模型与检索器构建问答图。"""
    return build_graph(QAChains(get_llm()), CampusRetriever(knowledge_base=kb), checkpointer=checkpointer)
