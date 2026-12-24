"""How to, the banner, the theme toggle and the Samples panel (JAN-1008).

    QT_QPA_PLATFORM=offscreen python3 apps/paint/test_howto.py

PAGEdesigner's JAN-1003 and JAN-998, brought to PAINTcanvas after GRAPHICartist's
JAN-1006 and MOVIEeditor's JAN-1007. tools/check-howto.py asks the coverage
questions in CI; this is the quick local copy, plus what the panel promises: How
to is the tab on top at start-up even over a saved layout, it follows a click on a
tool, a panel, a tab, a menu or the canvas, it stays put where nothing matches,
and it never takes focus. Then fixes (b) and (d): a window switched between light
and dark is the window opened in that mode, and every Samples thumbnail is whole
at every width the panel can be dragged to.

Runs in a throwaway HOME, so it neither reads nor writes the real settings or
theme file.
"""
import os
import sys
import tempfile
import unittest

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
_SANDBOX = tempfile.mkdtemp(prefix='paint-howto-')
os.environ['HOME'] = _SANDBOX
os.environ['XDG_CONFIG_HOME'] = os.path.join(_SANDBOX, '.config')
os.environ['XDG_DATA_HOME'] = os.path.join(_SANDBOX, '.local', 'share')
os.environ.pop('JUSTA_THEME', None)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QPoint, Qt                       # noqa: E402
from PySide6.QtGui import QPalette                          # noqa: E402
from PySide6.QtTest import QTest                            # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QApplication, QLabel,   # noqa: E402
                               QPushButton, QScrollArea, QTabBar, QToolButton, QWidget)

APP = QApplication.instance() or QApplication(['test_howto'])
import shiboken6                                            # noqa: E402
import paint                                                # noqa: E402

FOLLOWER = paint.theme_follow_desktop(APP)


def pump(n=20):
    for _ in range(n):
        APP.processEvents()


def window():
    w = paint.Main()
    w.resize(1320, 820)
    w.show()
    pump(60)
    return w


def left_tab_on_top(w):
    live = [tb for tb in w.findChildren(QTabBar) if tb.isVisible()
            and 'How to' in [tb.tabText(i) for i in range(tb.count())]]
    assert len(live) == 1, 'one left tab bar on show, not a stale copy too'
    return live[0].tabText(live[0].currentIndex())


