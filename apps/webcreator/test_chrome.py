"""Tests for the window's chrome regions: menu bar, ruler, hint row, status bar.

    cd ~/.local/share/webcreator && python3 -m unittest -v test_chrome

JAN-749 added the first two classes, each measuring one of the things Jan asked
for against PAGEdesigner: a menu bar pinned to `--region-menubar` with its items
centred in it, and a ruler that shades the page's own extent. JAN-783 added the
last three classes, which are the rest of that same 18 December list -- the
coffee icon, the PAINTcanvas triplicate and Insert's length were all fixed by
#84 and none of the three was measured, so all three could silently come back.
The rest is JAN-620's.

JAN-620. PAGEdesigner and GRAPHICartist both carry a row under the status bar
that says what the current tool does; WEBcreator had the text but nowhere to put
it, so ``hint()`` wrote into the status bar's stretch slot and the row Jan reads
on the other two apps was simply missing. These are the measurements that say it
is there and that it tracks the app rather than being set once at startup.

``unittest`` and not pytest, to match ``test_webplus_import`` beside it, which
needs nothing installed.

The one thing deliberately not asserted here is a colour. The row's fill is a
computed tone off the live palette (``flat_tone``), so it is a different hex on
Jan's scheme than on a test machine's -- ``tools/check-flat.py`` is what owns
whether that tone is the right rung, and pinning a hex here would only make this
file fail on a wallpaper change.
"""

import os
import sys
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QEvent, Qt                                 # noqa: E402
from PySide6.QtWidgets import QApplication, QToolBar                  # noqa: E402

APP = QApplication.instance() or QApplication([])

import webcreator as W                                                # noqa: E402

#: Nothing in this file is about the session-startup path, and that path cannot be
#: driven offscreen: ``after_show`` opens the startup chooser -- a modal dialog with
#: nothing there to dismiss it, so the run hangs rather than fails -- and then goes
#: to the network for an update check.
#:
#: It has to be stubbed on the **class**, and before the first ``MainWindow()``.
#: ``__init__`` arms it with ``QTimer.singleShot(0, self.after_show)``, and that
#: binds the method there and then; assigning ``w.after_show`` on the instance
#: afterwards swaps an attribute the queued call no longer consults, and the dialog
#: opens anyway. Stubbing here rather than turning ``showStartup`` and ``autoUpdate``
#: off also leaves the user's own QSettings alone.
W.MainWindow.after_show = lambda self: None

_WIN = []


def window():
    """One window for the whole file -- a MainWindow costs seconds to build.

    ``after_show`` is stubbed on the class above, which has to happen before the
    constructor runs -- see the note there.
    """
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


def bar_controls(w):
    """Every control on every one of the window's icon bars, as (bar, action).

    `QToolBar` and not `menuBar()`, which is the whole point for the two
    JAN-783 censuses below: both of the things they count are *kept* on a menu
    and were only ever asked off the bars. Walking the real bars rather than
    the ones built by name also catches the panel bars inside the Studio docks,
    which is where a fourth button would most plausibly be added next.
    """
    return [(tb, a) for tb in w.findChildren(QToolBar)
            for a in tb.actions() if not a.isSeparator()]


def says(action, word):
    """True when a control carries `word` in what the user can read of it --
    its label or its tooltip. The tooltip counts: an icon-only bar button is
    exactly the case where the label is never on screen and the tooltip is the
    only name the thing has."""
    return word in ((action.text() or '') + ' ' + (action.toolTip() or '')).lower()


def menu_named(w, title):
    """The named top-level menu. Same lookup as `test_parity.menu_named`, kept
    local because this file shares no helpers with that one."""
    for a in w.menuBar().actions():
        if a.text().replace('&', '') == title:
            return a.menu()
    raise AssertionError(f'no {title} menu: {[a.text() for a in w.menuBar().actions()]}')


class MenuBarRegion(unittest.TestCase):
    """JAN-749's first item: *"the menu bar is still not tall enough (as PAGE
    shows)"*.

    PAGEdesigner pins its bar to `--region-menubar` (48px) and calls it the one
    region that is not sized by what it holds (JAN-461); WEBcreator's was whatever
    one row of chrome text came to, measured at 25px against that 48.
    """

    def test_the_bar_is_region_menu_tall(self):
        w = window()
        self.assertEqual(w.menuBar().height(), W.REGION_MENU_H)

    def test_the_items_are_centred_in_it_and_not_left_at_the_top(self):
        """A taller bar with the items still at the top of it is the fault
        JAN-461 names, not the fix.

        `MenuBarVPad` reads the pad off a laid-out item, so this measures where
        the first item actually landed rather than restating its arithmetic.
        """
        mb = window().menuBar()
        item = mb.actionGeometry(mb.actions()[0])
        above, below = item.top(), mb.height() - item.bottom() - 1
        self.assertGreater(above, 4, 'the items are still at the top of the bar')
        self.assertLessEqual(abs(above - below), 2,
                             f'the items are not centred: {above}px above, {below}px below')


