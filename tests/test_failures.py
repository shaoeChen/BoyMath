"""失敗路徑的測試：agent 出錯時要留下 agent_call 與 app_log。"""

from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.agent import providers
from app.agent.service import MissingApiKeyError, PiNotFoundError, SolverError
from app.deps import get_solver
from app.main import app

PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00"
    b"\x00\x00IEND\xaeB`\x82"
)


async def _fixed_endpoint():
    """測試不要真的去探測端點，直接給第一個。"""
    return providers.ENDPOINTS[0]


class BrokenSolver:
    """每次都失敗的 solver，用來驗證錯誤處理。"""

    async def solve(self, image: bytes, mime_type: str, known: Sequence[tuple[str, Sequence[str]]]):
        del image, mime_type, known
        raise SolverError("agent 回了看不懂的東西")

    async def generate_practice(self, pattern_name: str, count: int):
        del pattern_name, count
        raise SolverError("agent 回了看不懂的東西")

    async def solve_practice(self, problem_text: str, answer: str | None):
        del problem_text, answer
        raise SolverError("agent 回了看不懂的東西")

    async def generate_pattern_guide(
        self, category_name: str, pattern_name: str, example_text: str
    ):
        del category_name, pattern_name, example_text
        raise SolverError("agent 回了看不懂的東西")


class NoKeySolver:
    """沒有金鑰的 solver，用來驗證 503 與提示。"""

    async def solve(self, image: bytes, mime_type: str, known: Sequence[tuple[str, Sequence[str]]]):
        del image, mime_type, known
        raise MissingApiKeyError("沒有設定 GLM_API_KEY")

    async def generate_practice(self, pattern_name: str, count: int):
        del pattern_name, count
        raise MissingApiKeyError("沒有設定 GLM_API_KEY")

    async def solve_practice(self, problem_text: str, answer: str | None):
        del problem_text, answer
        raise MissingApiKeyError("沒有設定 GLM_API_KEY")

    async def generate_pattern_guide(
        self, category_name: str, pattern_name: str, example_text: str
    ):
        del category_name, pattern_name, example_text
        raise MissingApiKeyError("沒有設定 GLM_API_KEY")


class NoPiSolver:
    """找不到 Pi 的 solver，用來驗證 503 與提示。"""

    async def solve(self, image: bytes, mime_type: str, known: Sequence[tuple[str, Sequence[str]]]):
        del image, mime_type, known
        raise PiNotFoundError("找不到 pi，請先安裝 Pi")

    async def generate_practice(self, pattern_name: str, count: int):
        del pattern_name, count
        raise PiNotFoundError("找不到 pi，請先安裝 Pi")

    async def solve_practice(self, problem_text: str, answer: str | None):
        del problem_text, answer
        raise PiNotFoundError("找不到 pi，請先安裝 Pi")

    async def generate_pattern_guide(
        self, category_name: str, pattern_name: str, example_text: str
    ):
        del category_name, pattern_name, example_text
        raise PiNotFoundError("找不到 pi，請先安裝 Pi")


@pytest.fixture
def failing_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "IMAGE_DIR", tmp_path / "images")
    monkeypatch.setattr(providers.resolver, "resolve", _fixed_endpoint)
    app.dependency_overrides[get_solver] = BrokenSolver
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_solve_failure_returns_502_with_reason(failing_client: TestClient):
    response = failing_client.post(
        "/api/problems", files={"image": ("problem.png", PNG_BYTES, "image/png")}
    )

    assert response.status_code == 502
    assert response.json()["detail"]["reason"] == "agent_failed"


def test_solve_failure_is_recorded(failing_client: TestClient):
    failing_client.post("/api/problems", files={"image": ("problem.png", PNG_BYTES, "image/png")})

    conn = db.connect(config.DB_PATH)
    try:
        call = conn.execute("SELECT * FROM agent_call").fetchone()
        log = conn.execute("SELECT * FROM app_log").fetchone()
    finally:
        conn.close()

    assert call["ok"] == 0
    assert call["error"] == "agent 回了看不懂的東西"
    assert log["event"] == "solve_failed"


