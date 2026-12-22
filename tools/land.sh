#!/usr/bin/env bash
# land.sh — merge a pull request and put what it changed on Jan's machine.
#
#   cd ~/src/graphicartist && tools/land.sh 68
#   tools/land.sh --no-merge           the PR is already merged; do the rest
#   tools/land.sh --dry-run 68         say what it would do and stop
#
# Run from the canonical clone of the repository the PR is against, on `main`,
# with a clean tree. It merges, fast-forwards `main`, and — only when the merge
# changed something that actually reaches an installed build — builds and
# installs it, then proves the install is what landed.
#
# Why this exists
# ---------------
# Eleven cards, JAN-186 through JAN-932, all of them "the installed build is N
# commits behind `main`", all of them closed by somebody reinstalling by hand,
# and none of them leaving behind anything that would do it again. The reason
# the fault keeps coming back is that **merging and installing are two
# decisions**, and the second one is made by whoever happens to look at Jan's
# screen next. On 22 December 2026 that gap was 11 commits wide and two of them
# were dock fixes Jan had reported himself (JAN-908, JAN-910), so from where he
# sits those cards were closed and nothing changed.
#
# This makes it one decision. Landing a payload change either installs it or
# fails saying it did not.
#
# What it deliberately does NOT do
# --------------------------------
# **It does not install on every merge.** Most merges here are tests, CI,
# documentation or tooling, and a 150 MB Qt link on this box takes the
# machine-wide build lock and queues every other build behind it (JAN-376). A
# landing step that cost four minutes of everybody else's time on a README
# change is one that gets bypassed the first week. So the trigger is
# `installed-paths` — the checked-in, commented list in each repository of
# exactly which paths reach an installed build, already read by `install.sh`
# and by `app/CMakeLists.txt`.
#
# `installed-paths` and not a glob of `app/src/**`, `app/resources/**` and
# `install.sh`: that glob misses `assets/`, `data/`, `spec/`, `VERSION` and
# `app/CMakeLists.txt`, every one of which is compiled into the binary, and it
# would be a fourth list that has to agree with three others and is edited
# separately from all of them.
#
# **It does not decide whether to merge.** `gh pr merge` is what the board's
# own rules already say to do with a green PR of your own; this does not add
# any authority, it only refuses to merge one that is not actually ready, so a
# red or conflicted PR is not turned into a half-landed one.
#
# Here, in the collection, and not copied into each repository: the collection
# is where this suite's shared machine-level tooling lives and the Qt projects
# already reach into it for `xdg-session-paths.sh`. The reasoning is written
# out at the top of `pagedesigner/tools/session-paths.sh` — a second copy is a
# second thing to be right, and the first time the two disagree the
# disagreement is silent. Each repository carries a three-line finder instead.
set -uo pipefail

SELF="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

say()  { printf '\033[1;36m::\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31mxx\033[0m %s\n' "$*" >&2; exit 1; }

MERGE=1
DRY=0
PR=""
for arg in "$@"; do
    case "$arg" in
        --no-merge) MERGE=0 ;;
        --dry-run) DRY=1 ;;
        -h|--help) sed -n '/^set -uo pipefail/q; 2,$p' "${BASH_SOURCE[0]}"; exit 0 ;;
        -*) die "unknown option: $arg" ;;
        *) PR="$arg" ;;
    esac
done
[ "$MERGE" = 0 ] || [ -n "$PR" ] || die "which pull request? (or --no-merge, if it is already merged)"

# Where this user's SESSION keeps its data, never where this shell says — see
# installed-vs-landed.sh's note and JAN-78. Needed here to read back what is
# currently installed.
# shellcheck source=xdg-session-paths.sh
. "$SELF/xdg-session-paths.sh"
# shellcheck source=install-source-guard.sh
. "$SELF/install-source-guard.sh"
xdg_session_paths_resolve

# --- where are we ------------------------------------------------------------
REPO="$(git rev-parse --show-toplevel 2>/dev/null)" || die "not in a git repository."
cd -- "$REPO"
NAME="$(basename "$(git remote get-url origin 2>/dev/null | sed 's/\.git$//')")"
[ -n "$NAME" ] || die "$REPO has no origin remote."

