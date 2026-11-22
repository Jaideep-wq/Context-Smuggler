import asyncio
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import cast
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response

from context_smuggler.adapters.calendar_google import CalendarProviderError
from context_smuggler.agent.schemas import MeetingBriefOutput
from context_smuggler.agent.synthesis import ModelSynthesisError, Synthesizer
from context_smuggler.app import create_app
from context_smuggler.auth.models import (
    AuthorizationRequest,
    OAuthCallbackResult,
    OAuthError,
    OAuthIdentity,
    OAuthTokens,
    ReauthorizationRequired,
)
from context_smuggler.auth.oauth import (
    CALENDAR_READ_SCOPE,
    CONTEXT_SCOPES,
    DRIVE_READ_SCOPE,
    GMAIL_READ_SCOPE,
)
from context_smuggler.composition import build_providers
from context_smuggler.config import Settings
from context_smuggler.domain.connectors import (
    EvidenceConnector,
    EvidenceSearchRequest,
    SourceProvider,
    SourceUnavailable,
)
from context_smuggler.domain.models import (
    CalendarEvent,
    EventStatus,
    EvidenceRecord,
    EvidenceSource,
    ResponseStatus,
)
from context_smuggler.domain.ports import CalendarGateway
from context_smuggler.domain.records import BriefingRecord
from context_smuggler.mock_workspace.scenario import SyntheticWorkspace
from context_smuggler.services.live_briefing import CalendarOnlySynthesizer
from context_smuggler.services.live_runtime import LiveRuntime, SavedBriefings
from context_smuggler.services.retrieval import RetrievalResult

ENCODED_KEY = "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="
NOW = datetime(2026, 8, 24, 8, tzinfo=UTC)


def live_settings() -> Settings:
    return Settings.model_validate(
        {
            "APP_ENV": "test",
            "MOCK_MODE": False,
            "BASE_URL": "http://test",
            "GOOGLE_OAUTH_CLIENT_ID": "test-client",
            "GOOGLE_OAUTH_CLIENT_SECRET": "test-secret",
            "GOOGLE_OAUTH_REDIRECT_URI": "http://test/auth/google/callback",
            "SESSION_SECRET": "signed-session-secret",
            "TOKEN_ENCRYPTION_KEY": ENCODED_KEY,
        }
    )


def live_event() -> CalendarEvent:
    workspace = SyntheticWorkspace.load(
        build_providers(Settings.model_validate({"MOCK_MODE": True})).manifest_path
    )
    start = NOW + timedelta(hours=5)
    return replace(
        workspace.event,
        event_id="real-synthetic-meeting",
        start_at=start,
        end_at=start + timedelta(minutes=45),
        original_start_at=start,
        etag='"real-etag"',
    )


class FakeOAuth:
    def __init__(self) -> None:
        self.revoked = False
        self.unavailable = False
        self.omit_refresh_token = False
        self.omit_granted_scopes = False
        self.revocations: list[str] = []
        self.exchanges: list[tuple[str, str, str]] = []
        self.additional_scopes: tuple[str, ...] = ()
        self.refresh_calls = 0
        self.transient_failure_calls: set[int] = set()
        self.exchange_expires_in = 3600
        self.refresh_expires_in = 3600

    def begin(
        self,
        *,
        redirect_uri: str,
        additional_scopes: tuple[str, ...] = (),
    ) -> AuthorizationRequest:
        assert redirect_uri == "http://test/auth/google/callback"
        self.additional_scopes = additional_scopes
        return AuthorizationRequest(
            url=("https://accounts.google.test/authorize?state=state-value&nonce=nonce-value"),
            state="state-value",
            nonce="nonce-value",
            code_verifier="pkce-value",
        )

    async def exchange(
        self,
        *,
        code: str,
        redirect_uri: str,
        nonce: str,
        code_verifier: str,
    ) -> OAuthCallbackResult:
        assert redirect_uri == "http://test/auth/google/callback"
        self.exchanges.append((code, nonce, code_verifier))
        return OAuthCallbackResult(
            identity=OAuthIdentity(
                subject=f"subject-{code}",
                email=f"{code}@example.test",
                display_name=f"Synthetic {code.title()}",
            ),
            tokens=OAuthTokens(
                access_token="initial-access",
                refresh_token=None if self.omit_refresh_token else f"refresh-{code}",
                granted_scopes=(
                    ()
                    if self.omit_granted_scopes
                    else ("openid", CALENDAR_READ_SCOPE, *self.additional_scopes)
                ),
                expires_in=self.exchange_expires_in,
            ),
        )

    async def refresh(self, refresh_token: str) -> OAuthTokens:
        self.refresh_calls += 1
        if self.refresh_calls in self.transient_failure_calls:
            raise OAuthError("temporary OAuth failure")
        if self.unavailable:
            raise OAuthError("temporary OAuth failure")
        if self.revoked:
            raise ReauthorizationRequired("renew access")
        return OAuthTokens(
            access_token=f"access-for-{refresh_token}",
            refresh_token=None,
            granted_scopes=(),
            expires_in=self.refresh_expires_in,
        )

    async def revoke(self, refresh_token: str) -> bool:
        self.revocations.append(refresh_token)
        return True


