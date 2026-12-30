# 已完成工作

## spec 0034：題型地圖

- 完成日期：2026-12-30
- 來源：[spec 0034：題型地圖](specs/0034-題型地圖.md)（源自 `IDEAS.md`「題型技能樹」，owner 試用三版原型後選 A 星星卡並核准 spec）
- 相關決策：無新增 ADR（星等即時算出、不落地，可逆）

### 內容摘要

- 後端：`PatternSummary.accepted_set_count`；驗收回應新增 `pattern_name`、`accepted_set_count`、`completed_new_set`；`db.get_accept_progress`。不改資料表。
- 前端：題庫面板新增「題型地圖」階段；首頁「你目前的樣子」新增星星總數卡片，可直接打開地圖；練習紀錄驗收完成第 1、3、6 組時顯示星星慶祝，其他組顯示 toast。
- 文件：`GLOSSARY.md` 新增「題型地圖」「完成組數」「星等」；更新 `STRUCTURE.md`、`TECHSTACKS.md`、兩份 README、`CHANGELOG.md`。

### 最終驗證

- pytest 427 passed（新增 8 個，`tests/test_pattern_map.py`）；`ruff check`、`ruff format --check`、`pyright`、`npm run lint` 全過。
- `verify/pattern_map_flow.py` 全過（1440／390 px、減少動態效果、返回鍵、Escape、空狀態與載入失敗）；截圖在 `verify/spec0034/`。

## spec 0033：pyright 型別檢查納入 CI

- 完成日期：2026-12-30
- 來源：[spec 0033：pyright 型別檢查納入 CI](specs/0033-pyright型別檢查納入CI.md)（源自 `IDEAS.md`，owner 選定檢查範圍為 `app` 與 `scripts`）
- 相關決策：無新增 ADR（開發工具與 CI 設定，可逆）

### 內容摘要

- `pyproject.toml`：dev 依賴新增 `pyright>=1.1.414`；新增 `[tool.pyright]`（`include = ["app", "scripts"]`、排除 `.venv`／`data`／`node_modules`／`prototypes`／`verify`／`tests`、`pythonVersion = "3.13"`、`typeCheckingMode = "standard"`）。`uv.lock` 更新。
- `.github/workflows/ci.yml`：`test` job 新增 `Type check` 步驟（`uv run pyright`），在格式檢查之後、測試之前，Ubuntu 與 Windows 都跑。
- `tests/test_docs.py`：新增 `test_pyright_is_wired_into_dev_and_ci`，鎖住 dev 依賴、`[tool.pyright]` 的 `include` 與 CI 的 `uv run pyright`。
- 文件：spec 0033、`TECHSTACKS.md`、`CODING_STANDARDS.md`（規則 35）、`STRUCTURE.md`、`README.md`、`README.zh-TW.md`、`CONTRIBUTING.md`、`CHANGELOG.md`、`PROGRESS.md` 清空、`IDEAS.md` 移除本項。

### 最終驗證

- `uv run pyright`、`uv run pyright app`、`uv run pyright scripts`：0 errors、0 warnings。
- `uv run pytest -q`：419 passed；`uv run ruff check .`、`uv run ruff format --check .`、`npm run lint` 全過。
- 未實際觸發 GitHub Actions，CI YAML 以人工檢視與 `test_pyright_is_wired_into_dev_and_ci` 確認。

## spec 0032：匯入紀錄與批次復原

- 完成日期：2026-12-30
- 來源：[spec 0032：匯入紀錄與批次復原](specs/0032-匯入紀錄與批次復原.md)（源自 `IDEAS.md`「匯入紀錄與批次復原」，owner 2026-12-30 選第 4 項，核准 Q1–Q5 建議與新詞「匯入批次 import_batch」「批次復原 import_revert」，試用原型變體 A 後回覆「ok」）
- 相關決策：[ADR 0018：匯入紀錄與批次復原](adr/0018-匯入紀錄與批次復原.md)

### 內容摘要

- `app/db.py`：新增 `import_batch` 資料表（檔名、時間、五個摘要計數、`reverted_at`）與 `problem.import_batch_id`（可 NULL 外鍵，`_add_column_if_missing` migration）；`import_bundle` 在同一 transaction 內建批次、把新增題目掛上批次、寫回摘要（失敗回滾不留批次）；新增 `list_import_batches`（附 `remaining`）、`get_import_batch`、`revert_import_batch`（刪題目與 `solution_step`、寫 `reverted_at`，回傳刪除題數與圖片路徑；題型、大分類與題型卡保留）。
- `app/schema.py`：`ImportBatch`、`ImportRevertSummary`；`ImportSummary` 不變。
- `app/routers/bundles.py`：`POST /api/import` 傳入清理後的檔名（去目錄、strip、截 200 字、空字串 NULL）；新增 `GET /api/import-batches?limit=`（1–200，新到舊）與 `POST /api/import-batches/{batch_id}/revert`（404 `import_batch_not_found`、409 `import_batch_already_reverted`、200 `problems_deleted`；寫 `app_log` `import_reverted`；刪圖失敗沿用 `image_delete_failed`）。
- `app/static/index.html`／`app/static/app.js`：題庫面板拆成 `#libraryHome` 與 `#importHistory` 兩階段；工具列新增「匯入紀錄」按鈕（附筆數 `#importHistoryCount`）；批次卡顯示時間、檔名、摘要、狀態徽章（可復原／已復原／沒有題目了／沒有可復原的題目）、剩餘題數說明與「批次復原」按鈕；confirm 覆蓋層 `#revertConfirm`（取消／確認、點背景或 Escape 關閉且不關面板、送出中停用、連點只送一次）；新增 `REASONS` 兩條；`app.js?v=20261230-1`。
- 附帶修正（型別檢查擋下的既有問題）：`app/report.py` `_last_active` 明確過濾 `day is not None`；`verify/spec0014/merge.py` 的 `counts` 回傳型別改 `dict[str, Any]` 並整理常數／docstring。
- 新增測試 `tests/test_import_batches.py`（20 個）；新增 `verify/serve_0032.py`（port 8135）與 `verify/import_history_flow.py`；截圖 `verify/spec0032/`。
- 文件：spec 0032、ADR 0018、`GLOSSARY.md`（匯入批次 import_batch、批次復原 import_revert）、`STRUCTURE.md`（目前狀態、router 說明、資料流第 15 步與新增第 19 步）、`README.md`／`README.zh-TW.md`、`CHANGELOG.md`、`PROGRESS.md` 清空。

### 最終驗證

- `uv run pytest -q`：415 passed（含新增 20 個）；`uv run ruff check .`、`uv run ruff format --check .`、`npm run lint` 全過。
- `verify/import_history_flow.py`（搭配 `verify/serve_0032.py`、FakeSolver）：匯入、開匯入紀錄、取消不送、批次復原、已復原、重複匯入 0 新增、手動刪一題後的剩餘題數、再復原、390 px 無橫向溢出、console 無 error，全過。
- 未在真實題庫上跑批次復原（測試與 verify 用暫存 DB 與自製分享包）。

## spec 0031：平板返回鍵回到首頁（關閉面板）

- 完成日期：2026-12-29（本機驗證通過；平板實測待 owner 回報）
- 來源：[spec 0031：平板返回鍵回到首頁（關閉面板）](specs/0031-平板返回鍵回到首頁.md)（owner 2026-12-29 回報平板上按返回就跳出網頁，確認「返回鍵就是回到首頁而已」並回覆「照草案」）
- 相關決策：無新增 ADR（純前端可逆的介面行為）；`GLOSSARY.md` 新增「面板 panel」「返回鍵 back」兩個詞彙。

### 內容摘要

- `app/static/app.js`：`openPanel` 拆成 `showPanel`（畫面與載入）加 `history.pushState({ panel: name }, '')`；`popstate` 統一處理：`event.state.panel` 有值（按前進回到面板）就 `showPanel`，沒有值（按返回回到首頁）就 `closePanel`；面板內「回上一頁」與 Escape 改走 `requestClosePanel()` → `history.back()`，與返回鍵共用同一筆歷史。`openPanelElement()` 取代原本 inline 找開著面板的寫法。
- 載入時若 `history.state.panel` 有殘留就 `history.replaceState(null, '')`：重新整理一律停在首頁，也避免從別的面板返回時退到那筆殘留 state 而重開舊面板（`verify/capture_flow.py` 的「重新整理後開題庫再 Escape」一開始就抓到這個 bug）。
- 行為：返回鍵、面板內「回上一頁」、Escape 三者都是關閉面板回首頁；不逐層返回面板內階段（題庫大分類詳細、複習練習結果）；首頁不攔返回鍵（不壓空白歷史項目）；不改網址、不還原面板（out of scope）。
- `app/static/index.html` 的 `app.js?v=` 跳號為 `20261229-1`。
- 新增 `verify/back_flow.py`（搭配 `verify/serve_0009.py`）；截圖 `verify/spec0031/01-home-after-back.png`。
- 文件：spec 0031、`GLOSSARY.md`（新增詞彙）、`STRUCTURE.md`、`CHANGELOG.md`、`README.zh-TW.md` 與 `README.md` 驗證列表。

### 最終驗證

- `verify/back_flow.py` 全過（首頁不 push 歷史、三個面板返回鍵關閉面板不導頁、開著面板時重新整理停在首頁並清掉殘留 state、面板內按鈕與 Escape 不殘留歷史、前進重開面板、返回關閉時停相機、390 px 無溢出無 console error）。
- 回歸：`verify/backtotop_flow.py`、`verify/capture_flow.py` 全過。
- `uv run pytest -q`：395 passed；`uv run ruff check .`、`uv run ruff format --check .`、`npm run lint` 全過。

## spec 0030：解題步驟 `math` 的多位數指數顯示修正

- 完成日期：2026-12-29（使用者遠端驗收通過）
- 來源：[spec 0030：解題步驟 `math` 的多位數指數顯示修正](specs/0030-解題步驟次方顯示修正.md)（使用者回報：指數律例題出現 `2^100`，正確應是 `2^{100}`）
- 相關決策：無新增 ADR（顯示層修正，可逆、不動資料）

### 內容摘要

- 根因：`app/static/app.js` 的 `braceExponents` 只在 `renderMath` 被呼叫；`renderStepList`（`app/static/app.js:936`）與 `renderSteps`（`app/static/app.js:971`）直接把 `step.math` 交給 `katex.render`，未補大括號的多位數指數被排成 `2¹00`。
- `app/static/app.js` 新增 `renderKatexMath(text, node, options)`：先 `braceExponents` 再 `katex.render(..., { throwOnError: false, ...options })`；三處呼叫點（`renderMath`、`renderStepList`、`renderSteps`）改走它，`renderStepList` 維持 display mode。
- `eslint.config.js` 新增規則 30（`no-restricted-syntax`）：`katex.render`／`katex.renderToString` 參數裡沒有 `braceExponents(...)` 就報錯；`docs/CODING_STANDARDS.md` 補規則 30。
- `verify/math_text_flow.py`：`PROBLEM.steps` 加 `math: "2^100"`，新增 `check_katex_exponents` 驗證 `renderKatexMath` 的註解與 `<msup>` 指數，畫面檢查 KaTeX 算式數改 3、確認註解為 `2^{100}`。
- `app/static/index.html` 的 `app.js?v=` 跳號為 `20261228-1`；`CHANGELOG.md`、`TECHSTACKS.md` 同步。
- 不改 prompt、資料庫與歷史資料（顯示層修正同時涵蓋）；是否在 prompt 要求多位數指數加大括號待使用者決定。

