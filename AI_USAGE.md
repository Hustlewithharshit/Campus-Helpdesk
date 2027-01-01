# AI usage

I used Claude (Anthropic) for this project. It wrote the code, the tests and the documents. I set the requirements and limits and decided what to accept. The prompts are excerpts in their original words.

## 1. Programming task: status and history that cannot drift apart

**Prompt**

> Implement and verify the complete integration between the Python API and Frappe Helpdesk. […] Never claim atomicity without evidence.

**Accepted.** One `PUT` with status and note, and Frappe's built-in `Version` record as history. Frappe saves both in one transaction. A custom Frappe application was the alternative, but it was not needed.

**Changed.** The first version passed its tests. Checking the stored records, as the prompt demanded, then showed two gaps:

- Frappe used the number of a deleted ticket again, and the new ticket could lose its history. The ticket numbering was changed.
- A note that had been entered in Helpdesk before was missing from the history. It is now followed through all records.

**Verified.** Tests with a real Frappe let the database refuse either write and then read what is stored: nothing had changed.

**Where:** `change_status` in `backend/app/ticket_service.py`, `history` in `backend/app/frappe_mapping.py`, `frappe/helpdesk_config.json`, `backend/tests/integration/test_real_frappe.py`.

## 2. Other task: checking the project against the assignment

*Here my judgment changed the outcome.*

**Prompt**

> Compare the implementation against every requirement in the original assignment PDF. Identify what is complete, partially complete, missing or cannot be verified without running the application.

**Accepted.** The comparison, and the corrections to wrong statements in the documents.

**Rejected.** The AI had also listed extras that the assignment does not ask for: ticket counts, paging, a health check, a confirmation before resolving and additional history data. It suggested keeping them as useful for the demo. I had them removed, because I wanted a minimal project that follows the assignment and not an overengineered one. The API went from eight operations to six.

**Verified.** Every requirement was compared with the code again, and all tests of the required functions passed after the removal.

**Where:** `backend/app/routes.py`, `frontend/src/pages/Dashboard.jsx`.

---

The AI ran the tests, on an Ubuntu 26.04 test system. `README.md`, "Known limitations", says what was not tested.
