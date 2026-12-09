"""呼叫模型連線：任何 OpenAI Chat Completions 相容服務。

只用各家都支援的最小欄位（`model`、`messages`、`stream`），不送 `max_tokens`、
`temperature`、`response_format`：各家支援度不一，JSON 解析由 service 容錯。
見 ADR 0013。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from app import config
from app.agent.errors import LlmError, LlmNotConfiguredError


@dataclass(frozen=True)
class ImagePart:
    """要送給模型的一張圖片（base64）。"""

    data: str
    mime_type: str


def configured() -> bool:
    """`LLM_BASE_URL` 與 `LLM_MODEL` 都有值才算設定好；金鑰可空。"""
    return bool(config.LLM_BASE_URL and config.LLM_MODEL)


def host() -> str:
    """模型連線的 host，給 log 與 `agent_call` 用；不含路徑與金鑰。"""
    return urlsplit(config.LLM_BASE_URL).netloc or config.LLM_BASE_URL


def model_label() -> str:
    """`agent_call.model` 的寫法：`<host>/<model>`。"""
    return f"{host()}/{config.LLM_MODEL}"


def request_body(message: str, images: Sequence[ImagePart] = ()) -> dict[str, object]:
    """組成 Chat Completions 的 request body。"""
    content: object = message
    if images:
        # 部分本機服務不接受只有文字的 content 陣列，所以只在有圖片時才用陣列。
        content = [
            {"type": "text", "text": message},
            *(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{part.mime_type};base64,{part.data}"},
                }
                for part in images
            ),
        ]
    return {
        "model": config.LLM_MODEL,
        "stream": False,
        "messages": [{"role": "user", "content": content}],
    }


def _headers() -> dict[str, str]:
    if not config.LLM_API_KEY:
        return {}
    return {"Authorization": f"Bearer {config.LLM_API_KEY}"}


def _scrub(text: str) -> str:
    """服務偶爾會把收到的金鑰原樣寫進錯誤訊息，往外傳之前先遮掉。"""
    if config.LLM_API_KEY:
        text = text.replace(config.LLM_API_KEY, "***")
    return text


def _error_detail(response: httpx.Response) -> str:
    """取服務回的 `error.message`，沒有就取原文；只留前一段。"""
    detail = response.text
    try:
        data = response.json()
    except ValueError:
        data = None
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict) and error.get("message"):
            detail = str(error["message"])
        elif isinstance(error, str):
            detail = error
    return _scrub(detail.strip())[: config.LLM_ERROR_DETAIL_CHARS]


def status_error(response: httpx.Response) -> LlmError:
    """把非 200 的回應轉成讓家長知道下一步的錯誤。"""
    code = response.status_code
    where = host()
    if code in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
        return LlmError(f"{where} 拒絕了金鑰（HTTP {code}），檢查 LLM_API_KEY")
    if code == httpx.codes.NOT_FOUND:
        return LlmError(
            f"{where} 找不到路徑或模型（HTTP 404），"
            "檢查 LLM_BASE_URL 是否到 /v1 為止、LLM_MODEL 是否拼對"
        )
    if code == httpx.codes.TOO_MANY_REQUESTS:
        return LlmError(f"{where} 回報額度或速率限制（HTTP 429），稍後再試")
    if code >= httpx.codes.INTERNAL_SERVER_ERROR:
        return LlmError(f"{where} 服務端錯誤（HTTP {code}）：{_error_detail(response)}")
    return LlmError(f"{where} 拒絕了這個請求（HTTP {code}）：{_error_detail(response)}")


def _content_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(part["text"])
            for part in content
            if isinstance(part, dict) and part.get("type") == "text" and "text" in part
        )
    return ""


def reply_text(data: object) -> str:
    """從 Chat Completions 的回應取出 assistant 文字；不能用就丟 LlmError。"""
    choices = data.get("choices") if isinstance(data, dict) else None
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise LlmError(f"{host()} 回了空內容（沒有 choices）")
    choice = choices[0]
    if choice.get("finish_reason") == "length":
        raise LlmError(f"{host()} 的回覆被截斷，換一個上下文較大的模型再試")
    message = choice.get("message")
    text = _content_text(message.get("content") if isinstance(message, dict) else None)
    if not text.strip():
        raise LlmError(f"{host()} 回了空內容")
    return text


async def chat(
    message: str,
    images: Sequence[ImagePart] = (),
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    """送一則 user 訊息（可附圖片），回傳模型的文字回覆。"""
    if not configured():
        raise LlmNotConfiguredError("還沒設定模型連線，先在 .env 填 LLM_BASE_URL 與 LLM_MODEL")
    try:
        async with httpx.AsyncClient(
            timeout=config.LLM_TIMEOUT_SECONDS, transport=transport
        ) as client:
            response = await client.post(
                f"{config.LLM_BASE_URL}/chat/completions",
                headers=_headers(),
                json=request_body(message, images),
            )
    except httpx.TimeoutException as exc:
        raise LlmError(f"{host()} 超過 {config.LLM_TIMEOUT_SECONDS} 秒沒有回完") from exc
    except httpx.HTTPError as exc:
        raise LlmError(
            f"連不到 {host()}（{_scrub(str(exc))}），檢查 LLM_BASE_URL 與服務是否開著"
        ) from exc
    if response.status_code != httpx.codes.OK:
        raise status_error(response)
    try:
        data = response.json()
    except ValueError as exc:
        raise LlmError(f"{host()} 回了不是 JSON 的內容") from exc
    return reply_text(data)
