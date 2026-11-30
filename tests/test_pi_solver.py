"""PiSolver 的驗證與重試測試：用假的 runner 餵字串，不呼叫真的模型。"""

import base64
import json

import pytest

from app.agent import prompts
from app.agent.errors import MissingApiKeyError
from app.agent.pi_client import ImagePart
from app.agent.service import PiSolver, SolverError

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
    assert "\\dfrac" in prompts.SOLVE_PROMPT
    assert "3\\dfrac{15}{28}" in prompts.SOLVE_PROMPT
    assert "\\dfrac{}{}" in prompts.practice_solution_prompt("x", None)


async def test_solve_returns_validated_solution():
    solution = await PiSolver(FakeRunner(json.dumps(SOLUTION))).solve(b"\x89PNG", "image/png")

    assert solution.final_answer == "12"
    assert solution.category_name == "因數與倍數"
    assert solution.pattern_name == "最大公因數"
    assert [step.no for step in solution.steps] == [1, 2]
    assert solution.pattern_guide is not None


async def test_solve_accepts_json_inside_code_fence():
    fenced = "```json\n" + json.dumps(SOLUTION) + "\n```"

    solution = await PiSolver(FakeRunner(fenced)).solve(b"\x89PNG", "image/png")

    assert solution.pattern_name == "最大公因數"


async def test_solve_sends_the_image_as_base64():
    runner = FakeRunner(json.dumps(SOLUTION))
    await PiSolver(runner).solve(b"abc", "image/jpeg")

    _, images = runner.calls[0]
    assert images[0].data == base64.b64encode(b"abc").decode("ascii")
    assert images[0].mime_type == "image/jpeg"


async def test_solve_retries_once_with_the_error_appended():
    runner = FakeRunner("這不是 JSON", json.dumps(SOLUTION))

    solution = await PiSolver(runner).solve(b"abc", "image/png")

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

    await PiSolver(runner).solve(b"abc", "image/png")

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

    await PiSolver(runner).solve(b"abc", "image/png")

    assert "why" in runner.calls[1][0]


async def test_solve_drops_a_broken_pattern_guide_but_keeps_the_solution():
    broken = {**SOLUTION, "pattern_guide": {"recognize": "", "moves": [], "tool": ""}}

    solution = await PiSolver(FakeRunner(json.dumps(broken))).solve(b"abc", "image/png")

    assert solution.final_answer == "12"
    assert solution.pattern_guide is None


async def test_solve_gives_up_after_two_bad_replies():
    runner = FakeRunner("壞掉", "還是壞掉")

    with pytest.raises(SolverError):
        await PiSolver(runner).solve(b"abc", "image/png")

    assert len(runner.calls) == 2


async def test_generate_practice_returns_requested_items():
    items = await PiSolver(FakeRunner(json.dumps(PRACTICE))).generate_practice("最大公因數", 2)

    assert [item.no for item in items] == [1, 2]


async def test_generate_practice_retries_when_count_is_wrong():
    too_few = {"items": PRACTICE["items"][:1]}
    runner = FakeRunner(json.dumps(too_few), json.dumps(PRACTICE))

    items = await PiSolver(runner).generate_practice("最大公因數", 2)

    assert len(items) == 2
    assert "要求 2 題" in runner.calls[1][0]


async def test_generate_practice_gives_up_after_two_bad_replies():
    runner = FakeRunner(json.dumps({"items": []}), json.dumps({"items": []}))

    with pytest.raises(SolverError):
        await PiSolver(runner).generate_practice("最大公因數", 2)


async def test_solve_practice_returns_validated_steps():
    steps = await PiSolver(FakeRunner(json.dumps(PRACTICE_SOLUTION))).solve_practice(
        "求 24 與 36 的最大公因數", "12"
    )

    assert [step.no for step in steps] == [1, 2]
    assert all(step.why for step in steps)


async def test_solve_practice_gives_the_known_answer_to_the_model():
    runner = FakeRunner(json.dumps(PRACTICE_SOLUTION))

    await PiSolver(runner).solve_practice("求 24 與 36 的最大公因數", "12")

    assert "答案：12" in runner.calls[0][0]


async def test_solve_practice_omits_the_answer_when_it_is_missing():
    runner = FakeRunner(json.dumps(PRACTICE_SOLUTION))

    await PiSolver(runner).solve_practice("求 24 與 36 的最大公因數", None)

    assert "答案：" not in runner.calls[0][0]


async def test_solve_practice_retries_once_then_gives_up():
    runner = FakeRunner("壞掉", "還是壞掉")

    with pytest.raises(SolverError):
        await PiSolver(runner).solve_practice("求 24 與 36 的最大公因數", "12")

    assert len(runner.calls) == 2
    assert "上一次的回覆不能用" in runner.calls[1][0]


async def test_generate_pattern_guide_returns_validated_guide():
    runner = FakeRunner(json.dumps(PATTERN_GUIDE))

    guide = await PiSolver(runner).generate_pattern_guide("因數與倍數", "最大公因數", "求 36 與 48")

    assert len(guide.moves) == 3
    assert "因數與倍數" in runner.calls[0][0]
    assert "最大公因數" in runner.calls[0][0]
    assert "求 36 與 48" in runner.calls[0][0]


async def test_generate_pattern_guide_retries_once():
    runner = FakeRunner("壞掉", json.dumps(PATTERN_GUIDE))

    guide = await PiSolver(runner).generate_pattern_guide("因數與倍數", "最大公因數", "")

    assert guide.recognize.startswith("題目要求")
    assert len(runner.calls) == 2
    assert "上一次的回覆不能用" in runner.calls[1][0]


async def test_generate_pattern_guide_gives_up_after_two_bad_replies():
    runner = FakeRunner("壞掉", "還是壞掉")

    with pytest.raises(SolverError):
        await PiSolver(runner).generate_pattern_guide("因數與倍數", "", "")

    assert len(runner.calls) == 2


async def test_default_runner_refuses_without_api_key(monkeypatch):
    monkeypatch.delenv("GLM_API_KEY", raising=False)

    with pytest.raises(MissingApiKeyError):
        await PiSolver().solve(b"abc", "image/png")
