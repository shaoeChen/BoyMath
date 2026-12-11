# spec 0020：模型連線改走 OpenAI 相容 API

- 狀態：已完成（2026-12-09；實機冒煙經 owner 驗收通過，見 [HISTORY.md](../HISTORY.md)）。使用者 2026-12-09 在 Orca 聊天核准 [ADR 0013](../adr/0013-模型連線改走OpenAI相容API.md)、§7 Q1–Q5（全部照建議）與 §8 新詞彙。
- 修訂紀錄：2026-12-11 推翻 §7 Q5「本輪不開放」：`LLM_TIMEOUT_SECONDS` 改由環境變數讀取，預設仍 120 秒，無效值退回預設並留 log 警告（見 [HISTORY.md](../HISTORY.md)「開放 `LLM_TIMEOUT_SECONDS` 環境變數」）。
- 來源：2026-12-09 使用者需求「LLM 連接只能用 z.ai coding plan，改成任何 OpenAI 相容的 API 路由（可設定 base URL、API key 就能接上）」。
- 相關決策：[ADR 0013：模型連線改走 OpenAI 相容 API](../adr/0013-模型連線改走OpenAI相容API.md)（已核准）；取代 [spec 0001](0001-mvp.md) §2.3、§2.4。

## 1. 要解決的問題

### 使用者情境

1. 家長手上是 OpenAI（或 OpenRouter、Groq……）的金鑰，不是 z.ai 的；想在 `.env` 填 base URL、金鑰與模型名稱就讓 BoyMath 解題，不用改程式。
2. 家長家裡有一台跑 Ollama／LM Studio／vLLM 的電腦，想讓 BoyMath 改用本機的視覺模型，不想付雲端費用；本機服務通常不需要金鑰。
3. 既有使用者（z.ai Coding Plan）升級後，照 README 改 `.env` 三行就能繼續用，行為與原本一致。
4. 開源後的外部使用者 clone 下來，不想裝 Node 與 Pi、不想手改家目錄的 `models.json`，只想 `uv sync` 後填 `.env` 就能跑。

### 現況與證據

模型呼叫鏈：`routers/*` → `deps.get_solver()` → `PiSolver._ask()` → `pi_client.run_pi()` → `providers.resolver.resolve()` → 子行程 `pi --mode rpc ... --provider zai-* --model glm-5.3-flash`。

| 位置 | 綁定 z.ai／Pi 的地方 |
|---|---|
| `app/config.py` | `MODEL_PROVIDER = "zai"`、`MODEL_ID = "glm-5.3-flash"`、`PI_BIN`、`PI_RPC_ARGS`、`PI_TIMEOUT_SECONDS`、`PROBE_TIMEOUT_SECONDS` 寫死 |
| `app/agent/providers.py` | 四個 z.ai 端點寫死在 `ENDPOINTS`；讀 `GLM_API_KEY`、`GLM_BASE_URL`；啟動時用 `max_tokens: 1` 的 chat 請求依序探測 |
| `app/agent/pi_client.py` | 起 Pi 子行程、送 RPC `prompt`、讀 JSONL 事件直到 `agent_settled`；沒金鑰丟 `MissingApiKeyError`、找不到 Pi 丟 `PiNotFoundError` |
| `app/agent/service.py` | `PiSolver`：`asyncio.Lock` 序列化、每種任務「驗證失敗重試一次」；錯誤訊息寫「Pi 兩次……」 |
| `app/agent/errors.py` | `MissingApiKeyError`、`PiError`、`PiNotFoundError` |
| `app/agent/recorder.py` | `agent_call.model` 寫 `zai/glm-5.3-flash` |
| `app/main.py` | lifespan 探測 z.ai 端點；`/api/health` 回 `model` 與 `endpoint`（z.ai label） |
| `app/routers/problems.py`、`practice.py`、`patterns.py` | `MissingApiKeyError` → 503 `missing_api_key`、`PiNotFoundError` → 503 `pi_not_found`、`SolverError` → 502 `agent_failed` |
| `app/static/app.js` | 提示文字「還沒設定 GLM_API_KEY」「找不到 Pi」「找不到可用的 z.ai 端點」 |
| 使用者家目錄 | `~/.pi/agent/models.json` 手動定義四個 z.ai provider，並把 `glm-5.3-flash` 標成吃圖片 |
| `verify/serve_*.py`（8 支） | 以 `GLM_API_KEY=""` 起暫存伺服器 |
| `tests/` | `test_providers.py`、`test_pi_client.py`、`test_pi_solver.py`、`test_failures.py`、`test_api.py`、`test_bundles.py` 依賴上述名稱 |
| 文件 | `README.md`／`README.zh-TW.md`（Pi 需求、`models.json` 全文、z.ai 端點表）、`.env.example`、`CONTRIBUTING.md`、`SECURITY.md`、`docs/TECHSTACKS.md`、`docs/STRUCTURE.md`、`docs/GLOSSARY.md`、`docs/CODING_STANDARDS.md` #17 |

