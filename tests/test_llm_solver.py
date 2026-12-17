"""LlmSolver 的驗證與重試測試：用假的 runner 餵字串，不呼叫真的模型。"""

import asyncio
import base64
import json

import pytest

from app import config
from app.agent import prompts
from app.agent.errors import LlmNotConfiguredError
from app.agent.llm_client import ImagePart
from app.agent.service import LlmSolver, SolverError
from app.schema import PatternGuide, ReportFacts

PATTERN_GUIDE = {
    "recognize": "題目要求兩個以上整數的共同最大因數。",
    "moves": ["分解", "找共同", "取最小次方"],
    "tool": "質因數分解直式",
    "pitfalls": ["漏掉共同的質因數", "取到次方較大的"],
    "check": "把答案乘回去，兩數都要能整除。",
}

SOLUTION = {
    "problem_text": "求 36 與 48 的最大公因數",
    "final_answer": "12",
    "category_name": "因數與倍數",
    "pattern_name": "最大公因數",
    "key_move": "先分解，再取共同質因數的最小次方。",
    "pattern_guide": PATTERN_GUIDE,
    "questions": [
        {"ask": "最大公因數是什麼？", "answer": "兩數共有的因數中最大的那一個。"},
        {"ask": "要怎麼找共同因數？", "answer": "先把兩數都分解成質因數。"},
        {"ask": "共同質因數要取幾次方？", "answer": "取兩邊次方較小的。"},
    ],
    "steps": [
        {
            "no": 1,
            "say": "先質因數分解",
            "why": "要分解才看得見共同因數",
            "math": "36 = 2^2 \\times 3^2",
        },
        {"no": 2, "say": "取共同質因數", "why": "取最小次方", "math": "12"},
    ],
}

PRACTICE = {
    "items": [
        {"no": 1, "problem_text": "求 24 與 36 的最大公因數", "tip": "先分解", "answer": "12"},
        {"no": 2, "problem_text": "求 18 與 30 的最大公因數", "tip": "找共同因數", "answer": "6"},
    ]
}

PRACTICE_SOLUTION = {
    "steps": [
        {"no": 1, "say": "先質因數分解", "why": "要分解", "math": None},
        {"no": 2, "say": "取共同質因數的最小次方", "why": "取最小", "math": "2^2 \\times 3 = 12"},
    ]
}


class FakeRunner:
    """依序吐出預先準備好的回覆，並記下每次收到的 prompt 與圖片。"""

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[str, tuple[ImagePart, ...]]] = []

    async def __call__(self, message: str, images: tuple[ImagePart, ...]) -> str:
        self.calls.append((message, images))
        return self.replies.pop(0)


def test_prompts_require_dfrac_for_fractions():
    assert "\\dfrac" in prompts.solve_prompt(())
    assert "3\\dfrac{15}{28}" in prompts.solve_prompt(())
    assert "\\dfrac{}{}" in prompts.practice_solution_prompt("x", None)


def test_solve_prompt_includes_known_names():
    text = prompts.solve_prompt([("因數與倍數", ["最大公因數", "最小公倍數"]), ("指數", [])])

    assert "題庫既有的大分類與題型：" in text
    assert "- 因數與倍數：最大公因數、最小公倍數" in text
    assert "- 指數\n" in text
    assert "pattern_name 必須照抄該題型名稱" in text
    assert "不得改寫成近義的新名稱" in text


