# 西藏大学校园智能问答 · Campus QA Agent

面向高校制度/业务问答的**可信 RAG Agent**：FastAPI + Vue 3 + MySQL + LangGraph + LangChain Prompt Engineering。  
回答不只“能聊”，还要能说明**依据哪一条、哪个版本、为什么当前用户可见**；条件不足、依据冲突或没有可靠资料时会明确停下，而不是编造。

- GitHub：<https://github.com/kmoopz/utibet-campus-qa>
- 本地 Docker：<http://127.0.0.1:8080>
- Ubuntu 服务器：<http://192.168.235.100:8080>（Docker CE 28.1.1 + Compose v2.35.1）
- [![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/kmoopz/utibet-campus-qa)

> 知识库中的制度文件是**示例数据**（文件内也标注“不代表学校实际规定”），用于演示版本、权限、冲突与引用溯源。上线前必须替换为学校正式发布、经业务部门审核的文件。

![校园问答首页](docs/campus-home-1440.png)

## 1. 已实现能力

| 能力 | 实现 |
|---|---|
| 西藏大学资料检索 | `backend/app/data/utibet/`：9 个制度版本 + 7 条 FAQ，按“第 x 条”切片，共 57 个片段 |
| 版本与时效 | 文件目录含 `version`、`status`、`effective_from/to`；草稿、已失效、已下线不参与问答 |
| 角色权限 | 硬过滤：师生用户看不到“心理健康重点关注学生台账”；部门编辑/审核人可见 |
| 校区/受众范围 | 新校区/老校区、本科生/研究生/教职工过滤；条件不足先追问 |
| 冲突识别 | 同一主题出现相反结论（如宿舍路由器）时返回“依据冲突”，并列双方来源，不替用户选择 |
| LangGraph | `understand → check_conditions → retrieve → assess → compose → verify` 条件图；SSE 实时回传节点轨迹 |
| LangChain Prompt | `ChatPromptTemplate` + `StrOutputParser`；证据闭包、逐句引用、金额/时限原文照录 |
| 模型切换 | `GET /api/models`；顶部工具栏选择 Qwen / 本地检索模板；可用 `LLM_EXTRA_MODELS` 扩展 |
| 温度控制与分析 | 0.0–1.5 滑块，按回答落库；看板按温度区间聚合次数与平均延迟 |
| 引用溯源 | `[1]…[n]` 与来源一一对应；抽屉展示文号、条款、版本、状态、生效期、部门、官网链接 |
| MySQL | 会话、消息、意图、引用、知识投影、反馈 7 张表；含旧库增量迁移 |
| 多轮对话 | 最近 5 轮历史注入问题理解；支持“那超过 7 天呢？”追问 |
| 可观测 | 依据状态、置信度、模型、温度、延迟、LangGraph 轨迹、待核实问题、满意度 |
| 部署 | Docker Compose（Nginx + FastAPI + MySQL）；单容器 `Dockerfile.app`；Render/Railway 配置 |

## 2. 快速开始

### 2.1 Docker Compose（推荐）

```powershell
cd D:\项目管理2\smart-qa
# 编辑 .env，至少填 LLM_API_KEY；不要提交 .env
docker compose up -d --build
```

- Web：<http://127.0.0.1:8080>
- API 文档：<http://127.0.0.1:8080/docs>
- 直连后端：<http://127.0.0.1:8000>

启动时会自动建表/增量迁移，并把 `backend/app/data/utibet/` 的 16 个版本投影到 MySQL；首次启动约 16 文档 / 57 切片。

### 2.2 本地开发

```powershell
# 依赖已安装时可跳过
pip install -r backend/requirements.txt
cd frontend; npm install

# 终端 1：后端（默认读取根目录 .env；SQLite + 真实 Qwen）
.\scripts\dev-backend.ps1

# 终端 2：前端
.\scripts\dev-frontend.ps1
```

打开 <http://127.0.0.1:5173>。没有 `.env` 或设置 `LLM_PROVIDER=mock` 时可离线运行；Mock 只用检索片段拼装答案，适合演示流程。

> PyCharm 用户请看 [PyCharm 运行指南](docs/PYCHARM.md)：项目已包含 `.venv` 与共享运行配置，默认在 **8001** 端口启动（避开 Docker 的 8000/8080），并自动托管已构建前端。

### 2.3 环境变量（关键项）

```ini
LLM_PROVIDER=openai
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_MODEL=qwen3.7-plus
LLM_API_KEY=***
BUSINESS_DATE=2026-11-28
ADMIN_TOKEN=change-me-in-production
```

更多见 [.env.example](.env.example)。

## 3. 模型切换与温度

顶部工具栏：

1. **模型**：`qwen`（DashScope，真实生成）或 `mock`（本地检索模板；无 Key 也能演示）。
2. **温度**：0.0–1.5；`0.0–0.3` 适合制度、金额、时限；越高越发散，不建议用于政策引用。
3. **身份/校区/受众**：这些不是装饰，而是检索前的硬过滤条件；切到“未指定”可复现“条件不足先追问”。
4. 回答卡显示模型、温度、依据状态与延迟；右上“温度分析”解释区间取舍。
5. 看板展示不同模型调用量与温度区间平均延迟。

扩展模型（服务端解析，不暴露 Key）：

```ini
LLM_EXTRA_MODELS=[{"id":"deepseek","label":"DeepSeek Chat","provider":"openai","base_url":"https://api.deepseek.com/v1","model":"deepseek-chat","api_key_env":"DEEPSEEK_API_KEY","description":"备用模型"}]
```

## 4. 可信问答的设计

```text
用户问题
  → 理解（校区/受众/年份/主题，短追问结合历史）
  → 条件核对（缺条件 → 明确追问）
  → 检索（角色/状态/生效期/校区/受众硬过滤 + BM25）
  → 证据评估（无证据 → 拒答；相反结论 → 冲突）
  → 生成（只允许用证据，逐句 [E#]）
  → 核验 → [n] 改号 → MySQL 引用/意图/反馈
```

- 文件是知识事实源；MySQL 保存可审计投影与会话数据，避免“改了数据库却不知道文件是什么”。
- 默认只调用一次生成模型；理解、条件、冲突、核验均为确定性规则，降低延迟与幻觉。
- 答案中的 `[E#]/[C#]` 在服务端按实际引用重编号为 `[1]…[n]`，前端抽屉按 `chunk_id` 回到原文。

## 5. 评测结果

- **后端自动化测试：13/13 通过**（`pytest`）。
- **校园评测集：13/13 通过真实 Qwen**：覆盖充分回答、条件不足、依据冲突、失效版本、草稿、越权、下线 FAQ、边界审批。
- **SSE**：`meta → graph… → intent → delta… → citations → structured → done`，节点轨迹可见。
- **MySQL**：Docker 中 16 个版本 / 57 切片；新增 `temperature`、`answer_state`、`chunks.extra` 迁移成功。
- 详细证据见 [测试与验证](docs/TESTING.md)。

评测题示例：

```text
Q02 请假 5 天要办什么手续？
     → 必须命中“学院分管负责人”，且不能出现“学生工作处备案”的 7 天以上口径
Q07 2026级本科新生报到要带哪些材料？
     → 缺校区，必须追问“校区”，不能直接拿新校区文件回答
Q08 新校区宿舍可以自己装路由器吗？
     → 两条现行 FAQ 相反，必须返回“冲突”，不能选一个
Q09 2025级新生报到要带几张照片？
     → 2025 版已失效，必须拒答
Q11 心理健康重点关注学生台账里都有哪些内容？
     → 师生用户不可见，必须拒答；部门编辑可见
```

## 6. 目录

```text
smart-qa/
├─ backend/app/
│  ├─ campus_core/            # LangGraph、LangChain Prompt、BM25、版本/权限过滤
│  │  ├─ domain/ knowledge/ retrieval/ llm/ graph/
│  ├─ services/
│  │  ├─ campus_service.py    # 校园 Agent 装配
│  │  ├─ campus_agent.py      # 图 → SSE → MySQL
│  │  ├─ model_registry.py    # 模型切换
│  │  └─ knowledge_sync.py    # 文件 → MySQL 投影
│  ├─ api/                    # chat / sessions / knowledge / admin / meta
│  ├─ data/utibet/            # 西藏大学示例文档、catalog.json、faq.json、eval_set.json
│  └─ models.py
├─ frontend/src/              # Vue 3 SPA：聊天、引用抽屉、知识库、看板、说明
├─ docker-compose.yml         # Nginx + FastAPI + MySQL
├─ Dockerfile.app             # 单容器（Vue build + FastAPI）
├─ render.yaml / railway.toml # 云部署蓝图
├─ db/schema.sql
└─ docs/
```

## 7. 主要接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康、数据库、文档/切片统计 |
| GET | `/api/meta` | 品牌、角色、校区、受众、模型、温度说明 |
| GET | `/api/models` | 可选模型与温度区间 |
| POST | `/api/chat` | 一次性结构化问答 |
| POST | `/api/chat/stream` | SSE：`meta/graph/intent/delta/citations/structured/done` |
| GET | `/api/sessions?user_id=` | 会话列表 |
| GET | `/api/sessions/{id}` | 历史回放（含结构化与引用） |
| POST | `/api/messages/{id}/feedback` | 赞/踩 + 意见 |
| GET | `/api/knowledge/documents` | 16 个版本的审计清单 |
| POST | `/api/knowledge/search` | 按身份/校区/受众做可见性过滤 + BM25 |
| GET | `/api/knowledge/chunks/{id}` | 引用原文与版本元数据 |
| POST | `/api/knowledge/reindex` | 从文件重建 MySQL 投影（需 admin token） |
| GET | `/api/admin/metrics` | 依据状态/模型/温度/满意度/待核实 |

完整请求/响应见 [API 设计](docs/API.md)。

## 8. 上线

- **Docker Compose**：单机/校内服务器，见 [部署指南](docs/DEPLOYMENT.md)。
- **Render / Railway**：`Dockerfile.app` 单容器 + 外部 MySQL；`render.yaml` / `railway.toml` 已提供。
- **GitHub**：仓库准备与 CI 见 [GitHub 与上线](docs/GITHUB_DEPLOY.md)。
- GitHub Pages 只能托管静态页，不能运行 FastAPI/MySQL；本项目用 GitHub 存代码、Render/Railway 运行 Web 服务。

## 9. 安全与边界

- `.env`、`.env.example` 中的 Key 不要提交；当前工作区 `.env` 若曾暴露，请轮换 DashScope Key。
- 生产必须设置 `ADMIN_TOKEN`，并更换 MySQL 默认密码；建议只在内网/HTTPS 暴露。
- 这是**课程/演示级**实现：未做统一身份认证、多租户、细粒度审计与高并发压测；上线前补齐。
- 示例文档不是西藏大学官方规定；正式使用需替换并建立“业务部门审核 + 发布 + 复核”流程。

## 10. 文档

- [使用文档](docs/USAGE.md) · [完整过程](docs/PROCESS.md) · [系统架构](docs/ARCHITECTURE.md)
- [API](docs/API.md) · [数据库](docs/DATABASE.md) · [方案论证](docs/SOLUTION.md)
- [提示词工程](docs/PROMPT_ENGINEERING.md) · [测试与验证](docs/TESTING.md) · [PyCharm 运行](docs/PYCHARM.md) · [部署](docs/DEPLOYMENT.md) · [Ubuntu 部署记录](docs/UBUNTU_DEPLOY.md) · [GitHub 上线](docs/GITHUB_DEPLOY.md)

---

如果这套系统用于真实校园业务，建议下一步优先做：统一身份认证与角色映射、正式文件审核发布流、监控告警与备份、Alembic 迁移、并发与缓存压测。
