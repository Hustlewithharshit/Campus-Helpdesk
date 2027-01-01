"""What the browser sees when something goes wrong, and what goes into the log."""

import json
import logging

import httpx
import pytest

SHAPE = {"code", "message", "fields"}
FRAPPE_ERROR = {
    "exc_type": "OperationalError",
    "exception": "MySQLdb.OperationalError: (1644, 'internal detail')",
}


def error_of(response):
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == SHAPE
    assert body["error"]["message"]
    return body["error"]


@pytest.mark.parametrize(
    ("failure", "status", "code"),
    [
        (httpx.ConnectError("refused"), 503, "frappe_unavailable"),
        (httpx.ReadTimeout("slow"), 504, "frappe_timeout"),
        (httpx.Response(401, json={"exc_type": "AuthenticationError"}), 502, "frappe_access"),
        (httpx.Response(403, json={"exc_type": "PermissionError"}), 502, "frappe_access"),
        (httpx.Response(500, json=FRAPPE_ERROR), 502, "frappe_error"),
        (httpx.Response(200, text="<html>internal detail</html>"), 502, "frappe_error"),
    ],
)
@pytest.mark.parametrize("path", ["/api/tickets", "/api/tickets/0001", "/api/tickets/0001/history"])
def test_problems_while_reading(api, frappe, path, failure, status, code):
    frappe.add()
    frappe.failures["GET"] = failure
    response = api.get(path)
    assert (response.status_code, error_of(response)["code"]) == (status, code)
    assert "internal detail" not in response.text


@pytest.mark.parametrize(
    ("failure", "status", "code"),
    [
        (httpx.ConnectError("refused"), 503, "frappe_unavailable"),
        (httpx.ReadTimeout("slow"), 504, "outcome_unknown"),
        (httpx.Response(500, json=FRAPPE_ERROR), 502, "frappe_error"),
    ],
)
def test_problems_while_writing(api, frappe, failure, status, code):
    ticket_id = frappe.add()
    frappe.failures["PUT"] = failure
    response = api.patch(f"/api/tickets/{ticket_id}/status", json={"status": "In Progress"})
    assert (response.status_code, error_of(response)["code"]) == (status, code)


@pytest.mark.parametrize(
    "answer",
    [httpx.ReadTimeout("slow"), httpx.Response(200, json={"data": {"name": "0001"}})],
    ids=["no answer", "an answer without the expected fields"],
)
def test_a_new_ticket_that_was_not_confirmed_is_reported_as_unknown(api, frappe, answer):
    frappe.failures["POST"] = answer
    ticket = {
        "title": "x",
        "description": "y",
        "category": "Performance",
        "requester_email": "asha@campus.example",
    }
    response = api.post("/api/tickets", json=ticket)
    assert (response.status_code, error_of(response)["code"]) == (504, "outcome_unknown")
    # Reloading the page would throw away what is in the form.
    assert "reload" not in error_of(response)["message"].lower()


def test_an_unexpected_defect_is_logged_but_not_shown(api, frappe, caplog):
    frappe.failures["GET"] = RuntimeError("internal detail")
    response = api.get("/api/tickets")
    assert response.status_code == 500
    assert error_of(response)["code"] == "internal_error"
    assert "internal detail" not in response.text
    assert "internal detail" in caplog.text


def test_unknown_addresses_and_methods_use_the_same_shape(api):
    unknown, method = api.get("/api/nothing"), api.delete("/api/tickets/0001")
    assert (unknown.status_code, error_of(unknown)["code"]) == (404, "not_found")
    assert (method.status_code, error_of(method)["code"]) == (405, "method_not_allowed")


def test_the_reason_from_frappe_is_logged_with_the_request_number(api, frappe, caplog):
    frappe.failures["GET"] = httpx.Response(500, json=FRAPPE_ERROR)
    response = api.get("/api/tickets")
    number = response.headers["X-Request-ID"]
    assert "internal detail" in caplog.text
    assert {record.request_id for record in caplog.records if record.name.startswith("app")} == {
        number
    }


def test_a_refused_transition_is_logged_with_both_statuses(api, frappe, caplog):
    caplog.set_level(logging.INFO)
    api.patch(f"/api/tickets/{frappe.add()}/status", json={"status": "Resolved"})
    assert "invalid_transition: Open -> Resolved" in caplog.text


