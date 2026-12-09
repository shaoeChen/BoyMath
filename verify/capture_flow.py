"""用 Playwright 驗證拍題流程修正與「不要這題」。"""

import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8127/"
VERIFY_DIR = Path(__file__).resolve().parent
SHOTS = VERIFY_DIR / "spec0007"
SHOTS.mkdir(exist_ok=True)
SAMPLE = VERIFY_DIR / "sample.png"
RUN_IMAGES = VERIFY_DIR.parent / "verify-run-0007" / "images"

errors: list[str] = []
seeing_expected_404 = False


def note_console(message) -> None:
    if message.type != "error":
        return
    if seeing_expected_404 and "404" in message.text:
        return
    errors.append(message.text)


def wait_for_server() -> None:
    for _ in range(40):
        try:
            urllib.request.urlopen(BASE + "api/health", timeout=1)
            return
        except OSError:
            time.sleep(0.25)
    raise SystemExit("server did not start")


def problem_total(page) -> int:
    categories = page.evaluate("fetch('/api/categories').then((r) => r.json())")
    return sum(item["problem_count"] for item in categories)


def upload(page) -> None:
    page.evaluate("document.querySelector('#fileInput').value = ''")
    page.set_input_files("#fileInput", str(SAMPLE))
    page.wait_for_selector("#solution:not(.hidden)", timeout=15000)
    page.wait_for_selector("#stepGate:not(.hidden)", timeout=15000)


def watch_steps(page) -> None:
    page.click("#btnStartSteps")
    for _ in range(10):
        if page.locator("#btnNext").is_disabled():
            break
        page.click("#btnNext")
        page.wait_for_timeout(150)
    page.wait_for_selector("#naming:not(.pointer-events-none)", timeout=8000)


wait_for_server()

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 960})
    page.on("console", note_console)
    page.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    page.goto(BASE, wait_until="networkidle")

    page.click('[data-open="upload"]')
    page.wait_for_selector("#panel-upload:not(.hidden)")

    # 第一題：正常命名存檔
    upload(page)
    assert page.locator("#btnDiscard").is_visible()
    assert page.locator("#btnSave").inner_text() == "存進題庫"
    assert not page.locator("#btnSave").is_disabled()
    watch_steps(page)
    # spec 0014 起命名卡是「主題 select＋題型 input」；FakeSolver 的題目收斂到「其他」
    page.select_option("#categorySelect", label="其他")
    page.fill("#patternInput", "最大公因數")
    page.evaluate("document.querySelector('#panel-upload').scrollTop = 0")
    page.screenshot(path=SHOTS / "01-result-with-discard.png")
    page.click("#btnSave")
    page.wait_for_function(
        "document.querySelector('#btnSave').textContent === '已存入'", timeout=8000
    )
    assert page.locator("#btnDiscard").is_hidden()
    assert problem_total(page) == 1

    # 第二題：存過一題後再拍，存檔按鈕要還原
    upload(page)
    assert page.locator("#btnDiscard").is_visible()
    assert page.locator("#btnSave").inner_text() == "存進題庫"
    assert not page.locator("#btnSave").is_disabled()
    assert "opacity-60" not in (page.get_attribute("#btnSave", "class") or "")
    watch_steps(page)
    page.select_option("#categorySelect", label="其他")
    page.fill("#patternInput", "最小公倍數")
    page.click("#btnSave")
    page.wait_for_function(
        "document.querySelector('#btnSave').textContent === '已存入'", timeout=8000
    )
    assert problem_total(page) == 2

    # 第三題：取消不刪、確定刪掉
    upload(page)
    assert problem_total(page) == 3
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.click("#btnDiscard")
    page.wait_for_timeout(400)
    assert problem_total(page) == 3
    assert page.locator("#solution").is_visible()

    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#btnDiscard")
    page.wait_for_selector("#idle:not(.hidden)", timeout=8000)
    assert problem_total(page) == 2
    assert page.locator("#shot").is_hidden()
    assert page.locator("#camPlaceholder").is_visible()
    assert page.locator("#btnShot").is_disabled()
    assert len(list(RUN_IMAGES.iterdir())) == 2
    page.screenshot(path=SHOTS / "02-after-discard.png")

    # 重新整理後題庫仍是兩題
    page.reload(wait_until="networkidle")
    page.click('[data-open="library"]')
    page.wait_for_function(
        "document.querySelector('#librarySummary').textContent.includes('題')", timeout=8000
    )
    assert "2 題" in page.inner_text("#librarySummary")
    page.keyboard.press("Escape")
    page.wait_for_function(
        "document.querySelector('#panel-library').classList.contains('hidden')", timeout=8000
    )

    # 刪除失敗：題目已被別人刪掉時，按鈕要恢復可按
    page.click('[data-open="upload"]')
    upload(page)
    stale_id = page.evaluate("state.problem.id")
    seeing_expected_404 = True
    page.evaluate(f"fetch('/api/problems/{stale_id}', {{ method: 'DELETE' }})")
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#btnDiscard")
    page.wait_for_function(
        "document.querySelector('#toast').textContent.includes('找不到這道題目')", timeout=8000
    )
    seeing_expected_404 = False
    assert not page.locator("#btnDiscard").is_disabled()
    assert page.locator("#solution").is_visible()

    # 手機 390 px：結果頁的「不要這題」可以操作、不溢出
    mobile = browser.new_page(viewport={"width": 390, "height": 844})
    mobile.on(
        "console",
        lambda message: errors.append("MOBILE " + message.text)
        if message.type == "error"
        else None,
    )
    mobile.on("pageerror", lambda error: errors.append(f"MOBILE PAGEERROR {error}"))
    mobile.goto(BASE, wait_until="networkidle")
    mobile.click('[data-open="upload"]')
    upload(mobile)
    assert mobile.evaluate("document.documentElement.scrollWidth") <= 390
    mobile.screenshot(path=SHOTS / "03-mobile-result.png", full_page=True)
    mobile.once("dialog", lambda dialog: dialog.accept())
    mobile.click("#btnDiscard")
    mobile.wait_for_selector("#idle:not(.hidden)", timeout=8000)
    mobile.screenshot(path=SHOTS / "04-mobile-after-discard.png", full_page=True)

    browser.close()

if errors:
    print("CONSOLE ERRORS:\n" + "\n".join(errors))
    sys.exit(1)
print("capture flow ok:", SHOTS)
