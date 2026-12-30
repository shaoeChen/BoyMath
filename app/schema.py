"""agent 輸出契約與 API 的 request／response 模型。"""

from __future__ import annotations

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from app import config


def normalize_math(text: str | None) -> str | None:
    r"""把數學式裡的分數統一成 \dfrac；帶分數的整數才會和分數分清楚。"""
    if not text:
        return text
    return text.replace("\\frac", "\\dfrac").replace("\\tfrac", "\\dfrac")


class Question(BaseModel):
    """一個引導思考的問題與它的簡答。"""

    ask: str = Field(min_length=1)
    answer: str = Field(min_length=1)


class PatternGuide(BaseModel):
    """題型卡：同一個題型可重複使用的教法。"""

    recognize: str = Field(min_length=1)
    moves: list[str] = Field(min_length=3, max_length=4)
    tool: str = Field(min_length=1)
    pitfalls: list[str] = Field(min_length=2, max_length=3)
    check: str = Field(min_length=1)


class Thinking(BaseModel):
    """一道題目的破題句與思考問題。"""

    key_move: str = Field(min_length=1)
    questions: list[Question] = Field(min_length=3, max_length=4)


class Step(BaseModel):
    """解題流程中的一拍。"""

    no: int = Field(ge=1)
    say: str = Field(min_length=1)
    why: str | None = None
    math: str | None = None

    @field_validator("math")
    @classmethod
    def math_uses_dfrac(cls, value: str | None) -> str | None:
        r"""數學式一律用 \dfrac，讓帶分數的整數與分數分得清楚。"""
        return normalize_math(value)


def _ensure_steps_numbered_from_one(steps: list[Step]) -> None:
    """要求步驟序號從 1 開始連續遞增，前端才能照順序呈現。"""
    expected = list(range(1, len(steps) + 1))
    if [step.no for step in steps] != expected:
        raise ValueError(f"步驟序號必須是 {expected}，收到 {[s.no for s in steps]}")


def _ensure_steps_have_why(steps: list[Step]) -> None:
    """新的解題流程每一拍都要說「為什麼」，否則教學層就斷了。"""
    missing = [step.no for step in steps if not step.why]
    if missing:
        raise ValueError(f"第 {missing} 拍缺少 why")


class Solution(BaseModel):
    """agent 對一道題目的完整解題結果。"""

    problem_text: str = Field(min_length=1)
    final_answer: str = Field(min_length=1)
    category_name: str = Field(min_length=1)
    pattern_name: str = Field(min_length=1)
    key_move: str = Field(min_length=1)
    questions: list[Question] = Field(min_length=3, max_length=4)
    pattern_guide: PatternGuide | None = None
    steps: list[Step] = Field(min_length=1)

    @field_validator("final_answer")
    @classmethod
    def answer_uses_dfrac(cls, value: str) -> str:
        r"""答案若含 LaTeX 分數，也統一用 \dfrac。"""
        return normalize_math(value) or value

    @model_validator(mode="after")
    def steps_are_complete(self) -> Solution:
        """要求步驟序號連續、每一拍都有 why。"""
        _ensure_steps_numbered_from_one(self.steps)
        _ensure_steps_have_why(self.steps)
        return self


class PracticeSolution(BaseModel):
    """類題的解題流程，看解題過程時才產生。"""

    steps: list[Step] = Field(min_length=1)

    @model_validator(mode="after")
    def steps_are_complete(self) -> PracticeSolution:
        """要求步驟序號連續、每一拍都有 why。"""
        _ensure_steps_numbered_from_one(self.steps)
        _ensure_steps_have_why(self.steps)
        return self


class FigurePoint(BaseModel):
    """題目配圖的一個頂點：單一英文字母與相對座標（x 向右、y 向下）。"""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[A-Za-z]$")
    x: float
    y: float


class FigurePolygon(BaseModel):
    """題目配圖的一個多邊形：依序的頂點 id 與樣式（outline／fill／hatch）。"""

    model_config = ConfigDict(extra="forbid")

    points: list[str] = Field(min_length=3)
    style: Literal["outline", "fill", "hatch"]


