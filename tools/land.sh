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
# In a repository that ships several applications it asks and answers that
# question per application, against that application's own manifest, its own
# stamp and its own installer, and installs only the ones whose payload the gap
# changed. See "one application or seven" below; that is JAN-951.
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
#:
#: In a multi-application repository every DECISION below is now made per
#: application against that application's own stamp, so this is the headline
#: and the "is anything of this installed at all" test, not the comparison.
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

# --- one application or seven -------------------------------------------------
# Everything below works on UNITS: the things in this repository that have a
# manifest, an installer and an installed commit of their own.
#
#   a single-application repository   one unit with no name. The manifest at
#                                     `app/packaging/installed-paths` or
#                                     `packaging/installed-paths`, the
#                                     installer at `./install.sh`. graphicartist
#                                     and pagedesigner, which this script was
#                                     written against and is correct for.
#   the collection                    one unit per `apps/<id>`, each with its
#                                     own `packaging/installed-paths` (JAN-913),
#                                     its own `install.sh` and its own stamp.
#
# This is JAN-951. `land.sh` asked `installed_payload_changes` with no `<app>`,
# so in the one repository that holds seven manifests it found none of them, and
# the documented conservative fallback echoed the whole diff — `docs/sitemap.xml`
# and `tools/test-install-guard.sh` among 52 paths on `--dry-run 167`. It then
# died on `[ -x ./install.sh ]`, which has never existed here: installing in the
# collection is `apps/<id>/install.sh`, seven of them. So every collection merge
# that touched a payload stopped at that line, and on 22 December 2026 `draw`,
# `pagecreator` and `webcreator` were on Jan's machine without `draw.py`,
# `pagecreator.py` and four WEBcreator files that had landed.

#: Echo the applications this repository ships at <commit> — the directories
#: under `apps/` that carry their own manifest. Nothing at all for a repository
#: that keeps one manifest at the top.
#:
#: Read out of the commit and not off disk, for the reason
#: `installed_payload_changes` reads the manifest out of the commit: this clone
#: is routinely shared with another run's worktree, and a landing that installed
#: an application because somebody else had left a directory for it lying around
#: would be the worst kind of wrong here.
payload_apps() { # payload_apps <commit>
    git -C "$REPO" ls-tree -r --name-only "$1" -- apps 2>/dev/null |
        sed -n 's|^apps/\([^/]*\)/packaging/installed-paths$|\1|p' |
        LC_ALL=C sort -u
}

#: Fill UNITS from <commit>: one entry per application, or a single empty entry
#: meaning "this repository, as a whole".
resolve_units() { # resolve_units <commit>
    local unit
    UNITS=()
    while IFS= read -r unit; do
        [ -n "$unit" ] && UNITS+=("$unit")
    done < <(payload_apps "$1")
    [ "${#UNITS[@]}" -gt 0 ] || UNITS=("")
}

#: Set FROM to the commit <unit>'s payload is installed from and return 0; or
#: set FROM_NOTE to why there is no answer, and return 1.
#:
#: Per application the stamp is `$XDGS_DATA_HOME/<app>/$ISG_STAMP_NAME`.
#: `installed-vs-landed.sh` reads the same file and takes the application's id
#: from that directory's name, which is what makes `<app>` here, `apps/<app>` in
#: the repository and the payload directory on the machine one name.
#:
#: Two ways to have no answer and they are not the same sentence: an application
#: nobody has installed, and one installed from a commit this clone does not
#: have — `paint` was exactly the second on the run that produced the sweep. Both
#: mean this landing leaves it alone; only one of them means it is not there.
unit_before() { # unit_before <unit>
    FROM=""
    FROM_NOTE=""
    [ -n "$1" ] || { FROM="$BEFORE"; return 0; }
    FROM="$(install_source_stamp_field "$XDGS_DATA_HOME/$1" commit)"
    if [ -z "$FROM" ]; then
        FROM_NOTE="nothing of it is installed with an $ISG_STAMP_NAME stamp, so there is no 'before' to compare against"
        return 1
    fi
    if ! git -C "$REPO" rev-parse --verify --quiet "$FROM^{commit}" >/dev/null 2>&1; then
        FROM_NOTE="it is installed from ${FROM:0:7}, which is not a commit in $REPO — never pushed, or the clone it came from is gone — so there is nothing to compare it against"
        FROM=""
        return 1
    fi
    return 0
}

#: Echo <unit>'s installer, as a path to run from $REPO.
unit_installer() { # unit_installer <unit>
    if [ -n "$1" ]; then printf './apps/%s/install.sh\n' "$1"; else printf './install.sh\n'; fi
}

#: Echo where <unit> would say which flags its installs carry, best first.
unit_flag_files() { # unit_flag_files <unit>
    if [ -n "$1" ]; then printf 'apps/%s/packaging/install-flags\n' "$1"
    else printf 'app/packaging/install-flags\npackaging/install-flags\n'; fi
}

