import time

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from api.core.logging import clear_request_context, get_logger, new_request_id


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        rid = request.headers.get("X-Request-Id") or new_request_id()
        request.state.request_id = rid
        logger = get_logger("http")
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("request_failed", method=request.method, path=request.url.path)
            raise
        finally:
            duration_ms = (time.perf_counter() - start) * 1000
            logger.info(
                "request_handled",
                method=request.method,
                path=request.url.path,
                duration_ms=round(duration_ms, 1),
            )
            clear_request_context()
        response.headers["X-Request-Id"] = rid
        return response
