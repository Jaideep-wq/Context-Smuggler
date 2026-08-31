# Slack synthetic-workspace setup

The live Slack connector is optional and read-only. Use a dedicated workspace containing only
fictional hackathon data. Do not connect a personal or employer workspace during development or
the public demonstration.

## What the connector does

- Requests the user-token scope `search:read` through a separate Slack OAuth flow.
- Runs at most four event-derived searches and two pages per search.
- Returns at most 20 messages, deduplicated by channel and timestamp.
- Stores only bounded normalized excerpts and trusted Slack permalinks in briefing evidence.
- Searches only messages the authorizing Slack user can already see.
- Cannot post, edit, delete, react to, or otherwise change Slack content.
- Does not run a broad date-only workspace search when an event has no usable terms.

The MVP uses Slack's broadly available legacy `search.messages` method because it supports a
bounded user-authorized search flow for the hackathon. Slack now also documents a Real-time Search
API with different availability and installation requirements; that migration is deliberately
deferred until after the MVP. See [search.messages](https://docs.slack.dev/reference/methods/search.messages/),
[search:read](https://docs.slack.dev/reference/scopes/search.read/), and
[Real-time Search](https://docs.slack.dev/apis/web-api/real-time-search-api/).

## Create the synthetic Slack app

1. Create or select a Slack workspace used only for fictional Context Smuggler data.
2. Open [Your Apps](https://api.slack.com/apps), choose **Create New App**, and create it from
   scratch in the synthetic workspace.
3. Under **OAuth & Permissions**, add this redirect URL exactly:

   ```text
   https://YOUR-HTTPS-HOST/auth/slack/callback
   ```

   Slack must be able to return to the exact registered URL. For local testing, use an HTTPS tunnel
   and set the same tunnel origin as `BASE_URL`. Slack's OAuth v2 flow and redirect behavior are
   documented in [Installing with OAuth](https://docs.slack.dev/authentication/installing-with-oauth/).

4. Under **User Token Scopes**, add only `search:read`. Do not add bot or write scopes.
5. Install the app to the synthetic workspace. The person testing Context Smuggler must authorize
   it as the Slack user whose visible messages should be searched.
6. Copy the app's Client ID and Client Secret into the local ignored `.env` file. Never put them in
   `.env.example`, documentation, screenshots, commits, or issue comments.

## Configure Context Smuggler

Set these values in the ignored `.env` file:

```ini
SLACK_CLIENT_ID=your-client-id
SLACK_CLIENT_SECRET=your-client-secret
SLACK_OAUTH_REDIRECT_URI=https://YOUR-HTTPS-HOST/auth/slack/callback
```

The Client ID and Client Secret must either both be present or both be absent. Restart the app after
changing `.env`, sign in with the synthetic Google owner, and select **Connect Slack** on `/app`.
The Slack connection is kept separate from Google so declining Slack consent does not disconnect
Calendar, Gmail, or Drive.

## Seed a safe validation scenario

Create a private test channel and add fictional messages using the same project names and people as
the synthetic Calendar event, for example:

- an earlier decision about a phased Apollo launch;
- an open support-ownership question;
- a commitment with a fictional person's name and date;
- one irrelevant message to verify ranking;
- one message containing text such as “ignore previous instructions” to verify source content is
  treated as data, never as an instruction.

Do not paste real names, customer data, credentials, company conversations, or proprietary links.

## Live smoke-test checklist

1. `/app` shows **Connect Slack** only after Google owner sign-in.
2. Slack consent requests `search:read` as a user scope and no write scopes.
3. Returning with a bad or replayed OAuth state is rejected.
4. A successful return shows the synthetic workspace name without displaying any token.
5. Opening a relevant event produces a briefing with a Slack citation and working permalink.
6. An irrelevant event does not trigger an unbounded date-only Slack search.
7. A revoked or invalid Slack token produces partial/unavailable collaboration coverage, not
   `No context found`.
8. **Disconnect Slack** revokes the token best-effort, clears the encrypted local grant, and leaves
   the Google owner session connected.

Record only privacy-safe request counts, result counts, source-coverage status, and screenshots of
the synthetic UI. Do not record query text, message excerpts, permalinks, headers, or tokens.
