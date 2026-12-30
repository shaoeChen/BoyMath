"""家長報告：從練習紀錄算出一週的報告事實，並檢查模型寫的週報。

哪些題型算「新學會」「需要多一點練習」「下一步」全部由這裡決定，
模型只負責把事實翻成家長看得懂的話（spec 0024 §2.2）。
"""

from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo

from app import config, db
from app.schema import (
    CategoryCoverage,
    LearnedPattern,
    NextStepCandidate,
    ParentReport,
    ReportFacts,
    ReportPattern,
)
from app.traditional import to_traditional

BANNED_REPORT_TERMS: tuple[str, ...] = (
    "分數",
    "得分",
    "成績",
    "錯誤率",
    "正確率",
    "%",
    "％",
    "排名",
    "名次",
    "比別人",
    "同學",
    "粗心",
    "偷懶",
    "不認真",
    "太差",
)

NO_ACTIVITY_SUMMARY = "這週沒有練習紀錄"

_SENTENCE_END = re.compile(r"[。！？]")
_QUOTED_NAME = re.compile(r"「([^「」]+)」")
_DAYS_PER_WEEK = 7


class InvalidWeekError(ValueError):
    """週起點格式錯、不是週一，或在未來。"""


def local_today(tz: tzinfo | None = None) -> date:
    """伺服器本機時區（或指定時區）的今天。"""
    return datetime.now().astimezone(tz).date()


def week_start_of(day: date) -> date:
    """`day` 所在那一週的週一。"""
    return day - timedelta(days=day.weekday())


def parse_week_start(text: str | None, today: date) -> date:
    """解析週起點；省略就是本週。格式錯、不是週一或在未來都丟 InvalidWeekError。"""
    if text is None:
        return week_start_of(today)
    try:
        day = date.fromisoformat(text)
    except ValueError as exc:
        raise InvalidWeekError(f"週起點要是 YYYY-MM-DD：{text}") from exc
    if day.weekday() != 0:
        raise InvalidWeekError(f"週起點要是週一：{text}")
    if day > week_start_of(today):
        raise InvalidWeekError(f"不能看未來的週：{text}")
    return day


def _local_date(timestamp: str | None, tz: tzinfo | None) -> date | None:
    """把 UTC ISO 時間戳換成本機日期；空值回 None。"""
    if not timestamp:
        return None
    return datetime.fromisoformat(timestamp).astimezone(tz).date()


@dataclass(frozen=True)
class _Item:
    pattern_id: int
    pattern_name: str
    category_id: int
    category_name: str
    set_day: date | None
    accepted_day: date | None
    redo_count: int
    assisted: bool


@dataclass(frozen=True)
class _Week:
    start: date
    end: date  # 週日（含）
    as_of: date

    def contains(self, day: date | None) -> bool:
        return day is not None and self.start <= day <= self.end

    def until_end(self, day: date | None) -> bool:
        return day is not None and day <= self.end


def _load_items(conn: sqlite3.Connection, tz: tzinfo | None) -> list[_Item]:
    return [
        _Item(
            pattern_id=int(row["pattern_id"]),
            pattern_name=str(row["pattern_name"]),
            category_id=int(row["category_id"]),
            category_name=str(row["category_name"]),
            set_day=_local_date(row["set_created_at"], tz),
            accepted_day=_local_date(row["accepted_at"], tz),
            redo_count=int(row["redo_count"]),
            assisted=bool(row["assisted"]),
        )
        for row in db.list_report_items(conn)
    ]


def _ref(item: _Item) -> ReportPattern:
    return ReportPattern(pattern_name=item.pattern_name, category_name=item.category_name)


def _group(items: Iterable[_Item]) -> dict[int, list[_Item]]:
    groups: dict[int, list[_Item]] = defaultdict(list)
    for item in items:
        groups[item.pattern_id].append(item)
    return groups


def _last_active(items: Iterable[_Item], week: _Week) -> date | None:
    days = [
        day
        for item in items
        for day in (item.set_day, item.accepted_day)
        if day is not None and week.until_end(day)
    ]
    return max(days, default=None)


