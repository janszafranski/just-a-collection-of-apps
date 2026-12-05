#!/usr/bin/env bash
# Answers one question: is any of Jan's code sitting in only one place?
#
#   tools/repo-audit.sh          # quiet when clean, non-zero when not
#   tools/repo-audit.sh -v       # also list the repos that are fine
#   tools/repo-audit.sh ~/src    # audit specific roots instead of the defaults
#
# A root sweep only finds what is under a root, and two of the trees JAN-232 is
# open about are under none of them: webcreator lives in ~/.local/share and
# TrademarkRewrite straight in ~. They are listed in repo-audit-extra-paths
# next to this script and visited on a default run on top of the roots; a
# listed path that is not on this disk is reported, so the list cannot rot
# unnoticed (JAN-265).
#
# The rule it checks is the one JAN-155 wrote down: every app gets its own repo
# with a remote, from the first commit. The rule was never the problem. Nothing
# checked it, so the only detector was somebody happening to read directories,
# and by the time they did it was a rescue rather than a habit — GRAPHICartist
# (1,642 lines uncommitted, JAN-155), ScoreScan (~4,000, JAN-59), PAGEdesigner
# (one disk, JAN-199), serif-linux (47,547 lines, two copies, JAN-221),
# artrage-linux (27,713 lines on one commit in a workspace that gets rebuilt,
# JAN-222), ScoreScan again (JAN-223). Six finds, none of them by a machine.
#
# Breaches (these set the exit status):
#
#   no origin remote           the JAN-155 / JAN-199 / JAN-221 / JAN-222 shape
#   origin is a local path     a "remote" on this machine is still one disk
#                              (workspace clones of an unremoted repo do this)
#   no upstream, N only here   nothing says where the branch belongs and its
#                              commits are nowhere else
#   N commits not pushed       unpushed is unfinished
#
# Every one of those asks the same question — is this commit anywhere but this
# disk — and asks it of origin's refs rather than of the branch's own upstream.
# A branch's upstream ref stops moving the moment the work lands on main, so
# "ahead of @{upstream}" is not the same as "stranded": jan-259-picture-filter
# read as seven unpushed commits when origin/main had all seven (JAN-265).
# Being ahead of a stale upstream is a note.
#
# A bundle on this machine does not count as somewhere else, and neither does a
# patch or a tarball: ~/src/link2ctl-jan31-persist-settings.bundle holds the one
# commit that only the link2ctl workspace clone has, and the breach stands
# anyway. One disk is one disk, which is the whole rule (JAN-265).
#
# A branch with no upstream whose commits origin already has is a note and not
# a breach. JAN-229 asked for every missing upstream to fail the run, but a
# branch cut from main a minute ago is in that state and has nothing to lose,
# and agents cut those all day: failing the sweep on them would make the sweep
# stop being read, which is the thing this script exists to prevent. Nothing
# that is genuinely on one disk is let through — being unpushed is still a
# breach whether the branch tracks anything or not.
#
# Notes (reported below the line, but they do not fail the run):
#
#   uncommitted for <age>      the oldest uncommitted change in the tree has
#                              been sitting there over a day. The age is
#                              measured rather than just the fact of it, so a
#                              tree somebody is editing this minute stays quiet.
#   local-only refs            refs outside refs/heads and refs/tags holding
#                              commits no remote has. git push --all does not
#                              push these and git clone does not fetch them;
#                              serif-linux had 2,106 insertions hiding in a
#                              refs/snapshots/* ref (JAN-223). refs/stash is
#                              left out: a stash is local by design.
#   ahead of a stale upstream  the branch is ahead of the ref it tracks, but
#                              origin has every commit on it — the shape of a
#                              branch whose work was merged to main (JAN-265).
#   detached HEAD              only when the commit is already on origin;
#                              otherwise it counts as unpushed work above.
#   checkouts differ           the same remote checked out twice at different
#                              commits (JAN-221), printed once per remote
#                              rather than once per copy. A symlinked second
#                              path is not a second checkout — that was
#                              JAN-221's fix — so every path is resolved to its
#                              real location before anything is compared.
#   this is an old copy of me  the script running the sweep is an earlier
#                              committed version of itself, so every line below
#                              it is that version's answer (JAN-265).
#
# No network: everything is measured against the origin refs this machine last
# fetched, so a stale fetch can only make the report more alarming, never less.
# Nothing here writes to a repo.
set -uo pipefail

