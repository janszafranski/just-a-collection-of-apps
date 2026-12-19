#!/usr/bin/env python3
"""Does the Settings box open at a size the screen can show?

Jan's handwritten review of 18 December 2026, page 1 under *(All)*:

    "Settings box is too large when it pops up"

Only two apps have a Settings dialog -- PAGEdesigner and WEBcreator -- and both
opened it with a pixel height written into the source: `dlg.resize(560, 600)` and
`dlg.resize(560, 660)`. A pixel height is the same number on a 4K desktop and on
a laptop that cannot show it, and there was no `availableGeometry()`, no
`setMaximumHeight` and no screen fraction anywhere in either dialog to catch the
second case. The form was *already* inside a `QScrollArea(setWidgetResizable)`,
so the height was never load-bearing: whatever does not fit can scroll (JAN-758).

    tools/check-dialog-fit.py            # non-zero if a literal height came back
    tools/check-dialog-fit.py --live     # open the real dialog: does it fit, and
                                         # can every field still be reached?

Three passes, because the three ways this goes wrong are not the same way.

**The literal must stay gone.** The static pass reads the two call sites and
fails on a `resize(` with a second argument, or on a missing `fit_to_screen`
call. This is the one that catches the regression actually worth catching -- a
new field added to the form, the dialog looking cramped, and a tall number typed
back in.

**The clamp has to clamp.** `fit_to_screen` is called with a stub: any object
answering `screen()`, `sizeHint()` and `resize()` will do, which is the whole
reason the helper takes the dialog rather than reaching for the window. So the
arithmetic is checked against screens this box does not have -- a 4K desktop, a
768-high laptop, and a 500-high one where the clamp is the only thing standing
between Jan and a dialog taller than his display. No Qt window, no display.

**And the fields have to stay reachable.** Clamping a dialog that could not
scroll would trade "too large" for "cannot reach the bottom half", which is a
worse bug than the one reported. `--live` opens the real dialog in each app and
requires both: it fits inside availableGeometry, and its scroll area really does
have somewhere to scroll to.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS_DIR = os.path.join(REPO, 'apps')

#: app key -> window class. The two apps with a Settings dialog; `update_settings`
#: is the method both spell it in.
APPS = {'pagecreator': 'MainWindow', 'webcreator': 'MainWindow'}

#: The fraction of the screen fit_to_screen() is expected to cap at. Kept here as
#: well as in the apps so a change to one is a red check and not a silent drift.
FRAC = 0.8


def path_of(key):
    return os.path.join(APPS_DIR, key, key + '.py')


# ---------------------------------------------------------------- static pass

def settings_body(key):
    """The source of update_settings(), from its def to the next one."""
    text = open(path_of(key), encoding='utf-8').read()
    start = text.index('    def update_settings(self):')
    end = text.index('\n    def ', start + 10)
    return text[start:end], text


def check_source(key):
    body, text = settings_body(key)
    bad = []
    if 'def fit_to_screen(' not in text:
        bad.append('no fit_to_screen() helper')
    if 'fit_to_screen(dlg' not in body:
        bad.append('update_settings() does not call fit_to_screen(), so nothing '
                   'clamps the dialog to the screen')
    # A height written down is the fault itself, whatever else is present.
    for m in re.finditer(r'\bdlg\.resize\(([^)]*)\)', body):
        if ',' in m.group(1):
            bad.append(f'a literal dialog size is back: dlg.resize({m.group(1)})')
    if 'QScrollArea' not in body:
        bad.append('no scroll area, so a clamped dialog would hide its own fields')
    return bad


# ----------------------------------------------------------- arithmetic pass
# The helper is duck-typed on purpose, so the clamp can be checked on screens
# this machine does not have.

class FakeScreen:
    def __init__(self, w, h):
        self._w, self._h = w, h

    def availableGeometry(self):
        class G:
            pass
        g = G()
        g.width = lambda: self._w
        g.height = lambda: self._h
        return g


class FakeDialog:
    """Answers the three calls fit_to_screen() makes, and records the resize."""

    def __init__(self, screen, hint_h):
        self._screen, self._hint_h = screen, hint_h
        self.resized = None

    def screen(self):
        return self._screen

    def sizeHint(self):
        class S:
            pass
        s = S()
        s.height = lambda: self._hint_h
        return s

    def resize(self, w, h):
        self.resized = (w, h)


#: (screen w, h, what the layout asks for, what it must open at). The first is a
#: tall desktop, where the dialog's own layout is the smaller number and wins; the
#: rest are displays where the screen is, which is the case that was unhandled.
CASES = [
    ((3840, 2160), 520, (560, 520)),
    ((1920, 1080), 520, (560, 520)),
    ((1366, 768),  660, (560, 614)),
    ((1280, 500),  660, (560, 400)),
    ((640, 480),   660, (512, 384)),
]


def check_clamp(key, mod):
    bad = []
    for (sw, sh), hint, want in CASES:
        dlg = FakeDialog(FakeScreen(sw, sh), hint)
        mod.fit_to_screen(dlg, 560)
        got = dlg.resized
        if got != want:
            bad.append(f'on a {sw}x{sh} screen with a {hint}px layout it opens at '
                       f'{got}, not {want}')
            continue
        if got[1] > int(sh * FRAC) or got[1] > max(hint, 0):
            bad.append(f'on a {sw}x{sh} screen it opens at {got[1]}px, over both the '
                       f'layout ({hint}) and {FRAC} of the screen')
    return bad


# ------------------------------------------------------------------ live pass

def measure(key, cls):
    """Open the real Settings dialog and read its geometry back.

    exec() is replaced for the duration: the dialog is modal and the point is to
    measure it, not to answer it. It is returned rejected, so update_settings()
    takes its early `return` and writes nothing to QSettings."""
    from PySide6.QtWidgets import QApplication, QDialog, QScrollArea
    p = path_of(key)
    sys.argv = [p, '--no-startup', '--no-assistant']
    sys.path.insert(0, os.path.dirname(p))
    spec = importlib.util.spec_from_file_location(key, p)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    qapp = QApplication.instance() or QApplication([])
    win = getattr(mod, cls)()
    win.show()
    for _ in range(8):
        qapp.processEvents()

    seen = {}

    def fake_exec(self):
        self.show()
        for _ in range(4):
            QApplication.instance().processEvents()
        seen['size'] = (self.width(), self.height())
        areas = self.findChildren(QScrollArea)
        seen['scrollable'] = [a.verticalScrollBar().maximum() > 0 for a in areas]
        self.hide()
        return 0

    QDialog.exec = fake_exec
    win.update_settings()

    bad = []
    if 'size' not in seen:
        return [f'{key}: update_settings() never opened a dialog']
    w, h = seen['size']
    avail = QApplication.primaryScreen().availableGeometry()
    if h > avail.height() or w > avail.width():
        bad.append(f'opens {w}x{h} on a {avail.width()}x{avail.height()} screen -- '
                   f'it does not fit')
    if h > int(avail.height() * FRAC):
        bad.append(f'opens {h}px tall, over {FRAC} of the {avail.height()}px screen')
    if not seen['scrollable']:
        bad.append('the dialog has no scroll area to reach the rest of the form with')
    elif not any(seen['scrollable']):
        bad.append('nothing scrolls, so a clamped dialog has fields nobody can reach')
    if not bad:
        print(f'{key}: Settings opens {w}x{h} on {avail.width()}x{avail.height()}, '
              f'form scrolls')
    return [f'{key}: {b}' for b in bad]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--live', action='store_true',
                    help='open the real dialog in each app and measure it')
    ap.add_argument('--measure', metavar='APP', help=argparse.SUPPRESS)
    args = ap.parse_args()

    if args.measure:
        bad = measure(args.measure, APPS[args.measure])
        for b in bad:
            print(b, file=sys.stderr)
        return 1 if bad else 0

    if args.live:
        import subprocess
        env = dict(os.environ)
        env.setdefault('QT_QPA_PLATFORM', 'offscreen')
        rc = 0
        for key in APPS:
            cmd = [sys.executable, os.path.abspath(__file__), '--measure', key]
            if subprocess.call(cmd, env=env) != 0:
                rc = 1
        return rc

    rc = 0
    for key in APPS:
        bad = check_source(key)
        if not bad:
            # Importing the app for the arithmetic pass needs Qt but no window and
            # no display; skip the clamp pass rather than fail if Qt is absent.
            spec = importlib.util.spec_from_file_location('_fit_' + key, path_of(key))
            mod = importlib.util.module_from_spec(spec)
            sys.modules['_fit_' + key] = mod
            sys.argv = [path_of(key), '--no-startup', '--no-assistant']
            sys.path.insert(0, os.path.dirname(path_of(key)))
            spec.loader.exec_module(mod)
            bad = check_clamp(key, mod)
        if bad:
            rc = 1
            for b in bad:
                print(f'{key}: {b}', file=sys.stderr)
        else:
            print(f'{key}: Settings is clamped to the screen, no literal height')
    return rc


if __name__ == '__main__':
    sys.exit(main())
