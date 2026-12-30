# ruff: noqa
"""用假 solver 起一個暫存伺服器並放入示範驗收紀錄，供題型地圖的瀏覽器驗證。"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["LLM_BASE_URL"] = ""
os.environ["LLM_MODEL"] = ""

from app import config

RUN_DIR = Path(__file__).resolve().parent.parent / "verify-run-0034"
RUN_DIR.mkdir(exist_ok=True)
config.DB_PATH = RUN_DIR / "spec0034.db"
config.DB_PATH.unlink(missing_ok=True)
config.IMAGE_DIR = RUN_DIR / "images"

import uvicorn

from app import db
from app.agent.service import FakeSolver
from app.deps import get_solver
from app.main import app

OLD = "2026-12-01T02:00:00+00:00"

# 大分類、題型、題庫裡有沒有題目、已驗收的練習組數
PATTERNS = [
    ("指數", "同底數相乘", True, 7),
    ("指數", "負指數", True, 0),
    ("指數", "指數比大小", True, 0),
    ("幾何", "長方形內的斜三角形（割補法）", True, 2),
    ("幾何", "題目刪光的題型", False, 3),
    ("幾何", "沒題目也沒驗收", False, 0),
]


def seed() -> None:
    conn = db.connect()
    db.init_db(conn)
    ids = {}

    def add_set(pattern_ids, accepted_at, created_at):
        set_id = conn.execute(
            "INSERT INTO practice_set (created_at) VALUES (?)", (created_at,)
        ).lastrowid
        for no, pattern_id in enumerate(pattern_ids, start=1):
            conn.execute(
                "INSERT INTO practice_item"
                " (practice_set_id, item_no, problem_text, answer, accepted_at, pattern_id)"
                " VALUES (?, ?, ?, '1', ?, ?)",
                (set_id, no, f"示範類題 {no}", accepted_at, pattern_id),
            )

    for category, name, has_problem, accepted_sets in PATTERNS:
        category_id = db.upsert_category(conn, category)
        ids[name] = conn.execute(
            "INSERT INTO pattern (category_id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (category_id, name, OLD, OLD),
        ).lastrowid
        if has_problem:
            conn.execute(
                "INSERT INTO problem (image_path, problem_text, answer, type_id, pattern_id, created_at)"
                " VALUES ('', ?, '1', ?, ?, ?)",
                (f"{name}的題目", category_id, ids[name], OLD),
            )
        for _ in range(accepted_sets):
            add_set([ids[name]], OLD, OLD)
    # 流程腳本用：七組還沒驗收的負指數，最新的在練習紀錄最上面。
    for day in range(1, 8):
        add_set([ids["負指數"]] * 2, None, f"2026-12-1{day}T02:00:00+00:00")
    conn.commit()
    conn.close()


seed()
app.dependency_overrides[get_solver] = FakeSolver

uvicorn.run(app, host="127.0.0.1", port=8137, log_level="warning")
