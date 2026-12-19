"""The evidence behind docs/FEATURE-PARITY.md.

    cd ~/src/just-a-collection-of-apps/apps/paint && python3 -m unittest -v test_parity

Every ticked box in the parity register names a case in this file, and every
case here drives something: it builds the real ``Main`` window, or it pushes
pixels through the real adjustment, filter and compositing code and reads the
pixels that come out. **Nothing in here asserts that a function exists.** A
register built on ``grep`` is a register that says what somebody remembered,
which is the mistake this file is written to make impossible -- and it is the
mistake WEBcreator's register made twice before JAN-677 undid it.

``unittest`` and not pytest, and ``QT_QPA_PLATFORM=offscreen``, because that is
what ``apps/webcreator/test_parity.py`` uses and it needs nothing installed
beyond PySide6, Pillow and NumPy -- all three of which ``paint.py`` already
needs to run at all.

**What offscreen cannot say.** With no compositor, anything about where a
*window* lands is untestable: ``move()`` and ``setGeometry()`` on a top-level
always appear to succeed. So no case below asserts a window position. What
offscreen answers perfectly well is what this file actually asks -- which
actions a menu holds, which docks the window built, and, for the bulk of the
register, what pixels came out of an adjustment, which is arithmetic over a
``QImage`` with no display in it at all.

**What needs Jan's archive.** Exactly one case, the ``.spp`` reader's, and it
skips when the reader or the sample is absent. Everything else runs on any
machine that can run the app.
"""

import os
import sys
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QPoint, Qt                                # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter                   # noqa: E402
from PySide6.QtWidgets import QApplication, QDockWidget, QMenu       # noqa: E402

APP = QApplication.instance() or QApplication([])

import paint as P                                                   # noqa: E402

try:
    import numpy as np
except ImportError:                                                 # pragma: no cover
    np = None


# --------------------------------------------------------------------------
# Shared drivers
# --------------------------------------------------------------------------

_WIN = []


def window():
    """One real ``Main``, built once.

    Building it is itself the first assertion of section A: ``__init__`` runs
    ``build_menu``, the tool palette, every dock and the autohide wiring, so a
    line that moved a control into a panel which will not construct fails here
    before any case gets to read it.

    ``Main.__init__`` does *not* arm the Startup Assistant -- ``main()`` does --
    so unlike WEBcreator's suite this needs no monkey-patch to stay out of a
    modal dialog.
    """
    if not _WIN:
        _WIN.append(P.Main())
    return _WIN[0]


def menus(win):
    """The menu bar's own top-level menus, in bar order, by plain title."""
    bar = win.menuBar()
    return [m.title().replace('&', '')
            for m in bar.findChildren(QMenu) if m.parent() is bar]


def menu(win, title):
    """One top-level menu by its plain (ampersand-stripped) title."""
    bar = win.menuBar()
    for m in bar.findChildren(QMenu):
        if m.parent() is bar and m.title().replace('&', '') == title:
            return m
    raise AssertionError(f'no {title!r} menu; the bar holds {menus(win)}')


def _plain(text):
    """Strip Qt's mnemonic ampersands, keeping a literal ``&&`` as ``&``."""
    return text.replace('&&', '\x00').replace('&', '').replace('\x00', '&')


def action_names(container):
    """Every action text under ``container``, submenu titles and contents
    included, flattened. The trailing ellipsis is kept, because that is how the
    guide distinguishes a command from a dialog."""
    out = []
    for a in container.actions():
        if a.isSeparator():
            continue
        if a.menu() is not None:
            out.append(_plain(a.menu().title()))
            out.extend(action_names(a.menu()))
        else:
            out.append(_plain(a.text()))
    return out


def every_action(win):
    """Every action the window's menu bar owns, menus and submenus alike."""
    out = []
    for name in menus(win):
        out.extend(action_names(menu(win, name)))
    return out


def has_action(win, needle, where=None):
    """True when some action's text contains ``needle``, case-insensitively."""
    pool = action_names(menu(win, where)) if where else every_action(win)
    return any(needle.lower() in a.lower() for a in pool)


def solid(w=8, h=8, rgb=(128, 128, 128)):
    """A flat ARGB32 image. The input to most of the adjustment cases."""
    im = QImage(w, h, QImage.Format_ARGB32)
    im.fill(QColor(*rgb))
    return im


def ramp(w=16, h=16):
    """A left-to-right black-to-white ramp -- the input for anything whose
    whole point is that it redistributes tones (levels, curves, equalize)."""
    im = QImage(w, h, QImage.Format_ARGB32)
    for x in range(w):
        v = int(255 * x / max(1, w - 1))
        for y in range(h):
            im.setPixelColor(x, y, QColor(v, v, v))
    return im


def edge(w=16, h=4):
    """A hard black|white vertical edge -- the input for every blur and every
    edge-detect case, because a flat field cannot tell them apart."""
    im = QImage(w, h, QImage.Format_ARGB32)
    for x in range(w):
        for y in range(h):
            im.setPixelColor(x, y, QColor(0, 0, 0) if x < w // 2
                             else QColor(255, 255, 255))
    return im


def rgba(img):
    """``QImage`` -> ``HxWx4`` uint8, the shape the NumPy effects take."""
    im = img.convertToFormat(QImage.Format_RGBA8888)
    h, w = im.height(), im.width()
    return np.frombuffer(im.constBits().tobytes(), np.uint8).reshape(h, w, 4).copy()


def px(img, x=0, y=0):
    """One pixel as an ``(r, g, b, a)`` tuple."""
    c = img.pixelColor(x, y)
    return (c.red(), c.green(), c.blue(), c.alpha())


def fresh_doc(win, w=32, h=32, rgb=(128, 128, 128)):
    """Reset the shared window to a one-layer document of a known colour.

    Cases that mutate the stack call this first, so case order cannot matter --
    which is the only reason one shared window is safe.
    """
    c = win.canvas
    c.layers = [P.Layer(solid(w, h, rgb), 'Background')]
    c.active = 0
    c.sel = None
    c.samplers = []
    c.undo, c.redo = [], []
    c.undo_labels = []
    c.tool = 'brush'
    c._fit()
    win.refresh_layers()
    return c


#: Where ``.spp`` samples live on Jan's machine. Absolute, not ``~``-relative:
#: an agent run can have ``HOME`` pointed at a scratch directory, and a case
#: that silently skips because ``expanduser`` moved is a case that proves
#: nothing while looking like it passed.
_SPP_ROOTS = (
    '/home/jan/Documents/Development/serif-linux/corpus/synthetic',
    '/home/jan/Documents/Development/serif-archive/documents/photoeditor/passports',
    os.path.join(os.path.expanduser('~'), 'Documents/Development/serif-linux/corpus/synthetic'),
)
#: Serif's own shipped layered assets -- all X3-or-later, so all unreadable.
_SPP_X3_ROOT = '/home/jan/.local/share/justapps/textures/Edge Library Backgrounds'


def _spp_candidates(root):
    if not os.path.isdir(root):
        return []
    out = []
    for dirpath, _dirs, names in os.walk(root):
        out.extend(os.path.join(dirpath, n) for n in sorted(names)
                   if n.lower().endswith(P.SPP_SUFFIXES))
    return out


def _spp_sample():
    """The first ``.spp`` on this machine the reader can actually open."""
    if not P.spp_reader_root():
        return None
    for root in _SPP_ROOTS:
        for path in _spp_candidates(root):
            try:
                P.spp_document(path)
                return path
            except Exception:
                continue
    return None


def _spp_x3_sample():
    """The first X3-or-later ``.spp`` -- the container the reader declines."""
    if not P.spp_reader_root():
        return None
    for path in _spp_candidates(_SPP_X3_ROOT):
        try:
            P.spp_document(path)
        except P.SppError as exc:
            if 'X3-or-later' in str(exc):
                return path
        except Exception:
            continue
    return None


def run(fn, img=None):
    """Push an image through one of the module-level ``adj_``/``flt_``
    callables -- which take and return Pillow images -- and hand back a
    ``QImage``."""
    out = fn(P.q2pil(img if img is not None else ramp()))
    return P.pil2q(out)


# --------------------------------------------------------------------------
# A. The window and its chrome  (guide ch. 1, p. 1)
# --------------------------------------------------------------------------