# 純拍題 prompt 原文（spec 0016；spec 0029 加正體規則）；空清單時必須逐字相同，把輸出契約釘住。
PLAIN_SOLVE_PROMPT = """你是一位補教名師。看照片裡的題目，為一個國中生講解。
你不只給解法，你要把「怎麼想」留下來。

只回傳一個 JSON 物件，不要 markdown 框、不要任何其他文字。格式：
{
  "problem_text": "照片裡的題目",
  "final_answer": "最後答案",
  "category_name": "課本的大分類（一章）",
  "pattern_name": "這個大分類底下的具體題型",
  "key_move": "這題的破題句（一句話）",
  "pattern_guide": {
    "recognize": "看到什麼特徵就知道是這個題型（一句話）",
    "moves": ["動詞1", "動詞2", "動詞3"],
    "tool": "用什麼圖表或工具把關係畫出來（一句話）",
    "pitfalls": ["易錯點1", "易錯點2"],
    "check": "怎麼一眼驗算（一句話）"
  },
  "questions": [
    {"ask": "先問自己的一個問題", "answer": "一兩句話的答案，含關鍵算式"}
  ],
  "steps": [
    {"no": 1, "say": "這一拍的觀念說明", "why": "為什麼要做這一步",
     "math": "這一拍的算式，用 KaTeX；沒有就填 null"}
  ]
}

規則：
- category_name 是課本或講義的大分類，例如「分數四則運算」「因數與倍數」；
  不是這一題的特定技巧。
- pattern_name 是更具體、可重複使用的題型，例如「部分的部分（兩層分率）」
  「最大公因數」；同一個題型可以跨題目重用。
- key_move 用一句話說出這題最關鍵的一步。
- pattern_guide 是 pattern_name 的一般教法，不要提到這一題的具體數字；
  moves 3 到 4 個，每個 2 到 6 個字；pitfalls 2 到 3 個。
- questions 3 到 4 個，每個 ask 都要是一個問題，不是敘述；
  answer 用一兩句話回答，含關鍵算式，不要寫成完整解法；
  最後一個問題要把思路收束到答案。
- steps 2 到 6 拍，no 從 1 開始連續遞增。
- say 用口語講觀念，每拍一句話，讓國中生聽得懂。
- why 用一句話說「為什麼要做這一步」，不要重複 say。
- math 是那一拍的算式，用 KaTeX；沒有算式時填 null。
- math 裡的分數一律用 \\dfrac{}{}，不要用 \\frac；帶分數寫成整數緊接 \\dfrac，
  例如 3\\dfrac{15}{28}，讓整數和分數的界線清楚。
- 題目文字與 say 裡的帶分數寫成「3 又 15/28」，不要只寫「3 15/28」。
- questions 的 answer 與 pattern_guide 的欄位用純文字，不要用 LaTeX。
- JSON 字串裡的反斜線照 JSON 規則寫成兩個，例如 "2^2 \\\\times 3"。
- 算式要跟說明對得上，答案要正確。
- 所有文字一律用台灣正體中文（繁體字），不要用簡體字，題型名稱與大分類名稱也一樣。
- JSON 以外一個字都不多寫。"""


def test_solve_prompt_without_known_names_is_plain():
    assert prompts.solve_prompt(()) == PLAIN_SOLVE_PROMPT


def test_every_prompt_requires_traditional_chinese():
    texts = [
        prompts.solve_prompt(()),
        prompts.solve_prompt([("指數", ["指數律"])]),
        prompts.practice_prompt("最大公因數", 3),
        prompts.pattern_guide_prompt("因數與倍數", "最大公因數", ""),
        prompts.practice_solution_prompt("求 12 與 18 的最大公因數", None),
        prompts.parent_report_prompt("{}"),
    ]

    for text in texts:
        assert prompts.TRADITIONAL_RULE in text


async def test_solve_converts_simplified_reply_to_traditional():
    simplified = {
        **SOLUTION,
        "category_name": "因数与倍数",
        "pattern_name": "由文字条件列方程式求解",
        "key_move": "先找出条件，再列方程式。",
        "pattern_guide": {**PATTERN_GUIDE, "recognize": "题目给了数量关系。"},
        "steps": [{**SOLUTION["steps"][0], "say": "先设未知数"}, SOLUTION["steps"][1]],
    }

    solution = await LlmSolver(FakeRunner(json.dumps(simplified, ensure_ascii=False))).solve(
        b"\x89PNG", "image/png", ()
    )

    assert solution.category_name == "因數與倍數"
    assert solution.pattern_name == "由文字條件列方程式求解"
    assert solution.key_move == "先找出條件，再列方程式。"
    assert solution.pattern_guide is not None
    assert solution.pattern_guide.recognize == "題目給了數量關係。"
    assert solution.steps[0].say == "先設未知數"
    assert solution.problem_text == SOLUTION["problem_text"]


