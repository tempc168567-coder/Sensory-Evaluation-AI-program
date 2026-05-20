from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse


class ProblemDetail(Exception):
    """Base class for HTTP problems formatted per RFC 7807."""

    def __init__(
        self,
        *,
        status: int,
        title: str,
        detail: str | None = None,
        type_: str = "about:blank",
        errors: list[dict[str, Any]] | None = None,
    ) -> None:
        self.status = status
        self.title = title
        self.detail = detail
        self.type = type_
        self.errors = errors or []
        super().__init__(title)


class NotFound(ProblemDetail):
    def __init__(self, resource: str, id_: str | None = None) -> None:
        super().__init__(
            status=404,
            title="Not found",
            detail=f"{resource} {id_!r} not found" if id_ else f"{resource} not found",
        )


class Unauthorized(ProblemDetail):
    def __init__(self, detail: str = "Authentication required") -> None:
        super().__init__(status=401, title="Unauthorized", detail=detail)


class Forbidden(ProblemDetail):
    def __init__(self, detail: str = "Insufficient permissions") -> None:
        super().__init__(status=403, title="Forbidden", detail=detail)


class Conflict(ProblemDetail):
    def __init__(self, detail: str) -> None:
        super().__init__(status=409, title="Conflict", detail=detail)


class LockedResource(ProblemDetail):
    def __init__(self, detail: str) -> None:
        super().__init__(status=423, title="Locked", detail=detail)


class Validation(ProblemDetail):
    def __init__(self, errors: list[dict[str, Any]], detail: str = "Validation failed") -> None:
        super().__init__(status=422, title="Validation failed", detail=detail, errors=errors)


async def problem_handler(_request: Request, exc: ProblemDetail) -> JSONResponse:
    body = {
        "type": exc.type,
        "title": exc.title,
        "status": exc.status,
        "detail": exc.detail,
    }
    if exc.errors:
        body["errors"] = exc.errors
    return JSONResponse(body, status_code=exc.status, media_type="application/problem+json")
