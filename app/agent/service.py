"""解題服務：把題目交給 agent，取回驗證過的結果。

FakeSolver 讓測試與沒有設定模型連線的環境也能把整條流程跑完；LlmSolver 是真的實作，
透過 OpenAI 相容的 Chat Completions 呼叫模型（ADR 0013）。
"""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import Awaitable, Callable, Sequence
from typing import Protocol

from app import config, figure
from app.agent import prompts
from app.agent.errors import LlmError, LlmNotConfiguredError, SolverError
from app.agent.llm_client import ImagePart, chat
from app.report import report_problems
from app.schema import (
    ParentReport,
    PatternGuide,
    PracticeItem,
    PracticeSet,
    PracticeSolution,
    ReportFacts,
    Solution,
    Step,
)
from app.traditional import to_traditional

__all__ = [
    "FakeSolver",
    "LlmError",
    "LlmNotConfiguredError",
    "LlmSolver",
    "Solver",
    "SolverError",
]

Runner = Callable[[str, Sequence[ImagePart]], Awaitable[str]]


def _fake_pattern_guide() -> PatternGuide:
    """測試與沒有金鑰時用的題型卡。"""
    return PatternGuide(
        recognize="題目要求兩個以上整數的共同最大因數。",
        moves=["分解", "找共同", "取最小次方"],
        tool="質因數分解直式",
        pitfalls=["漏掉共同的質因數", "取到次方較大的"],
        check="把答案乘回去，兩數都要能整除。",
    )


class Solver(Protocol):
    """把題目交給 agent，取回驗證過的解題流程。"""

    async def solve(
        self, image: bytes, mime_type: str, known: Sequence[tuple[str, Sequence[str]]]
    ) -> Solution:
        """依圖片解出一題，並回傳結構化的解題流程。"""
        ...

    async def generate_practice(
        self,
        pattern_name: str,
        count: int,
        guide: PatternGuide | None = None,
        examples: Sequence[tuple[str, str]] = (),
    ) -> list[PracticeItem]:
        """依題型生成指定數量的類題。"""
        ...

    async def solve_practice(self, problem_text: str, answer: str | None) -> list[Step]:
        """講解一道類題，回傳解題流程的步驟。"""
        ...

    async def generate_pattern_guide(
        self, category_name: str, pattern_name: str, example_text: str
    ) -> PatternGuide:
        """依大分類、題型與範例題目，寫一張可重複使用的題型卡。"""
        ...

    async def generate_parent_report(self, facts: ReportFacts) -> ParentReport:
        """依報告事實寫一週的家長報告。"""
        ...


