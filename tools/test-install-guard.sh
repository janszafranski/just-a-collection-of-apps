#!/usr/bin/env bash
# Tests tools/install-source-guard.sh — the guard that stops an install from
# one branch taking another branch's work off the machine, the stamp that
# records which commit is installed, and the report that reads it back.
#
#   tools/test-install-guard.sh
#
# Three repositories carry a copy of that file (just-a-collection-of-apps,
# graphicartist, pagedesigner), and this is the suite for all three: the last
# section reads the copy out of each sibling's `main` and `origin/main` and
# compares it byte for byte, and checks that the install paths on those refs
# call it — so one of them drifting, or never landing, is a failing test rather
# than a surprise six weeks later. Point it at them with
#
#   ISG_SIBLINGS=/path/to/graphicartist:/path/to/pagedesigner
#
# if they are somewhere other than the roots searched by default — beside the
# main checkout of this one, and `src/` beside it, which is where this machine
# keeps them (`/home/jan/just-a-collection-of-apps` next to
# `/home/jan/src/pagedesigner`) — or
#
#   ISG_SIBLINGS=none
#
# to say deliberately that this machine has only one of the three. A sibling it
# cannot read is a failure, not a skip: the two are indistinguishable in a
# summary line, and the skip is the one that let JAN-368 be reported done with
# the guard landed in one repository of three.
#
# Why a suite rather than running it by hand once: the thing being tested is a
# refusal, and a refusal is the one behaviour nobody exercises again after the
# day it is written. JAN-368 is what a missing one cost — seven applications on
# this machine, four of them silently reverted to another branch, with no error
# anywhere. The cases that matter most here are the ones where the guard must
# stay OUT of the way: a release tarball with no git in it, a checkout with no
# `main`, a deliberate --force. A guard that refuses those gets switched off,
# and then it is not a guard.
#
# Every case runs against a throwaway repository built below, not against this
# one: this checkout's own topology changes under you in a fleet where nine
# worktrees are live, and a suite that depended on it would pass or fail by
# accident.
set -uo pipefail

# Every fixture below is a scratch repository driven by a bare `git`, so none
# of git's repository-locating variables may survive into this process. Git
# exports GIT_DIR and its siblings into a hook (githooks(7)), and the first run
# of this suite from the pre-push hook (JAN-912) put every fixture commit,
# branch and worktree into the real clone and set its `core.bare = true`,
# which stopped every worktree of it working. `--local-env-vars` is git's own
# list of them.
unset $(git rev-parse --local-env-vars)

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
GUARD="$REPO/tools/install-source-guard.sh"

PASS=0
FAIL=0
SKIP=0
ok()   { PASS=$((PASS + 1)); printf '  ok    %s\n' "$1"; }
bad()  { FAIL=$((FAIL + 1)); printf '  FAIL  %s\n' "$1"; printf '        %s\n' "$2"; }
skip() { SKIP=$((SKIP + 1)); printf '  skip  %s\n' "$1"; }

WORK="$(mktemp -d "${TMPDIR:-/tmp}/isg-test.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

# `git` without a committer identity refuses to commit, and a test suite must
# not care what the person running it has configured.
#
# Putting the identity in the environment was not enough, which is what the
# comment here used to claim: an agent run's git wrapper *deletes* every
# inherited GIT_AUTHOR_*/GIT_COMMITTER_* variable before setting its own four to
# the empty string, so exporting them and passing `-c user.name` both die with
# "empty ident name". Until 14 December this suite built no fixture at all under
# an agent and reported 48 failures that were one cause. fixture-git.sh resolves
# a git that is not the wrapper; see JAN-591 for the measurement.
# shellcheck source=tools/fixture-git.sh
. "$REPO/tools/fixture-git.sh"
fixture_git_require || exit 2

g() { fgit "$@"; }

# ---------------------------------------------------------------------------
# One fixture repository, with every topology the guard has an opinion about:
#
#   A ── B            main
#         ╰── C       ahead   (a descendant: installing it is fine)
#   ╰───── D          side    (diverged: B is not in it)
#   A                 behind  (strictly behind: B is not in it)
#
# Built once. Each `git` here is a second or two under an agent run's wrapper,
# and the suite is worth having fast enough that people run it.
# ---------------------------------------------------------------------------
FIX="$WORK/fixture"
mkdir -p "$FIX"
g init -q -b main "$FIX"
printf 'one\n' > "$FIX/file"
g -C "$FIX" add file
g -C "$FIX" commit -qm 'A'
A="$(g -C "$FIX" rev-parse HEAD)"
printf 'two\n' > "$FIX/file"
g -C "$FIX" commit -qam 'B — the commit a stale branch would undo'
B="$(g -C "$FIX" rev-parse HEAD)"
g -C "$FIX" branch behind "$A"
g -C "$FIX" checkout -q -b ahead
printf 'three\n' > "$FIX/file"
g -C "$FIX" commit -qam 'C'
C="$(g -C "$FIX" rev-parse HEAD)"
g -C "$FIX" checkout -q -b side "$A"
printf 'other\n' > "$FIX/other"
g -C "$FIX" add other
g -C "$FIX" commit -qm 'D'
D="$(g -C "$FIX" rev-parse HEAD)"
# `sibling` is JAN-412's whole case: a second branch off B, so `ahead` and
# `sibling` are each 1 ahead of main and 0 behind it. Both pass the main check,
# and neither is a descendant of the other — which is why nothing about their
# topology against `main` can tell them apart, and only the stamp beside the
# payload can. The file it adds is disjoint from `ahead`'s change, because that
# is the shape JAN-366 actually had: two unrelated fixes, each the only copy of
# itself.
g -C "$FIX" checkout -q -b sibling "$B"
printf 'readout\n' > "$FIX/sizing-readout"
g -C "$FIX" add sizing-readout
g -C "$FIX" commit -qm 'E — the sizing readout, on a branch and nowhere else'
E="$(g -C "$FIX" rev-parse HEAD)"
# Detached, so that no branch below is "already used by worktree" — the
# fixture's own working tree is never looked at again.
g -C "$FIX" checkout -q --detach

# A worktree per branch, so a case never has to move the fixture's HEAD and
# the cases stay independent of the order they run in.
g -C "$FIX" worktree add -q "$WORK/on-main" main
g -C "$FIX" worktree add -q "$WORK/on-ahead" ahead
g -C "$FIX" worktree add -q "$WORK/on-sibling" sibling
g -C "$FIX" worktree add -q "$WORK/on-behind" behind
g -C "$FIX" worktree add -q "$WORK/on-side" side

# A repository with no `main` at all: the normal shape of a clone whose default
# branch is called something else, and a case the guard must not refuse.
NOMAIN="$WORK/nomain"
mkdir -p "$NOMAIN"
g init -q -b trunk "$NOMAIN"
printf 'x\n' > "$NOMAIN/file"
g -C "$NOMAIN" add file
g -C "$NOMAIN" commit -qm 'only commit'

# Not a repository at all, and a repository with no commit yet.
NOGIT="$WORK/nogit"; mkdir -p "$NOGIT"; printf 'x\n' > "$NOGIT/file"
UNBORN="$WORK/unborn"; mkdir -p "$UNBORN"; g init -q -b main "$UNBORN"

# ---------------------------------------------------------------------------
# A case is a function run in a subshell with the library sourced, so one
# case's INSTALL_SOURCE_GUARD_FORCE or ISG_COMMIT cannot reach the next.
# ---------------------------------------------------------------------------
run() { # run <shell to evaluate>; echoes its output, exits with its status
    ( set +e
      # shellcheck disable=SC1090
      . "$GUARD"
      eval "$*"
    ) 2>&1
}

