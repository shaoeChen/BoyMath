# 領域詞彙表

使用本表詞彙溝通。需要新詞時先提案，經同意後才寫入。
新名稱不得與既有詞彙衝突，包括框架裡的通用詞，例如 component、model、view。

## 核心名詞

### 題目 problem

小孩拍下來或拍過的一道數學題。

- 包含：圖片、題目文字、答案、所屬大分類與題型。
- 應避免的同義詞：試題、題、question、item。
- 對應：`problem` 資料表、`app/routers/problems.py`。

### 解題流程 solution

針對一道題目或類題的一連串解題步驟，是前端要呈現的內容。

- 拍題的題目會落地在 `solution_step`；類題不落地，只在小孩按「看解題過程」時由 agent 產生，見 [ADR 0002](adr/0002-類題的解題流程按需生成.md)。
- 應避免的同義詞：解法、解答、解析、answer。
- 對應：`solution_step` 資料表、[ADR 0001](adr/0001-解題流程結構化格式.md)。

### 解題步驟 step

解題流程中的「一拍」，含一句觀念說明、一句「為什麼」與一個數學式。

- 欄位：`no`（序號，從 1 連續遞增）、`say`（觀念說明）、`why`（為什麼要做這一步；新流程必填，舊資料可為空）、`math`（KaTeX 字串）。
- 應避免的同義詞：步驟、拍、frame。
- 對應：`solution_step` 資料表。

### 題目思考 thinking

一道題目的破題句與 3 到 4 個「問／答」，放在解題步驟之前，讓小孩先想再看。

- 存在 `problem.thinking_json`；舊題沒有這個欄位時，前端不顯示。
- 應避免的同義詞：思考引導、提示、hint。
- 對應：`problem.thinking_json`。

### 破題句 key_move

題目思考裡最重要的一句話，指出這題最關鍵的一步。

- 對應：`problem.thinking_json` 的 `key_move`。

### 類題的解題流程 practice_solution

小孩按「看解題過程」時才產生的類題解題流程，一次全部展示，不落地。

- 應避免的同義詞：類題解析、詳解。
- 對應：`app/schema.py` 的 `PracticeSolution`、`POST /api/practice-sets/{id}/items/{no}/solution`。

### 大分類 category

使用者定義的主題桶，底下可以有很多題型；不是課本目錄或章節。agent 不得自動建立大分類，對不到的名稱收斂到保留的「其他」。

- 例：本次整理後的「指數」、「科學記號」、「因數與倍數」、「分數四則運算」。
- 只有使用者能透過 `POST /api/categories` 明確建立新大分類。
- 應避免的同義詞：章、章節、課本目錄、類別、category、problem_type 的中文口語（文件用「大分類」）。
- 對應：`problem_type` 資料表、`app/routers/categories.py`、[ADR 0009](adr/0009-大分類由使用者定義.md)。

### 解析 resolve

伺服器把 agent 或使用者給的名稱，依正規化、alias 與模糊比對收斂到既有大分類；對不到就進「其他」。只做收斂，不自動建立大分類。

- 題型只做精確與正規化比對，不做模糊自動合併，避免把不同教法併掉。
- 對應：`app/topics.py`。

### 題型 pattern

大分類底下一個具體、可重複使用的解法模式，是題型卡的歸屬單位。

- 例：「部分的部分（兩層分率）」、「最大公因數」。
- 一個題型只屬於一個大分類；同一個題型可以有很多題目。
- 應避免的同義詞：小分類、子分類、subtype。
- 對應：`pattern` 資料表、`problem.pattern_id`、`app/routers/patterns.py`。

### 題型卡 pattern_guide

每個題型一張的教學卡：看到什麼特徵、先做哪幾個思考動作、用什麼工具、哪裡容易錯、怎麼驗算。

- 存在 `pattern.guide_json`，同一個題型重複使用；由 agent 產生，可以重新生成、手動編輯或改名。
- 應避免的同義詞：教學卡、攻略、type card。
- 對應：`pattern.guide_json`、`POST`／`PATCH /api/patterns/{id}/guide`。

### 類題 practice_item

agent 依某個題型生成、供考前練習的相似題目。

- 應避免的同義詞：練習題、相似題、例題。
- 對應：`practice_item` 資料表。

### 練習組 practice_set