附帶發現：`httpx` 是執行期依賴（`app/agent/providers.py`、`app/speech.py` 都在用），卻只列在 `pyproject.toml` 的 `dev` 群組；`uv sync --no-dev` 會在 import 時失敗。本 spec 改動後模型呼叫完全依賴 `httpx`，一併修正。

不受影響的部分：prompt 內容（`app/agent/prompts.py`）、輸出契約與 Pydantic 驗證（`app/schema.py`）、`agent_call`／`app_log` 資料表結構、朗讀（TTS 本來就走獨立的 `TTS_BASE_URL`）。

## 2. 實作決策

### 2.1 架構

依 [ADR 0013](../adr/0013-模型連線改走OpenAI相容API.md)：移除 Pi，後端直接打 OpenAI Chat Completions 相容端點。

```text
routers/* ── LlmSolver（service.py）── llm_client.chat() ── httpx POST {LLM_BASE_URL}/chat/completions ── 任何 OpenAI 相容服務
          └── FakeSolver（測試與 verify 用，不變）
```

### 2.2 設定面（`.env`）

| 變數 | 必填 | 說明 | 範例 |
|---|---|---|---|
| `LLM_BASE_URL` | 是 | Chat Completions 的 base URL，到 `/v1`（或該服務等價路徑）為止；程式會去掉尾端 `/` 再接 `/chat/completions` | `https://api.openai.com/v1` |
| `LLM_MODEL` | 是 | 送進 request 的 `model` 字串，原樣傳遞 | `gpt-4o-mini`、`glm-5.3-flash` |
| `LLM_API_KEY` | 否（Q3 已定案） | 有值才帶 `Authorization: Bearer <key>`；空字串時不帶這個 header，供本機服務使用 | — |

- 三個值都在 `app/config.py` 讀取一次（與 `TTS_BASE_URL` 同一種寫法），其他模組只讀 `config`。
- 「已設定」的判斷：`LLM_BASE_URL` 與 `LLM_MODEL` 都非空；金鑰可空（Q3）。
- 不提供預設的 base URL 與模型（Q4）：開源使用者一看 `.env.example` 就知道要自己選。
- README 附常見服務對照表（只列已知能用的 base URL 寫法，不保證模型清單）：

| 服務 | `LLM_BASE_URL` | 金鑰 | 備註 |
|---|---|---|---|
| OpenAI | `https://api.openai.com/v1` | 需要 | 選吃圖片的模型 |
| z.ai Coding Plan（global） | `https://api.z.ai/api/coding/paas/v4` | 需要 | 原本的預設路徑；`LLM_MODEL=glm-5.3-flash` |
| z.ai Coding Plan（中國站） | `https://open.bigmodel.cn/api/coding/paas/v4` | 需要 | |
| z.ai 一般付費 | `https://api.z.ai/api/paas/v4` | 需要 | |
| OpenRouter | `https://openrouter.ai/api/v1` | 需要 | |
| Ollama | `http://127.0.0.1:11434/v1` | 不需要 | 要選視覺模型 |
| LM Studio | `http://127.0.0.1:1234/v1` | 不需要 | |

