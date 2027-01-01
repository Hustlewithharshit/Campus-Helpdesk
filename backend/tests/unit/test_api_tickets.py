"""Creating, listing and reading tickets."""

import pytest

NEW = {
    "title": "VPN client closes on start",
    "description": "It worked yesterday.\nNow it does not.",
    "category": "Application Error",
    "requester_email": "asha@campus.example",
}
SUMMARY_KEYS = {
    "id",
    "title",
    "status",
    "category",
    "requester_email",
    "resolution_note",
    "created_at",
}


# Create


def test_creating_a_ticket(api, frappe):
    response = api.post("/api/tickets", json=NEW)

    assert response.status_code == 201
    assert response.headers["Location"] == "/api/tickets/0001"
    ticket = response.json()
    assert ticket["id"] == "0001"
    assert ticket["status"] == "Open"
    assert ticket["allowed_statuses"] == ["In Progress"]
    assert {key: ticket[key] for key in NEW} == NEW
    assert [method for method, _, _ in frappe.writes()] == ["POST"]


def test_a_new_ticket_is_sent_to_frappe_without_a_status(api, frappe):
    api.post("/api/tickets", json=NEW)
    _, _, body = frappe.writes()[0]
    assert set(body) == {"subject", "description", "ticket_type", "raised_by", "source"}


def test_missing_fields_are_all_named_and_nothing_is_sent(api, frappe):
    response = api.post("/api/tickets", json={})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["fields"] == dict.fromkeys(NEW, "This field is required.")
    assert frappe.requests == []


@pytest.mark.parametrize("field", list(NEW))
@pytest.mark.parametrize("value", [None, "", "   "])
def test_an_empty_field_is_refused_and_nothing_is_sent(api, frappe, field, value):
    response = api.post("/api/tickets", json={**NEW, field: value})
    assert response.status_code == 422
    assert list(response.json()["error"]["fields"]) == [field]
    assert frappe.requests == []


def test_a_malformed_address_is_refused_and_nothing_is_sent(api, frappe):
    response = api.post("/api/tickets", json={**NEW, "requester_email": "asha@campus"})
    assert response.status_code == 422
    assert "valid email address" in response.json()["error"]["fields"]["requester_email"]
    assert frappe.requests == []


def test_the_possible_categories_are_named(api):
    error = api.post("/api/tickets", json={**NEW, "category": "Plumbing"}).json()["error"]
    assert "Account Access" in error["fields"]["category"]


def test_a_status_cannot_be_given_for_a_new_ticket(api, frappe):
    response = api.post("/api/tickets", json={**NEW, "status": "Resolved"})
    assert response.status_code == 422
    assert response.json()["error"]["fields"] == {"status": "This field is not accepted."}
    assert frappe.requests == []


@pytest.mark.parametrize(
    ("body", "content_type"),
    [
        ("{not json", "application/json"),
        ("[]", "application/json"),
        ('"text"', "application/json"),
        ("", "application/json"),
        # A web page can send this type to another address without asking the browser first.
        ('{"title": "x"}', "text/plain"),
    ],
)
def test_a_body_that_is_not_a_json_object_is_refused(api, frappe, body, content_type):
    response = api.post("/api/tickets", content=body, headers={"Content-Type": content_type})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert frappe.requests == []


# List and filter


def test_tickets_are_listed_newest_first(api, frappe):
    for title in ("first", "second", "third"):
        frappe.add(subject=title)
    tickets = api.get("/api/tickets").json()
    assert [ticket["title"] for ticket in tickets] == ["third", "second", "first"]


def test_all_tickets_are_listed(api, frappe):
    # Frappe returns only 20 records unless it is asked for more.
    for _ in range(25):
        frappe.add()
    assert len(api.get("/api/tickets").json()) == 25


def test_a_listed_ticket_has_only_the_fields_needed(api, frappe):
    frappe.add()
    # Exactly what the list in React shows (TicketTable.jsx).
    assert set(api.get("/api/tickets").json()[0]) == SUMMARY_KEYS


def test_the_list_has_the_same_status_and_note_as_the_ticket(api, frappe):
    note = "<p>Reinstalled the client.</p><p>Works with 2 &lt; 3 users &amp; more.</p>"
    resolved = frappe.add(status="Resolved", resolution_details=note)
    frappe.add(status="In Progress")
    in_progress, first = api.get("/api/tickets").json()
    assert first["resolution_note"] == "Reinstalled the client.\nWorks with 2 < 3 users & more."
    assert in_progress["resolution_note"] is None
    ticket = api.get(f"/api/tickets/{resolved}").json()
    assert first == {field: ticket[field] for field in first}


def test_a_change_made_in_frappe_is_in_the_next_answer(api, frappe):
    ticket_id = frappe.add()
    assert api.get("/api/tickets").json()[0]["status"] == "Open"
    frappe.tickets[ticket_id].update(status="Resolved", resolution_details="Done")
    for answer in (api.get("/api/tickets").json()[0], api.get(f"/api/tickets/{ticket_id}").json()):
        assert (answer["status"], answer["resolution_note"]) == ("Resolved", "Done")


def test_filters_work_alone_and_together(api, frappe):
    frappe.add(subject="a", status="Open", ticket_type="Licensing")
    frappe.add(subject="b", status="In Progress", ticket_type="Licensing")
    frappe.add(subject="c", status="In Progress", ticket_type="Performance")

    def titles(**params):
        response = api.get("/api/tickets", params=params)
        assert response.status_code == 200
        return [ticket["title"] for ticket in response.json()]

    assert titles(status="In Progress") == ["c", "b"]
    assert titles(category="Licensing") == ["b", "a"]
    assert titles(status="In Progress", category="Licensing") == ["b"]
    assert titles(status="Resolved") == []


@pytest.mark.parametrize(
    ("name", "value"),
    [("status", "Done"), ("status", "open"), ("category", "Plumbing")],
)
def test_an_unknown_filter_value_is_refused_and_nothing_is_sent(api, frappe, name, value):
    response = api.get("/api/tickets", params={name: value})
    assert response.status_code == 422
    assert list(response.json()["error"]["fields"]) == [name]
    assert frappe.requests == []


def test_tickets_from_helpdesk_itself_are_listed_too(api, frappe):
    frappe.add(status="Closed", ticket_type="")
    ticket = api.get("/api/tickets").json()[0]
    assert (ticket["status"], ticket["category"]) == ("Closed", None)


# Read


def test_the_details_of_a_ticket(api, frappe):
    ticket_id = frappe.add(description="one<br>two", status="In Progress")
    response = api.get(f"/api/tickets/{ticket_id}")
    assert response.status_code == 200
    ticket = response.json()
    # Exactly these. Frappe's answer also contains an internal key and service level data.
    assert set(ticket) == SUMMARY_KEYS | {
        "description",
        "updated_at",
        "allowed_statuses",
    }
    assert ticket["description"] == "one\ntwo"
    assert ticket["resolution_note"] is None
    assert ticket["allowed_statuses"] == ["Resolved"]
    assert ticket["created_at"].endswith("+05:30")


@pytest.mark.parametrize("path", ["/api/tickets/9999", "/api/tickets/9999/history"])
def test_a_ticket_that_does_not_exist(api, path):
    response = api.get(path)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ticket_not_found"


def test_the_choices_for_forms_and_filters(api, frappe):
    options = api.get("/api/options").json()
    assert options["statuses"] == ["Open", "In Progress", "Resolved"]
    assert len(options["categories"]) == 6
    assert frappe.requests == []
