"""API 端點的測試。

用 TestClient 走真的 lifespan，資料庫與圖片目錄都指向暫存位置。
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db, images
from app.agent import providers
from app.agent.service import FakeSolver
from app.deps import get_solver
from app.main import app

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


async def _fixed_endpoint():
    """測試不要真的去探測端點，直接給第一個。"""
    return providers.ENDPOINTS[0]


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """把資料庫與圖片目錄換到暫存位置，並用假 solver 啟動 app。"""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "IMAGE_DIR", tmp_path / "images")
    monkeypatch.setattr(providers.resolver, "resolve", _fixed_endpoint)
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


def _image_files() -> list[Path]:
    """回傳目前題目圖片目錄裡的檔案。"""
    return list(config.IMAGE_DIR.iterdir()) if config.IMAGE_DIR.exists() else []


def test_health_reports_configured_model(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GLM_API_KEY", "test-key")

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert response.json()["model"] == "zai/glm-5.3-flash"


def test_health_reports_missing_key(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("GLM_API_KEY", raising=False)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"ok": False, "reason": "missing_api_key"}


def test_upload_problem_returns_category_pattern_and_guide(client: TestClient):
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
    _upload(client)

    response = client.get("/api/categories")

    assert response.status_code == 200
    assert response.json() == [
        {"id": 1, "name": "因數與倍數", "pattern_count": 1, "problem_count": 1}
    ]


def test_category_list_hides_categories_without_problems(client: TestClient):
    created = _upload(client)
    client.patch(
        f"/api/problems/{created['id']}/pattern",
        json={"category_name": "分數四則運算", "pattern_name": "部分的部分（兩層分率）"},
    )

    body = client.get("/api/categories").json()

    assert [row["name"] for row in body] == ["分數四則運算"]


def test_empty_category_is_still_reachable_by_id(client: TestClient):
    created = _upload(client)
    client.patch(
        f"/api/problems/{created['id']}/pattern",
        json={"category_name": "分數四則運算", "pattern_name": "部分的部分（兩層分率）"},
    )

    response = client.get(f"/api/categories/{created['category_id']}")

    assert response.status_code == 200
    assert response.json()["patterns"] == []


def test_category_detail_includes_pattern_guide_and_steps(client: TestClient):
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


def test_merge_categories_endpoint(client: TestClient):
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
    _upload(client)
    conn = db.connect(config.DB_PATH)
    try:
        other = db.upsert_category(conn, "分數四則運算")
    finally:
        conn.close()

    response = client.patch(f"/api/categories/{other}", json={"name": "因數與倍數"})

    assert response.status_code == 409
    assert response.json()["detail"]["reason"] == "category_name_taken"
    assert client.get(f"/api/categories/{other}").json()["name"] == "分數四則運算"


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
    created = _upload(client)

    response = client.get("/api/patterns")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["id"] == created["pattern_id"]
    assert body[0]["category_name"] == "因數與倍數"
    assert body[0]["name"] == "最大公因數"
    assert body[0]["problem_count"] == 1
    assert body[0]["has_guide"] is True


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


def test_reassigning_problem_creates_category_and_pattern(client: TestClient):
    created = _upload(client)

    response = client.patch(
        f"/api/problems/{created['id']}/pattern",
        json={"category_name": "分數四則運算", "pattern_name": "部分的部分（兩層分率）"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["category_name"] == "分數四則運算"
    assert body["pattern_name"] == "部分的部分（兩層分率）"
    names = [row["name"] for row in client.get("/api/categories").json()]
    assert "分數四則運算" in names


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


def test_practice_records_agent_call(client: TestClient):
    created = _upload(client)
    client.post("/api/practice-sets", json={"pattern_id": created["pattern_id"], "count": 2})

    conn = db.connect(config.DB_PATH)
    try:
        rows = conn.execute("SELECT kind, ok FROM agent_call ORDER BY id").fetchall()
    finally:
        conn.close()

    assert [row["kind"] for row in rows] == ["solve_problem", "generate_practice"]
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