### 2.3 程式面：`app/agent/llm_client.py`（新增，取代 `pi_client.py` 與 `providers.py`）

- 公開函式 `async def chat(message: str, images: Sequence[ImagePart] = (), *, transport: httpx.AsyncBaseTransport | None = None) -> str`，簽名與現在的 `Runner` 相同，`PiSolver` 的 runner 注入點不用改形狀。`ImagePart` 從 `pi_client.py` 搬過來。
- 請求內容（只用各家都支援的最小欄位）：

```json
{
  "model": "<LLM_MODEL>",
  "stream": false,
  "messages": [
    {
      "role": "user",
      "content": [
        {"type": "text", "text": "<prompt>"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,<...>"}}
      ]
    }
  ]
}
```

  - 沒有圖片時 `content` 直接送字串（部分本機服務不接受只有文字的 content 陣列）。
  - 不送 `max_tokens`／`max_completion_tokens`、`temperature`、`response_format`：各家支援度不一（OpenAI 推理模型拒收 `max_tokens`），JSON 解析本來就由 `service._load_json` 容錯。
  - 一次對話只有一則 user 訊息；驗證失敗的重試沿用 `prompts.retry_message()` 整段重送，與現在相同。
- 回覆解析：取 `choices[0].message.content`；是字串就直接用，是 content part 陣列就把 `type == "text"` 的 `text` 串起來；`reasoning_content` 之類的欄位忽略。
- 逾時 `config.LLM_TIMEOUT_SECONDS = 120`（沿用原本 `PI_TIMEOUT_SECONDS` 的值）。
- 錯誤一律轉成 `LlmError`（`SolverError` 的子類），訊息要讓家長知道下一步（憲章、寫法規則 #15）：

| 狀況 | 訊息方向 |
|---|---|
| 連線失敗／DNS／拒絕連線 | 連不到 `<host>`，檢查 `LLM_BASE_URL` 與服務是否開著 |
| 逾時 | `<host>` 超過 120 秒沒有回完 |
| 401／403 | 金鑰被拒，檢查 `LLM_API_KEY` |
| 404 | 路徑或模型不存在，檢查 `LLM_BASE_URL` 是否到 `/v1` 為止、`LLM_MODEL` 是否拼對 |
| 429 | 額度或速率限制，稍後再試 |
| 其他 4xx（含模型不吃圖片） | 附上服務回的 `error.message` 前 200 字 |
| 5xx | 服務端錯誤，附狀態碼 |
| `finish_reason == "length"` | 回覆被截斷，建議換上下文較大的模型 |
| 回覆沒有 `choices` 或內容為空 | 服務回了空內容 |

- 金鑰不得出現在任何 log、`app_log`、`agent_call`、例外訊息中；log 只記 host，不記完整 URL 的 query。
- 不做 HTTP 層的自動重試；既有的「驗證失敗重試一次」保留。

### 2.4 程式面：其他模組

