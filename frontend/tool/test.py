"""
title: test
author: ustc
version: 0.2.0
required_open_webui_version: 0.3.9
"""


from typing import Any, Optional, Callable, Awaitable, List
import os
import requests
import asyncio

class Tools:
    def __init__(self):
        # If set to true it will prevent default RAG pipeline
        self.file_handler = True
        self.citation = True
        # 后端服务的URL
        self.base_url = "http://127.0.0.1:5000"
        pass

    async def test_function(
            self, prompt: str, __user__: dict, __event_emitter__=None
        ) -> str:
            """
            This is a demo

            :param test: this is a test parameter
            """

            await __event_emitter__(
                {
                    "type": "status", # We set the type here
                    "data": {"description": "Message that shows up in the chat", "done": False}, 
                    # Note done is False here indicating we are still emitting statuses
                }
            )

            try:
                # Do some other logic here
                # 等待十秒
                await asyncio.sleep(10)
                await __event_emitter__(
                    {
                        "type": "status",
                        "data": {"description": "Completed a task message", "done": True, "hidden": False},
                        # Note done is True here indicating we are done emitting statuses
                        # You can also set "hidden": True if you want to remove the status once the message is returned
                    }
                )
            except Exception as e:
                await __event_emitter__(
                    {
                        "type": "status",
                        "data": {"description": f"An error occurred: {e}", "done": True},
                    }
                )

                return f"Tell the user: {e}"