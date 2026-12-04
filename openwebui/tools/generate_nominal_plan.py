"""
title: generate_nominal_plan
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
        # 追踪预报文件路径
        self.tracking_file = None
        pass

    async def generate_nominal_plan(
        self,
        circle_num: int, # 跟踪圈号
        target_object: str, # 跟踪目标 (例如 XX1)
        consider_conditions: bool, # 是否考虑光照和遮挡条件
        __files__: List[dict] = [],
        __event_emitter__ = None,
    ) -> str:
        """
        生成标称计划工具：在输入程序文件的基础上，根据后台的追踪预报，结合光照和遮挡条件，筛选可用测站，生成标称计划。
        注意：当本工具激活时，一定要调用本工具
        Args:
            circle_num: 跟踪圈号
            target_object: 跟踪目标 (例如 XX1)
            consider_conditions: 是否考虑光照和遮挡条件

        Returns:
            提示信息，提示成功生成标称计划，或生成步骤中出现错误
        """

        """
        指令解析部分
        """
        # 设置前端状态
        if __event_emitter__:
            await __event_emitter__(
                {"type": "status", "data": {"description": "指令解析中...", "done": False,}}
            )
            await __event_emitter__(
                {"type": "message", "data": {"content": "## 指令解析部分\n"}}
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
                else: # 如果文件不存在，直接返回错误信息
                    print(f"File not found: {file_path}")
                    if __event_emitter__:
                        await __event_emitter__(
                            {"type": "status", "data": {"description": f"上传文件{file_path}未找到", "done": True}}
                        )
                    return
            model = "qwen"

            # 与后端通信
            data = {"original_content": file_name_list, "model": model}
            url = self.base_url + "/func/parse"
            async with asyncio.Semaphore(1):  # 不阻塞__event_emitter__线程的通信
                async with aiohttp.ClientSession() as session:
                    async with session.post(url, json=data) as resp:
                        response = await resp.json()

            # 解析输出
            if response["error"] is not None: # 如果有错误，直接返回错误信息
                error = response["error"]
                print("error: ", error)
                raise ValueError(f"{error}")
            
            else: # 如果没有错误，处理解析结果
                # 前端直接显示结果，表格名+表格
                for i in range(len(response["result"]['markdown_table_list'])):
                    mdtb = response["result"]['markdown_table_list'][i]
                    file_name = response["result"]['download_path_list'][i]
                    show_response = ""
                    show_response += f"**解析结果**：{file_name}\n" + mdtb + "\n\n"
                # 前端直接显示结果，下载链接
                download_path_list = response["result"]['download_path_list']
                download_url_list = [self.base_url + path for path in download_path_list]
                download_str = " **下载链接**：\n" + "\n".join(download_url_list) + "\n"
                print("------table-------")
                print(show_response)
                print(download_str)

                # 前端显示结果
                if __event_emitter__:
                    # 前端直接显示输出的markdown_table
                    await __event_emitter__(
                        {"type": "message", "data": {"content": show_response}}
                    )
                    # 前端直接显示输出的下载链接
                    await __event_emitter__(
                        {"type": "message", "data": {"content": download_str}}
                    )
        
        except Exception as e:
            error_msg = f"指令解析时发生错误: {str(e)}"
            if __event_emitter__:
                await __event_emitter__(
                    {"type": "status", "data": {"description": error_msg, "done": True}}
                )
            return error_msg
        
        """
        测站筛选部分
        """
        # 设置前端状态
        if __event_emitter__:
            await __event_emitter__(
                {"type": "status", "data": {"description": "测站筛选中...", "done": False,}}
            )
            await __event_emitter__(
                {"type": "message", "data": {"content": "## 测站筛选部分\n"}}
            )
        try:
            # 显示输入参数
            program_path = download_path_list[0] # 默认只有一个文件
            print("==========llm args============")
            print("circle_num: ", circle_num)
            print("target_object: ", target_object)
            print("program_path: ", program_path)
            print("consider_conditions: ", consider_conditions)
            print("tracking_file: ", self.tracking_file)

           # 检查输入参数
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

            # 与后端通信
            original_content = {
                "circle_num": circle_num,
                "target_object": target_object,
                "program_path": program_path,
                "consider_conditions": consider_conditions,
                "tracking_file": None,
            }
            model = "qwen"
            data = {"original_content": original_content, "model": model}
            url = self.base_url + "/func/filter"
            async with asyncio.Semaphore(1):  # 不阻塞__event_emitter__线程的通信
                async with aiohttp.ClientSession() as session:
                    async with session.post(url, json=data) as resp:
                        response = await resp.json()

            # 解析输出
            if response["error"] is not None: # 如果有错误，直接返回错误信息
                error = response["error"]
                print("error: ", error)
                if response["result"] is not None: # 如果有部分结果，显示出来
                    mdtb_part = response["result"]['markdown_table']
                    print("converted parts: ", mdtb_part)
                    show_response = ""
                    show_response += "\n已处理部分：\n" + mdtb_part
                
                # 前端直接显示输出的部分
                if __event_emitter__:
                    await __event_emitter__(
                        {"type": "message", "data": {"content": show_response+'\n\n'}}
                    )
                    await __event_emitter__(
                        {"type": "status", "data": {"description": "测站筛选因错误中断", "done": True}}
                    )
                raise ValueError(f"{error}")
            
            else:
                show_response = response["result"]['markdown_table']
                download_path = response["result"]['download_path']
                output_info = response["result"]['output_info']
                print("------table-------")
                print(show_response)
                print(download_path)
                print(output_info)

                # 前端直接显示输出的部分
                if __event_emitter__:
                    await __event_emitter__(
                        {"type": "message", "data": {"content": output_info + show_response+f'\n\n结果文件下载链接: {self.base_url}{download_path}\n'}}
                    )
                    await __event_emitter__(
                        {"type": "status", "data": {"description": "测站筛选输出完成", "done": True}}
                    )
        
        except Exception as e:
            error_msg = f"筛选测站时发生错误: {str(e)}"
            if __event_emitter__:
                await __event_emitter__(
                    {"type": "status", "data": {"description": error_msg, "done": True}}
                )
            return error_msg
        
        # 大模型间接输出的部分
        return f"{'标称计划已生成，不用额外回复内容'}\n"
