#!/usr/bin/env bash
# installed-vs-landed.sh — is what Jan runs the same as what landed?
#
#   tools/installed-vs-landed.sh              ask about every installed app
#   tools/installed-vs-landed.sh --repo DIR   only the apps that come from DIR
#   tools/installed-vs-landed.sh --no-fetch   ask against the refs already here
#   tools/installed-vs-landed.sh --strict     any gap at all is a failure
#   tools/installed-vs-landed.sh --quiet      findings only, nothing on a pass
#
# Exits non-zero when an application installed on this machine is missing
# something that landed. Every gap is printed either way; what decides the exit
# status is whether the commits in the gap touch that application's installed
# payload AND change what it emits — see "Behind by what, not just behind" and
# "Decide on the output, not on the input" below.
#
# Why this file exists
# --------------------
# Ten cards. JAN-186, JAN-243, JAN-312, JAN-361, JAN-522, JAN-596, JAN-610,
# JAN-704, JAN-759, JAN-883 and then JAN-932, every one of them "the installed
# build is N commits behind `main`", every one closed by a person reinstalling
# by hand, and not one of them leaving behind anything that would ask the
# question again. On 22 December 2026 GRAPHICartist was 11 commits behind and
# two of those commits were dock fixes Jan had reported by looking at his
# screen — so from where he sits, JAN-908 and JAN-910 were not done.
#
# What was already here and did not catch it
# ------------------------------------------
# Both Qt projects' `install.sh --check` answers "does the install match THIS
# CHECKOUT", and pagedesigner wires `tools/report-install-drift.sh` to a CMake
# POST_BUILD step so every build asks it. Neither is this question, for three
# reasons worth stating because they are the design of this file:
#
#   * **Checkout-relative, not landing-relative.** Six worktrees of these
#     repositories are routinely live. "Matches this checkout", asked from one
#     that `main` has moved past, is a true sentence about a stale application.
#     `--check` knows this and says so — as a *note*, printed and not counted,
#     deliberately, because nearly every branch is behind `main` for most of
#     its life and a check that is red on the normal case is one people stop
#     reading. That reasoning is right for `--check` and it is why `--check`
#     cannot be the thing that asks this.
#
#   * **Only on a build.** POST_BUILD fires when somebody compiles. The drift
#     that matters is the drift on a morning when nobody did.
#
#   * **Always exit 0.** `report-install-drift.sh` warns and returns success,
#     on purpose — most builds here have no intention of touching Jan's menu.
#     A warning that nine cards' worth of readers have already scrolled past is
#     not a mechanism.
#
# So this one is deliberately the opposite on all three counts: it asks about
# `origin/main` and not about any checkout, it is a command with no build and
# no compiler anywhere near it, and it fails.
#
# It is also machine-wide rather than per-repository, because the fault is. One
# `.installed-from` at a time is how nine cards each fixed one application and
# left the other eight; the run that produced this one found GRAPHICartist and
# PAGEdesigner 11 behind, the collection 2 behind, and `paint` installed from a
# commit that is **not in the repository at all** — four different answers that
# no per-repository check would have put on one screen.
#
# Behind by what, not just behind
# -------------------------------
# The card this was written for asked for literal equality: the stamp's commit
# equals `git rev-parse origin/main`. That is the right *question* and the
# wrong *gate*, and the difference showed up within the hour — the two
# documentation-only commits that put this file on `main` moved `origin/main`
# and would have turned the sweep red about an install that was missing
# nothing. Every merge of a README, a test or a workflow would do the same.
#
# A check that is red on the ordinary case is one people stop reading, along
# with the real findings beside it. That sentence is written three times
# already in this code base — in `install.sh --check` about its behind-main
# note, in `install-source-guard.sh` about unstamped payloads, and in
# `report-install-drift.sh` about the stamp being the only difference — and
# every one of those three is the same lesson learnt the same way.
#
# So the gap is classified rather than counted. The commits between what is
# installed and what landed are diffed against that application's
# `installed-paths` manifest — the same checked-in list `install.sh` and
# `land.sh` use, read out of the LANDED commit so a dirty worktree cannot
# change the verdict:
#
#   * touches the payload   -> a finding, and a non-zero exit. Something that
#                              landed is not on the machine.
#   * touches nothing installed -> a note. The gap is real and is printed with
#                              its commit count; it is not a reason to rebuild
#                              a 150 MB binary or to hold a card open.
#
# `--strict` is the literal-equality reading for anyone who wants it. It is not
# the default, and the reason is above.
#
# Decide on the output, not on the input
# --------------------------------------
# The classification above is a question about the INPUT — did a path that
# reaches an installed build change — and within three weeks it produced the
# same false red one level further on. Every manifest in this collection lists
# `tools/install-common.sh`, because the installer writes a here-document into
# the menu entry and an edit to it genuinely can change a file that lands. So
# e0fac50 (JAN-913), which moved what the install *guard* asks about and emitted
# not one different byte, read as `BEHIND 13` on six applications at once —
# while GRAPHICartist sat on the same screen genuinely two commits behind with
# `Controls.cpp` in the gap. A red that is wrong on a change which installs
# nothing is the exact fault `installed-paths` exists to avoid.
#
# The conservative manifest is still right. What was wrong was letting it decide
# the verdict, so the two are now separate (JAN-938):
#
#   trigger on the input    the manifest matches -> this does not get to skip,
#                           it has to go and look. Unchanged.
#   decide on the output    re-emit the payload at BOTH commits and compare the
#                           files. Identical -> nothing Jan can see differs,
#                           reported `current`. Different -> a finding, naming
#                           the emitted files rather than the source paths.
#
# `installed_payload_emit_diff` beside this file is that stage, and it can only
# ever narrow a finding: a repository with no re-emit recipe, an emission that
# fails, or any difference at all leaves the input verdict standing. The failure
# mode is staying red. That matters, because the alternative considered for
# JAN-938 was a classifier that reasons about which installer edits are harmless
# — and one whose failure mode is hiding a real gap is worse than the honest
# conservative answer it replaces. This does not reason; it runs the installer
# twice and hashes the result.
#
# A conservative verdict has to be reported in conservative words (JAN-939).
# Splitting the verdict left both branches printing their path list under one
# sentence, `missing from the machine:` — true of the emitted files the output
# stage compared byte for byte, and false of the source paths the input stage
# matched, because the path those findings led with is `tools/install-common.sh`,
# which every manifest lists as a TRIGGER and which no installer copies or ever
# should. A card was opened and carried across two agents on the reading that a
# shared installer had failed to reach Jan's machine. Nothing had. So the two
# lists are labelled by which question answered them; see GAP_LABEL below. The
# lesson is the one this file keeps relearning one level further on each time:
# the care that goes into not being red on the ordinary case is wasted if the
# sentence beside the verdict still claims more than the verdict knows.
#
# What it costs, measured 22 December 2026: twelve emissions covering all six
# behind applications, 8.9 s, no compiler and no build lock. Only the collection
# can answer it — `tools/emit-payload.sh` exists here and not in graphicartist or
# pagedesigner, where re-emitting a payload means a 400-second Qt link, and
# where a changed `.cpp` makes the conservative answer the correct one anyway.
#
# Not re-stamped. The obvious follow-on is to rewrite `commit:` in
# `.installed-from` to the landed commit once the payloads are proven identical,
# so the next run is a string comparison. It is deliberately not done: the stamp
# is the record of an install that HAPPENED, and `_isg_guard_against_installed`
# decides whether a tree may be installed by asking whether it carries the
# stamped commit. Move `collectionofapps` forward to `c6745dd` and a later
# install from a branch descending from `8a1f855` but not from `c6745dd` is
# refused over commits the payload does not contain — a false refusal in the
# guard, bought to save nine seconds a day.
#
# Here and not copied into each repository, for the reason written at the top
# of `pagedesigner/tools/session-paths.sh`: a second copy of this reasoning
# would be a second thing to be right, and the first time the two disagreed the
# disagreement would be silent. The collection is where the shared machine-level
# tooling lives — `xdg-session-paths.sh` is beside this file and both Qt
# projects reach for it from here.
set -uo pipefail