class RulerPageBand(unittest.TestCase):
    """JAN-749's second item: *"Ruler doesn't highlight (make darker) where the
    page aligns (and would be dark)."*

    PAGEdesigner's ruler has shaded its page extent since JAN-509; this one was
    one unbroken grey, so nothing on it moved with the page.

    The two tones are compared against `flat_bar_tone()` and one step off it
    rather than against hex, for the reason the file header gives: the rung is
    the decision and the byte is whatever the live scheme makes of it.
    """

    def _horizontal_strip(self):
        from PySide6.QtGui import QImage
        w = window()
        r = w.rx
        img = QImage(r.size(), QImage.Format_ARGB32)
        img.fill(0)
        r.render(img)
        # x of scene 0, which is the page's left edge
        return img, int(r.view.mapFromScene(0, 0).x())

    def test_the_page_extent_is_a_tone_step_off_the_rest_of_the_ruler(self):
        img, x0 = self._horizontal_strip()
        from PySide6.QtGui import QImage
        # y=2: above every tick (they are drawn up from the ruler's bottom edge)
        # and clear of the '0' label's own pixels.
        inside = QImage.pixelColor(img, x0 + 40, 2).name()
        outside = QImage.pixelColor(img, max(0, x0 - 20), 2).name()
        self.assertEqual(outside, W.flat_bar_tone(),
                         'the pasteboard end of the ruler left the bars\' grey')
        self.assertEqual(inside, W.flat_step(W.QColor(W.flat_bar_tone()), 1).name(),
                         'the page extent is not one step off the bar grey')
        self.assertNotEqual(inside, outside)

    def test_it_is_a_step_toward_the_ink_and_not_a_fixed_grey(self):
        """Jan said *darker*, in Light. A hard-coded dark grey would have been
        right there and invisible in Dark, so the band is `flat_step(bg, 1)` --
        toward the text colour, which is darker on a light scheme and lighter on
        a dark one. This is the case that fails if someone writes the hex in."""
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               'webcreator.py'), encoding='utf-8') as f:
            src = f.read()
        ruler = src.split('class Ruler(QWidget):', 1)[1].split('\nclass ', 1)[0]
        self.assertIn('flat_step(bg, 1)', ruler)


class HintRow(unittest.TestCase):
    """The row itself: where it sits, how tall it is, and who writes to it."""

    def test_the_row_is_its_own_region_not_a_status_bar_label(self):
        w = window()
        self.assertTrue(hasattr(w, 'hint_bar'))
        # The old stretch-slot label is gone rather than left writing to nothing.
        self.assertFalse(hasattr(w, 'hint_label'))

    def test_it_is_region_hint_tall(self):
        w = window()
        self.assertEqual(w.hint_bar.height(), W.REGION_HINT_H)
        # The row too, or it takes the label's last pixel -- the toolbar layout's
        # own contents margins are the first thing back and the row then reads
        # taller than the region it is supposed to be. See `HintBarRow`.
        self.assertEqual(w.hint_row.height(), W.REGION_HINT_H)

    def test_it_sits_under_the_status_bar_and_cannot_be_dragged_off(self):
        w = window()
        self.assertEqual(w.toolBarArea(w.hint_row), Qt.BottomToolBarArea)
        self.assertFalse(w.hint_row.isMovable())
        self.assertFalse(w.hint_row.isFloatable())

    def test_it_reaches_the_left_edge_of_the_window(self):
        """JAN-749: *"The bottom hint bar should go all the way to the left edge."*

        It was a dock, and a dock area sits inside the toolbar areas -- so the row
        began at the Tools rail's right edge, 128px in on a 1456px window. Both the
        row and the label are measured: a full-width row with a label the width of
        its own sentence is the same band of missing grey one level down.
        """
        w = window()
        self.assertEqual(w.hint_row.mapTo(w, w.hint_row.rect().topLeft()).x(), 0)
        self.assertEqual(w.hint_row.width(), w.width())
        self.assertEqual(w.hint_bar.mapTo(w, w.hint_bar.rect().topLeft()).x(), 0)
        self.assertEqual(w.hint_bar.width(), w.width())
        # And it lines up with the status bar under it, which is the thing it was
        # out of line with.
        sb = w.statusBar()
        self.assertEqual(sb.mapTo(w, sb.rect().topLeft()).x(), 0)
        self.assertEqual(w.hint_row.mapTo(w, w.hint_row.rect().bottomLeft()).y() + 1,
                         sb.mapTo(w, sb.rect().topLeft()).y())

    def test_the_margins_come_back_off_after_a_style_change(self):
        """`QToolBarLayout` re-reads them on every `StyleChange`, which is every
        `theme_follow_desktop` wake. `HintBarRow.changeEvent` is what takes them
        off again; without it the row grows the first time Jan changes scheme."""
        w = window()
        w.hint_row.layout().setContentsMargins(8, 8, 8, 8)
        APP.sendEvent(w.hint_row, QEvent(QEvent.StyleChange))
        self.assertEqual(w.hint_row.layout().contentsMargins().left(), 0)
        self.assertEqual(w.hint_row.layout().contentsMargins().top(), 0)
        settle()
        self.assertEqual(w.hint_row.height(), W.REGION_HINT_H)

    def test_hint_writes_to_it(self):
        w = window()
        w.hint('straight through hint()')
        self.assertEqual(w.hint_bar.text(), 'straight through hint()')

    def test_a_saved_layout_cannot_hide_it(self):
        """restoreState() drops a dock its state has never heard of.

        The bump is the insurance: a state saved under an older version is
        ignored wholesale, so nobody who has run WEBcreator before gets a
        window with the new row silently missing.
        """
        self.assertGreaterEqual(W.LAYOUT_VERSION, 9)


