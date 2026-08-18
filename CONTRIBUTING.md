# Contributing

`AGENTS.md` is the permanent source of repository working rules. This page provides the short human workflow.

1. Read `ROADMAP.md` and work only on the current milestone or requested task.
2. Run `git status` before editing and preserve existing work.
3. Keep local development in `MOCK_MODE=true` unless a live-integration task explicitly requires otherwise.
4. Add or update deterministic tests with each behavior change.
5. Run formatting, linting, type checks, and tests before handoff.
6. Update the roadmap only after the milestone acceptance criteria pass.
7. Never commit `.env`, tokens, OAuth credentials, service-account keys, real Calendar/Gmail/Drive data, or sensitive logs.

Useful commands:

```powershell
uv sync --frozen
scripts\check.cmd
uv run uvicorn context_smuggler.app:app --reload
```

Do not commit, push, deploy, create cloud resources, or modify external integrations unless the user explicitly requests that action.