#: Echo "<unit>: " for an application, nothing for a whole repository, so that
#: every line below reads as one sentence in both shapes.
unit_prefix() { # unit_prefix <unit>
    [ -n "$1" ] && printf '%s: ' "$1"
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

payload_changes() { installed_payload_changes "$REPO" "$1" "$2" "${3-}"; }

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
    resolve_units "$TARGET"
    for unit in "${UNITS[@]}"; do
        if ! unit_before "$unit"; then
            printf '   not install%s — %s.\n' "${unit:+ $unit}" "$FROM_NOTE"
            continue
        fi
        if ! CHANGES="$(payload_changes "$FROM" "$TARGET" "$unit")"; then
            warn "cannot answer that: $REPO has no object for $TARGET, so nothing has been compared against the installed ${FROM:0:7}."
            warn "fetch it (git fetch origin pull/${PR:-N}/head) and ask again. This is not 'no reinstall needed'."
            exit 1
        fi
        CHANGES="$(printf '%s\n' "$CHANGES" | sort -u)"
        if [ -n "$CHANGES" ]; then
            printf '   install%s, because these reach an installed build:\n' "${unit:+ $unit}"
            printf '%s\n' "$CHANGES" | sed 's/^/     /'
        else
            printf '   not install%s — nothing it changes reaches an installed build.\n' "${unit:+ $unit}"
        fi
    done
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

# --- what has to be installed, and of what ------------------------------------
# One pass over the units, asked and answered before anything is installed, so
# that a repository which cannot finish the landing says so while the machine is
# still untouched rather than half way through its seven applications.
resolve_units "$AFTER"
INSTALL_UNITS=()
for unit in "${UNITS[@]}"; do
    # No usable 'before', so there is no gap for this landing to close. Not
    # fatal, and not something to install either: the sweep at the end reads
    # stamps and would not mention it, and a landing that decided on its own to
    # put a never-installed application into Jan's menu would be making a
    # different decision from the one it was asked for.
    if ! unit_before "$unit"; then
        warn "$(unit_prefix "$unit")$FROM_NOTE. This landing is leaving it alone."
        continue
    fi

    # Both commits are readable here — `unit_before` verified $FROM and $AFTER
    # is origin/main after a fetch — so this decline should never fire. It is
    # checked anyway because the cost of it firing silently is the install being
    # skipped, which is the fault this script was written to end.
    if ! CHANGES="$(payload_changes "$FROM" "$AFTER" "$unit")"; then
        die "could not compare the installed ${FROM:0:7} against the landed ${AFTER:0:7} in $REPO. main has moved and nothing has been installed; do not close the card."
    fi
    CHANGES="$(printf '%s\n' "$CHANGES" | sort -u)"
    if [ -z "$CHANGES" ]; then
        say "$(unit_prefix "$unit")nothing that reaches an installed build changed (per $(installed_payload_manifest "$REPO" "$AFTER" "$unit" || echo 'no manifest in this repository')). No reinstall needed."
        continue
    fi

    # Installed from something `main` does not carry. Installing `main` over it
    # takes that work off the machine, which is JAN-407's shape and has happened
    # to Jan twice, so it is said out loud and left alone — the sweep at the end
    # reports it as AHEAD or DIVERGED, which is the right card and not this one.
    if ! git merge-base --is-ancestor "$FROM" "$AFTER" 2>/dev/null; then
        warn "$(unit_prefix "$unit")installed ${FROM:0:7}, which is not an ancestor of the landed ${AFTER:0:7} — that work is on Jan's machine and not on main. Land it; this will NOT install main over it."
        continue
    fi

    say "$(unit_prefix "$unit")this touches the installed payload:"
    printf '%s\n' "$CHANGES" | sed 's/^/     /'

    # Checked here and not at the install itself, so that a missing installer
    # stops the landing with nothing installed instead of with three of seven
    # applications done.
    INSTALLER="$(unit_installer "$unit")"
    [ -x "$INSTALLER" ] || die "no $INSTALLER in $REPO, so this cannot finish the landing. Install by hand and say so on the card."
    INSTALL_UNITS+=("$unit")
done

if [ "${#INSTALL_UNITS[@]}" -eq 0 ]; then
    say "landed: $(git log --oneline "$BEFORE..$AFTER" | head -1)"
    exit 0
fi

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
# and read the same way — and so, per application, in
# `apps/<id>/packaging/install-flags`, beside that application's own manifest.
# Absent means none, which is right for pagedesigner and for all seven of the
# collection's applications today.
for unit in "${INSTALL_UNITS[@]}"; do
    INSTALL_FLAGS=()
    while IFS= read -r candidate; do
        [ -r "$candidate" ] || continue
        while IFS= read -r flag; do
            case "$flag" in ''|'#'*) continue ;; esac
            INSTALL_FLAGS+=("$flag")
        done < <(sed -e 's/[[:space:]]*$//' "$candidate")
        say "install flags, from $candidate: ${INSTALL_FLAGS[*]-(none)}"
        break
    done < <(unit_flag_files "$unit")

    INSTALLER="$(unit_installer "$unit")"
    say "installing${unit:+ $unit}"
    "$INSTALLER" ${INSTALL_FLAGS[@]+"${INSTALL_FLAGS[@]}"} \
        || die "$INSTALLER failed. main has moved and Jan's machine has not."
done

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
