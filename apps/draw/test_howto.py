"""How to: every tool, panel and menu has a job, and every picture is current.

    QT_QPA_PLATFORM=offscreen python3 apps/draw/test_howto.py

JAN-1006, bringing PAGEdesigner's JAN-1003 e and JAN-998 across. The same two
questions are asked in CI by tools/check-howto.py; this is the quick local copy,
plus the behaviour the panel promises: How to is the tab on top at start-up, it
follows a click, it stays put where nothing matches, and it never takes focus.
"""
import os
import sys
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QPoint, Qt          # noqa: E402
from PySide6.QtTest import QTest                # noqa: E402
from PySide6.QtWidgets import QApplication, QTabBar   # noqa: E402

APP = QApplication.instance() or QApplication(['test_howto'])
import draw                                     # noqa: E402


def pump(n=20):
    for _ in range(n):
        APP.processEvents()


class HowTo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = draw.Main()
        cls.w.resize(1400, 900)
        cls.w.show()
        pump(60)

    def current(self):
        return self.w.howto_list.currentItem().data(Qt.UserRole)

    def test_every_tool_panel_and_menu_has_a_job(self):
        self.assertEqual(self.w.howto_unmapped(), [])

    def test_every_job_title_is_whole_at_every_width(self):
        """No title runs past the list's right-hand edge, where it is drawn with
        an ellipsis (JAN-1008: the list's 2px spacing did that to a title that
        only just fitted on one line)."""
        L = self.w.howto_list
        try:
            for width in range(120, 421, 10):
                self.w.resizeDocks([self.w.d_howto], [width], Qt.Horizontal); pump(20)
                cut = [L.item(i).text() for i in range(L.count())
                       if L.visualItemRect(L.item(i)).right() >= L.viewport().width()]
                self.assertEqual(cut, [], f'at {self.w.d_howto.width()}px')
        finally:
            self.w.resizeDocks([self.w.d_howto], [240], Qt.Horizontal); pump()

    def test_every_picture_matches_the_window(self):
        self.assertEqual(self.w.howto_stale(), [])

    def test_how_to_is_the_tab_on_top_at_start(self):
        live = [tb for tb in self.w.findChildren(QTabBar) if tb.isVisible()
                and 'How to' in [tb.tabText(i) for i in range(tb.count())]]
        self.assertEqual(len(live), 1, 'one left tab bar on show, not a stale copy too')
        self.assertEqual(live[0].tabText(live[0].currentIndex()), 'How to')

    def test_follows_a_tool_and_keeps_its_place_elsewhere(self):
        self.w.howto_follow_btn.setChecked(True)
        self.w.canvas.setFocus(); pump()
        self.w.tool_acts['knife'].trigger(); pump()
        self.assertEqual(self.current(), 'warp-cut')
        self.assertIs(APP.focusWidget(), self.w.canvas, 'following took the keyboard')
        QTest.mouseClick(self.w.howto_steps.viewport(), Qt.LeftButton, pos=QPoint(4, 4)); pump()
        self.assertEqual(self.current(), 'warp-cut', 'a click in How to moved How to')

    def test_follows_a_panel_and_a_menu_command(self):
        self.w.howto_follow_btn.setChecked(True)
        self.w.d_layers.raise_(); pump()
        QTest.mouseClick(self.w.layer_list.viewport(), Qt.LeftButton, pos=QPoint(4, 4)); pump()
        self.assertEqual(self.current(), 'layers')
        chain = self.w._howto_menu_chain('Arrange/Combine/Union (Add)')
        chain[0][0].triggered.emit(chain[-1][1]); pump()
        self.assertEqual(self.current(), 'combine-shapes')

    def test_follow_off_holds_the_job(self):
        self.w.howto_follow_btn.setChecked(True)
        self.w.tool_acts['text'].trigger(); pump()
        self.w.howto_follow_btn.setChecked(False)
        self.w.tool_acts['knife'].trigger(); pump()
        self.assertEqual(self.current(), 'add-words')
        self.w.howto_follow_btn.setChecked(True)


if __name__ == '__main__':
    unittest.main()
