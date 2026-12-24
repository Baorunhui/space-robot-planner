# 好奇号仿真接入与验收

本目录属于规划仓库的设备层。共享场景根目录提供模型、地形、Isaac Sim 5.1.0 和 Humble。所有输出写到本人目录。生产执行进程只建一个 ROS 节点，车辆和机械臂共享它。Flask 和浏览器不加载 ROS。

## 1　登录、检查和离线复现

本机用自己的 SSH 别名执行 `ssh ws`，或在 VS Code 选择 Remote-SSH → Connect to Host → 自己的工作站别名。以下是远程 Bash 命令。首次需有含本模块的个人仓库副本，任务包目录取包含 check.py 的那一层。总装完成后也可将 T 改为仓库的 rover_v1 目录。

```bash
F="$HOME/flight_control"
cd "$F/space-robot-planner"
T="$F/task/刘梓昂-飞控任务包"
S=/mnt/dataset/omnilrs/martian_isaacsim
O="$F/outputs/check_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$O"
export PYTHONDONTWRITEBYTECODE=1
git status -sb
python3 "$T/check.py"
python3 -m unittest -v execution.sim.test_devices
for m in sim arm camera; do
  python3 -m execution.$m.demo --fixtures "$T/examples" --out "$O"
done
python3 -c 'from execution.sim.api import get_scene; print(get_scene())'
```

Python 3.10+ 标准库即可跑离线样例。最后一行另需读取共享场景配置。示例输出为 fixture 信封，prepared 中仅列本模块事件。电源和车体预测取自其他模块的 08 增量，用于推演上一步终态。设备输出由 prepare 重算。match_08 表示与样例相等，不代表真实运行。

## 2　先查资源和域

```bash
whoami
nvidia-smi
free -h
df -h "$HOME"
uptime
cat /proc/pressure/{cpu,memory,io}
ss -Hlun
ss -Hltn
```

先协调独立 GPU 使用时段、端口及 ROS 域。以下编号只是示例，使用自己有权限的空闲资源。域 D 的常用 DDS UDP 端口区间为 7400+250D 至 7649+250D；空闲端口不能代替与组员确认。禁止接管已启动的服务。跨终端需重新设置环境变量。共享安装基线为 8c2399c，变更后先核对 run.sh、ROS2_CONTROL.md 与相机、关节参数。不要并行运行以下两项试验。

### 控制与传输自检，不启动 Kit

独占一个未使用的本机域，实际加载共享的 rtx_node.LiveNode、好奇号 USD、地形和运动学，不启动 RTX。向 /cmd_vel 发一个低速脉冲后归零，验证移动时拒绝展臂，再通过 ROS 测三个姿态。可选 --test-pattern 用两张程序生成的图案验证真实 Image、CameraInfo 消息通道，单独标为 ros_synthetic_rgb，绝不能当作火星照片。去掉该选项仅做控制。按本机允许的 CPU 选择一个编号。

```bash
(
  export ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=87 ROS_LOG_DIR="$O/ros"
  export PYTHONNOUSERSITE=1 CUDA_VISIBLE_DEVICES='' MKL_NUM_THREADS=1
  ulimit -v 8388608
  nice -n 18 taskset -c 24 timeout 60 bash "$S/scripts/ros_python.sh" -B \
    -m execution.sim.ros_check --bindings "$T/contracts/bindings.json" \
    --out "$O/control" --confirm --test-pattern
)
cat "$O/control/joint25.json"
python3 -B -m execution.sim.evidence "$O/control" --transport --moving
```

### 独立 RTX 验收

只在主机内存、CPU、显存和磁盘均充足时执行。入口为每次验收创建新目录，端口不得已有本账号状态指针。MOVING_TEST=1 使用安装包手动工具以 0.05 m/s 短行约一秒，检查行驶时拒绝展臂；设为 0 可跳过此项。该测试不执行两米导航。正式入口只在本人新会话做动作，不能对他人会话使用。启动后保留终端。

```bash
export GPU=0 ROS_DOMAIN_ID=86 CURIOSITY_PORT=18944 MOVING_TEST=1
bash execution/sim/accept.sh "$T/contracts/bindings.json" "$O/rtx" --confirm
```

脚本会检查端口、域、卡和磁盘，调用共享 run.sh 的单卡隔离、资源准入和持续监控。仿真最多 7 核，客户端绑定预留的单核。启动预热可能需要数分钟，ready 后限时 180 秒。发现 SAFETY_STOP、内存风险或持续压力时停止，重新评估后再安排。只关网页不会停止服务。

