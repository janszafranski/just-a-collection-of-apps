#!/usr/bin/env bash
# shoot-on-session.sh — run one of the seven apps on Jan's live Hyprland and
# photograph its window, without putting anything on a screen he is looking at.
#
#   tools/shoot-on-session.sh <app> <out.png> [options]
#
#   <app>          paint | draw | movie | pagecreator | webcreator |
#                  digitalartist | collectionofapps
#
#   --bin PATH     what to run. Default: the INSTALLED launcher in the session's
#                  bin directory, because the point of this script is usually to
#                  prove what Jan is actually running.
#   --source       run `apps/<app>/<app>.py` out of THIS tree instead, for a
#                  change that is not installed yet.
#   --config DIR   XDG_CONFIG_HOME for the launched application.
#   --his-config   launch against his own XDG_CONFIG_HOME instead of the
#                  sanitised farm below. Only for "what does Jan see", and only
#                  for an app that does not restore a saved geometry — see the
#                  table, and see the window-monitor refusal for what happens
#                  when one does.
#   --no-startup   suppress the Startup Assistant, with the app's OWN flag
#                  (which is not the same flag in every app — see APPS).
#   --frame MODE   what rectangle `grim` is given:
#                    union   every toplevel of ours, as one box (default)
#                    window  the biggest toplevel of ours only
#                    output  the whole headless output. NOT SAFE on its own —
#                            see the buffer note at the shot.
#   --click X,Y    click the left button at X,Y in the main window's own
#                  coordinates before shooting; repeatable, applied in order.
#
#                  This used to be unusable, and JAN-551 is why it is not any
#                  more. It was not the press: the pointer was aimed with
#                  `ydotool mousemove --absolute`, every one of which transits
#                  layout 0,0 — the top-left hot corner that Jan's shell opens
#                  `sidebarLeft` from on hover alone. The aiming summoned his
#                  drawer onto the headless output, where it is exclusive and
#                  stood in the frame, and the layer check below then refused
#                  every click-driven shot. See aim_at, which now asks Hyprland
#                  to move its own cursor and transits nothing.
#   --wait N       seconds to wait for our first toplevel (default 90). All
#                  seven are up inside ten on an idle machine.
#   --settle N     seconds between the last window appearing and the shot
#                  (default 4).
#
# Why this exists
# ---------------
# `tools/shoot-flat.py` is a `QWidget.grab()` under `QT_QPA_PLATFORM=offscreen`.
# It is exact in shape and colour, and it cannot answer a placement question at
# all: an offscreen platform cannot REFUSE a window position, so a client that
# asks to be centred is always centred there and the answer is the question.
#
# JAN-535 item 8 is what that cost here. "A welcome/startup surface opens in the
# middle of the window" could be established statically as far as the client
# goes — all five Startup Assistants are `QDialog(self)`, none of them calls
# `move()` or `setGeometry()` — and not one step further, because on Wayland a
# client cannot position its own toplevels: Qt's `adjustPosition` centring is
# accepted and silently dropped, and Jan's hypr config carries no windowrule, so
# where a parented dialog lands is the compositor's default and nothing in this
# repo could read it. JAN-452 is the same wall on the PAGEdesigner side.
#
# The only honest venue for a placement claim is a real compositor, and the only
# one on this machine is his live session: a nested Hyprland cannot start
# (aquamarine: "Could not take control of session: Device or resource busy") and
# weston/cage/sway are not installed. So this opens a *headless* output, moves
# focus there, reads the focus back, and only then launches.
#
# This is a port of `pagedesigner/tools/shoot-on-session.sh`, which was itself
# ported from `graphicartist`'s, and it deliberately keeps the facts those two
# paid for. The three about his session:
#
# 1. An agent run inherits NONE of the session environment: no WAYLAND_DISPLAY,
#    no XDG_RUNTIME_DIR, no HYPRLAND_INSTANCE_SIGNATURE. And /run/user/1000/hypr
#    holds stale instance directories from earlier boots, so the signature has
#    to be found by asking each socket which one answers.
#
# 2. His config uses the LUA parser. Both of these fail, and the first fails
#    *quietly* if nobody reads the exit code:
#
#        hyprctl keyword monitor ...       -> "keyword can't work with
#                                              non-legacy parsers. Use eval."
#        hyprctl dispatch focusmonitor X   -> "')' expected near 'X'"
#
#    The working form is Lua:  hyprctl dispatch "hl.dsp.focus{monitor='X'}"
#
# 3. So focus is READ BACK before anything launches, and the script exits 3
#    rather than open a window on his monitor. That check is there because an
#    earlier run believed it had moved focus and instead put test windows in
#    front of him for twelve seconds.
#
# And the two from JAN-475, which are about this script's output being
# MISLEADING rather than merely wrong. They are ported in, not inherited: the
# revision this came from already carries them.
#
# 4. The application is launched with the SESSION's $HOME and XDG roots. A
#    launch that names only XDG_CONFIG_HOME leaves $HOME as the agent sandbox,
#    where there is no `justapps/theme.json` and no caelestia scheme — both of
#    which these apps read through `os.path.expanduser('~')` — so the window
#    comes up in Fusion grey and the shot is evidence about a desktop nobody
#    has. One such shot was explained to the board as "greyed because the window
#    has no focus on a headless output". It was the theme.
#
# 5. The focus readback is NOT what decides where the window lands, and on its
#    own it is not a safety guard. `pagecreator` and `webcreator` call
#    `restoreGeometry()` with a ByteArray that holds an ABSOLUTE position on
#    HDMI-A-2, and Qt applies it in preference to the compositor's "open on the
#    focused output" — measured on JAN-361: focus correctly on HEADLESS-2, window
#    1686x1428 at 1748,6, on Jan's screen, for about five seconds. So the
#    WINDOW's own monitor is read back after launch and the shot is abandoned
#    rather than taken, and the default config farm drops `geometry=` so there is
#    no absolute position to restore in the first place.
#
# What this repo needs on top of pagedesigner's, and did not inherit
# ------------------------------------------------------------------
#   * Seven separate Python programs rather than one binary, so it takes an app
#     name and reads everything else out of APPS below.
#   * No data-root farm. pagedesigner's shooter shadows a `recovery` directory
#     because every shot ends in a kill, which it treats as a crash, and the next
#     launch opens on a modal. Checked here: no app in this repo writes an
#     autosave or a recovery file, and the only thing any of them writes under
#     the data root is `justapps/theme.json`, written from the Appearance control
#     and never on launch. So the config farm is the whole of the containment.
#
# And one thing it does NOT need, against what the card asked for
# ---------------------------------------------------------------
# JAN-547 and `tools/shoot-flat.py` both record that `pagecreator` and
# `webcreator` "block for minutes in their MainWindow constructor when started
# outside a session" — JAN-535 measured >600 s and killed it — and expected this
# script to be useless on those two until that was fixed. It is not true, and
# nothing had to be fixed. Measured here with `faulthandler`:
#
#   MainWindow()  pagecreator 2.2 s, webcreator 1.3 s, on the offscreen plugin.
#
# What blocks is `after_show()`, and what it blocks on is a MODAL dialog —
# `startup()`'s Startup Assistant, or the "Couldn't open ..." warning when the
# harness left its own script path in `sys.argv[1]`, which `after_show` treats
# as a document to open. `exec()` on a modal is an event loop waiting for a
# click, and offscreen there is nobody to click. It never ends, and it looks
# exactly like a slow constructor.
#
# So: no constructor is slow, there is no I/O stall, and the two apps open
# offscreen in 3.5 s and 1.3 s given a clean `sys.argv` and their own
# `--no-startup`. On this script's path the question does not arise at all —
# there is a real compositor and the assistant is a window like any other, which
# is why `pagecreator` is up in 4 s here and gets photographed with the
# assistant in the frame.
set -euo pipefail

