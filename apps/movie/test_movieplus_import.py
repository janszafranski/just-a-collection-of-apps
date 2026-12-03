"""Tests for File ▸ Open MoviePlus project…

    cd ~/.local/share/movie && python3 -m unittest -v test_movieplus_import

Every test here is about Jan's own projects rather than a fixture, the same
way WEBcreator's test_webplus_import.py is: the point of this feature is that
*his* thirty Serif MoviePlus projects open — 1,829 cuts and 246 titles he made
between 2014 and 2017 — and a synthetic .mvp would not have caught the two
things these tests do catch. Those are that MoviePlus writes a cross-fade as
an overlap, and that half his footage is gone and the projects have to open
anyway.

That second one is the whole character of this import. 293 distinct clips are
named across the thirty timelines and not one of them is *in* a .mvp; they are
Windows paths into a 2016 profile, and 128 of them survive nowhere. So "opens
with its media" is not the thing to test. "Opens, in the right shape, with the
missing clips visible as named gaps" is, and that is what most of these are.

A project that is not on this machine is skipped rather than failed, so the
file still runs where the archive is not beside it. unittest and not pytest,
because that is what Serif-for-Linux's own suite uses and it needs nothing
installed.
"""

import os
import sys
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication                            # noqa: E402

APP = QApplication.instance() or QApplication([])

import movie as M                                                     # noqa: E402

ARCHIVE = os.path.expanduser(
    '~/Documents/Development/serif-archive/documents/movieplus')
#: His end titles: four tracks, two pictures over a cut of his own film, 27s.
#: Small enough to assert in full.
CREDITS = os.path.join(ARCHIVE, 'rape1/credits.mvp')
#: Nine tracks, nine titles, a time-stretched clip and 24 gaps.
AMISTICS = os.path.join(ARCHIVE, 'amistics/amistics.mvp')
#: The one named for the narration that is gone: 117 of its 118 cuts are gaps.
DARWIN = os.path.join(ARCHIVE, 'darwin/darwinwithnarration.mvp')

ROOT = M.mvp_reader_root()
_CACHE = {}


def opened(path):
    """One project, imported once however many tests ask for it."""
    if ROOT is None:
        raise unittest.SkipTest('no Serif-for-Linux reader on this machine')
    if not os.path.exists(path):
        raise unittest.SkipTest(f'{os.path.basename(path)} is not on this machine')
    if path not in _CACHE:
        _CACHE[path] = M.import_movieplus(path, ROOT)
    return _CACHE[path]


class TheReader(unittest.TestCase):
    def test_the_reader_is_found_without_a_checkout(self):
        """assets/serif-reader travels with the app, so a fresh install reads.

        Checked by asking for the bundled copy by name rather than by trusting
        whatever the search found: on Jan's own machine the checkout wins, and
        a test that only exercises his checkout would pass on the one machine
        where this cannot fail.
        """
        bundled = [p for p in M.MVP_READER_BUNDLED if os.path.isdir(p)]
        self.assertTrue(bundled, f'none of {M.MVP_READER_BUNDLED} is installed')
        for root in bundled:
            with self.subTest(root):
                self.assertEqual(M.mvp_reader_root(root, only_hint=True),
                                 os.path.realpath(root))

    def test_a_folder_that_is_not_the_reader_is_refused(self):
        self.assertIsNone(M.mvp_reader_root(os.path.dirname(__file__), only_hint=True))


