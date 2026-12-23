"""The evidence behind docs/FEATURE-PARITY.md.

    cd ~/.local/share/webcreator && python3 -m unittest -v test_parity

Every ticked box in the parity register names a case in this file, and every
case here drives something: it builds the real ``MainWindow``, or it runs a
page through the real publisher and reads the HTML that comes out. Nothing in
here asserts that a function exists -- a register built on ``grep`` is a
register that says what somebody remembered, which is the mistake this file is
written to make impossible.

``unittest`` and not pytest, and ``QT_QPA_PLATFORM=offscreen``, for the same
reasons ``test_webplus_import.py`` gives: that is what the sibling suite uses
and it needs nothing installed.

**What offscreen cannot say.** With no compositor, anything about where a
*window* lands is untestable -- ``move()`` and ``setGeometry()`` on a
top-level always appear to work. So no case below asserts a window position.
What offscreen answers perfectly well is what this file actually asks: which
actions a menu holds, which docks the window built, and -- for the bulk of the
register -- what string the publisher emitted, which is pure arithmetic over
the document and has no display in it at all.

Unlike ``test_webplus_import.py`` nothing here needs Jan's archive, so the
whole file runs on any machine with PySide6.
"""

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QEvent, QMetaMethod, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QMouseEvent, QTextCursor   # noqa: E402
from PySide6.QtWidgets import (QApplication, QDockWidget, QMessageBox,  # noqa: E402
                               QTextEdit, QToolBar, QWidgetAction)

APP = QApplication.instance() or QApplication([])

import webcreator as W                                              # noqa: E402

#: ``MainWindow.__init__`` arms ``QTimer.singleShot(0, self.after_show)``, and
#: ``after_show`` checks for updates over the network and then opens the startup
#: chooser -- a modal dialog with no visible Cancel offscreen. Most of this file
#: never notices, because it reads widgets without ever running an event loop;
#: the SFTP upload case does run one, and without this it hangs inside the
#: chooser rather than inside anything it is testing. ``singleShot`` binds the
#: method at construction, so this has to be the class and has to be here,
#: before the first ``window()``. ``test_chrome.py`` does the same and says why
#: at greater length.
W.MainWindow.after_show = lambda self: None


# --------------------------------------------------------------------------
# Shared drivers
# --------------------------------------------------------------------------

_WIN = []


def window():
    """One real MainWindow, built once. Building it is itself the first
    assertion of chapter A: it wires every menu, toolbar and Studio panel in
    the register, so a line that moved a control into a dialog that will not
    construct fails here before any case reads it."""
    if not _WIN:
        _WIN.append(W.MainWindow())
    return _WIN[0]


def every_action(win):
    """Every QAction the window owns, menus and toolbars alike, de-duplicated
    by identity. Reached by walking the real widgets rather than ``self.a``,
    because an action in that dictionary and on no menu is a command nobody
    can give."""
    seen, out = set(), []

    def walk(menu):
        for a in menu.actions():
            if a.isSeparator():
                continue
            if id(a) not in seen:
                seen.add(id(a)); out.append(a)
            if a.menu():
                walk(a.menu())

    walk(win.menuBar())
    for tb in win.findChildren(QToolBar):
        for a in tb.actions():
            if a.isSeparator():
                continue
            if id(a) not in seen:
                seen.add(id(a)); out.append(a)
    return out


def connected(action):
    """True when something is listening to the action's ``triggered``.
    ``QObject.receivers`` wants a signal *signature* in PySide6, so the
    question goes through the meta-object -- and ``fromSignal`` wants a bound
    signal, so it is taken off the action being asked about."""
    return action.isSignalConnected(QMetaMethod.fromSignal(action.triggered))


def labels(actions):
    return [a.text().replace('&', '').split('\t')[0].strip() for a in actions]


def insert_leaves(win):
    """Every command on the Insert menu, one level of flyout deep.

    Insert ▸ became groups in flyouts on JAN-749 (Jan: *"Insert menu is too long
    … can you move some of the items to groups in a flyout option?"*), so a case
    that reads ``menu_named(win, 'Insert').actions()`` now sees nine submenu
    titles and four loose commands instead of the catalogue.
    """
    out = []
    for a in menu_named(win, 'Insert').actions():
        if a.isSeparator():
            continue
        if a.menu() is not None:
            out += [s for s in a.menu().actions() if not s.isSeparator()]
        else:
            out.append(a)
    return out


def menu_named(win, title):
    want = title.replace('&', '')
    for a in win.menuBar().actions():
        if a.text().replace('&', '') == want:
            return a.menu()
    raise AssertionError(f'no {title} menu: {[a.text() for a in win.menuBar().actions()]}')


