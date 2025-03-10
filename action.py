"""
title: Function Transform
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
        pass

    async def action(
        self,
        body: dict,
        __user__=None,
        __event_emitter__=None,
        __event_call__=None,
    ) -> Optional[dict]:
        print(f"action:{__name__}")

        original_content = body["messages"][-1]["content"]
        model = body["model"]

        # 要发送的 JSON 数据
        data = {"original_content": original_content, "model": model}
        print("------data-------")
        print(data)

        # Flask 应用的 URL
        url = "http://127.0.0.1:5000/process"
        # 发送 POST 请求
        response = requests.post(url, json=data)
        # 检查响应状态码和内容
        if response.status_code == 200:
            print("响应数据:", response.json())
        else:
            print("请求失败，状态码:", response.status_code)

        show_response = ""
        if response.json()["error"] is not None:
            error = response.json()["error"]
            print("error: ", error)
            show_response = error
            if response.json()["markdown_table"] is not None:
                mdtb_part = response.json()["markdown_table"]
                print("converted parts: ", mdtb_part)
                show_response += "\n已转义部分：\n" + mdtb_part
        else:
            show_response = response.json()["markdown_table"]
            print("------table-------")
            print(show_response)

        if __event_emitter__:
            await __event_emitter__(
                {
                    "type": "status",
                    "data": {"description": "adding message", "done": False},
                }
            )
            await asyncio.sleep(1)
            await __event_emitter__(
                {"type": "message", "data": {"content": show_response}}
            )
            await __event_emitter__(
                {
                    "type": "status",
                    "data": {"description": "added message", "done": True},
                }
            )
