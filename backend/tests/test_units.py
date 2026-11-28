from __future__ import annotations

from pathlib import Path

from app.campus_core.domain.models import Role
from app.campus_core.knowledge.base import KnowledgeBase
from app.campus_core.knowledge.loader import load_sections, split_long
from app.campus_core.llm.fast_chains import FastCampusChains
from app.campus_core.retrieval.bm25 import BM25
from app.campus_core.retrieval.filters import is_visible

DATA = Path(__file__).resolve().parents[1] / "app" / "data" / "utibet"


def test_loader_keeps_articles_and_splits_long_text():
    sections = load_sections(DATA / "documents" / "xz_qingjia_banfa.md")
    assert len(sections) >= 5
    assert sections[0].article == "第一条"
    assert "事先办理请假手续" in sections[0].text
    long_text = "第一条 " + "这是一段很长的制度说明，" * 30
    pieces = split_long(long_text, chunk_size=80, overlap=10)
    assert len(pieces) > 1
    assert all(len(piece) <= 90 for piece in pieces)


def test_visibility_enforces_status_role_campus_audience_and_dates():
    kb = KnowledgeBase.build(DATA, chunk_size=300, overlap=50)
    xinli = next(
        chunk for chunk in kb.all_chunks()
        if "走访记录" in chunk.text
    )
    assert is_visible(xinli, Role.EDITOR, "新校区", "本科生")
    assert not is_visible(xinli, Role.STUDENT, "新校区", "本科生")

    expired = next(
        chunk for chunk in kb.all_chunks()
        if chunk.version.startswith("V2025") and "报到" in chunk.text
    )
    assert not is_visible(expired, Role.STUDENT, "新校区", "本科生")

    draft = next(
        chunk for chunk in kb.all_chunks()
        if "明厨亮灶" in chunk.text
    )
    assert not is_visible(draft, Role.STUDENT, "新校区", "本科生")


def test_bm25_ranks_specific_clause_first():
    corpus = [
        "请假 3 天以上、7 天以内由学院分管负责人审批。",
        "图书馆本科生可借 10 册，研究生可借 20 册。",
        "2026 级本科新生报到须带录取通知书和准考证。",
    ]
    index = BM25(corpus)
    ranked = index.search("学院分管负责人审批", top_k=3)
    assert ranked
    assert ranked[0][0] == 0


def test_conflict_detection_and_understanding():
    chains = FastCampusChains(mock=True)
    result = chains.understand("新校区2026级本科生宿舍可以自己装路由器吗？")
    assert result["campus"] == "新校区"
    assert result["audience"] == "本科生"
    assert result["year"] == 2026

    context = (
        "[E1] 新校区学生宿舍允许使用自购路由器，但须登记设备信息。\n"
        "[E2] 学生宿舍禁止使用自购路由器，须使用学校统一设备。"
    )
    assert chains.assess("宿舍可以自己装路由器吗？", context)["state"] == "conflict"

    safe = "[E1] 图书馆本科生可借 10 册，研究生可借 20 册。"
    assert chains.assess("研究生借几本？", safe)["state"] == "sufficient"
