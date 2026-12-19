#!/usr/bin/env python3
"""Is every tool on the left rail on the screen, or is its tail behind a 'v'?

Jan, 18 December (JAN-748, carried to JAN-782):

  * *(PAGE)* "Left icon bar flyouts should open when icon is clicked ... not
    with small 'v' button."
  * *(WEB)* "Left side icons should show both bars (and not with 'v' expansion)."

    tools/check-tool-rail.py             # non-zero if a tool is behind the chevron
    tools/check-tool-rail.py --verbose   # print the per-height table

The 'v' is `qt_toolbar_ext_button`, Qt's own overflow chevron -- it is in each
app's `HINT_FURNITURE` for exactly that reason. Qt shows it when a toolbar is
longer than the area it sits in, hides the tail of the bar behind it, and gives
nothing in the source to grep for: on the checkout that opened this card
`git grep` for the glyph found **nothing** in `apps/`, because no file draws it.
Measured off the live window instead, offscreen at 1456x900:

    PAGEdesigner  the rail wanted 839px of the 808px it had --  2 of 22 hidden
    WEBcreator    the rail wanted 2030px of 763px             -- 36 of 56 hidden

Thirty-six of WEBcreator's fifty-six, which is every rich widget the app has
from YouTube Video down. `ToolRail.reflow()` is the fix in both apps: a
`QToolBar` cannot wrap, so the rail hands its overflow to a second toolbar
beside it, which is the "both bars" Jan asked for.

The other half of the card is the same rail read for what it *draws*. Four
entries -- Page, Index Page, News from a Link and Hyperlink -- named theme icons
that most desktops do not carry, so `ticon` handed back an empty icon and an
icon-only bar fell back to the action's text: four words standing among the
icons, and 53px (PAGE) / 83px (WEB) of rail width spent on them. Jan asked for
icons on 19 December; `page_action_icon()` paints them, and this guard fails on
any rail entry that has no icon on either the action or its button.

Walked at several window heights because the number of columns is a function of
one: the rail must grow a column on a short window *and give it back* on a tall
one, and a build that simply always draws two columns must fail here rather than
pass. The View-menu toggle is driven too -- the columns are the rail's, so one
toggle has to take all of them away and bring all of them back.

Runs headless on the offscreen platform, one subprocess per app: a QApplication
cannot be torn down and rebuilt in one interpreter.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: app directory -> module name. Only the two apps with a vertical icon rail.
APPS = {
    "pagecreator": "pagecreator",
    "webcreator": "webcreator",
}

#: The window heights the rail is walked at. A QMainWindow will not go below the
#: minimum its docks impose (~865px in both apps), so the short end here is a
#: request Qt clamps rather than a size reached -- which is the point: it proves
#: the rail is clean at the shortest window the app can actually be. 1400 is
#: taller than Jan's screen and is where the columns have to merge back.
HEIGHTS = (600, 900, 1100, 1400)

PROBE = r'''
import importlib, json, os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
app_dir, mod_name, heights = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
sys.path.insert(0, app_dir)
from PySide6.QtWidgets import QApplication, QToolBar, QToolButton
APP = QApplication.instance() or QApplication([])
M = importlib.import_module(mod_name)
# after_show opens the startup chooser -- a modal dialog with nothing there to
# dismiss it offscreen -- and then goes to the network. It has to be stubbed on
# the class and before the first instance: __init__ arms it with
# QTimer.singleShot, which binds the method there and then.
M.MainWindow.after_show = lambda self: None
w = M.MainWindow()
w.resize(1456, 900)
w.show()
for _ in range(60):
    APP.processEvents()

rail = next((t for t in w.findChildren(QToolBar) if t.objectName() == "tools"), None)
if rail is None:
    print(json.dumps({"error": "no toolbar named 'tools'"})); raise SystemExit(0)


def settle():
    for _ in range(40):
        APP.processEvents()


def measure():
    bars = [rail] + list(getattr(rail, "_cols", []))
    shown, hidden, chevrons, labelled = [], [], [], []
    for b in bars:
        ext = b.findChild(QToolButton, "qt_toolbar_ext_button")
        if ext is not None and ext.isVisible():
            chevrons.append(b.objectName())
        for a in b.actions():
            if a.isSeparator():
                continue
            bw = b.widgetForAction(a)
            (shown if bw is not None and bw.isVisible() else hidden).append(a.text())
            # An icon-only rail draws the action's *text* when it has no icon, so
            # an entry whose theme icon is missing arrives as a word among the
            # icons. The flyouts are addWidget()ed, so their icon is on the button
            # rather than on the action -- look at both before calling it bare.
            icon = a.icon()
            if icon.isNull() and bw is not None and callable(getattr(bw, "icon", None)):
                icon = bw.icon()
            if icon.isNull() and a.text():
                labelled.append(a.text())
    return {
        "height": w.height(),
        "tools": len([a for a in getattr(rail, "_order", rail.actions())
                      if not a.isSeparator()]),
        "shown": len(shown),
        "hidden": hidden,
        "chevrons": chevrons,
        "labelled": labelled,
        "columns": [b.width() for b in bars if b.isVisible()],
    }


rows = []
for h in heights:
    w.resize(w.width(), h)
    settle()
    rows.append(dict(measure(), asked=h))

# The rail is movable. Dragged to the other edge the columns have to go with it;
# dragged across the top there is nothing to be beside, so it folds back to one
# bar -- and a bar that wide holds the lot without a chevron anyway.
from PySide6.QtCore import Qt
w.resize(w.width(), 900); settle()
w.addToolBar(Qt.RightToolBarArea, rail); settle()
right = dict(measure(), stray=[b.objectName() for b in getattr(rail, "_cols", [])
                               if b.isVisible() and w.toolBarArea(b) != Qt.RightToolBarArea])
w.addToolBar(Qt.TopToolBarArea, rail); settle()
top = dict(measure(), bars=len([b for b in [rail] + list(getattr(rail, "_cols", []))
                                if b.isVisible()]))
w.addToolBar(Qt.LeftToolBarArea, rail); settle()

# One View-menu toggle, and the whole rail -- every column -- goes and comes back.
rail.toggleViewAction().trigger(); settle()
gone = [b.objectName() for b in [rail] + list(getattr(rail, "_cols", [])) if b.isVisible()]
rail.toggleViewAction().trigger(); settle()
back = [b.objectName() for b in [rail] + list(getattr(rail, "_cols", [])) if b.isVisible()]
print(json.dumps({"rows": rows, "toggle_hides": gone, "toggle_shows": back,
                  "after_toggle": measure(), "right": right, "top": top}))
'''


def probe(app_dir: str, mod_name: str) -> dict:
    out = subprocess.run(
        [sys.executable, "-c", PROBE, str(ROOT / "apps" / app_dir), mod_name,
         json.dumps(list(HEIGHTS))],
        capture_output=True, text=True, timeout=600)
    if out.returncode != 0:
        return {"error": (out.stderr.strip().splitlines() or ["no output"])[-1]}
    try:
        return json.loads(out.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": f"unreadable probe output: {out.stdout.strip()[:200]!r}"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--verbose", action="store_true",
                    help="print the measurements, not just the verdict")
    args = ap.parse_args()

    faults, counted = [], []
    for app_dir, mod_name in APPS.items():
        r = probe(app_dir, mod_name)
        if "error" in r:
            faults.append(f"{app_dir}: could not be measured -- {r['error']}")
            continue
        rows = r["rows"]
        # Does not vary with the window height, so it is asked once per app.
        if rows[0]["labelled"]:
            faults.append(f"{app_dir}: {len(rows[0]['labelled'])} rail entries have no "
                          f"icon and are drawn as their text: "
                          f"{', '.join(rows[0]['labelled'])} (JAN-782)")
        for row in rows:
            where = f"{app_dir} at {row['height']}px tall"
            if row["chevrons"]:
                faults.append(f"{where}: the overflow chevron is showing on "
                              f"{', '.join(row['chevrons'])} -- that is Jan's 'v' (JAN-782)")
            if row["hidden"]:
                faults.append(f"{where}: {len(row['hidden'])} of {row['tools']} tools are "
                              f"not on the screen: {', '.join(row['hidden'][:6])}"
                              + (" …" if len(row["hidden"]) > 6 else ""))
            if row["shown"] != row["tools"]:
                faults.append(f"{where}: {row['shown']} buttons for {row['tools']} tools")
        # The column count has to follow the window. Without this a build that
        # always draws two columns passes every assertion above. Only asked for
        # where the short window needed a second column at all -- a rail that
        # fits in one at every height is not a fault, it is a shorter rail.
        widest = max(rows, key=lambda x: x["height"])
        shortest = min(rows, key=lambda x: x["height"])
        if len(shortest["columns"]) > 1 and \
                len(widest["columns"]) >= len(shortest["columns"]) and \
                widest["height"] > shortest["height"]:
            faults.append(f"{app_dir}: {len(shortest['columns'])} column(s) at "
                          f"{shortest['height']}px and {len(widest['columns'])} at "
                          f"{widest['height']}px -- the rail is not giving a column "
                          f"back on a taller window")
        if r["toggle_hides"]:
            faults.append(f"{app_dir}: the View-menu toggle left "
                          f"{', '.join(r['toggle_hides'])} on the screen")
        if len(r["toggle_shows"]) != len(r["after_toggle"]["columns"]):
            faults.append(f"{app_dir}: the View-menu toggle brought back "
                          f"{len(r['toggle_shows'])} of "
                          f"{len(r['after_toggle']['columns'])} columns")
        if r["right"]["stray"]:
            faults.append(f"{app_dir}: dragged to the right edge the rail left "
                          f"{', '.join(r['right']['stray'])} behind on the left")
        if r["right"]["hidden"] or r["right"]["chevrons"]:
            faults.append(f"{app_dir}: on the right edge, "
                          f"{len(r['right']['hidden'])} tools hidden and chevrons "
                          f"{r['right']['chevrons'] or 'none'}")
        # Across the top the rail folds back to one bar. Not "and shows them all":
        # a horizontal bar shares its line with the Standard and Insert bars and
        # never held 56 icons, before this card or after it. What is checked is
        # that no column is left standing down the side it came from.
        if r["top"]["bars"] != 1:
            faults.append(f"{app_dir}: across the top the rail is still "
                          f"{r['top']['bars']} bars -- a column is left standing "
                          f"at the edge it came from")
        counted.append((app_dir, rows))
        if args.verbose:
            print(f"  {app_dir}")
            for row in rows:
                print(f"    asked {row['asked']:<5d} got {row['height']:<5d} "
                      f"columns={row['columns']} shown={row['shown']}/{row['tools']} "
                      f"chevron={row['chevrons'] or 'none'}")

    if faults:
        print(f"{len(faults)} fault(s):", file=sys.stderr)
        for f in faults:
            print(f"  {f}", file=sys.stderr)
        return 1

    total = sum(rows[0]["tools"] for _, rows in counted)
    print(f"tool rail: OK -- {total} tools across {len(counted)} rails, all on the "
          f"screen with an icon each and no overflow chevron at {len(HEIGHTS)} window "
          f"heights ({HEIGHTS[0]}-{HEIGHTS[-1]}), and one View toggle still hides the lot")
    return 0


if __name__ == "__main__":
    sys.exit(main())
