"""輸出契約與解題服務的測試。"""

import pytest
from pydantic import ValidationError

from app.agent.service import FakeSolver
from app.schema import (
    Figure,
    PatternGuide,
    PracticeItem,
    PracticeRequest,
    PracticeSet,
    PracticeSolution,
    ProblemDetail,
    Solution,
    normalize_math,
    parse_pattern_guide,
)


def _questions():
    return [
        {"ask": "全體是誰？", "answer": "農場。"},
        {"ask": "菜園是多少？", "answer": "2/3。"},
        {"ask": "西區的果樹是多少？", "answer": "1/9。"},
    ]


def _steps():
    return [
        {"no": 1, "say": "先定全體", "why": "沒有共同的 1 不能加減", "math": None},
        {"no": 2, "say": "再算西區的果樹", "why": "先問占誰的", "math": "1/3 \\times 1/3 = 1/9"},
    ]


def _solution(**overrides):
    data = {
        "problem_text": "求 36 與 48 的最大公因數",
        "final_answer": "12",
        "category_name": "因數與倍數",
        "pattern_name": "最大公因數",
        "key_move": "先分解，再取共同質因數的最小次方。",
        "questions": _questions(),
        "steps": _steps(),
    }
    data.update(overrides)
    return data


def test_normalize_math_turns_frac_into_dfrac():
    assert normalize_math("\\frac{1}{2}") == "\\dfrac{1}{2}"
    assert normalize_math("\\dfrac{1}{2}") == "\\dfrac{1}{2}"
    assert normalize_math(None) is None


def test_step_math_uses_dfrac():
    solution = Solution.model_validate(
        _solution(
            steps=[
                {
                    "no": 1,
                    "say": "先看這塊",
                    "why": "要看清楚",
                    "math": "3\\frac{15}{28}=\\frac{99}{28}",
                }
            ]
        )
    )

    assert solution.steps[0].math == "3\\dfrac{15}{28}=\\dfrac{99}{28}"


def test_solution_final_answer_uses_dfrac():
    solution = Solution.model_validate(_solution(final_answer="\\frac{7}{18}"))

    assert solution.final_answer == "\\dfrac{7}{18}"


def test_problem_detail_answer_uses_dfrac():
    problem = ProblemDetail.model_validate(
        {
            "id": 1,
            "problem_text": "西區的菜園",
            "answer": "\\frac{7}{18}",
            "steps": [{"no": 1, "say": "先算", "why": "要有基準", "math": None}],
        }
    )

    assert problem.answer == "\\dfrac{7}{18}"


def test_accepts_steps_numbered_from_one():
    solution = Solution.model_validate(_solution())

    assert [step.no for step in solution.steps] == [1, 2]


def test_rejects_solution_without_steps():
    with pytest.raises(ValidationError):
        Solution.model_validate(_solution(steps=[]))


def test_rejects_solution_without_category_or_pattern():
    with pytest.raises(ValidationError):
        Solution.model_validate(_solution(category_name=""))
    with pytest.raises(ValidationError):
        Solution.model_validate(_solution(pattern_name=""))


def test_rejects_steps_that_skip_a_number():
    with pytest.raises(ValidationError):
        Solution.model_validate(
            _solution(
                steps=[
                    {"no": 1, "say": "先質因數分解", "why": "要分解", "math": None},
                    {"no": 3, "say": "取最小次方", "why": "取最小", "math": None},
                ]
            )
        )


def test_rejects_solution_without_why():
    with pytest.raises(ValidationError):
        Solution.model_validate(
            _solution(
                steps=[
                    {"no": 1, "say": "先質因數分解", "math": None},
                    {"no": 2, "say": "取最小次方", "why": "取最小", "math": None},
                ]
            )
        )


def test_rejects_solution_with_too_few_questions():
    with pytest.raises(ValidationError):
        Solution.model_validate(_solution(questions=_questions()[:2]))


def test_accepts_practice_solution_numbered_from_one():
    solution = PracticeSolution.model_validate(
        {
            "steps": [
                {"no": 1, "say": "先質因數分解", "why": "要分解", "math": None},
                {"no": 2, "say": "取最小次方", "why": "取最小", "math": "12"},
            ]
        }
    )

    assert [step.no for step in solution.steps] == [1, 2]


def test_rejects_practice_solution_without_steps():
    with pytest.raises(ValidationError):
        PracticeSolution.model_validate({"steps": []})


def test_rejects_practice_solution_that_skips_a_number():
    with pytest.raises(ValidationError):
        PracticeSolution.model_validate(
            {
                "steps": [
                    {"no": 1, "say": "先質因數分解", "why": "要分解", "math": None},
                    {"no": 3, "say": "取最小次方", "why": "取最小", "math": None},
                ]
            }
        )


def test_rejects_practice_solution_without_why():
    with pytest.raises(ValidationError):
        PracticeSolution.model_validate(
            {
                "steps": [
                    {"no": 1, "say": "先質因數分解", "math": None},
                ]
            }
        )


def test_rejects_practice_items_that_start_at_two():
    with pytest.raises(ValidationError):
        PracticeSet.model_validate(
            {"items": [{"no": 2, "problem_text": "求 24 與 36 的最大公因數", "answer": "12"}]}
        )


