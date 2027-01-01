"""The workflow: Open → In Progress → Resolved. Nothing else is allowed.

Every request from the interface is checked here first. Frappe checks the same rules again before
it saves a ticket, because the support team also works on Frappe's own pages. That part is in
frappe/ticket_rules.py, and a test compares both.
"""

from enum import StrEnum

from app.errors import InvalidTransition, ValidationFailed
from app.validation import REQUIRED, is_blank


class TicketStatus(StrEnum):
    OPEN = "Open"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"


NEXT_STATUSES = {
    TicketStatus.OPEN: [TicketStatus.IN_PROGRESS],
    TicketStatus.IN_PROGRESS: [TicketStatus.RESOLVED],
    TicketStatus.RESOLVED: [],
}


def allowed_statuses(current: str) -> list[TicketStatus]:
    """Statuses that Helpdesk has but this application does not, such as Closed, lead nowhere."""
    return NEXT_STATUSES.get(current, [])


def check_status_change(
    current: str, target: TicketStatus, note: str | None, saved_note: str | None = None
) -> None:
    """Raises an error unless the change is allowed. `current` and `saved_note` are what Frappe has
    stored. An open ticket can have a note already, if another program saved it."""
    allowed = allowed_statuses(current)
    if target not in allowed:
        if target == current:
            message = f"This ticket is already {current}."
        else:
            message = f"A ticket cannot go from {current} to {target}."
        if allowed:
            message += f" Possible next status: {', '.join(allowed)}."
        raise InvalidTransition(message, log_detail=f"{current} -> {target}")

    if target == TicketStatus.RESOLVED and not is_blank(saved_note):
        raise ValidationFailed(
            "This ticket already has a resolution note.",
            {
                "resolution_note": "This ticket already has a note, and a saved note cannot be "
                "changed. Resolve the ticket in Helpdesk."
            },
        )
    if target == TicketStatus.RESOLVED and is_blank(note):
        raise ValidationFailed(
            "A resolution note is needed to resolve a ticket.", {"resolution_note": REQUIRED}
        )
    if target != TicketStatus.RESOLVED and note is not None:
        raise ValidationFailed(
            "A resolution note can only be given when resolving a ticket.",
            {"resolution_note": "Leave this out unless the new status is Resolved."},
        )
