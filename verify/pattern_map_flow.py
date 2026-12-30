# ruff: noqa
"""用 Playwright 驗證題型地圖與驗收當下的星星慶祝（spec 0034）。

需要先跑 `python verify/serve_0034.py`（FakeSolver，127.0.0.1:8137）；每次重跑前重啟伺服器以重設資料。
"""

import json
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8137/"
SHOTS = Path(__file__).resolve().parent / "spec0034"
SHOTS.mkdir(exist_ok=True)
errors: list[str] = []


def watch(page):
    page.set_default_timeout(8000)
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"PAGEERROR {e}"))
    return page


def wait_for_server() -> None:
    for _ in range(40):
        try:
            with urllib.request.urlopen(BASE + "api/patterns", timeout=1) as response:
                assert "accepted_set_count" in json.load(response)[0], "連到舊伺服器"
                return
        except OSError:
            time.sleep(0.25)
    raise SystemExit(f"server did not start: {BASE}")


def open_map(page) -> None:
    page.click('[data-open="library"]')
    page.click("#btnPatternMap")
    page.wait_for_function(
        "() => document.querySelector('#patternMapSummary').textContent !== '載入中…'"
    )


def card(page, name):
    return page.locator(".pattern-map-card", has_text=name)


def filled(page, name) -> int:
    return card(page, name).locator(".star-icon.is-filled").count()


def open_log(page) -> None:
    page.click('[data-open="practice"]')
    page.click("#btnPracticeLog")
    page.wait_for_selector(".practice-log-set")


def expand(page, index):
    entry = page.locator(".practice-log-set").nth(index)
    entry.locator(".practice-log-set-head").click()
    return entry.locator(".practice-accept")


def press(page, button) -> None:
    before = button.inner_text()
    button.click()
    handle = button.element_handle()
    page.wait_for_function(
        "([b, old]) => b.textContent !== old && !b.disabled", arg=[handle, before]
    )
    page.wait_for_timeout(50)