# The guard refuses by exiting, so the status has to be read off the subshell
# rather than printed from the line after the call — which is the line that
# never runs. GUARD_OUT and GUARD_RC are what the cases then assert on.
guarded() { # guarded <source dir> [env assignment...]
    local dir="$1"; shift
    GUARD_OUT="$(run "$* install_source_guard \"$dir\"")"
    GUARD_RC=$?
}

# The same, with a payload directory — the second question the guard asks, and
# the one no caller could ask before JAN-412 because the guard was never handed
# the payload. A separate helper rather than a second argument on `guarded`, so
# that the cases above keep asserting the no-payload behaviour this file
# shipped with: a caller that has no payload to point at must still get the
# main check and nothing else.
guarded_against() { # guarded_against <source dir> <payload dir> [env assignment...]
    local dir="$1" payload="$2"; shift 2
    GUARD_OUT="$(run "$* install_source_guard \"$dir\" \"$payload\"")"
    GUARD_RC=$?
}

# A payload directory stamped as if it had been installed from <source dir>,
# with its files copied out of that tree so that the content comparison has
# something real to look at.
stamped_payload() { # stamped_payload <name> <source worktree> -> echoes the path
    local dir="$WORK/$1"
    rm -rf "$dir"; mkdir -p "$dir"
    ( cd "$2" && git ls-files ) | while IFS= read -r f; do
        [ -n "$f" ] && mkdir -p "$dir/$(dirname -- "$f")" && cp "$2/$f" "$dir/$f"
    done
    run "install_source_record \"$2\" \"$dir\"" >/dev/null
    printf '%s' "$dir"
}

echo "fixture: main=${B:0:7} ahead=${C:0:7} side=${D:0:7} behind=${A:0:7}"
echo

# --- what the checkout is ----------------------------------------------------
echo "install_source_describe:"

out="$(run 'install_source_describe "'"$WORK/on-main"'" && printf "%s %s %s" "$ISG_COMMIT" "$ISG_BRANCH" "${ISG_DIRTY:-clean}"')"
[ "$out" = "$B main clean" ] \
    && ok "a clean checkout of main describes itself" \
    || bad "a clean checkout of main describes itself" "got '$out', wanted '$B main clean'"

printf 'edited\n' > "$WORK/on-main/file"
out="$(run 'install_source_describe "'"$WORK/on-main"'" && printf "%s" "${ISG_DIRTY:-clean}"')"
[ "$out" = 1 ] \
    && ok "a tracked file edited makes the tree dirty" \
    || bad "a tracked file edited makes the tree dirty" "got '$out'"
g -C "$WORK/on-main" checkout -q -- file

# The subtle one. An installer copies FILES, not commits, so a file that is
# only untracked still lands on the machine — and a stamp that called that
# install a commit would be wrong about it.
printf 'new\n' > "$WORK/on-main/untracked"
out="$(run 'install_source_describe "'"$WORK/on-main"'" && printf "%s" "${ISG_DIRTY:-clean}"')"
[ "$out" = 1 ] \
    && ok "an untracked file alone makes the tree dirty" \
    || bad "an untracked file alone makes the tree dirty" "got '$out'"
rm -f "$WORK/on-main/untracked"

run 'install_source_describe "'"$NOGIT"'"' >/dev/null
out="$(run 'if install_source_describe "'"$NOGIT"'"; then echo yes; else printf "no:%s" "$ISG_COMMIT$ISG_BRANCH$ISG_DIRTY"; fi')"
[ "$out" = "no:" ] \
    && ok "a directory that is not a checkout describes nothing, and says so" \
    || bad "a directory that is not a checkout describes nothing, and says so" "got '$out'"

out="$(run 'if install_source_describe "'"$UNBORN"'"; then echo yes; else echo no; fi')"
[ "$out" = no ] \
    && ok "a repository with no commit yet describes nothing" \
    || bad "a repository with no commit yet describes nothing" "got '$out'"
echo

# --- the guard ---------------------------------------------------------------
echo "install_source_guard:"

for tree in on-main on-ahead; do
    guarded "$WORK/$tree"
    [ "$GUARD_RC" = 0 ] && [ -z "$GUARD_OUT" ] \
        && ok "$tree installs, and the guard says nothing about it" \
        || bad "$tree installs silently" "rc=$GUARD_RC, said '$GUARD_OUT'"
done

guarded "$WORK/on-behind"
[ "$GUARD_RC" = 1 ] \
    && ok "a branch main has moved past is refused" \
    || bad "a branch main has moved past is refused" "rc=$GUARD_RC"
case "$GUARD_OUT" in
    *'does not carry everything main carries'*)
        ok "the refusal says what is wrong with the tree" ;;
    *)  bad "the refusal says what is wrong with the tree" "got '$GUARD_OUT'" ;;
esac
case "$GUARD_OUT" in
    *"the commit a stale branch would undo"*)
        ok "the refusal names the commits that would be lost" ;;
    *)  bad "the refusal names the commits that would be lost" "got '$GUARD_OUT'" ;;
esac
case "$GUARD_OUT" in
    *'--force'*) ok "the refusal names the way past it" ;;
    *) bad "the refusal names the way past it" "got '$GUARD_OUT'" ;;
esac

guarded "$WORK/on-side"
[ "$GUARD_RC" = 1 ] \
    && ok "a branch that has diverged from main is refused" \
    || bad "a branch that has diverged from main is refused" "rc=$GUARD_RC, said '$GUARD_OUT'"

# The escape. The flag an installer takes sets this variable, so this is the
# whole of it.
guarded "$WORK/on-side" 'INSTALL_SOURCE_GUARD_FORCE=1'
case "$GUARD_RC:$GUARD_OUT" in
    0:*--force*) ok "--force installs a diverged branch, and says it did" ;;
    *) bad "--force installs a diverged branch, and says it did" "rc=$GUARD_RC, said '$GUARD_OUT'" ;;
esac

# The cases where there is nothing to guard. Each of these is a real way to
# install this software, and refusing any of them would get the guard removed.
guarded "$NOMAIN"
[ "$GUARD_RC" = 0 ] && [ -z "$GUARD_OUT" ] \
    && ok "a repository with no main branch installs silently" \
    || bad "a repository with no main branch installs silently" "rc=$GUARD_RC, said '$GUARD_OUT'"

guarded "$NOGIT"
[ "$GUARD_RC" = 0 ] && [ -z "$GUARD_OUT" ] \
    && ok "an unpacked tarball — no git at all — installs silently" \
    || bad "an unpacked tarball — no git at all — installs silently" "rc=$GUARD_RC, said '$GUARD_OUT'"

# origin/main, for the fleet that lands by pulling rather than by local merge.
# HEAD is `main` itself here and still behind it, which is exactly the case a
# guard that only looked at the local branch would wave through.
g -C "$FIX" update-ref refs/remotes/origin/main "$C"
guarded "$WORK/on-main"
case "$GUARD_RC:$GUARD_OUT" in
    1:*'everything origin/main carries'*)
        ok "main itself is refused when origin/main is ahead of it" ;;
    *)  bad "main itself is refused when origin/main is ahead of it" "rc=$GUARD_RC, said '$GUARD_OUT'" ;;
esac
guarded "$WORK/on-ahead"
[ "$GUARD_RC" = 0 ] && [ -z "$GUARD_OUT" ] \
    && ok "a branch carrying both main and origin/main installs silently" \
    || bad "a branch carrying both main and origin/main installs silently" "rc=$GUARD_RC, said '$GUARD_OUT'"
g -C "$FIX" update-ref -d refs/remotes/origin/main
echo