class FakeCalendar(CalendarGateway):
    def __init__(
        self,
        access_token: Callable[[], Awaitable[str]],
        event: CalendarEvent,
    ) -> None:
        self.access_token = access_token
        self.event = event

    def _events(self) -> tuple[CalendarEvent, ...]:
        declined = replace(
            self.event,
            event_id="declined-event",
            title="Declined Apollo Launch Review",
            original_start_at=self.event.original_start_at + timedelta(hours=1)
            if self.event.original_start_at
            else None,
            start_at=self.event.start_at + timedelta(hours=1),
            end_at=self.event.end_at + timedelta(hours=1),
            self_response_status=ResponseStatus.DECLINED,
        )
        cancelled = replace(
            self.event,
            event_id="cancelled-event",
            title="Cancelled Apollo Launch Review",
            original_start_at=self.event.original_start_at + timedelta(hours=2)
            if self.event.original_start_at
            else None,
            start_at=self.event.start_at + timedelta(hours=2),
            end_at=self.event.end_at + timedelta(hours=2),
            status=EventStatus.CANCELLED,
        )
        solo = replace(
            self.event,
            event_id="solo-event",
            title="Submit hackathon project",
            description="Finish the Devpost submission checklist.",
            original_start_at=self.event.original_start_at + timedelta(hours=3)
            if self.event.original_start_at
            else None,
            start_at=self.event.start_at + timedelta(hours=3),
            end_at=self.event.end_at + timedelta(hours=3),
            attendees=(),
        )
        baseframe = replace(
            self.event,
            event_id="baseframe-meeting",
            title="Baseframe meeting",
            description="",
            original_start_at=None,
            start_at=self.event.start_at + timedelta(hours=4),
            end_at=self.event.end_at + timedelta(hours=4),
            attendees=(),
            attachments=(),
            recurring_event_id=None,
        )
        routine = replace(
            self.event,
            event_id="daily-personal-routine",
            title="Daily goon sesh",
            description="",
            original_start_at=self.event.start_at + timedelta(hours=5),
            start_at=self.event.start_at + timedelta(hours=5),
            end_at=self.event.end_at + timedelta(hours=5),
            attendees=(),
            attachments=(),
            recurring_event_id="daily-personal-routine-series",
        )
        return self.event, declined, cancelled, solo, baseframe, routine

    async def list_events(
        self,
        *,
        starts_after: datetime,
        starts_before: datetime,
    ) -> tuple[CalendarEvent, ...]:
        assert await self.access_token()
        assert starts_after == NOW
        assert starts_before == NOW + timedelta(hours=24)
        return self._events()

    async def get_event(self, event_id: str) -> CalendarEvent:
        assert await self.access_token()
        candidate = next(event for event in self._events() if event.event_id == event_id)
        if candidate.event_id == self.event.event_id:
            return replace(
                candidate,
                description="Fresh Calendar description",
                etag='"fresh-etag"',
            )
        return candidate

    async def list_history(
        self,
        event: CalendarEvent,
        *,
        limit: int,
    ) -> tuple[CalendarEvent, ...]:
        assert await self.access_token()
        assert limit == 5
        if event.event_id != self.event.event_id:
            return ()
        previous_start = event.start_at - timedelta(days=7)
        return (
            replace(
                event,
                event_id="previous-instance",
                title="Apollo Launch Review - previous instance",
                start_at=previous_start,
                end_at=previous_start + timedelta(minutes=45),
                original_start_at=previous_start,
            ),
        )


class StableCalendar(FakeCalendar):
    async def get_event(self, event_id: str) -> CalendarEvent:
        assert await self.access_token()
        return next(event for event in self._events() if event.event_id == event_id)


class SingleEventCalendar(StableCalendar):
    def _events(self) -> tuple[CalendarEvent, ...]:
        return (self.event,)


@dataclass(frozen=True, slots=True)
class StaticEvidenceConnector:
    source: EvidenceSource
    provider: SourceProvider
    record: EvidenceRecord

    async def search(
        self,
        *,
        request: EvidenceSearchRequest,
        limit: int,
    ) -> tuple[EvidenceRecord, ...]:
        assert request.terms
        return (self.record,)[:limit]


@dataclass(slots=True)
class CountingEvidenceConnector:
    source: EvidenceSource
    provider: SourceProvider
    record: EvidenceRecord
    search_calls: int = 0

    async def search(
        self,
        *,
        request: EvidenceSearchRequest,
        limit: int,
    ) -> tuple[EvidenceRecord, ...]:
        assert request.terms
        self.search_calls += 1
        return (self.record,)[:limit]


@dataclass(frozen=True, slots=True)
class RefreshingEvidenceConnector:
    access_token: Callable[[], Awaitable[str]]
    source: EvidenceSource
    provider: SourceProvider
    record: EvidenceRecord

    async def search(
        self,
        *,
        request: EvidenceSearchRequest,
        limit: int,
    ) -> tuple[EvidenceRecord, ...]:
        assert request.terms
        assert await self.access_token()
        return (self.record,)[:limit]


@dataclass(slots=True)
class ToggleEvidenceConnector:
    source: EvidenceSource
    provider: SourceProvider
    record: EvidenceRecord
    unavailable: bool = False

    async def search(
        self,
        *,
        request: EvidenceSearchRequest,
        limit: int,
    ) -> tuple[EvidenceRecord, ...]:
        assert request.terms
        if self.unavailable:
            raise SourceUnavailable(self.source, self.provider, reason="synthetic_unavailable")
        return (self.record,)[:limit]


class UnavailableCalendar(FakeCalendar):
    async def list_events(
        self,
        *,
        starts_after: datetime,
        starts_before: datetime,
    ) -> tuple[CalendarEvent, ...]:
        del starts_after, starts_before
        assert await self.access_token()
        raise CalendarProviderError("temporary Calendar failure")