### 最終驗證

- `uv run pytest -q`：393 passed；`uv run ruff check .`、`uv run ruff format --check .`、`npm run lint` 全過。
- `verify/math_text_flow.py`（搭配 `verify/serve_0017.py`）：8 種記法、5 種 `renderKatexMath` 算式、畫面 21 個上標／3 個 KaTeX 算式全過，無 console error。

## spec 0029：模型回傳簡體字時轉成台灣正體

- 完成日期：2026-12-17（已實作、待指揮官驗收與 owner 同意後提交）
- 來源：[spec 0029：模型回傳簡體字時轉成台灣正體](specs/0029-模型簡體字轉正體.md)（源自介紹影片實測：「由文字条件列方程式求解」被建成重複題型）
- 相關決策：無新增 ADR（ADR 0009／0010 不變；新依賴理由寫在 spec §2.1–2.2）

### 內容摘要

- 新依賴 `opencc>=1.4.2`；新模組 `app/traditional.py`：`to_traditional` 只把含簡體專用字的子句交給 OpenCC `s2tw`，正體子句一字不動；`SHARED_CHARS`（正體也在用的 203 字）由測試對照安裝中的 OpenCC 字表。
- `LlmSolver._ask` 在解析前轉換所有模型回覆；`topics.normalize` 比對時轉正體；`resolve_pattern` 存正體名，簡繁重複時優先正體；`report_problems` 認得簡體事實名稱的正體寫法。
- 五個 prompt 加 `TRADITIONAL_RULE`（一律台灣正體中文）。
- 既有資料庫的簡體重複題型不自動改動，用 `POST /api/patterns/merge` 或題目卡「改題型」處理。

### 最終驗證

- `uv run pytest -q`：393 passed（修改前 364 passed）；`uv run ruff check .`、`uv run ruff format --check .`、`npm run lint` 全過。

## spec 0028：類題匯出分享包

- 完成日期：2026-12-17
- 來源：[spec 0028：類題匯出分享包](specs/0028-類題匯出分享包.md)（源自 owner 2026-12-17 指定需求）
- 相關決策：無新增 ADR（沿用 spec 0012 分享包格式）

### 內容摘要

- `GET /api/export?practice_set_id=N` 把練習組打包成 `boymath-bundle`：類題依 `pattern_id` 歸入題型與大分類，`pattern_id` NULL 或題型已刪除歸「未分類／匯入的類題」；`steps: []`、`thinking: null`、`tip` 選填、`figure` 照搬；`scope = {"kind": "practice_set", "name": "#N 練習組"}`。
- `app/schema.py`：`BundleScope.kind` 加 `"practice_set"`；`BundleProblem` 加 `tip`、`steps` 的 `min_length` 改 0；`ProblemDetail` 加 `tip`。
- `app/db.py`：`problem` 表加 `tip TEXT`（`_add_column_if_missing`）；`list_problems_by_pattern` 讀 `tip`；`import_bundle` 寫 `tip`。
- `app/bundle.py`：`to_import_payload` 帶 `tip`；`build_bundle_from_practice_set(conn, set_id)`。
- `app/routers/bundles.py`：三個 scope 互斥檢查（400 `invalid_scope`）、`set_not_found` 404；`app/routers/categories.py` 回傳 `tip`。
- `app/static/app.js`：練習結果與練習紀錄頁加「分享」按鈕；題庫題目卡顯示提示。
- 文件：spec 0028、CHANGELOG、STRUCTURE、HISTORY。

### 最終驗證

- `uv run pytest -q`：364 passed；`uv run ruff check .`、`uv run ruff format --check .`、`npm run lint` 全過。

## spec 0001：MVP（拍題、解題動畫、題型歸檔、考前複習）

- 完成日期：2026-11-25
- 來源：[spec 0001：MVP](specs/0001-mvp.md)（12 個工作項目全部完成）
- 相關決策：[ADR 0001：解題流程結構化格式](adr/0001-解題流程結構化格式.md)

### 內容摘要

- FastAPI + SQLite + 原生 JS 的單機網頁應用：webcam 拍題 → 三拍解題動畫 → 題型命名存檔 → 考前複習生成類題。
- Agent 經 Pi 0.84.4 RPC 模式接 `glm-5.3-flash`（原生多模態），四個 z.ai 端點自動探測；Pydantic 嚴格驗證輸出，失敗帶錯誤訊息重試一次。
- 題型列表隱藏 0 題題型（已定案：資料保留、id 直查可達）。
- 答案含 LaTeX 就用 KaTeX 排版，其餘純文字顯示（已定案，寫進 spec §2.9）。
- 每次呼叫都寫 `agent_call`（含完整輸入與輸出），失敗另寫 `app_log`。

### 最終驗證

- 實機用 `math_example1.jpg` 跑 `POST /api/problems`：201、3 拍、答案 `\dfrac{7}{16}`、`agent_call` ok（5302 ms）、挑到 `coding-global`。
- 測試 84 個全過；`ruff check app tests` 與 `ruff format --check` 全過。
- README（工作項目 12）已寫：安裝、`.env`（`GLM_API_KEY`、選填 `GLM_BASE_URL`）、`models.json` 四 provider、啟動指令（含 `--port`、`--host`、`--reload`）、七種常見錯誤的處理方式。

### 已知限制（記錄供日後參考）

- `agent_call.prompt` 存摘要、`raw_output` 存驗證後 JSON，不是 Pi 的原始往返；要完整重播得另開工作項目（spec 2.6 原要求原始輸出）。
- 每次呼叫重起一個 `pi` 子行程，單題實測約 5.3 秒；單機單使用者可接受。
- Pi 用 `--no-session`；「小孩跟 agent 直接對話學習」需保留 session（已記在 `IDEAS.md`）。

## spec 0002：類題看解題過程

- 完成日期：2026-11-25
- 來源：[spec 0002：類題看解題過程](specs/0002-類題解題過程.md)
- 相關決策：[ADR 0002：類題的解題流程按需生成](adr/0002-類題的解題流程按需生成.md)

### 內容摘要

- 類題新增「看解題過程」；按下才呼叫 agent，單題生成、單題重試，步驟不落地。
- 出題回應不變；新端點 `POST /api/practice-sets/{id}/items/{no}/solution`。
- 答案、題庫答案、類題答案統一用 KaTeX 排版（`renderMath`）。

## spec 0003：教學層（題型卡、題目思考、每拍為什麼）

- 完成日期：2026-11-25
- 來源：[spec 0003：教學層](specs/0003-教學層.md)
- 相關決策：[ADR 0003：教學層](adr/0003-教學層.md)

### 內容摘要

- 解題輸出多三層：題型卡（`problem_type.guide_json`，存一次重複用）、題目思考（`problem.thinking_json`，破題句＋3～4 個問答）、每拍為什麼（`solution_step.why`）。
- 拍題先看題型卡與思考問題（答案先蓋住），按「看解題」才解鎖步驟；題庫可編輯／重新生成題型卡；複習先在類題前顯示題型卡。
- 新增 `POST`／`PATCH /api/problem-types/{id}/guide`；新增 `TypeGuide`、`Thinking`，`Step` 多 `why`，`Solution` 多 `key_move`／`questions`／`type_guide`。
- 改題型時，若舊題型只剩這一題（等於改名）、新題型還沒有卡，題型卡會複製到新題型；舊題型還有其他題則不複製。
- `init_db` 用 `PRAGMA table_info` 冪等補三個欄位，舊資料不動。
- 題型卡的位置後由 [spec 0004](specs/0004-大分類與題型兩層.md) 改到 `pattern.guide_json`；三層教學內容不變。

### 最終驗證

- 真實模型對「南半球的海洋」回傳 5 拍、4 個思考問題、1 張題型卡，答案 `7/16`，每拍都有 `why`。
- 真實模型的題型卡 prompt 也用在既有題型（`POST /api/problem-types/3/guide`）：回傳 4 個動作、3 個易錯點，端點寫入成功。
- 瀏覽器實測：拍題（題型卡 → 4 個問題 → 看解題 → 5 拍 → 答案）、題庫（題型卡、編輯表單、舊題缺欄位不報錯）、複習（題型卡＋每拍 `why`）；手機 390 px 無橫向溢出。
- 測試 108 個全過；`ruff check` 與 `ruff format --check` 全過。

### 已知限制（記錄供日後參考）

- 題型卡由一道題生成，可能太通用；目前用「重新生成」與手動編輯修正，還沒有版本歷史。
- 題目層的 `key_move`／`questions` 不能手動編輯；要改就重新拍或重新生成。
- 自動 2×2 表格／區塊圖解還沒做（已記在 `IDEAS.md`）。

## spec 0004：大分類與題型兩層

- 完成日期：2026-11-25
- 來源：[spec 0004：大分類與題型兩層](specs/0004-大分類與題型兩層.md)
- 相關決策：[ADR 0004：大分類與題型兩層](adr/0004-大分類與題型兩層.md)

### 內容摘要

- 拆開「大分類 category」與「題型 pattern」：`problem_type` 保留為大分類，新增 `pattern` 資料表（`guide_json` 掛這裡）；`problem.pattern_id` 指向題型，`problem.type_id` 仍指向大分類。
- agent 輸出 `category_name`、`pattern_name`、`pattern_guide`；題型卡只在該題型還沒有卡時寫入。
- 題庫改成「大分類列表 → 大分類詳細頁的題型分段」；複習改成選題型（`pattern_id`），不是選大分類。
- 新增 `GET /api/categories`、`GET /api/categories/{id}`、`GET /api/patterns`、`PATCH /api/patterns/{id}`、`POST`／`PATCH /api/patterns/{id}/guide`；移除 `/api/problem-types` 系列。
- Migrations：舊 `problem_type` 全部當大分類；每個有題目的大分類建立預設題型「未分類題型」，把舊題目掛上去；`practice_set` 也補 `pattern_id`。舊 `problem_type.guide_json` 不再使用。
- 題型改名有「改名」按鈕（舊資料的「未分類題型」不必先有卡也能改）。

### 最終驗證

- 真實模型對「南半球的海洋」回傳 `category_name="分數四則運算"`、`pattern_name="部分的部分（兩層分率）"`，答案 `7/16`，4 拍、4 個問題、每拍都有 `why`。
- 瀏覽器實測：拍題（卡標題「分數四則運算 / 部分的部分（兩層分率）」→ 4 問 → 4 拍 → 答案）、題庫（3 個大分類、每個題型分段、舊資料改名）、複習（3 個題型、5 題類題、卡在類題前）；手機 390 px 無橫向溢出。
- 測試 112 個全過；`ruff check` 與 `ruff format --check` 全過。
- 後續修正（2026-11-25）：`math` 分數統一 `\dfrac`；帶分數在題目文字與 `say` 用「3 又 15/28」；既有 steps 的 `\frac` 已正規化，並加上 Pydantic `normalize_math` 與 prompt 約束。

