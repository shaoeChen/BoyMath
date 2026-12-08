"""合併後驗收：4 個主題、18 個可見題型、A 面板可出題。"""

from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8011/"
SHOTS = Path(__file__).resolve().parent
errors: list[str] = []


def wait_server() -> None:
    for _ in range(80):
        try:
            urllib.request.urlopen(BASE + "api/health", timeout=1)
            return
        except OSError:
            time.sleep(0.25)
    raise SystemExit("server did not start")


def main() -> None:
    wait_server()
    categories = json.load(urllib.request.urlopen(BASE + "api/categories", timeout=5))
    patterns = json.load(urllib.request.urlopen(BASE + "api/patterns", timeout=5))
    assert len(categories) == 4, [row["name"] for row in categories]
    assert len(patterns) == 18, len(patterns)
    assert {row["name"] for row in categories} == {
        "分數四則運算",
        "因數與倍數",
        "指數",
        "科學記號",
    }, [row["name"] for row in categories]

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.goto(BASE, wait_until="networkidle")
        page.click('[data-open="practice"]')
        page.wait_for_selector("#practiceTopics .practice-tab")
        page.wait_for_timeout(400)
        tabs = page.locator("#practiceTopics .practice-tab")
        assert tabs.count() == 4, tabs.count()
        assert page.locator("#practiceTypes .practice-row").count() == 13
        page.screenshot(path=str(SHOTS / "15-practice-merged.png"))
        page.locator("#practiceTypes .practice-row").first.click()
        page.click("#btnGenerate")
        page.wait_for_selector(".practice-result-title", timeout=15000)
        assert page.locator(".practice-result-card article").count() == 5
        page.screenshot(path=str(SHOTS / "16-practice-merged-result.png"))
        browser.close()

    errors[:] = [error for error in errors if "favicon" not in error]
    report = {
        "categories": [row["name"] for row in categories],
        "patterns": len(patterns),
        "errors": errors,
    }
    (SHOTS / "post-merge-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if errors:
        raise SystemExit(json.dumps(errors, ensure_ascii=False, indent=2))
    print("OK", json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
