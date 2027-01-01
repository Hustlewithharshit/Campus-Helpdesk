"""Turns every error into the same response shape: {"error": {"code", "message", "fields"}}."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.errors import ApiError, ValidationFailed
from app.schemas import ErrorBody, ErrorResponse
from app.validation import REQUIRED, is_blank

log = logging.getLogger("app.errors")

HTTP_CODES = {400: "bad_request", 404: "not_found", 405: "method_not_allowed"}


def install(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(HTTPException, _http_error)


def one_line(text: str) -> str:
    """For the log. Text from outside can contain line breaks and codes that control a terminal."""
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in text)


def error_response(error: ApiError) -> JSONResponse:
    return _response(error.status, error.code, error.message, error.fields)


def _response(
    status: int, code: str, message: str, fields: dict[str, str], headers: dict | None = None
) -> JSONResponse:
    body = ErrorResponse(error=ErrorBody(code=code, message=message, fields=fields))
    return JSONResponse(body.model_dump(), status, headers)


def _api_error(request: Request, error: ApiError) -> JSONResponse:
    level = logging.ERROR if error.status >= 500 else logging.INFO
    detail = error.log_detail or ", ".join(error.fields) or "-"
    log.log(level, "%s: %s", error.code, one_line(detail))
    return error_response(error)


def _invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    fields = {}
    for problem in error.errors():
        # The location is ("body", "title") or ("query", "status"). If the body as a whole is
        # unusable, there is no name.
        location = problem["loc"]
        if len(location) > 1 and isinstance(location[1], str):
            fields.setdefault(location[1], _explanation(problem))
    message = (
        "Please correct the highlighted fields."
        if fields
        else "The request must contain a JSON object."
    )
    return _api_error(request, ValidationFailed(message, fields))


def _explanation(problem: dict) -> str:
    kind, value = problem["type"], problem.get("input")
    if kind == "missing" or value is None or (isinstance(value, str) and is_blank(value)):
        return REQUIRED
    if kind == "enum":
        return f"Choose one of these: {problem['ctx']['expected'].replace(chr(39), '')}."
    if kind == "extra_forbidden":
        return "This field is not accepted."
    return problem["msg"]


def _http_error(request: Request, error: HTTPException) -> JSONResponse:
    code = HTTP_CODES.get(error.status_code, "http_error")
    return _response(error.status_code, code, str(error.detail), {}, error.headers)
