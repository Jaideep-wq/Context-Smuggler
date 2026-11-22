"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from context_smuggler.composition import build_live_runtime, build_providers
from context_smuggler.config import Settings, get_settings
from context_smuggler.services.live_runtime import LiveRuntime
from context_smuggler.services.runtime import DemoRuntime
from context_smuggler.web.live_routes import router as live_router
from context_smuggler.web.routes import router
from context_smuggler.web.scheduler_routes import router as scheduler_router
from context_smuggler.web.security import SecurityHeadersMiddleware


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    try:
        yield
    finally:
        runtime = application.state.runtime
        if isinstance(runtime, LiveRuntime):
            await runtime.stop_preparation()


def create_app(
    settings: Settings | None = None,
    *,
    live_runtime: LiveRuntime | None = None,
) -> FastAPI:
    """Create an application with explicit, testable dependencies."""

    resolved_settings = settings or get_settings()
    application = FastAPI(
        title="Context Smuggler",
        version="0.3.0",
        description="Private, source-backed meeting preparation.",
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    if resolved_settings.mock_mode:
        application.state.providers = build_providers(resolved_settings)
        application.state.runtime = DemoRuntime(
            resolved_settings,
            application.state.providers,
        )
    else:
        application.state.providers = None
        application.state.runtime = live_runtime or build_live_runtime(resolved_settings)
        assert resolved_settings.session_secret is not None
        application.add_middleware(
            SessionMiddleware,
            secret_key=resolved_settings.session_secret.get_secret_value(),
            session_cookie="context_smuggler_session",
            max_age=8 * 60 * 60,
            same_site="lax",
            https_only=resolved_settings.session_cookie_secure,
        )
    application.add_middleware(SecurityHeadersMiddleware)
    application.mount(
        "/static",
        StaticFiles(directory=Path(__file__).parent / "web" / "static"),
        name="static",
    )
    application.include_router(router)
    application.include_router(live_router)
    application.include_router(scheduler_router)
    return application


app = create_app()