class HowTo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = window()

    def current(self):
        return self.w.howto_list.currentItem().data(Qt.UserRole)

    def test_every_tool_panel_and_menu_has_a_job(self):
        self.assertEqual(self.w.howto_unmapped(), [])

    def test_a_new_button_without_a_job_fails(self):
        b = QPushButton('Brand new', self.w.top_bar)
        try:
            self.assertTrue(any('Brand new' in s for s in self.w.howto_unmapped()))
        finally:
            shiboken6.delete(b)             # now: deleteLater waits for a loop

    def test_a_new_rail_tool_without_a_job_fails(self):
        tid = self.w.TOOLS[0][0]
        saved = paint.HOWTO_FOR_TOOL.pop(tid)
        try:
            self.assertTrue(any(repr(tid) in s for s in self.w.howto_unmapped()))
        finally:
            paint.HOWTO_FOR_TOOL[tid] = saved

    def test_a_new_panel_without_a_job_fails(self):
        saved = paint.HOWTO_FOR_PANEL.pop('Navigator')
        try:
            self.assertTrue(any("'Navigator'" in s for s in self.w.howto_unmapped()))
        finally:
            paint.HOWTO_FOR_PANEL['Navigator'] = saved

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
        self.assertEqual(left_tab_on_top(self.w), 'How to')

    def test_how_to_wins_over_a_saved_layout(self):
        self.w.d_samples.raise_(); pump()
        self.w.save_layout()
        other = window()
        try:
            self.assertEqual(left_tab_on_top(other), 'How to')
        finally:
            other.close(); other.deleteLater(); pump()
            self.w.d_howto.raise_(); pump()

    def test_how_to_is_there_after_a_layout_saved_before_it_existed(self):
        """An install upgraded from a version without How to: its saved layout and
        its saved list of palettes know nothing of it."""
        old = window()
        try:
            old.removeDockWidget(old.d_howto); pump()
            old.save_layout()
            self.assertNotIn('How to', old.visible_panels())
        finally:
            old.close(); old.deleteLater(); pump()
        w = window()
        try:
            self.assertTrue(w.d_howto.isVisible())
            self.assertEqual(w.dockWidgetArea(w.d_howto), Qt.LeftDockWidgetArea)
            self.assertIn(w.d_howto, w.tabifiedDockWidgets(w.d_samples))
            self.assertEqual(left_tab_on_top(w), 'How to')
        finally:
            w.close(); w.deleteLater(); pump()
            self.w.save_layout()

    def test_no_name_over_the_banner(self):
        for d in (self.w.d_samples, self.w.d_howto):
            strip = d.titleBarWidget()
            names = [l.text() for l in strip.findChildren(QLabel) if l.isVisible() and l.text()]
            self.assertEqual(names, [], f'{d.windowTitle()} shows a name over its banner')
            self.assertIsNotNone(getattr(d, '_banner', None))
        self.assertEqual(len(self.w.d_samples.widget().findChildren(paint.DockBanner)), 1,
                         'the Samples panel carries the banner once')

    def test_the_banners_fold_together(self):
        a, b = self.w.d_samples._banner, self.w.d_howto._banner
        try:
            a.set_collapsed(True); pump()
            self.assertTrue(b.is_collapsed())
            self.assertEqual(b.heightForWidth(200), b.collapsed_height())
        finally:
            a.set_collapsed(False); pump()
        self.assertFalse(b.is_collapsed())

    def test_follows_a_tool_and_keeps_its_place_elsewhere(self):
        self.w.howto_follow_btn.setChecked(True)
        self.w.canvas.setFocus(); pump()
        focus = APP.focusWidget()
        # click(), not a mouse press: the zoom buttons are push buttons, which
        # take the focus themselves when pressed. What is asked here is whether
        # *following* does.
        self.w.howto_tools['zoom-out'].click(); pump()
        self.assertEqual(self.current(), 'zoom')
        self.assertIs(APP.focusWidget(), focus, 'following took the keyboard')
        QTest.mouseClick(self.w.howto_steps.viewport(), Qt.LeftButton, pos=QPoint(4, 4)); pump()
        self.assertEqual(self.current(), 'zoom', 'a click in How to moved How to')
        # The status bar is not a subject: the job on show stays.
        QTest.mouseClick(self.w.statusBar(), Qt.LeftButton, pos=QPoint(4, 4)); pump()
        self.assertEqual(self.current(), 'zoom')
        self.assertEqual(left_tab_on_top(self.w), 'How to')

    def test_follows_a_rail_tool_and_the_canvas_follows_the_tool_in_hand(self):
        self.w.howto_follow_btn.setChecked(True)
        btn = self.w._howto_tool_widget('heal')
        QTest.mouseClick(btn, Qt.LeftButton); pump()
        self.assertEqual(self.w.canvas.tool, 'heal')
        self.assertEqual(self.current(), 'retouch')
        # The app picks a tool by itself (set_tool is not a click): How to waits
        # for the click on the canvas, and then shows the tool in hand.
        self.w.set_tool('mrect'); pump()
        self.assertEqual(self.current(), 'retouch')
        c = self.w.canvas
        QTest.mouseClick(c, Qt.LeftButton, pos=QPoint(c.width() // 2, c.height() // 2)); pump()
        self.assertEqual(self.current(), 'select')
        self.w.set_tool('brush'); pump()

    def test_follows_a_panel_a_tab_and_a_menu_command(self):
        self.w.howto_follow_btn.setChecked(True)
        self.w.d_info.raise_(); pump()
        QTest.mouseClick(self.w.d_info.widget(), Qt.LeftButton, pos=QPoint(2, 2)); pump()
        self.assertEqual(self.current(), 'info')
        bar = next(tb for tb in self.w.findChildren(QTabBar) if tb.isVisible() and any(
            (tb.tabText(i) or tb.tabToolTip(i)) == 'History' for i in range(tb.count())))
        i = next(i for i in range(bar.count())
                 if (bar.tabText(i) or bar.tabToolTip(i)) == 'History')
        QTest.mouseClick(bar, Qt.LeftButton, pos=bar.tabRect(i).center()); pump()
        self.assertEqual(self.current(), 'undo')
        chain = self.w._howto_menu_chain('Layer/Add Layer Mask')
        self.assertIsNotNone(chain)
        chain[0][0].triggered.emit(chain[-1][1]); pump()
        self.assertEqual(self.current(), 'layers')
        # A command no picture shows goes to its menu's job.
        chain = self.w._howto_menu_chain('Filter/Emboss')
        chain[0][0].triggered.emit(chain[-1][1]); pump()
        self.assertEqual(self.current(), 'effects')
        self.w.d_layers.raise_(); pump()

    def test_follow_off_holds_the_job(self):
        self.w.howto_follow_btn.setChecked(True)
        QTest.mouseClick(self.w.howto_tools['zoom-in'], Qt.LeftButton); pump()
        self.w.howto_follow_btn.setChecked(False)
        QTest.mouseClick(self.w.d_info.widget(), Qt.LeftButton, pos=QPoint(2, 2)); pump()
        self.assertEqual(self.current(), 'zoom')
        self.w.howto_follow_btn.setChecked(True)

    def test_help_tutorials_opens_it(self):
        self.w.d_samples.raise_(); pump()
        self.w.show_howto(); pump()
        self.assertEqual(left_tab_on_top(self.w), 'How to')

    def test_reset_workspace_keeps_how_to_on_the_left(self):
        self.w.reset_workspace(); pump()
        self.assertEqual(self.w.dockWidgetArea(self.w.d_howto), Qt.LeftDockWidgetArea)
        self.assertEqual(left_tab_on_top(self.w), 'How to')

    def test_the_pin_on_the_view_menu_says_what_it_is(self):
        self.assertEqual(self.w.act_pin_right.text().replace('&', ''), 'Pin right panels open')
        pin = self.w.howto_tools['pin-right']
        self.assertEqual(pin.text(), '📌')
        before = self.w.act_pin_right.isChecked()
        pin.trigger(); pump()
        try:
            self.assertNotEqual(self.w.act_pin_right.isChecked(), before)
            self.assertEqual(pin.isChecked(), self.w.act_pin_right.isChecked())
        finally:
            pin.trigger(); pump()
        self.assertEqual(self.w.act_pin_right.isChecked(), before)


def snapshot(w):
    """Every widget in `w`, keyed by its place in the tree: where it is, what it
    says and the colours it is wearing."""
    out = {}

    def walk(x, path):
        kids = [c for c in x.children() if isinstance(c, QWidget)]
        for i, c in enumerate(kids):
            p = f'{path}/{type(c).__name__}[{c.objectName()}]{i}'
            pal = c.palette()
            rec = dict(vis=c.isVisible(), geo=c.geometry().getRect() if c.isVisible() else None,
                       pal=tuple(pal.color(r).name() for r in (
                           QPalette.Window, QPalette.WindowText, QPalette.Base,
                           QPalette.Text, QPalette.Button, QPalette.ButtonText)))
            if isinstance(c, (QAbstractButton, QLabel)):
                rec['text'] = c.text()
            if isinstance(c, QTabBar):
                rec['tabs'] = [(c.tabText(j), c.tabRect(j).getRect()) for j in range(c.count())]
            out[p] = rec
            walk(c, p)

    walk(w, '')
    return out


class ThemeToggle(unittest.TestCase):
    """Fix (b): tabs, labels and the toggle's own glyph are where a window
    opened in the new mode has them. Switched through the corner button's own
    menu, which is the way Jan switches, and the way that left the glyph one
    switch behind before JAN-1006 (the menu hides before its action fires)."""

    def switch(self, w, mode):
        corner = w.menuBar().cornerWidget(Qt.TopRightCorner)
        btn = corner if isinstance(corner, QToolButton) else corner.findChildren(QToolButton)[0]
        act = next(a for a in btn.menu().actions() if a.isCheckable()
                   and a.text().replace('&', '') == paint.THEME_LABELS[mode])
        btn.menu().aboutToShow.emit(); btn.menu().aboutToHide.emit()
        act.trigger()
        pump(60)

    def check(self, a, b):
        FOLLOWER.set_mode(a); pump(40)
        w1 = window()
        before = snapshot(w1)
        self.switch(w1, b)
        after = snapshot(w1)
        self.assertGreater(sum(before[k] != after.get(k) for k in before), 0,
                           'the switch changed nothing, so it compares nothing')
        w2 = window()
        fresh = snapshot(w2)
        try:
            self.assertEqual(sorted(after), sorted(fresh))
            diff = [k for k in after if after[k] != fresh[k]]
            self.assertEqual(diff, [], f'{a} -> {b}: {len(diff)} widget(s) differ from a '
                                       f'window opened in {b}, e.g. '
                                       f'{[(k, after[k], fresh[k]) for k in diff[:2]]}')
        finally:
            for w in (w1, w2):
                w.close(); w.deleteLater()
            pump()

    def test_light_to_dark(self):
        self.check('light', 'dark')

    def test_dark_to_light(self):
        self.check('dark', 'light')

    def test_dark_to_follow_desktop(self):
        self.check('dark', 'auto')

    def test_follow_desktop_to_dark(self):
        self.check('auto', 'dark')


class Samples(unittest.TestCase):
    """Fix (d): every sticker whole, and no sideways scroll bar, at every width
    from the panel's narrowest to wide."""

    def test_thumbnails_whole_at_every_width(self):
        w = window()
        try:
            w.d_samples.raise_(); pump()
            area = w.d_samples.widget().findChildren(QScrollArea)[0]
            thumbs = [b for b in area.widget().findChildren(QToolButton)]
            self.assertGreater(len(thumbs), 10, 'the stickers did not load')
            for width in (60, 100, 150, 187, 240, 300, 420, 600):
                w.resizeDocks([w.d_samples], [width], Qt.Horizontal); pump(30)
                vp = area.viewport()
                cut = [b.toolTip() for b in thumbs
                       if b.mapTo(vp, QPoint(0, 0)).x() < 0
                       or b.mapTo(vp, QPoint(b.width(), 0)).x() > vp.width()]
                self.assertEqual(cut, [], f'at {w.d_samples.width()}px')
                self.assertFalse(area.horizontalScrollBar().isVisible(),
                                 f'a sideways scroll bar at {w.d_samples.width()}px')
        finally:
            w.close(); w.deleteLater(); pump()


if __name__ == '__main__':
    unittest.main()
