"""用 Playwright 驗證次方記法（`^`）的排版結果。

搭配 `verify/serve_0017.py`（暫存伺服器、空題庫）：
資料直接餵給前端的 render 函式，不呼叫 agent。
"""

import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8129/"
VERIFY_DIR = Path(__file__).resolve().parent
SHOT = VERIFY_DIR / "14-math-text.png"

errors: list[str] = []

PRACTICE = {
    "pattern_name": "同底數冪化簡",
    "items": [
        {"no": 1, "problem_text": "化簡：x^7 × x^4 ÷ x^5", "tip": "指數怎麼變？", "answer": "x^6"},
        {"no": 2, "problem_text": "化簡：(y^3)^5 × y^2", "tip": "先乘冪再相加。", "answer": "y^17"},
        {
            "no": 3,
            "problem_text": "化簡並求值：(-3)^5 × (-3)^4 ÷ (-3)^6",
            "tip": "負數的奇偶次方。",
            "answer": "-27",
        },
        {
            "no": 4,
            "problem_text": "已知一光年約 9.46×10^15 公尺",
            "tip": "科學記號。",
            "answer": "9.46×10^15",
        },
    ],
}

PROBLEM = {
    "problem_text": "計算 2^555 ÷ 2^222 的值",
    "answer": "2^{333}",
    "key_move": "同底數相除，指數相減：555-222=333，所以是 2^333。",
    "questions": [
        {"ask": "2^555 的底數是多少？", "answer": "2。"},
        {"ask": "10^(n+1) ÷ 10^n 等於多少？", "answer": "10^1。"},
    ],
    "steps": [
        {
            "no": 1,
            "say": "先把指數相減。",
            "why": "同底數相除指數相減。",
            "math": "2^{555} \\div 2^{222}",
        },
        {"no": 2, "say": "算出結果。", "why": "指數相減就是次方相除。", "math": "2^{333}"},
        {"no": 3, "say": "大到算不完。", "why": "指數律只化簡不展開。", "math": "2^100"},
    ],
}

CASES = {
    "單一次方": ("x^7", ["7"]),
    "括號外再乘方": ("(y^3)^5", ["3", "5"]),
    "多位數指數": ("y^17", ["17"]),
    "大括號指數": ("10^{15}", ["15"]),
    "負指數": ("10^-3", ["-3"]),
    "括號指數": ("2^(n+1)", ["n+1"]),
    "單字母指數": ("a^n", ["n"]),
    "空白跳脫": ("a ^ b", []),
}


def wait_for_server() -> None:
    for _ in range(40):
        try:
            urllib.request.urlopen(BASE + "api/health", timeout=1)
            return
        except OSError:
            time.sleep(0.25)
    raise SystemExit("server did not start")


def fail(message: str) -> None:
    print(f"FAIL {message}")
    sys.exit(1)


def note_console(message) -> None:
    if message.type == "error":
        errors.append(message.text)


def check_cases(page) -> None:
    result = page.evaluate(
        """(cases) => Object.entries(cases).map(([name, [text]]) => {
            const node = document.createElement('div');
            renderMath(text, node);
            return {
                name,
                sups: [...node.querySelectorAll('sup')].map((n) => n.textContent),
                caret: node.innerText.includes('^'),
            };
        })""",
        {name: [text] for name, (text, _) in CASES.items()},
    )
    for row in result:
        want = CASES[row["name"]][1]
        if row["sups"] != want:
            fail(f"{row['name']}：上標 {row['sups']}，預期 {want}")
        if want and row["caret"]:
            fail(f"{row['name']}：畫面還留著 ^")
    print(f"ok {len(result)} 種記法")


