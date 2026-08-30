"""Authenticated Google connection and real Calendar routes."""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from context_smuggler.auth.models import ConnectionStatus, OAuthError, ReauthorizationRequired
from context_smuggler.domain.models import EvidenceSource
from context_smuggler.services.live_runtime import (
    LiveEventView,
    LiveRuntime,
    LiveSourceUnavailable,
)

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
SESSION_USER_ID = "live_user_id"
SESSION_CSRF = "live_csrf"
OAUTH_STATE = "oauth_state"
OAUTH_NONCE = "oauth_nonce"
OAUTH_CODE_VERIFIER = "oauth_code_verifier"
OAUTH_CONTEXT_REQUEST = "oauth_context_request"
SLACK_OAUTH_STATE = "slack_oauth_state"


def live_runtime(request: Request) -> LiveRuntime:
    candidate = request.app.state.runtime
    if not isinstance(candidate, LiveRuntime):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return candidate


def require_live_user(request: Request) -> tuple[LiveRuntime, str]:
    runtime = live_runtime(request)
    user_id = request.session.get(SESSION_USER_ID)
    if not isinstance(user_id, str) or runtime.user(user_id) is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sign in required")
    return runtime, user_id


def require_live_csrf(request: Request, token: str) -> tuple[LiveRuntime, str]:
    runtime, user_id = require_live_user(request)
    expected = request.session.get(SESSION_CSRF)
    if not isinstance(expected, str) or not secrets.compare_digest(token, expected):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token")
    return runtime, user_id


@router.get("/app", response_class=HTMLResponse, include_in_schema=False)
async def app_page(request: Request) -> HTMLResponse:
    runtime = live_runtime(request)
    raw_user_id = request.session.get(SESSION_USER_ID)
    user_id = raw_user_id if isinstance(raw_user_id, str) else None
    user = runtime.user(user_id) if user_id is not None else None
    events: tuple[LiveEventView, ...] = ()
    reconnect_required = False
    calendar_unavailable = False
    if user is not None:
        reconnect_required = (
            runtime.connection_status(user.user_id) is ConnectionStatus.REAUTH_REQUIRED
        )
        if not reconnect_required:
            try:
                events = await runtime.discover_events(user.user_id)
            except ReauthorizationRequired:
                reconnect_required = True
            except LiveSourceUnavailable:
                calendar_unavailable = True
    return templates.TemplateResponse(
        request=request,
        name="app.html",
        context={
            "user": user,
            "events": events,
            "reconnect_required": reconnect_required,
            "calendar_unavailable": calendar_unavailable,
            "context_sources": (
                runtime.context_source_status(user.user_id) if user is not None else {}
            ),
            "slack_configured": runtime.slack_is_configured,
            "slack_workspace": (
                runtime.slack_workspace_name(user.user_id) if user is not None else None
            ),
            "csrf_token": request.session.get(SESSION_CSRF),
        },
    )


