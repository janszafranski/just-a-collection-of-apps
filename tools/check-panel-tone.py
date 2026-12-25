#!/usr/bin/env python3
"""Is a Studio panel on a dark scheme the colour of the bottom row?

Jan, 24 December 2026, on JAN-1012: *"the inner panels on the right tab are too
black... lighten them... possibly to the same colour as the bottom row of the
app... and the same on the left tab... replicate the changes across the other
apps for conformity."* Measured on his own scheme the panels were the window,
`#0d0d0d`, against a `#262626` hint line at the bottom.

    tools/check-panel-tone.py          # non-zero if a dark panel went black again

The colour was never a token. `QScrollArea.setWidget` turns `autoFillBackground`
on, so a scrolled panel body filled itself with the raw window colour under every
rule, and a body that scrolls nothing painted nothing and showed the main window
behind it. `flat_dock_titlebar` now gives every dock a sheet that paints the dock
in `flat_dock_body_tone()` and tells its scroll areas' contents to be
transparent. So this is measured in pixels off a shown window, not read off a
sheet: the sheet was right in the source before and the panels were still black.

Each app with docks is opened offscreen on `tools/fixtures/scheme-dark.json`,
switched to light and back to dark on the fixtures, and on each pass:

  * dark: no visible panel may be more than `MAX_WINDOW_SHARE` raw window
    colour, and every one must show the bottom row's own tone;
  * light: the dock sheet must carry the window's own colour, so a light panel
    has not moved;
  * and the switch must not take the process down. Clearing a dock's sheet
    mid-switch did exactly that -- a segfault in the next application sheet,
    on all four Studio apps -- which is why the light sheet is not empty.

WEBcreator's status bar, the thin second row under its hint row, is held to the
same two rules (JAN-1016): it was the last window-black strip on a dark scheme.

One interpreter per app, so a crash is one app's fault and says which.
"""

import collections
import importlib.util
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, 'tools', 'fixtures')

#: The apps with docks -- the same five as check-dock-chrome.py.
APPS = [('draw', 'Main'), ('paint', 'Main'), ('movie', 'Main'),
        ('pagecreator', 'MainWindow'), ('webcreator', 'MainWindow')]

#: How much of a dark panel may still be the raw window colour. Not zero: a
#: panel can draw a window-coloured control of its own. Before the fix the
#: Colour panels were 90% window; after it, none is over 1%.
MAX_WINDOW_SHARE = 0.05


def colours(img, widget, win):
    from PySide6.QtCore import QPoint
    tl = widget.mapTo(win, QPoint(0, 0))
    c = collections.Counter()
    for y in range(max(0, tl.y()), min(img.height(), tl.y() + widget.height()), 3):
        for x in range(max(0, tl.x()), min(img.width(), tl.x() + widget.width()), 3):
            c[img.pixelColor(x, y).name()] += 1
    return c


def phase(key, cls_name):
    os.environ['JUSTA_SCHEME_FILE'] = os.path.join(FIXTURES, 'scheme-dark.json')
    os.environ.pop('JUSTA_THEME', None)
    path = os.path.join(REPO, 'apps', key, key + '.py')
    sys.argv = [path, '--no-startup', '--no-assistant']
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location(key, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QApplication, QDockWidget
    app = QApplication.instance() or QApplication(sys.argv)
    mod.theme_follow_desktop(app)
    cls = getattr(mod, cls_name)
    if hasattr(cls, 'after_show'):
        cls.after_show = lambda self: None
    win = cls()
    win.resize(1500, 950)
    win.show()
    mod.flat_scroll(win)

    bad = []
    for mode in ('dark', 'light', 'dark'):
        pal, now, _src = mod.theme_resolve(mode)
        app.setPalette(pal)
        mod.theme_repolish()
        for _ in range(20):
            app.processEvents()
        window = app.palette().color(QPalette.Window).name()
        bar = mod.flat_bar_tone()
        img = win.grab().toImage()
        seen = 0
        for d in win.findChildren(QDockWidget):
            body = d.widget()
            if (body is None or not d.isVisible() or not body.isVisible()
                    or d.visibleRegion().isEmpty()):
                continue
            seen += 1
            name = d.objectName()
            if now == 'dark':
                c = colours(img, body, win)
                total = sum(c.values()) or 1
                share = c[window] / total
                if share > MAX_WINDOW_SHARE:
                    bad.append(f'{name} ({mode}): {share:.0%} of the panel is the '
                               f'window {window}, not the bottom row {bar}')
                if not c[bar]:
                    bad.append(f'{name} ({mode}): the bottom row tone {bar} is '
                               f'nowhere in the panel')
            elif f'background:{window};' not in d.styleSheet():
                bad.append(f'{name} ({mode}): the dock sheet does not carry the '
                           f'window {window}, so a light panel is not where it was: '
                           f'{d.styleSheet()[:80]!r}')
        if not seen:
            bad.append(f'{mode}: no visible panel to measure')
        # WEBcreator's second row, the status bar under its hint row (JAN-1016):
        # the same rule as a panel -- the bottom row's tone on dark, unmoved on light.
        if getattr(win, 'hint_row', None) is not None:
            sb = win.statusBar()
            if now == 'dark':
                c = colours(img, sb, win)
                share = c[window] / (sum(c.values()) or 1)
                if share > MAX_WINDOW_SHARE or not c[bar]:
                    bad.append(f'status row ({mode}): {share:.0%} window {window}, '
                               f'{c[bar]} samples of the bottom row {bar}')
            elif f'background:{window};' not in sb.styleSheet():
                bad.append(f'status row ({mode}): the sheet does not carry the '
                           f'window {window}: {sb.styleSheet()[:80]!r}')
        print(f'{key}: {mode} -- {seen} panel(s) measured, window {window}, '
              f'bottom row {bar}')
    return bad


def main():
    if len(sys.argv) == 4 and sys.argv[1] == '--phase':
        key = sys.argv[2]
        bad = phase(key, sys.argv[3])
        for b in bad:
            print(f'{key}: {b}', file=sys.stderr)
        sys.stdout.flush()
        os._exit(1 if bad else 0)       # skip Qt teardown; the verdict is in
    rc = 0
    for key, cls in APPS:
        r = subprocess.run(
            [sys.executable, os.path.abspath(__file__), '--phase', key, cls],
            capture_output=True, text=True,
            env={**os.environ,
                 'QT_QPA_PLATFORM': os.environ.get('QT_QPA_PLATFORM', 'offscreen')})
        sys.stdout.write(r.stdout)
        if r.returncode:
            rc = 1
            err = [ln for ln in r.stderr.splitlines()
                   if not ln.startswith(('qt.', 'propagateSizeHints'))]
            sys.stderr.write('\n'.join(err[-20:]) + '\n')
            if r.returncode < 0:
                print(f'{key}: crashed (signal {-r.returncode}) switching '
                      f'dark -> light -> dark', file=sys.stderr)
    if rc == 0:
        print('\npanel tone: OK -- every dark Studio panel is the bottom row, '
              'and light panels have not moved')
    return rc


if __name__ == '__main__':
    sys.exit(main())
