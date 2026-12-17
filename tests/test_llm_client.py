"""模型連線客戶端的測試：用 httpx.MockTransport，不呼叫真的服務。"""

import importlib
import json
from pathlib import Path

import httpx
import pytest

from app import config
from app.agent import llm_client
from app.agent.errors import LlmError, LlmNotConfiguredError
from app.agent.llm_client import ImagePart

SECRET = "sk-test-secret-123"


@pytest.fixture(autouse=True)
def _llm_connection(monkeypatch: pytest.MonkeyPatch):
    """測試不該被本機 .env 影響，每個測試都用同一組假的模型連線。"""
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://api.example.com/v1")
    monkeypatch.setattr(config, "LLM_MODEL", "vision-model")
    monkeypatch.setattr(config, "LLM_API_KEY", SECRET)


def _reply(content: object, finish_reason: str = "stop") -> dict:
    return {
        "choices": [
            {"message": {"role": "assistant", "content": content}, "finish_reason": finish_reason}
        ]
    }


def _transport(
    response: httpx.Response, seen: list[httpx.Request] | None = None
) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return response

    return httpx.MockTransport(handler)


async def test_sends_model_and_text_prompt_to_chat_completions():
    seen: list[httpx.Request] = []

    text = await llm_client.chat(
        "解這題", transport=_transport(httpx.Response(200, json=_reply("好")), seen)
    )

    assert text == "好"
    assert str(seen[0].url) == "https://api.example.com/v1/chat/completions"
    body = json.loads(seen[0].content)
    assert body == {
        "model": "vision-model",
        "stream": False,
        "messages": [{"role": "user", "content": "解這題"}],
    }


async def test_sends_image_as_data_url_content_part():
    seen: list[httpx.Request] = []

    await llm_client.chat(
        "看圖",
        (ImagePart(data="QUJD", mime_type="image/jpeg"),),
        transport=_transport(httpx.Response(200, json=_reply("好")), seen),
    )

    content = json.loads(seen[0].content)["messages"][0]["content"]
    assert content == [
        {"type": "text", "text": "看圖"},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,QUJD"}},
    ]


async def test_sends_bearer_token_when_api_key_is_set():
    seen: list[httpx.Request] = []

    await llm_client.chat("x", transport=_transport(httpx.Response(200, json=_reply("好")), seen))

    assert seen[0].headers["Authorization"] == f"Bearer {SECRET}"


async def test_omits_authorization_header_when_api_key_is_empty(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "")
    seen: list[httpx.Request] = []

    await llm_client.chat("x", transport=_transport(httpx.Response(200, json=_reply("好")), seen))

    assert "Authorization" not in seen[0].headers


