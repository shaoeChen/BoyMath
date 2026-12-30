# 系統與資料夾結構

## 目前狀態

spec 0001（MVP）、spec 0002（類題看解題過程）、spec 0003（教學層）、spec 0004（大分類與題型兩層）、spec 0005（大分類合併）、spec 0006（刪除題目）、spec 0007（拍題流程修正與「不要這題」）、spec 0008（題庫整理）、spec 0009（回最上面）、spec 0010（各面板的 sticky 標題列）、spec 0011（區網平板使用）、spec 0012（分享包）、spec 0013（朗讀）、spec 0014（考前複習選題與出題紀錄）、spec 0015（題型收斂與題型合併）、spec 0016（拍題命名防發散）、spec 0017（次方記法顯示修正）、spec 0018（練習紀錄與驗收）、spec 0020（模型連線改走 OpenAI 相容 API）、spec 0021（考前複習多選題型與考卷列印，見 [ADR 0014](adr/0014-多題型練習組與類題歸屬.md)）、spec 0022（模型呼叫序列化，見 [ADR 0015](adr/0015-模型呼叫的併發策略.md)）、spec 0023（前端引入 eslint）、spec 0024（家長報告書，見 [ADR 0016](adr/0016-練習紀錄加重寫次數與需要協助.md)）、spec 0025（幾何題配圖，見 [ADR 0017](adr/0017-題目配圖資料與前端渲染.md)）、spec 0026（類題出題接地於題型範例）、spec 0027（圖與數字比例一致驗證）、spec 0028（類題匯出分享包）、spec 0031（平板返回鍵回到首頁）、spec 0032（匯入紀錄與批次復原，見 [ADR 0018](adr/0018-匯入紀錄與批次復原.md)）、spec 0033（pyright 型別檢查納入 CI）都已完成。spec 0019（開源釋出）進行中：MIT 授權、英文 README 與 GitHub 社群檔案已就位，待收尾與 release 確認（[spec 0019](specs/0019-開源釋出.md)）。模型呼叫不再經過 Pi，改由 `app/agent/llm_client.py` 直接打 `LLM_BASE_URL`（[ADR 0013](adr/0013-模型連線改走OpenAI相容API.md)）；整個 app 共用一個 `LlmSolver`，所有模型呼叫經同一個 semaphore，同一時間最多 `LLM_MAX_CONCURRENT_CALLS`（預設 1）支（[ADR 0015](adr/0015-模型呼叫的併發策略.md)）。題型卡掛在「題型 pattern」，不是掛在「大分類 category」；解題輸出仍含題目思考與每拍為什麼，`math` 分數一律用 `\dfrac`。

朗讀（TTS）走後端代理：TTS 服務（Docker 的 Kokoro）只綁 `127.0.0.1`，瀏覽器一律打 `POST /api/speech`，由 `app/speech.py` 轉過去；`.env` 沒設 `TTS_BASE_URL` 時「聽」與「全部念」不顯示，見 [spec 0013](specs/0013-朗讀.md)。

分享包是純文字 JSON（大分類或題型），不帶照片；匯入的題目 `image_path` 是空字串，前端本來就沒有顯示存下來的照片，所以看不出差別，見 [ADR 0008](adr/0008-分享包格式與匯入合併.md)。

平板透過區網使用時，`http://<電腦 IP>` 不是安全來源，`getUserMedia` 不可用，拍題改走系統相機（`input capture`）；電腦在本機 `localhost` 仍走頁內相機，見 [ADR 0007](adr/0007-區網以HTTP提供拍照走原生相機.md)。

## 資料夾