### 已知限制（記錄供日後參考）

- 大分類改名還沒有 UI；合併後由 [spec 0005](specs/0005-大分類合併.md) 補上。新舊名稱仍可能並存（例：「分數四則運算」與「分數四則運算（分數素養題）」）。改名 UI 後由 [spec 0008](specs/0008-題庫整理.md) 補上。
- 舊題目只能整批掛在預設題型再改名；同一大分類要拆成多個題型，目前沒有搬題目的 UI（後由 [spec 0008](specs/0008-題庫整理.md) 的「改題型」補上）。
- 題型不能搬到另一個大分類；要改就重建或重拍。
- 自動 2×2 表格／區塊圖解還沒做（已記在 `IDEAS.md`）。

## spec 0005：大分類合併

- 完成日期：2026-11-25
- 來源：[spec 0005：大分類合併](specs/0005-大分類合併.md)
- 相關決策：[ADR 0005：大分類合併](adr/0005-大分類合併.md)

### 內容摘要

- 新增 `POST /api/categories/merge`，body `{source_id, target_id}`；來源大分類的題型與題目搬到目標，來源刪除。
- 同名題型直接合併：題目搬到目標題型；目標沒有卡時才用來源的卡，目標已有卡則保留目標的卡。
- 題目與練習組的 `type_id` 一起改；來源大分類刪除。交易失敗會 rollback。
- 大分類詳細頁加「合併這個大分類到…」的選單與確認；成功後重畫題庫與目標詳細頁。

### 最終驗證

- DB/API：移動不同名題型、合併同名題型、目標卡優先、來源刪除、400 `same_category`、404 `category_not_found` 都有測試。
- 瀏覽器實測：4 個大分類合併成 3 個；來源消失、目標題型數 2、題目數 3；重新整理後仍在；無 console error。
- 測試 124 個全過；`ruff check` 與 `ruff format --check` 全過。

### 已知限制（記錄供日後參考）

- 合併沒有 undo；只能靠資料庫備份。
- 不能只搬單一題型到另一個大分類（後由 [spec 0008](specs/0008-題庫整理.md) 補上）。
- 同名題型合併時，來源的卡可能被丟棄（目標已有卡為優先）。

## spec 0006：刪除題目

- 完成日期：2026-11-25
- 來源：[spec 0006：刪除題目](specs/0006-刪除題目.md)
- 相關決策：[ADR 0006：刪除題目](adr/0006-刪除題目.md)

### 內容摘要

- 新增 `DELETE /api/problems/{id}`：刪除題目、`solution_step` 與 `data/images/` 的照片；題型、大分類與題型卡保留。
- `db.delete_problem` 回傳照片路徑；`images.delete_image` 只認檔名；DB commit 後才刪檔，缺檔不算錯，刪檔失敗只寫 `app_log`。
- 題庫大分類詳細頁的題目卡加「刪除」：`window.confirm`、成功 toast、重畫詳細頁；大分類空了回題庫列表。
- `api()` 支援 204；`problem_deleted`／`image_delete_failed` 寫入 `app_log`。

### 最終驗證

- 測試 136 個全過；`ruff check app tests` 與 `ruff format --check app tests` 全過。
- 瀏覽器實測（FakeSolver＋Chromium）：兩題 → 取消刪除仍在 → 確定刪除剩一題 → 390 px 可操作且無橫向溢出 → 刪最後一題回題庫空狀態；無 console error。
- 截圖在 `verify/spec0006/`；驗證腳本 `verify/delete_flow.py`、`verify/serve_0006.py`。

### 已知限制（記錄供日後參考）

- 不可逆；沒有 undo，只能靠資料庫備份。
- 0 題題型／大分類留在 DB 但從題庫消失；同名題型日後被 agent 再次選中時會沿用舊題型卡。
- `agent_call.raw_output` 仍保留題目文字。
- 驗證時發現既有問題：存過一題後再拍第二題，「存進題庫」按鈕仍是停用的（`#btnSave` 沒重新啟用）；已記在 `IDEAS.md`，後由 [spec 0007](specs/0007-拍題流程修正與不要這題.md) 修掉。

## spec 0007：拍題流程修正與「不要這題」

- 完成日期：2026-11-25
- 來源：[spec 0007：拍題流程修正與不要這題](specs/0007-拍題流程修正與不要這題.md)（`IDEAS.md` 第 12、13 項）
- 相關決策：無。可逆的前端小改動，沒有新增 ADR。

### 內容摘要

- `resetSaveButton()`：`submitImage()` 拿到新題目後把 `#btnSave` 還原成「存進題庫」、可按、移除 `opacity-60`；修掉「存過一題後第二題不能命名存檔」的缺陷。
- 結果頁題目區右上角加「不要這題」：`window.confirm` → `DELETE /api/problems/{id}` → 清 `lastImage`、`resetSolution()`、`resetShot()`、`loadStats()`；按下「存進題庫」後按鈕隱藏（已存進題庫的題目走題庫的刪除）。
- `resetShot()` 抽出，`#btnFail` 沒有 `lastImage` 的分支共用。
- `pyproject.toml` 的 ruff `exclude` 加 `verify`、`.tmp`，讓 `ruff check .` 與 README 寫的指令一致。

### 最終驗證

- 測試 136 個全過；`ruff check .` 與 `ruff format --check .` 全過。
- 瀏覽器實測（Playwright＋FakeSolver，1440 px／390 px）：第一題存檔後「不要這題」消失；第二題的「存進題庫」可按且文字正確、存檔成功；取消不刪；確定後回 idle、預覽清空、題目數與圖片檔各減一；重新整理後題庫仍有兩題；手機無橫向溢出；無 console error。
- 截圖在 `verify/spec0007/`；驗證腳本 `verify/capture_flow.py`、`verify/serve_0007.py`。

### 已知限制（記錄供日後參考）

- 「不要這題」沒有 undo，只能重拍。
- 存入題庫後「重新生成」仍可按，會再建一道同樣的題目（既有行為）。
- 刪除只清 `problem`、`solution_step` 與照片，`agent_call` 保留（同 spec 0006）。

## spec 0008：題庫整理（大分類改名、題型搬移、改題型）

- 完成日期：2026-11-25
- 來源：[spec 0008：題庫整理](specs/0008-題庫整理.md)（`IDEAS.md` 第 8 項）
- 相關決策：無新增 ADR；撞名與合併規則沿用 [ADR 0005](adr/0005-大分類合併.md)。

### 內容摘要

- 大分類改名 `PATCH /api/categories/{id}`：只改 `problem_type.name`，撞名回 409 `category_name_taken`，不自動合併。
- 題型搬移 `POST /api/patterns/{id}/move`：`pattern.category_id`、`problem.type_id`、`practice_set.type_id` 一起改；目標有同名題型時自動合併（目標有卡優先，否則接收來源卡），回傳搬完後的題型。
- 改題型沿用 `PATCH /api/problems/{id}/pattern`，題庫只列同一個大分類底下的題型，可當場建立新題型。
- 前端：大分類標題列「改名」、題型段落「搬到其他大分類…」、題目卡「改題型」；新增 `REASONS.category_name_taken`。
- `GLOSSARY.md` 新增三個動作詞：`category_rename`、`pattern_move`、`problem_retype`。

### 最終驗證

- 測試 150 個全過（`test_db` 新增 5 個、`test_api` 新增 9 個）；`ruff check .` 與 `ruff format --check .` 全過。
- 瀏覽器實測（Playwright＋FakeSolver，1440 px／390 px）：改名、改題型到新題型、搬題型（來源大分類清空）、改名 409 提示、手機不溢出、無非預期 console error。
- 截圖在 `verify/spec0008/`；驗證腳本 `verify/library_flow.py`、`verify/serve_0008.py`。

### 已知限制（記錄供日後參考）

- 一次只能搬一個題型、改一題題型，沒有多選或拖曳。
- 題型搬移、改名、改題型都不能 undo。
- 搬到目標大分類後，若目標同名題型已有卡，來源的卡會被丟棄（同 spec 0005 的規則）。
- 改題型限同一個大分類；跨大分類要先搬整個題型。

## spec 0009：拍題結果頁的「回最上面」

- 完成日期：2026-11-25
- 來源：[spec 0009：拍題結果頁的「回最上面」](specs/0009-回最上面.md)
- 相關決策：無。純前端、可逆的小改動，不新增 ADR。

### 內容摘要

- 拍題面板最上方改成 sticky 標題列（`h-16`、半透明底加模糊、底部細線）：「回上一頁」移到列內，捲到任何位置都看得到。
- 標題列右邊新增 `#btnTop`「回最上面」膠囊：`#panel-upload.scrollTop > 240` 才出現；點一下平滑捲回頂端，`prefers-reduced-motion` 時改成立即跳回。
- `syncBackToTop()` 同時掛在面板的 `scroll` 與 `openPanel('upload')`；面板關閉再開會保留捲動位置，按鈕狀態會同步。
- 不改「回上一頁」的文字、圖示與 `data-close` 行為；只有拍題面板加，題庫與考前衝不動。

### 最終驗證

- 390×844（Playwright＋FakeSolver）：頂端 `#btnTop` 隱藏；逐拍看完並捲到底後按鈕出現、文字「回最上面」，sticky 的「回上一頁」仍可見；在底部按「回上一頁」直接回首頁。
- 關閉再開：面板保留捲動位置，`#btnTop` 跟著出現。
- 點 `#btnTop`：`scrollTop` 回到 0、按鈕隱藏、「回上一頁」仍在；390 px 的 `scrollWidth` 未超過 390。
- 1440×760：同樣流程（內容超過視窗）；頂端隱藏、捲到底出現、點擊回頂端後隱藏。
- 兩個 viewport 都沒有 console error；`verify/capture_flow.py`（spec 0007 拍題流程）回歸全過。
- 測試 150 個全過；`ruff check .` 與 `ruff format --check .` 全過。
- 截圖：`verify/spec0009/`；驗證腳本：`verify/backtotop_flow.py`、`verify/serve_0009.py`。

### 已知限制（記錄供日後參考）

- 只有拍題面板有；題庫與考前衝面板的長頁面仍要手動滑回頂端（後由 [spec 0010](specs/0010-各面板的sticky標題列.md) 補上）。
- sticky 標題列固定佔 64 px，內容可視高度少一點。
- 面板內容不到 240 px 可捲動時，按鈕永遠不會出現（設計如此）。
- 關閉再開保留原本的捲動位置；沒有「每次開啟都回頂端」的行為。

## spec 0010：各面板的 sticky 標題列