class RowFollowsTheApp(unittest.TestCase):
    """It is not set once at startup: picking a tool rewrites it."""

    def test_the_tool_changes_the_row(self):
        w = window()
        w.set_tool('pointer')
        settle()
        pointer = w.hint_bar.text()
        w.set_tool('rect')
        settle()
        self.assertNotEqual(w.hint_bar.text(), pointer)
        self.assertTrue(w.hint_bar.text())
        w.set_tool('pointer')
        settle()

    def test_selecting_an_object_describes_it(self):
        w = window()
        w.set_tool('pointer')
        o = W.mk('shape', 10, 10, 100, 60)
        o['shape'] = 'rect'
        w.layer().append(o)
        w.sel = [o['id']]
        w.refresh()
        settle()
        self.assertIn('selected', w.hint_bar.text())
        w.sel = []
        w.refresh()
        settle()


class StatusSegments(unittest.TestCase):
    """The two readouts that transfer from PAGEdesigner's eleven: tool and selection.

    Not eleven for the sake of eleven -- a site designer has no bleed, no
    imposition and no preflight, and a segment that is permanently blank is
    worse than one that was never added.
    """

    def test_the_tool_segment_tracks_set_tool(self):
        """`set_tool` reaches `update_hint`, not `update_ui`.

        This is the one that actually failed when the segments were written in
        `update_ui`: the row updated and the segment beside it still read
        Pointer, because nothing had scheduled a UI pass.
        """
        w = window()
        w.set_tool('rect')
        settle()
        self.assertEqual(w.tool_label.text(), 'Rectangle')
        w.set_tool('pointer')
        settle()
        self.assertEqual(w.tool_label.text(), 'Pointer')

    def test_the_selection_segment_counts(self):
        w = window()
        w.set_tool('pointer')
        w.sel = []
        w.refresh()
        settle()
        self.assertEqual(w.sel_label.text(), '')

        a = W.mk('shape', 10, 10, 100, 60)
        a['shape'] = 'rect'
        b = W.mk('shape', 150, 10, 100, 60)
        b['shape'] = 'rect'
        w.layer().extend([a, b])

        w.sel = [a['id']]
        w.refresh()
        settle()
        self.assertEqual(w.sel_label.text(), W.TYPE_NAMES[a['type']])

        w.sel = [a['id'], b['id']]
        w.refresh()
        settle()
        self.assertEqual(w.sel_label.text(), '2 objects')

        w.sel = []
        w.refresh()
        settle()

    def test_the_page_count_segment_still_reads(self):
        """It was already there -- this is the regression guard, not a new claim."""
        w = window()
        w.refresh()
        settle()
        self.assertTrue(w.page_label.text().startswith('Page 1 of '))


