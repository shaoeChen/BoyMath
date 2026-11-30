# AGENTS.md

本專案的最高優先順序規則是憲章：**憲章 > spec > 其他文件**。

## 必須遵守的規則

1. 遵守 `docs/CONSTITUTION.md` 的全部規則。
2. 所有文件以正體中文書寫；程式碼識別名稱使用英文，並在 `docs/GLOSSARY.md` 列出中英對照。
3. 所有文件類資料放在 `docs/`；`AGENTS.md` 維持 200 行以內，只放規則與連結。
4. 開工前先估大小：改動小且無決定事項才直接做；大改動或範圍不明先進入澄清階段。
5. 澄清階段一律使用 `GLOSSARY.md` 詞彙；新詞先提案經同意後才寫入；難以回頭且有真實取捨的決定先提 ADR 草稿經同意後才寫入。
6. 實作前必須有 spec（問題、情境、決策與 ADR 連結、out of scope、工作項目清單與依賴）。
7. 實作中遇到 spec 沒涵蓋的決定，停下來詢問，不得自行決定。
8. 完成後先自我檢查：lint、測試、逐條對照 spec，都通過才回報完成。
9. 能用程式檢查的規則必須做成 lint 規則或測試；新規則有大量既有違規時採棘輪策略並記錄基準數量。
10. 註解只寫程式碼看不出來的「為什麼」；長期理由寫 ADR，約束寫測試名稱；不留給下一個 session 的筆記（那些屬於 `PROGRESS.md`）。
11. 每輪對話結束前回報：本輪更新了哪些文件、待我決定的事項、建議的下一步。
12. 工作完成後從 `PROGRESS` 移到 `HISTORY` 並附來源 spec 連結；`IDEAS` → `PLANS` → spec 的流轉不重複保留。

## 指向其他文件的連結

- 憲章：`@docs/CONSTITUTION.md`
- 系統與資料夾結構：`@docs/STRUCTURE.md`
- 技術棧：`@docs/TECHSTACKS.md`
- 領域詞彙表：`@docs/GLOSSARY.md`
- 寫法規則：`@docs/CODING_STANDARDS.md`
- 架構決策紀錄：`@docs/adr/`
- 實作計畫書：`@docs/specs/`
- 想法：`@docs/IDEAS.md`
- 計畫：`@docs/PLANS.md`
- 進行中工作：`@docs/PROGRESS.md`
- 已完成工作：`@docs/HISTORY.md`
- 關鍵洞察：`@docs/INSIGHT.md`
