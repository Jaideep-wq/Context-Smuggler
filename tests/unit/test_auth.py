import asyncio
import base64
import hashlib
from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from google.auth import exceptions as google_auth_exceptions

from context_smuggler.auth.crypto import TokenCipher, TokenDecryptionError
from context_smuggler.auth.models import OAuthError, ReauthorizationRequired
from context_smuggler.auth.oauth import (
    AUTHORIZATION_ENDPOINT,
    CALENDAR_READ_SCOPE,
    CONTEXT_SCOPES,
    ID_TOKEN_CLOCK_SKEW_SECONDS,
    GoogleIdTokenVerifier,
    GoogleOAuthClient,
)

ENCODED_KEY = "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="


class FakeVerifier:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []

    async def verify(
        self,
        token: str,
        *,
        audience: str,
        nonce: str,
    ) -> Mapping[str, Any]:
        self.calls.append((token, audience, nonce))
        return {
            "sub": "google-subject",
            "email": "synthetic@example.test",
            "name": "Synthetic Owner",
            "nonce": nonce,
        }


def test_refresh_tokens_are_encrypted_and_bound_to_owner_and_connection() -> None:
    cipher = TokenCipher(ENCODED_KEY, key_version=3)

    encrypted = cipher.encrypt(
        "refresh-secret",
        user_id="user-one",
        connection_id="google-one",
    )

    assert encrypted.ciphertext != "refresh-secret"
    assert encrypted.key_version == 3
    assert (
        cipher.decrypt(
            encrypted,
            user_id="user-one",
            connection_id="google-one",
        )
        == "refresh-secret"
    )
    with pytest.raises(TokenDecryptionError):
        cipher.decrypt(
            encrypted,
            user_id="user-two",
            connection_id="google-one",
        )


def test_oauth_authorization_request_uses_offline_incremental_pkce_and_nonce() -> None:
    client = GoogleOAuthClient(
        client_id="client-id",
        client_secret="client-secret",
        verifier=FakeVerifier(),
    )

    request = client.begin(redirect_uri="http://127.0.0.1:8000/auth/google/callback")
    parsed = urlparse(request.url)
    query = parse_qs(parsed.query)
    expected_challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(request.code_verifier.encode()).digest())
        .rstrip(b"=")
        .decode()
    )

    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == AUTHORIZATION_ENDPOINT
    assert query["access_type"] == ["offline"]
    assert query["include_granted_scopes"] == ["true"]
    assert query["code_challenge_method"] == ["S256"]
    assert query["code_challenge"] == [expected_challenge]
    assert query["state"] == [request.state]
    assert query["nonce"] == [request.nonce]
    assert CALENDAR_READ_SCOPE in query["scope"][0].split()
    assert "openid" in query["scope"][0].split()


def test_context_permissions_are_requested_only_during_incremental_consent() -> None:
    client = GoogleOAuthClient(
        client_id="client-id",
        client_secret="client-secret",
        verifier=FakeVerifier(),
    )

    initial = parse_qs(urlparse(client.begin(redirect_uri="http://test/callback").url).query)
    context = parse_qs(
        urlparse(
            client.begin(
                redirect_uri="http://test/callback",
                additional_scopes=CONTEXT_SCOPES,
            ).url
        ).query
    )

    assert not set(CONTEXT_SCOPES).intersection(initial["scope"][0].split())
    assert set(CONTEXT_SCOPES).issubset(context["scope"][0].split())


def test_oauth_exchange_verifies_identity_and_never_persists_access_token() -> None:
    verifier = FakeVerifier()
    observed_form: dict[str, list[str]] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal observed_form
        observed_form = parse_qs(request.content.decode())
        return httpx.Response(
            200,
            json={
                "access_token": "ephemeral-access",
                "refresh_token": "long-lived-refresh",
                "id_token": "signed-id-token",
                "scope": f"openid {CALENDAR_READ_SCOPE}",
                "expires_in": 3600,
            },
        )

    client = GoogleOAuthClient(
        client_id="client-id",
        client_secret="client-secret",
        verifier=verifier,
        transport=httpx.MockTransport(handler),
    )

    result = asyncio.run(
        client.exchange(
            code="one-time-code",
            redirect_uri="http://127.0.0.1:8000/auth/google/callback",
            nonce="expected-nonce",
            code_verifier="pkce-verifier",
        )
    )

    assert observed_form["code"] == ["one-time-code"]
    assert observed_form["code_verifier"] == ["pkce-verifier"]
    assert observed_form["client_secret"] == ["client-secret"]
    assert verifier.calls == [("signed-id-token", "client-id", "expected-nonce")]
    assert result.identity.subject == "google-subject"
    assert result.tokens.refresh_token == "long-lived-refresh"
    assert result.tokens.access_token == "ephemeral-access"


def test_invalid_grant_requires_reauthorization_without_exposing_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            400,
            json={
                "error": "invalid_grant",
                "error_description": "sensitive provider detail",
            },
        )

    client = GoogleOAuthClient(
        client_id="client-id",
        client_secret="client-secret",
        verifier=FakeVerifier(),
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ReauthorizationRequired) as captured:
        asyncio.run(client.refresh("revoked-refresh-token"))

    assert "sensitive provider detail" not in str(captured.value)


def test_revocation_is_best_effort_and_does_not_raise_on_network_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    client = GoogleOAuthClient(
        client_id="client-id",
        client_secret="client-secret",
        verifier=FakeVerifier(),
        transport=httpx.MockTransport(handler),
    )

    assert asyncio.run(client.revoke("refresh-token")) is False


def test_revocation_requires_a_success_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(400, json={"error": "invalid_token"})

    client = GoogleOAuthClient(
        client_id="client-id",
        client_secret="client-secret",
        verifier=FakeVerifier(),
        transport=httpx.MockTransport(handler),
    )

    assert asyncio.run(client.revoke("refresh-token")) is False


def test_google_id_token_verifier_allows_bounded_clock_skew(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: dict[str, object] = {}

    def verify_token(
        token: str,
        request: object,
        audience: str,
        clock_skew_in_seconds: int,
    ) -> dict[str, str]:
        observed.update(
            token=token,
            request=request,
            audience=audience,
            clock_skew=clock_skew_in_seconds,
        )
        return {"sub": "subject", "nonce": "expected-nonce"}

    monkeypatch.setattr(
        "context_smuggler.auth.oauth.id_token.verify_oauth2_token",
        verify_token,
    )

    claims = asyncio.run(
        GoogleIdTokenVerifier().verify(
            "signed-token",
            audience="client-id",
            nonce="expected-nonce",
        )
    )

    assert claims["sub"] == "subject"
    assert observed["audience"] == "client-id"
    assert observed["clock_skew"] == ID_TOKEN_CLOCK_SKEW_SECONDS


def test_google_id_token_verifier_sanitizes_validation_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reject_token(*args: object, **kwargs: object) -> dict[str, str]:
        del args, kwargs
        raise google_auth_exceptions.InvalidValue(  # type: ignore[no-untyped-call]
            "sensitive token timing detail"
        )

    monkeypatch.setattr(
        "context_smuggler.auth.oauth.id_token.verify_oauth2_token",
        reject_token,
    )

    with pytest.raises(OAuthError) as captured:
        asyncio.run(
            GoogleIdTokenVerifier().verify(
                "signed-token",
                audience="client-id",
                nonce="expected-nonce",
            )
        )

    assert str(captured.value) == "OAuth ID token validation failed"
    assert "sensitive token timing detail" not in str(captured.value)