| 模組 | 改動 |
|---|---|
| `app/config.py` | 新增 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`、`LLM_TIMEOUT_SECONDS`；刪除 `MODEL_PROVIDER`、`MODEL_ID`、`PI_BIN`、`PI_RPC_ARGS`、`PI_TIMEOUT_SECONDS`、`PROBE_TIMEOUT_SECONDS`。「有沒有設定」的判斷放在 `llm_client.configured()`（呼叫時才讀 `config`，測試可以 monkeypatch） |
| `app/agent/errors.py` | 新增 `LlmNotConfiguredError(SolverError)`、`LlmError(SolverError)`；刪除 `MissingApiKeyError`、`PiError`、`PiNotFoundError` |
| `app/agent/service.py` | `PiSolver` 改名 `LlmSolver`，預設 runner 改 `llm_client.chat`；錯誤訊息「Pi 兩次……」改「模型兩次……」；`asyncio.Lock` 保留（單機單使用者，也避免撞到雲端方案的併發上限） |
| `app/agent/recorder.py` | `agent_call.model` 改寫 `<LLM_BASE_URL 的 host>/<LLM_MODEL>`，例如 `api.z.ai/glm-5.3-flash`；舊資料不回填 |
| `app/deps.py` | `get_solver()` 回 `LlmSolver()` |
| `app/main.py` | lifespan 不再探測：未設定時 log 警告；偵測到舊變數 `GLM_API_KEY` 有值而 `LLM_*` 未設定時，log 一句遷移提示（見 §2.6）。`/api/health`：已設定回 `{"ok": true, "model": "<LLM_MODEL>", "host": "<host>"}`；未設定回 `{"ok": false, "reason": "llm_not_configured"}` |
| `app/routers/problems.py`、`practice.py`、`patterns.py` | `LlmNotConfiguredError` → 503 `llm_not_configured`（`app_log` event 同名）；刪除 `pi_not_found` 分支；其他 `SolverError` 照舊 502 `agent_failed` |
| `app/static/app.js` | reason 文字：`llm_not_configured` →「還沒設定模型連線，先在 .env 填 LLM_BASE_URL 與 LLM_MODEL」；刪除 `pi_not_found`、`missing_api_key`；health 檢查刪除「找不到可用的 z.ai 端點」那段 |
| `pyproject.toml`／`uv.lock` | `httpx>=0.28` 移到 `[project] dependencies` |
| 刪除 | `app/agent/providers.py`、`app/agent/pi_client.py`、`tests/test_providers.py`、`tests/test_pi_client.py` |

### 2.5 不再探測、不在啟動時打模型

- 原本探測是為了在四個 z.ai 端點中猜對一個；使用者明確填 base URL 後就不需要。
- 啟動時也不打一次「ping」確認連線：各家對最小請求的接受度不同（`max_tokens` 欄位、計費、冷啟動的本機模型可能要數十秒），誤判比不判更糟。連線問題在第一次拍題時以 §2.3 的錯誤訊息呈現，並寫 `app_log`。
- 前端的 health 檢查只判斷「有沒有設定」。

### 2.6 遷移路徑

- **一次切換**（Q2 已定案）：同一個 commit 內移除 Pi 路徑；`CHANGELOG.md` 在 `Unreleased` 的 `Changed` 標註 breaking change。
- 啟動時若 `GLM_API_KEY` 有值、`LLM_*` 未設定：log 警告「`GLM_*` 已停用，請改設 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`，見 README」，`/api/health` 照樣回 `llm_not_configured`。不自動沿用舊值。
- README 新增「從 z.ai／Pi 設定遷移」段落：

```dotenv
# 舊
GLM_API_KEY=xxx
GLM_BASE_URL=coding-global
# 新
LLM_BASE_URL=https://api.z.ai/api/coding/paas/v4
LLM_API_KEY=xxx
LLM_MODEL=glm-5.3-flash
```

  並說明 `~/.pi/agent/models.json` 與全域的 Pi 不再需要，可自行移除。

### 2.7 對既有功能的影響

| 功能 | 影響 |
|---|---|
| 拍題（`POST /api/problems`） | 圖片改走 `image_url` data URL。**選用的模型必須吃圖片**；不吃圖片的模型會回 4xx，顯示 `agent_failed`，`app_log` 留服務的錯誤訊息。README 明寫這個要求 |
| 類題、類題的解題流程、題型卡 | 純文字，任何 chat 模型都能用；輸出品質依模型而異，驗證與重試機制不變 |
| 朗讀（`/api/speech`） | 不受影響；`TTS_BASE_URL` 維持獨立設定，不與 `LLM_BASE_URL` 合併（兩者常是不同服務：TTS 是本機 Kokoro） |
| 分享包、題庫、驗收 | 不碰模型，不受影響 |
| `agent_call` 紀錄 | `model` 欄位格式改變；舊紀錄保留原值 |
| 區網平板 | 不受影響 |
| 安裝需求 | 不再需要 Node／npm／Pi；只要 Python 3.13 + uv |

