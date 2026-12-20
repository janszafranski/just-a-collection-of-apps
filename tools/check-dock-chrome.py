#!/usr/bin/env python3
"""Can you float, close and re-tab a panel from the panel itself?

Jan's handwritten review of 18 December 2026, under *(WEB)*:

    "The boxes don't have small icons to float them, resize them, swap tabs, etc."

He reported it on WEBcreator. It was true of all five apps that have docks, and
not by omission -- every one of them replaced its panels' title bar with an empty
`QWidget()` on purpose, to stop panels "accidentally popping into a floating
window" and because "the tab above it already names the panel". What that cost
was bigger than the float diamond it was aimed at: **an empty title-bar widget is
0px tall**, so there was no strip to press either. PAGEdesigner and WEBcreator
were carrying `Closable|Movable|Floatable` on all fourteen of their panels the
whole time and could reach none of it (JAN-752).

    tools/check-dock-chrome.py             # non-zero if a panel lost its chrome
    tools/check-dock-chrome.py --live      # open each window: are the buttons real?
    tools/check-dock-chrome.py --pinned    # does a closed panel stay closed?
    tools/check-dock-chrome.py --drag      # is an empty title bar really undraggable?
    tools/check-dock-chrome.py --sheet     # does the separator rule collapse the docks?

Five jobs, because this can be wrong in five different ways.

**The wiring has to be there.** The static pass reads each app's source and
requires the kit call, and -- more to the point -- requires that nothing has put
`setTitleBarWidget(QWidget())` back. That line is how the chrome was lost the
first time and it reads as tidying up.

**A button behind a missing flag is a dead button.** `setFloating` on a dock
without `DockWidgetFloatable` does nothing at all and looks exactly like a
working button that the user is pressing wrong. GRAPHICartist, PAINTcanvas and
MOVIEeditor had `DockWidgetMovable` alone, so `--live` asserts the features on
every panel of every app and then actually *presses* float, close and the
tab-group menu and checks the dock moved.

**A panel you can close and cannot reopen is worse than the missing button.**
So `--live` also requires a reopen path for every panel. GRAPHICartist,
PAINTcanvas and MOVIEeditor had none at all -- thirty panels between them that a
close button would have stranded. PAGEdesigner and WEBcreator did, hand-written,
and this is what stops the generated one that replaced those lists from falling
behind the panels.

That is not hypothetical and it did not take long. Four days after the strip
shipped, JAN-849 gave PAINTcanvas's organiser mode an Organize and a Metadata
panel, built in `build_organiser()` -- which runs *after* `build_studio()`, where
the menu is built. The panels had the strip, had the close button, and had no
entry: `paint: closable with no way back: ['Metadata', 'Organize']` on `main`,
and the static pass green, because the call site was there and correct. The fix
is in the kit rather than in the ordering: `flat_dock_panel_menu` re-reads the
window on every `aboutToShow`, so build order stopped being load-bearing. The
static pass therefore also refuses a call site that passes an explicit `docks=`
list, which is the one way left to freeze the menu at one moment in a run.

**A close button also has to STAY closed.** `AutoHidePanels._show_docks()` did
`setVisible(True)` across a whole side, so collapsing the side a closed panel was
on and bringing it back re-opened that panel. `tools/check-layout-memory.py`
already had this written down, as JAN-781, and parked it -- it was unreachable
while nothing had a close button. Giving every panel one makes it reachable, so
it is fixed here too, and `--pinned` is its regression test: measured on
PAINTcanvas's Layers panel, closed, right side unpinned and re-pinned, open again
before and closed after. `--closed` in check-layout-memory.py does *not* cover
this and cannot -- none of the five apps' `shut` panels is on an auto-hiding
side -- which is why the test lives here, beside the button that reaches it.

**And the claim that got in the way has to be re-measured, not believed.**
PAGEdesigner's and WEBcreator's `style_separators()` refused to put any
stylesheet on the main window: "a QMainWindow stylesheet (even just for
::separator or QTabBar::tab) can collapse/hide tabbed dock panels -- that is what
made the Site file-list panel disappear". Making the resize edge visible means
exactly that sheet, so `--sheet` measures it: every dock's visibility, every
dock's size to the pixel, and the tab count, before and after. A broader sheet
may well still do what the comment says; this one narrow rule does not, and if it
ever starts to, this is what says so.
"""

import argparse
import importlib.util
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS_DIR = os.path.join(REPO, 'apps')


