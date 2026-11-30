const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

const BASE = 'http://127.0.0.1:8125/';
const OUT = 'D:/python/BoyMath/verify';
fs.mkdirSync(OUT, { recursive: true });

const PNG = fs.readFileSync('D:/python/BoyMath/verify/sample.png');

const log = [];
function note(msg) {
  log.push(msg);
  console.log(msg);
}

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({
    viewport: { width: 1440, height: 960 },
    deviceScaleFactor: 2,
  });

  const errors = [];
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text());
  });
  page.on('pageerror', (e) => errors.push('PAGEERROR ' + e.message));

  await page.goto(BASE, { waitUntil: 'networkidle' });
  await page.waitForTimeout(700);
  await page.screenshot({ path: path.join(OUT, '1-home.png') });
  note('home: types=' + (await page.textContent('#stat-types')));

  await page.click('[data-open="upload"]');
  await page.waitForTimeout(400);
  await page.setInputFiles('#fileInput', {
    name: 'problem.png',
    mimeType: 'image/png',
    buffer: PNG,
  });
  await page.waitForSelector('#solution:not(.hidden)', { timeout: 15000 });
  await page.waitForTimeout(800);
  await page.screenshot({ path: path.join(OUT, '3-solution-thinking.png') });

  const questionButtons = page.locator('#questionList button');
  const questionCount = await questionButtons.count();
  for (let i = 0; i < questionCount; i++) {
    await questionButtons.nth(i).click();
    await page.waitForTimeout(150);
  }
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(OUT, '4-solution-questions.png') });

  await page.click('#btnStartSteps');
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(OUT, '5-solution-step1.png') });

  for (let i = 0; i < 6; i++) {
    if (await page.locator('#btnNext').isDisabled()) break;
    await page.click('#btnNext');
    await page.waitForTimeout(450);
  }
  await page.screenshot({ path: path.join(OUT, '6-solution-done.png') });
  note('answer=' + (await page.textContent('#answerText')));

  const chips = await page.locator('#patternChips button').count();
  note('pattern chips=' + chips);

  await page.fill('#categoryInput', '因數與倍數');
  await page.fill('#patternInput', '最大公因數');
  await page.click('#btnSave');
  await page.waitForTimeout(900);
  await page.screenshot({ path: path.join(OUT, '5-saved.png') });
  note('save button=' + (await page.textContent('#btnSave')));

  await page.keyboard.press('Escape');
  await page.waitForTimeout(400);
  await page.click('[data-open="library"]');
  await page.waitForTimeout(900);
  await page.screenshot({ path: path.join(OUT, '6-library.png') });
  const categoryCards = await page.locator('#categoryList button').count();
  note(
    'library cards=' + categoryCards + ' summary=' + (await page.textContent('#librarySummary')),
  );

  await page.locator('#categoryList button').first().click();
  await page.waitForTimeout(800);
  await page.screenshot({ path: path.join(OUT, '7-category-detail.png') });

  await page.keyboard.press('Escape');
  await page.waitForTimeout(400);
  await page.click('[data-open="practice"]');
  await page.waitForTimeout(900);
  await page.locator('#practiceTypes button').first().click();
  await page.click('#btnGenerate');
  await page.waitForTimeout(1200);
  await page.screenshot({ path: path.join(OUT, '8-practice.png') });
  note('practice items=' + (await page.locator('#practiceOut article').count()));

  const mobile = await browser.newPage({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
  });
  mobile.on('pageerror', (e) => errors.push('MOBILE ' + e.message));
  await mobile.goto(BASE, { waitUntil: 'networkidle' });
  await mobile.waitForTimeout(700);
  await mobile.screenshot({ path: path.join(OUT, '9-mobile.png'), fullPage: true });

  await browser.close();
  console.log(errors.length ? 'CONSOLE ERRORS:\n' + errors.join('\n') : 'no console errors');
})();
