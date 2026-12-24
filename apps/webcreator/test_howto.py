"""How to, the banner, the theme toggle and the Assets thumbnails (JAN-1009).

    QT_QPA_PLATFORM=offscreen python3 apps/webcreator/test_howto.py

PAGEdesigner's JAN-1003 and JAN-998, brought to WEBcreator after
GRAPHICartist's JAN-1006 and MOVIEeditor's JAN-1007. tools/check-howto.py asks
the coverage questions in CI; this is the quick local copy, plus what the tab
promises: How to is the tab on top at start-up even over a saved layout, it
follows a click, it stays put where nothing matches, and it never takes focus.
Then fixes (b) and (d): a window switched between light and dark is the window
opened in that mode, and every Assets thumbnail and Clip Art heading is whole
at every width the panel can be dragged to.

Runs in a throwaway HOME, so it neither reads nor writes the real settings or
theme file.
"""
import os
import sys
import tempfile
import unittest

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
_SANDBOX = tempfile.mkdtemp(prefix='webcreator-howto-')
os.environ['HOME'] = _SANDBOX
os.environ['XDG_CONFIG_HOME'] = os.path.join(_SANDBOX, '.config')
os.environ['XDG_DATA_HOME'] = os.path.join(_SANDBOX, '.local', 'share')
os.environ.pop('JUSTA_THEME', None)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QPoint, QRect, Qt                # noqa: E402
from PySide6.QtGui import QFontMetrics, QPalette            # noqa: E402
from PySide6.QtTest import QTest                            # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QApplication, QLabel,   # noqa: E402
                               QTabBar, QToolBar, QToolButton, QWidget)

APP = QApplication.instance() or QApplication(['test_howto'])
import shiboken6                                            # noqa: E402
import webcreator as W                                      # noqa: E402

# The startup chooser is modal and nothing offscreen closes it; the update
# check goes to the network. Neither is what this file is about.
W.MainWindow.after_show = lambda self: None
FOLLOWER = W.theme_follow_desktop(APP)


def pump(n=20):
    for _ in range(n):
        APP.processEvents()


