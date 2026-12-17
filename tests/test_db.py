"""資料庫層的測試。"""

import sqlite3

import pytest

from app import db


def _problem(conn, *, image_path="data/images/a.png", problem_text="西區的菜園"):
    """建立一道有單一解題步驟的題目。"""
    category_id = db.upsert_category(conn, "分數四則運算")
    pattern_id = db.upsert_pattern(conn, category_id, "部分的部分（兩層分率）")
    return db.create_problem(
        conn,
        image_path=image_path,
        problem_text=problem_text,
        answer="7/18",
        category_id=category_id,
        pattern_id=pattern_id,
        steps=[(1, "先把農場設成 1", "1", "要有共同的 1")],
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
          VALUES ('data/images/a.png', '西區的菜園', '7/18', 1, '2026-11-25T00:00:00+00:00');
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
        problem_text="西區的菜園",
        answer="7/18",
        category_id=fractions,
        pattern_id=pattern,
        steps=[(1, "先把農場設成 1", None, "要有共同的 1")],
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
        problem_text="西區的菜園",
        answer="7/18",
        category_id=fractions,
        pattern_id=used,
        steps=[(1, "先把農場設成 1", None, "要有共同的 1")],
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
        problem_text="西區的菜園",
        answer="7/18",
        category_id=category_id,
        pattern_id=pattern_id,
        thinking_json=thinking,
        steps=[
            (1, "先把農場設成 1", "1", "要有共同的 1"),
            (2, "再算西區的果樹", None, "先問占誰的"),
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
        problem_text="西區的菜園",
        answer="7/18",
        category_id=fractions,
        pattern_id=fractions_pattern,
        steps=[(1, "先把農場設成 1", None, "要有共同的 1")],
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
        problem_text="西區的菜園",
        answer="7/18",
        category_id=source,
        pattern_id=source_pattern,
        steps=[(1, "先把農場設成 1", None, "要有共同的 1")],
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
        problem_text="西區的菜園",
        answer="7/18",
        category_id=source,
        pattern_id=source_pattern,
        steps=[(1, "先把農場設成 1", None, "要有共同的 1")],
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


def test_merge_patterns_moves_problems_and_practice_sets(conn):
    category_id = db.upsert_category(conn, "指數")
    source = db.upsert_pattern(conn, category_id, "同指數冪的比值（先約分再乘方）")
    target = db.upsert_pattern(conn, category_id, "同指數冪相除（先約底數再乘方）")
    problem_id = db.create_problem(
        conn,
        image_path="data/images/a.png",
        problem_text="計算 98^10 ÷ 49^10",
        answer="1024",
        category_id=category_id,
        pattern_id=source,
        steps=[(1, "先把 98 拆成 2×49", None, "約掉 49")],
    )
    set_id = db.create_practice_set(
        conn,
        pattern_id=source,
        category_id=category_id,
        items=[(1, "計算 100^5 ÷ 2^5", None, "50^5")],
    )

    db.merge_patterns(conn, source, target)

    assert db.get_pattern(conn, source) is None
    problem = db.get_problem(conn, problem_id)
    assert problem is not None
    assert problem["pattern_name"] == "同指數冪相除（先約底數再乘方）"
    practice = db.get_practice_set(conn, set_id)
    assert practice is not None
    assert practice["pattern_id"] == target
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_merge_patterns_adopts_source_guide_when_target_has_none(conn):
    category_id = db.upsert_category(conn, "指數")
    source = db.upsert_pattern(conn, category_id, "來源題型")
    target = db.upsert_pattern(conn, category_id, "目標題型")
    db.set_pattern_guide(conn, source, '{"recognize": "來源"}')

    db.merge_patterns(conn, source, target)

    row = db.get_pattern(conn, target)
    assert row is not None
    assert row["guide_json"] == '{"recognize": "來源"}'


def test_merge_patterns_keeps_target_guide(conn):
    category_id = db.upsert_category(conn, "指數")
    source = db.upsert_pattern(conn, category_id, "來源題型")
    target = db.upsert_pattern(conn, category_id, "目標題型")
    db.set_pattern_guide(conn, source, '{"recognize": "來源"}')
    db.set_pattern_guide(conn, target, '{"recognize": "目標"}')

    db.merge_patterns(conn, source, target)

    row = db.get_pattern(conn, target)
    assert row is not None
    assert row["guide_json"] == '{"recognize": "目標"}'


def test_merge_patterns_allows_empty_source(conn):
    category_id = db.upsert_category(conn, "指數")
    source = db.upsert_pattern(conn, category_id, "空的來源題型")
    target = db.upsert_pattern(conn, category_id, "目標題型")

    db.merge_patterns(conn, source, target)

    assert db.get_pattern(conn, source) is None
    assert db.get_pattern(conn, target) is not None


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


def _seed_practice(conn, *, pattern_name="最大公因數", category_name="因數與倍數", count=2):
    """建立一個大分類、題型與一組類題，回傳 (category_id, pattern_id, set_id)。"""
    category_id = db.upsert_category(conn, category_name)
    pattern_id = db.upsert_pattern(conn, category_id, pattern_name)
    set_id = db.create_practice_set(
        conn,
        pattern_id=pattern_id,
        category_id=category_id,
        items=[(no, f"第 {no} 題", None, str(no)) for no in range(1, count + 1)],
    )
    return category_id, pattern_id, set_id


def test_toggle_practice_item_accept_writes_and_clears(conn):
    _, _, set_id = _seed_practice(conn)

    accepted = db.toggle_practice_item_accept(conn, set_id, 1)
    assert accepted is not None
    assert accepted["item_no"] == 1
    assert accepted["accepted_at"] is not None

    cleared = db.toggle_practice_item_accept(conn, set_id, 1)
    assert cleared is not None
    assert cleared["accepted_at"] is None


def test_toggle_practice_item_accept_returns_none_for_unknown(conn):
    _, _, set_id = _seed_practice(conn)

    assert db.toggle_practice_item_accept(conn, set_id, 9) is None
    assert db.toggle_practice_item_accept(conn, 999, 1) is None


def test_list_practice_sets_is_newest_first_with_names_and_limit(conn):
    category_id = db.upsert_category(conn, "因數與倍數")
    pattern_id = db.upsert_pattern(conn, category_id, "最大公因數")
    first = db.create_practice_set(
        conn, pattern_id=pattern_id, category_id=category_id, items=[(1, "第一組", None, "1")]
    )
    second = db.create_practice_set(
        conn, pattern_id=pattern_id, category_id=category_id, items=[(1, "第二組", None, "2")]
    )

    rows = db.list_practice_sets(conn)
    limited = db.list_practice_sets(conn, limit=1)

    assert [row["id"] for row in rows] == [second, first]
    assert rows[0]["pattern_name"] == "最大公因數"
    assert rows[0]["category_name"] == "因數與倍數"
    assert rows[0]["created_at"] is not None
    assert len(limited) == 1


def test_list_practice_items_for_sets_includes_accepted_state(conn):
    _, _, set_id = _seed_practice(conn, count=3)
    db.toggle_practice_item_accept(conn, set_id, 2)

    items = db.list_practice_items_for_sets(conn, [set_id])

    assert [item["item_no"] for item in items] == [1, 2, 3]
    assert [item["accepted_at"] is not None for item in items] == [False, True, False]
    assert db.list_practice_items_for_sets(conn, []) == []


def test_init_db_adds_accepted_at_to_old_database(tmp_path):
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
        CREATE TABLE practice_set (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          type_id INTEGER NOT NULL,
          created_at TEXT NOT NULL
        );
        CREATE TABLE practice_item (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          practice_set_id INTEGER NOT NULL,
          item_no INTEGER NOT NULL,
          problem_text TEXT NOT NULL,
          tip TEXT,
          answer TEXT
        );
        INSERT INTO problem_type (name, created_at, updated_at)
          VALUES ('因數與倍數', '2026-11-25T00:00:00+00:00', '2026-11-25T00:00:00+00:00');
        INSERT INTO practice_set (type_id, created_at)
          VALUES (1, '2026-11-25T00:00:00+00:00');
        INSERT INTO practice_item (practice_set_id, item_no, problem_text, tip, answer)
          VALUES (1, 1, '求 24 與 36 的最大公因數', NULL, '12');
        """
    )
    old.commit()
    old.close()

    conn = db.connect(path)
    try:
        db.init_db(conn)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(practice_item)")}
        item = conn.execute(
            "SELECT problem_text, accepted_at FROM practice_item WHERE id = 1"
        ).fetchone()
    finally:
        conn.close()

    assert "accepted_at" in columns
    assert item is not None
    assert item["problem_text"] == "求 24 與 36 的最大公因數"
    assert item["accepted_at"] is None


def test_pattern_stats_include_acceptance(conn):
    _, pattern_id, set_id = _seed_practice(conn, count=3)
    db.toggle_practice_item_accept(conn, set_id, 1)
    db.toggle_practice_item_accept(conn, set_id, 1)
    db.toggle_practice_item_accept(conn, set_id, 2)

    stats = db.get_pattern_stats(conn, pattern_id)

    assert stats["accepted_count"] == 1
    assert stats["last_accepted_at"] is not None


def test_list_patterns_includes_acceptance_columns(conn):
    _, pattern_id, set_id = _seed_practice(conn)
    db.toggle_practice_item_accept(conn, set_id, 1)

    rows = db.list_patterns(conn, include_empty=True)

    assert len(rows) == 1
    assert rows[0]["id"] == pattern_id
    assert rows[0]["accepted_count"] == 1
    assert rows[0]["last_accepted_at"] is not None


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


OLD_PRACTICE_SCHEMA = """
    CREATE TABLE problem_type (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL UNIQUE,
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );
    CREATE TABLE practice_set (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      type_id INTEGER NOT NULL REFERENCES problem_type(id),
      created_at TEXT NOT NULL
    );
    CREATE TABLE practice_item (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      practice_set_id INTEGER NOT NULL REFERENCES practice_set(id) ON DELETE CASCADE,
      item_no INTEGER NOT NULL,
      problem_text TEXT NOT NULL,
      tip TEXT,
      answer TEXT,
      accepted_at TEXT,
      UNIQUE (practice_set_id, item_no)
    );
    INSERT INTO problem_type (name, created_at, updated_at)
      VALUES ('因數與倍數', '2026-11-25T00:00:00+00:00', '2026-11-25T00:00:00+00:00');
    INSERT INTO practice_set (type_id, created_at) VALUES (1, '2026-11-25T00:00:00+00:00');
    INSERT INTO practice_item (practice_set_id, item_no, problem_text, answer, accepted_at)
      VALUES (1, 1, '求 24 與 36 的最大公因數', '12', '2026-11-26T00:00:00+00:00'),
             (1, 2, '求 18 與 30 的最大公因數', '6', NULL);
"""


def _two_categories_with_patterns(conn):
    """建立兩個大分類各一個題型，回傳 (類別 a, 題型 a, 類別 b, 題型 b)。"""
    category_a = db.upsert_category(conn, "因數與倍數")
    pattern_a = db.upsert_pattern(conn, category_a, "最大公因數")
    category_b = db.upsert_category(conn, "指數")
    pattern_b = db.upsert_pattern(conn, category_b, "指數律")
    return category_a, pattern_a, category_b, pattern_b


def _mixed_set(conn, patterns, *, category_id):
    """建立一個多題型練習組：每個題型一題。"""
    return db.create_practice_set(
        conn,
        pattern_id=None,
        category_id=category_id,
        items=[(no, f"第 {no} 題", None, str(no), pid) for no, pid in enumerate(patterns, 1)],
    )


def test_init_db_migrates_practice_set_and_backfills_item_pattern_id(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(OLD_PRACTICE_SCHEMA)
    old.commit()
    old.close()

    conn = db.connect(path)
    try:
        db.init_db(conn)
        db.init_db(conn)
        type_column = next(
            row
            for row in conn.execute("PRAGMA table_info(practice_set)")
            if row["name"] == "type_id"
        )
        items = conn.execute(
            "SELECT item_no, pattern_id, accepted_at FROM practice_item ORDER BY item_no"
        ).fetchall()
        practice_set = db.get_practice_set(conn, 1)
        _, pattern_a, _, pattern_b = _two_categories_with_patterns(conn)
        mixed = _mixed_set(conn, [pattern_a, pattern_b], category_id=None)
        db.init_db(conn)
        mixed_row = db.get_practice_set(conn, mixed)
        mixed_items = db.list_practice_items(conn, mixed)
        foreign_key_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
    finally:
        conn.close()

    assert type_column["notnull"] == 0
    assert practice_set is not None
    assert practice_set["pattern_id"] is not None
    assert [item["pattern_id"] for item in items] == [practice_set["pattern_id"]] * 2
    assert items[0]["accepted_at"] == "2026-11-26T00:00:00+00:00"
    assert mixed_row["pattern_id"] is None
    assert mixed_row["type_id"] is None
    assert [item["pattern_id"] for item in mixed_items] == [pattern_a, pattern_b]
    assert foreign_key_errors == []


def test_create_practice_set_supports_multi_pattern_same_and_cross_category(conn):
    category_a, pattern_a, _, pattern_b = _two_categories_with_patterns(conn)
    pattern_a2 = db.upsert_pattern(conn, category_a, "最小公倍數")
    db.set_pattern_guide(conn, pattern_a2, '{"recognize": "公倍數"}')

    same = _mixed_set(conn, [pattern_a, pattern_a2], category_id=category_a)
    cross = _mixed_set(conn, [pattern_a, pattern_b], category_id=None)

    same_row = db.get_practice_set(conn, same)
    cross_row = db.get_practice_set(conn, cross)
    items = db.list_practice_items_for_sets(conn, [same, cross])
    assert same_row["pattern_id"] is None
    assert same_row["type_id"] == category_a
    assert cross_row["type_id"] is None
    assert [(item["pattern_name"], item["category_name"]) for item in items] == [
        ("最大公因數", "因數與倍數"),
        ("最小公倍數", "因數與倍數"),
        ("最大公因數", "因數與倍數"),
        ("指數律", "指數"),
    ]
    assert items[1]["pattern_guide_json"] == '{"recognize": "公倍數"}'
    assert db.list_practice_items(conn, cross)[1]["pattern_name"] == "指數律"


def test_create_practice_set_fills_item_pattern_from_set_for_four_column_items(conn):
    _, pattern_id, set_id = _seed_practice(conn)

    items = db.list_practice_items(conn, set_id)

    assert [item["pattern_id"] for item in items] == [pattern_id, pattern_id]


def test_pattern_stats_and_list_patterns_count_multi_pattern_sets_by_item(conn):
    category_a, pattern_a, _, pattern_b = _two_categories_with_patterns(conn)
    single = db.create_practice_set(
        conn,
        pattern_id=pattern_a,
        category_id=category_a,
        items=[(1, "單題型一", None, "1"), (2, "單題型二", None, "2")],
    )
    mixed = db.create_practice_set(
        conn,
        pattern_id=None,
        category_id=None,
        items=[
            (1, "混合一", None, "1", pattern_a),
            (2, "混合二", None, "2", pattern_a),
            (3, "混合三", None, "3", pattern_b),
        ],
    )
    db.toggle_practice_item_accept(conn, single, 1)
    db.toggle_practice_item_accept(conn, mixed, 1)
    db.toggle_practice_item_accept(conn, mixed, 3)

    stats_a = db.get_pattern_stats(conn, pattern_a)
    stats_b = db.get_pattern_stats(conn, pattern_b)
    rows = {row["id"]: row for row in db.list_patterns(conn, include_empty=True)}

    assert stats_a["practice_set_count"] == 2
    assert stats_a["generated_today_count"] == 2
    assert stats_a["accepted_count"] == 2
    assert stats_b["practice_set_count"] == 1
    assert stats_b["accepted_count"] == 1
    assert stats_b["last_generated_at"] is not None
    assert stats_b["last_accepted_at"] is not None
    for pattern_id, stats in ((pattern_a, stats_a), (pattern_b, stats_b)):
        for column in stats.keys():  # noqa: SIM118
            assert rows[pattern_id][column] == stats[column]


def test_pattern_stats_are_empty_for_pattern_without_practice(conn):
    _, pattern_a, _, pattern_b = _two_categories_with_patterns(conn)
    _mixed_set(conn, [pattern_a], category_id=None)

    stats = db.get_pattern_stats(conn, pattern_b)

    assert stats["practice_set_count"] == 0
    assert stats["last_generated_at"] is None
    assert stats["accepted_count"] == 0


def test_merge_patterns_updates_practice_item_pattern_id_in_mixed_sets(conn):
    category_a, pattern_a, _, pattern_b = _two_categories_with_patterns(conn)
    pattern_a2 = db.upsert_pattern(conn, category_a, "最小公倍數")
    mixed = db.create_practice_set(
        conn,
        pattern_id=None,
        category_id=None,
        items=[(1, "甲", None, "1", pattern_a2), (2, "乙", None, "2", pattern_b)],
    )
    db.toggle_practice_item_accept(conn, mixed, 1)

    db.merge_patterns(conn, pattern_a2, pattern_a)

    items = db.list_practice_items(conn, mixed)
    stats = db.get_pattern_stats(conn, pattern_a)
    assert [item["pattern_id"] for item in items] == [pattern_a, pattern_b]
    assert stats["practice_set_count"] == 1
    assert stats["accepted_count"] == 1
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_move_pattern_updates_mixed_practice_sets_and_items(conn):
    category_a, pattern_a, category_b, pattern_b = _two_categories_with_patterns(conn)
    pattern_a2 = db.upsert_pattern(conn, category_a, "最小公倍數")
    same = _mixed_set(conn, [pattern_a, pattern_a2], category_id=category_a)

    db.move_pattern(conn, pattern_a2, category_b)

    assert db.get_practice_set(conn, same)["type_id"] is None
    assert [row["category_name"] for row in db.list_practice_items(conn, same)] == [
        "因數與倍數",
        "指數",
    ]
    cross = _mixed_set(conn, [pattern_a, pattern_b], category_id=None)

    db.move_pattern(conn, pattern_a, category_b)

    assert db.get_practice_set(conn, cross)["type_id"] == category_b
    assert db.get_practice_set(conn, same)["type_id"] == category_b
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_move_pattern_same_name_merge_updates_practice_items(conn):
    _, pattern_a, category_b, pattern_b = _two_categories_with_patterns(conn)
    same_name = db.upsert_pattern(conn, category_b, "最大公因數")
    mixed = _mixed_set(conn, [pattern_a, pattern_b], category_id=None)

    moved = db.move_pattern(conn, pattern_a, category_b)

    assert moved == same_name
    assert db.get_pattern(conn, pattern_a) is None
    assert [item["pattern_id"] for item in db.list_practice_items(conn, mixed)] == [
        same_name,
        pattern_b,
    ]
    assert db.get_practice_set(conn, mixed)["type_id"] == category_b
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_merge_categories_updates_practice_items_and_mixed_sets(conn):
    category_a, pattern_a, category_b, pattern_b = _two_categories_with_patterns(conn)
    same_name = db.upsert_pattern(conn, category_b, "最大公因數")
    single = db.create_practice_set(
        conn, pattern_id=pattern_a, category_id=category_a, items=[(1, "單", None, "1")]
    )
    cross = _mixed_set(conn, [pattern_a, pattern_b], category_id=None)

    db.merge_categories(conn, category_a, category_b)

    assert db.get_practice_set(conn, single)["pattern_id"] == same_name
    assert db.get_practice_set(conn, single)["type_id"] == category_b
    assert [item["pattern_id"] for item in db.list_practice_items(conn, single)] == [same_name]
    assert db.get_practice_set(conn, cross)["type_id"] == category_b
    assert [item["pattern_id"] for item in db.list_practice_items(conn, cross)] == [
        same_name,
        pattern_b,
    ]
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_practice_item_redo_and_assist_columns_migrate_with_zero_default(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(
        """
        CREATE TABLE practice_set (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          type_id INTEGER,
          pattern_id INTEGER,
          created_at TEXT NOT NULL
        );
        CREATE TABLE practice_item (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          practice_set_id INTEGER NOT NULL,
          item_no INTEGER NOT NULL,
          problem_text TEXT NOT NULL,
          tip TEXT,
          answer TEXT,
          accepted_at TEXT,
          pattern_id INTEGER
        );
        INSERT INTO practice_set (type_id, pattern_id, created_at)
          VALUES (NULL, NULL, '2026-12-01T00:00:00+00:00');
        INSERT INTO practice_item (practice_set_id, item_no, problem_text, tip, answer, accepted_at)
          VALUES (1, 1, '求 24 與 36 的最大公因數', '先分解', '12', '2026-12-02T00:00:00+00:00');
        """
    )
    old.commit()
    old.close()

    conn = db.connect(path)
    try:
        db.init_db(conn)
        item = conn.execute("SELECT * FROM practice_item WHERE id = 1").fetchone()
    finally:
        conn.close()

    assert item["redo_count"] == 0
    assert item["assisted"] == 0
    assert item["problem_text"] == "求 24 與 36 的最大公因數"
    assert item["tip"] == "先分解"
    assert item["accepted_at"] == "2026-12-02T00:00:00+00:00"


def test_practice_item_redo_count_never_goes_below_zero(conn):
    _, _, set_id = _seed_practice(conn)

    assert db.change_practice_item_redo(conn, set_id, 1, 1)["redo_count"] == 1
    assert db.change_practice_item_redo(conn, set_id, 1, 1)["redo_count"] == 2
    assert db.change_practice_item_redo(conn, set_id, 1, -1)["redo_count"] == 1
    assert db.change_practice_item_redo(conn, set_id, 1, -1)["redo_count"] == 0
    assert db.change_practice_item_redo(conn, set_id, 1, -1)["redo_count"] == 0
    assert db.change_practice_item_redo(conn, set_id, 9, 1) is None


def test_practice_item_assist_toggles(conn):
    _, _, set_id = _seed_practice(conn)

    assert db.toggle_practice_item_assist(conn, set_id, 1)["assisted"] == 1
    assert db.toggle_practice_item_assist(conn, set_id, 1)["assisted"] == 0
    assert db.toggle_practice_item_assist(conn, 999, 1) is None


def test_unaccept_keeps_redo_count_and_assist(conn):
    _, _, set_id = _seed_practice(conn)
    db.change_practice_item_redo(conn, set_id, 1, 1)
    db.toggle_practice_item_assist(conn, set_id, 1)

    db.toggle_practice_item_accept(conn, set_id, 1)
    db.toggle_practice_item_accept(conn, set_id, 1)

    item = db.list_practice_items_for_sets(conn, [set_id])[0]
    assert item["accepted_at"] is None
    assert item["redo_count"] == 1
    assert item["assisted"] == 1


def test_save_parent_report_overwrites_the_same_week(conn):
    db.save_parent_report(conn, "2026-12-07", '{"a": 1}', '{"summary": "一"}')
    db.save_parent_report(conn, "2026-12-07", '{"a": 2}', '{"summary": "二"}')

    saved = db.get_parent_report(conn, "2026-12-07")
    assert saved["facts_json"] == '{"a": 2}'
    assert saved["report_json"] == '{"summary": "二"}'
    assert db.get_parent_report(conn, "2026-11-30") is None


def test_figure_json_columns_migrate_null_for_old_rows(tmp_path):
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
        CREATE TABLE practice_set (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          type_id INTEGER,
          pattern_id INTEGER,
          created_at TEXT NOT NULL
        );
        CREATE TABLE practice_item (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          practice_set_id INTEGER NOT NULL,
          item_no INTEGER NOT NULL,
          problem_text TEXT NOT NULL,
          tip TEXT,
          answer TEXT,
          accepted_at TEXT
        );
        INSERT INTO problem_type (name, created_at, updated_at)
          VALUES ('分數四則運算', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00');
        INSERT INTO problem (image_path, problem_text, answer, type_id, created_at)
          VALUES ('data/images/a.png', '舊題目', '7/18', 1, '2026-12-01T00:00:00+00:00');
        INSERT INTO practice_set (type_id, pattern_id, created_at)
          VALUES (NULL, NULL, '2026-12-01T00:00:00+00:00');
        INSERT INTO practice_item (practice_set_id, item_no, problem_text, tip, answer)
          VALUES (1, 1, '舊類題', '想一想', '12');
        """
    )
    old.commit()
    old.close()

    conn = db.connect(path)
    try:
        db.init_db(conn)
        problem = conn.execute("SELECT * FROM problem WHERE id = 1").fetchone()
        item = conn.execute("SELECT * FROM practice_item WHERE id = 1").fetchone()
    finally:
        conn.close()

    assert problem["figure_json"] is None
    assert item["figure_json"] is None


def test_figure_json_round_trips_practice_item_and_problem(conn):
    figure_json = '{"points":[{"id":"A","x":0,"y":0}],"polygons":[],"edge_labels":[]}'
    category_id = db.upsert_category(conn, "幾何")
    pattern_id = db.upsert_pattern(conn, category_id, "面積")
    problem_id = db.create_problem(
        conn,
        image_path="data/images/a.png",
        problem_text="求面積",
        answer="12",
        category_id=category_id,
        pattern_id=pattern_id,
        steps=[(1, "長乘寬", "3 \\times 4", "公式")],
        figure_json=figure_json,
    )
    set_id = db.create_practice_set(
        conn,
        pattern_id=pattern_id,
        category_id=category_id,
        items=[(1, "求長方形面積", "想一想", "12", pattern_id, figure_json)],
    )

    problem = conn.execute("SELECT figure_json FROM problem WHERE id = ?", (problem_id,)).fetchone()
    items = db.list_practice_items_for_sets(conn, [set_id])
    detail = db.get_practice_item(conn, set_id, 1)

    assert problem["figure_json"] == figure_json
    assert items[0]["figure_json"] == figure_json
    assert detail is not None
    assert detail["problem_text"] == "求長方形面積"
