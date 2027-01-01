"""Translation between the application's terms and Frappe's."""

import json
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app import frappe_mapping as mapping
from app.categories import Category
from app.errors import FrappeFailed
from app.schemas import NewTicket
from app.workflow import TicketStatus

INDIA = ZoneInfo("Asia/Kolkata")

# A real answer of the installed site, without the fields we ignore, except two as examples.
# Frappe leaves out empty fields, so an unresolved ticket has no "resolution_details" at all.
DOC = {
    "name": "0008",
    "subject": "VPN client closes",
    "description": "First line<br>a &lt; b &amp; c",
    "raised_by": "asha@campus.example",
    "ticket_type": "Application Error",
    "status": "In Progress",
    "creation": "2026-12-27 19:04:22.861234",
    "modified": "2026-12-27 19:04:22.925282",
    "key": "a-secret-feedback-key",
}


def version(changed, creation="2026-12-27 19:04:22.968588", owner="Administrator"):
    return {"data": json.dumps({"changed": changed}), "creation": creation, "owner": owner}


def test_a_new_ticket_in_frappes_terms():
    ticket = NewTicket(
        title="VPN client closes",
        description="First line\na < b & c <script>",
        category="Application Error",
        requester_email="asha@campus.example",
    )
    # No status: Helpdesk always starts with Open, whatever is sent.
    assert mapping.new_ticket(ticket) == {
        "subject": "VPN client closes",
        "description": "First line<br>a &lt; b &amp; c &lt;script&gt;",
        "ticket_type": "Application Error",
        "raised_by": "asha@campus.example",
        "source": "Portal",
    }


def test_a_change_of_status_carries_the_version_it_is_based_on():
    values = mapping.status_change(TicketStatus.IN_PROGRESS, None, "2026-12-27 19:04:22.925282")
    assert values == {"status": "In Progress", "modified": "2026-12-27 19:04:22.925282"}


def test_the_resolution_note_is_part_of_the_same_change():
    values = mapping.status_change(TicketStatus.RESOLVED, "Done\nx < y", "2026-12-27 19:04:22")
    assert values["resolution_details"] == "Done<br>x &lt; y"


def test_a_ticket_in_the_applications_terms():
    ticket = mapping.ticket(DOC, INDIA)
    assert ticket.model_dump() == {
        "id": "0008",
        "title": "VPN client closes",
        "description": "First line\na < b & c",
        "category": Category.APPLICATION_ERROR,
        "requester_email": "asha@campus.example",
        "status": "In Progress",
        "resolution_note": None,
        "allowed_statuses": [TicketStatus.RESOLVED],
        "created_at": datetime(2026, 12, 27, 19, 4, 22, 861234, tzinfo=INDIA),
        "updated_at": datetime(2026, 12, 27, 19, 4, 22, 925282, tzinfo=INDIA),
    }


def test_times_carry_the_offset_of_the_site():
    offset = mapping.ticket(DOC, INDIA).created_at.utcoffset()
    assert offset == timedelta(hours=5, minutes=30)


@pytest.mark.parametrize("ticket_type", ["", None, "Bug", "Unspecified"])
def test_a_type_that_is_not_one_of_our_categories_becomes_none(ticket_type):
    assert mapping.ticket({**DOC, "ticket_type": ticket_type}, INDIA).category is None


def test_an_empty_note_becomes_none():
    assert mapping.ticket({**DOC, "resolution_details": ""}, INDIA).resolution_note is None


@pytest.mark.parametrize(
    "text",
    [
        "one\ntwo\n\n\nfive",
        "a < b & c > d",
        "&lt; typed literally &amp;",
        "<p>not markup</p>",
        "https://campus.example/?a=1&b=2",
        "  indented",
        "ünï 🎓",
    ],
)
def test_text_survives_the_way_to_frappe_and_back(text):
    assert mapping.html_to_text(mapping.text_to_html(text)) == text.strip()


def test_formatted_text_written_in_helpdesk_becomes_readable_text():
    html = (
        '<div class="ql-editor"><p>Hello <b>team</b>,</p>\n<ul><li>one</li><li>two</li></ul>'
        "<script>alert(1)</script><p>bye</p></div>"
    )
    assert mapping.html_to_text(html) == "Hello team,\none\ntwo\nbye"


def test_a_line_break_between_words_in_markup_is_a_space():
    assert mapping.html_to_text("<b>one</b>\n<b>two</b> three\nfour") == "one two three four"


