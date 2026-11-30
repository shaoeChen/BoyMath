# 系統與資料夾結構

## 目前狀態

spec 0001（MVP）、spec 0002（類題看解題過程）、spec 0003（教學層）、spec 0004（大分類與題型兩層）、spec 0005（大分類合併）、spec 0006（刪除題目）、spec 0007（拍題流程修正與「不要這題」）、spec 0008（題庫整理）、spec 0009（回最上面）、spec 0010（各面板的 sticky 標題列）、spec 0011（區網平板使用）都已完成。題型卡掛在「題型 pattern」，不是掛在「大分類 category」；解題輸出仍含題目思考與每拍為什麼，`math` 分數一律用 `\dfrac`。

平板透過區網使用時，`http://<電腦 IP>` 不是安全來源，`getUserMedia` 不可用，拍題改走系統相機（`input capture`）；電腦在本機 `localhost` 仍走頁內相機，見 [ADR 0007](adr/0007-區網以HTTP提供拍照走原生相機.md)。

## 資料夾

```text
BoyMath/
├── AGENTS.md                 # 必須遵守的規則與文件連結（200 行以內）
├── CLAUDE.md                 # 一行：@AGENTS.md
├── .env                      # 本機設定（GLM_API_KEY、選填 GLM_BASE_URL），不進版控
├── .gitignore                # 排除 .env、data/、.venv/ 等
├── pyproject.toml            # 依賴、ruff、pytest 設定
├── uv.lock                   # 鎖定版本
├── app/
│   ├── main.py               # FastAPI 入口、lifespan、靜態檔掛載
│   ├── config.py             # 路徑與常數（唯一的來源）
│   ├── db.py                 # SQLite 建表、migration 與所有 SQL
│   ├── schema.py             # agent 輸出契約（含 PatternGuide／Thinking）、API 模型
│   ├── deps.py               # FastAPI 依賴：資料庫連線、solver
│   ├── images.py             # 圖片落地
│   ├── agent/
│   │   ├── errors.py         # solver 的例外型別
│   │   ├── service.py        # Solver 介面、FakeSolver、PiSolver
│   │   ├── providers.py      # 四個 z.ai 端點探測與快取
│   │   ├── pi_client.py      # 起 Pi 子行程、送 prompt、讀 RPC 事件
│   │   ├── prompts.py        # 解題、題型卡、出題與類題講解的 prompt
│   │   └── recorder.py       # 包住 agent 呼叫，成敗都留 agent_call
│   ├── routers/
│   │   ├── problems.py       # POST /api/problems、PATCH /api/problems/{id}/pattern、DELETE /api/problems/{id}
│   │   ├── categories.py     # 大分類列表、詳細頁（含題型）、改名與合併
│   │   ├── patterns.py       # 題型列表、改名、搬移、題型卡生成與編輯
│   │   └── practice.py       # 練習組與類題的解題流程
│   └── static/
│       ├── index.html        # 前端版面（原型 B，含教學層）
│       ├── app.js            # 前端邏輯
│       └── app.css           # 動效與 reduced-motion
├── tests/                    # pytest
├── data/                     # 執行時產生，不進版控
│   ├── boymath.db
│   └── images/
├── docs/                     # 所有文件
├── prototypes/               # UI 原型（可丟棄）
└── verify/                   # 瀏覽器端到端驗證腳本（開發輔助）
    ├── flow.js               # 需要 npm install playwright
    └── sample.png            # 測試用圖片
```

## 執行流程

```text
瀏覽器（原生 JS + Tailwind CDN + KaTeX）
   │  fetch JSON / multipart
FastAPI ──┬── SQLite（data/boymath.db）
          └── Solver ── PiSolver（預設）── providers.resolve() ── pi --mode rpc --provider zai-* ── z.ai
                     └── FakeSolver（測試與沒有金鑰時用）
```

## 資料流

