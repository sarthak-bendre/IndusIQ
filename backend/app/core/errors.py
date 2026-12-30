"""One error format for every failed request.

{ "error": { "code", "message", "fields", "request_id" } }
"""

import logging
from http import HTTPStatus
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"


class ErrorDetail(BaseModel):
    code: str
    message: str
    fields: dict[str, str] = {}
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class AppError(Exception):
    """A rule was broken. Services raise it; the handler below turns it into a response."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = HTTPStatus.CONFLICT,
        fields: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.fields = fields or {}
        self.headers = headers


def invalid_field(field: str, message: str) -> AppError:
    """The page shows the message beside this field."""
    return AppError(
        "validation_error", message, status_code=HTTPStatus.UNPROCESSABLE_ENTITY, fields={field: message}
    )


class RequestIdMiddleware:
    """Give each request an ID, so an error on screen can be found in the log."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id

        async def send_with_id(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        await self.app(scope, receive, send_with_id)


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    fields: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    request_id = request.state.request_id
    detail = ErrorDetail(code=code, message=message, fields=fields or {}, request_id=request_id)
    return JSONResponse(
        ErrorResponse(error=detail).model_dump(),
        status_code=status_code,
        headers={**(headers or {}), REQUEST_ID_HEADER: request_id},
    )


def handle_app_error(request: Request, error: AppError) -> JSONResponse:
    return error_response(
        request, error.status_code, error.code, error.message, error.fields, error.headers
    )


def handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
    """Errors raised by the framework, such as an unknown address."""
    code = HTTPStatus(error.status_code).name.lower()
    return error_response(request, error.status_code, code, str(error.detail), headers=error.headers)


def handle_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    details = error.errors()
    if any(detail["type"] == "json_invalid" for detail in details):
        return error_response(request, 400, "malformed_request", "The request body is not valid JSON.")

    fields = {}
    for detail in details:
        # loc starts with where the value came from, such as "body" or "query".
        name = ".".join(str(part) for part in detail["loc"][1:]) or str(detail["loc"][0])
        fields.setdefault(name, detail["msg"].removeprefix("Value error, "))
    return error_response(request, 422, "validation_error", "Some fields are not valid.", fields)


def handle_database_error(request: Request, error: Exception) -> JSONResponse:
    logger.error("request_id=%s database error: %s", request.state.request_id, first_line(error))
    lost_connection = isinstance(error, (OperationalError, InterfaceError, PoolTimeoutError)) or (
        isinstance(error, DBAPIError) and error.connection_invalidated
    )
    if not lost_connection:
        raise error
    return error_response(
        request, 503, "database_unavailable", "The database is not answering. Try again shortly."
    )


def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    # The server prints the traceback itself; this line ties it to the request.
    logger.error("request_id=%s %s %s failed", request.state.request_id, request.method, request.url.path)
    return error_response(request, 500, "internal_error", "Something went wrong on the server.")


def first_line(error: Exception) -> str:
    """Database errors carry SQL and help links after the first line."""
    return str(error).split("\n", 1)[0]


def register_error_handlers(app: FastAPI) -> None:
    app.add_middleware(RequestIdMiddleware)
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(HTTPException, handle_http_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(DBAPIError, handle_database_error)
    app.add_exception_handler(PoolTimeoutError, handle_database_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
