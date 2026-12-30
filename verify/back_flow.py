# ruff: noqa
"""用 Playwright 驗證平板返回鍵回到首頁（spec 0031）。

搭配 `verify/serve_0009.py`（127.0.0.1:8126、FakeSolver、空題庫）。
"""

import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import ConsoleMessage, Page, sync_playwright

BASE = "http://127.0.0.1:8126/"
MOBILE_WIDTH = 390
MOBILE_HEIGHT = 844
VERIFY_DIR = Path(__file__).resolve().parent
SHOTS = VERIFY_DIR / "spec0031"
SHOTS.mkdir(exist_ok=True)
SAMPLE = VERIFY_DIR / "sample.png"

errors: list[str] = []


def note_console(message: ConsoleMessage) -> None:
    """收集瀏覽器 console 的 error。"""
    if message.type == "error":
        errors.append(message.text)


def wait_for_server() -> None:
    """等暫存伺服器起來。"""
    for _ in range(40):
        try:
            urllib.request.urlopen(BASE + "api/health", timeout=1)
            return
        except OSError:
            time.sleep(0.25)
    raise SystemExit("server did not start")


def panel_hidden(page: Page, name: str) -> None:
    """等面板關閉。"""
    page.wait_for_function(
        f"document.querySelector('#panel-{name}').classList.contains('hidden')",
        timeout=8000,
    )


def assert_home(page: Page) -> None:
    """確認沒有導頁、首頁可見。"""
    assert page.url == BASE, f"left the page: {page.url}"
    assert page.locator("#view-home").is_visible()


def open_panel(page: Page, name: str) -> None:
    """從首頁點開面板。"""
    page.click(f'[data-open="{name}"]')
    page.wait_for_selector(f"#panel-{name}:not(.hidden)")


def history_clean(page: Page) -> None:
    """確認目前這筆歷史沒有殘留的面板 state。"""
    state = page.evaluate("history.state")
    assert state is None, f"panel left a history entry: {state}"


def upload_problem(page: Page) -> None:
    """上傳一題，題庫詳細與複習出題才有資料可開。"""
    open_panel(page, "upload")
    page.evaluate("document.querySelector('#fileInput').value = ''")
    page.set_input_files("#fileInput", str(SAMPLE))
    page.wait_for_selector("#solution:not(.hidden)", timeout=15000)
    page.wait_for_selector("#stepGate:not(.hidden)", timeout=15000)
    page.evaluate("history.back()")
    panel_hidden(page, "upload")
    assert_home(page)


def open_practice_result(page: Page) -> None:
    """選第一個題型出題，停在練習結果階段。"""
    open_panel(page, "practice")
    page.wait_for_selector("#practiceTypes .practice-row", timeout=8000)
    page.locator("#practiceTypes .practice-row").first.click()
    page.click("#btnGenerate")
    page.wait_for_selector(".practice-result-title", timeout=15000)
    assert page.evaluate("document.querySelector('#panel-practice').dataset.stage") == "result"


wait_for_server()

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 960})
    page.on("console", note_console)
    page.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    page.goto(BASE, wait_until="networkidle")

    # 首頁不壓空白歷史項目：一進站目前這筆歷史沒有 state、也不多 push
    home_length, home_state = page.evaluate("[history.length, history.state]")
    assert home_state is None, f"home pushed a state: {home_state}"

    upload_problem(page)
    history_clean(page)

    # 1. 拍題面板：瀏覽器返回鍵回首頁，沒有導頁
    open_panel(page, "upload")
    assert page.evaluate("history.state") == {"panel": "upload"}
    assert page.evaluate("history.length") == home_length + 1
    page.evaluate("window.__sameDoc = 'yes'")
    page.go_back()
    panel_hidden(page, "upload")
    assert_home(page)
    assert page.evaluate("window.__sameDoc") == "yes", "返回鍵造成了導頁"
    history_clean(page)

    # 2. 題庫面板開了大分類詳細：返回鍵直接關閉整個面板
    open_panel(page, "library")
    page.wait_for_selector("#categoryList button", timeout=8000)
    page.locator("#categoryList button").first.click()
    page.wait_for_selector("#categoryDetail section", timeout=8000)
    page.evaluate("history.back()")
    panel_hidden(page, "library")
    assert_home(page)
    history_clean(page)
    page.screenshot(path=str(SHOTS / "01-home-after-back.png"))

    # 3. 複習面板在練習結果階段：返回鍵直接關閉整個面板
    open_practice_result(page)
    page.evaluate("history.back()")
    panel_hidden(page, "practice")
    assert_home(page)
    history_clean(page)

    # 4. 面板內「回上一頁」消耗同一筆歷史；「前進」會重開面板
    open_panel(page, "upload")
    page.click("#panel-upload [data-close]")
    panel_hidden(page, "upload")
    assert_home(page)
    history_clean(page)
    page.evaluate("history.forward()")
    page.wait_for_selector("#panel-upload:not(.hidden)", timeout=8000)
    page.evaluate("history.back()")
    panel_hidden(page, "upload")
    assert_home(page)

    # 5. Escape 也走同一條路，不留下歷史項目
    open_panel(page, "library")
    page.keyboard.press("Escape")
    panel_hidden(page, "library")
    assert_home(page)
    history_clean(page)

    # 5b. 面板開著時重新整理：停在首頁、清掉殘留 state；之後開關面板不會重開舊面板
    open_panel(page, "upload")
    page.reload(wait_until="networkidle")
    assert_home(page)
    history_clean(page)
    open_panel(page, "library")
    page.keyboard.press("Escape")
    panel_hidden(page, "library")
    panel_hidden(page, "upload")
    assert_home(page)
    history_clean(page)

    # 6. 返回關閉面板時停掉相機（不開真的相機，用假的 stream 追蹤 stop）
    open_panel(page, "upload")
    page.evaluate(
        """() => {
          window.__stopped = false;
          state.stream = { getTracks: () => [{ stop: () => { window.__stopped = true; } }] };
        }"""
    )
    page.evaluate("history.back()")
    panel_hidden(page, "upload")
    assert page.evaluate("window.__stopped") is True, "關閉面板沒有停相機"

    # 7. 390 px 寬：沒有橫向溢出
    mobile = browser.new_page(viewport={"width": MOBILE_WIDTH, "height": MOBILE_HEIGHT})
    mobile.on("console", note_console)
    mobile.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    mobile.goto(BASE, wait_until="networkidle")
    open_panel(mobile, "practice")
    mobile.wait_for_selector("#practiceTopics .practice-tab", timeout=8000)
    mobile.evaluate("history.back()")
    panel_hidden(mobile, "practice")
    assert mobile.url == BASE
    assert mobile.locator("#view-home").is_visible()
    width = mobile.evaluate("document.documentElement.scrollWidth")
    assert width <= MOBILE_WIDTH, f"page overflows: {width}"

    browser.close()

if errors:
    sys.stderr.write("\n".join(errors) + "\n")
    sys.exit(1)