async def test_generate_pattern_guide_converts_simplified_reply():
    simplified = {**PATTERN_GUIDE, "pitfalls": ["漏掉共同的质因数", "取到次方较大的"]}
    runner = FakeRunner(json.dumps(simplified, ensure_ascii=False))

    guide = await LlmSolver(runner).generate_pattern_guide("因數與倍數", "最大公因數", "")

    assert guide.pitfalls == ["漏掉共同的質因數", "取到次方較大的"]


async def test_solve_returns_validated_solution():
    solution = await LlmSolver(FakeRunner(json.dumps(SOLUTION))).solve(b"\x89PNG", "image/png", ())

    assert solution.final_answer == "12"
    assert solution.category_name == "因數與倍數"
    assert solution.pattern_name == "最大公因數"
    assert [step.no for step in solution.steps] == [1, 2]
    assert solution.pattern_guide is not None


async def test_solve_accepts_json_inside_code_fence():
    fenced = "```json\n" + json.dumps(SOLUTION) + "\n```"

    solution = await LlmSolver(FakeRunner(fenced)).solve(b"\x89PNG", "image/png", ())

    assert solution.pattern_name == "最大公因數"


async def test_solve_sends_the_image_as_base64():
    runner = FakeRunner(json.dumps(SOLUTION))
    await LlmSolver(runner).solve(b"abc", "image/jpeg", ())

    _, images = runner.calls[0]
    assert images[0].data == base64.b64encode(b"abc").decode("ascii")
    assert images[0].mime_type == "image/jpeg"


async def test_solve_retries_once_with_the_error_appended():
    runner = FakeRunner("這不是 JSON", json.dumps(SOLUTION))

    solution = await LlmSolver(runner).solve(b"abc", "image/png", ())

    assert solution.final_answer == "12"
    assert len(runner.calls) == 2
    assert "上一次的回覆不能用" in runner.calls[1][0]


async def test_solve_retries_when_step_numbers_are_not_continuous():
    broken = {
        **SOLUTION,
        "steps": [
            {"no": 1, "say": "第一步", "why": "因為", "math": None},
            {"no": 3, "say": "第三步", "why": "因為", "math": None},
        ],
    }
    runner = FakeRunner(json.dumps(broken), json.dumps(SOLUTION))

    await LlmSolver(runner).solve(b"abc", "image/png", ())

    assert "序號" in runner.calls[1][0]


async def test_solve_retries_when_a_step_has_no_why():
    broken = {
        **SOLUTION,
        "steps": [
            {"no": 1, "say": "第一步", "math": None},
            {"no": 2, "say": "第二步", "why": "因為", "math": None},
        ],
    }
    runner = FakeRunner(json.dumps(broken), json.dumps(SOLUTION))

    await LlmSolver(runner).solve(b"abc", "image/png", ())

    assert "why" in runner.calls[1][0]


async def test_solve_drops_a_broken_pattern_guide_but_keeps_the_solution():
    broken = {**SOLUTION, "pattern_guide": {"recognize": "", "moves": [], "tool": ""}}

    solution = await LlmSolver(FakeRunner(json.dumps(broken))).solve(b"abc", "image/png", ())

    assert solution.final_answer == "12"
    assert solution.pattern_guide is None


async def test_solve_gives_up_after_two_bad_replies():
    runner = FakeRunner("壞掉", "還是壞掉")

    with pytest.raises(SolverError):
        await LlmSolver(runner).solve(b"abc", "image/png", ())

    assert len(runner.calls) == 2