class UpdatedBeforeOpenCalendar(FakeCalendar):
    async def get_event(self, event_id: str) -> CalendarEvent:
        assert await self.access_token()
        candidate = next(event for event in self._events() if event.event_id == event_id)
        return replace(
            candidate,
            title="Updated cancellation after discovery",
            description="",
            status=EventStatus.CANCELLED,
            etag='"updated-after-discovery"',
        )


def build_live_test_app(
    calendar_type: type[FakeCalendar] = FakeCalendar,
    *,
    gmail_factory: Callable[[Callable[[], Awaitable[str]]], EvidenceConnector] | None = None,
    drive_factory: Callable[[Callable[[], Awaitable[str]]], EvidenceConnector] | None = None,
    synthesizer: Synthesizer | None = None,
    saved_briefings: SavedBriefings | None = None,
    settings: Settings | None = None,
) -> tuple[FastAPI, FakeOAuth]:
    settings = settings or live_settings()
    oauth = FakeOAuth()
    event = live_event()
    runtime = LiveRuntime(
        settings,
        oauth=oauth,
        calendar_factory=lambda access_token: calendar_type(access_token, event),
        gmail_factory=gmail_factory,
        drive_factory=drive_factory,
        synthesizer=synthesizer,
        saved_briefings=saved_briefings,
        now=lambda: NOW,
    )
    return create_app(settings, live_runtime=runtime), oauth


class FailingSynthesizer:
    def __init__(self) -> None:
        self.calls = 0

    async def synthesize(
        self,
        *,
        event: CalendarEvent,
        retrieval: RetrievalResult,
        job_id: str,
    ) -> MeetingBriefOutput:
        del event, retrieval, job_id
        self.calls += 1
        raise ModelSynthesisError("synthetic model failure")


async def connect(client: AsyncClient, *, code: str) -> Response:
    started = await client.get("/auth/google/start", follow_redirects=False)
    state = parse_qs(urlparse(started.headers["location"]).query)["state"][0]
    return await client.get(
        f"/auth/google/callback?state={state}&code={code}",
        follow_redirects=False,
    )


def csrf_from(response: Response) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', response.text)
    assert match is not None
    return match.group(1)


def event_ref_for(response: Response, title: str) -> str:
    match = re.search(
        rf"<h2>{re.escape(title)}</h2>.*?href=\"/app/events/(event_[a-f0-9]+)\"",
        response.text,
        flags=re.DOTALL,
    )
    assert match is not None
    return match.group(1)


def event_ref_from(response: Response) -> str:
    match = re.search(r'href="/app/events/(event_[a-f0-9]+)"', response.text)
    assert match is not None
    return match.group(1)


class RecordingBriefingStore:
    def __init__(self) -> None:
        self.records: dict[tuple[str, str], BriefingRecord] = {}
        self.read = asyncio.Event()
        self.saved = asyncio.Event()
        self.allow_reads = asyncio.Event()
        self.allow_reads.set()

    async def current_briefing(
        self, owner_id: str, event_instance_key: str
    ) -> BriefingRecord | None:
        await self.allow_reads.wait()
        self.read.set()
        return self.records.get((owner_id, event_instance_key))

    async def save_briefing(self, record: BriefingRecord) -> bool:
        self.records[(record.owner_id, record.event_instance_key)] = record
        self.saved.set()
        return True


class BlockingSynthesizer(CalendarOnlySynthesizer):
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.calls = 0

    async def synthesize(
        self, *, event: CalendarEvent, retrieval: RetrievalResult, job_id: str
    ) -> MeetingBriefOutput:
        self.calls += 1
        self.started.set()
        await self.release.wait()
        return await super().synthesize(event=event, retrieval=retrieval, job_id=job_id)


def test_discovery_prepares_briefing_and_event_page_serves_saved_version() -> None:
    async def exercise() -> None:
        store = RecordingBriefingStore()
        synthesizer = BlockingSynthesizer()
        application, _ = build_live_test_app(
            SingleEventCalendar, synthesizer=synthesizer, saved_briefings=store
        )
        async with AsyncClient(
            transport=ASGITransport(app=application), base_url="http://test"
        ) as owner:
            await connect(owner, code="owner")
            app_page = await owner.get("/app")
            await asyncio.wait_for(synthesizer.started.wait(), timeout=2)
            path = f"/app/events/{event_ref_from(app_page)}"
            pending = await asyncio.wait_for(owner.get(path), timeout=2)
            assert "Preparing your briefing" in pending.text
            await owner.get("/app")
            assert synthesizer.calls == 1

            synthesizer.release.set()
            await asyncio.wait_for(store.saved.wait(), timeout=2)
            ready = await owner.get(path)
            assert ready.status_code == 200
            assert "Version 1" in ready.text
            assert "Why this event matters" in ready.text
            assert synthesizer.calls == 1
            store.allow_reads.clear()
            response = await asyncio.wait_for(
                owner.post(f"{path}/refresh", data={"csrf_token": csrf_from(ready)}), timeout=2
            )
            assert response.status_code == 303
            updating = await asyncio.wait_for(owner.get(path), timeout=2)
            assert "Version 1" in updating.text
            assert "Checking for updates" in updating.text
            runtime = cast(LiveRuntime, application.state.runtime)
            await runtime.stop_preparation()
            store.allow_reads.set()

        store.read.clear()
        restarted_model = BlockingSynthesizer()
        restarted, _ = build_live_test_app(
            SingleEventCalendar, synthesizer=restarted_model, saved_briefings=store
        )
        async with AsyncClient(
            transport=ASGITransport(app=restarted), base_url="http://test"
        ) as owner:
            await connect(owner, code="owner")
            await owner.get("/app")
            await asyncio.wait_for(store.read.wait(), timeout=2)
            restored = await asyncio.wait_for(owner.get(path), timeout=2)
            assert "Version 1" in restored.text
            assert restarted_model.calls == 0

    asyncio.run(exercise())


