# 双目触发与证据

准备环境见 [仿真入口](../sim/README.md)。离线标准库示例在仓库根执行。

```bash
python3 -B -m execution.camera.demo --fixtures "$T/examples" --out "$O"
```

`prepare(event,state,scene)` 支持 ACQUIRE 的 device=stereo、mode=stereo_pair、count=1。仅做预测，需逻辑电源 ON、剩余容量足够。示例预算 4 MB，正式场景默认 7 MB（两张 1024×1024 RGB 加编码余量），可在 scene.pair_mb 配置。1 MB 按 1,000,000 字节估算。真实扣账由张新远按本次成功文件的 bytes 处理一次。

`dispatch(command, context)` 按公共 04 分阶段调用并返回 07。使用本任务独立输出目录，拒绝任意文件系统路径。

1. OBS_SETUP 校验设备、逻辑电源和观测 ID。每个目录只能创建一次。
2. OBS_TRIGGER 记录已接收的最大仿真时间和本地配对序号，等待时间戳与序号均严格更新的左右眼和两份标定。8 秒无新帧则失败。常开相机采用触发后取帧，不是对相机下硬件快门指令。
3. OBS_SAVE 仅接受 storage_id=mission，写 `输出目录/观测ID/观测ID_left.png` 和右眼文件。写入前再次核对空间，不覆盖已有文件。中断残留目录供排查，换新 ID 重试。
4. OBS_VERIFY 检查本次文件、字节数和 SHA-256，返回 count、valid、obs_id、frame_seq、trigger_ns、左右文件 ID、stamp_ns、bytes、分辨率、投影矩阵、baseline_m 和 skew_ms。配对使用完全相同的时间戳，比 10 ms 上限严格。不同步、过期、帧缺失、标定异常、纯色或左右完全相同均不会通过。序号来自本客户端的完整配对计数，不是相机硬件编号。

输入为 /stereo/left 和 /stereo/right 下的 image_raw（sensor_msgs/msg/Image，rgb8）和 camera_info（CameraInfo）。可靠传输，深度 4，基线由左右投影矩阵的 −P[3]/P[0] 之差求出。逻辑电源未打开时拒绝任务采集，独立车外监控仍可查看。默认不会向外网发布。

独立设备调用可用下例，ctx 为确认后的 Context，绑定作用域限当前任务线程。编译器应使用四阶段入口，不要对同一观测再调快捷函数。

```python
from execution.camera import api
token = api.bind(ctx)
try:
    result = api.capture_pair("obs_01")
finally:
    api.unbind(token)
```

供武越和张新远使用的车外、左右眼预览为会话回环地址下的 /external.jpg、/left.jpg、/right.jpg。总装通过鉴权白名单代理三个固定视图并处理未就绪状态。不要用预览 JPEG、启动截图、历史样例或 ros_synthetic_rgb 测试图充当本次正式双目证据。
