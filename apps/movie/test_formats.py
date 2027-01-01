"""Tests for the format promise: every container and codec works out of the box.

    cd ~/.local/share/movie && python3 -m unittest -v test_formats

MoviePlus put H.264, AAC, MP4, MTS, MOV and AVI behind a feature-unlock server
that Serif has since switched off, so people holding a paid licence cannot import
footage from their own phones or camcorders (forum topics t154, t374, t464, t660,
t666, t738, t429, t532 — the single biggest MoviePlus finding in that corpus).
This app has no such gate and never will, and these tests are what stops one
arriving by accident: that the extension lists still carry every format, that the
file dialogs are still built from those lists rather than a hand-typed copy that
can drift, that MP4/AVI/MPG are all exportable, and that movie.py contains no
licence, unlock or activation check at all.

The AVCHD half is here because `.mts`/`.m2ts`/`.ts` were genuinely missing until
JAN-685: ffmpeg always read them, but the Import dialog never offered them, so a
camcorder owner opening a folder of `.MTS` files saw an empty dialog.

unittest and not pytest, and the ffmpeg-backed tests skip rather than fail where
ffmpeg is absent, so the file runs anywhere the app does.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import tokenize
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication                            # noqa: E402

APP = QApplication.instance() or QApplication([])

import movie as M                                                     # noqa: E402

#: The eight formats §5 of the forum register says were gated, as extensions.
#: H.264 and AAC are codecs rather than containers and are covered by .mp4/.aac.
GATED = ('.mp4', '.mts', '.mov', '.avi', '.mpg', '.wmv')


def _patterns(qt_filter):
    """The glob patterns out of a Qt filter: 'Media (*.mp4 *.mov);;All files (*)'
    -> ['*.mp4', '*.mov']."""
    return qt_filter.split('(', 1)[1].split(')', 1)[0].split()


def _code_lines(path):
    """The file's lines with `#` comments blanked out, so the tests below can look
    for a gate in the code without tripping over the comments that explain why
    there is none. Line numbers are preserved."""
    with open(path, encoding='utf-8') as fh:
        lines = fh.read().splitlines()
    with open(path, 'rb') as fh:
        for tok in tokenize.tokenize(fh.readline):
            if tok.type == tokenize.COMMENT:
                row, col = tok.start
                lines[row - 1] = lines[row - 1][:col]
    return lines


class ExtensionSets(unittest.TestCase):
    def test_every_gated_video_format_is_importable(self):
        for ext in GATED:
            self.assertIn(ext, M.VIDEO_EXT, f'{ext} dropped out of VIDEO_EXT')

    def test_avchd_extensions_are_all_three(self):
        """A camcorder writes .MTS; the same stream is .m2ts on disc and .ts raw."""
        for ext in ('.mts', '.m2ts', '.ts'):
            self.assertIn(ext, M.VIDEO_EXT)

    def test_aac_is_importable_on_its_own(self):
        self.assertIn('.aac', M.AUDIO_EXT)

    def test_kind_for_path_is_case_insensitive(self):
        """Camcorders write the extension upper-case: DCIM/.../00001.MTS."""
        self.assertEqual(M.kind_for_path('/x/00001.MTS'), 'video')
        self.assertEqual(M.kind_for_path('/x/00001.M2TS'), 'video')

    def test_import_dialog_offers_every_extension_it_accepts(self):
        """The dialog filters are derived from the extension tuples, so this cannot
        drift the way the hand-typed strings had (.flv, .3gp, .tif and .wma all
        opened by path and were invisible in the dialog before JAN-685)."""
        self.assertEqual(_patterns(M.MEDIA_FILTER),
                         ['*' + e for e in M.VIDEO_EXTS + M.IMAGE_EXTS + M.AUDIO_EXTS])

    def test_convert_dialog_offers_every_video_extension(self):
        self.assertEqual(_patterns(M.VIDEO_FILTER), ['*' + e for e in M.VIDEO_EXTS])

    def test_filters_keep_an_all_files_escape_hatch(self):
        for f in (M.MEDIA_FILTER, M.VIDEO_FILTER):
            self.assertTrue(f.endswith('All files (*)'), f)


class ExportFormats(unittest.TestCase):
    """t429 lists MP4, MPG and AVI as exactly the exports MoviePlus could not do
    without the unlock. All three are presets here."""

    def test_mp4_avi_and_mpg_are_all_offered(self):
        keys = [k for k, _l, _h, _sq in M.EXPORT_PRESETS]
        for k in ('mp4', 'avi', 'mpg'):
            self.assertIn(k, keys)

    def test_each_preset_names_a_container_and_both_codecs(self):
        for key, label, _h, _sq in M.EXPORT_PRESETS:
            ext, args = M.export_args(key, 20)
            self.assertTrue(ext.startswith('.'), f'{key} -> {ext}')
            self.assertIn('-c:v', args, f'{key} ({label}) has no video codec')
            self.assertIn('-c:a', args, f'{key} ({label}) has no audio codec')
            # RenderWorker splits the list at the first -c:a, so video comes first
            self.assertLess(args.index('-c:v'), args.index('-c:a'), key)

    def test_mpeg_presets_get_a_qscale_not_a_crf(self):
        """mpeg2video/mpeg4 do not take -crf; passing one makes ffmpeg ignore the
        quality choice silently."""
        for key in ('avi', 'mpg'):
            _ext, args = M.export_args(key, 20)
            self.assertIn('-qscale:v', args)
            self.assertNotIn('-crf', args)
        self.assertEqual([M._qscale(c) for c in (18, 20, 24)], [2, 3, 5])


class NoGate(unittest.TestCase):
    """The promise itself: no key, no unlock, no activation, no phone-home."""

    SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'movie.py')

    def test_source_has_no_licence_or_unlock_check(self):
        """Comments are excluded — this file and movie.py both have to be able to
        say the words in order to explain why there is nothing to find."""
        banned = re.compile(r'\b(unlock|licen[cs]e|activation|product.key|serial.number|trial)\b',
                            re.IGNORECASE)
        hits = sorted({f'{n}: {m.group(0).lower()}'
                       for n, ln in enumerate(_code_lines(self.SOURCE), 1)
                       for m in banned.finditer(ln)})
        self.assertEqual(hits, [], f'movie.py has a gate at {hits}')

    def test_nothing_phones_home(self):
        """No web library, and every socket is a Unix socket on this machine: the
        glass kit (JAN-1138) asks Hyprland over its session socket whether it
        frosts the window, which never leaves the computer."""
        lines = list(enumerate(_code_lines(self.SOURCE), 1))
        net = [f'{n}: {ln.strip()}' for n, ln in lines
               if re.search(r'\b(urllib|requests|QNetwork|http\.client|AF_INET6?|'
                            r'create_connection|getaddrinfo|gethostbyname)\b', ln)
               or (re.search(r'\.socket\(', ln) and 'AF_UNIX' not in ln)]
        self.assertEqual(net, [], f'movie.py reaches the network at {net}')


@unittest.skipUnless(M.FFMPEG and M.FFPROBE, 'needs ffmpeg and ffprobe')
class AvchdRoundTrip(unittest.TestCase):
    """An AVCHD file the way a camcorder writes one — H.264 in MPEG-TS with AC-3,
    1440x1080 anamorphic, a 15-frame GOP — read by the app's own helpers."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='movie-avchd-')
        cls.src = os.path.join(cls.tmp, '00001.MTS')
        r = subprocess.run(
            [M.FFMPEG, '-y', '-hide_banner', '-loglevel', 'error',
             '-f', 'lavfi', '-i', 'testsrc2=size=1440x1080:rate=25:duration=6',
             '-f', 'lavfi', '-i', 'sine=frequency=330:duration=6',
             '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p',
             '-g', '15', '-keyint_min', '15', '-sc_threshold', '0',
             '-aspect', '16:9', '-c:a', 'ac3', '-ar', '48000',
             '-shortest', '-f', 'mpegts', cls.src],
            capture_output=True, text=True)
        if r.returncode != 0:
            raise unittest.SkipTest('ffmpeg could not build an AVCHD sample: ' + r.stderr[-300:])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_app_treats_it_as_video(self):
        self.assertEqual(M.kind_for_path(self.src), 'video')

    def test_ffprobe_reads_its_duration_and_size(self):
        info = M.ffprobe_info(self.src)
        self.assertTrue(info['has_video'])
        self.assertTrue(info['has_audio'])
        self.assertAlmostEqual(info['duration'], 6.0, delta=0.3)
        self.assertEqual((info['width'], info['height']), (1440, 1080))

    def test_a_thumbnail_comes_out(self):
        dst = os.path.join(self.tmp, 'thumb.png')
        self.assertTrue(M.make_thumbnail(self.src, 'video', dst))
        self.assertGreater(os.path.getsize(dst), 0)

    def test_a_frame_comes_out_at_the_very_end_of_the_clip(self):
        """The one that needs grab_frame's second seek. MPEG-TS carries no index,
        so ffmpeg's cheap pre-input -ss seeks by byte estimate and lands past the
        final keyframe in the last half-second of a clip, decoding nothing — which
        showed up as a black preview while scrubbing the tail of camcorder footage.
        Measured on this very sample: no frame from 5.5s on the fast seek."""
        dur = M.ffprobe_info(self.src)['duration']
        for ts in (0.0, dur / 2, dur - 0.5, dur - 0.1):
            dst = os.path.join(self.tmp, f'f{ts:.2f}.png')
            self.assertTrue(M.grab_frame(self.src, ts, dst, 'scale=320:-1'),
                            f'no frame at {ts:.2f}s of {dur:.2f}s')
            self.assertGreater(os.path.getsize(dst), 0)


if __name__ == '__main__':
    unittest.main()
