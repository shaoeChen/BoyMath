"""用 Playwright 驗證朗讀：每拍「聽」、「全部念」、服務沒開時隱藏按鈕。"""

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8133/"
NO_TTS_BASE = "http://127.0.0.1:8134/"
VERIFY_DIR = Path(__file__).resolve().parent
SHOTS = VERIFY_DIR / "spec0013"
SHOTS.mkdir(exist_ok=True)
SAMPLE = VERIFY_DIR / "sample.png"

FIRST_STEP_SAY = "最大公因數是兩數共有的因數中最大的。先把兩數分解成質因數。"
PRACTICE_FIRST_SAY = "最大公因數是兩數共有的因數中最大的。"

errors: list[str] = []
speech_texts: list[str] = []


def note_console(message) -> None:
    if message.type == "error":
        errors.append(message.text)


def wait_for_server(base: str) -> None:
    for _ in range(60):
        try:
            urllib.request.urlopen(base + "api/health", timeout=1)
            return
        except OSError:
            time.sleep(0.25)
    raise SystemExit("server did not start")


def attach_speech_listener(page) -> None:
    def on_request(request) -> None:
        if request.url.endswith("/api/speech") and request.method == "POST":
            try:
                data = request.post_data
                if callable(data):
                    data = data()  # 舊版 Playwright 是方法
                speech_texts.append(json.loads(data)["text"])
            except (TypeError, ValueError):
                pass

    page.on("request", on_request)


def wait_text(page, selector: str, text: str, timeout_ms: int = 8000) -> None:
    deadline = time.time() + timeout_ms / 1000
    while time.time() < deadline:
        try:
            if page.locator(selector).first.inner_text().strip() == text:
                return
        except Exception:
            pass
        time.sleep(0.05)
    raise AssertionError(f"{selector} 沒有變成「{text}」")


def upload(page) -> None:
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


def count_speech_requests() -> int:
    return len(speech_texts)


wait_for_server(BASE)

