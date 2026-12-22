# shellcheck shell=bash
# installed-payload.sh — which of these changed paths reach an installed build?
#
# Sourced by `installed-vs-landed.sh`, which asks it about the gap between what
# is installed and what landed, and by `land.sh`, which asks it about the gap a
# merge just created. One function and not two, for the reason written at the
# top of every `installed-paths` manifest in this suite: two lists that have to
# agree and are edited separately eventually do not. The same is true of two
# readers of one list, and the first time they disagreed here the disagreement
# would be a build that was skipped and a card that was closed.
#
# The manifests themselves are the authority on what is installed —
# `app/packaging/installed-paths` in graphicartist, `packaging/installed-paths`
# in pagedesigner, and one per application under `apps/<id>/packaging` here,
# which is what makes the question per application in a repository that holds
# seven of them (JAN-913). This file only knows how to read them.

#: Echo the path of an application's manifest within a commit, or nothing.
#: `<app>` may be empty when the caller does not know which application it is
#: asking about, which is the ordinary case in a one-application repository.
installed_payload_manifest() { # installed_payload_manifest <repo> <commit> [app]
    local repo="$1" at="$2" app="${3-}" candidate
    for candidate in ${app:+"apps/$app/packaging/installed-paths"} \
                     "app/packaging/installed-paths" \
                     "packaging/installed-paths"; do
        if git -C "$repo" cat-file -e "$at:$candidate" 2>/dev/null; then
            printf '%s\n' "$candidate"
            return 0
        fi
    done
    return 1
}

#: Echo the paths changed between two commits that reach <app>'s installed
#: build, or nothing. Empty output means the commits in between changed nothing
#: that is installed.
#:
#: The manifest is read out of the LATER commit with `git show`, never off
#: disk: the repository asked is routinely a shared clone with another run's
#: edits in it, and a verdict that moved with somebody else's uncommitted work
#: would be the worst kind of wrong here.
installed_payload_changes() { # installed_payload_changes <repo> <from> <to> [app]
    local repo="$1" from="$2" to="$3" app="${4-}" manifest entry changed
    changed="$(git -C "$repo" diff --name-only "$from" "$to" 2>/dev/null)"
    [ -n "$changed" ] || return 0

    # No manifest in this repository or at this commit: the honest answer is
    # "any of this might be installed" rather than "none of it is". Erring
    # towards an unnecessary install, which costs four minutes of the build
    # lock; the other way costs another of the eleven cards this exists for.
    if ! manifest="$(installed_payload_manifest "$repo" "$to" "$app")"; then
        printf '%s\n' "$changed"
        return 0
    fi

    # Whole path components only. `app/src` must match `app/src/Dock.cpp` and
    # must NOT match `app/srcgen/x`; a substring test does the second and an
    # equality test does neither, and both fail silently in the direction that
    # calls a payload change harmless.
    while IFS= read -r entry; do
        case "$entry" in ''|'#'*) continue ;; esac
        printf '%s\n' "$changed" | grep -E "^${entry}(/|$)" || true
    done < <(git -C "$repo" show "$to:$manifest" 2>/dev/null |
             sed -e 's/[[:space:]]*$//' -e '/^[[:space:]]*#/d' -e '/^[[:space:]]*$/d')
}