# Qt's default handler writes to journald when it finds a journal socket, so
# redirecting the application's stderr captures an EMPTY file and the thing you
# redirected it for is in Jan's journal under his own HOME (measured on JAN-452,
# on the pagedesigner side: two shots whose `$OUT.log` came back 0 bytes).
#
# Not `QT_LOGGING_TO_CONSOLE`: Qt answers that with "deprecated, use
# QT_ASSUME_STDERR_HAS_CONSOLE and/or QT_FORCE_STDERR_LOGGING instead".
export QT_FORCE_STDERR_LOGGING=1

# app -> wayland app_id | QSettings org | QSettings application | the app's own
# flag for "no Startup Assistant", or "-" when it has none | "geom" when its
# MainWindow restores a saved geometry.
#
# The app_id is `QApplication.setDesktopFileName()`, called before the
# QApplication in every main(), and it is what `hyprctl clients` reports as the
# window's `class`. The flag is NOT uniform and guessing it is silent: `draw`
# takes `--no-assistant` and keys off `show_assistant`, the other four take
# `--no-startup` and key off `showStartup`, and passing the wrong one leaves the
# assistant up over the shot with no error anywhere.
APPS="
paint            paint            justapaint             PAINT            --no-startup    -
draw             draw             justadrawmaster        DRAWmaster       --no-assistant  -
movie            movie            justamovieeditor       MOVIEeditor      --no-startup    -
pagecreator      pagecreator      justapagecreator       PAGEdesigner     --no-startup    geom
webcreator       webcreator       justawebcreator        WEBcreator       --no-startup    geom
digitalartist    digitalartist    justadigitalartist     DIGITALartist    -               -
collectionofapps collectionofapps justacollectionofapps  COLLECTIONofApps -               -
"

APP=""
OUT=""
CFG=""
HIS_CFG=""
SOURCE=""
BIN=""
NO_STARTUP=""
FRAME="union"
WAIT_SECS=90
SETTLE=4
CLICKS=()

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# $HOME in an agent run is a sandbox, not /home/jan, and his session's
# XDG_CONFIG_HOME is /home/jan/.config-ii rather than ~/.config. Both exist with
# different contents, so guessing picks the wrong one silently. JAN-78 is the
# five installers that got this wrong; this file is the repo's answer to it.
# shellcheck source=tools/xdg-session-paths.sh
. "$here/tools/xdg-session-paths.sh"
xdg_session_paths_resolve

while [ $# -gt 0 ]; do
    case "$1" in
        --bin)        BIN="$2"; shift 2 ;;
        --source)     SOURCE=1; shift ;;
        --config)     CFG="$2"; shift 2 ;;
        --his-config) HIS_CFG=1; shift ;;
        --no-startup) NO_STARTUP=1; shift ;;
        --frame)      FRAME="$2"; shift 2 ;;
        --click)      CLICKS+=("$2"); shift 2 ;;
        --wait)       WAIT_SECS="$2"; shift 2 ;;
        --settle)     SETTLE="$2"; shift 2 ;;
        # Everything above "Why this exists", which is the usage block. Anchored
        # rather than a line range: the range said 2,36 and the block had grown
        # past it, so --help cut off in the middle of a sentence and never
        # mentioned --wait or --settle at all.
        -h|--help)    awk '/^# Why this exists/{exit} NR>1' "${BASH_SOURCE[0]}"; exit 0 ;;
        -*)           echo "unknown option: $1" >&2; exit 2 ;;
        *)            if [ -z "$APP" ]; then APP="$1"; else OUT="$1"; fi; shift ;;
    esac
done

usage() {
    echo "usage: shoot-on-session.sh <app> <out.png> [--source|--bin PATH]" \
         "[--config DIR|--his-config] [--no-startup] [--frame union|window|output]" \
         "[--click X,Y] [--wait N] [--settle N]" >&2
}
[ -n "$APP" ] && [ -n "$OUT" ] || { usage; exit 2; }

read -r _ WCLASS ORG SETTINGS_APP NOSTART_FLAG RESTORES <<<"$(awk -v a="$APP" '$1==a' <<<"$APPS")"
[ -n "${WCLASS:-}" ] || {
    echo "no such app: $APP" >&2
    echo "known: $(awk 'NF{print $1}' <<<"$APPS" | tr '\n' ' ')" >&2
    exit 2
}

if [ -n "$SOURCE" ]; then
    SRC="$here/apps/$APP/$APP.py"
    [ -r "$SRC" ] || { echo "no such app source: $SRC" >&2; exit 2; }
    LAUNCH=(python3 "$SRC")
    WHAT="$SRC (this tree)"
else
    BIN="${BIN:-$XDGS_BIN_DIR/$APP}"
    [ -x "$BIN" ] || { echo "no such launcher: $BIN — install the app, or pass --source" >&2; exit 2; }
    LAUNCH=("$BIN")
    WHAT="$BIN (installed)"
fi
if [ -n "$NO_STARTUP" ]; then
    if [ "$NOSTART_FLAG" = "-" ]; then
        echo "note: $APP has no Startup Assistant; --no-startup ignored"
    else
        LAUNCH+=("$NOSTART_FLAG")
    fi
fi

case "$FRAME" in union|window|output) ;; *) echo "--frame takes union, window or output" >&2; exit 2 ;; esac

