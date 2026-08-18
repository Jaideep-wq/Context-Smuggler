"""FastAPI application factory."""

from fastapi import FastAPI

from context_smuggler.composition import build_providers
from context_smuggler.config import Settings, get_settings
from context_smuggler.web.routes import router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create an application with explicit, testable dependencies."""

    resolved_settings = settings or get_settings()
    application = FastAPI(
        title="Context Smuggler",
        version="0.1.0",
        description="Private, source-backed meeting preparation.",
    )
    application.state.settings = resolved_settings
    application.state.providers = build_providers(resolved_settings)
    application.include_router(router)
    return application


app = create_app()
