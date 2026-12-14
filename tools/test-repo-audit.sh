#!/usr/bin/env bash
# Tests tools/repo-audit.sh against a sandbox of repos whose right answers we
# wrote ourselves.
#
#   tools/test-repo-audit.sh
#
# repo-audit.sh is the only thing that checks the one-repo-with-a-remote rule
# (JAN-229), and it is meant to be run from the board sweep, where nobody reads
# the output when it says nothing. A detector that has quietly stopped
# detecting is worse than no detector, because it also stops anyone looking by
# hand — which is how all six of JAN-155, JAN-59, JAN-199, JAN-221, JAN-222 and
# JAN-223 were found. So the cases that must stay *quiet* are tested as hard as
# the ones that must shout:
#
#   - a symlinked second path is JAN-221's fix and must read as one healthy
#     repo, not as two checkouts
#   - a tree somebody is editing right now must not be reported as loose work
#   - a clean, pushed, tracked repo must produce no output and exit 0
#   - a branch ahead of an upstream ref that stopped moving when the work was
#     merged to main is a note: calling that a breach is what JAN-265 caught
#
# The cases that must shout now include the ones no scan root contains. The
# checked-in repo-audit-extra-paths list is the only reason webcreator and
# TrademarkRewrite are seen at all, so both the mechanism and the two entries
# are tested.
#
# And the audit's own version, because the first fix for JAN-265 landed on main
# and the sweep went on reporting the bug it fixed: the checkout it was run
# from was parked on a feature branch, so the script on disk there was still
# the one from before the fix. A detector that cannot say "you are running
# last week's me" gets the fix itself disbelieved.
#
# The "remotes" here are bare repos on disk, with each clone's origin URL
# rewritten to an https one afterwards: the already-fetched refs/remotes/origin
# refs are what the audit actually measures against, so the rewrite gives a
# repo that looks remote without this test needing a network.
set -uo pipefail

TOOLS="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
AUDIT="$TOOLS/repo-audit.sh"
[ -x "$AUDIT" ] || { printf 'not executable: %s\n' "$AUDIT" >&2; exit 2; }

# Every `git` below builds a fixture, so it goes to a git that can commit —
# which under an agent run is not the one first on PATH (JAN-591). The function
# is not exported, so repo-audit.sh itself still runs under the PATH it would
# see in the sweep: the thing under test keeps its own environment.
# shellcheck source=tools/fixture-git.sh
. "$TOOLS/fixture-git.sh"
git() { fgit "$@"; }

PASS=0
FAIL=0
ok()  { PASS=$((PASS + 1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf '  FAIL  %s\n' "$1"; printf '        %s\n' "$2"; }

WORK="$(mktemp -d "${TMPDIR:-/tmp}/repo-audit-test.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
# For repo-audit.sh itself, which runs as a child and reads whatever it is
# given. `fgit` supplies the fixtures' own ident per call and does not read
# these — an agent run deletes them before git ever sees them (JAN-591).
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t

# A bare repo with one commit on main, plus a clone to push follow-ups from.
seed_remote() {                                   # seed_remote <name>
    git init -q --bare "$WORK/remotes/$1.git"
    git clone -q "$WORK/remotes/$1.git" "$WORK/seed/$1" 2>/dev/null
    git -C "$WORK/seed/$1" commit -q --allow-empty -m first
    git -C "$WORK/seed/$1" push -q origin HEAD:refs/heads/main
}

# A clone whose origin then claims to be on GitHub.
clone_as() {                                      # clone_as <remote> <path>
    git clone -q -b main "$WORK/remotes/$1.git" "$2"
    git -C "$2" remote set-url origin "https://github.com/janszafranski/$1.git"
}

# STATUS is captured before the filter runs, so the audit's exit code is the
# audit's own and never grep's.
run_audit() {                                     # run_audit <root> [args...]
    local root=$1; shift
    OUT=$("$AUDIT" "$@" "$root" 2>&1)
    STATUS=$?
    OUT=$(printf '%s\n' "$OUT" | without_launcher_noise)
}

# Same thing with a list of paths to visit on top of the root. Setting
# REPO_AUDIT_EXTRA_PATHS is what brings the list into play beside an explicit
# root, so the real ~/.local/share/webcreator is never involved in a test run.
run_audit_listing() {                 # run_audit_listing <list> <root> [args...]
    local list=$1 root=$2; shift 2
    OUT=$(REPO_AUDIT_EXTRA_PATHS="$list" "$AUDIT" "$@" "$root" 2>&1)
    STATUS=$?
    OUT=$(printf '%s\n' "$OUT" | without_launcher_noise)
}

line_for() {                                      # line_for <path substring>
    printf '%s\n' "$OUT" | grep -- "$1" | head -1
}

mkdir -p "$WORK/remotes" "$WORK/seed"

# Every fixture below is built out of commits, so prove once that this git can
# make one — otherwise a single cause reads as a dozen unrelated failures.
fixture_git_require || exit 2

# ---------------------------------------------------------------- the quiet root
# Everything here is correct, so the audit must print nothing and exit 0.

QUIET="$WORK/quiet"
mkdir -p "$QUIET"
seed_remote alpha
clone_as alpha "$QUIET/alpha"
# JAN-221's fix: the second path is a symlink to the first, not a second tree.
ln -s "$QUIET/alpha" "$QUIET/alpha-link"
# Work in progress right now is not loose work.
printf 'editing\n' >"$QUIET/alpha/wip.txt"

run_audit "$QUIET"
if [ -z "$OUT" ] && [ "$STATUS" -eq 0 ]; then
    ok "a healthy repo is silent and exits 0"
else
    bad "a healthy repo is silent and exits 0" "status $STATUS, output: $OUT"
fi

run_audit "$QUIET" -v
case "$(printf '%s\n' "$OUT" | grep -c '^ok ')" in
    1) ok "the symlinked second path collapses into one repo, not two" ;;
    *) bad "the symlinked second path collapses into one repo, not two" "$OUT" ;;
