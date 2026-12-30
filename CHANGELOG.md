# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Pattern map: the library panel gains a 題型地圖 stage showing 0–3 stars per pattern, derived from how many practice sets have at least one accepted item of that pattern (1, 3 and 6 sets). A card on the home page shows the total stars and opens the map directly. Accepting an item that completes a set shows a star celebration or a short toast. `GET /api/patterns` now returns `accepted_set_count`; the accept endpoint also returns `pattern_name`, `accepted_set_count` and `completed_new_set`. No schema change; existing accepted items count (spec 0034).
- Type checking: `pyright` is now a dev dependency and runs in CI (`uv run pyright` in the test job), configured in `pyproject.toml` to check `app/` and `scripts/` with a 0-error baseline; `tests/test_docs.py` locks the setup in place (spec 0033).
- Import history and batch revert: every successful bundle import is recorded (`import_batch` table; imported problems carry `problem.import_batch_id`) with its filename, summary counts and how many of its problems are still in the library. `GET /api/import-batches` lists them newest first and `POST /api/import-batches/{id}/revert` deletes that import's still-present problems (with steps; retyped problems still count) in one transaction while keeping categories, patterns and guides. The library panel gains a 匯入紀錄 stage with a per-batch 批次復原 button and confirm dialog (spec 0032).
- Practice-set bundle export: `GET /api/export?practice_set_id=N` packages a practice set's generated items into a `boymath-bundle` (grouped by their pattern, uncategorized items under "未分類 / 匯入的類題", `steps: []`, `thinking: null`), with an optional per-problem `tip`; the problem table now stores `tip` (`problem.tip`) so hints survive import and show on library problem cards. Practice result and practice log pages gain a 分享 button.
- Geometry figure scale check: pure numeric edge labels are checked against a single figure-wide scale factor (median of coordinate length / label value, 5% tolerance `FIGURE_SCALE_TOLERANCE = 0.05`); rectangle outlines must also have equal opposite sides. A mismatch is sent back once for regeneration with the specific mismatching label.
- Pattern-grounded practice generation: `prompts.practice_prompt` now accepts the pattern's existing example problems (`problem_text` + `answer`, capped at `PRACTICE_PROMPT_MAX_EXAMPLES = 2`) and the pattern guide, and instructs the model to keep the example's structure, phrasing and answer form (e.g. an unknown `x` with "express in terms of x") instead of free-forming from the pattern name alone; falls back to name (and guide) when a pattern has no examples.
- Frontend lint: `eslint` (flat config in `eslint.config.js`, run with `npm run lint`) enforces the frontend coding standards for event handlers, `innerHTML`, KaTeX `throwOnError: false`, and rich-text fields; CI runs it in a new `frontend-lint` job.
- Parent marks on practice log items: "redo" (count, with a −1 undo) and "needed help" (toggle), stored as `practice_item.redo_count` and `practice_item.assisted`; unaccepting an item keeps them.
- Weekly parent report under the practice log: report facts are computed in code (patterns learned, newly learned, needing more practice, next steps, pattern coverage), and the model writes a 3–5 sentence summary plus three short lists. Generated on demand per Monday–Sunday week (server local time), saved, and marked stale when new practice records change the facts. Weeks with no activity skip the model. Banned terms (scores, percentages, rankings, comparisons, blame) are rejected. New endpoints: `GET`/`POST /api/reports/weekly`, `POST /api/practice-sets/{id}/items/{no}/redo` and `/assist`.
- Geometry figures for practice items: the model may return a structured `figure` (`points`, `polygons`, `edge_labels`, no SVG), rendered client-side as inline SVG in theme colors (`app/static/figure.js`), including automatic right-angle marks, hatched shading and rich-text edge labels on practice cards, practice logs and printed worksheets.
- Practice answer checking for figures: shoe-lace polygon area and edge-label perimeter (via `sympy`) are recomputed and compared with the model answer; a mismatch is sent back once for regeneration, while quantities that cannot be recomputed (e.g. areas with `x`) are skipped and noted in `agent_call`. New dependency `sympy>=1.13`.
- Bundle format version 2 carries an optional per-problem `figure`; version 1 bundles still import.
- `LLM_TIMEOUT_SECONDS` environment variable (default 120) so slow local models on CPU can wait longer; invalid values fall back to 120 with a logged warning.