```text
BoyMath/
├── AGENTS.md                 # 必須遵守的規則與文件連結（200 行以內）
├── CLAUDE.md                 # 一行：@AGENTS.md
├── README.md                 # 英文門面：安裝、設定、使用流程、疑難排解
├── README.zh-TW.md           # 正體中文版 README
├── LICENSE                   # MIT
├── CONTRIBUTING.md           # 貢獻指南（英文）
├── SECURITY.md               # 安全性回報（英文）
├── CODE_OF_CONDUCT.md        # 行為準則（英文；採用 Contributor Covenant 2.1）
├── CHANGELOG.md              # 版本紀錄（Keep a Changelog）
├── .env.example              # .env 範本（只有鍵與註解，沒有值）
├── .gitignore                # 排除 .env、data/、logs/、.venv/ 等
├── .gitattributes            # 換行與二進位檔規則
├── .github/                  # CI、issue 表單、PR 模板
├── pyproject.toml            # 依賴、ruff、pyright、pytest 設定
├── uv.lock                   # 鎖定版本
├── package.json              # 只放前端 lint 的開發依賴（eslint），不是建置流程
├── package-lock.json         # eslint 鎖定版本
├── eslint.config.js          # 前端 eslint 設定（規則 21、22、23、29）
├── app/
│   ├── main.py               # FastAPI 入口、lifespan、靜態檔掛載
│   ├── config.py             # 路徑與常數（唯一的來源）
│   ├── db.py                 # SQLite 建表、migration 與所有 SQL
│   ├── schema.py             # agent 輸出契約（含 PatternGuide／Thinking）、API 模型
│   ├── topics.py             # 主題／題型解析：正規化（含簡體轉正體）、alias、模糊收斂，對不到進「其他」
│   ├── traditional.py        # 簡體轉台灣正體：只轉含簡體專用字的子句，正體一字不動（spec 0029）
│   ├── deps.py               # FastAPI 依賴：資料庫連線、整個 app 共用的 solver
│   ├── images.py             # 圖片落地
│   ├── bundle.py             # 分享包：序列化、解析與匯入資料轉換
│   ├── speech.py             # 朗讀（TTS）客戶端：代理呼叫、健康檢查與記憶體快取
│   ├── report.py             # 家長報告：週界、報告事實、禁用詞與週報檢查
│   ├── figure.py             # 題目配圖：shoelace 面積、edge_labels 周長與比例尺一致性、sympy 答案比對
│   ├── agent/
│   │   ├── errors.py         # solver 的例外型別
│   │   ├── service.py        # Solver 介面、FakeSolver、LlmSolver（全域序列化模型呼叫）
│   │   ├── llm_client.py     # 模型連線：OpenAI 相容 Chat Completions 呼叫與錯誤分類
│   │   ├── prompts.py        # 解題、題型卡、出題與類題講解的 prompt
│   │   └── recorder.py       # 包住 agent 呼叫，成敗都留 agent_call
│   ├── routers/
│   │   ├── problems.py       # POST /api/problems、PATCH /api/problems/{id}/pattern、DELETE /api/problems/{id}
│   │   ├── categories.py     # 大分類列表、詳細頁（含題型）、建立、改名與合併
│   │   ├── patterns.py       # 題型列表（含出題統計）、改名、搬移、題型卡生成與編輯
│   │   ├── practice.py       # 練習組、類題解題流程、練習紀錄驗收、重寫次數與需要協助
│   │   ├── bundles.py        # 分享包匯出與匯入、匯入批次列表與批次復原
│   │   ├── reports.py        # GET／POST /api/reports/weekly（家長報告）
│   │   └── speech.py         # POST /api/speech、GET /api/speech/available
│   └── static/
│       ├── index.html        # 前端版面（主題 tabs＋多選題型卡片＋「全選本類」＋固定動作列＋專用列印容器 #printSheet）
│       ├── app.js            # 前端邏輯（含防暴雷揭示、練習紀錄與 HTML 列印考卷）
│       ├── figure.js         # 題目配圖渲染：inline SVG、主題色變數、直角記號與 hatch pattern
│       └── app.css           # 設計 token、面板、複習／命名卡樣式、@media print 雙欄考卷與 reduced-motion
├── tests/                    # pytest
├── data/                     # 執行時產生，不進版控
│   ├── boymath.db
│   └── images/
├── docs/                     # 所有文件
├── prototypes/               # UI 原型（可丟棄）
└── verify/                   # 瀏覽器端到端驗證腳本（開發輔助）
    ├── flow.js               # 需要 npm install playwright
    ├── frontend_lint.py      # 跑前端 eslint（需先 npm ci）
    ├── sample.png            # 測試用圖片
    ├── spec0014/             # 複習選題、命名卡與合併後驗收（Playwright＋FakeSolver）
    ├── spec0024/             # 家長標記與家長報告（搭配 serve_0024.py）
    └── spec0025/             # 幾何題配圖（搭配 serve_0025.py）
```

