"""How to, the banner, the theme toggle and the Media bin (JAN-1007).

    QT_QPA_PLATFORM=offscreen python3 apps/movie/test_howto.py

PAGEdesigner's JAN-1003 and JAN-998, brought to MOVIEeditor after
GRAPHICartist's JAN-1006. tools/check-howto.py asks the coverage questions in
CI; this is the quick local copy, plus what the panel promises: How to is the
tab on top at start-up even over a saved layout, it follows a click, it stays
put where nothing matches, and it never takes focus. Then fixes (b) and (d): a
window switched between light and dark is the window opened in that mode, and
every Media bin thumbnail is whole at every width the bin can be dragged to.

Runs in a throwaway HOME, so it neither reads nor writes the real settings or
theme file.
"""
import os
import sys
import tempfile
import unittest

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
_SANDBOX = tempfile.mkdtemp(prefix='movie-howto-')
os.environ['HOME'] = _SANDBOX
os.environ['XDG_CONFIG_HOME'] = os.path.join(_SANDBOX, '.config')
os.environ['XDG_DATA_HOME'] = os.path.join(_SANDBOX, '.local', 'share')
os.environ.pop('JUSTA_THEME', None)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QPoint, Qt, QTimer               # noqa: E402
from PySide6.QtGui import QPalette                          # noqa: E402
from PySide6.QtTest import QTest                            # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QApplication, QLabel,   # noqa: E402
                               QPushButton, QTabBar, QToolButton, QWidget)

APP = QApplication.instance() or QApplication(['test_howto'])
import shiboken6                                            # noqa: E402
import movie                                                # noqa: E402

FOLLOWER = movie.theme_follow_desktop(APP)


def pump(n=20):
    for _ in range(n):
        APP.processEvents()


