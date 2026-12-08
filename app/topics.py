"""把 agent 或使用者給的名稱收斂到既有大分類與題型。"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from difflib import SequenceMatcher

from app import db

OTHER_CATEGORY = "其他"
FUZZY_THRESHOLD = 0.62

# 舊的變體名稱只做這次整理後的 alias；不改使用者後來自己取的名字。
CATEGORY_ALIASES = {
    "指數（冪的運算）": "指數",
    "指數律（次方運算）": "指數",
    "指數與科學記號": "指數",
    "指數律": "指數",
    "指數律與科學記號": "指數",
    "指數律（冪的運算）": "指數",
    "指數與指數律": "指數",
    "最大公因數": "因數與倍數",
    "最大公因數與最小公倍數": "因數與倍數",
    "分數四則運算（分數素養題）": "分數四則運算",
}


def normalize(name: str) -> str:
    """統一空白與全形字，讓同一個名字的不同寫法比對得到。"""
    text = unicodedata.normalize("NFKC", name or "")
    return re.sub(r"\s+", " ", text).strip()


def _normalized_aliases() -> dict[str, str]:
    return {normalize(alias): target for alias, target in CATEGORY_ALIASES.items()}


def match_category(raw: str, names: list[str]) -> str | None:
    """回傳 names 裡最適合的名字；沒有把握就回 None，不猜。"""
    normalized = normalize(raw)
    if not normalized or not names:
        return None

    by_normalized = {normalize(name): name for name in names}
    if normalized in by_normalized:
        return by_normalized[normalized]

    alias_target = _normalized_aliases().get(normalized)
    if alias_target is not None:
        alias_name = by_normalized.get(normalize(alias_target))
        if alias_name is not None:
            return alias_name

    scored = [(SequenceMatcher(None, normalized, normalize(name)).ratio(), name) for name in names]
    best = max(score for score, _ in scored)
    if best < FUZZY_THRESHOLD:
        return None
    winners = [name for score, name in scored if score == best]
    return winners[0] if len(winners) == 1 else None


def resolve_category(conn: sqlite3.Connection, raw: str) -> tuple[int, str]:
    """回傳 (category_id, name)；沒有合適的就用保留的「其他」。"""
    categories = db.list_all_categories(conn)
    matched = match_category(raw, [row["name"] for row in categories])
    if matched is not None:
        for row in categories:
            if row["name"] == matched:
                return int(row["id"]), row["name"]

    for row in categories:
        if row["name"] == OTHER_CATEGORY:
            return int(row["id"]), OTHER_CATEGORY
    return db.upsert_category(conn, OTHER_CATEGORY), OTHER_CATEGORY


def resolve_pattern(conn: sqlite3.Connection, category_id: int, raw: str) -> int:
    """同一個大分類內精確或正規化相同就重用；否則建立，不做模糊合併。"""
    name = (raw or "").strip() or "未命名題型"
    key = normalize(name)
    for row in db.list_patterns_by_category(conn, category_id):
        if normalize(row["name"]) == key:
            return int(row["id"])
    return db.upsert_pattern(conn, category_id, name)


def known_categories(conn: sqlite3.Connection) -> list[tuple[str, list[str]]]:
    """題庫既有的大分類與各分類底下的題型名稱，依名稱排序；給拍題 prompt 用。"""
    patterns_by_category: dict[str, list[str]] = {}
    for row in db.list_patterns(conn, include_empty=True):
        patterns_by_category.setdefault(str(row["category_name"]), []).append(str(row["name"]))
    return [
        (str(row["name"]), patterns_by_category.get(str(row["name"]), []))
        for row in db.list_all_categories(conn)
    ]
