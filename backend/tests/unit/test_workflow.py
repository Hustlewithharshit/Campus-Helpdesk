"""The rules of the PDF: Open → In Progress → Resolved, and a note before resolving."""

import pytest

from app.errors import InvalidTransition, ValidationFailed
from app.workflow import TicketStatus, allowed_statuses, check_status_change

OPEN, IN_PROGRESS, RESOLVED = TicketStatus.OPEN, TicketStatus.IN_PROGRESS, TicketStatus.RESOLVED


@pytest.mark.parametrize(
    ("current", "target", "note"),
    [("Open", IN_PROGRESS, None), ("In Progress", RESOLVED, "Reinstalled the client")],
)
def test_the_two_steps_of_the_workflow_are_allowed(current, target, note):
    check_status_change(current, target, note)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        ("Open", OPEN),
        ("Open", RESOLVED),
        ("In Progress", OPEN),
        ("In Progress", IN_PROGRESS),
        ("Resolved", OPEN),
        ("Resolved", IN_PROGRESS),
        ("Resolved", RESOLVED),
        # Helpdesk's own statuses, set by someone working directly in Helpdesk.
        ("Replied", IN_PROGRESS),
        ("Replied", RESOLVED),
        ("Closed", OPEN),
    ],
)
def test_every_other_change_is_refused(current, target):
    with pytest.raises(InvalidTransition):
        check_status_change(current, target, "A note does not make it valid")


def test_the_refusal_names_the_status_that_would_be_possible():
    with pytest.raises(InvalidTransition, match="from Open to Resolved.*In Progress"):
        check_status_change("Open", RESOLVED, "note")


# These look empty on screen: a no-break space, a zero-width space, a line break, and letters and
# signs that have no visible form.
LOOK_EMPTY = ["\u00a0", "\u200b", "\n\t", "\u115f", "\u1160", "\u2800", "\u3164", "\uffa0"]


@pytest.mark.parametrize("note", [None, "", "   ", *LOOK_EMPTY])
def test_resolving_needs_a_note_that_is_not_blank(note):
    with pytest.raises(ValidationFailed) as error:
        check_status_change("In Progress", RESOLVED, note)
    assert "resolution_note" in error.value.fields


def test_a_note_that_is_already_saved_cannot_be_replaced():
    with pytest.raises(ValidationFailed) as error:
        check_status_change("In Progress", RESOLVED, "Another note", saved_note="Reinstalled")
    assert "cannot be changed" in error.value.fields["resolution_note"]
    check_status_change("Open", IN_PROGRESS, None, saved_note="Written too early")


def test_a_note_is_refused_when_the_ticket_is_not_being_resolved():
    # Ignoring it silently would lose text that the user expects to be saved.
    with pytest.raises(ValidationFailed) as error:
        check_status_change("Open", IN_PROGRESS, "Looking into it")
    assert "resolution_note" in error.value.fields


def test_an_impossible_change_is_reported_before_a_missing_note():
    with pytest.raises(InvalidTransition):
        check_status_change("Open", RESOLVED, None)


@pytest.mark.parametrize(
    ("current", "expected"),
    [("Open", [IN_PROGRESS]), ("In Progress", [RESOLVED]), ("Resolved", []), ("Closed", [])],
)
def test_the_next_possible_statuses_are_listed(current, expected):
    assert allowed_statuses(current) == expected
