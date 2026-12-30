"""匯入紀錄與批次復原的測試。"""

import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db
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
]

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


def _payload(
    category_name: str = "分數四則運算",
    pattern_name: str = "部分的部分",
    problem_texts: tuple[str, ...] = (PROBLEM_TEXT,),
) -> dict:
    """組一個最小的合法分享包。"""
    return {
        "format": "boymath-bundle",
        "format_version": 2,
        "exported_at": "2026-12-30T02:30:00+00:00",
        "scope": {"kind": "category", "name": category_name},
        "categories": [
            {
                "name": category_name,
                "patterns": [
                    {
                        "name": pattern_name,
                        "guide": GUIDE,
                        "problems": [
                            {
                                "problem_text": text,
                                "answer": "18 顆",
                                "thinking": None,
                                "steps": [
                                    {"no": no, "say": say, "why": why, "math": math}
                                    for no, say, math, why in STEPS
                                ],
                                "created_at": "2026-11-25T02:00:00+00:00",
                            }
                            for text in problem_texts
                        ],
                    }
                ],
            }
        ],
    }


def _import(client: TestClient, data: dict, filename: str = "bundle.json"):
    """送出匯入請求。"""
    raw = json.dumps(data, ensure_ascii=False).encode()
    return client.post("/api/import", files={"file": (filename, raw, "application/json")})


def _batches(client: TestClient) -> list[dict]:
    """取得匯入批次列表。"""
    response = client.get("/api/import-batches")
    assert response.status_code == 200
    return response.json()


# ---------- 資料模型與匯入歸屬 ----------


def test_old_database_gets_import_batch_column(tmp_path: Path):
    conn = db.connect(tmp_path / "old.db")
    conn.executescript(
        "CREATE TABLE problem_type (id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);"
        "CREATE TABLE pattern (id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " category_id INTEGER NOT NULL REFERENCES problem_type(id), name TEXT NOT NULL,"
        " created_at TEXT NOT NULL, updated_at TEXT NOT NULL, UNIQUE (category_id, name));"
        "CREATE TABLE problem (id INTEGER PRIMARY KEY AUTOINCREMENT, image_path TEXT NOT NULL,"
        " problem_text TEXT NOT NULL, answer TEXT NOT NULL,"
        " type_id INTEGER NOT NULL REFERENCES problem_type(id), created_at TEXT NOT NULL);"
        "INSERT INTO problem_type (name, created_at, updated_at)"
        " VALUES ('分數', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00');"
        "INSERT INTO problem (image_path, problem_text, answer, type_id, created_at)"
        " VALUES ('a.png', '舊題', '1', 1, '2026-01-01T00:00:00+00:00');"
    )
    conn.commit()

    db.init_db(conn)

    columns = {row["name"] for row in conn.execute("PRAGMA table_info(problem)")}
    assert "import_batch_id" in columns
    assert conn.execute("SELECT import_batch_id FROM problem").fetchone()[0] is None
    assert conn.execute("SELECT COUNT(*) FROM import_batch").fetchone()[0] == 0
    conn.close()


def test_import_records_batch_and_links_new_problems(client: TestClient):
    response = _import(client, _payload(problem_texts=(PROBLEM_TEXT, "第二題")), "分享包.json")

    assert response.status_code == 200
    summary = response.json()
    batches = _batches(client)
    assert len(batches) == 1
    batch = batches[0]
    assert batch["filename"] == "分享包.json"
    assert batch["imported_at"]
    assert batch["categories_created"] == summary["categories_created"] == 1
    assert batch["patterns_created"] == summary["patterns_created"] == 1
    assert batch["patterns_merged"] == summary["patterns_merged"] == 0
    assert batch["problems_added"] == summary["problems_added"] == 2
    assert batch["problems_skipped"] == summary["problems_skipped"] == 0
    assert batch["remaining"] == 2
    assert batch["reverted_at"] is None

    with _connect() as conn:
        linked = conn.execute(
            "SELECT COUNT(*) FROM problem WHERE import_batch_id = ?", (batch["id"],)
        )
        assert linked.fetchone()[0] == 2


def test_import_filename_is_cleaned(client: TestClient):
    _import(client, _payload(), "  ../dir/my bundle.json  ")

    batch = _batches(client)[0]
    assert batch["filename"] == "my bundle.json"


def test_import_blank_filename_stores_null(client: TestClient):
    raw = json.dumps(_payload(), ensure_ascii=False).encode()
    response = client.post("/api/import", files={"file": ("   ", raw, "application/json")})

    assert response.status_code == 200
    assert _batches(client)[0]["filename"] is None


