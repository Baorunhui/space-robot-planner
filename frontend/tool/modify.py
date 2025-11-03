"""
title: Modify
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

    async def modify(
        self,
        start_time: str,  # 开始修改的时间点，格式为"YYYY-MM-DDTHH:MM:SS"
        time_shift: str,  # 时间偏移量，格式为"±HH:MM:SS"
        __messages__,
        __event_emitter__: Optional[Callable[[Any], Awaitable[None]]] = None,
    ) -> str:
        """
        根据用户输入规划中间输出表格的时间修改。

        Args:
            start_time: 开始修改的时间点，格式为"YYYY-MM-DDTHH:MM:SS"，如"2023-10-01T12:00:00"
            time_shift: 时间偏移量，格式为"±HH:MM:SS"，如向后推移一个半小时："+01:30:00"；或向前推移十五秒：" -00:00:15"

        Returns:
            格式化字符串，包含修改结果或错误信息。
        """
        try:                
            model = "qwen"
            print("====debug====")
            print("__messages__: ", __messages__)

            # 提取上一次大模型的回答内容
            # 注意，__messages__[-2]["content"]是上一次大模型的回答
            # __messages__[-1]["content"]是用户刚刚输入的内容
            original_content = __messages__[-2]["content"]
            original_content = {
                "original_content": original_content,
                "para": {
                    "start_time": start_time,
                    "time_shift": time_shift
                }
            }

            # 与后端通信
            data = {"original_content": original_content, "model": model}
            url = self.base_url + "/func/modify"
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
                # 前端直接显示结果
                if __event_emitter__:
                    await __event_emitter__(
                        {"type": "message", "data": {"content": "表格已更新：\n" + result + "\n"}}
                    )
                    await __event_emitter__(
                        {
                            "type": "status",
                            "data": {"description": "输出完成", "done": True},
                        }
                    )
                # 大模型间接输出的部分
                return " 重新调整时间的编排表格已成功生成，你坚决不允许输出额外的回复，包括文字描述怎么处理，或者再自作主张生成一遍表格。就闭嘴就行了。"
        
        except Exception as e:
            error_msg = f"修改表格时发生错误: {str(e)}"
            if __event_emitter__:
                await __event_emitter__(
                    {"type": "status", "data": {"description": error_msg, "done": True}}
                )
            return error_msg
