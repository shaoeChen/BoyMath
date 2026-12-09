"""用 Playwright 驗證分享包：大分類／題型下載、匯入、重複匯入、壞檔。

需要先跑 `python verify/serve_0012.py`（FakeSolver，127.0.0.1:8112）。
"""

import json
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

PORT = 8112
BASE = f"http://127.0.0.1:{PORT}/"
VERIFY_DIR = Path(__file__).resolve().parent
SHOTS = VERIFY_DIR / "spec0012"
RUN_DIR = Path(__file__).resolve().parent.parent / "verify-run-0012"
SAMPLE = VERIFY_DIR / "sample.png"

SHOTS.mkdir(exist_ok=True)
RUN_DIR.mkdir(exist_ok=True)
EXPORTED = RUN_DIR / "exported.json"
CRAFTED = RUN_DIR / "crafted-bundle.json"
BROKEN = RUN_DIR / "broken-bundle.json"

errors: list[str] = []

GUIDE = {
    "recognize": "兩個整數相加，看符號有沒有相同。",
    "moves": ["先看符號", "同號相加、異號相減", "取絕對值大的符號"],
    "tool": "數線",
    "pitfalls": ["忘記帶符號", "異號時搞錯誰減誰"],
    "check": "用數線往左往右各走一次。",
}

CRAFTED_BUNDLE = {
    "format": "boymath-bundle",
    "format_version": 1,
    "exported_at": "2026-12-01T02:30:00+00:00",
    "scope": {"kind": "category", "name": "整數四則運算"},
    "categories": [
        {
            "name": "整數四則運算",
            "patterns": [
                {
                    "name": "正負數加法",
                    "guide": GUIDE,
                    "problems": [
                        {
                            "problem_text": "計算 (-7) + 4。",
                            "answer": "-3",
                            "thinking": {
                                "key_move": "異號相加，先看誰的絕對值大。",
                                "questions": [
                                    {"ask": "兩個數的符號一樣嗎？", "answer": "不一樣"},
                                    {"ask": "哪一個絕對值比較大？", "answer": "-7"},
                                    {"ask": "結果要帶誰的符號？", "answer": "負號"},
                                ],
                            },
                            "steps": [
                                {
                                    "no": 1,
                                    "say": "異號相加，用大的絕對值減小的。",
                                    "why": "異號代表一個往左、一個往右。",
                                    "math": "7 - 4 = 3",
                                },
                                {
                                    "no": 2,
                                    "say": "絕對值大的是 -7，所以結果是負的。",
                                    "why": "結果跟著絕對值大的數走。",
                                    "math": "(-7) + 4 = -3",
                                },
                            ],
                            "created_at": "2026-11-30T02:00:00+00:00",
                        },
                        {
                            "problem_text": "計算 (-5) + (-8)。",
                            "answer": "-13",
                            "thinking": None,
                            "steps": [
                                {
                                    "no": 1,
                                    "say": "同號相加，絕對值相加再帶原本的符號。",
                                    "why": "兩個都往左走，會走得更左。",
                                    "math": "5 + 8 = 13",
                                },
                                {
                                    "no": 2,
                                    "say": "兩個都是負的，所以是 -13。",
                                    "why": "同號相加，符號不變。",
                                    "math": "(-5) + (-8) = -13",
                                },
                            ],
                            "created_at": "2026-11-30T02:10:00+00:00",
                        },
                    ],
                }
            ],
        }
    ],
}


def note_console(message) -> None:
    """記錄 console error；壞檔匯入本來就會回 400，那一條不算。"""
    if message.type != "error":
        return
    if "Failed to load resource" in message.text and "status of 400" in message.text:
        return
    errors.append(message.text)


def wait_for_server() -> None:
    for _ in range(40):
        try:
            urllib.request.urlopen(BASE + "api/health", timeout=1)
            return
        except OSError:
            time.sleep(0.25)
    raise SystemExit(f"server did not start: {BASE}")


def categories(page) -> list[dict]:
    return page.evaluate("fetch('/api/categories').then((r) => r.json())")


def problem_total(page) -> int:
    return sum(item["problem_count"] for item in categories(page))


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


