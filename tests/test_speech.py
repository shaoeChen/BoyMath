"""朗讀（TTS）端點的測試。

假 TTS 用 ThreadingHTTPServer 真的聽在 127.0.0.1，
讓 httpx 走真實的 socket，不用 mock 客戶端。
"""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db, speech
from app.agent import providers
from app.agent.service import FakeSolver
from app.deps import get_solver
from app.main import app

MP3_BYTES = b"ID3" + b"\x00" * 64


async def _fixed_endpoint():
    """測試不要真的去探測端點，直接給第一個。"""
    return providers.ENDPOINTS[0]


class _FakeTtsHandler(BaseHTTPRequestHandler):
    """只認 /health 與 /v1/audio/speech；行為由 server.mode 決定。"""

    def log_message(self, *_args: object) -> None:
        pass

    def do_GET(self) -> None:
        if self.path != "/health":
            self._send(404, "application/json", b"{}")
            return
        self._send(200, "application/json", b'{"status": "ok"}')

    def do_POST(self) -> None:
        if self.path != "/v1/audio/speech":
            self._send(404, "application/json", b"{}")
            return
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.requests.append(json.loads(body))
        mode = self.server.mode
        if mode == "http_500":
            self._send(500, "application/json", b'{"error": "boom"}')
        elif mode == "json":
            self._send(200, "application/json", b'{"error": "not audio"}')
        else:
            self._send(200, "audio/mpeg", MP3_BYTES)

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def tts_server() -> Iterator[ThreadingHTTPServer]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FakeTtsHandler)
    server.requests = []
    server.mode = "ok"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture(autouse=True)
def clean_service() -> Iterator[None]:
    speech.service.reset()
    yield
    speech.service.reset()


@pytest.fixture
def client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    tts_server: ThreadingHTTPServer,
) -> Iterator[TestClient]:
    """跟 test_api 一樣把資料放暫存位置，TTS 指向假服務。"""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "IMAGE_DIR", tmp_path / "images")
    monkeypatch.setattr(config, "TTS_BASE_URL", f"http://127.0.0.1:{tts_server.server_address[1]}")
    monkeypatch.setattr(providers.resolver, "resolve", _fixed_endpoint)
    app.dependency_overrides[get_solver] = FakeSolver
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_speech_returns_mp3_from_tts(client: TestClient, tts_server: ThreadingHTTPServer):
    response = client.post("/api/speech", json={"text": "先定整體，再算部分。"})

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content == MP3_BYTES
    assert tts_server.requests == [
        {
            "model": config.TTS_MODEL,
            "input": "先定整體，再算部分。",
            "voice": config.TTS_VOICE,
            "response_format": "mp3",
            "stream": False,
        }
    ]


def test_speech_too_long_is_400(client: TestClient):
    response = client.post("/api/speech", json={"text": "題" * (config.SPEECH_MAX_CHARS + 1)})

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "speech_text_too_long"


def test_speech_unavailable_is_503_and_logged(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(config, "TTS_BASE_URL", "http://127.0.0.1:1")

    response = client.post("/api/speech", json={"text": "一句話"})

    assert response.status_code == 503
    assert response.json()["detail"]["reason"] == "tts_unavailable"
    conn = db.connect(config.DB_PATH)
    try:
        rows = conn.execute(
            "SELECT level, event, detail FROM app_log WHERE event = 'tts_failed'"
        ).fetchall()
    finally:
        conn.close()
    assert len(rows) == 1
    assert rows[0][0] == "error"
    assert json.loads(rows[0][2])["reason"] == "tts_unavailable"


def test_speech_service_http_error_is_503(client: TestClient, tts_server: ThreadingHTTPServer):
    tts_server.mode = "http_500"

    response = client.post("/api/speech", json={"text": "一句話"})

    assert response.status_code == 503
    assert response.json()["detail"]["reason"] == "tts_unavailable"


def test_speech_non_audio_is_502(client: TestClient, tts_server: ThreadingHTTPServer):
    tts_server.mode = "json"

    response = client.post("/api/speech", json={"text": "一句話"})

    assert response.status_code == 502
    assert response.json()["detail"]["reason"] == "tts_error"


def test_speech_caches_identical_text(client: TestClient, tts_server: ThreadingHTTPServer):
    first = client.post("/api/speech", json={"text": "同一句話"})
    second = client.post("/api/speech", json={"text": "同一句話"})

    assert first.content == second.content == MP3_BYTES
    assert len(tts_server.requests) == 1


def test_speech_available_true(client: TestClient):
    assert client.get("/api/speech/available").json() == {"available": True}


def test_speech_available_false_when_base_url_unset(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(config, "TTS_BASE_URL", "")

    assert client.get("/api/speech/available").json() == {"available": False}
    assert client.post("/api/speech", json={"text": "一句話"}).status_code == 503


def test_speech_available_false_when_service_down(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(config, "TTS_BASE_URL", "http://127.0.0.1:1")

    assert client.get("/api/speech/available").json() == {"available": False}