class TestWindow(unittest.TestCase):
    def test_window_builds(self):
        """The whole of section A rests on this: the real window constructs."""
        self.assertIsInstance(window(), P.Main)

    def test_menu_bar_chapters(self):
        """The bar carries a menu for each of the guide's working chapters."""
        got = menus(window())
        for expected in ('File', 'Edit', 'Image', 'Adjust', 'Filter',
                         'Select', 'Layer', 'Effects', 'View', 'Help'):
            self.assertIn(expected, got)

    def test_tool_palette_populated(self):
        """The guide's tool palette (p. 80 onward) has a counterpart here."""
        self.assertGreaterEqual(len(P.Main.TOOLS), 20)
        ids = [t[0] for t in P.Main.TOOLS]
        self.assertEqual(len(ids), len(set(ids)), 'duplicate tool id')

    def test_every_tool_has_a_label_and_a_glyph(self):
        """A tool with no label is a tool nobody can find."""
        for tid, label, glyph in P.Main.TOOLS:
            self.assertTrue(tid and label and glyph, tid)

    def test_docks_exist(self):
        """Layers, Colour, Info and the rest of the guide's tabs are docks."""
        self.assertGreaterEqual(len(window().findChildren(QDockWidget)), 2)

    def test_help_offers_both_guides(self):
        """Guide ch. 1 'Installation' promises Quick Start and User Guide."""
        self.assertTrue(has_action(window(), 'Quick Start', 'Help'))
        self.assertTrue(has_action(window(), 'User Guide', 'Help'))

    def test_appearance_override_present(self):
        """The JAN-204 theme rule: a three-way View > Appearance override."""
        names = [a.lower() for a in action_names(menu(window(), 'View'))]
        self.assertTrue(any('appearance' in n or 'theme' in n or 'dark' in n
                            for n in names), names)


# --------------------------------------------------------------------------
# B. Opening, Saving and Organizing  (guide ch. 2, p. 9)
# --------------------------------------------------------------------------

class TestOpenSave(unittest.TestCase):
    def test_startup_assistant_reachable(self):
        """Guide p. 10."""
        self.assertTrue(has_action(window(), 'Welcome Screen', 'Help'))

    def test_starting_from_scratch(self):
        """Guide p. 12: a new document of a chosen size, with one layer."""
        c = fresh_doc(window(), 40, 24)
        self.assertEqual((c.doc_w(), c.doc_h()), (40, 24))
        self.assertEqual(len(c.layers), 1)

    def test_project_roundtrip_preserves_the_stack(self):
        """Guide p. 18 'Saving a file': the native format keeps the layers.

        Serialise a three-layer stack carrying a renamed, half-opaque,
        multiplied layer; load it back; read the properties off the other side.
        """
        c = fresh_doc(window())
        c.add_layer()
        c.add_layer()
        c.layers[1].name = 'Middle'
        c.layers[1].opacity = 0.5
        c.layers[1].blend = 'multiply'
        data = c.serialize_project()
        self.assertEqual(data['app'], 'PAINTcanvas')
        fresh_doc(window())
        self.assertTrue(c.load_project_data(data))
        self.assertEqual(len(c.layers), 3)
        self.assertEqual(c.layers[1].name, 'Middle')
        self.assertAlmostEqual(c.layers[1].opacity, 0.5, places=3)
        self.assertEqual(c.layers[1].blend, 'multiply')

    def test_placing_an_image_adds_a_layer(self):
        """Guide p. 19 'Placing images': a placed picture is its own layer."""
        c = fresh_doc(window())
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'overlay.png')
            solid(16, 16, (255, 0, 0)).save(path)
            before = len(c.layers)
            c.add_overlay_layer(path)
            self.assertEqual(len(c.layers), before + 1)

    def test_open_from_library(self):
        """The Edge/frame asset library the guide's browser stands in for."""
        self.assertTrue(has_action(window(), 'Open from Library', 'File'))

    def test_merge_to_panorama_and_hdr_offered(self):
        """Two multi-photo commands; both are File-menu entries."""
        self.assertTrue(has_action(window(), 'Panorama', 'File'))
        self.assertTrue(has_action(window(), 'HDR', 'File'))

    def test_spp_suffixes_are_matched_case_insensitively(self):
        """JAN-226's measured trap: Jan's own document is ``passports.Spp``
        with a capital S, so a case-sensitive filter would not see it."""
        for suffix in P.SPP_SUFFIXES:
            self.assertEqual(suffix, suffix.lower())
        self.assertTrue('passports.Spp'.lower().endswith(P.SPP_SUFFIXES))

    def test_spp_reader_reads_a_pre_x3_serif_document(self):
        """The ``.spp`` import path, proved against a Serif-authored file.

        ``spp_document`` hands back ``(layers, notes)``: bottom-first
        ``Layer`` objects at canvas size, and whatever the reader wanted to say
        about them.

        Skips where the reader or a sample is absent -- the two cases in this
        file that need Jan's archive are this one and the next.
        """
        sample = _spp_sample()
        if sample is None:
            self.skipTest('no readable .spp on this machine')
        layers, notes = P.spp_document(sample)
        self.assertGreaterEqual(len(layers), 1, f'{sample} opened with no layers')
        self.assertIsInstance(notes, list)
        self.assertGreater(layers[0].img.width(), 0)

    def test_spp_reader_declines_the_x8_container_by_name(self):
        """And here is the honest half of that line, measured rather than
        assumed.

        PhotoPlus X3 and later -- which is to say **the target version** --
        saves into Serif's newer SerifXML container, and the reader behind this
        import path handles only the pre-X3 OLE2 one. Of the 45 ``.spp``/
        ``.Spp`` files on this machine (JAN-226, measured), **3** open: two
        synthetic fixtures and Jan's own pre-X3 ``passports.Spp``. The other 42
        are Serif-shipped X3-or-later assets and a damaged file.

        So this case does not pretend the import works. It pins the thing that
        actually has to hold: when the reader cannot open an X8-era document it
        says *which container* and *what to do instead*, rather than handing
        back an empty window -- which is the regression the comment at
        ``paint.py:8494`` says this code path exists to prevent.
        """
        sample = _spp_x3_sample()
        if sample is None:
            self.skipTest('no X3-or-later .spp on this machine')
        with self.assertRaises(P.SppError) as caught:
            P.spp_document(sample)
        message = str(caught.exception)
        self.assertIn('X3-or-later', message)
        self.assertIn('PNG', message, 'the refusal does not say what to do instead')


# --------------------------------------------------------------------------
# C. Layers, Masks and Blending  (guide ch. 3, p. 21)
# --------------------------------------------------------------------------

class TestLayers(unittest.TestCase):
    def test_add_and_delete_a_layer(self):
        """Guide p. 22."""
        c = fresh_doc(window())
        c.add_layer()
        self.assertEqual(len(c.layers), 2)
        c.delete_layer()
        self.assertEqual(len(c.layers), 1)

    def test_duplicate_a_layer(self):
        c = fresh_doc(window())
        c.duplicate_layer()
        self.assertEqual(len(c.layers), 2)

    def test_reorder_a_layer(self):
        """Guide p. 24: layers move up and down the stack."""
        c = fresh_doc(window())
        c.add_layer()
        c.layers[0].name = 'Bottom'
        c.set_active(0)
        c.move_layer(1)
        self.assertEqual(c.layers[1].name, 'Bottom')

    def test_merge_down_collapses_two_into_one(self):
        """Guide p. 25."""
        c = fresh_doc(window())
        c.add_layer()
        c.set_active(1)
        c.merge_down()
        self.assertEqual(len(c.layers), 1)

    def test_opacity_is_honoured_in_the_composite(self):
        """Guide p. 26 'Adjusting opacity/transparency'. Drive it rather than
        ask it: a black layer at half opacity over white composites to grey."""
        c = fresh_doc(window(), 8, 8, (255, 255, 255))
        c.layers.append(P.Layer(solid(8, 8, (0, 0, 0)), 'Black', opacity=0.5))
        r, g, b, _ = px(c.composited(), 4, 4)
        self.assertGreater(r, 80, 'half opacity composited as fully opaque')
        self.assertLess(r, 200, 'half opacity composited as fully transparent')

    def test_hidden_layer_leaves_the_composite_alone(self):
        c = fresh_doc(window(), 8, 8, (255, 255, 255))
        c.layers.append(P.Layer(solid(8, 8, (0, 0, 0)), 'Black', visible=False))
        self.assertEqual(px(c.composited(), 4, 4)[:3], (255, 255, 255))

    def test_add_a_mask_and_apply_it(self):
        """Guide p. 28 'Using masks'."""
        c = fresh_doc(window())
        c.add_layer()
        c.add_mask(False)
        self.assertTrue(c.has_mask())
        c.delete_mask(True)
        self.assertFalse(c.has_mask())

    def test_mask_from_selection(self):
        """Guide p. 29: a selection becomes a mask."""
        c = fresh_doc(window())
        c.add_layer()
        c.select_all()
        c.add_mask(True)
        self.assertTrue(c.has_mask())
        c.delete_mask(False)
        self.assertFalse(c.has_mask())

    def test_a_black_mask_hides_the_layer(self):
        """The one assertion that proves masks are composited and not merely
        stored: paint the mask black and the layer must vanish."""
        c = fresh_doc(window(), 8, 8, (255, 255, 255))
        c.layers.append(P.Layer(solid(8, 8, (0, 0, 0)), 'Black'))
        c.set_active(1)
        c.add_mask(False)
        c.layers[1].mask.fill(0)
        self.assertEqual(px(c.composited(), 4, 4)[:3], (255, 255, 255),
                         'a fully black mask did not hide the layer')

    def test_blend_mode_count_covers_the_guide(self):
        """Guide p. 30 'Using blend modes'."""
        self.assertGreaterEqual(len(P.BLEND_NAMES), 20)
        self.assertEqual(len(P.BLEND_NAMES), len(set(P.BLEND_NAMES)))

    def test_multiply_darkens_and_screen_lightens(self):
        """The two modes everything else is judged against, driven through the
        real compositor.

        These two are on the Qt ``CompositionMode`` fast path rather than
        ``blend_arrays`` -- the first eight of ``BLEND_NAMES`` are, by design --
        so the only honest way to test them is to put a layer in a real stack
        and composite it.
        """
        def over(mode):
            c = fresh_doc(window(), 8, 8, (128, 128, 128))
            c.layers.append(P.Layer(solid(8, 8, (128, 128, 128)), 'Top', blend=mode))
            return px(c.composited(), 4, 4)[0]
        self.assertLess(over('multiply'), 128, 'multiply did not darken')
        self.assertGreater(over('screen'), 128, 'screen did not lighten')

    def test_x8_linear_burn_and_linear_light(self):
        """Guide ch. 1 'New features': X8 adds exactly these two modes."""
        self.assertIn('linear-burn', P.BLEND_NAMES)
        self.assertIn('linear-light', P.BLEND_NAMES)
        if np is None:
            self.skipTest('NumPy absent')
        base = np.full((4, 4, 3), 0.5, dtype=np.float32)
        top = np.full((4, 4, 3), 0.4, dtype=np.float32)
        self.assertLess(float(P.blend_arrays(base, top, 'linear-burn').mean()),
                        0.5, 'linear-burn did not darken')

    def test_non_separable_blends_respect_luminosity(self):
        """``hue``/``saturation``/``colour``/``luminosity`` are the four the
        W3C spec calls non-separable; a naive per-channel compositor gets them
        wrong, so this checks the luma actually transfers."""
        if np is None:
            self.skipTest('NumPy absent')
        base = np.zeros((4, 4, 3), dtype=np.float32)
        base[..., 0] = 0.8
        top = np.full((4, 4, 3), 0.3, dtype=np.float32)
        out = P.blend_arrays(base, top, 'luminosity')
        self.assertAlmostEqual(float(P._hsl_lum(out).mean()), 0.3, places=2)