async def test_solve_passes_known_names_to_the_runner():
    runner = FakeRunner(json.dumps(SOLUTION))

    await LlmSolver(runner).solve(b"abc", "image/png", [("因數與倍數", ["最大公因數"])])

    message = runner.calls[0][0]
    assert "- 因數與倍數：最大公因數" in message
    assert "照抄" in message


async def test_solve_retry_keeps_known_names():
    runner = FakeRunner("這不是 JSON", json.dumps(SOLUTION))

    await LlmSolver(runner).solve(b"abc", "image/png", [("因數與倍數", ["最大公因數"])])

    assert len(runner.calls) == 2
    assert "- 因數與倍數：最大公因數" in runner.calls[1][0]


async def test_generate_practice_returns_requested_items():
    items = await LlmSolver(FakeRunner(json.dumps(PRACTICE))).generate_practice("最大公因數", 2)

    assert [item.no for item in items] == [1, 2]


async def test_generate_practice_retries_when_count_is_wrong():
    too_few = {"items": PRACTICE["items"][:1]}
    runner = FakeRunner(json.dumps(too_few), json.dumps(PRACTICE))

    items = await LlmSolver(runner).generate_practice("最大公因數", 2)

    assert len(items) == 2
    assert "要求 2 題" in runner.calls[1][0]


async def test_generate_practice_gives_up_after_two_bad_replies():
    runner = FakeRunner(json.dumps({"items": []}), json.dumps({"items": []}))

    with pytest.raises(SolverError):
        await LlmSolver(runner).generate_practice("最大公因數", 2)


async def test_solve_practice_returns_validated_steps():
    steps = await LlmSolver(FakeRunner(json.dumps(PRACTICE_SOLUTION))).solve_practice(
        "求 24 與 36 的最大公因數", "12"
    )

    assert [step.no for step in steps] == [1, 2]
    assert all(step.why for step in steps)


async def test_solve_practice_gives_the_known_answer_to_the_model():
    runner = FakeRunner(json.dumps(PRACTICE_SOLUTION))

    await LlmSolver(runner).solve_practice("求 24 與 36 的最大公因數", "12")

    assert "答案：12" in runner.calls[0][0]


async def test_solve_practice_omits_the_answer_when_it_is_missing():
    runner = FakeRunner(json.dumps(PRACTICE_SOLUTION))

    await LlmSolver(runner).solve_practice("求 24 與 36 的最大公因數", None)

    assert "答案：" not in runner.calls[0][0]


async def test_solve_practice_retries_once_then_gives_up():
    runner = FakeRunner("壞掉", "還是壞掉")

    with pytest.raises(SolverError):
        await LlmSolver(runner).solve_practice("求 24 與 36 的最大公因數", "12")

    assert len(runner.calls) == 2
    assert "上一次的回覆不能用" in runner.calls[1][0]


async def test_generate_pattern_guide_returns_validated_guide():
    runner = FakeRunner(json.dumps(PATTERN_GUIDE))

    guide = await LlmSolver(runner).generate_pattern_guide(
        "因數與倍數", "最大公因數", "求 36 與 48"
    )

    assert len(guide.moves) == 3
    assert "因數與倍數" in runner.calls[0][0]
    assert "最大公因數" in runner.calls[0][0]
    assert "求 36 與 48" in runner.calls[0][0]


async def test_generate_pattern_guide_retries_once():
    runner = FakeRunner("壞掉", json.dumps(PATTERN_GUIDE))

    guide = await LlmSolver(runner).generate_pattern_guide("因數與倍數", "最大公因數", "")

    assert guide.recognize.startswith("題目要求")
    assert len(runner.calls) == 2
    assert "上一次的回覆不能用" in runner.calls[1][0]


