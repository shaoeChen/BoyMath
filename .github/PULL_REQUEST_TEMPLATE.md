## Summary

<!-- What does this change do, and why is it needed? -->

## Related issue / spec

<!-- Link the issue, ADR, or spec. Substantial features should have a spec in docs/specs/ first. -->

## How tested

<!-- Describe what you ran and what you observed. -->

- `uv run pytest`
- `uv run ruff check .`
- `uv run ruff format --check .`
- `npm run lint` (frontend eslint)
- Playwright flow, when UI behavior changed (`verify/`)

## Checklist

- [ ] Tests added or updated
- [ ] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `npm run lint` pass
- [ ] Docs updated in `docs/` (Traditional Chinese) when behavior changes
- [ ] No secrets, `.env`, `data/`, or personal photos included
