"""Authenticated Google Workspace and collaboration-source live runtime."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from context_smuggler.adapters.calendar_google import (
    CalendarAuthorizationError,
    CalendarProviderError,
)
from context_smuggler.agent.synthesis import Synthesizer
from context_smuggler.auth.crypto import EncryptedToken, TokenCipher, TokenDecryptionError
from context_smuggler.auth.models import (
    AuthorizationRequest,
    ConnectionStatus,
    ExternalOAuthConnection,
    OAuthCallbackResult,
    OAuthConnection,
    OAuthError,
    OAuthTokens,
    ReauthorizationRequired,
    User,
)
from context_smuggler.auth.oauth import (
    CALENDAR_READ_SCOPE,
    CONTEXT_SCOPES,
    DRIVE_READ_SCOPE,
    GMAIL_READ_SCOPE,
    INITIAL_SCOPES,
)
from context_smuggler.auth.repository import InMemoryIdentityRepository
from context_smuggler.auth.slack_oauth import SlackAuthorizationRequest, SlackOAuthGrant
from context_smuggler.config import Settings
from context_smuggler.domain.connectors import (
    ConnectorRegistry,
    EvidenceConnector,
    SourceProvider,
    SourceUnavailable,
    UnavailableEvidenceConnector,
)
from context_smuggler.domain.eligibility import EligibilityDecision, classify_event
from context_smuggler.domain.models import CalendarEvent, EvidenceSource
from context_smuggler.domain.ports import CalendarGateway
from context_smuggler.domain.records import BriefingRecord, PublicationStatus
from context_smuggler.mock_workspace.repository import InMemoryRepository
from context_smuggler.services.live_briefing import (
    CalendarOnlySynthesizer,
    ContextOutcome,
    build_connected_retrieval,
)
from context_smuggler.services.retrieval import Retriever
from context_smuggler.services.validation import validate_briefing_with_safe_summary

LOGGER = logging.getLogger(__name__)


class OAuthGateway(Protocol):
    def begin(
        self,
        *,
        redirect_uri: str,
        additional_scopes: tuple[str, ...] = (),
    ) -> AuthorizationRequest:
        """Create one authorization request."""

    async def exchange(
        self,
        *,
        code: str,
        redirect_uri: str,
        nonce: str,
        code_verifier: str,
    ) -> OAuthCallbackResult:
        """Exchange one authorization code."""

    async def refresh(self, refresh_token: str) -> OAuthTokens:
        """Exchange a refresh token for an ephemeral access token."""

    async def revoke(self, refresh_token: str) -> bool:
        """Best-effort revoke a Google grant."""


class SlackOAuthGateway(Protocol):
    def begin(self, *, redirect_uri: str) -> SlackAuthorizationRequest:
        """Create one owner-bound Slack authorization request."""

    async def exchange(self, *, code: str, redirect_uri: str) -> SlackOAuthGrant:
        """Exchange one Slack authorization code for a user token."""

    async def revoke(self, access_token: str) -> bool:
        """Best-effort revoke a Slack grant."""


CalendarFactory = Callable[[Callable[[], Awaitable[str]]], CalendarGateway]
EvidenceFactory = Callable[[Callable[[], Awaitable[str]]], EvidenceConnector]


class LiveSourceUnavailable(RuntimeError):
    """A connected live source failed transiently without requiring reauthorization."""


@dataclass(frozen=True, slots=True)
class LiveEventView:
    event_ref: str
    owner_id: str
    event: CalendarEvent
    eligibility: EligibilityDecision
    history: tuple[CalendarEvent, ...] = ()
    briefing: BriefingRecord | None = None
    context_outcome: ContextOutcome | None = None


class LiveRuntime:
    def __init__(
        self,
        settings: Settings,
        *,
        oauth: OAuthGateway,
        calendar_factory: CalendarFactory,
        gmail_factory: EvidenceFactory | None = None,
        drive_factory: EvidenceFactory | None = None,
        slack_oauth: SlackOAuthGateway | None = None,
        slack_factory: EvidenceFactory | None = None,
        repository: InMemoryIdentityRepository | None = None,
        cipher: TokenCipher | None = None,
        synthesizer: Synthesizer | None = None,
        briefing_repository: InMemoryRepository | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if settings.mock_mode:
            raise ValueError("LiveRuntime requires MOCK_MODE=false")
        if settings.token_encryption_key is None:
            raise ValueError("LiveRuntime requires TOKEN_ENCRYPTION_KEY")
        self.settings = settings
        self.oauth = oauth
        self.calendar_factory = calendar_factory
        self.gmail_factory = gmail_factory
        self.drive_factory = drive_factory
        self.slack_oauth = slack_oauth
        self.slack_factory = slack_factory
        self.repository = repository or InMemoryIdentityRepository()
        self.synthesizer = synthesizer or CalendarOnlySynthesizer()
        self.briefing_repository = briefing_repository or InMemoryRepository()
        self.cipher = cipher or TokenCipher(
            settings.token_encryption_key.get_secret_value(),
            key_version=settings.token_encryption_key_version,
        )
        self._now = now or (lambda: datetime.now(UTC))
        self._events_by_owner: dict[str, dict[str, LiveEventView]] = {}

    def begin_oauth(self, *, context_source: EvidenceSource | None = None) -> AuthorizationRequest:
        del context_source
        return self.oauth.begin(
            redirect_uri=self.settings.oauth_redirect_uri,
            additional_scopes=CONTEXT_SCOPES,
        )

    async def complete_oauth(
        self,
        *,
        code: str,
        nonce: str,
        code_verifier: str,
        callback_scopes: tuple[str, ...] = (),
    ) -> User:
        result = await self.oauth.exchange(
            code=code,
            redirect_uri=self.settings.oauth_redirect_uri,
            nonce=nonce,
            code_verifier=code_verifier,
        )
        now = self._now()
        user_id = "user_" + hashlib.sha256(result.identity.subject.encode()).hexdigest()[:24]
        connection_id = "google_" + hashlib.sha256(user_id.encode()).hexdigest()[:20]
        refresh_token = result.tokens.refresh_token
        existing_user = self.repository.user_for_subject(result.identity.subject)
        existing = (
            self.repository.connection(existing_user.user_id) if existing_user is not None else None
        )
        allowed_scopes = set((*INITIAL_SCOPES, *CONTEXT_SCOPES))
        verified_callback_scopes = tuple(
            scope for scope in callback_scopes if scope in allowed_scopes
        )
        granted_scopes = tuple(
            dict.fromkeys(
                (
                    *result.tokens.granted_scopes,
                    *verified_callback_scopes,
                )
            )
        )
        required_scopes = {
            CALENDAR_READ_SCOPE: "Calendar",
            GMAIL_READ_SCOPE: "Gmail",
            DRIVE_READ_SCOPE: "Drive",
        }
        missing_permissions = [
            name for scope, name in required_scopes.items() if scope not in granted_scopes
        ]
        if missing_permissions:
            if existing_user is not None:
                self.repository.mark_reauthorization_required(
                    existing_user.user_id,
                    "missing_workspace_scopes",
                )
            raise OAuthError(
                "Google did not grant required read access for " + ", ".join(missing_permissions)
            )
        LOGGER.info("google_workspace_scopes calendar=true gmail=true drive=true")
        if refresh_token is None and existing is not None:
            refresh_token = self._decrypt_connection(existing)
        if refresh_token is None:
            raise OAuthError("Google did not return offline access; reconnect with consent")
        user = self.repository.upsert_user(
            User(
                user_id=user_id,
                google_subject=result.identity.subject,
                email=result.identity.email,
                display_name=result.identity.display_name,
                created_at=now,
                last_login_at=now,
            )
        )
        encrypted = self.cipher.encrypt(
            refresh_token,
            user_id=user_id,
            connection_id=connection_id,
        )
        self.repository.save_connection(
            OAuthConnection(
                connection_id=connection_id,
                user_id=user_id,
                status=ConnectionStatus.ACTIVE,
                granted_scopes=granted_scopes,
                refresh_token_ciphertext=encrypted.ciphertext,
                refresh_token_nonce=encrypted.nonce,
                encryption_key_version=encrypted.key_version,
                granted_at=now,
            )
        )
        return user

    async def disconnect(self, user_id: str) -> None:
        await self.disconnect_slack(user_id)
        connection = self.repository.connection(user_id)
        if connection is not None and connection.status is not ConnectionStatus.DISCONNECTED:
            try:
                refresh_token = self._decrypt_connection(connection)
            except OAuthError:
                refresh_token = None
            if refresh_token is not None:
                await self.oauth.revoke(refresh_token)
        self.repository.disconnect(user_id)
        self._events_by_owner.pop(user_id, None)

    def begin_slack_oauth(self, user_id: str) -> SlackAuthorizationRequest:
        if self.repository.user(user_id) is None:
            raise OAuthError("Sign in with Google before connecting Slack")
        if self.slack_oauth is None:
            raise OAuthError("Slack is not configured")
        return self.slack_oauth.begin(redirect_uri=self.settings.slack_redirect_uri)

    async def complete_slack_oauth(self, user_id: str, *, code: str) -> None:
        if self.repository.user(user_id) is None:
            raise OAuthError("Sign in with Google before connecting Slack")
        if self.slack_oauth is None:
            raise OAuthError("Slack is not configured")
        grant = await self.slack_oauth.exchange(
            code=code,
            redirect_uri=self.settings.slack_redirect_uri,
        )
        existing = self.repository.external_connection(user_id, SourceProvider.SLACK.value)
        if existing is not None and existing.status is ConnectionStatus.ACTIVE:
            try:
                previous_token = self._decrypt_external_connection(existing)
            except OAuthError:
                previous_token = None
            if previous_token is not None and previous_token != grant.access_token:
                await self.slack_oauth.revoke(previous_token)
        connection_id = (
            "slack_" + hashlib.sha256(f"{user_id}|{grant.workspace_id}".encode()).hexdigest()[:20]
        )
        encrypted = self.cipher.encrypt(
            grant.access_token,
            user_id=user_id,
            connection_id=connection_id,
        )
        self.repository.save_external_connection(
            ExternalOAuthConnection(
                connection_id=connection_id,
                user_id=user_id,
                provider=SourceProvider.SLACK.value,
                workspace_id=grant.workspace_id,
                workspace_name=grant.workspace_name,
                status=ConnectionStatus.ACTIVE,
                granted_scopes=grant.granted_scopes,
                access_token_ciphertext=encrypted.ciphertext,
                access_token_nonce=encrypted.nonce,
                encryption_key_version=encrypted.key_version,
                connected_at=self._now(),
            )
        )

    async def disconnect_slack(self, user_id: str) -> None:
        connection = self.repository.external_connection(user_id, SourceProvider.SLACK.value)
        if connection is None or connection.status is ConnectionStatus.DISCONNECTED:
            return
        access_token: str | None = None
        try:
            access_token = self._decrypt_external_connection(connection)
        except OAuthError:
            pass
        if access_token is not None and self.slack_oauth is not None:
            await self.slack_oauth.revoke(access_token)
        self.repository.disconnect_external(user_id, SourceProvider.SLACK.value)

    async def discover_events(self, user_id: str) -> tuple[LiveEventView, ...]:
        calendar = self._calendar(user_id)
        now = self._now()
        try:
            events = await calendar.list_events(
                starts_after=now,
                starts_before=now + timedelta(hours=self.settings.calendar_lookahead_hours),
            )
        except ReauthorizationRequired:
            raise
        except CalendarAuthorizationError as error:
            self.repository.mark_reauthorization_required(user_id, "calendar_authorization")
            raise ReauthorizationRequired("Google Calendar must be reconnected") from error
        except (CalendarProviderError, OAuthError) as error:
            raise LiveSourceUnavailable("Google Calendar is temporarily unavailable") from error
        owner_events: dict[str, LiveEventView] = {}
        for event in events:
            event_ref = self._event_ref(user_id, event.instance_key)
            owner_events[event_ref] = LiveEventView(
                event_ref=event_ref,
                owner_id=user_id,
                event=event,
                eligibility=classify_event(event),
            )
        self._events_by_owner[user_id] = owner_events
        return tuple(sorted(owner_events.values(), key=lambda candidate: candidate.event.start_at))

    async def event_view(
        self,
        user_id: str,
        event_ref: str,
        *,
        include_history: bool = True,
    ) -> LiveEventView | None:
        view = self._events_by_owner.get(user_id, {}).get(event_ref)
        if view is None or not include_history:
            return view
        calendar = self._calendar(user_id)
        try:
            event = await calendar.get_event(view.event.event_id)
            eligibility = classify_event(event)
            history = (
                tuple(await calendar.list_history(event, limit=5)) if eligibility.eligible else ()
            )
        except ReauthorizationRequired:
            raise
        except CalendarAuthorizationError as error:
            self.repository.mark_reauthorization_required(user_id, "calendar_authorization")
            raise ReauthorizationRequired("Google Calendar must be reconnected") from error
        except (CalendarProviderError, OAuthError) as error:
            raise LiveSourceUnavailable("Google Calendar is temporarily unavailable") from error
        briefing: BriefingRecord | None = None
        context_outcome: ContextOutcome | None = None
        if eligibility.eligible:
            briefing, context_outcome = await self._generate_briefing(
                user_id,
                event,
                history,
            )
        refreshed_ref = self._event_ref(user_id, event.instance_key)
        refreshed = LiveEventView(
            event_ref=refreshed_ref,
            owner_id=view.owner_id,
            event=event,
            eligibility=eligibility,
            history=history,
            briefing=briefing,
            context_outcome=context_outcome,
        )
        owner_events = self._events_by_owner[user_id]
        owner_events.pop(event_ref, None)
        owner_events[refreshed_ref] = refreshed
        return refreshed

    async def refresh_event(self, user_id: str, event_ref: str) -> LiveEventView | None:
        current = self._events_by_owner.get(user_id, {}).get(event_ref)
        if current is None:
            return None
        calendar = self._calendar(user_id)
        try:
            event = await calendar.get_event(current.event.event_id)
        except ReauthorizationRequired:
            raise
        except CalendarAuthorizationError as error:
            self.repository.mark_reauthorization_required(user_id, "calendar_authorization")
            raise ReauthorizationRequired("Google Calendar must be reconnected") from error
        except (CalendarProviderError, OAuthError) as error:
            raise LiveSourceUnavailable("Google Calendar is temporarily unavailable") from error
        refreshed_ref = self._event_ref(user_id, event.instance_key)
        refreshed = LiveEventView(
            event_ref=refreshed_ref,
            owner_id=user_id,
            event=event,
            eligibility=classify_event(event),
        )
        owner_events = self._events_by_owner[user_id]
        owner_events.pop(event_ref, None)
        owner_events[refreshed_ref] = refreshed
        return refreshed

    async def _generate_briefing(
        self,
        user_id: str,
        event: CalendarEvent,
        history: tuple[CalendarEvent, ...],
    ) -> tuple[BriefingRecord, ContextOutcome]:
        external = await Retriever(self._context_registry(user_id)).retrieve(event)
        retrieval = build_connected_retrieval(event, history, external)
        owner_event_key = f"{user_id}|{event.instance_key}"
        current = self.briefing_repository.current_briefing(owner_event_key)
        if current is not None and current.source_fingerprint == retrieval.result.fingerprint:
            return current, retrieval.outcome
        version = self.briefing_repository.next_version(owner_event_key)
        job_seed = f"{owner_event_key}|{retrieval.result.fingerprint}|{version}"
        job_id = "live_job_" + hashlib.sha256(job_seed.encode()).hexdigest()[:16]
        output = await self.synthesizer.synthesize(
            event=event,
            retrieval=retrieval.result,
            job_id=job_id,
        )
        validated = validate_briefing_with_safe_summary(
            output,
            retrieval.result.evidence,
            missing_sources=retrieval.result.missing_sources,
            deterministic_uncertainties=retrieval.deterministic_uncertainties,
        )
        briefing_id = "live_brief_" + hashlib.sha256(job_seed.encode()).hexdigest()[:16]
        record = BriefingRecord(
            briefing_id=briefing_id,
            owner_id=user_id,
            event_instance_key=owner_event_key,
            event_id=event.event_id,
            version=version,
            generated_at=self._now(),
            source_fingerprint=retrieval.result.fingerprint,
            output=validated.output,
            evidence=retrieval.result.evidence,
            citations=validated.citations,
            missing_sources=retrieval.result.missing_sources,
            publication_status=PublicationStatus.NOT_ATTEMPTED,
            calendar_description=event.description,
        )
        self.briefing_repository.save_briefing(record)
        return record, retrieval.outcome

    def connection_status(self, user_id: str) -> ConnectionStatus | None:
        connection = self.repository.connection(user_id)
        return connection.status if connection is not None else None

    def context_source_status(self, user_id: str) -> dict[str, bool]:
        connection = self.repository.connection(user_id)
        scopes = set(connection.granted_scopes) if connection is not None else set()
        collaboration = self.repository.external_connection(user_id, SourceProvider.SLACK.value)
        return {
            EvidenceSource.GMAIL.value: GMAIL_READ_SCOPE in scopes,
            EvidenceSource.DRIVE.value: DRIVE_READ_SCOPE in scopes,
            EvidenceSource.COLLABORATION.value: (
                collaboration is not None
                and collaboration.status is ConnectionStatus.ACTIVE
                and self.slack_factory is not None
            ),
        }

    @property
    def slack_is_configured(self) -> bool:
        return self.slack_oauth is not None and self.slack_factory is not None

    def slack_workspace_name(self, user_id: str) -> str | None:
        connection = self.repository.external_connection(user_id, SourceProvider.SLACK.value)
        if connection is None or connection.status is not ConnectionStatus.ACTIVE:
            return None
        return connection.workspace_name

    def user(self, user_id: str) -> User | None:
        return self.repository.user(user_id)

    def _calendar(self, user_id: str) -> CalendarGateway:
        return self.calendar_factory(self._access_token(user_id))

    def _context_registry(self, user_id: str) -> ConnectorRegistry:
        connection = self.repository.connection(user_id)
        if connection is None or connection.status is not ConnectionStatus.ACTIVE:
            raise ReauthorizationRequired("Google Calendar is not connected")
        scopes = set(connection.granted_scopes)
        gmail: EvidenceConnector
        drive: EvidenceConnector
        if GMAIL_READ_SCOPE in scopes and self.gmail_factory is not None:
            gmail = self.gmail_factory(
                self._context_access_token(
                    user_id,
                    EvidenceSource.GMAIL,
                    SourceProvider.GMAIL,
                )
            )
        else:
            gmail = UnavailableEvidenceConnector(EvidenceSource.GMAIL, SourceProvider.GMAIL)
        if DRIVE_READ_SCOPE in scopes and self.drive_factory is not None:
            drive = self.drive_factory(
                self._context_access_token(
                    user_id,
                    EvidenceSource.DRIVE,
                    SourceProvider.DRIVE,
                )
            )
        else:
            drive = UnavailableEvidenceConnector(EvidenceSource.DRIVE, SourceProvider.DRIVE)
        connectors: list[EvidenceConnector] = [gmail, drive]
        LOGGER.info(
            "google_workspace_connectors gmail=%s drive=%s",
            type(gmail).__name__,
            type(drive).__name__,
        )
        slack_connection = self.repository.external_connection(user_id, SourceProvider.SLACK.value)
        if (
            slack_connection is not None
            and slack_connection.status is ConnectionStatus.ACTIVE
            and self.slack_factory is not None
        ):
            connectors.append(self.slack_factory(self._slack_access_token(user_id)))
        return ConnectorRegistry(tuple(connectors))

    def _slack_access_token(self, user_id: str) -> Callable[[], Awaitable[str]]:
        connection = self.repository.external_connection(user_id, SourceProvider.SLACK.value)
        if connection is None or connection.status is not ConnectionStatus.ACTIVE:
            raise SourceUnavailable(EvidenceSource.COLLABORATION, SourceProvider.SLACK)

        async def access_token() -> str:
            try:
                return self._decrypt_external_connection(connection)
            except OAuthError as error:
                self.repository.disconnect_external(user_id, SourceProvider.SLACK.value)
                raise SourceUnavailable(
                    EvidenceSource.COLLABORATION,
                    SourceProvider.SLACK,
                ) from error

        return access_token

    def _access_token(self, user_id: str) -> Callable[[], Awaitable[str]]:
        connection = self.repository.connection(user_id)
        if connection is None or connection.status is not ConnectionStatus.ACTIVE:
            raise ReauthorizationRequired("Google Calendar is not connected")
        refresh_token = self._decrypt_connection(connection)

        async def access_token() -> str:
            try:
                refreshed = await self.oauth.refresh(refresh_token)
            except ReauthorizationRequired:
                self.repository.mark_reauthorization_required(user_id, "invalid_grant")
                raise
            return refreshed.access_token

        return access_token

    def _context_access_token(
        self,
        user_id: str,
        source: EvidenceSource,
        provider: SourceProvider,
    ) -> Callable[[], Awaitable[str]]:
        calendar_token = self._access_token(user_id)

        async def access_token() -> str:
            try:
                return await calendar_token()
            except ReauthorizationRequired:
                raise
            except OAuthError as error:
                raise SourceUnavailable(
                    source,
                    provider,
                    reason=type(error).__name__,
                ) from error

        return access_token

    def _decrypt_connection(self, connection: OAuthConnection) -> str:
        if connection.refresh_token_ciphertext is None or connection.refresh_token_nonce is None:
            raise ReauthorizationRequired("Google Calendar is not connected")
        encrypted = EncryptedToken(
            ciphertext=connection.refresh_token_ciphertext,
            nonce=connection.refresh_token_nonce,
            key_version=connection.encryption_key_version,
        )
        try:
            return self.cipher.decrypt(
                encrypted,
                user_id=connection.user_id,
                connection_id=connection.connection_id,
            )
        except TokenDecryptionError as error:
            self.repository.mark_reauthorization_required(
                connection.user_id,
                "token_decryption",
            )
            raise ReauthorizationRequired("Google Calendar must be reconnected") from error

    def _decrypt_external_connection(self, connection: ExternalOAuthConnection) -> str:
        if connection.access_token_ciphertext is None or connection.access_token_nonce is None:
            raise OAuthError("Slack is not connected")
        encrypted = EncryptedToken(
            ciphertext=connection.access_token_ciphertext,
            nonce=connection.access_token_nonce,
            key_version=connection.encryption_key_version,
        )
        try:
            return self.cipher.decrypt(
                encrypted,
                user_id=connection.user_id,
                connection_id=connection.connection_id,
            )
        except TokenDecryptionError as error:
            raise OAuthError("Slack must be reconnected") from error

    @staticmethod
    def _event_ref(user_id: str, instance_key: str) -> str:
        value = f"{user_id}|{instance_key}"
        return "event_" + hashlib.sha256(value.encode()).hexdigest()[:24]