- 完成日期：2026-11-25
- 來源：[spec 0010：各面板的 sticky 標題列](specs/0010-各面板的sticky標題列.md)（spec 0009 的延伸；使用者選擇「全數套用」）
- 相關決策：無。沿用 spec 0009 的互動與視覺。

### 內容摘要

- 題庫、考前衝面板比照拍題面板：sticky 標題列（`max-w-4xl`、`h-16`），「回上一頁」固定在列內；右邊新增「回最上面」（`#btnTopLibrary`、`#btnTopPractice`）。
- JS 從只綁 `#panel-upload` 改成掃描所有 `.panel`：`syncBackToTop(panel)` 找 `.back-to-top`；`openPanel` 對任何面板都同步，`requestAnimationFrame` 再同步一次。
- 拍題面板的 `#btnTop` 補 `back-to-top` class，三個面板共用同一段邏輯。
- 首頁、內容、API、DB 都沒動。

### 最終驗證

- 390×844（Playwright＋FakeSolver）：題庫大分類詳細頁與考前衝 5 題捲到底後按鈕出現、sticky「回上一頁」可見；點擊回頂端後按鈕隱藏；頂端時按鈕隱藏。
- 拍題面板（spec 0009）的手機、關閉再開、桌機案例仍全過；兩個 viewport 沒有 console error，390 px 沒有橫向溢出。
- 測試 150 個全過；`ruff check .` 與 `ruff format --check .` 全過。
- 回歸：`verify/capture_flow.py`（spec 0007）、`verify/library_flow.py`（spec 0008）全過。
- 截圖：`verify/spec0010/`；驗證腳本：`verify/backtotop_flow.py`（已擴充到三個面板）、`verify/serve_0009.py`。

### 已知限制（記錄供日後參考）

- 首頁沒有 sticky 標題列（沒有「回上一頁」）。
- 三個面板共用 240 px 門檻，沒有各自調整。
- 面板關閉再開仍保留捲動位置。

## spec 0011：區網平板使用（原生相機）

- 完成日期：2026-11-25
- 驗收：2026-12-01 使用者驗收通過，結案
- 來源：[spec 0011：區網平板使用（原生相機）](specs/0011-區網平板使用.md)
- 相關決策：[ADR 0007：區網以 HTTP 提供，拍照走原生相機](adr/0007-區網以HTTP提供拍照走原生相機.md)

### 內容摘要

- 平板拍題走系統相機：`#fileInput` 加 `capture="environment"`，另開 `#filePick` 給相簿；兩個入口共用 `handleFileInput`。
- 非安全來源（區網 IP）時不再顯示「不支援相機」，改成引導：大按鈕改名「用平板相機拍」並直接開系統相機，重複的入口與永遠停用的「拍照」一起收起來；桌機 `localhost` 仍走頁內相機。
- 送出前縮圖：長邊上限 2560、JPEG 0.9；原檔小於 1.5 MB 且長邊夠小就原樣送出；解碼失敗退回原檔。
- 重複送出防護：`state.submitting`；送出期間 `#btnFail`、`#btnShot` 停用。
- 文案：首頁「單機模式」改成「區網模式」並顯示 `location.host`；等待文案補「算完會自動存進題庫」；413 文案不再叫使用者自己壓縮。
- 連線設定寫進 README：埠 8001（8000 被 Docker 佔用）、`--host 0.0.0.0`、不搭 `--reload`、只放行本網段的防火牆指令、DHCP 保留、不休眠。

### 最終驗證

- 區網 IP 實測（Playwright＋FakeSolver，`--host 0.0.0.0`）：`isSecureContext` 為 false、`navigator.mediaDevices` 不存在時，按鈕是「用平板相機拍」、`#camMsg` 說明原因；`#fileInput` 帶 `capture="environment"`、`#filePick` 不帶。
- 4000×3000 JPEG 上傳：`prepareImage` 縮到 2560 以內且檔案變小，走完整流程建立題目；`POST` 不再有 413 風險。
- 連點兩次 `submitImage` 只建立一題（`problem_count` 只加 1）。
- 768×1024（iPad 直向）沒有橫向溢出；1024×768 首頁顯示「區網模式 192.168.1.243:8111」。
- 回歸：`verify/capture_flow.py`（spec 0007）、`verify/library_flow.py`（spec 0008）全過。
- 測試 150 個全過；`ruff check .` 與 `ruff format --check .` 全過。
- 截圖：`verify/spec0011/`；驗證腳本：`verify/lan_flow.py`、`verify/serve_0011.py`。
- 實機：服務跑在 `http://192.168.1.243:8001`，手機連線成功（2026-11-25 使用者回報）；平板驗收採使用者實機判斷（平板與手機的差異只在相機行為，見 spec §7），2026-12-01 驗收通過結案。

### 已知限制（記錄供日後參考）

- 頁內相機在區網 IP 一律不可用（見 ADR 0007）；平板只有系統相機，拍完才知道結果。
- 平板切到別的 App 會斷請求，但題目仍會建立；只能靠文案提示到題庫找。
- 沒有認證：同網段任何裝置知道網址就能讀寫題庫。
- 沒有 mDNS 名稱；換 Wi-Fi 或 IP 變動要重打網址。

## spec 0012：分享包（匯出與匯入）

- 完成日期：2026-12-01
- 驗收：2026-12-01 使用者驗收通過，結案
- 來源：[spec 0012：分享包](specs/0012-分享包.md)
- 相關決策：[ADR 0008：分享包的格式與匯入合併](adr/0008-分享包格式與匯入合併.md)

### 內容摘要

- 分享包是單一 JSON（ormat: boymath-bundle、ormat_version: 1），只帶文字：大分類 → 題型（含題型卡）→ 題目（思考層、解題步驟）；不帶 id、照片、練習組與 gent_call。
- GET /api/export?category_id= 或 ?pattern_id= 下載；中文檔名走 RFC 5987，另附 ASCII fallback。
- POST /api/import（multipart ile，上限 MAX_BUNDLE_BYTES 8 MB）：同名大分類與題型合併、題型卡目標有卡就保留目標的、同題型下 problem_text 相同就跳過；db.import_bundle 只有一個 transaction，失敗整包回滾。
- 沒有照片的題目用 problem.image_path = ""（config.NO_IMAGE）；images.delete_image 對空字串直接 return，不改 NOT NULL、不重建資料表。
- 前端：大分類詳細頁與題型列的「分享」、題庫的「匯入分享包」；匯入前一個 confirm，成功後 toast 摘要（新增／跳過題數）。

### 最終驗證

- pytest 新增 20 個（	ests/test_bundles.py），共 170 個全過；
uff check .、
uff format --check . 全過。
- erify/bundle_flow.py（Playwright＋FakeSolver，1440 px／390 px）：大分類下載檔名帶中文、內容無 id 與圖片欄位；題型下載只含該題型；匯入後 toast「新增 1 個題型、2 題」、題庫多 2 題；同一包再匯入顯示「沒有新題目」且題數不變；壞檔顯示「這個檔案不是分享包」；390 px 沒有橫向溢出，console 沒有 error。
- 截圖：erify/spec0012/。

### 已知限制（記錄供日後參考）

- 匯入的題目沒有原始照片，只能自己重拍；分享包不能拿來重解同一題。
- 匯入沒有批次復原，只能逐題刪；只有選檔後的 confirm 擋手滑。
- 同名一律併入，不能建立另一個同名大分類／題型；文字相同就跳過，無法保留「同題不同解」的第二份。
- 只支援 ormat_version: 1；加照片要 v2 換容器（zip），v1 檔案仍要能讀。

## spec 0013：朗讀（TTS 念解題步驟）

- 完成日期：2026-12-01
- 驗收：2026-12-01 使用者驗收通過，結案
- 來源：[spec 0013：朗讀](specs/0013-朗讀.md)
- 相關決策：無新增 ADR。TTS 服務（Docker 的 Kokoro）只綁 `127.0.0.1`，走後端代理是由綁定方式決定的。

### 內容摘要

- 朗讀 = TTS 念每拍的觀念說明（`say`）；不念數學式與「為什麼」。拍題結果頁每拍有「聽」、步驟上方有「全部念」；類題的解題過程也有「全部念」（未出講解時先出再念）。
- 後端代理：`POST /api/speech`（文字 → 音訊，content-type 照 TTS 回傳轉發、記憶體快取 200 筆）、`GET /api/speech/available`（健康檢查快取 60 秒）；失敗 503 `tts_unavailable`／502 `tts_error`，寫 `app_log` `tts_failed`。
- 新增 `app/speech.py`（客戶端＋快取）、`app/routers/speech.py`、`SpeechRequest`／`SpeechAvailable`；env 加 `TTS_BASE_URL`、`TTS_VOICE`（預設 `zf_xiaoxiao`），沒設就隱藏所有朗讀按鈕。
- 前端共用一個 `<audio>`；「全部念」播第 N 拍時預抓第 N＋1 拍，「停」用 token 失效＋waiters 打斷整隊；TTS 沒開時按鈕不畫、主流程照常。
- 題庫題目詳細頁與類題共用同一個步驟渲染器（`renderStepList`），所以「聽」也一併出現在題庫看題時。

### 最終驗證

- pytest 新增 9 個（`tests/test_speech.py`，假 TTS 用 ThreadingHTTPServer 真的聽在 127.0.0.1），共 179 個全過；`ruff check .` 與 `ruff format --check .` 全過。
- `verify/tts_flow.py`（Playwright＋`verify/serve_0013.py` 內建假 TTS）：單拍「聽」中途可停、「全部念」依序念且中途「停」後不再繼續抓、類題「全部念」先出講解再念、390 px 不溢出、TTS 沒開（`--no-tts` 實例）按鈕不畫且拍題流程照常；console 無 error。截圖在 `verify/spec0013/`。
- 回歸：`verify/capture_flow.py`（spec 0007 拍題流程）全過。
- 真實 Kokoro（`127.0.0.1:8880`，Docker）冒煙：`available=true`，真實拍題的 `say` 回 `audio/mpeg` 約 101 KB（2026-12-01）。

### 已知限制（記錄供日後參考）

- CPU 版 TTS 每句約 1～2 秒生成；「全部念」有預抓，但拍與拍之間仍有短暫間隙。
- 音訊快取只在記憶體，重啟後重新生成。
- 全域一個語色（env 決定），不能每台裝置或每個小孩不同。
- 不念題目思考與題型卡；STT 語音輸入記回 `IDEAS.md`（本機已有 Qwen3-ASR 服務，注意平板拿不到瀏覽器麥克風）。

## spec 0014：考前複習選題與出題紀錄

- 完成日期：2026-12-06
- 驗收：2026-12-06 使用者驗收通過（「功能正常，可以結案」；原核准「依你建議了，功能等合我的需求就可以」）
- 來源：[spec 0014：考前複習選題與出題紀錄](specs/0014-考前複習選題與出題紀錄.md)
- 相關決策：[ADR 0009：大分類由使用者定義](adr/0009-大分類由使用者定義.md)

### 內容摘要

