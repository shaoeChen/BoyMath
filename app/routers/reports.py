"""家長報告：一週的報告事實即時算，模型寫的敘述存檔（spec 0024）。"""

from __future__ import annotations

import logging
import sqlite3
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app import db, report
from app.agent.recorder import run_recorded
from app.agent.service import LlmNotConfiguredError, Solver, SolverError
from app.deps import get_db, get_solver
from app.schema import (
    ParentReport,
    ReportFacts,
    WeeklyReportRequest,
    WeeklyReportResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/reports", tags=["reports"])

DbConn = Annotated[sqlite3.Connection, Depends(get_db)]
SolverDep = Annotated[Solver, Depends(get_solver)]


def _resolve_week(text: str | None) -> date:
    """解析週起點；不合法回 422 `invalid_week`。"""
    try:
        return report.parse_week_start(text, report.local_today())
    except report.InvalidWeekError as exc:
        raise HTTPException(status_code=422, detail={"reason": "invalid_week"}) from exc


def _response(conn: sqlite3.Connection, facts: ReportFacts) -> WeeklyReportResponse:
    """組回應：有存檔就回存檔並比對是否過時；沒有活動回固定文字。"""
    saved = db.get_parent_report(conn, facts.week_start)
    has_activity = facts.has_activity()
    base = {
        "week_start": facts.week_start,
        "week_end": facts.week_end,
        "has_activity": has_activity,
        "facts": facts,
    }
    if saved is not None:
        return WeeklyReportResponse(
            **base,
            report=ParentReport.model_validate_json(saved["report_json"]),
            created_at=saved["created_at"],
            stale=report.is_stale(saved["facts_json"], facts),
        )
    if not has_activity:
        return WeeklyReportResponse(**base, report=report.no_activity_report())
    return WeeklyReportResponse(**base)


@router.get("/weekly", response_model=WeeklyReportResponse)
def get_weekly_report(
    conn: DbConn,
    week_start: Annotated[str | None, Query()] = None,
) -> WeeklyReportResponse:
    """看某週的家長報告；省略週起點就是本週。不呼叫模型。"""
    facts = report.build_report_facts(conn, _resolve_week(week_start))
    return _response(conn, facts)


@router.post("/weekly", response_model=WeeklyReportResponse)
async def create_weekly_report(
    payload: WeeklyReportRequest,
    conn: DbConn,
    solver: SolverDep,
) -> WeeklyReportResponse:
    """產生（或重新產生）某週的家長報告並存檔；沒有活動的週不呼叫模型。"""
    facts = report.build_report_facts(conn, _resolve_week(payload.week_start))
    if not facts.has_activity():
        return _response(conn, facts)

    facts_json = facts.model_dump_json()
    try:
        result = await run_recorded(
            conn,
            kind="parent_report",
            prompt=facts_json,
            call=lambda: solver.generate_parent_report(facts),
            to_text=lambda value: value.model_dump_json(),
        )
    except LlmNotConfiguredError as exc:
        db.write_log(conn, level="error", event="llm_not_configured", detail=str(exc))
        raise HTTPException(status_code=503, detail={"reason": "llm_not_configured"}) from exc
    except SolverError as exc:
        db.write_log(conn, level="error", event="parent_report_failed", detail=str(exc))
        logger.warning("parent report failed: %s", exc)
        raise HTTPException(status_code=502, detail={"reason": "agent_failed"}) from exc

    db.save_parent_report(conn, facts.week_start, facts_json, result.model_dump_json())
    return _response(conn, facts)
