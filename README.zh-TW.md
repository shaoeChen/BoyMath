# BoyMath

[English](README.md) | **正體中文**

給國中生自學數學的網頁應用程式：用 webcam 拍下題目，系統先給題型卡與幾個思考問題，再一步一步演出解題過程；題目按「大分類 → 題型」存起來，考前可以照題型生成類題來練。題型卡掛在題型，不是大分類。

![首頁](verify/1-home.png)

## 系統需求

| 需求 | 版本 | 用途 |
|---|---|---|
| Python | 3.13 以上 | 執行本專案 |
| [uv](https://docs.astral.sh/uv/) | 最近版即可 | 套件管理與啟動 |
| [Pi](https://github.com/badlogic/pi-mono) | 0.84.4（實測版本） | 呼叫 GLM 模型的 agent |
| z.ai 金鑰 | — | `GLM_API_KEY`，一般付費或 Coding Plan 皆可 |

確認 Pi 裝好了：

```
pi --version
```

## 安裝步驟

```bash
# 1. 取得專案後，在專案根目錄安裝依賴（uv 會自動建 .venv）
uv sync

# 2. 建立本機設定檔 .env（見下一節）

# 3. 設定 Pi 的模型（見 models.json 一節）
```

### `.env`

在專案根目錄建一個 `.env` 檔（本機設定，不進版控）：

```dotenv
GLM_API_KEY=你的金鑰

# 朗讀（選填）：本機 TTS 服務的網址；留空就隱藏所有朗讀按鈕
TTS_BASE_URL=http://127.0.0.1:8880
TTS_VOICE=zf_xiaoxiao
```

- `GLM_API_KEY`（必填）：z.ai 金鑰。Pi 的 `models.json` 也會讀同一個環境變數。
- `GLM_BASE_URL`（選填）：留空時系統會在啟動後自動探測四個端點，第一個回應的就用；要固定用某個端點才填。
- `TTS_BASE_URL`（選填）：朗讀用的 TTS 服務（OpenAI 相容的 `/v1/audio/speech`），見 [朗讀](#朗讀選填)；沒設或服務沒開時，「聽」與「全部念」不顯示。
- `TTS_VOICE`（選填）：語色，預設 `zf_xiaoxiao`。

可填的值（label 或完整 URL 都可以）：

| label | base URL |
|---|---|
| `global` | `https://api.z.ai/api/paas/v4` |
| `cn` | `https://open.bigmodel.cn/api/paas/v4` |
| `coding-global` | `https://api.z.ai/api/coding/paas/v4` |
| `coding-cn` | `https://open.bigmodel.cn/api/coding/paas/v4` |

### `models.json`

Pi 的內建目錄把 `glm-5.3-flash` 標成不吃圖片，所以要覆寫。編輯 Pi 的 agent 設定 `~/.pi/agent/models.json`，四個 provider 形狀一樣，只換名稱與 base URL：

```json
{
  "providers": {
    "zai-global": {
      "baseUrl": "https://api.z.ai/api/paas/v4",
      "api": "openai-completions",
      "apiKey": "$GLM_API_KEY",
      "models": [
        {
          "id": "glm-5.3-flash",
          "input": ["text", "image"],
          "contextWindow": 1000000,
          "maxTokens": 16384
        }
      ]
    },
    "zai-cn": {
      "baseUrl": "https://open.bigmodel.cn/api/paas/v4",
      "api": "openai-completions",
      "apiKey": "$GLM_API_KEY",
      "models": [
        {
          "id": "glm-5.3-flash",
          "input": ["text", "image"],
          "contextWindow": 1000000,
          "maxTokens": 16384
        }
      ]
    },
    "zai-coding-global": {
      "baseUrl": "https://api.z.ai/api/coding/paas/v4",
      "api": "openai-completions",
      "apiKey": "$GLM_API_KEY",
      "models": [
        {
          "id": "glm-5.3-flash",
          "input": ["text", "image"],
          "contextWindow": 1000000,
          "maxTokens": 16384
        }
      ]
    },
    "zai-coding-cn": {
      "baseUrl": "https://open.bigmodel.cn/api/coding/paas/v4",
      "api": "openai-completions",
      "apiKey": "$GLM_API_KEY",
      "models": [
        {
          "id": "glm-5.3-flash",
          "input": ["text", "image"],
          "contextWindow": 1000000,
          "maxTokens": 16384
        }
      ]
    }
  }
}
```

四個都定義的好處：不管金鑰屬於哪個方案、哪個站，自動探測都找得到可用的端點。

## 啟動指令

```bash
uv run uvicorn app.main:app
```

啟動後打開 `http://127.0.0.1:8000`。

常用選項：

```bash
# 指定埠（預設 8000）
uv run uvicorn app.main:app --port 8001

# 讓區網內其他裝置（平板、手機）也能連
uv run uvicorn app.main:app --host 0.0.0.0

# 開發時改程式碼自動重啟
uv run uvicorn app.main:app --reload
```

選項可以合併使用，例如 `uv run uvicorn app.main:app --host 0.0.0.0 --port 8001`。埠改了之後，瀏覽器的網址埠號要跟著改。

## 給平板用（區網）

平板和這台電腦在同一個 Wi-Fi 或區網時，平板自己開瀏覽器就能用，不需要把電腦的相機接過去。

1. 用固定埠啟動（**不要**加 `--reload`，改檔案會中斷正在解的那題）：

   ```bash
   uv run uvicorn app.main:app --host 0.0.0.0 --port 8001
   ```

   這裡用 8001 是因為 8000 常被其他服務（例如 Docker）佔用；要換埠時啟動指令與下面的防火牆規則一起改。

2. 第一次啟動前，用系統管理員的 PowerShell 放行區網（只開放自己的網段）：

   ```powershell
   New-NetFirewallRule -DisplayName "BoyMath 8001 (LAN)" -Direction Inbound `
     -Protocol TCP -LocalPort 8001 -Action Allow -RemoteAddress 192.168.1.0/24 -Profile Any
   ```

   `-Profile Any` 是因為這台電腦的網路設定檔可能是「公開」；安全性靠 `-RemoteAddress` 限定來源，不要拿掉。

3. 平板打開 `http://<這台電腦的 IP>:8001`（用 `ipconfig` 查 IPv4）。建議在路由器做 DHCP 保留，IP 才不會每次變；電腦插電時也請關掉休眠。

4. 平板上的拍照：區網的 `http://` 不是「安全來源」，瀏覽器不給頁內相機，所以「開啟相機」會直接開系統相機（Android）或「拍照／照片圖庫」選單（iOS），另外還有「從照片選」。桌機用 `http://127.0.0.1:8001` 仍走頁內相機。

相機與 HTTPS 的取捨見 [ADR 0007](docs/adr/0007-區網以HTTP提供拍照走原生相機.md)。

## 朗讀（選填）

解題的每一拍旁邊有「聽」、步驟上方有「全部念」，用 TTS 把觀念說明念出來；類題的解題過程也有「全部念」。朗讀走後端代理：瀏覽器只跟 BoyMath 說話，BoyMath 再轉給本機的 TTS 服務，所以服務綁在 `127.0.0.1` 也照樣能用，平板也聽得到。

- 在 `.env` 填 `TTS_BASE_URL`（OpenAI 相容的 TTS 服務，例如本機 Docker 的 Kokoro，預設埠 8880）與選填的 `TTS_VOICE`；中文語色可用 `zf_xiaoxiao`、`zf_xiaoni`、`zm_yunxi` 等，全部用 `curl http://127.0.0.1:8880/v1/audio/voices` 查。
- CPU 版 TTS 每句約 1～2 秒生成；「全部念」會預抓下一拍，但拍與拍之間仍有短暫間隙。
- 服務沒開或沒設 `TTS_BASE_URL` 時，兩個按鈕直接不顯示，拍題與看解題不受影響。
- 只念每拍的觀念說明，不念數學式；相同文字有記憶體快取，重複按不會重新生成。

## 使用流程

1. **拍一題**：首頁點「拍一題」。電腦上是頁內相機取景後按「拍照」；平板（區網）是「用平板相機拍」直接開系統相機，或用「從照片選」。拍歪了、重拍到同一題，在結果頁按「不要這題」就把這題連照片一起刪掉，不用先進題庫。
2. **先想一想**：系統先給一張題型卡（這型考什麼、用什麼工具、哪裡容易錯），再給 3～4 個思考問題；答案預設蓋住，想過再點開。全部想完會顯示破題句。
3. **看解題**：按「看解題」才逐拍演出；每一拍除了解法，還有一行「為什麼要做這一步」，最後顯示答案。有設 TTS 時，每拍旁邊有「聽」、上方有「全部念」，可以聽解題。看完想回首頁時，面板最上方的標題列會固定住，「回上一頁」隨時可按。
4. **存題型**：系統猜「大分類」與「題型」兩個名字；大分類是你自己的主題桶（例如分數四則運算、指數），不是課本目錄；系統會把近義名稱收斂到既有主題，對不到先放「其他」，要新主題按「＋ 新增」。題型是其中一個具體技巧（例如部分的部分）。兩個都可以改，存檔後題型卡跟著題型走。
5. **整理題庫**：大分類名字打錯，進到大分類按標題旁的「改名」；只改名字，題型與題目不動，撞名會被擋下來（要合併請用「合併這個大分類到…」，同名題型會合併，來源大分類消失）。題型的「搬到其他大分類…」會把題型、題目與教法卡一起搬走。題目卡右上角的「刪除」會把題目、解題步驟與照片一起刪掉，不能復原；題型與大分類會保留。題目卡裡的「改題型」可以把單題搬到同一個大分類底下的另一個題型，或當場建立新題型。
6. **考前複習**：點「考前衝」先看到你的主題桶；選一個主題，從下面的題型列挑一個，也可以直接搜尋跨主題。每一列看得出題幾次、上次什麼時候出、今天出幾次；可以切「最近出題」、「最久沒出題」或名稱排序。先看一次題型卡，再生成類題。拿紙筆自己算，算完對答案，錯了再點「看解題過程」，agent 會把解法講一次（2～4 拍，每拍都有「為什麼」，一次全部展開）；有設 TTS 時也可以按「全部念」聽完。桌面左右並排；手機選完會收成結果頁，按「換題型」再選。
7. **分享與匯入**：題庫裡點進大分類，標題列的「分享」會下載一份 `.json` 分享包（題型列的「分享」只帶那個題型）；用 LINE、AirDrop 或雲端硬碟傳給別人。對方在自己的題庫按「匯入分享包」選檔案，同名的大分類與題型會合併、題目文字相同的會跳過，匯完顯示「新增幾個題型、幾題」。分享包只有文字，不含照片。

三個面板（拍題、題庫、考前衝）的標題列都會固定在最上方：往下捲超過一小段，右邊會出現「回最上面」，點一下回到最上面。

## 驗證安裝

```bash
# 跑全部測試（179 個）
uv run pytest

# 檢查程式碼風格
uv run ruff check
uv run ruff format --check
```

`verify/flow.js` 是瀏覽器端到端驗證腳本，需要先 `npm install playwright`；`verify/delete_flow.py` 是刪除題目流程的驗證腳本，搭配 `verify/serve_0006.py`（FakeSolver）使用；`verify/capture_flow.py` 驗證拍題流程（存第二題、不要這題），搭配 `verify/serve_0007.py`；`verify/library_flow.py` 驗證題庫整理（改名、搬題型、改題型），搭配 `verify/serve_0008.py`；`verify/backtotop_flow.py` 驗證三個面板的「回最上面」與 sticky 標題列，搭配 `verify/serve_0009.py`；`verify/lan_flow.py` 驗證平板走區網 IP 的行為（非安全來源引導、縮圖、連點只建一題），搭配 `verify/serve_0011.py`（**要綁 `0.0.0.0`，並用區網 IP 開頁面**，用 `127.0.0.1` 驗不到）；`verify/bundle_flow.py` 驗證分享包（下載、匯入、重複匯入跳過、壞檔），搭配 `verify/serve_0012.py`；`verify/tts_flow.py` 驗證朗讀（每拍「聽」、「全部念」中途可停、類題「全部念」、TTS 沒開時按鈕隱藏），搭配 `verify/serve_0013.py`（內建假 TTS；`--no-tts` 另起一個沒有 TTS 的實例驗隱藏）。這些都只在驗證時用，不影響正式系統。Python 的驗證腳本與伺服器都用 `uv run python` 跑（`playwright` 已在 dev 依賴裡）。

## 常見錯誤

| 症狀 | 原因 | 處理 |
|---|---|---|
| `/api/health` 回 `{ok: false, reason: "missing_api_key"}` | `.env` 沒設 `GLM_API_KEY` | 在 `.env` 設好金鑰後重啟 |
| `/api/health` 回 `endpoint: null` | 四個端點都不通（金鑰錯誤、沒額度，或 `GLM_BASE_URL` 指到不通的端點） | 檢查金鑰與額度；`GLM_BASE_URL` 有填就檢查值是否正確，或清空讓它自動探測 |
| 解題回 503 `pi_not_found` | 找不到 `pi` 指令 | 安裝 Pi，或確認它在 PATH 上 |
| 解題回 502「agent 輸出格式不對」 | 模型兩次都沒回出合格 JSON | 再拍一次或重試；詳情看 `data/logs` 與資料庫的 `agent_call` |
| 413 | 送出時仍超過 8 MB（縮圖失敗或不是圖片） | 換一張，或裁掉多餘的部分再拍 |
| 電腦上按「開啟相機」沒反應 | 相機權限被拒，或瀏覽器不支援頁內相機 | 允許相機，或改用「用平板相機拍」「從照片選」 |
| 平板連不上 | uvicorn 只聽本機、防火牆沒放行、或不在同一網段 | 加 `--host 0.0.0.0`、加防火牆規則；確認同一網段，Wi-Fi 沒有開用戶端隔離 |
| 平板按「用平板相機拍」沒反應 | 瀏覽器擋掉自動開啟檔案選擇 | 改按下面的「從照片選」；仍不行就重新整理再試 |
| 匯入回「這個檔案不是分享包」 | 選到別的檔案（截圖、PDF、別的 App 的 JSON），或檔案被改壞 | 請對方從題庫的「分享」重新下載；分享包一定是 `.json` |
| 匯入回「檔案太大，分享包上限 8 MB」 | 分享包超過 8 MB（正常約每題 1 KB，幾乎不會遇到） | 分幾個大分類或題型分開匯入 |
| 結果頁沒有「聽」「全部念」 | 沒設 `TTS_BASE_URL`，或 TTS 服務沒開 | 在 `.env` 填 `TTS_BASE_URL` 後重啟；或先啟動 Docker 的 TTS 服務再重新整理 |
| 按「聽」回「語音服務目前沒開」 | 啟動後 TTS 服務掛了（健康檢查 60 秒快取） | 把 TTS 服務重新拉起來再按一次 |

## 其他說明

- 資料都存在本機：`data/boymath.db`（SQLite）、`data/images/`（題目照片）、`data/logs/`（應用日誌）。`data/` 不進版控。
- `.env` 與 `~/.pi/agent/models.json` 都是本機設定、不進版控；換機器要重做。
- 每次解題呼叫都記進資料庫的 `agent_call` 表（含完整輸入與輸出），出問題可以直接查。
- 刪除題目會一起刪掉 `data/images/` 的照片與 `solution_step`，並寫一筆 `app_log`；`agent_call` 會保留（內含題目文字）。
- 教學層分三層：題型卡（`pattern.guide_json`，同一個題型重複用）、題目思考（`problem.thinking_json`）、每拍為什麼（`solution_step.why`）。題型卡可以在題庫按「編輯」修改或按「重新生成」換一版；舊資料的「未分類題型」可以按「改名」換成真正的題型。
- 分享包（`.json`）只有文字：大分類、題型、題型卡、題目、思考問題與解題步驟；不含照片、練習組與 agent 呼叫紀錄（`agent_call` 含 prompt，屬本機除錯資料）。匯入的題目在題庫裡沒有照片，要重拍一題才有。規格見 [ADR 0008](docs/adr/0008-分享包格式與匯入合併.md)。
- 解題流程的 `math` 分數一律用 `\dfrac`；帶分數在 `math` 寫成 `3\dfrac{15}{28}`，在題目文字與 `say` 寫成「3 又 15/28」，避免整數和分數黏在一起。
- 專案文件（憲章、spec、詞彙表等）都在 [`docs/`](docs/)。

## 授權

本專案以 [MIT 授權](LICENSE) 釋出，著作權人為 BoyMath contributors。

## 貢獻

歡迎回報問題與送 PR。請先讀 [CONTRIBUTING.md](CONTRIBUTING.md)（英文），功能提案請照 [`docs/`](docs/) 的 spec 流程；安全性問題請照 [SECURITY.md](SECURITY.md) 私下回報，不要開公開 issue。
