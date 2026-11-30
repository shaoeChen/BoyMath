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

課本或講義的一章，底下可以有很多題型。

- 例：「分數四則運算」、「因數與倍數」。
- 應避免的同義詞：章、類別、category、problem_type 的中文口語（文件用「大分類」）。
- 對應：`problem_type` 資料表、`app/routers/categories.py`。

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

一次生成的一批類題。

- 應避免的同義詞：複習組、測驗、exam。
- 對應：`practice_set` 資料表、`app/routers/practice.py`。

### 題庫 library

已歸檔的大分類、題型與題目的集合，是「翻題庫」入口看到的東西。

- 應避免的同義詞：資料庫、收藏、database（那是指 SQLite）。
- 對應：題型查詢相關端點。

## 動作

### 拍題 capture

用 webcam 把題目拍成圖片並上傳的動作。

- 在桌機以 `localhost` 開啟時走頁內相機；平板透過區網開啟時走系統相機（`capture`），因為非安全來源拿不到頁內相機，見 [ADR 0007](adr/0007-區網以HTTP提供拍照走原生相機.md)。
- 應避免的同義詞：拍照、掃描、scan。
- 對應：`POST /api/problems`。

### 考前複習 practice

選一個題型、請 agent 生成類題、小孩自己在紙筆上算的流程。系統不記錄作答。

- 應避免的同義詞：測驗、考試、exam。
- 對應：`POST /api/practice-sets`。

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

### 改題型 problem_retype

把單一題目改掛到同一個大分類底下的另一個題型，或當場建立的新題型。

- 只限同一個大分類；跨大分類要搬整個題型。
- 應避免的同義詞：換題型、重新分類、reclassify。
- 對應：`PATCH /api/problems/{id}/pattern`、`app/routers/problems.py`。

### 刪除題目 problem_delete

把一道題目、它的解題步驟與照片從題庫移除；題型、大分類與題型卡保留。

- 應避免的同義詞：移除題目、delete problem。
- 對應：`DELETE /api/problems/{id}`、`app/routers/problems.py`。

## 系統元件

### 解題服務 solver

把圖片或題目文字送給 agent，取回驗證過的解題流程的模組。

- 對應：`app/agent/service.py`。

### agent 呼叫紀錄 agent_call

每一次 agent 呼叫的完整輸入與輸出，用於除錯。

- 對應：`agent_call` 資料表、`app/agent/pi_client.py`。