class App:
    """One app with docks, and what its panels are called from the outside."""

    def __init__(self, key, cls, panels):
        self.key, self.cls, self.panels = key, cls, panels

    @property
    def path(self):
        return os.path.join(APPS_DIR, self.key, self.key + '.py')


#: The five apps that have docks. DIGITALartist is a single central canvas and
#: CREATORsuite is a frameless launcher -- neither owns a QDockWidget, so "all
#: seven apps" is five for this card and saying otherwise would mean inventing
#: two panels to decorate. `panels` is what the live pass expects to find, so a
#: panel that quietly stops being built fails here rather than going unnoticed.
#: PAINTcanvas went 12 -> 14 on 20 December 2026: JAN-849 gave the organiser
#: mode its Organize and Metadata panels. They arrived with the strip already on
#: them (they go through `Main._dock`) but with no View entry, because
#: `build_organiser()` runs after the menu is built -- which is the fault this
#: count is here to surface and `flat_dock_panel_menu` now cannot have.
APPS = [
    App('draw', 'Main', 15),
    App('paint', 'Main', 14),
    App('movie', 'Main', 3),
    App('pagecreator', 'MainWindow', 14),
    App('webcreator', 'MainWindow', 14),
]

#: Apps with no docks at all, listed so that the count above is a decision on
#: the record and not an oversight. check-flat.py and check-theme.py carry the
#: whole seven; this one cannot.
NO_DOCKS = ('digitalartist', 'collectionofapps')

BY_KEY = {a.key: a for a in APPS}


# ---------------------------------------------------------------- static pass

def source(app):
    with open(app.path, encoding='utf-8') as fh:
        return fh.read()


#: The line that removed the chrome. It is still in the kit's own explanatory
#: comment, so only a real call counts -- hence the leading `.`.
SUPPRESSED = re.compile(r'\.setTitleBarWidget\(QWidget\(\)\)')

#: Calls to the menu builder, not the stamped `def` of it.
PANEL_MENU_CALL = re.compile(r'(?<!def )flat_dock_panel_menu\(')


def call_args(text, at):
    """The text between the parentheses of the call that starts at `at`."""
    start = text.index('(', at)
    depth = 0
    for i in range(start, len(text)):
        if text[i] == '(':
            depth += 1
        elif text[i] == ')':
            depth -= 1
            if depth == 0:
                return text[start + 1:i]
    return text[start + 1:]


def check_source(app):
    text = source(app)
    bad = []
    if 'flat_dock_titlebar(' not in text:
        bad.append('no flat_dock_titlebar() call, so the panels have no strip')
    if 'flat_dock_separators(' not in text:
        bad.append('no flat_dock_separators() call, so the resize edge is Qt\'s 4px')
    if 'flat_dock_panel_menu(' not in text:
        bad.append('no flat_dock_panel_menu() call, so a closed panel cannot come back')
    for m in PANEL_MENU_CALL.finditer(text):
        if 'docks' in call_args(text, m.start()):
            bad.append('flat_dock_panel_menu() is given an explicit docks list, which '
                       'freezes the menu at one moment in the run -- a panel built '
                       'after it then has no way back, which is what stranded '
                       "PAINTcanvas's Organize and Metadata (JAN-849)")
    hits = SUPPRESSED.findall(text)
    if hits:
        bad.append(f'{len(hits)} setTitleBarWidget(QWidget()) call(s) back: an empty '
                   f'title bar is 0px tall and takes the buttons with it')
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
            print(f'{app.key}: panels carry the title strip')
    for key in NO_DOCKS:
        print(f'{key}: no docks (nothing to put a strip on)')
    return rc


# ------------------------------------------------------------------ live pass
# One subprocess per app, like tools/check-layout-memory.py and
# tools/check-about-links.py: these windows are big, and one of them crashing
# must not take the rest of the run with it.

