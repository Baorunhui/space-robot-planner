# RAG 知识库：数据来源、处理流程与重建方法

## 1. 这套知识库解决什么问题

本项目要把用户的一句自然语言任务，逐步变成可校核的原子事件和实际指令。大模型能够理解语言，但只靠模型自身记忆，很难稳定给出航天任务中的操作原则、历史教训和项目内已有案例。因此，在调用 `qwen-chat` 生成候选事件前，系统先从知识库中找出与当前任务最接近的材料，并把这些材料作为参考上下文交给模型。

目前知识库由三部分组成：

1. **NASA Technical Standards**：提供正式的工程标准、操作原则、术语和安全要求；
2. **NASA Lessons Learned Information System（LLIS）**：提供真实任务中出现过的问题、原因、教训和改进建议；
3. **项目任务记忆**：提供与本 Demo 直接对应的中文任务案例，说明“任务条件—事件编排—约束处理”的关系。

三者的作用不同：NASA Standards 说明普遍应遵循的原则，LLIS 说明过去发生过什么以及怎样避免重演，项目任务记忆则给出与当前原子事件库最接近的编排示例。检索结果是候选计划的参考资料，最终时间、能源、算力、地形和部件状态由确定性约束引擎逐项计算。

## 2. 为什么选择这些数据源

前期调研了 10 类公开航天数据。选型重点是：资料是否接近任务规划和操作决策层，是否包含可复用的规则或经验，格式是否适合批量解析，以及它能否对当前 Demo 的任务编排提供帮助。

表内规模是调研时的近似值；“小样”是当时为观察格式抓取的 5 个样本，并不是当前生产库的数量。

| 来源 | 规模与常见格式 | 主要内容 | 抓取和处理 | 与本项目的关系 | 结论 |
|---|---|---|---|---|---|
| **NASA NTRS** | 约 64.7 万条记录；PDF、PPTX、JSON 元数据；小样 5 个/23.92 MiB | 技术论文、会议报告、科研项目汇报、少量任务运行总结 | 检索 API 和下载链接稳定；部分记录没有全文 | 研究成果很多，但操作规则和任务编排资料占比较低 | 首期不批量入库；以后按具体课题补充 |
| **NASA Technical Standards** | NASA 级标准约 84 项，另有中心标准、手册和指南；PDF、HTML；小样 5 个/6.10 MiB | 飞行系统运行、安全与任务保证、异常管理、软件安全、术语和评审要求 | 目录容易获取，附件地址需从标准详情页提取；数字 PDF 可由 Docling 解析 | 权威、跨任务通用，知识层级与操作原则和约束解释一致 | **生产库主来源** |
| **CCSDS** | 约 214 份现行出版物；协议 PDF、字段表、状态机；小样 5 个/4.10 MiB | 数据包、遥控/遥测链路、编码和任务运行接口协议 | 目录数据嵌在网页脚本中，解析目录后可直接下载 PDF | 偏通信协议层；当前 Demo 尚未实现协议编码 | 当前不入库；协议层开发时再接入 |
| **JPL Deep Space Network** | 多套模块化手册；PDF、XLSX/XLSM、纯文本参数表；小样 5 个/3.43 MiB | 地面站覆盖、可见性、频率、天线配置、链路连续性和时延 | 下载容易，附件格式较多 | 与发报和通信窗口有关，但比当前任务规划更底层 | 暂缓；接入真实通信约束时使用 |
| **Apollo 11 archive** | 单次任务有数十份规则、飞行计划、检查单和通信记录；扫描 PDF、HTML、图片；小样 5 个/39.16 MiB | 任务规则、人工检查单、操作流程和地面通信历史 | 老式页面和扫描件较多，OCR 与版面恢复工作量大 | 有操作参考价值，但年代、型号和人工作业方式与当前 Demo 差异较大 | 首期不入库 |
| **ISS / Canadarm2 robotics** | 公开资料较少且分散；HTML、事实手册 PDF；小样 5 个/2.09 MiB | Canadarm2、Dextre 的组成、能力、典型任务和历史介绍 | 抓取容易，详细飞行操作规程公开较少 | 适合了解设备，不足以建立前置条件、禁限规则和完整步骤 | 当前不入库 |
| **NASA flight-software repositories** | cFS、CCDD、EdsLib、F´、NOS3 等仓库合计约 1.5 GB；代码、Markdown、XML/EDS、FPP、JSON/CSV；小样 5 个/0.14 MiB | 飞控软件框架、命令与遥测字典、数据包结构、仿真接口 | GitHub 文件结构清楚，结构化格式便于解析 | 说明“指令怎样定义和分发”，不是“任务应怎样规划” | 暂缓；仿真接入和底层指令 Schema 阶段使用 |
| **NASA PDS** | 约 8588 万产品记录，Product_Document 约 3.9 万项；PDS4 XML/LBLX、PDF、表格和科学数据；小样 5 个/0.02 MiB | 行星科学档案、任务和仪器元数据、数据产品引用 | API 可筛选；XML label 通常只是目录卡，还要继续下载其引用的正文或数据 | 科学数据多，操作规范少；只抓 label 时有效文本很少 | 当前不入库 |
| **ESA OPS-SAT / anomaly datasets** | OPS-SAT-AD 约 19.5 MB，三任务异常数据约 11.6 GB；CSV、标签、Notebook；小样 5 个/18.61 MiB | 遥测时序、统计特征和异常标注 | Zenodo 下载稳定，原始遥测文件较大 | 属于任务运行产物，适合异常检测和真实任务记忆，不是操作标准 | 暂缓；历史任务数据阶段再接入 |
| **NASA LLIS** | 数千级经验条目；JSON 字段内包含 HTML 表格、列表和重复文本；小样 5 个/0.09 MiB | 任务事件、问题原因、教训、建议和适用阶段 | 单条页面容易获取，没有方便的全量导出接口；入库前需要清洗 | 与风险识别、异常处置和操作原则高度相关 | **生产库主来源** |

