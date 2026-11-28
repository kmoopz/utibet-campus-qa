"""LCEL 链：问题理解、证据评估、答案生成与核验。"""

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.output_parsers import JsonOutputParser, StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from .prompts import ASSESS_PROMPT, COMPOSE_PROMPT, QUERY_UNDERSTANDING_PROMPT, VERIFY_PROMPT


class QAChains:
    """封装问答流程所需的四条 LCEL 链。"""

    def __init__(self, llm: BaseChatModel):
        self.llm = llm
        self.understand_chain = (
            ChatPromptTemplate.from_messages([
                ("system", QUERY_UNDERSTANDING_PROMPT),
                ("human", "历史对话：\n{history}\n\n用户当前问题：{question}"),
            ])
            | llm
            | JsonOutputParser()
        )
        self.assess_chain = (
            ChatPromptTemplate.from_messages([("system", ASSESS_PROMPT), ("human", "用户问题：{question}\n\n参考资料：\n{context}")])
            | llm
            | JsonOutputParser()
        )
        self.compose_chain = (
            ChatPromptTemplate.from_messages([("system", COMPOSE_PROMPT), ("human", "请回答用户问题。")])
            | llm
            | StrOutputParser()
        )
        self.verify_chain = (
            ChatPromptTemplate.from_messages([("system", VERIFY_PROMPT), ("human", "请核验参考答案。")])
            | llm
            | JsonOutputParser()
        )

    def understand(self, question: str, history: list[dict] | None = None) -> dict[str, Any]:
        """把用户问题结合历史对话拆解为结构化检索条件。"""
        history_text = "\n".join(
            f"用户：{turn.get('question', '')}\n助手：{turn.get('answer', '')}"
            for turn in (history or [])
        ) or "（无历史对话）"
        return self.understand_chain.invoke({
            "question": question,
            "history": history_text,
        })

    def assess(self, question: str, context: str) -> dict[str, Any]:
        """评估资料是否足以回答问题。"""
        return self.assess_chain.invoke({"question": question, "context": context})

    def compose(self, question: str, context: str) -> str:
        """依据资料生成答案。"""
        return self.compose_chain.invoke({"question": question, "context": context})

    def verify(self, question: str, answer: str, context: str) -> dict[str, Any]:
        """核验答案是否有资料支撑。"""
        return self.verify_chain.invoke({"question": question, "answer": answer, "context": context})

    def ask(self, question: str) -> dict[str, Any]:
        """兼容旧接口：仅执行问题理解。"""
        return self.understand(question)
