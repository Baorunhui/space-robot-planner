"""
title: Atom
author: ustc
version: 0.1.1
required_open_webui_version: 0.3.9
"""

from pydantic import BaseModel, Field
from typing import Optional, Union, Generator, Iterator

import os
import requests
import asyncio


class Action:
    class Valves(BaseModel):
        pass

    def __init__(self):
        self.valves = self.Valves()
        # 后端服务的URL
        self.base_url = "http://127.0.0.1:5000"
        pass

    async def action(
        self,
        body: dict,
        __event_emitter__=None,
    ) -> Optional[dict]:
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

            original_content = body["messages"][-1]["content"]
            model = body["model"]

            # 与后端通信
            data = {"original_content": original_content, "model": model}
            url = self.base_url + "/func/atom"
            response = requests.post(url, json=data).json()

            # 解析输出
            show_response = ""
            if response["error"] is not None:
                error = response["error"]
                print("error: ", error)
                show_response = error
                if response["result"] is not None:
                    mdtb_part = response["result"]['markdown_table']
                    print("converted parts: ", mdtb_part)
                    show_response += "\n已处理部分：\n" + mdtb_part
            else:
                show_response = response["result"]['markdown_table']
                print("------table-------")
                print(show_response)

            if __event_emitter__:
                await __event_emitter__(
                    {"type": "message", "data": {"content": show_response}}
                )
                await __event_emitter__(
                    {
                        "type": "status",
                        "data": {"description": "added message", "done": True},
                    }
                )

        except Exception as e:
            error_msg = f"解析原子事件时发生错误: {str(e)}"
            if __event_emitter__:
                await __event_emitter__(
                    {"type": "status", "data": {"description": error_msg, "done": True}}
                )