class FakeSolver:
    """回傳固定內容的假 solver，讓沒有金鑰也能跑完整條流程。"""

    async def solve(
        self, image: bytes, mime_type: str, known: Sequence[tuple[str, Sequence[str]]]
    ) -> Solution:
        """回傳一題固定的最大公因數範例。"""
        del image, mime_type, known
        return Solution.model_validate(
            {
                "problem_text": "求 36 與 48 的最大公因數",
                "final_answer": "12",
                "category_name": "因數與倍數",
                "pattern_name": "最大公因數",
                "key_move": "先把兩數分解成質因數，再取共同質因數的最小次方。",
                "pattern_guide": _fake_pattern_guide().model_dump(),
                "questions": [
                    {
                        "ask": "最大公因數是什麼？",
                        "answer": "兩數共有的因數中最大的那一個。",
                    },
                    {
                        "ask": "要怎麼找共同因數？",
                        "answer": "先把兩數都分解成質因數。",
                    },
                    {
                        "ask": "共同質因數要取幾次方？",
                        "answer": "取兩邊次方較小的。",
                    },
                ],
                "steps": [
                    {
                        "no": 1,
                        "say": "最大公因數是兩數共有的因數中最大的。先把兩數分解成質因數。",
                        "why": "沒有分解，就看不出兩數共有什麼。",
                        "math": "36 = 2^2 \\times 3^2",
                    },
                    {
                        "no": 2,
                        "say": "48 也分解成質因數。",
                        "why": "兩個都要分解，才能兩兩比對。",
                        "math": "48 = 2^4 \\times 3",
                    },
                    {
                        "no": 3,
                        "say": "取共同質因數中次方最小的，乘起來就是最大公因數。",
                        "why": "共同質因數取最小次方，乘起來才是最大的公因數。",
                        "math": "2^2 \\times 3 = 12",
                    },
                ],
            }
        )

    async def generate_practice(
        self,
        pattern_name: str,
        count: int,
        guide: PatternGuide | None = None,
        examples: Sequence[tuple[str, str]] = (),
    ) -> list[PracticeItem]:
        """回傳固定樣板的類題。"""
        del pattern_name, guide, examples
        templates = [
            PracticeItem(
                no=1,
                problem_text="如圖，長方形 ABCD 的邊長如標示，求長方形 ABCD 的面積。",
                tip="長方形面積是長乘寬",
                answer="12",
                figure=figure.Figure.model_validate(
                    {
                        "points": [
                            {"id": "A", "x": 0, "y": 0},
                            {"id": "B", "x": 3, "y": 0},
                            {"id": "C", "x": 3, "y": 4},
                            {"id": "D", "x": 0, "y": 4},
                        ],
                        "polygons": [{"points": ["A", "B", "C", "D"], "style": "outline"}],
                        "edge_labels": [
                            {"from": "A", "to": "B", "text": "3"},
                            {"from": "B", "to": "C", "text": "4"},
                        ],
                    }
                ),
            ),
            PracticeItem(
                no=2, problem_text="求 18 與 30 的最大公因數", tip="找共同質因數", answer="6"
            ),
            PracticeItem(
                no=3, problem_text="求 45 與 60 的最大公因數", tip="取最小次方", answer="15"
            ),
            PracticeItem(
                no=4, problem_text="求 28 與 42 的最大公因數", tip="先質因數分解", answer="14"
            ),
            PracticeItem(
                no=5, problem_text="求 16 與 40 的最大公因數", tip="找共同質因數", answer="8"
            ),
        ]
        return [
            template.model_copy(update={"no": no})
            for no, template in enumerate(
                (templates[index % len(templates)] for index in range(count)), start=1
            )
        ]

    async def solve_practice(self, problem_text: str, answer: str | None) -> list[Step]:
        """回傳固定三步的類題解題流程。"""
        del problem_text, answer
        return [
            Step(
                no=1,
                say="最大公因數是兩數共有的因數中最大的。",
                why="先確定要找的是什麼，才不會算成最小公倍數。",
                math=None,
            ),
            Step(
                no=2,
                say="先把兩數分解成質因數。",
                why="分解後才看得見兩數共有什麼。",
                math="24 = 2^3 \\times 3",
            ),
            Step(
                no=3,
                say="取共同質因數的最小次方，乘起來就是答案。",
                why="共同質因數取最小次方，才不會多乘。",
                math="2^2 \\times 3 = 12",
            ),
        ]

    async def generate_pattern_guide(
        self, category_name: str, pattern_name: str, example_text: str
    ) -> PatternGuide:
        """回傳固定的最大公因數題型卡。"""
        del category_name, pattern_name, example_text
        return _fake_pattern_guide()

    async def generate_parent_report(self, facts: ReportFacts) -> ParentReport:
        """用固定模板從事實組出家長報告，只給測試與沒有模型的開發用。"""
        learned = [f"又練了{item.pattern_name}" for item in facts.learned_patterns]
        practice_more = [f"{item.pattern_name}需要多一點練習" for item in facts.needs_practice]
        actions = {
            "practice_more": "補一組",
            "accept_on_paper": "拿紙本來驗收",
            "try_pattern": "試試看",
        }
        next_steps = [
            f"{step.pattern_name}：{actions[step.kind]}" for step in facts.next_step_candidates
        ]
        return ParentReport(
            summary="這週有練習紀錄。家長報告由測試模板產生。下面列出題型與下一步。",
            learned=learned[: config.MAX_REPORT_LIST_ITEMS],
            practice_more=practice_more[: config.MAX_REPORT_LIST_ITEMS],
            next_steps=next_steps[: config.MAX_REPORT_LIST_ITEMS],
        )


def _load_json(reply: str) -> object:
    """從模型回覆裡挖出 JSON 物件；模型偶爾會包 markdown 或加前後說明。"""
    text = reply.strip()
    if text.startswith("```"):
        text = "\n".join(text.splitlines()[1:])
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("回覆裡找不到 JSON 物件")
    return json.loads(text[start : end + 1])


def _parse_solution(reply: str) -> tuple[Solution | None, str | None]:
    """驗證解題結果；題型卡壞掉只丟卡，不讓整份解題失敗。"""
    try:
        data = _load_json(reply)
        if not isinstance(data, dict):
            raise ValueError("回覆的最外層必須是 JSON 物件")
        guide_data = data.pop("pattern_guide", None)
        solution = Solution.model_validate(data)
        if guide_data is not None:
            try:
                solution.pattern_guide = PatternGuide.model_validate(guide_data)
            except ValueError:
                solution.pattern_guide = None
        return solution, None
    except ValueError as exc:
        return None, str(exc)


def _parse_items(reply: str, count: int) -> tuple[list[PracticeItem] | None, str | None]:
    """驗證類題；題數不對或圖與答案不符算不合格，無法驗證則跳過不退回。"""
    try:
        practice = PracticeSet.model_validate(_load_json(reply))
    except ValueError as exc:
        return None, str(exc)
    if len(practice.items) != count:
        return None, f"要求 {count} 題，收到 {len(practice.items)} 題"
    mismatches = [
        verdict.detail
        for item in practice.items
        if (verdict := figure.verify_practice_item(item)).status == "mismatch"
    ]
    if mismatches:
        return None, "；".join(str(detail) for detail in mismatches)
    return practice.items, None


