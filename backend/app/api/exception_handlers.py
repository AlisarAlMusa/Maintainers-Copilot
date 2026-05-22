from __future__ import annotations

import uuid

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.domain.errors import AppError

log = structlog.get_logger(__name__)


def _error_response(code: str, message: str, request_id: str, status_code: int) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "request_id": request_id}},
    )


def _request_id(request: Request) -> str:
    return request.headers.get("x-request-id", str(uuid.uuid4()))


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        rid = _request_id(request)
        log.warning(
            "domain.error",
            code=exc.code,
            message=exc.message,
            request_id=rid,
            path=request.url.path,
        )
        return _error_response(exc.code, exc.message, rid, exc.status_code)

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        rid = _request_id(request)
        trace_id = getattr(request.state, "trace_id", None)
        log.error(
            "unhandled.exception",
            exc_type=type(exc).__name__,
            request_id=rid,
            trace_id=trace_id,
            path=request.url.path,
            exc_info=True,
        )
        return _error_response(
            "INTERNAL_ERROR",
            "An unexpected error occurred. Please try again later.",
            rid,
            500,
        )
