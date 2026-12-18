"""Does every control say what it does when you hover it?

    cd ~/.local/share/webcreator && python3 -m unittest -v test_hints

JAN-727, under JAN-724. Jan, 16 December: *"there are no (or very little) hints
on hover in the apps. Please add them to all apps as a matter of urgency, and
remember to add them whenever something new is added to any of the apps."*

The second half of that sentence is what this file is for. The hints themselves
are a morning's authoring; a test that fails when control number 561 arrives
without one is the part that is still working in six months.

``unittest`` and not pytest, to match ``test_chrome`` and ``test_webplus_import``
beside it, which need nothing installed.

**What this asserts, and why it is not a count of setToolTip calls.** Two Qt
defaults make a hover hint look present when it is not, and both were live in
this app when the card was written:

  * ``QAction.toolTip()`` falls back to the action's own ``text()``. An action
    nobody ever wrote a hint for still answers toolTip() with its label, so
    hovering Cut said "Cut" -- present by every API a test could ask, and worth
    nothing to the reader. 246 of WEBcreator's controls were in that state.
  * a QMenu draws no tooltips **at all** unless it is told
    ``setToolTipsVisible(True)``, and exactly one menu here was (the theme
    submenu, inside the desktop theme kit). 213 menu actions could not have
    shown a hint whatever it said.

So ``EveryControlSaysSomething`` rejects the label echo rather than counting it,
``MenusAreNotHintBlind`` covers the second, and ``HoverRenders`` does not trust
either: it drives a real ``QHelpEvent`` at a real control and reads the text back
off ``QToolTip`` as the screen got it. A coverage number taken without that last
one is a number about nothing, which is the trap the parent card named.

The census and the cross-app budget live in ``tools/check-hints.py``; this file
is WEBcreator holding its own line at zero.
"""

import os
import sys
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QEvent                                     # noqa: E402
from PySide6.QtGui import QHelpEvent                                  # noqa: E402
from PySide6.QtWidgets import (QApplication, QMenu, QToolButton,      # noqa: E402
                               QToolTip)

APP = QApplication.instance() or QApplication([])

import webcreator as W                                                # noqa: E402

#: See the note in test_chrome: after_show opens the startup chooser, which
#: offscreen is a modal dialog with nothing there to dismiss it, and then goes to
#: the network. It has to be stubbed on the class and before the first instance,
#: because __init__ arms it with QTimer.singleShot and that binds the method
#: there and then.
W.MainWindow.after_show = lambda self: None

_WIN = []


def window():
    """One window for the whole file -- a MainWindow costs seconds to build."""
    if not _WIN:
        w = W.MainWindow()
        w.resize(1456, 900)
        w.show()
        for _ in range(40):
            APP.processEvents()
        _WIN.append(w)
    return _WIN[0]


def settle():
    for _ in range(10):
        APP.processEvents()


def open_every_menu(w):
    """Open and close each menu once, the way a user reaching for one does.

    The kit hints a menu at its construction site and again on the way open, and
    the second pass is what reaches an action a handler added since -- Open
    Recent is filled by `aboutToShow`. So a test that reads tooltips off a
    never-opened menu is reading the wrong moment.
    """
    for m in w.findChildren(QMenu):
        m.show()
        APP.processEvents()
        m.hide()
    settle()


class TheKitIsPresent(unittest.TestCase):
    """The shared mechanism is in this file, not just in the tool that writes it."""

    def test_the_app_carries_the_control_hints_kit(self):
        for name in ('hint_key', 'hint_echo', 'control_hint', 'hint_controls',
                     'apply_control_hints', 'install_menu_hints', 'hint_menu'):
            self.assertTrue(hasattr(W, name),
                            f'{name} is missing -- run tools/check-hints.py --write')

    def test_hint_key_folds_the_punctuation_a_label_varies_by(self):
        # The same control is 'Save &As…' on the menu and 'Save As' on a button,
        # and must not need two entries in CONTROL_HINTS to be covered twice.
        self.assertEqual(W.hint_key('Save &As…'), W.hint_key('Save As'))
        self.assertEqual(W.hint_key('&Delete\tDel'), 'delete')
        self.assertEqual(W.hint_key('  Zoom   In  '), 'zoom in')

    def test_hint_echo_is_what_tells_a_hint_from_its_own_label(self):
        self.assertTrue(W.hint_echo('Cut', 'Cu&t'))
        self.assertTrue(W.hint_echo('Zoom In', '&Zoom In'))
        self.assertFalse(W.hint_echo('Look closer at the page', '&Zoom In'))
        # A control with no label cannot be echoing one: the icon-only buttons on
        # the rails have no text to repeat, so anything they say is new.
        self.assertFalse(W.hint_echo('anything', ''))


