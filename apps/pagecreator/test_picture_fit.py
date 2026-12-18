"""Does a dropped asset show all of itself, and does Fill reach a picture?

    cd ~/.local/share/pagecreator && python3 -m unittest -v test_picture_fit

JAN-754, under JAN-737. Two lines of Jan's handwritten review of 18 December,
both of which he marked uncertain, and both of which reproduced:

    (PAGE) Assets open only showing part of asset.   (margin: "also doesn't work")
    (PAGE) Fill doesn't work?

``unittest`` and not pytest, to match ``test_hints`` and ``test_chrome`` in the
sibling apps, which need nothing installed.

**Why these assert on pixels and not on properties.** Both defects were in the
painter, not in the model. ``o['fill']`` was being set correctly by Swatches the
whole time -- ``_apply_colour`` writes it -- and ``o['fit']`` was a real stored
property with a real combo box driving it. A test that reads either back off the
dict passes on the broken code. So each case here renders the object through the
same ``paint_obj`` the canvas and the PDF/HTML exporters use, and counts what
came out.

  * ``AssetShowsAllOfItself`` places an asset the way the Assets panel does, via
    ``_picture_at``, then resizes the frame the way a user drags it. The source
    is a 10x10 grid of distinct colours so "how much is visible" is countable
    rather than a judgement. On the old default (``fit='cover'``) a frame dragged
    to 120x320 showed **40** of those 100 cells.
  * ``FillReachesThePicture`` uses a *transparent* asset, because that is what
    clip art and badges are. An opaque photo hides its own backdrop legitimately,
    so testing Fill with one proves nothing either way -- that is precisely why
    the bug survived: Fill was painted only under ``fit='contain'``.
"""

import base64
import os
import sys
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QBuffer, QPointF, Qt                       # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter                    # noqa: E402
from PySide6.QtWidgets import QApplication                            # noqa: E402

APP = QApplication.instance() or QApplication([])

import pagecreator as P                                               # noqa: E402

GRID = 10          #: the source asset is GRID x GRID distinctly-coloured cells
CELL = 20          #: px per cell, so the asset is 200x200
FILL = '#ff00ff'   #: a colour nothing else in these fixtures uses


def _cell_colour(gx, gy):
    return QColor.fromHsv((gx * GRID + gy) * 360 // (GRID * GRID), 255, 230)


def _grid_asset_uri():
    """A GRID x GRID checker of distinct hues, as a PNG data URI."""
    img = QImage(GRID * CELL, GRID * CELL, QImage.Format_ARGB32)
    p = QPainter(img)
    for gy in range(GRID):
        for gx in range(GRID):
            p.fillRect(gx * CELL, gy * CELL, CELL, CELL, _cell_colour(gx, gy))
    p.end()
    return _png_uri(img)


def _transparent_asset_uri():
    """What clip art actually is: a small opaque blob, transparent everywhere else."""
    img = QImage(200, 50, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.fillRect(80, 20, 40, 10, QColor('#2a7d6b'))
    p.end()
    return _png_uri(img)


def _png_uri(img):
    buf = QBuffer()
    buf.open(QBuffer.WriteOnly)
    img.save(buf, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(bytes(buf.data())).decode()


def _render(obj, site):
    w, h = int(obj['w']), int(obj['h'])
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    P.paint_obj(p, obj, site, None, edit=False)
    p.end()
    return img


def _cells_visible(img):
    """How many of the source's GRID x GRID cells survived, as a percentage."""
    wanted = {(gx, gy): _cell_colour(gx, gy).getRgb()[:3]
              for gy in range(GRID) for gx in range(GRID)}
    seen = set()
    for y in range(img.height()):
        for x in range(img.width()):
            c = QColor(img.pixel(x, y))
            if c.alpha() < 128:
                continue
            best, dist = None, 1e9
            for key, (r, g, b) in wanted.items():
                d = (c.red() - r) ** 2 + (c.green() - g) ** 2 + (c.blue() - b) ** 2
                if d < dist:
                    dist, best = d, key
            if dist < 900:
                seen.add(best)
    return len(seen) * 100 // (GRID * GRID)


def _count(img, pred):
    return sum(1 for y in range(img.height()) for x in range(img.width())
               if pred(QColor(img.pixel(x, y))))


_IS_FILL = (lambda c: c.alpha() > 128 and c.red() > 200
            and c.green() < 60 and c.blue() > 200)


class _Snap:
    def snap(self, v):
        return v


class _Placer:
    """Just enough of MainWindow to drive the real `_picture_at`."""
    _picture_at = P.MainWindow._picture_at

    def __init__(self):
        self.site = {'assets': {}}
        self.view = _Snap()


class AssetShowsAllOfItself(unittest.TestCase):
    """An asset is a whole thing; resizing its frame must not crop it away."""

    def setUp(self):
        P._PIX.clear()
        self.win = _Placer()
        self.key = P.add_asset(self.win.site, _grid_asset_uri())
        self.obj = self.win._picture_at(self.key, QPointF(400, 400))

    def test_placed_asset_is_fitted_not_cropped(self):
        self.assertEqual(
            self.obj['fit'], P.ASSET_FIT,
            'the Assets panel must place an asset with ASSET_FIT, not the picture-frame default')

    def test_resizing_the_frame_keeps_the_whole_asset(self):
        # The three shapes a user drags a dropped asset into. On fit='cover'
        # these showed 70%, 40% and 54% of the asset respectively.
        for w, h in ((320, 120), (120, 320), (400, 80)):
            with self.subTest(frame=f'{w}x{h}'):
                obj = dict(self.obj, w=w, h=h)
                self.assertEqual(
                    _cells_visible(_render(obj, self.win.site)), 100,
                    f'a {w}x{h} frame hid part of the asset')

    def test_cover_still_crops_for_a_picture_frame(self):
        # The fix is scoped to assets on purpose: a photo dropped into a frame
        # the user drew should still fill and crop, the way PagePlus does it.
        obj = dict(self.obj, w=120, h=320, fit='cover')
        self.assertLess(
            _cells_visible(_render(obj, self.win.site)), 100,
            "fit='cover' is meant to crop -- only the asset default moved")


class FillReachesThePicture(unittest.TestCase):
    """Swatches > Fill on a picture must show, in every fit mode."""

    def setUp(self):
        P._PIX.clear()
        self.site = {'assets': {}}
        self.key = P.add_asset(self.site, _transparent_asset_uri())

    def _fill_pixels(self, **props):
        obj = P.mk('picture', 0, 0, 120, 120)
        obj['fill'] = FILL
        obj.update(props)
        return _count(_render(obj, self.site), _IS_FILL)

    def test_fill_shows_through_a_transparent_asset_in_every_fit(self):
        for fit in ('cover', 'contain', 'stretch'):
            with self.subTest(fit=fit):
                self.assertGreater(
                    self._fill_pixels(src=self.key, fit=fit), 200,
                    f'Fill was ignored with fit={fit!r}')

    def test_fill_shows_on_an_empty_frame(self):
        self.assertGreater(
            self._fill_pixels(src=None), 200,
            'Fill was ignored on a frame with no picture in it yet')

    def test_fill_still_works_on_a_shape(self):
        # The control Jan used writes the same property on shapes; this is the
        # half that was never broken, kept so a regression tells us which half.
        obj = P.mk('shape', 0, 0, 100, 60)
        obj['fill'] = FILL
        self.assertGreater(_count(_render(obj, {}), _IS_FILL), 1000)


if __name__ == '__main__':
    unittest.main()