# --- the guard against what is installed (JAN-412) ---------------------------
# The case the main check is structurally blind to. `ahead` and `sibling` are
# each 1 ahead of main and 0 behind, so both pass every assertion above; the
# only thing that distinguishes "installing `sibling` over `ahead`'s build"
# from a routine upgrade is the stamp the payload carries.
#
# Measured on JAN-366 before any of this existed: pagedesigner was installed
# from `jan-369-sizing-readout` (main + 1), and an install from
# `jan-351-hairline-scrollbars` (main + 1) would have taken the sizing readout
# off the machine — off a card already marked done — with the guard of the day
# saying nothing at all.
echo "install_source_guard, against what is already installed:"

INSTALLED_AHEAD="$(stamped_payload installed-ahead "$WORK/on-ahead")"

guarded_against "$WORK/on-sibling" "$INSTALLED_AHEAD"
[ "$GUARD_RC" = 1 ] \
    && ok "a sibling branch is refused over the other sibling's install" \
    || bad "a sibling branch is refused over the other sibling's install" "rc=$GUARD_RC, said '$GUARD_OUT'"
case "$GUARD_OUT" in
    *'does not carry what is already installed'*)
        ok "the refusal says it is about the installed build, not about main" ;;
    *)  bad "the refusal says it is about the installed build, not about main" "got '$GUARD_OUT'" ;;
esac
case "$GUARD_OUT" in
    *' C'*) ok "the refusal names the commit that would be lost" ;;
    *) bad "the refusal names the commit that would be lost" "got '$GUARD_OUT'" ;;
esac
case "$GUARD_OUT" in
    *'--force'*) ok "the installed-build refusal names the way past it" ;;
    *) bad "the installed-build refusal names the way past it" "got '$GUARD_OUT'" ;;
esac
# And the pair is symmetrical, which is the point: neither sibling is the
# privileged one, so whichever got installed first is the one protected.
INSTALLED_SIBLING="$(stamped_payload installed-sibling "$WORK/on-sibling")"
guarded_against "$WORK/on-ahead" "$INSTALLED_SIBLING"
[ "$GUARD_RC" = 1 ] \
    && ok "the refusal is symmetrical — whichever sibling installed first is protected" \
    || bad "the refusal is symmetrical — whichever sibling installed first is protected" "rc=$GUARD_RC"

# The cases this must NOT refuse. These matter more than the refusal: the
# guard's own scar is that one which cries wolf gets forced past, and a `main`
# check that refused a routine upgrade would be switched off in a day.
INSTALLED_MAIN="$(stamped_payload installed-main "$WORK/on-main")"
guarded_against "$WORK/on-ahead" "$INSTALLED_MAIN"
[ "$GUARD_RC" = 0 ] && [ -z "$GUARD_OUT" ] \
    && ok "a routine upgrade over an ancestor's install is silent" \
    || bad "a routine upgrade over an ancestor's install is silent" "rc=$GUARD_RC, said '$GUARD_OUT'"

guarded_against "$WORK/on-ahead" "$INSTALLED_AHEAD"
[ "$GUARD_RC" = 0 ] && [ -z "$GUARD_OUT" ] \
    && ok "reinstalling the very commit that is installed is silent" \
    || bad "reinstalling the very commit that is installed is silent" "rc=$GUARD_RC, said '$GUARD_OUT'"

guarded_against "$WORK/on-sibling" "$WORK/never-installed"
[ "$GUARD_RC" = 0 ] && [ -z "$GUARD_OUT" ] \
    && ok "a first install, with no payload there yet, is silent" \
    || bad "a first install, with no payload there yet, is silent" "rc=$GUARD_RC, said '$GUARD_OUT'"

guarded_against "$WORK/on-sibling" "$INSTALLED_AHEAD" 'INSTALL_SOURCE_GUARD_FORCE=1'
case "$GUARD_RC:$GUARD_OUT" in
    0:*--force*) ok "--force installs over another sibling's build, and says it did" ;;
    *) bad "--force installs over another sibling's build, and says it did" "rc=$GUARD_RC, said '$GUARD_OUT'" ;;
esac

# A payload from a commit this repository does not have at all. Unprovable
# either way — a build from Jan's own clone looks like this (JAN-315), and so
# does one from a branch since rewritten — so it reports and installs. Refusing
# it would make a second clone of the project uninstallable.
FOREIGN="$WORK/installed-foreign"; mkdir -p "$FOREIGN"
printf 'commit: %s\nbranch: elsewhere\nstate: clean\n' \
    '0000000000000000000000000000000000000000' > "$FOREIGN/.installed-from"
guarded_against "$WORK/on-sibling" "$FOREIGN"
case "$GUARD_RC:$GUARD_OUT" in
    0:*'not'*'a commit in this repository'*)
        ok "a payload from another clone reports and installs, rather than refusing" ;;
    *)  bad "a payload from another clone reports and installs, rather than refusing" "rc=$GUARD_RC, said '$GUARD_OUT'" ;;
esac

# The unstamped fallback: every install already on this machine when JAN-412
# was written. There is no commit to do topology with, so it compares content
# and REPORTS — refusing here would refuse the first install of the very fix
# that starts writing the stamp.
UNSTAMPED="$WORK/installed-unstamped"; mkdir -p "$UNSTAMPED"
printf 'two\n' > "$UNSTAMPED/file"
guarded_against "$WORK/on-sibling" "$UNSTAMPED"
[ "$GUARD_RC" = 0 ] \
    && ok "an unstamped payload is reported, not refused" \
    || bad "an unstamped payload is reported, not refused" "rc=$GUARD_RC, said '$GUARD_OUT'"
case "$GUARD_OUT" in
    *'carries no .installed-from'*)
        ok "the unstamped report says why it cannot be checked" ;;
    *)  bad "the unstamped report says why it cannot be checked" "got '$GUARD_OUT'" ;;
esac
case "$GUARD_OUT" in
    *'comparable file(s) match'*)
        ok "an unstamped payload whose content matches says so" ;;
    *)  bad "an unstamped payload whose content matches says so" "got '$GUARD_OUT'" ;;
esac
printf 'something else entirely\n' > "$UNSTAMPED/file"
guarded_against "$WORK/on-sibling" "$UNSTAMPED"
case "$GUARD_RC:$GUARD_OUT" in
    0:*'differ from what this tree would install'*)
        ok "an unstamped payload whose content differs reports the mismatch, and still installs" ;;
    *)  bad "an unstamped payload whose content differs reports the mismatch, and still installs" "rc=$GUARD_RC, said '$GUARD_OUT'" ;;
esac

# A built payload — no file in it has a counterpart in the source tree, which
# is every Qt install here. It must not read as "nothing to worry about" and it
# must not read as a mismatch either.
BUILT="$WORK/installed-built"; mkdir -p "$BUILT"
printf '\177ELF not really\n' > "$BUILT/graphicartist"
guarded_against "$WORK/on-sibling" "$BUILT"
case "$GUARD_RC:$GUARD_OUT" in
    0:*'carries no .installed-from'*)
        case "$GUARD_OUT" in
            *differ*|*match*) bad "a built payload with nothing comparable claims no content verdict" "got '$GUARD_OUT'" ;;
            *) ok "a built payload with nothing comparable claims no content verdict" ;;
        esac ;;
    *)  bad "a built payload with nothing comparable claims no content verdict" "rc=$GUARD_RC, said '$GUARD_OUT'" ;;
esac

# Both questions at once, and the order they are asked in. A tree that is
# behind `main` AND does not carry the installed build must refuse about the
# installed build first: `main` holding commits is a condition, a payload being
# overwritten is a loss, and the first sentence is the one that gets read.
guarded_against "$WORK/on-behind" "$INSTALLED_AHEAD"
case "$GUARD_RC:$GUARD_OUT" in
    1:*'does not carry what is already installed'*)
        ok "when both checks fail, the installed build is the one reported" ;;
    *)  bad "when both checks fail, the installed build is the one reported" "rc=$GUARD_RC, said '$GUARD_OUT'" ;;
