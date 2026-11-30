"""挑一個真的能用的 z.ai 端點。

同一把 GLM 金鑰可能屬於一般付費、中國站或 Coding Plan，四種端點的 base URL
不同；啟動時各打一次最便宜的 chat 請求，第一個成功的就快取起來。之後每次
起 Pi 都用這個端點對應的 provider。
"""

from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass

import httpx

from app import config

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Endpoint:
    """一個 z.ai 相容端點。"""

    label: str
    provider: str
    base_url: str


ENDPOINTS: tuple[Endpoint, ...] = (
    Endpoint("coding-global", "zai-coding-global", "https://api.z.ai/api/coding/paas/v4"),
    Endpoint("coding-cn", "zai-coding-cn", "https://open.bigmodel.cn/api/coding/paas/v4"),
    Endpoint("global", "zai-global", "https://api.z.ai/api/paas/v4"),
    Endpoint("cn", "zai-cn", "https://open.bigmodel.cn/api/paas/v4"),
)


def api_key() -> str:
    """從環境變數取 GLM 金鑰；沒設定就回空字串。"""
    return os.environ.get("GLM_API_KEY", "")


def configured_endpoint() -> Endpoint | None:
    """`GLM_BASE_URL` 有填就照它選；可以填 label 或完整 URL。"""
    value = os.environ.get("GLM_BASE_URL", "").strip().rstrip("/")
    if not value:
        return None
    for endpoint in ENDPOINTS:
        if value in (endpoint.label, endpoint.base_url):
            return endpoint
    logger.warning("GLM_BASE_URL=%s 不是支援的端點，改用自動探測", value)
    return None


async def _answers(
    endpoint: Endpoint,
    key: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> bool:
    """用最小的 chat 請求確認這個端點真的能算（只回 200 才算數）。"""
    payload = {
        "model": config.MODEL_ID,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 1,
        "stream": False,
    }
    try:
        async with httpx.AsyncClient(
            timeout=config.PROBE_TIMEOUT_SECONDS,
            transport=transport,
        ) as client:
            response = await client.post(
                f"{endpoint.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json=payload,
            )
    except httpx.HTTPError as exc:
        logger.warning("探測 %s 失敗：%s", endpoint.label, exc)
        return False
    return response.status_code == httpx.codes.OK


class EndpointResolver:
    """四選一：先看 `GLM_BASE_URL`，沒有就依序探測，成功後記住。"""

    def __init__(self) -> None:
        """建立空的快取；同一個 process 只探測一次成功結果。"""
        self._resolved: Endpoint | None = None
        self._lock = asyncio.Lock()

    def reset(self) -> None:
        """清掉快取，下次重新探測。"""
        self._resolved = None

    def current(self) -> Endpoint | None:
        """回傳目前選定的端點；還沒探測過就是 None。"""
        return self._resolved

    async def resolve(
        self,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> Endpoint | None:
        """回傳第一個能用的端點；全都不能用就回 None，下次呼叫會再試。"""
        if self._resolved is not None:
            return self._resolved

        fixed = configured_endpoint()
        if fixed is not None:
            self._resolved = fixed
            logger.info("使用指定的 z.ai 端點：%s", fixed.label)
            return fixed

        key = api_key()
        if not key:
            return None

        async with self._lock:
            if self._resolved is not None:
                return self._resolved
            for endpoint in ENDPOINTS:
                if await _answers(endpoint, key, transport=transport):
                    logger.info("使用 z.ai 端點：%s（%s）", endpoint.label, endpoint.base_url)
                    self._resolved = endpoint
                    return endpoint
                logger.warning("z.ai 端點 %s 不能用", endpoint.label)
        return None


resolver = EndpointResolver()
