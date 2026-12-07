"""Domain errors, mapped to HTTP responses in one place (see `install_error_handlers`).

Responses look like `{"detail": "...", "code": "..."}`; the UI branches on `code`.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class EngineError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, detail: str, *, code: str | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        if code:
            self.code = code


class SignInRequired(EngineError):
    status, code = 401, "signin_required"


class InvalidCredentials(EngineError):
    status, code = 401, "invalid_credentials"


class Forbidden(EngineError):
    status, code = 403, "forbidden"


class NotFound(EngineError):
    status, code = 404, "not_found"


class Conflict(EngineError):
    status, code = 409, "conflict"


class Unavailable(EngineError):
    """A dependency (central server, source database) could not be reached."""

    status, code = 503, "unavailable"


def install_error_handlers(app: FastAPI) -> None:
    async def handle(_: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, EngineError)
        return JSONResponse({"detail": exc.detail, "code": exc.code}, status_code=exc.status)

    app.add_exception_handler(EngineError, handle)
