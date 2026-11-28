# 数据库设计（MySQL 8）

项目使用 7 张业务表。开发环境可回退 SQLite；生产/交付使用 MySQL 8.0（utf8mb4）。  
完整 DDL 见 `db/schema.sql`，ORM 定义见 `backend/app/models.py`。

## 1. 关系

```text
chat_sessions 1 ─── n chat_messages
chat_sessions 1 ─── n intent_records
chat_sessions 1 ─── n feedback
chat_messages 1 ─── n message_citations
chat_messages 1 ─── n feedback
knowledge_documents 1 ─── n knowledge_chunks
knowledge_chunks 1 ─── n message_citations (SET NULL)
```

删除会话：级联删除消息/意图/反馈/引用；删除知识片段：引用 `chunk_id` 置 NULL，但保留 `snippet` 与 `marker`，历史回答仍可读。

## 2. 表定义

### 2.1 `chat_sessions`

| 列 | 类型 | 说明 |
|---|---|---|
| id | BIGINT PK | 自增 |
| public_id | VARCHAR(40) UNIQUE | API 会话 id（`sess_*` / `campus_*`） |
| user_id | VARCHAR(64) | 匿名/外部用户 id |
| title | VARCHAR(160) | 首问摘要 |
| channel | VARCHAR(32) | web / api |
| message_count | INT | 消息数 |
| extra | JSON | 角色/校区/受众等上下文 |
| created_at/updated_at | DATETIME | UTC |

索引：`public_id` 唯一、`user_id`、`created_at`、`(user_id, created_at)`。

### 2.2 `chat_messages`

| 列 | 类型 | 说明 |
|---|---|---|
| id | BIGINT PK | |
| session_id | FK → chat_sessions | 级联删除 |
| role | VARCHAR(16) | user / assistant |
| content | LONGTEXT | 最终答案（已重编号） |
| intent | VARCHAR(64) | campus intent |
| intent_label | VARCHAR(64) | 中文标签 |
| confidence | FLOAT | |
| structured | JSON | answer_state、model、temperature、trace、missing、conflict、sources… |
| citations | JSON | 引用快照 |
| needs_human | BOOLEAN | 条件不足/冲突/无依据/建议核实 |
| **answer_state** | VARCHAR(32) | sufficient / condition_missing / conflict / no_evidence |
| **temperature** | FLOAT | 本次生成温度 |
| latency_ms | INT | |
| model | VARCHAR(128) | 例如 `qwen3.7-plus` / `mock-campus-v1` |
| request_id | VARCHAR(64) | 关联一次请求 |
| created_at | DATETIME | |

> **加粗**为 v2 新增列；旧库通过启动时的 `ALTER TABLE` 增量迁移。

### 2.3 `intent_records`

| 列 | 说明 |
|---|---|
| id, session_id, message_id | 关联 |
| intent, label, confidence, method | 意图分类结果 |
| reason | 规则/理解摘要 |
| created_at | |

用于看板意图分布与审计。

### 2.4 `knowledge_documents`

保存文件目录的**投影**，不是事实源。

| 列 | 说明 |
|---|---|
| id, public_id | `kb_<source_id>` |
| title | 文档/FAQ 标题 |
| category | 迎新/学籍/奖助/后勤 |
| source_type | document / faq |
| source_url | 官网链接（可为空） |
| version | V2026-1 / V1.3 … |
| checksum | 投影幂等 |
| status | 已发布/已失效/草稿/已下线 |
| description | 文号/说明 |
| **extra** JSON | dept、doc_no、effective_from/to、scope_campus、scope_audience、allowed_roles、link_checked_at、source_file、source_type |
| created_at/updated_at | |

### 2.5 `knowledge_chunks`

| 列 | 说明 |
|---|---|
| id, document_id | 关联 |
| chunk_index | 文档内顺序 |
| heading | 条款号（第 x 条）或 FAQ 标准问题 |
| content | LONGTEXT 原文片段 |
| token_count | 粗估 |
| keywords | JSON |
| embedding | JSON（可空；当前默认 BM25） |
| **extra** JSON | chunk_key、source_id、article、seq、版本/状态/范围/角色等 |
| created_at | |

`chunk_key` 是文件侧稳定 id（如 `v_qingjia_2025_002`），用于引用与投影映射；`extra` 为 v2 新增。

### 2.6 `message_citations`

| 列 | 说明 |
|---|---|
| id, message_id | 关联回答 |
| chunk_id | 可空；知识重建后 SET NULL |
| document_id | 可空 |
| marker | 用户看到的 [1]…[n] |
| score | 检索分（当前可为 0） |
| snippet | 引用片段快照，保证历史可读 |
| created_at | |

### 2.7 `feedback`

| 列 | 说明 |
|---|---|
| id, message_id UNIQUE, session_id | 一条回答一条反馈 |
| rating | 1 / -1 |
| reason | helpful / not_helpful / 自定义 |
| comment | 文本 |
| created_at/updated_at | |

## 3. 数据投影策略

启动时 `sync_campus_knowledge`：

1. 读取 `catalog.json`（9 版本）与 `faq.json`（7 条）；
2. 为每个版本建 `knowledge_documents`；
3. 为每个原文条款/FAQ 答案建 `knowledge_chunks`，保存 `chunk_key` 与治理元数据；
4. 建立 `chunk_key → chunk_id` 映射，供引用落库；
5. 若已有 campus 投影则跳过；`force=true`（reindex）先清空再建。

> 旧课程投影在首次启动时被清除并替换为校园投影；这是项目迁移的一部分。

## 4. 迁移

`Database.migrate_schema()` 是幂等增量迁移：

```sql
ALTER TABLE chat_messages ADD COLUMN temperature FLOAT NULL;
ALTER TABLE chat_messages ADD COLUMN answer_state VARCHAR(32) NULL;
ALTER TABLE knowledge_chunks ADD COLUMN extra JSON NULL;
```

新库由 `Base.metadata.create_all` 直接创建完整表。生产建议后续接入 Alembic；当前迁移足够覆盖 v1→v2。

## 5. 数据量与评测

- `knowledge_documents`：16（9 制度版本 + 7 FAQ）
- `knowledge_chunks`：57
- 可回答的“已发布版本”：13（不含 2025 失效、食堂草稿、心理台账对师生不可见；后台仍显示 16）
- 评测集：13 条，覆盖 4 种依据状态

## 6. 示例查询

```sql
-- 某会话的最终回答与状态
SELECT id, role, answer_state, model, temperature, latency_ms, LEFT(content, 80)
FROM chat_messages WHERE session_id = ? ORDER BY id;

-- 引用最多的知识切片
SELECT chunk_id, COUNT(*) c FROM message_citations
WHERE chunk_id IS NOT NULL GROUP BY chunk_id ORDER BY c DESC LIMIT 10;

-- 按模型/温度看平均延迟
SELECT model, ROUND(AVG(temperature),2) t, AVG(latency_ms) ms, COUNT(*) c
FROM chat_messages WHERE role='assistant' AND model IS NOT NULL
GROUP BY model ORDER BY c DESC;

-- 当前失效但仍保留审计的版本
SELECT title, version, status, JSON_EXTRACT(extra,'$.effective_to')
FROM knowledge_documents WHERE status IN ('已失效','草稿','已下线');
```
