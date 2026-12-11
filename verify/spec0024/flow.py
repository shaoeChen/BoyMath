"""用 Playwright 驗證家長標記與家長報告（spec 0024）。

先起 `verify/serve_0024.py`（FakeSolver、暫存資料庫），再跑這支腳本。
"""

import json
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

BASE = "http://127.0.0.1:8130/"
SHOTS = Path(__file__).resolve().parent
PNG = (Path(__file__).resolve().parent.parent / "sample.png").read_bytes()

errors: list[str] = []


def post(path: str, body: dict | None = None) -> dict:
    data = json.dumps(body or {}).encode()
    request = urllib.request.Request(
        BASE + path.lstrip("/"), data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request) as response:
        return json.loads(response.read())


def upload() -> None:
    boundary = "----boymath"
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"p.png\"\r\n"
        "Content-Type: image/png\r\n\r\n"
    ).encode() + PNG + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        BASE + "api/problems",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    urllib.request.urlopen(request).read()


def open_practice(page: Page) -> None:
    page.goto(BASE, wait_until="networkidle")
    page.click('[data-open="practice"]')
    page.wait_for_selector("#panel-practice:not(.hidden)")


def no_overflow(page: Page, label: str) -> None:
    width = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    if width > 0:
        errors.append(f"{label}: horizontal overflow {width}px")


def check_report_empty_week(page: Page) -> None:
    page.click("#btnParentReport")
    page.wait_for_selector(".parent-report-nav")
    page.locator(".parent-report-nav button", has_text="上一週").click()
    page.wait_for_selector("text=這週沒有練習紀錄")
    assert page.locator(".parent-report-generate").count() == 0, "no-activity week has a button"
    page.locator(".parent-report-nav button", has_text="下一週").click()
    page.wait_for_selector(".parent-report-generate")
    assert page.locator(".parent-report-nav button", has_text="下一週").is_disabled()


def run_desktop(page: Page) -> None:
    open_practice(page)
    page.click("#btnPracticeLog")
    page.locator(".practice-log-set-head").first.click()
    item = page.locator(".practice-log-item").first
    redo = item.locator(".practice-redo")
    undo = item.locator(".practice-redo-undo")
    assist = item.locator(".practice-assist")
    assert undo.is_hidden(), "-1 visible at 0"
    redo.click()
    page.wait_for_function("document.querySelector('.practice-redo').textContent.includes('×1')")
    redo.click()
    page.wait_for_function("document.querySelector('.practice-redo').textContent.includes('×2')")
    undo.click()
    page.wait_for_function("document.querySelector('.practice-redo').textContent.includes('×1')")
    undo.click()
    page.wait_for_function("document.querySelector('.practice-redo').textContent === '再寫一次'")
    assert undo.is_hidden(), "-1 visible after back to 0"
    redo.click()
    redo.click()
    page.wait_for_function("document.querySelector('.practice-redo').textContent.includes('×2')")
    assist.click()
    page.wait_for_function(
        "document.querySelector('.practice-assist').getAttribute('aria-pressed') === 'true'"
    )
    box = assist.bounding_box()
    assert box and box["height"] >= 44, f"assist height {box}"
    item.locator(".practice-accept").click()
    page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / "01-marks-desktop.png"), full_page=False)

    page.reload(wait_until="networkidle")
    open_practice(page)
    page.click("#btnPracticeLog")
    page.locator(".practice-log-set-head").first.click()
    item = page.locator(".practice-log-item").first
    assert "×2" in item.locator(".practice-redo").inner_text(), "redo lost after reload"
    assert item.locator(".practice-assist").get_attribute("aria-pressed") == "true"

    check_report_empty_week(page)
    page.click(".parent-report-generate")
    page.wait_for_selector(".parent-report-summary")
    assert page.locator(".parent-report-heading", has_text="題型覆蓋").count() == 1
    assert page.locator(".parent-report-heading", has_text="需要多一點練習").count() == 1
    text = page.locator("#parentReportBody").inner_text()
    assert "個題型中驗收過" in text, text
    page.locator(".parent-report").scroll_into_view_if_needed()
    page.screenshot(path=str(SHOTS / "02-report-desktop.png"), full_page=False)

    page.locator(".practice-log-item").nth(1).locator(".practice-accept").click()
    page.wait_for_timeout(300)
    page.click("#btnParentReport")
    page.click("#btnParentReport")
    page.wait_for_selector(".parent-report-status-text.is-stale")
    page.locator(".parent-report-generate", has_text="重新產生").click()
    page.wait_for_selector(".parent-report-status-text:not(.is-stale)")
    no_overflow(page, "desktop")


def run_mobile(page: Page) -> None:
    open_practice(page)
    page.click("#btnPracticeLog")
    page.locator(".practice-log-set-head").first.click()
    page.click("#btnParentReport")
    page.wait_for_selector(".parent-report-summary")
    page.locator(".parent-report").scroll_into_view_if_needed()
    page.screenshot(path=str(SHOTS / "03-report-mobile.png"), full_page=False)
    page.locator(".practice-log-item").first.scroll_into_view_if_needed()
    page.screenshot(path=str(SHOTS / "04-marks-mobile.png"), full_page=False)
    no_overflow(page, "mobile")


def main() -> int:
    upload()
    post("/api/practice-sets", {"pattern_ids": [1], "count": 2})
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for size, run in (({"width": 1440, "height": 900}, run_desktop), ({"width": 390, "height": 844}, run_mobile)):
            page = browser.new_page(viewport=size)
            page.on("console", lambda msg: msg.type == "error" and errors.append(msg.text))
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            run(page)
            page.close()
        browser.close()
    print("errors:", errors or "none")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