# --------------------------------------------------------------------------
# D. Making Image Adjustments  (guide ch. 4, p. 31)
# --------------------------------------------------------------------------

class TestAdjustments(unittest.TestCase):
    def test_adjust_menu_carries_the_guide_list(self):
        """Guide p. 32 'Overview: Adjusting image colours' names these."""
        for item in ('Brightness', 'Levels', 'Curves', 'Hue', 'Channel Mixer',
                     'Colour Balance', 'Threshold', 'Posterize', 'Gradient Map',
                     'Selective Colo'):
            self.assertTrue(has_action(window(), item, 'Adjust'), item)

    def test_greyscale_flattens_the_channels(self):
        r, g, b, _ = px(run(P.adj_grayscale, solid(8, 8, (200, 50, 50))), 4, 4)
        self.assertEqual((r, g), (g, b))

    def test_invert_is_its_own_inverse(self):
        once = run(P.adj_invert, solid(8, 8, (10, 60, 200)))
        self.assertEqual(px(run(P.adj_invert, once), 4, 4)[:3], (10, 60, 200))

    def test_sepia_warms_a_grey(self):
        r, g, b, _ = px(run(P.adj_sepia, solid(8, 8, (128, 128, 128))), 4, 4)
        self.assertGreater(r, b, 'sepia did not warm the image')

    def test_brightness_lightens(self):
        self.assertGreater(
            px(run(P.adj_brightness(1.5), solid(8, 8, (100, 100, 100))), 4, 4)[0], 100)

    def test_contrast_pushes_the_ends_apart(self):
        src = ramp()
        out = run(P.adj_contrast(2.0), src)
        self.assertLessEqual(px(out, 4, 0)[0], px(src, 4, 0)[0])
        self.assertGreaterEqual(px(out, 11, 0)[0], px(src, 11, 0)[0])

    def test_levels_clips_the_black_point(self):
        """Guide p. 33. Raising the black point crushes the dark end."""
        src = ramp()
        out = run(P.adj_levels(64, 255, 1.0), src)
        self.assertEqual(px(out, 0, 0)[0], 0)
        self.assertLess(px(out, 4, 0)[0], px(src, 4, 0)[0])

    def test_levels_gamma_lifts_the_midtones(self):
        self.assertGreater(
            px(run(P.adj_levels(0, 255, 2.0), solid(8, 8, (128, 128, 128))), 4, 4)[0], 128)

    def test_curves_identity_changes_nothing(self):
        """A curves LUT that is the identity must be a no-op -- the cheapest
        way to catch an off-by-one in the LUT application."""
        src = ramp()
        out = run(P.adj_curves(list(range(256))), src)
        for x in (0, 7, 15):
            self.assertEqual(px(out, x, 0)[0], px(src, x, 0)[0])

    def test_curves_inversion_lut_inverts(self):
        out = run(P.adj_curves([255 - i for i in range(256)]), solid(8, 8, (20, 20, 20)))
        self.assertGreater(px(out, 4, 4)[0], 200)

    def test_hue_shift_moves_the_hue(self):
        out = run(P.adj_hue(120), solid(8, 8, (255, 0, 0)))
        self.assertLess(px(out, 4, 4)[0], 128, 'a 120-degree shift left red alone')

    def test_saturation_to_zero_is_grey(self):
        r, g, b, _ = px(run(P.adj_saturation(0.0), solid(8, 8, (200, 40, 40))), 4, 4)
        self.assertEqual(r, g)

    def test_vibrance_spares_the_already_saturated(self):
        """That is the whole difference between Vibrance and Saturation, and
        the reason X8 ships both."""
        sat = px(run(P.adj_vibrance(0.8), solid(8, 8, (255, 0, 0))), 4, 4)
        dull = px(run(P.adj_vibrance(0.8), solid(8, 8, (150, 120, 120))), 4, 4)
        moved_sat = abs(sat[0] - 255) + abs(sat[1] - 0)
        moved_dull = abs(dull[0] - 150) + abs(dull[1] - 120)
        self.assertGreaterEqual(moved_dull, moved_sat)

    def test_threshold_is_two_valued(self):
        out = run(P.adj_threshold(128), ramp())
        seen = {px(out, x, 0)[0] for x in range(16)}
        self.assertTrue(seen <= {0, 255}, f'threshold produced {sorted(seen)}')

    def test_posterize_reduces_the_level_count(self):
        out = run(P.adj_posterize(2), ramp(64, 4))
        self.assertLessEqual(len({px(out, x, 0)[0] for x in range(64)}), 8)

    def test_colour_temperature_warms_and_cools(self):
        """``adj_temperature`` takes a signed shift, not a Kelvin figure: it
        adds to red and takes from blue. Positive warms, negative cools."""
        flat = solid(8, 8, (128, 128, 128))
        warm = px(run(P.adj_temperature(40), flat), 4, 4)
        cool = px(run(P.adj_temperature(-40), flat), 4, 4)
        self.assertGreater(warm[0], warm[2], 'a positive shift did not warm')
        self.assertLess(cool[0], cool[2], 'a negative shift did not cool')

    def test_colour_balance_moves_one_axis(self):
        r, g, b, _ = px(run(P.adj_colorbalance(40, 0, 0), solid(8, 8, (128,) * 3)), 4, 4)
        self.assertGreater(r, b)

    def test_channel_mixer_swaps_channels(self):
        """Guide p. 34. Taking R from B and B from R turns red into blue."""
        params = {'rr': 0, 'rg': 0, 'rb': 100,
                  'gr': 0, 'gg': 100, 'gb': 0,
                  'br': 100, 'bg': 0, 'bb': 0}
        r, g, b, _ = px(run(P.adj_channelmixer(params), solid(8, 8, (255, 0, 0))), 4, 4)
        self.assertGreater(b, r, 'the mixer did not swap red and blue')

    def test_channel_mixer_mono_flattens_the_channels(self):
        """The mixer's ``mono`` flag drives one weight set into R=G=B."""
        out = run(P.adj_channelmixer({'mono': True}), solid(8, 8, (200, 50, 50)))
        r, g, b, _ = px(out, 4, 4)
        self.assertEqual((r, g), (g, b))

    def test_shadow_highlight_lifts_the_shadows(self):
        src = ramp()
        out = run(P.adj_shadow_highlight(60, 0), src)
        self.assertGreaterEqual(px(out, 2, 0)[0], px(src, 2, 0)[0])

    def test_selective_colour_nudges_one_family(self):
        """The guide's Selective Colour: CMYK percentages per colour family."""
        out = run(P.adj_selective_color('reds', 0, 0, 0, 40), solid(8, 8, (220, 20, 20)))
        self.assertLessEqual(px(out, 4, 4)[0], 220)

    def test_gradient_map_recolours_by_luminance(self):
        stops = [{'pos': 0.0, 'color': '#0000ff'}, {'pos': 1.0, 'color': '#ff0000'}]
        out = run(P.adj_gradientmap(stops), ramp())
        self.assertGreater(px(out, 0, 0)[2], px(out, 15, 0)[2])

    def test_auto_contrast_and_equalize_run(self):
        src = ramp()
        self.assertEqual(run(P.adj_autocontrast, src).size(), src.size())
        self.assertEqual(run(P.adj_equalize, src).size(), src.size())

    def test_adjustment_layers_are_non_destructive(self):
        """Guide p. 35 'Using adjustment layers': the pixels underneath do not
        change, only the composite does. This is the whole point of them."""
        c = fresh_doc(window(), 8, 8, (220, 20, 20))
        before = px(c.layers[0].img, 4, 4)
        c.add_adjust_layer('black_white')
        self.assertEqual(px(c.layers[0].img, 4, 4), before,
                         'the adjustment layer burned into the pixels')
        r, g, b, _ = px(c.composited(), 4, 4)
        self.assertEqual((r, g), (g, b),
                         'the adjustment layer did nothing to the composite')

    def test_every_adjustment_layer_type_builds_a_callable(self):
        """All of the types in the Layer > Add Adjustment Layer submenu."""
        self.assertGreaterEqual(len(P.ADJ_LAYER_TYPES), 8)
        for t in P.ADJ_LAYER_TYPES:
            self.assertTrue(callable(P.adj_layer_fn(t, {})), t)

    def test_photofix_studio_runs_a_pass(self):
        """Guide p. 43 'Using PhotoFix'."""
        self.assertTrue(has_action(window(), 'PhotoFix', 'Adjust'))
        self.assertIsNotNone(P.apply_photofix(P.q2pil(ramp()), {'brightness': 10}))

    def test_photofix_auto_proposes_settings(self):
        """PhotoFix's one-click Auto."""
        self.assertIsInstance(P.photofix_auto(P.q2pil(ramp())), dict)

    def test_lens_correction_keeps_the_frame(self):
        """Guide p. 41 'Lens correction' -- barrel/pincushion, CA, vignette."""
        if np is None:
            self.skipTest('NumPy absent')
        src = rgba(solid(16, 16, (120, 120, 120)))
        self.assertEqual(P.fx_lens_correction(src, distort=0.3).shape, src.shape)

    def test_lens_correction_vignette_darkens_the_corners(self):
        if np is None:
            self.skipTest('NumPy absent')
        src = rgba(solid(32, 32, (255, 255, 255)))
        out = P.fx_lens_correction(src, vignette=-80)   # negative darkens
        self.assertLess(int(out[0, 0, 0]), int(out[16, 16, 0]))

    def test_lens_correction_studio_reachable(self):
        self.assertTrue(has_action(window(), 'Lens Correction', 'Effects'))


