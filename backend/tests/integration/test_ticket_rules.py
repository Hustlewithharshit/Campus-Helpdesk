"""The workflow rules inside the real Frappe, for changes that do not pass through the Python API.

The Administrator changes tickets here in the ways that Frappe's own pages use.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import datetime

import pytest

from frappe_rest import FrappeError

NOTE = "<p>Reinstalled the client</p>"
WORKFLOW = [("Open", "In Progress"), ("In Progress", "Resolved")]
STATUSES = ["Open", "In Progress", "Resolved", "Replied", "Closed"]
INVALID = [
    (old, new)
    for old in STATUSES[:3]
    for new in STATUSES
    if old != new and (old, new) not in WORKFLOW
]


def on_the_helpdesk_page(admin, ticket_id, values):
    """What http://helpdesk.localhost:8000/helpdesk sends when an agent changes a ticket."""
    admin.call("frappe.client.set_value", doctype="HD Ticket", name=ticket_id, fieldname=values)


def in_the_detailed_form(admin, ticket_id, values):
    """What the Save button at /app/hd-ticket sends: the complete ticket."""
    ticket = {**admin.get("HD Ticket", ticket_id), **values}
    admin.call("frappe.desk.form.save.savedocs", doc=json.dumps(ticket), action="Save")


def through_the_rest_api(admin, ticket_id, values):
    admin.update("HD Ticket", ticket_id, values)


EVERY_WAY = [on_the_helpdesk_page, in_the_detailed_form, through_the_rest_api]


@pytest.mark.parametrize("change", EVERY_WAY)
def test_an_admin_can_take_a_ticket_through_the_workflow(
    api, admin, new_ticket, stored, database, change
):
    ticket_id = new_ticket()
    change(admin, ticket_id, {"status": "In Progress"})
    change(admin, ticket_id, {"status": "Resolved", "resolution_details": NOTE})
    assert stored(ticket_id) == ("Resolved", NOTE, WORKFLOW)

    # The Python API shows the same, once each, with the note and Frappe's own time.
    entries = api.get(f"/api/tickets/{ticket_id}/history").json()
    assert [(e["from_status"], e["to_status"]) for e in entries] == WORKFLOW
    assert [e["resolution_note"] for e in entries] == [None, "Reinstalled the client"]
    times = database.run(
        "SELECT creation FROM tabVersion WHERE ref_doctype = 'HD Ticket' "
        f"AND docname = '{ticket_id}' AND data LIKE '%\"status\"%' ORDER BY creation"
    )
    assert [datetime.fromisoformat(e["changed_at"]).replace(tzinfo=None) for e in entries] == [
        datetime.fromisoformat(saved_at) for (saved_at,) in times
    ]


@pytest.mark.parametrize("change", EVERY_WAY)
@pytest.mark.parametrize(("old", "new"), INVALID)
def test_every_other_change_is_refused_and_leaves_no_trace(
    admin, new_ticket, stored, old, new, change
):
    ticket_id = new_ticket(status=old)
    before = stored(ticket_id)
    with pytest.raises(FrappeError, match=f"cannot go from {old} to {new}"):
        change(admin, ticket_id, {"status": new, "resolution_details": NOTE})
    assert stored(ticket_id) == before


@pytest.mark.parametrize("change", EVERY_WAY)
@pytest.mark.parametrize("note", ["", "   ", "<p><br></p>", "<p>&nbsp;</p>", "<p>\u200b</p>"])
def test_a_blank_note_does_not_resolve_a_ticket(admin, new_ticket, stored, note, change):
    ticket_id = new_ticket(status="In Progress")
    before = stored(ticket_id)
    with pytest.raises(FrappeError, match="A resolution note is required"):
        change(admin, ticket_id, {"status": "Resolved", "resolution_details": note})
    assert stored(ticket_id) == before


def test_a_note_saved_before_the_status_belongs_to_the_resolution(api, admin, new_ticket, stored):
    # Helpdesk's ticket page saves both at once, but another program may do it one after the other.
    ticket_id = new_ticket(status="In Progress")
    on_the_helpdesk_page(admin, ticket_id, {"resolution_details": NOTE})
    on_the_helpdesk_page(admin, ticket_id, {"status": "Resolved"})
    assert stored(ticket_id).changes == WORKFLOW
    entries = api.get(f"/api/tickets/{ticket_id}/history").json()
    assert [e["resolution_note"] for e in entries] == [None, "Reinstalled the client"]


def test_the_python_api_answers_with_the_state_in_frappe_at_once(api, admin, new_ticket):
    ticket_id = new_ticket()

    def shown():
        """Status and note as in the list and as on the ticket page."""
        [listed] = [t for t in api.get("/api/tickets").json() if t["id"] == ticket_id]
        ticket = api.get(f"/api/tickets/{ticket_id}").json()
        assert listed == {field: ticket[field] for field in listed}
        return listed["status"], listed["resolution_note"]

    assert shown() == ("Open", None)
    on_the_helpdesk_page(admin, ticket_id, {"status": "In Progress"})
    assert shown() == ("In Progress", None)
    values = {"status": "Resolved", "resolution_details": "Set to < 5 & restarted"}
    on_the_helpdesk_page(admin, ticket_id, values)
    assert shown() == ("Resolved", "Set to < 5 & restarted")


