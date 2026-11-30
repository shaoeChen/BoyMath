"""資料庫層的測試。"""

import sqlite3

import pytest

from app import db


def _problem(conn, *, image_path="data/images/a.png", problem_text="南半球的海洋"):
    """建立一道有單一解題步驟的題目。"""
    category_id = db.upsert_category(conn, "分數四則運算")
    pattern_id = db.upsert_pattern(conn, category_id, "部分的部分（兩層分率）")
    return db.create_problem(
        conn,
        image_path=image_path,
        problem_text=problem_text,
        answer="7/16",
        category_id=category_id,
        pattern_id=pattern_id,
        steps=[(1, "先把地球設成 1", "1", "要有共同的 1")],
    )


def test_creates_tables(conn):
    names = {
        row["name"]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    }
    assert {
        "problem_type",
        "pattern",
        "problem",
        "solution_step",
        "practice_set",
        "practice_item",
        "agent_call",
        "app_log",
    } <= names


def test_init_db_moves_old_problems_to_a_default_pattern(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(
        """
        CREATE TABLE problem_type (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL UNIQUE,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );
        CREATE TABLE problem (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          image_path TEXT NOT NULL,
          problem_text TEXT NOT NULL,
          answer TEXT NOT NULL,
          type_id INTEGER NOT NULL,
          created_at TEXT NOT NULL
        );
        CREATE TABLE solution_step (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          problem_id INTEGER NOT NULL,
          step_no INTEGER NOT NULL,
          say TEXT NOT NULL,
          math TEXT,
          UNIQUE (problem_id, step_no)
        );
        CREATE TABLE practice_set (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          type_id INTEGER NOT NULL,
          created_at TEXT NOT NULL
        );
        INSERT INTO problem_type (name, created_at, updated_at)
          VALUES ('分數四則運算', '2026-11-25T00:00:00+00:00', '2026-11-25T00:00:00+00:00');
        INSERT INTO problem (image_path, problem_text, answer, type_id, created_at)
          VALUES ('data/images/a.png', '南半球的海洋', '7/16', 1, '2026-11-25T00:00:00+00:00');
        """
    )
    old.commit()
    old.close()

    conn = db.connect(path)
    try:
        db.init_db(conn)
        db.init_db(conn)
        problem = conn.execute("SELECT pattern_id FROM problem WHERE id = 1").fetchone()
        pattern = conn.execute("SELECT name, category_id FROM pattern").fetchone()
        columns = {
            table: {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            for table in ("problem", "practice_set")
        }
    finally:
        conn.close()

    assert "pattern_id" in columns["problem"]
    assert "pattern_id" in columns["practice_set"]
    assert problem is not None
    assert problem["pattern_id"] is not None
    assert pattern is not None
    assert pattern["name"] == "未分類題型"
    assert pattern["category_id"] == 1


def test_upsert_category_reuses_same_name(conn):
    first = db.upsert_category(conn, "分數四則運算")
    second = db.upsert_category(conn, "分數四則運算")
    assert first == second


def test_upsert_pattern_is_scoped_to_category(conn):
    fractions = db.upsert_category(conn, "分數四則運算")
    factors = db.upsert_category(conn, "因數與倍數")

    a = db.upsert_pattern(conn, fractions, "未分類題型")
    b = db.upsert_pattern(conn, factors, "未分類題型")
    again = db.upsert_pattern(conn, fractions, "未分類題型")

    assert a != b
    assert a == again


def test_list_categories_counts_patterns_and_problems(conn):
    fractions = db.upsert_category(conn, "分數四則運算")
    db.upsert_category(conn, "因數與倍數")
    pattern = db.upsert_pattern(conn, fractions, "部分的部分（兩層分率）")
    db.create_problem(
        conn,
        image_path="data/images/a.png",
        problem_text="南半球的海洋",
        answer="7/16",
        category_id=fractions,
        pattern_id=pattern,
        steps=[(1, "先把地球設成 1", None, "要有共同的 1")],
    )

    rows = {row["name"]: row for row in db.list_categories(conn)}

    assert rows["分數四則運算"]["pattern_count"] == 1
    assert rows["分數四則運算"]["problem_count"] == 1
    assert rows["因數與倍數"]["pattern_count"] == 0
    assert rows["因數與倍數"]["problem_count"] == 0


def test_list_patterns_only_returns_patterns_with_problems(conn):
    fractions = db.upsert_category(conn, "分數四則運算")
    used = db.upsert_pattern(conn, fractions, "部分的部分（兩層分率）")
    db.upsert_pattern(conn, fractions, "空的題型")
    db.create_problem(
        conn,
        image_path="data/images/a.png",
        problem_text="南半球的海洋",
        answer="7/16",
        category_id=fractions,
        pattern_id=used,
        steps=[(1, "先把地球設成 1", None, "要有共同的 1")],
    )

    rows = db.list_patterns(conn)

    assert [row["name"] for row in rows] == ["部分的部分（兩層分率）"]
    assert rows[0]["category_name"] == "分數四則運算"
    assert rows[0]["problem_count"] == 1


def test_create_problem_stores_steps_thinking_and_why(conn):
    category_id = db.upsert_category(conn, "分數四則運算")
    pattern_id = db.upsert_pattern(conn, category_id, "部分的部分（兩層分率）")
    thinking = '{"key_move": "先定全體", "questions": []}'
    problem_id = db.create_problem(
        conn,
        image_path="data/images/a.png",
        problem_text="南半球的海洋",
        answer="7/16",
        category_id=category_id,
        pattern_id=pattern_id,
        thinking_json=thinking,
        steps=[
            (1, "先把地球設成 1", "1", "要有共同的 1"),
            (2, "再算南半球的陸地", None, "先問占誰的"),
        ],
    )

    row = db.get_problem(conn, problem_id)
    steps = db.get_steps(conn, problem_id)

    assert row is not None
    assert row["category_name"] == "分數四則運算"
    assert row["pattern_name"] == "部分的部分（兩層分率）"
    assert row["thinking_json"] == thinking
    assert [step["step_no"] for step in steps] == [1, 2]
    assert steps[1]["why"] == "先問占誰的"


def test_set_problem_pattern_moves_category_and_pattern(conn):
    fractions = db.upsert_category(conn, "分數四則運算")
    fractions_pattern = db.upsert_pattern(conn, fractions, "部分的部分（兩層分率）")
    factors = db.upsert_category(conn, "因數與倍數")
    factors_pattern = db.upsert_pattern(conn, factors, "最大公因數")
    problem_id = db.create_problem(
        conn,
        image_path="data/images/a.png",
        problem_text="南半球的海洋",
        answer="7/16",
        category_id=fractions,
        pattern_id=fractions_pattern,
        steps=[(1, "先把地球設成 1", None, "要有共同的 1")],
    )

    db.set_problem_pattern(conn, problem_id, factors_pattern, factors)

    row = db.get_problem(conn, problem_id)
    assert row is not None
    assert row["category_name"] == "因數與倍數"
    assert row["pattern_name"] == "最大公因數"


def test_set_pattern_guide_stores_json(conn):
    category_id = db.upsert_category(conn, "分數四則運算")
    pattern_id = db.upsert_pattern(conn, category_id, "部分的部分（兩層分率）")
    guide = '{"recognize": "看到兩層分率。"}'

    db.set_pattern_guide(conn, pattern_id, guide)
    row = db.get_pattern(conn, pattern_id)

    assert row is not None
    assert row["guide_json"] == guide


def test_rename_pattern_changes_name(conn):
    category_id = db.upsert_category(conn, "分數四則運算")
    pattern_id = db.upsert_pattern(conn, category_id, "未分類題型")

    db.rename_pattern(conn, pattern_id, "部分的部分（兩層分率）")
    row = db.get_pattern(conn, pattern_id)

    assert row is not None
    assert row["name"] == "部分的部分（兩層分率）"


def test_merge_categories_moves_patterns_and_problems(conn):
    source = db.upsert_category(conn, "分數四則運算")
    target = db.upsert_category(conn, "分數四則運算（分數素養題）")
    source_pattern = db.upsert_pattern(conn, source, "部分的部分（兩層分率）")
    target_pattern = db.upsert_pattern(conn, target, "最大公因數")
    problem_id = db.create_problem(
        conn,
        image_path="data/images/a.png",
        problem_text="南半球的海洋",
        answer="7/16",
        category_id=source,
        pattern_id=source_pattern,
        steps=[(1, "先把地球設成 1", None, "要有共同的 1")],
    )

    db.merge_categories(conn, source, target)

    assert db.get_category(conn, source) is None
    problem = db.get_problem(conn, problem_id)
    assert problem is not None
    assert problem["category_name"] == "分數四則運算（分數素養題）"
    assert problem["pattern_name"] == "部分的部分（兩層分率）"
    patterns = {row["name"] for row in db.list_patterns_by_category(conn, target)}
    assert patterns == {"部分的部分（兩層分率）", "最大公因數"}
    assert db.get_pattern(conn, target_pattern) is not None


def test_merge_categories_merges_same_name_patterns(conn):
    source = db.upsert_category(conn, "分數四則運算")
    target = db.upsert_category(conn, "分數四則運算（分數素養題）")
    source_pattern = db.upsert_pattern(conn, source, "未分類題型")
    target_pattern = db.upsert_pattern(conn, target, "未分類題型")
    db.set_pattern_guide(conn, source_pattern, '{"recognize": "來源"}')
    db.create_problem(
        conn,
        image_path="data/images/a.png",
        problem_text="南半球的海洋",
        answer="7/16",
        category_id=source,
        pattern_id=source_pattern,
        steps=[(1, "先把地球設成 1", None, "要有共同的 1")],
    )

    db.merge_categories(conn, source, target)

    patterns = db.list_patterns_by_category(conn, target)
    assert len(patterns) == 1
    assert patterns[0]["id"] == target_pattern
    assert patterns[0]["problem_count"] == 1
    assert patterns[0]["guide_json"] == '{"recognize": "來源"}'


def test_merge_categories_keeps_target_guide(conn):
    source = db.upsert_category(conn, "A")
    target = db.upsert_category(conn, "B")
    source_pattern = db.upsert_pattern(conn, source, "同一個題型")
    target_pattern = db.upsert_pattern(conn, target, "同一個題型")
    db.set_pattern_guide(conn, source_pattern, '{"recognize": "來源"}')
    db.set_pattern_guide(conn, target_pattern, '{"recognize": "目標"}')

    db.merge_categories(conn, source, target)

    patterns = db.list_patterns_by_category(conn, target)
    assert len(patterns) == 1
    assert patterns[0]["guide_json"] == '{"recognize": "目標"}'


def test_create_practice_set_stores_pattern(conn):
    category_id = db.upsert_category(conn, "因數與倍數")
    pattern_id = db.upsert_pattern(conn, category_id, "最大公因數")

    set_id = db.create_practice_set(
        conn,
        pattern_id=pattern_id,
        category_id=category_id,
        items=[
            (1, "求 24 與 36 的最大公因數", "先質因數分解", "12"),
            (2, "求 18 與 30 的最大公因數", None, "6"),
        ],
    )

    row = db.get_practice_set(conn, set_id)
    items = db.list_practice_items(conn, set_id)

    assert row is not None
    assert row["pattern_id"] == pattern_id
    assert row["type_id"] == category_id
    assert [item["item_no"] for item in items] == [1, 2]
    assert items[0]["tip"] == "先質因數分解"


def test_get_practice_item_finds_the_item(conn):
    category_id = db.upsert_category(conn, "因數與倍數")
    pattern_id = db.upsert_pattern(conn, category_id, "最大公因數")
    set_id = db.create_practice_set(
        conn,
        pattern_id=pattern_id,
        category_id=category_id,
        items=[(1, "求 24 與 36 的最大公因數", None, "12")],
    )

    row = db.get_practice_item(conn, set_id, 1)

    assert row is not None
    assert row["problem_text"] == "求 24 與 36 的最大公因數"
    assert row["answer"] == "12"


def test_get_practice_item_returns_none_for_unknown_number(conn):
    category_id = db.upsert_category(conn, "因數與倍數")
    pattern_id = db.upsert_pattern(conn, category_id, "最大公因數")
    set_id = db.create_practice_set(
        conn,
        pattern_id=pattern_id,
        category_id=category_id,
        items=[(1, "求 24 與 36 的最大公因數", None, "12")],
    )

    assert db.get_practice_item(conn, set_id, 9) is None


def test_write_agent_call_records_failure(conn):
    call_id = db.write_agent_call(
        conn,
        kind="solve_problem",
        model="zai/glm-5.3-flash",
        prompt="這題怎麼解",
        raw_output="",
        ok=False,
        error="格式不對",
        duration_ms=1200,
    )

    row = conn.execute("SELECT * FROM agent_call WHERE id = ?", (call_id,)).fetchone()

    assert row["ok"] == 0
    assert row["error"] == "格式不對"


def test_write_log_keeps_detail(conn):
    log_id = db.write_log(conn, level="error", event="solve_failed", detail="兩次驗證都失敗")

    row = conn.execute("SELECT * FROM app_log WHERE id = ?", (log_id,)).fetchone()

    assert row["level"] == "error"
    assert row["event"] == "solve_failed"


def test_delete_problem_removes_problem_and_steps(conn):
    problem_id = _problem(conn)

    db.delete_problem(conn, problem_id)

    assert db.get_problem(conn, problem_id) is None
    assert db.get_steps(conn, problem_id) == []


def test_delete_problem_returns_image_path(conn):
    problem_id = _problem(conn, image_path="data/images/keep.png")

    assert db.delete_problem(conn, problem_id) == "data/images/keep.png"


def test_delete_problem_returns_none_for_unknown_problem(conn):
    assert db.delete_problem(conn, 999) is None


def test_delete_problem_keeps_other_problems_intact(conn):
    first = _problem(conn, image_path="data/images/a.png", problem_text="第一題")
    second = _problem(conn, image_path="data/images/b.png", problem_text="第二題")

    db.delete_problem(conn, first)

    assert db.get_problem(conn, second) is not None
    assert [step["step_no"] for step in db.get_steps(conn, second)] == [1]


def test_rename_category_keeps_patterns_and_problems(conn):
    problem_id = _problem(conn)
    category_id = conn.execute("SELECT id FROM problem_type").fetchone()["id"]
    pattern_before = conn.execute("SELECT id, category_id FROM pattern").fetchone()

    db.rename_category(conn, category_id, "分數的運算")

    pattern_after = conn.execute("SELECT id, category_id FROM pattern").fetchone()
    problem = db.get_problem(conn, problem_id)
    assert db.get_category(conn, category_id)["name"] == "分數的運算"
    assert dict(pattern_after) == dict(pattern_before)
    assert problem["type_id"] == category_id
    assert problem["category_name"] == "分數的運算"


def test_rename_category_rejects_duplicate_name(conn):
    db.upsert_category(conn, "分數四則運算")
    other = db.upsert_category(conn, "因數與倍數")

    with pytest.raises(sqlite3.IntegrityError):
        db.rename_category(conn, other, "分數四則運算")

    assert db.get_category(conn, other)["name"] == "因數與倍數"


def test_move_pattern_moves_problems_and_practice_sets(conn):
    source = db.upsert_category(conn, "因數與倍數")
    target = db.upsert_category(conn, "公因數與公倍數")
    pattern_id = db.upsert_pattern(conn, source, "最大公因數")
    problem_id = db.create_problem(
        conn,
        image_path="data/images/a.png",
        problem_text="求 36 與 48 的最大公因數",
        answer="12",
        category_id=source,
        pattern_id=pattern_id,
        steps=[(1, "先把兩數分解", "36 = 2^2 \\times 3^2", None)],
    )
    set_id = db.create_practice_set(
        conn,
        pattern_id=pattern_id,
        category_id=source,
        items=[(1, "求 24 與 36 的最大公因數", None, "12")],
    )

    moved_id = db.move_pattern(conn, pattern_id, target)

    practice_set = db.get_practice_set(conn, set_id)
    assert moved_id == pattern_id
    assert db.get_pattern(conn, pattern_id)["category_id"] == target
    assert db.get_problem(conn, problem_id)["type_id"] == target
    assert practice_set["type_id"] == target
    assert practice_set["pattern_id"] == pattern_id


def test_move_pattern_merges_into_same_name_pattern(conn):
    source = db.upsert_category(conn, "因數與倍數")
    target = db.upsert_category(conn, "公因數與公倍數")
    source_pattern = db.upsert_pattern(conn, source, "最大公因數")
    target_pattern = db.upsert_pattern(conn, target, "最大公因數")
    db.set_pattern_guide(conn, target_pattern, '{"recognize": "目標"}')
    problem_id = db.create_problem(
        conn,
        image_path="data/images/a.png",
        problem_text="求 36 與 48 的最大公因數",
        answer="12",
        category_id=source,
        pattern_id=source_pattern,
        steps=[(1, "先把兩數分解", None, None)],
    )

    moved_id = db.move_pattern(conn, source_pattern, target)

    assert moved_id == target_pattern
    assert db.get_pattern(conn, source_pattern) is None
    assert db.get_problem(conn, problem_id)["pattern_id"] == target_pattern
    assert db.get_pattern(conn, target_pattern)["guide_json"] == '{"recognize": "目標"}'


def test_move_pattern_copies_guide_when_target_has_none(conn):
    source = db.upsert_category(conn, "因數與倍數")
    target = db.upsert_category(conn, "公因數與公倍數")
    source_pattern = db.upsert_pattern(conn, source, "最大公因數")
    target_pattern = db.upsert_pattern(conn, target, "最大公因數")
    db.set_pattern_guide(conn, source_pattern, '{"recognize": "來源"}')

    db.move_pattern(conn, source_pattern, target)

    assert db.get_pattern(conn, target_pattern)["guide_json"] == '{"recognize": "來源"}'