esac
if printf '%s\n' "$OUT" | grep -q 'checkouts at'; then
    bad "a symlink does not read as a duplicate checkout" "$OUT"
else
    ok "a symlink does not read as a duplicate checkout"
fi
if printf '%s\n' "$OUT" | grep -q 'uncommitted'; then
    bad "a tree edited this minute is not loose work" "$OUT"
else
    ok "a tree edited this minute is not loose work"
fi

# ------------------------------------------------------------- the noisy root
# One repo per finding, so a mistake in one cannot mask another.

NOISY="$WORK/noisy"
mkdir -p "$NOISY"

# 1. No origin at all — JAN-155 / JAN-199 / JAN-221 / JAN-222.
git init -q "$NOISY/no-remote"
git -C "$NOISY/no-remote" commit -q --allow-empty -m only

# 2. An origin that is a path on this machine is still one disk — the shape the
#    workspace clone of ScoreScan has.
seed_remote bravo
git clone -q -b main "$WORK/remotes/bravo.git" "$NOISY/local-origin"

# 3. origin, but the branch does not say where it belongs, and its commit is
#    nowhere else.
seed_remote charlie
clone_as charlie "$NOISY/no-upstream"
git -C "$NOISY/no-upstream" checkout -q -b sideways
git -C "$NOISY/no-upstream" commit -q --allow-empty -m 'only here'

# 4. Unpushed is unfinished.
seed_remote delta
clone_as delta "$NOISY/ahead"
git -C "$NOISY/ahead" commit -q --allow-empty -m 'not pushed'

# 5. Loose work older than a day.
seed_remote echo_
clone_as echo_ "$NOISY/stale"
printf 'forgotten\n' >"$NOISY/stale/old.txt"
touch -d '3 days ago' "$NOISY/stale/old.txt"

# 6. A ref that neither `git push --all` nor `git clone` would carry — the
#    refs/snapshots ref that held 2,106 insertions in serif-linux (JAN-223).
seed_remote foxtrot
clone_as foxtrot "$NOISY/stranded-ref"
git -C "$NOISY/stranded-ref" commit -q --allow-empty -m 'snapshot only'
git -C "$NOISY/stranded-ref" update-ref refs/snapshots/wip HEAD
git -C "$NOISY/stranded-ref" reset -q --hard origin/main

# 7. Two real checkouts of one remote at two different commits — JAN-221.
seed_remote golf
clone_as golf "$NOISY/twice-a"
clone_as golf "$NOISY/twice-b"
git -C "$WORK/seed/golf" commit -q --allow-empty -m second
git -C "$WORK/seed/golf" push -q origin HEAD:refs/heads/main
git -C "$NOISY/twice-b" pull -q --ff-only "$WORK/remotes/golf.git" main

# 8. ...but two checkouts sitting on the *same* commit are not a finding. This
#    is how artrage-linux reads after JAN-222: the durable tree in ~/src and the
#    demoted workspace clone, both pushed, both on the same commit.
seed_remote hotel
clone_as hotel "$NOISY/same-a"
clone_as hotel "$NOISY/same-b"

# 9. A branch cut a moment ago has no upstream and nothing to lose. Agents make
#    these constantly, so it must be a note: if it failed the sweep the sweep
#    would fail every time and stop being read.
seed_remote india
clone_as india "$NOISY/fresh-branch"
git -C "$NOISY/fresh-branch" checkout -q -b jan-999-just-started

