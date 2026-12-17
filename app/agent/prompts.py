"""送給 Pi 的 prompt。

prompt 本身就是輸出契約的一部分：模型必須只回 JSON，驗證層才接得住。
"""

from __future__ import annotations

from collections.abc import Sequence

from app.schema import PatternGuide

# 模型偶爾混用簡體字，題型名一出現簡體就對不上既有題型（spec 0029）；先在 prompt 要求，
# 回覆再由 app.traditional 兜底轉換。
TRADITIONAL_RULE = (
    "- 所有文字一律用台灣正體中文（繁體字），不要用簡體字，題型名稱與大分類名稱也一樣。"
)


def solve_prompt(known: Sequence[tuple[str, Sequence[str]]]) -> str:
    """拍題的解題 prompt；`known` 是題庫既有的 (大分類名稱, 題型名稱清單)。

    不空時注入既有名稱清單與沿用規則，讓模型優先沿用既有名稱、減少新題型發散；
    空清單時不注入，內容與純拍題 prompt 相同。
    """
    if known:
        lines = [
            f"- {name}：{'、'.join(patterns)}" if patterns else f"- {name}"
            for name, patterns in known
        ]
        known_section = "題庫既有的大分類與題型：\n" + "\n".join(lines) + "\n\n"
        reuse_rule = (
            "- 命名 category_name 與 pattern_name 前，先對照上面的"
            "「題庫既有的大分類與題型」清單：\n"
            "  這題屬於清單裡的大分類時，category_name 照抄該名稱；\n"
            "  這題的解法與清單裡某個題型相符時，pattern_name 必須照抄該題型名稱，\n"
            "  不得改寫成近義的新名稱；真的沒有相符的，才自行取新的題型名稱。\n"
        )
    else:
        known_section = ""
        reuse_rule = ""
    return f"""你是一位補教名師。看照片裡的題目，為一個國中生講解。
你不只給解法，你要把「怎麼想」留下來。

只回傳一個 JSON 物件，不要 markdown 框、不要任何其他文字。格式：
{{
  "problem_text": "照片裡的題目",
  "final_answer": "最後答案",
  "category_name": "課本的大分類（一章）",
  "pattern_name": "這個大分類底下的具體題型",
  "key_move": "這題的破題句（一句話）",
  "pattern_guide": {{
    "recognize": "看到什麼特徵就知道是這個題型（一句話）",
    "moves": ["動詞1", "動詞2", "動詞3"],
    "tool": "用什麼圖表或工具把關係畫出來（一句話）",
    "pitfalls": ["易錯點1", "易錯點2"],
    "check": "怎麼一眼驗算（一句話）"
  }},
  "questions": [
    {{"ask": "先問自己的一個問題", "answer": "一兩句話的答案，含關鍵算式"}}
  ],
  "steps": [
    {{"no": 1, "say": "這一拍的觀念說明", "why": "為什麼要做這一步",
     "math": "這一拍的算式，用 KaTeX；沒有就填 null"}}
  ]
}}

{known_section}規則：
- category_name 是課本或講義的大分類，例如「分數四則運算」「因數與倍數」；
  不是這一題的特定技巧。
- pattern_name 是更具體、可重複使用的題型，例如「部分的部分（兩層分率）」
  「最大公因數」；同一個題型可以跨題目重用。
{reuse_rule}- key_move 用一句話說出這題最關鍵的一步。
- pattern_guide 是 pattern_name 的一般教法，不要提到這一題的具體數字；
  moves 3 到 4 個，每個 2 到 6 個字；pitfalls 2 到 3 個。
- questions 3 到 4 個，每個 ask 都要是一個問題，不是敘述；
  answer 用一兩句話回答，含關鍵算式，不要寫成完整解法；
  最後一個問題要把思路收束到答案。
- steps 2 到 6 拍，no 從 1 開始連續遞增。
- say 用口語講觀念，每拍一句話，讓國中生聽得懂。
- why 用一句話說「為什麼要做這一步」，不要重複 say。
- math 是那一拍的算式，用 KaTeX；沒有算式時填 null。
- math 裡的分數一律用 \\dfrac{{}}{{}}，不要用 \\frac；帶分數寫成整數緊接 \\dfrac，
  例如 3\\dfrac{{15}}{{28}}，讓整數和分數的界線清楚。
- 題目文字與 say 裡的帶分數寫成「3 又 15/28」，不要只寫「3 15/28」。
- questions 的 answer 與 pattern_guide 的欄位用純文字，不要用 LaTeX。
- JSON 字串裡的反斜線照 JSON 規則寫成兩個，例如 "2^2 \\\\times 3"。
- 算式要跟說明對得上，答案要正確。
{TRADITIONAL_RULE}
- JSON 以外一個字都不多寫。"""


