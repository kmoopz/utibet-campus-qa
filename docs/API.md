# API 设计

Base URL：`http://127.0.0.1:8080`（Docker）或 `http://127.0.0.1:8000`（本地）。  
交互式文档：`/docs`，OpenAPI：`/openapi.json`。

所有错误统一为：

```json
{"error": {"code": "HTTP_404", "message": "session not found"}}
```

## 1. 元数据与模型

### GET `/api/health`

```json
{
  "ok": true,
  "app": "西藏大学校园智能问答",
  "version": "2.0.0",
  "env": "production",
  "database": "ok",
  "llm_mode": "openai",
  "model": "qwen3.7-plus",
  "documents": 13,
  "chunks": 57,
  "sessions": 8,
  "messages": 16
}
```

`documents` 为“当前已发布版本数”（不含失效/草稿/下线）；`chunks` 为全部可检索切片数；知识库页面仍展示全部 16 个版本。

### GET `/api/meta`

```json
{
  "app_name": "西藏大学校园智能问答",
  "brand": "西藏大学校园问答",
  "version": "2.0.0",
  "llm_mode": "openai",
  "model": "qwen3.7-plus",
  "suggested_questions": [{"question": "...", "intent": "leave"}],
  "intents": [{"intent": "leave", "label": "请假考勤"}],
  "admin_enabled": false,
  "notice": "知识库为校园制度示例文档……",
  "roles": ["师生用户", "平台管理员", "部门编辑", "业务审核人", "运维人员"],
  "campuses": ["新校区", "老校区", "全校"],
  "audiences": ["本科生", "研究生", "教职工", "全体"],
  "default_model": "qwen",
  "models": [{"id": "qwen", "label": "qwen3.7-plus（DashScope）", "available": true}],
  "temperature": {"min": 0.0, "max": 1.5, "default": 0.2, "guidance": []}
}
```

### GET `/api/models`

返回可用模型与温度说明；不返回任何 API Key：

```json
{
  "default": "qwen",
  "models": [
    {"id": "mock", "label": "本地演示（检索模板）", "provider": "mock", "model": "mock-campus-v1", "available": true, "default_temperature": 0.1},
    {"id": "qwen", "label": "qwen3.7-plus（DashScope）", "provider": "openai", "model": "qwen3.7-plus", "available": true, "default_temperature": 0.2}
  ],
  "temperature": {"min": 0.0, "max": 1.5, "default": 0.2, "guidance": [
    {"range": "0.0–0.3", "label": "稳定严谨", "use": "制度条款、金额、时限等事实问答"},
    {"range": "0.4–0.7", "label": "平衡", "use": "需要归纳多个条款的咨询"},
    {"range": "0.8–1.5", "label": "发散", "use": "头脑风暴、改写表达（不建议用于政策引用）"}
  ]}
}
```

### GET `/api/intents`

返回 11 类校园意图。

## 2. 问答

### POST `/api/chat`

请求：

```json
{
  "message": "新校区宿舍可以自己装路由器吗？",
  "session_id": null,
  "user_id": "demo-user",
  "channel": "web",
  "model": "qwen",
  "temperature": 0.1,
  "role": "师生用户",
  "campus": "新校区",
  "audience": "本科生",
  "year": 2026
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `message` | 是 | 1–8000 字符；空白 422；超过 `max_message_chars` 413 |
| `session_id` | 否 | 不传自动创建 `sess_*`；传则续接 |
| `model` | 否 | 模型 id；不传用默认；不可用回退默认 |
| `temperature` | 否 | 0.0–1.5；不传用模型默认 |
| `role` | 否 | 默认师生用户；硬过滤依据 |
| `campus` | 否 | 默认新校区；空字符串表示未指定（可触发追问） |
| `audience` | 否 | 默认本科生；空字符串表示未指定 |
| `year` | 否 | 目标年份，参与版本生效区间过滤 |

响应：

```json
{
  "session_id": "sess_...",
  "message_id": 42,
  "answer": "不同资料之间存在相互冲突的表述…… [1] [2]",
  "intent": {"intent": "logistics", "label": "后勤服务", "confidence": 0.55, "method": "rules+graph"},
  "citations": [
    {
      "marker": 1,
      "chunk_id": 53,
      "chunk_key": "faq_router_allow_001",
      "title": "新校区学生宿舍可以使用自购路由器吗？",
      "article": "新校区学生宿舍可以使用自购路由器吗？",
      "version": "V1.0",
      "status": "已发布",
      "dept": "信息化建设与管理中心",
      "scope_campus": ["新校区"],
      "allowed_roles": ["师生用户", "部门编辑", "业务审核人"],
      "snippet": "……"
    }
  ],
  "followups": ["宿舍网络怎么开通？", "……"],
  "needs_human": true,
  "confidence": 0.48,
  "latency_ms": 18231,
  "model": "qwen3.7-plus",
  "mode": "openai",
  "model_id": "qwen",
  "temperature": 0.1,
  "answer_state": "conflict",
  "answer_state_label": "依据冲突",
  "trace": ["理解问题", "核对校区/受众条件", "检索知识库", "评估证据", "发现依据冲突"],
  "missing": [],
  "conflict": "不同资料对同一事项给出相互排斥的表述",
  "structured": {"answer": "……", "citation_fallback": false, "sources": []},
  "aspects": ["依据冲突"],
  "role": "师生用户",
  "campus": "新校区",
  "audience": "本科生"
}
```

`answer_state` 枚举：

| code | 中文 | 含义 |
|---|---|---|
| `sufficient` | 依据充分 | 有现行可见依据 |
| `condition_missing` | 条件不足 | 缺校区/受众等，已追问 |
| `conflict` | 依据冲突 | 资料相反，不选边 |
| `no_evidence` | 未检索到依据 | 无可见/现行/相关内容 |

### POST `/api/chat/stream`

`text/event-stream`，每帧：

```text
event: meta
data: {"session_id":"sess_...","turn_id":"req_...","model":"qwen3.7-plus","model_id":"qwen","temperature":0.1,"engine":"LangGraph",...}

