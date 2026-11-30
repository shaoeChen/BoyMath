"""執行時設定：路徑與常數。

所有模組層級的常數集中在這裡，其他模組不得自己定義路徑或上限值。
"""

from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"

DATA_DIR = BASE_DIR / "data"
IMAGE_DIR = DATA_DIR / "images"
LOG_DIR = DATA_DIR / "logs"
DB_PATH = DATA_DIR / "boymath.db"

STATIC_DIR = Path(__file__).resolve().parent / "static"

MODEL_PROVIDER = "zai"
MODEL_ID = "glm-5.3-flash"

PI_BIN = "pi"
PI_RPC_ARGS = (
    "--mode",
    "rpc",
    "--no-session",
    "--no-tools",
    "--no-context-files",
    "--no-extensions",
    "--no-skills",
    "--offline",
)
PI_TIMEOUT_SECONDS = 120
PROBE_TIMEOUT_SECONDS = 5

MAX_IMAGE_BYTES = 8 * 1024 * 1024
IMAGE_SUFFIX = ".png"

DEFAULT_PRACTICE_COUNT = 5
MAX_PRACTICE_COUNT = 10

# 金鑰只放本機 .env；載入成環境變數後，Pi 子行程也讀得到同一份。
load_dotenv(ENV_FILE)
