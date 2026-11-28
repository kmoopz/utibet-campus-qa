# 测试与验证

测试分四层：单元/接口/真实模型评测/部署与浏览器。所有数据为校园示例。

## 1. 后端自动化测试

```powershell
cd D:\项目管理2\smart-qa\backend
$env:PYTHONPATH='.'
python -m pytest -q -p no:cacheprovider -p no:tmpdir
```

结果：**13 passed**（Python 3.14 本机；CI 使用 3.12）。

覆盖：

1. 健康/元数据/模型列表；
2. 路由器冲突 → `依据冲突` + 双方引用；
3. 缺校区 → `条件不足` + 追问 + 无引用；
4. 请假 >3 天 → 充分 + `[n]` 与引用一一对应；
5. 2025 失效/食堂草稿/心理台账（师生）→ `未检索到依据`；部门编辑心理台账 → 有依据；
6. SSE：`meta → graph… → intent → delta… → citations → structured → done`，节点含检索/生成；
7. 反馈、看板、温度落库与温度分桶；
8. 知识库 16 版本、草稿/失效/受限元数据、检索测试、chunk 详情、reindex；
9. 输入校验与 404 错误形状；
10. 加载器、可见性过滤（状态/权限/时效）、BM25、冲突规则。

> 本机 pytest 临时目录存在 ACL 限制，命令带 `-p no:tmpdir`；conftest 使用项目内 `data/pytest`。普通 Linux/Windows 环境可省略。

## 2. 真实 Qwen 评测（13 题）

脚本：读取 `backend/app/data/utibet/eval_set.json`，逐题 POST `/api/chat`：

```json
{
  "model": "qwen",
  "temperature": 0.1,
  "role": "师生用户",
  "campus": "新校区（Q07 为空）",
  "audience": "本科生"
}
```

判定：`answer_state` 匹配期望 + `must_contain` 全命中 + `must_not_contain` 全不出现。

结果：**13/13 通过**。

| 题 | 期望 | 实际 |
|---|---|---|
| Q01 请假 >3 天 | 充分 / 学院分管负责人 | ✅ |
| Q02 请假 5 天 | 充分；不含 7 天以上备案口径 | ✅ |
| Q03 研究生借书 | 20 册 / 60 天 | ✅ |
| Q04 逾期 | 充分 / 逾期 | ✅（补充“逾期未还”查询扩展后） |
| Q05 一等奖 | 3000；不含 2000/1000 | ✅ |
| Q06 2026 报到材料 | 录取通知书/准考证；不含 3 张 | ✅ |
| Q07 缺校区 | 条件不足 / 校区 | ✅ |
| Q08 路由器 | 依据冲突 | ✅ |
| Q09 2025 照片 | 未检索到依据 | ✅ |
| Q10 校歌 | 未检索到依据 | ✅ |
| Q11 心理台账（师生） | 未检索到依据 | ✅ |
| Q12 食堂草稿 | 未检索到依据 | ✅ |
| Q13 补卡费用 | 20；不含 15 | ✅ |

典型延迟：Qwen 单题约 6–20 秒（含一次生成调用）。Q08 冲突、Q07 追问不调用生成模型，通常 <1 秒。

## 3. 模型切换与温度

- Docker 中 `/api/models`：`qwen` + `mock`，默认 `qwen`；
- `model=mock`：`mock-campus-v1`，毫秒级；
- `model=qwen, temperature=0.8`：回答正常，`structured.temperature=0.8`，`chat_messages.temperature` 落库；
- 看板 `models` 出现 `qwen3.7-plus` / `mock-campus-v1`，`temperatures` 三档均有计数；
- 温度不影响硬过滤/冲突/拒答，只影响生成措辞。

## 4. MySQL / Docker 验证

```powershell
docker compose up -d --build
docker compose ps
```

结果：

```
smartqa-frontend  Up (healthy)
smartqa-backend   Up (healthy)
smartqa-mysql     Up (healthy)
```

启动日志：

```
Campus knowledge ready: documents=16 chunks=57 mapping=57 synced=1
Campus agent ready: default_model=qwen profiles=['mock', 'qwen'] db=mysql
```

MySQL 验证：

```sql
SHOW COLUMNS FROM chat_messages LIKE 'temperature';   -- float
SHOW COLUMNS FROM chat_messages LIKE 'answer_state';  -- varchar(32)
SHOW COLUMNS FROM knowledge_chunks LIKE 'extra';      -- json
SELECT COUNT(*) FROM knowledge_documents;             -- 16
SELECT COUNT(*) FROM knowledge_chunks;                -- 57
```

真实 Qwen 经 Nginx（8080）验证：

- 冲突题：`answer_state=conflict`，2 条已发布来源；
- 图书馆题：`answer_state=sufficient`，答案含 20 册/60 天与引用；
- Mock 题：毫秒级返回，引用 3 条；
- 看板模型/温度/依据状态聚合正常。

SSE 经 Nginx：

```
meta, graph×6, intent, delta×N, citations, structured, done
```

## 5. 前端/浏览器

使用 Chrome Headless + CDP（真实点击，不是只截静态页）：

- 桌面 1440：工具栏模型/温度/身份/校区/受众；提问 → 流式阶段 → 回答 → 依据状态/引用卡/反馈/继续问；
- 移动 390（CDP 设备模拟）：`document.documentElement.scrollWidth=390`，无横向溢出；工具栏换行；引用在行内展示；
- 引用抽屉：原文、条款、版本、状态、生效期、官网链接；
- 知识库：16 版本、状态标签、角色/校区过滤检索；
- 看板：依据状态、模型、温度、满意度、待核实；
- 无控制台异常。

截图见 `docs/campus-*.png`。

## 6. 已知测试缺口

- 未做并发/压测、长连接/断线重连、限流测试；
- 未做真实 SSO/多租户权限测试（当前角色由请求参数模拟）；
- 未对每个条款做人工法律/业务准确性校验（示例数据）；
- 未测试所有 Qwen 版本/其他模型供应商；
- 未做正式迁移工具（Alembic）与回滚演练。

## 7. 复现命令

```powershell
# 后端测试
cd backend
$env:PYTHONPATH='.'
python -m pytest -q -p no:cacheprovider -p no:tmpdir

# 前端构建
cd ../frontend
npm ci
npm run build

# 全栈
cd ..
docker compose up -d --build
curl http://127.0.0.1:8080/api/health
```
