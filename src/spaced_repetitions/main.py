"""FastAPI application factory and lifespan management."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from spaced_repetitions.api.dependencies import AppContainer, build_container
from spaced_repetitions.api.errors import register_error_handlers
from spaced_repetitions.api.router import api_router
from spaced_repetitions.config import Settings, load_settings

STATIC_DIR: Final[Path] = Path(__file__).resolve().parent / "static"
INDEX_FILE: Final[Path] = STATIC_DIR / "index.html"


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


async def _serve_index() -> FileResponse:
    return FileResponse(INDEX_FILE)


def _mount_frontend(application: FastAPI) -> None:
    if STATIC_DIR.is_dir():
        application.mount(
            "/static",
            StaticFiles(directory=STATIC_DIR),
            name="static",
        )
    if INDEX_FILE.is_file():
        application.add_api_route(
            "/",
            _serve_index,
            methods=["GET"],
            include_in_schema=False,
        )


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
    _mount_frontend(application)
    return application


app = create_app()
