"""執行時設定：路徑與常數。

所有模組層級的常數集中在這裡，其他模組不得自己定義路徑或上限值。
"""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"

# 金鑰與服務地址只放本機 .env；載入成環境變數後，Pi 子行程也讀得到同一份。
load_dotenv(ENV_FILE)

logger = logging.getLogger(__name__)

DATA_DIR = BASE_DIR / "data"
IMAGE_DIR = DATA_DIR / "images"
LOG_DIR = DATA_DIR / "logs"
DB_PATH = DATA_DIR / "boymath.db"

STATIC_DIR = Path(__file__).resolve().parent / "static"

# 模型連線：任何 OpenAI Chat Completions 相容服務（ADR 0013）。
# 金鑰可空，本機的 Ollama／LM Studio 不需要金鑰。
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "").strip().rstrip("/")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "").strip()
LLM_MODEL = os.environ.get("LLM_MODEL", "").strip()
LLM_DEFAULT_TIMEOUT_SECONDS = 120


def env_positive_seconds(name: str, default: int) -> float:
    """讀環境變數裡的秒數；沒設或不是正數就用預設值，設錯只留警告、不讓 app 起不來。"""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        seconds = float(raw)
    except ValueError:
        seconds = 0
    if not 0 < seconds < float("inf"):
        logger.warning("%s=%r 不是正數，改用預設 %s 秒", name, raw, default)
        return default
    # 整數秒顯示成「300 秒」而不是「300.0 秒」，逾時錯誤訊息會直接帶這個值。
    return int(seconds) if seconds.is_integer() else seconds


# CPU 跑的本機慢模型（Ollama／LM Studio）可在 .env 調大。
LLM_TIMEOUT_SECONDS = env_positive_seconds("LLM_TIMEOUT_SECONDS", LLM_DEFAULT_TIMEOUT_SECONDS)
LLM_ERROR_DETAIL_CHARS = 200
# 同一時間最多幾支模型呼叫；api.z.ai 同時收到多支請求會回 429（ADR 0015）。
# 逾時從各呼叫自己送出請求才起算，排隊等鎖的時間不算在 LLM_TIMEOUT_SECONDS 內。
LLM_MAX_CONCURRENT_CALLS = 1

MAX_IMAGE_BYTES = 8 * 1024 * 1024
IMAGE_SUFFIX = ".png"

# 匯入的題目沒有照片，用空字串當哨兵值；匯出成分享包時也不帶照片。
NO_IMAGE = ""
BUNDLE_FORMAT = "boymath-bundle"
BUNDLE_FORMAT_VERSION = 2
MAX_BUNDLE_BYTES = 8 * 1024 * 1024

DEFAULT_PRACTICE_COUNT = 5
MAX_PRACTICE_COUNT = 20
PRACTICE_GENERATION_ATTEMPTS = 2
# 出題時注入的題型原始範例題目上限：鎖住題型結構，同時控制 prompt 長度。
PRACTICE_PROMPT_MAX_EXAMPLES = 2

# 題目配圖（spec 0025）：邊標籤字串過長視為模型輸出不合格。
FIGURE_EDGE_LABEL_MAX_CHARS = 24
FIGURE_ANSWER_TOLERANCE = 1e-6
# 圖上已知數字邊標籤的座標比例尺允許的相對誤差（spec 0027）。
FIGURE_SCALE_TOLERANCE = 0.05
# 長方形外框頂點數與比例檢查所需的最少已知數字標籤數。
FIGURE_RECTANGLE_POINT_COUNT = 4
FIGURE_MIN_NUMERIC_LABELS = 2

# 家長報告（spec 0024）。重寫一次很正常，合計到門檻才算「需要多一點練習」。
NEEDS_PRACTICE_REDO_THRESHOLD = 2
# 下一步「補一組」只挑這麼多天沒碰的題型，剛練過的不必催。
NEXT_STEP_IDLE_DAYS = 2
MAX_NEXT_STEP_CANDIDATES = 3
MAX_UNTOUCHED_PATTERNS_SHOWN = 3
REPORT_SUMMARY_MIN_SENTENCES = 3
REPORT_SUMMARY_MAX_SENTENCES = 5
MAX_REPORT_LIST_ITEMS = 5

# 朗讀（TTS）：Docker 的語音服務只綁 127.0.0.1，瀏覽器連不到，一律由後端代理。
# TTS_BASE_URL 沒設時，前端隱藏所有朗讀按鈕，主流程不受影響。
TTS_BASE_URL = os.environ.get("TTS_BASE_URL", "").strip().rstrip("/")
TTS_VOICE = os.environ.get("TTS_VOICE", "zf_xiaoxiao").strip() or "zf_xiaoxiao"
TTS_MODEL = "kokoro"
TTS_TIMEOUT_SECONDS = 30
TTS_HEALTH_TIMEOUT_SECONDS = 3
TTS_HEALTH_CACHE_SECONDS = 60
TTS_CACHE_LIMIT = 200
SPEECH_MAX_CHARS = 2000
