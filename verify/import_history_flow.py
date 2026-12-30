# ruff: noqa
"""用 Playwright 驗證匯入紀錄與批次復原。

需要先跑 `python verify/serve_0032.py`（FakeSolver，127.0.0.1:8135）。
"""

import json
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

PORT = 8135
BASE = f"http://127.0.0.1:{PORT}/"
VERIFY_DIR = Path(__file__).resolve().parent
SHOTS = VERIFY_DIR / "spec0032"
RUN_DIR = VERIFY_DIR.parent / "verify-run-0032"

SHOTS.mkdir(exist_ok=True)
RUN_DIR.mkdir(exist_ok=True)
BUNDLE_A = RUN_DIR / "bundle-a.json"
BUNDLE_B = RUN_DIR / "bundle-b.json"

errors: list[str] = []

PROBLEM_A = {
    "problem_text": "計算 (-7) + 4。",
    "answer": "-3",
    "thinking": None,
    "steps": [
        {
            "no": 1,
            "say": "異號相加，用大的絕對值減小的。",
            "why": "異號代表一個往左、一個往右。",
            "math": "7 - 4 = 3",
        }
    ],
    "created_at": "2026-11-30T02:00:00+00:00",
}

PROBLEM_B = {
    "problem_text": "計算 (-5) + (-8)。",
    "answer": "-13",
    "thinking": None,
    "steps": [
        {
            "no": 1,
            "say": "同號相加，絕對值相加再帶原本的符號。",
            "why": "兩個都往左走，會走得更左。",
            "math": "5 + 8 = 13",
        }
    ],
    "created_at": "2026-11-30T02:10:00+00:00",
}

PROBLEM_C = {
    "problem_text": "計算 9 + (-3)。",
    "answer": "6",
    "thinking": None,
    "steps": [
        {
            "no": 1,
            "say": "異號相加，絕對值相減。",
            "why": "一正一負互相抵消一部分。",
            "math": "9 - 3 = 6",
        }
    ],
    "created_at": "2026-12-01T02:00:00+00:00",
}

PROBLEM_D = {
    "problem_text": "計算 (-12) + 5。",
    "answer": "-7",
    "thinking": None,
    "steps": [
        {
            "no": 1,
            "say": "異號相加，取絕對值大的符號。",
            "why": "負的絕對值比較大。",
            "math": "12 - 5 = 7",
        }
    ],
    "created_at": "2026-12-01T02:10:00+00:00",
}


def bundle(problems: list[dict]) -> dict:
    return {
        "format": "boymath-bundle",
        "format_version": 2,
        "exported_at": "2026-12-01T02:30:00+00:00",
        "scope": {"kind": "category", "name": "整數四則運算"},
        "categories": [
            {
                "name": "整數四則運算",
                "patterns": [{"name": "正負數加法", "guide": None, "problems": problems}],
            }
        ],
    }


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
    raise SystemExit(f"server did not start: {BASE}")


def problem_total(page) -> int:
    items = page.evaluate("fetch('/api/categories').then((r) => r.json())")
    return sum(item["problem_count"] for item in items)


def wait_toast(page, text: str) -> None:
    page.wait_for_function(
        "text => document.querySelector('#toast').textContent.includes(text)",
        arg=text,
        timeout=15000,
    )


def open_library(page) -> None:
    page.click('[data-open="library"]')
    page.wait_for_selector("#panel-library:not(.hidden)")


def import_file(page, path: Path, expected: str) -> None:
    with page.expect_file_chooser() as chooser:
        page.click("#btnImport")
    chooser.value.set_files(str(path))
    wait_toast(page, expected)


def open_history(page) -> None:
    page.click("#btnImportHistory")
    page.wait_for_selector("#importHistory:not(.hidden)")
    page.wait_for_function(
        "() => !document.querySelector('#batchList').textContent.includes('載入中')"
    )


def card_texts(page) -> list[str]:
    return [card.strip() for card in page.locator("#batchList article").all_inner_texts()]


