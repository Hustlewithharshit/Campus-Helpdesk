"""Checks on single values. Each returns the cleaned value or raises an error for that field."""

import re
import unicodedata

from email_validator import EmailNotValidError, validate_email
from pydantic_core import PydanticCustomError

REQUIRED = "This field is required."

# Frappe stores titles and addresses in columns of this size.
MAX_SHORT_TEXT = 140
MAX_LONG_TEXT = 5000

# Frappe removes "<word ...>" from titles without an error, so "List<String> fails" would be
# saved as "List fails". Descriptions and notes are not affected, because they are sent as HTML.
_ANGLE_BRACKETS = re.compile(r"<[^\s<>][^>]*>")

# Printable for Python, although nothing is visible: the space, Hangul fillers and the empty Braille
# pattern. frappe/ticket_rules.py uses the same list.
_EMPTY_LETTERS = " \u115f\u1160\u2800\u3164\uffa0"


def is_blank(text: str | None) -> bool:
    """True if nothing would be visible, also for invisible characters such as U+200B."""
    return all(c in _EMPTY_LETTERS or not c.isprintable() for c in text or "")


def long_text(value: str) -> str:
    value = _tidy(value)
    if is_blank(value):
        raise _error(REQUIRED)
    return _storable(value, MAX_LONG_TEXT)


def note(value: str | None) -> str | None:
    """Tidies a note without requiring one."""
    return None if value is None else _storable(_tidy(value), MAX_LONG_TEXT)


def title(value: str) -> str:
    value = " ".join(value.split())
    if is_blank(value):
        raise _error(REQUIRED)
    if any(unicodedata.category(c) == "Cc" for c in value):
        raise _error("The title contains an invisible control character. Please type it again.")
    if _ANGLE_BRACKETS.search(value):
        raise _error(
            "The title cannot contain text in angle brackets, such as <script>, because Frappe "
            "would remove it. Put it in the description."
        )
    return _storable(value, MAX_SHORT_TEXT)


def email(value: str) -> str:
    if is_blank(value):
        raise _error(REQUIRED)
    try:
        # "Test environment" also accepts the domain .test, reserved for invented addresses.
        address = validate_email(
            value.strip(), check_deliverability=False, allow_smtputf8=False, test_environment=True
        )
    except EmailNotValidError:
        raise _error("Enter a valid email address, such as asha@campus.example.") from None
    # The ASCII form, because Frappe does not accept international domain names.
    return _storable(address.ascii_email, MAX_SHORT_TEXT)


def _tidy(value: str) -> str:
    return value.replace("\r\n", "\n").replace("\r", "\n").strip()


def _storable(value: str, maximum: int) -> str:
    if len(value) > maximum:
        raise _error(f"Use at most {maximum} characters. This has {len(value)}.")
    if any("\ud800" <= character <= "\udfff" for character in value):
        # One half of a character, for which UTF-8 has no form.
        raise _error("This contains a broken character, such as a cut-off emoji. Please remove it.")
    return value


def _error(message: str) -> PydanticCustomError:
    return PydanticCustomError("invalid_value", message)
