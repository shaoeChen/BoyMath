"""一次性 13→4 大分類合併；先備份，失敗時保留備份。使用者已核准 spec 0014。"""

from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from app import config, db  # noqa: E402

REPORT = Path(__file__).resolve().parent / "merge-report.json"
BACKUP_DIR = ROOT / "data" / "backups"
BACKUP_DIR.mkdir(exist_ok=True)
BACKUP = BACKUP_DIR / f"boymath-pre-0014-{datetime.now():%Y%m%d-%H%M%S}.db"
EXPECTED_BEFORE_CATEGORIES = 13
EXPECTED_AFTER_CATEGORIES = 4


def counts(conn: sqlite3.Connection) -> dict[str, Any]:
    """算出目前各大分類的可見題型數、題目數與各表總筆數。"""
    rows = conn.execute(
        "SELECT c.name, COUNT(pat.id) AS patterns,"
        " (SELECT COUNT(*) FROM problem p WHERE p.type_id = c.id) AS problems,"
        " (SELECT COUNT(*) FROM pattern pat2 WHERE pat2.category_id = c.id"
        "   AND EXISTS (SELECT 1 FROM problem p2 WHERE p2.pattern_id = pat2.id)) AS visible"
        " FROM problem_type c LEFT JOIN pattern pat ON pat.category_id = c.id"
        " GROUP BY c.id ORDER BY c.name"
    ).fetchall()
    totals = {}
    for table in ("problem_type", "pattern", "problem", "practice_set", "practice_item"):
        totals[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return {
        "categories": [dict(row) for row in rows],
        "totals": totals,
    }


def main() -> None:
    """先備份題庫，再把 13 個大分類合併成 4 個並檢查外鍵。"""
    source = sqlite3.connect(config.DB_PATH)
    target = sqlite3.connect(BACKUP)
    try:
        source.backup(target)
    finally:
        source.close()
        target.close()

    conn = db.connect()
    try:
        before = counts(conn)
        if before["totals"]["problem_type"] != EXPECTED_BEFORE_CATEGORIES:
            actual = before["totals"]["problem_type"]
            raise SystemExit(
                f"預期 {EXPECTED_BEFORE_CATEGORIES} 個大分類，實際 {actual}；不執行合併"
            )

        db.rename_category(conn, 24, "指數")
        for source_id in (16, 18, 20, 26, 38, 46):
            db.merge_categories(conn, source_id, 24)
        for source_id in (1, 8):
            db.merge_categories(conn, source_id, 2)
        db.merge_categories(conn, 3, 6)

        after = counts(conn)
        foreign_keys = [tuple(row) for row in conn.execute("PRAGMA foreign_key_check").fetchall()]
        report = {
            "backup": str(BACKUP),
            "before": before,
            "after": after,
            "foreign_key_check": foreign_keys,
        }
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        if after["totals"]["problem_type"] != EXPECTED_AFTER_CATEGORIES:
            actual = after["totals"]["problem_type"]
            raise SystemExit(f"合併後應 {EXPECTED_AFTER_CATEGORIES} 個大分類，實際 {actual}")
        if foreign_keys:
            raise SystemExit(f"foreign_key_check 失敗：{foreign_keys}")
        sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