def test_empty_image_is_rejected(failing_client: TestClient):
    response = failing_client.post(
        "/api/problems", files={"image": ("problem.png", b"", "image/png")}
    )

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "empty_image"


def test_missing_api_key_returns_503(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "IMAGE_DIR", tmp_path / "images")
    monkeypatch.setattr(providers.resolver, "resolve", _fixed_endpoint)
    app.dependency_overrides[get_solver] = NoKeySolver
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/problems", files={"image": ("problem.png", PNG_BYTES, "image/png")}
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["detail"]["reason"] == "missing_api_key"

    conn = db.connect(config.DB_PATH)
    try:
        events = [row["event"] for row in conn.execute("SELECT event FROM app_log")]
    finally:
        conn.close()
    assert "missing_api_key" in events


def test_missing_pi_returns_503(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "IMAGE_DIR", tmp_path / "images")
    monkeypatch.setattr(providers.resolver, "resolve", _fixed_endpoint)
    app.dependency_overrides[get_solver] = NoPiSolver
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/problems", files={"image": ("problem.png", PNG_BYTES, "image/png")}
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["detail"]["reason"] == "pi_not_found"


def _seed_practice_set() -> int:
    """直接在資料庫放一組類題，避開會失敗的解題流程。"""
    conn = db.connect(config.DB_PATH)
    try:
        category_id = db.upsert_category(conn, "因數與倍數")
        pattern_id = db.upsert_pattern(conn, category_id, "最大公因數")
        return db.create_practice_set(
            conn,
            pattern_id=pattern_id,
            category_id=category_id,
            items=[(1, "求 24 與 36 的最大公因數", None, "12")],
        )
    finally:
        conn.close()


def test_practice_solution_failure_returns_502(failing_client: TestClient):
    set_id = _seed_practice_set()

    response = failing_client.post(f"/api/practice-sets/{set_id}/items/1/solution")

    assert response.status_code == 502
    assert response.json()["detail"]["reason"] == "agent_failed"


def test_practice_solution_failure_is_recorded(failing_client: TestClient):
    set_id = _seed_practice_set()

    failing_client.post(f"/api/practice-sets/{set_id}/items/1/solution")

    conn = db.connect(config.DB_PATH)
    try:
        call = conn.execute("SELECT * FROM agent_call ORDER BY id DESC").fetchone()
        log = conn.execute("SELECT * FROM app_log ORDER BY id DESC").fetchone()
    finally:
        conn.close()

    assert call["ok"] == 0
    assert log["event"] == "practice_solution_failed"


def test_practice_solution_missing_api_key_returns_503(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "IMAGE_DIR", tmp_path / "images")
    monkeypatch.setattr(providers.resolver, "resolve", _fixed_endpoint)
    app.dependency_overrides[get_solver] = NoKeySolver
    try:
        with TestClient(app) as client:
            set_id = _seed_practice_set()
            response = client.post(f"/api/practice-sets/{set_id}/items/1/solution")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["detail"]["reason"] == "missing_api_key"


def _seed_pattern() -> int:
    """直接在資料庫放一個題型，避開會失敗的解題流程。"""
    conn = db.connect(config.DB_PATH)
    try:
        category_id = db.upsert_category(conn, "因數與倍數")
        return db.upsert_pattern(conn, category_id, "最大公因數")
    finally:
        conn.close()


def test_pattern_guide_failure_returns_502(failing_client: TestClient):
    pattern_id = _seed_pattern()

    response = failing_client.post(f"/api/patterns/{pattern_id}/guide")

    assert response.status_code == 502
    assert response.json()["detail"]["reason"] == "agent_failed"


def test_pattern_guide_failure_is_recorded(failing_client: TestClient):
    pattern_id = _seed_pattern()

    failing_client.post(f"/api/patterns/{pattern_id}/guide")

    conn = db.connect(config.DB_PATH)
    try:
        call = conn.execute("SELECT * FROM agent_call ORDER BY id DESC").fetchone()
        log = conn.execute("SELECT * FROM app_log ORDER BY id DESC").fetchone()
    finally:
        conn.close()

    assert call["ok"] == 0
    assert log["event"] == "pattern_guide_failed"
