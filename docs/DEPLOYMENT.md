# 部署指南

## 1. 方案选择

| 场景 | 方案 |
|---|---|
| 校内服务器 / 单机演示 | `docker compose up -d --build`：Nginx + FastAPI + MySQL |
| 已完成的 Ubuntu VM | <http://192.168.235.100:8080>，见 [Ubuntu 部署记录](UBUNTU_DEPLOY.md) |
| 云平台（Render/Railway/Fly.io） | `Dockerfile.app` 单容器 + 外部托管 MySQL |
| 本地开发 | SQLite + Vite；Mock 或真实 Qwen |
| GitHub | 代码托管 + CI；不直接运行后端（Pages 不支持 Python/MySQL） |

> 本项目最低生产依赖：FastAPI 进程 + MySQL 8 + 一个 OpenAI 兼容模型。前端由 FastAPI/Nginx 托管，不需要单独 Node 运行时。

## 2. Docker Compose（单机/校内）

### 2.1 准备

```powershell
cd D:\项目管理2\smart-qa
Copy-Item .env.example .env
# 编辑 .env：
#   LLM_PROVIDER=openai
#   LLM_API_KEY=***
#   LLM_MODEL=qwen3.7-plus
#   ADMIN_TOKEN=<强随机值>
```

`.env` 不要提交。Compose 会读取根目录 `.env` 注入后端。

### 2.2 启动

```powershell
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

预期：

```
smartqa-mysql     Up (healthy)
smartqa-backend   Up (healthy)
smartqa-frontend  Up (healthy)
```

- Web：<http://127.0.0.1:8080>
- API：<http://127.0.0.1:8000>、`/docs`
- MySQL 不暴露到宿主机（仅 Compose 网络）。

首次启动：建表 → 增量迁移 → 从文件同步 16 个版本/57 切片 → 健康检查。

### 2.3 常用运维

```powershell
docker compose logs -f backend
docker compose restart backend
docker compose down            # 保留 mysql_data 卷
docker compose down -v         # 删除数据库卷（危险）
docker exec smartqa-mysql mysql -usmartqa -p smart_qa -e "SELECT COUNT(*) FROM knowledge_chunks;"
```

### 2.4 更新知识

```powershell
# 修改 backend/app/data/utibet/ 下的 catalog.json / faq.json / documents/*.md
# 方式 A：重启后端，启动时自动检测/同步（已有投影会跳过；需要强制重建时用 B）
docker compose restart backend
# 方式 B：带 admin token 调用 reindex
curl -X POST http://127.0.0.1:8000/api/knowledge/reindex -H "x-admin-token: <token>"
```

文件是事实源；不要只改 MySQL。修改 `catalog.json` 的 `effective_from/to`、`status`、`allowed_roles`、`scope_*` 会直接影响可见性。

## 3. 单容器（Render / Railway / Fly.io）

`Dockerfile.app` 会先构建 Vue，再把 `dist` 复制进 FastAPI 镜像；FastAPI 在 `/` 托管 SPA，`/api` 提供接口。适合只有一个公网端口的 PaaS。

### 3.1 准备外部 MySQL

Render 本身不提供 MySQL（截至写作时），可选：

- **Railway MySQL**：创建 MySQL 服务，复制 `mysql://...` 连接串，改成 `mysql+pymysql://...?charset=utf8mb4`；
- **Aiven for MySQL**：创建实例，使用 CA/SSL（连接串加 `?ssl_ca=...` 或平台提供的参数）；
- 云厂商 RDS/自建 MySQL。

数据库需允许云平台出口 IP；生产建议独立账号、最小权限、自动备份。

### 3.2 Render

1. 把仓库推到 GitHub；
2. Render → New → Blueprint → 选择仓库（`render.yaml`）；
3. 在环境变量中填：
   - `DATABASE_URL`（secret）
   - `LLM_API_KEY`（secret）
   - `LLM_MODEL` / `LLM_BASE_URL`（默认 Qwen）
   - `ADMIN_TOKEN`（Blueprint 自动生成）
   - `BUSINESS_DATE=2026-11-28`
4. 部署；健康检查 `/api/health`；
5. 首次启动自动建表/投影；查看 Logs 中 `Campus knowledge ready: documents=16 chunks=57`；
6. 绑定自定义域名 + HTTPS；
7. 免费实例会休眠，首请求慢；生产用 paid/常驻。