def practice_prompt(
    pattern_name: str,
    count: int,
    guide: PatternGuide | None = None,
    examples: Sequence[tuple[str, str]] = (),
) -> str:
    """產生「依題型出類題」的 prompt；有題型卡與原始範例題目時一併注入。"""
    header = (
        f"你是一位國中數學老師。出 {count} 題「{pattern_name}」的類題給國中生練，"
        "難度跟段考差不多，不要跟課本原題重複。"
    )
    example_section = ""
    example_rule = ""
    if examples:
        lines = [f"- 題目：{problem_text}\n  答案：{answer}" for problem_text, answer in examples]
        example_section = (
            f"這個題型的原始範例題目（{len(examples)} 題）：\n" + "\n".join(lines) + "\n\n"
        )
        example_rule = (
            "- 類題必須沿用上面原始範例題目的題型結構、問法與答案形式："
            "範例把部分邊長當成未知數 x、要求「以含 x 的式子表示」時，"
            "類題也必須有未知數 x，答案也要是含 x 的式子，不得退化成純數字計算題；"
            "其他範例的問法與答案形式也照同樣方式沿用。換一組數字，不要照抄範例。\n"
        )
    guide_section = ""
    guide_rule = ""
    if guide is not None:
        moves = "、".join(guide.moves)
        pitfalls = "、".join(guide.pitfalls)
        guide_section = (
            "這個題型的題型卡：\n"
            f"- 看到什麼特徵：{guide.recognize}\n"
            f"- 思考動作：{moves}\n"
            f"- 工具：{guide.tool}\n"
            f"- 易錯點：{pitfalls}\n"
            f"- 驗算：{guide.check}\n\n"
        )
        guide_rule = "- 類題要符合上面題型卡的特徵與解法，讓學生用卡上的思考動作就能解出來。\n"
    return f"""{header}

{example_section}{guide_section}只回傳一個 JSON 物件，不要 markdown 框、不要任何其他文字。格式：
{{
  "items": [
    {{"no": 1, "problem_text": "題目", "tip": "一句提示", "answer": "答案",
     "figure": {{
       "points": [{{"id": "A", "x": 0, "y": 0}}, {{"id": "B", "x": 3, "y": 0}},
                  {{"id": "C", "x": 3, "y": 4}}, {{"id": "D", "x": 0, "y": 4}}],
       "polygons": [{{"points": ["A", "B", "C", "D"], "style": "outline"}}],
       "edge_labels": [{{"from": "A", "to": "B", "text": "3"}},
                        {{"from": "B", "to": "C", "text": "4"}}]
     }}}}
  ]
}}

規則：
{example_rule}{guide_rule}- 正好 {count} 題，no 從 1 開始連續遞增。
- problem_text 要完整、可以自己算，不要出現「如上題」這種依賴前一題的寫法。
- tip 給一句提示就好，不要直接寫出解法。
- answer 簡短，數字或式子都可以。
- 題目需要圖（幾何、圖表）時才輸出 figure；不需要圖的題整欄省略或填 null，文字題照舊。
- figure 欄位限定 points、polygons、edge_labels；座標是相對比例，同一張圖的所有已知數字
  共用同一個比例尺，數字精確度不重要，但座標長度比例要與標籤數字一致。
  points 的 id 是單一英文字母，x 向右、y 向下為正。
- 長方形對邊在圖上的座標長度要相等；標籤是已知數字的邊段，座標長度與數字要成同一比例尺
  （例：標 4 的線段與標 10 的線段，座標長度比應為 4:10）。
- 未知（含 x）的邊或未標的邊可任取合理長度，但不能和其他已知數字矛盾
  （例如已知 AE=4、BC=10 時，AE 的座標長度要符合同一比例尺，不可隨意畫）。
- polygons 每項至少 3 個頂點，style 只能是 outline、fill、hatch。
  外框與要陰影的區域都要涵蓋；陰影區域用 hatch。
- edge_labels[].text 是畫面上的標示字串，必須與題目文字和答案使用的數字／代數式完全一致；
  from／to 必須是 points 裡有的頂點。
- 不要輸出 SVG、HTML、顏色或樣式。
- problem_text 要提到圖上的頂點字母或標示，讓沒有圖時也看得出題目在問什麼，
  但不要重複描述全部圖形。
{TRADITIONAL_RULE}
- JSON 以外一個字都不多寫。"""


def pattern_guide_prompt(category_name: str, pattern_name: str, example_text: str) -> str:
    """產生「重新生成題型卡」的 prompt；範例題目可以留空。"""
    example_line = f"範例題目：{example_text}\n" if example_text else ""
    return f"""你是一位補教名師。請為大分類「{category_name}」底下的題型「{pattern_name}」
寫一張給國中生看的題型卡。
{example_line}
只回傳一個 JSON 物件，不要 markdown 框、不要任何其他文字。格式：
{{
  "recognize": "看到什麼特徵就知道是這個題型（一句話）",
  "moves": ["動詞1", "動詞2", "動詞3"],
  "tool": "用什麼圖表或工具把關係畫出來（一句話）",
  "pitfalls": ["易錯點1", "易錯點2"],
  "check": "怎麼一眼驗算（一句話）"
}}

規則：
- 這是題型的一般教法，不要提到範例的具體數字。
- recognize 一句話：看到什麼特徵就知道是這型。
- moves 3 到 4 個動作，每個 2 到 6 個字。
- tool 一句話：用什麼圖表或工具把關係畫出來。
- pitfalls 2 到 3 個易錯點。
- check 一句話：怎麼一眼驗算。
- 用純文字，不要用 LaTeX。
{TRADITIONAL_RULE}
- JSON 以外一個字都不多寫。"""


