"""The Gallery's thumbnails are whole at every width the panel can be (JAN-1006 d).

    QT_QPA_PLATFORM=offscreen python3 apps/draw/test_gallery.py

PAGEdesigner's fix (d) was clip art cut in half; here it was cut down the side.
The grids were three and two fixed columns, and at the panel's opening 210px the
last column was cut through behind a sideways scroll bar. Then, once they flowed,
a heading too wide to wrap still held the content wider than the panel at its
180px floor. So: at the floor and wider, nothing is wider than the viewport, and
every thumbnail lies wholly inside it.
"""
import os
import sys
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QPoint, QRect, Qt                     # noqa: E402
from PySide6.QtWidgets import QApplication, QScrollArea, QToolButton   # noqa: E402

APP = QApplication.instance() or QApplication(['test_gallery'])
import draw                                                     # noqa: E402


def pump(n=30):
    for _ in range(n):
        APP.processEvents()


class GalleryThumbnails(unittest.TestCase):
    def test_whole_at_every_width(self):
        w = draw.Main(); w.resize(1400, 900); w.show(); pump(60)
        w.d_assets.raise_(); pump()
        sa = w.d_assets.findChild(QScrollArea)
        content = sa.widget()
        for want in (40, 180, 210, 260, 340, 420):
            with self.subTest(width=want):
                w.resizeDocks([w.d_assets], [want], Qt.Horizontal); pump(40)
                view = sa.viewport().width()
                self.assertLessEqual(content.width(), view,
                                     f'content {content.width()}px in a {view}px panel')
                room = QRect(0, 0, view, content.height())
                cut = [b.toolTip() for b in content.findChildren(QToolButton)
                       if not room.contains(QRect(b.mapTo(content, QPoint(0, 0)), b.size()))]
                self.assertEqual(cut, [], f'cut at {w.d_assets.width()}px')
        w.close()


if __name__ == '__main__':
    unittest.main()
