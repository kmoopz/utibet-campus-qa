# 系统架构

## 1. 总览

```text
┌──────────────────────────── Vue 3 SPA ────────────────────────────┐
│ 校园问答 · 模型/温度/身份/校区/受众 · 引用抽屉 · 知识库 · 看板       │
└───────────────┬───────────────────────────────────────────────────┘
                │ HTTPS / SSE
┌───────────────▼──────────────── FastAPI ──────────────────────────┐
│ /api/chat  /api/chat/stream  /api/sessions  /api/knowledge         │
│ /api/admin/metrics  /api/models  /api/meta                         │
│                                                                    │
│ CampusAgentService                                                 │
│   ├─ MySQL: 会话/消息/意图/引用/反馈                               │
│   └─ CampusService                                                 │
│        ├─ ModelRegistry（qwen / mock / LLM_EXTRA_MODELS）          │
│        └─ LangGraph: understand → conditions → retrieve → assess   │
│                       → compose → verify                           │
│              ├─ Catalog/KnowledgeBase（文件事实源）                │
│              ├─ Visibility filters（状态/时效/角色/校区/受众）     │
│              ├─ BM25 + coverage + version dedupe                   │
│              └─ LangChain ChatPromptTemplate + ChatOpenAI          │
└───────────────┬───────────────────────────────────────────────────┘
                │ SQL
┌───────────────▼──────────────── MySQL 8 ──────────────────────────┐
│ chat_sessions / chat_messages / intent_records / message_citations │
│ knowledge_documents / knowledge_chunks / feedback                  │
└────────────────────────────────────────────────────────────────────┘

文件事实源：backend/app/data/utibet/{catalog.json,faq.json,eval_set.json,documents/*.md}
        │ 启动/重建投影
        ▼
MySQL knowledge_*（只读审计投影，可随时重建）
```

## 2. 请求生命周期

### 非流式 `/api/chat`

1. `CampusAgentService._prepare` 校验、创建/读取会话、取最近 5 轮历史；
2. 解析模型/温度/角色/校区/受众；
3. `CampusService.stream` 构建 `FastCampusChains` + `CampusRetriever` + LangGraph；
4. 图执行：
   - `understand`：抽取校区/受众/年份/主题；
   - `check_conditions`：缺必备条件 → `clarify`；
   - `retrieve`：硬过滤 + BM25 + 版本去重 + 相邻条款扩展；
   - `assess`：无证据/冲突/充分；
   - `compose`：LangChain 提示词 + ChatOpenAI；
   - `verify`：确定性检查；
5. 将 `[E#]/[C#]` 映射为实际使用的 `[1]…[n]`；
6. 保存 assistant 消息、引用、意图记录；返回结构化结果。

### 流式 `/api/chat/stream`

`stream_turn` 在同一个流程中逐节点 yield：

```
meta → graph(understand) → graph(check_conditions) → graph(retrieve)
     → graph(assess) → graph(compose) → graph(verify)
     → intent → delta… → citations → structured → done
```

`graph` 是**真实 LangGraph 节点事件**；`delta` 是服务端对最终答案的分片（因为生成节点使用 `invoke`，不是 token 流）。Nginx `proxy_buffering off` 保证逐帧到达浏览器。

## 3. 模块职责

| 模块 | 职责 |
|---|---|
| `campus_core/domain/models.py` | Role/AnswerState/版本元数据/Chunk/Answer |
| `campus_core/knowledge/catalog.py` | 加载 catalog/faq，字段校验 |
| `campus_core/knowledge/loader.py` | 按“第 x 条”切分，超长再按句/逗号切 |
| `campus_core/knowledge/base.py` | 文档/FAQ → Chunk；相邻条款扩展 |
| `campus_core/retrieval/filters.py` | 状态/角色/校区/受众/年份硬过滤 |
| `campus_core/retrieval/bm25.py` | 中文单字+二元组 BM25 |
| `campus_core/retrieval/retriever.py` | 覆盖率门槛、标题/版本重排、去重、E/C 编号 |
| `campus_core/llm/prompts.py` | 生成提示词（证据闭包、逐句引用、原文照录） |
| `campus_core/llm/fast_chains.py` | 规则理解、冲突检测、LangChain 生成、确定性核验 |
| `campus_core/graph/*` | LangGraph 状态、节点、条件边 |
| `services/campus_service.py` | 装配 KB/Retriever/Graph，流式输出 Answer |
| `services/campus_agent.py` | SSE 事件、引用改号、MySQL 落库、意图/反馈 |
| `services/model_registry.py` | 模型列表、可用性、ChatOpenAI 构建 |
| `services/knowledge_sync.py` | 文件 → MySQL 投影、chunk_key 映射 |
| `api/*` | REST/SSE 契约、鉴权、错误形状 |
| `frontend/src/*` | 品牌/工具栏/消息/引用/知识库/看板 |

## 4. 可见性过滤（核心）

```python
visible = (
    chunk.status == PUBLISHED
    and effective_from <= today <= effective_to
    and (role in allowed_roles or role in {ADMIN, OPS})
    and (campus in {"", "全校"} or "全校" in scope_campus or campus in scope_campus)
    and audience_matches(scope_audience, audience)
)
```

细节：

- `已失效`、`已下线`、`草稿` 即使被 BM25 命中也不会进入候选；
- 角色过滤在检索前完成，模型看不到越权文本；
- 受众使用“族”匹配（本科生/本科新生、研究生/研究生新生），避免标签写法差异误伤；
- 年份用于 `covers_year`，2025 版不会回答 2026 级问题。

## 5. 冲突与条件

- 冲突：`FastCampusChains._has_conflict` 在同一上下文里寻找“允许/可以”与“禁止/不得”的对立，且共享 ≥3 个主题词；命中则走 `conflict` 节点，返回双方来源。
- 条件：`check_conditions` 检查理解结果中的 `campus/audience`；缺失则 `clarify`，不进入模型。
- 无证据：`retrieve` 返回空 → `no_evidence`，不生成。
- 核验：生成结果为空 → `insufficient`；否则进入答案返回。

## 6. 数据一致性

- 文件是事实源；MySQL 投影启动时同步，`/api/knowledge/reindex` 可强制重建；
- 投影含 `extra` 元数据（版本/状态/生效期/角色/校区/受众/chunk_key）；
- 引用表保存 `chunk_id`、`marker`、`snippet`，保证历史回答即使知识库重建仍可追溯；
- 旧库通过 `Database.migrate_schema()` 增量添加 `temperature/answer_state/chunks.extra`，不删数据。

## 7. 前端

- 单页 `App.vue` 管理导航/主题/会话；`useChat` 负责 SSE 状态机；
- 顶部工具栏：模型、温度、身份、校区、受众；
- `MessageItem`：依据状态、模型/温度、LangGraph 轨迹、引用编号、反馈；
- `CitationDrawer`：按 `chunk_id` 读取原文与版本元数据；
- `KnowledgeView`：只读审计 + 按角色/校区的检索测试；
- `DashboardView`：依据状态、模型、温度、满意度、待核实；
- 响应式：≥1180 三栏，960–1180 隐藏右栏但显示行内引用，≤960 抽屉式侧栏，≤620 单栏。

## 8. 为什么不用“把所有 PDF 丢进向量库”

本项目数据量小但治理规则复杂（版本/状态/角色/校区/受众/冲突）。如果先向量召回再在 Prompt 里“请忽略无权内容”，模型仍可能看到敏感文本并泄露。当前架构把**权限与时效放在检索前**，是高校业务问答的必要条件。向量召回可作为后续增强，但不能替代硬过滤。