# $HOME is rewritten under an agent run, so ask the password database instead.
# This is the JAN-78 / JAN-157 trap that the installers already dodge.
REAL_HOME="$(getent passwd "$(id -u)" | cut -d: -f6)"

VERBOSE=0
ROOTS=()
for arg in "$@"; do
    case "$arg" in
        -v|--verbose) VERBOSE=1 ;;
        -h|--help) sed -n '2,/^set -uo/p' "${BASH_SOURCE[0]}" | sed 's/^# \?//;$d'; exit 0 ;;
        -*) printf 'repo-audit: unknown option %s\n' "$arg" >&2; exit 2 ;;
        *) ROOTS+=("$arg") ;;
    esac
done

DEFAULT_ROOTS=0
if [ "${#ROOTS[@]}" -eq 0 ]; then
    DEFAULT_ROOTS=1
    ROOTS=("$REAL_HOME/src" "$REAL_HOME/Documents/Development")
    # Agent workspaces and managed project checkouts. JAN-222 was hiding in a
    # workspace, and PAGEdesigner (JAN-199) still lives in a project checkout,
    # so neither root can be left out.
    for d in "$REAL_HOME"/.paperclip/instances/*/workspaces/*/ \
             "$REAL_HOME"/.paperclip/instances/*/projects/*/*/; do
        [ -d "$d" ] && ROOTS+=("${d%/}")
    done
fi

