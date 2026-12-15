"""Tests for the punch well — CraftArtist's PNG-to-vector punch (JAN-686).

    cd ~/.local/share/draw && python3 -m unittest -v test_punch

The feature these cover is one sentence from forum topic t93, and the whole of it
matters: *drop a transparent PNG into the punch well and it becomes a vector shape,
then punch / punch-through into an image* **without converting the target to curves**.
Affinity Designer cannot do it that way — its boolean operations consume the target —
so that last clause is the entire point and `test_target_keeps_its_own_type` is the
acceptance test. Everything else here guards the properties that make the hole worth
having: it follows the punch shape, it undoes, it survives a save, and it leaves no
fringe of noise paths around an anti-aliased edge.

unittest and not pytest, offscreen Qt, so the file runs anywhere the app does. The
tests that need NumPy/Pillow skip rather than fail where they are absent.
"""

import base64
import os
import sys
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication                            # noqa: E402

APP = QApplication.instance() or QApplication([])

from PySide6.QtCore import QBuffer, QByteArray, QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter                   # noqa: E402

import draw as D                                                     # noqa: E402

try:
    import numpy  # noqa: F401
    from PIL import Image  # noqa: F401
    HAVE_TRACE = True
except Exception:                                                    # pragma: no cover
    HAVE_TRACE = False


def ring_png(w=200, h=200, outer=20, hole=60):
    """A transparent PNG with an opaque ring on it — a shape WITH a hole, which is the
    case an outer-contour-only tracer silently fills in."""
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#3366cc'))
    p.drawEllipse(QRectF(outer, outer, w - 2 * outer, h - 2 * outer))
    p.setCompositionMode(QPainter.CompositionMode_Clear)
    p.drawEllipse(QRectF((w - hole) / 2, (h - hole) / 2, hole, hole))
    p.end()
    return img


def data_uri(img):
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QBuffer.WriteOnly)
    img.save(buf, 'PNG')
    buf.close()
    return 'data:image/png;base64,' + base64.b64encode(bytes(ba)).decode()


def square_cutter(x, y, w, h, layer=1):
    """A punch shape whose single contour is the unit square — geometry we can reason
    about exactly, so a hole test is about the punch and not about the tracer."""
    return dict(type='punch', punch=True, x=x, y=y, w=w, h=h,
                subs=[[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]],
                name='square.png', stroke=D.PUNCH_INK, sw=1, fill=None, layer=layer)