def test_scheduler_starts_preparation_without_opening_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scheduler_email = "reconciler@test-project.iam.gserviceaccount.com"
    audience = "https://scheduler-preview.example/internal/reconcile"

    def verify(token: str, request: object, expected_audience: str) -> dict[str, object]:
        assert expected_audience == audience
        if token == "invalid":
            raise ValueError("Invalid token")
        email = scheduler_email if token == "scheduler" else "another@example.com"
        return {"email": email, "email_verified": True}

    monkeypatch.setattr(
        "context_smuggler.web.scheduler_routes.id_token.verify_oauth2_token", verify
    )

    async def exercise() -> None:
        settings = Settings.model_validate(
            {
                **live_settings().model_dump(),
                "google_cloud_project": "test-project",
                "firestore_briefings_enabled": True,
                "scheduler_service_account_email": scheduler_email,
                "scheduler_oidc_audience": audience,
            }
        )
        store = RecordingBriefingStore()
        synthesizer = BlockingSynthesizer()
        application, _ = build_live_test_app(
            SingleEventCalendar, settings=settings, saved_briefings=store, synthesizer=synthesizer
        )
        transport = ASGITransport(app=application)
        path = "/internal/reconcile"
        async with (
            AsyncClient(transport=transport, base_url="http://test") as owner,
            AsyncClient(transport=transport, base_url="http://test") as scheduler,
        ):
            await connect(owner, code="owner")
            assert (await owner.post(path)).status_code == 401
            assert (
                await scheduler.post(path, headers={"Authorization": "Bearer invalid"})
            ).status_code == 401
            assert (
                await scheduler.post(path, headers={"Authorization": "Bearer wrong-principal"})
            ).status_code == 403
            assert synthesizer.calls == 0

            headers = {"Authorization": "Bearer scheduler"}
            response = await scheduler.post(path, headers=headers)
            assert response.status_code == 200
            assert response.json() == {"scanned": 1, "reconnect_required": 0, "unavailable": 0}
            await asyncio.wait_for(synthesizer.started.wait(), timeout=2)
            assert (await scheduler.post(path, headers=headers)).status_code == 200
            synthesizer.release.set()
            await asyncio.wait_for(store.saved.wait(), timeout=2)
            assert (await scheduler.post(path, headers=headers)).status_code == 200
            assert len(store.records) == 1
            assert synthesizer.calls == 1

    asyncio.run(exercise())


async def exercise_live_owner_flow() -> tuple[Response, ...]:
    application, oauth = build_live_test_app()
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as owner:
        root = await owner.get("/", follow_redirects=False)
        mock_page = await owner.get("/demo")
        connect_page = await owner.get("/app")
        callback = await connect(owner, code="owner")
        app_page = await owner.get(callback.headers["location"])
        event_ref = event_ref_from(app_page)
        event_page = await owner.get(f"/app/events/{event_ref}")
        csrf = csrf_from(event_page)
        invalid_csrf = await owner.post(
            f"/app/events/{event_ref}/refresh",
            data={"csrf_token": "invalid"},
        )
        refreshed = await owner.post(
            f"/app/events/{event_ref}/refresh",
            data={"csrf_token": csrf},
            follow_redirects=False,
        )
        refreshed_page = await owner.get(refreshed.headers["location"])
        async with AsyncClient(transport=transport, base_url="http://test") as attendee:
            copied_link = await attendee.get(f"/app/events/{event_ref}")
        disconnect = await owner.post(
            "/auth/disconnect",
            data={"csrf_token": csrf},
            follow_redirects=False,
        )
        after_disconnect = await owner.get("/app")
    return (
        root,
        mock_page,
        connect_page,
        callback,
        app_page,
        event_page,
        invalid_csrf,
        refreshed_page,
        copied_link,
        disconnect,
        after_disconnect,
        Response(200, json={"revocations": oauth.revocations}),
    )


def test_live_owner_flow_is_private_read_only_and_disconnects() -> None:
    (
        root,
        mock_page,
        connect_page,
        callback,
        app_page,
        event_page,
        invalid_csrf,
        refreshed_page,
        copied_link,
        disconnect,
        after_disconnect,
        revocations,
    ) = asyncio.run(exercise_live_owner_flow())

    assert root.headers["location"] == "/app"
    assert mock_page.status_code == 404
    assert "Connect Google Workspace" in connect_page.text
    assert callback.status_code == 303
    assert "Apollo Launch Review" in app_page.text
    assert "Declined · briefing available" in app_page.text
    assert "Cancelled · briefing available" in app_page.text
    assert "Baseframe meeting" in app_page.text
    assert "Daily goon sesh" in app_page.text
    assert "Skipped · routine event" in app_page.text
    assert "No attendees listed" in app_page.text
    assert "Solo or personal event" not in app_page.text
    assert "Owner-private event briefing" in event_page.text
    assert "Why this event matters" in event_page.text
    assert "Some sources are unavailable or not connected" in event_page.text
    assert "this is not labeled “no context.”" in event_page.text
    assert "Calendar · Apollo Launch Review" in event_page.text
    assert "previous instance" in event_page.text
    assert "Calendar remains read-only" in event_page.text
    assert invalid_csrf.status_code == 403
    assert "Fresh Calendar description" in refreshed_page.text
    assert copied_link.status_code == 403
    assert disconnect.status_code == 303
    assert "Connect Google Workspace" in after_disconnect.text
    assert revocations.json()["revocations"] == ["refresh-owner"]


