"""題目配圖的幾何重算與答案比對。

程式只驗「圖、題目、答案三方數字一致」這類機械檢查；題目設計有沒有意義由 LLM 承擔，
因此無法從圖重算的量一律視為無法驗證並跳過，不退回。
"""

from __future__ import annotations

import math
import re
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from app import config
from app.schema import Figure, FigurePoint, FigurePolygon, PracticeItem

__all__ = [
    "FigureVerdict",
    "expressions_match",
    "outline_polygon",
    "parse_expression",
    "perimeter_expression",
    "polygon_area",
    "right_angle_vertices",
    "shaded_area",
    "verification_notes",
    "verify_scale_consistency",
    "verify_practice_item",
]

_X = sp.Symbol("x")
_Y = sp.Symbol("y")
_ALLOWED_SYMBOLS = {_X, _Y}

_TRANSFORMATIONS = standard_transformations + (
    implicit_multiplication_application,
    convert_xor,
)

_CJK = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")
_LATEX_FRAC = re.compile(r"\\d?frac\{([^{}]*)\}\{([^{}]*)\}")
_UNITS = re.compile(r"(?<=[0-9)])\s*(?:cm|mm|km|m)\b", re.IGNORECASE)
_UNICODE_OPS = str.maketrans({"×": "*", "÷": "/", "−": "-", "－": "-", "（": "(", "）": ")"})

_PERIMETER_WORDS = ("周長", "周界", "外圍長度")
_SHADED_WORDS = ("陰影", "斜線", "著色", "塗色")


@dataclass(frozen=True)
class FigureVerdict:
    """一題配圖驗證的結果：相符、不符（帶差異訊息）或無法驗證。"""

    status: Literal["ok", "mismatch", "unverifiable"]
    detail: str | None = None


def _points_map(figure: Figure) -> dict[str, FigurePoint]:
    """把頂點清單變成以 id 查詢的字典。"""
    return {point.id: point for point in figure.points}


def polygon_area(figure: Figure, polygon: FigurePolygon) -> float:
    """用 shoelace 公式算一個多邊形的面積（取絕對值）。"""
    points = _points_map(figure)
    coords = [(points[pid].x, points[pid].y) for pid in polygon.points]
    total = 0.0
    for index, (x1, y1) in enumerate(coords):
        x2, y2 = coords[(index + 1) % len(coords)]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2


def outline_polygon(figure: Figure) -> FigurePolygon | None:
    """外框多邊形：第一個 style 是 outline 的多邊形。"""
    return next((polygon for polygon in figure.polygons if polygon.style == "outline"), None)


def shaded_area(figure: Figure) -> float | None:
    """陰影面積：所有 hatch 多邊形面積合計；沒有 hatch 多邊形回 None。"""
    hatches = [polygon for polygon in figure.polygons if polygon.style == "hatch"]
    if not hatches:
        return None
    return sum(polygon_area(figure, polygon) for polygon in hatches)


def _edge_label(figure: Figure, from_id: str, to_id: str) -> str | None:
    """找連接兩個頂點的邊標籤（方向不拘）。"""
    for label in figure.edge_labels:
        if {label.from_id, label.to} == {from_id, to_id}:
            return label.text
    return None


def normalize_answer_text(text: str) -> str:
    """把答案或邊標籤整理成 sympy 看得懂的運算式字串。"""
    cleaned = _CJK.sub("", text)
    cleaned = _LATEX_FRAC.sub(r"((\1)/(\2))", cleaned)
    cleaned = cleaned.translate(_UNICODE_OPS)
    cleaned = _UNITS.sub("", cleaned)
    cleaned = cleaned.replace("。", "").replace(",", "").strip()
    return cleaned


def parse_expression(text: str) -> sp.Expr | None:
    """把字串解析成 sympy 運算式；中文字、單位先剝除；失敗回 None。"""
    cleaned = normalize_answer_text(text)
    if not cleaned:
        return None
    try:
        expr = parse_expr(
            cleaned,
            local_dict={"x": _X, "y": _Y},
            transformations=_TRANSFORMATIONS,
        )
    except (sp.SympifyError, SyntaxError, TypeError, ValueError, AttributeError):
        return None
    if not isinstance(expr, sp.Expr):
        return None
    if not expr.free_symbols <= _ALLOWED_SYMBOLS:
        return None
    return expr


