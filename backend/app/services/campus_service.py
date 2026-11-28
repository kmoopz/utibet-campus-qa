"""Adapter between the campus LangGraph core and the web API."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from ..campus_core.domain.models import AnswerState, Role
from ..campus_core.graph.graph import build_graph
from ..campus_core.knowledge.base import KnowledgeBase
from ..campus_core.llm.fast_chains import FastCampusChains
from ..campus_core.retrieval.retriever import CampusRetriever
from ..config import Settings
from .model_registry import ModelProfile, ModelRegistry

NODE_LABELS = {
    "understand": "理解问题",
    "check_conditions": "核对校区/受众条件",
    "clarify": "请求补充条件",
    "retrieve": "检索知识库",
    "no_evidence": "无可靠依据",
    "insufficient": "资料不足",
    "assess": "评估证据",
    "conflict": "发现依据冲突",
    "compose": "生成回答",
    "verify": "核验引用",
}


@dataclass
class CampusAnswer:
    question: str
    answer: str
    state: AnswerState
    sources: list[dict[str, Any]] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    conflict: str = ""
    understanding: dict[str, Any] = field(default_factory=dict)
    evidence_count: int = 0
    elapsed_ms: int = 0
    role: str = ""
    campus: str = ""
    audience: str = ""
    model_id: str = ""


class CampusService:
    def __init__(self, settings: Settings, registry: ModelRegistry):
        self.settings = settings
        self.registry = registry
        data_dir = Path(__file__).resolve().parents[1] / "data" / "utibet"
        self.kb = KnowledgeBase.build(data_dir, chunk_size=300, overlap=50)
        self.catalog = self.kb.catalog

    @property
    def stats(self) -> dict[str, Any]:
        status = self.catalog.status()
        return {
            "doc_versions": status["doc_versions"],
            "faq_versions": status["faq_versions"],
            "published": status["total_published"],
            "chunks": len(self.kb.all_chunks()),
        }

    def _role(self, value: str) -> Role:
        try:
            return Role(value)
        except ValueError:
            return Role.STUDENT

    def _build_sources(self, documents: list[Any]) -> list[dict[str, Any]]:
        sources = []
        for document in documents:
            meta = document.metadata or {}
            # Evidence (E*) is retrieved by the query; context (C*) is a
            # neighbouring clause of the same source. Keep both so a model
            # citing a context clause still gets a traceable source card.
            sources.append(
                {
                    "id": meta.get("evidence_id") or document.id,
                    "is_evidence": bool(meta.get("is_evidence")),
                    "chunk_key": meta.get("chunk_id"),
                    "type": meta.get("source_type", ""),
                    "name": meta.get("name", ""),
                    "doc_no": meta.get("doc_no", ""),
                    "version": meta.get("version", ""),
                    "article": meta.get("article", ""),
                    "dept": meta.get("dept", ""),
                    "category": meta.get("category", ""),
                    "verified_at": meta.get("link_checked_at") or meta.get("dept_verified_at"),
                    "url": meta.get("official_url") or None,
                    "snippet": document.page_content,
                    "status": meta.get("status", ""),
                    "effective_from": meta.get("effective_from"),
                    "effective_to": meta.get("effective_to"),
                    "scope_campus": meta.get("scope_campus", []),
                    "scope_audience": meta.get("scope_audience", []),
                    "allowed_roles": meta.get("allowed_roles", []),
                }
            )
        return sources

    def _answer_from_state(
        self,
        question: str,
        state: dict[str, Any],
        trace: list[str],
        elapsed_ms: float,
        role: str,
        campus: str,
        audience: str,
        model_id: str,
    ) -> CampusAnswer:
        answer_state = state.get("verified_state") or state.get("answer_state") or AnswerState.NO_EVIDENCE
        if isinstance(answer_state, str):
            try:
                answer_state = AnswerState(answer_state)
            except ValueError:
                answer_state = AnswerState.NO_EVIDENCE
        documents = state.get("documents", [])
        return CampusAnswer(
            question=question,
            answer=str(state.get("final_answer") or "").strip(),
            state=answer_state,
            sources=self._build_sources(documents),
            trace=[NODE_LABELS.get(name, name) for name in trace],
            missing=list(state.get("missing") or []),
            conflict=str(state.get("reason") or "") if answer_state == AnswerState.CONFLICT else "",
            understanding=state.get("understanding") or {},
            evidence_count=sum(1 for doc in documents if doc.metadata.get("is_evidence")),
            elapsed_ms=int(elapsed_ms),
            role=role,
            campus=campus,
            audience=audience,
            model_id=model_id,
        )

    def _graph_input(
        self,
        question: str,
        history: list[dict[str, str]],
        role: Role,
        campus: str,
        audience: str,
        year: int | None,
    ) -> dict[str, Any]:
        return {
            "question": question.strip(),
            "history": history,
            "role": role.value,
            "campus": campus,
            "audience": audience,
            "year": year,
            "understanding": {},
            "conditions_ok": False,
            "missing": [],
            "documents": [],
            "context": "",
            "answer_state": None,
            "reason": "",
            "answer": "",
            "verified_state": None,
            "final_answer": "",
        }

    def stream(
        self,
        question: str,
        history: list[dict[str, str]],
        *,
        profile: ModelProfile,
        temperature: float,
        role: str,
        campus: str,
        audience: str,
        year: int | None = None,
    ) -> Iterator[tuple[str, dict[str, Any]]]:
        parsed_role = self._role(role)
        llm = self.registry.build_llm(profile, temperature)
        chains = FastCampusChains(llm, temperature=temperature, mock=profile.provider == "mock")
        retriever = CampusRetriever(
            knowledge_base=self.kb,
            role=parsed_role,
            campus=campus or "",
            audience=audience or "",
            business_date=self.settings.business_date or "",
        )
        graph = build_graph(chains, retriever)
        payload = self._graph_input(question, history, parsed_role, campus, audience, year)
        accumulated = dict(payload)
        trace: list[str] = []
        started = time.perf_counter()
        for event in graph.stream(payload, stream_mode="updates"):
            for node_name, data in event.items():
                trace.append(node_name)
                if isinstance(data, dict):
                    accumulated.update(data)
                yield "node", {
                    "node": node_name,
                    "label": NODE_LABELS.get(node_name, node_name),
                    "trace": [NODE_LABELS.get(name, name) for name in trace],
                }
        elapsed_ms = (time.perf_counter() - started) * 1000
        answer = self._answer_from_state(
            question,
            accumulated,
            trace,
            elapsed_ms,
            parsed_role.value,
            campus,
            audience,
            profile.id,
        )
        yield "done", {"answer": answer}

    def ask(
        self,
        question: str,
        history: list[dict[str, str]],
        *,
        profile: ModelProfile,
        temperature: float,
        role: str,
        campus: str,
        audience: str,
        year: int | None = None,
    ) -> CampusAnswer:
        final: CampusAnswer | None = None
        for event, data in self.stream(
            question,
            history,
            profile=profile,
            temperature=temperature,
            role=role,
            campus=campus,
            audience=audience,
            year=year,
        ):
            if event == "done":
                final = data["answer"]
        if final is None:
            raise RuntimeError("Campus agent produced no result")
        return final

    def search(self, query: str, *, role: str, campus: str, audience: str, top_k: int = 5) -> list[dict[str, Any]]:
        parsed_role = self._role(role)
        retriever = CampusRetriever(
            knowledge_base=self.kb,
            role=parsed_role,
            campus=campus or "",
            audience=audience or "",
            business_date=self.settings.business_date or "",
        )
        documents = retriever.invoke(query, role=parsed_role, campus=campus or "", audience=audience or "")
        results = []
        for document in documents:
            meta = document.metadata or {}
            if not meta.get("is_evidence"):
                continue
            results.append(
                {
                    "chunk_key": meta.get("chunk_id"),
                    "document_title": meta.get("name", ""),
                    "heading": meta.get("article", ""),
                    "article": meta.get("article", ""),
                    "source_type": meta.get("source_type", ""),
                    "snippet": document.page_content,
                    "content": document.page_content,
                    "score": float(meta.get("bm25_score", 0.0)),
                    "coverage": meta.get("coverage", 0.0),
                    "source_url": meta.get("official_url") or None,
                    "category": meta.get("category", ""),
                    "version": meta.get("version", ""),
                    "status": meta.get("status", ""),
                    "dept": meta.get("dept", ""),
                    "doc_no": meta.get("doc_no", ""),
                    "scope_campus": meta.get("scope_campus", []),
                    "scope_audience": meta.get("scope_audience", []),
                }
            )
        if results:
            max_score = max(item["score"] for item in results) or 1.0
            for item in results:
                item["score"] = round(item["score"] / max_score, 3)
        return results[:top_k]
