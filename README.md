# 空间机器人飞控智能辅助规划系统

本项目把中文空间任务描述转成候选原子事件，结合本地 RAG 任务记忆与知识资料，再由确定性约束引擎检查时间、发报窗口、能源、算力、光照、地形、容量和运动部件状态，最后输出可解释计划及 Excel 指令表。

## 项目边界

项目根目录为：

```text
/ssd/baorunhui/Desktop/projects/deepseek/open-webui/backend
```

本机 `realpath` 显示为 `/zssd/baorunhui/Desktop/projects/deepseek/open-webui/backend`，两者是同一目录。项目自有代码、RAG 原始/切片/向量数据、Open WebUI 用户数据和本地模型权重均在该目录内，不依赖目录外的自写代码。

运行时仍需要 Docker、Compose、NVIDIA GPU/驱动，以及一个 OpenAI 兼容的外部 `qwen-chat` API。基础镜像由固定版本的公共镜像构建，无需从旧机器迁移 Docker 镜像。OCR、向量化、重排和 Qdrant 均在本机运行。

## 六层结构

```text
app.py                         Flask HTTP 入口
model_layer/                   本机 BGE 模型适配器、权重和外部 Qwen 客户端
rag/                           抓取 → 解析清洗 → 建库 → 在线检索
constraint_engine/             各类确定性约束与统一综合调度器
business/                      任务分解、原子事件库、导出及早期业务能力
openwebui/                     Pipe、Tool、Action 和安装脚本
data/
├── RAG_data/
│   ├── raw/                   原始 PDF/JSON
│   ├── processed/             Markdown、documents.jsonl、chunks.jsonl
│   ├── task_memory/           模拟历史任务案例
│   └── vector_index/          Qdrant 向量索引
├── openwebui_data/            用户、会话、上传文件和飞控导出文件
└── legacy/                    早期工具仍需的样例和参考文件
tests/                         核心回归测试
docs/                          设计和使用文档
```

更完整的调用关系见[项目流程与模块](docs/architecture_and_workflow.md)。

## 快速启动

### 1. 配置外部 Qwen

```bash
cp .env.example .env.local
```

在 `.env.local` 中填写：

```dotenv
OPENAI_API_BASE_URL=https://example.com/v1
OPENAI_API_KEY=replace-me
LLM_API_BASE_URL=https://example.com/v1
LLM_API_KEY=replace-me
LLM_MODEL=qwen-chat
RESET_CONFIG_ON_START=False
```

`.env.local` 不进入 Git。

### 2. 启动完整系统

项目已经包含本机模型和建好的向量索引时：

```bash
docker compose --profile rag-search up -d --build --wait
```

检查三个常驻服务：

```bash
curl http://127.0.0.1:8080/health
curl http://127.0.0.1:5000/health
curl http://127.0.0.1:8765/health
```

对应服务分别是 Open WebUI、飞控业务后端和本地 RAG 检索服务。

### 3. Open WebUI Pipe

Open WebUI 启动后会自动创建或更新 `flight_constraint_planner` Pipe。首次使用空数据库时，先在网页创建管理员账户；启动脚本检测到账户后会自动安装。随后刷新页面，在模型选择器中选择“飞控约束规划”。

需要手动检查时可以执行：

```bash
docker exec open-webui python /backend/openwebui/install_pipe.py
```

### 4. 首次建库或语料更新

抓取并解析：

```bash
./rag/run_full_pipeline.sh
```

增量向量化主语料和任务记忆：

```bash
./rag/indexing/run.sh
```

明确需要清空并重建 `flight_knowledge` collection 时才使用：

```bash
./rag/indexing/run.sh --recreate
```

## 使用

打开 `http://服务器地址:8080`，选择“飞控约束规划”，例如输入：

```text
月球车在 rock_A 采集一份样品放入 slot_1；完成后关闭载荷并收拢机械臂。
```

回答会显示处理链、Open WebUI 原生 RAG 来源、逐项规则校核和原子事件计划，并提供实际指令 Excel 下载链接。

登录后，网页右侧还有系统管理侧栏，可查看服务状态、知识库规模与来源、约束配置、原子事件/实际指令配置和最近的指令文件。知识库页面只读；管理员可以修改约束和指令配置，保存结果会用于后续任务。详见[网页管理侧栏](docs/web_management_console.md)。

## 数据持久化

Compose 使用项目内 bind mount，而不是 Docker 命名卷：

| 容器 | 宿主机目录 | 容器目录 |
|---|---|---|
| `open-webui`、`flight-backend` | `data/openwebui_data/` | `/app/backend/data` |
| `rag-search` | `data/RAG_data/vector_index/` | `/qdrant/storage` |
| `rag-search` | `model_layer/weights/` | `/models`，只读 |

因此重新创建容器不会丢数据。正式迁移时，核心代码通过 Git 获取，RAG 资料和索引通过 GitHub Release 数据包恢复，本地模型在目标机重新下载；Open WebUI 的账户、会话、缓存和历史导出可以不迁移。`docker compose down` 只停止并删除容器；真正删除上述宿主机目录才会删除数据。详细说明见[GitHub 迁移与全新部署](docs/deployment_and_migration.md)和[知识库与数据管理](docs/rag_knowledge_base.md)。

## 常用命令

```bash
docker compose --profile rag-search ps
docker compose logs -f flight-backend open-webui
docker compose --profile rag-search logs -f rag-search

docker compose restart flight-backend open-webui
docker compose --profile rag-search restart rag-search

docker compose --profile rag-search down
```

## 测试

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest \
  tests.test_constraint_engine \
  tests.test_mission_constraints \
  tests.test_task_assistant
```

## 文档索引

- [项目流程、模块、数据流与信任边界](docs/architecture_and_workflow.md)
- [GitHub 迁移、RAG Release 数据包与全新部署](docs/deployment_and_migration.md)
- [知识库、生产语料、向量索引与重建方法](docs/rag_knowledge_base.md)
- [约束引擎规则、接口与场景](docs/constraint_engine.md)
- [Open WebUI 对话入口与展示说明](docs/openwebui_constraint_demo.md)
- [网页管理侧栏、配置权限与截图](docs/web_management_console.md)
- [任务—原子事件—指令目录](docs/task_event_command_catalog.md)
- [模拟任务历史原始文本](docs/synthetic_task_history.md)
