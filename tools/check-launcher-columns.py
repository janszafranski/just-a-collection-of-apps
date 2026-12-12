#!/usr/bin/env python3
"""Check the launcher's three columns bottom out level, and the file pane's
boxes have the same gap either side.

Two of Jan's cards measured this file pane by eye and then by hand, and neither
left anything behind that could measure it again:

  * JAN-461: "the centre columm needs moving slightly right: so that the file
    list boxes have an equal space left and right." The pane's side margins
    were 12 left and 25 right.
  * JAN-510: "the launcher has 3 colums... each should sit at the same base
    level", drawn with a red mark under each. The pane spent a 6px bottom
    margin that neither of its neighbours spends, so the file list stopped 6px
    short of the other two.

Both were fixed by moving numbers in the same `setContentsMargins` call, in
separate branches, and so they collided: JAN-461's commit sat unmerged for
eleven hours and when it was rebased the conflict was in exactly that line
(JAN-522). A number in a layout call is invisible to every other check in this
repo -- check-flat.py reads tones and radii, check-theme.py reads colours --
so the only thing that could tell you one of these two regressions had come
back was Jan looking at his own window. That is what this file is for.

    python3 tools/check-launcher-columns.py           # measure, report, exit 1 on a fault
    python3 tools/check-launcher-columns.py --verbose # print the table as well

Measured off the live widgets rather than asserted against the source, because
what is being checked is where Qt actually puts things: the margin is read
through the layout, the window is walked at seven heights, and the pane's boxes
are measured against the pane's own edges. Runs headless on the offscreen
platform, so it needs no display.

**Why the *painted* edge and not the widget frame.** JAN-510's fault does not
move the file pane widget at all -- the pane fills its slot in `body` either
way. It moves where the pane's last child stops inside it. A first cut of this
check compared the three widgets' frames and passed on the broken build, so
the file pane's edge here is its lowest visible child, which is the thing that
has a tone and that Jan can see the step in.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAUNCHER = ROOT / "apps" / "collectionofapps" / "collectionofapps.py"

#: The window heights the three columns are walked at. 600 is about the
#: shortest screen the launcher is expected on and 1400 is taller than Jan's;
#: JAN-510's fault was 6px at every one of them, and its app-column half only
#: shows up where there is screen enough to show the bottom card whole.
HEIGHTS = (600, 700, 800, 900, 1000, 1200, 1400)


def load_launcher():
    """Import the launcher as a module, offscreen."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("coa", LAUNCHER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--verbose", action="store_true",
                    help="print the measurements, not just the verdict")
    args = ap.parse_args()

    coa = load_launcher()
    from PySide6.QtWidgets import QApplication, QWidget

    app = QApplication.instance() or QApplication([])
    win = coa.Launcher()
    win.show()
    app.processEvents()
    pane = win.filepane

    # The file list is hidden while the two "just a..." folders are empty, and a
    # hidden widget has no geometry to measure. Show it in place of the
    # placeholder: it goes into the same layout with the same stretch, so this
    # measures the margins under test without needing files on the machine.
    pane.empty.hide()
    pane.files_list.show()
    pane.layout().activate()
    app.processEvents()

    faults = []
    rows = []

    def bottom(w) -> int:
        return w.mapTo(win, w.rect().bottomLeft()).y()

    for h in HEIGHTS:
        win.setFixedSize(win.width(), h)
        app.processEvents()
        # The app column's cards and the side bar's fill both run to their
        # widget's bottom edge, because neither spends a bottom margin there.
        # The pane's painted edge is its lowest visible child -- see the note
        # in this file's docstring about why this is not the pane's own frame.
        kids = [c for c in pane.findChildren(QWidget)
                if c.parentWidget() is pane and c.isVisible()]
        cols = {
            "app column": bottom(win.leftscroll),
            "file pane": max(bottom(c) for c in kids),
            "side bar": bottom(win.findChild(QWidget, "sidebar")),
        }
        spread = max(cols.values()) - min(cols.values())
        rows.append((h, cols, spread))
        if spread:
            low = min(cols, key=cols.get)
            faults.append(f"h={h}: the three columns spread {spread}px -- "
                          f"{low} stops short of the other two (JAN-510)")

    if args.verbose:
        for h, cols, spread in rows:
            print(f"  h={h:<5d} " + "  ".join(f"{k}={v}" for k, v in cols.items())
                  + f"   spread={spread}")

    # The pane's boxes, measured against the pane's own left and right edges.
    for name in ("rec_toggle", "rec_list", "files_list"):
        w = getattr(pane, name)
        left = w.mapTo(pane, w.rect().topLeft()).x()
        right = pane.width() - w.mapTo(pane, w.rect().topRight()).x() - 1
        if args.verbose:
            print(f"  {name:<11s} left gap={left}  right gap={right}")
        if left != right:
            faults.append(f"{name}: {left}px of tone on its left and {right}px "
                          f"on its right -- Jan asked for equal (JAN-461)")

    # The two names the pane's margins are spelt with, so a build that goes back
    # to bare numbers in the layout call is a fault here and not a silent pass.
    # A build with no such name at all is the same fault at an earlier stage --
    # it is what `main` looked like while JAN-461 sat unmerged -- so the names
    # are fetched rather than attributed, and their absence is reported instead
    # of raising. A check that crashes on the broken build is a check that
    # cannot tell you the build is broken.
    margins = pane.layout().contentsMargins()
    side_pad = getattr(coa, "PANE_SIDE_PAD", None)
    recent_max = getattr(coa, "PANE_RECENT_MAX_H", None)
    if side_pad is None:
        faults.append("the launcher has no PANE_SIDE_PAD -- the pane's side "
                      "margins are bare numbers again (JAN-461)")
    elif (margins.left(), margins.right()) != (side_pad, side_pad):
        faults.append(f"the pane's side margins are {margins.left()}/{margins.right()}, "
                      f"not PANE_SIDE_PAD ({side_pad}) twice (JAN-461)")
    if margins.bottom() != 0:
        faults.append(f"the pane spends {margins.bottom()}px under its last box; "
                      f"its neighbours spend none, so that is the step (JAN-510)")
    if recent_max is None:
        faults.append("the launcher has no PANE_RECENT_MAX_H -- Recent's ceiling "
                      "is a bare number again (JAN-461)")
    elif pane.rec_list.maximumHeight() != recent_max:
        faults.append(f"Recent's ceiling is {pane.rec_list.maximumHeight()}, "
                      f"not PANE_RECENT_MAX_H ({recent_max}) (JAN-461)")

    if faults:
        print(f"{len(faults)} fault(s):", file=sys.stderr)
        for f in faults:
            print(f"  {f}", file=sys.stderr)
        return 1

    print(f"launcher columns: OK -- three columns level at {len(HEIGHTS)} window "
          f"heights ({HEIGHTS[0]}-{HEIGHTS[-1]}), the pane's 3 boxes have "
          f"{side_pad}px either side, Recent's ceiling is {recent_max}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