class OpeningAProject(unittest.TestCase):
    def test_credits_opens_as_the_four_track_edit_it_is(self):
        """One whole project, asserted in full.

        Track ids run bottom-up so that V1 is the base video track the rest
        composite over — the convention the rest of this app is written to,
        and the opposite of the order MoviePlus lists them in.
        """
        proj, report = opened(CREDITS)
        self.assertEqual([(t['id'], t['kind'], t['name']) for t in proj['tracks']],
                         [('V3', 'video', 'text2'), ('V2', 'video', 'text3'),
                          ('V1', 'video', 'Video Track'), ('A1', 'audio', 'Audio Track')])
        self.assertEqual(round(M.project_duration(proj), 2), 27.0)
        self.assertEqual((proj['width'], proj['height'], proj['fps']), (1048, 576, 25))
        self.assertEqual(report['clips'], 4)

    def test_a_pal_project_is_opened_at_the_shape_it_was_shown_at(self):
        """720x576 at a 1.4568 pixel aspect is a 16:9 film, not a 5:4 one.

        Taking the stored frame would squeeze every PAL project he made into
        the wrong shape, and it would look deliberate.
        """
        proj, _ = opened(CREDITS)
        self.assertEqual(proj['width'], 1048)          # 720 x 1.4568, made even
        self.assertAlmostEqual(proj['width'] / proj['height'], 16 / 9, places=1)

    def test_every_cut_and_every_title_arrives(self):
        proj, report = opened(AMISTICS)
        self.assertEqual(sum(len(t['clips']) for t in proj['tracks']), report['clips'])
        self.assertEqual(report['titles'], 9)
        titles = sorted((c for t in proj['tracks'] for c in t['clips']
                         if c['kind'] == 'text'), key=lambda c: c['start'])
        self.assertEqual(titles[0]['text']['content'],
                         'Does MGTOW mean\nwalking away\nfrom everything?')
        # 72pt at 96dpi is 96px, and this one he left at full size.
        self.assertEqual(titles[0]['text']['size'], 96)
        self.assertEqual(titles[0]['text']['font'], 'Verdana Pro')

    def test_a_cross_fade_comes_across_as_a_transition_not_as_an_overlap(self):
        """MoviePlus writes a cross-fade as two clips overlapping by its length.

        This app's base track stitches a transition the same way, so the
        overlap becomes the transition and the running time is preserved. Left
        as a bare overlap the clips would butt up and the film would get
        longer by every fade in it.

        A transition longer than the clip it is on would be neither, so the
        24 overlaps across his projects that are really stacked clips — a
        16-minute music bed under a 13-second effect — stay stacked.
        """
        proj, _ = opened(AMISTICS)
        faded = [c for t in proj['tracks'] for c in t['clips']
                 if (c.get('transition') or {}).get('type', 'none') != 'none']
        self.assertTrue(faded)
        for clip in faded:
            with self.subTest(clip['name']):
                self.assertGreater(clip['transition']['dur'], 0)
                self.assertLessEqual(clip['transition']['dur'], clip['dur'])


class TheMissingMedia(unittest.TestCase):
    """The part that matters most, because it is most of the archive."""

    def test_a_clip_that_cannot_be_found_is_a_named_gap_and_not_a_refusal(self):
        proj, report = opened(DARWIN)
        self.assertTrue(report['missing'])
        gaps = M.mvp_gaps(proj)
        self.assertEqual(len(gaps), len(report['missing']))
        for _track, clip in gaps:
            with self.subTest(clip['name']):
                self.assertTrue(clip['name'], 'a gap with no name is a silent omission')
                self.assertTrue(clip['missing']['path'])
                self.assertGreater(clip['dur'], 0)

    def test_a_gap_keeps_the_place_and_the_length_of_what_is_missing(self):
        """Seeing the shape of an edit whose footage is gone is the point.

        So the gap is not a marker — it is the clip, at its start, for its
        duration, and the project is as long as it was.
        """
        proj, report = opened(DARWIN)
        self.assertAlmostEqual(M.project_duration(proj), report['duration'], places=1)
        self.assertGreater(report['duration'], 20 * 60)

    def test_a_project_made_only_of_gaps_still_has_its_tracks_and_its_length(self):
        proj, report = opened(CREDITS)
        self.assertEqual(len(report['missing']), 4)    # nothing is mounted in CI
        self.assertEqual(len(proj['tracks']), 4)
        self.assertEqual(round(M.project_duration(proj), 2), 27.0)

    def test_a_gap_renders_rather_than_breaking_the_export(self):
        """A gap is a plain colour clip, so export needs no special case.

        Asserted on the shape of the clip rather than by running ffmpeg: what
        would break an export is a clip whose `src` is a Windows path, and
        this is the check that there is no such thing on the timeline.
        """
        proj, _ = opened(DARWIN)
        for track in proj['tracks']:
            for clip in track['clips']:
                with self.subTest(clip['name']):
                    self.assertNotIn('\\', clip['src'] or '')
                    if clip.get('missing'):
                        self.assertEqual(clip['kind'], 'color')
                        self.assertEqual(clip['src'], '')


