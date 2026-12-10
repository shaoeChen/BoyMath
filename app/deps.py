"""FastAPI 依賴：資料庫連線與 solver。"""

from __future__ import annotations

import functools
import sqlite3
from collections.abc import Iterator

from app import db
from app.agent.service import LlmSolver, Solver


def get_db() -> Iterator[sqlite3.Connection]:
    """每個請求開一條資料庫連線，結束就關掉。"""
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


@functools.cache
def get_solver() -> Solver:
    """回傳整個 app 共用的 solver。

    模型呼叫一次只跑一個，序列化的鎖必須共用，所以不能每個請求都建一個新的（ADR 0015）。
    """
    return LlmSolver()
