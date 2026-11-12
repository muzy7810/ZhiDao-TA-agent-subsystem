"""LLM 网关：DeepSeek（OpenAI 兼容）。SSE 流式 + 非流式两种调用。"""
import asyncio
import ipaddress
import json
from typing import AsyncIterator
from urllib.parse import urlsplit

import httpx

from app.config import settings


class LLMError(Exception):
    pass


def _headers() -> dict:
    parsed = urlsplit(settings.DEEPSEEK_BASE_URL)
    if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise LLMError("模型接口地址配置无效")
    if parsed.scheme != "https":
        local_host = parsed.hostname in {"localhost", "host.docker.internal"}
        try:
            address = ipaddress.ip_address(parsed.hostname)
            local_host = address.is_loopback or any(address in ipaddress.ip_network(n) for n in
                ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7"))
        except ValueError:
            pass
        if not (settings.LLM_LOCAL and parsed.scheme == "http" and local_host):
            raise LLMError("HTTP模型地址仅允许显式启用本地模式后的本机或内网IP")
    if not settings.DEEPSEEK_API_KEY and not settings.LLM_LOCAL:
        raise LLMError("LLM_UNCONFIGURED")
    headers = {"Content-Type": "application/json"}
    if settings.DEEPSEEK_API_KEY:
        headers["Authorization"] = f"Bearer {settings.DEEPSEEK_API_KEY}"
    return headers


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
    if settings.LLM_LOCAL:
        # Qwen3 等思考模型经 vLLM 部署时默认输出 <think> 段；本地模式显式关闭
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    try:
        async with asyncio.timeout(settings.LLM_TIMEOUT), httpx.AsyncClient(
            timeout=settings.LLM_TIMEOUT, trust_env=not settings.LLM_LOCAL
        ) as client:
            async with client.stream(
                "POST", f"{settings.DEEPSEEK_BASE_URL}/chat/completions", json=payload, headers=_headers()
            ) as resp:
                if resp.status_code != 200 or "text/event-stream" not in resp.headers.get("content-type", ""):
                    raise LLMError("模型流式响应格式无效")
                remaining = 24000
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        return
                    chunk = json.loads(data)
                    if not isinstance(chunk, dict) or "error" in chunk:
                        raise LLMError("模型返回错误事件")
                    usage = chunk.get("usage")
                    if isinstance(usage, dict) and usage_box is not None:
                        for key in ("prompt_tokens", "completion_tokens"):
                            value = usage.get(key)
                            if type(value) is int and value >= 0:
                                usage_box[key] = value
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0]
                    if choice.get("finish_reason") not in {None, "stop"}:
                        raise LLMError("模型回复未完整结束")
                    content = (choice.get("delta") or {}).get("content")
                    if content:
                        if not isinstance(content, str) or len(content) > remaining:
                            raise LLMError("模型回复超出限制")
                        remaining -= len(content)
                        yield content
                raise LLMError("模型流缺少终止标记")
    except (httpx.HTTPError, TimeoutError, ValueError, AttributeError, TypeError, KeyError, IndexError) as e:
        raise LLMError("模型连接失败、超时或响应格式无效") from e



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
    if settings.LLM_LOCAL:
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    try:
        async with asyncio.timeout(settings.LLM_TIMEOUT), httpx.AsyncClient(
            timeout=settings.LLM_TIMEOUT, trust_env=not settings.LLM_LOCAL
        ) as client:
            async with client.stream(
                "POST", f"{settings.DEEPSEEK_BASE_URL}/chat/completions", json=payload, headers=_headers()
            ) as resp:
                resp.raise_for_status()
                raw = bytearray()
                async for block in resp.aiter_bytes():
                    if len(raw) + len(block) > 1024 * 1024:
                        raise LLMError("模型响应超过限制")
                    raw.extend(block)
        data = json.loads(raw)
        if "error" in data:
            raise LLMError("模型返回错误")
        text = data["choices"][0]["message"]["content"]
        if not isinstance(text, str):
            raise LLMError("模型回复不是文本")
        usage = data.get("usage")
        return text, usage if isinstance(usage, dict) else None
    except (httpx.HTTPError, TimeoutError, ValueError, TypeError, KeyError, IndexError) as e:
        raise LLMError("模型连接失败、超时或响应格式无效") from e
