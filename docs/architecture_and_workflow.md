# 项目流程、模块与信任边界

## 1. 系统定位

系统面向空间机器人遥操作的演示验证，目标是把中文任务转成一个经过确定性规则校核、可解释且可导出的可行方案。系统不求全局最优，不连接真实设备，也不把大模型判断当作安全结论。

## 2. 主处理链

```text
用户中文任务
  ↓
Open WebUI Pipe：识别 Demo 场景，准备可信状态/窗口/几何
  ↓
POST /schedule/from-task
  ├─ RAG 检索项目任务记忆
  ├─ 外部 qwen-chat 生成白名单内候选原子事件
  └─ 约束引擎按可信上下文重新规划和校核
       ├─ 时间与发报窗口
       ├─ 能源与光照
       ├─ 算力
       ├─ 地形与位置
       ├─ 样品/数据容量
       └─ 运动部件与状态转移
  ↓
原子事件计划 → 一对多实际指令 → Excel
  ↓
对话结果 + Open WebUI 原生 RAG 来源 + 下载链接
```

结构化调用方也可直接向 `POST /schedule` 提交原子事件和上下文，绕过 RAG 与 Qwen。

## 3. 六层模块

### 3.1 模型层 `model_layer/`

| 文件/目录 | 职责 |
|---|---|
| `external_llm.py` | 唯一外部模型边界，统一调用 OpenAI 兼容的 `qwen-chat` |
| `rag_models.py` | 本机 BGE-M3 编码器和 bge-reranker-v2-m3 重排器 |
| `download.py` | 一次性下载本地 BGE 权重 |
| `weights/` | 本机模型文件，Git 忽略，挂载到 RAG 容器 `/models` |

模型层只负责推理调用，不负责业务决策。Qwen 只能提出候选事件；BGE 只负责召回和排序。

### 3.2 RAG 层 `rag/`

```text
rag/
├── acquisition/    NASA Standards、LLIS 抓取
├── processing/     Docling/RapidOCR 解析、清洗、表格修正、切片
├── task_memory/    模拟项目历史任务转切片
├── indexing/       BGE-M3 向量化、Qdrant collection 与增量建库
└── retrieval/      常驻检索 API、BGE 召回和 reranker 重排
```

离线链为 `acquisition → processing → indexing`；在线链为 `retrieval`。Docling 和建库任务完成后退出，在线常驻的是 Qdrant、BGE-M3、reranker 和 FastAPI。

### 3.3 约束引擎层 `constraint_engine/`

| 路径 | 职责 |
|---|---|
| `engine.py` | 唯一公共入口，按 `arm / rover / optical_satellite` 综合调度 |
| `common.py` | 时间窗、数值和输入格式的公共验证类型 |
| `arm_scheduler.py` | 在轨机械臂状态链、反馈 guard 和指令排布 |
| `mission_scheduler.py` | 月球车/光学卫星的综合排程与有限自动修正 |
| `rules/time.py` | 发报、传播、执行、反馈和下行时隙 |
| `rules/energy.py` | 逐事件耗能、光照回充和保底电量 |
| `rules/compute.py` | 单事件及候选并发算力检查 |
| `rules/illumination.py` | 光照窗口运算和简化月面昼夜模型 |
| `rules/terrain.py` | 栅格边界、禁行格和最短可通行路径 |
| `rules/capacity.py` | 样品仓和数据存储容量 |
| `rules/motion.py` | 行驶、停车、展臂和收臂互斥/前置状态 |

`engine.py` 是总入口；各规则文件只表达一种约束，场景调度器负责组合规则、自动移时/等待/绕障/补前置动作，并在无解时阻断输出。

### 3.4 业务逻辑层 `business/`

| 文件 | 职责 |
|---|---|
| `atomic_events.py` | A01–A27 原子事件、持续时间、资源和实际指令展开定义，以及机械臂构型图 |
| `task_planning.py` | RAG 案例注入、Qwen 候选事件解析、规则审计说明 |
| `plan_export.py` | 实际指令、原子事件和规则校核 Excel 导出 |
| `paths.py` | 用户导出目录等运行路径 |
| `arm_graph.py` | 早期机械臂构型路径接口 |
| 其余 `program_* / station_* / legacy_*` | 合并后的早期文档解析、测站筛选和原子事件兼容能力 |

旧版 `atom` 能力仍包含执行模型生成 Python 的历史设计，仅用于兼容旧 Demo；新的 `/schedule` 链路不执行模型代码。

### 3.5 Open WebUI 层 `openwebui/`

| 路径 | 职责 |
|---|---|
| `functions/flight_constraint_pipe.py` | 对话入口、场景上下文、进度事件、citation 和结果渲染 |
| `tools/`、`actions/` | 早期 Open WebUI Tool/Action |
| `install_pipe.py` | 把 Pipe 安装或更新到 Open WebUI 数据库 |
| `start_with_pipe.sh` | 启动 WebUI，并在用户就绪后自动安装 Pipe |

Open WebUI 本体由 `open-webui:ustc.1.0` 镜像封装；项目代码以只在本机可控的 `/backend` 挂载进入容器。

### 3.6 数据层 `data/`

```text
data/
├── RAG_data/
│   ├── raw/             原始 PDF/JSON
│   ├── processed/       清洗正文、文档记录和切片
│   ├── task_memory/     项目任务记忆切片
│   └── vector_index/    Qdrant 持久化数据
├── openwebui_data/      用户、会话、上传文件和 flight_exports
└── legacy/              早期业务工具所需参考数据
```

`raw/processed/task_memory` 是建库输入，`vector_index` 是可由这些输入和同一 BGE 模型重新生成的检索产物。Open WebUI 用户数据不能通过 RAG 重建，应优先备份。

## 4. Docker 服务与挂载

| 服务 | 生命周期 | 端口 | GPU | 项目内持久化目录 |
|---|---|---:|---|---|
| `open-webui` | 常驻 | 8080 | 否 | `data/openwebui_data/` |
| `flight-backend` | 常驻 | 5000 | 否 | 共享 `data/openwebui_data/flight_exports/` |
| `rag-search` | 常驻 | 8765，仅本机 | 是 | `data/RAG_data/vector_index/`、`model_layer/weights/` |
| `rag-pipeline` | 一次性 | 无 | 可选 | 读写 `data/RAG_data/raw/processed/` |
| `rag-indexer` | 一次性 | 无 | 是 | 读取切片并写入常驻 Qdrant |

所有持久数据均为项目目录 bind mount。容器重建不会删除数据，项目整体复制也会带走运行状态。

## 5. 信任边界

- 可信输入：调用方提供的初始状态、时间窗口、地形、机械臂扫掠路径和指向几何；
- 非可信建议：RAG 文档、模拟任务案例和 Qwen 输出；
- 最终门禁：确定性约束引擎；冲突时 `commands=[]`；
- 输出性质：仿真计划，不是遥测确认，不可直接上注；
- 尚未覆盖：真实星历/地形阴影、真实协议、遥测闭环、仿真平台和任务成功率验证。
