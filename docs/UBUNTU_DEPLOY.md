# Ubuntu 服务器部署记录

## 1. 目标与结果

| 项 | 值 |
|---|---|
| 目标机 | VMware Workstation VM `D:\ubuntu-20.04\Ubuntu-20.04.vmx` |
| 主机名 | `ubuntu` |
| IP | `192.168.235.100` |
| 系统 | Ubuntu 20.04.2 LTS (Focal) |
| 资源 | 2 vCPU / 1.9 GiB RAM / 29 GB 磁盘（部署后剩余约 13 GB） |
| SSH | `ssh ubuntu-server`（root + `~/.ssh/id_ed25519`） |
| Docker | Docker CE **28.1.1**，Compose **v2.35.1** |
| 应用 | `http://192.168.235.100:8080` |
| API | `http://192.168.235.100:8080/docs` |
| 结果 | 前端、后端、MySQL 三容器 `Up (healthy)`；真实 Qwen 对话、引用与 MySQL 落库均通过 |

## 2. 按文档安装 Docker

实际执行与 `Unbuntu安装Docker.md` 一致，差异是**官方源 TLS 握手失败**，因此按文档备选方案改用阿里云镜像。

### 2.1 安装依赖与 GPG

```bash
apt-get update -y
apt-get install -y ca-certificates curl
install -m 0755 -d /etc/apt/keyrings
curl -fsSL http://mirrors.aliyun.com/docker-ce/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
```

### 2.2 软件源

```bash
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
  http://mirrors.aliyun.com/docker-ce/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  > /etc/apt/sources.list.d/docker.list
```

> 首次尝试官方 `https://download.docker.com` 时报 `Could not handshake: Error in the pull function`；切换阿里云源后正常。

### 2.3 安装

```bash
apt-get update -y
apt-get install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker
docker --version          # Docker version 28.1.1
docker compose version    # Docker Compose version v2.35.1
```

### 2.4 镜像加速器与验证

```bash
mkdir -p /etc/docker
cat > /etc/docker/daemon.json <<'EOF'
{
  "registry-mirrors": ["https://docker.xuanyuan.me"]
}
EOF
systemctl daemon-reload
systemctl restart docker
docker info | grep -A2 'Registry Mirrors'
docker run --rm hello-world
```

结果：看到 `Hello from Docker!`，Docker Hub 拉取正常。

## 3. 部署项目

### 3.1 获取代码

```bash
git clone --depth 1 https://github.com/kmoopz/utibet-campus-qa.git /root/smart-qa
cd /root/smart-qa
```

### 3.2 环境变量

本地 `.env` 通过 `scp` 复制到 `/root/smart-qa/.env`，权限 `600`。  
至少包含：

```ini
LLM_PROVIDER=openai
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_MODEL=qwen3.7-plus
LLM_API_KEY=***
BUSINESS_DATE=2026-11-28
COURSE_BRAND=西藏大学校园问答
```

`.env` 未提交 Git；不要把 Key 写入镜像或仓库。

### 3.3 离线导入镜像

Ubuntu VM 访问 Docker Hub 受限，且项目镜像已在宿主机构建好，因此：

```powershell
# 宿主机
docker save -o smart-qa\deploy-images.tar `
  smart-qa-backend:latest smart-qa-frontend:latest mysql:8.0
scp smart-qa\deploy-images.tar ubuntu-server:/root/smart-qa/
```

```bash
# Ubuntu
docker load -i /root/smart-qa/deploy-images.tar
docker images
```

### 3.4 启动

```bash
cd /root/smart-qa
docker compose up -d --no-build
docker compose ps
```

结果：

```
smartqa-frontend  Up (healthy)   0.0.0.0:8080->80/tcp
smartqa-backend   Up (healthy)   0.0.0.0:8000->8000/tcp
smartqa-mysql     Up (healthy)   3306/tcp
```

启动日志：

```
Campus knowledge ready: documents=16 chunks=57 mapping=57 synced=1
Campus agent ready: default_model=qwen profiles=['mock', 'qwen'] db=mysql
```

## 4. 验收

### 4.1 健康检查

```bash
curl http://192.168.235.100:8080/api/health
```

```json
{
  "ok": true,
  "env": "production",
  "database": "ok",
  "llm_mode": "openai",
  "model": "qwen3.7-plus",
  "documents": 13,
  "chunks": 57
}
```

### 4.2 真实 Qwen 对话

问题：`请假超过3天需要谁审批？`

```json
{
  "answer_state": "sufficient",
  "model_id": "qwen",
  "temperature": 0.2,
  "citations": [{"marker": 1, "title": "学生请假管理办法", "article": "第二条"}],
  "answer": "请假3天以上、7天以内（含7天）的，由所在学院分管负责人审批[1]。请假7天以上的，由学院审核后报学生工作处备案[1]。",
  "trace": ["理解问题", "核对校区/受众条件", "检索知识库", "评估证据", "生成回答", "核验引用"]
}
```

### 4.3 MySQL

```bash
docker exec smartqa-mysql mysql -usmartqa -psmartqa_pass smart_qa \
  -e 'SELECT COUNT(*) FROM knowledge_documents; SELECT COUNT(*) FROM knowledge_chunks; SELECT COUNT(*) FROM chat_messages;'
```

结果：16 个版本、57 个切片、对话正常落库。

### 4.4 页面

浏览器打开 <http://192.168.235.100:8080>，标题为「西藏大学 · 校园智能问答」；SSE 节点轨迹、引用抽屉、知识库和看板均可用。

## 5. 日常运维

```bash
ssh ubuntu-server
cd /root/smart-qa

docker compose ps
docker compose logs -f backend
docker compose restart backend
docker compose down          # 保留 MySQL 数据卷
docker compose up -d --no-build
```

更新代码：

```bash
cd /root/smart-qa
git pull
# 若后端/前端镜像有变更，重新构建或从宿主机重新导入镜像
docker compose up -d --no-build
```

VM 重启后：

- Docker 已 `systemctl enable`，容器 `restart: unless-stopped` 会自动恢复；
- 若 VM 未启动，在宿主机执行：
  `E:\VM\vmrun.exe -T ws start "D:\ubuntu-20.04\Ubuntu-20.04.vmx" nogui`

## 6. 安全注意

- `.env` 在 VM 上为 `600`，未进 Git；
- 当前 `ADMIN_TOKEN` 为空（演示环境），生产必须设置强随机值；
- 端口 8080 绑定 `0.0.0.0`，仅建议在内网/VM 网络使用；对公网暴露前需 HTTPS、防火墙、SSO 和限流；
- 示例制度文档不是学校正式规定；
- VM 的 IP 由 VMware DHCP 分配，重启后可能变化；当前 SSH config 指向 `192.168.235.100`，如变化需更新。
