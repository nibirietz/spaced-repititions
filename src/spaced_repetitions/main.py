"""FastAPI application factory and lifespan management."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from spaced_repetitions.api.dependencies import AppContainer, build_container
from spaced_repetitions.api.errors import register_error_handlers
from spaced_repetitions.api.router import api_router
from spaced_repetitions.config import Settings, load_settings


@asynccontextmanager
async def _lifespan(application: FastAPI) -> AsyncIterator[None]:
    container: AppContainer = application.state.container
    if container.database is not None:
        await container.database.open()
    await container.storage.ensure_base_dir()
    try:
        yield
    finally:
        if container.database is not None:
            await container.database.close()


def create_app(
    settings: Settings | None = None,
    *,
    container: AppContainer | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = load_settings() if settings is None else settings
    resolved_container = (
        build_container(resolved_settings)
        if container is None
        else container
    )
    application = FastAPI(
        title="Spaced Repetitions",
        version="0.1.0",
        lifespan=_lifespan,
    )
    application.state.container = resolved_container
    register_error_handlers(application)
    application.include_router(api_router)
    return application


app = create_app()
