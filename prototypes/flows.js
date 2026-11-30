const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

const root = 'D:/python/BoyMath/prototypes';
const out = path.join(root, 'shots');
fs.mkdirSync(out, { recursive: true });

const FAKE = 'data:image/svg+xml;utf8,' + encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="480"><rect width="640" height="480" fill="#f8fafc"/><text x="320" y="200" font-size="34" text-anchor="middle" fill="#0f172a" font-family="sans-serif">求 36 與 48 的最大公因數</text><text x="320" y="260" font-size="24" text-anchor="middle" fill="#64748b" font-family="sans-serif">（模擬拍下來的題目）</text></svg>`
);

(async () => {
  const browser = await chromium.launch();
  const errors = [];

  // === A: 解題步驟畫面 ===
  {
    const p = await browser.newPage({ viewport: { width: 1440, height: 960 }, deviceScaleFactor: 2 });
    p.on('pageerror', (e) => errors.push('A: ' + e.message));
    await p.goto('file:///' + root + '/A-workbench.html', { waitUntil: 'networkidle' });
    await p.waitForTimeout(600);
    await p.evaluate((src) => {
      const s = document.querySelector('#shot');
      s.src = src;
      s.classList.remove('hidden');
      document.querySelector('#camPlaceholder').classList.add('hidden');
      startSolving();
    }, FAKE);
    await p.waitForTimeout(1900);
    await p.screenshot({ path: path.join(out, 'A-solving.png') });
    await p.evaluate(() => { document.querySelector('#btnNext').click(); document.querySelector('#btnNext').click(); });
    await p.waitForTimeout(700);
    await p.screenshot({ path: path.join(out, 'A-solving-done.png') });
    await p.close();
  }

  // === B: 拍題面板 ===
  {
    const p = await browser.newPage({ viewport: { width: 1440, height: 960 }, deviceScaleFactor: 2 });
    p.on('pageerror', (e) => errors.push('B: ' + e.message));
    await p.goto('file:///' + root + '/B-hub.html', { waitUntil: 'networkidle' });
    await p.waitForTimeout(900);
    await p.click('[data-open="upload"]');
    await p.waitForTimeout(500);
    await p.screenshot({ path: path.join(out, 'B-upload.png') });
    await p.evaluate((src) => {
      const s = document.querySelector('#shot');
      s.src = src;
      s.classList.remove('hidden');
      document.querySelector('#camPlaceholder').classList.add('hidden');
      document.querySelector('#btnShot').disabled = false;
    }, FAKE);
    await p.click('#btnShot');
    await p.waitForTimeout(1900);
    await p.screenshot({ path: path.join(out, 'B-solving.png') });
    await p.close();
  }

  // === C: 精靈第二步 ===
  {
    const p = await browser.newPage({ viewport: { width: 1440, height: 960 }, deviceScaleFactor: 2 });
    p.on('pageerror', (e) => errors.push('C: ' + e.message));
    await p.goto('file:///' + root + '/C-wizard.html', { waitUntil: 'networkidle' });
    await p.waitForTimeout(600);
    await p.click('[data-route="wizard"]');
    await p.waitForTimeout(500);
    await p.evaluate((src) => {
      const s = document.querySelector('#shot');
      s.src = src;
      s.classList.remove('hidden');
      document.querySelector('#camPlaceholder').classList.add('hidden');
      document.querySelector('#btnNextStep').disabled = false;
    }, FAKE);
    await p.click('#btnNextStep');
    await p.waitForTimeout(2000);
    await p.screenshot({ path: path.join(out, 'C-solving.png') });
    await p.evaluate(() => { document.querySelector('#btnNextStep').click(); document.querySelector('#btnNextStep').click(); });
    await p.waitForTimeout(600);
    await p.screenshot({ path: path.join(out, 'C-naming.png') });
    await p.close();
  }

  await browser.close();
  console.log(errors.length ? 'ERRORS:\n' + errors.join('\n') : 'no page errors');
})();
