# shellcheck shell=bash
# fixture-git.sh — a `git` that can make a commit, for test suites that build
# their fixtures out of commits.
#
# Source it, then use "$FIXTURE_GIT" (or the `fgit` helper) wherever a suite
# needs to construct a repository:
#
#     . "$(dirname "$0")/fixture-git.sh"
#     fixture_git_require            # abort with one clear message if impossible
#     fgit init -q "$WORK/fixture"
#     fgit -C "$WORK/fixture" commit -q --allow-empty -m first
#
# Why this file exists
# --------------------
# A Paperclip agent run puts a wrapper ahead of the real git on PATH
# ($PAPERCLIP_GITHUB_LAUNCHER_DIR/git). When no managed GitHub identity is
# available — JAN-589, and still true on 14 December — that wrapper
#
#   1. deletes every inherited GIT_AUTHOR_*/GIT_COMMITTER_*/GIT_CONFIG_* var,
#   2. sets the four ident variables to the empty string, and
#   3. points GIT_CONFIG_GLOBAL and GIT_CONFIG_SYSTEM at /dev/null.
#
# An empty GIT_AUTHOR_NAME in the environment outranks `git -c user.name=` on
# the command line, and (1) means exporting the ident yourself does not survive
# either. So inside an agent run *all three* of the usual routes die with
#
#     fatal: empty ident name (for <>) not allowed
#
# This is JAN-591, and it is not a credentials problem: nothing about a local
# commit needs GitHub. Two suites in this repository were already hurt by it,
# in the two different ways it shows up:
#
#   - tools/test-repo-audit.sh probed for it and exited 2, so the only check of
#     the one-repo-with-a-remote rule could not be run by an agent at all.
#   - tools/test-install-guard.sh exported the ident and believed that was
#     enough. It is not — the wrapper deletes it — so the fixture was never
#     built and the suite reported 48 failures that were all the same one.
#
# The fix is to stop asking the wrapper. A test fixture is a throwaway repo in
# $TMPDIR with no remote; it wants a git binary, not a GitHub identity.
#
# Scope, deliberately: this resolves a git for *building fixtures*. It is not a
# way to push, and it must not become one — credentials gate pushing, and
# bypassing the wrapper to push would fake an authenticated state. Use
# paperclip-github-credentialed.sh for anything that talks to a remote.

# The real git: the first `git` on PATH that is not the launcher wrapper.
# Resolved by realpath rather than by name, because the wrapper directory is a
# fresh mkdtemp every run and its basename is still `git`.
fixture_git_resolve() {
    local launcher='' candidate
    if [ -n "${PAPERCLIP_GITHUB_LAUNCHER_DIR:-}" ] && [ -d "$PAPERCLIP_GITHUB_LAUNCHER_DIR" ]; then
        launcher=$(cd "$PAPERCLIP_GITHUB_LAUNCHER_DIR" && pwd -P)
    fi
    local IFS=:
    for candidate in $PATH; do
        [ -n "$candidate" ] || candidate=.
        [ -d "$candidate" ] || continue
        [ -x "$candidate/git" ] || continue
        [ -n "$launcher" ] && [ "$(cd "$candidate" && pwd -P)" = "$launcher" ] && continue
        printf '%s\n' "$candidate/git"
        return 0
    done
    # PATH can be only the launcher under a stripped environment.
    [ -x /usr/bin/git ] && { printf '/usr/bin/git\n'; return 0; }
    return 1
}

FIXTURE_GIT=$(fixture_git_resolve || true)

# The ident goes in the environment on every call. The resolved binary reads no
# global or system config here (the wrapper's /dev/null settings are inherited,
# and a suite must not care what the person running it has configured anyway),
# so there is nothing else for it to fall back to.
fgit() {
    GIT_AUTHOR_NAME="${FIXTURE_GIT_NAME:-fixture}" \
    GIT_AUTHOR_EMAIL="${FIXTURE_GIT_EMAIL:-fixture@example.invalid}" \
    GIT_COMMITTER_NAME="${FIXTURE_GIT_NAME:-fixture}" \
    GIT_COMMITTER_EMAIL="${FIXTURE_GIT_EMAIL:-fixture@example.invalid}" \
    GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null \
        "$FIXTURE_GIT" -c commit.gpgsign=false "$@"
}

# The launcher writes a diagnostic to stderr on *every* git invocation while the
# outage lasts ("Paperclip: GitHub access unavailable: ... Continuing without
# GitHub credentials."). Anything under test that shells out to git therefore
# cannot be silent, and a suite asserting "this said nothing" fails on noise
# that is not its subject's. Pipe captured output through this before asserting.
# It drops only the launcher's own `Paperclip: ` lines — see the wrapper, which
# prefixes every message it writes with exactly that.
without_launcher_noise() {
    grep -v '^Paperclip: ' || true
}

# Prove it before a suite builds anything on it, so a git that still cannot
# commit reads as one message instead of as every case failing.
fixture_git_require() {
    local probe status
    if [ -z "$FIXTURE_GIT" ]; then
        printf 'fixture-git: no git binary found on PATH.\n' >&2
        return 2
    fi
    probe=$(mktemp -d "${TMPDIR:-/tmp}/fixture-git-probe.XXXXXX") || return 2
    fgit init -q "$probe" >/dev/null 2>&1
    fgit -C "$probe" commit -q --allow-empty -m probe >/dev/null 2>&1
    status=$?
    rm -rf "$probe"
    if [ "$status" -ne 0 ]; then
        printf 'fixture-git: %s cannot make a commit here.\n' "$FIXTURE_GIT" >&2
        printf 'fixture-git: see JAN-591; tools/fixture-git.sh explains the usual cause.\n' >&2
        return 2
    fi
    return 0
}
