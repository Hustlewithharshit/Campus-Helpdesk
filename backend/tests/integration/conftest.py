"""Tests against the real, running Frappe Helpdesk. Run with: pytest -m integration

They create tickets whose title starts with "[test]" and delete them at the end. That needs the
Administrator, because the application's own key cannot delete anything:

    read -rsp "Administrator password: " FRAPPE_ADMIN_PASSWORD; export FRAPPE_ADMIN_PASSWORD
"""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app
from frappe_rest import FrappeRest
from site_database import SiteDatabase

TICKET = "HD Ticket"
PREFIX = "[test]"


def pytest_collection_modifyitems(items):
    here = Path(__file__).parent
    for item in items:
        if here in Path(item.fspath).parents:
            item.add_marker(pytest.mark.integration)


@pytest.fixture(scope="session")
def settings():
    return load_settings()


@pytest.fixture(scope="session")
def admin(settings):
    """Frappe as the Administrator sees it: the independent witness for what was stored."""
    password = os.environ.get("FRAPPE_ADMIN_PASSWORD")
    if not password:
        pytest.exit("Set FRAPPE_ADMIN_PASSWORD. See tests/integration/conftest.py", returncode=1)
    client = FrappeRest(str(settings.frappe_url))
    client.login("Administrator", password)
    yield client
    leftovers = client.list(TICKET, ["name"], [["subject", "like", f"{PREFIX}%"]])
    for row in leftovers:
        client.call("helpdesk.api.ticket.delete_ticket", name=row["name"])


@pytest.fixture(scope="session")
def api(admin):
    with TestClient(create_app(), "http://127.0.0.1") as client:
        yield client


@pytest.fixture
def new_ticket(api):
    """Creates a ticket through the API and takes it to the wanted status."""

    def create(title="a ticket", status="Open", **values):
        ticket = {
            "title": f"{PREFIX} {title}",
            "description": "Created by an integration test",
            "category": "Other Software Issue",
            "requester_email": "test@campus.example",
            **values,
        }
        response = api.post("/api/tickets", json=ticket)
        assert response.status_code == 201, response.text
        ticket_id = response.json()["id"]
        steps = {"Open": [], "In Progress": ["In Progress"]}.get(
            status, ["In Progress", "Resolved"]
        )
        for step in steps:
            note = {"resolution_note": "Done by a test"} if step == "Resolved" else {}
            answer = api.patch(f"/api/tickets/{ticket_id}/status", json={"status": step, **note})
            assert answer.status_code == 200, answer.text
        return ticket_id

    return create


@pytest.fixture(scope="session")
def database():
    return SiteDatabase()


@pytest.fixture
def stored(database):
    """What the database contains for a ticket: status, note and changes of status."""
    return database.ticket