event: graph
data: {"node":"retrieve","label":"检索知识库","trace":["理解问题","核对校区/受众条件","检索知识库"]}

event: intent
data: {"intent":"logistics","label":"后勤服务","confidence":0.55,"method":"rules+graph"}

event: delta
data: {"text":"不同资料之间……"}

event: citations
data: {"citations":[...]}

event: structured
data: {"answer":"...","answer_state":"conflict",...}

event: done
data: {"session_id":"sess_...","message_id":42,"latency_ms":18231,"needs_human":true}
```

异常：

```text
event: error
data: {"code":"CAMPUS_AGENT_FAILED","message":"..."}
```

注意：`delta` 是服务端对最终答案的分片（不是模型 token 级），但 `graph` 是真实 LangGraph 节点事件，用于展示流程。Nginx 已配置 `proxy_buffering off` 与 `X-Accel-Buffering: no`。

## 3. 会话与反馈

### GET `/api/sessions?user_id=demo-user&limit=20`

按 `updated_at` 倒序；`last_message` 截断 80 字。

### GET `/api/sessions/{public_id}`

```json
{
  "public_id": "sess_...",
  "title": "请假超过3天需要谁审批？",
  "message_count": 2,
  "created_at": "...+00:00",
  "updated_at": "...+00:00",
  "messages": [
    {"id": 1, "role": "user", "content": "..."},
    {"id": 2, "role": "assistant", "content": "...", "intent": "leave", "intent_label": "请假考勤",
     "structured": {"answer_state": "sufficient", "model": "qwen3.7-plus", "temperature": 0.1, "trace": []},
     "citations": [...], "needs_human": false, "feedback": null}
  ]
}
```

时间统一 UTC `+00:00`。

### DELETE `/api/sessions/{public_id}`

删除会话及级联消息/引用/反馈。

### POST `/api/messages/{id}/feedback`

```json
{"rating": 1, "comment": "清楚", "reason": "helpful"}
```

`rating` 只允许 `1`/`-1`；只能对 assistant 消息；重复提交为更新。响应为反馈对象。

## 4. 知识库

### GET `/api/knowledge/documents?query=`

返回 16 个版本（含草稿/失效/受限），字段包含：`public_id/title/category/source_type/version/status/chunk_count/dept/doc_no/effective_from/to/scope_campus/scope_audience/allowed_roles/verified_at/source_file/source_url`。

### POST `/api/knowledge/search`

```json
{"query":"宿舍路由器","top_k":5,"role":"师生用户","campus":"新校区","audience":"本科生"}
```

只返回当前角色可见、现行有效、相关度达标的证据切片；结果包含 `chunk_id/chunk_key/document_title/article/snippet/score/version/status/dept/scope_*`。

### GET `/api/knowledge/chunks/{chunk_id}`

返回原文与版本元数据；引用抽屉使用。若 chunk 不存在 404。

### POST `/api/knowledge/reindex`

需要 `x-admin-token`（若配置了 `ADMIN_TOKEN`）。从 `backend/app/data/utibet/` 重建 MySQL 投影，返回 `{documents, chunks}`。文件是事实源，不要直接改投影。

## 5. 管理端

### GET `/api/admin/metrics`

```json
{
  "totals": {"sessions": 8, "messages": 16, "documents": 13, "chunks": 57, "feedback": 2},
  "satisfaction": {"positive": 1, "negative": 1, "rate": 0.5},
  "intents": [{"intent": "leave", "label": "请假考勤", "count": 4, "share": 0.5}],
  "latency": {"avg_ms": 12000, "p95_ms": 24000},
  "needs_human": 2,
  "recent_needs_human": [],
  "daily": [{"date": "2026-11-22", "sessions": 0}],
  "recent_feedback": [],
  "answer_states": [{"state": "sufficient", "label": "依据充分", "count": 6, "share": 0.75}],
  "models": [{"model": "qwen3.7-plus", "count": 7, "avg_latency_ms": 20225, "avg_temperature": 0.45}],
  "temperatures": [{"label": "0.0–0.3（稳定）", "count": 1, "avg_latency_ms": 65}]
}
```

### GET `/api/admin/feedback?limit=50`

最近反馈列表。

## 6. 管理鉴权

若 `ADMIN_TOKEN` 非空，`POST /api/knowledge/reindex` 及未来写接口需请求头：

```text
x-admin-token: <ADMIN_TOKEN>
```

开发环境可为空（开放）；生产必须设置。

## 7. 兼容与变更

- v1（课程咨询）接口字段被 v2 扩展：`model/temperature/role/campus/audience/year`、`answer_state/trace/missing/conflict`；旧请求仍可工作（默认值）。
- `structured.citations` 与顶层 `citations` 一致；`structured.answer` 是最终重编号后的答案。
- 引用 `chunk_id` 可能为 `null`（例如某条来源未同步到 MySQL），此时抽屉用 `snippet` 展示，仍提供版本/文号/官网链接。