调研后的首期组合是 **NASA Technical Standards + NASA LLIS + 项目任务记忆**。它既包含正式标准与真实经验，也包含能直接命中当前中文任务的项目案例。以后接入真实型号、仿真器和历史任务日志时，可以继续按同一格式增加数据源。

### 两类容易误解的资料

**Flight software** 指 cFS、F´、CCDD、EdsLib、NOS3 等飞控软件框架、数据字典和仿真环境。它们适合定义命令名称、参数、数据包、遥测点和软件接口，未来可用于把原子事件映射到统一的底层指令格式；它们通常不回答“为什么要按这个顺序安排任务”。

**PDS label** 是科学数据产品的目录卡。XML 中记录任务、仪器、版本、文件名、校验值和引用关系，真正的 PDF、表格、图像或测量数据通常在另一个文件中，所以只下载 label 会显得信息量很低。

## 3. 当前生产库有多少数据

当前已处理的数据如下：

| 数据源 | 原始文档 | 切片 | 主要语言 |
|---|---:|---:|---|
| NASA Technical Standards | 84 | 18,672 | 英文 |
| NASA LLIS | 2,127 | 9,290 | 英文 |
| 项目任务记忆 | 15 条案例 | 15 | 中文 |
| **合计** | **2,226 项** | **27,977 个候选切片** | 中英混合 |

网络文档正文约 3,303 万字符。建库时排除了 1 个只有外部链接、没有可用正文的条目，因此 Qdrant collection `flight_knowledge` 当前有 **27,976 个 points**。

项目数据目录目前约为：原始语料 203 MB、解析和切片结果约 50 MB、Qdrant 向量索引约 179 MB；两个本地 RAG 模型及其缓存约 4.7 GB。实际占用会随文件系统和模型缓存略有变化。

## 4. 三种原始格式怎样变成同一种知识记录

### 4.1 NASA Standards：PDF

标准原文以数字 PDF 为主，包含普通段落、标题、规则表、术语表和少量版式复杂的表格。处理程序先用 Docling 恢复阅读顺序和表格结构，遇到图片页时由 RapidOCR 补充识别，再做空白、页眉页脚和重复表格内容清理，最终保存为 Markdown。

### 4.2 NASA LLIS：JSON 与 HTML 混合字段

每条 LLIS 记录包含标题、编号、日期、机构，以及 `drivingEvent`、`lesson`、`recommendation` 等字段；部分字段内部仍是 HTML。清洗时去掉 HTML 标签和重复内容，恢复列表与表格，并按“发生了什么—得到什么教训—建议怎样改进”组织成连续正文。

### 4.3 项目任务记忆：Markdown

