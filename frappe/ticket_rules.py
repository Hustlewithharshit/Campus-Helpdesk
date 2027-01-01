# ruff: noqa: F821
# The workflow rules of Campus Helpdesk. Frappe runs this script before every save of a ticket, no
# matter whether the change comes from Frappe's own pages, the Python API or another program. If a
# rule is broken, frappe.throw shows the message and nothing is saved: no change and no history.
#
# frappe/configure.py stores this text in Frappe as the Server Script "Campus Ticket Rules". Frappe
# provides "doc" (the ticket) and "frappe". Such a script cannot import anything. The Python API has
# the same rules in backend/app/workflow.py, and a test compares both.

NEXT_STATUS = {"Open": "In Progress", "In Progress": "Resolved"}

# Letters and signs that have no visible form.
EMPTY_LETTERS = " \u115f\u1160\u2800\u3164\uffa0"

old = doc.get_doc_before_save()  # None for a new ticket. Helpdesk always starts those as Open.
if old:
    status_changed = doc.status != old.status
    note_changed = doc.resolution_details != old.resolution_details

    if status_changed and doc.status != NEXT_STATUS.get(old.status):
        message = f"A ticket cannot go from {old.status} to {doc.status}."
        if old.status in NEXT_STATUS:
            message += f" Possible next status: {NEXT_STATUS[old.status]}."
        frappe.throw(message, title="Status not changed")

    if status_changed and not doc.meta.track_changes:
        frappe.throw(
            "Frappe would record no history, because Track Changes is off for HD Ticket.",
            title="Status not changed",
        )

    # The note is stored as HTML, so "<p><br></p>" is an empty note.
    has_text = {}
    for when, note in {"before": old.resolution_details, "now": doc.resolution_details}.items():
        has_text[when] = False
        for character in frappe.utils.strip_html(note or "").replace("&nbsp;", " "):
            if character.isprintable() and character not in EMPTY_LETTERS:
                has_text[when] = True

    if note_changed and has_text["before"]:
        frappe.throw(
            "The resolution note is already saved. It cannot be changed or removed.",
            title="Resolution note is final",
        )

    if doc.status == "Resolved" and (status_changed or note_changed) and not has_text["now"]:
        frappe.throw(
            "A resolution note is required to resolve a ticket.", title="Resolution note missing"
        )