class FigureEdgeLabel(BaseModel):
    """題目配圖的邊標籤：標在 from→to 這條邊旁的數字或代數式文字。"""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    from_id: str = Field(alias="from")
    to: str
    text: str = Field(min_length=1, max_length=config.FIGURE_EDGE_LABEL_MAX_CHARS)


class Figure(BaseModel):
    """題目配圖的結構化資料；模型只給這份，不畫 SVG。"""

    model_config = ConfigDict(extra="forbid")

    points: list[FigurePoint] = Field(min_length=2)
    polygons: list[FigurePolygon] = Field(min_length=1)
    edge_labels: list[FigureEdgeLabel] = Field(default_factory=list)

    @model_validator(mode="after")
    def references_are_consistent(self) -> Figure:
        """要求頂點 id 不重複，多邊形與邊標籤引用到的都是既有頂點。"""
        point_ids = [point.id for point in self.points]
        duplicates = sorted({pid for pid in point_ids if point_ids.count(pid) > 1})
        if duplicates:
            raise ValueError(f"頂點 id 重複：{duplicates}")
        known = set(point_ids)
        for index, polygon in enumerate(self.polygons):
            unknown = [pid for pid in polygon.points if pid not in known]
            if unknown:
                raise ValueError(f"第 {index + 1} 個多邊形引用了不存在的頂點：{unknown}")
        for index, label in enumerate(self.edge_labels):
            unknown = [pid for pid in (label.from_id, label.to) if pid not in known]
            if unknown:
                raise ValueError(f"第 {index + 1} 個邊標籤引用了不存在的頂點：{unknown}")
        return self


class PracticeItem(BaseModel):
    """一道類題。"""

    no: int = Field(ge=1)
    problem_text: str = Field(min_length=1)
    tip: str | None = None
    answer: str = Field(min_length=1)
    figure: Figure | None = None
    pattern_id: int | None = None
    pattern_name: str | None = None
    category_name: str | None = None

    @field_validator("answer")
    @classmethod
    def answer_uses_dfrac(cls, value: str) -> str:
        r"""答案若含 LaTeX 分數，也統一用 \dfrac。"""
        return normalize_math(value) or value


class PracticeSet(BaseModel):
    """一批類題。"""

    items: list[PracticeItem] = Field(min_length=1)

    @model_validator(mode="after")
    def items_are_numbered_from_one(self) -> PracticeSet:
        """要求類題序號從 1 開始連續遞增。"""
        expected = list(range(1, len(self.items) + 1))
        if [item.no for item in self.items] != expected:
            raise ValueError(f"類題序號必須是 {expected}，收到 {[i.no for i in self.items]}")
        return self


class ProblemResponse(BaseModel):
    """拍題後回給前端的完整結果。"""

    id: int
    problem_text: str
    final_answer: str
    category_id: int
    category_name: str
    pattern_id: int | None = None
    pattern_name: str
    key_move: str | None = None
    questions: list[Question] = Field(default_factory=list)
    pattern_guide: PatternGuide | None = None
    steps: list[Step]
    figure: Figure | None = None

    @field_validator("final_answer")
    @classmethod
    def answer_uses_dfrac(cls, value: str) -> str:
        r"""答案若含 LaTeX 分數，也統一用 \dfrac。"""
        return normalize_math(value) or value


class CategorySummary(BaseModel):
    """大分類列表的一列。"""

    id: int
    name: str
    pattern_count: int
    problem_count: int


class CategoryCreate(BaseModel):
    """建立空大分類的請求。"""

    name: str = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        """前後空白不算名稱；空白名稱回 422。"""
        name = value.strip()
        if not name:
            raise ValueError("名稱不能空白")
        return name


class PatternSummary(BaseModel):
    """題型平列表的一列，供考前複習選題。"""

    id: int
    category_id: int
    category_name: str
    name: str
    problem_count: int
    practice_set_count: int
    last_generated_at: str | None
    generated_today_count: int
    accepted_count: int = 0
    accepted_set_count: int = 0
    last_accepted_at: str | None = None
    has_guide: bool = False


