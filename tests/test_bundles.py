"""分享包（匯出與匯入）的測試。"""

import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import bundle, config, db, images
from app.agent.service import FakeSolver
from app.deps import get_solver
from app.main import app

STEPS = [
    (
        1,
        "12 顆是全部的 2/3。",
        r"12 = \dfrac{2}{3} \times \text{全部}",
        "先確認已知的量對應到哪個分率。",
    ),
    (2, "1/3 就是 12 ÷ 2 = 6 顆。", r"12 \div 2 = 6", "2 份是 12 顆，先求 1 份。"),
    (3, "全部是 3 份，6 × 3 = 18 顆。", r"6 \times 3 = 18", "1 份求出來，全部有 3 份。"),
]

THINKING = {
    "key_move": "12 顆是 2 份，先求 1 份。",
    "questions": [
        {"ask": "12 顆是全部的幾分之幾？", "answer": "2/3"},
        {"ask": "那 1/3 是幾顆？", "answer": "6 顆"},
        {"ask": "全部有幾個 1/3？", "answer": "3 個"},
    ],
}

GUIDE = {
    "recognize": "題目先給一部分，再問這部分的幾分之幾。",
    "moves": ["畫一條線代表全部", "把已知的部分標上去", "用除法回推全部"],
    "tool": "線段圖",
    "pitfalls": ["把部分當成全部", "分子分母顛倒"],
    "check": "把答案代回去，看部分是不是題目給的數。",
}

PROBLEM_TEXT = "一袋糖果的 2/3 是 12 顆，這袋糖果有幾顆？"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """把資料庫與圖片目錄換到暫存位置，並用假 solver 啟動 app。"""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "IMAGE_DIR", tmp_path / "images")
    app.dependency_overrides[get_solver] = FakeSolver
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def _connect() -> sqlite3.Connection:
    """連上目前測試的資料庫。"""
    return db.connect(config.DB_PATH)


def _seed(
    conn: sqlite3.Connection,
    *,
    category_name: str = "分數四則運算",
    pattern_name: str = "部分的部分",
    problem_text: str = PROBLEM_TEXT,
    guide: dict | None = GUIDE,
    thinking: dict | None = THINKING,
    figure_json: str | None = None,
) -> tuple[int, int, int]:
    """直接寫入一個大分類、題型與題目。"""
    category_id = db.upsert_category(conn, category_name)
    pattern_id = db.upsert_pattern(conn, category_id, pattern_name)
    if guide is not None:
        db.set_pattern_guide(conn, pattern_id, json.dumps(guide, ensure_ascii=False))
    thinking_json = json.dumps(thinking, ensure_ascii=False) if thinking is not None else None
    problem_id = db.create_problem(
        conn,
        image_path="data/images/seed.png",
        problem_text=problem_text,
        answer="18 顆",
        category_id=category_id,
        pattern_id=pattern_id,
        steps=STEPS,
        thinking_json=thinking_json,
        figure_json=figure_json,
    )
    return category_id, pattern_id, problem_id


def _payload(
    *,
    category_name: str = "分數四則運算",
    pattern_name: str = "部分的部分",
    problem_text: str = PROBLEM_TEXT,
    guide: dict | None = GUIDE,
    thinking: dict | None = THINKING,
    figure: dict | None = None,
) -> dict:
    """組一個最小的合法分享包。"""
    return {
        "format": "boymath-bundle",
        "format_version": 1,
        "exported_at": "2026-12-01T02:30:00+00:00",
        "scope": {"kind": "category", "name": category_name},
        "categories": [
            {
                "name": category_name,
                "patterns": [
                    {
                        "name": pattern_name,
                        "guide": guide,
                        "problems": [
                            {
                                "problem_text": problem_text,
                                "answer": "18 顆",
                                "thinking": thinking,
                                "steps": [
                                    {"no": no, "say": say, "why": why, "math": math}
                                    for no, say, math, why in STEPS
                                ],
                                "created_at": "2026-11-25T02:00:00+00:00",
                                **({"figure": figure} if figure is not None else {}),
                            }
                        ],
                    }
                ],
            }
        ],
    }


def _import(client: TestClient, data: dict | bytes):
    """送出匯入請求。"""
    raw = json.dumps(data, ensure_ascii=False).encode() if isinstance(data, dict) else data
    return client.post("/api/import", files={"file": ("bundle.json", raw, "application/json")})


# ---------- 匯出 ----------


