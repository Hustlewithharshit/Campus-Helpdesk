"""How the client behaves when Frappe answers, refuses, breaks or disappears.

The real client runs here. Only the network below it is replaced.
"""

import json
import logging

import httpx
import pytest

from app import errors
from app.frappe_client import FrappeClient

# What Frappe really sends, shortened. Recorded from the installed site.
MISMATCH = {
    "exc_type": "TimestampMismatchError",
    "exception": "frappe.exceptions.TimestampMismatchError: Error: 0006 has been modified",
}
DATABASE_ERROR = {
    "exc_type": "OperationalError",
    "exception": "MySQLdb.OperationalError: (1644, 'injected fault')",
    "exc": '["Traceback (most recent call last): apps/frappe/frappe/app.py"]',
}


def client(answer):
    """A client whose requests are answered by `answer`: a response, an exception or a function."""

    def handle(request):
        result = answer(request) if callable(answer) and not isinstance(answer, type) else answer
        if isinstance(result, Exception):
            raise result
        return result

    return FrappeClient(
        "http://frappe.example:8000", "the-key", "the-secret", 5, httpx.MockTransport(handle)
    )


def reply(status, body):
    return httpx.Response(status, json=body)


def read(frappe):
    return frappe.get_ticket("0008")


def write(frappe):
    return frappe.update_ticket("0008", {"status": "In Progress"})


def test_a_ticket_is_read_with_the_key_of_the_api_user():
    seen = []

    def answer(request):
        seen.append(request)
        return reply(200, {"data": {"name": "0008"}})

    assert read(client(answer)) == {"name": "0008"}
    assert seen[0].method == "GET"
    assert seen[0].url.raw_path == b"/api/resource/HD%20Ticket/0008"
    assert seen[0].headers["Authorization"] == "token the-key:the-secret"


def test_a_write_is_one_single_put_request():
    seen = []

    def answer(request):
        seen.append((request.method, json.loads(request.content)))
        return reply(200, {"data": {"name": "0008", "status": "In Progress"}})

    write(client(answer))
    assert seen == [("PUT", {"status": "In Progress"})]


def test_an_id_cannot_leave_the_ticket_address():
    seen = []

    def answer(request):
        seen.append(request.url.raw_path)
        return reply(404, {"exc_type": "DoesNotExistError"})

    with pytest.raises(errors.TicketNotFound):
        client(answer).get_ticket("../User/Administrator")
    assert seen == [b"/api/resource/HD%20Ticket/..%2FUser%2FAdministrator"]


@pytest.mark.parametrize("action", [read, write])
@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (reply(401, {"exc_type": "AuthenticationError"}), errors.FrappeAccessDenied),
        (reply(403, {"exc_type": "PermissionError"}), errors.FrappeAccessDenied),
        (reply(404, {"exc_type": "DoesNotExistError"}), errors.TicketNotFound),
        (reply(417, {"exc_type": "MandatoryError"}), errors.FrappeFailed),
        (reply(500, DATABASE_ERROR), errors.FrappeFailed),
        (httpx.Response(302, headers={"Location": "http://evil.example"}), errors.FrappeFailed),
        (httpx.ConnectError("refused"), errors.FrappeUnavailable),
        (httpx.ConnectTimeout("slow"), errors.FrappeUnavailable),
    ],
)
def test_failures_that_mean_the_same_for_reading_and_writing(action, answer, expected):
    with pytest.raises(expected):
        action(client(answer))


# After a write was sent, only a clear answer tells whether it was saved.
@pytest.mark.parametrize(
    ("answer", "when_reading"),
    [
        (httpx.ReadTimeout("slow"), errors.FrappeTimeout),
        (httpx.RemoteProtocolError("closed"), errors.FrappeUnavailable),
        (httpx.ReadError("reset"), errors.FrappeUnavailable),
        (httpx.Response(200, text="<html>Login</html>"), errors.FrappeFailed),
        (httpx.Response(200, text=""), errors.FrappeFailed),
        (reply(200, ["a list"]), errors.FrappeFailed),
        (reply(200, {"message": "no data"}), errors.FrappeFailed),
        (reply(200, {"data": "not an object"}), errors.FrappeFailed),
        (httpx.Response(502, text="<html>Bad Gateway</html>"), errors.FrappeFailed),
    ],
)
def test_an_unclear_answer_to_a_write_is_reported_as_unknown(answer, when_reading):
    with pytest.raises(when_reading):
        read(client(answer))
    with pytest.raises(errors.OutcomeUnknown):
        write(client(answer))


def test_rules_that_frappe_cannot_run_are_not_reported_as_a_refused_key():
    # The rules are stored in Frappe, but its setting for scripts was switched off later.
    answer = reply(403, {"exc_type": "ServerScriptNotEnabled"})
    with pytest.raises(errors.FrappeNotReady, match="Nothing was saved") as error:
        write(client(answer))
    assert "frappe/verify.py" in error.value.log_detail


def test_a_ticket_changed_by_someone_else_is_reported_as_such():
    with pytest.raises(errors.TicketChanged):
        write(client(reply(417, MISMATCH)))


def test_a_missing_method_is_not_reported_as_a_missing_ticket():
    with pytest.raises(errors.FrappeFailed):
        client(reply(404, {"exc_type": "DoesNotExistError"})).time_zone()


def test_technical_text_from_frappe_goes_to_the_log_and_not_to_the_user():
    with pytest.raises(errors.FrappeFailed) as error:
        write(client(reply(500, DATABASE_ERROR)))
    assert "injected fault" in error.value.log_detail
    assert "injected" not in error.value.message
    assert "Traceback" not in error.value.message


def test_a_failed_write_says_that_nothing_was_saved():
    with pytest.raises(errors.FrappeFailed, match="Nothing was saved"):
        write(client(reply(500, DATABASE_ERROR)))


def test_only_a_write_says_that_nothing_was_saved():
    broken = client(httpx.ConnectError("refused"))
    with pytest.raises(errors.FrappeUnavailable) as reading:
        read(broken)
    with pytest.raises(errors.FrappeUnavailable, match="Nothing was saved"):
        write(broken)
    assert "saved" not in reading.value.message


@pytest.mark.parametrize("body", [{"errors": "text"}, {"errors": []}, {"exc_type": None}, "text"])
def test_an_error_answer_in_an_unknown_form_is_still_an_error_answer(body):
    with pytest.raises(errors.FrappeFailed):
        read(client(reply(500, body)))


def test_calls_are_logged_without_key_or_content(caplog):
    caplog.set_level(logging.DEBUG)
    write(client(reply(200, {"data": {"name": "0008", "subject": "private text"}})))
    assert "PUT /api/resource/HD Ticket/0008 200" in caplog.text
    for secret in ("the-key", "the-secret", "private text"):
        assert secret not in caplog.text
