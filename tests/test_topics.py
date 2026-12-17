"""把自由命名收斂到既有大分類與題型的測試。"""

from app import db, topics


def _categories(conn):
    """建立整理後的四個主題桶，回傳名稱到 id 的對照。"""
    names = ["指數", "科學記號", "因數與倍數", "分數四則運算"]
    return {name: db.upsert_category(conn, name) for name in names}


def test_normalize_collapses_space_and_converts_fullwidth_brackets():
    assert topics.normalize("  指數律（次方運算）  ") == "指數律(次方運算)"
    assert topics.normalize("指數律　（次方運算）") == "指數律 (次方運算)"
    assert topics.normalize("") == ""


def test_match_category_exact_and_alias():
    names = ["指數", "科學記號", "因數與倍數", "分數四則運算"]

    assert topics.match_category("科學記號", names) == "科學記號"
    assert topics.match_category("指數律（次方運算）", names) == "指數"
    assert topics.match_category("最大公因數", names) == "因數與倍數"
    assert topics.match_category("分數四則運算（分數素養題）", names) == "分數四則運算"


def test_match_category_uses_unique_fuzzy_match():
    names = ["指數", "科學記號", "因數與倍數", "分數四則運算"]

    assert topics.match_category("分數四則運算素養", names) == "分數四則運算"
    assert topics.match_category("完全不相干", names) is None


def test_match_category_tie_returns_none():
    assert topics.match_category("甲乙", ["甲乙丙", "甲乙丁"]) is None


def test_resolve_category_returns_id_and_name(conn):
    ids = _categories(conn)

    assert topics.resolve_category(conn, "指數律（冪的運算）") == (ids["指數"], "指數")
    assert topics.resolve_category(conn, "科學記號") == (ids["科學記號"], "科學記號")


def test_resolve_category_unknown_goes_to_other(conn):
    _categories(conn)

    other_id, other_name = topics.resolve_category(conn, "不存在的主題")
    again_id, again_name = topics.resolve_category(conn, "也不存在")

    assert (other_id, other_name) == (again_id, again_name)
    assert other_name == topics.OTHER_CATEGORY
    names = {row["name"] for row in db.list_categories(conn)}
    assert "不存在的主題" not in names
    assert names == {"指數", "科學記號", "因數與倍數", "分數四則運算", "其他"}


def test_resolve_category_empty_name_goes_to_other(conn):
    _categories(conn)

    category_id, name = topics.resolve_category(conn, "   ")

    assert name == topics.OTHER_CATEGORY
    assert db.get_category(conn, category_id)["name"] == topics.OTHER_CATEGORY


def test_resolve_pattern_reuses_normalized_name(conn):
    category_id = db.upsert_category(conn, "指數")
    existing = db.upsert_pattern(conn, category_id, "同指數冪的比值（先約分再乘方）")

    assert topics.resolve_pattern(conn, category_id, "同指數冪的比值(先約分再乘方)") == existing
    assert db.get_pattern(conn, existing)["name"] == "同指數冪的比值（先約分再乘方）"


def test_resolve_pattern_creates_new_pattern(conn):
    category_id = db.upsert_category(conn, "指數")

    pattern_id = topics.resolve_pattern(conn, category_id, "新的題型")

    assert db.get_pattern(conn, pattern_id)["name"] == "新的題型"
    assert len(db.list_patterns_by_category(conn, category_id)) == 1


def test_resolve_pattern_does_not_fuzzy_merge(conn):
    category_id = db.upsert_category(conn, "指數")
    existing = db.upsert_pattern(conn, category_id, "三角形內角和")

    new_id = topics.resolve_pattern(conn, category_id, "三角形內角")

    assert new_id != existing
    assert len(db.list_patterns_by_category(conn, category_id)) == 2


def test_resolve_pattern_is_scoped_to_category(conn):
    exponent = db.upsert_category(conn, "指數")
    factors = db.upsert_category(conn, "因數與倍數")

    first = topics.resolve_pattern(conn, exponent, "共同題型")
    second = topics.resolve_pattern(conn, factors, "共同題型")

    assert first != second


def test_known_categories_lists_every_category_with_its_patterns(conn):
    db.upsert_category(conn, "其他")
    factors = db.upsert_category(conn, "因數與倍數")
    db.upsert_pattern(conn, factors, "最大公因數")
    db.upsert_pattern(conn, factors, "最小公倍數")
    db.upsert_category(conn, "指數")

    assert topics.known_categories(conn) == [
        ("其他", []),
        ("因數與倍數", ["最大公因數", "最小公倍數"]),
        ("指數", []),
    ]


def test_known_categories_on_empty_db(conn):
    assert topics.known_categories(conn) == []


def test_normalize_converts_simplified_to_traditional():
    assert topics.normalize("由文字条件列方程式求解") == "由文字條件列方程式求解"
    assert topics.normalize("台灣只出一題") == "台灣只出一題"


def test_resolve_pattern_reuses_traditional_pattern_for_simplified_name(conn):
    category_id = db.upsert_category(conn, "一元一次方程式")
    existing = db.upsert_pattern(conn, category_id, "由文字條件列方程式求解")

    assert topics.resolve_pattern(conn, category_id, "由文字条件列方程式求解") == existing
    assert len(db.list_patterns_by_category(conn, category_id)) == 1


def test_resolve_pattern_reuses_traditional_pattern_for_mixed_name(conn):
    category_id = db.upsert_category(conn, "一元一次方程式")
    existing = db.upsert_pattern(conn, category_id, "一元一次方程式應用題（年齡問題）")

    assert topics.resolve_pattern(conn, category_id, "一元一次方程式应用題（年龄問題）") == existing
    assert len(db.list_patterns_by_category(conn, category_id)) == 1


def test_resolve_pattern_traditional_name_is_unaffected(conn):
    category_id = db.upsert_category(conn, "因數與倍數")
    existing = db.upsert_pattern(conn, category_id, "只看末位數判斷倍數")

    assert topics.resolve_pattern(conn, category_id, "只看末位數判斷倍數") == existing
    assert db.get_pattern(conn, existing)["name"] == "只看末位數判斷倍數"


def test_resolve_pattern_stores_new_simplified_name_as_traditional(conn):
    category_id = db.upsert_category(conn, "數列")

    pattern_id = topics.resolve_pattern(conn, category_id, "等差数列求和")

    assert db.get_pattern(conn, pattern_id)["name"] == "等差數列求和"


def test_resolve_category_matches_simplified_category_name(conn):
    ids = _categories(conn)

    assert topics.resolve_category(conn, "因数与倍数") == (ids["因數與倍數"], "因數與倍數")


def test_resolve_pattern_prefers_traditional_when_simplified_duplicate_exists(conn):
    category_id = db.upsert_category(conn, "一元一次方程式")
    db.upsert_pattern(conn, category_id, "由文字条件列方程式求解")
    traditional = db.upsert_pattern(conn, category_id, "由文字條件列方程式求解")

    assert topics.resolve_pattern(conn, category_id, "由文字条件列方程式求解") == traditional
    assert topics.resolve_pattern(conn, category_id, "由文字條件列方程式求解") == traditional
    assert len(db.list_patterns_by_category(conn, category_id)) == 2
