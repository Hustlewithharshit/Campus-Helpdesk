"""The API together with the real Frappe Helpdesk."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from app.categories import Category
from app.frappe_client import FrappeClient
from app.main import create_app

STATUSES = ["Open", "In Progress", "Resolved"]
VALID = [("Open", "In Progress"), ("In Progress", "Resolved")]
INVALID = [(old, new) for old in STATUSES for new in STATUSES if (old, new) not in VALID]


def change(api, ticket_id, status, note=None):
    body = {"status": status} | ({"resolution_note": note} if note is not None else {})
    return api.patch(f"/api/tickets/{ticket_id}/status", json=body)


def history(api, ticket_id):
    response = api.get(f"/api/tickets/{ticket_id}/history")
    assert response.status_code == 200, response.text
    return [(e["from_status"], e["to_status"]) for e in response.json()]


def client_with(settings, **changes):
    values = {
        "url": str(settings.frappe_url),
        "api_key": settings.frappe_api_key.get_secret_value(),
        "api_secret": settings.frappe_api_secret.get_secret_value(),
        "timeout": settings.frappe_timeout_seconds,
        **changes,
    }
    return TestClient(create_app(FrappeClient(**values)), "http://127.0.0.1")


# Create


def test_a_ticket_is_stored_in_frappe_with_status_open(api, admin, new_ticket, settings):
    ticket_id = new_ticket("stored", category="Licensing", description="one\ntwo")
    ticket = admin.get("HD Ticket", ticket_id)
    assert ticket["subject"] == "[test] stored"
    assert ticket["description"] == "one<br>two"
    assert ticket["raised_by"] == "test@campus.example"
    assert ticket["ticket_type"] == "Licensing"
    assert (ticket["status"], ticket["status_category"]) == ("Open", "Open")
    assert ticket["source"] == "Portal"
    assert ticket["owner"] == "campus-api@campus.example"


@pytest.mark.parametrize("category", list(Category))
def test_every_category_exists_in_frappe(admin, new_ticket, category):
    ticket_id = new_ticket(category=category.value)
    assert admin.get("HD Ticket", ticket_id)["ticket_type"] == category.value


@pytest.mark.parametrize(
    "text",
    [
        "a < b & c > d",
        "List<String> fails\n\n\n  in line 4: <script>x</script>",
        "&lt; typed literally",
        "https://campus.example/?a=1&b=2",
        "ünï 🎓",
    ],
)
def test_descriptions_and_notes_are_stored_without_loss(api, new_ticket, text):
    ticket_id = new_ticket(description=text, status="In Progress")
    assert change(api, ticket_id, "Resolved", text).status_code == 200
    ticket = api.get(f"/api/tickets/{ticket_id}").json()
    assert (ticket["description"], ticket["resolution_note"]) == (text, text)
    entries = api.get(f"/api/tickets/{ticket_id}/history").json()
    assert entries[-1]["resolution_note"] == text


@pytest.mark.parametrize("title", ["a < b", "if a<b then", "R&D 'x' \"y\"", "ünï 🎓", "x" * 133])
def test_titles_are_stored_without_loss(api, new_ticket, title):
    ticket_id = new_ticket(title)
    assert api.get(f"/api/tickets/{ticket_id}").json()["title"] == f"[test] {title}"


# List


def test_newest_first_and_both_filters(api, new_ticket):
    old = new_ticket("old", category="Performance")
    middle = new_ticket("middle", category="Licensing", status="In Progress")
    new = new_ticket("new", category="Performance", status="In Progress")

    def ids(**params):
        tickets = api.get("/api/tickets", params=params).json()
        return [ticket["id"] for ticket in tickets if ticket["id"] in (old, middle, new)]

    assert ids() == [new, middle, old]
    assert ids(status="In Progress") == [new, middle]
    assert ids(category="Performance") == [new, old]
    assert ids(status="In Progress", category="Performance") == [new]
    assert ids(status="Resolved") == []


def test_the_list_contains_every_ticket_in_the_database(api, new_ticket, database):
    new_ticket()
    stored = database.run("SELECT name FROM `tabHD Ticket` ORDER BY creation DESC, name DESC")
    assert len(stored) > 20  # Frappe returns only 20 records unless it is asked for more
    assert [ticket["id"] for ticket in api.get("/api/tickets").json()] == [
        name for (name,) in stored
    ]


def test_the_order_is_that_of_creation_and_not_of_the_last_change(api, new_ticket):
    first, second = new_ticket("first"), new_ticket("second")
    change(api, first, "In Progress")
    ids = [ticket["id"] for ticket in api.get("/api/tickets").json()]
    assert ids.index(second) < ids.index(first)


# Workflow and history


def test_the_workflow_and_its_history_as_stored_in_frappe(api, new_ticket, stored, database):
    ticket_id = new_ticket("workflow")
    assert stored(ticket_id) == ("Open", None, [])
    assert change(api, ticket_id, "In Progress").json()["status"] == "In Progress"
    assert stored(ticket_id) == ("In Progress", None, [("Open", "In Progress")])
    assert change(api, ticket_id, "Resolved", "Reinstalled").json()["status"] == "Resolved"
    assert stored(ticket_id) == (
        "Resolved",
        "Reinstalled",
        [("Open", "In Progress"), ("In Progress", "Resolved")],
    )

    items = api.get(f"/api/tickets/{ticket_id}/history").json()
    assert [(e["from_status"], e["to_status"]) for e in items] == stored(ticket_id).changes
    assert [e["resolution_note"] for e in items] == [None, "Reinstalled"]
    times = database.run(
        "SELECT creation FROM tabVersion WHERE ref_doctype = 'HD Ticket' "
        f"AND docname = '{ticket_id}' AND data LIKE '%\"status\"%' ORDER BY creation"
    )
    for entry, (saved_at,) in zip(items, times, strict=True):
        shown = datetime.fromisoformat(entry["changed_at"])
        assert shown.replace(tzinfo=None) == datetime.fromisoformat(saved_at)
        assert abs(time.time() - shown.timestamp()) < 60  # so the offset is right as well


@pytest.mark.parametrize(("current", "target"), INVALID)
def test_invalid_transitions_change_nothing_in_frappe(api, new_ticket, stored, current, target):
    ticket_id = new_ticket(status=current)
    before = stored(ticket_id)
    response = change(api, ticket_id, target, "note" if target == "Resolved" else None)
    assert response.status_code == 409
    assert stored(ticket_id) == before


@pytest.mark.parametrize("note", [None, "", " \n "])
def test_a_blank_note_changes_nothing_in_frappe(api, new_ticket, stored, note):
    ticket_id = new_ticket(status="In Progress")
    before = stored(ticket_id)
    assert change(api, ticket_id, "Resolved", note).status_code == 422
    assert stored(ticket_id) == before


def test_history_stays_complete_after_many_other_changes(api, admin, new_ticket):
    ticket_id = new_ticket(status="In Progress")
    for priority in ["Low", "High"] * 6:
        admin.update("HD Ticket", ticket_id, {"priority": priority})
    assert history(api, ticket_id) == [("Open", "In Progress")]


def test_a_change_made_in_helpdesk_is_shown(api, admin, new_ticket):
    ticket_id = new_ticket()
    admin.update("HD Ticket", ticket_id, {"status": "In Progress"})
    assert history(api, ticket_id) == [("Open", "In Progress")]
    assert api.get(f"/api/tickets/{ticket_id}").json()["allowed_statuses"] == ["Resolved"]


def test_history_does_not_depend_on_the_running_api(api, settings, new_ticket):
    ticket_id = new_ticket(status="Resolved")
    with client_with(settings) as another:
        assert history(another, ticket_id) == [("Open", "In Progress"), ("In Progress", "Resolved")]


# Consistency of status and history


def test_of_simultaneous_changes_exactly_one_is_saved(api, new_ticket, stored):
    ticket_id = new_ticket()
    with ThreadPoolExecutor(6) as pool:
        answers = list(pool.map(lambda _: change(api, ticket_id, "In Progress"), range(6)))
    codes = sorted(answer.status_code for answer in answers)
    assert codes == [200, 409, 409, 409, 409, 409]
    assert stored(ticket_id) == ("In Progress", None, [("Open", "In Progress")])


@pytest.mark.parametrize(("table", "event"), [("tabVersion", "INSERT"), ("tabHD Ticket", "UPDATE")])
def test_if_one_of_the_two_writes_fails_neither_is_saved(
    api, new_ticket, stored, database, caplog, table, event
):
    ticket_id = new_ticket(status="In Progress")
    before = stored(ticket_id)
    with database.fault(table, event), caplog.at_level(logging.INFO, "app"):
        response = change(api, ticket_id, "Resolved", "Done")
    # Refused for the intended reason and not by chance for another one.
    assert "fault injected by a test" in caplog.text
    assert (response.status_code, response.json()["error"]["code"]) == (502, "frappe_error")
    assert "injected" not in response.text
    assert stored(ticket_id) == before

    assert change(api, ticket_id, "Resolved", "Done").status_code == 200
    assert history(api, ticket_id) == [("Open", "In Progress"), ("In Progress", "Resolved")]


def test_after_a_timeout_status_and_history_still_agree(settings, new_ticket, stored, database):
    ticket_id = new_ticket()
    hold_the_ticket = (
        f"START TRANSACTION; SELECT name FROM `tabHD Ticket` WHERE name = '{ticket_id}' "
        "FOR UPDATE; DO SLEEP(4); ROLLBACK;"
    )
    with ThreadPoolExecutor(1) as background, client_with(settings, timeout=1.5) as impatient:
        lock = background.submit(database.run, hold_the_ticket)
        time.sleep(1)
        response = change(impatient, ticket_id, "In Progress")
        lock.result()
    assert (response.status_code, response.json()["error"]["code"]) == (504, "outcome_unknown")

    # Frappe finishes on its own once the ticket is free. Whatever the outcome, both agree.
    time.sleep(3)
    assert stored(ticket_id) in [
        ("Open", None, []),
        ("In Progress", None, [("Open", "In Progress")]),
    ]


def test_no_status_changes_while_change_tracking_is_off(api, admin, new_ticket, stored):
    ticket_id = new_ticket()
    before = stored(ticket_id)
    setting = admin.create(
        "Property Setter",
        {
            "doctype_or_field": "DocType",
            "doc_type": "HD Ticket",
            "property": "track_changes",
            "property_type": "Check",
            "value": "0",
        },
    )
    try:
        response = change(api, ticket_id, "In Progress")
    finally:
        admin.request("DELETE", f"/api/resource/Property Setter/{setting['name']}")
    assert (response.status_code, response.json()["error"]["code"]) == (503, "frappe_not_ready")
    assert stored(ticket_id) == before
    assert change(api, ticket_id, "In Progress").status_code == 200


def test_a_failed_creation_leaves_no_partial_ticket(api, admin, database, caplog):
    # Helpdesk writes the ticket first and then its first message, in the same transaction.
    ticket = {
        "title": "[test] never stored",
        "description": "text",
        "category": "Performance",
        "requester_email": "test@campus.example",
    }
    with database.fault("tabCommunication", "INSERT"), caplog.at_level(logging.INFO, "app"):
        response = api.post("/api/tickets", json=ticket)
    assert "fault injected by a test" in caplog.text
    assert (response.status_code, response.json()["error"]["code"]) == (502, "frappe_error")
    assert admin.list("HD Ticket", ["name"], [["subject", "=", ticket["title"]]]) == []


def test_a_new_ticket_never_gets_the_number_of_a_deleted_one(api, admin, new_ticket):
    # With Helpdesk's own numbering it does. Frappe deletes the old history later, by number, and
    # would then delete the history of the new ticket as well.
    deleted = new_ticket(status="In Progress")
    admin.call("helpdesk.api.ticket.delete_ticket", name=deleted)
    ticket_id = new_ticket("next")
    assert int(ticket_id) > int(deleted)
    assert history(api, ticket_id) == []


def test_a_note_entered_in_helpdesk_before_is_not_overwritten(api, admin, new_ticket, stored):
    ticket_id = new_ticket(status="In Progress")
    admin.update("HD Ticket", ticket_id, {"resolution_details": "Reinstalled"})
    response = change(api, ticket_id, "Resolved", "Another note")
    assert response.status_code == 422
    assert "cannot be changed" in response.json()["error"]["fields"]["resolution_note"]
    assert stored(ticket_id)[:2] == ("In Progress", "Reinstalled")


def test_there_is_no_way_around_the_workflow(api, new_ticket, stored, settings):
    ticket_id = new_ticket()
    forbidden = {"status": "Resolved", "resolution_details": "x"}
    # The API has only one operation that changes a ticket.
    for method in ("PUT", "PATCH", "POST", "DELETE"):
        response = api.request(method, f"/api/tickets/{ticket_id}", json=forbidden)
        assert response.status_code == 405
    # Without the key, which the browser never has, Frappe refuses as well.
    address = f"{settings.frappe_url}api/resource/HD Ticket/{ticket_id}"
    assert httpx.put(address, json=forbidden, trust_env=False).status_code in (401, 403)
    assert stored(ticket_id) == ("Open", None, [])


# Connection problems. Each one is checked with a write, and nothing may have been stored.


@pytest.mark.parametrize(
    ("changes", "status", "code"),
    [
        ({"api_secret": "wrong"}, 502, "frappe_access"),
        ({"url": "http://127.0.0.1:9"}, 503, "frappe_unavailable"),
    ],
)
def test_without_access_to_frappe_nothing_is_stored(
    settings, new_ticket, stored, changes, status, code
):
    ticket_id = new_ticket(status="In Progress")
    before = stored(ticket_id)
    with client_with(settings, **changes) as client:
        answers = [
            client.get("/api/tickets"),
            change(client, ticket_id, "Resolved", "Done"),
        ]
    for answer in answers:
        assert (answer.status_code, answer.json()["error"]["code"]) == (status, code)
    assert stored(ticket_id) == before


def test_a_missing_ticket_is_reported_and_nothing_is_stored_for_it(api, stored):
    answers = [
        api.get("/api/tickets/999999"),
        api.get("/api/tickets/999999/history"),
        change(api, "999999", "In Progress"),
    ]
    assert [answer.status_code for answer in answers] == [404, 404, 404]
    assert stored("999999") == (None, None, [])


def test_a_forced_fault_ends_by_itself(api, new_ticket, database):
    """If a test or the demonstration is killed, the application must not stay broken."""
    ticket_id = new_ticket()
    path, change = f"/api/tickets/{ticket_id}/status", {"status": "In Progress"}
    resolve = {"status": "Resolved", "resolution_note": "Done by a test"}
    fault = database.fault("tabVersion", "INSERT", seconds=2)
    fault.__enter__()  # and never __exit__, as after a power cut
    assert api.patch(path, json=change).status_code == 502
    time.sleep(3)
    assert api.patch(path, json=change).status_code == 200
    # The rest of the old fault does not stand in the way of a new one, and is gone afterwards.
    with database.fault("tabVersion", "INSERT"):
        assert api.patch(path, json=resolve).status_code == 502
    assert database.run("SHOW TRIGGERS LIKE 'tabVersion'") == []