### Fixed

- Android/tablet and browser back now closes the open panel and returns home instead of leaving the page: opening a panel pushes a history entry (`pushState`), the device back button, the in-panel "回上一頁" button and Escape all pop it and close the panel, and Forward reopens it. Home does not intercept back, inner panel stages are not stepped back one by one, and a reload always lands on home (stale panel state is cleared) (spec 0031).
- Simplified Chinese in model output no longer creates duplicate patterns: model replies are converted to Taiwan Traditional Chinese before parsing (OpenCC `s2tw`, applied only to clauses that contain simplified-only characters, so text already in Traditional Chinese is left untouched), name matching in `topics.normalize` is simplified/traditional-insensitive, and every prompt now asks for Taiwan Traditional Chinese. When an older database already holds both forms of a pattern, new problems go to the Traditional one. Existing duplicates are not changed automatically; merge them with `POST /api/patterns/merge`. New dependency `opencc>=1.4.2`.
- Multi-digit exponents inside KaTeX step math are now braced before rendering (`2^100` renders as 2¹⁰⁰ instead of 2¹00); all KaTeX renders go through `renderKatexMath`, enforced by a new eslint rule (spec 0030).
- Practice figures now keep coordinates proportional to known numeric edge labels and rectangle opposite sides equal (prompt rules updated); labels with `x` or unlabelled edges are never judged mismatched.

## [0.2.0] - 2026-12-10

### Added

- Multi-pattern exam review: cross-category pattern selection with per-category "select all", total count up to 20 with automatic quota split/sampling, sequential one-by-one generation to avoid upstream rate limits, shuffled mixed sets, and anti-spoiler per-item pattern & guide reveal in both review results and practice logs.
- Printable HTML worksheets (`window.print()`): two-column layout with handwriting workspace, practice set ID header, and an optional separate answer key page (with pattern names) from both review results and practice logs.

### Changed

- **Breaking:** the model connection now targets any OpenAI-compatible Chat Completions API, configured with `LLM_BASE_URL`, `LLM_API_KEY` (optional) and `LLM_MODEL`. `GLM_API_KEY` / `GLM_BASE_URL` are no longer read; see "Migrating from the z.ai / Pi setup" in the README.
- `/api/health` now returns `{ok, model, host}`, or `{ok: false, reason: "llm_not_configured"}`; the `missing_api_key` and `pi_not_found` error reasons are replaced by `llm_not_configured`.
- `agent_call.model` records `<host>/<model>`.

### Removed

- The Pi agent dependency, `~/.pi/agent/models.json`, and startup probing of z.ai endpoints.

### Fixed

- Model calls are serialized app-wide again (at most one in flight, `LLM_MAX_CONCURRENT_CALLS` in `app/config.py`), so concurrent requests such as generating a practice set while viewing a solution no longer trip upstream rate limits (HTTP 429).
- `httpx` is now a runtime dependency (it was only listed for development, so `uv sync --no-dev` could not start the app).

## [0.1.0] - 2026-12-08

### Added

- Photo capture that returns a pattern card and thinking questions before the solution is revealed.
- Step-by-step solution playback with a "why" explanation for every step.
- Problem bank organized by topic and pattern, with rename, merge, move, and delete.
- Exam review mode with pattern-based practice and generated similar problems.
- Practice records and parent sign-off for review sessions.
- Read-aloud through a server-side TTS proxy, with per-step and play-all controls.
- Share bundles that export and import text-only problem sets as JSON.
- LAN mode so tablets and phones can use the app over Wi-Fi.
- Local-first storage: the SQLite database, images, and logs stay on your machine.
- Health check and automatic GLM endpoint detection for setup diagnostics.