一次生成的一批類題，可包含單一題型或多個題型（每道類題各自歸屬一個題型），見 [ADR 0014](adr/0014-多題型練習組與類題歸屬.md)。

- 應避免的同義詞：複習組、測驗、exam、考卷（紙本輸出僅為練習組的列印視圖）。
- 對應：`practice_set` 資料表、`app/routers/practice.py`。

### 練習紀錄 practice_log

歷次練習組與項目的集合，複習面板中的「練習紀錄」區塊。

- 依產生時間倒序，預設 limit 50；供家長事後找回舊練習組、逐題核對與驗收。
- 應避免的同義詞：題目歷史、練習歷史、作答紀錄。
- 對應：`GET /api/practice-sets`、考前複習面板的「練習紀錄」區塊、[ADR 0011](adr/0011-練習驗收.md)。
- 也是家長報告的資料來源：驗收、重寫次數與需要協助標記都由這裡讀出，見 [spec 0024](specs/0024-家長報告書.md)。

### 題庫 library

已歸檔的大分類、題型與題目的集合，是「翻題庫」入口看到的東西。

- 應避免的同義詞：資料庫、收藏、database（那是指 SQLite）。
- 對應：題型查詢相關端點。

### 分享包 bundle

可以匯出、可以匯入的單一 JSON 檔，內含一個大分類、一個題型或一個練習組（類題依題型歸類）的題型卡、題目與解題流程。

- 只有文字，不含照片與 `agent_call`；身分用名稱，不用 id；類題的 `steps` 是空陣列、`thinking` 是 null，選填 `tip` 與 `figure` 照帶。
- 應避免的同義詞：備份檔（用途不同）、壓縮檔、export 檔。
- 對應：`app/bundle.py`、`GET /api/export`、`POST /api/import`、[ADR 0008](adr/0008-分享包格式與匯入合併.md)。

### 家長報告 parent_report

依一週的練習紀錄，由程式整理事實、再由模型寫成的敘述性週報：學了什麼、哪裡需要多一點練習、下一步建議，加上題型覆蓋。不是成績單。

- 情境句：「週日晚上打開家長報告，看這週學了什麼」「家長報告說相遇問題需要多一點練習」。
- 一週＝週一到週日，以伺服器本機時區計；家長手動按「產生這週報告」，敘述存檔、事實每次即時算，兩者不同時提示可以重新產生。
- 全文不得出現 `BANNED_REPORT_TERMS` 的禁用詞（分數、排名、比較、指責字眼）；週起點格式錯、不是週一或在未來時回 422 `invalid_week`。
- 應避免的同義詞：成績單、評量、考核、週報表、report card；「報告」單用時容易與 bug 回報、測試報告混淆，文件中寫全名。
- 對應：`parent_report` 資料表、`app/report.py`、`app/routers/reports.py`、`GET`／`POST /api/reports/weekly`、`agent_call.kind = parent_report`、`ParentReport`、`generate_parent_report`、`parent_report_prompt`、`BANNED_REPORT_TERMS`、錯誤 reason `invalid_week`、[spec 0024](specs/0024-家長報告書.md)。

### 報告事實 report_facts

程式從練習紀錄算出、交給模型改寫的結構化資料；模型只能使用其中的內容。不含題目文字與答案。

- 應避免的同義詞：統計、分析結果、數據。
- 對應：`app/report.py` 的 `build_report_facts`、`NEEDS_PRACTICE_REDO_THRESHOLD`、`app/schema.py` 的 `ReportFacts`。

### 題型覆蓋 pattern_coverage

每個大分類底下，曾經驗收過的題型數與題型總數，以及還沒碰過的題型；用整數敘述，不換算成百分比。

- 情境句：「指數的題型覆蓋：5 個題型中驗收過 3 個」。
- 應避免的同義詞：覆蓋率（暗示百分比）、完成度、進度條、技能樹（已改做題型地圖，見該條）。
- 對應：`ReportFacts.coverage`。

### 題型地圖 pattern_map

題庫面板裡依大分類列出題型與星等的唯讀畫面，給小孩看累積的成果。

- 情境句：「打開題型地圖，看看哪些題型有三顆星」。
- 不顯示百分比、排名，也不寫還差幾組。
- 應避免的同義詞：技能樹、成就、進度表。
- 對應：`app/static/app.js` 的 `showPatternMap`、`#patternMap`、[spec 0034](specs/0034-題型地圖.md)。

