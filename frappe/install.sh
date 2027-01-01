#!/usr/bin/env bash
# Installs Frappe Framework, Telephony and Helpdesk at the versions in versions.env
# and creates one local site. For Ubuntu 26.04.
#
# Safe to run again: finished steps are skipped. An app folder whose download was interrupted is
# moved to frappe-bench/archived and downloaded again.
set -euo pipefail
# shellcheck source-path=SCRIPTDIR
source "$(dirname "$0")/common.sh"

DB_SETUP_USER=campus_helpdesk_setup
REDIS_PIDS=()

cleanup() {
    local status=$?
    [ "${#REDIS_PIDS[@]}" -eq 0 ] || kill "${REDIS_PIDS[@]}" 2>/dev/null || true
    sudo mariadb -e "DROP USER IF EXISTS '$DB_SETUP_USER'@'localhost'" 2>/dev/null || true
    [ "$status" -eq 0 ] || cat >&2 <<'STOPPED'

The installation stopped before it was finished. The reason is above. Often it is an interrupted
download. Run "bash frappe/install.sh" again: it continues with the step that failed.
STOPPED
}

check_system() {
    step "Checking this computer"
    [ "$(id -u)" -ne 0 ] || fail "Run this as a normal user. It asks for sudo when needed."
    # shellcheck source=/dev/null
    . /etc/os-release
    [ "${ID:-} ${VERSION_ID:-}" = "ubuntu 26.04" ] ||
        fail "This script supports Ubuntu 26.04 only. Found: ${PRETTY_NAME:-unknown}."
    note "$PRETTY_NAME, site $SITE, folder $CAMPUS_HOME"
    sudo -v
}

read_admin_password() {
    # MariaDB may not have started with the computer. Without it, an existing site looks missing.
    if [ -f "$BENCH_DIR/sites/$SITE/site_config.json" ]; then sudo service mariadb start; fi
    if site_works; then return; fi
    if [ -z "${FRAPPE_ADMIN_PASSWORD:-}" ]; then
        [ -t 0 ] || fail "No terminal to ask for a password. Set FRAPPE_ADMIN_PASSWORD instead."
        read -rsp "Choose a password for the Frappe Administrator: " FRAPPE_ADMIN_PASSWORD; echo
        local again
        read -rsp "Repeat it: " again; echo
        [ "$FRAPPE_ADMIN_PASSWORD" = "$again" ] || fail "The passwords differ."
    fi
    [ -n "$FRAPPE_ADMIN_PASSWORD" ] || fail "The password must not be empty."
}

install_packages() {
    step "Installing system packages"
    sudo apt-get update -qq
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
        build-essential curl git libffi-dev libmariadb-dev libssl-dev mariadb-client mariadb-server \
        npm openssl pkg-config python3-dev python3-venv redis-server >/dev/null
    python3 -c 'import sys; sys.exit(sys.version_info[:2] != (3, 14))' ||
        fail "Frappe 16 needs Python 3.14. Found: $(python3 -V)."
    note "$(python3 -V), $(mariadbd --version | grep -o '[0-9.]*-MariaDB'), $(redis-server --version | cut -d' ' -f3)"
}

configure_mariadb() {
    step "Configuring MariaDB for Frappe"
    local target=/etc/mysql/mariadb.conf.d/99-frappe.cnf
    if ! sudo cmp -s "$FRAPPE_DIR/mariadb.cnf" "$target"; then
        sudo install -m 644 "$FRAPPE_DIR/mariadb.cnf" "$target"
        sudo service mariadb restart
        note "Settings written to $target"
    else
        sudo service mariadb status >/dev/null 2>&1 || sudo service mariadb start
        note "Already configured"
    fi
}

install_tools() {
    step "Installing Node.js $NODE_VERSION, Yarn $YARN_VERSION and Bench $BENCH_VERSION"
    mkdir -p "$CAMPUS_HOME"
    if [ "$(node -v 2>/dev/null) $(yarn -v 2>/dev/null)" != "v$NODE_VERSION $YARN_VERSION" ]; then
        npm install --prefix "$NODE_DIR" --no-fund --no-audit --loglevel=error \
            "node@$NODE_VERSION" "yarn@$YARN_VERSION"
    fi
    [ -x "$BENCH_CLI_DIR/bin/python" ] || python3 -m venv "$BENCH_CLI_DIR"
    "$BENCH_CLI_DIR/bin/pip" install -q "frappe-bench==$BENCH_VERSION"
    hash -r
    [ "$(node -v)" = "v$NODE_VERSION" ] || fail "Expected Node.js $NODE_VERSION, found $(node -v)."
    note "Node.js $(node -v), Yarn $(yarn -v), Bench $(bench --version)"
}

