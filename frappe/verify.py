#!/usr/bin/env python3
"""Checks that the running Frappe site is what this project needs. Changes nothing.

Uses the low-privilege key in backend/.env, so it sees exactly what the Python API sees.
Exit code 0 means every check passed.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

from env_file import read_env
from frappe_rest import FrappeError, FrappeRest

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "helpdesk_config.json").read_text())
VERSIONS = read_env(HERE / "versions.env")
ENV_FILE = HERE.parent / "backend" / ".env"
BENCH = Path(os.environ.get("CAMPUS_HOME", Path.home() / "frappe")) / "frappe-bench"

# The fields the application uses, as they must exist on the installed site.
SCHEMA = {
    "HD Ticket": {
        "subject": {"fieldtype": "Data", "reqd": 1},
        "description": {"fieldtype": "Text Editor", "set_only_once": 1},
        "raised_by": {"fieldtype": "Data", "options": "Email"},
        "ticket_type": {"fieldtype": "Link", "options": "HD Ticket Type"},
        "status": {
            "fieldtype": "Link",
            "options": "HD Ticket Status",
            "reqd": 1,
            "read_only": 1,
        },
        "resolution_details": {"fieldtype": "Text Editor", "read_only": 1},
        "source": {"fieldtype": "Select"},
    },
    "HD Ticket Status": {
        "label_agent": {"fieldtype": "Data", "reqd": 1},
        "category": {"fieldtype": "Select", "options": "Open\nPaused\nResolved"},
        "enabled": {"fieldtype": "Check"},
    },
    "HD Ticket Type": {"disabled": {"fieldtype": "Check"}},
    "Version": {
        "ref_doctype": {"fieldtype": "Link", "options": "DocType"},
        "docname": {"fieldtype": "Data"},
        "data": {"fieldtype": "Code"},
    },
}


class Report:
    def __init__(self):
        self.passed = self.failed = 0

    def section(self, title: str) -> None:
        print(f"\n{title}")

    def check(self, name: str, ok: bool, detail: object = "") -> bool:
        self.passed += ok
        self.failed += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail != "" else ""))
        return ok


def status_of(client: FrappeRest, method: str, path: str) -> int:
    """The HTTP status of a request that is expected to be refused."""
    try:
        client.request(method, path)
        return 200
    except FrappeError as error:
        return error.status


def check_services(report: Report, url: str) -> bool:
    report.section("Services")
    try:
        FrappeRest(url).request("GET", "/api/method/ping")
    except FrappeError as error:
        report.check("Frappe answers", False, f"{error}. Is start.sh running?")
        return False
    return report.check("Frappe answers", True, url)


def check_access(report: Report, url: str, token: str) -> FrappeRest | None:
    report.section("Access")
    tickets = "/api/resource/HD Ticket"
    anonymous = status_of(FrappeRest(url), "GET", tickets)
    report.check("Tickets are refused without a key", anonymous in (401, 403), anonymous)
    wrong = status_of(FrappeRest(url, "wrong:key"), "GET", tickets)
    report.check("Tickets are refused with a wrong key", wrong == 401, wrong)

    client = FrappeRest(url, token)
    try:
        user = client.call("frappe.auth.get_logged_user")
    except FrappeError as error:
        report.check("The key in backend/.env works", False, f"{error}. Run frappe/configure.py")
        return None
    same_user = report.check("The key belongs to the API user", user == CONFIG["api_user"], user)
    return client if same_user else None


def check_versions(report: Report, client: FrappeRest) -> None:
    report.section("Versions")
    installed = client.call("frappe.utils.change_log.get_versions")
    for app in ("frappe", "helpdesk"):
        expected = VERSIONS[f"{app.upper()}_TAG"].removeprefix("v")
        actual = installed.get(app, {}).get("version", "not installed")
        report.check(f"{app} is {expected}", actual == expected, actual)

    if not BENCH.is_dir():
        print(f"  SKIP  Commit IDs, because {BENCH} is not on this computer")
        return
    for app in ("frappe", "telephony", "helpdesk"):
        expected = VERSIONS[f"{app.upper()}_COMMIT"]
        command = ["git", "-C", str(BENCH / "apps" / app), "rev-parse", "HEAD"]
        actual = subprocess.run(command, capture_output=True, text=True).stdout.strip()  # noqa: S603
        report.check(f"{app} commit is {expected[:12]}", actual == expected, actual[:12])


def check_schema(report: Report, client: FrappeRest) -> None:
    report.section("Schema of the installed site")
    for doctype, fields in SCHEMA.items():
        installed = {field["fieldname"]: field for field in client.meta(doctype)["fields"]}
        for name, expected in fields.items():
            actual = {key: installed.get(name, {}).get(key) for key in expected}
            shown = ", ".join(str(value).replace("\n", "/") for value in actual.values())
            report.check(f"{doctype}.{name}", actual == expected, shown)


def check_configuration(report: Report, client: FrappeRest) -> None:
    report.section("Configuration")
    rows = client.list("HD Ticket Status", ["name", "category", "enabled"])
    statuses = {row["name"]: row for row in rows}
    for name, category in {"Open": "Open", "In Progress": "Open", "Resolved": "Resolved"}.items():
        row = statuses.get(name)
        ok = bool(row) and row["enabled"] == 1 and row["category"] == category
        report.check(f"Status {name}: enabled, category {category}", ok, row or "missing")
    default = client.call(
        "frappe.client.get_single_value", doctype="HD Settings", field="default_ticket_status"
    )
    report.check("New tickets start as Open", default == "Open", default)

    types = {row["name"] for row in client.list("HD Ticket Type", ["name"], [["disabled", "=", 0]])}
    for name in CONFIG["ticket_types"]:
        report.check(f"Ticket type {name}", name in types)

    tracked = client.meta("HD Ticket")["track_changes"]
    report.check("Change tracking is on for HD Ticket", tracked == 1, tracked)
    numbering = client.meta("HD Ticket")["autoname"]
    wanted = CONFIG["ticket_numbering"]
    report.check("Ticket numbers are never used twice", numbering == wanted, numbering)
    zone = client.call("frappe.client.get_time_zone")["time_zone"]
    report.check(
        f"Time zone is {CONFIG['region']['timezone']}", zone == CONFIG["region"]["timezone"], zone
    )


def check_workflow_rules(report: Report, client: FrappeRest) -> None:
    report.section("Workflow rules in Frappe")
    if BENCH.is_dir():
        settings = json.loads((BENCH / "sites" / "common_site_config.json").read_text())
        report.check("Frappe runs Server Scripts", bool(settings.get("server_script_enabled")))
    else:
        print(f"  SKIP  Server Scripts, because {BENCH} is not on this computer")
    # What Helpdesk gives to the ticket page of every agent.
    page = client.call("helpdesk.helpdesk.doctype.hd_ticket.api.get_ticket_customizations")
    script = (HERE / "resolution_note.js").read_text(encoding="utf-8")
    report.check("The ticket page offers the next step", script in (page["_form_script"] or []))
    # The API user must not see scripts, so this key cannot check the rules themselves.
    print(f'  NOTE  "{CONFIG["rules_script"]}" is checked by python3 frappe/configure.py')


def check_permissions(report: Report, client: FrappeRest) -> None:
    report.section("Permissions of the API user")
    allowed = [("read", "HD Ticket"), ("create", "HD Ticket"), ("write", "HD Ticket")]
    allowed += [("read", "Version")]
    refused = [("delete", "HD Ticket")]
    refused += [("create", "HD Ticket Status"), ("write", "HD Ticket Status")]
    refused += [("create", "Version"), ("write", "Version"), ("delete", "Version")]
    refused += [("create", "User"), ("write", "User", "Administrator")]

    def may(permission: str, doctype: str, record: str = "") -> bool:
        arguments = {"doctype": doctype, "docname": record, "perm_type": permission}
        return client.call("frappe.client.has_permission", **arguments)["has_permission"]

    for rule in allowed:
        report.check("Can " + " ".join(rule), may(*rule))
    for rule in refused:
        report.check("Cannot " + " ".join(rule), not may(*rule))


def main() -> int:
    env = read_env(ENV_FILE) or read_env(ENV_FILE.with_name(".env.example"))
    url = env["FRAPPE_URL"]
    report = Report()
    if check_services(report, url):
        client = check_access(report, url, f"{env['FRAPPE_API_KEY']}:{env['FRAPPE_API_SECRET']}")
        if client:
            for check in (
                check_versions,
                check_schema,
                check_configuration,
                check_workflow_rules,
                check_permissions,
            ):
                try:
                    check(report, client)
                except FrappeError as error:
                    report.check("Frappe allowed this check", False, error)
    print(f"\n{report.passed} passed, {report.failed} failed")
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
