"""Tests for the window's chrome regions: menu bar, ruler, hint row, status bar.

    cd ~/.local/share/webcreator && python3 -m unittest -v test_chrome

JAN-749 added the first two classes, each measuring one of the things Jan asked
for against PAGEdesigner: a menu bar pinned to `--region-menubar` with its items
centred in it, and a ruler that shades the page's own extent. The rest is
JAN-620's.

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
from PySide6.QtWidgets import QApplication                            # noqa: E402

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


if __name__ == '__main__':
    unittest.main()
