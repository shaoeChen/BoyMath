# 已完成工作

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
- 實機：服務跑在 `http://192.168.1.243:8001`，手機連線成功（2026-11-25 使用者回報）；平板的完整拍題流程仍待實機確認。

### 已知限制（記錄供日後參考）

- 頁內相機在區網 IP 一律不可用（見 ADR 0007）；平板只有系統相機，拍完才知道結果。
- 平板切到別的 App 會斷請求，但題目仍會建立；只能靠文案提示到題庫找。
- 沒有認證：同網段任何裝置知道網址就能讀寫題庫。
- 沒有 mDNS 名稱；換 Wi-Fi 或 IP 變動要重打網址。
