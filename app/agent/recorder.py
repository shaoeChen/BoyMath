"""記錄每一次 agent 呼叫，成功與失敗都留。"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Awaitable, Callable

from app import config, db


def _model_name() -> str:
    return f"{config.MODEL_PROVIDER}/{config.MODEL_ID}"


async def run_recorded[T](
    conn: sqlite3.Connection,
    *,
    kind: str,
    prompt: str,
    call: Callable[[], Awaitable[T]],
    to_text: Callable[[T], str],
) -> T:
    """執行一次 agent 呼叫，不論成敗都寫一筆 agent_call。

    先寫紀錄再往外拋，例外才會留得住；呼叫端只負責把錯誤轉成 HTTP 回應。
    """
    started = time.perf_counter()
    try:
        result = await call()
    except Exception as exc:
        elapsed = int((time.perf_counter() - started) * 1000)
        db.write_agent_call(
            conn,
            kind=kind,
            model=_model_name(),
            prompt=prompt,
            raw_output="",
            ok=False,
            error=str(exc),
            duration_ms=elapsed,
        )
        raise

    elapsed = int((time.perf_counter() - started) * 1000)
    db.write_agent_call(
        conn,
        kind=kind,
        model=_model_name(),
        prompt=prompt,
        raw_output=to_text(result),
        ok=True,
        duration_ms=elapsed,
    )
    return result