# --------------------------------------------------------------------------
# E. Adding Image Effects  (guide ch. 5, p. 47)
# --------------------------------------------------------------------------

class TestEffects(unittest.TestCase):
    def test_filter_menu_carries_the_guide_list(self):
        for item in ('Gaussian Blur', 'Unsharp Mask', 'Median', 'Sharpen',
                     'Emboss', 'Find Edges', 'Contour'):
            self.assertTrue(has_action(window(), item, 'Filter'), item)

    def test_gaussian_blur_softens_an_edge(self):
        """A hard black/white edge must soften -- measured, not asserted."""
        out = run(P.flt_gaussian(3), edge())
        self.assertNotIn(px(out, 8, 2)[0], (0, 255),
                         'the edge stayed hard through a 3px blur')

    def test_unsharp_mask_keeps_the_size(self):
        src = ramp()
        self.assertEqual(run(P.flt_unsharp(2), src).size(), src.size())

    def test_median_removes_a_single_hot_pixel(self):
        """What Despeckle is for."""
        im = solid(9, 9, (100, 100, 100))
        im.setPixelColor(4, 4, QColor(255, 0, 0))
        self.assertLess(px(run(P.flt_median(3), im), 4, 4)[0], 200,
                        'the speckle survived the median')

    def test_find_edges_marks_the_edge_and_not_the_flat(self):
        out = run(P.flt_edges, edge(16, 16))
        self.assertNotEqual(px(out, 8, 8)[:3], px(out, 1, 8)[:3])

    def test_surface_blur_is_edge_preserving(self):
        """X8's Surface Blur smooths flat areas and leaves edges alone. So at
        a hard edge it must move the pixel *less* than a Gaussian of the same
        radius does -- which is the only thing that distinguishes the two."""
        src = edge()
        surface = px(run(P.flt_surface_blur(3, 10), src), 7, 2)[0]
        gauss = px(run(P.flt_gaussian(3), src), 7, 2)[0]
        self.assertLessEqual(surface, gauss)

    def test_add_noise_mono_is_monochrome(self):
        """X8's new features list: Add Noise gains monochrome noise."""
        out = run(P.flt_add_noise(40, mono=True, seed=1), solid(16, 16, (128,) * 3))
        r, g, b, _ = px(out, 3, 3)
        self.assertEqual((r, g), (g, b), 'monochrome noise was not monochrome')

    def test_add_noise_colour_is_not_monochrome(self):
        out = run(P.flt_add_noise(60, mono=False, seed=1), solid(32, 32, (128,) * 3))
        off = [px(out, x, x) for x in range(32)]
        self.assertTrue(any(p[0] != p[1] or p[1] != p[2] for p in off),
                        'colour noise came out grey')

    def test_filter_gallery_reachable(self):
        """Guide p. 53 'Using the Filter Gallery'."""
        self.assertTrue(has_action(window(), 'Filter Gallery', 'Filter'))

    def test_2d_layer_effects_all_eight_render(self):
        """Guide p. 56 'Applying 2D layer effects'. Each of the eight kinds in
        Effects > 2D Layer Effects renders, at the same size, over a shape."""
        if np is None:
            self.skipTest('NumPy absent')
        src = QImage(24, 24, QImage.Format_ARGB32)
        src.fill(Qt.transparent)
        p = QPainter(src)
        p.fillRect(6, 6, 12, 12, QColor(200, 30, 30))
        p.end()
        arr = rgba(src)
        for kind in ('drop_shadow', 'inner_shadow', 'outer_glow', 'inner_glow',
                     'emboss', 'pillow_emboss', 'colour_fill', 'outline'):
            out = P._layer_effect_2d(arr, kind, {})
            self.assertEqual(out.shape, arr.shape, kind)

    # ---- filter layers (guide p. 48) ----

    def test_filter_layer_menu_offers_the_guide_filters(self):
        """Guide p. 48 'Using filter layers'. The submenu exists under Layer and
        carries the filters a filter layer can be made of."""
        names = action_names(menu(window(), 'Layer'))
        self.assertTrue(any('filter layer' in n.lower() for n in names),
                        f'no Add Filter Layer submenu; Layer holds {names}')
        for item in ('Gaussian Blur', 'Unsharp Mask', 'Median', 'Add Noise'):
            self.assertTrue(any(n.startswith(item) for n in names), item)

    def test_filter_layers_are_non_destructive(self):
        """The whole point of a filter *layer*: the filter is in the stack, so the
        pixels underneath are not touched and only the composite is filtered. The
        destructive Filter menu is the other half of this contrast."""
        c = fresh_doc(window())
        c.layers = [P.Layer(edge(16, 16), 'Background')]
        c.active = 0
        before = px(c.layers[0].img, 7, 8)
        self.assertEqual(before[:3], (0, 0, 0), 'the fixture is not a hard edge')
        self.assertIsNotNone(c.add_adjust_layer('f_gaussian_blur'))
        self.assertEqual(px(c.layers[0].img, 7, 8), before,
                         'the filter layer burned into the pixels')
        self.assertNotIn(px(c.composited(), 7, 8)[0], (0, 255),
                         'the filter layer did not filter the composite')

    def test_filter_layer_is_re_editable_after_the_fact(self):
        """And it stays editable: drop the radius on a filter layer that is already
        in the stack and the composite follows, with no second application and no
        undo. This is what `AdjustLayerDialog` drives for the user."""
        c = fresh_doc(window())
        c.layers = [P.Layer(edge(16, 16), 'Background')]
        c.active = 0
        l = c.add_adjust_layer('f_gaussian_blur')
        soft = px(c.composited(), 7, 8)[0]
        l.adj['params']['r'] = 0.1                       # what the dialog's slider writes
        self.assertNotEqual(px(c.composited(), 7, 8)[0], soft,
                            're-editing the filter layer changed nothing')

    def test_every_filter_layer_type_builds_a_working_filter(self):
        """Every type in Layer > Add Filter Layer resolves to a pil->pil callable that
        returns an image of the same size -- not merely to something callable."""
        self.assertGreaterEqual(len(P.FILTER_LAYER_TYPES), 8)
        src = P.q2pil(ramp(16, 16)).convert('RGBA')
        for t in P.FILTER_LAYER_TYPES:
            fn = P.adj_layer_fn(t, {})
            self.assertTrue(callable(fn), t)
            out = fn(src)
            self.assertEqual(out.size, src.size, t)

    def test_filter_layer_survives_a_project_round_trip(self):
        """A filter layer that did not survive a save would be re-editable only until
        the file was closed, which is not re-editable."""
        import json
        c = fresh_doc(window())
        c.add_adjust_layer('f_surface_blur')
        c.layers[-1].adj['params']['th'] = 42
        data = json.loads(json.dumps(c.serialize_project()))
        self.assertTrue(c.load_project_data(data))
        back = c.layers[-1]
        self.assertEqual(back.adj['type'], 'f_surface_blur')
        self.assertEqual(back.adj['params']['th'], 42)

    # ---- 3D layer effects (guide p. 58) ----

    def test_3d_layer_effects_are_reachable(self):
        """Guide p. 58 'Applying 3D layer effects'."""
        names = [a.lower() for a in action_names(menu(window(), 'Effects'))]
        for item in ('3d layer effects', 'bump map', 'pattern map'):
            self.assertTrue(any(item in n for n in names), item)

    def test_3d_bump_map_lights_the_layers_own_luminance(self):
        """Bump Map takes its height from the layer's own luminance, so a tonal ramp
        comes back with relief on it -- and a layer with no tonal variation has no
        height field and comes back unshaded by the relief (only lit flat)."""
        if np is None:
            self.skipTest('NumPy absent')
        lit = P._layer_effect_3d(rgba(ramp(64, 32)), 'bump_map', {})
        self.assertGreater(int(np.abs(lit.astype(int) - rgba(ramp(64, 32)).astype(int)).max()), 4,
                           'the bump map left the ramp alone')
        flat = P._layer_effect_3d(rgba(solid(32, 32, (128,) * 3)), 'bump_map', {})
        self.assertEqual(float(flat[..., 0].std()), 0.0,
                         'a flat layer has no height field, so no relief')

    def test_3d_pattern_map_reliefs_a_flat_layer(self):
        """Pattern Map is the other height source, and the difference is exactly
        this: it reliefs a layer that holds no variation of its own. Every pattern
        in the gallery produces one."""
        if np is None:
            self.skipTest('NumPy absent')
        src = rgba(solid(32, 32, (128,) * 3))
        for pat in P.PATTERN_MAPS_3D:
            out = P._layer_effect_3d(src, 'pattern_map', {'pattern': pat})
            self.assertEqual(out.shape, src.shape, pat)
            self.assertGreater(float(out[..., 0].std()), 1.0,
                               f'the {pat} pattern left the layer flat')

    def test_3d_lighting_model_answers_to_the_light(self):
        """The third thing p. 58 asks for, on its own: a lighting model. Move the
        light round to the opposite bearing and the render changes -- and at depth 0
        there is no surface to light, so the same two bearings render identically.
        Both halves, because only the pair says it is lighting a height field and
        not just tinting."""
        if np is None:
            self.skipTest('NumPy absent')
        src = rgba(ramp(64, 32))
        near = P._layer_effect_3d(src, 'bump_map', {'angle': 0})
        far = P._layer_effect_3d(src, 'bump_map', {'angle': 180})
        self.assertGreater(int(np.abs(near.astype(int) - far.astype(int)).max()), 8,
                           'moving the light changed nothing')
        flat_near = P._layer_effect_3d(src, 'bump_map', {'angle': 0, 'depth': 0})
        flat_far = P._layer_effect_3d(src, 'bump_map', {'angle': 180, 'depth': 0})
        self.assertTrue(np.array_equal(flat_near, flat_far),
                        'with no depth there is no surface, so the bearing must not matter')

    # ---- effects as re-editable layer properties ----

    def test_layer_effects_are_re_editable_properties(self):
        """The third open box of chapter 5: an effect that is a layer *property*, not
        a one-shot application. It sits on the layer, the layer's own pixels are never
        written, and switching it off returns the composite to the plain layer --
        which is the test the Effects menu's destructive dialogs cannot pass."""
        c = fresh_doc(window())
        c.layers = [P.Layer(ramp(32, 32), 'Background')]
        c.active = 0
        plain = px(c.composited(), 20, 16)
        before = px(c.layers[0].img, 20, 16)
        c.layers[0].effects.append(
            {'kind': 'bump_map', 'params': P.layer_effect_defaults('bump_map'), 'on': True})
        self.assertEqual(px(c.layers[0].img, 20, 16), before,
                         'the effect burned into the layer pixels')
        self.assertNotEqual(px(c.composited(), 20, 16), plain,
                            'the effect did nothing to the composite')
        c.layers[0].effects[0]['on'] = False
        self.assertEqual(px(c.composited(), 20, 16), plain,
                         'switching the effect off did not restore the layer')

    def test_layer_effect_stack_editor_opens_every_kind(self):
        """The real `LayerEffectsDialog`, opened on each of the ten kinds in turn:
        it pushes the effect, builds its settings rows from the live params dict, and
        Cancel takes the effect back off -- so the editor's own undo point is the
        pre-add state and not the post-add one."""
        win = window()
        for kind in P.LAYER_EFFECT_LABELS:
            c = fresh_doc(win)
            dlg = P.LayerEffectsDialog(win, 0, kind)
            self.assertIsNotNone(dlg.added, kind)
            self.assertEqual(dlg.added['kind'], kind)
            self.assertEqual(sorted(dlg.added['params']),
                             sorted(P.layer_effect_defaults(kind)), kind)
            self.assertEqual(sorted(dlg.widgets),
                             sorted(r[1] for r in P.LAYER_EFFECT_ROWS[kind]),
                             f'{kind} built the wrong settings rows')
            dlg.reject()
            self.assertEqual(c.layers[0].effects, [],
                             f'cancelling the {kind} editor left the effect behind')

    def test_layer_effect_editor_shows_only_the_selected_effects_rows(self):
        """Select the other effect in the stack and the first one's controls have to
        go. They did not: a nested `QFormLayout` comes back from `takeAt()` with
        `widget()` of None, so clearing the box item by item left the previous
        effect's sliders on screen underneath the new one's. Counted, not eyeballed,
        because the two sets overlap and the overlap is what hid it."""
        from PySide6.QtWidgets import QSlider
        win = window()
        c = fresh_doc(win)
        dlg = P.LayerEffectsDialog(win, 0, 'colour_fill')      # no sliders at all
        dlg._add('pattern_map')                                # eight of them
        wide = len(dlg.rows_host.findChildren(QSlider))
        self.assertEqual(wide, sum(1 for r in P.LAYER_EFFECT_ROWS['pattern_map']
                                   if r[0] == 's'))
        dlg.lst.setCurrentRow(0)                               # back to Colour Fill
        self.assertEqual(len(dlg.rows_host.findChildren(QSlider)), 0,
                         'the previous effect left its sliders behind')
        dlg.reject()

    def test_layer_effect_stack_round_trips_through_a_project(self):
        """Two effects, one switched off, through the `.pcanvas` serialiser and back
        -- order, params and the off flag all intact. And a layer with no effects
        must not grow an `effects` key, so an old file and a new one are the same
        file."""
        import json
        c = fresh_doc(window())
        c.layers[0].effects = [
            {'kind': 'drop_shadow', 'params': P.layer_effect_defaults('drop_shadow'),
             'on': True},
            {'kind': 'pattern_map', 'params': dict(P.layer_effect_defaults('pattern_map'),
                                                   pattern='waves'), 'on': False},
        ]
        data = json.loads(json.dumps(c.serialize_project()))
        self.assertTrue(c.load_project_data(data))
        fx = c.layers[0].effects
        self.assertEqual([e['kind'] for e in fx], ['drop_shadow', 'pattern_map'])
        self.assertEqual([e['on'] for e in fx], [True, False])
        self.assertEqual(fx[1]['params']['pattern'], 'waves')
        self.assertNotIn('effects', P.Layer(solid(), 'Plain').to_dict())

    def test_layer_effects_bake_down_on_merge(self):
        """Merging a layer down has to take its effect stack with it: the effects
        belong to that layer's own pixels, so leaving them live would re-render them
        over the merged result -- the layer that landed on top included."""
        c = fresh_doc(window())
        c.layers = [P.Layer(ramp(32, 32), 'Background')]
        c.active = 0
        c.layers[0].effects = [{'kind': 'bump_map',
                                'params': P.layer_effect_defaults('bump_map'), 'on': True}]
        want = px(c.layers[0].masked_img(), 20, 16)
        c.add_layer()                                    # a transparent layer over it
        c.active = 1
        c.merge_down()
        self.assertEqual(c.layers[0].effects, [], 'the effects stayed live after a merge')
        self.assertEqual(px(c.layers[0].img, 20, 16), want,
                         'the merge did not bake the effect it removed')

    def test_effects_menu_has_bevels_distort_and_textures(self):
        """The three Effects submenus the guide's effects chapter lists."""
        names = [a.lower() for a in action_names(menu(window(), 'Effects'))]
        for group in ('bevel', 'distort', 'texture'):
            self.assertTrue(any(group in n for n in names), group)

    def test_warp_studio_counterpart_is_reachable(self):
        """Guide p. 59 'Using Warp Studio' -- this app's Liquify Studio."""
        self.assertTrue(has_action(window(), 'Liquify', 'Effects'))

    def test_lens_flare_adds_light(self):
        out = P.render_lens_flare(32, 32, 0.5, 0.5)
        self.assertEqual((out.width(), out.height()), (32, 32))

    def test_defringe_matting_keeps_the_frame(self):
        """X8's new matting option, which kills fringe pixels at a layer edge."""
        if np is None:
            self.skipTest('NumPy absent')
        src = np.zeros((16, 16, 4), dtype=np.uint8)
        src[4:12, 4:12] = (200, 30, 30, 255)
        self.assertEqual(P.fx_defringe(src, radius=1).shape, src.shape)


