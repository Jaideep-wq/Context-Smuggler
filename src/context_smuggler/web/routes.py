"""Public routes available in the Milestone 1 skeleton."""

from typing import TypedDict

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

router = APIRouter()


class HealthResponse(TypedDict):
    status: str


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def landing(request: Request) -> HTMLResponse:
    """Show a minimal project landing page without source or account data."""

    scenario_name = request.app.state.providers.scenario_name
    html = f"""<!doctype html>
<html lang="en">
  <head><meta charset="utf-8"><title>Context Smuggler</title></head>
  <body>
    <main>
      <h1>Context Smuggler</h1>
      <p>Autonomous, source-backed meeting preparation.</p>
      <p>Local mock mode is ready with the <strong>{scenario_name}</strong> scenario.</p>
    </main>
  </body>
</html>"""
    return HTMLResponse(content=html)


@router.get("/healthz")
async def health() -> HealthResponse:
    """Return a shallow health response with no configuration or user data."""

    return {"status": "ok"}