class ProblemDetail(BaseModel):
    """題庫中的一道題目，含解題流程。"""

    id: int
    problem_text: str
    answer: str
    tip: str | None = None
    key_move: str | None = None
    questions: list[Question] = Field(default_factory=list)
    steps: list[Step]
    figure: Figure | None = None

    @field_validator("answer")
    @classmethod
    def answer_uses_dfrac(cls, value: str) -> str:
        r"""答案若含 LaTeX 分數，也統一用 \dfrac。"""
        return normalize_math(value) or value


class PatternDetail(BaseModel):
    """一個題型與它底下的題目。"""

    id: int
    name: str
    guide: PatternGuide | None = None
    problems: list[ProblemDetail]


class CategoryDetail(BaseModel):
    """一個大分類與它底下的題型。"""

    id: int
    name: str
    patterns: list[PatternDetail]


class SetProblemPatternRequest(BaseModel):
    """改題型的請求：既有題型給 id，或同時給大分類與題型名稱。"""

    pattern_id: int | None = None
    category_name: str | None = Field(default=None, min_length=1)
    pattern_name: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def exactly_one_target(self) -> SetProblemPatternRequest:
        """只接受一種指定方式，避免前端同時送兩種造成語意不明。"""
        if self.pattern_id is not None:
            if self.category_name is not None or self.pattern_name is not None:
                raise ValueError("pattern_id 與名稱必須擇一提供")
            return self
        if self.category_name is None or self.pattern_name is None:
            raise ValueError("要提供 pattern_id，或同時提供 category_name 與 pattern_name")
        return self


class RenamePatternRequest(BaseModel):
    """改題型名稱的請求。"""

    name: str = Field(min_length=1)


class MergeCategoriesRequest(BaseModel):
    """合併兩個大分類的請求。"""

    source_id: int
    target_id: int


class MergePatternsRequest(BaseModel):
    """合併同一個大分類底下兩個題型的請求。"""

    source_id: int
    target_id: int


class RenameCategoryRequest(BaseModel):
    """改大分類名稱的請求。"""

    name: str = Field(min_length=1)


class MovePatternRequest(BaseModel):
    """把題型搬到另一個大分類的請求。"""

    category_id: int


class PracticeRequest(BaseModel):
    """生成類題的請求：給單一 pattern_id 或多個 pattern_ids，至少要有一個題型。"""

    pattern_id: int | None = None
    pattern_ids: list[int] | None = None
    count: int = Field(
        default=config.DEFAULT_PRACTICE_COUNT,
        ge=1,
        le=config.MAX_PRACTICE_COUNT,
    )

    def resolved_pattern_ids(self) -> list[int]:
        """合併 pattern_ids 與 pattern_id，去除重複並保留原本順序。"""
        raw = list(self.pattern_ids or [])
        if self.pattern_id is not None:
            raw.append(self.pattern_id)
        return list(dict.fromkeys(raw))

    @model_validator(mode="after")
    def has_at_least_one_pattern(self) -> PracticeRequest:
        """至少要指定一個題型。"""
        if not self.resolved_pattern_ids():
            raise ValueError("請至少提供 pattern_id 或 pattern_ids")
        return self


class PracticeSetResponse(BaseModel):
    """生成類題的結果；多題型練習組的 pattern_id、pattern_name 與 pattern_guide 為 None。"""

    id: int
    pattern_id: int | None = None
    pattern_name: str | None = None
    category_name: str | None = None
    pattern_guide: PatternGuide | None = None
    pattern_guides: dict[int, PatternGuide] = Field(default_factory=dict)
    items: list[PracticeItem]


class PracticeLogItem(BaseModel):
    """練習紀錄裡的一道類題，含驗收狀態。"""

    item_no: int
    problem_text: str
    tip: str | None = None
    answer: str | None = None
    accepted_at: str | None = None
    redo_count: int = 0
    assisted: bool = False
    pattern_id: int | None = None
    pattern_name: str | None = None
    category_name: str | None = None
    figure: Figure | None = None