def test_reimport_creates_zero_added_batch(client: TestClient):
    _import(client, _payload())

    second = _import(client, _payload())

    assert second.json()["problems_added"] == 0
    batches = _batches(client)
    assert len(batches) == 2
    newest = batches[0]
    assert newest["problems_added"] == 0
    assert newest["problems_skipped"] == 1
    assert newest["remaining"] == 0
    older = batches[1]
    assert older["problems_added"] == 1
    assert older["remaining"] == 1


def test_failed_import_leaves_no_batch(client: TestClient):
    broken = _payload()
    broken["categories"][0]["patterns"][0]["problems"][0]["steps"] = [
        {"no": 1, "say": "一", "why": "一", "math": "1"},
        {"no": 1, "say": "二", "why": "二", "math": "2"},
    ]

    response = _import(client, broken)

    assert response.status_code == 400
    assert _batches(client) == []
    with _connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM problem").fetchone()[0] == 0


def test_import_bundle_rolls_back_batch_on_sqlite_error(conn: sqlite3.Connection):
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
        db.import_bundle(conn, [good, broken], filename="broken.json")

    assert conn.execute("SELECT COUNT(*) FROM import_batch").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM problem").fetchone()[0] == 0


def test_list_import_batches_newest_first(client: TestClient):
    _import(client, _payload(), "first.json")
    _import(client, _payload(problem_texts=(PROBLEM_TEXT, "第二題")), "second.json")

    batches = _batches(client)

    assert [batch["filename"] for batch in batches] == ["second.json", "first.json"]


def test_list_import_batches_limit(client: TestClient):
    _import(client, _payload())
    _import(client, _payload())

    assert len(client.get("/api/import-batches", params={"limit": 1}).json()) == 1
    assert client.get("/api/import-batches", params={"limit": 0}).status_code == 422
    assert client.get("/api/import-batches", params={"limit": 201}).status_code == 422


# ---------- 批次復原 ----------


def test_revert_deletes_only_that_batch(client: TestClient):
    _import(client, _payload(problem_texts=(PROBLEM_TEXT, "包裡第二題")), "one.json")
    _import(client, _payload(problem_texts=("另一包的題",)), "two.json")
    batches = _batches(client)
    target = next(batch for batch in batches if batch["filename"] == "one.json")

    response = client.post(f"/api/import-batches/{target['id']}/revert")

    assert response.status_code == 200
    assert response.json() == {"problems_deleted": 2}
    categories = client.get("/api/categories").json()
    assert len(categories) == 1
    assert categories[0]["problem_count"] == 1
    detail = client.get(f"/api/categories/{categories[0]['id']}").json()
    assert [problem["problem_text"] for problem in detail["patterns"][0]["problems"]] == [
        "另一包的題"
    ]

    updated = next(batch for batch in _batches(client) if batch["id"] == target["id"])
    assert updated["remaining"] == 0
    assert updated["reverted_at"] is not None


def test_revert_removes_steps_and_keeps_other_steps(client: TestClient):
    _import(client, _payload(problem_texts=(PROBLEM_TEXT, "包裡第二題")), "one.json")
    _import(client, _payload(problem_texts=("另一包的題",)), "two.json")
    target = next(batch for batch in _batches(client) if batch["filename"] == "one.json")

    client.post(f"/api/import-batches/{target['id']}/revert")

    with _connect() as conn:
        rows = conn.execute(
            "SELECT p.problem_text, COUNT(s.id) AS steps FROM problem AS p"
            " LEFT JOIN solution_step AS s ON s.problem_id = p.id GROUP BY p.id"
        ).fetchall()
        assert [(row["problem_text"], row["steps"]) for row in rows] == [("另一包的題", 2)]
        assert conn.execute("SELECT COUNT(*) FROM solution_step").fetchone()[0] == 2


def test_revert_keeps_category_pattern_and_guide(client: TestClient):
    _import(client, _payload())
    batch = _batches(client)[0]
    category_id = client.get("/api/categories").json()[0]["id"]

    client.post(f"/api/import-batches/{batch['id']}/revert")

    assert client.get("/api/categories").json() == []
    with _connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM problem_type").fetchone()[0] == 1
        pattern = conn.execute("SELECT name, guide_json FROM pattern").fetchone()
        assert pattern["name"] == "部分的部分"
        assert json.loads(pattern["guide_json"])["tool"] == GUIDE["tool"]
    assert client.get(f"/api/categories/{category_id}").status_code == 200