项目任务记忆由人工编写，原文在[模拟任务历史原始文本](synthetic_task_history.md)。每条案例包括任务条件、初始状态和窗口、采用的原子事件编排，以及遇到约束时怎样处理。构建脚本将每条 `CASE` 转成一个独立 JSONL 切片。

这份文件不是单元测试或测试断言，而是 Demo 的一小组**模拟历史任务语料**。它同时方便人阅读和修改；真正的自动化测试位于 `tests/`。

## 5. 从原始文件到可检索向量库

整条生产流程如下：

```text
公开网站与项目案例
  ↓ 抓取
data/RAG_data/raw/                 原始 PDF、JSON 和下载清单
  ↓ Docling + RapidOCR + 清洗
data/RAG_data/processed/markdown/  统一后的可读正文
  ↓ 按标题、段落和长度切分
documents.jsonl + chunks.jsonl     文档表和知识切片表
  ↓ BGE-M3 编码为 1024 维向量
data/RAG_data/vector_index/        Qdrant collection 与索引
  ↓ 中文或英文查询
BGE-M3 召回候选 → bge-reranker-v2-m3 重排 → 返回最相关片段
```

对应代码按阶段放置：

| 阶段 | 代码入口 | 作用 |
|---|---|---|
| 抓取 | `rag/acquisition/fetch.py` | 下载 NASA Standards 与 LLIS 原始资料 |
| 解析、清洗、切片 | `rag/processing/pipeline.py` | 统一 PDF/JSON 内容并生成文档、切片 JSONL |
| 任务记忆转换 | `rag/task_memory/build.py` | 把 15 条 Markdown 案例转成知识切片 |
| 向量建库 | `rag/indexing/build.py` | 用 BGE-M3 编码并写入 Qdrant |
| 在线检索 | `rag/retrieval/api.py` | 提供健康检查、检索和按文档读取接口 |

`rag-pipeline` 和 `rag-indexer` 是运行完即退出的一次性任务。常驻的 `rag-search` 容器同时运行 Qdrant、检索 API、BGE-M3 和 bge-reranker-v2-m3。

## 6. 文档、切片和 Qdrant point 分别是什么

`documents.jsonl` 每行代表一份原始文档，记录文档编号、来源、标题、原始链接、解析后 Markdown 路径、字符数和切片数：

```json
{
  "document_id": "02_nasa_standards/nasa-hdbk-1004",
  "source": "02_nasa_standards",
  "title": "NASA-HDBK-1004: ...",
  "url": "https://standards.nasa.gov/...pdf",
  "markdown": "markdown/02_nasa_standards/nasa-hdbk-1004.md",
  "characters": 559743,
  "chunks": 434
}
```

`chunks.jsonl` 每行代表一段可以独立检索的正文。它保留所属文档、章节、页码和原始链接，便于网页展示 RAG 来源：

```json
{
  "chunk_id": "02_nasa_standards/nasa-hdbk-1004:0001",
  "document_id": "02_nasa_standards/nasa-hdbk-1004",
  "source": "02_nasa_standards",
  "title": "NASA-HDBK-1004: ...",
  "section": "",
  "page": 1,
  "url": "https://standards.nasa.gov/...pdf",
  "text": "NASA TECHNICAL HANDBOOK ..."
}
```

建库时，BGE-M3 把 `text` 转成 1024 维、L2 归一化的稠密向量。Qdrant 中的一个 point 由三部分组成：

- **point ID**：由 `chunk_id` 稳定生成的 UUID，用于增量建库时识别已存在切片；
- **vector**：用于余弦相似度检索的 1024 维向量；
- **payload**：原样保存切片 JSON，供来源过滤、结果展示和文档回读使用。

collection 名为 `flight_knowledge`，并对 `source` 和 `document_id` 建立 payload 索引。point ID 只用于增量写入，不改变业务内容，也不要求使用者维护额外版本号。

## 7. 一次中文查询是怎样执行的

例如用户输入“月球车采样入仓后为什么必须先收臂再行驶”：

1. BGE-M3 将中文问题编码成 1024 维查询向量；
2. Qdrant 按余弦相似度取回 30 个候选切片；
3. bge-reranker-v2-m3 同时阅读问题和每个候选片段，重新计算相关性；
4. 检索接口返回前 5 条，内容中包含标题、正文、页码、链接和来源；
5. 业务层通常优先检索 `11_project_cases`，将相关案例交给 `qwen-chat` 生成候选原子事件；
6. Open WebUI 通过原生“来源”按钮展示命中的材料；
7. 候选事件进入约束引擎，计算状态、资源和时间是否可行。

