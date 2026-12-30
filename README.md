# BoyMath

**English** | [正體中文](README.zh-TW.md)

A self-hosted math tutor for middle school students. Take a photo of a problem and BoyMath first shows a *pattern card* with a few guiding questions, then walks through the solution one beat at a time. Problems are stored under "category → pattern", and before an exam you can generate similar problems to practise.

[![Watch the 2-minute intro video](https://img.youtube.com/vi/oYb4jNCercw/maxresdefault.jpg)](https://youtu.be/oYb4jNCercw)

▶ [Watch the 2-minute intro](https://youtu.be/oYb4jNCercw) (narration and subtitles in Traditional Chinese)

![Home screen](verify/1-home.png)

## Features

- **Photo in, question out** — use the page camera on desktop, or the native camera / photo picker on a tablet over LAN.
- **Think first, then watch** — a pattern card (what this type tests, which tools to use, common mistakes), 3–4 questions with hidden answers, then a one-line insight before the solution.
- **Step-by-step solutions** — every beat has the working and a "why this step" line; the last beat gives the answer.
- **Your own library** — categories are your topic buckets, patterns are specific techniques; rename, merge, move and delete without losing problems.
- **Exam prep** — pick a pattern or search across topics, generate similar problems, solve on paper, then reveal the worked solution.
- **Practice log with parent sign-off** — a parent checks the paper and taps OK; the app records *accepted*, never the child's answers. The parent can also tap "redo" or "needed help" on an item.
- **Pattern map** — each pattern earns up to three stars as accepted practice sets add up (1, 3 and 6 sets), with a small celebration the moment a parent taps OK. No percentages, no rankings.
- **Weekly parent report** — on demand, the model turns the week's practice log into a short, neutral summary: what was learned, where to practise a bit more, next steps, and pattern coverage. No scores, rankings or comparisons.
- **Read aloud (optional)** — per-beat "listen" and "read all" through a local OpenAI-compatible TTS service.
- **Share bundles** — export a category, a pattern, or a generated practice set as a text-only `.json` bundle (figures and hints included); importing merges by name and skips duplicate problem text. Every successful import is recorded under 匯入紀錄, where a wrong import can be reverted in one batch (that import's still-present problems are deleted; categories, patterns and cards stay).

## Requirements

| Requirement | Version | Purpose |
|---|---|---|
| Python | 3.13+ | Run the app |
| [uv](https://docs.astral.sh/uv/) | recent | Dependency management and launcher |
| An OpenAI-compatible chat API | — | Any service that serves `POST /chat/completions`: OpenAI, z.ai, OpenRouter, Ollama, LM Studio, vLLM… Photo capture needs a model that accepts images |
| OpenAI-compatible TTS (optional) | — | Read-aloud, e.g. Kokoro on `127.0.0.1:8880` |

## Install

```bash
# 1. Clone and install dependencies (uv creates .venv)
git clone https://github.com/shaoeChen/BoyMath.git
cd BoyMath
uv sync

# 2. Create .env (see below)
cp .env.example .env    # Windows PowerShell: Copy-Item .env.example .env
```

### `.env`

```dotenv
# Model connection: any OpenAI-compatible Chat Completions API
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=your-key
LLM_MODEL=gpt-4o-mini

# Optional: local OpenAI-compatible TTS; leave empty to hide read-aloud buttons
TTS_BASE_URL=http://127.0.0.1:8880
TTS_VOICE=zf_xiaoxiao
```

- `LLM_BASE_URL` (required): the base URL up to `/v1` (or the service's equivalent). BoyMath appends `/chat/completions`.
- `LLM_MODEL` (required): the model id sent as-is in each request. **Photo capture needs a model that accepts images**; similar problems and pattern cards work with any chat model.
- `LLM_API_KEY` (optional): sent as `Authorization: Bearer …`. Leave empty for local servers that need no key.
- `LLM_TIMEOUT_SECONDS` (optional): seconds to wait for one model reply, default `120`. Raise it for slow local models on CPU; invalid values (non-numeric, zero or negative) fall back to `120` with a warning in the log.
- `TTS_BASE_URL` / `TTS_VOICE` (optional): see [Read aloud](#read-aloud-optional).

There are no defaults; pick a service. Known base URLs:

| Service | `LLM_BASE_URL` | Key |
|---|---|---|
| OpenAI | `https://api.openai.com/v1` | required |
| z.ai Coding Plan (global) | `https://api.z.ai/api/coding/paas/v4` | required (`LLM_MODEL=glm-5.3-flash`) |
| z.ai Coding Plan (China) | `https://open.bigmodel.cn/api/coding/paas/v4` | required |
| z.ai pay-as-you-go | `https://api.z.ai/api/paas/v4` | required |
| OpenRouter | `https://openrouter.ai/api/v1` | required |
| Ollama | `http://127.0.0.1:11434/v1` | none (pick a vision model) |
| LM Studio | `http://127.0.0.1:1234/v1` | none |

The connection is only checked when you actually solve something; `/api/health` reports whether it is configured, not whether it works.

### Migrating from the z.ai / Pi setup

Earlier versions called z.ai through the Pi agent with `GLM_API_KEY` / `GLM_BASE_URL`. Those variables are no longer read (the app logs a warning if it still sees `GLM_API_KEY`). Rewrite `.env`:

```dotenv
# before
GLM_API_KEY=xxx
GLM_BASE_URL=coding-global
# after
LLM_BASE_URL=https://api.z.ai/api/coding/paas/v4
LLM_API_KEY=xxx
LLM_MODEL=glm-5.3-flash
```

Pi and `~/.pi/agent/models.json` are no longer needed; remove them if nothing else uses them.

## Run

```bash
uv run uvicorn app.main:app
```

Open `http://127.0.0.1:8000`.

```bash
# Another port
uv run uvicorn app.main:app --port 8001

# Listen on the LAN (tablet / phone)
uv run uvicorn app.main:app --host 0.0.0.0

# Auto-reload while developing (do not use for a solving session)
uv run uvicorn app.main:app --reload
```

## Use it on a tablet (LAN)

1. Start with a fixed port, **without** `--reload`:
   ```bash
   uv run uvicorn app.main:app --host 0.0.0.0 --port 8001
   ```
2. Allow inbound traffic only from your own subnet (administrator PowerShell):
   ```powershell
   New-NetFirewallRule -DisplayName "BoyMath 8001 (LAN)" -Direction Inbound `
     -Protocol TCP -LocalPort 8001 -Action Allow -RemoteAddress 192.168.1.0/24 -Profile Any
   ```
   Keep `-RemoteAddress`; do not open the port to the internet.
3. On the tablet open `http://<this-PC's-IPv4>:8001`.
4. Over plain `http://` the browser treats the page as insecure, so "Open camera" launches the system camera (Android) or the photo picker (iOS) instead of an in-page camera. Desktop `http://127.0.0.1:8001` keeps the in-page camera.

Trade-off documented in [ADR 0007](docs/adr/0007-區網以HTTP提供拍照走原生相機.md) (Traditional Chinese).

## Read aloud (optional)

Every solution beat has a "listen" button and the step list has "read all". Audio is proxied through BoyMath, so a TTS service bound to `127.0.0.1` still works from a tablet.

- Set `TTS_BASE_URL` to an OpenAI-compatible `/v1/audio/speech` service (e.g. Kokoro in Docker, port 8880); `TTS_VOICE` defaults to `zf_xiaoxiao`. List voices with `curl http://127.0.0.1:8880/v1/audio/voices`.
- Only the "why" prose is read, never the formulas; identical text is cached in memory.
- If the service is down or `TTS_BASE_URL` is empty, the buttons are hidden and solving is unaffected.

## How it works

1. **Take a photo** — on desktop the in-page camera; on a tablet the native camera or photo picker. Bad shot? "Not this one" deletes the problem and its photo immediately.
2. **Think first** — pattern card, then 3–4 questions with hidden answers, then a one-line insight.
3. **Watch the solution** — beats appear on demand; each has the working, a "why", and finally the answer. The header stays sticky so "back" is always reachable. With a panel open, the tablet/browser back button acts like the in-panel "回上一頁" button: it closes the panel and returns home instead of leaving the page.
4. **Save the pattern** — the model guesses a category and a pattern; both are editable, and near-duplicate names are folded into existing ones. New categories can be created inline.
5. **Organize** — rename or merge categories, move a pattern (with its problems and cards) to another category, delete a problem (its steps and photo go too).
6. **Exam prep** — pick a topic bucket, choose a pattern (or search across topics), see generation history, generate similar problems, solve on paper, reveal the solution.
7. **Share** — export a `.json` bundle from a category, a pattern, or a practice set result/log (text only, no photos; figures and hints included); the receiver imports it and same-named categories/patterns merge, duplicate problem text is skipped. Each import is listed under 匯入紀錄 in the library toolbar; press 批次復原 to delete that import's still-present problems in one go (categories, patterns and cards stay; retyped problems still count; cannot be undone).
8. **See what you have earned** — tap the star card on the home page (or 題型地圖 in the library toolbar) to see the stars of every pattern. Accepting several items of one practice set counts once.

## Verify the install

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run pyright
```

`uv run pyright` type-checks `app/` and `scripts/`.

`verify/` contains browser end-to-end scripts (Playwright, already in the dev dependencies; run with `uv run python`) and the small fake servers they run against; they are development-only and not needed to use the app. The full list with ports lives in [`docs/TECHSTACKS.md`](docs/TECHSTACKS.md).

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `/api/health` → `{ok: false, reason: "llm_not_configured"}` | `LLM_BASE_URL` or `LLM_MODEL` not set | Set them in `.env` and restart |
| Solving returns 502; `app_log` says the key was rejected (HTTP 401/403) | Wrong or missing `LLM_API_KEY` | Fix the key and restart |
| Solving returns 502; `app_log` mentions HTTP 404 | `LLM_BASE_URL` not ending at `/v1`, or `LLM_MODEL` misspelled | Check both values |
| Solving returns 502; `app_log` says the service rejected the request (e.g. image input) | The model does not accept images | Choose a vision-capable model |
| Solving returns 502; `app_log` says it cannot reach the host | Service down or wrong URL | Start the service or fix `LLM_BASE_URL` |
| Solving returns 502 "agent 輸出格式不對" | Model failed to return valid JSON twice | Retry; inspect `data/logs` and the `agent_call` table |
| 413 on upload | Still over 8 MB after downscaling | Crop or retake the photo |
| Tablet cannot connect | uvicorn bound to localhost, firewall, or different subnet | Add `--host 0.0.0.0` and the firewall rule; check Wi-Fi client isolation |
| Read-aloud button missing | `TTS_BASE_URL` unset or service down | Set it and restart, or start the TTS service |
| Import says "not a share bundle" | Wrong file or corrupted JSON | Re-export from the library; bundles are `.json` |

## Data and privacy

- Everything is local: `data/boymath.db` (SQLite), `data/images/` (problem photos), `data/logs/`. `data/` is git-ignored.
- `.env` is a local setting; recreate it on a new machine.
- Problem photos and text are sent to the model service you configure in `LLM_BASE_URL` for solving (nothing leaves the machine if that is a local server). Nothing else leaves the machine; there is no telemetry.
- `agent_call` stores every model call (full input and output) locally for debugging; share bundles exclude it.
- Binding `--host 0.0.0.0` exposes the app to your LAN with no authentication. Keep the firewall rule scoped to your subnet.

## Project docs

Design documents live in [`docs/`](docs/) and are written in Traditional Chinese: the constitution, specs, ADRs, glossary, structure and coding standards. Start with [`docs/specs/`](docs/specs/) and [`docs/adr/`](docs/adr/).

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first. Security reports: [SECURITY.md](SECURITY.md) — please do not open a public issue.

## License

[MIT](LICENSE) © 2026 BoyMath contributors
