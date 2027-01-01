#!/usr/bin/env python3
"""Configures the Frappe site for Campus Helpdesk. Safe to run again: it only changes what differs.

Needs the Administrator password, which it asks for and never stores. It only uses Frappe's own
REST API, so everything it does can also be done by hand (see README.md).
"""

import getpass
import json
import os
import sys
from pathlib import Path

from env_file import read_env, write_env
from frappe_rest import FrappeError, FrappeRest

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "helpdesk_config.json").read_text())
ENV_FILE = HERE.parent / "backend" / ".env"
ENV_EXAMPLE = HERE.parent / "backend" / ".env.example"


def report(state: str, what: str) -> None:
    print(f"  {state:<10} {what}")


def ensure(admin: FrappeRest, doctype: str, name: str, wanted: dict, naming: dict) -> None:
    """Creates the record, or corrects only the values that differ."""
    current = admin.get(doctype, name)
    if current is None:
        admin.create(doctype, {**naming, **wanted})
        report("created", f"{doctype}: {name}")
        return
    changes = {key: value for key, value in wanted.items() if current.get(key) != value}
    if changes:
        admin.update(doctype, name, changes)
        report("updated", f"{doctype}: {name} ({', '.join(changes)})")
    else:
        report("unchanged", f"{doctype}: {name}")


def finish_first_time_setup(admin: FrappeRest) -> None:
    """Sets the region and closes Frappe's setup wizard, which otherwise blocks the Desk pages."""
    region = CONFIG["region"]
    if not _setup_is_complete(admin):
        admin.call(
            "frappe.desk.page.setup_wizard.setup_wizard.complete_app_setup",
            **region,
            enable_telemetry=False,
        )
        if not _setup_is_complete(admin):
            raise FrappeError(0, "", "Frappe did not finish its first-time setup.")
        report("created", f"First-time setup: {', '.join(region.values())}")
        return

    # Frappe stores times without an offset, so the time zone has to be the expected one.
    zone = admin.call("frappe.client.get_time_zone")["time_zone"]
    if zone != region["timezone"]:
        admin.update("System Settings", "System Settings", {"time_zone": region["timezone"]})
        report("updated", f"Time zone: {region['timezone']}, was {zone}")
    else:
        report("unchanged", f"First-time setup, time zone {zone}")


def _setup_is_complete(admin: FrappeRest) -> bool:
    return bool(
        admin.call(
            "frappe.client.get_single_value", doctype="System Settings", field="setup_complete"
        )
    )


def number_tickets_only_once(admin: FrappeRest) -> None:
    """Keeps Frappe from giving the number of a deleted ticket to the next new one.

    With Helpdesk's own numbering (".####") it does so when the newest ticket is deleted. The old
    history is deleted a moment later in the background, by number, together with whatever the new
    ticket has recorded by then. Numbers look the same with "format:" and continue as before.
    """
    where = {"doctype_or_field": "DocType", "doc_type": "HD Ticket", "property": "autoname"}
    wanted = {"value": CONFIG["ticket_numbering"]}
    naming = {**where, "property_type": "Data"}
    ensure(admin, "Property Setter", "HD Ticket-main-autoname", wanted, naming)


def configure_tickets(admin: FrappeRest) -> None:
    for status in CONFIG["ticket_statuses"]:
        ensure(admin, "HD Ticket Status", status["label_agent"], status, {})
    for name in CONFIG["ticket_types"]:
        ensure(admin, "HD Ticket Type", name, {"disabled": 0}, {"name": name})
    if admin.meta("HD Ticket")["track_changes"] != 1:
        raise FrappeError(
            0,
            "",
            "change tracking is off for HD Ticket, so Frappe would record no history. "
            "Turn on Track Changes for HD Ticket in Customize Form, then run this again.",
        )


def enforce_workflow(admin: FrappeRest) -> None:
    """Makes Frappe itself check every change of a ticket, also those made on its own pages."""
    # If the script exists while Frappe does not run scripts, Frappe refuses every save of a ticket,
    # also new ones. So nothing is stored before this is certain.
    if not admin.call("frappe.core.doctype.server_script.server_script.enabled"):
        raise FrappeError(
            0,
            "",
            "Frappe does not run Server Scripts yet, and the workflow rules need them. "
            "Turn them on:\n\n"
            "  cd ~/frappe/frappe-bench\n"
            "  ~/frappe/bench-cli/bin/bench set-config -gp server_script_enabled 1\n\n"
            "Then stop Frappe with Ctrl+C, start it again and repeat this command.",
        )
    script = {
        "script_type": "DocType Event",
        "reference_doctype": "HD Ticket",
        "doctype_event": "Before Validate",
        "disabled": 0,
        "script": (HERE / "ticket_rules.py").read_text(encoding="utf-8"),
    }
    name = CONFIG["rules_script"]
    ensure(admin, "Server Script", name, script, {"name": name})