def _learned(by_pattern: dict[int, list[_Item]], week: _Week) -> list[LearnedPattern]:
    learned = []
    for items in by_pattern.values():
        count = sum(1 for item in items if week.contains(item.accepted_day))
        if count:
            learned.append(LearnedPattern(**_ref(items[0]).model_dump(), accepted_count=count))
    return learned


def _new_patterns(by_pattern: dict[int, list[_Item]], week: _Week) -> list[ReportPattern]:
    result = []
    for items in by_pattern.values():
        first = min((item.accepted_day for item in items if item.accepted_day), default=None)
        if week.contains(first):
            result.append(_ref(items[0]))
    return result


def _new_categories(items: list[_Item], week: _Week) -> list[str]:
    first_by_category: dict[str, date] = {}
    for item in items:
        if item.set_day is None:
            continue
        current = first_by_category.get(item.category_name)
        if current is None or item.set_day < current:
            first_by_category[item.category_name] = item.set_day
    return sorted(name for name, day in first_by_category.items() if week.contains(day))


def _touched_not_accepted(by_pattern: dict[int, list[_Item]], week: _Week) -> list[ReportPattern]:
    result = []
    for items in by_pattern.values():
        touched = any(week.contains(item.set_day) for item in items)
        accepted = any(week.contains(item.accepted_day) for item in items)
        if touched and not accepted:
            result.append(_ref(items[0]))
    return result


def _needs_practice(by_pattern: dict[int, list[_Item]], week: _Week) -> list[ReportPattern]:
    result = []
    for items in by_pattern.values():
        active = [
            item
            for item in items
            if week.contains(item.set_day) or week.contains(item.accepted_day)
        ]
        redo_total = sum(item.redo_count for item in active)
        if redo_total >= config.NEEDS_PRACTICE_REDO_THRESHOLD or any(
            item.assisted for item in active
        ):
            result.append(_ref(items[0]))
    return result


def _coverage(
    conn: sqlite3.Connection, by_pattern: dict[int, list[_Item]], week: _Week, tz: tzinfo | None
) -> list[CategoryCoverage]:
    """題型覆蓋算到週末為止，舊週的事實才不會被之後的練習改掉。"""
    per_category: dict[str, CategoryCoverage] = {}
    for row in db.list_report_patterns(conn):
        items = [
            item for item in by_pattern.get(int(row["id"]), []) if week.until_end(item.set_day)
        ]
        has_problem = week.until_end(_local_date(row["first_problem_at"], tz))
        if not items and not has_problem:
            continue
        name = str(row["category_name"])
        entry = per_category.setdefault(
            name,
            CategoryCoverage(category_name=name, pattern_count=0, accepted_pattern_count=0),
        )
        entry.pattern_count += 1
        if any(week.until_end(item.accepted_day) for item in items):
            entry.accepted_pattern_count += 1
        if not items and len(entry.untouched_patterns) < config.MAX_UNTOUCHED_PATTERNS_SHOWN:
            entry.untouched_patterns.append(str(row["name"]))
    return list(per_category.values())


def _days_since(day: date | None, week: _Week) -> int | None:
    return None if day is None else (week.as_of - day).days


def _next_steps(
    by_pattern: dict[int, list[_Item]],
    needs_practice: list[ReportPattern],
    touched_not_accepted: list[ReportPattern],
    coverage: list[CategoryCoverage],
    week: _Week,
) -> list[NextStepCandidate]:
    """依序取：久沒碰的需要多練習 → 出過題但沒驗收 → 還沒碰的題型，最多三條。"""
    last_by_name = {
        (items[0].category_name, items[0].pattern_name): _last_active(items, week)
        for items in by_pattern.values()
    }
    steps: list[NextStepCandidate] = []
    for ref in needs_practice:
        days = _days_since(last_by_name.get((ref.category_name, ref.pattern_name)), week)
        if days is not None and days >= config.NEXT_STEP_IDLE_DAYS:
            steps.append(
                NextStepCandidate(kind="practice_more", days_since_active=days, **ref.model_dump())
            )
    for ref in touched_not_accepted:
        days = _days_since(last_by_name.get((ref.category_name, ref.pattern_name)), week)
        steps.append(
            NextStepCandidate(kind="accept_on_paper", days_since_active=days, **ref.model_dump())
        )
    for entry in coverage:
        for name in entry.untouched_patterns[:1]:
            steps.append(
                NextStepCandidate(
                    kind="try_pattern", pattern_name=name, category_name=entry.category_name
                )
            )
    return steps[: config.MAX_NEXT_STEP_CANDIDATES]