SELF="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

FETCH=1
QUIET=0
# Restrict the sweep to one repository's applications. For tools/land.sh, which
# has just installed one project and must not be failed by a neighbouring
# project nobody has installed for a fortnight — that is a real finding and its
# own card, not a reason to call this landing incomplete.
ONLY=""
STRICT=0
while [ "$#" -gt 0 ]; do
    case "$1" in
        --no-fetch) FETCH=0 ;;
        --strict) STRICT=1 ;;
        --quiet) QUIET=1 ;;
        --repo) ONLY="$(cd -- "${2:?--repo needs a directory}" && pwd)"; shift ;;
        -h|--help) sed -n '/^set -uo pipefail/q; 2,$p' "${BASH_SOURCE[0]}"; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
    shift
done

# Where this user's SESSION keeps its data, never where this shell says. An
# agent run rewrites `$HOME` and `$XDG_DATA_HOME` into a sandbox that is
# deleted when the run ends, and Jan's own session sets
# `XDG_CONFIG_HOME=/home/jan/.config-ii`. A sweep that trusted the environment
# would report "no applications installed" from inside every agent run on this
# box and exit 0, which is the most dangerous answer this script could give.
# JAN-78 is the whole of that, and the resolver beside this file is 347 lines
# of it.
# shellcheck source=xdg-session-paths.sh
. "$SELF/xdg-session-paths.sh"
# shellcheck source=install-source-guard.sh
. "$SELF/install-source-guard.sh"
# shellcheck source=installed-payload.sh
. "$SELF/installed-payload.sh"
xdg_session_paths_resolve