### 完成組數 accepted_set_count

一個題型有多少個練習組，至少有一道歸屬該題型的類題已驗收。

- 情境句：「負指數完成 4 組了」。
- 同一練習組驗收多題仍只算一組；混合題型的練習組，每個題型分開算。
- 應避免的同義詞：練習次數、出題次數（`practice_set_count` 是出過幾組，不論有沒有驗收）。
- 對應：`PatternSummary.accepted_set_count`、`PracticeItemAcceptResponse.accepted_set_count`。

### 星等 star_level

由完成組數換算的 0 到 3 顆星；完成 1、3、6 組各得一顆。

- 情境句：「負指數的星等升到兩顆星」。
- 即時算出、不存檔；重寫次數與需要協助不影響星等。
- 應避免的同義詞：等級、分數、熟練度。
- 對應：`app/static/app.js` 的 `STAR_THRESHOLDS`、`starLevel`。

## 動作

### 拍題 capture

用 webcam 把題目拍成圖片並上傳的動作。

- 在桌機以 `localhost` 開啟時走頁內相機；平板透過區網開啟時走系統相機（`capture`），因為非安全來源拿不到頁內相機，見 [ADR 0007](adr/0007-區網以HTTP提供拍照走原生相機.md)。
- 應避免的同義詞：拍照、掃描、scan。
- 對應：`POST /api/problems`。

### 考前複習 practice

選一個或多個題型、請 agent 生成類題、小孩自己在紙筆上算的流程（支援螢幕練習與列印雙欄紙本考卷）。系統不記錄小孩的作答過程，但記錄家長的驗收、重寫次數與需要協助標記，見 [ADR 0011](adr/0011-練習驗收.md) 與 [ADR 0014](adr/0014-多題型練習組與類題歸屬.md)。

- 應避免的同義詞：測驗、考試、exam。
- 對應：`POST /api/practice-sets`、「練習紀錄」區塊。

### 驗收 accept

家長確認小孩手寫同類題的過程與答案無誤、標記該題通過的動作。

- 只記「通過」單態；取消＝誤點修正，直接清空、不保留歷史事件，見 [ADR 0011](adr/0011-練習驗收.md)。
- 驗收仍為單態；重寫次數與需要協助是另外兩個家長標記，取消驗收不會清空它們，見 [ADR 0016](adr/0016-練習紀錄加重寫次數與需要協助.md)。
- 應避免的同義詞：確認、勾卡、蓋章、批改。
- 對應：`practice_item.accepted_at`、`POST /api/practice-sets/{set_id}/items/{item_no}/accept`。

### 重寫次數 redo_count

家長核對紙本後請小孩再寫一次的次數，由家長在練習紀錄按「再寫一次」累加；可減一修正誤點，最低 0。

- 應避免的同義詞：錯誤次數、錯題數、重試（`retry` 已用於模型驗證失敗的重試，見 `prompts.retry_message`）、嘗試次數。
- 對應：`practice_item.redo_count`、`POST /api/practice-sets/{set_id}/items/{item_no}/redo`、[ADR 0016](adr/0016-練習紀錄加重寫次數與需要協助.md)。

### 需要協助 assisted

家長標記這題是陪著講、或看了解題過程才寫出來的；再按一次取消。

- 應避免的同義詞：用了提示（提示是類題的 `tip`，一律顯示，系統看不到有沒有用）、求救、作弊。
- 對應：`practice_item.assisted`、`POST /api/practice-sets/{set_id}/items/{item_no}/assist`、[ADR 0016](adr/0016-練習紀錄加重寫次數與需要協助.md)。

### 合併大分類 category_merge

把一個大分類的題型與題目搬到另一個大分類，來源大分類刪除；同名題型合併，目標已有卡時保留目標的卡。

- 應避免的同義詞：合併分類、merge type。
- 對應：`POST /api/categories/merge`、`app/routers/categories.py`。

### 大分類改名 category_rename

把大分類的名稱換掉；底下的題型、題目與題型卡都不動。

- 名稱撞到別的大分類時直接拒絕，不合併；要合併請用「合併大分類」。
- 應避免的同義詞：改分類名、rename type、重命名。
- 對應：`PATCH /api/categories/{id}`、`app/routers/categories.py`。

