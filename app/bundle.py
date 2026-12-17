"""分享包的序列化、解析與匯入資料轉換。

SQL 一律留在 `db.py`；這裡只組資料、驗證與轉換。
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Any

from pydantic import ValidationError

from app import config, db
from app.schema import Bundle, parse_figure, parse_pattern_guide, parse_thinking


class BundleError(Exception):
    """分享包讀不進來；`reason` 直接對應 API 的錯誤碼。"""

    def __init__(self, reason: str, detail: str) -> None:
        """保留錯誤碼與給人看的說明。"""
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


def build_bundle(
    conn: sqlite3.Connection,
    *,
    category_id: int | None = None,
    pattern_id: int | None = None,
) -> dict[str, Any] | None:
    """把一個大分類或一個題型組成分享包；找不到或沒有題目就回 None。"""
    if category_id is not None:
        category = db.get_category(conn, category_id)
        if category is None:
            return None
        scope = {"kind": "category", "name": category["name"]}
        groups = [(category["name"], db.list_patterns_by_category(conn, category_id))]
    else:
        if pattern_id is None:
            return None
        pattern = db.get_pattern(conn, pattern_id)
        if pattern is None:
            return None
        scope = {"kind": "pattern", "name": pattern["name"]}
        groups = [(pattern["category_name"], [pattern])]

    categories: list[dict[str, Any]] = []
    for category_name, rows in groups:
        patterns = [entry for row in rows if (entry := _pattern_entry(conn, row)) is not None]
        if not patterns:
            return None
        categories.append({"name": category_name, "patterns": patterns})

    return {
        "format": config.BUNDLE_FORMAT,
        "format_version": config.BUNDLE_FORMAT_VERSION,
        "exported_at": db.utc_now(),
        "scope": scope,
        "categories": categories,
    }


def _pattern_entry(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any] | None:
    """組一個題型；沒有題目就回 None（空題型不必分享）。"""
    problems = db.list_problems_by_pattern(conn, row["id"])
    if not problems:
        return None
    guide = parse_pattern_guide(row["guide_json"])
    return {
        "name": row["name"],
        "guide": guide.model_dump() if guide is not None else None,
        "problems": [_problem_entry(conn, problem) for problem in problems],
    }


def _problem_entry(conn: sqlite3.Connection, problem: sqlite3.Row) -> dict[str, Any]:
    """組一道題目；壞掉的思考層與圖形當成沒有。"""
    key_move, questions = parse_thinking(problem["thinking_json"])
    thinking = None
    if key_move is not None:
        thinking = {"key_move": key_move, "questions": [q.model_dump() for q in questions]}
    figure = parse_figure(problem["figure_json"])
    entry: dict[str, Any] = {
        "problem_text": problem["problem_text"],
        "answer": problem["answer"],
        "thinking": thinking,
        "steps": [
            {"no": step["step_no"], "say": step["say"], "why": step["why"], "math": step["math"]}
            for step in db.get_steps(conn, problem["id"])
        ],
        "created_at": problem["created_at"],
    }
    if figure is not None:
        entry["figure"] = figure.model_dump(by_alias=True)
    return entry


def parse_bundle(raw: bytes) -> Bundle:
    """解析並驗證分享包；讀不進來就丟 `BundleError`。"""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise BundleError("invalid_bundle", f"不是 UTF-8 文字：{exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise BundleError("invalid_bundle", f"不是合法 JSON：{exc}") from exc
    if not isinstance(data, dict):
        raise BundleError("invalid_bundle", "分享包最外層必須是物件")
    if data.get("format") != config.BUNDLE_FORMAT:
        raise BundleError("invalid_bundle", f"format 不是 {config.BUNDLE_FORMAT}")

    version = data.get("format_version")
    if not isinstance(version, int) or isinstance(version, bool):
        raise BundleError("invalid_bundle", "format_version 必須是整數")
    if version > config.BUNDLE_FORMAT_VERSION:
        raise BundleError("unsupported_bundle_version", f"不支援的 format_version：{version}")
    if version < 1:
        raise BundleError("invalid_bundle", f"format_version 不合法：{version}")

    try:
        return Bundle.model_validate(data)
    except ValidationError as exc:
        raise BundleError("invalid_bundle", str(exc)) from exc


def to_import_payload(package: Bundle) -> list[dict[str, Any]]:
    """把分享包轉成 `db.import_bundle` 吃的純資料。"""
    now = db.utc_now()
    return [
        {
            "name": category.name,
            "patterns": [
                {
                    "name": pattern.name,
                    "guide_json": pattern.guide.model_dump_json() if pattern.guide else None,
                    "problems": [
                        {
                            "problem_text": problem.problem_text,
                            "answer": problem.answer,
                            "tip": problem.tip,
                            "thinking_json": (
                                problem.thinking.model_dump_json() if problem.thinking else None
                            ),
                            "figure_json": (
                                problem.figure.model_dump_json() if problem.figure else None
                            ),
                            "created_at": _created_at(problem.created_at, now),
                            "steps": [(s.no, s.say, s.math, s.why) for s in problem.steps],
                        }
                        for problem in pattern.problems
                    ],
                }
                for pattern in category.patterns
            ],
        }
        for category in package.categories
    ]


def _created_at(value: str | None, fallback: str) -> str:
    """時間壞掉就用現在，不讓一個欄位擋住整包。"""
    if not value:
        return fallback
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return fallback
    return value


UNCATEGORIZED_CATEGORY = "未分類"
UNCATEGORIZED_PATTERN = "匯入的類題"


def build_bundle_from_practice_set(
    conn: sqlite3.Connection,
    set_id: int,
) -> dict[str, Any] | None:
    """把一個練習組的類題打包成分享包；練習組不存在或沒有類題就回 None。

    類題的解題步驟不落地，所以 `steps` 是空陣列、`thinking` 是 null；
    題型不存在（pattern_id 為 NULL 或題型已刪除）時歸入「未分類」。
    """
    practice_set = db.get_practice_set(conn, set_id)
    if practice_set is None:
        return None

    items = db.list_practice_items(conn, set_id)
    if not items:
        return None

    created_at = practice_set["created_at"]

    by_category: dict[str, dict[str, dict[str, Any]]] = {}
    for item in items:
        pattern_id = item["pattern_id"]
        category_name: str | None = None
        pattern_name: str | None = None
        guide = None
        if pattern_id is not None:
            pattern = db.get_pattern(conn, pattern_id)
            if pattern is not None:
                category_name = pattern["category_name"]
                pattern_name = pattern["name"]
                guide = parse_pattern_guide(pattern["guide_json"])
        if category_name is None or pattern_name is None:
            category_name = UNCATEGORIZED_CATEGORY
            pattern_name = UNCATEGORIZED_PATTERN
            guide = None

        patterns = by_category.setdefault(category_name, {})
        entry = patterns.get(pattern_name)
        if entry is None:
            entry = {
                "name": pattern_name,
                "guide": guide.model_dump() if guide is not None else None,
                "problems": [],
            }
            patterns[pattern_name] = entry

        problem: dict[str, Any] = {
            "problem_text": item["problem_text"],
            "answer": item["answer"],
            "thinking": None,
            "steps": [],
            "created_at": created_at,
        }
        if item["tip"]:
            problem["tip"] = item["tip"]
        figure = parse_figure(item["figure_json"])
        if figure is not None:
            problem["figure"] = figure.model_dump(by_alias=True)
        entry["problems"].append(problem)

    categories = [
        {"name": category_name, "patterns": list(patterns.values())}
        for category_name, patterns in by_category.items()
    ]

    return {
        "format": config.BUNDLE_FORMAT,
        "format_version": config.BUNDLE_FORMAT_VERSION,
        "exported_at": db.utc_now(),
        "scope": {"kind": "practice_set", "name": f"#{set_id} 練習組"},
        "categories": categories,
    }
