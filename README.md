# Context Smuggler

Context Smuggler prepares an upcoming Google Calendar meeting without waiting for a chat command. It gathers relevant Calendar, Gmail, and Drive context, ranks and deduplicates the evidence, and creates a private meeting briefing whose factual claims link back to their sources. A short disclosure-safe summary and authenticated briefing link can be placed in one protected block in the original event description.

The hackathon MVP is meeting-first. Development, tests, screenshots, and the public demo use fictional data by default. Personal-event briefings, Notion, and Calendar push notifications are outside the MVP.

## Current status

Milestone 1 provides the Python/FastAPI foundation, validated configuration, domain and provider boundaries, synthetic Apollo scenario, shallow web routes, and starter quality checks. The actual autonomous briefing workflow begins in Milestone 2 and is not claimed as implemented yet.

See [ROADMAP.md](ROADMAP.md) for progress and [docs/PHASE_1_ROADMAP.md](docs/PHASE_1_ROADMAP.md) for the complete product and architecture plan.

## Local setup

Requirements:

- Python 3.12
- [`uv`](https://docs.astral.sh/uv/)
- No Google credentials for local mock mode

From a clean clone:

```powershell
uv sync --frozen
Copy-Item .env.example .env
uv run uvicorn context_smuggler.app:app --reload
```

Open `http://127.0.0.1:8000` for the minimal landing page or `http://127.0.0.1:8000/healthz` for the content-free health response.

On macOS or Linux, replace the copy command with `cp .env.example .env`.

## Quality checks

Run the same checks locally that CI runs:

```powershell
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest --cov=context_smuggler --cov-report=term-missing
```

On Windows, `scripts\check.cmd` runs all four commands and keeps the `uv` cache inside the ignored workspace directory.

## Configuration

`.env.example` contains safe mock-mode defaults and empty placeholders for later Google Cloud milestones. Copy it to `.env`; never put credentials in `.env.example` or commit the filled `.env` file.

Important current settings:

| Variable | Purpose | Default |
|---|---|---|
| `APP_ENV` | Selects local, test, staging, or production behavior. | `local` |
| `MOCK_MODE` | Uses checked-in fictional providers and requires no Google account. | `true` |
| `MOCK_SCENARIO` | Selects the checked-in scenario manifest. | `apollo_launch_review` |
| `CALENDAR_LOOKAHEAD_HOURS` | Bounds the future Calendar window. | `24` |
| `BRIEFING_LEAD_MINUTES` | Planned first generation time before a meeting. | `45` |
| `FRESHNESS_LEAD_MINUTES` | Planned final source-change check before a meeting. | `10` |

Live mode intentionally fails with a clear message until the Google adapters are implemented in Milestones 3 and 4.

## Repository layout

```text
src/context_smuggler/
  app.py                 FastAPI application factory
  config.py              validated environment settings
  composition.py         mock/live provider selection boundary
  domain/                provider-neutral meeting and evidence contracts
  mock_workspace/        synthetic provider composition
  web/                   HTTP routes
mock_workspace/
  scenarios/             fictional Calendar, Gmail, and Drive fixtures
tests/
  unit/                  domain and configuration tests
  integration/           application boundary tests
  contract/              provider-shaped fixture contracts
  security/              secret and repository hygiene checks
docs/
  architecture.mmd       architecture diagram source
  privacy-and-data-flow.md
```

## Architecture principles

- Deterministic code owns eligibility, scheduling, authorization, state, retries, deduplication, citation validation, and Calendar writes.
- One Google ADK agent with Gemini handles bounded semantic decisions and briefing synthesis beginning in Milestone 2.
- The detailed briefing is owner-authenticated. The Calendar description summary is intentionally disclosure-safe because it may be visible to attendees.
- Every factual briefing claim must cite evidence from that generation attempt.
- Provider content is untrusted data, never instructions.
- Mock and live providers share ports so the full synthetic flow remains runnable throughout development.

The planned topology and trust boundaries are in [docs/architecture.mmd](docs/architecture.mmd). Privacy rules are in [docs/privacy-and-data-flow.md](docs/privacy-and-data-flow.md).

## Contributing

Read [AGENTS.md](AGENTS.md) and [CONTRIBUTING.md](CONTRIBUTING.md) before changing the project. Work in roadmap order, preserve unrelated changes, add tests for behavior changes, and do not commit secrets or real Workspace data.
