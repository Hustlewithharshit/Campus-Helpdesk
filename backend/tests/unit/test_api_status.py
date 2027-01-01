"""Changing the status and reading the history."""

import httpx
import pytest


def change(api, ticket_id, **body):
    return api.patch(f"/api/tickets/{ticket_id}/status", json=body)


def history(api, ticket_id):
    return api.get(f"/api/tickets/{ticket_id}/history").json()


def test_the_complete_workflow_and_its_history(api, frappe):
    ticket_id = frappe.add()

    started = change(api, ticket_id, status="In Progress")
    assert (started.status_code, started.json()["status"]) == (200, "In Progress")
    assert started.json()["allowed_statuses"] == ["Resolved"]

    resolved = change(api, ticket_id, status="Resolved", resolution_note="  Reinstalled\ntwice ")
    assert (resolved.status_code, resolved.json()["status"]) == (200, "Resolved")
    assert resolved.json()["resolution_note"] == "Reinstalled\ntwice"
    assert resolved.json()["allowed_statuses"] == []

    first, second = history(api, ticket_id)
    assert (first["from_status"], first["to_status"]) == ("Open", "In Progress")
    assert first["resolution_note"] is None
    assert (second["from_status"], second["to_status"]) == ("In Progress", "Resolved")
    assert second["resolution_note"] == "Reinstalled\ntwice"
    assert first["changed_at"] < second["changed_at"]
    assert first["changed_by"] == second["changed_by"] == "Campus Helpdesk API"
    assert set(first) == {
        "from_status",
        "to_status",
        "changed_at",
        "changed_by",
        "resolution_note",
    }


def test_a_note_saved_in_helpdesk_before_is_not_overwritten(api, frappe):
    ticket_id = frappe.add(status="In Progress", resolution_details="<p>Reinstalled</p>")
    response = change(api, ticket_id, status="Resolved", resolution_note="Another note")
    assert response.status_code == 422
    assert "resolution_note" in response.json()["error"]["fields"]
    assert frappe.writes() == []


def test_status_and_note_are_saved_with_one_single_write(api, frappe):
    ticket_id = frappe.add(status="In Progress")
    modified = frappe.tickets[ticket_id]["modified"]
    change(api, ticket_id, status="Resolved", resolution_note="Done")
    assert frappe.writes() == [
        (
            "PUT",
            f"/api/resource/HD Ticket/{ticket_id}",
            {"status": "Resolved", "resolution_details": "Done", "modified": modified},
        )
    ]


@pytest.mark.parametrize(
    ("current", "target"),
    [
        ("Open", "Open"),
        ("Open", "Resolved"),
        ("In Progress", "Open"),
        ("In Progress", "In Progress"),
        ("Resolved", "Open"),
        ("Resolved", "In Progress"),
        ("Resolved", "Resolved"),
        ("Closed", "Open"),
        ("Replied", "In Progress"),
    ],
)
def test_an_invalid_transition_is_refused_and_nothing_is_written(api, frappe, current, target):
    ticket_id = frappe.add(status=current)
    note = {"resolution_note": "Done"} if target == "Resolved" else {}
    response = change(api, ticket_id, status=target, **note)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_transition"
    assert frappe.writes() == []
    assert history(api, ticket_id) == []


@pytest.mark.parametrize("note", [{}, {"resolution_note": None}, {"resolution_note": " \n "}])
def test_resolving_without_a_note_is_refused_and_nothing_is_written(api, frappe, note):
    ticket_id = frappe.add(status="In Progress")
    response = change(api, ticket_id, status="Resolved", **note)
    assert response.status_code == 422
    assert response.json()["error"]["fields"] == {"resolution_note": "This field is required."}
    assert frappe.writes() == []


def test_a_note_without_resolving_is_refused(api, frappe):
    response = change(api, frappe.add(), status="In Progress", resolution_note="Looking")
    assert response.status_code == 422
    assert frappe.writes() == []


@pytest.mark.parametrize("body", [{}, {"status": "Done"}, {"status": "Closed"}, {"status": None}])
def test_an_unknown_status_is_refused_before_frappe_is_asked(api, frappe, body):
    response = change(api, frappe.add(), **body)
    assert response.status_code == 422
    assert list(response.json()["error"]["fields"]) == ["status"]
    assert frappe.requests == []


def test_a_note_that_is_too_long_is_refused(api, frappe):
    ticket_id = frappe.add(status="In Progress")
    response = change(api, ticket_id, status="Resolved", resolution_note="x" * 5001)
    assert response.status_code == 422
    assert "5000" in response.json()["error"]["fields"]["resolution_note"]


def test_changing_a_ticket_that_does_not_exist(api, frappe):
    assert change(api, "9999", status="In Progress").status_code == 404


def test_a_ticket_changed_by_someone_else_in_the_meantime(api, frappe):
    ticket_id = frappe.add()
    frappe.failures["PUT"] = httpx.Response(417, json={"exc_type": "TimestampMismatchError"})
    response = change(api, ticket_id, status="In Progress")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ticket_changed"


def test_no_status_is_changed_while_frappe_records_no_history(api, frappe):
    # An administrator can switch change tracking off. Frappe would then save the status alone.
    ticket_id = frappe.add()
    frappe.change_tracking = 0
    response = change(api, ticket_id, status="In Progress")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "frappe_not_ready"
    assert frappe.writes() == []


def test_an_unreadable_confirmation_is_not_reported_as_a_failure(api, frappe):
    # The write was accepted. Claiming that nothing was saved would be wrong.
    ticket_id = frappe.add()
    frappe.failures["PUT"] = httpx.Response(200, json={"data": {"name": ticket_id}})
    response = change(api, ticket_id, status="In Progress")
    assert (response.status_code, response.json()["error"]["code"]) == (504, "outcome_unknown")


def test_changes_made_in_helpdesk_appear_in_the_history(api, frappe):
    ticket_id = frappe.add(status="Closed")
    frappe.versions.append(
        {
            "docname": ticket_id,
            "data": '{"changed": [["status", "Open", "Closed"]]}',
            "creation": "2026-12-27 11:00:00.000000",
            "owner": "Administrator",
        }
    )
    [entry] = history(api, ticket_id)
    assert (entry["to_status"], entry["changed_by"]) == ("Closed", "Administrator")


def test_a_ticket_without_changes_has_an_empty_history(api, frappe):
    assert history(api, frappe.add()) == []
