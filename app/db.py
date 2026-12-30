"""SQLite 存取層。

所有 SQL 字串只出現在這個模組；其他模組一律呼叫這裡的函式。
函式都吃一個 sqlite3.Connection，讓測試可以用暫存資料庫。
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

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

CREATE TABLE IF NOT EXISTS import_batch (
  id                   INTEGER PRIMARY KEY AUTOINCREMENT,
  filename             TEXT,
  imported_at          TEXT NOT NULL,
  categories_created   INTEGER NOT NULL DEFAULT 0,
  patterns_created     INTEGER NOT NULL DEFAULT 0,
  patterns_merged      INTEGER NOT NULL DEFAULT 0,
  problems_added       INTEGER NOT NULL DEFAULT 0,
  problems_skipped     INTEGER NOT NULL DEFAULT 0,
  reverted_at          TEXT
);

CREATE TABLE IF NOT EXISTS problem (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  image_path   TEXT NOT NULL,
  problem_text TEXT NOT NULL,
  answer       TEXT NOT NULL,
  type_id      INTEGER NOT NULL REFERENCES problem_type(id),
  pattern_id   INTEGER REFERENCES pattern(id),
  tip          TEXT,
  thinking_json TEXT,
  figure_json  TEXT,
  created_at   TEXT NOT NULL,
  import_batch_id INTEGER REFERENCES import_batch(id)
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
  type_id    INTEGER REFERENCES problem_type(id),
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
  accepted_at     TEXT,
  pattern_id      INTEGER REFERENCES pattern(id),
  redo_count      INTEGER NOT NULL DEFAULT 0,
  assisted        INTEGER NOT NULL DEFAULT 0,
  figure_json     TEXT,
  UNIQUE (practice_set_id, item_no)
);

CREATE TABLE IF NOT EXISTS parent_report (
  week_start  TEXT PRIMARY KEY,
  facts_json  TEXT NOT NULL,
  report_json TEXT NOT NULL,
  created_at  TEXT NOT NULL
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

    # 多題型練習組的 pattern_id 本來就是 NULL，只補還沒有任何類題歸屬的舊練習組。
    sets = conn.execute(
        "SELECT ps.id, ps.type_id FROM practice_set AS ps"
        " WHERE ps.pattern_id IS NULL AND ps.type_id IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM practice_item AS pi"
        "   WHERE pi.practice_set_id = ps.id AND pi.pattern_id IS NOT NULL)"
    ).fetchall()
    for practice_set in sets:
        pattern_id = _first_pattern_id(conn, practice_set["type_id"])
        conn.execute(
            "UPDATE practice_set SET pattern_id = ? WHERE id = ?",
            (pattern_id, practice_set["id"]),
        )
    conn.execute(
        "UPDATE practice_item SET pattern_id = ("
        " SELECT ps.pattern_id FROM practice_set AS ps"
        " WHERE ps.id = practice_item.practice_set_id)"
        " WHERE pattern_id IS NULL AND EXISTS ("
        " SELECT 1 FROM practice_set AS ps"
        " WHERE ps.id = practice_item.practice_set_id AND ps.pattern_id IS NOT NULL)"
    )
    conn.commit()


def _rebuild_practice_set_if_needed(conn: sqlite3.Connection) -> None:
    """舊資料庫的 practice_set.type_id 是 NOT NULL；重建資料表放寬成可空。"""
    column = next(
        (
            row
            for row in conn.execute("PRAGMA table_info(practice_set)")
            if row["name"] == "type_id"
        ),
        None,
    )
    if column is None or column["notnull"] == 0:
        return
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute("BEGIN")
        conn.execute(
            "CREATE TABLE practice_set_new ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " type_id INTEGER REFERENCES problem_type(id),"
            " pattern_id INTEGER REFERENCES pattern(id),"
            " created_at TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO practice_set_new (id, type_id, pattern_id, created_at)"
            " SELECT id, type_id, pattern_id, created_at FROM practice_set"
        )
        conn.execute("DROP TABLE practice_set")
        conn.execute("ALTER TABLE practice_set_new RENAME TO practice_set")
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def init_db(conn: sqlite3.Connection) -> None:
    """建立所有資料表；舊資料庫補欄位並把舊題目掛到預設題型。"""
    conn.executescript(SCHEMA)
    _add_column_if_missing(conn, "problem_type", "guide_json", "TEXT")
    _add_column_if_missing(conn, "problem", "pattern_id", "INTEGER REFERENCES pattern(id)")
    _add_column_if_missing(conn, "problem", "thinking_json", "TEXT")
    _add_column_if_missing(conn, "problem", "figure_json", "TEXT")
    _add_column_if_missing(conn, "problem", "tip", "TEXT")
    _add_column_if_missing(
        conn, "problem", "import_batch_id", "INTEGER REFERENCES import_batch(id)"
    )
    _add_column_if_missing(conn, "solution_step", "why", "TEXT")
    _add_column_if_missing(conn, "practice_set", "pattern_id", "INTEGER REFERENCES pattern(id)")
    _add_column_if_missing(conn, "practice_item", "accepted_at", "TEXT")
    _add_column_if_missing(conn, "practice_item", "pattern_id", "INTEGER REFERENCES pattern(id)")
    _add_column_if_missing(conn, "practice_item", "redo_count", "INTEGER NOT NULL DEFAULT 0")
    _add_column_if_missing(conn, "practice_item", "assisted", "INTEGER NOT NULL DEFAULT 0")
    _add_column_if_missing(conn, "practice_item", "figure_json", "TEXT")
    _rebuild_practice_set_if_needed(conn)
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


def create_category(conn: sqlite3.Connection, name: str) -> int:
    """建立一個空的大分類；同名時讓 IntegrityError 傳給 API 轉成 409。"""
    now = utc_now()
    try:
        cursor = conn.execute(
            "INSERT INTO problem_type (name, created_at, updated_at) VALUES (?, ?, ?)",
            (name, now, now),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise
    return int(cursor.lastrowid or 0)


def list_all_categories(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """列出所有大分類的 id 與名稱，供 resolve 比對。"""
    return conn.execute("SELECT id, name FROM problem_type ORDER BY name").fetchall()


def list_categories(
    conn: sqlite3.Connection, query: str = "", *, include_empty: bool = True
) -> list[sqlite3.Row]:
    """列出大分類與各自的題型數、題目數，可依名稱模糊查詢。"""
    pattern = f"%{query}%"
    where = "c.name LIKE ?"
    params: list[object] = [pattern]
    if not include_empty:
        where += " AND EXISTS (SELECT 1 FROM problem AS p WHERE p.type_id = c.id)"
    return conn.execute(
        "SELECT c.id, c.name,"
        " (SELECT COUNT(*) FROM pattern AS pat WHERE pat.category_id = c.id"
        "   AND EXISTS (SELECT 1 FROM problem AS p WHERE p.pattern_id = pat.id))"
        "   AS pattern_count,"
        " (SELECT COUNT(*) FROM problem AS p WHERE p.type_id = c.id) AS problem_count"
        " FROM problem_type AS c"
        f" WHERE {where}"
        " ORDER BY c.name",
        params,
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


def get_patterns_by_ids(conn: sqlite3.Connection, pattern_ids: Sequence[int]) -> list[sqlite3.Row]:
    """一次取多個題型（含大分類名稱與題型卡）；不存在的 id 不會出現在結果裡。"""
    if not pattern_ids:
        return []
    placeholders = ",".join("?" for _ in pattern_ids)
    return conn.execute(
        "SELECT pat.id, pat.category_id, pat.name, pat.guide_json, c.name AS category_name"
        " FROM pattern AS pat JOIN problem_type AS c ON c.id = pat.category_id"
        f" WHERE pat.id IN ({placeholders})",
        tuple(pattern_ids),
    ).fetchall()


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


def get_pattern_stats(conn: sqlite3.Connection, pattern_id: int) -> sqlite3.Row:
    """依類題歸屬算出題型的出題次數、上次時間、今天次數與驗收統計。"""
    return conn.execute(
        "SELECT COUNT(DISTINCT pi.practice_set_id) AS practice_set_count,"
        " MAX(ps.created_at) AS last_generated_at,"
        " COUNT(DISTINCT CASE WHEN date(ps.created_at, 'localtime') = date('now', 'localtime')"
        "   THEN ps.id END) AS generated_today_count,"
        " COALESCE(SUM(CASE WHEN pi.accepted_at IS NOT NULL THEN 1 ELSE 0 END), 0)"
        "   AS accepted_count,"
        " COUNT(DISTINCT CASE WHEN pi.accepted_at IS NOT NULL THEN pi.practice_set_id END)"
        "   AS accepted_set_count,"
        " MAX(pi.accepted_at) AS last_accepted_at"
        " FROM practice_item AS pi"
        " JOIN practice_set AS ps ON ps.id = pi.practice_set_id"
        " WHERE pi.pattern_id = ?",
        (pattern_id,),
    ).fetchone()


def list_patterns(
    conn: sqlite3.Connection,
    query: str = "",
    *,
    include_empty: bool = False,
    category_id: int | None = None,
) -> list[sqlite3.Row]:
    """列出題型與出題統計；預設只回有題目的。"""
    pattern = f"%{query}%"
    where = "(pat.name LIKE ? OR c.name LIKE ?)"
    params: list[object] = [pattern, pattern]
    if not include_empty:
        where += " AND EXISTS (SELECT 1 FROM problem AS p WHERE p.pattern_id = pat.id)"
    if category_id is not None:
        where += " AND pat.category_id = ?"
        params.append(category_id)
    return conn.execute(
        "SELECT pat.id, pat.category_id, pat.name, pat.guide_json,"
        " c.name AS category_name,"
        " (SELECT COUNT(*) FROM problem AS p WHERE p.pattern_id = pat.id) AS problem_count,"
        " (SELECT COUNT(DISTINCT pi.practice_set_id) FROM practice_item AS pi"
        "   WHERE pi.pattern_id = pat.id) AS practice_set_count,"
        " (SELECT MAX(ps.created_at) FROM practice_item AS pi"
        "   JOIN practice_set AS ps ON ps.id = pi.practice_set_id"
        "   WHERE pi.pattern_id = pat.id) AS last_generated_at,"
        " (SELECT COUNT(DISTINCT pi.practice_set_id) FROM practice_item AS pi"
        "   JOIN practice_set AS ps ON ps.id = pi.practice_set_id"
        "   WHERE pi.pattern_id = pat.id"
        "   AND date(ps.created_at, 'localtime') = date('now', 'localtime'))"
        "   AS generated_today_count,"
        " (SELECT COUNT(*) FROM practice_item AS pi"
        "   WHERE pi.pattern_id = pat.id AND pi.accepted_at IS NOT NULL)"
        "   AS accepted_count,"
        " (SELECT COUNT(DISTINCT pi.practice_set_id) FROM practice_item AS pi"
        "   WHERE pi.pattern_id = pat.id AND pi.accepted_at IS NOT NULL)"
        "   AS accepted_set_count,"
        " (SELECT MAX(pi.accepted_at) FROM practice_item AS pi"
        "   WHERE pi.pattern_id = pat.id)"
        "   AS last_accepted_at"
        " FROM pattern AS pat JOIN problem_type AS c ON c.id = pat.category_id"
        f" WHERE {where}"
        " ORDER BY c.name, pat.name",
        params,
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


def _multi_pattern_set_ids(
    conn: sqlite3.Connection, *, pattern_id: int | None = None, category_id: int | None = None
) -> list[int]:
    """找出含指定題型（或指定大分類底下題型）的多題型練習組。"""
    rows = conn.execute(
        "SELECT DISTINCT pi.practice_set_id FROM practice_item AS pi"
        " JOIN practice_set AS ps ON ps.id = pi.practice_set_id"
        " JOIN pattern AS pat ON pat.id = pi.pattern_id"
        " WHERE ps.pattern_id IS NULL AND (pi.pattern_id = ? OR pat.category_id = ?)",
        (pattern_id, category_id),
    ).fetchall()
    return [int(row["practice_set_id"]) for row in rows]


def _sync_multi_pattern_set_categories(conn: sqlite3.Connection, set_ids: Sequence[int]) -> None:
    """依類題現在所屬的大分類重算多題型練習組的 type_id：同一個大分類填 id，跨大分類填 NULL。"""
    for set_id in set_ids:
        categories = conn.execute(
            "SELECT DISTINCT pat.category_id FROM practice_item AS pi"
            " JOIN pattern AS pat ON pat.id = pi.pattern_id"
            " WHERE pi.practice_set_id = ?",
            (set_id,),
        ).fetchall()
        type_id = int(categories[0]["category_id"]) if len(categories) == 1 else None
        conn.execute(
            "UPDATE practice_set SET type_id = ? WHERE id = ? AND pattern_id IS NULL",
            (type_id, set_id),
        )


def move_pattern(conn: sqlite3.Connection, pattern_id: int, category_id: int) -> int:
    """把題型搬到另一個大分類；同名題型合併，回傳搬完後的題型 id。"""
    now = utc_now()
    try:
        source = conn.execute(
            "SELECT id, category_id, name, guide_json FROM pattern WHERE id = ?",
            (pattern_id,),
        ).fetchone()
        assert source is not None
        mixed_set_ids = _multi_pattern_set_ids(conn, pattern_id=pattern_id)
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
            conn.execute(
                "UPDATE practice_item SET pattern_id = ? WHERE pattern_id = ?",
                (target_id, pattern_id),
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
        _sync_multi_pattern_set_categories(conn, mixed_set_ids)
        conn.commit()
        return target_id
    except sqlite3.Error:
        conn.rollback()
        raise


def merge_patterns(conn: sqlite3.Connection, source_id: int, target_id: int) -> None:
    """把來源題型併到目標題型；題目與練習組一起搬，來源題型刪除。

    只用於同一個大分類底下的兩個題型；跨大分類用 `move_pattern`。
    題型卡規則同 `merge_categories`：目標已有卡保留目標的卡。
    """
    now = utc_now()
    try:
        source = conn.execute(
            "SELECT guide_json FROM pattern WHERE id = ?", (source_id,)
        ).fetchone()
        assert source is not None
        target = conn.execute(
            "SELECT guide_json FROM pattern WHERE id = ?", (target_id,)
        ).fetchone()
        assert target is not None
        # 同一個大分類：題目與練習組的 type_id 不用動，只改題型歸屬。
        conn.execute(
            "UPDATE problem SET pattern_id = ? WHERE pattern_id = ?", (target_id, source_id)
        )
        conn.execute(
            "UPDATE practice_set SET pattern_id = ? WHERE pattern_id = ?", (target_id, source_id)
        )
        conn.execute(
            "UPDATE practice_item SET pattern_id = ? WHERE pattern_id = ?", (target_id, source_id)
        )
        if target["guide_json"] is None and source["guide_json"] is not None:
            conn.execute(
                "UPDATE pattern SET guide_json = ?, updated_at = ? WHERE id = ?",
                (source["guide_json"], now, target_id),
            )
        conn.execute("DELETE FROM pattern WHERE id = ?", (source_id,))
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        raise


def _merge_category_pattern(
    conn: sqlite3.Connection, pattern: sqlite3.Row, target_id: int, now: str
) -> None:
    """把來源大分類的一個題型併進目標：同名合併，否則整個搬過去。"""
    existing = conn.execute(
        "SELECT id, guide_json FROM pattern WHERE category_id = ? AND name = ?",
        (target_id, pattern["name"]),
    ).fetchone()
    if existing is None:
        conn.execute(
            "UPDATE pattern SET category_id = ?, updated_at = ? WHERE id = ?",
            (target_id, now, pattern["id"]),
        )
        conn.execute(
            "UPDATE problem SET type_id = ? WHERE pattern_id = ?", (target_id, pattern["id"])
        )
        conn.execute(
            "UPDATE practice_set SET type_id = ? WHERE pattern_id = ?", (target_id, pattern["id"])
        )
        return
    target_pattern_id = int(existing["id"])
    conn.execute(
        "UPDATE problem SET pattern_id = ?, type_id = ? WHERE pattern_id = ?",
        (target_pattern_id, target_id, pattern["id"]),
    )
    conn.execute(
        "UPDATE practice_set SET pattern_id = ?, type_id = ? WHERE pattern_id = ?",
        (target_pattern_id, target_id, pattern["id"]),
    )
    conn.execute(
        "UPDATE practice_item SET pattern_id = ? WHERE pattern_id = ?",
        (target_pattern_id, pattern["id"]),
    )
    if existing["guide_json"] is None and pattern["guide_json"] is not None:
        conn.execute(
            "UPDATE pattern SET guide_json = ?, updated_at = ? WHERE id = ?",
            (pattern["guide_json"], now, target_pattern_id),
        )
    conn.execute("DELETE FROM pattern WHERE id = ?", (pattern["id"],))


def merge_categories(conn: sqlite3.Connection, source_id: int, target_id: int) -> None:
    """把來源大分類的題型與題目併到目標；同名題型合併，來源大分類刪除。"""
    now = utc_now()
    try:
        mixed_set_ids = _multi_pattern_set_ids(conn, category_id=source_id)
        source_patterns = conn.execute(
            "SELECT id, name, guide_json FROM pattern WHERE category_id = ? ORDER BY id",
            (source_id,),
        ).fetchall()
        for pattern in source_patterns:
            _merge_category_pattern(conn, pattern, target_id, now)

        conn.execute("UPDATE problem SET type_id = ? WHERE type_id = ?", (target_id, source_id))
        conn.execute(
            "UPDATE practice_set SET type_id = ? WHERE type_id = ?", (target_id, source_id)
        )
        _sync_multi_pattern_set_categories(conn, mixed_set_ids)
        conn.execute("DELETE FROM problem_type WHERE id = ?", (source_id,))
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        raise


def _insert_steps(
    conn: sqlite3.Connection,
    problem_id: int,
    steps: Sequence[tuple[int, str, str | None, str | None]],
) -> None:
    """寫入一道題目的解題步驟；呼叫端決定什麼時候 commit。"""
    conn.executemany(
        "INSERT INTO solution_step (problem_id, step_no, say, math, why) VALUES (?, ?, ?, ?, ?)",
        [(problem_id, no, say, math, why) for no, say, math, why in steps],
    )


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
    figure_json: str | None = None,
) -> int:
    """寫入一道題目、它的思考層與解題步驟，回傳題目 id。"""
    now = utc_now()
    cursor = conn.execute(
        "INSERT INTO problem (image_path, problem_text, answer, type_id, pattern_id,"
        " thinking_json, figure_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            image_path,
            problem_text,
            answer,
            category_id,
            pattern_id,
            thinking_json,
            figure_json,
            now,
        ),
    )
    problem_id = int(cursor.lastrowid or 0)
    _insert_steps(conn, problem_id, steps)
    conn.commit()
    return problem_id


def import_bundle(
    conn: sqlite3.Connection,
    categories: Sequence[dict[str, Any]],
    filename: str | None = None,
) -> dict[str, int]:
    """把分享包寫進題庫；同名大分類與題型合併，題目文字相同就跳過。

    整包只有一個 transaction：任何一步失敗就整包回滾，不留半包，也不留匯入批次。
    新增的題目都會指向這一筆匯入批次，供之後批次復原使用。
    匯入的題目沒有照片（`image_path` 是空字串），所以不碰 `data/images`。
    """
    counts = {
        "categories_created": 0,
        "patterns_created": 0,
        "patterns_merged": 0,
        "problems_added": 0,
        "problems_skipped": 0,
    }
    now = utc_now()
    try:
        cursor = conn.execute(
            "INSERT INTO import_batch (filename, imported_at) VALUES (?, ?)", (filename, now)
        )
        batch_id = int(cursor.lastrowid or 0)
        for category in categories:
            row = conn.execute(
                "SELECT id FROM problem_type WHERE name = ?", (category["name"],)
            ).fetchone()
            if row is None:
                cursor = conn.execute(
                    "INSERT INTO problem_type (name, created_at, updated_at) VALUES (?, ?, ?)",
                    (category["name"], now, now),
                )
                category_id = int(cursor.lastrowid or 0)
                counts["categories_created"] += 1
            else:
                category_id = int(row["id"])

            for pattern in category["patterns"]:
                existing = conn.execute(
                    "SELECT id, guide_json FROM pattern WHERE category_id = ? AND name = ?",
                    (category_id, pattern["name"]),
                ).fetchone()
                if existing is None:
                    cursor = conn.execute(
                        "INSERT INTO pattern (category_id, name, guide_json, created_at,"
                        " updated_at) VALUES (?, ?, ?, ?, ?)",
                        (category_id, pattern["name"], pattern["guide_json"], now, now),
                    )
                    pattern_id = int(cursor.lastrowid or 0)
                    counts["patterns_created"] += 1
                else:
                    pattern_id = int(existing["id"])
                    counts["patterns_merged"] += 1
                    if existing["guide_json"] is None and pattern["guide_json"] is not None:
                        conn.execute(
                            "UPDATE pattern SET guide_json = ?, updated_at = ? WHERE id = ?",
                            (pattern["guide_json"], now, pattern_id),
                        )

                for problem in pattern["problems"]:
                    duplicate = conn.execute(
                        "SELECT 1 FROM problem WHERE pattern_id = ? AND problem_text = ? LIMIT 1",
                        (pattern_id, problem["problem_text"]),
                    ).fetchone()
                    if duplicate is not None:
                        counts["problems_skipped"] += 1
                        continue
                    cursor = conn.execute(
                        "INSERT INTO problem (image_path, problem_text, answer, type_id,"
                        " pattern_id, tip, thinking_json, figure_json, created_at,"
                        " import_batch_id)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            config.NO_IMAGE,
                            problem["problem_text"],
                            problem["answer"],
                            category_id,
                            pattern_id,
                            problem.get("tip"),
                            problem["thinking_json"],
                            problem.get("figure_json"),
                            problem["created_at"],
                            batch_id,
                        ),
                    )
                    problem_id = int(cursor.lastrowid or 0)
                    _insert_steps(conn, problem_id, problem["steps"])
                    counts["problems_added"] += 1
        conn.execute(
            "UPDATE import_batch SET categories_created = ?, patterns_created = ?,"
            " patterns_merged = ?, problems_added = ?, problems_skipped = ? WHERE id = ?",
            (
                counts["categories_created"],
                counts["patterns_created"],
                counts["patterns_merged"],
                counts["problems_added"],
                counts["problems_skipped"],
                batch_id,
            ),
        )
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        raise
    return counts


def list_import_batches(conn: sqlite3.Connection, limit: int = 50) -> list[sqlite3.Row]:
    """列出匯入批次（新到舊），附每批目前還在題庫的題數。"""
    return conn.execute(
        "SELECT b.id, b.filename, b.imported_at, b.categories_created, b.patterns_created,"
        " b.patterns_merged, b.problems_added, b.problems_skipped, b.reverted_at,"
        " (SELECT COUNT(*) FROM problem AS p WHERE p.import_batch_id = b.id) AS remaining"
        " FROM import_batch AS b"
        " ORDER BY b.imported_at DESC, b.id DESC LIMIT ?",
        (limit,),
    ).fetchall()


def get_import_batch(conn: sqlite3.Connection, batch_id: int) -> sqlite3.Row | None:
    """取得單一匯入批次；找不到回 None。"""
    return conn.execute(
        "SELECT id, filename, imported_at, categories_created, patterns_created,"
        " patterns_merged, problems_added, problems_skipped, reverted_at"
        " FROM import_batch WHERE id = ?",
        (batch_id,),
    ).fetchone()


def revert_import_batch(conn: sqlite3.Connection, batch_id: int) -> tuple[int, list[str]]:
    """刪掉批次還在題庫的題目與步驟、標記已復原；回傳刪除題數與圖片路徑。

    題型、大分類與題型卡保留（沿用刪除題目的規則）；單一 transaction。
    """
    try:
        rows = conn.execute(
            "SELECT id, image_path FROM problem WHERE import_batch_id = ?", (batch_id,)
        ).fetchall()
        for row in rows:
            problem_id = int(row["id"])
            conn.execute("DELETE FROM solution_step WHERE problem_id = ?", (problem_id,))
            conn.execute("DELETE FROM problem WHERE id = ?", (problem_id,))
        conn.execute("UPDATE import_batch SET reverted_at = ? WHERE id = ?", (utc_now(), batch_id))
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        raise
    return len(rows), [str(row["image_path"]) for row in rows]


def get_problem(conn: sqlite3.Connection, problem_id: int) -> sqlite3.Row | None:
    """取得單一題目（含大分類、題型名稱與思考層）。"""
    return conn.execute(
        "SELECT p.id, p.image_path, p.problem_text, p.answer, p.type_id, p.pattern_id,"
        " p.thinking_json, p.figure_json, p.created_at, c.name AS category_name,"
        " pat.name AS pattern_name"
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
        "SELECT id, problem_text, answer, tip, thinking_json, figure_json, created_at FROM problem"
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


PracticeItemInput = (
    tuple[int, str, str | None, str | None]
    | tuple[int, str, str | None, str | None, int | None]
    | tuple[int, str, str | None, str | None, int | None, str | None]
)


def _normalize_practice_item(
    item: PracticeItemInput, default_pattern_id: int | None
) -> tuple[int, str, str | None, str | None, int | None, str | None]:
    """把 4～6 欄的類題補成 6 欄；沒有指定歸屬時用練習組的題型。"""
    no, text, tip, answer, *rest = item
    pattern_id = cast(int | None, rest[0]) if rest else default_pattern_id
    figure_json = cast(str | None, rest[1]) if len(rest) > 1 else None
    return no, text, tip, answer, pattern_id, figure_json


def create_practice_set(
    conn: sqlite3.Connection,
    *,
    pattern_id: int | None,
    category_id: int | None,
    items: Sequence[PracticeItemInput],
) -> int:
    """寫入一個練習組與它的類題，回傳練習組 id。

    多題型練習組的 `pattern_id` 為 None，每道類題各自帶自己的題型；
    跨大分類時 `category_id` 也為 None。
    """
    now = utc_now()
    cursor = conn.execute(
        "INSERT INTO practice_set (type_id, pattern_id, created_at) VALUES (?, ?, ?)",
        (category_id, pattern_id, now),
    )
    set_id = int(cursor.lastrowid or 0)
    conn.executemany(
        "INSERT INTO practice_item (practice_set_id, item_no, problem_text, tip, answer,"
        " pattern_id, figure_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(set_id, *_normalize_practice_item(item, pattern_id)) for item in items],
    )
    conn.commit()
    return set_id


def get_practice_set(conn: sqlite3.Connection, set_id: int) -> sqlite3.Row | None:
    """取得單一練習組。"""
    return conn.execute(
        "SELECT id, type_id, pattern_id, created_at FROM practice_set WHERE id = ?", (set_id,)
    ).fetchone()


def list_practice_items(conn: sqlite3.Connection, set_id: int) -> list[sqlite3.Row]:
    """取得練習組底下的類題（含歸屬題型），依序號排序。"""
    return conn.execute(
        "SELECT pi.item_no, pi.problem_text, pi.tip, pi.answer, pi.pattern_id,"
        " pi.figure_json, pat.name AS pattern_name, c.name AS category_name"
        " FROM practice_item AS pi"
        " LEFT JOIN pattern AS pat ON pat.id = pi.pattern_id"
        " LEFT JOIN problem_type AS c ON c.id = pat.category_id"
        " WHERE pi.practice_set_id = ? ORDER BY pi.item_no",
        (set_id,),
    ).fetchall()


def get_practice_item(conn: sqlite3.Connection, set_id: int, item_no: int) -> sqlite3.Row | None:
    """取得練習組裡的一道類題。"""
    return conn.execute(
        "SELECT item_no, problem_text, answer FROM practice_item"
        " WHERE practice_set_id = ? AND item_no = ?",
        (set_id, item_no),
    ).fetchone()


def list_practice_sets(conn: sqlite3.Connection, *, limit: int = 50) -> list[sqlite3.Row]:
    """列出歷史練習組（含題型與大分類名稱），新到舊。"""
    return conn.execute(
        "SELECT ps.id, ps.pattern_id, ps.created_at,"
        " pat.name AS pattern_name, c.name AS category_name"
        " FROM practice_set AS ps"
        " LEFT JOIN pattern AS pat ON pat.id = ps.pattern_id"
        " LEFT JOIN problem_type AS c ON c.id = ps.type_id"
        " ORDER BY ps.created_at DESC, ps.id DESC LIMIT ?",
        (limit,),
    ).fetchall()


def list_practice_items_for_sets(
    conn: sqlite3.Connection, set_ids: Sequence[int]
) -> list[sqlite3.Row]:
    """取得多張練習組底下的類題（含驗收時間與歸屬題型），依組與序號排序。"""
    if not set_ids:
        return []
    placeholders = ",".join("?" for _ in set_ids)
    return conn.execute(
        "SELECT pi.practice_set_id, pi.item_no, pi.problem_text, pi.tip, pi.answer,"
        " pi.accepted_at, pi.redo_count, pi.assisted, pi.pattern_id, pi.figure_json,"
        " pat.name AS pattern_name, pat.guide_json AS pattern_guide_json,"
        " c.name AS category_name"
        " FROM practice_item AS pi"
        " LEFT JOIN pattern AS pat ON pat.id = pi.pattern_id"
        " LEFT JOIN problem_type AS c ON c.id = pat.category_id"
        f" WHERE pi.practice_set_id IN ({placeholders})"
        " ORDER BY pi.practice_set_id, pi.item_no",
        tuple(set_ids),
    ).fetchall()


def toggle_practice_item_accept(
    conn: sqlite3.Connection, set_id: int, item_no: int
) -> sqlite3.Row | None:
    """切換一道類題的驗收：未驗收寫入當前時間，已驗收清空（誤點修正）。

    回傳含 `item_no` 與最新 `accepted_at` 的列；練習組或類題不存在回 None。
    """
    row = conn.execute(
        "SELECT accepted_at FROM practice_item WHERE practice_set_id = ? AND item_no = ?",
        (set_id, item_no),
    ).fetchone()
    if row is None:
        return None
    accepted_at = None if row["accepted_at"] is not None else utc_now()
    conn.execute(
        "UPDATE practice_item SET accepted_at = ? WHERE practice_set_id = ? AND item_no = ?",
        (accepted_at, set_id, item_no),
    )
    conn.commit()
    return conn.execute(
        "SELECT item_no, accepted_at FROM practice_item WHERE practice_set_id = ? AND item_no = ?",
        (set_id, item_no),
    ).fetchone()


def get_accept_progress(conn: sqlite3.Connection, set_id: int, item_no: int) -> sqlite3.Row | None:
    """取得類題所屬題型的名稱、完成組數，以及這個練習組中該題型已驗收的題數。

    類題沒有題型歸屬時回 None。
    """
    return conn.execute(
        "SELECT pat.name AS pattern_name,"
        " (SELECT COUNT(DISTINCT pi.practice_set_id) FROM practice_item AS pi"
        "   WHERE pi.pattern_id = pat.id AND pi.accepted_at IS NOT NULL)"
        "   AS accepted_set_count,"
        " (SELECT COUNT(*) FROM practice_item AS pi"
        "   WHERE pi.pattern_id = pat.id AND pi.accepted_at IS NOT NULL"
        "   AND pi.practice_set_id = item.practice_set_id)"
        "   AS accepted_in_set"
        " FROM practice_item AS item JOIN pattern AS pat ON pat.id = item.pattern_id"
        " WHERE item.practice_set_id = ? AND item.item_no = ?",
        (set_id, item_no),
    ).fetchone()


def change_practice_item_redo(
    conn: sqlite3.Connection, set_id: int, item_no: int, delta: int
) -> sqlite3.Row | None:
    """把一道類題的重寫次數加減 `delta`，最低 0。

    回傳含 `item_no` 與最新 `redo_count` 的列；類題不存在回 None。
    """
    cursor = conn.execute(
        "UPDATE practice_item SET redo_count = MAX(redo_count + ?, 0)"
        " WHERE practice_set_id = ? AND item_no = ?",
        (delta, set_id, item_no),
    )
    conn.commit()
    if cursor.rowcount == 0:
        return None
    return conn.execute(
        "SELECT item_no, redo_count FROM practice_item WHERE practice_set_id = ? AND item_no = ?",
        (set_id, item_no),
    ).fetchone()


def toggle_practice_item_assist(
    conn: sqlite3.Connection, set_id: int, item_no: int
) -> sqlite3.Row | None:
    """切換一道類題的需要協助標記（0／1）。

    回傳含 `item_no` 與最新 `assisted` 的列；類題不存在回 None。
    """
    cursor = conn.execute(
        "UPDATE practice_item SET assisted = 1 - assisted"
        " WHERE practice_set_id = ? AND item_no = ?",
        (set_id, item_no),
    )
    conn.commit()
    if cursor.rowcount == 0:
        return None
    return conn.execute(
        "SELECT item_no, assisted FROM practice_item WHERE practice_set_id = ? AND item_no = ?",
        (set_id, item_no),
    ).fetchone()


def list_report_items(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """家長報告用：所有有歸屬題型的類題，含出題時間、驗收、重寫次數與協助標記。

    不取題目文字與答案，報告事實不需要也不該帶。
    """
    return conn.execute(
        "SELECT pi.pattern_id, pat.name AS pattern_name, pat.category_id,"
        " c.name AS category_name, ps.created_at AS set_created_at,"
        " pi.accepted_at, pi.redo_count, pi.assisted"
        " FROM practice_item AS pi"
        " JOIN practice_set AS ps ON ps.id = pi.practice_set_id"
        " JOIN pattern AS pat ON pat.id = pi.pattern_id"
        " JOIN problem_type AS c ON c.id = pat.category_id"
        " ORDER BY ps.created_at, pi.id"
    ).fetchall()


def list_report_patterns(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """家長報告的題型覆蓋用：每個題型與它最早一題的建立時間（沒有題目為 NULL）。"""
    return conn.execute(
        "SELECT pat.id, pat.name, pat.category_id, c.name AS category_name,"
        " (SELECT MIN(p.created_at) FROM problem AS p WHERE p.pattern_id = pat.id)"
        "   AS first_problem_at"
        " FROM pattern AS pat JOIN problem_type AS c ON c.id = pat.category_id"
        " ORDER BY c.name, pat.name"
    ).fetchall()


def get_parent_report(conn: sqlite3.Connection, week_start: str) -> sqlite3.Row | None:
    """取得某週存檔的家長報告。"""
    return conn.execute(
        "SELECT week_start, facts_json, report_json, created_at FROM parent_report"
        " WHERE week_start = ?",
        (week_start,),
    ).fetchone()


def save_parent_report(
    conn: sqlite3.Connection, week_start: str, facts_json: str, report_json: str
) -> str:
    """存下某週的家長報告；同一週重新產生就覆蓋。回傳產生時間。"""
    now = utc_now()
    conn.execute(
        "INSERT INTO parent_report (week_start, facts_json, report_json, created_at)"
        " VALUES (?, ?, ?, ?)"
        " ON CONFLICT(week_start) DO UPDATE SET facts_json = excluded.facts_json,"
        " report_json = excluded.report_json, created_at = excluded.created_at",
        (week_start, facts_json, report_json, now),
    )
    conn.commit()
    return now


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
