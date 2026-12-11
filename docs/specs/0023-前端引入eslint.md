# spec 0023：前端引入 eslint

- 狀態：已完成（2026-12-11，見 [HISTORY.md](../HISTORY.md)）
- 來源：[IDEAS.md](../IDEAS.md)「前端檔案變多之後引入 eslint，把目前靠人工 review 的規則變成自動檢查」（已移除）；[TECHSTACKS.md](../TECHSTACKS.md) 原本記載的引入條件。
- 相關決策：無新 ADR。工具選擇可以隨時換掉，不屬於難以回頭的決定。

## 1. 要解決的問題

### 使用者情境

1. 開發者（或 coding agent）改 `app/static/app.js` 時，順手寫了 `node.textContent = item.problem_text`，畫面上的 `x^2` 變成原樣顯示（spec 0017 修過的問題重新出現），要等人工 review 或實機才發現。
2. 有人為了方便用 `innerHTML` 組畫面，把 agent 產出的文字直接當 HTML 塞進去；目前沒有任何自動檢查會擋。

### 現況

- 前端是純靜態 JS（`app/static/index.html`、`app.js` 約 2800 行、`app.css`），沒有建置流程、沒有 `package.json`。
- `CODING_STANDARDS.md` 前端規則 21～25、29 全部是「人工 review」，違反憲章 §4「能用程式檢查的規則，必須做成 lint 規則或測試」。

## 2. 實作決策

### 2.1 工具與設定位置

- `eslint` 9（flat config），設定在 repo 根目錄 `eslint.config.js`，只套用到 `app/static/**/*.js`；`verify/`、`prototypes/`、`.tmp/` 全域忽略。
- 瀏覽器端、無建置流程：`languageOptions` 用 `globals.browser`、`sourceType: 'script'`、`ecmaVersion: 2022`，`katex`（CDN 載入）宣告為唯讀全域。
- 依賴放在 repo 根目錄的 `package.json` 的 `devDependencies`（`eslint`、`@eslint/js`、`globals`，版本固定並由 `package-lock.json` 鎖定）。`package.json` 只是開發工具，不是建置流程；瀏覽器仍直接載入原始檔。
- 基底規則用 `@eslint/js` 的 `recommended`。

### 2.2 規則對應（全部用 `no-restricted-syntax`，錯誤訊息開頭寫規則編號）

| 規則 | 檢查內容 | 不檢查（維持人工 review） |
|---|---|---|
| 21 | JS 裡指定 `xxx.on* =`、`setAttribute('on*', ...)`；`index.html` 的 `on*` 屬性由 pytest `test_index_html_has_no_inline_event_handlers` 檢查（eslint 不解析 HTML 屬性，不另外引入 HTML plugin） | — |
| 22 | 一律禁用 `innerHTML`／`outerHTML`（讀寫都禁）、`insertAdjacentHTML`、`document.write`。不區分內容是不是使用者輸入：靜態判斷不出來，全禁最簡單 | — |
| 23 | `katex.render`／`katex.renderToString` 的參數裡沒有 `throwOnError: false` 字面值就報錯 | 透過變數傳入的設定物件會被誤報，屆時改寫成字面值 |
| 29 | `textContent =` 右側、`document.createTextNode(...)` 參數、`el()` 第三個參數裡出現 `problem_text`、`final_answer`、`answer`、`tip`、`key_move`、`ask`、`say`、`why` 欄位（含樣板字串與字串串接）就報錯。欄位清單在 `eslint.config.js` 的 `RICH_TEXT_FIELDS` | 先把欄位存進區域變數再 `textContent` 的寫法抓不到；新增可能含 `^` 的欄位時要記得加進清單 |
| 24、25 | CSS／視覺規則，eslint 管不到 | 全部 |

### 2.3 既有違規

- 首次執行只有 2 處：`app.js` 的 `practiceEmptyHtml`（讀取並寫回 `#practiceOut` 的 `innerHTML`，內容是頁面自己的靜態空狀態）。改成啟動時複製 `#practiceOut` 的子節點、還原時 `replaceChildren` 複本，行為相同。修完基準數量 0，不需要棘輪。

### 2.4 接進檢查流程

- `npm run lint`（= `eslint --max-warnings=0 app/static`）。
- `verify/frontend_lint.py`：用 `npx --no-install eslint` 跑同一組檢查，非 0 結束代表有違規。
- CI（`.github/workflows/ci.yml`）新增 `frontend-lint` job：Ubuntu、Node.js 22、`npm ci` 後 `npm run lint`。

## 3. 不做範圍（out of scope）

- 不引入 prettier 或其他格式化工具；不調整既有程式碼風格。
- 不引入 HTML／CSS 的 lint（stylelint、html-eslint）；規則 24、25 維持人工 review。
- 不做與修違規無關的前端重構；不改 Python 後端。
- 不把 `verify/` 的 Playwright 腳本納入 lint。

## 4. 工作項目清單與依賴

| # | 工作 | 驗證 | 依賴 |
|---|---|---|---|
| 1 | `package.json`、`package-lock.json`、`eslint.config.js` | `npm run lint` 能跑；用違規範例確認每個 selector 會報錯、合法寫法不誤報 | — |
| 2 | 修掉 `app.js` 既有違規 | `npm run lint` 0 違規 | 1 |
| 3 | `tests/test_frontend.py::test_index_html_has_no_inline_event_handlers` | 在 `index.html` 加 `onclick` 時測試會失敗；`pytest` 全過 | — |
| 4 | `verify/frontend_lint.py` 與 CI `frontend-lint` job | 本機執行結束碼 0；CI 綠燈 | 1 |
| 5 | 文件：`CODING_STANDARDS.md`、`TECHSTACKS.md`、`STRUCTURE.md`、`IDEAS.md`、`HISTORY.md`、`CONTRIBUTING.md`、PR 模板、`CHANGELOG.md` | 逐條核對 | 1～4 |