- 複習面板改成 A 版型：主題 tabs（分數四則運算／因數與倍數／指數／科學記號）→ 搜尋（可跨主題）／排序（最近出題、最久沒出題、名稱）→ compact 題型列；每列顯示題數、出題次數、上次時間、今天次數。底部固定動作列，選題後才可按「出 N 題」；手機選完收成結果頁，按「換題型」回選題。
- 出題次數以 `practice_set` 即時聚合（`practice_set_count`、`last_generated_at`、`generated_today_count`），不新增計數表或欄位；`practice_set` 是既有事實來源。
- 13→4 主題合併：24「指數律」改名「指數」並併入 16、18、20、26、38、46；2「因數與倍數」併入 1、8；6「分數四則運算」併入 3；22「科學記號」不動。合併後 4 個大分類、18 個有題目題型、24 個題型、20 題、11 練習組、49 練習題；合併前備份 `data/backups/boymath-pre-0014-20261206-072421.db`。
- 新增 `app/topics.py`：`normalize`、alias、精確／正規化／唯一模糊（ratio>=0.62）收斂；`resolve_category` 對不到進「其他」，`resolve_pattern` 只做精確／正規化重用，不做模糊合併。`POST /api/problems`、`PATCH /api/problems/{id}/pattern` 都走 resolve。
- 命名卡改成大分類 select＋題型 datalist／chips；同名顯示「使用既有」並送 `pattern_id`，新名送名稱；可當場「＋ 新增主題」（`POST /api/categories`）。移除原本只取前 6 個題型的 chips。
- `PatternSummary` 加三個統計欄位；`GET /api/patterns` 加 `include_empty`／`category_id`；`GET /api/categories` 加 `include_empty`，並新增 `POST /api/categories`。沒有新增 `sort_order`，排序固定用名稱 `localeCompare('zh-Hant')`；沒有新增課本目錄／chapter 表。

### 最終驗證

- `uv run pytest -q`：197 passed、1 warning（Starlette/httpx deprecation）；`ruff check .`、`ruff format --check .` 全過（71 files）。新增 `test_ui_assets_bypass_browser_cache`：`index.html` 的 CSS／JS 有版本查詢，`/`、`/app.css`、`/app.js` 回 `no-store`。
- 修正別台裝置快取舊 `app.css` 導致複習面板沒樣式：`index.html` 的 `/app.css`、`/app.js` 加 `?v=20261206-2`，並由 `app/main.py` 的 `no_cache_ui` middleware 對 HTML／CSS／JS 加 `Cache-Control: no-cache, no-store, must-revalidate`。
- `verify/spec0014/flow.py`（Playwright＋FakeSolver，1440×1000／390×844）：11 個合併前主題 tabs、預設指數律 3 列、出 5 題、計數更新、搜尋 8 個跨主題、排序、切主題、手機 pick／result、命名卡既有／新建／新增主題／實際存檔；console 無 error；截圖在 `verify/spec0014/01`～`14`。
- 合併後 `verify/spec0014/post_merge.py`：API 4 個大分類、18 個題型、預設指數 13 列、4 tabs、出 5 題；`post-merge-report.json` errors 空；截圖 `15`、`16`。另以 Playwright 實測命名卡「＋ 新增主題」建立成功（截圖 `17`）。
- 合併前後 `PRAGMA foreign_key_check` 空；`practice_set` 11 與 `practice_item` 49 不變。

### 已知限制

- 主題模糊比對只收斂到既有主題，對不到一律進「其他」；不會自動建立新主題，新主題要使用者按「＋ 新增」。
- 合併不可逆，只能靠備份回復；這次備份檔是 `data/backups/boymath-pre-0014-20261206-072421.db`。
- 近義題型（例如「指數律（冪的運算）」與「指數律（次方運算）」）這一輪不合併，留給下一輪。（後由 [spec 0015](specs/0015-題型收斂.md) 處理。）
- 複習 UI 驗收用 FakeSolver，沒有在測試中呼叫真實 agent；真實出題品質仍由日常使用驗收。

## spec 0015：題型收斂（指數）與題型合併

- 完成日期：2026-12-06
- 來源：[spec 0015：題型收斂](specs/0015-題型收斂.md)
- 相關決策：[ADR 0010：題型合併](adr/0010-題型合併.md)

### 內容摘要

- 新增 `POST /api/patterns/merge`（body `{source_id, target_id}`）：同一個大分類底下的兩個題型合併，題目與練習組一起搬到目標、來源題型刪除；同一個 id 回 400 `same_pattern`、找不到回 404 `pattern_not_found`、跨大分類回 400 `cross_category`（跨類要先用既有 `move`）；題型卡規則同 [ADR 0005](adr/0005-大分類合併.md)（目標有卡保留目標的、無卡才採用來源的）；成功寫 `app_log` `patterns_merged`。
- 一次性收斂腳本 `scripts/converge_patterns_0015.py`（停機執行、先備份、前置檢查失敗即中止）：「指數」15 個題型收斂成 7 個——id=29 改名「同底數冪化簡」←25、41；id=15「同指數冪相除（先約底數再乘方）」不改名←13、21（空）；id=33 改名「異底化同底（質因數分解）」←37、23（空）、31；id=17 改名「指數成長應用問題」←43；id=27、35、39 不动。刪除近似重複題目 id=11（98^10/49^10，留 id=15 的 98^10÷49^10）與照片 `data/images/2aae3b9463264ad6b1821edb5ab556ac.png`。
- 收斂前備份 `data/backups/boymath-pre-0015-20261206-112829.db`；收斂後指數 7 個題型、14 題；`practice_set` 11 筆、`practice_item` 49 筆不變；`PRAGMA foreign_key_check` 空。
- `GLOSSARY.md` 新增動作詞「題型合併 pattern_merge」。

### 最終驗證

- `uv run pytest -q`：206 passed（新增 `test_db` 4 個、`test_api` 5 個）；`ruff check .`、`ruff format --check .` 全過（74 files）。
- 收斂腳本實際執行：輸出收斂前 15 題型／收斂後 7 題型、8 次合併、3 次改名、刪除題目 id=11、外鍵檢查空、練習組計數不變；服務重啟後 `/api/health` ok、`/api/patterns?category_id=24` 回 7 個題型、merge 端點冒煙測試回 400 `same_pattern`。

### 已知限制（記錄供日後參考）

- 合併與收斂不可逆，只能靠備份回復；這次備份檔是 `data/backups/boymath-pre-0015-20261206-112829.db`。
- 沒有合併入口 UI（本輪只出 API）；前端「題型合併」選單另案。
- 收斂只處理「指數」；其他大分類的近義題型與 agent prompt 防發散另案。
- 合併後題型卡沒有重新生成；沿用目標原本（或來源）的卡，內容可能只描述原題型的一部分。

## spec 0016：拍題命名防發散（沿用既有題型名稱）

- 完成日期：2026-12-06
- 來源：[spec 0016](specs/0016-拍題命名防發散.md)（`IDEAS.md`「agent prompt 防發散」項；承接 spec 0015 §6）
- 相關決策：[ADR 0009：大分類由使用者定義](adr/0009-大分類由使用者定義.md)（resolve 不做模糊自動合併；本 spec 不改動此決定）

### 內容摘要

- `app/agent/prompts.py` 的 `SOLVE_PROMPT` 從常數改成 `solve_prompt(known)`：題庫非空時注入「題庫既有的大分類與題型」清單（每大分類一行、題型以 `、` 相連、無題型的大分類只列名稱，含「其他」與空大分類）與「照抄既有名稱」規則；清單為空時回傳與原 `SOLVE_PROMPT` 逐字相同的 prompt（測試以黃金字串釘住輸出契約）。
- `Solver`／`FakeSolver`／`PiSolver` 的 `solve` 加必選參數 `known: Sequence[tuple[str, Sequence[str]]]`；`PiSolver` 組一次訊息，重試訊息沿用同一條（清單隨之保留）。
- `app/topics.py` 新增 `known_categories(conn)`：所有大分類連同各分類題型名稱、依名稱排序；`app/routers/problems.py` 的 `create_problem` 在 solve 前讀取並當第三參數傳入。
- API 無變更；`agent_call` 的 prompt placeholder 不變；其他 prompt（出類題、題型卡、講解類題）不變。
- `docs/STRUCTURE.md` 資料流第 1 步補 `topics.known_categories` 讀取清單。

### 最終驗證

- `uv run pytest -q`：213 passed（新增 `test_topics` 2 個、`test_pi_solver` 4 個、`test_api` 1 個）；`ruff check .`、`ruff format --check .` 全過。
- 逐條對照 spec §5：prompt 含全部既有名稱與照抄規則；空清單時與原 prompt 逐字相同；拍題端點帶入清單（記錄參數的 solver 斷言）；`resolve_pattern` 重用迴歸通過；其他 prompt 不變。

### 已知限制（記錄供日後參考）

- prompt 層防發散靠 agent 自願遵守，無法強制；名稱對不上時 `resolve_pattern` 仍會建新題型（ADR 0009 不允許模糊自動合併）。
- 清單無截斷或快取（目前題庫規模遠不到門檻；MVP 原則）。
- `agent_call` 仍記錄 placeholder，未記錄實際完整 prompt。

## spec 0017：次方記法（`^`）顯示修正

- 完成日期：2026-12-06
- 來源：[spec 0017](specs/0017-次方記法顯示修正.md)（使用者回報：生成同底數冪化簡類題時題目沒渲染，例 `x^7 × x^4 ÷ x^5`）
- 相關決策：無新 ADR（前端顯示層、可逆、不動資料）

### 內容摘要

- `app/static/app.js` 新增 `appendRichText(node, text)`／`renderRichText(node, text)`：把 `^` 記法排成 `<sup>`，支援 `x^7`、`y^17`、`10^{15}`、`10^-3`、`a^n`、`2^(n+1)`；`^` 後面接不到這些形式時原樣輸出（`a ^ b` 不當次方）。
- `renderMath` 改成「含反斜線走 KaTeX、否則走 `appendRichText`」；走 KaTeX 前先把 `^` 後兩位以上數字補成大括號（`y^17` → `y^{17}`、`2^555` → `2^{555}`），避免 TeX 只吃一個 token 排成 y¹7。
- 套用欄位：拍題題目文字、題庫題目卡（題目、破題句、先想一想的問與答）、解題步驟 `say` 與 `why`、類題卡（題目、提示）、三處答案（`renderMath`）。
- 排版方式選文字節點＋`<sup>`，不是整段丟 KaTeX：題目是中文混算式，KaTeX 不支援中文、字體也會從黑體變數學體。
- `app/static/index.html` 的 `app.js`／`app.css` 版本字串跳到 `20261206-3`，既有瀏覽器不用清快取。
- 資料庫沒改：歷史題目與類題（`9.46×10^15`、`2^555`、`3^28` 等）一併由顯示層修正。
- `docs/CODING_STANDARDS.md` 新增前端規則 29（這些欄位用 `renderRichText`／`renderMath`，不直接 `textContent`）；`docs/TECHSTACKS.md` 補 `verify/math_text_flow.py`＋`verify/serve_0017.py`。

