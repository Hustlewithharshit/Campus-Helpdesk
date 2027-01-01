#!/usr/bin/env bash
# Starts Frappe and Helpdesk. Keep the terminal open. Stop with Ctrl+C.
set -euo pipefail
# shellcheck source-path=SCRIPTDIR
source "$(dirname "$0")/common.sh"

[ -d "$BENCH_DIR" ] || fail "Frappe is not installed yet. Run \"bash frappe/install.sh\" first."

# If a terminal is closed without Ctrl+C, Bench ends but the programs it started keep running. Bench
# would then stop again at once, without saying why.
used="$(ss -Hltn | grep -oE ':(8000|9000|11000|13000) ' | tr -d ': ' | sort -nu | paste -sd ' ')" || true
[ -z "$used" ] || fail "Another program already uses port ${used// /, }, which Frappe needs.

If Frappe is running in another terminal, use that one, or stop it there with Ctrl+C.
If that terminal was closed, parts of Frappe are still running. Stop them with this command. It
deletes no data. Wait ten seconds, then start again:

  pkill -f 'frappe.utils.bench_helper|apps/frappe/socketio.js|redis-server 127.0.0.1:(11000|13000)'"

sudo service mariadb status >/dev/null 2>&1 || sudo service mariadb start

echo "Helpdesk: http://$SITE:8000/helpdesk (ready when frappe/verify.py passes)"
cd "$BENCH_DIR"
exec bench start
