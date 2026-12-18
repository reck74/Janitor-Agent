#!/usr/bin/env bash
# janitor-sync-verify.sh — the post-`chore(sync)` gate for the Janitor fork.
#
# Usage: scripts/janitor-sync-verify.sh [--base REF] [--skip-tui] [--skip-desktop]
#
#   1. no merge-conflict markers in files that differ from upstream;
#   2. `python -m janitor.overlay check` — every divergence from the upstream
#      base is fork-owned or a declared touchpoint (janitor/overlay.yaml);
#   3. the Janitor Python suite (tests/janitor/, via scripts/run_tests.sh);
#   4. the desktop build overlay: its unit tests (node --test) and
#      `build.mjs --check`, which fails naming the patch id when an upstream
#      change moved a brand-patch anchor in apps/desktop (directive #17);
#   5. the TUI gate: `pnpm run build:ink`, `pnpm run build` + `pnpm test` in
#      ui-tui (directive #7; node_modules installed beforehand).
#
# --base defaults to `upstream.base` in janitor/overlay.yaml. After merging a
# new upstream tag, set that field to the tag's commit in the same PR.
# A missing base commit (shallow clone) is fetched from upstream by SHA.
# Python is the checkout's test environment: CI's setup-pm exports it as
# HERMES_PYTHON; anywhere else the script re-runs under scripts/run-in-hermes-env.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

ARGS=("$@")
BASE=""
RUN_TUI=1
RUN_DESKTOP=1
while [ $# -gt 0 ]; do
    case "$1" in
        --base) BASE="${2:?--base needs a ref}"; shift 2 ;;
        --skip-tui) RUN_TUI=0; shift ;;
        --skip-desktop) RUN_DESKTOP=0; shift ;;
        -h|--help) sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Unknown argument: $1" >&2; exit 2 ;;
    esac
done

# The same interpreter scripts/run_tests.sh picks (Hermes v1.0.x has no
# .venv): an explicit HERMES_PYTHON with pytest outside an activation (CI's
# setup-pm), else the activated environment's test interpreter. Without a
# current activation, re-run under scripts/run-in-hermes-env, which syncs and
# applies it (its node and pnpm included).
_has_pytest() { [ -n "$1" ] && [ -x "$1" ] && "$1" -c 'import pytest' 2>/dev/null; }
# shellcheck source=scripts/_activation.sh
. scripts/_activation.sh
if [ -z "${__HERMES_ACTIVATED:-}" ] && _has_pytest "${HERMES_PYTHON:-}"; then
    PYTHON="$HERMES_PYTHON"
elif hermes_activation_current "$REPO_ROOT"; then
    PYTHON="${__HERMES_TEST_PYTHON:-}"
    if ! _has_pytest "$PYTHON"; then
        echo "error: the activation provides no test interpreter with pytest (__HERMES_TEST_PYTHON=${PYTHON:-unset})" >&2
        exit 1
    fi
elif [ -n "${__JANITOR_SYNC_VERIFY_REEXEC:-}" ]; then
    echo "error: run-in-hermes-env did not produce a current environment for $REPO_ROOT" >&2
    exit 1
else
    export __JANITOR_SYNC_VERIFY_REEXEC=1
    exec scripts/run-in-hermes-env "$BASH" "$REPO_ROOT/scripts/janitor-sync-verify.sh" ${ARGS[@]+"${ARGS[@]}"}
fi

step() { printf '\n▶ %s\n' "$1"; }

if [ -z "$BASE" ]; then
    BASE="$("$PYTHON" -c 'from janitor.overlay import load_overlay; print(load_overlay().upstream_base)')"
fi
UPSTREAM_URL="$("$PYTHON" -c 'import hermes_yaml as yaml; print(yaml.safe_load(open("janitor/overlay.yaml"))["upstream"]["repo"])')"

step "Upstream base ${BASE}"
if ! git cat-file -e "${BASE}^{commit}" 2>/dev/null; then
    echo "  fetching ${BASE} from ${UPSTREAM_URL}"
    git fetch --quiet --depth=1 --no-tags "$UPSTREAM_URL" "$BASE"
fi

step "Conflict markers"
markers="$(git diff --name-only --no-renames --diff-filter=d "$BASE" \
    | while IFS= read -r path; do
        [ -f "$path" ] && grep -lE '^(<<<<<<<|>>>>>>>)( |$)' -- "$path" || true
      done)"
if [ -n "$markers" ]; then
    echo "✗ unresolved conflict markers in:" >&2
    printf '  %s\n' $markers >&2
    exit 1
fi
echo "✓ none"

step "Overlay check"
"$PYTHON" -m janitor.overlay check --base "$BASE"

step "Janitor Python suite (tests/janitor/)"
scripts/run_tests.sh tests/janitor/

if [ "$RUN_DESKTOP" -eq 1 ]; then
    step "Desktop build overlay"
    # Every overlay test, as Janitor CI's desktop-overlay job runs them;
    # palette.test.mjs reads the engine's slash registry with `$PYTHON -I`.
    PYTHON="$PYTHON" node --test apps/desktop-janitor/scripts/*.test.mjs
    step "Desktop brand patches resolve against apps/desktop"
    node apps/desktop-janitor/scripts/build.mjs --check
fi

if [ "$RUN_TUI" -eq 1 ]; then
    step "TUI gate (ui-tui: build + test)"
    # build.mjs bundles @hermes/ink from source, but vitest resolves the
    # package entry (packages/hermes-ink/dist), so build it first like CI.
    (cd ui-tui && pnpm run build:ink && pnpm run build && pnpm test)
fi

printf '\n✓ janitor-sync-verify passed against %s\n' "$BASE"
