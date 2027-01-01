"""What the application can do with tickets. Combines the rules with Frappe.

Reads always come before the single write of an operation, so that a problem found early
leaves Frappe untouched, and a problem found late cannot be mistaken for a failed write.
"""

from collections.abc import Callable
from functools import cached_property
from zoneinfo import ZoneInfo

from app import frappe_mapping as mapping
from app.categories import Category
from app.errors import FrappeFailed, FrappeNotReady, OutcomeUnknown
from app.frappe_client import FrappeClient
from app.schemas import HistoryEntry, NewTicket, StatusChange, Ticket, TicketSummary
from app.workflow import TicketStatus, check_status_change


class TicketService:
    def __init__(self, frappe: FrappeClient):
        self._frappe = frappe

    def create(self, new: NewTicket) -> Ticket:
        zone = self._zone
        saved = self._frappe.create_ticket(mapping.new_ticket(new))
        return _confirmed(lambda: mapping.ticket(saved, zone))

    def get(self, ticket_id: str) -> Ticket:
        return mapping.ticket(self._frappe.get_ticket(ticket_id), self._zone)

    def list_tickets(
        self, status: TicketStatus | None, category: Category | None
    ) -> list[TicketSummary]:
        rows = self._frappe.list_tickets(
            mapping.SUMMARY_FIELDS, mapping.filters(status, category), mapping.NEWEST_FIRST
        )
        return [mapping.ticket_summary(row, self._zone) for row in rows]

    def history(self, ticket_id: str) -> list[HistoryEntry]:
        # Asking for the ticket first tells a missing ticket from one without changes.
        ticket = self._frappe.get_ticket(ticket_id)
        versions = self._frappe.list_ticket_versions(ticket_id)
        return mapping.history(versions, ticket, self._zone)

    def change_status(self, ticket_id: str, change: StatusChange) -> Ticket:
        zone = self._zone
        ticket = self._frappe.get_ticket(ticket_id)
        current, saved_note, modified = mapping.stored_state(ticket)
        check_status_change(current, change.status, change.resolution_note, saved_note)
        if self._frappe.ticket_definition().get("track_changes") != 1:
            raise FrappeNotReady(
                "The ticket system does not record changes at the moment, so the status was not "
                "changed. Please inform the administrator.",
                log_detail="Track Changes is switched off for HD Ticket",
            )
        # Status, note and history record are saved by Frappe in one transaction. `modified`
        # makes Frappe refuse the change if the ticket is no longer the one checked above.
        values = mapping.status_change(change.status, change.resolution_note, modified)
        saved = self._frappe.update_ticket(ticket_id, values)
        return _confirmed(lambda: mapping.ticket(saved, zone))

    @cached_property
    def _zone(self) -> ZoneInfo:
        """The site's time zone. It does not change while the application runs."""
        answer = self._frappe.time_zone()
        try:
            return ZoneInfo(answer["time_zone"])
        except (KeyError, TypeError, ValueError) as error:
            raise FrappeNotReady(
                "The ticket system is not set up completely. Please inform the administrator.",
                log_detail=f"the site has no usable time zone: {answer}",
            ) from error


def _confirmed(read: Callable[[], Ticket]) -> Ticket:
    """Reads the answer to a write that Frappe has accepted. If that fails, it was still saved."""
    try:
        return read()
    except FrappeFailed as error:
        raise OutcomeUnknown(
            "The change was probably saved, but the answer could not be read. "
            "Check before you try again.",
            log_detail=error.log_detail,
        ) from error