esac

# More than one payload, because pagedesigner installs into two directories and
# a caller should be able to name both.
GUARD_OUT="$(run "install_source_guard \"$WORK/on-sibling\" \"$INSTALLED_MAIN\" \"$INSTALLED_AHEAD\"")"
GUARD_RC=$?
[ "$GUARD_RC" = 1 ] \
    && ok "several payload directories are all checked, not just the first" \
    || bad "several payload directories are all checked, not just the first" "rc=$GUARD_RC, said '$GUARD_OUT'"
echo

# --- the install directory someone edited in place (JAN-472) -----------------
# The case every assertion above is structurally blind to, and the one the
# stamp made WORSE rather than better. All of them are questions about commits;
# a file edited in the install directory belongs to no commit, so the most
# routine thing anybody does here — reinstall the commit that is already
# installed — took the `[ "$installed" = "$ISG_COMMIT" ] && return 0` short
# circuit and copied over the edit without a word. An UNSTAMPED payload at
# least got _isg_unstamped_report's content comparison; recording the stamp was
# what switched that off.
#
# Measured on JAN-462: 487 lines of uncommitted drift in the installed launcher,
# four edits of it made on 11 December between 14:03 and 14:33, surviving only
# because somebody noticed before the next install ran. The cases below that
# matter most are again the ones where this must stay OUT of the way: the `.bak-`
# copies this convention already produces by hand, the bytecode Python rewrites
# under the install directory, and every stamp written before the manifest
# existed.
echo "install_source_edited_files, and the guard's content question:"

EDITED="$(stamped_payload installed-edited "$WORK/on-ahead")"

out="$(run 'install_source_stamp_manifest "'"$EDITED"'" | wc -l')"
[ "$out" -gt 0 ] \
    && ok "the stamp records a SHA-256 per payload file, not just the commit" \
    || bad "the stamp records a SHA-256 per payload file, not just the commit" "manifest is empty"
grep -q '^files:$' "$EDITED/.installed-from" \
    && ok "the manifest sits under a header, so the stamp is still readable by eye" \
    || bad "the manifest sits under a header, so the stamp is still readable by eye" "no 'files:' line"
out="$(run 'install_source_stamp_field "'"$EDITED"'" commit')"
[ "$out" = "$C" ] \
    && ok "the header fields still read back with a manifest beneath them" \
    || bad "the header fields still read back with a manifest beneath them" "got '$out'"

out="$(run 'install_source_edited_files "'"$EDITED"'"')"
[ -z "$out" ] \
    && ok "an untouched payload reports nothing edited" \
    || bad "an untouched payload reports nothing edited" "got '$out'"

# The edit itself, in the install directory and in no commit.
printf 'a line Jan added in ~/.local/share and never committed\n' >> "$EDITED/file"
out="$(run 'install_source_edited_files "'"$EDITED"'"')"
[ "$out" = file ] \
    && ok "a file edited in the install directory is named" \
    || bad "a file edited in the install directory is named" "got '$out'"

# And through the guard, reinstalling the IDENTICAL commit — the short circuit
# that made this silent. `on-ahead` is the very commit $EDITED is stamped at, so
# every commit test in the guard says "routine upgrade".
guarded_against "$WORK/on-ahead" "$EDITED"
case "$GUARD_OUT" in
    *'has been EDITED since it was installed'*)
        ok "reinstalling the same commit over an edited payload is no longer silent" ;;
    *)  bad "reinstalling the same commit over an edited payload is no longer silent" "got '$GUARD_OUT'" ;;
esac
case "$GUARD_OUT" in
    *'      file'*) ok "the content report names the file that would be overwritten" ;;
    *) bad "the content report names the file that would be overwritten" "got '$GUARD_OUT'" ;;
esac
[ "$GUARD_RC" = 0 ] \
    && ok "an edited payload is reported and still installs — refusing it is JAN-472's open call" \
    || bad "an edited payload is reported and still installs" "rc=$GUARD_RC"

# The status, under the `set -e` every installer here runs with. `sha256sum
# --check` exits 1 when a checksum does not match, which is this function's
# ANSWER and not an error; letting that out killed install.sh at the assignment
# having printed not one character to stdout or stderr. Found by running the
# real installer, not by reading it.
out="$(bash -c 'set -euo pipefail; . "$1"; x="$(install_source_edited_files "$2")"; printf "survived:%s" "$x"' \
    _ "$GUARD" "$EDITED" 2>&1)"
[ "$out" = "survived:file" ] \
    && ok "a mismatch does not take the caller's set -e down with it" \
    || bad "a mismatch does not take the caller's set -e down with it" "got '$out'"

# The two kinds of change that must NOT be reported, because each of them is
# something a routine reinstall or a careful human does on purpose.
# Built from `side`, which is the one fixture branch carrying two tracked
# files, so that removing one leaves something behind to compare.
UNTOUCHED="$(stamped_payload installed-untouched "$WORK/on-side")"
cp "$UNTOUCHED/file" "$UNTOUCHED/file.bak-before-install-143301"
out="$(run 'install_source_edited_files "'"$UNTOUCHED"'"')"
[ -z "$out" ] \
    && ok "a hand-made .bak- copy appearing beside the payload is not a problem" \
    || bad "a hand-made .bak- copy appearing beside the payload is not a problem" "got '$out'"
rm -f "$UNTOUCHED/file.bak-before-install-143301"
[ -f "$UNTOUCHED/other" ] || bad "the deletion case has a file to delete" "no $UNTOUCHED/other"
rm -f "$UNTOUCHED/other"
out="$(run 'install_source_edited_files "'"$UNTOUCHED"'"')"
[ -z "$out" ] \
    && ok "a file that has gone is not reported as edited" \
    || bad "a file that has gone is not reported as edited" "got '$out'"

# Bytecode. Python rewrites a .pyc under the install directory the first time
# the app imports anything bundled beside it, so recording it would make the
# second run of every app report its own install as edited. --check already
# skips it for the same reason (JAN-246).
PYC="$(stamped_payload installed-pyc "$WORK/on-ahead")"
mkdir -p "$PYC/__pycache__"
printf 'bytecode\n' > "$PYC/__pycache__/thing.cpython-313.pyc"
run 'install_source_record "'"$WORK/on-ahead"'" "'"$PYC"'"' >/dev/null
grep -q 'pycache' "$PYC/.installed-from" \
    && bad "generated bytecode is left out of the manifest" "it is recorded" \
    || ok "generated bytecode is left out of the manifest"
printf 'rewritten by the interpreter\n' > "$PYC/__pycache__/thing.cpython-313.pyc"
out="$(run 'install_source_edited_files "'"$PYC"'"')"
[ -z "$out" ] \
    && ok "the interpreter rewriting its own bytecode is not an edit" \
    || bad "the interpreter rewriting its own bytecode is not an edit" "got '$out'"

# Every install that was on this machine the day the manifest was written. A
# stamp with a commit and no manifest must answer "nothing to say" rather than
# "everything is edited" — the difference between a guard and a guard switched
# off in a week.
OLDSTAMP="$WORK/installed-oldstamp"; mkdir -p "$OLDSTAMP"
printf 'three\n' > "$OLDSTAMP/file"
printf 'commit: %s\nbranch: ahead\nstate: clean\n' "$C" > "$OLDSTAMP/.installed-from"
out="$(run 'install_source_edited_files "'"$OLDSTAMP"'"')"
[ -z "$out" ] \
    && ok "a stamp from before the manifest reports nothing edited, rather than everything" \
    || bad "a stamp from before the manifest reports nothing edited, rather than everything" "got '$out'"
