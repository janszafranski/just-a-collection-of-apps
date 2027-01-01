#!/usr/bin/env bash
# shoot-site.sh — re-take every screenshot docs/ actually serves, in one run.
#
#   tools/shoot-site.sh                 # shoot the lot to where each one belongs
#   tools/shoot-site.sh --out DIR       # all four into one directory, to diff
#   tools/shoot-site.sh --only shot-movie.png [--only ...]
#   tools/shoot-site.sh --list          # what it would shoot, and where it lands
#
# Three of the four land in docs/assets/ and `screenshot.png` lands in
# apps/webcreator/assets/, because build-site.py copies that one over docs/ on
# every run and a shot written there does not survive it. Run build-site.py
# after this to publish it. "Where each shot lands" below is the long version.
#
# Why this exists, and why it is a script rather than a procedure
# ---------------------------------------------------------------
# JAN-537 asked for the site's screenshots to be refreshed after the JAN-535
# chrome rollout. The set that was there had been taken by hand over five weeks
# -- `git log` dates the nine files across 23 Nov to 2 Dec -- and it showed:
# `shot-movie.png` was captioned "the Media bin on the left" over a bin that was
# empty, and `shot-page-start.png` was captioned "start from a paper size" over
# an assistant that offers designs. A set shot one file at a time drifts from
# its own captions, which is the thing this file is against.
#
# It is the only honest way to meet the card's "one consistent look" as well:
# every shot here comes out of one run, against one installed build, on one
# scheme.
#
# What it needs
# -------------
# `tools/shoot-on-session.sh`, which opens a headless Hyprland output on Jan's
# live session and photographs a window there without putting anything on a
# screen he is looking at. Read its header before changing anything here; the
# three facts about his compositor and the two about misleading output are all
# in it. It was PR #32 and unmerged when this was written; it rode onto main
# with PR #34 on 2026-12-13 and now sits beside this file. The check below is
# kept for a checkout that predates that, and says what to do rather than
# failing obscurely.
#
# The HOME farm, which is the part that is easy to get wrong
# ----------------------------------------------------------
# `shoot-on-session.sh` launches with the SESSION's $HOME, because these apps
# read their theme through `os.path.expanduser('~')` and a sandbox home
# photographs a desktop nobody has. Correct, and it has a consequence this
# script has to answer: three of these apps WRITE under that home while being
# photographed.
#
#   movie.py   `_justapps_recent()` on open        -> ~/.local/share/justapps/recents.json
#   movie.py   `_sample_dir()` on first launch     -> ~/.local/share/justapps/movie-sample-media/
#   paint.py   the same recents list on open
#
# and `collectionofapps` READS all of it: its Recent list is that file and its
# file list is a scan of ~/Documents/just a... and ~/Pictures/just a..., so a
# shot of the launcher is a photograph of Jan's own documents. One of his
# filenames is not something to publish on a marketing page, and that is reason
# enough on its own; the recents writes are the other half.
#
# So the launched app gets a $HOME that is a SYMLINK FARM: every entry of his
# home is linked through, except the three directories on the path to the
# document world, which are rebuilt as farms of their own down to
# `justapps/recents.json` and the two `just a...` folders. Qt, fontconfig, the
# caelestia scheme and `justapps/theme.json` are all reached through the links,
# so the window is painted and typeset exactly as his own launch paints it.
# Nothing in this script writes inside /home/jan.
#
# `shoot-on-session.sh` sets HOME itself, so the farm is applied by `--bin`
# pointing at a generated wrapper that re-exports HOME and `exec`s the installed
# launcher. `exec`, so the pid the shooter waits on and frames by is the
# application's own.
#
# What it does not shoot
# ----------------------
# `docs/assets/shot-draw-*.png` are the NATIVE GRAPHICartist (the Qt rebuild in
# janszafranski/graphicartist), not `apps/draw`. Same window, different program:
# the rebuild's menu bar is File/Edit/View/Insert/Format/Tools/Arrange/Window
# and it has the Stencils panel the caption names, which `apps/draw` does not.
# They need that repository's build, so they are `tools/shoot-graphicartist.sh`
# and JAN-573, not this file. (This line said JAN-553 until 2026-12-13, which is
# the platform card about the watchdog staleness gate and has nothing to do with
# any of it.) That script does not launch on his session at all -- read its
# header for why offscreen is the right answer there and the wrong one here.
#
# `docs/assets/shot-page.png` and `shot-page-start.png` left this table on
# 2026-12-14 for the same reason, one card later. They were taken from
# `pagecreator` here, and the gap had grown wider than the drawing app's: the
# rebuild's menu bar is File/Edit/View/Insert/Format/Table/Text/Tools/Arrange/
# Window, it follows Jan's dark scheme, and since JAN-476 it carries ONE toolbar
# row of icons where the Python build has two rows of word buttons. So the site's
# PAGEdesigner page was photographing an application nobody's menu opens, and
# none of the JAN-509/511/464/465/541/476/596 restyle was visible anywhere on the
# site. Jan settled it on JAN-596 -- the rebuild, and the page's copy to match.
# They are `tools/shoot-pagedesigner.sh` now.
#
# `docs/assets/chooser.png` is the tenth picture the site serves and it is not
# in the table either, because it is not a window: it is WEBcreator's Startup
# Assistant grabbed off-screen by `tools/build-site.py` itself (`grab_chooser`),
# which rewrites it on every build. Shooting it here would last until the next
# `build-site.py` run and no longer, so the fix for it went there instead --
# JAN-451, which is also where the reason it was a light Fusion dialog until
# 2026-12-13 is written down.
#
# Five more `shot-*.png` sat in docs/assets/ that no page referenced at all
# (`shot-draw.png`, `-brush`, `-export`, `-moon`, `shot-quickshapes.png`). They
# were deliberately not deleted here; JAN-451 removed them, because they were
# pre-restyle pictures of these apps still being served under the project's own
# URLs after every shot that a page does reference had been retaken.
#
# Where each shot lands, and why one of them is not in docs/
# -----------------------------------------------------------
# Three of these four go straight into `docs/assets/`, which is the directory
# the site serves and the end of the line for them: nothing copies over them,
# so what this script writes is what GitHub Pages publishes.
#
# `screenshot.png` is the exception and it has to be. `build-site.py`'s `main()`
# copies `apps/webcreator/assets/screenshot.png` over `docs/assets/screenshot.png`
# on EVERY run, so a shot written into docs/ survived exactly until the next
# build and then went back to the app's copy -- with no error and nothing red,
# which is the whole of JAN-967. It had never bitten, because the two copies were
# identical to the byte (`f796c17c...`) when the card was raised; it was waiting
# for the next person to re-shoot.
#
# Of the two ways round that, the app's copy is canonical and this script writes
# THERE. Not because docs/ matters less, but because `apps/webcreator/assets/
# screenshot.png` is the picture the project's own README puts at the top of the
# page (`README.md:5`) and the app's README repeats (`apps/webcreator/README.md:8`),
# and those two read the file from the repository, not from the site. Make docs/
# canonical instead and a re-shoot freshens the published page while leaving both
# READMEs showing last month's window. One source, one copy, one direction.
#
# So the order is: shoot, then `tools/build-site.py` to propagate. Forget the
# second step and `tools/check-site-fresh.py` says so -- it re-runs the generator
# over a copy of docs/ and compares, and that copy comes from the real
# `apps/webcreator/assets/`, so a freshened app asset and a stale docs/ one is a
# failure with a filename on it. The silent direction is the one that was
# removed. `tools/check-shot-coverage.py` holds the rule itself: every cap a
# shooter writes must be the HEAD of build-site.py's copy chain, never a
# destination in it.
#
# `dir:` in the table below is how a row says this. No `dir:` means
# `docs/assets/`.
#
# Is a committed shot stale? Diff it
# ----------------------------------
# These four files are REPRODUCIBLE: shoot into a scratch directory and compare
# the bytes. Equal means the committed shot is current; different means the app
# changed and the file needs replacing. That is the whole test --
#
#     tools/shoot-site.sh --out /tmp/fresh
#     for f in shot-hub.png shot-paint.png shot-movie.png; do
#         cmp -s "docs/assets/$f" "/tmp/fresh/$f" && echo "$f current" || echo "$f STALE"
#     done
#     cmp -s apps/webcreator/assets/screenshot.png /tmp/fresh/screenshot.png \
#         && echo "screenshot.png current" || echo "screenshot.png STALE"
#
# -- `screenshot.png` compared against the app's copy and not docs/, for the
# reason in the section above. `--out` deliberately overrides `dir:` and puts
# the whole set in one directory, because a diff wants them in one place; it is
# the committed side of the comparison that moves, not the fresh side.
#
# -- and it was worth nothing until JAN-837, because every file differed on
# every run forever. Three causes, all in `shoot-on-session.sh`'s header now:
# `decoration:dim_inactive` caught mid-animation, a stale compositor buffer
# inside the rounded corners, and an unseeded ffmpeg clip. JAN-704 had to decide
# staleness from `git log` on the matching `apps/` directory instead; it does
# not any more.
#
# One caveat, measured, and it is not hypothetical:
#
#   * the pointer, the scheme and the installed build are all the SESSION's. A
#     diff run against a different build is answering a different question, so
#     reinstall first if you are asking whether docs/ matches main.
#
# `screenshot.png` carried a second caveat until JAN-865 -- WEBcreator's Assets
# panel header rendered 3px taller in about one run in six, which shifted every
# thumbnail below it, so a lone "STALE" on that one file had to be shot twice
# before it was believed. It was a bistable layout in the app and not a shooter
# fault: `_hscroll_row()` left the row's height to QScrollArea, whose
# minimumSizeHint() is two scroll bars' sizeHint added together, and
# `flat_scroll()`'s sheet lands after show() so one bar could be re-polished and
# the other not. Both states were stable, which is why no settle loop could ever
# reach it. The helper now holds its own height; `tools/check-row-height.py` is
# the guard, and 24 consecutive runs of this script came back to one md5.
#
# It carried a THIRD until JAN-891, which is what those 24 runs left behind: the
# canvas sat 4px lower in about one run in 26, moving 3.6% of the file -- the
# vertical ruler, the whole page and the scroll thumb, and nothing at all above
# the canvas. Also in the app, and the same shape one layer up. WEBcreator's
# `fit_width_from_top()` reads BOTH halves of the opening frame off `viewport()`
# -- the zoom from its width, the scroll from the range its height gives -- and
# nothing recomputed either. On a tiling compositor that viewport is not the one
# the window keeps: measured through `shoot-on-session.sh`, the fit runs on a
# 743x719 viewport and Hyprland then tiles the window out to 1243x915, 1243x923
# and 1185x903 over the next 600ms. `setResizeAnchor(AnchorViewCenter)` answers
# each of those by re-centring, so a viewport that grows clamps back to the page
# top and one that shrinks keeps half the shrink -- and which rung the fit landed
# on was the 4px. The canvas now re-derives that frame from the document until the
# user moves the view; `tools/check-canvas-top.py` is the guard.
#
# A "STALE" here means stale.
#
# The update badge, which is why JUSTAPPS_NO_UPDATE_CHECK is set below
# ---------------------------------------------------------------------
# The hub checks for updates on open: `check_update()` fetches each row's .py
# from GitHub main and raises a red "Update to <version>" pill when the VERSION
# there is ahead of the installed copy. That pill is machine state wearing the
# clothes of app state, and it defeats the diff above in the worst way -- it
# fires on "this box is behind main", and the procedure's remedy (re-shoot and
# commit) then publishes an update nag onto the project's own front page.
#
# Measured: with PAINTcanvas 1.36-00 on main and an older one installed here,
# three runs of this script agreed to the byte with each other and all three
# differed from the committed shot-hub.png -- a red pill over the PAINTcanvas
# name, 0.42% of the file. The shooter was behaving perfectly. The answer was
# not more settling, it was to photograph the hub as a fresh install sees it.
#
# Still network-dependent, and deliberately left so: `fetch_banner()` pulls a
# NOT-installed app's artwork from the repo, so on a box missing one of the
# seven that row photographs without its banner. Suppressing that would make
# the shot differ from what a user sees rather than less; install the app.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=tools/xdg-session-paths.sh
. "$here/tools/xdg-session-paths.sh"
xdg_session_paths_resolve