### 2.8 測試策略

- 全部用 `httpx.MockTransport`，不打真的服務（寫法規則 #17）。
- `tests/test_llm_client.py`（新）至少涵蓋：
  - `test_sends_model_and_text_prompt_to_chat_completions`
  - `test_sends_image_as_data_url_content_part`
  - `test_omits_authorization_header_when_api_key_is_empty`
  - `test_strips_trailing_slash_from_base_url`
  - `test_joins_text_parts_when_content_is_a_list`
  - `test_rejects_reply_truncated_by_length`
  - `test_maps_401_to_api_key_message`、`test_maps_404_to_base_url_or_model_message`、`test_maps_429_to_rate_limit_message`
  - `test_wraps_connect_error_and_timeout_as_llm_error`
  - `test_never_puts_api_key_in_error_message`
- `tests/test_llm_solver.py`（由 `test_pi_solver.py` 改名）：重試、驗證邏輯照舊。
- `tests/test_failures.py`：`llm_not_configured` 回 503 並寫 `app_log`；刪除 `pi_not_found` 測試。
- `tests/test_api.py`：health 已設定／未設定兩種回應。
- 新增一條守門測試 `test_app_code_has_no_pi_or_zai_references`：掃 `app/` 下不得出現 `pi_client`、`zai-`、`PiSolver`、`providers.resolver`；`GLM_` 只允許出現在 `app/main.py` 的遷移提示，防止殘留（憲章 §4：能用程式檢查的規則做成測試）。

## 3. 不做範圍（out of scope）

- 串流回覆（SSE）、tool calling、`response_format`／structured outputs。
- 多組模型連線、失敗時切換備援服務、依任務選不同模型（例如拍題用視覺模型、出類題用便宜文字模型）——記到 `IDEAS.md`。
- 非 OpenAI 相容的介面：Anthropic Messages 原生、Google Gemini 原生、Azure OpenAI 的 deployment／`api-version`／`api-key` header。
- 額外的自訂 HTTP header（如 OpenRouter 的 `HTTP-Referer`）、組織／專案 id。
- 在網頁上設定或儲存金鑰；金鑰仍只從 `.env`。
- 啟動時探測或自動偵測模型是否吃圖片。
- 修改 prompt、輸出契約、資料庫 schema；回填舊 `agent_call.model`。
- 舊變數 `GLM_*` 的自動沿用。

## 4. 工作項目