def perimeter_expression(figure: Figure) -> sp.Expr | None:
    """外框周長：有邊標籤的邊用標籤運算式，沒有標籤的邊用兩點距離。

    標籤解析不出來或沒有外框多邊形時回 None（視為無法驗證）。
    """
    outline = outline_polygon(figure)
    if outline is None:
        return None
    points = _points_map(figure)
    total: sp.Expr = sp.Integer(0)
    for index, pid in enumerate(outline.points):
        next_id = outline.points[(index + 1) % len(outline.points)]
        label = _edge_label(figure, pid, next_id)
        if label is not None:
            expr = parse_expression(label)
            if expr is None:
                return None
            total = total + expr
        else:
            p1, p2 = points[pid], points[next_id]
            distance = math.hypot(p2.x - p1.x, p2.y - p1.y)
            total = total + sp.nsimplify(distance) if distance.is_integer() else total + distance
    return sp.simplify(total)


def right_angle_vertices(figure: Figure) -> list[str]:
    """找出外框相鄰兩邊一邊水平、一邊垂直的頂點（前端直角記號的同一規則）。"""
    outline = outline_polygon(figure)
    if outline is None:
        return []
    points = _points_map(figure)
    vertex_ids = outline.points
    found: list[str] = []
    for index, pid in enumerate(vertex_ids):
        prev_id = vertex_ids[index - 1]
        next_id = vertex_ids[(index + 1) % len(vertex_ids)]
        current = points[pid]
        prev = points[prev_id]
        following = points[next_id]
        dx1, dy1 = prev.x - current.x, prev.y - current.y
        dx2, dy2 = following.x - current.x, following.y - current.y
        eps = config.FIGURE_ANSWER_TOLERANCE
        horizontal_vertical = (abs(dy1) < eps and abs(dx2) < eps) or (
            abs(dx1) < eps and abs(dy2) < eps
        )
        if horizontal_vertical:
            found.append(pid)
    return found


def _edge_length(figure: Figure, from_id: str, to_id: str) -> float:
    """兩頂點之間的歐氏距離。"""
    points = _points_map(figure)
    first, second = points[from_id], points[to_id]
    return math.hypot(second.x - first.x, second.y - first.y)


def _numeric_scale_ratios(figure: Figure) -> list[tuple[str, str, str, float]]:
    """收純數值且為正的邊標籤，回 (from_id, to_id, text, 座標長度/數值)。"""
    ratios: list[tuple[str, str, str, float]] = []
    for label in figure.edge_labels:
        expr = parse_expression(label.text)
        if expr is None or expr.free_symbols:
            continue
        value = _numeric_value(expr)
        if value is None or value <= 0:
            continue
        length = _edge_length(figure, label.from_id, label.to)
        ratios.append((label.from_id, label.to, label.text, length / value))
    return ratios


def _rectangle_opposite_sides_verdict(figure: Figure, problem_text: str) -> FigureVerdict | None:
    """長方形外框的對邊座標長度必須相等；非四邊形或非長方形回 None。"""
    outline = outline_polygon(figure)
    if outline is None or len(outline.points) != config.FIGURE_RECTANGLE_POINT_COUNT:
        return None
    if (
        "長方形" not in problem_text
        and len(right_angle_vertices(figure)) != config.FIGURE_RECTANGLE_POINT_COUNT
    ):
        return None
    ids = outline.points
    pairs = [((ids[0], ids[1]), (ids[2], ids[3])), ((ids[1], ids[2]), (ids[3], ids[0]))]
    for (a1, a2), (b1, b2) in pairs:
        first = _edge_length(figure, a1, a2)
        second = _edge_length(figure, b1, b2)
        largest = max(first, second)
        if largest > 0 and abs(first - second) / largest > config.FIGURE_SCALE_TOLERANCE:
            return FigureVerdict(
                "mismatch",
                f"長方形對邊 {a1}→{a2} 與 {b1}→{b2} 在圖上的座標長度不一致"
                f"（{first:g} 與 {second:g}）",
            )
    return FigureVerdict("ok")


def verify_scale_consistency(figure: Figure, problem_text: str = "") -> FigureVerdict:
    """檢查配圖座標與已知數字標籤、長方形對邊是否成比例一致。"""
    rectangle = _rectangle_opposite_sides_verdict(figure, problem_text)
    if rectangle is not None and rectangle.status == "mismatch":
        return rectangle
    ratios = _numeric_scale_ratios(figure)
    if len(ratios) < config.FIGURE_MIN_NUMERIC_LABELS:
        return FigureVerdict("unverifiable", "圖上可對照的數字邊標籤不足 2 個")
    median = statistics.median(ratio for _, _, _, ratio in ratios)
    if median <= 0:
        return FigureVerdict("unverifiable", "圖上數字邊標籤的座標長度為 0，無法檢查比例")
    for from_id, to_id, text, ratio in ratios:
        if abs(ratio - median) / median > config.FIGURE_SCALE_TOLERANCE:
            return FigureVerdict(
                "mismatch",
                f"邊標籤 {from_id}→{to_id}={text} 在圖上的座標長度比例（{ratio:g}）"
                f"與其他已知數字（{median:g}）不一致",
            )
    return FigureVerdict("ok")


