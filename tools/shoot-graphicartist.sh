#!/usr/bin/env bash
# shoot-graphicartist.sh — re-take the three screenshots docs/ serves of the
# NATIVE GRAPHICartist, which is a different program in a different repository.
#
#   tools/shoot-graphicartist.sh                  # into docs/assets/
#   tools/shoot-graphicartist.sh --out DIR        # somewhere else, to look first
#   tools/shoot-graphicartist.sh --repo DIR       # which checkout to shoot
#   tools/shoot-graphicartist.sh --only shot-draw-canvas.png   # repeatable
#   tools/shoot-graphicartist.sh --list
#
# What this shoots, and why it is not in shoot-site.sh
# ----------------------------------------------------
# `docs/assets/shot-draw-{illustration,canvas,stencils}.png` are the Qt rebuild
# in `janszafranski/graphicartist`, not `apps/draw` in this repo. Same window,
# different program, and it is settled by reading the committed frames rather
# than by the filename:
#
#            | the rebuild (what the shots show)        | apps/draw
#   menu bar | File Edit View Insert Format Tools …     | File Edit Text Picture …
#   left     | Stencils, with a Frames category         | Gallery — QuickShapes
#   right    | three stacks, Stencils and Arrange in    | one Colour pod
#   status   | Pointer — nothing selected · 155.2,      | Select: click an object…
#            | 188.2 mm · 1 object(s) · Layer 1 · 1/1   |
#
# So they need that repository's build, and `tools/shoot-site.sh` says so and
# leaves them alone. This is the file it points at (JAN-573).
#
# Why NOT tools/shoot-on-session.sh, which is the obvious answer
# ---------------------------------------------------------------
# Two reasons, and the second is the one that decides it.
#
# 1. Every shot that script takes ends in `kill "$APP_PID"`. Its header reasons
#    the containment question through for the seven apps here and concludes
#    that the config farm is the whole of it, because none of them writes an
#    autosave. That is correct here and FALSE for GRAPHICartist, which has one
#    (`app/src/io/Recovery.h`): a snapshot left behind means a crash, so a kill
#    leaves work under Jan's data root and the next launch he does opens on a
#    recovery modal. The `recovery-agentlitter-20261212/` quarantine folder
#    beside PAGEdesigner's is what that looks like when it happens.
#
#    That part is answerable — see the containment block below, which turns out
#    not to need a farm at all. It is reason 2 that is structural.
#
# 2. **The Stencils frame cannot be reached from the command line.** The
#    caption on it names the Frames category, and the category is
#    `Panels::m_stencilCategory` — "panel state, not document state", set only
#    from the combo box's own signal and written to no file. There is no
#    preference to seed and no flag to pass; `--panel` raises a panel and stops
#    there. The lifted oval is a second thing in the same position: it is the
#    result of a click in the gallery and a click on the Lift Stencil chip.
#
#    `--click` is the tool shoot-on-session.sh has for that. When this was
#    written it was also the one thing in that file documented as reproducibly
#    unsafe here, summoning Jan's `quickshell:sidebarLeft` onto the headless
#    output. JAN-551 found the cause — the pointer was aimed with `ydotool
#    mousemove --absolute`, which transits his top-left hover corner — and
#    fixed it, so that is no longer a reason to avoid it. It does not change
#    the decision below, which never rested on it.
#
# The application already drives that state itself, in a test that asserts it:
# `ShellTest::theStencilsPanelPutsACardOnThePageAndLiftsIt`. With
# `GRAPHICARTIST_SHOT_DIR` set the suite photographs the states it drives, which
# is `tools/run-app.sh --shots DIR` in that repository. So the frame is taken by
# the harness that already proves the state is real, instead of by a tool
# re-creating it blind through a pointer.
#
# Offscreen is right here for the same reason it is wrong there. shoot-on-
# session.sh exists because `QT_QPA_PLATFORM=offscreen` cannot REFUSE a window
# position, so it cannot answer a placement question. None of these three is a
# placement question — there is no dialog in any of them. They are pictures of
# one window's contents, and `window.grab()` is exact in shape and colour.
#
# Containment, which is then almost nothing
# ------------------------------------------
# GRAPHICartist takes its two write roots from the environment:
# `GRAPHICARTIST_CONFIG_DIR` (preferences, recents, session, workspaces,
# templates) and `GRAPHICARTIST_RECOVERY_DIR` (`Recovery::directory()`). Both
# are pointed inside a scratch directory here, so the symlink farm shoot-site.sh
# needs for the Python apps has nothing to do — there is a supported override
# where that file had to shadow a directory.
#
# And nothing is killed: `--screenshot` ends in `app.quit()` and the suite exits
# normally, so each run deletes its own snapshots on the way out, which is the
# clean-exit half of the Recovery.h contract.
#
# Verified by measurement rather than by reading the above, on 2026-12-13
# against ae68192: `find` over `~/.local/share/just a... GRAPHICartist` before
# and after, byte-for-byte identical including mtimes (`recovery/` still empty,
# still 6 Dec 10:04), and `~/.config-ii/just a... GRAPHICartist/…/workspaces.json`
# untouched. The only `workspaces.json` the run wrote was the scratch one.
# Re-do that check if you change what is launched here.
#
# Provenance
# ----------
# JAN-537 wants to be able to say which app commit a shot came from, and a
# version string does not answer it: `--version` reports `2.612-01`, which is
# also `origin/main`'s VERSION file and so names no commit. This script answers
# it from the checkout instead — it refuses a dirty tree, refuses a binary older
# than any tracked source under it, and prints the commit and the binary's
# sha256 it actually shot with. Put that commit in the commit message.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# file | how it is taken. `cli:` is the binary's own --screenshot with those
# arguments; `suite:` is the frame of that name out of the test suite's shot
# directory.
#
# The second column of each row is the site's own figcaption, which the
# replacement has to keep true -- see build-site.py's `gallery=` entries for
# `draw`.
#
#   shot-draw-illustration.png  "a gradient-filled star and circle, a Bezier
#                               spiral, text running along a curve and flowing
#                               frame text ... Colour, Brushes and Layers"
#                               -> --sample is that drawing, eleven objects,
#                                  and Colour/Brushes/Layers are the three
#                                  stacks a fresh window opens on.
#   shot-draw-canvas.png        "a fresh canvas ... rulers, the tool palette
#                               down the left"
#                               -> an empty page. --tool node is kept from the
#                                  frame committed on 2 Dec.
#   shot-draw-stencils.png      "the Stencils panel open on a set of frame
#                               shapes, with the Transparency and Arrange
#                               studio tabs"
#                               -> all three tabs are up in `81-stencil-lifted`,
#                                  which is why the WHOLE suite runs and not
#                                  just the stencils case. Transparency and
#                                  Arrange are raised by earlier cases and the
#                                  dock keeps them; running the one case alone
#                                  gives Colour and Layers, and the caption is
#                                  then wrong in two of its three clauses.
#
# All three are dark, and that is a decision rather than a default: JAN-573
# kept the 2 Dec mix of one dark window and two light ones, and the Staff
# Manager settled it the other way on JAN-451 (2026-12-13) -- nine of the ten
# shots the site serves follow Jan's own dark scheme, and this page was the
# last inconsistency. Jan can have the mix back by putting `--theme light` on
# the first row and dropping GRAPHICARTIST_SHOT_THEME from ga() below.
#
# `dark` and not `desktop`: offscreen there is no platform theme to follow, so
# "the desktop" is Qt's own light palette and `--theme desktop` photographs
# #efefef. The native build maps its Desktop colours from QGuiApplication's
# palette and not from scheme.json (SuiteTheme.h, measured on JAN-256), so dark
# here is #1f242a -- the shipped dark set -- and cannot be the Python suite's
# #0d0d0d. That difference is by design; do not chase it.
SHOTS="
shot-draw-illustration.png  cli:--sample --theme dark
shot-draw-canvas.png        cli:--theme dark --tool node
shot-draw-stencils.png      suite:81-stencil-lifted
"

