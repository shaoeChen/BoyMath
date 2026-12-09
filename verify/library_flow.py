"""用 Playwright 驗證題庫整理：大分類改名、題型搬移、改題型。"""

import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8128/"
VERIFY_DIR = Path(__file__).resolve().parent
SHOTS = VERIFY_DIR / "spec0008"
SHOTS.mkdir(exist_ok=True)
SAMPLE = VERIFY_DIR / "sample.png"

errors: list[str] = []
expect_conflict = False


def note_console(message) -> None:
    if message.type != "error":
        return
    if expect_conflict and "409" in message.text:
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


def upload(page) -> dict:
    page.evaluate("document.querySelector('#fileInput').value = ''")
    page.set_input_files("#fileInput", str(SAMPLE))
    page.wait_for_selector("#solution:not(.hidden)", timeout=15000)
    return page.evaluate("state.problem")


def library_names(page) -> list[str]:
    return page.eval_on_selector_all(
        "#categoryList button h3", "els => els.map((el) => el.textContent)"
    )


def pattern_names(page) -> list[str]:
    return page.eval_on_selector_all(
        "#categoryDetail section h3", "els => els.map((el) => el.textContent)"
    )


def open_category(page, name: str) -> None:
    if page.evaluate("document.querySelector('#panel-library').classList.contains('hidden')"):
        page.click('[data-open="library"]')
    page.wait_for_selector("#categoryList button")
    page.locator("#categoryList button").filter(has_text=name).first.click()
    page.wait_for_selector("#categoryDetail section")


wait_for_server()

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 960})
    page.on("console", note_console)
    page.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    page.goto(BASE, wait_until="networkidle")

    # spec 0014 起 resolve 不認識的名稱一律進「其他」；先建好兩個大分類，
    # FakeSolver 的題目與改題型才收斂得到預期的分類。
    page.evaluate(
        """async () => {
          for (const name of ['因數與倍數', '公因數與公倍數']) {
            await fetch('/api/categories', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ name }),
            });
          }
        }"""
    )

    # 準備兩題；第二題改到另一個大分類，造成兩個大分類各有一個同名題型
    page.click('[data-open="upload"]')
    upload(page)
    second = upload(page)
    page.evaluate(
        f"""async () => {{
          await fetch('/api/problems/{second["id"]}/pattern', {{
            method: 'PATCH',
            headers: {{ 'Content-Type': 'application/json' }},
            body: JSON.stringify({{
              category_name: '公因數與公倍數',
              pattern_name: '最大公因數',
            }}),
          }});
        }}"""
    )
    page.keyboard.press("Escape")
    page.wait_for_function(
        "document.querySelector('#panel-upload').classList.contains('hidden')", timeout=8000
    )

    # 1. 大分類改名
    open_category(page, "因數與倍數")
    page.once("dialog", lambda dialog: dialog.accept("因數"))
    page.locator("#categoryDetail button").filter(has_text="改名").first.click()
    page.wait_for_function(
        "(document.querySelector('#categoryDetail h3')||{}).textContent === '因數'", timeout=8000
    )
    page.wait_for_function(
        "[...document.querySelectorAll('#categoryList button h3')]"
        ".map((el) => el.textContent).sort().join(',') === '公因數與公倍數,因數'",
        timeout=8000,
    )
    assert library_names(page) == ["公因數與公倍數", "因數"]
    page.screenshot(path=SHOTS / "01-category-renamed.png")

    # 2. 改題型：唯一的一題搬到新題型「短除法」
    article = page.locator("#categoryDetail article").first
    article.locator("summary").filter(has_text="改題型").click()
    article.locator("select").select_option("new")
    article.locator('input[placeholder="新題型名稱"]').fill("短除法")
    article.locator("button").filter(has_text="改過去").click()
    page.wait_for_function(
        "document.querySelector('#categoryDetail').textContent.includes('短除法')", timeout=8000
    )
    assert pattern_names(page) == ["短除法"]
    page.screenshot(path=SHOTS / "02-problem-retyped.png")

    # 3. 題型搬移：把「短除法」搬到「公因數與公倍數」；來源大分類空了
    section = page.locator("#categoryDetail section").filter(has_text="短除法")
    move_box = section.locator("details").filter(has_text="搬到其他大分類")
    move_box.locator("summary").click()
    move_box.locator("select").select_option(label="公因數與公倍數")
    page.once("dialog", lambda dialog: dialog.accept())
    move_box.locator("button").filter(has_text="搬過去").click()
    page.wait_for_function(
        "document.querySelector('#categoryDetail').classList.contains('hidden')", timeout=8000
    )
    page.wait_for_function(
        "[...document.querySelectorAll('#categoryList button h3')]"
        ".map((el) => el.textContent).join(',') === '公因數與公倍數'",
        timeout=8000,
    )
    assert library_names(page) == ["公因數與公倍數"]
    open_category(page, "公因數與公倍數")
    assert page.locator("#categoryDetail h3").first.inner_text() == "公因數與公倍數"
    assert sorted(pattern_names(page)) == ["最大公因數", "短除法"]
    page.screenshot(path=SHOTS / "03-pattern-moved.png")

    # 4. 改名撞到既有名稱：409，資料不動
    expect_conflict = True
    page.once("dialog", lambda dialog: dialog.accept("因數"))
    page.locator("#categoryDetail button").filter(has_text="改名").first.click()
    page.wait_for_function(
        "document.querySelector('#toast').textContent.includes('已經有人用了')", timeout=8000
    )
    expect_conflict = False
    assert page.locator("#categoryDetail h3").first.inner_text() == "公因數與公倍數"

    # 5. 手機 390 px：三個入口都在、沒有橫向溢出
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
    mobile.wait_for_selector("#categoryDetail section")
    mobile.locator("#categoryDetail summary").filter(has_text="改題型").first.click()
    assert mobile.evaluate("document.documentElement.scrollWidth") <= 390
    mobile.screenshot(path=SHOTS / "04-mobile.png", full_page=True)

    browser.close()

if errors:
    print("CONSOLE ERRORS:\n" + "\n".join(errors))
    sys.exit(1)
print("library flow ok:", SHOTS)