class FindingTheMedia(unittest.TestCase):
    """The path matching, which is the only part that can be tested offline."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix='mvpmedia_')
        self.addCleanup(__import__('shutil').rmtree, self.tmp, True)

    def plant(self, relative):
        path = os.path.join(self.tmp, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as fh:
            fh.write(b'\0')
        return path

    def test_the_whole_profile_path_is_matched_where_a_backup_keeps_it(self):
        want = self.plant('Users/Jan/OneDrive/Pictures/patreonsupport.png')
        self.assertEqual(
            M.mvp_find_media(r'C:\Users\Jan\OneDrive\Pictures\patreonsupport.png',
                             [self.tmp]), want)

    def test_the_seagate_spells_his_onedrive_documents_differently(self):
        want = self.plant('My Online Documents/Documents/rape1MGTOW.mp4')
        self.assertEqual(
            M.mvp_find_media(r'C:\Users\Jan\OneDrive\Documents\rape1MGTOW.mp4',
                             [self.tmp]), want)

    def test_the_longest_match_wins_over_the_same_name_somewhere_else(self):
        """`credits.mvp` alone exists in four of his project folders.

        Matching on the filename first is how one project quietly acquires
        another project's clip, so the tails are tried longest-first.
        """
        self.plant('somebody else/patreonsupport.png')
        want = self.plant('Users/Jan/OneDrive/Pictures/patreonsupport.png')
        self.assertEqual(
            M.mvp_find_media(r'C:\Users\Jan\OneDrive\Pictures\patreonsupport.png',
                             [self.tmp]), want)

    def test_a_windows_path_is_matched_whatever_its_case(self):
        want = self.plant('users/jan/onedrive/pictures/Patreonsupport.PNG')
        self.assertEqual(
            M.mvp_find_media(r'C:\Users\Jan\OneDrive\Pictures\patreonsupport.png',
                             [self.tmp]), want)

    def test_relinking_looks_as_deep_as_it_has_to(self):
        """His clips are six folders down inside a Seagate Dashboard backup.

        No guess at a search root reaches that, which is why relinking walks
        rather than matching paths — and why it is a thing Jan asks for rather
        than something that happens on every open.
        """
        proj, _ = opened(DARWIN)
        proj = __import__('copy').deepcopy(proj)
        gaps = M.mvp_gaps(proj)
        name = gaps[0][1]['missing']['name']
        self.plant(f'Backup/4c9e/20200606_Jan/C/Users/Jan/Documents/{name}')
        relinked, remaining = M.mvp_relink(proj, self.tmp)
        self.assertGreaterEqual(relinked, 1)
        self.assertEqual(relinked + remaining, len(gaps))
        for _t, clip in [(t, c) for t in proj['tracks'] for c in t['clips']
                         if c['name'] == name]:
            self.assertFalse(clip.get('missing'))
            self.assertTrue(os.path.isfile(clip['src']))


class EveryProjectHeHas(unittest.TestCase):
    """The measurement JAN-194 asked for, kept as a test so it stays true."""

    def test_all_thirty_open(self):
        import glob
        if ROOT is None or not os.path.isdir(ARCHIVE):
            raise unittest.SkipTest('the MoviePlus archive is not on this machine')
        templates = ('serif-quickmovies-widescreen', 'serif-quickmovies-non-widescreen')
        projects = [p for p in sorted(glob.glob(ARCHIVE + '/*/*.mvp'))
                    if os.path.basename(os.path.dirname(p)) not in templates]
        self.assertEqual(len(projects), 30)
        clips = titles = 0
        for path in projects:
            with self.subTest(os.path.basename(path)):
                proj, report = M.import_movieplus(path, ROOT)
                self.assertEqual(report['notes'], [])
                self.assertTrue(proj['tracks'])
                clips += report['clips']; titles += report['titles']
        # The counts JAN-106 measured on the same thirty files, arrived at
        # here by a different route: through the timeline rather than by
        # counting source objects.
        self.assertEqual((clips, titles), (1829, 246))


if __name__ == '__main__':
    unittest.main()