def adapt_ticket_page(admin: FrappeRest) -> None:
    """Replaces the status menu on Helpdesk's own ticket page by a button for the next step."""
    script = {
        "dt": "HD Ticket",
        "apply_to": "Form",
        "enabled": 1,
        "apply_to_customer_portal": 0,
        "apply_on_new_page": 0,
        "script": (HERE / "resolution_note.js").read_text(encoding="utf-8"),
    }
    name = CONFIG["page_script"]
    ensure(admin, "HD Form Script", name, script, {"__newname": name})

    # Status and note change only through these buttons. Helpdesk and Frappe leave read-only fields
    # out where someone edits many tickets at once, and show them as text in the detailed form.
    for field in ("status", "resolution_details"):
        where = {"doctype_or_field": "DocField", "doc_type": "HD Ticket", "field_name": field}
        naming = {**where, "property": "read_only", "property_type": "Check"}
        ensure(admin, "Property Setter", f"HD Ticket-{field}-read_only", {"value": "1"}, naming)

    # An earlier version showed the note as a line in the sidebar. That was easy to overlook, and
    # Helpdesk saves such a line only when the cursor leaves it, which can be too late for Resolved.
    fields = admin.get("HD Ticket Template", "Default")["fields"]
    others = [row for row in fields if row["fieldname"] != "resolution_details"]
    if others != fields:
        admin.update("HD Ticket Template", "Default", {"fields": others})
        report("removed", "Ticket page: note in the sidebar, replaced by the button")


def configure_api_user(admin: FrappeRest) -> None:
    role, user = CONFIG["api_role"], CONFIG["api_user"]
    ensure(admin, "Role", role, {"desk_access": 0}, {"role_name": role})
    allow_reading_history(admin, role)

    roles = {"Agent", role}
    current = admin.get("User", user)
    if current is None:
        admin.create(
            "User",
            {
                "email": user,
                "first_name": CONFIG["api_user_name"],
                "send_welcome_email": 0,
                "roles": [{"role": name} for name in sorted(roles)],
            },
        )
        report("created", f"User: {user}")
    elif roles - {row["role"] for row in current["roles"]}:
        admin.update("User", user, {"roles": [{"role": name} for name in sorted(roles)]})
        report("updated", f"User: {user} (roles)")
    else:
        report("unchanged", f"User: {user}")

    if admin.list("HD Agent", ["name"], [["user", "=", user]]):
        report("unchanged", f"HD Agent: {user}")
    else:
        admin.create("HD Agent", {"user": user, "agent_name": CONFIG["api_user_name"]})
        report("created", f"HD Agent: {user}")


def allow_reading_history(admin: FrappeRest, role: str) -> None:
    """Agents cannot read Version records. Grant this role read access and nothing else."""
    manager = "frappe.core.page.permission_manager.permission_manager"
    # These are the permissions Frappe switches on by itself when a rule is added.
    extras = ["report", "export", "email", "print", "share"]
    where = [["parent", "=", "Version"], ["role", "=", role], ["permlevel", "=", 0]]
    rules = admin.list("Custom DocPerm", ["read", *extras], where)
    if not rules:
        admin.call(f"{manager}.add", parent="Version", role=role, permlevel=0)
        rules = admin.list("Custom DocPerm", ["read", *extras], where)
        state = "created"
    else:
        state = "unchanged"
    for extra in extras:
        if rules[0][extra]:
            admin.call(
                f"{manager}.update", doctype="Version", role=role, permlevel=0, ptype=extra, value=0
            )
            state = "created" if state == "created" else "updated"
    report(state, f"Permission: {role} can read Version")


def configure_key(admin: FrappeRest, url: str) -> None:
    user = CONFIG["api_user"]
    env = read_env(ENV_FILE)
    token = f"{env.get('FRAPPE_API_KEY')}:{env.get('FRAPPE_API_SECRET')}"
    try:
        if FrappeRest(url, token).call("frappe.auth.get_logged_user") == user:
            report("unchanged", "Key in backend/.env")
            return
    except FrappeError:
        pass  # missing or no longer valid, so make a new one
    keys = admin.call("frappe.core.doctype.user.user.generate_keys", user=user)
    api_key = keys.get("api_key") or admin.get("User", user)["api_key"]
    write_env(
        ENV_FILE,
        ENV_EXAMPLE,
        {
            "FRAPPE_API_KEY": api_key,
            "FRAPPE_API_SECRET": keys["api_secret"],
        },
    )
    report("created", "Key, saved in backend/.env (not shown here)")


def main() -> int:
    url = (read_env(ENV_FILE) or read_env(ENV_EXAMPLE))["FRAPPE_URL"]
    password = os.environ.get("FRAPPE_ADMIN_PASSWORD") or getpass.getpass(
        "Frappe Administrator password: "
    )
    admin = FrappeRest(url)
    print(f"Configuring {url}")
    try:
        admin.login("Administrator", password)
        finish_first_time_setup(admin)
        number_tickets_only_once(admin)
        configure_tickets(admin)
        enforce_workflow(admin)
        adapt_ticket_page(admin)
        configure_api_user(admin)
        configure_key(admin, url)
    except FrappeError as error:
        print(f"\nERROR: {error}", file=sys.stderr)
        return 1
    print("\nDone. Check the result with: python3 frappe/verify.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