| # | 工作 | 驗證 | 依賴 |
|---|------|------|------|
| 1 | 使用者核准 ADR 0013、§7 待決事項、§8 新詞彙；ADR 狀態改「已接受」，詞彙寫入 `GLOSSARY.md` | 逐條對照核准內容 | — |
| 2 | `config.py` 新設定；`httpx` 移到主依賴並更新 `uv.lock` | `uv sync --locked` 通過；`uv sync --no-dev` 後 `python -c "import app.main"` 不報錯 | 1 |
| 3 | `errors.py` 新例外型別 | ruff 通過；舊型別名稱全專案無引用 | 1 |
| 4 | 新增 `app/agent/llm_client.py` 與 `tests/test_llm_client.py` | §2.8 列的測試全過 | 2、3 |
| 5 | `service.py`：`PiSolver` → `LlmSolver`；`test_pi_solver.py` → `test_llm_solver.py` | 既有重試／驗證測試全過 | 4 |
| 6 | `recorder.py`、`deps.py`、`main.py`（lifespan、health、遷移提示） | `test_api.py` health 兩種情境；含舊 `GLM_API_KEY` 時 log 出現遷移提示 | 5 |
| 7 | 三支 router 的例外對應；`test_failures.py` 更新 | `llm_not_configured` 503＋`app_log`；`agent_failed` 502 不變 | 5 |
| 8 | 刪除 `providers.py`、`pi_client.py`、`test_providers.py`、`test_pi_client.py`；加守門測試 | `uv run pytest`、`ruff check .`、`ruff format --check .` 全過；守門測試通過 | 6、7 |
| 9 | `app.js` 提示文字與 health 判斷 | `verify/` 任一 flow 跑過無 console error；未設定時顯示新提示 | 6 |
| 10 | `verify/serve_*.py` 改用 `LLM_*`（設成空字串，維持走 FakeSolver） | 各 serve 腳本能起；對應 flow 能跑完 | 6 |
| 11 | `.env.example`、`README.md`、`README.zh-TW.md`（需求、安裝、`.env`、服務對照表、遷移段落、移除 `models.json`）、`CONTRIBUTING.md`、`SECURITY.md`、`CHANGELOG.md` | 兩份 README 章節對應；全 repo 搜尋 `GLM_`、`models.json`、`pi --` 只剩遷移段落與歷史 spec | 8 |
| 12 | `docs/TECHSTACKS.md`（刪 Pi 與固定模型列、改 Agent 段）、`docs/STRUCTURE.md`（資料夾、執行流程、開發指令）、`docs/CODING_STANDARDS.md` #17 改「用假的 HTTP 回應」、`docs/IDEAS.md`（Pi session 那條改寫、加入 §3 記下的延伸項目） | 文件與實際檔案一致 | 8 |
| 13 | 實機冒煙：至少兩種服務各拍一題、出一組類題、生一張題型卡——z.ai Coding Plan（回歸）＋一個非 z.ai 服務（OpenAI 或本機 Ollama 視覺模型）；**需使用者提供金鑰或本機服務** | 三種任務都拿到合法結果；`agent_call.model` 格式正確；故意填錯金鑰時看到「金鑰被拒」 | 8、9 |
| 14 | 更新 `PROGRESS.md`→`HISTORY.md`（附本 spec 連結） | 憲章 §2 | 13 |

## 5. 驗收條件

- 只改 `.env` 的三個 `LLM_*` 就能在 z.ai Coding Plan 與至少一個非 z.ai 服務之間切換，不需改程式碼、不需 Pi、不需 `models.json`。
- `LLM_API_KEY` 空白時請求不帶 `Authorization`。
- `app/` 不再有 `pi_client`、`zai-` 的引用，`GLM_` 只剩 `main.py` 的遷移提示；`app/agent/providers.py` 與 `pi_client.py` 已刪除；守門測試通過。
- `uv sync --no-dev` 後應用程式可以啟動。
- `uv run ruff check .`、`uv run ruff format --check .`、`uv run pytest` 全過；CI 綠燈。
- 朗讀、分享包、題庫整理、驗收的既有測試不需修改即通過。
- README 英中同步，含服務對照表與遷移段落；`CHANGELOG.md` 標出 breaking change。

## 6. 風險

- **相容服務的細節差異**：部分服務的圖片欄位或回覆格式與 OpenAI 不完全一致。以 §2.3 的最小欄位降低風險，遇到時以錯誤訊息導引，不寫個別特例。
- **模型品質差異**：換成較弱的模型時，Pydantic 驗證失敗率上升，拍題可能常常兩次都不合格。這是使用者的選擇，`agent_call` 留有完整輸出可供比較。
- **本機模型速度**：CPU 跑視覺模型可能超過 120 秒逾時。本輪不開放調整（Q5；2026-12-11 已開放，見頂端修訂紀錄）。

## 7. 已定案（2026-12-09 使用者核准：全部照建議）