# 10. jan-259-picture-filter's shape (JAN-265): a branch pushed to its own
#     remote branch, then carried on and landed on main. Its own upstream ref
#     never moved, so it is ahead of it by every commit since — and origin has
#     all of them. Ahead of a stale upstream is a note, not seven lost commits.
seed_remote juliet
git clone -q -b main "$WORK/remotes/juliet.git" "$NOISY/stale-upstream"
git -C "$NOISY/stale-upstream" checkout -q -b jan-259-picture-filter
git -C "$NOISY/stale-upstream" push -q -u origin jan-259-picture-filter
git -C "$NOISY/stale-upstream" commit -q --allow-empty -m 'the work'
git -C "$NOISY/stale-upstream" commit -q --allow-empty -m 'the rest of it'
git -C "$NOISY/stale-upstream" push -q origin HEAD:refs/heads/main
git -C "$NOISY/stale-upstream" fetch -q origin
git -C "$NOISY/stale-upstream" remote set-url origin "https://github.com/janszafranski/juliet.git"

# 11. A bundle of the stranded commit, sitting on the same disk, next to the
#     repo. link2ctl has exactly this (JAN-265) and it is still a breach: a
#     bundle on this machine is not somewhere else.
seed_remote kilo
clone_as kilo "$NOISY/bundled"
git -C "$NOISY/bundled" commit -q --allow-empty -m 'only here, but there is a bundle'
git -C "$NOISY/bundled" bundle create -q "$NOISY/bundled-backup.bundle" --all 2>/dev/null

run_audit "$NOISY"

expect_breach() {                                 # expect_breach <dir> <regex>
    local line; line=$(line_for "/$1 ")
    if [ -z "$line" ]; then
        bad "$1: $2" "no line for it at all"
    elif [[ $line != BREACH* ]]; then
        bad "$1: $2" "not reported as a breach: $line"
    elif [[ ! $line =~ $2 ]]; then
        bad "$1: $2" "$line"
    else
        ok "$1 reads as a breach: $2"
    fi
}

expect_note() {                                   # expect_note <dir> <regex>
    local line; line=$(line_for "/$1 ")
    if [ -z "$line" ]; then
        bad "$1: $2" "no line for it at all"
    elif [[ $line != note* ]]; then
        bad "$1: $2" "should be a note, not a breach: $line"
    elif [[ ! $line =~ $2 ]]; then
        bad "$1: $2" "$line"
    else
        ok "$1 reads as a note: $2"
    fi
}

expect_breach no-remote     'no origin remote'
expect_breach local-origin  'origin is a local path'
expect_breach no-upstream   'branch sideways has no upstream and 1 commit only here'
expect_breach ahead         '1 commit on main not pushed'
expect_breach bundled       '1 commit on main not pushed'
expect_note   stale         'oldest uncommitted change is 3d'
expect_note   stranded-ref  'refs/snapshots/wip'
expect_note   fresh-branch  'no upstream, though origin has every commit on it'
expect_note   stale-upstream '2 commits ahead of origin/jan-259-picture-filter'

if printf '%s\n' "$OUT" | grep -q 'janszafranski/golf: 2 checkouts at 2 different commits'; then
    ok "two real checkouts at different commits are one line, not two"
else
    bad "two real checkouts at different commits are one line, not two" "$OUT"
fi

if printf '%s\n' "$OUT" | grep -q 'hotel'; then
    bad "two checkouts on the same commit are not a finding" "$(line_for hotel)"
else
    ok "two checkouts on the same commit are not a finding"
fi

if [ "$STATUS" -eq 1 ]; then
    ok "a root with breaches exits 1"
else
    bad "a root with breaches exits 1" "exit was $STATUS"
fi

# Notes on their own must not fail the run: that is what keeps the exit status
# meaning "something is on one disk" rather than "something is untidy".
NOTES_ONLY="$WORK/notes-only"
mkdir -p "$NOTES_ONLY"
mv "$NOISY/stale" "$NOTES_ONLY/stale"
mv "$NOISY/stranded-ref" "$NOTES_ONLY/stranded-ref"
run_audit "$NOTES_ONLY"
if [ "$STATUS" -eq 0 ] && printf '%s\n' "$OUT" | grep -q '^note'; then
    ok "notes are reported but do not fail the run"
else
    bad "notes are reported but do not fail the run" "status $STATUS, output: $OUT"
fi

# ------------------------------------------------- repos no root contains
# webcreator and TrademarkRewrite are under no scan root, so the sweep could
# not see them and reported 6 of 32 repos on a machine that had 8 of 34
# (JAN-265). The list is the only thing that reaches them: a repo outside the
# root must be audited because it is named, and a name that no longer points at
# anything must say so rather than going quiet.

OUTSIDE="$WORK/outside"
mkdir -p "$OUTSIDE"
git init -q "$OUTSIDE/elsewhere"
git -C "$OUTSIDE/elsewhere" commit -q --allow-empty -m 'nowhere near a root'

