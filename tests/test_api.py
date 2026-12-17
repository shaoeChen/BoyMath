"""API 端點的測試。

用 TestClient 走真的 lifespan，資料庫與圖片目錄都指向暫存位置。
"""

import asyncio
import json
from collections.abc import Iterator, Sequence
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db, images
from app.agent.service import FakeSolver, LlmNotConfiguredError, LlmSolver, SolverError
from app.deps import get_solver
from app.main import app
from app.schema import PatternGuide

PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00"
    b"\x00\x00IEND\xaeB`\x82"
)

CUSTOM_GUIDE = {
    "recognize": "看到兩層分率。",
    "moves": ["定整體", "算部分", "相減"],
    "tool": "長條圖",
    "pitfalls": ["單位看錯", "沒通分"],
    "check": "總和等於 1。",
}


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


def _upload(client: TestClient) -> dict:
    """上傳一題，回傳 API 的結果。"""
    return client.post(
        "/api/problems", files={"image": ("problem.png", PNG_BYTES, "image/png")}
    ).json()


def _create_category(client: TestClient, name: str) -> dict:
    """用 API 建立大分類，模擬老師先在命名卡建立主題。"""
    response = client.post("/api/categories", json={"name": name})
    assert response.status_code == 201
    return response.json()


def _image_files() -> list[Path]:
    """回傳目前題目圖片目錄裡的檔案。"""
    return list(config.IMAGE_DIR.iterdir()) if config.IMAGE_DIR.exists() else []


def test_health_reports_configured_model(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://api.example.com/v1")
    monkeypatch.setattr(config, "LLM_MODEL", "vision-model")

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"ok": True, "model": "vision-model", "host": "api.example.com"}


def test_health_reports_llm_not_configured(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(config, "LLM_BASE_URL", "")
    monkeypatch.setattr(config, "LLM_MODEL", "")

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"ok": False, "reason": "llm_not_configured"}