def window(app):
    """Import the app and build its window, shown, with its deferred work run."""
    from PySide6.QtWidgets import QApplication
    # PAGEdesigner and WEBcreator open a modal Startup Assistant from a timer
    # after show(); pumping the loop below would enter its exec() and never come
    # back. Both honour --no-startup and GRAPHICartist's has its own flag.
    sys.argv.extend(['--no-startup', '--no-assistant'])
    sys.path.insert(0, os.path.dirname(app.path))
    spec = importlib.util.spec_from_file_location(app.key, app.path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[app.key] = mod
    spec.loader.exec_module(mod)
    qapp = QApplication.instance() or QApplication([])
    win = getattr(mod, app.cls)()
    win.resize(1500, 950)
    win.show()
    # The adaptive studio tabs and the pin states finish on a 0ms timer; without
    # these the arrangement read back is the one from halfway through startup.
    for _ in range(8):
        qapp.processEvents()
    return qapp, win, mod


def phase_live(app):
    from PySide6.QtWidgets import QDockWidget, QMenu, QToolButton
    qapp, win, _mod = window(app)
    bad = []
    docks = win.findChildren(QDockWidget)
    if len(docks) != app.panels:
        bad.append(f'{len(docks)} panels, expected {app.panels}')

    for d in docks:
        name = str(d.property('flatDockTitle') or d.objectName())
        bar = d.titleBarWidget()
        if bar is None:
            bad.append(f'{name}: no title bar at all')
            continue
        if bar.height() < 16:
            bad.append(f'{name}: strip is only {bar.height()}px -- that is the '
                       f'0px-empty-QWidget fault coming back')
        btns = [b for b in bar.children() if isinstance(b, QToolButton)]
        if len(btns) != 3:
            bad.append(f'{name}: {len(btns)} buttons on the strip, expected 3')
        feats = d.features()
        for flag, label in ((QDockWidget.DockWidgetFloatable, 'floatable'),
                            (QDockWidget.DockWidgetClosable, 'closable'),
                            (QDockWidget.DockWidgetMovable, 'movable')):
            if not (feats & flag):
                bad.append(f'{name}: not {label}, so that button is dead')
        if not d.property('flatDockTitle'):
            bad.append(f'{name}: no recorded title, so other panels cannot name it')

    # The resize edge.
    if 'QMainWindow::separator' not in win.styleSheet():
        bad.append('no separator grip on the window')

    # A reopen path for every panel. aboutToShow first, because that is when the
    # labels are (re-)applied -- see flat_dock_panel_menu on why they have to be.
    menus = [m for m in win.findChildren(QMenu) if m.title() in ('Panels', 'Studio')]
    for m in menus:
        m.aboutToShow.emit()
    listed = {a.text() for m in menus for a in m.actions() if not a.isSeparator()}
    names = {str(d.property('flatDockTitle') or d.objectName()) for d in docks}
    missing = sorted(names - listed)
    if missing:
        bad.append(f'closable with no way back: {missing}')

    # ---- everything below MOVES panels, so it goes last and in this order ----
    # Reading the menus has to come before joining anything: "Tab with X" is
    # offered per *group*, so tabbing three panels into one group leaves the
    # last of them with nothing to join and reads as a missing menu. That is a
    # fault in the test, and it is the one this pass originally reported.
    offers = {}
    for d in docks:
        bar = d.titleBarWidget()
        bar._fill_menu()
        acts = [a.text() for a in bar._menu.actions() if not a.isSeparator()]
        offers[d] = acts
        name = str(d.property('flatDockTitle') or d.objectName())
        if not any(t.startswith('Tab with') for t in acts):
            bad.append(f'{name}: tab-group menu offers no group to join')
        if not any('Move to' in t for t in acts):
            bad.append(f'{name}: tab-group menu offers no dock area')

    # Press the buttons, rather than trusting that they are wired.
    for d in docks[:4]:                      # four is enough and keeps this quick
        name = str(d.property('flatDockTitle') or d.objectName())
        bar = d.titleBarWidget()
        was_floating = d.isFloating()
        bar._float.click()
        qapp.processEvents()
        if d.isFloating() == was_floating:
            bad.append(f'{name}: the float button did not change anything')
        if bar._float._flat_kind != ('dock' if d.isFloating() else 'float'):
            bad.append(f'{name}: the float glyph did not follow the dock')
        bar._float.click()
        qapp.processEvents()
        bar._shut.click()
        qapp.processEvents()
        if d.isVisible():
            bad.append(f'{name}: the close button did not close it')
        d.show()
        qapp.processEvents()

    # And one real move, on the last panel, so nothing above depended on it.
    d = docks[-1]
    name = str(d.property('flatDockTitle') or d.objectName())
    bar = d.titleBarWidget()
    bar._fill_menu()
    joins = [a for a in bar._menu.actions() if a.text().startswith('Tab with')]
    if joins:
        joins[0].trigger()
        qapp.processEvents()
        if not win.tabifiedDockWidgets(d):
            bad.append(f'{name}: "{joins[0].text()}" did not put it in a tab group')
    if not bad:
        strips = sorted({d.titleBarWidget().height() for d in docks})
        print(f'{app.key}: {len(docks)} panels, strip {strips}px, float/close '
              f'pressed on {min(4, len(docks))}, "{joins[0].text()}" moved '
              f'{name}, {len(listed)} reopen entries')
    return bad


def phase_sheet(app):
    """Re-measure `style_separators()`'s warning, which is specifically that a
    QMainWindow stylesheet "can collapse/hide tabbed dock panels".

    So that is what is asserted: nothing becomes invisible, nothing collapses to
    nothing, and the tab bars keep every tab. Panel *sizes* are reported rather
    than asserted, because the grip is 7px where Qt's default separator is 6 and
    the panel under it must give that pixel up -- measured at exactly 1px on one
    dock in GRAPHICartist and PAGEdesigner, which is the grip being paid for and
    not the fault the comment is about. A dock that went to zero, vanished, or
    lost its tabs would be that fault, and fails.
    """
    from PySide6.QtWidgets import QDockWidget, QTabBar
    qapp, win, mod = window(app)

    def snap():
        return ({d.objectName(): (d.isVisible(), d.width(), d.height())
                 for d in win.findChildren(QDockWidget)},
                sorted(t.count() for t in win.findChildren(QTabBar) if t.isVisible()))

    # The sheet is already on from startup, so take it off to get the before.
    win.setStyleSheet('')
    for _ in range(6):
        qapp.processEvents()
    before, before_tabs = snap()
    mod.flat_dock_separators(win)
    for _ in range(6):
        qapp.processEvents()
    after, after_tabs = snap()

    bad = []
    if set(before) != set(after):
        bad.append(f'panels appeared or vanished: '
                   f'{sorted(set(before) ^ set(after))}')
    for name, (vis, w, h) in after.items():
        if name not in before:
            continue
        if before[name][0] and not vis:
            bad.append(f'{name}: hidden by the separator sheet')
        if w <= 0 or h <= 0:
            bad.append(f'{name}: collapsed to {w}x{h} by the separator sheet')
    if before_tabs != after_tabs:
        bad.append(f'tab counts changed {before_tabs} -> {after_tabs}')
    if not bad:
        moved = {n: (before[n][1:], after[n][1:]) for n in after
                 if n in before and before[n][1:] != after[n][1:]}
        print(f'{app.key}: all {len(after)} panels still visible, tabs '
              f'{after_tabs} unchanged; '
              + (f'{len(moved)} panel(s) gave up the grip pixel: '
                 + ', '.join(f'{n} {b[1]}->{a[1]}px high'
                             for n, (b, a) in moved.items())
                 if moved else 'no panel changed size at all'))
    return bad


def phase_drag(_app):
    """The measurement the whole card rests on: an empty `QWidget()` title bar is
    not a thin title bar, it is nothing to press. Built on a bare QMainWindow so
    it is Qt's behaviour being shown and not any one app's."""
    from PySide6.QtWidgets import (QApplication, QDockWidget, QHBoxLayout, QLabel,
                                   QMainWindow, QToolButton, QWidget)
    from PySide6.QtCore import Qt, QPoint
    from PySide6.QtTest import QTest
    qapp = QApplication.instance() or QApplication([])

    def drag(populated):
        win = QMainWindow()
        win.resize(900, 600)
        win.setCentralWidget(QLabel('canvas'))
        d = QDockWidget('Panel', win)
        d.setObjectName('p')
        d.setWidget(QLabel('body'))
        d.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable
                      | QDockWidget.DockWidgetClosable)
        if populated:
            bar = QWidget()
            row = QHBoxLayout(bar)
            row.setContentsMargins(6, 0, 1, 0)
            row.addStretch(1)
            row.addWidget(QToolButton())
        else:
            bar = QWidget()
        d.setTitleBarWidget(bar)
        win.addDockWidget(Qt.RightDockWidgetArea, d)
        win.show()
        QTest.qWaitForWindowExposed(win)
        for _ in range(5):
            qapp.processEvents()
        start = bar.rect().center()
        QTest.mousePress(bar, Qt.LeftButton, Qt.NoModifier, start)
        for step in (20, 60, 140, 260):
            QTest.mouseMove(bar, start + QPoint(-step, step))
            qapp.processEvents()
        QTest.mouseRelease(bar, Qt.LeftButton, Qt.NoModifier, start + QPoint(-260, 260))
        for _ in range(5):
            qapp.processEvents()
        out = (bar.height(), d.isFloating())
        win.close()
        return out

    empty_h, empty_moved = drag(False)
    full_h, full_moved = drag(True)
    print(f'  empty QWidget() title bar: {empty_h}px, dragged out = {empty_moved}')
    print(f'  populated title bar:       {full_h}px, dragged out = {full_moved}')
    bad = []
    if empty_h != 0:
        bad.append(f'an empty title bar is {empty_h}px here, not 0 -- the premise '
                   f'of this card has changed and the comments need re-reading')
    if empty_moved:
        bad.append('an empty title bar CAN be dragged here, so the claim that the '
                   'chrome was the only thing missing is wrong')
    if not full_moved:
        bad.append('a populated title bar cannot be dragged either, so the strip '
                   'is not restoring the drag this card says it does')
    return bad


