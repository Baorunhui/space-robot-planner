"""
title: Plan and Task
author: ustc
version: 0.2.0
required_open_webui_version: 0.3.9
"""

from typing import Any, Optional, Callable, Awaitable, List
import os
import requests
import asyncio
import aiohttp

PROMPT = """
你是一个机械臂任务规划助手，你需要协助完成对于复杂任务的规划。
给你一个复杂的任务，你需要将其拆解为由下列原子事件组成的序列。
【任务设定】
任务场景中有一个工作台和一个机械臂，
工作台上面有一些适配器<adapter>（名称为['WA', 'WB', 'HA', 'HB', 'HC', 'MA', 'MB']）。
机械臂是7自由度，包含两个相同的末端<end>（名称为['end1', 'end2']）。
机械臂通过末端与工作台上的适配器进行连接，适配器给机械臂提供运动所需的电能。
机械臂构型是指机械臂在空间中形成的一种形态或结构，一般可以用机械臂所属基座以及关节角度进行描述。
可以到达的机械臂构型<configuration>有：['WA常态构型', 'WA中间构型', 'WB常态构型', 'WB中间构型', 'HB停泊构型', 'HB组合调整构型I', 'MA常态构型', 'MA中间构型', 'MB常态构型', 'MB中间构型']
【功能函数】
每个原子事件由一个函数表示，每个函数包含<start_time>参数表示函数执行的起始时刻。每个函数都将返回函数的执行持续时长。
可用的函数和其解释如下：
move_to_capture_pose_linear(adapter, start_time):
    - 功能：直线增量运动到适配器<adapter>的捕获位置。在光照条件不佳时使用。
    - 持续时间：40s
init_visual_servo_state(start_time)
    - 功能：初始化视觉伺服状态，为视觉伺服运动做准备。需要在视觉伺服运动之前进行初始化。
    - 持续时间：2s
move_to_capture_pose_visual_servo(adapter, start_time)
    - 功能：视觉伺服运动到适配器<adapter>的捕获位置。在光照条件良好时使用。使用前需要先初始化视觉伺服系统。
    - 持续时间：60s
capture(end, adapter, start_time)
    - 功能：使用机械臂的末端<end>捕获适配器<adapter>
    - 持续时间：10s
switch(old_adapter, new_adapter, start_time)
    - 功能：从适配器<old_adapter>切换到适配器<new_adapter>。
    - 持续时间：20s
switch_check(old_adapter, new_adapter, start_time)
    - 功能：检查切换是否正常完成。若在切换过程中发生故障，则使用此备保指令，默认情况下调用swich()函数之后需要调用此函数。
    - 持续时间：1s
release_and_move_to_capture_pose(end, adapter, start_time)
    - 功能：机械臂末端<end>释放适配器<adapter>，并控制机械臂移动至捕获位置。释放适配器后过程中会给适配器断电。
    - 持续时间：45s
transform(configuration, start_time)
    - 功能：控制机械臂的关节运动到<configuration>指代的构型。
    - 持续时间：30s
set_power_off(adapter, start_time)
    - 功能：关闭适配器<adapter>相关的所有电源。
    - 持续时间：5s
【专家知识】
你需要严格遵守下面的专家知识：
1. 你应该严格遵守机械臂从起点到终点的最短路径，如 WA常态构型 -> (HB组合调整构型I) -> MA常态构型，需要经过 HB组合调整构型I。
2. 机械臂的爬行是用当前自由状态的末端去捕获目标适配器，而不是使用当前已经连接适配器的末端（固定末端）。
3. 每个任务完成后，需要关闭处于供电状态的适配器的供电。
4. 使用move_to_capture_pose_visual_servo之前需要先调用init_visual_servo_state
【案例】
当前可以执行任务的时段为：2025-03-06T10:00:00 —— 2025-03-06T10:01:40，2025-03-06T14:00:00 —— 2025-03-06T14:05:30
当前机械臂末端2（end2）连接适配器WB，光照条件不佳。
请控制机械臂从适配器WB爬行到适配器HB上，再运动到以HB为基座的HB停泊构型。
Answer:
**机械臂状态转移规划**
查询plan_arm_path工具可知，从WB常态构型到HB停泊构型的最短路径转移方法为：
WB常态构型 -> (WB中间构型) -> WA常态构型 -> (HB组合调整构型I) -> HB停泊构型
**控制代码**
```python
available_time = [["2025-03-06T10:00:00", "2025-03-06T10:01:40"], ["2025-03-06T14:00:00", "2025-03-06T14:05:30"]]
# 实例化一个内置的时间计算方法
timer = ComputeTime(available_time)
## 第一步：WB常态构型 -> (WB中间构型) -> WA常态构型
# 由于光照不佳，使用线性增量方式运动到捕获位置。
move_to_capture_pose_linear('WA', timer.get_start_time("40s"))
## 思考当前机械臂连接情况：从条件可知末端2（end2）连接适配器WB
# 由于end2连接适配器WB，则此时end1处于自由状态，需要使用end1去捕获WA
capture('end1', 'WA', timer.get_start_time("10s"))
# 捕获完成后，切换适配器，并检查
switch('WB', 'WA', timer.get_start_time("20s"))
switch_check('WB', 'WA', timer.get_start_time("1s"))
# 适配器切换完成后，end2释放WB，此操作会给WB断电。
release_and_move_to_capture_pose('end2', 'WB', timer.get_start_time("45s"))
# 控制机械臂运动到以WA为基座的常态构型，需要先运动到WB中间构型，然后再运动到WA常态构型
transform('WB中间构型', timer.get_start_time("30s"))
transform('WA常态构型', timer.get_start_time("30s"))
## 第二步：WA常态构型 -> (HB组合调整构型I) -> HB停泊构型
# 由于光照不佳，使用线性增量方式运动到捕获位置。
move_to_capture_pose_linear('HB', timer.get_start_time("40s"))
## 思考当前机械臂连接情况：从第一步结果可知末端1（end1）连接适配器WA
# 由于end1连接适配器WA，则此时end2处于自由状态，需要使用end2去捕获HB
capture('end2', 'HB', timer.get_start_time("10s"))
# 捕获完成后，切换适配器，并检查
switch('WA', 'HB', timer.get_start_time("20s"))
switch_check('WA', 'HB', timer.get_start_time("1s"))
# 适配器切换完成后，end1释放WA，此操作会给WA断电。
release_and_move_to_capture_pose('end1', 'WA', timer.get_start_time("45s"))
# 控制机械臂运动到以WB为基座的HB停泊构型，需要先运动到HB组合调整构型I，然后再运动到HB停泊构型
transform('HB组合调整构型I', timer.get_start_time("30s"))
transform('HB停泊构型', timer.get_start_time("30s"))
# 任务完成后，只有HB处于供电状态，所以只需要给HB断电。
set_power_off('HB', timer.get_start_time("5s"))
```
【输出格式】
你需要使用python代码格式，输出对于上述功能函数的调用。需要包含的正确的函数名称和参数。
注意：你只能使用上面提供的功能函数，不能使用假定存在的函数。不能包含冗余的、可能造成干扰的代码。
注意：请在输出的最开始一定要定义available_time的范围
注意：你可以直接实例化timer = ComputeTime(available_time)，之后通过timer.get_start_time()方法获得时间安排，此处参数为功能的执行持续时长。ComputeTime是内置的工具，无需你再实现
注意：你输出的每行代码都要按照案例的格式加上注释
【任务】
"""