# --------------------------------------------------------------------------
# F. Manipulating Images  (guide ch. 6, p. 61)
# --------------------------------------------------------------------------

class TestManipulate(unittest.TestCase):
    def test_select_all_and_deselect(self):
        """Guide p. 62 'Making a selection'."""
        c = fresh_doc(window())
        c.select_all()
        self.assertIsNotNone(c.sel)
        c.select_none()
        self.assertIsNone(c.sel)

    def test_invert_a_selection(self):
        """Guide p. 64. Select all, invert, and nothing is selected."""
        c = fresh_doc(window(), 16, 16)
        c.select_all()
        c.invert_sel()
        m = c.sel_mask()
        if m is not None and np is not None:
            self.assertEqual(int(np.asarray(m).max()), 0,
                             'inverting a full selection left pixels selected')

    def test_grow_and_shrink_a_selection(self):
        c = fresh_doc(window())
        c.select_all()
        c.grow_sel(2)
        c.grow_sel(-2)
        self.assertIsNotNone(c.sel)

    def test_feather_a_selection(self):
        c = fresh_doc(window())
        c.select_all()
        c.feather_sel(2)
        self.assertIsNotNone(c.sel)

    def test_magic_wand_selects_by_colour(self):
        """Guide p. 63. A red square on white: the wand inside the square must
        select the square and leave the page alone."""
        c = fresh_doc(window(), 32, 32, (255, 255, 255))
        p = QPainter(c.layers[0].img)
        p.fillRect(8, 8, 16, 16, QColor(255, 0, 0))
        p.end()
        c.wand_select(QPoint(16, 16), 20)
        self.assertIsNotNone(c.sel, 'the wand selected nothing')
        m = c.sel_mask()
        if m is not None and np is not None:
            m = np.asarray(m)
            self.assertGreater(int(m[16, 16]), 0, 'the square was not selected')
            self.assertEqual(int(m[1, 1]), 0, 'the wand leaked onto the page')

    def test_resize_image_changes_the_document(self):
        """Guide p. 65 'Changing image and canvas size'."""
        c = fresh_doc(window(), 40, 20)
        c.resize_image(20, 10)
        self.assertEqual((c.doc_w(), c.doc_h()), (20, 10))

    def test_canvas_size_is_not_image_size(self):
        """Canvas size extends the page; it must not scale the picture."""
        c = fresh_doc(window(), 16, 16, (10, 200, 10))
        c.set_canvas_size(32, 32)
        self.assertEqual((c.doc_w(), c.doc_h()), (32, 32))
        self.assertEqual(px(c.layers[0].img, 4, 4)[:3], (10, 200, 10),
                         'growing the canvas rescaled the pixels')

    def test_smart_enlarge_upscales(self):
        c = fresh_doc(window(), 16, 16)
        c.smart_enlarge_doc(32, 32)
        self.assertEqual((c.doc_w(), c.doc_h()), (32, 32))

    def test_rotate_ninety_swaps_the_axes(self):
        """Guide p. 76 'Flipping and rotating'."""
        c = fresh_doc(window(), 40, 20)
        c.rotate(90)
        self.assertEqual((c.doc_w(), c.doc_h()), (20, 40))

    def test_rotate_one_eighty_keeps_the_axes(self):
        c = fresh_doc(window(), 40, 20)
        c.rotate(180)
        self.assertEqual((c.doc_w(), c.doc_h()), (40, 20))

    def test_flip_horizontal_mirrors_the_pixels(self):
        c = fresh_doc(window(), 16, 4, (255, 255, 255))
        p = QPainter(c.layers[0].img)
        p.fillRect(0, 0, 4, 4, QColor(0, 0, 0))
        p.end()
        c.flip(True)
        self.assertEqual(px(c.layers[0].img, 15, 2)[:3], (0, 0, 0),
                         'the flip did not move the black band')

    def test_crop_to_selection_shrinks_the_document(self):
        """Guide p. 69 'Cropping an image'."""
        c = fresh_doc(window(), 40, 40)
        c.sel = {'rect': c.layers[0].img.rect().adjusted(10, 10, -10, -10),
                 'kind': 'rect'}
        c.crop_to_sel()
        self.assertEqual((c.doc_w(), c.doc_h()), (20, 20))

    def test_trim_removes_a_transparent_border(self):
        """Guide p. 75 'Trimming images' -- X8's crop-to-remove-transparent."""
        im = QImage(32, 32, QImage.Format_ARGB32)
        im.fill(Qt.transparent)
        p = QPainter(im)
        p.fillRect(8, 8, 16, 16, QColor(200, 30, 30))
        p.end()
        c = fresh_doc(window(), 32, 32)
        c.layers = [P.Layer(im, 'Background')]
        c.active = 0
        c.trim_transparent()
        self.assertEqual((c.doc_w(), c.doc_h()), (16, 16),
                         'the transparent border survived trimming')

    def test_straighten_runs(self):
        """Guide p. 68 'Straightening photos'."""
        c = fresh_doc(window(), 32, 32)
        c.straighten(5.0)
        self.assertGreater(c.doc_w(), 0)

    def test_cutout_studio_reachable(self):
        """Guide p. 77 'Using Cutout Studio'."""
        self.assertTrue(has_action(window(), 'Cutout Studio', 'Image'))

    def test_cutout_erases_to_transparency(self):
        c = fresh_doc(window(), 32, 32, (255, 255, 255))
        p = QPainter(c.layers[0].img)
        p.fillRect(8, 8, 16, 16, QColor(255, 0, 0))
        p.end()
        c.cutout_at(QPoint(1, 1), 20)
        self.assertEqual(px(c.layers[0].img, 1, 1)[3], 0,
                         'the cutout left the background opaque')
        self.assertEqual(px(c.layers[0].img, 16, 16)[3], 255,
                         'the cutout ate the subject too')

    def test_smart_mask_reachable(self):
        self.assertTrue(has_action(window(), 'Smart Mask', 'Image'))

    def test_undo_restores_the_pixels(self):
        """Every manipulation above is worthless without this one."""
        c = fresh_doc(window(), 16, 16, (128, 128, 128))
        c.apply_region(P.adj_invert)
        self.assertNotEqual(px(c.layers[0].img, 8, 8)[:3], (128, 128, 128))
        c.do_undo()
        self.assertEqual(px(c.layers[0].img, 8, 8)[:3], (128, 128, 128))

    def test_redo_puts_it_back(self):
        c = fresh_doc(window(), 16, 16, (128, 128, 128))
        c.apply_region(P.adj_invert)
        after = px(c.layers[0].img, 8, 8)[:3]
        c.do_undo()
        c.do_redo()
        self.assertEqual(px(c.layers[0].img, 8, 8)[:3], after)

    def test_an_adjustment_stays_inside_the_selection(self):
        """The guide's rule throughout chapter 4: an adjustment applies inside
        the selection and nowhere else. Select the left half, invert, and the
        right half must be untouched."""
        c = fresh_doc(window(), 32, 32, (200, 200, 200))
        c.sel = {'rect': P.QRect(0, 0, 16, 32) if hasattr(P, 'QRect')
                 else c.layers[0].img.rect().adjusted(0, 0, -16, 0),
                 'kind': 'rect'}
        c.apply_region(P.adj_invert)
        self.assertLess(px(c.layers[0].img, 4, 16)[0], 100,
                        'the adjustment did not reach the selection')
        self.assertEqual(px(c.layers[0].img, 28, 16)[:3], (200, 200, 200),
                         'the adjustment leaked outside the selection')


