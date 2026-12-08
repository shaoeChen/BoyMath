"""朗讀（TTS）端點。"""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, HTTPException, Response

from app import config, db, speech
from app.schema import SpeechAvailable, SpeechRequest

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["speech"])


def _log_failure(reason: str, chars: int) -> None:
    """朗讀失敗寫一筆 app_log；日誌自己壞掉不擋住回應。"""
    conn = db.connect()
    try:
        db.write_log(
            conn,
            level="error",
            event="tts_failed",
            detail=json.dumps({"reason": reason, "chars": chars}, ensure_ascii=False),
        )
    except Exception:  # noqa: BLE001
        logger.exception("寫 tts_failed 日誌失敗")
    finally:
        conn.close()


@router.post("/speech")
async def synthesize_speech(request: SpeechRequest) -> Response:
    """把文字轉成 mp3 音訊；相同文字有快取就不重新生成。"""
    if len(request.text) > config.SPEECH_MAX_CHARS:
        raise HTTPException(status_code=400, detail={"reason": "speech_text_too_long"})
    try:
        media_type, audio = await speech.service.synthesize(request.text)
    except speech.TtsUnavailableError as exc:
        _log_failure("tts_unavailable", len(request.text))
        raise HTTPException(status_code=503, detail={"reason": "tts_unavailable"}) from exc
    except speech.TtsError as exc:
        _log_failure("tts_error", len(request.text))
        raise HTTPException(status_code=502, detail={"reason": "tts_error"}) from exc
    return Response(content=audio, media_type=media_type)


@router.get("/speech/available", response_model=SpeechAvailable)
async def speech_available() -> SpeechAvailable:
    """查 TTS 服務有沒有在跑；60 秒內只外呼一次。"""
    return SpeechAvailable(available=await speech.service.available())