#: Echo the commit of this repository's installed payload — the OLDEST of them
#: when the repository ships several applications, so that in the collection,
#: where seven payloads are stamped independently and `paint` is routinely
#: newer than its six siblings, the comparison is made against the one that is
#: furthest behind and nothing is missed.
installed_commit_for() { # installed_commit_for <repo>
    local repo="$1" stamp payload commit oldest="" stamp_name="$ISG_STAMP_NAME"
    for stamp in "$XDGS_DATA_HOME"/*/"$stamp_name"; do
        [ -f "$stamp" ] || continue
        payload="$(dirname -- "$stamp")"
        commit="$(install_source_stamp_field "$payload" commit)"
        [ -n "$commit" ] || continue
        git -C "$repo" rev-parse --verify --quiet "$commit^{commit}" >/dev/null 2>&1 || continue
        if [ -z "$oldest" ] ||
           git -C "$repo" merge-base --is-ancestor "$commit" "$oldest" 2>/dev/null; then
            oldest="$commit"
        fi
    done
    [ -n "$oldest" ] && printf '%s\n' "$oldest"
}

# Preconditions, stated rather than worked around. Everything below installs
# FROM this tree, and `install.sh` replaces the whole application rather than
# just the change this branch made to it — so installing from a tree that is
# not `main`, or that has edits in it, puts something other than what landed on
# the machine. That is JAN-368 and it has taken four applications off this
# machine once already. install.sh's own guard would refuse most of it; this
# refuses earlier, where the message can still be useful.
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
[ "$BRANCH" = main ] || die "this checkout is on '$BRANCH', not main. Land from the canonical clone on main — everything below installs from this tree."
DIRT="$(git status --porcelain)"
[ -z "$DIRT" ] || die "this checkout has uncommitted changes:
$(printf '%s\n' "$DIRT" | head -5 | sed 's/^/    /')
Land from a clean tree — an install from this one would stamp a commit onto bytes that are not that commit's."

# --- what are we comparing against -------------------------------------------
# The commit that is INSTALLED, not `origin/main` as it stood a moment ago.
#
# The difference is the whole of the `--no-merge` path. With `--merge` the two
# are usually the same and either works; with `--no-merge` the PR is already
# merged and `origin/main` may already be fetched, so `BEFORE=origin/main`
# makes `BEFORE == AFTER` and this exits "origin/main did not move. Nothing to
# install." about a machine that is thirteen commits behind. Measured on
# JAN-932, on PAGEdesigner, which was exactly that.
#
# It is also the better question in the `--merge` case. "Did this merge touch
# the payload" skips the install when a doc-only PR lands on a `main` that
# already carries uninstalled payload changes; "is the machine missing
# anything installed" does not, and that is the sentence eleven cards have been
# lost in the gap of.
BEFORE="$(installed_commit_for "$REPO")"
[ -n "$BEFORE" ] || die "nothing from $NAME is installed on this machine with an $ISG_STAMP_NAME stamp, so there is no 'before' to compare against. Run ./install.sh once by hand first."
say "installed now: ${BEFORE:0:7}"

if [ "$MERGE" = 1 ]; then
    command -v gh >/dev/null || die "gh is not on PATH."
    read -r STATE MERGEABLE MERGESTATE BASE <<EOF
$(gh pr view "$PR" --repo "janszafranski/$NAME" \
    --json state,mergeable,mergeStateStatus,baseRefName \
    --jq '[.state,.mergeable,.mergeStateStatus,.baseRefName] | @tsv' 2>/dev/null)
EOF
    [ -n "${STATE:-}" ] || die "could not read PR #$PR of janszafranski/$NAME."
    [ "$STATE" = OPEN ] || die "PR #$PR is $STATE, not OPEN."
    [ "$BASE" = main ] || die "PR #$PR is against '$BASE', not main."
    case "$MERGEABLE/$MERGESTATE" in
        MERGEABLE/CLEAN) ;;
        */DIRTY)   die "PR #$PR has conflicts. Rebase it onto main, then land it. Not a question for anyone else." ;;
        */BEHIND)  die "PR #$PR is behind main. Update the branch, then land it." ;;
        */BLOCKED) die "PR #$PR is blocked — a required check is red or still running. Fix the check, then land it." ;;
        *) die "PR #$PR is $MERGEABLE/$MERGESTATE, which is not something to merge." ;;
    esac
    say "PR #$PR of $NAME is MERGEABLE/CLEAN against main."
fi

# --- what would a merge change ------------------------------------------------
# Asked BEFORE the merge when possible, so --dry-run can answer it, and
# re-asked after: the merge commit is what actually landed and a PR can be
# merged by somebody else between these two lines.
#
# The reading of the manifest is in `installed-payload.sh` beside this script,
# shared with `installed-vs-landed.sh`, which asks the same question about a
# different pair of commits. One reader and not two: two readers of one list
# are the same hazard as two lists, and the first time they disagreed here it
# would be a build that was skipped and a card that was closed.
# shellcheck source=installed-payload.sh
. "$SELF/installed-payload.sh"

