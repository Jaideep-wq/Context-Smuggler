import asyncio
import re
from dataclasses import replace

from httpx import ASGITransport, AsyncClient, Response

from context_smuggler.app import create_app
from context_smuggler.config import Settings


async def get(path: str) -> Response:
    application = create_app(Settings.model_validate({"APP_ENV": "test"}))
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path)


async def exercise_private_demo() -> tuple[Response, Response, Response, Response]:
    application = create_app(Settings.model_validate({"APP_ENV": "test"}))
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        forbidden = await client.get("/briefings/not-created")
        demo = await client.get("/demo")
        match = re.search(r'name="csrf_token" value="([^"]+)"', demo.text)
        assert match is not None
        run = await client.post(
            "/demo/run",
            data={"csrf_token": match.group(1)},
            follow_redirects=False,
        )
        briefing = await client.get(run.headers["location"])
        invalid_csrf = await client.post("/demo/run", data={"csrf_token": "invalid"})
        return forbidden, demo, briefing, invalid_csrf


def test_health_route_is_shallow_and_content_free() -> None:
    response = asyncio.run(get("/healthz"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "apollo" not in response.text.lower()


def test_landing_page_identifies_synthetic_mode() -> None:
    response = asyncio.run(get("/"))

    assert response.status_code == 303
    assert response.headers["location"] == "/demo"


def test_private_demo_runs_complete_flow_with_csrf_protection() -> None:
    forbidden, demo, briefing, invalid_csrf = asyncio.run(exercise_private_demo())

    assert forbidden.status_code == 403
    assert demo.status_code == 200
    assert "Synthetic demo data" in demo.text
    assert "Apollo Launch Review" in demo.text
    assert briefing.status_code == 200
    assert "Previous decisions" in briefing.text
    assert "gmail_rollout_decision" in briefing.text
    assert "Private briefing" in briefing.text
    assert invalid_csrf.status_code == 403


async def exercise_versioned_sources() -> tuple[Response, Response]:
    application = create_app(Settings.model_validate({"APP_ENV": "test"}))
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        demo = await client.get("/demo")
        match = re.search(r'name="csrf_token" value="([^"]+)"', demo.text)
        assert match is not None
        token = match.group(1)
        first_run = await client.post(
            "/demo/run", data={"csrf_token": token}, follow_redirects=False
        )
        first_id = first_run.headers["location"].rsplit("/", 1)[-1]
        second_run = await client.post(
            "/demo/source-change", data={"csrf_token": token}, follow_redirects=False
        )
        second_id = second_run.headers["location"].rsplit("/", 1)[-1]
        first_source = await client.get(f"/briefings/{first_id}/sources/drive_launch_brief_v3")
        second_source = await client.get(f"/briefings/{second_id}/sources/drive_launch_brief_v3")
        return first_source, second_source


def test_source_pages_are_bound_to_the_requested_briefing_version() -> None:
    first_source, second_source = asyncio.run(exercise_versioned_sources())

    assert first_source.status_code == 200
    assert "support coverage requirements" in first_source.text
    assert "approved support coverage" not in first_source.text
    assert second_source.status_code == 200
    assert "approved support coverage" in second_source.text


async def exercise_calendar_publication_conflict() -> Response:
    application = create_app(Settings.model_validate({"APP_ENV": "test"}))
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        demo_page = await client.get("/demo")
        match = re.search(r'name="csrf_token" value="([^"]+)"', demo_page.text)
        assert match is not None
        token = match.group(1)
        await client.post("/demo/run", data={"csrf_token": token})
        runtime = application.state.runtime
        edited = runtime.workspace.event.description.replace("Prep ready:", "USER EDIT:")
        runtime.workspace.event = replace(runtime.workspace.event, description=edited)
        refresh = await client.post(
            "/demo/source-change",
            data={"csrf_token": token},
            follow_redirects=False,
        )
        return await client.get(refresh.headers["location"])


def test_calendar_publication_failure_is_visible_as_partial() -> None:
    briefing = asyncio.run(exercise_calendar_publication_conflict())

    assert briefing.status_code == 200
    assert "Partially complete" in briefing.text
    assert "Calendar was not updated" in briefing.text
    assert "safely refused to overwrite it" in briefing.text
