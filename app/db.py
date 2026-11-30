"""SQLite 存取層。

所有 SQL 字串只出現在這個模組；其他模組一律呼叫這裡的函式。
函式都吃一個 sqlite3.Connection，讓測試可以用暫存資料庫。
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS problem_type (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  name        TEXT NOT NULL UNIQUE,
  guide_json  TEXT,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pattern (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  category_id INTEGER NOT NULL REFERENCES problem_type(id),
  name        TEXT NOT NULL,
  guide_json  TEXT,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL,
  UNIQUE (category_id, name)
);

CREATE TABLE IF NOT EXISTS problem (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  image_path   TEXT NOT NULL,
  problem_text TEXT NOT NULL,
  answer       TEXT NOT NULL,
  type_id      INTEGER NOT NULL REFERENCES problem_type(id),
  pattern_id   INTEGER REFERENCES pattern(id),
  thinking_json TEXT,
  created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS solution_step (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  problem_id INTEGER NOT NULL REFERENCES problem(id) ON DELETE CASCADE,
  step_no    INTEGER NOT NULL,
  say        TEXT NOT NULL,
  why        TEXT,
  math       TEXT,
  UNIQUE (problem_id, step_no)
);

CREATE TABLE IF NOT EXISTS practice_set (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  type_id    INTEGER NOT NULL REFERENCES problem_type(id),
  pattern_id INTEGER REFERENCES pattern(id),
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS practice_item (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  practice_set_id INTEGER NOT NULL REFERENCES practice_set(id) ON DELETE CASCADE,
  item_no         INTEGER NOT NULL,
  problem_text    TEXT NOT NULL,
  tip             TEXT,
  answer          TEXT,
  UNIQUE (practice_set_id, item_no)
);

CREATE TABLE IF NOT EXISTS agent_call (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  kind        TEXT NOT NULL,
  model       TEXT NOT NULL,
  prompt      TEXT NOT NULL,
  raw_output  TEXT NOT NULL,
  ok          INTEGER NOT NULL,
  error       TEXT,
  duration_ms INTEGER,
  created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_log (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  level      TEXT NOT NULL,
  event      TEXT NOT NULL,
  detail     TEXT,
  created_at TEXT NOT NULL
);
"""

DEFAULT_PATTERN_NAME = "未分類題型"


def utc_now() -> str:
    """回傳現在時間的 ISO 8601 字串（UTC）。"""
    return datetime.now(UTC).isoformat(timespec="seconds")


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    """開啟資料庫連線，並開啟外鍵檢查。

    FastAPI 會把同步端點丟到 threadpool 執行，那條執行緒不一定和建立連線的
    執行緒相同，所以必須關掉 sqlite3 的同執行緒檢查。一條連線只給一個請求用，
    不會有跨執行緒同時操作的情形。
    """
    path = db_path or config.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _add_column_if_missing(
    conn: sqlite3.Connection, table: str, column: str, column_type: str
) -> None:
    """舊資料庫補欄位；新資料庫已經有欄位時不動。"""
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {column_type}")


def _first_pattern_id(conn: sqlite3.Connection, category_id: int) -> int:
    """取得大分類底下的第一個題型；沒有就建立預設題型。"""
    row = conn.execute(
        "SELECT id FROM pattern WHERE category_id = ? ORDER BY id LIMIT 1", (category_id,)
    ).fetchone()
    if row is not None:
        return int(row["id"])
    now = utc_now()
    cursor = conn.execute(
        "INSERT INTO pattern (category_id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (category_id, DEFAULT_PATTERN_NAME, now, now),
    )
    return int(cursor.lastrowid or 0)