def practice_solution_prompt(problem_text: str, answer: str | None) -> str:
    """產生「講解一道類題」的 prompt；有答案就寫進去，讓過程對齊。"""
    answer_line = f"答案：{answer}" if answer else ""
    answer_rule = f"- 最後一拍的結果要等於答案 {answer}。" if answer else ""
    return f"""你是一位國中數學老師。一個國中生算完這道題，答案不對，請把解題過程講給他聽。

題目：{problem_text}
{answer_line}

只回傳一個 JSON 物件，不要 markdown 框、不要任何其他文字。格式：
{{
  "steps": [
    {{"no": 1, "say": "這一拍的觀念說明", "why": "為什麼要做這一步",
     "math": "這一拍的算式，用 KaTeX；沒有就填 null"}}
  ]
}}

規則：
- steps 要有 2 到 4 拍，no 從 1 開始連續遞增。
- say 用口語講觀念，每拍一句話，讓國中生聽得懂。
- why 用一句話說「為什麼要做這一步」，不要重複 say。
- math 用 KaTeX；沒有算式時填 null。
- math 裡的分數一律用 \\dfrac{{}}{{}}，不要用 \\frac；帶分數寫成 3\\dfrac{{15}}{{28}}。
{answer_rule}
- JSON 字串裡的反斜線照 JSON 規則寫成兩個，例如 "2^2 \\\\times 3"。
{TRADITIONAL_RULE}
- JSON 以外一個字都不多寫。"""


def parent_report_prompt(facts_json: str) -> str:
    """產生「家長報告週記」的 prompt；`facts_json` 是程式算好的報告事實。"""
    return f"""你在幫一位家長寫小孩這一週的數學學習週記。讀者是家長，小孩本人也可能會看到。

下面是程式從練習紀錄整理出來的事實（JSON）：
{facts_json}

欄位意思：
- learned_patterns：這週有題目被家長驗收的題型。
- new_patterns：這週第一次驗收的題型，寫成「這週新學會」。
- new_categories：這週第一次練習到的大分類，寫成「第一次碰到」。
- touched_not_accepted：這週出過題、還沒驗收的題型。
- needs_practice：程式判定需要多一點練習的題型。
- coverage：每個大分類「N 個題型中驗收過 M 個」，以及還沒碰過的題型。
- next_step_candidates：程式挑好的下一步；kind 是 practice_more（補一組）、
  accept_on_paper（拿紙本來驗收）、try_pattern（試試這個題型）；
  days_since_active 是距離上次練習的天數。

只回傳一個 JSON 物件，不要 markdown 框、不要任何其他文字。格式：
{{
  "summary": "3 到 5 句的敘述",
  "learned": ["這週學了什麼，一條一個題型"],
  "practice_more": ["哪個題型需要多一點練習"],
  "next_steps": ["具體的下一步"]
}}

規則：
- 只能使用提供的資料；資料裡沒有的事不要寫，也不要推測原因（例如不要寫「可能是不專心」）。
- summary 寫 3 到 5 句，每句以「。」結尾。
- learned 寫學了什麼：用「這週新學會」「第一次碰到」「又練了」描述，並帶出題型覆蓋，
  例如「指數的 5 個題型裡已經驗收過 3 個」。
- practice_more 只寫 needs_practice 裡的題型，用「需要多一點練習」「再熟悉一下」這種中性說法，
  不寫次數；needs_practice 是空的就回空清單，不要硬湊。
- next_steps 只寫 next_step_candidates 裡的項目，每條都要指名題型與動作（補一組、拿紙本來驗收、
  試試某題型），天數寫成家長看得懂的話，例如「兩天沒碰」；條數不能比 next_step_candidates 多。
- 不要用分數、成績、百分比、正確率、錯誤率、排名或名次描述表現；不要比較，
  不要跟別人或同學比；不要指責，不要用「粗心」「偷懶」「不認真」這種字。
- 口吻溫和、具體、不誇大。
- 題型名稱與大分類名稱照資料原樣寫，要框起來時用「」，「」裡只放資料裡有的名稱。
{TRADITIONAL_RULE}
- JSON 以外一個字都不多寫。"""


def retry_message(message: str, error: str) -> str:
    """把驗證錯誤接在原本的 prompt 後面，讓模型知道哪裡要改。"""
    return (
        f"{message}\n\n上一次的回覆不能用：{error}\n請重新輸出完整的 JSON，這次務必符合上面的格式。"
    )
