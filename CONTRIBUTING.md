# Contributing to BoyMath

Thanks for taking the time to contribute. This is a small, self-hosted project used by real families, so the bar is simple: keep solving reliable, keep the data local, and leave the docs in better shape than you found them.

## Before you start

- For a bug, open a [bug report](https://github.com/shaoeChen/BoyMath/issues/new?template=bug_report.yml). Include the exact error text, your OS/Python versions, which model service you use (`LLM_BASE_URL` host and `LLM_MODEL`, never the key), and what `/api/health` returns.
- For a feature, open a [feature request](https://github.com/shaoeChen/BoyMath/issues/new?template=feature_request.yml) first. Non-trivial work in this repo starts with a written spec under [`docs/specs/`](docs/specs/), including an explicit **out of scope** section and a work-item table. A maintainer will help shape the spec before code is written.
- `docs/` is written in Traditional Chinese. If you do not write Chinese, describe the change in the issue; a maintainer will handle the spec text.

## Development setup

```bash
git clone https://github.com/shaoeChen/BoyMath.git
cd BoyMath
uv sync
cp .env.example .env    # Windows: Copy-Item .env.example .env
```

Runtime configuration is documented in the [README](README.md#install). Tests do not call the real model; they use local fakes, so no model connection (`LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`) is required to run the unit/integration suite.

```bash
uv run uvicorn app.main:app        # http://127.0.0.1:8000
```

## Checks

Run all of these before opening a pull request:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run pyright              # type-check app/ and scripts/
npm ci && npm run lint     # eslint for app/static/*.js
```

CI runs the four Python commands on Ubuntu and Windows with Python 3.13, plus `npm run lint` on Ubuntu with Node.js 22. Playwright end-to-end scripts in `verify/` are optional locally (they need a running server and seeded data) and are not part of CI.

## Code and docs conventions

- Follow the project [constitution](docs/CONSTITUTION.md) and [coding standards](docs/CODING_STANDARDS.md). The constitution takes precedence over any other document.
- User-facing text is Traditional Chinese; code identifiers are English. Add new terms to [`docs/GLOSSARY.md`](docs/GLOSSARY.md) with their Chinese/English pair.
- Comments explain *why*, never *what*. Long-lived rationale belongs in an ADR under `docs/adr/`; constraints belong in test names.
- Do not commit `.env`, `data/`, `logs/`, `verify-run-*`, or any real API key or photo. `.gitignore` covers them; double-check `git status` before committing.
- Keep the database schema migration idempotent (the app upgrades existing `data/boymath.db` in place).

## Commits and pull requests

- One topic per commit; imperative English subject (e.g. `Fix tablet camera fallback`).
- Reference the issue or spec in the PR description, and describe how you verified the change (commands, browsers/viewports for UI work, screenshots).
- Fill in the [pull request template](.github/PULL_REQUEST_TEMPLATE.md). PRs that change behavior without a spec or an agreed issue may be asked to start there.

## Community

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md). Report security issues privately per [SECURITY.md](SECURITY.md), never in a public issue.

## License

Contributions are accepted under the [MIT license](LICENSE).