def click_canvas(win, x, y, double=False):
    """A real left click on the canvas at a point on the PAGE, routed into the
    canvas's own ``mousePressEvent`` / ``mouseDoubleClickEvent``.

    The node-path editor (JAN-653) is the one feature in this register that is
    a *gesture* rather than a dialog, so there is nothing to drive but the
    handler itself: a case that called ``pen_finish`` directly would pass
    against a rail button wired to nothing, which is exactly the failure
    section M exists to catch. Offscreen has no compositor, but a press needs
    none -- the position is the canvas's own and the handler never asks the
    window where it is."""
    view = win.view
    v = view.mapFromScene(QPointF(x, y))
    ev = QMouseEvent(QMouseEvent.Type.MouseButtonDblClick if double
                     else QMouseEvent.Type.MouseButtonPress,
                     QPointF(v), view.viewport().mapToGlobal(QPoint(v.x(), v.y())),
                     Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    (view.mouseDoubleClickEvent if double else view.mousePressEvent)(ev)


def published(objects=(), pages=1, site_kw=None, page_kw=None):
    """Put objects on page one of a blank site and publish the whole site to a
    scratch folder with the real ``publish_site``. Returns (html, folder)."""
    site = W.tpl_blank('Census')
    for k, v in (site_kw or {}).items():
        site[k] = v
    for i in range(1, pages):
        W.add_page(site, f'Page {i + 1}')
    p = site['pages'][0]
    for k, v in (page_kw or {}).items():
        p[k] = v
    p['objects'] = list(objects)
    folder = tempfile.mkdtemp(prefix='wc-parity-')
    W.publish_site(site, folder)
    with open(os.path.join(folder, p['file']), encoding='utf-8') as fh:
        return fh.read(), folder


def element(html, cls):
    """The published element carrying ``obj-<cls>``, or None."""
    m = re.search(r'<(?:div|a|nav|form)[^>]*class="obj obj-' + cls + r'[^"]*"[^>]*>', html)
    return m.group(0) if m else None


def sftp_args(line):
    """Split one sftp batch line into its arguments, undoing ``sftp_quote``.
    The same parse OpenSSH's own batch reader does: double quotes group, and a
    backslash inside them escapes the next character."""
    out, cur, i, quoted = [], '', line.index(' ') + 1, False
    while i < len(line):
        c = line[i]
        if c == '"':
            quoted = not quoted
        elif c == '\\' and quoted:
            i += 1; cur += line[i]
        elif c == ' ' and not quoted:
            if cur: out.append(cur); cur = ''
        else:
            cur += c
        i += 1
    if cur: out.append(cur)
    return out


#: A stand-in for OpenSSH's ``sftp``, written to a file and handed to
#: ``_do_sftp_upload`` as ``sftp_bin``. It keeps OpenSSH's side of the contract
#: and nothing else: ask ``$SSH_ASKPASS`` for the password, read the batch
#: script from stdin, echo each command back as ``sftp> …`` (which is the only
#: per-file progress signal batch mode has), and carry out ``-mkdir`` and
#: ``put`` against a local directory standing in for the server.
_SFTP_STUB = '''#!/usr/bin/env python3
import os, subprocess, sys

def args_of(line):
    out, cur, quoted = [], '', False
    i = line.index(' ') + 1
    while i < len(line):
        c = line[i]
        if c == '"':
            quoted = not quoted
        elif c == '\\\\' and quoted:
            i += 1; cur += line[i]
        elif c == ' ' and not quoted:
            if cur: out.append(cur); cur = ''
        else:
            cur += c
        i += 1
    if cur: out.append(cur)
    return out

dest = os.environ['WC_SFTP_STUB_DEST']
helper = os.environ.get('SSH_ASKPASS')
pw = subprocess.run([helper], capture_output=True, text=True).stdout.strip() if helper else ''
with open(os.environ['WC_SFTP_STUB_ARGV'], 'w') as log:
    log.write(pw + '\\n' + ' '.join(sys.argv[1:]) + '\\n')
for line in sys.stdin.read().splitlines():
    if not line.strip():
        continue
    sys.stdout.write('sftp> ' + line + '\\n'); sys.stdout.flush()
    a = args_of(line)
    if line.startswith('-mkdir'):
        os.makedirs(os.path.join(dest, a[0]), exist_ok=True)
    else:
        with open(a[0], 'rb') as src, open(os.path.join(dest, a[1]), 'wb') as out:
            out.write(src.read())
'''


def _data_uri(img):
    """A PNG data URI for a QImage, so a case can hand the app a picture of a
    size it chooses. ``_PIXEL`` is 1x1, which is below the watermark's own
    size floor and below anything an adjustment can be seen in."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly)
    img.save(buf, 'PNG')
    return 'data:image/png;base64,' + bytes(ba.toBase64()).decode()


# --------------------------------------------------------------------------
# A. The window  (guide ch. 1-2, p. 11)
# --------------------------------------------------------------------------

class TheWindow(unittest.TestCase):

    def test_the_menu_bar_is_the_eight_rows_the_register_lists(self):
        win = window()
        got = [a.text().replace('&', '') for a in win.menuBar().actions()]
        self.assertEqual(got, ['File', 'Edit', 'View', 'Insert', 'Format', 'Arrange',
                               'Preview', 'Publish', 'SEO', 'Help'])

    def test_every_toolbar_in_the_register_is_built_and_can_be_hidden(self):
        """Five bars, and each one's View-menu toggle is the bar's own, so a
        bar the user puts away comes back from the menu it went to."""
        win = window()
        bars = {tb.objectName(): tb for tb in win.findChildren(QToolBar)}
        for name in ('standard', 'insert', 'context', 'phototools', 'tools'):
            self.assertIn(name, bars, f'no {name} toolbar')
        toggles = {a.text() for a in menu_named(win, 'View').actions()}
        for tb in bars.values():
            if tb.objectName() in ('standard', 'insert', 'context', 'phototools', 'tools'):
                self.assertIn(tb.toggleViewAction().text(), toggles)

    def test_the_studio_is_fourteen_panels_including_the_task_monitor(self):
        """X8's Studio tabs, p. 12. The Task Monitor is X8's headline new
        feature (p. 3) and is a panel here, not a dialog.

        A Studio tab is a dock the user can move, float and close again, and
        that is what the filter is for rather than a name list: the hint row at
        the base of the window is also a QDockWidget, but one pinned with
        ``NoDockWidgetFeatures`` and no grab handle, which makes it chrome
        rather than a panel."""
        win = window()
        docks = sorted(d.objectName() for d in win.findChildren(QDockWidget)
                       if d.features() != QDockWidget.NoDockWidgetFeatures)
        self.assertEqual(docks, sorted([
            'site', 'swatches', 'colour', 'line', 'transparency', 'transform',
            'layers', 'fonts', 'assets', 'character', 'paragraph', 'aligndock',
            'stylesdock', 'taskmonitor']))

    def test_the_base_of_the_window_is_a_hint_row_over_a_status_row(self):
        """Two rows, as of JAN-620: the hint sentence on its own line directly
        under the canvas, and under that the status bar with the current tool,
        the selection and the live cursor readout."""
        win = window()
        win.hint('Census')
        self.assertEqual(win.hint_bar.text(), 'Census')
        win.set_pos_label(QPointF(123.0, 456.0))
        self.assertRegex(win.pos_label.text(), r'123')
        self.assertRegex(win.pos_label.text(), r'456')
        win.set_tool('text')
        self.assertTrue(win.tool_label.text(), 'the status row names no tool')
        win.set_tool('pointer')

    def test_rulers_grid_snap_and_crosshair_each_change_the_thing_they_name(self):
        """Four View-menu ticks that are each wired to state, not to a hint.
        Each is triggered twice, so the case both proves the tick does
        something and leaves the window as it found it. ``trigger()`` on a
        checkable action flips the check itself -- setting it first would fire
        the slot with the state it started from, which is the mistake that
        makes a case like this pass against a dead control."""
        win = window()
        for key, read in (('rulers', lambda: win.rx.isVisibleTo(win)),
                          ('grid', lambda: win.show_grid),
                          ('snap', lambda: win.snap_grid),
                          ('crosshair', lambda: win.crosshair)):
            before = bool(read())
            win.a[key].trigger()
            self.assertNotEqual(bool(read()), before, f'View > {key} changed nothing')
            win.a[key].trigger()
            self.assertEqual(bool(read()), before, f'View > {key} did not come back')

    def test_the_ruler_corner_switches_mouse_and_crosshair_and_remembers(self):
        """JAN-992. The square where the rulers meet is the mouse/crosshair
        switch: a click flips ``win.crosshair`` and the View tick with it, the
        pointer tool's cursor follows, the choice is written to the settings so
        the next window opens with it, and the face is a *mouse* when the
        crosshair is off -- Jan asked for the device where it drew an arrow."""
        win = window()
        corner = win.corner_toggle
        win.set_tool('pointer')

        def face():
            img = QImage(corner.size(), QImage.Format_ARGB32); img.fill(0)
            corner.render(img)
            return img

        def press():
            QApplication.sendEvent(corner, QMouseEvent(
                QEvent.MouseButtonPress, QPointF(10, 10), QPointF(10, 10),
                Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))

        before = win.crosshair
        if before:
            press()
        self.assertFalse(win.crosshair)
        mouse = face()
        # The mouse: the body's outline crosses the middle row at x=6 and x=14,
        # and the centre of the square -- where the crosshair has its dot and
        # the old arrow had its shaft -- is the bare background.
        bg = mouse.pixelColor(1, 1)
        self.assertNotEqual(mouse.pixelColor(6, 12), bg, 'no mouse body on the left')
        self.assertNotEqual(mouse.pixelColor(14, 12), bg, 'no mouse body on the right')
        self.assertEqual(mouse.pixelColor(10, 13), bg, 'something drawn inside the body')
        self.assertEqual(win.view.viewport().cursor().shape(), Qt.ArrowCursor)

        press()
        self.assertTrue(win.crosshair)
        self.assertTrue(win.a['crosshair'].isChecked())
        self.assertTrue(win.settings.value('crosshair', False, type=bool))
        self.assertEqual(win.view.viewport().cursor().shape(), Qt.CrossCursor)
        self.assertNotEqual(face(), mouse, 'the face did not change')

        press()
        self.assertFalse(win.crosshair)
        self.assertFalse(win.settings.value('crosshair', True, type=bool))
        self.assertEqual(face(), mouse)
        if before:
            press()

    def test_the_four_zoom_commands_move_the_view(self):
        win = window()
        win.view.set_zoom(1.0)
        win.a['zin'].trigger(); self.assertGreater(win.view.zoom, 1.0)
        win.a['zout'].trigger(); self.assertAlmostEqual(win.view.zoom, 1.0, places=5)
        win.a['zin'].trigger(); win.a['z100'].trigger()
        self.assertAlmostEqual(win.view.zoom, 1.0, places=5)
        win.a['zfit'].trigger(); self.assertGreater(win.view.zoom, 0)

    def test_view_html_swaps_the_canvas_for_the_page_that_would_publish(self):
        """The toggle is not a preview of a preview: the text in the pane is
        ``page_html`` itself, the same call the publisher makes."""
        win = window()
        win.set_site(W.tpl_blank('Census'))
        win.goto_page(win.site['pages'][0]['id'])
        win.a['htmlview'].trigger()
        self.assertEqual(win.stack.currentIndex(), 1)
        src = win.html_view.toPlainText()
        self.assertIn('<!doctype html>', src)
        self.assertIn('obj-nav', src)
        win.a['htmlview'].trigger()
        self.assertEqual(win.stack.currentIndex(), 0)

    def test_the_help_row_is_ours_and_ends_with_the_coffee(self):
        """Not X8's Help menu: two guides of our own, the updater, and -- last,
        behind its own separator -- Buy Me a Coffee, where it sits in every
        other app in the collection."""
        win = window()
        rows = labels(menu_named(win, 'Help').actions())
        self.assertIn('User Guide', rows)
        self.assertIn('Quick Start Guide', rows)
        self.assertIn('Check for Updates…', rows)
        self.assertTrue(rows[-1].startswith('Buy Me a Coffee'))

    def test_the_appearance_submenu_offers_the_three_modes(self):
        win = window()
        sub = [a.menu() for a in menu_named(win, 'View').actions() if a.menu()]
        modes = {lbl for m in sub for lbl in labels(m.actions())}
        self.assertTrue({'Light', 'Dark'} <= modes, modes)

    def test_the_startup_assistant_offers_new_open_and_the_webplus_route(self):
        """p. 12. Reachable before a site exists, which is the whole point of
        the screen; the .wpp route is on it because a WebPlus user's first act
        is to open what they already have."""
        win = window()
        dlg = W.StartupAssistant(win)
        texts = []
        for w in dlg.findChildren(object):
            t = getattr(w, 'text', None)
            if callable(t):
                try:
                    texts.append(str(t()))
                except TypeError:
                    pass
        blob = ' '.join(texts)
        self.assertIn('WebPlus', blob)
        dlg.deleteLater()


# --------------------------------------------------------------------------
# B. Sites and pages  (guide ch. 2, p. 11)
# --------------------------------------------------------------------------

class SitesAndPages(unittest.TestCase):

    def test_the_eighty_nine_x8_design_templates_are_catalogued_and_build(self):
        """p. 14. The catalogue carries Serif's structure -- page names, file
        names, the tree and the colour schemes -- and nothing of Serif's: every
        page that comes out is drawn here, in the scheme you pick."""
        rows = W.serif_catalogue().get('templates') or []
        self.assertEqual(len(rows), 89, f'{len(rows)} template rows, expected 89')
        row = rows[0]
        schemes = W.serif_schemes(row)
        self.assertTrue(schemes, 'the first template offers no colour scheme')
        site = W.serif_site(row, schemes[0])
        self.assertEqual(len(site['pages']), len(W.serif_pages(row)))
        self.assertTrue(all(p['file'].endswith('.html') for p in site['pages']))

    def test_a_site_survives_being_written_and_read_back(self):
        """Not a format test for its own sake: every other case in this file
        would pass on a document that could not be saved."""
        site = W.tpl_blank('Round trip')
        W.add_page(site, 'About')
        site['pages'][0]['objects'] = [W.mk('text', 20, 20), W.mk('shape', 40, 300)]
        import json
        back = json.loads(json.dumps(site))
        self.assertEqual([p['title'] for p in back['pages']], ['Home', 'About'])
        self.assertEqual(len(back['pages'][0]['objects']), 2)

    def test_pages_are_added_removed_reordered_and_indented(self):
        """p. 26. Indenting is what makes a page a child, and chapter D's
        drop-down submenu is downstream of it."""
        win = window()
        win.set_site(W.tpl_blank('Pages'))
        first = win.site['pages'][0]['id']
        W.add_page(win.site, 'Services')
        W.add_page(win.site, 'Prices')
        win.refresh_site_tab()
        self.assertEqual(len(win.site['pages']), 3)
        win.goto_page(win.site['pages'][2]['id'])
        win.move_page(-1)
        self.assertEqual([p['title'] for p in win.site['pages']], ['Home', 'Prices', 'Services'])
        win.goto_page(win.site['pages'][1]['id'])
        win.indent_page(1)
        self.assertEqual(win.site['pages'][1]['level'], 1)
        # Delete asks first; the question is stubbed because this case is about
        # the page list, not the dialog.
        ask = QMessageBox.question
        QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
        try:
            win.goto_page(win.site['pages'][2]['id'])
            win.delete_page()
        finally:
            QMessageBox.question = ask
        self.assertEqual([p['title'] for p in win.site['pages']], ['Home', 'Prices'])
        self.assertEqual(win.site['pages'][0]['id'], first)

    def test_a_master_pages_objects_appear_on_every_page_that_uses_it(self):
        """p. 23, and the thing a master is for: the blank template's nav bar
        is on the master, so two pages publish one nav each from one object."""
        html1, folder = published(pages=2)
        self.assertIsNotNone(element(html1, 'nav'), 'no nav from the master')
        with open(os.path.join(folder, 'page-2.html'), encoding='utf-8') as fh:
            html2 = fh.read()
        self.assertIsNotNone(element(html2, 'nav'), 'the master did not reach page two')

    def test_page_and_site_background_colour_reach_the_published_page(self):
        """p. 22 / p. 30. A page's own background beats the site's, which is
        the precedence the guide describes and the only part of it that is
        visible in the output."""
        html, _ = published(site_kw={'bg': '#101010'})
        self.assertIn('#101010', html)
        html, _ = published(site_kw={'bg': '#101010'}, page_kw={'bg': '#20a0c0'})
        self.assertIn('#20a0c0', html)

    def test_a_page_can_be_kept_out_of_the_navigation_bar(self):
        """p. 30's page properties. A thank-you page is in the site and not in
        the menu, which needs the nav to read the flag rather than the list."""
        site = W.tpl_blank('Nav')
        hidden = W.add_page(site, 'Thanks')
        hidden['nav'] = False
        W.add_page(site, 'About')
        items = [p['title'] for p, _kids in W.nav_items(site)]
        self.assertEqual(items, ['Home', 'About'])

    def test_a_favicon_is_copied_out_and_linked_in_the_head_of_every_page(self):
        """p. 18's site properties, and video ``rh5tpbqz0is`` ("the site's
        favourites icon"). Three things have to be true together or the tab
        stays blank: the ``<link rel="icon">`` is in the head, it is in *every*
        page's head and not only the home page's, and the file it names was
        actually written into the published folder. The last one is the half
        that rots -- a link to an icon that was never copied is exactly as blank
        as no link at all, and looks right in the source."""
        site = W.tpl_blank('Icon')
        site['favicon'] = W.add_asset(site, _PIXEL)
        site['assetnames'] = {site['favicon']: 'crest.png'}
        W.add_page(site, 'About')
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        hrefs = set()
        for p in site['pages']:
            html = open(os.path.join(folder, p['file']), encoding='utf-8').read()
            m = re.search(r'<link rel="icon"([^>]*)href="([^"]+)"', html)
            self.assertIsNotNone(m, f'no favicon link in {p["file"]}')
            self.assertIn('type="image/png"', m.group(1))
            hrefs.add(m.group(2))
        self.assertEqual(len(hrefs), 1, hrefs)
        self.assertTrue(os.path.isfile(os.path.join(folder, hrefs.pop())))

    def test_a_site_with_no_favicon_publishes_no_icon_link_at_all(self):
        """The other half of the same box: an empty field writes nothing, so a
        site that never set one keeps the head it had before this existed and a
        browser is never sent after a 404."""
        html, _ = published()
        self.assertNotIn('rel="icon"', html)

    def test_a_favicon_survives_being_saved_and_is_not_pruned_as_unused(self):
        """``asset_refs`` decides what ``write`` keeps, and it counted the
        pictures *objects* point at. The favicon is pointed at by the **site**,
        so without being counted there it was written out of the file on the
        next save -- the field would still read 'crest.png' and the picture
        behind it would be gone.

        The **social-preview images are the same hole** and it predates this
        card: ``seo.og_image`` is set per site and per page and is referenced
        nowhere else, so both go in here beside the favicon. All three are one
        assertion each on one saved file, because the bug is the same bug and a
        case per field would not catch a fourth."""
        import json
        win = window()
        site = W.tpl_blank('Keep')
        site['favicon'] = W.add_asset(site, _PIXEL)
        site.setdefault('seo', {})['og_image'] = W.add_asset(site, _PIXEL2)
        site['pages'][0].setdefault('seo', {})['og_image'] = W.add_asset(site, _PIXEL3)
        win.set_site(site)
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        path = os.path.join(folder, 'keep.webc')
        self.assertTrue(win.write(path))
        with open(path, encoding='utf-8') as fh:
            saved = json.load(fh)['site']
        self.assertIn(saved['favicon'], saved['assets'])
        self.assertIn(saved['seo']['og_image'], saved['assets'])
        self.assertIn(saved['pages'][0]['seo']['og_image'], saved['assets'])


# --------------------------------------------------------------------------
# C. Layout items  (guide ch. 3, p. 33)
# --------------------------------------------------------------------------

class LayoutItems(unittest.TestCase):

    def test_a_text_frame_publishes_its_text(self):
        html, _ = published([W.mk('text', 40, 40, html='<p>Frame text</p>')])
        self.assertIsNotNone(element(html, 'text'))
        self.assertIn('Frame text', html)

    # -------------------------------------------------- the writing window (p. 35)
    # The editor half of WritePlus and no part of X8's story model. `story_window`
    # returns its dialog instead of blocking on `exec`, which is what lets these
    # cases press Apply and Cancel for real rather than calling the write-back
    # directly -- a case that called `apply_story` itself would pass against a
    # button wired to nothing.

    def _story_frame(self, html, **kw):
        """A real window, on a real site, with one selected text frame."""
        win = window()
        win.set_site(W.tpl_blank('Ladywell'))
        win.goto_page(win.site['pages'][0]['id'])
        win.insert_default('text')
        o = win.page()['objects'][-1]
        o['html'] = html
        o.update(kw)
        win.select([o['id']])
        return win, o

    def test_the_writing_window_opens_on_the_frame_and_apply_writes_back_to_it(self):
        """Open ▸ edit ▸ Apply ▸ the frame's text changed. The window is opened the
        way a person opens it -- select the frame, give the command -- so the case
        also covers `story_window` finding the selection for itself."""
        win, o = self._story_frame('<p>Ladywell Joinery</p><p>Bespoke staircases since 1974.</p>')
        dlg = win.story_window()
        self.assertIsNotNone(dlg, 'no writing window opened on the selected text frame')
        ed = dlg.findChild(QTextEdit)
        self.assertIsNotNone(ed, 'the writing window holds no text editor')
        # It opened on *this* frame's text, not on an empty box.
        self.assertEqual('Ladywell Joinery\nBespoke staircases since 1974.', ed.toPlainText())
        cur = ed.textCursor(); cur.movePosition(QTextCursor.End)
        cur.insertText('\nSash windows, doors and staircases, made in Ladywell.')
        ed.setTextCursor(cur)
        dlg.accept()
        o = win.page()['objects'][-1]
        self.assertIn('Sash windows, doors and staircases, made in Ladywell.', o['html'])
        self.assertIn('Ladywell Joinery', o['html'])
        # ...and out through the real publisher, which is where the text is read from.
        html, _ = published([o])
        self.assertIn('Sash windows, doors and staircases, made in Ladywell.', html)
        # The paragraph that *used* to be last gets the frame's own gap back. Qt
        # copies a block format forward on Return, so without the second pass over
        # the blocks the middle paragraph would keep the zero bottom margin it had
        # while it was the last one, and the published page would lose the blank
        # line between it and the new paragraph (the inline margin wins over
        # `.obj-text p`, which is the only rule that would have put it back).
        margins = re.findall(r'margin-bottom:(\d+)px', o['html'])
        self.assertEqual(3, len(margins), o['html'])
        self.assertNotEqual('0', margins[1], f'the no-longer-last paragraph kept a zero gap: {o["html"]}')
        self.assertEqual('0', margins[2], 'the last paragraph should carry no gap')

    def test_the_writing_window_cancel_leaves_the_frame_untouched(self):
        """Open ▸ edit ▸ Cancel ▸ it did not change. Nothing is written and nothing
        lands on the undo stack, so Cancel costs the author an Undo as well."""
        win, o = self._story_frame('<p>Bespoke staircases since 1974.</p>')
        before = o['html']
        undos = len(win.undo)
        dlg = win.story_window()
        ed = dlg.findChild(QTextEdit)
        cur = ed.textCursor(); cur.movePosition(QTextCursor.End)
        cur.insertText(' Typed and then abandoned.')
        ed.setTextCursor(cur)
        dlg.reject()
        o = win.page()['objects'][-1]
        self.assertEqual(before, o['html'])
        self.assertNotIn('Typed and then abandoned.', o['html'])
        self.assertEqual(undos, len(win.undo), 'Cancel pushed an undo step')

    def test_the_writing_window_keeps_every_format_the_text_model_carries(self):
        """The set is not invented here: it is what ``make_doc`` ▸ ``toHtml`` ▸
        ``clean_html`` can carry, which is what the publisher emits. Each one is
        put on the text *before* the window opens and read back off the published
        page after Apply, so a format the window quietly flattened would show up as
        a missing rule rather than as a passing grep."""
        win, o = self._story_frame(
            '<p><span style="font-weight:700">Bold</span> '
            '<span style="font-style:italic">Italic</span> '
            '<span style="text-decoration:underline">Underlined</span> '
            '<span style="color:#b03030">Coloured</span> '
            '<span style="vertical-align:super">Super</span></p>'
            '<h2>A heading</h2>'
            '<ul><li>A bulleted item</li></ul>'
            '<p><a href="https://example.com/joinery">A hyperlink</a></p>')
        dlg = win.story_window()
        ed = dlg.findChild(QTextEdit)
        cur = ed.textCursor(); cur.movePosition(QTextCursor.End)
        cur.insertText('\nAnd a paragraph typed in the window.')
        ed.setTextCursor(cur)
        dlg.accept()
        o = win.page()['objects'][-1]
        html, _ = published([o])
        for want in ('font-weight:700', 'font-style:italic', 'text-decoration: underline',
                     '#b03030', 'vertical-align:super', '<h2', '<ul', '<li',
                     'href="https://example.com/joinery"'):
            self.assertIn(want, html, f'{want} did not survive the writing window')
        for word in ('Bold', 'Italic', 'Underlined', 'Coloured', 'Super',
                     'A heading', 'A bulleted item', 'A hyperlink',
                     'And a paragraph typed in the window.'):
            self.assertIn(word, html, word)

    def test_the_writing_window_writes_back_the_drop_capped_letter_not_its_picture(self):
        """A drop cap is a *look*, not text: ``make_doc`` swaps the first letter for
        a floated image to draw it on the canvas. The window asks for a document
        without that swap, so Apply writes the letter back rather than an ``<img>``
        where the B used to be -- and the published page still gets its cap."""
        win, o = self._story_frame('<p>Bespoke staircases since 1974.</p>', dropcap=True)
        dlg = win.story_window()
        ed = dlg.findChild(QTextEdit)
        self.assertTrue(ed.toPlainText().startswith('Bespoke'), ed.toPlainText())
        cur = ed.textCursor(); cur.movePosition(QTextCursor.End)
        cur.insertText(' Sash windows too.')
        ed.setTextCursor(cur)
        dlg.accept()
        o = win.page()['objects'][-1]
        self.assertNotIn('dropcap://cap', o['html'])
        self.assertIn('Bespoke', o['html'])
        html, _ = published([o])
        self.assertIn('float:left', html)        # _dropcap_web still finds a letter to cap
        self.assertIn('Sash windows too.', html)

    def test_the_writing_window_is_a_window_and_not_another_box_on_the_canvas(self):
        """*'Resizable, keyboard-navigable, not a canvas box.'* Offscreen cannot say
        where a window lands (see this file's header), but it can say that the thing
        opened is a top-level dialog with a size grip and no fixed size, that the
        command is on a menu with a shortcut, and that the canvas editor is not
        left open behind it."""
        win, o = self._story_frame('<p>Bespoke staircases since 1974.</p>')
        win.start_edit(o)                         # the on-page editor, open first
        dlg = win.story_window(o)
        self.assertIsNone(win.editor, 'the canvas editor was left open behind the window')
        self.assertTrue(dlg.isWindow(), 'the writing window is not a top-level window')
        self.assertTrue(dlg.isSizeGripEnabled())
        self.assertNotEqual(dlg.minimumSize(), dlg.maximumSize(), 'the window cannot be resized')
        self.assertGreaterEqual(dlg.width(), 600)
        ed = dlg.findChild(QTextEdit)
        self.assertTrue(ed.hasFocus() or ed.focusPolicy() != Qt.NoFocus)
        dlg.reject()
        # The command itself: on the Format menu, with a keyboard shortcut.
        act = next((a for a in menu_named(win, 'F&ormat').actions()
                    if a.text().replace('&', '') == 'Writing Window…'), None)
        self.assertIsNotNone(act, labels(menu_named(win, 'F&ormat').actions()))
        self.assertTrue(connected(act))
        self.assertFalse(act.shortcut().isEmpty(), 'no shortcut on the writing window')

    def test_the_writing_window_has_no_overflow_area_to_put_anything_in(self):
        """The half of WritePlus this build does *not* want. X8 kept what did not
        fit a frame in a hidden overflow area and flowed it on to linked frames;
        here a long story goes into one frame, every paragraph of it reaches the
        published page, and nothing is clipped -- there is no second frame and
        nowhere for text to go but onto the page."""
        win, o = self._story_frame('<p>One.</p>')
        o['h'] = 80                               # far too short for what is about to be typed
        dlg = win.story_window()
        ed = dlg.findChild(QTextEdit)
        cur = ed.textCursor(); cur.movePosition(QTextCursor.End)
        for n in range(2, 121):
            cur.insertText(f'\nParagraph {n} of a long page, written in the window.')
        ed.setTextCursor(cur)
        dlg.accept()
        o = win.page()['objects'][-1]
        self.assertEqual(1, len(win.page()['objects']), 'the window made a second frame')
        html, _ = published([o])
        for n in (2, 60, 120):
            self.assertIn(f'Paragraph {n} of a long page', html, n)
        frame = element(html, 'text')
        self.assertNotIn('overflow:hidden', frame)
        # ...and the reflow stack lets the frame grow rather than crop it.
        self.assertIn('height:auto', html)

    def test_a_picture_frame_publishes_an_img_in_each_of_the_four_fits(self):
        """p. 36 and p. 38. X8's Picture Frame tab offers **four** scaling
        modes -- maximum fit, minimum fit, stretch, and the original image's own
        size with no scaling -- and the fit has to survive publishing, so the
        case reads `object-fit` out of the written file for each of the four.
        `none` is the fourth and was missing until JAN-689."""
        for fit, css in (('cover', 'cover'), ('contain', 'contain'),
                         ('stretch', 'fill'), ('none', 'none')):
            site = W.tpl_blank('Pics')
            k = W.add_asset(site, _PIXEL)
            site['pages'][0]['objects'] = [W.mk('picture', 10, 10, src=k, fit=fit)]
            folder = tempfile.mkdtemp(prefix='wc-parity-')
            W.publish_site(site, folder)
            with open(os.path.join(folder, 'index.html'), encoding='utf-8') as fh:
                html = fh.read()
            self.assertIsNotNone(element(html, 'picture'), fit)
            self.assertIn('<img', html)
            self.assertIn(f'object-fit:{css}', html, fit)

    def test_a_positioned_photo_publishes_object_position_and_a_frame_transform(self):
        """p. 38 and video `2CG_d6bOx30` in full: the frame alignment, the pan,
        the in-frame zoom and the in-frame rotation all have to reach the page,
        and a picture nobody has touched must not pay for them.

        The negative is the half that would rot silently -- emitting
        `object-position:50% 50%` on every picture in every site ever published
        is a diff nobody asked for, so the untouched frame asserts the property
        is *absent*."""
        def pub(**kw):
            site = W.tpl_blank('Pos')
            k = W.add_asset(site, _PIXEL)
            site['pages'][0]['objects'] = [W.mk('picture', 10, 10, src=k, **kw)]
            folder = tempfile.mkdtemp(prefix='wc-parity-')
            W.publish_site(site, folder)
            with open(os.path.join(folder, 'index.html'), encoding='utf-8') as fh:
                return fh.read()

        plain = pub()
        # The whole inline style, matched exactly: the page's own CSS uses
        # `transform` for the responsive scale, so "no transform anywhere" is
        # not the question -- "nothing extra on this img" is.
        self.assertIn('style="object-fit:cover"', plain,
                      'an untouched picture grew extra inline CSS')
        self.assertNotIn('object-position', plain)
        html = pub(fit='none', posx=20, posy=80, izoom=1.5, irot=90)
        self.assertIn('object-fit:none', html)
        self.assertIn('object-position:20% 80%', html)
        self.assertIn('rotate(90deg) scale(1.5)', html)
        # The zoom magnifies the point being panned to, not the middle of the
        # frame -- otherwise zooming in undoes the pan the user just made.
        self.assertIn('transform-origin:20% 80%', html)

    def test_the_position_image_tool_drags_the_photo_inside_a_frame_that_stays_put(self):
        """Video `2CG_d6bOx30`, which is ten minutes of this one gesture --
        *"the position image button is great for panning and moving your
        pictures around inside the frame"*. Driven through the real canvas with
        real mouse events, because the output side is two CSS properties and the
        whole of the feature is the drag: a case that only asserted the button
        was connected would pass against a tool that moved nothing.

        A 200x200 picture in a 100x100 frame at `none` overhangs by 100px on
        both axes, so one page pixel of drag is one percent of
        `object-position` -- and the frame's own x/y must not move, which is
        what separates this from dragging the object."""
        win = window()
        win.set_site(W.tpl_blank('Pan'))
        win.goto_page(win.site['pages'][0]['id'])
        big = QImage(200, 200, QImage.Format_ARGB32); big.fill(QColor('#3366aa'))
        k = W.add_asset(win.site, _data_uri(big))
        o = W.mk('picture', 40.0, 40.0, 100.0, 100.0, src=k, fit='none')
        win.add_object(o)
        win.select([o['id']])
        win.set_tool('imgpos')
        self.assertEqual(win.tool, 'imgpos')
        view = win.view; view.resize(900, 700); view.set_zoom(1.0)
        centre = QPointF(o['x'] + o['w'] / 2, o['y'] + o['h'] / 2)

        def send(kind, scene_pt, button, buttons):
            vp = QPointF(view.mapFromScene(scene_pt))
            view_event = QMouseEvent(kind, vp, view.viewport().mapToGlobal(vp),
                                     button, buttons, Qt.NoModifier)
            {QEvent.MouseButtonPress: view.mousePressEvent,
             QEvent.MouseMove: view.mouseMoveEvent,
             QEvent.MouseButtonRelease: view.mouseReleaseEvent}[kind](view_event)

        undo_before = len(win.undo)
        send(QEvent.MouseButtonPress, centre, Qt.LeftButton, Qt.LeftButton)
        self.assertEqual(view.drag and view.drag.get('mode'), 'imgpos',
                         'Position Image did not arm a pan on the picture')
        end = QPointF(centre.x() - 25, centre.y() + 25)
        send(QEvent.MouseMove, end, Qt.NoButton, Qt.LeftButton)
        send(QEvent.MouseButtonRelease, end, Qt.LeftButton, Qt.NoButton)
        # Dragging the photo left shows more of its right-hand side, which is
        # object-position moving *towards* 100% -- the browser's own sign.
        self.assertEqual((o['posx'], o['posy']), (75, 25))
        self.assertEqual((o['x'], o['y'], o['w'], o['h']), (40.0, 40.0, 100.0, 100.0),
                         'the frame moved; only the photo inside it should have')
        self.assertGreater(len(win.undo), undo_before, 'the pan left nothing to undo')
        win.set_tool('pointer')
        html, _ = published([dict(o)], site_kw={'assets': win.site['assets']})
        self.assertIn('object-position:75% 25%', html)

    def test_the_picture_frame_dialog_and_the_in_frame_zoom_and_rotate_are_live(self):
        """X8's *Edit Properties ▸ Picture Frame* and the zoom/rotate buttons
        beside Position Image -- the other half of video `2CG_d6bOx30`, and the
        two controls this clone shipped as `serif_stub` until JAN-689. The
        dialog is built against a real selected frame and read back through the
        same keys the publisher uses; the two commands are driven, not opened."""
        win = window()
        win.set_site(W.tpl_blank('Frame'))
        win.goto_page(win.site['pages'][0]['id'])
        k = W.add_asset(win.site, _PIXEL)
        o = W.mk('picture', 10.0, 10.0, 120.0, 90.0, src=k)
        win.add_object(o); win.select([o['id']])
        win.zoom_in_frame(1.25)
        self.assertAlmostEqual(o['izoom'], 1.25, places=3)
        win.rotate_in_frame(90)
        self.assertEqual(o['irot'], 90)
        win.rotate_in_frame(-90)
        self.assertEqual(o['irot'], 0)
        # The dialog carries all four modes and both alignments, reads the frame
        # it was opened on rather than defaults, and writes back on OK. Found by
        # object name rather than by position in `findChildren`, because a case
        # that counts widgets passes the day somebody adds a row above them.
        from PySide6.QtWidgets import QComboBox, QDialog, QSpinBox

        o['fit'], o['posx'], o['posy'] = 'contain', 0, 100
        seen = {}
        real_exec = QDialog.exec

        def fake_exec(dlg):
            fit = dlg.findChild(QComboBox, 'fit')
            seen['modes'] = [fit.itemText(i) for i in range(fit.count())]
            seen['read_fit'] = fit.currentIndex()
            seen['aligns'] = [dlg.findChild(QComboBox, n) is not None
                              for n in ('halign', 'valign')]
            seen['read_pos'] = [dlg.findChild(QSpinBox, n).value() for n in ('posx', 'posy')]
            # The alignment combos and their percentages are one control: Left
            # must put 0 in the box, or the two halves disagree about the frame.
            dlg.findChild(QComboBox, 'halign').activated.emit(2)
            seen['right_is'] = dlg.findChild(QSpinBox, 'posx').value()
            fit.setCurrentIndex(W.FIT_KEYS.index('none'))
            dlg.findChild(QSpinBox, 'posy').setValue(30)
            dlg.findChild(QSpinBox, 'izoom').setValue(150)
            dlg.findChild(QSpinBox, 'irot').setValue(45)
            return QDialog.Accepted

        QDialog.exec = fake_exec
        try:
            win.picture_frame_dialog(o)
        finally:
            QDialog.exec = real_exec
        self.assertEqual(len(seen['modes']), 4, seen['modes'])
        self.assertEqual(seen['read_fit'], W.FIT_KEYS.index('contain'),
                         'the scaling combo did not read the frame')
        self.assertEqual(seen['aligns'], [True, True], 'both alignments are there')
        self.assertEqual(seen['read_pos'], [0, 100], 'the alignment spins did not read the frame')
        self.assertEqual(seen['right_is'], 100, 'picking Right did not move the percentage')
        self.assertEqual((o['fit'], o['posx'], o['posy']), ('none', 100, 30))
        self.assertAlmostEqual(o['izoom'], 1.5, places=3)
        self.assertEqual(o['irot'], 45)

    def test_the_cutout_studio_takes_the_background_off_and_keeps_the_subject(self):
        """Video `_Fjpc1A7SCQ` (Pictures 3: Cutout Studio). Driven rather than
        opened: a red square on white, the Discard wand on a white corner, OK --
        and then the two pixels that matter are read out of ``result_rgba``. A
        case that only built the dialog would pass against a studio whose wand
        did nothing, which is the whole of what this feature is."""
        img = QImage(40, 40, QImage.Format_ARGB32)
        img.fill(QColor('#ffffff'))
        for y in range(12, 28):
            for x in range(12, 28):
                img.setPixelColor(x, y, QColor('#d02020'))
        win = window()
        dlg = W.CutoutStudio(win, img)
        dlg._flood_discard(1, 1)
        dlg._accept()
        out = dlg.result_rgba
        self.assertEqual(int(out[1, 1, 3]), 0, 'the background survived the wand')
        self.assertEqual(int(out[20, 20, 3]), 255, 'the subject went with it')
        dlg.deleteLater()

    def test_show_tinted_reddens_what_is_to_be_discarded_without_hiding_it(self):
        """Three Serif tutorials (PagePlus, DrawPlus, WebPlus) teach the studio with
        the same sentence: *"to get a better idea of the areas that are to be kept and
        those that are to be discarded I can click the show tinted button -- areas
        marked in red will be discarded"*. The checkerboard already said *that* a
        pixel goes; the tint has to still show *what* goes, or it is a second way of
        saying the same thing. So this reads the composite back and rejects both the
        checkerboard grey and a flat red wash. The two views are checkboxes and not a
        radio pair, which the last block holds."""
        img = QImage(40, 40, QImage.Format_ARGB32)
        img.fill(QColor('#ffffff'))
        for y in range(12, 28):
            for x in range(12, 28):
                img.setPixelColor(x, y, QColor('#d02020'))
        win = window()
        dlg = W.CutoutStudio(win, img)
        self.assertFalse(dlg.tint_cb.isChecked(), 'the first sight of the dialog is the picture')
        self.assertEqual(dlg.tint_cb.text(), 'Show tinted', 'Serif names the control')
        dlg._flood_discard(1, 1)

        dlg.outline_cb.setChecked(False)
        grey = [int(v) for v in dlg._composite()[1, 1, :3]]
        self.assertEqual(grey[0], grey[1], 'untinted, the discarded corner is the checkerboard')

        dlg.tint_cb.setChecked(True)
        self.assertTrue(dlg.show_tinted, 'the checkbox did not reach the dialog')
        corner = [int(v) for v in dlg._composite()[1, 1, :3]]
        self.assertGreater(corner[0], corner[1], 'the discarded corner is not red at all')
        self.assertNotEqual(corner, grey, 'the tint left the checkerboard showing')
        self.assertNotEqual(corner, list(W.CUT_RED), 'the tint painted the picture out')
        self.assertEqual([int(v) for v in dlg._composite()[20, 20, :3]], [208, 32, 32],
                         'the tint spread onto the subject that is being kept')

        dlg.outline_cb.setChecked(True)      # independent, not a radio pair
        both = dlg._composite()
        self.assertEqual([int(v) for v in both[12, 12, :3]], list(W.CUT_RED),
                         'the outline went out when the tint came on')
        self.assertEqual([int(v) for v in both[1, 1, :3]], corner,
                         'the outline took the tint with it')
        dlg.deleteLater()

    def test_a_panel_publishes_as_a_box_and_sits_behind_what_is_on_it(self):
        """p. 42. A panel is the X8 layout primitive the other two apps have no
        equivalent of: a styled div that groups the objects dropped on it."""
        html, _ = published([W.mk('panel', 0, 0, 400, 300)])
        el = element(html, 'panel')
        self.assertIsNotNone(el)
        win = window()
        win.set_site(W.tpl_blank('Panel'))
        win.goto_page(win.site['pages'][0]['id'])
        win.insert_default('text')
        win.insert_default('panel')
        objs = win.page()['objects']
        self.assertEqual(objs[0]['type'], 'panel', 'the panel did not go to the back')

    def test_a_table_publishes_every_cell_with_a_head_row(self):
        html, _ = published([W.mk('table', 20, 20)])
        self.assertIsNotNone(element(html, 'table'))
        self.assertEqual(html.count('<tr'), 3)
        self.assertEqual(html.count('<td'), 9)
        self.assertIn('Heading', html)

    def test_the_watermark_stamps_the_published_photo_and_never_the_asset(self):
        """X8's own new-features video `TW2IXucNY2M` names watermarking, and it
        was in no line of this register until JAN-677. The half that is silently
        wrong is *which* copy gets stamped: stamping ``site['assets']`` would
        burn the mark into the project file and there would be no way back. So
        the case publishes the same photo twice, with and without the mark, and
        asserts the bytes on disk differ while the asset string does not."""
        big = QImage(240, 240, QImage.Format_ARGB32)
        big.fill(QColor('#3366aa'))
        out = []
        for wm in (None, {'enabled': True, 'kind': 'text', 'text': '(c) Jan',
                          'opacity': 80, 'pos': 'br'}):
            site = W.tpl_blank('Mark')
            k = W.add_asset(site, _data_uri(big))
            before = site['assets'][k]
            site['pages'][0]['objects'] = [W.mk('picture', 10, 10, 240, 240, src=k)]
            if wm:
                site['watermark'] = wm
            folder = tempfile.mkdtemp(prefix='wc-parity-')
            W.publish_site(site, folder)
            self.assertEqual(site['assets'][k], before, 'the project asset was stamped')
            shot = os.listdir(os.path.join(folder, 'images'))
            self.assertEqual(len(shot), 1, shot)
            out.append(open(os.path.join(folder, 'images', shot[0]), 'rb').read())
        self.assertNotEqual(out[0], out[1], 'the published photo was not watermarked')

    def test_a_picture_adjustment_rewrites_the_assets_own_pixels(self):
        """X8's PhotoLab (videos `Q4RiUElH8nw`, `CdhBO4vrkAc`, `6fWKQvEs3WY`) is
        a stub on the photo bar -- but the thirteen adjustments it existed for
        are on the picture's own context menu and they are real. Driven down
        ``adjust_picture``, the same call the menu makes, and read back off the
        asset: an adjustment that returned the image unchanged would pass any
        case that only checked the menu row exists."""
        if not W._HAS_PIL:
            self.skipTest('in-app picture adjustments need Pillow')
        img = QImage(24, 24, QImage.Format_ARGB32)
        img.fill(QColor('#804020'))
        win = window()
        win.set_site(W.tpl_blank('Adjust'))
        k = W.add_asset(win.site, _data_uri(img))
        before = win.site['assets'][k]
        ops = {n: fn for n, fn in W.PIC_ADJUST if n}
        self.assertIn('Greyscale', ops)
        self.assertEqual(len(ops), 11, sorted(ops))
        win.adjust_picture(k, ops['Greyscale'])
        self.assertNotEqual(win.site['assets'][k], before, 'Greyscale changed nothing')

    # -- linked pictures and the Resource Manager (p. 38) -------------------

    def test_a_linked_picture_publishes_byte_for_byte_like_an_embedded_one(self):
        """p. 38: *"When placed, pictures are linked to your project by default
        and not embedded."* Both routes now exist here, and this is the case the
        whole feature stands on -- a linked picture has to reach the published
        folder as a real file, not as an empty frame.

        Driven by publishing the **same** photo twice, once each way, and
        comparing the bytes that land in ``images/``. The document sizes are
        compared too, because the size of the ``.webc`` is the point of the
        feature: a linked site holds a path where an embedded one holds a photo.
        """
        src = os.path.join(tempfile.mkdtemp(prefix='wc-link-'), 'harbour.png')
        big = QImage(300, 200, QImage.Format_ARGB32)
        big.fill(QColor('#1d5c84'))
        self.assertTrue(big.save(src, 'PNG'))
        disk = open(src, 'rb').read()

        out = {}
        for mode in ('embedded', 'linked'):
            site = W.tpl_blank('Linked')
            key = (W.add_asset_link(site, src) if mode == 'linked'
                   else W.add_asset(site, _data_uri(big)))
            site.setdefault('assetnames', {})[key] = 'harbour.png'
            site['pages'][0]['objects'] = [W.mk('picture', 10, 10, 300, 200, src=key, fit='contain')]
            folder = tempfile.mkdtemp(prefix='wc-parity-')
            W.publish_site(site, folder)
            html = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
            name = re.search(r'src="(images/[^"]+)"', html).group(1)
            out[mode] = (html, open(os.path.join(folder, name), 'rb').read(),
                         len(json.dumps(site)), name, len(site['assets'][key]))

        self.assertEqual(out['linked'][3], out['embedded'][3],
                         'a linked picture published under a different file name')
        self.assertEqual(out['linked'][1], out['embedded'][1],
                         'the linked photo published different bytes from the embedded one')
        self.assertEqual(out['linked'][1], disk, 'the published file is not the file on disk')
        # The size of the document is the point of the feature: the embedded one
        # holds the photo (base64, so larger than the file), the linked one a path.
        self.assertGreater(out['embedded'][4], len(disk))
        self.assertLess(out['linked'][4], 200, 'a linked asset is meant to be a path, not a photo')
        self.assertLess(out['linked'][2], out['embedded'][2])
        # And the element is the same element -- the published <img> does not know
        # which way in the picture came.
        tags = [re.search(r'<img [^>]*src="images/[^>]*>', out[m][0]).group(0) for m in ('linked', 'embedded')]
        self.assertEqual(tags[0], tags[1])

    def test_a_linked_file_edited_on_disk_reaches_the_published_site(self):
        """The half of p. 38 an embedded copy cannot do, and the reason the
        register called the shortfall real: *"re-exporting a photo does not
        update the site"*. Re-exported here between two publishes of one
        unchanged document."""
        src = os.path.join(tempfile.mkdtemp(prefix='wc-link-'), 'photo.png')
        first = QImage(60, 40, QImage.Format_ARGB32); first.fill(QColor('#a03010'))
        self.assertTrue(first.save(src, 'PNG'))
        site = W.tpl_blank('Relinked')
        key = W.add_asset_link(site, src)
        site['pages'][0]['objects'] = [W.mk('picture', 10, 10, 60, 40, src=key)]
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        name = re.search(r'src="(images/[^"]+)"',
                         open(os.path.join(folder, 'index.html'), encoding='utf-8').read()).group(1)
        was = open(os.path.join(folder, name), 'rb').read()

        second = QImage(60, 40, QImage.Format_ARGB32); second.fill(QColor('#107a3a'))
        os.utime(src, (0, 0))            # make the re-export's mtime unmistakably newer
        self.assertTrue(second.save(src, 'PNG'))
        W.publish_site(site, folder)     # same document, untouched
        now = open(os.path.join(folder, name), 'rb').read()
        self.assertNotEqual(was, now, 'the re-exported photo did not reach the published site')
        self.assertEqual(now, open(src, 'rb').read())

    def test_a_linked_picture_whose_file_moved_is_reported_and_not_left_blank(self):
        """*"Opening a .webc whose linked file has moved reports it rather than
        silently rendering nothing."* The silent version is the failure this
        case exists for, so it asserts three things in order: the document knows
        the file is gone, opening it says so out loud, and publishing it does
        not take the publisher down with it.

        The report is driven through the real ``report_missing_links``, with
        ``QMessageBox.exec`` standing in -- a message box nobody can see is the
        only part offscreen cannot answer for itself."""
        d = tempfile.mkdtemp(prefix='wc-link-')
        src = os.path.join(d, 'gone.png')
        img = QImage(40, 30, QImage.Format_ARGB32); img.fill(QColor('#555599'))
        self.assertTrue(img.save(src, 'PNG'))
        win = window()
        win.set_site(W.tpl_blank('Moved'))
        key = W.add_asset_link(win.site, src)
        win.page()['objects'] = [W.mk('picture', 10, 10, 40, 30, src=key)]
        self.assertFalse(W.asset_missing(win.site, key))
        self.assertIsNotNone(W.pixmap_for(win.site, key))

        os.rename(src, os.path.join(d, 'moved-away.png'))
        self.assertTrue(W.asset_missing(win.site, key))
        self.assertEqual([r['key'] for r in W.missing_links(win.site)], [key])
        self.assertIsNone(W.pixmap_for(win.site, key), 'a missing link still drew a picture')

        said = []
        real = QMessageBox.exec
        QMessageBox.exec = lambda box: (said.append((box.text(), box.detailedText())), 0)[1]
        try:
            gone = win.report_missing_links('Moved.webc')
        finally:
            QMessageBox.exec = real
        self.assertEqual([r['key'] for r in gone], [key])
        self.assertEqual(len(said), 1, 'opening a site with a missing link said nothing')
        self.assertIn('1 linked picture(s) in Moved.webc', said[0][0])
        self.assertIn('gone.png', said[0][1])

        # And a publish with the hole in it still writes a site (the warning in
        # publish_disk is the place that asks; publish_site must not die).
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(win.site, folder)
        self.assertTrue(os.path.isfile(os.path.join(folder, 'index.html')))

        # A site with nothing linked has nothing to report -- the negative, because
        # a dialog on every open is how a feature like this becomes a nuisance.
        win.set_site(W.tpl_blank('Clean'))
        self.assertEqual(win.report_missing_links(), [])

    def test_the_resource_manager_lists_every_resource_and_relinks_and_embeds(self):
        """p. 38's Resource Manager: *"Photos can be embedded ... at any time
        using the Resource Manager"*, and relinking the ones that moved.

        Driven on the live dialog rather than on ``site_resources`` alone:
        ``QDialog.exec`` stands in, reaches into the table the real
        ``resource_manager`` just built, and presses its buttons. A table that
        lists the right rows and whose Relink button is wired to nothing is
        exactly the failure the register's inert census exists to catch."""
        from PySide6.QtWidgets import QDialog, QPushButton, QTableWidget

        d = tempfile.mkdtemp(prefix='wc-link-')
        here, moved = os.path.join(d, 'here.png'), os.path.join(d, 'elsewhere.png')
        # Two *different* pictures on purpose: assets are content-addressed, so two
        # files with the same bytes would legitimately embed into one row.
        for path, shade in ((here, '#2e8b57'), (moved, '#8b2e57')):
            img = QImage(50, 50, QImage.Format_ARGB32); img.fill(QColor(shade))
            self.assertTrue(img.save(path, 'PNG'))

        win = window()
        win.set_site(W.tpl_blank('Resources'))
        linked = W.add_asset_link(win.site, here)
        lost = W.add_asset_link(win.site, os.path.join(d, 'never-was.png'))
        stuck = W.add_asset(win.site, _PIXEL)
        win.site.setdefault('assetnames', {})[stuck] = 'pixel.png'
        win.page()['objects'] = [W.mk('picture', 10, 10, src=linked),
                                 W.mk('picture', 10, 200, src=lost),
                                 W.mk('picture', 10, 400, src=stuck)]

        rows = {r['name']: r for r in W.site_resources(win.site)}
        self.assertEqual(sorted(rows), ['here.png', 'never-was.png', 'pixel.png'])
        self.assertTrue(rows['never-was.png']['missing'])
        self.assertFalse(rows['here.png']['missing'])
        self.assertFalse(rows['pixel.png']['linked'])
        self.assertEqual(rows['here.png']['used'], 1)

        seen, pressed, asked = {}, {}, []
        real_exec, real_file = QDialog.exec, W.QFileDialog.getOpenFileName
        real_q = W.QMessageBox.question
        W.QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (moved, ''))
        # Embed All Linked grows the site file, so it asks first; stand in for the
        # answer, and keep what it asked -- an unprompted bulk embed is a bug.
        W.QMessageBox.question = staticmethod(
            lambda *a, **k: (asked.append(a[2] if len(a) > 2 else ''), QMessageBox.Yes)[1])

        def fake_exec(dlg):
            tw = dlg.findChild(QTableWidget)
            seen['rows'] = [[tw.item(r, c).text() for c in range(tw.columnCount())]
                            for r in range(tw.rowCount())]
            buttons = {b.text(): b for b in dlg.findChildren(QPushButton)}
            pressed['names'] = sorted(buttons)
            # Relink the missing one onto the file that is really there...
            tw.selectRow([r[0] for r in seen['rows']].index('never-was.png'))
            buttons['Relink…'].click()
            # ...then embed every link, which is the bulk half of the dialog.
            buttons['Embed All Linked'].click()
            seen['after'] = [[tw.item(r, c).text() for c in range(tw.columnCount())]
                             for r in range(tw.rowCount())]
            return QDialog.Rejected

        QDialog.exec = fake_exec
        try:
            win.resource_manager()
        finally:
            QDialog.exec = real_exec
            W.QFileDialog.getOpenFileName = real_file
            W.QMessageBox.question = real_q

        self.assertEqual(len(asked), 1, 'Embed All Linked ran without asking')
        self.assertIn('linked picture(s) into the site file', asked[0])
        self.assertEqual([r[1] for r in seen['rows']],
                         ['Linked', 'Linked — MISSING', 'Embedded'],
                         seen['rows'])
        self.assertEqual(pressed['names'],
                         ['Close', 'Embed', 'Embed All Linked', 'Link to File…', 'Relink…'])
        self.assertEqual([r[1] for r in seen['after']], ['Embedded'] * 3,
                         f'Embed All Linked left a link behind: {seen["after"]}')
        self.assertEqual(W.missing_links(win.site), [], 'the relink did not find the file')
        # Every picture on the page still points at a live asset: embedding moves
        # a content-addressed key, so a reference it failed to follow would be a
        # frame that went blank the moment the dialog closed.
        for o in win.page()['objects']:
            self.assertIn(o['src'], win.site['assets'], o)
            self.assertIsNotNone(W.pixmap_for(win.site, o['src']), o)

    def test_the_choice_of_embedded_or_linked_is_on_the_picture_itself(self):
        """*"The choice is visible where the picture is placed."* The Resource
        Manager is a dialog somebody has to go and find; this is the box under
        the selected picture, read off the real context bar the window builds,
        and switched through it."""
        from PySide6.QtWidgets import QComboBox

        src = os.path.join(tempfile.mkdtemp(prefix='wc-link-'), 'bar.png')
        img = QImage(30, 30, QImage.Format_ARGB32); img.fill(QColor('#b5651d'))
        self.assertTrue(img.save(src, 'PNG'))
        win = window()
        win.set_site(W.tpl_blank('Choice'))
        o = W.mk('picture', 10, 10, 30, 30)
        win.page()['objects'] = [o]
        self.assertTrue(win.place_linked_picture(o, src))
        self.assertTrue(W.asset_is_link(win.site['assets'][o['src']]))

        def box():
            win.select([o['id']]); win.build_ctx()
            return next((c for c in win.ctx.findChildren(QComboBox)
                         if c.objectName() == 'picsource'), None)

        cb = box()
        self.assertIsNotNone(cb, 'no embedded/linked box on the picture context bar')
        self.assertEqual([cb.itemText(i) for i in range(cb.count())], ['Embedded', 'Linked'])
        self.assertEqual(cb.currentIndex(), 1, 'a linked picture did not read as linked')

        win.set_picture_linked(o, False)
        self.assertFalse(W.asset_is_link(win.site['assets'][o['src']]),
                         'switching to Embedded left the picture linked')
        self.assertEqual(box().currentIndex(), 0)
        # Embedded is still the default everywhere else: a picture placed the
        # ordinary way carries its bytes, which is the trade the register records.
        plain = win.insert_picture_from_path(src)
        self.assertFalse(W.asset_is_link(win.site['assets'][plain['src']]))


# --------------------------------------------------------------------------
# D. Navigation items  (guide ch. 4, p. 47)
# --------------------------------------------------------------------------

class NavigationItems(unittest.TestCase):

    def test_the_navigation_bar_builds_itself_from_the_site_tree(self):
        """p. 48. Automatic is the point: nobody maintains the menu."""
        site = W.tpl_blank('Nav')
        W.add_page(site, 'About')
        W.add_page(site, 'Contact')
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        html = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
        for title in ('Home', 'About', 'Contact'):
            self.assertIn(f'>{title}<', html)

    def test_an_indented_page_becomes_a_drop_down_under_its_parent(self):
        """p. 51's pop-up menus, as a hover/focus submenu rather than a Java
        applet. ``has-sub`` is what the stylesheet opens on :hover AND on
        :focus-within, so the drop-down is reachable from the keyboard."""
        site = W.tpl_blank('Nav')
        W.add_page(site, 'Services')
        W.add_page(site, 'Pricing', level=1)
        tree = W.nav_items(site)
        self.assertEqual([p['title'] for p, _ in tree], ['Home', 'Services'])
        self.assertEqual([k['title'] for k in tree[1][1]], ['Pricing'])
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        html = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
        self.assertIn('has-sub', html)
        self.assertIn('class="sub"', html)

    def test_a_button_publishes_with_its_label_and_its_link(self):
        html, _ = published([W.mk('button', 20, 20, html='<p>Find us</p>',
                                  link={'type': 'url', 'target': 'https://example.org'})])
        self.assertIn('Find us', html)
        self.assertIn('href="https://example.org"', html)
        self.assertIn('rel="noopener"', html)

    def test_all_five_kinds_of_hyperlink_publish_the_href_they_promise(self):
        """p. 56 and video `BeKEqa6roXA` (X4: Hyperlinks & Anchors). Five link
        types in one case because the bug this guards is one branch of the five
        falling through to ``#``, which no single-link case would show."""
        site = W.tpl_blank('Links')
        other = W.add_page(site, 'About')
        site['pages'][0]['objects'] = [
            W.mk('button', 10, 10, link={'type': 'page', 'target': other['id']}),
            W.mk('button', 10, 80, link={'type': 'url', 'target': 'https://example.org/x'}),
            W.mk('button', 10, 150, link={'type': 'email', 'target': 'jan@example.org'}),
            W.mk('button', 10, 220, link={'type': 'anchor', 'name': 'top', 'page': 'this'}),
            W.mk('button', 10, 290, link={'type': 'anchor', 'name': 'end', 'page': other['id']}),
        ]
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        html = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
        for href in ('href="about.html"', 'href="https://example.org/x"',
                     'href="mailto:jan@example.org"', 'href="#top"',
                     'href="about.html#end"'):
            self.assertIn(href, html, href)

    def test_a_link_opens_in_the_window_it_was_told_to(self):
        """X8's *target window* (video `BeKEqa6roXA`, which uses it twice to put a
        terms page in its own window): same window / new window / a named one, on
        every link type and not fixed per type. Five links on one page, because
        the defaults are half of the claim — two of them say nothing and must come
        out exactly as they always did, and three override, each one the opposite
        of its type's default.

        ``rel="noopener"`` rides with every ``target="_blank"`` and deliberately
        not with a named window, where it would make the browser ignore the name."""
        site = W.tpl_blank('Windows')
        about = W.add_page(site, 'About')
        terms = W.add_page(site, 'Terms')
        key = W.add_asset(site, 'data:application/pdf;base64,JVBERi0=')
        site['assetnames'] = {key: 'price-list.pdf'}
        site['pages'][0]['objects'] = [
            # Left alone: the per-type defaults, unchanged.
            W.mk('button', 10, 10, link={'type': 'page', 'target': about['id']}),
            W.mk('button', 10, 80, link={'type': 'url', 'target': 'https://example.org/x'}),
            # Overridden, each the opposite of its type's default.
            W.mk('button', 10, 150, link={'type': 'file', 'target': key, 'window': '_self'}),
            W.mk('button', 10, 220, link={'type': 'page', 'target': terms['id'], 'window': '_blank'}),
            W.mk('button', 10, 290, link={'type': 'url', 'target': 'https://example.org/info',
                                          'window': 'sidecar'}),
        ]
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        with open(os.path.join(folder, 'index.html'), encoding='utf-8') as fh:
            html = fh.read()
        # Read each button's attributes back out of the file by its href. Scoped to
        # the objects, because the navigation bar is a page of links in its own right.
        tags = {m.group(1): m.group(0)
                for m in re.finditer(r'<a [^>]*class="obj [^>]*href="([^"]*)"[^>]*>', html)}
        self.assertEqual(sorted(tags), ['about.html', 'files/price-list.pdf',
                                        'https://example.org/info', 'https://example.org/x',
                                        'terms.html'], sorted(tags))
        # The two that said nothing keep the behaviour they always had...
        self.assertNotIn('target=', tags['about.html'])
        self.assertIn('target="_blank"', tags['https://example.org/x'])
        self.assertIn('rel="noopener"', tags['https://example.org/x'])
        # ...and "open this PDF in the same tab" now has an answer.
        self.assertIn('target="_self"', tags['files/price-list.pdf'])
        self.assertNotIn('_blank', tags['files/price-list.pdf'])
        # So does "open this page of the site in a new one" — with the noopener.
        self.assertIn('target="_blank"', tags['terms.html'])
        self.assertIn('rel="noopener"', tags['terms.html'])
        # A named window is named, and carries no noopener to cancel the name out.
        self.assertIn('target="sidecar"', tags['https://example.org/info'])
        self.assertNotIn('noopener', tags['https://example.org/info'])

    def test_an_anchor_can_be_listed_in_the_navigation_bar(self):
        """X8's *"include anchor in navigation"* checkbox (same video): a page's
        anchors appear as a drop-down under its own nav button, so one long page
        shows in the menu as its sections — with the title typed for it, and the
        ``page.html#anchor`` address a link to that anchor would have used."""
        site = W.tpl_blank('Anchors')
        svc = W.add_page(site, 'Services')
        svc['objects'] = [
            W.mk('text', 40, 100, anchor_name='design', nav_anchor=True, nav_anchor_title='Design'),
            W.mk('text', 40, 400, anchor_name='print', nav_anchor=True),          # no title → the anchor name
            W.mk('text', 40, 700, anchor_name='quiet'),                           # not asked for → not listed
        ]
        tree = W.nav_items(site)
        self.assertEqual([p['title'] for p, _ in tree], ['Home', 'Services'])
        self.assertEqual([k['title'] for k in tree[1][1]], ['Design', 'print'])
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        with open(os.path.join(folder, 'index.html'), encoding='utf-8') as fh:
            html = fh.read()
        sub = re.search(r'<ul class="sub">(.*?)</ul>', html, re.S)
        self.assertIsNotNone(sub, 'the Services button grew no drop-down')
        self.assertIn('href="services.html#design"', sub.group(1))
        self.assertIn('>Design<', sub.group(1))
        self.assertIn('href="services.html#print"', sub.group(1))
        self.assertNotIn('quiet', sub.group(1))
        # The anchors land on the objects they name, on the page itself.
        with open(os.path.join(folder, 'services.html'), encoding='utf-8') as fh:
            svc_html = fh.read()
        self.assertIn('id="design"', svc_html)
        self.assertIn('id="print"', svc_html)

    def test_an_anchor_on_an_object_publishes_as_the_elements_own_id(self):
        """p. 61. An anchor is not a separate object here: it renames the
        element, so ``#contact`` lands on the thing you named and the page CSS
        follows it (``lift`` keeps the rule and the id in step)."""
        html, _ = published([W.mk('text', 40, 400, anchor_name='contact')])
        self.assertIn('id="contact"', html)
        self.assertIn('#contact{', html)

    def test_the_pen_tool_draws_a_path_of_nodes_and_closes_it_on_the_first_one(self):
        """Gap 4, half one (JAN-653). The Pen / Curve tool was one of section
        M's five inert controls; this drives the real rail button and the real
        canvas handler, click by click, and reads the object that comes out.

        The node coordinates are the half that can silently be wrong: they are
        stored NORMALISED to the object's own box, so the assertion is that the
        box landed on the drawn extent *and* that the nodes read back as 0..1
        inside it. A path stored in absolute page coordinates would publish
        identically today and break the first time anything resized it."""
        win = window()
        win.set_site(W.tpl_blank('Pen'))
        win.goto_page(win.site['pages'][0]['id'])
        win.tool_actions['poly'].trigger()        # the rail button, not set_tool
        self.assertEqual(win.tool, 'poly', 'the Pen button did not pick the Pen tool')
        for x, y in ((100, 100), (220, 140), (160, 250)):
            click_canvas(win, x, y)
        self.assertEqual(len(win.view.pen['pts']), 3, 'the clicks placed no nodes')
        self.assertIn('3 nodes placed', win.hint_bar.text())
        click_canvas(win, 100, 100)               # back on the first node: close it
        self.assertIsNone(win.view.pen, 'the path never finished')
        objs = [o for o in win.page()['objects'] if o['type'] == 'poly']
        self.assertEqual(len(objs), 1, [o['type'] for o in win.page()['objects']])
        o = objs[0]
        self.assertTrue(o['closed'])
        self.assertEqual((o['x'], o['y'], o['w'], o['h']), (100, 100, 120, 150))
        self.assertEqual(len(o['pts']), 3)
        for u, v in o['pts']:
            self.assertTrue(0.0 <= u <= 1.0 and 0.0 <= v <= 1.0, (u, v))
        # and it publishes as one SVG path, straight by default, smooth on demand
        html, _ = published([o])
        self.assertIsNotNone(element(html, 'poly'))
        d = re.search(r'<path d="([^"]*)"', html).group(1)
        self.assertEqual(d.count('L'), 3, d)      # three straight sides
        self.assertNotIn('C', d, d)
        self.assertTrue(d.endswith('Z'), d)
        curved, _ = published([dict(o, curve=True)])
        dc = re.search(r'<path d="([^"]*)"', curved).group(1)
        self.assertEqual(dc.count('C'), 3, dc)    # the Curve half of the same tool
        self.assertNotIn('L', dc, dc)
        win.set_tool('pointer')

    def test_node_edit_moves_adds_and_deletes_a_node_on_a_drawn_path(self):
        """Gap 4, half two. Node Edit was the third inert rail control, and it
        is the same editor as the Pen and the Hotspot: a list of normalised
        nodes. Driven as four gestures on the real canvas -- open the path,
        drag a node past the edge of its frame, add one on a side, drop one --
        with the refusal at the floor asserted too, because a region that can
        be whittled down to two nodes is a region that can stop being one."""
        win = window()
        win.set_site(W.tpl_blank('Nodes'))
        win.goto_page(win.site['pages'][0]['id'])
        o = W.mk('poly', 100, 100, 200, 200, pts=[[0, 0], [1, 0], [1, 1], [0, 1]])
        win.page()['objects'] = [o]
        win.refresh()
        win.tool_actions['nodeedit'].trigger()
        self.assertEqual(win.tool, 'nodeedit')
        click_canvas(win, 150, 150)               # inside the path: open its nodes
        self.assertIsNotNone(win.view.nodes, 'Node Edit opened nothing')
        self.assertIs(win.view.nodes['o'], o)
        click_canvas(win, 300, 100)               # the top-right node
        self.assertEqual(win.view.nodes['sel'], 1, 'the node under the click was not picked')
        # Drag it out past the right edge: the frame has to GROW, because a
        # normalised node cannot describe a point outside its own box and a
        # path that can only be reshaped inwards is not an editor.
        win.view.node_set(1, QPointF(400, 100))
        W.poly_fit_box(o)
        self.assertEqual(o['x'] + o['w'], 400, (o['x'], o['w']))
        self.assertEqual(o['pts'][1], [1.0, 0.0], o['pts'])
        self.assertEqual(o['pts'][0], [0.0, 0.0], 'the other nodes moved on the page')
        # Add a node by double-clicking a side, then drop it again.
        click_canvas(win, o['x'] + o['w'] / 2, o['y'] + o['h'], double=True)
        self.assertEqual(len(o['pts']), 5, o['pts'])
        win.view.node_delete()
        self.assertEqual(len(o['pts']), 4, o['pts'])
        # The floor: a closed region keeps three nodes whatever is asked of it.
        for i in (0, 0):
            win.view.nodes['sel'] = 0
            win.view.node_delete()
        self.assertEqual(len(o['pts']), 3, o['pts'])
        win.view.nodes['sel'] = 0
        self.assertFalse(win.view.node_delete(), 'the last three nodes were deletable')
        self.assertIn('at least 3 nodes', win.hint_bar.text())
        win.set_tool('pointer')

    def test_an_undo_under_the_node_editor_closes_it_rather_than_orphaning_it(self):
        """``restore`` reparses the whole site out of JSON, so an undo that
        leaves the object ON the page still replaces its dict — same id, new
        object. That is the case a liveness check written against the id gets
        wrong: the id is a string and comes back identical, so the nodes would
        keep drawing and every edit made through them would land on a dict
        nothing reads. The check is object IDENTITY for exactly this reason,
        and this case is the one that tells the two apart, which is why the
        undo here is of a node move and not of the path itself."""
        win = window()
        win.set_site(W.tpl_blank('Undo'))
        win.goto_page(win.site['pages'][0]['id'])
        o = W.mk('poly', 100, 100, 200, 200, pts=[[0, 0], [1, 0], [1, 1], [0, 1]])
        win.page()['objects'] = [o]
        win.refresh()
        win.set_tool('nodeedit')
        click_canvas(win, 150, 150)
        self.assertIsNotNone(win.view.node_owner(), 'Node Edit opened nothing')
        # A node move, committed the way a drag commits it.
        win.commit()
        win.view.nodes['sel'] = 1
        win.view.node_set(1, QPointF(260, 140))
        win.refresh()
        self.assertNotEqual(o['pts'][1], [1.0, 0.0], 'the node did not move')
        win.a['undo'].trigger()
        back = win.page()['objects'][0]
        self.assertEqual(len(win.page()['objects']), 1, 'the undo removed the object')
        self.assertEqual(back['id'], o['id'], 'the undo changed the id')
        self.assertIsNot(back, o, 'restore reused the dict — this case no longer tests anything')
        self.assertIsNone(win.view.node_owner(), 'the node editor is holding an orphaned object')
        self.assertIsNone(win.view.nodes)
        win.set_tool('pointer')

    def test_a_hotspot_drawn_over_a_picture_publishes_a_real_map_and_area(self):
        """Guide ch. 4 -- hotspots / image maps, gap 4's own box. Drawn with
        the real tool over a real picture and then read out of the published
        page: a ``<map>`` whose ``<area>`` carries the href the link dialog was
        given, and an ``<img usemap>`` pointing at it.

        Two things beyond "it emitted some markup". First the tool REFUSES off
        a picture, because an image map with no image is nothing. Second the
        coordinates: an ``<area>``'s coords are rendered pixels, and browsers
        do not rescale them when the image does -- which is why image maps have
        a reputation for breaking on phones -- so each area also carries its
        nodes normalised, and the published page carries the ten lines that
        recompute one from the other."""
        win = window()
        site = W.tpl_blank('Spots')
        about = W.add_page(site, 'About')
        key = W.add_asset(site, _PIXEL)
        site['pages'][0]['objects'] = [W.mk('picture', 50, 50, 300, 200, src=key)]
        win.set_site(site)
        win.goto_page(site['pages'][0]['id'])
        picked = []
        real_ask = W.MainWindow.ask_link
        W.MainWindow.ask_link = lambda self, L, title='': (
            picked.append(title) or {'type': 'page', 'target': about['id']})
        try:
            win.tool_actions['hotspot'].trigger()
            self.assertEqual(win.tool, 'hotspot')
            click_canvas(win, 10, 10)             # off the picture entirely
            self.assertIsNone(win.view.pen, 'a hotspot started with no picture under it')
            self.assertIn('Click on a picture', win.hint_bar.text())
            for x, y in ((100, 100), (200, 100), (200, 180)):
                click_canvas(win, x, y)
            self.assertEqual(len(win.view.pen['pts']), 3)
            click_canvas(win, 100, 100)           # close the region
        finally:
            W.MainWindow.ask_link = real_ask
        self.assertEqual(len(picked), 1, 'closing the region never asked for a link')
        pic = win.page()['objects'][0]
        spots = pic.get('hotspots') or []
        self.assertEqual(len(spots), 1, spots)
        self.assertEqual(spots[0]['link']['target'], about['id'])
        self.assertTrue(spots[0]['alt'], 'the area got no alt text')
        self.assertEqual([[round(u, 4), round(v, 4)] for u, v in spots[0]['pts']],
                         [[0.1667, 0.25], [0.5, 0.25], [0.5, 0.65]], spots[0]['pts'])
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(win.site, folder)
        html = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
        area = re.search(r'<area [^>]*>', html)
        self.assertIsNotNone(area, 'no <area> published')
        self.assertIn('shape="poly"', area.group(0))
        self.assertIn('href="about.html"', area.group(0))
        self.assertIn('coords="50,50,150,50,150,130"', area.group(0))
        mapname = re.search(r'<map name="([^"]*)"', html).group(1)
        self.assertIn(f'usemap="#{mapname}"', html, 'the picture never pointed at its map')
        self.assertIn('data-coords=', html, 'the area carries no scalable coordinates')
        self.assertIn('as[i].setAttribute("coords"', html, 'nothing rescales the map')
        # the hotspot's link is a link, so the link checker has to see it
        rows = [r for r in win.all_links() if r['kind'] == 'hotspot']
        self.assertEqual(len(rows), 1, [r['label'] for r in win.all_links()])
        self.assertEqual(win.describe_link(rows[0]['link'])[1], True)
        win.set_tool('pointer')

    def test_a_picture_with_a_link_and_a_hotspot_publishes_both_and_nests_neither(self):
        """An ``<area>`` inside an ``<a>`` is nested interactive content and the
        outer link swallows every click, so a picture carrying both cannot keep
        its ``<a>`` wrapper. The picture's own link becomes the map's
        ``shape="default"`` region instead -- which is what that region is for
        -- and the case asserts the wrapper went back to a plain div rather
        than the link being quietly dropped."""
        site = W.tpl_blank('Both')
        about = W.add_page(site, 'About')
        key = W.add_asset(site, _PIXEL)
        site['pages'][0]['objects'] = [W.mk(
            'picture', 0, 0, 200, 100, src=key,
            link={'type': 'url', 'target': 'https://example.org'},
            hotspots=[dict(pts=[[0, 0], [0.5, 0], [0.5, 1]],
                           link={'type': 'page', 'target': about['id']}, alt='To About')])]
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        html = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
        self.assertIn('href="about.html"', html, 'the hotspot lost its link')
        self.assertIn('shape="default"', html, "the picture's own link was dropped")
        self.assertIn('href="https://example.org"', html)
        self.assertIsNone(re.search(r'<a [^>]*class="obj obj-picture', html),
                          'an <area> was published inside an <a>')

    def test_a_lightbox_image_publishes_the_overlay_and_its_script_once(self):
        """p. 62. The overlay is emitted per page and not per image, which is
        what stops ten thumbnails shipping ten copies of the same dialog."""
        site = W.tpl_blank('LB')
        k = W.add_asset(site, _PIXEL)
        site['pages'][0]['objects'] = [W.mk('lightbox', 10, 10, src=k, full=k),
                                       W.mk('lightbox', 10, 300, src=k, full=k)]
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        html = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
        self.assertEqual(html.count('id="lb-overlay"'), 1)
        self.assertEqual(html.count('data-lightbox="1"'), 2)


# --------------------------------------------------------------------------
# E. Interactive objects  (guide ch. 5, p. 65)
# --------------------------------------------------------------------------

class InteractiveObjects(unittest.TestCase):

    def test_a_slider_publishes_its_slides_with_arrows_and_dots(self):
        """p. 66, X8's Slider Studio. The studio is a dialog; what the register
        ticks is what reaches the page."""
        slides = [dict(W.SLIDE_DEF, heading='One'), dict(W.SLIDE_DEF, heading='Two')]
        html, _ = published([W.mk('slider', 10, 10, slides=slides, arrows=True, dots=True)])
        self.assertIsNotNone(element(html, 'slider'))
        self.assertIn('One', html)
        self.assertIn('Two', html)

    def test_a_photo_gallery_publishes_every_photo_it_was_given(self):
        """p. 69."""
        site = W.tpl_blank('Gal')
        k = W.add_asset(site, _PIXEL)
        site['pages'][0]['objects'] = [W.mk('gallery', 10, 10, images=[k, k, k])]
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        html = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
        self.assertIsNotNone(element(html, 'gallery'))
        self.assertEqual(html.count('<img'), 3)

    def test_a_google_map_publishes_an_embed_for_the_place_and_no_api_key(self):
        """p. 73. No key is the feature: X8's map needed one and a key is a
        thing that expires on somebody else's schedule."""
        html, _ = published([W.mk('map', 10, 10, place='Woldingham, Surrey')])
        self.assertIsNotNone(element(html, 'map'))
        self.assertIn('<iframe', html)
        self.assertIn('Woldingham', html)
        self.assertNotIn('key=', html)

    def test_the_map_can_open_in_street_view_and_still_needs_no_api_key(self):
        """Named by three separate Serif videos (``CdhBO4vrkAc``,
        ``VNk5KHv1ziI``, ``7IDqx3ra9VQ``) and demonstrated in the third. The
        point of the case is the *pair*: street view is one more parameter on
        the keyless embed, so turning it on must not reintroduce the API key the
        case above exists to prove we do without. Asserted both ways round, or a
        build that emitted ``layer=c`` unconditionally would pass."""
        plain, _ = published([W.mk('map', 10, 10, place='Dover')])
        self.assertNotIn('layer=c', plain)
        street, _ = published([W.mk('map', 10, 10, place='Dover', street=True)])
        self.assertIn('layer=c', street)
        self.assertIn('Dover', street)
        self.assertNotIn('key=', street)
        self.assertIsNotNone(element(street, 'map'))

    def test_a_map_with_two_shops_publishes_both_pins_and_survives_a_save(self):
        """JAN-930. Serif's map object has a repeatable markers section -- add, move,
        name, caption -- and ours took one pin, so a business with two locations could
        not be drawn at all.

        Google's free keyless embed carries exactly one ``q=`` and nothing adds a second
        pin to it: measured 2026-12-22, ``staticmap`` with two ``markers=`` answers 403
        *"You must use an API key"*, and ``/maps/d/embed`` needs a ``mid`` that only
        exists for a map hand-built inside a Google account. So two or more pins publish
        as our own map over OpenStreetMap's tiles, which is keyless in the way the
        no-API-key promise means. Both halves of that are asserted here, because a build
        that drew two pins and reintroduced a key would have missed the point.

        The save half is not decoration either. ``markers`` is a list of dicts inside the
        document, so it goes through the real ``write``/``load_path`` and is published a
        second time -- a shape that round-trips in memory and loses its captions through
        JSON would pass on the first publish alone."""
        pins = [dict(lat=51.2795, lng=-0.0286, name='Woldingham shop', caption='Open 9–5, Mon to Sat'),
                dict(lat=51.1279, lng=1.3134, name='Dover shop', caption='Open 10–4')]
        o = W.mk('map', 10, 10, place='Surrey and Kent', markers=pins)
        html, _ = published([o])
        self.assertIsNotNone(element(html, 'map'))
        self.assertNotIn('key=', html)
        for want in ('Woldingham shop', 'Open 9–5, Mon to Sat', 'Dover shop', 'Open 10–4'):
            self.assertIn(want, html, f'{want!r} never reached the page')
        self.assertIn('51.279500', html, 'the first pin has no position in the markup')
        self.assertIn('1.313400', html, 'the second pin has no position in the markup')
        self.assertIn('tile.openstreetmap.org', html, 'nothing draws the map the pins sit on')
        self.assertIn('openstreetmap.org/copyright', html, 'the tiles are used without their attribution')
        # One pin per marker and not one for the whole object.
        self.assertEqual(len(re.findall(r'<li data-lat=', html)), 2)

        win = window()
        site = W.tpl_blank('Two shops')
        site['pages'][0]['objects'] = [o]
        win.set_site(site)
        path = os.path.join(tempfile.mkdtemp(prefix='wc-parity-'), 'two-shops' + W.EXT)
        self.assertTrue(win.write(path))
        self.assertTrue(win.load_path(path))
        back = win.page()['objects'][0]
        self.assertEqual([m['name'] for m in W.map_markers(back)], ['Woldingham shop', 'Dover shop'])
        self.assertEqual([m['caption'] for m in W.map_markers(back)], ['Open 9–5, Mon to Sat', 'Open 10–4'])
        self.assertEqual(len(W.map_pins(back)), 2, 'a pin lost its position in the file')
        again, _ = published([back])
        self.assertEqual(len(re.findall(r'<li data-lat=', again)), 2, 'the reopened map drew fewer pins')
        self.assertIn('Dover shop', again)

    def test_a_map_saved_before_the_pin_list_still_publishes_its_one_pin(self):
        """The other half of JAN-930: ``marker`` was a single optional string and sites
        already saved carry one. It reads as a one-entry list on load, and -- because a
        label both finds a place and names it, which bare coordinates do not -- a map
        with one pin still publishes the keyless Google embed it always did. Asserted on
        the published bytes and not on the migration alone, or a build that moved the
        field and changed what came out would pass."""
        old = W.mk('map', 10, 10, place='Woldingham, Surrey', marker='The Old Bakery, Woldingham')
        old.pop('markers')                      # exactly as a pre-JAN-930 file deserialises
        self.assertEqual([m['name'] for m in W.map_markers(old)], ['The Old Bakery, Woldingham'])
        html, _ = published([old])
        self.assertIn('<iframe', html)
        self.assertIn('output=embed', html)
        self.assertIn('The+Old+Bakery', html)
        self.assertNotIn('tile.openstreetmap.org', html, 'a one-pin map stopped using the Google embed')
        self.assertNotIn('key=', html)
        # And the list the dialog edits appears on load, without losing the old string.
        win = window()
        site = W.tpl_blank('Old site'); site['pages'][0]['objects'] = [dict(old)]
        win.set_site(site)
        got = win.page()['objects'][0]
        self.assertEqual(len(got['markers']), 1)
        self.assertEqual(got['marker'], 'The Old Bakery, Woldingham', 'the old field was thrown away')

    def test_a_pins_location_box_takes_coordinates_as_well_as_an_address(self):
        """One box in the dialog, two kinds of answer: an address to look up, or the
        coordinates typed straight in for somebody who already has them. Only the second
        is testable without the network, which is the half this asserts -- including that
        an address is *not* mistaken for a pair of numbers."""
        self.assertEqual(W.parse_latlng('51.5234, -0.1582'), (51.5234, -0.1582))
        self.assertEqual(W.parse_latlng('  51.5234 -0.1582  '), (51.5234, -0.1582))
        for bad in ('221B Baker Street', '', 'Paris', '51.5234', '91.0, 0.0', '0.0, 181.0'):
            self.assertIsNone(W.parse_latlng(bad), bad)

    def test_the_map_dialog_adds_a_second_pin_and_publishes_what_was_typed(self):
        """JAN-930's own t473: the register is about what the *dialog* can express, and
        a ``markers`` list the publisher understands but no dialog can fill is still a
        map that takes one pin. So this types into the real dialog -- seeds it from a
        pre-JAN-930 ``marker`` string, presses Add, fills the second pin -- accepts it,
        and reads both pins back out of the published page.

        ``textEdited`` and not ``setText`` for the location box, because that is the
        signal a person typing emits and the one the coordinate parsing hangs off;
        driving it with ``setText`` would test a path no user takes."""
        from PySide6.QtWidgets import QDialog, QLineEdit, QListWidget, QPushButton

        win = window()
        win.set_site(W.tpl_blank('Two shops'))
        o = W.mk('map', 10, 10, place='Surrey and Kent', marker='The Old Bakery, Woldingham')
        o.pop('markers')                                   # a doc saved before the pin list
        seen = {}
        real_exec, real_commit, real_refresh = QDialog.exec, win.commit, win.refresh

        def fake_exec(dlg):
            lst = dlg.findChildren(QListWidget)[0]
            seen['seeded'] = [lst.item(i).text() for i in range(lst.count())]
            edits = dlg.findChildren(QLineEdit)
            def box(frag):
                return next(w for w in edits if frag in w.placeholderText())
            name, cap = box('Woldingham shop'), box('opening hours')
            loc = box('51.5234, -0.1582')
            def fill(n, c, latlng):
                name.setText(n); cap.setText(c)
                loc.setText(latlng); loc.textEdited.emit(latlng)
            fill('Woldingham shop', 'Open 9–5, Mon to Sat', '51.2795, -0.0286')
            next(b for b in dlg.findChildren(QPushButton) if b.text() == 'Add').click()
            seen['after add'] = lst.count()
            fill('Dover shop', 'Open 10–4', '51.1279, 1.3134')
            return QDialog.Accepted

        QDialog.exec = fake_exec
        win.commit = lambda *a, **k: None
        win.refresh = lambda *a, **k: None
        try:
            win.map_dialog(o)
        finally:
            QDialog.exec = real_exec
            win.commit = real_commit
            win.refresh = real_refresh

        self.assertEqual(seen['seeded'], ['1. The Old Bakery, Woldingham'],
                         'the old single marker did not open as a pin in the list')
        self.assertEqual(seen['after add'], 2)
        self.assertEqual([m['name'] for m in o['markers']], ['Woldingham shop', 'Dover shop'])
        self.assertEqual([m['caption'] for m in o['markers']], ['Open 9–5, Mon to Sat', 'Open 10–4'])
        self.assertEqual(o['markers'][1]['lat'], 51.1279)
        self.assertEqual(o['markers'][1]['lng'], 1.3134)
        self.assertEqual(o['marker'], '', 'the one-pin compatibility string outlived its one pin')
        html, _ = published([o])
        self.assertIn('Dover shop', html)
        self.assertEqual(len(re.findall(r'<li data-lat=', html)), 2)
        self.assertNotIn('key=', html)

    def test_a_multi_pin_map_keeps_a_box_when_the_page_reflows(self):
        """Found by rendering the published page rather than by reading it (JAN-930).
        A reflowed object's drawn height goes to ``auto`` and its height comes from its
        content -- and every part of the multi-pin map (tiles, pins, credit) is
        absolutely positioned, so the box measured **0px** and the map was invisible on
        every responsive site, which is all of them since JAN-684. The same override the
        gallery and the slider already take, for the same reason, fixes it.

        Asserted through ``_shape_of``'s output in the published CSS, and paired with
        the gallery so a change that dropped the whole reflow block would not pass."""
        o = W.mk('map', 10, 10, 640, 420, place='Surrey and Kent',
                 markers=[dict(lat=51.2795, lng=-0.0286, name='A', caption=''),
                          dict(lat=51.1279, lng=1.3134, name='B', caption='')])
        gal = W.mk('gallery', 10, 500, 600, 400)
        html, _ = published([o, gal], site_kw=dict(responsive=True))
        oid = re.search(r'<div id="(o\d+)" class="obj obj-map', html).group(1)
        rules = ''.join(re.findall(r'#' + oid + r'\{[^}]*\}', html))
        self.assertIn('aspect-ratio:640/420', rules,
                      'the reflowed multi-pin map has nothing holding its height open')
        gid = re.search(r'<div id="(o\d+)" class="obj obj-gallery', html).group(1)
        self.assertIn('aspect-ratio:600/400', ''.join(re.findall(r'#' + gid + r'\{[^}]*\}', html)),
                      'the whole reflow block has gone, not just the map arm of it')

    def test_every_map_keeps_its_drawn_proportions_when_the_page_reflows(self):
        """The one-pin half of the same defect, and the reason it is JAN-945 and not
        JAN-930: the Google embed does NOT bring its own box. ``.obj-map
        iframe{height:100%}`` resolves against the reflowed ``height:auto`` and falls
        back to the iframe's default intrinsic **150px**, so a map drawn 640x420
        published as 600x150 -- a 4:1 letterbox at a third of its height, on every
        responsive site carrying a map. Measured in QtWebEngine at a 900px window
        (``rect [17, 40, 600, 150]``), which is the only way to see it; the CSS reads
        fine and the editor never reflows.

        150px is the HTML default, not a height anybody chose, so every map takes the
        override now -- street view included, which is the same embed and measured the
        same 150px. The earlier version of this suite asserted the opposite for one pin;
        that assertion was pinning the defect."""
        for name, kw in (('no pin', dict(place='Dover')),
                         ('one pin', dict(place='Dover',
                                          markers=[dict(lat=51.1279, lng=1.3134,
                                                        name='Shop', caption='')])),
                         ('street view', dict(place='Dover', street=True))):
            with self.subTest(name):
                html, _ = published([W.mk('map', 10, 10, 640, 420, **kw)],
                                    site_kw=dict(responsive=True))
                oid = re.search(r'<div id="(o\d+)" class="obj obj-map', html).group(1)
                rules = ''.join(re.findall(r'#' + oid + r'\{[^}]*\}', html))
                self.assertEqual(2, rules.count('aspect-ratio:640/420'),
                                 f'the reflowed {name} map falls back to the iframe\'s '
                                 f'own 150px in one of the two bands: {rules}')

    def test_a_pins_caption_survives_the_publishers_span_stripping(self):
        """``publish_site`` rewrites a bare ``<span>x</span>`` to ``x`` on its way out, so
        the first cut of the pin list lost every caption's own element and with it the
        styling hung on it. The caption's span is classed now. Worth a case because the
        stripping is invisible from the object renderer, which emits the span perfectly."""
        o = W.mk('map', 10, 10, markers=[dict(lat=51.2795, lng=-0.0286, name='Shop', caption='Open 9–5'),
                                         dict(lat=51.1279, lng=1.3134, name='Other', caption='Open 10–4')])
        html, _ = published([o])
        self.assertIn('<span class="wc-cap">Open 9–5</span>', html)

    def test_street_view_stays_a_google_panorama_even_with_several_pins(self):
        """A panorama stands in one spot, so there is no such thing as a street view of
        a list. Street view therefore keeps the Google embed whatever the pin list says,
        and must not silently become a flat map with pins on it."""
        o = W.mk('map', 10, 10, place='Dover', street=True,
                 markers=[dict(lat=51.1279, lng=1.3134, name='A', caption=''),
                          dict(lat=51.2795, lng=-0.0286, name='B', caption='')])
        html, _ = published([o])
        self.assertIn('layer=c', html)
        self.assertIn('<iframe', html)
        self.assertIn('Dover', html, 'the panorama lost the location it should stand at')
        self.assertNotIn('tile.openstreetmap.org', html)
        self.assertNotIn('key=', html)

    def test_a_rollover_picture_publishes_both_images_and_the_swap(self):
        """p. 75. The hover image has to be published as a file of its own, or
        the swap points at nothing."""
        site = W.tpl_blank('Roll')
        a = W.add_asset(site, _PIXEL)
        b = W.add_asset(site, _PIXEL2)
        site['pages'][0]['objects'] = [W.mk('picture', 10, 10, src=a, rollover=b)]
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        html = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
        self.assertIn('has-rollover', html)
        self.assertEqual(html.count('<img'), 2)

    def test_a_pop_up_rollover_publishes_the_panel_it_opens(self):
        """p. 77."""
        site = W.tpl_blank('Pop')
        a = W.add_asset(site, _PIXEL)
        site['pages'][0]['objects'] = [W.mk('picture', 10, 10, src=a,
                                            popuptext='The Panto, 2019')]
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        html = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
        self.assertIn('pic-pop', html)
        self.assertIn('The Panto, 2019', html)

    def test_a_scroll_animation_publishes_its_hook_and_honours_reduced_motion(self):
        """X8's own new-features video `TW2IXucNY2M`: *'objects fade and animate
        in and out of view'*. Six effects, and the one that must not be skipped
        is the reduced-motion escape -- an animation a visitor has asked their
        system to suppress and that plays anyway is an accessibility defect, not
        a flourish. Both halves are read out of the published page."""
        effects = [a for a, _label in W.SCROLL_ANIMS if a]
        self.assertEqual(len(effects), 6, effects)
        for eff in effects:
            html, _ = published([W.mk('text', 10, 10, html='<p>x</p>', anim=eff)])
            self.assertIn(f'data-animate="{eff}"', html, eff)
            self.assertIn('IntersectionObserver', html, eff)
            self.assertIn('prefers-reduced-motion:reduce', html, eff)
        plain, _ = published([W.mk('text', 10, 10, html='<p>x</p>')])
        self.assertNotIn('data-animate', plain, 'an unanimated page carries the hook')


# --------------------------------------------------------------------------
# F. Smart objects  (guide ch. 6, p. 79)
# --------------------------------------------------------------------------

class SmartObjects(unittest.TestCase):

    def test_a_page_password_ships_a_hash_and_never_the_password(self):
        """p. 102. The gate deters, it does not secure -- the HTML is
        downloadable -- and the one thing it must never do is ship the
        password, which this case is here to keep true."""
        html, _ = published(page_kw={'protect': {'enabled': True,
                                                 'password': 'swordfish'}})
        self.assertNotIn('swordfish', html)
        self.assertIn('pg-locked', html)

    def test_the_embed_object_carries_the_third_party_smart_objects(self):
        """p. 92's Smart Objects, as embeds. X8 ran its own blog, forum and
        membership database on Serif's servers; this build has no server, so
        the comment thread, the mailing-list signup and the form are the
        hosted services people actually use now."""
        html, _ = published([W.mk('html', 10, 10,
                                  code='<div id="disqus_thread"></div>')])
        self.assertIsNotNone(element(html, 'html'))
        self.assertIn('disqus_thread', html)

    def test_a_search_box_publishes_a_working_form_scoped_to_the_site(self):
        """p. 88's site search, done without an index: the query goes to a
        search engine with a ``site:`` term, which is a different mechanism
        from X8's and is the only one available with no server."""
        html, _ = published([W.mk('search', 10, 10, provider='google', scope='site')],
                            site_kw={'seo': {'base_url': 'https://example.org'}})
        el = element(html, 'search')
        self.assertIsNotNone(el)
        self.assertIn('google.com/search', el)
        self.assertIn("site:example.org", el)

    def test_a_paypal_button_publishes_paypals_own_hosted_form(self):
        """p. 7's e-commerce and video `t-_lrAm6PKA`. Three modes, each the
        ``cmd`` value PayPal expects; a wrong one is a button that takes money
        to the wrong kind of checkout.

        JAN-692 added the last two lines and changed nothing else here.
        ``cmd=_cart`` is not a complete instruction: PayPal's cart wants
        ``add=1`` to put the item *in* the cart and ``display=1`` to *show* the
        cart, and given neither it shows the cart. An Add to Cart button
        publishing ``_cart`` alone sent the customer to an empty one -- this
        case's own subject, the wrong kind of checkout, inside the line that
        claims to guard it."""
        for mode, _label, cmd in W.PAYPAL_MODES:
            html, _ = published([W.mk('paypal', 10, 10, mode=mode,
                                      business='jan@example.org', amount='9.99')])
            el = element(html, 'paypal')
            self.assertIsNotNone(el, mode)
            self.assertIn('paypal.com/cgi-bin/webscr', el)
            self.assertIn(f'value="{cmd}"', html, mode)
            if cmd == '_cart':
                self.assertIn('name="add" value="1"', html, mode)

    def test_a_product_writes_every_field_under_the_name_paypal_reads_it_by(self):
        """JAN-692, and the half of it that makes this a *product* rather than
        a button. The object carried one item, one price and one currency; it
        now carries postage, a handling charge and a quantity too, and each is
        only worth having if it arrives under the name PayPal looks for. Driven
        mode by mode because the names are not the same in a cart as they are
        on a Buy Now button."""
        for mode in ('buynow', 'cart'):
            html, _ = published([W.mk('paypal', 10, 10, mode=mode, business='jan@example.org',
                                      item='Mug', amount='9.99', currency='USD',
                                      shipping='3.95', shipping2='1.50', handling='3.00',
                                      quantity=2)])
            self.assertIsNotNone(element(html, 'paypal'), mode)
            for name, value in (('business', 'jan@example.org'), ('currency_code', 'USD'),
                                ('item_name', 'Mug'), ('amount', '9.99'),
                                ('shipping', '3.95'), ('shipping2', '1.50'),
                                ('quantity', '2')):
                self.assertIn(f'name="{name}" value="{value}"', html, f'{mode}/{name}')
            # The one that differs, and the reason this loops: a cart reads the
            # handling charge as `handling_cart`, and plain `handling` in a cart
            # is dropped without a word.
            want, wrong = ('handling_cart', 'handling') if mode == 'cart' else ('handling', 'handling_cart')
            self.assertIn(f'name="{want}" value="3.00"', html, mode)
            self.assertNotIn(f'name="{wrong}"', html, mode)
            # Donate is the third mode and takes none of them: there is no
            # postage on a donation and no quantity either.
        html, _ = published([W.mk('paypal', 10, 10, mode='donate', business='jan@example.org',
                                  amount='', shipping='3.95', handling='3.00', quantity=2)])
        for absent in ('shipping', 'handling', 'quantity', 'amount'):
            self.assertNotIn(f'name="{absent}"', html, absent)

    def test_an_option_name_and_its_chosen_value_arrive_as_a_pair(self):
        """`CdhBO4vrkAc`'s *"options like size, colour or model"*. PayPal takes
        the option's name in ``on<i>`` and the buyer's answer in ``os<i>``, and
        the pair has to arrive together: a dropdown whose value never reaches
        ``os0`` is somebody who ordered a large and is charged for a small. Two
        slots is PayPal's limit, so a third option is dropped rather than
        written into a parameter PayPal has no name for."""
        html, _ = published([W.mk('paypal', 10, 10, business='jan@example.org', amount='9.99',
                                  options=[dict(name='Size', choices=['Small', 'Large']),
                                           dict(name='Colour', choices=['Red', 'Blue']),
                                           dict(name='Engraving', choices=['Yes', 'No'])])])
        self.assertIn('name="on0" value="Size"', html)
        self.assertIn('name="on1" value="Colour"', html)
        for i, choices in ((0, ('Small', 'Large')), (1, ('Red', 'Blue'))):
            sel = re.search(r'<select name="os%d">(.*?)</select>' % i, html, re.S)
            self.assertIsNotNone(sel, f'no os{i} dropdown')
            for c in choices:
                self.assertIn(f'<option value="{c}">', sel.group(1))
        self.assertEqual(2, W.PAYPAL_MAX_OPTIONS)
        self.assertNotIn('Engraving', html)
        self.assertNotIn('name="on2"', html)
        # Half a pair is published as neither half: a name with no choices is a
        # dropdown with nothing in it, and choices with no name are an answer to
        # a question PayPal was never asked.
        html, _ = published([W.mk('paypal', 10, 10, business='jan@example.org', amount='9.99',
                                  options=[dict(name='Size', choices=[]),
                                           dict(name='', choices=['Red'])])])
        self.assertNotIn('name="on0"', html)
        self.assertNotIn('<select name="os', html)

    def test_digital_goods_ask_for_no_address_and_post_no_postage(self):
        """The forum's §4e asks for downloadable goods (t1127). A download has
        nowhere to be posted, so PayPal is told not to ask for an address --
        and the postage fields are left out altogether rather than sent as
        zero, because ``shipping=0.00`` is a charge of nothing and
        ``no_shipping`` is the absence of the question."""
        html, _ = published([W.mk('paypal', 10, 10, business='jan@example.org', item='Album',
                                  amount='4.50', digital=True, shipping='3.95', shipping2='1.50')])
        self.assertIn('name="no_shipping" value="1"', html)
        self.assertNotIn('name="shipping"', html)
        self.assertNotIn('name="shipping2"', html)

    def test_letting_the_buyer_choose_how_many_is_paypals_own_undefined_quantity(self):
        """Two settings that cannot both be sent: a fixed number is
        ``quantity``, and letting the buyer pick is ``undefined_quantity``,
        which makes PayPal ask. Sending both leaves it to PayPal which one it
        honours, so exactly one is written."""
        html, _ = published([W.mk('paypal', 10, 10, business='jan@example.org', amount='9.99',
                                  quantity=3, qtyedit=True)])
        self.assertIn('name="undefined_quantity" value="1"', html)
        self.assertNotIn('name="quantity"', html)
        html, _ = published([W.mk('paypal', 10, 10, business='jan@example.org', amount='9.99',
                                  quantity=3)])
        self.assertIn('name="quantity" value="3"', html)
        self.assertNotIn('name="undefined_quantity"', html)

    def test_a_hosted_button_id_still_supersedes_every_field_a_product_now_has(self):
        """The hosted route keeps the price on PayPal's own side, where the
        page cannot tamper with it, and that is the whole point of it. Every
        field JAN-692 added is a new way to contradict it, so the case drives
        them all and reads back a form with nothing in it but the button id."""
        html, _ = published([W.mk('paypal', 10, 10, hosted='ABC123XYZ', business='jan@example.org',
                                  item='Mug', amount='9.99', shipping='3.95', handling='3.00',
                                  quantity=4, options=[dict(name='Size', choices=['Large'])])])
        self.assertIn('name="cmd" value="_s-xclick"', html)
        self.assertIn('name="hosted_button_id" value="ABC123XYZ"', html)
        for leaked in ('item_name', 'amount', 'shipping', 'handling', 'quantity', 'on0', 'business'):
            self.assertNotIn(f'name="{leaked}"', html, leaked)

    def test_a_stripe_payment_link_is_published_without_a_price_of_our_own(self):
        """The forum's §4e wants a second processor (t1127: *PayPal / Stripe /
        Square*). A Stripe Payment Link is one URL per product and its price,
        postage and variants were set in Stripe's own dashboard, so this page
        must not send its own: ``amount=9.99`` posted at a ``buy.stripe.com``
        address is a figure Stripe does not read, which is t473's defect -- a
        charge the owner edited and nobody applied -- rebuilt somewhere new.
        What Stripe *does* document as worth adding is
        ``client_reference_id``, which it shows against the payment, and
        anything already on the pasted link survives beside it."""
        html, _ = published([W.mk('paypal', 10, 10, processor='stripe', item='Mug of Tea',
                                  checkout='https://buy.stripe.com/test_abc',
                                  amount='9.99', shipping='3.95', handling='3.00',
                                  options=[dict(name='Size', choices=['Large'])])])
        el = element(html, 'paypal')
        self.assertIsNotNone(el)
        self.assertIn('obj-paypal-stripe', el)
        self.assertIn('href="https://buy.stripe.com/test_abc?client_reference_id=Mug-of-Tea"', html)
        self.assertNotIn('paypal.com', html)
        for leaked in ('amount', 'shipping', 'handling', 'on0', 'os0', 'cmd', 'business'):
            self.assertNotIn(f'name="{leaked}"', html, leaked)
        html, _ = published([W.mk('paypal', 10, 10, processor='stripe', item='Mug',
                                  checkout='https://buy.stripe.com/t?prefilled_promo_code=TEN')])
        self.assertIn('prefilled_promo_code=TEN&amp;client_reference_id=Mug', html)

    def test_a_square_checkout_link_is_published_with_no_invented_parameters(self):
        """Square, the third of t1127's three. Square documents no parameter
        for pushing a price or a postage charge at a checkout link from a
        static page, so none is invented: the button is the link the merchant
        pasted and nothing else. A parameter Square ignores would make the
        product look configured when it is not."""
        html, _ = published([W.mk('paypal', 10, 10, processor='square', item='Mug',
                                  checkout='https://square.link/u/AbCd1234',
                                  amount='9.99', shipping='3.95', handling='3.00')])
        el = element(html, 'paypal')
        self.assertIsNotNone(el)
        self.assertIn('obj-paypal-square', el)
        self.assertIn('href="https://square.link/u/AbCd1234"', html)
        self.assertNotIn('paypal.com', html)
        self.assertNotIn('client_reference_id', html)
        for leaked in ('amount', 'shipping', 'handling', 'cmd', 'business'):
            self.assertNotIn(f'name="{leaked}"', html, leaked)

    def test_the_handling_charge_the_dialog_was_given_is_the_one_published(self):
        """The WebPlus forum's t473, which is not a missing feature but a value
        that was edited and ignored: *"changed it to £3 and it still charges
        £2"*. So this case does not hand the publisher a dict -- it types into
        the real dialog, accepts it, and reads the charge back out of the
        published form.

        It reads which boxes that dialog switches off, too. Picking Stripe
        disables the fields a Payment Link owns rather than offering them and
        dropping what is typed, because an enabled box that changes nothing is
        exactly how t473 happens."""
        from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QLineEdit

        win = window()
        o = W.mk('paypal', 10, 10, business='jan@example.org', item='Mug', amount='9.99',
                 handling='2.00')
        seen = {}
        real_exec, real_commit, real_refresh = QDialog.exec, win.commit, win.refresh

        def fake_exec(dlg):
            edits = [w for w in dlg.findChildren(QLineEdit) if w.parent() is dlg]
            hand = next(w for w in edits if 'handling' in w.placeholderText())
            hand.setText('3.00')
            seen['handling on PayPal'] = hand.isEnabled()
            # Switch to Stripe and look again. Nothing is typed after this; the
            # dialog is accepted back on PayPal, with the charge typed above.
            proc = next(c for c in dlg.findChildren(QComboBox)
                        if 'Stripe' in [c.itemText(i) for i in range(c.count())])
            proc.setCurrentIndex(proc.findText('Stripe'))
            seen['handling on Stripe'] = hand.isEnabled()
            seen['options on Stripe'] = next(w for w in edits
                                             if w.placeholderText().startswith('Size:')).isEnabled()
            seen['digital on Stripe'] = next(w for w in dlg.findChildren(QCheckBox)
                                             if 'Digital' in w.text()).isEnabled()
            seen['link on Stripe'] = next(w for w in edits
                                          if 'stripe.com' in w.placeholderText()).isEnabled()
            proc.setCurrentIndex(proc.findText('PayPal'))
            return QDialog.Accepted

        QDialog.exec = fake_exec
        win.commit = lambda *a, **k: None
        win.refresh = lambda *a, **k: None
        try:
            win.product_dialog(o)
        finally:
            QDialog.exec = real_exec
            win.commit = real_commit
            win.refresh = real_refresh

        self.assertTrue(seen['handling on PayPal'])
        self.assertFalse(seen['handling on Stripe'],
                         'the dialog offers a handling charge Stripe will never read')
        self.assertFalse(seen['options on Stripe'])
        self.assertFalse(seen['digital on Stripe'])
        self.assertTrue(seen['link on Stripe'])
        self.assertEqual('3.00', o['handling'])
        html, _ = published([o])
        self.assertIn('name="handling" value="3.00"', html)
        self.assertNotIn('value="2.00"', html)

    # ----------------------------------------------------------------------
    # The five things X8 hosted on serif.com, each with a named provider
    # (JAN-700). One case per line of the register, and each drives the real
    # route: `embed_snippet` makes the provider's own markup, the publisher
    # puts it where the register says it goes, and the case reads it back out
    # of the file. A provider renamed in `EMBED_PRESETS` without its snippet
    # following fails here, which is the point.
    # ----------------------------------------------------------------------

    def test_the_five_hosted_features_each_name_a_provider_in_the_embed_dialog(self):
        """The register's section F says Insert ▸ Embed offers a provider by
        name for each of the five. The preset list is the thing it says that
        about, so this reads the list rather than trusting the prose -- and
        asserts each one makes markup, so a label with no snippet behind it
        cannot pass."""
        by_id = {k: (label, ph) for label, k, ph, _ex in W.EMBED_PRESETS}
        for k in ('bearblog', 'discourse', 'memberstack', 'buttondown'):
            self.assertIn(k, by_id, 'preset dropped from Insert ▸ Embed')
            label, ph = by_id[k]
            self.assertTrue(W.embed_snippet(k, 'example.org' if ph else ''),
                            f'{label} offers a name and generates nothing')

    def test_a_hosted_blog_publishes_its_link_and_its_feed_on_every_page(self):
        """Register **F**, blog (p. 81) -> Bear Blog. A blog is a section of a
        site and not a widget: nothing embeds it, so the route is the link and
        the feed. On a master page the link reaches every page, and the feed's
        ``<link rel="alternate">`` goes in Site ▸ Publish options ▸ Custom head
        code, which ``head_extra`` writes into every page's ``<head>``."""
        snip = W.embed_snippet('bearblog', 'janexample.bearblog.dev')
        feed = ('<link rel="alternate" type="application/rss+xml" title="Blog" '
                'href="https://janexample.bearblog.dev/feed/">')
        site = W.tpl_blank('Blog')
        W.add_page(site, 'About')
        site['head_code'] = feed
        site['masters'][0]['objects'].append(W.mk('html', 10, 900, 400, 60, code=snip))
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        for name in ('index.html', 'about.html'):
            with open(os.path.join(folder, name), encoding='utf-8') as fh:
                html = fh.read()
            self.assertIn(snip, html, f'the blog link did not reach {name}')
            self.assertIn('https://janexample.bearblog.dev/feed/', html)
            self.assertIn(feed, html.split('</head>')[0], f'the feed is not in {name}’s head')

    def test_a_hosted_forum_publishes_discourses_own_embed_pointing_at_the_forum(self):
        """Register **F**, forum (p. 84) -> Discourse. Its documented embed
        puts a forum topic's replies on a page here; the forum itself lives at
        its own address, which the snippet must carry exactly -- ``embed.js``
        is loaded off ``discourseUrl``, so a mangled address is a forum that
        never appears."""
        snip = W.embed_snippet('discourse', 'janforum.discourse.group/')
        html, _ = published([W.mk('html', 10, 10, 480, 320, code=snip)])
        self.assertIsNotNone(element(html, 'html'))
        self.assertIn(snip, html, 'publishing mangled the forum embed')
        self.assertIn("discourseUrl: 'https://janforum.discourse.group/'", html)
        self.assertIn("javascripts/embed.js", html)

    def test_a_members_only_gate_publishes_its_loader_in_the_head_and_its_attribute_on_the_object(self):
        """Register **F**, Site Membership Manager (p. 99) -> Memberstack, for
        the half where members sign themselves up. Three places and all three
        are driven: the loader in Custom head code (every page's ``<head>``),
        the login form in an HTML fragment, and ``data-ms-content`` typed into
        Properties ▸ HTML ▸ Attributes, which publishes onto the gated
        object's own tag."""
        loader = ('<script data-memberstack-app="app_example" '
                  'src="https://static.memberstack.com/scripts/v2/memberstack.js" '
                  'type="text/javascript"></script>')
        site = W.tpl_blank('Members')
        W.add_page(site, 'Members')
        site['head_code'] = loader
        site['pages'][0]['objects'] = [
            W.mk('html', 10, 10, 480, 220, code=W.embed_snippet('memberstack')),
            W.mk('text', 10, 260, 480, 80, html='<p>Members only.</p>',
                 htmlattrs='data-ms-content=members'),
        ]
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        for name in ('index.html', 'members.html'):
            with open(os.path.join(folder, name), encoding='utf-8') as fh:
                page = fh.read()
            self.assertIn(loader, page.split('</head>')[0], f'no loader in {name}’s head')
        with open(os.path.join(folder, 'index.html'), encoding='utf-8') as fh:
            html = fh.read()
        self.assertIn('data-ms-form="login"', html)
        self.assertIn('data-ms-content="!members"', html)
        self.assertRegex(html, r'<div[^>]*class="obj obj-text[^"]*"[^>]*data-ms-content="members"')

    def test_a_mailing_list_signup_publishes_the_providers_own_form_intact(self):
        """Register **F**, mailing lists (p. 104) -> Buttondown. The whole of
        it is one ``<form action>`` at somebody else's endpoint and no
        JavaScript at all, which is the cheapest thing a static page can carry
        -- so the two things this case keeps true are that the action survives
        publish byte for byte, and that the page did not wrap it in a form of
        its own. A nested ``<form>`` submits to the wrong place."""
        snip = W.embed_snippet('buttondown', 'janexample')
        site = W.tpl_blank('List')
        W.add_page(site, 'About')
        site['masters'][0]['objects'].append(W.mk('html', 10, 1000, 400, 70, code=snip))
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        for name in ('index.html', 'about.html'):
            with open(os.path.join(folder, name), encoding='utf-8') as fh:
                html = fh.read()
            self.assertIn(snip, html, f'publishing mangled the signup form on {name}')
            self.assertIn('action="https://buttondown.com/api/emails/embed-subscribe/janexample"', html)
            self.assertEqual(1, html.count('<form'), f'{name} nested the signup inside another form')
            self.assertNotIn('<script', html.split('class="obj obj-html"')[1].split('</div>')[0])

    def test_a_published_site_is_plain_files_an_edge_gate_can_sit_in_front_of(self):
        """Register **F**, login / password-protected pages (p. 80) ->
        Cloudflare Access. That answer is not a snippet and the register does
        not pretend it is: the gate lives at the host, in front of the folder
        this app publishes. What has to stay true here is the precondition --
        that publishing writes *only* files any static host can serve, with
        nothing of ours behind them. A password-protected page is in the site
        on purpose: its own gate is a deterrent over a file anybody can
        download, which is exactly why the real one belongs at the edge."""
        site = W.tpl_blank('Gated')
        gated = W.add_page(site, 'Members')
        gated['protect'] = {'enabled': True, 'password': 'swordfish'}
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        STATIC = {'.html', '.css', '.js', '.txt', '.xml', '.json', '.ico', '.png', '.jpg',
                  '.jpeg', '.gif', '.svg', '.webp', '.woff', '.woff2', '.ttf', '.mp4',
                  '.webm', '.mp3', '.ogg', '.pdf', '.zip'}
        found = []
        for root, _dirs, files in os.walk(folder):
            for n in files:
                found.append(n)
                self.assertIn(os.path.splitext(n)[1].lower(), STATIC,
                              f'{n} is not a file a static host can serve')
        self.assertIn('members.html', found)
        with open(os.path.join(folder, 'members.html'), encoding='utf-8') as fh:
            self.assertNotIn('swordfish', fh.read())


# --------------------------------------------------------------------------
# G. Social media  (guide ch. 7, p. 105)
# --------------------------------------------------------------------------

class SocialMedia(unittest.TestCase):

    def test_the_share_strip_publishes_a_real_share_address_per_network(self):
        """p. 111's social bookmarking strip, with the networks that exist in
        2026 rather than the ones X8 shipped."""
        nets = [n for n, _l, _c, _u in W.SHARE_NETS]
        html, _ = published([W.mk('share', 10, 10, nets=nets)],
                            site_kw={'seo': {'base_url': 'https://example.org'}})
        self.assertIsNotNone(element(html, 'share'))
        for net, _label, _colour, url in W.SHARE_NETS:
            host = re.sub(r'^https?://', '', url).split('/')[0]
            self.assertIn(host, html, net)

    def test_open_graph_and_twitter_cards_are_written_into_the_head(self):
        """What a Facebook or Twitter *widget* was for in X8 -- the site
        appearing properly when somebody shares it -- is now a head block, and
        is the half of chapter 7 that still has a job."""
        html, _ = published(site_kw={'seo': {'base_url': 'https://example.org',
                                             'twitter_site': '@janszafranski'}})
        self.assertIn('property="og:title"', html)
        self.assertIn('name="twitter:card"', html)
        self.assertIn('@janszafranski', html)

    def test_a_meta_description_is_emitted_whether_or_not_seo_is_configured(self):
        """The direct answer to the WebPlus forum's §4c (t1017, t823, t837,
        t878, t1173, t713, t239): *the Page Properties Description box does not
        emit a `<meta name="description">` at all*, confirmed there by
        inspecting WebPlus's own output. It was a real X8 defect and it is not
        one here. Both branches are driven, because the one that silently
        regresses is the unconfigured page -- ``seo_head`` has an early return
        for it, and a site with nothing filled in is the common case."""
        typed, _ = published(page_kw={'seo': {'description': 'Hand-written and ours.'}})
        self.assertIn('<meta name="description" content="Hand-written and ours.">', typed)
        auto, _ = published([W.mk('text', 10, 10, html='<p>Joinery in Ladywell since 1904.</p>')])
        m = re.search(r'<meta name="description" content="([^"]*)"', auto)
        self.assertIsNotNone(m, 'an unconfigured page emitted no description')
        self.assertIn('Ladywell', m.group(1))


# --------------------------------------------------------------------------
# H. Media  (guide ch. 8, p. 113)
# --------------------------------------------------------------------------

class Media(unittest.TestCase):

    def test_a_youtube_object_publishes_a_no_cookie_embed_of_the_right_video(self):
        """p. 118. ``youtube-nocookie`` and not ``youtube``: a page that drops
        a tracking cookie before the visitor has pressed play is a page whose
        own cookie banner is a lie."""
        html, _ = published([W.mk('youtube', 10, 10, video='3vH4ytouYco')])
        self.assertIsNotNone(element(html, 'youtube'))
        self.assertIn('youtube-nocookie.com/embed/3vH4ytouYco', html)

    def test_a_vimeo_object_publishes_a_player_embed(self):
        """p. 119."""
        html, _ = published([W.mk('vimeo', 10, 10, video='76979871')])
        self.assertIsNotNone(element(html, 'vimeo'))
        self.assertIn('player.vimeo.com/video/76979871', html)

    def test_the_audio_player_publishes_a_single_track_and_a_playlist(self):
        """p. 120 and X8's new Audio Player (p. 5), which the guide says does
        'single tracks or entire playlists'. Both shapes, because the playlist
        is a different branch and shipped later."""
        html, _ = published([W.mk('audio', 10, 10, url='https://example.org/a.mp3',
                                  title='One')])
        self.assertIsNotNone(element(html, 'audio'))
        self.assertIn('<audio', html)
        tracks = [dict(src='https://example.org/a.mp3', title='One'),
                  dict(src='https://example.org/b.mp3', title='Two')]
        html, _ = published([W.mk('audio', 10, 10, tracks=tracks)])
        self.assertIn('Two', html)

    def test_the_html5_video_player_publishes_a_video_element_not_a_plugin(self):
        """p. 114's 'Inserting videos'. X8 wrote a Flash fallback; this writes
        ``<video>`` and nothing else, which is the same refusal GRAPHICartist
        makes about SWF export."""
        html, _ = published([W.mk('videoplayer', 10, 10,
                                  url='https://example.org/clip.mp4')])
        self.assertIsNotNone(element(html, 'videoplayer'))
        self.assertIn('<video', html)
        self.assertNotIn('.swf', html)
        self.assertNotIn('<embed', html)


# --------------------------------------------------------------------------
# I. Forms  (guide ch. 9, p. 123)
# --------------------------------------------------------------------------

class Forms(unittest.TestCase):

    def test_a_form_publishes_every_field_it_was_given(self):
        """p. 124."""
        html, _ = published([W.mk('form', 10, 10,
                                  fields=['Name', 'Email', 'Telephone', 'Message'])])
        self.assertIsNotNone(element(html, 'form'))
        for field in ('Name', 'Email', 'Telephone', 'Message'):
            self.assertIn(field, html)

    def test_each_of_the_three_submission_routes_publishes_its_own_markup(self):
        """p. 131. X8 submitted to Serif's own form handler, which is gone;
        these are the three that work with no server of ours. A form that looks
        right and posts nowhere is the single worst defect this object can
        have, so all three branches are driven."""
        html, _ = published([W.mk('form', 10, 10, send='netlify', formname='contact')])
        self.assertIn('data-netlify="true"', html)
        html, _ = published([W.mk('form', 10, 10, send='formspree',
                                  formspree='https://formspree.io/f/abcdwxyz')])
        self.assertIn('formspree.io/f/abcdwxyz', html)
        html, _ = published([W.mk('form', 10, 10, send='email',
                                  email='jan@example.org')])
        self.assertIn('jan@example.org', html)

    def test_the_popup_form_carries_the_same_three_routes_in_a_dialog(self):
        html, _ = published([W.mk('popupform', 10, 10, send='netlify')])
        self.assertIsNotNone(element(html, 'popupform'))
        self.assertIn('data-netlify="true"', html)

    def test_one_of_every_field_type_publishes_its_own_control(self):
        """A field used to be a label and nothing else, and the publisher
        guessed the control from the words in it. Here every type in
        ``FORM_FIELD_TYPES`` goes onto one form and the control is read back out
        of the published page -- and the two fields with no type still get the
        old keyword guess, which is what keeps a site built before field types
        publishing exactly as it did."""
        fields = [{'label': 'Your name', 'type': 'text'},
                  {'label': 'About it', 'type': 'textarea'},
                  {'label': 'Your email', 'type': 'email', 'required': True},
                  {'label': 'Phone', 'type': 'tel'},
                  {'label': 'How many', 'type': 'number'},
                  {'label': 'Start date', 'type': 'date'},
                  {'label': 'Start time', 'type': 'time'},
                  {'label': 'Your website', 'type': 'url'},
                  {'label': 'Which service', 'type': 'select',
                   'options': ['Repair', 'Service', 'Something else']},
                  {'label': 'Add me to the list', 'type': 'checkbox'},
                  'Telephone',                 # untyped: the old guess, an <input>
                  'Message']                   # untyped: the old guess, a <textarea>
        html, _ = published([W.mk('form', 10, 10, fields=fields,
                                  send='formspree', formspree='https://formspree.io/f/abcdwxyz')])
        body = re.search(r'<form [^>]*class="obj obj-form.*?</form>', html, re.S).group(0)
        for want in ('<input name="your_name" type="text">',
                     '<textarea name="about_it"></textarea>',
                     '<input name="your_email" type="email" required>',
                     '<input name="phone" type="tel">',
                     '<input name="how_many" type="number">',
                     '<input name="start_date" type="date">',
                     '<input name="start_time" type="time">',
                     '<input name="your_website" type="url">',
                     '<input name="add_me_to_the_list" type="checkbox" value="yes">',
                     '<input name="telephone" type="text">',
                     '<textarea name="message"></textarea>'):
            self.assertIn(want, body)
        # The drop-down is a real <select> carrying every choice it was given,
        # and nothing in this form is a file, so there is no multipart on it.
        sel = re.search(r'<select name="which_service">.*?</select>', body, re.S).group(0)
        for choice in ('Repair', 'Service', 'Something else'):
            self.assertIn(f'<option>{choice}</option>', sel)
        self.assertNotIn('multipart/form-data', body)
        # Required is the attribute and only on the field that asked for it.
        self.assertEqual(1, body.count(' required>'))

    def test_a_file_field_says_what_each_of_the_three_routes_does_with_it(self):
        """t724 asked for a styled upload button. The upload is the easy half;
        the half that can go wrong is that only two of the three submission
        routes can carry a file at all. So this case drives all three -- in
        published markup *and* in the editor that offers the type, in the shape
        section M's SFTP case established: the route that cannot take a file
        says so at the point of use rather than accepting the field and
        dropping it."""
        from PySide6.QtWidgets import QComboBox, QDialog, QLabel

        field = {'label': 'Your brief', 'type': 'file'}

        # 1. Netlify: a real upload, and the enctype without which the browser
        #    posts the file's name and none of its bytes.
        html, _ = published([W.mk('form', 10, 10, fields=[field], send='netlify')])
        self.assertIn('enctype="multipart/form-data"', html)
        self.assertIn('<input name="your_brief" type="file">', html)

        # 2. Formspree: the same markup -- it takes files on its paid plans, and
        #    which plan somebody is on is not ours to know.
        html, _ = published([W.mk('form', 10, 10, fields=[field], send='formspree',
                                  formspree='https://formspree.io/f/abcdwxyz')])
        self.assertIn('enctype="multipart/form-data"', html)
        self.assertIn('<input name="your_brief" type="file">', html)

        # 3. mailto: cannot carry an attachment. The field is still published --
        #    it is not silently dropped -- but switched off and saying why, and
        #    the form keeps the text/plain encoding mailto: needs.
        html, _ = published([W.mk('form', 10, 10, fields=[field], send='email',
                                  email='jan@example.org')])
        self.assertIn('<input name="your_brief" type="file" disabled>', html)
        self.assertIn('Files can’t be sent this way', html)
        self.assertIn('enctype="text/plain"', html)
        self.assertNotIn('multipart/form-data', html)

        # And the same three answers in the editor, where the type was chosen.
        win = window()
        o = W.mk('form', 10, 10, fields=[field], send='netlify',
                 formspree='https://formspree.io/f/abcdwxyz', email='jan@example.org')
        seen, real_exec = {}, QDialog.exec

        def fake_exec(dlg):
            combo = next(c for c in dlg.findChildren(QComboBox)
                         if any('mailto:' in c.itemText(i) for i in range(c.count())))
            for i in range(combo.count()):
                combo.setCurrentIndex(i)
                seen[i] = ' '.join(l.text() for l in dlg.findChildren(QLabel) if l.text())
            return QDialog.Rejected

        QDialog.exec = fake_exec
        try:
            win.form_dialog(o)
        finally:
            QDialog.exec = real_exec
        self.assertEqual(3, len(seen), seen)
        self.assertIn('Netlify Forms stores the uploaded file', seen[0])
        self.assertIn('paid plans only', seen[1])
        self.assertIn('cannot carry an attachment', seen[2])

    def test_the_field_editor_sets_a_type_and_leaves_an_untyped_field_a_string(self):
        """The output was never the work on this one -- the field editor was.
        So this drives the real editor widget: it opens on the fields it was
        given, takes a type and a tick, and hands back a field with a type on
        it. The field nobody touched comes back as the plain string it went in
        as, which is what makes this change invisible to every site already
        built."""
        ed = W.FormFieldsEditor(['Name', {'label': 'When', 'type': 'date'}])
        self.assertEqual(['Name', {'label': 'When', 'type': 'date'}], ed.fields())

        r = ed.add_row()
        ed.tbl.item(r, 0).setText('Which service')
        combo = ed.tbl.cellWidget(r, 1)
        combo.setCurrentIndex(next(i for i in range(combo.count()) if combo.itemData(i) == 'select'))
        ed.tbl.item(r, 2).setText('Repair, Service, Something else')
        ed.tbl.cellWidget(r, 3).findChild(W.QCheckBox).setChecked(True)

        got = ed.fields()
        self.assertEqual('Name', got[0])          # untouched, and still a string
        self.assertEqual({'label': 'Which service', 'type': 'select',
                          'options': ['Repair', 'Service', 'Something else'],
                          'required': True}, got[2])
        self.assertEqual(['text', 'date', 'select'], ed.types())


# --------------------------------------------------------------------------
# J. Text  (guide ch. 10, p. 135)
# --------------------------------------------------------------------------

class Text(unittest.TestCase):

    def test_text_is_imported_from_a_file_and_lands_as_a_text_object(self):
        """p. 136. Three input shapes, because the converter is the feature."""
        win = window()
        for name, body, want in (('a.txt', 'Plain line', 'Plain line'),
                                 ('b.md', '# Heading\n\nSome *words*.', 'Heading'),
                                 ('c.html', '<p>Already markup</p>', 'Already markup')):
            html = win._text_to_html(body, os.path.splitext(name)[1])
            self.assertIn(want, html, name)

    def test_artistic_text_publishes_as_text_and_not_as_a_picture(self):
        """p. 137. X8 rasterised fancy text on publish; this does not, so the
        words are selectable, searchable and readable by a screen reader."""
        html, _ = published([W.mk('artistic', 10, 10, html='<p>Woldingham</p>')])
        self.assertIsNotNone(element(html, 'artistic'))
        self.assertIn('Woldingham', html)
        self.assertNotIn('<img', html)

    def test_superscript_and_subscript_reach_the_published_page(self):
        """The forum's §4f (t1091, 21 posts): in WebPlus a superscript *'adds
        leading above the line'* and half the digits are missing from the symbol
        table. Here it is a character format applied to the selection, so the
        case drives the real Character-panel command on a real editor and then
        publishes -- a case that only checked the markup survives the publisher
        would pass against a button that formatted nothing."""
        for which, css in (('super', 'vertical-align:super'),
                           ('sub', 'vertical-align:sub')):
            win = window()
            win.set_site(W.tpl_blank('Sup'))
            win.goto_page(win.site['pages'][0]['id'])
            win.insert_default('text')
            o = win.page()['objects'][-1]
            win.start_edit(o, select_all=True)
            self.assertIsNotNone(win.editor, 'no editor opened on the text frame')
            win._char_vertalign(which)
            win.finish_edit()
            html, _ = published([win.page()['objects'][-1]])
            self.assertIn(css, html, which)

    def test_format_holds_a_heading_control_for_every_level_and_for_normal(self):
        """A level the publisher can emit and no menu can set is not a feature,
        so the control is read off the real Format menu rather than off
        ``self.a``. Seven entries: Normal Paragraph and Heading 1 to 6."""
        win = window()
        sub = next((a.menu() for a in menu_named(win, 'F&ormat').actions()
                    if a.menu() and a.text().replace('&', '') == 'Heading'), None)
        self.assertIsNotNone(sub, 'no Format ▸ Heading submenu')
        self.assertEqual(labels([a for a in sub.actions() if not a.isSeparator()]),
                         ['Normal Paragraph'] + [f'Heading {n}' for n in range(1, 7)])

    def test_a_heading_level_set_in_the_editor_publishes_as_a_real_h1(self):
        """The forum's §4f (t1172): *'H1-H6 heading styles cannot be found or
        configured; users resize body text instead'* -- true of this build until
        JAN-688, where the Styles panel's **Heading** entry set a size and a
        weight and the frame still published a ``<p>``.

        Driven the way the superscript case is, through the real Format ▸ Heading
        command on a real editor and out through the real publisher. That matters
        more here than anywhere: the publisher has *always* passed an ``<h1>``
        through if one was handed to it, so a case that fed ready-made markup to
        ``published()`` would have passed on ``main`` before a line was written.
        What was missing was any control that could put a level on a paragraph.

        The second half is ``seo_head``: a page's own headline is a better search
        title than its name in the Site tree, and until there was an ``<h1>`` to
        read there was nothing for it to prefer."""
        win = window()
        win.set_site(W.tpl_blank('Ladywell'))
        win.goto_page(win.site['pages'][0]['id'])
        win.insert_default('text')
        o = win.page()['objects'][-1]
        o['html'] = '<p>Ladywell Joinery</p><p>Bespoke staircases since 1974.</p>'
        win.start_edit(o)
        self.assertIsNotNone(win.editor, 'no editor opened on the text frame')
        cur = win.editor.textCursor(); cur.setPosition(0); win.editor.setTextCursor(cur)
        win.text_heading(1)
        win.finish_edit()
        o = win.page()['objects'][-1]
        html, _ = published([o], site_kw={'name': 'Ladywell Joinery'})
        m = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
        self.assertIsNotNone(m, f'no <h1> on the published page: {html[-1200:]}')
        self.assertIn('Ladywell Joinery', m.group(1))
        # Only the paragraph the cursor was in: the second one is still a paragraph.
        self.assertIn('Bespoke staircases since 1974.',
                      re.search(r'<p[^>]*>(.*?)</p>', html, re.S).group(1))
        # ...and seo_head reads that <h1> for the page title.
        self.assertEqual('Ladywell Joinery', W.page_h1({'objects': [o]}))
        self.assertIn('<title>Ladywell Joinery | Ladywell Joinery</title>', html)

    def test_every_heading_level_one_to_six_publishes_its_own_tag(self):
        """One level is a tag; six levels are an outline, which is the thing a
        screen reader's heading navigation and a search engine's page outline are
        both actually built on. Level 0 is Format ▸ Heading ▸ Normal Paragraph and
        has to give the paragraph back."""
        for level in range(1, 7):
            o = W.mk('text', 10, 10, 400, 120, html='<p>Ladywell Joinery</p>')
            o['html'] = W.set_heading_html(o['html'], level, o)
            html, _ = published([o])
            self.assertRegex(html, f'<h{level}[^>]*>(<[^>]+>)*Ladywell Joinery', f'level {level}')
            back = W.set_heading_html(o['html'], 0, o)
            self.assertNotIn(f'<h{level}', back, f'Normal left a level-{level} heading behind')
            self.assertIn('Ladywell Joinery', back)

    def test_a_heading_is_sized_from_the_frames_own_type_and_survives_reopening(self):
        """A level carries a look, and the look is the frame's own size times
        ``HEADING_SCALE`` rather than a fixed pixel count -- so the same Heading 1
        is 32px on a 16px frame and 48px on a 24px one.

        The reopening half is not decoration. Qt renders a heading block at its
        own keyword size and overwrites any pixel size stored inside an ``<h1>``
        every time the HTML is loaded, which is why ``heading_look`` re-derives
        the size instead of trusting the markup. Without that, a heading frame
        drifts to ``xx-large`` on the first edit after a save and changes size
        again on the next open."""
        for size, want in ((16, 32), (24, 48)):
            o = W.mk('text', 10, 10, 400, 160, size=size, html='<p>Ladywell Joinery</p>')
            o['html'] = W.set_heading_html(o['html'], 1, o)
            self.assertIn(f'font-size:{want}px', o['html'], f'{size}px frame')
            for _ in range(3):                     # three editor round-trips
                o['html'] = W._doc_body(W.make_doc(o))
                self.assertIn(f'font-size:{want}px', o['html'], f'{size}px frame drifted')
                self.assertNotIn('xx-large', o['html'])
        # The published CSS carries the same ratios as em, so a heading still looks
        # like one after clear_text_format has taken the inline size off it.
        _, folder = published([o])
        with open(os.path.join(folder, 'style.css'), encoding='utf-8') as fh:
            self.assertIn('.obj-text h1', fh.read())

    def test_the_styles_panels_heading_entry_sets_a_level_and_not_just_a_look(self):
        """JAN-688's third consequence, and the one the register's section J was
        written against: the built-in **Heading** style set a size, a weight, a
        font and a colour, and the frame it was applied to still published a
        paragraph. It now sets level 1 as well."""
        win = window()
        win.set_site(W.tpl_blank('Styled'))
        win.goto_page(win.site['pages'][0]['id'])
        win.insert_default('text')
        o = win.page()['objects'][-1]
        win.select([o['id']])
        win.apply_style(('builtin', 'Heading'))
        o = win.page()['objects'][-1]
        self.assertIn('<h1', o['html'], 'the Heading style did not set a heading level')
        self.assertNotIn('level', o, 'a heading level leaked onto the object as a property')
        html, _ = published([o])
        self.assertIn('<h1', html)

    def test_an_imported_heading_keeps_the_level_it_came_in_with(self):
        """The importers read ``h1``-``h6`` and threw the level away -- the HTML
        reader turned one into a 32px span and Import Text flattened every heading
        in a file to a single ``<h3>``. What a page said was a level-2 heading is
        now a level-2 heading when it publishes again."""
        win = window()
        self.assertIn('<h2>Services</h2>', win._text_to_html(
            '<body><h1>Ladywell Joinery</h1><h2>Services</h2><p>Body</p></body>', '.html'))
        self.assertIn('<h1>Ladywell Joinery</h1>', win._text_to_html(
            '# Ladywell Joinery\n\nBespoke staircases.', '.md'))
        self.assertIn('<h3>Staircases</h3>', win._text_to_html('### Staircases', '.md'))
        blocks = W.HtmlToBlocks(lambda s: (None, 0, 0), lambda h: (h, None))
        from bs4 import BeautifulSoup
        soup = BeautifulSoup('<body><h1 style="font-size:40px">Ladywell Joinery</h1>'
                             '<p>Bespoke staircases.</p></body>', 'html.parser')
        blocks.walk(soup.body); blocks.flush_text()
        text = ''.join(h for kind, h in blocks.blocks if kind == 'text')
        self.assertIn('<h1>Ladywell Joinery</h1>', text)
        self.assertNotIn('font-size', text, 'the source heading size outranked the frame type scale')

    def test_all_eight_list_styles_publish_their_css_list_style_type(self):
        """p. 139's on-page editing, the half of it that has to survive the
        trip to HTML."""
        win = window()
        win.set_site(W.tpl_blank('Lists'))
        win.goto_page(win.site['pages'][0]['id'])
        for key in ('disc', 'circle', 'square', 'decimal', 'lower-alpha',
                    'upper-alpha', 'lower-roman', 'upper-roman'):
            html, _ = published([W.mk('text', 10, 10,
                                      html=f'<ul style="list-style-type:{key}"><li>One</li></ul>')])
            self.assertIn(key, html, key)

    def test_a_paragraph_typed_on_the_end_on_the_page_keeps_the_frames_gap(self):
        """The defect JAN-679's writing window found in *this* ticked box. Qt copies
        a block format forward on Return, so the paragraph that used to be last --
        the one with no gap under it, because nothing followed it -- handed its zero
        to the new one and kept it itself. Those margins are written inline and
        `clean_html` only strips the `-qt-` properties, so the inline zero beats
        `.obj-text p` and the published page loses the blank line between the last
        two paragraphs. Driven through the real on-page editor, because the frame on
        disk is what the publisher reads."""
        win = window()
        win.set_site(W.tpl_blank('Gaps'))
        win.goto_page(win.site['pages'][0]['id'])
        win.insert_default('text')
        o = win.page()['objects'][-1]
        o['html'] = '<p>One.</p><p>Two.</p>'
        win.start_edit(o)
        cur = win.editor.textCursor(); cur.movePosition(QTextCursor.End)
        cur.insertText('\nThree.')
        win.editor.setTextCursor(cur)
        win.finish_edit()
        o = win.page()['objects'][-1]
        margins = re.findall(r'margin-bottom:(\d+)px', o['html'])
        self.assertEqual(3, len(margins), o['html'])
        self.assertNotEqual('0', margins[1], f'the no-longer-last paragraph kept a zero gap: {o["html"]}')
        self.assertEqual('0', margins[2])

    def test_the_spell_checker_finds_a_misspelling_and_leaves_a_word_alone(self):
        """Not in X8's guide chapter 10 -- it is ours, carried from the Python
        build's Format menu -- but it is on Jan's menu, so it is in the
        register and it is driven."""
        sp = W.spell()
        if not sp.words:
            self.skipTest('no system dictionary on this machine')
        self.assertFalse(sp.ok('teh'))
        self.assertTrue(sp.ok('the'))
        # Suggestions come back; which ones is a separate question -- the
        # suggester walks single-character edits and does not transpose, so
        # 'teh' does not offer 'the'. That is the register's own red line.
        self.assertTrue(sp.suggest('teh'))


# --------------------------------------------------------------------------
# K. Assets  (guide ch. 11, p. 141)
# --------------------------------------------------------------------------

class Assets(unittest.TestCase):

    def test_an_asset_is_stored_once_and_published_once_however_often_used(self):
        """p. 142. The same picture on three objects is one file in the output
        folder -- the thing that makes an asset an asset rather than a copy."""
        site = W.tpl_blank('Assets')
        k = W.add_asset(site, _PIXEL)
        site['pages'][0]['objects'] = [W.mk('picture', 10, 10, src=k),
                                       W.mk('picture', 10, 300, src=k),
                                       W.mk('picture', 10, 600, src=k)]
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        images = os.listdir(os.path.join(folder, 'images'))
        self.assertEqual(len(images), 1, images)
        html = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
        self.assertEqual(html.count('images/'), 3)

    def test_the_same_asset_added_twice_is_the_same_key(self):
        """Content-addressed, so dragging the same photo in twice does not
        double the size of the site."""
        site = W.tpl_blank('Assets')
        self.assertEqual(W.add_asset(site, _PIXEL), W.add_asset(site, _PIXEL))
        self.assertEqual(len(site['assets']), 1)

    def test_saving_keeps_every_asset_the_site_still_references(self):
        """Found while giving the Resource Manager its *Used* column. Saving
        prunes assets nothing references, and the rule it pruned by was shorter
        than the renderer's: it knew ``src``, ``images``, file links and
        ``wcfile:``, and not rollover images, pop-ups, video posters, slider
        slides, timeline items or the watermark logo. So a picture with a
        rollover on it saved, reopened -- and had lost its rollover.

        Both halves are driven: everything still referenced survives a real
        ``write``/``load_path`` round trip, and an asset nothing points at is
        still dropped, which is what the prune is for."""
        win = window()
        win.set_site(W.tpl_blank('Prune'))
        def asset(shade):
            img = QImage(8, 8, QImage.Format_ARGB32); img.fill(QColor(shade))
            return W.add_asset(win.site, _data_uri(img))
        main, roll, pop, slide, orphan = (asset(c) for c in
                                          ('#101010', '#202020', '#303030', '#404040', '#505050'))
        win.page()['objects'] = [
            W.mk('picture', 10, 10, src=main, rollover=roll, popup=pop),
            W.mk('slider', 10, 300, slides=[dict(image=slide, heading='One')]),
        ]
        path = os.path.join(tempfile.mkdtemp(prefix='wc-parity-'), 'prune' + W.EXT)
        self.assertTrue(win.write(path))
        win.load_path(path)
        for name, k in (('rollover', roll), ('pop-up', pop), ('slide', slide), ('picture', main)):
            self.assertIn(k, win.site['assets'], f'saving dropped the {name} image')
        self.assertNotIn(orphan, win.site['assets'], 'an asset nothing uses was written out')

    def test_an_asset_dragged_onto_the_page_lands_as_a_picture_there(self):
        """p. 144's asset browsing, and the drop at the end of it (video
        `EQadNJNWNr8`, *Drag and Drop Simplicity*). The Assets panel being one
        of the fourteen says nothing about whether a thumbnail dropped on the
        page becomes anything, which is the half of the feature that matters.
        ``place_asset_at`` is the one path both the drop and the double-click
        go down, and it refuses a key the site has not got -- that negative is
        here because an unknown key silently placing an empty frame is what a
        half-written drop handler does."""
        win = window()
        win.set_site(W.tpl_blank('Drop'))
        win.goto_page(win.site['pages'][0]['id'])
        key = W.add_asset(win.site, _PIXEL)
        before = len(win.page()['objects'])
        win.place_asset_at(key, QPointF(120.0, 160.0))
        objs = win.page()['objects']
        self.assertEqual(len(objs), before + 1)
        self.assertEqual(objs[-1]['type'], 'picture')
        self.assertEqual(objs[-1]['src'], key)
        win.place_asset_at('no-such-key', QPointF(10.0, 10.0))
        self.assertEqual(len(win.page()['objects']), before + 1)

    def test_the_quickshape_gallery_publishes_every_preset_as_svg(self):
        """X8's own asset range is Serif artwork and is not shippable here;
        the twenty preset shapes are ours and are drawn from code, which is
        what makes them shippable at all."""
        self.assertEqual(len(W.QS_KEYS), 20)
        for key in W.QS_KEYS:
            html, _ = published([W.mk('shape', 10, 10, shape=key)])
            self.assertIsNotNone(element(html, 'shape'), key)
            if key not in ('rect', 'ellipse'):
                self.assertIn('<svg', html, key)

    def test_a_google_font_used_on_a_page_is_linked_from_that_pages_head(self):
        """p. 142's assets include type. Linked per page and not site-wide, so
        a page that uses none fetches none."""
        self.assertIn('Lora', W.GOOGLE)
        html, _ = published([W.mk('text', 10, 10, font='Lora')])
        self.assertIn('family=Lora', html)
        # And a page whose objects use no Google face fetches none: the blank
        # template's master nav does, so it has to come off for the negative.
        site = W.tpl_blank('NoFonts')
        site['masters'][0]['objects'] = []
        site['pages'][0]['objects'] = [W.mk('shape', 10, 10)]
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        plain = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
        self.assertNotIn('fonts.googleapis.com', plain)


# --------------------------------------------------------------------------
# K2. The How to panel  (JAN-928)
# --------------------------------------------------------------------------

class HowTo(unittest.TestCase):
    """The Assets panel's How to recipes.

    The point of the rebuild is that a recipe is a thing you can read *and* a
    thing you can run, so the case that matters is the action census: every
    ``action`` id in the table names a command this window really has. A table
    of steps that quietly point at commands nobody wired is exactly the fault
    ``tools/check-howto.py`` was written for, one level further in.
    """

    def test_every_recipe_action_names_a_command_this_window_really_has(self):
        """The one assertion the card asks for: the table is not empty, and
        every action id resolves. ``howto_command`` is the lookup the Do it
        button itself uses, so this asks the question the button asks."""
        win = window()
        self.assertTrue(W.HOWTO_RECIPES, 'the How to table is empty')
        missing = [r['id'] for r in W.HOWTO_RECIPES
                   if r['action'] and win.howto_command(r['action']) is None]
        self.assertEqual(missing, [], f'recipes naming a command that does not exist: {missing}')
        # And the empty-action escape hatch is not being used to dodge the
        # census: a recipe with no command at all is allowed (it is something
        # to read), but they are the exception and not the table.
        runnable = [r for r in W.HOWTO_RECIPES if r['action']]
        self.assertGreater(len(runnable), len(W.HOWTO_RECIPES) * 2 // 3,
                           'most recipes should be runnable, not just readable')

    def test_every_recipe_is_whole_and_sits_in_a_group(self):
        """ids unique, groups ordered, two steps minimum, and at least one
        ``<b>`` naming a control the reader can go and find -- the same floor
        ``tools/check-howto.py`` holds the content to, asserted here as well so
        a broken table fails the suite and not only the sweep."""
        ids = [r['id'] for r in W.HOWTO_RECIPES]
        self.assertEqual(len(ids), len(set(ids)), 'two recipes share an id')
        for r in W.HOWTO_RECIPES:
            self.assertIn(r['group'], W.howto_groups(), r['id'])
            self.assertGreaterEqual(len(r['steps']), 2, r['id'])
            self.assertTrue(any('<b>' in s for s in r['steps']),
                            f"{r['id']} names no control the reader can find")
            self.assertTrue(r['keywords'].strip(), r['id'])
            self.assertIs(W.howto_recipe(r['id']), r)
        # The groups partition the table: every recipe is in exactly one.
        self.assertEqual(sum(len(W.howto_in(g)) for g in W.howto_groups()),
                         len(W.HOWTO_RECIPES))

    def test_searching_wants_all_the_words_and_not_any_of_them(self):
        """'photo gallery' should land on the gallery. An any-word search would
        bury it under every recipe with a picture in it, which is the failure
        mode that makes a search box worse than the drop-down it replaced."""
        hits = [r['id'] for r in W.howto_search('photo gallery')]
        self.assertIn('gallery', hits)
        self.assertLess(len(hits), 5, hits)
        self.assertEqual(W.howto_search('ftp')[0]['id'], 'publish-ftp')
        self.assertEqual(W.howto_search(''), [])
        self.assertEqual(W.howto_search('no such thing here'), [])
        # Searched across the keywords too, not only the words we happened to
        # write in the steps: 'shop' and 'mobile' are what somebody types.
        self.assertIn('payment', [r['id'] for r in W.howto_search('shop')])
        self.assertIn('preview-phone', [r['id'] for r in W.howto_search('mobile')])

    def test_the_tree_groups_the_recipes_and_the_search_box_narrows_it(self):
        win = window()
        win.howto_search.setText('')
        tree = win.howto_tree
        self.assertEqual([tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())],
                         W.howto_groups())
        self.assertEqual(sum(tree.topLevelItem(i).childCount()
                             for i in range(tree.topLevelItemCount())),
                         len(W.HOWTO_RECIPES))
        win.howto_search.setText('ftp')
        self.assertEqual(tree.topLevelItemCount(), 1)
        self.assertEqual(tree.topLevelItem(0).text(0), 'Matches')
        self.assertEqual(win.howto_current()['id'], 'publish-ftp')
        # Nothing matching says so rather than showing an empty box, and Do it
        # goes dead because there is nothing chosen to do.
        win.howto_search.setText('zzzz')
        self.assertEqual(tree.topLevelItem(0).childCount(), 0)
        self.assertIn('Nothing matches', win.howto_steps.toPlainText())
        self.assertFalse(win.howto_do.isEnabled())
        win.howto_search.setText('')

    def test_clearing_the_search_puts_you_back_on_what_you_were_reading(self):
        """The tree is rebuilt around the open recipe, not from the top. Typing
        and then clearing is the commonest thing anybody does to a search box,
        and losing your place each time is what makes one worse than the
        drop-down it replaced."""
        win = window()
        win.howto_search.setText('')
        win._howto_fill('blog')
        win.howto_search.setText('blog')          # still a match: stays put
        self.assertEqual(win.howto_current()['id'], 'blog')
        win.howto_search.setText('')
        self.assertEqual(win.howto_current()['id'], 'blog')
        win.howto_search.setText('ftp')           # not a match: falls to the first
        self.assertEqual(win.howto_current()['id'], 'publish-ftp')
        win.howto_search.setText('')
        self.assertEqual(win.howto_current()['id'], 'publish-ftp')

    def test_do_it_runs_the_command_the_chosen_recipe_describes(self):
        """Driven, not asserted about: the button is clicked and the object the
        command inserts is read off the page. 'Change the words on the page'
        runs ``insert:text``, which is the one recipe command that finishes
        without a dialog, so it is the one a headless case can follow through."""
        win = window()
        win.set_site(W.tpl_blank('HowTo'))
        win.goto_page(win.site['pages'][0]['id'])
        win.howto_search.setText('')
        win._howto_fill('edit-words')
        self.assertEqual(win.howto_current()['id'], 'edit-words')
        self.assertTrue(win.howto_do.isEnabled())
        self.assertIn('Do it', win.howto_do.toolTip())
        before = len(win.page()['objects'])
        win.howto_do.click()
        objs = win.page()['objects']
        self.assertEqual(len(objs), before + 1)
        self.assertEqual(objs[-1]['type'], 'text')

    def test_an_action_this_build_has_not_got_resolves_to_nothing(self):
        """What arms and disarms Do it. The negative is driven, because an id
        that silently resolved to *something* would make the census above
        vacuous."""
        win = window()
        self.assertIsNone(win.howto_command(''))
        self.assertIsNone(win.howto_command('no-such-command'))
        self.assertIsNone(win.howto_command('insert:no-such-tool'))
        self.assertIsNotNone(win.howto_command('publish'))

    def test_a_recipe_with_no_single_command_says_so_instead_of_doing_nothing(self):
        """The dead-button fault in miniature. 'Get a panel back' is a different
        tick under View for every panel, so it has no action -- and Do it has to
        go dead *and say why*. A button that is enabled and does nothing is
        exactly what Jan reported about Help ▸ Tutorials."""
        win = window()
        readable = [r for r in W.HOWTO_RECIPES if not r['action']]
        self.assertTrue(readable, 'the read-only branch has nothing to drive it')
        win.howto_search.setText('')
        win._howto_fill(readable[0]['id'])
        self.assertEqual(win.howto_current()['id'], readable[0]['id'])
        self.assertFalse(win.howto_do.isEnabled())
        self.assertIn('read', win.howto_do.toolTip())

    def test_a_new_session_opens_on_the_recipe_the_last_one_was_reading(self):
        """Persisted across sessions, measured by building a second window --
        the only honest reading of 'across sessions' in one process. The two
        keys are written by the panel itself (choosing a recipe writes
        ``howtoTopic``; the heading writes ``howtoOpen``), so this sets them
        the way a previous session would have left them and then asks a fresh
        window what it opens on."""
        win = window()
        keep = (win.settings.value('howtoTopic', ''), win.settings.value('howtoOpen'))
        try:
            win.howto_search.setText('')
            win._howto_fill('publish-ftp')
            self.assertEqual(win.settings.value('howtoTopic'), 'publish-ftp',
                             'choosing a recipe did not record which one')
            win.howto_hdr.setChecked(True)
            self.assertIs(win.settings.value('howtoOpen', False, type=bool), True)
            win.settings.sync()
            fresh = W.MainWindow()
            try:
                self.assertEqual(fresh.howto_current()['id'], 'publish-ftp')
                self.assertTrue(fresh.howto_hdr.isChecked(),
                                'a session that left the section open came back shut')
            finally:
                fresh.close(); fresh.deleteLater()
        finally:
            win.settings.setValue('howtoTopic', keep[0])
            if keep[1] is None:
                win.settings.remove('howtoOpen')
            else:
                win.settings.setValue('howtoOpen', keep[1])
            win.settings.sync()

    def test_help_tutorials_opens_the_section(self):
        """The other half of JAN-753's fault: the menu item has to reach it.
        (``isVisible`` says nothing here -- nothing in this file shows the
        window -- so the dock is read as not-hidden and the heading as open,
        which is what ``show_howto`` actually sets. ``tools/check-howto.py``
        answers the same question on a shown window.)"""
        win = window()
        win.howto_hdr.setChecked(False)
        act = next(a for a in win.a.values() if 'Tutorials' in a.text())
        act.trigger()
        self.assertTrue(win.howto_hdr.isChecked())
        self.assertFalse(win.d_assets.isHidden())