printf 'edited since\n' > "$OLDSTAMP/file"
guarded_against "$WORK/on-ahead" "$OLDSTAMP"
case "$GUARD_RC:$GUARD_OUT" in
    0:) ok "a pre-manifest stamp still installs silently, as it did before" ;;
    *)  bad "a pre-manifest stamp still installs silently, as it did before" "rc=$GUARD_RC, said '$GUARD_OUT'" ;;
esac

# The sentence that was pointing the wrong way. The unstamped report used to
# close with "This install records the stamp, so the next one is checked
# properly" — which was false for this fault and backwards: recording a stamp
# was what took the content comparison off the next run.
guarded_against "$WORK/on-sibling" "$UNSTAMPED"
case "$GUARD_OUT" in
    *'so the next one is checked properly'*)
        bad "the unstamped report no longer promises a check the stamp used to prevent" \
            "the old sentence is still there" ;;
    *'SHA-256 of every file'*)
        ok "the unstamped report no longer promises a check the stamp used to prevent" ;;
    *)  bad "the unstamped report no longer promises a check the stamp used to prevent" "got '$GUARD_OUT'" ;;
esac
echo

# --- run as a command, which is the `cmake --install` path -------------------
# pagedesigner has two ways into ~/.local and graphicartist has two; one of
# each is `cmake --install`, which reaches this file through `install(CODE)`
# and cannot source bash. So the argument handling in that dispatcher is a
# second implementation of the same contract, and it was untested until
# JAN-412 gave it an argument to forward.
echo "run as a command:"

out="$(bash "$GUARD" --guard "$WORK/on-sibling" "$INSTALLED_AHEAD" 2>&1)"; rc=$?
case "$rc:$out" in
    1:*'does not carry what is already installed'*)
        ok "--guard forwards the payload directory and refuses on it" ;;
    *)  bad "--guard forwards the payload directory and refuses on it" "rc=$rc, said '$out'" ;;
esac

# An empty payload argument, which is what the cmake path passes for a DESTDIR
# build: a staging directory is not what is installed on this machine. It must
# not be read as the current directory, and the `main` question must still be
# asked.
out="$(bash "$GUARD" --guard "$WORK/on-sibling" "" 2>&1)"; rc=$?
[ "$rc" = 0 ] && [ -z "$out" ] \
    && ok "an empty payload argument is dropped, not treated as a directory" \
    || bad "an empty payload argument is dropped, not treated as a directory" "rc=$rc, said '$out'"

out="$(bash "$GUARD" --guard "$WORK/on-behind" "" 2>&1)"; rc=$?
case "$rc:$out" in
    1:*'everything main carries'*)
        ok "with no payload to check, the command form still checks main" ;;
    *)  bad "with no payload to check, the command form still checks main" "rc=$rc, said '$out'" ;;
esac

out="$(bash "$GUARD" --guard 2>&1)"; rc=$?
[ "$rc" = 1 ] \
    && ok "--guard with no source directory is an error, not a silent pass" \
    || bad "--guard with no source directory is an error, not a silent pass" "rc=$rc, said '$out'"
echo

# --- the stamp ---------------------------------------------------------------
echo "install_source_record, and reading it back:"

PAY="$WORK/payload"; mkdir -p "$PAY"
run 'install_source_record "'"$WORK/on-ahead"'" "'"$PAY"'"' >/dev/null
if [ -f "$PAY/.installed-from" ]; then
    ok "the stamp is written beside the payload"
    out="$(sed -n 's/^commit: //p' "$PAY/.installed-from")"
    [ "$out" = "$C" ] \
        && ok "the stamp names the commit installed" \
        || bad "the stamp names the commit installed" "got '$out', wanted '$C'"
    out="$(sed -n 's/^branch: //p' "$PAY/.installed-from")"
    [ "$out" = ahead ] \
        && ok "the stamp names the branch installed" \
        || bad "the stamp names the branch installed" "got '$out'"
    out="$(sed -n 's/^guard: //p' "$PAY/.installed-from")"
    case "$out" in
        *'carries main'*) ok "the stamp records that the guard was satisfied" ;;
        *) bad "the stamp records that the guard was satisfied" "got '$out'" ;;
    esac
else
    bad "the stamp is written beside the payload" "no $PAY/.installed-from"
fi

# A forced install is the one an installed tree most needs to be able to own
# up to later: it is the install that may be missing somebody else's work.
FORCED="$WORK/forced"; mkdir -p "$FORCED"
run 'INSTALL_SOURCE_GUARD_FORCE=1 install_source_record "'"$WORK/on-side"'" "'"$FORCED"'"' >/dev/null
out="$(sed -n 's/^guard: //p' "$FORCED/.installed-from")"
case "$out" in
    *forced*) ok "a --force install is recorded as one" ;;
    *) bad "a --force install is recorded as one" "got '$out'" ;;
esac

# Nowhere to write it is not an error: the payload directory is missing when
# the install did not get as far as creating it.
out="$(run 'install_source_record "'"$WORK/on-main"'" "'"$WORK/not-there"'"; printf "rc=%s" "$?"')"
[ "$out" = "rc=0" ] && [ ! -e "$WORK/not-there" ] \
    && ok "a payload directory that does not exist is stamped nowhere, quietly" \
    || bad "a payload directory that does not exist is stamped nowhere, quietly" "got '$out'"

out="$(run 'install_source_stamp_field "'"$PAY"'" commit')"
[ "$out" = "$C" ] \
    && ok "install_source_stamp_field reads a field back" \
    || bad "install_source_stamp_field reads a field back" "got '$out'"
echo

# --- the report --------------------------------------------------------------
# What --check says about the commit a payload came from. The wording matters
# as much as the verdict: "behind" is a routine upgrade, "diverged" is the
# JAN-368 symptom, and they must not read the same.
echo "install_source_check:"

check() { # check <source worktree> <payload>
    run 'findings=(); install_source_check "'"$1"'" "'"$2"'" findings; printf "%s\n" "${findings[@]:-}"'
}

out="$(check "$WORK/on-ahead" "$PAY")"
[ -z "${out//[[:space:]]/}" ] \
    && ok "a payload installed from this very commit raises nothing" \
    || bad "a payload installed from this very commit raises nothing" "got '$out'"

out="$(check "$WORK/on-main" "$PAY")"
case "$out" in
    *AHEAD*) ok "a payload from a commit this checkout does not have says AHEAD" ;;
    *) bad "a payload from a commit this checkout does not have says AHEAD" "got '$out'" ;;
esac

BEHINDPAY="$WORK/payload-behind"; mkdir -p "$BEHINDPAY"
run 'install_source_record "'"$WORK/on-behind"'" "'"$BEHINDPAY"'"' >/dev/null
out="$(check "$WORK/on-main" "$BEHINDPAY")"
case "$out" in
    *'behind this checkout'*) ok "a payload from an older commit says how far behind" ;;
    *) bad "a payload from an older commit says how far behind" "got '$out'" ;;
esac

out="$(check "$WORK/on-side" "$BEHINDPAY")"
case "$out" in
    *'behind this checkout'*) ok "an ancestor of a diverged branch is still just behind it" ;;
    *) bad "an ancestor of a diverged branch is still just behind it" "got '$out'" ;;
esac

SIDEPAY="$WORK/payload-side"; mkdir -p "$SIDEPAY"
run 'INSTALL_SOURCE_GUARD_FORCE=1 install_source_record "'"$WORK/on-side"'" "'"$SIDEPAY"'"' >/dev/null
out="$(check "$WORK/on-ahead" "$SIDEPAY")"
case "$out" in
    *DIVERGED*) ok "a payload from another branch's line says DIVERGED" ;;
    *) bad "a payload from another branch's line says DIVERGED" "got '$out'" ;;
esac

