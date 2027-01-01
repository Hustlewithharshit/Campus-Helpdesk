# Campus Helpdesk

A small helpdesk for a campus. Students and staff report software issues, and the support team takes each one from **Open** through **In Progress** to **Resolved**.

It was built for the *Software Developer Internship Assignment 2026-27*. Frappe Helpdesk is the system of record for tickets and their history. A Python API stands between it and a React interface.

**Contents:** [Features](#features) · [Who does what](#who-does-what) · [Architecture](#architecture) · [Versions](#technology-stack-and-exact-versions) · [Structure](#project-structure) · [Setup](#setup-from-a-fresh-clone) · [Environment variables](#environment-variables) · [Verification checklist](#manual-verification-checklist) · [Status and history](#how-status-and-history-stay-consistent) · [Troubleshooting](#troubleshooting) · [Limitations](#known-limitations)

## Features

| Feature | What it does |
|---|---|
| Create a ticket | Title, description, category and requester email. Python checks required fields and the email format |
| Browse tickets | Newest first, with filters for status and category, and a page with the details of each ticket. Resolved tickets show their resolution note |
| Resolve a ticket | Open → In Progress → Resolved. Every other change and a blank resolution note are refused, by Python and by Frappe itself. A saved note and Resolved are final |
| View the history | Each change of status with its time, its resolution note and who made it, stored in Frappe |
| Follow the support team | An open page shows changes made in Frappe within about five seconds, without a reload |

## Who does what

| Who | Where | Can do |
|---|---|---|
| Students and staff | The interface, <http://127.0.0.1:5173> | Create tickets, browse and filter them, follow status, history and resolution note. They have no control that changes a status |
| Support team, daily work | Helpdesk's own pages, <http://helpdesk.localhost:8000/helpdesk> | Start work, write the resolution note, resolve the ticket |
| Support team, demonstration | `http://127.0.0.1:5173/support/tickets/0002`, with the number of a ticket | Change the status from React through Python to Frappe |

**The support address is not protected.** No page links to it, but the project has no login, so anyone who knows the address can open it. It shows the complete way of a status update, which the assignment asks for.

To resolve a ticket in Helpdesk:

1. Open the ticket. Beside its status is one button, always the next step. Choose **Start Progress**.
2. Choose **Resolve Ticket**, type what solved the problem and choose **Confirm Resolution**.

The note is then shown above the messages. It cannot be changed any more, and the ticket cannot be opened again. In a narrow window, the button is in the menu **…**.

## Architecture

```mermaid
flowchart LR
    subgraph browser["Browser"]
        react["React<br/>student pages,<br/>support address"]
        desk["Helpdesk's own pages<br/>for the support team"]
    end
    subgraph python["Python API, port 8001"]
        routes["Routes and<br/>validation"] --> rules["Workflow<br/>rules"] --> client["Frappe client,<br/>holds the API key"]
    end
    subgraph frappe["Frappe Helpdesk, port 8000"]
        script["Rules script,<br/>runs before every<br/>save of a ticket"] --> ticket["HD Ticket<br/>status, note, category"]
        script --> version["Version<br/>history"]
        ticket --> db[("MariaDB")]
        version --> db
    end
    react -- "/api/... as JSON" --> routes
    client -- "REST API, one PUT<br/>per change of status" --> script
    desk --> script
```

- React only knows the address of the interface, <http://127.0.0.1:5173>. The development server passes `/api` on to the Python API.
- Only the Python API has a key for Frappe. It returns just the fields that React needs.
- The workflow rules exist twice, on purpose: in Python (`backend/app/workflow.py`), as the assignment asks, and in Frappe (`frappe/ticket_rules.py`), because the support team also works on Frappe's own pages. A test compares both.
- Status, note and history are saved in one database transaction.
- An open list or ticket page asks the Python API for the current state every five seconds, and Python asks Frappe. Nothing is stored in between, so all pages show what Frappe has saved.

## Technology stack and exact versions

| Part | Component | Version | Commit |
|---|---|---|---|
| System of record | Frappe Framework | 16.68.0 | `1e59ebb8121933131de8bea83d58e8e6c80ac43b` |
| | Frappe Helpdesk | 16.4.0 | `251c77ee432d943c5bba371a517c7b3c858e8346` |
| | Telephony, which Helpdesk requires | 0.0.1 | `ce3eed5283b4145c4d9fd9e79f3fc24aff0a5896` |
| | Bench | 5.32.0 | |
| | Node.js and Yarn, for Frappe only | 24.24.0, 1.22.22 | |
| Python API | Python | 3.14.4 | |
| | FastAPI, Uvicorn | 0.168.5, 0.58.0 | |
| | HTTPX, Pydantic, pydantic-settings, email-validator | 0.29.0, 2.14.4, 2.16.4, 2.4.0 | |
| Interface | React, React Router | 19.3.1, 8.5.5 | |
| | Vite | 8.4.6 | |
| | Node.js, from Ubuntu's packages | 22.22.1 | |
| Tests | pytest | 9.2.0 | |
| | Vitest, Testing Library | 5.1.2, 16.3.3 | |
| System | Ubuntu | 26.04 LTS | |
| | MariaDB, Redis, from Ubuntu's packages | 11.8.6, 8.0.5 | |

Frappe's and Helpdesk's own instructions follow moving branches. Here, `frappe/versions.env` holds the tags and commits, and the install script stops if a downloaded commit differs. All Python packages are fixed in `backend/requirements.txt`, all JavaScript packages in `frontend/package-lock.json`.

## Project structure

```
campus-helpdesk/
├── backend/                 Python API
│   ├── app/
│   │   ├── routes.py            the six operations
│   │   ├── validation.py        checks on single values
│   │   ├── workflow.py          statuses, allowed changes, note rule
│   │   ├── ticket_service.py    creates, lists, reads, changes status
│   │   ├── frappe_client.py     requests to Frappe, authentication, timeouts
│   │   └── frappe_mapping.py    translates Frappe's field names and texts
│   ├── tests/unit/              need no Frappe
│   ├── tests/integration/       use a real Frappe, including forced failures
│   └── .env.example             settings for private access to Frappe
├── frontend/                React interface
│   ├── src/api.js               the only file that makes requests
│   ├── src/pages/               ticket list, new ticket, ticket
│   ├── src/components/          reused parts
│   ├── src/styles/              colours, sizes and layout
│   └── tests/
├── frappe/                  Frappe installation and configuration
│   ├── versions.env             pinned versions
│   ├── install.sh, start.sh     install and start
│   ├── helpdesk_config.json     statuses, categories, role, user
│   ├── ticket_rules.py          workflow rules, run by Frappe itself
│   ├── resolution_note.js       status, next step and note on Helpdesk's ticket page
│   ├── configure.py             applies them
│   └── verify.py                50 checks, changes nothing
├── scripts/                 sample tickets and their loader, consistency demonstration
└── AI_USAGE.md              the two AI-use examples
```

## Prerequisites

- **Ubuntu 26.04 LTS**, because Frappe 16.68.0 needs Python 3.14. The install script refuses other systems. On Windows 11, use WSL 2 as described below. On other systems, a virtual machine with Ubuntu 26.04 should work, but that has not been tried.
- A normal user account that may use `sudo`. Not root.
- 8 GB of memory recommended, 12 GB of free disk space, and an internet connection.
- Free ports: 5173, 8000, 8001, 9000, 11000, 13000.
- `git`. If it is missing: `sudo apt update && sudo apt install -y git`

**On Windows 11**, the whole project runs inside Ubuntu 26.04 under WSL 2, because Frappe does not run on Windows directly:

1. In PowerShell, run `wsl --install Ubuntu-26.04`. Restart if Windows asks for it, then choose a user name and a password for Ubuntu.
2. Open Ubuntu with `wsl -d Ubuntu-26.04` and go to your home folder with `cd ~`.
3. Follow the steps below there, with one such window for each terminal. Keep the project in Ubuntu's own file system, such as `~/campus-helpdesk`, not under `/mnt/c`.
4. Open the addresses below in the Windows browser.

Everything else is installed by the steps below. They change the computer in two places: Ubuntu packages are added, and `/etc/mysql/mariadb.conf.d/99-frappe.cnf` is created. The rest goes into `~/frappe`.

## Setup from a fresh clone

Allow about 15 minutes. **Every block below starts in the project folder**, `campus-helpdesk`.

**1. Clone the repository.** Use its address from GitHub.

```bash
git clone <repository-url> campus-helpdesk
```

**2. Install Frappe and Helpdesk.** Takes about 10 minutes. The script asks you to choose a password for Frappe's Administrator.

```bash
bash frappe/install.sh
```

**3. Start Frappe.** Keep this terminal open.

```bash
bash frappe/start.sh
```

**4. Configure Helpdesk**, in a second terminal. The script asks for the Administrator password. It adds the status In Progress, the categories, the workflow rules and the button for the next step, creates a user for the Python API, and writes that user's key to `backend/.env`.

```bash
python3 frappe/configure.py
```

**5. Check the result.** The last line must be `50 passed, 0 failed`.

```bash
python3 frappe/verify.py
```

**6. Install and start the Python API.** Keep this terminal open.

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --port 8001 --no-access-log
```

<http://127.0.0.1:8001/api/tickets> must show the tickets in Frappe, so far only "Welcome to Helpdesk". An error message says what is wrong.

**7. Install and start the interface**, in a third terminal. Keep it open.

```bash
cd frontend
npm ci
npm run dev
```

**8. Load the sample tickets**, in a fourth terminal.

```bash
python3 scripts/load_sample_data.py
```

It adds 24 fictional tickets in all categories and statuses, through the Python API, so their history is real. Running it again adds nothing twice.

**9. Open <http://127.0.0.1:5173>.** Helpdesk itself is at <http://helpdesk.localhost:8000/helpdesk>, user `Administrator`. It creates one ticket of its own, "Welcome to Helpdesk", which also appears in the interface.

The install and configure steps are safe to repeat. Finished steps are skipped, and correct settings are left alone.

### Start again later

Three terminals, each in the project folder. The order does not matter. Stop each one with `Ctrl+C`.

```bash
bash frappe/start.sh
```

```bash
cd backend && .venv/bin/uvicorn app.main:app --port 8001 --no-access-log
```

```bash
cd frontend && npm run dev
```

## Environment variables

`python3 frappe/configure.py` creates `backend/.env` with a fresh key. **Nothing has to be filled in by hand.** Git ignores the file, and only the user who created it can read it. `backend/.env.example` shows its form, with placeholders only.

**`backend/.env`**, read by the Python API:

| Variable | Needed | Default | Meaning |
|---|---|---|---|
| `FRAPPE_URL` | Yes | | Where the Python API reaches Frappe. Usually `http://127.0.0.1:8000` |
| `FRAPPE_API_KEY` | Yes | | Key of the user `campus-api@campus.example` |
| `FRAPPE_API_SECRET` | Yes | | Secret for that key. Never commit or share it |
| `FRAPPE_TIMEOUT_SECONDS` | No | `10` | How long to wait for Frappe |
| `LOG_LEVEL` | No | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. `INFO` shows one line per request and per call to Frappe |

**`frontend/.env`**, optional, read by the development server and never sent to the browser:

| Variable | Default | Meaning |
|---|---|---|
| `API_PROXY_TARGET` | `http://127.0.0.1:8001` | Where the Python API runs, if it uses another port |

**In the terminal**, optional, for the scripts in `frappe/` and `scripts/` and for the integration tests:

| Variable | Default | Meaning |
|---|---|---|
| `FRAPPE_ADMIN_PASSWORD` | The script asks | Administrator password, for running without a keyboard. Do not write it into a file |
| `CAMPUS_HOME` | `~/frappe` | Where Frappe is installed. Set it for every script |
| `FRAPPE_SITE` | `helpdesk.localhost` | Name of the Frappe site. Set it for every script |

### Private access to Frappe by hand

1. Copy the example, and let only yourself read the copy: `cp backend/.env.example backend/.env && chmod 600 backend/.env`
2. In Frappe, open the user `campus-api@campus.example`, then **Settings > API Access > Generate Keys**. `configure.py` creates this user.
3. Put the key and the secret into `backend/.env` and start the Python API again.

To replace a leaked key, delete the two key lines from `backend/.env` and run `configure.py`. The old key stops working.

## Manual verification checklist

Needs about ten minutes. All three programs must be running. Open <http://127.0.0.1:5173> in one browser tab, and <http://helpdesk.localhost:8000/helpdesk> as `Administrator` in another.

**Students: create and find a ticket**

| # | Do this | Expected |
|---|---|---|
| 1 | Choose **New ticket**, then **Create ticket** without filling anything in | A message beside each of the four fields. No ticket is created |
| 2 | Fill in all fields, with the email address `asha@campus`, and choose **Create ticket** | "Enter a valid email address". This message comes from Python |
| 3 | Correct the address and choose **Create ticket** | The ticket opens with status **Open** and a new number. The page has no button and no field to change it |
| 4 | Choose **All tickets**. Under **Status**, choose **Open**, then your category under **Category** | Only open tickets of that category, with yours at the top. Open it again |

**Support team: resolve it in Helpdesk**

| # | Do this | Expected |
|---|---|---|
| 5 | In the Helpdesk tab, choose **Tickets** and open your ticket | Status **Open** as plain text, without a menu. The only button beside it is **Start Progress** |
| 6 | Choose **Start Progress**, then look at the tab with the interface | Both show **In Progress**. The interface needs at most about five seconds and no reload. The only button in Helpdesk is now **Resolve Ticket** |
| 7 | **Blank note:** choose **Resolve Ticket**, type only spaces and choose **Confirm Resolution** | "Enter a resolution note." The status stays **In Progress** |
| 8 | Type a real note and choose **Confirm Resolution** | Status **Resolved**, the note as text and no button |
| 9 | **Final:** run the command below the table with the number of this ticket | "A ticket cannot go from Resolved to Open." |
| 10 | Look at the tab with the interface, then choose **All tickets** | Without a reload: **Resolved**, the same note, and exactly two changes with their times, "by Administrator". The list shows the status and the note too |

Step 9 sends a change directly to Frappe, past every page. Replace `0002`:

```bash
cd ~/frappe/frappe-bench
~/frappe/bench-cli/bin/bench --site helpdesk.localhost execute frappe.client.set_value --args "['HD Ticket', '0002', 'status', 'Open']" 2>&1 | tail -1
```

With `'resolution_details', 'Another note'` instead of `'status', 'Open'`, the answer is "The resolution note is already saved. It cannot be changed or removed."

**Support address: from React through Python to Frappe**

| # | Do this | Expected |
|---|---|---|
| 11 | Create a second ticket. In its address, replace `/tickets/` with `/support/tickets/` | The same ticket with **Update status**, and a line that says that no login protects this page |
| 12 | Choose **Move to In Progress**. Then type only spaces as **Resolution note** and choose **Resolve ticket** | First **In Progress**, then "Enter a resolution note." The status stays **In Progress** |
| 13 | Enter a real note and choose **Resolve ticket** | **Resolved**. The history shows both changes, "by Campus Helpdesk API" |
| 14 | **Persisted history:** stop the Python API with `Ctrl+C`, start it again and reload the page | The history is still there, because it is stored in Frappe |

**Python refuses on its own.** In steps 1 and 12, React already helps. Send the same requests directly to Python to see that it does not rely on React. Replace `0002` with the number of an open ticket:

```bash
API=http://127.0.0.1:8001/api/tickets
JSON="Content-Type: application/json"

curl -X POST $API -H "$JSON" -d '{"title": " ", "category": "Licensing", "requester_email": "asha@campus"}'
curl -X PATCH $API/0002/status -H "$JSON" -d '{"status": "Resolved", "resolution_note": "Skipped a step"}'
curl -X PATCH $API/0002/status -H "$JSON" -d '{"status": "In Progress"}'
curl -X PATCH $API/0002/status -H "$JSON" -d '{"status": "Resolved", "resolution_note": "   "}'
```

The first names three fields. The second says that a ticket cannot go from Open to Resolved. The third is valid. The fourth says that a resolution note is needed. The ticket is then still **In Progress**.

## How status and history stay consistent

**One request, one transaction.** For a change of status, the Python API sends Frappe a single `PUT` with the new status and, when resolving, the note. Frappe updates the ticket, writes the history record (a `Version` record) and commits both together. If either write fails, Frappe rolls back both.

Around that, the Python API:

1. checks the transition and the note first. A refused request never reaches the save.
2. refuses to change a status while Frappe is not recording history.
3. sends the version of the ticket that it checked. If someone else changed the ticket meanwhile, Frappe refuses the save.
4. says that the outcome is not known if no clear answer arrives, instead of guessing. The change was then saved completely or not at all, and trying again is safe.

**Changes on Helpdesk's own pages** are safe in the same way. Before every save of a ticket, Frappe runs `frappe/ticket_rules.py`. If a rule is broken, it saves nothing, neither the status nor a history record, and shows the reason. Such changes appear in the same history, because Frappe writes it for every save. There is no second history that could differ.

One more setting in Frappe belongs to this: ticket numbers are never used twice. Otherwise a new ticket could get the number of a deleted one, and Frappe would delete the history of both.

**The limit:** someone who edits the database directly, or an administrator who switches the rules script off, can bypass this.

To watch the mechanism at work, run this script with Frappe running and the Python API installed. It asks for the Administrator password, shows the stored state before and after ten cases, two of them with a forced database error, and removes its tickets. If you interrupt it, wait a minute until the forced error has expired.

```bash
backend/.venv/bin/python scripts/demonstrate_consistency.py
```

## What is configured in Frappe

`frappe/configure.py` applies `frappe/helpdesk_config.json`. No custom Frappe application is used.

| What | Value | Why |
|---|---|---|
| Ticket status **In Progress** | Category Open, orange, enabled | Not part of Helpdesk by default |
| Six ticket types | Account Access, Software Installation, Application Error, Performance, Licensing, Other Software Issue | The application's categories |
| Ticket numbering | `format:{####}` instead of `.####` | Numbers look the same, but are never used twice |
| Role **Campus Helpdesk API** | May read `Version` records only | Agents cannot read ticket history by default |
| User `campus-api@campus.example` | Roles Agent and Campus Helpdesk API | The Python API's identity. It cannot delete tickets or change history |
| Server Script **Campus Ticket Rules** | The text of `frappe/ticket_rules.py`, run before every save of a ticket | Frappe itself accepts any change of status and a blank note |
| Setting `server_script_enabled` | On, set by `frappe/install.sh` | Frappe does not run such scripts by default |
| HD Form Script **Campus Resolution Note** | The text of `frappe/resolution_note.js`: on Helpdesk's ticket page, the status as plain text, one button for the next step, and the note | By default, the page has a menu with all of Helpdesk's statuses and no input for the note |
| Fields `status` and `resolution_details` of a ticket | Read-only | Helpdesk otherwise offers both where many tickets are edited at once |
| First-time setup | India, Asia/Kolkata, English, usage reporting setting off | Frappe blocks its Desk pages until this is done |

**Adding In Progress by hand**, instead of with the script:

1. Sign in as Administrator and open <http://helpdesk.localhost:8000/app/hd-ticket-status>. On a new site, Frappe first asks for language, country and time zone.
2. Choose **Add HD Ticket Status**.
3. Enter **Label** `In Progress`, **Order** `2`, **Category** `Open` and **Color** `Orange`. Leave **Enabled** ticked.
4. Choose **Save**.

Category Open keeps the ticket counted as active work. Paused would stop its service clock.

## API

| Operation | Method and path |
|---|---|
| Create a ticket | `POST /api/tickets` |
| List tickets, newest first, with optional filters | `GET /api/tickets?status=Open&category=Performance` |
| Read a ticket | `GET /api/tickets/{id}` |
| Read its history | `GET /api/tickets/{id}/history` |
| Change its status | `PATCH /api/tickets/{id}/status` |
| Statuses and categories for the form and the filters | `GET /api/options` |

React changes a status only at the support address. In the history, `changed_by` is the Frappe user, without the domain of an email address. `Campus Helpdesk API` stands for a change through this API.

All fields and errors: <http://127.0.0.1:8001/api/docs>. That page loads its layout from the internet.

Errors have this form. A refused change gives status 409:

```json
{"error": {"code": "invalid_transition",
           "message": "A ticket cannot go from Open to Resolved. Possible next status: In Progress.",
           "fields": {}}}
```

## Tests

**Python API.** The unit tests need nothing else running.

```bash
cd backend
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
```

Expected: `469 passed, 120 deselected`

**Interface.** Only the network is replaced.

```bash
cd frontend
npm test
npm run build
```

Expected: `119 passed`, and `built in` with a time.

**Integration with the real Frappe.** Frappe must be running. The tests create tickets titled `[test] ...`, cause database faults on purpose, and remove everything at the end. Ticket numbers go up in the process, so do not run them right before a demo.

```bash
cd backend
read -rsp "Administrator password: " FRAPPE_ADMIN_PASSWORD; export FRAPPE_ADMIN_PASSWORD
.venv/bin/pytest -m integration
unset FRAPPE_ADMIN_PASSWORD
```

Expected: `120 passed, 469 deselected`

## Troubleshooting

| Problem | What to do |
|---|---|
| Installation stopped, for example with `ECONNRESET` or a Python traceback | Usually an interrupted download. Run `bash frappe/install.sh` again. It continues with the step that failed |
| "sites/helpdesk.localhost exists but does not work" | Creating the site was interrupted. Move the folder `~/frappe/frappe-bench/sites/helpdesk.localhost` elsewhere, then run the script again |
| `start.sh`: "Another program already uses port ..." | Frappe is still running in another terminal, or parts of it survived because their terminal was closed without `Ctrl+C`. Stop these parts with the command below the table |
| `verify.py`: "cannot reach http://127.0.0.1:8000" | Start Frappe with `bash frappe/start.sh` and wait a few seconds |
| `verify.py`: "The key in backend/.env works" fails | Run `python3 frappe/configure.py` |
| `configure.py`: "Frappe does not run Server Scripts yet", or `verify.py` reports the same check as failed | Run the two commands that `configure.py` shows, then start Frappe again |
| Helpdesk accepts a wrong change of status | The rules script is missing or switched off. Run `python3 frappe/configure.py` |
| Helpdesk's ticket page shows its status menu instead of **Start Progress** or **Resolve Ticket** | Run `python3 frappe/configure.py`, then reload the page with `Ctrl` + `F5` |
| The Python API does not start: "Settings are incomplete" | Run `python3 frappe/configure.py`, or fill in the settings it names |
| The Python API answers `frappe_unavailable` | Start Frappe. The API recovers by itself |
| The Python API answers `frappe_access` or `frappe_not_ready` | Run `python3 frappe/verify.py` to see what is missing, then `python3 frappe/configure.py`, and restart the API |
| The Python API answers "Invalid host header" | It only answers under `127.0.0.1` and `localhost`. Use one of these in the address |
| The interface says "The server did not answer" | Start the Python API, then choose **Try again** |
| `npm run dev`: "Found another Vite dev process" or "Port 5173 is already in use" | The interface is already running in another terminal, or another program uses its port. Stop it first |
| `helpdesk.localhost` does not open | Use <http://127.0.0.1:8000/helpdesk>. Some systems do not resolve names that end in `.localhost` |
| Frappe's Desk pages always lead to a setup page | Run `python3 frappe/configure.py` |
| A process named `flow serve` keeps running after a stop | A helper that Frappe 16 starts during installation. It is harmless and ends when the computer restarts |

This stops parts of Frappe that kept running after their terminal was closed. It deletes no data. Wait ten seconds, then start Frappe again:

```bash
pkill -f 'frappe.utils.bench_helper|apps/frappe/socketio.js|redis-server 127.0.0.1:(11000|13000)'
```

## Known limitations

- **The automated tests and the browser checks ran on Ubuntu 26.04 with Chromium only.** Not tested: macOS, Firefox, Safari, Edge and screen readers.
- **No login**, as the assignment allows. Anyone who can use this computer can read tickets, and change them at the support address or through the Python API. Use fictional names and addresses.
- **Frappe's development server accepts connections from the whole network**, and Frappe has no setting to change that. It also has a Python console for developers at `/console`, protected only by a PIN that its terminal shows. On shared Wi-Fi, use a strong Administrator password or block ports 8000 and 9000.
- **A ticket can be created twice** if someone sends it again after the message that the outcome is not known. The interface asks to check the list first. Changes of status do not have this problem.
- **An administrator of Frappe can switch the rules script off.** `python3 frappe/configure.py` shows and repairs that. The setting for such scripts also lets Frappe's administrators run code on the server, which a public installation would have to consider.
- **Replied and Closed still exist in Helpdesk**, because Helpdesk refuses to switch them off. The ticket page does not offer them, and the rules refuse them. The first time a browser opens a ticket, Helpdesk's own status menu can be visible for a moment. The rules apply then too.
- **Some of Helpdesk's own functions do not fit the workflow.** Merging tickets is refused, because it would close one of them. A reply on Helpdesk's own pages for customers, which this project does not use, is refused unless the ticket is Open, because it would open the ticket again.
- **A mistake in a saved note cannot be corrected.** An agent can add a comment to the ticket in Helpdesk, which the interface does not show.
- The list shows all tickets on one page, and at most three lines of a resolution note. The ticket page shows the complete note.
- Changes appear within about five seconds and not at once, because the interface asks for them at this interval. A hidden browser tab asks as soon as it is visible again.
