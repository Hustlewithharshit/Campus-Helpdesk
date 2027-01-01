"""Every error the API can return.

`message` and `fields` are written for the user. `log_detail` is for the log only: it can contain
technical text from Frappe, which must not reach the browser.
"""


class ApiError(Exception):
    status = 500
    code = "internal_error"

    def __init__(
        self, message: str, fields: dict[str, str] | None = None, log_detail: str | None = None
    ):
        super().__init__(message)
        self.message = message
        self.fields = fields or {}
        self.log_detail = log_detail


# The request was wrong. Nothing was sent to Frappe.


class ValidationFailed(ApiError):
    status = 422
    code = "validation_error"


class InvalidTransition(ApiError):
    status = 409
    code = "invalid_transition"


# The request was fine, but the ticket was not in the expected state.


class TicketNotFound(ApiError):
    status = 404
    code = "ticket_not_found"


class TicketChanged(ApiError):
    status = 409
    code = "ticket_changed"


# Frappe is the problem.


class FrappeFailed(ApiError):
    """Frappe answered, but with an error or with something that makes no sense."""

    status = 502
    code = "frappe_error"


class FrappeAccessDenied(ApiError):
    """Our key is wrong or its user lacks a role. An administrator has to fix this."""

    status = 502
    code = "frappe_access"


class FrappeUnavailable(ApiError):
    status = 503
    code = "frappe_unavailable"


class FrappeNotReady(ApiError):
    """Frappe runs, but the configuration that this application relies on is incomplete."""

    status = 503
    code = "frappe_not_ready"


class FrappeTimeout(ApiError):
    status = 504
    code = "frappe_timeout"


class OutcomeUnknown(ApiError):
    """A write was sent, but no answer came back. It was saved completely or not at all."""

    status = 504
    code = "outcome_unknown"
