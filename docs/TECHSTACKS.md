# 技術棧

## 總覽

| 層 | 技術 | 版本 | 套件管理 | lint | 測試 |
|---|---|---|---|---|---|
| 前端 | 原生 JavaScript | ES2022 | 無（CDN 引入）；lint 工具用 npm | eslint 9（flat config） | 手動驗證 |
| 前端樣式 | Tailwind CSS | CDN | 無 | 無 | 手動驗證 |
| 前端數學排版 | KaTeX | 0.16.9 CDN | 無 | 無 | 手動驗證 |
| 後端 | FastAPI + uvicorn | 最新穩定版 | uv | ruff | pytest |
| 資料庫 | SQLite（標準庫 `sqlite3`） | Python 內建 | — | ruff | pytest |
| 模型連線 | 任何 OpenAI Chat Completions 相容服務（`httpx` 直接呼叫） | — | — | — | `httpx.MockTransport` |
| Python | CPython | 3.13 | uv | — | — |

## 後端

- 套件管理：`uv`。`pyproject.toml` 鎖定版本，`uv sync` 安裝。
- lint 與格式化：`ruff check` + `ruff format`，設定寫在 `pyproject.toml`。
- 測試：`pytest`，測試放在 `tests/`。
- 簡繁轉換：`opencc`（官方 OpenCC 的 Python 綁定，Apache-2.0，附預編譯 wheel 與字典）。模型回覆與名稱比對用 `s2tw` 加「簡體證據」判斷，不用 `s2twp`（會改寫正體用詞），理由見 [spec 0029](specs/0029-模型簡體字轉正體.md)。升級後若 `tests/test_traditional.py` 的字表比對失敗，要重抄 `app/traditional.py` 的 `SHARED_CHARS`。

指令：

```bash
uv sync
uv run ruff check .
uv run ruff format --check .
uv run pytest
uv run uvicorn app.main:app --reload
```

## 前端

- 不使用框架、不使用建置流程。瀏覽器直接載入 `app/static/` 下的檔案。
- Tailwind 與 KaTeX 都走 CDN，版本在 HTML 內固定。
- lint：`eslint`（flat config，設定在 repo 根目錄 `eslint.config.js`，只檢查 `app/static/**/*.js`），瀏覽器環境、`sourceType: script`、`katex` 為唯讀全域。`package.json` 只放開發用的 lint 依賴（版本鎖在 `package-lock.json`），不是建置流程，瀏覽器仍直接載入原始檔。規則對應見 `CODING_STANDARDS.md` 規則 21、22、23、29，決策見 [spec 0023](specs/0023-前端引入eslint.md)。

指令：

```bash
npm ci
npm run lint                      # 等同 eslint --max-warnings=0 app/static
uv run python verify/frontend_lint.py
```

## 端到端驗證

- `verify/flow.js` 用 Playwright 開真的瀏覽器跑完整流程，並截圖到 `verify/`。
- `verify/delete_flow.py`、`verify/capture_flow.py`、`verify/library_flow.py` 是 Python 的 Playwright 腳本，分別搭配 `verify/serve_0006.py`、`verify/serve_0007.py`、`verify/serve_0008.py`（FakeSolver）起暫存伺服器。
- `verify/math_text_flow.py` 搭配 `verify/serve_0017.py`，驗證題目／答案／步驟文字的 `^` 次方排版與 `renderKatexMath` 的多位數指數補括號（先起 `serve_0017.py`，再跑 flow）。
- `verify/spec0024/flow.py` 搭配 `verify/serve_0024.py`，驗證練習紀錄的家長標記與家長報告（1440／390 px、無 console error、無橫向溢出）。
- `verify/frontend_lint.py` 跑前端 `eslint`，有違規就以非 0 結束（需先 `npm ci`）；CI 的 `frontend-lint` job 跑 `npm run lint`。
- 需要 `npm install playwright`（Python 腳本用系統 Python 的 playwright），屬於開發輔助，不是系統的一部分；`verify/` 與 `.tmp/` 不在 `ruff` 範圍。
- 每次改前端都應該跑一次，確認沒有 console error。

## 模型連線

- 後端用 `httpx` 直接呼叫 `POST {LLM_BASE_URL}/chat/completions`（`app/agent/llm_client.py`），只送 `model`、`messages`、`stream: false`；圖片用 `image_url` 的 data URL。不再使用 Pi，見 [ADR 0013](adr/0013-模型連線改走OpenAI相容API.md)。
- 設定只有三個環境變數：`LLM_BASE_URL`、`LLM_MODEL`（必填）、`LLM_API_KEY`（可空，本機服務不需要）；沒有預設值，也不在啟動時探測。常見服務的 base URL 見 [spec 0020](specs/0020-模型連線改走OpenAI相容API.md#22-設定面env)。
- 逾時預設 120 秒（`config.LLM_TIMEOUT_SECONDS`，可用同名環境變數調整，給 CPU 跑的本機慢模型）；不做 HTTP 層自動重試，驗證失敗重試一次。
- 金鑰只從環境變數讀取；本機開發填在 `.env`（已列入 `.gitignore`），不寫進程式碼、測試或版控，也不得出現在 log 與錯誤訊息。
- 測試時不呼叫真的模型：用假的 runner 與 `httpx.MockTransport`。

## 資料庫

- SQLite，檔案在 `data/boymath.db`。
- 不使用 ORM；查詢集中在 `app/db.py`。
- 建表語句集中在 `app/db.py` 的 `SCHEMA`，啟動時 `CREATE TABLE IF NOT EXISTS`。
