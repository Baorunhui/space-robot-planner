# 机械臂

Python 3.10+ 离线入口，在仓库根执行，T 指向任务包，O 指向新的个人输出目录。实机连接方式见 [仿真入口](../sim/README.md)。

```bash
python3 -B -m execution.arm.demo --fixtures "$T/examples" --out "$O"
python3 -B -m unittest execution.sim.test_devices
```

`execution.arm.api.prepare(event, state, scene)` 接收 02 事件和 01 的预测状态、场景。只校核和推演，不访问 ROS。成功输出 08 中设备参数、预计时长、增量功率和预计终态，失败给 event_id、code、detail，无 delta。离线示例 E03、E05 分别对应展开、收拢。用如下参数替代 preset 可测试单关节。未指定关节保留当前值，执行前重查。

```json
{"id":"E13","type":"ARM_MOVE","params":{"joints_rad":{"arm_04_joint":0.4363323129985824}}}
```

| ROS 名称 | 收拢 rad | 展开 rad | 限位 rad | USD 正向轴近似值 |
|---|---:|---:|---|---|
|arm_01_joint|−1.57|0|±1.57|+Z|
|arm_02_joint|−0.4|−0.5|±1.57|+Y|
|arm_03_joint|−1.1|3|±5|+Y|
|arm_04_joint|−1.57|1|±1.57|−Y|
|arm_tools_joint|−1.57|0|连续，必须有限|+Z|

方向取共享 Robot 解析 USD 后的初始轴，随父关节运动，不是在世界中固定不变。预设来自 curiosity_kinematics.py。限位按 ROS2_CONTROL.md 四舍五入，与 USD 浮点精度相容。单次具名角度变化最多 16 rad 是本适配器的时间保护，不是机械限位。默认动作预算至少 10 秒，另留 5 秒，按共享控制器 1.6 rad/s 与稳定时间估算。功率由场景 arm_extra_w 注入，不累计整车能量。

`dispatch(command, context)` 按 04 单条执行。命令字段取公共 bindings，返回 07 回报。

|指令|动作与证据|
|---|---|
|ARM_GOAL_LOAD|装载唯一 goal_id、preset 或具名 joints_rad，校验范围、五关节与许可|
|ARM_LIMIT_SET|本地绑定 arm_default，容差 >0 且 ≤0.05 rad，不修改 USD|
|ARM_PREPARE|核对场景，记录许可位置。车速绝对值 ≤10 mm/s、角速度绝对值 ≤0.01 rad/s 连续 500 ms|
|ARM_EXEC|再查位置偏移 ≤50 mm 与工作区。预设走 /open_arm 或 /close_arm（std_srvs/srv/Empty），关节组发 /arm_joint_state_controller/commands（sensor_msgs/msg/JointState）。新 /arm_targets 确认才返回 motion_id 和事件 running|
|ARM_VERIFY|按关节名比较 /arm_targets 和 /joint_states。目标与请求一致，五关节同时持续达标至少 500 ms，间隙过大重计。超时默认 20 秒，从执行开始用单调钟计时|
|ARM_END|复核姿态，释放软件占用并保持目标。没有物理断电或松闸|

反馈是运动学结果。回报中的 requested_rad、target_rad、actual_rad、abs_error_rad 与 names 按下标对应。执行中断、超时或失联缺少停止证据时返回 unknown 并上锁；不能把服务返回当作到位或停臂。SAMPLE、STORE、全部工具与料仓命令、末端逆解均不支持。工作区域是局部保护，不提供避碰保证。正式调度须独占车臂许可，执行期间禁止车体模块移动。
