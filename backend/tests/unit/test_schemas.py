import pytest
from pydantic import ValidationError

from app.schemas import NewTicket

VALID = {
    "title": "VPN client closes on start",
    "description": "It worked yesterday.",
    "category": "Application Error",
    "requester_email": "asha@campus.example",
}


def messages(**changes):
    values = {**VALID, **changes}
    with pytest.raises(ValidationError) as error:
        NewTicket.model_validate({k: v for k, v in values.items() if v is not ...})
    return {str(item["loc"][0]): item["msg"] for item in error.value.errors()}


def test_a_complete_ticket_is_accepted():
    assert NewTicket.model_validate(VALID).model_dump() == VALID


def test_surrounding_spaces_are_removed():
    ticket = NewTicket.model_validate(
        {
            **VALID,
            "title": "  VPN  ",
            "description": "\n text \n",
            "requester_email": " a@b.example ",
        }
    )
    assert (ticket.title, ticket.description, ticket.requester_email) == (
        "VPN",
        "text",
        "a@b.example",
    )


@pytest.mark.parametrize("field", list(VALID))
@pytest.mark.parametrize("value", [..., None, "", "   ", "\u200b"])
def test_every_field_is_required(field, value):
    assert list(messages(**{field: value})) == [field]


@pytest.mark.parametrize(
    "email",
    [
        "asha",
        "asha@",
        "@campus.example",
        "asha@campus",
        "asha@campus..example",
        "asha rao@campus.example",
        "Asha <asha@campus.example>",
        "a@campus.example, b@campus.example",
        "äsha@campus.example",
        "a" * 60 + "@" + "b" * 60 + "." + "c" * 30 + ".example",  # longer than Frappe stores
    ],
)
def test_malformed_addresses_are_refused(email):
    assert list(messages(requester_email=email)) == ["requester_email"]


def test_the_title_may_be_as_long_as_frappe_allows_and_no_longer():
    assert NewTicket.model_validate({**VALID, "title": "x" * 140}).title == "x" * 140
    assert list(messages(title="x" * 141)) == ["title"]


def test_a_line_break_in_the_title_becomes_a_space():
    assert NewTicket.model_validate({**VALID, "title": "VPN\r\nfails"}).title == "VPN fails"


@pytest.mark.parametrize("character", ["\x00", "\x07", "\x1b", "\x7f"])
def test_a_title_with_an_invisible_control_character_is_refused(character):
    assert "control character" in messages(title=f"VPN{character} fails")["title"]


@pytest.mark.parametrize("title", ["Error in <script> tag", "List<String> fails", "<b>x</b>"])
def test_titles_that_frappe_would_shorten_are_refused(title):
    # Frappe removes text in angle brackets from titles without telling anyone.
    assert "angle brackets" in messages(title=title)["title"]


@pytest.mark.parametrize("title", ["a < b", "if a<b then", "I <3 this", "x -> y", 'R&D "x"'])
def test_other_uses_of_the_signs_are_accepted(title):
    assert NewTicket.model_validate({**VALID, "title": title}).title == title


def test_an_unknown_category_is_refused():
    assert list(messages(category="Plumbing")) == ["category"]


def test_a_client_cannot_choose_the_status_of_a_new_ticket():
    assert list(messages(status="Resolved")) == ["status"]


@pytest.mark.parametrize("email", ["asha@campus.test", "o'brien+vpn@sub.campus.example"])
def test_unusual_but_valid_addresses_are_accepted(email):
    # ".test" is reserved for invented addresses, which is what this project uses.
    assert NewTicket.model_validate({**VALID, "requester_email": email}).requester_email == email


def test_every_kind_of_line_break_is_kept_as_one():
    ticket = NewTicket.model_validate({**VALID, "description": "a\r\nb\rc\nd"})
    assert ticket.description == "a\nb\nc\nd"
