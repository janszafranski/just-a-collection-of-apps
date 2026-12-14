"""Tests for the hint row and the status bar's readouts.

    cd ~/.local/share/webcreator && python3 -m unittest -v test_chrome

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

from PySide6.QtCore import Qt                                         # noqa: E402
from PySide6.QtWidgets import QApplication, QDockWidget               # noqa: E402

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
        # The dock too, or it takes the label's last pixel -- the border-top is
        # the first thing to go and the row then reads a pixel short.
        self.assertEqual(w.hint_dock.height(), W.REGION_HINT_H)

    def test_it_sits_under_the_status_bar_and_cannot_be_dragged_off(self):
        w = window()
        self.assertEqual(w.dockWidgetArea(w.hint_dock), Qt.BottomDockWidgetArea)
        self.assertEqual(w.hint_dock.features(), QDockWidget.NoDockWidgetFeatures)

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
