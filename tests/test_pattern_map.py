"""題型地圖的測試：完成組數與驗收回應（spec 0034）。"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.agent.service import FakeSolver
from app.deps import get_solver
from app.main import app

NOW = "2026-12-30T00:00:00+00:00"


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


def _pattern(client: TestClient, name: str) -> int:
    """在「指數」底下建一個題型，回傳 id。"""
    conn = db.connect()
    try:
        row = conn.execute("SELECT id FROM problem_type WHERE name = '指數'").fetchone()
        category_id = row["id"] if row else db.upsert_category(conn, "指數")
        cursor = conn.execute(
            "INSERT INTO pattern (category_id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (category_id, name, NOW, NOW),
        )
        conn.commit()
        assert cursor.lastrowid is not None
        return cursor.lastrowid
    finally:
        conn.close()


def _practice_set(client: TestClient, *pattern_ids: int | None) -> int:
    """建一個練習組，每個參數是一道類題的題型歸屬。"""
    conn = db.connect()
    try:
        set_id = conn.execute("INSERT INTO practice_set (created_at) VALUES (?)", (NOW,)).lastrowid
        assert set_id is not None
        for no, pattern_id in enumerate(pattern_ids, start=1):
            conn.execute(
                "INSERT INTO practice_item (practice_set_id, item_no, problem_text, pattern_id)"
                " VALUES (?, ?, ?, ?)",
                (set_id, no, f"第 {no} 題", pattern_id),
            )
        conn.commit()
        return set_id
    finally:
        conn.close()


def _accept(client: TestClient, set_id: int, item_no: int) -> dict:
    """按一次驗收，回傳回應。"""
    response = client.post(f"/api/practice-sets/{set_id}/items/{item_no}/accept")
    assert response.status_code == 200
    return response.json()


def _set_counts(client: TestClient) -> dict[str, int]:
    """題型名稱對完成組數。"""
    body = client.get("/api/patterns", params={"include_empty": "true"}).json()
    return {row["name"]: row["accepted_set_count"] for row in body}


def test_accepting_many_items_in_one_set_counts_one_set(client: TestClient):
    pattern = _pattern(client, "負指數")
    set_id = _practice_set(client, pattern, pattern, pattern)
    assert _set_counts(client) == {"負指數": 0}

    for item_no in (1, 2, 3):
        _accept(client, set_id, item_no)

    assert _set_counts(client) == {"負指數": 1}


def test_each_accepted_set_adds_one(client: TestClient):
    pattern = _pattern(client, "負指數")
    counts = [
        _accept(client, _practice_set(client, pattern), 1)["accepted_set_count"] for _ in range(3)
    ]

    assert counts == [1, 2, 3]
    assert _set_counts(client) == {"負指數": 3}


def test_mixed_set_counts_each_pattern_separately(client: TestClient):
    first, second = _pattern(client, "負指數"), _pattern(client, "同底數相乘")
    set_id = _practice_set(client, first, second, second)

    assert _accept(client, set_id, 1)["completed_new_set"] is True
    assert _set_counts(client) == {"負指數": 1, "同底數相乘": 0}

    result = _accept(client, set_id, 2)
    assert result["pattern_name"] == "同底數相乘"
    assert result["completed_new_set"] is True
    assert _set_counts(client) == {"負指數": 1, "同底數相乘": 1}


def test_accept_response_reports_new_set_only_for_first_item(client: TestClient):
    pattern = _pattern(client, "負指數")
    set_id = _practice_set(client, pattern, pattern)

    first = _accept(client, set_id, 1)
    second = _accept(client, set_id, 2)

    assert first["item_no"] == 1
    assert first["accepted_at"] is not None
    assert (first["pattern_name"], first["accepted_set_count"]) == ("負指數", 1)
    assert first["completed_new_set"] is True
    assert second["accepted_set_count"] == 1
    assert second["completed_new_set"] is False


def test_cancelling_only_reduces_count_when_no_accepted_item_is_left(client: TestClient):
    pattern = _pattern(client, "負指數")
    set_id = _practice_set(client, pattern, pattern)
    _accept(client, set_id, 1)
    _accept(client, set_id, 2)

    # 取消後剩一題已驗收，不能被誤認成「這組剛完成」。
    one_left = _accept(client, set_id, 1)
    assert (one_left["accepted_set_count"], one_left["completed_new_set"]) == (1, False)

    none_left = _accept(client, set_id, 2)
    assert (none_left["accepted_set_count"], none_left["completed_new_set"]) == (0, False)
    assert _set_counts(client) == {"負指數": 0}


def test_accepting_item_without_pattern_reports_no_progress(client: TestClient):
    result = _accept(client, _practice_set(client, None), 1)

    assert result["accepted_at"] is not None
    assert result["pattern_name"] is None
    assert result["accepted_set_count"] == 0
    assert result["completed_new_set"] is False


def test_merging_patterns_counts_a_shared_set_once(client: TestClient):
    first, second = _pattern(client, "負指數"), _pattern(client, "負數次方")
    shared = _practice_set(client, first, second)
    _accept(client, shared, 1)
    _accept(client, shared, 2)
    _accept(client, _practice_set(client, second), 1)

    response = client.post("/api/patterns/merge", json={"source_id": second, "target_id": first})

    assert response.status_code == 200
    assert _set_counts(client) == {"負指數": 2}


def test_single_pattern_summary_has_same_set_count_as_list(client: TestClient):
    pattern = _pattern(client, "負指數")
    _accept(client, _practice_set(client, pattern), 1)

    renamed = client.patch(f"/api/patterns/{pattern}", json={"name": "負的指數"})

    assert renamed.status_code == 200
    assert renamed.json()["accepted_set_count"] == 1