BGE-M3 和 bge-reranker-v2-m3 都支持多语言，因此中文查询可以直接命中中文项目案例，也可以跨语言召回英文 NASA 文档。项目案例与查询语言、任务结构更接近，往往排在前面；NASA 文档继续用于查找更一般的工程原则、异常经验和问答依据。接口的 `source` 参数可以只检索某一类资料，方便分别观察三类来源的结果。

## 8. 数据目录与 Docker 挂载

| 路径 | 内容 | 能否重建 |
|---|---|---|
| `data/RAG_data/raw/` | NASA Standards PDF、LLIS JSON 和下载清单 | 可以重新抓取，但依赖网络且耗时 |
| `data/RAG_data/processed/markdown/` | Docling/RapidOCR 解析和清洗后的正文 | 可由 `raw/` 重新生成 |
| `data/RAG_data/processed/documents.jsonl` | 文档级记录 | 可重新生成 |
| `data/RAG_data/processed/chunks.jsonl` | 27,962 个网络文档切片 | 可重新生成 |
| `data/RAG_data/task_memory/chunks.jsonl` | 15 条项目任务案例切片 | 可由案例原文重新生成 |
| `data/RAG_data/vector_index/` | Qdrant collection、向量、payload 和索引 | 可由两份 chunks 文件和 BGE-M3 重建 |
| `model_layer/weights/` | BGE-M3、bge-reranker-v2-m3 与模型缓存 | 可以重新下载 |

Compose 将项目目录直接挂载到容器：

```yaml
rag-search:
  volumes:
    - ./model_layer/weights:/models:ro
    - ./data/RAG_data/vector_index:/qdrant/storage
```

`vector_index/` 相当于已经编译好的检索数据。在线查询直接读取它，容器启动和普通问答都不会重新解析文档或重新向量化。保留该目录可以快速启动；需要时也能从切片文件完整重建。

Qdrant 数据和 Open WebUI 用户数据分别放在 `data/RAG_data/` 与 `data/openwebui_data/`。前者是知识库及其可重建索引，后者是账号、会话、Pipe 和上传文件。

## 9. 抓取、处理和重建命令

完整抓取、解析和建库：

```bash
./rag/run_full_pipeline.sh
```

只处理 NASA 总部级标准与 LLIS，或只解析已有原始文件：

```bash
./rag/run_full_pipeline.sh --agency-only
./rag/run_full_pipeline.sh --parse-only --skip-build
```

项目任务记忆原文修改后，先重新生成它的切片：

```bash
.venv/bin/python rag/task_memory/build.py
```

增量写入新切片：

```bash
./rag/indexing/run.sh
```

已存在的 point ID 会跳过。语料切片方法、编码模型或向量维度发生变化时，完整重建 collection：

```bash
./rag/indexing/run.sh --recreate
```

`--recreate` 会删除并重新生成 `flight_knowledge` collection，运行期间检索服务不可用。

## 10. 在线接口

| 接口 | 作用 |
|---|---|
| `GET /live` | 检查 Qdrant 进程是否可访问 |
| `GET /health` | 检查 collection 是否存在且非空，并返回 point 数 |
| `POST /search` | 向量召回；可按 `source` 过滤，可选择是否启用 reranker |
| `GET /documents/{id}` | 按 NASA 文档 ID 读取该文档的全部切片 |

检索项目案例的示例：

```bash
curl -sS http://127.0.0.1:8765/search \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "月球车采样入仓后收拢机械臂",
    "source": "11_project_cases",
    "top_k": 3,
    "candidates": 15,
    "rerank": true
  }'
```

## 11. 备份与迁移

项目数据均在普通目录中，不需要导出 Docker named volume。需要获得完全一致的备份时，先停止服务，再复制数据和模型目录：

```bash
docker compose --profile rag-search down
tar -czf flight-demo-data.tar.gz data model_layer/weights
```

备份优先级依次为：

1. `data/openwebui_data/`：用户、会话、Pipe 和上传文件；
2. `data/RAG_data/raw/`、`processed/`、`task_memory/`：知识库源数据；
3. `data/RAG_data/vector_index/`：保留后可免去完整向量化；
4. `model_layer/weights/`：体积最大，也可以重新下载。

这些运行数据和模型权重不进入 Git。