class PunchTestCase(unittest.TestCase):
    """A window with an empty drawing, and a way to read what it renders."""

    def setUp(self):
        self.win = D.Main(no_assistant=True)
        self.c = self.win.canvas
        self.c.objs = []
        self.c.sel = None
        self.c.sels = []

    def tearDown(self):
        self.win.close()

    def render(self):
        """The drawing as it would EXPORT — render_to, the path PNG/PDF/Navigator use."""
        img = QImage(self.c.W, self.c.H, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        self.c.render_to(p)
        p.end()
        return img

    def alpha_at(self, x, y):
        return self.render().pixelColor(int(x), int(y)).alpha()

    def add_picture(self, x=100, y=100, w=200, h=200, colour='#cc2222'):
        src = QImage(100, 100, QImage.Format_ARGB32)
        src.fill(QColor(colour))
        o = dict(type='image', src=data_uri(src), x=x, y=y, w=w, h=h,
                 stroke=None, sw=0, fill=None, layer=self.c.active_layer)
        self.c.objs.append(o)
        return o

    def add_cutter(self, x=150, y=150, w=60, h=60):
        o = square_cutter(x, y, w, h, self.c.active_layer)
        self.c.objs.append(o)
        self.c._cid_for(o)
        return o


# --------------------------------------------------------------- 1. PNG → vector
@unittest.skipUnless(HAVE_TRACE, 'needs NumPy + Pillow')
class TestAlphaTrace(unittest.TestCase):
    """Done-means 1: a transparent PNG's alpha channel becomes a vector path, with no
    fringe of noise paths off its anti-aliased edge."""

    def test_traces_the_alpha_channel_not_the_colour(self):
        subs, (w, h) = D.trace_alpha(D.qimage_to_rgba(ring_png()))
        self.assertEqual((w, h), (200, 200))
        self.assertTrue(subs, 'a transparent PNG should trace to at least one contour')
        for sub in subs:
            self.assertGreaterEqual(len(sub), 3)

    def test_a_ring_traces_as_a_ring(self):
        """The counter of an 'O', the gap in a ring: an enclosed transparent region is a
        hole, and a punch built from it has to punch a ring rather than a disc."""
        shape = D.punch_shape_from_image(ring_png(), name='ring.png')
        self.assertIsNotNone(shape)
        self.assertEqual(len(shape['subs']), 2, 'outer outline + the enclosed hole')
        pp = D.punch_path(dict(shape, x=0, y=0, w=200, h=200))
        self.assertFalse(pp.contains(QPointF(100, 100)), 'the middle of the ring is a hole')
        self.assertTrue(pp.contains(QPointF(100, 30)), 'the rim of the ring is solid')

    def test_antialiased_edge_does_not_fringe(self):
        """Threshold at the midpoint and simplify, or a soft edge becomes dozens of
        one-pixel specks around the real outline."""
        shape = D.punch_shape_from_image(ring_png(), name='ring.png')
        self.assertLessEqual(len(shape['subs']), 4,
                             'an anti-aliased ring must not trace into a cloud of paths')
        longest = max(len(s) for s in shape['subs'])
        self.assertLess(longest, 200, 'the contour should be simplified, not per-pixel')

    def test_an_opaque_picture_has_no_silhouette(self):
        """A photograph is a solid rectangle to an alpha tracer, and saying so beats
        handing back a rectangle and calling it a punch."""
        opaque = QImage(80, 80, QImage.Format_ARGB32)
        opaque.fill(QColor('#808080'))
        subs, _ = D.trace_alpha(D.qimage_to_rgba(opaque))
        self.assertEqual(subs, [])
        self.assertIsNone(D.punch_shape_from_image(opaque, name='photo.png'))

    def test_geometry_is_normalised_so_resizing_is_free(self):
        shape = D.punch_shape_from_image(ring_png(), name='ring.png')
        for sub in shape['subs']:
            for u, v in sub:
                self.assertGreaterEqual(u, -0.01)
                self.assertLessEqual(u, 1.01)
                self.assertGreaterEqual(v, -0.01)
                self.assertLessEqual(v, 1.01)


# ------------------------------------------- 2. punch without converting to curves
class TestPunchIsNonDestructive(PunchTestCase):
    """Done-means 2, the acceptance test. The target keeps its own type."""

    def test_target_keeps_its_own_type(self):
        pic = self.add_picture()
        cut = self.add_cutter()
        self.c.set_selection([cut])
        done = self.c.punch(False)
        self.assertEqual(done, [pic])
        self.assertEqual(pic['type'], 'image', 'a placed picture must stay a placed picture')
        self.assertIn('src', pic, 'and must still carry its own pixels')
        self.assertEqual(pic.get('punchedby'), [cut['cid']])
        self.assertNotIn('nodes', pic)

    def test_a_shape_target_keeps_its_own_type_too(self):
        for kind, extra in (('rect', {}), ('ellipse', {}), ('quick', {'shape': 'star5'})):
            with self.subTest(kind=kind):
                self.c.objs = []
                o = dict(type=kind, x=100, y=100, w=200, h=200, stroke='#222', sw=2,
                         fill='#3366cc', layer=self.c.active_layer, **extra)
                self.c.objs.append(o)
                cut = self.add_cutter()
                self.c.set_selection([cut])
                self.c.punch(False)
                self.assertEqual(o['type'], kind)

    def test_the_hole_is_actually_a_hole(self):
        self.add_picture()
        cut = self.add_cutter(150, 150, 60, 60)
        self.c.set_selection([cut])
        self.c.punch(False)
        self.assertEqual(self.alpha_at(180, 180), 0, 'inside the punch: transparent')
        self.assertEqual(self.alpha_at(120, 120), 255, 'outside the punch: untouched')

    def test_frame_text_keeps_wrapping_through_a_punch(self):
        o = dict(type='ftext', x=100, y=100, w=260, h=160, text='word ' * 40,
                 size=18, fill='#111111', stroke=None, sw=0, layer=self.c.active_layer)
        self.c.objs.append(o)
        cut = self.add_cutter(150, 150, 50, 50)
        self.c.set_selection([cut])
        self.c.punch(False)
        self.assertEqual(o['type'], 'ftext')
        self.assertEqual(o['text'], 'word ' * 40)

    def test_an_unpunched_drawing_renders_identically(self):
        """The punch is an early branch in paint_object; nothing that is not punched may
        take a different route because of it."""
        self.add_picture()
        before = self.render()
        cut = self.add_cutter(600, 600, 40, 40)     # nowhere near the picture
        self.c.set_selection([cut])
        after = self.render()
        self.assertEqual(before, after, 'a punch shape alone must change no pixels')


# --------------------------------------------------------------- 3. punch-through
class TestPunchThrough(PunchTestCase):
    """Done-means 3: through every layer beneath, or only the selected one."""

    def _two_layers(self):
        low = self.c.layers[0]['id']
        high = self.c.add_layer()
        a = dict(type='rect', x=100, y=100, w=200, h=200, stroke=None, sw=0,
                 fill='#cc2222', layer=low)
        b = dict(type='rect', x=120, y=120, w=200, h=200, stroke=None, sw=0,
                 fill='#22cc22', layer=high)
        self.c.objs += [a, b]
        cut = square_cutter(160, 160, 40, 40, high)
        self.c.objs.append(cut)
        self.c._cid_for(cut)
        return a, b, cut

    def test_punch_takes_only_the_top_one(self):
        a, b, cut = self._two_layers()
        self.c.set_selection([cut])
        self.assertEqual(self.c.punch(False), [b])
        self.assertIsNone(a.get('punchedby'))

    def test_punch_through_takes_every_layer_below(self):
        a, b, cut = self._two_layers()
        self.c.set_selection([cut])
        done = self.c.punch(True)
        self.assertEqual(len(done), 2)
        self.assertEqual(a.get('punchedby'), [cut['cid']])
        self.assertEqual(b.get('punchedby'), [cut['cid']])
        self.assertEqual(self.alpha_at(180, 180), 0, 'the hole goes all the way through')

    def test_selecting_the_target_punches_exactly_that(self):
        a, b, cut = self._two_layers()
        self.c.set_selection([cut, a])
        self.assertEqual(self.c.punch(False), [a])
        self.assertIsNone(b.get('punchedby'))

    def test_a_punch_shape_is_never_a_target(self):
        _, _, cut = self._two_layers()
        other = square_cutter(150, 150, 80, 80, self.c.layers[0]['id'])
        self.c.objs.insert(0, other)
        self.c._cid_for(other)
        self.c.set_selection([cut])
        for o in self.c.punch(True):
            self.assertFalse(D.is_cutter(o))


# ------------------------------------------------------- 4. undoable, re-editable
class TestPunchIsReEditable(PunchTestCase):
    """Done-means 4. A one-way destructive operation would fail t93's whole point."""

    def test_moving_the_punch_shape_moves_the_hole(self):
        self.add_picture(100, 100, 300, 200)
        cut = self.add_cutter(150, 150, 50, 50)
        self.c.set_selection([cut])
        self.c.punch(False)
        self.assertEqual(self.alpha_at(175, 175), 0)
        self.c._shift_obj(cut, 100, 0)
        self.assertEqual(self.alpha_at(175, 175), 255, 'the old hole has healed')
        self.assertEqual(self.alpha_at(275, 175), 0, 'the hole is where the shape is now')

    def test_resizing_the_punch_shape_resizes_the_hole(self):
        self.add_picture(100, 100, 300, 300)
        cut = self.add_cutter(150, 150, 40, 40)
        self.c.set_selection([cut])
        self.c.punch(False)
        self.assertEqual(self.alpha_at(230, 230), 255)
        self.c._apply_resize(cut, dict(cut), 150, 150, 160, 160)
        self.assertEqual(self.alpha_at(230, 230), 0, 'a bigger punch is a bigger hole')

    def test_undo_puts_the_target_back(self):
        pic = self.add_picture()
        cut = self.add_cutter()
        self.c.set_selection([cut])
        self.c.punch(False)
        self.c.do_undo()
        self.assertIsNone(self.c.objs[0].get('punchedby'))
        self.assertEqual(self.alpha_at(180, 180), 255)

    def test_release_takes_the_hole_out_and_keeps_the_shape(self):
        pic = self.add_picture()
        cut = self.add_cutter()
        self.c.set_selection([cut])
        self.c.punch(False)
        self.c.set_selection([cut])
        self.assertEqual(self.c.release_punch(), 1)
        self.assertIsNone(pic.get('punchedby'))
        self.assertIn(cut, self.c.objs, 'releasing a punch does not delete the punch shape')

    def test_deleting_the_punch_shape_heals_the_hole(self):
        """The hole is resolved from the cutter's live geometry, so no cutter is no hole —
        rather than a dangling reference or a stale baked-in void."""
        self.add_picture()
        cut = self.add_cutter()
        self.c.set_selection([cut])
        self.c.punch(False)
        self.c.objs.remove(cut)
        self.assertEqual(self.alpha_at(180, 180), 255)

    def test_any_drawn_shape_can_become_a_punch_shape(self):
        o = dict(type='quick', shape='heart', x=150, y=150, w=80, h=80, stroke='#222',
                 sw=2, fill='#ffcc00', layer=self.c.active_layer)
        self.c.objs.append(o)
        self.c.set_selection([o])
        self.assertEqual(self.c.make_punch_shape(), [o])
        self.assertTrue(D.is_cutter(o))
        self.assertIsNotNone(o.get('cid'))


# ------------------------------------- punch shapes are guides, and never exported
class TestCutterIsNotInk(PunchTestCase):
    def test_a_punch_shape_appears_in_no_export(self):
        self.add_cutter(150, 150, 100, 100)
        self.assertEqual(self.alpha_at(200, 200), 0,
                         'the punch outline is a screen guide, not ink')

    def test_the_canvas_does_show_it(self):
        """…but you have to be able to see the thing you are about to punch with."""
        cut = self.add_cutter(150, 150, 100, 100)
        img = QImage(self.c.W, self.c.H, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        D._SHOW_CUTTERS = True
        try:
            D.paint_object(p, cut, False)
        finally:
            D._SHOW_CUTTERS = False
        p.end()
        self.assertGreater(img.pixelColor(200, 200).alpha(), 0)


# --------------------------------------------------------------- save / round-trip
class TestPunchSurvivesSaving(PunchTestCase):
    def setUp(self):
        super().setUp()
        self.target = dict(type='rect', x=100, y=100, w=200, h=200, stroke='#222222',
                           sw=2, fill='#3366cc', layer=self.c.active_layer)
        self.c.objs.append(self.target)
        self.cut = self.add_cutter(150, 150, 60, 60)
        self.c.set_selection([self.cut])
        self.c.punch(False)
        self.path = tempfile.mktemp(suffix='.svg')

    def tearDown(self):
        super().tearDown()
        if os.path.exists(self.path):
            os.unlink(self.path)

    def test_svg_carries_a_real_mask(self):
        self.c.export_svg(self.path)
        txt = open(self.path, encoding='utf-8').read()
        self.assertIn('<mask id="punch', txt, 'the hole must be in the SVG, not only in the app')
        self.assertIn('mask="url(#punch', txt)
        self.assertNotIn(D.PUNCH_INK.lstrip('#'), txt, 'the cutter outline is not exported')

    def test_the_punched_object_is_spliced_once(self):
        """Spliced for its mask AND rendered natively would stack an unpunched copy
        underneath the punched one, which looks like the punch silently failing."""
        self.c.export_svg(self.path)
        txt = open(self.path, encoding='utf-8').read()
        self.assertEqual(txt.count('#3366cc'), 1)

    def test_pdf_keeps_a_punched_object_vector(self):
        """A punched object is cut with a clip path when the painter is writing a PDF, and
        with a composited layer when it is writing pixels. Get that the wrong way round and
        "vector PDF — scales to any paper size without a hint of blur" quietly becomes a
        bitmap of the object at whatever resolution the export happened to use."""
        from PySide6.QtGui import QPageSize, QPainter, QPdfWriter
        pdf = tempfile.mktemp(suffix='.pdf')
        try:
            w = QPdfWriter(pdf)
            w.setPageSize(QPageSize(QPageSize.A4))
            p = QPainter(w)
            self.assertTrue(D._painter_is_vector(p), 'a PDF painter is the vector route')
            p.setRenderHint(QPainter.Antialiasing)
            self.c.render_to(p)
            p.end()
            self.assertGreater(os.path.getsize(pdf), 0)
        finally:
            if os.path.exists(pdf):
                os.unlink(pdf)

    def test_pixels_are_not_the_vector_route(self):
        from PySide6.QtGui import QPainter
        img = QImage(40, 40, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        try:
            self.assertFalse(D._painter_is_vector(p))
        finally:
            p.end()

    def test_reopening_keeps_the_punch_live(self):
        self.c.export_svg(self.path)
        other = D.Main(no_assistant=True)
        try:
            self.assertTrue(other.canvas.load_svg(self.path))
            objs = other.canvas.objs
            tgt = next(o for o in objs if o['type'] == 'rect')
            cut = next(o for o in objs if D.is_cutter(o))
            self.assertEqual(tgt.get('punchedby'), [cut['cid']])
            self.assertIsNotNone(D.punch_holes(tgt, objs),
                                 'the hole still resolves after a round-trip')
        finally:
            other.close()


# ----------------------------------------------- 5. the boolean ops behind it all
class TestBooleanPathOps(PunchTestCase):
    """Done-means 5. Union/Subtract/Intersect were already in the app (JAN-686 found
    `combine_selection` already shipping); Difference is the one that was missing."""

    def _pair(self):
        a = dict(type='rect', x=100, y=100, w=100, h=100, stroke='#222', sw=2,
                 fill='#cfe3ef', layer=self.c.active_layer)
        b = dict(type='rect', x=150, y=150, w=100, h=100, stroke='#222', sw=2,
                 fill='#cfe3ef', layer=self.c.active_layer)
        self.c.objs += [a, b]
        self.c.set_selection([a, b])
        return a, b

    def test_every_op_produces_a_real_path(self):
        for op in ('union', 'subtract', 'intersect', 'difference'):
            with self.subTest(op=op):
                self.c.objs = []
                self._pair()
                new = self.c.combine_selection(op)
                self.assertIsNotNone(new, f'{op} produced nothing')
                self.assertEqual(new['type'], 'nodes')
                self.assertGreaterEqual(len(new['nodes']), 3)

    def test_difference_excludes_the_overlap(self):
        self._pair()
        new = self.c.combine_selection('difference')
        pp = D.node_painter_path(new)
        self.assertFalse(pp.contains(QPointF(175, 175)), 'the overlap is excluded')
        self.assertTrue(pp.contains(QPointF(120, 120)), 'what only one shape covered stays')


# ------------------------------------------------- a crash found on the way past
class TestFrameTextCanBeMoved(PunchTestCase):
    """Not a punch test. `Canvas._shift_obj` listed the types that move by their x/y and
    left 'ftext' out, so it fell through to the `o['pts']` branch and dragging a frame-text
    box raised KeyError: 'pts'. Found while adding 'punch' to the same tuple; the fix is
    the same word, so the test lives with it."""

    def test_dragging_a_frame_text_box_does_not_crash(self):
        o = dict(type='ftext', x=100, y=100, w=200, h=120, text='hello', size=18,
                 fill='#111111', stroke=None, sw=0, layer=self.c.active_layer)
        self.c.objs.append(o)
        self.c._shift_obj(o, 40, 25)
        self.assertEqual((o['x'], o['y']), (140, 125))


# -------------------------------------------------------------- the words we used
class TestItIsCalledAPunch(unittest.TestCase):
    """Done-means 6. CraftArtist users are searching for the word. "Boolean subtract" is
    not the word."""

    SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'draw.py')

    def test_the_app_says_punch_well(self):
        txt = open(self.SRC, encoding='utf-8').read()
        self.assertIn('Punch Well', txt)
        self.assertIn('Punch Through', txt)

    def test_the_feature_register_says_punch(self):
        here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        reg = os.path.join(here, 'tools', 'site_features.py')
        if not os.path.exists(reg):
            self.skipTest('not running from a source checkout')
        txt = open(reg, encoding='utf-8').read()
        self.assertIn('punch well', txt.lower())


if __name__ == '__main__':
    unittest.main()
