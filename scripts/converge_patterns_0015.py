"""spec 0015 一次性收斂：「指數」15 個題型收斂成 7 個，並刪除一對近似重複題目。

用法：
1. 先停 BoyMath 服務（避免腳本執行期間資料寫入衝突）。
2. `uv run python scripts/converge_patterns_0015.py`
3. 腳本輸出「收斂前」「收斂後」計數且驗證全過，再重啟服務。

執行前會先備份 data/boymath.db 到 data/backups/；任何前置檢查失敗就中止、
不動任何資料。映射表見 docs/specs/0015-題型收斂.md §2.2。
"""

# 一次性 CLI 腳本：主控台輸出就是它的介面。
# ruff: noqa: T201

from __future__ import annotations

import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

# 直接執行（非以 -m）時 scripts/ 會在 sys.path 最前面，這裡補上專案根目錄。
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, db, images  # noqa: E402

CATEGORY_NAME = "指數"
EXPECTED_PATTERN_COUNT = 7
EXPECTED_PROBLEM_COUNT = 14
# 98^10÷49^10 的重複題目：留 id=15（÷ 符號、所屬題型），刪 id=11（/ 符號）。
DUPLICATE_PROBLEM_ID = 11
KEPT_DUPLICATE_PATTERN_ID = 15

# （目標題型 id、新名稱（None 表示不改名）、要併入的來源題型 id 清單）
PLAN: list[tuple[int, str | None, list[int]]] = [
    (29, "同底數冪化簡", [25, 41]),
    (15, None, [13, 21]),
    (33, "異底化同底（質因數分解）", [37, 23, 31]),
    (17, "指數成長應用問題", [43]),
]


def _count(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> int:
    return int(conn.execute(sql, params).fetchone()[0])


def _snapshot(conn: sqlite3.Connection, category_id: int) -> dict:
    """大分類底下的題型與題目計數，加上全庫練習組與類題總數。"""
    patterns = conn.execute(
        "SELECT pat.id, pat.name,"
        " (SELECT COUNT(*) FROM problem AS p WHERE p.pattern_id = pat.id) AS problem_count"
        " FROM pattern AS pat WHERE pat.category_id = ? ORDER BY pat.id",
        (category_id,),
    ).fetchall()
    return {
        "patterns": [(int(row["id"]), row["name"], int(row["problem_count"])) for row in patterns],
        "problem_count": _count(
            conn, "SELECT COUNT(*) FROM problem WHERE type_id = ?", (category_id,)
        ),
        "practice_set_total": _count(conn, "SELECT COUNT(*) FROM practice_set"),
        "practice_item_total": _count(conn, "SELECT COUNT(*) FROM practice_item"),
    }


def _preflight(conn: sqlite3.Connection, category_id: int) -> None:
    """前置檢查：大分類存在、所有計劃中的題型都在同一分類、新名稱不撞名、重複題目存在。"""
    patterns = {
        int(row["id"]): row
        for row in conn.execute("SELECT id, category_id FROM pattern").fetchall()
    }
    for target_id, new_name, sources in PLAN:
        for pattern_id in [target_id, *sources]:
            if pattern_id not in patterns:
                raise SystemExit(f"題型 id={pattern_id} 不存在，中止。")
            if int(patterns[pattern_id]["category_id"]) != category_id:
                raise SystemExit(f"題型 id={pattern_id} 不在「{CATEGORY_NAME}」底下，中止。")
        if new_name is not None:
            clash = conn.execute(
                "SELECT id FROM pattern WHERE category_id = ? AND name = ? AND id != ?",
                (category_id, new_name, target_id),
            ).fetchone()
            if clash is not None:
                raise SystemExit(f"新名稱「{new_name}」與題型 id={clash['id']} 撞名，中止。")
    problem_row = conn.execute(
        "SELECT pattern_id FROM problem WHERE id = ?", (DUPLICATE_PROBLEM_ID,)
    ).fetchone()
    if problem_row is None:
        raise SystemExit(f"題目 id={DUPLICATE_PROBLEM_ID} 不存在，中止。")
    if int(problem_row["pattern_id"]) != KEPT_DUPLICATE_PATTERN_ID:
        raise SystemExit(
            f"題目 id={DUPLICATE_PROBLEM_ID} 不在題型 id={KEPT_DUPLICATE_PATTERN_ID} 底下，中止。"
        )


def _backup() -> Path:
    """把目前的資料庫備份到 data/backups/，回傳備份檔路徑。"""
    backups = config.DATA_DIR / "backups"
    backups.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = backups / f"boymath-pre-0015-{stamp}.db"
    shutil.copy2(config.DB_PATH, backup_path)
    return backup_path


def _apply(conn: sqlite3.Connection) -> None:
    """執行合併與改名，再刪除重複題目（含照片）。"""
    for target_id, new_name, sources in PLAN:
        for source_id in sources:
            db.merge_patterns(conn, source_id, target_id)
            db.write_log(
                conn,
                level="info",
                event="patterns_merged",
                detail=f"{source_id}->{target_id}",
            )
            print(f"合併：id={source_id} → id={target_id}")
        if new_name is not None:
            db.rename_pattern(conn, target_id, new_name)
            print(f"改名：id={target_id} → {new_name}")
    image_path = db.delete_problem(conn, DUPLICATE_PROBLEM_ID)
    assert image_path is not None
    images.delete_image(image_path)
    print(f"已刪除重複題目：id={DUPLICATE_PROBLEM_ID}（照片 {image_path}）")


def _verify(before: dict, after: dict) -> None:
    """收斂後驗證：題型數、題目數、練習組計數不變、外鍵檢查為空。"""
    print(f"收斂後：{len(after['patterns'])} 個題型、{after['problem_count']} 題")
    for pid, name, count in after["patterns"]:
        print(f"  id={pid} {name}（{count} 題）")
    assert len(after["patterns"]) == EXPECTED_PATTERN_COUNT, "題型數不符"
    assert after["problem_count"] == EXPECTED_PROBLEM_COUNT, "題目數不符"
    assert after["practice_set_total"] == before["practice_set_total"], "practice_set 總數變了"
    assert after["practice_item_total"] == before["practice_item_total"], "practice_item 總數變了"


def main() -> None:
    """收斂「指數」題型：檢查→備份→合併改名→刪重複題→驗證。"""
    conn = db.connect()
    row = conn.execute("SELECT id FROM problem_type WHERE name = ?", (CATEGORY_NAME,)).fetchone()
    if row is None:
        raise SystemExit(f"找不到大分類「{CATEGORY_NAME}」，中止。")
    category_id = int(row["id"])
    _preflight(conn, category_id)

    before = _snapshot(conn, category_id)
    print(f"收斂前：{len(before['patterns'])} 個題型、{before['problem_count']} 題")
    for pid, name, count in before["patterns"]:
        print(f"  id={pid} {name}（{count} 題）")
    print(f"已備份：{_backup()}")

    _apply(conn)
    db.write_log(conn, level="info", event="patterns_converged", detail=f"spec0015:{category_id}")
    after = _snapshot(conn, category_id)
    _verify(before, after)

    fk = conn.execute("PRAGMA foreign_key_check").fetchall()
    print("foreign_key_check：", fk if fk else "空")
    assert not fk, "外鍵檢查不是空的"
    print(
        "驗證全過：practice_set",
        after["practice_set_total"],
        "筆、practice_item",
        after["practice_item_total"],
        "筆，與收斂前相同。",
    )
    conn.close()


if __name__ == "__main__":
    main()
