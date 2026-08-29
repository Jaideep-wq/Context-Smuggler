import asyncio
import re
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import cast
from urllib.parse import parse_qs, urlparse

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response

from context_smuggler.adapters.calendar_google import CalendarProviderError
from context_smuggler.app import create_app
from context_smuggler.auth.models import (
    AuthorizationRequest,
    OAuthCallbackResult,
    OAuthError,
    OAuthIdentity,
    OAuthTokens,
    ReauthorizationRequired,
)
from context_smuggler.auth.oauth import CALENDAR_READ_SCOPE
from context_smuggler.composition import build_providers
from context_smuggler.config import Settings
from context_smuggler.domain.models import (
    CalendarEvent,
    EventStatus,
    ResponseStatus,
)
from context_smuggler.domain.ports import CalendarGateway
from context_smuggler.mock_workspace.scenario import SyntheticWorkspace
from context_smuggler.services.live_runtime import LiveRuntime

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
        self.revocations: list[str] = []
        self.exchanges: list[tuple[str, str, str]] = []

    def begin(self, *, redirect_uri: str) -> AuthorizationRequest:
        assert redirect_uri == "http://test/auth/google/callback"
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
                granted_scopes=("openid", CALENDAR_READ_SCOPE),
                expires_in=3600,
            ),
        )

    async def refresh(self, refresh_token: str) -> OAuthTokens:
        if self.unavailable:
            raise OAuthError("temporary OAuth failure")
        if self.revoked:
            raise ReauthorizationRequired("renew access")
        return OAuthTokens(
            access_token=f"access-for-{refresh_token}",
            refresh_token=None,
            granted_scopes=(),
            expires_in=3600,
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
) -> tuple[FastAPI, FakeOAuth]:
    settings = live_settings()
    oauth = FakeOAuth()
    event = live_event()
    runtime = LiveRuntime(
        settings,
        oauth=oauth,
        calendar_factory=lambda access_token: calendar_type(access_token, event),
        now=lambda: NOW,
    )
    return create_app(settings, live_runtime=runtime), oauth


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
    assert "Connect Calendar" in connect_page.text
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
    assert "Connect Calendar" in after_disconnect.text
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