def _backfill_patterns(conn: sqlite3.Connection) -> None:
    """把舊資料掛到題型：每個有題目的大分類至少有一個預設題型。"""
    now = utc_now()
    categories = conn.execute(
        "SELECT c.id FROM problem_type AS c"
        " WHERE EXISTS (SELECT 1 FROM problem AS p WHERE p.type_id = c.id)"
        " AND NOT EXISTS (SELECT 1 FROM pattern AS pat WHERE pat.category_id = c.id)"
    ).fetchall()
    for row in categories:
        conn.execute(
            "INSERT INTO pattern (category_id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (row["id"], DEFAULT_PATTERN_NAME, now, now),
        )

    problems = conn.execute("SELECT id, type_id FROM problem WHERE pattern_id IS NULL").fetchall()
    for problem in problems:
        pattern_id = _first_pattern_id(conn, problem["type_id"])
        conn.execute("UPDATE problem SET pattern_id = ? WHERE id = ?", (pattern_id, problem["id"]))

    sets = conn.execute("SELECT id, type_id FROM practice_set WHERE pattern_id IS NULL").fetchall()
    for practice_set in sets:
        pattern_id = _first_pattern_id(conn, practice_set["type_id"])
        conn.execute(
            "UPDATE practice_set SET pattern_id = ? WHERE id = ?",
            (pattern_id, practice_set["id"]),
        )
    conn.commit()


def init_db(conn: sqlite3.Connection) -> None:
    """建立所有資料表；舊資料庫補欄位並把舊題目掛到預設題型。"""
    conn.executescript(SCHEMA)
    _add_column_if_missing(conn, "problem_type", "guide_json", "TEXT")
    _add_column_if_missing(conn, "problem", "pattern_id", "INTEGER REFERENCES pattern(id)")
    _add_column_if_missing(conn, "problem", "thinking_json", "TEXT")
    _add_column_if_missing(conn, "solution_step", "why", "TEXT")
    _add_column_if_missing(conn, "practice_set", "pattern_id", "INTEGER REFERENCES pattern(id)")
    _backfill_patterns(conn)
    conn.commit()


def upsert_category(conn: sqlite3.Connection, name: str) -> int:
    """取得同名大分類的 id；不存在就建立。"""
    now = utc_now()
    conn.execute(
        "INSERT INTO problem_type (name, created_at, updated_at) VALUES (?, ?, ?)"
        " ON CONFLICT(name) DO UPDATE SET updated_at = excluded.updated_at",
        (name, now, now),
    )
    conn.commit()
    row = conn.execute("SELECT id FROM problem_type WHERE name = ?", (name,)).fetchone()
    return int(row["id"])


def list_categories(conn: sqlite3.Connection, query: str = "") -> list[sqlite3.Row]:
    """列出大分類與各自的題型數、題目數，可依名稱模糊查詢。"""
    pattern = f"%{query}%"
    return conn.execute(
        "SELECT c.id, c.name,"
        " (SELECT COUNT(*) FROM pattern AS pat WHERE pat.category_id = c.id"
        "   AND EXISTS (SELECT 1 FROM problem AS p WHERE p.pattern_id = pat.id))"
        "   AS pattern_count,"
        " (SELECT COUNT(*) FROM problem AS p WHERE p.type_id = c.id) AS problem_count"
        " FROM problem_type AS c"
        " WHERE c.name LIKE ?"
        " ORDER BY c.name",
        (pattern,),
    ).fetchall()


def get_category(conn: sqlite3.Connection, category_id: int) -> sqlite3.Row | None:
    """取得單一大分類。"""
    return conn.execute("SELECT id, name FROM problem_type WHERE id = ?", (category_id,)).fetchone()


def upsert_pattern(conn: sqlite3.Connection, category_id: int, name: str) -> int:
    """取得同一個大分類下的同名題型；不存在就建立。"""
    now = utc_now()
    conn.execute(
        "INSERT INTO pattern (category_id, name, created_at, updated_at) VALUES (?, ?, ?, ?)"
        " ON CONFLICT(category_id, name) DO UPDATE SET updated_at = excluded.updated_at",
        (category_id, name, now, now),
    )
    conn.commit()
    row = conn.execute(
        "SELECT id FROM pattern WHERE category_id = ? AND name = ?", (category_id, name)
    ).fetchone()
    return int(row["id"])


def get_pattern(conn: sqlite3.Connection, pattern_id: int) -> sqlite3.Row | None:
    """取得單一題型（含大分類名稱與題型卡）。"""
    return conn.execute(
        "SELECT pat.id, pat.category_id, pat.name, pat.guide_json, c.name AS category_name"
        " FROM pattern AS pat JOIN problem_type AS c ON c.id = pat.category_id"
        " WHERE pat.id = ?",
        (pattern_id,),
    ).fetchone()