async def test_generate_pattern_guide_gives_up_after_two_bad_replies():
    runner = FakeRunner("壞掉", "還是壞掉")

    with pytest.raises(SolverError):
        await LlmSolver(runner).generate_pattern_guide("因數與倍數", "", "")

    assert len(runner.calls) == 2


async def test_default_runner_refuses_without_llm_connection(monkeypatch):
    monkeypatch.setattr(config, "LLM_BASE_URL", "")

    with pytest.raises(LlmNotConfiguredError):
        await LlmSolver().solve(b"abc", "image/png", ())


class ConcurrencyRunner:
    """記錄同時進行中的呼叫數；中途讓出事件迴圈，讓並發有機會發生。"""

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.active = 0
        self.peak = 0
        self.calls = 0

    async def __call__(self, message: str, images: tuple[ImagePart, ...]) -> str:
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            await asyncio.sleep(0.01)
            self.calls += 1
            return self.reply
        finally:
            self.active -= 1


async def test_llm_solver_serializes_concurrent_calls():
    runner = ConcurrencyRunner(json.dumps(PATTERN_GUIDE))
    solver = LlmSolver(runner)

    guides = await asyncio.gather(
        *(solver.generate_pattern_guide("因數與倍數", "最大公因數", "") for _ in range(5))
    )

    assert len(guides) == 5
    assert runner.calls == 5
    assert runner.peak == 1


async def test_llm_solver_concurrency_limit_follows_argument():
    runner = ConcurrencyRunner(json.dumps(PATTERN_GUIDE))
    solver = LlmSolver(runner, max_concurrent_calls=2)

    await asyncio.gather(
        *(solver.generate_pattern_guide("因數與倍數", "最大公因數", "") for _ in range(5))
    )

    assert runner.peak == 2


REPORT_FACTS = {
    "week_start": "2026-12-07",
    "week_end": "2026-12-13",
    "as_of": "2026-12-11",
    "learned_patterns": [{"pattern_name": "指數律", "category_name": "指數", "accepted_count": 2}],
    "needs_practice": [{"pattern_name": "相向而行", "category_name": "相遇問題"}],
    "next_step_candidates": [
        {
            "kind": "practice_more",
            "pattern_name": "相向而行",
            "category_name": "相遇問題",
            "days_since_active": 2,
        }
    ],
}

PARENT_REPORT = {
    "summary": "這週新學會了「指數律」。驗收了兩題。「相向而行」需要再熟悉一下。",
    "learned": ["這週新學會：指數律"],
    "practice_more": ["相向而行需要多一點練習"],
    "next_steps": ["相向而行兩天沒碰，可以補一組"],
}


def _report_facts() -> ReportFacts:
    return ReportFacts.model_validate(REPORT_FACTS)


async def test_generate_parent_report_returns_validated_report():
    runner = FakeRunner(json.dumps(PARENT_REPORT, ensure_ascii=False))

    result = await LlmSolver(runner).generate_parent_report(_report_facts())

    assert result.summary == PARENT_REPORT["summary"]
    assert "指數律" in runner.calls[0][0]


async def test_parent_report_retries_once_with_error_then_fails():
    bad = json.dumps({**PARENT_REPORT, "summary": "這週成績很好。很棒。繼續。"}, ensure_ascii=False)
    runner = FakeRunner(bad, bad)

    with pytest.raises(SolverError):
        await LlmSolver(runner).generate_parent_report(_report_facts())

    assert len(runner.calls) == 2
    assert "成績" in runner.calls[1][0].split("上一次的回覆不能用：")[1]


async def test_parent_report_retry_can_succeed():
    bad = json.dumps({**PARENT_REPORT, "summary": "一句。"}, ensure_ascii=False)
    runner = FakeRunner(bad, json.dumps(PARENT_REPORT, ensure_ascii=False))

    result = await LlmSolver(runner).generate_parent_report(_report_facts())

    assert result.next_steps == PARENT_REPORT["next_steps"]
    assert len(runner.calls) == 2