### 題型搬移 pattern_move

把一個題型（含它的題目與題型卡）換到另一個大分類。

- 目標大分類已有同名題型時自動合併，規則同 [ADR 0005](adr/0005-大分類合併.md)：目標已有卡保留目標的卡，否則接收來源的卡。
- 應避免的同義詞：移動題型到別章、move type。
- 對應：`POST /api/patterns/{id}/move`、`app/routers/patterns.py`。

### 題型合併 pattern_merge

把同一個大分類底下的數個題型併成一個；題目、練習組與題型卡一起搬，來源題型刪除。

- 目標已有卡時保留目標的卡，目標沒有卡才採用來源的卡；規則同 [ADR 0005](adr/0005-大分類合併.md)，見 [ADR 0010](adr/0010-題型合併.md)。
- 只由使用者或整理腳本明確发起，resolve 不會自動合併（[ADR 0009](adr/0009-大分類由使用者定義.md)）。
- 應避免的同義詞：合併題型、merge pattern、subtype merge。
- 對應：`POST /api/patterns/merge`、`app/db.py` 的 `merge_patterns`。

### 改題型 problem_retype

把單一題目改掛到同一個大分類底下的另一個題型，或當場建立的新題型。

- 只限同一個大分類；跨大分類要搬整個題型。
- 應避免的同義詞：換題型、重新分類、reclassify。
- 對應：`PATCH /api/problems/{id}/pattern`、`app/routers/problems.py`。

### 刪除題目 problem_delete

把一道題目、它的解題步驟與照片從題庫移除；題型、大分類與題型卡保留。

- 應避免的同義詞：移除題目、delete problem。
- 對應：`DELETE /api/problems/{id}`、`app/routers/problems.py`。

### 匯出 export

把一個大分類、一個題型或一個練習組寫成分享包下載的動作；不改動任何資料。

- 應避免的同義詞：備份、下載題庫、backup。
- 對應：`GET /api/export`、`app/routers/bundles.py`。

### 匯入 import

把分享包讀進自己的題庫的動作；同名大分類與題型合併，題目文字相同就跳過。

- 應避免的同義詞：上傳、載入、restore（那是整庫還原）。
- 對應：`POST /api/import`、`db.import_bundle`。

### 匯入批次 import_batch

一次成功匯入的紀錄，以及那次匯入新增的題目集合；每筆記時間、檔名與摘要，新增的題目以 `problem.import_batch_id` 歸屬。

- 情境句：「把昨天匯入的那一批整批刪掉」「打開匯入紀錄，看那次匯了什麼」。
- 應避免的同義詞：匯入歷史、備份批次；「匯入紀錄」指列表本身的口語，不當動作名。
- 對應：`import_batch` 資料表、`problem.import_batch_id`、`GET /api/import-batches`、[ADR 0018](adr/0018-匯入紀錄與批次復原.md)。

### 批次復原 import_revert

把一次匯入新增、目前還在題庫的題目整批刪掉的動作；沿用刪除題目規則，題型、大分類與題型卡保留，匯入後改過題型的題目仍算該批。

- 情境句：「匯錯了，按批次復原」。
- 應避免的同義詞：還原、restore、undo、批次刪除（泛指多選刪除）。
- 對應：`POST /api/import-batches/{id}/revert`、`db.revert_import_batch`、`app_log` `import_reverted`、[ADR 0018](adr/0018-匯入紀錄與批次復原.md)。

### 題目配圖 figure

幾何題附帶的結構化圖形資料（頂點座標、多邊形樣式、邊標籤），由模型輸出、前端畫成 inline SVG。

- 情境句：「這題有題目配圖，列印時圖也會跟著印出來」「題目配圖的邊標籤要跟答案的 x 對得上」。
- 應避免的同義詞：示意圖、插圖、畫布、canvas、SVG（那是渲染結果）。
- 對應：`app/schema.py` 的 `Figure`、`PracticeItem.figure`、`practice_item.figure_json`、`problem.figure_json`、`app/figure.py`、`app/static/figure.js`。

### 邊標籤 edge_label

題目配圖中標在一條邊旁的數字或代數式文字（例：`3`、`x+3`、`3x-5`）。

