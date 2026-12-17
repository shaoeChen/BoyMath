"""家長報告的報告事實：週界、題型歸類、門檻與下一步（spec 0024 §2.2）。"""

import json
import sqlite3
from datetime import date, timedelta, timezone

import pytest

from app import config, db, report
from app.schema import LearnedPattern, ParentReport, ReportFacts

TZ = timezone(timedelta(hours=8))
WEEK = date(2026, 12, 7)  # 週一
TODAY = date(2026, 12, 11)  # 週五
IN_WEEK = "2026-12-08T02:00:00+00:00"  # 本機週二 10:00
LAST_WEEK = "2026-12-01T02:00:00+00:00"


def _pattern(conn: sqlite3.Connection, category: str, name: str) -> tuple[int, int]:
    category_id = db.upsert_category(conn, category)
    return category_id, db.upsert_pattern(conn, category_id, name)


def _practice(
    conn: sqlite3.Connection, category: str, name: str, created_at: str, count: int = 1
) -> int:
    category_id, pattern_id = _pattern(conn, category, name)
    set_id = db.create_practice_set(
        conn,
        pattern_id=pattern_id,
        category_id=category_id,
        items=[(no, f"秘密題目 {no}", "秘密提示", f"秘密答案{no}") for no in range(1, count + 1)],
    )
    conn.execute("UPDATE practice_set SET created_at = ? WHERE id = ?", (created_at, set_id))
    conn.commit()
    return set_id


def _accept(conn: sqlite3.Connection, set_id: int, item_no: int, at: str) -> None:
    conn.execute(
        "UPDATE practice_item SET accepted_at = ? WHERE practice_set_id = ? AND item_no = ?",
        (at, set_id, item_no),
    )
    conn.commit()


def _problem(conn: sqlite3.Connection, category: str, name: str, created_at: str) -> None:
    category_id, pattern_id = _pattern(conn, category, name)
    problem_id = db.create_problem(
        conn,
        image_path="",
        problem_text="題庫題目",
        answer="1",
        category_id=category_id,
        pattern_id=pattern_id,
        steps=[(1, "說明", None, None)],
    )
    conn.execute("UPDATE problem SET created_at = ? WHERE id = ?", (created_at, problem_id))
    conn.commit()


def _facts(conn: sqlite3.Connection, week: date = WEEK, today: date = TODAY) -> ReportFacts:
    return report.build_report_facts(conn, week, today=today, tz=TZ)


def _names(refs) -> list[str]:
    return sorted(ref.pattern_name for ref in refs)


def test_week_boundaries_use_local_timezone(conn):
    # UTC 週日 16:30 是本機（+8）週一 00:30，屬於下一週。
    set_id = _practice(conn, "指數", "指數律", "2026-12-06T16:30:00+00:00")
    _accept(conn, set_id, 1, "2026-12-06T16:30:00+00:00")
    # UTC 週日 15:59 是本機週日 23:59，仍屬於本週。
    late = _practice(conn, "指數", "科學記號", "2026-12-13T15:59:00+00:00")
    _accept(conn, late, 1, "2026-12-13T15:59:00+00:00")

    facts = _facts(conn, today=date(2026, 12, 14))
    previous = _facts(conn, week=date(2026, 11, 30), today=date(2026, 12, 14))

    assert _names(facts.learned_patterns) == ["指數律", "科學記號"]
    assert previous.learned_patterns == []
    assert facts.week_start == "2026-12-07"
    assert facts.week_end == "2026-12-13"


def test_parse_week_start_rejects_misaligned_malformed_and_future_weeks():
    assert report.parse_week_start(None, TODAY) == WEEK
    assert report.parse_week_start("2026-11-30", TODAY) == date(2026, 11, 30)
    for bad in ("2026-12-08", "12/07", "2026-12-14"):
        with pytest.raises(report.InvalidWeekError):
            report.parse_week_start(bad, TODAY)


def test_new_patterns_only_when_first_ever_accept_is_in_week(conn):
    old = _practice(conn, "指數", "指數律", LAST_WEEK, count=2)
    _accept(conn, old, 1, LAST_WEEK)
    _accept(conn, old, 2, IN_WEEK)
    fresh = _practice(conn, "指數", "科學記號", IN_WEEK)
    _accept(conn, fresh, 1, IN_WEEK)

    facts = _facts(conn)

    assert _names(facts.learned_patterns) == ["指數律", "科學記號"]
    assert _names(facts.new_patterns) == ["科學記號"]
    assert {item.pattern_name: item.accepted_count for item in facts.learned_patterns} == {
        "指數律": 1,
        "科學記號": 1,
    }