# The same commit, installed out of a tree that had edits in it. The verdict is
# not "wrong", it is "the commit named does not settle it".
DIRTYPAY="$WORK/payload-dirty"; mkdir -p "$DIRTYPAY"
printf 'edited\n' > "$WORK/on-ahead/file"
run 'install_source_record "'"$WORK/on-ahead"'" "'"$DIRTYPAY"'"' >/dev/null
out="$(check "$WORK/on-ahead" "$DIRTYPAY")"
case "$out" in
    *'uncommitted changes'*) ok "a payload installed from an edited tree says so" ;;
    *) bad "a payload installed from an edited tree says so" "got '$out'" ;;
esac
g -C "$WORK/on-ahead" checkout -q -- file

# A commit this repository has never heard of: a branch rewritten or deleted
# since the install, or a payload from a different clone. Both ancestry tests
# fail, so without this it reads as a divergence of "?" commits either way.
GONEPAY="$WORK/payload-gone"; mkdir -p "$GONEPAY"
run 'install_source_record "'"$WORK/on-main"'" "'"$GONEPAY"'"' >/dev/null
sed -i 's/^commit: .*/commit: 0123456789012345678901234567890123456789/' "$GONEPAY/.installed-from"
out="$(check "$WORK/on-main" "$GONEPAY")"
case "$out" in
    *'not a commit in this repository'*)
        ok "a payload from a commit this repository does not have says exactly that" ;;
    *)  bad "a payload from a commit this repository does not have says exactly that" "got '$out'" ;;
esac

# An install made before any of this existed. Reported as a note and NOT as a
# problem: every install already on this machine is one, and a --check that
# cries wolf gets ignored along with its real findings.
BARE="$WORK/payload-unstamped"; mkdir -p "$BARE"
out="$(check "$WORK/on-main" "$BARE")"
[ -z "${out//[[:space:]]/}" ] \
    && ok "a payload with no stamp is not a problem" \
    || bad "a payload with no stamp is not a problem" "got '$out'"
out="$(run 'install_source_check_note "'"$BARE"'"')"
case "$out" in
    *'not recorded'*) ok "a payload with no stamp gets a note saying why" ;;
    *) bad "a payload with no stamp gets a note saying why" "got '$out'" ;;
esac
out="$(run 'install_source_check_note "'"$PAY"'"')"
[ -z "$out" ] \
    && ok "a stamped payload gets no note" \
    || bad "a stamped payload gets no note" "got '$out'"
echo

# --- the trap this repository hangs the stamp on -----------------------------
# install-common.sh writes the stamp from an EXIT trap, so that the eighth
# application added here is stamped without a line in its installer. The
# contract that makes that safe is the exit status: an install that died
# halfway must not leave a stamp claiming a commit whose files are not all
# there.
echo "install-common.sh's EXIT trap:"

trapcase() { # trapcase <status> <payload>
    ( set +e
      # shellcheck disable=SC1090
      . "$REPO/tools/install-common.sh"
      JACA_SELF="$WORK/on-main"
      APPDIR="$2"
      jaca_trap_record_source "$1"
    ) >/dev/null 2>&1
}

TRAPOK="$WORK/trap-ok"; mkdir -p "$TRAPOK"
trapcase 0 "$TRAPOK"
[ -f "$TRAPOK/.installed-from" ] \
    && ok "an install that exited 0 is stamped" \
    || bad "an install that exited 0 is stamped" "no stamp in $TRAPOK"

TRAPBAD="$WORK/trap-bad"; mkdir -p "$TRAPBAD"
trapcase 1 "$TRAPBAD"
[ ! -e "$TRAPBAD/.installed-from" ] \
    && ok "an install that died halfway is stamped with nothing" \
    || bad "an install that died halfway is stamped with nothing" "stamped anyway"
echo

# --- what --check does with an edited install (JAN-472's sharper half) --------
# The detection was never the gap. `--check` correctly reported the installed
# launcher was "not the version in this checkout" and then printed, as the fix,
# `bash .../install.sh` — the one command that discards 487 lines of
# uncommitted work irrecoverably. These two assert the substitution: an edited
# file is described as edited rather than as stale, and the footer stops
# recommending the installer.
echo "install-common.sh's --check, on an install edited in place:"

common() { # common <shell to evaluate, with JACA_* set>
    ( set +e
      # shellcheck disable=SC1090
      . "$REPO/tools/install-common.sh"
      JACA_SELF="$WORK/on-main"
      JACA_ID=app
      JACA_LABEL="a test app"
      APPDIR="$WORK/check-payload"
      eval "$*"
    ) 2>&1
}

out="$(common 'JACA_EDITED=(launcher.py); jaca_payload_edited app/launcher.py && echo yes || echo no')"
[ "$out" = yes ] \
    && ok "a payload file on the edited list is recognised through its data-root path" \
    || bad "a payload file on the edited list is recognised through its data-root path" "got '$out'"

out="$(common 'JACA_EDITED=(launcher.py); jaca_payload_edited applications/app.desktop && echo yes || echo no')"
[ "$out" = no ] \
    && ok "a file outside the payload directory is never called edited" \
    || bad "a file outside the payload directory is never called edited" "got '$out'"

out="$(common 'JACA_EDITED=(); jaca_payload_edited app/launcher.py && echo yes || echo no')"
[ "$out" = no ] \
    && ok "with nothing edited, no file is called edited — and set -u does not bite" \
    || bad "with nothing edited, no file is called edited — and set -u does not bite" "got '$out'"

# The footer. The reference tree is the thing a real --check diffs against, so
# one is built here by hand: the installed copy has a line the checkout's does
# not, which is exactly the shape of every instance of this fault.
mkdir -p "$WORK/check-payload" "$WORK/check-ref/app"
printf 'one\ntwo\n'            > "$WORK/check-ref/app/launcher.py"
printf 'one\ntwo\nJan added\n' > "$WORK/check-payload/launcher.py"
out="$(common 'JACA_EDITED=(launcher.py); jaca_report_edited "'"$WORK/check-ref"'"')"
case "$out" in
    *'DO NOT start with install.sh'*)
        ok "the footer stops recommending the command that would destroy the edits" ;;
    *)  bad "the footer stops recommending the command that would destroy the edits" "got '$out'" ;;
esac
case "$out" in
    *'launcher.py   +1 -0 lines'*)
        ok "the footer says what the edits actually are, not just that they exist" ;;
    *)  bad "the footer says what the edits actually are, not just that they exist" "got '$out'" ;;
esac
echo

# --- the scope: what "is the tree clean?" is asked about ---------------------
# The guard asks `git status` about INSTALL_SOURCE_SCOPE when it is set and
# about the whole repository when it is not, and the answer becomes `state:` in
# the stamp, which `--check` reports. With seven applications in one repository
# the unscoped question is the wrong one: measured on JAN-488, `draw`, `paint`
# and `pagecreator` were installed from `main` at f4003c5 with every installed
# file byte-identical to f4003c5, and all three stamps said `uncommitted
# changes` because apps/collectionofapps/collectionofapps.py had live work in
# it — which none of the three copies.
#
# The mechanism landed in this repository with JAN-502 and was wired to nothing
# for nine days (JAN-913), because this suite had no case that asked. So these
# assert the three things that can rot independently: that the scope narrows
# which paths are looked at, that it does not narrow which KINDS of change
# count, and that install-common.sh still sets it from the manifest.
echo "INSTALL_SOURCE_SCOPE:"

# A fixture shaped like this repository rather than like a single application:
# two applications, a manifest for one of them, and a file belonging to neither.
SCOPEFIX="$WORK/scope"
mkdir -p "$SCOPEFIX/apps/one/packaging" "$SCOPEFIX/apps/two"
g init -q -b main "$SCOPEFIX"
printf 'one\n'  > "$SCOPEFIX/apps/one/one.py"
printf 'two\n'  > "$SCOPEFIX/apps/two/two.py"
printf 'read\n' > "$SCOPEFIX/README.md"
cat > "$SCOPEFIX/apps/one/packaging/installed-paths" <<'LIST'
# A comment, and a blank line, both of which the reader drops.