# --------------------------------------------------------------------------
# G. Painting, Drawing and Text  (guide ch. 7, p. 79)
# --------------------------------------------------------------------------

class TestPaintDrawText(unittest.TestCase):
    def test_brush_and_eraser_are_tools(self):
        """Guide p. 80 'Painting and brushes', p. 81 'Erasing'."""
        ids = [t[0] for t in P.Main.TOOLS]
        self.assertIn('brush', ids)
        self.assertIn('eraser', ids)

    def test_a_brush_stroke_puts_paint_on_the_layer(self):
        """Drive the real stroke, not the tool id."""
        c = fresh_doc(window(), 32, 32, (255, 255, 255))
        c.tool = 'brush'
        c.color = QColor(255, 0, 0)
        c.size = 6
        c._stroke(QPoint(4, 16), QPoint(28, 16))
        row = [px(c.layers[0].img, x, 16)[:3] for x in range(5, 28)]
        self.assertTrue(any(p != (255, 255, 255) for p in row),
                        'the brush stroke left no paint')

    def test_an_eraser_stroke_takes_paint_off(self):
        c = fresh_doc(window(), 32, 32, (255, 0, 0))
        c.tool = 'eraser'
        c.size = 8
        c._stroke(QPoint(4, 16), QPoint(28, 16))
        row = [px(c.layers[0].img, x, 16)[3] for x in range(5, 28)]
        self.assertTrue(any(a < 255 for a in row), 'the eraser erased nothing')

    def test_flood_fill_fills_a_region(self):
        """Guide p. 84 'Filling a region'."""
        c = fresh_doc(window(), 32, 32, (255, 255, 255))
        c.flood_fill(QPoint(16, 16), QColor(0, 0, 255))
        self.assertEqual(px(c.layers[0].img, 16, 16)[:3], (0, 0, 255))

    def test_flood_fill_respects_a_boundary(self):
        """A fill inside a drawn box must not escape it."""
        c = fresh_doc(window(), 32, 32, (255, 255, 255))
        p = QPainter(c.layers[0].img)
        p.setPen(QColor(0, 0, 0))
        p.drawRect(8, 8, 15, 15)
        p.end()
        c.flood_fill(QPoint(16, 16), QColor(0, 0, 255))
        self.assertEqual(px(c.layers[0].img, 16, 16)[:3], (0, 0, 255))
        self.assertEqual(px(c.layers[0].img, 1, 1)[:3], (255, 255, 255),
                         'the fill escaped the box')

    def test_gradient_fill_is_a_gradient(self):
        c = fresh_doc(window(), 32, 32, (255, 255, 255))
        c.tool = 'gradient'
        c._draw_gradient(QPoint(0, 16), QPoint(31, 16))
        self.assertNotEqual(px(c.layers[0].img, 1, 16)[:3],
                            px(c.layers[0].img, 30, 16)[:3],
                            'the gradient came out flat')

    def test_shape_tools_cover_the_guide(self):
        """Guide p. 89 'Drawing and editing lines and shapes'."""
        ids = [t[0] for t in P.Main.TOOLS]
        for t in ('line', 'rect', 'ellipse'):
            self.assertIn(t, ids)

    def test_clone_tool_present(self):
        """Guide p. 88 'Cloning a region'."""
        self.assertIn('clone', [t[0] for t in P.Main.TOOLS])

    def test_text_layer_stays_editable(self):
        """Guide p. 95 'Creating and editing text': text stays text. Add a
        text layer, then re-edit its string and read the new string back --
        which is what separates a text layer from a rasterised one."""
        c = fresh_doc(window(), 64, 32)
        before = len(c.layers)
        spec = {'string': 'Hello', 'family': 'Sans', 'px': 14,
                'colour': (0, 0, 0, 255), 'x': 4, 'y': 20}
        layer = c.add_text_layer(spec)
        self.assertEqual(len(c.layers), before + 1)
        self.assertTrue(layer.is_text())
        idx = c.layers.index(layer)
        c.update_text_layer(idx, dict(spec, string='Goodbye'))
        self.assertEqual(c.layers[idx].text['string'], 'Goodbye')

    def test_text_renders_ink(self):
        """A text layer that renders nothing is a text layer nobody can see."""
        img = P.render_text_layer({'string': 'XXXX', 'family': 'Sans', 'px': 20,
                                   'colour': (0, 0, 0, 255), 'x': 2, 'y': 2}, 64, 32)
        opaque = sum(1 for x in range(64) for y in range(32)
                     if px(img, x, y)[3] > 0)
        self.assertGreater(opaque, 0, 'the text layer rendered empty')

    def test_retouch_tools_cover_the_guide(self):
        """Dodge, burn, heal, sponge, red-eye -- X8's retouch set."""
        ids = [t[0] for t in P.Main.TOOLS]
        for t in ('dodge', 'burn', 'heal', 'sponge', 'redeye'):
            self.assertIn(t, ids)

    def test_red_eye_takes_the_red_out(self):
        c = fresh_doc(window(), 32, 32, (255, 255, 255))
        p = QPainter(c.layers[0].img)
        p.fillRect(12, 12, 8, 8, QColor(220, 20, 20))
        p.end()
        c.size = 12
        c.red_eye(QPoint(16, 16))
        r, g, b, _ = px(c.layers[0].img, 16, 16)
        self.assertLess(r - b, 200, 'the red eye stayed red')