def window():
    w = W.MainWindow()
    w.resize(1456, 900)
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

    def setUp(self):
        self.w.howto_follow_btn.setChecked(True)

    def current(self):
        return (self.w.howto_current() or {}).get('id')

    def click_tool(self, key):
        QTest.mouseClick(self.w.howto_tools()[key], Qt.LeftButton); pump()

    def test_every_tool_panel_and_menu_has_a_job(self):
        self.assertEqual(self.w.howto_unmapped(), [])

    def test_a_new_tool_without_a_job_fails(self):
        bar = self.w.findChild(QToolBar, 'standard')
        act = bar.addAction('Brand new')
        try:
            self.assertTrue(any('Brand new' in s for s in self.w.howto_unmapped()))
        finally:
            bar.removeAction(act); shiboken6.delete(act)

    def test_every_picture_matches_the_window(self):
        self.assertEqual(self.w.howto_stale(), [])

    def test_a_picture_of_something_gone_is_stale(self):
        W.HOWTO_SHOTS['undo'].append((0, 'tool:No such button'))
        try:
            self.assertTrue(any('No such button' in s for s in self.w.howto_stale()))
        finally:
            W.HOWTO_SHOTS['undo'].pop()

    def test_how_to_is_the_tab_on_top_at_start(self):
        self.assertEqual(left_tab_on_top(self.w), 'How to')

    def test_how_to_wins_over_a_saved_layout(self):
        self.w.d_assets.raise_(); pump()
        self.assertEqual(left_tab_on_top(self.w), 'Assets')
        self.w.settings.setValue('state', self.w.saveState(W.LAYOUT_VERSION))
        other = window()
        try:
            self.assertEqual(left_tab_on_top(other), 'How to')
        finally:
            other.close(); other.deleteLater(); pump()
            self.w.settings.remove('state')
            self.w.d_howto.raise_(); pump()

    def test_a_layout_saved_before_the_tab_existed_still_gets_it(self):
        """A saved state from before JAN-1009 has never heard of the How to dock:
        saved here with the dock under another name, which is what such a state
        holds as far as restoreState can tell."""
        self.w.d_assets.raise_(); pump()
        self.w.d_howto.setObjectName('not-yet')
        try:
            self.w.settings.setValue('state', self.w.saveState(W.LAYOUT_VERSION))
        finally:
            self.w.d_howto.setObjectName('howto')
        other = window()
        try:
            self.assertFalse(other.d_howto.isHidden())
            self.assertIn(other.d_howto, other.tabifiedDockWidgets(other.d_assets))
            self.assertEqual(left_tab_on_top(other), 'How to')
        finally:
            other.close(); other.deleteLater(); pump()
            self.w.settings.remove('state')
            self.w.d_howto.raise_(); pump()

    def test_no_name_over_the_banner(self):
        for d in (self.w.d_assets, self.w.d_howto):
            strip = d.titleBarWidget()
            self.assertFalse(getattr(strip, '_show_title', True),
                             f'{d.windowTitle()} paints a name over its banner')
            names = [lbl.text() for lbl in strip.findChildren(QLabel)
                     if lbl.isVisible() and lbl.text()]
            self.assertEqual(names, [], f'{d.windowTitle()} shows a name over its banner')
            self.assertEqual(len(d.findChildren(W.DockBanner)), 1)

    def test_the_banner_folds_both_tabs_together(self):
        a, h = self.w.d_assets._banner, self.w.d_howto._banner
        tall = h.height()
        try:
            QTest.mouseClick(h, Qt.LeftButton); pump()
            self.assertTrue(a.is_collapsed() and h.is_collapsed())
            self.assertLess(h.height(), tall)
            self.assertTrue(self.w.settings.value(W.DockBanner.COLLAPSED_KEY, False, type=bool))
        finally:
            QTest.mouseClick(h, Qt.LeftButton); pump()
        self.assertFalse(a.is_collapsed() or h.is_collapsed())

    def test_follows_a_tool_and_keeps_its_place_elsewhere(self):
        self.w.view.setFocus(); pump()
        focus = APP.focusWidget()
        # Zoom, because it opens nothing: most rail tools only arm the page,
        # but a dialog would have nothing offscreen to close it.
        self.click_tool('Zoom')
        self.assertEqual(self.current(), 'move-about')
        self.assertIs(APP.focusWidget(), focus, 'following took the keyboard')
        QTest.mouseClick(self.w.howto_steps.viewport(), Qt.LeftButton, pos=QPoint(4, 4)); pump()
        self.assertEqual(self.current(), 'move-about', 'a click in How to moved How to')
        # The page is not a subject: the job on show stays.
        QTest.mouseClick(self.w.view.viewport(), Qt.LeftButton, pos=QPoint(40, 40)); pump()
        self.assertEqual(self.current(), 'move-about')
        self.assertEqual(left_tab_on_top(self.w), 'How to', 'following raised a tab')
        self.click_tool('Pointer')

    def test_follows_to_the_step_with_the_picture(self):
        self.click_tool('Redo')
        self.assertEqual(self.current(), 'undo')
        self.assertEqual(W.howto_place('tool', 'Redo'), ('undo', 1))

    def test_follows_a_panel_a_tab_and_a_menu_command(self):
        self.w.d_layers.raise_(); pump()
        QTest.mouseClick(self.w.d_layers.widget(), Qt.LeftButton, pos=QPoint(4, 60)); pump()
        self.assertEqual(self.current(), 'layers')
        bar = next(tb for tb in self.w.findChildren(QTabBar) if tb.isVisible()
                   and 'Swatches' in [tb.tabText(i) for i in range(tb.count())])
        i = next(i for i in range(bar.count()) if bar.tabText(i) == 'Swatches')
        QTest.mouseClick(bar, Qt.LeftButton, pos=bar.tabRect(i).center()); pump()
        self.assertEqual(self.current(), 'colours')
        chain = self.w._howto_menu_chain('SEO/Site-wide SEO…')
        self.assertIsNotNone(chain)
        chain[0][0].triggered.emit(chain[-1][1]); pump()
        self.assertEqual(self.current(), 'seo-site')
        self.w.d_site.raise_(); pump()

    def test_a_search_does_not_hide_the_job_followed_to(self):
        self.w.howto_search.setText('paypal'); pump()
        self.click_tool('Undo')
        self.assertEqual(self.current(), 'undo')
        self.assertEqual(self.w.howto_search.text(), '')

    def test_follow_off_holds_the_job(self):
        self.click_tool('Hand')
        self.w.howto_follow_btn.setChecked(False)
        self.click_tool('Redo')
        self.assertEqual(self.current(), 'move-about')

    def test_help_tutorials_opens_it(self):
        self.w.d_assets.raise_(); pump()
        self.w.a['howto'].trigger(); pump()
        self.assertEqual(left_tab_on_top(self.w), 'How to')

    def test_a_picture_is_drawn_under_its_step_and_enlarges(self):
        self.w.howto_search.setText('')
        self.w._howto_fill('undo'); pump()
        self.assertIn('undo-1', self.w.howto_steps.images)
        self.assertIn('enlarge:undo-1', self.w.howto_steps.toHtml())
        dlg = self.w.howto_enlarge('undo-1')
        self.assertIsNotNone(dlg)
        dlg.close()

    def test_pins_on_the_view_menu_say_what_they_are(self):
        self.assertEqual(self.w.act_pin_left.text().replace('&', ''), 'Pin left panel open')
        self.assertEqual(self.w.act_pin_right.text().replace('&', ''), 'Pin right panels open')

    def test_the_left_panel_narrows_as_far_as_assets_alone_did(self):
        self.w.d_assets.raise_(); pump()
        self.w.resizeDocks([self.w.d_assets], [40], Qt.Horizontal); pump(30)
        self.assertEqual(self.w.d_assets.width(), 104)
        self.w.resizeDocks([self.w.d_assets], [196], Qt.Horizontal)
        self.w.d_howto.raise_(); pump(30)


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
    menu, which is the way Jan switches. Two faults this caught on main: the
    tool rail's second and third columns sat 1px out of line with the first
    until a switch put them right, moving the Assets panel and the page 4px;
    and the master-page strip kept the colours of the theme it was built in."""

    def switch(self, w, mode):
        corner = w.menuBar().cornerWidget(Qt.TopRightCorner)
        btn = corner if isinstance(corner, QToolButton) else corner.findChildren(QToolButton)[0]
        act = next(a for a in btn.menu().actions() if a.isCheckable()
                   and a.text().replace('&', '') == W.THEME_LABELS[mode])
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


class Thumbnails(unittest.TestCase):
    """Fix (d): every Assets thumbnail and every Clip Art heading whole, and no
    sideways scroll bar, at every width from the panel's narrowest to wide."""

    def test_clip_art_whole_at_every_width(self):
        w = window()
        try:
            w.d_assets.raise_(); pump()
            w._set_asset_filter('samples'); pump()
            lst = w.asset_list
            heads = [lst.item(i) for i in range(lst.count())
                     if lst.item(i).data(Qt.UserRole + 2) == 'header']
            self.assertGreater(len(heads), 3, 'the Clip Art did not load')
            for width in (60, 104, 150, 196, 230, 300, 420, 600):
                w.resizeDocks([w.d_assets], [width], Qt.Horizontal); pump(30)
                vp = lst.viewport().rect()
                where = f'at {w.d_assets.width()}px'
                for i in range(lst.count()):
                    it = lst.item(i)
                    r = lst.visualItemRect(it)
                    name = it.text() or it.toolTip()
                    # Sideways only: the grid scrolls up and down, so a row below
                    # the fold is not cut, it is further down.
                    self.assertTrue(vp.left() <= r.left() and r.right() <= vp.right(),
                                    f'{name!r} cut {where}')
                    if it.data(Qt.UserRole + 2) == 'header':
                        need = QFontMetrics(it.font()).boundingRect(
                            QRect(0, 0, r.width() - 8, 10000),
                            Qt.TextWordWrap | Qt.TextWrapAnywhere, it.text())
                        self.assertLessEqual(need.height(), r.height(), f'{name!r} {where}')
                    else:
                        self.assertLessEqual(lst.iconSize().width(), r.width(), where)
                        self.assertLessEqual(lst.iconSize().height(), r.height(), where)
                self.assertFalse(lst.horizontalScrollBar().isVisible(),
                                 f'a sideways scroll bar {where}')
        finally:
            w.close(); w.deleteLater(); pump()


if __name__ == '__main__':
    unittest.main()