def list_patterns_by_category(conn: sqlite3.Connection, category_id: int) -> list[sqlite3.Row]:
    """列出某個大分類底下的題型與題目數。"""
    return conn.execute(
        "SELECT pat.id, pat.name, pat.guide_json,"
        " (SELECT COUNT(*) FROM problem AS p WHERE p.pattern_id = pat.id) AS problem_count"
        " FROM pattern AS pat"
        " WHERE pat.category_id = ?"
        " ORDER BY pat.name",
        (category_id,),
    ).fetchall()


def list_patterns(conn: sqlite3.Connection, query: str = "") -> list[sqlite3.Row]:
    """列出所有題型，供考前複習選題；只回有題目的。"""
    pattern = f"%{query}%"
    return conn.execute(
        "SELECT pat.id, pat.category_id, pat.name, pat.guide_json,"
        " c.name AS category_name,"
        " (SELECT COUNT(*) FROM problem AS p WHERE p.pattern_id = pat.id) AS problem_count"
        " FROM pattern AS pat JOIN problem_type AS c ON c.id = pat.category_id"
        " WHERE (pat.name LIKE ? OR c.name LIKE ?)"
        " AND EXISTS (SELECT 1 FROM problem AS p WHERE p.pattern_id = pat.id)"
        " ORDER BY c.name, pat.name",
        (pattern, pattern),
    ).fetchall()


def set_pattern_guide(conn: sqlite3.Connection, pattern_id: int, guide_json: str) -> None:
    """寫入題型卡；呼叫端決定什麼時候要覆寫。"""
    conn.execute(
        "UPDATE pattern SET guide_json = ?, updated_at = ? WHERE id = ?",
        (guide_json, utc_now(), pattern_id),
    )
    conn.commit()


def rename_pattern(conn: sqlite3.Connection, pattern_id: int, name: str) -> None:
    """改題型名稱；同一個大分類下不能重名。"""
    conn.execute(
        "UPDATE pattern SET name = ?, updated_at = ? WHERE id = ?",
        (name, utc_now(), pattern_id),
    )
    conn.commit()


def rename_category(conn: sqlite3.Connection, category_id: int, name: str) -> None:
    """改大分類名稱；只動 problem_type，題型、題目與題型卡都不動。"""
    conn.execute(
        "UPDATE problem_type SET name = ?, updated_at = ? WHERE id = ?",
        (name, utc_now(), category_id),
    )
    conn.commit()


def move_pattern(conn: sqlite3.Connection, pattern_id: int, category_id: int) -> int:
    """把題型搬到另一個大分類；同名題型合併，回傳搬完後的題型 id。"""
    now = utc_now()
    try:
        source = conn.execute(
            "SELECT id, category_id, name, guide_json FROM pattern WHERE id = ?",
            (pattern_id,),
        ).fetchone()
        assert source is not None
        existing = conn.execute(
            "SELECT id, guide_json FROM pattern WHERE category_id = ? AND name = ?",
            (category_id, source["name"]),
        ).fetchone()
        if existing is not None and int(existing["id"]) != pattern_id:
            target_id = int(existing["id"])
            conn.execute(
                "UPDATE problem SET pattern_id = ?, type_id = ? WHERE pattern_id = ?",
                (target_id, category_id, pattern_id),
            )
            conn.execute(
                "UPDATE practice_set SET pattern_id = ?, type_id = ? WHERE pattern_id = ?",
                (target_id, category_id, pattern_id),
            )
            if existing["guide_json"] is None and source["guide_json"] is not None:
                conn.execute(
                    "UPDATE pattern SET guide_json = ?, updated_at = ? WHERE id = ?",
                    (source["guide_json"], now, target_id),
                )
            conn.execute("DELETE FROM pattern WHERE id = ?", (pattern_id,))
        else:
            target_id = pattern_id
            conn.execute(
                "UPDATE pattern SET category_id = ?, updated_at = ? WHERE id = ?",
                (category_id, now, pattern_id),
            )
            conn.execute(
                "UPDATE problem SET type_id = ? WHERE pattern_id = ?",
                (category_id, pattern_id),
            )
            conn.execute(
                "UPDATE practice_set SET type_id = ? WHERE pattern_id = ?",
                (category_id, pattern_id),
            )
        conn.commit()
        return target_id
    except sqlite3.Error:
        conn.rollback()
        raise