在 VS Code「端口」转发本次端口到本地回环地址，浏览器访问面板显示的本地 URL。页面只在服务活动时可用。第二个终端按当前实际端口查询；正常验收自动退出，紧急退出前核验路径、端口及本人会话。不得向测试中的车辆并发发令。

```bash
export CURIOSITY_PORT=18944
S=/mnt/dataset/omnilrs/martian_isaacsim
bash "$S/run.sh" status
# 仅需提前终止本人本次会话时执行下一条
bash "$S/run.sh" shutdown
bash "$S/run.sh" status
```

服务退出后应为 inactive，检查 rtx/mars-rtx-*/summary.json 的 reason、exit 和资源峰值。准入直接失败时只有 console.log。复位需退出、重新建新目录并选择新端口，重新确认域、状态和计划。设备执行器的 interrupt() 只撤销后续许可，不能证明机械臂已停。运动中断而无停臂证据时为 unknown，禁止执行后续指令。

```bash
cat "$O/rtx/result/"{scene,initial,deployed,joint25,stowed,observation,final}.json
ls "$O/rtx/result/O12/"
cat "$O/rtx/mars-rtx-"*/summary.json
python3 -B -m execution.sim.evidence "$O/rtx/result" --moving
```

evidence 只读取本次输出并独立复核，--transport 对应带 --test-pattern 的自检。正式模式必须有本次 RTX 正常退出证据，跳过行驶刺激时去掉 --moving。验收检查 22 条设备指令的终态、独立的拒绝记录、三组稳定反馈、触发后双目文件与哈希、资源释放。不要以 accepted 或进程退出码替代数据检查。外部图片为各动作后的 /external.jpg，录像源为本次 mars-rtx-*/frames.jsonl 与 frame_*.jpg。该脚本不部署服务、不修改共享工程。

## 3　总装接口

```python
from execution.sim.api import connect, get_scene, snapshot
from execution.sim.runtime import Context
from execution.arm import api as arm
from execution.camera import api as camera

# 在执行进程中，设置本机域后进入一次，保持到任务结束。
with connect(domain) as session:
    first = session.ready()
    scene = get_scene()
    feedback = snapshot()
    # 由总装提供汇总状态、已确认的计划、前序回报及独立输出目录。
    ctx = Context(run_id, session, run_directory, get_state, cancelled, emit,
                  confirmed=confirmed, fixture=plan["fixture"], succeeded=prior_success)
    receipt = arm.dispatch(command, ctx)  # 由 bindings.handler 选择 arm 或 camera
```

- session.node 是已经 spin 的共享 rclpy 节点。不要二次 spin 或再次初始化 ROS。session.snapshot() 可供其他线程调用。接收时钟为单调秒，丢失完整反馈超过 1 秒 fresh=false；相机最近完整配对超过 2 秒标过期。/clock 回退后需重建会话。stamp_ns 用于跨传感器配对，快照 sim_s 从会话首帧算，Context 的回报 sim_s 从确认时的 /clock 算。
- get_scene 与 snapshot 返回 01 的设备分量。张新远补 revision、能源、窗口、逻辑电源、free_mb 等，刘沛提供正式车体状态。本模块的 /odom 读数供本地互锁与校核使用。get_state() 至少返回 scene_id、map_version、fresh，臂另需 arm_permitted=true，相机需 power.stereo 及 free_mb。示范许可只用于隔离起点，正式许可由总装校核。revision 不能逐帧增加。
- 每次确认创建唯一 Context 和已存在的私有输出目录。将上层 fixture 标记原样传入，缺失时拒绝确认。要求真实时钟已就绪。单执行进程按顺序调用，requires 中跨模块依赖由 prior_success(id) 核验。相同命令返回缓存，冲突拒绝。缓存仅限本次进程，重启后禁止自动重放。异常后停止队列，依据新快照重新规划。外部取消可从另一线程调用 ctx.interrupt()，总装还须停止车辆、查询设备并负责持久化。
- 本地验收程序读取 bindings 选择字段，直接调用设备层，没有代替计划编译、发报窗口、鉴权、能量记账和整车调度。时刻、依赖、版本、互锁和执行令牌需由执行进程在下发前校验。未声明能力默认拒绝。详见 [坐标与联调](HANDOFF.md)、[机械臂](../arm/README.md)、[双目](../camera/README.md)。
