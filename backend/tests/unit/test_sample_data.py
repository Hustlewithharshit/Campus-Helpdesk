"""The sample data and its loader, through the real API code with a stand-in for Frappe."""

import pytest

import load_sample_data as loader
from app.categories import Category
from app.workflow import TicketStatus

SAMPLES = loader.read_samples()


@pytest.fixture
def call(api):
    def send(method, path, body=None):
        response = api.request(method, path, json=body)
        return response.status_code, response.json()

    return send


def test_the_samples_show_everything_the_application_can_do():
    assert {sample["category"] for sample in SAMPLES} == set(Category)
    assert {sample["status"] for sample in SAMPLES} == set(TicketStatus)
    assert len(SAMPLES) > 20  # more than Frappe returns by default


def test_the_samples_are_fictional():
    assert all(sample["requester_email"].endswith("@campus.example") for sample in SAMPLES)


def test_loads_every_ticket_with_its_status_note_and_history(call, frappe, api):
    assert loader.load(call, SAMPLES) == (len(SAMPLES), 0)

    stored = {ticket["subject"]: ticket for ticket in frappe.tickets.values()}
    assert len(stored) == len(frappe.tickets) == len(SAMPLES)
    for sample in SAMPLES:
        ticket = stored[sample["title"]]
        assert ticket["status"] == sample["status"]
        assert bool(ticket["resolution_details"]) == (sample["status"] == "Resolved")
        history = api.get(f"/api/tickets/{ticket['name']}/history").json()
        assert len(history) == ["Open", "In Progress", "Resolved"].index(sample["status"])


def test_a_second_run_changes_nothing(call, frappe):
    loader.load(call, SAMPLES)
    writes = len(frappe.writes())
    assert loader.load(call, SAMPLES) == (0, len(SAMPLES))
    assert len(frappe.writes()) == writes


def test_leaves_tickets_alone_that_someone_has_worked_on(call, frappe):
    sample = next(sample for sample in SAMPLES if sample["status"] == "Open")
    loader.load(call, [sample])
    for status in ("In Progress", "Closed"):
        frappe.tickets["0001"]["status"] = status
        assert loader.load(call, [sample]) == (0, 1)
        assert frappe.tickets["0001"]["status"] == status


def test_continues_after_an_interruption(call, frappe):
    resolved = [sample for sample in SAMPLES if sample["status"] == "Resolved"][:2]
    calls = 0

    def breaks(method, path, body=None):
        nonlocal calls
        calls += method != "GET"
        if calls == 5:  # between the two changes of the second ticket
            return 503, {"error": {"code": "x", "message": "Not reachable.", "fields": {}}}
        return call(method, path, body)

    with pytest.raises(loader.LoadError, match="Not reachable"):
        loader.load(breaks, resolved)
    loader.load(call, resolved)
    assert [ticket["status"] for ticket in frappe.tickets.values()] == ["Resolved", "Resolved"]


def test_names_the_field_that_the_api_refuses(call):
    with pytest.raises(loader.LoadError, match="requester_email: Enter a valid email address"):
        loader.load(call, [{**SAMPLES[0], "requester_email": "nobody"}])


@pytest.mark.parametrize("answer", [(404, {"exc_type": "DoesNotExistError"}), (200, {}), (200, [])])
def test_recognises_that_something_else_answers(answer):
    # Frappe itself, for example, if its address is given by mistake.
    with pytest.raises(loader.LoadError, match="not the Python API"):
        loader.load(lambda method, path, body=None: answer, SAMPLES)