def test_export_category_is_text_only(client: TestClient):
    with _connect() as conn:
        category_id, _, _ = _seed(conn)

    response = client.get("/api/export", params={"category_id": category_id})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert "attachment" in response.headers["content-disposition"]
    assert "filename*=UTF-8''" in response.headers["content-disposition"]

    body = response.json()
    assert body["format"] == "boymath-bundle"
    assert body["format_version"] == 2
    assert body["scope"] == {"kind": "category", "name": "分數四則運算"}
    assert body["categories"][0]["name"] == "分數四則運算"
    problem = body["categories"][0]["patterns"][0]["problems"][0]
    assert set(problem) == {"problem_text", "answer", "thinking", "steps", "created_at"}
    assert problem["problem_text"] == PROBLEM_TEXT
    assert problem["steps"][0]["why"]
    assert '"id"' not in response.text
    assert '"image"' not in response.text


def test_export_category_skips_patterns_without_problems(client: TestClient):
    with _connect() as conn:
        category_id, _, _ = _seed(conn)
        db.upsert_pattern(conn, category_id, "空題型")

    body = client.get("/api/export", params={"category_id": category_id}).json()

    names = [pattern["name"] for pattern in body["categories"][0]["patterns"]]
    assert names == ["部分的部分"]


def test_export_pattern_scope_contains_only_that_pattern(client: TestClient):
    with _connect() as conn:
        _, pattern_id, _ = _seed(conn)
        category_id, _, _ = _seed(conn, pattern_name="另一個題型", problem_text="另一題")

    body = client.get("/api/export", params={"pattern_id": pattern_id}).json()

    assert body["scope"] == {"kind": "pattern", "name": "部分的部分"}
    assert [pattern["name"] for pattern in body["categories"][0]["patterns"]] == ["部分的部分"]
    assert body["categories"][0]["name"] == "分數四則運算"


@pytest.mark.parametrize("params", [{}, {"category_id": 1, "pattern_id": 1}])
def test_export_needs_exactly_one_scope(client: TestClient, params: dict):
    response = client.get("/api/export", params=params)

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "invalid_scope"


def test_export_unknown_category_and_pattern(client: TestClient):
    category = client.get("/api/export", params={"category_id": 999})
    pattern = client.get("/api/export", params={"pattern_id": 999})

    assert category.status_code == 404
    assert category.json()["detail"]["reason"] == "category_not_found"
    assert pattern.status_code == 404
    assert pattern.json()["detail"]["reason"] == "pattern_not_found"


# ---------- 匯入 ----------


def test_import_creates_category_pattern_and_problem(client: TestClient):
    response = _import(client, _payload())

    assert response.status_code == 200
    assert response.json() == {
        "categories_created": 1,
        "patterns_created": 1,
        "patterns_merged": 0,
        "problems_added": 1,
        "problems_skipped": 0,
    }
    categories = client.get("/api/categories").json()
    assert categories == [{"id": 1, "name": "分數四則運算", "pattern_count": 1, "problem_count": 1}]
    detail = client.get(f"/api/categories/{categories[0]['id']}").json()
    pattern = detail["patterns"][0]
    assert pattern["name"] == "部分的部分"
    assert pattern["guide"] == GUIDE
    assert pattern["problems"][0]["steps"][0]["why"] == STEPS[0][3]
    assert pattern["problems"][0]["key_move"] == THINKING["key_move"]


def test_import_twice_skips_existing_problems(client: TestClient):
    _import(client, _payload())

    second = _import(client, _payload())

    assert second.json() == {
        "categories_created": 0,
        "patterns_created": 0,
        "patterns_merged": 1,
        "problems_added": 0,
        "problems_skipped": 1,
    }
    assert client.get("/api/categories").json()[0]["problem_count"] == 1


def test_import_adds_new_problem_to_existing_pattern(client: TestClient):
    _import(client, _payload())

    summary = _import(client, _payload(problem_text="一袋糖果的 3/4 是 9 顆，這袋糖果有幾顆？"))

    assert summary.json()["problems_added"] == 1
    assert summary.json()["patterns_created"] == 0
    assert summary.json()["patterns_merged"] == 1
    assert client.get("/api/categories").json()[0]["problem_count"] == 2


def test_import_keeps_existing_guide(client: TestClient):
    with _connect() as conn:
        category_id, _, _ = _seed(conn)

    _import(client, _payload(guide=dict(GUIDE, tool="圓餅圖")))

    guide = client.get(f"/api/categories/{category_id}").json()["patterns"][0]["guide"]
    assert guide["tool"] == GUIDE["tool"]


def test_import_ignores_unknown_fields(client: TestClient):
    payload = _payload()
    payload["future"] = 1
    payload["categories"][0]["patterns"][0]["problems"][0]["hint"] = "不認得的欄位"

    assert _import(client, payload).status_code == 200


def test_import_rejects_non_json(client: TestClient):
    response = _import(client, b"not a bundle")

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "invalid_bundle"