wait_for_server()
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = watch(browser.new_page(viewport={"width": 1440, "height": 900}))
    page.goto(BASE, wait_until="load")
    party = page.locator("#starCelebration")

    # 0. 首頁卡片：星星總數（0＋1＋2＋3），點了直接到地圖，回題庫仍是列表
    page.wait_for_function("document.querySelector('#stat-stars').textContent === '6'")
    page.screenshot(path=SHOTS / "00-home.png", full_page=True)
    page.click("#btnHomePatternMap")
    page.wait_for_selector(".pattern-map-card")
    assert not page.locator("#libraryHome").is_visible()
    page.click("#btnBackFromMap")
    page.wait_for_selector("#categoryList button")
    page.go_back()
    page.wait_for_selector("#panel-library", state="hidden")

    # 1. 地圖：舊驗收紀錄直接反映，0／2／3／7 組的星等，題目刪光仍保留
    open_map(page)
    assert [filled(page, n) for n in ("負指數", "斜三角形", "題目刪光的題型", "同底數相乘")] == [0, 1, 2, 3]
    assert card(page, "沒題目也沒驗收").count() == 0
    assert "組" not in card(page, "負指數").inner_text()
    assert page.locator("#patternMapSummary").inner_text() == (
        "你已經完成 12 組練習，拿到星星的題型有 3 個。"
    )
    whole = page.locator("#patternMap").inner_text()
    assert not any(word in whole for word in ("%", "還差", "排名")), whole
    assert page.locator("#patternMapList button, #patternMapList a").count() == 0
    page.screenshot(path=SHOTS / "01-pattern-map.png")

    # 2. 回題庫；返回鍵從地圖直接回首頁，再開題庫會是列表
    page.click("#btnBackFromMap")
    page.wait_for_selector("#libraryHome:not(.hidden)")
    page.click("#btnPatternMap")
    page.go_back()
    page.wait_for_selector("#panel-library", state="hidden")
    page.click('[data-open="library"]')
    assert page.locator("#libraryHome").is_visible() and not page.locator("#patternMap").is_visible()
    page.go_back()
    page.wait_for_selector("#panel-library", state="hidden")

    # 開頁時「沒有設定模型連線」的提示會留 4 秒，等它消失才能判斷驗收有沒有多跳提示
    page.wait_for_selector("#toast", state="hidden")

    # 3. 第 1 組：慶祝；Escape 只關慶祝，焦點回到驗收按鈕
    open_log(page)
    first = expand(page, 0)
    press(page, first.nth(0))
    assert party.is_visible()
    assert "拿到第 1 顆星！" in party.inner_text() and "負指數" in party.inner_text()
    assert party.locator(".is-filled").count() == 1
    assert page.locator("#starStatus").text_content() == "負指數，拿到第 1 顆星！"
    page.keyboard.press("Escape")
    assert not party.is_visible() and page.locator("#panel-practice").is_visible()
    assert first.nth(0).evaluate("b => b === document.activeElement")

    # 4. 同組第二題與取消到剩一題：沒有任何新提示
    toast = page.locator("#toast")
    press(page, first.nth(1))
    press(page, first.nth(1))
    assert not party.is_visible() and not toast.is_visible(), toast.text_content()

    # 5. 全部取消後重新驗收：會再慶祝一次，並在時間到後自動關閉
    press(page, first.nth(0))
    assert not party.is_visible() and not toast.is_visible(), toast.text_content()
    press(page, first.nth(0))
    assert party.is_visible()
    page.wait_for_selector("#starCelebration", state="hidden", timeout=5000)

    # 6. 第 2 到 7 組：3、6 慶祝，其餘只有 toast
    for index, count in enumerate(range(2, 8), start=1):
        press(page, expand(page, index).nth(0))
        if count in (3, 6):
            assert party.is_visible(), count
            assert f"拿到第 {2 if count == 3 else 3} 顆星！" in party.inner_text()
            if count == 3:
                page.wait_for_timeout(1200)
                page.screenshot(path=SHOTS / "02-celebration.png")
            party.click()
            assert not party.is_visible()
        else:
            assert not party.is_visible(), count
            assert toast.inner_text() == f"「負指數」完成第 {count} 組！"
    page.go_back()
    page.wait_for_selector("#panel-practice", state="hidden")
    # 驗收後回首頁，不必重新整理就看到新的星星數
    page.wait_for_function("document.querySelector('#stat-stars').textContent === '9'")
    open_map(page)
    assert filled(page, "負指數") == 3 and "完成 7 組" in card(page, "負指數").inner_text()
    page.go_back()
    page.wait_for_selector("#panel-library", state="hidden")

    # 7. 慶祝中按返回鍵：面板關閉，慶祝不會留在首頁
    open_log(page)
    last = expand(page, 6).nth(0)
    other = expand(page, 5).nth(0)
    press(page, last)
    press(page, other)
    assert not party.is_visible()
    press(page, other)
    assert party.is_visible()
    page.go_back()
    page.wait_for_selector("#panel-practice", state="hidden")
    assert not party.is_visible()

    # 8. 390 px 與減少動態效果
    mobile = watch(browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce"))
    mobile.goto(BASE, wait_until="load")
    mobile.screenshot(path=SHOTS / "06-mobile-home.png", full_page=True)
    assert not mobile.evaluate("document.documentElement.scrollWidth > window.innerWidth")
    open_map(mobile)
    assert not mobile.evaluate("document.documentElement.scrollWidth > window.innerWidth")
    panel_overflow = "(() => { const p = document.querySelector('#panel-library'); return p.scrollWidth > p.clientWidth; })()"
    assert not mobile.evaluate(panel_overflow)
    mobile.screenshot(path=SHOTS / "03-mobile-map.png")
    mobile.click("#btnBackFromMap")
    assert not mobile.evaluate(panel_overflow)
    mobile.screenshot(path=SHOTS / "04-mobile-library.png")
    mobile.evaluate("openStarCelebration('長方形內的斜三角形（割補法）', 2, null)")
    assert not mobile.locator(".star-confetti").first.is_visible()
    assert mobile.locator(".is-new").evaluate("s => getComputedStyle(s).animationName") == "none"
    mobile.screenshot(path=SHOTS / "05-mobile-celebration.png")

    # 9. 空狀態、還沒驗收、載入失敗（攔截回應，不動資料）
    assert not errors, errors
    states = watch(browser.new_page())
    row = {"id": 1, "category_id": 1, "category_name": "指數", "name": "負指數",
           "problem_count": 1, "accepted_set_count": 0}
    for status, body, expected in (
        (200, [], "還沒有題型。先拍一題進來吧。"),
        (200, [row], "驗收第一組練習，就會拿到第一顆星。"),
        (500, {}, "發生錯誤（http_500）"),
    ):
        states.route(
            "**/api/patterns?include_empty=true",
            lambda route, *, s=status, b=body: route.fulfill(status=s, json=b),
        )
        states.goto(BASE, wait_until="load")
        open_map(states)
        assert states.locator("#patternMapSummary").inner_text() == expected
        states.unroute("**/api/patterns?include_empty=true")
    unexpected = [e for e in errors if "500" not in e]
    assert not unexpected, unexpected
    browser.close()

print("題型地圖與星星慶祝驗證全部通過")
