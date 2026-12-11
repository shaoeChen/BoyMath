"""FastAPI 入口。"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles

from app import config, db
from app.agent import llm_client
from app.routers import bundles, categories, patterns, practice, problems, reports, speech

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """啟動時建立資料表，並檢查模型連線有沒有設定。"""
    conn = db.connect()
    try:
        db.init_db(conn)
    finally:
        conn.close()
    _warn_if_llm_not_configured()
    if not config.TTS_BASE_URL:
        logger.info("沒有設定 TTS_BASE_URL，朗讀按鈕不會顯示")
    yield


def _warn_if_llm_not_configured() -> None:
    """不在啟動時打模型：各家對最小請求的接受度不同，誤判比不判更糟（spec 0020 §2.5）。"""
    if llm_client.configured():
        logger.info("模型連線：%s", llm_client.model_label())
        return
    logger.warning("沒有設定模型連線（LLM_BASE_URL、LLM_MODEL），解題會回 503")
    if os.environ.get("GLM_API_KEY"):
        logger.warning(
            "GLM_API_KEY、GLM_BASE_URL 已停用，請改設 LLM_BASE_URL、LLM_API_KEY、LLM_MODEL，"
            "見 README 的遷移段落"
        )


app = FastAPI(title="BoyMath", lifespan=lifespan)


@app.middleware("http")
async def no_cache_ui(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """前端檔案每次都要回伺服器確認，避免別台裝置快取到舊 CSS／JS。"""
    response = await call_next(request)
    if request.url.path in ("/", "/index.html", "/app.css", "/app.js"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


@app.get("/api/health")
def health() -> dict[str, object]:
    """回報模型連線有沒有設定；只看設定，不實際打模型。"""
    if not llm_client.configured():
        return {"ok": False, "reason": "llm_not_configured"}
    return {"ok": True, "model": config.LLM_MODEL, "host": llm_client.host()}


app.include_router(problems.router)
app.include_router(categories.router)
app.include_router(patterns.router)
app.include_router(practice.router)
app.include_router(bundles.router)
app.include_router(reports.router)
app.include_router(speech.router)

app.mount("/", StaticFiles(directory=config.STATIC_DIR, html=True), name="static")