def test_import_rejects_unknown_format(client: TestClient):
    payload = _payload()
    payload["format"] = "something-else"

    response = _import(client, payload)

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "invalid_bundle"


def test_import_rejects_newer_format_version(client: TestClient):
    payload = _payload()
    payload["format_version"] = config.BUNDLE_FORMAT_VERSION + 1

    response = _import(client, payload)

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "unsupported_bundle_version"


def test_import_rejects_steps_that_are_not_sequential(client: TestClient):
    payload = _payload()
    payload["categories"][0]["patterns"][0]["problems"][0]["steps"][1]["no"] = 5

    response = _import(client, payload)

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "invalid_bundle"
    assert client.get("/api/categories").json() == []


def test_import_rejects_too_large_file(client: TestClient):
    raw = b"{" + b" " * config.MAX_BUNDLE_BYTES + b"}"

    response = _import(client, raw)

    assert response.status_code == 413
    assert response.json()["detail"]["reason"] == "bundle_too_large"


def test_deleting_imported_problem_does_not_touch_images(client: TestClient):
    _import(client, _payload())
    with _connect() as conn:
        problem_id = conn.execute("SELECT id FROM problem").fetchone()["id"]

    response = client.delete(f"/api/problems/{problem_id}")

    assert response.status_code == 204
    with _connect() as conn:
        events = [row["event"] for row in conn.execute("SELECT event FROM app_log")]
    assert "image_delete_failed" not in events


# ---------- 資料層 ----------


def test_delete_image_ignores_empty_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(config, "IMAGE_DIR", tmp_path / "images")
    config.IMAGE_DIR.mkdir()

    images.delete_image(config.NO_IMAGE)

    assert config.IMAGE_DIR.exists()


def test_round_trip_preserves_category_pattern_guide_and_steps(
    conn: sqlite3.Connection, tmp_path: Path
):
    category_id, _, _ = _seed(conn)
    exported = bundle.build_bundle(conn, category_id=category_id)

    other = db.connect(tmp_path / "imported.db")
    try:
        db.init_db(other)
        summary = db.import_bundle(
            other,
            bundle.to_import_payload(
                bundle.parse_bundle(json.dumps(exported, ensure_ascii=False).encode())
            ),
        )
        imported = db.list_categories(other)[0]
        reimported = bundle.build_bundle(other, category_id=imported["id"])
        image_path = other.execute("SELECT image_path FROM problem").fetchone()["image_path"]
    finally:
        other.close()

    assert summary == {
        "categories_created": 1,
        "patterns_created": 1,
        "patterns_merged": 0,
        "problems_added": 1,
        "problems_skipped": 0,
    }
    assert reimported["categories"] == exported["categories"]
    assert image_path == config.NO_IMAGE


def test_import_rolls_back_when_a_step_breaks_the_database(conn: sqlite3.Connection):
    good = {
        "name": "分數四則運算",
        "patterns": [
            {
                "name": "部分的部分",
                "guide_json": None,
                "problems": [
                    {
                        "problem_text": PROBLEM_TEXT,
                        "answer": "18 顆",
                        "thinking_json": None,
                        "created_at": "2026-11-25T02:00:00+00:00",
                        "steps": [(no, say, math, why) for no, say, math, why in STEPS],
                    }
                ],
            }
        ],
    }
    broken = {
        "name": "因數與倍數",
        "patterns": [
            {
                "name": "最大公因數",
                "guide_json": None,
                "problems": [
                    {
                        "problem_text": "求 12 與 18 的最大公因數。",
                        "answer": "6",
                        "thinking_json": None,
                        "created_at": "2026-11-25T02:00:00+00:00",
                        "steps": [
                            (1, "重複的序號", r"6", "第一拍"),
                            (1, "重複的序號", r"6", "第二拍"),
                        ],
                    }
                ],
            }
        ],
    }

    with pytest.raises(sqlite3.Error):
        db.import_bundle(conn, [good, broken])

    assert conn.execute("SELECT COUNT(*) FROM problem").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM problem_type").fetchone()[0] == 0


