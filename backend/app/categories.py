"""The application's categories. Each one is an HD Ticket Type of the same name in Frappe.

`frappe/helpdesk_config.json` creates them there. A unit test keeps the two lists equal.
"""

from enum import StrEnum


class Category(StrEnum):
    ACCOUNT_ACCESS = "Account Access"
    SOFTWARE_INSTALLATION = "Software Installation"
    APPLICATION_ERROR = "Application Error"
    PERFORMANCE = "Performance"
    LICENSING = "Licensing"
    OTHER = "Other Software Issue"
