"""spec 0014 的瀏覽器驗證：A 面板、手機兩步、命名卡。"""

from __future__ import annotations

import json
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

BASE = "http://127.0.0.1:8011/"
SHOTS = Path(__file__).resolve().parent
SAMPLE = Path(__file__).resolve().parent.parent / "sample.png"

errors: list[str] = []


def note_console(message) -> None:
    if message.type == "error":
        errors.append(message.text)


def note_page_error(error) -> None:
    errors.append(f"pageerror: {error}")


def wait_rows(page: Page, count: int, timeout_ms: int = 10000) -> None:
    deadline = time.time() + timeout_ms / 1000
    while time.time() < deadline:
        if page.locator("#practiceTypes .practice-row").count() == count:
            return
        page.wait_for_timeout(50)
    raise AssertionError(
        f"practice rows: {page.locator('#practiceTypes .practice-row').count()} != {count}"
    )


def open_practice(page: Page) -> None:
    page.goto(BASE, wait_until="networkidle")
    page.click('[data-open="practice"]')
    page.wait_for_selector("#panel-practice:not(.hidden)")
    page.wait_for_selector("#practiceTopics .practice-tab")
    page.wait_for_timeout(400)


def main() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 1000})
        page = context.new_page()
        page.on("console", note_console)
        page.on("pageerror", note_page_error)

        open_practice(page)
        tabs = page.locator("#practiceTopics .practice-tab")
        rows = page.locator("#practiceTypes .practice-row")
        assert tabs.count() == 11, tabs.count()
        assert rows.count() > 0, rows.count()
        assert page.locator("#btnGenerate").is_disabled()
        page.screenshot(path=str(SHOTS / "01-practice-desktop.png"))

        page.locator("#practiceTypes .practice-row").first.click()
        assert page.locator("#btnGenerate").is_enabled()
        page.screenshot(path=str(SHOTS / "02-practice-selected.png"))

        page.click("#btnGenerate")
        page.wait_for_selector(".practice-result-title", timeout=15000)
        page.wait_for_selector(".practice-result-card article")
        assert page.locator(".practice-result-card article").count() == 5
        meta = page.locator('#practiceTypes .practice-row[aria-pressed="true"] .practice-row-meta').inner_text()
        assert "出題" in meta and "今天" in meta, meta
        page.screenshot(path=str(SHOTS / "03-practice-result.png"))

        page.fill("#practiceSearch", "科")
        page.wait_for_timeout(300)
        wait_rows(page, 8)
        page.screenshot(path=str(SHOTS / "04-practice-search.png"))

        page.fill("#practiceSearch", "")
        page.select_option("#practiceSort", "oldest")
        page.wait_for_timeout(300)
        page.screenshot(path=str(SHOTS / "05-practice-oldest.png"))

        page.select_option("#practiceSort", "recent")
        page.locator("#practiceTopics .practice-tab").nth(0).click()
        page.wait_for_timeout(300)
        assert page.locator("#practiceTypes .practice-row").count() == 1
        page.screenshot(path=str(SHOTS / "06-practice-topic.png"))

        mobile = context.new_page()
        mobile.set_viewport_size({"width": 390, "height": 844})
        mobile.on("console", note_console)
        mobile.on("pageerror", note_page_error)
        open_practice(mobile)
        mobile.screenshot(path=str(SHOTS / "07-mobile-pick.png"))
        mobile.locator("#practiceTypes .practice-row").first.click()
        mobile.click("#btnGenerate")
        mobile.wait_for_selector(".practice-result-title", timeout=15000)
        assert mobile.locator("#panel-practice").get_attribute("data-stage") == "result"
        assert mobile.locator("#practiceResult").is_visible()
        assert not mobile.locator("#practiceTypes").is_visible()
        mobile.screenshot(path=str(SHOTS / "08-mobile-result.png"))

        naming = context.new_page()
        naming.set_viewport_size({"width": 1440, "height": 1000})
        naming.on("console", note_console)
        naming.on("pageerror", note_page_error)
        naming.goto(BASE, wait_until="networkidle")
        naming.click('[data-open="upload"]')
        naming.wait_for_selector("#panel-upload:not(.hidden)")
        naming.evaluate(
            "document.querySelector('#naming').classList.remove('opacity-50', 'pointer-events-none')"
        )
        naming.evaluate("loadNamingOptions()")
        naming.wait_for_selector("#categorySelect option", state="attached")
        naming.wait_for_timeout(400)
        naming.select_option("#categorySelect", label="指數律")
        naming.wait_for_selector("#patternChips .naming-chip", timeout=10000)
        chips = naming.locator("#patternChips .naming-chip").count()
        assert chips >= 1, chips
        naming.screenshot(path=str(SHOTS / "09-naming-existing.png"))

        existing = naming.locator("#patternChips .naming-chip").first.inner_text()
        naming.fill("#patternInput", existing)
        naming.wait_for_selector("#namingStatus.is-existing", timeout=5000)
        naming.screenshot(path=str(SHOTS / "10-naming-existing-status.png"))

        naming.fill("#patternInput", "新的測試題型")
        naming.wait_for_selector("#namingStatus.is-new", timeout=5000)
        naming.screenshot(path=str(SHOTS / "11-naming-new.png"))

        naming.click("#btnAddCategory")
        naming.wait_for_selector("#newCategoryRow:not(.hidden)")
        naming.fill("#newCategoryInput", "測試主題（前端）")
        naming.screenshot(path=str(SHOTS / "12-naming-new-category.png"))

        live = context.new_page()
        live.set_viewport_size({"width": 1440, "height": 1000})
        live.on("console", note_console)
        live.on("pageerror", note_page_error)
        live.goto(BASE, wait_until="networkidle")
        live.click('[data-open="upload"]')
        live.wait_for_selector("#panel-upload:not(.hidden)")
        live.set_input_files("#fileInput", str(SAMPLE))
        live.wait_for_selector("#solution:not(.hidden)", timeout=20000)
        live.wait_for_selector("#stepGate:not(.hidden)", timeout=20000)
        live.click("#btnStartSteps")
        for _ in range(10):
            if live.locator("#btnNext").is_disabled():
                break
            live.click("#btnNext")
            live.wait_for_timeout(150)
        live.wait_for_selector("#naming:not(.pointer-events-none)", timeout=10000)
        live.wait_for_timeout(400)
        live.screenshot(path=str(SHOTS / "13-naming-live.png"))
        category = live.input_value("#categorySelect")
        pattern = live.input_value("#patternInput")
        assert category and pattern, (category, pattern)
        assert live.locator("#btnSave").is_enabled()
        live.click("#btnSave")
        live.wait_for_selector("#namingStatus.is-saved", timeout=15000)
        assert "已存入" in live.locator("#namingStatus").inner_text()
        live.screenshot(path=str(SHOTS / "14-naming-saved.png"))

        browser.close()

    errors[:] = [error for error in errors if "favicon" not in error]
    (SHOTS / "report.json").write_text(
        json.dumps({"errors": errors}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if errors:
        raise SystemExit(json.dumps(errors, ensure_ascii=False, indent=2))
    print("OK", json.dumps({"errors": errors}, ensure_ascii=False))


if __name__ == "__main__":
    main()