RECTANGLE_FIGURE = {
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


def test_bundle_keeps_problem_figure_round_trip(client: TestClient):
    with _connect() as conn:
        category_id, _, _ = _seed(
            conn,
            problem_text="如圖，長方形 ABCD 的邊長如標示，求面積。",
            figure_json=json.dumps(RECTANGLE_FIGURE, ensure_ascii=False),
        )

    exported = client.get("/api/export", params={"category_id": category_id}).json()
    problem = exported["categories"][0]["patterns"][0]["problems"][0]
    assert problem["figure"] == RECTANGLE_FIGURE

    response = _import(client, exported)
    assert response.status_code == 200
    assert response.json()["problems_added"] == 0  # 同題已存在

    with _connect() as conn:
        conn.execute("DELETE FROM problem")
        conn.commit()

    response = _import(client, exported)
    assert response.status_code == 200
    assert response.json()["problems_added"] == 1
    detail = client.get("/api/categories").json()[0]
    category = client.get(f"/api/categories/{detail['id']}").json()
    imported = category["patterns"][0]["problems"][0]
    assert imported["figure"] == RECTANGLE_FIGURE


def test_bundle_without_figure_still_imports(client: TestClient):
    payload = _payload()
    payload["format_version"] = 1

    response = _import(client, payload)

    assert response.status_code == 200
    assert response.json()["problems_added"] == 1
    detail = client.get("/api/categories").json()[0]
    problem = client.get(f"/api/categories/{detail['id']}").json()["patterns"][0]["problems"][0]
    assert problem["figure"] is None


def test_bundle_rejects_invalid_figure(client: TestClient):
    payload = _payload(
        figure={
            "points": [{"id": "A", "x": 0, "y": 0}],
            "polygons": [{"points": ["A", "B", "C"], "style": "outline"}],
            "edge_labels": [],
        }
    )

    response = _import(client, payload)

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "invalid_bundle"
    assert client.get("/api/categories").json() == []


# ---------- 練習組匯出 ----------


def _seed_practice_set(conn: sqlite3.Connection) -> int:
    """寫入一個練習組，裡面兩道類題分屬兩個題型。"""
    category_id, pattern_id, _ = _seed(conn)
    other_pattern_id = db.upsert_pattern(conn, category_id, "另一個題型")
    return db.create_practice_set(
        conn,
        pattern_id=None,
        category_id=None,
        items=[
            (1, "一袋糖果的 2/3 是 12 顆，這袋糖果有幾顆？", "先求 1/3", "18 顆", pattern_id, None),
            (2, "一段路的 3/5 是 15 公里，這段路有多長？", None, "25 公里", other_pattern_id, None),
        ],
    )


def test_export_practice_set_packages_items_by_pattern(client: TestClient):
    with _connect() as conn:
        set_id = _seed_practice_set(conn)

    response = client.get("/api/export", params={"practice_set_id": set_id})

    assert response.status_code == 200
    body = response.json()
    assert body["scope"] == {"kind": "practice_set", "name": f"#{set_id} 練習組"}
    patterns = {p["name"]: p for p in body["categories"][0]["patterns"]}
    assert set(patterns) == {"部分的部分", "另一個題型"}
    first = patterns["部分的部分"]["problems"][0]
    assert first["problem_text"].startswith("一袋糖果")
    assert first["answer"] == "18 顆"
    assert first["tip"] == "先求 1/3"
    assert first["steps"] == []
    assert first["thinking"] is None
    assert patterns["部分的部分"]["guide"] == GUIDE
    assert "tip" not in patterns["另一個題型"]["problems"][0]


def test_export_practice_set_unknown_returns_404(client: TestClient):
    response = client.get("/api/export", params={"practice_set_id": 999})

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "set_not_found"


def test_export_practice_set_rejects_mixed_scopes(client: TestClient):
    response = client.get("/api/export", params={"category_id": 1, "practice_set_id": 1})

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "invalid_scope"


def test_export_practice_set_uncategorized_when_pattern_missing(client: TestClient):
    with _connect() as conn:
        set_id = _seed_practice_set(conn)
        conn.execute(
            "UPDATE practice_item SET pattern_id = NULL WHERE practice_set_id = ?", (set_id,)
        )
        conn.commit()

    body = client.get("/api/export", params={"practice_set_id": set_id}).json()

    category = body["categories"][0]
    assert category["name"] == "未分類"
    assert category["patterns"][0]["name"] == "匯入的類題"
    assert len(category["patterns"][0]["problems"]) == 2


def test_import_practice_set_bundle_keeps_tip(client: TestClient):
    with _connect() as conn:
        set_id = _seed_practice_set(conn)

    exported = client.get("/api/export", params={"practice_set_id": set_id}).json()
    with _connect() as conn:
        conn.execute("DELETE FROM problem")
        conn.commit()
    response = _import(client, exported)

    assert response.status_code == 200
    assert response.json()["problems_added"] == 2
    categories = client.get("/api/categories").json()
    assert len(categories) == 1
    detail = client.get(f"/api/categories/{categories[0]['id']}").json()
    problems = {p["problem_text"]: p for pattern in detail["patterns"] for p in pattern["problems"]}
    assert problems["一袋糖果的 2/3 是 12 顆，這袋糖果有幾顆？"]["tip"] == "先求 1/3"
