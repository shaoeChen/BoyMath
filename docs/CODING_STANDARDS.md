# 寫法規則

每條規則都標注執行方式：**lint**（Python 用 `ruff`、前端 JavaScript 用 `eslint` 自動檢查）、**測試**（`pytest`）、**人工 review**。

`ruff` 與 `pyright` 的設定放在 `pyproject.toml`，ruff 規則代碼寫在括號裡。`eslint` 的設定放在 repo 根目錄的 `eslint.config.js`，前端規則用 `no-restricted-syntax` 實作，錯誤訊息開頭標注規則編號（例如「規則 22：」），見 [spec 0023](specs/0023-前端引入eslint.md)。

## Python

| # | 規則 | 執行方式 |
|---|---|---|
| 1 | 所有函式與方法都要有型別註記，包含回傳值。（`ANN`） | lint |
| 2 | `import` 依標準庫／第三方／本地分組排序。（`I`） | lint |
| 3 | 不得留下未使用的變數與匯入。（`F401`、`F841`） | lint |
| 4 | 禁止用 `print` 輸出；一律用 `logging`。（`T201`） | lint |
| 5 | 禁止 `TODO`、`FIXME`、`XXX` 註解。待辦事項屬於 `PROGRESS.md`。（`TD`） | lint |
| 6 | 函式不得超過 60 行、分支複雜度不得超過 10。（`PLR0915`、`PLR0912`） | lint |
| 7 | 不得用裸 `except:`；捕捉例外要指名型別。（`E722`、`BLE001`） | lint |
| 8 | 模組層級的常數（路徑、模型名稱、上限值）集中在 `app/config.py`，不得散落在各檔案。（`PLR2004`） | lint |
| 9 | 公開函式要有 docstring，說明「做什麼」，不寫「怎麼做」。（`D`） | lint |
| 10 | SQL 字串只能出現在 `app/db.py`。其他模組一律呼叫 `db.py` 的函式。 | 人工 review |
| 11 | 註解只寫程式碼本身看不出來的「為什麼」。註解不解釋程式在做什麼。 | 人工 review |
| 12 | 遇到 workaround 時，先評估能不能改設計讓註解消失；留下來的長期理由寫成 ADR。 | 人工 review |
| 35 | 型別檢查用 `pyright`，範圍 `app/` 與 `scripts/`，CI 執行，錯誤基準為 0；`tests/`、`verify/`、`prototypes/` 不檢查（見 [spec 0033](specs/0033-pyright型別檢查納入CI.md)）。 | lint（pyright，CI）；設定鎖定由測試（`test_pyright_is_wired_into_dev_and_ci`） |

## 資料與 agent

| # | 規則 | 執行方式 |
|---|---|---|
| 13 | agent 的輸出一定要經過 Pydantic 驗證才能進資料庫。 | 測試 |
| 14 | 每一次 agent 呼叫都要寫一筆 `agent_call`，成功與失敗都寫。 | 測試 |
| 15 | agent 失敗時要寫 `app_log`，且錯誤訊息要能讓使用者知道下一步該做什麼。 | 測試 |
| 16 | 金鑰只能從環境變數讀，不得出現在程式碼、測試、文件中，也不得出現在 log 與錯誤訊息。 | 人工 review；錯誤訊息由測試（`test_never_puts_api_key_in_error_message`） |
| 17 | 測試不得呼叫真的模型；用假的 runner 或 `httpx.MockTransport` 餵給驗證層。 | 人工 review |
| 28 | agent 產生的 `math` 分數一律用 `\dfrac`；帶分數寫成 `3\dfrac{15}{28}`。題目文字與 `say` 的帶分數用「3 又 15/28」。prompt 要寫明，Pydantic 的 `normalize_math` 再保險。 | 測試（`test_prompts_require_dfrac_for_fractions`、`test_step_math_uses_dfrac`） |
| 30 | 家長報告只能使用程式算好的報告事實；全文不得出現 `app/report.py` 的 `BANNED_REPORT_TERMS`（分數、百分比、排名、比較、指責字眼；題型名與大分類名先挖掉再檢查），驗證不過帶錯誤重試一次（見 [spec 0024](specs/0024-家長報告書.md)）。 | 測試（`test_banned_terms_are_locked`、`test_parent_report_rejects_banned_terms`、`test_parent_report_prompt_contains_tone_rules`） |

## API

| # | 規則 | 執行方式 |
|---|---|---|
| 18 | 路由的 request 與 response 都要有 Pydantic 模型，不得直接回傳 dict。 | 人工 review |
| 19 | 每個端點都要有對應的測試，涵蓋成功與主要失敗路徑。 | 測試 |
| 20 | 錯誤回應要帶 `reason` 欄位，前端才能判斷顯示哪種提示。 | 測試 |

