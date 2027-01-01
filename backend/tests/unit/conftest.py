"""A stand-in for Frappe at network level, for unit tests only.

It copies the behaviour that was observed on the installed site and that the API relies on. The
integration tests check the same things against real Frappe.
"""

import json
from datetime import datetime, timedelta
from urllib.parse import parse_qs, unquote

import httpx
import pytest
from fastapi.testclient import TestClient

from app.frappe_client import FrappeClient
from app.frappe_mapping import API_USER
from app.main import create_app


class FakeFrappe:
    def __init__(self):
        self.tickets: dict[str, dict] = {}
        self.versions: list[dict] = []
        self.requests: list[tuple[str, str, dict]] = []
        self.failures: dict[str, httpx.Response | Exception] = {}  # by HTTP method
        self.change_tracking = 1
        self.time_zone = "Asia/Kolkata"
        self._clock = datetime(2026, 12, 27, 10, 0)

    def add(self, **values) -> str:
        """Puts a ticket into Frappe directly, not through the API."""
        ticket_id = f"{len(self.tickets) + 1:04}"
        now = self._now()
        self.tickets[ticket_id] = {
            "name": ticket_id,
            "subject": "A ticket",
            "description": "text",
            "raised_by": "asha@campus.example",
            "ticket_type": "Performance",
            "status": "Open",
            "resolution_details": None,
            "creation": now,
            "modified": now,
            "key": "internal-feedback-key",
            "sla": "Standard",
            **values,
        }
        return ticket_id

    def writes(self) -> list[tuple[str, str, dict]]:
        return [request for request in self.requests if request[0] != "GET"]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = unquote(request.url.path)
        body = json.loads(request.content) if request.content else {}
        self.requests.append((request.method, path, body))
        failure = self.failures.get(request.method)
        if isinstance(failure, Exception):
            raise failure
        if failure is not None:
            return failure
        return self._answer(request, path, body)

    def _answer(self, request: httpx.Request, path: str, body: dict) -> httpx.Response:
        query = {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()}
        if path == "/api/method/frappe.client.get_time_zone":
            return httpx.Response(200, json={"message": {"time_zone": self.time_zone}})
        if path == "/api/v2/doctype/HD Ticket/meta":
            return httpx.Response(200, json={"data": {"track_changes": self.change_tracking}})
        if path == "/api/resource/HD Ticket":
            if request.method == "POST":
                return self._document(self.add(**body))
            return self._list(query)
        if path == "/api/resource/Version":
            wanted = dict((f, v) for f, _, v in json.loads(query["filters"]))
            fields = json.loads(query["fields"])
            rows = [v for v in self.versions if v["docname"] == wanted["docname"]]
            found = [{field: row[field] for field in fields} for row in rows]
            return httpx.Response(200, json={"data": found})
        if path.startswith("/api/resource/HD Ticket/"):
            ticket_id = path.rsplit("/", 1)[1]
            if ticket_id not in self.tickets:
                return httpx.Response(404, json={"exc_type": "DoesNotExistError"})
            if request.method == "PUT":
                return self._update(ticket_id, dict(body))
            return self._document(ticket_id)
        raise AssertionError(f"Unexpected request to Frappe: {request.method} {path}")

    def _update(self, ticket_id: str, values: dict) -> httpx.Response:
        ticket = self.tickets[ticket_id]
        if values.pop("modified", ticket["modified"]) != ticket["modified"]:
            return httpx.Response(417, json={"exc_type": "TimestampMismatchError"})
        now = self._now()
        changed = [[k, ticket[k], v] for k, v in values.items() if ticket[k] != v]
        if changed and self.change_tracking:
            data = json.dumps({"changed": changed})
            row = {"docname": ticket_id, "data": data, "creation": now, "owner": API_USER}
            self.versions.append(row)
        ticket.update(values, modified=now)
        return self._document(ticket_id)

    def _document(self, ticket_id: str) -> httpx.Response:
        # Frappe leaves out empty fields of a single document, but not in lists.
        document = {k: v for k, v in self.tickets[ticket_id].items() if v is not None}
        return httpx.Response(200, json={"data": document})

    def _list(self, query: dict) -> httpx.Response:
        rows = list(self.tickets.values())
        for field, operator, value in json.loads(query["filters"]):
            assert operator == "="
            rows = [row for row in rows if row[field] == value]
        assert query["order_by"] == "creation desc, name desc"
        rows.sort(key=lambda row: (row["creation"], row["name"]), reverse=True)
        limit = int(query.get("limit_page_length", 20)) or None  # 0 means no limit in Frappe
        fields = json.loads(query["fields"])
        found = [{field: row[field] for field in fields} for row in rows[:limit]]
        return httpx.Response(200, json={"data": found})

    def _now(self) -> str:
        self._clock += timedelta(seconds=1)
        return self._clock.strftime("%Y-%m-%d %H:%M:%S.%f")


@pytest.fixture
def frappe():
    return FakeFrappe()


@pytest.fixture
def api(frappe):
    client = FrappeClient(
        "http://frappe.example:8000", "the-key", "the-secret", 5, httpx.MockTransport(frappe)
    )
    app = create_app(client)
    with TestClient(app, "http://127.0.0.1", raise_server_exceptions=False) as test_client:
        yield test_client