@pytest.mark.parametrize(
    ("html", "text"),
    [
        # Written like the welcome ticket that Helpdesk creates on every new site.
        ('\n<div style="">\nHey there,\n<br><br>\nThis is a sample.\n</div>\n', None),
        ("<div>\n    Hey there,\n    <br><br>\n    This is a sample.\n</div>", None),
        ("<p>one</p>\n\n  <p>\n two</p>", "one\ntwo"),
        ("<p>one\n<b>\ntwo</b></p>", "one two"),
        # Our own text has no line breaks in the markup, so these spaces were typed.
        ("one<br>  two   three", "one\n  two   three"),
    ],
)
def test_a_line_break_in_the_markup_adds_no_space_at_the_edge_of_a_line(html, text):
    assert mapping.html_to_text(html) == (text or "Hey there,\n\nThis is a sample.")


def test_history_lists_only_changes_of_status_with_their_note():
    rows = [
        version([["agent_group", None, "Support"]], creation="2026-12-27 19:04:22.900000"),
        version([["status", "Open", "In Progress"]], creation="2026-12-27 19:04:22.925282"),
        version(
            [
                ["status", "In Progress", "Resolved"],
                ["status_category", "Open", "Resolved"],
                ["resolution_details", None, "Reinstalled<br>twice"],
            ]
        ),
    ]
    first, second = mapping.history(rows, DOC, INDIA)
    assert (first.from_status, first.to_status, first.resolution_note) == (
        "Open",
        "In Progress",
        None,
    )
    assert (second.from_status, second.to_status) == ("In Progress", "Resolved")
    assert second.resolution_note == "Reinstalled\ntwice"
    assert second.changed_at == datetime(2026, 12, 27, 13, 34, 22, 968588, tzinfo=UTC)


@pytest.mark.parametrize(
    ("user", "shown"),
    [
        (mapping.API_USER, "Campus Helpdesk API"),
        ("Administrator", "Administrator"),
        # Students see the history, so it does not show anyone's address.
        ("ravi.kumar@campus.example", "ravi.kumar"),
    ],
)
def test_history_names_who_made_a_change_but_no_email_address(user, shown):
    row = version([["status", "Open", "In Progress"]], owner=user)
    assert [entry.changed_by for entry in mapping.history([row], DOC, INDIA)] == [shown]


def note_of_the_resolution(rows, stored_note):
    doc = {**DOC, "resolution_details": stored_note}
    entries = mapping.history(rows, doc, INDIA)
    return next(e.resolution_note for e in entries if e.to_status == "Resolved")


RESOLVE = version([["status", "In Progress", "Resolved"]])


def test_a_note_that_was_already_there_is_shown_with_the_resolution():
    # Frappe records only what a save changes. An agent may have entered the same note before.
    assert note_of_the_resolution([RESOLVE], "Reinstalled") == "Reinstalled"
    earlier = version([["resolution_details", None, "Reinstalled"]])
    assert note_of_the_resolution([earlier, RESOLVE], "Reinstalled") == "Reinstalled"


def test_a_note_changed_after_the_resolution_does_not_change_the_history():
    later = version([["resolution_details", "Reinstalled", "Reinstalled twice"]])
    assert note_of_the_resolution([RESOLVE, later], "Reinstalled twice") == "Reinstalled"


def test_a_resolution_without_a_note_shows_none():
    later = version([["resolution_details", None, "Added later"]])
    assert note_of_the_resolution([RESOLVE, later], "Added later") is None


def test_a_record_without_field_changes_is_not_an_error():
    rows = [{**version([]), "data": '{"created_by":"x"}'}]
    assert mapping.history(rows, DOC, INDIA) == []


@pytest.mark.parametrize(
    "broken",
    [
        {"creation": "yesterday"},
        {"creation": None},
        {"name": None},
        {"status": None},
        {"subject": 5},
    ],
)
def test_an_unusable_ticket_is_reported_instead_of_guessed(broken):
    with pytest.raises(FrappeFailed):
        mapping.ticket({**DOC, **broken}, INDIA)


def test_optional_fields_may_be_missing():
    # As in a ticket that an agent created in Helpdesk with a title only.
    doc = {k: DOC[k] for k in ("name", "subject", "status", "creation", "modified")}
    ticket = mapping.ticket(doc, INDIA)
    assert (ticket.description, ticket.category, ticket.requester_email) == ("", None, None)


def test_a_missing_field_is_reported():
    with pytest.raises(FrappeFailed):
        mapping.ticket({k: v for k, v in DOC.items() if k != "status"}, INDIA)


@pytest.mark.parametrize("data", [None, "not json", '{"changed": [["status", "Open"]]}', "[]"])
def test_an_unusable_history_record_is_reported_instead_of_skipped(data):
    # Skipping it would show a history that looks complete but is not.
    with pytest.raises(FrappeFailed):
        mapping.history([{**version([]), "data": data}], DOC, INDIA)
