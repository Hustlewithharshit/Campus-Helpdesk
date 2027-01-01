# Shared settings and helpers. Sourced by install.sh and start.sh, not run directly.

FRAPPE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=versions.env
source "$FRAPPE_DIR/versions.env"

SITE="${FRAPPE_SITE:-helpdesk.localhost}"
CAMPUS_HOME="${CAMPUS_HOME:-$HOME/frappe}"      # everything Frappe-related is installed here
BENCH_DIR="$CAMPUS_HOME/frappe-bench"
NODE_DIR="$CAMPUS_HOME/node"
BENCH_CLI_DIR="$CAMPUS_HOME/bench-cli"

export PATH="$BENCH_CLI_DIR/bin:$NODE_DIR/node_modules/.bin:$PATH"
# Yarn looks for a newer version of itself, and crashes if a proxy blocks that. Its version is pinned.
export YARN_DISABLE_SELF_UPDATE_CHECK=true

step() { printf '\n==> %s\n' "$*"; }
note() { printf '    %s\n' "$*"; }
fail() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

# Compares the installed source with versions.env.
check_commits() {
    local app expected actual
    for app in frappe telephony helpdesk; do
        case "$app" in
            frappe) expected="$FRAPPE_COMMIT" ;;
            telephony) expected="$TELEPHONY_COMMIT" ;;
            helpdesk) expected="$HELPDESK_COMMIT" ;;
        esac
        actual="$(git -C "$BENCH_DIR/apps/$app" rev-parse HEAD)" || fail "$app is not installed."
        [ "$actual" = "$expected" ] || fail "$app is at $actual, but versions.env expects $expected."
        note "$app $actual"
    done
}
