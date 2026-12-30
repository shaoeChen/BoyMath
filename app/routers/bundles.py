"""分享包（匯出與匯入）與匯入批次的端點。"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile

from app import bundle, config, db, images
from app.deps import get_db
from app.schema import ImportBatch, ImportRevertSummary, ImportSummary

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["bundles"])

DbConn = Annotated[sqlite3.Connection, Depends(get_db)]

_UNSAFE_FILENAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_FILENAME_MAX_CHARS = 200


def _filename(name: str) -> str:
    """把名稱清成安全檔名；清完是空字串就用 bundle。"""
    cleaned = _UNSAFE_FILENAME.sub("", name).strip()[:60].strip()
    return f"boymath-{cleaned or 'bundle'}.json"


def _attachment(filename: str) -> str:
    """中文檔名走 RFC 5987，另外附一個 ASCII fallback。"""
    return f"attachment; filename=\"boymath-bundle.json\"; filename*=UTF-8''{quote(filename)}"


def _clean_filename(name: str | None) -> str | None:
    """只留檔名本身：去目錄、去前後空白、空字串當 None、截到 200 字元。"""
    if not name:
        return None
    base = Path(name).name.strip()
    return base[:_FILENAME_MAX_CHARS] or None


@router.get("/export")
def export_bundle(
    conn: DbConn,
    category_id: int | None = None,
    pattern_id: int | None = None,
    practice_set_id: int | None = None,
) -> Response:
    """把一個大分類、一個題型或一個練習組下載成分享包。"""
    scopes = (category_id, pattern_id, practice_set_id)
    provided = sum(1 for scope in scopes if scope is not None)
    if provided != 1:
        raise HTTPException(status_code=400, detail={"reason": "invalid_scope"})

    if practice_set_id is not None:
        package = bundle.build_bundle_from_practice_set(conn, practice_set_id)
        if package is None:
            raise HTTPException(status_code=404, detail={"reason": "set_not_found"})
    else:
        package = bundle.build_bundle(conn, category_id=category_id, pattern_id=pattern_id)
        if package is None:
            reason = "category_not_found" if category_id is not None else "pattern_not_found"
            raise HTTPException(status_code=404, detail={"reason": reason})

    payload = json.dumps(package, ensure_ascii=False, indent=2).encode("utf-8")
    return Response(
        content=payload,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": _attachment(_filename(package["scope"]["name"]))},
    )


@router.post("/import", response_model=ImportSummary)
async def import_bundle(conn: DbConn, file: Annotated[UploadFile, File()]) -> ImportSummary:
    """把分享包匯入題庫；同名合併、題目文字相同就跳過。"""
    content = await file.read(config.MAX_BUNDLE_BYTES + 1)
    if len(content) > config.MAX_BUNDLE_BYTES:
        raise HTTPException(status_code=413, detail={"reason": "bundle_too_large"})

    try:
        package = bundle.parse_bundle(content)
    except bundle.BundleError as exc:
        raise HTTPException(
            status_code=400, detail={"reason": exc.reason, "detail": exc.detail}
        ) from exc

    summary = db.import_bundle(
        conn, bundle.to_import_payload(package), filename=_clean_filename(file.filename)
    )
    db.write_log(
        conn,
        level="info",
        event="bundle_imported",
        detail=json.dumps(summary, ensure_ascii=False),
    )
    return ImportSummary(**summary)


@router.get("/import-batches", response_model=list[ImportBatch])
def list_import_batches(
    conn: DbConn,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[ImportBatch]:
    """列出匯入批次，新到舊；每筆附目前還在題庫的題數。"""
    return [ImportBatch(**dict(row)) for row in db.list_import_batches(conn, limit=limit)]


@router.post("/import-batches/{batch_id}/revert", response_model=ImportRevertSummary)
def revert_import_batch(batch_id: int, conn: DbConn) -> ImportRevertSummary:
    """把一次匯入新增、目前還在題庫的題目整批刪掉；題型、大分類與題型卡保留。"""
    batch = db.get_import_batch(conn, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail={"reason": "import_batch_not_found"})
    if batch["reverted_at"] is not None:
        raise HTTPException(status_code=409, detail={"reason": "import_batch_already_reverted"})

    deleted, image_paths = db.revert_import_batch(conn, batch_id)
    db.write_log(
        conn,
        level="info",
        event="import_reverted",
        detail=json.dumps({"batch_id": batch_id, "problems_deleted": deleted}, ensure_ascii=False),
    )
    for image_path in image_paths:
        try:
            images.delete_image(image_path)
        except OSError as exc:
            db.write_log(conn, level="warning", event="image_delete_failed", detail=str(exc))
            logger.warning("image delete failed: %s", exc)
    return ImportRevertSummary(problems_deleted=deleted)
