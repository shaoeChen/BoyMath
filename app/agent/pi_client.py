"""用 Pi 的 RPC 模式跑一輪對話。

每次呼叫都起一個獨立的子行程：Pi 一次只處理一個 prompt，失敗就整個重開，
不用處理殘留狀態。協定見 Pi 的 docs/rpc.md。
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass

from app import config
from app.agent import providers
from app.agent.errors import MissingApiKeyError, PiError, PiNotFoundError

# 從沒有主控台的行程起 Pi 時，不要讓 cmd.exe 跳出視窗。
_CREATE_NO_WINDOW = 0x08000000
_READ_CHUNK = 65536
_STOP_TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class ImagePart:
    """要送給 Pi 的一張圖片。"""

    data: str
    mime_type: str


def prompt_command(message: str, images: Sequence[ImagePart] = ()) -> dict[str, object]:
    """組成 RPC 的 prompt 指令。"""
    command: dict[str, object] = {"type": "prompt", "message": message}
    if images:
        command["images"] = [
            {"type": "image", "data": part.data, "mimeType": part.mime_type} for part in images
        ]
    return command


def _assistant_message(event: dict[str, object]) -> dict[str, object] | None:
    if event.get("type") != "message_end":
        return None
    message = event.get("message")
    if isinstance(message, dict) and message.get("role") == "assistant":
        return message
    return None


def assistant_text(event: dict[str, object]) -> str | None:
    """取出 assistant 訊息裡的純文字；不是 assistant 的 message_end 就回 None。"""
    message = _assistant_message(event)
    if message is None:
        return None
    content = message.get("content")
    if not isinstance(content, list):
        return ""
    return "".join(
        str(part["text"])
        for part in content
        if isinstance(part, dict) and part.get("type") == "text" and "text" in part
    )


def assistant_error(event: dict[str, object]) -> str | None:
    """Assistant 訊息以錯誤結束時，回傳模型給的錯誤訊息。"""
    message = _assistant_message(event)
    if message is None or message.get("stopReason") != "error":
        return None
    return str(message.get("errorMessage") or "模型回報錯誤，沒有訊息")


async def iter_lines(stream: asyncio.StreamReader) -> AsyncIterator[str]:
    """逐行讀出 JSONL。

    不用 readline()：一行可能夾著整張圖片的 base64，超過它的預設上限。
    """
    buffer = b""
    while chunk := await stream.read(_READ_CHUNK):
        buffer += chunk
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            yield line.rstrip(b"\r").decode("utf-8", "replace")
    if buffer.strip():
        yield buffer.rstrip(b"\r").decode("utf-8", "replace")


async def _collect_reply(stream: asyncio.StreamReader) -> str:
    """讀事件直到 agent_settled，回傳最後一則 assistant 的文字。"""
    reply = ""
    async for raw in iter_lines(stream):
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "response" and event.get("success") is False:
            raise PiError(str(event.get("error") or "Pi 拒絕了這個 prompt"))
        error = assistant_error(event)
        if error is not None:
            raise PiError(error)
        text = assistant_text(event)
        if text is not None:
            reply = text
        if event.get("type") == "agent_settled":
            break
    return reply


async def _discard(stream: asyncio.StreamReader) -> None:
    """把剩下的輸出讀到 EOF，管線才會正常關閉。"""
    try:
        async with asyncio.timeout(_STOP_TIMEOUT_SECONDS):
            while await stream.read(_READ_CHUNK):
                pass
    except TimeoutError:
        pass


async def _shutdown(process: asyncio.subprocess.Process) -> str:
    """關掉子行程並收回 stderr，避免留下孤兒行程。"""
    if process.stdin is not None and not process.stdin.is_closing():
        process.stdin.close()
    if process.returncode is None:
        process.terminate()
    try:
        await asyncio.wait_for(process.wait(), timeout=_STOP_TIMEOUT_SECONDS)
    except TimeoutError:
        process.kill()
        await process.wait()
    if process.stdout is not None:
        await _discard(process.stdout)
    if process.stderr is None:
        return ""
    return (await process.stderr.read()).decode("utf-8", "replace")


def rpc_args(provider: str) -> tuple[str, ...]:
    """組出這一輪要給 Pi 的參數：固定旗標加上挑好的 provider。"""
    return (*config.PI_RPC_ARGS, "--provider", provider, "--model", config.MODEL_ID)


async def run_pi(message: str, images: Sequence[ImagePart] = ()) -> str:
    """起一個 Pi 子行程，送出 prompt，回傳最後一則 assistant 的文字。"""
    if not providers.api_key():
        raise MissingApiKeyError("沒有設定 GLM_API_KEY，先在 .env 補上再試")

    endpoint = await providers.resolver.resolve()
    if endpoint is None:
        raise PiError("四個 z.ai 端點都不通：金鑰沒有額度，或方案沒有開通")

    executable = shutil.which(config.PI_BIN)
    if executable is None:
        raise PiNotFoundError(f"找不到 {config.PI_BIN}，請先安裝 Pi")

    process = await asyncio.create_subprocess_exec(
        executable,
        *rpc_args(endpoint.provider),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        creationflags=_CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    if process.stdin is None or process.stdout is None:
        raise PiError("Pi 的輸出入管線沒有建立起來")

    stderr = ""
    reply = ""
    try:
        payload = json.dumps(prompt_command(message, images), ensure_ascii=False) + "\n"
        process.stdin.write(payload.encode("utf-8"))
        await process.stdin.drain()
        reply = await asyncio.wait_for(
            _collect_reply(process.stdout), timeout=config.PI_TIMEOUT_SECONDS
        )
    except TimeoutError as exc:
        raise PiError(f"Pi 超過 {config.PI_TIMEOUT_SECONDS} 秒沒有回完") from exc
    finally:
        stderr = await _shutdown(process)

    if not reply.strip():
        detail = stderr.strip().splitlines()[-1] if stderr.strip() else "沒有任何輸出"
        raise PiError(f"Pi 沒有回話（{detail}）")
    return reply