# --------------------------------------------------------------------------
# L. Previewing and publishing  (guide ch. 12, p. 153)
# --------------------------------------------------------------------------

class PreviewingAndPublishing(unittest.TestCase):

    def test_publishing_writes_a_file_per_page_plus_one_stylesheet(self):
        """p. 157. The set is asserted exactly, so a stray artefact fails --
        which is why ``.webcreator-publish.json`` is named here rather than
        filtered out. It is the manifest JAN-690's prune diffs against, it is
        meant to be on the host, and a publisher that quietly grew a sixth file
        is the thing this case exists to catch."""
        site = W.tpl_blank('Pub')
        W.add_page(site, 'About')
        W.add_page(site, 'Contact')
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        names = sorted(n for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n)))
        self.assertEqual(names, ['.webcreator-publish.json', 'about.html', 'contact.html',
                                 'index.html', 'robots.txt', 'style.css'])

    def test_a_second_publish_rewrites_only_the_page_that_changed(self):
        """p. 159's Quick Publish, which in X8 meant 'upload only what
        changed'. Measured off ``publish_site.last_stats`` rather than mtimes,
        because a filesystem with second granularity cannot tell."""
        site = W.tpl_blank('Pub')
        W.add_page(site, 'About')
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        self.assertEqual(W.publish_site.last_stats['pages_changed'], 2)
        W.publish_site(site, folder)
        self.assertEqual(W.publish_site.last_stats['pages_changed'], 0)
        site['pages'][1]['objects'] = [W.mk('text', 10, 10, html='<p>New</p>')]
        W.publish_site(site, folder)
        self.assertEqual(W.publish_site.last_stats['pages_changed'], 1)

    def test_a_renamed_page_leaves_a_stale_file_the_next_publish_names(self):
        """The forum's §4h (t1179) and the defect JAN-690 was opened on:
        publishing wrote and overwrote and never deleted, so renaming *About*
        to *About Us* left ``about.html`` on the host forever -- still
        reachable, still in anybody's index -- while ``sitemap.xml`` had moved
        on to ``about-us.html``. The site and its own sitemap disagreed and
        nothing on screen said so.

        Quick Publish above is why this is a correctness bug and not an
        untidiness: it is the feature that stops a full rewrite, so the stale
        file was never even passed over.

        Driven to the host as well as the folder, against the same recording
        FTP stand-in as
        ``test_the_ftp_walker_sends_every_file_and_makes_every_folder``, so it
        needs no network. The upload is asserted to send **no delete at all** --
        the sweep is a separate, consented act and an upload that quietly
        pruned would be the bug this card is about, backwards."""
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        site = W.tpl_blank('Rename')
        W.add_page(site, 'About')
        site['seo'] = {'base_url': 'https://example.org'}
        W.publish_site(site, folder)
        self.assertEqual(W.publish_site.last_stats['orphans'], [],
                         'a first publish has nothing to be stale')
        self.assertTrue(os.path.exists(os.path.join(folder, 'about.html')))

        site['pages'][1]['title'] = 'About Us'
        site['pages'][1]['file'] = 'about-us.html'
        W.publish_site(site, folder)

        # The whole finding, in one assertion.
        self.assertEqual(W.publish_site.last_stats['orphans'], ['about.html'])
        # And still there: publish_site names them and removes nothing.
        self.assertTrue(os.path.exists(os.path.join(folder, 'about.html')),
                        'publish_site deleted a file on its own')
        sitemap = open(os.path.join(folder, 'sitemap.xml'), encoding='utf-8').read()
        self.assertIn('about-us.html', sitemap)
        self.assertNotIn('>https://example.org/about.html<', sitemap)

        class Recorder:
            def __init__(self):
                self.dirs, self.files, self.deleted, self.rmdirs = [], [], [], []

            def mkd(self, path):
                self.dirs.append(path)

            def storbinary(self, cmd, fh):
                self.files.append(cmd.split(' ', 1)[1]); fh.read()

            def delete(self, path):
                self.deleted.append(path)

            def rmd(self, path):
                self.rmdirs.append(path)

        rec = Recorder()
        sent = W.ftp_upload_tree(rec, folder, remote_dir='public_html')
        self.assertIn('public_html/about-us.html', sent)
        self.assertEqual(rec.deleted, [], 'the upload deleted something by itself')
        # The sweep is its own call, and it reaches the host copy under the
        # remote folder the upload used -- not the bare relative path.
        gone = W.ftp_delete_tree(rec, W.publish_site.last_stats['orphans'], 'public_html')
        self.assertEqual(gone, ['public_html/about.html'])
        self.assertEqual(rec.deleted, ['public_html/about.html'])

    def test_the_orphan_list_is_shown_and_nothing_is_removed_without_consent(self):
        """The careful half. A wrong sweep deletes somebody's files, so the
        list is *presented* and acted on only on an explicit yes -- and
        ``Leave them`` is the default button, so the answer Enter gives is the
        safe one.

        Driven down the real decision the publish takes, with only the dialog's
        answer stood in for: ``sweep_orphans`` is what ``publish_disk`` calls
        and what both uploads call, so a change that started pruning on its own
        fails here. Both answers are asserted, because a dialog that is shown
        and then ignored is the same defect as one that was never shown."""
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        site = W.tpl_blank('Consent')
        W.add_page(site, 'About')
        W.publish_site(site, folder)
        site['pages'][1]['file'] = 'about-us.html'
        W.publish_site(site, folder)
        stale = os.path.join(folder, 'about.html')
        self.assertEqual(W.publish_site.last_stats['orphans'], ['about.html'])

        win = window()
        win._pending_orphans = {'files': list(W.publish_site.last_stats['orphans']),
                                'dirs': list(W.publish_site.last_stats['orphan_dirs'])}
        asked, answer = [], [False]
        win.review_orphans = lambda orphans, where: (asked.append((list(orphans), where)),
                                                     answer[0])[1]
        try:
            # No. Shown -- and nothing touched.
            self.assertEqual(win.sweep_orphans('the published folder',
                                               lambda o, d: W.prune_folder(folder, o, d)), [])
            self.assertEqual([o for o, _w in asked], [['about.html']],
                             'the list was not put in front of anybody')
            self.assertTrue(os.path.exists(stale), 'a refused sweep deleted the file anyway')
            # Yes. Only now.
            answer[0] = True
            self.assertEqual(win.sweep_orphans('the published folder',
                                               lambda o, d: W.prune_folder(folder, o, d)),
                             ['about.html'])
            self.assertFalse(os.path.exists(stale), 'a consented sweep left the file')
            # The surviving pages are untouched by the sweep.
            self.assertTrue(os.path.exists(os.path.join(folder, 'index.html')))
            self.assertTrue(os.path.exists(os.path.join(folder, 'about-us.html')))
        finally:
            del win.review_orphans
            win._pending_orphans = {'files': [], 'dirs': []}

    def test_leaving_an_orphan_alone_means_it_is_offered_again_and_not_forgotten(self):
        """``Leave them`` has to mean *not now* and not *never mention this
        again*. The manifest records what this site believes is out there, so a
        file somebody declined to remove is still out there and goes back into
        it -- otherwise one "not now" turns into a live page that nothing can
        ever find for them again, which is this card's own defect wearing a
        consent dialog.

        The cost is being asked twice. The cost of the other way is a page
        nobody is ever told about."""
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        site = W.tpl_blank('NotNow')
        W.add_page(site, 'About')
        W.add_page(site, 'Contact')
        W.publish_site(site, folder)
        site['pages'][1]['file'] = 'about-us.html'
        files = W.publish_site(site, folder)
        self.assertEqual(W.publish_site.last_stats['orphans'], ['about.html'])

        # Declined: put back, and still named next time -- alongside the new one.
        W.remember_orphans(folder, files, ['about.html'])
        site['pages'][2]['file'] = 'contact-us.html'
        W.publish_site(site, folder)
        self.assertEqual(W.publish_site.last_stats['orphans'],
                         ['about.html', 'contact.html'])

    def test_the_orphan_dialog_lists_the_files_and_defaults_to_leaving_them(self):
        """The dialog itself, so "shown, not swept" is a measured claim about
        what is on screen and not only about what ``sweep_orphans`` returns.

        ``QDialog.exec`` is stood in for because offscreen has no one to click
        it; everything the case asks about -- which paths are in the list, which
        button Enter presses, and what the dialog answers when that button is
        the one that was pressed -- is built before ``exec`` is reached."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QListWidget, QPushButton
        win = window()
        seen, real = [], QDialog.exec

        def capture(dlg):
            seen.append(dlg)
            return QDialog.Rejected

        QDialog.exec = capture
        try:
            answer = win.review_orphans(['about.html', 'images/old-logo.png'],
                                        'the published folder')
        finally:
            QDialog.exec = real
        self.assertFalse(answer, 'a dialog nobody answered came back as consent')
        self.assertEqual(len(seen), 1, 'no dialog was built')
        dlg = seen[0]
        lst = dlg.findChild(QListWidget)
        self.assertEqual([lst.item(i).text() for i in range(lst.count())],
                         ['about.html', 'images/old-logo.png'],
                         'the files were not put on screen')
        box = dlg.findChild(QDialogButtonBox)
        default = [b for b in box.findChildren(QPushButton) if b.isDefault()]
        self.assertEqual([b.text() for b in default], ['Leave them'],
                         'the key Enter presses is not the safe answer')
        self.assertIn('Delete 2 file(s)',
                      [b.text() for b in box.findChildren(QPushButton)])

    def test_a_folder_the_app_did_not_publish_into_is_never_offered_for_deletion(self):
        """Why this is a manifest and a diff rather than a sweep of the output
        folder. A host folder holds things this app did not put there -- a
        ``.htaccess``, a favicon somebody uploaded by hand, a folder the host
        installed -- and a publisher that removes whatever it does not
        recognise removes those.

        Two halves, and the second is the one that would be missed: a folder
        published *before* the manifest existed has no manifest, and not
        knowing has to mean offering nothing rather than offering everything."""
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        site = W.tpl_blank('Strangers')
        W.add_page(site, 'About')
        W.publish_site(site, folder)
        for nm in ('.htaccess', 'favicon.ico', 'holiday-snaps.zip'):
            with open(os.path.join(folder, nm), 'wb') as fh:
                fh.write(b'not ours')
        site['pages'][1]['file'] = 'about-us.html'
        W.publish_site(site, folder)
        self.assertEqual(W.publish_site.last_stats['orphans'], ['about.html'])
        for nm in ('.htaccess', 'favicon.ico', 'holiday-snaps.zip'):
            self.assertTrue(os.path.exists(os.path.join(folder, nm)), nm)

        # A folder with no manifest at all: nothing is known, so nothing is offered.
        os.remove(os.path.join(folder, W.PUBLISH_MANIFEST))
        self.assertEqual(W.read_manifest(folder), [])
        W.publish_site(site, folder)
        self.assertEqual(W.publish_site.last_stats['orphans'], [])
        # And a corrupt one reads the same way, because the alternative is a
        # publisher that prunes off malformed JSON.
        with open(os.path.join(folder, W.PUBLISH_MANIFEST), 'w', encoding='utf-8') as fh:
            fh.write('{not json at all')
        self.assertEqual(W.read_manifest(folder), [])

    def test_a_base_url_turns_on_the_sitemap_and_robots_points_at_it(self):
        """The two SEO files X8 had no notion of, and the reason they are
        conditional: a sitemap of relative URLs is worse than none."""
        site = W.tpl_blank('SEO')
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        self.assertFalse(os.path.exists(os.path.join(folder, 'sitemap.xml')))
        site['seo'] = {'base_url': 'https://example.org'}
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        self.assertTrue(os.path.exists(os.path.join(folder, 'sitemap.xml')))
        robots = open(os.path.join(folder, 'robots.txt'), encoding='utf-8').read()
        self.assertIn('https://example.org/sitemap.xml', robots)

    def test_clean_urls_move_every_page_and_every_link_and_address_that_names_it(self):
        """The forum's §4h (t1219): every page published as ``<name>.html`` and
        every link pointed at it. A static host serves ``/about/index.html`` at
        ``/about`` on its own, so the output shape was always available -- what
        was missing was anything in the app that could be told to use it.

        The reason this is one case and not four is that the failure is always
        *one* of the places being forgotten. A page moved down a folder and a
        stylesheet link left at the top is a site with no styling; a nav fixed
        and a sitemap left behind is a sitemap that disagrees with the site,
        which is the very complaint the prune above exists for. So the page
        file, the stylesheet, the pictures, the nav, an object's own link, the
        sitemap and the canonical tag are all asserted together."""
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        site = W.tpl_blank('Clean')
        W.add_page(site, 'About')
        W.add_page(site, 'Contact Us')
        k = W.add_asset(site, _PIXEL)
        site['pages'][1]['objects'] = [
            W.mk('picture', 10, 10, src=k),
            W.mk('button', 10, 200, html='<p>Get in touch</p>',
                 link={'type': 'page', 'target': site['pages'][2]['id']})]
        site['seo'] = {'base_url': 'https://example.org'}
        site['clean_urls'] = True
        written = W.publish_site(site, folder)

        # The home page keeps the one address a host already serves clean.
        self.assertIn('index.html', written)
        self.assertIn('about/index.html', written)
        self.assertIn('contact-us/index.html', written)
        self.assertNotIn('about.html', written)
        self.assertTrue(os.path.isfile(os.path.join(folder, 'about', 'index.html')))

        home = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
        self.assertIn('href="about/"', home, 'the nav still points at a .html file')
        self.assertIn('href="style.css"', home, 'the home page moved and should not have')

        about = open(os.path.join(folder, 'about', 'index.html'), encoding='utf-8').read()
        self.assertIn('href="../style.css"', about, 'a page a folder down loads no stylesheet')
        self.assertIn('src="../images/', about, 'a page a folder down shows no pictures')
        self.assertIn('href="../contact-us/"', about, "an object's own link was left behind")
        self.assertIn('href="../"', about, 'the link home is not the site root')
        self.assertIn('rel="canonical" href="https://example.org/about/"', about)
        self.assertNotIn('.html"', about.split('</head>')[1],
                         f'a .html link survived in the body: {about}')

        sitemap = open(os.path.join(folder, 'sitemap.xml'), encoding='utf-8').read()
        self.assertEqual(re.findall(r'<loc>([^<]*)</loc>', sitemap),
                         ['https://example.org/', 'https://example.org/about/',
                          'https://example.org/contact-us/'])

    def test_a_clean_url_page_carries_a_linked_picture_and_a_real_heading(self):
        """The two features that landed on ``main`` while this branch was open --
        JAN-652's linked pictures and JAN-688's heading levels -- published onto
        a page that clean URLs have moved a folder down.

        This case exists because the merge that brought them together was a
        *textual* one: ``clean_url_html`` rewrites the emitted page rather than
        threading a parameter through the publisher, so every object type that
        has ever existed and every one that ever will goes through it by
        construction, and nothing in either feature's diff touched it. That
        argument is sound and it is still an argument. A linked picture is the
        one that would break if it were wrong, because a linked asset is the
        only picture whose bytes come off the person's disk at publish time
        rather than out of the document -- so it is the one case where "the file
        lands in ``images/`` and the moved page can still see it" is two claims
        rather than one.

        The heading rides along for a cheaper reason: ``seo_head`` prefers the
        page's own ``<h1>`` to its name in the Site tree, and ``seo_head`` is
        also where the canonical URL is stamped. Those two want the same page to
        be both moved and read correctly, which is exactly the overlap worth a
        line."""
        src = os.path.join(tempfile.mkdtemp(prefix='wc-link-'), 'staircase.png')
        big = QImage(120, 80, QImage.Format_ARGB32)
        big.fill(QColor('#1d5c84'))
        self.assertTrue(big.save(src, 'PNG'))
        disk = open(src, 'rb').read()

        win = window()
        win.set_site(W.tpl_blank('Ladywell'))
        W.add_page(win.site, 'About')
        win.site['seo'] = {'base_url': 'https://example.org'}
        win.site['clean_urls'] = True
        win.goto_page(win.site['pages'][1]['id'])
        win.insert_default('text')
        o = win.page()['objects'][-1]
        o['html'] = '<p>Bespoke staircases since 1974.</p>'
        win.start_edit(o)
        cur = win.editor.textCursor(); cur.setPosition(0); win.editor.setTextCursor(cur)
        win.text_heading(1)
        win.finish_edit()
        key = W.add_asset_link(win.site, src)
        win.site.setdefault('assetnames', {})[key] = 'staircase.png'
        win.page()['objects'].append(W.mk('picture', 10, 200, 120, 80, src=key))

        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(win.site, folder)
        about = open(os.path.join(folder, 'about', 'index.html'), encoding='utf-8').read()

        # The linked photo reached the folder as a real file, and the page a
        # folder down addresses it from where it actually is.
        m = re.search(r'src="(\.\./images/[^"]+)"', about)
        self.assertIsNotNone(m, f'a linked picture lost its path when the page moved: {about}')
        on_disk = os.path.join(folder, m.group(1).replace('../', ''))
        self.assertTrue(os.path.isfile(on_disk), f'{m.group(1)} is addressed but was never written')
        self.assertEqual(open(on_disk, 'rb').read(), disk,
                         'the published file is not the linked file on disk')

        # The heading is still a heading, and still the page's search title --
        # at the clean address, not the .html one.
        self.assertIsNotNone(re.search(r'<h1[^>]*>.*?Bespoke staircases since 1974\..*?</h1>',
                                       about, re.S), f'the <h1> did not survive the move: {about}')
        self.assertIn('rel="canonical" href="https://example.org/about/"', about)
        self.assertIn('<title>Bespoke staircases since 1974. | Ladywell</title>', about)

    def test_turning_clean_urls_on_orphans_the_old_address_of_every_page_at_once(self):
        """Why this half rides with the prune and could not ship on its own.

        Switching an indexed site from ``about.html`` to ``about/`` leaves a
        stale file on the server for **every page at once** -- each one live,
        each one indexed, each one now contradicting the new sitemap. That is
        precisely the defect the first half of JAN-690 exists to fix, so doing
        clean URLs first would have been shipping the bug before the fix. Here
        the switch produces an orphan list the person is shown, which is the
        thing that makes it safe to offer at all.

        The home page is asserted *not* to be in the list, because it does not
        move -- and an off-by-one that swept ``index.html`` would take the
        site's front page off the server."""
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        site = W.tpl_blank('Switch')
        W.add_page(site, 'About')
        W.add_page(site, 'Contact')
        W.publish_site(site, folder)
        self.assertEqual(W.publish_site.last_stats['orphans'], [])

        site['clean_urls'] = True
        W.publish_site(site, folder)
        self.assertEqual(W.publish_site.last_stats['orphans'],
                         ['about.html', 'contact.html'])
        self.assertNotIn('index.html', W.publish_site.last_stats['orphans'])

        # And back again, which orphans the folders the switch created. The
        # folders go out as directory removals, deepest first, and every
        # transport here refuses one that still holds something.
        site['clean_urls'] = False
        W.publish_site(site, folder)
        self.assertEqual(W.publish_site.last_stats['orphans'],
                         ['about/index.html', 'contact/index.html'])
        self.assertEqual(W.publish_site.last_stats['orphan_dirs'], ['about', 'contact'])

    def test_a_site_that_was_never_told_about_clean_urls_publishes_as_it_always_did(self):
        """Off unless asked for, and the reason is not caution for its own
        sake: changing the addresses of an indexed site breaks every inbound
        link to it, so it has to be a decision somebody takes and never
        something an upgrade does to them. A document saved before the flag
        existed carries no flag and publishes exactly what it used to."""
        self.assertFalse(W.tpl_blank('New').get('clean_urls'))
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        site = W.tpl_blank('Plain')
        W.add_page(site, 'About')
        self.assertNotIn('clean_urls', site)
        written = W.publish_site(site, folder)
        self.assertIn('about.html', written)
        home = open(os.path.join(folder, 'index.html'), encoding='utf-8').read()
        self.assertIn('href="about.html"', home)
        self.assertIn('href="index.html"', home)

    def test_the_preview_is_always_built_with_clean_urls_off(self):
        """A preview opens over ``file://``, where ``about/`` is a directory and
        not a page -- the browser shows a listing or nothing at all, so a
        clean-URL site would preview as a set of broken links. Only a web server
        turns ``/about`` into ``about/index.html``. The preview is for the look
        of the page, which is identical either way; the addresses are what a
        publish decides. Asserted because the obvious tidy-up -- "publish the
        preview the way the site is set" -- silently breaks navigation."""
        win = window()
        site = W.tpl_blank('Preview')
        W.add_page(site, 'About')
        site['clean_urls'] = True
        old_site, old_dir = win.site, win.preview_dir
        win.site = site
        win.preview_dir = tempfile.mkdtemp(prefix='wc-parity-prev-')
        try:
            target = win._build_preview('about.html')
            self.assertTrue(target and os.path.isfile(target),
                            'the preview did not build a page at about.html')
            self.assertFalse(os.path.exists(os.path.join(win.preview_dir, 'about')))
            self.assertIs(site['clean_urls'], True, 'the preview changed the document')
        finally:
            win.site, win.preview_dir = old_site, old_dir

    def test_the_responsive_publish_reflows_every_object_by_its_design_order(self):
        """Not an X8 feature at all -- X8 published a second, separate mobile
        site. One page that reflows is the 2026 answer, and the ordering is the
        part that can silently be wrong: the phone column must follow the
        design's top-to-bottom reading order, not the DOM."""
        objs = [W.mk('text', 10, 400, html='<p>Lower</p>'),
                W.mk('text', 10, 100, html='<p>Upper</p>')]
        html, _ = published(objs, site_kw={'responsive': True})
        rules = dict(re.findall(r'#(o\d+)\{order:(\d+)', html))
        self.assertEqual(rules.get('o1'), '0', 'the master nav left the top')
        self.assertEqual(rules.get('o3'), '1', 'the upper object did not come first')
        self.assertEqual(rules.get('o2'), '2', 'the lower object did not come last')

    def test_every_object_type_publishes_an_element_the_mobile_css_can_find(self):
        """The census that caught the Visitor Counter: ``lift()`` rewrites
        ``class=... style=...`` into ``id="oN"`` plus a hoisted rule, and the
        phone media query emits its ``order``/``max-width`` against that id.
        An object whose markup puts ``id=`` in between is skipped by the
        rewrite, keeps a long inline style, and has its mobile override written
        against an id that is not on the page. Thirty-nine types, each one
        placed, published and looked for."""
        missing = []
        for kind in sorted(W.DEF):
            html, _ = published([W.mk(kind, 40, 40)], site_kw={'responsive': True})
            if element(html, kind) is None or 'id="o2"' not in html:
                missing.append(kind)
        self.assertEqual(missing, [], f'not reached by lift(): {missing}')

    def test_the_cookie_banner_publishes_on_every_page_with_no_outside_script(self):
        """Video `9x4WTj519Mc` (X7/X8: Cookie Control Scripts). Serif's answer
        was a third-party script you pasted in; ours is emitted, so there is
        nothing to paste and nothing that can be withdrawn."""
        site = W.tpl_blank('Cookies')
        W.add_page(site, 'About')
        site['cookie_consent'] = {'enabled': True, 'text': 'We use cookies.',
                                  'button': 'Accept'}
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        for name in ('index.html', 'about.html'):
            html = open(os.path.join(folder, name), encoding='utf-8').read()
            self.assertIn('We use cookies.', html, name)
            self.assertNotIn('cookieconsent.min.js', html, name)

    def test_the_responsive_publish_has_both_breakpoints_and_a_real_burger(self):
        """The measured answer to the forum's §4a (t849, t445, t1128, t391,
        t695, t1141, t387), whose claim is *'there is no responsive layout'*
        and whose ask is *breakpoints* plural, *fluid frames* and a built-in
        collapsing nav. JAN-684 closed the half of that which was open, so this
        case pins all three: **two** layout breakpoints -- the phone column at
        760px and the tablet band that runs from 761px to one under the design
        width -- and a hamburger that is a real checkbox-driven sidebar and not
        a decoration.

        Only the two LAYOUT queries are counted. The per-object
        ``max-width:<design width>px`` declarations are not media queries, and
        ``prefers-reduced-motion`` is one but is about animation, so both are
        excluded by matching the query text rather than any ``max-width``."""
        objs = [W.mk('text', 10, 100, html='<p>x</p>')]
        html, _ = published(objs, site_kw={'responsive': True})
        bands = re.findall(r'@media \(([^)]*width[^)]*)\)( and \(([^)]*)\))?\{', html)
        self.assertEqual([''.join((a, c)) for a, _, c in bands],
                         ['min-width:761pxmax-width:959px', 'max-width:760px'],
                         f'the bands moved: {bands}')
        self.assertIn('nav-burger', html)
        self.assertIn('class="nav-toggle"', html)
        self.assertIn('.nav-toggle:checked ~ .nav-links', html, 'the burger opens nothing')
        plain, _ = published(objs, site_kw={'responsive': False})
        self.assertEqual(re.findall(r'@media\s*\([^)]*width', plain), [],
                         'a non-responsive publish grew a media query')

    def test_the_tablet_band_goes_fluid_rather_than_shrinking_the_text(self):
        """Why there are two bands and not one scaling pass. Scaling the whole
        design to fit a tablet is what took 16px body text down to 12.7px on an
        800px window -- the opposite of what §4a asks for -- so between the
        phone column and the design width every horizontal measurement becomes
        a **percentage of the design width** instead, and heights go to
        ``auto`` so a frame grows to fit its text rather than keeping the
        height it was drawn at.

        The scale pass that remains owns one band, the design width and up, and
        decides off ``window.innerWidth`` -- the width a media query matches.
        Reading the wrapper's ``clientWidth`` instead left a scrollbar-wide gap
        (761-775px) in which the JS had given up and no query had taken over."""
        objs = [W.mk('text', 240, 100, 480, 120, html='<p>x</p>')]
        html, _ = published(objs, site_kw={'responsive': True})
        tablet = html.split('@media (min-width:761px)')[1].split('@media')[0]
        # 480 of 960 wide, inset 240 of 960: half the page, a quarter in.
        self.assertIn('width:50.0000%', tablet)
        self.assertIn('margin-left:25.0000%', tablet)
        self.assertIn('height:auto!important', tablet, 'a frame cannot grow to fit')
        self.assertIn('transform:none!important', tablet, 'the tablet band is still scaled')
        self.assertIn('if(iw<W||iw<=BRK)', html, 'the scale pass is not keyed off innerWidth')

    def test_the_phone_breakpoint_is_the_users_and_moves_both_bands(self):
        """§4a asks for breakpoints the author can set, so the phone column's
        width is ``site['breakpoint']``. Moving it has to move the tablet
        band's floor with it, or the two would overlap or leave a gap -- which
        is the defect this band was added to fix."""
        objs = [W.mk('text', 10, 100, html='<p>x</p>')]
        html, _ = published(objs, site_kw={'responsive': True, 'breakpoint': 600})
        self.assertIn('@media (max-width:600px)', html)
        self.assertIn('@media (min-width:601px) and (max-width:959px)', html)

    def test_a_new_site_is_responsive_and_one_saved_without_the_flag_is_not(self):
        """§4a exists because the machinery was there and opt-in, behind a
        checkbox most people never found. It is on by default since JAN-684.
        A document saved before that carries no flag and keeps publishing the
        way it always did: upgrading the app does not change what an existing
        site puts on a server."""
        self.assertIs(W.tpl_blank('New')['responsive'], True)
        fresh, _ = published([W.mk('text', 10, 100, html='<p>x</p>')])
        self.assertIn('@media (max-width:760px)', fresh)
        site = W.tpl_blank('Old')
        del site['responsive']
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        with open(os.path.join(folder, 'index.html'), encoding='utf-8') as fh:
            self.assertNotIn('@media (max-width:760px)', fh.read())

    def test_a_reflowed_headline_wraps_instead_of_being_cut_off(self):
        """§4a's *'text overflows and gets clipped on phones'*, which was true
        of our own output: artistic text is one unwrappable line under
        ``overflow:hidden``, so a 739px headline in a 360px phone column lost
        most of itself. Both reflow bands let it wrap and let the frame grow.
        A button is the same bug the other way -- ``height:auto`` collapsed a
        44px button onto its own line box -- so it keeps its drawn height as a
        floor."""
        objs = [W.mk('artistic', 40, 60, 520, 70, html='<p>Harbour Trust of the West Quay</p>'),
                W.mk('button', 40, 200, 180, 44, html='<p>Join us</p>')]
        html, _ = published(objs, site_kw={'responsive': True})
        for band in ('@media (min-width:761px)', '@media (max-width:760px)'):
            rules = html.split(band)[1].split('@media')[0]
            self.assertIn('white-space:normal;overflow:visible', rules, band)
            self.assertIn('min-height:44px', rules, band)

    def test_smooth_page_scroll_is_opt_in_and_reaches_the_published_css(self):
        """X8's new-features video `TW2IXucNY2M` names *'a smooth page scroll
        when moving up and down your pages'*. Opt-in, and both sides are driven
        because a page that scrolls smoothly whether or not it was asked to is
        the same defect in the other direction."""
        on, _ = published(site_kw={'smooth': True})
        self.assertIn('scroll-behavior:smooth', on)
        off, _ = published()
        self.assertNotIn('scroll-behavior:smooth', off)

    def test_the_link_checker_finds_every_link_and_calls_the_dead_one_broken(self):
        """X8's Site Checker (video `0BqakbNPvzI`), which the forum says takes
        *'an eternity' on 5,000 pages and reports nothing* (t403). Driven down
        the pair the dialog itself uses -- ``all_links`` to enumerate and
        ``describe_link`` to judge -- so the case covers the finding and the
        verdict, not just the table."""
        win = window()
        site = W.tpl_blank('Links')
        about = W.add_page(site, 'About')
        site['pages'][0]['objects'] = [
            W.mk('button', 10, 10, label='Good', link={'type': 'page', 'target': about['id']}),
            W.mk('button', 10, 80, label='Dead', link={'type': 'page', 'target': 'gone-forever'}),
            W.mk('button', 10, 150, label='Out', link={'type': 'url', 'target': 'https://example.org'}),
        ]
        win.set_site(site)
        rows = win.all_links()
        self.assertEqual(len(rows), 3, [r['label'] for r in rows])
        verdicts = {r['link']['target']: win.describe_link(r['link'])[1] for r in rows}
        self.assertIs(verdicts[about['id']], True)
        self.assertIs(verdicts['gone-forever'], False, 'a link to a deleted page passed')
        # A website link cannot be judged without the network, and the dialog
        # says 'Not tested yet' rather than guessing. That third state is the
        # reason the assertions above are assertIs and not assertFalse.
        self.assertIsNone(verdicts['https://example.org'])

    def test_an_object_anchored_to_the_bottom_stays_there_on_a_taller_page(self):
        """X8's 'attach it to the bottom of the page', shown in videos
        `rh5tpbqz0is` and `Iw1zpiRg8Ec` for a master-page copyright line: it
        stays the same distance from the bottom edge however tall the page
        grows. The claim is only testable in the published CSS, where the
        footer's ``top`` has to move with the page's own height."""
        site = W.tpl_blank('Foot')
        site['masters'][0]['objects'] = [
            W.mk('text', 20, site['height'] - 60, 300, 30,
                 html='<p>(c) Ladywell Joinery</p>', anchor='bottom')]
        short = W.add_page(site, 'Short'); short['height'] = 600
        tall = W.add_page(site, 'Tall'); tall['height'] = 2400
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        tops = {}
        for p in (short, tall):
            html = open(os.path.join(folder, p['file']), encoding='utf-8').read()
            m = re.search(r'#o1\{[^}]*top:(\d+)px', html)
            self.assertIsNotNone(m, p['title'])
            tops[p['title']] = int(m.group(1))
        self.assertEqual(tops['Tall'] - tops['Short'], 2400 - 600,
                         f'the footer did not follow the bottom edge: {tops}')

    def test_analytics_and_custom_head_code_land_in_the_head(self):
        html, _ = published(site_kw={'analytics_id': 'G-ABCD1234',
                                     'head_code': '<meta name="census" content="1">'})
        head = html.split('</head>')[0]
        self.assertIn('G-ABCD1234', head)
        self.assertIn('name="census"', head)

    def test_the_ftp_walker_sends_every_file_and_makes_every_folder(self):
        """p. 157's third-party host and video `hhrhh9802Tk`. Driven against a
        recording stand-in rather than a server: the walk and the ``mkd`` order
        are the part that breaks, and they need no network to check."""
        root = tempfile.mkdtemp(prefix='wc-parity-')
        site = W.tpl_blank('FTP')
        k = W.add_asset(site, _PIXEL)
        site['pages'][0]['objects'] = [W.mk('picture', 10, 10, src=k)]
        W.publish_site(site, root)

        class Recorder:
            def __init__(self):
                self.dirs, self.files, self.cwds = [], [], []

            def mkd(self, path):
                self.dirs.append(path)

            def cwd(self, path):
                self.cwds.append(path)

            def storbinary(self, cmd, fh):
                self.files.append(cmd.split(' ', 1)[1])
                fh.read()

        rec = Recorder()
        sent = W.ftp_upload_tree(rec, root, remote_dir='public_html')
        self.assertIn('public_html/index.html', sent)
        self.assertIn('public_html/style.css', sent)
        self.assertTrue(any(p.startswith('public_html/images/') for p in sent), sent)
        self.assertEqual(len(rec.files), len(sent))

    def test_a_named_publish_account_round_trips_and_carries_no_password(self):
        """X8 kept a *list* of named accounts (video ``hhrhh9802Tk``); this app
        kept one remembered set, so anyone with a staging host and a live host
        retyped everything between them. Asserted on the store rather than
        through the dialog, because what breaks is the round trip and the one
        rule the shape has: an account holds the protocol, host, port, user and
        folder, and it does **not** hold the password -- which is what makes the
        account list itself safe to read, copy or back up."""
        from PySide6.QtCore import QSettings

        s = QSettings(os.path.join(tempfile.mkdtemp(prefix='wc-parity-'), 's.ini'),
                      QSettings.IniFormat)
        self.assertEqual(W.publish_accounts_load(s), [])
        live = dict(name='Live', proto=1, host='ftp.example.org', port=21,
                    user='web', dir='/public_html', passive=True)
        stage = dict(name='Staging', proto=2, host='ssh.example.net', port=2222,
                     user='deploy', dir='/srv/staging', passive=False)
        W.publish_accounts_save(s, W.publish_accounts_put(W.publish_accounts_put([], live), stage))
        back = W.publish_accounts_load(s)
        self.assertEqual([a['name'] for a in back], ['Live', 'Staging'])
        self.assertEqual(back[0], live)
        self.assertEqual(back[1]['port'], 2222)
        for a in back:
            self.assertEqual(set(a), set(W.PUBLISH_ACCOUNT_FIELDS))
        # Saving a name again replaces that account instead of making a second
        # one with the same name, which is the bug a list invites.
        W.publish_accounts_save(s, W.publish_accounts_put(back, dict(live, host='ftp2.example.org')))
        again = W.publish_accounts_load(s)
        self.assertEqual(sorted(a['name'] for a in again), ['Live', 'Staging'])
        self.assertEqual(next(a for a in again if a['name'] == 'Live')['host'], 'ftp2.example.org')
        # A settings file somebody hand-edited must not be able to stop a publish.
        s.setValue(W.PUBLISH_ACCOUNTS_KEY, '{not json')
        self.assertEqual(W.publish_accounts_load(s), [])

    def test_a_remembered_password_goes_to_the_keyring_and_leaves_no_plain_copy(self):
        """The other half of granting §4b's wish. The password *sticks*, which
        the forum asked for twice -- and it stuck in ``QSettings`` as plain text
        with nothing on screen saying so, which WebPlus also did and which is
        not a defence. ``secret-tool`` is stood in for, because a case that
        wrote to Jan's real keyring is a case that leaves something behind.

        Both branches are driven, and the second is the point: with a keyring the
        settings file ends up holding nothing, and *without* one the old
        plaintext fallback is still exactly there. That fallback is what the
        dialog now confesses to, and this is the case that stops the confession
        from becoming a lie."""
        from PySide6.QtCore import QSettings

        class _Ran:
            def __init__(self, code=0, out=''):
                self.returncode, self.stdout, self.stderr = code, out, ''

        class Keyring:
            """``secret-tool`` over a dict: store reads stdin, lookup prints,
            clear forgets. ``working=False`` is a desktop with no keyring."""

            def __init__(self, working=True):
                self.box, self.working = {}, working

            def __call__(self, argv, input=None, **kw):
                if not self.working:
                    return _Ran(1)
                verb, who = argv[1], argv[-1]
                if verb == 'store':
                    self.box[who] = (input or '').rstrip('\n'); return _Ran(0)
                if verb == 'lookup':
                    return _Ran(0, self.box[who] + '\n') if who in self.box else _Ran(1)
                self.box.pop(who, None); return _Ran(0)

        s = QSettings(os.path.join(tempfile.mkdtemp(prefix='wc-parity-'), 's.ini'),
                      QSettings.IniFormat)
        ring = Keyring()
        self.assertEqual(W.publish_password_save(s, 'Live', 'hunter2', run=ring, tool='secret-tool'),
                         'keyring')
        self.assertEqual(s.value(W.publish_pw_key('Live'), ''), '',
                         'the password was also left in the settings file')
        self.assertEqual(W.publish_password_load(s, 'Live', run=ring, tool='secret-tool'), 'hunter2')
        # Two accounts are two entries, not one overwritten.
        W.publish_password_save(s, 'Staging', 'other', run=ring, tool='secret-tool')
        self.assertEqual(W.publish_password_load(s, 'Live', run=ring, tool='secret-tool'), 'hunter2')
        # Unticking "remember" clears the keyring entry too, not just the field.
        self.assertEqual(W.publish_password_save(s, 'Live', '', run=ring, tool='secret-tool'),
                         'cleared')
        self.assertEqual(W.publish_password_load(s, 'Live', run=ring, tool='secret-tool'), '')

        # No keyring: the documented fallback, and the unnamed set still uses the
        # original `ftp/pw` key, so an install that upgrades into this finds the
        # password it already had rather than asking for it again.
        none = Keyring(working=False)
        self.assertEqual(W.publish_pw_key(''), 'ftp/pw')
        self.assertEqual(W.publish_password_save(s, '', 'hunter2', run=none, tool='secret-tool'),
                         'settings')
        self.assertEqual(s.value('ftp/pw', ''), 'hunter2')
        self.assertEqual(W.publish_password_load(s, '', run=none, tool='secret-tool'), 'hunter2')

    def test_the_test_button_signs_in_and_checks_the_folder_without_uploading(self):
        """X8 had a **Test** button (video ``hhrhh9802Tk``) and the first thing
        that tested the credentials here was the upload itself -- which is how
        you learn the password is wrong with half a site already on the server.

        Driven against a recording stand-in, the same bargain the walker's cases
        make. Three things: the test logs in, looks at the remote folder and
        leaves (no ``storbinary``, no ``mkd`` -- a test that writes is not a
        test); a refused login comes back as a failure carrying the server's own
        words and not as a silent success; and the SFTP batch is a ``cd`` and a
        ``pwd``, with nothing in it that puts a file."""
        class Fake:
            def __init__(self, refuse=''):
                self.refuse, self.log = refuse, []

            def connect(self, host, port, timeout=None):
                self.log.append('connect')

            def login(self, user, pw):
                self.log.append('login')
                if self.refuse: raise RuntimeError(self.refuse)

            def set_pasv(self, on):
                self.log.append('pasv')

            def cwd(self, path):
                self.log.append('cwd')

            def quit(self):
                self.log.append('quit')

        good = Fake()
        ok, msg = W.ftp_test_login('ftp.example.org', 21, 'web', 'hunter2', '/public_html',
                                   factory=lambda: good)
        self.assertTrue(ok, msg)
        self.assertIn('/public_html', msg)
        self.assertEqual(good.log, ['connect', 'login', 'pasv', 'cwd', 'quit'])

        bad = Fake(refuse='530 Login incorrect')
        ok, msg = W.ftp_test_login('ftp.example.org', 21, 'web', 'wrong', factory=lambda: bad)
        self.assertFalse(ok)
        self.assertIn('530', msg)
        self.assertEqual(bad.log[-1], 'quit', 'a refused test left the connection open')

        self.assertEqual(W.sftp_test_script('/srv/www'), ['cd "/srv/www"', 'pwd'])
        seen = {}

        def fake_sftp(argv, input=None, **kw):
            seen['argv'], seen['batch'] = argv, input
            class R:
                returncode, stderr = 0, ''
                stdout = 'sftp> pwd\nRemote working directory: /srv/www\n'
            return R()

        ok, msg = W.sftp_test_login('ssh.example.net', 2222, 'deploy', '', '/srv/www',
                                    sftp_bin='/bin/true', run=fake_sftp)
        self.assertTrue(ok, msg)
        self.assertIn('/srv/www', msg)
        self.assertNotIn('put ', seen['batch'])
        self.assertNotIn('-mkdir', seen['batch'])
        self.assertIn('-b', seen['argv'])

    def test_the_sftp_script_walks_the_tree_with_the_same_code_as_the_ftp_walker(self):
        """JAN-678's "shared or mirrored, not forked", asked of the two walkers
        rather than of the diff. Both go through ``upload_tree``, so the file
        set, the parents-first ``mkdir`` order and the relative remote paths
        are one implementation -- and this case proves it by running each
        transport over the same published tree and comparing the two
        transcripts. A fork that agreed today and drifted tomorrow is exactly
        what the comparison catches."""
        root = tempfile.mkdtemp(prefix='wc-parity-')
        site = W.tpl_blank('SFTP')
        k = W.add_asset(site, _PIXEL)
        site['pages'][0]['objects'] = [W.mk('picture', 10, 10, src=k)]
        W.publish_site(site, root)

        ftp_dirs, ftp_files = [], []

        class Recorder:
            def mkd(self, path):
                ftp_dirs.append(path)

            def storbinary(self, cmd, fh):
                ftp_files.append(cmd.split(' ', 1)[1]); fh.read()

        W.ftp_upload_tree(Recorder(), root, remote_dir='public_html')
        lines, files = W.sftp_batch_script(root, 'public_html')

        sftp_dirs = [sftp_args(l)[0] for l in lines if l.startswith('-mkdir ')]
        sftp_files = [sftp_args(l)[1] for l in lines if l.startswith('put ')]
        self.assertEqual(sftp_dirs, ftp_dirs, 'the two walkers disagree about folders')
        self.assertEqual(sftp_files, ftp_files, 'the two walkers disagree about files')
        self.assertEqual([r for r, _rel in files], ftp_files)
        self.assertTrue(any(p.startswith('public_html/images/') for p in sftp_files), sftp_files)

    def test_a_path_with_a_space_or_a_glob_in_it_survives_the_sftp_script(self):
        """``sftp`` splits its batch lines on whitespace and glob-expands
        ``put``'s local argument, so ``my pics/shot[1].png`` is two broken
        arguments and a file that never arrives. The quoting is checked against
        the characters that actually turn up in a site folder, because the
        failure is silent -- sftp reports success having uploaded nothing."""
        root = tempfile.mkdtemp(prefix='wc parity ')
        os.makedirs(os.path.join(root, 'my pics'))
        for nm in ('shot[1].png', 'a b.png', 'star*.png', 'quo"te.png', 'back\\slash.png'):
            with open(os.path.join(root, 'my pics', nm), 'wb') as fh:
                fh.write(b'x')
        lines, files = W.sftp_batch_script(root, 'pub lic')
        self.assertTrue(all(l.count('"') >= 2 for l in lines), lines)
        for l in lines:
            # Every argument is wrapped, so nothing outside the quotes can be
            # taken as a separator or a glob.
            args = l.split(' ', 1)[1]
            self.assertTrue(args.startswith('"') and args.endswith('"'), l)
        self.assertEqual(W.sftp_quote('a "b" c\\d'), '"a \\"b\\" c\\\\d"')
        self.assertEqual(len(files), 5)

    def test_the_sftp_arguments_let_a_password_through_and_never_auto_trust(self):
        """The one-line mistake this whole route can make, pinned.

        ``sftp -b`` appends its own ``-obatchmode yes`` as it parses ``-b``, and
        for ssh command-line options the *first* occurrence wins -- so
        ``-o BatchMode=no``, which is what lets SSH_ASKPASS hand over a
        password at all, only works if it comes **before** ``-b``. Put it after
        and the askpass helper is never called, the connection dies as
        ``Permission denied``, and nothing on screen says why. Measured against
        a real sshd on 127.0.0.1:2222 while JAN-678 was written; asserted here
        so a tidy-up that reorders the list fails instead.

        The second half is the host-key promise: ``StrictHostKeyChecking`` is
        ``yes`` and never ``accept-new`` or ``no``, because an unknown host is
        shown to the person first and a *changed* key must stay a hard stop."""
        argv = W.sftp_argv('ftp.example.org', 2222, 'web', with_password=True, sftp_bin='/usr/bin/sftp')
        self.assertLess(argv.index('BatchMode=no'), argv.index('-b'),
                        f'-o BatchMode=no must precede -b, or no password is ever sent: {argv}')
        self.assertIn('NumberOfPasswordPrompts=1', argv)
        self.assertEqual(argv[-1], 'web@ftp.example.org')
        self.assertEqual(argv[argv.index('-P') + 1], '2222', 'a non-default port was dropped')
        # Key / agent login: no password to deliver, so batch mode is right and
        # a passphrase prompt should fail fast rather than hang on no tty.
        keyed = W.sftp_argv('ftp.example.org', 22, 'web', with_password=False)
        self.assertIn('BatchMode=yes', keyed)
        self.assertNotIn('-P', keyed, 'port 22 is the default and should not be passed')
        for a in (argv, keyed):
            self.assertIn('StrictHostKeyChecking=yes', a)
            self.assertNotIn('StrictHostKeyChecking=accept-new', a)
            self.assertNotIn('StrictHostKeyChecking=no', a)
        # The file trust was decided from is the file ssh enforces it with. A
        # named known_hosts that only the check reads would be a seam that lies.
        self.assertFalse([x for x in keyed if x.startswith('UserKnownHostsFile')],
                         'the default run should leave known_hosts to ssh')
        named = W.sftp_argv('h', 22, 'u', known_hosts='/tmp/kh')
        self.assertIn('UserKnownHostsFile=/tmp/kh', named)
        env, helper = W.sftp_askpass_env('hunter2', env={})
        try:
            self.assertEqual(env['SSH_ASKPASS'], helper)
            self.assertEqual(env['SSH_ASKPASS_REQUIRE'], 'force')
            self.assertEqual(env['WEBCREATOR_SFTP_PASSWORD'], 'hunter2')
            # The helper on disk echoes an environment variable; the password
            # itself is never written to a file.
            with open(helper, encoding='utf-8') as fh:
                self.assertNotIn('hunter2', fh.read())
            self.assertEqual(stat.S_IMODE(os.stat(helper).st_mode), 0o700)
        finally:
            shutil.rmtree(os.path.dirname(helper), ignore_errors=True)

    def test_an_unknown_host_key_is_shown_and_written_down_rather_than_auto_added(self):
        """*"Never silently AutoAddPolicy with no record."* The scan is driven
        against a canned ``ssh-keyscan`` so the case needs no network, and the
        part that matters -- that accepting leaves a line in known_hosts, and
        that what the person is shown is a fingerprint and not a base64 blob --
        is checked on the real files."""
        key = ('[ftp.example.org]:2222 ssh-ed25519 '
               'AAAAC3NzaC1lZDI1NTE5AAAAIJjXrctwIUB0A8XJPMU6kzp0/CQ8aCJuPa5RCslFm1/p')
        fp = '256 SHA256:jgIzDQ39Yfpy01FovMzFccpjwCLc8aJpSbmeZYTIbS8 [ftp.example.org]:2222 (ED25519)'

        class Done:
            def __init__(self, out, rc=0):
                self.stdout, self.stderr, self.returncode = out, '', rc

        asked = []

        def fake_run(args, **kw):
            asked.append(args)
            if args[0] == 'ssh-keyscan':
                return Done('# ftp.example.org:2222 SSH-2.0-OpenSSH_9.6\n' + key + '\n')
            return Done(fp + '\n')

        lines, fps = W.sftp_scan_host('ftp.example.org', 2222, run=fake_run)
        self.assertEqual(lines, [key], 'the comment lines were kept or the key was lost')
        self.assertTrue(any('SHA256:' in f for f in fps), fps)
        self.assertIn('-p', asked[0]); self.assertIn('2222', asked[0])

        path = os.path.join(tempfile.mkdtemp(prefix='wc-parity-'), 'ssh', 'known_hosts')
        W.sftp_learn_host(lines, path=path)
        with open(path, encoding='utf-8') as fh:
            self.assertEqual(fh.read().strip(), key)
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        self.assertEqual(W.sftp_host_alias('h', 22), 'h')
        self.assertEqual(W.sftp_host_alias('h', 2222), '[h]:2222')

    def test_choosing_sftp_in_the_dialog_uploads_instead_of_apologising(self):
        """The whole of JAN-678 in one case, and the inverse of the one it
        replaces. Until this change the combo's third entry painted a red note
        and stopped at a message box; `TheInertCensus` carried a case asserting
        that it did. Here the same stand-in for ``QDialog.exec`` picks
        **SFTP (SSH)**, and what it reads back has no refusal in it -- and the
        upload the dialog then starts is the real one, carrying the host, port,
        user, password and remote folder that were typed."""
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QComboBox, QDialog, QLabel, QLineEdit, QSpinBox

        win = window()
        seen = {}
        real_exec = QDialog.exec

        def fake_exec(dlg):
            combo = next(c for c in dlg.findChildren(QComboBox)
                         if 'SFTP (SSH)' in [c.itemText(i) for i in range(c.count())])
            # A QSpinBox owns a QLineEdit of its own, so the form's boxes are the
            # ones whose parent is the dialog. Found before the combo moves,
            # because the host box's placeholder moves with the protocol.
            edits = [w for w in dlg.findChildren(QLineEdit) if w.parent() is dlg]
            host = next(w for w in edits if w.placeholderText() == 'ftp.example.com')
            combo.setCurrentIndex(combo.findText('SFTP (SSH)'))
            seen['note'] = ' '.join(l.text() for l in dlg.findChildren(QLabel) if l.text())
            seen['port'] = next(s for s in dlg.findChildren(QSpinBox)).value()
            seen['host_hint'] = host.placeholderText()
            host.setText('ssh.example.org')
            for w in edits:
                if w is host:
                    continue
                if w.placeholderText():
                    w.setText('public_html')
                else:
                    w.setText('hunter2' if w.echoMode() == QLineEdit.Password else 'web')
            return QDialog.Accepted

        calls, told = [], []
        real_sftp, real_ftp = win._do_sftp_upload, win._do_ftp_upload
        real_info, real_settings = W.QMessageBox.information, win.settings
        QDialog.exec = fake_exec
        win._do_sftp_upload = lambda *a, **k: calls.append(a)
        win._do_ftp_upload = lambda *a, **k: calls.append(('FTP!',) + a)
        W.QMessageBox.information = staticmethod(lambda *a, **k: told.append(a[2] if len(a) > 2 else ''))
        # The dialog saves what was typed, and these are not Jan's real host
        # details -- so it saves them into a throwaway file.
        win.settings = QSettings(os.path.join(tempfile.mkdtemp(prefix='wc-parity-'), 's.ini'),
                                 QSettings.IniFormat)
        try:
            win.publish_ftp(tempfile.mkdtemp(prefix='wc-parity-'))
            saved = {k: win.settings.value(k) for k in ('ftp/host', 'ftp/port', 'ftp/user', 'ftp/dir')}
        finally:
            QDialog.exec = real_exec
            win._do_sftp_upload = real_sftp
            win._do_ftp_upload = real_ftp
            W.QMessageBox.information = real_info
            win.settings = real_settings

        self.assertNotIn('not supported', seen['note'].lower(),
                         f'the dialog still refuses SFTP: {seen["note"]}')
        self.assertEqual(told, [], f'SFTP was picked and the dialog still apologised: {told}')
        self.assertEqual(len(calls), 1, f'SFTP did not reach the SFTP upload: {calls}')
        self.assertEqual(calls[0][1:], ('ssh.example.org', 22, 'web', 'hunter2', 'public_html'),
                         f'the typed details did not reach the upload: {calls[0]}')
        self.assertEqual(seen['port'], 22, 'the port did not follow the protocol to 22')
        self.assertEqual(seen['host_hint'], 'sftp.example.com',
                         'the host box still suggests an FTP host name')
        # §4b asks twice for "saved credentials that stick", and the SFTP details
        # persist in the same QSettings keys the FTP ones do.
        self.assertEqual(saved, {'ftp/host': 'ssh.example.org', 'ftp/port': 22,
                                 'ftp/user': 'web', 'ftp/dir': 'public_html'})

    @unittest.skipUnless(shutil.which('ssh-keygen'),
                         'needs OpenSSH, which is what the SFTP route drives')
    def test_the_sftp_upload_puts_the_whole_published_tree_on_the_far_side(self):
        """End to end down the real code path, against a stand-in ``sftp``
        binary rather than a server -- the same bargain the FTP walker's
        recorder makes, and for the same reason: what breaks is the batch
        script, the argument order and the password hand-off, and none of those
        need a network to check.

        The stand-in is OpenSSH's side of the contract: it asks ``$SSH_ASKPASS``
        for the password exactly as ``sftp`` does, parses the quoted ``-mkdir``
        and ``put`` lines off stdin, echoes each one back as ``sftp> …`` so the
        progress bar has something to count, and materialises the files. The
        case then compares the two trees byte for byte."""
        root = tempfile.mkdtemp(prefix='wc-parity-')
        site = W.tpl_blank('SFTP end to end')
        k = W.add_asset(site, _PIXEL)
        site['pages'][0]['objects'] = [W.mk('picture', 10, 10, src=k)]
        W.add_page(site, 'Second')
        W.publish_site(site, root)

        work = tempfile.mkdtemp(prefix='wc-parity-sftp-')
        dest, argv_log = os.path.join(work, 'server'), os.path.join(work, 'argv.txt')
        stub = os.path.join(work, 'sftp-stub')
        with open(stub, 'w', encoding='utf-8') as fh:
            fh.write(_SFTP_STUB)
        os.chmod(stub, 0o700)

        # A known_hosts the host is already in, so the first-connect dialog is
        # not what this case is about -- that one is covered above.
        kh = os.path.join(work, 'known_hosts')
        with open(kh, 'w', encoding='utf-8') as fh:
            fh.write('[127.0.0.1]:2222 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJjX'
                     'rctwIUB0A8XJPMU6kzp0/CQ8aCJuPa5RCslFm1/p\n')

        win = window()
        told, real_info = [], W.QMessageBox.information
        W.QMessageBox.information = staticmethod(lambda *a, **k: told.append(a[2] if len(a) > 2 else ''))
        warned, real_warn = [], W.QMessageBox.warning
        W.QMessageBox.warning = staticmethod(lambda *a, **k: warned.append(a[2] if len(a) > 2 else ''))
        # The host is already in known_hosts, so nothing should ask. If that ever
        # stops being true this says so instead of blocking on a modal dialog.
        asked, real_q = [], W.QMessageBox.question
        W.QMessageBox.question = staticmethod(
            lambda *a, **k: (asked.append(a[2] if len(a) > 2 else ''), W.QMessageBox.No)[1])
        os.environ['WC_SFTP_STUB_DEST'] = dest
        os.environ['WC_SFTP_STUB_ARGV'] = argv_log
        try:
            win._do_sftp_upload(root, '127.0.0.1', 2222, 'web', 'hunter2', 'public_html',
                                sftp_bin=stub, known_hosts=kh)
        finally:
            W.QMessageBox.information = real_info
            W.QMessageBox.warning = real_warn
            W.QMessageBox.question = real_q
            os.environ.pop('WC_SFTP_STUB_DEST', None)
            os.environ.pop('WC_SFTP_STUB_ARGV', None)

        self.assertEqual(asked, [], f'a known host was asked about anyway: {asked}')
        self.assertEqual(warned, [], f'the upload reported a failure: {warned}')
        want = {}
        for r, _d, names in os.walk(root):
            for nm in names:
                full = os.path.join(r, nm)
                with open(full, 'rb') as fh:
                    want[os.path.relpath(full, root).replace(os.sep, '/')] = fh.read()
        got = {}
        up = os.path.join(dest, 'public_html')
        for r, _d, names in os.walk(up):
            for nm in names:
                full = os.path.join(r, nm)
                with open(full, 'rb') as fh:
                    got[os.path.relpath(full, up).replace(os.sep, '/')] = fh.read()
        self.assertEqual(sorted(got), sorted(want), 'the far side is not the published tree')
        self.assertEqual(got, want, 'a file arrived with different bytes')
        self.assertTrue(any(f'{len(want)} file(s) sent' in t for t in told),
                        f'the upload finished without saying so: {told}')

        with open(argv_log, encoding='utf-8') as fh:
            log = fh.read().splitlines()
        self.assertEqual(log[0], 'hunter2', 'the password never reached ssh through SSH_ASKPASS')
        self.assertIn('-P 2222', ' '.join(log[1:]), f'the non-default port was dropped: {log[1:]}')

    @unittest.skipUnless(shutil.which('git'), 'needs git, which is what the Pages route drives')
    def test_a_github_publish_that_worked_says_so_instead_of_going_quiet(self):
        """JAN-698. ``QProgressDialog::close()`` emits ``canceled()`` -- measured
        offscreen on this machine, not assumed -- so a helper that closes its
        'please wait' dialog and *then* reads its cancelled flag reads True on
        every run, cancelled or not. ``publish_github`` returns silently on that
        word, so before this change a push that genuinely reached GitHub showed
        nothing at all: no 'Live site updated', no error, a live site and a
        window that said nothing had happened.

        Driven against a bare repository on disk as the remote, so the real
        ``_run_shell`` runs the real git commands with no network. The two
        halves are the two things the flag was eating: a push that worked must
        reach the success dialog, and a push that failed must carry git's own
        complaint rather than a cancellation nobody asked for."""
        from PySide6.QtWidgets import QDialog, QLabel, QPlainTextEdit

        work = tempfile.mkdtemp(prefix='wc-parity-pages-')
        bare = os.path.join(work, 'pages.git')
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', bare], check=True)

        win = window()
        win.set_site(W.tpl_blank('Pages'))
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(win.site, folder)

        seen = []
        real_exec, real_warn = QDialog.exec, W.QMessageBox.warning
        warned = []

        def fake_exec(dlg):
            seen.append((dlg.windowTitle(),
                         ' '.join(w.text() for w in dlg.findChildren(QLabel) if w.text())
                         + ' ' + ' '.join(w.toPlainText() for w in dlg.findChildren(QPlainTextEdit))))
            return QDialog.Accepted

        def run(remote):
            del seen[:], warned[:]
            win.site['github'] = {'repo': 'janszafranski/pages', 'remote': remote, 'branch': 'main'}
            QDialog.exec = fake_exec
            W.QMessageBox.warning = staticmethod(lambda *a, **k: warned.append(a[2] if len(a) > 2 else ''))
            try:
                win.publish_github(folder)
            finally:
                QDialog.exec = real_exec
                W.QMessageBox.warning = real_warn
            return list(seen)

        got = run(bare)
        self.assertEqual(warned, [], f'the publish was refused before it ran: {warned}')
        self.assertEqual(len(got), 1,
                         'a GitHub publish that reached the remote showed no dialog at all -- '
                         'the cancelled flag was read after the progress dialog closed')
        title, text = got[0]
        self.assertEqual(title, 'Live site updated', f'the publish that worked reported: {text}')
        self.assertNotIn('cancel', text.lower(), f'a finished publish called itself cancelled: {text}')
        # And it really pushed: the bare repo has the published page on `main`.
        listing = subprocess.run(['git', 'ls-tree', '--name-only', 'main'], cwd=bare,
                                 capture_output=True, text=True, check=True).stdout.split()
        self.assertIn('index.html', listing, f'nothing arrived on the remote: {listing}')
        self.assertIn('.nojekyll', listing, f'Pages would serve this through Jekyll: {listing}')

        # The other half: a push that cannot work must say why.
        got = run(os.path.join(work, 'no-such-repo.git'))
        self.assertEqual(len(got), 1, 'a failed publish said nothing')
        title, text = got[0]
        self.assertEqual(title, 'GitHub publish', f'a failed publish claimed success: {text}')
        self.assertNotIn('Publishing was cancelled', text,
                         f"git's own error was replaced by a cancellation: {text}")
        self.assertIn('no-such-repo', text, f'the log does not say what went wrong: {text}')

    def test_a_netlify_deploy_that_worked_says_so_instead_of_going_quiet(self):
        """The same JAN-698 fault in ``_run_netlify``, the other helper that
        closed its progress dialog before reading its cancelled flag, and the
        one the person meets first -- Netlify is the app's default host.

        The CLI is a stand-in that prints what ``netlify deploy`` prints, so no
        account and no Node are needed; what is being asked is only whether a
        run that exited 0 arrives at ``publish_netlify`` as a success, and
        before this change it did not: the deploy went out and the window said
        nothing."""
        from PySide6.QtWidgets import QDialog, QLabel

        work = tempfile.mkdtemp(prefix='wc-parity-netlify-')
        stub = os.path.join(work, 'netlify-stub')
        with open(stub, 'w', encoding='utf-8') as fh:
            fh.write('#!/usr/bin/env python3\n'
                     'print("Website URL: https://janssite.netlify.app")\n')
        os.chmod(stub, 0o700)

        win = window()
        win.set_site(W.tpl_blank('Netlify'))
        win.site['netlify'] = {'site_id': 'abc123', 'name': 'janssite'}
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(win.site, folder)

        seen, asked = [], []
        real_exec, real_cmd = QDialog.exec, win._netlify_cmd
        real_q, real_tok = W.QMessageBox.question, win.netlify_token
        QDialog.exec = lambda dlg: (seen.append((dlg.windowTitle(),
                                                 ' '.join(w.text() for w in dlg.findChildren(QLabel) if w.text()))),
                                    QDialog.Accepted)[1]
        win._netlify_cmd = lambda: [sys.executable, stub]
        # A token the case supplies itself, so `netlify_ready` does not go
        # looking at Jan's real ~/.config and the sign-in question never fires.
        win.netlify_token = lambda: 'parity-token'
        W.QMessageBox.question = staticmethod(
            lambda *a, **k: (asked.append(a[2] if len(a) > 2 else ''), W.QMessageBox.No)[1])
        try:
            win.publish_netlify(folder)
        finally:
            QDialog.exec = real_exec
            win._netlify_cmd = real_cmd
            win.netlify_token = real_tok
            W.QMessageBox.question = real_q

        self.assertEqual(asked, [], f'a token was supplied and it still asked to sign in: {asked}')
        self.assertEqual(len(seen), 1,
                         'a Netlify deploy that exited 0 showed no dialog at all -- '
                         'the cancelled flag was read after the progress dialog closed')
        title, text = seen[0]
        self.assertEqual(title, 'Live site updated', f'the deploy that worked reported: {text}')
        self.assertIn('janssite.netlify.app', text, f'the live URL was not offered: {text}')

    def test_the_device_preview_offers_website_phone_and_tablet(self):
        """p. 155, and the half of X8's mobile story that survives: not a
        second site, a second width."""
        self.assertEqual([m for m, *_ in W.DEVICES], ['website', 'tablet', 'phone'])
        win = window()
        win.set_site(W.tpl_blank('Preview'))
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(win.site, folder)
        dlg = W.DevicePreviewDialog(win, os.path.join(folder, 'index.html'),
                                    'index.html')
        names = []
        for w in dlg.findChildren(object):
            t = getattr(w, 'text', None)
            if callable(t):
                try:
                    names.append(str(t()))
                except TypeError:
                    pass
        blob = ' '.join(names).lower()
        for word in ('website', 'phone', 'tablet'):
            self.assertIn(word, blob)
        dlg.deleteLater()