def merge_categories(conn: sqlite3.Connection, source_id: int, target_id: int) -> None:
    """把來源大分類的題型與題目併到目標；同名題型合併，來源大分類刪除。"""
    now = utc_now()
    try:
        source_patterns = conn.execute(
            "SELECT id, name, guide_json FROM pattern WHERE category_id = ? ORDER BY id",
            (source_id,),
        ).fetchall()
        for pattern in source_patterns:
            existing = conn.execute(
                "SELECT id, guide_json FROM pattern WHERE category_id = ? AND name = ?",
                (target_id, pattern["name"]),
            ).fetchone()
            if existing is not None:
                target_pattern_id = int(existing["id"])
                conn.execute(
                    "UPDATE problem SET pattern_id = ?, type_id = ? WHERE pattern_id = ?",
                    (target_pattern_id, target_id, pattern["id"]),
                )
                conn.execute(
                    "UPDATE practice_set SET pattern_id = ?, type_id = ? WHERE pattern_id = ?",
                    (target_pattern_id, target_id, pattern["id"]),
                )
                if existing["guide_json"] is None and pattern["guide_json"] is not None:
                    conn.execute(
                        "UPDATE pattern SET guide_json = ?, updated_at = ? WHERE id = ?",
                        (pattern["guide_json"], now, target_pattern_id),
                    )
                conn.execute("DELETE FROM pattern WHERE id = ?", (pattern["id"],))
            else:
                conn.execute(
                    "UPDATE pattern SET category_id = ?, updated_at = ? WHERE id = ?",
                    (target_id, now, pattern["id"]),
                )
                conn.execute(
                    "UPDATE problem SET type_id = ? WHERE pattern_id = ?",
                    (target_id, pattern["id"]),
                )
                conn.execute(
                    "UPDATE practice_set SET type_id = ? WHERE pattern_id = ?",
                    (target_id, pattern["id"]),
                )

        conn.execute("UPDATE problem SET type_id = ? WHERE type_id = ?", (target_id, source_id))
        conn.execute(
            "UPDATE practice_set SET type_id = ? WHERE type_id = ?", (target_id, source_id)
        )
        conn.execute("DELETE FROM problem_type WHERE id = ?", (source_id,))
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        raise


def create_problem(
    conn: sqlite3.Connection,
    *,
    image_path: str,
    problem_text: str,
    answer: str,
    category_id: int,
    pattern_id: int,
    steps: Sequence[tuple[int, str, str | None, str | None]],
    thinking_json: str | None = None,
) -> int:
    """寫入一道題目、它的思考層與解題步驟，回傳題目 id。"""
    now = utc_now()
    cursor = conn.execute(
        "INSERT INTO problem (image_path, problem_text, answer, type_id, pattern_id,"
        " thinking_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (image_path, problem_text, answer, category_id, pattern_id, thinking_json, now),
    )
    problem_id = int(cursor.lastrowid or 0)
    conn.executemany(
        "INSERT INTO solution_step (problem_id, step_no, say, math, why) VALUES (?, ?, ?, ?, ?)",
        [(problem_id, no, say, math, why) for no, say, math, why in steps],
    )
    conn.commit()
    return problem_id


def get_problem(conn: sqlite3.Connection, problem_id: int) -> sqlite3.Row | None:
    """取得單一題目（含大分類、題型名稱與思考層）。"""
    return conn.execute(
        "SELECT p.id, p.image_path, p.problem_text, p.answer, p.type_id, p.pattern_id,"
        " p.thinking_json, p.created_at, c.name AS category_name, pat.name AS pattern_name"
        " FROM problem AS p"
        " JOIN problem_type AS c ON c.id = p.type_id"
        " LEFT JOIN pattern AS pat ON pat.id = p.pattern_id"
        " WHERE p.id = ?",
        (problem_id,),
    ).fetchone()


def get_steps(conn: sqlite3.Connection, problem_id: int) -> list[sqlite3.Row]:
    """取得一道題目的解題步驟，依序號排序。"""
    return conn.execute(
        "SELECT step_no, say, why, math FROM solution_step WHERE problem_id = ? ORDER BY step_no",
        (problem_id,),
    ).fetchall()