@router.get("/auth/google/start", include_in_schema=False)
async def google_oauth_start(
    request: Request,
    source: str | None = None,
) -> RedirectResponse:
    runtime = live_runtime(request)
    try:
        context_source = EvidenceSource(source) if source is not None else None
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported context source",
        ) from error
    if context_source not in {None, EvidenceSource.GMAIL, EvidenceSource.DRIVE}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported context source",
        )
    authorization = runtime.begin_oauth(context_source=context_source)
    request.session[OAUTH_STATE] = authorization.state
    request.session[OAUTH_NONCE] = authorization.nonce
    request.session[OAUTH_CODE_VERIFIER] = authorization.code_verifier
    request.session[OAUTH_CONTEXT_REQUEST] = source
    return RedirectResponse(authorization.url, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/auth/google/callback", include_in_schema=False)
async def google_oauth_callback(
    request: Request,
    state_value: Annotated[str | None, Query(alias="state")] = None,
    code: str | None = None,
    error: str | None = None,
    scope: str | None = None,
) -> RedirectResponse:
    runtime = live_runtime(request)
    expected_state = request.session.pop(OAUTH_STATE, None)
    nonce = request.session.pop(OAUTH_NONCE, None)
    code_verifier = request.session.pop(OAUTH_CODE_VERIFIER, None)
    request.session.pop(OAUTH_CONTEXT_REQUEST, None)
    if error is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google consent failed")
    if (
        not isinstance(expected_state, str)
        or not isinstance(state_value, str)
        or not secrets.compare_digest(expected_state, state_value)
        or not isinstance(nonce, str)
        or not isinstance(code_verifier, str)
        or not isinstance(code, str)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OAuth callback"
        )
    try:
        user = await runtime.complete_oauth(
            code=code,
            nonce=nonce,
            code_verifier=code_verifier,
            callback_scopes=tuple(scope.split()) if scope else (),
        )
    except OAuthError as oauth_error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(oauth_error),
        ) from oauth_error
    request.session.clear()
    request.session[SESSION_USER_ID] = user.user_id
    request.session[SESSION_CSRF] = secrets.token_urlsafe(32)
    return RedirectResponse("/app", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/auth/disconnect", include_in_schema=False)
async def disconnect_google(
    request: Request,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    runtime, user_id = require_live_csrf(request, csrf_token)
    await runtime.disconnect(user_id)
    request.session.clear()
    return RedirectResponse("/app", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/auth/slack/start", include_in_schema=False)
async def slack_oauth_start(request: Request) -> RedirectResponse:
    runtime, user_id = require_live_user(request)
    try:
        authorization = runtime.begin_slack_oauth(user_id)
    except OAuthError as oauth_error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(oauth_error),
        ) from oauth_error
    request.session[SLACK_OAUTH_STATE] = authorization.state
    return RedirectResponse(authorization.url, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/auth/slack/callback", include_in_schema=False)
async def slack_oauth_callback(
    request: Request,
    state_value: Annotated[str | None, Query(alias="state")] = None,
    code: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    runtime, user_id = require_live_user(request)
    expected_state = request.session.pop(SLACK_OAUTH_STATE, None)
    if error is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Slack consent failed")
    if (
        not isinstance(expected_state, str)
        or not isinstance(state_value, str)
        or not secrets.compare_digest(expected_state, state_value)
        or not isinstance(code, str)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Slack OAuth callback",
        )
    try:
        await runtime.complete_slack_oauth(user_id, code=code)
    except OAuthError as oauth_error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(oauth_error),
        ) from oauth_error
    return RedirectResponse("/app", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/auth/slack/disconnect", include_in_schema=False)
async def disconnect_slack(
    request: Request,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    runtime, user_id = require_live_csrf(request, csrf_token)
    await runtime.disconnect_slack(user_id)
    return RedirectResponse("/app", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/app/calendar/refresh", include_in_schema=False)
async def refresh_calendar(
    request: Request,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    runtime, user_id = require_live_csrf(request, csrf_token)
    try:
        await runtime.discover_events(user_id)
    except (ReauthorizationRequired, LiveSourceUnavailable):
        pass
    return RedirectResponse("/app", status_code=status.HTTP_303_SEE_OTHER)


@router.get(
    "/app/events/{event_ref}",
    response_class=HTMLResponse,
    include_in_schema=False,
)
async def live_event_page(
    event_ref: str,
    request: Request,
) -> Response:
    runtime, user_id = require_live_user(request)
    try:
        view = await runtime.event_view(user_id, event_ref)
    except (ReauthorizationRequired, LiveSourceUnavailable):
        return RedirectResponse("/app", status_code=status.HTTP_303_SEE_OTHER)
    if view is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return templates.TemplateResponse(
        request=request,
        name="calendar_event.html",
        context={
            "user": runtime.user(user_id),
            "view": view,
            "citation_lookup": (
                {citation.evidence_id: citation for citation in view.briefing.citations}
                if view.briefing is not None
                else {}
            ),
            "csrf_token": request.session.get(SESSION_CSRF),
        },
    )


@router.post("/app/events/{event_ref}/refresh", include_in_schema=False)
async def refresh_live_event(
    event_ref: str,
    request: Request,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    runtime, user_id = require_live_csrf(request, csrf_token)
    try:
        view = await runtime.refresh_event(user_id, event_ref)
    except (ReauthorizationRequired, LiveSourceUnavailable):
        return RedirectResponse("/app", status_code=status.HTTP_303_SEE_OTHER)
    if view is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return RedirectResponse(
        f"/app/events/{view.event_ref}",
        status_code=status.HTTP_303_SEE_OTHER,
    )
