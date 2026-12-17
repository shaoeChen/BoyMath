"""分享包（匯出與匯入）端點。"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile

from app import bundle, config, db
from app.deps import get_db
from app.schema import ImportSummary

router = APIRouter(prefix="/api", tags=["bundles"])

DbConn = Annotated[sqlite3.Connection, Depends(get_db)]

_UNSAFE_FILENAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def _filename(name: str) -> str:
    """把名稱清成安全檔名；清完是空字串就用 bundle。"""
    cleaned = _UNSAFE_FILENAME.sub("", name).strip()[:60].strip()
    return f"boymath-{cleaned or 'bundle'}.json"


def _attachment(filename: str) -> str:
    """中文檔名走 RFC 5987，另外附一個 ASCII fallback。"""
    return f"attachment; filename=\"boymath-bundle.json\"; filename*=UTF-8''{quote(filename)}"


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

    summary = db.import_bundle(conn, bundle.to_import_payload(package))
    db.write_log(
        conn,
        level="info",
        event="bundle_imported",
        detail=json.dumps(summary, ensure_ascii=False),
    )
    return ImportSummary(**summary)
