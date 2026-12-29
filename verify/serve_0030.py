"""用假資料起一個暫存伺服器，供解題步驟多位數指數（spec 0030）的人工驗證。

題庫、練習組與假 solver 都刻意帶未加大括號的多位數指數（`2^100`、`10^15`、`10^-15`），
打開瀏覽器就能看到修正後排成 2¹⁰⁰，而不是 2¹00。

啟動：`uv run python verify/serve_0030.py`
瀏覽器：`http://<區網 IP>:8132/`（刻意綁 0.0.0.0，供遠端／平板驗證）
"""

import os
import sys
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["LLM_BASE_URL"] = ""
os.environ["LLM_MODEL"] = ""

from app import config  # noqa: E402

RUN_DIR = Path(__file__).resolve().parent.parent / "verify-run-0030"
RUN_DIR.mkdir(exist_ok=True)
config.DB_PATH = RUN_DIR / "spec0030.db"
config.DB_PATH.unlink(missing_ok=True)
config.IMAGE_DIR = RUN_DIR / "images"
config.IMAGE_DIR.mkdir(exist_ok=True)

import uvicorn  # noqa: E402

from app import db  # noqa: E402
from app.agent.service import FakeSolver  # noqa: E402
from app.deps import get_solver  # noqa: E402
from app.main import app  # noqa: E402
from app.schema import (  # noqa: E402
    PatternGuide,
    PracticeItem,
    Question,
    Solution,
    Step,
    Thinking,
)

SEED_GUIDE = PatternGuide(
    recognize="底數相同的次方相乘、相除或再乘方。",
    moves=["看底數是否相同", "套用指數律", "只化簡不展開"],
    tool="指數律",
    pitfalls=["把 2^100 寫成 2 的 1 次方接 00", "指數相除時相減方向弄反"],
    check="把指數算回去，確認底數沒變。",
)

SEED_THINKING = Thinking(
    key_move="同底數相除，指數相減；結果不必展開。",
    questions=[
        Question(ask="2^100 的底數是什麼？", answer="2。"),
        Question(ask="同底數相除時，指數要怎麼處理？", answer="相減。"),
        Question(ask="10^15 ÷ 10^30 的答案會是正指數還是負指數？", answer="負指數 −15。"),
    ],
)

SEED_STEP_ONE = [
    (1, "同底數相除，指數相減。", "2^100 \\div 2^40", "底數相同時，相除就是指數相減。"),
    (2, "把指數相減：100 − 40 = 60。", "2^{100-40} = 2^60", "相減的結果直接當新指數。"),
    (3, "所以答案是 2 的 60 次方。", "2^60", "不必展開，指數律只化簡。"),
]

SEED_STEP_TWO = [
    (1, "底數相同，相除就是指數相減。", "10^15 \\div 10^30", "同底數相除，指數相減。"),
    (2, "15 − 30 = −15，得到負指數。", "10^{15-30} = 10^-15", "小減大，指數變負的。"),
    (3, "負指數表示倒數，不必再展開。", "10^{-15}", "答案保留指數形式即可。"),
]

SEED_STEP_THREE = [
    (1, "先算 2 的平方。", "2^2 \\times 3", "個位數指數不加大括號也排得對。"),
    (2, "4 × 3 = 12。", "4 \\times 3 = 12", "先乘方再乘。"),
]


