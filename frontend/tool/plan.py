"""
title: Plan
author: ustc
version: 0.2.0
required_open_webui_version: 0.3.9
"""


from typing import Any, Optional, Callable, Awaitable, List
import os
import requests
import asyncio
import aiohttp

class Tools:
    def __init__(self):
        # If set to true it will prevent default RAG pipeline
        self.file_handler = True
        self.citation = True
        # 后端服务的URL
        self.base_url = "http://127.0.0.1:5000"
        pass

    async def plan(
        self,
        start_end: tuple[str, str],  # 参数为起点和终点的元组
        __event_emitter__: Optional[Callable[[Any], Awaitable[None]]] = None,
    ) -> str:
        """
        根据用户输入规划机械臂从起点到终点的最短路径。

        Args:
            start_end: 包含起点和终点的元组，例如 ('MA常态构型', 'HB停泊构型')。

        Returns:
            格式化字符串，包含从起点到终点的最短路径或错误信息。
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
                        {"type": "status", "data": {"description": error_msg, "done": True}}
                    )
                return error_msg
            else:
                result = response["result"]
                # 大模型间接输出的部分
                return result + " 你需要严格遵守这个路径规划结果，不要使用可能的捷径，接着一定要使用【任务编排工具】"
        
        except Exception as e:
            error_msg = f"路径规划时发生错误: {str(e)}"
            if __event_emitter__:
                await __event_emitter__(
                    {"type": "status", "data": {"description": error_msg, "done": True}}
                )
            return error_msg