def test_revert_deletes_problem_retyped_after_import(client: TestClient):
    _import(client, _payload(problem_texts=(PROBLEM_TEXT, "包裡第二題")))
    batch = _batches(client)[0]
    client.post("/api/categories", json={"name": "其他大分類"})
    other_category = next(
        category
        for category in client.get("/api/categories?include_empty=true").json()
        if category["name"] == "其他大分類"
    )
    detail = client.get(f"/api/categories/{client.get('/api/categories').json()[0]['id']}").json()
    problem = detail["patterns"][0]["problems"][0]
    client.patch(
        f"/api/problems/{problem['id']}/pattern",
        json={"category_name": "其他大分類", "pattern_name": "別的題型"},
    )
    assert other_category["id"]

    response = client.post(f"/api/import-batches/{batch['id']}/revert")

    assert response.json() == {"problems_deleted": 2}
    kept = client.get("/api/categories").json()
    assert kept == []
    with _connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM problem").fetchone()[0] == 0


def test_revert_skips_manually_deleted_problems(client: TestClient):
    _import(client, _payload(problem_texts=(PROBLEM_TEXT, "包裡第二題")))
    batch = _batches(client)[0]
    detail = client.get(f"/api/categories/{client.get('/api/categories').json()[0]['id']}").json()
    problem = detail["patterns"][0]["problems"][0]
    client.delete(f"/api/problems/{problem['id']}")
    before = _batches(client)[0]
    assert before["remaining"] == 1

    response = client.post(f"/api/import-batches/{batch['id']}/revert")

    assert response.json() == {"problems_deleted": 1}
    assert client.get("/api/categories").json() == []


def test_revert_when_all_problems_manually_deleted_returns_zero(client: TestClient):
    _import(client, _payload())
    batch = _batches(client)[0]
    detail = client.get(f"/api/categories/{client.get('/api/categories').json()[0]['id']}").json()
    problem = detail["patterns"][0]["problems"][0]
    client.delete(f"/api/problems/{problem['id']}")

    response = client.post(f"/api/import-batches/{batch['id']}/revert")

    assert response.status_code == 200
    assert response.json() == {"problems_deleted": 0}
    assert _batches(client)[0]["reverted_at"] is not None


def test_revert_unknown_batch_returns_404(client: TestClient):
    response = client.post("/api/import-batches/999/revert")

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "import_batch_not_found"


def test_revert_already_reverted_returns_409(client: TestClient):
    _import(client, _payload())
    batch = _batches(client)[0]
    client.post(f"/api/import-batches/{batch['id']}/revert")

    response = client.post(f"/api/import-batches/{batch['id']}/revert")

    assert response.status_code == 409
    assert response.json()["detail"]["reason"] == "import_batch_already_reverted"


def test_revert_writes_app_log(client: TestClient):
    _import(client, _payload(problem_texts=(PROBLEM_TEXT, "包裡第二題")))
    batch = _batches(client)[0]

    client.post(f"/api/import-batches/{batch['id']}/revert")

    with _connect() as conn:
        row = conn.execute(
            "SELECT level, detail FROM app_log WHERE event = 'import_reverted'"
        ).fetchone()
        assert row is not None
        assert row["level"] == "info"
        assert json.loads(row["detail"]) == {"batch_id": batch["id"], "problems_deleted": 2}
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM app_log WHERE event = 'image_delete_failed'"
            ).fetchone()[0]
            == 0
        )


def test_revert_does_not_touch_existing_problem(client: TestClient):
    _import(client, _payload(), "one.json")
    batch = _batches(client)[0]
    with _connect() as conn:
        db.create_problem(
            conn,
            image_path=config.NO_IMAGE,
            problem_text="本機自己拍的題",
            answer="1",
            category_id=1,
            pattern_id=1,
            steps=STEPS,
        )

    client.post(f"/api/import-batches/{batch['id']}/revert")

    detail = client.get(f"/api/categories/{client.get('/api/categories').json()[0]['id']}").json()
    assert [problem["problem_text"] for problem in detail["patterns"][0]["problems"]] == [
        "本機自己拍的題"
    ]


def test_revert_reports_remaining_in_list(client: TestClient):
    _import(client, _payload(problem_texts=(PROBLEM_TEXT, "包裡第二題")))
    batch = _batches(client)[0]
    detail = client.get(f"/api/categories/{client.get('/api/categories').json()[0]['id']}").json()
    problem = detail["patterns"][0]["problems"][0]
    client.delete(f"/api/problems/{problem['id']}")

    batches = _batches(client)

    current = next(item for item in batches if item["id"] == batch["id"])
    assert current["problems_added"] == 2
    assert current["remaining"] == 1
    assert current["reverted_at"] is None
