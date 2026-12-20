#!/usr/bin/env python3
"""Is the Assets panel's button row as tall as its buttons, or as tall as two
scroll bars it never shows?

    tools/check-row-height.py            # both halves
    tools/check-row-height.py --live     # build the windows and measure the row
    tools/check-row-height.py --source   # read the helper, without Qt

What this is the guard for
--------------------------
WEBcreator's Assets panel header rendered **3px taller in about one run in six**,
and the 1.1% of `docs/assets/screenshot.png` that moved with it (a 188x309 block,
21597 pixels) made a fresh shot read as *STALE* against the committed one with
nothing in the app changed (JAN-865). `tools/shoot-site.sh`'s header had to carry
a caveat telling the reader to shoot `screenshot.png` twice before believing a
lone failure on it.

The cause was not settling time, which is why waiting longer never reached it.
`_hscroll_row()` drops its row of buttons into a `QScrollArea` with both bars
`ScrollBarAlwaysOff`, and left the height to the base class. A QScrollArea's
`minimumSizeHint()` is

    verticalScrollBar().sizeHint().height() + horizontalScrollBar().sizeHint().height()

-- room for two scroll bars, reserved whether or not either is ever drawn. Those
two numbers are not constants. `flat_scroll()` puts an application-wide sheet on
that narrows every bar to `FLAT_SCROLL_W`, and `main()` sets it **after**
`show()`, so there is a window in which one bar has been re-polished against the
sheet and the other has not. Measured on WEBcreator's own Assets panel, with the
four reachable states of that sheet:

    both bars Fusion            54 + 14 = 68
    vertical narrowed only      42 + 14 = 56   <- the committed screenshot
    horizontal narrowed only    54 +  8 = 62   <- the one run in six, +6
    both bars narrowed          42 +  8 = 50

The buttons are centred in that box, so a 56 -> 62 box moves them 3px and moves
everything below them 6px: exactly the band table on the card. Both states are
*stable* once latched, which is why the shooter capturing until two consecutive
frames agree could never see it -- each state agrees with itself immediately.

Why the check is written this way
---------------------------------
**The live half does not try to reproduce a coin flip.** Shooting until the odd
state turns up is what made this card hard to close: one run in six cannot prove
a fix, and no number of green shoots is conclusive either. So this asks the
question the flip is *made of* instead -- it walks the row through all four
scroll-bar states above and requires the row's height, and the thumbnail grid's
y, to be the same in every one. A row that cannot hear the scroll bars cannot
flip with them, and that is deterministic in a single run.

It also requires the height to equal the tallest widget in the row. "Constant"
alone would pass a row frozen at some wrong number.

**The source half is here because the live half can be satisfied by accident.**
What holds the height is two small `sizeHint`/`minimumSizeHint` overrides inside
`_hscroll_row`, and they read like scaffolding -- the kind of thing a tidying
pass deletes. The static pass requires them, by name, in every app that has the
helper, so deleting them fails on the commit that does it rather than three
screenshot refreshes later.

**Both apps, because it is one helper copied twice.** PAGEcreator has
`_hscroll_row` character-for-character and the same four Assets buttons in it. It
is not photographed for the site, so nothing would have reported it there.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: The apps carrying `_hscroll_row`. Add one here when a third copy appears --
#: or better, move the helper somewhere all of them share.
APPS = ("webcreator", "pagecreator")

#: The four reachable states of flat_scroll()'s application sheet, by the only
#: part of it that reaches a size: the width of the vertical bar and the height
#: of the horizontal one. The middle two are the partly-polished moments the
#: card is about; they are not hypothetical, they are what 56 and 62 were.
SHEETS = (
    ("both bars Fusion", ""),
    ("vertical narrowed only", "QScrollBar:vertical{width:8px;}"),
    ("horizontal narrowed only", "QScrollBar:horizontal{height:8px;}"),
    ("both bars narrowed", "QScrollBar:vertical{width:8px;}"
                           "QScrollBar:horizontal{height:8px;}"),
)


def source_faults() -> list[str]:
    """The overrides have to be in the helper, in every app that has it."""
    bad = []
    for app in APPS:
        path = ROOT / "apps" / app / f"{app}.py"
        text = path.read_text(encoding="utf-8")
        m = re.search(r"\n    def _hscroll_row\(.*?\n    def ", text, re.S)
        if not m:
            bad.append(f"{app}: no _hscroll_row() to check")
            continue
        body = m.group(0)
        for want, why in (
            (r"class HScrollRow\(QScrollArea\)",
             "the QScrollArea subclass that holds the height"),
            (r"def sizeHint\(self\)", "its sizeHint() override"),
            (r"def minimumSizeHint\(self\)", "its minimumSizeHint() override"),
        ):
            if not re.search(want, body):
                bad.append(f"{app}: _hscroll_row() has lost {why}. Without it the "
                           f"row's height is two scroll bars' sizeHint again, and "
                           f"those move under it (JAN-865)")
        if re.search(r"QSizePolicy\.Maximum\)\s*$", body, re.M):
            bad.append(f"{app}: _hscroll_row()'s scroll area is back on "
                       f"QSizePolicy.Maximum -- a layout with spare height will "
                       f"stretch the row again (JAN-865)")
    return bad


def live_faults(app: str) -> list[str]:
    """Build the app's real window and walk its Assets row through SHEETS."""
    from PySide6.QtWidgets import QApplication, QWidget, QScrollArea, QPushButton

    path = ROOT / "apps" / app / f"{app}.py"
    # Both apps open a modal Startup Assistant from a timer after show(); pumping
    # the loop below would enter its exec() and never come back.
    sys.argv.extend(["--no-startup", "--no-assistant"])
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(app, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[app] = mod
    spec.loader.exec_module(mod)

    qapp = QApplication.instance() or QApplication([])
    mod.theme_follow_desktop(qapp)
    win = mod.MainWindow()
    win.resize(1500, 950)
    win.show()
    for _ in range(8):
        qapp.processEvents()

    panel = next((c for c in win.findChildren(QWidget)
                  if c.objectName() == "assetpanel"), None)
    if panel is None:
        return [f"{app}: no #assetpanel in the window -- this guard cannot see "
                f"the row it is about"]
    lay = panel.layout()
    box = lay.itemAt(1).widget()
    area = next(iter(box.findChildren(QScrollArea)), None)
    if area is None:
        return [f"{app}: the Assets row is not a scroll area any more; re-read "
                f"this guard before deleting it"]
    grid = lay.itemAt(4)

    seen = {}
    for name, css in SHEETS:
        qapp.setStyleSheet(css)
        for _ in range(4):
            qapp.processEvents()
        bars = (area.verticalScrollBar().sizeHint().height(),
                area.horizontalScrollBar().sizeHint().height())
        seen[name] = (box.height(), grid.geometry().y(), bars)

    bad = []
    heights = {h for h, _y, _b in seen.values()}
    grid_ys = {y for _h, y, _b in seen.values()}
    if len(heights) > 1 or len(grid_ys) > 1:
        bad.append(f"{app}: the Assets row is still read off its scroll bars -- "
                   f"{len(heights)} different heights across four states of "
                   f"flat_scroll()'s sheet, so which one a run gets is a race "
                   f"against show() (JAN-865):")
        for name, (h, y, bars) in seen.items():
            bad.append(f"    {name:<26} row {h}px, grid at y={y}  "
                       f"(bars {bars[0]} + {bars[1]})")

    tallest = max([w.sizeHint().height()
                   for w in area.widget().findChildren(QPushButton)] or [0])
    row_h = next(iter(heights)) if len(heights) == 1 else None
    if row_h is not None and tallest and row_h != tallest:
        bad.append(f"{app}: the Assets row is a constant {row_h}px but its "
                   f"tallest button wants {tallest}px. Constant is half the "
                   f"point; the height has to BE the buttons' (JAN-865)")
    if not bad:
        print(f"row-height: {app}: Assets row {row_h}px -- its tallest button's "
              f"own height -- in all four scroll-bar states, grid at "
              f"y={next(iter(grid_ys))}")
    return bad


def run_live() -> list[str]:
    """One subprocess per app: these windows are big, and the app module is
    imported under its own name, so two of them cannot share an interpreter."""
    bad = []
    for app in APPS:
        r = subprocess.run(
            [sys.executable, os.path.abspath(__file__), "--app", app],
            capture_output=True, text=True,
            env={**os.environ,
                 "QT_QPA_PLATFORM": os.environ.get("QT_QPA_PLATFORM", "offscreen")})
        sys.stdout.write(r.stdout)
        if r.returncode:
            sys.stderr.write(r.stderr)
            bad.append(f"{app}: see above")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--live", action="store_true",
                    help="build the windows and measure the row")
    ap.add_argument("--source", action="store_true",
                    help="read the helper, without Qt")
    ap.add_argument("--app", choices=APPS, help=argparse.SUPPRESS)
    args = ap.parse_args()

    if args.app:                      # one app, in its own interpreter
        bad = live_faults(args.app)
        for b in bad:
            print(b, file=sys.stderr)
        return 1 if bad else 0

    both = not (args.live or args.source)
    faults = []
    if both or args.source:
        faults += source_faults()
        if not faults:
            print(f"row-height: the height overrides are in _hscroll_row() in "
                  f"all {len(APPS)} app(s) that have it")
    if both or args.live:
        faults += run_live()

    if faults:
        print(f"\n{len(faults)} fault(s). The Assets row's height must come from "
              f"the buttons in it,\nnot from the sizeHint of two scroll bars it "
              f"never shows -- those move\nunder it while flat_scroll()'s sheet "
              f"is landing, and the run that loses\nthat race photographs a "
              f"panel 6px further down (JAN-865).", file=sys.stderr)
        return 1
    print("row-height: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
