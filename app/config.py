"""執行時設定：路徑與常數。

所有模組層級的常數集中在這裡，其他模組不得自己定義路徑或上限值。
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"

# 金鑰與服務地址只放本機 .env；載入成環境變數後，Pi 子行程也讀得到同一份。
load_dotenv(ENV_FILE)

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
LLM_TIMEOUT_SECONDS = 120
LLM_ERROR_DETAIL_CHARS = 200
# 同一時間最多幾支模型呼叫；api.z.ai 同時收到多支請求會回 429（ADR 0015）。
LLM_MAX_CONCURRENT_CALLS = 1

MAX_IMAGE_BYTES = 8 * 1024 * 1024
IMAGE_SUFFIX = ".png"

# 匯入的題目沒有照片，用空字串當哨兵值；匯出成分享包時也不帶照片。
NO_IMAGE = ""
BUNDLE_FORMAT = "boymath-bundle"
BUNDLE_FORMAT_VERSION = 1
MAX_BUNDLE_BYTES = 8 * 1024 * 1024

DEFAULT_PRACTICE_COUNT = 5
MAX_PRACTICE_COUNT = 20
PRACTICE_GENERATION_ATTEMPTS = 2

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