def test_parent_report_prompt_contains_tone_rules():
    prompt = prompts.parent_report_prompt("{}")

    for phrase in ("只能使用提供的資料", "不要用分數", "不要比較", "不要推測原因", "不要指責"):
        assert phrase in prompt
    for part in ("learned", "practice_more", "next_steps", "3 到 5 句"):
        assert part in prompt


async def test_parent_report_goes_through_shared_semaphore():
    runner = ConcurrencyRunner(json.dumps(PARENT_REPORT, ensure_ascii=False))
    solver = LlmSolver(runner)

    await asyncio.gather(*(solver.generate_parent_report(_report_facts()) for _ in range(4)))

    assert runner.calls == 4
    assert runner.peak == 1


GEOMETRY_PRACTICE = {
    "items": [
        {
            "no": 1,
            "problem_text": "如圖，長方形 ABCD 的邊長如標示，求長方形 ABCD 的面積。",
            "tip": "長方形面積是長乘寬",
            "answer": "12",
            "figure": {
                "points": [
                    {"id": "A", "x": 0, "y": 0},
                    {"id": "B", "x": 3, "y": 0},
                    {"id": "C", "x": 3, "y": 4},
                    {"id": "D", "x": 0, "y": 4},
                ],
                "polygons": [{"points": ["A", "B", "C", "D"], "style": "outline"}],
                "edge_labels": [
                    {"from": "A", "to": "B", "text": "3"},
                    {"from": "B", "to": "C", "text": "4"},
                ],
            },
        }
    ]
}

WRONG_AREA_PRACTICE = {"items": [dict(GEOMETRY_PRACTICE["items"][0], answer="10")]}

SCALE_WRONG_PRACTICE = {
    "items": [
        {
            "no": 1,
            "problem_text": (
                "如圖，ABCD 是長方形，AB = x + 7，BC = 10。E 在 AB 上，且 AE = 4；"
                "F 在 BC 上，且 BF = 3。求三角形 DEF 的面積是多少平方單位？（以含 x 的式子表示）"
            ),
            "tip": "用長方形面積扣掉三個三角形",
            "answer": "5x+21 平方單位",
            "figure": {
                "points": [
                    {"id": "A", "x": 0, "y": 0},
                    {"id": "B", "x": 12, "y": 0},
                    {"id": "C", "x": 12, "y": 10},
                    {"id": "D", "x": 0, "y": 10},
                    {"id": "E", "x": 5, "y": 0},
                    {"id": "F", "x": 12, "y": 3},
                ],
                "polygons": [
                    {"points": ["A", "B", "C", "D"], "style": "outline"},
                    {"points": ["D", "E", "F"], "style": "hatch"},
                ],
                "edge_labels": [
                    {"from": "A", "to": "E", "text": "4"},
                    {"from": "A", "to": "B", "text": "x+7"},
                    {"from": "B", "to": "F", "text": "3"},
                    {"from": "B", "to": "C", "text": "10"},
                    {"from": "A", "to": "D", "text": "10"},
                ],
            },
        }
    ]
}

SCALE_FIXED_PRACTICE = {
    "items": [
        {
            **SCALE_WRONG_PRACTICE["items"][0],
            "figure": {
                **SCALE_WRONG_PRACTICE["items"][0]["figure"],
                "points": [
                    {"id": "A", "x": 0, "y": 0},
                    {"id": "B", "x": 10, "y": 0},
                    {"id": "C", "x": 10, "y": 10},
                    {"id": "D", "x": 0, "y": 10},
                    {"id": "E", "x": 4, "y": 0},
                    {"id": "F", "x": 10, "y": 3},
                ],
            },
        }
    ]
}


