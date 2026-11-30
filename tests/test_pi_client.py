"""Pi RPC 協定的解析測試：用假的輸出字串，不呼叫真的模型。"""

import asyncio

import pytest

from app.agent.errors import MissingApiKeyError
from app.agent.pi_client import (
    ImagePart,
    assistant_error,
    assistant_text,
    iter_lines,
    prompt_command,
    rpc_args,
    run_pi,
)


def message_end(
    role: str,
    content: list[dict],
    stop_reason: str = "stop",
    error: str | None = None,
) -> dict:
    """組一個 message_end 事件，模擬 Pi 的 RPC 輸出。"""
    return {
        "type": "message_end",
        "message": {
            "role": role,
            "content": content,
            "stopReason": stop_reason,
            "errorMessage": error,
        },
    }


def test_assistant_text_joins_text_parts():
    event = message_end(
        "assistant",
        [{"type": "text", "text": "第一段"}, {"type": "text", "text": "第二段"}],
    )

    assert assistant_text(event) == "第一段第二段"


def test_assistant_text_ignores_user_messages():
    event = message_end("user", [{"type": "text", "text": "hi"}])

    assert assistant_text(event) is None


def test_assistant_error_reads_stop_reason():
    event = message_end("assistant", [], stop_reason="error", error="429: 沒有額度")

    assert assistant_error(event) == "429: 沒有額度"


def test_assistant_error_is_none_for_normal_stop():
    event = message_end("assistant", [{"type": "text", "text": "ok"}])

    assert assistant_error(event) is None


def test_prompt_command_encodes_images():
    command = prompt_command("看這張", [ImagePart(data="abc", mime_type="image/jpeg")])

    assert command["images"] == [{"type": "image", "data": "abc", "mimeType": "image/jpeg"}]


def test_prompt_command_without_images_omits_field():
    assert "images" not in prompt_command("hi")


def test_rpc_args_pin_the_chosen_provider_and_model():
    args = rpc_args("zai-coding-global")

    assert args[-4:] == ("--provider", "zai-coding-global", "--model", "glm-5.3-flash")
    assert "--no-tools" in args


async def test_iter_lines_handles_lines_bigger_than_default_limit():
    reader = asyncio.StreamReader()
    big = "x" * 200_000
    reader.feed_data(f'{{"text":"{big}"}}\n{{"ok":true}}\n'.encode())
    reader.feed_eof()

    lines = [line async for line in iter_lines(reader)]

    assert len(lines) == 2
    assert len(lines[0]) > 200_000


async def test_run_pi_refuses_without_api_key(monkeypatch):
    monkeypatch.delenv("GLM_API_KEY", raising=False)

    with pytest.raises(MissingApiKeyError):
        await run_pi("hi")