async def exercise_state_and_tenant_isolation() -> tuple[Response, Response, Response]:
    application, _ = build_live_test_app()
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as first:
        await first.get("/auth/google/start")
        bad_state = await first.get(
            "/auth/google/callback?state=wrong&code=owner",
            follow_redirects=False,
        )
        replay = await first.get(
            "/auth/google/callback?state=state-value&code=owner",
            follow_redirects=False,
        )
    async with AsyncClient(transport=transport, base_url="http://test") as owner:
        callback = await connect(owner, code="owner")
        owner_page = await owner.get(callback.headers["location"])
        owner_ref = event_ref_from(owner_page)
    async with AsyncClient(transport=transport, base_url="http://test") as second:
        callback = await connect(second, code="second")
        await second.get(callback.headers["location"])
        cross_user = await second.get(f"/app/events/{owner_ref}")
    return bad_state, replay, cross_user


def test_solo_cancelled_and_declined_events_open_generated_private_briefings() -> None:
    async def exercise() -> tuple[Response, Response, Response]:
        application, _ = build_live_test_app()
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback = await connect(client, code="owner")
            app_page = await client.get(callback.headers["location"])
            solo_ref = event_ref_for(app_page, "Submit hackathon project")
            cancelled_ref = event_ref_for(app_page, "Cancelled Apollo Launch Review")
            declined_ref = event_ref_for(app_page, "Declined Apollo Launch Review")
            return (
                await client.get(f"/app/events/{solo_ref}"),
                await client.get(f"/app/events/{cancelled_ref}"),
                await client.get(f"/app/events/{declined_ref}"),
            )

    solo_page, cancelled_page, declined_page = asyncio.run(exercise())

    assert "Briefing ready" in solo_page.text
    assert "No attendees listed" in solo_page.text
    assert "No attendees are listed" in solo_page.text
    assert "Solo or personal event" not in solo_page.text
    assert "Submit hackathon project" in solo_page.text
    assert "Cancelled event" in cancelled_page.text
    assert "No evidence-backed cancellation reason" in cancelled_page.text
    assert "Declined event" in declined_page.text
    assert "No evidence-backed decline reason" in declined_page.text


def test_routine_is_skipped_while_attendee_less_meeting_is_briefed() -> None:
    async def exercise() -> tuple[Response, Response]:
        application, _ = build_live_test_app()
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback = await connect(client, code="owner")
            app_page = await client.get(callback.headers["location"])
            baseframe_ref = event_ref_for(app_page, "Baseframe meeting")
            routine_ref = event_ref_for(app_page, "Daily goon sesh")
            return (
                await client.get(f"/app/events/{baseframe_ref}"),
                await client.get(f"/app/events/{routine_ref}"),
            )

    baseframe_page, routine_page = asyncio.run(exercise())

    assert "Briefing ready" in baseframe_page.text
    assert "No attendees listed" in baseframe_page.text
    assert "Solo or personal event" not in baseframe_page.text
    assert "No briefing generated" in routine_page.text
    assert "routine event" in routine_page.text


def test_oauth_state_is_one_time_and_event_refs_are_tenant_isolated() -> None:
    bad_state, replay, cross_user = asyncio.run(exercise_state_and_tenant_isolation())

    assert bad_state.status_code == 400
    assert replay.status_code == 400
    assert cross_user.status_code == 404


def test_transient_calendar_failure_renders_unavailable_state_without_false_empty_result() -> None:
    async def exercise() -> Response:
        application, _ = build_live_test_app(UnavailableCalendar)
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback = await connect(client, code="owner")
            return await client.get(callback.headers["location"])

    page = asyncio.run(exercise())

    assert page.status_code == 200
    assert "Google Calendar is temporarily unavailable" in page.text
    assert "not a “no context” result" in page.text
    assert "No upcoming Calendar events found" not in page.text
    assert "Reconnect Calendar" not in page.text


def test_transient_oauth_refresh_failure_renders_the_same_unavailable_state() -> None:
    async def exercise() -> Response:
        application, oauth = build_live_test_app()
        oauth.exchange_expires_in = 0
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback = await connect(client, code="owner")
            oauth.unavailable = True
            return await client.get(callback.headers["location"])

    page = asyncio.run(exercise())

    assert page.status_code == 200
    assert "Google Calendar is temporarily unavailable" in page.text
    assert "No upcoming Calendar events found" not in page.text


def test_event_page_rereads_changed_event_before_generating_briefing() -> None:
    async def exercise() -> tuple[Response, Response]:
        application, _ = build_live_test_app(UpdatedBeforeOpenCalendar)
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback = await connect(client, code="owner")
            app_page = await client.get(callback.headers["location"])
            event_ref = event_ref_for(app_page, "Apollo Launch Review")
            event_page = await client.get(f"/app/events/{event_ref}")
            return app_page, event_page

    app_page, event_page = asyncio.run(exercise())

    assert "Updated cancellation after discovery" not in app_page.text
    assert event_page.status_code == 200
    assert "Updated cancellation after discovery" in event_page.text
    assert "Cancelled event" in event_page.text
    assert "Calendar marks Updated cancellation after discovery as cancelled." in event_page.text


