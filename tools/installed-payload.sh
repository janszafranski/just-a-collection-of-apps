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
#: build, or nothing. Empty output AND a zero return mean the commits in
#: between changed nothing that is installed.
#:
#: Returns 2 when one of the two commits is not in <repo>, which the caller
#: must treat as "no answer" and not as "nothing changed" — see below.
#:
#: The manifest is read out of the LATER commit with `git show`, never off
#: disk: the repository asked is routinely a shared clone with another run's
#: edits in it, and a verdict that moved with somebody else's uncommitted work
#: would be the worst kind of wrong here.
installed_payload_changes() { # installed_payload_changes <repo> <from> <to> [app]
    local repo="$1" from="$2" to="$3" app="${4-}" manifest entry changed rev

    # A commit this clone does not have is not a measurement. `git diff` fails
    # on a missing object, the `2>/dev/null` this line used to carry swallowed
    # the message, and the empty output then read as "nothing installed
    # changed" — the reassuring answer, in the same direction as the eleven
    # cards this suite exists for. JAN-944 is that, measured: `land.sh
    # --dry-run 75` in graphicartist said "nothing it changes reaches an
    # installed build" about two files under `app/src`, because the PR's branch
    # had not been fetched and `headRefOid` was a sha the clone had no object
    # for. The guard must not be able to answer a question it could not ask.
    for rev in "$from" "$to"; do
        git -C "$repo" rev-parse --verify --quiet "$rev^{commit}" >/dev/null 2>&1 || return 2
    done
    changed="$(git -C "$repo" diff --name-only "$from" "$to")" || return 2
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

# ---- the same question asked of the output ---------------------------------
#
# Everything above is a question about the INPUT: did a path that reaches an
# installed build change. That is the right thing to TRIGGER on and the wrong
# thing to decide a verdict with, and JAN-938 is where the difference became a
# false red on six applications at once.
#
# Every manifest in this collection lists `tools/install-common.sh`, on the
# reasoning its own comment gives: the installer writes a here-document into the
# menu entry, so an edit to the installer genuinely can change a file that
# lands. A list that tried to guess which installer edits do that is a list that
# would be wrong silently, so the conservative direction is kept. But most edits
# to an installer change nothing it installs — e0fac50, JAN-913, moved what the
# *guard* asks about and emitted not one different byte — and in December 2026
# that one commit read as `BEHIND 13` on six applications whose payloads were
# identical to what landed. A check that is red on the ordinary case is one
# people stop reading, along with the real findings beside it; GRAPHICartist was
# genuinely two commits behind with `Controls.cpp` in the gap on the same
# screen.
#
# So the two questions are split, and this is the second:
#
#   trigger on the input    the manifest matches -> this does not get to skip,
#                           it has to go and look. `installed_payload_changes`
#                           above, unchanged.
#   decide on the output    re-emit the payload at both commits and compare.
#                           Identical -> nothing Jan can see differs.
#
# This can only ever NARROW a finding, never create one, and it speaks only when
# it has emitted both trees successfully and found them equal. Every other
# outcome — no recipe for re-emitting in this repository, an emission that
# failed, a difference — leaves the input verdict exactly as it was. That
# asymmetry is the whole safety argument: the card that asked for this was
# explicit that a cleverer classifier whose failure mode is hiding a real gap is
# worse than an honest conservative one, and the failure mode here is staying
# red.
#
# Which is also why it is not a classifier. It does not reason about what an
# installer edit might do; it runs the installer twice and hashes the result.
#
# Only this repository can answer it. `tools/emit-payload.sh` is looked for in
# the LANDED commit of the repository being asked, so a project that cannot
# build its payload without a compiler — graphicartist and pagedesigner, where
# re-emitting means a 400-second Qt link — simply has no such file and gets the
# conservative answer, which for a changed `.cpp` is the correct one anyway.

#: Echo the paths that differ between <app>'s payload as emitted at <from> and
#: as emitted at <to>; echo nothing and return 0 when they are identical.
#:
#: Returns non-zero when the comparison could not be made at all, which the
#: caller must treat as "no answer" and not as "identical" — the two are
#: indistinguishable in the empty output, and only one of them is safe.
#:
#: Both commits are extracted with `git archive` rather than checked out with
#: `git worktree add`: there is no build here, the tree is wanted for a few
#: seconds, and this machine already carries a dozen worktrees of each of these
#: repositories. 157 MB extracts in under a second.
#:
#: Both emissions use the SAME source path and the SAME output path, one after
#: the other. The menu entry and the launcher embed their install paths, so two
#: emissions into two different directories differ in every one of those lines
#: and would need rewriting to compare — which is a second thing to be right
#: about, and `jaca_check` already carries the scars of being the first. Reusing
#: one path costs nothing and removes the question.
installed_payload_emit_diff() { # installed_payload_emit_diff <repo> <from> <to> <app>
    local repo="$1" from="$2" to="$3" app="${4-}" work commit rc=0
    [ -n "$app" ] || return 1

    work="$(mktemp -d "${TMPDIR:-/tmp}/payload-emit.XXXXXX")" || return 1

    # ONE instrument, used on both sides, taken from the landed commit.
    #
    # Not each commit's own copy, which was the first version and is wrong twice
    # over. It cannot work at all: the `from` commit is routinely older than this
    # file — on the run this was written for, every one of the six applications
    # was installed from 8a1f855, which predates `emit-payload.sh` by thirteen
    # commits — so asking each tree for its own recipe answers "cannot tell" for
    # exactly the cases that need telling. And it would be the wrong experiment
    # even where it worked: measuring two trees with two different instruments
    # lets a change to the INSTRUMENT read as a change to the payload.
    #
    # Safe because the recipe is thin. It sets five environment variables and
    # runs the tree's own `install.sh`, so everything that decides what comes out
    # still comes from the commit being measured. If a future commit ever did
    # change that contract, the old tree would emit differently under the new
    # recipe, the comparison would differ, and the verdict would stay red — the
    # direction this whole stage is built to fail in.
    git -C "$repo" show "$to:tools/emit-payload.sh" >"$work/emit-payload.sh" 2>/dev/null \
        || { rm -rf "$work"; return 1; }
    [ -s "$work/emit-payload.sh" ] || { rm -rf "$work"; return 1; }

    for commit in "$from" "$to"; do
        rm -rf "$work/src" "$work/out"
        mkdir -p "$work/src" "$work/out" || { rc=1; break; }
        git -C "$repo" archive "$commit" 2>/dev/null | tar -x -C "$work/src" || { rc=1; break; }
        [ -r "$work/src/apps/$app/install.sh" ] || { rc=1; break; }

        bash "$work/emit-payload.sh" \
            "$work/src/apps/$app" "$work/out" >"$work/manifest-$commit" 2>>"$work/log" \
            || { rc=1; break; }
        # An emission that produced nothing is a failure that hashes equal to
        # another emission that produced nothing, which would read as
        # "identical" — the one wrong answer this must not give.
        [ -s "$work/manifest-$commit" ] || { rc=1; break; }
    done

    # `diff` and not `comm`: the manifests are sorted by PATH (`sort -k2`, the
    # order the stamp records), and `comm` needs them sorted by whole line,
    # which with a hash in front of each path is a different order. Feeding
    # `comm` the wrong order does not fail, it answers wrongly.
    #
    # `|| true` because `diff` exits 1 when the files differ, which here is the
    # answer and not an error, and a caller running under `set -e` would
    # otherwise die at this line with the temporary tree still on disk.
    if [ "$rc" = 0 ]; then
        { diff "$work/manifest-$from" "$work/manifest-$to" \
            | sed -n 's/^[<>][[:space:]]*[0-9a-f]\{64\}[[:space:]][[:space:]]//p' \
            | LC_ALL=C sort -u; } || true
    fi
    rm -rf "$work"
    return $rc
}
