# GitHub 与 Web 上线

## 1. 先说结论

- **GitHub 负责代码、CI、部署触发**；
- **GitHub Pages 不能运行 FastAPI/MySQL**，因此不能直接把本项目完整上线到 Pages；
- 推荐：GitHub 仓库 → Render/Railway（`Dockerfile.app`）→ 外部 MySQL；
- 也可以：GitHub 仓库 → 校内服务器 `docker compose up -d`。

## 2. 本地 Git 初始化

项目根目录是 `D:\项目管理2\smart-qa`。`.env`、`node_modules`、`frontend/dist`、测试数据库已被 `.gitignore` 排除。

```powershell
cd D:\项目管理2\smart-qa
git init
git add .
git commit -m "feat: Tibet University campus QA with LangGraph, model switching and temperature analytics"
git branch -M main
```

检查敏感文件未进入提交：

```powershell
git status --short
git ls-files | Select-String -Pattern '\.env$|node_modules|frontend/dist|\.db$'
```

应无输出（`docs/*.png` 可以提交）。

## 3. 创建 GitHub 仓库并推送

### 3.1 网页创建

1. GitHub → New repository；
2. 名称例如 `utibet-campus-qa`；
3. **不要**勾选初始化 README（本地已有）；
4. Create。

然后：

```powershell
git remote add origin https://github.com/<你的用户名>/utibet-campus-qa.git
git push -u origin main
```

### 3.2 认证方式

- **HTTPS + PAT**：GitHub → Settings → Developer settings → Personal access tokens；推送时用户名填 GitHub 用户名，密码填 PAT（不要用账号密码）；
- **SSH**：`ssh-keygen -t ed25519`，把公钥加到 GitHub → SSH keys，remote 改为 `git@github.com:<user>/<repo>.git`；
- **Git Credential Manager**：Windows 安装 Git 时通常自带，首次 push 会弹浏览器登录。

> 本机当前没有 GitHub CLI/登录态；如果你把仓库地址和可用的认证方式给我，我可以继续执行推送。不要把 PAT 贴在公开聊天/截图里，建议用本机凭据管理器或临时环境变量。

### 3.3 已有仓库/子目录

如果只想把 `smart-qa` 作为仓库根目录：上述命令即可。  
如果要把整个 `D:\项目管理2` 推上去，请先把 `ai-kernel`、`desktop-pet`、`browser-extension` 排除到 `.gitignore` 或移出；当前交付以 `smart-qa` 为准。

## 4. Render 上线（推荐）

### 4.1 准备数据库

Render 目前不提供 MySQL 托管，任选：

- **Railway MySQL**：New Project → MySQL → 复制连接信息，拼成：
  `mysql+pymysql://user:password@host:port/railway?charset=utf8mb4`
- **Aiven MySQL**：创建服务，下载 CA，按 Aiven 文档加 SSL 参数；
- 云厂商 RDS。

要求：允许 Render 出口访问；生产使用独立账号、备份、SSL。

### 4.2 Blueprint 部署

1. Render → New → Blueprint；
2. 选择 GitHub 仓库；
3. Render 读取 `render.yaml`，创建 `utibet-campus-qa` Web Service；
4. 在 Environment 填：
   - `DATABASE_URL`：上一步 MySQL 连接串（Secret）
   - `LLM_API_KEY`：DashScope Key（Secret）
   - `LLM_MODEL`：`qwen3.7-plus`
   - `LLM_BASE_URL`：`https://dashscope.aliyuncs.com/compatible-mode/v1`
   - `BUSINESS_DATE`：`2026-11-28`
   - `ADMIN_TOKEN`：强随机（Blueprint 会自动生成）
5. Deploy；等待健康检查 `/api/health`；
6. 打开 `https://<service>.onrender.com`。

首次启动日志应出现：

```
Campus knowledge ready: documents=16 chunks=57 mapping=57 synced=1
Campus agent ready: default_model=qwen profiles=['mock', 'qwen'] db=mysql
```

### 4.3 Railway 部署

1. Railway → New Project → Deploy from GitHub；
2. 添加 MySQL 插件；
3. 设置 `DATABASE_URL`、`LLM_API_KEY`、`ADMIN_TOKEN`、`BUSINESS_DATE`；
4. Railway 读取 `railway.toml`，使用 `Dockerfile.app`；
5. 生成域名，验证 `/api/health`。

## 5. 自动部署 / CI

`.github/workflows/ci.yml`：

- push/PR 时安装 Python 3.12 依赖并跑 13 个测试；
- Node 22 构建 Vue 并上传 `frontend/dist` artifact。

Render 默认在 `main` 更新时自动部署（`render.yaml` 的 `autoDeploy: true`）；Railway 默认也支持 GitHub 自动部署。

可选：在 GitHub Secrets 增加 `RENDER_DEPLOY_HOOK`，用 `curl` 触发部署；本项目未绑定，避免在无凭据时产生失败流水线。

## 6. 自定义域名 / HTTPS

- Render/Railway 控制台 → Custom Domain → 按提示添加 CNAME/A；
- 平台自动签发 TLS；
- 把 `CORS_ORIGINS` 改为你的域名（单容器同源可保留 `*`，但生产建议精确）；
- 若前面再加 Nginx/CDN，保留 `proxy_buffering off` 给 SSE。

## 7. 上线后验收清单

- [ ] `/api/health`：`env=production`、`database=ok`、`documents=13`、`chunks=57`
- [ ] `/api/models`：默认 qwen、mock 可选
- [ ] Q01/Q02/Q08/Q09/Q11 与评测集一致
- [ ] SSE 首帧/节点事件能到达（不被 CDN 缓冲）
- [ ] 看板模型/温度/依据状态有数据
- [ ] 知识库 16 版本、受限/草稿/失效标签正确
- [ ] `ADMIN_TOKEN` 生效；无 token reindex 返回 401
- [ ] `.env`/Key/数据库密码未在仓库/日志/截图中泄露

## 8. 如果必须用 GitHub Pages

只能部署**静态前端**，且需要：

1. 单独部署后端到 Render/Railway（HTTPS 公网）；
2. 给前端增加 `VITE_API_BASE` 并构建；
3. Pages 配置 SPA fallback（404.html）；
4. 后端 CORS 允许 Pages 域名。

当前前端使用相对 `/api`，单容器/Render 同源部署最稳；Pages 方案需要额外改造，不建议作为正式上线路径。

## 9. 当前仓库状态

已完成：

- GitHub 仓库：<https://github.com/kmoopz/utibet-campus-qa>
- 默认分支 `main`，本地首次提交已推送；
- `.github/workflows/ci.yml` 已启用；
- `render.yaml` / `railway.toml` / `Dockerfile.app` 已提交。

尚未完成（需要你的云平台账号）：

- Render/Railway 创建服务并绑定外部 MySQL；
- 填入 `DATABASE_URL`、`LLM_API_KEY`、`ADMIN_TOKEN`；
- 绑定域名/HTTPS。

一键入口（登录 Render 后按提示填写环境变量）：

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/kmoopz/utibet-campus-qa)

若需要我继续完成 Render 上线，请在本机登录 Render 或提供 Render API Key；不要直接把长期 Token 贴在公开对话中。

命令参考：

```powershell
git remote -v
git push -u origin main
```