### 3.3 Railway

1. New Project → Deploy from GitHub；
2. 添加 MySQL 插件；
3. 设置 `DATABASE_URL`、`LLM_API_KEY`、`ADMIN_TOKEN`、`BUSINESS_DATE`；
4. Railway 读取 `railway.toml`，用 `Dockerfile.app` 构建，健康检查 `/api/health`；
5. 生成公网域名。

### 3.4 上线后检查

```powershell
curl https://<domain>/api/health
curl https://<domain>/api/models
curl -X POST https://<domain>/api/chat -H "content-type: application/json" -d '{"message":"请假超过3天需要谁审批？","model":"qwen","temperature":0.1,"role":"师生用户","campus":"新校区","audience":"本科生"}'
```

检查：

- `env=production`、`database=ok`；
- `documents=13`、`chunks=57`（全部版本在知识库页面为 16）；
- 真实 Qwen 返回带 `answer_state=sufficient` 和 `citations`；
- 切 `role=师生用户` 问心理台账 → `no_evidence`；切 `部门编辑` → 有依据；
- 温度 0.8 的回答能在看板模型/温度分桶中出现。

## 4. 环境变量

| 变量 | 必填 | 说明 |
|---|---|---|
| `DATABASE_URL` | 生产 | `mysql+pymysql://user:pass@host:3306/db?charset=utf8mb4` |
| `LLM_PROVIDER` | 是 | `openai`/`mock` |
| `LLM_BASE_URL` | 是 | DashScope 兼容地址 |
| `LLM_MODEL` | 是 | 例如 `qwen3.7-plus` |
| `LLM_API_KEY` | 是 | 只放服务端 |
| `LLM_EXTRA_MODELS` | 否 | JSON 数组，扩展可选模型 |
| `BUSINESS_DATE` | 建议 | 固定评测基准日，避免时间漂移 |
| `ADMIN_TOKEN` | 生产必填 | 知识重建鉴权 |
| `CORS_ORIGINS` | 否 | 单容器同源可 `*`；多域名时精确列出 |
| `FRONTEND_DIST` | 单容器 | `/app/frontend/dist` |
| `COURSE_BRAND`/`SUPPORT_*` | 否 | 品牌/联系信息 |

## 5. 安全清单

- [ ] `.env` 未提交；Key 已轮换（如曾出现在聊天/截图）
- [ ] MySQL 强密码，不对公网 3306 开放；使用 SSL
- [ ] `ADMIN_TOKEN` 强随机；`/docs` 与 admin 接口按需限制
- [ ] HTTPS + 安全响应头（当前应用设置 nosniff/referrer-policy；TLS 由平台/Nginx 提供）
- [ ] 接入统一身份认证，角色由网关注入，禁止前端自选身份用于生产权限
- [ ] 数据库定时备份 + 恢复演练
- [ ] 日志脱敏（不要记录 Key/完整个人信息）
- [ ] 监控：健康检查、错误率、P95、模型费用

> 当前“身份/校区”由前端选择，是为了演示过滤逻辑；**生产必须改为服务端可信身份**，否则用户可自选“部门编辑”越权。

## 6. 故障排查

| 现象 | 排查 |
|---|---|
| 启动 `database unavailable` | `DATABASE_URL`、MySQL 健康、网络/SSL |
| `LLM_API_KEY` 未配置/401 | `.env`/平台 secret；Qwen Key 是否有效 |
| 页面 404/空白 | 单容器 `FRONTEND_DIST` 是否指向 dist；Nginx 是否正确代理 |
| 回答总是“未检索到依据” | 角色/校区/受众过滤；`BUSINESS_DATE`；文档状态/生效期 |
| 引用抽屉打不开 | `chunk_id` 为空或投影未同步；`/api/knowledge/reindex` |
| SSE 一次性到达 | Nginx `proxy_buffering off`、`X-Accel-Buffering: no` |
| 温度/模型看板为空 | 旧消息无字段；发一轮新对话即可 |

## 7. 回滚

- 代码：GitHub 回退 commit，Render/Railway 重新部署；
- 数据库：迁移为增量列，不删旧列；回滚代码不会破坏旧数据；
- 知识：回到上一版文件 + reindex；
- 不建议直接 `down -v`，除非确认无数据价值。
