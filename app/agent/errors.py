"""agent 相關的例外型別。

獨立成一個模組，讓 llm_client、service 與 router 都能共用，不必互相匯入。
"""

from __future__ import annotations


class SolverError(RuntimeError):
    """呼叫 agent 失敗，或 agent 的輸出無法驗證。"""


class LlmNotConfiguredError(SolverError):
    """模型連線還沒設定（`LLM_BASE_URL` 或 `LLM_MODEL` 空白），連呼叫都不該發生。"""


class LlmError(SolverError):
    """模型服務連不到、拒絕請求，或回了無法使用的內容。"""
