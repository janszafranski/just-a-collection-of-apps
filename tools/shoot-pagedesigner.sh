#!/usr/bin/env bash
# shoot-pagedesigner.sh — re-take the screenshots docs/ serves of the
# NATIVE PAGEdesigner, which is a different program in a different repository.
#
#   tools/shoot-pagedesigner.sh                      # into docs/assets/
#   tools/shoot-pagedesigner.sh --out DIR            # somewhere else, to look first
#   tools/shoot-pagedesigner.sh --repo DIR           # which checkout to shoot
#   tools/shoot-pagedesigner.sh --only shot-page.png # repeatable
#   tools/shoot-pagedesigner.sh --list
#
# Why this exists
# ---------------
# `docs/assets/shot-page.png` and `shot-page-start.png` were taken from
# `apps/pagecreator` -- the Python build in this repository -- by
# `tools/shoot-site.sh`, and the site's PAGEdesigner page therefore photographed
# a different application from the one in Jan's applications menu. The two are
# not close:
#
#            | the rebuild (what these shots show)      | apps/pagecreator
#   menu bar | File Edit View Insert Format Table Text  | File Edit View Format
#            | Tools Arrange Window Help                | Arrange Export PDF…
#            |                                          | Export eBook… Help
#   scheme   | dark, following his session              | light, cream canvas
#   toolbar  | one row of icons (JAN-476)               | two rows of word buttons
#   left     | Assets · Gallery · How To, tool rail      | a narrow Assets strip
#            | beside it                                 |
#   right    | Pages/Layers/Preflight, Character/        | one RGB colour pod
#            | Paragraph, Colour/Swatches/Line           |
#
# Jan settled which of the two the page should show on JAN-596 ("the Qt rebuild,
# and update the page's copy to match it"), which is the same answer JAN-573
# gave for GRAPHICartist. So these two rows left `tools/shoot-site.sh`, that
# file says so where it says the same thing about `shot-draw-*.png`, and this is
# the file it points at.
#
# Why NOT tools/shoot-on-session.sh, which is what shoot-site.sh uses
# -------------------------------------------------------------------
# The same answer `tools/shoot-graphicartist.sh` reaches, for the same two
# reasons, and read that file's header rather than this paragraph if you are
# changing either of them.
#
#  1. **Nothing has to be killed.** `--screenshot` returns from `main()` before
#     `app.exec()` is ever called, so there is no event loop to interrupt and no
#     session or recovery snapshot written on the way out. The shooter's
#     `kill "$APP_PID"` is what leaves a crash behind for an application with an
#     autosave, and PAGEdesigner has one -- the `recovery-agentlitter-20261212/`
#     quarantine folder under his data root is what that looked like the day it
#     happened.
#
#  2. **Neither frame is a placement question.** `shoot-on-session.sh` exists
#     because `QT_QPA_PLATFORM=offscreen` cannot REFUSE a window position, so it
#     cannot answer "does this dialog open on the right monitor". These are
#     pictures of one window's contents and of one dialog's contents, and
#     `QWidget::grab()` is exact in shape and colour for both.
#
#     `startup:` in particular is grabbed from an assistant that is built,
#     shown and grabbed WITHOUT `exec()` (MainWindowApp.cpp ▸ `screenshot`),
#     precisely so it can be photographed without a modal loop. There is no
#     version of that frame that a session shooter takes better.
#
# Containment
# -----------
# `HOME`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME` and `XDG_STATE_HOME` all point
# inside a scratch directory, so the settings file, the data root, the recovery
# directory and the user template directory are all under it -- `--paths` prints
# the six it would use and every one of them moves. Nothing in this script
# writes inside /home/jan. The two variables below that DO reach into his home
# are read-only and named for it.
#
# The scheme, which is the one machine-specific thing here
# --------------------------------------------------------
# `PAGEDESIGNER_THEME=dark` pins the mode for the run (`SuiteTheme::pinForThisRun`)
# so the shot does not depend on, and cannot change, the collection-wide
# Appearance choice in `~/.local/share/justapps/theme.json`.
#
# The COLOURS of that dark are a second question. `DesktopTheme` reads them from
# `$XDG_STATE_HOME/caelestia/scheme.json`, and this script has just pointed
# `XDG_STATE_HOME` at a scratch directory, so left alone it would photograph the
# shipped dark set rather than the one Jan's session paints. `JUSTA_SCHEME_FILE`
# is the supported override for exactly this case (DesktopTheme.cpp ▸
# `schemePath`), and it is pointed at the SESSION's file -- resolved through
# `xdg-session-paths.sh` and not through `$HOME` -- when that file is there:
#
#   with his scheme     chrome #1a1a1a, his orange accent   <- the other six
#                                                              site shots
#   without it          chrome #202020, the shipped blues
#
# Six of the site's ten pictures come off his live session through
# `shoot-on-session.sh` and so carry his scheme already; matching them is worth
# one documented dependency. A machine without the file gets the shipped dark
# set and a line saying so, rather than a failure.
#
# The PagePlus library
# --------------------
# `PAGEDESIGNER_PAGEPLUS_TEMPLATES` points at his read-only archive, because the
# Startup Assistant's Templates tree carries a `PagePlus Templates · N` branch
# only when `Asset::PagePlus::available()` finds one (PagePlusPack.cpp ▸
# `searchPath`), and the site's caption for that frame says the library is
# there. Without it the caption is a claim about a tree that does not have the
# branch in it. It is below the fold in the frame either way -- the tree is
# longer, which is all the picture shows of it -- so this is about the page
# being true rather than about the pixels.
#
# Provenance
# ----------
# As `shoot-graphicartist.sh`: it refuses a dirty tree and a binary older than
# its own sources, and prints the commit it shot. `--version` reports `2.612-03`,
# which is also `origin/main`'s VERSION and so names no commit. Put the commit
# this prints in the commit message.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# For XDGS_HOME and XDGS_STATE_HOME below. Sourced for the same reason
# `shoot-site.sh` sources it: this script is very often run by an agent, and an
# agent run exports $HOME into a /tmp sandbox, so `$HOME/.local/state/...` would
# resolve to a scheme file that does not exist and the fallback below would fire
# every time without anyone noticing. This resolves the SESSION's roots.
# shellcheck source=tools/xdg-session-paths.sh
. "$here/tools/xdg-session-paths.sh"
xdg_session_paths_resolve