REPO="${GRAPHICARTIST_REPO:-/home/jan/src/graphicartist}"
OUT_DIR="$here/docs/assets"
ONLY=()
LIST=""
while [ $# -gt 0 ]; do
    case "$1" in
        --repo) REPO="$2"; shift 2 ;;
        --out)  OUT_DIR="$2"; shift 2 ;;
        --only) ONLY+=("$2"); shift 2 ;;
        --list) LIST=1; shift ;;
        -h|--help) sed -n '2,9p' "${BASH_SOURCE[0]}"; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done

wanted() {  # wanted <file>
    [ ${#ONLY[@]} -gt 0 ] || return 0
    local name
    for name in "${ONLY[@]}"; do [ "$name" = "$1" ] && return 0; done
    return 1
}

if [ -n "$LIST" ]; then
    printf '%-28s %s\n' FILE HOW
    while read -r file how; do
        [ -n "$file" ] || continue
        printf '%-28s %s\n' "$file" "$how"
    done <<<"$(awk 'NF' <<<"$SHOTS")"
    exit 0
fi

# --- the checkout, and whether it can be named ---------------------------------
[ -d "$REPO/.git" ] || [ -f "$REPO/.git" ] || {
    echo "not a GRAPHICartist checkout: $REPO" >&2
    echo "Pass --repo, or set GRAPHICARTIST_REPO." >&2
    exit 2
}
BIN="$REPO/app/build/graphicartist"
SUITE="$REPO/app/build/tst_shell"

dirty=$(git -C "$REPO" status --porcelain)
if [ -n "$dirty" ]; then
    echo "REFUSING TO SHOOT: $REPO has uncommitted changes, so the shot could not" >&2
    echo "be attributed to a commit. That is the whole reason this script exists." >&2
    printf '%s\n' "$dirty" | sed 's/^/    /' >&2
    exit 3
fi
COMMIT=$(git -C "$REPO" rev-parse HEAD)
echo "checkout: $REPO"
echo "commit:   $COMMIT  $(git -C "$REPO" log -1 --format='%s')"

# A build older than its own sources would be photographed happily and
# attributed to the commit above, which is exactly the lie this script is for.
# So: is anything the build reads newer than the build?
#
# One `find` over the source directories, not `git ls-files | xargs find`. The
# tree is already known clean, so the two sets agree -- and the pipeline form
# exits 123 through `pipefail` the moment xargs' last `find` returns non-zero,
# which it does for an unreadable path, taking the refusal message with it and
# leaving a bare exit code. Measured, which is why this is a comment and not a
# pipeline. `build` is pruned because it is where the answer is.
#
# `sed -n 1,5p` and not `head -5`, for a second reason in the same family: head
# closes the pipe on the fifth line, find dies of SIGPIPE, and `pipefail` turns
# that into a 141 that `set -e` acts on -- so the script would exit silently in
# exactly the case the refusal below is written for. sed reads to the end.
#
# "Its own sources", per binary and not per repository. The application is not
# built from `app/tests`, so an edit to tst_shell.cpp leaves `graphicartist`
# older than a file it does not read -- and the commit's application sources are
# unchanged, so the shot it takes IS of that commit. Refusing there is a false
# alarm, and the tempting way past a false alarm is to touch a file until the
# guard stops talking, which is the one thing this check exists to prevent.
# Measured on JAN-451, which landed a change to tst_shell.cpp and nothing else.
# The suite keeps the wider set: it is built from both.
newer_than() {  # newer_than <file> [find-prune-expr...] -- up to five newer sources
    local what="$1"; shift
    local all
    all=$( (cd "$REPO" && find app spec assets CMakeLists.txt \
            -name build -prune "$@" -o -type f -newer "$what" -print) 2>/dev/null ) || true
    printf '%s\n' "$all" | sed -n '1,5p'
}
require_fresh() {  # require_fresh <binary> [find-prune-expr...]
    local what="$1"; shift
    [ -x "$what" ] || {
        echo "no such binary: $what" >&2
        echo "Build it first:  cd $REPO && tools/run-app.sh --check" >&2
        exit 2
    }
    local stale
    stale=$(newer_than "$what" "$@")
    if [ -n "$stale" ]; then
        echo "REFUSING TO SHOOT: $(basename "$what") is older than its own sources:" >&2
        printf '%s\n' "$stale" | sed 's/^/    /' >&2
        echo "Rebuild, or the shot would be attributed to $COMMIT without being of it." >&2
        exit 3
    fi
}
require_fresh "$BIN" -o -path app/tests -prune
require_fresh "$SUITE"
echo "binary:   $BIN"
echo "          sha256 $(sha256sum "$BIN" | cut -c1-16)…  $("$BIN" --version)"

mkdir -p "$OUT_DIR"
WORK=$(mktemp -d "${TMPDIR:-/tmp}/shoot-graphicartist.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/config" "$WORK/recovery" "$WORK/data" "$WORK/shots"

# HOME as well as the two overrides. Not for the application's sake -- it reads
# neither write root out of it once those are set -- but so that a future
# addition here which does read $HOME lands in the scratch directory rather than
# in Jan's, and is noticed by the before/after check instead of by Jan.
#
# QT_QPA_PLATFORM=offscreen, so no window is ever mapped: this script cannot put
# anything on a screen he is looking at, by construction rather than by a check.
#
# GRAPHICARTIST_SHOT_DIR is what makes the suite photograph the states it drives
# (`shot()` in app/tests/tst_shell.cpp returns immediately when it is unset, so
# the suite is otherwise pure). Set for both binaries because the application
# does not read it, and a `suite:` row that silently wrote nowhere is a worse
# failure than one extra variable -- which is how this was found.
#
# GRAPHICARTIST_SHOT_THEME is the scheme those frames are taken in, and it is
# the suite's counterpart to the `--theme` on the `cli:` rows: a `suite:` frame
# has no command line to put it on, because the suite's own initTestCase()
# starts on §3.9's Desktop default. Read only by the suite -- the application
# ignores it, and `--theme` on a `cli:` row would win anyway.
ga() {  # ga <binary> <args...>
    local what="$1"; shift
    env HOME="$WORK" \
        XDG_CONFIG_HOME="$WORK/config" \
        XDG_DATA_HOME="$WORK/data" \
        GRAPHICARTIST_CONFIG_DIR="$WORK/config/graphicartist" \
        GRAPHICARTIST_RECOVERY_DIR="$WORK/recovery" \
        GRAPHICARTIST_SHOT_DIR="$WORK/shots" \
        GRAPHICARTIST_SHOT_THEME=dark \
        QT_QPA_PLATFORM=offscreen \
        "$what" "$@"
}

# The suite is run at most once, however many `suite:` rows ask for it: it is
# 196 cases and about 75 s, and it writes all 130 frames every time.
suite_shots=""
run_suite() {
    [ -z "$suite_shots" ] || return 0
    echo
    echo "=============== the test suite, for the frames it photographs"
    # Not bounded by a `timeout` here on purpose: the suite has its own
    # stray-modal watchdog, and a bound short enough to be useful would be
    # shorter than the suite on a loaded box. Run it under the machine's build
    # guard if you want one -- it is a compile-class job and takes the same lock.
    ga "$SUITE" >"$WORK/suite.log" 2>&1 || {
        echo "the suite failed; its output is in $WORK/suite.log" >&2
        tail -20 "$WORK/suite.log" >&2
        return 1
    }
    # The case count, not the last line -- the last line is "Finished testing"
    # and says nothing. A `suite:` frame is only worth having because the cases
    # around it asserted the state is real, so print how many of them ran.
    grep -m1 '^Totals:' "$WORK/suite.log" || true
    suite_shots="$WORK/shots"
}

rc=0
while read -r file how; do
    [ -n "$file" ] || continue
    wanted "$file" || continue
    case "$how" in
        cli:*)
            # shellcheck disable=SC2086 -- the row's arguments are a deliberate split
            set -- ${how#cli:}
            echo
            echo "=============== $file  ($*)"
            ga "$BIN" "$@" --screenshot "$OUT_DIR/$file" || { rc=1; continue; }
            ;;
        suite:*)
            run_suite || { rc=1; continue; }
            frame="$suite_shots/${how#suite:}.png"
            [ -f "$frame" ] || {
                echo "the suite wrote no ${how#suite:}.png" >&2
                rc=1; continue
            }
            cp -f "$frame" "$OUT_DIR/$file"
            echo "=============== $file  (${how#suite:} from the suite)"
            ;;
        *) echo "unknown recipe for $file: $how" >&2; rc=1; continue ;;
    esac
    python3 - "$OUT_DIR/$file" <<'PY'
import struct, sys
d = open(sys.argv[1], 'rb').read(24)
print("  wrote %s — %dx%d PNG" % (sys.argv[1].rsplit('/', 1)[-1],
                                  *struct.unpack('>II', d[16:24]))
      if d[:8] == b'\x89PNG\r\n\x1a\n' else "  NOT A PNG")
PY
done <<<"$(awk 'NF' <<<"$SHOTS")"

echo
# Said every run, not only when something looks wrong. The claim this script
# makes about Jan's data root is the kind that stays true right up until it
# quietly does not, and a line nobody reads is still a line in the log of the
# run that broke it.
echo "nothing was written under \$HOME: everything the application wrote is in $WORK"
echo "shot from $COMMIT"
if [ "$rc" -ne 0 ]; then
    echo "at least one shot failed; the files above it are the only ones written." >&2
fi
exit $rc
