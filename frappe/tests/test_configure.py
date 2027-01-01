"""The two steps of configure.py that bring the workflow rules into Frappe."""

import copy

import pytest

import configure
from frappe_rest import FrappeError

SCRIPT, PAGE, TEMPLATE = "Server Script", "HD Form Script", "HD Ticket Template"
PROPERTY = "Property Setter"
OWN_FIELD = {"fieldname": "customer", "visible_to": "Everyone", "required": 1}


class FakeFrappe:
    """Keeps records in memory, with the methods of FrappeRest that these steps use."""

    def __init__(self, scripts_enabled=True):
        self.scripts_enabled = scripts_enabled
        self.records = {(TEMPLATE, "Default"): {"fields": [OWN_FIELD]}}
        self.writes = 0

    def call(self, method):
        assert method == "frappe.core.doctype.server_script.server_script.enabled"
        return self.scripts_enabled

    def get(self, doctype, name):
        return copy.deepcopy(self.records.get((doctype, name)))

    def create(self, doctype, values):
        self.writes += 1
        name = values.get("name") or values.get("__newname")
        if doctype == PROPERTY:  # Frappe names these itself
            name = "{doc_type}-{field_name}-{property}".format(**values)
        self.records[doctype, name] = values

    def update(self, doctype, name, values):
        self.writes += 1
        self.records[doctype, name] |= values


def test_the_rules_are_stored_and_active():
    frappe = FakeFrappe()
    configure.enforce_workflow(frappe)
    script = frappe.get(SCRIPT, "Campus Ticket Rules")
    assert script["script"] == (configure.HERE / "ticket_rules.py").read_text()
    assert script["reference_doctype"] == "HD Ticket"
    assert script["doctype_event"] == "Before Validate"
    assert script["disabled"] == 0


def test_nothing_is_stored_while_frappe_does_not_run_scripts():
    # Frappe would then refuse every save of a ticket, also new ones.
    frappe = FakeFrappe(scripts_enabled=False)
    with pytest.raises(FrappeError, match="set-config -gp server_script_enabled 1"):
        configure.enforce_workflow(frappe)
    assert frappe.writes == 0


def test_a_script_that_was_switched_off_or_edited_is_repaired(capsys):
    frappe = FakeFrappe()
    configure.enforce_workflow(frappe)
    frappe.records[SCRIPT, "Campus Ticket Rules"] |= {"disabled": 1, "script": "pass"}
    configure.enforce_workflow(frappe)
    script = frappe.get(SCRIPT, "Campus Ticket Rules")
    assert (script["disabled"], "NEXT_STATUS" in script["script"]) == (0, True)
    assert "updated" in capsys.readouterr().out


def test_the_ticket_page_is_adapted_for_agents_only():
    frappe = FakeFrappe()
    configure.adapt_ticket_page(frappe)
    script = frappe.get(PAGE, "Campus Resolution Note")
    assert script["script"] == (configure.HERE / "resolution_note.js").read_text()
    assert (script["dt"], script["apply_to"], script["enabled"]) == ("HD Ticket", "Form", 1)
    assert (script["apply_to_customer_portal"], script["apply_on_new_page"]) == (0, 0)


def test_the_earlier_input_in_the_sidebar_is_replaced_and_other_fields_are_kept(capsys):
    # Two inputs for one field would confuse, and the one in the sidebar can be saved too late.
    frappe = FakeFrappe()
    frappe.records[TEMPLATE, "Default"]["fields"].append({"fieldname": "resolution_details"})
    configure.adapt_ticket_page(frappe)
    assert frappe.get(TEMPLATE, "Default")["fields"] == [OWN_FIELD]
    assert "removed" in capsys.readouterr().out


@pytest.mark.parametrize("field", ["status", "resolution_details"])
def test_status_and_note_cannot_be_edited_like_other_fields(field):
    # Helpdesk leaves read-only fields out where an agent changes many tickets at once.
    frappe = FakeFrappe()
    configure.adapt_ticket_page(frappe)
    setting = frappe.get(PROPERTY, f"HD Ticket-{field}-read_only")
    assert (setting["doc_type"], setting["field_name"]) == ("HD Ticket", field)
    assert (setting["property"], setting["value"]) == ("read_only", "1")


def test_a_second_run_changes_nothing():
    frappe = FakeFrappe()
    configure.enforce_workflow(frappe)
    configure.adapt_ticket_page(frappe)
    first_run = frappe.writes
    configure.enforce_workflow(frappe)
    configure.adapt_ticket_page(frappe)
    assert frappe.writes == first_run
