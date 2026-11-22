# Context Smuggler

Context Smuggler prepares upcoming Google Calendar meetings and meaningful timed solo events without waiting for a chat command. It gathers relevant Calendar, Gmail, and Drive context, ranks and deduplicates the evidence, and creates a private event briefing whose factual claims link back to their sources. A short disclosure-safe summary and authenticated briefing link can be placed in one protected block in the original event description.

The hackathon MVP is meeting-first, but attendee-less timed events use the same briefing flow. Calendar, Gmail, and Drive are the complete source scope. Slack, linked/shared Notion retrieval, Microsoft Teams, and additional connectors are deferred to a separate optional post-MVP phase. Development, tests, screenshots, and the public demo use fictional data by default.

## Current status

Milestones 1 and 2 are complete. The project now has a polished, fully local synthetic flow: it discovers an upcoming Apollo meeting, advances a fake clock to T−45, retrieves and ranks fictional Calendar/Gmail/Drive evidence, synthesizes a typed briefing, validates its citations, publishes the owner-private page, and updates one protected Calendar description block. Replays, no-change refreshes, source revisions, partial source outages, unsafe output, and Calendar edit conflicts are covered by deterministic tests.

Milestone 3 follow-up work is complete on the `phase-3-followup` branch. Secure Google OAuth, owner sessions, encrypted refresh tokens, read-only Calendar discovery/history, tenant-isolated links, manual refresh, and generated private pages work with the synthetic Google test account. Deterministic classification now treats attendee count as only secondary context: strong routines skip, strong meeting/work signals brief, and ambiguous events brief conservatively. Cancelled and declined events remain private status-aware briefings and are never published back to Calendar. `No context found` remains reserved for a successful search of every enabled source; disconnected or failed sources produce an explicit partial-coverage warning.

Milestone 4 is in progress on the `phase-4` branch. Its local Gmail/Drive implementation and automated evaluation are complete: one explicit read-only Google Workspace authorization, bounded event-derived retrieval, direct Drive attachment priority, relevant Meet transcript discovery, cross-source relevance/ranking/deduplication, trusted citations, adversarial-source defenses, evidence minimization, and honest partial-source behavior. The synthetic Apollo quality gate retrieves all five required context records, excludes the obsolete brief, and resolves every generated citation. Mock mode still requires no live credentials. The only remaining acceptance check is one live synthetic-account Gmail/Drive smoke test.

See [ROADMAP.md](ROADMAP.md) for progress and [docs/PHASE_1_ROADMAP.md](docs/PHASE_1_ROADMAP.md) for the complete product and architecture plan.
Measured Phase 4 retrieval and citation results are in [docs/phase-4-evaluation.md](docs/phase-4-evaluation.md).

### Phase 5 Firestore preview

For the dedicated synthetic Google test account, set `FIRESTORE_BRIEFINGS_ENABLED=true` in live mode and set `GOOGLE_CLOUD_PROJECT` to a test project with a default Firestore database. Use Application Default Credentials with access to that database. Opening the upcoming-events list discovers events and starts preparation in the background. The event page shows the saved briefing or preparation status. Manual refresh checks in the background while the saved briefing stays available.

Preview jobs run in the web process. After a restart, reconnect the synthetic account and rediscover its events to load saved versions. The [Cloud Scheduler preview](docs/scheduler-setup.md) can trigger discovery while the browser is closed. Durable job delivery and automated retention and deletion are still Phase 5 work. Use fictional data in the preview.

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