SHOOTER="$here/tools/shoot-on-session.sh"

# output file | app | the app's own argument for the document, or "-" | extra
# shoot-on-session.sh options. `doc` names a key built by make-shot-docs.py;
# "-" means the app opens with nothing.
#
# One option is this script's own rather than the shooter's: `dir:<path>`, the
# directory the file is written into, relative to the repository root. A row
# without one goes to `docs/assets/`. `--out` overrides every row. See "Where
# each shot lands" above for why exactly one row needs it.
#
# The state column of each row is the site's own alt/figcaption text, which the
# replacement has to keep true -- see build-site.py's `gallery=` entries.
SHOTS="
shot-hub.png          collectionofapps  -            -
shot-paint.png        paint             paint        --no-startup
shot-movie.png        movie             movie        --no-startup
screenshot.png        webcreator        webcreator   --no-startup dir:apps/webcreator/assets
"

OUT_DIR="$here/docs/assets"
OUT_GIVEN=""
ONLY=()
LIST=""
while [ $# -gt 0 ]; do
    case "$1" in
        --out)  OUT_DIR="$2"; OUT_GIVEN=1; shift 2 ;;
        --only) ONLY+=("$2"); shift 2 ;;
        --list) LIST=1; shift ;;
        -h|--help) sed -n '2,20p' "${BASH_SOURCE[0]}"; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done