install_frappe() {
    step "Installing Frappe Framework $FRAPPE_TAG"
    if [ -d "$BENCH_DIR/apps/frappe" ]; then note "Already installed"; return; fi
    (cd "$CAMPUS_HOME" && bench init frappe-bench --frappe-branch "$FRAPPE_TAG" \
        --python "$(command -v python3)" --skip-assets --no-backups --rollback)
    # Bench removes a failed attempt but still reports success.
    [ -d "$BENCH_DIR/apps/frappe" ] || fail "Bench could not install Frappe. The reason is above."
    # The "watch" process rebuilds Frappe's own frontend during its development. We do not need it.
    sed -i '/^watch:/d' "$BENCH_DIR/Procfile"
}

# Bench lists an app in apps.txt once it is completely installed.
app_installed() { grep -qxF "$1" "$BENCH_DIR/sites/apps.txt"; }

install_apps() {
    cd "$BENCH_DIR"
    step "Installing Telephony at the pinned commit"
    if app_installed telephony; then note "Already installed"; else
        # No tag exists and "develop" moves, so fetch exactly one commit and install from that copy.
        local copy="$CAMPUS_HOME/sources/telephony"
        git init -q -b pinned "$copy"
        git -C "$copy" fetch -q --depth 1 https://github.com/frappe/telephony "$TELEPHONY_COMMIT"
        git -C "$copy" checkout -q --detach FETCH_HEAD
        git -C "$copy" branch -f pinned FETCH_HEAD
        bench get-app --skip-assets --overwrite --branch pinned "$copy"
    fi
    step "Installing Helpdesk $HELPDESK_TAG"
    if app_installed helpdesk; then note "Already installed"; else
        bench get-app --skip-assets --overwrite --branch "$HELPDESK_TAG" \
            https://github.com/frappe/helpdesk
    fi
    step "Checking the installed commits"
    check_commits
}

site_works() {
    [ -f "$BENCH_DIR/sites/$SITE/site_config.json" ] || return 1
    (cd "$BENCH_DIR" && bench --site "$SITE" list-apps >/dev/null 2>&1)
}

create_site() {
    cd "$BENCH_DIR"
    step "Creating the site $SITE"
    # Frappe needs its own Redis servers while the site is installed. "bench start" runs them later.
    local name
    for name in redis_cache redis_queue; do
        redis-server "config/$name.conf" >/dev/null 2>&1 &
        REDIS_PIDS+=("$!")
    done
    sleep 2

    if site_works; then note "Already exists"; else
        [ ! -e "sites/$SITE" ] || fail "sites/$SITE exists but does not work. See Troubleshooting in README.md."
        # Bench needs a database administrator once. Use a temporary one, removed when this script ends.
        local db_password
        db_password="$(openssl rand -hex 24)"
        sudo mariadb -e "CREATE OR REPLACE USER '$DB_SETUP_USER'@'localhost' IDENTIFIED BY '$db_password';
                         GRANT ALL PRIVILEGES ON *.* TO '$DB_SETUP_USER'@'localhost' WITH GRANT OPTION;"
        bench new-site "$SITE" --db-root-username "$DB_SETUP_USER" --db-root-password "$db_password" \
            --admin-password "$FRAPPE_ADMIN_PASSWORD" --set-default
    fi

    local app
    for app in telephony helpdesk; do
        step "Adding $app to the site"
        if grep -q "^$app " <<<"$(bench --site "$SITE" list-apps 2>/dev/null)"; then note "Already added"; else
            bench --site "$SITE" install-app "$app"
        fi
    done
    # Email is out of scope. This stops the site from ever sending any.
    bench --site "$SITE" set-config mute_emails 1
    # Frappe itself checks the workflow with a Server Script, see ticket_rules.py. Off by default.
    bench set-config -gp server_script_enabled 1
}

build_assets() {
    cd "$BENCH_DIR"
    step "Building the web interface (takes a few minutes)"
    if [ -f sites/assets/assets.json ] && [ -f apps/helpdesk/helpdesk/www/helpdesk/index.html ]; then
        note "Already built"; return
    fi
    bench build --app frappe
    bench build --app helpdesk
}

check_system
read_admin_password
trap cleanup EXIT
install_packages
configure_mariadb
install_tools
install_frappe
install_apps
create_site
build_assets

step "Installed"
bench --site "$SITE" list-apps
cat <<DONE

Next, from the project folder:
  1. bash frappe/start.sh              keep this terminal open
  2. python3 frappe/configure.py       in a second terminal
  3. python3 frappe/verify.py
DONE
