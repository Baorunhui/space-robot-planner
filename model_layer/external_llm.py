"""The only external model boundary: an OpenAI-compatible Qwen chat API."""
from __future__ import annotations

import os
from typing import Any


class ExternalModelError(RuntimeError):
    """The configured external model is unavailable or returned no text."""


def qwen_chat(
    messages: list[dict[str, str]], *, temperature: float = 0,
    timeout: float = 60.0, extra_body: dict[str, Any] | None = None,
) -> str:
    from openai import APIStatusError, AuthenticationError, OpenAI

    base_url = (os.getenv("LLM_API_BASE_URL") or os.getenv("OPENAI_API_BASE_URL") or "").rstrip("/")
    api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not base_url or not api_key:
        raise ExternalModelError("未配置 Qwen API 地址或密钥")
    client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0)
    try:
        response = client.chat.completions.create(
            model=os.getenv("LLM_MODEL") or "qwen-chat",
            messages=messages,
            temperature=temperature,
            **({"extra_body": extra_body} if extra_body else {}),
        )
    except AuthenticationError as exc:
        raise ExternalModelError("外部 Qwen API 认证失败（401），请检查本地 API Key") from exc
    except APIStatusError as exc:
        raise ExternalModelError(f"外部 Qwen API 返回 HTTP {exc.status_code}") from exc
    content = response.choices[0].message.content
    if not isinstance(content, str) or not content.strip():
        raise ExternalModelError("Qwen 没有返回文本")
    return content