def window():
    w = movie.Main()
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
        b = QPushButton('Brand new', self.w.timeline_bar)
        try:
            self.assertTrue(any('Brand new' in s for s in self.w.howto_unmapped()))
        finally:
            shiboken6.delete(b)             # now: deleteLater waits for a loop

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
        self.w.media_dock.raise_(); pump()
        self.w.save_layout()
        other = window()
        try:
            self.assertEqual(left_tab_on_top(other), 'How to')
        finally:
            other.close(); other.deleteLater(); pump()
            self.w.d_howto.raise_(); pump()

    def test_no_name_over_the_banner(self):
        for d in (self.w.media_dock, self.w.d_howto):
            strip = d.titleBarWidget()
            names = [l.text() for l in strip.findChildren(QLabel) if l.isVisible() and l.text()]
            self.assertEqual(names, [], f'{d.windowTitle()} shows a name over its banner')
            self.assertIsNotNone(getattr(d, '_banner', None))
        self.assertEqual(len(self.w.media_dock.widget().findChildren(movie.DockBanner)), 1,
                         'the Media bin carries the banner once')

    def test_follows_a_tool_and_keeps_its_place_elsewhere(self):
        self.w.howto_follow_btn.setChecked(True)
        self.w.timeline.setFocus(); pump()
        focus = APP.focusWidget()
        # The zoom buttons, because they open nothing: Split with no clip
        # selected opens a modal box, and nothing offscreen closes it.
        QTest.mouseClick(self.w.howto_tools['zoom-out'], Qt.LeftButton); pump()
        self.assertEqual(self.current(), 'zoom')
        self.assertIs(APP.focusWidget(), focus, 'following took the keyboard')
        QTest.mouseClick(self.w.howto_steps.viewport(), Qt.LeftButton, pos=QPoint(4, 4)); pump()
        self.assertEqual(self.current(), 'zoom', 'a click in How to moved How to')
        # The status bar is not a subject: the job on show stays.
        QTest.mouseClick(self.w.statusBar(), Qt.LeftButton, pos=QPoint(4, 4)); pump()
        self.assertEqual(self.current(), 'zoom')
        self.assertEqual(left_tab_on_top(self.w), 'How to')

    def test_follows_a_toolbar_action(self):
        self.w.howto_follow_btn.setChecked(True)
        # Export opens a modal box ('Add some clips to the timeline first'); it is
        # closed from a timer, since nothing offscreen will close it otherwise.
        QTimer.singleShot(300, lambda: APP.activeModalWidget() and APP.activeModalWidget().close())
        self.w.howto_tools['export'].trigger()
        pump()
        self.assertEqual(self.current(), 'finish')

    def test_follows_a_panel_and_a_menu_command(self):
        self.w.howto_follow_btn.setChecked(True)
        self.w.fx_dock.raise_(); pump()
        QTest.mouseClick(self.w.fx_effect.parentWidget(), Qt.LeftButton, pos=QPoint(2, 2)); pump()
        self.assertEqual(self.current(), 'effects')
        QTest.mouseClick(self.w.timeline, Qt.LeftButton, pos=QPoint(400, 200)); pump()
        self.assertEqual(self.current(), 'arrange')
        chain = self.w._howto_menu_chain('Timeline/Markers & chapters…')
        self.assertIsNotNone(chain)
        chain[0][0].triggered.emit(chain[-1][1]); pump()
        self.assertEqual(self.current(), 'markers')
        self.w.prop_dock.raise_(); pump()

    def test_follow_off_holds_the_job(self):
        self.w.howto_follow_btn.setChecked(True)
        QTest.mouseClick(self.w.howto_tools['zoom-in'], Qt.LeftButton); pump()
        self.w.howto_follow_btn.setChecked(False)
        QTest.mouseClick(self.w.timeline, Qt.LeftButton, pos=QPoint(400, 200)); pump()
        self.assertEqual(self.current(), 'zoom')
        self.w.howto_follow_btn.setChecked(True)

    def test_help_tutorials_opens_it(self):
        self.w.media_dock.raise_(); pump()
        self.w.show_howto(); pump()
        self.assertEqual(left_tab_on_top(self.w), 'How to')

    def test_pins_on_the_view_menu_say_what_they_are(self):
        self.assertEqual(self.w.act_pin_left.text().replace('&', ''), 'Pin Media bin open')
        self.assertEqual(self.w.act_pin_right.text().replace('&', ''), 'Pin right panels open')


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
    switch behind on main (the menu hides before its action fires)."""

    def switch(self, w, mode):
        corner = w.menuBar().cornerWidget(Qt.TopRightCorner)
        btn = corner if isinstance(corner, QToolButton) else corner.findChildren(QToolButton)[0]
        act = next(a for a in btn.menu().actions() if a.isCheckable()
                   and a.text().replace('&', '') == movie.THEME_LABELS[mode])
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
                                       f'window opened in {b}, e.g. {diff[:3]}')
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


class MediaBin(unittest.TestCase):
    """Fix (d): every thumbnail whole, and no sideways scroll bar, at every width
    from the bin's narrowest to wide."""

    def test_thumbnails_whole_at_every_width(self):
        w = window()
        try:
            w.media_dock.raise_(); pump()
            self.assertGreater(w.media.count(), 5, 'the sample media did not load')
            for width in (60, 150, 208, 230, 300, 420, 600):
                w.resizeDocks([w.media_dock], [width], Qt.Horizontal); pump(30)
                vp = w.media.viewport().rect()
                # Sideways only: the list scrolls up and down, so a row below
                # the fold is not cut, it is further down.
                rects = [(w.media.item(i).text(), w.media.visualItemRect(w.media.item(i)))
                         for i in range(w.media.count())]
                cut = [t for t, r in rects if r.left() < vp.left() or r.right() > vp.right()]
                self.assertEqual(cut, [], f'at {w.media_dock.width()}px')
                self.assertFalse(w.media.horizontalScrollBar().isVisible(),
                                 f'a sideways scroll bar at {w.media_dock.width()}px')
        finally:
            w.close(); w.deleteLater(); pump()


if __name__ == '__main__':
    unittest.main()
