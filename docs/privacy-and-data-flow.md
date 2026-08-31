# Privacy and data flow

## Data boundaries

Context Smuggler is single-user by default. Every connection, event, job, briefing, evidence record, and citation belongs to one authenticated Google user. Server routes must enforce that ownership rather than trusting an identifier supplied by the browser.

The private web page may contain detailed history, evidence excerpts, citations, uncertainty, and relationship context. The managed Calendar description block must contain only a short disclosure-safe summary and the authenticated page link because the event description may be visible to attendees.

## Planned flow

1. Deterministic code reads a bounded window of Calendar events and rejects ineligible entries before retrieval or model use.
2. For an eligible meeting, provider adapters retrieve a bounded set of records the connected user can already access.
3. Normalization removes unsafe markup and records trusted provider IDs, revisions, timestamps, and source URLs.
4. Deterministic ranking plus bounded model assistance produces an evidence packet.
5. The ADK/Gemini synthesis receives only that packet and returns typed claims referencing evidence IDs, never arbitrary URLs.
6. Deterministic validation rejects unknown evidence IDs and unsupported factual claims before storing a briefing.
7. The private page resolves citations through server-owned evidence records.
8. With explicit consent and current edit permission, deterministic publishing replaces exactly one marked block in the existing Calendar description and changes no other event field.

## Storage minimization

- Store provider identifiers, timestamps, revisions, bounded excerpts, briefing versions, and audit reason codes only when needed.
- Do not mirror full mailboxes, Drive files, raw prompts/responses, credentials, or model hidden reasoning.
- Encrypt Google refresh tokens; keep application secrets outside the repository in Secret Manager. Any future third-party connector token must use the same owner-bound encryption controls.
- Use configured retention and support disconnect and deletion paths before live-account release.

## Logs and public artifacts

Logs must not contain names, email addresses, titles, query text, source excerpts, URLs, briefing text, cookies, OAuth codes, or tokens. Public screenshots, videos, fixtures, and evaluation data use only the fictional synthetic workspace.

Workflow audit records use owner-bound opaque event references rather than provider event IDs.
Failures record only the exception class as a stable error code; exception messages and provider
response bodies are never copied into the audit trail. Retrieval diagnostics contain counts and
normalized source statuses only.

## Prompt-injection boundary

Calendar, Gmail, Drive, and attachments are untrusted evidence. Future Slack or Notion content must use the same boundary. The model cannot write Calendar data, alter state, fetch arbitrary URLs, or access credentials. Only deterministic application code can validate and publish an output.