def test_pattern_guide_requires_three_moves():
    with pytest.raises(ValidationError):
        PatternGuide.model_validate(
            {
                "recognize": "看到兩個數要求共同因數。",
                "moves": ["分解", "找共同"],
                "tool": "質因數分解",
                "pitfalls": ["漏掉共同因數", "取錯次方"],
                "check": "乘回去檢查。",
            }
        )


def test_parse_pattern_guide_returns_none_for_broken_json():
    assert parse_pattern_guide("{not json") is None
    assert parse_pattern_guide(None) is None


async def test_fake_solver_returns_valid_solution():
    solution = await FakeSolver().solve(b"not-a-real-image", "image/png", ())

    assert solution.final_answer == "12"
    assert len(solution.steps) == 3
    assert solution.category_name == "因數與倍數"
    assert solution.pattern_name == "最大公因數"
    assert solution.key_move
    assert len(solution.questions) == 3
    assert solution.pattern_guide is not None
    assert all(step.why for step in solution.steps)


async def test_fake_solver_returns_a_pattern_guide():
    guide = await FakeSolver().generate_pattern_guide("因數與倍數", "最大公因數", "")

    assert len(guide.moves) == 3
    assert guide.pitfalls


async def test_fake_solver_respects_requested_count():
    items = await FakeSolver().generate_practice("最大公因數", 3)

    assert len(items) == 3
    assert [item.no for item in items] == [1, 2, 3]


async def test_fake_solver_returns_numbered_practice_steps():
    steps = await FakeSolver().solve_practice("求 24 與 36 的最大公因數", "12")

    assert [step.no for step in steps] == [1, 2, 3]
    assert all(step.why for step in steps)


def test_practice_request_accepts_pattern_id_or_pattern_ids_and_deduplicates():
    single = PracticeRequest.model_validate({"pattern_id": 3})
    multi = PracticeRequest.model_validate({"pattern_ids": [2, 3, 2]})
    both = PracticeRequest.model_validate({"pattern_id": 3, "pattern_ids": [2, 3]})

    assert single.resolved_pattern_ids() == [3]
    assert multi.resolved_pattern_ids() == [2, 3]
    assert both.resolved_pattern_ids() == [2, 3]


def test_practice_request_rejects_missing_or_empty_patterns():
    with pytest.raises(ValidationError):
        PracticeRequest.model_validate({})
    with pytest.raises(ValidationError):
        PracticeRequest.model_validate({"pattern_ids": []})


def test_practice_request_allows_up_to_max_count_and_rejects_above():
    assert PracticeRequest.model_validate({"pattern_id": 1, "count": 20}).count == 20
    with pytest.raises(ValidationError):
        PracticeRequest.model_validate({"pattern_id": 1, "count": 21})


async def test_fake_solver_generates_up_to_twenty_practice_items():
    items = await FakeSolver().generate_practice("最大公因數", 20)

    assert [item.no for item in items] == list(range(1, 21))


LADDER_FIGURE = {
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

SHADED_FIGURE = {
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


def test_figure_accepts_ladder_polygon_and_rectangle_with_hatched_triangle():
    ladder = Figure.model_validate(LADDER_FIGURE)
    shaded = Figure.model_validate(SHADED_FIGURE)

    assert [point.id for point in ladder.points] == ["A", "B", "C", "D", "E", "F"]
    assert ladder.polygons[0].style == "outline"
    assert [label.from_id for label in ladder.edge_labels] == ["A", "B", "C", "A"]
    assert [polygon.style for polygon in shaded.polygons] == ["outline", "hatch"]
    assert shaded.edge_labels[1].text == "6"


def test_figure_rejects_duplicate_point_ids_and_unknown_references():
    duplicate = {"points": LADDER_FIGURE["points"] + [{"id": "A", "x": 1, "y": 1}], "polygons": []}
    with pytest.raises(ValidationError):
        Figure.model_validate(duplicate)

    unknown_polygon = {
        "points": LADDER_FIGURE["points"],
        "polygons": [{"points": ["A", "B", "Z"], "style": "outline"}],
    }
    with pytest.raises(ValidationError):
        Figure.model_validate(unknown_polygon)

    unknown_label = {
        "points": LADDER_FIGURE["points"],
        "polygons": [{"points": ["A", "B", "C"], "style": "outline"}],
        "edge_labels": [{"from": "A", "to": "Z", "text": "3"}],
    }
    with pytest.raises(ValidationError):
        Figure.model_validate(unknown_label)


def test_figure_rejects_polygon_with_fewer_than_three_points():
    payload = {
        "points": LADDER_FIGURE["points"],
        "polygons": [{"points": ["A", "B"], "style": "outline"}],
    }
    with pytest.raises(ValidationError):
        Figure.model_validate(payload)


def test_practice_item_without_figure_still_valid():
    item = PracticeItem.model_validate(
        {"no": 1, "problem_text": "求 24 與 36 的最大公因數", "tip": "先分解", "answer": "12"}
    )

    assert item.figure is None
