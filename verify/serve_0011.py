"""用假 solver 起一個暫存伺服器，供區網平板流程的瀏覽器驗證。

刻意綁 0.0.0.0：驗證要用 http://<區網 IP> 開啟，才會重現「非安全來源拿不到頁內相機」。
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["LLM_BASE_URL"] = ""
os.environ["LLM_MODEL"] = ""

from app import config  # noqa: E402

RUN_DIR = Path(__file__).resolve().parent.parent / "verify-run-0011"
RUN_DIR.mkdir(exist_ok=True)
config.DB_PATH = RUN_DIR / "spec0011.db"
config.DB_PATH.unlink(missing_ok=True)
config.IMAGE_DIR = RUN_DIR / "images"

from app.agent.service import FakeSolver  # noqa: E402
from app.deps import get_solver  # noqa: E402
from app.main import app  # noqa: E402

import uvicorn  # noqa: E402

app.dependency_overrides[get_solver] = FakeSolver

uvicorn.run(app, host="0.0.0.0", port=8111, log_level="warning")
