from __future__ import annotations

import re


def test_health_meta_and_models(client):
    health = client.get("/api/health").json()
    assert health["ok"] is True
    assert health["llm_mode"] == "mock"
    assert health["documents"] >= 10
    assert health["chunks"] >= 50

    meta = client.get("/api/meta").json()
    assert meta["brand"] == "西藏大学校园问答"
    assert meta["default_model"] == "mock"
    assert any(item["intent"] == "leave" for item in meta["intents"])
    assert any(item["intent"] == "registration" for item in meta["intents"])
    assert "师生用户" in meta["roles"]
    assert meta["temperature"]["guidance"]

    models = client.get("/api/models").json()
    assert models["default"] == "mock"
    assert any(item["id"] == "mock" and item["available"] for item in models["models"])


def test_conflict_question_does_not_pick_a_side(client):
    response = client.post(
        "/api/chat",
        json={
            "message": "新校区宿舍可以自己装路由器吗？",
            "user_id": "pytest",
            "model": "mock",
            "temperature": 0.1,
            "role": "师生用户",
            "campus": "新校区",
            "audience": "本科生",
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["answer_state"] == "conflict"
    assert data["answer_state_label"] == "依据冲突"
    assert "冲突" in data["answer"]
    assert data["needs_human"] is True
    assert len(data["citations"]) >= 2
    assert all(citation["chunk_id"] for citation in data["citations"])


def test_missing_campus_triggers_clarification(client):
    data = client.post(
        "/api/chat",
        json={
            "message": "2026级本科新生报到要带哪些材料？",
            "user_id": "pytest",
            "model": "mock",
            "role": "师生用户",
            "campus": "",
            "audience": "本科生",
        },
    ).json()
    assert data["answer_state"] == "condition_missing"
    assert "校区" in data["answer"]
    assert data["missing"] == ["campus"]
    assert data["citations"] == []


def test_grounded_leave_answer_and_marker_alignment(client):
    data = client.post(
        "/api/chat",
        json={
            "message": "请假超过3天需要谁审批？",
            "user_id": "pytest",
            "model": "mock",
            "temperature": 0.2,
            "role": "师生用户",
            "campus": "新校区",
            "audience": "本科生",
        },
    ).json()
    assert data["answer_state"] == "sufficient"
    assert "学院分管负责人" in data["answer"]
    assert data["citations"]
    markers = [int(item) for item in re.findall(r"\[(\d{1,2})\]", data["answer"])]
    assert markers == list(range(1, len(data["citations"]) + 1))
    assert [item["marker"] for item in data["citations"]] == markers
    assert all(item["title"] for item in data["citations"])


def test_expired_draft_and_restricted_versions_are_filtered(client):
    for message in (
        "2025级新生报到要带几张照片？",
        "学生食堂管理办法对后厨有什么要求？",
        "心理健康重点关注学生台账里都有哪些内容？",
    ):
        data = client.post(
            "/api/chat",
            json={
                "message": message,
                "model": "mock",
                "role": "师生用户",
                "campus": "新校区",
                "audience": "本科生",
            },
        ).json()
        assert data["answer_state"] == "no_evidence", message
        assert data["citations"] == []

    # The same restricted question is visible to a department editor; this
    # proves the filter is a hard role boundary rather than a prompt hint.
    editor = client.post(
        "/api/chat",
        json={
            "message": "心理健康重点关注学生台账里都有哪些内容？",
            "model": "mock",
            "role": "部门编辑",
            "campus": "新校区",
            "audience": "本科生",
        },
    ).json()
    assert editor["answer_state"] == "sufficient"
    assert editor["citations"]


def test_sse_exposes_langgraph_nodes(client):
    events = []
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={
            "message": "研究生可以借几本书？借多久？",
            "user_id": "sse",
            "model": "mock",
            "temperature": 0.4,
            "role": "师生用户",
            "campus": "新校区",
            "audience": "本科生",
        },
    ) as response:
        assert response.status_code == 200
        event_name = None
        data_lines = []
        for line in response.iter_lines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
            elif line == "":
                if event_name and data_lines:
                    import json

                    events.append((event_name, json.loads("".join(data_lines))))
                event_name = None
                data_lines = []
    names = [name for name, _ in events]
    assert names[0] == "meta"
    assert "graph" in names
    assert "intent" in names
    assert "delta" in names
    assert "citations" in names
    assert names[-1] == "done"
    graph_labels = [data["label"] for name, data in events if name == "graph"]
    assert any("检索" in label for label in graph_labels)
    assert any("生成" in label for label in graph_labels)
    deltas = "".join(data["text"] for name, data in events if name == "delta")
    assert "研究生" in deltas


def test_feedback_metrics_and_temperature_persistence(client):
    chat = client.post(
        "/api/chat",
        json={
            "message": "本科生奖学金一等奖多少钱？",
            "model": "mock",
            "temperature": 0.7,
            "role": "师生用户",
            "campus": "新校区",
            "audience": "本科生",
        },
    ).json()
    assert chat["temperature"] == 0.7
    assert chat["structured"]["temperature"] == 0.7
    feedback = client.post(
        f"/api/messages/{chat['message_id']}/feedback",
        json={"rating": 1, "comment": "清楚"},
    )
    assert feedback.status_code == 200

    metrics = client.get("/api/admin/metrics").json()
    assert metrics["totals"]["sessions"] >= 1
    assert metrics["satisfaction"]["positive"] >= 1
    assert metrics["answer_states"]
    assert any(item["model"] == "mock-campus-v1" for item in metrics["models"])
    assert any(item["count"] >= 1 for item in metrics["temperatures"])


def test_knowledge_projection_search_and_reindex(client):
    documents = client.get("/api/knowledge/documents").json()
    assert len(documents) == 16
    assert any(document["status"] == "草稿" for document in documents)
    assert any(document["status"] == "已失效" for document in documents)
    assert any(document["allowed_roles"] and "师生用户" not in document["allowed_roles"] for document in documents)

    hits = client.post(
        "/api/knowledge/search",
        json={
            "query": "新校区宿舍可以自己装路由器吗？",
            "top_k": 5,
            "role": "师生用户",
            "campus": "新校区",
            "audience": "本科生",
        },
    ).json()
    assert len(hits) >= 2
    assert all(hit["status"] == "已发布" for hit in hits)
    detail = client.get(f"/api/knowledge/chunks/{hits[0]['chunk_id']}").json()
    assert detail["content"]
    assert detail["status"] == "已发布"

    result = client.post("/api/knowledge/reindex").json()
    assert result["documents"] == 16
    assert result["chunks"] >= 50


def test_validation_contract(client):
    missing = client.post("/api/chat", json={"message": "   "})
    assert missing.status_code == 422
    assert "error" in missing.json()
    not_found = client.get("/api/sessions/does-not-exist")
    assert not_found.status_code == 404
    assert not_found.json()["error"]["code"] == "HTTP_404"