| # | 問題 | 定案 | 理由 |
|---|---|---|---|
| Q1 | 核准 ADR 0013：移除 Pi、直接打 HTTP？還是保留 Pi、只把 provider 改成使用者自訂？ | 移除 Pi | 見 ADR；保留 Pi 的話「填 base URL 與金鑰就能接」只達成一半 |
| Q2 | 舊變數 `GLM_API_KEY`／`GLM_BASE_URL` 要一次切換，還是保留一個版本的過渡（未設 `LLM_*` 時自動對應到 z.ai Coding Plan）？ | 一次切換＋啟動時遷移提示 | 目前使用者只有 owner 一人、專案剛開源；過渡期需要把 z.ai 端點表留在程式裡，等於延後拆除 |
| Q3 | `LLM_API_KEY` 可以留空嗎（給 Ollama／LM Studio 等本機服務）？ | 可以留空 | 本機服務是主要的「不綁雲端」情境；空金鑰送到雲端服務會得到 401，訊息已能引導 |
| Q4 | `LLM_BASE_URL`／`LLM_MODEL` 要不要有預設值（例如預設 z.ai Coding Plan + `glm-5.3-flash`）？ | 不給預設 | 給預設等於仍偏向某家供應商；`.env.example` 列範例即可 |
| Q5 | 逾時要不要開放 `LLM_TIMEOUT_SECONDS` 環境變數給本機慢模型？ | 本輪不開放，維持 120 秒常數 | MVP 原則；實際碰到再加，記入 `IDEAS.md` |

## 8. 新詞彙（2026-12-09 核准，已寫入 `GLOSSARY.md`）

### 模型連線 llm_connection

BoyMath 呼叫語言模型的目的地與身分，由 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` 三個設定組成；任何提供 OpenAI Chat Completions 相容介面的服務都可以當模型連線。

- 情境句：「把模型連線換成本機的 Ollama」「模型連線還沒設定，拍題會回 503」。
- 應避免的同義詞：路由（與 FastAPI 的 `app/routers/` 衝突）、provider（Pi 時代的用詞）、端點／endpoint（與 API 端點衝突）、後端。
- 對應：`app/config.py` 的 `LLM_*`、`app/agent/llm_client.py`、reason `llm_not_configured`。

同時修改既有詞條：

- 「解題服務 solver」對應補上 `LlmSolver`。
- 「agent 呼叫紀錄 agent_call」對應由 `app/agent/pi_client.py` 改為 `app/agent/recorder.py`、`app/agent/llm_client.py`。

程式識別名稱中英對照（隨詞條寫入）：`LlmSolver`、`llm_client.chat`、`LlmError`、`LlmNotConfiguredError`、`llm_not_configured`。

## 9. 實作紀錄（2026-12-09）

| # | 狀態 | 證據 |
|---|---|---|
| 1 | 完成 | ADR 0013 已核准；`GLOSSARY.md` 加入「模型連線 llm_connection」，修改 solver、agent_call 詞條 |
| 2–8 | 完成 | `uv run ruff check .`、`uv run ruff format --check .` 全過；`uv run pytest` 229 passed；`uv run --no-dev python -c "import app.main"` 成功 |
| 9–10 | 完成 | `app.js` 改用 `llm_not_configured`；8 支 `verify/serve_*.py` 改設 `LLM_*` 為空。8 組 verify flow：`delete_flow`、`backtotop_flow`、`math_text_flow`、`lan_flow` 通過；`capture_flow`、`library_flow`、`bundle_flow`、`tts_flow` 失敗，但在改動前的 commit `e2e9824` 以同樣錯誤失敗（介面已變，與本 spec 無關），已記入 `IDEAS.md` |
| 11–12 | 完成 | README 英中、`.env.example`、`CONTRIBUTING.md`、`SECURITY.md`、`CHANGELOG.md`、bug 模板、`TECHSTACKS.md`、`STRUCTURE.md`、`CODING_STANDARDS.md`、`IDEAS.md` |
| 13 | 完成 | 2026-12-09 實機冒煙由 owner 執行並驗收通過（地端接入驗收） |
| 14 | 完成 | 2026-12-09 已移入 `HISTORY.md` |

實作中的小決定（spec 範圍內、不影響行為）：「已設定」判斷放 `llm_client.configured()` 而非 `config`；錯誤訊息擷取上限 `config.LLM_ERROR_DETAIL_CHARS = 200`；服務錯誤訊息裡若夾著金鑰，往外傳前以 `***` 遮蔽。
