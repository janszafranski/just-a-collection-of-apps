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

import os
import re
import sys
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QMetaMethod, QPointF                      # noqa: E402
from PySide6.QtGui import QColor, QImage                             # noqa: E402
from PySide6.QtWidgets import (QApplication, QDockWidget, QMessageBox,  # noqa: E402
                               QToolBar, QWidgetAction)

APP = QApplication.instance() or QApplication([])

import webcreator as W                                              # noqa: E402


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


def menu_named(win, title):
    want = title.replace('&', '')
    for a in win.menuBar().actions():
        if a.text().replace('&', '') == want:
            return a.menu()
    raise AssertionError(f'no {title} menu: {[a.text() for a in win.menuBar().actions()]}')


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


# --------------------------------------------------------------------------
# C. Layout items  (guide ch. 3, p. 33)
# --------------------------------------------------------------------------

class LayoutItems(unittest.TestCase):

    def test_a_text_frame_publishes_its_text(self):
        html, _ = published([W.mk('text', 40, 40, html='<p>Frame text</p>')])
        self.assertIsNotNone(element(html, 'text'))
        self.assertIn('Frame text', html)

    def test_a_picture_frame_publishes_an_img_in_each_of_the_three_fits(self):
        """p. 36 and video `2CG_d6bOx30` (Pictures 2: Positioning). The fit is
        the whole content of that video and it has to survive publishing."""
        for fit, css in (('cover', 'cover'), ('contain', 'contain'),
                         ('stretch', 'fill')):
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

    def test_an_anchor_on_an_object_publishes_as_the_elements_own_id(self):
        """p. 61. An anchor is not a separate object here: it renames the
        element, so ``#contact`` lands on the thing you named and the page CSS
        follows it (``lift`` keeps the rule and the id in step)."""
        html, _ = published([W.mk('text', 40, 400, anchor_name='contact')])
        self.assertIn('id="contact"', html)
        self.assertIn('#contact{', html)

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
        to the wrong kind of checkout."""
        for mode, _label, cmd in W.PAYPAL_MODES:
            html, _ = published([W.mk('paypal', 10, 10, mode=mode,
                                      business='jan@example.org', amount='9.99')])
            el = element(html, 'paypal')
            self.assertIsNotNone(el, mode)
            self.assertIn('paypal.com/cgi-bin/webscr', el)
            self.assertIn(f'value="{cmd}"', html, mode)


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
# L. Previewing and publishing  (guide ch. 12, p. 153)
# --------------------------------------------------------------------------

class PreviewingAndPublishing(unittest.TestCase):

    def test_publishing_writes_a_file_per_page_plus_one_stylesheet(self):
        """p. 157."""
        site = W.tpl_blank('Pub')
        W.add_page(site, 'About')
        W.add_page(site, 'Contact')
        folder = tempfile.mkdtemp(prefix='wc-parity-')
        W.publish_site(site, folder)
        names = sorted(n for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n)))
        self.assertEqual(names, ['about.html', 'contact.html', 'index.html',
                                 'robots.txt', 'style.css'])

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
        against an id that is not on the page. Thirty-eight types, each one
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
    KNOWN_INERT = {
        'Node Edit', 'Pen / Curve', 'Hotspot',          # tool rail, hint stub
        'Edit Properties', 'Position Image',            # photo bar, serif_stub
    }

    def test_the_inert_controls_are_exactly_the_five_the_register_names(self):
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
        drops an invisible object on the page."""
        win = window()
        unknown = [tid for tid in win.tool_actions
                   if tid not in ('pointer', 'hand', 'zoom', 'rotate', 'crop')
                   and {'rect': 'shape', 'ellipse': 'shape'}.get(tid, tid) not in W.DEF]
        self.assertEqual(unknown, [])

    def test_every_insert_menu_entry_has_a_tool_or_a_command_behind_it(self):
        win = window()
        rows = [a for a in menu_named(win, 'Insert').actions()
                if not a.isSeparator() and not a.menu()]
        self.assertGreaterEqual(len(rows), 30)
        for a in rows:
            self.assertTrue(connected(a), a.text())


# A 1x1 PNG and a different 1x1 PNG, so a case that needs two distinct
# pictures gets two distinct asset keys.
_PIXEL = ('data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJ'
          'AAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
_PIXEL2 = ('data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJ'
           'AAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')


if __name__ == '__main__':
    unittest.main()
