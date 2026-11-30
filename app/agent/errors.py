"""agent 相關的例外型別。

獨立成一個模組，讓 pi_client、service 與 router 都能共用，不必互相匯入。
"""

from __future__ import annotations


class SolverError(RuntimeError):
    """呼叫 agent 失敗，或 agent 的輸出無法驗證。"""


class MissingApiKeyError(SolverError):
    """沒有設定 GLM_API_KEY，連呼叫都不該發生。"""


class PiError(SolverError):
    """Pi 子行程回了錯誤，或沒有把話說完。"""


class PiNotFoundError(PiError):
    """找不到可以執行的 Pi。"""
