"""Does a reflowed object keep a box to be seen in?

    cd ~/.local/share/pagecreator && python3 -m unittest -v test_publish_reflow

JAN-946, the PAGEcreator half of JAN-945. A published responsive page below
``BRK`` stops being a scaled fixed canvas and REFLOWS into a single column:
every ``.obj`` goes ``width:100%!important;height:auto!important``. Sending a
drawn height to ``auto`` is right for text and for a picture, both of which
bring their own content height -- and wrong for every object whose content is
absolutely positioned or is a replaced element, because those bring either no
height at all or a height nobody chose. Those are the objects ``page_html``
hands a ``aspect-ratio:{w}/{h}`` override to, and this file is what says the
override is still there.

**Why a separate file from ``test_picture_fit.py``.** That suite renders
through ``paint_obj`` and counts pixels, because both defects it covers were in
the painter. This one reads the HTML and CSS that ``publish_site`` wrote,
because the defect it covers exists *only* in published output: the editor
never reflows, so the canvas cannot show it and a painter test cannot see it.
Different question, different evidence, different file.

**Why not ``test_parity.py``,** which is what the sibling suites in
``apps/webcreator`` and ``apps/paint`` are called: that name means "the
evidence behind ``docs/FEATURE-PARITY.md``" and is read that way by
``tools/parity-counts.py``, which counts ``def test_`` in it against the
register's boxes. PAGEcreator keeps no register, so a file of that name here
would be evidence for a document that does not exist.

``unittest`` and not pytest, and ``QT_QPA_PLATFORM=offscreen``, for the reason
``test_picture_fit.py`` gives: that is what the sibling suites use and it needs
nothing installed. Nothing here draws anything -- ``publish_site`` is string
arithmetic over the document -- but importing ``pagecreator`` builds Qt classes,
so the platform plugin still has to resolve.
"""

import os
import re
import sys
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication                            # noqa: E402

APP = QApplication.instance() or QApplication([])

import pagecreator as P                                               # noqa: E402

DRAWN_W, DRAWN_H = 640, 420     #: the map every case below draws
GAL_W, GAL_H = 600, 400         #: the control gallery, drawn to a different ratio


def published(objects, **site_kw):
    """Put objects on page one of a blank site and publish the whole site to a
    scratch folder with the real ``publish_site``. Returns the page's HTML."""
    site = P.tpl_blank('JAN-946')
    for k, v in site_kw.items():
        site[k] = v
    page = site['pages'][0]
    page['objects'] = list(objects)
    folder = tempfile.mkdtemp(prefix='pc-reflow-')
    P.publish_site(site, folder)
    with open(os.path.join(folder, page['file']), encoding='utf-8') as fh:
        return fh.read()


def rules_for(html, cls):
    """The lifted ``#oN{...}`` rules belonging to the one ``obj-<cls>`` on the page.

    ``page_html`` moves every object's inline style into the page's style block
    under an id it hands out in emission order, so the object's desktop rule and
    its reflow override are two separate blocks sharing one selector. Both are
    wanted: which band a declaration landed in is the whole question.
    """
    m = re.search(r'<(?:div|a|nav|form) id="(o\d+)" class="obj obj-' + cls, html)
    assert m, f'nothing published as obj-{cls}'
    return ''.join(re.findall(r'#' + m.group(1) + r'\{[^}]*\}', html))


class ReflowedObjectsKeepTheirBox(unittest.TestCase):

    def test_every_map_keeps_its_drawn_proportions_when_the_page_reflows(self):
        """A map drawn 640x420 published as 600x150 -- a 4:1 letterbox at a third of
        its drawn height -- on every responsive PAGEcreator site carrying a map.

        150px is the default intrinsic height of an ``<iframe>``. The reflow sends
        the object's height to ``auto``, ``.obj-map iframe{height:100%}`` then has
        nothing to resolve against, and the box falls back to that default; the
        author's 420 is thrown away. Measured in QtWebEngine at a 600px window
        (below ``BRK=760``), ``.obj-map -> rect [0, 0, 600, 150]``, which is the only
        way to see it: the CSS reads fine and the editor never reflows.

        Both of the two ways a PAGEcreator map publishes are covered, because they
        emit different HTML and so collapse for different reasons -- with a place set
        it is the Google embed falling back to 150px, with the place still empty it
        is a bare ``<div>`` with no content at all, which reflows to 0px and
        disappears outright. Neither height is one anybody chose, so both take the
        override, exactly as the sibling ``gallery`` arm already does.

        PAGEcreator has no street-view flag and no multi-pin path -- JAN-945's two
        questions about WEBcreator's map do not arise here, which is why the arm is
        unconditional and not the three-way condition WEBcreator's was."""
        for name, kw in (('place set (Google embed)', dict(place='Dover')),
                         ('place empty (bare div)', dict())):
            with self.subTest(name):
                html = published([P.mk('map', 10, 10, DRAWN_W, DRAWN_H, **kw)],
                                 responsive=True)
                rules = rules_for(html, 'map')
                self.assertEqual(1, rules.count(f'aspect-ratio:{DRAWN_W}/{DRAWN_H}'),
                                 f'the reflowed {name} map has nothing holding its '
                                 f'height open: {rules}')

    def test_the_map_override_is_the_reflow_bands_and_not_the_desktop_rule(self):
        """The negative control, in two halves, because "the override is present" is
        true of two changes and only one of them is the fix.

        *It must be in the reflow band and nowhere else.* An ``aspect-ratio`` on the
        desktop rule would satisfy the case above while fighting the explicit
        ``height`` the fixed canvas positions the object with, so the count is taken
        against the ``@media (max-width:760px)`` block specifically -- PAGEcreator
        reflows in one band, unlike WEBcreator which has two and asserts a count of
        two for the same reason.

        *And it must be the map arm that supplies it, not the block existing at all.*
        A gallery is published alongside and its own rule asserted, so a change that
        deleted the whole reflow pass -- which would take the map's override with it
        -- fails here with a different message than a change that dropped only the
        map arm. Without this half the suite cannot tell those two apart, and they
        want different fixes."""
        html = published([P.mk('map', 10, 10, DRAWN_W, DRAWN_H, place='Dover'),
                          P.mk('gallery', 10, 500, GAL_W, GAL_H)], responsive=True)
        band = re.search(r'@media \(max-width:760px\)\{.*', html, re.S).group(0)
        self.assertEqual(1, band.count(f'aspect-ratio:{DRAWN_W}/{DRAWN_H}'))
        self.assertNotIn(f'aspect-ratio:{DRAWN_W}/{DRAWN_H}',
                         html[:html.index('@media (max-width:760px)')],
                         'the override leaked into the desktop rule, where it fights '
                         'the height the fixed canvas positions the object with')
        self.assertIn(f'aspect-ratio:{GAL_W}/{GAL_H}', rules_for(html, 'gallery'),
                      'the whole reflow block has gone, not just the map arm of it')

    def test_a_fixed_canvas_site_gets_no_reflow_overrides_at_all(self):
        """The other negative control: ``responsive`` off publishes no ``@media`` band,
        so none of the above can pass by accident on a site that never reflows."""
        html = published([P.mk('map', 10, 10, DRAWN_W, DRAWN_H, place='Dover')])
        self.assertNotIn('@media (max-width:760px)', html)
        self.assertNotIn('aspect-ratio', html)


if __name__ == '__main__':
    unittest.main()