class HintsSayWhatTheControlDoes(unittest.TestCase):
    """The authored text, judged as prose rather than as coverage.

    This is the defect JAN-723 actually reported -- "Fill Type" on a control
    labelled Fill Type -- and it is the one a coverage percentage cannot see.
    """

    def test_no_hint_merely_repeats_its_own_label(self):
        bad = [k for k, v in W.CONTROL_HINTS.items() if W.hint_key(v) == k]
        self.assertEqual(bad, [], f'these hints are their own label back: {bad}')

    def test_no_hint_opens_by_naming_the_control_it_is_on(self):
        """'Fill Type — chooses the fill type' reads as a hint and is not one.

        Multi-word labels only, and that exemption is the point rather than a
        loophole. A one-word label on a command is its *verb* -- Open, Save,
        Publish -- and the hint that says what it does has to start with that
        verb: "Open a site saved on this computer" is the sentence wanted, not a
        tautology. The defect is a noun-phrase label repeated before the
        explanation, which takes two words to happen.
        """
        bad = [k for k, v in W.CONTROL_HINTS.items()
               if ' ' in k and W.hint_key(v).startswith(k + ' ')]
        self.assertEqual(bad, [], f'these hints open with their own label: {bad}')

    def test_no_hint_is_a_fragment_or_ends_mid_sentence(self):
        bad = [k for k, v in W.CONTROL_HINTS.items()
               if len(v) < 12 or v.endswith(('.', ',', ' ', ':'))]
        self.assertEqual(bad, [], f'these hints are too short or end oddly: {bad}')

    def test_there_is_a_body_of_authored_text_at_all(self):
        # A guard against the dict being emptied and the suite still passing
        # because every control happened to carry a construction-site tooltip.
        self.assertGreaterEqual(len(W.CONTROL_HINTS), 200)


class EveryControlSaysSomething(unittest.TestCase):
    """The guardrail. A control added without a hint fails here.

    This is the registry: WEBcreator has no UI spec to enumerate the way
    GRAPHICartist and PAGEdesigner do, its controls are built one at a time, and
    objectName is set on 1 of 294 actions -- so the live widget tree is the only
    list of controls that exists, and walking it is also the only way to count a
    control built in a loop.
    """

    def test_no_control_hovers_to_nothing(self):
        w = window()
        open_every_menu(w)
        blank = sorted({W.control_label(c) or type(c).__name__
                        for c in W.hint_controls(w) if not c.toolTip()})
        self.assertEqual(blank, [], f'{len(blank)} controls have no hover hint: '
                                    f'{blank}')

    def test_no_control_hovers_to_its_own_label(self):
        w = window()
        open_every_menu(w)
        echo = sorted({W.control_label(c) for c in W.hint_controls(w)
                       if c.toolTip() and W.hint_echo(c.toolTip(),
                                                      W.control_label(c))})
        self.assertEqual(echo, [], f'{len(echo)} controls hover to their own label '
                                   f'read back: {echo}')

    def test_the_walk_actually_found_the_controls(self):
        """The two assertions above both pass over an empty list.

        `hint_controls` is the thing being trusted, so pin a floor under it: if a
        refactor stops it seeing the toolbars, the guardrail must fail rather than
        quietly certify nothing.
        """
        w = window()
        self.assertGreater(len(W.hint_controls(w)), 400)