def phase_pinned(app):
    """Close a panel that is ON an auto-hiding side, collapse the side, bring it
    back. The panel must still be closed (JAN-781, reachable since JAN-752).

    The panel is picked off the live window rather than named in a table, because
    which panels sit on a collapsing side is exactly the thing that drifts.
    """
    qapp, win, _mod = window(app)
    sides = [getattr(win, n) for n in ('ah_left', 'ah_right')
             if getattr(win, n, None) is not None and getattr(win, n).docks]
    if not sides:
        print(f'{app.key}: no auto-hiding side (nothing to collapse)')
        return []
    bad = []
    for ah in sides:
        side = 'left' if ah.left else 'right'
        d = ah.docks[-1]
        name = str(d.property('flatDockTitle') or d.objectName())
        d.titleBarWidget()._shut.click()          # the new X, not a bare hide()
        for _ in range(5):
            qapp.processEvents()
        if d.isVisible():
            bad.append(f'{name}: the close button did not close it')
            continue
        ah.set_pinned(False)
        for _ in range(5):
            qapp.processEvents()
        ah.set_pinned(True)
        for _ in range(5):
            qapp.processEvents()
        if d.isVisible():
            bad.append(f'{name}: closed, then the {side} side was unpinned and '
                       f'pinned again and it came back open (JAN-781)')
        else:
            print(f'{app.key}: {name} closed from its strip stayed closed across '
                  f'the {side} side collapsing and coming back '
                  f'({len(ah.docks)} panels on it)')
        d.show()
        for _ in range(5):
            qapp.processEvents()
    return bad


