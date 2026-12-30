# ruff: noqa
"""用 Playwright 驗證三個面板的「回最上面」與 sticky 標題列。"""

import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8126/"
VERIFY_DIR = Path(__file__).resolve().parent
SHOTS_0009 = VERIFY_DIR / "spec0009"
SHOTS_0010 = VERIFY_DIR / "spec0010"
SHOTS_0009.mkdir(exist_ok=True)
SHOTS_0010.mkdir(exist_ok=True)
SAMPLE = VERIFY_DIR / "sample.png"

errors: list[str] = []


def note_console(message) -> None:
    if message.type == "error":
        errors.append(message.text)


def wait_for_server() -> None:
    for _ in range(40):
        try:
            urllib.request.urlopen(BASE + "api/health", timeout=1)
            return
        except OSError:
            time.sleep(0.25)
    raise SystemExit("server did not start")


def upload(page) -> None:
    page.evaluate("document.querySelector('#fileInput').value = ''")
    page.set_input_files("#fileInput", str(SAMPLE))
    page.wait_for_selector("#solution:not(.hidden)", timeout=15000)
    page.wait_for_selector("#stepGate:not(.hidden)", timeout=15000)


def reveal_all_steps(page) -> None:
    page.click("#btnStartSteps")
    for _ in range(10):
        if page.locator("#btnNext").is_disabled():
            break
        page.click("#btnNext")
        page.wait_for_timeout(120)
    page.wait_for_selector("#naming:not(.pointer-events-none)", timeout=8000)


def scroll_to_bottom(page, panel: str, button: str) -> None:
    page.evaluate(
        f"document.querySelector('{panel}').scrollTop = "
        f"document.querySelector('{panel}').scrollHeight"
    )
    page.wait_for_function(
        f"document.querySelector('{panel}').scrollTop > 240", timeout=5000
    )
    page.wait_for_selector(f"{button}:not(.hidden)", timeout=5000)


def assert_no_horizontal_overflow(page) -> None:
    width = page.evaluate("document.documentElement.scrollWidth")
    assert width <= page.viewport_size["width"], f"page overflows: {width}"


def hide_toast(page) -> None:
    # FakeSolver 沒有金鑰時，健康檢查的 toast 會留在底部；截圖前先收起來。
    page.evaluate("document.querySelector('#toast').classList.add('hidden')")


def close_panel(page, panel: str) -> None:
    page.click(f"{panel} [data-close]")
    page.wait_for_function(
        f"document.querySelector('{panel}').classList.contains('hidden')", timeout=8000
    )
    assert page.locator("#view-home").is_visible()


def back_to_top(page, panel: str, button: str) -> None:
    page.click(button)
    page.wait_for_function(
        f"document.querySelector('{panel}').scrollTop === 0", timeout=5000
    )
    page.wait_for_selector(button, state="hidden", timeout=5000)


wait_for_server()

with sync_playwright() as p:
    browser = p.chromium.launch()

    # 手機 390 px：拍題面板（spec 0009）
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.on("console", note_console)
    page.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    page.goto(BASE, wait_until="networkidle")
    page.click('[data-open="upload"]')
    page.wait_for_selector("#panel-upload:not(.hidden)")

    upload(page)
    assert page.locator("#btnTop").is_hidden(), "top button shows at the top"
    assert page.locator("#panel-upload [data-close]").is_visible()
    assert page.evaluate("document.querySelector('#panel-upload').scrollTop") == 0

    reveal_all_steps(page)
    scroll_to_bottom(page, "#panel-upload", "#btnTop")
    display = page.eval_on_selector("#btnTop", "node => getComputedStyle(node).display")
    assert display != "none", f"top button display is {display}"
    assert "回最上面" in page.inner_text("#btnTop")
    assert page.locator("#panel-upload [data-close]").is_visible(), (
        "back button should stay visible while scrolled"
    )
    assert_no_horizontal_overflow(page)
    hide_toast(page)
    page.screenshot(path=SHOTS_0009 / "01-mobile-button.png")

    # 捲到下方時，sticky 列的「回上一頁」可以直接回首頁
    close_panel(page, "#panel-upload")

    # 重新開啟會保留捲動位置；按鈕要跟著出現
    page.click('[data-open="upload"]')
    page.wait_for_selector("#panel-upload:not(.hidden)")
    page.wait_for_selector("#btnTop:not(.hidden)", timeout=5000)

    back_to_top(page, "#panel-upload", "#btnTop")
    assert page.locator("#panel-upload [data-close]").is_visible()
    assert_no_horizontal_overflow(page)
    page.screenshot(path=SHOTS_0009 / "02-mobile-back-at-top.png")
    close_panel(page, "#panel-upload")

    # 手機 390 px：題庫面板（spec 0010）
    page.click('[data-open="library"]')
    page.wait_for_selector("#panel-library:not(.hidden)")
    page.wait_for_selector("#categoryList button", timeout=8000)
    assert page.locator("#btnTopLibrary").is_hidden()
    page.click("#categoryList button")
    page.wait_for_selector("#categoryDetail article", timeout=8000)
    scroll_to_bottom(page, "#panel-library", "#btnTopLibrary")
    assert page.locator("#panel-library [data-close]").is_visible(), (
        "library back button should stay visible while scrolled"
    )
    hide_toast(page)
    page.screenshot(path=SHOTS_0010 / "01-library-button.png")
    back_to_top(page, "#panel-library", "#btnTopLibrary")
    assert_no_horizontal_overflow(page)
    close_panel(page, "#panel-library")

    # 手機 390 px：考前衝面板（spec 0010）
    page.click('[data-open="practice"]')
    page.wait_for_selector("#panel-practice:not(.hidden)")
    page.wait_for_selector("#practiceTypes button", timeout=8000)
    assert page.locator("#btnTopPractice").is_hidden()
    page.click("#practiceTypes button")
    page.click("#btnGenerate")
    page.wait_for_selector("#practiceOut article", timeout=15000)
    scroll_to_bottom(page, "#panel-practice", "#btnTopPractice")
    assert page.locator("#panel-practice [data-close]").is_visible(), (
        "practice back button should stay visible while scrolled"
    )
    hide_toast(page)
    page.screenshot(path=SHOTS_0010 / "02-practice-button.png")
    back_to_top(page, "#panel-practice", "#btnTopPractice")
    assert_no_horizontal_overflow(page)
    close_panel(page, "#panel-practice")

    # 桌機 1440 px：拍題面板（內容較短時仍不該在頂端出現）
    desktop = browser.new_page(viewport={"width": 1440, "height": 760})
    desktop.on("console", note_console)
    desktop.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    desktop.goto(BASE, wait_until="networkidle")
    desktop.click('[data-open="upload"]')
    desktop.wait_for_selector("#panel-upload:not(.hidden)")
    upload(desktop)
    assert desktop.locator("#btnTop").is_hidden()
    reveal_all_steps(desktop)
    scroll_to_bottom(desktop, "#panel-upload", "#btnTop")
    hide_toast(desktop)
    desktop.screenshot(path=SHOTS_0009 / "03-desktop-button.png")
    back_to_top(desktop, "#panel-upload", "#btnTop")
    assert_no_horizontal_overflow(desktop)

    browser.close()

if errors:
    print("CONSOLE ERRORS:\n" + "\n".join(errors))
    sys.exit(1)
print("back to top flow ok:", SHOTS_0009, SHOTS_0010)
