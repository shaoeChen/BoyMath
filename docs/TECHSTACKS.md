# 技術棧

## 總覽

| 層 | 技術 | 版本 | 套件管理 | lint | 測試 |
|---|---|---|---|---|---|
| 前端 | 原生 JavaScript | ES2022 | 無（CDN 引入） | 無（見下方說明） | 手動驗證 |
| 前端樣式 | Tailwind CSS | CDN | 無 | 無 | 手動驗證 |
| 前端數學排版 | KaTeX | 0.16.9 CDN | 無 | 無 | 手動驗證 |
| 後端 | FastAPI + uvicorn | 最新穩定版 | uv | ruff | pytest |
| 資料庫 | SQLite（標準庫 `sqlite3`） | Python 內建 | — | ruff | pytest |
| Agent | Pi | 0.84.4 | 全域安裝（npm） | — | 假的 RPC 輸出 |
| 模型 | z.ai GLM-5.3-Flash | — | — | — | — |
| Python | CPython | 3.13 | uv | — | — |

## 後端

- 套件管理：`uv`。`pyproject.toml` 鎖定版本，`uv sync` 安裝。
- lint 與格式化：`ruff check` + `ruff format`，設定寫在 `pyproject.toml`。
- 測試：`pytest`，測試放在 `tests/`。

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
- **目前沒有 lint**：MVP 階段前端只有一個頁面，規則靠 `CODING_STANDARDS.md` 的人工 review。若前端超過三個檔案，再引入 eslint（已記在 [IDEAS.md](IDEAS.md)）。

## 端到端驗證

- `verify/flow.js` 用 Playwright 開真的瀏覽器跑完整流程，並截圖到 `verify/`。
- `verify/delete_flow.py`、`verify/capture_flow.py`、`verify/library_flow.py` 是 Python 的 Playwright 腳本，分別搭配 `verify/serve_0006.py`、`verify/serve_0007.py`、`verify/serve_0008.py`（FakeSolver）起暫存伺服器。
- `verify/math_text_flow.py` 搭配 `verify/serve_0017.py`，驗證題目／答案／步驟文字的 `^` 次方排版（先起 `serve_0017.py`，再跑 flow）。
- 需要 `npm install playwright`（Python 腳本用系統 Python 的 playwright），屬於開發輔助，不是系統的一部分；`verify/` 與 `.tmp/` 不在 `ruff` 範圍。
- 每次改前端都應該跑一次，確認沒有 console error。

## Agent

- Pi 以 RPC 模式由後端以子行程啟動：`pi --mode rpc --no-session --no-tools --no-context-files --no-extensions --no-skills --offline --provider <zai-*> --model glm-5.3-flash`；只把它當成會看圖的文字模型，不讓它拿到工具或專案設定。
- 四個 z.ai 端點（global／cn × 一般／Coding Plan）都寫在 `~/.pi/agent/models.json`，對應的 Pi provider 是 `zai-global`、`zai-cn`、`zai-coding-global`、`zai-coding-cn`；啟動時用最小的 chat 請求探測，第一個能用的就快取，`GLM_BASE_URL` 有填就跳過探測。內容見 [spec 0001](specs/0001-mvp.md#24-pi-模型設定)。
- 金鑰只從環境變數 `GLM_API_KEY` 讀取；本機開發把它填在 `.env`（已列入 `.gitignore`），不寫進程式碼、測試或版控。
- 測試時不呼叫真的模型：用假的 runner、假的 RPC 事件字串與 `httpx.MockTransport` 餵給驗證層。

## 資料庫

- SQLite，檔案在 `data/boymath.db`。
- 不使用 ORM；查詢集中在 `app/db.py`。
- 建表語句集中在 `app/db.py` 的 `SCHEMA`，啟動時 `CREATE TABLE IF NOT EXISTS`。
