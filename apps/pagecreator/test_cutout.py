"""Does Cutout Studio show you which side of the cut is going?

    cd apps/pagecreator && python3 -m unittest -v test_cutout

JAN-943, from JAN-929. Serif teaches this studio with one sentence, and the
transcript grain on JAN-622 found it in *three* videos — PagePlus, DrawPlus and
WebPlus, the same words each time:

    "to get a better idea of the areas that are to be kept and those that are to
    be discarded I can click the **show tinted** button — areas marked in red
    will be discarded"

JAN-929 built it in WEBcreator; this studio is the same code and had the same
gap, so this is the PagePlus half of the same button.

**Why these assert on the composite and not on the flag.** ``show_tinted`` is a
bool, and a test that reads it back passes against a tint that is never painted.
It also passes against the two wrong paintings, which is the half that matters:
a tint that leaves the checkerboard showing says only *that* a pixel goes, and a
flat red wash paints out *what* goes with it — and what goes with it is the thing
you are squinting at on a fiddly edge (*"you can see the area around the cat's
ear hasn't been removed"*). So each case here reads ``_composite()`` back and
rejects both.

``unittest`` and not pytest, offscreen Qt, to match ``test_picture_fit`` beside
it; it needs nothing installed.
"""

import os
import sys
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtGui import QColor, QImage                              # noqa: E402
from PySide6.QtWidgets import QApplication                            # noqa: E402

APP = QApplication.instance() or QApplication([])

import pagecreator as P                                               # noqa: E402

BG = '#ffffff'      #: the background the Discard wand floods
SUBJECT = '#d02020' #: the subject, a colour the wand's tolerance cannot reach from BG


def fixture():
    """White background with a red square in the middle of it — the cat and the sky."""
    img = QImage(40, 40, QImage.Format_ARGB32)
    img.fill(QColor(BG))
    for y in range(12, 28):
        for x in range(12, 28):
            img.setPixelColor(x, y, QColor(SUBJECT))
    return img


def rgb_at(dlg, x, y):
    return [int(v) for v in dlg._composite()[y, x, :3]]


class ShowTinted(unittest.TestCase):
    """Serif's second view of the mask, as a checkbox beside Show outline."""

    def setUp(self):
        self.dlg = P.CutoutStudio(None, fixture())

    def tearDown(self):
        self.dlg.deleteLater()

    def test_the_control_is_there_and_off(self):
        self.assertEqual(self.dlg.tint_cb.text(), 'Show tinted', 'Serif names the control')
        self.assertFalse(self.dlg.tint_cb.isChecked(),
                         'the first sight of the dialog is the picture')
        self.assertFalse(self.dlg.show_tinted)

    def test_tinting_reddens_what_is_to_be_discarded_without_hiding_it(self):
        dlg = self.dlg
        dlg._flood_discard(1, 1)
        dlg.outline_cb.setChecked(False)

        grey = rgb_at(dlg, 1, 1)
        self.assertEqual(grey[0], grey[1], 'untinted, the discarded corner is the checkerboard')

        dlg.tint_cb.setChecked(True)
        self.assertTrue(dlg.show_tinted, 'the checkbox did not reach the dialog')
        corner = rgb_at(dlg, 1, 1)
        self.assertGreater(corner[0], corner[1], 'the discarded corner is not red at all')
        self.assertNotEqual(corner, grey, 'the tint left the checkerboard showing')
        self.assertNotEqual(corner, list(P.CUT_RED), 'the tint painted the picture out')
        self.assertEqual(rgb_at(dlg, 20, 20), [208, 32, 32],
                         'the tint spread onto the subject that is being kept')

    def test_two_discarded_colours_stay_two_colours_under_the_tint(self):
        """The flat-wash rejection, said properly. One pixel's worth of "not pure
        red" can still be a wash with the alpha turned down; what proves the
        picture is showing through is that two discarded pixels of different
        colours are still different after it."""
        dlg = self.dlg
        dlg._flood_discard(1, 1)            # the sky goes
        dlg._set_mode('erase')
        dlg._apply_at(20, 20)               # and so does the middle of the cat
        dlg.tint_cb.setChecked(True)

        sky, cat = rgb_at(dlg, 1, 1), rgb_at(dlg, 20, 20)
        self.assertNotEqual(sky, cat, 'the tint flattened two colours into one wash')
        for px, name in ((sky, 'sky'), (cat, 'cat')):
            self.assertGreater(px[0], px[1], f'the discarded {name} is not red at all')

    def test_the_two_views_are_checkboxes_and_not_a_radio_pair(self):
        """Both on together is how the videos use them, so each direction of the
        pair is asserted: a radio button would be caught by only one of them."""
        dlg = self.dlg
        dlg._flood_discard(1, 1)
        self.assertTrue(dlg.outline_cb.isChecked(), 'the outline starts on')

        dlg.tint_cb.setChecked(True)
        self.assertTrue(dlg.outline_cb.isChecked(), 'turning the tint on turned the outline off')
        corner = rgb_at(dlg, 1, 1)
        self.assertEqual(rgb_at(dlg, 12, 12), list(P.CUT_RED),
                         'the outline went out when the tint came on')
        self.assertGreater(corner[0], corner[1], 'the outline kept the tint from painting')

        dlg.outline_cb.setChecked(False)
        self.assertTrue(dlg.tint_cb.isChecked(), 'turning the outline off turned the tint off')
        self.assertEqual(rgb_at(dlg, 1, 1), corner, 'the outline took the tint with it')


if __name__ == '__main__':
    unittest.main()