def test_revoked_refresh_token_sets_clear_reconnect_state() -> None:
    async def exercise() -> Response:
        application, oauth = build_live_test_app()
        oauth.exchange_expires_in = 0
        oauth.refresh_expires_in = 0
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback = await connect(client, code="owner")
            await client.get(callback.headers["location"])
            oauth.revoked = True
            return await client.get("/app")

    page = asyncio.run(exercise())

    assert page.status_code == 200
    assert "authorization expired or was revoked" in page.text
    assert "Reconnect Calendar" in page.text


def test_live_session_cookie_is_http_only_and_same_site() -> None:
    async def exercise() -> str:
        application, _ = build_live_test_app()
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/auth/google/start", follow_redirects=False)
            return response.headers["set-cookie"]

    cookie = asyncio.run(exercise()).lower()

    assert "context_smuggler_session=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "max-age=28800" in cookie


def test_calendar_gmail_and_drive_are_authorized_in_one_workspace_flow() -> None:
    async def exercise() -> tuple[Response, tuple[str, ...]]:
        application, oauth = build_live_test_app()
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback = await connect(client, code="owner")
            page = await client.get(callback.headers["location"])
        return page, oauth.additional_scopes

    page, requested_scopes = asyncio.run(exercise())

    assert requested_scopes == CONTEXT_SCOPES
    assert "Gmail connected" in page.text
    assert "Drive connected" in page.text
    assert "Reconnect Gmail access" not in page.text
    assert "Reconnect Drive access" not in page.text


def test_callback_scopes_are_preserved_when_token_response_omits_them() -> None:
    async def exercise() -> Response:
        application, oauth = build_live_test_app()
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            oauth.omit_granted_scopes = True
            started = await client.get("/auth/google/start", follow_redirects=False)
            state = parse_qs(urlparse(started.headers["location"]).query)["state"][0]
            callback = await client.get(
                "/auth/google/callback",
                params={
                    "state": state,
                    "code": "owner",
                    "scope": " ".join(
                        (
                            "openid",
                            CALENDAR_READ_SCOPE,
                            GMAIL_READ_SCOPE,
                            DRIVE_READ_SCOPE,
                        )
                    ),
                },
                follow_redirects=False,
            )
            return await client.get(callback.headers["location"])

    page = asyncio.run(exercise())

    assert "Gmail connected" in page.text
    assert "Drive connected" in page.text


def test_reconnection_does_not_retain_scopes_missing_from_the_current_grant() -> None:
    async def exercise() -> Response:
        application, oauth = build_live_test_app()
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            first = await connect(client, code="owner")
            assert first.status_code == 303
            oauth.omit_granted_scopes = True
            started = await client.get("/auth/google/start", follow_redirects=False)
            state = parse_qs(urlparse(started.headers["location"]).query)["state"][0]
            return await client.get(
                "/auth/google/callback",
                params={
                    "state": state,
                    "code": "owner",
                    "scope": " ".join(("openid", CALENDAR_READ_SCOPE, GMAIL_READ_SCOPE)),
                },
                follow_redirects=False,
            )

    response = asyncio.run(exercise())

    assert response.status_code == 400
    assert "Drive" in response.text


def test_connected_gmail_and_drive_evidence_reaches_the_live_briefing_record() -> None:
    gmail_record = EvidenceRecord(
        evidence_id="gmail_live_decision",
        source=EvidenceSource.GMAIL,
        title="Apollo launch decision",
        excerpt="Maya confirmed the phased rollout.",
        occurred_at=NOW - timedelta(days=2),
        source_url="https://mail.google.com/mail/u/0/#all/live-thread",
        metadata={"provider": "gmail"},
    )
    drive_record = EvidenceRecord(
        evidence_id="drive_live_brief",
        source=EvidenceSource.DRIVE,
        title="Apollo launch brief",
        excerpt="The current brief lists the support handoff as open.",
        occurred_at=NOW - timedelta(days=1),
        source_url="https://drive.google.com/open?id=live-brief",
        metadata={"provider": "drive"},
    )

    async def exercise() -> LiveRuntime:
        application, _ = build_live_test_app(
            gmail_factory=lambda token: StaticEvidenceConnector(
                EvidenceSource.GMAIL,
                SourceProvider.GMAIL,
                gmail_record,
            ),
            drive_factory=lambda token: StaticEvidenceConnector(
                EvidenceSource.DRIVE,
                SourceProvider.DRIVE,
                drive_record,
            ),
        )
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            for source in ("gmail", "drive"):
                started = await client.get(
                    f"/auth/google/start?source={source}",
                    follow_redirects=False,
                )
                state_value = parse_qs(urlparse(started.headers["location"]).query)["state"][0]
                callback = await client.get(
                    f"/auth/google/callback?state={state_value}&code=owner",
                    follow_redirects=False,
                )
                app_page = await client.get(callback.headers["location"])
            event_ref = event_ref_for(app_page, "Apollo Launch Review")
            event_page = await client.get(f"/app/events/{event_ref}")
            assert event_page.status_code == 200
        return cast(LiveRuntime, application.state.runtime)

    runtime = asyncio.run(exercise())
    briefing = next(iter(runtime.briefing_repository.briefings_by_id.values()))

    assert {item.evidence_id for item in briefing.evidence}.issuperset(
        {"gmail_live_decision", "drive_live_brief"}
    )
    assert briefing.missing_sources == ()


