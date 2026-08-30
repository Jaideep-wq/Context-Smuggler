"""Owner-bound Slack OAuth installation using the minimum search user scope."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx

from context_smuggler.auth.models import OAuthError

SLACK_AUTHORIZATION_ENDPOINT = "https://slack.com/oauth/v2/authorize"
SLACK_TOKEN_ENDPOINT = "https://slack.com/api/oauth.v2.access"
SLACK_REVOKE_ENDPOINT = "https://slack.com/api/auth.revoke"
SLACK_SEARCH_SCOPE = "search:read"


class SlackOAuthError(OAuthError):
    """A safe Slack OAuth failure that never contains tokens or response bodies."""


@dataclass(frozen=True, slots=True)
class SlackAuthorizationRequest:
    url: str
    state: str


@dataclass(frozen=True, slots=True)
class SlackOAuthGrant:
    access_token: str
    granted_scopes: tuple[str, ...]
    slack_user_id: str
    workspace_id: str
    workspace_name: str


class SlackOAuthClient:
    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.client_id = client_id
        self._client_secret = client_secret
        self._transport = transport

    def begin(self, *, redirect_uri: str) -> SlackAuthorizationRequest:
        state = secrets.token_urlsafe(32)
        query = urlencode(
            {
                "client_id": self.client_id,
                "redirect_uri": redirect_uri,
                "user_scope": SLACK_SEARCH_SCOPE,
                "state": state,
            }
        )
        return SlackAuthorizationRequest(
            url=f"{SLACK_AUTHORIZATION_ENDPOINT}?{query}",
            state=state,
        )

    async def exchange(self, *, code: str, redirect_uri: str) -> SlackOAuthGrant:
        payload = await self._post_json(
            SLACK_TOKEN_ENDPOINT,
            data={"code": code, "redirect_uri": redirect_uri},
            auth=httpx.BasicAuth(self.client_id, self._client_secret),
        )
        if payload.get("ok") is not True:
            raise SlackOAuthError("Slack authorization failed")
        authed_user = _mapping(payload.get("authed_user"))
        team = _mapping(payload.get("team"))
        access_token = _string(authed_user.get("access_token"))
        slack_user_id = _string(authed_user.get("id"))
        workspace_id = _string(team.get("id"))
        workspace_name = _string(team.get("name"))
        scopes = _scopes(authed_user.get("scope"))
        if (
            not access_token
            or not slack_user_id
            or not workspace_id
            or SLACK_SEARCH_SCOPE not in scopes
        ):
            raise SlackOAuthError("Slack did not grant the required search permission")
        return SlackOAuthGrant(
            access_token=access_token,
            granted_scopes=scopes,
            slack_user_id=slack_user_id,
            workspace_id=workspace_id,
            workspace_name=workspace_name or workspace_id,
        )

    async def revoke(self, access_token: str) -> bool:
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=10) as client:
                response = await client.post(
                    SLACK_REVOKE_ENDPOINT,
                    headers={"Authorization": f"Bearer {access_token}"},
                )
        except httpx.HTTPError:
            return False
        try:
            payload = response.json()
        except ValueError:
            return False
        return (
            response.status_code == 200 and isinstance(payload, dict) and payload.get("ok") is True
        )

    async def _post_json(
        self,
        url: str,
        *,
        data: dict[str, str],
        auth: httpx.Auth,
    ) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=10) as client:
                response = await client.post(
                    url,
                    data=data,
                    auth=auth,
                    headers={"Accept": "application/json"},
                )
        except httpx.HTTPError as error:
            raise SlackOAuthError("Slack authorization is temporarily unavailable") from error
        if response.is_error:
            raise SlackOAuthError(f"Slack authorization failed with status {response.status_code}")
        try:
            payload = response.json()
        except ValueError as error:
            raise SlackOAuthError("Slack returned an invalid authorization response") from error
        if not isinstance(payload, dict):
            raise SlackOAuthError("Slack returned an invalid authorization response")
        return payload


def _mapping(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _string(value: object) -> str:
    return value if isinstance(value, str) else ""


def _scopes(value: object) -> tuple[str, ...]:
    if not isinstance(value, str):
        return ()
    return tuple(scope.strip() for scope in value.split(",") if scope.strip())
