#!/usr/bin/env bash
# install-hooks.sh — point this clone's git hooks at tools/hooks/.
#
#   tools/install-hooks.sh            # install
#   tools/install-hooks.sh --check    # say how it stands, change nothing
#   tools/install-hooks.sh --uninstall
#
# One line does the work -- `git config core.hooksPath tools/hooks` -- and the
# rest of this file is the three things that line cannot say for itself.
#
# **It is per clone and it is not committed.** core.hooksPath lives in
# .git/config, so a fresh clone of this repository has no gate until somebody
# runs this. That is git's design and there is no committing round it; the
# GitHub Actions workflow (.github/workflows/guards.yml) is what covers the
# clone that never ran this.
#
# **One run covers every worktree.** .git/config is shared by a repository's
# worktrees, and this fleet keeps a lot of them -- seventeen of this repository
# were live on 19 December 2026. So this is run once per clone and not once per
# branch, and `git worktree add` tomorrow is gated the moment it exists. That
# is measured here, not assumed: the --check below reads the value back through
# the worktree it is run from.
#
# **A relative path is deliberate.** core.hooksPath may be relative, and git
# resolves it against the top of the working tree -- so `tools/hooks` is
# correct from every worktree of this clone, where an absolute path would send
# all seventeen of them to one worktree's copy of the hook, including worktrees
# on commits where that copy says something else.
set -uo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
ROOT="$(git rev-parse --show-toplevel)" || exit 1
COMMON="$(git rev-parse --git-common-dir)"
WANT="tools/hooks"
MODE="install"

case "${1-}" in
    --check)     MODE="check" ;;
    --uninstall) MODE="uninstall" ;;
    -h|--help)   sed -n '2,33p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    "")          ;;
    *)           printf 'install-hooks: unknown argument %s\n' "$1" >&2; exit 2 ;;
esac

HAVE="$(git config --get core.hooksPath || true)"

report() {
    printf 'core.hooksPath = %s\n' "${HAVE:-(unset)}"
    printf 'written in     = %s/config\n' "$COMMON"
    printf 'worktree       = %s\n' "$ROOT"
    if [ -x "$ROOT/$WANT/pre-push" ]; then
        printf 'pre-push       = %s (executable)\n' "$WANT/pre-push"
    elif [ -f "$ROOT/$WANT/pre-push" ]; then
        printf 'pre-push       = %s -- NOT executable, so git will skip it\n' "$WANT/pre-push"
    else
        printf 'pre-push       = missing from this worktree\n'
    fi
    # The other worktrees of this clone are covered by the same config, so say
    # how many there are rather than leaving "one run covers them all" as a
    # claim in a comment.
    printf 'also covers    = %s other worktree(s) of this clone\n' \
           "$(( $(git worktree list | wc -l) - 1 ))"
}

case "$MODE" in
check)
    report
    [ "$HAVE" = "$WANT" ] || { printf '\nNot installed. Run tools/install-hooks.sh\n'; exit 1; }
    [ -x "$ROOT/$WANT/pre-push" ] || exit 1
    printf '\nInstalled: a push from any worktree of this clone runs tools/check-all.py --push\n'
    ;;
uninstall)
    git config --unset core.hooksPath || true
    printf 'core.hooksPath unset. Pushes from this clone no longer run the guards.\n'
    printf 'The GitHub Actions workflow still does, on every pull request.\n'
    ;;
install)
    if [ -n "$HAVE" ] && [ "$HAVE" != "$WANT" ]; then
        # Somebody has pointed this clone somewhere else on purpose. Overwriting
        # that silently is how a tool loses an argument it was never shown.
        printf 'install-hooks: core.hooksPath is already %s, not %s.\n' "$HAVE" "$WANT" >&2
        printf '  Refusing to overwrite it. Unset it first, or add this hook there.\n' >&2
        exit 1
    fi
    chmod +x "$ROOT/$WANT"/* 2>/dev/null || true
    git config core.hooksPath "$WANT"
    HAVE="$(git config --get core.hooksPath || true)"
    report
    printf '\nInstalled. `git push` now runs tools/check-all.py --push first\n'
    printf '(about 96s; --no-verify skips it).\n'
    ;;
esac