def delete_problem(conn: sqlite3.Connection, problem_id: int) -> str | None:
    """刪除一道題目與它的解題步驟，回傳照片路徑；找不到回 None。"""
    row = conn.execute("SELECT image_path FROM problem WHERE id = ?", (problem_id,)).fetchone()
    if row is None:
        return None
    try:
        conn.execute("DELETE FROM solution_step WHERE problem_id = ?", (problem_id,))
        conn.execute("DELETE FROM problem WHERE id = ?", (problem_id,))
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        raise
    return str(row["image_path"])


def list_problems_by_pattern(conn: sqlite3.Connection, pattern_id: int) -> list[sqlite3.Row]:
    """列出某個題型底下的題目。"""
    return conn.execute(
        "SELECT id, problem_text, answer, thinking_json, created_at FROM problem"
        " WHERE pattern_id = ? ORDER BY created_at DESC",
        (pattern_id,),
    ).fetchall()


def count_problems_by_pattern(conn: sqlite3.Connection, pattern_id: int) -> int:
    """回傳某個題型底下有幾道題目。"""
    row = conn.execute(
        "SELECT COUNT(*) AS count FROM problem WHERE pattern_id = ?", (pattern_id,)
    ).fetchone()
    return int(row["count"])


def set_problem_pattern(
    conn: sqlite3.Connection, problem_id: int, pattern_id: int, category_id: int
) -> None:
    """把題目改掛到另一個題型，同時更新大分類。"""
    conn.execute(
        "UPDATE problem SET pattern_id = ?, type_id = ? WHERE id = ?",
        (pattern_id, category_id, problem_id),
    )
    conn.commit()


def create_practice_set(
    conn: sqlite3.Connection,
    *,
    pattern_id: int,
    category_id: int,
    items: Sequence[tuple[int, str, str | None, str | None]],
) -> int:
    """寫入一個練習組與它的類題，回傳練習組 id。"""
    now = utc_now()
    cursor = conn.execute(
        "INSERT INTO practice_set (type_id, pattern_id, created_at) VALUES (?, ?, ?)",
        (category_id, pattern_id, now),
    )
    set_id = int(cursor.lastrowid or 0)
    conn.executemany(
        "INSERT INTO practice_item (practice_set_id, item_no, problem_text, tip, answer)"
        " VALUES (?, ?, ?, ?, ?)",
        [(set_id, no, text, tip, answer) for no, text, tip, answer in items],
    )
    conn.commit()
    return set_id


def get_practice_set(conn: sqlite3.Connection, set_id: int) -> sqlite3.Row | None:
    """取得單一練習組。"""
    return conn.execute(
        "SELECT id, type_id, pattern_id, created_at FROM practice_set WHERE id = ?", (set_id,)
    ).fetchone()


def list_practice_items(conn: sqlite3.Connection, set_id: int) -> list[sqlite3.Row]:
    """取得練習組底下的類題，依序號排序。"""
    return conn.execute(
        "SELECT item_no, problem_text, tip, answer FROM practice_item"
        " WHERE practice_set_id = ? ORDER BY item_no",
        (set_id,),
    ).fetchall()


def get_practice_item(conn: sqlite3.Connection, set_id: int, item_no: int) -> sqlite3.Row | None:
    """取得練習組裡的一道類題。"""
    return conn.execute(
        "SELECT item_no, problem_text, answer FROM practice_item"
        " WHERE practice_set_id = ? AND item_no = ?",
        (set_id, item_no),
    ).fetchone()


def write_agent_call(
    conn: sqlite3.Connection,
    *,
    kind: str,
    model: str,
    prompt: str,
    raw_output: str,
    ok: bool,
    error: str | None = None,
    duration_ms: int | None = None,
) -> int:
    """記錄一次 agent 呼叫的完整輸入與輸出。"""
    cursor = conn.execute(
        "INSERT INTO agent_call (kind, model, prompt, raw_output, ok, error, duration_ms,"
        " created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (kind, model, prompt, raw_output, int(ok), error, duration_ms, utc_now()),
    )
    conn.commit()
    return int(cursor.lastrowid or 0)


def write_log(
    conn: sqlite3.Connection,
    *,
    level: str,
    event: str,
    detail: str | None = None,
) -> int:
    """寫一筆應用程式日誌。"""
    cursor = conn.execute(
        "INSERT INTO app_log (level, event, detail, created_at) VALUES (?, ?, ?, ?)",
        (level, event, detail, utc_now()),
    )
    conn.commit()
    return int(cursor.lastrowid or 0)
