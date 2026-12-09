"""用空題庫起一個暫存伺服器，供次方排版（spec 0017）的瀏覽器驗證。"""

import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["LLM_BASE_URL"] = ""
os.environ["LLM_MODEL"] = ""

from app import config  # noqa: E402

RUN_DIR = Path(__file__).resolve().parent.parent / "verify-run-0017"
RUN_DIR.mkdir(exist_ok=True)
config.DB_PATH = RUN_DIR / "spec0017.db"
config.DB_PATH.unlink(missing_ok=True)
config.IMAGE_DIR = RUN_DIR / "images"
shutil.rmtree(config.IMAGE_DIR, ignore_errors=True)

from app.agent.service import FakeSolver  # noqa: E402
from app.deps import get_solver  # noqa: E402
from app.main import app  # noqa: E402

import uvicorn  # noqa: E402

app.dependency_overrides[get_solver] = FakeSolver

uvicorn.run(app, host="127.0.0.1", port=8129, log_level="warning")