async def test_practice_retries_when_answer_disagrees_with_figure():
    runner = FakeRunner(
        json.dumps(WRONG_AREA_PRACTICE),
        json.dumps(GEOMETRY_PRACTICE),
    )

    items = await LlmSolver(runner).generate_practice("長方形面積", 1)

    assert items[0].answer == "12"
    assert items[0].figure is not None
    assert "第 1 題無法驗證" not in runner.calls[1][0]
    assert "不一致" in runner.calls[1][0]
    assert len(runner.calls) == 2


async def test_practice_retries_when_figure_scale_disagrees_with_numeric_labels():
    runner = FakeRunner(
        json.dumps(SCALE_WRONG_PRACTICE, ensure_ascii=False),
        json.dumps(SCALE_FIXED_PRACTICE, ensure_ascii=False),
    )

    items = await LlmSolver(runner).generate_practice("長方形內的斜三角形", 1)

    assert items[0].answer == "5x+21 平方單位"
    assert "A→E=4" in runner.calls[1][0]
    assert "比例" in runner.calls[1][0]
    assert len(runner.calls) == 2


async def test_practice_rejects_figure_mismatch_twice():
    runner = FakeRunner(
        json.dumps(WRONG_AREA_PRACTICE),
        json.dumps(WRONG_AREA_PRACTICE),
    )

    with pytest.raises(SolverError):
        await LlmSolver(runner).generate_practice("長方形面積", 1)


async def test_practice_accepts_items_without_figure_unchanged():
    items = await LlmSolver(FakeRunner(json.dumps(PRACTICE))).generate_practice("最大公因數", 2)

    assert [item.figure for item in items] == [None, None]


def test_practice_prompt_contains_figure_rules():
    text = prompts.practice_prompt("最大公因數", 2)

    assert "figure" in text
    assert "edge_labels" in text
    assert "outline" in text and "hatch" in text
    assert "不要輸出 SVG" in text
    assert "同一個比例尺" in text
    assert "長方形對邊" in text


def test_practice_prompt_includes_examples_and_keeps_unknown_structure():
    guide = PatternGuide.model_validate(PATTERN_GUIDE)
    examples = [
        (
            "如圖，ABCD 是長方形，試根據圖中所給的數據資料，計算三角形 DEF 的面積為多少"
            "平方單位？（以含 x 的式子表示）",
            "6x+21 平方單位",
        )
    ]

    text = prompts.practice_prompt(
        "長方形內的斜三角形（割補法）", 2, guide=guide, examples=examples
    )

    assert "這個題型的原始範例題目（1 題）" in text
    assert "以含 x 的式子表示" in text
    assert "6x+21 平方單位" in text
    assert "類題必須沿用上面原始範例題目的題型結構、問法與答案形式" in text
    assert "類題也必須有未知數 x，答案也要是含 x 的式子" in text
    assert "這個題型的題型卡" in text
    assert PATTERN_GUIDE["recognize"] in text
    assert "figure" in text


def test_practice_prompt_without_examples_falls_back_to_name_and_guide():
    guide = PatternGuide.model_validate(PATTERN_GUIDE)
    text = prompts.practice_prompt("最大公因數", 2, guide=guide)

    assert "最大公因數" in text
    assert "這個題型的原始範例題目" not in text
    assert "類題必須沿用上面原始範例題目" not in text
    assert "這個題型的題型卡" in text
    plain = prompts.practice_prompt("最大公因數", 2)
    assert "原始範例題目" not in plain
    assert "題型卡" not in plain
    assert "figure" in plain


async def test_generate_practice_passes_guide_and_examples_to_runner():
    runner = FakeRunner(json.dumps(PRACTICE))
    guide = PatternGuide.model_validate(PATTERN_GUIDE)
    examples = [("求 36 與 48 的最大公因數", "12")]

    await LlmSolver(runner).generate_practice("最大公因數", 2, guide=guide, examples=examples)

    assert "求 36 與 48 的最大公因數" in runner.calls[0][0]
    assert PATTERN_GUIDE["recognize"] in runner.calls[0][0]
    assert "類題必須沿用" in runner.calls[0][0]