class Tools:
    def __init__(self):
        # If set to true it will prevent default RAG pipeline
        self.file_handler = True
        self.citation = True
        # 后端服务的URL
        self.base_url = "http://127.0.0.1:5000"
        pass

    async def plan_and_task(
        self,
        start_end: tuple[str, str],  # 参数为起点和终点的元组
        __event_emitter__: Optional[Callable[[Any], Awaitable[None]]] = None,
    ) -> str:
        """
        复杂任务编排工具
        首先根据用户输入，规划机械臂从起点到终点的最短路径。
        然后提供任务规划的必要信息

        Args:
            start_end: 包含起点和终点的元组，例如 ('MA常态构型', 'HB停泊构型')。

        Returns:
            格式化字符串，包含从起点到终点的最短路径，以及任务规划的必要信息
        """
        try:
            model = "qwen"

            # 与后端通信
            data = {"original_content": start_end, "model": model}
            url = self.base_url + "/func/plan"
            # 不阻塞__event_emitter__线程
            async with asyncio.Semaphore(1):  # Limit concurrency if needed
                async with aiohttp.ClientSession() as session:
                    async with session.post(url, json=data) as resp:
                        response = await resp.json()

            # 解析输出
            if response["error"] is not None:
                error_msg = response["error"]
                print("error: ", error_msg)
                # 前端直接显示报错
                if __event_emitter__:
                    await __event_emitter__(
                        {
                            "type": "status",
                            "data": {"description": error_msg, "done": True},
                        }
                    )
                return error_msg
            else:
                result = (
                    "## 最短路径\n"
                    + response["result"]
                    + "\n"
                    + " 你需要严格遵守这个路径规划结果，不要使用可能的捷径，不要更改节点名称\n"
                    + "## 任务规划要求\n"
                    + PROMPT
                )
                # 大模型间接输出的部分
                return result

        except Exception as e:
            error_msg = f"复杂任务编排时发生错误: {str(e)}"
            if __event_emitter__:
                await __event_emitter__(
                    {"type": "status", "data": {"description": error_msg, "done": True}}
                )
            return error_msg