### 最終驗證

- 實機（127.0.0.1:8001、真實 `data/boymath.db`）：
  - 類題組 13 五題全部上標：`化簡：x^7 × x^4 ÷ x^5`、`(y^3)^5 × y^2`、`(-3)^5 × (-3)^4 ÷ (-3)^6`、`(a^4)^2 × a^3 ÷ a^6`、`(2^2)^3 × 2 ÷ 2^5`；答案 `x^6`／`y^17`／`a^5` 也是上標，畫面不再出現 `^`。
  - 題庫「指數／同底數冪化簡」「科學記號」的真實題目卡（`9.46×10^15`、`2^555`、`23^4` 等）全部上標；同一頁 60 個 KaTeX 算式照舊。
  - 拍題面板的題目文字、先想一想問答、破題句上標正常。
- `verify/math_text_flow.py`（本輪新增）：8 種記法與畫面檢查全過（21 個上標、2 個 KaTeX 算式、無 console error），截圖 `verify/14-math-text.png`。
- `uv run pytest -q`：213 passed（本輪無後端改動）；`ruff check .`、`ruff format --check .` 全過。

### 已知限制（記錄供日後參考）

- 只認 `^` 記法；下標（`_`）、Markdown、`[]` 不支援。`^` 與次方之間有空白（`a ^ b`）時不當次方。
- 題型卡文字與朗讀內容沒套用：題型卡照契約當純文字，TTS 仍念 `say` 原文（含 `^` 的 `say` 會念出「caret」或直接念符號，尚未處理）。
- 沒改 agent prompt：模型照舊寫 `^`，排版交給前端；若日後要改輸出記法，另案。

## spec 0018：練習紀錄與驗收

- 完成日期：2026-12-06
- 來源：[spec 0018](specs/0018-練習紀錄與驗收.md)（IDEAS「學習進度追蹤」與「練習紀錄」的收斂）
- 相關決策：[ADR 0011：練習驗收](adr/0011-練習驗收.md)

### 內容摘要

- `practice_item` 加 `accepted_at TEXT`（單態：只記「家長核對通過」；取消＝清空該欄）；`init_db` 以 `_add_column_if_missing` 冪等補欄，舊庫舊資料不動。
- 新端點：`GET /api/practice-sets`（練習紀錄列表，依 `created_at` 倒序、`limit` 預設 50／上限 200，內嵌 items、不含步驟）；`POST /api/practice-sets/{id}/items/{no}/accept`（toggle，回 `{item_no, accepted_at}`；404 沿用 `set_not_found`／`item_not_found`）。
- `GET /api/patterns` 附 `accepted_count`、`last_accepted_at`（由 `practice_item.accepted_at` 即時聚合、不另存計數）；題型列 meta 在 `accepted_count > 0` 時顯示「驗收 N · 上次 …」。
- 考前複習面板 `.practice-grid` 下方新增全寬可收合「練習紀錄」區塊（預設收合）：組卡顯示題型名、大分類·產生時間、「N/M 已驗收」進度；逐題顯示題目、提示、看答案、看解題過程（沿用 `POST .../solution`，步驟只在 session 內快取）；驗收按鈕「OK 驗收」↔「✓ 已驗收 時間」，驗收後重抓 `/api/patterns` 同步題型列。
- 驗收時間與 `created_at` 同口徑（`utc_now()` 的 UTC ISO）；前端顯示同今天只顯示 `HH:MM`，否則 `M/D HH:MM`。
- 不寫 `app_log`；不做逐題作答紀錄、錯題本、間隔複習（spec §3 out of scope）。
- 文件：GLOSSARY 新增「練習紀錄 practice_log」「驗收 accept」，「考前複習」定義改為記錄家長的驗收（ADR 0011 立場改變）；STRUCTURE.md 資料流補兩個新端點與題型統計；IDEAS 移除「學習進度追蹤」「練習紀錄」。

### 最終驗證

- `uv run pytest -q`：226 passed；`ruff check .`、`ruff format --check .` 全過。
- Playwright 實機（預覽 DB 種兩組練習組，127.0.0.1:8767）：1440×900 與 390×844 各 22 項檢查全數通過、無 console error——預設收合、組卡新到舊、進度 0/2→1/2→0/2、驗收 toggle 與 ✓ 時間、題型列「驗收 N · 上次」同步、看答案、無橫向溢出。

### 已知限制（記錄供日後參考）

- 單態驗收分不清「看過但錯」與「還沒看過」；日後若需雙態，`accepted_at` 欄位可直接擴充。
- 解題步驟不落地；重播舊題的解題過程需再打一次 agent（僅 session 內快取）。

## spec 0019：開源釋出

- 完成日期：2026-12-11
- 來源：[spec 0019：開源釋出](specs/0019-開源釋出.md)（11 個工作項目全部完成）
- 相關決策：[ADR 0012：開源授權與語言](adr/0012-開源授權與語言.md)

### 內容摘要

- 2026-12-10 推送到 https://github.com/shaoeChen/BoyMath （公開）；MIT 授權，英文 `README.md` 與 `README.zh-TW.md`，補 `CONTRIBUTING.md`、`SECURITY.md`、`CODE_OF_CONDUCT.md`、`CHANGELOG.md`、`.gitattributes`、`.env.example`；`pyproject.toml` 補 metadata；`.github/workflows/ci.yml`（linux 與 windows 跑 ruff 與 pytest）。
- `OWNER` 換成 `shaoeChen/BoyMath`；歷程清除真實 email 與含課本題目照片的截圖；移除 Dependabot；`CODE_OF_CONDUCT.md` 的 `<MAINTAINER_EMAIL>` 佔位改成刪除該句（commit `4289552`）。
- `v0.1.0` Release：https://github.com/shaoeChen/BoyMath/releases/tag/v0.1.0 （tag 指向 `e14ad3e`）。
- 例題（地球陸地海洋題）換成自編題目「農場分成面積相同的東、西兩區，1/3 種果樹、其餘種菜，果樹的 2/3 在東區，西區菜園占農場幾分之幾？」（答案 7/18），涵蓋 `prototypes/D-guided.html`、`prototypes/practice-ui/data.js`、`tests/test_db.py`、`tests/test_schema.py`、`docs/INSIGHT.md`；題型、步驟結構與測試斷言邏輯不變。舊 spec 與 HISTORY 的實機驗證紀錄（真實模型跑「南半球的海洋」）屬歷史紀錄，未改寫。

### 最終驗證

- GitHub Actions CI 綠燈。
- `uv run pytest -q`：255 passed；`uv run ruff check .`、`uv run ruff format --check .` 全過。

## spec 0020：模型連線改走 OpenAI 相容 API

- 完成日期：2026-12-09
- 驗收：2026-12-09 owner 實機冒煙驗收通過（地端接入驗收），結案
- 來源：[spec 0020：模型連線改走 OpenAI 相容 API](specs/0020-模型連線改走OpenAI相容API.md)（14 個工作項目全部完成）
- 相關決策：[ADR 0013：模型連線改走 OpenAI 相容 API](adr/0013-模型連線改走OpenAI相容API.md)

### 內容摘要

- 移除 Pi RPC 與 z.ai 端點探測；模型連線改成 `.env` 的 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` 三項，任何提供 OpenAI Chat Completions 相容介面的服務都能接；`models.json` 不再使用。
- 新增 `app/agent/llm_client.py`（httpx、逾時固定 120 秒、Pydantic 嚴格驗證、失敗重試一次、服務錯誤訊息夾帶金鑰時以 `***` 遮蔽）；`PiSolver` → `LlmSolver`；`providers.py`、`pi_client.py` 與對應測試刪除，守門測試防止回流。
- `LLM_API_KEY` 留空時請求不帶 `Authorization`（Ollama／LM Studio 等本機服務）；`agent_call.model` 記錄 `<host>/<model>`。
- 舊 `GLM_API_KEY`／`GLM_BASE_URL` 不再讀取，偵測到時啟動 log 給遷移提示；新 reason `llm_not_configured`（503），`missing_api_key`、`pi_not_found` 移除。
- README 英中、`.env.example`、`CONTRIBUTING.md`、`SECURITY.md`、`CHANGELOG.md`（標出 breaking change）更新；`docs/TECHSTACKS.md`、`STRUCTURE.md`、`CODING_STANDARDS.md` #17、`IDEAS.md` 同步。

### 最終驗證

- `uv run pytest -q`：229 passed；`ruff check .`、`ruff format --check .` 全過；`uv run --no-dev python -c "import app.main"` 成功。
- 實機冒煙（工作項目 13）：2026-12-09 owner 驗收通過（地端接入驗收）。

### 收尾紀錄（2026-12-09）

- 四個 verify 腳本（`capture_flow`、`library_flow`、`bundle_flow`、`tts_flow`）在本 spec 之前就因介面變更過期（原名見 `IDEAS.md`）：spec 0014 把命名卡從 `#categoryInput` 改成主題 select＋題型 input，且 `resolve_category` 讓不認識的分類名稱一律進「其他」，FakeSolver 的題目因此收斂到「其他」而不是腳本假設的分類。收尾時適配新 UI：拍題／朗讀腳本改存到「其他」底下的題型，題庫／分享包腳本先建好大分類再拍題，讓名稱收斂到預期分類；修後 8 組 verify flow 全過。


## spec 0021：考前複習多選題型與考卷列印

- 完成日期：2026-12-10
- 驗收：2026-12-10 使用者實機測試通過，結案
- 來源：[spec 0021：考前複習多選題型與考卷列印](specs/0021-考前複習多選題型與考卷列印.md)（6 個工作項目全部完成）
- 相關決策：[ADR 0014：多題型練習組與類題歸屬](adr/0014-多題型練習組與類題歸屬.md)、[ADR 0002：類題的解題流程按需生成](adr/0002-類題的解題流程按需生成.md)、[ADR 0011：練習驗收](adr/0011-練習驗收.md)

### 內容摘要