def test_the_log_contains_neither_key_nor_personal_data(api, frappe, caplog):
    caplog.set_level(logging.DEBUG)
    ticket = {
        "title": "private title",
        "description": "private description",
        "category": "Performance",
        "requester_email": "asha@campus.example",
    }
    ticket_id = api.post("/api/tickets", json=ticket).json()["id"]
    api.post("/api/tickets", json={**ticket, "requester_email": "private@"})
    api.get(f"/api/tickets/{ticket_id}")
    messages = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("app"))
    assert "POST /api/tickets 201" in messages
    for private in ("the-key", "the-secret", "private", "asha@"):
        assert private not in messages


# Documentation


def test_a_site_without_a_time_zone_is_reported(api, frappe):
    # Without it, the times of tickets would be guessed.
    frappe.add()
    frappe.time_zone = None
    response = api.get("/api/tickets/0001")
    assert (response.status_code, error_of(response)["code"]) == (503, "frappe_not_ready")


def test_the_documentation_lists_exactly_these_operations(api):
    paths = api.get("/api/openapi.json").json()["paths"]
    operations = {
        f"{method.upper()} {path}" for path, methods in paths.items() for method in methods
    }
    assert operations == {
        "POST /api/tickets",
        "GET /api/tickets",
        "GET /api/tickets/{ticket_id}",
        "GET /api/tickets/{ticket_id}/history",
        "PATCH /api/tickets/{ticket_id}/status",
        "GET /api/options",
    }
    assert api.get("/api/docs").status_code == 200


def test_the_documented_errors_have_the_real_shape(api):
    document = api.get("/api/openapi.json").json()
    responses = document["paths"]["/api/tickets"]["post"]["responses"]
    assert responses["422"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/ErrorResponse"
    )
    assert "HTTPValidationError" not in document["components"]["schemas"]


@pytest.mark.parametrize("field", ["title", "description", "requester_email"])
def test_half_a_character_is_refused_instead_of_causing_a_defect(api, frappe, field):
    # JavaScript cuts an emoji in two when text is shortened. No UTF-8 exists for one half.
    ticket = {
        "title": "x",
        "description": "y",
        "category": "Performance",
        "requester_email": "asha@campus.example",
        field: "a\ud83d@campus.example",
    }
    response = api.post(
        "/api/tickets", content=json.dumps(ticket), headers={"Content-Type": "application/json"}
    )
    assert (response.status_code, list(error_of(response)["fields"])) == (422, [field])
    assert frappe.writes() == []


def test_half_a_character_in_a_note_is_refused(api, frappe):
    body = json.dumps({"status": "Resolved", "resolution_note": "a\ud83d"})
    path = f"/api/tickets/{frappe.add(status='In Progress')}/status"
    response = api.patch(path, content=body, headers={"Content-Type": "application/json"})
    assert (response.status_code, list(error_of(response)["fields"])) == (422, ["resolution_note"])


@pytest.mark.parametrize(
    "send",
    [
        lambda api: api.post("/api/tickets", json={"x\nERROR forged": 1, "\x1b[31mred": 1}),
        lambda api: api.get("/api/x%0AERROR%20forged%1B[31mred"),
    ],
    ids=["field name", "address"],
)
def test_a_request_cannot_write_its_own_lines_into_the_log(api, caplog, send):
    caplog.set_level(logging.INFO)
    send(api)
    written = [record.getMessage() for record in caplog.records if record.name.startswith("app")]
    assert written
    assert not [line for line in written if "\n" in line or "\x1b" in line]


@pytest.mark.parametrize("host", ["127.0.0.1:8001", "localhost:8001"])
def test_answers_under_the_names_of_this_computer(api, host):
    assert api.get("/api/options", headers={"Host": host}).status_code == 200


def test_refuses_a_foreign_host_name(api, frappe):
    # A website can point its own name to 127.0.0.1. The browser would then let it read tickets.
    for method, path in (("GET", "/api/tickets"), ("POST", "/api/tickets")):
        response = api.request(method, path, headers={"Host": "evil.example:8001"}, json={})
        assert response.status_code == 400
    assert frappe.requests == []


def test_sends_no_permission_for_other_origins(api):
    response = api.get("/api/options", headers={"Origin": "http://evil.example"})
    assert not [name for name in response.headers if name.startswith("access-control")]