def test_new_categories_only_when_first_practice_set_is_in_week(conn):
    _practice(conn, "指數", "指數律", LAST_WEEK)
    _practice(conn, "指數", "科學記號", IN_WEEK)
    _practice(conn, "相遇問題", "相向而行", IN_WEEK)

    assert _facts(conn).new_categories == ["相遇問題"]


def test_needs_practice_threshold_counts_redo_sum_and_assisted(conn):
    once = _practice(conn, "指數", "指數律", IN_WEEK)
    twice = _practice(conn, "指數", "科學記號", IN_WEEK, count=2)
    helped = _practice(conn, "相遇問題", "相向而行", IN_WEEK)
    old = _practice(conn, "因數與倍數", "最大公因數", LAST_WEEK)
    db.change_practice_item_redo(conn, once, 1, 1)
    db.change_practice_item_redo(conn, twice, 1, 1)
    db.change_practice_item_redo(conn, twice, 2, 1)
    db.toggle_practice_item_assist(conn, helped, 1)
    db.toggle_practice_item_assist(conn, old, 1)

    facts = _facts(conn)

    assert config.NEEDS_PRACTICE_REDO_THRESHOLD == 2
    assert _names(facts.needs_practice) == ["相向而行", "科學記號"]


def test_touched_not_accepted_excludes_patterns_with_accept_this_week(conn):
    accepted = _practice(conn, "指數", "指數律", IN_WEEK)
    _accept(conn, accepted, 1, IN_WEEK)
    _practice(conn, "指數", "科學記號", IN_WEEK)
    _practice(conn, "相遇問題", "相向而行", LAST_WEEK)

    assert _names(_facts(conn).touched_not_accepted) == ["科學記號"]


def test_next_step_candidates_priority_and_limit_three(conn):
    # 需要多練習且兩天以上沒碰 → 補一組
    idle = _practice(conn, "指數", "指數律", "2026-12-07T02:00:00+00:00")
    db.toggle_practice_item_assist(conn, idle, 1)
    # 需要多練習但昨天才練 → 不催
    recent = _practice(conn, "指數", "科學記號", "2026-12-10T02:00:00+00:00")
    db.toggle_practice_item_assist(conn, recent, 1)
    # 出過題沒驗收 → 拿紙本來驗收（兩個）
    _practice(conn, "相遇問題", "相向而行", IN_WEEK)
    _practice(conn, "相遇問題", "追趕問題", IN_WEEK)
    # 還沒碰的題型
    _problem(conn, "因數與倍數", "最大公因數", LAST_WEEK)

    steps = _facts(conn).next_step_candidates

    assert len(steps) == config.MAX_NEXT_STEP_CANDIDATES
    assert steps[0].kind == "practice_more"
    assert steps[0].pattern_name == "指數律"
    assert steps[0].days_since_active == 4
    assert [step.kind for step in steps[1:]] == ["accept_on_paper", "accept_on_paper"]


def test_next_step_candidates_fall_back_to_untouched_patterns(conn):
    _practice(conn, "指數", "指數律", IN_WEEK)
    _problem(conn, "指數", "科學記號", LAST_WEEK)

    steps = _facts(conn).next_step_candidates

    assert [(step.kind, step.pattern_name) for step in steps] == [
        ("accept_on_paper", "指數律"),
        ("try_pattern", "科學記號"),
    ]
    assert steps[1].days_since_active is None


def test_coverage_uses_integer_counts_without_ratios(conn):
    accepted = _practice(conn, "指數", "指數律", LAST_WEEK)
    _accept(conn, accepted, 1, LAST_WEEK)
    _practice(conn, "指數", "科學記號", IN_WEEK)
    _problem(conn, "指數", "負指數", LAST_WEEK)
    _problem(conn, "指數", "未來才加的題型", "2026-12-20T02:00:00+00:00")
    _pattern(conn, "指數", "沒有題目的題型")

    coverage = _facts(conn).coverage

    assert len(coverage) == 1
    entry = coverage[0]
    assert entry.category_name == "指數"
    assert entry.pattern_count == 3
    assert entry.accepted_pattern_count == 1
    assert entry.untouched_patterns == ["負指數"]
    assert all(
        isinstance(value, int) for value in (entry.pattern_count, entry.accepted_pattern_count)
    )


