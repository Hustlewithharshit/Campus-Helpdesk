#!/usr/bin/env python3
"""Shows, for every important case, what is stored in Frappe before and after it.

    backend/.venv/bin/python scripts/demonstrate_consistency.py

Every request goes through the real Python API to the real Frappe. The stored state is read
directly from the database, so it depends on neither of them. Two cases make the database refuse a
write on purpose. The tickets are deleted at the end, which needs the Administrator password.
Exit code 0 means that every case behaved as expected.
"""

import getpass
import json
import logging
import os
import sys
import warnings
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "frappe")]
warnings.filterwarnings("ignore", message="Using `httpx`")

from fastapi.testclient import TestClient  # noqa: E402

from app.config import load_settings  # noqa: E402
from app.frappe_client import FrappeClient  # noqa: E402
from app.main import create_app  # noqa: E402
from frappe_rest import FrappeError, FrappeRest  # noqa: E402
from site_database import SiteDatabase, Stored  # noqa: E402

OPENED = ("Open", "In Progress")
RESOLVED = ("In Progress", "Resolved")


class Causes(logging.Handler):
    """Collects the technical reason that the API writes to its log but never sends."""

    def __init__(self):
        super().__init__()
        self.seen: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.seen.append(record.getMessage())


class Demonstration:
    def __init__(self):
        self.settings = load_settings()
        self.database = SiteDatabase()
        self.api = self._api()
        self.causes = Causes()
        log = logging.getLogger("app.errors")
        log.addHandler(self.causes)
        log.setLevel(logging.INFO)
        log.propagate = False
        self.tickets: list[str] = []
        self.unexpected = 0
        self.number = 0

    def _api(self, **changes) -> TestClient:
        values = {
            "url": str(self.settings.frappe_url),
            "api_key": self.settings.frappe_api_key.get_secret_value(),
            "api_secret": self.settings.frappe_api_secret.get_secret_value(),
            "timeout": self.settings.frappe_timeout_seconds,
            **changes,
        }
        client = TestClient(create_app(FrappeClient(**values)), "http://127.0.0.1")
        client.__enter__()  # starts the application
        return client

    def new_ticket(self, status: str = "Open") -> str:
        ticket = {
            "title": "[demo] VPN client closes on start",
            "description": "Created by scripts/demonstrate_consistency.py",
            "category": "Application Error",
            "requester_email": "asha@campus.example",
        }
        ticket_id = self.api.post("/api/tickets", json=ticket).json()["id"]
        self.tickets.append(ticket_id)
        if status == "In Progress":
            self.api.patch(f"/api/tickets/{ticket_id}/status", json={"status": status})
        return ticket_id

    def case(
        self,
        title: str,
        body: dict,
        answer: int,
        *,
        start: str = "Open",
        stored: Stored | None = None,
        api: TestClient | None = None,
        fault: Callable = nullcontext,
        ticket_id: str | None = None,
    ) -> None:
        """Without `stored`, nothing may have changed."""
        self.number += 1
        ticket_id = ticket_id or self.new_ticket(start)
        before = self.database.ticket(ticket_id)
        self.causes.seen.clear()
        with fault():
            response = (api or self.api).patch(f"/api/tickets/{ticket_id}/status", json=body)
        after = self.database.ticket(ticket_id)

        print(f"\n{self.number}. {title}")
        print(f"   stored before  {_text(before)}")
        print(f"   request        PATCH /api/tickets/{ticket_id}/status {json.dumps(body)}")
        code = f", {response.json()['error']['code']}" if response.is_error else ""
        print(f"   answer         {response.status_code}{code}")
        for cause in self.causes.seen:
            print(f"   cause in log   {cause[:140]}")
        print(f"   stored after   {_text(after)}")
        expected = response.status_code == answer and after == (stored or before)
        self.unexpected += not expected
        print(f"   {'OK' if expected else 'NOT AS EXPECTED'}")

    def run(self) -> None:
        note = "Reinstalled the client"
        start, resolve = {"status": "In Progress"}, {"status": "Resolved", "resolution_note": note}
        done = Stored("Resolved", note, [OPENED, RESOLVED])
        no_key = self._api(api_secret="wrong")  # noqa: S106
        no_frappe = self._api(url="http://127.0.0.1:9")

        self.case("Work starts", start, 200, stored=Stored("In Progress", None, [OPENED]))
        self.case("Resolved with a note", resolve, 200, start="In Progress", stored=done)
        self.case("Invalid transition: a step is skipped", resolve, 409)
        blank = {"status": "Resolved", "resolution_note": "   "}
        self.case("Resolution note is blank", blank, 422, start="In Progress")
        self.case("Ticket does not exist", start, 404, ticket_id="999999")
        self.case("Frappe refuses the key", start, 502, api=no_key)
        self.case("Frappe is not reachable", start, 503, api=no_frappe)
        for what, table, event in (
            ("history record", "tabVersion", "INSERT"),
            ("status", "tabHD Ticket", "UPDATE"),
        ):
            self.case(
                f"The database refuses the {what} during the save",
                resolve,
                502,
                start="In Progress",
                fault=lambda table=table, event=event: self.database.fault(table, event),
            )
        self.case(
            "The same change after the fault is gone",
            resolve,
            200,
            ticket_id=self.tickets[-1],
            stored=done,
        )


def _text(stored: Stored) -> str:
    if stored.status is None:
        return "no such ticket, no history"
    path = (
        " → ".join([stored.changes[0][0], *(new for _, new in stored.changes)])
        if (stored.changes)
        else "empty"
    )
    note = f'"{stored.note}"' if stored.note else "none"
    return f"status {stored.status:<11} | note {note} | history {path}"


def main() -> int:
    password = os.environ.get("FRAPPE_ADMIN_PASSWORD") or getpass.getpass(
        "Frappe Administrator password: "
    )
    demonstration = Demonstration()
    admin = FrappeRest(str(demonstration.settings.frappe_url))
    try:
        admin.login("Administrator", password)
    except FrappeError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    try:
        demonstration.run()
    finally:
        for ticket_id in demonstration.tickets:
            admin.call("helpdesk.api.ticket.delete_ticket", name=ticket_id)
    count = demonstration.number
    print(f"\n{count - demonstration.unexpected} of {count} cases as expected. Tickets removed.")
    return 1 if demonstration.unexpected else 0


if __name__ == "__main__":
    sys.exit(main())