class ExponentFakeSolver(FakeSolver):
    """解題、類題與類題解題流程都回未加大括號的多位數指數。"""

    async def solve(
        self, image: bytes, mime_type: str, known: Sequence[tuple[str, Sequence[str]]]
    ) -> Solution:
        """回傳一題帶 `2^100`、`10^15` 的指數律例題，驗證拍題後的步驟畫面。"""
        del image, mime_type, known
        return Solution.model_validate(
            {
                "problem_text": "化簡 2^100 ÷ 2^40 的值",
                "final_answer": "2^{60}",
                "category_name": "指數律",
                "pattern_name": "同底數冪的化簡",
                "key_move": "同底數相除，指數相減：100-40=60，所以是 2^60。",
                "pattern_guide": SEED_GUIDE.model_dump(),
                "questions": [question.model_dump() for question in SEED_THINKING.questions],
                "steps": [
                    {
                        "no": 1,
                        "say": "同底數相除，指數相減。",
                        "why": "底數相同時，相除就是指數相減。",
                        "math": "2^100 \\div 2^40",
                    },
                    {
                        "no": 2,
                        "say": "把指數相減：100 − 40 = 60。",
                        "why": "相減的結果直接當新指數。",
                        "math": "2^{100-40} = 2^60",
                    },
                    {
                        "no": 3,
                        "say": "因為指數很大，不必展開。",
                        "why": "指數律只化簡不展開。",
                        "math": "2^100 = 10^15 \\times 10^-15",
                    },
                ],
            }
        )

    async def generate_practice(
        self,
        pattern_name: str,
        count: int,
        guide: PatternGuide | None = None,
        examples: Sequence[tuple[str, str]] = (),
    ) -> list[PracticeItem]:
        """回傳固定樣板的類題，題目與答案都帶未加大括號的多位數指數。"""
        del pattern_name, guide, examples
        templates = [
            PracticeItem(
                no=1,
                problem_text="化簡 2^100 ÷ 2^40",
                tip="同底數相除，指數相減。",
                answer="2^{60}",
            ),
            PracticeItem(
                no=2,
                problem_text="化簡 10^15 ÷ 10^30",
                tip="小減大，指數變負的。",
                answer="10^{-15}",
            ),
            PracticeItem(
                no=3,
                problem_text="化簡 2^2 × 3",
                tip="先乘方再乘。",
                answer="12",
            ),
        ]
        return [
            template.model_copy(update={"no": no})
            for no, template in enumerate(
                (templates[index % len(templates)] for index in range(count)), start=1
            )
        ]

    async def solve_practice(self, problem_text: str, answer: str | None) -> list[Step]:
        """回傳固定的指數律解題步驟，帶未加大括號的 `2^100`、`10^15`。"""
        del problem_text, answer
        return [
            Step(
                no=1,
                say="同底數相除，指數相減。",
                why="底數相同時，相除就是指數相減。",
                math="2^100 \\div 2^40",
            ),
            Step(
                no=2,
                say="把指數相減：100 − 40 = 60。",
                why="相減的結果直接當新指數。",
                math="2^{100-40} = 2^60",
            ),
            Step(
                no=3,
                say="負指數表示倒數，不必再展開。",
                why="指數律只化簡不展開。",
                math="10^15 \\times 10^-15 = 1",
            ),
        ]


app.dependency_overrides[get_solver] = ExponentFakeSolver

_conn = db.connect()
db.init_db(_conn)
_category_id = db.upsert_category(_conn, "指數律")
_pattern_id = db.upsert_pattern(_conn, _category_id, "同底數冪的化簡")
db.set_pattern_guide(_conn, _pattern_id, SEED_GUIDE.model_dump_json())
db.create_problem(
    _conn,
    image_path="",
    problem_text="計算 2^100 ÷ 2^40 的值",
    answer="2^{60}",
    category_id=_category_id,
    pattern_id=_pattern_id,
    thinking_json=SEED_THINKING.model_dump_json(),
    steps=SEED_STEP_ONE,
)
db.create_problem(
    _conn,
    image_path="",
    problem_text="化簡 10^15 ÷ 10^30",
    answer="10^{-15}",
    category_id=_category_id,
    pattern_id=_pattern_id,
    thinking_json=SEED_THINKING.model_dump_json(),
    steps=SEED_STEP_TWO,
)
db.create_problem(
    _conn,
    image_path="",
    problem_text="化簡 2^2 × 3",
    answer="12",
    category_id=_category_id,
    pattern_id=_pattern_id,
    thinking_json=SEED_THINKING.model_dump_json(),
    steps=SEED_STEP_THREE,
)
db.create_practice_set(
    _conn,
    pattern_id=_pattern_id,
    category_id=_category_id,
    items=[
        (1, "化簡 2^100 ÷ 2^40", "同底數相除，指數相減。", "2^{60}"),
        (2, "化簡 10^15 ÷ 10^30", "小減大，指數變負的。", "10^{-15}"),
        (3, "化簡 2^2 × 3", "先乘方再乘。", "12"),
    ],
)
_conn.close()

uvicorn.run(app, host="0.0.0.0", port=8132, log_level="warning")
