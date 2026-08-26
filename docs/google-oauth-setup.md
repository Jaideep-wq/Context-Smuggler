# Google OAuth and Calendar smoke-test setup

Milestone 3 keeps Calendar access read-only and is intended to use a dedicated account containing only synthetic hackathon events. Do not connect a personal or company Workspace account.

## Google Cloud prerequisites

In a Google Cloud project controlled by the project owner:

1. Enable the Google Calendar API.
2. Configure the OAuth consent screen and add the dedicated synthetic Google account as a test user.
3. Create an OAuth 2.0 Client ID with application type **Web application**.
4. Add this exact local authorized redirect URI: `http://127.0.0.1:8000/auth/google/callback`.
5. Keep the client ID and client secret outside Git.

The app uses Google's server-side authorization-code flow with state, nonce, PKCE, offline access, and incremental authorization. The only Workspace data scope requested in Milestone 3 is `https://www.googleapis.com/auth/calendar.events.readonly`; Gmail and Drive consent remains deferred to Milestone 4.

Official references:

- [OAuth 2.0 for web server applications](https://developers.google.com/identity/protocols/oauth2/web-server)
- [OAuth 2.0 security best practices](https://developers.google.com/identity/protocols/oauth2/resources/best-practices)
- [Google Calendar API scopes](https://developers.google.com/workspace/calendar/api/auth)

## Local secret configuration

Copy `.env.example` to `.env`, set `MOCK_MODE=false`, and fill these values:

```dotenv
GOOGLE_OAUTH_CLIENT_ID=your-web-client-id
GOOGLE_OAUTH_CLIENT_SECRET=your-web-client-secret
GOOGLE_OAUTH_REDIRECT_URI=http://127.0.0.1:8000/auth/google/callback
SESSION_SECRET=an-independent-random-secret
SESSION_COOKIE_SECURE=false
TOKEN_ENCRYPTION_KEY=a-url-safe-base64-encoded-32-byte-key
TOKEN_ENCRYPTION_KEY_VERSION=1
```

Generate independent random values in PowerShell without printing or storing them in the repository:

```powershell
$sessionBytes = New-Object byte[] 32
[Security.Cryptography.RandomNumberGenerator]::Fill($sessionBytes)
[Convert]::ToBase64String($sessionBytes)

$tokenBytes = New-Object byte[] 32
[Security.Cryptography.RandomNumberGenerator]::Fill($tokenBytes)
[Convert]::ToBase64String($tokenBytes).Replace('+', '-').Replace('/', '_')
```

Use different values for the session secret and token-encryption key. The encryption key must decode to exactly 32 bytes. Staging and production configuration rejects an insecure session cookie.

## Run the live Calendar smoke test

Create several fictional events in the synthetic account: one accepted meeting with attendees, one declined meeting, and one recurring meeting with a prior instance. Then run:

```powershell
uv sync --frozen
uv run uvicorn context_smuggler.app:app --reload
```

Open `http://127.0.0.1:8000`, connect the synthetic account, and verify:

- accepted meetings inside the 24-hour lookahead appear as eligible;
- declined, cancelled, unsupported all-day, and explicit `#nobrief` events are skipped;
- a recurring meeting shows prior visible instances;
- the private event URL cannot be opened in a signed-out browser;
- manual refresh re-reads Calendar without changing the event;
- disconnect revokes access on a best-effort basis, destroys the stored token ciphertext, and clears the session;
- revoked authorization produces a clear reconnect state.

The live identity repository is intentionally in memory until Firestore arrives in Milestone 5. Restarting the app therefore requires reconnecting. No Calendar write scope is requested and no Calendar field is changed in Milestone 3.