"""
title: Filter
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

    async def filter(
        self,
        circle_num: int, # 跟踪圈号
        target_object: str, # 跟踪目标 (例如 XX1)
        program_path: str, # 测控程序
        consider_conditions: bool, # 是否考虑光照和遮挡条件
        # tracking_file: str, 追踪预报（默认tracking_file.xlsx）让llm少设置一个参数，减小llm的负担
        __event_emitter__: Optional[Callable[[Any], Awaitable[None]]] = None,
    ) -> str:
        """
        测站筛选：在已有测控程序的基础上，根据后台的追踪预报，结合光照和遮挡条件，筛选可用测站，生成标称计划。
        Args:
            circle_num: 跟踪圈号
            target_object: 跟踪目标 (例如 XX1)
            program_path: 测控程序路径 (例如 /backend/downloads/20250512115048程序格式-1.xlsx)
            consider_conditions: 是否考虑光照和遮挡条件
            tracking_file: 追踪文件（默认tracking_file.xlsx）

        Returns:
            格式化字符串，包含从起点到终点的最短路径或错误信息。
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
            # 显示输入参数
            print("==========llm args============")
            print("circle_num: ", circle_num)
            print("target_object: ", target_object)
            print("program_path: ", program_path)
            print("consider_conditions: ", consider_conditions)
            # print("tracking_file: ", tracking_file)

           # 检查输入字段
            if not isinstance(circle_num, int):
                raise ValueError(f"大模型调用参数 circle_num {circle_num} 不是整数")
            if not isinstance(target_object, str):
                raise ValueError(f"大模型调用参数 target_object {target_object} 不是字符串")
            if not isinstance(program_path, str):
                raise ValueError(f"大模型调用参数 program_path {program_path} 不是字符串")
            if not os.path.exists(program_path):
                raise ValueError(f"大模型调用参数 program_path {program_path} 不存在")
            if not isinstance(consider_conditions, bool):
                raise ValueError(f"大模型调用参数 consider_conditions {consider_conditions} 不是布尔值")
            # if not isinstance(tracking_file, str):
            #     raise ValueError(f"大模型调用参数 tracking_file {tracking_file} 不是字符串")

            original_content = {
                "circle_num": circle_num,
                "target_object": target_object,
                "program_path": program_path,
                "consider_conditions": consider_conditions,
                "tracking_file": None,
            }
                
            model = "qwen"

            # 与后端通信
            data = {"original_content": original_content, "model": model}
            url = self.base_url + "/func/filter"
            # 不阻塞__event_emitter__线程
            async with asyncio.Semaphore(1):  # Limit concurrency if needed
                async with aiohttp.ClientSession() as session:
                    async with session.post(url, json=data) as resp:
                        response = await resp.json()

            # 解析输出
            show_response = ""
            download_url = ""
            output_info = ""
            if response["error"] is not None:
                error = response["error"]
                print("error: ", error)
                show_response = error
                if response["result"] is not None:
                    mdtb_part = response["result"]['markdown_table']
                    print("converted parts: ", mdtb_part)
                    show_response += "\n已处理部分：\n" + mdtb_part
                
                # 前端直接显示输出的部分
                if __event_emitter__:
                    await __event_emitter__(
                        {"type": "message", "data": {"content": show_response+'\n\n'}}
                    )
                    await __event_emitter__(
                        {
                            "type": "status",
                            "data": {"description": "输出完成", "done": True},
                        }
                    )

                # 大模型间接输出的部分
                return f"测站筛选失败，请检查报错信息"
            
            else:
                show_response = response["result"]['markdown_table']
                download_url = response["result"]['download_url']
                output_info = response["result"]['output_info']
                print("------table-------")
                print(show_response)
                print(download_url)
                print(output_info)

                # 前端直接显示输出的部分
                if __event_emitter__:
                    await __event_emitter__(
                        {"type": "message", "data": {"content": output_info + show_response+f'\n\n结果文件下载链接: {self.base_url}{download_url}\n'}}
                    )
                    await __event_emitter__(
                        {
                            "type": "status",
                            "data": {"description": "输出完成", "done": True},
                        }
                    )

                # 大模型间接输出的部分
                return f"{output_info + '标称计划已生成'}\n"
                # return f"{'标称计划已生成，不用额外回复内容'}\n"
        
        except Exception as e:
            error_msg = f"筛选测站时发生错误: {str(e)}"
            if __event_emitter__:
                await __event_emitter__(
                    {"type": "status", "data": {"description": error_msg, "done": True}}
                )
            return error_msg
