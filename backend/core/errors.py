"""업무 오류. 기능 코드는 HTTP 를 모르고 아래 오류만 던지며, 상태 코드는 이 파일이 한 번에 정한다."""

import logging
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

LOGGER = logging.getLogger(__name__)


class DomainError(Exception):
    status_code = 500
    headers: dict[str, str] | None = None

    def __init__(self, detail):
        super().__init__(detail)
        self.detail = detail


class Unauthorized(DomainError):
    status_code = 401


class Forbidden(DomainError):
    status_code = 403


class NotFound(DomainError):
    status_code = 404


class Conflict(DomainError):
    status_code = 409


class Invalid(DomainError):
    status_code = 422


class TooManyRequests(DomainError):
    status_code = 429

    def __init__(self, detail, retry_after):
        super().__init__(detail)
        self.headers = {"Retry-After": str(retry_after)}


class UpstreamInvalid(DomainError):
    status_code = 502


class Unavailable(DomainError):
    status_code = 503


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error(_, error):
        return JSONResponse(status_code=error.status_code, content={"detail": error.detail}, headers=error.headers)

    @app.exception_handler(SQLAlchemyError)
    async def database_failure(request: Request, error):
        request_id = getattr(request.state, "request_id", uuid4().hex)
        LOGGER.error("database_failed request_id=%s error_type=%s", request_id, type(error).__name__)
        return JSONResponse(status_code=503, content={"detail": "Database unavailable", "request_id": request_id})
