"""大分類查詢端點。"""

from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app import db
from app.deps import get_db
from app.schema import (
    CategoryCreate,
    CategoryDetail,
    CategorySummary,
    MergeCategoriesRequest,
    PatternDetail,
    ProblemDetail,
    RenameCategoryRequest,
    Step,
    parse_figure,
    parse_pattern_guide,
    parse_thinking,
)

router = APIRouter(prefix="/api/categories", tags=["categories"])

DbConn = Annotated[sqlite3.Connection, Depends(get_db)]


@router.get("", response_model=list[CategorySummary])
def list_categories(
    conn: DbConn, q: str = "", include_empty: bool = False
) -> list[CategorySummary]:
    """列出大分類；預設只回至少有一題的，命名卡可要求含空分類。"""
    return [
        CategorySummary(
            id=row["id"],
            name=row["name"],
            pattern_count=row["pattern_count"],
            problem_count=row["problem_count"],
        )
        for row in db.list_categories(conn, q, include_empty=include_empty)
    ]


@router.post("", response_model=CategorySummary, status_code=201)
def create_category(payload: CategoryCreate, conn: DbConn) -> CategorySummary:
    """建立空的大分類；名稱不能跟現有的重複。"""
    try:
        category_id = db.create_category(conn, payload.name)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail={"reason": "category_name_taken"}) from exc

    db.write_log(
        conn,
        level="info",
        event="category_created",
        detail=f"{category_id}:{payload.name}",
    )
    return CategorySummary(
        id=category_id,
        name=payload.name,
        pattern_count=0,
        problem_count=0,
    )


@router.get("/{category_id}", response_model=CategoryDetail)
def get_category(conn: DbConn, category_id: int) -> CategoryDetail:
    """取得單一大分類與底下的題型、題型卡與題目。"""
    row = db.get_category(conn, category_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"reason": "category_not_found"})

    patterns = []
    for pattern in db.list_patterns_by_category(conn, category_id):
        if pattern["problem_count"] == 0:
            continue
        problems = []
        for problem in db.list_problems_by_pattern(conn, pattern["id"]):
            key_move, questions = parse_thinking(problem["thinking_json"])
            problems.append(
                ProblemDetail(
                    id=problem["id"],
                    problem_text=problem["problem_text"],
                    answer=problem["answer"],
                    tip=problem["tip"],
                    key_move=key_move,
                    questions=questions,
                    steps=[
                        Step(
                            no=step["step_no"],
                            say=step["say"],
                            why=step["why"],
                            math=step["math"],
                        )
                        for step in db.get_steps(conn, problem["id"])
                    ],
                    figure=parse_figure(problem["figure_json"]),
                )
            )
        patterns.append(
            PatternDetail(
                id=pattern["id"],
                name=pattern["name"],
                guide=parse_pattern_guide(pattern["guide_json"]),
                problems=problems,
            )
        )

    return CategoryDetail(id=row["id"], name=row["name"], patterns=patterns)


@router.patch("/{category_id}", response_model=CategorySummary)
def rename_category(
    category_id: int,
    payload: RenameCategoryRequest,
    conn: DbConn,
) -> CategorySummary:
    """改大分類名稱；名稱被別的大分類用掉就拒絕，不合併。"""
    row = db.get_category(conn, category_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"reason": "category_not_found"})
    old_name = row["name"]
    try:
        db.rename_category(conn, category_id, payload.name)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail={"reason": "category_name_taken"}) from exc

    db.write_log(
        conn,
        level="info",
        event="category_renamed",
        detail=f"{category_id}:{old_name}->{payload.name}",
    )
    summary = next(item for item in db.list_categories(conn) if item["id"] == category_id)
    return CategorySummary(
        id=summary["id"],
        name=summary["name"],
        pattern_count=summary["pattern_count"],
        problem_count=summary["problem_count"],
    )


@router.post("/merge", response_model=CategoryDetail)
def merge_categories(payload: MergeCategoriesRequest, conn: DbConn) -> CategoryDetail:
    """把來源大分類的題型與題目併到目標，來源大分類刪除。"""
    if payload.source_id == payload.target_id:
        raise HTTPException(status_code=400, detail={"reason": "same_category"})
    if db.get_category(conn, payload.source_id) is None:
        raise HTTPException(status_code=404, detail={"reason": "category_not_found"})
    if db.get_category(conn, payload.target_id) is None:
        raise HTTPException(status_code=404, detail={"reason": "category_not_found"})

    db.merge_categories(conn, payload.source_id, payload.target_id)
    db.write_log(
        conn,
        level="info",
        event="categories_merged",
        detail=f"{payload.source_id}->{payload.target_id}",
    )
    return get_category(conn, payload.target_id)
