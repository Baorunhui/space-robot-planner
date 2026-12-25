# execution/runner｜指令编译与执行模块（张新远）

负责把规划器输出的计划表（`03_plan.json`）编译成设备指令队列（`04_commands.json`），并提供基础执行状态机（`start` / `status` / `cancel` -> `05_run.json`）。

## 已完成内容
- **公共契约层 `rover_v1/`**：统一存放 `contracts/`、`examples/`、`check.py` 和公共类型定义 `ports.py`。
- **指令编译器 `execution/runner/api.py` -> `compile_commands(plan)`**：
  - 按 `catalog.json` 和 `bindings.json` 把计划展开为有序指令队列。
  - 默认拒绝 `fixture=true`、非 `feasible`、缺参数、超时间窗和不支持的指令。
- **执行状态机 `execution/runner/api.py` -> `Runner`**：
  - 实现 `start()` / `status()` / `cancel()` / `receipts()`。
  - 支持 `run_id` 幂等、前置依赖检查（`requires`）、失败即停。
- **逻辑电源适配器 `execution/power/api.py`**：
  - 实现 `POWER_SET` 的 `prepare()` 与 `PWR_SWITCH` / `PWR_VERIFY` 的 `dispatch()`（不重复计算能源公式）。
- **离线演示脚本 `execution/runner/demo.py`**：演示 `03 -> 04` 编译、安全拦截 `fixture` 以及 `E02` 失败后 `E03` 不启动。

## 复现命令（仅需 Python 3.10+ 标准库）
```bash
python rover_v1/check.py
python -m execution.runner.demo --fixtures rover_v1/examples --out out/runner
```

## 最新实测结果
```text
PASS | 10 events / 33 codes | example: 6 steps / 26 commands | 28.931111 Wh
compile 03->04 commands: 26 | exact_match_04: True
real_compiler_rejects_fixture: True
run_status: failed | stopped_at: E02/C07
executed_events: ['E01', 'E02'] | E03_started: False
```

| 检查项 | 结果 | 说明 |
| :--- | :---: | :--- |
| 公共契约与样例完整性 | PASS | 10 类事件 / 33 条指令 / 6 步 26 条样例指令 |
| `03 -> 04` 编译结果 | PASS | 生成 26 条指令，与 `04_commands.json` 100% 一致 |
| 真实入口拦截离线样例 | PASS | `real_compiler_rejects_fixture: True` |
| 失败拦截演示（`E02` -> `E03`） | PASS | 停在 `E02/C07`，仅执行 `['E01', 'E02']`，`E03_started: False` |

运行后会在本地生成两份样例输出（未提交进仓库）：
- `out/runner/04_commands.compiled.json`（编译出的 26 条指令队列）
- `out/runner/05_run.e02_fail.json`（`E02/C07` 失败时的 `05` 状态响应）

## 能力边界与待接入项
- 离线演示使用 `allow_fixture=True` 和 stub handler 模拟 `drive`/`arm`/`camera` 的 `E02` 失败，不代表真机/ROS 实测通过。
- 待接入：真实 `drive`（刘沛）、`arm`/`camera`（刘梓昂）、`planner_v1`（兰睿喆）、Flask Blueprint（`/ui/rover/v1`）以及工作站独立 ROS 执行进程（`127.0.0.1:18766`）。
