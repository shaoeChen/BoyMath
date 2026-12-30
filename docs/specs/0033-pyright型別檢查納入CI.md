# spec 0033：pyright 型別檢查納入 CI

- 狀態：已完成（2026-12-30，見 [HISTORY.md](../HISTORY.md)）
- 來源：[IDEAS.md](../IDEAS.md)「把 pyright 型別檢查納入 dev 依賴與 CI」（2026-12-30 展開為本 spec 後從 IDEAS 移除）。owner 2026-12-30 選定檢查範圍為 `app` 與 `scripts`。
- 相關決策：無新增 ADR（開發工具與 CI 設定，可逆，不改執行期行為）

## 1. 要解決的問題

專案 CI 目前只有 `ruff`、`pytest` 與前端 `eslint`，型別檢查只靠編輯器／pi-lens 偶爾提示。同一個型別錯誤可能一再出現，例如 spec 0032 順手修掉的 `app/report.py` 與 `verify/spec0014/merge.py` 問題，先前沒有 CI 關卡擋住。

### 使用者情境

1. 開發者送出 PR，CI 除了 lint、格式化與測試，也會跑 `uv run pyright`；有型別錯誤就紅燈。
2. 開發者在本機用 `uv run pyright` 就能重現與 CI 相同的結果。
3. 移除 pyright 設定或 CI 步驟時，`tests/test_docs.py` 會失敗，避免關卡悄悄消失。

## 2. 實作決策

### 2.1 依賴與設定（`pyproject.toml`）

- dev 依賴新增 `pyright>=1.1.414`（`uv add --dev pyright`，版本鎖在 `uv.lock`）。
- 新增 `[tool.pyright]`：
  - `include = ["app", "scripts"]`
  - `exclude = [".venv", "data", "node_modules", "prototypes", "verify", "tests"]`
  - `pythonVersion = "3.13"`
  - `typeCheckingMode = "standard"`（預設模式；目前 `app` 與 `scripts` 在此模式下為 0 errors）
- 不檢查 `tests/`、`verify/`、`prototypes/`：`tests/` 在 standard 模式有 81 個既有錯誤、`verify/` 有 4 個；本 spec 依 owner 決定只收斂產品程式碼，不擴大範圍。

### 2.2 CI（`.github/workflows/ci.yml`）

- 在 `test` job 的 `Check formatting` 之後、`Run tests` 之前加一步：

  ```yaml
  - name: Type check
    run: uv run pyright
  ```

- 沿用 `test` job 的 `uv sync --locked` 安裝，Ubuntu 與 Windows 都跑；不另開 job。

### 2.3 關卡鎖定（`tests/test_docs.py`）

- 新增 `test_pyright_is_wired_into_dev_and_ci`：檢查 `pyproject.toml` 的 dev 依賴有 `pyright`、`[tool.pyright]` 的 `include` 含 `app` 與 `scripts`、`.github/workflows/ci.yml` 有 `uv run pyright`。

### 2.4 文件

- `docs/TECHSTACKS.md`：後端技術棧補型別檢查工具與指令，說明檢查範圍與捨棄範圍。
- `docs/CODING_STANDARDS.md`：新增規則 35（`pyright` 檢查 `app` 與 `scripts`，CI 執行，基準 0 errors；`tests`、`verify`、`prototypes` 不檢查）。
- `docs/STRUCTURE.md`：`pyproject.toml` 說明補 pyright 設定。
- `README.md`、`README.zh-TW.md`、`CONTRIBUTING.md`：開發指令補 `uv run pyright`，CI 說明同步。
- `CHANGELOG.md`：`[Unreleased]` 的 `Added` 記一筆。
- `docs/HISTORY.md`：完成後記錄本 spec；`docs/PROGRESS.md` 清空；`docs/IDEAS.md` 移除本項。

## 3. 不做範圍（out of scope）

- 檢查 `tests/`、`verify/`、`prototypes/`
- 修掉上述目錄的既有型別錯誤
- `strict` 模式、`basedpyright` 或自訂型別規則
- 編輯器（VS Code／Pylance）設定
- 在 Windows 以外新增平台矩陣

## 4. 工作項目

| # | 工作 | 驗證 | 依賴 |
|---|---|---|---|
| 1 | 寫 spec 0033、從 `IDEAS.md` 移除該項、`PROGRESS.md` 登記 | 對照本 spec 逐條檢查 | — |
| 2 | `pyproject.toml` 加 dev 依賴與 `[tool.pyright]`、更新 `uv.lock` | `uv run pyright` 0 errors；`uv run pyright app` 與 `uv run pyright scripts` 皆 0 errors | 1 |
| 3 | `.github/workflows/ci.yml` 加 `Type check` 步驟 | 檔案內容正確；`tests/test_docs.py` 新測試通過 | 2 |
| 4 | `tests/test_docs.py` 新增鎖定測試 | `uv run pytest tests/test_docs.py` 通過 | 2, 3 |
| 5 | 文件更新與最終驗證 | `uv run pytest -q`、`uv run ruff check .`、`uv run ruff format --check .`、`uv run pyright`、`npm run lint` 全過；逐條對照 §5 | 4 |

## 5. 驗收條件

- `pyproject.toml` dev 依賴有 `pyright`，`uv.lock` 已鎖定版本。
- `uv run pyright` 檢查 `app` 與 `scripts`，結果 0 errors、0 warnings。
- `uv run pyright app`、`uv run pyright scripts` 各自也是 0 errors。
- `.github/workflows/ci.yml` 的 `test` job 在格式化檢查之後、測試之前有 `uv run pyright`。
- `tests/test_docs.py` 的 `test_pyright_is_wired_into_dev_and_ci` 通過；刻意拿掉設定或 CI 步驟時會失敗。
- `uv run pytest -q`、`uv run ruff check .`、`uv run ruff format --check .`、`uv run pyright`、`npm run lint` 全過。
- 文件更新完成：`TECHSTACKS.md`、`CODING_STANDARDS.md`、`STRUCTURE.md`、`README.md`、`README.zh-TW.md`、`CONTRIBUTING.md`、`CHANGELOG.md`、`HISTORY.md`、`PROGRESS.md`、`IDEAS.md`。

## 6. 驗收結果（2026-12-30）

- `pyproject.toml` dev 依賴加入 `pyright>=1.1.414`（`nodeenv==1.12.0` 為其依賴），`uv.lock` 已更新。
- `[tool.pyright]` 設定 `include = ["app", "scripts"]`、`exclude = [".venv", "data", "node_modules", "prototypes", "verify", "tests"]`、`pythonVersion = "3.13"`、`typeCheckingMode = "standard"`。
- `uv run pyright`、`uv run pyright app`、`uv run pyright scripts` 皆為 0 errors、0 warnings。
- `.github/workflows/ci.yml` 的 `test` job 在 `Check formatting` 之後、`Run tests` 之前新增 `Type check`（`uv run pyright`）。
- `tests/test_docs.py` 新增 `test_pyright_is_wired_into_dev_and_ci`。
- 最終驗證：`uv run pytest -q` 419 passed；`uv run ruff check .`、`uv run ruff format --check .`、`uv run pyright`、`npm run lint` 全過。