# file | the surface to photograph. The second column of each row is the site's
# own figcaption, which the replacement has to keep true -- see build-site.py's
# `gallery=` entries for `pagecreator`.
#
#   shot-page.png        "one row of tools above the page ... Assets, Gallery
#                        and How To down the left ... Pages, Character and
#                        Colour stacks to the right"
#                        -> `window:` with nothing on the command line, which
#                           main.cpp opens the `poster-event` template into on
#                           purpose: "a screenshot of an empty A4 says nothing
#                           about the application". So the frame is the same
#                           every run without a document being named here.
#   shot-page-start.png  "the Startup Assistant ... Open, New Publication,
#                        Templates, My Templates, Learn and News"
#                        -> `startup:`, which opens it on the Templates route.
#   shot-page-glass-dark.png, shot-page-glass-light.png
#                        "the glass look ... frosted over the wallpaper, the
#                        page solid paper" (JAN-1135)
#                        -> `glass-dark` / `glass-light`, which are NOT
#                           `--screenshot` surfaces, see below.
#
# The two glass rows are the exception to "why not shoot-on-session.sh" above.
# Glass is the desktop frosting the wallpaper behind a see-through window, and
# `--screenshot` cannot show that: it grabs the window's own pixels, and the app
# draws itself solid while it is being photographed (Glass.cpp ▸
# `whyUnavailable`, "the window is being photographed"). The only picture of
# glass is one taken from the compositor. So these two go through
# PAGEdesigner's own `tools/shoot-on-session.sh`, which opens a headless output
# on his live Hyprland -- his compositor, his wallpaper, his blur settings --
# and puts nothing on the screen he is looking at. `--safe-config` is what
# answers point 1 above: it shadows the recovery directory the closing kill
# would otherwise leave a crash snapshot in, and keeps the run's writes off his
# own settings. `PAGEDESIGNER_GLASS=1` forces glass on for that launch only;
# his stored Glass setting is neither read nor written for it. A row whose log
# does not say `glass: frosted` is refused, so a desktop that declined to
# frost cannot publish a solid window as the glass picture.
SHOTS="
shot-page.png              window
shot-page-start.png        startup
shot-page-glass-dark.png   glass-dark
shot-page-glass-light.png  glass-light
"

REPO="${PAGEDESIGNER_REPO:-/home/jan/src/pagedesigner}"
SCHEME="${PAGEDESIGNER_SHOT_SCHEME:-$XDGS_STATE_HOME/caelestia/scheme.json}"
PPLUS="${PAGEDESIGNER_SHOT_PAGEPLUS:-$XDGS_HOME/serif-archive/pageplus-templates}"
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
    printf '%-22s %s\n' FILE SURFACE
    while read -r file surface; do
        [ -n "$file" ] || continue
        printf '%-22s %s\n' "$file" "$surface"
    done <<<"$(awk 'NF' <<<"$SHOTS")"
    exit 0