def _numeric_value(expr: sp.Expr) -> float | None:
    """純數值運算式轉成 float；含符號回 None。"""
    if expr.free_symbols:
        return None
    try:
        return float(expr.evalf())
    except (TypeError, ValueError):
        return None


def expressions_match(left: sp.Expr, right: sp.Expr) -> bool:
    """兩個運算式是否相等：有符號時 sympy 化簡，純數值容差 1e-6。"""
    if left.free_symbols or right.free_symbols:
        difference = sp.simplify(left - right)
        if difference == 0:
            return True
        numeric = _numeric_value(difference)
        return numeric is not None and abs(numeric) < config.FIGURE_ANSWER_TOLERANCE
    left_value = _numeric_value(left)
    right_value = _numeric_value(right)
    if left_value is None or right_value is None:
        return False
    return abs(left_value - right_value) < config.FIGURE_ANSWER_TOLERANCE


def _format_expected(expr: sp.Expr) -> str:
    """把重算結果排成人看得懂的字串。"""
    simplified = sp.simplify(expr)
    if simplified.free_symbols:
        return str(simplified).replace("*", "")
    numeric = _numeric_value(simplified)
    if numeric is not None:
        return f"{numeric:g}"
    return str(simplified)


def _wants_perimeter(problem_text: str) -> bool:
    return any(word in problem_text for word in _PERIMETER_WORDS)


def _wants_shaded(problem_text: str) -> bool:
    return any(word in problem_text for word in _SHADED_WORDS)


def _expected_area(figure: Figure, problem_text: str) -> tuple[float | None, str]:
    """依題目文字決定要比對的面積：陰影用 hatch 合計，否則外框面積。"""
    if _wants_shaded(problem_text):
        return shaded_area(figure), "陰影面積"
    outline = outline_polygon(figure)
    if outline is not None:
        return polygon_area(figure, outline), "面積"
    hatches = [polygon for polygon in figure.polygons if polygon.style == "hatch"]
    if hatches:
        return sum(polygon_area(figure, polygon) for polygon in hatches), "面積"
    return None, "面積"


def _verify_perimeter(item: PracticeItem, answer: sp.Expr) -> FigureVerdict:
    figure = item.figure
    if figure is None:
        return FigureVerdict("ok")
    expected = perimeter_expression(figure)
    if expected is None:
        return FigureVerdict("unverifiable", "圖上沒有可重算的外框周長")
    if bool(answer.free_symbols) != bool(expected.free_symbols):
        return FigureVerdict("unverifiable", "周長與答案的變數形式不同，無法比對")
    if expressions_match(answer, expected):
        return FigureVerdict("ok")
    return FigureVerdict(
        "mismatch", f"答案 {item.answer} 與圖上重算的周長 {_format_expected(expected)} 不一致"
    )


def _verify_area(item: PracticeItem, answer: sp.Expr) -> FigureVerdict:
    figure = item.figure
    if figure is None:
        return FigureVerdict("ok")
    if answer.free_symbols:
        return FigureVerdict("unverifiable", "座標是數字，無法重算含變數的面積")
    expected, label = _expected_area(figure, item.problem_text)
    if expected is None:
        return FigureVerdict("unverifiable", f"圖上找不到可重算的{label}")
    answer_value = _numeric_value(answer)
    if answer_value is None:
        return FigureVerdict("unverifiable", "答案不是數值")
    if abs(answer_value - expected) < config.FIGURE_ANSWER_TOLERANCE:
        return FigureVerdict("ok")
    return FigureVerdict("mismatch", f"答案 {item.answer} 與圖上重算的{label} {expected:g} 不一致")


def verification_notes(items: Sequence[PracticeItem]) -> list[str]:
    """列出無法驗證的題目，讓呼叫端寫進 agent_call 方便日後檢討。"""
    notes: list[str] = []
    for item in items:
        verdict = verify_practice_item(item)
        if verdict.status == "unverifiable":
            notes.append(f"第 {item.no} 題無法驗證：{verdict.detail}")
    return notes


def verify_practice_item(item: PracticeItem) -> FigureVerdict:
    """驗證一題的配圖比例與答案是否一致；沒有 figure 的題回 ok、不進入驗證。"""
    if item.figure is None:
        return FigureVerdict("ok")
    scale = verify_scale_consistency(item.figure, item.problem_text)
    if scale.status == "mismatch":
        return scale
    answer = parse_expression(item.answer)
    if answer is None:
        return FigureVerdict("unverifiable", "答案無法解析成運算式")
    if _wants_perimeter(item.problem_text):
        return _verify_perimeter(item, answer)
    if "面積" in item.problem_text or _wants_shaded(item.problem_text):
        return _verify_area(item, answer)
    return FigureVerdict("unverifiable", "題目未指明可從圖重算的量")
