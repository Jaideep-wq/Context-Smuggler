import asyncio

from httpx import ASGITransport, AsyncClient, Response

from context_smuggler.app import create_app
from context_smuggler.config import Settings


async def get(path: str) -> Response:
    application = create_app(Settings.model_validate({"APP_ENV": "test"}))
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path)


def test_health_route_is_shallow_and_content_free() -> None:
    response = asyncio.run(get("/healthz"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "apollo" not in response.text.lower()


def test_landing_page_identifies_synthetic_mode() -> None:
    response = asyncio.run(get("/"))

    assert response.status_code == 200
    assert "Context Smuggler" in response.text
    assert "Local mock mode" in response.text
    assert "apollo_launch_review" in response.text