1. `POST /api/problems` 收下圖片 → `images.save_image` 落地 → `solver.solve` → `run_recorded` 寫 `agent_call` → `db.upsert_category` + `db.upsert_pattern`；題型還沒有卡時寫入 `pattern_guide` → `db.create_problem` 存 `thinking_json`、`pattern_id` 與每拍 `why` → 回 `ProblemResponse`（含 `category_name`、`pattern_name`、`pattern_guide`）。
2. 前端先顯示題型卡（標題是「大分類 / 題型」）與思考問題（答案先蓋住）；按「看解題」才逐拍揭露 `steps`，每拍顯示 `why`，演完才解鎖命名。命名卡有大分類與題型兩個欄位。題目區右上角的「不要這題」在結果一出現就能按，走第 10 步的刪除。拍題入口有兩種：頁內相機（本機 `localhost`）與平板相機／相簿（`#fileInput`、`#filePick`）；上傳前在前端把長邊縮到 2560 以內。拍題、題庫與考前衝三個面板的標題列都 sticky，捲到哪裡都能按「回上一頁」；捲超過 240 px 右邊出現「回最上面」。
3. `PATCH /api/problems/{id}/pattern` 依 `pattern_id` 或 `{category_name, pattern_name}` 改掛題型；舊題型變成 0 題時把卡複製到新題型。
4. `POST /api/practice-sets` 依 `pattern_id` 生成類題，寫 `practice_set`（`pattern_id` + `type_id`）+ `practice_item`，回傳 `pattern_guide`。
5. `GET /api/categories` 只列至少有一題的大分類，附 `pattern_count`、`problem_count`。
6. `GET /api/categories/{id}` 回大分類底下的題型（含卡）與每題的破題句／思考問題／steps（含 `why`）；0 題的題型不列。
7. `GET /api/patterns` 列出有題目的題型，供複習選題；`PATCH /api/patterns/{id}` 改名；`POST`／`PATCH /api/patterns/{id}/guide` 生成或編輯題型卡（生成時 `kind="pattern_guide"`）。
8. `POST /api/practice-sets/{id}/items/{no}/solution` 依類題文字請 agent 講解，寫一筆 `agent_call`（`kind="solve_practice"`）；步驟不落地，重播就看那筆紀錄。
9. `POST /api/categories/merge` 把來源大分類的題型與題目併到目標；同名題型合併，目標已有卡時保留目標的卡，來源大分類刪除。
10. `DELETE /api/problems/{id}` 刪除題目、`solution_step` 與 `data/images/` 的照片，寫 `app_log`；題型、大分類與題型卡保留，0 題的題型與大分類照現況從題庫隱藏。
11. `PATCH /api/categories/{id}` 改大分類名稱；只動 `problem_type.name`，撞名回 409 `category_name_taken`，寫 `app_log` `category_renamed`。
12. `POST /api/patterns/{id}/move` 把題型搬到另一個大分類；`pattern.category_id`、`problem.type_id`、`practice_set.type_id` 一起改，目標已有同名題型時合併（目標有卡優先），寫 `app_log` `pattern_moved`。
13. 題目層的「改題型」沿用 `PATCH /api/problems/{id}/pattern`，只換 `pattern_id` 與 `type_id`；舊題型的卡複製規則不變。

## 開發指令

第一次啟動前，把 `GLM_API_KEY` 填進 `.env`（`app/config.py` 啟動時會自動載入成環境變數）。`GLM_BASE_URL` 可以留空（啟動時自動探測四個端點），或填 `global`、`cn`、`coding-global`、`coding-cn` 其中一個，也可以用完整 URL 指定。Pi 用 npm 全域安裝；`models.json` 放在 `~/.pi/agent/models.json`，四個 z.ai provider 的內容見 [spec 0001 §2.4](specs/0001-mvp.md#24-pi-模型設定)，這是本機設定、不進版控。

```bash
uv sync
uv run uvicorn app.main:app --reload
uv run pytest
uv run ruff check .
uv run ruff format --check .
```