fi

# --- the checkout, and whether it can be named ---------------------------------
[ -d "$REPO/.git" ] || [ -f "$REPO/.git" ] || {
    echo "not a PAGEdesigner checkout: $REPO" >&2
    echo "Pass --repo, or set PAGEDESIGNER_REPO." >&2
    exit 2
}
BIN="$REPO/build/app/pagedesigner"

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
# The pipeline-free form and `sed -n 1,5p` rather than `head -5` are both
# deliberate -- `shoot-graphicartist.sh`'s header has the measurements.
newer_than() {  # newer_than <file> -- up to five sources newer than it
    local all
    all=$( (cd "$REPO" && find app spec assets CMakeLists.txt \
            -name build -prune -o -type f -newer "$1" -print) 2>/dev/null ) || true
    printf '%s\n' "$all" | sed -n '1,5p'
}
[ -x "$BIN" ] || {
    echo "no such binary: $BIN" >&2
    echo "Build it first:  cd $REPO && cmake --build build" >&2
    exit 2
}
stale=$(newer_than "$BIN")
if [ -n "$stale" ]; then
    echo "REFUSING TO SHOOT: $(basename "$BIN") is older than its own sources:" >&2
    printf '%s\n' "$stale" | sed 's/^/    /' >&2
    echo "Rebuild, or the shot would be attributed to $COMMIT without being of it." >&2
    exit 3
fi
echo "binary:   $BIN"
echo "          sha256 $(sha256sum "$BIN" | cut -c1-16)…  $("$BIN" --version)"

if [ -r "$SCHEME" ]; then
    echo "scheme:   $SCHEME"
else
    echo "scheme:   $SCHEME is not readable — shooting the shipped dark set instead."
    SCHEME=""
fi
if [ -d "$PPLUS" ]; then
    echo "pageplus: $PPLUS"
else
    echo "pageplus: $PPLUS is not there — the assistant's tree will have no"
    echo "          PagePlus branch, and the site's caption for that frame says it has."
    PPLUS=""
fi

mkdir -p "$OUT_DIR"
WORK=$(mktemp -d "${TMPDIR:-/tmp}/shoot-pagedesigner.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/config" "$WORK/data" "$WORK/state"

pd() {  # pd <args...>
    env HOME="$WORK" \
        XDG_CONFIG_HOME="$WORK/config" \
        XDG_DATA_HOME="$WORK/data" \
        XDG_STATE_HOME="$WORK/state" \
        ${SCHEME:+JUSTA_SCHEME_FILE="$SCHEME"} \
        ${PPLUS:+PAGEDESIGNER_PAGEPLUS_TEMPLATES="$PPLUS"} \
        PAGEDESIGNER_THEME=dark \
        QT_QPA_PLATFORM=offscreen \
        "$BIN" "$@"
}

glass() {  # glass <light|dark> <out.png> -- see the glass rows' note at SHOTS
    local raw="$WORK/glass-$1.png"
    PAGEDESIGNER_GLASS=1 "$REPO/tools/shoot-on-session.sh" "$raw" \
        --bin "$BIN" --safe-config --mode "$1" || return 1
    if ! grep -q '^glass: frosted' "$raw.log"; then
        echo "REFUSING: the desktop did not frost the window, so this is not glass:" >&2
        grep '^glass:' "$raw.log" | sed 's/^/    /' >&2
        return 1
    fi
    grep '^glass:' "$raw.log" | sed 's/^/  /'
    # Down to the width of the site's other shots; a frosted frame does not
    # compress, and at its native 1862 px it is ten times their size.
    magick "$raw" -resize '1440x>' -strip "$2"
}

rc=0
while read -r file surface; do
    [ -n "$file" ] || continue
    wanted "$file" || continue
    echo
    echo "=============== $file  ($surface:)"
    case "$surface" in
        glass-*) glass "${surface#glass-}" "$OUT_DIR/$file" || { rc=1; continue; } ;;
        *)       pd --screenshot "$surface:$OUT_DIR/$file" || { rc=1; continue; } ;;
    esac
    python3 - "$OUT_DIR/$file" <<'PY'
import struct, sys
d = open(sys.argv[1], 'rb').read(24)
print("  wrote %s — %dx%d PNG" % (sys.argv[1].rsplit('/', 1)[-1],
                                  *struct.unpack('>II', d[16:24])))
PY
done <<<"$(awk 'NF' <<<"$SHOTS")"

echo
[ $rc -eq 0 ] && echo "all shot from $COMMIT" || echo "SOME SHOTS FAILED" >&2
exit $rc