## 執行流程

```text
瀏覽器（原生 JS + Tailwind CDN + KaTeX）
   │  fetch JSON / multipart
FastAPI ──┬── SQLite（data/boymath.db）
          └── Solver ── LlmSolver（預設；全域 semaphore，一次一支）── llm_client.chat() ── POST {LLM_BASE_URL}/chat/completions ── 任何 OpenAI 相容服務
                     └── FakeSolver（測試與沒有金鑰時用）
```

## 資料流

1. `POST /api/problems` 收下圖片 → `images.save_image` 落地 → `topics.known_categories` 讀題庫既有的大分類與題型 → `solver.solve`（prompt 注入既有名稱清單，命名優先沿用；模型回覆在解析前由 `traditional.to_traditional` 轉成台灣正體）→ `run_recorded` 寫 `agent_call` → `topics.resolve_category` + `topics.resolve_pattern`（對不到的主題進「其他」；完全同名／正規化同名（含簡繁不同）的題型重用，簡繁重複時優先正體那個，不自動建立新大分類）；題型還沒有卡時寫入 `pattern_guide` → `db.create_problem` 存 `thinking_json`、`pattern_id` 與每拍 `why` → 回 `ProblemResponse`（含 `category_name`、`pattern_name`、`pattern_guide`）。
2. 前端先顯示題型卡（標題是「大分類 / 題型」）與思考問題（答案先蓋住）；按「看解題」才逐拍揭露 `steps`，每拍顯示 `why`，演完才解鎖命名。命名卡是大分類 select＋題型 datalist／chips；同名走既有題型，新名建立新題型，也可當場「＋ 新增主題」。題目區右上角的「不要這題」在結果一出現就能按，走第 10 步的刪除。拍題入口有兩種：頁內相機（本機 `localhost`）與平板相機／相簿（`#fileInput`、`#filePick`）；上傳前在前端把長邊縮到 2560 以內。拍題、題庫與考前衝三個面板的標題列都 sticky，捲到哪裡都能按「回上一頁」；捲超過 240 px 右邊出現「回最上面」。面板開著時按平板返回鍵、面板內「回上一頁」或 Escape 都是一筆瀏覽器歷史（`pushState`／`popstate`），關閉面板回到首頁；不逐層返回面板內階段，首頁不攔返回鍵，重新整理不還原面板（[spec 0031](specs/0031-平板返回鍵回到首頁.md)）。
3. `PATCH /api/problems/{id}/pattern` 依 `pattern_id` 或名稱改掛題型；名稱走 `topics.resolve_*`；舊題型變成 0 題時把卡複製到新題型。
4. `POST /api/practice-sets` 支援 `pattern_ids`（亦向下相容 `pattern_id`）與總題數 `count`（上限 20 題）：平均分配各題型配額（選超過 `count` 時隨機抽樣各出 1 題），依序逐題（每次 1 題）呼叫 `solver.generate_practice`，並帶入該題型的原始範例題目（`db.list_problems_by_pattern` 取前 `PRACTICE_PROMPT_MAX_EXAMPLES = 2` 題的題目文字與答案）與題型卡（`guide_json`），讓類題沿用範例的題型結構與問法（見 [spec 0026](specs/0026-類題出題接地於題型範例.md)）；不平行，避免 `api.z.ai` 等服務因並發限流回 429；跨請求另由 `LlmSolver` 的全域 semaphore 序列化，見 [ADR 0015](adr/0015-模型呼叫的併發策略.md)，單題失敗自動重試一次（重試仍失敗整批報錯不存殘缺組）。全部成功後，多題型隨機洗牌重編題號，寫入 `practice_set`（單題型保留 `pattern_id`／`type_id`；多題型 `pattern_id` 為 `NULL`，同大分類填 `type_id`、跨大分類 `type_id` 為 `NULL`）與 `practice_item`（每題寫入自己的 `pattern_id`），並回傳 `pattern_guides` 供多題型防暴雷按需揭示題型卡；結果頁與練習紀錄均支援 `window.print()` 雙欄留白考卷列印與選配解答分頁。
5. `GET /api/categories` 預設只列至少有一題的大分類，附 `pattern_count`、`problem_count`；`?include_empty=true` 連 0 題的主題一起回，供命名卡使用。
6. `GET /api/categories/{id}` 回大分類底下的題型（含卡）與每題的破題句／思考問題／steps（含 `why`）；0 題的題型不列。
7. `GET /api/patterns` 列出題型供複習選題；預設只回有題目的，附 `practice_set_count`（`COUNT(DISTINCT practice_set_id)`）、`last_generated_at`、`generated_today_count`、`accepted_count`、`last_accepted_at`，全部依 `practice_item.pattern_id` 即時聚合（見 [ADR 0011](adr/0011-練習驗收.md)、[ADR 0014](adr/0014-多題型練習組與類題歸屬.md)）；`?include_empty=true&category_id=` 供命名卡列出某主題全部題型。`PATCH /api/patterns/{id}` 改名；`POST`／`PATCH /api/patterns/{id}/guide` 生成或編輯題型卡（生成時 `kind="pattern_guide"`）。
8. `POST /api/practice-sets/{id}/items/{no}/solution` 依類題文字請 agent 講解，寫一筆 `agent_call`（`kind="solve_practice"`）；步驟不落地，重播就看那筆紀錄。練習紀錄與驗收在同一支 router：`GET /api/practice-sets` 依 `created_at` 倒序回練習組（`limit` 預設 50、上限 200），內嵌 items（含每題 `pattern_id`、`pattern_name`、`category_name`，不含步驟）與 `pattern_guides`；`POST /api/practice-sets/{id}/items/{no}/accept` toggle `practice_item.accepted_at`（驗收＝家長核對通過，見 [ADR 0011](adr/0011-練習驗收.md)）。
9. `POST /api/categories/merge` 把來源大分類的題型與題目併到目標；同名題型合併，目標已有卡時保留目標的卡，來源大分類刪除，並同步更新 `practice_item.pattern_id` 與多題型練習組的 `practice_set.type_id`。
10. `DELETE /api/problems/{id}` 刪除題目、`solution_step` 與 `data/images/` 的照片，寫 `app_log`；題型、大分類與題型卡保留，0 題的題型與大分類照現況從題庫隱藏。
11. `PATCH /api/categories/{id}` 改大分類名稱；只動 `problem_type.name`，撞名回 409 `category_name_taken`，寫 `app_log` `category_renamed`。
12. `POST /api/patterns/{id}/move` 把題型搬到另一個大分類；`pattern.category_id`、`problem.type_id`、單題型 `practice_set.type_id` 與多題型 `practice_set.type_id` 一起重算更新，目標已有同名題型時合併（同步更新 `practice_item.pattern_id`，目標有卡優先），寫 `app_log` `pattern_moved`。`POST /api/patterns/merge` 合併同大分類下的題型時亦同步更新 `practice_item.pattern_id`。
13. 題目層的「改題型」沿用 `PATCH /api/problems/{id}/pattern`，只換 `pattern_id` 與 `type_id`；舊題型的卡複製規則不變。
14. `GET /api/export?category_id=`（或 `?pattern_id=`、`?practice_set_id=`）把一個大分類／題型／練習組組成分享包：只帶有題目的題型，題型卡與思考層壞掉就當成沒有，回 `application/json` 加 `Content-Disposition: attachment`；不寫 `app_log`。
15. `POST /api/import` 讀分享包（上限 8 MB）→ `bundle.parse_bundle` 驗證 `format`／`format_version`／欄位 → `bundle.to_import_payload` 轉純資料 → `db.import_bundle` 單一 transaction 寫入（同名合併、卡既有優先、`problem_text` 相同跳過、`image_path` 空字串），同時建一筆 `import_batch`（檔名與摘要）並把新增題目掛上 `problem.import_batch_id`（失敗整包回滾、不留批次）→ 回摘要並寫 `app_log` `bundle_imported`。
16. `POST /api/speech` 收到一拍的觀念說明 → `speech.service.synthesize` 查記憶體快取，沒命中就轉 `TTS_BASE_URL/v1/audio/speech`（OpenAI 相容 JSON）→ 回音訊位元組（content-type 照服務回傳轉發）；服務連不到回 503 `tts_unavailable`、回非音訊回 502 `tts_error`，都寫 `app_log` `tts_failed`。`GET /api/speech/available` 查 TTS 的 `/health`（結果快取 60 秒），前端據此決定畫不畫「聽」與「全部念」。
17. `POST /api/categories` body `{name}` 建立空主題（命名卡「＋ 新增主題」用）；同名回 409 `category_name_taken`，成功寫 `app_log` `category_created`。
18. `POST /api/practice-sets/{id}/items/{no}/redo` body `{delta: 1 | -1}` 加減 `practice_item.redo_count`（最低 0）；`POST …/assist` 切換 `practice_item.assisted`。兩者與驗收獨立、不寫 `app_log`（見 [ADR 0016](adr/0016-練習紀錄加重寫次數與需要協助.md)）。
19. `GET /api/import-batches`（新到舊、`limit` 1–200）回匯入批次與目前還在題庫的 `remaining`；`POST /api/import-batches/{id}/revert` 在同一個 transaction 刪掉該批次還在題庫的題目與 `solution_step`、標記 `reverted_at`、寫 `app_log` `import_reverted`（題型、大分類與題型卡保留；改過題型仍算該批；404 `import_batch_not_found`、409 `import_batch_already_reverted`）。題庫面板工具列的「匯入紀錄」列出批次與「批次復原」（confirm 覆蓋層）。見 [spec 0032](specs/0032-匯入紀錄與批次復原.md)。
20. `GET /api/reports/weekly?week_start=`（省略＝本週，週一到週日、伺服器本機時區）→ `report.build_report_facts` 從 `db.list_report_items`／`db.list_report_patterns` 即時算報告事實（只有題型名、大分類名與整數，不含題目文字與答案；題型覆蓋算到該週週日）→ 有 `parent_report` 存檔就回存檔並比對事實（不比 `as_of` 與下一步）標 `stale`；沒有活動回固定文字「這週沒有練習紀錄」。`POST /api/reports/weekly` 有活動才呼叫 `solver.generate_parent_report`（`kind="parent_report"`，經共用 semaphore；`report_problems` 檢查句數、條數、名稱與 `BANNED_REPORT_TERMS`，不合格帶錯誤重試一次）→ 存檔覆蓋同一週 → 回同 GET 的格式。週起點不合法回 422 `invalid_week`，模型錯誤沿用 503 `llm_not_configured`、502 `agent_failed`；失敗時不產生模板報告，前端只顯示錯誤與題型覆蓋。見 [spec 0024](specs/0024-家長報告書.md)。
21. 題型地圖（[spec 0034](specs/0034-題型地圖.md)）：`GET /api/patterns` 附 `accepted_set_count`（有驗收類題的 `COUNT(DISTINCT practice_set_id)`），前端以 `STAR_THRESHOLDS` 換算星等，不落地。`POST /api/practice-sets/{id}/items/{no}/accept` 回應附 `pattern_name`、`accepted_set_count`、`completed_new_set`（來自 `db.get_accept_progress`），前端據此決定要不要慶祝。

## 開發指令

第一次啟動前，在 `.env` 填好模型連線：`LLM_BASE_URL`、`LLM_MODEL`（必填）與 `LLM_API_KEY`（本機服務可空），`app/config.py` 啟動時會載入。拍題需要吃圖片的模型。常見服務的寫法見 README 與 [spec 0020 §2.2](specs/0020-模型連線改走OpenAI相容API.md#22-設定面env)。

```bash
uv sync
uv run uvicorn app.main:app --reload
uv run pytest
uv run ruff check .
uv run ruff format --check .
```
