"""LLM 网关：DeepSeek（OpenAI 兼容）。SSE 流式 + 非流式两种调用。"""
import json
from typing import AsyncIterator

import httpx

from app.config import settings


class LLMError(Exception):
    pass


def _headers() -> dict:
    if not settings.DEEPSEEK_API_KEY:
        raise LLMError("LLM_UNCONFIGURED")
    return {"Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}", "Content-Type": "application/json"}


async def stream_chat(
    messages: list[dict],
    usage_box: dict | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> AsyncIterator[str]:
    """流式对话，逐段 yield 文本增量；结束后把 usage 写入 usage_box。"""
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
        "stream": True,
        "stream_options": {"include_usage": True},
        "temperature": settings.LLM_TEMPERATURE if temperature is None else temperature,
        "max_tokens": settings.LLM_MAX_TOKENS if max_tokens is None else max_tokens,
    }
    try:
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT) as client:
            async with client.stream(
                "POST", f"{settings.DEEPSEEK_BASE_URL}/chat/completions", json=payload, headers=_headers()
            ) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode(errors="ignore")[:300]
                    raise LLMError(f"LLM 服务返回 HTTP {resp.status_code}: {body}")
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if chunk.get("usage") and usage_box is not None:
                        usage_box["prompt_tokens"] = chunk["usage"].get("prompt_tokens")
                        usage_box["completion_tokens"] = chunk["usage"].get("completion_tokens")
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    content = (choices[0].get("delta") or {}).get("content")
                    if content:
                        yield content
    except httpx.HTTPError as e:
        raise LLMError(f"LLM 连接异常: {e}") from e


async def chat_once(
    messages: list[dict], temperature: float = 0.0, max_tokens: int = 100
) -> tuple[str, dict | None]:
    """非流式调用（路由分类等轻量任务），返回 (text, usage)。"""
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    try:
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT) as client:
            resp = await client.post(
                f"{settings.DEEPSEEK_BASE_URL}/chat/completions", json=payload, headers=_headers()
            )
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as e:
        raise LLMError(f"LLM 连接异常: {e}") from e
    usage = data.get("usage")
    text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
    return text or "", usage