# The canonical clones. `.git` as a DIRECTORY and not as a file: a worktree
# carries a `.git` file pointing into its parent, and this machine has dozens
# of them — `jaca-jan353`, `graphicartist-main-204` and so on. Worktrees share
# their parent's object store and refs, so every one of them would answer this
# question identically and listing them is noise. Separate *clones* of the same
# project do not share refs and their `origin/main` goes stale independently,
# which is why the repository for a stamp is chosen by name below and not by
# whichever clone happened to be found first.
SRCROOT="$(getent passwd "$(id -un)" 2>/dev/null | cut -d: -f6)/src"
[ -d "$SRCROOT" ] || SRCROOT="$HOME/src"

CLONES=()
for candidate in "$SRCROOT"/*/; do
    [ -d "$candidate/.git" ] || continue
    CLONES+=("${candidate%/}")
done

#: Echo the project name a git tree belongs to — the last component of its
#: `origin` URL. Compared instead of paths because the same project is checked
#: out many times here: `--repo` may be handed a worktree, and the repository
#: resolved for a stamp is always the canonical clone.
repo_name() { # repo_name <git tree>
    basename "$(git -C "$1" remote get-url origin 2>/dev/null | sed 's/\.git$//')"
}

#: Echo a clone that has a commit, preferring the one whose directory name
#: matches its own `origin` URL — `jaca-jan692`, `jaca-jan787` and
#: `jaca-jan849` are all full clones of the collection on this machine, and
#: answering out of one of those would compare Jan's install against whatever
#: `origin/main` that checkout last fetched.
clone_with_commit() { # clone_with_commit <commit>
    local commit="$1" clone url name fallback=""
    for clone in ${CLONES[@]+"${CLONES[@]}"}; do
        git -C "$clone" rev-parse --verify --quiet "$commit^{commit}" >/dev/null 2>&1 || continue
        url="$(git -C "$clone" remote get-url origin 2>/dev/null)"
        name="$(basename "${url%.git}")"
        if [ "$(basename "$clone")" = "$name" ]; then
            printf '%s\n' "$clone"
            return 0
        fi
        [ -n "$fallback" ] || fallback="$clone"
    done
    [ -n "$fallback" ] && printf '%s\n' "$fallback"
}

#: Echo the tree the stamp says the payload was installed from, if it is still
#: here and is a git repository. Nearly always it is not — these installs come
#: out of throwaway worktrees such as `/var/tmp/pagedesigner-jan773-main` — but
#: when it is, it is the most direct statement of which project this is, and it
#: is the only thing that can name the project for a commit that was never
#: pushed.
repo_from_stamp_source() { # repo_from_stamp_source <payload dir>
    local source
    source="$(install_source_stamp_field "$1" source)"
    [ -n "$source" ] && [ -d "$source" ] || return 0
    git -C "$source" rev-parse --show-toplevel 2>/dev/null
}

#: Set REPO_RESOLVED and REPO_RESOLVED_NOTE for an installed payload; return
#: non-zero when no repository can be named.
#:
#: Through globals and not through stdout, which was the first version and cost
#: seven network round-trips a run: the caller read it with `read … < <(…)`,
#: which is a subshell, so `refresh()`'s "once per repository" bookkeeping was
#: discarded every iteration. Nine applications, seven of them from one
#: repository, meant seven redundant fetches of the same remote — and the
#: parent then saw an empty REFRESHED and reported every one of them as "not
#: refreshed" about a ref it had just refreshed.
#:
#: By PROJECT NAME and not by which clone happens to hold the object, which was
#: this script's first and wrong answer. `paint` is installed from a commit
#: merged nine minutes earlier; the canonical clone had not fetched it, so
#: object lookup fell through to the throwaway clone the install came out of
#: and reported "current" against *that* clone's `origin/main`. The verdict
#: was right by luck. Ask the canonical clone, fetch it, and the luck is not
#: needed.
resolve_repo() { # resolve_repo <commit> <payload dir>
    local commit="$1" payload="$2" source found name canonical=""
    REPO_RESOLVED=""
    REPO_RESOLVED_NOTE=""
    source="$(repo_from_stamp_source "$payload")"
    found="$(clone_with_commit "$commit")"

    for tree in "$source" "$found"; do
        [ -n "$tree" ] || continue
        name="$(basename "$(git -C "$tree" remote get-url origin 2>/dev/null | sed 's/\.git$//')")"
        if [ -n "$name" ] && [ -d "$SRCROOT/$name/.git" ]; then
            canonical="$SRCROOT/$name"
            break
        fi
    done

    if [ -n "$canonical" ]; then
        refresh "$canonical" || true
        if git -C "$canonical" rev-parse --verify --quiet "$commit^{commit}" >/dev/null 2>&1; then
            REPO_RESOLVED="$canonical"
            return 0
        fi
        # The canonical clone does not have the commit even after a fetch, so
        # it cannot say where it sits relative to what landed. Another tree
        # that does have it can, and which one answered has to be said out
        # loud: its `origin/main` is a different ref. The install's own source
        # tree is in that list because it is routinely outside $SRCROOT — an
        # agent's worktree under `.paperclip/` — so clone_with_commit() never
        # sees it.
        for tree in "$found" "$source"; do
            [ -n "$tree" ] && [ "$tree" != "$canonical" ] || continue
            git -C "$tree" rev-parse --verify --quiet "$commit^{commit}" >/dev/null 2>&1 || continue
            REPO_RESOLVED="$tree"
            REPO_RESOLVED_NOTE="answered out of $tree, not $canonical, which does not have ${commit:0:7}"
            return 0
        done
        REPO_RESOLVED="$canonical"
        return 0
    fi

    [ -n "$found" ] && { REPO_RESOLVED="$found"; return 0; }
    [ -n "$source" ] && { REPO_RESOLVED="$source"; return 0; }
    return 1
}

FETCHED=""
REFRESHED=""
#: Bring one repository's `origin/main` up to date, once per repository per run.
#: Without this the comparison is against whatever that clone last fetched,
#: which on a box where agents work in worktrees can be days old — and a stale
#: `origin/main` makes this script report "current" about an install that is
#: behind, which is the exact failure it exists to catch. A fetch that fails is
#: not fatal: the answer is then still useful, so it is given with the age of
#: the ref attached and a line saying the comparison was not refreshed.
refresh() { # refresh <repo>
    local repo="$1"
    case "$FETCHED" in *"[$repo]"*) case "$REFRESHED" in *"[$repo]"*) return 0 ;; *) return 1 ;; esac ;; esac
    FETCHED="$FETCHED[$repo]"
    [ "$FETCH" = 1 ] || return 1
    git -C "$repo" fetch --quiet origin main 2>/dev/null || return 1
    REFRESHED="$REFRESHED[$repo]"
}

FINDINGS=()
LINES=()
NOTES=()

#: Add a note once. Several applications share one repository — seven of the
#: nine installs here are the collection — so without this every note about a
#: repository is printed seven times.
note_once() { # note_once <text>
    local text="$1" seen
    for seen in ${NOTES[@]+"${NOTES[@]}"}; do
        [ "$seen" = "$text" ] && return 0
    done
    NOTES+=("$text")
}

for stamp in "$XDGS_DATA_HOME"/*/"$ISG_STAMP_NAME"; do
    [ -f "$stamp" ] || continue
    payload="$(dirname -- "$stamp")"
    app="$(basename -- "$payload")"

    commit="$(install_source_stamp_field "$payload" commit)"
    branch="$(install_source_stamp_field "$payload" branch)"
    state="$(install_source_stamp_field "$payload" state)"

    if [ -z "$commit" ]; then
        # Cannot happen through install.sh, which always writes the field; a
        # hand-edited or truncated stamp can look like this.
        FINDINGS+=("$app: its $ISG_STAMP_NAME records no commit, so what is installed cannot be identified")
        LINES+=("$(printf '%-16s %-9s %s' "$app" "unknown" "stamp records no commit")")
        continue
    fi

    if ! resolve_repo "$commit" "$payload"; then
        FINDINGS+=("$app: installed from ${commit:0:7} ($branch), which is not a commit in any repository under $SRCROOT — it was never pushed, or the clone it came from is gone, so there is nothing to compare it against")
        LINES+=("$(printf '%-16s %-9s %s' "$app" "UNKNOWN" "${commit:0:7} ($branch) is in no clone here")")
        continue
    fi
    repo="$REPO_RESOLVED"
    repo_note="$REPO_RESOLVED_NOTE"
    if [ -n "$ONLY" ] && [ "$(repo_name "$repo")" != "$(repo_name "$ONLY")" ]; then
        continue
    fi
    [ -n "${repo_note:-}" ] && note_once "$app: $repo_note"

    # resolve_repo() has already fetched the repository it returns, or tried
    # to; this says whether the comparison about to be made is against a ref
    # that was refreshed. A stale `origin/main` makes a behind install look
    # current, which is the one wrong answer this script must not give
    # silently.
    case "$REFRESHED" in
        *"[$repo]"*) ;;
        *) note_once "origin/main in $(basename "$repo") was not refreshed; its tip is $(git -C "$repo" log -1 --format=%ci origin/main 2>/dev/null)" ;;
    esac

    landed="$(git -C "$repo" rev-parse --verify --quiet origin/main 2>/dev/null)"
    if [ -z "$landed" ]; then
        FINDINGS+=("$app: $repo has no origin/main, so what landed is not knowable from this machine")
        LINES+=("$(printf '%-16s %-9s %s' "$app" "UNKNOWN" "$repo has no origin/main")")
        continue
    fi

    if [ "$commit" = "$landed" ]; then
        # The commit is right. The tree it was built from having had edits in
        # it is a separate thing and still a finding: the bytes on the machine
        # are then not that commit's, whatever the stamp says.
        if [ "$state" != "clean" ]; then
            FINDINGS+=("$app: built from origin/main (${commit:0:7}) but out of a tree with $state — the installed files are not necessarily that commit's")
            LINES+=("$(printf '%-16s %-9s %s' "$app" "DIRTY" "${commit:0:7} with $state")")
        else
            LINES+=("$(printf '%-16s %-9s %s' "$app" "current" "${commit:0:7}")")
        fi
        continue
    fi

    # Before any topology question: does this repository have the commit at
    # all. Both `merge-base --is-ancestor` tests fail for a commit the
    # repository has never seen, so without this the answer comes out as
    # "DIVERGED, ? commits only it has, ? only main has" — printing "?" twice
    # and calling it a measurement. The library's install_source_check() makes
    # the same guard for the same reason.
    if ! git -C "$repo" rev-parse --verify --quiet "$commit^{commit}" >/dev/null 2>&1; then
        FINDINGS+=("$app: installed $commit ($branch), which is not a commit in $repo — it was never pushed, or the branch it was on has been rewritten or deleted, so there is nothing to compare it against")
        LINES+=("$(printf '%-16s %-9s %s' "$app" "UNKNOWN" "${commit:0:7} ($branch) is not in $(basename "$repo")")")
        continue
    fi

    if git -C "$repo" merge-base --is-ancestor "$commit" "$landed" 2>/dev/null; then
        behind="$(git -C "$repo" rev-list --count "$commit..$landed" 2>/dev/null || echo '?')"
        gap="$(installed_payload_changes "$repo" "$commit" "$landed" "$app" | sort -u)"
        touched="$gap"
        installs="nothing"
        # What the list printed with the finding actually IS. The two branches
        # below answer two different questions and for three weeks both were
        # printed under the same sentence, "missing from the machine" — see
        # GAP_LABEL at the printing site for what that cost.
        gap_label="installed paths the gap changes"

        # The input says something installed changed. Before that becomes a
        # verdict, ask the output: re-emit this application's payload at both
        # commits and compare what comes out. See "Decide on the output" in the
        # header, and the long version beside the function.
        #
        # This can only NARROW. A repository with no re-emit recipe, an emission
        # that fails, or a real difference all leave `gap` exactly as the input
        # left it — so the failure mode is staying red, which is the one the
        # card that asked for this would accept.
        if [ -n "$gap" ] && [ "$STRICT" != 1 ]; then
            if emitted="$(installed_payload_emit_diff "$repo" "$commit" "$landed" "$app")"; then
                gap="$emitted"
                installs="nothing different"
                gap_label="missing from the machine"
                [ -n "$gap" ] || note_once \
                    "$app: the $behind commit(s) touch $(printf '%s' "$touched" | tr '\n' ' ') — re-emitted at both commits the payload is identical, so nothing on the machine differs"
            fi
        fi

        if [ -n "$gap" ] || [ "$STRICT" = 1 ]; then
            # GAP_LABEL. Say which question this list answers, because the two
            # are not the same claim and the stronger one is only earned in one
            # branch.
            #
            # `installed_payload_emit_diff` names FILES IT EMITTED and compared
            # byte for byte, so "missing from the machine" is a measurement.
            # `installed_payload_changes` names REPOSITORY SOURCE PATHS that the
            # manifest matched — a trigger, deliberately conservative, and for a
            # path that is sourced rather than copied it is not a statement about
            # the machine at all. Every manifest here lists
            # `tools/install-common.sh` because the installer reads it; nothing
            # installs it and nothing ever should.
            #
            # Printing that path under "missing from the machine" is what JAN-939
            # is: a card opened, triaged and carried across two agents on the
            # reading that a shared installer had failed to reach Jan's machine.
            # It had not. The sweep had said something it could not know, and
            # JAN-938's emit stage — which fixed the VERDICT — left the sentence
            # beside it untouched. A conservative verdict reported in absolute
            # words is a false red one level further on, which is the fault this
            # whole file keeps relearning.
            detail=""
            [ -n "$gap" ] && detail="
       $gap_label: $(printf '%s' "$gap" | tr '\n' ' ')"
            FINDINGS+=("$app: installed ${commit:0:7}, $behind commit(s) behind origin/main (${landed:0:7}) — reinstall from $repo$detail")
            LINES+=("$(printf '%-16s %-9s %s' "$app" "BEHIND $behind" "${commit:0:7} -> ${landed:0:7}")")
        else
            # The gap is real and is said out loud; it is not a finding. See
            # "Behind by what" in the header — every documentation, test and
            # workflow merge lands here, and counting them would make this red
            # on the ordinary case.
            #
            # "install nothing" when no installed path was touched at all;
            # "install nothing different" when one was and the emitted payload
            # turned out identical anyway. Two different statements and the
            # second is the weaker one, so it does not get to borrow the first's
            # words.
            LINES+=("$(printf '%-16s %-9s %s' "$app" "current" "${commit:0:7}, +$behind commit(s) that install $installs")")
        fi
    elif git -C "$repo" merge-base --is-ancestor "$landed" "$commit" 2>/dev/null; then
        # Ahead of what landed. Not a drift to close by installing — installing
        # `main` over this takes that work off the machine, which is JAN-407's
        # shape and has happened to Jan twice. So it is reported as work that
        # has not landed rather than as an install to repeat.
        ahead="$(git -C "$repo" rev-list --count "$landed..$commit" 2>/dev/null || echo '?')"
        FINDINGS+=("$app: installed ${commit:0:7} ($branch), $ahead commit(s) AHEAD of origin/main — that work is on Jan's machine and not on main. Land it; do NOT install main over it")
        LINES+=("$(printf '%-16s %-9s %s' "$app" "AHEAD $ahead" "${commit:0:7} ($branch) is not on main")")
    else
        ahead="$(git -C "$repo" rev-list --count "$landed..$commit" 2>/dev/null || echo '?')"
        behind="$(git -C "$repo" rev-list --count "$commit..$landed" 2>/dev/null || echo '?')"
        FINDINGS+=("$app: installed ${commit:0:7} ($branch), which has DIVERGED from origin/main: $ahead commit(s) only it has, $behind only main has")
        LINES+=("$(printf '%-16s %-9s %s' "$app" "DIVERGED" "${commit:0:7} ($branch) +$ahead/-$behind")")
    fi
