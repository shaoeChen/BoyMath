"""用 Playwright 驗證題目卡的刪除流程。"""

import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8125/"
VERIFY_DIR = Path(__file__).resolve().parent
SHOTS = VERIFY_DIR / "spec0006"
SHOTS.mkdir(exist_ok=True)
SAMPLE = VERIFY_DIR / "sample.png"

errors: list[str] = []


def wait_for_server() -> None:
    for _ in range(40):
        try:
            urllib.request.urlopen(BASE + "api/health", timeout=1)
            return
        except OSError:
            time.sleep(0.25)
    raise SystemExit("server did not start")


def upload(page) -> None:
    page.click('[data-open="upload"]')
    page.evaluate("document.querySelector('#fileInput').value = ''")
    page.set_input_files("#fileInput", str(SAMPLE))
    page.wait_for_selector("#stepGate:not(.hidden)", timeout=15000)
    page.click("#btnStartSteps")
    for _ in range(10):
        if page.locator("#btnNext").is_disabled():
            break
        page.click("#btnNext")
        page.wait_for_timeout(250)
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)


wait_for_server()

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 960})
    page.on(
        "console",
        lambda message: errors.append(message.text) if message.type == "error" else None,
    )
    page.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    page.goto(BASE, wait_until="networkidle")

    upload(page)
    upload(page)

    page.click('[data-open="library"]')
    page.wait_for_selector("#categoryList button")
    page.locator("#categoryList button").first.click()
    page.wait_for_selector("#categoryDetail article")
    assert page.locator("#categoryDetail article").count() == 2
    page.screenshot(path=SHOTS / "01-detail-two-problems.png")

    delete = page.locator('#categoryDetail article button:has-text("刪除")').first
    page.once("dialog", lambda dialog: dialog.dismiss())
    delete.click()
    page.wait_for_timeout(400)
    assert page.locator("#categoryDetail article").count() == 2

    page.once("dialog", lambda dialog: dialog.accept())
    delete.click()
    page.wait_for_function(
        "document.querySelectorAll('#categoryDetail article').length === 1", timeout=8000
    )
    page.screenshot(path=SHOTS / "02-after-one-delete.png")

    mobile = browser.new_page(viewport={"width": 390, "height": 844})
    mobile.on(
        "console",
        lambda message: errors.append("MOBILE " + message.text)
        if message.type == "error"
        else None,
    )
    mobile.on("pageerror", lambda error: errors.append(f"MOBILE PAGEERROR {error}"))
    mobile.goto(BASE, wait_until="networkidle")
    mobile.click('[data-open="library"]')
    mobile.wait_for_selector("#categoryList button")
    mobile.locator("#categoryList button").first.click()
    mobile.wait_for_selector("#categoryDetail article")
    assert mobile.locator("#categoryDetail article").count() == 1
    assert mobile.evaluate("document.documentElement.scrollWidth") <= 390
    mobile.screenshot(path=SHOTS / "03-mobile-detail.png", full_page=True)

    mobile.once("dialog", lambda dialog: dialog.accept())
    mobile.locator('#categoryDetail article button:has-text("刪除")').first.click()
    mobile.wait_for_function(
        "document.querySelector('#categoryDetail').classList.contains('hidden')", timeout=8000
    )
    mobile.wait_for_function(
        "document.querySelector('#librarySummary').textContent.includes('還沒有任何題目')",
        timeout=8000,
    )
    mobile.screenshot(path=SHOTS / "04-empty-library.png", full_page=True)

    browser.close()

if errors:
    print("CONSOLE ERRORS:\n" + "\n".join(errors))
    sys.exit(1)
print("delete flow ok:", SHOTS)
