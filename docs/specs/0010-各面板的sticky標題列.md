# spec 0010：各面板的 sticky 標題列

- 狀態：已完成（2026-11-25）
- 來源：2026-11-25 對話；使用者對 spec 0009 的 sticky 標題列回覆「sticky ok」，並選擇「全數套用」。
- 相關決策：無 ADR。沿用 [spec 0009](0009-回最上面.md) 的互動與視覺，只是把同一個標題列套到另外兩個面板。

## 1. 要解決的問題

spec 0009 只把拍題面板的標題列改成 sticky：捲到哪裡都按得到「回上一頁」，往下捲還會出現「回最上面」。題庫與考前衝面板的內容同樣會很長：

- 題庫的大分類詳細頁：標題、合併選單、多個題型、題型卡、每道題目的破題句／思考問題／解題步驟。
- 考前衝出題後：題型卡加 5 到 10 道類題，每題還有答案與解題過程。

這兩個面板的「回上一頁」目前仍在內容最上方，跟 spec 0009 之前的拍題面板一樣，看完要一路滑回頂端。

### 使用者情境

1. 題庫 → 大分類詳細頁 → 往下看題型卡與題目 → 標題列固定，「回上一頁」隨時可按；捲超過一小段，右邊出現「回最上面」。
2. 考前衝 → 選題型 → 出 5 題或 10 題 → 往下看類題與解題過程 → 同上。
3. 還在頂端時只有「回上一頁」，「回最上面」不出現。
4. 390 px 手機與桌機都一樣；三個面板的操作一致。

## 2. 實作決策

### 2.1 範圍

- 三個面板統一：`#panel-upload`（spec 0009 已完成）、`#panel-library`、`#panel-practice`。
- 首頁沒有面板、也沒有「回上一頁」，不做。

### 2.2 HTML

- 題庫與考前衝的面板最上方比照拍題面板加 sticky 列：`sticky top-0 z-20`、`bg-surface/95`、`backdrop-blur`、底部一條 `border-line`；內層 `max-w-4xl mx-auto px-6 h-16 flex items-center justify-between gap-3`，與內容左右切齊。
- 兩列左邊是原本的「回上一頁」：文字、圖示、`data-close` 行為都不變，只是移到 sticky 列裡。
- 兩列右邊新增「回最上面」按鈕：`id="btnTopLibrary"`、`id="btnTopPractice"`，加上共用 class `back-to-top`；拍題面板的 `#btnTop` 也補上 `back-to-top`。
- 按鈕樣式沿用 spec 0009：膠囊外框、`bg-card`、`text-primary`、向上箭頭加文字「回最上面」、`min-h-[44px]`；頂端時用 `hidden` 隱藏。

### 2.3 JavaScript

- 移除只綁 `#panel-upload` 的 `uploadPanel`、`backToTop` 常數。
- `syncBackToTop(panel)`：找該面板裡的 `.back-to-top`，依 `panel.scrollTop > 240` 切換 `hidden`；沒有按鈕的面板直接跳過。
- 對每個 `.panel`：有 `.back-to-top` 才掛 `scroll`（passive）與 click；click 對該面板 `scrollTo({ top: 0 })`。
- `openPanel(name)` 先取得 panel，再呼叫 `syncBackToTop(panel)`，並用 `requestAnimationFrame` 同步一次（面板關閉再開會保留捲動位置）。
- 門檻維持 240 px；`prefers-reduced-motion: reduce` 時 `behavior` 用 `'auto'`。

### 2.4 文件

- `docs/IDEAS.md` 移除「題庫與考前衝也比照」這一項（已進 spec）。
- `STRUCTURE.md` 目前狀態補 spec 0010；資料流第 2 步改成三個面板都有 sticky 標題列。
- `README.md` 把 sticky 的說明從「拍題面板」改成「三個面板」；驗證腳本段落更新。
- `HISTORY.md` 記一筆；`PROGRESS.md` 完成後清空。
- spec 0009 的已知限制補「後由 spec 0010 擴及題庫與考前衝」。
- 不新增 `GLOSSARY.md` 詞彙：「回最上面」是捲動控制，不是領域動作。

## 3. 不做範圍（out of scope）

- 首頁、之後新增的面板
- 每個面板不同的門檻或不同的按鈕位置
- 浮動式（fixed）回頂端按鈕、底部固定按鈕
- 自動在開啟面板時回頂端、記住或還原捲動位置（維持瀏覽器預設的 scrollTop）
- 鍵盤快捷鍵、手勢
- 後端、API、DB schema

## 4. 工作項目

| # | 工作 | 驗證 | 依賴 |
|---|---|---|---|
| 1 | 寫 spec 0010、`PROGRESS.md` 登記、`IDEAS.md` 移除該項 | 逐條對照本 spec | — |
| 2 | 題庫／考前衝的 sticky 列與共用 JS | 瀏覽器：兩個面板頂端隱藏、下滑出現、點擊回頂端；拍題不回歸 | 1 |
| 3 | 把 Playwright 驗證延伸到題庫與考前衝 | 390 px：長頁面、按鈕、無橫向溢出、無 console error | 2 |
| 4 | 文件更新與最終驗證 | 對照 §5；`pytest`、`ruff check .`、`ruff format --check .` 全過 | 3 |

## 5. 驗收條件

- 三個面板都有 sticky 標題列；捲到下方時「回上一頁」仍可見、可按。
- 三個面板在 `scrollTop > 240` 時出現「回最上面」，點擊後 `scrollTop` 回到 0、按鈕再次隱藏。
- 題庫的大分類詳細頁與考前衝出題後（5 題）都測過。
- 390 px 寬沒有橫向溢出；sticky 列不會擋住內容底部的動作按鈕。
- 拍題面板的 spec 0009 行為沒有回歸。
- 桌機與手機都沒有 console error。
- `pytest`、`ruff check .`、`ruff format --check .` 全過。

## 6. 驗收結果（2026-11-25）

- 390×844（Playwright＋FakeSolver）：
  - 題庫：開啟大分類詳細頁、捲到底後 `#btnTopLibrary` 出現，「回上一頁」仍在 sticky 列；點擊回頂端後按鈕隱藏。
  - 考前衝：出 5 題、捲到底後 `#btnTopPractice` 出現，「回上一頁」仍在；點擊回頂端後按鈕隱藏。
  - 兩個面板在頂端時按鈕都隱藏。
- 拍題面板（spec 0009）的三個既有案例（手機、關閉再開、桌機）仍全過。
- 390 px 的 `scrollWidth` 未超過 390；兩個 viewport 都沒有 console error。
- 測試 150 個全過；`ruff check .` 與 `ruff format --check .` 全過。
- 回歸：`verify/capture_flow.py`（spec 0007）、`verify/library_flow.py`（spec 0008）全過。
- 截圖：`verify/spec0010/`（`01-library-button.png`、`02-practice-button.png`）；驗證沿用 `verify/backtotop_flow.py`、`verify/serve_0009.py`，腳本已擴充到三個面板。