payload_changes() { installed_payload_changes "$REPO" "$1" "$2"; }

if [ "$DRY" = 1 ]; then
    say "would merge PR #$PR, fast-forward main, then:"
    HEAD_SHA="$(gh pr view "$PR" --repo "janszafranski/$NAME" --json headRefOid --jq .headRefOid 2>/dev/null)"

    # Fetch the head before measuring it. `headRefOid` comes from GitHub and is
    # a commit this clone has no object for until somebody fetches the branch —
    # which the canonical clone, where landing is done, routinely has not.
    # JAN-944 is what that cost: `--dry-run 75` on a graphicartist PR of two
    # files under `app/src` said "nothing it changes reaches an installed
    # build", and one `git fetch` later the same command on the same tree named
    # both files. `--dry-run` is exactly what gets run before deciding whether a
    # merge needs the build lock, so a reassuring wrong answer here is the
    # expensive one.
    #
    # `pull/$PR/head` first: GitHub always serves that ref for an open PR,
    # whereas fetching a bare sha needs `uploadpack.allowReachableSHA1InWant`.
    # Neither updates a local ref — the objects arrive, FETCH_HEAD moves, and
    # nothing this script installs from is touched.
    if [ -n "$HEAD_SHA" ] &&
       ! git rev-parse --verify --quiet "$HEAD_SHA^{commit}" >/dev/null 2>&1; then
        say "fetching the head of #$PR (${HEAD_SHA:0:7}) — this clone does not have it yet"
        git fetch --quiet origin "pull/$PR/head" 2>/dev/null ||
            git fetch --quiet origin "$HEAD_SHA" 2>/dev/null || true
    fi

    # And if it still cannot be measured, say so rather than print a verdict.
    # "No installed path changed" and "I could not read one of these commits"
    # are the same empty output, and only one of them is safe to act on.
    TARGET="${HEAD_SHA:-origin/main}"
    if ! CHANGES="$(payload_changes "$BEFORE" "$TARGET")"; then
        warn "cannot answer that: $REPO has no object for $TARGET, so nothing has been compared against the installed ${BEFORE:0:7}."
        warn "fetch it (git fetch origin pull/${PR:-N}/head) and ask again. This is not 'no reinstall needed'."
        exit 1
    fi
    CHANGES="$(printf '%s\n' "$CHANGES" | sort -u)"
    if [ -n "$CHANGES" ]; then
        printf '   install, because these reach an installed build:\n'
        printf '%s\n' "$CHANGES" | sed 's/^/     /'
    else
        printf '   not install — nothing it changes reaches an installed build.\n'
    fi
    exit 0
fi

# --- merge --------------------------------------------------------------------
if [ "$MERGE" = 1 ]; then
    gh pr merge "$PR" --repo "janszafranski/$NAME" --merge \
        || die "gh pr merge failed for #$PR. Nothing has been installed."
    say "merged #$PR."
fi

git fetch --quiet origin main || die "could not fetch origin/main."
git merge --ff-only origin/main >/dev/null \
    || die "local main would not fast-forward to origin/main. Sort that out first — an install from here would not be what landed."
AFTER="$(git rev-parse origin/main)"

if [ "$BEFORE" = "$AFTER" ]; then
    say "what is installed is already origin/main (${AFTER:0:7}). Nothing to do."
    exit 0
fi
say "installed ${BEFORE:0:7} -> landed ${AFTER:0:7}"

# Both commits are readable here — `installed_commit_for` verified $BEFORE and
# $AFTER is origin/main after a fetch — so this decline should never fire. It is
# checked anyway because the cost of it firing silently is the install being
# skipped, which is the fault this script was written to end.
if ! CHANGES="$(payload_changes "$BEFORE" "$AFTER")"; then
    die "could not compare the installed ${BEFORE:0:7} against the landed ${AFTER:0:7} in $REPO. main has moved and nothing has been installed; do not close the card."
fi
CHANGES="$(printf '%s\n' "$CHANGES" | sort -u)"
if [ -z "$CHANGES" ]; then
    say "nothing that reaches an installed build changed (per $(installed_payload_manifest "$REPO" "$AFTER" || echo 'no manifest in this repository')). No reinstall needed."
    say "landed: $(git log --oneline "$BEFORE..$AFTER" | head -1)"
    exit 0