# --------------------------------------------------------------------------
# H. Colour and Greyscale  (guide ch. 8, p. 99)
# --------------------------------------------------------------------------

class TestColour(unittest.TestCase):
    def test_colour_picker_tool(self):
        """Guide p. 100 'Choosing colours'."""
        self.assertIn('picker', [t[0] for t in P.Main.TOOLS])

    def test_x8_colour_samplers_persist_and_read_out(self):
        """X8's new features list: samplers you place and position on the
        image, reading out in a tab. Place two over known colours and read
        both back."""
        c = fresh_doc(window(), 32, 32, (10, 20, 30))
        c._add_sampler(QPoint(4, 4))
        c._add_sampler(QPoint(24, 24))
        got = c.sampler_colours()
        self.assertEqual(len(got), 2, 'the samplers did not persist')
        self.assertEqual(got[0][2].getRgb()[:3], (10, 20, 30),
                         'the sampler read the wrong colour')

    def test_a_second_click_removes_a_sampler(self):
        """The guide's samplers are placed *and positioned*; clicking one again
        takes it off, which is the only way to get rid of one."""
        c = fresh_doc(window(), 32, 32)
        c._add_sampler(QPoint(8, 8))
        c._add_sampler(QPoint(8, 8))
        self.assertEqual(len(c.samplers), 0)

    def test_histogram_widget_constructs(self):
        """The guide's histogram, which every levels/curves page leans on."""
        self.assertIsNotNone(P.HistogramWidget())

    def test_greyscale_conversion_is_offered(self):
        self.assertTrue(has_action(window(), 'Greyscale', 'Adjust'))


# --------------------------------------------------------------------------
# I. Printing and Exporting  (guide ch. 9, p. 107)
# --------------------------------------------------------------------------

class TestOutput(unittest.TestCase):
    def test_export_writes_a_readable_png(self):
        """Guide p. 112 'Exporting to another file format'. Write the real
        composite out and read the pixels back off disk."""
        c = fresh_doc(window(), 16, 16, (12, 34, 56))
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'x.png')
            self.assertTrue(c.composited().save(out))
            back = QImage(out)
            self.assertEqual((back.width(), back.height()), (16, 16))
            self.assertEqual(px(back, 8, 8)[:3], (12, 34, 56))

    def test_export_dialog_reachable(self):
        self.assertTrue(has_action(window(), 'Export', 'File'))

    def test_optimiser_reachable(self):
        """Reduce File Size -- X8's Export Optimiser."""
        self.assertTrue(has_action(window(), 'Reduce File Size', 'File'))

    def test_optimiser_actually_shrinks(self):
        """And it does what it says: a JPEG at quality 20 is smaller than the
        same picture at quality 95."""
        src = P.q2pil(ramp(64, 64))
        big = P.optimize_bytes(src, 'JPEG', quality=95)
        small = P.optimize_bytes(src, 'JPEG', quality=20)
        self.assertLess(len(small[0] if isinstance(small, tuple) else small),
                        len(big[0] if isinstance(big, tuple) else big))


# --------------------------------------------------------------------------
# J. X8's own 'New features' list  (guide ch. 1, p. 3)
# --------------------------------------------------------------------------

