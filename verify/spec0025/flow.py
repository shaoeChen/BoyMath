# ruff: noqa
"""用 Playwright 驗證幾何配圖（spec 0025）。

先起 `verify/spec0025/serve_0025.py`（FakeSolver、暫存資料庫），再跑這支腳本。
"""

import json
import sys
import urllib.request
from pathlib import Path
from typing import cast

from playwright.sync_api import ConsoleMessage, Page, ViewportSize, sync_playwright

BASE = "http://127.0.0.1:8136/"
SHOTS = Path(__file__).resolve().parent

errors: list[str] = []


def post(path: str, body: dict) -> dict:
    data = json.dumps(body).encode()
    request = urllib.request.Request(
        BASE + path.lstrip("/"), data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request) as response:
            return json.loads(response.read())
    except OSError as exc:
        raise SystemExit(f"request failed: {exc}") from exc


def note_console(message: ConsoleMessage) -> None:
    if message.type == "error":
        errors.append(message.text)


def no_overflow(page: Page, label: str) -> None:
    width = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    if width > 0:
        errors.append(f"{label}: horizontal overflow {width}px")


def open_practice(page: Page) -> None:
    page.goto(BASE, wait_until="networkidle")
    page.click('[data-open="practice"]')
    page.wait_for_selector("#panel-practice:not(.hidden)")


def run_result(page: Page, name: str) -> None:
    open_practice(page)
    page.wait_for_selector("#practiceTypes .practice-row")
    page.locator("#practiceTypes .practice-row").first.click()
    page.select_option("#countSelect", "3")
    page.click("#btnGenerate")
    page.wait_for_selector(".practice-item-figure svg", timeout=15000)
    cards = page.locator("#practiceOut article")
    assert cards.count() == 3, cards.count()
    first = cards.nth(0).locator(".practice-item-figure svg")
    assert first.count() == 1
    assert first.get_attribute("role") == "img"
    assert first.get_attribute("aria-label") == "幾何圖形"
    assert cards.nth(0).locator(".figure-angle-mark").count() >= 4, "L 形直角記號"
    assert cards.nth(0).locator(".figure-vertex-label").count() == 6
    assert cards.nth(0).locator(".figure-edge-label").count() == 4
    edge_texts = cards.nth(0).locator(".figure-edge-label").all_inner_texts()
    assert "x+3" in edge_texts and "3x-5" in edge_texts, edge_texts
    second = cards.nth(1).locator(".practice-item-figure svg")
    assert second.locator(".figure-polygon--hatch").count() == 1
    assert second.locator("pattern").count() == 1
    pattern_id = second.locator("pattern").get_attribute("id") or ""
    assert pattern_id.startswith("figure-hatch-")
    assert cards.nth(2).locator(".practice-item-figure").count() == 0, "純文字題沒有圖"
    page.screenshot(path=str(SHOTS / f"{name}-result.png"), full_page=False)
    no_overflow(page, f"{name} result")

    # 練習紀錄
    page.click("#btnPracticeLog")
    page.wait_for_selector(".practice-log-set-head")
    page.locator(".practice-log-set-head").first.click()
    page.wait_for_selector(".practice-log-item-figure svg")
    log_svg = page.locator(".practice-log-item-figure svg")
    assert log_svg.count() >= 2, log_svg.count()
    ids = page.evaluate(
        "Array.from(document.querySelectorAll('.practice-log-item-figure pattern')).map(p => p.id)"
    )
    assert len(ids) == len(set(ids)), f"pattern id 撞號：{ids}"
    page.locator(".practice-log-item-figure").first.scroll_into_view_if_needed()
    assert page.locator(".practice-log-item-figure svg").first.is_visible()
    page.screenshot(path=str(SHOTS / f"{name}-log.png"), full_page=False)
    no_overflow(page, f"{name} log")

    # 列印考卷：window.print 換成空函式，讓 renderPrintSheet 真的跑一次
    page.evaluate("window.print = () => {}")
    page.locator("#practiceOut .practice-print-btn").first.evaluate("el => el.click()")
    page.wait_for_selector("#printSheet .print-item-figure svg", state="attached")
    page.emulate_media(media="print")
    sheet = page.locator("#printSheet")
    assert sheet.locator(".print-item-figure svg").count() >= 2
    assert sheet.locator(".print-item-figure svg").first.is_visible()
    assert sheet.locator(".print-item").first.evaluate(
        "el => getComputedStyle(el).breakInside"
    ) in ("avoid", "avoid-page")
    page.screenshot(path=str(SHOTS / f"{name}-print.png"), full_page=True)
    page.emulate_media(media="screen")


def main() -> int:
    post("/api/practice-sets", {"pattern_ids": [1], "count": 3})
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for size, name in (
            ({"width": 1440, "height": 900}, "desktop"),
            ({"width": 390, "height": 844}, "mobile"),
        ):
            page = browser.new_page(viewport=cast(ViewportSize, size))
            page.on("console", note_console)
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            run_result(page, name)
            page.close()
        browser.close()
    print("errors:", errors or "none")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
