"""FastAPI 入口。"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles

from app import config, db
from app.agent import providers
from app.routers import bundles, categories, patterns, practice, problems, speech

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """啟動時建立資料表，並先挑一個能用的 z.ai 端點。"""
    conn = db.connect()
    try:
        db.init_db(conn)
    finally:
        conn.close()
    if providers.api_key():
        endpoint = await providers.resolver.resolve()
        if endpoint is None:
            logger.warning("找不到可用的 z.ai 端點：金鑰沒有額度，或方案沒有開通")
    else:
        logger.warning("沒有設定 GLM_API_KEY，解題會回 503")
    if not config.TTS_BASE_URL:
        logger.info("沒有設定 TTS_BASE_URL，朗讀按鈕不會顯示")
    yield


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
    """回報服務是否活著、模型，以及挑到的 z.ai 端點。"""
    if not providers.api_key():
        return {"ok": False, "reason": "missing_api_key"}
    endpoint = providers.resolver.current()
    return {
        "ok": True,
        "model": f"{config.MODEL_PROVIDER}/{config.MODEL_ID}",
        "endpoint": endpoint.label if endpoint else None,
    }


app.include_router(problems.router)
app.include_router(categories.router)
app.include_router(patterns.router)
app.include_router(practice.router)
app.include_router(bundles.router)
app.include_router(speech.router)

app.mount("/", StaticFiles(directory=config.STATIC_DIR, html=True), name="static")
