#!/usr/bin/env python3
"""Does every app still open where the user left it?

Jan's handwritten review of 18 December 2026, under *(All)*:

    "Remember where user puts tab boxes after exit."

Five of the seven apps answered that with nothing at all. GRAPHICartist,
PAINTcanvas, MOVIEeditor, DIGITALartist and CREATORsuite had no `saveState`, no
`restoreState`, no `saveGeometry` and no `restoreGeometry` between them: you
could drag the Layers panel to the left-hand side, spend a session working that
way, quit, and open the app on the factory arrangement again. PAGEdesigner and
WEBcreator had done it for longer, which is why the gap went unnoticed — the two
apps Jan uses most *did* remember, so "the apps remember" looked true (JAN-741).

    tools/check-layout-memory.py             # non-zero if an app lost the wiring
    tools/check-layout-memory.py --live      # move a dock, quit, reopen: is it still there?
    tools/check-layout-memory.py --closed    # close a panel, quit, reopen: is it still closed?
    tools/check-layout-memory.py --corrupt   # a junk settings blob must not stop a start

Four jobs, for the four ways this can be wrong.

**The wiring has to be there.** The static pass reads each app's source and
requires the four calls, the version constant, and a `closeEvent` to save from.
Checked across all seven apps, not just the five that were fixed, so the guard
is what stops PAGEdesigner quietly losing it next.

**A save nobody calls is not a feature.** This is the lesson check-readout.py
learned the hard way: an app can carry the whole block and never reach it. So
`restore_layout` (or the launcher's `_place_window`) is also required to be
*called*, from `__init__` or `showEvent`.

**And the layout has to come back.** `--live` is the acceptance test as Jan
would run it, one subprocess per phase with its own XDG_CONFIG_HOME so it reads
and writes a throwaway settings file instead of Jan's: build the window, move a
dock to the other side of the window, resize it, move it, close it — then start
a *fresh process* and ask where the dock is. Nothing else proves the blob
written at close is the blob read at open.

**And a panel the user CLOSED has to stay closed.** That is the half WEBcreator
and PAGEdesigner got wrong (JAN-742): both restore the layout correctly, and then
a self-heal written to rescue a studio group collapsed to zero re-showed the
Colour panel the user had closed on purpose -- and cut the Site/Pages panel they
had given the whole column to back by its height to make room. Measured at 921px
→ 573px. `--closed` is that case: close a panel, auto-hide a side, quit, reopen,
and check the panel is still closed, the neighbour still has the column, and the
flyout still opens to the width it was left at.

The launcher is tested differently because it is a different kind of window: a
frameless fixed-size popup with no docks, re-centred on every show(). Its size
is the app's to compute, so only its position is checked.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS_DIR = os.path.join(REPO, 'apps')


class App:
    """One app, and how to prove it remembers.

    `dock` is the attribute of a QDockWidget the live pass drags to the left-hand
    dock area; None means the app has no docks and only its geometry is at stake.

    `shut` is a dock the --closed pass closes before quitting; it must still be
    closed on reopen. `neighbour` is a dock in the same column, whose height must
    therefore not change either -- a panel that comes back squashes its neighbour.
    """

    def __init__(self, key, cls, dock, geometry=True, state=True, size=True,
                 shut=None, neighbour=None):
        self.key, self.cls, self.dock = key, cls, dock
        self.geometry, self.state, self.size = geometry, state, size
        self.shut, self.neighbour = shut, neighbour

    @property
    def path(self):
        return os.path.join(APPS_DIR, self.key, self.key + '.py')


#: The whole suite. drawartist is an empty shim and the page_* modules are data,
#: exactly as check-flat.py and check-theme.py list them.
APPS = [
    # The five JAN-741 fixed.
    App('draw', 'Main', 'd_layers', shut='d_colour'),
    # Samples rather than Colour: PAINTcanvas pins its WHOLE right side, so a panel
    # closed there is on the side the pass collapses -- see flyout() below.
    App('paint', 'Main', 'd_layers', shut='d_samples'),
    App('movie', 'Main', 'fx_dock', shut='prop_dock'),
    # No docks: its pods are pinned to the canvas corners by _reposition_pods, so
    # geometry is the whole of what there is to remember. `state` is still saved,
    # so the first dock it gains is remembered without a visit back here.
    App('digitalartist', 'Main', None),
    # The launcher: frameless, fixed-size, no docks. Position only, and no
    # LAYOUT_VERSION because it saves no dock state to version.
    App('collectionofapps', 'Launcher', None, state=False, size=False),
    # The two that already did it, guarded so they cannot stop. These are also the
    # two whose restore got the answer WRONG (JAN-742): their _ensure_studio_visible
    # re-showed the Colour panel the user had closed and cut the Site/Pages panel
    # back by its height to make room. Hence `shut`/`neighbour` -- the --closed pass
    # below is that bug's regression guard.
    App('pagecreator', 'MainWindow', 'd_assets', shut='d_colour', neighbour='d_site'),
    App('webcreator', 'MainWindow', 'd_assets', shut='d_colour', neighbour='d_site'),
]

BY_KEY = {a.key: a for a in APPS}


# ---------------------------------------------------------------- static pass

def source(app):
    with open(app.path, encoding='utf-8') as fh:
        return fh.read()


def check_source(app):
    """The calls, the constant and the call site. Returns a list of complaints."""
    text = source(app)
    bad = []
    if app.geometry:
        for call in ('self.saveGeometry()', 'self.restoreGeometry('):
            if call not in text:
                bad.append(f'no {call}')
    if app.state:
        if 'LAYOUT_VERSION' not in text:
            bad.append('no LAYOUT_VERSION constant to invalidate a stale layout with')
        for call in ('self.saveState(LAYOUT_VERSION)', 'self.restoreState('):
            if call not in text:
                bad.append(f'no {call}')
    if 'def closeEvent' not in text:
        bad.append('no closeEvent, so nothing writes the layout on quit')
    # A block nobody reaches is the failure a diff does not show.
    if not any(f'self.{name}()' in text
               for name in ('restore_layout', '_place_window')):
        bad.append('nothing calls restore_layout()/_place_window(), so the saved '
                   'layout is written and never read')
    return bad


def static(args):
    rc = 0
    for app in APPS:
        bad = check_source(app)
        if bad:
            rc = 1
            for b in bad:
                print(f'{app.key}: {b}', file=sys.stderr)
        else:
            print(f'{app.key}: remembers its layout')
    return rc


# ------------------------------------------------------------------ live pass
# Both phases run as a subprocess of this file so each gets a clean interpreter
# and its own settings file -- the point of the test is that the second process
# reads what the first one wrote, which an in-process check cannot show.

def window(app):
    """Import the app and build its window, shown, with its deferred work run."""
    from PySide6.QtWidgets import QApplication
    # PAGEdesigner and WEBcreator open the Startup Assistant from a timer after
    # show(), and it is modal: pumping the event loop below enters its exec() and
    # never comes back. Both honour --no-startup, and GRAPHICartist's assistant has
    # its own flag, so the apps' own switches are what suppress them here rather
    # than the test reaching into their settings.
    sys.argv.extend(['--no-startup', '--no-assistant'])
    sys.path.insert(0, os.path.dirname(app.path))
    spec = importlib.util.spec_from_file_location(app.key, app.path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[app.key] = mod
    spec.loader.exec_module(mod)
    qapp = QApplication.instance() or QApplication([])
    win = getattr(mod, app.cls)()
    win.show()
    # Several apps finish their layout on a 0ms timer (adaptive tabs, the pin
    # states). Let those run, or the dock arrangement read back below is the one
    # from halfway through startup.
    for _ in range(5):
        qapp.processEvents()
    return qapp, win


def observe(app, win):
    from PySide6.QtCore import Qt
    out = {'size': [win.width(), win.height()],
           'pos': [win.x(), win.y()]}
    if app.dock:
        out['dock_area'] = int(win.dockWidgetArea(getattr(win, app.dock)).value)
    return out


def phase_record(app):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    qapp, win = window(app)
    avail = QApplication.primaryScreen().availableGeometry()
    if app.dock:
        # What a user dragging the panel across the window does.
        win.addDockWidget(Qt.LeftDockWidgetArea, getattr(win, app.dock))
    if app.size:
        win.resize(min(1024, avail.width() - 40), min(700, avail.height() - 40))
    # A deliberately off-centre position, so "remembered" cannot be confused
    # with "centred again".
    win.move(avail.x() + 37, avail.y() + 29)
    for _ in range(5):
        qapp.processEvents()
    want = observe(app, win)
    win.close()
    for _ in range(5):
        qapp.processEvents()
    return want


def phase_verify(app):
    _qapp, win = window(app)
    return observe(app, win)


# ----------------------------------------------------------- closed-panel pass
# A panel the user CLOSES is as much a part of the layout as one they move, and
# it is the half the two incumbents got wrong (JAN-742): a self-heal written to
# rescue a studio group collapsed to zero could not tell that from a panel that
# was closed on purpose, so it re-showed it -- and the neighbour that had been
# given the whole column was cut back by its height to make room for it.

#: The width the --closed pass leaves an auto-hidden side at.
FLYOUT_W = 420


def flyout(win, shut):
    """The side that auto-hides behind a 📌 pin, on the five apps that have one.

    Either side will do -- all this pass needs is one collapsible group whose width
    the user chose. GRAPHICartist, MOVIEeditor, PAGEdesigner and WEBcreator pin both
    sides; PAINTcanvas pins only the right.

    The side returned never contains the `shut` dock, and the APPS table picks `shut`
    so that one exists. Collapsing a side the closed panel is ON was a DIFFERENT bug:
    _show_docks() re-opened every dock on the side, including one the user closed from
    the View menu, because once the side is collapsed nothing recorded which of the two
    hid it. That was JAN-781, parked here because no panel had a close button to reach
    it with -- and **it is fixed**, by JAN-752, which gave every panel one and so had
    to: `AutoHidePanels` now remembers the set it owes back and persists it through the
    quit. The exclusion below stays all the same, because dropping it does NOT cover
    that bug: `shut` is not on an auto-hiding side in any of the five apps (PAINTcanvas's
    d_samples is on none of them), so this pass would walk around it either way. The
    regression test that does cover it is `tools/check-dock-chrome.py --pinned`, which
    closes a panel that IS on the collapsing side.
    """
    closed_dock = getattr(win, shut, None)
    for name in ('ah_left', 'ah_right'):
        ah = getattr(win, name, None)
        if ah is not None and ah.docks and closed_dock not in ah.docks:
            return ah
    return None


def flyout_width(ah):
    return max((d.width() for d in ah.docks if not d.isFloating()), default=0)


def observe_closed(app, win):
    out = {'shut_visible': bool(getattr(win, app.shut).isVisible())}
    if app.neighbour:
        out['neighbour_h'] = getattr(win, app.neighbour).height()
    ah = flyout(win, app.shut)
    if ah:
        out['flyout_w'] = flyout_width(ah)
    return out


def phase_shut(app):
    from PySide6.QtCore import Qt
    qapp, win = window(app)
    ah = flyout(win, app.shut)
    if ah:
        # Give the auto-hiding side a width worth remembering before it collapses.
        # Comfortably WIDER than any of these panels' own minimum -- PAINTcanvas's
        # right group will not go below 326px, so at 320 the fallback width in
        # reveal() clamps back up to the same number and the check cannot fail.
        win.resizeDocks(ah.docks, [FLYOUT_W] * len(ah.docks), Qt.Horizontal)
        for _ in range(5):
            qapp.processEvents()
    getattr(win, app.shut).hide()
    for _ in range(5):
        qapp.processEvents()
    want = observe_closed(app, win)
    if ah:
        ah.set_pinned(False)      # auto-hide that side at the width just set
        for _ in range(5):
            qapp.processEvents()
    win.close()
    for _ in range(5):
        qapp.processEvents()
    return want


def phase_reopen(app):
    qapp, win = window(app)
    ah = flyout(win, app.shut)
    if ah:
        # The flyout the edge-watch would open: it has to come back the width the
        # user left it, not the fallback literal in reveal().
        ah.reveal()
        settle(qapp, 400)   # reveal() ANIMATES the width, so real time has to pass
    return observe_closed(app, win)


def settle(qapp, ms):
    """Let `ms` of wall-clock run through the event loop.

    processEvents() alone is not enough for anything on a QPropertyAnimation: no
    time passes, so the animation never ticks and the width being measured is the
    one from before it ran. That is how the flyout check below first passed
    against the very mutant it was written to catch.
    """
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
    for _ in range(5):
        qapp.processEvents()


def closed(args):
    rc = 0
    for app in APPS:
        if args.app and app.key != args.app:
            continue
        if not app.shut:
            continue
        with tempfile.TemporaryDirectory(prefix=f'closed-{app.key}-') as home:
            env = isolated_env(home)
            want, err = run_phase(app, 'shut', env)
            if err:
                print(f'{app.key}: could not close a panel to remember\n{err}', file=sys.stderr)
                rc = 1
                continue
            got, err = run_phase(app, 'reopen', env)
            if err:
                print(f'{app.key}: would not reopen\n{err}', file=sys.stderr)
                rc = 1
                continue
            bad = []
            if got['shut_visible'] != want['shut_visible']:
                bad.append(f'the {app.shut} panel was closed on quit and came back open')
            if app.neighbour and got.get('neighbour_h') != want.get('neighbour_h'):
                bad.append(f"the {app.neighbour} panel had the column at "
                           f"{want.get('neighbour_h')}px and reopened at {got.get('neighbour_h')}px")
            if 'flyout_w' in want and got.get('flyout_w') != want['flyout_w']:
                bad.append(f"the auto-hidden side was {want['flyout_w']}px wide and "
                           f"flew out at {got.get('flyout_w')}px")
            if bad:
                rc = 1
                for b in bad:
                    print(f'{app.key}: {b}', file=sys.stderr)
            else:
                print(f'{app.key}: a closed panel stays closed, and its neighbour keeps the room')
    return rc


def run_phase(app, phase, env, strict=True):
    r = subprocess.run([sys.executable, os.path.abspath(__file__),
                        '--phase', phase, '--app', app.key],
                       capture_output=True, text=True, env=env, timeout=300)
    if r.returncode != 0:
        return None, (r.stderr or r.stdout).strip()
    # Qt says this itself, on stderr, and it is the whole failure: saveState
    # matches panels to the saved layout by objectName, so an unnamed dock or
    # toolbar is saved as nothing and restored as nothing -- with a window size
    # that does come back, which is what makes it look like it works.
    if strict:
        unnamed = [ln for ln in r.stderr.splitlines() if "'objectName' not set" in ln]
        if unnamed:
            return None, '\n'.join(unnamed)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1]), None
    except (ValueError, IndexError):
        return None, f'{phase}: no result on stdout\n{r.stdout}\n{r.stderr}'


#: The offscreen plugin's default screen is 800x800, which is smaller than
#: MOVIEeditor's own minimum width (945) -- on a screen that small Qt rightly
#: clamps the restored geometry to fit and the test reads its own clamp as a lost
#: layout. So the test gets a desktop-sized virtual screen instead, and measures
#: the apps rather than the harness.
SCREEN = ('{"screens":[{"name":"test","x":0,"y":0,"width":1920,"height":1080,'
          '"logicalDpi":96,"logicalBaseDpi":96,"dpr":1}]}')


def isolated_env(home):
    env = dict(os.environ)
    conf = os.path.join(home, 'screen.json')
    with open(conf, 'w', encoding='utf-8') as fh:
        fh.write(SCREEN)
    env['QT_QPA_PLATFORM'] = f'offscreen:configfile={conf}'
    # QSettings' native format on Linux is the ini file under here, so this is
    # what keeps the test out of Jan's own ~/.config.
    env['XDG_CONFIG_HOME'] = os.path.join(home, 'config')
    env['HOME'] = home
    os.makedirs(env['XDG_CONFIG_HOME'], exist_ok=True)
    return env


AREA_NAMES = {1: 'left', 2: 'right', 4: 'top', 8: 'bottom', 0: 'no dock area'}


def live(args):
    rc = 0
    for app in APPS:
        if args.app and app.key != args.app:
            continue
        with tempfile.TemporaryDirectory(prefix=f'layout-{app.key}-') as home:
            env = isolated_env(home)
            want, err = run_phase(app, 'record', env)
            if err:
                print(f'{app.key}: could not set a layout to remember\n{err}', file=sys.stderr)
                rc = 1
                continue
            got, err = run_phase(app, 'verify', env)
            if err:
                print(f'{app.key}: would not reopen\n{err}', file=sys.stderr)
                rc = 1
                continue
            bad = []
            if app.dock and got.get('dock_area') != want.get('dock_area'):
                bad.append(f"the {app.dock} panel was left in the "
                           f"{AREA_NAMES.get(want.get('dock_area'), '?')} area and came back in the "
                           f"{AREA_NAMES.get(got.get('dock_area'), '?')} area")
            if app.size and got['size'] != want['size']:
                bad.append(f"left {want['size'][0]}x{want['size'][1]}, reopened "
                           f"{got['size'][0]}x{got['size'][1]}")
            if got['pos'] != want['pos']:
                bad.append(f"left at {tuple(want['pos'])}, reopened at {tuple(got['pos'])}")
            if bad:
                rc = 1
                for b in bad:
                    print(f'{app.key}: {b}', file=sys.stderr)
            else:
                what = 'position' if not app.size else 'layout'
                print(f'{app.key}: {what} survived the quit')
    return rc


# --------------------------------------------------------------- corrupt pass

def corrupt(args):
    """A settings file that cannot be read must not stop the app opening.

    Written as text into the ini file rather than through QSettings, because
    that is the shape the damage actually arrives in: a truncated write, a
    settings file edited by hand, or a blob from a Qt that stored it
    differently. The value is a plain string where a QByteArray is expected,
    which is what makes restoreGeometry raise instead of returning False.
    """
    rc = 0
    for app in APPS:
        if args.app and app.key != args.app:
            continue
        with tempfile.TemporaryDirectory(prefix=f'layout-{app.key}-') as home:
            env = isolated_env(home)
            # Let the app write its own settings file first, so the junk goes in
            # beside whatever else it keeps rather than inventing the layout.
            _want, err = run_phase(app, 'record', env)
            if err:
                print(f'{app.key}: would not start to seed its settings\n{err}', file=sys.stderr)
                rc = 1
                continue
            conf = None
            for root, _dirs, files in os.walk(env['XDG_CONFIG_HOME']):
                for fn in files:
                    if fn.endswith('.conf'):
                        conf = os.path.join(root, fn)
            if conf is None:
                print(f'{app.key}: wrote no settings file to corrupt', file=sys.stderr)
                rc = 1
                continue
            with open(conf, encoding='utf-8') as fh:
                text = fh.read()
            out = []
            for line in text.splitlines():
                if line.startswith(('geometry=', 'state=')):
                    out.append(line.split('=', 1)[0] + '=not-a-byte-array')
                else:
                    out.append(line)
            with open(conf, 'w', encoding='utf-8') as fh:
                fh.write('\n'.join(out) + '\n')
            _got, err = run_phase(app, 'verify', env)
            if err:
                rc = 1
                print(f'{app.key}: a corrupt layout stopped it starting\n{err}', file=sys.stderr)
            else:
                print(f'{app.key}: starts on its default layout after a corrupt blob')
    return rc


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--live', action='store_true',
                    help='move a dock, quit, reopen, and check it is still there')
    ap.add_argument('--closed', action='store_true',
                    help='close a panel, quit, reopen: it must still be closed')
    ap.add_argument('--corrupt', action='store_true',
                    help='a junk settings blob must not stop the app starting')
    ap.add_argument('--app', help='limit the live/closed/corrupt passes to one app')
    ap.add_argument('--phase', choices=('record', 'verify', 'shut', 'reopen'),
                    help=argparse.SUPPRESS)   # the subprocess half of --live/--closed
    args = ap.parse_args()

    if args.phase:
        app = BY_KEY[args.app]
        fn = {'record': phase_record, 'verify': phase_verify,
              'shut': phase_shut, 'reopen': phase_reopen}[args.phase]
        print(json.dumps(fn(app)))
        return 0

    rc = static(args)
    if args.live:
        rc |= live(args)
    if args.closed:
        rc |= closed(args)
    if args.corrupt:
        rc |= corrupt(args)
    return rc


if __name__ == '__main__':
    sys.exit(main())