apps/one/one.py
LIST
g -C "$SCOPEFIX" add -A
g -C "$SCOPEFIX" commit -qm 'two applications, one of them with a manifest'

# The scope is handed over as an environment variable, so a prefix assignment
# on `run` is how a case sets it — and it carries the embedded newlines of a
# multi-path scope, which an `eval`-ed assignment inside the string would not.
scope_state() { # scope_state <scope> -> clean | 1
    INSTALL_SOURCE_SCOPE="$1" \
        run 'install_source_describe "'"$SCOPEFIX"'" && printf "%s" "${ISG_DIRTY:-clean}"'
}
ONE="apps/one/one.py"

[ "$(scope_state "$ONE")" = clean ] \
    && ok "a clean tree is clean inside the scope" \
    || bad "a clean tree is clean inside the scope" "got '$(scope_state "$ONE")'"

# Outside the scope: the whole point, and the acceptance criterion on JAN-913.
printf 'edited\n' > "$SCOPEFIX/apps/two/two.py"
[ "$(scope_state "$ONE")" = clean ] \
    && ok "another application's tracked file edited is not this one's dirt" \
    || bad "another application's tracked file edited is not this one's dirt" \
           "got '$(scope_state "$ONE")'"
# And unscoped it is dirt — so the case above is the scope working, not the
# fixture failing to notice an edit at all.
[ "$(scope_state "")" = 1 ] \
    && ok "the same edit unscoped does make the tree dirty" \
    || bad "the same edit unscoped does make the tree dirty" "got '$(scope_state "")'"
g -C "$SCOPEFIX" checkout -q apps/two/two.py

printf 'stray\n' > "$SCOPEFIX/apps/two/untracked"
[ "$(scope_state "$ONE")" = clean ] \
    && ok "an untracked file under another application is not this one's dirt" \
    || bad "an untracked file under another application is not this one's dirt" \
           "got '$(scope_state "$ONE")'"
rm -f "$SCOPEFIX/apps/two/untracked"

printf 'stray\n' > "$SCOPEFIX/README.md.orig"
[ "$(scope_state "$ONE")" = clean ] \
    && ok "an untracked file at the repository root is not this one's dirt" \
    || bad "an untracked file at the repository root is not this one's dirt" \
           "got '$(scope_state "$ONE")'"
rm -f "$SCOPEFIX/README.md.orig"

# Inside the scope the scope must change nothing: a narrower question, not a
# weaker one. Both kinds of change, because `--porcelain=v2` reports them
# through different records and a pathspec could plausibly reach one and not
# the other.
printf 'edited\n' > "$SCOPEFIX/apps/one/one.py"
[ "$(scope_state "$ONE")" = 1 ] \
    && ok "a tracked file edited inside the scope still counts" \
    || bad "a tracked file edited inside the scope still counts" "got '$(scope_state "$ONE")'"
g -C "$SCOPEFIX" checkout -q apps/one/one.py

printf 'stray\n' > "$SCOPEFIX/apps/one/untracked"
[ "$(scope_state "apps/one")" = 1 ] \
    && ok "an untracked file inside the scope still counts" \
    || bad "an untracked file inside the scope still counts" "got '$(scope_state "apps/one")'"
rm -f "$SCOPEFIX/apps/one/untracked"

# --- the wiring --------------------------------------------------------------
# The mechanism being present and nothing setting it is the state JAN-913 found,
# and it is invisible from the cases above: they set the variable themselves.
scope_wiring() { # scope_wiring <installer dir> <shell to evaluate>
    local self="$1"; shift
    ( set +e
      # shellcheck disable=SC1090
      . "$REPO/tools/install-common.sh"
      JACA_SELF="$self"
      JACA_ID=one
      JACA_LABEL="a test app"
      eval "$*"
    ) 2>&1
}

out="$(scope_wiring "$SCOPEFIX/apps/one" 'jaca_install_source_scope; printf "%s" "$INSTALL_SOURCE_SCOPE"')"
[ "$out" = "apps/one/one.py" ] \
    && ok "install-common.sh sets the scope from the application's manifest" \
    || bad "install-common.sh sets the scope from the application's manifest" \
           "got '$out', wanted 'apps/one/one.py'"

# A stripped application directory copied out on its own carries no manifest,
# and must fall back to the behaviour this file shipped with rather than to a
# scope of one empty line — which git reads as "the whole tree" anyway, but by
# accident rather than on purpose.
out="$(scope_wiring "$SCOPEFIX/apps/two" 'jaca_install_source_scope; printf "[%s]" "$INSTALL_SOURCE_SCOPE"')"
[ "$out" = "[]" ] \
    && ok "an application with no manifest leaves the scope empty" \
    || bad "an application with no manifest leaves the scope empty" "got '$out', wanted '[]'"

# The call site, which is the line an edit would drop. Textual because the
# alternative is running a whole install, and what rots here is the call going
# missing rather than the function being wrong.
if sed -n '/^jaca_init()/,/^}/p' "$REPO/tools/install-common.sh" \
     | grep -q 'jaca_install_source_scope'; then
    ok "jaca_init still calls jaca_install_source_scope"
else
    bad "jaca_init still calls jaca_install_source_scope" \
        "the guard would be back to asking about all seven applications"
fi