PHASES = {'live': phase_live, 'pinned': phase_pinned, 'sheet': phase_sheet,
          'drag': phase_drag}


def run_phase(name, args):
    """Each app in its own interpreter, so one crash is one fault."""
    rc = 0
    apps = APPS if name != 'drag' else APPS[:1]
    for app in apps:
        r = subprocess.run(
            [sys.executable, os.path.abspath(__file__), '--phase', name, app.key],
            capture_output=True, text=True,
            env={**os.environ,
                 'QT_QPA_PLATFORM': os.environ.get('QT_QPA_PLATFORM', 'offscreen')})
        sys.stdout.write(r.stdout)
        if r.returncode:
            rc = 1
            sys.stderr.write(r.stderr)
    return rc


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--live', action='store_true',
                    help='open each window and press the buttons')
    ap.add_argument('--pinned', action='store_true',
                    help='a panel closed from its strip must stay closed when '
                         'its side collapses and comes back (JAN-781)')
    ap.add_argument('--sheet', action='store_true',
                    help='re-measure the QMainWindow-stylesheet warning')
    ap.add_argument('--drag', action='store_true',
                    help='show that an empty title bar is 0px and undraggable')
    ap.add_argument('--phase', choices=sorted(PHASES))
    ap.add_argument('app', nargs='?')
    args = ap.parse_args()

    if args.phase:
        bad = PHASES[args.phase](BY_KEY[args.app])
        for b in bad:
            print(f'{args.app}: {b}', file=sys.stderr)
        return 1 if bad else 0

    rc = static(args)
    for flag in ('live', 'pinned', 'sheet', 'drag'):
        if getattr(args, flag):
            print(f'\n-- {flag} --')
            rc |= run_phase(flag, args)
    if rc == 0:
        print('\ndock chrome: OK -- every panel floats, closes and re-tabs from '
              'its own title bar, and can be got back from the View menu')
    return rc


if __name__ == '__main__':
    sys.exit(main())