def check_katex_exponents(page) -> None:
    """驗證 renderKatexMath 會把未加大括號的多位數指數補成大括號，整個排在上標。"""
    result = page.evaluate(
        """(texts) => texts.map((tex) => {
            const node = document.createElement('div');
            renderKatexMath(tex, node);
            const annotation = node.querySelector('.katex-mathml annotation');
            const msup = node.querySelector('msup');
            return {
                tex,
                annotation: annotation ? annotation.textContent : '',
                exponent: msup && msup.children.length > 1 ? msup.children[1].textContent : '',
            };
        })""",
        ["2^100", "2^{100}", "10^15", "10^-15", "2^2 \\times 3"],
    )
    expected = {"2^100": "2^{100}", "2^{100}": "2^{100}", "10^15": "10^{15}", "10^-15": "10^{-15}"}
    for row in result:
        want = expected.get(row["tex"])
        if want is not None and row["annotation"] != want:
            fail(f"renderKatexMath({row['tex']})：註解 {row['annotation']}，預期 {want}")
    big = next(row for row in result if row["tex"] == "2^100")
    if big["exponent"] != "100":
        fail(f"renderKatexMath(2^100)：上標 {big['exponent']!r}，預期 '100'")
    neg = next(row for row in result if row["tex"] == "10^-15")
    if neg["exponent"] != "−15":
        fail(f"renderKatexMath(10^-15)：上標 {neg['exponent']!r}，預期 '−15'")
    print(f"ok renderKatexMath：{len(result)} 種算式，多位數指數整個在上標")


def check_screens(page) -> None:
    """驗證題目、答案、解題步驟的畫面：上標、KaTeX 算式與 2^100 的大括號。"""
    page.evaluate(
        """([practice, problem]) => {
            const box = document.createElement('div');
            box.id = 'probe';
            box.style.cssText = 'padding:16px;max-width:760px;margin:0 auto;background:#fff';
            document.body.prepend(box);
            practice.items.forEach((item) => renderPracticeItem(box, practice, item));
            box.appendChild(renderProblemCard(problem));
            box.querySelectorAll('button').forEach((b) => {
                if (b.textContent === '看答案') b.click();
            });
            box.querySelectorAll('details').forEach((d) => { d.open = true; });
        }""",
        [PRACTICE, PROBLEM],
    )
    page.wait_for_timeout(400)
    page.locator("#probe").screenshot(path=str(SHOT))
    info = page.evaluate(
        """() => {
            const box = document.querySelector('#probe');
            return {
                carets: [...box.querySelectorAll('*')]
                    .filter((n) => n.children.length === 0 && !n.closest('.katex'))
                    .filter((n) => n.textContent.includes('^')),
                sups: [...box.querySelectorAll('sup')].map((n) => n.textContent),
                katex: box.querySelectorAll('.katex').length,
                annotations: Array.from(
                    box.querySelectorAll('.katex-mathml annotation'),
                    (n) => n.textContent,
                ),
                expected_katex: 3,
            };
        }"""
    )
    if info["carets"]:
        fail(f"畫面還有 ^：{[n.textContent for n in info['carets']]}")
    if "17" not in info["sups"] or "555" not in info["sups"]:
        fail(f"缺少預期的上標：{info['sups']}")
    if info["katex"] != info["expected_katex"]:
        fail(f"KaTeX 算式數量 {info['katex']}，預期 {info['expected_katex']}")
    if "2^{100}" not in info["annotations"]:
        fail(f"步驟 math 的 2^100 沒有補成大括號：{info['annotations']}")
    print(f"ok 畫面：{len(info['sups'])} 個上標、{info['katex']} 個 KaTeX 算式")


def main() -> None:
    wait_for_server()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 900, "height": 1400}, device_scale_factor=2)
        page.on("console", note_console)
        page.goto(BASE, wait_until="networkidle")
        page.wait_for_timeout(600)
        check_cases(page)
        check_katex_exponents(page)
        check_screens(page)
        browser.close()
    if errors:
        fail(f"console error：{errors[:3]}")
    print(f"截圖 {SHOT.relative_to(VERIFY_DIR.parent)}")


if __name__ == "__main__":
    main()