# --- the real manifests -------------------------------------------------------
# Omitting a path that IS installed costs a false `clean`, which is the
# direction that lies, and a rename is how it happens. Every line is checked to
# still name something, and no manifest may name another application.
scope_apps=0
for d in "$REPO"/apps/*/; do
    app="$(basename -- "$d")"
    list="$d/packaging/installed-paths"
    [ -r "$list" ] || { bad "apps/$app has an installed-paths manifest" "no $list"; continue; }
    scope_apps=$((scope_apps + 1))
    missing=""
    foreign=""
    while IFS= read -r p; do
        [ -n "$p" ] || continue
        [ -e "$REPO/$p" ] || missing="$missing $p"
        case "$p" in
            apps/"$app"/*|apps/"$app") ;;
            apps/*) foreign="$foreign $p" ;;
        esac
    done < <(sed -e '/^[[:space:]]*#/d' -e '/^[[:space:]]*$/d' "$list")
    [ -z "$missing" ] \
        && ok "apps/$app: every path in the manifest exists" \
        || bad "apps/$app: every path in the manifest exists" "missing:$missing"
    [ -z "$foreign" ] \
        && ok "apps/$app: the manifest names no other application" \
        || bad "apps/$app: the manifest names no other application" "foreign:$foreign"
done
# Counted against the installers rather than against a number: this said
# "all seven" and went red the day socialscheduler made eight, which nothing
# saw because nothing ran this file (JAN-912).
n_installers="$(find "$REPO/apps" -mindepth 2 -maxdepth 2 -name install.sh | wc -l)"
[ "$scope_apps" -gt 0 ] && [ "$scope_apps" = "$n_installers" ] \
    && ok "every application with an install.sh carries a manifest" \
    || bad "every application with an install.sh carries a manifest" \
           "found $scope_apps manifest(s) for $n_installers installer(s)"
echo

# --- the three copies --------------------------------------------------------
# One file, three repositories, because all three install into the same two
# directories. Byte for byte, or the next person to fix a case in one of them
# fixes it in one of them.
#
# Read out of each sibling's `main` and `origin/main`, not out of whatever file
# happens to be in its working tree: those two are the refs an install happens
# from, and in this fleet a working tree is on a feature branch most of the
# time. JAN-368 was reopened for precisely the state that distinction catches —
# the guard sitting on an unlanded branch in two of the three repositories,
# beside a `main` that installed happily without it. This section used to read
# the working-tree file, not find one, and report the sibling *absent*: a skip,
# which is indistinguishable from a pass. So an unreadable sibling is a failure
# here, with `ISG_SIBLINGS=none` as the one way to say deliberately that this
# machine has only one of the three.
#
# And the file being present was never the deliverable; the install refusing
# is. So each ref is asked two things: it carries this file, and the install
# paths it carries call it.
echo "the sibling repositories' copies:"

# Beside the MAIN checkout, not beside this one. This suite is normally run
# from a worktree under an agent's workspace, and that directory's neighbours
# are a dozen other worktrees of the same repository rather than the three code
# bases. `--git-common-dir` resolves to the main checkout's `.git` from any
# worktree and to this one's from the main checkout, so one expression is right
# from both. Getting this wrong is not cosmetic now that an unreadable sibling
# is a failure: the default would fail every run from a worktree, and a suite
# that cries wolf is turned off.
isg_fleet_dir() {
    local common
    common="$(git -C "$REPO" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" \
        && [ -n "$common" ] \
        && { dirname -- "$(dirname -- "$common")"; return 0; }
    dirname -- "$REPO"
}

# Beside the fleet directory, and under `src/` beside it. Two roots and not one,
# because on this machine the three code bases are NOT siblings: the collection
# is `/home/jan/just-a-collection-of-apps` and the other two are
# `/home/jan/src/graphicartist` and `/home/jan/src/pagedesigner`. With only the
# first root the default resolved to `/home/jan/pagedesigner`, which is nothing,
# so every default run of this suite reported both siblings unreadable — two
# failures with no drift behind them, on the one check that keeps the three
# copies equal. That is the "cries wolf" failure the comment above warns about,
# arriving by the route it did not expect, and it is why `ISG_SIBLINGS` had to
# be set by hand to get a verdict at all — which nothing in either repository
# does (measured 2026-12-22, JAN-407).
#
# First root that is a git repository wins, and a name found in none of them is
# still reported against the first — the unreadable-sibling failure is the point
# of this section and must not become a skip just because there are two places
# to look now.
isg_sibling_path() { # isg_sibling_path <fleet dir> <repository name>
    local fleet="$1" name="$2" root
    for root in "$fleet" "$fleet/src"; do
        if git -C "$root/$name" rev-parse --git-dir >/dev/null 2>&1; then
            printf '%s\n' "$root/$name"
            return 0
        fi
    done
    printf '%s\n' "$fleet/$name"
}

# The resolver's own cases, against two directories made here rather than
# against this machine's layout — which is the thing most likely to change
# underneath them.
FLEET="$WORK/fleet"
mkdir -p "$FLEET/src/pagedesigner" "$FLEET/graphicartist"
git -C "$FLEET/src/pagedesigner" init -q 2>/dev/null
git -C "$FLEET/graphicartist" init -q 2>/dev/null

out="$(isg_sibling_path "$FLEET" pagedesigner)"
[ "$out" = "$FLEET/src/pagedesigner" ] \
    && ok "a sibling under src/ is found there" \
    || bad "a sibling under src/ is found there" "got '$out'"

out="$(isg_sibling_path "$FLEET" graphicartist)"
[ "$out" = "$FLEET/graphicartist" ] \
    && ok "a sibling beside the fleet directory is still found there first" \
    || bad "a sibling beside the fleet directory is still found there first" "got '$out'"

out="$(isg_sibling_path "$FLEET" movieeditor)"
[ "$out" = "$FLEET/movieeditor" ] \
    && ok "a sibling in neither root is reported against the fleet directory, not skipped" \
    || bad "a sibling in neither root is reported against the fleet directory, not skipped" "got '$out'"

siblings=()
case "${ISG_SIBLINGS:-}" in
    none) ;;
    "")   fleet="$(isg_fleet_dir)"
          for name in graphicartist pagedesigner; do
              siblings+=("$(isg_sibling_path "$fleet" "$name")")
          done ;;
    *)    IFS=: read -r -a siblings <<<"$ISG_SIBLINGS" ;;
esac

# Every one of these that a ref carries is a way into `~/.local`, and must call
# the guard. pagedesigner has two (`install.sh` and the `cmake --install` path);
# the seven Python applications share one.
entry_points=(install.sh app/CMakeLists.txt tools/install-common.sh)

# Label a sibling by the repository it IS, not by the directory it happens to
# sit in. Managed Paperclip checkouts are all directories called `_default`, so
# pointing ISG_SIBLINGS at real managed checkouts produced lines that every one
# of them read `_default <ref> ...`, and which repository a failure belonged to
# had to be re-derived by hand. The remote URL is the name on the other side of
# that; the directory name is the fallback for a checkout that has no remote,
# which is every fixture in this file and Jan's own three siblings are not.
isg_sibling_name() { # isg_sibling_name <dir>
    local url base
    url="$(git -C "$1" remote get-url origin 2>/dev/null)" || url=""
    if [ -n "$url" ]; then
        base="${url%/}"          # a trailing slash on the URL
        base="${base%.git}"      # the suffix both URL forms may carry
        base="${base##*[:/]}"    # path or scp-style host separator, whichever is last
        [ -n "$base" ] && { printf '%s' "$base"; return 0; }
    fi
    basename -- "$1"
}

for sib in "${siblings[@]}"; do
    name="$(isg_sibling_name "$sib")"
    if ! git -C "$sib" rev-parse --git-dir >/dev/null 2>&1; then
        bad "$name is a checkout this suite can read" \
            "no git repository at $sib — point ISG_SIBLINGS at it, or set ISG_SIBLINGS=none"
        continue
    fi

    refs=()
    for ref in main origin/main; do
        git -C "$sib" rev-parse --verify -q "$ref" >/dev/null && refs+=("$ref")
    done
    if [ "${#refs[@]}" -eq 0 ]; then
        bad "$name has a main to check against" \
            "neither main nor origin/main exists in $sib"
        continue
    fi

    for ref in "${refs[@]}"; do
        copy="$WORK/sibling-$name-${ref//\//-}.sh"
        if ! git -C "$sib" show "$ref:tools/install-source-guard.sh" >"$copy" 2>/dev/null; then
            bad "$name $ref carries this file, byte for byte" \
                "tools/install-source-guard.sh is not on $ref: it is on a branch nobody installs from"
            bad "$name $ref's install paths call the guard" \
                "there is no guard on $ref to call"
            continue
        fi
        if cmp -s "$GUARD" "$copy"; then
            ok "$name $ref carries this file, byte for byte"
        else
            bad "$name $ref carries this file, byte for byte" \
                "$(diff "$GUARD" "$copy" | head -5)"
        fi

        found=0
        missing=()
        for ep in "${entry_points[@]}"; do
            git -C "$sib" cat-file -e "$ref:$ep" 2>/dev/null || continue
            found=$((found + 1))
            git -C "$sib" show "$ref:$ep" \
                | grep -q 'install_source_guard\|--guard' \
                || missing+=("$ep")
        done
        if [ "$found" -eq 0 ]; then
            bad "$name $ref's install paths call the guard" \
                "$ref carries none of: ${entry_points[*]}"
        elif [ "${#missing[@]}" -eq 0 ]; then
            ok "$name $ref's $found install path(s) call the guard"
        else
            bad "$name $ref's install paths call the guard" \
                "on $ref, ${missing[*]} install(s) without calling it"
        fi
    done
done
echo

printf '%s passed, %s failed' "$PASS" "$FAIL"
[ "$SKIP" -gt 0 ] && printf ', %s skipped' "$SKIP"
printf '\n'
[ "$FAIL" -eq 0 ]
