"""Gives every request a number, so that all its log lines can be found together.

One status change produces, for example, these lines. The number is also sent to the browser in
the header X-Request-ID. Neither the key nor the content of tickets is logged.

    INFO [3f9a1c02] app.frappe: GET /api/resource/HD Ticket/0008 200 in 12 ms
    INFO [3f9a1c02] app.frappe: PUT /api/resource/HD Ticket/0008 200 in 41 ms
    INFO [3f9a1c02] app.request: PATCH /api/tickets/0008/status 200 in 70 ms
"""

import logging
import time
from contextvars import ContextVar
from uuid import uuid4

from fastapi import FastAPI, Request

from app.error_handlers import error_response, one_line
from app.errors import ApiError

log = logging.getLogger("app.request")

_request_id: ContextVar[str] = ContextVar("request_id", default="-")
_create_record = logging.getLogRecordFactory()


def _record_with_request_id(*args, **kwargs) -> logging.LogRecord:
    record = _create_record(*args, **kwargs)
    record.request_id = _request_id.get()
    return record


def configure(level: str) -> None:
    logging.basicConfig(format="%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s")
    logging.getLogger("app").setLevel(level)


def install(app: FastAPI) -> None:
    logging.setLogRecordFactory(_record_with_request_id)

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        number = uuid4().hex[:8]
        _request_id.set(number)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            # A defect in this application. The log gets everything, the browser nothing of it.
            log.exception("Unexpected error")
            response = error_response(
                ApiError(f"Something went wrong. Please report this number: {number}.")
            )
        response.headers["X-Request-ID"] = number
        elapsed = (time.perf_counter() - started) * 1000
        path = one_line(request.url.path)
        log.info("%s %s %s in %.0f ms", request.method, path, response.status_code, elapsed)
        return response
