"""拍題、解題、改題型的端點。"""

from __future__ import annotations

import logging
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile

from app import config, db, images, topics
from app.agent.recorder import run_recorded
from app.agent.service import MissingApiKeyError, PiNotFoundError, Solver, SolverError
from app.deps import get_db, get_solver
from app.schema import (
    ProblemResponse,
    SetProblemPatternRequest,
    Step,
    Thinking,
    parse_pattern_guide,
    parse_thinking,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/problems", tags=["problems"])

DbConn = Annotated[sqlite3.Connection, Depends(get_db)]
SolverDep = Annotated[Solver, Depends(get_solver)]


@router.post("", response_model=ProblemResponse, status_code=201)
async def create_problem(
    conn: DbConn,
    solver: SolverDep,
    image: Annotated[UploadFile, File(description="題目照片")],
) -> ProblemResponse:
    """收下題目照片，交給 agent 解題，並存進題庫。"""
    content = await image.read()
    if not content:
        raise HTTPException(status_code=400, detail={"reason": "empty_image"})
    if len(content) > config.MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail={"reason": "image_too_large"})

    mime_type = image.content_type or "image/png"
    known = topics.known_categories(conn)

    try:
        solution = await run_recorded(
            conn,
            kind="solve_problem",
            prompt=f"[image {len(content)} bytes, {mime_type}]",
            call=lambda: solver.solve(content, mime_type, known),
            to_text=lambda value: value.model_dump_json(),
        )
    except MissingApiKeyError as exc:
        db.write_log(conn, level="error", event="missing_api_key", detail=str(exc))
        raise HTTPException(status_code=503, detail={"reason": "missing_api_key"}) from exc
    except PiNotFoundError as exc:
        db.write_log(conn, level="error", event="pi_not_found", detail=str(exc))
        raise HTTPException(status_code=503, detail={"reason": "pi_not_found"}) from exc
    except SolverError as exc:
        db.write_log(conn, level="error", event="solve_failed", detail=str(exc))
        logger.warning("solve failed: %s", exc)
        raise HTTPException(status_code=502, detail={"reason": "agent_failed"}) from exc

    category_id, _ = topics.resolve_category(conn, solution.category_name)
    pattern_id = topics.resolve_pattern(conn, category_id, solution.pattern_name)
    pattern_row = db.get_pattern(conn, pattern_id)
    assert pattern_row is not None
    guide = parse_pattern_guide(pattern_row["guide_json"])
    if guide is None and solution.pattern_guide is not None:
        db.set_pattern_guide(conn, pattern_id, solution.pattern_guide.model_dump_json())
        guide = solution.pattern_guide

    thinking = Thinking(key_move=solution.key_move, questions=solution.questions)
    problem_id = db.create_problem(
        conn,
        image_path=images.save_image(content),
        problem_text=solution.problem_text,
        answer=solution.final_answer,
        category_id=category_id,
        pattern_id=pattern_id,
        thinking_json=thinking.model_dump_json(),
        steps=[(step.no, step.say, step.math, step.why) for step in solution.steps],
    )
    db.write_log(conn, level="info", event="problem_created", detail=f"problem_id={problem_id}")

    return ProblemResponse(
        id=problem_id,
        problem_text=solution.problem_text,
        final_answer=solution.final_answer,
        category_id=category_id,
        category_name=pattern_row["category_name"],
        pattern_id=pattern_id,
        pattern_name=pattern_row["name"],
        key_move=solution.key_move,
        questions=solution.questions,
        pattern_guide=guide,
        steps=[Step(no=s.no, say=s.say, why=s.why, math=s.math) for s in solution.steps],
    )


@router.delete("/{problem_id}", status_code=204)
def delete_problem(problem_id: int, conn: DbConn) -> Response:
    """刪除一道題目、它的解題步驟與照片；題型與大分類保留。"""
    image_path = db.delete_problem(conn, problem_id)
    if image_path is None:
        raise HTTPException(status_code=404, detail={"reason": "problem_not_found"})

    db.write_log(conn, level="info", event="problem_deleted", detail=f"problem_id={problem_id}")

    try:
        images.delete_image(image_path)
    except OSError as exc:
        db.write_log(conn, level="warning", event="image_delete_failed", detail=str(exc))
        logger.warning("image delete failed: %s", exc)

    return Response(status_code=204)


@router.patch("/{problem_id}/pattern", response_model=ProblemResponse)
def set_problem_pattern(
    problem_id: int,
    payload: SetProblemPatternRequest,
    conn: DbConn,
) -> ProblemResponse:
    """把題目改掛到指定題型；給名稱時沿用或建立大分類與題型。"""
    row = db.get_problem(conn, problem_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"reason": "problem_not_found"})

    if payload.pattern_id is not None:
        target = db.get_pattern(conn, payload.pattern_id)
        if target is None:
            raise HTTPException(status_code=404, detail={"reason": "pattern_not_found"})
        category_id = int(target["category_id"])
        pattern_id = int(target["id"])
    else:
        assert payload.category_name is not None
        assert payload.pattern_name is not None
        category_id, _ = topics.resolve_category(conn, payload.category_name)
        pattern_id = topics.resolve_pattern(conn, category_id, payload.pattern_name)

    old_pattern_id = row["pattern_id"]
    db.set_problem_pattern(conn, problem_id, pattern_id, category_id)
    updated = db.get_problem(conn, problem_id)
    assert updated is not None
    steps = db.get_steps(conn, problem_id)
    key_move, questions = parse_thinking(updated["thinking_json"])
    pattern_row = db.get_pattern(conn, pattern_id)
    assert pattern_row is not None

    if (
        old_pattern_id is not None
        and old_pattern_id != pattern_id
        and pattern_row["guide_json"] is None
        and db.count_problems_by_pattern(conn, old_pattern_id) == 0
    ):
        old_pattern = db.get_pattern(conn, old_pattern_id)
        if old_pattern is not None and old_pattern["guide_json"] is not None:
            db.set_pattern_guide(conn, pattern_id, old_pattern["guide_json"])
            pattern_row = db.get_pattern(conn, pattern_id)
            assert pattern_row is not None

    return ProblemResponse(
        id=updated["id"],
        problem_text=updated["problem_text"],
        final_answer=updated["answer"],
        category_id=category_id,
        category_name=pattern_row["category_name"],
        pattern_id=pattern_id,
        pattern_name=pattern_row["name"],
        key_move=key_move,
        questions=questions,
        pattern_guide=parse_pattern_guide(pattern_row["guide_json"]),
        steps=[
            Step(no=step["step_no"], say=step["say"], why=step["why"], math=step["math"])
            for step in steps
        ],
    )
