#!/usr/bin/env python3
"""Is a checked tool an icon on a chip, or a solid block?

Jan, twice on 20 December (JAN-883, then JAN-886 in PAGEdesigner): *"the black
boxes in the white tabs is still a problem"*. A checked toggle was filled with
the scheme's `Highlight` straight through, and on a scheme whose highlight is far
below its own chrome that paints a saturated plate *under* the bar with a pale
glyph knocked out of it. At 16px the glyph is a few percent of the control, so
what a person sees is the plate: a solid dark box in a light panel.

    tools/check-checked-plate.py             # non-zero if a checked tool is a block
    tools/check-checked-plate.py --verbose   # print the per-arm table

**Why the obvious guards cannot see this.** A contrast ratio cannot: it is the
same pair of colours either way round, and PAGEdesigner's broken light window
measured 7.68:1 and passed its ink floor. Nor does a share threshold separate it
-- "plate at full saturation" is 60.7% of the control on the arm that *works*,
and asking for 15% of glyph ink over a whole control fails a legitimate 16px icon
in a 28px button, which is 10.7%. Both of those are numbers that would have to be
tuned until the fixtures passed, which is the shape of a guard that proves
nothing.

What separates fault from fix on **both** polarities, with no number to tune, is
which of the two marks is the dark one. A checked control is always a pale plate
carrying dark ink: on Jan's dark scheme the plate is `#c2c1ff` at L* 80 with
`#2a2a60` at L* 20 on it, and on a light scheme after JAN-889 it is `#dfc6b2` at
L* 81 with `#221a14` at L* 10. Before the fix the light arms had it the other way
round -- `#595992` at L* 40 under `#e5e1e7` at L* 90. So the assertion is an
inequality between the two marks rather than a threshold, and it is the same
assertion on every scheme.

The arithmetic underneath it -- `FLAT_PLATE_MAX_DROP`, and that no dark scheme
moved -- is asserted by `tools/check-flat.py --live`, off the same two fixtures
through the same two arms. This file is the picture: a real window, built, worn
and grabbed, because a token that is computed correctly and then not painted is
the fault this suite has had twice (JAN-218, JAN-751).

Runs headless on the offscreen platform, one subprocess per app: a QApplication
cannot be torn down and rebuilt in one interpreter, and six of these windows in
one process would share a palette.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: Which app builds its window under which name, and nothing else: the check
#: finds the checked tools itself rather than being told where they are, so an
#: app that grows another toolbar is covered the day it does.
#:
#: `collectionofapps` is absent and that is not an oversight -- the launcher is a
#: list of applications with no checkable tool in it at all, so there is no plate
#: to measure. It is named here in prose rather than left silently out.
WINDOWS = {
    "digitalartist": "Main",
    "draw": "Main",
    "movie": "Main",
    "paint": "Main",
    "pagecreator": "MainWindow",
    "webcreator": "MainWindow",
}

PROBE = r'''
import importlib.util, json, os, sys
from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QToolButton

app_name, main_name, repo = sys.argv[1], sys.argv[2], sys.argv[3]
# PAGEcreator and WEBcreator open a modal Startup Assistant off a timer after
# show(), and pumping the event loop below enters its exec() and never comes
# back -- measured here as a run that sat in ppoll with the window half built.
# Both honour these; `check-dock-chrome.py` passes the same pair for the same
# reason, which is where this line comes from.
sys.argv.extend(['--no-startup', '--no-assistant'])
qapp = QApplication(['check-checked-plate'])
path = os.path.join(repo, 'apps', app_name, app_name + '.py')
# PAINTcanvas imports its organiser out of its own directory.
sys.path.insert(0, os.path.dirname(path))
spec = importlib.util.spec_from_file_location(app_name + 'mod', path)
mod = importlib.util.module_from_spec(spec)
sys.modules[app_name + 'mod'] = mod
spec.loader.exec_module(mod)


def wear(pal):
    """Put the scheme on and run the restyle a real scheme change runs.

    The palette alone is not enough offscreen: a child of a QMainWindow is not
    delivered the PaletteChange `flat_restyle` listens for, only a top-level is
    (measured on JAN-757). Driving every recorded restyle is the path a real
    change takes, so what is grabbed below is what a scheme switch produces and
    not what build time happened to leave behind.
    """
    qapp.setPalette(pal)
    mod.theme_repolish()
    for w in qapp.allWidgets():
        restyle = getattr(w, '_flat_restyle', None)
        if restyle is not None:
            try:
                restyle()
            except RuntimeError:
                pass
    qapp.sendPostedEvents()
    qapp.processEvents()


def arms():
    """The two fixtures through both arms of the Appearance control.

    The fixtures and not a (window, text) pair, because this is the one rule in
    the kit whose input is `Highlight`, and the mirrored arm's highlight is not
    the published one -- `theme_mirror_accent` puts it back on `inversePrimary`.
    """
    out = []
    for fixture in ('scheme-dark.json', 'scheme-light.json'):
        scheme = mod.theme_read_scheme(os.path.join(repo, 'tools', 'fixtures', fixture))
        published = mod.theme_palette_from_scheme(scheme)
        out.append((fixture + ' as published', published))
        out.append((fixture + ' mirrored',
                    mod.theme_mirror_palette(published, scheme)))
    return out


def marks(img, radius):
    """(plate, glyph_share) read off one grabbed control.

    The plate is the commonest colour in the region -- which is what makes this
    fault a fault: the fill is most of a checked control and a 16px glyph is a
    few percent of it, so the plate is the mark a person sees first.

    **The four corners are skipped**, `radius` square of each. The plate is drawn
    with `FLAT_R_CARD` of rounding, so the window shows through outside the arc,
    and on the first run of this file those corner pixels were being reported as
    the glyph -- a plate at L* 83 "carrying ink" at L* 95, which is the window
    behind the button. Skipping the corner squares is exact rather than
    approximate: it is the only part of the rectangle the fill does not claim.

    The share is everything more than halfway from the plate to the furthest mark
    in it, and it is **reported and not asserted**. It is here because it is the
    number somebody would reach for -- and it does not work: 2.9% is a correct
    16px glyph and so is 8.5%, while PAGEdesigner's broken window measured 60.7%
    of plate on the arm that was *right*. A threshold across that range is a
    threshold tuned until the fixtures pass.
    """
    tally = {}
    w, h = img.width(), img.height()
    for y in range(h):
        for x in range(w):
            if (x < radius or x >= w - radius) and (y < radius or y >= h - radius):
                continue
            c = QColor(img.pixel(x, y)).name()
            tally[c] = tally.get(c, 0) + 1
    if not tally:
        return None, 0.0
    plate = max(tally, key=tally.get)
    lp = mod.flat_lstar(plate)
    span = max(abs(mod.flat_lstar(c) - lp) for c in tally)
    share = sum(n for c, n in tally.items()
                if abs(mod.flat_lstar(c) - lp) > span / 2)
    return plate, share / sum(tally.values())


win = getattr(mod, main_name)()
win.resize(1280, 820)
win.show()
# The studio tabs and the pin states finish on a 0ms timer; without these the
# window read back is the one from halfway through startup.
for _ in range(8):
    qapp.processEvents()


def tools():
    """The checkable tools on screen, found again on every arm.

    Found and not named, so a bar added later is covered without this file being
    edited. Found *again* per arm because a restyle can rebuild them: PAGEcreator
    and WEBcreator reflow their tool rail into a second bar, and a list taken
    before the first scheme change comes back
    `Internal C++ object (QToolButton) already deleted` after it (measured here).

    Big enough to carry a glyph, and inside the window: `shot_of` reads the
    window's own pixels, so a button scrolled out of the viewport would be a grab
    of whatever is at those coordinates instead.
    """
    out = []
    for b in win.findChildren(QToolButton):
        if not (b.isCheckable() and b.isVisible()):
            continue
        if b.width() < 20 or b.height() < 20:
            continue
        at = b.mapTo(win, QPoint(0, 0))
        if (at.x() < 0 or at.y() < 0 or at.x() + b.width() > win.width()
                or at.y() + b.height() > win.height()):
            continue
        out.append(b)
    return out


def shot_of(b):
    """The control, grabbed out of the window rather than on its own.

    A QToolButton in this kit is `background:transparent` until it is checked,
    and `QWidget.grab()` does not clear the pixmap it paints into -- a control
    grabbed alone comes back #000000 wherever it does not paint, which reads as a
    plate at L* 0 and fails this check for the wrong reason (measured, first run
    of this file). The window paints its own background, so the region the
    control occupies *in the window* is the pixels a person sees.
    """
    return win.grab(QRect(b.mapTo(win, QPoint(0, 0)), b.size())).toImage()


def bar_under(b):
    """The surface the control is cut into, off the window's pixels beside it.

    Two pixels to its left at mid-height. `flat_toolbar` puts 3px of padding and
    2px of spacing round each tool, so that lands on the bar and not on the
    neighbour -- and for a tool in a panel rather than a bar it lands on the
    panel, which is the right answer for the same reason: the rule is about the
    surface the plate is cut into, whichever surface that is.
    """
    at = b.mapTo(win, QPoint(0, 0))
    x = max(0, at.x() - 2)
    img = win.grab(QRect(x, at.y() + b.height() // 2, 1, 1)).toImage()
    return QColor(img.pixel(0, 0)).name()


# Every checkable tool on screen, not a sample. The plate is one token, so in
# principle one control would do -- but the thing that goes wrong is a control
# the kit never reaches at all, and only looking at all of them finds that.
#
# **Which of those a control is, is decided by measuring and not by structure.**
# "Is it inside a QToolBar" looked like the test and is wrong: DIGITALartist's
# six tool pads are in a plain layout and are painted correctly all the same,
# because that app states `QToolButton:checked` in its own window-wide sheet and
# that sheet goes through the kit. So a control whose painted fill *is*
# `flat_plate_colour()` is held to the rule, and one whose fill is something else
# is a control the kit does not reach -- counted in `LOOSE`, named, and left to
# the card named there.
rows, faults, loose_names = [], [], set()
measured = 0
for arm, pal in arms():
    wear(pal)
    taken = 0
    for b in tools():
        # One at a time, and put back. Most of these rails are one exclusive
        # QActionGroup, so checking them all leaves exactly the last one checked
        # and reads the bar's own fill off every other -- which is what the first
        # run of this file reported as a plate at the window tone.
        was = b.isChecked()
        b.setChecked(True)
        qapp.processEvents()
        if not b.isChecked():
            continue                      # a group refused it; it is not a plate
        plate, share = marks(shot_of(b), mod.FLAT_R_CARD)
        bar = bar_under(b)
        acts = b.actions()
        label = (b.text() or b.toolTip() or b.objectName()
                 or (acts[0].text() if acts else '') or '(unnamed)')
        b.setChecked(was)
        qapp.processEvents()
        if plate is None:
            continue
        want = mod.flat_plate_colour().name()
        if plate != want:
            loose_names.add(label[:40])
            continue
        taken += 1
        measured += 1
        ink = mod.flat_plate_ink(plate).name()
        lp, li, lb = (mod.flat_lstar(plate), mod.flat_lstar(ink),
                      mod.flat_lstar(bar))
        rows.append(dict(arm=arm, tool=label[:28], plate=plate, bar=bar, ink=ink,
                         Lplate=round(lp, 2), Link=round(li, 2), Lbar=round(lb, 2),
                         drop=round(lb - lp, 2), glyph_share=round(share, 4)))

        # **Which of the two marks is the dark one.** The plate is off the
        # pixels and the ink is the colour the kit puts on that plate, and that
        # is the right pairing rather than a second pixel read: several of these
        # tools wear a colour emoji as their glyph, where the darkest pixel in
        # the control is the emoji's own outline and not the window's ink at all
        # (DIGITALartist's water drop measured #b3e2fb, *lighter* than its
        # plate). The question is which of the two colours the window chose is
        # the dark one; that the chosen plate is the one actually painted is the
        # `plate != want` branch above.
        if lp <= li:
            faults.append(
                f'{app_name} ({arm}): the checked tool {label[:28]!r} paints a plate '
                f'{plate} at L* {lp:.2f} and the ink on it is {ink} at L* {li:.2f} '
                f'-- the plate is the darker of the two marks, so the control reads '
                f'as a block and not as an icon on a chip (JAN-889)')
        # And the rule itself, on the surface the plate is actually cut into.
        if lb - lp > mod.FLAT_PLATE_MAX_DROP:
            faults.append(
                f'{app_name} ({arm}): the checked tool {label[:28]!r} sits '
                f'{lb - lp:.2f} L* below the {bar} it is cut into, past '
                f'FLAT_PLATE_MAX_DROP of {mod.FLAT_PLATE_MAX_DROP} -- a hole in the '
                f'bar rather than a lift of it')
    if not taken:
        faults.append(f'{app_name} ({arm}): not one checked control came out wearing '
                      f'flat_plate_colour(), so this arm measured nothing')
print(json.dumps(dict(tools=measured, rows=rows, faults=faults,
                      loose=sorted(loose_names))))
'''


def run(app: str, main: str) -> dict:
    home = tempfile.mkdtemp(prefix=f"check-plate-{app}-")
    env = dict(
        os.environ,
        HOME=home,
        XDG_CONFIG_HOME=os.path.join(home, ".config"),
        QT_QPA_PLATFORM="offscreen",
        JUSTA_THEME="auto",
    )
    r = subprocess.run([sys.executable, "-c", PROBE, app, main, REPO],
                       capture_output=True, text=True, timeout=600, env=env)
    if r.returncode != 0:
        last = [ln for ln in r.stderr.strip().splitlines() if ln.strip()]
        return {"tools": 0, "rows": [], "loose": [],
                "faults": [f"{app}: the window could not be measured -- "
                           f"{last[-1] if last else 'no output'}"]}
    return json.loads(r.stdout.strip().splitlines()[-1])


#: Checked controls the kit does not paint, per app -- measured, as the probe
#: explains: a checkable QToolButton whose painted fill is not
#: `flat_plate_colour()`, so something else is styling it. A two-way ratchet, the
#: same shape as
#: `check-flat.py`'s REMAINING: a number that goes **up** is a new unreachable
#: control and fails, and one that goes **down** fails too, with the figure to
#: paste back, so a budget cannot quietly rust at a number nobody has re-read.
#:
#: **This is a separate gap from JAN-889 and it is not fixed here.** Measured on
#: both fixtures through both arms, these paint a tone step rather than a plate:
#: MOVIEmaker's Storyboard toggle comes out `#171717` on a `#0d0d0d` window, 4.10
#: L* of separation where the look's own floor off a surface is 8.0, so on Jan's
#: own scheme a checked filter chip barely reads as checked. It is the opposite
#: end of the same rule -- the plate's **floor** rather than its ceiling -- and it
#: wants a kit helper for a standalone checkable tool, which is three apps' worth
#: of widgets and a card of its own. Named and counted here so that it cannot
#: grow while it waits, and so that the day it is closed these are all zeroes.
#:
#: `webcreator` went 10 -> 4 on 24 December 2026 (JAN-1009): the How to fold-out
#: heading went when How to became a tab, and the five Assets filter chips moved
#: into the scrolling row the buttons above them use, whose sheet paints them.
LOOSE = {
    "digitalartist": 0,
    "draw": 0,
    "movie": 1,
    "paint": 0,
    "pagecreator": 9,
    "webcreator": 4,
}


def main() -> int:
    verbose = "--verbose" in sys.argv[1:]
    only = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--only=")), None)
    faults: list[str] = []
    counted = []
    for app, cls in WINDOWS.items():
        if only and app != only:
            continue
        print(f"  building {app}...", file=sys.stderr, flush=True)
        got = run(app, cls)
        faults += got["faults"]
        counted.append(f'{app} {got["tools"]}')
        if not got["tools"]:
            faults.append(f"{app}: no checkable tool was found in the built window, "
                          f"so this run measured nothing -- a vacuous pass is not a "
                          f"pass")
        loose, budget = got.get("loose", []), LOOSE[app]
        if len(loose) > budget:
            faults.append(f"{app}: {len(loose)} checked control(s) the kit does not "
                          f"paint, budget is {budget} -- a new one went in: "
                          f"{', '.join(sorted(loose))}")
        elif len(loose) < budget:
            faults.append(f'{app}: down to {len(loose)} control(s) the kit does not '
                          f'paint; set LOOSE["{app}"] = {len(loose)}')
        elif loose and verbose:
            print(f"\n{app}: {len(loose)} control(s) the kit does not paint (LOOSE, "
                  f"not a fault here): {', '.join(sorted(loose))}")
        if verbose:
            print(f"\n{app}: {got['tools']} checked control(s) on the plate")
            seen = set()
            for row in got["rows"]:
                key = (row["arm"], row["plate"], row["bar"], row["ink"])
                if key in seen:
                    continue           # one line per distinct pair, not per tool
                seen.add(key)
                print(f"  {row['arm']:34} bar {row['bar']} L*{row['Lbar']:6.2f}"
                      f"   plate {row['plate']} L*{row['Lplate']:6.2f}"
                      f"   drop {row['drop']:+6.2f}"
                      f"   ink {row['ink']} L*{row['Link']:6.2f}"
                      f"   glyph {row['glyph_share'] * 100:5.2f}%")

    print("note: the launcher has no checkable tool in any of its windows, so there "
          "is no plate in it to measure (WINDOWS says so by name)")
    if faults:
        print(f"\n{len(faults)} fault(s):", file=sys.stderr)
        for f in faults:
            print("  " + f, file=sys.stderr)
        print("\nA checked control is a pale plate carrying dark ink, on every scheme:"
              "\nthat is dark mode's own shape and it is what a light scheme has to"
              "\nreach as well. The fill is `flat_plate_colour()` and the rule is"
              "\n`FLAT_PLATE_MAX_DROP`, both in the flat chrome kit; the arithmetic"
              "\nbehind them is `tools/check-flat.py --live`.", file=sys.stderr)
        return 1
    print(f"checked plate: OK -- {', '.join(counted)} checkable tools, each a pale "
          f"plate carrying dark ink on both fixtures through both arms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