class MenusAreNotHintBlind(unittest.TestCase):
    """Qt's QMenu default, which made 213 authored hints undrawable."""

    def test_a_plain_qmenu_still_defaults_to_hiding_tooltips(self):
        """The negative control, so the test below is known to be measuring.

        If Qt ever changes this default, the filter stops being load-bearing and
        whoever reads this should know that before deleting it.
        """
        self.assertFalse(QMenu().toolTipsVisible())

    def test_every_menu_in_the_window_shows_them_once_it_opens(self):
        w = window()
        open_every_menu(w)
        blind = [m.title() or m.objectName() or 'context menu'
                 for m in w.findChildren(QMenu) if not m.toolTipsVisible()]
        self.assertEqual(blind, [], f'these menus will not draw a hint: {blind}')

    def test_a_menu_built_after_the_window_was_hinted_is_covered_too(self):
        """The right-click menus do not exist when apply_control_hints() runs.

        The canvas handlers make a fresh QMenu per right-click, so the
        construction site is what has to reach them -- `hint_menu()`, which also
        re-hints on the way open, because the actions are added after it runs.
        """
        w = window()
        m = W.hint_menu(QMenu(w))
        a = m.addAction('&Zoom In')
        self.assertTrue(m.toolTipsVisible())
        # Added after the hint_menu() call, so all it has is Qt's label echo.
        self.assertTrue(W.hint_echo(a.toolTip(), a.text()))
        m.show()
        settle()
        m.hide()
        self.assertEqual(a.toolTip(), W.CONTROL_HINTS['zoom in'])
        m.setParent(None)        # one window serves the whole file; leave it clean

    def test_a_menu_that_skipped_hint_menu_stays_blind(self):
        """`hint_menu()` is not decoration: skip it and the menu draws nothing.

        This is the negative control for the source rule *and* the test that
        fails if anyone puts the application-wide filter back. The first cut of
        the kit filtered the QApplication -- one line, and it reached a menu
        nobody had wrapped, so this test would pass on a bare QMenu and the
        source rule would be pointless. It also crashed the app: an app-wide
        filter makes PySide build a Python wrapper for every C++ QObject in the
        process that receives an event, and recording one sets a dynamic
        property, which sends a QDynamicPropertyChangeEvent, which is delivered
        to the filter, which needs a wrapper. WEBcreator's device preview loads a
        site through QWebEngineView and creates those objects by the hundred:
        tools/build-webmanual.py segfaulted there 6 runs out of 6, an unbounded
        C-stack recursion through PySide::getWrapperForQObject. Whoever is
        tempted to trade this test for that one line should read that twice.
        """
        m = QMenu()                        # no parent: the window is shared
        a = m.addAction('&Zoom In')
        m.show()
        settle()
        m.hide()
        self.assertFalse(m.toolTipsVisible())
        self.assertTrue(W.hint_echo(a.toolTip(), a.text()))

    def test_every_menu_this_app_builds_goes_through_hint_menu(self):
        """The source half of the guardrail, for the half the window cannot show.

        A right-click menu is built inside the handler and destroyed when it
        closes: no walk of the window finds it, so nothing measured off the live
        tree can tell whether it was hinted. Reading the source can.
        """
        import ast
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               'webcreator.py'), encoding='utf-8') as fh:
            src = fh.read()
        # The stamped kits are machine-written and drift-checked by their own
        # tools; the desktop theme kit builds the one menu that was never blind.
        kept, skipping = [], False
        for line in src.splitlines():
            if line.startswith('# --- end ') and line.rstrip('- ').endswith('kit'):
                skipping = False
                kept.append('')
                continue
            if line.startswith('# --- ') and 'generated by tools/' in line:
                skipping = True
            kept.append('' if skipping else line)
        tree = ast.parse('\n'.join(kept))
        names = {a.asname or 'QMenu' for n in ast.walk(tree)
                 if isinstance(n, ast.ImportFrom)
                 for a in n.names if a.name == 'QMenu'}
        self.assertTrue(names, 'no QMenu import found -- this test stopped measuring')
        wrapped = set()
        for n in ast.walk(tree):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id == 'hint_menu'):
                wrapped.update(id(a) for a in n.args)
        bare = sorted({n.lineno for n in ast.walk(tree)
                       if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                       and n.func.id in names and id(n) not in wrapped})
        self.assertEqual(bare, [], f'webcreator.py builds a menu without '
                                   f'hint_menu() at line(s) {bare} -- it will '
                                   f'draw no hint on any of its actions')
        self.assertGreaterEqual(len(wrapped), 10,
                                'the wrappers vanished rather than the menus')


class HoverRenders(unittest.TestCase):
    """Deliverable 4: the hint is only real if the screen shows it.

    Everything above reads a property. These two drive the event Qt turns into a
    tooltip and read the text back off QToolTip, which is what the pointer gets.
    """

    def _hover(self, widget, pos=None):
        pos = pos if pos is not None else widget.rect().center()
        QToolTip.hideText()
        APP.sendEvent(widget, QHelpEvent(QEvent.ToolTip, pos,
                                         widget.mapToGlobal(pos)))
        settle()
        return QToolTip.text()

    def test_hovering_a_toolbar_button_shows_its_sentence(self):
        w = window()
        btns = [b for b in w.findChildren(QToolButton)
                if b.isVisible() and b.toolTip()]
        self.assertGreater(len(btns), 20, 'no visible toolbar buttons to hover')
        for b in btns[:12]:
            with self.subTest(tip=b.toolTip()[:40]):
                self.assertEqual(self._hover(b), b.toolTip())
        QToolTip.hideText()

    def test_hovering_a_menu_action_shows_its_sentence_and_not_its_label(self):
        w = window()
        edit = next(m for m in w.findChildren(QMenu)
                    if m.title().replace('&', '') == 'Edit')
        edit.popup(w.mapToGlobal(w.rect().topLeft()))
        settle()
        try:
            self.assertTrue(edit.toolTipsVisible())
            checked = 0
            for a in edit.actions():
                if a.isSeparator() or not a.text().strip():
                    continue
                centre = edit.actionGeometry(a).center()
                edit.setActiveAction(a)
                shown = self._hover(edit, centre)
                with self.subTest(action=a.text()):
                    self.assertEqual(shown, a.toolTip())
                    self.assertFalse(W.hint_echo(shown, a.text()),
                                     f'{a.text()!r} still hovers to its own label')
                checked += 1
            self.assertGreaterEqual(checked, 8)
        finally:
            edit.hide()
            QToolTip.hideText()


if __name__ == '__main__':
    unittest.main()
