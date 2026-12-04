# Open WebUI 飞控约束规划对话入口

## 1. 启动和确认服务

在项目根目录启动三个常驻服务：

```bash
cd /ssd/baorunhui/Desktop/projects/deepseek/open-webui/backend
docker compose --profile rag-search up -d --build --wait
```

查看状态：

```bash
docker compose --profile rag-search ps
curl -sS http://127.0.0.1:5000/health
curl -sS http://127.0.0.1:8765/health
```

`open-webui`、`flight-backend`、`rag-search` 都显示 `healthy` 即可。RAG 健康接口还会返回 collection 名称和 point 数，当前应为 `flight_knowledge`、27,976 points。

## 2. 网页测试

打开部署服务器的 Open WebUI（当前服务端口为 `8080`），新建对话，在模型选择器中选择：

```text
飞控约束规划
```

然后像普通对话一样输入任务。例如：

```text
月球车在 rock_A 采集一份样品放入 slot_1；先开启 camera，完成后关闭载荷并收拢机械臂。
```

```text
光学卫星使用 camera 在安全观测窗口成像，保存 image_1，在下行窗口下传，最后关闭载荷。
```

```text
月球车从当前位置绕过障碍，移动到目标格 (4,3) 后停车。
```

```text
月球车立即停车，不移动、不采样、不开启载荷。
```

当前 Pipe 用关键词选择四个任务场景：月球车停车、绕障导航、采样入仓、光学卫星成像下传。不能识别的任务会提示当前支持范围。

建议先测试采样任务，因为它会同时经过 RAG、外部 Qwen、能源/算力/容量/部件状态校核和实际指令展开：

```text
月球车在 rock_A 采集一份样品放入 slot_1；先开启 camera，完成后关闭载荷并收拢机械臂。
```

一次完整成功结果应当看到：

1. 页面状态依次经过“加载场景—激活任务记忆库—调用 qwen-chat—规则引擎校核”；
2. 回答下方出现 Open WebUI 原生“来源”按钮，展开后能看到命中的 `CASE` 项目案例；
3. 回答中的“规则引擎校核”逐项给出发报、能源、算力、容量和部件状态的数值；
4. 原子事件表中包含任务所需事件，以及系统自动补入的载荷上电/关机等安全动作；
5. “实际指令文件”提供 Excel 下载链接，文件包含四个工作表。

如果是第一次打开 Open WebUI，先注册本机的第一个账号；该账号会成为管理员。网页地址为 `http://服务器IP:8080`。

## 3. 对话中会显示什么

等待过程中，页面状态栏依次显示：

1. 已加载的任务场景；
2. 正在激活项目任务记忆库；
3. 正在调用 qwen-chat 生成候选原子事件；
4. 确定性规则引擎的最终校核状态。

最终回复是结构化 Markdown，包含：

- **处理链追踪**：场景、RAG、Qwen、规则引擎四个阶段及其结果；
- **原生 RAG 来源按钮**：回答正文不再截断堆放摘要；点击 Open WebUI 回答下方的“来源”按钮，可展开案例标题、完整命中片段和元数据；
- **规则引擎校核**：按约束逐项显示通过/冲突、数值计算和结论，例如能源最低值与保底值、算力峰值与容量、路径格点与禁行格、事件与观测/下行窗口；
- **校核后的原子事件计划**：事件参数、首条发报时刻、执行起止、能量变化和算力合并在同一张表；
- **实际指令 Excel**：一个原子事件拆成多条分时仿真指令，正文只显示数量和下载链接，Excel 包含“实际指令、原子事件、规则校核、任务说明”四个工作表。

如果规则冲突，页面明确显示 `commands=[]`，不会把部分候选事件作为可发送计划展示。

## 4. 网页链路

```text
浏览器对话框
    ↓ 选择“飞控约束规划”
Open WebUI 自定义 Pipe
    ↓ 识别四类任务场景，注入状态/窗口/地图/几何
POST /schedule/from-task
    ↓
项目案例 RAG（BGE-M3 + BGE reranker + Qdrant）
    ↓
外部 qwen-chat 生成候选原子事件 JSON
    ↓
确定性规则引擎检查与有限自动调整
    ↓
后端展开实际指令并生成 Excel
    ↓
Pipe 发出 Open WebUI 原生 citation 事件并格式化对话结果
```

前端文件为 `openwebui/functions/flight_constraint_pipe.py`。它不保存 API Key，也不自行做约束判断；核心规划仍在 Flask 后端完成。

Excel 下载地址默认按“当前网页主机 + `5000` 端口”生成，因此部署端需允许浏览器访问后端 `5000` 端口。如果以后通过 HTTPS 或反向代理统一入口，在 Pipe 的 Valves 中填写 `public_backend_url` 即可覆盖默认地址。

## 5. 安装或更新 Pipe

容器使用 `openwebui/start_with_pipe.sh` 启动。脚本会等待 Open WebUI 和首个用户就绪，然后自动创建或更新 `flight_constraint_planner`，无需每次重建容器后手动安装。

需要立即手动同步代码时可以执行：

```bash
docker exec open-webui python /backend/openwebui/install_pipe.py
```

安装脚本会将 Pipe 设为 active。刷新网页后，模型列表中显示的名称是“飞控约束规划”。

## 6. 分层检查方法

网页测试失败时，可以从下往上检查三层。

先验证 RAG，下面的查询应返回与采样、入仓或收臂有关的项目案例：

```bash
curl -sS http://127.0.0.1:8765/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"月球车采样入仓后收拢机械臂","source":"11_project_cases","top_k":3,"rerank":true}'
```

再验证不依赖大模型的确定性约束引擎：

```bash
curl -sS -X POST http://127.0.0.1:5000/schedule \
  -H 'Content-Type: application/json' \
  --data-binary @tests/data/constraint_rover_sample.json
```

返回结果的 `status` 应为 `feasible`，并包含 `events`、`commands` 和 `audit`。最后再做网页完整链测试；这样能够区分问题来自向量检索、规则引擎还是外部 Qwen 调用。

自动化回归测试：

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest \
  tests.test_constraint_engine \
  tests.test_mission_constraints \
  tests.test_task_assistant
```

## 7. 当前任务范围

- 四套 context 是后端规则所需的任务预设，可在约束配置页面调整资源和窗口默认值。
- 时间窗口根据用户提交时刻动态生成，只用于演示窗口调度。
- 项目案例是编造的任务记忆，页面会明确显示其来源。
- Qwen 格式异常时自动重试一次；事件字段仍经过严格白名单校验。
- 候选事件语义不完整时，规则引擎会阻断；自动调整只覆盖规则明确的移时、顺序化、绕障、停车和安全收臂。
- 当前网页 Pipe 尚未覆盖原有空间站爬行机械臂 A01–A09 场景。
- 输出不连接真实测控链路、仿真器或设备。