def test_google_access_token_is_reused_across_calendar_gmail_and_drive() -> None:
    gmail_record = EvidenceRecord(
        evidence_id="gmail_cached_token",
        source=EvidenceSource.GMAIL,
        title="Apollo launch decision",
        excerpt="The phased rollout remains approved.",
        occurred_at=NOW - timedelta(days=2),
        source_url="https://mail.google.com/mail/u/0/#all/cached-token",
    )
    drive_record = EvidenceRecord(
        evidence_id="drive_cached_token",
        source=EvidenceSource.DRIVE,
        title="Apollo launch brief",
        excerpt="The support handoff remains open.",
        occurred_at=NOW - timedelta(days=1),
        source_url="https://drive.google.com/open?id=cached-token",
    )

    async def exercise() -> FakeOAuth:
        application, oauth = build_live_test_app(
            gmail_factory=lambda token: RefreshingEvidenceConnector(
                token,
                EvidenceSource.GMAIL,
                SourceProvider.GMAIL,
                gmail_record,
            ),
            drive_factory=lambda token: RefreshingEvidenceConnector(
                token,
                EvidenceSource.DRIVE,
                SourceProvider.DRIVE,
                drive_record,
            ),
        )
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback = await connect(client, code="owner")
            app_page = await client.get(callback.headers["location"])
            event_ref = event_ref_for(app_page, "Apollo Launch Review")
            event_page = await client.get(f"/app/events/{event_ref}")
            assert event_page.status_code == 200
        return oauth

    oauth = asyncio.run(exercise())

    assert oauth.refresh_calls == 0


def test_unchanged_prepared_context_is_cached_until_manual_refresh() -> None:
    gmail = CountingEvidenceConnector(
        EvidenceSource.GMAIL,
        SourceProvider.GMAIL,
        EvidenceRecord(
            evidence_id="gmail_cached_briefing",
            source=EvidenceSource.GMAIL,
            title="Apollo launch update",
            excerpt="The phased rollout remains approved.",
            occurred_at=NOW - timedelta(days=2),
            source_url="https://mail.google.com/mail/u/0/#all/cached-briefing",
        ),
    )
    drive = CountingEvidenceConnector(
        EvidenceSource.DRIVE,
        SourceProvider.DRIVE,
        EvidenceRecord(
            evidence_id="drive_cached_briefing",
            source=EvidenceSource.DRIVE,
            title="Apollo launch brief",
            excerpt="The support handoff remains open.",
            occurred_at=NOW - timedelta(days=1),
            source_url="https://drive.google.com/open?id=cached-briefing",
        ),
    )

    async def exercise() -> tuple[Response, Response, Response, tuple[int, int], tuple[int, int]]:
        application, _ = build_live_test_app(
            StableCalendar,
            gmail_factory=lambda token: gmail,
            drive_factory=lambda token: drive,
        )
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback = await connect(client, code="owner")
            app_page = await client.get(callback.headers["location"])
            event_ref = event_ref_for(app_page, "Apollo Launch Review")
            first = await client.get(f"/app/events/{event_ref}")
            await client.get("/app")
            second = await client.get(f"/app/events/{event_ref}")
            calls_after_reopen = gmail.search_calls, drive.search_calls
            refresh = await client.post(
                f"/app/events/{event_ref}/refresh",
                data={"csrf_token": csrf_from(second)},
                follow_redirects=False,
            )
            refreshed = await client.get(refresh.headers["location"])
            calls_after_refresh = gmail.search_calls, drive.search_calls
        return first, second, refreshed, calls_after_reopen, calls_after_refresh

    first, second, refreshed, calls_after_reopen, calls_after_refresh = asyncio.run(exercise())

    assert first.status_code == 200
    assert second.status_code == 200
    assert refreshed.status_code == 200
    assert calls_after_reopen == (1, 1)
    assert calls_after_refresh == (2, 2)


def test_model_fallback_is_cached_until_an_explicit_refresh() -> None:
    async def exercise() -> tuple[Response, Response, Response, LiveRuntime, int]:
        synthesizer = FailingSynthesizer()
        application, _ = build_live_test_app(synthesizer=synthesizer)
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback = await connect(client, code="owner")
            app_page = await client.get(callback.headers["location"])
            event_ref = event_ref_for(app_page, "Apollo Launch Review")
            first = await client.get(f"/app/events/{event_ref}")
            second = await client.get(f"/app/events/{event_ref}")
            assert synthesizer.calls == 1
            refresh = await client.post(
                f"/app/events/{event_ref}/refresh",
                data={"csrf_token": csrf_from(second)},
                follow_redirects=False,
            )
            refreshed = await client.get(refresh.headers["location"])
        return (
            first,
            second,
            refreshed,
            cast(LiveRuntime, application.state.runtime),
            synthesizer.calls,
        )

    first, second, refreshed, runtime, synthesis_calls = asyncio.run(exercise())
    briefings = tuple(runtime.briefing_repository.briefings_by_id.values())

    assert first.status_code == 200
    assert second.status_code == 200
    assert refreshed.status_code == 200
    assert "Gemini synthesis was unavailable" in first.text
    assert synthesis_calls == 2
    assert len(briefings) == 1
    assert briefings[0].model_fallback is True