# Split a row's option column into the shooter's options and this script's
# `dir:`. Sets ROW_OPTS and ROW_DIR; ROW_DIR is empty when the row has no
# `dir:`, which means docs/assets/.
split_opts() {  # split_opts <option column>
    ROW_OPTS=""
    ROW_DIR=""
    local word
    for word in $1; do
        case "$word" in
            dir:*) ROW_DIR="${word#dir:}" ;;
            *)     ROW_OPTS="${ROW_OPTS:+$ROW_OPTS }$word" ;;
        esac
    done
}

# Where a row's file is written. `--out` wins over `dir:` on purpose: it is for
# shooting a set somewhere to look at it, and a set spread over two directories
# is a worse answer to that than a flat one.
row_dest() {  # row_dest <dir: value, or empty>
    if [ -z "$OUT_GIVEN" ] && [ -n "$1" ]; then
        echo "$here/$1"
    else
        echo "$OUT_DIR"
    fi
}

# A path to show a reader: repository-relative when it is in the repository,
# and left absolute when it is not. `realpath --relative-to` on a --out
# somewhere else climbs out with a column of `../`, which is noise.
show_path() {  # show_path <absolute path>
    case "$1" in
        "$here"/*) echo "${1#"$here"/}" ;;
        *)         echo "$1" ;;
    esac
}

if [ -n "$LIST" ]; then
    printf '%-22s %-18s %-12s %-26s %s\n' FILE APP DOCUMENT 'WRITTEN TO' OPTIONS
    while read -r f a d o; do
        [ -n "$f" ] || continue
        split_opts "$o"
        printf '%-22s %-18s %-12s %-26s %s\n' \
            "$f" "$a" "$d" "$(show_path "$(row_dest "$ROW_DIR")")" "${ROW_OPTS:--}"
    done <<<"$(awk 'NF' <<<"$SHOTS")"
    exit 0
fi

[ -x "$SHOOTER" ] || {
    echo "tools/shoot-on-session.sh is missing. It is on main (it arrived with PR #34)," >&2
    echo "so this checkout predates it:" >&2
    echo "    git fetch origin && git checkout origin/main -- tools/shoot-on-session.sh" >&2
    exit 2
}
mkdir -p "$OUT_DIR"

WORK=$(mktemp -d "${TMPDIR:-/tmp}/shoot-site.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
FARM="$WORK/home"

# Link every entry of <src> into <dst>, except the names listed after it, which
# the caller is about to rebuild. The whole of the farm is this one idea applied
# four times down one path.
farm_level() {  # farm_level <src dir> <dst dir> [name to skip ...]
    local src="$1" dst="$2"; shift 2
    mkdir -p "$dst"
    local entry base skip
    for entry in "$src"/* "$src"/.[!.]*; do
        [ -e "$entry" ] || continue
        base=$(basename "$entry")
        skip=""
        for name in "$@"; do [ "$base" = "$name" ] && skip=1; done
        [ -n "$skip" ] && continue
        ln -sfn "$entry" "$dst/$base"
    done
}

echo "building the document farm under $FARM"
farm_level "$XDGS_HOME"                      "$FARM"                     .local Documents Pictures
farm_level "$XDGS_HOME/.local"               "$FARM/.local"              share
farm_level "$XDGS_HOME/.local/share"         "$FARM/.local/share"        justapps
farm_level "$XDGS_HOME/.local/share/justapps" "$FARM/.local/share/justapps" recents.json movie-sample-media
farm_level "$XDGS_HOME/Documents"            "$FARM/Documents"           'just a...'
farm_level "$XDGS_HOME/Pictures"             "$FARM/Pictures"            'just a...'

python3 "$here/tools/make-shot-docs.py" --into "$FARM"

shoot() {  # shoot <app> <dest dir> <out.png> <doc key or -> <extra shoot-on-session options...>
    local app="$1" dest="$2" out="$3" doc="$4"; shift 4
    local wrapper="$WORK/run-$app"
    local docpath=""
    if [ "$doc" != "-" ]; then
        docpath=$(python3 "$here/tools/make-shot-docs.py" --into "$FARM" --path "$doc")
        [ -f "$docpath" ] || { echo "no demo document for $doc" >&2; return 1; }
    fi
    # The farm, and the document as the app's own argv[1]. shoot-on-session.sh
    # has no argument passthrough on purpose -- it takes a --bin, and this is
    # what a --bin is for.
    {
        echo '#!/bin/sh'
        echo "export HOME=\"$FARM\""
        # Only the hub reads this, but it is set for every app on purpose: the
        # next one to grow an update check should be mute here without anyone
        # having to remember this line. See "The update badge" in the header.
        echo 'export JUSTAPPS_NO_UPDATE_CHECK=1'
        # Glass (JAN-1138) is a setting in ~/.local/share/justapps/glass.json,
        # which the farm does not copy; this says so outright, so a JUSTA_GLASS
        # left in the caller's environment cannot turn it on either. The glass
        # photographs are a separate, deliberate run: SHOOT_GLASS=1.
        echo "export JUSTA_GLASS=${SHOOT_GLASS:-0}"
        printf 'exec "%s"' "$XDGS_BIN_DIR/$app"
        [ -n "$docpath" ] && printf ' "%s"' "$docpath"
        echo ' "$@"'
    } > "$wrapper"
    chmod +x "$wrapper"
    echo
    echo "=============== $(show_path "$dest/$out")  ($app${docpath:+, ${docpath##*/}})"
    mkdir -p "$dest"
    # --settle 8, not the shooter's default 4. Two of these apps put a path in
    # the status bar when they open a document -- movie.py's `Opened <path>`
    # holds for 4000 ms -- and the path is this run's temporary farm. A shot
    # taken at 4 s catches it and publishes a /tmp directory on the site. The
    # messages time out; waiting is the whole fix.
    "$SHOOTER" "$app" "$dest/$out" --bin "$wrapper" --settle 8 "$@"
    rm -f "$dest/$out.log"
    trim_offscreen "$dest/$out"
}