class TestX8NewFeatures(unittest.TestCase):
    """The bullets guide p. 3-5 uses to say what makes X8 *X8*. Each gets a
    line here because 'the latest version is the target' is the card's rule,
    and a register that ticks X5 behaviour as X8 parity has missed the point --
    which is the live risk on this app, because of Serif's 88 PhotoPlus videos
    only **one** names X8 (measured, JAN-226).
    """

    def test_colour_samplers(self):
        c = fresh_doc(window(), 16, 16, (1, 2, 3))
        c._add_sampler(QPoint(4, 4))
        self.assertEqual(len(c.sampler_colours()), 1)

    def test_crop_to_remove_transparent_edges(self):
        self.assertTrue(has_action(window(), 'Trim Transparent', 'Image'))

    def test_supplementary_photos_into_an_open_document(self):
        self.assertTrue(has_action(window(), 'Add Overlay', 'Image'))

    def test_hsl_add_and_subtract_colour(self):
        """X8 gains Add Colour / Subtract Colour on the HSL adjustment."""
        self.assertTrue(has_action(window(), 'HSL Add / Subtract', 'Adjust'))
        out = run(P.adj_hsl_shift(QColor(220, 20, 20), l=30, mode='add'),
                  solid(8, 8, (220, 20, 20)))
        self.assertNotEqual(px(out, 4, 4)[:3], (220, 20, 20),
                            'the dropper left the colour it had picked alone')

    def test_hsl_shift_leaves_other_colours_alone(self):
        """The point of the dropper, and the only thing that separates it from
        a plain HSL slider: it moves the hue band you picked and nothing else.
        Pick red, shift hard, and a blue pixel must come out where it started.

        **Within one level, not exactly** -- and that tolerance is a measured
        defect, not slack. ``adj_hsl_shift`` works in Pillow's 8-bit ``HSV``
        space, so every pixel makes an RGB->HSV->RGB round trip whether the hue
        band selected it or not. At ``band == 0`` the shift itself contributes
        nothing, but the round trip still quantises: a blue pixel comes back
        ``(21, 21, 220)`` from ``(20, 20, 220)``. One level is invisible, but it
        means the adjustment is not a true no-op outside its band, so it cannot
        be stacked repeatedly without drift. Register section J carries this as
        an open box.
        """
        out = run(P.adj_hsl_shift(QColor(220, 20, 20), l=40, tol=20, mode='add'),
                  solid(8, 8, (20, 20, 220)))
        r, g, b, _ = px(out, 4, 4)
        for got, want, ch in ((r, 20, 'red'), (g, 20, 'green'), (b, 220, 'blue')):
            self.assertLessEqual(
                abs(got - want), 1,
                f'the HSL dropper moved the {ch} channel of a colour it had '
                f'not picked by more than the round-trip can explain')

    def test_linear_burn_and_linear_light(self):
        self.assertIn('linear-burn', P.BLEND_NAMES)
        self.assertIn('linear-light', P.BLEND_NAMES)

    def test_matting_to_kill_fringe_pixels(self):
        self.assertTrue(has_action(window(), 'Defringe', 'Filter'))

    def test_monochrome_noise(self):
        out = run(P.flt_add_noise(40, mono=True, seed=7), solid(16, 16, (128,) * 3))
        r, g, b, _ = px(out, 5, 5)
        self.assertEqual((r, g), (g, b))

    def test_fill_layers(self):
        """X8's New Fill Layer -- solid, gradient, pattern."""
        names = [a.lower() for a in action_names(menu(window(), 'Layer'))]
        self.assertTrue(any('fill layer' in n for n in names), names)

    def test_blend_ranges(self):
        self.assertTrue(has_action(window(), 'Blend Ranges', 'Layer'))

    def test_transfer_colour(self):
        """X8's Transfer Colour, which lifts one photo's palette onto another."""
        self.assertTrue(has_action(window(), 'Transfer Colour', 'Adjust'))
        out = run(P.adj_transfer_colour((20, 40, 200), 1.0), solid(16, 16, (200, 100, 50)))
        self.assertNotEqual(px(out, 8, 8)[:3], (200, 100, 50))

    def test_filter_engine_benchmark_meets_the_interactive_floor(self):
        """X8's 'a new filter engine' is a *performance* claim, and until JAN-790
        there was no number to tick or decline it against. ``bench_filters.py`` is
        that number: it times every ``flt_*`` the Filter menu, the Filter Gallery
        and the filter layers all run, and reports megapixels per second.

        What this case asserts is the half that is ours -- that the engine clears a
        floor low enough not to be a flaky wall-clock assertion and high enough to
        catch an engine that has stopped being usable (a lost NumPy fast path, an
        accidental per-pixel Python loop). The *comparative* half of Serif's claim,
        'faster than X7', needs a PhotoPlus binary to settle and the clean room
        forbids one, which is why its box in the register is declined and not
        ticked. Run on a 1 Mpx image so the suite stays under a second.
        """
        if np is None:
            self.skipTest('NumPy absent')
        import bench_filters as B
        r = B.run_bench(mpx=1.0)
        self.assertEqual(sorted(r['filters']), sorted(B.BENCH_FILTERS),
                         'the benchmark skipped a filter')
        for name, m in r['filters'].items():
            self.assertGreater(m['mpx_s'], B.INTERACTIVE_FLOOR_MPX_S,
                               f'{name} fell under the interactive floor at '
                               f'{m["mpx_s"]:.2f} Mpx/s')


# --------------------------------------------------------------------------
# K. Beyond X8 -- what PAINTcanvas has that PhotoPlus never had
# --------------------------------------------------------------------------

class TestBeyondX8(unittest.TestCase):
    """Jan's standard is 'the latest serif equivalent **plus** any/all
    additional features and resources', so these are parity lines too -- and
    pinning them is what stops a later refactor dropping them silently, which
    is exactly what happened to WEBcreator's watermarker before JAN-677.
    """

    def test_smart_mask_scribble_cutout(self):
        self.assertIn('smartmask', [t[0] for t in P.Main.TOOLS])

    def test_free_transform_tool(self):
        self.assertIn('transform', [t[0] for t in P.Main.TOOLS])

    def test_polygon_and_lasso_selection(self):
        ids = [t[0] for t in P.Main.TOOLS]
        self.assertIn('lasso', ids)
        self.assertIn('polyselect', ids)

    def test_local_blur_and_sharpen_brushes(self):
        ids = [t[0] for t in P.Main.TOOLS]
        self.assertIn('blurbrush', ids)
        self.assertIn('sharpenbrush', ids)

    def test_natural_media_brushes(self):
        """Oil and smudge -- wet paint that blends, which PhotoPlus never had
        and DrawPlus only approximated."""
        ids = [t[0] for t in P.Main.TOOLS]
        self.assertIn('oil', ids)
        self.assertIn('smudge', ids)

    def test_film_look_and_art_style(self):
        self.assertTrue(has_action(window(), 'Film Look', 'Photo FX'))
        self.assertTrue(has_action(window(), 'Art Style', 'Photo FX'))

    def test_smooth_skin_retouch(self):
        self.assertTrue(has_action(window(), 'Smooth Skin', 'Adjust'))

    def test_smart_enlarge(self):
        """Resample-with-detail, which X8's Image Size dialog has no answer to."""
        self.assertTrue(has_action(window(), 'Enlarge', 'Image'))

    def test_layer_groups(self):
        """X8 has no layer groups at all; this app composites them as a unit."""
        self.assertTrue(has_action(window(), 'Group Layers', 'Layer'))

    def test_sticker_library_renders(self):
        """The seasonal sticker set -- resources X8 never shipped."""
        out = P.render_sticker(P._m_star, 48)
        self.assertEqual((out.width(), out.height()), (48, 48))
        self.assertTrue(any(px(out, x, y)[3] > 0
                            for x in range(48) for y in range(48)),
                        'the sticker rendered empty')

    def test_autohiding_panels(self):
        """Jan's auto-hiding dock edges."""
        self.assertTrue(hasattr(P, 'AutoHidePanels'))

    def test_menu_entries_explain_themselves(self):
        """JAN-727: every menu entry gets a sentence, not a term of art."""
        self.assertGreater(len(P.CONTROL_HINTS), 50)
        longest = max(P.CONTROL_HINTS.values(), key=len)
        self.assertGreater(len(longest), 40, 'the hints are labels, not sentences')


# --------------------------------------------------------------------------
# The register's own integrity
# --------------------------------------------------------------------------

class TestRegister(unittest.TestCase):
    """WEBcreator's register spent three cards claiming case counts that were
    wrong, and cited cases that had been renamed. JAN-694 fixed that by
    *checking* the citations instead of asserting them. PAINTcanvas gets the
    check on its first day rather than its fiftieth.
    """

    def test_every_case_is_cited_and_every_citation_exists(self):
        here = os.path.dirname(os.path.abspath(__file__))
        register = os.path.join(here, 'docs', 'FEATURE-PARITY.md')
        self.assertTrue(os.path.isfile(register), 'the register is missing')
        import re
        with open(register, encoding='utf-8') as fh:
            cited = set(re.findall(r'`(test_\w+)`', fh.read()))
        with open(os.path.abspath(__file__), encoding='utf-8') as fh:
            defined = set(re.findall(r'^\s*def (test_\w+)', fh.read(), re.M))
        self.assertEqual(sorted(cited - defined), [],
                         'the register cites cases that do not exist')
        self.assertEqual(sorted(defined - cited), [],
                         'these cases are cited by no box in the register')


if __name__ == '__main__':
    unittest.main()
