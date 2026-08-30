# Gemini and Google ADK setup

Context Smuggler uses one Google ADK agent with Gemini 3.5 Flash through Vertex AI. The
Calendar, Gmail, and Drive OAuth connection authorizes access to the signed-in user's
Workspace data; it does **not** authorize the server to call Vertex AI. Local Vertex calls
use Google Cloud Application Default Credentials (ADC), while the deployed Cloud Run service
will use its own service identity.

The checked-in defaults keep `MODEL_MODE=fake`, so cloning and testing the project never makes
a billable model request.

## One-time Google Cloud setup

Use a Google Cloud project with billing enabled. Enable the Vertex AI API and grant the
developer account the Vertex AI User role. Follow Google's official
[Vertex AI Gemini quickstart](https://cloud.google.com/vertex-ai/generative-ai/docs/start/quickstart)
and [local ADC guide](https://cloud.google.com/docs/authentication/provide-credentials-adc#local-dev).

On the development computer:

```powershell
gcloud init
gcloud config set project YOUR_PROJECT_ID
gcloud services enable aiplatform.googleapis.com
gcloud auth application-default login
```

The API-enable and IAM steps change Google Cloud state and should be performed only in the
intended hackathon project.

## Local configuration

Set these values in the ignored local `.env` file:

```ini
MODEL_MODE=adk
GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID
GOOGLE_CLOUD_LOCATION=global
GOOGLE_GENAI_USE_VERTEXAI=true
GEMINI_MODEL=gemini-3.5-flash
```

Do not put ADC files, API keys, service-account JSON, or a filled `.env` in the repository.

## Verify before using real Workspace evidence

First perform the privacy-safe local readiness check. It discovers configuration and ADC but
does not invoke Gemini:

```powershell
uv run python -m context_smuggler.agent.smoke
```

Then run one explicit end-to-end call:

```powershell
uv run python -m context_smuggler.agent.smoke --run
```

The smoke test uses only the checked-in fictional Apollo event and synthetic Calendar, Gmail,
Drive, and collaboration evidence. It passes only if ADK receives structured Gemini output,
the existing grounding validator accepts the required claims, every citation resolves to
evidence from that attempt, and the in-memory Calendar publisher produces one safe managed
block. The command prints only counts and statuses, not prompts, evidence excerpts, model
output, project IDs, or credentials.

After the synthetic smoke passes, restart the application with `MODEL_MODE=adk`. Live event
briefings will then use Gemini; `MODEL_MODE=fake` keeps the deterministic local demonstration.

## Troubleshooting

- `MODEL_MODE must be set to adk`: update only the ignored `.env` file.
- `GOOGLE_CLOUD_PROJECT must be set`: use the project ID, not its display name or number.
- `Application Default Credentials were not found`: install the Google Cloud CLI and run
  `gcloud auth application-default login`.
- `403 PermissionDenied`: verify that the Vertex AI API is enabled and the calling identity
  has `roles/aiplatform.user` on the configured project.
- Model-not-found errors: confirm `GEMINI_MODEL=gemini-3.5-flash` and
  `GOOGLE_CLOUD_LOCATION=global`.

Google's current
[Gemini 3.5 Flash documentation](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash)
identifies `gemini-3.5-flash` as a stable structured-output-capable model. Context Smuggler
does not send deprecated sampling parameters and keeps the model to one bounded synthesis
attempt with deterministic post-generation validation.
