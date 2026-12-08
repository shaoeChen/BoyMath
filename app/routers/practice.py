"""考前複習：依題型生成類題。"""

from __future__ import annotations

import json
import logging
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app import db
from app.agent.recorder import run_recorded
from app.agent.service import MissingApiKeyError, PiNotFoundError, Solver, SolverError
from app.deps import get_db, get_solver
from app.schema import (
    PracticeItem,
    PracticeItemAcceptResponse,
    PracticeLogItem,
    PracticeLogSet,
    PracticeRequest,
    PracticeSetResponse,
    PracticeSolution,
    parse_pattern_guide,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/practice-sets", tags=["practice"])

DbConn = Annotated[sqlite3.Connection, Depends(get_db)]
SolverDep = Annotated[Solver, Depends(get_solver)]


@router.get("", response_model=list[PracticeLogSet])
def list_practice_sets(
    conn: DbConn,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[PracticeLogSet]:
    """練習紀錄：列出歷史練習組，新到舊，含每題的驗收狀態。"""
    rows = db.list_practice_sets(conn, limit=limit)
    set_ids = [int(row["id"]) for row in rows]
    items_by_set: dict[int, list[PracticeLogItem]] = {set_id: [] for set_id in set_ids}
    for item in db.list_practice_items_for_sets(conn, set_ids):
        items_by_set[int(item["practice_set_id"])].append(
            PracticeLogItem(
                item_no=item["item_no"],
                problem_text=item["problem_text"],
                tip=item["tip"],
                answer=item["answer"],
                accepted_at=item["accepted_at"],
            )
        )
    return [
        PracticeLogSet(
            id=row["id"],
            pattern_id=row["pattern_id"],
            pattern_name=row["pattern_name"],
            category_name=row["category_name"],
            created_at=row["created_at"],
            items=items_by_set[int(row["id"])],
        )
        for row in rows
    ]


@router.post("", response_model=PracticeSetResponse, status_code=201)
async def create_practice_set(
    payload: PracticeRequest,
    conn: DbConn,
    solver: SolverDep,
) -> PracticeSetResponse:
    """依指定題型生成類題並存檔。"""
    pattern_row = db.get_pattern(conn, payload.pattern_id)
    if pattern_row is None:
        raise HTTPException(status_code=404, detail={"reason": "pattern_not_found"})

    try:
        items = await run_recorded(
            conn,
            kind="generate_practice",
            prompt=f"{pattern_row['category_name']} / {pattern_row['name']}　{payload.count} 題",
            call=lambda: solver.generate_practice(pattern_row["name"], payload.count),
            to_text=lambda value: ", ".join(item.problem_text for item in value),
        )
    except MissingApiKeyError as exc:
        db.write_log(conn, level="error", event="missing_api_key", detail=str(exc))
        raise HTTPException(status_code=503, detail={"reason": "missing_api_key"}) from exc
    except PiNotFoundError as exc:
        db.write_log(conn, level="error", event="pi_not_found", detail=str(exc))
        raise HTTPException(status_code=503, detail={"reason": "pi_not_found"}) from exc
    except SolverError as exc:
        db.write_log(conn, level="error", event="practice_failed", detail=str(exc))
        logger.warning("practice generation failed: %s", exc)
        raise HTTPException(status_code=502, detail={"reason": "agent_failed"}) from exc

    set_id = db.create_practice_set(
        conn,
        pattern_id=pattern_row["id"],
        category_id=pattern_row["category_id"],
        items=[(item.no, item.problem_text, item.tip, item.answer) for item in items],
    )

    return PracticeSetResponse(
        id=set_id,
        pattern_id=pattern_row["id"],
        pattern_name=pattern_row["name"],
        category_name=pattern_row["category_name"],
        pattern_guide=parse_pattern_guide(pattern_row["guide_json"]),
        items=[PracticeItem(**item.model_dump()) for item in items],
    )


@router.post("/{set_id}/items/{item_no}/solution", response_model=PracticeSolution)
async def solve_practice_item(
    set_id: int,
    item_no: int,
    conn: DbConn,
    solver: SolverDep,
) -> PracticeSolution:
    """看解題過程：依類題文字請 agent 產出解題流程。"""
    if db.get_practice_set(conn, set_id) is None:
        raise HTTPException(status_code=404, detail={"reason": "set_not_found"})
    item = db.get_practice_item(conn, set_id, item_no)
    if item is None:
        raise HTTPException(status_code=404, detail={"reason": "item_not_found"})

    try:
        steps = await run_recorded(
            conn,
            kind="solve_practice",
            prompt=item["problem_text"],
            call=lambda: solver.solve_practice(item["problem_text"], item["answer"]),
            to_text=lambda value: json.dumps(
                [step.model_dump() for step in value], ensure_ascii=False
            ),
        )
    except MissingApiKeyError as exc:
        db.write_log(conn, level="error", event="missing_api_key", detail=str(exc))
        raise HTTPException(status_code=503, detail={"reason": "missing_api_key"}) from exc
    except PiNotFoundError as exc:
        db.write_log(conn, level="error", event="pi_not_found", detail=str(exc))
        raise HTTPException(status_code=503, detail={"reason": "pi_not_found"}) from exc
    except SolverError as exc:
        db.write_log(conn, level="error", event="practice_solution_failed", detail=str(exc))
        logger.warning("practice solution failed: %s", exc)
        raise HTTPException(status_code=502, detail={"reason": "agent_failed"}) from exc

    return PracticeSolution(steps=steps)


@router.post("/{set_id}/items/{item_no}/accept", response_model=PracticeItemAcceptResponse)
def accept_practice_item(
    set_id: int,
    item_no: int,
    conn: DbConn,
) -> PracticeItemAcceptResponse:
    """驗收：家長核對紙本後標記通過；再按一次取消（誤點修正）。"""
    if db.get_practice_set(conn, set_id) is None:
        raise HTTPException(status_code=404, detail={"reason": "set_not_found"})
    row = db.toggle_practice_item_accept(conn, set_id, item_no)
    if row is None:
        raise HTTPException(status_code=404, detail={"reason": "item_not_found"})
    return PracticeItemAcceptResponse(item_no=row["item_no"], accepted_at=row["accepted_at"])