fi

say "this touches the installed payload:"
printf '%s\n' "$CHANGES" | sed 's/^/     /'

# --- build ----------------------------------------------------------------------
# Each project's own entry point, because each one knows its own targets and
# its own generated files. Never a bare `cmake --build`: on this box that is
# one compiler per core, one `cc1plus` translation unit here was measured at
# 998 MB, and the whole machine has ~7.4 GB to share between every agent run,
# the server and Postgres. Both routes below are capped at 2 and take the same
# machine-wide lock at /var/tmp/paperclip-build.lock (JAN-376, JAN-529).
LOCK="${PAPERCLIP_BUILD_LOCK:-/var/tmp/paperclip-build.lock}"
if [ -x tools/run-app.sh ]; then
    say "building (tools/run-app.sh --check — takes the machine-wide build lock itself)"
    CMAKE_BUILD_PARALLEL_LEVEL=2 PAPERCLIP_BUILD_TMPDIR="${PAPERCLIP_BUILD_TMPDIR:-/var/tmp/paperclip-build-tmp}" \
        tools/run-app.sh --check || die "the build failed. Nothing has been installed; main has moved."
elif [ -f CMakeLists.txt ]; then
    say "building (cmake --build build -j2 under $LOCK)"
    [ -d build ] || cmake -S . -B build || die "cmake configure failed."
    flock "$LOCK" cmake --build build -j2 \
        || die "the build failed. Nothing has been installed; main has moved."
else
    say "no compiled target in this repository; going straight to install."
fi

# --- install ----------------------------------------------------------------------
# With the flags this repository says its installs need, if it says so.
#
# Measured on JAN-932, the hard way, on Jan's live menu. GRAPHICartist's plain
# `./install.sh` installs under the label "just a... GRAPHICartist (Qt
# preview)"; `--replace-draw` installs under the plain name and hides the
# Python build's entry, and that is what has been in force since JAN-164. So a
# bare `./install.sh` is a complete, successful, correct install that silently
# renames the entry in Jan's menu. `install.sh --check` reads the existing
# label back before comparing, precisely so it does not cry wolf about this —
# but the install path does not, because the header's documented way *back*
# from `--replace-draw` is the plain command.
#
# A landing step must not change the label as a side effect of installing. The
# repository is the only thing that knows which flags its installs carry, so it
# says so in `packaging/install-flags`, one per line, beside `installed-paths`
# and read the same way. Absent means none, which is right for pagedesigner and
# for the collection.
INSTALL_FLAGS=()
for candidate in app/packaging/install-flags packaging/install-flags; do
    [ -r "$candidate" ] || continue
    while IFS= read -r flag; do
        case "$flag" in ''|'#'*) continue ;; esac
        INSTALL_FLAGS+=("$flag")
    done < <(sed -e 's/[[:space:]]*$//' "$candidate")
    say "install flags, from $candidate: ${INSTALL_FLAGS[*]-(none)}"
    break
done

[ -x ./install.sh ] || die "no ./install.sh in $REPO, so this cannot finish the landing. Install by hand and say so on the card."
say "installing"
./install.sh ${INSTALL_FLAGS[@]+"${INSTALL_FLAGS[@]}"} \
    || die "install.sh failed. main has moved and Jan's machine has not."

# --- prove it ------------------------------------------------------------------
# The whole point. `install.sh` returning 0 is not the claim being made here —
# the claim is that what Jan runs is now what landed, and that is a different
# sentence, which is what nine of these eleven cards got wrong.
say "checking"
[ -x "$SELF/installed-vs-landed.sh" ] || \
    die "installed-vs-landed.sh is not beside this script, so nothing has checked the result."

# This project only. A neighbouring project nobody has installed for a
# fortnight is a real finding and its own card; it is not a reason to call this
# landing incomplete, and a landing step that fails on somebody else's drift is
# one people stop running.
"$SELF/installed-vs-landed.sh" --repo "$REPO" --no-fetch \
    || die "landed, built and installed, and what is installed is still not what landed. Do not close the card."
say "landed and installed: ${AFTER:0:7} is what Jan runs."

# And the rest of the machine, as a note. Free, now that we are here, and it is
# the only moment in the day when somebody is definitely reading.
if ! REST="$("$SELF/installed-vs-landed.sh" --no-fetch 2>&1)"; then
    printf '\n'
    warn "while you are here — other applications on this machine are not what landed:"
    printf '%s\n' "$REST" | sed -n 's/^  - /     - /p' >&2
fi
