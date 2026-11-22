"""In-memory Phase 3 identity repository with explicit ownership keys."""

from __future__ import annotations

from dataclasses import replace

from context_smuggler.auth.models import (
    ConnectionStatus,
    ExternalOAuthConnection,
    OAuthConnection,
    User,
)


class InMemoryIdentityRepository:
    """Keeps live test state isolated; Firestore replaces this in Milestone 5."""

    def __init__(self) -> None:
        self._users_by_id: dict[str, User] = {}
        self._user_ids_by_subject: dict[str, str] = {}
        self._connections_by_user: dict[str, OAuthConnection] = {}
        self._external_connections: dict[tuple[str, str], ExternalOAuthConnection] = {}

    def upsert_user(self, user: User) -> User:
        existing_id = self._user_ids_by_subject.get(user.google_subject)
        if existing_id is not None and existing_id != user.user_id:
            raise ValueError("Google subject is already bound to another user")
        existing = self._users_by_id.get(user.user_id)
        stored = (
            user
            if existing is None
            else replace(
                existing,
                email=user.email,
                display_name=user.display_name,
                last_login_at=user.last_login_at,
            )
        )
        self._users_by_id[stored.user_id] = stored
        self._user_ids_by_subject[stored.google_subject] = stored.user_id
        return stored

    def user(self, user_id: str) -> User | None:
        return self._users_by_id.get(user_id)

    def user_for_subject(self, subject: str) -> User | None:
        user_id = self._user_ids_by_subject.get(subject)
        return self._users_by_id.get(user_id) if user_id else None

    def save_connection(self, connection: OAuthConnection) -> None:
        if connection.user_id not in self._users_by_id:
            raise ValueError("OAuth connection owner does not exist")
        self._connections_by_user[connection.user_id] = connection

    def connection(self, user_id: str) -> OAuthConnection | None:
        return self._connections_by_user.get(user_id)

    def active_user_ids(self) -> tuple[str, ...]:
        return tuple(
            user_id
            for user_id, connection in self._connections_by_user.items()
            if connection.status is ConnectionStatus.ACTIVE
        )

    def save_external_connection(self, connection: ExternalOAuthConnection) -> None:
        if connection.user_id not in self._users_by_id:
            raise ValueError("External connection owner does not exist")
        self._external_connections[(connection.user_id, connection.provider)] = connection

    def external_connection(
        self,
        user_id: str,
        provider: str,
    ) -> ExternalOAuthConnection | None:
        return self._external_connections.get((user_id, provider))

    def disconnect_external(self, user_id: str, provider: str) -> None:
        key = (user_id, provider)
        connection = self._external_connections.get(key)
        if connection is None:
            return
        self._external_connections[key] = replace(
            connection,
            status=ConnectionStatus.DISCONNECTED,
            access_token_ciphertext=None,
            access_token_nonce=None,
            last_error_code=None,
        )

    def mark_reauthorization_required(self, user_id: str, error_code: str) -> None:
        connection = self._connections_by_user.get(user_id)
        if connection is None:
            return
        self._connections_by_user[user_id] = replace(
            connection,
            status=ConnectionStatus.REAUTH_REQUIRED,
            last_error_code=error_code,
        )

    def disconnect(self, user_id: str) -> None:
        connection = self._connections_by_user.get(user_id)
        if connection is None:
            return
        self._connections_by_user[user_id] = replace(
            connection,
            status=ConnectionStatus.DISCONNECTED,
            refresh_token_ciphertext=None,
            refresh_token_nonce=None,
            last_error_code=None,
        )

    def delete_user(self, user_id: str) -> None:
        user = self._users_by_id.pop(user_id, None)
        self._connections_by_user.pop(user_id, None)
        if user is not None:
            self._user_ids_by_subject.pop(user.google_subject, None)
        for key in tuple(self._external_connections):
            if key[0] == user_id:
                self._external_connections.pop(key, None)