class PracticeLogSet(BaseModel):
    """練習紀錄裡的一張歷史練習組。"""

    id: int
    pattern_id: int | None = None
    pattern_name: str | None = None
    category_name: str | None = None
    created_at: str
    pattern_guides: dict[int, PatternGuide] = Field(default_factory=dict)
    items: list[PracticeLogItem]


class PracticeItemAcceptResponse(BaseModel):
    """驗收切換後的最新狀態，以及類題所屬題型的完成組數。"""

    item_no: int
    accepted_at: str | None = None
    pattern_name: str | None = None
    accepted_set_count: int = 0
    completed_new_set: bool = False


class PracticeItemRedoRequest(BaseModel):
    """重寫次數加一或減一（誤點修正）。"""

    delta: Literal[1, -1]


class PracticeItemRedoResponse(BaseModel):
    """重寫次數加減後的最新狀態。"""

    item_no: int
    redo_count: int


class PracticeItemAssistResponse(BaseModel):
    """需要協助切換後的最新狀態。"""

    item_no: int
    assisted: bool


class ReportPattern(BaseModel):
    """報告事實裡的一個題型：只有名稱，不帶題目文字與答案。"""

    pattern_name: str
    category_name: str


class LearnedPattern(ReportPattern):
    """本週有類題被驗收的題型與本週驗收題數。"""

    accepted_count: int


class CategoryCoverage(BaseModel):
    """題型覆蓋：一個大分類的題型總數、曾驗收過的題型數與還沒碰過的題型（整數，不算比率）。"""

    category_name: str
    pattern_count: int
    accepted_pattern_count: int
    untouched_patterns: list[str] = Field(default_factory=list)


class NextStepCandidate(BaseModel):
    """程式挑出的下一步：補一組、拿紙本來驗收，或試試還沒碰的題型。"""

    kind: Literal["practice_more", "accept_on_paper", "try_pattern"]
    pattern_name: str
    category_name: str
    days_since_active: int | None = None


class ReportFacts(BaseModel):
    """報告事實：程式從練習紀錄算出的一週事實，模型只能使用其中的內容。"""

    week_start: str
    week_end: str
    as_of: str
    learned_patterns: list[LearnedPattern] = Field(default_factory=list)
    new_patterns: list[ReportPattern] = Field(default_factory=list)
    new_categories: list[str] = Field(default_factory=list)
    touched_not_accepted: list[ReportPattern] = Field(default_factory=list)
    needs_practice: list[ReportPattern] = Field(default_factory=list)
    coverage: list[CategoryCoverage] = Field(default_factory=list)
    next_step_candidates: list[NextStepCandidate] = Field(default_factory=list)

    def has_activity(self) -> bool:
        """這週有沒有出題或驗收；沒有就不呼叫模型。"""
        return bool(self.learned_patterns or self.touched_not_accepted)

    def names(self) -> set[str]:
        """事實裡出現的所有題型名與大分類名。"""
        refs: list[ReportPattern] = [
            *self.learned_patterns,
            *self.new_patterns,
            *self.touched_not_accepted,
            *self.needs_practice,
        ]
        found = {name for ref in refs for name in (ref.pattern_name, ref.category_name)}
        found.update(self.new_categories)
        for step in self.next_step_candidates:
            found.update((step.pattern_name, step.category_name))
        for item in self.coverage:
            found.add(item.category_name)
            found.update(item.untouched_patterns)
        return found


class ParentReport(BaseModel):
    """家長報告的輸出契約：一段敘述加三段清單。"""

    summary: str = Field(min_length=1)
    learned: list[str] = Field(default_factory=list, max_length=config.MAX_REPORT_LIST_ITEMS)
    practice_more: list[str] = Field(default_factory=list, max_length=config.MAX_REPORT_LIST_ITEMS)
    next_steps: list[str] = Field(default_factory=list, max_length=config.MAX_REPORT_LIST_ITEMS)

    @field_validator("learned", "practice_more", "next_steps")
    @classmethod
    def no_blank_items(cls, value: list[str]) -> list[str]:
        """清單的每一條都要有字。"""
        if any(not item.strip() for item in value):
            raise ValueError("清單裡不能有空白的條目")
        return value


