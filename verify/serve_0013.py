"""起假 TTS 與假 solver 的暫存伺服器，供朗讀流程的瀏覽器驗證。

預設：假 TTS 聽 127.0.0.1:8131（回一段真 WAV），app 聽 8133。
--no-tts：只有 app 聽 8134，且 TTS_BASE_URL 不設，驗證按鈕隱藏的路徑。
"""

import math
import os
import struct
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["LLM_BASE_URL"] = ""
os.environ["LLM_MODEL"] = ""
NO_TTS = "--no-tts" in sys.argv
if not NO_TTS:
    os.environ["TTS_BASE_URL"] = "http://127.0.0.1:8131"

from app import config  # noqa: E402

RUN_DIR = Path(__file__).resolve().parent.parent / "verify-run-0013"
RUN_DIR.mkdir(exist_ok=True)
config.DB_PATH = RUN_DIR / ("spec0013-notts.db" if NO_TTS else "spec0013.db")
config.DB_PATH.unlink(missing_ok=True)
config.IMAGE_DIR = RUN_DIR / "images"


def make_wav(seconds: float = 2.0, rate: int = 24000, freq: int = 440) -> bytes:
    """生成一段單音 WAV，讓 Chromium 真的播得完，前端狀態才走得動。"""
    frames = b"".join(
        struct.pack("<h", int(3000 * math.sin(2 * math.pi * freq * i / rate)))
        for i in range(int(rate * seconds))
    )
    return (
        b"RIFF"
        + struct.pack("<I", 36 + len(frames))
        + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
        + b"data"
        + struct.pack("<I", len(frames))
        + frames
    )


WAV_BYTES = make_wav()


if not NO_TTS:
    from fastapi import FastAPI, Request
    from fastapi.responses import Response

    fake_tts = FastAPI()

    @fake_tts.get("/health")
    async def fake_health() -> dict[str, str]:
        return {"status": "ok"}

    @fake_tts.post("/v1/audio/speech")
    async def fake_speech(request: Request) -> Response:
        payload = await request.json()
        if payload.get("input") == "壞掉":
            return Response(content=b'{"error": "boom"}', media_type="application/json")
        return Response(content=WAV_BYTES, media_type="audio/wav")

    def run_fake_tts() -> None:
        import uvicorn

        uvicorn.run(fake_tts, host="127.0.0.1", port=8131, log_level="warning")

    threading.Thread(target=run_fake_tts, daemon=True).start()

from app.agent.service import FakeSolver  # noqa: E402
from app.deps import get_solver  # noqa: E402
from app.main import app  # noqa: E402

import uvicorn  # noqa: E402

app.dependency_overrides[get_solver] = FakeSolver

uvicorn.run(app, host="127.0.0.1", port=(8134 if NO_TTS else 8133), log_level="warning")
