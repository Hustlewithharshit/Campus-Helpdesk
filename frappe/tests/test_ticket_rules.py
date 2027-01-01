"""ticket_rules.py runs inside Frappe. Here it runs with small stand-ins for what Frappe gives it.

That the real Frappe behaves the same is tested in backend/tests/integration/test_ticket_rules.py.
"""

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.errors import ApiError
from app.frappe_mapping import html_to_text
from app.validation import is_blank
from app.workflow import TicketStatus, check_status_change

SCRIPT = Path(__file__).resolve().parents[1] / "ticket_rules.py"
RULES = compile(SCRIPT.read_text(encoding="utf-8"), SCRIPT.name, "exec")

# Helpdesk's own statuses as well: they exist in Frappe, but this project does not use them.
STATUSES = ["Open", "In Progress", "Resolved", "Replied", "Closed"]
NOTE = "<p>Reinstalled the client.</p>"


class Refused(Exception):
    pass


def throw(message, title):
    raise Refused(f"{title}: {message}")


def save(old, new, old_note=None, new_note=None, track_changes=1):
    """What Frappe does before it saves a ticket. Raises Refused if the rules say no."""
    before = old and SimpleNamespace(status=old, resolution_details=old_note)
    doc = SimpleNamespace(
        status=new,
        resolution_details=new_note,
        meta=SimpleNamespace(track_changes=track_changes),
        get_doc_before_save=lambda: before,
    )
    strip_html = lambda text: re.sub(r"<[^>]*>", "", text)  # noqa: E731
    frappe = SimpleNamespace(throw=throw, utils=SimpleNamespace(strip_html=strip_html))
    exec(RULES, {"frappe": frappe}, {"doc": doc})  # noqa: S102  separate, as in Frappe


@pytest.mark.parametrize("note", [None, NOTE])
@pytest.mark.parametrize("new", STATUSES)
@pytest.mark.parametrize("old", STATUSES)
def test_only_the_two_steps_of_the_workflow_are_saved(old, new, note):
    allowed = (
        old == new
        or (old, new) == ("Open", "In Progress")
        or ((old, new) == ("In Progress", "Resolved") and note == NOTE)
    )
    if allowed:
        save(old, new, new_note=note, old_note=note if old == new else None)
    else:
        with pytest.raises(Refused):
            save(old, new, new_note=note)


@pytest.mark.parametrize("saved_note", [None, "<p><br></p>", NOTE])
@pytest.mark.parametrize("target", list(TicketStatus))
@pytest.mark.parametrize("current", STATUSES)
def test_frappe_and_the_python_api_have_the_same_rules(current, target, saved_note):
    if current == target:
        return  # Python refuses it, for Frappe it is not a change of status
    note = "Reinstalled" if target == TicketStatus.RESOLVED else None

    def accepts(check, *arguments, **options):
        try:
            check(*arguments, **options)
        except (ApiError, Refused):
            return False
        return True

    in_python = accepts(check_status_change, current, target, note, html_to_text(saved_note or ""))
    in_frappe = accepts(
        save, current, target.value, old_note=saved_note, new_note=note or saved_note
    )
    assert in_frappe == in_python


@pytest.mark.parametrize(
    "blank",
    [
        None,
        "",
        "   \n\t",
        "<p><br></p>",
        '<div class="ql-editor read-mode"><p>  </p></div>',
        "<p>&nbsp;</p>",
        *("\u00a0", "\u200b", "\u2060", "\ufeff", "\u115f", "\u1160", "\u2800", "\u3164", "\uffa0"),
    ],
)
def test_a_note_that_looks_empty_is_no_note(blank):
    with pytest.raises(Refused, match="Resolution note missing"):
        save("In Progress", "Resolved", new_note=blank)


@pytest.mark.parametrize(
    "note",
    # A space, letters without a form, invisible and unassigned characters, and visible ones.
    [*" \u00a0\u115f\u2800\u200b\u2060\u00ad\ue000\u0378\x07", *"a7é.ठ👍"],
)
def test_frappe_and_the_python_api_agree_on_what_is_blank(note):
    try:
        save("In Progress", "Resolved", new_note=note)
    except Refused:
        assert is_blank(note)
    else:
        assert not is_blank(note)


@pytest.mark.parametrize("note", ["ok", "7", "<p>ठीक किया</p>", "👍", "<p>a &lt; b</p>"])
def test_any_visible_text_is_a_note(note):
    save("In Progress", "Resolved", new_note=note)


def test_a_note_can_be_written_before_the_status_is_changed():
    save("In Progress", "In Progress", new_note=NOTE)
    save("In Progress", "Resolved", old_note=NOTE, new_note=NOTE)


@pytest.mark.parametrize("new_note", ["<p>Better text</p>", "", None, "<p><br></p>"])
@pytest.mark.parametrize("status", ["Open", "In Progress", "Resolved", "Closed"])
def test_a_saved_note_can_never_be_changed_or_removed(status, new_note):
    with pytest.raises(Refused, match="Resolution note is final"):
        save(status, status, old_note=NOTE, new_note=new_note)
    save(status, status, old_note=NOTE, new_note=NOTE)  # a change of something else


def test_a_saved_note_cannot_be_replaced_while_the_ticket_is_resolved():
    with pytest.raises(Refused, match="Resolution note is final"):
        save("In Progress", "Resolved", old_note=NOTE, new_note="<p>Another one</p>")


def test_a_text_that_looks_empty_was_no_note_and_can_be_replaced():
    save("In Progress", "Resolved", old_note="<p><br></p>", new_note=NOTE)


def test_an_old_resolved_ticket_without_a_note_can_still_be_edited():
    save("Resolved", "Resolved")


def test_a_new_ticket_is_not_touched():
    save(None, "Open")


def test_no_status_changes_while_frappe_records_no_history():
    with pytest.raises(Refused, match="history"):
        save("Open", "In Progress", track_changes=0)
    save("Open", "Open", new_note=NOTE, track_changes=0)


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("Open", "Resolved", "cannot go from Open to Resolved. Possible next status: In Progress."),
        ("Resolved", "Open", "cannot go from Resolved to Open."),
    ],
)
def test_the_message_says_what_is_possible(old, new, message):
    with pytest.raises(Refused) as error:
        save(old, new, new_note=NOTE)
    assert str(error.value).endswith(message)
