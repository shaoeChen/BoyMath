# 技術棧

## 總覽

| 層 | 技術 | 版本 | 套件管理 | lint | 測試 |
|---|---|---|---|---|---|
| 前端 | 原生 JavaScript | ES2022 | 無（CDN 引入）；lint 工具用 npm | eslint 9（flat config） | 手動驗證 |
| 前端樣式 | Tailwind CSS | CDN | 無 | 無 | 手動驗證 |
| 前端數學排版 | KaTeX | 0.16.9 CDN | 無 | 無 | 手動驗證 |
| 後端 | FastAPI + uvicorn | 最新穩定版 | uv | ruff、pyright | pytest |
| 資料庫 | SQLite（標準庫 `sqlite3`） | Python 內建 | — | ruff | pytest |
| 模型連線 | 任何 OpenAI Chat Completions 相容服務（`httpx` 直接呼叫） | — | — | — | `httpx.MockTransport` |
| Python | CPython | 3.13 | uv | — | — |

## 後端

- 套件管理：`uv`。`pyproject.toml` 鎖定版本，`uv sync` 安裝。
- lint 與格式化：`ruff check` + `ruff format`，設定寫在 `pyproject.toml`。
- 型別檢查：`pyright`，設定寫在 `pyproject.toml` 的 `[tool.pyright]`，只檢查 `app/` 與 `scripts/`（`tests/`、`verify/`、`prototypes/` 不檢查，見 [spec 0033](specs/0033-pyright型別檢查納入CI.md)）。
- 測試：`pytest`，測試放在 `tests/`。
- 簡繁轉換：`opencc`（官方 OpenCC 的 Python 綁定，Apache-2.0，附預編譯 wheel 與字典）。模型回覆與名稱比對用 `s2tw` 加「簡體證據」判斷，不用 `s2twp`（會改寫正體用詞），理由見 [spec 0029](specs/0029-模型簡體字轉正體.md)。升級後若 `tests/test_traditional.py` 的字表比對失敗，要重抄 `app/traditional.py` 的 `SHARED_CHARS`。

指令：

```bash
uv sync
uv run ruff check .
uv run ruff format --check .
uv run pyright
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

`verify/` 是開發輔助，不是系統的一部分；這裡是所有驗證腳本與 port 的唯一清單。Python 驗證腳本與假伺服器都用 `uv run python` 跑（`playwright` 已在 dev 依賴，不需要 `npm install playwright`）；`verify/spec*/flow.py` 是各 spec 之後補的專屬驗證。

| 驗證腳本 | 搭配的伺服器 | Port | 驗什麼 |
|---|---|---|---|
| `verify/delete_flow.py` | `verify/serve_0006.py` | 8125 | 刪除題目 |
| `verify/capture_flow.py` | `verify/serve_0007.py` | 8127 | 拍題流程（存第二題、不要這題） |
| `verify/library_flow.py` | `verify/serve_0008.py` | 8128 | 題庫整理（改名、搬題型、改題型） |
| `verify/backtotop_flow.py`、`verify/back_flow.py` | `verify/serve_0009.py` | 8126 | 回最上面與 sticky 標題列；平板返回鍵回到首頁（一個面板一筆歷史、不導頁、重新整理不還原面板） |
| `verify/spec0014/flow.py` | `verify/spec0014/serve.py` | 8011 | 考前複習面板、手機兩步、命名卡 |
| `verify/lan_flow.py` | `verify/serve_0011.py` | 8111（**綁 `0.0.0.0`，用區網 IP 開頁面**） | 區網平板行為（非安全來源引導、縮圖、連點只建一題） |
| `verify/bundle_flow.py` | `verify/serve_0012.py` | 8112 | 分享包下載、匯入、重複匯入跳過、壞檔 |
| `verify/tts_flow.py` | `verify/serve_0013.py` | 假 TTS 8131；app 8133（`--no-tts` 時 8134） | 朗讀（每拍「聽」、「全部念」中途可停、類題「全部念」、TTS 沒開時按鈕隱藏） |
| `verify/math_text_flow.py` | `verify/serve_0017.py` | 8129 | 題目／答案／步驟文字的 `^` 次方排版與 `renderKatexMath` 的多位數指數補括號 |
| `verify/spec0024/flow.py` | `verify/serve_0024.py` | 8130 | 練習紀錄的家長標記與家長報告（1440／390 px） |
| `verify/spec0025/flow.py` | `verify/spec0025/serve_0025.py` | 8136 | 幾何題配圖（1440／390 px） |
| `verify/import_history_flow.py` | `verify/serve_0032.py` | 8135 | 匯入紀錄與批次復原 |
| `verify/pattern_map_flow.py` | `verify/serve_0034.py` | 8137 | 題型地圖、驗收當下的星星慶祝（1440／390 px、減少動態效果） |
| （無 flow，人工在瀏覽器驗） | `verify/serve_0030.py` | 8132（**綁 `0.0.0.0`**，供遠端／平板驗） | 解題步驟多位數指數顯示 |
| `verify/flow.js` | — | — | 最早的拍題／題庫流程截圖（Node Playwright；需另裝） |
| `verify/frontend_lint.py` | — | — | 跑前端 `eslint`（需先 `npm ci`；CI 的 `frontend-lint` job 跑 `npm run lint`） |

規則（見 `CODING_STANDARDS.md` 規則 31–33）：新開的 flow 與伺服器要登記到上表；`verify/serve_*.py` 的 port 不得重複（`tests/test_docs.py` 有測試鎖住）；需要背景伺服器時用實際 PID 關閉，不要用 `pkill -f` 抓字串（會連自己的 shell 一起殺）；專案 `ruff` 排除 `verify/`，但編輯器會檢查，新開或改動的 `verify/*.py` 檔頭放 `# ruff: noqa`。每次改前端都應該跑一次相關 flow，確認沒有 console error。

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