# A window can be a pixel or two taller than the output it is on -- the
# launcher comes up 1082 high at y=-1 on a 1080-high headless output -- and the
# shooter frames the WINDOW, so `grim` is asked for rows the compositor has no
# pixels for and returns them pure black. Two black lines down the edge of a
# screenshot read as part of the application. Trimmed here rather than in the
# shooter because the shooter's frame is deliberately the window's own box.
#
# Deliberately capped at 4 px a side: this is for an overhang of one or two
# rows, and a cap means a genuinely black-edged window loses a hairline at
# worst instead of being eaten a side at a time.
trim_offscreen() {  # trim_offscreen <png>
    python3 - "$1" <<'PY'
import sys
from PIL import Image

CAP = 4
path = sys.argv[1]
with Image.open(path) as src:
    im = src.convert("RGB")
w, h = im.size
px = im.load()

def black_row(y):  return all(px[x, y] == (0, 0, 0) for x in range(w))
def black_col(x):  return all(px[x, y] == (0, 0, 0) for y in range(h))

top = next((y for y in range(min(CAP, h)) if not black_row(y)), 0)
bot = next((y for y in range(min(CAP, h)) if not black_row(h - 1 - y)), 0)
left = next((x for x in range(min(CAP, w)) if not black_col(x)), 0)
right = next((x for x in range(min(CAP, w)) if not black_col(w - 1 - x)), 0)
if top or bot or left or right:
    im.crop((left, top, w - right, h - bot)).save(path, "PNG")
    print(f"trimmed {left},{top},{right},{bot} px of off-output black "
          f"-> {w - left - right}x{h - top - bot}")
PY
}

# Not `... | while read`: a pipeline's right-hand side is a subshell, so the
# failure count set in there is lost and the script exits 0 having refused every
# shot. Read from a here-string instead, in this shell.
rc=0
while read -r file app doc opts; do
    [ -n "$file" ] || continue
    if [ ${#ONLY[@]} -gt 0 ]; then
        want=""
        for name in "${ONLY[@]}"; do [ "$name" = "$file" ] && want=1; done
        [ -n "$want" ] || continue
    fi
    [ "$opts" = "-" ] && opts=""
    split_opts "$opts"
    # shellcheck disable=SC2086 -- $ROW_OPTS is a deliberate word split of the table
    shoot "$app" "$(row_dest "$ROW_DIR")" "$file" "$doc" $ROW_OPTS || rc=1
done <<<"$(awk 'NF' <<<"$SHOTS")"

if [ "$rc" -ne 0 ]; then
    echo >&2
    echo "at least one shot was refused or failed; nothing above it was committed." >&2
fi
exit $rc
