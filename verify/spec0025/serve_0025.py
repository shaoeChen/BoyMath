"""用空題庫起一個暫存伺服器，供幾何配圖（spec 0025）的瀏覽器驗證。"""

import os
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["LLM_BASE_URL"] = ""
os.environ["LLM_MODEL"] = ""

from app import config  # noqa: E402

RUN_DIR = Path(__file__).resolve().parent.parent / "verify-run-0025"
RUN_DIR.mkdir(exist_ok=True)
config.DB_PATH = RUN_DIR / "spec0025.db"
config.DB_PATH.unlink(missing_ok=True)
config.IMAGE_DIR = RUN_DIR / "images"
shutil.rmtree(config.IMAGE_DIR, ignore_errors=True)

import uvicorn  # noqa: E402

from app.agent.service import FakeSolver  # noqa: E402
from app.deps import get_solver  # noqa: E402
from app.main import app  # noqa: E402
from app.schema import Figure, PatternGuide, PracticeItem  # noqa: E402

LADDER = {
    "points": [
        {"id": "A", "x": 0, "y": 0},
        {"id": "B", "x": 3, "y": 0},
        {"id": "C", "x": 3, "y": 5},
        {"id": "D", "x": 5, "y": 5},
        {"id": "E", "x": 5, "y": 8},
        {"id": "F", "x": 0, "y": 8},
    ],
    "polygons": [{"points": ["A", "B", "C", "D", "E", "F"], "style": "outline"}],
    "edge_labels": [
        {"from": "A", "to": "B", "text": "3"},
        {"from": "B", "to": "C", "text": "x+3"},
        {"from": "C", "to": "D", "text": "3x-5"},
        {"from": "A", "to": "F", "text": "5"},
    ],
}

SHADED = {
    "points": [
        {"id": "A", "x": 0, "y": 0},
        {"id": "B", "x": 12, "y": 0},
        {"id": "C", "x": 12, "y": 6},
        {"id": "D", "x": 0, "y": 6},
        {"id": "E", "x": 12, "y": 2},
        {"id": "F", "x": 5, "y": 6},
    ],
    "polygons": [
        {"points": ["A", "B", "C", "D"], "style": "outline"},
        {"points": ["D", "E", "F"], "style": "hatch"},
    ],
    "edge_labels": [
        {"from": "A", "to": "B", "text": "12"},
        {"from": "B", "to": "C", "text": "6"},
        {"from": "D", "to": "F", "text": "5"},
        {"from": "B", "to": "E", "text": "x"},
    ],
}


class FigureFakeSolver(FakeSolver):
    """每組 3 題：L 形階梯、斜線陰影長方形、純文字題。"""

    roll = 0

    async def generate_practice(
        self,
        pattern_name: str,
        count: int,
        guide: PatternGuide | None = None,
        examples: Sequence[tuple[str, str]] = (),
    ) -> list[PracticeItem]:
        """依呼叫次數循環出三種樣板（每組一題）：L 形、陰影長方形、純文字。"""
        del pattern_name, guide, examples
        templates = [
            PracticeItem(
                no=1,
                problem_text="如圖，L 形階梯 ABCDEF 的邊長如標示，求周長。",
                tip="把外框每條邊加起來",
                answer="4x+14",
                figure=Figure.model_validate(LADDER),
            ),
            PracticeItem(
                no=2,
                problem_text="如圖，長方形 ABCD 中三角形 DEF 是陰影區域，求陰影面積。",
                tip="三角形面積是底乘高除以二",
                answer="10",
                figure=Figure.model_validate(SHADED),
            ),
            PracticeItem(
                no=3,
                problem_text="求 18 與 30 的最大公因數。",
                tip="找共同質因數",
                answer="6",
            ),
        ]
        start = FigureFakeSolver.roll
        FigureFakeSolver.roll += count
        return [
            templates[(start + index) % len(templates)].model_copy(update={"no": index + 1})
            for index in range(count)
        ]


app.dependency_overrides[get_solver] = FigureFakeSolver

from app import db  # noqa: E402

_conn = db.connect()
db.init_db(_conn)
_category_id = db.upsert_category(_conn, "幾何")
_pattern_id = db.upsert_pattern(_conn, _category_id, "多邊形周長與面積")
db.create_problem(
    _conn,
    image_path="",
    problem_text="圖形周長",
    answer="12",
    category_id=_category_id,
    pattern_id=_pattern_id,
    steps=[(1, "計算", None, None)],
)
_conn.close()

uvicorn.run(app, host="127.0.0.1", port=8131, log_level="warning")