wait_for_server()
BUNDLE_A.write_text(
    json.dumps(bundle([PROBLEM_A, PROBLEM_B]), ensure_ascii=False, indent=2), encoding="utf-8"
)
BUNDLE_B.write_text(
    json.dumps(bundle([PROBLEM_C, PROBLEM_D]), ensure_ascii=False, indent=2), encoding="utf-8"
)

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.on("console", note_console)
    page.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(BASE, wait_until="networkidle")

    # 1. 匯入第一包 → 題庫多一個大分類，工具列出現匯入紀錄（1）
    open_library(page)
    import_file(page, BUNDLE_A, "新增 1 個題型、2 題")
    page.wait_for_function(
        "document.querySelector('#importHistoryCount').textContent.includes('1')"
    )
    assert problem_total(page) == 2

    # 2. 開匯入紀錄：卡片資訊正確
    open_history(page)
    first = page.locator("#batchList article").first
    text = first.inner_text()
    assert "bundle-a.json" in text, text
    assert "新增 1 個題型、2 題" in text, text
    assert "還有 2 題在題庫" in text or "目前都還在題庫" in text, text
    assert "可復原" in text, text
    page.screenshot(path=SHOTS / "01-import-history.png")

    # 3. 批次復原 → confirm；取消不送請求
    page.locator("#batchList button", has_text="批次復原").first.click()
    page.wait_for_selector("#revertConfirm:not(.hidden)")
    body = page.locator("#revertConfirmBody").inner_text()
    assert "bundle-a.json" in body and "2 題" in body and "不能復原" in body, body
    assert page.locator("#btnConfirmRevert").inner_text() == "刪掉這 2 題"
    page.screenshot(path=SHOTS / "02-revert-confirm.png")
    page.click("#btnCancelRevert")
    page.wait_for_selector("#revertConfirm", state="hidden")
    assert problem_total(page) == 2
    batches = page.evaluate("fetch('/api/import-batches').then((r) => r.json())")
    assert batches[0]["reverted_at"] is None

    # 4. 再按一次並確認 → 整批刪掉、批次變已復原
    page.locator("#batchList button", has_text="批次復原").first.click()
    page.wait_for_selector("#revertConfirm:not(.hidden)")
    page.click("#btnConfirmRevert")
    wait_toast(page, "已刪掉 2 題")
    page.wait_for_function(
        "() => { const card = document.querySelector('#batchList article');"
        " return Boolean(card) && card.textContent.includes('已復原'); }"
    )
    assert problem_total(page) == 0
    text = page.locator("#batchList article").first.inner_text()
    assert "已復原" in text, text
    assert page.locator("#batchList button", has_text="批次復原").count() == 0
    page.screenshot(path=SHOTS / "03-reverted.png")

    # 5. 回題庫：題庫首頁回來了；再匯入第二包
    page.click("#btnBackLibrary")
    page.wait_for_selector("#libraryHome:not(.hidden)")
    import_file(page, BUNDLE_B, "新增 2 題")
    assert problem_total(page) == 2

    # 6. 同一包再匯入一次：新增 0 題的批次，沒有可復原的題目
    import_file(page, BUNDLE_B, "沒有新題目")
    open_history(page)
    newest = page.locator("#batchList article").first.inner_text()
    assert "沒有新題目" in newest, newest
    assert "沒有可復原的題目" in newest, newest
    assert "這次沒有新增題目" in newest, newest
    assert page.locator("#batchList button", has_text="批次復原").count() == 1

    # 7. 手動刪掉其中一題 → 批次卡顯示還在題庫的題數
    page.click("#btnBackLibrary")
    page.wait_for_selector("#libraryHome:not(.hidden)")
    page.click("#categoryList button")
    page.wait_for_selector("#categoryDetail button", timeout=15000)
    page.locator("#categoryDetail button", has_text="刪除").first.click()
    wait_toast(page, "題目刪掉了")
    assert problem_total(page) == 1
    open_history(page)
    cards = card_texts(page)
    active = next(card for card in cards if "這批新增 2 題" in card)
    assert "還有 1 題在題庫" in active, active
    assert "1 題已手動刪除" in active, active

    # 8. 批次復原只剩 1 題可刪
    page.locator("#batchList button", has_text="批次復原").first.click()
    page.wait_for_selector("#revertConfirm:not(.hidden)")
    assert page.locator("#btnConfirmRevert").inner_text() == "刪掉這 1 題"
    page.click("#btnConfirmRevert")
    wait_toast(page, "已刪掉 1 題")
    assert problem_total(page) == 0
    page.wait_for_function(
        "() => document.querySelector('#batchList').textContent.split('已復原').length >= 3"
    )
    page.screenshot(path=SHOTS / "04-history-after-all.png")

    # 9. 390 px：匯入紀錄不橫向溢出
    mobile = browser.new_page(viewport={"width": 390, "height": 844})
    mobile.on("console", note_console)
    mobile.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    mobile.goto(BASE, wait_until="networkidle")
    open_library(mobile)
    open_history(mobile)
    overflow = mobile.evaluate("document.documentElement.scrollWidth > window.innerWidth")
    assert not overflow, "390 px 出現橫向溢出"
    assert mobile.locator("#batchList article").count() == 3
    mobile.screenshot(path=SHOTS / "05-mobile.png")

    browser.close()

print("no console errors" if not errors else "ERRORS:\n" + "\n".join(errors))
print("匯入紀錄與批次復原驗證全部通過")
