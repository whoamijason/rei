#!/usr/bin/env bash
#
# deploy_pi.sh — Deploys the local working tree to the Raspberry Pi (REI).
#
# The Pi is a Pi Zero 2 W running 32-bit Raspberry Pi OS (armv7l): it cannot
# run the opencode binary (x64/arm64 builds only), so the agent runs on the
# workstation and this script syncs and restarts the service over SSH.
#
# Usage:
#   tools/deploy_pi.sh                 # sync and restart rei.service
#   tools/deploy_pi.sh --deps          # also install requirements.txt
#   tools/deploy_pi.sh --tests         # also run the test suite
#   tools/deploy_pi.sh --no-restart    # sync only
#   tools/deploy_pi.sh --clean         # delete untracked files on the Pi
#   tools/deploy_pi.sh --force         # restart even if tests fail
#
# Environment variables:
#   REI_PI_HOST  SSH alias for the Pi (default: rei-pi)
#   REI_PI_DIR   remote project path (default: /home/raspi/rei)

set -euo pipefail

HOST="${REI_PI_HOST:-rei-pi}"
REMOTE_DIR="${REI_PI_DIR:-/home/raspi/rei}"
SERVICE="${REI_PI_SERVICE:-rei.service}"

DO_RESTART=1
DO_DEPS=0
DO_TESTS=0
DO_CLEAN=0
FORCE=0

log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
err() { printf '\033[1;31mERROR:\033[0m %s\n' "$*" >&2; }

usage() {
    sed -n '3,19p' "$0" | sed 's/^# \{0,1\}//'
    exit "${1:-0}"
}

while [ $# -gt 0 ]; do
    case "$1" in
        --deps)       DO_DEPS=1 ;;
        --tests)      DO_TESTS=1 ;;
        --clean)      DO_CLEAN=1 ;;
        --no-restart) DO_RESTART=0 ;;
        --force)      FORCE=1 ;;
        -h|--help)    usage 0 ;;
        *)            err "Unknown option: $1"; usage 1 ;;
    esac
    shift
done

# --- Pre-flight validation ---------------------------------------------------
if [ ! -f main.py ] || [ ! -d core ]; then
    err "This script must be run from the root of the REI repository."
    exit 1
fi

if ! ssh -o BatchMode=yes "$HOST" true 2>/dev/null; then
    err "Passwordless SSH access to '$HOST' failed."
    err "Try: ssh -v $HOST  (alias in ~/.ssh/config)"
    exit 1
fi

# --- Sync --------------------------------------------------------------------
# Uses streaming tar because rsync is not installed on the workstation.
log "Syncing → $HOST:$REMOTE_DIR"
tar -czf - \
    --exclude='.git' \
    --exclude='.venv' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='.pytest_cache' \
    --exclude='.agents' \
    --exclude='.opencode' \
    --exclude='opencode.json' \
    --exclude='skills-lock.json' \
    --exclude='config/settings.json' \
    --exclude='config/settings.local.json' \
    --exclude='.env' \
    --exclude='.env.*' \
    --exclude='data/reports' \
    . | ssh "$HOST" "mkdir -p '$REMOTE_DIR' && tar -xzf - -C '$REMOTE_DIR'"

if [ "$DO_CLEAN" -eq 1 ]; then
    log "Cleaning untracked files on the Pi"
    ssh "$HOST" "git -C '$REMOTE_DIR' clean -xfd -e .venv -e 'config/settings.json' -e 'data/reports'" || \
        err "git clean failed (verify that $REMOTE_DIR is a git repository)"
fi

# --- Dependencies ------------------------------------------------------------
if [ "$DO_DEPS" -eq 1 ]; then
    log "Installing requirements.txt into the Pi's venv"
    ssh "$HOST" "cd '$REMOTE_DIR' && .venv/bin/pip install --quiet -r requirements.txt"
fi

# --- Tests -------------------------------------------------------------------
# On the Pi (Cortex-A53 @ 1 GHz), uvicorn startup can take longer under load,
# causing occasional transient timing failures. Retry once before failing.
if [ "$DO_TESTS" -eq 1 ]; then
    for attempt in 1 2; do
        log "Running tests on the Pi (attempt $attempt/2)"
        if ssh "$HOST" "cd '$REMOTE_DIR' && .venv/bin/python -m unittest discover -s tests"; then
            TESTS_OK=1
            break
        fi
        if [ "$attempt" -eq 1 ]; then
            err "Test suite failed; retrying once."
        fi
    done

    if [ "${TESTS_OK:-0}" -ne 1 ]; then
        if [ "$FORCE" -eq 1 ]; then
            err "Tests failed, but --force is active: restarting anyway."
        else
            err "Tests failed on the Pi; skipping service restart."
            err "Use --force to restart anyway."
            exit 1
        fi
    fi
fi

# --- Service restart ---------------------------------------------------------
if [ "$DO_RESTART" -eq 1 ]; then
    log "Restarting $SERVICE"
    ssh "$HOST" "sudo systemctl restart '$SERVICE' && sleep 2 && systemctl is-active '$SERVICE'"

    log "Recent journal lines"
    ssh "$HOST" "sudo journalctl -u '$SERVICE' -n 15 --no-pager"
fi

log "Done."
