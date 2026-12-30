"""考前複習：依題型生成類題。"""

from __future__ import annotations

import json
import logging
import random
import sqlite3
from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app import config, db, figure
from app.agent.recorder import run_recorded
from app.agent.service import LlmNotConfiguredError, Solver, SolverError
from app.deps import get_db, get_solver
from app.schema import (
    PatternGuide,
    PracticeItem,
    PracticeItemAcceptResponse,
    PracticeItemAssistResponse,
    PracticeItemRedoRequest,
    PracticeItemRedoResponse,
    PracticeLogItem,
    PracticeLogSet,
    PracticeRequest,
    PracticeSetResponse,
    PracticeSolution,
    parse_figure,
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
    """練習紀錄：列出歷史練習組，新到舊，含每題的歸屬題型與驗收狀態。"""
    rows = db.list_practice_sets(conn, limit=limit)
    set_ids = [int(row["id"]) for row in rows]
    items_by_set: dict[int, list[PracticeLogItem]] = {set_id: [] for set_id in set_ids}
    guides_by_set: dict[int, dict[int, PatternGuide]] = {set_id: {} for set_id in set_ids}
    for item in db.list_practice_items_for_sets(conn, set_ids):
        set_id = int(item["practice_set_id"])
        items_by_set[set_id].append(
            PracticeLogItem(
                item_no=item["item_no"],
                problem_text=item["problem_text"],
                tip=item["tip"],
                answer=item["answer"],
                accepted_at=item["accepted_at"],
                redo_count=item["redo_count"],
                assisted=bool(item["assisted"]),
                pattern_id=item["pattern_id"],
                pattern_name=item["pattern_name"],
                category_name=item["category_name"],
                figure=parse_figure(item["figure_json"]),
            )
        )
        pattern_id = item["pattern_id"]
        if pattern_id is not None and pattern_id not in guides_by_set[set_id]:
            guide = parse_pattern_guide(item["pattern_guide_json"])
            if guide is not None:
                guides_by_set[set_id][int(pattern_id)] = guide
    return [
        PracticeLogSet(
            id=row["id"],
            pattern_id=row["pattern_id"],
            pattern_name=row["pattern_name"],
            category_name=row["category_name"],
            created_at=row["created_at"],
            pattern_guides=guides_by_set[int(row["id"])],
            items=items_by_set[int(row["id"])],
        )
        for row in rows
    ]


def _resolve_patterns(conn: sqlite3.Connection, pattern_ids: list[int]) -> list[sqlite3.Row]:
    """依請求順序取出題型；任一個不存在就回 404。"""
    by_id = {int(row["id"]): row for row in db.get_patterns_by_ids(conn, pattern_ids)}
    if any(pattern_id not in by_id for pattern_id in pattern_ids):
        raise HTTPException(status_code=404, detail={"reason": "pattern_not_found"})
    return [by_id[pattern_id] for pattern_id in pattern_ids]


def _allocate_quotas(patterns: list[sqlite3.Row], count: int) -> list[tuple[sqlite3.Row, int]]:
    """把總題數平均分給題型；題型比題數多時隨機抽出 `count` 個各出 1 題。"""
    if len(patterns) > count:
        return [(pattern, 1) for pattern in random.sample(patterns, count)]
    base, remainder = divmod(count, len(patterns))
    return [
        (pattern, base + (1 if index < remainder else 0)) for index, pattern in enumerate(patterns)
    ]


def _pattern_examples(conn: sqlite3.Connection, pattern_row: sqlite3.Row) -> list[tuple[str, str]]:
    """取這個題型的原始範例題目（題目文字與答案），最多 `PRACTICE_PROMPT_MAX_EXAMPLES` 題。"""
    problems = db.list_problems_by_pattern(conn, int(pattern_row["id"]))
    return [
        (str(row["problem_text"]), str(row["answer"]))
        for row in problems[: config.PRACTICE_PROMPT_MAX_EXAMPLES]
    ]


async def _generate_item(
    conn: sqlite3.Connection, solver: Solver, pattern_row: sqlite3.Row
) -> PracticeItem:
    """為一個題型出 1 題，失敗時重試到次數用盡；模型連線沒設定則不重試。"""
    attempts = config.PRACTICE_GENERATION_ATTEMPTS
    guide = parse_pattern_guide(pattern_row["guide_json"])
    examples = _pattern_examples(conn, pattern_row)
    for attempt in range(1, attempts + 1):
        try:
            items = await run_recorded(
                conn,
                kind="generate_practice",
                prompt=f"{pattern_row['category_name']} / {pattern_row['name']}　1 題",
                call=lambda: solver.generate_practice(
                    pattern_row["name"], 1, guide=guide, examples=examples
                ),
                to_text=lambda value: ", ".join(
                    [*(item.problem_text for item in value), *figure.verification_notes(value)]
                ),
            )
        except LlmNotConfiguredError:
            raise
        except SolverError:
            if attempt == attempts:
                raise
            continue
        return items[0].model_copy(
            update={
                "pattern_id": int(pattern_row["id"]),
                "pattern_name": str(pattern_row["name"]),
                "category_name": str(pattern_row["category_name"]),
            }
        )
    raise AssertionError("PRACTICE_GENERATION_ATTEMPTS 至少要是 1")


def _collect_pattern_guides(patterns: Sequence[sqlite3.Row]) -> dict[int, PatternGuide]:
    """收集這一組涉及的題型卡，沒有卡的題型不放。"""
    guides: dict[int, PatternGuide] = {}
    for pattern in patterns:
        guide = parse_pattern_guide(pattern["guide_json"])
        if guide is not None:
            guides[int(pattern["id"])] = guide
    return guides


def _raise_for_failed_generation(conn: sqlite3.Connection, results: Sequence[object]) -> None:
    """任一題型出題失敗就整批報錯，不留殘缺的練習組。"""
    errors = [result for result in results if isinstance(result, BaseException)]
    for exc in errors:
        if isinstance(exc, LlmNotConfiguredError):
            db.write_log(conn, level="error", event="llm_not_configured", detail=str(exc))
            raise HTTPException(status_code=503, detail={"reason": "llm_not_configured"}) from exc
    for exc in errors:
        if isinstance(exc, SolverError):
            db.write_log(conn, level="error", event="practice_failed", detail=str(exc))
            logger.warning("practice generation failed: %s", exc)
            raise HTTPException(status_code=502, detail={"reason": "agent_failed"}) from exc
    if errors:
        raise errors[0]


@router.post("", response_model=PracticeSetResponse, status_code=201)
async def create_practice_set(
    payload: PracticeRequest,
    conn: DbConn,
    solver: SolverDep,
) -> PracticeSetResponse:
    """依指定的一個或多個題型生成類題並存檔；多題型時題目順序打亂。"""
    patterns = _resolve_patterns(conn, payload.resolved_pattern_ids())
    quotas = _allocate_quotas(patterns, payload.count)

    # 一次只出一題且不平行：2026-12-10 實測同時發多支請求會被 api.z.ai 限流回 429。
    results: list[PracticeItem | BaseException] = []
    failed = False
    for row, quota in quotas:
        for _ in range(quota):
            try:
                results.append(await _generate_item(conn, solver, row))
            except (LlmNotConfiguredError, SolverError) as exc:
                results.append(exc)
                failed = True
                break
        if failed:
            break
    _raise_for_failed_generation(conn, results)

    merged = [result for result in results if isinstance(result, PracticeItem)]
    if len(quotas) > 1:
        random.shuffle(merged)
    items = [item.model_copy(update={"no": no}) for no, item in enumerate(merged, start=1)]

    used = [row for row, _ in quotas]
    category_ids = {int(row["category_id"]) for row in used}
    single = used[0] if len(used) == 1 else None
    same_category = used[0] if len(category_ids) == 1 else None
    set_id = db.create_practice_set(
        conn,
        pattern_id=int(single["id"]) if single is not None else None,
        category_id=next(iter(category_ids)) if same_category is not None else None,
        items=[
            (
                item.no,
                item.problem_text,
                item.tip,
                item.answer,
                item.pattern_id,
                item.figure.model_dump_json() if item.figure is not None else None,
            )
            for item in items
        ],
    )

    return PracticeSetResponse(
        id=set_id,
        pattern_id=int(single["id"]) if single is not None else None,
        pattern_name=single["name"] if single is not None else None,
        category_name=same_category["category_name"] if same_category is not None else None,
        pattern_guide=parse_pattern_guide(single["guide_json"]) if single is not None else None,
        pattern_guides=_collect_pattern_guides(used),
        items=items,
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
    except LlmNotConfiguredError as exc:
        db.write_log(conn, level="error", event="llm_not_configured", detail=str(exc))
        raise HTTPException(status_code=503, detail={"reason": "llm_not_configured"}) from exc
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
    result = PracticeItemAcceptResponse(item_no=row["item_no"], accepted_at=row["accepted_at"])
    progress = db.get_accept_progress(conn, set_id, item_no)
    if progress is not None:
        result.pattern_name = progress["pattern_name"]
        result.accepted_set_count = progress["accepted_set_count"]
        result.completed_new_set = (
            row["accepted_at"] is not None and progress["accepted_in_set"] == 1
        )
    return result


@router.post("/{set_id}/items/{item_no}/redo", response_model=PracticeItemRedoResponse)
def redo_practice_item(
    set_id: int,
    item_no: int,
    payload: PracticeItemRedoRequest,
    conn: DbConn,
) -> PracticeItemRedoResponse:
    """重寫次數：家長請小孩再寫一次就加一，誤點就減一，最低 0（ADR 0016）。"""
    if db.get_practice_set(conn, set_id) is None:
        raise HTTPException(status_code=404, detail={"reason": "set_not_found"})
    row = db.change_practice_item_redo(conn, set_id, item_no, payload.delta)
    if row is None:
        raise HTTPException(status_code=404, detail={"reason": "item_not_found"})
    return PracticeItemRedoResponse(item_no=row["item_no"], redo_count=row["redo_count"])


@router.post("/{set_id}/items/{item_no}/assist", response_model=PracticeItemAssistResponse)
def assist_practice_item(
    set_id: int,
    item_no: int,
    conn: DbConn,
) -> PracticeItemAssistResponse:
    """需要協助：家長陪著講或看了解題過程才寫出來；再按一次取消（ADR 0016）。"""
    if db.get_practice_set(conn, set_id) is None:
        raise HTTPException(status_code=404, detail={"reason": "set_not_found"})
    row = db.toggle_practice_item_assist(conn, set_id, item_no)
    if row is None:
        raise HTTPException(status_code=404, detail={"reason": "item_not_found"})
    return PracticeItemAssistResponse(item_no=row["item_no"], assisted=bool(row["assisted"]))