wait_for_server()
CRAFTED.write_text(json.dumps(CRAFTED_BUNDLE, ensure_ascii=False, indent=2), encoding="utf-8")
BROKEN.write_bytes(b"this is not a bundle")

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    page.on("console", note_console)
    page.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(BASE, wait_until="networkidle")

    # spec 0014 起 resolve 不認識的名稱一律進「其他」；先建好大分類，
    # 下載檔名與後續斷言才針對預期的分類。
    page.evaluate(
        """async () => {
          await fetch('/api/categories', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: '因數與倍數' }),
          });
        }"""
    )

    # 1. 先拍一題，讓題庫有大分類、題型與題型卡
    page.click('[data-open="upload"]')
    page.wait_for_selector("#panel-upload:not(.hidden)")
    page.set_input_files("#fileInput", str(SAMPLE))
    page.wait_for_selector("#solution:not(.hidden)", timeout=15000)
    baseline = problem_total(page)
    assert baseline == 1, baseline
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)

    # 2. 大分類的「分享」下載一份純文字分享包
    open_library(page)
    page.click("#categoryList button")
    page.wait_for_selector("#categoryDetail button", timeout=15000)
    assert page.locator("#categoryDetail button", has_text="分享").count() == 2
    with page.expect_download() as info:
        page.locator("#categoryDetail button", has_text="分享").first.click()
    download = info.value
    assert download.suggested_filename.endswith(".json"), download.suggested_filename
    assert "因數" in download.suggested_filename, download.suggested_filename
    download.save_as(EXPORTED)
    exported = json.loads(EXPORTED.read_text(encoding="utf-8"))
    assert exported["format"] == "boymath-bundle"
    assert exported["format_version"] == 1
    assert exported["scope"]["kind"] == "category"
    problem = exported["categories"][0]["patterns"][0]["problems"][0]
    assert set(problem) == {"problem_text", "answer", "thinking", "steps", "created_at"}
    assert '"id":' not in json.dumps(exported), "分享包不應該帶 id"
    assert '"image":' not in json.dumps(exported), "分享包不應該帶圖片"
    page.screenshot(path=SHOTS / "01-category-share.png")

    # 3. 題型的「分享」只帶那一個題型
    with page.expect_download() as info:
        page.locator("#categoryDetail section button", has_text="分享").first.click()
    scoped = RUN_DIR / "exported-pattern.json"
    info.value.save_as(scoped)
    scoped_bundle = json.loads(scoped.read_text(encoding="utf-8"))
    assert scoped_bundle["scope"]["kind"] == "pattern"
    assert len(scoped_bundle["categories"][0]["patterns"]) == 1

    # 4. 匯入：多一個大分類、兩個題型
    import_file(page, CRAFTED, "新增 1 個題型、2 題")
    page.wait_for_function("document.querySelector('#librarySummary').textContent.includes('2 個大分類')")
    assert problem_total(page) == baseline + 2
    page.screenshot(path=SHOTS / "02-imported.png")

    # 5. 同一包再匯入一次：全部跳過
    import_file(page, CRAFTED, "沒有新題目")
    assert problem_total(page) == baseline + 2

    # 6. 壞檔：錯誤訊息，題庫不變
    import_file(page, BROKEN, "不是分享包")
    assert problem_total(page) == baseline + 2

    # 7. 手機 390 px：不橫向溢出，分享與匯入都看得到
    mobile = browser.new_page(viewport={"width": 390, "height": 844})
    mobile.on("console", note_console)
    mobile.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    mobile.goto(BASE, wait_until="networkidle")
    open_library(mobile)
    assert mobile.locator("#btnImport").is_visible()
    assert mobile.evaluate("document.documentElement.scrollWidth") <= 390
    mobile.click("#categoryList button")
    mobile.wait_for_selector("#categoryDetail button", timeout=15000)
    assert mobile.locator("#categoryDetail button", has_text="分享").first.is_visible()
    mobile.screenshot(path=SHOTS / "03-mobile.png")

    browser.close()

if errors:
    print("CONSOLE ERRORS:\n" + "\n".join(errors))
    sys.exit(1)
print("bundle flow ok:", SHOTS)
