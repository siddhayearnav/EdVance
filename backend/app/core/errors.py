from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, IntegrityError


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class BadRequest(AppError):
    status_code, code = 400, "bad_request"


class Unauthorized(AppError):
    status_code, code = 401, "unauthorized"


class Forbidden(AppError):
    status_code, code = 403, "forbidden"


class NotFound(AppError):
    status_code, code = 404, "not_found"


class Conflict(AppError):
    status_code, code = 409, "conflict"


class PayloadTooLarge(AppError):
    status_code, code = 413, "payload_too_large"


class UnsupportedMedia(AppError):
    status_code, code = 415, "unsupported_media_type"


class TooManyRequests(AppError):
    status_code, code = 429, "too_many_requests"


class Unprocessable(AppError):
    status_code, code = 422, "unprocessable"


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code, content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}})

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError):
        errors = []
        for e in exc.errors():
            loc = ".".join(str(p) for p in e.get("loc", []) if p not in ("body", "query", "path"))
            errors.append({"field": loc, "message": e.get("msg")})
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "validation_error", "message": "Some fields are invalid", "details": {"fields": errors}}},
        )

    @app.exception_handler(DataError)
    async def data_handler(_: Request, exc: DataError):
        # e.g. a number too large for its column, or a NUL character in text
        return JSONResponse(status_code=422, content={"error": {"code": "validation_error", "message": "Some values are not valid", "details": {}}})

    @app.exception_handler(IntegrityError)
    async def integrity_handler(_: Request, exc: IntegrityError):
        return JSONResponse(status_code=409, content={"error": {"code": "conflict", "message": "The request conflicts with existing data", "details": {}}})