def test_facts_exclude_problem_text_and_answers(conn):
    set_id = _practice(conn, "指數", "指數律", IN_WEEK, count=2)
    _accept(conn, set_id, 1, IN_WEEK)

    dumped = _facts(conn).model_dump_json()

    assert "秘密" not in dumped
    assert "題庫題目" not in dumped


def test_no_activity_week_has_no_activity_but_keeps_coverage(conn):
    accepted = _practice(conn, "指數", "指數律", LAST_WEEK)
    _accept(conn, accepted, 1, LAST_WEEK)

    facts = _facts(conn)

    assert not facts.has_activity()
    assert facts.coverage[0].accepted_pattern_count == 1
    assert report.no_activity_report().summary == report.NO_ACTIVITY_SUMMARY


def test_stale_ignores_day_counters_but_catches_new_records(conn):
    set_id = _practice(conn, "指數", "指數律", IN_WEEK, count=2)
    saved = _facts(conn).model_dump_json()

    assert not report.is_stale(saved, _facts(conn, today=date(2026, 12, 13)))

    _accept(conn, set_id, 1, IN_WEEK)
    assert report.is_stale(saved, _facts(conn))


def _report_facts() -> ReportFacts:
    return ReportFacts.model_validate(
        {
            "week_start": "2026-12-07",
            "week_end": "2026-12-13",
            "as_of": "2026-12-11",
            "learned_patterns": [
                {"pattern_name": "分數四則運算", "category_name": "數與式", "accepted_count": 2}
            ],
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
    )


GOOD_SUMMARY = "這週練了「分數四則運算」。做得很穩。下週可以再補一組「相向而行」。"


def test_report_problems_accepts_a_good_report():
    good = ParentReport(
        summary=GOOD_SUMMARY,
        learned=["又練了分數四則運算"],
        practice_more=["相向而行需要多一點練習"],
        next_steps=["相向而行兩天沒碰，可以補一組"],
    )

    assert report.report_problems(good, _report_facts()) is None


@pytest.mark.parametrize("term", report.BANNED_REPORT_TERMS)
def test_parent_report_rejects_banned_terms(term):
    bad = ParentReport(summary=GOOD_SUMMARY, learned=[f"這週的{term}很好"])

    problem = report.report_problems(bad, _report_facts())

    assert problem is not None
    assert term in problem


def test_banned_terms_are_locked():
    assert report.BANNED_REPORT_TERMS == (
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


def test_parent_report_allows_banned_term_inside_pattern_or_category_name():
    named = ParentReport(summary=GOOD_SUMMARY, learned=["「數與式」的分數四則運算又練了一次"])

    assert report.report_problems(named, _report_facts()) is None


def test_parent_report_accepts_traditional_form_of_simplified_fact_name():
    # 題庫裡還留著簡體題型名時，模型照抄的名稱會在回覆端被轉成正體，仍要認得。
    facts = _report_facts().model_copy(
        update={
            "learned_patterns": [
                *_report_facts().learned_patterns,
                LearnedPattern(
                    pattern_name="由文字条件列方程式求解", category_name="數與式", accepted_count=1
                ),
            ]
        }
    )
    named = ParentReport(summary=GOOD_SUMMARY, learned=["這週新學會「由文字條件列方程式求解」"])

    assert report.report_problems(named, facts) is None


def test_parent_report_summary_must_have_three_to_five_sentences():
    facts = _report_facts()
    for summary in ("只有一句。", "一。二。三。四。五。六。"):
        problem = report.report_problems(ParentReport(summary=summary), facts)
        assert problem is not None
        assert "summary" in problem


def test_parent_report_rejects_more_items_than_facts():
    facts = _report_facts()
    too_many_practice = ParentReport(summary=GOOD_SUMMARY, practice_more=["一", "二"])
    too_many_steps = ParentReport(summary=GOOD_SUMMARY, next_steps=["一", "二"])

    assert "practice_more" in (report.report_problems(too_many_practice, facts) or "")
    assert "next_steps" in (report.report_problems(too_many_steps, facts) or "")


def test_parent_report_rejects_quoted_names_missing_from_facts():
    invented = ParentReport(summary="這週練了「雞兔同籠」。很好。繼續。")

    assert "雞兔同籠" in (report.report_problems(invented, _report_facts()) or "")


def test_report_facts_json_round_trips():
    facts = _report_facts()

    assert ReportFacts.model_validate(json.loads(facts.model_dump_json())) == facts
