"""LLM 网关：DeepSeek（OpenAI 兼容）。SSE 流式 + 非流式两种调用。"""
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
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT, trust_env=not settings.LLM_LOCAL) as client:
            async with client.stream(
                "POST", f"{settings.DEEPSEEK_BASE_URL}/chat/completions", json=payload, headers=_headers()
            ) as resp:
                if resp.status_code != 200:
                    raise LLMError(f"LLM 服务返回 HTTP {resp.status_code}")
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
        raise LLMError("模型连接失败或超时，请检查服务地址、端口和模型是否已加载") from e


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
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT, trust_env=not settings.LLM_LOCAL) as client:
            resp = await client.post(
                f"{settings.DEEPSEEK_BASE_URL}/chat/completions", json=payload, headers=_headers()
            )
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as e:
        raise LLMError("模型连接失败或超时，请检查服务地址、端口和模型是否已加载") from e
    usage = data.get("usage")
    text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
    return text or "", usage
