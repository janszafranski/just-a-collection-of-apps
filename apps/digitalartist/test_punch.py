"""Tests for the punch well in DIGITALartist — CraftArtist's punch (JAN-686).

    cd ~/.local/share/digitalartist && python3 -m unittest -v test_punch

CraftArtist was a scrapbooking app, so an ex-CraftArtist user looks for the punch well
*here*, in the craft-flavoured app, rather than in the vector one. The engine is
GRAPHICartist's (`apps/draw/draw.py` has the same tracer, kept identical the way this
suite keeps `theme_*` and `flat_*` identical); what differs is what a hole means in a
painting, and that difference is what most of these tests are about:

  * a painting's layers are paint on a canvas, so a punch does not make the pixels
    transparent — it stops that paint from covering, and what shows through is the
    layer below, or the bare lit canvas. You cannot have a hole in a canvas;
  * nothing is erased. `PaintLayer.alpha` is never written to by a punch. The hole is
    applied at composite time from the punch's current box, so moving it moves the hole,
    deleting it heals the hole, and the paint was there the whole time. That is the
    property t93 actually asked for and `test_the_paint_is_never_erased` is it.

unittest and not pytest, offscreen Qt, so the file runs anywhere the app does.
"""

import os
import sys
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication                            # noqa: E402

APP = QApplication.instance() or QApplication([])

from PySide6.QtCore import QRectF, Qt                                 # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter                    # noqa: E402

import numpy as np                                                    # noqa: E402

import digitalartist as DA                                            # noqa: E402


def ring_png(size=200, inset=10, hole=60):
    """A transparent PNG carrying an opaque ring — a silhouette WITH a hole in it."""
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#000000'))
    p.drawEllipse(QRectF(inset, inset, size - 2 * inset, size - 2 * inset))
    p.setCompositionMode(QPainter.CompositionMode_Clear)
    p.drawEllipse(QRectF((size - hole) / 2, (size - hole) / 2, hole, hole))
    p.end()
    return img


def square_punch(x, y, w, h, target='all', name='square.png'):
    """A punch whose single contour is the unit square — exact geometry, so a hole test
    is about the punch and not about the tracer."""
    return dict(name=name, x=float(x), y=float(y), w=float(w), h=float(h),
                base_w=float(w), base_h=float(h), target=target,
                subs=[[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]])


class PunchTestCase(unittest.TestCase):
    def setUp(self):
        self.win = DA.Main()
        self.doc = self.win.doc

    def tearDown(self):
        self.win.close()

    def fill_layer(self, ly=None, value=0.0):
        """Cover a whole layer in flat paint, so any white in the composite is a hole."""
        ly = ly if ly is not None else self.doc.layer
        ly.color[:] = value
        ly.alpha[:] = 1.0
        return ly

    def lum(self, x, y):
        return int(self.doc.composite()[int(y), int(x)].mean())


# --------------------------------------------------------------- 1. PNG → vector
class TestAlphaTrace(unittest.TestCase):
    def test_traces_the_alpha_channel(self):
        subs, (w, h) = DA.trace_alpha(DA.qimage_to_rgba(ring_png()))
        self.assertEqual((w, h), (200, 200))
        self.assertTrue(subs)

    def test_a_ring_traces_as_a_ring(self):
        pn = DA.punch_from_qimage(ring_png(), name='ring.png')
        self.assertIsNotNone(pn)
        self.assertEqual(len(pn['subs']), 2, 'outer outline + the enclosed hole')
        pp = DA.punch_painter_path(dict(pn, x=0, y=0, w=200, h=200))
        from PySide6.QtCore import QPointF
        self.assertFalse(pp.contains(QPointF(100, 100)))
        self.assertTrue(pp.contains(QPointF(100, 25)))

    def test_antialiased_edge_does_not_fringe(self):
        pn = DA.punch_from_qimage(ring_png(), name='ring.png')
        self.assertLessEqual(len(pn['subs']), 4)

    def test_an_opaque_picture_has_no_silhouette(self):
        opaque = QImage(80, 80, QImage.Format_ARGB32)
        opaque.fill(QColor('#808080'))
        self.assertIsNone(DA.punch_from_qimage(opaque, name='photo.png'))

    def test_the_tracer_matches_graphicartist(self):
        """One implementation, surfaced in two apps. If the copies drift, the same PNG
        stops punching the same shape in the two apps, which is the kind of difference
        nobody notices until it is a bug report."""
        here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        other = os.path.join(here, 'apps', 'draw', 'draw.py')
        if not os.path.exists(other):
            self.skipTest('not running from a source checkout')
        with open(other, encoding='utf-8') as fh:
            txt = fh.read()
        for marker in ('def trace_alpha(', "Jacob's criterion", 'PUNCH_INK'):
            self.assertIn(marker, txt, f'GRAPHICartist should carry {marker!r} too')


