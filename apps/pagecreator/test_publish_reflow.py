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


BAND = '@media (max-width:760px){'    #: the one reflow band PAGEcreator emits


def rules_for(html, cls, scope=None):
    """The lifted ``#oN{...}`` rules belonging to the one ``obj-<cls>`` on the page.

    ``page_html`` moves every object's inline style into the page's style block
    under an id it hands out in emission order, so the object's desktop rule and
    its reflow override are two separate blocks sharing one selector. Both are
    returned by default: which band a declaration landed in is the whole
    question, and ``scope='band'`` or ``scope='desktop'`` is how a case asks it
    of one side without the other answering.
    """
    m = re.search(r'<(?:div|a|nav|form) id="(o\d+)" class="obj obj-' + cls, html)
    assert m, f'nothing published as obj-{cls}'
    text = html
    if scope:
        assert scope in ('band', 'desktop'), scope
        i = html.index(BAND)
        text = html[i:] if scope == 'band' else html[:i]
    return ''.join(re.findall(r'#' + m.group(1) + r'\{[^}]*\}', text))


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


class ReflowedChromeKeepsItsShape(unittest.TestCase):
    """JAN-947: the two arms WEBcreator's copy of this pass had and this one did not.

    Both were read off the source as *hypotheses* by the card that raised them and
    both were then measured in QtWebEngine at a 375px window, because reading the
    CSS is exactly how JAN-946's defect was missed for three days.
    """

    def test_a_reflowed_button_or_nav_keeps_the_height_it_was_drawn_at(self):
        """A button drawn 180x46 published 180x18 at a 375px window -- 39% of the
        height it was drawn at -- because ``height:auto`` collapses it onto its own
        line box. ``.obj-button`` is a ``display:flex`` column, so there is nothing
        but the label's line height holding it open once the drawn height has gone.

        The nav case is the same arm and a different story, and both readings are
        here because the pair is what tells you the floor is a floor: a nav drawn at
        the 40px ``DEF`` gives it measured **44px either way** -- the burger's own
        content is already taller than the floor, so it never bites -- while a nav
        drawn 420x72 measured 44px without the arm and 72px with it. A case that
        only covered the default nav would pass with the arm deleted."""
        for t, (w, h) in (('button', (180, 46)), ('nav', (420, 72))):
            with self.subTest(t):
                html = published([P.mk(t, 10, 10, w, h)], responsive=True)
                self.assertIn(f'min-height:{h}px', rules_for(html, t, scope='band'),
                              f'a reflowed {t} has nothing holding its drawn height')
                self.assertNotIn('min-height', rules_for(html, t, scope='desktop'),
                                 'the floor leaked into the desktop rule, where the '
                                 'fixed canvas already sets an explicit height')

    def test_a_reflowed_headline_wraps_instead_of_being_cut_off(self):
        """``.obj-artistic{white-space:nowrap}`` with ``overflow:hidden`` over it, so a
        headline drawn wider than the viewport is one unwrappable line cut off at the
        frame edge -- Jan's §4a complaint about Serif's output, in our own.

        Measured: an artistic drawn 720x74 reading "Joinery made to last" published
        375px wide with 400px of text in it at a 375px window, ``scrollWidth 400``
        against ``clientWidth 375``, the tail thrown away with nothing to say so.
        With the arm it wraps to two lines and the frame grows from 46px to 92px to
        hold them, and ``scrollWidth == clientWidth``.

        The second half is the one that fixes the scope of the claim: an artistic
        drawn **narrower** than the viewport is untouched, because ``max-width`` pins
        the frame at its drawn width and so nothing narrows. Measured at 300x54 both
        before and after: 300x46, no clipping either way. So this is a fix for
        headlines drawn wide, and the case says which it is."""
        html = published([P.mk('artistic', 10, 10, 720, 74,
                               html='<p>Joinery made to last</p>', size=40)],
                         responsive=True)
        band = rules_for(html, 'artistic', scope='band')
        self.assertIn('white-space:normal', band,
                      'the reflowed headline is still one unwrappable line')
        self.assertIn('overflow:visible', band,
                      'the headline wraps but the frame still clips what it wraps to')
        self.assertNotIn('white-space', rules_for(html, 'artistic', scope='desktop'),
                         'the override leaked into the desktop rule, where nowrap is '
                         'what the author drew and saw on the canvas')

    def test_light_text_still_gets_its_contrast_chip_beside_the_new_arms(self):
        """The regression the JAN-947 restructure could have caused, and the reason the
        arms are additive rather than an if/elif chain.

        Until JAN-947 this pass was one ``if/elif`` chain, which was *equivalent* only
        because no arm above the contrast chip matched a ``button`` or an
        ``artistic``. Adding the two arms above to a chain would have silently taken
        the chip away from exactly the objects most likely to need it -- a white
        headline that relied on a now-hidden backing shape for its contrast. So the
        case asserts both declarations on one object, which no chain can satisfy."""
        for t, (w, h) in (('artistic', (720, 74)), ('button', (180, 46))):
            with self.subTest(t):
                html = published([P.mk(t, 10, 10, w, h, color='#ffffff', fill='')],
                                 responsive=True)
                band = rules_for(html, t, scope='band')
                self.assertIn('background:rgba(0,0,0,.55)', band,
                              f'light {t} lost its contrast chip to the new arm')
                expect = 'white-space:normal' if t == 'artistic' else f'min-height:{h}px'
                self.assertIn(expect, band,
                              f'the {t} arm lost out to the contrast chip instead')


if __name__ == '__main__':
    unittest.main()