LIST="$WORK/extra-paths"
cat >"$LIST" <<EOF
# a comment, and a blank line, both ignored

  $OUTSIDE/elsewhere
$OUTSIDE/moved-away
EOF

run_audit "$QUIET"
if printf '%s\n' "$OUT" | grep -q 'elsewhere'; then
    bad "a repo outside the roots is invisible without the list" "$OUT"
else
    ok "a repo outside the roots is invisible without the list"
fi

run_audit_listing "$LIST" "$QUIET"
expect_breach elsewhere 'no origin remote'
if printf '%s\n' "$OUT" | grep -q 'moved-away.*not on this disk'; then
    ok "a listed path that has gone is reported, so the list cannot rot"
else
    bad "a listed path that has gone is reported, so the list cannot rot" "$OUT"
fi
if [ "$STATUS" -eq 1 ]; then
    ok "a listed repo outside the roots fails the run like any other breach"
else
    bad "a listed repo outside the roots fails the run like any other breach" "exit was $STATUS"
fi

# The mechanism is no use if the two trees it exists for are not in the list.
CHECKED_IN_LIST="$(dirname -- "$AUDIT")/repo-audit-extra-paths"
for entry in '~/.local/share/webcreator' '~/TrademarkRewrite'; do
    if grep -qx -- "$entry" "$CHECKED_IN_LIST" 2>/dev/null; then
        ok "the checked-in list still names $entry (JAN-232)"
    else
        bad "the checked-in list still names $entry (JAN-232)" \
            "not in $CHECKED_IN_LIST"
    fi
done

# --------------------------------------------- the audit's own version
# ~/src/just-a-collection-of-apps sat on branch jan271-photoplus-reader while
# the fix was on main, so tools/repo-audit.sh there was the blob from 04dcaf8^
# and the sweep answered as the pre-fix script. Three cases: the copy origin
# has keeps quiet, an older committed copy says which one it is, and a copy
# being edited keeps quiet too.

SELFDIR="$WORK/selfcheck"
seed_remote mike
git clone -q -b main "$WORK/remotes/mike.git" "$SELFDIR"
mkdir -p "$SELFDIR/tools"
# v1, then v2: both on main, so the clone's origin/main has v2 and v1 is
# reachable behind it, which is the shape a landed fix leaves.
sed '1a # the version from before the fix' "$AUDIT" >"$SELFDIR/tools/repo-audit.sh"
chmod +x "$SELFDIR/tools/repo-audit.sh"
git -C "$SELFDIR" add tools/repo-audit.sh
git -C "$SELFDIR" commit -q -m 'audit, before the fix'
SELF_V1=$(git -C "$SELFDIR" rev-parse --short HEAD)
cp "$AUDIT" "$SELFDIR/tools/repo-audit.sh"
chmod +x "$SELFDIR/tools/repo-audit.sh"
git -C "$SELFDIR" commit -q -am 'audit, with the fix'
git -C "$SELFDIR" push -q origin main
git -C "$SELFDIR" remote set-url origin "https://github.com/janszafranski/mike.git"

run_audit_from() {                            # run_audit_from <script> <root>
    OUT=$("$1" "$2" 2>&1)
    STATUS=$?
    OUT=$(printf '%s\n' "$OUT" | without_launcher_noise)
}

run_audit_from "$SELFDIR/tools/repo-audit.sh" "$QUIET"
if [ -z "$OUT" ] && [ "$STATUS" -eq 0 ]; then
    ok "the copy origin has says nothing about itself"
else
    bad "the copy origin has says nothing about itself" "status $STATUS, output: $OUT"
fi

git -C "$SELFDIR" checkout -q -b parked "$SELF_V1"
run_audit_from "$SELFDIR/tools/repo-audit.sh" "$QUIET"
if printf '%s\n' "$OUT" | grep -q "is the copy from $SELF_V1 .*not the one origin/"; then
    ok "a sweep running an older committed copy of the audit says so (JAN-265)"
else
    bad "a sweep running an older committed copy of the audit says so (JAN-265)" "$OUT"
fi
if [ "$STATUS" -eq 0 ]; then
    ok "an old copy of the audit is a note, not a breach"
else
    bad "an old copy of the audit is a note, not a breach" "exit was $STATUS"
fi

# Whoever is editing the detector already knows. Matching no commit is the
# test for that, and it is why this is by blob rather than by branch.
git -C "$SELFDIR" checkout -q main
printf '# being edited right this minute\n' >>"$SELFDIR/tools/repo-audit.sh"
run_audit_from "$SELFDIR/tools/repo-audit.sh" "$QUIET"
if [ -z "$OUT" ] && [ "$STATUS" -eq 0 ]; then
    ok "a copy being edited is not reported as an old one"
else
    bad "a copy being edited is not reported as an old one" "status $STATUS, output: $OUT"
fi

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
