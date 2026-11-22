"""Authenticated Google Workspace live runtime."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Protocol

from context_smuggler.adapters.calendar_google import (
    CalendarAuthorizationError,
    CalendarProviderError,
)
from context_smuggler.agent.synthesis import ModelSynthesisError, Synthesizer
from context_smuggler.auth.crypto import EncryptedToken, TokenCipher, TokenDecryptionError
from context_smuggler.auth.models import (
    AuthorizationRequest,
    ConnectionStatus,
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
from context_smuggler.config import Settings
from context_smuggler.domain.connectors import (
    ConnectorRegistry,
    EvidenceConnector,
    SourceProvider,
    SourceUnavailable,
    UnavailableEvidenceConnector,
)
from context_smuggler.domain.eligibility import EligibilityDecision, classify_event
from context_smuggler.domain.models import CalendarEvent, EvidenceRecord, EvidenceSource
from context_smuggler.domain.ports import CalendarGateway
from context_smuggler.domain.records import BriefingRecord, ContextOutcome, PublicationStatus
from context_smuggler.mock_workspace.repository import InMemoryRepository
from context_smuggler.services.live_briefing import (
    CalendarOnlySynthesizer,
    build_calendar_retrieval,
    build_connected_retrieval,
)
from context_smuggler.services.retrieval import Retriever
from context_smuggler.services.validation import (
    BriefingValidationError,
    validate_briefing_with_safe_summary,
)

LOGGER = logging.getLogger(__name__)
ACCESS_TOKEN_EXPIRY_SKEW = timedelta(seconds=60)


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


CalendarFactory = Callable[[Callable[[], Awaitable[str]]], CalendarGateway]
EvidenceFactory = Callable[[Callable[[], Awaitable[str]]], EvidenceConnector]


class SavedBriefings(Protocol):
    async def current_briefing(
        self, owner_id: str, event_instance_key: str
    ) -> BriefingRecord | None: ...

    async def save_briefing(self, record: BriefingRecord) -> bool: ...


class LiveSourceUnavailable(RuntimeError):
    """A connected live source failed transiently without requiring reauthorization."""


@dataclass(frozen=True, slots=True)
class ReconciliationResult:
    scanned: int
    reconnect_required: int
    unavailable: int


@dataclass(frozen=True, slots=True)
class LiveEventView:
    event_ref: str
    owner_id: str
    event: CalendarEvent
    eligibility: EligibilityDecision
    history: tuple[CalendarEvent, ...] = ()
    briefing: BriefingRecord | None = None
    context_outcome: ContextOutcome | None = None
    briefing_is_stale: bool = False
    refresh_missing_sources: tuple[EvidenceSource, ...] = ()
    preparation_pending: bool = False
    preparation_failed: bool = False


@dataclass(frozen=True, slots=True)
class CachedAccessToken:
    """An owner-bound Google access token kept only in process memory."""

    value: str
    expires_at: datetime


class LiveRuntime:
    def __init__(
        self,
        settings: Settings,
        *,
        oauth: OAuthGateway,
        calendar_factory: CalendarFactory,
        gmail_factory: EvidenceFactory | None = None,
        drive_factory: EvidenceFactory | None = None,
        repository: InMemoryIdentityRepository | None = None,
        cipher: TokenCipher | None = None,
        synthesizer: Synthesizer | None = None,
        briefing_repository: InMemoryRepository | None = None,
        saved_briefings: SavedBriefings | None = None,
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
        self.repository = repository or InMemoryIdentityRepository()
        self.synthesizer = synthesizer or CalendarOnlySynthesizer()
        self.briefing_repository = briefing_repository or InMemoryRepository()
        self._saved_briefings = saved_briefings
        self._reconciliation_lock = asyncio.Lock()
        self._preparing: dict[tuple[str, str], asyncio.Task[None]] = {}
        self._preparation_failures: set[tuple[str, str]] = set()
        self.cipher = cipher or TokenCipher(
            settings.token_encryption_key.get_secret_value(),
            key_version=settings.token_encryption_key_version,
        )
        self._now = now or (lambda: datetime.now(UTC))
        self._events_by_owner: dict[str, dict[str, LiveEventView]] = {}
        self._access_tokens_by_owner: dict[str, CachedAccessToken] = {}
        self._access_token_locks: dict[str, asyncio.Lock] = {}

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
        self._cache_access_token(user_id, result.tokens, now=now)
        return user

    async def disconnect(self, user_id: str) -> None:
        connection = self.repository.connection(user_id)
        self.repository.disconnect(user_id)
        self._events_by_owner.pop(user_id, None)
        await self.stop_preparation(user_id)
        if connection is not None and connection.status is not ConnectionStatus.DISCONNECTED:
            try:
                refresh_token = self._decrypt_connection(connection)
            except OAuthError:
                refresh_token = None
            if refresh_token is not None:
                await self.oauth.revoke(refresh_token)
        self._access_tokens_by_owner.pop(user_id, None)
        self._access_token_locks.pop(user_id, None)

    async def stop_preparation(self, user_id: str | None = None) -> None:
        tasks = {key: task for key, task in self._preparing.items() if user_id in (None, key[0])}
        for key, task in tasks.items():
            del self._preparing[key]
            task.cancel()
        await asyncio.gather(*tasks.values(), return_exceptions=True)
        self._preparation_failures = {
            key for key in self._preparation_failures if user_id is not None and key[0] != user_id
        }

    async def reconcile_calendars(self) -> ReconciliationResult | None:
        """Run one discovery tick for active connections on this instance."""
        if self._reconciliation_lock.locked():
            return None
        async with self._reconciliation_lock:
            scanned = reconnect_required = unavailable = 0
            for user_id in self.repository.active_user_ids():
                if self.connection_status(user_id) is not ConnectionStatus.ACTIVE:
                    continue
                try:
                    await self.discover_events(user_id)
                except ReauthorizationRequired:
                    reconnect_required += 1
                except LiveSourceUnavailable:
                    unavailable += 1
                else:
                    scanned += 1
            return ReconciliationResult(scanned, reconnect_required, unavailable)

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
        if self.connection_status(user_id) is not ConnectionStatus.ACTIVE:
            return ()
        previous_by_instance = {
            candidate.event.instance_key: candidate
            for candidate in self._events_by_owner.get(user_id, {}).values()
        }
        owner_events: dict[str, LiveEventView] = {}
        for event in events:
            event_ref = self._event_ref(user_id, event.instance_key)
            previous = previous_by_instance.get(event.instance_key)
            if previous is not None and _same_event_revision(previous.event, event):
                owner_events[event_ref] = LiveEventView(
                    event_ref=event_ref,
                    owner_id=user_id,
                    event=event,
                    eligibility=previous.eligibility,
                    history=previous.history,
                    briefing=previous.briefing,
                    context_outcome=previous.context_outcome,
                    briefing_is_stale=previous.briefing_is_stale,
                    refresh_missing_sources=previous.refresh_missing_sources,
                )
            else:
                owner_events[event_ref] = LiveEventView(
                    event_ref=event_ref,
                    owner_id=user_id,
                    event=event,
                    eligibility=classify_event(event),
                )
        self._events_by_owner[user_id] = owner_events
        if self._saved_briefings is not None:
            for view in owner_events.values():
                if view.briefing is None:
                    self._queue_preparation(view)
        return tuple(sorted(owner_events.values(), key=lambda candidate: candidate.event.start_at))

    def _queue_preparation(self, view: LiveEventView, *, force: bool = False) -> None:
        key = (view.owner_id, view.event_ref)
        if (
            key in self._preparing
            or self.connection_status(view.owner_id) is not ConnectionStatus.ACTIVE
            or not view.eligibility.eligible
            or view.event.start_at <= self._now()
        ):
            return
        self._preparation_failures.discard(key)
        task = asyncio.create_task(self._prepare_in_background(view, force=force))
        self._preparing[key] = task
        task.add_done_callback(lambda completed: self._preparation_finished(view, completed))

    def _preparation_finished(self, view: LiveEventView, task: asyncio.Task[None]) -> None:
        key = (view.owner_id, view.event_ref)
        if self._preparing.get(key) is not task:
            return
        del self._preparing[key]
        if task.cancelled():
            return
        current = self._events_by_owner.get(view.owner_id, {}).get(view.event_ref)
        if (
            current is not None
            and (current.briefing is None or current.briefing_is_stale)
            and not _same_event_revision(current.event, view.event)
        ):
            self._queue_preparation(current)

    async def _prepare_in_background(self, view: LiveEventView, *, force: bool) -> None:
        assert self._saved_briefings is not None
        user_id, event_ref = view.owner_id, view.event_ref
        try:
            saved = await self._saved_briefings.current_briefing(user_id, view.event.instance_key)
            current = self._events_by_owner.get(user_id, {}).get(event_ref)
            if current is None or not current.eligibility.eligible:
                return
            if saved is not None and current.briefing is None:
                evidence = build_calendar_retrieval(current.event, ()).result.evidence
                stale = not _briefing_event_evidence_matches(saved, evidence)
                current = replace(
                    current,
                    briefing=saved,
                    context_outcome=saved.context_outcome,
                    briefing_is_stale=stale,
                )
                self._events_by_owner[user_id][event_ref] = current
                if not stale and not force:
                    return
            await self._prepare_event(current)
        except Exception as error:
            self._preparation_failures.add((user_id, event_ref))
            LOGGER.warning("briefing_preparation_failed reason=%s", type(error).__name__)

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
        if self._saved_briefings is not None:
            key = (user_id, event_ref)
            return replace(
                view,
                preparation_pending=key in self._preparing,
                preparation_failed=key in self._preparation_failures,
            )
        if view.briefing is not None:
            return view
        return await self._prepare_event(view)

    async def _prepare_event(self, view: LiveEventView) -> LiveEventView:
        user_id, event_ref = view.owner_id, view.event_ref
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
        briefing_is_stale = False
        refresh_missing_sources: tuple[EvidenceSource, ...] = ()
        if eligibility.eligible and (self._saved_briefings is None or event.start_at > self._now()):
            (
                briefing,
                context_outcome,
                briefing_is_stale,
                refresh_missing_sources,
            ) = await self._generate_briefing(
                user_id,
                event,
                history,
                view=view,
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
            briefing_is_stale=briefing_is_stale,
            refresh_missing_sources=refresh_missing_sources,
        )
        owner_events = self._events_by_owner.get(user_id, {})
        latest_view = owner_events.get(event_ref)
        if self._saved_briefings is not None and (
            latest_view is None or not _same_event_revision(latest_view.event, view.event)
        ):
            return refreshed
        owner_events.pop(event_ref, None)
        owner_events[refreshed_ref] = refreshed
        return refreshed

    async def refresh_event(self, user_id: str, event_ref: str) -> LiveEventView | None:
        current = self._events_by_owner.get(user_id, {}).get(event_ref)
        if current is None:
            return None
        if self._saved_briefings is not None:
            self._queue_preparation(current, force=True)
            return current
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
        *,
        view: LiveEventView,
    ) -> tuple[
        BriefingRecord,
        ContextOutcome,
        bool,
        tuple[EvidenceSource, ...],
    ]:
        external = await Retriever(self._context_registry(user_id)).retrieve(event)
        retrieval = build_connected_retrieval(event, history, external)
        owner_event_key = f"{user_id}|{event.instance_key}"
        storage = self._saved_briefings
        current = (
            await storage.current_briefing(user_id, event.instance_key)
            if storage is not None
            else self.briefing_repository.current_briefing(owner_event_key)
        )
        if (
            current is not None
            and current.source_fingerprint == retrieval.result.fingerprint
            and not current.model_fallback
        ):
            return current, retrieval.outcome, False, ()
        if (
            current is not None
            and not current.missing_sources
            and retrieval.result.missing_sources
            and _briefing_event_evidence_matches(current, retrieval.result.evidence)
        ):
            return current, ContextOutcome.PARTIAL, True, retrieval.result.missing_sources
        version = 1 if current is None else current.version + 1
        job_seed = f"{owner_event_key}|{retrieval.result.fingerprint}|{version}"
        job_id = "live_job_" + hashlib.sha256(job_seed.encode()).hexdigest()[:16]
        model_fallback = False
        try:
            output = await asyncio.wait_for(
                self.synthesizer.synthesize(
                    event=event,
                    retrieval=retrieval.result,
                    job_id=job_id,
                ),
                timeout=self.settings.model_timeout_seconds,
            )
            validated = validate_briefing_with_safe_summary(
                output,
                retrieval.result.evidence,
                missing_sources=retrieval.result.missing_sources,
                deterministic_uncertainties=retrieval.deterministic_uncertainties,
                searched_sources=retrieval.result.searched_sources,
            )
        except (ModelSynthesisError, BriefingValidationError, TimeoutError) as error:
            model_fallback = True
            LOGGER.warning("model_synthesis_fallback reason=%s", type(error).__name__)
            if (
                current is not None
                and current.source_fingerprint == retrieval.result.fingerprint
                and current.model_fallback
            ):
                return current, retrieval.outcome, False, ()
            output = await CalendarOnlySynthesizer().synthesize(
                event=event,
                retrieval=retrieval.result,
                job_id=job_id,
            )
            validated = validate_briefing_with_safe_summary(
                output,
                retrieval.result.evidence,
                missing_sources=retrieval.result.missing_sources,
                deterministic_uncertainties=(
                    *retrieval.deterministic_uncertainties,
                    "Gemini synthesis was unavailable, so this version uses a safe "
                    "Calendar-grounded fallback.",
                ),
                searched_sources=retrieval.result.searched_sources,
            )
        briefing_id = "live_brief_" + hashlib.sha256(job_seed.encode()).hexdigest()[:16]
        record = BriefingRecord(
            briefing_id=briefing_id,
            owner_id=user_id,
            event_instance_key=event.instance_key if storage is not None else owner_event_key,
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
            model_fallback=model_fallback,
            context_outcome=retrieval.outcome,
        )
        if storage is None:
            self.briefing_repository.save_briefing(record)
        else:
            latest = await self._calendar(user_id).get_event(event.event_id)
            discovered = self._events_by_owner.get(user_id, {}).get(view.event_ref)
            if (
                discovered is None
                or not _same_event_revision(discovered.event, view.event)
                or not _same_event_revision(event, latest)
                or latest.start_at <= self._now()
            ):
                raise LiveSourceUnavailable("Event changed during preparation")
            if not await storage.save_briefing(record):
                winner = await storage.current_briefing(user_id, event.instance_key)
                if winner is None or winner.source_fingerprint != record.source_fingerprint:
                    raise LiveSourceUnavailable("A newer briefing version was saved")
                record = winner
        return record, retrieval.outcome, False, ()

    def connection_status(self, user_id: str) -> ConnectionStatus | None:
        connection = self.repository.connection(user_id)
        return connection.status if connection is not None else None

    def context_source_status(self, user_id: str) -> dict[str, bool]:
        connection = self.repository.connection(user_id)
        scopes = set(connection.granted_scopes) if connection is not None else set()
        return {
            EvidenceSource.GMAIL.value: GMAIL_READ_SCOPE in scopes,
            EvidenceSource.DRIVE.value: DRIVE_READ_SCOPE in scopes,
        }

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
        connectors: tuple[EvidenceConnector, ...] = (gmail, drive)
        LOGGER.info(
            "google_workspace_connectors gmail=%s drive=%s",
            type(gmail).__name__,
            type(drive).__name__,
        )
        return ConnectorRegistry(connectors)

    def _access_token(self, user_id: str) -> Callable[[], Awaitable[str]]:
        connection = self.repository.connection(user_id)
        if connection is None or connection.status is not ConnectionStatus.ACTIVE:
            raise ReauthorizationRequired("Google Calendar is not connected")
        refresh_token = self._decrypt_connection(connection)

        async def access_token() -> str:
            cached = self._valid_cached_access_token(user_id)
            if cached is not None:
                return cached
            lock = self._access_token_locks.setdefault(user_id, asyncio.Lock())
            async with lock:
                cached = self._valid_cached_access_token(user_id)
                if cached is not None:
                    return cached
                try:
                    refreshed = await self.oauth.refresh(refresh_token)
                except ReauthorizationRequired:
                    self._access_tokens_by_owner.pop(user_id, None)
                    self.repository.mark_reauthorization_required(user_id, "invalid_grant")
                    raise
                self._cache_access_token(user_id, refreshed)
                return refreshed.access_token

        return access_token

    def _valid_cached_access_token(self, user_id: str) -> str | None:
        cached = self._access_tokens_by_owner.get(user_id)
        if cached is None:
            return None
        if cached.expires_at <= self._now():
            self._access_tokens_by_owner.pop(user_id, None)
            return None
        return cached.value

    def _cache_access_token(
        self,
        user_id: str,
        tokens: OAuthTokens,
        *,
        now: datetime | None = None,
    ) -> None:
        lifetime = timedelta(seconds=max(tokens.expires_in, 0)) - ACCESS_TOKEN_EXPIRY_SKEW
        if lifetime <= timedelta(0):
            self._access_tokens_by_owner.pop(user_id, None)
            return
        issued_at = now or self._now()
        self._access_tokens_by_owner[user_id] = CachedAccessToken(
            value=tokens.access_token,
            expires_at=issued_at + lifetime,
        )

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

    @staticmethod
    def _event_ref(user_id: str, instance_key: str) -> str:
        value = f"{user_id}|{instance_key}"
        return "event_" + hashlib.sha256(value.encode()).hexdigest()[:24]


def _briefing_event_evidence_matches(
    briefing: BriefingRecord,
    latest_evidence: tuple[EvidenceRecord, ...],
) -> bool:
    previous = next(
        (item for item in briefing.evidence if item.metadata.get("kind") == "current_event"),
        None,
    )
    latest = next(
        (item for item in latest_evidence if item.metadata.get("kind") == "current_event"),
        None,
    )
    if previous is None or latest is None:
        return False
    return (
        previous.title,
        previous.excerpt,
        previous.revision,
    ) == (
        latest.title,
        latest.excerpt,
        latest.revision,
    )


def _same_event_revision(previous: CalendarEvent, latest: CalendarEvent) -> bool:
    """Keep prepared views only while Calendar reports the same event revision."""

    if previous.etag is not None and latest.etag is not None:
        return previous.etag == latest.etag
    return previous == latest
