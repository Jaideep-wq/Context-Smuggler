"""Google server-side OAuth with state/nonce/PKCE inputs owned by the web session."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import secrets
from collections.abc import Mapping
from typing import Any, Protocol, cast
from urllib.parse import urlencode

import httpx
from google.auth import exceptions as google_auth_exceptions
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2 import id_token

from context_smuggler.auth.models import (
    AuthorizationRequest,
    OAuthCallbackResult,
    OAuthError,
    OAuthIdentity,
    OAuthTokens,
    ReauthorizationRequired,
)

AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
REVOCATION_ENDPOINT = "https://oauth2.googleapis.com/revoke"
CALENDAR_READ_SCOPE = "https://www.googleapis.com/auth/calendar.events.readonly"
GMAIL_READ_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
DRIVE_READ_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
IDENTITY_SCOPES = (
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
)
INITIAL_SCOPES = (*IDENTITY_SCOPES, CALENDAR_READ_SCOPE)
CONTEXT_SCOPES = (GMAIL_READ_SCOPE, DRIVE_READ_SCOPE)
ID_TOKEN_CLOCK_SKEW_SECONDS = 10


class IdTokenVerifier(Protocol):
    async def verify(self, token: str, *, audience: str, nonce: str) -> Mapping[str, Any]:
        """Verify signature, issuer, audience, expiry, and nonce."""


class GoogleIdTokenVerifier:
    async def verify(self, token: str, *, audience: str, nonce: str) -> Mapping[str, Any]:
        try:
            claims = cast(
                Mapping[str, Any],
                await asyncio.to_thread(
                    id_token.verify_oauth2_token,
                    token,
                    GoogleAuthRequest(),
                    audience,
                    ID_TOKEN_CLOCK_SKEW_SECONDS,
                ),
            )
        except google_auth_exceptions.GoogleAuthError as error:
            raise OAuthError("OAuth ID token validation failed") from error
        if not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
            raise OAuthError("OAuth ID token nonce mismatch")
        return claims


class GoogleOAuthClient:
    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        verifier: IdTokenVerifier | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.client_id = client_id
        self._client_secret = client_secret
        self._verifier = verifier or GoogleIdTokenVerifier()
        self._transport = transport

    def begin(
        self,
        *,
        redirect_uri: str,
        additional_scopes: tuple[str, ...] = (),
    ) -> AuthorizationRequest:
        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        code_verifier = secrets.token_urlsafe(64)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest())
            .rstrip(b"=")
            .decode()
        )
        requested_scopes = tuple(dict.fromkeys((*INITIAL_SCOPES, *additional_scopes)))
        query = urlencode(
            {
                "client_id": self.client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": " ".join(requested_scopes),
                "access_type": "offline",
                "include_granted_scopes": "true",
                "prompt": "consent",
                "state": state,
                "nonce": nonce,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
        return AuthorizationRequest(
            url=f"{AUTHORIZATION_ENDPOINT}?{query}",
            state=state,
            nonce=nonce,
            code_verifier=code_verifier,
        )

    async def exchange(
        self,
        *,
        code: str,
        redirect_uri: str,
        nonce: str,
        code_verifier: str,
    ) -> OAuthCallbackResult:
        payload = await self._token_request(
            {
                "code": code,
                "client_id": self.client_id,
                "client_secret": self._client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": code_verifier,
            }
        )
        raw_id_token = payload.get("id_token")
        access_token = payload.get("access_token")
        if not isinstance(raw_id_token, str) or not isinstance(access_token, str):
            raise OAuthError("OAuth response omitted required tokens")
        claims = await self._verifier.verify(
            raw_id_token,
            audience=self.client_id,
            nonce=nonce,
        )
        subject = claims.get("sub")
        email = claims.get("email")
        if not isinstance(subject, str) or not subject or not isinstance(email, str):
            raise OAuthError("OAuth identity omitted required claims")
        name = claims.get("name")
        identity = OAuthIdentity(
            subject=subject,
            email=email,
            display_name=name if isinstance(name, str) and name else email,
        )
        refresh_token = payload.get("refresh_token")
        scope_value = payload.get("scope", "")
        granted_scopes = tuple(str(scope_value).split()) if scope_value else tuple(INITIAL_SCOPES)
        return OAuthCallbackResult(
            identity=identity,
            tokens=OAuthTokens(
                access_token=access_token,
                refresh_token=refresh_token if isinstance(refresh_token, str) else None,
                granted_scopes=granted_scopes,
                expires_in=_integer(payload.get("expires_in"), default=3600),
            ),
        )

    async def refresh(self, refresh_token: str) -> OAuthTokens:
        payload = await self._token_request(
            {
                "client_id": self.client_id,
                "client_secret": self._client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            }
        )
        access_token = payload.get("access_token")
        if not isinstance(access_token, str):
            raise OAuthError("Refresh response omitted an access token")
        scope_value = payload.get("scope", "")
        return OAuthTokens(
            access_token=access_token,
            refresh_token=None,
            granted_scopes=tuple(str(scope_value).split()) if scope_value else (),
            expires_in=_integer(payload.get("expires_in"), default=3600),
        )

    async def revoke(self, refresh_token: str) -> bool:
        try:
            async with httpx.AsyncClient(
                transport=self._transport,
                timeout=10,
            ) as client:
                response = await client.post(
                    REVOCATION_ENDPOINT,
                    data={"token": refresh_token},
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
        except httpx.HTTPError:
            return False
        return response.status_code == 200

    async def _token_request(self, form: dict[str, str]) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                transport=self._transport,
                timeout=10,
            ) as client:
                response = await client.post(
                    TOKEN_ENDPOINT,
                    data=form,
                    headers={"Accept": "application/json"},
                )
        except httpx.HTTPError as error:
            raise OAuthError("Google OAuth endpoint was unavailable") from error
        try:
            payload = response.json()
        except ValueError as error:
            raise OAuthError("Google OAuth returned an invalid response") from error
        if not isinstance(payload, dict):
            raise OAuthError("Google OAuth returned an invalid response")
        if response.is_error:
            code = payload.get("error")
            if code == "invalid_grant":
                raise ReauthorizationRequired("Google authorization must be renewed")
            raise OAuthError(f"Google OAuth failed with status {response.status_code}")
        return payload


def _integer(value: object, *, default: int) -> int:
    return value if isinstance(value, int) and value > 0 else default
