"""題型列表、改名與題型卡端點。"""

from __future__ import annotations

import logging
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app import db
from app.agent.recorder import run_recorded
from app.agent.service import MissingApiKeyError, PiNotFoundError, Solver, SolverError
from app.deps import get_db, get_solver
from app.schema import (
    MergePatternsRequest,
    MovePatternRequest,
    PatternGuide,
    PatternSummary,
    RenamePatternRequest,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/patterns", tags=["patterns"])

DbConn = Annotated[sqlite3.Connection, Depends(get_db)]
SolverDep = Annotated[Solver, Depends(get_solver)]


def _summary(conn: sqlite3.Connection, row: sqlite3.Row) -> PatternSummary:
    """把題型列轉成 API 的摘要。"""
    stats = db.get_pattern_stats(conn, row["id"])
    return PatternSummary(
        id=row["id"],
        category_id=row["category_id"],
        category_name=row["category_name"],
        name=row["name"],
        problem_count=db.count_problems_by_pattern(conn, row["id"]),
        practice_set_count=stats["practice_set_count"],
        last_generated_at=stats["last_generated_at"],
        generated_today_count=stats["generated_today_count"],
        accepted_count=stats["accepted_count"],
        last_accepted_at=stats["last_accepted_at"],
        has_guide=row["guide_json"] is not None,
    )


@router.get("", response_model=list[PatternSummary])
def list_patterns(
    conn: DbConn,
    q: str = "",
    include_empty: bool = False,
    category_id: int | None = None,
) -> list[PatternSummary]:
    """列出題型，供考前複習選題；預設只回有題目的題型。"""
    return [
        PatternSummary(
            id=row["id"],
            category_id=row["category_id"],
            category_name=row["category_name"],
            name=row["name"],
            problem_count=row["problem_count"],
            practice_set_count=row["practice_set_count"],
            last_generated_at=row["last_generated_at"],
            generated_today_count=row["generated_today_count"],
            accepted_count=row["accepted_count"],
            last_accepted_at=row["last_accepted_at"],
            has_guide=row["guide_json"] is not None,
        )
        for row in db.list_patterns(conn, q, include_empty=include_empty, category_id=category_id)
    ]


@router.patch("/{pattern_id}", response_model=PatternSummary)
def rename_pattern(
    pattern_id: int,
    payload: RenamePatternRequest,
    conn: DbConn,
) -> PatternSummary:
    """改題型名稱；同一個大分類下不能重名。"""
    row = db.get_pattern(conn, pattern_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"reason": "pattern_not_found"})
    try:
        db.rename_pattern(conn, pattern_id, payload.name)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail={"reason": "pattern_name_taken"}) from exc

    updated = db.get_pattern(conn, pattern_id)
    assert updated is not None
    return _summary(conn, updated)


@router.post("/{pattern_id}/move", response_model=PatternSummary)
def move_pattern(
    pattern_id: int,
    payload: MovePatternRequest,
    conn: DbConn,
) -> PatternSummary:
    """把題型搬到另一個大分類；目標已有同名題型時自動合併。"""
    row = db.get_pattern(conn, pattern_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"reason": "pattern_not_found"})
    if db.get_category(conn, payload.category_id) is None:
        raise HTTPException(status_code=404, detail={"reason": "category_not_found"})
    if int(row["category_id"]) == payload.category_id:
        raise HTTPException(status_code=400, detail={"reason": "same_category"})

    moved_id = db.move_pattern(conn, pattern_id, payload.category_id)
    db.write_log(
        conn,
        level="info",
        event="pattern_moved",
        detail=f"{pattern_id}:{row['category_id']}->{payload.category_id}",
    )
    moved = db.get_pattern(conn, moved_id)
    assert moved is not None
    return _summary(conn, moved)


@router.post("/merge", response_model=PatternSummary)
def merge_patterns(payload: MergePatternsRequest, conn: DbConn) -> PatternSummary:
    """把來源題型併到目標題型（同一個大分類）；題目與練習組一起搬，來源題型刪除。"""
    if payload.source_id == payload.target_id:
        raise HTTPException(status_code=400, detail={"reason": "same_pattern"})
    source = db.get_pattern(conn, payload.source_id)
    if source is None:
        raise HTTPException(status_code=404, detail={"reason": "pattern_not_found"})
    target = db.get_pattern(conn, payload.target_id)
    if target is None:
        raise HTTPException(status_code=404, detail={"reason": "pattern_not_found"})
    if int(source["category_id"]) != int(target["category_id"]):
        raise HTTPException(status_code=400, detail={"reason": "cross_category"})

    db.merge_patterns(conn, payload.source_id, payload.target_id)
    db.write_log(
        conn,
        level="info",
        event="patterns_merged",
        detail=f"{payload.source_id}->{payload.target_id}",
    )
    merged = db.get_pattern(conn, payload.target_id)
    assert merged is not None
    return _summary(conn, merged)


@router.post("/{pattern_id}/guide", response_model=PatternGuide)
async def generate_pattern_guide(
    pattern_id: int,
    conn: DbConn,
    solver: SolverDep,
) -> PatternGuide:
    """用 agent 生成或重新生成題型卡。"""
    row = db.get_pattern(conn, pattern_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"reason": "pattern_not_found"})

    problems = db.list_problems_by_pattern(conn, pattern_id)
    example_text = problems[0]["problem_text"] if problems else ""

    try:
        guide = await run_recorded(
            conn,
            kind="pattern_guide",
            prompt=f"{row['category_name']} / {row['name']}",
            call=lambda: solver.generate_pattern_guide(
                row["category_name"], row["name"], example_text
            ),
            to_text=lambda value: value.model_dump_json(),
        )
    except MissingApiKeyError as exc:
        db.write_log(conn, level="error", event="missing_api_key", detail=str(exc))
        raise HTTPException(status_code=503, detail={"reason": "missing_api_key"}) from exc
    except PiNotFoundError as exc:
        db.write_log(conn, level="error", event="pi_not_found", detail=str(exc))
        raise HTTPException(status_code=503, detail={"reason": "pi_not_found"}) from exc
    except SolverError as exc:
        db.write_log(conn, level="error", event="pattern_guide_failed", detail=str(exc))
        logger.warning("pattern guide generation failed: %s", exc)
        raise HTTPException(status_code=502, detail={"reason": "agent_failed"}) from exc

    db.set_pattern_guide(conn, pattern_id, guide.model_dump_json())
    return guide


@router.patch("/{pattern_id}/guide", response_model=PatternGuide)
def update_pattern_guide(
    pattern_id: int,
    guide: PatternGuide,
    conn: DbConn,
) -> PatternGuide:
    """儲存老師手動編輯的題型卡。"""
    if db.get_pattern(conn, pattern_id) is None:
        raise HTTPException(status_code=404, detail={"reason": "pattern_not_found"})
    db.set_pattern_guide(conn, pattern_id, guide.model_dump_json())
    return guide
