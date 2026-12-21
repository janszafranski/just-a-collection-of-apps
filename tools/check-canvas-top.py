#!/usr/bin/env python3
"""Does a freshly opened WEBcreator document show the top of its own page, or
whatever the viewport happened to be when the fit ran?

    tools/check-canvas-top.py            # both halves
    tools/check-canvas-top.py --live     # build the window and walk the viewport
    tools/check-canvas-top.py --source   # read the canvas, without Qt

What this is the guard for
--------------------------
WEBcreator's canvas sat **4px lower in about one run in 26**, and the 3.6% of
`docs/assets/screenshot.png` that moved with it -- 72201 pixels, the vertical
ruler, the whole page and the scroll thumb -- made a fresh shot read as *STALE*
against the committed one with nothing in the app changed (JAN-891). It is the
residual JAN-865 left behind: that card's Assets row is fixed and holds, and this
is a different widget in the same shot.

`fit_width_from_top()` reads BOTH halves of the opening frame off `viewport()` --
the zoom from its width, the scroll from the range its height gives -- and nothing
ever recomputed either. On a tiling compositor the viewport it runs against is not
the one the window ends up with. Measured on Jan's session, through
`tools/shoot-on-session.sh`, three runs, identical to the millisecond band: the
window maps at the size Qt asked for, the fit runs on a **743x719** viewport, and
the compositor then tiles it out to **1243x915**, **1243x923** and **1185x903**
over the next 600ms. So

  * the ZOOM stayed whatever that instant's width made it. With no document on the
    command line the fit lands before the tiling every time, and WEBcreator opened
    its page at **71%**.
  * the SCROLL walked off the page top. `setResizeAnchor(AnchorViewCenter)` answers
    every resize by re-centring on the scene point last under the viewport centre,
    so a viewport that GROWS clamps back to the top and one that SHRINKS keeps half
    the shrink. Across those rungs that is 20px of shrink, and the page opened
    `mapToScene(0,0).y()` = **-190.45** against the scene's own **-200**.

Which rung the fit lands on is a race, and that is the 4px: a run that fits at 923
and then shrinks to 903 keeps 10px of it, one that fits at 915 keeps 6, and the two
shots differ by 4px all the way down the frame -- and by nothing at all above the
canvas, because the canvas's own top edge never moved. The card's own probe table
could not reach it because it measured a window that was never resized, and a
window that is never resized has no drift to show.

Why the check is written this way
---------------------------------
**It does not try to reproduce a race.** One run in 26 cannot prove a fix and no
number of green shoots is conclusive, so this asks the question the race is *made
of*: it opens a document and then walks the window through a sequence that both
grows and shrinks the viewport -- the shrinks are the ones that used to drift --
and requires the page's top to come out in the same place every time, and that
place to be the scene's own top. Deterministic, in one run.

It also requires the ZOOM to be the width fit for the viewport that is actually
there, not merely constant: a view frozen at 71% is constant too, and that was the
other half of the same defect.

**And it requires the pin to LET GO.** The fix is a pin on the opening frame, and
the cheap wrong version of it pins forever -- a user who scrolls down, then resizes
the window, would be thrown back to the top of page one. So the last case scrolls
the view like a user and requires the next resize to leave it alone.

**The source half is here because the live half can be satisfied by accident.**
What holds the frame is `_pin_top`/`_unpin`/`viewportEvent`/`_refit_pinned` on
`Canvas`, and they read like scaffolding -- the kind of thing a tidying pass
deletes. The static pass requires them by name, so deleting them fails on the
commit that does it rather than three screenshot refreshes later.

**PAGEcreator is in APPS as of JAN-904.** It carries the same `set_zoom`, the same
`fit_width` and the same `AnchorViewCenter`, so it had the same race -- but when
JAN-891 was fixed its opening frame was a *different* frame and the pin could not
simply be copied across: `after_show` fitted, parked at the top, and then undid the
park on the very next line with `centerOn(width/2, 300)`, while `set_site` queued a
bare `fit_width` that parked nowhere at all. The two entry points disagreed with
each other, and neither showed the page top.

That turned out not to be a design difference to be reconciled but *pre-JAN-579
code*: WEBcreator's `after_show` had those exact two lines, JAN-579 (`253b693`)
replaced them with `fit_width_from_top()`, and `apps/pagecreator` was forked from
WEBcreator before that fix landed and inherited the defect verbatim. So JAN-904
settled the opening frame as the same one -- the page's own top, fitted to the
width -- by carrying JAN-579 and then JAN-891 across together, and both apps are
checked here by the same two halves.

One thing that is genuinely this app's own: it has **two** scene rects. A normal
publication gets `QRectF(-300, -200, W + 600, H + 400)` and so a top of -200, and
booklet mode rebuilds the scene as a spread with a top of -60. `fit_width_from_top`
asks `sceneRect().top()` rather than naming a constant, and the live half below
reads the same, so it is right in both.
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

#: The apps whose canvas holds its opening frame.
APPS = ("webcreator", "pagecreator")

#: The document to open. One of the app's own templates, so this needs no file and
#: no farm -- `tools/make-shot-docs.py` builds `harbour-studio.webc` from the same
#: one, which is the document `docs/assets/screenshot.png` is a photograph of.
#: Both apps ship a template of this name, PAGEcreator's by way of the fork.
TEMPLATE = "Harbour"

#: Window sizes to walk, in order. The first is where the window MAPS -- Qt's own
#: `resize(1360, 860)` from MainWindow.__init__ -- and the rest are the rungs the
#: compositor tiled it out to, measured on Jan's session (the viewports those gave
#: were 743x719, 1243x915, 1243x923 and 1185x903). The ordering matters and is the
#: point: 923 -> 903 is the shrink that used to keep half of itself.
RUNGS = ((1360, 860), (1920, 1012), (1920, 1020), (1862, 1068), (1862, 1000), (1400, 900))


def source_faults() -> list[str]:
    """The pin has to be on the Canvas, in every app that opens from the top."""
    bad = []
    for app in APPS:
        path = ROOT / "apps" / app / f"{app}.py"
        text = path.read_text(encoding="utf-8")
        m = re.search(r"\nclass Canvas\(QGraphicsView\):.*?\n(?=class )", text, re.S)
        if not m:
            bad.append(f"{app}: no Canvas(QGraphicsView) to check")
            continue
        body = m.group(0)
        for want, why in (
            (r"self\._pin_top\s*=\s*True", "the pin fit_width_from_top() sets"),
            (r"def _unpin\(self", "the _unpin() that hands the view back to the user"),
            (r"def viewportEvent\(self", "the viewportEvent() that hears the viewport resize"),
            (r"def _refit_pinned\(self", "the _refit_pinned() that re-derives the frame"),
        ):
            if not re.search(want, body):
                bad.append(f"{app}: Canvas has lost {why}. Without it the opening "
                           f"frame is whatever viewport the fit happened to run "
                           f"against, which on a tiling compositor is not the one "
                           f"the window keeps (JAN-891)")
        if not re.search(r"self\._unpin\(\)", body):
            bad.append(f"{app}: nothing in Canvas calls _unpin(), so the pin never "
                       f"lets go and a user who scrolls is thrown back to the top "
                       f"of page one on the next resize (JAN-891)")
    return bad


def live_faults(app: str) -> list[str]:
    """Open a document, then walk the window through RUNGS and watch the page top."""
    from PySide6.QtWidgets import QApplication

    path = ROOT / "apps" / app / f"{app}.py"
    # The Startup Assistant opens modal from a timer after show(); pumping the loop
    # below would enter its exec() and never come back.
    sys.argv.extend(["--no-startup", "--no-assistant"])
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(app, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[app] = mod
    spec.loader.exec_module(mod)

    qapp = QApplication.instance() or QApplication([])
    mod.theme_follow_desktop(qapp)
    build_site = next((fn for name, _tag, fn in mod.TEMPLATES if name == TEMPLATE), None)
    if build_site is None:
        names = ", ".join(name for name, _t, _f in mod.TEMPLATES)
        return [f"{app}: no template named {TEMPLATE!r} to open; have: {names}"]

    win = mod.MainWindow()
    win.resize(*RUNGS[0])
    win.show()
    settle = lambda n=8: [qapp.processEvents() for _ in range(n)]
    settle(10)
    # The application-wide scroll-bar sheet, set after show() exactly as main() does.
    mod.flat_scroll(win)
    settle(10)
    win.set_site(build_site(), None)
    settle(40)

    v = win.view
    top_of_scene = v.sceneRect().top()

    def frame():
        vp = v.viewport()
        # fit_width()'s arithmetic, through set_zoom()'s own floor -- not a number from
        # this machine. A foreign machine lays the docks out differently and so gets a
        # different viewport and a different right answer; what has to hold everywhere
        # is that the zoom IS the width fit for the viewport the window ended up with.
        want_zoom = max(0.1, min(1.0, (vp.width() - 60) / win.site["width"]))
        return (f"{vp.width()}x{vp.height()}", round(v.zoom, 4), round(want_zoom, 4),
                round(v.mapToScene(0, 0).y(), 2))

    # One pass per rung the fit could land on. The document is re-opened with the
    # window at that rung -- which is the whole of the race, because `set_site`'s
    # fit runs once, there -- and the window is then walked through the rungs that
    # follow it, exactly as the compositor walks it. Every pass has to end on the
    # same frame as every other, or which rung a run lost the race on is visible in
    # the photograph.
    seen = []
    for i, start in enumerate(RUNGS):
        win.resize(*start)
        settle()
        win.set_site(build_site(), None)      # the fit happens here, at `start`
        settle(20)
        for w, h in RUNGS[i + 1:]:
            win.resize(w, h)
            settle()
        seen.append((start,) + frame())

    bad = []
    tops = {t for _r, _vp, _z, _wz, t in seen}
    # EXACTLY equal to each other, with no slack at all. Every pass ends on the same
    # viewport, so every pass ends on the same zoom, so the quantisation below is the
    # same for all of them -- any difference left is the resize history, which is the
    # whole defect. A tolerance here is what let the sub-pixel half of it hide: five
    # different tops inside one pixel, moving with the rung the fit landed on.
    if max(tops) - min(tops) > 0.001:
        bad.append(f"{app}: the canvas's content offset is still a function of the "
                   f"resize history and not of the document -- {len(tops)} different "
                   f"page tops over one document opened at {len(RUNGS)} window sizes, "
                   f"so which rung a run lost the race on is in the photograph "
                   f"(JAN-891):")
    # A pixel of slack against the scene's own top, and only here. The scroll bars are
    # integers, so at a zoom under 1.0 the top of the scene cannot land on the top of
    # the viewport exactly -- it lands at `qRound(top * zoom) / zoom`, up to 0.72px off
    # at this app's zooms. That is a function of the zoom, which is a function of the
    # viewport, so it is reproducible; it is 4px that is not.
    elif abs(max(tops, key=abs) - top_of_scene) > 1.0:
        bad.append(f"{app}: the canvas opens {max(tops, key=abs) - top_of_scene:+.2f}px "
                   f"off the top of its own scene. Constant is half the point; the "
                   f"offset has to BE the document's top (JAN-891):")
    for (w, h), vp, z, wz, t in seen:
        if z != wz:
            bad.append(f"{app}: opened at window {w}x{h}, the canvas is at {z:.4f} and "
                       f"the width fit for its {vp} viewport is {wz:.4f}. The zoom is read "
                       f"off the viewport the fit ran against, which on a tiling "
                       f"compositor is not the one the window keeps -- that is how "
                       f"WEBcreator came up at 71% (JAN-891)")
            break
    if bad:
        for (w, h), vp, z, _wz, t in seen:
            bad.append(f"    opened at {w}x{h:<5} ended {vp:<10} zoom {z:.4f}  "
                       f"page top {t:+.2f} (scene {top_of_scene:+.1f})")
        return bad

    # The pin has to let go. Scroll the way a user does, then resize: the view must
    # stay where the user put it, not snap back to the top of page one.
    vb = v.verticalScrollBar()
    moved = min(vb.minimum() + 160, vb.maximum())
    vb.setValue(moved)
    settle()
    where = vb.value()
    win.resize(1500, 950)
    settle()
    if vb.value() != where and abs(v.mapToScene(0, 0).y() - top_of_scene) <= 1.0:
        bad.append(f"{app}: the opening frame is pinned for the whole session -- a "
                   f"view the user had scrolled to {where} was put back on the page "
                   f"top by a window resize. The pin must let go the moment the view "
                   f"becomes the user's (JAN-891)")
        return bad

    print(f"canvas-top: {app}: a fresh {TEMPLATE} document opens on the scene's own "
          f"top ({top_of_scene:+.1f}) at the width fit, whichever of {len(RUNGS)} "
          f"rungs the fit lands on, and lets go once scrolled")
    return bad


def run_live() -> list[str]:
    """One subprocess per app: these windows are big, and the app module is imported
    under its own name, so two of them cannot share an interpreter."""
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
                    help="build the window and walk the viewport")
    ap.add_argument("--source", action="store_true",
                    help="read the canvas, without Qt")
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
            print(f"canvas-top: the opening-frame pin is on Canvas in all "
                  f"{len(APPS)} app(s) that open from the top")
    if both or args.live:
        faults += run_live()

    if faults:
        print(f"\n{len(faults)} fault(s). A freshly opened document's canvas must be "
              f"framed by the\nDOCUMENT -- its own top, fitted to the viewport that is "
              f"actually there -- and not\nby whichever viewport the fit happened to "
              f"run against. On a tiling compositor\nthe window is resized three times "
              f"after it maps, and AnchorViewCenter keeps half\nof every shrink "
              f"(JAN-891).", file=sys.stderr)
        return 1
    print("canvas-top: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