- **資料庫與 Migration（`app/db.py`）**：`practice_item` 新增 `pattern_id REFERENCES pattern(id)`（舊資料由 `practice_set.pattern_id` 回填）；重建 `practice_set` 放寬 `type_id` 為可空，單題型維持寫入 `pattern_id`／`type_id`，多題型 `pattern_id` 為 `NULL`、同大分類填 `type_id`、跨大分類 `type_id` 為 `NULL`。`get_pattern_stats`、`list_patterns` 統計聚合統一改依 `practice_item.pattern_id`（練習組次數採 `COUNT(DISTINCT practice_set_id)`）；`merge_patterns`、`move_pattern`、`merge_categories` 同步更新 `practice_item.pattern_id` 與多題型 `practice_set.type_id`。
- **後端 API（`app/config.py`、`app/schema.py`、`app/agent/service.py`、`app/routers/practice.py`）**：`MAX_PRACTICE_COUNT` 調整為 `20`（支援 3／5／10／15／20 題）；`PracticeRequest` 支援 `pattern_ids`（保留 `pattern_id` 向下相容），去重並驗證皆存在（不存在回 404 `pattern_not_found`）；均分題數配額（選超過總題數時隨機抽樣各出 1 題）；依序逐題（每次 1 題）呼叫 `solver.generate_practice`（不平行，避免觸發 `api.z.ai` 429 限流，見 [INSIGHT.md](INSIGHT.md)），單題失敗自動重試一次，重試仍失敗整批回 502 `agent_failed`（不存殘缺練習組）、模型連線未設定回 503 `llm_not_configured` 不重試；多題型隨機洗牌重新編號，`PracticeSetResponse` 與 `GET /api/practice-sets` 回傳每題歸屬與 `pattern_guides`。
- **前端選題、防暴雷與練習紀錄（`app/static/index.html`、`app/static/app.js`、`app/static/app.css`）**：複習區統一為勾選卡片並依大分類分組，每組提供「全選本類」／「取消全選本類」一鍵切換；底部動作列顯示已選題型數、清空鈕、抽樣提示與 3～20 題選單。多題型出題結果頂部不顯示題型卡，改為每題預設隱藏題型標籤與題型卡，按下「看答案」、「看解題過程」或「全部念」後才揭示；`練習紀錄`組卡顯示混合摘要與題型標籤，支援逐題防暴雷揭示與驗收。
- **HTML 列印考卷**：於出題結果頁與`練習紀錄`組卡工具列提供練習組編號、預設不勾選的「附解答頁」勾選框與「列印考卷」按鈕；專用 `#printSheet` 與 `@media print` 隱藏非考卷 UI，以 A4 雙欄留白排版（每頁最多 6 題，含練習組編號、日期、手寫作答空白與 `renderRichText` 上標），勾選「附解答頁」時於分頁後印出題號、KaTeX 答案與所屬題型名稱。

### 最終驗證

- `uv run pytest`：251 passed（新增 `test_db` 9 個、`test_schema` 4 個、`test_api` 9 個）。
- `uv run ruff check .`、`uv run ruff format --check .`：全部通過（89 files）。
- Playwright（Chromium + `FakeSolver`／`RichFakeSolver`）於 `1440×900` 與 `390×844` 雙視口驗證全過：跨大分類多選、「全選本類」、抽樣提示、混合出題與防暴雷揭示、練習紀錄驗收、單題型出題、雙欄列印視圖、無解答頁 1 頁／含解答頁 2 頁／10 題含解答頁 3 頁 A4 PDF 分頁、無橫向溢出、無 console／page error。
- 實機驗收（2026-12-10）：使用者實機測試通過；並依實機 `api.z.ai` 429 限流回饋改為依序逐題生成，記錄於 [INSIGHT.md](INSIGHT.md)。

### 已知限制（記錄供日後參考）

- 各題型題數採總題數自動均分，不支援手動個別指定題數（見 spec §3 out of scope）。
- 考卷輸出採瀏覽器 HTML `window.print()`，不於伺服器端產出 PDF。
- 練習紀錄未提供分頁或依多題型篩選，亦無錯題推薦與 OCR 自動批改。

## spec 0022：模型呼叫序列化

- 完成日期：2026-12-10
- 來源：[spec 0022：模型呼叫序列化](specs/0022-模型呼叫序列化.md)（7 個工作項目全部完成；依 spec 0021 retro 決議開立）
- 相關決策：[ADR 0015：模型呼叫的併發策略](adr/0015-模型呼叫的併發策略.md)

### 內容摘要

- spec 0021 為了平行出題移除的 `LlmSolver` 全域鎖加回來，改成 `asyncio.Semaphore`：`app/config.py` 新增 `LLM_MAX_CONCURRENT_CALLS = 1`，`LlmSolver._ask()` 在 semaphore 內呼叫 runner，解題、出題、類題講解、題型卡與重試共用同一個上限；`get_solver()` docstring 恢復「鎖必須共用、不能每個請求建新的 solver」。
- 出題對外行為不變：請求內仍一次一題、依序 `await`。
- 新增測試：`test_llm_solver_serializes_concurrent_calls`、`test_llm_solver_concurrency_limit_follows_argument`（`tests/test_llm_solver.py`）、`test_get_solver_is_shared_across_requests`、`test_practice_set_generates_items_sequentially`（`tests/test_api.py`）。拿掉 semaphore 或把出題改回 `asyncio.gather` 時，對應測試會失敗（已實測）。
- 文件：新增 ADR 0015；`INSIGHT.md` 的 429 條目改連 ADR 0015；spec 0021 的「平行生成」描述改成「依序逐題生成」並加修訂紀錄；刪除 `HISTORY.md` spec 0014 段落底下錯放的 429 補記（spec 0021 段落已有）。

### 最終驗證

- `uv run pytest -q`：255 passed；`uv run ruff check .`、`uv run ruff format --check .` 全過。

## 發版 v0.2.0

- 發版日期：2026-12-10；tag `v0.2.0`；內容見 `CHANGELOG.md` 的 [0.2.0]。
- 涵蓋：[spec 0020](specs/0020-模型連線改走OpenAI相容API.md)（模型連線改走 OpenAI 相容 API，breaking）、[spec 0021](specs/0021-考前複習多選題型與考卷列印.md)（多題型練習組與考卷列印）、[spec 0022](specs/0022-模型呼叫序列化.md)（模型呼叫序列化）。

## spec 0023：前端引入 eslint

- 完成日期：2026-12-11
- 來源：[spec 0023：前端引入 eslint](specs/0023-前端引入eslint.md)（5 個工作項目全部完成；源自 `IDEAS.md`）

### 內容摘要

- repo 根目錄新增 `package.json`（只有 lint 開發依賴 `eslint` 9、`@eslint/js`、`globals`）、`package-lock.json`、`eslint.config.js`（flat config，只檢查 `app/static/**/*.js`）。
- `CODING_STANDARDS.md` 規則 21、22、23、29 改為 lint（`no-restricted-syntax`，錯誤訊息標注規則編號）；`index.html` 的 `on*` 屬性改由 `test_index_html_has_no_inline_event_handlers` 檢查；規則 24、25 註明 eslint 管不到，維持人工 review。
- 修掉既有 2 處 `innerHTML`（考前複習空狀態改用複製節點還原），基準數量 0。
- 新增 `verify/frontend_lint.py` 與 CI `frontend-lint` job（`npm ci`、`npm run lint`）。

### 最終驗證

- `npm run lint`、`uv run python verify/frontend_lint.py`：0 違規。
- `uv run pytest -q`、`uv run ruff check .`、`uv run ruff format --check .` 全過。

## 開放 `LLM_TIMEOUT_SECONDS` 環境變數

- 完成日期：2026-12-11
- 來源：[spec 0020](specs/0020-模型連線改走OpenAI相容API.md) §7 Q5 的後續（頂端修訂紀錄）；原列在 `IDEAS.md`，小改動直接做，不另開 spec。

### 內容摘要

- `app/config.py`：`LLM_TIMEOUT_SECONDS` 改由環境變數讀取（`env_positive_seconds`），預設 `LLM_DEFAULT_TIMEOUT_SECONDS = 120`；不是數字、零、負數、`nan`、`inf` 一律退回預設並留 `WARNING` log，不讓 app 起不來。整數秒保持 `int`，逾時錯誤訊息顯示「超過 600 秒沒有回完」而不是「600.0 秒」。
- `LLM_MAX_CONCURRENT_CALLS` 旁補註：逾時從各呼叫拿到 semaphore、送出請求才起算，排隊時間不算（[spec 0022](specs/0022-模型呼叫序列化.md) 行為不變）。
- `.env.example`、README（英／中）、`TECHSTACKS.md`、`GLOSSARY.md`、`CHANGELOG.md` [Unreleased] 同步；`IDEAS.md` 移除該條想法。
- 新增測試（`tests/test_llm_client.py`）：`test_timeout_defaults_to_120_seconds_when_env_is_unset`、`test_timeout_follows_env_when_set`、`test_invalid_timeout_env_falls_back_to_default_with_warning`、`test_config_reads_timeout_from_env_on_load`、`test_timeout_error_message_shows_configured_seconds`。

### 最終驗證

- `uv run pytest -q`：264 passed；`uv run ruff check .`、`uv run ruff format --check .` 全過。

## spec 0027：圖與數字比例一致驗證

- 完成日期：2026-12-17
- 來源：[spec 0027：圖與數字比例一致驗證](specs/0027-圖與數字比例一致驗證.md)（7 個工作項目全部完成；源自 owner 2026-12-17 抓到 `practice_item` id=10 的圖比例錯誤）
- 相關 spec：[spec 0025：幾何題配圖](specs/0025-幾何題配圖.md)（答案重算與退回流程沿用）、[spec 0026：類題出題接地於題型範例](specs/0026-類題出題接地於題型範例.md)

### 內容摘要

- owner 抓到 id=10：題目已知 AD=BC=10、AE=4、AB=x+7，模型卻把 AB 畫成 12、AE 畫成 5，圖看起來像正方形且 AE 比 EB 大；spec 0025 的驗證因答案含 `x` 直接跳過，抓不到這種圖錯。
- `app/figure.py` 新增 `verify_scale_consistency(figure, problem_text)`：純數值邊標籤算 `ratio = 座標歐氏長度 / 標籤數值`，與所有數值標籤的中位數 `k` 比對，`|ratio - k| / k > FIGURE_SCALE_TOLERANCE`（0.05）判 `mismatch`；長方形外框（4 頂點且題目含「長方形」或四頂點直角）另檢查對邊座標長度相等；含 `x` 與未標的邊不判 mismatch；數值標籤少於 2 個判 `unverifiable`。`verify_practice_item` 開頭先跑比例檢查，`mismatch` 立即退回（含 `x` 面積題也先擋）；其餘沿用 spec 0025 流程，兩次不符仍丟 `SolverError`。
- `app/config.py` 新增 `FIGURE_SCALE_TOLERANCE = 0.05`、`FIGURE_RECTANGLE_POINT_COUNT = 4`、`FIGURE_MIN_NUMERIC_LABELS = 2`。
- `app/agent/prompts.py` figure 規則補：同一張圖的已知數字共用同一比例尺、座標長度比例與標籤數字一致、長方形對邊座標等長、未知（含 `x`）或未標的邊不可與已知數字矛盾。
- spec 0025 實例 1（L 形階梯 A→F 標 5 但座標長 8）只是示意座標；`tests/test_figure.py` 的 `LADDER_FIGURE` 與 `verify/spec0025/serve_0025.py` 的示範資料把 A→F 標籤改「8」、周長答案改「4x+17」，spec 0025 §2.3 加註。
- 測試：`tests/test_figure.py` 新增 id=10 mismatch（detail「邊標籤 A→E=4 在圖上的座標長度比例（1.25）與其他已知數字（1）不一致」）、正確比例版、含 x 不誤判、少於 2 個數值標籤 unverifiable、非長方形不誤判、長方形對邊不等長 mismatch；`tests/test_llm_solver.py` 新增比例不符退回一次後通過的測試與 prompt 關鍵字斷言。
- 實際用 `data/boymath.db` 跑：id=10 為 `mismatch`；id=4–9 含 x 面積題為 `unverifiable`；id=1–3 純數字題為 `ok`。