command -v grim >/dev/null || { echo "grim is not installed; no way to capture the output" >&2; exit 2; }
if [ ${#CLICKS[@]} -gt 0 ]; then
    # uinput, so the pointer really moves and the click really lands — there is
    # no per-window input injection on Wayland, which is the whole reason this
    # needs a daemon. `ydotoold` runs in Jan's session; it is not something this
    # script may start.
    command -v ydotool >/dev/null || { echo "--click needs ydotool, which is not installed" >&2; exit 2; }
fi

SHOT_TMP=$(mktemp -d "${TMPDIR:-/tmp}/shoot-on-session.XXXXXX")

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-1}"
unset DISPLAY

if [ -z "${HYPRLAND_INSTANCE_SIGNATURE-}" ]; then
    for s in "$XDG_RUNTIME_DIR"/hypr/*/; do
        sig=$(basename "$s")
        if HYPRLAND_INSTANCE_SIGNATURE=$sig hyprctl -j monitors >/dev/null 2>&1; then
            export HYPRLAND_INSTANCE_SIGNATURE=$sig
            break
        fi
    done
fi
[ -n "${HYPRLAND_INSTANCE_SIGNATURE-}" ] || { echo "no live Hyprland socket answered" >&2; exit 4; }
echo "hyprland instance: $HYPRLAND_INSTANCE_SIGNATURE"

j() { hyprctl -j "$@"; }
pick() { python3 -c "import json,sys;print(json.load(sys.stdin)$1)"; }
lua() { hyprctl dispatch "$1"; }

# Every toplevel of OURS, by pid.
#
# By pid and not by class, which is the fault that nearly cost a correct shot on
# the pagedesigner side: Jan opens these applications himself, and when his own
# window is up a class match is already satisfied before this script has
# launched anything — so the wait returns immediately and the monitor check then
# reads HIS window, decides it is on HDMI-A-2 and refuses to shoot a window of
# ours that was sitting correctly on the headless output.
#
# A dialog shares its host's pid, so "ours" is the host AND the Startup
# Assistant, which is exactly the set a placement question is about.
ours() {  # ours <python expression over the list `w`, biggest toplevel first>
    j clients | python3 -c "
import json,sys

def union(cs):
    '''x y w h uncovered — the box round every window in cs, and how many
    pixels of it no window covers. Exact: the distinct box edges cut the union
    into a grid, and a cell counts as covered when some box contains it whole.'''
    bs = [(c['at'][0], c['at'][1], c['size'][0], c['size'][1]) for c in cs]
    x0 = min(b[0] for b in bs); y0 = min(b[1] for b in bs)
    x1 = max(b[0] + b[2] for b in bs); y1 = max(b[1] + b[3] for b in bs)
    xs = sorted({b[0] for b in bs} | {b[0] + b[2] for b in bs})
    ys = sorted({b[1] for b in bs} | {b[1] + b[3] for b in bs})
    covered = sum(
        (xs[i+1] - xs[i]) * (ys[k+1] - ys[k])
        for i in range(len(xs) - 1) for k in range(len(ys) - 1)
        if any(b[0] <= xs[i] and xs[i+1] <= b[0] + b[2]
               and b[1] <= ys[k] and ys[k+1] <= b[1] + b[3] for b in bs))
    return '%d %d %d %d %d' % (x0, y0, x1 - x0, y1 - y0,
                               (x1 - x0) * (y1 - y0) - covered)

w = [c for c in json.load(sys.stdin) if c.get('pid') == ${APP_PID:-0}]
w.sort(key=lambda c: -c['size'][0] * c['size'][1])
print($1)"
}

# What `intruders_on_hl` structurally cannot see.
#
# `hyprctl clients` lists xdg-shell toplevels only. His shell paints through
# wlr-layer-shell, which is a different list — and it DOES follow a headless
# output the moment one is created, measured here on an output two seconds old:
#
#   quickshell:background   1920x1080  the whole output
#   quickshell:verticalBar    69x1080  exclusive zone 46
#   quickshell:screenCorners  250x23   x4
#
# Two things follow. The reserved 46 px is why our window lands at x+52 rather
# than at the output's edge, which is the arithmetic every --click is translated
# against, so it is read and not assumed. And a layer surface over our window
# would be IN the frame with nothing in the client list to show for it.
#
# That is not hypothetical and it is why this function exists. `--click`'s old
# pointer aiming summoned his `quickshell:sidebarLeft` — 490x1080, level 2,
# exclusive, reproducibly, on the headless output and not on his. It re-tiled
# our window from 1862x1068 at 3492,6 to 1402x1068 at 3952,6 and stood 24 px
# inside the frame, and both the clients check and the focus readback were clean
# through all of it. This check is the only thing that saw it.
#
# JAN-551 fixed the cause, so nothing in this script summons it any more — see
# aim_at. The check stays, and not out of sentiment: it is the only one of the
# three that can see a layer surface at all, the cause was a hover region 5 px
# tall that no amount of reading the client list would have revealed, and his
# shell's configuration is his to change.
#
# The rule is a BASELINE rather than a list of namespace names: whatever is on
# the output before the application launches is his permanent chrome and is
# reported, and anything that arrives afterwards and overlaps the frame is a
# refusal. Self-calibrating, so it needs no list of what his shell happens to be
# called this month — and a names list could not have worked anyway, since
# `verticalBar` is 69 px wide against a 46 px exclusive zone and so overlaps the
# window by 17 px on every single run.
#
# Levels 2 and 3 are top and overlay, the ones that can be over a window; the
# background layer is level 1 and is under it by construction.
layers_on() {  # layers_on <x> <y> <w> <h> [1 for geometry as well as the name]
    hyprctl -j layers | python3 -c "
import json,sys
fx,fy,fw,fh = $1,$2,$3,$4
detail = ${5:-0}
out=[]
for mon in json.load(sys.stdin).values():
    for level, items in mon['levels'].items():
        if int(level) < 2:
            continue
        for it in items:
            if it['x'] < fx+fw and it['x']+it['w'] > fx \\
               and it['y'] < fy+fh and it['y']+it['h'] > fy:
                out.append('%s (%dx%d at %d,%d, level %s)'
                           % (it['namespace'], it['w'], it['h'], it['x'], it['y'], level)
                           if detail else it['namespace'])
print('; '.join(sorted(set(out))))"
}

# Put the pointer on a point in the compositor's own coordinates, and say
# whether it got there. Leaves the reading in `cur_x`/`cur_y` either way.
#
# This asks HYPRLAND to move its own cursor, and not `ydotool mousemove
# --absolute`, which used to do it here. JAN-551 is what that cost, and the
# reason is worth keeping because the replacement looks like a mere tidy-up.
#
# ydotool's absolute mode does not take compositor pixels. It writes ABS_X/ABS_Y
# to a uinput device of its own and the compositor stretches that device's range
# over the WHOLE monitor layout, so the number means "this fraction of the
# desktop" — measured here as a factor of two, request 500,300 landing at
# 1001,601 across a 5360x1440 layout — and the fraction moves whenever an output
# is added, which this script does every run. There is no constant to hardcode,
# so the old code aimed closed-loop: move, read the pointer back, correct
# proportionally, up to eight times.
#
# It converged, and on the way it swept the pointer across the desktop. Jan's
# shell has `sidebar.cornerOpen.clickless: true`, which makes the top-left
# 250x5 of EVERY output a hot region that opens `sidebarLeft` on pointer-enter
# with no click at all — measured directly: a warp to 10,2 opens the drawer, a
# warp to 10,12, same panel but below the 5 px input mask, does not. And every
# single `ydotool mousemove --absolute` transits layout 0,0, which is that
# region on his own monitor. Measured as a toggle, four identical moves to one
# mid-output point giving open, closed, open, closed, whatever the destination
# and whether or not the request pinned against the layout edge.
#
# So the aiming loop was summoning his drawer onto the headless output, where it
# is exclusive, re-tiled our window under it and stood in the frame. The
# layer-arrival check below caught it and refused every click-driven shot.
#
# `hl.dsp.cursor.move` has none of that: compositor pixels, exact, one call, and
# it never passes through anywhere on the way. Measured off by 0,0 and clean
# four times running. It is the Lua-parser form for the same reason everything
# else here is — see fact 2 in the header; Jan's own shell calls it this way.
#
# Exact equality and not a tolerance: the target has already been bounds-checked
# into the headless output, so a cursor that did not land on it means something
# is wrong rather than something is close, and an unaimed press is the one thing
# here that can reach Jan's own windows. The caller refuses on a false return.
aim_at() {  # aim_at <x> <y>
    local gx=$1 gy=$2
    cur_x=; cur_y=
    hyprctl dispatch "hl.dsp.cursor.move({x=$gx,y=$gy})" >/dev/null || return 1
    sleep 0.3
    read -r cur_x cur_y < <(hyprctl cursorpos | tr -d ' ' | tr ',' ' ')
    case "$cur_x$cur_y" in *[!0-9]*|'') echo "cannot read cursorpos: $cur_x,$cur_y" >&2; return 1 ;; esac
    [ "$cur_x" -eq "$gx" ] && [ "$cur_y" -eq "$gy" ] && return 0
    echo "  aim: asked $gx,$gy -> pointer $cur_x,$cur_y" >&2
    return 1
}

# The whole of "did I leave his desktop as I found it", in one line.
#
# `layers=` is in it because of JAN-551, where the thing this script left behind
# on his screen was a drawer his shell paints through wlr-layer-shell — and
# every field here was counting clients, so the before and after lines matched
# exactly while his sidebar sat open in front of him. A count would not have
# shown it either: the drawer replaces nothing, it joins. So the namespaces are
# listed, on HIS monitor, which is the screen the question is about.
his_layers() {
    hyprctl -j layers | python3 -c "
import json,sys
mon = json.load(sys.stdin).get('${home_mon:-}', {'levels': {}})
print(','.join(sorted({it['namespace']
                       for lvl, items in mon['levels'].items() if int(lvl) >= 2
                       for it in items})) or 'none')"
}
snapshot() {
    printf 'monitors=%s workspaces=%s clients=%s focus=%s/%s pointer=%s layers=%s' \
        "$(j monitors   | pick '.__len__()')" \
        "$(j workspaces | pick '.__len__()')" \
        "$(j clients    | pick '.__len__()')" \
        "$(j activeworkspace | pick '["monitor"]')" \
        "$(j activeworkspace | pick '["id"]')" \
        "$(hyprctl cursorpos | tr -d ' ')" \
        "$(his_layers)"
}

home_mon=$(j activeworkspace | pick '["monitor"]')
home_ws=$(j activeworkspace  | pick '["id"]')
# His pointer, read BEFORE the output is created. Not in the click block, where
# an earlier revision read it: creating a headless output and focusing it warps
# the cursor onto it, so by the time the first click is translated the reading
# is already of a pointer this script moved. Measured — 1720,720 before the run
# and 4400,540 by the time the clicks started.
read -r PTR_HOME_X PTR_HOME_Y < <(hyprctl cursorpos | tr -d ' ' | tr ',' ' ')
echo "before: $(snapshot)"

hyprctl output create headless >/dev/null
sleep 1
HL=$(j monitors | python3 -c \
    'import json,sys;print([m["name"] for m in json.load(sys.stdin) if m["name"].startswith("HEADLESS")][-1])')
read -r hl_id hl_x hl_y hl_w hl_h < <(j monitors | python3 -c \
    "import json,sys
m=next(m for m in json.load(sys.stdin) if m['name']=='$HL')
print(m['id'], m['x'], m['y'], m['width'], m['height'])")
echo "virtual output: $HL (id $hl_id, ${hl_w}x${hl_h} at $hl_x,$hl_y)"

cleanup() {
    # His pointer, and every run disturbs it — not just a --click run. Focusing
    # the headless output warps the cursor onto it, and removing that output
    # re-centres it on HDMI-A-2, so without this the script hands him back a
    # pointer in the middle of his screen whatever it was doing.
    #
    # Unconditional since JAN-551. This used to go through `ydotool` and so had
    # to be skipped when ydotool was absent — and worse, it meant every run of
    # this script, --click or not, put a `ydotool mousemove --absolute` through
    # Jan's top-left hot corner on the way home. See aim_at. `hl.dsp.cursor.move`
    # needs nothing this script is not already using.
    #
    # Still the first thing in cleanup rather than the last, because it is a
    # position in the layout that is about to lose an output.
    if [ -n "${PTR_HOME_X:-}" ]; then
        if aim_at "$PTR_HOME_X" "$PTR_HOME_Y" >/dev/null 2>&1; then
            echo "pointer back to $PTR_HOME_X,$PTR_HOME_Y"
        else
            echo "could not put the pointer back to $PTR_HOME_X,$PTR_HOME_Y" >&2
        fi
    fi
    [ -n "${APP_PID:-}" ] && kill "$APP_PID" 2>/dev/null || true
    sleep 1
    hyprctl output remove "$HL" >/dev/null 2>&1 || true
    sleep 1
    lua "hl.dsp.focus{monitor='$home_mon'}" >/dev/null 2>&1 || true
    lua "hl.dsp.focus{workspace=$home_ws}"  >/dev/null 2>&1 || true
    rm -rf "$SHOT_TMP"
    echo "after:  $(snapshot)"
}
trap cleanup EXIT

lua "hl.dsp.focus{monitor='$HL'}" >/dev/null
sleep 1
mon=$(j activeworkspace | pick '["monitor"]')
echo "readback: focus is $mon"
if [ "$mon" != "$HL" ]; then
    echo "REFUSING TO LAUNCH: focus is on $mon, not the virtual output $HL." >&2
    echo "Nothing was opened on Jan's screen." >&2
    exit 3
fi

# His shell's permanent chrome on this output, read before anything of ours
# exists. See layers_on: everything here is his furniture and is reported;
# anything that joins it later and lands in the frame is a refusal.
#
# Waited for rather than sampled once, because his shell adopts a new output on
# its own schedule and a single read races it: `movie` was refused over a
# `quickshell:verticalBar` that was permanent and merely late, on a baseline of
# `none` read two seconds after the output was created.
#
# Holding still is not on its own a test — that was the first attempt and
# "none, four times running" is exactly what a shell that has not got here yet
# looks like, so it passed and refused `movie` anyway. The missing half is his
# OWN monitor: if there is layer chrome on the screen in front of him then this
# output is going to get some too, and an empty reading means not yet rather
# than nothing. So wait for both — a non-empty set, if his monitor has one, that
# has then held still for a second. A machine with no layer shell has an empty
# set on both and waits for nothing.
#
# Equality with his monitor would be the tidier rule and it is wrong: his own
# screen can have a drawer open that no new output will ever get, and matching
# it would wait out the cap on every run.
read -r mx my mw mh < <(j monitors | python3 -c \
    "import json,sys
m=next(m for m in json.load(sys.stdin) if m['name']=='$home_mon')
print(m['x'], m['y'], m['width'], m['height'])")
HOME_CHROME=$(layers_on "$mx" "$my" "$mw" "$mh")
LAYER_BASELINE=""
layer_settled=""
prev="not a reading"
for _ in $(seq 1 40); do
    LAYER_BASELINE=$(layers_on "$hl_x" "$hl_y" "$hl_w" "$hl_h")
    if [ "$LAYER_BASELINE" = "$prev" ] && { [ -n "$LAYER_BASELINE" ] || [ -z "$HOME_CHROME" ]; }; then
        layer_settled=1; break
    fi
    prev=$LAYER_BASELINE
    sleep 1
done
echo "layer chrome on $HL: ${LAYER_BASELINE:-none} (on $home_mon: ${HOME_CHROME:-none})"
if [ -z "$layer_settled" ]; then
    echo "note: his shell's layers on $HL had not settled after 40s. The baseline above" >&2
    echo "is the last reading, so the arrival check below may refuse a clean frame." >&2
fi

# --- the config the application is launched against --------------------------
#
# His own config directory, as a symlink farm with the app's own QSettings files
# copied and sanitised. That way
#
#   * the theme is still his — `kdeglobals`, `gtk-4.0/gtk.css` and fontconfig
#     are all read through the links, so the window is painted and typeset
#     exactly as his own launch paints it;
#   * the window opens where the compositor puts it, which is the output we
#     asked for, because there is no saved geometry to restore;
#   * Qt's write lands on the copy, so a run cannot leave a layout as the one
#     Jan opens tomorrow.
#
# Every `.conf` under the app's org directory is filtered rather than the one
# named in APPS, because an org directory holds more than one application's file
# — `justapagecreator` holds `PAGEdesigner.conf`, `PAGEcreator.conf` and
# `WEBcreator.conf` — and the cheap, exact thing is to treat them all the same.
if [ -z "$CFG" ] && [ -z "$HIS_CFG" ]; then
    CFG="$SHOT_TMP/config"
    mkdir -p "$CFG"
    for entry in "$XDGS_CONFIG_HOME"/*; do
        [ -e "$entry" ] || continue
        ln -s "$entry" "$CFG/$(basename "$entry")"
    done
    rm -f "$CFG/$ORG"
    mkdir -p "$CFG/$ORG"
    if [ -d "$XDGS_CONFIG_HOME/$ORG" ]; then
        for entry in "$XDGS_CONFIG_HOME/$ORG"/*; do
            [ -e "$entry" ] || continue
            base=$(basename "$entry")
            case "$base" in
                *.conf) grep -v '^\(geometry\|state\)=' "$entry" > "$CFG/$ORG/$base" || true ;;
                *)      ln -s "$entry" "$CFG/$ORG/$base" ;;
            esac
        done
    fi
    echo "safe config: $CFG (geometry and state dropped from $ORG/*.conf; his own files untouched)"
elif [ -n "$HIS_CFG" ]; then
    if [ "$RESTORES" = "geom" ]; then
        echo "warning: --his-config on $APP, whose MainWindow calls restoreGeometry()." >&2
        echo "His saved geometry is an absolute position on HDMI-A-2 and outranks the" >&2
        echo "compositor's choice of output. The window-monitor check below will refuse" >&2
        echo "the shot rather than let it stand on his screen." >&2
    fi
    echo "his config: $XDGS_CONFIG_HOME"
fi

# --- launch -------------------------------------------------------------------
#
# The application's own output goes beside the shot rather than to /dev/null. A
# screenshot shows where a thing ended up but never why. This redirect only
# catches anything because QT_FORCE_STDERR_LOGGING is exported at the top of the
# file — on its own it collects an empty file. Do not drop one without the other.
echo "=== app log: $OUT.log"
echo "=== $WHAT"
echo "    HOME=$XDGS_HOME XDG_CONFIG_HOME=${CFG:-$XDGS_CONFIG_HOME}"
if [ ${#LAUNCH[@]} -gt 1 ]; then echo "    args: ${LAUNCH[*]:1}"; fi
env HOME="$XDGS_HOME" \
    XDG_CONFIG_HOME="${CFG:-$XDGS_CONFIG_HOME}" \
    XDG_DATA_HOME="$XDGS_DATA_HOME" \
    XDG_STATE_HOME="$XDGS_STATE_HOME" \
    XDG_CURRENT_DESKTOP=Hyprland \
    QT_QPA_PLATFORM=wayland "${LAUNCH[@]}" >"$OUT.log" 2>&1 &
APP_PID=$!

# Generous, and it reports while it waits rather than looking hung. Nine
# seconds was the slowest of the seven measured here; the margin is for a
# loaded machine, not for the stall JAN-535 recorded — see below for why that
# one cannot happen on this path.
echo "waiting up to ${WAIT_SECS}s for a toplevel of pid $APP_PID"
launched_at=$SECONDS
first=""
while [ $(( SECONDS - launched_at )) -lt "$WAIT_SECS" ]; do
    sleep 0.5
    kill -0 "$APP_PID" 2>/dev/null || { echo "the application exited; see $OUT.log" >&2; exit 8; }
    if [ "$(ours 'len(w)')" -ge 1 ]; then first=$(( SECONDS - launched_at )); break; fi
done
[ -n "$first" ] || {
    echo "REFUSING TO SHOOT: no toplevel of pid $APP_PID after ${WAIT_SECS}s." >&2
    echo "Nothing was opened on Jan's screen. Raise --wait, or see $OUT.log." >&2
    exit 8
}
echo "first toplevel after ${first}s"
sleep "$SETTLE"

# The focus check above is not enough on its own, and this is the one that is
# actually load-bearing — see fact 5 in the header.
win_mon=$(ours "w[0]['monitor'] if w else -1")
if [ "$win_mon" != "$hl_id" ]; then
    echo "REFUSING TO SHOOT: the window is on monitor $win_mon, not $HL (id $hl_id)." >&2
    echo "A saved geometry has put it on Jan's screen. Drop --his-config, or pass" >&2
    echo "--config pointing at a copy of $ORG/$SETTINGS_APP.conf with no 'geometry=' line." >&2
    exit 5
fi

# Anything of Jan's standing on the output we are about to press or photograph.
#
# Geometric, not `c['monitor']==$hl_id`: a window dragged here with the workspace
# it belongs to still reports the monitor that workspace is bound to, so the
# label said "monitor 0" while the thing was plainly in the frame. Measured on
# JAN-504 — a shot came back with half the frame taken by his browser, his own
# conversation legible in it, past a check that had just reported the output clear.
intruders_on_hl() {
    j clients | python3 -c \
        "import json,sys
hx,hy,hw,hh = $hl_x,$hl_y,$hl_w,$hl_h
names=set()
for c in json.load(sys.stdin):
    if c.get('pid')==$APP_PID:
        continue
    x,y = c['at']; w,h = c['size']
    if x < hx+hw and x+w > hx and y < hy+hh and y+h > hy:
        names.add(c['class'] or '?')
print(','.join(sorted(names)))"
}


# --- what is actually on the output, which is the measurement -----------------
#
# Printed before the shot and independently of it, because this and not the
# picture is what answers "where did the Startup Assistant open relative to its
# host". A frame can be looked at and argued about; these are numbers out of the
# compositor. The host is the biggest of our toplevels; everything else of ours
# is reported as an offset from it, so a dialog that is centred, or deliberately
# placed clear of the page the way PAGEdesigner's was (JAN-452), says so here.
echo "=== toplevels of pid $APP_PID"
ours "'\n'.join(
    '  %-16s %-34s %5dx%-5d at %5d,%-5d mon=%s%s%s' % (
        c['class'], (c['title'] or '')[:34], c['size'][0], c['size'][1],
        c['at'][0], c['at'][1], c['monitor'],
        ' floating' if c.get('floating') else ' tiled',
        '' if i == 0 else '  [host-relative %+d,%+d; centre offset %+d,%+d]' % (
            c['at'][0]-w[0]['at'][0], c['at'][1]-w[0]['at'][1],
            (c['at'][0]+c['size'][0]//2)-(w[0]['at'][0]+w[0]['size'][0]//2),
            (c['at'][1]+c['size'][1]//2)-(w[0]['at'][1]+w[0]['size'][1]//2)))
    for i, c in enumerate(w))"

# --- the clicks, if any -------------------------------------------------------
#
# `ydotool` writes to uinput, so a click is global: it lands wherever the pointer
# is, in the compositor's own coordinate space, with no way to address a window.
# That is the same class of hazard the refusals above exist for and it is
# answered the same way — every point is translated out of the window's own
# coordinates and then checked to be inside the headless output before anything
# is pressed. A point whose arithmetic came out over one of Jan's monitors is
# REFUSED rather than clamped: an off-by-a-dock-width is a bug in the caller, and
# quietly moving the press somewhere safe would hide it and photograph the wrong
# thing.
if [ ${#CLICKS[@]} -gt 0 ]; then
    [ -S "${YDOTOOL_SOCKET:-$XDG_RUNTIME_DIR/.ydotool_socket}" ] || {
        # ydotoold advertises /tmp/.ydotool_socket in its own --help; the one in
        # this session listens under $XDG_RUNTIME_DIR, and every call fails
        # until YDOTOOL_SOCKET says so.
        echo "--click needs ydotoold; no socket at ${YDOTOOL_SOCKET:-$XDG_RUNTIME_DIR/.ydotool_socket}" >&2
        exit 6
    }
    # The monitor layout's bounding box used to be read and printed here. It was
    # ydotool's absolute range that made it meaningful — the request was a
    # fraction of the whole layout — and nothing is translated against it now
    # that the pointer is placed in compositor coordinates directly.
    for spot in "${CLICKS[@]}"; do
        intruders=$(intruders_on_hl)
        if [ -n "$intruders" ]; then
            echo "REFUSING TO CLICK: $HL also holds $intruders, which is not ours." >&2
            exit 7
        fi
        # Re-read the host's position for every click rather than translating
        # them all against one reading: a window arriving on this workspace
        # re-tiles ours under it, and the later clicks of a run that measured
        # once then land a half-window out. The BIGGEST of our toplevels, not
        # the first one Hyprland lists — a modal assistant is its own client,
        # and `next(...)` got the dialog's box one click and the window's the
        # next, a 460 px jump between two presses of the same run.
        read -r win_x win_y < <(ours "'%d %d' % (w[0]['at'][0], w[0]['at'][1])")
        gx=$(( win_x + ${spot%,*} ))
        gy=$(( win_y + ${spot#*,} ))
        if [ "$gx" -lt "$hl_x" ] || [ "$gy" -lt "$hl_y" ] \
           || [ "$gx" -ge $(( hl_x + hl_w )) ] || [ "$gy" -ge $(( hl_y + hl_h )) ]; then
            echo "REFUSING TO CLICK: window point $spot is $gx,$gy, which is outside" >&2
            echo "$HL (${hl_w}x${hl_h} at $hl_x,$hl_y) — that press would land on Jan's desktop." >&2
            exit 6
        fi
        echo "click $spot -> $gx,$gy"
        if ! aim_at "$gx" "$gy"; then
            echo "REFUSING TO CLICK: the pointer would not aim at $gx,$gy; it is at $cur_x,$cur_y." >&2
            exit 6
        fi
        # The bounds check above was on the arithmetic. This one is on the
        # pointer itself, which is the thing that is about to be pressed.
        if [ "$cur_x" -lt "$hl_x" ] || [ "$cur_y" -lt "$hl_y" ] \
           || [ "$cur_x" -ge $(( hl_x + hl_w )) ] || [ "$cur_y" -ge $(( hl_y + hl_h )) ]; then
            echo "REFUSING TO CLICK: the pointer is at $cur_x,$cur_y, outside $HL." >&2
            exit 6
        fi
        echo "  pointer on $cur_x,$cur_y"
        # A relative nudge, there and back, before the press.
        #
        # This was once load-bearing: `ydotool mousemove --absolute` warped the
        # compositor's cursor — `hyprctl cursorpos` proved it — without the
        # application getting a motion event out of it, so Qt still believed the
        # pointer was where it last saw it and delivered the press THERE. One
        # pixel of relative movement made it a real motion.
        #
        # `hl.dsp.cursor.move` does not have that problem: it delivers motion to
        # the client, measured both ways on JAN-551 — his shell's corner region
        # reacts to a bare warp, and the press lands on the button with these two
        # lines deleted. So this is no longer required, and it is kept anyway,
        # for one reason: a press that does not land is SILENT. The script writes
        # a perfectly plausible screenshot of a dialog nobody pressed and exits
        # 0, which is the JAN-504 failure. Two lines of relative motion are a
        # cheap hedge against that, and relative motion transits nothing, so it
        # cannot cost what the absolute aiming cost.
        ydotool mousemove -x 1 -y 0
        sleep 0.2
        ydotool mousemove -x -1 -y 0
        sleep 0.2
        # 0xC0 is ydotool's "left button down then up", and -D is the gap between
        # the two. Without it they go out back to back in the same instant and
        # nothing downstream treats that as a click.
        ydotool click -D 40 0xC0
        sleep 1
    done
fi

# --- the shot -----------------------------------------------------------------
#
# The focus handback used to be HERE, immediately above the capture, and moving
# it to below the capture is the fix for JAN-837. The reason it was here is
# still true and is still honoured — it is just honoured a second and a half
# later; see the comment on it where it now stands.
#
# What it cost where it was: deactivating our own window one line before
# photographing it starts `decoration:dim_inactive`, which is `true` in Jan's
# config at `dim_strength 0.050000` with `animations:enabled`. `grim` was handed
# the 5% dim in flight, at whatever point the intruder and layer checks between
# the two had left it, so the four shots `tools/shoot-site.sh` takes came out
# different every run -- `shot-hub.png` cd4b4b54 and then 466d01fe from one
# commit against one installed build -- while the geometry was stable to the
# pixel. Waiting for the dim to finish is not enough either: it settles to a
# value that is itself a LSB or two different each run, which is 3.3% of
# `shot-paint.png` changing on every pass.
#
# Measured, two full runs of `tools/shoot-site.sh --only shot-paint.png` with
# the window left active for the capture: **zero** differing pixels outside the
# 28x24 box the mouse cursor stood in. Nothing else in the frame moves at all.
# So the rendering was reproducible the whole time and the dim was the only
# thing between this script and a byte-diff that means something.
intruders=$(intruders_on_hl)
if [ -n "$intruders" ]; then
    echo "REFUSING TO SHOOT: $HL also holds $intruders, which is not ours." >&2
    echo "A frame of that output would photograph one of Jan's windows." >&2
    exit 7
fi

# Rounding off, on our own windows, for this capture.
#
# `decoration:rounding` is 18 on this box (`rounding_power` 2.5), so the
# compositor cuts a squircle out of each corner of the window and then does not
# paint the ~90 px it has carved away -- while those pixels stay INSIDE the
# window's own box, which is the frame. So `grim` is handed four corners of
# whatever was last in this output's buffer: the stale-buffer hazard the note
# below is about, arriving inside the rectangle rather than beside it, where
# the `uncovered` count cannot see it. That count reasons about window boxes,
# and a box contains its own rounded corner.
#
# Measured on `shot-movie.png`, two runs from one commit with the dim fix and
# the seeded clip already in: 353 differing pixels out of 1862x1068, every one
# of them within 18 px of a corner and nothing else in the frame differing at
# all. It is the last of the four files to go byte-identical.
#
# Per-window via `set_prop` and addressed through `ours`, so Jan's windows keep
# their rounding -- `decoration:rounding 0` is global and would square every
# window on his desktop for the minute a site re-shoot takes. Nothing is
# restored afterwards because the only windows altered are the ones this script
# is about to kill.
#
# The shots come out square-cornered, and the site is where that belongs:
# `docs/style.css` already draws them under `img.shot { border-radius: 8px }`,
# so an 18 px corner baked into the file was being clipped by an 8 px one in
# CSS, which is what put a dark notch just inside the curve of every shot.
for addr in $(ours "' '.join(c['address'] for c in w)"); do
    lua "hl.dsp.window.set_prop{window='address:$addr', prop='rounding', value=0}" \
        >/dev/null 2>&1 || true
done

# A rectangle round OUR windows, not the whole output, and this is not a framing
# preference.
#
# A headless output is never painted where no surface covers it, so `grim -o`
# returns whatever was last in that part of the compositor's buffer — and on this
# box that was a frame of Jan's own screen, his browser and his conversation in
# it, frozen and legible down the left third of three successive shots.
# `hyprctl clients` reports no window there because there IS no window there; it
# is the buffer, and no check against the window list can see it. So `--frame
# output` is kept for diagnosis and is not the default.
#
# `union` is the default because the question this script exists for is about two
# windows, a host and a dialog, and a frame of one of them cannot answer it. The
# union of our boxes can still contain buffer, in the one case where our boxes do
# not tile: so the uncovered area is computed and reported rather than left for
# someone to mistake for a rendering.
case "$FRAME" in
    output) frame_x=$hl_x; frame_y=$hl_y; frame_w=$hl_w; frame_h=$hl_h; uncovered=-1
            echo "frame: the whole of $HL — any part of it no window covers is stale buffer" ;;
    window) read -r frame_x frame_y frame_w frame_h < \
                <(ours "'%d %d %d %d' % (w[0]['at'][0], w[0]['at'][1], w[0]['size'][0], w[0]['size'][1])")
            uncovered=0
            echo "frame: the host window, ${frame_w}x${frame_h} at $frame_x,$frame_y" ;;
    # The union, plus how much of it no window of ours covers. Exact rather
    # than estimated: the distinct box edges cut the union into a grid, and a
    # cell counts as covered when some box contains it whole.
    union)  read -r frame_x frame_y frame_w frame_h uncovered < <(ours "union(w)")
            echo "frame: every toplevel of ours, ${frame_w}x${frame_h} at $frame_x,$frame_y" ;;
esac
if [ "$uncovered" -gt 0 ]; then
    echo "note: ${uncovered} px of that rectangle is covered by no window of ours." >&2
    echo "Those pixels are stale compositor buffer, not a rendering. The numbers in" >&2
    echo "the table above are the measurement; the frame is the illustration." >&2
fi
# The pointer, off the frame and still on this output.
#
# On a headless output there is no hardware cursor plane, so Hyprland composites
# the cursor into the framebuffer and `grim` returns it whether or not it is
# asked for it -- there is no `-c` here and the cursor is in the picture anyway.
# It never showed up in a committed shot because the focus handback used to warp
# the pointer onto Jan's monitor on its way past; now that the handback is below
# the capture, the pointer has to be moved on purpose. It is worth doing on its
# own account: the cursor was a 28x24 arrow one run and a pointing hand the
# next, which is a difference no byte-diff should have to forgive.
#
# Parked in the WIDEST margin of the output the frame does not cover, and on
# this output rather than on his: moving it to his screen is what the handback
# does, and `input:follow_mouse` is 1 with `mouse_refocus` true, so a pointer
# that lands on one of his windows takes the focus with it and dims ours again.
# Empty output is not a window and takes nothing.
#
# Top and bottom margins are entered at the output's horizontal centre and left
# and right ones at its vertical centre, which is what keeps this clear of the
# top-left 250x5 hot corner that JAN-551 is about: the two candidates that could
# be within 250 px of the left edge are both pinned to y = centre.
read -r park_x park_y < <(python3 -c "
fx,fy,fw,fh = $frame_x,$frame_y,$frame_w,$frame_h
hx,hy,hw,hh = $hl_x,$hl_y,$hl_w,$hl_h
room = []
if fy-hy         >= 8: room.append(((fy-hy)*hw,       hx+hw//2,            hy+(fy-hy)//2))
if (hy+hh)-(fy+fh) >= 8: room.append((((hy+hh)-(fy+fh))*hw, hx+hw//2,      (fy+fh)+((hy+hh)-(fy+fh))//2))
if fx-hx         >= 8: room.append(((fx-hx)*hh,       hx+(fx-hx)//2,       hy+hh//2))
if (hx+hw)-(fx+fw) >= 8: room.append((((hx+hw)-(fx+fw))*hh, (fx+fw)+((hx+hw)-(fx+fw))//2, hy+hh//2))
room.sort(reverse=True)
print('%d %d' % (room[0][1], room[0][2]) if room else '- -')")
if [ "$park_x" = "-" ]; then
    echo "note: the frame covers the whole of $HL, so there is nowhere on it to park the" >&2
    echo "pointer. The cursor is in the picture and the shot is not reproducible." >&2
elif aim_at "$park_x" "$park_y"; then
    echo "pointer parked at $park_x,$park_y, off the frame"
else
    echo "REFUSING TO SHOOT: the pointer would not park at $park_x,$park_y; it is at" >&2
    echo "$cur_x,$cur_y. The cursor is composited into this output, so that is a" >&2
    echo "mouse pointer somewhere in the frame." >&2
    exit 6
fi

arrived=$(comm -13 <(tr ';' '\n' <<<"$LAYER_BASELINE" | sed 's/^ *//' | sort -u) \
                   <(layers_on "$frame_x" "$frame_y" "$frame_w" "$frame_h" | tr ';' '\n' | sed 's/^ *//' | sort -u))
if [ -n "$arrived" ]; then
    echo "REFUSING TO SHOOT: $(tr '\n' ' ' <<<"$arrived")arrived on $HL after launch and is" >&2
    echo "over the frame. It is a layer surface, so it is in no client list and the" >&2
    echo "checks above cannot see it; it is his shell, and it is in the picture." >&2
    layers_on "$frame_x" "$frame_y" "$frame_w" "$frame_h" 1 >&2
    exit 7
fi
echo "layers over the frame: $(layers_on "$frame_x" "$frame_y" "$frame_w" "$frame_h" 1)"

# Captured until two consecutive frames are byte-identical, rather than once.
#
# The dim is out of the way by now and the pointer is off the frame, so this is
# the backstop rather than the fix: it is what makes "nothing in this picture is
# still moving" a thing the script checked instead of a thing it assumed.
# `--settle` is an assumption of exactly that kind — it was raised from 4 to 8
# in `tools/shoot-site.sh` because movie.py holds `Opened <path>` in the status
# bar for 4000 ms, and 8 is a number that happened to be enough rather than a
# measurement. This costs one extra capture on a frame that was already still
# and closes over any animation anybody adds later, in this repo or in his
# shell. It settles on the second capture.
#
# Byte equality and not a tolerance, for the same reason the 92 template
# previews in `tools/check-site-fresh.py` are strict: the whole point of the
# card this comes from is that a byte-diff should mean something here, and a
# tolerance on the settling end would put the slack straight back.
#
# A frame that never settles is reported and the last capture kept: the picture
# is no worse than the one this script used to take, and the operator is told
# the byte-diff cannot be trusted for it rather than left to find out from a
# `git status` that churns all four files on every pass.
grim_frame() {  # grim_frame <path>
    grim -g "$frame_x,$frame_y ${frame_w}x${frame_h}" "$1"
}
settle_prev="$SHOT_TMP/frame-prev.png"
settle_cur="$SHOT_TMP/frame.png"
grim_frame "$settle_prev"
frames=1
settled=""
for _ in $(seq 1 24); do
    sleep 0.5
    grim_frame "$settle_cur"
    frames=$(( frames + 1 ))
    if cmp -s "$settle_prev" "$settle_cur"; then settled=1; break; fi
    mv "$settle_cur" "$settle_prev"
done
if [ -n "$settled" ]; then
    cp "$settle_cur" "$OUT"
    echo "frame settled after $frames captures"
else
    cp "$settle_prev" "$OUT"
    echo "note: the frame was still changing after $frames captures (12s). The shot is" >&2
    echo "the last of them and is not reproducible, so a byte-diff against it is not a" >&2
    echo "staleness test. Something on this output is still animating." >&2
fi

# The focus, home. This is the handback that used to sit above the capture; see
# the head of this section for what it cost there.
#
# It has to happen and the reason has not changed: every window Jan opens while
# the focus is here opens HERE, on a workspace he cannot see. It cannot go any
# EARLIER than this -- a dimmed window is an unreproducible window, which is the
# card -- and it cannot go any earlier than the clicks either, because an
# unfocused window spends the first press activating itself, so a --click sent
# after the handback aims correctly, lands correctly and does nothing.
#
# What moving it down actually costs is the length of the settle loop, which is
# about 1.5s on a frame that settles on the second capture. The focus was
# already away from his monitor for the launch and the whole of --settle -- ten
# seconds and more -- so this is a few percent more of an exposure the script
# has always had, and `cleanup` repeats both calls on every exit path including
# the failure ones.
lua "hl.dsp.focus{monitor='$home_mon'}" >/dev/null 2>&1 || true
lua "hl.dsp.focus{workspace=$home_ws}"  >/dev/null 2>&1 || true

echo "wrote $OUT — $(python3 -c "
import struct
d = open('$OUT','rb').read(24)
print('%dx%d PNG' % struct.unpack('>II', d[16:24])
      if d[:8] == b'\x89PNG\r\n\x1a\n' else 'NOT A PNG')")"