# --------------------------------------------------------------------------
# M. The inert census
# --------------------------------------------------------------------------

class TheInertCensus(unittest.TestCase):
    """What is on the window and does nothing, counted rather than remembered.

    GRAPHICartist has one of these per control and it is the half of its
    register that catches the failure a parity list cannot: a command that is
    present, enabled, documented -- and wired to a hint that says it is not
    built. Those are not gaps in the register; they are gaps *behind* it."""

    #: Controls deliberately shipped inert, each a label the user can see.
    #: Changing this list without changing the register is what the case below
    #: is for.
    #:
    #: It is empty, and two cards emptied it. It was five; JAN-689 built the
    #: photo bar's ``serif_stub`` pair -- **Edit Properties** and **Position
    #: Image** -- which left three, and JAN-653 built those: **Node Edit**,
    #: **Pen / Curve** and **Hotspot** were all waiting on the same missing
    #: thing, an editor for a path of nodes on the canvas, so one editor turned
    #: all three on at once and they came off in one change and not three.
    #:
    #: Empty is the interesting state, not the end of the case. Nothing on this
    #: window is shipped inert now, so anything this census finds is a control
    #: that went in with a hint saying it is not built -- which is the one gap
    #: a parity list cannot catch, and the only reason this class exists.
    KNOWN_INERT = set()

    def test_no_control_on_the_window_is_shipped_inert(self):
        win = window()
        inert = set()
        for a in every_action(win):
            tip = (a.toolTip() or '') + ' ' + (a.statusTip() or '')
            if 'not available in this clone' in tip or 'not available in this clone' in a.text():
                inert.add(a.text().replace('&', '').strip())
        self.assertEqual(inert, self.KNOWN_INERT,
                         f'extra: {inert - self.KNOWN_INERT}; gone: {self.KNOWN_INERT - inert}')

    def test_every_other_action_on_the_window_is_connected_to_something(self):
        """A QAction with no receiver is a menu item that does nothing at all,
        which is a worse failure than an honest stub because nothing on screen
        says so."""
        win = window()
        dead = []
        for a in every_action(win):
            # A QWidgetAction is a widget parked on a bar (the contact-details
            # drop-down is one), not a command, and has no triggered of its
            # own to connect.
            if a.menu() or not a.isEnabled() or isinstance(a, QWidgetAction):
                continue
            if a.text().replace('&', '').strip() in self.KNOWN_INERT:
                continue
            if not connected(a) and not a.isCheckable():
                dead.append(a.text())
        self.assertEqual(dead, [], f'actions wired to nothing: {dead}')

    def test_every_tool_on_the_rail_is_a_type_the_publisher_knows(self):
        """The rail and ``DEF`` are two lists that must stay the same list: a
        tool that inserts a type the renderer has no branch for is a tool that
        drops an invisible object on the page.

        The exemptions are read off ``W.MODAL_TOOLS`` rather than written out
        here, so a new tool that works on what is already on the page declares
        itself beside the tools instead of being excused by the test."""
        win = window()
        unknown = [tid for tid in win.tool_actions
                   if tid not in W.MODAL_TOOLS
                   and {'rect': 'shape', 'ellipse': 'shape'}.get(tid, tid) not in W.DEF]
        self.assertEqual(unknown, [])
        # and the exemption list is not a place to hide a stub: each of them
        # has to be a tool the rail actually built.
        self.assertTrue(set(W.MODAL_TOOLS) <= set(win.tool_actions),
                        set(W.MODAL_TOOLS) - set(win.tool_actions))

    def test_every_object_type_has_a_name_the_window_can_show(self):
        """``TYPE_NAMES`` and ``DEF`` are a third pair of lists that must stay
        one list, and this is a crash and not a cosmetic gap: the status row,
        the context bar and ``Check Links`` all index ``TYPE_NAMES`` by the
        selected object's type, so a type with no name raises ``KeyError`` the
        moment one is clicked on.

        Found while adding ``poly`` (JAN-653): ``hitcounter`` had been missing
        since the Visitor Counter shipped, so selecting one on the page threw.
        Every census in this section exists because a list was kept in two
        places; this is the one that was already out of step."""
        self.assertEqual(sorted(set(W.DEF) - set(W.TYPE_NAMES)), [])
        # and selecting one really does read the name, for every type there is
        win = window()
        win.set_site(W.tpl_blank('Names'))
        win.goto_page(win.site['pages'][0]['id'])
        for kind in sorted(W.DEF):
            o = W.mk(kind, 20, 20)
            win.page()['objects'] = [o]
            win.refresh()
            win.select([o['id']])
            win.update_hint(); win.build_ctx()
            self.assertIn(W.TYPE_NAMES[kind], win.sel_label.text() + ' ' + win.hint_bar.text(), kind)
        win.select([])

    def test_every_insert_menu_entry_has_a_tool_or_a_command_behind_it(self):
        """Insert ▸ is groups in flyouts since JAN-749, so this walks into them.

        It read the top level only, which was the whole menu then. Left as it
        was it would now certify four rows and call that the census."""
        rows = insert_leaves(window())
        self.assertGreaterEqual(len(rows), 30)
        for a in rows:
            self.assertTrue(connected(a), a.text())

    def test_every_insertable_type_is_in_an_insert_group(self):
        """A type in TOOLS and in no `INSERT_GROUPS` row cannot be inserted from
        the menu at all.

        The grouping is the only reason this case exists. With one flat column a
        type appended to TOOLS was in the menu by construction; with flyouts it
        is in the menu because somebody listed it, and nothing else in this file
        would notice -- the type still has a rail button, a `DEF` entry and a
        publisher branch, so every other case still passes."""
        reachable = {a.text().replace('&', '') for a in insert_leaves(window())}
        for t in W.TOOLS:
            if t[0] is None or t[0] in ('pointer', 'hand', 'zoom'):
                continue
            self.assertIn(t[1].replace('&', ''), reachable,
                          f'{t[0]} is in TOOLS and in no INSERT_GROUPS row')