- 情境句：「邊標籤 `x+3` 要排成數學式，不能露出原始字元」「周長驗證從邊標籤加總」。
- 應避免的同義詞：邊長（只是其中一種）、標註、label。
- 對應：`Figure.edge_labels`。

### 直角記號 right_angle_mark

題目配圖中，轉角兩邊水平／垂直時自動畫出的小正方形；不由模型標示。

- 情境句：「L 形階梯的每個轉角都有直角記號」。
- 應避免的同義詞：直角符號、square mark。
- 對應：`app/static/figure.js` 的直角偵測。

### 朗讀 read_aloud

用 TTS 把解題步驟的觀念說明念給小孩聽的動作；只念每拍的 `say`，不念數學式與「為什麼」。

- 走後端代理呼叫本機 TTS 服務（服務只綁 `127.0.0.1`，瀏覽器連不到）；`.env` 沒設 `TTS_BASE_URL` 時按鈕不顯示，見 [spec 0013](specs/0013-朗讀.md)。
- 應避免的同義詞：語音播放、text-to-speech、念題。
- 對應：`POST /api/speech`、`app/speech.py`。

### 返回鍵 back

平板或瀏覽器的系統返回動作（含從螢幕左側滑返回）；面板開著時等於面板內的「回上一頁」——關閉面板回到首頁，在首頁時維持瀏覽器預設（離開網頁）。

- 情境句：「在題庫面板按返回鍵，回到首頁，不會離開網頁」。
- 面板內的「回上一頁」與 Escape 也搭同一筆瀏覽器歷史（`history.pushState`／`popstate`），不逐層返回面板內的階段；重新整理不還原面板，見 [spec 0031](specs/0031-平板返回鍵回到首頁.md)。
- 應避免的同義詞：上一頁按鈕（指面板內的「回上一頁」）、返回按鈕、右下角箭頭。
- 對應：`app/static/app.js` 的 `openPanel`、`requestClosePanel`、`popstate`。

### 面板 panel

首頁上以全螢幕覆蓋層呈現的三個入口：拍題 `#panel-upload`、題庫 `#panel-library`、考前複習 `#panel-practice`；一次只開一個，關閉即回首頁。

- 情境句：「打開題庫面板」；「返回鍵會關閉面板、回到首頁」。
- 應避免的同義詞：頁面（與整頁導航混淆）、抽屜、彈窗、modal。
- 對應：`app/static/index.html` 的 `.panel`、`app/static/app.js` 的 `showPanel`／`closePanel`。

## 系統元件

### 解題服務 solver

把圖片或題目文字送給 agent，取回驗證過的解題流程的模組。

- 對應：`app/agent/service.py` 的 `LlmSolver`（真的呼叫模型）與 `FakeSolver`（測試與沒有設定模型連線時用）。

### 模型連線 llm_connection

BoyMath 呼叫語言模型的目的地與身分，由 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` 三個設定組成；任何提供 OpenAI Chat Completions 相容介面的服務都可以當模型連線，見 [ADR 0013](adr/0013-模型連線改走OpenAI相容API.md)。

- 情境句：「把模型連線換成本機的 Ollama」「模型連線還沒設定，拍題會回 503」。
- `LLM_BASE_URL` 與 `LLM_MODEL` 都有值才算設定好；`LLM_API_KEY` 可空（本機服務）。
- 應避免的同義詞：路由（與 FastAPI 的 `app/routers/` 衝突）、provider（Pi 時代的用詞）、端點／endpoint（與 API 端點衝突）、後端。
- 選填的 `LLM_TIMEOUT_SECONDS` 調整等一次回覆的秒數（預設 120，`env_positive_seconds` 讀取並檢查是正數）。
- 對應：`app/config.py` 的 `LLM_*` 與 `env_positive_seconds`、`app/agent/llm_client.py`（`chat`、`LlmError`）、`app/agent/errors.py` 的 `LlmNotConfiguredError`、錯誤 reason `llm_not_configured`。

### agent 呼叫紀錄 agent_call

每一次 agent 呼叫的完整輸入與輸出，用於除錯。

- `model` 欄位記 `<LLM_BASE_URL 的 host>/<LLM_MODEL>`，例如 `api.z.ai/glm-5.3-flash`；spec 0020 之前的舊紀錄是 `zai/glm-5.3-flash`。
- 對應：`agent_call` 資料表、`app/agent/recorder.py`。
