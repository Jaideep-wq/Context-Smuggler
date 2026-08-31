"""Provider-neutral identity and OAuth connection records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class ConnectionStatus(StrEnum):
    ACTIVE = "active"
    REAUTH_REQUIRED = "reauth_required"
    DISCONNECTED = "disconnected"


@dataclass(frozen=True, slots=True)
class OAuthIdentity:
    subject: str
    email: str
    display_name: str


@dataclass(frozen=True, slots=True)
class OAuthTokens:
    access_token: str
    refresh_token: str | None
    granted_scopes: tuple[str, ...]
    expires_in: int


@dataclass(frozen=True, slots=True)
class User:
    user_id: str
    google_subject: str
    email: str
    display_name: str
    created_at: datetime
    last_login_at: datetime


@dataclass(frozen=True, slots=True)
class OAuthConnection:
    connection_id: str
    user_id: str
    status: ConnectionStatus
    granted_scopes: tuple[str, ...]
    refresh_token_ciphertext: str | None
    refresh_token_nonce: str | None
    encryption_key_version: int
    granted_at: datetime
    last_error_code: str | None = None


@dataclass(frozen=True, slots=True)
class ExternalOAuthConnection:
    connection_id: str
    user_id: str
    provider: str
    workspace_id: str
    workspace_name: str
    status: ConnectionStatus
    granted_scopes: tuple[str, ...]
    access_token_ciphertext: str | None
    access_token_nonce: str | None
    encryption_key_version: int
    connected_at: datetime
    last_error_code: str | None = None


@dataclass(frozen=True, slots=True)
class AuthorizationRequest:
    url: str
    state: str
    nonce: str
    code_verifier: str


@dataclass(frozen=True, slots=True)
class OAuthCallbackResult:
    identity: OAuthIdentity
    tokens: OAuthTokens


class OAuthError(RuntimeError):
    """A safe OAuth failure that contains no provider token or response body."""


class ReauthorizationRequired(OAuthError):
    """The stored grant can no longer produce an access token."""
