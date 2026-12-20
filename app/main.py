from __future__ import annotations

import asyncio
import re
from contextlib import asynccontextmanager, suppress
from typing import Any
from uuid import uuid4

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.calendar import CalendarClient
from app.db import engine
from app.errors import DomainError
from app.routers import auth, bookings, equipment, resources, system
from app.settings import get_settings
from app.tasks import expire_pending_bookings_loop

API_PREFIX = "/api/v1"
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", uuid4().hex)


def _error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or [],
                "request_id": _request_id(request),
            }
        },
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    timeout = httpx.Timeout(
        connect=1.0,
        read=settings.calendar_timeout_seconds,
        write=1.0,
        pool=1.0,
    )
    http_client = httpx.AsyncClient(timeout=timeout)
    app.state.calendar_client = CalendarClient(http_client, settings)
    expire_task = asyncio.create_task(expire_pending_bookings_loop(settings))
    try:
        yield
    finally:
        expire_task.cancel()
        with suppress(asyncio.CancelledError):
            await expire_task
        await http_client.aclose()
        await engine.dispose()


app = FastAPI(title="Meeting Room Booking API", version="1.0.0", lifespan=lifespan)


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    incoming = request.headers.get("X-Request-ID", "")
    if REQUEST_ID_PATTERN.fullmatch(incoming):
        request.state.request_id = incoming
    else:
        request.state.request_id = uuid4().hex
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    return response


@app.exception_handler(DomainError)
async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
    return _error_response(
        request, exc.status_code, exc.code, exc.message, exc.details
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    details: list[dict[str, str]] = []
    for error in exc.errors():
        location = [
            str(part)
            for part in error.get("loc", ())
            if part not in ("body", "query", "path", "header")
        ]
        field = ".".join(location) or (str(error.get("loc", ("",))[-1]))
        issue = str(error.get("type", "validation_error"))
        if issue == "missing":
            issue = "required"
        details.append(
            {"field": field, "issue": issue, "message": str(error.get("msg", "Ошибка валидации"))}
        )
    return _error_response(
        request, 422, "VALIDATION_ERROR", "Некорректные данные запроса", details
    )


@app.exception_handler(StarletteHTTPException)
async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    codes = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 401: "UNAUTHORIZED", 403: "FORBIDDEN"}
    code = codes.get(exc.status_code, "HTTP_ERROR")
    message = str(exc.detail) if exc.detail else "Ошибка запроса"
    return _error_response(request, exc.status_code, code, message)


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    return _error_response(request, 500, "INTERNAL_ERROR", "Внутренняя ошибка сервера")


app.include_router(system.router, prefix=API_PREFIX)
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(resources.router, prefix=API_PREFIX)
app.include_router(bookings.router, prefix=API_PREFIX)
app.include_router(equipment.equipment_router, prefix=API_PREFIX)
app.include_router(equipment.resource_equipment_router, prefix=API_PREFIX)
