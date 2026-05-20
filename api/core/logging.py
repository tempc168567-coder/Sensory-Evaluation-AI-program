import logging
import sys
import uuid
from contextvars import ContextVar

import structlog
from structlog.contextvars import bind_contextvars, clear_contextvars

from api.core.config import get_settings

_request_id_var: ContextVar[str] = ContextVar("request_id", default="")


def configure_logging() -> None:
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level)

    processors: list = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
    ]
    if settings.log_format == "json":
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(level),
        cache_logger_on_first_use=True,
    )


def new_request_id() -> str:
    rid = uuid.uuid4().hex
    _request_id_var.set(rid)
    bind_contextvars(request_id=rid)
    return rid


def clear_request_context() -> None:
    clear_contextvars()


def get_logger(name: str = __name__) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
