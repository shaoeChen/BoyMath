"""朗讀（TTS）客戶端：呼叫本機 TTS 服務、健康檢查與記憶體快取。

TTS 服務（Docker 裡的 Kokoro）只綁 127.0.0.1，瀏覽器連不到，
所以前端一律打 `/api/speech`，由這裡代理過去。
"""

from __future__ import annotations

import hashlib
import time
from collections import OrderedDict

import httpx

from app import config


class TtsUnavailableError(Exception):
    """TTS 服務連不到、逾時或回非 2xx；前端顯示「語音服務沒開」。"""


class TtsError(Exception):
    """TTS 服務回來了，但不是音訊（例如 JSON 錯誤）。"""


class SpeechService:
    """整個 app 共用的 TTS 客戶端。

    快取兩樣東西：健康檢查結果（60 秒），以及生成過的音訊（上限 200 筆 FIFO）。
    都不落地，重啟即清空。
    """

    def __init__(self) -> None:
        """建立快取；音訊上限由 config.TTS_CACHE_LIMIT 決定。"""
        self._audio_cache: OrderedDict[str, tuple[str, bytes]] = OrderedDict()
        self._available: bool | None = None
        self._available_at: float = 0.0

    def reset(self) -> None:
        """測試用：清掉兩個快取。"""
        self._audio_cache.clear()
        self._available = None
        self._available_at = 0.0

    async def available(self) -> bool:
        """TTS 服務是否活著；沒設 TTS_BASE_URL 直接 false，不外呼。"""
        if not config.TTS_BASE_URL:
            return False
        now = time.monotonic()
        if (
            self._available is not None
            and now - self._available_at < config.TTS_HEALTH_CACHE_SECONDS
        ):
            return self._available
        try:
            async with httpx.AsyncClient(timeout=config.TTS_HEALTH_TIMEOUT_SECONDS) as client:
                response = await client.get(f"{config.TTS_BASE_URL}/health")
            self._available = response.is_success
        except httpx.HTTPError:
            self._available = False
        self._available_at = now
        return self._available

    def _cache_key(self, text: str) -> str:
        raw = f"{text}|{config.TTS_VOICE}|mp3".encode()
        return hashlib.sha1(raw).hexdigest()

    async def synthesize(self, text: str) -> tuple[str, bytes]:
        """把文字轉成音訊，回 (content-type, 位元組)；相同文字命中快取就不再呼叫。"""
        if not config.TTS_BASE_URL:
            raise TtsUnavailableError("TTS_BASE_URL 沒設定")
        key = self._cache_key(text)
        cached = self._audio_cache.get(key)
        if cached is not None:
            self._audio_cache.move_to_end(key)
            return cached
        payload = {
            "model": config.TTS_MODEL,
            "input": text,
            "voice": config.TTS_VOICE,
            "response_format": "mp3",
            "stream": False,
        }
        try:
            async with httpx.AsyncClient(timeout=config.TTS_TIMEOUT_SECONDS) as client:
                response = await client.post(f"{config.TTS_BASE_URL}/v1/audio/speech", json=payload)
        except httpx.HTTPError as exc:
            raise TtsUnavailableError(str(exc)) from exc
        if not response.is_success:
            raise TtsUnavailableError(f"TTS 服務回傳 {response.status_code}")
        content_type = response.headers.get("content-type", "").split(";")[0].strip()
        if not content_type.startswith("audio/") or not response.content:
            raise TtsError("TTS 沒有回傳音訊")
        result = (content_type, response.content)
        self._audio_cache[key] = result
        while len(self._audio_cache) > config.TTS_CACHE_LIMIT:
            self._audio_cache.popitem(last=False)
        return result


service = SpeechService()