with sync_playwright() as p:
    browser = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])

    # ---- 拍題結果頁：每拍「聽」與「全部念」 ----
    page = browser.new_page(viewport={"width": 1440, "height": 960})
    page.on("console", note_console)
    page.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    attach_speech_listener(page)
    page.goto(BASE, wait_until="networkidle")
    page.click('[data-open="upload"]')
    page.wait_for_selector("#panel-upload:not(.hidden)")

    upload(page)
    assert page.locator("#stepSpeakRow").is_hidden()
    watch_steps(page)
    assert page.locator("#stepSpeakRow").is_visible()
    assert page.locator("#btnSpeakAll").inner_text() == "全部念"
    assert page.locator("#stepList .speak-btn").count() == 3  # 三拍各有一個「聽」

    # 單拍「聽」：變「停」、收到該拍的 say、再按一次停下來
    page.locator("#stepList .speak-btn").first.click()
    wait_text(page, "#stepList .speak-btn >> nth=0", "停")
    assert speech_texts and speech_texts[-1] == FIRST_STEP_SAY
    page.locator("#stepList .speak-btn").first.click()
    wait_text(page, "#stepList .speak-btn >> nth=0", "聽")

    # 「全部念」：依序抓音訊、中途「停」之後不再有新請求
    before = count_speech_requests()
    # sync API 只在 Playwright 呼叫時泵事件，等待要用 wait_for_timeout 而不是 time.sleep。
    page.click("#btnSpeakAll")
    wait_text(page, "#btnSpeakAll", "停")
    deadline = time.time() + 10
    while time.time() < deadline and count_speech_requests() - before < 2:
        page.wait_for_timeout(100)
    assert count_speech_requests() - before >= 2
    page.click("#btnSpeakAll")
    wait_text(page, "#btnSpeakAll", "全部念")
    # 停掉後最多還有一筆在途的預抓；之後不能再有。
    stopped = count_speech_requests()
    page.wait_for_timeout(1500)
    assert count_speech_requests() - stopped <= 1, "停掉後還在抓音訊"
    settled = count_speech_requests()
    page.wait_for_timeout(1500)
    assert count_speech_requests() == settled
    page.evaluate("document.querySelector('#panel-upload').scrollTop = 0")
    page.screenshot(path=SHOTS / "01-speak-buttons.png")

    # 存進題庫，才考得到類題；spec 0014 起命名卡是主題 select＋題型 input，
    # FakeSolver 的題目收斂到「其他」
    page.select_option("#categorySelect", label="其他")
    page.fill("#patternInput", "最大公因數")
    page.click("#btnSave")
    page.wait_for_function("document.querySelector('#btnSave').textContent === '已存入'", timeout=8000)
    page.keyboard.press("Escape")
    page.wait_for_function(
        "document.querySelector('#panel-upload').classList.contains('hidden')", timeout=8000
    )

    # 考前衝：類題解題流程的「全部念」（要先出題、會觸發類題講解）
    page.click('[data-open="practice"]')
    page.wait_for_selector("#panel-practice:not(.hidden)")
    page.wait_for_selector("#practiceTypes button", timeout=8000)
    page.click("#practiceTypes button >> nth=0")
    page.select_option("#countSelect", "3")
    page.click("#btnGenerate")
    page.wait_for_selector("#practiceOut article", timeout=15000)
    item_button = page.locator("#practiceOut article").first.locator("button", has_text="全部念")
    assert item_button.count() == 1
    item_button.click()
    wait_text(page, "#practiceOut article >> nth=0 >> text=停", "停")
    assert PRACTICE_FIRST_SAY in speech_texts
    item_button.click()
    wait_text(page, "#practiceOut article >> nth=0 >> text=全部念", "全部念")
    page.screenshot(path=SHOTS / "02-practice-speak.png")

    # ---- 手機 390 px：按鈕不溢出 ----
    mobile = browser.new_page(viewport={"width": 390, "height": 844})
    mobile.on(
        "console",
        lambda message: errors.append("MOBILE " + message.text)
        if message.type == "error"
        else None,
    )
    mobile.on("pageerror", lambda error: errors.append(f"MOBILE PAGEERROR {error}"))
    attach_speech_listener(mobile)
    mobile.goto(BASE, wait_until="networkidle")
    mobile.click('[data-open="upload"]')
    upload(mobile)
    assert mobile.evaluate("document.documentElement.scrollWidth") <= 390
    watch_steps(mobile)
    assert mobile.locator("#stepList .speak-btn").count() == 3
    mobile.screenshot(path=SHOTS / "03-mobile-speak.png", full_page=True)

    # ---- TTS 沒開（TTS_BASE_URL 不設）：按鈕不畫、主流程照常 ----
    no_tts = subprocess.Popen([sys.executable, str(VERIFY_DIR / "serve_0013.py"), "--no-tts"])
    try:
        wait_for_server(NO_TTS_BASE)
        bare = browser.new_page(viewport={"width": 1440, "height": 960})
        bare.on("console", note_console)
        bare.on("pageerror", lambda error: errors.append(f"NOTTS PAGEERROR {error}"))
        bare.goto(NO_TTS_BASE, wait_until="networkidle")
        bare.click('[data-open="upload"]')
        bare.wait_for_selector("#panel-upload:not(.hidden)")
        upload(bare)
        assert bare.locator("#btnSpeakAll").count() == 0
        watch_steps(bare)
        assert bare.locator("#stepSpeakRow").is_hidden()
        assert bare.locator("#stepList .speak-btn").count() == 0
        bare.wait_for_function(
            "document.querySelector('#naming').classList.contains('pointer-events-none') === false",
            timeout=8000,
        )
        bare.screenshot(path=SHOTS / "04-no-tts.png")
    finally:
        no_tts.terminate()
        no_tts.wait(timeout=10)

    browser.close()

if errors:
    print("CONSOLE ERRORS:\n" + "\n".join(errors))
    sys.exit(1)
print("tts flow ok:", SHOTS)
