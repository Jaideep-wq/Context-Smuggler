"""FastAPI application factory."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from context_smuggler.composition import build_providers
from context_smuggler.config import Settings, get_settings
from context_smuggler.services.runtime import DemoRuntime
from context_smuggler.web.routes import router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create an application with explicit, testable dependencies."""

    resolved_settings = settings or get_settings()
    application = FastAPI(
        title="Context Smuggler",
        version="0.2.0",
        description="Private, source-backed meeting preparation.",
    )
    application.state.settings = resolved_settings
    application.state.providers = build_providers(resolved_settings)
    application.state.runtime = DemoRuntime(resolved_settings, application.state.providers)
    application.mount(
        "/static",
        StaticFiles(directory=Path(__file__).parent / "web" / "static"),
        name="static",
    )
    application.include_router(router)
    return application


app = create_app()
