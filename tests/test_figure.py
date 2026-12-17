"""幾何配圖驗證的測試：每個案例都直接構造 Figure／PracticeItem，不經過模型。"""

import pytest

from app import figure
from app.schema import Figure, PracticeItem

LADDER_FIGURE = Figure.model_validate(
    {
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
)

RECTANGLE_FIGURE = Figure.model_validate(
    {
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
    }
)

SHADED_FIGURE = Figure.model_validate(
    {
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
)


def _item(problem_text: str, answer: str, figure_model: Figure | None) -> PracticeItem:
    return PracticeItem(
        no=1,
        problem_text=problem_text,
        tip="想一想",
        answer=answer,
        figure=figure_model,
    )


def test_shoelace_area_matches_ladder_polygon():
    outline = figure.outline_polygon(LADDER_FIGURE)

    assert outline is not None
    assert figure.polygon_area(LADDER_FIGURE, outline) == pytest.approx(30.0)
    rectangle = figure.outline_polygon(RECTANGLE_FIGURE)
    assert rectangle is not None
    assert figure.polygon_area(RECTANGLE_FIGURE, rectangle) == pytest.approx(12.0)


def test_shaded_area_is_the_sum_of_hatched_polygons():
    assert figure.shaded_area(SHADED_FIGURE) == pytest.approx(10.0)
    assert figure.shaded_area(LADDER_FIGURE) is None


def test_perimeter_uses_edge_label_expressions_when_present():
    expression = figure.perimeter_expression(LADDER_FIGURE)

    assert expression == figure.parse_expression("4*x+14")
    numeric = figure.perimeter_expression(RECTANGLE_FIGURE)
    assert numeric == 14


def test_answer_with_variable_compares_symbolically():
    left = figure.parse_expression("3x-5")
    right = figure.parse_expression("3*x - 5")
    other = figure.parse_expression("3*x+5")
    assert left is not None
    assert right is not None
    assert other is not None
    assert figure.expressions_match(left, right)
    assert not figure.expressions_match(left, other)


def test_answer_mismatch_returns_retry_message():
    verdict = figure.verify_practice_item(_item("求長方形 ABCD 的面積。", "14", RECTANGLE_FIGURE))

    assert verdict.status == "mismatch"
    assert "12" in (verdict.detail or "")


def test_perimeter_answer_with_variable_is_verified_against_labels():
    ok = figure.verify_practice_item(_item("求圖形 ABCDEF 的周長。", "4x+14", LADDER_FIGURE))
    assert ok.status == "ok"

    mismatch = figure.verify_practice_item(_item("求圖形 ABCDEF 的周長。", "4x+13", LADDER_FIGURE))
    assert mismatch.status == "mismatch"
    assert "4x + 14" in (mismatch.detail or "")


def test_unverifiable_figure_returns_none_and_does_not_reject():
    item = _item("求圖中某條沒標示線段的長度。", "5", RECTANGLE_FIGURE)
    verdict = figure.verify_practice_item(item)

    assert verdict.status == "unverifiable"
    assert figure.verification_notes([item]) == ["第 1 題無法驗證：題目未指明可從圖重算的量"]


def test_shaded_area_answer_is_checked_against_hatch_sum():
    verdict = figure.verify_practice_item(_item("求陰影面積。", "10", SHADED_FIGURE))

    assert verdict.status == "ok"

    mismatch = figure.verify_practice_item(_item("求陰影面積。", "20", SHADED_FIGURE))
    assert mismatch.status == "mismatch"
    assert "10" in (mismatch.detail or "")


def test_answer_with_variable_under_numeric_figure_is_unverifiable():
    verdict = figure.verify_practice_item(_item("求長方形 ABCD 的面積。", "3x", RECTANGLE_FIGURE))

    assert verdict.status == "unverifiable"


def test_practice_item_without_figure_is_ok():
    verdict = figure.verify_practice_item(_item("求 24 與 36 的最大公因數。", "12", None))

    assert verdict.status == "ok"


def test_right_angle_vertices_detects_rectangle_corners():
    assert figure.right_angle_vertices(RECTANGLE_FIGURE) == ["A", "B", "C", "D"]
