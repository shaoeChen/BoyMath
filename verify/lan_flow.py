"""用 Playwright 驗證平板透過區網（非安全來源）使用時的行為。

必須用區網 IP 開頁面，不能用 127.0.0.1：只有非安全來源才會重現「拿不到頁內相機」。
"""

import base64
import socket
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

PORT = 8111
VERIFY_DIR = Path(__file__).resolve().parent
SHOTS = VERIFY_DIR / "spec0011"
SHOTS.mkdir(exist_ok=True)
SAMPLE = VERIFY_DIR / "sample.png"


def lan_ip() -> str:
    """取得這台機器對外的區網 IP；UDP 連線不會真的送出封包。"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    finally:
        sock.close()


BASE = f"http://{lan_ip()}:{PORT}/"
errors: list[str] = []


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
    categories = page.evaluate("fetch('/api/categories').then((r) => r.json())")
    return sum(item["problem_count"] for item in categories)


BIG_IMAGE = """
async (edge) => {
  const canvas = document.createElement('canvas');
  canvas.width = edge;
  canvas.height = Math.round(edge * 0.75);
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  for (let i = 0; i < 2500; i += 1) {
    ctx.fillStyle = `hsl(${(i * 37) % 360}, 70%, 50%)`;
    ctx.fillRect(
      Math.random() * canvas.width,
      Math.random() * canvas.height,
      24 + Math.random() * 60,
      24 + Math.random() * 60,
    );
  }
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.95));
  const dataUrl = await new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.readAsDataURL(blob);
  });
  return { size: blob.size, type: blob.type, dataUrl };
}
"""


def big_image_bytes(page, edge: int = 4000) -> bytes:
    """在瀏覽器畫一張大圖，回傳 JPEG 位元組，避免在 repo 裡放二進位測試檔。"""
    data = page.evaluate(BIG_IMAGE, edge)
    assert data["size"] > 500_000, f"測試圖太小：{data['size']}"
    return base64.b64decode(str(data["dataUrl"]).split(",", 1)[1])


wait_for_server()

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1024, "height": 768})
    page.on("console", note_console)
    page.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    page.goto(BASE, wait_until="networkidle")
    baseline = problem_total(page)
    page.wait_for_timeout(400)
    page.evaluate("document.querySelector('#toast').classList.add('hidden')")
    page.screenshot(path=SHOTS / "03-home.png")

    # 1. 非安全來源：頁內相機不可用，按鈕改成引導系統相機
    assert page.evaluate("window.isSecureContext") is False
    assert page.evaluate("!navigator.mediaDevices") is True
    assert page.inner_text("#btnCam") == "用平板相機拍"
    assert "頁內相機" in page.inner_text("#camMsg")

    # 2. 兩個入口：一個帶 capture（系統相機），一個不帶（相簿）
    assert page.get_attribute("#fileInput", "capture") == "environment"
    assert page.get_attribute("#filePick", "capture") is None
    assert page.get_attribute("#fileInput", "accept") == "image/*"

    # 大按鈕接手後，永遠停用的「拍照」要收起來（面板要先打開才看得到）
    page.click('[data-open="upload"]')
    page.wait_for_selector("#panel-upload:not(.hidden)")
    assert page.locator("#btnShot").is_hidden()
    assert page.locator("label", has_text="從照片選").is_visible()

    # 3. 首頁標示區網模式與目前主機
    assert f"{lan_ip()}:{PORT}" in page.inner_text("#hostBadge")
    assert "區網模式" in page.inner_text("#view-home")

    # 4. 縮圖：長邊 4000 的圖要縮到 2560 以內
    resized = page.evaluate(
        """
        async () => {
          const canvas = document.createElement('canvas');
          canvas.width = 4000;
          canvas.height = 3000;
          const ctx = canvas.getContext('2d');
          for (let i = 0; i < 2500; i += 1) {
            ctx.fillStyle = `hsl(${(i * 37) % 360}, 70%, 50%)`;
            ctx.fillRect(Math.random() * 4000, Math.random() * 3000, 40, 40);
          }
          const blob = await new Promise((r) => canvas.toBlob(r, 'image/jpeg', 0.95));
          const out = await prepareImage(new File([blob], 'big.jpg', { type: 'image/jpeg' }));
          const bitmap = await createImageBitmap(out);
          const size = { width: bitmap.width, height: bitmap.height, size: out.size };
          bitmap.close();
          return { ...size, original: blob.size, type: out.type };
        }
        """
    )
    assert max(resized["width"], resized["height"]) <= 2560, resized
    assert resized["type"] == "image/jpeg", resized
    assert resized["size"] < resized["original"], resized

    # 5. 用大圖走一次完整上傳：縮圖後不能撞 8 MB 上限
    big = big_image_bytes(page)
    page.set_input_files("#fileInput", {"name": "big.jpg", "mimeType": "image/jpeg", "buffer": big})
    page.wait_for_selector("#solution:not(.hidden)", timeout=15000)
    assert problem_total(page) == baseline + 1
    page.screenshot(path=SHOTS / "01-big-image.png")

    # 6. 連點兩次只建立一題
    page.evaluate(
        """
        async () => {
          const canvas = document.createElement('canvas');
          canvas.width = 800;
          canvas.height = 600;
          canvas.getContext('2d').fillRect(0, 0, 800, 600);
          const blob = await new Promise((r) => canvas.toBlob(r, 'image/jpeg', 0.9));
          const file = new File([blob], 'double.jpg', { type: 'image/jpeg' });
          submitImage(file);
          submitImage(file);
        }
        """
    )
    page.wait_for_selector("#solution:not(.hidden)", timeout=15000)
    page.wait_for_timeout(1500)
    assert problem_total(page) == baseline + 2, problem_total(page)

    # 7. iPad 直向 768 px：不橫向溢出
    tablet = browser.new_page(viewport={"width": 768, "height": 1024})
    tablet.on("console", note_console)
    tablet.on("pageerror", lambda error: errors.append(f"PAGEERROR {error}"))
    tablet.goto(BASE, wait_until="networkidle")
    tablet.click('[data-open="upload"]')
    tablet.wait_for_selector("#panel-upload:not(.hidden)")
    tablet.wait_for_timeout(500)
    assert tablet.evaluate("document.documentElement.scrollWidth") <= 768
    tablet.evaluate("document.querySelector('#toast').classList.add('hidden')")
    tablet.screenshot(path=SHOTS / "02-tablet-upload.png", full_page=True)

    browser.close()

if errors:
    print("CONSOLE ERRORS:\n" + "\n".join(errors))
    sys.exit(1)
print("lan flow ok:", SHOTS)
