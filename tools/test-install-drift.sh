#!/usr/bin/env bash
# test-install-drift.sh — break an installed application on purpose and check
# that tools/check-all.py notices.
#
#   bash tools/test-install-drift.sh          # ~40s
#
# A guard-on-the-guard, like test-check-site-fresh.sh and for the same reason:
# `check-all.py`'s install-drift note is a check nobody looks at until the day
# it matters, and a check nobody looks at is exactly what JAN-900 was about. It
# is not globbed by `check-*.py` and nothing runs it from a push; run it when
# you change `install_drift` or `jaca_check`.
#
# It MUTATES THE WORKING TREE -- it appends a line to an application's source
# and takes it back out -- so it requires a clean tree and restores from git
# rather than from a saved copy. Nothing it does touches the installed
# application itself: the drift it creates is the checkout moving, which is the
# direction the real fault had (JAN-204).
set -uo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
ROOT="$(pwd)"
APP=apps/draw/draw.py

fail() { printf 'test-install-drift: %s\n' "$*" >&2; exit 1; }
ok()   { printf '  ok  %s\n' "$*"; }

[ -f "$APP" ] || fail "$APP is not here"
[ -z "$(git status --porcelain -- "$APP")" ] \
    || fail "$APP has uncommitted changes; this test rewrites it"

# The note is suppressed under CI, --fast and --only, so every run below has to
# be a plain one. `--only` with a guard that costs 0.1s is what keeps this test
# to one guard instead of ninety-six seconds of them... which it cannot use.
# `--fast` has the same problem. So the guards are let run and the cost of this
# test is the cost of a full run; there is no third mode and inventing one to
# make a test cheaper would be a mode nobody else uses.
#
# Except that the drift note does not need the guards to have passed, only to
# have run. `--timeout 1` makes every guard time out immediately: the run is
# red, which this test does not read, and the note is printed all the same,
# which is the only thing it does read.
run() { # run <log>
    python3 tools/check-all.py --timeout 1 >"$1" 2>&1
}

CLEAN="$(mktemp "${TMPDIR:-/tmp}/jan900-clean.XXXXXX")"
DIRTY="$(mktemp "${TMPDIR:-/tmp}/jan900-dirty.XXXXXX")"
restore() { git -C "$ROOT" checkout -- "$APP" 2>/dev/null; rm -f "$CLEAN" "$DIRTY"; }
trap restore EXIT

# --- the quiet case, first, because it is the one a false positive breaks ----
run "$CLEAN"
if grep -q 'are not this checkout' "$CLEAN"; then
    sed -n '/are not this checkout/,$p' "$CLEAN" >&2
    fail "the note fired against an install that matches this checkout"
fi
ok "silent when every application is this checkout"

# And quiet for the right reason, which is the one that is easy to get wrong.
# On a branch the stamp beside a payload is a commit or more behind the
# checkout for most of the branch's life, so `install.sh --check` on its own is
# NON-ZERO here while the note above is silent -- that gap is `behind_only`,
# and without it the note fires on every run in this fleet. Asserted rather
# than assumed, because the first run of the note after it was written reported
# all seven applications over a commit that touched nothing but tools/.
if bash apps/draw/install.sh --check >/dev/null 2>&1; then
    ok "nothing to pass over: this checkout's commit is the installed one"
else
    BULLETS="$(bash apps/draw/install.sh --check 2>&1 | sed -n 's/^  - /- /p')"
    if printf '%s\n' "$BULLETS" | grep -qv 'commit(s) behind this checkout'; then
        printf '%s\n' "$BULLETS" >&2
        fail "--check found more than the stamp's commit, so the quiet run above proves nothing"
    fi
    ok "quiet even though --check itself is non-zero on the stamp's commit alone"
fi

# --- and the fault it exists for --------------------------------------------
printf '\n# tools/test-install-drift.sh was here\n' >> "$APP"
run "$DIRTY"
git -C "$ROOT" checkout -- "$APP"

grep -q 'are not this checkout' "$DIRTY" \
    || { tail -20 "$DIRTY" >&2; fail "the note said nothing about an edited $APP"; }
grep -q "$(basename "$APP")" "$DIRTY" \
    || { tail -20 "$DIRTY" >&2; fail "the note fired but did not name $APP"; }
grep -q 'apps/draw/install.sh` puts this checkout' "$DIRTY" \
    || { tail -20 "$DIRTY" >&2; fail "the note did not say how to fix it"; }
ok "names the application, the file and the command that fixes it"

# A note and never a verdict. The run above is red -- every guard timed out at
# 1s -- so the exit status cannot distinguish the two on its own; what this
# asserts is that the note is printed on stdout among the other notes rather
# than listed among the failures.
grep -q '^note: the installed applications are not this checkout:' "$DIRTY" \
    || { tail -20 "$DIRTY" >&2; fail "the drift is not reported as a note"; }
grep -qE '^  (RED|CRASH|TIMEOUT) +install' "$DIRTY" \
    && fail "the drift was counted among the failed guards"
ok "reported as a note, not as a failed guard"

printf 'test-install-drift: every assertion passed\n'
