"""图的节点实现：理解、条件检查、检索、评估、生成与核验。"""

from langchain_core.documents import Document

from ..domain.models import AnswerState, Role
from ..retrieval import CampusRetriever
from ..llm.chains import QAChains
from .state import QAState

_REQUIRED_FIELDS = ("campus", "audience")
# 这些是过滤层的通用值，不是用户明示条件，不能用于跳过澄清
_IMPLICIT_VALUES = {"全校", "全体", "全部", "all", "any"}


def _format_context(documents: list[Document]) -> str:
    """把检索文档格式化为带证据编号的参考资料。"""
    return "\n\n".join(
        f"[{doc.id}] {doc.page_content}" for doc in documents
    )


def make_understand(chains: QAChains):
    """问题理解节点：结合历史补全追问，并拆解为结构化条件。"""
    def understand(state: QAState) -> dict:
        result = chains.understand(state.question, history=state.history)
        normalized = str(result.get("query") or "").strip()
        # 用户在界面上显式选择的校区/受众/年份，优先于问题文本中的缺省。
        if state.campus:
            result.setdefault("campus", state.campus)
            if not result.get("campus"):
                result["campus"] = state.campus
        if state.audience:
            result.setdefault("audience", state.audience)
            if not result.get("audience"):
                result["audience"] = state.audience
        if state.year and not result.get("year"):
            result["year"] = state.year
        return {
            "understanding": result,
            "question": normalized or state.question,
        }
    return understand


def check_conditions(state: QAState) -> dict:
    """条件检查节点：校区与受众为必填，缺失则进入澄清。"""
    understanding = state.understanding or {}
    missing = [
        key for key in _REQUIRED_FIELDS
        if not understanding.get(key)
        or str(understanding.get(key)).strip() in _IMPLICIT_VALUES
    ]
    return {"conditions_ok": not missing, "missing": missing}


def clarify(state: QAState) -> dict:
    """澄清节点：提示用户补充缺失条件。"""
    labels = {"campus": "校区", "audience": "受众群体"}
    names = "、".join(labels.get(key, key) for key in state.missing)
    return {
        "answer_state": AnswerState.CONDITION_MISSING,
        "verified_state": AnswerState.CONDITION_MISSING,
        "missing": state.missing,
        "final_answer": f"请补充以下信息后重试：{names}。",
    }


def make_retrieve(retriever: CampusRetriever):
    """检索节点：用结构化条件构建检索器并获取证据。"""
    def retrieve(state: QAState) -> dict:
        understanding = state.understanding or {}
        try:
            role = Role(state.role or Role.STUDENT)
        except ValueError:
            role = Role.STUDENT

        query = str(understanding.get("query") or state.question)
        documents = retriever.invoke(
            query,
            role=role,
            campus=str(understanding.get("campus") or state.campus),
            audience=str(understanding.get("audience") or state.audience),
            year=understanding.get("year"),
            category=understanding.get("category"),
        )
        return {"documents": documents, "context": _format_context(documents)}
    return retrieve


def no_evidence(state: QAState) -> dict:
    """无证据节点：统一输出拒答文案。"""
    return {
        "answer_state": AnswerState.NO_EVIDENCE,
        "verified_state": AnswerState.NO_EVIDENCE,
        "final_answer": "未检索到可靠的依据，暂无法回答该问题。",
    }


def make_assess(chains: QAChains):
    """证据评估节点：判断充分、不足或冲突。"""
    def assess(state: QAState) -> dict:
        result = chains.assess(state.question, state.context)
        raw = str(result.get("state", "")).lower()
        mapping = {
            "sufficient": AnswerState.SUFFICIENT,
            "insufficient": AnswerState.CONDITION_MISSING,
            "conflict": AnswerState.CONFLICT,
        }
        answer_state = mapping.get(raw, AnswerState.CONDITION_MISSING)
        return {"answer_state": answer_state, "reason": str(result.get("reason", ""))}
    return assess


def insufficient(state: QAState) -> dict:
    """条件不足节点：保留 CONDITION_MISSING 状态，不登记为知识缺口。"""
    return {
        "verified_state": AnswerState.CONDITION_MISSING,
        "final_answer": "现有资料信息不完整，暂无法给出确定答案，建议补充具体条件或咨询相关部门。",
    }


def conflict(state: QAState) -> dict:
    """冲突节点：说明依据存在冲突。"""
    return {
        "verified_state": AnswerState.CONFLICT,
        "final_answer": "不同资料之间存在相互冲突的表述，暂无法给出确定答案，建议咨询相关部门。",
    }


def make_compose(chains: QAChains):
    """答案生成节点。"""
    def compose(state: QAState) -> dict:
        answer = chains.compose(state.question, state.context)
        return {"answer": answer}
    return compose


def make_verify(chains: QAChains):
    """答案核验节点：核验不通过时改判为资料不足。"""
    def verify(state: QAState) -> dict:
        result = chains.verify(state.question, state.answer, state.context)
        passed = str(result.get("state", "")).lower() == "sufficient"
        if passed:
            return {
                "verified_state": AnswerState.SUFFICIENT,
                "final_answer": state.answer,
                "reason": str(result.get("reason", "")),
            }
        return {
            "verified_state": AnswerState.CONDITION_MISSING,
            "final_answer": "现有资料不足以支撑可靠答案，建议咨询相关部门。",
            "reason": str(result.get("reason", "")),
        }
    return verify