def test_trailing_slash_in_base_url_is_stripped_by_config(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.example.com/v1/")
    reloaded = importlib.reload(config)
    try:
        assert reloaded.LLM_BASE_URL == "https://api.example.com/v1"
    finally:
        monkeypatch.delenv("LLM_BASE_URL")
        importlib.reload(config)


def test_timeout_defaults_to_120_seconds_when_env_is_unset(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("LLM_TIMEOUT_SECONDS", raising=False)

    assert config.env_positive_seconds("LLM_TIMEOUT_SECONDS", 120) == 120


def test_timeout_follows_env_when_set(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", " 600 ")
    assert config.env_positive_seconds("LLM_TIMEOUT_SECONDS", 120) == 600

    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "2.5")
    assert config.env_positive_seconds("LLM_TIMEOUT_SECONDS", 120) == 2.5


@pytest.mark.parametrize("raw", ["abc", "0", "-30", "nan", "inf"])
def test_invalid_timeout_env_falls_back_to_default_with_warning(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, raw: str
):
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", raw)

    with caplog.at_level("WARNING", logger="app.config"):
        seconds = config.env_positive_seconds("LLM_TIMEOUT_SECONDS", 120)

    assert seconds == 120
    assert "LLM_TIMEOUT_SECONDS" in caplog.text


def test_config_reads_timeout_from_env_on_load(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "300")
    reloaded = importlib.reload(config)
    try:
        assert reloaded.LLM_TIMEOUT_SECONDS == 300
    finally:
        monkeypatch.delenv("LLM_TIMEOUT_SECONDS")
        importlib.reload(config)


async def test_joins_text_parts_when_content_is_a_list():
    reply = _reply(
        [{"type": "text", "text": "前"}, {"type": "other"}, {"type": "text", "text": "後"}]
    )

    text = await llm_client.chat("x", transport=_transport(httpx.Response(200, json=reply)))

    assert text == "前後"


async def test_ignores_reasoning_content():
    reply = _reply("答案")
    reply["choices"][0]["message"]["reasoning_content"] = "想很久"

    text = await llm_client.chat("x", transport=_transport(httpx.Response(200, json=reply)))

    assert text == "答案"


async def test_rejects_reply_truncated_by_length():
    reply = _reply('{"a":', finish_reason="length")

    with pytest.raises(LlmError, match="截斷"):
        await llm_client.chat("x", transport=_transport(httpx.Response(200, json=reply)))


async def test_rejects_empty_reply():
    with pytest.raises(LlmError, match="空內容"):
        await llm_client.chat("x", transport=_transport(httpx.Response(200, json=_reply("  "))))


async def test_rejects_reply_without_choices():
    with pytest.raises(LlmError, match="空內容"):
        await llm_client.chat("x", transport=_transport(httpx.Response(200, json={})))


async def test_rejects_non_json_reply():
    with pytest.raises(LlmError, match="不是 JSON"):
        await llm_client.chat("x", transport=_transport(httpx.Response(200, text="<html>")))


async def test_maps_401_to_api_key_message():
    with pytest.raises(LlmError, match="LLM_API_KEY"):
        await llm_client.chat("x", transport=_transport(httpx.Response(401, json={})))


async def test_maps_404_to_base_url_or_model_message():
    with pytest.raises(LlmError, match="LLM_BASE_URL.*LLM_MODEL"):
        await llm_client.chat("x", transport=_transport(httpx.Response(404, json={})))


async def test_maps_429_to_rate_limit_message():
    with pytest.raises(LlmError, match="速率限制"):
        await llm_client.chat("x", transport=_transport(httpx.Response(429, json={})))


async def test_other_4xx_carries_service_error_message():
    body = {"error": {"message": "model does not support image input"}}

    with pytest.raises(LlmError, match="does not support image"):
        await llm_client.chat("x", transport=_transport(httpx.Response(400, json=body)))


async def test_5xx_reports_status_code():
    with pytest.raises(LlmError, match="HTTP 503"):
        await llm_client.chat("x", transport=_transport(httpx.Response(503, text="down")))


async def test_wraps_connect_error_as_llm_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(LlmError, match="連不到 api.example.com"):
        await llm_client.chat("x", transport=httpx.MockTransport(handler))


async def test_wraps_timeout_as_llm_error(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(config, "LLM_TIMEOUT_SECONDS", 120)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LlmError, match="120 秒"):
        await llm_client.chat("x", transport=httpx.MockTransport(handler))


async def test_timeout_error_message_shows_configured_seconds(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(config, "LLM_TIMEOUT_SECONDS", 600)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LlmError, match="超過 600 秒沒有回完"):
        await llm_client.chat("x", transport=httpx.MockTransport(handler))


async def test_never_puts_api_key_in_error_message():
    body = {"error": {"message": f"invalid key {SECRET} for this model"}}

    with pytest.raises(LlmError) as caught:
        await llm_client.chat("x", transport=_transport(httpx.Response(400, json=body)))

    assert SECRET not in str(caught.value)


async def test_refuses_without_base_url_or_model(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(config, "LLM_MODEL", "")

    with pytest.raises(LlmNotConfiguredError):
        await llm_client.chat("x", transport=_transport(httpx.Response(200, json=_reply("好"))))


def test_model_label_is_host_and_model():
    assert llm_client.model_label() == "api.example.com/vision-model"


def test_app_code_has_no_pi_or_zai_references():
    """Pi 與 z.ai 綁定已移除（ADR 0013）；GLM_ 只允許出現在 main.py 的遷移提示。"""
    app_dir = Path(__file__).resolve().parent.parent / "app"
    offenders = []
    for path in [*app_dir.rglob("*.py"), *app_dir.rglob("*.js")]:
        text = path.read_text(encoding="utf-8")
        banned = ["pi_client", "zai-", "PiSolver", "providers.resolver"]
        if path.name != "main.py":
            banned.append("GLM_")
        offenders += [f"{path.name}: {word}" for word in banned if word in text]
    assert offenders == []