done

if [ "${#LINES[@]}" -eq 0 ]; then
    # No stamps at all. On a foreign machine or inside a container this is the
    # honest answer and not a failure; on this one it means the resolver found
    # a data root with nothing in it, which is itself worth seeing.
    [ "$QUIET" = 1 ] && exit 0
    echo "no installed application under $XDGS_DATA_HOME carries an $ISG_STAMP_NAME."
    xdg_session_paths_report
    exit 0
fi

if [ "${#FINDINGS[@]}" -eq 0 ]; then
    # A pass WITH notes still prints them, for the reason install.sh gives
    # about its own: the comparison is sound and its scope is not what the
    # reader would otherwise take it to be. An unrefreshed `origin/main` is
    # exactly that — "current" then means current as of whenever that clone
    # last fetched.
    [ "$QUIET" = 1 ] && [ "${#NOTES[@]}" -eq 0 ] && exit 0
    echo "every installed application was built from its repository's origin/main:"
    printf '  %s\n' "${LINES[@]}"
    [ "${#NOTES[@]}" -gt 0 ] && printf '  (%s)\n' "${NOTES[@]}"
    exit 0
fi

{
    echo "what Jan runs is not what landed: ${#FINDINGS[@]} application(s)"
    printf '  %s\n' "${LINES[@]}"
    echo
    printf '  - %s\n' "${FINDINGS[@]}"
    [ "${#NOTES[@]}" -gt 0 ] && printf '  (%s)\n' "${NOTES[@]}"
} >&2
exit 1