def _parse_practice_solution(reply: str) -> tuple[PracticeSolution | None, str | None]:
    """驗證類題的解題流程；不合格時回傳錯誤說明。"""
    try:
        return PracticeSolution.model_validate(_load_json(reply)), None
    except ValueError as exc:
        return None, str(exc)


def _parse_pattern_guide(reply: str) -> tuple[PatternGuide | None, str | None]:
    """驗證題型卡；不合格時回傳錯誤說明。"""
    try:
        return PatternGuide.model_validate(_load_json(reply)), None
    except ValueError as exc:
        return None, str(exc)


def _parse_parent_report(reply: str, facts: ReportFacts) -> tuple[ParentReport | None, str | None]:
    """驗證家長報告：型別之外還要守住句數、條數、名稱與禁用詞。"""
    try:
        report = ParentReport.model_validate(_load_json(reply))
    except ValueError as exc:
        return None, str(exc)
    problem = report_problems(report, facts)
    if problem is not None:
        return None, problem
    return report, None


class LlmSolver:
    """真的呼叫模型連線，兩次驗證不過就把錯誤往外丟。"""

    def __init__(
        self,
        runner: Runner = chat,
        max_concurrent_calls: int = config.LLM_MAX_CONCURRENT_CALLS,
    ) -> None:
        """用指定的 runner 送 prompt；測試會換成假的 runner。"""
        self._runner = runner
        # 上游同時收到多支請求會回 429，所有任務共用同一個上限（ADR 0015）。
        self._slots = asyncio.Semaphore(max_concurrent_calls)

    async def solve(
        self, image: bytes, mime_type: str, known: Sequence[tuple[str, Sequence[str]]]
    ) -> Solution:
        """看圖解題，取回驗證過的解題流程。"""
        images = (ImagePart(data=base64.b64encode(image).decode("ascii"), mime_type=mime_type),)
        message = prompts.solve_prompt(known)
        reply = await self._ask(message, images)
        solution, error = _parse_solution(reply)
        if solution is not None:
            return solution

        assert error is not None
        reply = await self._ask(prompts.retry_message(message, error), images)
        solution, second_error = _parse_solution(reply)
        if solution is not None:
            return solution
        raise SolverError(f"模型兩次輸出都不合格：{second_error}")

    async def generate_practice(
        self,
        pattern_name: str,
        count: int,
        guide: PatternGuide | None = None,
        examples: Sequence[tuple[str, str]] = (),
    ) -> list[PracticeItem]:
        """依題型生成指定數量的類題。"""
        message = prompts.practice_prompt(pattern_name, count, guide, examples)
        reply = await self._ask(message, ())
        items, error = _parse_items(reply, count)
        if items is not None:
            return items

        assert error is not None
        reply = await self._ask(prompts.retry_message(message, error), ())
        items, second_error = _parse_items(reply, count)
        if items is not None:
            return items
        raise SolverError(f"模型兩次出的類題都不合格：{second_error}")

    async def solve_practice(self, problem_text: str, answer: str | None) -> list[Step]:
        """講解一道類題，取回驗證過的步驟。"""
        message = prompts.practice_solution_prompt(problem_text, answer)
        reply = await self._ask(message, ())
        solution, error = _parse_practice_solution(reply)
        if solution is not None:
            return solution.steps

        assert error is not None
        reply = await self._ask(prompts.retry_message(message, error), ())
        solution, second_error = _parse_practice_solution(reply)
        if solution is not None:
            return solution.steps
        raise SolverError(f"模型兩次都沒把這題講清楚：{second_error}")

    async def generate_pattern_guide(
        self, category_name: str, pattern_name: str, example_text: str
    ) -> PatternGuide:
        """依大分類、題型與範例題目，取回驗證過的題型卡。"""
        message = prompts.pattern_guide_prompt(category_name, pattern_name, example_text)
        reply = await self._ask(message, ())
        guide, error = _parse_pattern_guide(reply)
        if guide is not None:
            return guide

        assert error is not None
        reply = await self._ask(prompts.retry_message(message, error), ())
        guide, second_error = _parse_pattern_guide(reply)
        if guide is not None:
            return guide
        raise SolverError(f"模型兩次寫的題型卡都不合格：{second_error}")

    async def generate_parent_report(self, facts: ReportFacts) -> ParentReport:
        """依報告事實取回驗證過的家長報告。"""
        message = prompts.parent_report_prompt(facts.model_dump_json(indent=2))
        reply = await self._ask(message, ())
        report, error = _parse_parent_report(reply, facts)
        if report is not None:
            return report

        assert error is not None
        reply = await self._ask(prompts.retry_message(message, error), ())
        report, second_error = _parse_parent_report(reply, facts)
        if report is not None:
            return report
        raise SolverError(f"模型兩次寫的家長報告都不合格：{second_error}")

    async def _ask(self, message: str, images: Sequence[ImagePart]) -> str:
        async with self._slots:
            reply = await self._runner(message, images)
        # 模型偶爾會吐出簡體字；在解析前統一轉成台灣正體，題型名、題型卡、步驟才不會露出簡體，
        # 題型名也才對得上既有題型（spec 0029）。
        return to_traditional(reply)
