"""OpenAI-compatible Chat Completions client (same form as v2).

Players configure an HTTPS base URL, an API key and a model name; requests go
to `<base>/chat/completions` with a Bearer token.  Only public HTTPS hosts are
allowed, responses are size-limited, and every call is recorded with its
token usage.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx
from sqlalchemy import func, select

from ...infra.aio import blocking
from ...infra.config import settings
from ...infra.db import Session
from ...infra.models import ModelCall
from ...domain.errors import RuleError, need

MAX_RESPONSE = 128 * 1024
TIMEOUT = httpx.Timeout(40, connect=8)


@dataclass
class Endpoint:
    base_url: str
    key: str
    model: str


class ModelError(RuntimeError):
    """A model call failed; the message is safe to show to the player."""


async def validate_base_url(url: str) -> str:
    p = urlsplit(url.strip())
    need(p.scheme == "https" and bool(p.hostname) and not p.username and not p.password
         and not p.query and not p.fragment, "请填写公开的 HTTPS 接口地址（例如服务商提供的 /v1 地址）")
    need(p.port in (None, 443), "仅支持 HTTPS 标准端口 443")
    if not settings.allow_private_model_hosts:
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(p.hostname, 443, type=socket.SOCK_STREAM)
        except OSError:
            raise RuleError("无法解析接口域名") from None
        need(infos and all(ipaddress.ip_address(i[4][0]).is_global for i in infos),
             "接口地址不能指向本机、内网或保留地址")
    return url.strip().rstrip("/")


def parse(raw: bytes) -> tuple[dict, int, int]:
    """Extract the JSON object the model returned, plus token usage."""
    try:
        payload = json.loads(raw)
        content = payload["choices"][0]["message"]["content"]
        if not isinstance(content, str):
            raise TypeError
        text = content.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1].rsplit("```", 1)[0]
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end < start:
            raise ValueError
        result = json.loads(text[start:end + 1])
        if not isinstance(result, dict):
            raise TypeError
        usage = payload.get("usage") or {}
        prompt = int(usage.get("prompt_tokens") or 0)
        completion = int(usage.get("completion_tokens") or 0)
        return result, max(0, prompt), max(0, completion)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        raise ModelError("模型返回的内容不是约定的 JSON 格式") from None


def calls_today(user_id: str | None) -> int:
    start = time.time() - 86400
    with Session() as db:
        q = select(func.count()).select_from(ModelCall).where(ModelCall.started >= start)
        q = q.where(ModelCall.user_id.is_(None) if user_id is None else ModelCall.user_id == user_id)
        return db.scalar(q) or 0


def last_call(user_id: str) -> float:
    with Session() as db:
        return db.scalar(select(func.max(ModelCall.started)).where(ModelCall.user_id == user_id)) or 0.0


def _start_record(user_id: str | None, purpose: str) -> int:
    with Session() as db:
        row = ModelCall(user_id=user_id, purpose=purpose)
        db.add(row)
        db.commit()
        return row.id


def _finish_record(rid: int, status: str, prompt: int = 0, completion: int = 0, error: str | None = None) -> None:
    with Session() as db:
        row = db.get(ModelCall, rid)
        if row:
            row.status, row.finished = status, time.time()
            row.prompt_tokens, row.completion_tokens, row.error = prompt, completion, (error or "")[:300] or None
            db.commit()


# Tests replace this to avoid the network.
transport: httpx.AsyncBaseTransport | None = None


async def chat(endpoint: Endpoint, system: str, user: dict, *, purpose: str, user_id: str | None,
               temperature: float = 0.5, max_tokens: int = 1000) -> dict:
    rid = await blocking(_start_record, user_id, purpose)
    try:
        base = await validate_base_url(endpoint.base_url)
        body = {
            "model": endpoint.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=False, trust_env=False,
                                     transport=transport) as client:
            async with client.stream("POST", base + "/chat/completions", json=body, headers={
                "Authorization": "Bearer " + endpoint.key, "Content-Type": "application/json",
            }) as response:
                if response.status_code != 200:
                    raise ModelError(f"模型服务返回 HTTP {response.status_code}，请检查地址、密钥与模型名")
                raw = b""
                async for chunk in response.aiter_bytes():
                    raw += chunk
                    if len(raw) > MAX_RESPONSE:
                        raise ModelError("模型响应过大")
        result, prompt, completion = parse(raw)
        await blocking(_finish_record, rid, "ok", prompt, completion)
        return result
    except asyncio.CancelledError:
        await blocking(_finish_record, rid, "cancelled")
        raise
    except RuleError as error:
        await blocking(_finish_record, rid, "failed", error=str(error))
        raise ModelError(str(error)) from None
    except ModelError as error:
        await blocking(_finish_record, rid, "failed", error=str(error))
        raise
    except httpx.TimeoutException:
        await blocking(_finish_record, rid, "failed", error="timeout")
        raise ModelError("模型响应超时，请稍后重试") from None
    except httpx.HTTPError as error:
        await blocking(_finish_record, rid, "failed", error=type(error).__name__)
        raise ModelError(f"无法连接模型服务（{type(error).__name__}）") from None


def town_endpoint() -> Endpoint | None:
    if settings.town_model_base_url and settings.town_model_key and settings.town_model_name:
        return Endpoint(settings.town_model_base_url, settings.town_model_key, settings.town_model_name)
    return None