class WeeklyReportRequest(BaseModel):
    """產生某週的家長報告；省略週起點就是本週。"""

    week_start: str | None = None


class WeeklyReportResponse(BaseModel):
    """某週的家長報告：即時事實、存檔敘述與是否過時。"""

    week_start: str
    week_end: str
    has_activity: bool
    facts: ReportFacts
    report: ParentReport | None = None
    created_at: str | None = None
    stale: bool = False


class BundleScope(BaseModel):
    """分享包描述自己裝了什麼；只供人看，不參與合併。"""

    kind: Literal["category", "pattern", "practice_set"]
    name: str = Field(min_length=1)


class BundleProblem(BaseModel):
    """分享包裡的一道題目；沒有照片。"""

    problem_text: str = Field(min_length=1)
    answer: str = Field(min_length=1)
    tip: str | None = None
    thinking: Thinking | None = None
    steps: list[Step] = Field(min_length=0)
    created_at: str | None = None
    figure: Figure | None = None

    @field_validator("answer")
    @classmethod
    def answer_uses_dfrac(cls, value: str) -> str:
        r"""答案若含 LaTeX 分數，也統一用 \dfrac。"""
        return normalize_math(value) or value

    @model_validator(mode="after")
    def steps_are_numbered_from_one(self) -> BundleProblem:
        """要求步驟序號連續。

        不要求每一拍都有 `why`：spec 0003 之前的舊題目沒有這一欄，
        要求的話自己的舊題庫會匯不回去。
        """
        _ensure_steps_numbered_from_one(self.steps)
        return self


class BundlePattern(BaseModel):
    """分享包裡的一個題型，含題型卡與題目。"""

    name: str = Field(min_length=1)
    guide: PatternGuide | None = None
    problems: list[BundleProblem] = Field(min_length=1)


class BundleCategory(BaseModel):
    """分享包裡的一個大分類。"""

    name: str = Field(min_length=1)
    patterns: list[BundlePattern] = Field(min_length=1)


class Bundle(BaseModel):
    """一個分享包的內容。"""

    format: str
    format_version: int
    exported_at: str | None = None
    scope: BundleScope | None = None
    categories: list[BundleCategory] = Field(min_length=1)


class ImportSummary(BaseModel):
    """匯入的結果摘要。"""

    categories_created: int
    patterns_created: int
    patterns_merged: int
    problems_added: int
    problems_skipped: int


class ImportBatch(BaseModel):
    """一筆匯入批次紀錄，附目前還在題庫的題數。"""

    id: int
    filename: str | None = None
    imported_at: str
    categories_created: int
    patterns_created: int
    patterns_merged: int
    problems_added: int
    problems_skipped: int
    remaining: int
    reverted_at: str | None = None


class ImportRevertSummary(BaseModel):
    """批次復原的結果摘要。"""

    problems_deleted: int


class SpeechRequest(BaseModel):
    """朗讀的請求：要念的文字（一拍的觀念說明）。"""

    # 長度上限在端點裡檢查，才能回 400 speech_text_too_long，而不是 pydantic 的 422。
    text: str = Field(min_length=1)


class SpeechAvailable(BaseModel):
    """TTS 服務現在是否可用；前端據此決定畫不畫朗讀按鈕。"""

    available: bool


def parse_thinking(raw: str | None) -> tuple[str | None, list[Question]]:
    """解析資料庫的 thinking_json；壞掉或舊資料就當成沒有。"""
    if not raw:
        return None, []
    try:
        thinking = Thinking.model_validate_json(raw)
    except ValidationError:
        return None, []
    return thinking.key_move, thinking.questions


def parse_pattern_guide(raw: str | None) -> PatternGuide | None:
    """解析資料庫的 guide_json；壞掉或舊資料就當成沒有。"""
    if not raw:
        return None
    try:
        return PatternGuide.model_validate_json(raw)
    except ValidationError:
        return None


def parse_figure(raw: str | None) -> Figure | None:
    """解析資料庫的 figure_json；壞掉或舊資料（NULL）就當成沒有圖。"""
    if not raw:
        return None
    try:
        return Figure.model_validate_json(raw)
    except ValidationError:
        return None
