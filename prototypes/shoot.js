const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

const root = 'D:/python/BoyMath/prototypes';
const out = path.join(root, 'shots');
fs.mkdirSync(out, { recursive: true });

const files = ['A-workbench.html', 'B-hub.html', 'C-wizard.html'];

(async () => {
  const browser = await chromium.launch();
  const errors = [];

  for (const f of files) {
    const page = await browser.newPage({ viewport: { width: 1440, height: 960 }, deviceScaleFactor: 2 });
    page.on('console', (m) => { if (m.type() === 'error') errors.push(`${f}: ${m.text()}`); });
    page.on('pageerror', (e) => errors.push(`${f}: PAGEERROR ${e.message}`));

    await page.goto('file:///' + path.join(root, f).replace(/\\/g, '/'), { waitUntil: 'networkidle' });
    await page.waitForTimeout(1200);
    await page.screenshot({ path: path.join(out, f.replace('.html', '-desktop.png')), fullPage: true });

    // mobile
    const m = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
    m.on('pageerror', (e) => errors.push(`${f} [mobile]: PAGEERROR ${e.message}`));
    await m.goto('file:///' + path.join(root, f).replace(/\\/g, '/'), { waitUntil: 'networkidle' });
    await m.waitForTimeout(900);
    await m.screenshot({ path: path.join(out, f.replace('.html', '-mobile.png')), fullPage: true });
    await m.close();

    await page.close();
  }

  await browser.close();
  console.log(errors.length ? 'ERRORS:\n' + errors.join('\n') : 'no console errors');
})();