### 最終驗證

- `uv run pytest -q`：359 passed, 1 warning（既有 StarletteDeprecationWarning）；`uv run ruff check .` 全過、`uv run ruff format --check .` 104 files already formatted、`npm run lint`（eslint --max-warnings=0）全過。
- 未動 `data/boymath.db`；未 push／merge／開 PR。

## spec 0026：類題出題接地於題型範例

- 完成日期：2026-12-17
- 來源：[spec 0026：類題出題接地於題型範例](specs/0026-類題出題接地於題型範例.md)（5 個工作項目全部完成；源自 owner 2026-12-17 回報考前複習出題品質問題）
- 相關 spec：[spec 0025：幾何題配圖](specs/0025-幾何題配圖.md)（figure 契約與含 `x` 答案跳過驗證的行為沿用不改）

### 內容摘要

- owner 回報：考前複習選題型「長方形內的斜三角形（割補法）」（pattern id 1）出 1 題，圖正常但題目退化成純數字面積題（AB=10、BC=6、AE=4、BF=2 求三角形 DEF 面積），完全沒有未知數 `x`；原題（problem id 1）是「…計算三角形 DEF 的面積為多少平方單位？（以含 x 的式子表示）」，答案「6x+21 平方單位」。
- 根因：`prompts.practice_prompt(pattern_name, count)` 只收到題型名稱，沒有收到該題型的原始範例題目與題型卡（`pattern.guide_json`）；題型卡本身只描述割補法步驟、沒提未知數 `x`。
- `app/agent/prompts.py`：`practice_prompt` 簽名擴充為 `practice_prompt(pattern_name, count, guide=None, examples=())`；有範例時注入「這個題型的原始範例題目（N 題）」段落（題目與答案）與「類題必須沿用上面原始範例題目的題型結構、問法與答案形式」規則（含 `x` 的示範與「不得退化成純數字計算題」）；有 `guide` 時注入題型卡的看到什麼特徵／思考動作／工具／易錯點／驗算與符合卡上特徵的規則；無範例或無卡時不輸出該段、不報錯。
- `app/config.py`：新增 `PRACTICE_PROMPT_MAX_EXAMPLES = 2`（注入範例上限，控制 prompt 長度）。
- `app/agent/service.py`：`Solver`、`FakeSolver`、`LlmSolver` 的 `generate_practice` 簽名同步加入 `guide=None, examples=()`，`LlmSolver` 轉傳給 `practice_prompt`。
- `app/routers/practice.py`：新增 `_pattern_examples(conn, pattern_row)`（`db.list_problems_by_pattern` 取前 `PRACTICE_PROMPT_MAX_EXAMPLES` 題的 `(problem_text, answer)`）；`_generate_item` 以 `parse_pattern_guide(pattern_row["guide_json"])` 取題型卡並把 `guide`、`examples` 傳給 `solver.generate_practice`。
- `app/figure.py` 與 spec 0025 的 figure 契約、驗證流程完全不動；含 `x` 的面積答案仍走既有 `unverifiable` 跳過不退回。
- 測試替身簽名同步：`tests/test_api.py`（FlakySolver／NotConfigured／ConcurrencyTrackingSolver 與新增 SpySolver）、`tests/test_failures.py`（BrokenSolver／NotConfiguredSolver）、`verify/spec0025/serve_0025.py`（FigureFakeSolver）。
- 新增測試：`tests/test_llm_solver.py` 的 `test_practice_prompt_includes_examples_and_keeps_unknown_structure`、`test_practice_prompt_without_examples_falls_back_to_name_and_guide`、`test_generate_practice_passes_guide_and_examples_to_runner`；`tests/test_api.py` 的 `test_practice_set_passes_pattern_examples_and_guide_to_solver`、`test_practice_set_without_examples_still_generates`。
- 附帶修正：`tests/test_llm_client.py::test_wraps_timeout_as_llm_error` 在 `.env` 設 `LLM_TIMEOUT_SECONDS=300` 的本機環境會失敗（前一個 reload 測試殘留 300），改為 monkeypatch `LLM_TIMEOUT_SECONDS=120`，與環境無關（HEAD 上原本就會失敗的既有測試）。

### 最終驗證

- `uv run pytest -q`：352 passed, 1 warning（既有 StarletteDeprecationWarning）；`uv run ruff check .` 全過、`uv run ruff format --check .` 103 files already formatted、`npm run lint`（eslint --max-warnings=0）全過。
- 未動 `data/boymath.db`；所有測試用 tmp DB。
- 未實機用真的模型重跑 pattern id 1 出題（prompt 內容以測試鎖住）。

## spec 0025：幾何題配圖

- 完成日期：2026-12-17
- 來源：[spec 0025：幾何題配圖](specs/0025-幾何題配圖.md)（10 個工作項目全部完成；源自 `IDEAS.md`「自動圖解」的幾何題部分）
- 相關決策：[ADR 0017：題目配圖資料與前端渲染](adr/0017-題目配圖資料與前端渲染.md)

### 內容摘要

- owner 2026-12-17 核准 Q1–Q6 全部照草案建議：含 `x` 無法重算就標記跳過不退回、陰影面積取 hatch 合計、新增 `sympy>=1.13`、分享包帶 figure 並升版相容、拍題本輪不產 figure、`figure.js` 獨立檔。程式只驗「圖、題目、答案三方數字一致」的機械部分，讀不懂題目不得退回。
- `app/schema.py`：`FigurePoint`／`FigurePolygon`／`FigureEdgeLabel`／`Figure`（頂點 id 單一英文字母、id 不重複、引用一致的驗證），`PracticeItem.figure` 選填。
- `app/db.py`：`practice_item.figure_json`、`problem.figure_json`（`_add_column_if_missing` migration，舊資料 NULL）；存取函式讀寫 figure JSON。
- `app/agent/prompts.py`：`practice_prompt` 新增 figure 格式與規則（不需圖就省略、不用 SVG、不得標直角）；`FakeSolver` 範例題改為長方形 ABCD（3×4，面積 12）。
- `app/figure.py`：shoelace 面積、外框周長（有 `edge_labels` 用 sympy 運算式，沒有才用兩點距離）、直角偵測輔助、`verify_practice_item` 回 ok／mismatch（帶差異訊息）／unverifiable；含變數面積、讀不出重算對象一律 not verifiable 跳過。
- `app/agent/service.py`：`_parse_items` 接入圖形驗證，mismatch 走既有 `retry_message` 重試一次，兩次不符丟 `SolverError`；`verification_notes` 寫進 `agent_call` 的文字摘要。
- `app/static/figure.js`：`renderFigure` 以 `createElementNS` 畫 inline SVG（`role="img"`、`aria-label="幾何圖形"`），主題色全走 CSS 變數（`--figure-ink`／`--figure-fill`／`--figure-hatch`／`--figure-bg`），直角記號依水平／垂直自動偵測，hatch `<pattern>` id 每張圖唯一，頂點字母 `<text>`，邊標籤走 `renderRichText`、沿邊中垂線往外放且留白避免撞端點字母。
- 類題卡、練習紀錄與題庫題目卡顯示圖；列印考卷 `renderPrintQuestionPage` 加圖，`@media print` 覆寫圖色為白底深墨、`break-inside: avoid`。
- `app/bundle.py`：`_problem_entry` 有 figure 才寫（`by_alias=True` 讓 `from` 欄位正確），`format_version` 升為 2，舊包（version 1）照常匯入，非法 figure 拒絕。
- `docs`：ADR 0017、GLOSSARY 三個詞條（題目配圖 figure、邊標籤 edge_label、直角記號 right_angle_mark）、IDEAS 該想法已移除、STRUCTURE／CHANGELOG 同步。

### 最終驗證

- `uv run pytest -q`：347 passed；`uv run ruff check .`、`uv run ruff format --check .`、`npm run lint` 全過。
- `verify/spec0025/flow.py`（搭配 `verify/spec0025/serve_0025.py`、FakeSolver）1440／390 px：L 形階梯與斜線陰影長方形顯示圖、直角記號自動出現、hatch pattern id 不撞號、邊標籤 `x+3`／`3x-5` 可讀、純文字題沒有圖；練習紀錄與列印考卷都有圖且不溢出；console 無 error、無橫向溢出。

## spec 0024：家長報告書

- 完成日期：2026-12-12
- 來源：[spec 0024：家長報告書](specs/0024-家長報告書.md)（10 個工作項目全部完成；源自 `IDEAS.md`）
- 相關決策：[ADR 0016：練習紀錄加重寫次數與需要協助](adr/0016-練習紀錄加重寫次數與需要協助.md)（部分修改 ADR 0011）

### 內容摘要

- owner 2026-12-12 核准 §7 Q1–Q9 全部照建議：重寫次數＋需要協助（家長標記）、事實即時＋敘述存檔、手動按鈕、週一到週日本機時區、門檻 `NEEDS_PRACTICE_REDO_THRESHOLD = 2`（或任一題需要協助）、禁用詞以測試鎖住、UI 放練習紀錄下方、模型失敗不產生模板報告、寫 ADR 0016。
- `practice_item` 加 `redo_count`、`assisted`（`_add_column_if_missing` migration，舊資料補 0）；`POST …/redo`（`delta` 只收 ±1，最低 0）、`POST …/assist`；練習紀錄類題卡加「再寫一次 ×N」「−1」「需要協助」（`aria-pressed`、✓、44px）。
- `app/report.py`：週界、`build_report_facts`（學會、新學會、第一次碰到的大分類、出題未驗收、需要多練習、題型覆蓋、最多 3 條下一步）、`BANNED_REPORT_TERMS`、`report_problems`（句數 3–5、條數不超過事實、「」名稱必須在事實裡、挖掉題型名與大分類名後檢查禁用詞）。
- `parent_report_prompt`、`ParentReport`、`LlmSolver.generate_parent_report`（共用 semaphore、驗證失敗重試一次）、`FakeSolver` 模板（只給測試與 verify）；`agent_call.kind = parent_report`。
- `parent_report` 資料表；`app/routers/reports.py` 的 `GET`／`POST /api/reports/weekly`；考前複習面板「家長報告」收合區塊（週切換、產生／重新產生、過時提示、三段清單、題型覆蓋）。

### 最終驗證

- `uv run pytest -q`：321 個全過；`uv run ruff check .`、`uv run ruff format --check .`、`npm run lint` 全過。
- `verify/spec0024/flow.py`（搭配 `verify/serve_0024.py`）1440／390 px：加一、減一到 0 停住、切換協助、重整後保留、無活動週不顯示產生鈕且不能切到未來、產生報告、驗收後出現過時提示並可重新產生；無 console error、無橫向溢出。
- 未用真的模型實機產生過報告（測試與 verify 都是 FakeSolver／假 runner）；口吻需 owner 實機看過再調 prompt。
