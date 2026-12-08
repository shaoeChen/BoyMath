# BoyMath

**English** | [正體中文](README.zh-TW.md)

A self-hosted math tutor for middle school students. Take a photo of a problem and BoyMath first shows a *pattern card* with a few guiding questions, then walks through the solution one beat at a time. Problems are stored under "category → pattern", and before an exam you can generate similar problems to practise.

![Home screen](verify/1-home.png)

## Features

- **Photo in, question out** — use the page camera on desktop, or the native camera / photo picker on a tablet over LAN.
- **Think first, then watch** — a pattern card (what this type tests, which tools to use, common mistakes), 3–4 questions with hidden answers, then a one-line insight before the solution.
- **Step-by-step solutions** — every beat has the working and a "why this step" line; the last beat gives the answer.
- **Your own library** — categories are your topic buckets, patterns are specific techniques; rename, merge, move and delete without losing problems.
- **Exam prep** — pick a pattern or search across topics, generate similar problems, solve on paper, then reveal the worked solution.
- **Practice log with parent sign-off** — a parent checks the paper and taps OK; the app records *accepted*, never the child's answers.
- **Read aloud (optional)** — per-beat "listen" and "read all" through a local OpenAI-compatible TTS service.
- **Share bundles** — export a category or pattern as a text-only `.json` bundle; importing merges by name and skips duplicate problem text.

## Requirements

| Requirement | Version | Purpose |
|---|---|---|
| Python | 3.13+ | Run the app |
| [uv](https://docs.astral.sh/uv/) | recent | Dependency management and launcher |
| [Pi](https://github.com/badlogic/pi-mono) | 0.84.4 (tested) | Agent used to call the GLM model |
| z.ai API key | — | `GLM_API_KEY`; either pay-as-you-go or a Coding Plan works |
| OpenAI-compatible TTS (optional) | — | Read-aloud, e.g. Kokoro on `127.0.0.1:8880` |

Check Pi:

```bash
pi --version
```

## Install

```bash
# 1. Clone and install dependencies (uv creates .venv)
git clone https://github.com/OWNER/boymath.git
cd boymath
uv sync

# 2. Create .env (see below)
cp .env.example .env    # Windows PowerShell: Copy-Item .env.example .env

# 3. Configure Pi's model catalog (see models.json below)
```

### `.env`

```dotenv
GLM_API_KEY=your-key

# Optional: pin one endpoint; leave empty to probe all four at startup
# GLM_BASE_URL=

# Optional: local OpenAI-compatible TTS; leave empty to hide read-aloud buttons
TTS_BASE_URL=http://127.0.0.1:8880
TTS_VOICE=zf_xiaoxiao
```

- `GLM_API_KEY` (required): z.ai key. Pi's `models.json` reads the same variable.
- `GLM_BASE_URL` (optional): a label or full URL from the table below. Empty means auto-probe at startup.
- `TTS_BASE_URL` / `TTS_VOICE` (optional): see [Read aloud](#read-aloud-optional).

| Label | Base URL |
|---|---|
| `global` | `https://api.z.ai/api/paas/v4` |
| `cn` | `https://open.bigmodel.cn/api/paas/v4` |
| `coding-global` | `https://api.z.ai/api/coding/paas/v4` |
| `coding-cn` | `https://open.bigmodel.cn/api/coding/paas/v4` |

### `models.json`

Pi's built-in catalog marks `glm-5.3-flash` as text-only, so overwrite it. Edit `~/.pi/agent/models.json` and define all four providers (same shape, different name and base URL):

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

With all four defined, auto-probing finds a working endpoint regardless of which plan or site the key belongs to.

> **Local models:** the provider and model are currently fixed (`zai` / `glm-5.3-flash`). Pointing BoyMath at a local OpenAI-compatible server needs code changes; see [`docs/`](docs/) for the current design.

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
3. **Watch the solution** — beats appear on demand; each has the working, a "why", and finally the answer. The header stays sticky so "back" is always reachable.
4. **Save the pattern** — the model guesses a category and a pattern; both are editable, and near-duplicate names are folded into existing ones. New categories can be created inline.
5. **Organize** — rename or merge categories, move a pattern (with its problems and cards) to another category, delete a problem (its steps and photo go too).
6. **Exam prep** — pick a topic bucket, choose a pattern (or search across topics), see generation history, generate similar problems, solve on paper, reveal the solution.
7. **Share** — export a `.json` bundle (text only, no photos); the receiver imports it and same-named categories/patterns merge, duplicate problem text is skipped.

## Verify the install

```bash
uv run pytest          # 226 tests
uv run ruff check .
uv run ruff format --check .
```

`verify/` contains browser end-to-end scripts (Playwright, `npm install playwright` first) and the small fake servers they run against; they are development-only and not needed to use the app.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `/api/health` → `{ok: false, reason: "missing_api_key"}` | `GLM_API_KEY` not set | Set it in `.env` and restart |
| `/api/health` → `endpoint: null` | None of the four endpoints answered | Check key/quota, or clear `GLM_BASE_URL` so it auto-probes |
| Solving returns 503 `pi_not_found` | `pi` not on `PATH` | Install Pi or fix `PATH` |
| Solving returns 502 "agent 輸出格式不對" | Model failed to return valid JSON twice | Retry; inspect `data/logs` and the `agent_call` table |
| 413 on upload | Still over 8 MB after downscaling | Crop or retake the photo |
| Tablet cannot connect | uvicorn bound to localhost, firewall, or different subnet | Add `--host 0.0.0.0` and the firewall rule; check Wi-Fi client isolation |
| Read-aloud button missing | `TTS_BASE_URL` unset or service down | Set it and restart, or start the TTS service |
| Import says "not a share bundle" | Wrong file or corrupted JSON | Re-export from the library; bundles are `.json` |

## Data and privacy

- Everything is local: `data/boymath.db` (SQLite), `data/images/` (problem photos), `data/logs/`. `data/` is git-ignored.
- `.env` and `~/.pi/agent/models.json` are local settings; recreate them on a new machine.
- Problem photos and text are sent to the configured model endpoint (z.ai by default) for solving. Nothing else leaves the machine; there is no telemetry.
- `agent_call` stores every model call (full input and output) locally for debugging; share bundles exclude it.
- Binding `--host 0.0.0.0` exposes the app to your LAN with no authentication. Keep the firewall rule scoped to your subnet.

## Project docs

Design documents live in [`docs/`](docs/) and are written in Traditional Chinese: the constitution, specs, ADRs, glossary, structure and coding standards. Start with [`docs/specs/`](docs/specs/) and [`docs/adr/`](docs/adr/).

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first. Security reports: [SECURITY.md](SECURITY.md) — please do not open a public issue.

## License

[MIT](LICENSE) © 2026 BoyMath contributors
