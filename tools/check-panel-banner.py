#!/usr/bin/env python3
"""Is the app's banner over the left-hand panel, once, without widening it?

Jan's handwritten review of 18 December 2026, page 3 under *(All sites)*:

    "Add the app banner above/on top of the left tab bar"

Nothing had to be drawn for it. `banner.png` was already in all seven app
folders at 1200x320 and only the launcher was reading one -- for its app rows --
so the artwork, the check that it says the right name (check-banners.py) and the
build that copies it into docs/ all predate the request. What was missing was
somewhere to put it (JAN-758).

    tools/check-panel-banner.py            # non-zero if an app lost the wiring
    tools/check-panel-banner.py --live     # build the window: is it there, once,
                                           # and is the panel still as narrow?

Three ways this can be wrong, and a pass for each.

**The wiring has to be there.** The static pass reads each app's source and
requires `DockBanner`, `add_dock_banner`, and a *call* to it naming the app's own
left-hand dock. A helper nobody calls is the failure check-readout.py learned the
hard way and check-layout-memory.py repeats: an app can carry the whole block and
never reach it, and that reads identically in a diff.

**It must not widen the panel.** A QLabel reports its pixmap as both its
sizeHint and its minimumSizeHint, so the naive version -- `QLabel();
setPixmap(QPixmap(BANNER_IMG))` -- gives the panel a floor it cannot be dragged
under. Written that way on purpose here, PAGEdesigner's Assets panel stopped at
240px against the 104px its own contents are happy with. `--live` squeezes each
dock to 40px and reads back what it actually became; the widths below are what
the five panels measured *before* the banner existed, so the assertion is
"unchanged", not "small".

**And it must not arrive twice.** `restoreState()` matches saved layout to docks
by objectName and restores docks, so a banner that were its own dock could come
back a second time on restore -- which is the shape of both JAN-741 and JAN-742.
This one is nested inside the panel's own widget instead, and `--live` restores a
saved layout and counts the banners to show that it is.

DIGITALartist and CREATORsuite are not here. Neither has a dock of any kind:
DIGITALartist pins its pods to the canvas corners and the launcher is a frameless
popup that already shows a banner on every app row. There is no left tab bar on
either to put one above.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS_DIR = os.path.join(REPO, 'apps')


class App:
    """One app, its window class, and the left-hand dock the banner belongs over.

    `floor` is the dock's minimum width as measured on this box at the commit
    BEFORE the banner landed, with `--live --baseline` against that tree. It is
    recorded rather than recomputed because the question is whether the banner
    changed it, and a floor read from the same tree that has the banner in it
    cannot answer that.
    """

    def __init__(self, key, cls, dock, floor):
        self.key, self.cls, self.dock, self.floor = key, cls, dock, floor

    @property
    def path(self):
        return os.path.join(APPS_DIR, self.key, self.key + '.py')


#: The five apps with a left-hand dock. Floors measured 19 December 2026,
#: offscreen, on apps/ as of 53c4a4d -- the merge before this guard.
APPS = [
    # 180, not 68: the Gallery's own content floor since JAN-1006, and a How to
    # tab beside it. Read with the Gallery raised (see measure()); at 68 the
    # guard was reading a covered tab.
    App('draw', 'Main', 'd_assets', 180),
    # 208, not the 248 measured at 53c4a4d: that floor was a second, fixed 236px
    # copy of the banner which the Media bin carried above this one, and which
    # JAN-1007 took out. Re-measured with --live --baseline on that commit.
    App('movie', 'Main', 'media_dock', 208),
    # 131, not 68: Samples is tabbed with How to since JAN-1008, and a tab group
    # is as narrow as its widest member allows. How to's floor is its heading
    # beside the Follow box. The banner itself asks for no width.
    App('paint', 'Main', 'd_samples', 131),
    App('pagecreator', 'MainWindow', 'd_assets', 104),
    App('webcreator', 'MainWindow', 'd_assets', 104),
]


# ---------------------------------------------------------------- static pass

def check_source(app):
    """The class, the helper and the call site. Returns a list of complaints."""
    with open(app.path, encoding='utf-8') as fh:
        text = fh.read()
    bad = []
    if 'class DockBanner' not in text:
        bad.append('no DockBanner, so nothing scales the banner to the panel')
    if 'def add_dock_banner' not in text:
        bad.append('no add_dock_banner()')
    # A helper nobody calls is not a banner.
    if f'add_dock_banner(self.{app.dock})' not in text:
        bad.append(f'nothing calls add_dock_banner(self.{app.dock}), so the banner '
                   f'is defined and never shown')
    if 'BANNER_IMG' not in text:
        bad.append('no BANNER_IMG to read the artwork from')
    return bad


def static():
    rc = 0
    for app in APPS:
        bad = check_source(app)
        if bad:
            rc = 1
            for b in bad:
                print(f'{app.key}: {b}', file=sys.stderr)
        else:
            print(f'{app.key}: banner wired over {app.dock}')
    return rc


# ------------------------------------------------------------------ live pass

def window(app):
    """Import the app and build its window, shown, with its deferred work run.

    The same recipe as check-layout-memory.py's, and for the same reasons: the
    apps' own --no-startup/--no-assistant flags suppress the modal assistants that
    would otherwise swallow the event loop, and several apps finish their dock
    layout on a 0ms timer."""
    from PySide6.QtWidgets import QApplication
    sys.argv.extend(['--no-startup', '--no-assistant'])
    sys.path.insert(0, os.path.dirname(app.path))
    spec = importlib.util.spec_from_file_location(app.key, app.path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[app.key] = mod
    spec.loader.exec_module(mod)
    qapp = QApplication.instance() or QApplication([])
    win = getattr(mod, app.cls)()
    win.show()
    for _ in range(8):
        qapp.processEvents()
    return qapp, win, mod


def measure(app, baseline):
    """Build the window and answer the three questions. Runs as a subprocess of
    this file so each app gets a clean interpreter -- five PySide6 apps in one
    process is five sets of module-level Qt globals."""
    from PySide6.QtCore import Qt
    qapp, win, mod = window(app)
    dock = getattr(win, app.dock)

    def pump():
        for _ in range(4):
            qapp.processEvents()

    # The panel on top of its tab group, so its width is the one on screen: a
    # tab under another keeps whatever width it had when it was covered, and
    # read there it reports a floor nobody can see (JAN-1008, where How to is
    # raised over Samples at start-up and Samples read 187px of a 131px column).
    dock.raise_()
    pump()

    if baseline:
        # Measuring the pre-banner tree: record the floor this guard asserts.
        win.resizeDocks([dock], [40], Qt.Horizontal)
        pump()
        print(f'{app.key}: floor={dock.width()}')
        return 0

    bad = []
    banner = getattr(dock, '_banner', None)
    found = dock.findChildren(mod.DockBanner)
    if banner is None or not found:
        bad.append('no banner over the panel')
    elif len(found) != 1:
        bad.append(f'{len(found)} banners over the panel, not 1')
    elif not banner.isVisible():
        bad.append('the banner is there and not visible')
    elif banner.pixmap().isNull():
        bad.append('the banner has no pixmap, so the artwork did not load')

    # It must not widen the panel: squeeze to 40 and see where it stops.
    win.resizeDocks([dock], [40], Qt.Horizontal)
    pump()
    if dock.width() != app.floor:
        bad.append(f'panel squeezes to {dock.width()}px, was {app.floor}px before the '
                   f'banner -- the banner is setting the floor')

    # A layout restore must not bring a second one.
    version = getattr(mod, 'LAYOUT_VERSION', 1)
    win.restoreState(win.saveState(version), version)
    pump()
    again = len(dock.findChildren(mod.DockBanner))
    if again != 1:
        bad.append(f'{again} banners after restoreState(), not 1')

    for b in bad:
        print(f'{app.key}: {b}', file=sys.stderr)
    if not bad:
        print(f'{app.key}: one banner, panel still squeezes to {app.floor}px, '
              f'one after a restore')
    return 1 if bad else 0


def live(baseline):
    import subprocess
    env = dict(os.environ)
    env.setdefault('QT_QPA_PLATFORM', 'offscreen')
    rc = 0
    for app in APPS:
        cmd = [sys.executable, os.path.abspath(__file__), '--measure', app.key]
        if baseline:
            cmd.append('--baseline')
        if subprocess.call(cmd, env=env) != 0:
            rc = 1
    return rc


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--live', action='store_true',
                    help='build each window and measure the banner')
    ap.add_argument('--baseline', action='store_true',
                    help='with --live, print each panel floor instead of asserting '
                         'it (run this on a tree without the banner)')
    ap.add_argument('--measure', metavar='APP', help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.measure:
        by_key = {a.key: a for a in APPS}
        return measure(by_key[args.measure], args.baseline)
    if args.live or args.baseline:
        return live(args.baseline)
    return static()


if __name__ == '__main__':
    sys.exit(main())