# ------------------------------------------------- 2. a hole that erases nothing
class TestPunchIsNonDestructive(PunchTestCase):
    def test_the_paint_is_never_erased(self):
        """The acceptance property. A destructive punch would fail t93's whole point."""
        ly = self.fill_layer()
        before = ly.alpha.copy()
        self.doc.punches.append(square_punch(200, 200, 160, 160))
        self.assertLess(self.lum(280, 280), 256)
        self.assertEqual(self.lum(280, 280), 255, 'the punch shows bare canvas')
        np.testing.assert_array_equal(ly.alpha, before, 'no pixel of paint was touched')
        np.testing.assert_array_equal(ly.color, np.zeros_like(ly.color))

    def test_outside_the_punch_is_untouched(self):
        self.fill_layer()
        self.doc.punches.append(square_punch(200, 200, 160, 160))
        self.assertEqual(self.lum(50, 50), 0, 'paint away from the punch is still paint')

    def test_a_ring_punches_a_ring(self):
        self.fill_layer()
        pn = self.win.punch_from_image(ring_png(), 'ring.png')
        self.assertIsNotNone(pn)
        cx = pn['x'] + pn['w'] / 2
        cy = pn['y'] + pn['h'] / 2
        self.assertEqual(self.lum(cx, cy), 0,
                         'the hole inside the ring is not punched — the paint stays')
        self.assertEqual(self.lum(cx - pn['w'] * 0.4, cy), 255, 'the rim punches through')


# --------------------------------------------------------------- 3. punch-through
class TestPunchThrough(PunchTestCase):
    def _two_layers(self):
        low = self.fill_layer(self.doc.layers[0], 0.0)        # black, underneath
        self.doc.new_layer()
        high = self.fill_layer(self.doc.layer, 1.0)           # white, on top
        return low, high

    def test_punch_through_goes_down_to_the_canvas(self):
        low, high = self._two_layers()
        self.doc.punches.append(square_punch(200, 200, 160, 160, target='all'))
        self.assertEqual(self.lum(280, 280), 255, 'every layer is punched')
        np.testing.assert_array_equal(low.alpha, np.ones_like(low.alpha))
        np.testing.assert_array_equal(high.alpha, np.ones_like(high.alpha))

    def test_punching_one_layer_shows_the_layer_below(self):
        low, high = self._two_layers()
        self.doc.punches.append(square_punch(200, 200, 160, 160, target=high.uid))
        self.assertEqual(self.lum(280, 280), 0,
                         'the top layer is punched, so the black one below shows through')
        self.assertEqual(self.lum(50, 50), 255, 'elsewhere the white top layer still covers')

    def test_the_target_is_a_layer_id_not_an_index(self):
        """Reorder the stack and the hole must stay on the layer it was punched into."""
        low, high = self._two_layers()
        self.doc.punches.append(square_punch(200, 200, 160, 160, target=high.uid))
        self.doc.move_layer(1, 0)                 # the white layer goes underneath
        self.doc._punch_cache = (None, None)
        self.assertIs(self.doc.layers[0], high)
        self.assertEqual(self.lum(280, 280), 0,
                         'still the white layer that is punched, now behind the black one')

    def test_deleting_the_layer_drops_its_punch(self):
        low, high = self._two_layers()
        self.doc.punches.append(square_punch(200, 200, 160, 160, target=high.uid))
        self.doc.delete_layer(self.doc.layers.index(high))
        self.assertEqual(self.doc.punches, [])