def test_transient_context_provider_failure_degrades_only_that_source() -> None:
    gmail_record = EvidenceRecord(
        evidence_id="gmail_unreachable",
        source=EvidenceSource.GMAIL,
        title="Apollo launch email",
        excerpt="This record should be unavailable.",
        occurred_at=NOW - timedelta(days=2),
        source_url="https://mail.google.com/mail/u/0/#all/unreachable",
    )
    drive_record = EvidenceRecord(
        evidence_id="drive_reachable",
        source=EvidenceSource.DRIVE,
        title="Apollo launch brief",
        excerpt="The support handoff remains open.",
        occurred_at=NOW - timedelta(days=1),
        source_url="https://drive.google.com/open?id=reachable",
    )

    gmail = ToggleEvidenceConnector(
        EvidenceSource.GMAIL,
        SourceProvider.GMAIL,
        gmail_record,
        unavailable=True,
    )
    drive = ToggleEvidenceConnector(
        EvidenceSource.DRIVE,
        SourceProvider.DRIVE,
        drive_record,
    )

    async def exercise() -> tuple[Response, LiveRuntime]:
        application, _ = build_live_test_app(
            gmail_factory=lambda token: gmail,
            drive_factory=lambda token: drive,
        )
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback = await connect(client, code="owner")
            app_page = await client.get(callback.headers["location"])
            event_ref = event_ref_for(app_page, "Apollo Launch Review")
            event_page = await client.get(f"/app/events/{event_ref}")
        return event_page, cast(LiveRuntime, application.state.runtime)

    page, runtime = asyncio.run(exercise())
    briefing = next(iter(runtime.briefing_repository.briefings_by_id.values()))

    assert page.status_code == 200
    assert briefing.missing_sources == (EvidenceSource.GMAIL,)
    assert "drive_reachable" in {item.evidence_id for item in briefing.evidence}
    assert "gmail_unreachable" not in {item.evidence_id for item in briefing.evidence}


def test_transient_refresh_keeps_last_complete_briefing_visible_as_stale() -> None:
    gmail_record = EvidenceRecord(
        evidence_id="gmail_complete",
        source=EvidenceSource.GMAIL,
        title="Apollo launch email",
        excerpt="The phased rollout remains approved.",
        occurred_at=NOW - timedelta(days=2),
        source_url="https://mail.google.com/mail/u/0/#all/complete",
    )
    drive_record = EvidenceRecord(
        evidence_id="drive_complete",
        source=EvidenceSource.DRIVE,
        title="Apollo launch brief",
        excerpt="The support handoff remains open.",
        occurred_at=NOW - timedelta(days=1),
        source_url="https://drive.google.com/open?id=complete",
    )

    gmail = ToggleEvidenceConnector(
        EvidenceSource.GMAIL,
        SourceProvider.GMAIL,
        gmail_record,
    )
    drive = ToggleEvidenceConnector(
        EvidenceSource.DRIVE,
        SourceProvider.DRIVE,
        drive_record,
    )

    async def exercise() -> tuple[Response, Response, LiveRuntime]:
        application, _ = build_live_test_app(
            gmail_factory=lambda token: gmail,
            drive_factory=lambda token: drive,
        )
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback = await connect(client, code="owner")
            app_page = await client.get(callback.headers["location"])
            event_ref = event_ref_for(app_page, "Apollo Launch Review")
            complete_page = await client.get(f"/app/events/{event_ref}")
            gmail.unavailable = True
            refresh = await client.post(
                f"/app/events/{event_ref}/refresh",
                data={"csrf_token": csrf_from(complete_page)},
                follow_redirects=False,
            )
            stale_page = await client.get(refresh.headers["location"])
        return complete_page, stale_page, cast(LiveRuntime, application.state.runtime)

    complete_page, stale_page, runtime = asyncio.run(exercise())
    briefings = tuple(runtime.briefing_repository.briefings_by_id.values())

    assert complete_page.status_code == 200
    assert stale_page.status_code == 200
    assert "Showing the last complete briefing" in stale_page.text
    assert "Gmail" in stale_page.text
    assert len(briefings) == 1
    assert briefings[0].missing_sources == ()


def test_live_pages_send_browser_security_headers() -> None:
    async def exercise() -> Response:
        application, _ = build_live_test_app()
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/app")

    response = asyncio.run(exercise())

    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"


def test_missing_offline_token_does_not_create_an_orphan_user() -> None:
    async def exercise() -> tuple[Response, LiveRuntime]:
        application, oauth = build_live_test_app()
        oauth.omit_refresh_token = True
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback = await connect(client, code="owner")
        return callback, cast(LiveRuntime, application.state.runtime)

    callback, runtime = asyncio.run(exercise())

    assert callback.status_code == 400
    assert "offline access" in callback.text
    assert runtime.repository.user_for_subject("subject-owner") is None


def test_deferred_slack_routes_are_not_registered() -> None:
    async def exercise() -> tuple[Response, Response, Response]:
        application, _ = build_live_test_app()
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            return (
                await client.get("/auth/slack/start", follow_redirects=False),
                await client.get(
                    "/auth/slack/callback?state=slack-state&code=code",
                    follow_redirects=False,
                ),
                await client.post("/auth/slack/disconnect"),
            )

    start, callback, disconnect = asyncio.run(exercise())

    assert {start.status_code, callback.status_code, disconnect.status_code} == {404}
