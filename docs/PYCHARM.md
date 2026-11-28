# 在 PyCharm 中运行本项目

项目已包含可用的 `.venv` 和 PyCharm 运行配置。默认用 **SQLite + 真实 Qwen**，不需要启动 MySQL；Docker 的 8000/8080 端口保持不动，本地 PyCharm 后端使用 **8001**。

## 1. 打开项目

PyCharm → **Open** → 选择：

```text
D:\项目管理2\smart-qa
```

不要只打开 `backend` 或 `frontend` 子目录；项目根目录才能正确读取 `.env`、`frontend/dist` 和 `backend/app/data/utibet`。

## 2. 设置 Python 解释器

已创建：

```text
D:\项目管理2\smart-qa\.venv\Scripts\python.exe
```

PyCharm：

**File → Settings → Project: smart-qa → Python Interpreter → Add Interpreter → Existing**  
选择上面的 `.venv\Scripts\python.exe`。

如果解释器列表里已有 `.venv`，直接选它。若依赖缺失，打开 PyCharm Terminal：

```powershell
cd D:\项目管理2\smart-qa
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

## 3. 一键运行后端

项目已提供共享运行配置：

```text
.run/Backend FastAPI (8001).run.xml
```

如果 PyCharm 没有自动显示，执行 **File → Reload from Disk**，右上角运行配置选择：

```text
Backend FastAPI (8001)
```

点击绿色 Run。

等价手动配置：

| 项 | 值 |
|---|---|
| Script | `D:\项目管理2\smart-qa\backend\run.py` |
| Working directory | `D:\项目管理2\smart-qa\backend` |
| Interpreter | `D:\项目管理2\smart-qa\.venv\Scripts\python.exe` |
| Environment | `PYTHONPATH=D:\项目管理2\smart-qa\backend`；`UVICORN_PORT=8001` |

启动后打开：

- 页面：<http://127.0.0.1:8001>
- API 文档：<http://127.0.0.1:8001/docs>

后端会自动托管已构建的 `frontend/dist`，所以**只运行 Python 就能看到完整页面**。

## 4. 前端开发模式（可选）

修改 Vue 代码时，需要 Vite 热更新：

```powershell
cd D:\项目管理2\smart-qa\frontend
$env:VITE_API_TARGET='http://127.0.0.1:8001'
npm run dev
```

打开 <http://127.0.0.1:5173>。

- 不设置 `VITE_API_TARGET` 时，Vite 默认代理到 8000（Docker 后端），会连错实例；
- 只改后端时不需要启动 Vite，直接刷新 8001 即可；
- 修改前端后若要 8001 页面生效：`npm run build`，再刷新 8001。

## 5. 数据库与模型

当前 `.env`：

```ini
DATABASE_URL=sqlite:///./data/smart_qa.db
LLM_PROVIDER=openai
LLM_MODEL=qwen3.7-plus
```

- SQLite 文件会在 `D:\项目管理2\smart-qa\data\smart_qa.db` 自动创建；
- 启动时自动建表、增量迁移、同步 16 个版本/57 个切片；
- 使用真实 Qwen，读取 `.env` 的 Key；
- 不配置 Key 时把 `LLM_PROVIDER=mock`，可离线演示。

> 不要提交 `.env`。它已在 `.gitignore` 中。

## 6. 调试

1. 运行配置里把 `UVICORN_RELOAD` 设为 `0`（默认已是 0），否则断点可能落在 reload 子进程；
2. 在 `backend/app/services/campus_agent.py`、`campus_core/llm/fast_chains.py`、`retrieval/retriever.py` 设断点；
3. 用 Debug 启动 `Backend FastAPI (8001)`；
4. 前端请求 <http://127.0.0.1:8001/api/...> 会进入同一个进程。

## 7. 运行测试

PyCharm Terminal：

```powershell
cd D:\项目管理2\smart-qa\backend
$env:PYTHONPATH='.'
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -p no:tmpdir
```

预期：`13 passed`。

## 8. 常见问题

**端口 8001 被占用？**
改 `backend/run.py` 或环境变量 `UVICORN_PORT=8002`，同时 Vite 的 `VITE_API_TARGET` 改 8002。

**页面 404 或空白？**
确认 `frontend/dist/index.html` 存在；没有就执行：
```powershell
cd frontend
npm install
npm run build
```

**提示 `No module named app`？**
Working directory 必须是 `backend`，或在运行配置加 `PYTHONPATH=...\backend`。

**提示 SQLite 无法打开？**
确认项目根目录 `data` 目录可写；`backend/app/db.py` 会把相对路径解析到项目根目录。

**不想用 PyCharm 运行，想用命令行？**
```powershell
cd D:\项目管理2\smart-qa
.\scripts\dev-backend.ps1
```
然后打开 <http://127.0.0.1:8001>。
