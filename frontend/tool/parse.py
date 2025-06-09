"""
title: Parse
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

    async def parse(
        self,
        __files__: List[dict] = [],
        __event_emitter__ = None,
    ) -> str:
        """
        指令解析
        """

        if __event_emitter__:
            await __event_emitter__(
                {
                    "type": "status",
                    "data": {
                        "description": "正在解析输入...",
                        "done": False,
                    },
                }
            )

        try:
            # 获取文件列表
            file_name_list = []
            for file in __files__:
                file_id = file["file"]["id"]
                file_name = file["file"]["filename"]
                file_path = f"/app/backend/data/uploads/{file_id}_{file_name}"
                if os.path.exists(file_path):
                    print(f"File exists: {file_path}")
                    file_name_list.append({'file_name': file_name, 'file_path': file_path})
                else:
                    print(f"File not found: {file_path}")
                    return

            model = "qwen"

            # 与后端通信
            data = {"original_content": file_name_list, "model": model}
            url = self.base_url + "/func/parse"
            # 不阻塞__event_emitter__线程
            async with asyncio.Semaphore(1):  # Limit concurrency if needed
                async with aiohttp.ClientSession() as session:
                    async with session.post(url, json=data) as resp:
                        response = await resp.json()

            # 解析输出
            show_response = ""
            if response["error"] is not None:
                error = response["error"]
                print("error: ", error)
                show_response = error
            else:
                # 前端直接显示结果，表格名+表格
                for i in range(len(response["result"]['markdown_table_list'])):
                    mdtb = response["result"]['markdown_table_list'][i]
                    file_name = response["result"]['download_path_list'][i]
                    show_response += f"**解析结果**：{file_name}\n" + mdtb + "\n\n"
                # 前端直接显示结果，表格名+下载链接
                download_path_list = response["result"]['download_path_list']
                download_url_list = [self.base_url + path for path in download_path_list]
                download_str = " **下载链接**：\n" + "\n".join(download_url_list) + "\n"
                print("------table-------")
                print(show_response)

            
            if __event_emitter__:
                # 前端直接显示输出的markdown_table
                await __event_emitter__(
                    {"type": "message", "data": {"content": show_response}}
                )
                # 前端直接显示输出的下载链接
                # await __event_emitter__(
                #     {"type": "message", "data": {"content": download_str}}
                # )
                
                await __event_emitter__(
                    {
                        "type": "status",
                        "data": {"description": "输出完成", "done": True},
                    }
                )

            # 大模型间接输出的部分不要了
            return f"指令解析结果路径：\n{download_str}"
        
        except Exception as e:
            error_msg = f"指令解析时发生错误: {str(e)}"
            if __event_emitter__:
                await __event_emitter__(
                    {"type": "status", "data": {"description": error_msg, "done": True}}
                )
            return error_msg