Open `http://127.0.0.1:8000`. The app redirects to the synthetic demo, which needs no Google account or model credentials. Select **Run autonomous cycle** to execute the complete meeting flow. The briefing page also provides safe controls for a no-change refresh, a new Drive revision, a Gmail outage, and a scenario reset. Use `http://127.0.0.1:8000/healthz` for the content-free health response.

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
| `MODEL_MODE` | Uses deterministic `fake` synthesis or the live `adk`/Vertex path. | `fake` |
| `MOCK_SCENARIO` | Selects the checked-in scenario manifest. | `apollo_launch_review` |
| `CALENDAR_LOOKAHEAD_HOURS` | Bounds the future Calendar window. | `24` |
| `BRIEFING_LEAD_MINUTES` | Planned first generation time before a meeting. | `45` |
| `FRESHNESS_LEAD_MINUTES` | Planned final source-change check before a meeting. | `10` |
| `GEMINI_MODEL` | Model used by the one ADK agent in live model mode. | `gemini-3.5-flash` |
| `GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET` | Web OAuth client credentials, required only in live mode. | empty |
| `GOOGLE_OAUTH_REDIRECT_URI` | Exact OAuth callback registered with Google. | local callback |
| `SESSION_SECRET` | Independent signing secret for the owner session. | empty |
| `TOKEN_ENCRYPTION_KEY` | URL-safe base64 32-byte AES-GCM key for refresh tokens. | empty |
| `SLACK_CLIENT_ID` / `SLACK_CLIENT_SECRET` | Deferred optional-phase Slack app credentials; unused by the MVP UI. | empty |
| `SLACK_OAUTH_REDIRECT_URI` | Deferred optional-phase Slack callback. | derived from `BASE_URL` |

`MODEL_MODE=adk` also requires `GOOGLE_CLOUD_PROJECT` and Vertex credentials available through Application Default Credentials. The Google Workspace OAuth grant does not provide Vertex credentials. Follow [docs/gemini-setup.md](docs/gemini-setup.md) to run the configuration check and one fictional end-to-end Gemini smoke test. `MOCK_MODE=false` enables live read-only Calendar, Gmail, and Drive retrieval through one Google Workspace authorization and requires all Google OAuth/session/token settings. Follow [docs/google-oauth-setup.md](docs/google-oauth-setup.md) for the synthetic-account source smoke test. The preserved Slack prototype and [docs/slack-setup.md](docs/slack-setup.md) belong to the deferred optional phase and are not part of MVP acceptance.

## Repository layout

```text
src/context_smuggler/
  app.py                 FastAPI application factory
  config.py              validated environment settings
  composition.py         mock/live provider selection boundary
  domain/                provider-neutral meeting and evidence contracts
  mock_workspace/        synthetic provider composition
  agent/                 typed brief schema, prompt, fake synthesis, and one ADK agent
  services/              retrieval, validation, publishing, workflow, and demo runtime
  web/                   private routes, templates, and styling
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
  google-oauth-setup.md   synthetic-account live smoke-test instructions
  gemini-setup.md         Vertex AI readiness and synthetic model smoke test
  slack-setup.md          deferred optional Slack connector validation
  phase-4-evaluation.md   retrieval, citation, and security gate results
```

## Architecture principles

- Deterministic code owns eligibility, scheduling, authorization, state, retries, deduplication, citation validation, and Calendar writes.
- One Google ADK agent with Gemini handles bounded semantic decisions and briefing synthesis; deterministic fake synthesis keeps local tests and demonstrations repeatable.
- The detailed briefing is owner-authenticated. The Calendar description summary is intentionally disclosure-safe because it may be visible to attendees.
- Every factual briefing claim must cite evidence from that generation attempt.
- Provider content is untrusted data, never instructions.
- Mock and live providers share ports so the full synthetic flow remains runnable throughout development.

The planned topology and trust boundaries are in [docs/architecture.mmd](docs/architecture.mmd). Privacy rules are in [docs/privacy-and-data-flow.md](docs/privacy-and-data-flow.md).

## Contributing

Read [AGENTS.md](AGENTS.md) and [CONTRIBUTING.md](CONTRIBUTING.md) before changing the project. Work in roadmap order, preserve unrelated changes, add tests for behavior changes, and do not commit secrets or real Workspace data.
