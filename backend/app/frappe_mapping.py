"""Translates between the application's terms and Frappe's fields.

Apart from the client, this is the only file that knows Frappe's names.
"""

import html
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from app.categories import Category
from app.errors import FrappeFailed
from app.schemas import HistoryEntry, NewTicket, Ticket, TicketSummary
from app.workflow import TicketStatus, allowed_statuses

NOTE = "resolution_details"
SUMMARY_FIELDS = ["name", "subject", "status", "ticket_type", "raised_by", "creation", NOTE]
NEWEST_FIRST = "creation desc, name desc"

# The Frappe user of this application. frappe/configure.py creates it, and a unit test keeps the
# names equal.
API_USER, API_USER_NAME = "campus-api@campus.example", "Campus Helpdesk API"


# To Frappe


def new_ticket(ticket: NewTicket) -> dict:
    """Contains no status on purpose. Helpdesk always starts with Open and ignores any other
    status, but then answers with a status category that does not match."""
    return {
        "subject": ticket.title,
        "description": text_to_html(ticket.description),
        "ticket_type": ticket.category.value,
        "raised_by": ticket.requester_email,
        "source": "Portal",
    }


def status_change(status: TicketStatus, note: str | None, modified: str) -> dict:
    """`modified` lets Frappe refuse the change if the ticket was changed since it was read."""
    values = {"status": status.value, "modified": modified}
    if note is not None:
        values[NOTE] = text_to_html(note)
    return values


def filters(status: TicketStatus | None, category: Category | None) -> list[list]:
    wanted = {"status": status, "ticket_type": category}
    return [[field, "=", value.value] for field, value in wanted.items() if value]


# From Frappe


def ticket_summary(row: dict, zone: ZoneInfo) -> TicketSummary:
    with _reading("ticket"):
        return TicketSummary(**_summary_values(row, zone))


def ticket(doc: dict, zone: ZoneInfo) -> Ticket:
    with _reading("ticket"):
        return Ticket(
            **_summary_values(doc, zone),
            description=html_to_text(doc.get("description") or ""),
            updated_at=_time(doc["modified"], zone),
            allowed_statuses=allowed_statuses(doc["status"]),
        )


def stored_state(doc: dict) -> tuple[str, str, str]:
    """What a change of status depends on: the status, the note and the time of the last save."""
    with _reading("ticket"):
        return doc["status"], html_to_text(doc.get(NOTE) or ""), doc["modified"]


def history(versions: list[dict], doc: dict, zone: ZoneInfo) -> list[HistoryEntry]:
    """Frappe writes one Version record per save. Its data looks like this:
    {"changed": [["status", "In Progress", "Resolved"], ["resolution_details", null, "Done"]]}

    Only what a save changes is recorded. If the note was already there when the ticket was
    resolved, it is missing from that record, so the note is followed through all records.
    """
    records = [(version, _changes(version)) for version in versions]
    first_change = next((c[NOTE] for _, c in records if NOTE in c), None)
    note = first_change[0] if first_change else doc.get(NOTE)

    entries = []
    for version, changes in records:
        if NOTE in changes:
            note = changes[NOTE][1]
        if "status" not in changes:
            continue
        old, new = changes["status"]
        shows_note = new == TicketStatus.RESOLVED or NOTE in changes
        with _reading("history record"):
            entries.append(
                HistoryEntry(
                    from_status=old,
                    to_status=new,
                    changed_at=_time(version["creation"], zone),
                    changed_by=_name(version["owner"]),
                    resolution_note=(html_to_text(note or "") or None) if shows_note else None,
                )
            )
    return entries


def _name(user: str) -> str:
    """Who made a change, without the domain of an email address, because students see this."""
    return API_USER_NAME if user == API_USER else user.partition("@")[0]


def _changes(version: dict) -> dict[str, tuple]:
    """The changed fields of one record with their old and new value."""
    with _reading("history record"):
        changed = json.loads(version["data"]).get("changed") or []
        return {field: (old, new) for field, old, new in changed}


def _summary_values(row: dict, zone: ZoneInfo) -> dict:
    # Frappe leaves out empty fields of a document. The fields read with [...] are never empty.
    known = {category.value for category in Category}
    return {
        "id": row["name"],
        "title": row["subject"],
        "status": row["status"],
        "category": row.get("ticket_type") if row.get("ticket_type") in known else None,
        "requester_email": row.get("raised_by"),
        "resolution_note": html_to_text(row.get(NOTE) or "") or None,
        "created_at": _time(row["creation"], zone),
    }


def _time(value: str, zone: ZoneInfo) -> datetime:
    """Frappe sends local times without an offset, such as 2026-12-27 19:04:22.861234."""
    return datetime.fromisoformat(value).replace(tzinfo=zone)


@contextmanager
def _reading(what: str) -> Iterator[None]:
    """Reports data in an unexpected form. Guessing or skipping would show something wrong."""
    try:
        yield
    except ValidationError as error:
        problems = [f"{e['loc']}: {e['type']}" for e in error.errors()]
        raise _unusable(what, ", ".join(problems)) from error
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise _unusable(what, f"{type(error).__name__}: {error}") from error


def _unusable(what: str, detail: str) -> FrappeFailed:
    return FrappeFailed(
        "The ticket system sent data that this application cannot read.",
        log_detail=f"unusable {what}: {detail}",
    )


# Text. Frappe stores descriptions and notes as HTML, the application uses plain text.


def text_to_html(text: str) -> str:
    return html.escape(text, quote=False).replace("\n", "<br>")


def html_to_text(markup: str) -> str:
    parser = _TextOnly()
    parser.feed(markup)
    parser.close()
    return parser.text.strip()


class _TextOnly(HTMLParser):
    BLOCKS = frozenset(
        "address article blockquote div dl dt dd h1 h2 h3 h4 h5 h6 hr li ol p pre section "
        "table tr ul".split()
    )
    HIDDEN = frozenset(["script", "style"])

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = ""
        self._hidden = 0
        self._line_break_in_markup = False

    def handle_starttag(self, tag, attrs):
        if tag == "br":
            self._end_line()
            self.text += "\n"
        elif tag in self.BLOCKS:
            self._new_line()
        elif tag in self.HIDDEN:
            self._hidden += 1

    def handle_endtag(self, tag):
        if tag in self.BLOCKS:
            self._new_line()
        elif tag in self.HIDDEN and self._hidden:
            self._hidden -= 1

    def handle_data(self, data):
        if self._hidden:
            return
        # A line break in the markup, with the indentation around it, separates two words like a
        # space, and means nothing at the start or the end of a line.
        for number, part in enumerate(data.split("\n")):
            if number:
                self._line_break_in_markup = True
                part = part.lstrip(" \t")
            if not part:
                continue
            if self._line_break_in_markup and self.text and not self.text.endswith("\n"):
                self.text = self.text.rstrip(" \t") + " "
            self._line_break_in_markup = False
            self.text += part

    def _new_line(self):
        self._end_line()
        if self.text and not self.text.endswith("\n"):
            self.text += "\n"

    def _end_line(self):
        if self._line_break_in_markup:
            self.text = self.text.rstrip(" \t")
        self._line_break_in_markup = False