class PaintcanvasHandoff(unittest.TestCase):
    """JAN-749: *"You have 'paint canvas' option 3 times on icon bar."*

    He was counting correctly. 'PhotoLab (PAINTcanvas)' and 'Cutout
    (PAINTcanvas)' on the photo bar, and 'Edit in PAINTcanvas' on the Apps bar,
    were three buttons with three different names calling one
    `edit_in_paint()` -- so two of them offered a choice that did not exist.
    #84 dropped two; nothing then counted what was left, and three buttons got
    there one at a time in the first place.

    Bars only. The Assets panel's own **Edit in PAINTcanvas** push button is
    not in this count and is not meant to be: it acts on the asset selected in
    that panel, it is a labelled button in a panel rather than an icon on a
    bar, and it is not what Jan was looking at.
    """

    def _on_the_bars(self):
        return [(tb.objectName(), a.text()) for tb, a in bar_controls(window())
                if says(a, 'paintcanvas')]

    def test_one_button_on_the_bars_hands_a_picture_to_paintcanvas(self):
        found = self._on_the_bars()
        self.assertEqual(len(found), 1,
                         f'PAINTcanvas is on the icon bars {len(found)} time(s): {found}')

    def test_and_that_one_button_is_really_wired_to_edit_in_paint(self):
        """The census above is of the name, because the hand-off is connected
        as a lambda and PySide6 will not read a Python slot back off a QAction.
        This is the other half of the claim: the survivor is triggered with
        `edit_in_paint` stubbed on the class, so a bar button that kept the
        name and lost the wiring fails here rather than passing the count.

        Stubbed on the class and not the instance for the reason the note at
        the top of this file gives, and restored in `finally` because the
        window is shared with every other case in the file.
        """
        w = window()
        paint = [a for _, a in bar_controls(w) if says(a, 'paintcanvas')]
        self.assertEqual(len(paint), 1)
        calls = []
        orig = W.MainWindow.edit_in_paint
        W.MainWindow.edit_in_paint = lambda self, key=None: calls.append(key)
        try:
            paint[0].trigger()
        finally:
            W.MainWindow.edit_in_paint = orig
        self.assertEqual(len(calls), 1, 'the one PAINTcanvas button on the bars is wired to nothing')


class CoffeeOffTheBars(unittest.TestCase):
    """JAN-749: *"Remove 'buy me coffee' from icon bar."*

    Only the icon went, and that is the distinction this class is here to
    hold. The command drops a donate button on the *user's own* page, so it
    keeps a home on Insert ▸ Navigation & Buttons; and Help ▸ Buy Me a Coffee
    -- the one Jan ticked -- was never in question. A change that cleared the
    word out of the app altogether would be as wrong as the icon coming back,
    so both halves are asserted.
    """

    def test_no_coffee_on_any_icon_bar(self):
        on_bars = [(tb.objectName(), a.text()) for tb, a in bar_controls(window())
                   if says(a, 'coffee')]
        self.assertEqual(on_bars, [], f'coffee is back on an icon bar: {on_bars}')

    def test_but_help_still_ends_with_it(self):
        """The explicit exemption. `test_parity` asserts the Help row's content
        in full; this says only that the row the census above must not reach is
        still there, so 'no coffee anywhere' cannot pass this class."""
        rows = [a.text().replace('&', '') for a in menu_named(window(), 'Help').actions()
                if not a.isSeparator()]
        self.assertTrue(rows[-1].startswith('Buy Me a Coffee'), rows)

    def test_and_insert_still_offers_the_button_it_was_moved_into(self):
        """Where the bar icon went, rather than merely that it left."""
        ins = menu_named(window(), 'Insert')
        leaves = [s for a in ins.actions() if a.menu() is not None
                  for s in a.menu().actions() if not s.isSeparator()]
        self.assertTrue([a for a in leaves if says(a, 'coffee')],
                        'the coffee button is on no Insert group either')


class InsertMenuLength(unittest.TestCase):
    """JAN-749: *"Insert menu is too long … can you move some of the items to
    groups in a flyout option?"*

    52 rows became 16, nine of them flyouts. `test_parity` guards that every
    insertable type is still *reachable* from Insert, and does so without
    caring whether the menu is flat or grouped -- which is the right invariant
    for that file, and the reason appending twenty more types straight onto the
    top level would leave every case in it green. Shortness is the half nothing
    held (JAN-783).

    The bound is 20 and not 16 because the top level is a place rows are meant
    to be added to: it is the four page-level commands plus the groups, and a
    fifth is a judgement call, not a regression. Twenty is 'still a menu you
    can see the bottom of'. The submenu floor is what stops the bound being met
    by deleting things instead of grouping them.
    """

    def test_the_top_level_is_short_and_is_mostly_groups(self):
        rows = [a for a in menu_named(window(), 'Insert').actions() if not a.isSeparator()]
        subs = [a for a in rows if a.menu() is not None]
        self.assertLessEqual(len(rows), 20,
                             f'Insert ▸ is back to a column of {len(rows)}: '
                             f'{[a.text() for a in rows]}')
        self.assertGreaterEqual(len(subs), 8,
                                f'only {len(subs)} of Insert\'s {len(rows)} rows are groups: '
                                f'{[a.text() for a in subs]}')


if __name__ == '__main__':
    unittest.main()
