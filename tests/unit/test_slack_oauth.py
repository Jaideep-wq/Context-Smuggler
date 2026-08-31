import asyncio
import base64
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from context_smuggler.auth.slack_oauth import (
    SLACK_AUTHORIZATION_ENDPOINT,
    SLACK_SEARCH_SCOPE,
    SlackOAuthClient,
    SlackOAuthError,
)


def test_slack_authorization_requests_only_the_search_user_scope() -> None:
    client = SlackOAuthClient(client_id="slack-client", client_secret="slack-secret")

    request = client.begin(redirect_uri="https://example.test/auth/slack/callback")
    parsed = urlparse(request.url)
    query = parse_qs(parsed.query)

    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == SLACK_AUTHORIZATION_ENDPOINT
    assert query["client_id"] == ["slack-client"]
    assert query["redirect_uri"] == ["https://example.test/auth/slack/callback"]
    assert query["user_scope"] == [SLACK_SEARCH_SCOPE]
    assert query["state"] == [request.state]
    assert "scope" not in query


def test_slack_exchange_uses_the_owner_user_token_and_basic_auth() -> None:
    observed: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        observed["authorization"] = request.headers["authorization"]
        observed["body"] = request.content.decode()
        return httpx.Response(
            200,
            json={
                "ok": True,
                "access_token": "xoxb-bot-token-must-not-be-used",
                "authed_user": {
                    "id": "U123",
                    "scope": SLACK_SEARCH_SCOPE,
                    "access_token": "xoxp-owner-token",
                },
                "team": {"id": "T123", "name": "Synthetic Workspace"},
            },
        )

    client = SlackOAuthClient(
        client_id="slack-client",
        client_secret="slack-secret",
        transport=httpx.MockTransport(handler),
    )
    grant = asyncio.run(
        client.exchange(
            code="one-time-code",
            redirect_uri="https://example.test/auth/slack/callback",
        )
    )

    expected = base64.b64encode(b"slack-client:slack-secret").decode()
    assert observed["authorization"] == f"Basic {expected}"
    assert "one-time-code" in observed["body"]
    assert grant.access_token == "xoxp-owner-token"
    assert grant.workspace_id == "T123"
    assert grant.workspace_name == "Synthetic Workspace"


def test_slack_exchange_rejects_a_grant_without_search_permission() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            200,
            json={
                "ok": True,
                "authed_user": {
                    "id": "U123",
                    "scope": "channels:read",
                    "access_token": "xoxp-owner-token",
                },
                "team": {"id": "T123", "name": "Synthetic Workspace"},
            },
        )

    client = SlackOAuthClient(
        client_id="slack-client",
        client_secret="slack-secret",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(SlackOAuthError, match="required search permission"):
        asyncio.run(client.exchange(code="code", redirect_uri="https://example.test/callback"))


def test_slack_revocation_is_best_effort() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer xoxp-owner-token"
        return httpx.Response(200, json={"ok": True, "revoked": True})

    client = SlackOAuthClient(
        client_id="slack-client",
        client_secret="slack-secret",
        transport=httpx.MockTransport(handler),
    )

    assert asyncio.run(client.revoke("xoxp-owner-token")) is True
