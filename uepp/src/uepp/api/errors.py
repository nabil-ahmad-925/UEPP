"""Error response shape: {"error": {"code": ..., "message": ...}}."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from uepp.core.errors import UEPPError
from uepp.core.logging import get_logger

log = get_logger(__name__)


def _body(status: int, code: str, message: str) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(UEPPError)
    def known(_: Request, exc: UEPPError):
        if exc.status == 500:
            log.error("%s: %s", exc.code, exc)
            return _body(exc.status, exc.code, "The server is not configured correctly")
        return _body(exc.status, exc.code, str(exc))

    @app.exception_handler(RequestValidationError)
    def invalid(_: Request, exc: RequestValidationError):
        message = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        return _body(422, "invalid_input", message)

    @app.exception_handler(Exception)
    def unexpected(_: Request, exc: Exception):
        log.exception("unhandled error")
        return _body(500, "internal_error", "Unexpected error")
