"""FastAPI exception handlers mapping domain errors to HTTP status codes."""

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from spaced_repetitions.domain.exceptions import (
    ConflictError,
    DomainError,
    NotFoundError,
    StorageError,
    ValidationError,
)


def _error_response(status: HTTPStatus, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status.value,
        content={"detail": detail},
    )


async def _handle_not_found(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    return _error_response(HTTPStatus.NOT_FOUND, str(exc))


async def _handle_conflict(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    return _error_response(HTTPStatus.CONFLICT, str(exc))


async def _handle_validation(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    return _error_response(HTTPStatus.UNPROCESSABLE_CONTENT, str(exc))


async def _handle_internal_domain_error(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    return _error_response(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))


def register_error_handlers(app: FastAPI) -> None:
    """Attach domain exception handlers to a FastAPI application."""
    app.add_exception_handler(NotFoundError, _handle_not_found)
    app.add_exception_handler(ConflictError, _handle_conflict)
    app.add_exception_handler(ValidationError, _handle_validation)
    app.add_exception_handler(StorageError, _handle_internal_domain_error)
    app.add_exception_handler(DomainError, _handle_internal_domain_error)