# Repos that are under none of those roots. webcreator (36 commits, no remote)
# and TrademarkRewrite (17, no remote) are both JAN-232's, and the sweep
# reported 6 of 32 while the machine had 8 of 34 (JAN-265). Globbing $HOME to
# find them would walk every cache on the disk once a sweep, so the known
# exceptions are checked in next to this script and visited by name. A listed
# path that is not there any more is reported rather than skipped, because a
# list that can go stale in silence is the blind spot again.
#
# REPO_AUDIT_EXTRA_PATHS names a different list; setting it also brings the list
# into play alongside explicit roots, which is how test-repo-audit.sh drives
# this without touching the real one.
EXTRA_PATHS_FILE=${REPO_AUDIT_EXTRA_PATHS-$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")/repo-audit-extra-paths}
MISSING_EXTRAS=()
if [ "$DEFAULT_ROOTS" -eq 1 ] || [ -n "${REPO_AUDIT_EXTRA_PATHS+set}" ]; then
    if [ ! -r "$EXTRA_PATHS_FILE" ]; then
        printf 'repo-audit: cannot read the extra path list %s\n' "$EXTRA_PATHS_FILE" >&2
        exit 2
    fi
    while IFS= read -r line || [ -n "$line" ]; do
        line=${line#"${line%%[![:space:]]*}"}       # leading whitespace
        line=${line%"${line##*[![:space:]]}"}       # trailing whitespace
        # Only whole-line comments: a '#' mid-line is part of the path.
        case $line in ''|'#'*) continue ;; esac
        [ "${line:0:1}" = '~' ] && line=$REAL_HOME${line:1}
        if [ -d "$line" ]; then
            ROOTS+=("$line")
        else
            MISSING_EXTRAS+=("$line")
        fi
    done <"$EXTRA_PATHS_FILE"
fi

MAX_DEPTH=3
STALE_AFTER=86400          # a day, as the card asks
# Written by JAN-222 into the workspace clone it demoted. It is audit furniture,
# not work, so it must not read as a dirty tree for the rest of time.
SCRATCH_MARKER='SCRATCH-CLONE-DO-NOT-WORK-HERE.md'

# --- find the repos ------------------------------------------------------
# Resolve every directory before looking at it and remember what we have seen,
# so a symlink and its target collapse into one repo rather than reading as the
# duplicate checkout of JAN-221.

declare -A SEEN=()
REPOS=()

walk() {
    local dir=$1 depth=$2 real child
    real=$(realpath -q -- "$dir") || return 0
    [ -d "$real" ] || return 0
    [ -n "${SEEN[$real]:-}" ] && return 0
    SEEN[$real]=1
    if [ -e "$real/.git" ]; then
        REPOS+=("$real")
        return 0
    fi
    [ "$depth" -le 0 ] && return 0
    for child in "$real"/*/; do
        [ -d "$child" ] || continue
        walk "${child%/}" $((depth - 1))
    done
}

for root in "${ROOTS[@]}"; do
    walk "$root" "$MAX_DEPTH"
done

# --- per-repo facts ------------------------------------------------------

git_q() { git -C "$1" "${@:2}" 2>/dev/null; }

plural() { [ "$1" = 1 ] && printf '%d %s' "$1" "$2" || printf '%d %ss' "$1" "$2"; }

# Prints the age of the oldest uncommitted change once it is over a day old,
# and nothing otherwise. The scratch marker does not count as work.
stale_dirty_age() {
    local repo=$1 oldest= now ts entry status path _src
    now=$(date +%s)
    while IFS= read -r -d '' entry; do
        status=${entry:0:2}
        path=${entry:3}
        # A rename or copy spends a second NUL-separated field on its source.
        case $status in R*|C*) IFS= read -r -d '' _src ;; esac
        [ "$path" = "$SCRATCH_MARKER" ] && continue
        ts=$(stat -c %Y -- "$repo/$path" 2>/dev/null) || continue
        if [ -z "$oldest" ] || [ "$ts" -lt "$oldest" ]; then oldest=$ts; fi
    done < <(git -C "$repo" status --porcelain -z 2>/dev/null)
    [ -z "$oldest" ] && return 0
    local age=$((now - oldest))
    [ "$age" -lt "$STALE_AFTER" ] && return 0
    printf '%dd %dh' $((age / 86400)) $(((age % 86400) / 3600))
}

# An origin that names a directory on this machine is not off this machine.
origin_is_local() {
    case $1 in
        file://*|/*|./*|../*|~*) return 0 ;;
        *://*|*:*) return 1 ;;
        *) [ -d "$1" ] && return 0 ;;
    esac
    return 1
}

normalise_origin() {
    local url=${1%/}
    url=${url%.git}
    url=${url#*://}
    url=${url#*@}
    printf '%s' "${url//:/\/}" | tr 'A-Z' 'a-z'
}

# Groups are keyed by index into ORDER rather than by path, because a path can
# contain a space and these get re-split later.
declare -A GROUP_MEMBERS=() # normalised origin -> space-joined ORDER indices
declare -A HEAD_OF=()       # repo path -> short HEAD
declare -A BREACHES=()      # repo path -> "; "-joined breaches
declare -A NOTES=()         # repo path -> "; "-joined notes
ORDER=()
GROUP_NOTES=()

join_into() {           # join_into <assoc name> <key> <item>...
    local -n target=$1
    local key=$2 joined
    shift 2
    printf -v joined '%s; ' "$@"
    target[$key]=${target[$key]:+${target[$key]}; }${joined%; }
}

for repo in "${REPOS[@]}"; do
    idx=${#ORDER[@]}
    ORDER+=("$repo")
    breaches=()
    notes=()

    head_short=$(git_q "$repo" rev-parse --short HEAD) || head_short=
    HEAD_OF[$repo]=${head_short:-?}
    branch=$(git_q "$repo" symbolic-ref --short HEAD)
    origin=$(git_q "$repo" remote get-url origin)

    if [ -z "$origin" ]; then
        local_commits=$(git_q "$repo" rev-list --count --all)
        local_commits=${local_commits:-0}
        if [ "$local_commits" -eq 0 ]; then
            breaches+=("no origin remote (no commits yet — the remote belongs here, before the first one)")
        else
            breaches+=("no origin remote ($(plural "$local_commits" commit), nowhere else)")
        fi
    elif origin_is_local "$origin"; then
        breaches+=("origin is a local path ($origin) — still one disk")
    else
        GROUP_MEMBERS[$(normalise_origin "$origin")]+=" $idx"

        unpushed=$(git_q "$repo" rev-list --count HEAD --not --remotes=origin)
        unpushed=${unpushed:-0}
        if [ -z "$branch" ]; then
            # Detached is only a breach if the commit is nowhere but here.
            if [ "$unpushed" -gt 0 ]; then
                breaches+=("detached HEAD at ${head_short:-?}, $(plural "$unpushed" commit) not on origin")
            else
                notes+=("detached HEAD at ${head_short:-?}, but origin has that commit")
            fi
        elif ! upstream=$(git_q "$repo" rev-parse --abbrev-ref '@{upstream}'); then
            # A branch cut from main ten seconds ago has no upstream and
            # nothing at risk. Shouting about it every sweep is how a detector
            # turns into noise and stops being read, so the breach is reserved
            # for the case where commits really are only here.
            if [ "$unpushed" -gt 0 ]; then
                breaches+=("branch $branch has no upstream and $(plural "$unpushed" commit) only here")
            else
                notes+=("branch $branch has no upstream, though origin has every commit on it")
            fi
        else
            ahead=$(git_q "$repo" rev-list --count '@{upstream}..HEAD')
            if [ "${ahead:-0}" -gt 0 ]; then
                # Count against every ref origin has, not against the one ref
                # this branch tracks. An upstream ref goes stale the moment the
                # work is merged, and then a merged branch reads as stranded
                # work: that was all seven commits on jan-259-picture-filter,
                # every one of them on origin/main (JAN-265).
                #
                # Origin's refs and not `--remotes`: a second remote that is a
                # path on this disk is not somewhere else, and letting its refs
                # clear a commit would trade this false alarm for a miss.
                if [ "$unpushed" -gt 0 ]; then
                    breaches+=("$(plural "$unpushed" commit) on $branch not pushed")
                else
                    notes+=("branch $branch is $(plural "$ahead" commit) ahead of $upstream, which has not moved since origin got them all")
                fi
            fi
        fi

        # Refs that neither `git push --all` nor `git clone` would carry.
        stranded=()
        while IFS= read -r ref; do
            [ -n "$ref" ] || continue
            n=$(git_q "$repo" rev-list --count "$ref" --not --remotes=origin)
            [ "${n:-0}" -gt 0 ] && stranded+=("$ref")
        done < <(git_q "$repo" for-each-ref --format='%(refname)' |
                 grep -Ev '^refs/(heads|tags|remotes)/|^refs/stash$')
        [ "${#stranded[@]}" -gt 0 ] &&
            notes+=("local-only refs no remote has: ${stranded[*]}")
    fi

    age=$(stale_dirty_age "$repo")
    [ -n "$age" ] && notes+=("oldest uncommitted change is $age old")

    [ "${#breaches[@]}" -gt 0 ] && join_into BREACHES "$repo" "${breaches[@]}"
    [ "${#notes[@]}" -gt 0 ] && join_into NOTES "$repo" "${notes[@]}"
done

# --- the same remote, checked out twice, at two different commits ---------
# One line per remote, not one per copy: seven checkouts of the flyout should
# read as one fact about the flyout, not as seven findings.

while IFS= read -r key; do
    # No repo had a remote to group by: an empty associative array still sends
    # one blank line through the pipe below.
    [ -n "$key" ] || continue
    read -r -a members <<<"${GROUP_MEMBERS[$key]}"
    [ "${#members[@]}" -lt 2 ] && continue
    distinct=$(for i in "${members[@]}"; do printf '%s\n' "${HEAD_OF[${ORDER[$i]}]}"; done | sort -u | wc -l)
    [ "$distinct" -lt 2 ] && continue
    listed=()
    for i in "${members[@]}"; do listed+=("${ORDER[$i]}@${HEAD_OF[${ORDER[$i]}]}"); done
    GROUP_NOTES+=("$key: ${#members[@]} checkouts at $distinct different commits — ${listed[*]}")
done < <(printf '%s\n' "${!GROUP_MEMBERS[@]}" | sort)

# A listed path that is not on this disk: either the tree moved, in which case
# the entry is pointing at nothing and the tree is unwatched again, or it was
# rescued and deleted. Both want the line edited, so say so.
LIST_NOTES=()
for path in ${MISSING_EXTRAS[@]+"${MISSING_EXTRAS[@]}"}; do
    LIST_NOTES+=("$path is listed in $EXTRA_PATHS_FILE but is not on this disk — point the line at the tree or delete it")
done

# --- am I the copy origin has? -------------------------------------------
# JAN-265's fix was pushed to main and the sweep went on reporting the bug it
# fixed, because the checkout the script lives in was parked on a feature
# branch: tools/repo-audit.sh in that working tree was still the blob from
# 04dcaf8^, the version from before the fix. Nothing in the output said so, so
# a fix that was not being run read as a fix that had not worked, and two runs
# went into telling those apart. It says which it is now, first, because it
# changes how every line under it should be read.
#
# Only when the running copy *is* an earlier committed version of itself,
# which is provable by blob. A copy somebody is editing matches no commit and
# stays quiet: nagging whoever is working on the detector is how a detector
# stops being read, which is the same argument as everywhere else here.
#
# It is a note and not a breach. A stale script is not code sitting on one
# disk, and the exit status answers only that question.
SELF_NOTES=()
self_check() {
    local self dir root rel ref running landed commit older when
    self=$(realpath -q -- "${BASH_SOURCE[0]}") || return 0
    dir=$(dirname -- "$self")
    # Not in a work tree — a tarball, an export, an install — so there is
    # nothing to compare against and a guess would just be noise.
    root=$(git -C "$dir" rev-parse --show-toplevel 2>/dev/null) || return 0
    [ -n "$root" ] || return 0
    rel=$(git -C "$root" ls-files --full-name --error-unmatch -- "$self" 2>/dev/null) || return 0
    [ -n "$rel" ] || return 0
    # Everything below runs from the top level, because a pathspec is read
    # relative to the current directory while `<ref>:<path>` is not. Asked
    # from tools/, the `log -- "$rel"` below looks for tools/tools/repo-audit.sh,
    # matches no commit and reports nothing — a check that silently passes.
    for ref in origin/HEAD origin/main origin/master; do
        landed=$(git -C "$root" rev-parse -q --verify "$ref:$rel") || continue
        # --path so any clean filter on the path is applied to both sides.
        running=$(git -C "$root" hash-object --path "$rel" "$self" 2>/dev/null) || return 0
        [ "$running" = "$landed" ] && return 0
        while IFS= read -r commit; do
            older=$(git -C "$root" rev-parse -q --verify "$commit:$rel") || continue
            [ "$older" = "$running" ] || continue
            when=$(git -C "$root" log -1 --format=%cs "$commit")
            SELF_NOTES+=("$self is the copy from $(git -C "$root" rev-parse --short "$commit") ($when), not the one $ref has — this checkout is on $(git -C "$root" rev-parse --abbrev-ref HEAD). Every line below is that older copy's answer; read the script from $ref before trusting them (JAN-265)")
            return 0
        done < <(git -C "$root" log --format=%H "$ref" -- "$rel")
        return 0
    done
}
self_check

# --- report --------------------------------------------------------------

n_breach=0
n_note=0

# First, not with the other notes: it says whether the rest can be believed.
for line in ${SELF_NOTES[@]+"${SELF_NOTES[@]}"}; do
    printf 'note    %s\n' "$line"
done

for repo in "${ORDER[@]}"; do
    if [ -n "${BREACHES[$repo]:-}" ]; then
        n_breach=$((n_breach + 1))
        printf 'BREACH  %s  —  %s\n' "$repo" "${BREACHES[$repo]}"
        [ -n "${NOTES[$repo]:-}" ] && printf '        %s  —  also: %s\n' "$repo" "${NOTES[$repo]}"
    elif [ -n "${NOTES[$repo]:-}" ]; then
        n_note=$((n_note + 1))
        printf 'note    %s  —  %s\n' "$repo" "${NOTES[$repo]}"
    else
        [ "$VERBOSE" -eq 1 ] && printf 'ok      %s\n' "$repo"
    fi
done

for line in "${GROUP_NOTES[@]}" "${LIST_NOTES[@]}"; do
    printf 'note    %s\n' "$line"
done

n_note=$((n_note + ${#GROUP_NOTES[@]} + ${#LIST_NOTES[@]} + ${#SELF_NOTES[@]}))

if [ "$n_breach" -gt 0 ]; then
    printf '\n%d of %d repos break the one-repo-with-a-remote rule' "$n_breach" "${#ORDER[@]}"
    [ "$n_note" -gt 0 ] && printf '; the %d "note" lines are not breaches' "$n_note"
    printf '.\nRaise one card per tree, the way JAN-221 and JAN-222 were, so each rescue can be verified.\n'
    exit 1
fi

if [ "$n_note" -gt 0 ]; then
    printf '\nAll %d repos have a remote, an upstream and nothing unpushed. The notes above are not breaches.\n' \
        "${#ORDER[@]}"
elif [ "$VERBOSE" -eq 1 ]; then
    printf '\nAll %d repos have a remote, an upstream and nothing unpushed.\n' "${#ORDER[@]}"
fi
exit 0