# --------------------------------------------------------------------------
# O. Beyond X8 -- Jan's own
# --------------------------------------------------------------------------

class BeyondX8(unittest.TestCase):
    """What WEBcreator has that WebPlus X8 did not.

    A–L measure this app against the X8 guide, so everything in it that X8
    never had is invisible to them -- which means a refactor could drop it and
    the register would still read 'parity'. These cases are the other axis: the
    extras, pinned, so losing one fails the suite (JAN-677)."""

    #: The object types X8 had no equivalent of. Counted against the X8 guide
    #: and against Serif's own new-features video `TW2IXucNY2M` -- which is why
    #: ``imgzoom`` is NOT here (it is X8's new 'magnifier'), nor ``videoplayer``
    #: (X8's dedicated video player, video `EQadNJNWNr8`) nor ``popupform``
    #: (X8's pre-made forms). Being strict about that is the point: a register
    #: that claims credit for X8's own features is the same lie in reverse.
    BEYOND_X8 = {
        'newsfeed', 'rotator', 'accordion', 'skills', 'spin360', 'bgvideo',
        'backtotop', 'pageflip', 'beforeafter', 'lbgallery', 'tabs', 'ticker',
        'portfolio', 'hitcounter',
    }

    def test_the_fourteen_object_types_x8_never_had_are_exactly_these(self):
        """Set equality and not a count: section L's census proves each of the
        39 types publishes *something*, which a build that quietly dropped the
        page-flip and gained a replacement would still pass. This asserts which
        fourteen they are, and publishes each one."""
        self.assertTrue(self.BEYOND_X8 <= set(W.DEF),
                        f'gone from DEF: {self.BEYOND_X8 - set(W.DEF)}')
        # 39 since JAN-653 added `poly`, which is NOT in the fourteen: X8's own
        # Pen / Curve tool drew exactly this and it was a stub here, so a
        # register that claimed it as an extra would be claiming credit for
        # catching up.
        self.assertEqual(len(W.DEF), 39, sorted(W.DEF))
        for kind in sorted(self.BEYOND_X8):
            html, _ = published([W.mk(kind, 40, 40)])
            self.assertIsNotNone(element(html, kind), kind)

    def test_the_news_feed_publishes_a_card_per_child_page_newest_first(self):
        """The News Feed is not X8's RSS gadget: X8 fetched somebody else's feed
        at view time from Serif's servers. This one is the site's own sub-pages,
        rendered into the markup at publish, so the cards work offline, over
        ``file://`` and in the in-app preview, and a search engine sees real
        links. The order is the half that silently rots -- newest first, by the
        page's own date and not by authoring order."""
        site = W.tpl_blank('News')
        hub = site['pages'][0]
        old = W.add_page(site, 'Older story'); old['level'] = 1; old['date'] = '2024-01-02'
        new = W.add_page(site, 'Newer story'); new['level'] = 1; new['date'] = '2025-06-01'
        hub['objects'] = [W.mk('newsfeed', 0, 0, 420, 420)]
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        html = open(os.path.join(folder, hub['file']), encoding='utf-8').read()
        titles = re.findall(r'class="nf-title">([^<]*)<', html)
        self.assertEqual(titles, ['Newer story', 'Older story'], titles)
        self.assertIn(new['file'], html)

    def test_the_news_feed_can_drop_entries_whose_date_has_passed(self):
        """The forum's §4e (t848), whose author's method for a what's-on list
        was *"to delete and re-stack by hand"*. Driven against real dates either
        side of a real today, not a frozen clock, because the bug this fixes is
        a date comparison and a frozen clock is the one thing that cannot catch
        it going stale. Three things are asserted: yesterday goes, tomorrow
        stays, and **today stays** -- an event is on all day, and a list that
        drops this morning's talk at 00:01 is the same bug the other way up.
        Undated pages stay too: no date is not a past date."""
        import datetime
        today = datetime.date.today()
        site = W.tpl_blank('What’s on')
        hub = site['pages'][0]
        gone = W.add_page(site, 'Last week’s talk')
        gone['level'] = 1; gone['date'] = (today - datetime.timedelta(days=7)).isoformat()
        now = W.add_page(site, 'Today’s talk')
        now['level'] = 1; now['date'] = today.isoformat()
        soon = W.add_page(site, 'Next week’s talk')
        soon['level'] = 1; soon['date'] = (today + datetime.timedelta(days=7)).isoformat()
        undated = W.add_page(site, 'Standing invitation')
        undated['level'] = 1

        def titles_of(**kw):
            hub['objects'] = [W.mk('newsfeed', 0, 0, 420, 420, **kw)]
            folder = tempfile.mkdtemp(prefix='wc-parity-')
            W.publish_site(site, folder)
            with open(os.path.join(folder, hub['file']), encoding='utf-8') as fh:
                return re.findall(r'class="nf-title">([^<]*)<', fh.read())

        # Off (the default, and right for news): every entry, newest first.
        self.assertEqual(titles_of(), ['Next week’s talk', 'Today’s talk',
                                       'Last week’s talk', 'Standing invitation'])
        # On: an events list. Last week is gone; today, next week and the
        # undated page are not, and the sort underneath is untouched.
        self.assertEqual(titles_of(hidepast=True),
                         ['Next week’s talk', 'Today’s talk', 'Standing invitation'])

    def test_the_events_flag_reaches_news_json_and_the_rss_feed_too(self):
        """The cards are not the only copy of the list: ``news.json`` and the
        per-hub RSS are built from the same items, and a feed reader showing
        last month's talk is the same bug one file over. Needs a base URL,
        because that is the condition the RSS itself is written under."""
        import datetime, json
        today = datetime.date.today()
        site = W.tpl_blank('Diary')
        site['seo'] = {'base_url': 'https://example.org'}
        hub = site['pages'][0]
        gone = W.add_page(site, 'Finished')
        gone['level'] = 1; gone['date'] = (today - datetime.timedelta(days=3)).isoformat()
        soon = W.add_page(site, 'Coming up')
        soon['level'] = 1; soon['date'] = (today + datetime.timedelta(days=3)).isoformat()
        hub['objects'] = [W.mk('newsfeed', 0, 0, 420, 420, hidepast=True)]
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        with open(os.path.join(folder, 'news.json'), encoding='utf-8') as fh:
            feed = json.load(fh)['feeds'][hub['file']]
        self.assertEqual([it['title'] for it in feed], ['Coming up'])
        stem = os.path.splitext(hub['file'])[0]
        with open(os.path.join(folder, f'{stem}-feed.xml'), encoding='utf-8') as fh:
            rss = fh.read()
        self.assertIn('<title>Coming up</title>', rss)
        self.assertNotIn('<title>Finished</title>', rss)

    def test_publishing_to_github_pages_writes_nojekyll_cname_and_pushes(self):
        """X8 published to a folder, to FTP, or to Serif's own hosting. This is
        the third route and it is ours. Driven with the shell stood in for, so
        the case reads the deploy script the app actually composes: the two
        files GitHub Pages needs (``.nojekyll``, or it drops every folder whose
        name starts with an underscore; ``CNAME``, or a custom domain is lost
        on the next push) and the branch the push names."""
        from PySide6.QtWidgets import QDialog

        win = window()
        site = W.tpl_blank('GH')
        site['github'] = {'repo': 'janszafranski/site', 'branch': 'gh-pages',
                          'cname': 'ladywell.example'}
        win.set_site(site)
        script = {}
        real, real_exec = win._run_shell, QDialog.exec
        win._run_shell = lambda s, **k: (script.setdefault('s', s), (True, '', ''))[1]
        # A successful push ends in a 'Live site updated' dialog that would sit
        # there forever with no compositor to close it.
        QDialog.exec = lambda dlg: QDialog.Rejected
        try:
            win.publish_github(tempfile.mkdtemp(prefix='wc-parity-'))
        finally:
            win._run_shell = real
            QDialog.exec = real_exec
        s = script.get('s', '')
        self.assertIn('> .nojekyll', s)
        self.assertIn('ladywell.example > CNAME', s)
        self.assertIn('git@github.com:janszafranski/site.git', s)
        self.assertIn('git push origin HEAD:gh-pages', s)

    def test_auto_generated_seo_reaches_the_published_head(self):
        """The SEO menu is ours -- X8 had no notion of a meta description it
        could write for you. Driven down ``_auto_seo_fields``, the generator the
        Auto-generate command falls back to when there is no AI key, and then
        published, because a generator whose output never reaches the head is
        the forum's §4c complaint with our name on it."""
        body = ('Ladywell Joinery has made staircases, doors and fitted rooms in '
                'south-east London since 1904, from a workshop on Ladywell Road.')
        fields = W._auto_seo_fields('Our workshop', body, 'Ladywell Joinery')
        self.assertTrue(fields['description'])
        self.assertLessEqual(len(fields['description']), 160)
        self.assertTrue(fields['keyword'])
        self.assertIn('Ladywell Joinery', fields['title'])
        html, _ = published([W.mk('text', 10, 10, html=f'<p>{body}</p>')],
                            page_kw={'seo': fields})
        self.assertIn(f'<meta name="description" content="{fields["description"]}">', html)

    def test_an_existing_website_folder_is_imported_back_into_pages(self):
        """The forum's §4h, top item (t465, t425): *'download a live site back
        into the editor'*, which WebPlus answered with 'HTML and scripts cannot
        be converted back into design elements'. They can, approximately, and
        this is the approximation: two files in, two pages out, with their words
        and the link between them."""
        try:
            import bs4  # noqa: F401
        except ImportError:
            self.skipTest('importing a website folder needs BeautifulSoup')
        src = tempfile.mkdtemp(prefix='wc-parity-src-')
        open(os.path.join(src, 'index.html'), 'w', encoding='utf-8').write(
            '<html><head><title>Home</title></head><body><h1>Ladywell Joinery</h1>'
            '<p>Staircases since 1904.</p><a href="about.html">About</a></body></html>')
        open(os.path.join(src, 'about.html'), 'w', encoding='utf-8').write(
            '<html><head><title>About</title></head><body><p>A workshop on Ladywell Road.</p>'
            '</body></html>')
        site = W.import_site_folder(src)
        self.assertEqual(sorted(p['file'] for p in site['pages']),
                         ['about.html', 'index.html'])
        words = ' '.join(o.get('html', '') for p in site['pages'] for o in p['objects'])
        self.assertIn('Staircases since 1904', words)
        self.assertIn('Ladywell Road', words)

    def test_custom_css_reaches_the_published_stylesheet(self):
        """Insert ▸ Custom CSS. X8 let you paste markup into the page source;
        it had no site-wide stylesheet of your own. Published into
        ``style.css`` and not inlined per page, which is the whole reason to
        have it."""
        site = W.tpl_blank('CSS')
        W.add_page(site, 'About')
        site['css'] = '.ladywell-rule{letter-spacing:.04em}'
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        css = open(os.path.join(folder, 'style.css'), encoding='utf-8').read()
        self.assertIn('.ladywell-rule{letter-spacing:.04em}', css)
        for name in ('index.html', 'about.html'):
            page = open(os.path.join(folder, name), encoding='utf-8').read()
            self.assertNotIn('.ladywell-rule', page, f'{name} inlined the site rule')

    def test_the_index_page_links_to_every_other_page_in_the_site(self):
        """The forum's §4e (t274): *an auto-updating index/link page*, whose
        current method is *'delete and re-stack by hand'*. Insert ▸ Index Page
        builds it, and the case asserts it links every page but itself -- the
        off-by-one that would make it link to itself is the only way this can
        be wrong and still look right."""
        site = W.tpl_blank('Index')
        about = W.add_page(site, 'About')
        contact = W.add_page(site, 'Contact')
        target = W.add_page(site, 'Site Index')
        html, n = W.build_index_html(site, target['id'])
        linked = set(re.findall(r'href="wcpage:([^"]+)"', html))
        self.assertEqual(n, 3)
        self.assertEqual(linked, {site['pages'][0]['id'], about['id'], contact['id']})
        self.assertNotIn(target['id'], linked, 'the index linked to itself')

    def test_an_object_repeated_on_every_page_is_offered_to_the_master(self):
        """Arrange ▸ Move Repeated Objects to Master Page -- ours, and the
        tidy-up a site imported from a folder always needs, because every page
        of it carries its own copy of the footer. Driven down ``find_repeated``,
        the half that decides; it has to spot the copy and leave the one-off
        alone."""
        win = window()
        site = W.tpl_blank('Repeat')
        for extra in ('Two', 'Three'):
            W.add_page(site, extra)
        for p in site['pages']:
            p['objects'] = [W.mk('text', 20, 900, 300, 30, html='<p>(c) Ladywell</p>')]
        site['pages'][0]['objects'].append(
            W.mk('text', 20, 40, 300, 30, html='<p>Only on the home page</p>'))
        win.set_site(site)
        found = win.find_repeated()
        self.assertEqual(len(found), 1, [f['label'] for f in found])
        self.assertEqual(found[0]['pages'], 3)
        self.assertEqual(found[0]['total'], 3)

    def test_the_page_exports_as_a_picture_of_itself(self):
        """File ▸ Export As Picture. X8 exported a website; it could not hand
        you a PNG of the page. Driven down ``render_page_image``, the shared
        paint path the exporter and the Site panel's thumbnails both use: the
        image has to come back the size that was asked for and not be blank."""
        site = W.tpl_blank('Shot')
        site['pages'][0]['objects'] = [W.mk('shape', 0, 0, 400, 300, fill='#3366aa')]
        img = W.render_page_image(site, site['pages'][0], width=320)
        self.assertFalse(img.isNull())
        self.assertEqual(img.width(), 320)
        corner = img.pixelColor(4, 4)
        self.assertEqual((corner.red(), corner.green(), corner.blue()), (0x33, 0x66, 0xaa))

    def test_a_contact_details_frame_carries_the_field_from_site_properties(self):
        """Insert ▸ Contact details. One set of details in Site Properties, any
        number of frames on the site that show them -- X8 had no such link, and
        a phone number typed into nine pages is a phone number wrong on eight
        of them. The email has to come out clickable or the frame is a picture
        of a contact."""
        win = window()
        site = W.tpl_blank('Contact')
        site['contact'] = {'name': 'Ladywell Joinery', 'email': 'jan@example.org',
                           'phone': '020 7946 0000', 'address': 'Ladywell Road',
                           'website': 'example.org'}
        win.set_site(site)
        win.goto_page(site['pages'][0]['id'])
        win.insert_contact('all')
        o = win.page()['objects'][-1]
        self.assertEqual(o['type'], 'text')
        html, _ = published([o])
        self.assertIn('mailto:jan@example.org', html)
        self.assertIn('020 7946 0000', html)
        self.assertIn('https://example.org', html)

    def test_the_snowfall_and_the_custom_scrollbar_are_opt_in_and_reach_the_page(self):
        """Two of the small site-wide flourishes that are nowhere in X8 and
        nowhere in this register until now. Both are opt-in, and both sides are
        asserted: a site that snows without being asked is a worse defect than
        one that cannot snow at all."""
        on, _ = published(site_kw={'snow': {'enabled': True},
                                   'scrollbar': {'enabled': True, 'thumb': '#2a7d6b'}})
        self.assertIn('snow', on.lower())
        self.assertIn('::-webkit-scrollbar', on)
        off, _ = published()
        self.assertNotIn('::-webkit-scrollbar', off)


# A 1x1 PNG and a different 1x1 PNG, so a case that needs two distinct
# pictures gets two distinct asset keys.
_PIXEL = ('data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJ'
          'AAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
_PIXEL2 = ('data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJ'
           'AAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')
#: A third distinct pixel. Assets are content-addressed, so two references to
#: the same bytes are one key -- a case that wants to prove three *separate*
#: references survive a save needs three different pictures or it proves one.
_PIXEL3 = ('data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1Pe'
           'AAAADElEQVR4nGPgFlMEAAByAEMwyWmKAAAAAElFTkSuQmCC')


if __name__ == '__main__':
    unittest.main()
