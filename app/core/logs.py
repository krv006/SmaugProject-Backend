"""Strukturalangan JSON loglar: har bir yozuv stdout'ga bitta qator bo'lib chiqadi.

Query string, so'rov tanasi va header'lar ataylab yozilmaydi: ularda parol va token bo'lishi mumkin.
Loglarni o'qish: `python -m app.core.log_parser --help`.
"""

import json
import logging
import sys
import time
import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from datetime import UTC, datetime

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from app.core.errors import ErrorCode, error_body

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_request_logger = logging.getLogger("app.request")
# LogRecord'ning o'z atributlari; qolgan hammasi `extra=` orqali berilgan maydonlar
_RESERVED = frozenset(vars(logging.makeLogRecord({}))) | {"message", "asctime", "color_message"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if request_id := request_id_var.get():
            entry["request_id"] = request_id
        entry.update({k: v for k, v in vars(record).items() if k not in _RESERVED})
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False, default=str)


class _JsonHandler(logging.StreamHandler):
    pass


def setup_logging(level: str) -> None:
    root = logging.getLogger()
    root.setLevel(level.upper())
    # Faqat o'zimizning eski handler'imiz almashtiriladi (test va boshqa handler'larga tegilmaydi)
    for handler in [h for h in root.handlers if isinstance(h, _JsonHandler)]:
        root.removeHandler(handler)
    handler = _JsonHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)

    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    # So'rov logini o'zimiz yozamiz (uvicorn.access query string'ni ham yozadi)
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False


async def log_requests(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    request_id = uuid.uuid4().hex
    token = request_id_var.set(request_id)
    started = time.perf_counter()
    try:
        try:
            response = await call_next(request)
        except Exception:
            _request_logger.exception("unhandled_error", extra={"request_id": request_id})
            response = JSONResponse(error_body(ErrorCode.INTERNAL_ERROR, "Ichki xatolik"), status_code=500)
        response.headers["X-Request-ID"] = request_id
        _request_logger.info(
            "request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                "ip": request.client.host if request.client else None,
                "user_id": getattr(request.state, "user_id", None),
            },
        )
        return response
    finally:
        request_id_var.reset(token)
