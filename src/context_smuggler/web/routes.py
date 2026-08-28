"""Private synthetic demo routes and shallow health endpoint."""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Annotated, TypedDict, cast

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from context_smuggler.config import Settings
from context_smuggler.domain.records import BriefingRecord
from context_smuggler.services.runtime import DemoRuntime

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
DEMO_COOKIE = "context_smuggler_demo_user"


class HealthResponse(TypedDict):
    status: str


def runtime(request: Request) -> DemoRuntime:
    candidate = request.app.state.runtime
    if not isinstance(candidate, DemoRuntime):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return candidate


def require_owner(request: Request) -> DemoRuntime:
    demo = runtime(request)
    if request.cookies.get(DEMO_COOKIE) != demo.owner_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Private briefing")
    return demo


def require_csrf(request: Request, token: str) -> DemoRuntime:
    demo = require_owner(request)
    if not secrets.compare_digest(token, demo.csrf_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token")
    return demo


@router.get("/", include_in_schema=False)
async def root(request: Request) -> RedirectResponse:
    settings = cast(Settings, request.app.state.settings)
    target = "/demo" if settings.mock_mode else "/app"
    return RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/demo", response_class=HTMLResponse, include_in_schema=False)
async def demo_page(request: Request) -> HTMLResponse:
    demo = runtime(request)
    response = templates.TemplateResponse(
        request=request,
        name="demo.html",
        context={
            "runtime": demo,
            "event": demo.workspace.event,
            "briefing": demo.current_briefing(),
            "jobs": tuple(demo.repository.jobs_by_id.values()),
            "audit": tuple(reversed(demo.repository.audit_entries[-8:])),
            "csrf_token": demo.csrf_token,
        },
    )
    response.set_cookie(
        DEMO_COOKIE,
        demo.owner_id,
        httponly=True,
        secure=False,
        samesite="strict",
    )
    return response


@router.post("/demo/run", include_in_schema=False)
async def run_demo(
    request: Request,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    demo = require_csrf(request, csrf_token)
    briefing = await demo.run_autonomous_cycle()
    return _briefing_redirect(briefing)


@router.post("/demo/reset", include_in_schema=False)
async def reset_demo(
    request: Request,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    demo = require_csrf(request, csrf_token)
    demo.reset()
    return RedirectResponse(url="/demo", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/events/{event_id}/refresh", include_in_schema=False)
async def refresh_event(
    event_id: str,
    request: Request,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    demo = require_csrf(request, csrf_token)
    _require_event(demo, event_id)
    briefing = await demo.manual_refresh()
    return _briefing_redirect(briefing)


@router.post("/demo/source-change", include_in_schema=False)
async def source_change(
    request: Request,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    demo = require_csrf(request, csrf_token)
    briefing = await demo.simulate_source_change()
    return _briefing_redirect(briefing)


@router.post("/demo/gmail-outage", include_in_schema=False)
async def gmail_outage(
    request: Request,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    demo = require_csrf(request, csrf_token)
    briefing = await demo.simulate_gmail_outage()
    return _briefing_redirect(briefing)


@router.get("/briefings/{briefing_id}", response_class=HTMLResponse, include_in_schema=False)
async def briefing_page(briefing_id: str, request: Request) -> HTMLResponse:
    demo = require_owner(request)
    briefing = demo.repository.briefing(briefing_id)
    if briefing is None or briefing.owner_id != demo.owner_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Briefing not found")
    citation_lookup = {citation.evidence_id: citation for citation in briefing.citations}
    return templates.TemplateResponse(
        request=request,
        name="briefing.html",
        context={
            "runtime": demo,
            "event": demo.workspace.event,
            "briefing": briefing,
            "citation_lookup": citation_lookup,
            "audit": tuple(reversed(demo.repository.audit_entries[-8:])),
            "csrf_token": demo.csrf_token,
        },
    )


@router.get(
    "/briefings/{briefing_id}/sources/{evidence_id}",
    response_class=HTMLResponse,
    include_in_schema=False,
)
async def source_page(briefing_id: str, evidence_id: str, request: Request) -> HTMLResponse:
    demo = require_owner(request)
    briefing = demo.repository.briefing(briefing_id)
    if briefing is None or briefing.owner_id != demo.owner_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    evidence = next(
        (item for item in briefing.evidence if item.evidence_id == evidence_id),
        None,
    )
    if evidence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return templates.TemplateResponse(
        request=request,
        name="source.html",
        context={"evidence": evidence, "briefing": briefing},
    )


@router.get("/healthz")
async def health() -> HealthResponse:
    return {"status": "ok"}


def _require_event(demo: DemoRuntime, event_id: str) -> None:
    if demo.workspace.event.event_id != event_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")


def _briefing_redirect(briefing: BriefingRecord | None) -> RedirectResponse:
    target = f"/briefings/{briefing.briefing_id}" if briefing else "/demo"
    return RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