## 前端

| # | 規則 | 執行方式 |
|---|---|---|
| 21 | 事件一律用 `addEventListener`，不得用 HTML 的 `onclick` 屬性。（`no-restricted-syntax`：JS 裡指定 `on*` 屬性、`setAttribute('on*')`） | lint；`index.html` 的 `on*` 屬性由測試（`test_index_html_has_no_inline_event_handlers`） |
| 22 | 不得把使用者內容直接塞進 `innerHTML`；文字一律用 `textContent`。（`no-restricted-syntax`：一律禁用 `innerHTML`／`outerHTML`／`insertAdjacentHTML`／`document.write`，不分內容來源） | lint |
| 23 | KaTeX 渲染一律帶 `throwOnError: false`，數學式壞掉不能讓整個區塊消失。（`no-restricted-syntax`：`katex.render`／`katex.renderToString` 的參數裡沒有 `throwOnError: false` 字面值就報錯） | lint |
| 24 | 互動元素的最小點擊區 44×44 px，且要有可見的 focus 樣式。 | 人工 review（CSS／視覺規則，`eslint` 管不到） |
| 25 | 動畫要支援 `prefers-reduced-motion`。 | 人工 review（CSS 規則，`eslint` 管不到） |
| 29 | 題目、答案、提示、破題句、思考問答與步驟文字可能含 `^` 次方：這些欄位用 `renderRichText`／`appendRichText`，答案走 `renderMath`，不得直接 `textContent`（見 [spec 0017](specs/0017-次方記法顯示修正.md)）。（`no-restricted-syntax`：`textContent =`、`createTextNode(...)`、`el()` 第三個參數裡出現 `problem_text`、`final_answer`、`answer`、`tip`、`key_move`、`ask`、`say`、`why` 欄位就報錯；欄位清單在 `eslint.config.js` 的 `RICH_TEXT_FIELDS`） | lint；新增可能含 `^` 的欄位時，加進 `RICH_TEXT_FIELDS` 靠人工 review |
| 30 | KaTeX 算式（`step.math` 等）一律呼叫 `renderKatexMath`，不得直接呼叫 `katex.render`；`renderKatexMath` 會先 `braceExponents` 補大括號，再帶 `throwOnError: false` 交給 KaTeX（見 [spec 0030](specs/0030-解題步驟次方顯示修正.md)）。（`no-restricted-syntax`：`katex.render`／`katex.renderToString` 參數裡沒有 `braceExponents(...)` 就報錯） | lint；實作與驗證由 `verify/math_text_flow.py` 蓋 |

## 測試

| # | 規則 | 執行方式 |
|---|---|---|
| 26 | 測試名稱要寫成一句話，描述被保護的行為，例如 `test_rejects_solution_without_steps`。 | 人工 review |
| 27 | 時序、邊界這類約束寫成測試，不寫成註解。 | 人工 review |

## 驗證腳本

| # | 規則 | 執行方式 |
|---|---|---|
| 31 | 驗證腳本與伺服器清單、port 集中在 `docs/TECHSTACKS.md`；新增或移除 `verify/` 下的 flow 或伺服器時同步更新；`verify/` 底下伺服器的 port 不得重複（`test_verify_servers_have_unique_ports`、`test_every_verify_flow_is_listed_in_techstacks`、`test_every_verify_server_is_listed_in_techstacks`）。 | 測試 |
| 32 | 新開或改動的 `verify/*.py` 檔頭放 `# ruff: noqa`（專案 `ruff` 排除 `verify/`，但編輯器與 pi-lens 仍會套用規則）。 | 人工 review |
| 33 | 新寫或改動 flow 時，等待伺服器除了 `/api/health` 還要打本次新增或關鍵端點（避免連到舊伺服器）；背景伺服器用實際 PID 關閉，不要用 `pkill -f` 抓字串（會把自己的 shell 一起殺）。 | 人工 review |

## 工作流程

| # | 規則 | 執行方式 |
|---|---|---|
| 34 | 澄清階段的原型先給 1 個主要變體，owner 要更多再補第 2、3 個（憲章 §3.2 的 2–3 個變體仍依 owner 當次指示提供）。 | 人工 review |
| 36 | spec 提到既有的按鈕、畫面或端點時，先查程式確認它實際出現在哪裡、由誰呼叫，再寫進 spec（來源：[spec 0034](specs/0034-題型地圖.md) 誤寫驗收按鈕的位置）。 | 人工 review |

## 棘輪

目前沒有既有違規，基準數量為 0（`eslint` 引入時的 2 處 `innerHTML` 已在 [spec 0023](specs/0023-前端引入eslint.md) 修掉）。日後若引入新規則而既有程式碼已有違規，要在本節記錄基準數量，並只允許下降。
