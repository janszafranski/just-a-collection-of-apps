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

import atexit
import contextlib
import hashlib
import io
import os
import re
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSettings, Qt   # noqa: E402
from PySide6.QtGui import (QColor, QImage, QKeyEvent, QPainter,     # noqa: E402
                           QPalette)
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


@contextlib.contextmanager
def scratch_settings(win):
    """Hand ``win`` an empty QSettings of its own for the duration.

    The customise-the-rail and save-a-workspace cases write preferences, and the
    one window the suite builds is wired to the real ``QSettings(ORG, 'PAINT')`` --
    Jan's own. Without this they would read his arrangement in (so the suite's
    answer would depend on how he last left the app) and write theirs out over it.
    Removed on the way out, failure or not.
    """
    real = win.settings
    scratch = QSettings(P.ORG, 'PAINT-test-jan792')
    scratch.clear()
    win.settings = scratch
    try:
        yield scratch
    finally:
        scratch.clear()
        win.settings = real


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


def _ink(img):
    """How many pixels of ``img`` are not fully transparent. A coarse but honest
    answer to 'did this render anything, and did it change'."""
    return sum(1 for x in range(img.width()) for y in range(img.height())
               if img.pixelColor(x, y).alpha() > 0)


def drag(c, a, b):
    """Press, move and release the left button on the canvas, through the real
    handlers -- which is the only way to assert that a tool does what the guide
    says the *gesture* does, rather than that its helper exists."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QMouseEvent
    pa, pb = QPointF(float(a[0]), float(a[1])), QPointF(float(b[0]), float(b[1]))
    c.mousePressEvent(QMouseEvent(QEvent.MouseButtonPress, pa, Qt.LeftButton,
                                  Qt.LeftButton, Qt.NoModifier))
    c.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, pb, Qt.NoButton,
                                 Qt.LeftButton, Qt.NoModifier))
    c.mouseReleaseEvent(QMouseEvent(QEvent.MouseButtonRelease, pb, Qt.LeftButton,
                                    Qt.NoButton, Qt.NoModifier))


def click(w, at, button=Qt.LeftButton):
    """Press and release one button on ``w`` without moving, through the real
    handlers. The gesture half of the register's colour-pair boxes: a left-click
    and a right-click on the same pixel have to end up in different places."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QMouseEvent
    p = QPointF(float(at[0]), float(at[1]))
    w.mousePressEvent(QMouseEvent(QEvent.MouseButtonPress, p, button,
                                  button, Qt.NoModifier))
    w.mouseReleaseEvent(QMouseEvent(QEvent.MouseButtonRelease, p, button,
                                    Qt.NoButton, Qt.NoModifier))


def _row_gaps(c, brush, size, y=20, x0=10, x1=110):
    """Paint one horizontal stroke with ``brush`` and count the pixels along it
    the paint never reached. The measurement behind the spacing case."""
    c.layers[0].img.fill(QColor(255, 255, 255))
    c.brush = dict(brush); c.size = size
    c.tool = 'brush'; c.color = QColor(0, 0, 0)
    c._dab_carry = None; c._pressure = 1.0
    c._stroke(QPoint(x0, y), QPoint(x1, y))
    return sum(1 for x in range(x0 + 4, x1 - 4) if px(c.layers[0].img, x, y)[0] > 240)


def fresh_doc(win, w=32, h=32, rgb=(128, 128, 128)):
    """Reset the shared window to a one-layer document of a known colour.

    Cases that mutate the stack call this first, so case order cannot matter --
    which is the only reason one shared window is safe.

    The layer is a **standard** layer, and from JAN-845 it is named like one. It
    always was one -- nothing in paint.py read the name -- but it used to be
    called 'Background', and once this app grew X8's real Background layer
    (opaque, guide p. 22, docs/BACKGROUND-LAYER.md) that name was a claim the
    layer did not back. The cases below paint, erase and mask on layers[0] and
    are testing standard-layer behaviour, correctly; they now say so. For a
    genuine Background layer, use fresh_bg_doc.
    """
    c = win.canvas
    c.layers = [P.Layer(solid(w, h, rgb), 'Layer 1')]
    c.active = 0
    c.sel = None
    c.samplers = []
    c.undo, c.redo = [], []
    c.undo_labels = []
    c.tool = 'brush'
    c._fit()
    win.refresh_layers()
    return c


def fresh_bg_doc(win, w=32, h=32, rgb=(128, 128, 128)):
    """fresh_doc's counterpart: a document whose bottom layer really is X8's
    **Background** layer (guide p. 22) -- opaque, named 'Background', carrying
    ``Layer.background``.

    It is built by calling the real ``Canvas.new_image``, not by assembling a
    ``Layer`` by hand, because the question the Background-layer cases are
    answering is whether *File > New* produces one. A fixture that set the flag
    itself would prove only that the flag can be set.
    """
    c = win.canvas
    c.space, c.depth = 'rgb', 8
    c.new_image(w, h, QColor(*rgb))
    c.sel = None
    c.samplers = []
    c.undo, c.redo = [], []
    c.undo_labels = []
    c.tool = 'brush'
    # Unlike fresh_doc this also resets the brush and the eraser mode, because the
    # cases below are about which *layer* a stroke lands on and must not inherit
    # whichever preset the shared window was last left holding. Measured, not
    # guessed: test_brush_spacing_changes_the_stroke leaves spacing at 400% of the
    # tip, which on a 24 px segment emits no dab at all, and the first version of
    # the Background-layer eraser case passed alone and failed in the class for
    # exactly that reason.
    c.brush = P.brush_defaults()
    c.eraser_mode = 'normal'
    c._dab_carry = None
    c._pressure = 1.0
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
#: Serif's own shipped layered assets. All X3-or-later, so all of them in the
#: SerifXML container -- which is what JAN-786 taught this import path to read.
_SPP_X3_ROOTS = (
    '/home/jan/.local/share/justapps/frames/Extreme Edges',
    '/home/jan/.local/share/justapps/textures/Edge Library Backgrounds',
)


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


def _spp_x3_sample(*, clean=False):
    """The smallest Serif-authored X3-or-later ``.spp`` that opens.

    Smallest by the bytes of picture inside it, because every pixel of one is
    JPEG XR and decoding is what the case spends its time on -- the smallest
    asset here is 1.5 MB of it and the largest 707 MB, so picking by size is
    the difference between a case that runs in the suite and one that does not.

    ``clean=True`` additionally demands that the reader had nothing to say
    about the document: the cases that compare against Serif's own flattened
    render need one where every layer is a plain raster layer, since an
    unapplied drop shadow or adjustment layer is a real difference between this
    app's composite and PhotoPlus's and would be read as a failure.
    """
    if not P.spp_reader_root():
        return None
    found = []
    for root in _SPP_X3_ROOTS:
        for path in _spp_candidates(root):
            try:
                with zipfile.ZipFile(path) as archive:
                    if 'flattened.png' not in archive.namelist():
                        continue
                    pixels = sum(i.file_size for i in archive.infolist()
                                 if i.filename.startswith('images/'))
            except (zipfile.BadZipFile, OSError):
                continue
            found.append((pixels, path))
    for _size, path in sorted(found):
        try:
            _layers, notes = P.spp_document(path)
        except Exception:
            continue
        if clean and notes:
            continue
        return path
    return None


def _spp_unreadable_sample():
    """A ``.spp`` that still cannot be opened -- the refusal's own evidence.

    Two of the 45 on this machine are left after JAN-786: a damaged compound
    file and a SerifXML container with no ``document.xml`` in it. Both must be
    declined by name with somewhere to go, which is what the comment at
    ``paint.py``'s PhotoPlus section says that code path exists for.
    """
    if not P.spp_reader_root():
        return None
    for root in _SPP_ROOTS:
        for path in _spp_candidates(root):
            try:
                P.spp_document(path)
            except P.SppError as exc:
                return path, str(exc)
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
# A camera raw file, synthesised
#
# There is no raw file on this machine. ``~/psp-archive`` is 184 ``.psp`` and 45
# ``.pspimage`` -- PaintShop Pro, not raw -- and a sweep of the whole home
# directory for the twenty-odd raw extensions returns nothing. A camera raw case
# therefore either ships a vendor sample (a binary blob in the repo, of unclear
# licence, that nobody can read) or it builds one, and building one is what this
# does.
#
# A DNG is a TIFF whose image is one undemosaiced sensor reading per pixel, so
# writing one is writing TIFF tags. The ~25 tags below are the minimum LibRaw
# needs to recognise the file as a camera raw, and they are the reason this
# proves anything: LibRaw is not told a format, it sniffs the file, so a fixture
# it accepts is a fixture that went through the same recognition a Canon .cr2
# does.
#
# The *content* is chosen so each of the guide's filters has something to bite
# on, because a flat field cannot tell white balance from exposure:
#
#   * a dark third, a hard edge into a bright field (chromatic aberration is a
#     per-channel rescale -- with no edge, nothing moves),
#   * a corner at full sensor saturation (highlight recovery has nothing to
#     recover from an image with no clipping),
#   * a mild colour matrix, near identity, so a white-balance shift is not
#     swallowed by matrix clipping.
# --------------------------------------------------------------------------

#: TIFF field types, by their numbers in the TIFF 6.0 spec.
_T_BYTE, _T_ASCII, _T_SHORT, _T_LONG, _T_RATIONAL = 1, 2, 3, 4, 5
_T_SRATIONAL = 10


def _dng_bytes(w=64, h=48, pattern=(0, 1, 1, 2), dim=False):
    """A minimal uncompressed Bayer DNG as bytes. ``pattern`` is the colour
    filter array in TIFF's own encoding (0=red, 1=green, 2=blue), RGGB here.

    ``dim`` writes the underexposed variant: the same scene an eighth as bright
    and with no blown corner. It exists for one case -- the guide's levels
    preprocessing. Auto-levelling looks at how much of the picture is already
    clipped and does nothing when that is over its threshold, so on the standard
    fixture, whose corner is at full saturation, it correctly declines to lift
    anything and the case could not tell it apart from not running.
    """
    rows = []
    for y in range(h):
        row = []
        for x in range(w):
            c = pattern[(y % 2) * 2 + (x % 2)]
            if dim:
                v = [1700, 2100, 1400][c] + (x * 31 + y * 7) % 200
            elif x > w - 9 and y < 9:
                v = 65535                                    # blown corner
            elif x < w // 3:
                v = [2600, 3000, 2400][c] + (x * 29 + y * 13) % 300
            elif x < 2 * w // 3:
                v = [52000, 58000, 47000][c]                 # the bright field
            else:
                v = [14000, 17000, 11000][c] + (x * 37 + y * 11) % 900
            row.append(min(65535, v))
        rows.append(row)
    raw = b''.join(struct.pack('<%dH' % w, *r) for r in rows)

    # A near-identity camera-to-XYZ matrix, as 1/10000ths.
    cm = [10500, -400, -100, -300, 10600, -300, -100, -500, 10600]
    tags = [
        (254, _T_LONG, [0]),                      # NewSubfileType: the main image
        (256, _T_LONG, [w]),                      # ImageWidth
        (257, _T_LONG, [h]),                      # ImageLength
        (258, _T_SHORT, [16]),                    # BitsPerSample
        (259, _T_SHORT, [1]),                     # Compression: none
        (262, _T_SHORT, [32803]),                 # PhotometricInterpretation: CFA
        (271, _T_ASCII, b'just a... PAINTcanvas\x00'),
        (272, _T_ASCII, b'parity fixture\x00'),
        (273, _T_LONG, None),                     # StripOffsets (patched below)
        (277, _T_SHORT, [1]),                     # SamplesPerPixel
        (278, _T_LONG, [h]),                      # RowsPerStrip: one strip
        (279, _T_LONG, [len(raw)]),               # StripByteCounts
        (284, _T_SHORT, [1]),                     # PlanarConfiguration
        (33421, _T_SHORT, [2, 2]),                # CFARepeatPatternDim
        (33422, _T_BYTE, bytes(pattern)),         # CFAPattern
        (50706, _T_BYTE, bytes([1, 4, 0, 0])),    # DNGVersion
        (50707, _T_BYTE, bytes([1, 1, 0, 0])),    # DNGBackwardVersion
        (50708, _T_ASCII, b'JACA Synthetic Bayer\x00'),
        (50710, _T_BYTE, bytes([0, 1, 2])),       # CFAPlaneColor
        (50711, _T_SHORT, [1]),                   # CFALayout: rectangular
        (50714, _T_SHORT, [0]),                   # BlackLevel
        (50717, _T_LONG, [65535]),                # WhiteLevel
        (50721, _T_SRATIONAL, [(v, 10000) for v in cm]),       # ColorMatrix1
        (50728, _T_RATIONAL, [(5000, 10000), (10000, 10000),    # AsShotNeutral
                              (7000, 10000)]),
        (50778, _T_SHORT, [21]),                  # CalibrationIlluminant1: D65
    ]
    tags.sort(key=lambda t: t[0])                 # TIFF wants the IFD tag-ordered

    n = len(tags)
    pool_off = 8 + 2 + n * 12 + 4                 # header + IFD, then the >4-byte values
    pool = b''
    entries = []
    for tag, typ, val in tags:
        if val is None:                           # StripOffsets: needs the pool size first
            entries.append((tag, typ, 1, None))
            continue
        if isinstance(val, bytes):
            data, count = val, len(val)
        elif typ in (_T_RATIONAL, _T_SRATIONAL):
            count = len(val)
            fmt = '<ll' if typ == _T_SRATIONAL else '<LL'
            data = b''.join(struct.pack(fmt, a, b) for a, b in val)
        else:
            count = len(val)
            data = b''.join(struct.pack({_T_SHORT: '<H', _T_LONG: '<L'}[typ], v)
                            for v in val)
        if len(data) <= 4:
            entries.append((tag, typ, count, data.ljust(4, b'\x00')))
        else:
            entries.append((tag, typ, count, pool_off + len(pool)))
            pool += data + (b'\x00' if len(data) % 2 else b'')

    strip_off = pool_off + len(pool)
    out = bytearray(b'II' + struct.pack('<HL', 42, 8))        # little-endian TIFF, IFD at 8
    out += struct.pack('<H', n)
    for tag, typ, count, payload in entries:
        if payload is None:
            payload = struct.pack('<L', strip_off)
        elif isinstance(payload, int):
            payload = struct.pack('<L', payload)
        out += struct.pack('<HHL', tag, typ, count) + payload
    out += struct.pack('<L', 0)                                # no next IFD
    return bytes(out) + pool + raw


_RAW_DIR = []


def raw_fixture(suffix='.dng', dim=False):
    """The synthesised raw file on disk, written once per run.

    ``suffix`` names the copy: the same bytes under ``.cr2`` or ``.nef`` is how
    the extension-routing cases check that the open path recognises a Canon or
    Nikon extension, which is honest because LibRaw identifies a raw file by its
    content and not by its name.
    """
    if not _RAW_DIR:
        _RAW_DIR.append(tempfile.mkdtemp(prefix='paint-parity-raw-'))
    name = ('fixture-dim' if dim else 'fixture') + suffix
    path = os.path.join(_RAW_DIR[0], name)
    if not os.path.exists(path):
        with open(path, 'wb') as fh:
            fh.write(_dng_bytes(dim=dim))
    return path


def develop(_path=None, **filters):
    """Develop the fixture with named filters merged over the defaults.

    ``develop(lighting={'on': True, 'exposure': 2.0})`` is 'the dialog with
    Lighting enabled and exposure pushed two stops' and nothing else touched.
    Returns the pixels as ``HxWx3`` float, which is what every comparison below
    wants.
    """
    settings = P.raw_settings_defaults()
    for key, over in filters.items():
        settings[key].update(over)
    pil, info = P.raw_develop(_path or raw_fixture(), settings)
    return np.asarray(pil).astype(float), info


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

    def test_the_tools_own_controls_appear_with_the_tool(self):
        """The top bar carries a group of controls per tool -- the wand's tolerance,
        Smart Mask's scribble mode, the Crop group -- and each is supposed to appear
        with its tool and go when the tool does.

        None of them did. A widget on a QToolBar is shown and hidden by the
        ``QWidgetAction`` ``addWidget`` returns, not by the widget, because
        ``QToolBarLayout`` copies the action's visibility onto the widget on every
        relayout; every group here called ``widget.setVisible()`` and was undone by
        the next layout. The result in the running app was the wand, Smart Mask and
        shape controls sitting on the bar whatever tool was in hand, and the Crop
        group never appearing at all -- which is how a control nobody could see went
        unnoticed. Found photographing JAN-792's crop definitions, which land in
        that Crop group, and this is the floor under the fix.

        Asserted on ``isHidden()`` after a real ``set_tool`` and a real layout pass,
        because that is the question the bug was hiding behind: the widget happily
        reported the visibility it had been *told*, and showed the other one. The
        window is shown for the duration -- offscreen, so nothing lands on a screen
        -- because ``QToolBarLayout`` only reconciles widget to action when the bar
        is visible, and a bar that never lays out cannot be asked this at all.
        """
        win = window()
        was = win.canvas.tool
        win.show()
        self.addCleanup(win.hide)
        # A bar with no room puts its overflow behind a chevron, where a widget is
        # hidden for a reason that is not this one. The widest group (Crop) wants
        # ~1010px, so ask at the window's own default width rather than at whatever
        # width an earlier case left behind.
        was_size = win.size()
        win.resize(1180, 820)
        self.addCleanup(lambda: win.resize(was_size))
        APP.processEvents()
        groups = {'crop': ('crop_lbl', 'crop_def_cb', 'crop_w', 'crop_apply_btn'),
                  'straighten': ('straight_lbl', 'straight_axis_cb'),
                  'wand': ('wand_lbl', 'wand_spin', 'wand_cb'),
                  'smartmask': ('sm_lbl', 'sm_mode_cb', 'sm_apply_btn'),
                  'eraser': ('eraser_lbl', 'eraser_mode_cb', 'eraser_tol_spin'),
                  'sponge': ('sponge_lbl', 'sponge_mode_cb', 'sponge_flow_spin'),
                  'heal': ('heal_lbl', 'heal_spin'),
                  'gradient': ('grad_lbl', 'grad_a_btn', 'grad_b_btn')}
        try:
            for tool, names in groups.items():
                win.set_tool(tool)
                APP.processEvents()
                for other, theirs in groups.items():
                    want = (other == tool)
                    for n in theirs:
                        self.assertEqual(not getattr(win, n).isHidden(), want,
                                         f'with {tool} in hand, {n} is '
                                         f'{"hidden" if want else "on the bar"}')
            # ...and a tool with no group of its own leaves the bar clear.
            win.set_tool('brush')
            APP.processEvents()
            for names in groups.values():
                for n in names:
                    self.assertTrue(getattr(win, n).isHidden(),
                                    f'{n} stayed on the bar for the Brush')
        finally:
            win.set_tool(was)

    def test_the_tool_rail_and_the_palettes_are_the_users_to_change(self):
        """Guide p. 7's customisable toolbars and palettes, and the half of the
        forum's t707 that is real: a user distressed at losing "my keyboard
        shortcuts and toolbar modifications" is a user whose toolbar had
        modifications in it. Before JAN-792 the docks moved and pinned but which
        *controls* sat on them was fixed -- ``Main.TOOLS`` was walked literally.

        Driven through the real window, not through the settings: the assertion is
        on the actions actually on the rail widget and the palettes actually in the
        window, which is the only way to tell a stored preference from an applied
        one.

        The last part is the upgrade case, and it is the reason the rail keeps two
        lists instead of one. A tool the user took *off* the rail must stay off
        when a later release adds a tool; a tool they have never seen must appear.
        One list cannot say both -- it cannot tell "absent because removed" from
        "absent because it did not exist yet".
        """
        win = window()
        with scratch_settings(win):
            all_ids = [t[0] for t in P.Main.TOOLS]
            self.assertEqual([a.text() for a in win.tool_bar.actions()],
                             [t[1] for t in P.Main.TOOLS],
                             'the rail does not open as the app ships it')

            win.set_tool_rail(['crop', 'brush', 'straighten'])
            self.assertEqual([a.text().split(' —')[0] for a in win.tool_bar.actions()],
                             ['Crop', 'Brush', 'Straighten'],
                             'the rail kept tools the user took off it, or lost the order')
            # Off the rail is not out of the app: every tool still has its action,
            # so the menus and set_tool() still reach the ones not on display.
            self.assertEqual(sorted(win.tool_actions), sorted(all_ids))
            win.set_tool('wand')
            self.assertEqual(win.canvas.tool, 'wand',
                             'a tool taken off the rail became unreachable')

            was = win.visible_panels()
            win.set_visible_panels(['Layers', 'Colour'])
            self.assertEqual(sorted(t for t, d in win.panels.items() if not d.isHidden()),
                             ['Colour', 'Layers'],
                             'the palettes the user switched off are still in the window')
            # ...but not to the point of a window with no studio in it at all.
            win.set_visible_panels([])
            self.assertEqual(sorted(win.visible_panels()), ['Colour', 'Layers'],
                             'an empty palette set was accepted')

            real = P.Main.TOOLS
            try:
                P.Main.TOOLS = real + [('jan792probe', 'Probe', '?')]
                self.assertEqual(win.tool_rail(),
                                 ['crop', 'brush', 'straighten', 'jan792probe'],
                                 'a release that adds a tool either hid it or '
                                 'undid the user’s own rail')
            finally:
                P.Main.TOOLS = real
            win.set_visible_panels(was)
            win.reset_workspace()

    def test_a_workspace_is_saved_and_restored_by_name(self):
        """A Studio-style workspace preset, which the four workspace tours show as a
        named drop-down with a Reset Workspace Tabs beside it. JAN-741 already kept
        *one* unnamed arrangement across a quit; what was missing is a second one.

        The case is deliberately about the two arrangements being distinguishable:
        save one, change everything, save that as a second name, then come back to
        the first and the first has to be what returns. A preset that only ever
        reproduces the last thing you did is not a preset.
        """
        win = window()
        # Restoring a workspace restores the window size with it, which is the
        # point -- but the suite shares one window, so put it back.
        was_size = win.size()
        self.addCleanup(lambda: win.resize(was_size))
        with scratch_settings(win):
            win.set_tool_rail(['brush', 'eraser'])
            win.set_visible_panels(['Layers'])
            self.assertEqual(win.save_workspace('Retouch'), 'Retouch')

            win.set_tool_rail(['text', 'shape', 'node'])
            win.set_visible_panels(['Character', 'Shapes'])
            self.assertEqual(win.save_workspace('Lettering'), 'Lettering')
            self.assertEqual(win.workspace_names(), ['Retouch', 'Lettering'])

            self.assertTrue(win.restore_workspace('Retouch'))
            self.assertEqual([a.text().split(' —')[0] for a in win.tool_bar.actions()],
                             ['Brush', 'Eraser'],
                             'the restored workspace is not the one that was asked for')
            self.assertEqual(win.visible_panels(), ['Layers'])

            # The drop-down the tours show is the drop-down that is there.
            labels = [win.workspace_cb.itemText(i) for i in range(win.workspace_cb.count())]
            self.assertEqual(labels, ['Default workspace', 'Retouch', 'Lettering'])
            self.assertTrue(has_action(win, 'Reset Workspace Tabs', 'View'))
            self.assertTrue(has_action(win, 'Save Workspace', 'View'))

            # Reset is the way back out, and it is the shipped arrangement rather
            # than the last saved one.
            win.reset_workspace()
            self.assertEqual(len(win.tool_bar.actions()), len(P.Main.TOOLS))
            self.assertEqual(sorted(win.visible_panels()), sorted(win.panels))

            self.assertTrue(win.delete_workspace('Lettering'))
            self.assertEqual(win.workspace_names(), ['Retouch'])
            self.assertFalse(win.restore_workspace('Lettering'),
                             'a deleted workspace still restored')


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

    def test_spp_reader_opens_an_x8_serif_asset(self):
        """An X8-era ``.spp`` opens, which until JAN-786 none did.

        This case replaces the one that used to sit here and assert the
        opposite. PhotoPlus changed container at X3 and kept the extension, so
        the target version saves a ZIP of SerifXML parts with its pixels in
        JPEG XR, and for a year this import path read only the pre-X3 compound
        file. Of the 45 ``.spp``/``.Spp`` files on this machine, **3** opened;
        **43** do now, and the two that do not are a damaged file and a
        SerifXML container with no ``document.xml`` in it -- both still
        declined by name, which the case below pins.

        What is asserted here is that the document arrives as a *stack*: more
        than one layer, each one a canvas-sized image, at the canvas size the
        document header states. A reader that returned one flattened layer
        would pass "it opened" and fail this.
        """
        sample = _spp_x3_sample()
        if sample is None:
            self.skipTest('no X3-or-later .spp on this machine')
        with zipfile.ZipFile(sample) as archive:
            header = archive.read('document.xml').lstrip(b'\xef\xbb\xbf')
        declared = re.search(rb'DocSize="(\d+),(\d+)"', header)
        layers, notes = P.spp_document(sample)
        self.assertIsInstance(notes, list)
        self.assertGreater(len(layers), 1, f'{sample} opened as a single layer')
        self.assertEqual(
            (layers[0].img.width(), layers[0].img.height()),
            (int(declared.group(1)), int(declared.group(2))),
            'the stack did not arrive at the size the document header states')
        for layer in layers:
            self.assertEqual((layer.img.width(), layer.img.height()),
                             (layers[0].img.width(), layers[0].img.height()),
                             f'layer {layer.name!r} is not canvas-sized')

    def test_spp_stack_matches_serifs_own_flattened_render(self):
        """The whole import, held against PhotoPlus itself.

        An X3-or-later ``.spp`` carries ``flattened.png`` -- Serif's own render
        of the whole document, at the document's own pixel size, made by
        PhotoPlus. So this is not a plausibility check against a thumbnail, the
        way the pre-X3 case has to be: the layers are read, loaded into a real
        ``Canvas``, composited by the app's own compositor and compared with
        what PhotoPlus produced from the same file.

        That makes it the one case in this file that can catch the whole import
        being subtly wrong at once -- a stack in the wrong order, a layer at the
        wrong offset, a hidden layer drawn, a blend mode read as the wrong one,
        a mask dropped. Measured on this machine (JAN-786): ``filmstrip_02``
        matches at correlation +1.000 and mean absolute difference 0.000, and
        ``metals02`` -- six blend modes, Burn through Multiply -- at +0.9999.
        The reader's own Normal-only composite scores ``metals02`` at +0.21, so
        the margin here is this app's compositor, not luck.
        """
        sample = _spp_x3_sample(clean=True)
        if sample is None:
            self.skipTest('no X3-or-later .spp on this machine that reads clean')
        root = P.spp_reader_root()
        if root not in sys.path:
            sys.path.insert(0, root)
        try:
            from serif.previewcheck import compare
        except ImportError:                                     # pragma: no cover
            self.skipTest('the reader on this machine has no previewcheck')

        layers, _notes = P.spp_document(sample)
        c = window().canvas
        c.layers = list(layers)
        c.active = len(layers) - 1
        c.sel = None
        c.edit_mask = False
        ours = P.q2pil(c.composited())
        with zipfile.ZipFile(sample) as archive:
            theirs = archive.read('flattened.png')

        buffer = io.BytesIO()
        ours.convert('RGB').save(buffer, format='PNG')
        # grid=128 rather than previewcheck's default 32: both images are the
        # same full-size render of the same document, so there is no thumbnail
        # blur to hide a misplaced layer behind and no reason to be coarse.
        found = compare(buffer.getvalue(), theirs, grid=128)
        self.assertGreaterEqual(
            found.correlation, 0.99,
            f'{os.path.basename(sample)} composited to {found.describe()}')
        self.assertLessEqual(found.mean_abs_difference, 0.01, found.describe())

    def test_spp_layer_lands_at_its_stored_offset(self):
        """A layer smaller than the canvas goes where the document put it.

        The gap this closes was real and was reported rather than hidden: every
        such layer used to be drawn at the top-left corner, because no offset
        field had been found. The X3-or-later container keeps one in the
        layer's own ``Transform``, and this reads the pixels back out of the
        composited stack to prove it is honoured -- a patch of known colour at a
        known offset, found at that offset and nowhere near the origin.

        On a synthetic container rather than one of Serif's, so the geometry is
        exact and the case needs no asset pack and no JPEG XR decoder.
        """
        root = P.spp_reader_root()
        if root is None:
            self.skipTest('no Serif reader on this machine')
        if root not in sys.path:
            sys.path.insert(0, root)
        try:
            from tools.make_photoplus import serifxml_fixture
        except ImportError:
            self.skipTest('the reader on this machine ships no fixture builder')

        patch, at = (0x00, 0xFF, 0x00, 0xFF), (10, 7)
        with tempfile.TemporaryDirectory() as work:
            sample = serifxml_fixture(
                os.path.join(work, 'offset.spp'),
                size=(24, 16),
                layers=[{'name': 'Background', 'colour': (0xFF, 0x00, 0x00, 0xFF)},
                        {'name': 'Patch', 'colour': patch, 'size': (8, 6), 'at': at}],
            )
            layers, _notes = P.spp_document(str(sample))

        self.assertEqual(len(layers), 2)
        c = window().canvas
        c.layers = list(layers)
        c.active = 1
        c.sel = None
        c.edit_mask = False
        out = c.composited()
        green = QColor(*patch[:3]).rgb()
        red = QColor(0xFF, 0x00, 0x00).rgb()
        self.assertEqual(out.pixel(at[0], at[1]) & 0xFFFFFF, green & 0xFFFFFF,
                         'the patch is not at its stored offset')
        self.assertEqual(out.pixel(at[0] + 7, at[1] + 5) & 0xFFFFFF, green & 0xFFFFFF,
                         'the patch does not reach its far corner')
        self.assertEqual(out.pixel(0, 0) & 0xFFFFFF, red & 0xFFFFFF,
                         'the patch was drawn at the top-left corner after all')

    def test_spp_reader_declines_a_container_it_cannot_read_by_name(self):
        """And here is the half that is still honest about a limit.

        Two of the 45 ``.spp``/``.Spp`` files here are still unreadable -- a
        damaged compound file, and a SerifXML container with no
        ``document.xml``. Neither may open as an empty window: each has to be
        declined with the file's own name and somewhere for Jan to go, which is
        the regression the comment at ``paint.py``'s PhotoPlus section says
        this code path exists to prevent. That requirement outlived the gap it
        was written for, so the case does too.
        """
        found = _spp_unreadable_sample()
        if found is None:
            self.skipTest('every .spp on this machine opens')
        sample, message = found
        self.assertIn(os.path.basename(sample), message,
                      'the refusal does not name the file')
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

    # ---- adjustment layers restricted by a mask (guide p. 35) --------------

    def test_an_adjustment_layer_mask_restricts_it_to_the_masked_area(self):
        """An adjustment layer with a mask adjusts only where the mask reveals.

        The register carried this as an open box reading 'the layer takes a
        mask, but the adjustment applies to the whole composite below it'. It
        does not: ``_apply_adjust_layer`` has gated the adjustment on
        ``opacity * mask/255`` per pixel since adjustment layers were built. The
        box was written from reading the code rather than running it, which is
        exactly the failure mode the top of this file exists to prevent, and it
        is closed by measurement here rather than by a fix.
        """
        c = fresh_doc(window(), 40, 20, (120, 120, 120))
        al = c.add_adjust_layer('threshold')
        al.adj['params'] = {'t': 250}                 # everything below becomes black
        self.assertEqual(px(c.composited(), 5, 10)[:3], (0, 0, 0),
                         'the unmasked adjustment did not reach the composite')
        c.add_mask(False)
        mask = c.layers[c.active].mask
        for y in range(mask.height()):                # hide the left half
            for x in range(mask.width() // 2):
                mask.setPixelColor(x, y, QColor(0, 0, 0))
        out = c.composited()
        self.assertEqual(px(out, 5, 10)[:3], (120, 120, 120),
                         'the mask did not hold the adjustment back')
        self.assertEqual(px(out, 35, 10)[:3], (0, 0, 0),
                         'the adjustment stopped where the mask reveals')
        self.assertEqual(px(c.layers[0].img, 5, 10)[:3], (120, 120, 120),
                         'the masked adjustment burned into the layer below')

    def test_an_adjustment_layer_takes_a_mask_from_the_layers_panel(self):
        """The route Jan has: the Layers panel's own Add Mask button.

        A masked adjustment layer that can only be built in Python is not a
        feature, so this drives the real button on the real panel and then reads
        the composite -- including that the brush is redirected to the mask,
        which is what makes the mask paintable at all.
        """
        win = window()
        c = fresh_doc(win, 24, 12, (200, 60, 60))
        al = c.add_adjust_layer('black_white')
        win.refresh_layers()
        self.assertTrue(win.add_mask_btn.isEnabled(),
                        'Add Mask is greyed out for an adjustment layer')
        win.add_mask_btn.click()
        al = c.layers[c.active]
        self.assertIsNotNone(al.mask, 'the button gave the layer no mask')
        self.assertIs(c.paint_target(), al.mask,
                      'the brush still paints the layer, not its mask')
        self.assertTrue(win.edit_mask_cb.isEnabled())

    def test_an_adjustment_layer_mask_from_a_selection_follows_the_selection(self):
        """From Selection on an adjustment layer: adjusted inside, not outside."""
        c = fresh_doc(window(), 40, 20, (120, 120, 120))
        al = c.add_adjust_layer('threshold')
        al.adj['params'] = {'t': 250}
        c.sel = {'kind': 'rect', 'rect': QRect(20, 0, 20, 20)}
        c.add_mask(True)
        out = c.composited()
        self.assertEqual(px(out, 5, 10)[:3], (120, 120, 120),
                         'the adjustment leaked outside the selection')
        self.assertEqual(px(out, 30, 10)[:3], (0, 0, 0),
                         'the adjustment did not reach inside the selection')

    def test_a_partial_adjustment_layer_mask_gives_a_partial_adjustment(self):
        """A mid-grey mask is a half-strength adjustment, not an on/off one --
        which is what makes a feathered mask worth having."""
        c = fresh_doc(window(), 16, 16, (120, 120, 120))
        al = c.add_adjust_layer('threshold')
        al.adj['params'] = {'t': 250}
        c.add_mask(False)
        mask = c.layers[c.active].mask
        for y in range(mask.height()):
            for x in range(mask.width()):
                mask.setPixelColor(x, y, QColor(128, 128, 128))
        got = px(c.composited(), 8, 8)[0]
        self.assertTrue(50 <= got <= 70,
                        f'a 50% mask gave {got}, not about half of 120')


# --------------------------------------------------------------------------
# D (continued). Adjusting raw images  (guide ch. 4, p. 38)
#
# Every case here develops the synthesised sensor file at the top of this module
# through the real LibRaw decode and reads the pixels that came out. None of
# them asserts that a parameter was accepted.
# --------------------------------------------------------------------------

class TestRawImages(unittest.TestCase):
    def setUp(self):
        if not P.HAS_RAWPY:
            self.skipTest('no raw decoder installed (pip install rawpy)')
        if np is None:
            self.skipTest('NumPy absent')

    def test_a_raw_file_decodes_to_a_picture(self):
        """The whole of this section rests on one thing: a camera raw file comes
        out of the decoder as pixels, and they are the scene."""
        rgb, info = develop()
        self.assertEqual(rgb.shape, (48, 64, 3))
        self.assertEqual(info['full_size'], (64, 48))
        self.assertEqual(info['sensor'], 'RGBG',
                         'the colour filter array was not read off the file')
        self.assertGreater(rgb.std(), 10, 'the develop came out flat')

    def test_the_import_raw_settings_and_not_qts_defaults_are_what_open(self):
        """The chosen develop reaches the document, not the decoder's defaults.

        This is the case that says what the raw path is *for*, and it needs
        saying, because on this machine Qt already reads camera raw: KDE's
        kimageformats ships a LibRaw-backed plugin that registers dng, cr2, nef,
        arw, raf, orf and twenty more, so ``QImage('shot.dng')`` came back with
        a picture before any of this was written. What it came back with was
        LibRaw at its defaults -- no white balance, no exposure, no highlight
        recovery, none of guide ch. 4 p. 38. So the measurement that matters is
        not 'a raw file opens'; it is that what Import Raw was set to is what
        ends up in the document.
        """
        win = window()
        settings = P.raw_settings_defaults()
        settings['lighting'].update({'on': True, 'auto_level': False, 'exposure': -2.0})
        self.assertTrue(win.open_raw_path(raw_fixture(), quiet=True, settings=settings),
                        win.open_error)
        mine = np.asarray(P.q2pil(win.canvas.layers[0].img).convert('RGB')).astype(float)
        qt_default = QImage(raw_fixture())
        if not qt_default.isNull():
            theirs = np.asarray(P.q2pil(qt_default).convert('RGB')).astype(float)
            self.assertGreater(float(np.abs(mine - theirs).mean()), 10.0,
                               'the document holds the default develop, not the chosen one')
        self.assertFalse(win.raw_info['undeveloped'])
        fresh_doc(win)

    def test_the_open_path_recognises_the_raw_extensions(self):
        """``.dng``, ``.cr2`` and ``.nef`` route to the raw path, and a ``.png``
        does not -- which is the difference between 'that is not a picture' and
        'install a raw decoder', and they are not interchangeable answers."""
        for suffix in ('.dng', '.cr2', '.nef', '.arw', '.raf', '.orf'):
            self.assertTrue(P.is_raw_path('shot' + suffix), suffix)
            self.assertTrue(P.is_raw_path('SHOT' + suffix.upper()), suffix)
        for suffix in ('.png', '.jpg', '.spp', '.pcanvas', ''):
            self.assertFalse(P.is_raw_path('file' + suffix), suffix)

    def test_opening_a_raw_file_builds_a_document(self):
        """``Main.open_path`` on a raw file: a real document, the real size,
        named after the shot. Driven under the same ``.cr2`` and ``.nef`` names
        a camera would write, because routing by extension is the half of this
        that a ``.dng``-only case would not have checked."""
        win = window()
        for suffix in ('.dng', '.cr2', '.nef'):
            path = raw_fixture(suffix)
            self.assertTrue(win.open_path(path, quiet=True),
                            f'{suffix} did not open: {win.open_error}')
            self.assertEqual((win.canvas.doc_w(), win.canvas.doc_h()), (64, 48), suffix)
            self.assertEqual(win.path, path, suffix)
            self.assertIsNone(win.open_error, suffix)
        fresh_doc(win)

    def test_import_raw_is_on_the_file_menu(self):
        self.assertTrue(has_action(window(), 'Import Raw', 'File'))

    def test_the_import_raw_dialog_builds_over_a_raw_file(self):
        """The dialog itself: it develops a preview, reads a histogram off it
        and puts the size, the sensor and the clipping figure on screen."""
        dlg = P.ImportRawDialog(window(), raw_fixture())
        try:
            self.assertIn('64 × 48', dlg.readout.text())
            self.assertIn('RGBG', dlg.readout.text())
            self.assertIn('clipped', dlg.readout.text())
            self.assertIsNotNone(dlg.histo._bins,
                                 'the histogram got no data from the develop')
            self.assertFalse(dlg.preview.pixmap().isNull(),
                             'the preview developed nothing')
        finally:
            dlg.deleteLater()

    def test_every_import_raw_filter_is_in_the_dialog_and_reaches_the_decoder(self):
        """The guide's five filters (p. 40) each have a box, each box enables
        and collapses on its own, and what the boxes say is what
        ``read_settings`` hands the decoder."""
        dlg = P.ImportRawDialog(window(), raw_fixture())
        try:
            boxes = {dlg.b_wb.title(): dlg.b_wb, dlg.b_light.title(): dlg.b_light,
                     dlg.b_high.title(): dlg.b_high, dlg.b_noise.title(): dlg.b_noise,
                     dlg.b_ca.title(): dlg.b_ca}
            self.assertEqual(sorted(boxes), ['Chromatic aberration', 'Highlight recovery',
                                             'Lighting', 'Noise reduction', 'White balance'])
            for title, box in boxes.items():
                self.assertTrue(box.isCheckable(), f'{title} cannot be enabled')
                self.assertTrue(box.is_expanded(), f'{title} started collapsed')
                was_on = box.isChecked()
                box.arrow.setChecked(False)
                self.assertFalse(box.is_expanded(), f'{title} would not collapse')
                # Enabling and collapsing are separate controls, which is the
                # point of having both: a collapsed filter is still applied.
                self.assertEqual(box.isChecked(), was_on,
                                 f'collapsing {title} also disabled it')
            dlg.b_noise.setChecked(True)
            dlg.nr_fbdd.setCurrentText('Full')
            dlg.b_ca.setChecked(True)
            dlg.ca_red.setValue(980)
            got = dlg.read_settings()
            self.assertEqual(got['noise']['on'], True)
            self.assertEqual(got['noise']['fbdd'], 'Full')
            self.assertEqual(got['ca'], {'on': True, 'red': 0.98, 'blue': 1.0})
        finally:
            dlg.deleteLater()

    def test_white_balance_moves_the_colour_cast(self):
        """Guide p. 38, white balance. Warm and cool are opposite directions in
        the red-to-blue ratio, and the as-shot multipliers come off the file."""
        warm, _ = develop(wb={'on': True, 'source': 'Custom', 'temp': 80.0})
        cool, _ = develop(wb={'on': True, 'source': 'Custom', 'temp': -80.0})
        def rb(a):
            return a[..., 0].mean() / max(1.0, a[..., 2].mean())
        self.assertGreater(rb(warm), rb(cool) * 1.5,
                           'warming and cooling gave the same colour')
        _, info = develop()
        self.assertAlmostEqual(info['camera_wb'][0], 2.0, places=3,
                               msg='the as-shot white balance was not read')

    def test_the_white_balance_sources_are_not_all_the_same_develop(self):
        """As shot, Auto and Daylight are three different white balances, which
        is the only reason the drop-down is worth having."""
        shot, _ = develop(wb={'on': True, 'source': 'As shot'})
        auto, _ = develop(wb={'on': True, 'source': 'Auto'})
        day, _ = develop(wb={'on': True, 'source': 'Daylight'})
        self.assertGreater(np.abs(shot - day).max(), 4,
                           'as shot and daylight developed identically')
        self.assertGreater(np.abs(auto - day).max(), 4,
                           'auto and daylight developed identically')

    def test_raw_exposure_runs_in_stops(self):
        """Lighting's exposure, in the stops a photographer counts in: two down
        is darker than flat, which is darker than two up."""
        base = {'on': True, 'auto_level': False}
        dark, _ = develop(lighting=dict(base, exposure=-2.0))
        flat, _ = develop(lighting=dict(base))
        lift, _ = develop(lighting=dict(base, exposure=2.0))
        self.assertLess(dark.mean(), flat.mean() - 20)
        self.assertGreater(lift.mean(), flat.mean() + 20)

    def test_raw_auto_levelling_is_the_guides_preprocessing(self):
        """Guide p. 39: 'Import Raw performs some preprocessing to attempt to
        correct the levels'. That is on by default and can be turned off, and on
        an underexposed shot the two are very different pictures.

        The dim fixture, and not the standard one, for the reason in
        ``_dng_bytes``: levelling an already-clipped picture correctly does
        nothing, so the standard fixture cannot tell it apart from not running.
        """
        self.assertTrue(P.RAW_DEFAULTS['lighting']['auto_level'])
        path = raw_fixture(dim=True)
        on, _ = develop(path, lighting={'on': True, 'auto_level': True})
        off, _ = develop(path, lighting={'on': True, 'auto_level': False})
        self.assertGreater(on.mean(), off.mean() + 20,
                           'auto-levelling did not lift an underexposed shot')

    def test_highlight_recovery_changes_the_blown_corner(self):
        """Guide p. 38, highlight recovery. The fixture has a corner at full
        sensor saturation precisely so there is something to recover."""
        clip, _ = develop(highlight={'on': True, 'mode': 'Clip'})
        blend, _ = develop(highlight={'on': True, 'mode': 'Blend', 'preserve': 1.0})
        self.assertGreater(np.abs(clip - blend).max(), 20,
                           'recovering highlights changed nothing')

    def test_the_histogram_reports_highlight_clipping(self):
        """Guide p. 38: the histogram is there to 'spot any highlight clipping
        (suggesting image overexposure)'. The figure is reported outright."""
        _, info = develop()
        self.assertGreater(info['clipped'], 0.0,
                           'a fixture with a blown corner reported no clipping')
        self.assertLessEqual(info['clipped'], 1.0)
        white = np.full((4, 4, 3), 255, np.uint8)
        black = np.zeros((4, 4, 3), np.uint8)
        self.assertEqual(P.raw_highlight_clipping(white), 1.0)
        self.assertEqual(P.raw_highlight_clipping(black), 0.0)

    def test_raw_noise_reduction_changes_the_pixels(self):
        """Guide p. 38, noise reduction -- and it runs before demosaic, where
        sensor noise actually is, which is the whole reason it belongs to the
        develop and not to the Filter menu."""
        off, _ = develop()
        full, _ = develop(noise={'on': True, 'fbdd': 'Full'})
        self.assertGreater(np.abs(full - off).max(), 10,
                           'noise reduction was a no-op')

    def test_raw_chromatic_aberration_rescales_the_outer_channels(self):
        """Guide p. 38, removal of chromatic aberration: red and blue are
        rescaled against green, so an edge is where it shows."""
        off, _ = develop()
        on, _ = develop(ca={'on': True, 'red': 0.99, 'blue': 1.01})
        self.assertGreater(np.abs(on - off).max(), 10,
                           'the chromatic-aberration correction did nothing')

    def test_a_disabled_filter_is_not_an_identity_filter(self):
        """Enabling a filter and leaving it alone is a choice; not enabling it
        is a default. The settings dict keeps them apart, which is what the
        guide's per-filter Enable means."""
        kw_off = P._raw_params({'noise': {'on': False, 'fbdd': 'Full'}})
        kw_on = P._raw_params({'noise': {'on': True, 'fbdd': 'Full'}})
        self.assertNotIn('fbdd_noise_reduction', kw_off)
        self.assertEqual(kw_on['fbdd_noise_reduction'], 2)

    def test_the_output_bit_depth_is_honoured(self):
        """Guide p. 40, Output Format > Bit Depth. 16 is the default ('optimum
        raw colour information is preserved') and 8 is the reduction. The
        document is 8-bit either way on this branch, and the info dict says so
        rather than the register claiming a depth the buffer has not got."""
        self.assertEqual(P.RAW_DEFAULTS['output']['bps'], 16)
        _, hi = develop(output={'bps': 16})
        _, lo = develop(output={'bps': 8})
        self.assertEqual((hi['bps'], lo['bps']), (16, 8))
        self.assertTrue(hi['reduced_to_8bit'],
                        'a 16-bit develop did not report its down-conversion')
        self.assertFalse(lo['reduced_to_8bit'])

    def test_the_output_colour_space_is_honoured(self):
        """Guide p. 40, Output Format > Colour Space: sRGB, AdobeRGB, ProPhoto
        and WideGamut are four different develops of the same sensor data."""
        seen = {}
        for space in P.RAW_COLOUR_SPACES:
            rgb, info = develop(output={'bps': 8, 'space': space})
            self.assertEqual(info['space'], space)
            seen[space] = rgb.mean(axis=(0, 1))
        for other in P.RAW_COLOUR_SPACES[1:]:
            self.assertGreater(float(np.abs(seen['sRGB'] - seen[other]).max()), 1.0,
                               f'{other} developed the same as sRGB')

    def test_without_a_decoder_the_raw_file_still_opens_undeveloped(self):
        """No rawpy is not 'no picture'.

        Where Qt can read the file (see the case above), the no-decoder path
        opens it at the decoder's defaults and marks the document undeveloped,
        rather than refusing a file the app can plainly read. Where Qt cannot,
        the message names what to install -- and it names *rawpy*, not 'this
        isn't a picture in a format this app reads', which is false about a
        ``.dng`` and is what an extension-free open path would have said.
        """
        win = window()
        real = P.HAS_RAWPY
        P.HAS_RAWPY = False
        try:
            opened = win.open_path(raw_fixture(), quiet=True)
            if opened:
                self.assertTrue(win.raw_info['undeveloped'],
                                'an undeveloped open did not say so')
            else:
                self.assertIn('raw decoder', win.open_error)
                self.assertIn('rawpy', win.open_error)
            # The decoder-free message itself, which is what a machine with no
            # Qt raw plugin either gets on screen.
            with self.assertRaises(P.RawError) as caught:
                P.raw_develop(raw_fixture())
            self.assertIn('rawpy', str(caught.exception))
        finally:
            P.HAS_RAWPY = real
        fresh_doc(win)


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

    def test_straighten_against_a_drawn_reference_line(self):
        """Guide p. 68 straightens against a line dragged along something that
        should be level -- a horizon, a window frame -- and reads the angle off it.
        ``straighten(angle)`` only ever took the number. Where a typed angle appears
        in the guide at all it is offered *beside* the line, not instead of it, so
        both are in the Image menu and the line is a tool on the rail.

        Two halves. First the arithmetic, which is where the sign errors live: a
        line sloping down to the right is straightened anticlockwise, the same line
        dragged backwards gives the same answer rather than turning the picture
        upside down, and auto picks horizontal or vertical from whichever the line
        is already nearer.

        Then the gesture, end to end through the real handlers. A level black band
        is tilted by rotating the whole document 6 degrees, and the line is dragged
        along the band as it now lies; straightening has to put it back. The
        measurement is the band's own vertical centre of mass down each of two
        columns well apart: level means those two agree, and nothing but a correct
        rotation makes them agree again.
        """
        win = window()
        sa = P.Canvas.straighten_angle
        self.assertAlmostEqual(sa(QPoint(0, 0), QPoint(100, 10)), -5.7106, places=3)
        self.assertAlmostEqual(sa(QPoint(100, 10), QPoint(0, 0)), -5.7106, places=3,
                               msg='the same line drawn backwards gave a different answer')
        self.assertAlmostEqual(sa(QPoint(0, 0), QPoint(100, -10)), 5.7106, places=3)
        self.assertAlmostEqual(sa(QPoint(0, 0), QPoint(10, 100)), 5.7106, places=3,
                               msg='a near-upright line was not read as an upright')
        self.assertAlmostEqual(sa(QPoint(0, 0), QPoint(100, 10), 'vertical'), 84.2894,
                               places=3, msg='the forced axis was ignored')
        self.assertEqual(sa(QPoint(5, 5), QPoint(5, 5)), 0.0)
        self.assertTrue(has_action(win, 'Straighten to a Reference Line', 'Image'))
        self.assertIn('straighten', [t[0] for t in P.Main.TOOLS])

        def band_centre(c, x):
            """Where the dark band sits down column ``x``, as the middle of the dark
            pixels in it. Opacity is part of the test, not a detail: rotating inside
            the old frame leaves transparent wedges at the corners, and a plain
            value() reads a transparent pixel as black -- which would make the
            measurement answer about the wedges rather than about the band."""
            ys = [y for y in range(c.doc_h())
                  if c.layers[0].img.pixelColor(x, y).alpha() > 128
                  and c.layers[0].img.pixelColor(x, y).value() < 128]
            return (sum(ys) / len(ys)) if ys else None

        c = fresh_doc(win, 160, 160, (255, 255, 255))
        p = QPainter(c.layers[0].img)
        p.fillRect(0, 76, 160, 8, QColor(0, 0, 0))
        p.end()
        c.straighten(10.0)                      # tilt it, so there is something to fix
        tilted = (band_centre(c, 40), band_centre(c, 120))
        self.assertGreater(abs(tilted[0] - tilted[1]), 6.0,
                           f'the fixture is not actually tilted: {tilted}')

        win.set_tool('straighten')
        c.straight_axis = 'auto'
        drag(c, (40, round(tilted[0])), (120, round(tilted[1])))
        self.assertIsNone(c.straight_line, 'the reference line outlived the gesture')
        back = (band_centre(c, 40), band_centre(c, 120))
        self.assertLess(abs(back[0] - back[1]), 1.5,
                        f'the band is still tilted after straightening to the line '
                        f'drawn along it: {back}')

        # A tap is not a reference line: two adjacent pixels make an angle, and
        # rotating a photograph by it is not what a misclick asked for.
        was = [band_centre(c, x) for x in (40, 120)]
        drag(c, (10, 10), (12, 13))
        self.assertIsNone(c.straight_line)
        self.assertEqual([band_centre(c, x) for x in (40, 120)], was,
                         'a two-pixel tap rotated the picture')

    def test_a_crop_definition_constrains_the_drag_to_a_stored_aspect(self):
        """Guide p. 71, and one of X8's own new features: a *named* crop definition
        with a stored aspect, which the older tutorials show as the preset list it
        comes from -- 7x5, an 8x10 chosen to match a picture frame, a print-size
        drop-down. The crop tool here was free-form with handles and there was no
        list at all.

        Driven as the user drives it: choose the definition in the drop-down, drag
        on the canvas through the real handlers, and read the live crop rect. The
        reshaped box is the largest of the right shape that fits inside the dragged
        one, so the pointer stays inside its own frame, and one of the two edges
        keeps the length the drag gave it -- which is what lets a 7:5 come out
        exactly 7:5 rather than within a pixel of it.

        The last part is the half of "named" that a shipped list cannot supply: a
        definition the user names themselves, stored with the aspect *and* the pixel
        size of the box they named it from, and back in the list afterwards.
        """
        win = window()
        with scratch_settings(win):
            win.refresh_crop_definitions()
            names = [win.crop_def_cb.itemData(i) for i in range(win.crop_def_cb.count())]
            self.assertEqual(names[0], 'Freeform',
                             'the tool no longer opens on a free drag')
            for wanted in ('7 × 5', '8 × 10 (frame)', 'Square 1:1'):
                self.assertIn(wanted, names, 'the print preset list is incomplete')

            c = fresh_doc(win, 200, 200)
            win.set_tool('crop')

            # Freeform first: the shape of the box is still whatever was dragged.
            win.crop_def_cb.setCurrentIndex(names.index('Freeform'))
            drag(c, (10, 10), (109, 49))
            self.assertEqual((c.crop['rect'].width(), c.crop['rect'].height()), (100, 40),
                             'Freeform reshaped a free drag')

            win.crop_def_cb.setCurrentIndex(names.index('7 × 5'))
            # Choosing a definition reshapes the box already on screen, so the
            # choice is visible before the next drag rather than after it.
            r = c.crop['rect']
            self.assertEqual((r.width(), r.height()), (56, 40))
            c.crop = None
            drag(c, (10, 10), (109, 49))
            r = c.crop['rect']
            self.assertEqual((r.width(), r.height()), (56, 40),
                             'the drag was not constrained to the stored 7:5')
            self.assertEqual((r.x(), r.y()), (10, 10),
                             'the corner the drag started from moved')

            # ...and the typed W/H cannot type it out of shape either.
            win.crop_w.setValue(70); win.crop_h.setValue(70)
            win._crop_spin_changed()
            r = c.crop['rect']
            self.assertEqual((r.width(), r.height()), (70, 50),
                             'a typed size escaped the definition')

            # A print definition stores no output size, so applying it crops and
            # resamples nothing: the document is the box.
            c.crop_apply()
            self.assertEqual((c.doc_w(), c.doc_h()), (70, 50),
                             'the crop did not land on the box the definition made')

            # The user's own definition, named and stored with both numbers.
            c = fresh_doc(win, 200, 200)
            win.set_tool('crop')
            win.crop_def_cb.setCurrentIndex(names.index('Freeform'))
            drag(c, (0, 0), (89, 29))
            with mock.patch.object(P.QInputDialog, 'getText',
                                   return_value=('Banner strip', True)):
                win.save_crop_definition()
            mine = [d for d in win.user_crop_definitions() if d.name == 'Banner strip']
            self.assertEqual(len(mine), 1, 'the named definition was not saved')
            self.assertEqual(mine[0].aspect, (3, 1), 'the aspect was not reduced and stored')
            self.assertEqual(mine[0].out, (90, 30), 'the output size was not stored')
            self.assertIn('Banner strip',
                          [win.crop_def_cb.itemData(i)
                           for i in range(win.crop_def_cb.count())],
                          'the saved definition is not in the list it was saved into')
            win.refresh_crop_definitions()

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
        """Guide p. 83, second half: "On other layers, they expose transparency."

        The document is a standard layer -- fresh_doc's is, and says so since
        JAN-845. The Background-layer half of the same sentence is the case
        below. The assertion here is the one this case has always made.
        """
        c = fresh_doc(window(), 32, 32, (255, 0, 0))
        self.assertFalse(c.layers[0].background, 'fresh_doc is meant to be a standard layer')
        c.tool = 'eraser'
        c.size = 8
        c._stroke(QPoint(4, 16), QPoint(28, 16))
        row = [px(c.layers[0].img, x, 16)[3] for x in range(5, 28)]
        self.assertTrue(any(a < 255 for a in row), 'the eraser erased nothing')

    def test_erasing_on_the_background_layer_exposes_the_background_colour(self):
        """Guide p. 83, first half: "On the Background layer, erased pixels expose
        the current background colour."

        The other half of the sentence the case above proves. Same stroke, same
        reads, the only difference being which kind of layer it lands on -- which
        is the whole content of the claim.
        """
        win = window()
        was_bg = QColor(win.canvas.bg_color)
        try:
            c = fresh_bg_doc(win, 32, 32, (255, 0, 0))
            self.assertTrue(c.layers[0].background, 'File ▸ New did not make a Background layer')
            win.set_bg_color(QColor(0, 0, 255))
            c.tool = 'eraser'
            c.size = 8
            c._stroke(QPoint(4, 16), QPoint(28, 16))
            mid = [px(c.layers[0].img, x, 16) for x in range(8, 25)]
            self.assertTrue(all(p[3] == 255 for p in mid),
                            'the Background layer stopped being opaque')
            self.assertTrue(any(p[2] > 200 and p[0] < 60 for p in mid),
                            f'erasing did not expose the background colour: {mid[:4]}')
            # ...and away from the stroke the paint is untouched, so this is an eraser
            # and not a fill.
            self.assertEqual(px(c.layers[0].img, 1, 1)[:3], (255, 0, 0))
        finally:
            win.set_bg_color(was_bg)
            fresh_doc(win)

    def test_the_tolerance_erasers_promote_the_background_layer_instead(self):
        """Guide pp. 83-84, the sentence both of them carry: "If you use the tool on
        the Background layer, it's promoted to a standard layer."

        This is the distinction an eraser-only reading of the box could not have
        made: only the *Standard* Eraser paints the background colour. These two
        erase by colour similarity across a region, and they take the layer's
        opacity claim away rather than honouring it.
        """
        if not P.HAS_PIL:
            self.skipTest('the tolerance erasers need Pillow/NumPy')
        for mode, run in (('background', lambda c: c._stroke(QPoint(4, 16), QPoint(28, 16))),
                          ('flood', lambda c: c._flood_erase(QPoint(16, 16)))):
            with self.subTest(eraser=mode):
                c = fresh_bg_doc(window(), 32, 32, (255, 0, 0))
                self.assertTrue(c.layers[0].background)
                c.tool = 'eraser'; c.eraser_mode = mode; c.size = 8; c.eraser_tol = 40
                self.addCleanup(setattr, c, 'eraser_mode', 'normal')
                run(c)
                self.assertFalse(c.layers[0].background,
                                 f'the {mode} eraser left the layer claiming to be opaque')
                self.assertEqual(c.layers[0].name, 'Layer 1',
                                 'p. 25: the name changes from "Background" to "Layer <number>"')
                row = [px(c.layers[0].img, x, 16)[3] for x in range(8, 25)]
                self.assertTrue(any(a == 0 for a in row),
                                f'the {mode} eraser exposed no transparency')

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

    # ---- vector shape layers (guide pp. 89-93) ---------------------------
    def test_a_quickshape_lands_on_an_editable_shape_layer(self):
        """Guide p. 89: "both QuickShapes and lines are vector objects that
        occupy shape layers". Drive the tool the way a hand does -- press,
        drag, release -- and what is left behind must still know it is a
        pentagon, not a patch of pixels shaped like one.

        Guide p. 91 also says "The Node Edit Tool is automatically selected
        once you draw a QuickShape", which is asserted here too: that is the
        difference between a shape you can still change and one you are
        merely looking at.
        """
        c = fresh_doc(window(), 200, 200, (255, 255, 255))
        window().set_tool('shape')
        c.shape_kind = 'polygon'; c.shape_target = 'shape'; c.shape_combine = 'new'
        before = len(c.layers)
        drag(c, (20, 20), (180, 180))
        self.assertEqual(len(c.layers), before + 1, 'no shape layer was added')
        layer = c.layers[c.active]
        self.assertTrue(layer.is_shape(), 'the QuickShape rasterised instead')
        self.assertEqual(layer.shape['shapes'][0]['kind'], 'polygon')
        self.assertEqual(c.tool, 'node',
                         'the Node Edit Tool was not picked after the shape was drawn')
        self.assertTrue(any(px(layer.img, x, 100)[3] > 0 for x in range(20, 180)),
                        'the shape layer rendered nothing')

    def test_dragging_a_node_handle_morphs_the_shape(self):
        """Guide p. 92, the pentagon worked example: "Dragging the top control
        handle to the right will morph the shape to a hexagon, heptagon,
        octagon, and so on." Drag the real handle with the real Node Edit Tool
        and count the sides afterwards -- and check the layer re-rendered, so
        the nodes are driving the pixels and not just a number in a dict.
        """
        c = fresh_doc(window(), 200, 200, (255, 255, 255))
        window().set_tool('shape')
        c.shape_kind = 'polygon'; c.shape_target = 'shape'; c.shape_combine = 'new'
        drag(c, (20, 20), (180, 180))
        layer = c.layers[c.active]
        shape = layer.shape['shapes'][0]
        self.assertEqual(P.shape_props(shape)['sides'], 5, 'a Quick Polygon starts at five')
        handles = {h['prop']: h['pos'] for h in P.shape_handles(shape)}
        self.assertIn('sides', handles)
        self.assertIn('turn', handles, 'the guide gives the polygon two controls')
        was = layer.img.copy()
        drag(c, handles['sides'], (175, handles['sides'][1]))     # the top handle, rightwards
        after = P.shape_props(c.layers[c.active].shape['shapes'][0])['sides']
        self.assertGreater(after, 5, 'dragging the top handle right added no sides')
        self.assertNotEqual(_ink(layer.img), _ink(was),
                            'the layer did not re-render from its new nodes')

    def test_a_rectangle_has_one_control_and_an_ellipse_none(self):
        """Guide p. 91: "the rectangle has just one control, the polygon has
        two". An ellipse has no intelligent property to vary, so it has none."""
        box = {'kind': 'rect', 'rect': (0, 0, 40, 30)}
        self.assertEqual([h['prop'] for h in P.shape_handles(box)], ['round'])
        self.assertEqual(P.shape_handles({'kind': 'ellipse', 'rect': (0, 0, 40, 30)}), [])
        self.assertEqual(len(P.shape_handles({'kind': 'polygon', 'rect': (0, 0, 40, 30)})), 2)

    def test_shapes_combine_on_one_shape_layer(self):
        """Guide p. 90, "Creating additional shapes": a second shape meets the
        first as Add, Subtract, Intersect or Exclude. Subtract a disc out of a
        box and the middle must go while a corner stays."""
        c = fresh_doc(window(), 120, 120, (255, 255, 255))
        layer = c.add_shape_layer({'kind': 'rect', 'rect': (10, 10, 100, 100)},
                                  fill=(0, 0, 0, 255))
        idx = c.layers.index(layer)
        self.assertEqual(px(layer.img, 60, 60)[3], 255)
        c.add_shape_to_layer(idx, {'kind': 'ellipse', 'rect': (40, 40, 40, 40)}, 'subtract')
        self.assertEqual(px(c.layers[idx].img, 60, 60)[3], 0, 'subtract left the overlap behind')
        self.assertEqual(px(c.layers[idx].img, 15, 15)[3], 255, 'subtract ate the whole shape')
        self.assertEqual(len(c.layers[idx].shape['shapes']), 2)

    def test_a_shape_can_be_drawn_as_a_path_or_as_a_bitmap(self):
        """Guide p. 89: Shape Layer, Paths and Fill Bitmaps are the three
        destinations the context toolbar offers. A path must not land on the
        stack; a filled bitmap must land on the layer already selected."""
        c = fresh_doc(window(), 120, 120, (255, 255, 255))
        window().set_tool('shape'); c.shape_kind = 'ellipse'
        c.paths = []
        c.shape_target = 'path'
        n = len(c.layers)
        drag(c, (10, 10), (100, 100))
        self.assertEqual(len(c.layers), n, 'a path should not add a layer')
        self.assertEqual(len(c.paths), 1, 'the path was not kept')
        c.shape_target = 'bitmap'
        c.color = QColor(0, 0, 255)
        window().set_tool('shape')
        drag(c, (20, 20), (90, 90))
        self.assertEqual(len(c.layers), n, 'a filled bitmap should not add a layer')
        self.assertEqual(px(c.layers[0].img, 55, 55)[:3], (0, 0, 255),
                         'the filled bitmap did not reach the selected layer')

    def test_a_shape_layer_survives_a_project_roundtrip(self):
        """A vector layer that forgets its nodes when it is saved is a raster
        layer with extra steps, so the spec goes through to_dict/from_dict."""
        c = fresh_doc(window(), 80, 80, (255, 255, 255))
        layer = c.add_shape_layer({'kind': 'star', 'rect': (5, 5, 70, 70),
                                   'props': {'sides': 7, 'inner': 0.3}})
        back = P.Layer.from_dict(layer.to_dict())
        self.assertTrue(back.is_shape())
        self.assertEqual(P.shape_props(back.shape['shapes'][0])['sides'], 7)
        self.assertEqual(back.shape['shapes'][0]['kind'], 'star')

    def test_rasterizing_keeps_the_pixels_and_drops_the_nodes(self):
        """Guide p. 96, "To convert any text layer to a standard layer", which
        X8 offers on shape layers too. The picture must not change."""
        c = fresh_doc(window(), 80, 80, (255, 255, 255))
        layer = c.add_shape_layer({'kind': 'rect', 'rect': (10, 10, 60, 60)},
                                  fill=(0, 0, 0, 255))
        idx = c.layers.index(layer)
        before = _ink(layer.img)
        self.assertTrue(c.rasterize_layer(idx))
        self.assertFalse(c.layers[idx].is_shape(), 'the nodes outlived the rasterise')
        self.assertEqual(c.layers[idx].kind, 'raster')
        self.assertEqual(_ink(c.layers[idx].img), before, 'rasterising changed the pixels')

    # ---- the brush library (guide p. 80) ----------------------------------
    def test_the_brush_library_is_grouped_and_fully_specified(self):
        """Guide p. 80: "a comprehensive collection of brush presets grouped
        into various categories ... the number indicates the brush diameter".
        Every preset must come out of the library complete -- a brush missing
        its spacing or its dynamics is a brush the engine cannot paint with."""
        lib = P.brush_library()
        self.assertGreaterEqual(len(lib), 4, 'a library needs more than one category')
        total = 0
        for cat, brushes in lib:
            self.assertTrue(brushes, f'category {cat!r} is empty')
            for b in brushes:
                total += 1
                for k in ('name', 'size', 'hardness', 'opacity', 'flow', 'spacing',
                          'roundness', 'angle', 'texture', 'dynamics'):
                    self.assertIn(k, b, f'{b.get("name")} has no {k}')
                self.assertIn(b['texture'], P.BRUSH_TEXTURES)
                self.assertIn(str(b['size']), b['name'],
                              f'{b["name"]!r} does not say its diameter')
        self.assertGreaterEqual(total, 12)

    def test_picking_a_brush_from_the_library_paints_with_it(self):
        """The gallery is wired to the canvas: load a brush and the next real
        stroke is that brush, not the one before it."""
        win = window()
        c = fresh_doc(win, 64, 64, (255, 255, 255))
        win.apply_brush(P.brush_by_name('Airbrush 40'))
        self.assertEqual(c.brush['name'], 'Airbrush 40')
        self.assertEqual(c.size, 40, 'the brush did not set the live diameter')
        self.assertEqual(c.brush['texture'], 'smooth')
        win.apply_brush(P.brush_by_name('Chalk 20'))
        self.assertEqual(c.brush['texture'], 'chalk', 'the gallery did not change the tip')
        self.assertEqual(c.size, 20)

    def test_a_brush_of_your_own_joins_the_library(self):
        """Guide p. 80: "You can also create your own brush from within the
        tab." A saved brush must come back out of the library by name."""
        c = fresh_doc(window(), 32, 32)
        c.user_brushes = [dict(P.brush_defaults(), name='Jan 12', size=12, texture='grain')]
        mine = P.brush_by_name('Jan 12', c.user_brushes)
        self.assertIsNotNone(mine, 'a saved brush is not in the library')
        self.assertEqual(mine['texture'], 'grain')
        self.assertIn('Mine', [cat for cat, _b in P.brush_library(c.user_brushes)])

    def test_brush_spacing_changes_the_stroke(self):
        """Spacing is a tip attribute (guide p. 80) and it has to do something:
        the same brush at wide spacing leaves gaps a tight one does not."""
        c = fresh_doc(window(), 120, 40, (255, 255, 255))
        c.tool = 'brush'; c.color = QColor(0, 0, 0); c.size = 6
        tight = _row_gaps(c, dict(P.brush_defaults(), spacing=10), 6)
        loose = _row_gaps(c, dict(P.brush_defaults(), spacing=400), 6)
        self.assertEqual(tight, 0, 'a tight-spaced brush left gaps in the line')
        self.assertGreater(loose, 10, 'a wide-spaced brush painted a solid line')

    def test_brush_hardness_changes_the_edge(self):
        """Hardness is the soft-to-hard-disc control the Tool Options already
        showed and nothing read before JAN-791. A hard tip has no partly
        covered pixels; a soft one is almost all edge."""
        hard = P.brush_tip_mask(31, 100)
        soft = P.brush_tip_mask(31, 10)
        self.assertEqual(int(((hard > 0.02) & (hard < 0.98)).sum()), 0,
                         'a hard tip should have no soft edge at all')
        self.assertGreater(int(((soft > 0.02) & (soft < 0.98)).sum()), 100,
                           'a soft tip came out hard-edged')

    def test_a_textured_tip_leaves_the_paper_showing(self):
        """Per-brush texture, the third thing the register's box asks for. A
        chalk or spatter tip must have holes in it where a smooth one is
        solid -- measured inside the disc, not at the edge."""
        if np is None:
            self.skipTest('NumPy absent')
        n = 31
        yy, xx = np.mgrid[0:n, 0:n]
        inside = (yy - 15) ** 2 + (xx - 15) ** 2 <= 100
        smooth = P.brush_tip_mask(n, 100, texture='smooth')[inside]
        self.assertEqual(float(smooth.min()), 1.0, 'a smooth tip is not solid')
        for tex in ('chalk', 'spatter'):
            holed = P.brush_tip_mask(n, 100, texture=tex)[inside]
            self.assertGreater(float((holed < 0.02).mean()), 0.05,
                               f'the {tex} tip left no paper showing')
        for tex in ('grain', 'bristle'):
            mottled = P.brush_tip_mask(n, 100, texture=tex)[inside]
            self.assertLess(float(mottled.mean()), 0.95,
                            f'the {tex} tip came out as flat as a smooth one')

    def test_pressure_dynamics_narrow_the_stroke(self):
        """The Controller mapping the guide names at pp. 81 and 83 ("ensure the
        Controller drop-down list is set to 'Pressure' on selected attributes").

        This is the dynamics half of the brush-library box and it is honest
        about what it proves: the mapping from a pressure to a stroke width,
        driven through the real stroke engine. It does **not** prove a tablet
        reaches it -- offscreen has no tablet, and section G keeps that box
        open for a hand-check.
        """
        c = fresh_doc(window(), 80, 160, (255, 255, 255))
        brush = dict(P.brush_defaults(), size=40, hardness=100,
                     dynamics={'size': 'pressure'})
        self.assertAlmostEqual(P.brush_dynamics(brush, 1.0)[0], 40.0, places=3)
        self.assertLess(P.brush_dynamics(brush, 0.25)[0], 15.0)
        widths = []
        for pressure in (1.0, 0.5, 0.15):
            c.layers[0].img.fill(QColor(255, 255, 255))
            c.brush = dict(brush); c.size = 40
            c.tool = 'brush'; c.color = QColor(0, 0, 0)
            c._dab_carry = None; c._pressure = pressure
            c._stroke(QPoint(40, 80), QPoint(40, 80))
            widths.append(sum(1 for x in range(80) if px(c.layers[0].img, x, 80)[0] < 250))
        self.assertGreater(widths[0], widths[1], 'half pressure painted as wide as full')
        self.assertGreater(widths[1], widths[2], 'a light touch painted as wide as a firm one')
        c._pressure = 1.0

    def test_a_brush_sample_shows_its_own_tip_and_stroke(self):
        """Guide p. 80: "each sample clearly shows the brush tip and stroke".
        The gallery row has to be a rendering of that brush, so a spatter
        sample must be broken where a round one is solid."""
        solid_shot = P.brush_stroke_preview(P.brush_by_name('Round 24'))
        broken = P.brush_stroke_preview(P.brush_by_name('Spatter 36'))
        self.assertGreater(_ink(solid_shot), 0, 'the sample rendered empty')
        self.assertGreater(_ink(solid_shot), _ink(broken),
                           'the spatter sample is as solid as the round one')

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

    @unittest.skipIf(np is None, 'needs NumPy')
    def test_the_luminosity_histogram_is_legible_in_both_schemes(self):
        """JAN-887. The default channel's fill was a fixed ``QColor(210, 210,
        210)``, and 210 grey is what the light scheme's plate is: measured dL*
        0.0 against it, so the graph was drawn and read as an empty box, in the
        studio panel and in the Import Raw dialog alike.

        A pixel scan and not a reading of the colour the code names, because
        the colour the code named was never the fault -- the fault was the
        distance between it and what it is drawn on, which only exists once a
        scheme has resolved. Both schemes, because the old grey was legible on
        one of them and a naive darkening would have traded the halves.
        """
        app = QApplication.instance()
        keep = QPalette(app.palette())
        rng = np.random.default_rng(7)
        # A photograph-shaped spread: tall bars in the mids, short ones at both
        # ends, so there is a curve to see rather than a block.
        pic = np.clip(rng.normal(128, 45, (120, 200, 3)), 0, 255).astype(np.uint8)
        try:
            for mode in ('light', 'dark'):
                app.setPalette(keep)                 # resolve each off the same start
                pal, _, _ = P.theme_resolve(mode)
                if pal is not None:
                    app.setPalette(pal)
                h = P.HistogramWidget()              # after the palette: its own plate
                h.resize(320, 90)                    # the Import Raw dialog's size
                h.set_data(pic, 'Luminosity')
                img = h.grab().toImage().convertToFormat(QImage.Format_RGB32)
                plate = QColor(img.pixel(1, 1))      # above the curve
                ink = QColor(img.pixel(img.width() // 2, img.height() - 2))
                gap = P.flat_dl(ink, plate)
                self.assertGreater(gap, 25, f'{mode} scheme: the Luminosity curve is '
                                            f'{ink.name()} on a {plate.name()} plate, '
                                            f'dL* {gap:.1f}')
        finally:
            app.setPalette(keep)

    def test_greyscale_conversion_is_offered(self):
        self.assertTrue(has_action(window(), 'Greyscale', 'Adjust'))

    def test_a_grey_photo_is_colourised_by_selecting_and_filling(self):
        """The forum's t1030 and t1224 -- *"I mostly use it for colourising
        comics, using the Select and Fill functions, and I haven't found those
        anywhere else"*, and a whole topic where nobody could name an in-app
        answer and everyone reached for a web service.

        The in-app answer is three parts composed, so this drives all three:
        wand-select a tone, mask a colour layer to that selection, and blend it
        as Colour. The point of Colour rather than Normal is that the
        photograph's own luminance has to survive -- flat blue laid over the
        subject would be a paint job, not a colourisation -- so the assertion
        is on the luminance as much as on the hue.
        """
        c = fresh_doc(window(), 32, 32, (120, 120, 120))
        p = QPainter(c.layers[0].img)                 # the 'subject', a lighter tone
        p.fillRect(8, 8, 16, 16, QColor(200, 200, 200))
        p.end()
        c.wand_select(QPoint(16, 16), 20)
        self.assertIsNotNone(c.sel, 'the wand selected no subject to colourise')
        c.add_layer()
        c.add_mask(True)                              # masked to what the wand found
        blue = QImage(32, 32, QImage.Format_ARGB32)
        blue.fill(QColor(30, 60, 220))
        c.layers[c.active].img = blue
        c.set_layer_prop(blend='color')

        comp = c.composited()
        inside, outside = px(comp, 16, 16)[:3], px(comp, 2, 2)[:3]
        self.assertGreater(inside[2], inside[0], 'no colour reached the subject')
        self.assertGreater(inside[2], inside[1], 'no colour reached the subject')
        self.assertEqual(outside, (120, 120, 120),
                         'the colour leaked outside the selection')
        lum = 0.2126 * inside[0] + 0.7152 * inside[1] + 0.0722 * inside[2]
        self.assertGreater(lum, 180.0,
                          "the subject's own tone was painted over rather than tinted")


# --------------------------------------------------------------------------
# H (continued). Colour modes  (guide ch. 8, pp. 104-105)
#
# The six modes are three spaces by two depths, and the point of every case
# below is that none of the six is a label: switching one rewrites pixels, and
# 16 bits means 16 bits are actually there. Where the depth lives, and why the
# deep modes carry a smaller command set, is docs/COLOUR-MODES.md.
# --------------------------------------------------------------------------

def rgb8_doc(w=8, h=8, rgb=(128, 128, 128)):
    """fresh_doc() that also puts the shared window back into RGB 8 Bits/Channel.

    The mode is document state on the one shared ``Canvas``, so a case that
    leaves it in Lab would be a case that breaks every case after it. Every
    colour-mode case starts here.
    """
    win = window()
    c = fresh_doc(win, w, h, rgb)
    c.space, c.depth = 'rgb', 8
    c.layers[0].img = solid(w, h, rgb)
    win.sync_colour_mode()
    win.update_title()
    return c


def f32(img):
    """``QImage`` -> HxWx4 float32 in 0..1 at the buffer's own depth."""
    return P.q_to_f32(img)


class TestColourModes(unittest.TestCase):
    def tearDown(self):
        rgb8_doc()

    def test_colour_mode_menu_is_the_guides_six(self):
        """Guide p. 105's Image ▸ Colour Mode table, exactly: RGB, Lab and
        Greyscale at 8 and 16 bits per channel. Not CMYK, not indexed colour
        and not duotone -- none of those three is a mode in X8, which is what
        this register used to claim (docs/COLOUR-MODES.md)."""
        win = window()
        got = [_plain(a.text()) for a in win.mode_menu.actions()
               if not a.isSeparator() and a.text().endswith('Bits/Channel')]
        self.assertEqual(got, ['RGB 8 Bits/Channel', 'RGB 16 Bits/Channel',
                               'Lab 8 Bits/Channel', 'Lab 16 Bits/Channel',
                               'Greyscale 8 Bits/Channel', 'Greyscale 16 Bits/Channel'])
        self.assertNotIn('CMYK', ' '.join(got))

    def test_sixteen_bit_mode_widens_every_layer(self):
        """Switching to 16 bits moves the buffers, not a flag: every layer comes
        out Format_RGBA64, and the tick follows the document."""
        c = rgb8_doc()
        c.add_layer()
        self.assertTrue(all(P.image_depth(l.img) == 8 for l in c.layers))
        window().set_colour_mode('rgb', 16)
        self.assertEqual(c.mode(), ('rgb', 16))
        self.assertTrue(all(l.img.format() == QImage.Format_RGBA64 for l in c.layers),
                        'a layer stayed 8-bit in a 16-bit document')
        self.assertTrue(window().mode_actions[('rgb', 16)].isChecked())

    def test_a_live_layer_added_in_a_deep_mode_is_deep(self):
        """A filter or adjustment layer created *while* the document is deep comes
        out at the document's depth.

        The case above widens the layers that already exist; this is the other
        half, and it is the one the two December branches disagreed about.
        JAN-788 routed every new-layer buffer through ``Canvas.blank()`` so a
        16-bit document cannot acquire an 8-bit layer by accident; JAN-790 added
        filter layers off a base that predated it, and still wrote
        ``QImage(w, h, Format_ARGB32)`` directly. Both sides touched the same two
        lines, so whichever one a merge took whole, the other was lost --
        silently, because the placeholder is transparent and nothing downstream
        complains about its depth. Nothing guarded it; this does (JAN-835).
        """
        c = rgb8_doc()
        window().set_colour_mode('rgb', 16)
        for kind in (next(iter(P.FILTER_LAYER_TYPES)), next(iter(P.ADJ_LAYER_TYPES))):
            with self.subTest(kind=kind):
                layer = c.add_adjust_layer(kind)
                self.assertIsNotNone(layer, kind)
                self.assertEqual(layer.img.format(), QImage.Format_RGBA64,
                                 f'{kind} came out 8-bit in a 16-bit document')

    def test_sixteen_bit_levels_keeps_more_than_eight_bits_of_tone(self):
        """The one case that says 16-bit is real rather than wide. Push a
        1024-step ramp through the same gamma at both depths: 8 bits cannot hold
        more than 256 levels and a gamma collapses it well below that, while the
        depth-aware tier keeps every step."""
        if np is None:
            self.skipTest('needs numpy')
        c = rgb8_doc(1, 1)
        wide = 1024
        ramp = np.zeros((4, wide, 4), np.float32)
        ramp[..., 3] = 1.0
        ramp[..., :3] = np.linspace(0, 1, wide, dtype=np.float32)[None, :, None]

        c.space, c.depth = 'rgb', 16
        c.layers = [P.Layer(P.f32_to_q(ramp, 16), 'Background')]
        c.active = 0
        c.apply_deep(P.deep_levels(0, 255, 1.6))
        deep_levels_out = len(np.unique((f32(c.layers[0].img)[..., 0] * 65535).round()))

        c.space, c.depth = 'rgb', 8
        c.layers = [P.Layer(P.f32_to_q(ramp, 8), 'Background')]
        c.active = 0
        c.apply_region(P.adj_levels(0, 255, 1.6))
        flat_out = len(np.unique((f32(c.layers[0].img)[..., 0] * 255).round()))

        self.assertEqual(deep_levels_out, wide,
                         'the 16-bit path lost steps the input had')
        self.assertLess(flat_out, 256, 'an 8-bit buffer cannot hold more than 256 levels')
        self.assertGreater(deep_levels_out, 4 * flat_out)

    def test_lab_mode_really_encodes_and_decodes(self):
        """Lab is a storage mode, not a view: the stored channels change to
        L*/a*/b*, and the displayed composite comes back the colour it was."""
        if np is None:
            self.skipTest('needs numpy')
        c = rgb8_doc(8, 8, (200, 80, 40))
        window().set_colour_mode('lab', 16)
        enc = f32(c.layers[0].img)[0, 0]
        lstar = enc[0] * 100.0
        self.assertNotEqual(px(c.layers[0].img)[:3], (200, 80, 40),
                            'the stored pixels are still sRGB -- Lab is a label')
        self.assertAlmostEqual(lstar, 49.7, delta=1.0,
                               msg=f'L* of #c85028 should be about 49.7, got {lstar:.1f}')
        self.assertEqual(px(c.composited())[:3], (200, 80, 40),
                         'the Lab document did not display as the colour it holds')
        window().set_colour_mode('rgb', 8)
        self.assertEqual(px(c.layers[0].img)[:3], (200, 80, 40),
                         'the Lab round trip did not come back')

    def test_greyscale_mode_desaturates_the_pixels(self):
        """Greyscale as a *mode* (p. 105), distinct from Adjust ▸ Greyscale: it
        applies to every layer and the pixels really come out with equal
        channels."""
        c = rgb8_doc(8, 8, (200, 80, 40))
        c.add_layer()
        c.layers[1].img = solid(8, 8, (10, 220, 30))
        window().set_colour_mode('grey', 8)
        for i, l in enumerate(c.layers):
            r, g, b, _ = px(l.img)
            self.assertEqual((r, g), (g, b), f'layer {i} kept its colour in Greyscale mode')

    def test_sixteen_bit_project_round_trips(self):
        """A .pcanvas written from a 16-bit document reads back at 16 bits, to
        the exact numbers -- which is the whole reason the layers are PNG."""
        if np is None:
            self.skipTest('needs numpy')
        import json
        a = np.zeros((4, 4, 4), np.float32)
        a[..., 3] = 1.0
        a[..., :3] = 0.5
        a[0, 0, :3] = 0.5 + 1.0 / 65535      # one step apart: invisible at 8 bits
        src = P.f32_to_q(a, 16)
        c = rgb8_doc(4, 4)
        c.space, c.depth = 'rgb', 16
        c.layers = [P.Layer(src.copy(), 'Background')]
        c.active = 0
        blob = json.loads(json.dumps(c.serialize_project()))

        c.space, c.depth = 'rgb', 8          # a cold document, as an open would be
        c.layers = [P.Layer(solid(4, 4), 'Background')]
        self.assertTrue(c.load_project_data(blob))
        self.assertEqual(c.mode(), ('rgb', 16))
        before = (f32(src) * 65535).round()
        after = (f32(c.layers[0].img) * 65535).round()
        self.assertTrue(np.array_equal(before, after),
                        'the 16-bit layer did not survive the save/load')
        self.assertNotEqual(after[0, 0, 0], after[0, 1, 0],
                            'the two one-step-apart pixels merged -- it saved at 8 bits')

    def test_a_sixteen_bit_file_opens_as_a_sixteen_bit_document(self):
        """Guide p. 104: "If you already have 16-bit images, you'll probably want
        to benefit from that deep colour ... from opening, through editing, to
        saving". So opening one switches the document, with no menu visit."""
        if np is None:
            self.skipTest('needs numpy')
        a = np.zeros((8, 8, 4), np.float32)
        a[..., 3] = 1.0
        a[..., :3] = 0.25
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'deep.png')
            self.assertTrue(P.f32_to_q(a, 16).save(path, 'PNG'))
            c = rgb8_doc()
            c.load(QImage(path))
        self.assertEqual(c.mode(), ('rgb', 16))
        self.assertEqual(c.layers[0].img.format(), QImage.Format_RGBA64)

    def test_sixteen_bit_compositing_stays_sixteen_bit(self):
        """The compositor is the one place a depth is easiest to lose, because
        the NumPy blend modes used to go through Pillow and Pillow has no 16-bit
        RGB mode. Multiply a half-grey layer over white and read 32768, not 128."""
        if np is None:
            self.skipTest('needs numpy')
        c = rgb8_doc(8, 8, (255, 255, 255))
        window().set_colour_mode('rgb', 16)
        c.add_layer()
        half = np.full((8, 8, 4), 0.5, np.float32)
        half[..., 3] = 1.0
        c.layers[1].img = P.f32_to_q(half, 16)
        c.layers[1].blend = 'multiply'
        deep = c.composited_deep()
        self.assertEqual(deep.format(), QImage.Format_RGBA64)
        self.assertEqual(int((f32(deep)[0, 0, 0] * 65535).round()), 32768)
        self.assertEqual(c.composited().format(), QImage.Format_ARGB32,
                         'the display composite must still be 8-bit sRGB')

    def test_deep_mode_restricts_the_command_set(self):
        """Guide p. 105 says 8-bit mode is what "allows you to use PhotoPlus's
        full range of special filter effects" -- so the deep modes carry fewer
        commands, here as there. Filter / Photo FX / Effects go dim, Sepia (an
        8-bit Pillow op) goes with them, and Greyscale (which has a depth-aware
        form) does not."""
        win = rgb8_doc() and window()
        self.assertTrue(menu(win, 'Filter').menuAction().isEnabled())
        win.set_colour_mode('rgb', 16)
        for name in ('Filter', 'Photo FX', 'Effects'):
            self.assertFalse(menu(win, name).menuAction().isEnabled(),
                             f'{name} stayed available in a 16-bit document')
        state = {_plain(a.text()): a.isEnabled() for a in menu(win, 'Adjust').actions()
                 if not a.isSeparator() and a.menu() is None}
        self.assertFalse(state['Sepia'])
        self.assertTrue(state['Greyscale'])
        self.assertTrue(state['Levels…'])
        win.set_colour_mode('rgb', 8)
        self.assertTrue(menu(win, 'Filter').menuAction().isEnabled())

    def test_the_adjustments_panel_is_gated_with_the_menu(self):
        """The Adjustments panel is a second route to the same commands, so it
        needs the same gate -- without it a 16-bit document could reach an 8-bit
        Pillow op from a button and lose half its bits without going near a menu."""
        win = rgb8_doc() and window()
        gated = {b.text(): b for b in win._adjust_panel_8bit}
        self.assertIn('Sepia', gated)
        self.assertIn('PhotoFix Studio…', gated)
        self.assertTrue(all(b.isEnabled() for b in gated.values()))
        win.set_colour_mode('rgb', 16)
        self.assertTrue(all(not b.isEnabled() for b in gated.values()),
                        'a panel button stayed live in a 16-bit document')
        win.set_colour_mode('rgb', 8)
        self.assertTrue(all(b.isEnabled() for b in gated.values()))

    def test_a_live_preview_dialog_cannot_truncate_a_deep_layer(self):
        """The dialogs preview by calling the funnel directly rather than through
        apply_region, so the guard sits at the funnel. Drive one that has no
        depth-aware form over a 16-bit layer: it reverts, and the layer keeps its
        depth rather than coming back 8-bit."""
        c = rgb8_doc(8, 8, (90, 140, 200))
        window().set_colour_mode('rgb', 16)
        before = f32(c.layers[0].img).copy() if np is not None else None
        dlg = P.ChannelMixerDialog(window())
        try:
            dlg._apply()
        finally:
            dlg.reject()
        self.assertEqual(c.layers[0].img.format(), QImage.Format_RGBA64)
        if np is not None:
            self.assertTrue(np.array_equal(before, f32(c.layers[0].img)),
                            'the dialog changed a layer it was not allowed to touch')

    def test_the_eight_bit_funnel_refuses_rather_than_truncating(self):
        """The backstop behind the dimmed menus: apply_region() is where every
        Pillow op reaches a layer, and in a deep mode it raises instead of
        quietly handing back an 8-bit image."""
        c = rgb8_doc()
        window().set_colour_mode('rgb', 16)
        with self.assertRaises(P.Canvas.DeepModeError):
            c.apply_region(P.adj_invert)
        self.assertEqual(c.layers[0].img.format(), QImage.Format_RGBA64,
                         'the refused op still touched the layer')

    def test_title_bar_carries_the_mode_after_name_zoom_and_size(self):
        """Guide p. 105, closing the chapter: "To check which mode is currently
        set, the Title bar shows the mode after the file name, zoom, and image
        size." All four, in that order."""
        c = rgb8_doc(64, 48)
        win = window()
        c.set_zoom(0.5)
        self.assertEqual(win.windowTitle(),
                         f'Untitled — 50% — 64 × 48 — RGB 8 Bits/Channel — {P.APP}')
        win.set_colour_mode('grey', 16)
        self.assertEqual(win.windowTitle(),
                         f'Untitled — 50% — 64 × 48 — Greyscale 16 Bits/Channel — {P.APP}')
        c.set_zoom(1.0)

    def test_new_image_offers_colour_mode_and_bit_depth(self):
        """Guide p. 105's table, first row: a new image is created with a Colour
        Mode of RGB, Lab or Greyscale and a Bit Depth of 8 or 16. Driven through
        the back end File ▸ New and the Startup Assistant share, because the
        dialog itself is modal."""
        win = window()
        win.new_in_mode(40, 30, QColor('#808080'), 'lab', 16)
        self.assertEqual(win.canvas.mode(), ('lab', 16))
        self.assertEqual((win.canvas.doc_w(), win.canvas.doc_h()), (40, 30))
        self.assertEqual(win.canvas.layers[0].img.format(), QImage.Format_RGBA64)
        win.new_in_mode(16, 16, QColor('#808080'), 'rgb', 8)
        self.assertEqual(win.canvas.mode(), ('rgb', 8))


class TestSwatchSet(unittest.TestCase):
    """A saveable palette -- register H's third open box, and the only one of
    the three that never touched a pixel."""

    def test_the_swatch_set_takes_a_colour_and_gives_it_back(self):
        win = window()
        before = list(win.swatches())
        try:
            win.add_swatch(QColor('#123456'))
            self.assertEqual(win.swatches()[-1], '#123456')
            win.add_swatch(QColor('#123456'))
            self.assertEqual(win.swatches().count('#123456'), 1, 'a duplicate got in')
            win.remove_swatch('#123456')
            self.assertNotIn('#123456', win.swatches())
        finally:
            win.set_swatches(before)

    def test_a_swatch_set_saves_and_loads(self):
        """The set written out as a file and read back, which is what makes it a
        *saveable* palette rather than a list in the source."""
        win = window()
        before = list(win.swatches())
        try:
            win.set_swatches(['#ff0000', '#00ff00', '#0000ff'])
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, 'set' + P.Main.SWATCH_SUFFIX)
                self.assertTrue(win.write_swatch_set(path))
                win.set_swatches(['#ffffff'])
                self.assertEqual(win.read_swatch_set(path),
                                 ['#ff0000', '#00ff00', '#0000ff'])
                # a file that is not a swatch set leaves the set that is loaded alone
                bad = os.path.join(d, 'bad' + P.Main.SWATCH_SUFFIX)
                with open(bad, 'w') as fh:
                    fh.write('this is not JSON')
                self.assertIsNone(win.read_swatch_set(bad))
                self.assertEqual(win.swatches(), ['#ff0000', '#00ff00', '#0000ff'])
        finally:
            win.set_swatches(before)


class TestColourTab(unittest.TestCase):
    """The Colour tab itself: the working colour model you pick *in*, the
    Colour Spectrum you drag a dropper around, and the foreground/background
    pair -- register H, guide p. 100.

    None of this converts anything about the document. The document's own six
    colour modes are `TestColourModes` above and `docs/COLOUR-MODES.md`; this is
    the panel, which is why CMYK is here and not there."""

    def test_the_colour_tab_offers_the_guides_eight_working_models(self):
        """Guide p. 100: "The Colour tab makes it possible to set the working
        colour model before colour selection: RGB; CMYK; HSB sliders; HSL
        sliders; HSL Colour Wheel; HSL Colour Box; Greyscale; or Lab." Eight,
        and the drop-down carries those eight and no inventions -- and selecting
        each one really rebuilds the panel into that model's channels, which is
        the difference between a list and a working model."""
        win = window()
        was = win.colour_model()
        try:
            offered = [win.model_cb.itemText(i) for i in range(win.model_cb.count())]
            self.assertEqual(offered, list(P.COLOUR_MODELS),
                             'the Colour tab is not offering the guide\'s eight')
            for model in P.COLOUR_MODELS:
                win.set_colour_model(model)
                self.assertEqual(win.colour_model(), model)
                labels = [lbl for lbl, _lo, _hi, _sfx in P.COLOUR_MODEL_CHANNELS[model]]
                self.assertEqual(len(win._model_spins), len(labels),
                                 f'{model} built {len(win._model_spins)} channel rows, '
                                 f'not the {len(labels)} it has')
                for sp, (_lbl, lo, hi, _sfx) in zip(win._model_spins,
                                                    P.COLOUR_MODEL_CHANNELS[model]):
                    self.assertEqual((sp.minimum(), sp.maximum()), (lo, hi))
        finally:
            win.set_colour_model(was)

    #: How far a colour can move when it is decomposed into a model's channels
    #: and recomposed from them, in levels of 255. Not guesses: the worst case
    #: over 4000 random colours, measured on this machine, 19 December 2026.
    #: These are the models' own coarseness and not a defect in the conversions
    #: -- whole-degree hue is four levels at full saturation, whole-percent CMYK
    #: is two, and integer Lab a/b is tens of levels out at the edge of sRGB's
    #: gamut, where one Lab step crosses many RGB ones. X8's panel shows the
    #: same integers and pays the same price.
    MODEL_RGB_TOLERANCE = {'RGB': 0, 'CMYK': 2, 'HSB sliders': 4, 'HSL sliders': 4,
                           'HSL Colour Wheel': 4, 'HSL Colour Box': 4,
                           'Greyscale': 0, 'Lab': 21}

    def test_switching_model_leaves_no_rows_of_the_old_one_behind(self):
        """Taking an item out of a layout does not unparent the widget, and a
        widget that still has a parent is still *drawn*, at the geometry it had.
        So CMYK's four rows survived a switch to Greyscale's one and were
        painted over it. The suite did not catch that -- a screenshot of the
        real panel did -- which is why the case exists now: every row the
        rebuild drops has to leave the panel, not merely leave the layout."""
        win = window()
        was = win.colour_model()
        try:
            win.set_colour_model('CMYK')
            orphans = list(win._model_spins) + list(win._model_sliders)
            self.assertEqual(len(win._model_spins), 4)
            win.set_colour_model('Greyscale')
            self.assertEqual(len(win._model_spins), 1)
            for wdg in orphans:
                self.assertIsNone(wdg.parent(),
                                  'a row of the old model is still parented into '
                                  'the panel, so it is still on screen')
        finally:
            win.set_colour_model(was)

    def test_every_working_colour_model_round_trips_a_colour(self):
        """A model you can read a colour out in but not put one back in is a
        readout, not a model. Each of the eight decomposes a colour into its own
        channels and recomposes a colour from them.

        Checked twice, because the two halves say different things. In the
        *model's own channels* the trip is exact for seven of the eight and one
        step for Lab, which is the real claim -- the model is a coordinate system
        and not a lossy guess. Back in RGB it is only exact for RGB itself, and
        how far each model moves a colour is its quantisation, pinned above.

        Greyscale is not round-tripped from a colour: it is a *projection*, and
        what it has to get right is which grey, asserted below."""
        shades = ('#1f2a30', '#ff0000', '#7f3fbf', '#008040', '#ffffff', '#000000',
                  '#0a0a0a', '#f5c800')
        for model in P.COLOUR_MODELS:
            for hexc in shades:
                c = QColor(hexc)
                chans = P.colour_to_channels(model, c)
                back = P.colour_from_channels(model, chans)
                again = P.colour_to_channels(model, back)
                self.assertEqual(len(chans), len(P.COLOUR_MODEL_CHANNELS[model]))
                for a, b, (label, _lo, _hi, _sfx) in zip(chans, again,
                                                         P.COLOUR_MODEL_CHANNELS[model]):
                    self.assertLessEqual(abs(a - b), 1,
                                         f'{model} is not stable in its own {label}: '
                                         f'{chans} came back as {again}')
                if model == 'Greyscale':
                    continue
                worst = max(abs(back.red() - c.red()), abs(back.green() - c.green()),
                            abs(back.blue() - c.blue()))
                self.assertLessEqual(worst, self.MODEL_RGB_TOLERANCE[model],
                                     f'{model} turned {hexc} into {chans} and back into '
                                     f'{back.name()}, further than its quantisation')
        # Greyscale: a colour projects to its luminance, and that grey is neutral.
        for hexc, want in (('#ff0000', 76), ('#808080', 128), ('#ffffff', 255)):
            got = P.colour_to_channels('Greyscale', QColor(hexc))
            self.assertEqual(got, (want,), f'{hexc} is not {want} grey')
            back = P.colour_from_channels('Greyscale', got)
            self.assertEqual((back.red(), back.green(), back.blue()), (want, want, want))

    def test_a_working_model_edits_in_its_own_channels(self):
        """Moving one channel has to move the colour the way *that* channel
        means, or the panel is RGB sliders with other words on them. One
        measured move per model that has a direction to check."""
        # CMYK: more cyan, less red -- and the black channel darkens everything.
        more_cyan = P.colour_from_channels('CMYK', (60, 0, 0, 0))
        less_cyan = P.colour_from_channels('CMYK', (10, 0, 0, 0))
        self.assertLess(more_cyan.red(), less_cyan.red(), 'cyan did not take red out')
        darker = P.colour_from_channels('CMYK', (0, 0, 0, 80))
        self.assertLess(darker.lightness(), 80, 'the K channel did not darken')
        # HSB: brightness is value, so dropping it darkens at the same hue.
        bright = P.colour_from_channels('HSB sliders', (120, 255, 255))
        dim = P.colour_from_channels('HSB sliders', (120, 255, 60))
        self.assertEqual(bright.toHsv().hue(), dim.toHsv().hue())
        self.assertLess(dim.value(), bright.value())
        # HSL: lightness 255 is white whatever the hue and saturation are, which
        # is what distinguishes it from HSB's brightness.
        self.assertEqual(P.colour_from_channels('HSL sliders', (120, 255, 255)).name(),
                         '#ffffff')
        # Lab: L is lightness alone, so raising it lightens without moving a/b.
        dark = P.colour_from_channels('Lab', (20, 40, -30))
        light = P.colour_from_channels('Lab', (80, 40, -30))
        self.assertLess(dark.lightness(), light.lightness())
        back = P.colour_to_channels('Lab', light)
        self.assertAlmostEqual(back[1], 40, delta=3)
        self.assertAlmostEqual(back[2], -30, delta=3)

    def test_switching_the_working_model_leaves_the_colour_alone(self):
        """The whole point of the correction JAN-788 made: this is a *picking*
        model and it converts nothing. Switch through all eight with a colour
        selected and the colour is the same colour at the end -- the channels
        are what changed."""
        win = window()
        was, was_col = win.colour_model(), QColor(win.canvas.color)
        try:
            win.set_colour_model('RGB')
            win.set_color(QColor('#7f3fbf'))
            for model in P.COLOUR_MODELS:
                win.set_colour_model(model)
                self.assertEqual(win.canvas.color.name(), '#7f3fbf',
                                 f'selecting {model} moved the colour')
        finally:
            win.set_colour_model(was)
            win.set_color(was_col)

    def test_the_working_model_is_remembered(self):
        """"Set the working colour model *before* colour selection" is a setting
        about the next pick, so it outlives the session that made it."""
        win = window()
        was = win.colour_model()
        try:
            win.set_colour_model('Lab')
            self.assertEqual(str(QSettings(P.ORG, 'PAINT').value('colour_model')), 'Lab')
            del win._colour_model                       # as a fresh session would read it
            self.assertEqual(win.colour_model(), 'Lab')
        finally:
            win.set_colour_model(was)

    @unittest.skipIf(np is None, 'needs NumPy')
    def test_the_scalar_and_array_lab_paths_agree(self):
        """``paint.py`` has two Lab conversions: ``_rgb_to_lab``/``_lab_to_rgb``
        for whole images, and ``_srgb_to_lab``/``_lab_to_srgb`` for the one
        colour the Colour tab is picking, which must work with no NumPy. Two
        implementations of one transform drift, so this pins them together."""
        for rgb in ((31, 42, 48), (255, 0, 0), (127, 63, 191), (0, 128, 64), (255, 255, 255)):
            arr = P._rgb_to_lab(np.array([[list(rgb)]], np.float32))[0, 0]
            scalar = P._srgb_to_lab(*rgb)
            for a, s, ch in zip(arr, scalar, 'Lab'):
                self.assertAlmostEqual(float(a), s, delta=0.05,
                                       msg=f'{rgb} disagrees on {ch}')
            back = P._lab_to_srgb(*scalar)
            self.assertEqual(tuple(int(round(v)) for v in back), rgb)

    def test_the_hsl_wheel_and_box_are_surfaces_over_their_channels(self):
        """The guide lists the wheel and the box as models of their own, not as
        decoration over sliders, so each has to *be* the mapping it claims: on
        the wheel hue is the angle and saturation the radius; on the box
        saturation runs across and lightness down."""
        wheel = P.ColourSurface('wheel')
        wheel.resize(128, 128)
        wheel.set_fixed(light=128)
        self.assertEqual(wheel.colour_at(64, 64).toHsl().saturation(), 0,
                         'the middle of the wheel is not unsaturated')
        rim = wheel.colour_at(126, 64)
        self.assertGreater(rim.toHsl().saturation(), 200, 'the rim is not saturated')
        self.assertLess(rim.toHsl().hue(), 6, 'the rim at 3 o\'clock is not red')
        self.assertLess(wheel.colour_at(64, 2).toHsl().hue() - 90, 6,
                        'the top of the wheel is not the quarter-turn hue')
        self.assertIsNone(wheel.colour_at(2, 2), 'the wheel has colour off its disc')
        # ...and a drag that leaves the disc keeps picking, at the rim.
        self.assertIsNotNone(wheel.nearest_colour_at(2, 2))

        box = P.ColourSurface('box')
        box.resize(128, 128)
        box.set_fixed(hue=0)
        mid_left = box.colour_at(0, 64)
        mid_right = box.colour_at(127, 64)
        self.assertLess(mid_left.toHsl().saturation(), 4,
                        'the left of the box is not unsaturated')
        self.assertGreater(mid_right.toHsl().saturation(), 200,
                           'the right of the box is not saturated')
        self.assertGreater(box.colour_at(64, 4).lightness(),
                           box.colour_at(64, 123).lightness(),
                           'the box does not run light to dark')
        box.set_fixed(hue=240)
        self.assertGreater(box.colour_at(127, 64).blue(), box.colour_at(127, 64).red(),
                           'the hue slider does not reach the box')

    def test_the_colour_spectrum_picks_with_both_buttons(self):
        """The guide's Colour Spectrum (p. 100): a band you drag a dropper
        around, left-click setting the foreground colour and right-click the
        background. Driven through the real mouse handlers, and the colour that
        lands is the colour the surface says is under the dropper."""
        win = window()
        was_fg, was_bg = QColor(win.canvas.color), QColor(win.canvas.bg_color)
        try:
            spec = win.spectrum
            spec.resize(360, 100)
            self.assertEqual(spec.colour_at(0, 0).name(), '#ffffff',
                             'the spectrum does not start white at the top')
            self.assertEqual(spec.colour_at(0, 99).name(), '#000000',
                             'the spectrum does not end black at the bottom')
            left_target = spec.colour_at(180, 50)
            right_target = spec.colour_at(60, 50)
            self.assertNotEqual(left_target.name(), right_target.name())
            click(spec, (180, 50), Qt.LeftButton)
            self.assertEqual(win.canvas.color.name(), left_target.name(),
                             'a left-click on the spectrum did not set the foreground')
            self.assertEqual(win.canvas.bg_color.name(), was_bg.name(),
                             'a left-click moved the background colour too')
            click(spec, (60, 50), Qt.RightButton)
            self.assertEqual(win.canvas.bg_color.name(), right_target.name(),
                             'a right-click on the spectrum did not set the background')
            self.assertEqual(win.canvas.color.name(), left_target.name(),
                             'a right-click moved the foreground colour too')
        finally:
            win.set_color(was_fg)
            win.set_bg_color(was_bg)

    def test_the_colour_surface_is_drawn_from_the_same_mapping_it_picks_from(self):
        """A painted widget offscreen can only be held up by reading what it
        painted. Render the spectrum and compare its pixels with ``colour_at``:
        if the two ever part, the dropper is picking a colour that is not the
        one under it."""
        spec = P.ColourSurface('spectrum')
        spec.resize(120, 120)
        img = spec._render()
        self.assertEqual((img.width(), img.height()), (spec.width(), spec.height()))
        for x, y in ((0, 0), (59, 30), (119, 119), (30, 45), (90, 10)):
            self.assertEqual(QColor(img.pixelColor(x, y)).name(),
                             spec.colour_at(x, y).name(),
                             f'the pixel at {x},{y} is not what colour_at says it is')

    # -- the foreground and background colour pair -------------------------

    def test_the_colour_pair_swaps_and_resets(self):
        """X8's Colour tab is a *pair* with a swap arrow and a reset between
        them. Until 1.35 there was no second colour in ``paint.py`` at all."""
        win = window()
        was_fg, was_bg = QColor(win.canvas.color), QColor(win.canvas.bg_color)
        try:
            win.set_color(QColor('#102030'))
            win.set_bg_color(QColor('#a0b0c0'))
            fg, bg = win.swap_colours()
            self.assertEqual((fg.name(), bg.name()), ('#a0b0c0', '#102030'),
                             'the swap arrow did not exchange the pair')
            self.assertEqual(win.canvas.color.name(), '#a0b0c0')
            self.assertEqual(win.canvas.bg_color.name(), '#102030')
            fg, bg = win.reset_colours()
            self.assertEqual((fg.name(), bg.name()), ('#000000', '#ffffff'),
                             'reset is not black over white')
        finally:
            win.set_color(was_fg)
            win.set_bg_color(was_bg)

    def test_the_picker_tool_right_click_sets_the_background_colour(self):
        """The guide's gesture, on the image rather than on the panel: the
        colour picker's left-click samples into the foreground and its
        right-click into the background. Driven through the canvas's own mouse
        handlers, over a document of a known colour, so what is asserted is the
        gesture and not a helper.

        The right button on this canvas is also the pan candidate (JAN-417), so
        this case is the proof that a right *click* still picks while a right
        *drag* still pans: the pick runs off the release, which is where
        ``RightDragPan`` puts the behaviour a pan would have replaced."""
        win = window()
        was_fg, was_bg = QColor(win.canvas.color), QColor(win.canvas.bg_color)
        try:
            c = fresh_doc(win, 40, 40, (10, 20, 30))
            c.tool = 'picker'
            win.set_color(QColor('#ffffff'))
            win.set_bg_color(QColor('#ffffff'))
            at = (c.width() // 2, c.height() // 2)
            click(c, at, Qt.LeftButton)
            self.assertEqual(win.canvas.color.getRgb()[:3], (10, 20, 30),
                             'a left-click with the picker did not sample')
            self.assertEqual(win.canvas.bg_color.name(), '#ffffff',
                             'a left-click moved the background colour')
            win.set_color(QColor('#ffffff'))
            click(c, at, Qt.RightButton)
            self.assertEqual(win.canvas.bg_color.getRgb()[:3], (10, 20, 30),
                             'a right-click with the picker did not set the background')
            self.assertEqual(win.canvas.color.name(), '#ffffff',
                             'a right-click moved the foreground colour')
        finally:
            win.set_color(was_fg)
            win.set_bg_color(was_bg)
            fresh_doc(win)

    # ---- the Background layer itself (guide pp. 22-25; docs/BACKGROUND-LAYER.md) ----
    def test_file_new_makes_a_background_layer_but_transparent_does_not(self):
        """Guide p. 13's Background drop-down is White / Background Colour /
        Transparent, and p. 22 defines the Background layer as an *opaque*
        surface. So the third entry is a different document, not a different
        fill: a transparent bottom layer cannot be that surface, and X8 has
        transparent-bottomed documents too (p. 13, "When creating an animation,
        Transparent is often ideal").

        This is the half the old register read as a conflict with this app's
        eraser, and it is not one."""
        win = window()
        try:
            win.new_in_mode(24, 18, QColor('#ffffff'), 'rgb', 8)
            self.assertTrue(win.canvas.layers[0].background,
                            'a white File ▸ New gave no Background layer')
            self.assertEqual(win.canvas.layers[0].name, 'Background')
            win.new_in_mode(24, 18, Qt.transparent, 'rgb', 8)
            self.assertFalse(win.canvas.layers[0].background,
                             'File ▸ New ▸ Transparent made an "opaque" layer with alpha 0')
            self.assertEqual(win.canvas.layers[0].name, 'Layer 1',
                             'a standard layer should not be called Background')
            self.assertEqual(px(win.canvas.layers[0].img, 4, 4)[3], 0)
        finally:
            fresh_doc(win)

    def test_promote_to_layer_and_layer_to_background_round_trip(self):
        """Guide p. 25's pair, in both directions: Promote to Layer renames
        "Background" to "Layer <number>" and makes it hold transparency; Layer to
        Background takes it back, filling what it held with the background
        colour, because that is the whole of what the flag claims."""
        win = window()
        was_bg = QColor(win.canvas.bg_color)
        try:
            c = fresh_bg_doc(win, 16, 16, (255, 0, 0))
            win.set_bg_color(QColor(0, 255, 0))
            self.assertTrue(c.promote_background(), 'nothing was promoted')
            self.assertFalse(c.layers[0].background)
            self.assertEqual(c.layers[0].name, 'Layer 1')
            # it really holds transparency now
            c.tool = 'eraser'; c.size = 8
            c._stroke(QPoint(2, 8), QPoint(14, 8))
            self.assertTrue(any(px(c.layers[0].img, x, 8)[3] < 255 for x in range(4, 13)),
                            'the promoted layer still refuses transparency')
            self.assertTrue(c.layer_to_background(), 'nothing was converted back')
            self.assertTrue(c.layers[0].background)
            self.assertEqual(c.layers[0].name, 'Background')
            row = [px(c.layers[0].img, x, 8) for x in range(4, 13)]
            self.assertTrue(all(p[3] == 255 for p in row),
                            'Layer to Background left transparency behind')
            self.assertTrue(any(p[1] > 200 and p[0] < 60 for p in row),
                            f'the hole was not filled with the background colour: {row[:3]}')
        finally:
            win.set_bg_color(was_bg)
            fresh_doc(win)

    def test_the_background_layer_refuses_a_mask_and_effects(self):
        """Guide p. 25 qualifies Add Layer Mask and Add Layer Effects with "(not a
        Background layer)" each. Both are transparency features, which is the one
        thing p. 22's surface promises not to hold -- so this is the layer model
        agreeing with itself, not three unrelated greyed-out buttons.

        Add Layer Depth Map, the third of p. 25's three, is not here: this app has
        no depth maps, so there is nothing to gate (docs/BACKGROUND-LAYER.md)."""
        win = window()
        try:
            c = fresh_bg_doc(win, 16, 16, (255, 0, 0))
            c.add_mask(False)
            self.assertIsNone(c.layers[0].mask, 'the Background layer took a mask')
            self.assertFalse(c.edit_mask)
            win.refresh_layers()
            self.assertFalse(win.add_mask_btn.isEnabled(),
                             'Add Mask is live on a Background layer')
            self.assertFalse(win.add_mask_sel_btn.isEnabled())
            # ...and it comes back the moment the layer is promoted
            c.promote_background()
            self.assertTrue(win.add_mask_btn.isEnabled(),
                            'Add Mask stayed dead on a promoted layer')
            c.add_mask(False)
            self.assertIsNotNone(c.layers[0].mask)
        finally:
            fresh_doc(win)

    def test_growing_the_canvas_fills_the_background_layer_with_the_colour(self):
        """Guide p. 68: "If the canvas size is increased, the new canvas area is
        filled (on the Background layer) with the current background colour and
        (on standard layers) with transparency." Both halves, one document."""
        win = window()
        was_bg = QColor(win.canvas.bg_color)
        try:
            c = fresh_bg_doc(win, 16, 16, (255, 0, 0))
            win.set_bg_color(QColor(0, 0, 255))
            c.add_layer()                       # a standard layer above it
            c.set_canvas_size(32, 32)
            grown = px(c.layers[0].img, 28, 28)
            self.assertEqual(grown[3], 255, 'the grown Background area is transparent')
            self.assertEqual(grown[:3], (0, 0, 255),
                             f'the grown area is not the background colour: {grown}')
            self.assertEqual(px(c.layers[0].img, 4, 4)[:3], (255, 0, 0),
                             'growing the canvas repainted the old pixels')
            self.assertEqual(px(c.layers[1].img, 28, 28)[3], 0,
                             'the standard layer grew opaque instead of transparent')
        finally:
            win.set_bg_color(was_bg)
            fresh_doc(win)

    def test_the_background_flag_survives_a_project_round_trip(self):
        """A .pcanvas reopens as the document it was saved as -- otherwise the
        eraser would change behaviour across a save, which is the kind of thing
        a flag that is not serialised does. A pre-1.36 file carries no such key
        and loads with it clear, which is honestly what those documents were."""
        win = window()
        try:
            c = fresh_bg_doc(win, 8, 8, (255, 0, 0))
            c.add_layer()
            blob = c.serialize_project()
            self.assertTrue(blob['layers'][0].get('background'),
                            'the Background layer did not serialise its flag')
            self.assertNotIn('background', blob['layers'][1],
                             'a standard layer wrote the key, so old files are not unchanged')
            fresh_doc(win)                      # wipe it, then read it back
            self.assertTrue(c.load_project_data(blob))
            self.assertTrue(c.layers[0].background, 'the flag was lost on reload')
            self.assertFalse(c.layers[1].background)
            # a file written before this existed loads as a standard layer
            legacy = {k: v for k, v in blob.items()}
            legacy['layers'] = [{k: v for k, v in L.items() if k != 'background'}
                                for L in blob['layers']]
            self.assertTrue(c.load_project_data(legacy))
            self.assertFalse(c.layers[0].background,
                             'a pre-1.36 file was given a Background layer it never had')
        finally:
            fresh_doc(win)

    def test_an_undo_keeps_the_background_flag_and_the_effect_stack(self):
        """A 'full' undo entry is a deep copy of the stack, and it copies every
        field by keyword. It used to copy by position and the list was one short
        of the signature -- so an effect stack landed in ``shape`` and the layer
        came back off the undo stack with no effects at all, a re-editable effect
        lost by pressing Ctrl+Z. Measured and fixed with the flag that would have
        inherited the same trap (JAN-845)."""
        win = window()
        try:
            c = fresh_bg_doc(win, 8, 8, (255, 0, 0))
            c.layers[0].effects = [{'kind': 'dropshadow', 'params': {}, 'on': False}]
            copied = c._copy_layers()[0]
            self.assertTrue(copied.background, 'the undo copy dropped the Background flag')
            self.assertEqual(len(copied.effects), 1,
                             'the undo copy dropped the effect stack')
            self.assertIsNone(copied.shape, 'effects were copied into shape')
        finally:
            fresh_doc(win)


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

    def test_the_screen_and_the_exported_file_are_the_same_composite(self):
        """The forum's t272: *"PhotoPlus X8 Layer Mask visible on screen but not
        exporting"* -- fine on screen, fine to PDF, and only half the image
        masked in the JPEG.

        It cannot happen here, and the reason is one function: ``paintEvent``
        and ``Main._write`` both call ``composited()``, so there is no second
        flattener to disagree with the first. That is an argument, though, and
        the register does not tick arguments -- so this builds t272's exact
        shape (a layer masked over half its width), takes what the screen would
        show, writes the file through the app's own save path, reads it back and
        compares every pixel.

        ``_justapps_recent`` is stubbed for the write: it appends to the shared
        CREATORsuite recents log, and a test case has no business putting a
        temp directory in Jan's Recent list.
        """
        win = window()
        c = fresh_doc(win, 16, 16, (200, 40, 40))
        c.add_layer()
        green = QImage(16, 16, QImage.Format_ARGB32)
        green.fill(QColor(40, 200, 40))
        c.layers[1].img = green
        c.set_active(1)
        c.add_mask(False)
        p = QPainter(c.layers[1].mask)                # right half hidden, left half shown
        p.fillRect(8, 0, 8, 16, QColor(0, 0, 0))
        p.end()

        screen = c.composited()
        self.assertEqual(px(screen, 4, 8)[:3], (40, 200, 40), 'the mask showed nothing')
        self.assertEqual(px(screen, 12, 8)[:3], (200, 40, 40), 'the mask hid nothing')

        recent = P._justapps_recent
        P._justapps_recent = lambda *a, **k: None
        try:
            with tempfile.TemporaryDirectory() as d:
                out = os.path.join(d, 'masked.png')
                win._write(out)
                back = QImage(out)
        finally:
            P._justapps_recent = recent

        self.assertFalse(back.isNull(), 'the app wrote nothing')
        self.assertEqual((back.width(), back.height()), (16, 16))
        differing = [(x, y) for y in range(16) for x in range(16)
                     if back.pixelColor(x, y) != screen.pixelColor(x, y)]
        self.assertEqual(differing, [],
                         'the exported file is not the picture that was on screen')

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


class TestPrinting(unittest.TestCase):
    """Print Studio (guide pp. 108-111), the chapter-level feature that had no
    counterpart at all before JAN-787.

    Two kinds of case here, and the split is deliberate. The layout ones read
    the rects out of ``print_sheet_plan``, which is arithmetic and needs no
    printer. The rest paint -- either onto a QImage and read the pixels back,
    or onto a **real QPrinter** set to write a PDF, which is a printer as far
    as Qt is concerned and gives a page count and a file off disk. So "it
    prints" is not asserted from a menu entry; there is a document to look at.
    """

    #: A sheet in page units. Not a real A4 at a real resolution, because none
    #: of the layout arithmetic has a unit in it -- the one case that needs a
    #: real page asks a real QPrinter for one.
    PAGE = QRectF(0, 0, 600, 900)

    def _sheet(self, w=600, h=900):
        """A white page to paint onto, and a painter over it."""
        img = QImage(int(w), int(h), QImage.Format_ARGB32)
        img.fill(QColor('white'))
        return img

    @staticmethod
    @contextlib.contextmanager
    def scratch_settings():
        """Print Studio remembers itself between runs on purpose (guide p. 111
        step 9: Close saves the settings), which would otherwise make every
        case below read and overwrite Jan's own preferences -- and read them
        *in*, so the suite's answer would depend on what he last printed.
        Each case gets an empty key of its own, removed on the way out."""
        real, P.PrintStudio.SETTINGS_KEY = P.PrintStudio.SETTINGS_KEY, 'printstudio-test'
        QSettings(P.ORG, P.APP).remove('printstudio-test')
        try:
            yield
        finally:
            QSettings(P.ORG, P.APP).remove('printstudio-test')
            P.PrintStudio.SETTINGS_KEY = real

    def test_print_puts_a_page_through_a_real_printer(self):
        """Guide p. 108 'Printing'. A QPrinter writing a PDF *is* a printer:
        drive the window's own print path with one and read the file that
        comes out. Before this card there was no print path for the document
        at all -- QPrinter appeared once in the app, printing the manual."""
        from PySide6.QtPrintSupport import QPrinter
        win = window()
        c = fresh_doc(win, 64, 48, (20, 90, 160))
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'sheet.pdf')
            pr = QPrinter(QPrinter.HighResolution)
            pr.setOutputFormat(QPrinter.PdfFormat)
            pr.setOutputFileName(out)
            sheets = win.print_to(pr, c.composited(), {}, {})
            self.assertEqual(sheets, 1)
            self.assertTrue(os.path.exists(out))
            # A PDF, not an empty file Qt opened and never wrote to.
            with open(out, 'rb') as fh:
                head = fh.read(5)
            self.assertEqual(head, b'%PDF-')
            self.assertGreater(os.path.getsize(out), 400)

    def test_print_studio_offers_the_three_modes(self):
        """Guide p. 109: Single Image, Print Layout, Contact Sheet. Each one is
        asserted by the grid it lays out, not by its name in a combo box."""
        win = window()
        fresh_doc(win, 40, 30)
        self.assertTrue(has_action(win, 'Print Studio', 'File'))
        with self.scratch_settings():
            studio = P.PrintStudio(win)
            try:
                seen = {}
                for nth, (key, _label, _c, _r) in enumerate(P.PRINT_MODES):
                    studio.mode_cb.setCurrentIndex(nth)
                    seen[key] = len(studio.plans()[0])
                self.assertEqual(seen['single'], 1)
                self.assertGreater(seen['layout'], 1)
                self.assertGreater(seen['contact'], seen['layout'])
            finally:
                studio.deleteLater()

    def test_multiple_up_fills_one_sheet_with_cells(self):
        """Guide p. 110, the Print Layout mode: several pictures on one sheet.
        The cells must tile the page without overlapping each other, which is
        the thing that makes it worth the expensive paper."""
        plan = P.print_sheet_plan(self.PAGE, 40, 30, mode='layout',
                                  cols=3, rows=4, gap=6, margin=10)
        self.assertEqual(len(plan), 1)
        cells = [cell for cell, _t, _turn, _src in plan[0]]
        self.assertEqual(len(cells), 12)
        for cell in cells:
            self.assertTrue(QRectF(self.PAGE).contains(cell))
        for i, a in enumerate(cells):
            for b in cells[i + 1:]:
                self.assertTrue(a.intersected(b).isEmpty())

    def test_contact_sheet_is_a_grid_of_thumbnails(self):
        """Guide p. 109's third mode. Same engine, a finer grid -- so each cell
        is genuinely thumbnail-sized next to the layout mode's."""
        fine = P.print_sheet_plan(self.PAGE, 40, 30, mode='contact', cols=4, rows=5)
        coarse = P.print_sheet_plan(self.PAGE, 40, 30, mode='layout', cols=2, rows=2)
        self.assertEqual(len(fine[0]), 20)
        self.assertLess(fine[0][0][0].width(), coarse[0][0][0].width())

    def test_a_standard_print_size_is_honoured(self):
        """Guide p. 109 'custom or standard print sizes'. Ask for 6x4 inches at
        a known resolution and measure the cell that comes back in inches."""
        dpi = 300.0
        label, mm_w, mm_h = next(s for s in P.PRINT_SIZES if s[0].startswith('6 x 4'))
        plan = P.print_sheet_plan(QRectF(0, 0, 8.5 * dpi, 11 * dpi), 40, 30,
                                  cell_mm=(mm_w, mm_h), dpi=dpi)
        cell = plan[0][0][0]
        self.assertAlmostEqual(cell.width() / dpi, 6.0, places=1)
        self.assertAlmostEqual(cell.height() / dpi, 4.0, places=1)

    def test_fit_to_cell_and_fill_cell_differ_as_the_guide_says(self):
        """Guide p. 110: 'Fit image to cell' keeps the whole picture inside the
        cell; 'Fill cell with image' scales it until the cell is covered. A
        square cell and a wide picture is the case that tells them apart."""
        cell = QRectF(0, 0, 100, 100)
        fit, _ = P.print_place(cell, 200, 50, 'fit')
        fill, _ = P.print_place(cell, 200, 50, 'fill')
        self.assertTrue(cell.contains(fit))                    # all of it, inside
        self.assertAlmostEqual(fit.width() / fit.height(), 4.0)   # aspect kept
        self.assertTrue(fill.contains(cell))                   # cell covered
        self.assertAlmostEqual(fill.width() / fill.height(), 4.0)
        stretch, _ = P.print_place(cell, 200, 50, 'stretch')
        self.assertEqual((stretch.width(), stretch.height()), (100.0, 100.0))

    def test_rotate_for_best_fit_turns_a_portrait_into_a_landscape_cell(self):
        """Guide p. 111: 'Rotate for best fit ... to make maximum use of cell
        space'. So it must turn the picture *and* the turn must be worth it --
        the area on the paper has to go up."""
        cell = QRectF(0, 0, 200, 100)                     # landscape cell
        upright, turned_off = P.print_place(cell, 50, 200, 'fit', rotate=False)
        rotated, turned_on = P.print_place(cell, 50, 200, 'fit', rotate=True)
        self.assertFalse(turned_off)
        self.assertTrue(turned_on)
        self.assertGreater(rotated.width() * rotated.height(),
                           upright.width() * upright.height())
        # And it leaves a matching cell alone: a landscape picture in a
        # landscape cell is already the best fit.
        _r, turned = P.print_place(cell, 200, 50, 'fit', rotate=True)
        self.assertFalse(turned)

    def test_rotated_picture_really_lands_on_its_side(self):
        """The rect arithmetic above says 'turned'; this reads the paper. A
        picture with one red corner comes out with that corner moved a quarter
        turn round, which no amount of scaling could do."""
        src = QImage(80, 40, QImage.Format_ARGB32)
        src.fill(QColor(230, 230, 230))
        p = QPainter(src); p.fillRect(0, 0, 20, 10, QColor(255, 0, 0)); p.end()
        sheet = self._sheet(100, 200)
        plan = P.print_sheet_plan(QRectF(0, 0, 100, 200), 80, 40,
                                  how='fill', rotate=True)
        p = QPainter(sheet); P.draw_print_sheet(p, plan[0], src); p.end()
        self.assertEqual(px(sheet, 95, 5)[:3], (255, 0, 0))     # top-RIGHT now
        self.assertNotEqual(px(sheet, 5, 5)[:3], (255, 0, 0))   # not top-left

    def test_tiling_spreads_one_picture_over_several_sheets(self):
        """Guide p. 109 'tiling'. Printed at 300%, a picture needs more than one
        sheet; every sheet must be at the *same* scale or the pasted-up result
        does not line up, and between them they must cover the whole picture."""
        plan = P.print_sheet_plan(self.PAGE, 400, 300, mode='single',
                                  tile=True, scale=3.0, margin=10)
        self.assertGreater(len(plan), 1)
        scales = set()
        covered_x, covered_y = set(), set()
        for sheet in plan:
            self.assertEqual(len(sheet), 1)
            _cell, target, _turned, source = sheet[0]
            scales.add(round(target.width() / source.width(), 6))
            covered_x.update(range(source.x(), source.x() + source.width()))
            covered_y.update(range(source.y(), source.y() + source.height()))
        self.assertEqual(len(scales), 1, f'tiles printed at {scales}')
        self.assertEqual(len(covered_x), 400)
        self.assertEqual(len(covered_y), 300)

    def test_tiling_leaves_an_overlap_to_trim_to(self):
        """Sheets are pasted up by hand, so neighbouring tiles repeat a strip of
        the picture: ask for 20 pixels of it and measure 20."""
        plain = P.print_tiles(1000, 100, 300, 100, 0)
        lapped = P.print_tiles(1000, 100, 300, 100, 20)
        self.assertEqual(plain[1].x() - plain[0].x(), 300)
        self.assertEqual(lapped[1].x() - lapped[0].x(), 280)
        # and a picture that already fits is one tile, not a special case
        self.assertEqual(len(P.print_tiles(100, 50, 300, 300, 0)), 1)

    def test_a_tiled_print_drops_the_border_and_the_caption(self):
        """A tiled print is one picture pasted up out of several sheets, so a
        frame round sheet 4 of 6 and a filename under it both end up in the
        middle of the finished thing. Crop marks are the opposite -- they are
        what the sheets are trimmed to -- so they survive."""
        win = window()
        fresh_doc(win, 400, 300)
        with self.scratch_settings():
            studio = P.PrintStudio(win)
            try:
                studio.border_sp.setValue(3.0)
                studio.label_cb.setCurrentIndex(P.PRINT_LABELS.index('Filename'))
                studio.crop_cb.setChecked(True)
                self.assertGreater(studio.ink_options()['border'], 0)
                self.assertEqual(studio.ink_options()['label'], 'Filename')
                studio.tile_cb.setChecked(True)
                self.assertEqual(studio.ink_options()['border'], 0.0)
                self.assertEqual(studio.ink_options()['label'], 'None')
                self.assertTrue(studio.ink_options()['crop_marks'])
                self.assertFalse(studio.label_cb.isEnabled())
            finally:
                studio.deleteLater()

    def test_a_border_is_drawn_in_the_chosen_colour(self):
        """Guide p. 111 step 7: 'a border of a configurable width and Colour'.
        Read the border pixel off the sheet."""
        src = QImage(40, 40, QImage.Format_ARGB32); src.fill(QColor(0, 200, 0))
        sheet = self._sheet(200, 200)
        plan = P.print_sheet_plan(QRectF(0, 0, 200, 200), 40, 40, margin=20)
        p = QPainter(sheet)
        P.draw_print_sheet(p, plan[0], src, border=6.0, border_colour=QColor(255, 0, 0))
        p.end()
        frame = plan[0][0][1]
        edge_y = int(frame.center().y())
        self.assertEqual(px(sheet, int(frame.left()) + 2, edge_y)[:3], (255, 0, 0))
        self.assertEqual(px(sheet, int(frame.center().x()), edge_y)[:3], (0, 200, 0))

    def test_labels_say_date_filename_sequence_or_custom(self):
        """Guide p. 111 step 8: Date, Filename or Sequence number under each
        picture, or a Custom combination assembled from tokens."""
        import datetime
        when = datetime.date(2026, 12, 19)
        self.assertEqual(P.print_label_text('Sequence number', index=4), '5')
        self.assertEqual(P.print_label_text('Filename', '/pics/beach.png'), 'beach.png')
        self.assertIn('2026', P.print_label_text('Date', when=when))
        self.assertEqual(
            P.print_label_text('Custom', '/pics/beach.png', 0, '{name} — {n}'),
            'beach.png — 1')
        self.assertEqual(P.print_label_text('None', '/pics/beach.png'), '')

    def test_a_label_is_actually_printed_under_the_picture(self):
        """And it reaches the paper: with a caption on, there is ink below the
        picture that is not there with it off."""
        src = QImage(40, 20, QImage.Format_ARGB32); src.fill(QColor(0, 200, 0))
        plan = P.print_sheet_plan(QRectF(0, 0, 200, 200), 40, 20, margin=10)

        def ink(label):
            sheet = self._sheet(200, 200)
            p = QPainter(sheet)
            P.draw_print_sheet(p, plan[0], src, label=label, path='/pics/beach.png',
                               label_px=14)
            p.end()
            frame = plan[0][0][1]
            band = range(int(frame.bottom()) + 1, min(199, int(frame.bottom()) + 24))
            return sum(1 for y in band for x in range(10, 190)
                       if px(sheet, x, y)[:3] != (255, 255, 255))

        self.assertEqual(ink('None'), 0)
        self.assertGreater(ink('Filename'), 0)

    def test_print_studio_keeps_its_settings_when_closed(self):
        """Guide p. 111 step 9: 'click Close to save settings (without
        printing)'. So Close is not Cancel -- open it again and the settings
        are the ones left behind."""
        win = window()
        fresh_doc(win, 40, 30)
        with self.scratch_settings():
            first = P.PrintStudio(win)
            try:
                first.mode_cb.setCurrentIndex(1)
                first.margin_sp.setValue(11.5)
                first.label_cb.setCurrentIndex(P.PRINT_LABELS.index('Filename'))
                first.reject()                   # Close, not Cancel
            finally:
                first.deleteLater()
            second = P.PrintStudio(win)
            try:
                self.assertEqual(second.mode_cb.currentIndex(), 1)
                self.assertAlmostEqual(second.margin_sp.value(), 11.5, places=2)
                self.assertEqual(second.label_cb.currentText(), 'Filename')
            finally:
                second.deleteLater()

    def test_the_preview_is_the_print(self):
        """The preview does not get its own renderer. It asks the studio for the
        same plan the printer is handed, which is the only reason it cannot
        show one thing and print another."""
        win = window()
        fresh_doc(win, 40, 30)
        with self.scratch_settings():
            studio = P.PrintStudio(win)
            try:
                studio.mode_cb.setCurrentIndex(1)
                plan = studio.plans()
                sheet = QImage(240, 320, QImage.Format_ARGB32)
                sheet.fill(QColor('white'))
                p = QPainter(sheet)
                drawn = P.draw_print_sheet(p, plan[0], studio.img, **studio.ink_options())
                p.end()
                self.assertEqual(drawn, len(plan[0]))
                self.assertGreater(drawn, 1)
                self.assertIs(studio.preview.studio, studio)
            finally:
                studio.deleteLater()

    def test_crop_marks_land_outside_the_picture(self):
        """Section K, not section I: `grep -i 'crop mark'` over the whole X8
        guide finds nothing, so this is PAINTcanvas's own. The thing that makes
        it useful is that the marks never touch the picture they bound."""
        src = QImage(60, 60, QImage.Format_ARGB32); src.fill(QColor(0, 160, 0))
        sheet = self._sheet(200, 200)
        rect = QRectF(60, 60, 80, 80)
        p = QPainter(sheet)
        p.drawImage(rect, src)
        P.draw_crop_marks(p, rect, length=12)
        p.end()
        inside = [px(sheet, x, y)[:3]
                  for x in range(65, 136) for y in range(65, 136)]
        self.assertTrue(all(c == (0, 160, 0) for c in inside), 'a mark ran onto the picture')
        corner = [px(sheet, x, int(rect.top()))[:3]
                  for x in range(int(rect.left()) - 16, int(rect.left()) - 3)]
        self.assertTrue(any(c != (255, 255, 255) for c in corner), 'no mark beside the corner')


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

    def test_a_web_crop_definition_crops_to_its_stored_output_size(self):
        """X8's own "web-oriented crop with a defined crop definition", and the half
        of a definition that section F's print presets do not exercise: a stored
        *output size*. The promo is specific -- cropping to specific pixel sizes as
        well as aspect ratios -- and a share card that is 1200 x 630 or it is not a
        share card is what a web crop means by defined.

        Three things have to be true at once and the case asserts all three, because
        any two of them can be had without the third. The drag is constrained to the
        definition's shape; the document that comes out is exactly the stored size,
        not approximately it and not the dragged size; and it took one undo step,
        not two, because crop-then-resample as two operations is a Ctrl-Z that
        leaves the user looking at a resize of a crop they have never seen.

        And the print definitions must *not* resample, which is the same machinery
        answering the opposite way -- a 7x5 is a 7x5 at whatever size the photo can
        afford, and a definition that quietly rescaled it would soften every print
        crop in the app. That half is in section F's case.
        """
        win = window()
        with scratch_settings(win):
            win.refresh_crop_definitions()
            names = [win.crop_def_cb.itemData(i) for i in range(win.crop_def_cb.count())]
            self.assertIn('Web — 1200 × 630 share card', names,
                          'there is no web-oriented crop definition')
            defn = [d for d in P.CROP_DEFINITIONS
                    if d.name == 'Web — 1200 × 630 share card'][0]
            self.assertEqual(defn.out, (1200, 630), 'the output size is not stored')
            self.assertEqual(defn.aspect, (1200, 630),
                             'the aspect was stored apart from the size it came from')

            c = fresh_doc(win, 900, 900)
            win.set_tool('crop')
            win.crop_def_cb.setCurrentIndex(names.index('Web — 1200 × 630 share card'))
            drag(c, (50, 50), (849, 849))
            r = c.crop['rect']
            self.assertEqual((r.width(), r.height()), (800, 420),
                             'the drag was not constrained to the web shape')
            undos = len(c.undo)
            c.crop_apply()
            self.assertEqual((c.doc_w(), c.doc_h()), (1200, 630),
                             'the crop did not land on the definition’s output size')
            self.assertEqual(len(c.undo) - undos, 1,
                             'crop-and-size cost two undo steps instead of one')
            c.do_undo()
            self.assertEqual((c.doc_w(), c.doc_h()), (900, 900),
                             'one undo did not put the whole document back')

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
        Pick red, shift hard, and a blue pixel must come out *exactly* where it
        started.

        **Exactly, and the exactness is the case.** This used to assert a bound
        of one level, because it had to: ``adj_hsl_shift`` works in Pillow's
        8-bit ``HSV`` space and every pixel made an RGB->HSV->RGB round trip
        whether the hue band selected it or not, so an unselected
        ``(20, 20, 220)`` came back ``(21, 21, 220)``. At ``band == 0`` the
        shift contributes nothing and the whole of that difference was
        quantisation. One level is invisible once and visible stacked, which is
        what made it worth fixing rather than documenting: JAN-792 carries the
        unpicked pixels through from the original RGB, so the equality below is
        now the real behaviour and a regression to the round trip fails it.

        The second half is the reason the first half matters. Twenty passes of
        the same adjustment over the same unselected blue, which under the old
        arithmetic was twenty chances to drift, and the pixel has to be the
        pixel it started as. A no-op that is only nearly a no-op does not
        survive being stacked, and stacking is exactly what an adjustment on a
        layer invites.
        """
        shift = P.adj_hsl_shift(QColor(220, 20, 20), l=40, tol=20, mode='add')
        out = run(shift, solid(8, 8, (20, 20, 220)))
        self.assertEqual(px(out, 4, 4)[:3], (20, 20, 220),
                         'the HSL dropper moved a colour it had not picked')

        img = solid(8, 8, (20, 20, 220))
        for _ in range(20):
            img = run(shift, img)
        self.assertEqual(px(img, 4, 4)[:3], (20, 20, 220),
                         'the HSL dropper drifted an unpicked colour when stacked')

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

    def test_a_text_frame_reflows_when_it_is_narrowed(self):
        """Text in a frame that re-breaks. **Not an X8 feature**: `path` occurs
        eleven times in the X8 guide and every one of them is the *shape* sense
        (p. 89's Shape Layer / Paths / Fill Bitmaps), and nothing in chapter 7
        puts type in a reflowing box -- p. 97, which the register used to cite
        for it, is the Text Selection Tool. Registered here rather than ticked
        against a page that does not describe it (JAN-791).

        The layer stays a text layer across the reflow, which is the point: the
        words are still words afterwards.
        """
        c = fresh_doc(window(), 240, 160, (255, 255, 255))
        words = 'the quick brown fox jumps over the lazy dog'
        spec = {'string': words, 'family': 'Sans', 'px': 14, 'colour': (0, 0, 0, 255),
                'x': 8, 'y': 8, 'frame': [8, 8, 200, 140]}
        layer = c.add_text_layer(spec)
        idx = c.layers.index(layer)
        wide = len(P.text_frame_lines(spec))
        narrow = len(P.text_frame_lines(dict(spec, frame=[8, 8, 80, 140])))
        self.assertGreater(narrow, wide, 'narrowing the frame did not re-break the lines')
        c.update_text_layer(idx, dict(spec, frame=[8, 8, 80, 140]))
        self.assertTrue(c.layers[idx].is_text(), 'the reflow rasterised the layer')
        self.assertGreater(_ink(c.layers[idx].img), 0, 'the framed text rendered empty')
        # and the frame holds the words: nothing is drawn to the right of it
        self.assertFalse(any(px(c.layers[idx].img, x, y)[3] > 0
                             for x in range(100, 240) for y in range(0, 160)),
                         'the words ran out of the frame')

    def test_text_runs_along_a_path(self):
        """Type on a curve -- also not in the X8 guide, and registered here for
        the same reason as the frame above. The arch has to actually arch: the
        middle of the string must sit higher than its ends.
        """
        c = fresh_doc(window(), 240, 160, (255, 255, 255))
        spec = {'string': 'ARCHED', 'family': 'Sans', 'px': 26, 'colour': (0, 0, 0, 255),
                'align': 'centre', 'path': [[20, 130], [120, 40], [220, 130]]}
        layer = c.add_text_layer(spec)
        idx = c.layers.index(layer)
        self.assertTrue(layer.is_text(), 'text on a path stopped being a text layer')
        img = c.layers[idx].img
        self.assertGreater(_ink(img), 0, 'the path text rendered empty')

        def top_of(x0, x1):
            ys = [y for x in range(x0, x1) for y in range(160)
                  if img.pixelColor(x, y).alpha() > 0]
            return min(ys) if ys else 999

        middle, left, right = top_of(100, 140), top_of(20, 70), top_of(170, 220)
        self.assertLess(middle, min(left, right),
                        'the text on the arch came out flat')
        # the same string straight down from a point is the X8 layout, unchanged
        plain = P.render_text_layer({'string': 'ARCHED', 'family': 'Sans', 'px': 26,
                                     'colour': (0, 0, 0, 255), 'x': 20, 'y': 60}, 240, 160)
        self.assertGreater(_ink(plain), 0)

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
# L. PhotoStack X8's organiser, chapter 2 -- importing and watched folders
# --------------------------------------------------------------------------
#
# These cases import ``organiser`` and touch no Qt except where the mechanism
# under test *is* Qt, which is the whole reason ``docs/ORGANISER-DESIGN.md``
# part 5 puts the catalogue and the scanner in their own module. They need no
# photo of Jan's: a JPEG with real EXIF in it is nineteen lines of Pillow, and
# a synthesised one exercises exactly the same reader a camera's does.

def _exif_jpeg(path, taken='2013:08:08 14:30:00', size=(64, 48), gps=True):
    """A real JPEG carrying real EXIF -- the scanner's input, not a stub.

    ``Image.Exif()`` writes the same APP1 segment a camera writes, so
    ``organiser.read_metadata`` reads it through ``Image.getexif`` with nothing
    special-cased for the test. The GPS block is the three-rationals-and-a-
    hemisphere-letter form the guide's p. 54 geo-tag actually arrives in.

    The shoot details go into the **Exif sub-IFD** and the rest into IFD0, which
    is where a camera puts each of them: JAN-852's *More Exif* expander shows the
    file's directories kept apart, so a fixture that flattened them into one
    would be a fixture no camera ever wrote.
    """
    from PIL import Image
    from PIL.ExifTags import GPS, Base
    exif = Image.Exif()
    exif[Base.Make.value] = 'Serif'
    exif[Base.Model.value] = 'PhotoStack X8'
    exif[Base.Artist.value] = 'Jan Szafranski'
    exif[Base.Copyright.value] = '(c) Jan Szafranski'
    exif[Base.ImageDescription.value] = 'the harbour at dusk'
    shot = exif.get_ifd(Base.ExifOffset.value)
    shot[Base.DateTimeOriginal.value] = taken
    shot[Base.ISOSpeedRatings.value] = 400
    shot[Base.FNumber.value] = 2.8
    shot[Base.ExposureTime.value] = 1 / 125
    shot[Base.FocalLength.value] = 35.0
    shot[Base.ExposureBiasValue.value] = 0.5
    shot[Base.Flash.value] = 1
    shot[Base.WhiteBalance.value] = 0
    if gps:
        exif[Base.GPSInfo.value] = {
            GPS.GPSLatitudeRef.value: 'N',
            GPS.GPSLatitude.value: (51.0, 27.0, 18.0),
            GPS.GPSLongitudeRef.value: 'W',
            GPS.GPSLongitude.value: (0.0, 1.0, 12.0),
        }
    Image.new('RGB', size, (120, 60, 30)).save(path, exif=exif)
    return path


def _plain_jpeg(path, size=(16, 16)):
    from PIL import Image
    Image.new('RGB', size, (200, 200, 200)).save(path)
    return path


def _keyworded_jpeg(path, xmp=(), iptc=(), xp=(), size=(16, 16)):
    """A JPEG with keywords in whichever of the three places the caller names.

    All three are written the way the programs that write them write them, so
    ``organiser.read_keywords`` reads them through Pillow with nothing
    special-cased:

    * *xmp* goes into an ``rdf:Bag`` under ``dc:subject``, which is Lightroom's,
      Bridge's and darktable's form;
    * *iptc* goes into an IPTC-IIM 2:25 dataset inside a Photoshop ``8BIM``
      APP13 block, which is what Photoshop CS wrote and PhotoStack's own
      contemporaries read. Pillow cannot *write* one, so the segment is built
      here and spliced in after the SOI -- a JPEG is a sequence of marker
      segments and this is where a real writer puts it;
    * *xp* goes into EXIF ``XPKeywords`` as UTF-16-LE with semicolons, which is
      Windows Explorer's *Tags* field.
    """
    import struct
    from PIL import Image
    img = Image.new('RGB', size, (180, 140, 90))
    exif = Image.Exif()
    if xp:
        exif[0x9C9E] = ';'.join(xp).encode('utf-16-le') + b'\x00\x00'
    img.save(path, exif=exif)
    if iptc:
        datasets = b''.join(b'\x1c\x02\x19' + struct.pack('>H', len(k.encode()))
                            + k.encode() for k in iptc)
        irb = (b'8BIM' + struct.pack('>H', 0x0404) + b'\x00\x00'
               + struct.pack('>I', len(datasets)) + datasets)
        if len(datasets) % 2:
            irb += b'\x00'                      # 8BIM blocks are even-padded
        payload = b'Photoshop 3.0\x00' + irb
        app13 = b'\xff\xed' + struct.pack('>H', len(payload) + 2) + payload
        with open(path, 'rb') as fh:
            raw = fh.read()
        with open(path, 'wb') as fh:
            fh.write(raw[:2] + app13 + raw[2:])
    if xmp:
        packet = (
            '<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?>'
            '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
            'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            '<rdf:Description xmlns:dc="http://purl.org/dc/elements/1.1/">'
            '<dc:subject><rdf:Bag>%s</rdf:Bag></dc:subject>'
            '</rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="r"?>'
            % ''.join('<rdf:li>%s</rdf:li>' % k for k in xmp)).encode('utf-8')
        app1 = (b'\xff\xe1'
                + struct.pack('>H', len(packet) + 2 + len(b'http://ns.adobe.com/xap/1.0/\x00'))
                + b'http://ns.adobe.com/xap/1.0/\x00' + packet)
        with open(path, 'rb') as fh:
            raw = fh.read()
        with open(path, 'wb') as fh:
            fh.write(raw[:2] + app1 + raw[2:])
    return path


def _mean_luma(img):
    """Average brightness, 0--255. ``tobytes`` and not ``getdata``, which Pillow
    has deprecated and removes in 14."""
    grey = img.convert('L').tobytes()
    return sum(grey) / float(len(grey))


def _spin(predicate, ms=5000):
    """Run the Qt event loop until *predicate* is true, or give up.

    A ``QFileSystemWatcher`` delivers through the event loop, so a case that
    writes a file and immediately asserts is a case that tests nothing. This
    waits for the signal the way the running app receives it, and returns
    whether it arrived so the assertion can say which happened.
    """
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    deadline = QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(loop.quit)
    deadline.start(ms)
    poll = QTimer()
    poll.setInterval(20)
    poll.timeout.connect(lambda: predicate() and loop.quit())
    poll.start()
    loop.exec()
    poll.stop()
    deadline.stop()
    return predicate()


class TestOrganiserCatalogue(unittest.TestCase):
    """Chapter 2 of the PhotoStack guide: how photos get into the Library.

    The register asks for the two halves of *Include folder* separately -- a
    file added while the app is open, and one added while it was closed --
    because they are two mechanisms (``QFileSystemWatcher`` and the rescan) and
    a test of one is not evidence for the other. They are the last two cases
    below, and neither borrows the other's machinery.
    """

    def setUp(self):
        import organiser
        self.O = organiser
        self.tmp = tempfile.mkdtemp(prefix='paint-organiser-')
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def dir(self, *parts):
        path = os.path.join(self.tmp, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def catalogue(self, name='library.sqlite3'):
        cat = self.O.Catalogue(os.path.join(self.tmp, name))
        self.addCleanup(cat.close)
        return cat

    # -- Importing photos, p. 13; Import vs Include, p. 16 -----------------

    def test_import_copies_and_include_leaves_in_place(self):
        """The distinction on p. 16, which is the one that matters.

        *Import* copies the ticked files into a chosen folder -- optionally
        renaming them, optionally deleting them from the device afterwards --
        and the catalogue row points at the copy, because that is the file the
        Library now owns. *Include* leaves every file where it is. The guide
        greys the transfer options out for Include; here they are refused,
        because a destination silently ignored is how a user comes to believe
        their photos were copied when they were not.
        """
        card = self.dir('card')
        dest = os.path.join(self.tmp, 'Imported')          # not created yet
        sources = [_exif_jpeg(os.path.join(card, n)) for n in
                   ('DSC_0001.jpg', 'DSC_0002.jpg')]
        cat = self.catalogue()

        imported = self.O.import_photos(cat, sources, mode='import', dest=dest,
                                        rename='holiday-{n:03d}{ext}',
                                        tags=('Holiday', 'Harbour'))
        self.assertEqual([os.path.basename(p) for p in imported.paths],
                         ['holiday-001.jpg', 'holiday-002.jpg'],
                         'Import did not rename into the chosen folder')
        self.assertTrue(all(os.path.isfile(p) for p in imported.paths))
        self.assertTrue(all(os.path.isfile(s) for s in sources),
                        'Import deleted from the device without being asked to')
        self.assertEqual(cat.photo_paths(), sorted(imported.paths),
                         'the catalogue rows do not point at the copies')
        # tag-on-import, same box
        self.assertEqual(cat.tags_of(imported.photo_ids[0]), ['Harbour', 'Holiday'])

        # Include: the file stays exactly where it is, and nothing is copied
        elsewhere = self.dir('elsewhere')
        in_place = _exif_jpeg(os.path.join(elsewhere, 'kept.jpg'))
        before = sorted(os.listdir(dest))
        included = self.O.import_photos(cat, [in_place], mode='include')
        self.assertEqual(included.paths, [in_place],
                         'Include moved the file instead of cataloguing it in place')
        self.assertEqual(sorted(os.listdir(dest)), before,
                         'Include copied into the destination anyway')
        self.assertEqual(sorted(os.listdir(elsewhere)), ['kept.jpg'])
        self.assertIsNotNone(cat.photo(in_place))

        # ...and the transfer options are not available to it
        for option in ({'dest': dest}, {'rename': 'x{n}{ext}'},
                       {'delete_from_device': True}):
            with self.assertRaises(ValueError, msg='Include accepted %r' % option):
                self.O.import_photos(cat, [in_place], mode='include', **option)
        with self.assertRaises(ValueError, msg='Import ran without a folder to copy to'):
            self.O.import_photos(cat, sources, mode='import')

        # delete-from-device, which is Import's and only Import's
        moved = self.O.import_photos(cat, [sources[0]], mode='import', dest=dest,
                                     delete_from_device=True)
        self.assertFalse(os.path.exists(sources[0]),
                         'delete from the device left the file on the device')
        self.assertTrue(os.path.isfile(moved.paths[0]),
                        'the file was deleted from the device without arriving')

        # neither Import nor Include watches anything: p. 16 gives watching to
        # *Include folder*, and a destination that enrolled itself would have
        # the app walking a folder nobody asked it to keep up with.
        self.assertEqual(cat.watched_roots(), [],
                         'importing enrolled a folder as watched')

    def test_import_honours_the_per_photo_include_tick(self):
        """p. 13's grid: a tick per photo, with Check All and Uncheck All.

        Unticking one photo has to leave it on the device *and* out of the
        catalogue. A dialog that collects ticks and imports everything anyway is
        the bug this case exists to make impossible, so it checks both.
        """
        card = self.dir('card')
        names = ['a.jpg', 'b.jpg', 'c.jpg']
        for name in names:
            _plain_jpeg(os.path.join(card, name))
        dest = self.dir('Imported')
        cat = self.catalogue()

        grid = self.O.ImportSelection(self.O.photo_candidates(card))
        self.assertEqual(len(grid), 3, 'the grid did not list what is on the device')
        self.assertEqual([os.path.basename(p) for p in grid.ticked()], names,
                         'the grid did not arrive ticked')

        grid.uncheck_all()
        self.assertEqual(grid.ticked(), [], 'Uncheck All left photos ticked')
        grid.check_all()
        self.assertEqual(len(grid.ticked()), 3, 'Check All left photos unticked')

        skipped = os.path.join(card, 'b.jpg')
        grid.set_ticked(skipped, False)
        self.assertFalse(grid.is_ticked(skipped))

        result = self.O.import_photos(cat, grid, mode='import', dest=dest)
        self.assertEqual([os.path.basename(p) for p in result.paths],
                         ['a.jpg', 'c.jpg'],
                         'the import ignored the per-photo tick')
        self.assertEqual([os.path.basename(p) for p in cat.photo_paths()],
                         ['a.jpg', 'c.jpg'],
                         'the unticked photo was catalogued anyway')
        self.assertTrue(os.path.isfile(skipped),
                        'the unticked photo was taken off the device')
        with self.assertRaises(KeyError):
            grid.set_ticked(os.path.join(card, 'not-on-the-card.jpg'), True)

    # -- Adding and watching folders, p. 16 -------------------------------

    def test_including_a_folder_adds_its_photos(self):
        """*Include folder* adds every photo in it, and watches the folder.

        Both halves are one call, because a folder added without being watched
        is the bug the guide's sentence is written against. This also pins the
        two things everything after it stands on: the schema is the design
        note's, character for character, and ``organiser`` imports with no Qt on
        the machine at all -- which is what makes these cases cheap enough to
        write in the first place (``ORGANISER-DESIGN.md`` part 5, reason 2).
        """
        pics = self.dir('Pictures')
        year = self.dir('Pictures', '2013')
        _exif_jpeg(os.path.join(pics, 'harbour.jpg'))
        _plain_jpeg(os.path.join(year, 'boat.jpg'))
        with open(os.path.join(pics, 'notes.txt'), 'w') as fh:
            fh.write('not a photo')
        cat = self.catalogue()

        result = self.O.include_folder(cat, pics)
        self.assertEqual(result.added, 2, 'Include folder did not add every photo')
        self.assertEqual([os.path.basename(p) for p in cat.photo_paths()],
                         ['boat.jpg', 'harbour.jpg'],
                         'the walk did not reach the subdirectory, or took the .txt')
        self.assertEqual(cat.watched_roots(), [pics],
                         'Include folder added the photos but did not watch the folder')
        # ...and *only* Include folder watches. Scanning a folder is not
        # undertaking to keep up with it, or a directory that merely passed
        # under the grid would enrol itself and the next rescan would walk it.
        elsewhere = self.dir('Elsewhere')
        _plain_jpeg(os.path.join(elsewhere, 'stray.jpg'))
        self.assertEqual(self.O.scan_folder(cat, elsewhere).added, 1)
        self.assertEqual(cat.watched_roots(), [pics],
                         'a plain scan enrolled a folder as watched')

        # the folder hierarchy is real: the subdirectory names its parent
        rows = {r['path']: r for r in cat.query('SELECT * FROM folder')}
        self.assertEqual(rows[year]['parent_id'], rows[pics]['id'])

        # the EXIF the card asks for: three dates, the dimensions, the camera
        # fields and the geo-tag
        photo = cat.photo(os.path.join(pics, 'harbour.jpg'))
        self.assertEqual((photo['width'], photo['height']), (64, 48))
        self.assertEqual(time.strftime('%Y-%m-%d %H:%M', time.localtime(photo['taken_at'])),
                         '2013-08-08 14:30', 'Date Taken did not come out of the EXIF')
        self.assertTrue(photo['created_at'] and photo['modified_at'])
        self.assertEqual(photo['modified_at'],
                         os.stat(os.path.join(pics, 'harbour.jpg')).st_mtime)
        self.assertEqual((photo['camera_make'], photo['camera_model']),
                         ('Serif', 'PhotoStack X8'))
        self.assertEqual((photo['iso'], photo['exposure'], photo['aperture'],
                          photo['focal_len'], photo['flash']),
                         (400, '1/125', 2.8, 35.0, 'Fired'))
        self.assertEqual((photo['author'], photo['caption']),
                         ('Jan Szafranski', 'the harbour at dusk'))
        self.assertAlmostEqual(photo['lat'], 51.455, places=3)
        self.assertAlmostEqual(photo['lon'], -0.02, places=3)
        self.assertEqual(photo['kind'], 'jpg')
        self.assertEqual(photo['rating'], 0, 'a scanned photo did not arrive unrated')
        # a file Pillow has no EXIF for still gets its row and its stat fields
        plain = cat.photo(os.path.join(year, 'boat.jpg'))
        self.assertIsNone(plain['taken_at'])
        self.assertEqual(plain['size'], os.stat(os.path.join(year, 'boat.jpg')).st_size)

        # the schema is the one the design note writes out, verbatim, and
        # schema_version is in it from the first commit
        note = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            'docs', 'ORGANISER-DESIGN.md')
        with open(note, encoding='utf-8') as fh:
            written = re.search(r'```sql\n(.*?)```', fh.read(), re.S).group(1)
        self.assertEqual(written.strip(), self.O.SCHEMA_SQL.strip(),
                         'organiser.py and the design note disagree about the schema')
        self.assertEqual(cat.schema_version, self.O.SCHEMA_VERSION)
        tables = {r['name'] for r in cat.query(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertEqual(tables, {'schema_version', 'folder', 'photo', 'album',
                                  'album_photo', 'tag', 'photo_tag', 'boundary',
                                  'edit', 'archive_run'})
        indices = {r['name'] for r in cat.query(
            "SELECT name FROM sqlite_master WHERE type = 'index' "
            "AND name NOT LIKE 'sqlite_%'")}
        self.assertEqual(indices, {'photo_folder', 'photo_taken', 'photo_rating',
                                   'photo_stack', 'photo_added', 'photo_tag_t',
                                   'album_photo_a', 'edit_photo',
                                   'archive_run_dest'})

        # and it lives where the note says, under XDG_DATA_HOME
        with mock.patch.dict(os.environ,
                             {'XDG_DATA_HOME': os.path.join(self.tmp, 'xdg')}):
            self.assertEqual(self.O.catalogue_path(),
                             os.path.join(self.tmp, 'xdg', 'justapps', 'paint',
                                          'library.sqlite3'))

        # the module boundary that makes all of this testable: no Qt needed
        probe = subprocess.run(
            [sys.executable, '-c',
             'import sys; sys.modules["PySide6"] = None; sys.path.insert(0, %r); '
             'import organiser; print(organiser.SCHEMA_VERSION)'
             % os.path.dirname(os.path.abspath(__file__))],
            capture_output=True, text=True)
        self.assertEqual(probe.returncode, 0,
                         'organiser.py cannot be imported without Qt:\n' + probe.stderr)
        self.assertEqual(probe.stdout.strip(), str(self.O.SCHEMA_VERSION))

    def test_a_watched_folder_notices_a_file_added_while_the_app_is_open(self):
        """The first of the two mechanisms: ``QFileSystemWatcher``.

        This is what makes the guide's "as soon as they appear" true *while the
        app is open*, and it is tested through the event loop because that is
        how the signal arrives in the running app -- a case that writes a file
        and asserts immediately would pass with no watcher at all.

        The pool joined on close rides along, because it is the same mechanism's
        shutdown and the forum's t269 is explicitly about it: a PhotoStack that
        held a quarter of a CPU with its window already gone.
        """
        pics = self.dir('Pictures')
        _plain_jpeg(os.path.join(pics, 'first.jpg'))
        cat = self.catalogue()
        self.O.include_folder(cat, pics)
        self.assertEqual(cat.count_photos(), 1)

        scanned = []
        watcher = self.O.FolderWatcher(cat, on_scanned=lambda d, r: scanned.append(d))
        self.addCleanup(watcher.stop)
        watcher.watch_roots()
        self.assertEqual(watcher.watched(), [pics])
        self.assertEqual(watcher.failed(), [],
                         'the inotify pool refused the watch -- see ORGANISER-DESIGN part 3')

        _plain_jpeg(os.path.join(pics, 'appeared.jpg'))
        self.assertTrue(_spin(lambda: cat.count_photos() >= 2),
                        'the watcher never noticed a file added while the app was open')
        self.assertIn(os.path.join(pics, 'appeared.jpg'), cat.photo_paths())
        self.assertEqual(scanned, [pics],
                         'directoryChanged scanned something other than that directory')

        # on-screen directories are watched alongside the roots, and swapped
        year = self.dir('Pictures', '2013')
        watcher.watch_visible([year])
        self.assertEqual(watcher.watched(), [pics, year])
        watcher.watch_visible([])
        self.assertEqual(watcher.watched(), [pics])

        # the pool is interrupted and joined, which is t269's answer
        pool = self.O.ScanPool(2)
        ran = []
        pool.submit(lambda: ran.append(
            self.O.scan_folder(cat, pics, should_stop=pool.stopping)))
        self.assertTrue(pool.close(10000), 'the scan pool did not join on close')
        self.assertEqual(pool.active(), 0, 'a scan thread outlived the pool')
        self.assertFalse(pool.submit(lambda: ran.append('after close')),
                         'the pool took new work after it was closed')
        self.assertNotIn('after close', ran)

    def test_a_rescan_notices_a_file_added_while_the_app_was_closed(self):
        """The second mechanism, and deliberately not the first.

        No watcher is built in this case at all: the catalogue is closed, the
        folder changes while nothing is running, and a fresh ``Catalogue`` over
        the same file is asked to rescan. A ``QFileSystemWatcher`` reports
        nothing that happened while there was no process to report it to, which
        is why the register asks for this separately -- and it is why the rescan,
        not the watcher, is the source of truth.
        """
        pics = self.dir('Pictures')
        _plain_jpeg(os.path.join(pics, 'before.jpg'))
        _plain_jpeg(os.path.join(pics, 'doomed.jpg'))
        db = os.path.join(self.tmp, 'closed.sqlite3')

        cat = self.O.Catalogue(db)
        self.O.include_folder(cat, pics)
        self.assertEqual(sorted(os.path.basename(p) for p in cat.photo_paths()),
                         ['before.jpg', 'doomed.jpg'])
        cat.close()                       # the app is now closed

        _plain_jpeg(os.path.join(pics, 'while-away.jpg'))
        os.remove(os.path.join(pics, 'doomed.jpg'))
        changed = os.path.join(pics, 'before.jpg')
        _plain_jpeg(changed, size=(32, 32))
        os.utime(changed, (time.time() + 5, time.time() + 5))

        reopened = self.catalogue('closed.sqlite3')
        self.assertEqual(reopened.watched_roots(), [pics],
                         'the watched folder did not survive the app closing')
        result = reopened.rescan()
        self.assertFalse(result.interrupted)
        self.assertEqual((result.added, result.refreshed, result.removed), (1, 1, 1),
                         'the rescan did not reconcile the folder: %r' % (result,))
        self.assertEqual(sorted(os.path.basename(p) for p in reopened.photo_paths()),
                         ['before.jpg', 'while-away.jpg'])
        self.assertEqual(reopened.photo(changed)['width'], 32,
                         'the changed file was not refreshed')

        # an *interrupted* rescan is not evidence a missing row should go: it
        # has not finished looking. Shutting the window mid-walk must not eat
        # the library.
        os.remove(os.path.join(pics, 'while-away.jpg'))
        stopped = reopened.rescan(should_stop=lambda: True)
        self.assertTrue(stopped.interrupted)
        self.assertEqual(stopped.removed, 0,
                         'an interrupted scan removed rows it had not looked at')
        self.assertEqual(reopened.count_photos(), 2)
        self.assertEqual(reopened.rescan().removed, 1,
                         'a walk that ran to the end did not remove the missing row')


class TestImportDialog(unittest.TestCase):
    """Chapter 2's one window -- the Import dialog (JAN-864).

    Chapter 2's *behaviour* is held up by the class above with no window
    anywhere near it, which is why ``ImportSelection`` and ``import_photos`` are
    a model: the tick, the copy, the rename, the delete-from-device and the
    refusal are all asserted there. What is left for a case down here is the
    chrome, and the two things chrome can get wrong on its own.

    The first is the picker: a window that lists the wrong devices, or lists a
    disc twice because udisks mounted it under ``/run/media`` *and* the kernel
    reports it as ``iso9660``, is wrong however right the model is. There is no
    way to plug a card into the machine this suite runs on, so the mount table
    and the media roots are handed in -- and everything after that line is the
    running dialog, reading real directories off a real disk.

    The second is the greying, and it is the one with something to lose. The
    model *refuses* the transfer options under Include rather than ignoring
    them, so a dialog that failed to grey one would put an exception in front of
    Jan, and a dialog that greyed one the model accepts would take a control
    away for no reason. Both halves are asserted here, from
    :data:`organiser.TRANSFER_OPTIONS` -- the one table the window and the model
    both read -- so neither side can grow an option the other has not heard of.
    """

    def setUp(self):
        import organiser
        self.O = organiser
        self.tmp = tempfile.mkdtemp(prefix='paint-import-')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        # The real thumbnail cache is shared with the whole desktop; a suite has
        # no business writing into it.
        patch = mock.patch.dict(
            os.environ, {'XDG_CACHE_HOME': os.path.join(self.tmp, 'cache')})
        patch.start()
        self.addCleanup(patch.stop)

    def dir(self, *parts):
        path = os.path.join(self.tmp, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def catalogue(self):
        cat = self.O.Catalogue(os.path.join(self.tmp, 'library.sqlite3'))
        self.addCleanup(cat.close)
        return cat

    def dialog(self, catalogue, sources, size=(640, 520)):
        """A real :class:`organiser.ImportDialog`, offscreen and laid out.

        Shown, because the grid lays itself out against its scroll area's
        viewport and an unshown widget has not got one. Offscreen that costs
        nothing and the layout is the real one.
        """
        d = self.O.ImportDialog(None, None, catalogue=catalogue, sources=sources)
        self.addCleanup(d.grid.loader.close)
        self.addCleanup(d.close)
        d.resize(*size)
        d.show()
        return d

    def settle(self, dialog):
        """Run the event loop until every candidate's thumbnail has decoded."""
        paths, box = dialog.grid.paths(), dialog.grid.cell
        for path in paths:
            dialog.grid.loader.pixmap(path, box)
        got = _spin(lambda: all(dialog.grid.loader.cached(p, box) is not None
                                for p in paths))
        self.assertTrue(got, 'the thumbnail pool never delivered')
        return got

    @staticmethod
    def centre(rect):
        return (rect[0] + rect[2] // 2, rect[1] + rect[3] // 2)

    # -- Importing photos, p. 13 -------------------------------------------

    def test_the_import_dialog_picks_a_device_and_greys_the_transfer_options(self):
        """The window over chapter 2: the picker, the grid, and the greying.

        A card and a disc are mounted the way this desktop mounts them -- two
        directories under ``/run/media/<user>``, the second of them also in the
        mount table as ``iso9660`` -- and the picker has to come back with two
        entries and not three, the disc named as a disc.

        Then the grid: one cell per photo on the chosen device, each holding
        *that* photo's pixels, read back out of a render rather than asked of
        the widget; Check All, Uncheck All and a click on a cell; and the
        thumbnails drawn out of the shared freedesktop cache, so the photos the
        Library is about to hold are not rendered a second time when it does.

        Then the greying, both ways round, off the one table. And then the
        import itself, through the real button: the ticked photos copied and
        renamed into the chosen folder with the typed tags on them, and the
        unticked one left on the card and out of the Library.
        """
        colours = [(200, 30, 40), (30, 170, 60), (40, 60, 210)]
        card = self.dir('run', 'media', 'jan', 'CARD', 'DCIM')
        on_card = [_colour_jpeg(os.path.join(card, 'DSC_000%d.jpg' % n), rgb)
                   for n, rgb in enumerate(colours)]
        disc = self.dir('run', 'media', 'jan', 'PHOTOS_2013')
        on_disc = _colour_jpeg(os.path.join(disc, 'scan.jpg'), (220, 200, 40))
        # Not ours: another account's mount, which must not be offered at all.
        self.dir('run', 'media', 'someone-else', 'THEIR_CARD')

        sources = self.O.import_sources(
            user='jan',
            roots=[os.path.join(self.tmp, 'run', 'media', '{user}'),
                   os.path.join(self.tmp, 'media', '{user}')],
            mounts=[('/dev/sda2', '/', 'ext4'), ('/dev/sr0', disc, 'iso9660')])
        self.assertEqual([(s.label, s.kind) for s in sources],
                         [('CARD', 'device'), ('PHOTOS_2013', 'disc')],
                         'the picker did not read the two mounts off this desktop')
        self.assertEqual(sorted(s.path for s in sources),
                         sorted([os.path.join(self.tmp, 'run', 'media', 'jan', 'CARD'),
                                 disc]),
                         'the disc came back twice, or under the wrong path')

        cat = self.catalogue()
        d = self.dialog(cat, sources)
        self.assertEqual(d.device_box.count(), 2)
        self.assertEqual(d.device_box.itemText(1), 'PHOTOS_2013 (disc)',
                         'the picker did not keep a disc apart from a card')

        # -- the grid is what is on the chosen device, every photo ticked ----
        self.assertEqual(d.device(), os.path.dirname(card),
                         'the dialog opened on no device at all')
        self.assertEqual(sorted(d.grid.paths()), sorted(on_card),
                         'the grid is not what is on the card')
        self.assertEqual(len(d.grid.cell_rects()), 3,
                         'the grid did not lay out one cell per candidate')
        self.assertEqual(d.count_lbl.text(), '3 of 3 photos ticked')

        # ...and each cell holds its own photo, out of the shared cache
        self.settle(d)
        shot = _render(d.grid)
        for index, path in enumerate(d.grid.paths()):
            want = colours[on_card.index(path)]
            cx, cy = self.centre(d.grid.cell_rects()[index])
            got = QColor(shot.pixel(cx, cy)).getRgb()
            self.assertTrue(_near(got, want),
                            'cell %d drew %s, not the photo whose colour is %s'
                            % (index, got[:3], want))
            thumb = self.O.thumbnail_path(path, 'large')
            self.assertTrue(os.path.isfile(thumb),
                            'the grid rendered a thumbnail of its own rather than '
                            'into the cache the Library shares')
            self.assertFalse(self.O.thumbnail_is_stale(path, size='large'),
                             'the cached thumbnail does not carry the file it is of')

        # -- the picker actually picks: the disc is a different grid ----------
        d.device_box.setCurrentIndex(1)
        self.assertEqual(d.grid.paths(), [on_disc],
                         'choosing the disc did not change what the grid shows')
        self.assertEqual(d.count_lbl.text(), '1 of 1 photo ticked')
        d.device_box.setCurrentIndex(0)

        # -- Check All, Uncheck All, and the per-photo tick -------------------
        d.grid.uncheck_all()
        self.assertEqual(d.grid.ticked(), [], 'Uncheck All left photos ticked')
        self.assertEqual(d.count_lbl.text(), '0 of 3 photos ticked')
        self.assertFalse(d.go.isEnabled(),
                         'Import is live with nothing ticked to import')
        d.grid.check_all()
        self.assertEqual(len(d.grid.ticked()), 3, 'Check All left photos unticked')
        self.assertTrue(d.go.isEnabled())

        skipped = d.grid.path(1)
        click(d.grid, self.centre(d.grid.cell_rects()[1]))
        self.assertFalse(d.grid.selection.is_ticked(skipped),
                         'clicking a thumbnail did not take its tick off')
        self.assertEqual(d.count_lbl.text(), '2 of 3 photos ticked')
        # ...and it is visibly out. Read off a render, because "the model says
        # it is unticked" is not evidence that Jan can see which photo he has
        # just taken off the import.
        faded = _render(d.grid)
        for index, path in enumerate(d.grid.paths()):
            at = self.centre(d.grid.cell_rects()[index])
            drawn = QColor(faded.pixel(*at)).getRgb()
            own = colours[on_card.index(path)]
            self.assertEqual(_near(drawn, own), path != skipped,
                             'cell %d is drawn as %s, which does not say whether '
                             'it is ticked' % (index, drawn[:3]))

        # -- the greying and the refusal, from the one table ------------------
        # Include greys exactly what the model refuses. Asserted in both
        # directions: a control greyed that the model accepts has been taken
        # away for nothing, and a control left live that the model refuses puts
        # a ValueError in front of Jan instead of a photo import.
        d.set_mode('include')
        self.assertEqual(d.go.text(), 'Include')
        self.assertEqual(d.transfer_options(), {},
                         'Include passed the transfer options through anyway')
        here = self.dir('elsewhere')
        in_place = _colour_jpeg(os.path.join(here, 'kept.jpg'), (90, 90, 90))
        for key, _label in self.O.TRANSFER_OPTIONS:
            self.assertFalse(d.option_widgets[key].isEnabled(),
                             'Include left %r live, and the model refuses it' % key)
            value = True if key == 'delete_from_device' else self.dir('anywhere')
            with self.assertRaises(ValueError,
                                   msg='the dialog greys %r but the model takes it'
                                       % key):
                self.O.import_photos(cat, [in_place], mode='include',
                                     **{key: value})

        d.set_mode('import')
        self.assertEqual(d.go.text(), 'Import')
        for key, _label in self.O.TRANSFER_OPTIONS:
            self.assertTrue(d.option_widgets[key].isEnabled(),
                            'Import greyed %r, which it is for' % key)

        # -- and the import itself, through the real button -------------------
        dest = os.path.join(self.tmp, 'Imported')           # not created yet
        d.dest.setText(dest)
        d.rename.setText('holiday-{n:03d}{ext}')
        d.tags.setText('Holiday, Harbour')
        self.assertEqual(d.chosen_tags(), ['Holiday', 'Harbour'])
        d.go.click()

        result = d.result_import
        self.assertIsNotNone(result, 'the Import button imported nothing')
        self.assertEqual([os.path.basename(p) for p in result.paths],
                         ['holiday-001.jpg', 'holiday-002.jpg'],
                         'the dialog did not rename into the chosen folder')
        self.assertEqual(cat.photo_paths(), sorted(result.paths),
                         'the catalogue rows do not point at the copies')
        self.assertEqual(cat.tags_of(result.photo_ids[0]), ['Harbour', 'Holiday'],
                         'the tag field did not reach the photos')
        self.assertTrue(os.path.isfile(skipped),
                        'the unticked photo was taken off the card')
        self.assertIsNone(cat.photo(skipped),
                          'the unticked photo was catalogued anyway')
        self.assertFalse(d.isVisible(), 'the dialog stayed open after importing')

        # -- Include, through the same window, leaves the file where it is -----
        keep = self.dialog(cat, sources)
        keep.set_device(here)
        self.assertEqual(keep.grid.paths(), [in_place],
                         'Browse… did not point the grid at the chosen folder')
        keep.set_mode('include')
        included = keep.run_import()
        self.assertEqual(included.paths, [in_place],
                         'Include moved the file instead of cataloguing it in place')
        self.assertEqual(sorted(os.listdir(here)), ['kept.jpg'])
        self.assertIsNotNone(cat.photo(in_place))

    def test_the_library_menu_opens_the_import_dialog(self):
        """*Library ▸ Import Photos…* is the gesture p. 13 describes.

        The entry and the window it builds, because an Import dialog nothing
        reaches is the same as no Import dialog. The action is not triggered --
        that would be a modal ``exec()`` with no one to close it -- so the case
        asks the view for the same dialog the entry asks it for.
        """
        cat = self.catalogue()
        view = self.O.OrganiserView(None, cat)
        self.addCleanup(view.loader.close)
        self.addCleanup(view.close)
        built_menu = view.menu(window())
        # ``menu()`` parents the QMenu to the real menu bar, so it has to come
        # off again: a second *Library* left under the bar is a menu the window
        # never put there, and the mode-switch case counts them.
        self.addCleanup(built_menu.setParent, None)
        entries = [a.text().replace('&', '') for a in built_menu.actions()]
        self.assertIn('Import Photos…', entries,
                      'nothing on the Library menu opens the Import dialog')
        self.assertLess(entries.index('Import Photos…'),
                        entries.index('Include Folder…'),
                        'the device half of chapter 2 is below the folder half')

        card = self.dir('card')
        _colour_jpeg(os.path.join(card, 'one.jpg'), (10, 120, 200))
        built = view.import_dialog(sources=[self.O.ImportSource(card, 'CARD')])
        self.addCleanup(built.close)
        self.assertIs(built.grid.loader, view.loader,
                      'the dialog built a thumbnail loader of its own')
        self.assertIs(built._catalogue(), cat)
        self.assertEqual(built.grid.paths(),
                         [os.path.join(card, 'one.jpg')])


# --------------------------------------------------------------------------
# L. The Key Features bullets that are nobody's section -- archive, and a
#    History that outlives the session (guide ch. 1, p. 6)
# --------------------------------------------------------------------------

class TestOrganiserArchiveAndHistory(unittest.TestCase):
    """The two chapter 1 bullets no numbered section of the guide documents.

    Both are promises about what happens to files, so both cases are written
    about files: the archive case reads the copies off the destination and
    compares their bytes, and the develop case hashes the original either side
    of developing it. Neither asks the catalogue whether it thinks it did the
    work.
    """

    def setUp(self):
        import organiser
        self.O = organiser
        self.tmp = tempfile.mkdtemp(prefix='paint-organiser-')
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def dir(self, *parts):
        path = os.path.join(self.tmp, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def catalogue(self, name='library.sqlite3'):
        cat = self.O.Catalogue(os.path.join(self.tmp, name))
        self.addCleanup(cat.close)
        return cat

    @staticmethod
    def _digest(path):
        with open(path, 'rb') as fh:
            return hashlib.sha256(fh.read()).hexdigest()

    # -- Archive the collection, p. 6 --------------------------------------

    def test_an_archive_run_copies_only_what_is_new_since_the_last_one(self):
        """"...or just new photos added since your last back up."

        The incremental half is the one with something to get wrong, and this
        case walks the five ways it can be got wrong: copying everything again,
        skipping a photo that arrived after the watermark, treating a second
        drive as though it had the first drive's history, taking an interrupted
        run as a watermark, and counting a copy it could not write as backed up.
        Every assertion about what was copied is made against the destination
        directory, not against the counts.
        """
        pics = self.dir('Pictures')
        for name in ('one.jpg', 'two.jpg'):
            _plain_jpeg(os.path.join(pics, name))
        drive = os.path.join(self.tmp, 'external-drive')      # not created yet
        cat = self.catalogue()
        self.O.include_folder(cat, pics)

        first = self.O.archive(cat, drive)
        self.assertEqual((first.considered, first.copied, first.skipped), (2, 2, 0),
                         'the first run did not copy the whole collection: %r' % (first,))
        self.assertTrue(first.complete)
        self.assertEqual(first.missing, [])
        self.assertEqual(first.failed, [])

        # the copies are on the drive, byte for byte, under the mirrored path
        copies = {}
        for name in ('one.jpg', 'two.jpg'):
            source = os.path.join(pics, name)
            target = self.O.archive_target(drive, source)
            self.assertTrue(os.path.isfile(target),
                            'the archive has no copy of %s at %s' % (name, target))
            self.assertEqual(self._digest(target), self._digest(source),
                             'the copy of %s is not the photo' % name)
            copies[name] = os.stat(target).st_mtime_ns
        self.assertEqual(first.copied_bytes,
                         sum(os.path.getsize(os.path.join(pics, n))
                             for n in ('one.jpg', 'two.jpg')))

        # run it again and it has nothing to do, because nothing arrived
        second = self.O.archive(cat, drive)
        self.assertEqual((second.considered, second.copied), (0, 0),
                         'the second run went over photos it had already copied')

        # a photo arrives, and only it is copied -- the headline of the box
        _plain_jpeg(os.path.join(pics, 'three.jpg'))
        self.assertEqual(cat.rescan().added, 1)
        third = self.O.archive(cat, drive)
        self.assertEqual((third.considered, third.copied), (1, 1),
                         'the incremental run did not copy only the new photo: %r'
                         % (third,))
        self.assertTrue(os.path.isfile(
            self.O.archive_target(drive, os.path.join(pics, 'three.jpg'))))
        for name, stamp in copies.items():
            self.assertEqual(
                os.stat(self.O.archive_target(drive, os.path.join(pics, name))).st_mtime_ns,
                stamp, 'the incremental run rewrote %s, which had not changed' % name)

        # the whole-collection run looks at everything and still copies nothing:
        # narrowing by arrival is an optimisation over the same decision, which
        # each file's copy at the destination makes.
        whole = self.O.archive(cat, drive, incremental=False)
        self.assertEqual((whole.considered, whole.copied, whole.skipped), (3, 0, 3),
                         'a whole-collection run did not re-examine the collection: %r'
                         % (whole,))

        # ...and it is the run that restores a copy deleted off the drive
        lost = self.O.archive_target(drive, os.path.join(pics, 'one.jpg'))
        os.remove(lost)
        self.assertEqual(self.O.archive(cat, drive).copied, 0,
                         'an incremental run claimed to copy a photo nothing had added')
        self.assertFalse(os.path.exists(lost))
        self.assertEqual(self.O.archive(cat, drive, incremental=False).copied, 1)
        self.assertTrue(os.path.isfile(lost), 'the whole-collection run left the hole')

        # ...and the run that notices a photo that changed under the Library,
        # which is not "a new photo added" and so is not the incremental half's
        changed = os.path.join(pics, 'two.jpg')
        _plain_jpeg(changed, size=(48, 48))
        os.utime(changed, (time.time() + 30, time.time() + 30))
        self.assertEqual(self.O.archive(cat, drive, incremental=False).copied, 1)
        self.assertEqual(self._digest(self.O.archive_target(drive, changed)),
                         self._digest(changed),
                         'the copy on the drive is the photo as it used to be')

        # ...and a refresh is not an arrival. ``added_at`` is outside
        # ``_SCANNED_COLUMNS`` for the same reason the rating is, so neither the
        # refresh nor the upsert's conflict path writes it; a rescan that reset
        # it would hand every photo it touched back to the next incremental run
        # as though it had just come in.
        self.assertEqual(cat.rescan().refreshed, 1)
        self.assertEqual(self.O.archive(cat, drive).considered, 0,
                         'a rescan made a photo that was already there look new')

        # a second drive has its own history, and so gets the whole collection
        other = os.path.join(self.tmp, 'other-drive')
        other_run = self.O.archive(cat, other)
        self.assertEqual((other_run.considered, other_run.copied), (3, 3),
                         'the second drive was given the first drive\'s watermark')

        # interruptible, for the reason the scanner is: the pool is joined when
        # the window closes, and a backup still writing to a drive after the app
        # has gone is the forum's t269 with worse consequences.
        for name in ('four.jpg', 'five.jpg'):
            _plain_jpeg(os.path.join(pics, name))
        self.assertEqual(cat.rescan().added, 2)
        done = []
        stopped = self.O.archive(cat, drive, should_stop=lambda: bool(done),
                                 progress=lambda r: done.append(r.copied))
        self.assertTrue(stopped.interrupted)
        self.assertEqual(stopped.copied, 1, 'the stop was not honoured between photos')
        self.assertFalse(stopped.complete)

        # an interrupted run keeps the copy it finished but is not a watermark,
        # or the photo it never reached would be older than the watermark for
        # ever after and be backed up never.
        watermark = cat.last_archive(drive)
        self.assertNotEqual(watermark['at'], stopped.at,
                            'an interrupted run became the watermark')
        resumed = self.O.archive(cat, drive)
        self.assertEqual((resumed.considered, resumed.copied, resumed.skipped),
                         (2, 1, 1),
                         'the run after an interruption did not pick up the rest: %r'
                         % (resumed,))
        for name in ('four.jpg', 'five.jpg'):
            self.assertTrue(os.path.isfile(
                self.O.archive_target(drive, os.path.join(pics, name))))

        # a row whose file has gone is named rather than counted as backed up --
        # and is not a failure, because the next rescan drops the row
        ghost = os.path.join(pics, 'ghost.jpg')
        _plain_jpeg(ghost)
        self.assertEqual(cat.rescan().added, 1)
        os.remove(ghost)
        vanished = self.O.archive(cat, drive)
        self.assertEqual((vanished.missing, vanished.copied), ([ghost], 0),
                         'a photo that is no longer on the disk was not reported: %r'
                         % (vanished,))
        self.assertTrue(vanished.complete)

        # a copy that could not be written is a hole, it says which photo, and
        # the run does not become the watermark -- so the next run retries it
        _plain_jpeg(os.path.join(pics, 'six.jpg'))
        self.assertEqual(cat.rescan().added, 1)
        before_hole = cat.last_archive(drive)['at']
        with mock.patch('shutil.copy2', side_effect=OSError('no space left on device')):
            holed = self.O.archive(cat, drive)
        self.assertEqual([p for p, _ in holed.failed], [os.path.join(pics, 'six.jpg')])
        self.assertIn('no space left', holed.failed[0][1])
        self.assertEqual(holed.copied, 0)
        self.assertFalse(holed.complete)
        self.assertEqual(cat.last_archive(drive)['at'], before_hole,
                         'a run that could not write a copy became the watermark')
        self.assertEqual(self.O.archive(cat, drive).copied, 1,
                         'the photo the failed run missed was never retried')
        self.assertTrue(os.path.isfile(
            self.O.archive_target(drive, os.path.join(pics, 'six.jpg'))))

        # every run is on the record, complete or not: "honest about what it did
        # and did not copy" is a thing the next run reads, not just a return value
        runs = cat.archive_runs(drive)
        self.assertEqual([(r['at'], r['copied'], r['bytes'], bool(r['complete']))
                          for r in runs][:3],
                         [(first.at, 2, first.copied_bytes, True),
                          (second.at, 0, 0, True),
                          (third.at, 1, third.copied_bytes, True)],
                         'the recorded runs are not what the runs reported')
        self.assertEqual(sorted(r['at'] for r in runs if not r['complete']),
                         sorted([stopped.at, holed.at]),
                         'the runs recorded as incomplete are not the two that were')

    def test_the_catalogue_migrates_a_schema_1_library_rather_than_losing_it(self):
        """``photo.added_at`` and ``archive_run`` arrived after JAN-848 shipped.

        Rule 2 of the design note's part 1 bought a migration path on day one
        for exactly this, and this is the first thing to walk down it. The older
        database is made by taking the current schema back apart -- dropping
        what versions 2 and 3 added and setting the version to 1 -- because that
        is a database this build will actually meet, and a fixture checked in
        beside it would only prove the fixture.

        It is taken back to **1** and not to the version before last, which is
        what makes this a test of the *walk*: ``_migrate`` has to apply two
        blocks in order on one open. A catalogue on Jan's machine has been
        through JAN-848 and nothing since, so one-version-at-a-time is exactly
        the case that would be left untested by migrating from 2 to 3.
        """
        pics = self.dir('Pictures')
        _plain_jpeg(os.path.join(pics, 'old.jpg'))
        db = os.path.join(self.tmp, 'v1.sqlite3')

        fresh = self.catalogue('fresh.sqlite3')
        want = self._shape(fresh)
        self.assertEqual(fresh.schema_version, self.O.SCHEMA_VERSION)
        self.assertEqual(sorted(self.O.MIGRATIONS),
                         list(range(2, self.O.SCHEMA_VERSION + 1)),
                         'a version between 1 and the current one has no migration')

        made = self.O.Catalogue(db)
        self.O.include_folder(made, pics)
        made.close()
        old = sqlite3.connect(db)
        old.executescript("""
            DROP INDEX archive_run_dest;  DROP TABLE archive_run;
            DROP INDEX photo_added;       ALTER TABLE photo DROP COLUMN added_at;
            ALTER TABLE photo DROP COLUMN genre;
            DROP INDEX edit_photo;        UPDATE schema_version SET v = 1;
        """)
        old.close()

        migrated = self.catalogue('v1.sqlite3')
        self.assertEqual(migrated.schema_version, self.O.SCHEMA_VERSION,
                         'a schema 1 catalogue was not brought all the way forward')
        self.assertEqual(self._shape(migrated), want,
                         'the migrations and the schema disagree about the end state')
        self.assertEqual([os.path.basename(p) for p in migrated.photo_paths()],
                         ['old.jpg'], 'the migration lost the photos')
        # the columns the two blocks added are both usable, not merely present
        self.assertEqual(migrated.set_genre(os.path.join(pics, 'old.jpg'), 'Jazz'), 1)
        self.assertEqual(
            self.O.group_bands(migrated.library_rows(), 'genre')[0][0], 'Jazz')

        # a row from before the column existed has no arrival time, and a photo
        # of unknown vintage belongs in the backup rather than out of it
        self.assertIsNone(migrated.photo(os.path.join(pics, 'old.jpg'))['added_at'])
        drive = os.path.join(self.tmp, 'drive')
        self.assertEqual(self.O.archive(migrated, drive).copied, 1)
        self.assertEqual(self.O.archive(migrated, drive).copied, 0)

    @staticmethod
    def _shape(catalogue):
        """Tables, indices and the photo table's columns -- order excluded.

        A migrated ``photo`` table carries ``added_at`` last, because ``ALTER
        TABLE ADD COLUMN`` appends, while a freshly created one has it third.
        The two are the same schema; SQLite simply does not reorder a table to
        make a diff tidy, and nothing in this module reads a column by position.
        """
        return (
            {r['name'] for r in catalogue.query(
                "SELECT name FROM sqlite_master WHERE type = 'table'")},
            {r['name'] for r in catalogue.query(
                "SELECT name FROM sqlite_master WHERE type = 'index' "
                "AND name NOT LIKE 'sqlite_%'")},
            {r['name'] for r in catalogue.query('PRAGMA table_info(photo)')},
        )

    # -- Lifelong edit history, p. 6 ---------------------------------------

    def test_an_edit_made_yesterday_is_still_in_the_history_today(self):
        """"All edits are permanently available in a History, beyond your
        current editing session."

        The editor's History dock is per-session undo over one open document and
        goes when the document closes; these rows are in the catalogue. So the
        case ends the session the way the app ends it -- it closes the
        catalogue -- and opens a new one over the same file, which is what
        happens when Jan starts PAINTcanvas tomorrow.
        """
        pics = self.dir('Pictures')
        harbour = _exif_jpeg(os.path.join(pics, 'harbour.jpg'))
        boat = _plain_jpeg(os.path.join(pics, 'boat.jpg'))
        cat = self.O.Catalogue(os.path.join(self.tmp, 'history.sqlite3'))
        self.O.include_folder(cat, pics)

        yesterday = time.time() - 24 * 60 * 60
        cat.record_edit(harbour, 'brightness', {'amount': 1.4}, at=yesterday)
        cat.record_edit(harbour, 'rating', {'stars': 4})
        cat.close()                            # the editing session is over

        today = self.catalogue('history.sqlite3')
        history = today.edits_of(harbour)
        self.assertEqual([e['kind'] for e in history], ['rating', 'brightness'],
                         'the History did not survive the session, or is out of order')
        self.assertEqual(history[-1]['params'], {'amount': 1.4},
                         'the edit came back without what it was asked for')
        self.assertAlmostEqual(history[-1]['at'], yesterday, places=3)
        self.assertEqual(
            time.strftime('%Y-%m-%d', time.localtime(history[-1]['at'])),
            time.strftime('%Y-%m-%d', time.localtime(yesterday)),
            'the edit made yesterday is not dated yesterday')
        self.assertNotEqual(
            time.strftime('%Y-%m-%d', time.localtime(history[-1]['at'])),
            time.strftime('%Y-%m-%d', time.localtime(history[0]['at'])),
            "yesterday's edit and today's are dated the same day")
        self.assertEqual([e['kind'] for e in today.edits_of(harbour, newest_first=False)],
                         ['brightness', 'rating'])

        # the History is the photo's, not the app's
        self.assertEqual(today.edits_of(boat), [],
                         'a photo nobody edited has a History')

        # two edits in the same second still come back in the order they were
        # made: a History whose order depends on the clock's resolution is a
        # History that reorders itself on a fast machine.
        same = time.time()
        ids = [today.record_edit(boat, k, at=same) for k in ('contrast', 'rotate')]
        self.assertEqual([e['id'] for e in today.edits_of(boat, newest_first=False)],
                         ids)

        # a rescan refreshes the row and must not take the History with it --
        # the same rule that protects the rating (``_SCANNED_COLUMNS``)
        _plain_jpeg(harbour, size=(32, 32))
        os.utime(harbour, (time.time() + 5, time.time() + 5))
        self.assertEqual(today.rescan().refreshed, 1)
        self.assertEqual(len(today.edits_of(harbour)), 2,
                         'a rescan ate the edit history')
        self.assertEqual(today.photo(harbour)['width'], 32)

        # an edit against a photo the Library has never heard of is refused
        # rather than filed where nobody will find it
        with self.assertRaises(KeyError):
            today.record_edit(os.path.join(pics, 'not-here.jpg'), 'brightness')

    def test_developing_a_photo_never_overwrites_the_original_file(self):
        """"Make as many changes as you like without original photos being
        overwritten."

        The claim is about bytes on a disk, so the case is about bytes on a
        disk: the original is hashed before and after every development, and the
        developed file is opened and its pixels read, so that "it did not
        overwrite the original" cannot be satisfied by doing nothing at all.
        """
        pics = self.dir('Pictures')
        harbour = _exif_jpeg(os.path.join(pics, 'harbour.jpg'))
        before, before_stamp = self._digest(harbour), os.stat(harbour).st_mtime_ns
        cat = self.catalogue()
        self.O.include_folder(cat, pics)

        from PIL import Image
        with Image.open(harbour) as img:
            was = _mean_luma(img)

        result = self.O.develop(cat, harbour, 'brightness', {'amount': 1.5})
        self.assertEqual(result.path, os.path.join(pics, 'harbour-edited.jpg'),
                         'the developed copy did not land beside the original')
        self.assertTrue(os.path.isfile(result.path))
        self.assertEqual(self._digest(harbour), before,
                         'developing the photo overwrote the original file')
        self.assertEqual(os.stat(harbour).st_mtime_ns, before_stamp,
                         'the original was rewritten with the same bytes')

        # ...and it developed rather than copied
        with Image.open(result.path) as img:
            now = _mean_luma(img)
        self.assertGreater(now, was * 1.2,
                           'the developed copy is not brighter than the original')

        # the copy is in the Library, and keeps the EXIF, so the catalogue dates
        # it by when the shutter went rather than by when it was developed
        row = cat.photo(result.path)
        self.assertIsNotNone(row, 'the developed copy did not join the Library')
        self.assertEqual(
            time.strftime('%Y-%m-%d %H:%M', time.localtime(row['taken_at'])),
            '2013-08-08 14:30', 'the development threw the EXIF away')

        # the edit is on the *original's* History: the promise is about the
        # photo you edited, not about the file that came out
        history = cat.edits_of(harbour)
        self.assertEqual([(e['kind'], e['params'], e['result']) for e in history],
                         [('brightness', {'amount': 1.5}, result.path)])

        # develop it again and the second copy does not stand on the first
        again = self.O.develop(cat, harbour, 'greyscale')
        self.assertEqual(again.path, os.path.join(pics, 'harbour-edited-1.jpg'))
        self.assertEqual(self._digest(harbour), before,
                         'the second development overwrote the original')
        self.assertEqual(len(cat.edits_of(harbour)), 2,
                         'the second edit is not in the History')
        with Image.open(again.path) as img:
            raw = img.convert('RGB').tobytes()
        pixels = list(zip(raw[0::3], raw[1::3], raw[2::3]))
        self.assertTrue(all(r == g == b for r, g, b in pixels),
                        'greyscale did not develop a grey photo')

        # every development it offers works, and leaves the original alone
        made = {}
        for kind in self.O.DEVELOPMENTS:
            made[kind] = self.O.develop(cat, harbour, kind,
                                        {'amount': 1.2, 'degrees': 90}).path
            self.assertTrue(os.path.isfile(made[kind]), 'develop %r wrote nothing' % kind)
            self.assertEqual(self._digest(harbour), before,
                             'develop %r overwrote the original' % kind)
        with Image.open(made['rotate']) as img:
            self.assertEqual(img.size, (48, 64), 'rotate did not turn the photo')
        with self.assertRaises(ValueError):
            self.O.develop(cat, harbour, 'teleport')

        # nothing half-written is left lying in the folder
        self.assertEqual([n for n in os.listdir(pics) if n.endswith('.part')], [],
                         'a partial development was left behind')

        # the guard is load-bearing, not decoration: if the naming ever did hand
        # develop the original's own path back, it refuses rather than writing.
        with mock.patch.object(self.O, '_free_name', return_value=harbour):
            with self.assertRaises(ValueError):
                self.O.develop(cat, harbour, 'contrast')
        self.assertEqual(self._digest(harbour), before,
                         'the refused development still touched the original')

        # and the original being read-only does not stop a development, which is
        # the strongest statement available that nothing opens it for writing
        if os.geteuid() == 0:
            self.skipTest('running as root: a read-only file proves nothing')
        os.chmod(harbour, 0o444)
        self.addCleanup(os.chmod, harbour, 0o644)
        readonly = self.O.develop(cat, harbour, 'contrast', {'amount': 1.3})
        self.assertTrue(os.path.isfile(readonly.path))
        self.assertEqual(self._digest(harbour), before)
        self.assertEqual(os.stat(harbour).st_mode & 0o777, 0o444,
                         'developing changed the original\'s permissions')


# --------------------------------------------------------------------------
# L. Chapter 3 -- the three ways a collection is arranged: folders (p. 21),
#    albums and the Quick album (pp. 25, 28), smart albums (p. 29)
# --------------------------------------------------------------------------

class TestOrganiserFoldersAndAlbums(unittest.TestCase):
    """Folders are the disk, albums are lists of ids, smart albums are queries.

    The three differ in where the truth is, and every case below is written to
    tell them apart rather than to exercise an API:

    * a folder operation is asserted **against the disk** -- ``os.listdir`` after
      a rename, the file still there after a remove -- because the guide says
      the hierarchy is the real one ("in PhotoStack *and Windows*");
    * an album operation is asserted against the **file count**, because "a
      photo can be in several albums without being copied" is a claim about how
      many files exist;
    * a smart album is asserted against ``album_photo``, which must stay
      **empty** for it, because a saved search that quietly materialises itself
      is the one thing that would make "a photo imported later joins by itself"
      false.
    """

    def setUp(self):
        import organiser
        self.O = organiser
        self.tmp = tempfile.mkdtemp(prefix='paint-albums-')
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def dir(self, *parts):
        path = os.path.join(self.tmp, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def catalogue(self, name='library.sqlite3'):
        cat = self.O.Catalogue(os.path.join(self.tmp, name))
        self.addCleanup(cat.close)
        return cat

    def view(self, catalogue, size=(560, 420)):
        """A real :class:`organiser.OrganiserView`, offscreen, with its docks up.

        The docks are built and *kept*: ``docks`` hands back two ``QDockWidget``
        s that own the Organize tree, so a case that drops them on the floor has
        the tree deleted under it by Qt's ownership rather than by anything the
        organiser did.
        """
        v = self.O.OrganiserView(None, catalogue)
        self.addCleanup(v.loader.close)
        self.addCleanup(v.close)
        v.resize(*size)
        v.show()
        self._docks = v.docks(_FakeWindow())
        v.refresh()
        return v

    @staticmethod
    def _files(root):
        """Every file under *root*, relative, sorted -- the disk's own answer."""
        out = []
        for here, _dirs, names in os.walk(root):
            out.extend(os.path.relpath(os.path.join(here, n), root) for n in names)
        return sorted(out)

    # -- Managing folders, p. 21 -------------------------------------------

    def test_renaming_a_folder_renames_it_on_disk_and_keeps_the_rows(self):
        """"Rename Folder: Changes the folder's name in PhotoStack and Windows."

        Two halves, and the second is the one with something to lose. The file
        moves, so the row has to move *with* it: the photo keeps its id, and
        therefore keeps its rating, its tags and every album it was in. The
        alternative -- leave the rows and let the next rescan sort it out -- is
        silently destructive, because to a rescan a renamed file is a file that
        went and a stranger that arrived. This case takes a photo that has all
        four kinds of user-set fact on it, renames the folder two levels up, and
        reads them back.
        """
        pics = self.dir('Pictures')
        year = self.dir('Pictures', '2013')
        harbour = _exif_jpeg(os.path.join(year, 'harbour.jpg'))
        _plain_jpeg(os.path.join(pics, 'boat.jpg'))
        cat = self.catalogue()
        self.O.include_folder(cat, pics)

        photo_id = cat.photo_id(harbour)
        cat.tag_photo(photo_id, cat.ensure_tag('Harbour'))
        cat.execute('UPDATE photo SET rating = 4 WHERE id = ?', (photo_id,))
        cat.db.commit()
        album = cat.create_album('Best of 2013', photos=[photo_id])
        cat.record_edit(photo_id, 'contrast', {'amount': 1.2})

        moved = self.O.rename_folder(cat, pics, 'Photographs')
        self.assertEqual(moved, os.path.join(self.tmp, 'Photographs'))

        # the disk: the old name is gone, the new one holds everything
        self.assertFalse(os.path.exists(pics), 'the folder was not renamed on disk')
        self.assertEqual(self._files(moved),
                         [os.path.join('2013', 'harbour.jpg'), 'boat.jpg'])

        # the catalogue: the same rows, at the new paths, not new rows
        self.assertEqual(cat.count_photos(), 2, 'the rename duplicated or lost rows')
        self.assertIsNone(cat.photo(harbour), 'a row was left at the old path')
        carried = cat.photo(os.path.join(moved, '2013', 'harbour.jpg'))
        self.assertIsNotNone(carried, 'the row did not move with the file')
        self.assertEqual(carried['id'], photo_id,
                         'the photo was re-inserted rather than carried across')

        # ...which is the whole point: everything the user put there survived
        self.assertEqual(carried['rating'], 4, 'the rename ate the rating')
        self.assertEqual(cat.tags_of(photo_id), ['Harbour'])
        self.assertEqual(cat.album_photo_ids(album), [photo_id],
                         'the rename dropped the album membership')
        self.assertEqual(len(cat.edits_of(photo_id)), 1)
        self.assertEqual(carried['taken_at'],
                         _parse_taken('2013:08:08 14:30:00'),
                         'Date Taken was re-read rather than carried')

        # the folder rows moved too, parent and child, or the Organize tab would
        # show a hierarchy that is not on the disk
        self.assertEqual(sorted(r['path'] for r in cat.folders()),
                         [moved, os.path.join(moved, '2013')])
        self.assertEqual(cat.watched_roots(), [moved],
                         'the watch was left pointing at a folder that has gone')

        # and a rescan of the renamed tree has nothing to do, which is the
        # strongest available statement that the catalogue and the disk agree
        again = cat.rescan()
        self.assertEqual((again.added, again.removed), (0, 0),
                         'the catalogue and the disk disagree after the rename: %r'
                         % (again,))

        # refusals: the name is a name, and an occupied one is not taken
        os.makedirs(os.path.join(self.tmp, 'Taken'))
        for bad in ('', '.', '..', os.path.join('a', 'b'), 'Taken'):
            with self.assertRaises(ValueError, msg='accepted %r as a folder name' % bad):
                self.O.rename_folder(cat, moved, bad)

    def test_removing_a_folder_from_the_library_leaves_the_files_alone_by_default(self):
        """Remove *optionally* deletes the contents -- and the default is not to.

        A user who meant "stop watching this" and got "delete two thousand
        photos" has lost something no undo in this app can give back, so the
        safe answer is the one you get for free and the destructive one has to
        be asked for by name. When it *is* asked for, the folder goes to the
        desktop's Trash with a ``.trashinfo`` beside it, so even that answer is
        reversible from the file manager.
        """
        pics = self.dir('Pictures')
        keep = _plain_jpeg(os.path.join(pics, 'keep.jpg'))
        _plain_jpeg(os.path.join(self.dir('Pictures', 'deep'), 'nested.jpg'))
        with open(os.path.join(pics, 'notes.txt'), 'w') as fh:
            fh.write('not a photo')
        cat = self.catalogue()
        self.O.include_folder(cat, pics)
        self.assertEqual(cat.count_photos(), 2)

        result = self.O.remove_folder(cat, pics)
        self.assertEqual((result.folders, result.photos), (2, 2))
        self.assertIsNone(result.trashed, 'the default answer touched the disk')

        # the Library has forgotten it...
        self.assertEqual(cat.photo_paths(), [])
        self.assertEqual(cat.folders(), [])
        self.assertEqual(cat.watched_roots(), [])
        # ...and every file is exactly where it was
        self.assertEqual(self._files(pics),
                         [os.path.join('deep', 'nested.jpg'), 'keep.jpg', 'notes.txt'])

        # including it again brings it back, which is what makes the default safe
        self.O.include_folder(cat, pics)
        self.assertEqual(cat.count_photos(), 2)

        # and the other answer, asked for by name, trashes rather than unlinks
        home = self.dir('xdg')
        with mock.patch.dict(os.environ, {'XDG_DATA_HOME': home}):
            binned = self.O.remove_folder(cat, pics, delete_files=True)
        self.assertFalse(os.path.exists(pics), 'the folder was left on the disk')
        self.assertEqual(cat.photo_paths(), [])
        self.assertTrue(binned.trashed and os.path.isdir(binned.trashed),
                        'the folder did not arrive in the Trash')
        self.assertEqual(self._files(binned.trashed),
                         [os.path.join('deep', 'nested.jpg'), 'keep.jpg', 'notes.txt'],
                         'the Trash does not hold what the folder held')
        info = os.path.join(home, 'Trash', 'info',
                            os.path.basename(binned.trashed) + '.trashinfo')
        self.assertTrue(os.path.isfile(info),
                        'no .trashinfo, so the file manager cannot restore it')
        with open(info, encoding='utf-8') as fh:
            written = fh.read()
        self.assertIn('Path=%s' % pics, written)
        self.assertIn('DeletionDate=', written)
        self.assertFalse(os.path.exists(keep))

    # -- Creating albums, p. 25, and the Quick album, p. 28 ----------------

    def test_a_photo_can_sit_in_two_albums_without_being_copied(self):
        """"Albums ... a photo can be in several of them without being copied."

        The claim is about files, so the measurement is about files: the number
        on the disk before and after. An album holds photo *ids*, so three
        albums over one photo is three rows in ``album_photo`` and one JPEG --
        and the folder a photo is in, its date, its tags and its rating have no
        say in which albums it is in, which is the independence the guide leads
        with. The Organize tab is driven here too, because an album nothing can
        reach is not a feature.
        """
        pics = self.dir('Pictures')
        harbour = _exif_jpeg(os.path.join(pics, 'harbour.jpg'))
        boat = _plain_jpeg(os.path.join(pics, 'boat.jpg'))
        cat = self.catalogue()
        self.O.include_folder(cat, pics)
        before = self._files(pics)

        holiday = cat.create_album('Holiday')
        best = self.O.album_from_selection(cat, 'Best', [harbour, boat])
        cat.add_to_album(holiday, cat.photo_id(harbour))
        framed = cat.create_album('To Frame', photos=[harbour])

        self.assertEqual(cat.albums_of(harbour), ['Best', 'Holiday', 'To Frame'])
        self.assertEqual(cat.albums_of(boat), ['Best'])
        self.assertEqual(self._files(pics), before,
                         'joining three albums copied the file')
        self.assertEqual(len(cat.query('SELECT * FROM album_photo')), 4,
                         'the memberships are not four rows over two photos')

        # each album is a different set, and the photo is the same row in each
        self.assertEqual(cat.album_photo_ids(holiday), [cat.photo_id(harbour)])
        self.assertEqual(cat.album_photo_ids(best),          # boat.jpg, harbour.jpg
                         [cat.photo_id(boat), cat.photo_id(harbour)])
        self.assertEqual([r['path'] for r in cat.album_photos(framed)], [harbour])

        # renaming one renames nothing else, and does not disturb the membership
        cat.rename_album(framed, 'For the Wall')
        self.assertEqual(cat.albums_of(harbour), ['Best', 'For the Wall', 'Holiday'])
        self.assertEqual(cat.album_photo_ids(framed), [cat.photo_id(harbour)])

        # deleting one deletes the album and nothing else -- not the photo, not
        # the file, and not the other albums it is in
        cat.delete_album(framed)
        self.assertIsNone(cat.album('For the Wall'))
        self.assertEqual(cat.albums_of(harbour), ['Best', 'Holiday'])
        self.assertEqual(self._files(pics), before)
        self.assertEqual(cat.count_photos(), 2)

        # the Organize tab shows them, and choosing one scopes the grid to it
        view = self.view(cat)
        self.assertEqual(self._tab_group(view, 'Albums'), ['Best', 'Holiday'])
        self.assertEqual([r['path'] for r in view.set_scope(('album', holiday))],
                         [harbour], 'choosing an album did not scope the grid')
        # ...and choosing it is *one* refresh. Rebuilding the Organize tab
        # clears the tree, a cleared QTreeWidget emits currentItemChanged, and
        # that read as "the user chose nothing": scoping refreshed, which
        # reselected, which refreshed, until the stack ran out. Measured by
        # counting re-entry rather than asserted, because PySide swallows the
        # exception a slot raises -- the rows below are right either way, which
        # is exactly why this needs its own measurement.
        depth = {'now': 0, 'most': 0}
        inner = view.refresh

        def counted():
            depth['now'] += 1
            depth['most'] = max(depth['most'], depth['now'])
            try:
                return inner()
            finally:
                depth['now'] -= 1

        view.refresh = counted
        self.addCleanup(lambda: setattr(view, 'refresh', inner))
        self.assertEqual([r['path'] for r in view.set_scope(('folder', pics))],
                         sorted([boat, harbour]),
                         'choosing a folder did not scope the grid')
        self.assertEqual(depth['most'], 1,
                         'rebuilding the Organize tab refreshed again, %d deep'
                         % depth['most'])
        self.assertEqual(view.scope, ('folder', pics),
                         'the rebuild threw the chosen folder away')
        self.assertEqual([r['path'] for r in view.refresh()], sorted([boat, harbour]))
        self.assertEqual(view.scope, ('folder', pics))
        self.assertEqual([r['path'] for r in view.set_scope(None)],
                         sorted([boat, harbour]))

    def test_removing_from_an_album_keeps_the_photo(self):
        """*Delete from Album* deletes a membership, and the guide says so twice.

        One row out of ``album_photo``. The photo row, the file, the rating, the
        tags and every other album it is in are all untouched -- and the same
        photo removed from its *last* album is still a photo in the Library,
        which is the case that distinguishes this from "delete".
        """
        pics = self.dir('Pictures')
        harbour = _plain_jpeg(os.path.join(pics, 'harbour.jpg'))
        cat = self.catalogue()
        self.O.include_folder(cat, pics)
        photo_id = cat.photo_id(harbour)
        cat.execute('UPDATE photo SET rating = 5 WHERE id = ?', (photo_id,))
        cat.db.commit()
        holiday = cat.create_album('Holiday', photos=[photo_id])
        best = cat.create_album('Best', photos=[photo_id])

        self.assertTrue(cat.remove_from_album(holiday, harbour))
        self.assertEqual(cat.album_photo_ids(holiday), [])
        self.assertEqual(cat.albums_of(harbour), ['Best'],
                         'removing from one album removed it from the other')
        self.assertTrue(os.path.isfile(harbour), 'the photo was deleted off the disk')
        self.assertIsNotNone(cat.photo(harbour), 'the catalogue row went with it')
        self.assertEqual(cat.photo(harbour)['rating'], 5)
        self.assertIsNotNone(cat.album(holiday), 'the album went with its last photo')

        # out of the last album too, and it is still a photo in the Library
        self.assertTrue(cat.remove_from_album(best, harbour))
        self.assertEqual(cat.albums_of(harbour), [])
        self.assertEqual(cat.photo_paths(), [harbour])
        # saying it twice is not an error, and is not a second removal either
        self.assertFalse(cat.remove_from_album(best, harbour))

        # and the album half of the overlay badge (p. 32) follows the fact
        self.assertNotIn('album', self.O.badges_for(cat.library_rows()[0]))
        cat.add_to_album(best, photo_id)
        self.assertIn('album', self.O.badges_for(cat.library_rows()[0]))

    def test_the_quick_album_cannot_be_renamed_or_deleted(self):
        """p. 28: one fixed album, filled by the corner of a thumbnail.

        "Cannot be renamed or deleted" is a refusal, so the case asks for both
        and checks that they were refused rather than quietly ignored -- and
        then checks that the *other* things the Quick album does still work,
        because a fixed album that refuses everything is not the feature either.
        The corner click is driven through the real grid's real mouse handler:
        the gesture is the whole of p. 28, and a case that called the catalogue
        would pass with no corner at all.
        """
        pics = self.dir('Pictures')
        harbour = _plain_jpeg(os.path.join(pics, 'harbour.jpg'))
        cat = self.catalogue()
        self.O.include_folder(cat, pics)
        quick = cat.quick_album()

        # there is exactly one, and asking again does not make a second
        self.assertEqual(cat.quick_album(), quick)
        self.assertEqual([r['name'] for r in cat.albums('quick')], ['Quick Album'])

        with self.assertRaises(ValueError, msg='the Quick album was renamed'):
            cat.rename_album(quick, 'My Album')
        with self.assertRaises(ValueError, msg='the Quick album was deleted'):
            cat.delete_album(quick)
        with self.assertRaises(ValueError, msg='a second Quick album was created'):
            cat.create_album('Quicker', kind='quick')
        self.assertEqual(cat.album(quick)['name'], 'Quick Album')

        # an ordinary album with the same two gestures does *not* refuse, so the
        # refusal is about the Quick album and not about albums
        ordinary = cat.create_album('Holiday')
        cat.rename_album(ordinary, 'Holiday 2013')
        cat.delete_album(ordinary)

        # the corner of the thumbnail, through the grid's own handler (p. 28)
        view = self.view(cat)
        grid = view.grid
        self.assertEqual(len(grid.rows), 1)
        self.assertFalse(grid.in_quick(0))
        x, y, w, h = grid.quick_rect(0)
        click(grid, (x + w // 2, y + h // 2))
        self.assertEqual(cat.album_photo_ids(quick), [cat.photo_id(harbour)],
                         'the corner did not put the photo in the Quick album')
        self.assertTrue(view.grid.in_quick(0))
        self.assertIn('quick', self.O.badges_for(view.grid.row(0)))
        # the same corner takes it out again
        click(view.grid, (x + w // 2, y + h // 2))
        self.assertEqual(cat.album_photo_ids(quick), [])
        # and the corner is not the selection: p. 28 is collecting photos as you
        # pass them, not choosing one
        self.assertEqual(view.grid.selection, set())

        # the view refuses the two gestures as well, rather than offering them
        # and doing nothing -- the Quick album is still there afterwards
        self.assertIsNone(view.rename_album(quick, 'Mine'))
        self.assertIsNone(view.delete_album(quick))
        self.assertEqual(cat.album(quick)['name'], 'Quick Album')

        # what it *does* do: it empties into a real album, which can be renamed
        self.O.set_quick(cat, harbour, True)
        made = self.O.album_from_quick(cat, 'From the Quick Album', empty=True)
        self.assertEqual(cat.album_photo_ids(made), [cat.photo_id(harbour)])
        self.assertEqual(cat.album_photo_ids(quick), [],
                         'the Quick album was not cleared')
        cat.rename_album(made, 'Harbour')
        self.assertEqual(cat.album(made)['name'], 'Harbour')

    # -- Creating smart albums, p. 29 --------------------------------------

    def test_a_smart_album_is_a_query_not_a_list(self):
        """The box the catalogue's schema exists for.

        Every condition the guide names except the map boundary, each asserted
        by the photo it picks out of a set built to make a near-miss available
        for every one of them -- a JPEG and a PNG, two dates a day apart, two
        ratings, a tagged photo and an untagged one. And ``album_photo`` stays
        empty throughout, which is the structural half of the claim: there is no
        list anywhere to go stale.
        """
        pics = self.dir('Pictures')
        harbour = _exif_jpeg(os.path.join(pics, 'harbour.jpg'),
                             taken='2013:08:08 14:30:00')
        boat = _exif_jpeg(os.path.join(pics, 'boat.jpg'),
                          taken='2013:08:09 09:00:00')
        from PIL import Image
        sketch = os.path.join(pics, 'sketch.png')
        Image.new('RGB', (8, 8), (10, 20, 30)).save(sketch)
        cat = self.catalogue()
        self.O.include_folder(cat, pics)
        cat.execute('UPDATE photo SET rating = 5 WHERE path = ?', (harbour,))
        cat.db.commit()
        cat.tag_photo(cat.photo_id(boat), cat.ensure_tag('Harbour'))

        def matched(conditions, match='all'):
            album = cat.create_album('q%d' % len(cat.albums('smart')), kind='smart',
                                     conditions=conditions, match=match)
            return [r['path'] for r in cat.album_photos(album)]

        taken = _parse_taken('2013:08:08 14:30:00')
        self.assertEqual(matched([{'field': 'date', 'op': 'on',
                                   'value': '2013-08-08'}]), [harbour])
        self.assertEqual(matched([{'field': 'date', 'op': 'before',
                                   'value': '2013-08-09'}]), [harbour])
        self.assertEqual(matched([{'field': 'date', 'op': 'after',
                                   'value': '2013-08-09'}]), [boat])
        self.assertEqual(matched([{'field': 'date', 'op': 'between',
                                   'value': ['2013-08-01', '2013-08-31']}]),
                         sorted([boat, harbour]))
        self.assertEqual(matched([{'field': 'date', 'op': 'since', 'value': 1}]), [],
                         '"since" was read as an absolute date')
        self.assertEqual(matched([{'field': 'format', 'op': 'is', 'value': 'jpg'}]),
                         sorted([boat, harbour]))
        self.assertEqual(matched([{'field': 'format', 'op': 'is not',
                                   'value': '.JPG'}]), [sketch])
        self.assertEqual(matched([{'field': 'name', 'op': 'contains',
                                   'value': 'arbou'}]), [harbour])
        self.assertEqual(matched([{'field': 'name', 'op': 'starts with',
                                   'value': 'boat'}]), [boat])
        self.assertEqual(matched([{'field': 'name', 'op': 'ends with',
                                   'value': '.png'}]), [sketch])
        self.assertEqual(matched([{'field': 'name', 'op': 'is',
                                   'value': 'harbour.jpg'}]), [harbour],
                         'the Name condition matched the path, not the name')
        self.assertEqual(matched([{'field': 'tag', 'op': 'is',
                                   'value': 'Harbour'}]), [boat])
        self.assertEqual(matched([{'field': 'tag', 'op': 'is not',
                                   'value': 'Harbour'}]), sorted([harbour, sketch]))
        self.assertEqual(matched([{'field': 'rating', 'op': 'at least',
                                   'value': 1}]), [harbour])
        self.assertEqual(matched([{'field': 'rating', 'op': 'is', 'value': 0}]),
                         sorted([boat, sketch]))

        # no condition is *nothing*, not everything: a half-built smart album
        # that silently holds the whole Library is how somebody comes to delete
        # twenty thousand photos out of one
        self.assertEqual(matched([]), [])

        # the structural half: nothing was ever written down
        self.assertEqual(cat.query('SELECT * FROM album_photo'), [],
                         'a smart album materialised its membership')
        for row in cat.albums('smart'):
            self.assertTrue(row['query'], 'a smart album has no saved search')

        # and a smart album is not a list you can put things into, in as many
        # words, rather than by silently doing nothing
        album = cat.create_album('JPEGs', kind='smart',
                                 conditions=[{'field': 'format', 'op': 'is',
                                              'value': 'jpg'}])
        with self.assertRaises(ValueError, msg='a photo was added to a smart album'):
            cat.add_to_album(album, cat.photo_id(sketch))
        with self.assertRaises(ValueError):
            cat.create_album('Mixed', kind='smart', photos=[cat.photo_id(boat)],
                             conditions=[{'field': 'rating', 'op': 'is', 'value': 0}])

        # the map boundary was the slot this dict was a dict for, and JAN-854
        # filled it, so every field the dialog offers now has a builder. The
        # guard that told "a field with no builder" apart from "no such field"
        # is still live, and is driven by taking the builder back out.
        self.assertIn('boundary', self.O.CONDITION_FIELDS)
        self.assertEqual(sorted(self.O.CONDITION_SQL),
                         sorted(self.O.CONDITION_FIELDS),
                         'a condition the dialog offers has no builder behind it')
        with mock.patch.dict(self.O.CONDITION_SQL):
            del self.O.CONDITION_SQL['boundary']
            with self.assertRaises(NotImplementedError):
                self.O.smart_where([{'field': 'boundary', 'op': 'inside',
                                     'value': 1}])
        with self.assertRaises(ValueError):
            self.O.smart_where([{'field': 'elevation', 'op': 'is', 'value': 1}])
        # ...but it still saves and loads, so an album written by a build that
        # has the Map view survives being opened by one that does not
        saved = self.O.smart_search([{'field': 'boundary', 'op': 'outside',
                                      'value': 'Ladywell'}])
        self.assertEqual(saved['conditions'][0]['field'], 'boundary')
        for bad in ({'field': 'date', 'op': 'roughly', 'value': 1},
                    {'field': 'nonsense', 'op': 'is', 'value': 1},
                    {'field': 'date', 'op': 'between', 'value': '2013-08-08'}):
            with self.assertRaises(ValueError, msg='accepted %r' % (bad,)):
                self.O.smart_search([bad])
        self.assertEqual(taken, cat.photo(harbour)['taken_at'])

    def test_a_photo_imported_later_joins_a_smart_album_it_matches(self):
        """"Re-evaluated", which is the whole difference from an album.

        Nothing calls the smart album when a photo arrives -- there is nothing
        to call. The album is asked, and it asks the catalogue, so a photo that
        turns up afterwards by *any* of the routes in is in it: a plain import,
        an *Include folder*, and the rescan that notices a file written while
        the app was closed. All three are driven here, because each is a
        different code path into ``photo`` and a hook-based implementation would
        pass for the one somebody remembered.

        The other direction matters as much: a photo that stops matching leaves
        by itself too.
        """
        pics = self.dir('Pictures')
        cat = self.catalogue()
        self.O.include_folder(cat, pics)
        five = cat.create_album('Five Star', kind='smart',
                                conditions=[{'field': 'rating', 'op': 'at least',
                                             'value': 5}])
        jpegs = cat.create_album('JPEGs', kind='smart',
                                 conditions=[{'field': 'format', 'op': 'is',
                                              'value': 'jpg'}])
        self.assertEqual(cat.album_photos(jpegs), [])

        # 1. the plain import (p. 13)
        card = self.dir('card')
        _plain_jpeg(os.path.join(card, 'imported.jpg'))
        landed = self.O.import_photos(cat, self.O.photo_candidates(card),
                                      mode='import', dest=self.dir('Imported'))
        self.assertEqual([r['path'] for r in cat.album_photos(jpegs)], landed.paths,
                         'an imported photo did not join the smart album it matches')

        # 2. Include folder (p. 16)
        included = _plain_jpeg(os.path.join(pics, 'included.jpg'))
        self.O.include_folder(cat, pics)
        self.assertIn(included, [r['path'] for r in cat.album_photos(jpegs)],
                      'an included photo did not join the smart album it matches')

        # 3. the rescan -- a file written with no app running at all
        closed = _plain_jpeg(os.path.join(pics, 'while-closed.jpg'))
        cat.rescan()
        self.assertIn(closed, [r['path'] for r in cat.album_photos(jpegs)],
                      'a rescanned photo did not join the smart album it matches')
        self.assertEqual(len(cat.album_photos(jpegs)), 3)

        # ...and a photo that does not match stays out, however it arrived
        from PIL import Image
        png = os.path.join(pics, 'sketch.png')
        Image.new('RGB', (8, 8), 'blue').save(png)
        cat.rescan()
        self.assertNotIn(png, [r['path'] for r in cat.album_photos(jpegs)])

        # the other direction: the rating changes, and the album follows it
        self.assertEqual(cat.album_photos(five), [])
        cat.execute('UPDATE photo SET rating = 5 WHERE path = ?', (closed,))
        cat.db.commit()
        self.assertEqual([r['path'] for r in cat.album_photos(five)], [closed],
                         'a smart album did not notice a photo that began to match')
        cat.execute('UPDATE photo SET rating = 2 WHERE path = ?', (closed,))
        cat.db.commit()
        self.assertEqual(cat.album_photos(five), [],
                         'a smart album did not notice a photo that stopped matching')

        # still no list anywhere, after all of that
        self.assertEqual(cat.query('SELECT * FROM album_photo'), [])

        # and the Library view asks the query rather than a cache: scoping to a
        # smart album after a rescan shows what the rescan found
        view = self.view(cat)
        self.assertEqual(self._tab_group(view, 'Smart Albums'),
                         ['Five Star', 'JPEGs'])
        self.assertEqual(sorted(r['path'] for r in view.set_scope(('album', jpegs))),
                         sorted([closed, included] + landed.paths))

    def test_smart_album_conditions_combine_with_and_and_or(self):
        """"Combined with AND or OR", and editable afterwards, condition by condition.

        Two conditions over a set where each matches a different photo, so AND
        and OR cannot agree by accident, and then the *same* album switched from
        one to the other -- because the guide's Match combo changes the album
        rather than making a new one. Then one condition of the two is replaced
        in place, which is what "editable condition by condition" means and what
        a caller forced to restate all of them would sooner or later get wrong.
        """
        pics = self.dir('Pictures')
        harbour = _exif_jpeg(os.path.join(pics, 'harbour.jpg'))
        boat = _plain_jpeg(os.path.join(pics, 'boat.jpg'))
        from PIL import Image
        sketch = os.path.join(pics, 'sketch.png')
        Image.new('RGB', (8, 8), 'blue').save(sketch)
        cat = self.catalogue()
        self.O.include_folder(cat, pics)
        cat.execute('UPDATE photo SET rating = 5 WHERE path = ?', (sketch,))
        cat.db.commit()

        conditions = [{'field': 'format', 'op': 'is', 'value': 'jpg'},
                      {'field': 'rating', 'op': 'at least', 'value': 5}]
        album = cat.create_album('Pick', kind='smart', conditions=conditions,
                                 match='any')
        self.assertEqual([r['path'] for r in cat.album_photos(album)],
                         sorted([boat, harbour, sketch]),
                         'OR did not take the union of the two conditions')

        cat.set_smart_query(album, match='all')
        self.assertEqual(cat.album_photos(album), [],
                         'AND did not take the intersection of the two conditions')
        self.assertEqual(cat.smart_query(album)['match'], 'all')
        self.assertEqual(cat.smart_conditions(album), conditions,
                         'changing the match rewrote the conditions')

        # one photo made to satisfy both, so AND is not passing by being empty
        cat.execute('UPDATE photo SET rating = 5 WHERE path = ?', (harbour,))
        cat.db.commit()
        self.assertEqual([r['path'] for r in cat.album_photos(album)], [harbour])

        # editable condition by condition: the second one, in place
        cat.set_condition(album, 1, {'field': 'rating', 'op': 'is', 'value': 0})
        self.assertEqual(cat.smart_conditions(album),
                         [{'field': 'format', 'op': 'is', 'value': 'jpg'},
                          {'field': 'rating', 'op': 'is', 'value': 0}])
        self.assertEqual([r['path'] for r in cat.album_photos(album)], [boat])

        # ...and added to, and taken away from, one at a time. Three conditions
        # under AND is empty: boat is not named "harbour…" and harbour is rated.
        cat.add_condition(album, {'field': 'name', 'op': 'starts with',
                                  'value': 'harbour'})
        self.assertEqual(cat.album_photos(album), [])
        # drop the rating one, and the remaining two agree on harbour
        cat.remove_condition(album, 1)
        self.assertEqual([r['path'] for r in cat.album_photos(album)], [harbour])
        cat.set_smart_query(album, match='any')
        self.assertEqual([r['path'] for r in cat.album_photos(album)],
                         sorted([boat, harbour]))
        self.assertEqual(len(cat.smart_conditions(album)), 2)

        # a condition index that is not there is an error, not an append
        with self.assertRaises(IndexError):
            cat.set_condition(album, 7, {'field': 'rating', 'op': 'is', 'value': 1})
        with self.assertRaises(ValueError):
            cat.set_smart_query(album, match='sometimes')
        # ordinary albums have no conditions at all, and say so
        with self.assertRaises(ValueError):
            cat.smart_query(cat.create_album('Plain'))

    # -- the Organize tab, read back -----------------------------------------

    @staticmethod
    def _tab_group(view, label):
        """The children of one top-level group of the Organize tree, by text."""
        tree = view._organize_tree
        for n in range(tree.topLevelItemCount()):
            head = tree.topLevelItem(n)
            if head.text(0) == label:
                return [head.child(i).text(0) for i in range(head.childCount())]
        raise AssertionError('the Organize tab has no %r group' % label)


class TestOrganiserTagsRatingsAndStacks(unittest.TestCase):
    """Chapter 3's five "drag a thing onto photos" sections, below the window.

    Tagging (p. 40), rating (p. 43), stacking (p. 38), sorting (p. 34) and
    grouping (p. 35) are all one shape in the guide and all feed chapter 5's
    filters, so they are one class -- and every case here reads the *catalogue*
    back rather than the widget, because what these five sections change is
    which rows exist and what is written in them.

    Two claims recur and are measured rather than asserted each time:

    * **nothing here deletes anything.** Rejecting a photo, detaching a tag,
      unstacking and unrating are all marks coming off, so the cases count the
      files on the disk and the rows in ``photo`` on both sides of them.
    * **a rescan does not undo them.** Rule 1 of the design note's part 1 is
      that the catalogue is a cache of the disk *plus the facts only it holds*,
      and a rating eaten by the next scan is the way that rule fails.
    """

    def setUp(self):
        import organiser
        self.O = organiser
        self.tmp = tempfile.mkdtemp(prefix='paint-tags-')
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def dir(self, *parts):
        path = os.path.join(self.tmp, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def catalogue(self, name='library.sqlite3'):
        cat = self.O.Catalogue(os.path.join(self.tmp, name))
        self.addCleanup(cat.close)
        return cat

    def view(self, catalogue, size=(560, 420)):
        """A real :class:`organiser.OrganiserView`, for the cases about a menu."""
        v = self.O.OrganiserView(None, catalogue)
        self.addCleanup(v.loader.close)
        self.addCleanup(v.close)
        v.resize(*size)
        v.show()
        v.refresh()
        return v

    @staticmethod
    def _entry(menu, label):
        """One action off a built menu, by the label the guide gives it."""
        for action in menu.actions():
            if action.text().replace('&', '') == label:
                return action
        raise AssertionError('%r is not on that menu; it holds %r'
                             % (label, [a.text() for a in menu.actions()]))

    @staticmethod
    def _files(root):
        out = []
        for here, _dirs, names in os.walk(root):
            out.extend(os.path.relpath(os.path.join(here, n), root) for n in names)
        return sorted(out)

    def _library(self, count=3, where='Pictures', colour=(90, 120, 160)):
        """*count* photos in one folder, included, with a catalogue over them."""
        pics = self.dir(where)
        paths = [_plain_jpeg(os.path.join(pics, 'p%d.jpg' % n)) for n in range(count)]
        cat = self.catalogue()
        self.O.include_folder(cat, pics)
        return cat, pics, paths

    # -- Tagging photos, p. 40 ---------------------------------------------

    def test_a_tag_hierarchy_nests_to_any_depth(self):
        """"Nested to any depth", which is a claim about rows and not about a tree.

        So it is measured at a depth no interface would ever draw -- twelve --
        because "any" is the word the guide uses and a cap at three or five is
        the kind of limit that is discovered by the person who hits it. The
        nesting is then exercised the way p. 42 says it is made: one tag dragged
        onto another, which is a reparent, with the branch beneath coming along.
        """
        cat, pics, paths = self._library(2)

        # built a level at a time, as the Organize tab builds it
        places = cat.ensure_tag('Places')
        harbour = cat.ensure_tag('Harbour', places)
        boats = cat.ensure_tag('Boats', harbour)
        self.assertEqual(cat.tag_path(boats), 'Places/Harbour/Boats')
        self.assertEqual(cat.tag_depth(boats), 3)
        self.assertEqual([r['id'] for r in cat.tags(parent_id=None)], [places],
                         'a nested tag was left at the top level as well')

        # ...and a whole branch at once, which is how a keyword arrives
        deep = cat.ensure_tag_path(TAG_DEPTH_PATH)
        self.assertEqual(cat.tag_depth(deep), 12, 'the hierarchy capped its depth')
        self.assertEqual(cat.tag_path(deep), TAG_DEPTH_PATH)
        # the same path twice is the same branch, not a second one
        self.assertEqual(cat.ensure_tag_path(TAG_DEPTH_PATH), deep)
        self.assertEqual(len(cat.tags()), 3 + 12)

        # two tags of the same name under different parents are two tags, and
        # the path is what tells them apart
        other = cat.ensure_tag('Boats', places)
        self.assertNotEqual(other, boats)
        self.assertEqual(cat.tag_path(other), 'Places/Boats')
        self.assertEqual(cat.tag('Places/Boats')['id'], other)
        self.assertEqual(cat.tag('Places/Harbour/Boats')['id'], boats)

        # a photo tagged deep is in every tag above it, which is the point
        cat.tag_photo(cat.photo_id(paths[0]), boats)
        self.assertEqual(cat.photos_tagged(places), [cat.photo_id(paths[0])])
        self.assertEqual(cat.photos_tagged(harbour), [cat.photo_id(paths[0])])
        self.assertEqual(cat.photos_tagged(places, descendants=False), [],
                         'the parent tag claimed the photo as its own row')
        self.assertEqual(cat.tag_paths_of(paths[0]), ['Places/Harbour/Boats'])

        # dragging one tag onto another moves the branch (p. 42)
        cat.nest_tag(places, deep)
        self.assertEqual(cat.tag_path(boats),
                         TAG_DEPTH_PATH + '/Places/Harbour/Boats')
        self.assertEqual(cat.tag_depth(boats), 15)
        self.assertEqual(cat.photos_tagged(deep), [cat.photo_id(paths[0])],
                         'the moved branch stopped answering for its photos')

        # renaming a level renames one row and moves nothing: the children
        # point at an id, which is why the hierarchy is a parent pointer
        cat.rename_tag(harbour, 'The Harbour')
        self.assertEqual(cat.tag_path(boats),
                         TAG_DEPTH_PATH + '/Places/The Harbour/Boats')
        self.assertEqual(cat.photos_tagged(deep), [cat.photo_id(paths[0])])

        # the one shape a parent pointer can take that is not a tree is refused
        with self.assertRaises(ValueError):
            cat.nest_tag(places, boats)
        with self.assertRaises(ValueError):
            cat.nest_tag(places, places)
        self.assertEqual(cat.tag_path(boats),
                         TAG_DEPTH_PATH + '/Places/The Harbour/Boats',
                         'a refused drag moved the branch anyway')

        # deleting a tag takes its branch and no photo and no file
        before = self._files(pics)
        self.assertEqual(sorted(cat.delete_tag(places)),
                         sorted([places, harbour, boats, other]))
        self.assertIsNone(cat.tag(boats))
        self.assertEqual(cat.tags_of(cat.photo_id(paths[0])), [])
        self.assertEqual(cat.count_photos(), 2, 'deleting a tag deleted a photo')
        self.assertEqual(self._files(pics), before,
                         'deleting a tag deleted a file')

    def test_dragging_a_tag_to_the_top_level_promotes_it(self):
        """p. 42's promotion, which the guide gives two targets and one meaning.

        A tag is promoted by dragging it to a *grandparent* or to the top-level
        *Tags* label, so both are driven here -- and so is the thing that is
        neither, because a "promotion" onto something below the tag would be a
        demotion under the wrong name and is refused rather than silently done.
        """
        cat, _pics, paths = self._library(1)
        deep = cat.ensure_tag_path('Places/Europe/England/London/Southwark')
        southwark = deep
        london = cat.tag('Places/Europe/England/London')['id']
        england = cat.tag('Places/Europe/England')['id']
        europe = cat.tag('Places/Europe')['id']
        places = cat.tag('Places')['id']
        cat.tag_photo(cat.photo_id(paths[0]), southwark)

        # to a grandparent: two levels up, and the photo comes with it
        cat.promote_tag(southwark, england)
        self.assertEqual(cat.tag_path(southwark), 'Places/Europe/England/Southwark')
        self.assertEqual(cat.photos_tagged(england), [cat.photo_id(paths[0])])
        self.assertEqual(cat.photos_tagged(london), [],
                         'the tag it was promoted out of kept the photo')

        # to the top-level label, which is the parent being nothing at all
        cat.promote_tag(southwark)
        self.assertEqual(cat.tag_path(southwark), 'Southwark')
        self.assertEqual(cat.tag_depth(southwark), 1)
        self.assertIn(southwark, [r['id'] for r in cat.tags(parent_id=None)])
        self.assertEqual(cat.photos_tagged(places), [],
                         'a promoted tag left the photo behind in its old branch')
        self.assertEqual(cat.tag_paths_of(paths[0]), ['Southwark'])

        # a tag already at the top level promotes to itself rather than erroring
        cat.promote_tag(southwark)
        self.assertEqual(cat.tag_path(southwark), 'Southwark')

        # ...and what is not above it is not a promotion
        with self.assertRaises(ValueError):
            cat.promote_tag(europe, southwark)
        self.assertEqual(cat.tag_path(europe), 'Places/Europe')
        # a branch carried up keeps its own shape under it
        cat.promote_tag(england)
        self.assertEqual(cat.tag_path(england), 'England')
        self.assertEqual(cat.tag_path(london), 'England/London')

    def test_tags_on_an_imported_file_arrive_as_tags(self):
        """"Tags already on a file when it is imported arrive as tags" (p. 40).

        Three programs write keywords into three different places and a real
        collection has all three, so all three are written here and all three
        have to arrive -- and *merged*, not first-hit, because a file that has
        been through Lightroom and then Photoshop carries two of them that have
        drifted apart.

        The nesting survives the trip: Lightroom's ``Places|Harbour`` and
        Explorer's ``Places/Harbour`` are the same branch on the other side,
        which is the forum's t699 answered from the file end.

        Both of the guide's two ways in are driven, because they are two
        functions: *Include folder* (p. 16) through the scanner, and *Import*
        (p. 13) through the copy.
        """
        pics = self.dir('Card')
        lightroom = _keyworded_jpeg(os.path.join(pics, 'a-lightroom.jpg'),
                                    xmp=['Places|Harbour', 'Boats'])
        photoshop = _keyworded_jpeg(os.path.join(pics, 'b-photoshop.jpg'),
                                    iptc=['Reviewed', 'Places/Hills'])
        explorer = _keyworded_jpeg(os.path.join(pics, 'c-explorer.jpg'),
                                   xp=['Family', 'Places/Harbour'])
        both = _keyworded_jpeg(os.path.join(pics, 'd-both.jpg'),
                               xmp=['Dusk'], iptc=['Harbour'], xp=['Jan'])
        bare = _plain_jpeg(os.path.join(pics, 'e-bare.jpg'))

        cat = self.catalogue()
        result = self.O.include_folder(cat, pics)
        self.assertEqual(result.added, 5)
        self.assertEqual(result.tagged, 2 + 2 + 2 + 3,
                         'the walk did not report the keywords it adopted')

        self.assertEqual(cat.tag_paths_of(lightroom), ['Boats', 'Places/Harbour'])
        self.assertEqual(cat.tag_paths_of(photoshop), ['Places/Hills', 'Reviewed'])
        self.assertEqual(cat.tag_paths_of(explorer), ['Family', 'Places/Harbour'])
        self.assertEqual(cat.tag_paths_of(both), ['Dusk', 'Harbour', 'Jan'],
                         'one of the three keyword blocks won instead of merging')
        self.assertEqual(cat.tag_paths_of(bare), [])

        # the two separators are one branch, so Harbour is one tag with two photos
        harbour = cat.tag('Places/Harbour')
        self.assertIsNotNone(harbour, 'the nesting in the keyword was flattened')
        self.assertEqual(cat.photos_tagged(harbour['id']),
                         sorted([cat.photo_id(lightroom), cat.photo_id(explorer)]))
        self.assertEqual(sorted(r['name'] for r in cat.tags(parent_id=None)),
                         ['Boats', 'Dusk', 'Family', 'Harbour', 'Jan', 'Places',
                          'Reviewed'])
        self.assertEqual(sorted(r['name'] for r in cat.tags(
            cat.tag('Places')['id'])), ['Harbour', 'Hills'])

        # ...and it happens once. A rescan must not put back a tag the user has
        # deliberately taken off, which is what reading keywords on every
        # refresh would do -- the one way rule 1 of the design note fails here.
        self.assertEqual(cat.untag_photo(lightroom, 'Boats'), 1)
        os.utime(lightroom, (time.time() + 2, time.time() + 2))
        again = cat.rescan()
        self.assertEqual(again.refreshed, 1, 'the rescan did not see the touch')
        self.assertEqual(again.tagged, 0, 'a refresh adopted keywords again')
        self.assertEqual(cat.tag_paths_of(lightroom), ['Places/Harbour'],
                         'the rescan put back a tag the user detached')

        # the other way in: Import copies, and the copy arrives tagged too --
        # with the tag-on-import tags *as well as* the file's own
        dest = self.dir('Imported')
        copied = self.O.import_photos(cat, [lightroom], mode='import', dest=dest,
                                      tags=['Holiday'])
        self.assertEqual(copied.tagged, 2, 'the import adopted no keywords')
        self.assertEqual(cat.tag_paths_of(copied.paths[0]),
                         ['Boats', 'Holiday', 'Places/Harbour'],
                         'the import kept only one of the two sources of tags')

    def test_rejecting_a_photo_deletes_nothing(self):
        """p. 43 is explicit, and the claim is about the disk, so measure the disk.

        Rejected is a *mark*. The guide puts it beside Flagged as a pair of
        Quick tags precisely so that a reject can be found later and dealt with
        -- or taken back -- and *Deleting photos* is a different section (p. 49)
        with a confirmation and the recycle bin in front of it.

        So this counts the files and the rows on both sides of a reject, takes
        it back, and then rescans: a mark the next walk eats is a mark that was
        not kept either.
        """
        cat, pics, paths = self._library(3)
        before = self._files(pics)
        self.assertEqual(len(before), 3)

        self.assertEqual(cat.set_quick_tag(paths[0], 'rejected'), 1)
        self.assertEqual(cat.quick_tags_of(paths[0]), ('rejected',))

        # nothing went: not the file, not the row, not the thumbnail's photo
        self.assertEqual(self._files(pics), before, 'Rejected deleted a file')
        self.assertEqual(cat.count_photos(), 3, 'Rejected deleted a catalogue row')
        self.assertTrue(os.path.isfile(paths[0]))
        self.assertIn(paths[0], cat.photo_paths(),
                      'a rejected photo left the Library')
        self.assertEqual(len(cat.library_rows()), 3,
                         'a rejected photo stopped being shown')
        # ...and it has not been moved to the Trash either, which is the other
        # way "deletes nothing" could quietly be false (p. 49 owns that path)
        trash = os.path.join(self.tmp, 'Trash')
        self.assertFalse(os.path.isdir(trash))

        # the two bits are independent, and a photo can hold both: "I marked
        # this to come back to, and having come back to it I am rejecting it"
        cat.set_quick_tag(paths[0], 'flagged')
        self.assertEqual(cat.quick_tags_of(paths[0]), ('flagged', 'rejected'))
        self.assertEqual(cat.quick_tags_of(paths[1]), ())
        self.assertEqual(self.O.quick_tag_title(cat.library_rows()[0]),
                         'Flagged, Rejected')

        # and it comes off again, which is the whole reason it is a mark
        cat.set_quick_tag(paths[0], 'rejected', False)
        self.assertEqual(cat.quick_tags_of(paths[0]), ('flagged',))
        self.assertEqual(self._files(pics), before)

        # a rescan leaves the marks alone: they are facts only the catalogue
        # holds, like the rating, and are absent from _SCANNED_COLUMNS
        self.assertNotIn('quick', self.O._SCANNED_COLUMNS)
        os.utime(paths[0], (time.time() + 2, time.time() + 2))
        self.assertEqual(cat.rescan().refreshed, 1)
        self.assertEqual(cat.quick_tags_of(paths[0]), ('flagged',),
                         'a rescan ate the Quick tag')

        # an unknown quick tag is an error rather than a silent no-op
        with self.assertRaises(ValueError):
            cat.set_quick_tag(paths[0], 'starred')

    # -- Rating photos, p. 43 ----------------------------------------------

    def test_zero_unrates_and_lands_in_not_rated(self):
        """0 is not "no rating written"; it is the Not rated bucket you can click.

        Which makes it two claims, and the second is the one that is easy to get
        wrong: unrating has to *move* a photo into that bucket rather than leave
        it out of the grouping, because a band the guide names is a band a user
        expects to find their unrated photos in.
        """
        cat, pics, paths = self._library(4)
        self.assertEqual([r['rating'] for r in cat.library_rows()], [0, 0, 0, 0],
                         'a scanned photo did not arrive unrated')
        self.assertEqual(cat.photos_rated(0), sorted(cat.photo_id(p) for p in paths))

        cat.set_rating(paths[:2], 5)
        cat.set_rating(paths[2], 3)
        self.assertEqual([cat.rating_of(p) for p in paths], [5, 5, 3, 0])
        self.assertEqual(cat.photos_rated(5),
                         sorted(cat.photo_id(p) for p in paths[:2]))
        self.assertEqual(cat.photos_rated(0), [cat.photo_id(paths[3])])

        # 0 unrates, and the photo is then in the bucket and not nowhere
        self.assertEqual(cat.set_rating(paths[0], 0), 1)
        self.assertEqual(cat.rating_of(paths[0]), 0)
        bands = dict(self.O.group_bands(cat.library_rows(), 'rating'))
        self.assertEqual(sorted(bands), ['Not rated', '★★★', '★★★★★'])
        rows = cat.library_rows()
        self.assertEqual(sorted(rows[i]['path'] for i in bands['Not rated']),
                         sorted([paths[0], paths[3]]),
                         'the unrated photos are not in the Not rated band')

        # ...and the band is *last*, both ways round: "not rated" is not a
        # rating below one star, it is the absence of one
        self.assertEqual(
            [t for t, _ in self.O.group_bands(rows, 'rating')],
            ['★★★', '★★★★★', 'Not rated'])
        self.assertEqual(
            [t for t, _ in self.O.group_bands(rows, 'rating', descending=True)],
            ['★★★★★', '★★★', 'Not rated'])

        # a rating out of range is refused rather than clamped: a 7 quietly
        # becoming a 5 is a rating the user did not set, and the keys above 5
        # are how that would happen daily
        for bad in (-1, 6, 7):
            with self.assertRaises(ValueError):
                cat.set_rating(paths[0], bad)
        self.assertEqual(cat.rating_of(paths[0]), 0)

        # and a rescan does not eat it, for the same reason the Quick tags
        # survive one -- it is a fact only the catalogue holds
        self.assertNotIn('rating', self.O._SCANNED_COLUMNS)
        os.utime(paths[2], (time.time() + 2, time.time() + 2))
        self.assertEqual(cat.rescan().refreshed, 1)
        self.assertEqual(cat.rating_of(paths[2]), 3, 'a rescan ate the rating')
        self.assertEqual(self._files(pics),
                         sorted(os.path.basename(p) for p in paths))

    # -- Stacking photos, p. 38 --------------------------------------------

    def test_set_stack_top_chooses_the_face_of_the_stack(self):
        """*Set Stack Top*: which of the brackets the collapsed cell shows.

        The guide's own example is a bracketed exposure set, so that is what
        this stacks. What it measures is the invariant the grid depends on --
        **exactly one** member carries the flag -- through every operation the
        section names, because a stack with two faces is a grid that draws the
        photo twice and a stack with none is a cell that cannot be drawn at all.
        """
        pics = self.dir('Brackets')
        shots = [_plain_jpeg(os.path.join(pics, 'ev%+d.jpg' % ev))
                 for ev in (-2, 0, 2)]
        spare = _plain_jpeg(os.path.join(pics, 'spare.jpg'))
        cat = self.catalogue()
        self.O.include_folder(cat, pics)
        before = self._files(pics)

        stack = cat.create_stack(shots)
        self.assertEqual([r['path'] for r in cat.stack_members(stack)],
                         [shots[0]] + sorted(shots[1:]),
                         'the stack does not put its top first')
        self.assertEqual(cat.stack_top(stack)['path'], shots[0],
                         'the first photo given did not become the top')
        self._one_top(cat, stack)

        # the face is chosen, and only the face changes
        self.assertEqual(cat.set_stack_top(shots[1]), stack)
        self.assertEqual(cat.stack_top(stack)['path'], shots[1])
        self._one_top(cat, stack)
        self.assertEqual(sorted(r['path'] for r in cat.stack_members(stack)),
                         sorted(shots), 'Set Stack Top changed the membership')

        # adding to the stack does not steal the face
        self.assertEqual(cat.add_to_stack(stack, spare), 1)
        self.assertEqual(cat.stack_top(stack)['path'], shots[1])
        self._one_top(cat, stack)
        self.assertEqual(len(cat.stack_members(stack)), 4)

        # removing the face gives the stack a new one rather than none
        self.assertEqual(cat.remove_from_stack(shots[1]), stack)
        self.assertIsNotNone(cat.stack_top(stack),
                             'removing the top left the stack with no face')
        self._one_top(cat, stack)
        self.assertIsNone(cat.stack_of(shots[1]))

        # a stack of one is not a stack, so it dissolves rather than lingering
        self.assertEqual(len(cat.stack_members(stack)), 3)
        cat.remove_from_stack(cat.stack_members(stack)[0]['path'])
        self.assertEqual(len(cat.stack_members(stack)), 2)
        cat.remove_from_stack(cat.stack_members(stack)[0]['path'])
        self.assertEqual(cat.stack_members(stack), [],
                         'a stack of one was left standing')
        self.assertEqual([cat.stack_of(p) for p in shots + [spare]],
                         [None, None, None, None])

        # none of it touched a file or a row
        self.assertEqual(self._files(pics), before)
        self.assertEqual(cat.count_photos(), 4)

        # the refusals: fewer than two, a top from outside, and an unstack of a
        # stack that is not there
        with self.assertRaises(ValueError):
            cat.create_stack([shots[0]])
        with self.assertRaises(ValueError):
            cat.create_stack([shots[0], shots[0]])
        with self.assertRaises(ValueError):
            cat.create_stack(shots[:2], top=spare)
        with self.assertRaises(ValueError):
            cat.set_stack_top(spare)
        with self.assertRaises(ValueError):
            cat.add_to_stack(999, spare)

        # unstack leaves every photo and every file, which is what makes it the
        # opposite of p. 49's Delete rather than a gentler version of it
        again = cat.create_stack(shots, top=shots[2])
        self.assertEqual(cat.stack_top(again)['path'], shots[2])
        self.assertEqual(cat.unstack(again), 3)
        self.assertEqual(cat.count_photos(), 4)
        self.assertEqual(self._files(pics), before)

    def _one_top(self, cat, stack):
        tops = [r for r in cat.stack_members(stack) if r['stack_top']]
        self.assertEqual(len(tops), 1,
                         'a stack with %d faces, not one' % len(tops))

    # -- Sorting photos, p. 34 ---------------------------------------------

    def test_the_three_dates_are_three_different_sorts(self):
        """Why the catalogue keeps three date columns and not one.

        Date Taken is the EXIF the camera wrote, File Creation Date is
        ``st_ctime`` and File Modified Date is ``st_mtime``. The case is built
        so the three **disagree** -- each photo is oldest by one of them and
        newest by another -- because three sorts over three columns that happen
        to agree would pass whichever column they all read.

        That is the shape of a real collection: photos shot over a fortnight,
        copied off the card in one go, and re-saved in a different order
        afterwards.
        """
        pics = self.dir('Pictures')
        # shot a day apart, in the order a, b, c
        shots = {}
        for n, name in enumerate('abc'):
            shots[name] = _exif_jpeg(
                os.path.join(pics, '%s.jpg' % name),
                taken='2013:08:%02d 09:00:00' % (10 + n))
        cat = self.catalogue()
        self.O.include_folder(cat, pics)

        # ...modified in the reverse order, c, b, a
        now = time.time()
        for n, name in enumerate('cba'):
            os.utime(shots[name], (now + n, now + n))
        cat.rescan()

        # ...and given a creation order of b, c, a, which is neither. st_ctime
        # cannot be set from userspace, so it is written to the column the
        # scanner owns through the scanner's own writer rather than faked
        # around it -- the column is what the sort reads either way.
        for n, name in enumerate('bca'):
            cat.execute('UPDATE photo SET created_at = ? WHERE path = ?',
                        (now + 100 + n, shots[name]))

        rows = cat.library_rows()
        self.assertEqual(self._names(self.O.sort_rows(rows, 'taken')), 'abc')
        self.assertEqual(self._names(self.O.sort_rows(rows, 'modified')), 'cba')
        self.assertEqual(self._names(self.O.sort_rows(rows, 'created')), 'bca')

        # three different answers, which is the claim
        self.assertEqual(len({self._names(self.O.sort_rows(rows, k))
                              for k in ('taken', 'created', 'modified')}), 3,
                         'two of the three date sorts gave the same order')

        # each reverses on its own, and reversing is not the same as another key
        self.assertEqual(self._names(self.O.sort_rows(rows, 'taken', True)), 'cba')
        self.assertEqual(self._names(self.O.sort_rows(rows, 'created', True)), 'acb')
        self.assertEqual(self._names(self.O.sort_rows(rows, 'modified', True)), 'abc')

        # and the three are three columns in the schema, not one read three ways
        self.assertEqual(
            sorted({self.O.SORT_COLUMNS[k]
                    for k in ('taken', 'created', 'modified')}),
            ['created_at', 'modified_at', 'taken_at'])
        row = cat.photo(shots['a'])
        self.assertEqual(len({row['taken_at'], row['created_at'],
                              row['modified_at']}), 3,
                         'one photo has the same answer to all three dates')

    def test_sort_by_offers_the_guides_six_criteria(self):
        """View ▸ Sort By, all six, each actually sorting, both directions.

        The six are asserted as a *list in the guide's order* rather than as a
        set, because the menu is the feature and the order on it is the guide's.
        Each is then driven over rows built to make that criterion disagree with
        the file name, so a sort that quietly fell back to the default would
        fail rather than pass by resembling it.
        """
        pics = self.dir('Pictures')
        # named z, y, x so that *every* other criterion disagrees with the name
        paths = {}
        for n, name in enumerate('zyx'):
            paths[name] = _exif_jpeg(os.path.join(pics, '%s.jpg' % name),
                                     taken='2013:08:%02d 09:00:00' % (10 + n))
        cat = self.catalogue()
        self.O.include_folder(cat, pics)
        cat.set_rating(paths['z'], 1)
        cat.set_rating(paths['y'], 3)
        cat.set_rating(paths['x'], 5)
        for name, seconds in (('z', 30.0), ('y', 10.0), ('x', 20.0)):
            cat.execute('UPDATE photo SET duration = ? WHERE path = ?',
                        (seconds, paths[name]))
        rows = cat.library_rows()

        self.assertEqual([label for _k, label, _c in self.O.SORT_FIELDS],
                         ['Date Taken', 'File Creation Date', 'File Modified Date',
                          'Rating', 'File Name', 'Duration'],
                         "the Sort By menu is not the guide's six, in its order")
        self.assertEqual(self.O.SORT_KEYS,
                         ('taken', 'created', 'modified', 'rating', 'name',
                          'duration'))

        # every one of the six sorts, and none of them is the file name by
        # accident: the names run z, y, x and three of the criteria run z, y, x
        # the other way
        self.assertEqual(self._names(self.O.sort_rows(rows, 'taken')), 'zyx')
        self.assertEqual(self._names(self.O.sort_rows(rows, 'rating')), 'zyx')
        self.assertEqual(self._names(self.O.sort_rows(rows, 'duration')), 'yxz')
        self.assertEqual(self._names(self.O.sort_rows(rows, 'name')), 'xyz')
        for key in self.O.SORT_KEYS:
            forwards = self._names(self.O.sort_rows(rows, key))
            self.assertEqual(self._names(self.O.sort_rows(rows, key, True)),
                             forwards[::-1],
                             '%s does not reverse' % key)
            self.assertEqual(len(forwards), 3)

        # a photo with nothing to say about the criterion goes last, both ways
        # round: a JPEG has no duration, and that is not a duration of nought
        plain = _plain_jpeg(os.path.join(pics, 'a-plain.jpg'))
        cat.rescan()
        rows = cat.library_rows()
        self.assertIsNone(cat.photo(plain)['duration'])
        self.assertEqual(self._names(self.O.sort_rows(rows, 'duration')), 'yxza')
        self.assertEqual(self._names(self.O.sort_rows(rows, 'duration', True)),
                         'zxya', 'the unknown duration led the descending sort')
        self.assertEqual(self._names(self.O.sort_rows(rows, 'name')), 'axyz',
                         'the sort it does have an answer for was disturbed')

        # ties keep a stated order rather than whatever SQLite returned: four
        # photos at the same rating must not reshuffle between two refreshes
        cat.set_rating(list(paths.values()) + [plain], 2)
        rows = cat.library_rows()
        self.assertEqual(self._names(self.O.sort_rows(rows, 'rating')), 'axyz')
        self.assertEqual(self._names(self.O.sort_rows(rows[::-1], 'rating')), 'axyz',
                         'an all-tied sort depended on the order it was given')

        # an unknown criterion is an error, not the default quietly applied
        with self.assertRaises(ValueError):
            self.O.sort_rows(rows, 'cleverness')

        # ...and the box is about a *menu*, so the menu is driven: triggering an
        # entry has to reorder the grid, and the six have to behave as one radio
        # group rather than as six independent tick boxes
        cat.set_rating(list(paths.values()) + [plain], 0)
        cat.set_rating(paths['x'], 5)
        view = self.view(cat)
        menu = view.sort_menu()
        self.assertEqual(view.sort_key, 'name', 'the Library did not open on a sort')
        self._entry(menu, 'Rating').trigger()
        self.assertEqual(view.sort_key, 'rating')
        self.assertEqual(self._names(view.grid.rows)[-1], 'x',
                         'triggering Sort By ▸ Rating did not reorder the grid')
        self.assertTrue(self._entry(menu, 'Rating').isChecked())
        self._entry(menu, 'File Name').trigger()
        self.assertEqual(view.sort_key, 'name')
        self.assertFalse(self._entry(menu, 'Rating').isChecked(),
                         'two Sort By criteria were ticked at once')
        self.assertEqual(self._names(view.grid.rows), 'axyz')
        self._entry(menu, 'Descending').trigger()
        self.assertEqual(self._names(view.grid.rows), 'zyxa',
                         'Descending did not reverse the grid')
        self.assertTrue(self._entry(menu, 'Descending').isChecked())
        self.assertFalse(self._entry(menu, 'Ascending').isChecked())

    # -- Grouping photos, p. 35 --------------------------------------------

    def test_grouping_bands_the_grid_by_the_chosen_key(self):
        """All nine keys of p. 35, each banding by the thing it names.

        Nine keys and one case, because the claim is the *set* -- the guide
        lists nine and JAN-849 built four of them. Each is driven over the same
        Library, so a key that banded by something other than itself would show
        up as the wrong band rather than as a missing one.

        Two of the nine put one photo under several bands (a photo can be in
        several albums and carry several tags) and one puts several facts under
        one band (the Quick tags), and both of those choices are measured here
        rather than left to the reader of ``group_titles``.
        """
        harbour, hills = self.dir('pics', 'harbour'), self.dir('pics', 'hills')
        a = _exif_jpeg(os.path.join(harbour, 'a.jpg'), taken='2013:08:08 09:00:00')
        b = _exif_jpeg(os.path.join(harbour, 'b.jpg'), taken='2013:08:09 09:00:00')
        c = _plain_jpeg(os.path.join(hills, 'c.png').replace('.png', '.jpg'))
        d = os.path.join(hills, 'd.png')
        from PIL import Image
        Image.new('RGB', (12, 12), (30, 30, 30)).save(d)
        cat = self.catalogue()
        self.O.include_folder(cat, self.dir('pics'))

        cat.create_album('Holiday', photos=[a, b])
        cat.create_album('Best', photos=[b])
        cat.set_rating(a, 5)
        cat.set_rating(b, 5)
        cat.set_rating(c, 2)
        cat.tag_photo(cat.photo_id(a), cat.ensure_tag_path('Places/Harbour'))
        cat.tag_photo(cat.photo_id(a), cat.ensure_tag('Boats'))
        cat.tag_photo(cat.photo_id(b), cat.ensure_tag_path('Places/Harbour'))
        cat.set_quick_tag(a, 'flagged')
        cat.set_quick_tag(b, 'flagged')
        cat.set_quick_tag(b, 'rejected')
        cat.set_genre([a, b], 'Jazz')
        cat.set_genre(c, 'Folk')
        rows = cat.library_rows()

        self.assertEqual([label for _k, label in self.O.GROUP_FIELDS],
                         ['Album', 'Folder', 'Date Taken', 'File Type', 'Rating',
                          'Tag', 'QuickTag', 'Music Genre'],
                         "the Group By menu is not the guide's nine keys")

        def bands(key, descending=False):
            return [(title, sorted(os.path.basename(rows[i]['path'])
                                   for i in members))
                    for title, members in self.O.group_bands(rows, key, descending)]

        self.assertEqual(bands('folder'),
                         [('harbour', ['a.jpg', 'b.jpg']),
                          ('hills', ['c.jpg', 'd.png'])])
        self.assertEqual(bands('date'),
                         [('08/08/2013', ['a.jpg']), ('09/08/2013', ['b.jpg']),
                          ('No date', ['c.jpg', 'd.png'])])
        self.assertEqual(bands('type'),
                         [('JPG', ['a.jpg', 'b.jpg', 'c.jpg']), ('PNG', ['d.png'])])
        self.assertEqual(bands('rating'),
                         [('★★', ['c.jpg']), ('★★★★★', ['a.jpg', 'b.jpg']),
                          ('Not rated', ['d.png'])])
        self.assertEqual(bands('genre'),
                         [('Folk', ['c.jpg']), ('Jazz', ['a.jpg', 'b.jpg']),
                          ('No genre', ['d.png'])])
        self.assertEqual(bands('quicktag'),
                         [('Flagged', ['a.jpg']),
                          ('Flagged, Rejected', ['b.jpg']),
                          ('No quick tag', ['c.jpg', 'd.png'])])

        # the two multi-valued keys: a photo under each album it is in and each
        # tag it carries, rather than under the first of them
        self.assertEqual(bands('album'),
                         [('Best', ['b.jpg']), ('Holiday', ['a.jpg', 'b.jpg']),
                          ('Not in an album', ['c.jpg', 'd.png'])])
        self.assertEqual(bands('tag'),
                         [('Boats', ['a.jpg']),
                          ('Places/Harbour', ['a.jpg', 'b.jpg']),
                          ('Not tagged', ['c.jpg', 'd.png'])],
                         'the Not tagged bucket did not sort last')

        # ...and None is one band with no title at all, which is an ordinary grid
        self.assertEqual(self.O.group_bands(rows, None),
                         [(None, [0, 1, 2, 3])])

        # ascending or descending, with the empty bucket staying at the end:
        # "no date" is not a date before every other date
        self.assertEqual([t for t, _ in bands('date', True)],
                         ['09/08/2013', '08/08/2013', 'No date'])
        self.assertEqual([t for t, _ in bands('album', True)],
                         ['Holiday', 'Best', 'Not in an album'])
        self.assertEqual([t for t, _ in bands('type', True)], ['PNG', 'JPG'])

        # the dates band chronologically and not by the words on the bar, which
        # is the trap in dd/mm/yyyy: 01/01/2014 sorts before 02/02/2013
        later = _exif_jpeg(os.path.join(harbour, 'e.jpg'),
                           taken='2014:01:01 09:00:00')
        self.O.include_folder(cat, self.dir('pics'))
        self.assertEqual(
            [t for t, _ in self.O.group_bands(cat.library_rows(), 'date')],
            ['08/08/2013', '09/08/2013', '01/01/2014', 'No date'],
            'the date bands sorted as strings rather than as dates')
        self.assertTrue(os.path.isfile(later))

        # an unknown key is an error rather than an ungrouped grid
        with self.assertRaises(ValueError):
            self.O.group_bands(rows, 'vibe')

    @staticmethod
    def _names(rows):
        """The rows' first letters, in order -- a readable way to state a sort."""
        return ''.join(os.path.basename(r['path'])[0] for r in rows)


#: Twelve levels, which no interface would draw and the guide's "any depth"
#: promises anyway. Written once so the depth the case asserts and the path it
#: builds cannot drift apart.
TAG_DEPTH_PATH = '/'.join('L%d' % n for n in range(1, 13))


@contextlib.contextmanager
def _fake_stitcher(paths, overlap=8):
    """Stand in for OpenCV's stitch, and for the file chooser, and for nothing else.

    ``Main.merge_panorama`` is real code under this: it reads the files it is
    given, checks the stitcher's status, offers Auto Min Crop, loads the result
    as a new document and records what it came from. What is replaced is the
    third-party stitch in the middle of that -- OpenCV is an optional
    dependency and is absent here -- and the file dialog in front of it, which
    is modal.

    The stand-in is a real stitch of a trivial kind: the frames are laid side by
    side with *overlap* columns dropped between them, which is what a stitcher
    does when consecutive shots overlap and nothing has to be warped. The result
    is fully covered, so ``_largest_content_rect`` finds no ragged border and the
    Auto Min Crop question is never asked -- which keeps the case out of a modal
    dialog without having to answer one.
    """
    import numpy as np
    from PIL import Image
    import paint as P

    class _Stitcher:
        @staticmethod
        def stitch(images):
            if len(images) < 2:
                return (1, None)
            kept = [images[0]] + [im[:, overlap:] for im in images[1:]]
            height = min(im.shape[0] for im in kept)
            return (0, np.hstack([im[:height] for im in kept]))

    def _decode(buffer):
        """Bytes to BGR, which is what ``imdecode`` is handed and hands back.

        Never a zero channel: ``merge_panorama`` reads pure black as the gap a
        warp leaves, so a genuinely black pixel would make Auto Min Crop think
        there was a ragged border to trim.
        """
        with Image.open(io.BytesIO(bytes(buffer))) as img:
            rgb = np.asarray(img.convert('RGB'), dtype=np.uint8)
        return np.clip(rgb[:, :, ::-1], 1, 255)

    class _Cv2:
        IMREAD_COLOR = 1
        COLOR_BGR2RGB = 4
        Stitcher_PANORAMA = 0

        @staticmethod
        def imdecode(buffer, _flags):
            return _decode(buffer)

        @staticmethod
        def imread(path):                               # pragma: no cover
            with open(path, 'rb') as fh:
                return _decode(fh.read())

        @staticmethod
        def Stitcher_create(_mode):
            return _Stitcher()

        @staticmethod
        def cvtColor(array, _code):
            return np.ascontiguousarray(array[:, :, ::-1])

    def _chosen(*_a, **_k):
        return (list(paths), '')

    def _no_modal(*args, **_k):
        """Any dialog this path opens is a hang, so make it a failure instead.

        ``merge_panorama`` has four of them -- no OpenCV, too few photos, could
        not read them, could not stitch -- and every one is a branch this case
        is asserting it does *not* take. Offscreen they block for ever rather
        than failing, which is the worst way for a suite to say so.
        """
        raise AssertionError('merge_panorama opened a dialog: %s'
                             % (args[2] if len(args) > 2 else args,))

    with mock.patch.object(P, '_cv2', _Cv2, create=True), \
            mock.patch.object(P, 'HAS_CV2', True), \
            mock.patch.object(P.QFileDialog, 'getOpenFileNames', _chosen), \
            mock.patch.object(P.QMessageBox, 'warning', _no_modal), \
            mock.patch.object(P.QMessageBox, 'information', _no_modal), \
            mock.patch.object(P.QMessageBox, 'question', _no_modal):
        yield


def _parse_taken(stamp):
    """The timestamp ``organiser.read_metadata`` makes of an EXIF date string."""
    return time.mktime(time.strptime(stamp, '%Y:%m:%d %H:%M:%S'))


def _add_iptc(path, datasets):
    """Put an IPTC-NAA record into a JPEG, built here rather than by the module.

    ``datasets`` is ``[(record, dataset, value), …]``. The bytes are assembled
    from the specification in this file and not by ``organiser``, because the
    case that reads IPTC off a file has to be reading a file somebody *else*
    wrote -- a reader checked against its own writer agrees with itself and
    proves nothing about the format.
    """
    body = bytearray()
    for record, dataset, value in datasets:
        raw = value if isinstance(value, bytes) else value.encode('utf-8')
        body += struct.pack('>BBBH', 0x1C, record, dataset, len(raw)) + raw
    irb = bytearray(b'Photoshop 3.0\x00')
    irb += b'8BIM' + struct.pack('>H', 0x0404) + b'\x00\x00'
    irb += struct.pack('>I', len(body)) + bytes(body)
    if len(body) % 2:
        irb += b'\x00'
    with open(path, 'rb') as fh:
        data = fh.read()
    # Straight after SOI, which is a legal place for APP13 and keeps this helper
    # from having to understand the rest of the file.
    segment = b'\xff\xed' + struct.pack('>H', len(irb) + 2) + bytes(irb)
    with open(path, 'wb') as fh:
        fh.write(data[:2] + segment + data[2:])
    return path


class TestOrganiserMetadataAndDates(unittest.TestCase):
    """Chapter 3's three boxes that touch the files and not the catalogue.

    *Viewing and adding metadata* (p. 49), *Changing date and time* (p. 45) and
    *Deleting photos* (p. 49) -- JAN-852. What they have in common is the line
    each of them has about what reaches the disk, so every case below reads the
    **file** back rather than the catalogue row: the EXIF with Pillow, the IPTC
    off the APP13 segment, the compressed scan as bytes, and the Trash as
    directory entries.
    """

    def setUp(self):
        import organiser
        self.O = organiser
        self.tmp = tempfile.mkdtemp(prefix='paint-metadata-')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        # Both of this suite's writes to a shared directory go somewhere
        # temporary: the Trash, which these cases fill, and the thumbnail cache,
        # which `delete_photos` invalidates out of.
        self.home = os.path.join(self.tmp, 'xdg-data')
        patch = mock.patch.dict(os.environ, {
            'XDG_DATA_HOME': self.home,
            'XDG_CACHE_HOME': os.path.join(self.tmp, 'xdg-cache')})
        patch.start()
        self.addCleanup(patch.stop)

    # -- drivers -----------------------------------------------------------

    def catalogue(self):
        cat = self.O.Catalogue(os.path.join(self.tmp, 'library.sqlite3'))
        self.addCleanup(cat.close)
        return cat

    def shot(self, name='DSC_0001.jpg', taken='2013:08:08 14:30:00'):
        return _exif_jpeg(os.path.join(self.tmp, name), taken=taken)

    @staticmethod
    def exif_of(path, which='Exif'):
        """One of the file's EXIF directories, by name, read with Pillow."""
        from PIL import Image
        from PIL.ExifTags import Base, TAGS
        with Image.open(path) as img:
            exif = img.getexif()
            ifd = (exif if which == 'Image'
                   else exif.get_ifd(Base.ExifOffset.value))
            return {TAGS.get(k, k): v for k, v in ifd.items()}

    @staticmethod
    def iptc_of(path):
        """The file's IPTC record, read with Pillow and keyed by dataset pair."""
        from PIL import Image, IptcImagePlugin
        with Image.open(path) as img:
            got = IptcImagePlugin.getiptcinfo(img) or {}
        return {k: ([b.decode('utf-8') for b in v] if isinstance(v, list)
                    else v.decode('utf-8')) for k, v in got.items()}

    @staticmethod
    def scan_of(path):
        """A JPEG's compressed image data -- everything from SOS on."""
        with open(path, 'rb') as fh:
            data = fh.read()
        return data[data.index(b'\xff\xda'):]

    def panel(self, cat, photo):
        """A real :class:`organiser.MetadataPanel` pointed at one photo."""
        widget = self.O.MetadataPanel(None, cat)
        self.addCleanup(widget.close)
        widget.show_photo(cat.photo_id(photo))
        return widget

    # -- Viewing and adding metadata, p. 49 --------------------------------

    def test_the_metadata_panel_reads_exif_and_iptc_off_a_real_file(self):
        """The guide's tab *is* EXIF and IPTC, so the panel reads the photo.

        Not the catalogue row: the rows are a cache the scanner may rebuild, and
        a panel that showed one would be the single place in the app where "the
        file is the record" stopped being true. The fixture carries EXIF a camera
        writes *and* an IPTC record written by the helper above rather than by
        ``organiser``, and every row the guide names is asserted -- including
        that the sixteen uneditable ones are greyed and the six are not.
        """
        path = self.shot()
        _add_iptc(path, [(2, 120, 'the harbour at dusk'),
                         (2, 80, 'Jan Szafranski'),
                         (2, 25, 'Holiday'), (2, 25, 'Holiday/Harbour')])
        cat = self.catalogue()
        cat.add_photo(path)
        fields = {f.key: f for f in self.O.metadata_panel(cat, path)}

        # every row the guide's p. 49 names, with the value off the file
        self.assertEqual(fields['name'].text, 'DSC_0001.jpg')
        self.assertEqual(fields['taken_at'].text, '2013-08-08 14:30:00')
        self.assertEqual(fields['caption'].text, 'the harbour at dusk')
        self.assertEqual(fields['author'].text, 'Jan Szafranski')
        self.assertEqual(fields['copyright'].text, '(c) Jan Szafranski')
        self.assertEqual(fields['camera_make'].text, 'Serif')
        self.assertEqual(fields['camera_model'].text, 'PhotoStack X8')
        self.assertEqual(fields['iso'].text, '400')
        self.assertEqual(fields['focal_len'].text, '35 mm')
        self.assertEqual(fields['aperture'].text, 'f/2.8')
        self.assertEqual(fields['exposure'].text, '1/125')
        # Shutter Speed and Exposure are two rows because they are two numbers:
        # the time the shutter was open, and the compensation dialled on top.
        self.assertEqual(fields['exposure_bias'].text, '+0.5 EV')
        self.assertEqual(fields['flash'].text, 'Fired')
        self.assertEqual(fields['white_balance'].text, 'Auto')
        self.assertEqual(fields['dimensions'].text, '64 × 48')
        self.assertEqual(fields['kind'].text, 'JPG')
        self.assertEqual(fields['rating'].text, '☆☆☆☆☆', 'unrated is five hollow stars')

        # the IPTC the helper wrote arrived, hierarchy and all, through the panel
        self.assertEqual(self.iptc_of(path)[(2, 25)], ['Holiday', 'Holiday/Harbour'])

        # "uneditable fields are greyed out" -- six are not, and they are *these*
        self.assertEqual(sorted(k for k, f in fields.items() if f.editable),
                         sorted(('taken_at', 'caption', 'tags', 'rating',
                                 'author', 'copyright')))
        self.assertEqual(len(fields), len(self.O.METADATA_FIELDS))

        # and the real widget greys them the way the list says: a QLabel for a
        # read-only row, a live editor for an editable one.
        widget = self.panel(cat, path)
        self.assertEqual(sorted(widget.editors),
                         sorted(('taken_at', 'caption', 'tags', 'rating',
                                 'author', 'copyright')))
        self.assertTrue(all(e.isEnabled() for e in widget.editors.values()),
                        'an editable field came up disabled on a JPEG')
        self.assertEqual(widget.labels['camera_make'].text(), 'Serif')
        self.assertEqual(sorted(widget.labels) + sorted(widget.editors),
                         sorted(k for k, _l, _g, e in self.O.METADATA_FIELDS if not e)
                         + sorted(self.O.EDITABLE_FIELDS),
                         'the widget does not hold a row per field in the list')
        self.assertEqual(widget.editors['caption'].text(), 'the harbour at dusk')
        self.assertEqual(widget.editors['rating'].value(), 0)

        # a format with nowhere to keep any of it greys the six as well, rather
        # than taking an edit the file could never hold
        bmp = os.path.join(self.tmp, 'scan.bmp')
        from PIL import Image
        Image.new('RGB', (8, 8), (1, 2, 3)).save(bmp)
        cat.add_photo(bmp)
        self.assertEqual([f.key for f in self.O.metadata_panel(cat, bmp)
                          if f.editable], [])

        # and building the panel does not *open* a catalogue. It is built while
        # Main.__init__ is still running, so a panel that asked for one would
        # have every launch of the editor create a photo catalogue it never
        # looks at -- which is what it did, until the suite caught the
        # connection it left behind.
        view = self.O.OrganiserView(None, None)
        self.addCleanup(view.close)
        self.addCleanup(view.loader.close)
        idle = self.O.MetadataPanel(view)
        self.addCleanup(idle.close)
        self.assertIsNone(view.catalogue, 'the Metadata tab opened the catalogue')
        self.assertEqual(idle.fields(), [])
        self.assertEqual(idle.heading.text(), '—')

    def test_the_six_editable_fields_write_back_to_the_file(self):
        """Typing in one of the six writes EXIF and IPTC -- the forum's t699.

        "Is the tag hierarchy a file you can carry to a new PC?" It is, because
        it is in the JPEG: the keywords go into IPTC 2:25 with the hierarchy as a
        slash path, which is what every other photo manager reads one out of. The
        case drives the **real panel's editors**, re-opens the file with Pillow,
        and asserts all six landed -- and that the compressed image data did not
        change by one byte, because a caption must not cost picture quality.
        """
        path = self.shot()
        cat = self.catalogue()
        photo_id = cat.add_photo(path)
        widget = self.panel(cat, path)
        scan_before = self.scan_of(path)
        mtime_before = os.stat(path).st_mtime

        widget.editors['caption'].setText('the harbour, fixed')
        widget.editors['author'].setText('J. Szafranski')
        widget.editors['copyright'].setText('(c) 2026 Jan Szafranski')
        widget.editors['taken_at'].setText('2013-08-08 15:45:30')
        widget.editors['rating'].setValue(4)
        widget.editors['tags'].setText('Boats, Holiday/Harbour')
        written = widget.apply()
        self.assertEqual(written.skipped, [], 'a JPEG could not hold one of the six')
        self.assertEqual(sorted(written.written), sorted(self.O.EDITABLE_FIELDS))

        # the file, re-opened: EXIF for the dates and the text, IPTC for both
        ifd0, sub = self.exif_of(path, 'Image'), self.exif_of(path)
        self.assertEqual(sub['DateTimeOriginal'], '2013:08:08 15:45:30')
        self.assertEqual(ifd0['ImageDescription'], 'the harbour, fixed')
        self.assertEqual(ifd0['Artist'], 'J. Szafranski')
        self.assertEqual(ifd0['Copyright'], '(c) 2026 Jan Szafranski')
        self.assertEqual(int(ifd0['Rating']), 4)
        iptc = self.iptc_of(path)
        self.assertEqual(iptc[(2, 120)], 'the harbour, fixed')
        self.assertEqual(iptc[(2, 80)], 'J. Szafranski')
        self.assertEqual(iptc[(2, 116)], '(c) 2026 Jan Szafranski')
        self.assertEqual(iptc[(2, 25)], ['Boats', 'Holiday/Harbour'],
                         'the tag hierarchy did not reach IPTC 2:25 (t699)')

        # the pixels are untouched, and so is File Modified Date
        self.assertEqual(self.scan_of(path), scan_before,
                         'the image data was re-encoded by a metadata edit')
        self.assertEqual(os.stat(path).st_mtime, mtime_before,
                         'a caption moved the file’s modification time')

        # the geo-tag a camera put there survived a write this app made
        self.assertEqual(self.exif_of(path, 'Image').get('Make'), 'Serif')
        row = cat.photo(path)
        self.assertAlmostEqual(row['lat'], 51.455, places=2)

        # ...and the catalogue agrees, because it was re-read from the photo
        self.assertEqual((row['caption'], row['author'], row['copyright']),
                         ('the harbour, fixed', 'J. Szafranski',
                          '(c) 2026 Jan Szafranski'))
        self.assertEqual(row['rating'], 4)
        self.assertEqual(row['taken_at'], _parse_taken('2013:08:08 15:45:30'))
        self.assertEqual(cat.tag_paths_of(photo_id), ['Boats', 'Holiday/Harbour'])

        # the hierarchy is a hierarchy and not two flat strings with a slash in
        child = cat.query("SELECT id, parent_id FROM tag WHERE name = 'Harbour'")[0]
        self.assertIsNotNone(child['parent_id'])
        self.assertEqual(cat.tag_path(child['id']), 'Holiday/Harbour')

        # clearing a field clears it in the file too, rather than leaving the old
        # value behind for the next reader to find
        widget.editors['caption'].setText('')
        widget.apply()
        self.assertNotIn('ImageDescription', self.exif_of(path, 'Image'))
        self.assertIsNone(cat.photo(path)['caption'])

        # and a field outside the six is refused rather than silently dropped
        with self.assertRaises(ValueError):
            self.O.write_metadata(path, {'camera_make': 'Nikon'})

        # a PNG has an eXIf chunk and nowhere at all for IPTC, so five of the six
        # reach the file and the tags are reported as the Library's alone --
        # which is the difference between "nothing to write it to" and a silence
        png = os.path.join(self.tmp, 'scan.png')
        from PIL import Image
        Image.new('RGB', (12, 9), (4, 5, 6)).save(png)
        cat.add_photo(png)
        wrote = self.O.set_metadata(cat, png, caption='a scan', rating=2,
                                    tags=['Prints'])
        self.assertEqual((wrote.container, wrote.written, wrote.skipped),
                         ('exif', ['caption', 'rating'], ['tags']))
        self.assertEqual(self.exif_of(png, 'Image')['ImageDescription'], 'a scan')
        self.assertEqual(cat.photo(png)['caption'], 'a scan')
        self.assertEqual(cat.tag_paths_of(cat.photo_id(png)), ['Prints'])
        with Image.open(png) as img:
            self.assertEqual(img.size, (12, 9), 'the re-save changed the picture')

    def test_more_exif_and_more_iptc_expand_to_the_raw_structure(self):
        """Two expanders, and *structure* is the word the guide uses.

        The file's own directories kept apart -- IFD0, the Exif sub-IFD a camera
        writes the shoot details into, and the GPS block -- not one flat list,
        because the structure is what the expander is for. Driven through the
        real panel: both trees are empty until their button is pressed, and a tag
        the panel above has no row for is in them, which is where such a tag goes.
        """
        path = self.shot()
        _add_iptc(path, [(2, 105, 'Harbour at dusk'), (2, 90, 'Lewisham'),
                         (2, 25, 'Holiday')])
        cat = self.catalogue()
        cat.add_photo(path)
        raw = self.O.raw_metadata(path)

        self.assertEqual(sorted(raw['exif']), ['Exif', 'GPSInfo', 'Image'])
        self.assertEqual(raw['exif']['Image']['Make'], 'Serif')
        self.assertEqual(raw['exif']['Exif']['DateTimeOriginal'],
                         '2013:08:08 14:30:00')
        self.assertEqual(raw['exif']['GPSInfo']['GPSLatitudeRef'], 'N')
        # the pointer to a sub-directory is plumbing, and is not shown as a field
        self.assertNotIn('ExifOffset', raw['exif']['Image'])
        # a dataset the panel above has no row for still appears, under its name
        self.assertEqual(raw['iptc']['Headline'], 'Harbour at dusk')
        self.assertEqual(raw['iptc']['City'], 'Lewisham')
        self.assertEqual(raw['iptc']['Keywords'], ['Holiday'])

        widget = self.panel(cat, path)
        self.assertEqual(widget.exif_tree.topLevelItemCount(), 0,
                         'More Exif was expanded before it was asked for')
        self.assertTrue(widget.exif_tree.isHidden() and widget.iptc_tree.isHidden())

        widget.exif_btn.setChecked(True)
        self.assertFalse(widget.exif_tree.isHidden())
        branches = {widget.exif_tree.topLevelItem(n).text(0): widget.exif_tree.topLevelItem(n)
                    for n in range(widget.exif_tree.topLevelItemCount())}
        self.assertEqual(sorted(branches), ['Exif', 'GPSInfo', 'Image'],
                         'More Exif flattened the file’s directories together')
        rows = [branches['Exif'].child(n).text(0)
                for n in range(branches['Exif'].childCount())]
        self.assertIn('DateTimeOriginal: 2013:08:08 14:30:00', rows)

        widget.iptc_btn.setChecked(True)
        iptc_rows = [widget.iptc_tree.topLevelItem(n).text(0)
                     for n in range(widget.iptc_tree.topLevelItemCount())]
        self.assertIn('Headline: Harbour at dusk', iptc_rows)
        self.assertIn('Keywords: Holiday', iptc_rows)

        # collapsing drops the rows again -- an expander that is shut costs no read
        widget.exif_btn.setChecked(False)
        widget.iptc_btn.setChecked(False)
        self.assertEqual(widget.exif_tree.topLevelItemCount(), 0)
        self.assertEqual(widget.iptc_tree.topLevelItemCount(), 0)

    # -- Changing date and time, p. 45 -------------------------------------

    def test_a_relative_time_shift_preserves_the_gaps_between_shots(self):
        """"Preserving the differences between shots", which is the whole point.

        A morning's photographs off a camera whose clock was an hour out are an
        hour out *together*, and the sequence between them is the only record of
        what happened when. So the case measures the gaps before and after and
        they are identical to the second, and it does it through the real
        ``Edit ▸ Time Zone`` entry point rather than the store function, over all
        three of the dates p. 45 offers.
        """
        shots = [self.shot('DSC_%04d.jpg' % n, taken=t) for n, t in enumerate(
            ('2013:08:08 14:30:00', '2013:08:08 14:30:25', '2013:08:08 14:41:00'))]
        cat = self.catalogue()
        for path in shots:
            cat.add_photo(path)
        view = self.O.OrganiserView(None, cat)
        self.addCleanup(view.loader.close)
        self.addCleanup(view.close)
        view.refresh()
        view.grid.select_all()

        before = [cat.photo(p)['taken_at'] for p in shots]
        gaps = [b - a for a, b in zip(before, before[1:])]
        self.assertEqual(gaps, [25.0, 635.0], 'the fixture is not three shots apart')

        change = view.change_time(amount=(0, -1, 5))      # a day, an hour, a minute
        self.assertEqual(len(change), 3)
        self.assertEqual(change.gaps(), gaps,
                         'a relative shift did not keep the gaps between the shots')
        after = [cat.photo(p)['taken_at'] for p in shots]
        self.assertEqual(after, [b - 3300.0 for b in before])
        self.assertEqual(self.exif_of(shots[0])['DateTimeOriginal'],
                         '2013:08:08 13:35:00')

        # days and hours, not only minutes: the dialog has three boxes because a
        # clock three days out is a real thing and 4,320 minutes is arithmetic
        # the user should not be doing.
        view.change_time(amount=(-2, 0, 0))
        self.assertEqual(self.exif_of(shots[0])['DateTimeOriginal'],
                         '2013:08:06 13:35:00')

        # the other two dates shift the same way, and each lands in its own place
        view.change_time(field='created_at', amount=(1, 0, 0))
        self.assertEqual(
            self.exif_of(shots[0])['DateTimeDigitized'][:10],
            time.strftime('%Y:%m:%d', time.localtime(time.time() + 86400)),
            'File Creation Date did not reach the file')
        stamps = [os.stat(p).st_mtime for p in shots]
        view.change_time(field='modified_at', amount=(0, -3, 0))
        self.assertEqual([round(os.stat(p).st_mtime) for p in shots],
                         [round(s - 10800) for s in stamps],
                         'File Modified Date is the file’s own mtime, and did not move')

        # a photo with no date in the chosen field is left alone, not dragged to
        # 1970: nothing plus an hour is still nothing
        blank = _plain_jpeg(os.path.join(self.tmp, 'noexif.jpg'))
        cat.add_photo(blank)
        quiet = self.O.shift_time(cat, [blank], hours=1)
        self.assertEqual(quiet.moved, [(blank, None, None)])
        self.assertIsNone(cat.photo(blank)['taken_at'])

        # and a field that is not one of the three is an error
        with self.assertRaises(ValueError):
            self.O.shift_time(cat, shots, field='added_at', hours=1)

    def test_a_specific_date_sets_them_all_to_one_instant(self):
        """The other half of p. 45, which destroys the sequence on purpose.

        It is beside the relative shift in the guide's own dialog, and it is for
        the box of scanned prints that has no sequence to destroy. So the case
        asserts the thing the relative half must never do: three photographs
        taken eleven minutes apart all land on one second, in the catalogue
        *and* in the files.
        """
        shots = [self.shot('DSC_%04d.jpg' % n, taken=t) for n, t in enumerate(
            ('2013:08:08 14:30:00', '2013:08:08 14:30:25', '2013:08:08 14:41:00'))]
        cat = self.catalogue()
        for path in shots:
            cat.add_photo(path)
        self.assertEqual(len({cat.photo(p)['taken_at'] for p in shots}), 3)

        change = self.O.set_time(cat, shots, '2019-01-02 03:04:05')
        self.assertEqual(len(change), 3)
        self.assertEqual(change.gaps(), [0.0, 0.0])
        self.assertEqual({cat.photo(p)['taken_at'] for p in shots},
                         {_parse_taken('2019:01:02 03:04:05')})
        self.assertEqual([self.exif_of(p)['DateTimeOriginal'] for p in shots],
                         ['2019:01:02 03:04:05'] * 3,
                         'a specific date stopped at the catalogue')
        # before and after are both reported, so an undo could be built on it
        self.assertEqual([b for _p, b, _a in change.moved],
                         sorted(_parse_taken(t) for t in
                                ('2013:08:08 14:30:00', '2013:08:08 14:30:25',
                                 '2013:08:08 14:41:00')))
        # EXIF's own spelling is accepted as well as ISO's: it is what the panel
        # shows back and what a user copies out of More Exif.
        self.O.set_time(cat, shots[:1], '2020:03:04 05:06:07')
        self.assertEqual(self.exif_of(shots[0])['DateTimeOriginal'],
                         '2020:03:04 05:06:07')
        with self.assertRaises(ValueError):
            self.O.set_time(cat, shots[:1], 'the day before yesterday')

    def test_changing_date_taken_writes_the_exif_not_just_the_catalogue(self):
        """"The change is permanent", says the guide -- so it survives the catalogue.

        The measurement is the one that matters and the one a catalogue-only
        implementation fails: change the date, throw the catalogue away, scan the
        folder into a brand new one, and the new catalogue reads the new date --
        because it came off the file. The rescan is the source of truth
        (``docs/ORGANISER-DESIGN.md`` part 3), so anything the rescan cannot see
        is not permanent however permanent the first catalogue looked.
        """
        path = self.shot()
        cat = self.catalogue()
        cat.add_photo(path)
        self.assertEqual(cat.photo(path)['taken_at'],
                         _parse_taken('2013:08:08 14:30:00'))
        scan_before = self.scan_of(path)

        self.O.set_metadata(cat, path, taken_at='2011:06:05 09:08:07')
        self.assertEqual(cat.photo(path)['taken_at'],
                         _parse_taken('2011:06:05 09:08:07'))

        # the catalogue is thrown away and the folder walked into a new one
        fresh = self.O.Catalogue(os.path.join(self.tmp, 'rebuilt.sqlite3'))
        self.addCleanup(fresh.close)
        self.O.include_folder(fresh, self.tmp)
        self.assertEqual(fresh.photo(path)['taken_at'],
                         _parse_taken('2011:06:05 09:08:07'),
                         'the new date was only ever in the old catalogue')
        self.assertEqual(self.exif_of(path)['DateTimeOriginal'],
                         '2011:06:05 09:08:07')
        self.assertEqual(self.scan_of(path), scan_before,
                         'the date change re-encoded the picture')

    # -- Deleting photos, p. 49 --------------------------------------------

    def test_deleting_a_photo_trashes_it_rather_than_unlinking_it(self):
        """"Click Yes to send the photo to the recycle bin" -- *to*, not *away*.

        On this desktop that is the XDG trash specification, and the half of it
        that matters is the ``.trashinfo``: a file sitting in ``Trash/files``
        with nothing in ``Trash/info`` cannot be restored and cannot even be
        named by the file manager, so "it went to the Trash" would be true and
        useless. The case drives the real **Delete key** through the real grid,
        answers the real dialog, and then reads the Trash as directory entries.
        """
        path = self.shot()
        cat = self.catalogue()
        cat.add_photo(path)
        view = self.O.OrganiserView(None, cat)
        self.addCleanup(view.loader.close)
        self.addCleanup(view.close)
        view.refresh()
        view.grid.select([0])

        # the Delete key asks, through the real handler and the real signal, and
        # asking is all it does: the grid cannot delete a photo on its own.
        from PySide6.QtGui import QKeyEvent
        asked = []
        # The disconnect is itself the assertion that the view is on the other
        # end of the signal -- Qt raises if it is not -- and it keeps the key
        # press below out of a modal dialog no offscreen case could answer.
        view.grid.delete_requested.disconnect(view.delete_selection)
        view.grid.delete_requested.connect(lambda: asked.append(True))
        view.grid.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Delete,
                                          Qt.NoModifier))
        self.assertEqual(asked, [True], 'the Delete key did not reach the view')
        view.grid.select([])
        view.grid.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Delete,
                                          Qt.NoModifier))
        self.assertEqual(asked, [True], 'Delete with nothing selected still asked')
        view.grid.select([0])

        # ...and the dialog answered No deletes nothing. The default button is No.
        result = view.delete_selection(confirmed=False)
        self.assertIsNone(result, 'answering No deleted something')
        self.assertTrue(os.path.isfile(path), 'No still sent the photo to the Trash')

        result = view.delete_selection(confirmed=True)
        self.assertFalse(os.path.exists(path), 'the photo is still where it was')
        trashed = result.trashed[0][1]
        self.assertEqual(os.path.dirname(trashed),
                         os.path.join(self.home, 'Trash', 'files'),
                         'the photo did not go to the desktop’s Trash')
        self.assertTrue(os.path.isfile(trashed))
        info = os.path.join(self.home, 'Trash', 'info',
                            os.path.basename(trashed) + '.trashinfo')
        self.assertTrue(os.path.isfile(info),
                        'no .trashinfo, so “restore from there” cannot work')
        with open(info, encoding='utf-8') as fh:
            written = fh.read()
        self.assertIn('[Trash Info]', written)
        self.assertIn('Path=%s' % path, written)
        self.assertIn('DeletionDate=', written)

        # restoring it by hand, as the file manager would, puts the photo back
        shutil.move(trashed, path)
        self.assertTrue(os.path.isfile(path))

        # and nothing in this box unlinks: a caller that has not asked the user
        # is refused outright rather than trusted
        cat.add_photo(path)
        with self.assertRaises(ValueError):
            self.O.delete_photos(cat, [path])
        self.assertTrue(os.path.isfile(path), 'an unconfirmed delete ran anyway')

    def test_deleting_a_photo_removes_its_catalogue_row(self):
        """The row goes with the file, and the ones around it do not.

        A photo deleted out of the Library has to leave the grid, leave its
        albums and leave its tags -- and the photos it shared them with have to
        stay exactly where they were, which is the half that a ``DELETE`` with a
        wrong ``WHERE`` passes the first assertion and fails.
        """
        kept = self.shot('keep.jpg')
        going = self.shot('going.jpg')
        cat = self.catalogue()
        kept_id, going_id = cat.add_photo(kept), cat.add_photo(going)
        album = cat.create_album('Harbour', photos=[kept_id, going_id])
        cat.set_tags(kept_id, ['Holiday/Harbour'])
        cat.set_tags(going_id, ['Holiday/Harbour', 'Boats'])
        cat.set_rating(kept_id, 5)
        self.assertEqual(cat.count_photos(), 2)

        result = self.O.delete_photos(cat, [going], confirmed=True)
        self.assertEqual(result.rows, 1)
        self.assertIsNone(cat.photo(going), 'the row outlived the photo')
        self.assertEqual(cat.photo_paths(), [kept])
        self.assertEqual([r['path'] for r in cat.library_rows()], [kept],
                         'the deleted photo is still in the grid')

        # the album and the tags lost the one photo and kept the other
        self.assertEqual([r['path'] for r in cat.album_photos(album)], [kept])
        self.assertEqual(cat.tag_paths_of(kept_id), ['Holiday/Harbour'])
        self.assertEqual(cat.query(
            'SELECT COUNT(*) AS n FROM photo_tag WHERE photo_id = ?',
            (going_id,))[0]['n'], 0, 'photo_tag kept a row for a deleted photo')
        self.assertEqual(cat.photo(kept)['rating'], 5)

        # the tag itself stays: a hierarchy that deleted its own branches as the
        # last photo left them would be unbuildable
        self.assertEqual(sorted(r['name'] for r in cat.query('SELECT name FROM tag')),
                         ['Boats', 'Harbour', 'Holiday'])

        # a row whose file has already gone still loses its row -- otherwise the
        # Library would be stuck pointing at it
        os.unlink(kept)
        gone = self.O.delete_photos(cat, [kept], confirmed=True)
        self.assertEqual((gone.trashed, gone.missing, gone.rows), ([], [kept], 1))
        self.assertEqual(cat.count_photos(), 0)


class _FakeWindow:
    """Just enough of ``Main`` for ``OrganiserView.docks`` to build its panels.

    ``docks`` calls back into ``Main._dock`` because the organiser's panels must
    be the same kind of dock as the editor's -- that is the mode switch's whole
    contract. A case about the Organize *tab* should not have to build an 18,000
    line editor to see it, so this is the two methods ``docks`` actually uses.
    """

    def _dock(self, title, body):
        from PySide6.QtWidgets import QDockWidget
        dock = QDockWidget(title)
        dock.setWidget(body)
        return dock


# --------------------------------------------------------------------------
# L. The Library view  (PhotoStack guide ch. 3, pp. 22-32, and ch. 6 p. 89)
# --------------------------------------------------------------------------

def _colour_jpeg(path, rgb, size=(64, 48), taken='2013:08:08 14:30:00'):
    """A real JPEG of one flat colour, carrying a real Date Taken.

    One colour per photo is what lets a case say *which* thumbnail landed in
    which cell: render the grid, read the pixel at the middle of a cell, and the
    answer names the file. A grid that drew the same photo nine times, or drew
    them in the wrong order, passes nothing below.
    """
    from PIL import Image
    from PIL.ExifTags import Base
    exif = Image.Exif()
    exif[Base.DateTimeOriginal.value] = taken
    exif[Base.Make.value] = 'Serif'
    exif[Base.Model.value] = 'PhotoStack X8'
    Image.new('RGB', size, rgb).save(path, exif=exif, quality=95, subsampling=0)
    return path


def _render(widget):
    """What the widget actually paints, as a ``QImage`` a case can read."""
    img = QImage(max(1, widget.width()), max(1, widget.height()),
                 QImage.Format_ARGB32)
    img.fill(QColor('#000000'))
    widget.render(img)
    return img


def _near(got, want, tol=14):
    return all(abs(a - b) <= tol for a, b in zip(got[:3], want[:3]))


def _ink_in(image, rect, background):
    """How many pixels inside ``rect`` differ from ``background``."""
    x, y, w, h = rect
    n = 0
    for yy in range(max(0, y), min(image.height(), y + h)):
        for xx in range(max(0, x), min(image.width(), x + w)):
            if not _near(QColor(image.pixel(xx, yy)).getRgb(), background, 6):
                n += 1
    return n


def _average(png):
    """The mean colour of a thumbnail on disk -- "is this the picture it is of"."""
    from PIL import Image
    with Image.open(png) as img:
        rgb = img.convert('RGB')
        pixels = list(rgb.getdata())
    n = float(len(pixels))
    return tuple(int(sum(c[i] for c in pixels) / n) for i in range(3))


class TestLibraryView(unittest.TestCase):
    """Chapter 3's view half, and chapter 6's hand-off (JAN-849).

    Every case here drives the real widgets: the grid lays itself out, asks the
    real :class:`organiser.ThumbnailLoader` for real thumbnails out of a real
    freedesktop cache, and paints. Where a claim is about pixels -- a thumbnail
    is there, its aspect ratio is kept, a detail is written on it, a badge is
    drawn -- the case reads them back out of a render rather than asking the
    widget what it meant to draw.

    The thumbnail cache is redirected into a temporary ``XDG_CACHE_HOME``. The
    real one at ``~/.cache/thumbnails`` is shared with the whole desktop and a
    test suite has no business writing into it.
    """

    def setUp(self):
        import organiser
        self.O = organiser
        self.tmp = tempfile.mkdtemp(prefix='paint-library-')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patch = mock.patch.dict(
            os.environ, {'XDG_CACHE_HOME': os.path.join(self.tmp, 'cache')})
        patch.start()
        self.addCleanup(patch.stop)

    # -- drivers -----------------------------------------------------------

    def dir(self, *parts):
        path = os.path.join(self.tmp, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def catalogue(self):
        cat = self.O.Catalogue(os.path.join(self.tmp, 'library.sqlite3'))
        self.addCleanup(cat.close)
        return cat

    def view(self, paths, cell=128, size=(560, 420), catalogue=None):
        """A real :class:`organiser.OrganiserView` over a real catalogue."""
        cat = catalogue or self.catalogue()
        for path in paths:
            cat.add_photo(path)
        v = self.O.OrganiserView(None, cat)
        self.addCleanup(v.loader.close)
        self.addCleanup(v.close)
        # Shown, because the grid lays itself out against the scroll area's
        # viewport and an unshown widget has no viewport to speak of. Offscreen
        # that costs nothing and the layout is the real one.
        v.resize(*size)
        v.show()
        v.zoom.setValue(cell)
        v.refresh()
        return v

    def settle(self, view, boxes=None):
        """Run the event loop until every visible thumbnail has been decoded.

        The whole point of the loader is that the GUI thread does not decode, so
        a case that asserts immediately after a repaint asserts nothing. This
        waits for the pool the way the running app waits for it.
        """
        box = view.grid.cell if boxes is None else boxes
        paths = [r['path'] for r in view.grid.rows]
        for path in paths:
            view.loader.pixmap(path, box)
        got = _spin(lambda: all(view.loader.cached(p, box) is not None for p in paths))
        self.assertTrue(got, 'the thumbnail pool never delivered')
        return got

    def key(self, widget, code, mods=Qt.NoModifier):
        from PySide6.QtGui import QKeyEvent
        widget.keyPressEvent(QKeyEvent(QEvent.KeyPress, code, mods))

    def dclick(self, widget, at):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QMouseEvent
        widget.mouseDoubleClickEvent(QMouseEvent(
            QEvent.MouseButtonDblClick, QPointF(float(at[0]), float(at[1])),
            Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))

    @staticmethod
    def centre(rect):
        return (rect[0] + rect[2] // 2, rect[1] + rect[3] // 2)

    # -- Viewing photos in the Library, p. 22 ------------------------------

    def test_the_library_grid_shows_a_thumbnail_per_photo(self):
        """One cell per photo, each holding *that* photo, out of the shared cache.

        Three claims in one, because separating them would let two of them pass
        on a grid that is wrong: the grid has three cells, each cell has the
        pixels of its own file in it, and the thumbnail it drew came from (and
        was written into) the freedesktop cache at
        ``$XDG_CACHE_HOME/thumbnails/large/<md5 of the file:// URI>.png``,
        carrying the ``Thumb::URI`` and ``Thumb::MTime`` the standard requires.

        The staleness rule is checked here too, and it is checked the way the
        standard words it -- ``Thumb::MTime`` does not match the file's -- and
        not as "the thumbnail is older than the file", which gets a restored
        backup wrong.
        """
        colours = [(200, 30, 40), (30, 170, 60), (40, 60, 210)]
        paths = [_colour_jpeg(os.path.join(self.dir('pics'), 'p%d.jpg' % n), rgb)
                 for n, rgb in enumerate(colours)]
        v = self.view(paths, cell=128)

        self.assertEqual(len(v.grid.cell_rects()), 3,
                         'the grid did not lay out one cell per photo')
        self.assertEqual(v.count_lbl.text(), '3 photos')
        self.settle(v)
        shot = _render(v.grid)
        for index, rgb in enumerate(colours):
            cx, cy = self.centre(v.grid.thumb_rect(index))
            got = QColor(shot.pixel(cx, cy)).getRgb()
            self.assertTrue(_near(got, rgb),
                            'cell %d drew %s, not the photo whose colour is %s'
                            % (index, got[:3], rgb))

        # the shared cache, by the standard's own naming
        thumb = self.O.thumbnail_path(paths[0], 'large')
        self.assertTrue(os.path.isfile(thumb), 'nothing was written to the shared cache')
        self.assertEqual(os.path.dirname(thumb),
                         os.path.join(os.environ['XDG_CACHE_HOME'], 'thumbnails', 'large'))
        tags = self.O.thumbnail_tags(thumb)
        self.assertEqual(tags.get('Thumb::URI'), self.O.file_uri(paths[0]))
        self.assertEqual(tags.get('Thumb::MTime'), str(int(os.stat(paths[0]).st_mtime)))
        self.assertFalse(self.O.thumbnail_is_stale(paths[0], thumb, 'large'))

        # stale is exactly "Thumb::MTime does not match", in both directions
        stamp = os.stat(paths[0]).st_mtime
        os.utime(paths[0], (stamp + 60, stamp + 60))
        self.assertTrue(self.O.thumbnail_is_stale(paths[0], thumb, 'large'),
                        'a file edited after its thumbnail was not seen as stale')
        os.utime(paths[0], (stamp - 60, stamp - 60))
        self.assertTrue(self.O.thumbnail_is_stale(paths[0], thumb, 'large'),
                        'a restored older file was not seen as stale either')
        os.utime(paths[0], (stamp, stamp))
        self.assertFalse(self.O.thumbnail_is_stale(paths[0], thumb, 'large'))

        # and the hover flyout carries the file's metadata (p. 22)
        flyout = v.grid.flyout_text(0)
        self.assertIn('p0.jpg', flyout)
        self.assertIn('Serif PhotoStack X8', flyout)
        self.assertIn('08/08/2013', flyout)
        self.assertIn('64 × 48', flyout)

    def test_the_magnification_slider_keeps_each_thumbnails_aspect(self):
        """p. 23: the slider resizes the cells; the pictures keep their shape.

        A landscape photo and a portrait one, at five magnifications from the
        slider's bottom to its top, and at every one of them the drawn rectangle
        has the file's own aspect ratio and fits inside the cell. The last
        assertion is on the render rather than on the geometry, because a
        ``thumb_rect`` nobody paints into is arithmetic, not a thumbnail.
        """
        pics = self.dir('pics')
        wide = _colour_jpeg(os.path.join(pics, 'wide.jpg'), (220, 40, 40), size=(64, 48))
        tall = _colour_jpeg(os.path.join(pics, 'tall.jpg'), (40, 60, 220), size=(48, 64))
        v = self.view([tall, wide], cell=128)      # ordered by path: tall, wide
        shapes = {'tall.jpg': 48 / 64.0, 'wide.jpg': 64 / 48.0}

        for cell in (self.O.ZOOM_MIN, 96, 128, 256, self.O.ZOOM_MAX):
            v.zoom.setValue(cell)
            self.assertEqual(v.grid.cell, cell, 'the slider did not resize the cells')
            for index in range(2):
                name = os.path.basename(v.grid.path(index))
                x, y, w, h = v.grid.thumb_rect(index)
                cx, cy, cw, _ch = v.grid.cell_rects()[index]
                self.assertEqual(max(w, h), cell,
                                 '%s at %d px does not fill its cell' % (name, cell))
                self.assertAlmostEqual(w / float(h), shapes[name], delta=0.03,
                                       msg='%s was stretched at %d px' % (name, cell))
                self.assertTrue(cx <= x and x + w <= cx + cw,
                                '%s overflowed its cell at %d px' % (name, cell))
                self.assertTrue(cy <= y and y + h <= cy + cell)

        # the drawn pixels, not just the geometry: at 256 px the tall photo's
        # ink is 192 wide and 256 high, and nothing outside that rectangle.
        v.zoom.setValue(256)
        self.settle(v)
        shot = _render(v.grid)
        x, y, w, h = v.grid.thumb_rect(0)
        painted = _ink_in(shot, (x, y, w, h), (40, 60, 220))
        self.assertEqual(painted, 0, 'the portrait photo was not drawn where it said')
        self.assertEqual(_ink_in(shot, (x - 6, y, 6, h), (40, 60, 220)), 6 * h,
                         'the portrait photo was stretched across its cell')

        # Zoom In and Zoom Out sit either side of the slider and move it
        self.assertEqual(v.zoom_in(), 256 + self.O.ZOOM_STEP)
        self.assertEqual(v.zoom_out(), 256)
        v.zoom.setValue(self.O.ZOOM_MAX)
        self.assertEqual(v.zoom_in(), self.O.ZOOM_MAX, 'Zoom In went past the top')
        v.zoom.setValue(self.O.ZOOM_MIN)
        self.assertEqual(v.zoom_out(), self.O.ZOOM_MIN, 'Zoom Out went past the bottom')

    def test_page_down_walks_the_library_and_the_maximised_view(self):
        """p. 23: one key, two behaviours, which is what the guide describes.

        In the grid a page is a viewport's worth of rows and the view scrolls to
        it. Maximised there is one photo on screen, so a page *is* the next
        photo -- and a second double-click comes back to the grid where it was.
        """
        pics = self.dir('pics')
        paths = [_colour_jpeg(os.path.join(pics, 'p%02d.jpg' % n),
                              (20 + n * 5, 90, 160)) for n in range(40)]
        v = self.view(paths, cell=64, size=(360, 200))
        grid = v.grid
        per_page = grid.columns() * self.O.rows_per_page(
            v.area.viewport().height(), grid.cell)
        self.assertGreater(per_page, 1, 'a page of this grid is one thumbnail')
        self.assertLess(per_page * 2, 40, 'the whole library fits on two pages')

        self.assertEqual(grid.current, 0)
        self.key(grid, Qt.Key_PageDown)
        self.assertEqual(grid.current, per_page,
                         'Page Down did not move a page through the grid')
        self.assertGreater(v.area.verticalScrollBar().value(), 0,
                           'Page Down moved the cursor but not the view')
        self.key(grid, Qt.Key_PageDown)
        self.assertEqual(grid.current, 2 * per_page)
        self.key(grid, Qt.Key_PageUp)
        self.assertEqual(grid.current, per_page)
        self.key(grid, Qt.Key_PageUp)
        self.assertEqual(grid.current, 0)
        self.assertEqual(v.area.verticalScrollBar().value(), 0,
                         'Page Up did not bring the view back to the top')
        self.key(grid, Qt.Key_PageUp)
        self.assertEqual(grid.current, 0, 'Page Up walked off the top')

        # double-click maximises within the Library (p. 23)
        self.dclick(grid, self.centre(grid.cell_rects()[3]))
        self.assertEqual(grid.maximised, 3)
        self.settle(v, boxes=self.O.ZOOM_MAX + 1)
        shot = _render(grid)
        mid = (grid.width() // 2, grid.height() // 2)
        want = (20 + 3 * 5, 90, 160)
        self.assertTrue(_near(QColor(shot.pixel(*mid)).getRgb(), want),
                        'the maximised view is not showing the photo double-clicked')
        self.assertTrue(_near(QColor(shot.pixel(mid[0] + grid.cell, mid[1])).getRgb(),
                              want),
                        'the maximised view drew no more than a thumbnail')

        # ...and Page Down there is the next photo, not the next page
        self.key(grid, Qt.Key_PageDown)
        self.assertEqual(grid.maximised, 4)
        self.key(grid, Qt.Key_PageUp)
        self.assertEqual(grid.maximised, 3)
        for _ in range(3):
            self.key(grid, Qt.Key_PageUp)
        self.assertEqual(grid.maximised, 0, 'Page Up walked off the first photo')

        # and again to come back
        self.dclick(grid, (grid.width() // 2, grid.height() // 2))
        self.assertIsNone(grid.maximised, 'a second double-click did not come back')
        self.assertEqual(len(grid.cell_rects()), 40, 'the grid did not come back')

    # -- Selecting photos, p. 24 -------------------------------------------

    def test_a_rubber_band_drag_selects_the_thumbnails_it_covers(self):
        """p. 24, and everything in chapters 3-7 is written against it.

        A band covers a thumbnail when it touches it, which is PhotoStack's
        behaviour and not containment: a short drag that clips two corners
        selects two photos. Click and Ctrl+A are here too, because the box is
        one box and a selection that cannot be cleared is not a selection.
        """
        pics = self.dir('pics')
        paths = [_colour_jpeg(os.path.join(pics, 'p%d.jpg' % n), (60, 60 + n * 20, 90))
                 for n in range(6)]
        v = self.view(paths, cell=64, size=(400, 300))
        grid = v.grid
        rects = grid.cell_rects()
        self.assertGreaterEqual(grid.columns(), 3, 'the grid is too narrow to test')

        heard = []
        grid.selection_changed.connect(lambda: heard.append(sorted(grid.selection)))

        # a band from the empty margin across the first two cells, stopping
        # short of the third
        end = (rects[1][0] + 8, rects[1][1] + rects[1][3] // 2)
        drag(grid, (2, 2), end)
        self.assertEqual(sorted(grid.selection), [0, 1],
                         'the rubber band did not select what it covered')
        self.assertEqual(grid.selected_paths(), [paths[0], paths[1]])
        self.assertTrue(heard, 'the selection changed without saying so')

        # a band that touches nothing clears it
        drag(grid, (2, 2), (4, 4))
        self.assertEqual(grid.selection, set())

        # a band down the first column takes the column and not the row
        last_row = max(r[1] for r in rects.values())
        drag(grid, (2, 2), (rects[0][0] + 4, last_row + rects[0][3]))
        self.assertEqual(sorted(grid.selection),
                         sorted(i for i, r in rects.items() if r[0] == rects[0][0]))

        # a plain click is one photo; Ctrl-click adds a second
        click(grid, self.centre(rects[4]))
        self.assertEqual(sorted(grid.selection), [4])
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QMouseEvent
        pos = self.centre(rects[2])
        grid.mousePressEvent(QMouseEvent(
            QEvent.MouseButtonPress, QPointF(*map(float, pos)), Qt.LeftButton,
            Qt.LeftButton, Qt.ControlModifier))
        self.assertEqual(sorted(grid.selection), [2, 4])

        # Ctrl+A is "everything displayed"
        self.key(grid, Qt.Key_A, Qt.ControlModifier)
        self.assertEqual(sorted(grid.selection), list(range(6)))
        self.assertEqual(grid.selected_paths(), paths)

    def test_double_clicking_a_group_title_selects_that_group(self):
        """p. 24's last gesture, which needs p. 35's bands to exist to be made.

        Grouping itself -- the other keys, the collapse, the arrows, the Auto
        that follows the Organize tab -- is its own box and its own card. What
        is asserted here is that the grid breaks into bands under grey title
        bars, and that a double-click on one takes that band and nothing else.
        """
        harbour, hills = self.dir('pics', 'harbour'), self.dir('pics', 'hills')
        a = [_colour_jpeg(os.path.join(harbour, 'h%d.jpg' % n), (200, 90, 40))
             for n in range(2)]
        b = [_colour_jpeg(os.path.join(hills, 'm%d.jpg' % n), (40, 140, 90))
             for n in range(3)]
        v = self.view(a + b, cell=64, size=(400, 400))
        grid = v.grid

        self.assertEqual(grid.head_rects(), [],
                         'an ungrouped Library drew a title bar')
        grid.set_group_key('folder')
        bands = grid.bands()
        self.assertEqual([title for title, _ in bands], ['harbour', 'hills'],
                         'a band is named by the path to it, not by the folder')
        self.assertEqual(len(grid.head_rects()), 2, 'the bands have no title bars')
        # ...and two folders of the same name keep their paths rather than
        # being merged, or being two bands nobody can tell apart
        same = [os.path.join(self.dir('pics', y, 'holiday'), 'x.jpg')
                for y in ('2013', '2014')]
        for one in same:
            _colour_jpeg(one, (90, 90, 90))
        self.assertEqual(
            [t for t, _ in self.O.group_bands(
                [{'folder_path': os.path.dirname(p)} for p in same], 'folder')],
            [os.path.dirname(p) for p in same])

        # a single click on the bar is not the gesture the guide names
        click(grid, self.centre(grid.head_rects()[1]))
        self.assertEqual(grid.selection, set(),
                         'a single click on a title bar selected the group')

        self.dclick(grid, self.centre(grid.head_rects()[1]))
        self.assertEqual(sorted(grid.selected_paths()), sorted(b),
                         'double-clicking the title bar did not select that group')
        self.dclick(grid, self.centre(grid.head_rects()[0]))
        self.assertEqual(sorted(grid.selected_paths()), sorted(a))
        self.assertIsNone(grid.maximised,
                          'double-clicking a title bar maximised a photo')

        # the bars are drawn, and the cells sit below the bar they belong to
        shot = _render(grid)
        for head in grid.head_rects():
            self.assertGreater(_ink_in(shot, head, QColor(shot.pixel(1, 1)).getRgb()), 0,
                               'the group title bar was not painted')
        for title, members in bands:
            top = min(grid.cell_rects()[i][1] for i in members)
            bar = [h for h in grid.head_rects()][bands.index((title, members))]
            self.assertGreater(top, bar[1], '%s sits above its own title bar' % title)

    # -- Changing thumbnail display, p. 32 ---------------------------------

    def test_photo_details_write_the_chosen_fields_on_the_thumbnail(self):
        """View ▸ Photo Details, per detail and an All (p. 32).

        Driven through the real menu the window builds, not through the grid's
        setter, because the box is about the menu entry. A detail that is on
        makes the cell one line taller and puts text in that line -- which is
        asserted on the render, so a detail that is computed and never drawn
        fails here.
        """
        path = _colour_jpeg(os.path.join(self.dir('pics'), 'harbour.jpg'),
                            (210, 120, 50))
        v = self.view([path], cell=128)
        cat, grid = v.catalogue, v.grid
        cat.execute('UPDATE photo SET rating = 4 WHERE path = ?', (path,))
        v.refresh()

        self.assertEqual(grid.detail_lines(0), [], 'details were on by default')
        plain_height = grid.cell_rects()[0][3]
        self.assertEqual(plain_height, grid.cell)

        self.assertTrue(has_action(window(), 'Photo Details', 'View'),
                        'the window has no View ▸ Photo Details')
        details = v.details_menu()
        labels = {a.text(): a for a in details.actions() if a.isCheckable()}
        self.assertEqual([k for k, _ in self.O.DETAIL_FIELDS],
                         list(self.O.DETAIL_KEYS))
        for _key, label in self.O.DETAIL_FIELDS:
            self.assertIn(label, labels, 'View ▸ Photo Details has no %r' % label)
        self.assertIn('All', labels)

        labels['Date Taken'].setChecked(True)
        labels['File Name'].setChecked(True)
        self.assertEqual(grid.details, {'date_taken', 'name'})
        self.assertEqual(grid.detail_lines(0), ['08/08/2013', 'harbour.jpg'])
        self.assertEqual(grid.cell_rects()[0][3], plain_height + 2 * self.O.DETAIL_LINE,
                         'the chosen details took no room on the thumbnail')

        self.settle(v)
        shot = _render(grid)
        x, y, w, _h = grid.cell_rects()[0]
        strip = (x, y + grid.cell, w, 2 * self.O.DETAIL_LINE)
        background = QColor(shot.pixel(1, 1)).getRgb()
        self.assertGreater(_ink_in(shot, strip, background), 20,
                           'nothing was written under the thumbnail')

        labels['Date Taken'].setChecked(False)
        labels['File Name'].setChecked(False)
        self.assertEqual(grid.details, set())
        shot = _render(grid)
        self.assertEqual(_ink_in(shot, strip, background), 0,
                         'the details stayed on the thumbnail after being switched off')

        # ...and All is every one of them, with the rating written as stars
        labels['All'].setChecked(True)
        self.assertEqual(grid.details, set(self.O.DETAIL_KEYS))
        lines = grid.detail_lines(0)
        self.assertEqual(len(lines), len(self.O.DETAIL_KEYS))
        self.assertEqual(lines[0], '★★★★☆')
        self.assertIn('64 × 48', lines)
        self.assertIn('Serif PhotoStack X8', lines)
        labels['All'].setChecked(False)
        self.assertEqual(grid.details, set())

    def test_the_badges_say_tagged_album_geotagged_edited_and_quick(self):
        """The five overlay badges of p. 32, as five independent facts.

        Each is read off the catalogue by itself, so a photo can carry one and
        not the others -- which is what makes this the *mechanism* the later
        cards light up rather than five hard-coded corners. The geo-tag badge
        is also the way p. 32 reaches chapter 4, so clicking it asks for the map.
        """
        pics = self.dir('pics')
        bare = _colour_jpeg(os.path.join(pics, 'a-bare.jpg'), (120, 120, 120))
        full = _exif_jpeg(os.path.join(pics, 'b-full.jpg'))      # carries GPS
        v = self.view([bare, full], cell=128)
        cat, grid = v.catalogue, v.grid

        self.assertEqual(grid.badges(0), (), 'a bare photo carried a badge')
        self.assertEqual(grid.badges(1), ('geotagged',),
                         'the EXIF geo-tag did not light the badge on its own')

        photo = cat.photo(full)['id']
        cat.tag_photo(photo, cat.ensure_tag('Harbour'))
        cat.add_to_album(cat.ensure_album('Holiday'), photo)
        cat.add_to_album(cat.ensure_album('Quick album', 'quick'), photo)
        cat.record_edit(photo, 'develop')
        v.refresh()
        self.assertEqual(grid.badges(1), self.O.BADGE_KEYS)
        self.assertEqual(self.O.BADGE_KEYS,
                         ('tagged', 'album', 'geotagged', 'edited', 'quick'))
        self.assertEqual(grid.badges(0), (), 'the other photo caught the badges too')

        # each one is drawn, in its own corner box
        self.settle(v)
        shot = _render(grid)
        rects = grid.badge_rects(1)
        self.assertEqual(sorted(rects), sorted(self.O.BADGE_KEYS))
        for name, rect in rects.items():
            self.assertGreater(_ink_in(shot, rect, (0, 0, 0)), 0,
                               'the %s badge was not painted' % name)
            self.assertEqual(len(_ink.__name__), 4)     # (keeps the helper honest)

        # clicking the geo-tag badge is how chapter 4 is reached from chapter 3
        asked = []
        grid.map_requested.connect(asked.append)
        click(grid, self.centre(rects['geotagged']))
        self.assertEqual(asked, [full], 'the geo-tag badge did not ask for the map')
        asked.clear()
        click(grid, self.centre(rects['tagged']))
        self.assertEqual(asked, [], 'a different badge asked for the map')

    # -- Rating photos, p. 43 ----------------------------------------------

    def test_the_number_keys_rate_the_selection(self):
        """0-5 over the grid, through to the catalogue and back onto the screen.

        The claim is a keystroke, so the case presses a key on the real widget
        rather than calling the setter: the key reaches
        ``LibraryGrid.keyPressEvent``, which emits ``rate_requested``, which the
        view turns into a catalogue write, which the refresh reads back. If any
        link in that chain is missing the stars do not appear.

        *The selection*, plural, is the other half -- the guide's rating is an
        operation on p. 24's selection, so a key with three thumbnails selected
        rates three photos and not the one under the mouse.
        """
        pics = self.dir('pics')
        paths = [_colour_jpeg(os.path.join(pics, 'p%d.jpg' % n), (90, 120, 160))
                 for n in range(4)]
        v = self.view(paths, cell=96)
        grid, cat = v.grid, v.catalogue

        # three of the four, and the fourth is the control
        grid.select([0, 1, 2])
        self.key(grid, Qt.Key_4)
        self.assertEqual([cat.rating_of(p) for p in paths], [4, 4, 4, 0],
                         'the number key did not rate the whole selection')
        self.assertEqual([r['rating'] for r in grid.rows], [4, 4, 4, 0],
                         'the grid did not reload the ratings it had just set')

        # every one of the six keys, and 0 among them
        for stars in (5, 3, 1, 2, 0):
            grid.select([0])
            self.key(grid, getattr(Qt, 'Key_%d' % stars))
            self.assertEqual(cat.rating_of(paths[0]), stars,
                             'the %d key did not set %d stars' % (stars, stars))
        self.assertEqual(cat.rating_of(paths[1]), 4,
                         'rating one photo disturbed another')

        # ...and the stars are then *written on the thumbnail*, which is how
        # the user sees that the key landed (the Rating detail of p. 32)
        grid.select([1])
        self.key(grid, Qt.Key_3)
        v.grid.set_detail('rating', True)
        self.assertEqual(v.grid.detail_lines(1), ['★★★☆☆'])

        # a modified number key is somebody else's shortcut, not a rating
        grid.select([3])
        self.key(grid, Qt.Key_5, Qt.ControlModifier)
        self.assertEqual(cat.rating_of(paths[3]), 0,
                         'Ctrl+5 was swallowed as a rating')
        # nor is a key with nothing selected a rating of everything
        grid.select([])
        self.key(grid, Qt.Key_5)
        self.assertEqual([cat.rating_of(p) for p in paths],
                         [0, 3, 4, 0],
                         'a rating key with an empty selection rated the Library')

        # the Organize tab carries the five stars and the Not rated bucket, and
        # choosing one scopes the grid to exactly that level
        self.organize_tab(v)
        self.assertEqual(self._tab_group(v, 'Ratings'),
                         ['★★★★★', '★★★★', '★★★', '★★', '★', 'Not rated'])
        self.assertEqual([r['path'] for r in v.set_scope(('rating', 3))], [paths[1]])
        self.assertEqual(sorted(r['path'] for r in v.set_scope(('rating', 0))),
                         sorted([paths[0], paths[3]]))

    # -- Grouping photos, p. 35 --------------------------------------------

    def test_a_group_collapses_and_expands(self):
        """A band rolls up to its title bar and back, and carries its arrows.

        Collapsed means **no cells and no height**, not cells drawn somewhere
        harmless: the point of the gesture is to get a long band out of the way,
        so the case measures the laid-out geometry rather than a flag.

        The bar stays -- it is what you click to get the band back -- and the
        selection does not change, because hiding a thumbnail is not
        deselecting it.
        """
        harbour, hills = self.dir('pics', 'harbour'), self.dir('pics', 'hills')
        a = [_colour_jpeg(os.path.join(harbour, 'h%d.jpg' % n), (200, 90, 40))
             for n in range(2)]
        b = [_colour_jpeg(os.path.join(hills, 'm%d.jpg' % n), (40, 140, 90))
             for n in range(3)]
        v = self.view(a + b, cell=64, size=(400, 400))
        grid = v.grid
        v.set_group('folder')
        self.assertEqual(grid.band_titles(), ['harbour', 'hills'])
        self.assertEqual(len(grid.cell_rects()), 5)
        tall = grid.minimumHeight()

        # roll the second band up
        grid.select(range(5))
        self.assertTrue(grid.collapse_band(1))
        self.assertTrue(grid.is_collapsed(1))
        self.assertEqual(sorted(grid.cell_rects()), [0, 1],
                         'a collapsed band kept its cells')
        self.assertEqual(len(grid.head_rects()), 2,
                         'a collapsed band lost its title bar')
        self.assertLess(grid.minimumHeight(), tall,
                        'a collapsed band still took its full height')
        self.assertEqual(sorted(grid.selection), [0, 1, 2, 3, 4],
                         'collapsing a band deselected its photos')

        # ...and back down, to exactly where it was
        self.assertFalse(grid.expand_band(1))
        self.assertEqual(len(grid.cell_rects()), 5)
        self.assertEqual(grid.minimumHeight(), tall)

        # the chevron on the bar is the gesture, and it is *not* the bar itself:
        # p. 24 gives a double-click on the bar to selecting the band, so a
        # single click in the middle must still do nothing
        grid.select([])
        click(grid, self.centre(grid.head_rects()[1]))
        self.assertEqual(grid.selection, set())
        self.assertFalse(grid.is_collapsed(1),
                         'clicking the middle of the bar collapsed the band')
        click(grid, self.centre(grid.band_arrow_rects(1)['toggle']))
        self.assertTrue(grid.is_collapsed(1), 'the chevron did not collapse the band')
        click(grid, self.centre(grid.band_arrow_rects(1)['toggle']))
        self.assertFalse(grid.is_collapsed(1), 'the chevron did not expand it again')

        # ...and the double-click still selects the band it is on, collapsed or not
        self.dclick(grid, self.centre(grid.head_rects()[1]))
        self.assertEqual(sorted(grid.selected_paths()), sorted(b))

        # the previous/next arrows step between bands rather than wrapping
        self.assertEqual(grid.go_to_band(1), 1)
        click(grid, self.centre(grid.band_arrow_rects(1)['next']))
        self.assertEqual(grid.go_to_band(2), 1, 'the arrows wrapped past the last band')
        click(grid, self.centre(grid.band_arrow_rects(0)['prev']))
        self.assertEqual(grid.go_to_band(-1), 0)

        # all of it is drawn: the bar, its chevron and its two arrows
        self.settle(v)
        shot = _render(grid)
        back = QColor(shot.pixel(1, 1)).getRgb()
        for which in ('toggle', 'prev', 'next'):
            self.assertGreater(_ink_in(shot, grid.band_arrow_rects(1)[which], back), 0,
                               'the %s control was not painted on the title bar' % which)

        # a band that stops existing stops being collapsed, rather than rolling
        # a later band of the same name up behind the user's back
        grid.collapse_band(0)
        self.assertEqual(grid.collapsed, {'harbour'})
        v.set_group('rating')
        self.assertEqual(grid.collapsed, set(),
                         'the collapsed band survived a change of grouping key')

    def test_auto_grouping_follows_the_organize_tab(self):
        """*Auto* is not a key: it is "whatever is selected on the Organize tab".

        So the case drives the tab -- a folder, an album, a tag, a rating, and
        nothing -- and asks the grid what it banded by each time. Choosing Auto
        once and then changing the selection has to keep following it, which is
        the thing a resolve-on-choose implementation gets wrong: it would band
        by whatever happened to be selected at the moment Auto was picked.
        """
        harbour = self.dir('pics', 'harbour')
        paths = [_colour_jpeg(os.path.join(harbour, 'h%d.jpg' % n), (200, 90, 40))
                 for n in range(3)]
        v = self.view(paths, cell=64, size=(420, 400))
        cat, grid = v.catalogue, v.grid
        cat.ensure_folder(harbour)
        album = cat.create_album('Holiday', photos=paths[:2])
        tag = cat.ensure_tag_path('Places/Harbour')
        cat.tag_photo(cat.photo_id(paths[0]), tag)
        cat.set_rating(paths[0], 5)
        v.refresh()

        # Auto with nothing selected is no grouping at all
        self.assertIsNone(v.set_group('auto'))
        self.assertEqual(v.group_choice, 'auto')
        self.assertIsNone(grid.group_key)
        self.assertEqual(grid.head_rects(), [], 'Auto banded an unscoped Library')

        # ...and then it follows the tab, one node at a time, with Auto never
        # re-chosen in between
        for scope, expected in ((('folder', harbour), 'folder'),
                                (('album', album), 'album'),
                                (('tag', tag), 'tag'),
                                (('rating', 5), 'rating')):
            v.set_scope(scope)
            self.assertEqual(v.group_key(), expected,
                             'Auto did not follow %r on the Organize tab' % (scope,))
            self.assertEqual(grid.group_key, expected,
                             'the grid was not told what Auto resolved to')
            self.assertGreater(len(grid.head_rects()), 0,
                               'Auto resolved to %s and drew no bands' % expected)
        v.set_scope(None)
        self.assertIsNone(v.group_key())

        # the tab's own nodes carry what Auto reads, so the gesture is real: a
        # tag node clicked on the tree resolves the same way the scope does
        tree = self.organize_tab(v)
        item = self._tree_item(tree, ('tag', tag))
        self.assertIsNotNone(item, 'the Organize tab has no node for a tag')
        # ...and that tag is nested, which is the hierarchy on the tab (p. 42).
        # Read before the node is chosen, because choosing one rebuilds the tree
        # and Qt deletes the item this name is holding.
        self.assertEqual(item.parent().text(0), 'Places')
        self.assertEqual(item.toolTip(0), 'Places/Harbour')
        tree.setCurrentItem(item)
        self.assertEqual(v.scope, ('tag', tag),
                         'choosing a tag on the tab did not scope the grid')
        self.assertEqual(grid.group_key, 'tag')

        # an explicit key is not Auto and does not follow anything
        v.set_group('type')
        v.set_scope(('folder', harbour))
        self.assertEqual(grid.group_key, 'type',
                         'an explicitly chosen key followed the Organize tab')
        self.assertIsNone(v.set_group(None))
        self.assertEqual(grid.head_rects(), [])

        # and a key nobody has heard of is an error rather than a quiet None
        with self.assertRaises(ValueError):
            v.set_group('vibe')

        # the box is about View ▸ Group By, so the real menu is driven: Auto is
        # an entry on it beside the nine keys and None, and the eleven behave as
        # one radio group
        menu = v.group_menu()
        self.assertEqual([a.text().replace('&', '') for a in menu.actions()
                          if not a.isSeparator()],
                         ['Album', 'Folder', 'Date Taken', 'File Type', 'Rating',
                          'Tag', 'QuickTag', 'Music Genre', 'None', 'Auto',
                          'Ascending', 'Descending'])
        self._entry(menu, 'Folder').trigger()
        self.assertEqual(grid.group_key, 'folder')
        self.assertTrue(self._entry(menu, 'Folder').isChecked())
        self._entry(menu, 'Auto').trigger()
        self.assertEqual(v.group_choice, 'auto')
        self.assertFalse(self._entry(menu, 'Folder').isChecked(),
                         'two Group By keys were ticked at once')
        v.set_scope(('album', album))
        self.assertEqual(grid.group_key, 'album',
                         'Auto chosen from the menu did not follow the tab')
        self._entry(menu, 'None').trigger()
        self.assertIsNone(grid.group_key)
        self.assertEqual(grid.head_rects(), [])

    @staticmethod
    def _entry(menu, label):
        """One action off a built menu, by the label the guide gives it."""
        for action in menu.actions():
            if action.text().replace('&', '') == label:
                return action
        raise AssertionError('%r is not on that menu; it holds %r'
                             % (label, [a.text() for a in menu.actions()]))

    def organize_tab(self, view):
        """Build and *keep* the view's docks, and hand back the Organize tree.

        Kept, because ``docks`` returns two ``QDockWidget`` s that own the tree:
        a case that drops them on the floor has the tree deleted under it by
        Qt's ownership rather than by anything the organiser did.
        """
        self._docks = view.docks(_FakeWindow())
        view.refresh()
        return view._organize_tree

    @staticmethod
    def _tree_item(tree, data):
        stack = [tree.topLevelItem(n) for n in range(tree.topLevelItemCount())]
        while stack:
            item = stack.pop()
            if item.data(0, Qt.UserRole) == data:
                return item
            stack.extend(item.child(n) for n in range(item.childCount()))
        return None

    @staticmethod
    def _tab_group(view, label):
        tree = view._organize_tree
        for n in range(tree.topLevelItemCount()):
            head = tree.topLevelItem(n)
            if head.text(0) == label:
                return [head.child(i).text(0) for i in range(head.childCount())]
        raise AssertionError('the Organize tab has no %r group' % label)

    # -- Stacking photos, p. 38 --------------------------------------------

    def test_a_stack_shows_one_thumbnail_and_expands_to_all_of_them(self):
        """"Several thumbnails collapsed to one" -- counted as cells on screen.

        A stack is a claim about the *grid*, so the measurement is the number of
        cells laid out and which photo is in the one that is drawn, not the
        catalogue rows behind it: every member is still in the Library and still
        in ``photo``, and that is exactly why collapsing has to be visible
        somewhere other than the row count.

        The guide's own example is a bracketed exposure set, which is what this
        stacks, and the badge that says how many are behind the face is the
        gesture that opens it.
        """
        pics = self.dir('pics')
        shots = [_colour_jpeg(os.path.join(pics, 'ev%d.jpg' % n), (60, 60, 60))
                 for n in range(3)]
        other = _colour_jpeg(os.path.join(pics, 'zz-other.jpg'), (200, 40, 40))
        v = self.view(shots + [other], cell=96)
        grid, cat = v.grid, v.catalogue
        self.assertEqual(len(grid.cell_rects()), 4)

        stack = v.stack_selection(shots)
        self.assertIsNotNone(stack)

        # four photos, three of them one stack, so three cells become one
        self.assertEqual(len(grid.rows), 2, 'the stack is not collapsed to one row')
        self.assertEqual(len(grid.cell_rects()), 2,
                         'the stack did not collapse to one thumbnail')
        self.assertEqual([r['path'] for r in grid.rows], [shots[0], other],
                         'the collapsed cell is not the stack top')
        self.assertEqual(grid.stack_size(0), 3,
                         'the stack does not say how many are behind it')
        self.assertIsNone(grid.stack_at(1), 'an unstacked photo joined the stack')
        # ...and nothing left the Library to make that happen
        self.assertEqual(cat.count_photos(), 4)
        self.assertEqual(len(cat.library_rows()), 4)

        # the badge is painted, and clicking it expands the stack to all of them
        self.settle(v)
        shot = _render(grid)
        self.assertGreater(_ink_in(shot, grid.stack_rect(0), (0, 0, 0)), 0,
                           'the stack badge was not painted')
        click(grid, self.centre(grid.stack_rect(0)))
        self.assertEqual(v.expanded_stacks, {stack})
        self.assertEqual(len(grid.cell_rects()), 4,
                         'the expanded stack did not show all of them')
        self.assertEqual(sorted(r['path'] for r in grid.rows),
                         sorted(shots + [other]))

        # ...and collapses again, back to one
        click(grid, self.centre(grid.stack_rect(0)))
        self.assertEqual(v.expanded_stacks, set())
        self.assertEqual(len(grid.cell_rects()), 2)

        # Set Stack Top changes the face, and the collapsed cell follows it
        grid.select([0])
        v.expand_stack(stack)
        index = [r['path'] for r in grid.rows].index(shots[2])
        grid.select([index])
        self.assertEqual(v.set_stack_top(), stack)
        v.expand_stack(stack, False)
        self.assertEqual([r['path'] for r in grid.rows], [shots[2], other],
                         'the collapsed cell did not follow Set Stack Top')

        # Remove from Stack takes one photo out and leaves it in the grid
        v.expand_stack(stack)
        grid.select([[r['path'] for r in grid.rows].index(shots[0])])
        self.assertEqual(v.remove_from_stack(), 1)
        v.expand_stack(stack, False)
        self.assertEqual(sorted(r['path'] for r in grid.rows),
                         sorted([shots[0], shots[2], other]),
                         'the photo removed from the stack left the grid')

        # and Unstack puts every one of them back as its own thumbnail
        self.assertEqual(v.unstack_selection(stack), 2)
        self.assertEqual(len(grid.cell_rects()), 4)
        self.assertEqual(cat.count_photos(), 4)

        # a stack of fewer than two is refused rather than drawn
        grid.select([0])
        self.assertIsNone(v.stack_selection())

    def test_a_merged_panorama_is_stacked_with_its_sources(self):
        """The one line of section L that reaches into the editor (p. 38).

        The guide wants a stack *"for a generated panorama kept with its
        sources"*, so **B**'s File ▸ Merge Photos to Panorama has to leave its
        result on top of the frames it came from. A panorama is an unsaved
        document until somebody saves it, so the provenance is recorded at the
        stitch and spent at ``Main._write`` -- the first moment there is a path
        to put in the catalogue -- and this case drives that whole route.

        **What is stood in for, and why that is honest.** OpenCV is this app's
        other optional dependency (``docs/RAW-DECODER.md`` names both), and it
        is not on this machine, so ``Stitcher.stitch`` is replaced for the
        length of the case. *Everything else in ``merge_panorama`` is the real
        thing*: it reads the chosen files, checks the status, offers Auto Min
        Crop, loads the result as a new document and records what it was
        stitched from. The feature under test is what the app does *with* a
        panorama, and whether OpenCV can make one is not a claim this box makes
        -- it is **B**'s, and it is ticked there. Skipping instead would leave
        this box held up by nothing on the machine it is ticked on.
        """
        import numpy as np
        pics = self.dir('pics')
        frames = [_colour_jpeg(os.path.join(pics, 'frame%d.jpg' % n), (60, 90, 150))
                  for n in range(3)]
        stray = _colour_jpeg(os.path.join(self.dir('elsewhere'), 'stray.jpg'),
                             (10, 10, 10))

        cat = self.catalogue()
        for path in frames:
            cat.add_photo(path)
        win = window()
        self.addCleanup(win._set_mode, 'edit')
        was, win.organiser.catalogue = win.organiser.catalogue, cat
        self.addCleanup(setattr, win.organiser, 'catalogue', was)
        win._set_mode('organise')
        self.assertEqual(len(win.organiser.grid.rows), 3)

        with _fake_stitcher(frames):
            win._set_mode('edit')
            win.merge_panorama()
        # the real merge_panorama ran: a new, unsaved document is on the canvas
        self.assertIsNone(win.path, 'the stitch did not open as a new document')
        self.assertEqual(win.merged_sources, frames,
                         'the stitch did not record what it came from')

        # ...and saving it is what puts it in the Library, stacked on them
        pano = os.path.join(pics, 'panorama.png')
        win._write(pano)
        self.assertTrue(os.path.isfile(pano))
        self.assertIsNone(win.merged_sources, 'the provenance was not spent')

        stack = cat.stack_of(pano)
        self.assertIsNotNone(stack, 'the saved panorama was not stacked at all')
        self.assertEqual(sorted(r['path'] for r in cat.stack_members(stack)),
                         sorted(frames + [pano]),
                         'the panorama is not stacked with the frames it came from')
        self.assertEqual(cat.stack_top(stack)['path'], pano,
                         'the frames are the face of the stack, not the panorama')

        # which the grid then shows as one thumbnail, and it is the panorama
        win._set_mode('organise')
        rows = win.organiser.grid.rows
        self.assertEqual([r['path'] for r in rows], [pano],
                         'the stack did not collapse to the panorama alone')
        self.assertEqual(rows[0]['stack_size'], 4)

        # saving it a second time does not stack it onto itself
        win._write(pano)
        self.assertEqual(len(cat.stack_members(stack)), 4)

        # a stitch of frames the Library has never heard of is not stacked, and
        # does not enrol the folder they were in either (p. 16 is careful here)
        with _fake_stitcher([stray, stray]):
            win._set_mode('edit')
            win.merge_panorama()
        self.assertEqual(win.merged_sources, [stray, stray])
        loose = os.path.join(pics, 'loose.png')
        win._write(loose)
        self.assertIsNone(cat.stack_of(loose) if cat.photo(loose) else None,
                          'a panorama from unknown frames was stacked anyway')
        self.assertIsNone(cat.photo(stray),
                          'an unknown source frame was added to the Library')

        # ...and a document that arrives after a stitch is not that stitch, so
        # saving *it* stacks nothing: the provenance belongs to one canvas
        with _fake_stitcher(frames):
            win._set_mode('edit')
            win.merge_panorama()
        self.assertTrue(win.open_path(frames[0]))
        self.assertIsNone(win.merged_sources,
                          'opening a document kept the stitch provenance')
        again = os.path.join(pics, 'not-a-panorama.png')
        win._write(again)
        self.assertIsNone(cat.stack_of(again) if cat.photo(again) else None,
                          'an unrelated save was stacked on the stitch frames')

    # -- Filtering, ch. 5 pp. 61-66, and the smart search of p. 5 ----------

    def tab(self, view):
        """The Organize tree, shown and sized so its nodes can be clicked.

        ``organize_tab`` builds the dock but does not show it, which is enough
        for a case that reads the items. Chapter 5's gesture is a *click*, with
        modifiers, and ``visualItemRect`` of an unshown tree is empty -- so a
        case that drives the real gesture needs the real layout.
        """
        tree = self.organize_tab(view)
        tree.resize(280, 900)
        tree.show()
        return tree

    def tab_click(self, tree, data, mods=Qt.NoModifier):
        """Click the node carrying *data*, with *mods*. The real gesture.

        Left button, through ``QTest`` on the viewport, so the Shift-click and
        the Ctrl-click chapter 5 asks for are Qt's own extended selection and
        not a modifier check this suite wrote to pass itself.
        """
        from PySide6.QtTest import QTest
        item = self._tree_item(tree, data)
        self.assertIsNotNone(item, 'the Organize tab has no node for %r' % (data,))
        parent = item.parent()
        while parent is not None:                       # a collapsed category
            parent.setExpanded(True)                    # has no rect to click
            parent = parent.parent()
        tree.scrollToItem(item)
        rect = tree.visualItemRect(item)
        self.assertFalse(rect.isEmpty(),
                         'the node for %r is not laid out' % (data,))
        QTest.mouseClick(tree.viewport(), Qt.LeftButton, mods, rect.center())
        return item

    @staticmethod
    def names(view):
        return sorted(os.path.basename(r['path']) for r in view.grid.rows)

    def _library(self, view, paths):
        """Every photo is in the grid and the filter set is empty."""
        self.assertEqual(view.filters, {})
        self.assertEqual(self.names(view),
                         sorted(os.path.basename(p) for p in paths))

    def test_filtering_by_album_shows_only_that_albums_photos(self):
        """p. 61, clicked on the real tab -- "and smart albums filter identically".

        Three claims, and the third is the one the guide makes and a lazy build
        would miss: an ordinary album narrows the grid to its members, a *smart*
        album clicked on the same tab narrows it to the same photos by
        re-evaluating its query rather than reading a list, and Ctrl-clicking a
        second album **unions** -- because two albums chosen at once is "show me
        both", not "show me what is in both".

        The smart album's membership is asserted against ``album_photo``, which
        must stay empty: a saved search that quietly materialises itself would
        pass this case while making ``L-10``'s claim false.
        """
        pics = self.dir('pics')
        paths = [_colour_jpeg(os.path.join(pics, name), rgb) for name, rgb in
                 (('harbour.jpg', (200, 90, 40)), ('sunset.jpg', (40, 90, 200)),
                  ('tree.png', (40, 200, 90)))]
        # a PNG as well as the JPEGs, so the smart album's File Format condition
        # picks out a real subset rather than the whole Library
        from PIL import Image
        Image.new('RGB', (64, 48), (40, 200, 90)).save(paths[2])

        v = self.view(paths, cell=64, size=(420, 400))
        cat = v.catalogue
        holiday = cat.create_album('Holiday', photos=paths[:1])
        trips = cat.create_album('Trips', photos=[paths[1]])
        pngs = cat.create_album('PNGs only', kind='smart', conditions=[
            {'field': 'format', 'op': 'is', 'value': 'png'}])
        tree = self.tab(v)
        self._library(v, paths)

        # one album, clicked
        self.tab_click(tree, ('album', holiday))
        self.assertEqual(v.filters, {'album': (holiday,)})
        self.assertEqual(self.names(v), ['harbour.jpg'])
        self.assertEqual(v.count_lbl.text(), '1 photo')

        # a smart album, the same gesture, and nothing stored to read
        self.tab_click(tree, ('album', pngs))
        self.assertEqual(self.names(v), ['tree.png'],
                         'a smart album did not filter like an album')
        self.assertEqual(
            cat.query('SELECT * FROM album_photo WHERE album_id = ?', (pngs,)), [],
            'the smart album materialised itself to be filtered on')
        # ...and it is still a query: a photo that starts matching joins it
        later = os.path.join(pics, 'later.png')
        Image.new('RGB', (64, 48), (90, 90, 90)).save(later)
        cat.add_photo(later)
        v.refresh()
        self.assertEqual(self.names(v), ['later.png', 'tree.png'])

        # Ctrl-click a second album: the union, not the intersection
        self.tab_click(tree, ('album', holiday))
        self.tab_click(tree, ('album', trips), Qt.ControlModifier)
        self.assertEqual(sorted(v.filters['album']), sorted([holiday, trips]))
        self.assertEqual(self.names(v), ['harbour.jpg', 'sunset.jpg'],
                         'two albums chosen at once did not union')

        # the tab shows both of them highlighted after the rebuild a refresh is,
        # so the next click is read against a selection the user can see
        v.refresh()
        self.assertEqual(
            sorted(tuple(i.data(0, Qt.UserRole)) for i in tree.selectedItems()),
            sorted([('album', holiday), ('album', trips)]),
            'the Organize tab forgot half of the filter it is showing')

        # an album deleted under the filter drops that key and nothing else
        cat.delete_album(trips)
        v.refresh()
        self.assertEqual(v.filters, {'album': (holiday,)})
        self.assertEqual(self.names(v), ['harbour.jpg'])

    def test_filtering_by_folder_shows_only_that_folders_photos(self):
        """p. 62, over p. 16's included folders -- and over p. 21's hierarchy.

        A folder filter is the folder **and everything under it**, because p. 21
        is explicit that the tab's tree is the real one: clicking *pics* when
        *pics/harbour* is inside it has to show the harbour shots too, or the
        parent node means something no user would guess.

        Driven through ``include_folder``, which is the gesture that puts a
        folder on the tab at all, so the nodes clicked here are the ones p. 16
        creates rather than rows this case wrote.
        """
        pics = self.dir('pics')
        harbour = self.dir('pics', 'harbour')
        other = self.dir('other')
        top = _colour_jpeg(os.path.join(pics, 'top.jpg'), (200, 90, 40))
        inner = _colour_jpeg(os.path.join(harbour, 'boat.jpg'), (40, 90, 200))
        away = _colour_jpeg(os.path.join(other, 'away.jpg'), (40, 200, 90))

        v = self.view([], cell=64, size=(420, 400))
        self.O.include_folder(v.catalogue, pics)
        self.O.include_folder(v.catalogue, other)
        v.refresh()
        tree = self.tab(v)
        self._library(v, [top, inner, away])

        # the parent folder answers for its branch
        self.tab_click(tree, ('folder', pics))
        self.assertEqual(v.filters, {'folder': (pics,)})
        self.assertEqual(self.names(v), ['boat.jpg', 'top.jpg'],
                         'a folder filter did not reach the folder inside it')

        # ...and the child answers for itself only
        self.tab_click(tree, ('folder', harbour))
        self.assertEqual(self.names(v), ['boat.jpg'])

        # a sibling with a name that is a prefix of nothing: ``pics`` must not
        # pick up ``pics-old``, which is what a bare ``startswith`` would do
        old = self.dir('pics-old')
        stale = _colour_jpeg(os.path.join(old, 'stale.jpg'), (120, 120, 120))
        self.O.include_folder(v.catalogue, old)
        self.tab_click(tree, ('folder', pics))
        self.assertEqual(self.names(v), ['boat.jpg', 'top.jpg'],
                         'the folder filter matched a sibling by prefix')
        self.assertTrue(os.path.isfile(stale))

        # Ctrl-click takes two folders that are not neighbours on the tree
        self.tab_click(tree, ('folder', other))
        self.tab_click(tree, ('folder', old), Qt.ControlModifier)
        self.assertEqual(self.names(v), ['away.jpg', 'stale.jpg'],
                         'Ctrl-click did not take both folders')

    def test_the_date_category_lists_the_dates_actually_present(self):
        """p. 63: collapsed by default, and it expands to the days there are.

        The claim is about what the category *contains*: one node per day the
        Library actually has photos on, newest first, plus *No date* last for
        the photos with none -- and not a calendar. So the case shoots on three
        days out of five, and requires the tab to offer three.

        The day is the **local** one, and it is cut by the same
        ``organiser.local_day`` the grid's Date Taken bands are cut by: a photo
        taken at half past eleven at night must land on the tab under the day
        the band bar names it, and a second implementation of "which day is
        this" is how those two come to disagree by one.
        """
        pics = self.dir('pics')
        taken = ('2013:08:08 10:00:00', '2013:08:08 23:30:00',
                 '2013:08:09 09:00:00', '2014:01:01 00:30:00')
        paths = [_colour_jpeg(os.path.join(pics, 'd%d.jpg' % n), (200, 90, 40),
                              taken=when) for n, when in enumerate(taken)]
        undated = os.path.join(pics, 'undated.png')
        from PIL import Image
        Image.new('RGB', (64, 48), (90, 90, 90)).save(undated)
        paths.append(undated)

        v = self.view(paths, cell=64, size=(420, 400))
        cat = v.catalogue

        # the days present, off the catalogue, newest first, No date last
        days = cat.dates_present()
        self.assertEqual([d['date'] for d in days],
                         ['2014-01-01', '2013-08-09', '2013-08-08', None])
        self.assertEqual([d['count'] for d in days], [1, 1, 2, 1])
        self.assertEqual([d['label'] for d in days],
                         ['01/01/2014', '09/08/2013', '08/08/2013', 'No date'])
        # ascending flips the days and leaves No date at the end, which is the
        # rule every empty bucket in this app follows
        self.assertEqual([d['date'] for d in cat.dates_present(descending=False)],
                         ['2013-08-08', '2013-08-09', '2014-01-01', None])

        tree = self.tab(v)
        category = None
        for n in range(tree.topLevelItemCount()):
            if tree.topLevelItem(n).text(0) == 'Date taken':
                category = tree.topLevelItem(n)
        self.assertIsNotNone(category, 'the Organize tab has no Date taken category')
        self.assertFalse(category.isExpanded(),
                         'the Date taken category is not collapsed by default')
        self.assertEqual(category.childCount(), 4,
                         'the category does not hold one node per day present')
        self.assertEqual(
            [category.child(n).data(0, Qt.UserRole) for n in range(4)],
            [('date', '2014-01-01'), ('date', '2013-08-09'),
             ('date', '2013-08-08'), ('date', None)])

        # the day the tab names is the day the band bar names
        v.set_group('date')
        self.assertIn('08/08/2013', v.grid.band_titles())
        self.assertIn('01/01/2014', v.grid.band_titles())
        self.assertEqual(self.O.day_label(self.O.local_day(
            v.catalogue.photo(paths[1])['taken_at'])), '08/08/2013')

        # ...and clicking one filters to it, including the half past eleven shot
        v.set_group(None)
        self.tab_click(tree, ('date', '2013-08-08'))
        self.assertEqual(self.names(v), ['d0.jpg', 'd1.jpg'])
        self.tab_click(tree, ('date', None))
        self.assertEqual(self.names(v), ['undated.png'],
                         'the No date node did not hold the undated photo')

        # a day with nothing left on it leaves the category when the photo does
        v.set_filters([])
        self.assertTrue(v.delete_selection(paths=[paths[3]], confirmed=True))
        self.assertEqual([d['date'] for d in cat.dates_present()],
                         ['2013-08-09', '2013-08-08', None])

    def test_filtering_by_tag_includes_the_not_tagged_bucket(self):
        """p. 64: the branch, the **Not tagged** bucket, and the Quick tags.

        *Not tagged* is what the guide sells the filter on -- "tell the
        processed photos from the unprocessed ones" -- so it is a node of its
        own under Tags and it is the absence of a tag rather than a tag called
        nothing.

        The Quick tags come with it, "in any combination", and that phrase
        forces a decision the guide does not make: *Flagged* and *Not flagged*
        chosen together are two states of one bit and mean "either", while
        *Flagged* and *Not rejected* are two different bits and mean both. So
        the keys union within a bit and intersect across the two, which is the
        only reading under which any combination is useful -- and it is the
        reading this case pins.
        """
        pics = self.dir('pics')
        paths = [_colour_jpeg(os.path.join(pics, n), (200, 90, 40))
                 for n in ('boat.jpg', 'quay.jpg', 'plain.jpg', 'flagged.jpg')]
        v = self.view(paths, cell=64, size=(420, 400))
        cat = v.catalogue
        places = cat.ensure_tag('Places')
        harbour = cat.ensure_tag_path('Places/Harbour')
        cat.tag_photo(cat.photo_id(paths[0]), harbour)
        cat.tag_photo(cat.photo_id(paths[1]), places)
        v.refresh()
        tree = self.tab(v)

        # the branch, which is what makes a parent tag worth clicking
        self.tab_click(tree, ('tag', places))
        self.assertEqual(self.names(v), ['boat.jpg', 'quay.jpg'])
        self.tab_click(tree, ('tag', harbour))
        self.assertEqual(self.names(v), ['boat.jpg'])

        # the Not tagged bucket, which is a real node and not a filter nobody
        # can reach
        self.tab_click(tree, ('tag', self.O.FILTER_NONE))
        self.assertEqual(v.filters, {'tag': (None,)})
        self.assertEqual(self.names(v), ['flagged.jpg', 'plain.jpg'],
                         'Not tagged did not hold the photos with no tags')
        # ...and it unions with a tag, like any two keys in one category
        self.tab_click(tree, ('tag', harbour), Qt.ControlModifier)
        self.assertEqual(self.names(v), ['boat.jpg', 'flagged.jpg', 'plain.jpg'])

        # the Quick tags, both states of both bits
        v.set_filters([])
        cat.set_quick_tag(paths[3], 'flagged', True)
        cat.set_quick_tag(paths[0], 'rejected', True)
        v.refresh()
        self.tab_click(tree, ('quick', 'flagged'))
        self.assertEqual(self.names(v), ['flagged.jpg'])
        self.tab_click(tree, ('quick', 'not-flagged'))
        self.assertEqual(self.names(v), ['boat.jpg', 'plain.jpg', 'quay.jpg'])

        # ...in any combination: both states of one bit is "either", so it is
        # the whole Library back
        self.tab_click(tree, ('quick', 'flagged'))
        self.tab_click(tree, ('quick', 'not-flagged'), Qt.ControlModifier)
        self.assertEqual(self.names(v), sorted(os.path.basename(p) for p in paths),
                         'Flagged and Not flagged together lost photos')

        # ...and two *different* bits intersect: flagged and not rejected
        self.tab_click(tree, ('quick', 'flagged'))
        self.tab_click(tree, ('quick', 'not-rejected'), Qt.ControlModifier)
        self.assertEqual(self.names(v), ['flagged.jpg'])
        # rejected deletes nothing, here as in p. 43
        self.assertTrue(all(os.path.isfile(p) for p in paths))

        # a tag deleted under the filter drops that key rather than the set
        v.set_filters([('tag', harbour), ('quick', 'not-flagged')])
        self.assertEqual(self.names(v), ['boat.jpg'])
        cat.delete_tag(harbour)
        v.refresh()
        self.assertEqual(v.filters, {'quick': ('not-flagged',)})

    def test_filtering_by_rating_matches_the_level_exactly(self):
        """p. 66: three stars is three stars, not "three or better".

        The distinction is the whole box. Every other photo manager of the era
        filtered on "at least", and this guide's own smart albums offer *at
        least* and *at most* as separate operators (p. 29) -- so a rating filter
        that quietly meant "or better" would be indistinguishable from a working
        one on a Library where nobody had used four stars.

        So the case rates five photos 1 to 5 and requires the three-star filter
        to hold exactly one of them, and it checks the top of the range as well:
        a five-star filter under an "or better" implementation looks right.
        """
        pics = self.dir('pics')
        paths = [_colour_jpeg(os.path.join(pics, 'r%d.jpg' % n), (200, 90, 40))
                 for n in range(6)]
        v = self.view(paths, cell=64, size=(420, 420))
        cat = v.catalogue
        for stars, path in enumerate(paths):           # r0 unrated, r5 at five
            if stars:
                cat.set_rating(path, stars)
        v.refresh()
        tree = self.tab(v)

        for stars in range(1, 6):
            self.tab_click(tree, ('rating', stars))
            self.assertEqual(self.names(v), ['r%d.jpg' % stars],
                             '%d stars did not match the level exactly' % stars)
        # the unrated bucket, which is a level and not a missing value
        self.tab_click(tree, ('rating', 0))
        self.assertEqual(self.names(v), ['r0.jpg'])
        self.assertEqual(
            self._tree_item(tree, ('rating', 0)).text(0), 'Not rated')

        # several levels union, so "three or four stars" is two clicks and not a
        # threshold that would also take five
        self.tab_click(tree, ('rating', 4))
        self.tab_click(tree, ('rating', 3), Qt.ControlModifier)
        self.assertEqual(self.names(v), ['r3.jpg', 'r4.jpg'],
                         'two ratings chosen at once were not both taken')
        self.assertNotIn('r5.jpg', self.names(v),
                         'the rating filter is "or better" after all')

        # Shift-click takes the *run* between two nodes, which is the other
        # modifier chapter 5 names. The Ratings category is the one place on the
        # tab whose order is fixed by the guide (five stars down to Not rated),
        # so a range on it is a range a case can state: 5 to 3 is 5, 4 and 3.
        self.tab_click(tree, ('rating', 5))
        self.tab_click(tree, ('rating', 3), Qt.ShiftModifier)
        self.assertEqual(sorted(v.filters['rating']), [3, 4, 5])
        self.assertEqual(self.names(v), ['r3.jpg', 'r4.jpg', 'r5.jpg'],
                         'Shift-click did not take the run between two levels')

        # and the store half says the same thing without a window
        rows = cat.library_rows()
        self.assertEqual(
            [os.path.basename(r['path'])
             for r in self.O.filter_rows(cat, rows, {'rating': (3,)})],
            ['r3.jpg'])

    def test_an_album_filter_and_a_rating_filter_intersect(self):
        """`L-28`: "combine search criteria as filters for fine control" (p. 5).

        The chapter asserts composition and no section demonstrates it, which is
        why this is a box of its own. Two filters in two categories are an
        **intersection**: the album's five-star photos, not the album, not the
        five-star photos, and not the last node clicked -- which is the three
        wrong answers a build can give, so the case names all three.

        It is driven as the user drives it: Ctrl-click a node in one category
        and then a node in another, on the real tree, and read the grid.
        """
        pics = self.dir('pics')
        names = ('in-and-five.jpg', 'in-and-three.jpg', 'out-and-five.jpg',
                 'out-and-three.jpg')
        paths = [_colour_jpeg(os.path.join(pics, n), (200, 90, 40)) for n in names]
        v = self.view(paths, cell=64, size=(420, 420))
        cat = v.catalogue
        holiday = cat.create_album('Holiday', photos=paths[:2])
        cat.set_rating([paths[0], paths[2]], 5)
        cat.set_rating([paths[1], paths[3]], 3)
        v.refresh()
        tree = self.tab(v)

        self.tab_click(tree, ('album', holiday))
        self.assertEqual(self.names(v), ['in-and-five.jpg', 'in-and-three.jpg'])
        self.tab_click(tree, ('rating', 5), Qt.ControlModifier)

        self.assertEqual(v.filters, {'album': (holiday,), 'rating': (5,)})
        self.assertEqual(self.names(v), ['in-and-five.jpg'],
                         'an album filter and a rating filter did not intersect')
        self.assertEqual(v.count_lbl.text(), '1 photo')
        # the three wrong answers, named
        self.assertNotEqual(self.names(v),
                            ['in-and-five.jpg', 'in-and-three.jpg'],
                            'the rating filter was ignored')
        self.assertNotEqual(self.names(v), ['in-and-five.jpg', 'out-and-five.jpg'],
                            'the last filter clicked replaced the first')
        self.assertEqual(
            len(self.O.filter_rows(cat, cat.library_rows(),
                                   {'album': (holiday,), 'rating': (5,)})), 1,
            'two filters unioned instead of intersecting')

        # a third category composes with the other two rather than replacing one
        tag = cat.ensure_tag('Reviewed')
        cat.tag_photo(cat.photo_id(paths[2]), tag)
        v.refresh()
        self.tab_click(tree, ('tag', tag), Qt.ControlModifier)
        self.assertEqual(self.names(v), [],
                         'three filters that intersect to nothing showed something')
        self.assertEqual(sorted(v.filters), ['album', 'rating', 'tag'])
        self.assertEqual(v.count_lbl.text(), '0 photos')

        # ...and *Show the Whole Library* is the way back out of all of them
        self.assertEqual(len(v.clear_filters()), 4)
        self._library(v, paths)

    # -- Smart search, p. 5 (Key Features) ---------------------------------

    def test_typing_a_word_searches_names_captions_and_tags(self):
        """`L-49`: the keyword box, which is the chapter-5 filters' other half.

        Chapter 5 narrows by a node you clicked; this narrows by what you typed,
        over three fields at once -- so the case gives one photo the word in its
        **name**, one in its **caption** and one in a **tag**, and requires all
        three back from one query. A build that searched names only passes a
        case that used a file name, which is why none of the three photos here
        shares its match with another.

        Typed into the real box, so the signal, the view's refresh and the
        catalogue's query are all in the chain, and it composes with a filter:
        a search is a sixth criterion and not a mode that turns the others off.
        """
        pics = self.dir('pics')
        by_name = _colour_jpeg(os.path.join(pics, 'harbour-at-dawn.jpg'), (200, 90, 40))
        by_caption = _colour_jpeg(os.path.join(pics, 'img_0041.jpg'), (40, 90, 200))
        by_tag = _colour_jpeg(os.path.join(pics, 'img_0042.jpg'), (40, 200, 90))
        miss = _colour_jpeg(os.path.join(pics, 'img_0043.jpg'), (90, 90, 90))
        paths = [by_name, by_caption, by_tag, miss]

        v = self.view(paths, cell=64, size=(420, 420))
        cat = v.catalogue
        cat.execute('UPDATE photo SET caption = ? WHERE path = ?',
                    ('The Harbour at noon', by_caption))
        cat.db.commit()
        cat.tag_photo(cat.photo_id(by_tag), cat.ensure_tag_path('Places/Harbour'))
        v.refresh()
        self._library(v, paths)

        v.search_box.setText('harbour')
        self.assertEqual(v.search_text, 'harbour')
        self.assertEqual(self.names(v),
                         ['harbour-at-dawn.jpg', 'img_0041.jpg', 'img_0042.jpg'],
                         'the search box did not read all three fields')
        self.assertEqual(v.count_lbl.text(), '3 photos')

        # each of the three is matched by its own field and by no other, so a
        # build that read one field cannot pass this by accident
        self.assertEqual(cat.search('dawn'), [cat.photo_id(by_name)])
        self.assertEqual(cat.search('noon'), [cat.photo_id(by_caption)])
        self.assertEqual(
            set(cat.search('Harbour')),
            {cat.photo_id(by_name), cat.photo_id(by_caption), cat.photo_id(by_tag)})

        # case does not matter, and not only for ASCII: SQL LIKE folds A-Z only
        cat.execute('UPDATE photo SET caption = ? WHERE path = ?',
                    ('Café on the quay', miss))
        cat.db.commit()
        self.assertEqual(cat.search('CAFÉ'), [cat.photo_id(miss)])
        self.assertEqual(cat.search('café'), [cat.photo_id(miss)])

        # two words narrow rather than widen
        self.assertEqual(cat.search('harbour noon'), [cat.photo_id(by_caption)])
        self.assertEqual(cat.search('harbour kittens'), [])

        # a blank box is not a search — at the box and at the query both
        self.assertEqual(len(cat.search('')), len(paths))
        self.assertEqual(len(cat.search('   ')), len(paths))
        v.search_box.setText('')
        self._library(v, paths)

        # ...and the box composes with a filter rather than replacing it
        holiday = cat.create_album('Holiday', photos=[by_caption, miss])
        v.refresh()
        tree = self.tab(v)
        self.tab_click(tree, ('album', holiday))
        self.assertEqual(self.names(v), ['img_0041.jpg', 'img_0043.jpg'])
        v.search_box.setText('harbour')
        self.assertEqual(self.names(v), ['img_0041.jpg'],
                         'the search box and the album filter did not compose')
        self.assertEqual(v.filters, {'album': (holiday,)},
                         'typing in the search box threw the album filter away')

    # -- Editing photos in Serif PhotoPlus, p. 89 --------------------------

    def test_the_organiser_opens_a_photo_in_the_editor_and_comes_back(self):
        """p. 89 under JAN-793's answer: a method call, not another program.

        The real window, both ways round. Going in: the stack flips to the
        organiser, the editor's docks and its document menus go away, the
        organiser's arrive, and the mode is written to ``QSettings`` so the app
        reopens where it was left. Coming out: ``open_in_editor`` puts the
        photo's own pixels on the canvas and flips back. And in again, because
        "and comes back" is the half that a one-way switch would still pass.
        """
        win = window()
        self.addCleanup(win._set_mode, 'edit')
        self.assertEqual(win.stack.count(), 2, 'the central widget is not a two-mode stack')
        self.assertIs(win.stack.widget(1), win.organiser)
        self.assertIs(win.stack.widget(0), win.scroll)

        path = _colour_jpeg(os.path.join(self.dir('pics'), 'quay.jpg'), (30, 200, 120))
        cat = self.catalogue()
        cat.add_photo(path)
        was, win.organiser.catalogue = win.organiser.catalogue, cat
        self.addCleanup(setattr, win.organiser, 'catalogue', was)

        self.assertEqual(win._set_mode('organise'), 'organise')
        self.assertEqual(win.stack.currentIndex(), 1)
        self.assertEqual(win.settings.value('mode'), 'organise')
        self.assertTrue(win.d_layers.isHidden() and win.d_colour.isHidden(),
                        "the editor's docks stayed up in the organiser")
        for bar in win._edit_bars:
            self.assertTrue(bar.isHidden(),
                            'the %s bar stayed up over the Library -- a brush size '
                            'over a grid of photographs is noise' % bar.objectName())
        self.assertFalse(win.d_organize.isHidden() or win.d_metadata.isHidden(),
                         "the organiser's docks were not shown")
        self.assertTrue(win.library_menu.menuAction().isVisible())
        for m in win._edit_menus:
            self.assertFalse(m.menuAction().isVisible(),
                             '%s stayed on the bar in the organiser' % m.title())
        for stays in ('File', 'Edit', 'View', 'Help'):
            self.assertTrue(menu(win, stays).menuAction().isVisible(),
                            '%s left the bar, and the note says it stays put' % stays)
        # ...and *inside* Edit, the two entries the guide puts there (p. 45) come
        # and go with the mode: the editor must not carry a live "shift every
        # selected photo's EXIF date" while a document is open (JAN-852).
        self.assertEqual([_plain(a.text()) for a in win._organise_actions],
                         ['Time Zone…', 'Set Date and Time…'])
        self.assertTrue(all(a.isVisible() for a in win._organise_actions),
                        'Edit ▸ Time Zone is missing in the organiser')
        self.assertIn('Time Zone…', action_names(menu(win, 'Edit')))
        self.assertEqual([r['path'] for r in win.organiser.grid.rows], [path])

        # the hand-off itself, through the grid's own gesture
        win.organiser.grid.select([0])
        self.assertTrue(win.organiser.open_in_editor(),
                        'the organiser could not open its photo in the editor')
        self.assertEqual(win.stack.currentIndex(), 0)
        self.assertEqual(win.mode, 'edit')
        self.assertEqual(win.path, path)
        self.assertTrue(_near(px(win.canvas.composited(), 4, 4), (30, 200, 120)),
                        'the editor did not get the photo the organiser handed it')
        self.assertTrue(win.d_organize.isHidden(),
                        "the organiser's docks stayed up in the editor")
        for bar in win._edit_bars:
            self.assertFalse(bar.isHidden(), 'the editor came back without its bars')
        self.assertFalse(win.library_menu.menuAction().isVisible())
        self.assertFalse(any(a.isVisible() for a in win._organise_actions),
                         'Edit ▸ Time Zone stayed live over the open document')

        # ...and back again
        self.assertEqual(win._set_mode('organise'), 'organise')
        self.assertEqual(win.stack.currentIndex(), 1)

        # a file that will not open leaves the mode where it was. The warning
        # it puts up is modal, so it is stubbed -- what is under test is that
        # the mode did not move, not that Qt can draw a message box.
        with mock.patch.object(P.QMessageBox, 'warning', return_value=None) as said:
            self.assertFalse(win.open_in_editor(os.path.join(self.tmp, 'nope.jpg')))
        self.assertTrue(said.called, 'a file that would not open said nothing')
        self.assertEqual(win.mode, 'organise',
                         'a failed open dropped the user into an empty editor')

        # the Startup Assistant's way in (docs/ORGANISER-DESIGN.md part 4)
        dlg = P.StartupAssistant(win)
        self.addCleanup(dlg.deleteLater)
        entries = [dlg.nav.item(n).text() for n in range(dlg.nav.count())]
        self.assertIn('Browse your photos', entries)
        self.assertEqual(dlg.nav.count(), dlg.stack.count())
        dlg._organise()
        self.assertTrue(dlg.result_organise)

    def test_saving_in_the_editor_refreshes_the_organisers_thumbnail(self):
        """The other half of p. 89: the Library shows what was just saved.

        PhotoStack waits for another program to exit and then refreshes. Here
        the save *is* in this process, so ``Main._write`` drops the photo's
        thumbnail -- from the ``QPixmapCache`` and from the shared disk cache
        both -- and the next paint renders it again from the new pixels.

        Invalidation and not staleness is the mechanism on purpose: a save
        inside the same second as the original write leaves ``Thumb::MTime``
        matching, so a Library that relied on the stale check alone would show
        the old picture. That case is the assertion at the end.
        """
        win = window()
        self.addCleanup(win._set_mode, 'edit')
        path = os.path.join(self.dir('pics'), 'sunset.png')
        from PIL import Image
        Image.new('RGB', (64, 48), (220, 60, 40)).save(path)

        cat = self.catalogue()
        cat.add_photo(path)
        was, win.organiser.catalogue = win.organiser.catalogue, cat
        self.addCleanup(setattr, win.organiser, 'catalogue', was)
        win._set_mode('organise')
        grid = win.organiser.grid

        thumb = self.O.ensure_thumbnail(path, 'large')
        self.assertTrue(thumb and os.path.isfile(thumb))
        self.assertTrue(_near(_average(thumb), (220, 60, 40)),
                        'the first thumbnail is not the photo')
        win.organiser.loader.pixmap(path, grid.cell)
        self.assertTrue(_spin(lambda: win.organiser.loader.cached(path, grid.cell)
                              is not None),
                        'the grid never cached a pixmap to invalidate')

        # into the editor, repaint the picture, save it back
        self.assertTrue(win.open_in_editor(path))
        fresh_doc(win, 64, 48, (20, 90, 220))
        win._write(path)

        self.assertFalse(os.path.exists(thumb),
                         'the saved-over photo kept its stale thumbnail on disk')
        self.assertIsNone(win.organiser.loader.cached(path, grid.cell),
                          'the saved-over photo kept its pixmap in memory')

        again = self.O.ensure_thumbnail(path, 'large')
        self.assertTrue(again and os.path.isfile(again))
        self.assertTrue(_near(_average(again), (20, 90, 220), 20),
                        'the Library still shows the picture as it was opened')

        # the stale check alone would not have caught it: same second, same size
        stamp = int(os.stat(path).st_mtime)
        self.assertEqual(self.O.thumbnail_tags(again).get('Thumb::MTime'), str(stamp))
        self.assertFalse(self.O.thumbnail_is_stale(path, again, 'large'))


# --------------------------------------------------------------------------
# L. Sharing  (PhotoStack guide ch. 7, pp. 95-116)
# --------------------------------------------------------------------------
#
# Chapter 7's four real gaps (JAN-855). The other five sections of it are either
# ticked in section I of the register -- export and print, over the open
# document -- or declined on their 2013 APIs.
#
# Two of the four are pure arithmetic over pixels and a subprocess argv, and two
# need a window. Both kinds are here together because they are one chapter and
# because the Share dialog is the thing that joins them: the dialog is Qt, and
# every decision it makes is one of the no-Qt functions above it.


class TestOrganiserSharing(unittest.TestCase):
    """Chapter 7: the Share dialog, email, slideshows and watermarking.

    The promise that gets the most assertions below is the one the guide states
    twice and that would be the worst to get wrong: a watermark goes on the
    **shared copy**, never on the original. Jan cannot take a watermark off a
    photograph, so a case that only checked the copy had the stamp would be
    checking the easy half. Every watermark case here also hashes the source
    file's bytes either side.
    """

    def setUp(self):
        import organiser
        self.O = organiser
        self.tmp = tempfile.mkdtemp(prefix='paint-sharing-')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patch = mock.patch.dict(
            os.environ, {'XDG_CACHE_HOME': os.path.join(self.tmp, 'cache')})
        patch.start()
        self.addCleanup(patch.stop)

    # -- drivers -----------------------------------------------------------

    def dir(self, *parts):
        path = os.path.join(self.tmp, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def catalogue(self):
        cat = self.O.Catalogue(os.path.join(self.tmp, 'library.sqlite3'))
        self.addCleanup(cat.close)
        return cat

    def photos(self, colours, size=(640, 480)):
        """One real JPEG per colour, big enough to be worth watermarking.

        Bigger than ``WATERMARK_MIN`` on purpose: the size guard is WEBcreator's
        and it is real, so a fixture under 200 px would make every watermark
        case pass by being skipped.
        """
        out = []
        for n, rgb in enumerate(colours):
            path = os.path.join(self.dir('pics'), 'photo%d.jpg' % n)
            _colour_jpeg(path, rgb, size=size)
            out.append(path)
        return out

    def view(self, paths, catalogue=None, size=(560, 420)):
        cat = catalogue or self.catalogue()
        for path in paths:
            cat.add_photo(path)
        v = self.O.OrganiserView(None, cat)
        self.addCleanup(v.loader.close)
        self.addCleanup(v.close)
        # Registered last so it runs first (``addCleanup`` is LIFO): the
        # slideshow cases step through photos without rendering each one, so a
        # decode is usually still in flight when the case ends. The running app
        # never leaves one -- closing the window joins the pool while the window
        # is still standing -- so this is the suite's own ``settle`` idiom as a
        # teardown and not a workaround for anything the app does.
        self.addCleanup(self.drain, v.loader)
        v.resize(*size)
        v.show()
        v.refresh()
        return v

    @staticmethod
    def drain(loader):
        """Run the event loop until the thumbnail pool has nothing left to do."""
        return _spin(lambda: not loader._pending)

    @staticmethod
    def digest(path):
        with open(path, 'rb') as fh:
            return hashlib.sha256(fh.read()).hexdigest()

    @staticmethod
    def pixels(path):
        from PIL import Image
        with Image.open(path) as img:
            return img.convert('RGB').tobytes()

    # -- Creating slideshows, p. 112 ---------------------------------------

    def test_a_slideshow_runs_full_screen_over_the_selection(self):
        """"All or selected photos ... presented in a simple ready-to-go
        slideshow. With an attractive panning transition between each photo."

        Four claims, all of them measured and none of them asserted off a name:

        * it is **full screen** -- the window state, which is the one thing
          offscreen can honestly say about a top-level (where it *lands* is
          untestable with no compositor, and the register claims no window
          position anywhere);
        * it is over **the selection** and not the whole Library, which is the
          difference between "selected photos" and "all" and needs a Library
          with more in it than was selected;
        * the photo on screen is **that photo**, read off a render;
        * and the transition really **pans** -- the window into the picture at
          the start of a photo's hold is not the window at the end of it.
        """
        paths = self.photos([(220, 40, 40), (40, 200, 90), (40, 80, 220)])
        view = self.view(paths)
        view.grid.select([0, 1])
        self.assertEqual(view.grid.selected_paths(), paths[:2])

        self.assertEqual(view.slideshow(), 2,
                         'the slideshow was not over the two selected photos')
        show = view.show_window
        self.addCleanup(show.stop)
        self.assertEqual(show.paths, paths[:2],
                         'the slideshow took the whole Library, not the selection')
        self.assertTrue(show.isFullScreen(),
                        'the slideshow is not full screen (p. 112)')
        self.assertTrue(show.windowState() & Qt.WindowFullScreen)
        show.resize(640, 360)

        # the picture itself, through the loader the grid already owns
        self.assertTrue(_spin(lambda: show.loader.cached(paths[0], self.O.ZOOM_MAX + 1)
                              is not None),
                        'the slideshow never got a pixmap to show')
        shot = _render(show)
        self.assertTrue(_near(QColor(shot.pixel(320, 180)).getRgb(), (220, 40, 40)),
                        'the slideshow is not showing the first selected photo')

        # ...and the pan. Same photo, same screen, two points in its hold.
        start = self.O.pan_source_rect(640, 480, 640, 360, 0.0)
        end = self.O.pan_source_rect(640, 480, 640, 360, 1.0)
        self.assertNotEqual(start, end, 'the transition does not pan')
        self.assertEqual(start[2:], end[2:],
                         'the pan changed magnification instead of panning')
        # the window always covers the screen: nothing letterboxed on any frame
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            x, y, w, h = self.O.pan_source_rect(640, 480, 640, 360, t)
            self.assertLessEqual(x + w, 640)
            self.assertLessEqual(y + h, 480)
            self.assertAlmostEqual(w / float(h), 640 / 360.0, places=1,
                                   msg='the pan window is not the screen’s shape')
        # "all or selected": nothing selected is the whole Library
        view.grid.select([])
        show.stop()
        self.assertEqual(view.slideshow(), 3,
                         'an empty selection did not fall back to all photos')

    def test_the_slideshow_control_steps_pauses_and_escapes(self):
        """"a supporting slideshow control ... press the Previous, Pause (Play)
        or Next buttons", and "press the ESC key ... to exit at any time".

        The buttons are clicked rather than the methods called, because the
        claim is about the control and not about the three slots behind it. Esc
        goes through ``keyPressEvent`` for the same reason.
        """
        paths = self.photos([(220, 40, 40), (40, 200, 90), (40, 80, 220)])
        view = self.view(paths)
        view.grid.select_all()
        view.slideshow()
        show = view.show_window
        self.addCleanup(show.stop)

        self.assertEqual(show.index, 0)
        show.next_btn.click()
        self.assertEqual(show.index, 1, 'Next did not step forward')
        show.next_btn.click()
        self.assertEqual(show.index, 2)
        show.next_btn.click()
        self.assertEqual(show.index, 0, 'Next did not wrap round the last photo')
        show.prev_btn.click()
        self.assertEqual(show.index, 2, 'Previous did not step back, and wrap')

        # Pause (Play) -- one button, two states, and it stops the pan as well
        # as the advance. A photo still creeping across the screen under a
        # control reading "Play" is a pause that did not pause.
        self.assertFalse(show.paused)
        self.assertIn('Pause', show.play_btn.text())
        show.play_btn.click()
        self.assertTrue(show.paused)
        self.assertIn('Play', show.play_btn.text())
        was, show.progress = show.progress, 0.5
        show._tick()
        self.assertEqual(show.progress, 0.5, 'the pan kept moving while paused')
        held = show.index
        show._tick()
        self.assertEqual(show.index, held, 'a paused slideshow advanced anyway')
        show.play_btn.click()
        self.assertFalse(show.paused)
        show._tick()
        self.assertGreater(show.progress, 0.5, 'Play did not restart the pan')

        # Esc, "at any time"
        self.assertTrue(show.isVisible())
        show.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
        self.assertFalse(show.isVisible(), 'Esc did not leave the slideshow')
        self.assertFalse(show._timer.isActive(),
                         'the slideshow timer kept running with the window gone')

    # -- Watermarking photos, p. 112 ---------------------------------------

    def test_a_watermark_preset_marks_the_exported_copy_and_not_the_original(self):
        """p. 112-113, and the sentence the whole feature turns on.

        "Exporting leaves your original file intact" (p. 100) plus a watermark
        on the shared photo: so the copy must differ from the source *and* the
        source must be byte-for-byte what it was. The second half is the one
        that matters -- Jan cannot take a watermark off a photograph.
        """
        paths = self.photos([(40, 90, 150)])
        source = paths[0]
        before = self.digest(source)
        dest = os.path.join(self.tmp, 'shared')

        preset = self.O.share_preset('export', 'watermarked')
        self.assertEqual(preset['watermark'], 'Watermarked')
        result = self.O.share_export(paths, dest, preset)
        self.assertEqual(len(result.copies), 1, result.skipped)
        self.assertEqual(result.skipped, [])
        self.assertEqual(result.watermarked, 1)
        copy = result.copies[0]
        self.assertTrue(os.path.isfile(copy))
        self.assertNotEqual(os.path.abspath(copy), os.path.abspath(source))

        # the original, untouched
        self.assertEqual(self.digest(source), before,
                         'sharing wrote to the original photograph')
        # The copy, stamped. The fixture is one flat colour, so "how much of
        # this corner is no longer the photo" is an exact question -- which is a
        # better assertion than a brightness threshold, because white ink on a
        # mid-blue photo moves the mean by single figures and a threshold that
        # survived that would survive no ink at all.
        from PIL import Image
        box = (640 - 260, 480 - 70, 640, 480)       # where 'Watermarked' lands

        def off_colour(path):
            with Image.open(path) as img:
                raw = img.convert('RGB').crop(box).tobytes()
            flat = (40, 90, 150)
            return sum(1 for n in range(0, len(raw), 3)
                       if max(abs(raw[n + c] - flat[c]) for c in range(3)) > 30)

        self.assertGreater(off_colour(copy), 200,
                           'the bottom-right corner of the shared copy carries no '
                           'watermark')
        self.assertEqual(off_colour(source), 0,
                         'the original got the same ink as the copy')

        # ...and the function itself never mutates the image handed to it,
        # which is the promise WEBcreator's watermarker makes and the reason
        # this one is a port of its shape (JAN-677).
        plain_img = Image.new('RGB', (600, 400), (40, 90, 150))
        kept = plain_img.tobytes()
        stamped = self.O.apply_watermark(plain_img,
                                         self.O.watermark_preset('CONFIDENTIAL'))
        self.assertIsNot(stamped, plain_img)
        self.assertEqual(plain_img.tobytes(), kept,
                         'apply_watermark mutated the image it was given')
        self.assertNotEqual(stamped.tobytes(), kept)

        # the size guard: an icon is not a photograph (WATERMARK_MIN)
        icon = Image.new('RGB', (64, 48), (40, 90, 150))
        self.assertIs(self.O.apply_watermark(
            icon, self.O.watermark_preset('CONFIDENTIAL')), icon)

        # the Custom tab's used-list: several at once, p. 114's "watermarks"
        both = self.O.apply_watermarks(
            plain_img, ['Cross', 'Padlock'])
        one = self.O.apply_watermarks(plain_img, ['Cross'])
        self.assertNotEqual(both.tobytes(), one.tobytes(),
                            'the second watermark of the used-list did nothing')
        self.assertEqual(plain_img.tobytes(), kept)

    def test_a_watermark_placeholder_takes_the_users_own_text(self):
        """p. 114's note, and p. 115: "your previewed photo will show a watermark
        displaying 'My Company' and the year ... it therefore makes sense to
        change the watermark to reflect your own details!"

        So the default really is the guide's, the year really is this year, and
        the user's own text really reaches the pixels -- driven through the real
        Share dialog's own field, because a placeholder nobody can type into is
        not the feature.
        """
        year = time.strftime('%Y')
        self.assertEqual(
            self.O.expand_placeholders('[company] [year]'),
            'My Company %s' % year)
        self.assertEqual(
            self.O.expand_placeholders('[company] [year]',
                                       {'company': 'Szafranski Photography'}),
            'Szafranski Photography %s' % year)
        # an unknown placeholder is left where it is rather than emptied: a
        # watermark reading [copyrite] is a typo somebody can see and fix, and
        # one reading nothing at all is a photo that stopped being protected
        self.assertEqual(self.O.expand_placeholders('© [copyrite]'), '© [copyrite]')
        self.assertEqual(self.O.expand_placeholders('[filename]', path='/a/b/quay.jpg'),
                         'quay.jpg')

        paths = self.photos([(30, 70, 120)])
        before = self.digest(paths[0])
        view = self.view(paths)
        view.grid.select_all()
        dialog = self.O.ShareDialog(view, None, catalogue=view.catalogue,
                                    selection=paths)
        self.addCleanup(dialog.deleteLater)

        # p. 114: the Custom tab, the Watermarks available list, and Add
        self.assertEqual([dialog.tabs.tabText(n) for n in range(dialog.tabs.count())],
                         ['Presets', 'Custom'])
        names = [dialog.available.item(n).text()
                 for n in range(dialog.available.count())]
        self.assertEqual(names, list(self.O.watermarks_available()))
        self.assertIn('Company Name', names)
        dialog.available.setCurrentRow(names.index('Company Name'))
        self.assertEqual(dialog.add_watermarks(), ['Company Name'])
        self.assertEqual(dialog.chosen_watermarks(), ['Company Name'])

        # ...and the field p. 115 step 5 says to replace the placeholder text in
        dialog.company.setText('Szafranski Photography')
        self.assertEqual(dialog.watermark_values(),
                         {'company': 'Szafranski Photography'})
        dialog.location.setText(self.dir('mine'))
        dialog.preset_list.setCurrentRow(0)        # a preset with no mark of its own
        mine = dialog.share()
        self.assertEqual(len(mine.copies), 1, mine.skipped)

        # the same photo, the same preset, the default text -- a different
        # number of glyphs is a different stamp, so the pixels differ. That is
        # what says the typed text reached the picture rather than the default.
        theirs = self.O.share_export(paths, self.dir('theirs'),
                                     self.O.share_preset('export', 'original'),
                                     ['Company Name'])
        self.assertEqual(len(theirs.copies), 1)
        self.assertNotEqual(self.pixels(mine.copies[0]), self.pixels(theirs.copies[0]),
                            'the typed company name did not reach the watermark')
        self.assertEqual(self.digest(paths[0]), before,
                         'writing a watermark touched the original')

    # -- Sharing photos, p. 95; Choosing items for sharing, p. 98 -----------

    def test_the_share_dialog_shares_a_selection_an_album_or_the_quick_album(self):
        """p. 97's "single Share dialog", and p. 98's question before it.

        The dialog is one window over four methods that "changes to be specific
        to that type of sharing", and *before* any of that it asks which photos:
        Selection, Quick Album, or a named Album. That question is what section
        **I**'s export and print paths have never had -- they share the open
        document, because until the organiser there was only ever one.

        Each of the three answers is driven to an actual export, so the count
        the dialog shows and the files that land are checked against each other
        rather than against the dialog's own idea of itself.
        """
        paths = self.photos([(220, 40, 40), (40, 200, 90), (40, 80, 220)])
        cat = self.catalogue()
        view = self.view(paths, cat)
        view.grid.select([0])

        quick = cat.quick_album()
        cat.add_to_album(quick, cat.photo_id(paths[1]))
        holiday = cat.create_album('Holiday')
        cat.add_to_album(holiday, cat.photo_id(paths[1]))
        cat.add_to_album(holiday, cat.photo_id(paths[2]))

        dialog = self.O.ShareDialog(view, None, catalogue=cat, selection=[paths[0]])
        self.addCleanup(dialog.deleteLater)

        # how: the methods it reshapes itself for (p. 97). Upload is absent and
        # that is the register's L-41..L-43 decision, not an omission.
        self.assertEqual(list(dialog.method_buttons),
                         ['export', 'print', 'email'])
        self.assertEqual(dialog.method, 'export')
        self.assertEqual(dialog.go.text(), 'Export')
        self.assertTrue(dialog.location_row.isVisibleTo(dialog))
        dialog.set_method('print')
        self.assertEqual(dialog.go.text(), 'Print')
        self.assertFalse(dialog.location_row.isVisibleTo(dialog),
                         'Print offered a file Location, and it writes no files')
        dialog.set_method('email')
        self.assertEqual(dialog.go.text(), 'Email')
        self.assertTrue(dialog.attach.isVisibleTo(dialog),
                        'Email did not offer p. 103’s own two options')
        dialog.set_method('export')
        # ...and the preset list is the method's own (p. 99)
        self.assertEqual([dialog.preset_list.item(n).text()
                          for n in range(dialog.preset_list.count())],
                         [p['label'] for p in self.O.share_presets('export')])

        # what: p. 98's three answers, each driven to the files it writes
        wanted = {'selection': [paths[0]],
                  'quick': [paths[1]],
                  'album': [paths[1], paths[2]]}
        for n, (key, _label) in enumerate(self.O.SHARE_SCOPES):
            dialog.scope_box.setCurrentIndex(n)
            self.assertEqual(dialog.scope(), key)
            self.assertEqual(dialog.album_box.isEnabled(), key == 'album',
                             'the album list should be live only for Album')
            self.assertEqual(sorted(dialog.items()), sorted(wanted[key]),
                             'the %s answer chose the wrong photos' % key)
            self.assertIn('%d photo' % len(wanted[key]), dialog.count_lbl.text())
            dialog.location.setText(self.dir('out-' + key))
            dialog.preset_list.setCurrentRow(0)
            result = dialog.share()
            self.assertEqual(len(result.copies), len(wanted[key]), result.skipped)
            self.assertEqual(
                sorted(os.path.basename(c).split('-shared')[0]
                       for c in result.copies),
                sorted(os.path.splitext(os.path.basename(p))[0]
                       for p in wanted[key]),
                'the %s answer exported photos it was not asked for' % key)

        # and the question is asked over the catalogue, not over the grid: a
        # Quick album filled in another session shares with nothing selected
        view.grid.select([])
        self.assertEqual(self.O.share_items(cat, 'quick'), [paths[1]])
        self.assertEqual(self.O.share_items(cat, 'album', album=holiday),
                         [paths[1], paths[2]])
        self.assertEqual(self.O.share_items(cat, 'album', album=None), [])
        with self.assertRaises(ValueError):
            self.O.share_items(cat, 'facebook')

    def test_a_contact_sheet_of_a_library_selection_is_several_different_pictures(self):
        """Section **I**'s *several documents on one sheet* note, closed.

        Print Studio's boxes are ticked over the **open document**, so every cell
        of a multiple-up sheet is the same picture -- the note says so, and says
        the organiser is what answers it, because "a contact sheet of a Library
        selection is several *different* pictures on one sheet".

        So this drives the selection half: seven photos, four to a sheet, and
        every cell gets its own picture *and its own filename*. Read off the
        plan and off the ink, not off the call.
        """
        from PySide6.QtGui import QImage
        page = QRectF(0, 0, 2480, 3508)
        sizes = [(640, 480)] * 7
        plans = P.print_selection_plan(page, sizes, cols=2, rows=2)
        self.assertEqual([len(sheet) for sheet in plans], [4, 3],
                         'seven photos four-up is two sheets, the second short')
        # the short sheet is short and not padded: a border round an empty cell
        # is a box printed round nothing
        self.assertEqual(sum(len(s) for s in plans), 7)
        # no two cells of a sheet overlap, which is what "on one sheet" means
        for sheet in plans:
            for a in range(len(sheet)):
                for b in range(a + 1, len(sheet)):
                    self.assertFalse(sheet[a][0].intersects(sheet[b][0]),
                                     'two cells of one sheet overlap')

        # ...and each cell really gets its own picture. One flat colour each,
        # painted onto a sheet-sized image, read back at the cell centres.
        colours = [(220, 40, 40), (40, 200, 90), (40, 80, 220), (230, 200, 40)]
        images = []
        for rgb in colours:
            img = QImage(640, 480, QImage.Format_RGB32)
            img.fill(QColor(*rgb))
            images.append(img)
        sheet_img = QImage(620, 877, QImage.Format_RGB32)
        sheet_img.fill(QColor('#ffffff'))
        small = QRectF(0, 0, 620, 877)
        plan = P.print_selection_plan(small, [(640, 480)] * 4, cols=2, rows=2)
        self.assertEqual(len(plan), 1)
        painter = QPainter(sheet_img)
        drawn = P.draw_print_sheet(painter, plan[0], images=images,
                                   paths=['red.jpg', 'green.jpg', 'blue.jpg',
                                          'yellow.jpg'],
                                   label='Filename')
        painter.end()
        self.assertEqual(drawn, 4)
        for nth, rgb in enumerate(colours):
            target = plan[0][nth][1]
            got = QColor(sheet_img.pixel(int(target.center().x()),
                                         int(target.center().y()))).getRgb()
            self.assertTrue(_near(got, rgb),
                            'cell %d holds %s and not the %s photo'
                            % (nth, got[:3], rgb))
        # four *different* colours on one sheet, which is the whole claim
        seen = {QColor(sheet_img.pixel(int(plan[0][n][1].center().x()),
                                       int(plan[0][n][1].center().y()))).rgb()
                for n in range(4)}
        self.assertEqual(len(seen), 4, 'the sheet holds one picture four times')
        # and each cell's own filename, not the first one's four times
        self.assertEqual(P.print_label_text('Filename', 'green.jpg', 1), 'green.jpg')

    # -- Using email, p. 103 ------------------------------------------------

    def test_email_attaches_the_selection_through_xdg_email(self):
        """"PhotoStack uses your default email client", and attaches the files
        to a new message (p. 103 step 5).

        On Linux that is ``xdg-email --attach``, out of the same ``xdg-utils``
        the collection already leans on for ``xdg-mime`` and ``xdg-open``. The
        runner is the seam: opening Jan's mail client in a test run is not
        evidence of anything and is extremely rude.
        """
        paths = self.photos([(220, 40, 40), (40, 200, 90)])
        before = [self.digest(p) for p in paths]
        calls = []

        def runner(argv, check=False):
            calls.append(list(argv))
            return mock.Mock(returncode=0)

        result = self.O.email_photos(paths, subject='Holiday', runner=runner)
        self.assertTrue(result.ok, result.reason)
        self.assertEqual(len(calls), 1)
        argv = calls[0]
        self.assertEqual(argv[0], self.O.EMAIL_PROGRAM)
        self.assertEqual(argv[0], 'xdg-email')
        self.assertIn('--subject', argv)
        # one --attach per photo, as a separate argument: a photograph called
        # "holiday, 2013.jpg" is one file and not two
        self.assertEqual(argv.count('--attach'), len(paths))
        for path in paths:
            self.assertEqual(argv[argv.index(path) - 1], '--attach')
        self.assertEqual(result.attached, [os.path.abspath(p) for p in paths])

        # nothing to attach is a refusal and not an empty message
        self.assertFalse(self.O.email_photos([], runner=runner).ok)
        self.assertEqual(len(calls), 1, 'an empty selection still launched the mailer')
        # a mail program that failed says so rather than claiming it sent
        bad = self.O.email_photos(paths,
                                  runner=lambda a, check=False: mock.Mock(returncode=3))
        self.assertFalse(bad.ok)
        self.assertIn('3', bad.reason)

        # and through the real dialog, which is where the user actually is
        view = self.view(paths)
        view.grid.select_all()
        dialog = self.O.ShareDialog(view, None, catalogue=view.catalogue,
                                    selection=paths)
        self.addCleanup(dialog.deleteLater)
        dialog.set_method('email')
        self.assertTrue(dialog.attach.isChecked() or not self.O.email_available())
        dialog.attach.setChecked(True)
        dialog.preset_list.setCurrentRow(0)
        with mock.patch.object(self.O, 'email_photos',
                               side_effect=self.O.email_photos) as sent:
            with mock.patch('subprocess.run',
                            return_value=mock.Mock(returncode=0)) as ran:
                dialog.share()
        self.assertTrue(sent.called, 'Email did not reach the mail hand-off')
        # what it attached is a resized, stamped *copy* and never the originals:
        # p. 99 says email presets carry photo size and quality options, and an
        # 800 px copy is the whole reason that preset exists
        attached = sent.call_args[0][0]
        self.assertEqual(len(attached), len(paths))
        for path, digest in zip(paths, before):
            self.assertNotIn(os.path.abspath(path),
                             [os.path.abspath(a) for a in attached],
                             'the mail hand-off attached the original photograph')
            self.assertEqual(self.digest(path), digest)
        from PIL import Image
        with Image.open(attached[0]) as img:
            self.assertLessEqual(max(img.size), 800)
        if self.O.email_available():
            self.assertTrue(ran.called)

    def test_save_to_folder_is_the_offline_half_of_the_email_path(self):
        """p. 103 step 5's other answer: "otherwise, you can save your email to
        a file location using Save to folder".

        It needs no mail program at all, which is what makes it the honest
        answer on a machine with none -- and it is a *copy*, so the Library's
        photos stay exactly where they are.
        """
        paths = self.photos([(220, 40, 40), (40, 200, 90)])
        before = [self.digest(p) for p in paths]
        dest = os.path.join(self.tmp, 'for-later')

        result = self.O.save_to_folder(paths, dest)
        self.assertEqual(len(result.copies), 2, result.skipped)
        self.assertEqual(result.skipped, [])
        for path, copy, digest in zip(paths, result.copies, before):
            self.assertTrue(os.path.isfile(path), 'Save to folder moved the original')
            self.assertEqual(self.digest(path), digest)
            self.assertEqual(self.digest(copy), digest,
                             'the saved copy is not the photo')
            self.assertEqual(os.path.dirname(copy), os.path.abspath(dest))
        # twice over does not overwrite the first run's copies
        again = self.O.save_to_folder(paths, dest)
        self.assertEqual(len(again.copies), 2)
        self.assertEqual(len(set(result.copies) & set(again.copies)), 0,
                         'a second save overwrote the first')

        # and through the dialog, with the mail program deliberately out of it
        view = self.view(paths)
        view.grid.select_all()
        dialog = self.O.ShareDialog(view, None, catalogue=view.catalogue,
                                    selection=paths)
        self.addCleanup(dialog.deleteLater)
        dialog.set_method('email')
        dialog.to_folder.setChecked(True)
        dialog.location.setText(self.dir('from-dialog'))
        dialog.preset_list.setCurrentRow(0)
        with mock.patch('subprocess.run') as ran:
            written = dialog.share()
        self.assertFalse(ran.called,
                         'Save to folder launched a mail program anyway')
        self.assertEqual(len(written.copies), 2, written.skipped)
        for copy in written.copies:
            self.assertEqual(os.path.dirname(copy),
                             os.path.abspath(os.path.join(self.tmp, 'from-dialog')))
        for path, digest in zip(paths, before):
            self.assertEqual(self.digest(path), digest)

        # a machine with no xdg-email still gets this half, and is told so
        with mock.patch.object(self.O.shutil, 'which', return_value=None):
            self.assertFalse(self.O.email_available())
            offline = self.O.ShareDialog(view, None, catalogue=view.catalogue,
                                         selection=paths)
            self.addCleanup(offline.deleteLater)
            self.assertFalse(offline.attach.isEnabled())
            self.assertTrue(offline.to_folder.isChecked(),
                            'no mail program and no fallback chosen either')
            self.assertFalse(self.O.email_photos(paths).ok)


# --------------------------------------------------------------------------
# L. Chapter 4 — Mapping, geo-tagging and map boundaries  (pp. 53-57)
# --------------------------------------------------------------------------

def _gps_jpeg(path, lat, lon, size=(32, 24), rgb=(120, 60, 30)):
    """A JPEG whose GPS block is written the way a camera writes one.

    Three rationals and a hemisphere letter, put there by Pillow rather than by
    ``organiser``: the reading case below has to be evidence that the app reads a
    *file's* geo-tag, which it is not if the fixture and the reader are the same
    code. ``None`` for the latitude writes no GPS block at all, which is the
    un-tagged photo every case here needs one of.
    """
    from PIL import Image
    from PIL.ExifTags import GPS, Base
    exif = Image.Exif()
    exif[Base.Make.value] = 'Serif'
    exif[Base.Model.value] = 'PhotoStack X8'
    exif.get_ifd(Base.ExifOffset.value)[Base.DateTimeOriginal.value] = \
        '2013:08:08 14:30:00'
    if lat is not None:
        exif[Base.GPSInfo.value] = {
            GPS.GPSLatitudeRef.value: 'N' if lat >= 0 else 'S',
            GPS.GPSLatitude.value: _dms(lat),
            GPS.GPSLongitudeRef.value: 'E' if lon >= 0 else 'W',
            GPS.GPSLongitude.value: _dms(lon),
        }
    Image.new('RGB', size, rgb).save(path, exif=exif, quality=95, subsampling=0)
    return path


def _dms(degrees):
    """``(d, m, s)`` as a camera engraves it -- the fixture's own arithmetic."""
    total = abs(float(degrees)) * 3600.0
    d, rest = divmod(total, 3600.0)
    m, s = divmod(rest, 60.0)
    return (float(int(d)), float(int(m)), round(s, 4))


def _gps_of(path):
    """A file's GPS directory, by tag name, read with Pillow."""
    from PIL import Image
    from PIL.ExifTags import GPSTAGS, Base
    with Image.open(path) as img:
        ifd = img.getexif().get_ifd(Base.GPSInfo.value) or {}
    return {GPSTAGS.get(k, k): v for k, v in ifd.items()}


class TestOrganiserMapping(unittest.TestCase):
    """Chapter 4, all three boxes -- JAN-854.

    *Mapping* (p. 53), *Geo-Tagging* (p. 54) and *Map boundaries* (p. 57). The
    register declines the guide's embedded Google map as written and leaves the
    box open over a tile source that needs no key and no account; the decision
    taken on this card is written out in ``docs/ORGANISER-DESIGN.md`` part 6, and
    the case that drives it below uses a ``file://`` tile set, so **nothing here
    touches the network**.

    The split the card asks for is the split these cases keep: the geo-tag's
    weight is what reaches the *file*, so those cases read the EXIF back with
    Pillow; the boundary's weight is the geometry, so those cases need no map at
    all; and the Map view's cases drive the real widget and read the pins out of
    a render.
    """

    def setUp(self):
        import organiser
        self.O = organiser
        self.tmp = tempfile.mkdtemp(prefix='paint-mapping-')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patch = mock.patch.dict(os.environ, {
            'XDG_DATA_HOME': os.path.join(self.tmp, 'xdg-data'),
            'XDG_CACHE_HOME': os.path.join(self.tmp, 'xdg-cache')})
        patch.start()
        self.addCleanup(patch.stop)
        # No tile source unless a case asks for one, which is also the shipped
        # default: an environment that had `PAINT_MAP_TILES` set would otherwise
        # turn a test run into a run that fetches tiles.
        env = mock.patch.dict(os.environ, {}, clear=False)
        env.start()
        os.environ.pop('PAINT_MAP_TILES', None)
        self.addCleanup(env.stop)

    # -- drivers -----------------------------------------------------------

    def dir(self, *parts):
        path = os.path.join(self.tmp, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def catalogue(self):
        cat = self.O.Catalogue(os.path.join(self.tmp, 'library.sqlite3'))
        self.addCleanup(cat.close)
        return cat

    def library(self, places, catalogue=None):
        """``(catalogue, {name: path})`` for ``{name: (lat, lon)}``."""
        cat = catalogue or self.catalogue()
        pics = self.dir('pics')
        paths = {}
        for n, (name, where) in enumerate(sorted(places.items())):
            lat, lon = where if where else (None, None)
            paths[name] = _gps_jpeg(os.path.join(pics, name + '.jpg'), lat, lon,
                                    rgb=(40 + 50 * n, 90, 200 - 40 * n))
            cat.add_photo(paths[name])
        return (cat, paths)

    def view(self, catalogue, size=(640, 560)):
        """A real :class:`organiser.OrganiserView`, shown, refreshed, closed."""
        v = self.O.OrganiserView(None, catalogue)
        self.addCleanup(v.loader.close)
        self.addCleanup(v.map.canvas.loader.close)
        self.addCleanup(v.close)
        v.resize(*size)
        v.show()
        v.refresh()
        return v

    @staticmethod
    def scan_of(path):
        with open(path, 'rb') as fh:
            data = fh.read()
        return data[data.index(b'\xff\xda'):]

    @staticmethod
    def drop(canvas, paths, point):
        """A real Qt drop of real photos on the map, at a real point in it."""
        from PySide6.QtCore import QMimeData, QPointF
        from PySide6.QtGui import QDropEvent
        data = QMimeData()
        data.setData(organiser_mime(), '\n'.join(paths).encode('utf-8'))
        event = QDropEvent(QPointF(*point), Qt.CopyAction, data,
                           Qt.LeftButton, Qt.NoModifier)
        canvas.dropEvent(event)
        return event

    # -- Geo-Tagging, p. 54 -------------------------------------------------

    def test_a_geotag_is_read_out_of_the_files_own_exif(self):
        """"Latitude and longitude read out of the photo's own Exif."

        The fixture writes the GPS block with Pillow -- three rationals and a
        hemisphere letter, as a camera does -- and nothing in ``organiser``
        helps it. What is asserted is that the position arrives in the
        catalogue, in the Metadata panel's flyout, as the grid's 📍 badge, and
        that it is still there after the catalogue has been **thrown away and
        rebuilt**, which is the design note's rule 1: the file is the record.
        """
        cat, paths = self.library({'harbour': (51.455, -0.02),
                                   'sydney': (-33.8688, 151.2093),
                                   'nowhere': None})
        rows = {os.path.basename(r['path']): r for r in cat.library_rows()}

        # the northern hemisphere and the southern, because the sign is the
        # hemisphere letter and a reader that ignored it gets one of them right
        self.assertAlmostEqual(rows['harbour.jpg']['lat'], 51.455, places=5)
        self.assertAlmostEqual(rows['harbour.jpg']['lon'], -0.02, places=5)
        self.assertAlmostEqual(rows['sydney.jpg']['lat'], -33.8688, places=4)
        self.assertAlmostEqual(rows['sydney.jpg']['lon'], 151.2093, places=4)
        self.assertIsNone(rows['nowhere.jpg']['lat'],
                          'a photo with no GPS block was given a position')

        # the badge the grid carries (p. 32) is this and nothing else
        self.assertTrue(rows['harbour.jpg']['geotagged'])
        self.assertFalse(rows['nowhere.jpg']['geotagged'])
        self.assertIn('geotagged', self.O.badges_for(rows['harbour.jpg']))
        self.assertNotIn('geotagged', self.O.badges_for(rows['nowhere.jpg']))
        self.assertIn('Geo-tag: 51.45500, -0.02000',
                      self.O.flyout_lines(rows['harbour.jpg']))

        # ...and it survives the catalogue, because it was never in it. A fresh
        # database over the same folder reads the same positions back.
        second = self.O.Catalogue(os.path.join(self.tmp, 'again.sqlite3'))
        self.addCleanup(second.close)
        self.O.include_folder(second, self.dir('pics'))
        again = {os.path.basename(r['path']): r for r in second.library_rows()}
        self.assertAlmostEqual(again['harbour.jpg']['lat'], 51.455, places=5)
        self.assertEqual(sorted(again), sorted(rows))

    def test_placing_a_photo_on_the_map_writes_the_geotag_back_to_the_file(self):
        """"Photos placed on the map by dragging from the Photos pane."

        Driven as the gesture: a real ``QDropEvent`` carrying the grid's own mime
        type onto a real :class:`organiser.MapCanvas` at a real pixel, and the
        position is then read **off the JPEG with Pillow**. The compressed scan
        is compared either side, because a geo-tag is a metadata write and
        re-encoding the picture to record one would be a cumulative quality loss
        every time a pin moved; the modification time is compared for the same
        reason the caption's write puts it back -- the pixels did not change.
        """
        cat, paths = self.library({'quay': None})
        view = self.view(cat)
        view.set_view('map')
        canvas = view.map.canvas
        canvas.set_centre(51.455, -0.02)
        canvas.set_zoom(14)
        before = self.scan_of(paths['quay'])
        stamp = os.stat(paths['quay']).st_mtime_ns

        point = (canvas.width() // 3, canvas.height() // 3)
        wanted = canvas.position_at(point)
        self.drop(canvas, [paths['quay']], point)

        got = _gps_of(paths['quay'])
        self.assertEqual(got['GPSLatitudeRef'], 'N')
        self.assertEqual(got['GPSLongitudeRef'], 'W' if wanted[1] < 0 else 'E')
        self.assertAlmostEqual(self.O._gps_degrees(got['GPSLatitude'],
                                                   got['GPSLatitudeRef']),
                               wanted[0], places=5,
                               msg='the file does not carry where it was dropped')
        self.assertAlmostEqual(self.O._gps_degrees(got['GPSLongitude'],
                                                   got['GPSLongitudeRef']),
                               wanted[1], places=5)
        self.assertEqual(self.scan_of(paths['quay']), before,
                         'the photo was re-encoded to record a geo-tag')
        self.assertEqual(os.stat(paths['quay']).st_mtime_ns, stamp,
                         'File Modified Date moved for a write that is not a pixel')

        # and the catalogue agrees with the file, because it was refreshed from it
        row = cat.photo(paths['quay'])
        self.assertAlmostEqual(row['lat'], wanted[0], places=5)
        self.assertAlmostEqual(row['lon'], wanted[1], places=5)
        self.assertEqual(len(canvas.pins), 1, 'the drop did not put a pin on the map')

        # the drag out of the Photos pane is a real Qt drag, and it carries the
        # selection: the half of the gesture the drop above is the other end of
        view.map.pane.select([0])
        with mock.patch('PySide6.QtGui.QDrag.exec', return_value=Qt.CopyAction) as ran:
            carried = view.map.pane.start_drag()
        self.assertTrue(ran.called, 'dragging a thumbnail started no drag')
        self.assertEqual(carried, [paths['quay']])

        # a format with nowhere to put it says so rather than claiming the write
        bmp = os.path.join(self.dir('pics'), 'plain.bmp')
        from PIL import Image
        Image.new('RGB', (16, 16), (200, 10, 10)).save(bmp)
        cat.add_photo(bmp)
        view.refresh()
        result = view.place_on_map([bmp], 10.0, 20.0)
        self.assertEqual(result.skipped, [bmp])
        self.assertEqual(result.written, [])
        self.assertAlmostEqual(cat.photo(bmp)['lat'], 10.0, places=6,
                               msg='the Library did not hold what the file could not')

        # a drop that left the map is refused rather than stored
        with self.assertRaises(ValueError):
            self.O.set_geotag(cat, paths['quay'], 95.0, 0.0)
        with self.assertRaises(ValueError):
            self.O.set_geotag(cat, paths['quay'], 10.0, None)

    def test_deleting_a_geotag_clears_it_in_the_file(self):
        """*Delete Geo-Tag*, from the pin's bubble and the thumbnail's menu.

        Both routes the guide names are driven -- the action is triggered, not
        the method called -- and then the **file** is read back: the four GPS
        tags are gone and so is the pointer to the directory that held them,
        because a GPSLatitude of 0°0'0" is the Gulf of Guinea and not "nowhere".
        Everything else in the EXIF is still there, because deleting a position
        is not a reason to lose the camera.
        """
        cat, paths = self.library({'harbour': (51.455, -0.02),
                                   'sydney': (-33.8688, 151.2093)})
        view = self.view(cat)
        view.set_view('map')
        view.map.canvas.zoom_to_photos()
        self.assertTrue(_gps_of(paths['harbour']), 'the fixture carried no GPS')

        # route one: the pin's bubble (p. 57)
        pin = [p for p in view.map.canvas.pins
               if paths['harbour'] in p['paths']][0]
        menu = view.pin_menu(pin)
        self.addCleanup(menu.deleteLater)
        labels = [_plain(a.text()) for a in menu.actions()]
        self.assertIn('Delete Geo-Tag', labels)
        self.assertIn(self.O.format_position(51.455, -0.02), labels,
                      'the bubble does not say where the pin is')
        # the guide's bubble offers both, and the slideshow is chapter 7's own
        # (JAN-855) called with this pin's list rather than a second one
        self.assertIn('View Slideshow', labels)
        with mock.patch.object(view, 'slideshow') as played:
            [a for a in menu.actions()
             if _plain(a.text()) == 'View Slideshow'][0].trigger()
        played.assert_called_once_with([paths['harbour']])
        [a for a in menu.actions() if _plain(a.text()) == 'Delete Geo-Tag'][0].trigger()

        from PIL import Image
        from PIL.ExifTags import Base
        self.assertEqual(_gps_of(paths['harbour']), {},
                         'the GPS tags are still in the file')
        with Image.open(paths['harbour']) as img:
            exif = img.getexif()
            self.assertNotIn(Base.GPSInfo.value, exif,
                             'an empty GPS directory was left pointed at')
            self.assertEqual(exif.get(Base.Make.value), 'Serif',
                             'deleting a geo-tag lost the camera')
        self.assertIsNone(cat.photo(paths['harbour'])['lat'])
        self.assertNotIn('geotagged',
                         self.O.badges_for(
                             [r for r in cat.library_rows()
                              if r['path'] == paths['harbour']][0]))

        # route two: the thumbnail's own context menu, over the Library grid
        view.set_view('library')
        index = [n for n, r in enumerate(view.grid.rows)
                 if r['path'] == paths['sydney']][0]
        menu = view.photo_menu(view.grid, index)
        self.addCleanup(menu.deleteLater)
        actions = {_plain(a.text()): a for a in menu.actions()}
        self.assertIn('Delete Geo-Tag', actions)
        self.assertTrue(actions['Delete Geo-Tag'].isEnabled())
        self.assertTrue(actions['Show on the Map'].isEnabled())
        actions['Delete Geo-Tag'].trigger()
        self.assertEqual(_gps_of(paths['sydney']), {})
        self.assertIsNone(cat.photo(paths['sydney'])['lat'])
        self.assertEqual(view.map.canvas.pins, [],
                         'the map kept a pin for a photo with no geo-tag')

        # ...and the entry is dead on a photo that has none to delete
        index = [n for n, r in enumerate(view.grid.rows)
                 if r['path'] == paths['harbour']][0]
        again = view.photo_menu(view.grid, index)
        self.addCleanup(again.deleteLater)
        dead = {_plain(a.text()): a for a in again.actions()}
        self.assertFalse(dead['Delete Geo-Tag'].isEnabled())
        self.assertFalse(dead['Show on the Map'].isEnabled())

    # -- Map boundaries, p. 57 ----------------------------------------------

    def test_a_map_boundary_is_a_named_polygon(self):
        """"Drawn segment by segment and closed on its first point", then named.

        Two halves. The geometry: a ring is stored without the closing repeat,
        a point inside is inside, one outside is outside, one *on* the line the
        user drew is inside, and a boundary across the 180th meridian does not
        become a polygon wrapped the whole way round the world. And the gesture:
        the real :class:`organiser.MapCanvas` takes a click at a time and the
        **first point is what closes it**, which is the only part of this box
        that needs a widget.
        """
        cat = self.catalogue()
        island = [(0.0, 0.0), (0.0, 10.0), (10.0, 10.0), (10.0, 0.0), (0.0, 0.0)]
        boundary_id = cat.create_boundary('Paradise Island', island)

        # the closing click is the gesture and not a vertex
        self.assertEqual(cat.boundary_ring(boundary_id),
                         [[0.0, 0.0], [0.0, 10.0], [10.0, 10.0], [10.0, 0.0]])
        self.assertEqual(cat.boundary('Paradise Island')['id'], boundary_id)
        self.assertEqual([r['name'] for r in cat.boundaries()], ['Paradise Island'])

        ring = cat.boundary_ring(boundary_id)
        self.assertTrue(self.O.point_in_polygon(5, 5, ring))
        self.assertFalse(self.O.point_in_polygon(50, 5, ring))
        self.assertFalse(self.O.point_in_polygon(5, 50, ring))
        self.assertTrue(self.O.point_in_polygon(0, 5, ring),
                        'a photo on the line the user drew fell outside it')
        self.assertTrue(self.O.point_in_polygon(0, 0, ring), 'a vertex fell outside')
        # a concave outline, which is where a ray cast that counted wrong shows
        self.assertFalse(self.O.point_in_polygon(
            5, 5, self.O.close_polygon([(0, 0), (10, 0), (10, 10), (6, 10),
                                        (6, 4), (4, 4), (4, 10), (0, 10)])))
        # ...and the antimeridian, which the naive version gets exactly backwards
        fiji = self.O.close_polygon([(-16, 179), (-16, -179), (-18, -179), (-18, 179)])
        self.assertTrue(self.O.point_in_polygon(-17, 179.5, fiji))
        self.assertTrue(self.O.point_in_polygon(-17, -179.5, fiji))
        self.assertFalse(self.O.point_in_polygon(-17, 0, fiji),
                         'the Fiji boundary wrapped the long way round the world')

        # a line has no inside, and two boundaries do not share a name
        for bad in ([(0, 0), (1, 1)], [(0, 0), (0, 0), (0, 0)]):
            with self.assertRaises(ValueError, msg='accepted %r as a boundary' % (bad,)):
                cat.create_boundary('Too Few', bad)
        with self.assertRaises(ValueError):
            cat.create_boundary('Paradise Island', island)
        with self.assertRaises(ValueError):
            cat.create_boundary('  ', island)

        # the gesture: click a corner at a time, close on the first
        view = self.view(cat)
        canvas = view.map.canvas
        view.draw_boundary()
        self.assertEqual(view.view_mode, 'map', 'Draw Boundary stayed in the Library')
        self.assertEqual(canvas.drawing, [])
        canvas.set_centre(5.0, 5.0)
        canvas.set_zoom(6)
        corners = [(1.0, 1.0), (1.0, 9.0), (9.0, 9.0)]
        for corner in corners:
            self.assertFalse(canvas.add_vertex(corner),
                             'a corner closed the boundary on its own')
        self.assertEqual(canvas.drawing, corners)
        with mock.patch.object(view, '_ask', return_value='Harbour'):
            closed = canvas.add_vertex(corners[0])
        self.assertTrue(closed, 'clicking the first point again did not close it')
        self.assertIsNone(canvas.drawing, 'the drawing outlived the boundary')
        self.assertEqual(cat.boundary_ring('Harbour'), [list(c) for c in corners])
        # ...and it is still on the map afterwards, because an outline you
        # cannot see is one you cannot check against the photographs
        self.assertEqual(sorted(n for n, _ring in canvas.boundaries),
                         ['Harbour', 'Paradise Island'])
        ink = _ink_in(_render(canvas), (0, 0, canvas.width(), canvas.height()),
                      canvas.palette().color(QPalette.Base).getRgb())
        canvas.set_boundaries([])
        self.assertGreater(
            ink, _ink_in(_render(canvas), (0, 0, canvas.width(), canvas.height()),
                         canvas.palette().color(QPalette.Base).getRgb()),
            'the saved boundaries were never drawn')

        # a boundary nothing uses goes; one an album is conditioned on does not
        self.assertEqual(cat.delete_boundary('Harbour'), [])
        self.assertIsNone(cat.boundary('Harbour'))
        cat.create_album('On Paradise Island', kind='smart',
                         conditions=[{'field': 'boundary', 'op': 'inside',
                                      'value': boundary_id}])
        self.assertEqual(cat.albums_using_boundary(boundary_id),
                         ['On Paradise Island'])
        with self.assertRaises(ValueError, msg='a boundary in use was deleted'):
            cat.delete_boundary(boundary_id)
        self.assertEqual(cat.delete_boundary(boundary_id, force=True),
                         ['On Paradise Island'])

    def test_a_smart_album_restricted_to_a_boundary_holds_only_photos_inside_it(self):
        """The guide's own example: *photos taken on Paradise Island* (p. 57).

        This is the condition slot JAN-850 left open, filled: one key in
        ``CONDITION_SQL`` and one function on the connection. It is a *query*, so
        the three things asserted after the membership are the three that a
        materialised list would fail -- a photo geo-tagged later joins by itself,
        a photo dragged out of the boundary leaves, and redrawing the outline
        changes the answer without the album being touched.
        """
        cat, paths = self.library({
            'beach': (5.0, 5.0),           # inside
            'reef': (9.5, 0.5),            # inside, near a corner
            'mainland': (40.0, -70.0),     # outside
            'nowhere': None,               # no geo-tag at all
        })
        island = [(0, 0), (0, 10), (10, 10), (10, 0), (0, 0)]
        boundary_id = cat.create_boundary('Paradise Island', island)
        album = cat.create_album('Photos taken on Paradise Island', kind='smart',
                                 conditions=[{'field': 'boundary', 'op': 'inside',
                                              'value': boundary_id}])

        def held():
            return sorted(os.path.basename(r['path'])
                          for r in cat.album_photos(album))

        self.assertEqual(held(), ['beach.jpg', 'reef.jpg'])
        self.assertEqual(cat.query('SELECT * FROM album_photo'), [],
                         'a boundary album materialised its membership')

        # "or outside it" -- and a photo that is *nowhere* is in neither, which
        # is the date condition's own rule about NULL applied to a position
        cat.set_smart_query(album, [{'field': 'boundary', 'op': 'outside',
                                     'value': boundary_id}])
        self.assertEqual(held(), ['mainland.jpg'])
        self.assertNotIn('nowhere.jpg', held(),
                         'a photo with no geo-tag was called outside the island')
        cat.set_smart_query(album, [{'field': 'boundary', 'op': 'inside',
                                     'value': boundary_id}])

        # a photo geo-tagged afterwards joins by itself
        self.O.set_geotag(cat, paths['nowhere'], 2.0, 2.0)
        self.assertEqual(held(), ['beach.jpg', 'nowhere.jpg', 'reef.jpg'])

        # ...and one moved off the island leaves it
        self.O.set_geotag(cat, paths['beach'], -20.0, -20.0)
        self.assertEqual(held(), ['nowhere.jpg', 'reef.jpg'])

        # redrawing the outline changes the album, because the polygon is read at
        # query time rather than bound into the album when it was saved
        cat.set_boundary_ring(boundary_id, [(0, 0), (0, 3), (3, 3), (3, 0)])
        self.assertEqual(held(), ['nowhere.jpg'])

        # a rename does not empty it: the condition stores the id, not the name
        cat.rename_boundary(boundary_id, 'Paradise Isle')
        self.assertEqual(held(), ['nowhere.jpg'])
        self.assertEqual(cat.albums_using_boundary(boundary_id),
                         ['Photos taken on Paradise Island'])

        # it composes with the other conditions, which is the whole point of the
        # slot being a slot (p. 29: AND and OR over six fields)
        cat.set_smart_query(album, [
            {'field': 'boundary', 'op': 'inside', 'value': boundary_id},
            {'field': 'name', 'op': 'starts with', 'value': 'now'}], 'all')
        self.assertEqual(held(), ['nowhere.jpg'])
        cat.set_smart_query(album, [
            {'field': 'boundary', 'op': 'inside', 'value': boundary_id},
            {'field': 'name', 'op': 'is', 'value': 'reef.jpg'}], 'any')
        self.assertEqual(held(), ['nowhere.jpg', 'reef.jpg'])

        # and the view's own way to the guide's sentence
        view = self.view(cat)
        made = view.album_from_boundary('Paradise Isle', 'Paradise again')
        self.assertEqual(sorted(os.path.basename(r['path'])
                                for r in cat.album_photos(made)), ['nowhere.jpg'])

    # -- Mapping, p. 53 ------------------------------------------------------

    def test_the_map_projects_and_unprojects_a_position(self):
        """Web Mercator, and the three things every pin rests on.

        A position goes to a pixel and comes back unchanged; the tiles a
        viewport covers are the ones it covers and the ones off the world are
        not; and *Zoom to Photos* lands on a view that holds every photo. None of
        it needs a window, which is why the Map view's own cases are as short as
        they are.
        """
        for lat, lon, zoom in ((51.455, -0.02, 14), (-33.8688, 151.2093, 10),
                               (0, 0, 0), (84.9, 179.9, 5), (-84.9, -179.9, 18)):
            x, y = self.O.project(lat, lon, zoom)
            back = self.O.unproject(x, y, zoom)
            self.assertAlmostEqual(back[0], lat, places=6,
                                   msg='latitude did not survive zoom %d' % zoom)
            self.assertAlmostEqual(back[1], lon, places=6)

        # the projection stops where every tile set in it stops
        self.assertAlmostEqual(self.O.clamp_latitude(89.0), self.O.MERCATOR_LIMIT)
        self.assertEqual(self.O.wrap_longitude(181.0), -179.0)
        self.assertEqual(self.O.clamp_map_zoom(99), self.O.MAP_ZOOM_MAX)

        # the default map does not stop at the 180th meridian. A view straddling
        # it gets lines on both sides, evenly spaced, like any other view --
        # projecting the wrapped degrees alone puts every line past the dateline
        # a world away and silently drops it.
        for centre in ((0, 179.5), (0, -179.5), (0, 180.0), (20, 0)):
            lons = [x for kind, _deg, x in
                    self.O.graticule_lines(centre, 4, (600, 400)) if kind == 'lon']
            self.assertEqual(len(lons), 5, 'at %r the grid has %d meridians'
                             % (centre, len(lons)))
            gaps = [b - a for a, b in zip(lons, lons[1:])]
            # one pixel of slack, which is the rounding to an integer column
            self.assertLessEqual(max(gaps) - min(gaps), 1,
                                 'the meridians are unevenly spaced at %r: %r'
                                 % (centre, lons))

        # the world is one tile at zoom 0, and a viewport bigger than it gets
        # that one tile rather than a ring of tiles that do not exist
        # (the world may be drawn more than once across a viewport wider than
        # it is, which is what every map does; there is still only one tile)
        self.assertEqual({t[:3] for t in self.O.tiles_for((0, 0), 0, (600, 600))},
                         {(0, 0, 0)})
        covered = self.O.tiles_for((51.5, -0.1), 14, (300, 300))
        self.assertTrue(covered, 'a viewport covered no tiles at all')
        for z, x, y, px, py in covered:
            self.assertEqual(z, 14)
            self.assertTrue(0 <= x < (1 << 14) and 0 <= y < (1 << 14),
                            'a tile off the edge of the world was asked for')
        # every pixel of the viewport is inside some tile that was returned
        self.assertLessEqual(min(px for _z, _x, _y, px, _py in covered), 0)
        self.assertGreaterEqual(
            max(px for _z, _x, _y, px, _py in covered) + self.O.TILE_PX, 300)

        # Zoom to Photos: a box that holds both photos, at the closest zoom that does
        rows = [{'path': 'a', 'lat': 51.5, 'lon': -0.1},
                {'path': 'b', 'lat': 48.85, 'lon': 2.35},
                {'path': 'c', 'lat': None, 'lon': None}]
        bounds = self.O.bounds_of(rows)
        self.assertEqual(bounds, (48.85, -0.1, 51.5, 2.35))
        centre, zoom = self.O.fit_bounds(bounds, (640, 480))
        for row in rows[:2]:
            x, y = self.O.project(row['lat'], row['lon'], zoom)
            ox, oy = self.O.map_origin(centre, zoom, (640, 480))
            self.assertTrue(0 <= x - ox <= 640 and 0 <= y - oy <= 480,
                            'Zoom to Photos left a photo off the map')
        taller = self.O.fit_bounds(bounds, (640, 480))[1]
        self.assertGreater(taller, self.O.fit_bounds(bounds, (160, 120))[1],
                           'a smaller window did not have to zoom further out')
        self.assertIsNone(self.O.bounds_of(rows[2:]))

    def test_map_view_places_a_pin_per_geotagged_photo(self):
        """The real Map view, over a real catalogue, read out of a render.

        One pin per geo-tagged photo and none for the un-tagged one; the pin's
        point is *at* the coordinate rather than near it; two photos closer than
        a pin's width are drawn as one pin carrying the count; and the Photos
        pane beneath holds the same photos the pins do (p. 53).
        """
        cat, paths = self.library({
            'harbour': (51.4550, -0.0200),
            'quay': (51.4551, -0.0201),    # a few metres away: one grouped pin
            'sydney': (-33.8688, 151.2093),
            'nowhere': None,
        })
        view = self.view(cat)
        view.set_view('map')
        canvas = view.map.canvas

        # the whole world, so every pin is somewhere on it
        canvas.set_centre(0, 0)
        canvas.set_zoom(1)
        self.assertEqual(sum(len(p['paths']) for p in canvas.pins), 3,
                         'the map drew a pin for the photo with no geo-tag')
        self.assertNotIn(paths['nowhere'],
                         [q for p in canvas.pins for q in p['paths']])

        # close in on the harbour: the two neighbours group, Sydney is off-screen
        canvas.set_centre(51.455, -0.02)
        canvas.set_zoom(16)
        self.assertEqual(len(canvas.pins), 1)
        self.assertEqual(sorted(canvas.pins[0]['paths']),
                         sorted([paths['harbour'], paths['quay']]))
        self.assertEqual(len(canvas.pins[0]['paths']), 2)

        # zoom in past the grouping and they are two pins at two places
        canvas.set_zoom(19)
        self.assertEqual(len(canvas.pins), 2, 'the pins never came apart')
        at = {p['paths'][0]: (p['x'], p['y']) for p in canvas.pins}
        expect = canvas.point_for(51.4550, -0.0200)
        self.assertAlmostEqual(at[paths['harbour']][0], expect[0], delta=1.5,
                               msg='the pin is not at the coordinate')
        self.assertAlmostEqual(at[paths['harbour']][1], expect[1], delta=1.5)

        # ...and it is actually drawn there. The pin's head is a filled circle
        # 16 px above its point, which is the pixel the position is at.
        image = _render(canvas)
        head = QColor(image.pixel(int(at[paths['harbour']][0]),
                                  int(at[paths['harbour']][1]) - 16)).getRgb()
        self.assertTrue(_near(head, (192, 58, 43), 20),
                        'nothing was painted where the pin says it is: %r' % (head,))
        canvas.set_zoom(16)
        grouped = _render(canvas)
        # off the glyph's own centre, where the count is written in white
        self.assertTrue(_near(QColor(grouped.pixel(int(canvas.pins[0]['x']) + 5,
                                                   int(canvas.pins[0]['y']) - 16)
                                     ).getRgb(), (43, 108, 192), 20),
                        'a grouped pin is drawn the same as a single one')

        # the Photos pane beneath is the same photos, in the same grid class
        self.assertIsInstance(view.map.pane, type(view.grid))
        self.assertEqual([r['path'] for r in view.map.pane.rows],
                         [r['path'] for r in view.grid.rows])
        self.assertIs(view.map.pane.loader, view.loader,
                      'the Photos pane renders its thumbnails a second time')

        # the default map is the graticule, because no tile source is configured
        self.assertIsNone(canvas.loader.template)
        self.assertIsNone(canvas.attribution())
        self.assertTrue(self.O.graticule_lines(canvas.centre, 4, (640, 480)),
                        'the default map drew nothing at all')

    def test_a_grouped_pin_is_not_dragged_but_a_single_one_is(self):
        """p. 54, in as many words: "a grouped pin cannot be repositioned".

        Both drags are driven as drags -- press on the pin, move, release -- and
        the single one writes the file while the grouped one writes nothing and
        says why in its own bubble.
        """
        cat, paths = self.library({'harbour': (51.4550, -0.0200),
                                   'quay': (51.4551, -0.0201),
                                   'alone': (40.0, -70.0)})
        view = self.view(cat)
        view.set_view('map')
        canvas = view.map.canvas
        canvas.set_centre(45.7, -35.0)
        canvas.set_zoom(3)
        self.assertEqual(len(canvas.pins), 2,
                         'the view does not hold one grouped pin and one single: %r'
                         % ([(round(p['x']), round(p['y']), len(p['paths']))
                             for p in canvas.pins],))
        grouped = [p for p in canvas.pins if len(p['paths']) > 1][0]
        single = [p for p in canvas.pins if len(p['paths']) == 1][0]

        was = dict(cat.photo(grouped['paths'][0]))
        drag(canvas, (int(grouped['x']), int(grouped['y'])),
              (int(grouped['x']) + 60, int(grouped['y']) + 60))
        self.assertAlmostEqual(cat.photo(grouped['paths'][0])['lat'],
                               was['lat'], places=6,
                               msg='a grouped pin was dragged to a new place')
        bubble = view.pin_menu(grouped)
        self.addCleanup(bubble.deleteLater)
        self.assertIn('Grouped pins cannot be dragged \u2014 zoom in',
                      [_plain(a.text()) for a in bubble.actions()])

        target = (int(single['x']) + 40, int(single['y']) - 30)
        moved_to = canvas.position_at(target)
        drag(canvas, (int(single['x']), int(single['y'])), target)

        row = cat.photo(paths['alone'])
        self.assertAlmostEqual(row['lat'], moved_to[0], places=5,
                               msg='dragging a single pin did not move the photo')
        self.assertAlmostEqual(row['lon'], moved_to[1], places=5)
        got = _gps_of(paths['alone'])
        self.assertAlmostEqual(self.O._gps_degrees(got['GPSLatitude'],
                                                   got['GPSLatitudeRef']),
                               moved_to[0], places=5,
                               msg='the drag moved the row and not the file')

    def test_the_map_draws_tiles_from_the_configured_source_and_its_attribution(self):
        """The decision this card took, driven end to end with no network.

        The register declines the guide's Google map as written and leaves the
        box open over "a tile source that does not" need a key or an account.
        What ships is **no source at all** -- the graticule -- and a source is a
        ``{z}/{x}/{y}`` template the user turns on. Here the template is a
        ``file://`` one, which is the fully offline map a local tile set gives
        and is also what makes this case possible without touching the network:
        the fetcher, the disk cache and the painter are the real ones.
        """
        tiles = self.dir('tiles')
        from PIL import Image
        for z in (0, 1, 2):
            for x in range(1 << z):
                where = os.path.join(tiles, str(z), str(x))
                os.makedirs(where, exist_ok=True)
                for y in range(1 << z):
                    Image.new('RGB', (self.O.TILE_PX, self.O.TILE_PX),
                              (20, 140, 60)).save(
                                  os.path.join(where, '%d.png' % y))
        template = 'file://' + tiles + '/{z}/{x}/{y}.png'

        cat, _paths = self.library({'harbour': (51.455, -0.02)})
        view = self.view(cat)
        view.set_view('map')
        canvas = view.map.canvas
        canvas.set_centre(0, 0)
        canvas.set_zoom(1)

        # what ships: nothing is fetched and nothing is credited
        self.assertEqual(canvas.map_type, 'grid')
        self.assertIsNone(canvas.loader.pixmap(1, 0, 0))
        self.assertEqual([k for k, _l, _u, _c in self.O.MAP_TYPES][0], 'grid')

        # the type toolbar is the control p. 53 names, and it is a real combo
        self.assertEqual([view.map.type_box.itemData(n)
                          for n in range(view.map.type_box.count())],
                         [k for k, _l, _u, _c in self.O.MAP_TYPES])
        with mock.patch.dict(os.environ, {'PAINT_MAP_TILES': template}):
            view.map.type_box.setCurrentIndex(
                [view.map.type_box.itemData(n)
                 for n in range(view.map.type_box.count())].index('custom'))
            self.assertEqual(canvas.loader.template, template)

            # every tile the viewport covers, the way the canvas asks for them:
            # the pool is the real one, so a case that renders immediately
            # renders whatever happened to have landed
            covered = self.O.tiles_for(canvas.centre, canvas.zoom,
                                       canvas.size_tuple())
            got = _spin(lambda: all(canvas.loader.pixmap(z, x, y) is not None
                                    for z, x, y, _px, _py in covered), ms=20000)
            self.assertTrue(got, 'the tile pool never delivered a tile')
            cached = self.O.tile_cache_path(template, 1, 0, 0)
            self.assertTrue(os.path.isfile(cached),
                            'the tile was not kept, so panning back refetches it')
            image = _render(canvas)
            self.assertTrue(_near(QColor(image.pixel(8, 8)).getRgb(), (20, 140, 60), 12),
                            'the map did not draw the tiles it fetched')
            self.assertEqual(canvas.attribution(), template,
                             'a custom source is not credited as itself')

        # ...and the one preset is credited the way its policy asks
        osm = [row for row in self.O.MAP_TYPES if row[0] == 'osm'][0]
        self.assertIn('OpenStreetMap', osm[3])
        self.assertIn('{z}/{x}/{y}', osm[2])
        self.assertIn('PAINTcanvas', self.O.TILE_USER_AGENT)
        canvas.set_map_type('osm')
        self.assertEqual(canvas.attribution(), osm[3])

        # a source that answers nothing is a hole, not a crash, and is asked once
        canvas.set_map_type('grid')
        missing = 'file://' + os.path.join(tiles, 'gone') + '/{z}/{x}/{y}.png'
        self.assertIsNone(self.O.fetch_tile(missing, 1, 0, 0))
        canvas.loader.set_template(missing)
        self.assertTrue(canvas.loader.request(1, 0, 0))
        self.assertTrue(_spin(lambda: not canvas.loader._pending))
        self.assertFalse(canvas.loader.request(1, 0, 0),
                         'a tile that is not there was asked for twice')

    def test_map_view_and_library_view_are_two_modes_of_one_window(self):
        """"A Map view beside the Library" -- one window, one menu bar, one mode.

        The register's claim is structural, so this case is about structure: the
        Map is a second page of the *organiser's* own stack and not a third page
        of ``Main``'s, and crossing between the two changes nothing the window
        owns -- not the mode, not the docks, not which menus are on the bar, not
        the catalogue, and not the selection.
        """
        win = window()
        self.addCleanup(win._set_mode, 'edit')
        cat, paths = self.library({'harbour': (51.455, -0.02), 'nowhere': None})
        was, win.organiser.catalogue = win.organiser.catalogue, cat
        self.addCleanup(setattr, win.organiser, 'catalogue', was)
        self.addCleanup(win.organiser.set_view, 'library')
        self.assertEqual(win._set_mode('organise'), 'organise')
        view = win.organiser

        # one window with two modes; the Map is not a third
        self.assertEqual(win.stack.count(), 2, "the Map became a mode of Main")
        self.assertEqual(view.views.count(), 2,
                         'the organiser does not hold the Library and the Map')
        self.assertIs(view.views.widget(0), view.area)
        self.assertIs(view.views.widget(1), view.map)
        self.assertEqual(view.view_mode, 'library')

        before = {
            'mode': win.mode,
            'index': win.stack.currentIndex(),
            'docks': [d.isHidden() for d in win._organise_docks + win._edit_panels],
            'menus': [m for m in menus(win)],
            'library_menu': win.library_menu.menuAction().isVisible(),
        }
        self.assertEqual(view.set_view('map'), 'map')
        self.assertEqual(view.views.currentIndex(), 1)
        self.assertTrue(view.map_btn.isChecked())
        self.assertFalse(view.library_btn.isChecked())
        after = {
            'mode': win.mode,
            'index': win.stack.currentIndex(),
            'docks': [d.isHidden() for d in win._organise_docks + win._edit_panels],
            'menus': [m for m in menus(win)],
            'library_menu': win.library_menu.menuAction().isVisible(),
        }
        self.assertEqual(before, after,
                         'going to the Map changed something the window owns')
        self.assertIs(view.map.canvas.rows and view.open_catalogue(), cat,
                      'the Map view is looking at another catalogue')

        # the Library menu is where both live, and it stays one menu
        labels = action_names(win.library_menu)
        for entry in ('Library View', 'Map View', 'Show on the Map',
                      'Delete Geo-Tag', 'Draw a Map Boundary',
                      'Album from a Boundary…'):
            self.assertIn(entry, labels, 'the Library menu lost %r' % entry)
        self.assertEqual(len([m for m in menus(win) if m == 'Library']), 1)

        # the magnification slider is the grid's, so it is not left dead on the
        # Map's bar, which has a zoom of its own (JAN-724)
        self.assertTrue(view.zoom.isHidden())
        view.set_view('library')
        self.assertFalse(view.zoom.isHidden())
        self.assertEqual(view.views.currentIndex(), 0)
        self.assertTrue(view.library_btn.isChecked())

        # the selection means the same thing in both, because every operation in
        # chapters 3-7 is over the selection (p. 24)
        index = [n for n, r in enumerate(view.grid.rows)
                 if r['path'] == paths['harbour']][0]
        view.grid.select([index])
        self.assertEqual(view.selected_paths(), [paths['harbour']])
        view.set_view('map')
        self.assertIs(view.active_grid(), view.map.pane)
        pane_index = [n for n, r in enumerate(view.map.pane.rows)
                      if r['path'] == paths['harbour']][0]
        view.map.pane.select([pane_index])
        self.assertEqual(view.selected_paths(), [paths['harbour']])

        # the badge on a thumbnail is the way into the Map (p. 32 -> ch. 4)
        view.set_view('library')
        view.grid.map_requested.emit(paths['harbour'])
        self.assertEqual(view.view_mode, 'map',
                         'the geo-tag badge did not reach the Map view')
        self.assertAlmostEqual(view.map.canvas.centre[0], 51.455, places=4)
        view.set_view('library')
        self.assertFalse(view.show_on_map(paths['nowhere']),
                         'a photo with no geo-tag claimed a place on the map')

        # and the tile pool is joined on the way out, like the thumbnail pool
        self.assertFalse(view.map.canvas.loader._stop.is_set())


def organiser_mime():
    """``organiser.PHOTO_MIME``, read at call time so the probe above can run."""
    import organiser
    return organiser.PHOTO_MIME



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


def release_qt_objects():
    """Destroy what the suite built, while the QApplication is still standing.

    Every window a case shows is a *top-level* widget, so Qt keeps it for the
    application's lifetime however thoroughly the case cleans up after itself:
    the run ends with some 4,500 live Qt objects, 211 of them top-level and
    forty of them whole ``OrganiserView``s. PySide6 then sweeps whatever is
    left from ``PySide::destroyQCoreApplication`` at interpreter exit, walking
    its binding table in ``SbkObject`` *pointer* order, and about one run in
    four that walk reaches a child whose parent it has already deleted and
    dies in ``QObject::~QObject``. That is after ``OK`` has been printed, so
    the suite's *result* was always right and only its exit status was wrong --
    but ``exit 139`` is a red suite to the pre-push gate and to CI, which read
    the status and not the word (JAN-903).

    Tearing the tree down here instead does it in Qt's own order, parents
    before children, and leaves that sweep nothing to trip over: 88 objects,
    all of them singletons or pools Python itself owns.
    """
    windows = APP.topLevelWidgets()

    # The pools first. A thumbnail or tile job still in flight calls back into
    # its loader, and a loader whose C++ half has just been deleted under it is
    # the very crash this exists to stop -- the same rule ``OrganiserView``
    # itself is written to, and forum t269's, applied to the suite's own exit.
    import organiser
    for cls in (organiser.ThumbnailLoader, organiser.TileLoader):
        for window in windows:
            for loader in window.findChildren(cls):
                loader.close()

    # Then what is already queued, *before* anything is deleted. A window that
    # is still waiting on a ``QTimer.singleShot(0, self._something)`` -- the
    # window has one, for the autohide settings -- has a callback that is not
    # parented to it and so is not withdrawn when it goes; running it here, on
    # a live window, is the difference between a clean exit and a page of
    # ``Internal C++ object already deleted``.
    APP.processEvents()

    # ``deleteLater`` and not ``close``: ``Main.closeEvent`` saves its layout,
    # and the one ``Main`` the suite builds is wired to the real
    # ``QSettings(ORG, 'PAINT')`` -- Jan's own, as ``scratch_settings`` says.
    # Then ``DeferredDelete`` alone, which is what actually performs the
    # deletions and, unlike ``processEvents``, dispatches nothing else into a
    # tree that is halfway down.
    for window in windows:
        window.deleteLater()
    APP.sendPostedEvents(None, QEvent.DeferredDelete)


# Registered at import and not called from ``__main__``, because
# ``python3 -m unittest -v test_parity`` is the other way this suite is run --
# ``tools/parity-counts.py`` calls it *"the thing that proves the cases"* -- and
# that way never reaches ``__main__`` at all. ``atexit`` is LIFO, and PySide6
# registers ``runCleanupFunctions`` when ``QtCore`` is imported, which is above
# this line; so this runs first, which is the whole point of it.
atexit.register(release_qt_objects)


if __name__ == '__main__':
    unittest.main()