def test_changes_from_both_sides_form_one_history(api, admin, new_ticket, stored):
    ticket_id = new_ticket()
    path = f"/api/tickets/{ticket_id}/status"
    assert api.patch(path, json={"status": "In Progress"}).status_code == 200
    on_the_helpdesk_page(admin, ticket_id, {"status": "Resolved", "resolution_details": NOTE})
    assert stored(ticket_id).changes == WORKFLOW
    entries = api.get(f"/api/tickets/{ticket_id}/history").json()
    assert [e["changed_by"] for e in entries] == ["Campus Helpdesk API", "Administrator"]
    # The Python API knows the change at once and refuses what is no longer possible.
    late = api.patch(path, json={"status": "Resolved", "resolution_note": "Too late"})
    assert late.status_code == 409
    assert stored(ticket_id) == ("Resolved", NOTE, WORKFLOW)


@pytest.mark.parametrize("change", EVERY_WAY)
@pytest.mark.parametrize("note", ["<p>Better text</p>", "", None, "<p><br></p>"])
def test_a_saved_note_is_final(admin, new_ticket, stored, note, change):
    ticket_id = new_ticket(status="In Progress")
    on_the_helpdesk_page(admin, ticket_id, {"resolution_details": NOTE})
    with pytest.raises(FrappeError, match="cannot be changed or removed"):
        change(admin, ticket_id, {"resolution_details": note})
    with pytest.raises(FrappeError, match="cannot be changed or removed"):
        change(admin, ticket_id, {"status": "Resolved", "resolution_details": note})
    assert stored(ticket_id)[:2] == ("In Progress", NOTE)

    change(admin, ticket_id, {"status": "Resolved"})
    with pytest.raises(FrappeError, match="cannot be changed or removed"):
        change(admin, ticket_id, {"resolution_details": note})
    assert stored(ticket_id) == ("Resolved", NOTE, WORKFLOW)


@pytest.mark.parametrize("change", EVERY_WAY)
def test_everything_else_of_a_resolved_ticket_stays_editable(admin, new_ticket, stored, change):
    ticket_id = new_ticket(status="Resolved")
    change(admin, ticket_id, {"ticket_type": "Licensing"})
    assert admin.get("HD Ticket", ticket_id)["ticket_type"] == "Licensing"
    assert stored(ticket_id) == ("Resolved", "Done by a test", WORKFLOW)


@pytest.mark.parametrize(
    "values", [{"status": "Closed"}, {"status": "Resolved"}, {"resolution_details": "Changed"}]
)
def test_changing_many_tickets_at_once_does_not_go_around_the_rules(
    admin, new_ticket, stored, values
):
    # The list in Helpdesk and the list in Frappe both use this method.
    tickets = [new_ticket(), new_ticket(status="Resolved")]
    before = [stored(ticket_id) for ticket_id in tickets]
    if "resolution_details" in values:
        tickets, before = tickets[1:], before[1:]
    admin.call(
        "frappe.desk.doctype.bulk_update.bulk_update.submit_cancel_or_update_docs",
        doctype="HD Ticket",
        docnames=json.dumps(tickets),
        action="update",
        data=json.dumps(values),
    )
    assert [stored(ticket_id) for ticket_id in tickets] == before


def test_a_new_ticket_cannot_start_with_another_status(admin, new_ticket, stored):
    like = admin.get("HD Ticket", new_ticket("to copy"))
    fields = ("subject", "description", "ticket_type", "raised_by")
    values = {**{field: like[field] for field in fields}, "status": "Closed"}
    ticket_id = admin.create("HD Ticket", values)["name"]
    try:
        assert stored(ticket_id)[0] == "Open"
    finally:
        admin.request("DELETE", f"/api/resource/HD Ticket/{ticket_id}")


@pytest.mark.parametrize(("table", "event"), [("tabVersion", "INSERT"), ("tabHD Ticket", "UPDATE")])
def test_if_one_of_the_two_writes_fails_in_helpdesk_neither_is_saved(
    admin, new_ticket, stored, database, table, event
):
    ticket_id = new_ticket(status="In Progress")
    before = stored(ticket_id)
    values = {"status": "Resolved", "resolution_details": NOTE}
    with database.fault(table, event), pytest.raises(FrappeError, match="fault injected"):
        on_the_helpdesk_page(admin, ticket_id, values)
    assert stored(ticket_id) == before
    on_the_helpdesk_page(admin, ticket_id, values)
    assert stored(ticket_id) == ("Resolved", NOTE, WORKFLOW)


def test_simultaneous_changes_from_both_sides_leave_one_history_entry(
    api, admin, new_ticket, stored
):
    ticket_id = new_ticket()
    change = {"status": "In Progress"}

    def attempt(number):
        if number % 2:
            api.patch(f"/api/tickets/{ticket_id}/status", json=change)
        else:
            with suppress(FrappeError):  # for all but the first, the ticket has changed meanwhile
                through_the_rest_api(admin, ticket_id, change)

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(attempt, range(8)))
    assert stored(ticket_id) == ("In Progress", None, [("Open", "In Progress")])