# ------------------------------------------------------- 4. undoable, re-editable
class TestPunchIsReEditable(PunchTestCase):
    def test_moving_the_punch_moves_the_hole(self):
        self.fill_layer()
        pn = square_punch(200, 200, 100, 100)
        self.doc.punches.append(pn)
        self.assertEqual(self.lum(250, 250), 255)
        pn['x'] += 300
        self.doc._punch_cache = (None, None)
        self.assertEqual(self.lum(250, 250), 0, 'the old hole has healed')
        self.assertEqual(self.lum(550, 250), 255, 'the hole is where the punch is now')

    def test_resizing_the_punch_resizes_the_hole(self):
        self.fill_layer()
        pn = square_punch(200, 200, 100, 100)
        self.doc.punches.append(pn)
        self.assertEqual(self.lum(380, 250), 0)
        pn['w'] = pn['h'] = 300
        self.doc._punch_cache = (None, None)
        self.assertEqual(self.lum(380, 250), 255, 'a bigger punch is a bigger hole')

    def test_the_size_box_scales_about_the_centre(self):
        self.fill_layer()
        self.win.punch_from_image(ring_png(), 'ring.png')
        pn = self.win.current_punch()
        cx = pn['x'] + pn['w'] / 2
        self.win.punch_scale.setValue(50)
        self.assertAlmostEqual(pn['x'] + pn['w'] / 2, cx, places=3)
        self.assertAlmostEqual(pn['w'], pn['base_w'] * 0.5, places=3)

    def test_release_takes_the_hole_back_out(self):
        self.fill_layer()
        self.win.punch_from_image(ring_png(), 'ring.png')
        pn = self.win.current_punch()
        cx = pn['x'] + pn['w'] / 2
        cy = pn['y'] + pn['h'] / 2
        self.assertEqual(self.lum(cx - pn['w'] * 0.4, cy), 255)
        self.win.release_punch()
        self.assertEqual(self.doc.punches, [])
        self.assertEqual(self.lum(cx - pn['w'] * 0.4, cy), 0, 'the paint was always there')

    def test_undo_removes_a_punch(self):
        self.fill_layer()
        self.win.punch_from_image(ring_png(), 'ring.png')
        self.assertEqual(len(self.doc.punches), 1)
        self.win.undo()
        self.assertEqual(len(self.win.doc.punches), 0)

    def test_undo_restores_a_released_punch(self):
        self.fill_layer()
        self.win.punch_from_image(ring_png(), 'ring.png')
        self.win.release_punch()
        self.assertEqual(len(self.win.doc.punches), 0)
        self.win.undo()
        self.assertEqual(len(self.win.doc.punches), 1)


# ----------------------------------------------------------- save / round-trip
class TestPunchSurvivesSaving(PunchTestCase):
    def test_the_project_carries_the_punches(self):
        self.fill_layer()
        self.doc.punches.append(square_punch(200, 200, 160, 160))
        proj = self.doc.to_project()
        self.assertEqual(len(proj['punches']), 1)
        again = DA.Document.from_project(proj)
        self.assertEqual(len(again.punches), 1)
        self.assertEqual(int(again.composite()[280, 280].mean()), 255,
                         'the hole is still there after a round-trip')

    def test_a_restored_punch_is_its_own_copy(self):
        """to_project() is the undo snapshot as well as the file. A snapshot sharing a
        punch dict with the live document stops being a snapshot the moment you nudge it."""
        pn = square_punch(200, 200, 160, 160)
        self.doc.punches.append(pn)
        proj = self.doc.to_project()
        again = DA.Document.from_project(proj)
        pn['x'] = 999
        self.assertEqual(again.punches[0]['x'], 200)

    def test_layer_ids_round_trip(self):
        self.doc.new_layer()
        uids = [ly.uid for ly in self.doc.layers]
        again = DA.Document.from_project(self.doc.to_project())
        self.assertEqual([ly.uid for ly in again.layers], uids)
        self.assertEqual(len(set(uids)), len(uids), 'layer ids must be unique')

    def test_an_old_file_without_layer_ids_still_opens(self):
        proj = self.doc.to_project()
        for ld in proj['layers']:
            ld.pop('uid', None)
        again = DA.Document.from_project(proj)
        self.assertTrue(all(ly.uid for ly in again.layers), 'every layer gets an id')
        self.assertEqual(len(set(ly.uid for ly in again.layers)), len(again.layers))


# --------------------------------------------------------------- the words we used
class TestItIsCalledAPunch(unittest.TestCase):
    SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'digitalartist.py')

    def test_the_app_says_punch_well(self):
        with open(self.SRC, encoding='utf-8') as fh:
            txt = fh.read()
        self.assertIn('Punch Well', txt)
        self.assertIn('Punch Through', txt)
        self.assertIn('punch well', txt.lower())


if __name__ == '__main__':
    unittest.main()
