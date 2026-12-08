"""用真實 DB 的複本起伺服器，供 spec 0014 的瀏覽器驗證；不污染 data/boymath.db。"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402

RUN_DIR = Path(__file__).resolve().parent.parent.parent / "verify-run-0014"
RUN_DIR.mkdir(exist_ok=True)
DB_COPY = RUN_DIR / "spec0014-merged.db"
if not DB_COPY.exists():
    shutil.copy2(config.DB_PATH, DB_COPY)
config.DB_PATH = DB_COPY
config.IMAGE_DIR = ROOT / "data" / "images"

from app.agent.service import FakeSolver  # noqa: E402
from app.deps import get_solver  # noqa: E402
from app.main import app  # noqa: E402

app.dependency_overrides[get_solver] = FakeSolver

import uvicorn  # noqa: E402

uvicorn.run(app, host="127.0.0.1", port=8011, log_level="warning")