def build_report_facts(
    conn: sqlite3.Connection,
    week_start: date,
    *,
    today: date | None = None,
    tz: tzinfo | None = None,
) -> ReportFacts:
    """算出一週（週一到週日，本機時區）的報告事實；只放名稱與整數，不放題目文字與答案。"""
    today = today or local_today(tz)
    end = week_start + timedelta(days=_DAYS_PER_WEEK - 1)
    week = _Week(start=week_start, end=end, as_of=min(today, end))
    items = _load_items(conn, tz)
    by_pattern = _group(items)
    needs_practice = _needs_practice(by_pattern, week)
    touched = _touched_not_accepted(by_pattern, week)
    coverage = _coverage(conn, by_pattern, week, tz)
    return ReportFacts(
        week_start=week.start.isoformat(),
        week_end=week.end.isoformat(),
        as_of=week.as_of.isoformat(),
        learned_patterns=_learned(by_pattern, week),
        new_patterns=_new_patterns(by_pattern, week),
        new_categories=_new_categories(items, week),
        touched_not_accepted=touched,
        needs_practice=needs_practice,
        coverage=coverage,
        next_step_candidates=_next_steps(by_pattern, needs_practice, touched, coverage, week),
    )


def no_activity_report() -> ParentReport:
    """沒有活動的週不呼叫模型，固定這段文字。"""
    return ParentReport(summary=NO_ACTIVITY_SUMMARY)


def facts_signature(facts: ReportFacts) -> dict[str, object]:
    """比對存檔是否過時用的事實。

    `as_of` 與下一步的天數每天都會變，只靠它們不代表有新的練習紀錄，所以不比。
    """
    return facts.model_dump(exclude={"as_of", "next_step_candidates"})


def is_stale(saved_facts_json: str, facts: ReportFacts) -> bool:
    """存檔時的事實與現在的事實不同，代表有新的練習紀錄。"""
    saved = ReportFacts.model_validate_json(saved_facts_json)
    return facts_signature(saved) != facts_signature(facts)


def _strip_names(text: str, names: Iterable[str]) -> str:
    """把題型名與大分類名挖掉，「分數四則運算」裡的「分數」才不會被當成成績。"""
    for name in sorted(names, key=len, reverse=True):
        if name:
            text = text.replace(name, "")
    return text


def count_sentences(text: str) -> int:
    """以「。！？」切句，算有字的句數。"""
    return sum(1 for part in _SENTENCE_END.split(text) if part.strip())


def report_problems(report: ParentReport, facts: ReportFacts) -> str | None:
    """檢查模型寫的週報是否守住事實與口吻；合格回 None，否則回錯誤說明。"""
    sentences = count_sentences(report.summary)
    low, high = config.REPORT_SUMMARY_MIN_SENTENCES, config.REPORT_SUMMARY_MAX_SENTENCES
    if not low <= sentences <= high:
        return f"summary 要 {low} 到 {high} 句，收到 {sentences} 句"
    if len(report.practice_more) > len(facts.needs_practice):
        return f"practice_more 最多 {len(facts.needs_practice)} 條，只能寫 needs_practice 裡的題型"
    if len(report.next_steps) > len(facts.next_step_candidates):
        return f"next_steps 最多 {len(facts.next_step_candidates)} 條，只能寫 next_step_candidates"
    # 回覆已轉成正體（spec 0029）；題庫裡留有簡體名稱時，轉換後的寫法也要認得。
    names = facts.names()
    names |= {to_traditional(name) for name in names}
    text = "\n".join([report.summary, *report.learned, *report.practice_more, *report.next_steps])
    unknown = sorted({name for name in _QUOTED_NAME.findall(text) if name not in names})
    if unknown:
        return f"出現事實裡沒有的名稱：{'、'.join(unknown)}"
    banned = [term for term in BANNED_REPORT_TERMS if term in _strip_names(text, names)]
    if banned:
        return f"不能出現這些字：{'、'.join(banned)}"
    return None
