"""Some names exist in two places: here and in the script that configures Frappe."""

import json
from pathlib import Path

from app.categories import Category
from app.frappe_mapping import API_USER, API_USER_NAME
from app.workflow import TicketStatus

CONFIG = json.loads(
    (Path(__file__).parents[3] / "frappe" / "helpdesk_config.json").read_text(encoding="utf-8")
)


def test_categories_are_the_ticket_types_configured_in_frappe():
    assert [category.value for category in Category] == CONFIG["ticket_types"]


def test_the_added_status_has_the_name_configured_in_frappe():
    assert TicketStatus.IN_PROGRESS in [row["label_agent"] for row in CONFIG["ticket_statuses"]]


def test_the_api_user_is_the_one_configured_in_frappe():
    assert (API_USER, API_USER_NAME) == (CONFIG["api_user"], CONFIG["api_user_name"])
