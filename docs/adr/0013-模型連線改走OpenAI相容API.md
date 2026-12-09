# 0013-模型連線改走 OpenAI 相容 API

- 狀態：**草稿，待使用者核准**（2026-12-09 提出；依憲章 §3.2，核准前不得據此實作）
- 取代：無（[spec 0001](../specs/0001-mvp.md) §2.3、§2.4 的 Pi／z.ai 接入方式在本 ADR 核准並實作後成為歷史紀錄）

## 決定

- 後端不再透過 Pi 子行程呼叫模型，改由 `app/agent/llm_client.py` 用 `httpx` **直接呼叫 OpenAI Chat Completions 相容端點**（`POST {LLM_BASE_URL}/chat/completions`）。
- 模型連線只由三個環境變數決定：`LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`。不再內建任何供應商清單，也不再啟動時探測端點。
- z.ai（含 Coding Plan）變成「眾多 OpenAI 相容服務之一」：把 `LLM_BASE_URL` 填成 `https://api.z.ai/api/coding/paas/v4` 即可，不再有程式特例。
- 拍題的圖片以 OpenAI 的 `image_url` content part（`data:<mime>;base64,...`）送出；選用的模型必須吃圖片，拍題才會成功。

## 為什麼

- **Pi 在本專案只是「會看圖的文字模型」轉接器**：啟動參數已經關掉工具、session、context files、extensions、skills（[spec 0001 §2.3](../specs/0001-mvp.md#23-pi-接入方式)）。它提供的 agent 能力一項都沒用到，卻帶來 Node／npm 全域安裝、`~/.pi/agent/models.json` 手動維護、子行程管理（Windows 隱藏視窗旗標、管線關閉、孤兒行程）與 `pi_not_found` 這一整類錯誤。
- **綁定 z.ai 的根源在 Pi 的 provider 名稱**：`--provider zai-*` 與四個寫死的端點讓「換一家服務」需要同時改 BoyMath 程式碼與使用者家目錄的 `models.json`。直接打 HTTP 之後，換服務只要改 `.env` 三行。
- **OpenAI Chat Completions 是事實上的共通介面**：OpenAI、z.ai、OpenRouter、Groq、vLLM、Ollama、LM Studio 等都提供；Pi 的 `openai-completions` api 本來就是在打這個介面，等於把中間層拿掉。
- **測試更直接**：既有測試已經用 `httpx.MockTransport`（探測與朗讀），改成直接 HTTP 後，模型呼叫也能用同一套方式測，不再需要假的 RPC 事件字串。
- **探測沒有存在的必要**：探測是為了「同一把 z.ai 金鑰不知道屬於哪個方案」；使用者明確填 base URL 之後，這個問題不存在。

## 考慮過的替代方案

- **保留 Pi，只把 provider 改成使用者自訂**（BoyMath 啟動 `pi --provider boymath --model $LLM_MODEL`，使用者在 `models.json` 自己定義 `boymath` provider）：程式改動最小，但設定仍分散在 `.env` 與家目錄兩處、仍要裝 Node 與 Pi、圖片能力仍要在 `models.json` 手動標 `input: ["text","image"]`，「設 base URL、API key 就能接上」的目標只達成一半——不建議。
- **由 BoyMath 自動產生／改寫 `~/.pi/agent/models.json`**：會改動使用者家目錄裡其他工具共用的設定檔，出錯時難以追查——否決。
- **改用 `openai` 官方 Python SDK**：`base_url` 參數也能接相容服務，但多一個大型依賴，且 SDK 會隨 OpenAI 自家新功能（Responses API 等）演進，未必與相容服務同步；本專案只需要一個非串流的 chat 請求，`httpx` 已在用——不採用。
- **LiteLLM 之類的多供應商抽象層**：能同時支援 Anthropic 原生、Azure 等非相容介面，但依賴與設定面都遠大於需求，違反 MVP 原則——不採用。

## 代價

- 失去 Pi 未來可能帶來的 agent 能力（工具、session）。[IDEAS](../IDEAS.md) 裡「保留 Pi 的 session 接成可追問的對話」改為以 messages 歷史實作，不依賴 Pi。
- 要自己維護一支小型 HTTP 客戶端（約百行），包含錯誤分類與回覆解析。
- **一次性破壞相容**：既有使用者的 `GLM_API_KEY`／`GLM_BASE_URL` 與 `models.json` 不再生效，需依 README 的遷移段落改寫 `.env`（過渡方式見 [spec 0020](../specs/0020-模型連線改走OpenAI相容API.md) §2.6 與待決事項）。
- 相容服務之間仍有差異（`max_tokens` 與 `max_completion_tokens`、是否支援圖片、回覆是否夾 reasoning）；本 ADR 只承諾「標準 Chat Completions 的最大公約數」，差異由錯誤訊息引導使用者換模型，不在程式裡為個別服務寫特例。

## 相關

- [spec 0020：模型連線改走 OpenAI 相容 API](../specs/0020-模型連線改走OpenAI相容API.md)
- [spec 0001：MVP](../specs/0001-mvp.md) §2.3、§2.4（被取代的接入方式）