def test_health_does_not_require_api_key(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setattr(config, "LLM_MODEL", "local-vision")
    monkeypatch.setattr(config, "LLM_API_KEY", "")

    response = client.get("/api/health")

    assert response.json()["ok"] is True


def test_upload_problem_returns_category_pattern_and_guide(client: TestClient):
    _create_category(client, "因數與倍數")

    response = client.post(
        "/api/problems",
        files={"image": ("problem.png", PNG_BYTES, "image/png")},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["category_name"] == "因數與倍數"
    assert body["pattern_name"] == "最大公因數"
    assert body["pattern_id"] is not None
    assert len(body["steps"]) == 3
    assert body["steps"][0]["no"] == 1
    assert body["key_move"]
    assert len(body["questions"]) == 3
    assert body["pattern_guide"]["moves"] == ["分解", "找共同", "取最小次方"]
    assert all(step["why"] for step in body["steps"])


def test_uploaded_problem_appears_in_category_list(client: TestClient):
    _create_category(client, "因數與倍數")
    _upload(client)

    response = client.get("/api/categories")

    assert response.status_code == 200
    assert response.json() == [
        {"id": 1, "name": "因數與倍數", "pattern_count": 1, "problem_count": 1}
    ]


def test_category_list_hides_categories_without_problems(client: TestClient):
    _create_category(client, "分數四則運算")
    created = _upload(client)
    client.patch(
        f"/api/problems/{created['id']}/pattern",
        json={"category_name": "分數四則運算", "pattern_name": "部分的部分（兩層分率）"},
    )

    body = client.get("/api/categories").json()

    assert [row["name"] for row in body] == ["分數四則運算"]


def test_empty_category_is_still_reachable_by_id(client: TestClient):
    _create_category(client, "分數四則運算")
    created = _upload(client)
    client.patch(
        f"/api/problems/{created['id']}/pattern",
        json={"category_name": "分數四則運算", "pattern_name": "部分的部分（兩層分率）"},
    )

    response = client.get(f"/api/categories/{created['category_id']}")

    assert response.status_code == 200
    assert response.json()["patterns"] == []


def test_category_detail_includes_pattern_guide_and_steps(client: TestClient):
    _create_category(client, "因數與倍數")
    created = _upload(client)

    response = client.get(f"/api/categories/{created['category_id']}")

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "因數與倍數"
    pattern = body["patterns"][0]
    assert pattern["name"] == "最大公因數"
    assert pattern["guide"] is not None
    assert pattern["problems"][0]["steps"] == created["steps"]


def test_unknown_category_detail_returns_reason(client: TestClient):
    response = client.get("/api/categories/999")

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "category_not_found"


def test_create_category_endpoint(client: TestClient):
    response = client.post("/api/categories", json={"name": "幾何"})

    assert response.status_code == 201
    assert response.json() == {
        "id": 1,
        "name": "幾何",
        "pattern_count": 0,
        "problem_count": 0,
    }
    assert client.get("/api/categories").json() == []
    rows = client.get("/api/categories", params={"include_empty": "true"}).json()
    assert rows == [response.json()]


def test_create_category_rejects_duplicate_name(client: TestClient):
    _create_category(client, "幾何")

    response = client.post("/api/categories", json={"name": "幾何"})

    assert response.status_code == 409
    assert response.json()["detail"]["reason"] == "category_name_taken"


def test_create_category_rejects_blank_name(client: TestClient):
    response = client.post("/api/categories", json={"name": "   "})

    assert response.status_code == 422


def test_upload_unknown_category_goes_to_other(client: TestClient):
    body = _upload(client)

    assert body["category_name"] == "其他"
    assert body["pattern_name"] == "最大公因數"
    assert [row["name"] for row in client.get("/api/categories").json()] == ["其他"]


def test_merge_categories_endpoint(client: TestClient):
    _create_category(client, "因數與倍數")
    _create_category(client, "分數四則運算")
    first = _upload(client)
    _upload(client)
    moved = client.patch(
        f"/api/problems/{first['id']}/pattern",
        json={"category_name": "分數四則運算", "pattern_name": "部分的部分（兩層分率）"},
    ).json()

    response = client.post(
        "/api/categories/merge",
        json={"source_id": first["category_id"], "target_id": moved["category_id"]},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == moved["category_id"]
    assert {pattern["name"] for pattern in body["patterns"]} == {
        "最大公因數",
        "部分的部分（兩層分率）",
    }
    assert client.get(f"/api/categories/{first['category_id']}").status_code == 404
    assert [row["name"] for row in client.get("/api/categories").json()] == ["分數四則運算"]


def test_merge_categories_merges_same_name_patterns(client: TestClient):
    _create_category(client, "因數與倍數")
    _create_category(client, "分數四則運算")
    first = _upload(client)
    _upload(client)
    moved = client.patch(
        f"/api/problems/{first['id']}/pattern",
        json={"category_name": "分數四則運算", "pattern_name": "最大公因數"},
    ).json()

    response = client.post(
        "/api/categories/merge",
        json={"source_id": first["category_id"], "target_id": moved["category_id"]},
    )

    assert response.status_code == 200
    patterns = response.json()["patterns"]
    assert len(patterns) == 1
    assert patterns[0]["name"] == "最大公因數"
    assert len(patterns[0]["problems"]) == 2
    assert patterns[0]["guide"] is not None


def test_merge_categories_rejects_same_id(client: TestClient):
    created = _upload(client)

    response = client.post(
        "/api/categories/merge",
        json={"source_id": created["category_id"], "target_id": created["category_id"]},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "same_category"


def test_merge_categories_for_unknown_category_returns_reason(client: TestClient):
    created = _upload(client)

    response = client.post(
        "/api/categories/merge",
        json={"source_id": created["category_id"], "target_id": 999},
    )

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "category_not_found"


def _second_pattern_in_same_category(client: TestClient, first: dict) -> dict:
    """用改題型在同一個大分類下建立第二個題型，並把第一題移過去。"""
    return client.patch(
        f"/api/problems/{first['id']}/pattern",
        json={"category_name": first["category_name"], "pattern_name": "最小公倍數"},
    ).json()


def test_merge_patterns_endpoint(client: TestClient):
    first = _upload(client)
    second = _second_pattern_in_same_category(client, first)
    _upload(client)

    response = client.post(
        "/api/patterns/merge",
        json={"source_id": second["pattern_id"], "target_id": first["pattern_id"]},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == first["pattern_id"]
    assert body["name"] == "最大公因數"
    assert body["problem_count"] == 2
    rows = client.get("/api/patterns?include_empty=true").json()
    assert [row["id"] for row in rows] == [first["pattern_id"]]


def test_merge_patterns_rejects_same_id(client: TestClient):
    created = _upload(client)

    response = client.post(
        "/api/patterns/merge",
        json={"source_id": created["pattern_id"], "target_id": created["pattern_id"]},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "same_pattern"


def test_merge_patterns_for_unknown_pattern_returns_reason(client: TestClient):
    created = _upload(client)

    response = client.post(
        "/api/patterns/merge",
        json={"source_id": created["pattern_id"], "target_id": 999},
    )

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "pattern_not_found"


def test_merge_patterns_rejects_cross_category(client: TestClient):
    _create_category(client, "因數與倍數")
    _create_category(client, "分數四則運算")
    first = _upload(client)
    moved = client.patch(
        f"/api/problems/{first['id']}/pattern",
        json={"category_name": "分數四則運算", "pattern_name": "部分的部分（兩層分率）"},
    ).json()

    response = client.post(
        "/api/patterns/merge",
        json={"source_id": moved["pattern_id"], "target_id": first["pattern_id"]},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "cross_category"


def test_merge_patterns_is_logged(client: TestClient):
    first = _upload(client)
    second = _second_pattern_in_same_category(client, first)

    client.post(
        "/api/patterns/merge",
        json={"source_id": second["pattern_id"], "target_id": first["pattern_id"]},
    )

    conn = db.connect(config.DB_PATH)
    try:
        log = conn.execute("SELECT event, detail FROM app_log ORDER BY id DESC").fetchone()
    finally:
        conn.close()

    assert log["event"] == "patterns_merged"
    assert log["detail"] == f"{second['pattern_id']}->{first['pattern_id']}"


def test_rename_category_endpoint(client: TestClient):
    created = _upload(client)

    response = client.patch(f"/api/categories/{created['category_id']}", json={"name": "因數"})

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "因數"
    assert body["pattern_count"] == 1
    assert body["problem_count"] == 1
    assert [row["name"] for row in client.get("/api/categories").json()] == ["因數"]


def test_rename_category_rejects_taken_name(client: TestClient):
    _create_category(client, "因數與倍數")
    _upload(client)
    other = _create_category(client, "分數四則運算")

    response = client.patch(f"/api/categories/{other['id']}", json={"name": "因數與倍數"})

    assert response.status_code == 409
    assert response.json()["detail"]["reason"] == "category_name_taken"
    assert client.get(f"/api/categories/{other['id']}").json()["name"] == "分數四則運算"


def test_rename_unknown_category_returns_reason(client: TestClient):
    response = client.patch("/api/categories/999", json={"name": "新名字"})

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "category_not_found"


def test_move_pattern_endpoint(client: TestClient):
    created = _upload(client)
    conn = db.connect(config.DB_PATH)
    try:
        target = db.upsert_category(conn, "公因數與公倍數")
    finally:
        conn.close()

    response = client.post(
        f"/api/patterns/{created['pattern_id']}/move", json={"category_id": target}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == created["pattern_id"]
    assert body["category_id"] == target
    assert body["category_name"] == "公因數與公倍數"
    assert body["problem_count"] == 1
    detail = client.get(f"/api/categories/{target}").json()
    assert detail["patterns"][0]["id"] == created["pattern_id"]
    assert len(detail["patterns"][0]["problems"]) == 1
    assert client.get(f"/api/categories/{created['category_id']}").json()["patterns"] == []


def test_move_pattern_merges_into_same_name_pattern(client: TestClient):
    created = _upload(client)
    conn = db.connect(config.DB_PATH)
    try:
        target = db.upsert_category(conn, "公因數與公倍數")
        target_pattern = db.upsert_pattern(conn, target, "最大公因數")
    finally:
        conn.close()

    response = client.post(
        f"/api/patterns/{created['pattern_id']}/move", json={"category_id": target}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == target_pattern
    assert body["problem_count"] == 1
    detail = client.get(f"/api/categories/{target}").json()
    assert len(detail["patterns"]) == 1
    assert len(detail["patterns"][0]["problems"]) == 1


def test_move_pattern_rejects_same_category(client: TestClient):
    created = _upload(client)

    response = client.post(
        f"/api/patterns/{created['pattern_id']}/move",
        json={"category_id": created["category_id"]},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "same_category"


def test_move_pattern_for_unknown_pattern_returns_reason(client: TestClient):
    created = _upload(client)

    response = client.post("/api/patterns/999/move", json={"category_id": created["category_id"]})

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "pattern_not_found"


def test_move_pattern_for_unknown_category_returns_reason(client: TestClient):
    created = _upload(client)

    response = client.post(f"/api/patterns/{created['pattern_id']}/move", json={"category_id": 999})

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "category_not_found"


def test_move_pattern_is_logged(client: TestClient):
    created = _upload(client)
    conn = db.connect(config.DB_PATH)
    try:
        target = db.upsert_category(conn, "公因數與公倍數")
    finally:
        conn.close()

    client.post(f"/api/patterns/{created['pattern_id']}/move", json={"category_id": target})

    conn = db.connect(config.DB_PATH)
    try:
        log = conn.execute("SELECT event FROM app_log ORDER BY id DESC").fetchone()
    finally:
        conn.close()

    assert log["event"] == "pattern_moved"


def test_pattern_list_returns_patterns_with_problems(client: TestClient):
    _create_category(client, "因數與倍數")
    created = _upload(client)

    response = client.get("/api/patterns")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["id"] == created["pattern_id"]
    assert body[0]["category_name"] == "因數與倍數"
    assert body[0]["name"] == "最大公因數"
    assert body[0]["problem_count"] == 1
    assert body[0]["practice_set_count"] == 0
    assert body[0]["last_generated_at"] is None
    assert body[0]["generated_today_count"] == 0
    assert body[0]["has_guide"] is True


def test_pattern_list_includes_practice_set_stats(client: TestClient):
    _create_category(client, "因數與倍數")
    created = _upload(client)
    response = client.post(
        "/api/practice-sets", json={"pattern_id": created["pattern_id"], "count": 2}
    )
    assert response.status_code == 201

    body = client.get("/api/patterns").json()

    assert body[0]["practice_set_count"] == 1
    assert body[0]["last_generated_at"] is not None
    assert body[0]["generated_today_count"] == 1
    assert body[0]["accepted_count"] == 0
    assert body[0]["last_accepted_at"] is None


def test_pattern_list_can_include_empty_and_filter_by_category(client: TestClient):
    category = _create_category(client, "幾何")
    conn = db.connect(config.DB_PATH)
    try:
        pattern_id = db.upsert_pattern(conn, category["id"], "三角形內角和")
    finally:
        conn.close()

    assert client.get("/api/patterns").json() == []
    body = client.get(
        "/api/patterns",
        params={"include_empty": "true", "category_id": category["id"]},
    ).json()

    assert len(body) == 1
    assert body[0]["id"] == pattern_id
    assert body[0]["category_name"] == "幾何"
    assert body[0]["name"] == "三角形內角和"
    assert body[0]["problem_count"] == 0
    assert body[0]["practice_set_count"] == 0
    assert body[0]["last_generated_at"] is None
    assert body[0]["generated_today_count"] == 0


def test_upload_stores_thinking_steps_why_and_guide(client: TestClient):
    created = _upload(client)

    conn = db.connect(config.DB_PATH)
    try:
        problem = conn.execute(
            "SELECT thinking_json, pattern_id FROM problem WHERE id = ?", (created["id"],)
        ).fetchone()
        step = conn.execute(
            "SELECT why FROM solution_step WHERE problem_id = ? ORDER BY step_no",
            (created["id"],),
        ).fetchone()
        pattern = conn.execute(
            "SELECT guide_json FROM pattern WHERE id = ?", (created["pattern_id"],)
        ).fetchone()
    finally:
        conn.close()

    assert problem is not None
    assert "key_move" in problem["thinking_json"]
    assert problem["pattern_id"] == created["pattern_id"]
    assert step is not None
    assert step["why"]
    assert pattern is not None
    assert pattern["guide_json"]


def test_second_upload_keeps_the_existing_pattern_guide(client: TestClient):
    created = _upload(client)
    client.patch(f"/api/patterns/{created['pattern_id']}/guide", json=CUSTOM_GUIDE)

    second = _upload(client)
    detail = client.get(f"/api/categories/{created['category_id']}").json()

    assert second["pattern_guide"] == CUSTOM_GUIDE
    assert detail["patterns"][0]["guide"] == CUSTOM_GUIDE


def test_generate_pattern_guide_endpoint(client: TestClient):
    created = _upload(client)

    response = client.post(f"/api/patterns/{created['pattern_id']}/guide")

    assert response.status_code == 200
    assert response.json()["moves"] == ["分解", "找共同", "取最小次方"]

    conn = db.connect(config.DB_PATH)
    try:
        call = conn.execute("SELECT kind, ok FROM agent_call ORDER BY id DESC").fetchone()
    finally:
        conn.close()

    assert call["kind"] == "pattern_guide"
    assert call["ok"] == 1


def test_update_pattern_guide_endpoint(client: TestClient):
    created = _upload(client)

    response = client.patch(f"/api/patterns/{created['pattern_id']}/guide", json=CUSTOM_GUIDE)
    detail = client.get(f"/api/categories/{created['category_id']}").json()

    assert response.status_code == 200
    assert response.json() == CUSTOM_GUIDE
    assert detail["patterns"][0]["guide"] == CUSTOM_GUIDE


def test_rename_pattern_endpoint(client: TestClient):
    created = _upload(client)

    response = client.patch(
        f"/api/patterns/{created['pattern_id']}", json={"name": "最大公因數（改）"}
    )
    detail = client.get(f"/api/categories/{created['category_id']}").json()

    assert response.status_code == 200
    assert response.json()["name"] == "最大公因數（改）"
    assert detail["patterns"][0]["name"] == "最大公因數（改）"


def test_rename_pattern_to_existing_name_returns_conflict(client: TestClient):
    first = _upload(client)
    second = client.patch(
        f"/api/problems/{first['id']}/pattern",
        json={"category_name": "因數與倍數", "pattern_name": "另一個題型"},
    ).json()

    response = client.patch(f"/api/patterns/{second['pattern_id']}", json={"name": "最大公因數"})

    assert response.status_code == 409
    assert response.json()["detail"]["reason"] == "pattern_name_taken"


def test_generate_pattern_guide_for_unknown_pattern_returns_reason(client: TestClient):
    response = client.post("/api/patterns/999/guide")

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "pattern_not_found"


def test_update_pattern_guide_for_unknown_pattern_returns_reason(client: TestClient):
    response = client.patch("/api/patterns/999/guide", json=CUSTOM_GUIDE)

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "pattern_not_found"


def test_reassigning_problem_to_existing_pattern(client: TestClient):
    first = _upload(client)
    second = _upload(client)
    other = client.patch(
        f"/api/problems/{first['id']}/pattern",
        json={"category_name": "因數與倍數", "pattern_name": "另一個題型"},
    ).json()

    response = client.patch(
        f"/api/problems/{second['id']}/pattern",
        json={"pattern_id": other["pattern_id"]},
    )

    assert response.status_code == 200
    assert response.json()["pattern_name"] == "另一個題型"


def test_reassigning_unknown_category_falls_back_to_other(client: TestClient):
    created = _upload(client)

    response = client.patch(
        f"/api/problems/{created['id']}/pattern",
        json={"category_name": "分數四則運算", "pattern_name": "部分的部分（兩層分率）"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["category_name"] == "其他"
    assert body["pattern_name"] == "部分的部分（兩層分率）"
    names = [row["name"] for row in client.get("/api/categories").json()]
    assert names == ["其他"]


def test_reassigning_requires_exactly_one_target(client: TestClient):
    created = _upload(client)

    empty = client.patch(f"/api/problems/{created['id']}/pattern", json={})
    both = client.patch(
        f"/api/problems/{created['id']}/pattern",
        json={
            "pattern_id": created["pattern_id"],
            "category_name": "分數四則運算",
        },
    )

    assert empty.status_code == 422
    assert both.status_code == 422


def test_reassigning_the_only_problem_copies_the_guide(client: TestClient):
    created = _upload(client)

    response = client.patch(
        f"/api/problems/{created['id']}/pattern",
        json={"category_name": "分數四則運算", "pattern_name": "部分的部分（兩層分率）"},
    )

    assert response.status_code == 200
    assert response.json()["pattern_guide"]["moves"] == ["分解", "找共同", "取最小次方"]


def test_reassigning_one_of_two_problems_does_not_copy_the_guide(client: TestClient):
    first = _upload(client)
    _upload(client)

    response = client.patch(
        f"/api/problems/{first['id']}/pattern",
        json={"category_name": "分數四則運算", "pattern_name": "部分的部分（兩層分率）"},
    )

    assert response.status_code == 200
    assert response.json()["pattern_guide"] is None


def test_practice_set_returns_requested_items_and_guide(client: TestClient):
    _create_category(client, "因數與倍數")
    created = _upload(client)

    response = client.post(
        "/api/practice-sets", json={"pattern_id": created["pattern_id"], "count": 3}
    )

    assert response.status_code == 201
    body = response.json()
    assert len(body["items"]) == 3
    assert body["pattern_name"] == "最大公因數"
    assert body["category_name"] == "因數與倍數"
    assert body["pattern_guide"]["moves"] == ["分解", "找共同", "取最小次方"]


def test_practice_set_for_unknown_pattern_returns_reason(client: TestClient):
    response = client.post("/api/practice-sets", json={"pattern_id": 999})

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "pattern_not_found"


def test_practice_count_is_capped(client: TestClient):
    created = _upload(client)

    response = client.post(
        "/api/practice-sets", json={"pattern_id": created["pattern_id"], "count": 99}
    )

    assert response.status_code == 422


def _create_practice_set(client: TestClient, count: int = 2) -> dict:
    """先拍一題拿到題型，再出一組類題。"""
    created = _upload(client)
    response = client.post(
        "/api/practice-sets", json={"pattern_id": created["pattern_id"], "count": count}
    )
    return response.json()


def test_practice_solution_returns_numbered_steps_with_why(client: TestClient):
    practice = _create_practice_set(client)

    response = client.post(f"/api/practice-sets/{practice['id']}/items/1/solution")

    assert response.status_code == 200
    steps = response.json()["steps"]
    assert [step["no"] for step in steps] == [1, 2, 3]
    assert all(step["why"] for step in steps)


def test_practice_solution_for_unknown_set_returns_reason(client: TestClient):
    response = client.post("/api/practice-sets/999/items/1/solution")

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "set_not_found"


def test_practice_solution_for_unknown_item_returns_reason(client: TestClient):
    practice = _create_practice_set(client)

    response = client.post(f"/api/practice-sets/{practice['id']}/items/9/solution")

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "item_not_found"


def test_practice_solution_records_practice_item_text(client: TestClient):
    practice = _create_practice_set(client)

    client.post(f"/api/practice-sets/{practice['id']}/items/1/solution")

    conn = db.connect(config.DB_PATH)
    try:
        row = conn.execute("SELECT * FROM agent_call ORDER BY id DESC").fetchone()
    finally:
        conn.close()

    assert row["kind"] == "solve_practice"
    assert row["ok"] == 1
    assert row["prompt"] == practice["items"][0]["problem_text"]


def test_practice_log_lists_sets_newest_first_with_accept_state(client: TestClient):
    _create_category(client, "因數與倍數")
    first = _create_practice_set(client, count=2)
    second = _create_practice_set(client, count=1)

    response = client.get("/api/practice-sets")

    assert response.status_code == 200
    body = response.json()
    assert [entry["id"] for entry in body] == [second["id"], first["id"]]
    assert body[0]["pattern_name"] == "最大公因數"
    assert body[0]["category_name"] == "因數與倍數"
    assert body[0]["created_at"] is not None
    assert len(body[0]["items"]) == 1
    item = body[0]["items"][0]
    assert item["item_no"] == 1
    assert item["problem_text"]
    assert item["accepted_at"] is None


def test_practice_log_honors_limit(client: TestClient):
    _create_practice_set(client, count=1)
    _create_practice_set(client, count=1)
    _create_practice_set(client, count=1)

    body = client.get("/api/practice-sets", params={"limit": 2}).json()

    assert len(body) == 2


def test_practice_accept_toggles_and_shows_in_log(client: TestClient):
    practice = _create_practice_set(client, count=2)

    accepted = client.post(f"/api/practice-sets/{practice['id']}/items/1/accept")
    assert accepted.status_code == 200
    assert accepted.json()["item_no"] == 1
    assert accepted.json()["accepted_at"] is not None

    body = client.get("/api/practice-sets").json()
    states = {item["item_no"]: item["accepted_at"] for item in body[0]["items"]}
    assert states[1] is not None
    assert states[2] is None

    cleared = client.post(f"/api/practice-sets/{practice['id']}/items/1/accept")
    assert cleared.json()["accepted_at"] is None


def test_practice_accept_for_unknown_set_returns_reason(client: TestClient):
    response = client.post("/api/practice-sets/999/items/1/accept")

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "set_not_found"


def test_practice_accept_for_unknown_item_returns_reason(client: TestClient):
    practice = _create_practice_set(client)

    response = client.post(f"/api/practice-sets/{practice['id']}/items/9/accept")

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "item_not_found"


def test_pattern_list_includes_acceptance_stats(client: TestClient):
    practice = _create_practice_set(client, count=2)
    client.post(f"/api/practice-sets/{practice['id']}/items/1/accept")

    body = client.get("/api/patterns").json()

    assert body[0]["accepted_count"] == 1
    assert body[0]["last_accepted_at"] is not None


def test_upload_logs_the_event(client: TestClient):
    created = _upload(client)

    conn = db.connect(config.DB_PATH)
    try:
        rows = conn.execute("SELECT event FROM app_log").fetchall()
    finally:
        conn.close()

    assert created["id"] == 1
    assert "problem_created" in [row["event"] for row in rows]


def test_upload_records_agent_call(client: TestClient):
    _upload(client)

    conn = db.connect(config.DB_PATH)
    try:
        row = conn.execute("SELECT * FROM agent_call").fetchone()
    finally:
        conn.close()

    assert row["kind"] == "solve_problem"
    assert row["ok"] == 1
    assert '"final_answer":"12"' in row["raw_output"]


def test_upload_passes_known_categories_to_solver(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """拍題時 solver 要收到題庫既有的大分類與題型，prompt 才收得住命名。"""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "IMAGE_DIR", tmp_path / "images")
    calls: list[tuple[bytes, str, list[tuple[str, Sequence[str]]]]] = []

    class SpySolver(FakeSolver):
        async def solve(
            self, image: bytes, mime_type: str, known: Sequence[tuple[str, Sequence[str]]]
        ):
            calls.append((image, mime_type, list(known)))
            return await super().solve(image, mime_type, known)

    app.dependency_overrides[get_solver] = SpySolver
    try:
        with TestClient(app) as test_client:
            _create_category(test_client, "因數與倍數")
            conn = db.connect(config.DB_PATH)
            try:
                exponent = db.upsert_category(conn, "指數")
                db.upsert_pattern(conn, exponent, "指數律")
            finally:
                conn.close()
            response = test_client.post(
                "/api/problems", files={"image": ("problem.png", PNG_BYTES, "image/png")}
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    assert len(calls) == 1
    known = calls[0][2]
    assert ("因數與倍數", []) in known
    assert ("指數", ["指數律"]) in known


def test_upload_with_simplified_pattern_name_reuses_existing_pattern(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """模型回簡體題型名時，要對到既有的正體題型，不能多開一個重複題型（spec 0029）。"""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "IMAGE_DIR", tmp_path / "images")
    reply = json.dumps(
        {
            "problem_text": "小明比小華大 3 岁，两人年龄和是 25 岁，小明几岁？",
            "final_answer": "14",
            "category_name": "一元一次方程式",
            "pattern_name": "由文字条件列方程式求解",
            "key_move": "设小华 x 岁，把条件写成方程式。",
            "pattern_guide": {
                "recognize": "题目用文字给出数量关系。",
                "moves": ["设未知数", "列式", "解方程"],
                "tool": "线段图",
                "pitfalls": ["设错对象", "忘记验算"],
                "check": "代回题目条件检查。",
            },
            "questions": [
                {"ask": "要设谁为 x？", "answer": "设小华 x 岁。"},
                {"ask": "小明几岁怎么表示？", "answer": "x + 3 岁。"},
                {"ask": "年龄和怎么列式？", "answer": "x + (x+3) = 25，x = 11，小明 14 岁。"},
            ],
            "steps": [
                {"no": 1, "say": "设未知数", "why": "把文字变成式子", "math": "x + (x+3) = 25"},
                {"no": 2, "say": "解方程", "why": "求出 x", "math": "x = 11"},
            ],
        },
        ensure_ascii=False,
    )

    async def runner(message, images):
        return reply

    app.dependency_overrides[get_solver] = lambda: LlmSolver(runner)
    try:
        with TestClient(app) as test_client:
            _create_category(test_client, "一元一次方程式")
            conn = db.connect(config.DB_PATH)
            try:
                category_id = conn.execute(
                    "SELECT id FROM problem_type WHERE name = ?", ("一元一次方程式",)
                ).fetchone()["id"]
                existing = db.upsert_pattern(conn, category_id, "由文字條件列方程式求解")
            finally:
                conn.close()
            response = test_client.post(
                "/api/problems", files={"image": ("problem.png", PNG_BYTES, "image/png")}
            )
            conn = db.connect(config.DB_PATH)
            try:
                patterns = db.list_patterns_by_category(conn, category_id)
            finally:
                conn.close()
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    body = response.json()
    assert body["pattern_id"] == existing
    assert body["pattern_name"] == "由文字條件列方程式求解"
    assert body["pattern_guide"]["recognize"] == "題目用文字給出數量關係。"
    assert [row["name"] for row in patterns] == ["由文字條件列方程式求解"]


def test_practice_records_agent_call(client: TestClient):
    created = _upload(client)
    client.post("/api/practice-sets", json={"pattern_id": created["pattern_id"], "count": 2})

    conn = db.connect(config.DB_PATH)
    try:
        rows = conn.execute("SELECT kind, ok FROM agent_call ORDER BY id").fetchall()
    finally:
        conn.close()

    assert [row["kind"] for row in rows] == [
        "solve_problem",
        "generate_practice",
        "generate_practice",
    ]
    assert all(row["ok"] == 1 for row in rows)


def test_delete_problem_returns_204_and_removes_it_from_library(client: TestClient):
    first = _upload(client)
    second = _upload(client)

    response = client.delete(f"/api/problems/{first['id']}")

    assert response.status_code == 204
    assert response.content == b""
    detail = client.get(f"/api/categories/{first['category_id']}").json()
    assert {problem["id"] for problem in detail["patterns"][0]["problems"]} == {second["id"]}
    assert client.get("/api/categories").json()[0]["problem_count"] == 1


def test_delete_last_problem_hides_category_but_keeps_rows(client: TestClient):
    created = _upload(client)

    client.delete(f"/api/problems/{created['id']}")

    assert client.get("/api/categories").json() == []
    detail = client.get(f"/api/categories/{created['category_id']}")
    assert detail.status_code == 200
    assert detail.json()["patterns"] == []

    conn = db.connect(config.DB_PATH)
    try:
        category = conn.execute(
            "SELECT id FROM problem_type WHERE id = ?", (created["category_id"],)
        ).fetchone()
        pattern = conn.execute(
            "SELECT id FROM pattern WHERE id = ?", (created["pattern_id"],)
        ).fetchone()
        calls = conn.execute("SELECT COUNT(*) AS count FROM agent_call").fetchone()
    finally:
        conn.close()

    assert category is not None
    assert pattern is not None
    assert calls["count"] == 1


def test_delete_unknown_problem_returns_reason(client: TestClient):
    response = client.delete("/api/problems/999")

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "problem_not_found"


def test_delete_problem_twice_returns_404(client: TestClient):
    created = _upload(client)

    assert client.delete(f"/api/problems/{created['id']}").status_code == 204
    response = client.delete(f"/api/problems/{created['id']}")

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "problem_not_found"


def test_delete_problem_removes_image_file(client: TestClient):
    created = _upload(client)
    assert len(_image_files()) == 1

    client.delete(f"/api/problems/{created['id']}")

    assert _image_files() == []


def test_delete_problem_keeps_other_problem_images(client: TestClient):
    first = _upload(client)
    _upload(client)
    assert len(_image_files()) == 2

    client.delete(f"/api/problems/{first['id']}")

    assert len(_image_files()) == 1


def test_delete_problem_with_missing_image_still_returns_204(client: TestClient):
    created = _upload(client)
    for path in _image_files():
        path.unlink()

    response = client.delete(f"/api/problems/{created['id']}")

    assert response.status_code == 204


def test_delete_problem_image_failure_is_logged(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    created = _upload(client)

    def fail(_image_path: str) -> None:
        raise OSError("boom")

    monkeypatch.setattr(images, "delete_image", fail)

    response = client.delete(f"/api/problems/{created['id']}")

    assert response.status_code == 204
    conn = db.connect(config.DB_PATH)
    try:
        events = [row["event"] for row in conn.execute("SELECT event FROM app_log").fetchall()]
    finally:
        conn.close()
    assert "image_delete_failed" in events


def test_ui_assets_bypass_browser_cache(client: TestClient):
    page = client.get("/")
    assert page.status_code == 200
    assert "?v=" in page.text
    assert "no-store" in page.headers["cache-control"]
    for path in ("/app.css", "/app.js"):
        response = client.get(path)
        assert response.status_code == 200
        assert "no-store" in response.headers["cache-control"]
    assert ".practice-shell" in client.get("/app.css").text


def _seed_patterns(*specs: tuple[str, str]) -> list[int]:
    """直接在資料庫建立（大分類，題型）並回傳題型 id，不經過拍題。"""
    conn = db.connect(config.DB_PATH)
    try:
        return [
            db.upsert_pattern(conn, db.upsert_category(conn, category), pattern)
            for category, pattern in specs
        ]
    finally:
        conn.close()


def _generate_calls() -> list[tuple[str, int]]:
    """回傳 agent_call 裡每次出題的（題型 prompt 結尾，成功與否）。"""
    conn = db.connect(config.DB_PATH)
    try:
        rows = conn.execute(
            "SELECT prompt, ok FROM agent_call WHERE kind = 'generate_practice' ORDER BY id"
        ).fetchall()
    finally:
        conn.close()
    return [(row["prompt"], row["ok"]) for row in rows]


def _count_rows(table: str) -> int:
    conn = db.connect(config.DB_PATH)
    try:
        return conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]  # noqa: S608
    finally:
        conn.close()


def test_practice_set_allows_twenty_items_and_caps_above(client: TestClient):
    (pattern_id,) = _seed_patterns(("因數與倍數", "最大公因數"))

    ok = client.post("/api/practice-sets", json={"pattern_id": pattern_id, "count": 20})
    too_many = client.post("/api/practice-sets", json={"pattern_id": pattern_id, "count": 21})

    assert ok.status_code == 201
    assert [item["no"] for item in ok.json()["items"]] == list(range(1, 21))
    assert too_many.status_code == 422


def test_practice_set_multi_pattern_same_category_splits_quotas_and_attaches_guides(
    client: TestClient,
):
    first, second = _seed_patterns(("因數與倍數", "最大公因數"), ("因數與倍數", "最小公倍數"))
    client.patch(f"/api/patterns/{first}/guide", json=CUSTOM_GUIDE)

    response = client.post("/api/practice-sets", json={"pattern_ids": [first, second], "count": 5})

    assert response.status_code == 201
    body = response.json()
    assert body["pattern_id"] is None
    assert body["pattern_name"] is None
    assert body["pattern_guide"] is None
    assert body["category_name"] == "因數與倍數"
    assert [item["no"] for item in body["items"]] == [1, 2, 3, 4, 5]
    per_pattern = [item["pattern_id"] for item in body["items"]]
    assert sorted(per_pattern.count(pid) for pid in (first, second)) == [2, 3]
    assert {item["pattern_name"] for item in body["items"]} == {"最大公因數", "最小公倍數"}
    assert body["pattern_guides"] == {str(first): CUSTOM_GUIDE}
    stored = client.get("/api/practice-sets").json()[0]
    assert stored["category_name"] == "因數與倍數"
    assert [item["pattern_id"] for item in stored["items"]] == per_pattern


def test_practice_set_multi_pattern_cross_category_clears_top_level_category_and_updates_stats(
    client: TestClient,
):
    first, second = _seed_patterns(("因數與倍數", "最大公因數"), ("指數", "指數律"))

    created = client.post(
        "/api/practice-sets", json={"pattern_ids": [first, second], "count": 4}
    ).json()
    target = next(item for item in created["items"] if item["pattern_id"] == second)
    client.post(f"/api/practice-sets/{created['id']}/items/{target['no']}/accept")

    assert created["category_name"] is None
    assert created["pattern_id"] is None
    stats = {
        row["id"]: row
        for row in client.get("/api/patterns", params={"include_empty": "true"}).json()
    }
    assert stats[first]["practice_set_count"] == 1
    assert stats[second]["practice_set_count"] == 1
    assert stats[first]["accepted_count"] == 0
    assert stats[second]["accepted_count"] == 1
    logged = client.get("/api/practice-sets").json()[0]
    assert logged["category_name"] is None
    assert {item["category_name"] for item in logged["items"]} == {"因數與倍數", "指數"}


def test_practice_set_samples_patterns_when_selection_exceeds_count(client: TestClient):
    ids = _seed_patterns(*[("因數與倍數", f"題型{index}") for index in range(4)])

    response = client.post("/api/practice-sets", json={"pattern_ids": ids, "count": 3})

    assert response.status_code == 201
    chosen = [item["pattern_id"] for item in response.json()["items"]]
    assert len(chosen) == 3
    assert len(set(chosen)) == 3
    assert set(chosen) <= set(ids)


def test_practice_set_deduplicates_pattern_ids_and_rejects_unknown_or_empty(client: TestClient):
    first, _ = _seed_patterns(("因數與倍數", "最大公因數"), ("指數", "指數律"))

    deduped = client.post("/api/practice-sets", json={"pattern_ids": [first, first], "count": 2})
    unknown = client.post("/api/practice-sets", json={"pattern_ids": [first, 999], "count": 2})
    empty = client.post("/api/practice-sets", json={"count": 2})

    assert deduped.status_code == 201
    assert deduped.json()["pattern_id"] == first
    assert deduped.json()["pattern_name"] == "最大公因數"
    assert unknown.status_code == 404
    assert unknown.json()["detail"]["reason"] == "pattern_not_found"
    assert empty.status_code == 422
    assert _count_rows("practice_set") == 1


class FlakySolver(FakeSolver):
    """指定題型的前幾次出題會失敗，其餘照常。"""

    def __init__(self, bad_pattern: str, failures: int) -> None:
        self.bad_pattern = bad_pattern
        self.failures = failures

    async def generate_practice(self, pattern_name: str, count: int, guide=None, examples=()):
        if pattern_name == self.bad_pattern and self.failures > 0:
            self.failures -= 1
            raise SolverError("模型出的類題不合格")
        return await super().generate_practice(pattern_name, count, guide=guide, examples=examples)


def test_practice_set_retries_once_when_one_pattern_fails_transiently(client: TestClient):
    first, second = _seed_patterns(("因數與倍數", "最大公因數"), ("因數與倍數", "最小公倍數"))
    solver = FlakySolver("最小公倍數", failures=1)
    app.dependency_overrides[get_solver] = lambda: solver

    response = client.post("/api/practice-sets", json={"pattern_ids": [first, second], "count": 4})

    assert response.status_code == 201
    assert len(response.json()["items"]) == 4
    calls = _generate_calls()
    assert len(calls) == 5
    assert sorted(ok for _, ok in calls) == [0, 1, 1, 1, 1]


def test_practice_set_returns_502_without_saving_when_retry_exhausted(client: TestClient):
    first, second = _seed_patterns(("因數與倍數", "最大公因數"), ("因數與倍數", "最小公倍數"))
    solver = FlakySolver("最小公倍數", failures=2)
    app.dependency_overrides[get_solver] = lambda: solver

    response = client.post("/api/practice-sets", json={"pattern_ids": [first, second], "count": 4})

    assert response.status_code == 502
    assert response.json()["detail"]["reason"] == "agent_failed"
    assert _count_rows("practice_set") == 0
    assert _count_rows("practice_item") == 0
    assert [ok for _, ok in _generate_calls()].count(0) == 2
    conn = db.connect(config.DB_PATH)
    try:
        events = [row["event"] for row in conn.execute("SELECT event FROM app_log")]
    finally:
        conn.close()
    assert "practice_failed" in events


def test_practice_set_returns_503_without_retrying_when_llm_not_configured(client: TestClient):
    first, second = _seed_patterns(("因數與倍數", "最大公因數"), ("指數", "指數律"))

    class NotConfigured(FakeSolver):
        async def generate_practice(self, pattern_name: str, count: int, guide=None, examples=()):
            del pattern_name, count, guide, examples
            raise LlmNotConfiguredError("還沒設定模型連線")

    app.dependency_overrides[get_solver] = NotConfigured

    response = client.post("/api/practice-sets", json={"pattern_ids": [first, second], "count": 4})

    assert response.status_code == 503
    assert response.json()["detail"]["reason"] == "llm_not_configured"
    assert len(_generate_calls()) == 1
    assert _count_rows("practice_set") == 0


def test_practice_log_returns_item_patterns_and_guides_for_mixed_sets(client: TestClient):
    first, second = _seed_patterns(("因數與倍數", "最大公因數"), ("指數", "指數律"))
    client.patch(f"/api/patterns/{second}/guide", json=CUSTOM_GUIDE)
    client.post("/api/practice-sets", json={"pattern_ids": [first, second], "count": 2})
    client.post("/api/practice-sets", json={"pattern_id": first, "count": 1})

    single, mixed = client.get("/api/practice-sets").json()

    assert single["pattern_id"] == first
    assert single["pattern_name"] == "最大公因數"
    assert single["items"][0]["pattern_id"] == first
    assert mixed["pattern_id"] is None
    assert mixed["pattern_name"] is None
    assert mixed["pattern_guides"] == {str(second): CUSTOM_GUIDE}
    assert {item["pattern_name"] for item in mixed["items"]} == {"最大公因數", "指數律"}


def test_get_solver_is_shared_across_requests():
    get_solver.cache_clear()
    try:
        assert get_solver() is get_solver()
    finally:
        get_solver.cache_clear()


class ConcurrencyTrackingSolver(FakeSolver):
    """沒有鎖的假 solver，記錄出題時同時進行中的呼叫數。"""

    def __init__(self) -> None:
        self.active = 0
        self.peak = 0
        self.calls = 0

    async def generate_practice(self, pattern_name: str, count: int, guide=None, examples=()):
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            await asyncio.sleep(0.01)
            self.calls += 1
            return await super().generate_practice(
                pattern_name, count, guide=guide, examples=examples
            )
        finally:
            self.active -= 1


def test_practice_set_generates_items_sequentially(client: TestClient):
    first, second = _seed_patterns(("因數與倍數", "最大公因數"), ("指數", "指數律"))
    solver = ConcurrencyTrackingSolver()
    app.dependency_overrides[get_solver] = lambda: solver

    response = client.post("/api/practice-sets", json={"pattern_ids": [first, second], "count": 6})

    assert response.status_code == 201
    assert len(response.json()["items"]) == 6
    assert solver.calls == 6
    assert solver.peak == 1


def test_redo_increments_and_decrements(client: TestClient):
    practice = _create_practice_set(client, count=1)
    path = f"/api/practice-sets/{practice['id']}/items/1/redo"

    assert client.post(path, json={"delta": 1}).json() == {"item_no": 1, "redo_count": 1}
    assert client.post(path, json={"delta": 1}).json()["redo_count"] == 2
    assert client.post(path, json={"delta": -1}).json()["redo_count"] == 1
    client.post(path, json={"delta": -1})
    assert client.post(path, json={"delta": -1}).json()["redo_count"] == 0


def test_redo_rejects_delta_other_than_plus_minus_one(client: TestClient):
    practice = _create_practice_set(client, count=1)
    path = f"/api/practice-sets/{practice['id']}/items/1/redo"

    for delta in (0, 2, -2, "1"):
        assert client.post(path, json={"delta": delta}).status_code == 422


def test_assist_toggles(client: TestClient):
    practice = _create_practice_set(client, count=1)
    path = f"/api/practice-sets/{practice['id']}/items/1/assist"

    assert client.post(path).json() == {"item_no": 1, "assisted": True}
    assert client.post(path).json() == {"item_no": 1, "assisted": False}


def test_redo_and_assist_return_404_for_missing_set_or_item(client: TestClient):
    practice = _create_practice_set(client, count=1)
    cases = [
        ("/api/practice-sets/999/items/1", "set_not_found"),
        (f"/api/practice-sets/{practice['id']}/items/9", "item_not_found"),
    ]
    for base, reason in cases:
        for response in (
            client.post(f"{base}/redo", json={"delta": 1}),
            client.post(f"{base}/assist"),
        ):
            assert response.status_code == 404
            assert response.json()["detail"]["reason"] == reason


def test_practice_log_items_include_redo_count_and_assisted(client: TestClient):
    practice = _create_practice_set(client, count=2)
    client.post(f"/api/practice-sets/{practice['id']}/items/1/redo", json={"delta": 1})
    client.post(f"/api/practice-sets/{practice['id']}/items/2/assist")

    items = client.get("/api/practice-sets").json()[0]["items"]

    assert [(item["redo_count"], item["assisted"]) for item in items] == [(1, False), (0, True)]


class CountingReportSolver(FakeSolver):
    """記下家長報告被呼叫幾次。"""

    def __init__(self) -> None:
        self.report_calls = 0

    async def generate_parent_report(self, facts):
        self.report_calls += 1
        return await super().generate_parent_report(facts)


def _use_solver(solver: FakeSolver) -> None:
    app.dependency_overrides[get_solver] = lambda: solver


def test_weekly_report_get_without_activity_returns_fixed_text_and_skips_model(
    client: TestClient,
):
    solver = CountingReportSolver()
    _use_solver(solver)

    got = client.get("/api/reports/weekly")
    posted = client.post("/api/reports/weekly", json={})

    for response in (got, posted):
        assert response.status_code == 200
        body = response.json()
        assert body["has_activity"] is False
        assert body["report"]["summary"] == "這週沒有練習紀錄"
        assert body["created_at"] is None
    assert solver.report_calls == 0


def test_weekly_report_get_before_generating_has_facts_but_no_report(client: TestClient):
    _create_practice_set(client, count=1)

    body = client.get("/api/reports/weekly").json()

    assert body["has_activity"] is True
    assert body["report"] is None
    assert body["facts"]["touched_not_accepted"][0]["pattern_name"] == "最大公因數"
    assert body["facts"]["coverage"][0]["pattern_count"] == 1


def test_weekly_report_post_stores_and_get_returns_saved_report(client: TestClient):
    solver = CountingReportSolver()
    _use_solver(solver)
    practice = _create_practice_set(client, count=1)
    client.post(f"/api/practice-sets/{practice['id']}/items/1/accept")

    created = client.post("/api/reports/weekly", json={})
    saved = client.get("/api/reports/weekly", params={"week_start": created.json()["week_start"]})

    assert created.status_code == 200
    assert created.json()["report"]["learned"] == ["又練了最大公因數"]
    assert created.json()["created_at"] is not None
    assert saved.json()["report"] == created.json()["report"]
    assert saved.json()["stale"] is False
    assert solver.report_calls == 1

    conn = db.connect(config.DB_PATH)
    try:
        row = conn.execute("SELECT * FROM agent_call ORDER BY id DESC").fetchone()
    finally:
        conn.close()
    assert row["kind"] == "parent_report"
    assert row["ok"] == 1


def test_weekly_report_regenerate_overwrites(client: TestClient):
    solver = CountingReportSolver()
    _use_solver(solver)
    _create_practice_set(client, count=1)

    first = client.post("/api/reports/weekly", json={}).json()
    second = client.post("/api/reports/weekly", json={"week_start": first["week_start"]}).json()

    assert solver.report_calls == 2
    assert second["created_at"] >= first["created_at"]
    conn = db.connect(config.DB_PATH)
    try:
        count = conn.execute("SELECT COUNT(*) FROM parent_report").fetchone()[0]
    finally:
        conn.close()
    assert count == 1


def test_weekly_report_marks_stale_after_new_accept(client: TestClient):
    practice = _create_practice_set(client, count=2)
    client.post("/api/reports/weekly", json={})

    client.post(f"/api/practice-sets/{practice['id']}/items/1/accept")
    body = client.get("/api/reports/weekly").json()

    assert body["report"] is not None
    assert body["stale"] is True


def test_weekly_report_rejects_future_or_misaligned_week(client: TestClient):
    current = date.fromisoformat(client.get("/api/reports/weekly").json()["week_start"])
    bad_weeks = [
        (current + timedelta(days=7)).isoformat(),
        (current + timedelta(days=1)).isoformat(),
        "not-a-date",
    ]
    for week in bad_weeks:
        got = client.get("/api/reports/weekly", params={"week_start": week})
        posted = client.post("/api/reports/weekly", json={"week_start": week})
        for response in (got, posted):
            assert response.status_code == 422
            assert response.json()["detail"]["reason"] == "invalid_week"


def test_weekly_report_maps_solver_errors(client: TestClient):
    _create_practice_set(client, count=1)

    class NotConfigured(FakeSolver):
        async def generate_parent_report(self, facts):
            raise LlmNotConfiguredError("沒有設定模型連線")

    class Broken(FakeSolver):
        async def generate_parent_report(self, facts):
            raise SolverError("模型兩次寫的家長報告都不合格")

    _use_solver(NotConfigured())
    not_configured = client.post("/api/reports/weekly", json={})
    _use_solver(Broken())
    broken = client.post("/api/reports/weekly", json={})

    assert not_configured.status_code == 503
    assert not_configured.json()["detail"]["reason"] == "llm_not_configured"
    assert broken.status_code == 502
    assert broken.json()["detail"]["reason"] == "agent_failed"
    body = client.get("/api/reports/weekly").json()
    assert body["report"] is None
    assert body["facts"]["coverage"]


def _seed_problem(pattern_id: int, problem_text: str, answer: str) -> None:
    """直接在題型底下塞一題原始題目（範例），不經過拍題。"""
    conn = db.connect(config.DB_PATH)
    try:
        row = conn.execute("SELECT category_id FROM pattern WHERE id = ?", (pattern_id,)).fetchone()
        db.create_problem(
            conn,
            image_path="",
            problem_text=problem_text,
            answer=answer,
            category_id=int(row["category_id"]),
            pattern_id=pattern_id,
            steps=[],
        )
    finally:
        conn.close()


def test_practice_set_passes_pattern_examples_and_guide_to_solver(client: TestClient):
    (pattern_id,) = _seed_patterns(("幾何", "長方形內的斜三角形（割補法）"))
    client.patch(f"/api/patterns/{pattern_id}/guide", json=CUSTOM_GUIDE)
    _seed_problem(pattern_id, "題目一：求三角形 DEF 的面積（以含 x 的式子表示）", "6x+21")
    _seed_problem(pattern_id, "題目二：求三角形 DEF 的面積（以含 x 的式子表示）", "2x+5")
    _seed_problem(pattern_id, "題目三：求三角形 DEF 的面積（以含 x 的式子表示）", "3x+1")
    calls: list[tuple[str, int, PatternGuide | None, list[tuple[str, str]]]] = []

    class SpySolver(FakeSolver):
        async def generate_practice(self, pattern_name, count, guide=None, examples=()):
            calls.append((pattern_name, count, guide, list(examples)))
            return await super().generate_practice(
                pattern_name, count, guide=guide, examples=examples
            )

    _use_solver(SpySolver())

    response = client.post("/api/practice-sets", json={"pattern_id": pattern_id, "count": 1})

    assert response.status_code == 201
    assert len(calls) == 1
    pattern_name, count, guide, examples = calls[0]
    assert pattern_name == "長方形內的斜三角形（割補法）"
    assert count == 1
    assert guide is not None and guide.model_dump() == CUSTOM_GUIDE
    assert len(examples) == config.PRACTICE_PROMPT_MAX_EXAMPLES == 2
    assert all("以含 x 的式子表示" in text for text, _answer in examples)
    assert all(answer.endswith(("x+21", "x+5")) for _text, answer in examples)


def test_practice_set_without_examples_still_generates(client: TestClient):
    (pattern_id,) = _seed_patterns(("因數與倍數", "最大公因數"))
    calls: list[tuple[list[tuple[str, str]], PatternGuide | None]] = []

    class SpySolver(FakeSolver):
        async def generate_practice(self, pattern_name, count, guide=None, examples=()):
            calls.append((list(examples), guide))
            return await super().generate_practice(
                pattern_name, count, guide=guide, examples=examples
            )

    _use_solver(SpySolver())

    response = client.post("/api/practice-sets", json={"pattern_id": pattern_id, "count": 1})

    assert response.status_code == 201
    body = response.json()
    assert len(body["items"]) == 1
    assert body["pattern_name"] == "最大公因數"
    assert calls == [([], None)]
