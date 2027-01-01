"""Talks to Frappe's REST API. The only place that uses the key.

It turns everything that can go wrong into one of the errors in `app.errors`. The important
distinction is whether a write may have been saved. If Frappe clearly refused it, nothing was. If
no clear answer arrived, nobody knows, and the user must be told so.
"""

import json
import logging
import time
from typing import Any
from urllib.parse import quote

import httpx

from app import errors

log = logging.getLogger("app.frappe")

TICKET = "HD Ticket"


class FrappeClient:
    def __init__(
        self,
        url: str,
        api_key: str,
        api_secret: str,
        timeout: float,
        transport: httpx.BaseTransport | None = None,
    ):
        self._http = httpx.Client(
            base_url=url.rstrip("/"),
            headers={
                "Authorization": f"token {api_key}:{api_secret}",
                "Accept": "application/json",
            },
            timeout=timeout,
            # A kept connection can be closed by Frappe just when a write is sent on it. That
            # would look like an unknown outcome. A new local connection costs almost nothing.
            limits=httpx.Limits(max_keepalive_connections=0),
            # Never send the key through a proxy that happens to be configured on the computer.
            trust_env=False,
            transport=transport,
        )

    def close(self) -> None:
        self._http.close()

    # Tickets

    def create_ticket(self, values: dict) -> dict:
        return self._request("POST", f"/api/resource/{TICKET}", body=values)

    def get_ticket(self, ticket_id: str) -> dict:
        return self._request("GET", _ticket_path(ticket_id))

    def update_ticket(self, ticket_id: str, values: dict) -> dict:
        """One request, so Frappe saves the ticket and its history record together or not at all."""
        return self._request("PUT", _ticket_path(ticket_id), body=values)

    def list_tickets(self, fields: list[str], filters: list[list], order_by: str) -> list[dict]:
        return self._list(TICKET, fields, filters, order_by)

    def list_ticket_versions(self, ticket_id: str) -> list[dict]:
        """All change records of a ticket, oldest first."""
        filters = [["ref_doctype", "=", TICKET], ["docname", "=", ticket_id]]
        return self._list("Version", ["data", "creation", "owner"], filters, "creation asc")

    # Site

    def ticket_definition(self) -> dict:
        """The HD Ticket DocType as installed, including changes made on this site."""
        return self._request("GET", f"/api/v2/doctype/{TICKET}/meta")

    def time_zone(self) -> Any:
        path = "/api/method/frappe.client.get_time_zone"
        return self._request("GET", path, key="message", expect=object)

    def _list(
        self, doctype: str, fields: list[str], filters: list[list], order_by: str
    ) -> list[dict]:
        params = {
            "fields": json.dumps(fields),
            "filters": json.dumps(filters),
            "order_by": order_by,
            "limit_page_length": "0",  # all records, otherwise Frappe returns only 20
        }
        return self._request("GET", f"/api/resource/{doctype}", params=params, expect=list)

    def _request(
        self,
        method: str,
        path: str,
        *,
        expect: type = dict,
        key: str = "data",
        params: dict[str, str] | None = None,
        body: dict | None = None,
    ) -> Any:
        writing = method != "GET"
        started = time.perf_counter()
        try:
            response = self._http.request(method, path, params=params, json=body)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as error:
            raise errors.FrappeUnavailable(
                "The ticket system is not reachable."
                + (" Nothing was saved." if writing else "")
                + " Try again later.",
                log_detail=f"{method} {path}: {type(error).__name__}: {error}",
            ) from error
        except httpx.RequestError as error:
            raise _no_answer(error, writing, f"{method} {path}") from error

        elapsed = (time.perf_counter() - started) * 1000
        log.info("%s %s %s in %.0f ms", method, path, response.status_code, elapsed)
        return _result(response, writing, key, expect)


def _ticket_path(ticket_id: str) -> str:
    # Quoted completely, so that an ID such as "../User/x" stays an ID.
    return f"/api/resource/{TICKET}/{quote(ticket_id, safe='')}"


def _no_answer(error: httpx.RequestError, writing: bool, request: str) -> errors.ApiError:
    detail = f"{request}: {type(error).__name__}: {error}"
    if writing:
        return _outcome_unknown(detail)
    if isinstance(error, httpx.TimeoutException):
        return errors.FrappeTimeout(
            "The ticket system took too long to answer. Try again.", log_detail=detail
        )
    return errors.FrappeUnavailable(
        "The connection to the ticket system was interrupted. Try again.", log_detail=detail
    )


def _result(response: httpx.Response, writing: bool, key: str, expect: type) -> Any:
    try:
        body = response.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        body = {}

    if response.is_success:
        result = body.get(key)
        if body and isinstance(result, expect):
            return result
        detail = f"status {response.status_code} without usable '{key}'"
        raise _outcome_unknown(detail) if writing else _failed(writing, detail)

    status = response.status_code
    kind = body.get("exc_type")
    detail = f"status {status}, {kind}: {str(body.get('exception') or '')[:500]}"

    if kind == "ServerScriptNotEnabled":
        # The workflow rules in Frappe are a Server Script. If its setting for scripts is off,
        # Frappe refuses every save of a ticket.
        raise errors.FrappeNotReady(
            "The ticket system is not set up completely. Nothing was saved. "
            "Please inform the administrator.",
            log_detail=f"{detail}. Run: python3 frappe/verify.py",
        )
    if status in (401, 403):
        raise errors.FrappeAccessDenied(
            "This application is not allowed to use the ticket system. "
            "Please inform the administrator.",
            log_detail=f"{detail}. Run: python3 frappe/configure.py",
        )
    if kind == "TimestampMismatchError":
        raise errors.TicketChanged(
            "Someone else changed this ticket in the meantime. Reload it and try again.",
            log_detail=detail,
        )
    if status == 404 and f"/{quote(TICKET)}/".encode() in response.request.url.raw_path:
        raise errors.TicketNotFound("This ticket does not exist.", log_detail=detail)
    if writing and status >= 500 and not kind:
        # Not Frappe's own error report, but for example a proxy that lost the connection.
        raise _outcome_unknown(detail)
    raise _failed(writing, detail)


def _failed(writing: bool, detail: str) -> errors.FrappeFailed:
    message = "The ticket system reported an error."
    message += " Nothing was saved. Try again." if writing else " Try again."
    return errors.FrappeFailed(message, log_detail=detail)


def _outcome_unknown(detail: str) -> errors.OutcomeUnknown:
    return errors.OutcomeUnknown(
        "The ticket system did not confirm the change. It may have been saved, so check before you "
        "try again.",
        log_detail=detail,
    )
