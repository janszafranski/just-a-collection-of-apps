#!/usr/bin/env bash
# Tests which mode tools/hooks/pre-push picks, from the refs git feeds it.
#
#   tools/test-pre-push.sh           # ~1s, runs no guard
#
# The hook decides one thing and it decides it from stdin: a push whose target
# is `main` runs `tools/check-all.py` with no mode flag, and a push to anything
# else runs it with `--push`. That difference is the whole of JAN-840 --
# `--push` substitutes `check-webmanual-fresh.py --branch`, which on a push to
# `main` reports the refresh commit's own four guides as the JAN-715 fault and
# stops the push.
#
# A decision made from parsed input is a decision that can quietly start coming
# out the other way, and this repository's standing lesson is that a thing
# nobody runs is a thing nobody knows is broken (JAN-418, JAN-765). So the
# parsing gets cases.
#
# **No guard is run.** The hook resolves its runner as
# `$(git rev-parse --show-toplevel)/tools/check-all.py`, so each case runs the
# real hook from inside a scratch `git init` whose `tools/check-all.py` is three
# lines that record their arguments. Each case costs milliseconds instead of the
# ~170s a real run costs, and the file under test is the committed hook itself
# rather than a copy of it.
#
# A scratch repository and not a `python3` shim on PATH: the shim is what this
# was written as first, and an agent runtime's `BASH_ENV` prepended its own
# directory to PATH on every `bash -c`, so the real interpreter won and the case
# silently took 170 seconds instead of failing. A fixture that can be quietly
# overtaken is not a fixture. Redirecting the runner through an environment
# variable was the other option and is worse: that would be a way to neuter the
# gate without saying so, and `--no-verify` already exists for the times you
# mean it.
#
# Not globbed by check-all.py (`check-*.py` does not match `test-*.sh`), for the
# same reason test-check-site-fresh.sh is not: it tests the gate rather than
# being one. Run it when you change the hook.
set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
HOOK="$HERE/hooks/pre-push"
[ -x "$HOOK" ] || { printf 'not executable: %s\n' "$HOOK" >&2; exit 2; }

Z=0000000000000000000000000000000000000000
SHA=1111111111111111111111111111111111111111
OLD=2222222222222222222222222222222222222222

WORK="$(mktemp -d "${TMPDIR:-/tmp}/test-pre-push.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT INT TERM

# A repository for the hook to find itself in, holding a runner that records
# rather than runs. `git -c init.defaultBranch` keeps git's hint off the output;
# nothing here reads the branch name.
REPO="$WORK/repo"
export ARGS_FILE="$WORK/args"
mkdir -p "$REPO/tools"
git -c init.defaultBranch=main init -q "$REPO"
cat > "$REPO/tools/check-all.py" <<'PY'
import os, sys
open(os.environ["ARGS_FILE"], "w").write(" ".join(sys.argv[1:]) + "\n")
PY

PASS=0
FAIL=0
ok()  { PASS=$((PASS + 1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf '  FAIL  %s\n' "$1"; printf '        %s\n' "$2"; }

# run_hook <expected mode flags, or RAN-NOTHING> <name> <<< the ref lines
run_hook() {
    local want="$1" name="$2"
    : > "$ARGS_FILE"
    local out
    out="$(cd "$REPO" && bash "$HOOK" origin git@example.invalid:x/y 2>&1)"
    local rc=$?
    local got
    got="$(cat "$ARGS_FILE")"
    if [ "$want" = "RAN-NOTHING" ]; then
        if [ $rc -eq 0 ] && [ ! -s "$ARGS_FILE" ]; then
            ok "$name"
        else
            bad "$name" "exit $rc, runner got '$got', said: $out"
        fi
        return
    fi
    if [ $rc -ne 0 ]; then
        bad "$name" "hook exited $rc: $out"
    elif [ "$got" = "$want" ]; then
        ok "$name"
    else
        bad "$name" "wanted mode '$want', got '$got'"
    fi
}

printf 'pre-push mode selection:\n'

run_hook "--push" "a push to a branch runs --push" <<EOF
refs/heads/topic $SHA refs/heads/topic $Z
EOF

run_hook "" "a push to main runs no mode flag -- the guide rebuild (JAN-840)" <<EOF
refs/heads/main $SHA refs/heads/main $OLD
EOF

# main's mode is the stricter of the two for the one guard that differs, so a
# mixed push takes it rather than the branch's.
run_hook "" "main and a branch in one push runs main's mode" <<EOF
refs/heads/topic $SHA refs/heads/topic $Z
refs/heads/main $SHA refs/heads/main $OLD
EOF

# A deletion carries no tree, so it neither needs guards nor sets the mode --
# otherwise `git push origin :main` would make an unrelated branch push pay for
# the guide rebuild, and 77 extra seconds on a delete is how a hook gets
# uninstalled.
run_hook "RAN-NOTHING" "a deletion on its own runs nothing" <<EOF
(delete) $Z refs/heads/topic $SHA
EOF

run_hook "--push" "deleting main does not pick main's mode" <<EOF
(delete) $Z refs/heads/main $SHA
refs/heads/topic $SHA refs/heads/topic $Z
EOF

# HEAD pushed to main by sha, which is what `git push origin HEAD:main` feeds.
# The local ref is not what the mode reads; the remote one is.
run_hook "" "the remote ref decides, not the local one" <<EOF
refs/heads/jan840-gate-mode $SHA refs/heads/main $OLD
EOF

# A tag, and a branch whose name merely contains "main": neither is main.
run_hook "--push" "a tag is not main" <<EOF
refs/tags/v1.2 $SHA refs/tags/v1.2 $Z
EOF

run_hook "--push" "refs/heads/maintenance is not main" <<EOF
refs/heads/maintenance $SHA refs/heads/maintenance $Z
EOF

printf '%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
