#!/usr/bin/env python3
# just a... MOVIEeditor — a clean-room home-video editor in the spirit of Serif
# MoviePlus X6 (the final version of MoviePlus). A multi-track TIMELINE: drop video
# clips, photos, titles and music onto tracks, trim and split them, cross-fade
# between shots, add picture-in-picture + chroma key, then render to an MP4.
# Rendering is done by ffmpeg (shelled out); preview uses Qt Multimedia.
#
# Project files are plain JSON with a .movp extension. Part of the "just a..."
# CREATORsuite family (shares the ~/Documents|Pictures/just a... folders and the
# ~/.local/share/justapps/recents.json log the launcher reads).
import sys, os, json, time, math, shutil, subprocess, tempfile, uuid, hashlib

try:
    from PySide6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QToolBar, QFileDialog, QMessageBox,
        QLabel, QVBoxLayout, QHBoxLayout, QPushButton, QComboBox, QScrollArea,
        QDockWidget, QListWidget, QListWidgetItem, QLineEdit, QDialog, QFormLayout,
        QSpinBox, QDoubleSpinBox, QDialogButtonBox, QColorDialog, QMenu, QSlider,
        QStyle, QProgressDialog, QCheckBox, QTextEdit, QSizePolicy,
        QAbstractItemView, QToolButton, QGroupBox, QStackedWidget,
        QTableWidget, QTableWidgetItem, QHeaderView, QFrame, QSplitter, QTabBar)
    from PySide6.QtGui import (
        QAction, QIcon, QColor, QPainter, QPen, QBrush, QPixmap, QImage, QFont,
        QKeySequence, QActionGroup, QLinearGradient, QRadialGradient, QFontMetrics, QPolygonF,
        QCursor)
    from PySide6.QtCore import (
        Qt, QSize, QRect, QRectF, QPoint, QPointF, QSettings, QTimer, QThread,
        Signal, QUrl, QMarginsF, QObject, QEvent, QEasingCurve, QVariantAnimation)
    from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
    from PySide6.QtMultimediaWidgets import QVideoWidget
except ImportError:
    sys.stderr.write("just a... MOVIEeditor needs PySide6 (use your distro package, not pip):\n"
                     "    sudo pacman -S --needed pyside6\n")
    sys.exit(1)

APP = "just a... MOVIEeditor"
ORG = "justamovieeditor"
VERSION = "1.17-01"


# ===================================================================== font grouping
# FontManager-style grouping of the system fonts by broad style, shared with the rest
# of the just a... CREATORsuite (classifier copied verbatim from PAGEdesigner).
from PySide6.QtWidgets import QComboBox as _QComboBox
from PySide6.QtGui import QStandardItem as _QStandardItem
from PySide6.QtCore import Signal as _Signal
FONT_CATEGORY_ORDER = ['Sans serif', 'Serif', 'Slab serif', 'Display',
                       'Script', 'Handwriting', 'Monospace']


def font_category(name):
    """Classify a font family into a broad style group by its name (heuristic)."""
    n = (name or '').lower()
    def has(*ks): return any(k in n for k in ks)
    if has('mono', 'consol', 'courier', ' code', 'cousine', 'inconsolata', 'fira code', 'jetbrains', 'source code'):
        return 'Monospace'
    if has('script', 'brush', 'pacifico', 'lobster', 'dancing', 'satisfy', 'sacramento', 'allura',
           'alex brush', 'great vibes', 'tangerine', 'kaushan', 'cookie', 'parisienne', 'yellowtail',
           'pinyon', 'niconne', 'cursive', 'calligraph', 'vibes', 'pacific'):
        return 'Script'
    if has('hand', 'marker', 'permanent', 'indie', 'shadows into', 'gochi', 'patrick', 'architects',
           'reenie', 'nanum pen', 'just another', 'caveat', 'amatic', 'kalam', 'gloria', 'neucha'):
        return 'Handwriting'
    if has('slab', 'rockwell', 'zilla', 'josefin slab'):
        return 'Slab serif'
    if has('black', 'ultra', 'heavy', 'poster', 'display', 'titan', 'anton', 'bungee', 'bangers',
           'fredoka', 'righteous', 'alfa', 'abril', 'archivo black', 'bebas', 'oswald', 'passion',
           'staatliches', 'teko', 'fjalla', 'monoton', 'bowlby', 'creepster', 'faster', 'bowlby',
           'graduate', 'luckiest', 'bagel', 'bungee', 'rubik mono', 'squada', 'orbitron', 'press start'):
        return 'Display'
    if has('serif', 'times', 'georgia', 'garamond', ' roman', 'playfair', 'merriweather', 'lora',
           'pt serif', 'noto serif', 'crimson', 'cormorant', 'baskerville', 'eb garamond', 'vollkorn',
           'spectral', 'bitter', 'source serif', 'domine', 'frank ruhl', 'cardo', 'gentium', 'alegreya',
           'arvo', 'tinos', 'liberation serif'):
        return 'Serif'
    return 'Sans serif'


def group_fonts_by_style(families):
    """Return an OrderedDict {category: [families]} for the given font families,
    sorted within each group, categories in a fixed order, empty groups dropped."""
    import collections as _c
    cats = _c.OrderedDict((c, []) for c in FONT_CATEGORY_ORDER)
    for fam in families:
        cats[font_category(fam)].append(fam)
    return _c.OrderedDict((c, sorted(f, key=str.lower)) for c, f in cats.items() if f)


class GroupedFontCombo(_QComboBox):
    """A drop-in replacement for QFontComboBox that lists the system font families
    grouped by broad STYLE (Sans serif / Serif / Slab serif / Display / Script /
    Handwriting / Monospace), each under a disabled, non-selectable header. Every
    family item previews in its own typeface and carries the family string as its
    Qt.UserRole data. Emits familyChanged(str) when the selected family changes."""
    familyChanged = _Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build()
        self.currentIndexChanged.connect(self._on_index)

    def _build(self):
        from PySide6.QtGui import QFontDatabase, QFont, QBrush, QColor
        from PySide6.QtCore import Qt
        fams = [f for f in QFontDatabase.families() if not f.startswith('.')]
        model = self.model()
        for cat, group in group_fonts_by_style(fams).items():
            hdr = _QStandardItem(cat)
            hf = QFont(); hf.setBold(True); hf.setPointSize(8)
            hdr.setFont(hf)
            hdr.setForeground(QBrush(QColor('#888888')))
            hdr.setFlags(Qt.NoItemFlags)   # disabled + non-selectable header
            model.appendRow(hdr)
            for fam in group:
                it = _QStandardItem(fam)
                pf = QFont(fam); pf.setPointSize(11)
                it.setFont(pf)
                it.setData(fam, Qt.UserRole)
                model.appendRow(it)
        # start on the first real family, never on a header row
        for i in range(self.count()):
            if self.itemData(i, Qt.UserRole):
                self.setCurrentIndex(i)
                break

    def _on_index(self, idx):
        fam = self.currentFamily()
        if fam:
            self.familyChanged.emit(fam)

    def currentFamily(self):
        return self.currentData(Qt.UserRole) or self.currentText()

    def setCurrentFamily(self, fam):
        if not fam:
            return
        target = str(fam).lower()
        for i in range(self.count()):
            d = self.itemData(i, Qt.UserRole)
            if d and str(d).lower() == target:
                self.setCurrentIndex(i)
                return
        # fall back to an exact text match if no data item lines up
        i = self.findText(str(fam))
        if i >= 0:
            self.setCurrentIndex(i)
# =====================================================================
EXT = ".movp"
FMT = "justamovie1"
HERE = os.path.dirname(os.path.abspath(__file__))
BANNER_IMG = os.path.join(HERE, 'banner.png')
MANUAL = next((p for p in (os.path.join(HERE, 'manual.pdf'), os.path.join(HERE, 'manual.html')) if os.path.isfile(p)), os.path.join(HERE, 'manual.pdf'))
QUICKSTART = next((p for p in (os.path.join(HERE, 'quickstart.pdf'), os.path.join(HERE, 'quickstart.html')) if os.path.isfile(p)), os.path.join(HERE, 'quickstart.pdf'))


def open_external(target, is_file=False):
    """Open a URL or local file/folder in the user's default app.

    Qt's QDesktopServices.openUrl silently fails on some Wayland desktops
    (returns False, nothing happens), which left every link and 'open folder'
    button dead. xdg-open honours the user's defaults and works there, so we
    use it first and fall back to Qt only if it isn't available.

    A local .html page is a *preview of a website*, so it must open in a web
    BROWSER — not whatever happens to be registered for .html files (which can
    be an office suite or a browser the desktop can't keep open). We launch the
    default web browser directly for HTML; everything else uses xdg-open.

    The body is kept in step with the copy in webcreator.py / pagecreator.py:
    every app here installs as one standalone .py (install.sh copies the single
    file), so there is no shared module to import it from (JAN-196).
    """
    is_html = is_file and str(target).lower().endswith(('.html', '.htm'))
    try:
        if is_html:
            browser = None
            # Ask the desktop for its default browser, resolve its launcher.
            try:
                bid = subprocess.run(['xdg-settings', 'get', 'default-web-browser'],
                                     capture_output=True, text=True, timeout=5).stdout.strip()
            except Exception:
                bid = ''
            cmd = None
            if bid:
                for d in (os.path.expanduser('~/.local/share/applications'),
                          '/usr/share/applications', '/usr/local/share/applications'):
                    p = os.path.join(d, bid)
                    if os.path.exists(p):
                        for line in open(p, encoding='utf-8', errors='ignore'):
                            if line.startswith('Exec='):
                                exe = line[5:].split()[0]
                                if shutil.which(exe): cmd = exe
                                break
                        if cmd: break
            # Known-good fallbacks in preference order.
            if not cmd:
                for c in ('floorp', 'firefox', 'chromium', 'google-chrome-stable', 'brave'):
                    if shutil.which(c): cmd = c; break
            if cmd:
                subprocess.Popen([cmd, target],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
                return True
        opener = shutil.which('xdg-open')
        if opener:
            subprocess.Popen([opener, target],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            return True
    except Exception:
        pass
    try:
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        return QDesktopServices.openUrl(QUrl.fromLocalFile(target) if is_file else QUrl(target))
    except Exception:
        return False


def _bundled_tool(name):
    """A copy of ffmpeg/ffprobe shipped inside a PyInstaller bundle (Windows .exe),
    or beside the app, takes priority over whatever is on PATH."""
    bases = [getattr(sys, '_MEIPASS', None), HERE]
    for base in bases:
        if not base:
            continue
        for cand in (os.path.join(base, name), os.path.join(base, name + '.exe')):
            if os.path.isfile(cand):
                return cand
    return None


FFMPEG = _bundled_tool('ffmpeg') or shutil.which('ffmpeg')
FFPROBE = _bundled_tool('ffprobe') or shutil.which('ffprobe')

VIDEO_EXT = {'.mp4', '.mov', '.avi', '.mkv', '.webm', '.wmv', '.m4v', '.mpg', '.mpeg', '.flv', '.3gp'}
IMAGE_EXT = {'.png', '.jpg', '.jpeg', '.bmp', '.gif', '.webp', '.tif', '.tiff'}
AUDIO_EXT = {'.mp3', '.wav', '.aac', '.m4a', '.ogg', '.flac', '.wma'}

# xfade transition name -> friendly label
TRANSITIONS = [
    ('none', 'Cut (none)'), ('fade', 'Dissolve'), ('fadeblack', 'Fade through black'),
    ('fadewhite', 'Fade through white'), ('wipeleft', 'Wipe left'), ('wiperight', 'Wipe right'),
    ('wipeup', 'Wipe up'), ('wipedown', 'Wipe down'), ('slideleft', 'Slide left'),
    ('slideright', 'Slide right'), ('dissolve', 'Grainy dissolve'), ('circleopen', 'Circle open'),
    ('circleclose', 'Circle close'), ('radial', 'Clock wipe'), ('pixelize', 'Pixelate'),
    ('smoothleft', 'Smooth left'),
]

DEFAULT_IMAGE_DUR = 4.0
DEFAULT_TITLE_DUR = 4.0

# video-effect presets -> an ffmpeg filter fragment (MoviePlus "2D/3D filter effects")
EFFECTS = [
    ('none', 'None', ''),
    ('bw', 'Black & white', 'hue=s=0'),
    ('sepia', 'Sepia', 'colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131'),
    ('vignette', 'Vignette', 'vignette=PI/4'),
    ('blur', 'Soft focus', 'gblur=sigma=8'),
    ('sharpen', 'Sharpen', 'unsharp=5:5:1.0'),
    ('oldfilm', 'Old film', 'curves=vintage,noise=alls=12:allf=t'),
    ('warm', 'Warm', 'colorbalance=rm=.15:ym=.1'),
    ('cool', 'Cool', 'colorbalance=bm=.15:gm=.05'),
    ('negative', 'Negative', 'negate'),
    ('mirror', 'Mirror', 'hflip'),
]
EFFECT_LABELS = [(k, lbl) for k, lbl, _ in EFFECTS]
EFFECT_FRAG = {k: frag for k, _, frag in EFFECTS}

# ---- parametric colour-correction effects (stackable) -------------------------
# Each entry in clip['effects'] is {'type': <name>, ...params}. fx_fragment() turns
# one entry into a single ffmpeg filter fragment (may itself contain commas). All
# numeric params are coerced + clamped; string params come from fixed allowlists, so
# nothing from a project file can inject a shell/filter metacharacter.
CURVES_PRESETS = ('color_negative', 'cross_process', 'darker', 'increase_contrast',
                  'lighter', 'linear_contrast', 'medium_contrast', 'negative',
                  'strong_contrast', 'vintage')
# a permissive "points" grammar: digits, dot, slash and spaces only
_POINTS_OK = set('0123456789./ ')
# parametric types exposed in the UI: (key, label)
PARAM_EFFECTS = [('levels', 'Levels'), ('curves', 'Curves'),
                 ('channelmix', 'Channel mixer'), ('temperature', 'White balance'),
                 # X6 Lighting + Colour + correction adjustments
                 ('exposure', 'Exposure'), ('shadhigh', 'Shadows / Highlights'),
                 ('clarity', 'Clarity'), ('vibrance', 'Vibrance'),
                 ('denoise', 'Noise reduction'), ('stabilize', 'Stabilize')]
PARAM_TYPES = {k for k, _ in PARAM_EFFECTS}


def _num(entry, key, default, lo, hi):
    """Pull a numeric param, coerce to float, clamp to [lo,hi]; junk -> default."""
    try:
        v = float(entry.get(key, default))
    except (TypeError, ValueError):
        v = float(default)
    if v != v:            # NaN
        v = float(default)
    return max(lo, min(hi, v))


def _fx_levels(e):
    ib = _num(e, 'in_black', 0.0, 0.0, 1.0); iw = _num(e, 'in_white', 1.0, 0.0, 1.0)
    ob = _num(e, 'out_black', 0.0, 0.0, 1.0); ow = _num(e, 'out_white', 1.0, 0.0, 1.0)
    g = _num(e, 'gamma', 1.0, 0.1, 10.0)
    if iw <= ib:
        iw = min(1.0, ib + 0.001)
    parts = []
    if ib != 0.0 or iw != 1.0 or ob != 0.0 or ow != 1.0:
        parts.append(f"colorlevels=rimin={ib:.4f}:gimin={ib:.4f}:bimin={ib:.4f}"
                     f":rimax={iw:.4f}:gimax={iw:.4f}:bimax={iw:.4f}"
                     f":romin={ob:.4f}:gomin={ob:.4f}:bomin={ob:.4f}"
                     f":romax={ow:.4f}:gomax={ow:.4f}:bomax={ow:.4f}")
    if abs(g - 1.0) > 1e-6:
        parts.append(f"eq=gamma={g:.4f}")
    return ','.join(parts)


def _fx_curves(e):
    pts = e.get('all') or e.get('points')
    if pts:
        pts = str(pts)
        if pts and set(pts) <= _POINTS_OK:
            return f"curves=all='{pts.strip()}'"
        return ''                                   # reject injection attempts
    pre = e.get('preset')
    if pre in CURVES_PRESETS:
        return f"curves=preset={pre}"
    return ''


def _fx_channelmix(e):
    keys = ('rr', 'rg', 'rb', 'gr', 'gg', 'gb', 'br', 'bg', 'bb')
    defaults = {'rr': 1, 'gg': 1, 'bb': 1}
    vals = {k: _num(e, k, defaults.get(k, 0.0), -2.0, 2.0) for k in keys}
    if all(abs(vals[k] - defaults.get(k, 0.0)) < 1e-6 for k in keys):
        return ''                                   # identity -> no-op
    return "colorchannelmixer=" + ':'.join(f"{k}={vals[k]:.4f}" for k in keys)


def _fx_temperature(e):
    k = _num(e, 'kelvin', 6500.0, 1000.0, 40000.0)
    mix = _num(e, 'mix', 1.0, 0.0, 1.0)
    parts = []
    if abs(k - 6500.0) > 0.5:
        parts.append(f"colortemperature=temperature={int(round(k))}:mix={mix:.3f}")
    tint = _num(e, 'tint', 0.0, -1.0, 1.0)
    if abs(tint) > 1e-6:                            # green/magenta via colorbalance
        parts.append(f"colorbalance=gm={tint:.4f}")
    return ','.join(parts)


# ---- X6 "Lighting" adjustments -----------------------------------------------
# Exposure stop-style brightness, Shadows/Highlights tonal lift, and Clarity
# (large-radius local-contrast). All degenerate values -> '' so they're no-ops.
def _fx_exposure(e):
    # exposure in stops; map to a gain via colorlevels (romax scales the output range)
    stops = _num(e, 'stops', 0.0, -4.0, 4.0)
    if abs(stops) < 1e-6:
        return ''
    gain = 2.0 ** stops                              # +1 stop = ×2 linear brightness
    # drive output-white down (<1) to darken, up via romax>1 is clamped, so brighten
    # by lowering the input-white ceiling instead (rimax = 1/gain) — keeps 0..1 range.
    if gain >= 1.0:
        rim = max(0.05, min(1.0, 1.0 / gain))
        return (f"colorlevels=rimax={rim:.4f}:gimax={rim:.4f}:bimax={rim:.4f}")
    rom = max(0.0, min(1.0, gain))
    return (f"colorlevels=romax={rom:.4f}:gomax={rom:.4f}:bomax={rom:.4f}")


def _fx_shadhigh(e):
    # shadows +/- lift dark tones, highlights +/- lift light tones (range -1..1).
    sh = _num(e, 'shadows', 0.0, -1.0, 1.0)
    hi = _num(e, 'highlights', 0.0, -1.0, 1.0)
    if abs(sh) < 1e-6 and abs(hi) < 1e-6:
        return ''
    # a 3-point curve: lift/lower the low knee (0.25) and high knee (0.75).
    lo = max(0.0, min(1.0, 0.25 + sh * 0.25))
    hiv = max(0.0, min(1.0, 0.75 + hi * 0.25))
    return f"curves=all='0/0 0.25/{lo:.4f} 0.75/{hiv:.4f} 1/1'"


def _fx_clarity(e):
    # Clarity = large-radius local-contrast via unsharp (luma only). 0 = no-op.
    amt = _num(e, 'amount', 0.0, -1.0, 2.0)
    if abs(amt) < 1e-6:
        return ''
    return f"unsharp=luma_msize_x=9:luma_msize_y=9:luma_amount={amt:.3f}"


def _fx_vibrance(e):
    # Vibrance boosts less-saturated colours more than already-saturated ones.
    intensity = _num(e, 'intensity', 0.0, -2.0, 2.0)
    if abs(intensity) < 1e-6:
        return ''
    return f"vibrance=intensity={intensity:.3f}"


def _fx_denoise(e):
    # Noise reduction via hqdn3d (luma/chroma spatial + temporal strengths).
    ls = _num(e, 'luma', 4.0, 0.0, 30.0)
    cs = _num(e, 'chroma', 3.0, 0.0, 30.0)
    if ls < 1e-6 and cs < 1e-6:
        return ''
    return f"hqdn3d={ls:.2f}:{cs:.2f}:{ls*1.5:.2f}:{cs*1.5:.2f}"


# NB: 'stabilize' is NOT in FX_BUILDERS — vidstab needs a two-pass pre-analysis
# (see RenderWorker._stabilize_input), so it's handled upstream in _norm_segment.
FX_BUILDERS = {'levels': _fx_levels, 'curves': _fx_curves,
               'channelmix': _fx_channelmix, 'temperature': _fx_temperature,
               'exposure': _fx_exposure, 'shadhigh': _fx_shadhigh,
               'clarity': _fx_clarity, 'vibrance': _fx_vibrance,
               'denoise': _fx_denoise}


def fx_fragment(entry):
    """Pure: one effect entry -> an ffmpeg filter fragment ('' if degenerate/unknown).

    Handles both the parametric colour-correction types (FX_BUILDERS) and the legacy
    one-shot presets (EFFECT_FRAG), so an effects list can mix the two freely."""
    if not isinstance(entry, dict):
        return ''
    if entry.get('mute'):                           # X6 per-adjustment mute toggle
        return ''
    t = entry.get('type', 'none')
    if t == 'stabilize':                            # two-pass, handled in _norm_segment
        return ''
    b = FX_BUILDERS.get(t)
    if b:
        try:
            return b(entry) or ''
        except Exception:
            return ''
    return EFFECT_FRAG.get(t, '')                   # preset by name (sepia, bw, …)


def clip_effects(clip):
    """Return the clip's effect stack as a list of entries, synthesising a 1-item list
    from a legacy scalar clip['effect'] when 'effects' is absent (back-compat)."""
    fx = clip.get('effects')
    if isinstance(fx, list):
        return [e for e in fx if isinstance(e, dict)]
    legacy = clip.get('effect', 'none')
    if legacy and legacy != 'none':
        return [{'type': legacy}]
    return []


def atempo_chain(speed):
    """ffmpeg atempo accepts 0.5–2.0 per stage; chain stages for larger factors."""
    speed = max(0.1, min(100.0, float(speed)))
    stages = []
    s = speed
    while s > 2.0:
        stages.append(2.0); s /= 2.0
    while s < 0.5:
        stages.append(0.5); s /= 0.5
    stages.append(s)
    return ','.join(f'atempo={x:.4f}' for x in stages)


# ---- parametric audio effects (stackable) ------------------------------------
# Each entry in clip['audio_fx'] is {'type': <name>, ...params}. afx_fragment()
# turns one entry into a single ffmpeg audio-filter fragment ('' if degenerate).
# All params are numeric-only: coerced + clamped via _num(), so nothing from a
# project file can inject a shell/filter metacharacter. Fragments are appended to
# the clip's audio chain AFTER volume/pan/fades, BEFORE the final amix.

def _afx_bass(e):
    g = _num(e, 'gain_db', 0.0, -30.0, 30.0)
    return f"bass=g={g:.2f}" if abs(g) > 1e-6 else ''


def _afx_treble(e):
    g = _num(e, 'gain_db', 0.0, -30.0, 30.0)
    return f"treble=g={g:.2f}" if abs(g) > 1e-6 else ''


def _afx_highpass(e):
    f = _num(e, 'freq', 80.0, 1.0, 24000.0)
    return f"highpass=f={f:.1f}"


def _afx_lowpass(e):
    f = _num(e, 'freq', 8000.0, 1.0, 24000.0)
    return f"lowpass=f={f:.1f}"


def _afx_echo(e):
    delay = _num(e, 'delay_ms', 500.0, 1.0, 5000.0)
    decay = _num(e, 'decay', 0.5, 0.0, 0.9)
    return f"aecho=0.8:0.9:{delay:.1f}:{decay:.3f}"


def _afx_compress(e):
    thr = _num(e, 'threshold', 0.125, 0.0, 1.0)   # linear amplitude, acompressor range
    if thr <= 0:
        thr = 0.001
    ratio = _num(e, 'ratio', 2.0, 1.0, 20.0)
    return f"acompressor=threshold={thr:.4f}:ratio={ratio:.2f}"


def _afx_equalizer(e):
    f = _num(e, 'freq', 1000.0, 1.0, 24000.0)
    w = _num(e, 'width', 200.0, 1.0, 24000.0)
    g = _num(e, 'gain_db', 0.0, -30.0, 30.0)
    if abs(g) < 1e-6:
        return ''
    return f"equalizer=f={f:.1f}:t=o:w={w:.1f}:g={g:.2f}"


def _afx_tempo(e):
    # optional: speed up / slow down without resampling-pitch tricks (atempo chain)
    sp = _num(e, 'tempo', 1.0, 0.5, 2.0)
    if abs(sp - 1.0) < 1e-6:
        return ''
    return atempo_chain(sp)


AFX_BUILDERS = {'bass': _afx_bass, 'treble': _afx_treble,
                'highpass': _afx_highpass, 'lowpass': _afx_lowpass,
                'echo': _afx_echo, 'compress': _afx_compress,
                'equalizer': _afx_equalizer, 'tempo': _afx_tempo}

# audio-fx types exposed in the UI: (key, label)
AUDIO_FX = [('bass', 'Bass'), ('treble', 'Treble'), ('highpass', 'High-pass'),
            ('lowpass', 'Low-pass'), ('echo', 'Reverb / echo'),
            ('compress', 'Compressor'), ('equalizer', 'Equaliser'),
            ('tempo', 'Tempo')]
AUDIO_FX_LBL = dict(AUDIO_FX)


def afx_fragment(entry):
    """Pure: one audio-effect entry -> an ffmpeg audio-filter fragment ('' if junk)."""
    if not isinstance(entry, dict):
        return ''
    b = AFX_BUILDERS.get(entry.get('type'))
    if not b:
        return ''
    try:
        return b(entry) or ''
    except Exception:
        return ''


def clip_audio_fx(clip):
    """Concat a clip's audio-effect stack into one comma-joined fragment ('' if none).
    Back-compat: a clip with no 'audio_fx' (legacy projects) -> ''."""
    fx = clip.get('audio_fx')
    if not isinstance(fx, list):
        return ''
    frags = [afx_fragment(e) for e in fx]
    return ','.join(f for f in frags if f)


# ---- auto-ducking (sidechain compression) ------------------------------------
# project['ducking'] = {'enabled': bool, 'key_track': <track id>, 'amount_db', 'threshold'}.
# When enabled, every audio label NOT from the key (narration) track is compressed,
# keyed by a copy of the mixed narration, so music sits under the voice. OFF by
# default; a project with no 'ducking' (or enabled False) mixes exactly as before.
def ducking_cfg(proj):
    d = proj.get('ducking')
    if not isinstance(d, dict) or not d.get('enabled'):
        return None
    return d


def ducking_filtergraph(key_labels, other_labels, cfg, out='[aout]'):
    """Build the sidechaincompress-based mix fragment list (list of graph strings).

    key_labels   = audio stream labels on the narration/key track (e.g. ['[a0]'])
    other_labels = all the other audio labels (music, fx, …) to be ducked
    Returns a list of graph lines whose final output is `out`. If there is no key
    or nothing to duck, returns None so the caller falls back to a plain amix."""
    if not key_labels or not other_labels:
        return None
    thr = max(0.0, min(1.0, float(cfg.get('threshold', 0.05) or 0.05))) or 0.001
    amt = max(1.0, min(1.0 + abs(float(cfg.get('amount_db', 12) or 12)) / 2.0, 20.0))  # dB -> ratio-ish
    lines = []
    # 1) mix the narration into one key stream (reused as both sidechain + final voice)
    if len(key_labels) > 1:
        lines.append(''.join(key_labels) +
                     f"amix=inputs={len(key_labels)}:dropout_transition=0:normalize=0[key]")
        key = '[key]'
    else:
        lines.append(f"{key_labels[0]}anull[key]")
        key = '[key]'
    lines.append(f"{key}asplit=2[keymix][keysc]")
    # 2) mix all the duckable (music/fx) streams into one bed
    if len(other_labels) > 1:
        lines.append(''.join(other_labels) +
                     f"amix=inputs={len(other_labels)}:dropout_transition=0:normalize=0[bed]")
    else:
        lines.append(f"{other_labels[0]}anull[bed]")
    # 3) compress the bed, keyed by the narration sidechain
    lines.append(f"[bed][keysc]sidechaincompress=threshold={thr:.4f}:ratio={amt:.2f}"
                 f":attack=20:release=250[ducked]")
    # 4) mix the (now-ducked) bed back with the narration
    lines.append(f"[keymix][ducked]amix=inputs=2:dropout_transition=0:normalize=0{out}")
    return lines


# ---- audio buses / mixer ------------------------------------------------------
# proj['buses'] = [{'id','name','gain','pan','afx':[...]}] — a Master Bus is implicit.
# Each track carries track['target_bus'] = a bus id (or None/'' = straight to master).
# On export, clip audio labels are grouped by their track's target bus, the bus's
# gain/pan/afx chain is applied, then every bus (and un-routed label) is mixed to the
# master. OFF by default: a project with no buses mixes exactly as before.
def project_buses(proj):
    b = proj.get('buses')
    return [x for x in b if isinstance(x, dict) and x.get('id')] if isinstance(b, list) else []


def bus_mix_filtergraph(labels, label_bus, buses, out='[aout]'):
    """Group audio labels by target bus, apply each bus's gain/pan/afx, mix buses →
    master. labels = per-clip stream labels; label_bus = parallel list of each label's
    target-bus id (None = master direct). Returns a list of graph lines ending in `out`,
    or None when there are no buses to apply (caller falls back to a plain amix)."""
    if not buses or not labels:
        return None
    bus_by_id = {b['id']: b for b in buses}
    groups = {}            # bus id (or '' for master-direct) -> [labels]
    for lbl, bid in zip(labels, label_bus):
        key = bid if bid in bus_by_id else ''
        groups.setdefault(key, []).append(lbl)
    lines = []
    master_inputs = []
    bi = 0
    for key, labs in groups.items():
        if key == '':
            master_inputs.extend(labs)          # un-routed: straight to master
            continue
        bus = bus_by_id[key]
        bl = f'[bus{bi}]'; bi += 1
        if len(labs) > 1:
            lines.append(''.join(labs) +
                         f"amix=inputs={len(labs)}:dropout_transition=0:normalize=0{bl}")
        else:
            lines.append(f"{labs[0]}anull{bl}")
        chain = ''
        gain = max(0.0, min(8.0, float(bus.get('gain', 1.0) or 1.0)))
        if abs(gain - 1.0) > 1e-6:
            chain += f",volume={gain:.3f}"
        pan = max(-1.0, min(1.0, float(bus.get('pan', 0.0) or 0.0)))
        if abs(pan) > 1e-6:
            l = max(0.0, 1 - max(0, pan)); r = max(0.0, 1 + min(0, pan))
            chain += f",pan=stereo|c0={l:.3f}*c0|c1={r:.3f}*c1"
        for e in (bus.get('afx') or []):
            frag = afx_fragment(e)
            if frag:
                chain += ',' + frag
        if chain:
            fb = f'[busf{bi}]'
            lines.append(f"{bl}{chain.lstrip(',')}{fb}")
            master_inputs.append(fb)
        else:
            master_inputs.append(bl)
    if len(master_inputs) > 1:
        lines.append(''.join(master_inputs) +
                     f"amix=inputs={len(master_inputs)}:dropout_transition=0:normalize=0{out}")
    else:
        lines.append(f"{master_inputs[0]}anull{out}")
    return lines


# overlay blend modes (MoviePlus "Blend Modes")
BLEND_MODES = ['normal', 'multiply', 'screen', 'overlay', 'darken', 'lighten',
               'addition', 'difference', 'hardlight', 'softlight']
# title animations
TEXT_ANIMS = [('none', 'None'), ('fade', 'Fade in & out'), ('slideL', 'Slide in from left'),
              ('slideR', 'Slide in from right'), ('slideU', 'Rise up'),
              ('typewriter', 'Typewriter (reveal)'), ('zoom', 'Zoom in'),
              ('bounce', 'Bounce in'), ('pop', 'Pop in')]
# separate in / out halves: 'none' = no entrance/exit beyond what 'anim' gives.
# Keys reuse the TEXT_ANIMS vocabulary; _drawtext_vf blends anim_in over the first half
# and anim_out over the last half when either is set (otherwise it falls back to 'anim').
TEXT_ANIMS_IN = [('none', 'None'), ('fade', 'Fade in'), ('slideL', 'Slide from left'),
                 ('slideR', 'Slide from right'), ('slideU', 'Rise up'),
                 ('typewriter', 'Typewriter'), ('zoom', 'Zoom in'), ('bounce', 'Bounce in'),
                 ('pop', 'Pop in')]
TEXT_ANIMS_OUT = [('none', 'None'), ('fade', 'Fade out'), ('slideL', 'Slide out left'),
                  ('slideR', 'Slide out right'), ('slideU', 'Fly up'), ('zoom', 'Zoom out'),
                  ('pop', 'Pop out')]
# rolling / crawling credits (title scroll modes)
SCROLL_MODES = [('none', 'None (static)'), ('roll', 'Roll (bottom → top credits)'),
                ('crawl', 'Crawl (right → left)')]

# Named title looks: one click sets font/size/colour/outline/box/alignment on a text
# dict. Only the listed keys are applied (so a preset won't clobber content/anim/scroll).
TITLE_STYLES = [
    ('bold_white', 'Bold White',
     {'font': 'Noto Sans', 'size': 80, 'color': '#ffffff', 'bg': '#000000', 'bold': True,
      'italic': False, 'outline': 0, 'box': False, 'x': 'center', 'y': 'center'}),
    ('lower_third', 'Lower Third',
     {'font': 'Noto Sans', 'size': 48, 'color': '#ffffff', 'bg': '#000000', 'bold': True,
      'italic': False, 'outline': 0, 'box': True, 'x': 'left', 'y': 'bottom'}),
    ('outline_pop', 'Outline Pop',
     {'font': 'Noto Sans', 'size': 96, 'color': '#ffde00', 'bg': '#000000', 'bold': True,
      'italic': False, 'outline': 6, 'box': False, 'x': 'center', 'y': 'center'}),
    ('subtitle', 'Subtitle',
     {'font': 'Noto Sans', 'size': 40, 'color': '#ffffff', 'bg': '#000000', 'bold': False,
      'italic': False, 'outline': 2, 'box': False, 'x': 'center', 'y': 'bottom'}),
    ('cinematic', 'Cinematic',
     {'font': 'Noto Serif', 'size': 64, 'color': '#f2e9d8', 'bg': '#000000', 'bold': False,
      'italic': True, 'outline': 0, 'box': False, 'x': 'center', 'y': 'center'}),
]


def apply_title_style(text, key):
    """Apply the named TITLE_STYLES preset to a text dict (in place) and return it.
    Unknown key → unchanged. Content / anim / scroll are deliberately left alone."""
    spec = next((s for k, _l, s in TITLE_STYLES if k == key), None)
    if spec:
        text.update(spec)
    return text


# ----------------------------------------------------------------- CG (generated) clips
# A generated clip is kind == 'color' carrying an optional c['cg'] descriptor. No 'cg'
# (or cg.type == 'solid') => a plain solid colour, exactly as before (back-compat).
#   {'type':'solid',    'color':'#rrggbb'}
#   {'type':'gradient', 'color':'#..', 'color2':'#..', 'angle':deg, 'radial':bool}
#   {'type':'shape', 'shape':'rect|ellipse|triangle|arrow|star',
#                    'fill':'#..', 'bg':'#..'|None (None => transparent), 'margin':0..0.45}
CG_SHAPES = [('rect', 'Rectangle'), ('ellipse', 'Ellipse'), ('triangle', 'Triangle'),
             ('arrow', 'Arrow'), ('star', 'Star')]
CG_TYPES = [('solid', 'Solid colour'), ('gradient', 'Gradient'), ('shape', 'Shape')]
MASK_KINDS = [('shape', 'Shape (rect / ellipse)'), ('gradient', 'Linear gradient wipe'),
              ('luma', 'Luma (clip brightness)')]


def render_cg_frame(cg, W, H):
    """Paint a generated-clip frame (solid / gradient / shape) to a QImage of size W×H.
    Pure + GUI-free (needs a QApplication/QGuiApplication for QImage, but no widgets).
    Shapes use an ARGB image so a None/transparent background stays alpha 0 for overlays;
    solid/gradient fill the whole frame opaque. 'cg' may be a bare '#rrggbb' or None
    (treated as a solid of that colour / the default)."""
    W, H = max(1, int(W)), max(1, int(H))
    if cg is None or isinstance(cg, str):
        cg = {'type': 'solid', 'color': cg or '#3366cc'}
    typ = cg.get('type', 'solid')
    if typ == 'shape':
        img = QImage(W, H, QImage.Format_ARGB32)
        bg = cg.get('bg')
        img.fill(QColor(bg) if bg else QColor(0, 0, 0, 0))
    else:
        img = QImage(W, H, QImage.Format_RGB32)
        img.fill(QColor('#000000'))
    p = QPainter(img)
    try:
        p.setRenderHint(QPainter.Antialiasing, True)
        if typ == 'gradient':
            c1 = QColor(cg.get('color', '#3366cc')); c2 = QColor(cg.get('color2', '#101830'))
            if cg.get('radial'):
                g = QRadialGradient(W / 2.0, H / 2.0, max(W, H) / 2.0)
                g.setColorAt(0.0, c1); g.setColorAt(1.0, c2)
            else:
                ang = math.radians(float(cg.get('angle', 0)))
                dx, dy = math.cos(ang), math.sin(ang)
                # project the frame onto the gradient axis so the ramp spans edge→edge
                cx, cy = W / 2.0, H / 2.0
                g = QLinearGradient(cx - dx * (abs(dx) * W + abs(dy) * H) / 2.0,
                                    cy - dy * (abs(dx) * W + abs(dy) * H) / 2.0,
                                    cx + dx * (abs(dx) * W + abs(dy) * H) / 2.0,
                                    cy + dy * (abs(dx) * W + abs(dy) * H) / 2.0)
                g.setColorAt(0.0, c1); g.setColorAt(1.0, c2)
            p.fillRect(0, 0, W, H, QBrush(g))
        elif typ == 'shape':
            fill = QColor(cg.get('fill', '#ffcc00'))
            p.setPen(Qt.NoPen); p.setBrush(QBrush(fill))
            m = max(0.0, min(0.45, float(cg.get('margin', 0.12))))
            x0, y0 = W * m, H * m
            w, h = W * (1 - 2 * m), H * (1 - 2 * m)
            shape = cg.get('shape', 'rect')
            if shape == 'rect':
                p.drawRect(QRectF(x0, y0, w, h))
            elif shape == 'ellipse':
                p.drawEllipse(QRectF(x0, y0, w, h))
            elif shape == 'triangle':
                p.drawPolygon(QPolygonF([QPointF(x0 + w / 2, y0), QPointF(x0 + w, y0 + h),
                                         QPointF(x0, y0 + h)]))
            elif shape == 'arrow':
                cy = y0 + h / 2
                p.drawPolygon(QPolygonF([
                    QPointF(x0, cy - h * 0.18), QPointF(x0 + w * 0.6, cy - h * 0.18),
                    QPointF(x0 + w * 0.6, y0), QPointF(x0 + w, cy),
                    QPointF(x0 + w * 0.6, y0 + h), QPointF(x0 + w * 0.6, cy + h * 0.18),
                    QPointF(x0, cy + h * 0.18)]))
            elif shape == 'star':
                cx, cy = x0 + w / 2, y0 + h / 2
                ro, ri = min(w, h) / 2, min(w, h) / 4.6
                pts = []
                for i in range(10):
                    r = ro if i % 2 == 0 else ri
                    a = -math.pi / 2 + i * math.pi / 5
                    pts.append(QPointF(cx + r * math.cos(a), cy + r * math.sin(a)))
                p.drawPolygon(QPolygonF(pts))
        else:  # solid
            p.fillRect(0, 0, W, H, QColor(cg.get('color', '#3366cc')))
    finally:
        p.end()
    return img


def render_mask_frame(mask, W, H):
    """Paint a clip reveal-mask to a greyscale QImage of size W×H: white = revealed
    (opaque), black = hidden (transparent), with a feathered edge. Pure + GUI-free
    (needs a QApplication for QImage, no widgets). 'mask' is a dict:
      shape    — {'kind':'shape','shape':'rect'|'ellipse','x','y','w','h','feather'}
      gradient — {'kind':'gradient','angle','feather'}  (white→black wipe across the angle)
    All geometry is in 0..1 fractions of the frame; feather is 0..0.5 (soft-edge width).
    (A 'luma' mask carries no image — it reuses the clip's own luminance in _overlays.)"""
    W, H = max(1, int(W)), max(1, int(H))
    img = QImage(W, H, QImage.Format_RGB32)
    img.fill(QColor('#000000'))
    if not isinstance(mask, dict):
        return img
    kind = mask.get('kind', 'shape')
    p = QPainter(img)
    try:
        p.setRenderHint(QPainter.Antialiasing, True)
        feather = max(0.0, min(0.5, float(mask.get('feather', 0.08))))
        if kind == 'gradient':
            # white→black ramp across the given angle; feather controls the soft span:
            # 0 → a hard 50/50 wipe, 0.5 → a full edge-to-edge gradient.
            ang = math.radians(float(mask.get('angle', 0)))
            dx, dy = math.cos(ang), math.sin(ang)
            cx, cy = W / 2.0, H / 2.0
            span = (abs(dx) * W + abs(dy) * H)
            g = QLinearGradient(cx - dx * span / 2.0, cy - dy * span / 2.0,
                                cx + dx * span / 2.0, cy + dy * span / 2.0)
            soft = max(0.001, min(0.5, feather if feather > 0 else 0.001))
            g.setColorAt(max(0.0, 0.5 - soft), QColor('#ffffff'))
            g.setColorAt(min(1.0, 0.5 + soft), QColor('#000000'))
            p.fillRect(0, 0, W, H, QBrush(g))
        else:   # shape: a feathered white rect/ellipse on black
            x = float(mask.get('x', 0.25)); y = float(mask.get('y', 0.25))
            w = float(mask.get('w', 0.5)); h = float(mask.get('h', 0.5))
            x0, y0, rw, rh = x * W, y * H, max(1.0, w * W), max(1.0, h * H)
            cx, cy = x0 + rw / 2.0, y0 + rh / 2.0
            fpx = feather * min(W, H)   # feather width in pixels
            shape = mask.get('shape', 'rect')
            p.setPen(Qt.NoPen)
            if fpx <= 0.5:
                p.setBrush(QColor('#ffffff'))
                (p.drawEllipse if shape == 'ellipse' else p.drawRect)(QRectF(x0, y0, rw, rh))
            elif shape == 'ellipse':
                # concentric white→black radial ramp: 1 at the core edge, 0 at +feather.
                rx, ry = rw / 2.0, rh / 2.0
                g = QRadialGradient(QPointF(cx, cy), max(rx, ry) + fpx)
                core = max(0.0, (max(rx, ry) - fpx)) / (max(rx, ry) + fpx)
                g.setColorAt(0.0, QColor('#ffffff'))
                g.setColorAt(max(0.0, min(0.999, core)), QColor('#ffffff'))
                edge = (max(rx, ry)) / (max(rx, ry) + fpx)
                g.setColorAt(max(core, min(1.0, edge)), QColor(128, 128, 128))
                g.setColorAt(1.0, QColor('#000000'))
                # scale the circular gradient to the ellipse aspect
                p.save(); p.translate(cx, cy)
                if rx >= ry and ry > 0:
                    p.scale(1.0, ry / rx)
                elif ry > rx and rx > 0:
                    p.scale(rx / ry, 1.0)
                p.translate(-cx, -cy)
                p.fillRect(0, 0, W, H, QBrush(g)); p.restore()
            else:   # rect: solid white core + a feather ramp painted on each edge
                ix0, iy0 = x0 + fpx, y0 + fpx
                iw, ih = max(0.0, rw - 2 * fpx), max(0.0, rh - 2 * fpx)
                p.setBrush(QColor('#ffffff')); p.drawRect(QRectF(ix0, iy0, iw, ih))
                def ramp(x1, y1, x2, y2, rect):
                    gg = QLinearGradient(x1, y1, x2, y2)
                    gg.setColorAt(0.0, QColor('#ffffff')); gg.setColorAt(1.0, QColor(0, 0, 0, 0))
                    p.fillRect(rect, QBrush(gg))
                p.setCompositionMode(QPainter.CompositionMode_Lighten)
                ramp(ix0, 0, ix0, y0, QRectF(ix0, y0, iw, fpx))              # top
                ramp(ix0, iy0 + ih, ix0, y0 + rh, QRectF(ix0, iy0 + ih, iw, fpx))  # bottom
                ramp(ix0, 0, x0, 0, QRectF(x0, iy0, fpx, ih))               # left
                ramp(ix0 + iw, 0, x0 + rw, 0, QRectF(ix0 + iw, iy0, fpx, ih))  # right
    finally:
        p.end()
    return img


def cg_needs_alpha(clip):
    """True when a generated clip must be rendered with transparency (a shape with no
    opaque background) — so the render pipeline feeds it as an RGBA overlay input."""
    cg = clip.get('cg')
    return isinstance(cg, dict) and cg.get('type') == 'shape' and not cg.get('bg')


def cg_descriptor(clip):
    """Resolve a 'color' clip to its CG descriptor, honouring the legacy c['color'].
    Always returns a dict with a 'type'."""
    cg = clip.get('cg')
    if isinstance(cg, dict) and cg.get('type'):
        return cg
    return {'type': 'solid', 'color': clip.get('color', '#3366cc')}

# ----------------------------------------------------------------- export presets
# Each preset -> (friendly label, container ext, ffmpeg arg list, optional forced height).
# The arg list replaces the libx264/CRF video args in the final mux; height=None keeps
# the chosen export size, otherwise it forces size (and we ignore CRF for bitrate presets).
def export_args(preset, crf):
    """Pure function: ffmpeg video-encode args + container ext for an export preset.
    Returned as (ext, [video args]); audio is always AAC elsewhere (or libopus for webm)."""
    p = preset
    if p == 'webm':
        return '.webm', ['-c:v', 'libvpx-vp9', '-b:v', '0', '-crf', str(crf),
                         '-c:a', 'libopus', '-b:a', '160k']
    if p == 'mov':
        return '.mov', ['-c:v', 'libx264', '-preset', 'medium', '-crf', str(crf),
                        '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k']
    if p == 'mkv':
        return '.mkv', ['-c:v', 'libx264', '-preset', 'medium', '-crf', str(crf),
                        '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k']
    if p == 'youtube':
        return '.mp4', ['-c:v', 'libx264', '-preset', 'medium', '-b:v', '8M',
                        '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '384k']
    if p == 'instagram':
        return '.mp4', ['-c:v', 'libx264', '-preset', 'medium', '-b:v', '5M',
                        '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '256k']
    # default — MP4 / H.264 CRF (matches the original export path)
    return '.mp4', ['-c:v', 'libx264', '-preset', 'medium', '-crf', str(crf),
                    '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k']


# export presets -> (key, label, forced export height or None, forced square or None)
EXPORT_PRESETS = [
    ('mp4', 'MP4 / H.264 (default)', None, False),
    ('webm', 'WebM / VP9', None, False),
    ('mov', 'QuickTime MOV', None, False),
    ('mkv', 'Matroska MKV', None, False),
    ('youtube', 'YouTube 1080p', 1080, False),
    ('instagram', 'Instagram square 1080', 1080, True),
]


def freeze_hold(clip):
    """Seconds of last-frame hold requested for this clip (0 if none)."""
    fz = clip.get('freeze')
    if isinstance(fz, dict):
        return max(0.0, float(fz.get('hold', 0) or 0))
    return max(0.0, float(fz or 0))


def freeze_vf(clip, dur):
    """Freeze-frame fragment: hold the last frame for 'hold' extra seconds via tpad.
    'dur' is the clip's full timeline length (already includes the hold); returns
    (filter-fragment or '', body-length) where body = dur - hold feeds the input."""
    hold = freeze_hold(clip)
    if hold <= 0:
        return '', dur
    body = max(0.05, dur - hold)
    return f"tpad=stop_mode=clone:stop_duration={hold:.3f}", body


def scroll_title_expr(mode, xbase, ybase, W, H, dur, speed=0):
    """Rolling/crawling credits: return (x_expr, y_expr) overriding the static position.
    'auto' speed (0) crosses the whole frame exactly once over the clip duration.
    roll scrolls bottom→top; crawl scrolls right→left."""
    d = max(0.1, float(dur))
    if mode == 'roll':
        spd = float(speed) if speed else (H + 160) / d   # px/sec, +margin so text clears
        return xbase, f"h-{spd:.3f}*t"
    if mode == 'crawl':
        spd = float(speed) if speed else (W + 160) / d
        return f"w-{spd:.3f}*t", ybase
    return xbase, ybase


def _ff_path(p):
    """Make a filesystem path safe inside an ffmpeg filtergraph (Windows drive
    colons and backslashes would otherwise be read as option separators)."""
    return p.replace('\\', '/').replace(':', '\\:')


def _font_variant(bold, italic, family=None):
    # resolve the chosen family (falling back to the generic sans) to a file ffmpeg
    # can draw with, honouring the bold/italic style request.
    want = family.strip() if (family and family.strip()) else 'sans'
    style = (('bold ' if bold else '') + ('italic' if italic else '')).strip() or 'regular'
    try:
        r = subprocess.run(['fc-match', '-f', '%{file}', f'{want}:style={style}'],
                           capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and os.path.isfile(r.stdout.strip()):
            return r.stdout.strip()
    except Exception:
        pass
    return FONT_FILE


def crop_vf(clip):
    cr = clip.get('crop')
    if not cr:
        return None
    x, y = float(cr.get('x', 0)), float(cr.get('y', 0))
    w, h = float(cr.get('w', 1)), float(cr.get('h', 1))
    w = max(0.05, min(1.0, w)); h = max(0.05, min(1.0, h))
    return f"crop=iw*{w:.4f}:ih*{h:.4f}:iw*{x:.4f}:ih*{y:.4f}"


def transform_vf(clip, W, H):
    """Shrink + position a full-frame clip on black (2D transform scale/position)."""
    tr = clip.get('transform')
    if not tr:
        return None
    s = max(0.05, min(1.0, float(tr.get('scale', 1.0))))
    if s >= 0.999 and float(tr.get('x', 0.5)) == 0.5 and float(tr.get('y', 0.5)) == 0.5:
        return None
    sw, sh = max(2, int(W * s) // 2 * 2), max(2, int(H * s) // 2 * 2)
    px, py = float(tr.get('x', 0.5)), float(tr.get('y', 0.5))
    return f"scale={sw}:{sh},pad={W}:{H}:(ow-iw)*{px:.4f}:(oh-ih)*{py:.4f}:color=black"


def stabilize_entry(clip):
    """Return the (first, un-muted) stabilize adjustment entry for a clip, or None.
    Stabilize is special: it needs a two-pass vidstab analysis, so it is NOT emitted
    by fx_fragment; RenderWorker handles it around the input instead."""
    for e in clip_effects(clip):
        if isinstance(e, dict) and e.get('type') == 'stabilize' and not e.get('mute'):
            return e
    return None


def transform3d_vf(clip):
    """Pseudo-3D tumble/spin via ffmpeg `perspective` (+ rotate for roll). A
    clip['transform3d'] dict carries rotX / rotY / rotZ (degrees) + 'depth'
    (perspective strength 0..1). rotX tilts the top/bottom edges in depth, rotY the
    left/right edges, rotZ is a planar roll. Corner coords use the `perspective` filter's
    W/H constants, so the fragment is resolution-independent. Returns '' when identity.
    Not interactive-realtime (an orbit gizmo is out of scope) but renders a 3D tumble."""
    tr = clip.get('transform3d')
    if not isinstance(tr, dict):
        return ''
    rx = max(-80.0, min(80.0, float(tr.get('rotX', 0) or 0)))
    ry = max(-80.0, min(80.0, float(tr.get('rotY', 0) or 0)))
    rz = max(-180.0, min(180.0, float(tr.get('rotZ', 0) or 0)))
    depth = max(0.0, min(1.0, float(tr.get('depth', 0.5) or 0.5)))
    if abs(rx) < 1e-6 and abs(ry) < 1e-6 and abs(rz) < 1e-6:
        return ''
    parts = []
    if abs(rz) > 1e-6:                                   # planar roll via rotate
        parts.append(f"rotate={rz}*PI/180:fillcolor=black@0:ow=iw:oh=ih")
    if abs(rx) > 1e-6 or abs(ry) > 1e-6:
        # map rotation angles to corner insets (fraction of W/H) for `perspective`.
        kx = depth * math.sin(math.radians(abs(ry))) * 0.5   # left/right foreshorten
        ky = depth * math.sin(math.radians(abs(rx))) * 0.5   # top/bottom foreshorten
        sx = 1.0 if ry >= 0 else -1.0
        sy = 1.0 if rx >= 0 else -1.0
        lx = f"W*{kx:.4f}"; ty = f"H*{ky:.4f}"
        # corners: x0y0 (TL), x1y1 (TR), x2y2 (BL), x3y3 (BR). Pull the receding edge in.
        if sy >= 0:    # top edge recedes
            tl = (lx if sx >= 0 else '0', ty)
            tr_ = (f"W-({lx})" if sx < 0 else 'W', ty)
            bl = ('0', 'H'); br = ('W', 'H')
        else:          # bottom edge recedes
            tl = ('0', '0'); tr_ = ('W', '0')
            bl = (lx if sx >= 0 else '0', f"H-({ty})")
            br = (f"W-({lx})" if sx < 0 else 'W', f"H-({ty})")
        parts.append(
            f"perspective=x0={tl[0]}:y0={tl[1]}:x1={tr_[0]}:y1={tr_[1]}"
            f":x2={bl[0]}:y2={bl[1]}:x3={br[0]}:y3={br[1]}:interpolation=linear")
    return ','.join(parts)


def clip_extra_vf(clip):
    """Per-clip colour adjustments, effect preset and rotation — shared by base + overlay."""
    parts = []
    adj = clip.get('adjust')
    if adj:
        b = float(adj.get('brightness', 0)); c = float(adj.get('contrast', 1.0))
        s = float(adj.get('saturation', 1.0)); g = float(adj.get('gamma', 1.0))
        if b or c != 1.0 or s != 1.0 or g != 1.0:
            parts.append(f"eq=brightness={b:.3f}:contrast={c:.3f}:saturation={s:.3f}:gamma={g:.3f}")
    for entry in clip_effects(clip):
        frag = fx_fragment(entry)
        if frag:
            parts.append(frag)
    rot = float(clip.get('rotate', 0) or 0)
    if rot:
        parts.append(f"rotate={rot}*PI/180:fillcolor=black@0")
    t3d = transform3d_vf(clip)                      # pseudo-3D tumble/spin (perspective)
    if t3d:
        parts.append(t3d)
    return parts


# ----------------------------------------------------------------- shared-folder plumbing
def _just_dir(kind):
    base = os.path.expanduser('~/Documents' if kind == 'docs' else '~/Pictures')
    d = os.path.join(base, 'just a...')
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    return d


def _justapps_recent(appkey, path):
    try:
        d = os.path.expanduser('~/.local/share/justapps'); os.makedirs(d, exist_ok=True)
        f = os.path.join(d, 'recents.json')
        try:
            with open(f) as fh:
                data = json.load(fh)
        except Exception:
            data = []
        data = [e for e in data if isinstance(e, dict) and e.get('path') != path]
        data.insert(0, {'app': appkey, 'path': path, 't': int(time.time())})
        with open(f, 'w') as fh:
            json.dump(data[:50], fh)
    except Exception:
        pass


# ----------------------------------------------------------------- ffmpeg helpers
def ffprobe_info(path):
    """Return {duration, width, height, has_video, has_audio} for a media file."""
    info = {'duration': 0.0, 'width': 0, 'height': 0, 'has_video': False, 'has_audio': False}
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXT:
        info['has_video'] = True
        info['duration'] = DEFAULT_IMAGE_DUR
        img = QImage(path)
        if not img.isNull():
            info['width'], info['height'] = img.width(), img.height()
        return info
    if not FFPROBE:
        return info
    try:
        out = subprocess.run(
            [FFPROBE, '-v', 'quiet', '-print_format', 'json', '-show_format', '-show_streams', path],
            capture_output=True, text=True, timeout=30)
        d = json.loads(out.stdout or '{}')
        fmt = d.get('format', {})
        try:
            info['duration'] = float(fmt.get('duration', 0) or 0)
        except (TypeError, ValueError):
            info['duration'] = 0.0
        for s in d.get('streams', []):
            if s.get('codec_type') == 'video' and s.get('disposition', {}).get('attached_pic', 0) == 0:
                info['has_video'] = True
                info['width'] = s.get('width', 0) or info['width']
                info['height'] = s.get('height', 0) or info['height']
            elif s.get('codec_type') == 'audio':
                info['has_audio'] = True
    except Exception:
        pass
    return info


def make_thumbnail(path, kind, dst, size=160):
    """Write a small thumbnail of a clip source to dst (png). Return True on success."""
    try:
        if kind == 'image':
            img = QImage(path)
            if img.isNull():
                return False
            img.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(dst, 'PNG')
            return True
        if kind == 'audio' or not FFMPEG:
            return False
        info = ffprobe_info(path)
        ts = max(0.0, info['duration'] / 3.0)
        r = subprocess.run([FFMPEG, '-y', '-ss', f'{ts:.2f}', '-i', path, '-frames:v', '1',
                            '-vf', f'scale={size}:-1', dst],
                           capture_output=True, timeout=30)
        return r.returncode == 0 and os.path.isfile(dst)
    except Exception:
        return False


def _dt_escape(text):
    """Escape a string for ffmpeg drawtext's text= option."""
    text = text.replace('\\', '\\\\').replace(':', '\\:').replace("'", "’")
    text = text.replace('%', '\\%')
    return text


def _font_file():
    try:
        r = subprocess.run(['fc-match', '-f', '%{file}', 'sans'], capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and os.path.isfile(r.stdout.strip()):
            return r.stdout.strip()
    except Exception:
        pass
    cands = ['/usr/share/fonts/noto/NotoSans-Regular.ttf',
             '/usr/share/fonts/TTF/DejaVuSans.ttf',
             '/usr/share/fonts/dejavu/DejaVuSans.ttf',
             r'C:\Windows\Fonts\arial.ttf', r'C:\Windows\Fonts\segoeui.ttf',
             '/System/Library/Fonts/Supplemental/Arial.ttf']
    # a font bundled with the app (Windows .exe has no fontconfig)
    for base in (getattr(sys, '_MEIPASS', None), HERE):
        if base:
            fdir = os.path.join(base, 'fonts')
            if os.path.isdir(fdir):
                pref = [f for f in sorted(os.listdir(fdir)) if f.lower().endswith('.ttf')
                        and any(k in f.lower() for k in ('dejavu', 'noto', 'roboto', 'opensans', 'arial'))]
                any_ttf = [f for f in sorted(os.listdir(fdir)) if f.lower().endswith('.ttf')]
                for f in (pref + any_ttf):
                    cands.insert(0, os.path.join(fdir, f))
    for p in cands:
        if os.path.isfile(p):
            return p
    return ''


FONT_FILE = _font_file()


# ===================================================================== keyframe engine
# General N-point animation: clip['keyframes'] = { <prop>: [ {'t':s,'v':val,'ease':..}, .. ] }
# where t is seconds from the clip's start, v the value, ease in linear/hold/smooth.
# kf_expr() turns a keyframe list into an ffmpeg piecewise expression over a time var.
# This is purely numeric + ffmpeg-expr operators — NEVER embeds user strings — so the
# output is always safe to drop straight into a filter argument.
KF_PROPS = ('opacity', 'pip_x', 'pip_y', 'pip_scale', 'volume', 'kb_zoom')
KF_EASES = ('linear', 'hold', 'smooth')


def _kf_num(x):
    """Coerce any value (incl. hostile) to a finite float; non-numbers -> 0.0."""
    try:
        f = float(x)
    except (TypeError, ValueError):
        return 0.0
    if f != f or f in (float('inf'), float('-inf')):   # NaN / inf
        return 0.0
    return f


def kf_sorted(kfs):
    """Normalise a raw keyframe list -> sorted list of (t, v, ease) tuples (all numeric)."""
    out = []
    for k in (kfs or []):
        if isinstance(k, dict):
            t, v, e = k.get('t'), k.get('v'), k.get('ease', 'linear')
        elif isinstance(k, (list, tuple)) and len(k) >= 2:
            t, v = k[0], k[1]
            e = k[2] if len(k) > 2 else 'linear'
        else:
            continue
        e = e if e in KF_EASES else 'linear'
        out.append((_kf_num(t), _kf_num(v), e))
    out.sort(key=lambda r: r[0])
    return out


def kf_expr(keyframes, var='t', t0=0.0):
    """Pure fn: keyframe list -> ffmpeg piecewise expression string over `var`.
    `var` is the ffmpeg time variable; `t0` shifts kf times into absolute timeline
    seconds (the kf list stores times relative to the clip start). Output is numbers
    + ffmpeg operators (if/lt/+/-/*// and parentheses) only. Empty -> ''.  Single
    keyframe -> the constant value. Monotone sweep from the first to the last kf."""
    kfs = kf_sorted(keyframes)
    if not kfs:
        return ''
    t0 = _kf_num(t0)
    if len(kfs) == 1:
        return f"{kfs[0][1]:.6f}"
    # tail value (after the last keyframe)
    expr = f"{kfs[-1][1]:.6f}"
    # fold segments right-to-left: before kf[i+1] use the i->i+1 interpolation
    for i in range(len(kfs) - 2, -1, -1):
        ta, va, _ = kfs[i]
        tb, vb, ease_b = kfs[i + 1]
        ta_abs, tb_abs = ta + t0, tb + t0
        span = tb - ta
        if span <= 1e-9:                     # coincident times -> step to vb
            seg = f"{vb:.6f}"
        elif ease_b == 'hold':               # hold value of the left kf until the next kf
            seg = f"{va:.6f}"
        else:
            frac = f"(({var}-{ta_abs:.6f})/{span:.6f})"
            if ease_b == 'smooth':           # smoothstep: 3f^2 - 2f^3
                frac = f"({frac}*{frac}*(3-2*{frac}))"
            seg = f"({va:.6f}+({vb - va:.6f})*{frac})"
        expr = f"if(lt({var},{tb_abs:.6f}),{seg},{expr})"
    # before the first keyframe: hold the first value
    ta0_abs = kfs[0][0] + t0
    expr = f"if(lt({var},{ta0_abs:.6f}),{kfs[0][1]:.6f},{expr})"
    return expr


def clip_kfs(clip, prop):
    """Return the normalised keyframe list for a prop on a clip, or [] if none/off."""
    kf = clip.get('keyframes')
    if not isinstance(kf, dict):
        return []
    return kf_sorted(kf.get(prop))


# ===================================================================== project model
# ===================================================================== sample media
# Procedurally-rendered starter media for the Media bin (title cards + colour
# backgrounds), drawn with QPainter at 1280x720 and cached as PNGs. Self-contained:
# no downloads, no binaries. Each becomes an importable 'image' clip so double-click /
# "Add to timeline" work unchanged.
SAMPLE_W, SAMPLE_H = 1280, 720

def _sample_dir():
    d = os.path.expanduser('~/.local/share/justapps/movie-sample-media')
    os.makedirs(d, exist_ok=True)
    return d


def _best_font(families, *, px, bold=True, italic=False):
    """Pick the first installed family from a wishlist (fallback = default)."""
    from PySide6.QtGui import QFontDatabase
    have = set(QFontDatabase.families())
    fam = next((f for f in families if f in have), None)
    f = QFont(fam) if fam else QFont()
    f.setPixelSize(px); f.setBold(bold); f.setItalic(italic)
    return f


def _paint_center_text(p, text, rect, font, color, *, outline=None):
    p.setFont(font)
    if outline is not None:
        p.setPen(QPen(QColor(outline), 6))
        # cheap outline: draw text offset in 8 directions
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-2, -2), (2, 2), (-2, 2), (2, -2)):
            p.setPen(QColor(outline))
            p.drawText(rect.translated(dx, dy), Qt.AlignCenter | Qt.TextWordWrap, text)
    p.setPen(QColor(color))
    p.drawText(rect, Qt.AlignCenter | Qt.TextWordWrap, text)


def _render_title_card(spec):
    """spec: dict with text, subtitle, bg (colour or (c1,c2) gradient), fg, accent, motif."""
    W, H = SAMPLE_W, SAMPLE_H
    img = QImage(W, H, QImage.Format_RGB32)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing)
    bg = spec['bg']
    if isinstance(bg, (list, tuple)):
        g = QLinearGradient(0, 0, W, H)
        g.setColorAt(0, QColor(bg[0])); g.setColorAt(1, QColor(bg[1]))
        p.fillRect(0, 0, W, H, QBrush(g))
    else:
        p.fillRect(0, 0, W, H, QColor(bg))
    accent = QColor(spec.get('accent', '#ffffff'))
    motif = spec.get('motif')
    # --- simple decorative motif ---
    if motif == 'snow':
        p.setBrush(QColor(255, 255, 255, 210)); p.setPen(Qt.NoPen)
        rng = [(90, 80, 7), (300, 150, 4), (1050, 110, 6), (1180, 230, 5),
               (180, 300, 4), (1150, 470, 6), (240, 560, 5), (980, 600, 7),
               (560, 90, 4), (720, 650, 5)]
        for x, y, r in rng:
            p.drawEllipse(QPointF(x, y), r, r)
    elif motif == 'holly':
        p.setPen(Qt.NoPen)
        for cx in (W / 2 - 60, W / 2 + 60):
            p.setBrush(QColor('#1f7a3d'))
            leaf = QPolygonF([QPointF(cx, 120), QPointF(cx + 34, 150),
                              QPointF(cx, 180), QPointF(cx - 34, 150)])
            p.drawPolygon(leaf)
        p.setBrush(QColor('#c62828'))
        for dx in (-10, 10, 0):
            p.drawEllipse(QPointF(W / 2 + dx, 170), 8, 8)
    elif motif == 'egg':
        p.setPen(Qt.NoPen)
        cols = ['#ffd3e0', '#c8e6ff', '#fff2b0', '#d7f5d0']
        for i, cx in enumerate((W / 2 - 220, W / 2 - 75, W / 2 + 75, W / 2 + 220)):
            p.setBrush(QColor(cols[i % len(cols)]))
            p.drawEllipse(QRectF(cx - 34, 540, 68, 92))
    elif motif == 'balloon':
        p.setPen(Qt.NoPen)
        cols = ['#ff5252', '#ffb300', '#42a5f5', '#66bb6a', '#ab47bc']
        for i, cx in enumerate((160, 360, 920, 1120)):
            c = QColor(cols[i % len(cols)])
            p.setBrush(c); p.drawEllipse(QRectF(cx - 42, 70, 84, 104))
            p.setPen(QPen(QColor(255, 255, 255, 120), 2))
            p.drawLine(QPointF(cx, 174), QPointF(cx + 8, 300)); p.setPen(Qt.NoPen)
    elif motif == 'confetti':
        import random as _r
        rnd = _r.Random(spec.get('text', ''))
        cols = ['#ff5252', '#ffd54f', '#4fc3f7', '#81c784', '#ba68c8', '#fff']
        for _ in range(70):
            x = rnd.randint(0, W); y = rnd.randint(0, H)
            p.setBrush(QColor(cols[rnd.randint(0, len(cols) - 1)])); p.setPen(Qt.NoPen)
            p.save(); p.translate(x, y); p.rotate(rnd.randint(0, 360))
            p.drawRect(QRectF(-5, -3, 10, 6)); p.restore()
    elif motif == 'laurel':
        p.setPen(QPen(accent, 5)); p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(W / 2 - 230, H / 2 - 150, 460, 300))
    elif motif == 'frame':
        p.setPen(QPen(accent, 4)); p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(60, 60, W - 120, H - 120))
        p.setPen(QPen(accent, 1.5))
        p.drawRect(QRectF(80, 80, W - 160, H - 160))
    # --- title + subtitle ---
    title_f = _best_font(['Playfair Display', 'URW Bookman', 'Bookman Old Style',
                          'Georgia', 'DejaVu Serif', 'Times New Roman'], px=118)
    tr = QRect(80, int(H * 0.30), W - 160, int(H * 0.40))
    _paint_center_text(p, spec['text'], tr, title_f, spec.get('fg', '#ffffff'),
                       outline=spec.get('outline'))
    sub = spec.get('subtitle')
    if sub:
        sub_f = _best_font(['Open Sans', 'Lato', 'DejaVu Sans', 'Arial'], px=44, bold=False)
        sr = QRect(80, int(H * 0.66), W - 160, 90)
        _paint_center_text(p, sub, sr, sub_f, spec.get('fg', '#ffffff'))
    # thin accent rule under the title
    p.setPen(QPen(accent, 3))
    p.drawLine(int(W / 2 - 160), int(H * 0.64), int(W / 2 + 160), int(H * 0.64))
    p.end()
    return img


def _render_colour_bg(spec):
    W, H = SAMPLE_W, SAMPLE_H
    img = QImage(W, H, QImage.Format_RGB32)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing)
    bg = spec['bg']
    if isinstance(bg, (list, tuple)):
        g = QLinearGradient(0, 0, 0, H) if spec.get('vertical') else QLinearGradient(0, 0, W, H)
        g.setColorAt(0, QColor(bg[0])); g.setColorAt(1, QColor(bg[1]))
        p.fillRect(0, 0, W, H, QBrush(g))
    else:
        p.fillRect(0, 0, W, H, QColor(bg))
    p.end()
    return img


# wishlist of starter items; (id, label, kind, spec)
SAMPLE_MEDIA_SPECS = [
    ('seasons',  "Season's Greetings", 'title',
     dict(text="Season's\nGreetings", bg=('#0b3d2e', '#15573f'), fg='#f5f0e1',
          accent='#e8c55f', motif='snow')),
    ('xmas',     'Merry Christmas', 'title',
     dict(text='Merry\nChristmas', bg=('#7a1b1b', '#b22222'), fg='#fff6e5',
          accent='#e8c55f', motif='holly')),
    ('easter',   'Happy Easter', 'title',
     dict(text='Happy Easter', bg=('#fde9f1', '#d6f0ff'), fg='#5a4b7a',
          accent='#8d6fc0', motif='egg', outline='#ffffff')),
    ('birthday', 'Happy Birthday!', 'title',
     dict(text='Happy\nBirthday!', bg=('#2b1b4d', '#4a2a7a'), fg='#ffffff',
          accent='#ffd54f', motif='balloon')),
    ('congrats', 'Congratulations!', 'title',
     dict(text='Congratulations!', bg=('#13294b', '#1f4e8c'), fg='#ffffff',
          accent='#ffd54f', motif='confetti')),
    ('welcome',  'Welcome to the Team', 'title',
     dict(text='Welcome\nto the Team', bg=('#0e3b43', '#13707e'), fg='#f0fbff',
          accent='#8fe3d8', motif='frame')),
    ('certificate', 'Certificate of Achievement', 'title',
     dict(text='Certificate of\nAchievement', bg=('#1c1403', '#3a2a08'), fg='#f7ecc8',
          accent='#d4af37', motif='laurel')),
    ('bestwishes', 'Best Wishes', 'title',
     dict(text='Best Wishes', bg=('#3a1230', '#6a1f52'), fg='#ffeef8',
          accent='#ff9ecb', motif='confetti')),
    ('theend',   'The End', 'title',
     dict(text='The End', bg='#000000', fg='#f2f2f2', accent='#888888', motif='frame')),
    # --- colour backgrounds ---
    ('bg_red',     'Background — Festive Red', 'color', dict(bg='#b22222')),
    ('bg_green',   'Background — Festive Green', 'color', dict(bg='#15573f')),
    ('bg_gold',    'Background — Gold', 'color', dict(bg=('#b8860b', '#f3d27a'))),
    ('bg_pastel',  'Background — Pastel Sky', 'color', dict(bg=('#fde9f1', '#d6f0ff'))),
    ('bg_night',   'Background — Midnight', 'color', dict(bg=('#0b1026', '#1f2b5c'), vertical=True)),
    ('bg_warm',    'Background — Sunset', 'color', dict(bg=('#ff8a5c', '#ffd36e'))),
]


def render_sample_media(force=False):
    """Render (or reuse cached) all SAMPLE_MEDIA_SPECS to PNGs. Returns a list of
    {'id','label','kind','path'} ready to drop into the Media bin."""
    out = []
    d = _sample_dir()
    for sid, label, kind, spec in SAMPLE_MEDIA_SPECS:
        path = os.path.join(d, f'{sid}.png')
        if force or not os.path.isfile(path):
            img = _render_title_card(spec) if kind == 'title' else _render_colour_bg(spec)
            img.save(path, 'PNG')
        out.append({'id': sid, 'label': label, 'kind': kind, 'path': path})
    return out


def new_clip(src, kind, info=None):
    info = info or {}
    cid = uuid.uuid4().hex[:8]
    dur = info.get('duration', DEFAULT_IMAGE_DUR) or DEFAULT_IMAGE_DUR
    c = {
        'id': cid, 'src': src, 'kind': kind, 'name': os.path.basename(src) if src else 'Title',
        'start': 0.0, 'dur': float(dur), 'in': 0.0, 'src_dur': float(dur),
        'volume': 1.0, 'pan': 0.0, 'fade_in': 0.0, 'fade_out': 0.0,
        'audio_fx': [],     # stackable audio-effect list: [{'type':..,params..}, ...]
        'transition': {'type': 'none', 'dur': 1.0},
        'kenburns': None, 'chroma': None, 'opacity': 1.0, 'opacity_to': None, 'speed': 1.0,
        'adjust': None,   # {'brightness':0,'contrast':1,'saturation':1,'gamma':1}
        'effect': 'none',   # legacy scalar, kept for back-compat / simple presets
        'effects': [],      # stackable effect list: [{'type':..,params..}, ...]
        'rotate': 0.0,
        'crop': None,       # {'x','y','w','h'} as fractions 0..1 (w/h = kept size)
        'transform': None,  # {'scale','x','y'} shrink+position a clip on black
        'transform3d': None,  # {'rotX','rotY','rotZ','depth'} pseudo-3D tumble/spin (perspective)
        'blend': 'normal',  # overlay blend mode
        'mask': None,       # reveal mask on overlay clips: {'kind':'shape'/'gradient'/'luma',..}
        'pip': None,  # {'x':.., 'y':.., 'scale':.., optional 'to':{x,y,scale}} picture-in-picture
        'color': '#3366cc',  # used when kind == 'color' (solid; legacy fallback for 'cg')
        'cg': None,          # generated-clip descriptor (solid/gradient/shape); see render_cg_frame
        'reverse': False,   # play this clip backwards (buffers the whole clip in ffmpeg)
        'freeze': None,     # {'hold': seconds} — hold the last frame for N extra seconds
        'keyframes': None,  # {prop:[{'t','v','ease'},..]} N-point animation (see kf_expr)
        'text': None,
    }
    if kind == 'text':
        c['dur'] = DEFAULT_TITLE_DUR; c['src_dur'] = DEFAULT_TITLE_DUR
        c['text'] = {'content': 'Your title here', 'size': 64, 'color': '#ffffff',
                     'bg': '#000000', 'x': 'center', 'y': 'center', 'box': False,
                     'bold': False, 'italic': False, 'outline': 0, 'anim': 'none',
                     'scroll': 'none', 'scroll_speed': 0}
    return c


def default_project():
    return {
        'format': FMT, 'version': VERSION, 'width': 1280, 'height': 720, 'fps': 30,
        'tracks': [
            {'id': 'V2', 'kind': 'video', 'name': 'Overlay', 'clips': []},
            {'id': 'V1', 'kind': 'video', 'name': 'Video', 'clips': []},
            {'id': 'A1', 'kind': 'audio', 'name': 'Audio', 'clips': []},
        ],
    }


def project_duration(proj):
    end = 0.0
    for t in proj['tracks']:
        for c in t['clips']:
            end = max(end, c['start'] + c['dur'])
    return end


# ===================================================================== QuickMovie wizard
# A theme maps media + a title into a finished timeline in one step (MoviePlus "QuickMovie").
# Each theme controls: the between-clip transition (type + dur), the title-style preset for
# the intro/outro cards, the per-image duration, whether photos get Ken Burns, and the
# outro card's text. Kept as a pure table + pure builder so build_quickmovie() is testable
# without Qt/ffmpeg. Transition / title / Ken Burns all reuse the existing clip mechanisms.
QUICKMOVIE_THEMES = [
    # key, label, 1-line description, spec
    ('simple', 'Simple', 'Clean crossfades, bold title.',
     {'transition': 'fade', 'tdur': 1.0, 'title_style': 'bold_white', 'img_dur': 4.0,
      'kenburns': False, 'outro': 'The End'}),
    ('bold', 'Bold', 'Fast cuts, zoom wipes, pop titles, Ken Burns.',
     {'transition': 'circleopen', 'tdur': 0.5, 'title_style': 'outline_pop', 'img_dur': 2.5,
      'kenburns': True, 'outro': 'The End'}),
    ('elegant', 'Elegant', 'Slow dissolves, cinematic titles, long Ken Burns.',
     {'transition': 'fade', 'tdur': 2.0, 'title_style': 'cinematic', 'img_dur': 6.0,
      'kenburns': True, 'outro': '~ Fin ~'}),
    ('slideshow', 'Slideshow', 'Each photo ~3s, gentle fades, Ken Burns.',
     {'transition': 'fade', 'tdur': 1.0, 'title_style': 'bold_white', 'img_dur': 3.0,
      'kenburns': True, 'outro': 'The End'}),
    ('carousel', 'Carousel', 'Slide wipes, playful pop titles, quick cuts.',
     {'transition': 'slideleft', 'tdur': 0.6, 'title_style': 'outline_pop', 'img_dur': 3.0,
      'kenburns': True, 'outro': 'The End'}),
    ('bedtime', 'Bedtime', 'Slow fades-through-black, soft subtitle titles.',
     {'transition': 'fadeblack', 'tdur': 1.6, 'title_style': 'subtitle', 'img_dur': 5.0,
      'kenburns': True, 'outro': 'Good night'}),
    ('concrete', 'Concrete', 'Hard cuts, bold white titles, no Ken Burns.',
     {'transition': 'fade', 'tdur': 0.3, 'title_style': 'bold_white', 'img_dur': 2.5,
      'kenburns': False, 'outro': 'Fin'}),
]
QUICKMOVIE_SPEC = {k: s for k, _l, _d, s in QUICKMOVIE_THEMES}


def _qm_title_clip(text, style, dur=DEFAULT_TITLE_DUR):
    """A themed text clip for the intro/outro card (title-style preset + content)."""
    c = new_clip(None, 'text')
    c['dur'] = c['src_dur'] = float(dur)
    c['name'] = 'Title'
    apply_title_style(c['text'], style)
    c['text']['content'] = text
    return c


def build_quickmovie(media_list, title, theme, proj=None):
    """Assemble a finished timeline from media + a title under a theme. PURE / GUI-free.

    media_list: list of {'path':str, 'kind':'image'|'video'|'audio', 'dur':float}.
    title:      intro-card text (outro uses the theme's outro, falling back to the title).
    theme:      a QUICKMOVIE_THEMES key.
    proj:       an existing project to replace the base/audio clips of, or None for a new one.

    Builds on the base video track (V1): intro title -> each media clip in order, end-to-end,
    each (after the first) carrying the theme's transition-into; images get the theme's
    duration + Ken Burns (if the theme enables it); videos use their own duration (capped at
    a sane max). An outro title closes it. A single audio item (if present) becomes a music
    bed on the audio track (A1) spanning the whole movie. Returns the project dict."""
    spec = QUICKMOVIE_SPEC.get(theme) or QUICKMOVIE_SPEC['simple']
    proj = proj or default_project()
    base_ti = next((i for i, t in enumerate(proj['tracks'])
                    if t['kind'] == 'video' and t['id'] == 'V1'), None)
    if base_ti is None:
        base_ti = next((i for i, t in enumerate(proj['tracks']) if t['kind'] == 'video'), None)
    if base_ti is None:
        proj['tracks'].append({'id': 'V1', 'kind': 'video', 'name': 'Video', 'clips': []})
        base_ti = len(proj['tracks']) - 1
    audio_ti = next((i for i, t in enumerate(proj['tracks']) if t['kind'] == 'audio'), None)
    if audio_ti is None:
        proj['tracks'].append({'id': 'A1', 'kind': 'audio', 'name': 'Audio', 'clips': []})
        audio_ti = len(proj['tracks']) - 1

    seq = []            # the base-track clips, laid end-to-end below
    seq.append(_qm_title_clip(title or 'My Movie', spec['title_style']))
    media = [m for m in (media_list or []) if m.get('kind') in ('image', 'video')]
    for m in media:
        kind = m['kind']
        if kind == 'image':
            c = new_clip(m['path'], 'image', {'duration': spec['img_dur']})
            c['dur'] = c['src_dur'] = float(spec['img_dur'])
            if spec['kenburns']:
                c['kenburns'] = {'zoom': 1.3, 'pan': 'in'}
        else:   # video — use its own length, capped so one long clip can't dominate
            raw = float(m.get('dur') or 0) or DEFAULT_IMAGE_DUR
            dur = min(raw, 30.0)
            c = new_clip(m['path'], 'video', {'duration': dur})
            c['dur'] = float(dur); c['src_dur'] = float(raw)
        seq.append(c)
    seq.append(_qm_title_clip(spec['outro'] or title or 'The End', spec['title_style']))

    # every clip after the first gets the theme's transition INTO it (matches set_transition)
    for c in seq[1:]:
        c['transition'] = {'type': spec['transition'], 'dur': float(spec['tdur'])}

    # lay end-to-end (no overlap modelled: the render applies a transition only when a clip
    # butts directly against the previous one, start == prev.start + prev.dur)
    t = 0.0
    for c in seq:
        c['start'] = round(t, 3)
        t += c['dur']
    proj['tracks'][base_ti]['clips'] = seq

    # a single picked audio file -> a music bed spanning the movie on the audio track
    audio = next((m for m in (media_list or []) if m.get('kind') == 'audio'), None)
    if audio:
        total = round(t, 3)
        a = new_clip(audio['path'], 'audio', {'duration': total})
        a['start'] = 0.0
        a['dur'] = total
        a['src_dur'] = float(audio.get('dur') or total) or total
        a['fade_out'] = min(2.0, total / 4.0)
        proj['tracks'][audio_ti]['clips'] = [a]

    return proj


# ===================================================================== timeline edit ops
# Pure, GUI-free helpers for the advanced timeline edits (ripple / roll / chapters).
# Kept as free functions so they can be unit-tested without Qt or ffmpeg.
def ripple_delete(track_clips, clip_id):
    """Remove the clip with clip_id and close the gap: every clip that STARTED at or
    after the removed clip's start shifts left by its duration. Returns a new list
    (ordered by start). Unknown id → the list is returned unchanged (new copies)."""
    target = next((c for c in track_clips if c['id'] == clip_id), None)
    if target is None:
        return [dict(c) for c in track_clips]
    gap = float(target['dur']); cut = float(target['start'])
    out = []
    for c in track_clips:
        if c['id'] == clip_id:
            continue
        nc = dict(c)
        if float(c['start']) >= cut:
            nc['start'] = max(0.0, round(float(c['start']) - gap, 4))
        out.append(nc)
    out.sort(key=lambda c: c['start'])
    return out


def reorder_base_clips(proj, from_idx, to_idx):
    """Move the base video track (V1, else first video track) clip at from_idx to
    to_idx, then re-sequence ALL base clips end-to-end (start = sum of earlier durs)
    so they stay contiguous in the new order. Mutates the clips in place (keeps the
    same dicts/ids) and returns the base track's clip list. Out-of-range indices (or
    from_idx == to_idx) are a no-op. Only the base track is touched — other tracks
    keep their absolute start times. Total duration of the base track is preserved."""
    track = None
    for t in proj['tracks']:
        if t['id'] == 'V1':
            track = t; break
    if track is None:
        track = next((t for t in proj['tracks'] if t['kind'] == 'video'), None)
    if track is None:
        return []
    clips = sorted(track['clips'], key=lambda c: c['start'])
    n = len(clips)
    if not (0 <= from_idx < n) or not (0 <= to_idx < n) or from_idx == to_idx:
        # still normalise order (keeps the stored list sorted) but change nothing else
        track['clips'] = clips
        return clips
    c = clips.pop(from_idx)
    clips.insert(to_idx, c)
    t = 0.0
    for cc in clips:
        cc['start'] = round(t, 4)
        t += float(cc['dur'])
    track['clips'] = clips
    return clips


def ripple_shift(track_clips, from_time, delta):
    """Shift every clip whose start is at/after from_time by delta (seconds). Used to
    open (delta>0) or close (delta<0) space on a track. Returns a new list."""
    out = []
    for c in track_clips:
        nc = dict(c)
        if float(c['start']) >= from_time - 1e-6:
            nc['start'] = max(0.0, round(float(c['start']) + delta, 4))
        out.append(nc)
    out.sort(key=lambda c: c['start'])
    return out


def roll_edit(clipA, clipB, delta):
    """Roll the shared boundary between two adjacent clips (A then B) by delta seconds:
    A grows (dur += delta), B shrinks from its head (in += delta, start += delta,
    dur -= delta). Positive delta moves the cut later. Clamped so neither clip drops
    below a 0.1s floor, A can't exceed its source, and B's in can't go < 0.
    Returns (A', B') as new dicts."""
    a, b = dict(clipA), dict(clipB)
    d = float(delta)
    # A may not exceed its remaining source (video/audio) nor fall below 0.1s
    a_src = a.get('src_dur')
    if a['kind'] in ('video', 'audio') and a_src:
        a_max = max(0.1, float(a_src) - float(a.get('in', 0)))
        d = min(d, a_max - float(a['dur']))
    d = max(d, 0.1 - float(a['dur']))           # A can't shrink below 0.1
    # B may not shrink below 0.1s nor roll its in-point below 0
    d = min(d, float(b['dur']) - 0.1)           # B can't shrink below 0.1
    if b['kind'] in ('video', 'audio'):
        d = max(d, -float(b.get('in', 0)))      # B.in can't go < 0
    a['dur'] = round(float(a['dur']) + d, 4)
    b['start'] = round(float(b['start']) + d, 4)
    b['dur'] = round(float(b['dur']) - d, 4)
    if b['kind'] in ('video', 'audio'):
        b['in'] = round(float(b.get('in', 0)) + d, 4)
    return a, b


def _marker_dict(m):
    """Normalise a marker (legacy float time, or a {'t','chapter','title'} dict)."""
    if isinstance(m, dict):
        return m
    return {'t': float(m), 'chapter': False, 'title': ''}


def build_chapters_metadata(markers, total_dur):
    """Build an ffmetadata (FFMETADATA1) string with a [CHAPTER] block for every marker
    flagged as a chapter. START = chapter time, END = next chapter start (or total_dur),
    both in milliseconds with TIMEBASE=1/1000. Non-chapter markers are ignored.
    Returns '' when there are no chapter markers."""
    chaps = sorted((_marker_dict(m) for m in markers),
                   key=lambda m: float(m['t']))
    chaps = [m for m in chaps if m.get('chapter')]
    if not chaps:
        return ''
    lines = [';FFMETADATA1']
    for i, m in enumerate(chaps):
        start = int(round(float(m['t']) * 1000))
        end = (int(round(float(chaps[i + 1]['t']) * 1000))
               if i + 1 < len(chaps) else int(round(float(total_dur) * 1000)))
        if end <= start:
            end = start + 1
        title = (m.get('title') or f'Chapter {i + 1}').replace('\n', ' ')
        # escape ffmetadata specials
        title = title.replace('\\', '\\\\').replace('=', '\\=').replace(';', '\\;').replace('#', '\\#')
        lines += ['[CHAPTER]', 'TIMEBASE=1/1000', f'START={start}', f'END={end}', f'title={title}']
    return '\n'.join(lines) + '\n'


def kind_for_path(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in VIDEO_EXT:
        return 'video'
    if ext in IMAGE_EXT:
        return 'image'
    if ext in AUDIO_EXT:
        return 'audio'
    return None


# ============================================================== MoviePlus (.mvp) import
# Jan has 30 Serif MoviePlus X6 projects — 1,829 cuts and 246 titles he made
# between 2014 and 2017 — and before JAN-194 this app could not open one of
# them. The reader for the format was already written (serif/movieplus.py); it
# was simply not connected to anything, so what follows is the join.
#
# Two things about a .mvp set the shape of everything below:
#
#   It holds no media. All 30 come to 757 KB between them, because a .mvp is an
#   edit and not footage: every clip is a *Windows path* into a 2016 profile.
#   So importing one is two jobs — read the cut, then go looking for the files.
#
#   The files are largely gone. 337 distinct clips are referenced, 178 are
#   accounted for somewhere, and 114 of the 159 that are not are
#   `Narration*.wav` that MoviePlus wrote into its own working folder and
#   nothing ever backed up (serif-archive/reports/movieplus-media.txt).
#
# Hence the rule this import follows, and it is a deliberate one: a clip whose
# file cannot be found becomes a **named gap on the track** — a black clip of
# exactly the right length carrying the missing file's name and the path it
# came from — never a silent omission and never a refusal to open. Jan should
# be able to see the shape of an edit he made in 2015 even where the source
# files are gone, and relink it later if a disk turns up.
MVP_EXT = '.mvp'

#: Where a Serif-for-Linux checkout usually is. Same list and same order as
#: PAGEdesigner's and WEBcreator's, so "the reader this app uses" is one
#: question rather than three.
MVP_READER_DIRS = ('~/src/serif-linux', '~/Documents/Development/serif-linux',
                   '~/serif-linux', '~/.local/opt/serif-linux')

#: The reader that travels with the app, as a last resort: a fresh install has
#: no checkout and a Windows .exe cannot have one, and without it his thirty
#: projects are thirty files nothing can open. tools/sync-serif-reader.py keeps
#: assets/serif-reader current; install.sh copies it in beside this file.
MVP_READER_BUNDLED = (os.path.join(HERE, 'serif-reader'),
                      os.path.join(os.path.dirname(os.path.dirname(HERE)),
                                   'assets', 'serif-reader'))


def mvp_reader_root(hint=None, only_hint=False):
    """The Serif-for-Linux reader that can read a .mvp, or None.

    ``only_hint`` checks nothing but the folder given, which is what the
    "where is it?" dialog needs: falling back to somewhere else after Jan has
    pointed at a folder would use a reader he did not choose and say nothing.
    """
    tried = [hint] if hint else []
    if not only_hint:
        tried += [os.path.expanduser(p) for p in MVP_READER_DIRS]
        tried += list(MVP_READER_BUNDLED)
    for root in tried:
        if root and os.path.isfile(os.path.join(root, 'serif', 'movieplus.py')):
            return os.path.realpath(root)
    return None


def mvp_reader(root):
    """``serif.movieplus``, with ``root`` on the import path."""
    if root not in sys.path:
        sys.path.insert(0, root)
    from serif import movieplus
    return movieplus


#: Folders to look for a project's clips in, as a *fallback* after the
#: project's own folder. These are paths on this machine, and the paths in a
#: .mvp are paths on a Windows machine that is not on this network, so finding
#: a clip means matching the *tail* of the path under one of these rather than
#: the path itself.
#:
#: `/run/media/<user>/<volume>` is here because that is where his Seagate
#: Backup Plus Drive mounts, and `/mnt/seagate` because that is where it has
#: also been mounted by hand. With neither there this list still works: it
#: finds nothing, and every clip becomes a named gap that File ▸ Relink
#: missing media… can fill in once a disk is plugged in.
#:
#: Measured against the file indexes of both his disks (JAN-106's sweeps):
#: of the 293 clips his timelines point at, 165 survive on one or the other —
#: 148 of them on the NAS, under `home/OneDrive` and `home/Dropbox`, and 161
#: on the Seagate. A network share has no predictable mount point, so that one
#: is what relinking is for.
MVP_MEDIA_ROOTS = ('~/Videos', '~/Pictures', '~/Music', '~/Documents', '~/Downloads',
                   '/mnt/seagate', '/run/media')

#: How one root of his Windows profile is spelled on the backup drive, which is
#: not how it is spelled in the projects. His OneDrive documents folder — where
#: a .mvp keeps its own footage, because `root="C:\Users\Jan\OneDrive\Documents"`
#: is on every one of these projects — is `My Online Documents/Documents` at the
#: top of the Seagate, 5,451 files of it. Nothing else is renamed: the drive's
#: other copy of the profile is the Seagate Dashboard backup tree, which holds
#: `.../C/Users/Jan/OneDrive/Pictures/...` verbatim.
#:
#: Written as a rewrite of a path's *leading* segments so that the rest of the
#: path still has to match — the difference between finding his clip and
#: finding a file of the same name in someone else's folder.
#:
#: Worth exactly what it is measured to be: with the Seagate mounted and this
#: rewrite, 12 of the 293 clips resolve on opening; without it, none do.
MVP_PATH_ALIASES = (
    (('onedrive', 'documents'), ('My Online Documents', 'Documents')),
)


def mvp_media_roots(project_path, extra=()):
    """Where to look for one project's clips, most specific first.

    The project's own folder comes first and matters most: a .mvp names its
    own footage relatively (`path="rape1MGTOW.mp4"`), so a project kept beside
    its media needs no searching at all.
    """
    roots = [os.path.dirname(os.path.abspath(project_path))]
    roots += [p for p in extra if p]
    for p in MVP_MEDIA_ROOTS:
        p = os.path.expanduser(p)
        if p == '/run/media' and os.path.isdir(p):
            # One level of mount points: /run/media/<user>/<volume>.
            for user in sorted(_mvp_listdir(p)):
                for vol in sorted(_mvp_listdir(os.path.join(p, user))):
                    roots.append(os.path.join(p, user, vol))
        else:
            roots.append(p)
    seen, out = set(), []
    for r in roots:
        if r not in seen and os.path.isdir(r):
            seen.add(r); out.append(r)
    return out


def _mvp_listdir(path):
    try:
        return [e.name for e in os.scandir(path) if e.is_dir()]
    except OSError:
        return []


def _mvp_child(directory, name, cache):
    """``name`` inside ``directory``, case-insensitively, or None.

    Windows paths are case-insensitive and this filesystem is not, so an exact
    match is tried first and a folded one only when that misses. Listings are
    cached per directory because one project asks about the same handful of
    folders a few hundred times.
    """
    exact = os.path.join(directory, name)
    if os.path.exists(exact):
        return exact
    if directory not in cache:
        try:
            cache[directory] = {e.name.lower(): e.name for e in os.scandir(directory)}
        except OSError:
            cache[directory] = {}
        if len(cache) > 4000:      # a bounded cache, for a NAS-sized tree
            cache.clear()
            cache[directory] = {}
    real = cache[directory].get(name.lower())
    return os.path.join(directory, real) if real else None


def mvp_find_media(windows_path, roots, cache=None):
    """One clip's file on this machine, or None.

    ``windows_path`` is where the clip *was* — an absolute path out of a 2016
    Windows profile, as ``serif.movieplus.resolve`` reconstructs it. Nothing
    on this machine has that path, so the match is on a *suffix* of it, tried
    longest-first under each root: the whole profile-relative path, then
    without its leading folder, and so on down to the filename alone.

    Longest-first is the part that matters. ``credits.mvp`` alone exists in
    four of Jan's project folders, and matching on the filename before trying
    the folder it was in is how one project quietly acquires another's clip.
    """
    cache = {} if cache is None else cache
    parts = [p for p in str(windows_path).replace('\\', '/').split('/')
             if p and not p.endswith(':')]
    if not parts:
        return None
    for start in range(len(parts)):
        tail = parts[start:]
        for alias_from, alias_to in MVP_PATH_ALIASES:
            n = len(alias_from)
            if tuple(p.lower() for p in tail[:n]) == alias_from:
                tails = (tail, list(alias_to) + tail[n:])
                break
        else:
            tails = (tail,)
        for candidate in tails:
            for root in roots:
                found = root
                for segment in candidate:
                    found = _mvp_child(found, segment, cache)
                    if found is None:
                        break
                if found and os.path.isfile(found):
                    return found
    return None


#: What a named gap looks like: a clip of exactly the missing clip's length,
#: dark red-brown rather than black so that it reads as "something was here"
#: on the timeline, carrying the name of the file and where it came from.
MVP_GAP_COLOR = '#3a2422'

#: MoviePlus names its cross-fades; this app names its transitions after
#: ffmpeg's. Everything Jan actually used is a dissolve of one sort or another.
MVP_TRANSITIONS = {'cross-fade': 'fade', 'fade': 'fade', 'dissolve': 'dissolve',
                   'fade to black': 'fadeblack', 'fade through black': 'fadeblack'}


def _mvp_text_clip(clip):
    """One ``CDrawSource`` as this app's title clip.

    Size converts through points, and absolutely rather than relative to the
    frame: Serif counts text in 1/1000 pt, a point is 4/3 of a pixel at 96 dpi,
    and a title's own ``FlowBox`` measures the same fraction of its frame on his
    720x576 projects as on his 1920x1080 ones — so 36 pt is 48 px on both,
    which is bigger relative to the PAL frame exactly as MoviePlus drew it.
    ``scale`` is what he then resized the title to on screen.

    Position comes off the title's motion envelope, a fraction of the frame
    from its centre with y downwards, and lands on this app's nine-way grid:
    the titles are the words rather than the typography, and a title that was
    31% left of centre reads better pinned left than centred.
    """
    title = clip.title
    text = (title.text if title else '') or clip.name or 'Title'
    points = (title.points if title and title.points else 36.0)
    points *= (title.scale if title and title.scale else 1.0)
    dx, dy = title.offset if title else (0.0, 0.0)
    out = new_clip('', 'text', {'duration': max(0.2, clip.duration)})
    out['name'] = text.splitlines()[0][:40] if text.strip() else 'Title'
    out['text'] = {'content': text, 'size': max(8, int(round(points / 0.75))),
                   'color': '#ffffff', 'bg': '#000000',
                   'x': 'left' if dx < -0.15 else ('right' if dx > 0.15 else 'center'),
                   'y': 'top' if dy < -0.15 else ('bottom' if dy > 0.15 else 'center'),
                   'box': False, 'bold': False, 'italic': False, 'outline': 0,
                   'anim': 'fade', 'scroll': 'none', 'scroll_speed': 0}
    if title and title.font:
        out['text']['font'] = title.font
    return out


def _mvp_gap_clip(clip, where):
    """A clip whose file could not be found, as a named gap on the track.

    Deliberately a plain colour clip and not a kind of its own: that way every
    part of this app that already knows how to draw, trim, move and *render* a
    clip keeps working on it, so a project with 114 missing narration files
    still exports — as silence of the right length in the right places, which
    is what the edit says. ``missing`` is what marks it, and is what File ▸
    Relink missing media… looks for.
    """
    out = new_clip('', 'color', {'duration': max(0.04, clip.duration)})
    out['name'] = clip.name or os.path.basename(str(clip.raw_path or '')) or 'Missing clip'
    out['color'] = MVP_GAP_COLOR
    out['missing'] = {'name': out['name'], 'path': clip.raw_path or '',
                      'was': str(where) if where else '', 'kind': clip.kind}
    return out


def import_movieplus(path, root, extra_roots=()):
    """One ``.mvp`` as a MOVIEeditor project, plus what it cost to open it.

    Returns ``(proj, report)``. ``proj`` is this app's own project dict, so
    everything downstream — timeline, clip dialog, export — needs to know
    nothing about MoviePlus. ``report`` is the honest account of the import:
    what was found, what was not, and what was approximated.

    Never raises for a project with missing media: that is the normal case
    here, not an error.
    """
    movieplus = mvp_reader(root)
    project = movieplus.read(path)
    if not project.is_movieplus:
        raise ValueError(project.notes[0] if project.notes
                         else 'Not a Serif MoviePlus project.')

    width, height = project.display_size or (1280, 720)
    width, height = max(2, width // 2 * 2), max(2, height // 2 * 2)
    # The rate this app runs the project at is a whole number; the rate the
    # source frame counts are *in* is the project's exact one, 24000/1001 and
    # not 24, so the two are kept apart rather than one standing in for both.
    rate = float(project.frame_rate) if project.frame_rate else 30.0
    fps = int(round(rate))
    proj = {'format': FMT, 'version': VERSION, 'width': width, 'height': height,
            'fps': fps, 'tracks': []}

    roots = mvp_media_roots(path, extra_roots)
    cache, resolved = {}, {}
    report = {'path': path, 'name': os.path.basename(path),
              'app_version': project.app_version, 'fps': fps, 'size': (width, height),
              'duration': project.duration, 'tracks': len(project.tracks),
              'clips': 0, 'found': 0, 'missing': [], 'titles': 0, 'empty_titles': 0,
              'generated': 0, 'stretched': 0, 'notes': list(project.notes),
              'roots': roots}

    videos = [t for t in project.tracks if t.kind == 'video']
    audios = [t for t in project.tracks if t.kind == 'audio']
    for order, track in enumerate(videos + audios):
        # Track ids run bottom-up (V1 is the base video track, the one every
        # other video track composites over) because that is the convention
        # the rest of this app is written to.
        if track.kind == 'video':
            tid = f'V{len(videos) - order}'
        else:
            tid = f'A{order - len(videos) + 1}'
        name = ' / '.join(track.group + (track.name,))
        out = {'id': tid, 'kind': track.kind, 'name': name, 'clips': []}
        previous = None
        for clip in track.clips:
            report['clips'] += 1
            if clip.time_scale not in (0, 1.0):
                report['stretched'] += 1
            if clip.kind == 'title':
                new = _mvp_text_clip(clip)
                report['titles'] += 1
                if not (clip.title and clip.title.text):
                    report['empty_titles'] += 1
            elif clip.kind == 'generated':
                # A QuickShape, a colour, a QuickMovie's own background: there
                # is no file to find and never was, so this is not a gap.
                new = new_clip('', 'color', {'duration': max(0.04, clip.duration)})
                new['name'] = clip.name or 'Generated'
                new['color'] = '#55606e'
                report['generated'] += 1
            else:
                where = movieplus.resolve(clip, project.document_root)
                key = str(where or clip.raw_path or '')
                if key not in resolved:
                    resolved[key] = mvp_find_media(key, roots, cache) if key else None
                local = resolved[key]
                if local:
                    kind = 'audio' if clip.kind == 'audio' else (kind_for_path(local) or 'video')
                    new = new_clip(local, kind, {'duration': max(0.04, clip.duration)})
                    new['name'] = clip.name or os.path.basename(local)
                    new['in'] = round(clip.source_in, 3)
                    report['found'] += 1
                else:
                    new = _mvp_gap_clip(clip, where)
                    report['missing'].append(new['missing'])
            new['start'] = round(clip.start, 3)
            new['dur'] = round(max(0.04, clip.duration), 3)
            # How long the source is, for the trim handles and the waveform.
            # MoviePlus caches a frame count on each source, which is the real
            # answer where it has one; otherwise the clip's own end is the only
            # thing known to be inside the file.
            whole = clip.source_samples / rate if clip.kind == 'video' else 0.0
            new['src_dur'] = round(max(new['dur'], new['in'] + new['dur'], whole), 3)
            # A clip longer than its own file is not damage — MoviePlus holds
            # the last frame (`repeat_mode="Static"`) or starts it again, and
            # 16 of the 18 clips in his projects that outrun their source do
            # it on purpose. This app holds a last frame too, so say so;
            # without it those clips end early and the cut after them slides.
            if clip.repeat and whole and new['in'] + new['dur'] > whole + 0.05:
                new['freeze'] = {'hold': round(new['in'] + new['dur'] - whole, 3)}
                new['src_dur'] = round(whole, 3)
            if clip.opacity is not None:
                new['opacity'] = max(0.0, min(1.0, clip.opacity))
            if clip.reversed_:
                new['reverse'] = True
            # MoviePlus writes a cross-fade as two clips OVERLAPPING by its
            # length, which is exactly how this app's base track stitches one:
            # so the overlap becomes the transition, and the edit keeps its
            # total running time instead of growing by every fade in it.
            #
            # Only where the overlap fits inside both clips, though. 652 of the
            # 676 overlaps in his projects do; the other 24 are not fades at
            # all but clips genuinely stacked on one track — a 16-minute music
            # bed with a 13-second sound effect over it — and calling that a
            # 13-minute dissolve would be a worse answer than calling it
            # nothing. Those keep their positions and get no transition.
            overlap = (previous['start'] + previous['dur'] - new['start']) if previous else 0.0
            if 0.05 < overlap <= min(previous['dur'], new['dur']) + 0.01:
                named = clip.in_transition or clip.out_transition
                new['transition'] = {
                    'type': MVP_TRANSITIONS.get((named.name or '').lower(), 'fade')
                            if named else 'fade',
                    'dur': round(overlap, 3)}
            if track.kind == 'audio':
                # An audio transition in MoviePlus is a volume fade, and this
                # app has one of those per clip; a video one is the cross-fade
                # handled just above.
                if clip.in_transition:
                    new['fade_in'] = round(clip.in_transition.seconds, 3)
                if clip.out_transition:
                    new['fade_out'] = round(clip.out_transition.seconds, 3)
            out['clips'].append(new)
            previous = new
        proj['tracks'].append(out)

    # An empty project would leave the app with nothing to show and no track
    # to drop anything on, so give it the usual three. (None of Jan's are.)
    if not any(t['kind'] == 'video' for t in proj['tracks']):
        proj['tracks'].append({'id': 'V1', 'kind': 'video', 'name': 'Video', 'clips': []})
    if not any(t['kind'] == 'audio' for t in proj['tracks']):
        proj['tracks'].append({'id': 'A1', 'kind': 'audio', 'name': 'Audio', 'clips': []})
    report['missing_names'] = sorted({m['name'] for m in report['missing']})
    return proj, report


def mvp_gaps(proj):
    """Every named gap in a project, as (track, clip) pairs."""
    return [(t, c) for t in proj.get('tracks', [])
            for c in t.get('clips', []) if c.get('missing')]


#: How many files relinking will look at before it gives up on a folder. His
#: Seagate holds 1,350,540 of them, so "point at the drive" has to be a bounded
#: promise: this is a few seconds of walking, and pointing at the folder the
#: clips are actually in costs nothing like it.
MVP_RELINK_LIMIT = 400_000


def mvp_relink_index(folder, wanted, limit=MVP_RELINK_LIMIT, tick=None):
    """Walk ``folder`` once, collecting every path whose name is ``wanted``.

    Returns ``{lowercase name: [paths]}``. One walk for the whole project
    rather than one per gap, because the gaps are many (114 of his missing
    files are narration takes from one folder) and the folder is big.

    ``tick(count)`` is called as it goes and may return False to stop, which is
    what lets the dialog have a Cancel button that works.
    """
    found, seen = {}, 0
    for base, dirs, files in os.walk(folder, followlinks=False):
        dirs.sort()
        for name in files:
            seen += 1
            key = name.lower()
            if key in wanted:
                found.setdefault(key, []).append(os.path.join(base, name))
        if tick and not tick(seen):
            break
        if seen >= limit:
            break
    return found


def mvp_relink(proj, folder, tick=None):
    """Fill in every named gap in ``proj`` that can be found under ``folder``.

    Returns ``(relinked, remaining)``. This is Jan plugging in the drive and
    saying "they're in there somewhere", so unlike the import itself it looks
    *recursively* — his clips are nested six folders deep inside a Seagate
    Dashboard backup, which no amount of guessing at search roots would reach.

    Where a name turns up more than once the one whose folder matches most of
    the original Windows path wins. ``credits.mvp`` alone exists in four of his
    project folders; picking the first match found would be picking at random.
    """
    gaps = mvp_gaps(proj)
    wanted = {(c['missing'].get('name') or '').lower() for _t, c in gaps}
    wanted.discard('')
    index = mvp_relink_index(folder, wanted, tick=tick)
    relinked = 0
    for _track, clip in gaps:
        gap = clip['missing']
        candidates = index.get((gap.get('name') or '').lower()) or []
        if not candidates:
            continue
        local = max(candidates, key=lambda p: _mvp_tail_match(p, gap.get('was') or gap.get('path')))
        clip['src'] = local
        clip['kind'] = ('audio' if gap.get('kind') == 'audio'
                        else (kind_for_path(local) or 'video'))
        clip['color'] = '#3366cc'
        clip.pop('missing', None)
        relinked += 1
    return relinked, len(gaps) - relinked


def _mvp_tail_match(local, windows_path):
    """How many trailing path segments ``local`` and ``windows_path`` share."""
    a = [p.lower() for p in str(local).replace('\\', '/').split('/') if p]
    b = [p.lower() for p in str(windows_path or '').replace('\\', '/').split('/') if p]
    shared = 0
    while shared < min(len(a), len(b)) and a[-1 - shared] == b[-1 - shared]:
        shared += 1
    return shared


def mvp_summary(report):
    """What one import found and what it lost, for the dialog after it."""
    name = report['name']
    width, height = report['size']
    lines = [f'<b>{name}</b> opened on the timeline.', '',
             f"{report['clips']} clip(s) across {report['tracks']} track(s) — "
             f"{_mvp_hms(report['duration'])}, {width}×{height} at {report['fps']} fps"
             f" (MoviePlus {report['app_version'] or '?'})."]
    if report['titles']:
        lines.append(f"{report['titles']} on-screen title(s) came across with their words.")
    if report['generated']:
        lines.append(f"{report['generated']} generated source(s) (QuickShapes, colour "
                     'backgrounds) became plain colour clips.')
    if report['stretched']:
        lines.append(f"{report['stretched']} clip(s) were time-stretched in MoviePlus; "
                     'they are in the right place at normal speed.')
    missing = report['missing']
    if missing:
        names = report['missing_names']
        lines += ['', f'<b>{len(missing)} clip(s) could not be found</b> — '
                  f'{len(names)} distinct file(s). They are on the timeline as named '
                  'gaps, in the right places and the right lengths, so the edit is '
                  'intact and you can see what was where:',
                  '<ul>' + ''.join(f'<li>{n}</li>' for n in names[:8])
                  + (f'<li>… and {len(names) - 8} more</li>' if len(names) > 8 else '')
                  + '</ul>',
                  'If the drive they were on is here, use <b>File ▸ Relink missing '
                  'media…</b> and point at it.']
    else:
        lines += ['', 'Every clip it points at was found.']
    for note in report['notes']:
        lines.append(f'<i>{note}</i>')
    return '<br>'.join(lines)


def _mvp_hms(seconds):
    seconds = int(round(seconds or 0))
    return f'{seconds // 60}m {seconds % 60:02d}s'


# ===================================================================== render engine
class RenderWorker(QThread):
    progress = Signal(int, str)   # percent, message
    done = Signal(bool, str)      # ok, message/path

    def __init__(self, proj, outpath, preview=False, out_h=None, crf=20,
                 preset='mp4', square=False, parent=None):
        super().__init__(parent)
        self.proj = proj
        self.outpath = outpath
        self.preview = preview
        self.out_h = out_h      # export resolution override (height); width scales to keep AR
        self.crf = crf          # x264 quality for the final encode (lower = better)
        self.preset = preset    # export format/preset key (see export_args)
        self.square = square    # force a square frame (social presets)
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def _run_ff(self, args):
        if self._cancel:
            raise RuntimeError('cancelled')
        r = subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error'] + args,
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or 'ffmpeg failed')[-800:])

    def _stabilize_vf(self, clip, idx, tmp, ss, src_t):
        """Two-pass vidstab: run vidstabdetect over the used source range to write a
        transforms file, then return a `vidstabtransform` fragment to append to the
        clip's video chain. Returns '' if vidstab is unavailable or the clip has no
        (un-muted) stabilize adjustment. Failures are swallowed → no stabilisation."""
        entry = stabilize_entry(clip)
        if not entry or clip.get('kind') != 'video':
            return ''
        trf = os.path.join(tmp, f'stab{idx}.trf')
        smooth = max(1, int(_num(entry, 'smoothing', 10.0, 1.0, 60.0)))
        try:
            r = subprocess.run(
                [FFMPEG, '-y', '-hide_banner', '-loglevel', 'error',
                 '-ss', f'{ss:.3f}', '-t', f'{src_t:.3f}', '-i', clip['src'],
                 '-vf', f"vidstabdetect=shakiness=6:accuracy=12:result={_ff_path(trf)}",
                 '-f', 'null', '-'],
                capture_output=True, text=True)
            if r.returncode != 0 or not os.path.isfile(trf):
                return ''
        except Exception:
            return ''
        return (f"vidstabtransform=input={_ff_path(trf)}:smoothing={smooth}"
                f":crop=black:zoom=0:optzoom=1")

    def run(self):
        try:
            if not FFMPEG:
                raise RuntimeError('ffmpeg is not installed.')
            path = self._render()
            self.done.emit(True, path)
        except Exception as e:
            self.done.emit(False, str(e))

    # -- helpers for dimensions ------------------------------------------------
    def _dims(self):
        p = self.proj
        W, H, FPS = int(p['width']), int(p['height']), int(p['fps'])
        if self.preview:
            # half-ish resolution, keep even numbers
            W = max(160, (W // 2) // 2 * 2)
            H = max(90, (H // 2) // 2 * 2)
        elif self.out_h and self.out_h != H:
            W = max(160, int(round(W * self.out_h / H)) // 2 * 2)
            H = int(self.out_h) // 2 * 2
        if self.square and not self.preview:   # social square presets (e.g. Instagram 1080²)
            side = (self.out_h or H) // 2 * 2
            W = H = max(160, side)
        return W, H, FPS

    def _vf_fit(self, W, H):
        return (f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
                f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1")

    def _cg_png(self, clip, tmp, W, H):
        """Render a generated-clip (solid/gradient/shape) frame to a PNG in the render
        tmp dir and return its path, so it can be fed to ffmpeg exactly like an image
        input. Shapes keep alpha (PNG) for transparent overlays."""
        img = render_cg_frame(cg_descriptor(clip), W, H)
        path = os.path.join(tmp, f"cg_{clip['id']}.png")
        img.save(path, 'PNG')
        return path

    def _mask_png(self, clip, tmp, W, H):
        """Render a clip's reveal-mask (shape/gradient) to a greyscale PNG in the render
        tmp dir and return its path, to be fed to ffmpeg as the alpha for alphamerge."""
        img = render_mask_frame(clip['mask'], W, H)
        path = os.path.join(tmp, f"mask_{clip['id']}.png")
        img.save(path, 'PNG')
        return path

    def _video_track(self):
        # The BASE video track is the bottom-most one = the LAST video track in the
        # list (tracks are ordered top→bottom). Earlier video tracks composite over it.
        # For the default project [V2, V1, A1] this is V1, as before.
        vids = [t for t in self.proj['tracks'] if t['kind'] == 'video']
        return vids[-1] if vids else {'clips': []}

    # -- normalise one base-track clip to a WxH@fps segment --------------------
    def _norm_segment(self, clip, idx, tmp, W, H, FPS):
        out = os.path.join(tmp, f'seg{idx}.mp4')
        dur = max(0.05, float(clip['dur']))   # full timeline length (incl. any freeze hold)
        # freeze: tpad holds the last frame; the input only supplies the body (dur - hold)
        frz, src_dur = freeze_vf(clip, dur)
        speed = float(clip.get('speed', 1.0) or 1.0)
        extra = clip_extra_vf(clip)
        crop = crop_vf(clip) if clip['kind'] in ('video', 'image') else None
        tf = transform_vf(clip, W, H) if clip['kind'] != 'text' else None
        vf = ((crop + ',') if crop else '') + self._vf_fit(W, H)
        if tf:
            vf += ',' + tf
        if extra:
            vf += ',' + ','.join(extra)
        if speed != 1.0 and clip['kind'] in ('video',):
            vf += f",setpts=PTS/{speed:.4f}"
        vf += f",fps={FPS},format=yuv420p"
        if clip.get('reverse') and clip['kind'] in ('video', 'image', 'color'):
            vf += ",reverse"
        # freeze-frame: hold the last frame for N extra seconds (grows the clip length)
        if frz:
            vf += ',' + frz
        fi, fo = float(clip.get('fade_in', 0)), float(clip.get('fade_out', 0))
        if fi > 0:
            vf += f",fade=t=in:st=0:d={fi:.3f}"
        if fo > 0:
            vf += f",fade=t=out:st={max(0,dur-fo):.3f}:d={fo:.3f}"
        kind = clip['kind']
        if kind == 'color':
            cg = cg_descriptor(clip)
            if cg.get('type') == 'solid':   # back-compat: plain colour via lavfi source
                args = ['-f', 'lavfi', '-t', f'{src_dur:.3f}',
                        '-i', f"color=c={cg.get('color','#3366cc')}:s={W}x{H}:r={FPS}", '-vf', vf]
            else:   # gradient / shape → rendered PNG, looped like an image input.
                # On the base track a transparent shape is flattened onto black by _vf_fit.
                png = self._cg_png(clip, tmp, W, H)
                args = ['-loop', '1', '-t', f'{src_dur:.3f}', '-i', png, '-vf', vf]
        elif kind == 'image':
            kb = clip.get('kenburns')
            if kb:
                # Ken Burns: zoompan over the clip duration, with an optional pan direction
                z = float(kb.get('zoom', 1.3))
                frames = max(1, int(src_dur * FPS))
                zexpr = f"min(zoom+{(z-1)/frames:.6f},{z})"
                zkfs = clip_kfs(clip, 'kb_zoom')
                if zkfs:   # N-point zoom keyframes drive z directly (on = output frame)
                    zkfs = [(t * FPS, v, e) for (t, v, e) in zkfs]
                    zexpr = kf_expr(zkfs, var='on', t0=0.0)
                pan = kb.get('pan', 'in')
                # x/y expressions pan across the over-scanned frame as it zooms
                xmid, ymid = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
                xexpr, yexpr = xmid, ymid
                if pan == 'left':
                    xexpr = f"(iw-iw/zoom)*(1-on/{frames})"
                elif pan == 'right':
                    xexpr = f"(iw-iw/zoom)*(on/{frames})"
                elif pan == 'up':
                    yexpr = f"(ih-ih/zoom)*(1-on/{frames})"
                elif pan == 'down':
                    yexpr = f"(ih-ih/zoom)*(on/{frames})"
                cpre = (crop + ',') if crop else ''
                vf = (f"{cpre}scale={W*4}:{H*4}:force_original_aspect_ratio=increase,"
                      f"crop={W*4}:{H*4},"
                      f"zoompan=z='{zexpr}':d={frames}:x='{xexpr}':y='{yexpr}':"
                      f"s={W}x{H}:fps={FPS}")
                if extra:
                    vf += ',' + ','.join(extra)
                vf += ",format=yuv420p"
                if clip.get('reverse'):
                    vf += ",reverse"
                if frz:
                    vf += ',' + frz
                if fi > 0:
                    vf += f",fade=t=in:st=0:d={fi:.3f}"
                if fo > 0:
                    vf += f",fade=t=out:st={max(0,dur-fo):.3f}:d={fo:.3f}"
            args = ['-loop', '1', '-t', f'{src_dur:.3f}', '-i', clip['src'], '-vf', vf]
        elif kind == 'text':
            txt = clip['text']
            bg = txt.get('bg') or '#000000'
            args = ['-f', 'lavfi', '-t', f'{src_dur:.3f}', '-i', f"color=c={bg}:s={W}x{H}:r={FPS}",
                    '-vf', self._drawtext_vf(txt, W, H, t0=0.0, dur=src_dur)]
        else:  # video
            ss = float(clip.get('in', 0))
            src_t = src_dur * speed  # at 2× speed we consume twice the source for the same output
            stab = self._stabilize_vf(clip, idx, tmp, ss, src_t)
            if stab:
                vf = stab + ',' + vf
            args = ['-ss', f'{ss:.3f}', '-t', f'{src_t:.3f}', '-i', clip['src'], '-vf', vf]
        preset = 'ultrafast'
        self._run_ff(args + ['-an', '-c:v', 'libx264', '-preset', preset, '-pix_fmt', 'yuv420p',
                             '-r', str(FPS), out])
        return out, dur

    def _drawtext_vf(self, txt, W, H, t0=0.0, dur=4.0):
        content = _dt_escape(txt.get('content', ''))
        size = int(txt.get('size', 64))
        col = txt.get('color', '#ffffff').lstrip('#')
        font = _font_variant(txt.get('bold'), txt.get('italic'), txt.get('font'))
        xbase = {'left': 'w*0.06', 'center': '(w-text_w)/2', 'right': 'w*0.94-text_w'}.get(txt.get('x'), '(w-text_w)/2')
        ybase = {'top': 'h*0.08', 'center': '(h-text_h)/2', 'bottom': 'h*0.88-text_h'}.get(txt.get('y'), '(h-text_h)/2')
        # Animation: a title may carry a single legacy 'anim' (drives entrance, + fade also
        # drives exit) OR a separate 'anim_in' / 'anim_out'. When either split field is
        # present it supersedes 'anim'. Each contribution animates x / y / fontsize / alpha
        # over the clip-local time T, inside the entrance [0,AD] or exit [d-AD,d] window.
        anim = txt.get('anim', 'none')
        anim_in = txt.get('anim_in'); anim_out = txt.get('anim_out')
        split = bool(anim_in) or bool(anim_out)
        if not split:
            anim_in = anim
            anim_out = anim if anim == 'fade' else 'none'   # legacy fade also faded out
        d = max(0.4, float(dur)); AD = min(0.6, d / 2)
        T = f"(t-{t0:.3f})"
        TO = f"({d:.3f}-{T})"              # time remaining (0 at clip end)
        fs = f"{size}"                     # fontsize may become a time expression
        x_expr, y_expr, alpha_expr = xbase, ybase, None
        # ----- entrance (progress pin = min(1, T/AD)) -----
        pin = f"min(1,{T}/{AD})"
        if anim_in == 'fade':
            alpha_expr = f"min(1,{T}/{AD})"
        elif anim_in == 'slideL':
            x_expr = f"if(lt({T},{AD}),(0-text_w)+(({xbase})+text_w)*({pin}),{xbase})"
        elif anim_in == 'slideR':
            x_expr = f"if(lt({T},{AD}),w+(({xbase})-w)*({pin}),{xbase})"
        elif anim_in == 'slideU':
            y_expr = f"if(lt({T},{AD}),h+(({ybase})-h)*({pin}),{ybase})"
        elif anim_in == 'typewriter':
            # left-to-right wipe: the text emerges from behind the frame's left edge
            x_expr = f"if(lt({T},{AD}),(({xbase})-text_w)+text_w*({pin}),{xbase})"
        elif anim_in == 'zoom':
            fs = f"if(lt({T},{AD}),max(1,{size}*({pin})),{size})"
        elif anim_in == 'bounce':
            # drop in from above with an eased overshoot settle
            y_expr = (f"if(lt({T},{AD}),({ybase})-(h*0.4)*(1-({pin}))"
                      f"*cos(6.2832*({pin})),{ybase})")
        elif anim_in == 'pop':
            # overshoot past full size then settle (scale bounce on fontsize)
            fs = f"if(lt({T},{AD}),max(1,{size}*(1.0+0.6*sin(3.1416*({pin})))*{pin}),{size})"
        # ----- exit (progress pout = min(1, TO/AD), 1 at start of exit → 0 at end) -----
        pout = f"min(1,{TO}/{AD})"
        if anim_out == 'fade':
            fin = alpha_expr or '1'
            alpha_expr = f"min({fin},max(0,{pout}))"
        elif anim_out == 'slideL':
            x_expr = f"if(gt({T},{d-AD:.3f}),({xbase})-(({xbase})+text_w)*(1-({pout})),{x_expr})"
        elif anim_out == 'slideR':
            x_expr = f"if(gt({T},{d-AD:.3f}),({xbase})+(w-({xbase}))*(1-({pout})),{x_expr})"
        elif anim_out == 'slideU':
            y_expr = f"if(gt({T},{d-AD:.3f}),({ybase})-(({ybase})+text_h)*(1-({pout})),{y_expr})"
        elif anim_out == 'zoom':
            fs = f"if(gt({T},{d-AD:.3f}),max(1,{size}*({pout})),{fs})"
        elif anim_out == 'pop':
            fs = f"if(gt({T},{d-AD:.3f}),max(1,{size}*(1.0+0.4*(1-({pout})))*({pout})),{fs})"
        # rolling / crawling credits override the static position with a time ramp.
        # (uses local clip time T so overlay-track titles scroll from their own start)
        scroll = txt.get('scroll', 'none')
        if scroll in ('roll', 'crawl'):
            spd = float(txt.get('scroll_speed', 0) or 0)
            sx, sy = scroll_title_expr(scroll, xbase, ybase, W, H, d, spd)
            x_expr = sx.replace('*t', f'*{T}'); y_expr = sy.replace('*t', f'*{T}')
        parts = [f"drawtext=fontfile='{_ff_path(font)}'", f"text='{content}'", f"fontsize={fs}",
                 f"fontcolor=#{col}", f"x='{x_expr}'", f"y='{y_expr}'"]
        if alpha_expr:
            parts.append(f"alpha='{alpha_expr}'")
        ow = int(txt.get('outline', 0) or 0)
        if ow > 0:
            parts.append(f"borderw={ow}:bordercolor=black")
        if txt.get('box'):
            parts.append("box=1:boxcolor=black@0.5:boxborderw=18")
        elif not ow:
            parts.append("shadowcolor=black@0.6:shadowx=2:shadowy=2")
        return ":".join(parts)

    # -- stitch base-track segments into one video ----------------------------
    def _render(self):
        W, H, FPS = self._dims()
        total = max(0.1, project_duration(self.proj))
        tmp = tempfile.mkdtemp(prefix='justmovie_')
        try:
            vt = self._video_track()
            clips = sorted([c for c in vt['clips']], key=lambda c: c['start'])
            self.progress.emit(2, 'Preparing the main video track…')
            if not clips:
                base = os.path.join(tmp, 'base.mp4')
                self._run_ff(['-f', 'lavfi', '-t', f'{total:.3f}', '-i',
                              f'color=c=black:s={W}x{H}:r={FPS}', '-c:v', 'libx264',
                              '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', base])
            else:
                base = self._stitch(clips, tmp, W, H, FPS, total)
            self.progress.emit(55, 'Adding titles and overlays…')
            composited = self._overlays(base, tmp, W, H, FPS)
            self.progress.emit(78, 'Mixing audio…')
            audio = self._audio(tmp, total)
            self.progress.emit(90, 'Finishing the movie…')
            final = self.outpath
            os.makedirs(os.path.dirname(final) or '.', exist_ok=True)
            # preview copies (fast); export re-encodes per the chosen format/preset.
            # export_args returns both video + audio codec args; '+faststart' is only
            # meaningful for MP4/MOV so apply it conditionally.
            _ext, enc = export_args(self.preset, self.crf)
            faststart = ['-movflags', '+faststart'] if self.outpath.lower().endswith(('.mp4', '.mov')) else []
            if self.preview:
                venc, aenc = ['-c:v', 'copy'], ['-c:a', 'aac', '-b:a', '192k']
                faststart = ['-movflags', '+faststart']
            else:
                # split enc into its video args (up to the first -c:a) and audio args
                ai = enc.index('-c:a')
                venc, aenc = enc[:ai], enc[ai:]
            # chapter metadata from chapter-flagged markers → extra -i + -map_metadata
            cmeta = build_chapters_metadata(self.proj.get('markers', []), total)
            chap_in, chap_map = [], []
            if cmeta:
                cpath = os.path.join(tmp, 'chapters.txt')
                with open(cpath, 'w') as fh:
                    fh.write(cmeta)
                chap_in = ['-i', cpath]
            if audio:
                if cmeta:
                    chap_map = ['-map_metadata', '2']   # chapters are input #2 (v=0, a=1, meta=2)
                self._run_ff(['-i', composited, '-i', audio, *chap_in,
                              '-map', '0:v:0', '-map', '1:a:0', *chap_map,
                              *venc, *aenc,
                              '-t', f'{total:.3f}', *faststart, final])
            else:
                if cmeta:
                    chap_map = ['-map_metadata', '1']   # chapters are input #1 (v=0, meta=1)
                self._run_ff(['-i', composited, *chap_in, '-an', *chap_map, *venc,
                              '-t', f'{total:.3f}', *faststart, final])
            self.progress.emit(100, 'Done')
            return final
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _stitch(self, clips, tmp, W, H, FPS, total):
        """Normalise each clip, honour gaps with black, then concat/xfade together."""
        segs = []          # list of (path, dur)
        cursor = 0.0
        for i, c in enumerate(clips):
            gap = c['start'] - cursor
            if gap > 0.05:
                g = os.path.join(tmp, f'gap{i}.mp4')
                self._run_ff(['-f', 'lavfi', '-t', f'{gap:.3f}', '-i',
                              f'color=c=black:s={W}x{H}:r={FPS}', '-an', '-c:v', 'libx264',
                              '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-r', str(FPS), g])
                segs.append((g, gap, 'none', 0.0))
            seg, dur = self._norm_segment(c, i, tmp, W, H, FPS)
            tr = c.get('transition') or {'type': 'none', 'dur': 0}
            # a transition only applies when this clip butts directly against the previous one
            applies = tr.get('type', 'none') != 'none' and gap <= 0.05 and segs
            segs.append((seg, dur, tr.get('type') if applies else 'none',
                         float(tr.get('dur', 1.0)) if applies else 0.0))
            self.progress.emit(5 + int(45 * (i + 1) / len(clips)), f'Rendering clip {i+1} of {len(clips)}…')
            cursor = c['start'] + dur

        if len(segs) == 1 and segs[0][2] == 'none':
            return segs[0][0]
        if all(s[2] == 'none' for s in segs):
            listf = os.path.join(tmp, 'concat.txt')
            with open(listf, 'w') as fh:
                for p, *_ in segs:
                    fh.write(f"file '{p}'\n")
            out = os.path.join(tmp, 'base.mp4')
            self._run_ff(['-f', 'concat', '-safe', '0', '-i', listf, '-c', 'copy', out])
            return out
        # build an xfade/concat chain in one filter_complex. xfade/concat require all
        # inputs to share a timebase + fps, so normalise each with settb/fps first.
        inputs = []
        for p, *_ in segs:
            inputs += ['-i', p]
        fc = []
        for i in range(len(segs)):
            fc.append(f"[{i}:v]fps={FPS},format=yuv420p,setsar=1,settb=AVTB[v{i}]")
        cur = '[v0]'
        cur_dur = segs[0][1]
        for i in range(1, len(segs)):
            _, dur, ttype, tdur = segs[i]
            lbl = f'[x{i}]'
            if ttype != 'none' and tdur > 0:
                tdur = min(tdur, cur_dur - 0.05, dur - 0.05)
                tdur = max(0.1, tdur)
                offset = max(0.0, cur_dur - tdur)
                fc.append(f"{cur}[v{i}]xfade=transition={ttype}:duration={tdur:.3f}:offset={offset:.3f}{lbl}")
                cur_dur = cur_dur + dur - tdur
            else:
                fc.append(f"{cur}[v{i}]concat=n=2:v=1:a=0{lbl}")
                cur_dur = cur_dur + dur
            cur = lbl
        out = os.path.join(tmp, 'base.mp4')
        self._run_ff(inputs + ['-filter_complex', ';'.join(fc), '-map', cur,
                              '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p',
                              '-r', str(FPS), out])
        return out

    def _overlays(self, base, tmp, W, H, FPS):
        """Composite every video track ABOVE the base onto it (text drawtext + image/
        video/colour PiP). Video tracks stack bottom→top: the base is the last video
        track; each higher track is overlaid in order from the one just above the base
        up to the topmost. Each clip carries its TRACK's opacity (multiplied into alpha)
        and blend mode (applied to the whole track). For the default project (one
        overlay track V2 at opacity 1.0 / blend 'normal') this reduces exactly to the
        previous single flat start-sorted overlay pass."""
        vids = [t for t in self.proj['tracks'] if t['kind'] == 'video']
        # video Mute/Solo: a muted video track is hidden; if any video track is soloed,
        # only soloed video tracks composite (non-soloed ones are skipped).
        vsolo = any(t.get('solo') for t in vids)
        def _vis(t):
            return not t.get('mute') and (not vsolo or t.get('solo'))
        # Video Groups: a group multiplies its composite opacity into every member track
        # and (if set) overrides the member tracks' blend mode. Group id → group dict.
        groups = {g['id']: g for g in (self.proj.get('groups') or []) if isinstance(g, dict) and g.get('id')}
        def _group_of(tid):
            for g in groups.values():
                if tid in (g.get('track_ids') or []):
                    return g
            return None
        # base = vids[-1]; higher tracks = vids[:-1], composited bottom→top = reversed.
        over = []   # list of (clip, track_opacity, track_blend), in compositing order
        for t in reversed(vids[:-1]):
            if not _vis(t):
                continue
            top = float(t.get('opacity', 1.0) or 1.0)
            tbl = t.get('blend', 'normal') or 'normal'
            grp = _group_of(t.get('id'))
            if grp is not None:
                top *= float(grp.get('opacity', 1.0) or 1.0)
                gbl = grp.get('blend', 'normal') or 'normal'
                if gbl != 'normal':
                    tbl = gbl
            for c in sorted(t['clips'], key=lambda c: c['start']):
                over.append((c, top, tbl))
        if not over:
            return base
        inputs = ['-i', base]
        fc = []
        cur = '[0:v]'
        idx = 1       # label sequence (unique [pN]/[oN]); one per composited clip
        nin = 1       # next ffmpeg input index (0 = base); a masked clip consumes two
        for c, trk_op, trk_blend in over:
            s, e = c['start'], c['start'] + c['dur']
            enable = f"enable='between(t,{s:.3f},{e:.3f})'"
            if c['kind'] == 'text':
                lbl = f'[o{idx}]'
                fc.append(f"{cur}{self._drawtext_vf(c['text'], W, H, t0=s, dur=c['dur'])}:{enable}{lbl}")
                cur = lbl
                continue
            # image / video / colour PiP overlay
            pip = c.get('pip') or {'x': 0.0, 'y': 0.0, 'scale': 1.0}
            scale = float(pip.get('scale', 1.0))
            ow, oh = max(2, int(W * scale) // 2 * 2), max(2, int(H * scale) // 2 * 2)
            speed = float(c.get('speed', 1.0) or 1.0)
            cii = nin         # this clip's main video input index
            if c['kind'] == 'image':
                inputs += ['-loop', '1', '-t', f'{c["dur"]:.3f}', '-itsoffset', f'{s:.3f}', '-i', c['src']]
            elif c['kind'] == 'color':
                cg = cg_descriptor(c)
                if cg.get('type') == 'solid':
                    inputs += ['-f', 'lavfi', '-t', f'{c["dur"]:.3f}', '-itsoffset', f'{s:.3f}',
                               '-i', f"color=c={cg.get('color','#3366cc')}:s={ow}x{oh}:r={FPS}"]
                else:   # gradient / shape overlay → rendered PNG (full project size)
                    png = self._cg_png(c, tmp, W, H)
                    inputs += ['-loop', '1', '-t', f'{c["dur"]:.3f}', '-itsoffset', f'{s:.3f}', '-i', png]
            else:
                inputs += ['-ss', f'{c.get("in",0):.3f}', '-t', f'{c["dur"]*speed:.3f}',
                           '-itsoffset', f'{s:.3f}', '-i', c['src']]
            nin += 1
            # reveal mask (shape/gradient PNG, or 'luma' = clip's own luminance). Feed the
            # mask image as its own input so it can be alphamerged onto the clip's alpha.
            mask = c.get('mask')
            mkind = mask.get('kind') if isinstance(mask, dict) else None
            mii = None
            if mkind in ('shape', 'gradient'):
                mpng = self._mask_png(c, tmp, W, H)
                inputs += ['-loop', '1', '-t', f'{c["dur"]:.3f}', '-itsoffset', f'{s:.3f}', '-i', mpng]
                mii = nin; nin += 1
            # effective blend: the clip's own blend wins; otherwise the TRACK's blend.
            # At the default track blend ('normal') this is exactly the clip's blend.
            blend = c.get('blend', 'normal')
            if blend == 'normal' and trk_blend != 'normal':
                blend = trk_blend
            cg_alpha = c['kind'] == 'color' and cg_needs_alpha(c)  # transparent shape overlay
            full = blend != 'normal' or cg_alpha   # blend / transparent-shape composite full-frame
            xkfs, ykfs = clip_kfs(c, 'pip_x'), clip_kfs(c, 'pip_y')
            skfs = clip_kfs(c, 'pip_scale') if not full else []
            sw, sh = (W, H) if full else (ow, oh)
            if skfs:   # animated scale: fit to full frame, then rescale per-frame below
                sw, sh = W, H
            cpre = (crop_vf(c) + ',') if (c['kind'] in ('video', 'image') and c.get('crop')) else ''
            pre = f"[{cii}:v]{cpre}scale={sw}:{sh}:force_original_aspect_ratio={'disable' if full else 'decrease'},setsar=1"
            if skfs:   # per-frame scale: v is the scale fraction (1.0 = full frame)
                sexpr = kf_expr(skfs, var='t', t0=s)
                pre += (f",scale=w='trunc(iw*({sexpr})/2)*2':h='trunc(ih*({sexpr})/2)*2':eval=frame")
            if speed != 1.0 and c['kind'] == 'video':
                pre += f",setpts=PTS/{speed:.4f}"
            if c['kind'] == 'video':
                stab = self._stabilize_vf(c, f'o{idx}', tmp, float(c.get('in', 0)), c['dur'] * speed)
                if stab:
                    pre += ',' + stab
            for frag in clip_extra_vf(c):
                pre += ',' + frag
            if c.get('chroma'):
                ck = c['chroma']
                col = ck.get('color', '#00ff00').lstrip('#')
                sim = float(ck.get('similarity', 0.25))
                pre += f",chromakey=0x{col}:{sim}:0.1"
            # alpha: constant opacity and/or fade in/out (real overlay opacity animation).
            # The TRACK's opacity multiplies into the clip's own opacity (and into any
            # opacity keyframe expression); at track opacity 1.0 this is a no-op, so the
            # emitted filters are byte-identical to the per-clip-only path.
            op = float(c.get('opacity', 1.0) or 1.0) * trk_op
            fi, fo = float(c.get('fade_in', 0)), float(c.get('fade_out', 0))
            opkfs = clip_kfs(c, 'opacity')
            if opkfs:   # N-point opacity keyframes supersede constant + fades.
                # colorchannelmixer can't take a time expr -> drive the alpha plane via
                # geq (T = frame time in seconds); multiply the existing alpha by the kf.
                oe = kf_expr(opkfs, var='T', t0=s)
                if trk_op < 1.0:
                    oe = f"({oe})*{trk_op:.3f}"
                pre += (",format=yuva420p,geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
                        f"a='alpha(X,Y)*({oe})'")
            elif op < 1.0 or fi > 0 or fo > 0:
                pre += ",format=yuva420p"
                if op < 1.0:
                    pre += f",colorchannelmixer=aa={op:.3f}"
                if fi > 0:
                    pre += f",fade=t=in:alpha=1:st={s:.3f}:d={fi:.3f}"
                if fo > 0:
                    pre += f",fade=t=out:alpha=1:st={max(s,e-fo):.3f}:d={fo:.3f}"
            if cg_alpha and 'yuva420p' not in pre:
                pre += ",format=yuva420p"   # keep the shape's transparency for overlay
            if mkind and 'yuva420p' not in pre:
                pre += ",format=yuva420p"   # mask needs an alpha plane to multiply into
            plbl = f'[p{idx}]'
            if mkind:
                # Multiply the clip's existing alpha (chroma/opacity/fades) by the reveal
                # mask, so mask AND chroma both apply. shape/gradient use a PNG input;
                # 'luma' derives the mask from the clip's own luminance.
                clbl = f'[c{idx}]'
                fc.append(pre + clbl)   # clip with its pre-mask alpha
                if mkind == 'luma':
                    # the clip's luminance as the mask: extractplanes Y, scale to full
                    fc.append(f"{clbl}split[cm{idx}][cs{idx}]")
                    fc.append(f"[cm{idx}]format=gray,extractplanes=y[ml{idx}]")
                    msrc = f"[ml{idx}]"; cstream = f"[cs{idx}]"
                else:
                    fc.append(f"[{mii}:v]scale={W}:{H},format=gray[ml{idx}]")
                    msrc = f"[ml{idx}]"; cstream = clbl
                # new alpha = clip alpha × mask; re-merge onto the clip's colour.
                fc.append(f"{cstream}split[ck{idx}][ca{idx}]")
                fc.append(f"[ca{idx}]alphaextract[cae{idx}]")
                fc.append(f"[cae{idx}]{msrc}blend=all_mode=multiply[na{idx}]")
                fc.append(f"[ck{idx}][na{idx}]alphamerge{plbl}")
            else:
                fc.append(pre + plbl)
            lbl = f'[o{idx}]'
            if blend != 'normal':
                fc.append(f"{cur}{plbl}blend=all_mode={blend}:{enable}{lbl}")
            elif cg_alpha:   # transparent shape: alpha-aware full-frame overlay at 0,0
                fc.append(f"{cur}{plbl}overlay=x=0:y=0:{enable}{lbl}")
            else:
                # position: N-point keyframes (pip_x/pip_y) supersede the 2-point 'to',
                # which supersedes the constant. x/y keyframe values are 0..1 fractions.
                to = pip.get('to')
                px0, py0 = float(pip.get('x', 0.5)), float(pip.get('y', 0.5))
                if xkfs:
                    x = f"(W-w)*({kf_expr(xkfs, var='t', t0=s)})"
                elif to:
                    px1 = float(to.get('x', px0))
                    frac = f"clip((t-{s:.3f})/{max(0.05,c['dur']):.3f},0,1)"
                    x = f"(W-w)*({px0:.4f}+({px1-px0:.4f})*{frac})"
                else:
                    x = f"(W-w)*{px0:.4f}"
                if ykfs:
                    y = f"(H-h)*({kf_expr(ykfs, var='t', t0=s)})"
                elif to:
                    py1 = float(to.get('y', py0))
                    frac = f"clip((t-{s:.3f})/{max(0.05,c['dur']):.3f},0,1)"
                    y = f"(H-h)*({py0:.4f}+({py1-py0:.4f})*{frac})"
                else:
                    y = f"(H-h)*{py0:.4f}"
                fc.append(f"{cur}{plbl}overlay=x='{x}':y='{y}':{enable}{lbl}")
            cur = lbl
            idx += 1
        out = os.path.join(tmp, 'comp.mp4')
        self._run_ff(inputs + ['-filter_complex', ';'.join(fc), '-map', cur,
                              '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p',
                              '-r', str(FPS), out])
        return out

    def _audio(self, tmp, total):
        """Collect audio from every audio-bearing clip, place at its start, mix."""
        srcs = []       # clip dicts that carry audio
        src_track = []  # parallel: the track id each src came from (for ducking)
        src_bus = []    # parallel: the target-bus id each src routes to (buses mixdown)
        # Solo/Mute: if ANY track is soloed, only soloed tracks play; muted tracks are
        # always silent. (clip['mute'] silences an individual clip — C4.)
        soloed = any(t.get('solo') for t in self.proj['tracks'])
        for t in self.proj['tracks']:
            if t.get('mute') or (soloed and not t.get('solo')):
                continue
            for c in t['clips']:
                k = c['kind']
                if k in ('image', 'text', 'color'):
                    continue
                if c.get('mute'):
                    continue
                if k == 'video' and not ffprobe_info(c['src'])['has_audio']:
                    continue
                if float(c.get('volume', 1.0)) <= 0:
                    continue
                srcs.append(c); src_track.append(t.get('id'))
                src_bus.append(t.get('target_bus'))
        if not srcs:
            return None
        inputs = []
        fc = []
        labels = []
        for i, c in enumerate(srcs):
            ss, dur, start = float(c.get('in', 0)), float(c['dur']), float(c['start'])
            vol, fi, fo = float(c.get('volume', 1.0)), float(c.get('fade_in', 0)), float(c.get('fade_out', 0))
            speed = float(c.get('speed', 1.0) or 1.0)
            pan = float(c.get('pan', 0.0) or 0.0)
            hold = freeze_hold(c)
            body = max(0.05, dur - hold)   # audio only exists for the body; the hold is silent
            inputs += ['-ss', f'{ss:.3f}', '-t', f'{body*speed:.3f}', '-i', c['src']]
            chain = f"[{i}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
            if c.get('reverse'):
                chain += ',areverse'
            if speed != 1.0:
                chain += ',' + atempo_chain(speed)
            if hold > 0:
                # pad with silence so the frozen tail stays in sync with the video
                chain += f",apad=pad_dur={hold:.3f}"
            volkfs = clip_kfs(c, 'volume')
            if volkfs:   # N-point volume keyframes (t relative to clip body start)
                chain += f",volume='{kf_expr(volkfs, var='t', t0=0.0)}':eval=frame"
            elif vol != 1.0:
                chain += f",volume={vol:.3f}"
            if pan:  # -1 full left .. +1 full right
                l = max(0.0, 1 - max(0, pan)); r = max(0.0, 1 + min(0, pan))
                chain += f",pan=stereo|c0={l:.3f}*c0|c1={r:.3f}*c1"
            if fi > 0:
                chain += f",afade=t=in:st=0:d={fi:.3f}"
            if fo > 0:
                chain += f",afade=t=out:st={max(0,dur-fo):.3f}:d={fo:.3f}"
            afx = clip_audio_fx(c)   # per-clip audio effect stack (bass/eq/echo/…)
            if afx:
                chain += ',' + afx
            delay = int(start * 1000)
            if delay > 0:
                chain += f",adelay={delay}|{delay}"
            lbl = f'[a{i}]'
            fc.append(chain + lbl)
            labels.append(lbl)
        duck = ducking_cfg(self.proj)
        graph = None
        if duck and len(labels) > 1:
            key_id = duck.get('key_track')
            key_labels = [l for l, tid in zip(labels, src_track) if tid == key_id]
            other_labels = [l for l, tid in zip(labels, src_track) if tid != key_id]
            graph = ducking_filtergraph(key_labels, other_labels, duck)
        buses = project_buses(self.proj)
        if graph is not None:
            fc.extend(graph)   # sidechaincompress-based mix (music ducked under voice)
        elif buses:            # audio-bus mixer: group → bus FX/gain/pan → master
            bgraph = bus_mix_filtergraph(labels, src_bus, buses)
            if bgraph is not None:
                fc.extend(bgraph)
            else:
                fc.append(''.join(labels) +
                          f"amix=inputs={len(labels)}:dropout_transition=0:normalize=0[aout]")
        else:                  # default / legacy: plain amix, unchanged
            fc.append(''.join(labels) +
                      f"amix=inputs={len(labels)}:dropout_transition=0:normalize=0[aout]")
        out = os.path.join(tmp, 'audio.m4a')
        self._run_ff(inputs + ['-filter_complex', ';'.join(fc), '-map', '[aout]',
                              '-t', f'{total:.3f}', '-c:a', 'aac', '-b:a', '192k', out])
        return out


# ===================================================================== timeline widget
TRACK_H = 62
HEADER_W = 92
RULER_H = 22
CLIP_COLORS = {'video': '#3a6ea5', 'image': '#8a5a9e', 'audio': '#2e8b6b',
               'text': '#b5792b', 'color': '#55606e'}


class Timeline(QWidget):
    selectionChanged = Signal()
    playheadMoved = Signal(float)
    clipsChanged = Signal()

    def __init__(self, main):
        super().__init__()
        self.main = main
        self.pps = 60.0              # pixels per second (zoom)
        self.playhead = 0.0          # seconds
        self.sel = None              # (track_index, clip_id)
        self.setMinimumHeight(RULER_H + TRACK_H * 3 + 10)
        self.setMouseTracking(True)
        self._drag = None            # dict describing an in-progress drag
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    # -- mouse-wheel zoom (canvas-style: wheel over the timeline zooms it) ------
    def wheelEvent(self, ev):
        """Scroll-wheel over the timeline ZOOMS the timeline (the MOVIEeditor 'canvas'),
        reusing Main.zoom(). Shift+wheel keeps the normal horizontal scroll so the user can
        still pan a long timeline. Plain wheel without the modifier is consumed as zoom."""
        if ev.modifiers() & Qt.ShiftModifier:
            sc = getattr(self.main, 'scroll', None)
            if sc is not None:
                bar = sc.horizontalScrollBar()
                dy = ev.angleDelta().y() or ev.angleDelta().x()
                bar.setValue(bar.value() - dy)
                ev.accept(); return
            return super().wheelEvent(ev)
        dy = ev.angleDelta().y()
        if dy == 0:
            return super().wheelEvent(ev)
        self.main.zoom(1.3 if dy > 0 else 1 / 1.3)
        ev.accept()

    # -- geometry helpers ------------------------------------------------------
    def proj(self):
        return self.main.proj

    def x_for(self, t):
        return HEADER_W + int(t * self.pps)

    def t_for(self, x):
        return max(0.0, (x - HEADER_W) / self.pps)

    def track_rect(self, i):
        return QRect(HEADER_W, RULER_H + i * TRACK_H, self.width() - HEADER_W, TRACK_H)

    def clip_rect(self, ti, clip):
        r = self.track_rect(ti)
        x = self.x_for(clip['start'])
        w = max(6, int(clip['dur'] * self.pps))
        return QRect(x, r.y() + 4, w, TRACK_H - 8)

    # per-track header toggle buttons (Mute / Solo / Lock), drawn in the header strip
    _TRK_BTNS = (('mute', 'M'), ('solo', 'S'), ('lock', 'L'))

    def track_btn_rect(self, ti, key):
        r = self.track_rect(ti)
        n = [k for k, _ in self._TRK_BTNS].index(key)
        bw = 18; bh = 15; gap = 2
        x0 = HEADER_W - (bw + gap) * len(self._TRK_BTNS) - 2
        y0 = r.y() + TRACK_H - bh - 3
        return QRect(x0 + n * (bw + gap), y0, bw, bh)

    def sizeHint(self):
        total = max(project_duration(self.proj()), 20)
        return QSize(int(HEADER_W + total * self.pps + 300), RULER_H + TRACK_H * len(self.proj()['tracks']) + 10)

    def minimumSizeHint(self):
        return self.sizeHint()

    def clip_at(self, pos):
        for ti, tr in enumerate(self.proj()['tracks']):
            for c in tr['clips']:
                if self.clip_rect(ti, c).contains(pos):
                    return ti, c
        return None, None

    # -- painting --------------------------------------------------------------
    def paintEvent(self, ev):
        p = QPainter(self)
        # The timeline is drawn rather than styled, so its chrome comes off the
        # palette here instead of out of a stylesheet. It used to be a fixed
        # dark slate (#1c1f24 desk, #2a2e35 ruler, #dfe4ea labels), which is a
        # theme of its own: beside Jan's light desktop the app came up with
        # light panels around a dark timeline. Same relationships, read off the
        # session's colours — which is also what the rail at `_Rail.paintEvent`
        # has always done.
        pal = self.palette()
        desk = pal.window().color().darker(106)
        rule = pal.mid().color()
        quiet = pal.placeholderText().color()
        p.fillRect(self.rect(), desk)
        W = self.width()
        tracks = self.proj()['tracks']
        # ruler
        p.fillRect(QRect(0, 0, W, RULER_H), pal.window().color())
        p.setPen(quiet)
        f = QFont(); f.setPixelSize(10); p.setFont(f)
        step = 1 if self.pps >= 40 else (5 if self.pps >= 12 else 10)
        t = 0
        while self.x_for(t) < W:
            x = self.x_for(t)
            p.setPen(rule); p.drawLine(x, 0, x, RULER_H)
            p.setPen(quiet)
            p.drawText(x + 3, RULER_H - 7, f"{int(t)//60}:{int(t)%60:02d}")
            t += step
        # tracks
        for ti, tr in enumerate(tracks):
            r = self.track_rect(ti)
            p.fillRect(r, pal.base().color() if ti % 2 == 0 else pal.alternateBase().color())
            hdr = QRect(0, r.y(), HEADER_W, TRACK_H)
            p.fillRect(hdr, pal.window().color())
            p.setPen(pal.windowText().color()); fb = QFont(); fb.setBold(True); fb.setPixelSize(12); p.setFont(fb)
            p.drawText(hdr.adjusted(8, 0, -4, -TRACK_H // 2), Qt.AlignVCenter | Qt.AlignLeft, tr['id'])
            p.setPen(quiet); fn = QFont(); fn.setPixelSize(10); p.setFont(fn)
            nm = tr['name']
            if tr['kind'] == 'video':   # show non-default opacity/blend inline
                op = float(tr.get('opacity', 1.0) or 1.0); bl = tr.get('blend', 'normal') or 'normal'
                tags = []
                if op < 1.0:
                    tags.append(f'{int(round(op * 100))}%')
                if bl != 'normal':
                    tags.append(bl[:3])
                if tags:
                    nm = f"{nm} · {' '.join(tags)}"
            p.drawText(hdr.adjusted(8, TRACK_H // 2 - 2, -4, -17), Qt.AlignVCenter | Qt.AlignLeft, nm)
            # Mute / Solo / Lock toggle buttons in the header strip
            fbtn = QFont(); fbtn.setPixelSize(9); fbtn.setBold(True)
            for key, glyph in self._TRK_BTNS:
                br = self.track_btn_rect(ti, key)
                on = bool(tr.get(key))
                # Mute/solo/lock keep their own inks when they are ON: those
                # three are states rather than surfaces, and a muted track that
                # went lavender with the rest of the window would stop reading
                # as muted.
                oncol = {'mute': '#e2574c', 'solo': '#f2c14e', 'lock': '#6aa6e8'}[key]
                p.setBrush(QColor(oncol) if on else pal.button().color())
                p.setPen(QPen(rule, 1)); p.drawRoundedRect(br, 3, 3)
                p.setPen(QColor('#11141a') if on else quiet); p.setFont(fbtn)
                p.drawText(br, Qt.AlignCenter, glyph)
            p.setPen(rule); p.drawLine(0, r.bottom(), W, r.bottom())
            for c in tr['clips']:
                self._paint_clip(p, ti, c)
        # markers (chapters drawn gold with their title, plain markers blue)
        for m in self.proj().get('markers', []):
            md = _marker_dict(m); mx = self.x_for(md['t'])
            chap = bool(md.get('chapter'))
            col = QColor('#ffd166' if chap else '#4fc3f7')
            p.setPen(QPen(col, 1, Qt.DashLine)); p.drawLine(mx, RULER_H, mx, self.height())
            p.setBrush(col); p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF([QPointF(mx - 4, RULER_H), QPointF(mx + 4, RULER_H), QPointF(mx, RULER_H + 7)]))
            if chap and md.get('title'):
                p.setPen(col); fc = QFont(); fc.setPixelSize(9); p.setFont(fc)
                p.drawText(mx + 5, RULER_H - 1, md['title'])
        # playhead
        px = self.x_for(self.playhead)
        p.setPen(QPen(QColor('#ff5252'), 2)); p.drawLine(px, 0, px, self.height())
        p.setBrush(QColor('#ff5252')); p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(px - 5, 0), QPointF(px + 5, 0), QPointF(px, 8)]))

    def _paint_clip(self, p, ti, c):
        r = self.clip_rect(ti, c)
        # A named gap — a clip imported from a MoviePlus project whose file
        # could not be found — is drawn hatched and labelled rather than left
        # looking like a colour clip Jan chose. The point of importing a 2015
        # edit whose footage is gone is being able to SEE where the footage
        # was, so the gap has to be legible as a gap.
        gap = c.get('missing')
        col = QColor(MVP_GAP_COLOR if gap else CLIP_COLORS.get(c['kind'], '#555'))
        grad = QLinearGradient(r.topLeft(), r.bottomLeft())
        grad.setColorAt(0, col.lighter(120)); grad.setColorAt(1, col.darker(115))
        sel = self.sel and self.sel[0] == ti and self.sel[1] == c['id']
        p.setBrush(QBrush(grad))
        p.setPen(QPen(QColor('#ffd166') if sel else self.palette().shadow().color(),
                      2 if sel else 1))
        p.drawRoundedRect(r, 5, 5)
        if gap:
            p.save()
            p.setClipRect(r.adjusted(1, 1, -1, -1))
            p.setPen(QPen(QColor('#8a5c52'), 1))
            for x in range(r.left() - r.height(), r.right(), 9):
                p.drawLine(x, r.bottom(), x + r.height(), r.top())
            p.restore()
            p.setPen(QPen(QColor('#c76b5c'), 1, Qt.DashLine)); p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, 5, 5)
        # audio waveform (the portion of the source this clip plays)
        if c['kind'] == 'audio':
            img = self.main.waves.get(c['src'])
            if img:
                sd = max(0.01, float(c.get('src_dur') or c['dur']))
                sx0 = int(img.width() * min(1, c.get('in', 0) / sd))
                sx1 = int(img.width() * min(1, (c.get('in', 0) + c['dur']) / sd))
                if sx1 > sx0:
                    src = QRect(sx0, 0, sx1 - sx0, img.height())
                    p.setOpacity(0.55)
                    p.drawImage(r.adjusted(2, 2, -2, -2), img, src)
                    p.setOpacity(1.0)
        # transition marker (left edge)
        tr = c.get('transition') or {}
        if tr.get('type', 'none') != 'none':
            p.setBrush(QColor('#ffd166')); p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF([QPointF(r.left(), r.top()), QPointF(r.left() + 12, r.top()),
                                     QPointF(r.left(), r.bottom())]))
        # fades
        p.setPen(QPen(QColor('#ffffff'), 1))
        if c.get('fade_in', 0) > 0:
            fw = int(c['fade_in'] * self.pps)
            p.drawLine(r.left(), r.bottom(), r.left() + fw, r.top())
        if c.get('fade_out', 0) > 0:
            fw = int(c['fade_out'] * self.pps)
            p.drawLine(r.right() - fw, r.top(), r.right(), r.bottom())
        p.setPen(QColor('#ffffff')); f = QFont(); f.setPixelSize(11); p.setFont(f)
        label = c['text']['content'] if c['kind'] == 'text' and c.get('text') else c['name']
        if gap:
            label = f"⚠ {label} — missing"
        p.setClipRect(r.adjusted(6, 0, -6, 0))
        p.drawText(r.adjusted(8, 0, -6, 0), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(f).elidedText(label, Qt.ElideRight, r.width() - 14))
        p.setClipping(False)
        # effect badges
        badges = []
        if c.get('kenburns'):
            badges.append('⤢')
        if c.get('chroma'):
            badges.append('◧')
        if c.get('pip'):
            badges.append('▣')
        if badges:
            p.setPen(QColor('#ffe9b0'))
            p.drawText(r.adjusted(0, 0, -6, -2), Qt.AlignRight | Qt.AlignBottom, ' '.join(badges))

    # -- interaction -----------------------------------------------------------
    EDGE = 7

    def mousePressEvent(self, ev):
        pos = ev.position().toPoint()
        if ev.button() == Qt.LeftButton and pos.y() < RULER_H:
            self.playhead = self.t_for(pos.x()); self.playheadMoved.emit(self.playhead); self.update(); return
        # header strip: Mute/Solo/Lock toggle buttons
        if ev.button() == Qt.LeftButton and pos.x() < HEADER_W and pos.y() >= RULER_H:
            tih = (pos.y() - RULER_H) // TRACK_H
            if 0 <= tih < len(self.proj()['tracks']):
                for key, _g in self._TRK_BTNS:
                    if self.track_btn_rect(tih, key).contains(pos):
                        tr = self.proj()['tracks'][tih]
                        tr[key] = not bool(tr.get(key))
                        self.update(); self.clipsChanged.emit(); return
        ti, c = self.clip_at(pos)
        if c is not None:
            self.sel = (ti, c['id']); self.selectionChanged.emit()
            # a LOCKED track allows selection + right-click menu but no drag/trim
            if self.proj()['tracks'][ti].get('lock'):
                if ev.button() == Qt.RightButton:
                    self._context_menu(ti, c, ev.globalPosition().toPoint())
                self._drag = None; self.update(); return
            r = self.clip_rect(ti, c)
            mode = 'move'
            if abs(pos.x() - r.left()) <= self.EDGE:
                mode = 'trim_l'
            elif abs(pos.x() - r.right()) <= self.EDGE:
                mode = 'trim_r'
            # Alt + edge-drag on a shared boundary = ROLL edit (adjust both neighbours)
            nb = None
            if (ev.modifiers() & Qt.AltModifier) and mode in ('trim_l', 'trim_r'):
                nb = self._roll_neighbour(ti, c, mode)
                if nb is not None:
                    mode = 'roll'
            self._drag = {'ti': ti, 'cid': c['id'], 'mode': mode, 'x0': pos.x(),
                          'start0': c['start'], 'dur0': c['dur'], 'in0': c.get('in', 0),
                          'roll_nb': nb}
            if nb is not None:
                # remember original geometry of BOTH clips (A=left clip, B=right clip)
                left, right = (nb, c) if mode == 'roll' and c['start'] >= nb['start'] else (c, nb)
                self._drag['roll'] = {'A': left['id'], 'B': right['id'],
                                      'A0': dict(left), 'B0': dict(right)}
            if ev.button() == Qt.RightButton:
                self._drag = None
                self._context_menu(ti, c, ev.globalPosition().toPoint())
            self.update()
        else:
            if ev.button() == Qt.LeftButton:
                self.playhead = self.t_for(pos.x()); self.playheadMoved.emit(self.playhead)
            self.sel = None; self.selectionChanged.emit(); self.update()

    def mouseDoubleClickEvent(self, ev):
        pos = ev.position().toPoint()
        # double-click a track header (left gutter) → per-track opacity/blend settings
        if pos.x() < HEADER_W and pos.y() >= RULER_H:
            ti = (pos.y() - RULER_H) // TRACK_H
            if 0 <= ti < len(self.proj()['tracks']):
                self.main.track_settings(ti)
            return
        ti, c = self.clip_at(pos)
        if c is not None:
            self.sel = (ti, c['id']); self.selectionChanged.emit()
            self.main.trim_clip_dialog(ti, c['id'])

    def _roll_neighbour(self, ti, c, mode):
        """The clip that touches c on the edge being dragged (shared boundary), or None."""
        edge = c['start'] if mode == 'trim_l' else c['start'] + c['dur']
        for o in self.proj()['tracks'][ti]['clips']:
            if o['id'] == c['id']:
                continue
            o_end = o['start'] + o['dur']
            if mode == 'trim_l' and abs(o_end - edge) < 0.05:
                return o
            if mode == 'trim_r' and abs(o['start'] - edge) < 0.05:
                return o
        return None

    def mouseMoveEvent(self, ev):
        pos = ev.position().toPoint()
        if not self._drag:
            ti, c = self.clip_at(pos)
            cur = Qt.ArrowCursor
            tip = ''
            if c is not None:
                r = self.clip_rect(ti, c)
                if abs(pos.x() - r.left()) <= self.EDGE or abs(pos.x() - r.right()) <= self.EDGE:
                    cur = Qt.SizeHorCursor
                else:
                    cur = Qt.OpenHandCursor
                gap = c.get('missing')
                if gap:
                    # Where it was is the only thing left of the file, so it is
                    # worth showing rather than keeping in the project dict.
                    tip = (f"{gap.get('name')} — not found on this machine.\n"
                           f"MoviePlus had it at:\n{gap.get('was') or gap.get('path')}\n\n"
                           'File ▸ Relink missing media… to point at the disk it is on.')
            self.setCursor(cur)
            self.setToolTip(tip)
            return
        d = self._drag
        c = self.main.find_clip(d['ti'], d['cid'])
        if not c:
            return
        dt = (pos.x() - d['x0']) / self.pps
        snap = self._snap_times(d['cid'])
        if d['mode'] == 'roll':
            # drag the shared boundary: A (left) grows by delta, B (right) shrinks.
            rl = d['roll']
            A = self.main.find_clip(d['ti'], rl['A']); B = self.main.find_clip(d['ti'], rl['B'])
            if A and B:
                # the boundary = A.start0+A.dur0; move it by dt (clamped by roll_edit)
                nA, nB = roll_edit(rl['A0'], rl['B0'], dt)
                for k in ('dur',):
                    A[k] = nA[k]
                for k in ('start', 'dur', 'in'):
                    if k in nB:
                        B[k] = nB[k]
            self.updateGeometry(); self.update(); return
        if d['mode'] == 'move':
            ns = max(0.0, d['start0'] + dt)
            ns = self._apply_snap(ns, snap)
            c['start'] = ns
        elif d['mode'] == 'trim_l':
            maxd = d['dur0'] + d['start0']
            ns = max(0.0, min(d['start0'] + dt, d['start0'] + d['dur0'] - 0.1))
            delta = ns - d['start0']
            c['start'] = ns
            c['dur'] = max(0.1, d['dur0'] - delta)
            if c['kind'] in ('video', 'audio'):
                c['in'] = max(0.0, d['in0'] + delta)
        elif d['mode'] == 'trim_r':
            nd = max(0.1, d['dur0'] + dt)
            if c['kind'] in ('video', 'audio') and c.get('src_dur'):
                nd = min(nd, max(0.1, c['src_dur'] - c.get('in', 0)))
            nd = self._apply_snap(d['start0'] + nd, snap) - d['start0']
            c['dur'] = max(0.1, nd)
        self.updateGeometry(); self.update()

    def _snap_times(self, exclude_cid):
        pts = [0.0, self.playhead]
        for tr in self.proj()['tracks']:
            for c in tr['clips']:
                if c['id'] == exclude_cid:
                    continue
                pts.append(c['start']); pts.append(c['start'] + c['dur'])
        return pts

    def _apply_snap(self, t, pts, tol_px=8):
        tol = tol_px / self.pps
        best, bd = t, tol
        for p in pts:
            if abs(p - t) < bd:
                best, bd = p, abs(p - t)
        return best

    def mouseReleaseEvent(self, ev):
        if self._drag:
            self._drag = None
            self.clipsChanged.emit()
            self.main.push_undo()

    def _context_menu(self, ti, c, gpos):
        m = QMenu(self)
        m.addAction('Trim (set In / Duration)…', lambda: self.main.trim_clip_dialog(ti, c['id']))
        m.addAction('Split at playhead', lambda: self.main.split_clip(ti, c['id']))
        m.addAction('Delete clip (leave gap)', lambda: self.main.delete_clip(ti, c['id']))
        m.addAction('Ripple delete (close gap)', lambda: self.main.ripple_delete_clip(ti, c['id']))
        m.addSeparator()
        if c['kind'] != 'text':
            tmenu = m.addMenu('Transition (into clip)')
            for name, label in TRANSITIONS:
                act = tmenu.addAction(label, lambda n=name: self.main.set_transition(ti, c['id'], n))
                act.setCheckable(True)
                act.setChecked((c.get('transition') or {}).get('type', 'none') == name)
        m.addAction('Properties…', lambda: self.main.edit_clip(ti, c['id']))
        if c['kind'] == 'text':
            m.addAction('Edit title…', lambda: self.main.edit_clip(ti, c['id']))
        if c['kind'] == 'image':
            kb = m.addAction('Ken Burns (pan & zoom)')
            kb.setCheckable(True); kb.setChecked(bool(c.get('kenburns')))
            kb.toggled.connect(lambda on: self.main.toggle_kenburns(ti, c['id'], on))
        m.exec(gpos)

    def keyPressEvent(self, ev):
        if (ev.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.sel
                and (ev.modifiers() & Qt.ShiftModifier)):
            self.main.ripple_delete_clip(self.sel[0], self.sel[1])
        elif ev.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.sel:
            self.main.delete_clip(self.sel[0], self.sel[1])
        elif ev.key() == Qt.Key_S and self.sel:
            self.main.split_clip(self.sel[0], self.sel[1])
        else:
            super().keyPressEvent(ev)


# ===================================================================== storyboard view
class StoryboardCard(QWidget):
    """One card in the storyboard: a still thumbnail, the clip's title/filename and its
    duration, plus Move-left / Move-right / Delete buttons. A click selects, a
    double-click opens the clip properties dialog. Purely a VIEW onto main.proj."""
    THUMB_W, THUMB_H = 160, 90

    def __init__(self, view, ti, clip, idx, count):
        super().__init__()
        self.view = view; self.main = view.main
        self.ti = ti; self.clip = clip; self.idx = idx; self.cid = clip['id']
        self.setFixedWidth(self.THUMB_W + 20)
        self.setCursor(Qt.PointingHandCursor)
        v = QVBoxLayout(self); v.setContentsMargins(6, 6, 6, 6); v.setSpacing(4)
        self.thumb = QLabel(); self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setFixedSize(self.THUMB_W, self.THUMB_H)
        self.thumb.setStyleSheet('background:black; border-radius:3px;')
        pm = self.main.storyboard_thumb(clip, self.THUMB_W, self.THUMB_H)
        if pm is not None:
            self.thumb.setPixmap(pm)
        else:
            self.thumb.setText('(no preview)'); self.thumb.setStyleSheet('background:#111; color:#667;')
        v.addWidget(self.thumb, 0, Qt.AlignHCenter)
        name = QLabel(storyboard_title(clip)); name.setWordWrap(True)
        name.setStyleSheet('color:palette(window-text); font-weight:bold;'); name.setFixedHeight(32)
        v.addWidget(name)
        dur = QLabel(f"#{idx + 1} · {clip['dur']:.1f}s"); dur.setStyleSheet('color:palette(placeholder-text);')
        v.addWidget(dur)
        row = QHBoxLayout(); row.setSpacing(2)
        lb = QToolButton(); lb.setText('◀'); lb.setToolTip('Move earlier')
        lb.setEnabled(idx > 0); lb.clicked.connect(lambda: self.view.move_card(idx, idx - 1))
        rb = QToolButton(); rb.setText('▶'); rb.setToolTip('Move later')
        rb.setEnabled(idx < count - 1); rb.clicked.connect(lambda: self.view.move_card(idx, idx + 1))
        db = QToolButton(); db.setText('🗑'); db.setToolTip('Delete clip')
        db.clicked.connect(lambda: self.view.delete_card(ti, self.cid))
        row.addWidget(lb); row.addWidget(rb); row.addStretch(1); row.addWidget(db)
        v.addLayout(row)
        self._refresh_border()

    def _refresh_border(self):
        selected = (self.main.timeline.sel == (self.ti, self.cid))
        self.setStyleSheet('StoryboardCard{background:%s; border:2px solid %s; border-radius:5px;}'
                           % ('palette(highlight)' if selected else 'palette(base)',
                              'palette(dark)' if selected else 'palette(mid)'))

    def mousePressEvent(self, ev):
        self.view.select_card(self.ti, self.cid)
        super().mousePressEvent(ev)

    def mouseDoubleClickEvent(self, ev):
        self.main.edit_clip(self.ti, self.cid)
        super().mouseDoubleClickEvent(ev)


def storyboard_title(clip):
    """Human label for a storyboard card: title text for titles, name for colour/shape,
    else the clip's name/basename."""
    if clip['kind'] == 'text' and clip.get('text'):
        return (clip['text'].get('content') or 'Title').strip() or 'Title'
    if clip['kind'] == 'color':
        return clip.get('name') or 'Colour'
    return clip.get('name') or (os.path.basename(clip['src']) if clip.get('src') else 'Clip')


class StoryboardView(QScrollArea):
    """A simplified, scrubbing-free view of the BASE video track (V1) as a left-to-right
    row of cards — thumbnail + title + duration — for quick re-arranging. Reads the same
    main.proj the Timeline does; it's a different VIEW, not a separate model. Overlay /
    audio tracks are intentionally not shown (standard for a storyboard)."""
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setFocusPolicy(Qt.StrongFocus)
        self._inner = QWidget()
        self._inner.setStyleSheet('background:palette(window);')
        self._lay = QHBoxLayout(self._inner)
        self._lay.setContentsMargins(10, 10, 10, 10); self._lay.setSpacing(10)
        self._lay.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setWidget(self._inner)
        self.cards = []
        self.rebuild()

    def _base_ti(self):
        for i, t in enumerate(self.main.proj['tracks']):
            if t['id'] == 'V1':
                return i
        for i, t in enumerate(self.main.proj['tracks']):
            if t['kind'] == 'video':
                return i
        return None

    def rebuild(self):
        """Rebuild the cards from scratch to match the current project (base track)."""
        while self._lay.count():
            it = self._lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None); w.deleteLater()
        self.cards = []
        ti = self._base_ti()
        if ti is None:
            return
        clips = sorted(self.main.proj['tracks'][ti]['clips'], key=lambda c: c['start'])
        if not clips:
            hint = QLabel('No clips on the base video track yet.\nAdd media, then switch here to storyboard them.')
            hint.setStyleSheet('color:palette(placeholder-text);'); hint.setAlignment(Qt.AlignCenter)
            self._lay.addWidget(hint); return
        for i, c in enumerate(clips):
            card = StoryboardCard(self, ti, c, i, len(clips))
            self.cards.append(card); self._lay.addWidget(card)

    def refresh_selection(self):
        for card in self.cards:
            card._refresh_border()

    def select_card(self, ti, cid):
        self.main.timeline.sel = (ti, cid)
        self.main.timeline.selectionChanged.emit()
        self.refresh_selection()

    def move_card(self, from_idx, to_idx):
        ti = self._base_ti()
        if ti is None:
            return
        reorder_base_clips(self.main.proj, from_idx, to_idx)
        self.main._clips_changed(); self.main.push_undo()
        self.rebuild()

    def delete_card(self, ti, cid):
        self.main.delete_clip(ti, cid)   # leave-gap delete; rebuild via _clips_changed hook
        self.rebuild()

    def keyPressEvent(self, ev):
        sel = self.main.timeline.sel
        if ev.key() in (Qt.Key_Delete, Qt.Key_Backspace) and sel:
            self.main.delete_clip(sel[0], sel[1]); self.rebuild()
        else:
            super().keyPressEvent(ev)


# ===================================================================== effect-stack editor
# labels for every effect type that can live in the stack: presets + parametric.
STACK_EFFECT_LABELS = ([(k, lbl) for k, lbl in EFFECT_LABELS if k != 'none']
                       + [(k, lbl + ' (adjust)') for k, lbl in PARAM_EFFECTS])
_STACK_LBL = dict(STACK_EFFECT_LABELS)


class EffectStackEditor(QWidget):
    """A small stack editor: a reorderable list of effects + per-type param panels.
    Presets are single-tap entries; parametric types show sliders/fields."""

    def __init__(self, entries, parent=None):
        super().__init__(parent)
        # deep-ish copy so Cancel doesn't mutate the clip
        self.entries = [dict(e) for e in entries if isinstance(e, dict)]
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget(); self.list.setMaximumHeight(110)
        v.addWidget(self.list)
        row = QHBoxLayout()
        self.pick = QComboBox()
        for k, lbl in STACK_EFFECT_LABELS:
            self.pick.addItem(lbl, k)
        row.addWidget(self.pick, 1)
        for txt, fn in (('Add', self._add), ('Remove', self._remove),
                        ('↑', self._up), ('↓', self._down)):
            b = QPushButton(txt); b.clicked.connect(fn); b.setMaximumWidth(64 if txt in ('Add', 'Remove') else 32)
            row.addWidget(b)
        v.addLayout(row)
        self.panel_box = QGroupBox('Settings'); self.panel_box.setVisible(False)
        self.panels = QStackedWidget(); pv = QVBoxLayout(self.panel_box); pv.addWidget(self.panels)
        self._panel_idx = {}
        for k in ('levels', 'curves', 'channelmix', 'temperature',
                  'exposure', 'shadhigh', 'clarity', 'vibrance', 'denoise', 'stabilize'):
            self.panels.addWidget(self._build_panel(k))
            self._panel_idx[k] = self.panels.count() - 1
        v.addWidget(self.panel_box)
        # X6 per-adjustment Mute toggle (greys the adjustment out without removing it)
        self.mute_chk = QCheckBox('Mute this adjustment')
        self.mute_chk.setToolTip('Temporarily disable this adjustment without removing it (MoviePlus adjustment mute).')
        self.mute_chk.toggled.connect(self._toggle_mute)
        v.addWidget(self.mute_chk)
        self.list.currentRowChanged.connect(self._sel_changed)
        self._refresh(); self.list.setCurrentRow(0 if self.entries else -1)

    # -- model helpers --------------------------------------------------------
    def result(self):
        return [dict(e) for e in self.entries]

    def _refresh(self):
        self.list.blockSignals(True)
        self.list.clear()
        for e in self.entries:
            lbl = _STACK_LBL.get(e.get('type'), e.get('type', '?'))
            if e.get('mute'):
                lbl += '  (muted)'
            self.list.addItem(lbl)
        self.list.blockSignals(False)

    def _toggle_mute(self, on):
        if getattr(self, '_loading', False):
            return
        i = self.list.currentRow()
        if 0 <= i < len(self.entries):
            self.entries[i]['mute'] = bool(on)
            self._refresh(); self.list.setCurrentRow(i)

    def _add(self):
        t = self.pick.currentData()
        e = {'type': t}
        if t in PARAM_TYPES:
            e.update(self._defaults(t))
        self.entries.append(e); self._refresh(); self.list.setCurrentRow(len(self.entries) - 1)

    def _remove(self):
        i = self.list.currentRow()
        if 0 <= i < len(self.entries):
            self.entries.pop(i); self._refresh()
            self.list.setCurrentRow(min(i, len(self.entries) - 1))

    def _move(self, d):
        i = self.list.currentRow(); j = i + d
        if 0 <= i < len(self.entries) and 0 <= j < len(self.entries):
            self.entries[i], self.entries[j] = self.entries[j], self.entries[i]
            self._refresh(); self.list.setCurrentRow(j)

    def _up(self): self._move(-1)
    def _down(self): self._move(1)

    def _sel_changed(self, i):
        if not (0 <= i < len(self.entries)):
            self.panel_box.setVisible(False)
            if hasattr(self, 'mute_chk'):
                self.mute_chk.setVisible(False)
            return
        t = self.entries[i].get('type')
        if hasattr(self, 'mute_chk'):
            self.mute_chk.setVisible(True)
            self._loading = True
            self.mute_chk.setChecked(bool(self.entries[i].get('mute')))
            self._loading = False
        if t in self._panel_idx:
            self.panels.setCurrentIndex(self._panel_idx[t])
            self._load_panel(t, self.entries[i])
            self.panel_box.setVisible(True); self.panel_box.setTitle(_STACK_LBL.get(t, t))
        else:
            self.panel_box.setVisible(False)   # presets have no params

    # -- param panels ---------------------------------------------------------
    def _defaults(self, t):
        return {
            'levels': {'in_black': 0.0, 'in_white': 1.0, 'gamma': 1.0, 'out_black': 0.0, 'out_white': 1.0},
            'curves': {'preset': 'increase_contrast'},
            'channelmix': {'rr': 1.0, 'rg': 0.0, 'rb': 0.0, 'gr': 0.0, 'gg': 1.0, 'gb': 0.0, 'br': 0.0, 'bg': 0.0, 'bb': 1.0},
            'temperature': {'kelvin': 6500.0, 'tint': 0.0},
            'exposure': {'stops': 0.0},
            'shadhigh': {'shadows': 0.0, 'highlights': 0.0},
            'clarity': {'amount': 0.5},
            'vibrance': {'intensity': 0.5},
            'denoise': {'luma': 4.0, 'chroma': 3.0},
            'stabilize': {'smoothing': 10.0},
        }[t]

    def _spin(self, lo, hi, step, val, dec=3):
        s = QDoubleSpinBox(); s.setRange(lo, hi); s.setSingleStep(step); s.setDecimals(dec); s.setValue(val)
        s.valueChanged.connect(self._write_back)
        return s

    def _build_panel(self, t):
        w = QWidget(); f = QFormLayout(w); f.setContentsMargins(4, 4, 4, 4)
        self._fields = getattr(self, '_fields', {}); self._fields[t] = {}
        fl = self._fields[t]
        if t == 'levels':
            fl['in_black'] = self._spin(0, 1, 0.02, 0.0); f.addRow('Input black', fl['in_black'])
            fl['in_white'] = self._spin(0, 1, 0.02, 1.0); f.addRow('Input white', fl['in_white'])
            fl['gamma'] = self._spin(0.1, 10, 0.1, 1.0); f.addRow('Gamma', fl['gamma'])
            fl['out_black'] = self._spin(0, 1, 0.02, 0.0); f.addRow('Output black', fl['out_black'])
            fl['out_white'] = self._spin(0, 1, 0.02, 1.0); f.addRow('Output white', fl['out_white'])
        elif t == 'curves':
            cb = QComboBox()
            for p in CURVES_PRESETS:
                cb.addItem(p.replace('_', ' ').capitalize(), p)
            cb.currentIndexChanged.connect(self._write_back)
            fl['preset'] = cb; f.addRow('Preset', cb)
        elif t == 'channelmix':
            for prefix, lbl in (('r', 'Red out'), ('g', 'Green out'), ('b', 'Blue out')):
                row = QWidget(); h = QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0)
                for src in ('r', 'g', 'b'):
                    k = prefix + src
                    fl[k] = self._spin(-2, 2, 0.1, 1.0 if prefix == src else 0.0)
                    h.addWidget(fl[k])
                f.addRow(lbl, row)
        elif t == 'temperature':
            fl['kelvin'] = self._spin(1000, 40000, 100, 6500.0, dec=0); f.addRow('Kelvin', fl['kelvin'])
            fl['tint'] = self._spin(-1, 1, 0.05, 0.0); f.addRow('Tint (G↔M)', fl['tint'])
        elif t == 'exposure':
            fl['stops'] = self._spin(-4, 4, 0.1, 0.0, 2); f.addRow('Exposure (stops)', fl['stops'])
        elif t == 'shadhigh':
            fl['shadows'] = self._spin(-1, 1, 0.05, 0.0); f.addRow('Shadows', fl['shadows'])
            fl['highlights'] = self._spin(-1, 1, 0.05, 0.0); f.addRow('Highlights', fl['highlights'])
        elif t == 'clarity':
            fl['amount'] = self._spin(-1, 2, 0.1, 0.5); f.addRow('Clarity amount', fl['amount'])
        elif t == 'vibrance':
            fl['intensity'] = self._spin(-2, 2, 0.1, 0.5); f.addRow('Vibrance', fl['intensity'])
        elif t == 'denoise':
            fl['luma'] = self._spin(0, 30, 1, 4.0, 1); f.addRow('Luma strength', fl['luma'])
            fl['chroma'] = self._spin(0, 30, 1, 3.0, 1); f.addRow('Chroma strength', fl['chroma'])
        elif t == 'stabilize':
            fl['smoothing'] = self._spin(1, 60, 1, 10.0, 0); f.addRow('Smoothing (frames)', fl['smoothing'])
        return w

    def _load_panel(self, t, e):
        self._loading = True
        for k, wdg in self._fields[t].items():
            if isinstance(wdg, QComboBox):
                idx = wdg.findData(e.get(k, CURVES_PRESETS[0]))
                wdg.setCurrentIndex(max(0, idx))
            else:
                try:
                    wdg.setValue(float(e.get(k, wdg.value())))
                except (TypeError, ValueError):
                    pass
        self._loading = False

    def _write_back(self, *_):
        if getattr(self, '_loading', False):
            return
        i = self.list.currentRow()
        if not (0 <= i < len(self.entries)):
            return
        t = self.entries[i].get('type')
        for k, wdg in self._fields.get(t, {}).items():
            self.entries[i][k] = wdg.currentData() if isinstance(wdg, QComboBox) else wdg.value()


class AudioFxEditor(QWidget):
    """Reorderable audio-effect stack editor (bass/treble/eq/echo/compressor/…),
    a sibling of EffectStackEditor for clip['audio_fx']. All types are parametric."""

    _DEFAULTS = {
        'bass': {'gain_db': 6.0}, 'treble': {'gain_db': 6.0},
        'highpass': {'freq': 80.0}, 'lowpass': {'freq': 8000.0},
        'echo': {'delay_ms': 500.0, 'decay': 0.5},
        'compress': {'threshold': 0.125, 'ratio': 2.0},
        'equalizer': {'freq': 1000.0, 'width': 200.0, 'gain_db': 6.0},
        'tempo': {'tempo': 1.0},
    }

    def __init__(self, entries, parent=None):
        super().__init__(parent)
        self.entries = [dict(e) for e in entries if isinstance(e, dict)]
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget(); self.list.setMaximumHeight(90); v.addWidget(self.list)
        row = QHBoxLayout()
        self.pick = QComboBox()
        for k, lbl in AUDIO_FX:
            self.pick.addItem(lbl, k)
        row.addWidget(self.pick, 1)
        for txt, fn in (('Add', self._add), ('Remove', self._remove),
                        ('↑', self._up), ('↓', self._down)):
            b = QPushButton(txt); b.clicked.connect(fn)
            b.setMaximumWidth(64 if txt in ('Add', 'Remove') else 32); row.addWidget(b)
        v.addLayout(row)
        self.panel_box = QGroupBox('Settings'); self.panel_box.setVisible(False)
        self.panels = QStackedWidget(); pv = QVBoxLayout(self.panel_box); pv.addWidget(self.panels)
        self._panel_idx = {}; self._fields = {}
        for k, _ in AUDIO_FX:
            self.panels.addWidget(self._build_panel(k))
            self._panel_idx[k] = self.panels.count() - 1
        v.addWidget(self.panel_box)
        self.list.currentRowChanged.connect(self._sel_changed)
        self._refresh(); self.list.setCurrentRow(0 if self.entries else -1)

    def result(self):
        return [dict(e) for e in self.entries]

    def _refresh(self):
        self.list.blockSignals(True); self.list.clear()
        for e in self.entries:
            self.list.addItem(AUDIO_FX_LBL.get(e.get('type'), e.get('type', '?')))
        self.list.blockSignals(False)

    def _add(self):
        t = self.pick.currentData()
        e = {'type': t}; e.update(self._DEFAULTS.get(t, {}))
        self.entries.append(e); self._refresh(); self.list.setCurrentRow(len(self.entries) - 1)

    def _remove(self):
        i = self.list.currentRow()
        if 0 <= i < len(self.entries):
            self.entries.pop(i); self._refresh(); self.list.setCurrentRow(min(i, len(self.entries) - 1))

    def _move(self, d):
        i = self.list.currentRow(); j = i + d
        if 0 <= i < len(self.entries) and 0 <= j < len(self.entries):
            self.entries[i], self.entries[j] = self.entries[j], self.entries[i]
            self._refresh(); self.list.setCurrentRow(j)

    def _up(self): self._move(-1)
    def _down(self): self._move(1)

    def _sel_changed(self, i):
        if not (0 <= i < len(self.entries)):
            self.panel_box.setVisible(False); return
        t = self.entries[i].get('type')
        if t in self._panel_idx:
            self.panels.setCurrentIndex(self._panel_idx[t]); self._load_panel(t, self.entries[i])
            self.panel_box.setVisible(True); self.panel_box.setTitle(AUDIO_FX_LBL.get(t, t))
        else:
            self.panel_box.setVisible(False)

    def _spin(self, lo, hi, step, val, dec=2):
        s = QDoubleSpinBox(); s.setRange(lo, hi); s.setSingleStep(step); s.setDecimals(dec)
        s.setValue(val); s.valueChanged.connect(self._write_back); return s

    def _build_panel(self, t):
        w = QWidget(); f = QFormLayout(w); f.setContentsMargins(4, 4, 4, 4)
        fl = self._fields[t] = {}
        if t in ('bass', 'treble'):
            fl['gain_db'] = self._spin(-30, 30, 1, 6.0, 1); f.addRow('Gain (dB)', fl['gain_db'])
        elif t == 'highpass':
            fl['freq'] = self._spin(1, 24000, 10, 80.0, 1); f.addRow('Frequency (Hz)', fl['freq'])
        elif t == 'lowpass':
            fl['freq'] = self._spin(1, 24000, 10, 8000.0, 1); f.addRow('Frequency (Hz)', fl['freq'])
        elif t == 'echo':
            fl['delay_ms'] = self._spin(1, 5000, 10, 500.0, 1); f.addRow('Delay (ms)', fl['delay_ms'])
            fl['decay'] = self._spin(0, 0.9, 0.05, 0.5, 3); f.addRow('Decay', fl['decay'])
        elif t == 'compress':
            fl['threshold'] = self._spin(0, 1, 0.01, 0.125, 4); f.addRow('Threshold', fl['threshold'])
            fl['ratio'] = self._spin(1, 20, 0.5, 2.0, 2); f.addRow('Ratio', fl['ratio'])
        elif t == 'equalizer':
            fl['freq'] = self._spin(1, 24000, 10, 1000.0, 1); f.addRow('Frequency (Hz)', fl['freq'])
            fl['width'] = self._spin(1, 24000, 10, 200.0, 1); f.addRow('Width (Hz)', fl['width'])
            fl['gain_db'] = self._spin(-30, 30, 1, 6.0, 1); f.addRow('Gain (dB)', fl['gain_db'])
        elif t == 'tempo':
            fl['tempo'] = self._spin(0.5, 2.0, 0.05, 1.0, 3); f.addRow('Tempo ×', fl['tempo'])
        return w

    def _load_panel(self, t, e):
        self._loading = True
        for k, wdg in self._fields[t].items():
            try:
                wdg.setValue(float(e.get(k, wdg.value())))
            except (TypeError, ValueError):
                pass
        self._loading = False

    def _write_back(self, *_):
        if getattr(self, '_loading', False):
            return
        i = self.list.currentRow()
        if not (0 <= i < len(self.entries)):
            return
        t = self.entries[i].get('type')
        for k, wdg in self._fields.get(t, {}).items():
            self.entries[i][k] = wdg.value()


# ===================================================================== keyframe editor
# Property metadata for the keyframe editor: label, value range, step, decimals.
KF_META = {
    'opacity':   ('Overlay opacity', 0.0, 1.0, 0.05, 3),
    'pip_x':     ('PiP x (0–1)',     0.0, 1.0, 0.05, 3),
    'pip_y':     ('PiP y (0–1)',     0.0, 1.0, 0.05, 3),
    'pip_scale': ('PiP size (0–1)',  0.05, 1.0, 0.05, 3),
    'volume':    ('Volume ×',        0.0, 4.0, 0.1, 3),
    'kb_zoom':   ('Ken Burns zoom',  1.0, 4.0, 0.1, 3),
}


def kf_props_for(clip):
    """Which keyframe props make sense for this clip (by kind + track role)."""
    k = clip['kind']
    props = []
    if k in ('video', 'image', 'color'):
        props += ['opacity', 'pip_x', 'pip_y', 'pip_scale']
    if k == 'image':
        props += ['kb_zoom']
    if k in ('video', 'audio'):
        props += ['volume']
    return props


class KeyframeDialog(QDialog):
    """Per-property keyframe editor: pick a property, edit (time, value, ease) rows.
    A full timeline-strip UI is future work — this is the table-based editor."""

    def __init__(self, clip, parent=None):
        super().__init__(parent)
        self.clip = clip
        self.setWindowTitle(f"Keyframes — {clip['name']}")
        self.setMinimumWidth(460)
        # working copy of the keyframe model (committed on OK)
        src = clip.get('keyframes') if isinstance(clip.get('keyframes'), dict) else {}
        self.model = {}
        for p in kf_props_for(clip):
            self.model[p] = [{'t': t, 'v': v, 'ease': e} for (t, v, e) in kf_sorted(src.get(p))]
        v = QVBoxLayout(self)
        v.addWidget(QLabel('Animate a property with N keyframes. Time is seconds from the '
                           'clip start; leave a property empty to keep its fixed value.'))
        self.pick = QComboBox()
        for p in kf_props_for(clip):
            self.pick.addItem(KF_META[p][0], p)
        v.addWidget(self.pick)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(['Time (s)', 'Value', 'Ease'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setMaximumHeight(220)
        v.addWidget(self.table)
        row = QHBoxLayout()
        self.t_in = QDoubleSpinBox(); self.t_in.setRange(0, 36000); self.t_in.setDecimals(3); self.t_in.setSuffix(' s')
        self.v_in = QDoubleSpinBox(); self.v_in.setDecimals(3)
        self.e_in = QComboBox(); self.e_in.addItems(list(KF_EASES))
        add = QPushButton('Add / update'); add.clicked.connect(self._add)
        rem = QPushButton('Remove selected'); rem.clicked.connect(self._remove)
        for w in (QLabel('t'), self.t_in, QLabel('v'), self.v_in, self.e_in, add, rem):
            row.addWidget(w)
        v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.pick.currentIndexChanged.connect(self._reload)
        self._reload()

    def _cur_prop(self):
        return self.pick.currentData()

    def _reload(self):
        p = self._cur_prop()
        lo, hi, step, dec = KF_META[p][1], KF_META[p][2], KF_META[p][3], KF_META[p][4]
        self.v_in.setRange(lo, hi); self.v_in.setSingleStep(step); self.v_in.setDecimals(dec)
        rows = self.model.get(p, [])
        self.table.setRowCount(len(rows))
        for i, k in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(f"{k['t']:.3f}"))
            self.table.setItem(i, 1, QTableWidgetItem(f"{k['v']:.3f}"))
            self.table.setItem(i, 2, QTableWidgetItem(k.get('ease', 'linear')))

    def _add(self):
        p = self._cur_prop()
        t, val, ease = self.t_in.value(), self.v_in.value(), self.e_in.currentText()
        rows = [k for k in self.model.get(p, []) if abs(k['t'] - t) > 1e-6]   # replace same-time
        rows.append({'t': t, 'v': val, 'ease': ease})
        rows.sort(key=lambda k: k['t'])
        self.model[p] = rows
        self._reload()

    def _remove(self):
        p = self._cur_prop()
        i = self.table.currentRow()
        rows = self.model.get(p, [])
        if 0 <= i < len(rows):
            rows.pop(i); self._reload()

    def result(self):
        """Build the clip['keyframes'] dict (props with <2 kfs are dropped, so a single
        or empty list never overrides the fixed-value render path). None if nothing set."""
        out = {}
        for p, rows in self.model.items():
            if len(rows) >= 2:
                out[p] = [{'t': float(k['t']), 'v': float(k['v']),
                           'ease': k.get('ease', 'linear')} for k in rows]
        return out or None


# ===================================================================== clip properties dialog
class TrimDialog(QDialog):
    """Numeric, non-destructive trim: set the In point and visible Duration precisely
    (Out is derived). Values are clamped to the clip's source length. Complements the
    edge-drag trim on the timeline. Also offers a 'roll neighbour' option so lengthening
    this clip can borrow from a touching neighbour instead of overlapping it."""

    def __init__(self, clip, main, parent=None):
        super().__init__(parent)
        self.clip = clip; self.main = main
        self.setWindowTitle(f"Trim — {clip['name']}")
        self.setMinimumWidth(360)
        v = QVBoxLayout(self); form = QFormLayout()
        trimmable = clip['kind'] in ('video', 'audio')
        self.src = float(clip.get('src_dur') or clip['dur'])
        # a cheap still preview at the In point (video only, reuses _frame_pixmap)
        self.preview = QLabel(); self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedHeight(96); self.preview.setStyleSheet('background:#111;')
        if clip['kind'] in ('video', 'image'):
            v.addWidget(self.preview)
        self.s_in = QDoubleSpinBox(); self.s_in.setDecimals(2); self.s_in.setSingleStep(0.1)
        self.s_in.setRange(0.0, max(0.0, self.src - 0.1)); self.s_in.setSuffix(' s')
        self.s_in.setValue(float(clip.get('in', 0)))
        self.s_in.setEnabled(trimmable)
        form.addRow('In point', self.s_in)
        self.s_dur = QDoubleSpinBox(); self.s_dur.setDecimals(2); self.s_dur.setSingleStep(0.1)
        self.s_dur.setRange(0.1, 36000.0); self.s_dur.setSuffix(' s')
        self.s_dur.setValue(float(clip['dur']))
        form.addRow('Duration', self.s_dur)
        self.l_out = QLabel(); form.addRow('Out point', self.l_out)
        self.l_src = QLabel(f'{self.src:.2f} s' + ('' if trimmable else '  (still/title — not source-limited)'))
        form.addRow('Source length', self.l_src)
        v.addLayout(form)
        self.roll = QCheckBox('Roll into neighbour (shorten the touching clip instead of overlapping)')
        v.addWidget(self.roll)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)
        self.s_in.valueChanged.connect(self._refresh)
        self.s_dur.valueChanged.connect(self._refresh)
        self._refresh()

    def _clamped(self):
        """Return (in, dur) clamped so in+dur never exceeds the source length."""
        ci = float(self.s_in.value()); cd = float(self.s_dur.value())
        if self.clip['kind'] in ('video', 'audio'):
            ci = max(0.0, min(ci, self.src - 0.1))
            cd = max(0.1, min(cd, self.src - ci))
        return round(ci, 3), round(cd, 3)

    def _refresh(self):
        ci, cd = self._clamped()
        self.l_out.setText(f'{ci + cd:.2f} s' +
                           ('' if self.clip['kind'] not in ('video', 'audio')
                            else f'  (of {self.src:.2f} s source)'))
        pm = None
        try:
            if self.clip['kind'] == 'video':
                pm = self.main._frame_pixmap(self.clip, ci - float(self.clip.get('in', 0)), 160, 90)
            elif self.clip['kind'] == 'image':
                pm = self.main._frame_pixmap(self.clip, 0, 160, 90)
        except Exception:
            pm = None
        self.preview.setPixmap(pm) if pm else self.preview.setText('(no preview)')

    def apply(self):
        ci, cd = self._clamped()
        old_dur = float(self.clip['dur'])
        if self.clip['kind'] in ('video', 'audio'):
            self.clip['in'] = ci
        self.clip['dur'] = cd
        # optional roll: when growing, shorten a clip that touches this one on the right
        if self.roll.isChecked() and cd > old_dur:
            ti = next((i for i, t in enumerate(self.main.proj['tracks'])
                       if any(cc['id'] == self.clip['id'] for cc in t['clips'])), None)
            if ti is not None:
                edge0 = self.clip['start'] + old_dur
                nb = next((o for o in self.main.proj['tracks'][ti]['clips']
                           if o['id'] != self.clip['id'] and abs(o['start'] - edge0) < 0.05), None)
                if nb is not None:
                    _, nB = roll_edit(self.clip, nb, cd - old_dur)
                    for k in ('start', 'dur', 'in'):
                        if k in nB:
                            nb[k] = nB[k]


class CgDialog(QDialog):
    """Edit a generated-clip descriptor (solid / gradient / shape) with a live preview."""
    def __init__(self, cg, main, parent=None):
        super().__init__(parent)
        self.main = main
        self.cg = dict(cg) if isinstance(cg, dict) else {'type': 'solid', 'color': '#3366cc'}
        self.setWindowTitle('Shape / Gradient clip'); self.setMinimumWidth(360)
        outer = QVBoxLayout(self); form = QFormLayout()
        self.type = QComboBox()
        for k, lbl in CG_TYPES:
            self.type.addItem(lbl, k)
        self.type.setCurrentIndex(max(0, [k for k, _ in CG_TYPES].index(self.cg.get('type', 'solid'))
                                      if self.cg.get('type', 'solid') in dict(CG_TYPES) else 0))
        form.addRow('Type', self.type)
        self.col = self._cbtn(self.cg.get('color', '#3366cc'))
        form.addRow('Colour / start', self.col)
        self.col2 = self._cbtn(self.cg.get('color2', '#101830'))
        form.addRow('Gradient end colour', self.col2)
        self.angle = QSpinBox(); self.angle.setRange(0, 360); self.angle.setValue(int(self.cg.get('angle', 0)))
        self.angle.setSuffix('°'); form.addRow('Gradient angle', self.angle)
        self.radial = QCheckBox('Radial (centre → edge)'); self.radial.setChecked(bool(self.cg.get('radial')))
        form.addRow('', self.radial)
        self.shape = QComboBox()
        for k, lbl in CG_SHAPES:
            self.shape.addItem(lbl, k)
        self.shape.setCurrentIndex(max(0, [k for k, _ in CG_SHAPES].index(self.cg.get('shape', 'rect'))
                                       if self.cg.get('shape', 'rect') in dict(CG_SHAPES) else 0))
        form.addRow('Shape', self.shape)
        self.fill = self._cbtn(self.cg.get('fill', '#ffcc00'))
        form.addRow('Shape fill', self.fill)
        self.transp = QCheckBox('Transparent background (overlay)')
        self.transp.setChecked(self.cg.get('bg') in (None, '') and self.cg.get('type') == 'shape'
                               or self.cg.get('type') != 'shape')
        self.shape_bg = self._cbtn(self.cg.get('bg') or '#000000')
        form.addRow('', self.transp); form.addRow('Shape background', self.shape_bg)
        outer.addLayout(form)
        self.prev = QLabel(); self.prev.setFixedSize(240, 135); self.prev.setStyleSheet('border:1px solid palette(mid);')
        outer.addWidget(self.prev, 0, Qt.AlignCenter)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        outer.addWidget(bb)
        for w in (self.type, self.shape, self.angle):
            (w.currentIndexChanged if hasattr(w, 'currentIndexChanged') else w.valueChanged).connect(self._sync)
        self.angle.valueChanged.connect(self._sync)
        self.radial.toggled.connect(self._sync); self.transp.toggled.connect(self._sync)
        self._sync()

    def _cbtn(self, initial):
        b = QPushButton(initial); b._color = initial; b.setStyleSheet(f'background:{initial};')
        def pick():
            col = QColorDialog.getColor(QColor(b._color), self, 'Pick a colour')
            if col.isValid():
                b._color = col.name(); b.setText(col.name()); b.setStyleSheet(f'background:{col.name()};')
                self._sync()
        b.clicked.connect(pick); return b

    def _sync(self, *_):
        typ = self.type.currentData()
        is_grad, is_shape = typ == 'gradient', typ == 'shape'
        self.col2.setEnabled(is_grad); self.angle.setEnabled(is_grad and not self.radial.isChecked())
        self.radial.setEnabled(is_grad)
        self.shape.setEnabled(is_shape); self.fill.setEnabled(is_shape)
        self.transp.setEnabled(is_shape); self.shape_bg.setEnabled(is_shape and not self.transp.isChecked())
        img = render_cg_frame(self.result(), 240, 135)
        pm = QPixmap(240, 135); pm.fill(QColor('#223'))
        pr = QPainter(pm); pr.drawImage(0, 0, img); pr.end()
        self.prev.setPixmap(pm)

    def result(self):
        typ = self.type.currentData()
        cg = {'type': typ}
        if typ == 'gradient':
            cg.update({'color': self.col._color, 'color2': self.col2._color,
                       'angle': self.angle.value(), 'radial': self.radial.isChecked()})
        elif typ == 'shape':
            cg.update({'shape': self.shape.currentData(), 'fill': self.fill._color,
                       'bg': None if self.transp.isChecked() else self.shape_bg._color})
        else:
            cg['color'] = self.col._color
        return cg


class MaskDialog(QDialog):
    """Edit a clip reveal-mask (shape / gradient / luma) with a live greyscale preview.
    White = visible, black = hidden; the mask multiplies into the clip's overlay alpha."""
    def __init__(self, mask, main, parent=None):
        super().__init__(parent)
        self.main = main
        self.m = dict(mask) if isinstance(mask, dict) else {}
        self.setWindowTitle('Clip mask'); self.setMinimumWidth(340)
        outer = QVBoxLayout(self); form = QFormLayout()
        self.kind = QComboBox()
        for k, lbl in MASK_KINDS:
            self.kind.addItem(lbl, k)
        cur = self.m.get('kind', 'shape')
        self.kind.setCurrentIndex(max(0, [k for k, _ in MASK_KINDS].index(cur)
                                      if cur in dict(MASK_KINDS) else 0))
        form.addRow('Mask type', self.kind)
        self.shape = QComboBox()
        self.shape.addItem('Rectangle', 'rect'); self.shape.addItem('Ellipse', 'ellipse')
        self.shape.setCurrentIndex(0 if self.m.get('shape', 'rect') == 'rect' else 1)
        form.addRow('Shape', self.shape)
        self.mx = self._sb(self.m.get('x', 0.2), 0, 1); self.my = self._sb(self.m.get('y', 0.2), 0, 1)
        self.mw = self._sb(self.m.get('w', 0.6), 0.02, 1); self.mh = self._sb(self.m.get('h', 0.6), 0.02, 1)
        form.addRow('Position x / y', self._pair(self.mx, self.my))
        form.addRow('Size w / h', self._pair(self.mw, self.mh))
        self.angle = QSpinBox(); self.angle.setRange(0, 360); self.angle.setValue(int(self.m.get('angle', 0)))
        self.angle.setSuffix('°'); form.addRow('Gradient angle', self.angle)
        self.feather = self._sb(self.m.get('feather', 0.08), 0, 0.5)
        form.addRow('Feather (soft edge)', self.feather)
        outer.addLayout(form)
        self.prev = QLabel(); self.prev.setFixedSize(240, 135); self.prev.setStyleSheet('border:1px solid palette(mid);')
        outer.addWidget(self.prev, 0, Qt.AlignCenter)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        outer.addWidget(bb)
        for w in (self.kind, self.shape):
            w.currentIndexChanged.connect(self._sync)
        for w in (self.mx, self.my, self.mw, self.mh, self.feather):
            w.valueChanged.connect(self._sync)
        self.angle.valueChanged.connect(self._sync)
        self._sync()

    def _sb(self, v, lo, hi):
        b = QDoubleSpinBox(); b.setRange(lo, hi); b.setSingleStep(0.05); b.setDecimals(2); b.setValue(float(v)); return b

    def _pair(self, a, b):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(a); h.addWidget(b); return w

    def _sync(self, *_):
        k = self.kind.currentData()
        is_shape, is_grad = k == 'shape', k == 'gradient'
        for w in (self.shape, self.mx, self.my, self.mw, self.mh):
            w.setEnabled(is_shape)
        self.angle.setEnabled(is_grad)
        self.feather.setEnabled(is_shape or is_grad)
        if k == 'luma':
            pm = QPixmap(240, 135); pm.fill(QColor('#333'))
            pr = QPainter(pm); pr.setPen(QColor('#ccc'))
            pr.drawText(QRectF(0, 0, 240, 135), Qt.AlignCenter, 'Luma mask\n(clip brightness)'); pr.end()
            self.prev.setPixmap(pm); return
        img = render_mask_frame(self.result(), 240, 135)
        self.prev.setPixmap(QPixmap.fromImage(img))

    def result(self):
        k = self.kind.currentData()
        m = {'kind': k}
        if k == 'shape':
            m.update({'shape': self.shape.currentData(), 'x': self.mx.value(), 'y': self.my.value(),
                      'w': self.mw.value(), 'h': self.mh.value(), 'feather': self.feather.value()})
        elif k == 'gradient':
            m.update({'angle': self.angle.value(), 'feather': self.feather.value()})
        return m


class ClipDialog(QDialog):
    def __init__(self, clip, main, parent=None):
        super().__init__(parent)
        self.clip = clip
        self.main = main
        self.setWindowTitle(f"Clip — {clip['name']}")
        self.setMinimumWidth(400)
        outer = QVBoxLayout(self)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QScrollArea.NoFrame)
        inner = QWidget(); form = QFormLayout(inner); scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        if clip['kind'] == 'text':
            t = clip['text']
            self.content = QTextEdit(); self.content.setPlainText(t.get('content', '')); self.content.setFixedHeight(70)
            form.addRow('Text', self.content)
            self.font = GroupedFontCombo(); self.font.setCurrentFamily(t.get('font', 'Noto Sans'))
            form.addRow('Font', self.font)
            self.size = QSpinBox(); self.size.setRange(8, 400); self.size.setValue(int(t.get('size', 64)))
            form.addRow('Font size', self.size)
            self.color = self._color_btn(t.get('color', '#ffffff'))
            form.addRow('Text colour', self.color)
            self.bg = self._color_btn(t.get('bg', '#000000'))
            form.addRow('Background', self.bg)
            self.halign = QComboBox(); self.halign.addItems(['left', 'center', 'right'])
            self.halign.setCurrentText(t.get('x', 'center'))
            form.addRow('Horizontal', self.halign)
            self.valign = QComboBox(); self.valign.addItems(['top', 'center', 'bottom'])
            self.valign.setCurrentText(t.get('y', 'center'))
            form.addRow('Vertical', self.valign)
            srow = QHBoxLayout()
            self.bold = QCheckBox('Bold'); self.bold.setChecked(bool(t.get('bold')))
            self.italic = QCheckBox('Italic'); self.italic.setChecked(bool(t.get('italic')))
            srow.addWidget(self.bold); srow.addWidget(self.italic); srow.addStretch(1)
            sw = QWidget(); sw.setLayout(srow); form.addRow('Style', sw)
            self.outline = QSpinBox(); self.outline.setRange(0, 12); self.outline.setValue(int(t.get('outline', 0)))
            self.outline.setSuffix(' px'); form.addRow('Outline', self.outline)
            self.box = QCheckBox('Draw a box behind the text'); self.box.setChecked(bool(t.get('box')))
            form.addRow('', self.box)
            # one-click style presets
            self.tstyle = QComboBox(); self.tstyle.addItem('— pick a preset —', None)
            for k, lbl, _spec in TITLE_STYLES:
                self.tstyle.addItem(lbl, k)
            self.tstyle.currentIndexChanged.connect(self._apply_title_style)
            form.addRow('Style preset', self.tstyle)
            self.tanim = QComboBox()
            for k, lbl in TEXT_ANIMS:
                self.tanim.addItem(lbl, k)
            ta = t.get('anim', 'none')
            self.tanim.setCurrentIndex(max(0, [k for k, _ in TEXT_ANIMS].index(ta) if ta in dict(TEXT_ANIMS) else 0))
            form.addRow('Animation (both)', self.tanim)
            # optional separate in / out animations (supersede the single one above)
            self.tanim_in = QComboBox()
            for k, lbl in TEXT_ANIMS_IN:
                self.tanim_in.addItem(lbl, k)
            ai = t.get('anim_in') or 'none'
            self.tanim_in.setCurrentIndex(max(0, [k for k, _ in TEXT_ANIMS_IN].index(ai) if ai in dict(TEXT_ANIMS_IN) else 0))
            form.addRow('Animate in', self.tanim_in)
            self.tanim_out = QComboBox()
            for k, lbl in TEXT_ANIMS_OUT:
                self.tanim_out.addItem(lbl, k)
            ao = t.get('anim_out') or 'none'
            self.tanim_out.setCurrentIndex(max(0, [k for k, _ in TEXT_ANIMS_OUT].index(ao) if ao in dict(TEXT_ANIMS_OUT) else 0))
            form.addRow('Animate out', self.tanim_out)
            self.tscroll = QComboBox()
            for k, lbl in SCROLL_MODES:
                self.tscroll.addItem(lbl, k)
            cs = t.get('scroll', 'none')
            self.tscroll.setCurrentIndex(max(0, [k for k, _ in SCROLL_MODES].index(cs) if cs in dict(SCROLL_MODES) else 0))
            form.addRow('Scroll (credits)', self.tscroll)
            self.tscroll_speed = QDoubleSpinBox(); self.tscroll_speed.setRange(0, 2000)
            self.tscroll_speed.setValue(float(t.get('scroll_speed', 0) or 0))
            self.tscroll_speed.setSuffix(' px/s  (0 = auto, one pass)')
            form.addRow('Scroll speed', self.tscroll_speed)

        self.dur = QDoubleSpinBox(); self.dur.setRange(0.1, 3600); self.dur.setDecimals(2)
        # the Duration field is the clip body; any freeze hold is added on top of it
        self.dur.setValue(max(0.1, clip['dur'] - freeze_hold(clip))); self.dur.setSuffix(' s')
        form.addRow('Duration', self.dur)
        self.start = QDoubleSpinBox(); self.start.setRange(0, 36000); self.start.setDecimals(2)
        self.start.setValue(clip['start']); self.start.setSuffix(' s')
        form.addRow('Start time', self.start)

        if clip['kind'] == 'color':
            self.ccol = self._color_btn(clip.get('color', '#3366cc'))
            form.addRow('Colour', self.ccol)
            # generated-clip (shape / gradient) editor; '__unset__' until the user edits it
            self._cg_pending = '__unset__'
            self.cg_btn = QPushButton('Shape / gradient…')
            self.cg_btn.setToolTip('Turn this into a gradient or a QuickShape (overlay).')
            self.cg_btn.clicked.connect(self._edit_cg)
            self._cg_refresh_btn()
            form.addRow('Generated', self.cg_btn)

        if clip['kind'] in ('video', 'audio'):
            self.vol = QDoubleSpinBox(); self.vol.setRange(0, 4); self.vol.setSingleStep(0.1)
            self.vol.setValue(clip.get('volume', 1.0))
            form.addRow('Volume ×', self.vol)
            self.pan = QDoubleSpinBox(); self.pan.setRange(-1, 1); self.pan.setSingleStep(0.1)
            self.pan.setValue(clip.get('pan', 0.0))
            form.addRow('Pan (L −1 … +1 R)', self.pan)
        if clip['kind'] in ('video', 'audio'):
            self.speed = QDoubleSpinBox(); self.speed.setRange(0.1, 10.0); self.speed.setSingleStep(0.25)
            self.speed.setValue(clip.get('speed', 1.0)); self.speed.setSuffix(' ×  (0.5 = slow-mo)')
            form.addRow('Speed', self.speed)
            afx = clip.get('audio_fx')
            self.afxstack = AudioFxEditor(afx if isinstance(afx, list) else [])
            form.addRow('Audio effects', self.afxstack)

        if clip['kind'] in ('video', 'image', 'color'):
            self.fxstack = EffectStackEditor(clip_effects(clip))
            form.addRow('Effects', self.fxstack)
            adj = clip.get('adjust') or {}
            self.bright = QDoubleSpinBox(); self.bright.setRange(-1, 1); self.bright.setSingleStep(0.05); self.bright.setValue(adj.get('brightness', 0.0))
            self.contrast = QDoubleSpinBox(); self.contrast.setRange(0, 3); self.contrast.setSingleStep(0.1); self.contrast.setValue(adj.get('contrast', 1.0))
            self.satur = QDoubleSpinBox(); self.satur.setRange(0, 3); self.satur.setSingleStep(0.1); self.satur.setValue(adj.get('saturation', 1.0))
            form.addRow('Brightness', self.bright)
            form.addRow('Contrast', self.contrast)
            form.addRow('Saturation', self.satur)
            self.rotate = QDoubleSpinBox(); self.rotate.setRange(-180, 180); self.rotate.setValue(clip.get('rotate', 0.0)); self.rotate.setSuffix('°')
            form.addRow('Rotate', self.rotate)
            self.reverse = QCheckBox('Play this clip backwards')
            self.reverse.setChecked(bool(clip.get('reverse')))
            self.reverse.setToolTip('Reverse buffers the whole clip in memory — best for short clips.')
            form.addRow('Reverse', self.reverse)
            self.freeze = QDoubleSpinBox(); self.freeze.setRange(0, 60); self.freeze.setSingleStep(0.5)
            self.freeze.setValue(freeze_hold(clip)); self.freeze.setSuffix(' s  (hold last frame)')
            form.addRow('Freeze frame', self.freeze)

        if clip['kind'] in ('video', 'image'):
            self.crop_on = QCheckBox('Crop this clip'); self.crop_on.setChecked(bool(clip.get('crop')))
            form.addRow('', self.crop_on)
            cr = clip.get('crop') or {'x': 0.0, 'y': 0.0, 'w': 1.0, 'h': 1.0}
            self.crop_x = QDoubleSpinBox(); self.crop_x.setRange(0, 0.95); self.crop_x.setSingleStep(0.05); self.crop_x.setValue(cr.get('x', 0))
            self.crop_y = QDoubleSpinBox(); self.crop_y.setRange(0, 0.95); self.crop_y.setSingleStep(0.05); self.crop_y.setValue(cr.get('y', 0))
            self.crop_w = QDoubleSpinBox(); self.crop_w.setRange(0.05, 1.0); self.crop_w.setSingleStep(0.05); self.crop_w.setValue(cr.get('w', 1))
            self.crop_h = QDoubleSpinBox(); self.crop_h.setRange(0.05, 1.0); self.crop_h.setSingleStep(0.05); self.crop_h.setValue(cr.get('h', 1))
            form.addRow('Crop left / top', self._pair(self.crop_x, self.crop_y))
            form.addRow('Crop width / height', self._pair(self.crop_w, self.crop_h))
            tf = clip.get('transform') or {'scale': 1.0, 'x': 0.5, 'y': 0.5}
            self.tf_scale = QDoubleSpinBox(); self.tf_scale.setRange(0.1, 1.0); self.tf_scale.setSingleStep(0.05); self.tf_scale.setValue(tf.get('scale', 1.0))
            self.tf_x = QDoubleSpinBox(); self.tf_x.setRange(0, 1); self.tf_x.setSingleStep(0.1); self.tf_x.setValue(tf.get('x', 0.5))
            self.tf_y = QDoubleSpinBox(); self.tf_y.setRange(0, 1); self.tf_y.setSingleStep(0.1); self.tf_y.setValue(tf.get('y', 0.5))
            form.addRow('Shrink & place (size)', self.tf_scale)
            form.addRow('…position x / y', self._pair(self.tf_x, self.tf_y))
            # pseudo-3D transform: tumble/spin in X/Y/Z (perspective). Interactive orbit
            # gizmo is out of scope — numeric X/Y/Z here drive the render fragment.
            t3 = clip.get('transform3d') or {}
            self.t3d_on = QCheckBox('3D transform (tumble / spin)')
            self.t3d_on.setChecked(bool(clip.get('transform3d')))
            self.t3d_on.setToolTip('Pseudo-3D rotation of the clip in depth (X tilt, Y turn, Z roll).')
            form.addRow('', self.t3d_on)
            self.t3d_rx = QDoubleSpinBox(); self.t3d_rx.setRange(-80, 80); self.t3d_rx.setSingleStep(5); self.t3d_rx.setValue(float(t3.get('rotX', 0)))
            self.t3d_ry = QDoubleSpinBox(); self.t3d_ry.setRange(-80, 80); self.t3d_ry.setSingleStep(5); self.t3d_ry.setValue(float(t3.get('rotY', 0)))
            self.t3d_rz = QDoubleSpinBox(); self.t3d_rz.setRange(-180, 180); self.t3d_rz.setSingleStep(5); self.t3d_rz.setValue(float(t3.get('rotZ', 0)))
            self.t3d_depth = QDoubleSpinBox(); self.t3d_depth.setRange(0, 1); self.t3d_depth.setSingleStep(0.1); self.t3d_depth.setValue(float(t3.get('depth', 0.5)))
            form.addRow('3D rotate X / Y (°)', self._pair(self.t3d_rx, self.t3d_ry))
            form.addRow('3D roll Z (°) / depth', self._pair(self.t3d_rz, self.t3d_depth))

        if clip['kind'] == 'image':
            self.kb_on = QCheckBox('Pan & zoom (Ken Burns)'); self.kb_on.setChecked(bool(clip.get('kenburns')))
            form.addRow('', self.kb_on)
            self.kb_pan = QComboBox()
            for v in ('in', 'left', 'right', 'up', 'down'):
                self.kb_pan.addItem(v.capitalize(), v)
            self.kb_pan.setCurrentText((clip.get('kenburns') or {}).get('pan', 'in').capitalize())
            form.addRow('Pan direction', self.kb_pan)

        self.fi = QDoubleSpinBox(); self.fi.setRange(0, 30); self.fi.setSingleStep(0.25); self.fi.setValue(clip.get('fade_in', 0)); self.fi.setSuffix(' s')
        self.fo = QDoubleSpinBox(); self.fo.setRange(0, 30); self.fo.setSingleStep(0.25); self.fo.setValue(clip.get('fade_out', 0)); self.fo.setSuffix(' s')
        form.addRow('Fade in', self.fi)
        form.addRow('Fade out', self.fo)

        if clip['kind'] in ('video', 'image'):
            self.pip_on = QCheckBox('Picture-in-picture overlay (smaller, positioned)')
            self.pip_on.setChecked(bool(clip.get('pip')))
            form.addRow('', self.pip_on)
            pip = clip.get('pip') or {'scale': 0.4, 'x': 0.5, 'y': 0.5}
            self.pip_scale = QDoubleSpinBox(); self.pip_scale.setRange(0.1, 1.0); self.pip_scale.setSingleStep(0.05); self.pip_scale.setValue(pip.get('scale', 0.4))
            self.pip_x = QDoubleSpinBox(); self.pip_x.setRange(0, 1); self.pip_x.setSingleStep(0.1); self.pip_x.setValue(pip.get('x', 0.5))
            self.pip_y = QDoubleSpinBox(); self.pip_y.setRange(0, 1); self.pip_y.setSingleStep(0.1); self.pip_y.setValue(pip.get('y', 0.5))
            form.addRow('PiP size', self.pip_scale)
            form.addRow('PiP x (0–1)', self.pip_x)
            form.addRow('PiP y (0–1)', self.pip_y)
            self.chroma_on = QCheckBox('Chroma key (green/blue screen)')
            self.chroma_on.setChecked(bool(clip.get('chroma')))
            form.addRow('', self.chroma_on)
            self.chroma_col = self._color_btn((clip.get('chroma') or {}).get('color', '#00ff00'))
            form.addRow('Key colour', self.chroma_col)
            self.opacity = QDoubleSpinBox(); self.opacity.setRange(0.0, 1.0); self.opacity.setSingleStep(0.05)
            self.opacity.setValue(clip.get('opacity', 1.0))
            form.addRow('Opacity (overlay)', self.opacity)
            self.pipmove_on = QCheckBox('Animate PiP across the screen (move to…)')
            self.pipmove_on.setChecked(bool((clip.get('pip') or {}).get('to')))
            form.addRow('', self.pipmove_on)
            to = (clip.get('pip') or {}).get('to') or {'x': 0.5, 'y': 0.5}
            self.pip_tx = QDoubleSpinBox(); self.pip_tx.setRange(0, 1); self.pip_tx.setSingleStep(0.1); self.pip_tx.setValue(to.get('x', 0.5))
            self.pip_ty = QDoubleSpinBox(); self.pip_ty.setRange(0, 1); self.pip_ty.setSingleStep(0.1); self.pip_ty.setValue(to.get('y', 0.5))
            form.addRow('…end x / y', self._pair(self.pip_tx, self.pip_ty))
            self.blend = QComboBox()
            for m in BLEND_MODES:
                self.blend.addItem(m.capitalize(), m)
            self.blend.setCurrentText(clip.get('blend', 'normal').capitalize())
            form.addRow('Blend mode (overlay)', self.blend)
            # reveal mask (shape / gradient / luma) — overlay-track clips only.
            self._mask_pending = '__unset__'
            self.mask_btn = QPushButton('Mask…')
            self.mask_btn.setToolTip('Reveal only part of this overlay clip (shape / gradient '
                                     'wipe / luma), feathered. Composes with chroma & opacity.')
            self.mask_btn.clicked.connect(self._edit_mask)
            form.addRow('Reveal mask', self.mask_btn)
            self._mask_refresh_btn()

        # keyframe / envelope animation (N-point) — supersedes the fixed fields above
        self._kf_pending = '__unset__'   # set to a dict/None only when the user edits
        if kf_props_for(clip):
            self.kf_btn = QPushButton('Keyframe animation…')
            self.kf_btn.setToolTip('Animate opacity / PiP position & size / volume / zoom '
                                   'with multiple keyframes over the clip.')
            self.kf_btn.clicked.connect(self._edit_keyframes)
            form.addRow('Animation', self.kf_btn)
            self._kf_refresh_btn()

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        outer.addWidget(bb)
        self.resize(430, min(680, 120 + form.rowCount() * 34))

    def _kf_refresh_btn(self):
        kf = self._kf_pending if self._kf_pending != '__unset__' else self.clip.get('keyframes')
        n = len([p for p in (kf or {}) if (kf or {}).get(p)]) if isinstance(kf, dict) else 0
        self.kf_btn.setText(f'Keyframe animation… ({n} animated)' if n else 'Keyframe animation…')

    def _edit_keyframes(self):
        dlg = KeyframeDialog(self.clip, self)
        if dlg.exec() == QDialog.Accepted:
            self._kf_pending = dlg.result()   # dict or None; committed in apply()
            self._kf_refresh_btn()

    def _pair(self, a, b):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(a); h.addWidget(b); return w

    def _color_btn(self, initial):
        b = QPushButton(initial)
        b._color = initial
        b.setStyleSheet(f'background:{initial};')

        def pick():
            col = QColorDialog.getColor(QColor(b._color), self, 'Pick a colour')
            if col.isValid():
                b._color = col.name(); b.setText(col.name()); b.setStyleSheet(f'background:{col.name()}; color:{"#000" if col.lightness()>128 else "#fff"};')
        b.clicked.connect(pick)
        return b

    def _cg_refresh_btn(self):
        cg = self._cg_pending if self._cg_pending != '__unset__' else self.clip.get('cg')
        typ = cg.get('type') if isinstance(cg, dict) else 'solid'
        self.cg_btn.setText(f'Shape / gradient… ({dict(CG_TYPES).get(typ, typ)})')

    def _edit_cg(self):
        cur = self._cg_pending if self._cg_pending != '__unset__' else cg_descriptor(self.clip)
        dlg = CgDialog(cur, self.main, self)
        if dlg.exec() == QDialog.Accepted:
            self._cg_pending = dlg.result()
            self._cg_refresh_btn()

    def _mask_refresh_btn(self):
        m = self._mask_pending if self._mask_pending != '__unset__' else self.clip.get('mask')
        k = m.get('kind') if isinstance(m, dict) else None
        self.mask_btn.setText(f'Mask… ({dict(MASK_KINDS).get(k, k)})' if k else 'Mask… (none)')

    def _edit_mask(self):
        cur = self._mask_pending if self._mask_pending != '__unset__' else self.clip.get('mask')
        dlg = MaskDialog(cur, self.main, self)
        # a "None" button lets the user clear the mask back to no-mask (byte-identical path)
        clr = dlg.findChild(QDialogButtonBox)
        clr.addButton('No mask', QDialogButtonBox.ResetRole).clicked.connect(
            lambda: (setattr(self, '_mask_pending', None), self._mask_refresh_btn(), dlg.reject()))
        if dlg.exec() == QDialog.Accepted:
            self._mask_pending = dlg.result()
            self._mask_refresh_btn()

    def _apply_title_style(self, _idx):
        key = self.tstyle.currentData()
        if not key:
            return
        spec = next((s for k, _l, s in TITLE_STYLES if k == key), None)
        if not spec:
            return
        self.font.setCurrentFamily(spec['font']); self.size.setValue(spec['size'])
        for btn, hexv in ((self.color, spec['color']), (self.bg, spec['bg'])):
            btn._color = hexv; btn.setText(hexv); btn.setStyleSheet(f'background:{hexv};')
        self.bold.setChecked(spec['bold']); self.italic.setChecked(spec['italic'])
        self.outline.setValue(spec['outline']); self.box.setChecked(spec['box'])
        self.halign.setCurrentText(spec['x']); self.valign.setCurrentText(spec['y'])

    def apply(self):
        c = self.clip
        c['dur'] = self.dur.value(); c['start'] = self.start.value()
        c['fade_in'] = self.fi.value(); c['fade_out'] = self.fo.value()
        if c['kind'] in ('video', 'image', 'color'):
            c['reverse'] = self.reverse.isChecked()
            # freeze grows the clip's timeline length: dur = body + hold. The Duration
            # field above is the body the user set, so add the hold on top of it.
            new_hold = self.freeze.value()
            c['freeze'] = {'hold': new_hold} if new_hold > 0 else None
            if new_hold > 0:
                c['dur'] = self.dur.value() + new_hold
        if c['kind'] in ('video', 'audio'):
            c['volume'] = self.vol.value(); c['pan'] = self.pan.value(); c['speed'] = self.speed.value()
            c['audio_fx'] = self.afxstack.result()
        if c['kind'] == 'color':
            c['color'] = self.ccol._color
            if getattr(self, '_cg_pending', '__unset__') != '__unset__':
                cg = self._cg_pending
                c['cg'] = cg if (isinstance(cg, dict) and cg.get('type') != 'solid') else None
                if isinstance(cg, dict) and cg.get('type') == 'solid':
                    c['color'] = cg.get('color', c['color'])
            c['name'] = dict(CG_TYPES).get((c.get('cg') or {}).get('type'), 'Colour')
        if c['kind'] in ('video', 'image', 'color'):
            c['effects'] = self.fxstack.result()
            c['effect'] = 'none'   # stack is now the source of truth
            c['adjust'] = {'brightness': self.bright.value(), 'contrast': self.contrast.value(),
                           'saturation': self.satur.value(), 'gamma': 1.0}
            c['rotate'] = self.rotate.value()
        if c['kind'] in ('video', 'image'):
            c['crop'] = ({'x': self.crop_x.value(), 'y': self.crop_y.value(),
                          'w': self.crop_w.value(), 'h': self.crop_h.value()}
                         if self.crop_on.isChecked() else None)
            c['transform'] = ({'scale': self.tf_scale.value(), 'x': self.tf_x.value(), 'y': self.tf_y.value()}
                              if (self.tf_scale.value() < 0.999 or self.tf_x.value() != 0.5 or self.tf_y.value() != 0.5)
                              else None)
            if getattr(self, 't3d_on', None) is not None and self.t3d_on.isChecked() and (
                    self.t3d_rx.value() or self.t3d_ry.value() or self.t3d_rz.value()):
                c['transform3d'] = {'rotX': self.t3d_rx.value(), 'rotY': self.t3d_ry.value(),
                                    'rotZ': self.t3d_rz.value(), 'depth': self.t3d_depth.value()}
            else:
                c['transform3d'] = None
        if c['kind'] == 'image':
            c['kenburns'] = {'zoom': 1.3, 'pan': self.kb_pan.currentData()} if self.kb_on.isChecked() else None
        if c['kind'] == 'text':
            t = c['text']
            t['content'] = self.content.toPlainText(); t['font'] = self.font.currentFamily()
            t['size'] = self.size.value(); t['color'] = self.color._color; t['bg'] = self.bg._color
            t['x'] = self.halign.currentText(); t['y'] = self.valign.currentText(); t['box'] = self.box.isChecked()
            t['bold'] = self.bold.isChecked(); t['italic'] = self.italic.isChecked()
            t['outline'] = self.outline.value(); t['anim'] = self.tanim.currentData()
            # separate in/out: store only when non-'none' (so legacy 'anim' stays authoritative otherwise)
            ain, aout = self.tanim_in.currentData(), self.tanim_out.currentData()
            t['anim_in'] = ain if ain and ain != 'none' else None
            t['anim_out'] = aout if aout and aout != 'none' else None
            t['scroll'] = self.tscroll.currentData(); t['scroll_speed'] = self.tscroll_speed.value()
            c['name'] = t['content'][:24] or 'Title'
        if c['kind'] in ('video', 'image'):
            if self.pip_on.isChecked():
                c['pip'] = {'scale': self.pip_scale.value(), 'x': self.pip_x.value(), 'y': self.pip_y.value()}
                if self.pipmove_on.isChecked():
                    c['pip']['to'] = {'x': self.pip_tx.value(), 'y': self.pip_ty.value()}
            else:
                c['pip'] = None
            if self.chroma_on.isChecked():
                c['chroma'] = {'color': self.chroma_col._color, 'similarity': 0.25}
            else:
                c['chroma'] = None
            c['opacity'] = self.opacity.value()
            c['blend'] = self.blend.currentData()
            if getattr(self, '_mask_pending', '__unset__') != '__unset__':
                c['mask'] = self._mask_pending   # dict (shape/gradient/luma) or None
        if getattr(self, '_kf_pending', '__unset__') != '__unset__':
            c['keyframes'] = self._kf_pending   # dict of N-point envelopes, or None


# ===================================================================== auto-hide panels
# Ported verbatim from GRAPHICartist (draw.py) so the suite's dock behaviour matches: a
# pinnable auto-hide helper for one side of the dock area, plus the thin reveal strip it
# shows while collapsed. Default is PINNED (nothing collapses) — the strips/animations
# only appear once a side is unpinned via the 📌 toggle / View menu.
class AutoHidePanels(QObject):
    """Auto-hide for one side of a QMainWindow's dock area. When UNPINNED the side's docks are
    HIDDEN so the canvas reclaims the width — with NO visible strip or bar. Moving the pointer to
    that window edge reveals the panels; they then STAY open until the next click (a click on a
    panel control runs it then collapses; a click anywhere else collapses). The 📌 pin keeps them
    docked. REFLOW (hide + width-animate), not overlay, so the tabified group is preserved."""

    ANIM_MS = 160          # slide duration
    EDGE_PX = 4            # how near the window edge the pointer must get to reveal
    POLL_MS = 70           # edge-watch poll interval while collapsed

    def __init__(self, win, docks, edge, name, on_state=None):
        super().__init__(win)
        self.win = win; self.docks = [d for d in docks if d is not None]
        self.edge = edge; self.name = name; self.on_state = on_state
        self.left = (edge == Qt.LeftDockWidgetArea)
        self.pinned = True; self.revealed = False
        self._target_w = None
        self._anim = None
        # Edge watcher: while collapsed, poll the cursor; touching the edge reveals the panels.
        self._edge = QTimer(self); self._edge.setInterval(self.POLL_MS)
        self._edge.timeout.connect(self._watch_edge)
        # App-wide filter so a revealed flyout collapses on the NEXT click (never on a timer).
        app = QApplication.instance()
        if app is not None: app.installEventFilter(self)

    # ---- public state machine -------------------------------------------------
    def is_pinned(self): return self.pinned

    def set_pinned(self, pinned):
        pinned = bool(pinned)
        if pinned == self.pinned and not (pinned and self.revealed):
            return
        self.pinned = pinned
        if pinned:
            self._edge.stop(); self.revealed = False
            self._show_docks()
            if self._target_w: self._set_width(self._target_w)
        else:
            if self._visible_docks():
                self._target_w = max((d.width() for d in self._visible_docks()), default=self._target_w)
            self.revealed = False
            self._hide_docks()
            self._edge.start()
        self._emit()

    def toggle_pinned(self): self.set_pinned(not self.pinned)

    def reveal(self):
        """Slide the side's panels into view (unpinned only). Stays open until a click collapses it."""
        if self.pinned or self.revealed: return
        self.revealed = True; self._edge.stop()
        self._show_docks()
        self._animate_width(0, self._target_w or 260)
        self._emit()

    def hide_panels(self):
        if self.pinned or not self.revealed: return
        self.revealed = False
        self._animate_width(self._cur_width(), 0, then_hide=True)
        self._edge.start()
        self._emit()

    # ---- helpers --------------------------------------------------------------
    def _emit(self):
        if self.on_state:
            try: self.on_state(self)
            except Exception: pass

    def _visible_docks(self):
        return [d for d in self.docks if d.isVisible() and not d.isFloating()]

    def _show_docks(self):
        for d in self.docks:
            if not d.isFloating(): d.setVisible(True)

    def _hide_docks(self):
        for d in self.docks:
            if not d.isFloating(): d.setVisible(False)

    def _cur_width(self):
        return max((d.width() for d in self._visible_docks()), default=0)

    def _set_width(self, w):
        v = self._visible_docks()
        if v:
            try: self.win.resizeDocks(v, [max(40, int(w))] * len(v), Qt.Horizontal)
            except Exception: pass

    def _animate_width(self, w0, w1, then_hide=False):
        v = self._visible_docks()
        if not v:
            if then_hide: self._hide_docks()
            return
        if self._anim is not None:
            self._anim.stop(); self._anim = None
        anim = QVariantAnimation(self)
        anim.setStartValue(int(w0)); anim.setEndValue(int(w1))
        anim.setDuration(self.ANIM_MS); anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.valueChanged.connect(lambda val: self._set_width(val))
        def done():
            if then_hide: self._hide_docks()
            self._anim = None
        anim.finished.connect(done)
        self._anim = anim; anim.start()

    def _central_band(self):
        """Global (top, bottom) y of the central widget, so the edge-watch only fires beside the
        canvas — not up over the menu bar / toolbars."""
        c = self.win.centralWidget()
        if c is None: return None
        y = c.mapToGlobal(QPoint(0, 0)).y()
        return y, y + c.height()

    def _watch_edge(self):
        """Reveal when the cursor reaches this side's window edge (collapsed + window active)."""
        if self.pinned or self.revealed or not self.win.isActiveWindow():
            return
        gp = QCursor.pos()
        g = self.win.geometry()
        if not g.adjusted(-2, -2, 2, 2).contains(gp):
            return
        band = self._central_band()
        if band and not (band[0] <= gp.y() <= band[1]):
            return
        near = abs(gp.x() - g.left()) <= self.EDGE_PX if self.left else abs(gp.x() - g.right()) <= self.EDGE_PX
        if near:
            self.reveal()

    def _pointer_inside(self):
        """True if the cursor is anywhere in the revealed panel column (incl. over a child button)."""
        from PySide6.QtCore import QRect
        gp = QCursor.pos()
        u = None
        for d in self._visible_docks():
            try:
                r = QRect(d.mapToGlobal(QPoint(0, 0)), d.size())
                u = r if u is None else u.united(r)
            except Exception: pass
        return u is not None and u.adjusted(-6, -6, 6, 6).contains(gp)

    # ---- event filter: click-to-close (reveal is handled by the edge watcher) --
    def eventFilter(self, obj, ev):
        if self.pinned:
            return False
        if self.revealed and ev.type() == QEvent.MouseButtonPress:
            if self._pointer_inside():
                QTimer.singleShot(0, self.hide_panels)
            else:
                self.hide_panels()
        return False


class _RevealStrip(QFrame):
    """The thin vertical tab shown flush to a window edge while its side is collapsed. Paints an
    arrow pointing INTO the window plus the side name rotated vertically; a click reveals the side."""
    clicked = Signal()

    def __init__(self, parent, left, name):
        super().__init__(parent)
        self.left = left; self.name = name
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(f'Show the {name} panels (click to reveal; use the 📌 to pin them open)')
        self.setAttribute(Qt.WA_StyledBackground, True)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        p.fillRect(self.rect(), pal.window().color().darker(108))
        edge = QColor(pal.mid().color())
        r = self.rect()
        if self.left: p.fillRect(r.right() - 1, r.top(), 1, r.height(), edge)
        else: p.fillRect(r.left(), r.top(), 1, r.height(), edge)
        p.setPen(pal.text().color())
        f = QFont(); f.setPixelSize(11); p.setFont(f)
        arrow = '▸' if self.left else '◂'
        p.drawText(QRectF(0, 6, r.width(), 16), Qt.AlignCenter, arrow)
        p.save(); p.translate(r.width() / 2, r.height() / 2)
        p.rotate(90 if self.left else -90)
        f2 = QFont(); f2.setPixelSize(10); p.setFont(f2)
        p.drawText(QRectF(-r.height() / 2, -r.width() / 2, r.height(), r.width()),
                   Qt.AlignCenter, self.name)
        p.restore()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton: self.clicked.emit()
        super().mouseReleaseEvent(e)


# ===================================================================== audio levels meter
class LevelMeter(QWidget):
    """A compact stereo VU/dB meter for the preview pane (MoviePlus "Levels Meter").
    Two vertical bars (L / R) with a peak hold-line and a red clip indicator that lights
    when the level reaches 0 dB. Levels are pushed in via set_levels(l, r) as 0..1 linear
    amplitudes; the widget converts to a dB-ish scale, applies a fast-attack/slow-release
    smoothing, and holds the peak. Idle (no playback) shows an empty meter."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(46)
        self.setMinimumHeight(120)
        self._l = 0.0; self._r = 0.0            # smoothed display levels (0..1)
        self._pl = 0.0; self._pr = 0.0          # peak-hold (0..1)
        self._clip = False
        self.setToolTip('Audio levels (L / R). The top bar turns red when the signal clips (0 dB).')

    def set_levels(self, l, r):
        l = max(0.0, min(1.2, float(l))); r = max(0.0, min(1.2, float(r)))
        # fast attack, slow release
        self._l = l if l > self._l else self._l * 0.80 + l * 0.20
        self._r = r if r > self._r else self._r * 0.80 + r * 0.20
        self._pl = max(self._pl * 0.98, self._l)
        self._pr = max(self._pr * 0.98, self._r)
        if l >= 0.995 or r >= 0.995:
            self._clip = True
        self.update()

    def reset(self):
        self._l = self._r = self._pl = self._pr = 0.0; self._clip = False; self.update()

    def _bar(self, p, x, w, val, peak):
        h = self.height() - 22
        top = 16
        # gradient green→yellow→red up the bar
        grad = QLinearGradient(0, top + h, 0, top)
        grad.setColorAt(0.0, QColor('#39d353')); grad.setColorAt(0.7, QColor('#e3c93b'))
        grad.setColorAt(1.0, QColor('#e2574c'))
        p.fillRect(QRect(x, top, w, h), QColor('#14171c'))
        bh = int(h * min(1.0, val))
        if bh > 0:
            p.fillRect(QRect(x, top + h - bh, w, bh), QBrush(grad))
        if peak > 0.01:
            py = top + h - int(h * min(1.0, peak))
            p.fillRect(QRect(x, py, w, 2), QColor('#cfe8ff'))

    def paintEvent(self, _):
        p = QPainter(self)
        pal = self.palette()
        p.fillRect(self.rect(), pal.window().color().darker(106))
        # clip indicator
        clip_col = QColor('#e2574c') if self._clip else pal.mid().color()
        p.fillRect(QRect(6, 3, self.width() - 12, 9), clip_col)
        p.setPen(QColor('#11141a')); f = QFont(); f.setPixelSize(7); f.setBold(True); p.setFont(f)
        p.drawText(QRect(6, 2, self.width() - 12, 10), Qt.AlignCenter, 'CLIP')
        self._bar(p, 8, 13, self._l, self._pl)
        self._bar(p, 25, 13, self._r, self._pr)
        p.setPen(QColor('#8891a0')); f2 = QFont(); f2.setPixelSize(8); p.setFont(f2)
        p.drawText(QRect(8, self.height() - 12, 13, 12), Qt.AlignCenter, 'L')
        p.drawText(QRect(25, self.height() - 12, 13, 12), Qt.AlignCenter, 'R')


def audio_envelope(path, step=0.1):
    """Compute a per-`step`-seconds stereo RMS envelope from an audio/video file via
    one ffmpeg astats pass. Returns a list of (l, r) linear amplitudes 0..1, or [] on
    failure / no audio. Used to drive the preview LevelMeter in sync with playback."""
    if not FFMPEG or not path or not os.path.isfile(path):
        return []
    nsamp = max(1, int(48000 * step))
    try:
        r = subprocess.run(
            [FFMPEG, '-hide_banner', '-nostats', '-i', path,
             '-af', (f"aresample=48000,asetnsamples=n={nsamp}:p=0,"
                     f"astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level"),
             '-f', 'null', '-'],
            capture_output=True, text=True, timeout=60)
        out = (r.stderr or '') + (r.stdout or '')
    except Exception:
        return []
    env = []
    for line in out.splitlines():
        line = line.strip()
        if 'RMS_level=' in line:
            try:
                db = float(line.split('RMS_level=')[1].split()[0])
            except (ValueError, IndexError):
                continue
            # -inf / very low → 0; map -60..0 dB → 0..1
            amp = 0.0 if db < -90 else max(0.0, min(1.0, (db + 60.0) / 60.0))
            env.append((amp, amp))
    return env


# ===================================================================== disc authoring
def _which(name):
    return shutil.which(name)


def build_disc_menu_bg(main, chapters, W, H, title='My Movie', bg_color='#101820',
                       accent='#ffd166'):
    """Render a DVD-style menu background: the disc title at the top and a grid of
    chapter thumbnail 'buttons' (number + title). Returns a QImage. Pure-ish (uses the
    main window's storyboard_thumb for chapter frames)."""
    img = QImage(W, H, QImage.Format_RGB32); img.fill(QColor(bg_color))
    p = QPainter(img)
    f = QFont(); f.setPixelSize(int(H * 0.08)); f.setBold(True); p.setFont(f)
    p.setPen(QColor('#ffffff'))
    p.drawText(QRect(0, int(H * 0.04), W, int(H * 0.12)), Qt.AlignCenter, title)
    # grid of chapter buttons
    n = max(1, len(chapters))
    cols = min(3, n); rows = (n + cols - 1) // cols
    tw = int(W * 0.26); th = int(tw * 9 / 16)
    gx = (W - cols * tw) // (cols + 1); gy = int(H * 0.06)
    y0 = int(H * 0.20)
    fb = QFont(); fb.setPixelSize(max(10, int(H * 0.028))); p.setFont(fb)
    for i, ch in enumerate(chapters):
        r = i // cols; c = i % cols
        x = gx + c * (tw + gx); y = y0 + r * (th + gy + int(H * 0.05))
        thumb = ch.get('thumb')
        if thumb is not None and not thumb.isNull():
            p.drawImage(QRect(x, y, tw, th), thumb)
        else:
            p.fillRect(QRect(x, y, tw, th), QColor('#263040'))
        p.setPen(QColor(accent)); p.drawRect(QRect(x, y, tw, th))
        p.setPen(QColor('#ffffff'))
        p.drawText(QRect(x, y + th + 2, tw, int(H * 0.05)), Qt.AlignHCenter | Qt.AlignTop,
                   f"{i+1}. {ch.get('title') or 'Chapter ' + str(i+1)}")
    p.end()
    return img


class DiscAuthorDialog(QDialog):
    """Template-driven Menu Designer + DVD-folder/ISO (or MP4-with-HTML-menu) export.
    PHYSICAL BURNING IS OUT OF SCOPE — this produces a navigable menu + a disc image /
    folder the user can burn with their OS tool. Chapters come from chapter-flagged
    markers; each becomes a menu button linking to that time."""

    TEMPLATES = [('modern', 'Modern', '#101820', '#ffd166'),
                 ('seasons', 'Seasons', '#1d2b1f', '#9bd36a'),
                 ('funky', 'Funky', '#2a1030', '#ff6ec7'),
                 ('moods', 'Moods', '#1a1a24', '#7aa2f7')]

    def __init__(self, main, parent=None):
        super().__init__(parent)
        self.main = main
        self.setWindowTitle('Author disc — Menu Designer'); self.setMinimumSize(560, 460)
        v = QVBoxLayout(self)
        v.addWidget(QLabel('Build a navigable disc <b>menu</b> and a DVD-Video folder / ISO '
                           '(or an MP4 + HTML menu).<br><i>Physical burning is not included — '
                           'burn the ISO/folder with your OS tool.</i>'))
        form = QFormLayout(); v.addLayout(form)
        self.title_ed = QLineEdit(os.path.splitext(os.path.basename(main.path))[0] if main.path else 'My Movie')
        form.addRow('Disc title', self.title_ed)
        self.tmpl = QComboBox()
        for k, lbl, _bg, _ac in self.TEMPLATES:
            self.tmpl.addItem(lbl, k)
        self.tmpl.currentIndexChanged.connect(self._refresh_preview)
        form.addRow('Menu template', self.tmpl)
        self.fmt = QComboBox()
        self.fmt.addItem('MP4 + HTML menu (always available)', 'mp4html')
        if _which('dvdauthor') and (_which('genisoimage') or _which('mkisofs')):
            self.fmt.addItem('DVD-Video folder + ISO (dvdauthor)', 'dvd')
        else:
            self.fmt.addItem('DVD-Video folder + ISO (needs dvdauthor + genisoimage)', 'dvd_unavail')
        form.addRow('Output', self.fmt)
        self.preview = QLabel(); self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(220); self.preview.setStyleSheet('background:black;')
        v.addWidget(self.preview, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.write_btn = QPushButton('Build disc…'); bb.addButton(self.write_btn, QDialogButtonBox.AcceptRole)
        bb.accepted.connect(self._build); bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.title_ed.textChanged.connect(lambda _: self._refresh_preview())
        self._refresh_preview()

    def _chapters(self):
        """Chapter list from chapter-flagged markers (or a single 'whole movie' entry)."""
        total = max(0.1, project_duration(self.main.proj))
        marks = sorted((_marker_dict(m) for m in self.main.proj.get('markers', [])),
                       key=lambda m: float(m['t']))
        marks = [m for m in marks if m.get('chapter')]
        if not marks:
            marks = [{'t': 0.0, 'title': 'Play movie'}]
        chaps = []
        for m in marks:
            t = float(m['t'])
            self.main.timeline.playhead = t
            thumb = self.main._compose_still(240, 135, border=False)
            chaps.append({'t': t, 'title': m.get('title') or '', 'thumb': thumb})
        return chaps

    def _refresh_preview(self):
        k = self.tmpl.currentData()
        _, _lbl, bg, ac = next((t for t in self.TEMPLATES if t[0] == k), self.TEMPLATES[0])
        img = build_disc_menu_bg(self.main, self._chapters(), 480, 270,
                                 title=self.title_ed.text() or 'My Movie', bg_color=bg, accent=ac)
        self.preview.setPixmap(QPixmap.fromImage(img))

    def _build(self):
        fmt = self.fmt.currentData()
        if fmt == 'dvd_unavail':
            QMessageBox.information(self, 'Disc', 'DVD authoring needs the "dvdauthor" and '
                                    '"genisoimage" (or "mkisofs") tools installed.\n'
                                    'Falling back to MP4 + HTML menu.')
            fmt = 'mp4html'
        outdir = QFileDialog.getExistingDirectory(self, 'Choose an output folder for the disc',
                                                  _just_dir('pics'))
        if not outdir:
            return
        k = self.tmpl.currentData()
        _, _lbl, bg, ac = next((t for t in self.TEMPLATES if t[0] == k), self.TEMPLATES[0])
        title = self.title_ed.text() or 'My Movie'
        discdir = os.path.join(outdir, _safe_name(title) + '_disc')
        os.makedirs(discdir, exist_ok=True)
        chaps = self._chapters()
        # 1) menu background image
        menu_img = build_disc_menu_bg(self.main, chaps, 1280, 720, title=title, bg_color=bg, accent=ac)
        menu_png = os.path.join(discdir, 'menu.png'); menu_img.save(menu_png, 'PNG')
        # 2) render the movie to an MP4 in the disc folder
        movie_mp4 = os.path.join(discdir, 'movie.mp4')
        self._pending = (fmt, discdir, chaps, movie_mp4, menu_png)
        self.main._render_to(movie_mp4, preview=False, then=self._after_render,
                             out_h=720, crf=20, preset='mp4', square=False)

    def _after_render(self, ok, path):
        if not ok:
            QMessageBox.warning(self, 'Disc', f'Rendering the movie failed:\n{path}')
            return
        fmt, discdir, chaps, movie_mp4, menu_png = self._pending
        # 3a) always write an HTML menu that links chapters by time (navigable in a browser)
        html = ['<!doctype html><meta charset=utf-8><title>%s</title>' % self.title_ed.text(),
                '<style>body{background:#111;color:#eee;font-family:sans-serif;text-align:center}',
                'a{color:#ffd166;display:inline-block;margin:8px;text-decoration:none}</style>',
                '<h1>%s</h1>' % self.title_ed.text(),
                '<video id=v src="movie.mp4" controls width="80%"></video><div>']
        for i, ch in enumerate(chaps):
            html.append('<a href="#" onclick="document.getElementById(\'v\').currentTime=%.2f;'
                        'document.getElementById(\'v\').play();return false">%d. %s</a>'
                        % (ch['t'], i + 1, (ch['title'] or f'Chapter {i+1}')))
        html.append('</div>')
        with open(os.path.join(discdir, 'menu.html'), 'w') as fh:
            fh.write('\n'.join(html))
        made_iso = None
        if fmt == 'dvd':
            made_iso = self._author_dvd(discdir, movie_mp4, chaps)
        msg = f'Disc assembled in:\n{discdir}\n\n• menu.html (navigable menu)\n• menu.png\n• movie.mp4'
        if made_iso:
            msg += f'\n• {os.path.basename(made_iso)} (burnable ISO)'
        _justapps_recent('movie', movie_mp4)
        QMessageBox.information(self, 'Disc built', msg)
        self.accept()

    def _author_dvd(self, discdir, movie_mp4, chaps):
        """Transcode to DVD MPEG-2, run dvdauthor to make VIDEO_TS, then genisoimage → ISO.
        Returns the ISO path on success, else None. Best-effort; failures are reported."""
        try:
            dvd_mpg = os.path.join(discdir, 'movie.mpg')
            r = subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error', '-i', movie_mp4,
                                '-target', 'pal-dvd', dvd_mpg], capture_output=True, text=True)
            if r.returncode != 0:
                return None
            video_ts = os.path.join(discdir, 'VIDEO_TS')
            shutil.rmtree(os.path.join(discdir, 'VIDEO_TS'), ignore_errors=True)
            shutil.rmtree(os.path.join(discdir, 'AUDIO_TS'), ignore_errors=True)
            chap_times = ','.join(_dvd_timecode(c['t']) for c in chaps) or '0'
            xml = (f'<dvdauthor dest="{discdir}"><vmgm /><titleset><titles>'
                   f'<pgc><vob file="{dvd_mpg}" chapters="{chap_times}" /></pgc>'
                   f'</titles></titleset></dvdauthor>')
            xmlf = os.path.join(discdir, 'dvdauthor.xml')
            with open(xmlf, 'w') as fh:
                fh.write(xml)
            env = dict(os.environ, VIDEO_FORMAT='PAL')
            r = subprocess.run(['dvdauthor', '-x', xmlf], capture_output=True, text=True, env=env)
            if r.returncode != 0 or not os.path.isdir(video_ts):
                return None
            iso = os.path.join(discdir, 'disc.iso')
            mkiso = _which('genisoimage') or _which('mkisofs')
            if mkiso:
                subprocess.run([mkiso, '-dvd-video', '-o', iso, discdir],
                               capture_output=True, text=True)
                return iso if os.path.isfile(iso) else None
        except Exception:
            return None
        return None


def _safe_name(s):
    return ''.join(ch if ch.isalnum() or ch in ' -_' else '_' for ch in (s or 'movie')).strip() or 'movie'


def _dvd_timecode(t):
    t = max(0.0, float(t)); h = int(t // 3600); m = int((t % 3600) // 60); s = t % 60
    return f'{h:02d}:{m:02d}:{s:06.3f}'


# ===================================================================== startup assistant
class StartupAssistant(QDialog):
    """MOVIEeditor Startup Assistant — a launch dialog in the "just a… CREATORsuite"
    house style (branded banner header + a left sidebar of modes). It offers New project
    (with preset resolutions / aspects + a custom size), Open a .movp project, QuickMovie,
    recent files (from the shared ~/.local/share/justapps/recents.json log) and links to
    the bundled User Guide / Quick Start. Purely additive — the main window stays fully
    usable if it is dismissed. The chosen action is reported back via result_* attributes
    (mirrors PAGEdesigner), and the startup() method on Main routes it."""

    # New-project presets: (name, width, height, fps, sub-label). A video editor starts
    # from a frame size + aspect, not a paper size.
    PRESETS = [
        ('Widescreen (16:9)', [
            ('1080p Full HD', 1920, 1080, 30, '1920×1080 · 30fps'),
            ('720p HD', 1280, 720, 30, '1280×720 · 30fps'),
            ('4K UHD', 3840, 2160, 30, '3840×2160 · 30fps'),
            ('1080p Cinematic', 1920, 1080, 24, '1920×1080 · 24fps'),
        ]),
        ('Phone & Social', [
            ('Vertical (9:16)', 1080, 1920, 30, '1080×1920 · phones'),
            ('Square (1:1)', 1080, 1080, 30, '1080×1080 · social'),
            ('Portrait (4:5)', 1080, 1350, 30, '1080×1350 · social'),
        ]),
        ('Standard (4:3)', [
            ('SD 4:3', 640, 480, 30, '640×480 · 30fps'),
            ('PAL 4:3', 720, 576, 25, '720×576 · 25fps'),
        ]),
    ]

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        # result_* mirror PAGEdesigner: startup() reads these back after exec().
        self.result_new = None        # (w, h, fps) for a new project
        self.result_path = None       # a .movp project to open
        self.result_quickmovie = False
        self.setWindowTitle(f'{APP} — Startup Assistant')
        self.resize(820, 560)
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)

        # ---- branded banner header (shared suite style) ----
        head = self._make_header()
        root.addWidget(head)

        body = QWidget(); root.addWidget(body, 1)
        bl = QVBoxLayout(body); bl.setContentsMargins(12, 10, 12, 10)

        top = QHBoxLayout(); bl.addLayout(top, 1)
        self.nav = QListWidget(); self.nav.setFixedWidth(168); self.nav.setIconSize(QSize(26, 26)); self.nav.setSpacing(4)
        for sp, text in ((QStyle.SP_FileIcon, 'New Project'),
                         (QStyle.SP_DirOpenIcon, 'Open'),
                         (QStyle.SP_MediaPlay, 'QuickMovie'),
                         (QStyle.SP_FileDialogDetailedView, 'Recent')):
            it = QListWidgetItem(self.style().standardIcon(sp), text); self.nav.addItem(it)
        top.addWidget(self.nav)
        self.stack = QStackedWidget(); top.addWidget(self.stack, 1)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)

        self.stack.addWidget(self._new_page())
        self.stack.addWidget(self._open_page())
        self.stack.addWidget(self._quickmovie_page())
        self.stack.addWidget(self._recent_page())

        # ---- footer: learn links + "show at startup" + close ----
        bottom = QHBoxLayout(); bl.addLayout(bottom)
        qs = QPushButton('Quick Start'); qs.clicked.connect(lambda: self.win._open_doc(QUICKSTART))
        ug = QPushButton('User Guide'); ug.clicked.connect(lambda: self.win._open_doc(MANUAL))
        bottom.addWidget(qs); bottom.addWidget(ug)
        bottom.addStretch(1)
        self.show_cb = QCheckBox('Show this when MOVIEeditor opens')
        self.show_cb.setChecked(win.settings.value('showStartup', True, type=bool))
        bottom.addWidget(self.show_cb)
        close = QPushButton('Close'); close.clicked.connect(self.reject); bottom.addWidget(close)
        self.nav.setCurrentRow(0)

    def _make_header(self):
        """The branded header: the bundled banner.png if present, else a drawn gradient
        strip with the 'just a… MOVIEeditor' wordmark (keeps the suite look with no asset)."""
        if os.path.isfile(BANNER_IMG):
            pm = QPixmap(BANNER_IMG)
            if not pm.isNull():
                lab = QLabel(); lab.setAlignment(Qt.AlignCenter)
                lab.setPixmap(pm.scaledToWidth(820, Qt.SmoothTransformation))
                lab.setStyleSheet('background:palette(window);')
                return lab
        # Fallback: a drawn gradient banner.
        head = QFrame(); head.setFixedHeight(84); head.setAutoFillBackground(True)
        pm = QPixmap(820, 84)
        g = QLinearGradient(0, 0, 820, 0)
        g.setColorAt(0.0, QColor('#6a3fd6')); g.setColorAt(1.0, QColor('#c0392b'))
        p = QPainter(pm); p.fillRect(pm.rect(), QBrush(g))
        p.setPen(QColor('#ffffff'))
        f = QFont(); f.setPointSize(11); f.setItalic(True); p.setFont(f)
        p.drawText(QRectF(24, 18, 760, 24), Qt.AlignLeft | Qt.AlignVCenter, 'just a…')
        f2 = QFont(); f2.setPointSize(22); f2.setBold(True); p.setFont(f2)
        p.drawText(QRectF(24, 36, 760, 40), Qt.AlignLeft | Qt.AlignVCenter, 'MOVIEeditor')
        p.end()
        lab = QLabel(head); lab.setPixmap(pm)
        hl = QVBoxLayout(head); hl.setContentsMargins(0, 0, 0, 0); hl.addWidget(lab)
        return lab if False else head

    def _new_page(self):
        area = QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QFrame.NoFrame)
        inner = QWidget(); area.setWidget(inner); nl = QVBoxLayout(inner)
        nl.addWidget(QLabel('<b>Start a new movie</b> — choose a frame size &amp; aspect, or set your own.'))
        from PySide6.QtWidgets import QGridLayout
        for cat, items in self.PRESETS:
            lab = QLabel(cat); lab.setStyleSheet('font-weight:600;margin-top:10px'); nl.addWidget(lab)
            grid = QGridLayout(); grid.setSpacing(8); nl.addLayout(grid)
            for i, (name, w, h, fps, sub) in enumerate(items):
                b = QToolButton(); b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
                b.setIcon(self._preset_icon(w, h)); b.setIconSize(QSize(58, 58))
                b.setText(f'{name}\n{sub}'); b.setFixedSize(136, 112)
                b.setAutoRaise(True); b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(lambda _=0, W=w, H=h, F=fps: self._make_new(W, H, F))
                grid.addWidget(b, i // 4, i % 4)
        cl = QLabel('Custom size'); cl.setStyleSheet('font-weight:600;margin-top:12px'); nl.addWidget(cl)
        cr = QHBoxLayout(); nl.addLayout(cr)
        self.cw = QSpinBox(); self.cw.setRange(16, 7680); self.cw.setValue(1920); self.cw.setSuffix(' px')
        self.ch = QSpinBox(); self.ch.setRange(16, 4320); self.ch.setValue(1080); self.ch.setSuffix(' px')
        self.cfps = QComboBox(); [self.cfps.addItem(str(f), f) for f in (24, 25, 30, 50, 60)]; self.cfps.setCurrentText('30')
        cbtn = QPushButton('Create')
        cbtn.clicked.connect(lambda: self._make_new(self.cw.value(), self.ch.value(), self.cfps.currentData()))
        cr.addWidget(QLabel('W')); cr.addWidget(self.cw); cr.addWidget(QLabel('H')); cr.addWidget(self.ch)
        cr.addWidget(QLabel('fps')); cr.addWidget(self.cfps); cr.addWidget(cbtn); cr.addStretch(1)
        nl.addStretch(1)
        return area

    def _preset_icon(self, w, h):
        S = 58; pm = QPixmap(S, S); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
        scale = (S - 12) / max(w, h)
        rw, rh = w * scale, h * scale
        x, y = (S - rw) / 2, (S - rh) / 2
        p.fillRect(QRectF(x + 2, y + 3, rw, rh), QColor(0, 0, 0, 40))
        p.fillRect(QRectF(x, y, rw, rh), QColor('#1b1e24'))
        p.setPen(QPen(QColor('#5a6472'))); p.drawRect(QRectF(x, y, rw, rh))
        # a little "play" triangle to read as video
        p.setPen(Qt.NoPen); p.setBrush(QColor('#c84b3a'))
        cx, cy = x + rw / 2, y + rh / 2; r = min(rw, rh) * 0.22
        p.drawPolygon(QPolygonF([QPointF(cx - r * 0.7, cy - r), QPointF(cx - r * 0.7, cy + r), QPointF(cx + r, cy)]))
        p.end()
        return QIcon(pm)

    def _make_new(self, w, h, fps):
        self.result_new = (int(w), int(h), int(fps)); self.accept()

    def _open_page(self):
        op = QWidget(); ol = QVBoxLayout(op)
        ol.addWidget(QLabel('<b>Open a project</b>'))
        b = QPushButton(f'Browse for a {EXT} project…'); b.clicked.connect(self._browse)
        ol.addWidget(b)
        ol.addWidget(QLabel('Recent projects:'))
        self.olist = QListWidget(); ol.addWidget(self.olist, 1)
        for p in self._recent_files():
            it = QListWidgetItem(self.style().standardIcon(QStyle.SP_FileIcon),
                                 f'{os.path.basename(p)}\n{os.path.dirname(p)}')
            it.setData(Qt.UserRole, p); it.setToolTip(p); self.olist.addItem(it)
        if not self.olist.count():
            self.olist.addItem('No recent projects yet.'); self.olist.setEnabled(False)
        self.olist.itemDoubleClicked.connect(self._open_recent)
        return op

    def _quickmovie_page(self):
        qp = QWidget(); ql = QVBoxLayout(qp)
        ql.addWidget(QLabel('<b>QuickMovie</b> — turn a batch of photos &amp; clips into a finished '
                            'movie in a couple of steps, with a theme that adds titles, transitions '
                            'and Ken Burns automatically.'))
        qb = QPushButton(self.style().standardIcon(QStyle.SP_MediaPlay), '  Launch QuickMovie Studio…')
        qb.setIconSize(QSize(24, 24)); qb.clicked.connect(self._launch_quickmovie)
        ql.addWidget(qb)
        ql.addStretch(1)
        return qp

    def _recent_page(self):
        rp = QWidget(); rl = QVBoxLayout(rp)
        rl.addWidget(QLabel('<b>Recent files</b> — projects you worked on recently.'))
        self.rlist = QListWidget(); rl.addWidget(self.rlist, 1)
        for p in self._recent_files():
            it = QListWidgetItem(self.style().standardIcon(QStyle.SP_FileIcon),
                                 f'{os.path.basename(p)}\n{os.path.dirname(p)}')
            it.setData(Qt.UserRole, p); it.setToolTip(p); self.rlist.addItem(it)
        if not self.rlist.count():
            self.rlist.addItem('No recent files yet.'); self.rlist.setEnabled(False)
        self.rlist.itemDoubleClicked.connect(self._open_recent)
        return rp

    def _recent_files(self):
        """Recent projects from the shared just-a-apps recents log (best-effort).
        Only things this app can OPEN are offered — its own .movp and a Serif
        MoviePlus .mvp (mp4 renders are also logged under 'movie')."""
        out = []
        try:
            log = os.path.join(os.path.expanduser('~/.local/share/justapps'), 'recents.json')
            if os.path.isfile(log):
                with open(log) as fh:
                    data = json.load(fh)
                for e in data:
                    if not isinstance(e, dict) or e.get('app') != 'movie':
                        continue
                    p = e.get('path')
                    if (isinstance(p, str) and p.lower().endswith((EXT, MVP_EXT))
                            and os.path.isfile(p) and p not in out):
                        out.append(p)
        except Exception:
            pass
        return out[:10]

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, 'Open project', _just_dir('docs'),
            f'Projects (*{EXT} *{MVP_EXT});;MOVIEeditor projects (*{EXT});;'
            f'Serif MoviePlus projects (*{MVP_EXT});;All files (*)')
        if path:
            self.result_path = path; self.accept()

    def _open_recent(self, it):
        p = it.data(Qt.UserRole)
        if p and os.path.isfile(p):
            self.result_path = p; self.accept()

    def _launch_quickmovie(self):
        self.result_quickmovie = True; self.accept()

    def done(self, r):
        self.win.settings.setValue('showStartup', self.show_cb.isChecked())
        if getattr(self.win, 'startup_dlg', None) is self:
            self.win.startup_dlg = None
        super().done(r)


# ===================================================================== main window
class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings(ORG, 'MOVIEeditor')
        self.startup_dlg = None   # the live StartupAssistant, if open
        self.proj = default_project()
        self.path = None
        self._undo = []
        self._redo = []
        self.render_worker = None
        self.waves = {}   # src path -> QImage waveform (or False if none)
        self.setWindowTitle(APP)
        self.resize(1200, 760)

        self._build_media_dock()
        self._build_preview()
        self._build_right_panel()
        self._build_timeline()
        self._build_actions()
        self._layout_docks()
        self.build_autohide()
        self.statusBar().showMessage('Ready — import clips from the Media bin, then drop them on the timeline.')
        self._refresh_title()
        QTimer.singleShot(0, self._check_ffmpeg)

    # -- dock helper (matches GRAPHICartist: hidden native title bar, not floatable) ----------
    def _dock(self, title, widget, areas=None):
        d = QDockWidget(title, self)
        # Hide Qt's native dock title bar (no float "diamond" / close button) by giving it an
        # empty title-bar widget — panels can't accidentally pop into a floating window. The
        # windowTitle is kept so a tabified group still labels its tabs.
        d.setFeatures(QDockWidget.DockWidgetMovable)
        if areas is not None:
            d.setAllowedAreas(areas)
        d.setWidget(widget)
        d.setTitleBarWidget(QWidget())
        return d

    # -- UI construction -------------------------------------------------------
    def _build_preview(self):
        central = QWidget(); v = QVBoxLayout(central); v.setContentsMargins(6, 6, 6, 6)
        self.video = QVideoWidget(); self.video.setMinimumHeight(140)
        self.video.setStyleSheet('background:black;')
        self.player = QMediaPlayer(); self.audio_out = QAudioOutput()
        self.player.setAudioOutput(self.audio_out); self.player.setVideoOutput(self.video)
        self.still = QLabel('Preview'); self.still.setAlignment(Qt.AlignCenter)
        self.still.setStyleSheet('background:black; color:#667;'); self.still.setMinimumHeight(140)
        # preview row: video/still on the left, the audio levels meter on the right
        prow = QWidget(); ph = QHBoxLayout(prow); ph.setContentsMargins(0, 0, 0, 0); ph.setSpacing(4)
        vid_wrap = QWidget(); vv = QVBoxLayout(vid_wrap); vv.setContentsMargins(0, 0, 0, 0)
        vv.addWidget(self.video, 1); vv.addWidget(self.still, 1)
        self.level_meter = LevelMeter()
        ph.addWidget(vid_wrap, 1); ph.addWidget(self.level_meter)
        v.addWidget(prow, 1)
        self.video.hide()
        # levels-meter envelope (computed from the cached preview; driven by playback pos)
        self._level_env = []
        self._show_meter = True
        # cached-preview state (see _preview_signature / _can_reuse_preview)
        self._preview_path = os.path.join(tempfile.gettempdir(), 'justmovie_preview.mp4')
        self._preview_hash = None     # signature the cached file was rendered from
        self._scrub_grab = False      # True while the user drags the scrubber
        # scrub slider
        self.scrub = QSlider(Qt.Horizontal); self.scrub.setRange(0, 0); self.scrub.setEnabled(False)
        self.scrub.sliderPressed.connect(lambda: setattr(self, '_scrub_grab', True))
        self.scrub.sliderReleased.connect(self._scrub_released)
        self.scrub.sliderMoved.connect(self._scrub_seek)
        v.addWidget(self.scrub)
        # transport
        row = QHBoxLayout()
        self.play_btn = QPushButton(' Build & Play preview')
        self.play_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        self.play_btn.clicked.connect(lambda: self.play_preview())
        self.pause_btn = QPushButton(); self.pause_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPause))
        self.pause_btn.clicked.connect(self.toggle_play)
        self.stop_btn = QPushButton(); self.stop_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaStop))
        self.stop_btn.clicked.connect(self.stop_preview)
        self.time_lbl = QLabel('0:00 / 0:00')
        row.addWidget(self.play_btn); row.addWidget(self.pause_btn); row.addWidget(self.stop_btn)
        row.addStretch(1); row.addWidget(self.time_lbl)
        v.addLayout(row)
        # Keep a reference; the central widget is a vertical splitter built in
        # _build_timeline so the preview ⟷ timeline divide is always drag-resizable.
        self.preview_pane = central
        self.player.positionChanged.connect(self._on_pos)
        self.player.durationChanged.connect(self._on_duration)
        QTimer.singleShot(50, self.refresh_still)

    def _build_media_dock(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(6, 6, 6, 6)
        if os.path.isfile(BANNER_IMG):
            b = QLabel(); pm = QPixmap(BANNER_IMG)
            if not pm.isNull():
                b.setPixmap(pm.scaledToWidth(236, Qt.SmoothTransformation))
            v.addWidget(b)
        imp = QPushButton('Import media…'); imp.clicked.connect(self.import_media)
        v.addWidget(imp)
        self.media = QListWidget()
        self.media.setViewMode(QListWidget.IconMode)
        self.media.setIconSize(QSize(120, 72)); self.media.setResizeMode(QListWidget.Adjust)
        self.media.setSpacing(6); self.media.setMovement(QListWidget.Static)
        self.media.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.media.itemDoubleClicked.connect(lambda it: self.add_to_timeline(it))
        v.addWidget(self.media, 1)
        hint = QLabel('Double-click an item to add it to the timeline.\nVideo/photos → Video track, sound → Audio track.')
        hint.setWordWrap(True); hint.setStyleSheet('color:palette(placeholder-text);'); v.addWidget(hint)
        addrow = QHBoxLayout()
        at = QPushButton('+ Add to timeline'); at.clicked.connect(lambda: self.add_to_timeline())
        tt = QPushButton('+ Title'); tt.clicked.connect(self.add_title)
        addrow.addWidget(at); addrow.addWidget(tt); v.addLayout(addrow)
        self.media_dock = self._dock('Media bin', w,
                                     Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.media_dock)
        self._media_items = {}  # row -> clip template dict
        # Pre-fill with a procedurally-rendered starter set the first time the bin is empty
        # (never clobbers a user's imported media — it's added only when the bin has 0 items).
        QTimer.singleShot(0, self._populate_sample_media)

    def _populate_sample_media(self):
        """Add themed sample title cards + colour backgrounds to the Media bin, but ONLY
        when the bin is otherwise empty, so a user's own imports are never disturbed."""
        if self.media.count() > 0:
            return
        try:
            samples = render_sample_media()
        except Exception:
            return
        # a non-selectable 'Sample media' header, then the clips
        hdr = QListWidgetItem('—  Sample media  —')
        hdr.setFlags(Qt.NoItemFlags)
        hdr.setForeground(QColor('#8fa0b8'))
        f = hdr.font(); f.setBold(True); hdr.setFont(f)
        hdr.setTextAlignment(Qt.AlignCenter)
        self.media.addItem(hdr)
        for s in samples:
            info = {'duration': DEFAULT_IMAGE_DUR}
            it = QListWidgetItem(s['label'])
            it.setToolTip(f"Sample media: {s['label']}\n(image, {DEFAULT_IMAGE_DUR:.0f}s) — double-click to add")
            pm = QPixmap(s['path'])
            if not pm.isNull():
                it.setIcon(QIcon(pm))
            else:
                it.setIcon(self._icon(QStyle.SP_FileIcon))
            # same media-item model as imported clips, so add_to_timeline() just works
            it.setData(Qt.UserRole, {'src': s['path'], 'kind': 'image', 'info': info,
                                     'sample': True})
            self.media.addItem(it)
        self.statusBar().showMessage('Loaded sample media — double-click a card to add it to the timeline.', 4000)

    def _build_timeline(self):
        wrap = QWidget(); v = QVBoxLayout(wrap); v.setContentsMargins(4, 2, 4, 4); v.setSpacing(3)
        wrap.setMinimumHeight(170)   # a floor, but NO maximum — the splitter stays draggable
        bar = QHBoxLayout()
        zin = QToolButton(); zin.setText('🔍+'); zin.clicked.connect(lambda: self.zoom(1.3))
        zout = QToolButton(); zout.setText('🔍−'); zout.clicked.connect(lambda: self.zoom(1/1.3))
        split = QPushButton('Split at playhead'); split.clicked.connect(self.split_at_playhead)
        dele = QPushButton('Delete clip'); dele.clicked.connect(self.delete_selected)
        props = QPushButton('Properties…'); props.clicked.connect(self.edit_selected)
        self.sb_btn = QToolButton(); self.sb_btn.setText('Storyboard'); self.sb_btn.setCheckable(True)
        self.sb_btn.setToolTip('Toggle Storyboard view of the base video track')
        self.sb_btn.toggled.connect(self.set_storyboard)
        bar.addWidget(zin); bar.addWidget(zout); bar.addSpacing(10)
        bar.addWidget(split); bar.addWidget(dele); bar.addWidget(props); bar.addSpacing(10)
        bar.addWidget(self.sb_btn); bar.addStretch(1)
        self.dur_lbl = QLabel('Movie length 0:00'); bar.addWidget(self.dur_lbl)
        v.addLayout(bar)
        self.timeline = Timeline(self)
        self.scroll = QScrollArea(); self.scroll.setWidget(self.timeline); self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        # swap the Timeline <-> StoryboardView in the same spot (Timeline is default)
        self.storyboard = StoryboardView(self)
        self.view_stack = QStackedWidget()
        self.view_stack.addWidget(self.scroll)      # index 0 = timeline
        self.view_stack.addWidget(self.storyboard)  # index 1 = storyboard
        v.addWidget(self.view_stack, 1)
        # The preview (top) and the timeline (bottom) live in a vertical splitter that
        # IS the central widget, so the divide between them is always draggable with an
        # obvious, grabbable handle — the MoviePlus "sizeable top/bottom" behaviour.
        self.split = QSplitter(Qt.Vertical)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(7)
        self.split.setStyleSheet(
            'QSplitter::handle{background:palette(window);border-top:1px solid palette(mid);'
            'border-bottom:1px solid palette(mid);}'
            'QSplitter::handle:hover{background:palette(highlight);}')
        self.split.addWidget(self.preview_pane)
        self.split.addWidget(wrap)
        self.split.setStretchFactor(0, 3)
        self.split.setStretchFactor(1, 2)
        self.setCentralWidget(self.split)
        self.timeline.playheadMoved.connect(self._playhead_moved)
        self.timeline.clipsChanged.connect(self._clips_changed)
        self.timeline.selectionChanged.connect(self._selection_changed)

    # -- right-side panel (Properties / Effects) — the MoviePlus top-right studio --------
    def _build_right_panel(self):
        """Two tabified docks on the RIGHT of the top (preview) area, matching MoviePlus:
        a Properties panel editing the selected clip inline, and an Effects panel that
        applies the EFFECTS / PARAM_EFFECTS / TRANSITIONS tables to it. Both reflect the
        timeline selection and write straight back to the clip dict (same model the modal
        ClipDialog edits), so edits are live."""
        self.prop_dock = self._dock('Properties', self._properties_panel(),
                                    Qt.RightDockWidgetArea | Qt.LeftDockWidgetArea)
        self.fx_dock = self._dock('Effects', self._effects_panel(),
                                  Qt.RightDockWidgetArea | Qt.LeftDockWidgetArea)
        self.addDockWidget(Qt.RightDockWidgetArea, self.prop_dock)
        self.addDockWidget(Qt.RightDockWidgetArea, self.fx_dock)
        self.tabifyDockWidget(self.prop_dock, self.fx_dock)
        self.prop_dock.raise_()
        self._prop_building = False
        self._refresh_properties()
        # suite-wide adaptive tab labels: representative icon per dock, then shrink
        # the tab text to icon-only when the full labels won't fit (see _install_adaptive_tabs).
        self.prop_dock.setWindowIcon(self._glyph_icon('sliders'))   # Properties
        self.fx_dock.setWindowIcon(self._glyph_icon('sparkle'))     # Effects
        QTimer.singleShot(0, self._install_adaptive_tabs)

    # Adaptive right-panel tab bar: full text when it fits, icon-only when it doesn't,
    # native scroll triangles only when even the icons overflow (suite-wide behaviour).
    _RIGHT_TAB_NAMES = ('Properties', 'Effects')

    def _install_adaptive_tabs(self):
        for tb in self.findChildren(QTabBar):
            if getattr(tb, '_adaptive_wired', False):
                continue
            # only wire the tab bar that hosts OUR two docks
            names = {tb.tabText(i) for i in range(tb.count())}
            if not ({'Properties', 'Effects'} & names):
                continue
            tb._adaptive_wired = True
            tb.setUsesScrollButtons(True)   # triangles appear only when even icons overflow
            # remember each tab's real name keyed by position-independent id
            tb._full_names = {}
            for i in range(tb.count()):
                tb._full_names[id(tb.tabData(i))] = tb.tabText(i)
            tb.installEventFilter(self)
            self._apply_adaptive_tabs(tb)

    def _full_tab_name(self, tb, i):
        """The permanent display name for tab i, tracked across text clearing."""
        store = getattr(tb, '_name_by_index', None)
        if store is None:
            store = tb._name_by_index = {}
        txt = tb.tabText(i)
        if txt:
            store[i] = txt
        return store.get(i, tb.tabToolTip(i) or '')

    def _apply_adaptive_tabs(self, tb):
        n = tb.count()
        if n == 0 or tb.width() <= 0:
            return
        fm = tb.fontMetrics()
        names = [self._full_tab_name(tb, i) for i in range(n)]
        # width needed to show every tab with its FULL text (icon + text + padding)
        need = sum(fm.horizontalAdvance(nm) + 46 for nm in names)
        icon_only = need > tb.width()
        for i, nm in enumerate(names):
            tb.setTabToolTip(i, nm)                 # tooltip always = full name
            tb.setTabText(i, '' if icon_only else nm)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Resize and isinstance(obj, QTabBar) and getattr(obj, '_adaptive_wired', False):
            self._apply_adaptive_tabs(obj)
        return False

    def _properties_panel(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(8, 8, 8, 8); v.setSpacing(6)
        self.prop_title = QLabel('No clip selected'); self.prop_title.setWordWrap(True)
        self.prop_title.setStyleSheet('font-weight:bold;')
        v.addWidget(self.prop_title)
        form = QFormLayout(); form.setContentsMargins(0, 0, 0, 0); v.addLayout(form)
        self.prop_name = QLineEdit(); self.prop_name.editingFinished.connect(self._prop_commit)
        form.addRow('Name', self.prop_name)
        self.prop_start = QDoubleSpinBox(); self.prop_start.setRange(0, 36000); self.prop_start.setDecimals(2)
        self.prop_start.setSuffix(' s'); self.prop_start.valueChanged.connect(self._prop_commit)
        form.addRow('Start', self.prop_start)
        self.prop_dur = QDoubleSpinBox(); self.prop_dur.setRange(0.1, 3600); self.prop_dur.setDecimals(2)
        self.prop_dur.setSuffix(' s'); self.prop_dur.valueChanged.connect(self._prop_commit)
        form.addRow('Duration', self.prop_dur)
        self.prop_op = QDoubleSpinBox(); self.prop_op.setRange(0, 1); self.prop_op.setSingleStep(0.05)
        self.prop_op.setDecimals(2); self.prop_op.valueChanged.connect(self._prop_commit)
        form.addRow('Opacity', self.prop_op)
        self.prop_vol = QDoubleSpinBox(); self.prop_vol.setRange(0, 4); self.prop_vol.setSingleStep(0.1)
        self.prop_vol.valueChanged.connect(self._prop_commit)
        form.addRow('Volume ×', self.prop_vol)
        self.prop_speed = QDoubleSpinBox(); self.prop_speed.setRange(0.1, 10.0); self.prop_speed.setSingleStep(0.25)
        self.prop_speed.setSuffix(' ×'); self.prop_speed.valueChanged.connect(self._prop_commit)
        form.addRow('Speed', self.prop_speed)
        self.prop_trans = QComboBox()
        for k, lbl in TRANSITIONS:
            self.prop_trans.addItem(lbl, k)
        self.prop_trans.currentIndexChanged.connect(self._prop_commit)
        form.addRow('Transition', self.prop_trans)
        self._prop_form = form
        # labels we grey out / hide for clip kinds that don't use volume (image/text/colour)
        self._prop_vol_label = form.labelForField(self.prop_vol)
        self._prop_widgets = [self.prop_name, self.prop_start, self.prop_dur, self.prop_op,
                              self.prop_vol, self.prop_speed, self.prop_trans]
        v.addSpacing(4)
        edit = QPushButton('Edit all properties…')
        edit.setToolTip('Open the full clip dialog (crop, transform, keyframes, masks, audio FX, …)')
        edit.clicked.connect(self.edit_selected)
        v.addWidget(edit)
        v.addStretch(1)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.NoFrame); sa.setWidget(w)
        return sa

    def _effects_panel(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(8, 8, 8, 8); v.setSpacing(6)
        v.addWidget(QLabel('Video effects'))
        self.fx_effect = QComboBox()
        for k, lbl in EFFECT_LABELS:
            self.fx_effect.addItem(lbl, k)
        apply_fx = QPushButton('Apply filter effect')
        apply_fx.setToolTip('Set the selected clip\'s preset filter effect (black & white, sepia, blur, …)')
        apply_fx.clicked.connect(self._fx_apply_preset)
        v.addWidget(self.fx_effect); v.addWidget(apply_fx)
        v.addSpacing(6)
        v.addWidget(QLabel('Colour-correction (stackable)'))
        self.fx_param = QComboBox()
        for k, lbl in PARAM_EFFECTS:
            self.fx_param.addItem(lbl, k)
        add_param = QPushButton('Add correction to stack')
        add_param.setToolTip('Append a stackable correction (Levels / Curves / Channel mixer / White balance)')
        add_param.clicked.connect(self._fx_add_param)
        v.addWidget(self.fx_param); v.addWidget(add_param)
        v.addSpacing(6)
        v.addWidget(QLabel('Transition into this clip'))
        self.fx_trans = QComboBox()
        for k, lbl in TRANSITIONS:
            self.fx_trans.addItem(lbl, k)
        apply_t = QPushButton('Apply transition')
        apply_t.clicked.connect(self._fx_apply_trans)
        v.addWidget(self.fx_trans); v.addWidget(apply_t)
        v.addSpacing(6)
        edit = QPushButton('Edit full effect stack…')
        edit.setToolTip('Open the clip dialog for per-effect parameters, adjustments and keyframes')
        edit.clicked.connect(self.edit_selected)
        v.addWidget(edit)
        self.fx_hint = QLabel('Select a clip on the timeline to apply effects.')
        self.fx_hint.setWordWrap(True); self.fx_hint.setStyleSheet('color:palette(placeholder-text);')
        v.addWidget(self.fx_hint)
        v.addStretch(1)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.NoFrame); sa.setWidget(w)
        return sa

    def _selected_clip(self):
        """The (track_index, clip_dict) the timeline currently has selected, or (None, None)."""
        if not getattr(self, 'timeline', None) or not self.timeline.sel:
            return None, None
        ti, cid = self.timeline.sel
        return ti, self.find_clip(ti, cid)

    def _refresh_properties(self):
        """Pull the selected clip into the Properties panel (and enable/disable the Effects
        panel). Called on every selection change; guards against feedback via _prop_building."""
        ti, c = self._selected_clip()
        self._prop_building = True
        try:
            enabled = c is not None
            for wdg in getattr(self, '_prop_widgets', []):
                wdg.setEnabled(enabled)
            fx_enabled = enabled
            for btn in (getattr(self, 'fx_effect', None), getattr(self, 'fx_param', None),
                        getattr(self, 'fx_trans', None)):
                if btn is not None:
                    btn.setEnabled(fx_enabled)
            if not enabled:
                self.prop_title.setText('No clip selected')
                if hasattr(self, 'fx_hint'):
                    self.fx_hint.setText('Select a clip on the timeline to apply effects.')
                return
            self.prop_title.setText(f"{c.get('name', '?')}  ·  {c['kind']}")
            self.prop_name.setText(c.get('name', ''))
            self.prop_start.setValue(float(c.get('start', 0.0)))
            self.prop_dur.setValue(max(0.1, float(c.get('dur', 0.1))))
            self.prop_op.setValue(float(c.get('opacity', 1.0) or 1.0))
            has_audio = c['kind'] in ('video', 'audio')
            self.prop_vol.setValue(float(c.get('volume', 1.0) or 1.0))
            self.prop_vol.setVisible(has_audio); self.prop_speed.setVisible(has_audio)
            if self._prop_vol_label is not None:
                self._prop_vol_label.setVisible(has_audio)
            sp_label = self._prop_form.labelForField(self.prop_speed)
            if sp_label is not None:
                sp_label.setVisible(has_audio)
            if has_audio:
                self.prop_speed.setValue(float(c.get('speed', 1.0) or 1.0))
            ttype = (c.get('transition') or {}).get('type', 'none')
            keys = [k for k, _ in TRANSITIONS]
            self.prop_trans.setCurrentIndex(keys.index(ttype) if ttype in keys else 0)
            if hasattr(self, 'fx_hint'):
                self.fx_hint.setText(f"Applying to: {c.get('name', '?')}")
        finally:
            self._prop_building = False

    def _prop_commit(self, *_):
        """Write the Properties panel back onto the selected clip dict (same keys the
        ClipDialog writes), then refresh the timeline/preview. No render logic changes."""
        if getattr(self, '_prop_building', False):
            return
        ti, c = self._selected_clip()
        if c is None:
            return
        name = self.prop_name.text().strip()
        if name:
            c['name'] = name
        c['start'] = float(self.prop_start.value())
        c['dur'] = max(0.1, float(self.prop_dur.value()))
        c['opacity'] = float(self.prop_op.value())
        if c['kind'] in ('video', 'audio'):
            c['volume'] = float(self.prop_vol.value())
            c['speed'] = float(self.prop_speed.value())
        c.setdefault('transition', {'dur': 1.0})['type'] = self.prop_trans.currentData()
        self._clips_changed(); self.push_undo()

    def _fx_apply_preset(self):
        ti, c = self._selected_clip()
        if c is None:
            return
        if c['kind'] not in ('video', 'image', 'color'):
            self.statusBar().showMessage('Filter effects apply to video / image / colour clips only.', 3000)
            return
        c['effect'] = self.fx_effect.currentData()   # legacy scalar preset (back-compat path)
        self._clips_changed(); self.push_undo()
        self.statusBar().showMessage(f"Applied effect: {self.fx_effect.currentText()}", 3000)

    def _fx_add_param(self):
        ti, c = self._selected_clip()
        if c is None:
            return
        if c['kind'] not in ('video', 'image', 'color'):
            self.statusBar().showMessage('Corrections apply to video / image / colour clips only.', 3000)
            return
        stack = clip_effects(c)[:]           # existing entries (list of dicts)
        stack.append({'type': self.fx_param.currentData()})
        c['effects'] = stack
        self._clips_changed(); self.push_undo()
        self.statusBar().showMessage(f"Added correction: {self.fx_param.currentText()} "
                                     f"(edit its parameters via the clip dialog)", 4000)

    def _fx_apply_trans(self):
        ti, c = self._selected_clip()
        if c is None:
            return
        self.set_transition(ti, c['id'], self.fx_trans.currentData())
        self.statusBar().showMessage(f"Transition: {self.fx_trans.currentText()}", 3000)

    # -- dock layout + auto-hide wiring ------------------------------------------------
    def _layout_docks(self):
        """Give the preview ⟷ timeline split a ~55/45 default and the side panels a
        comfortable width. All regions stay user-draggable (no fixed/max sizes)."""
        try:
            self.resizeDocks([self.media_dock], [230], Qt.Horizontal)
            self.resizeDocks([self.prop_dock], [270], Qt.Horizontal)
            # preview ⟷ timeline ~55/45 via the central splitter (user-draggable)
            self.split.setSizes([430, 330])
        except Exception:
            pass

    def build_autohide(self):
        """Pinnable auto-hide for the left Media bin and the right Properties/Effects group.
        DEFAULT PINNED — nothing collapses until a 📌 toggle (toolbar + View menu) is unpinned.
        Ported from GRAPHICartist so dock behaviour matches across the suite."""
        self.ah_left = AutoHidePanels(self, [self.media_dock], Qt.LeftDockWidgetArea,
                                      'Media', self._autohide_changed)
        self.ah_right = AutoHidePanels(self, [self.prop_dock, self.fx_dock], Qt.RightDockWidgetArea,
                                       'Panels', self._autohide_changed)
        self.act_pin_left = QAction('Pin &Media bin open', self); self.act_pin_left.setCheckable(True)
        self.act_pin_left.setToolTip('Uncheck to auto-hide the Media bin to a thin edge strip (small screens)')
        self.act_pin_left.triggered.connect(lambda: self.ah_left.toggle_pinned())
        self.act_pin_right = QAction('Pin &right panels open', self); self.act_pin_right.setCheckable(True)
        self.act_pin_right.setToolTip('Uncheck to auto-hide the Properties / Effects panels to a thin strip')
        self.act_pin_right.triggered.connect(lambda: self.ah_right.toggle_pinned())
        self.act_pin_left.setChecked(True); self.act_pin_right.setChecked(True)
        vm = getattr(self, 'view_menu', None)
        if vm is not None:
            vm.addSeparator(); vm.addAction(self.act_pin_left); vm.addAction(self.act_pin_right)
        tb = getattr(self, 'main_toolbar', None)
        if tb is not None:
            tb.addSeparator()
            tb.addAction(self.act_pin_left); tb.addAction(self.act_pin_right)
            for a in (self.act_pin_left, self.act_pin_right):
                wdg = tb.widgetForAction(a)
                if wdg:
                    a.setText('📌'); wdg.setToolButtonStyle(Qt.ToolButtonTextOnly)
        QTimer.singleShot(0, self._apply_autohide_settings)

    def _apply_autohide_settings(self):
        for side, ah, act in (('pin_left', self.ah_left, self.act_pin_left),
                              ('pin_right', self.ah_right, self.act_pin_right)):
            pinned = self.settings.value(side, True, type=bool)
            act.setChecked(pinned)
            ah.set_pinned(pinned)

    def _autohide_changed(self, ah):
        act = self.act_pin_left if ah is getattr(self, 'ah_left', None) else self.act_pin_right
        key = 'pin_left' if ah is getattr(self, 'ah_left', None) else 'pin_right'
        if act.isChecked() != ah.is_pinned():
            act.setChecked(ah.is_pinned())
        self.settings.setValue(key, ah.is_pinned())

    def _build_actions(self):
        mb = self.menuBar()
        fm = mb.addMenu('&File')
        self._act(fm, 'New', self.new_project, QKeySequence.New)
        self._act(fm, 'Open…', self.open_project, QKeySequence.Open)
        self._act(fm, 'Open MoviePlus project…', self.open_movieplus)
        self._act(fm, 'Relink missing media…', self.relink_missing)
        self._act(fm, 'Save', self.save_project, QKeySequence.Save)
        self._act(fm, 'Save As…', self.save_project_as, QKeySequence('Ctrl+Shift+S'))
        fm.addSeparator()
        self._act(fm, 'QuickMovie Studio…', self.quickmovie_wizard)
        self._act(fm, 'Convert video files…', self.convert_videos_dialog)
        fm.addSeparator()
        self._act(fm, 'Import media…', self.import_media, QKeySequence('Ctrl+I'))
        self._act(fm, 'Export movie…', self.export_movie, QKeySequence('Ctrl+E'))
        self._act(fm, 'Author disc (DVD folder / ISO)…', self.author_disc)
        self._act(fm, 'Save frame as image…', self.save_frame, QKeySequence('Ctrl+Shift+F'))
        fm.addSeparator()
        self._act(fm, 'Quit', self.close, QKeySequence.Quit)

        em = mb.addMenu('&Edit')
        self._act(em, 'Undo', self.undo, QKeySequence.Undo)
        self._act(em, 'Redo', self.redo, QKeySequence.Redo)
        em.addSeparator()
        self._act(em, 'Split at playhead', self.split_at_playhead, QKeySequence('Ctrl+K'))
        self._act(em, 'Trim clip (In / Duration)…', self.trim_selected, QKeySequence('Ctrl+T'))
        self._act(em, 'Delete clip (leave gap)', self.delete_selected, QKeySequence('Del'))
        self._act(em, 'Ripple delete (close gap)', self.ripple_delete_selected, QKeySequence('Shift+Del'))
        self.ripple_insert_act = self._act(em, 'Ripple insert (push later clips)', None)
        self.ripple_insert_act.setCheckable(True)
        self._act(em, 'Clip properties…', self.edit_selected)

        vm = mb.addMenu('&View')
        self.view_menu = vm          # kept so build_autohide can add the pin toggles
        self.storyboard_act = self._act(vm, 'Storyboard', self.set_storyboard, QKeySequence('Ctrl+B'))
        self.storyboard_act.setCheckable(True)
        self.levels_act = self._act(vm, 'Show Levels Meter', self._toggle_levels_meter)
        self.levels_act.setCheckable(True); self.levels_act.setChecked(True)
        self.fullscreen_act = self._act(vm, 'Full-screen preview', self.fullscreen_preview,
                                        QKeySequence('F11'))

        tm = mb.addMenu('&Timeline')
        self._act(tm, 'Add title…', self.add_title)
        self._act(tm, 'Add colour clip…', self.add_color_clip)
        self._act(tm, 'Add shape / gradient…', self.add_cg_clip)
        self._act(tm, 'Record narration…', self.record_narration)
        self._act(tm, 'Add video track', self.add_video_track)
        self._act(tm, 'Add video/audio track', self.add_track)
        self._act(tm, 'Audio buses / mixer…', self.audio_buses_dialog)
        self._act(tm, 'Video groups…', self.video_groups_dialog)
        tm.addSeparator()
        self._act(tm, 'Add marker at playhead', self.add_marker, QKeySequence('M'))
        self._act(tm, 'Markers && chapters…', self.edit_markers)
        self._act(tm, 'Clear markers', self.clear_markers)
        tm.addSeparator()
        self._act(tm, 'Build && play preview', lambda: self.play_preview(), QKeySequence('F5'))
        self._act(tm, 'Refresh preview (force re-render)', lambda: self.refresh_preview(), QKeySequence('Shift+F5'))
        tm.addSeparator()
        self._act(tm, 'Project settings…', self.project_settings)

        hm = mb.addMenu('&Help')
        self._act(hm, 'Welcome Screen…', self.startup)
        hm.addSeparator()
        self._act(hm, 'Quick Start', lambda: self._open_doc(QUICKSTART))
        self._act(hm, 'User Guide', lambda: self._open_doc(MANUAL))
        self._act(hm, f'About {APP}', self.about)
        hm.addSeparator()
        self._act(hm, 'Buy Me a Coffee  ☕', self.buy_coffee)

        tb = QToolBar('Main'); tb.setMovable(False); self.addToolBar(tb)
        self.main_toolbar = tb       # kept so build_autohide can add the 📌 pin buttons
        tb.addAction(self._icon(QStyle.SP_FileIcon), 'New', self.new_project)
        tb.addAction(self._icon(QStyle.SP_DirOpenIcon), 'Open', self.open_project)
        tb.addAction(self._icon(QStyle.SP_DialogSaveButton), 'Save', self.save_project)
        tb.addSeparator()
        tb.addAction(self._icon(QStyle.SP_ArrowDown), 'Import media', self.import_media)
        tb.addAction(self._icon(QStyle.SP_DialogYesButton), 'Export MP4', self.export_movie)

    def _act(self, menu, text, slot, shortcut=None):
        a = QAction(text, self)
        if slot is not None:
            a.triggered.connect(slot)
        if shortcut:
            a.setShortcut(shortcut)
        menu.addAction(a); return a

    def buy_coffee(self):
        url = 'https://buymeacoffee.com/IryQXWM5Id'
        if not open_external(url):
            QMessageBox.warning(self, APP,
                                "Couldn't open a web browser for the Buy Me a Coffee page.\n\n"
                                f"The address is:\n{url}")
            return
        self.statusBar().showMessage('Buy Me a Coffee opened in your web browser.', 4000)

    def _icon(self, sp):
        return self.style().standardIcon(sp)

    def _glyph_icon(self, kind, size=18):
        """A small crisp line-glyph for a dock/tab icon ('sliders' = Properties,
        'sparkle' = Effects). Drawn in code so it needs no theme icons."""
        img = QImage(size, size, QImage.Format_ARGB32); img.fill(Qt.transparent)
        p = QPainter(img); p.setRenderHint(QPainter.Antialiasing)
        col = QColor('#cdd6e3')
        pen = QPen(col); pen.setWidthF(1.6); p.setPen(pen)
        if kind == 'sliders':
            # three horizontal sliders with a knob on each (mixer look)
            p.setBrush(col)
            for n, y in enumerate((4, 9, 14)):
                p.drawLine(2, y, size - 2, y)
                kx = (5, 11, 8)[n]
                p.drawEllipse(QPointF(kx, y), 2.1, 2.1)
        else:  # 'sparkle' — a four-point star + two small sparks
            c = size / 2.0
            star = QPolygonF([QPointF(c, 2), QPointF(c + 1.8, c - 1.8),
                              QPointF(size - 2, c), QPointF(c + 1.8, c + 1.8),
                              QPointF(c, size - 2), QPointF(c - 1.8, c + 1.8),
                              QPointF(2, c), QPointF(c - 1.8, c - 1.8)])
            p.setBrush(col); p.setPen(Qt.NoPen); p.drawPolygon(star)
            p.setBrush(QColor('#cdd6e3'))
            p.drawEllipse(QPointF(size - 3.5, 3.5), 1.1, 1.1)
            p.drawEllipse(QPointF(3.5, size - 3.5), 0.9, 0.9)
        p.end()
        return QIcon(QPixmap.fromImage(img))

    def _check_ffmpeg(self):
        if not FFMPEG or not FFPROBE:
            QMessageBox.warning(self, 'ffmpeg needed',
                                'just a... MOVIEeditor renders video with <b>ffmpeg</b>, which was not '
                                'found on your system.<br><br>Install it and reopen the app:<br>'
                                '• Arch/CachyOS: <code>sudo pacman -S ffmpeg</code><br>'
                                '• Debian/Mint/Ubuntu: <code>sudo apt install ffmpeg</code><br>'
                                '• Fedora: <code>sudo dnf install ffmpeg</code>')

    # -- media bin -------------------------------------------------------------
    def import_media(self):
        pats = ('Media (*.mp4 *.mov *.avi *.mkv *.webm *.wmv *.m4v *.mpg *.mpeg *.png *.jpg *.jpeg '
                '*.bmp *.gif *.webp *.mp3 *.wav *.aac *.m4a *.ogg *.flac);;All files (*)')
        start = self.settings.value('last_import', os.path.expanduser('~'))
        paths, _ = QFileDialog.getOpenFileNames(self, 'Import media', start, pats)
        if not paths:
            return
        self.settings.setValue('last_import', os.path.dirname(paths[0]))
        self._add_media_paths(paths)

    def _add_media_paths(self, paths):
        self.statusBar().showMessage('Reading media…'); QApplication.processEvents()
        thumbdir = os.path.join(tempfile.gettempdir(), 'justmovie_thumbs')
        os.makedirs(thumbdir, exist_ok=True)
        for p in paths:
            kind = kind_for_path(p)
            if not kind:
                continue
            info = ffprobe_info(p)
            it = QListWidgetItem(os.path.basename(p))
            dur = info['duration']
            it.setToolTip(f"{p}\n{kind}, {dur:.1f}s")
            th = os.path.join(thumbdir, uuid.uuid4().hex[:10] + '.png')
            if kind == 'audio' or not make_thumbnail(p, kind, th):
                icons = {'audio': QStyle.SP_MediaVolume, 'video': QStyle.SP_MediaPlay, 'image': QStyle.SP_FileIcon}
                it.setIcon(self._icon(icons.get(kind, QStyle.SP_FileIcon)))
            else:
                it.setIcon(QIcon(th))
            it.setData(Qt.UserRole, {'src': p, 'kind': kind, 'info': info})
            self.media.addItem(it)
        self.statusBar().showMessage('Media imported.', 3000)

    def quickmovie_wizard(self):
        """QuickMovie Studio: a themed gallery wizard. Page 1 picks media + a theme from a
        thumbnail gallery (with a live preview); page 2 edits the intro title + outro credit
        per theme. build_quickmovie() stays the engine. Replaces the project on confirm."""
        dlg = QDialog(self); dlg.setWindowTitle('QuickMovie Studio'); dlg.setMinimumSize(620, 480)
        outer = QVBoxLayout(dlg)
        stack = QStackedWidget(); outer.addWidget(stack, 1)
        picked = []   # list of {'path','kind','dur'}
        state = {'title': 'My Movie', 'outro': ''}

        # ---------- page 1: media + theme gallery ----------
        p1 = QWidget(); v1 = QVBoxLayout(p1)
        files_lbl = QLabel('No media chosen yet.'); files_lbl.setWordWrap(True)
        pick_btn = QPushButton('Choose media files…')
        v1.addWidget(pick_btn); v1.addWidget(files_lbl)
        v1.addWidget(QLabel('<b>Choose a theme</b>'))
        gal = QListWidget(); gal.setViewMode(QListWidget.IconMode)
        gal.setIconSize(QSize(150, 84)); gal.setResizeMode(QListWidget.Adjust)
        gal.setSpacing(8); gal.setMovement(QListWidget.Static)
        for k, label, desc, spec in QUICKMOVIE_THEMES:
            # preview card: a themed title still rendered to a pixmap
            tc = _qm_title_clip(label, spec['title_style'])
            pm = self.storyboard_thumb(tc, 150, 84) or QPixmap(150, 84)
            it = QListWidgetItem(QIcon(pm), f'{label}\n{desc}')
            it.setData(Qt.UserRole, k); it.setSizeHint(QSize(166, 128))
            gal.addItem(it)
        gal.setCurrentRow(0)
        v1.addWidget(gal, 1)
        stack.addWidget(p1)

        def choose():
            pats = ('Media (*.mp4 *.mov *.avi *.mkv *.webm *.wmv *.m4v *.mpg *.mpeg *.png *.jpg '
                    '*.jpeg *.bmp *.gif *.webp *.mp3 *.wav *.aac *.m4a *.ogg *.flac);;All files (*)')
            start = self.settings.value('last_import', os.path.expanduser('~'))
            paths, _ = QFileDialog.getOpenFileNames(dlg, 'Choose media for QuickMovie', start, pats)
            if not paths:
                return
            self.settings.setValue('last_import', os.path.dirname(paths[0]))
            picked.clear()
            for p in paths:
                k = kind_for_path(p)
                if not k:
                    continue
                picked.append({'path': p, 'kind': k, 'dur': ffprobe_info(p)['duration']})
            n_img = sum(1 for m in picked if m['kind'] == 'image')
            n_vid = sum(1 for m in picked if m['kind'] == 'video')
            n_aud = sum(1 for m in picked if m['kind'] == 'audio')
            files_lbl.setText(f'{n_img} image(s), {n_vid} video(s), {n_aud} audio — '
                              + ', '.join(os.path.basename(m['path']) for m in picked[:6])
                              + ('…' if len(picked) > 6 else ''))
        pick_btn.clicked.connect(choose)

        # ---------- page 2: edit details (title / credit) ----------
        p2 = QWidget(); v2 = QVBoxLayout(p2)
        v2.addWidget(QLabel('<b>Edit details</b> — the intro title and the closing credit.'))
        form2 = QFormLayout(); v2.addLayout(form2)
        title_ed = QLineEdit('My Movie'); form2.addRow('Title', title_ed)
        outro_ed = QLineEdit(''); outro_ed.setPlaceholderText('(theme default)')
        form2.addRow('Closing credit', outro_ed)
        prev2 = QLabel(); prev2.setAlignment(Qt.AlignCenter); prev2.setMinimumHeight(140)
        prev2.setStyleSheet('background:black;')
        form2.addRow('Preview', prev2)
        v2.addStretch(1)
        stack.addWidget(p2)

        def update_prev2():
            k = (gal.currentItem().data(Qt.UserRole) if gal.currentItem() else 'simple')
            spec = QUICKMOVIE_SPEC.get(k, QUICKMOVIE_SPEC['simple'])
            tc = _qm_title_clip(title_ed.text() or 'My Movie', spec['title_style'])
            pm = self.storyboard_thumb(tc, 248, 140)
            if pm:
                prev2.setPixmap(pm)
        title_ed.textChanged.connect(lambda _: update_prev2())

        # ---------- nav ----------
        nav = QHBoxLayout(); outer.addLayout(nav)
        cancel = QPushButton('Cancel'); cancel.clicked.connect(dlg.reject)
        back = QPushButton('‹ Back'); back.setEnabled(False)
        nxt = QPushButton('Next ›'); build = QPushButton('Build'); build.setDefault(True)
        build.setVisible(False)
        nav.addWidget(cancel); nav.addStretch(1); nav.addWidget(back); nav.addWidget(nxt); nav.addWidget(build)

        def go(pg):
            stack.setCurrentIndex(pg)
            back.setEnabled(pg > 0); nxt.setVisible(pg == 0); build.setVisible(pg == 1)
            if pg == 1:
                update_prev2()
        nxt.clicked.connect(lambda: go(1))
        back.clicked.connect(lambda: go(0))
        build.clicked.connect(dlg.accept)

        if dlg.exec() != QDialog.Accepted:
            return
        media = [m for m in picked if m['kind'] in ('image', 'video')]
        if not media:
            QMessageBox.information(self, 'QuickMovie', 'Choose at least one image or video first.')
            return
        theme_key = gal.currentItem().data(Qt.UserRole) if gal.currentItem() else 'simple'
        if any(t['clips'] for t in self.proj['tracks']):
            if QMessageBox.question(self, 'QuickMovie',
                                    'This replaces the current project with the generated movie.\n'
                                    'Continue? (Undo will restore it.)') != QMessageBox.Yes:
                return
        self.push_undo()
        self.proj = build_quickmovie(picked, title_ed.text().strip(), theme_key)
        # honour a custom closing credit (overrides the theme's outro on the last title)
        custom_outro = outro_ed.text().strip()
        if custom_outro:
            base = next((t for t in self.proj['tracks'] if t['kind'] == 'video' and t['id'] == 'V1'),
                        next((t for t in self.proj['tracks'] if t['kind'] == 'video'), None))
            if base and base['clips']:
                last = max(base['clips'], key=lambda c: c['start'])
                if last.get('kind') == 'text' and last.get('text'):
                    last['text']['content'] = custom_outro
        self.proj['version'] = VERSION
        self.timeline.sel = None
        self._clips_changed(); self._refresh_title()
        self.statusBar().showMessage('QuickMovie built.', 4000)

    def add_title(self):
        c = new_clip(None, 'text')
        c['start'] = round(self.timeline.playhead, 2)
        # titles go on the overlay track if present, else the video track
        ti = self._track_index('V2')
        if ti is None:
            ti = self._first_video_track()
        self.proj['tracks'][ti]['clips'].append(c)
        self.timeline.sel = (ti, c['id'])
        self._clips_changed(); self.push_undo()
        self.edit_clip(ti, c['id'])

    def add_color_clip(self):
        col = QColorDialog.getColor(QColor('#3366cc'), self, 'Colour clip')
        if not col.isValid():
            return
        c = new_clip(None, 'color'); c['color'] = col.name(); c['name'] = 'Colour'
        c['dur'] = DEFAULT_TITLE_DUR; c['src_dur'] = DEFAULT_TITLE_DUR
        ti = self._track_index('V1')
        if ti is None:
            ti = self._first_video_track()
        track = self.proj['tracks'][ti]
        c['start'] = round(max([cc['start'] + cc['dur'] for cc in track['clips']], default=0.0), 2)
        track['clips'].append(c)
        self.timeline.sel = (ti, c['id'])
        self._clips_changed(); self.push_undo()

    def add_cg_clip(self):
        dlg = CgDialog({'type': 'gradient', 'color': '#3366cc', 'color2': '#101830'}, self, self)
        if dlg.exec() != QDialog.Accepted:
            return
        cg = dlg.result()
        c = new_clip(None, 'color'); c['cg'] = cg
        c['color'] = cg.get('color', c['color'])   # keep a sensible legacy fallback
        c['name'] = dict(CG_TYPES).get(cg.get('type'), 'Shape')
        c['dur'] = DEFAULT_TITLE_DUR; c['src_dur'] = DEFAULT_TITLE_DUR
        # a transparent shape is an overlay; a solid/gradient/opaque shape is a base clip
        if cg_needs_alpha(c):
            ti = self._track_index('V2')
            if ti is None:
                ti = self._first_video_track()
            c['start'] = round(self.timeline.playhead, 2)
        else:
            ti = self._track_index('V1')
            if ti is None:
                ti = self._first_video_track()
            track = self.proj['tracks'][ti]
            c['start'] = round(max([cc['start'] + cc['dur'] for cc in track['clips']], default=0.0), 2)
        self.proj['tracks'][ti]['clips'].append(c)
        self.timeline.sel = (ti, c['id'])
        self._clips_changed(); self.push_undo()

    def record_narration(self):
        """Record a voice-over from the microphone (ffmpeg → PulseAudio/PipeWire) and
        drop it on the audio track at the playhead."""
        if not FFMPEG:
            QMessageBox.warning(self, 'Narration', 'Recording needs ffmpeg, which was not found.')
            return
        import time as _t
        outdir = os.path.join(_just_dir('pics'), 'narration'); os.makedirs(outdir, exist_ok=True)
        out = os.path.join(outdir, 'narration-' + _t.strftime('%Y%m%d-%H%M%S') + '.wav')
        try:
            proc = subprocess.Popen([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error',
                                     '-f', 'pulse', '-i', 'default', '-ac', '2', '-ar', '48000', out],
                                    stdin=subprocess.PIPE)
        except Exception as e:
            QMessageBox.warning(self, 'Microphone', f'Could not start recording:\n{e}')
            return
        dlg = QDialog(self); dlg.setWindowTitle('Record narration'); dlg.setMinimumWidth(300)
        v = QVBoxLayout(dlg)
        lbl = QLabel('●  Recording — speak now.'); lbl.setStyleSheet('color:#e04b4b;font-weight:bold')
        elapsed = QLabel('0.0 s')
        btn = QPushButton('Stop && add to timeline')
        v.addWidget(lbl); v.addWidget(elapsed); v.addWidget(btn)
        self._rec_secs = 0.0
        timer = QTimer(dlg)
        timer.timeout.connect(lambda: (setattr(self, '_rec_secs', self._rec_secs + 0.1),
                                       elapsed.setText(f'{self._rec_secs:.1f} s')))
        timer.start(100)

        def stop():
            timer.stop()
            try:
                proc.stdin.write(b'q'); proc.stdin.flush()
            except Exception:
                pass
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.terminate()
            dlg.accept()
        btn.clicked.connect(stop)
        dlg.finished.connect(lambda _: stop() if proc.poll() is None else None)
        dlg.exec()
        if os.path.isfile(out) and os.path.getsize(out) > 2000:
            info = ffprobe_info(out)
            c = new_clip(out, 'audio', info); c['start'] = round(self.timeline.playhead, 2)
            ti = self._track_index('A1')
            ti = self._first_audio_track() if ti is None else ti
            self.proj['tracks'][ti]['clips'].append(c)
            self._add_media_paths([out])
            _justapps_recent('movie', out)
            self._clips_changed(); self.push_undo()
            self.statusBar().showMessage(f'Narration recorded ({info["duration"]:.1f}s) and added.', 5000)
        else:
            QMessageBox.warning(self, 'Narration',
                                'No audio was captured. Check that a microphone is connected and '
                                'that PulseAudio/PipeWire is running.')

    def add_marker(self):
        self.proj.setdefault('markers', [])
        t = round(self.timeline.playhead, 2)
        if not any(abs(_marker_dict(m)['t'] - t) < 0.01 for m in self.proj['markers']):
            self.proj['markers'].append({'t': t, 'chapter': False, 'title': ''})
            self.proj['markers'].sort(key=lambda m: _marker_dict(m)['t'])
            self._clips_changed(); self.push_undo()

    def clear_markers(self):
        self.proj['markers'] = []
        self._clips_changed(); self.push_undo()

    def edit_markers(self):
        """Table of markers: tick a marker as a CHAPTER and name it (exported as
        chapter metadata so players show chapter marks)."""
        mks = [_marker_dict(m) for m in self.proj.get('markers', [])]
        if not mks:
            QMessageBox.information(self, 'Markers / chapters',
                                    'Add a marker first (press M at the playhead).')
            return
        mks.sort(key=lambda m: m['t'])
        dlg = QDialog(self); dlg.setWindowTitle('Markers & chapters'); v = QVBoxLayout(dlg)
        v.addWidget(QLabel('Tick a marker to make it a chapter point; chapters are '
                           'written into the exported movie so players show them.'))
        tbl = QTableWidget(len(mks), 3)
        tbl.setHorizontalHeaderLabels(['Time', 'Chapter', 'Title'])
        tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        for i, m in enumerate(mks):
            ti_item = QTableWidgetItem(f"{int(m['t'])//60}:{m['t']%60:05.2f}")
            ti_item.setFlags(Qt.ItemIsEnabled)
            tbl.setItem(i, 0, ti_item)
            cb = QCheckBox(); cb.setChecked(bool(m.get('chapter')))
            wrap = QWidget(); wl = QHBoxLayout(wrap); wl.setContentsMargins(0, 0, 0, 0)
            wl.addWidget(cb); wl.setAlignment(Qt.AlignCenter)
            tbl.setCellWidget(i, 1, wrap)
            tbl.setItem(i, 2, QTableWidgetItem(m.get('title', '')))
            m['_cb'] = cb
        v.addWidget(tbl)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        out = []
        for i, m in enumerate(mks):
            titem = tbl.item(i, 2)
            out.append({'t': m['t'], 'chapter': bool(m['_cb'].isChecked()),
                        'title': (titem.text() if titem else '').strip()})
        self.proj['markers'] = out
        self._clips_changed(); self.push_undo()

    def add_to_timeline(self, item=None):
        items = [item] if item else self.media.selectedItems()
        if not items:
            QMessageBox.information(self, 'Add to timeline', 'Select one or more items in the Media bin first.')
            return
        for it in items:
            data = it.data(Qt.UserRole)
            if not data:
                continue
            kind = data['kind']
            c = new_clip(data['src'], kind, data['info'])
            if kind == 'audio':
                ti = self._track_index('A1') or self._first_audio_track()
            else:
                ti = self._track_index('V1')
                if ti is None:
                    ti = self._first_video_track()
            track = self.proj['tracks'][ti]
            ripple = getattr(self, 'ripple_insert_act', None) and self.ripple_insert_act.isChecked()
            if ripple:
                # insert at the playhead and push every later clip right by this clip's dur
                at = round(self.timeline.playhead, 2)
                track['clips'] = ripple_shift(track['clips'], at, c['dur'])
                c['start'] = at
            else:
                # place after the last clip on that track
                end = max([cc['start'] + cc['dur'] for cc in track['clips']], default=0.0)
                c['start'] = round(end, 2)
            track['clips'].append(c)
            self.timeline.sel = (ti, c['id'])
        self._clips_changed(); self.push_undo()

    # -- track/clip lookup -----------------------------------------------------
    def _track_index(self, tid):
        for i, t in enumerate(self.proj['tracks']):
            if t['id'] == tid:
                return i
        return None

    def _first_video_track(self):
        for i, t in enumerate(self.proj['tracks']):
            if t['kind'] == 'video':
                return i
        return 0

    def _first_audio_track(self):
        for i, t in enumerate(self.proj['tracks']):
            if t['kind'] == 'audio':
                return i
        # none: make one
        self.proj['tracks'].append({'id': 'A1', 'kind': 'audio', 'name': 'Audio', 'clips': []})
        return len(self.proj['tracks']) - 1

    def find_clip(self, ti, cid):
        if ti < 0 or ti >= len(self.proj['tracks']):
            return None
        for c in self.proj['tracks'][ti]['clips']:
            if c['id'] == cid:
                return c
        return None

    # -- clip operations -------------------------------------------------------
    def split_at_playhead(self):
        if not self.timeline.sel:
            QMessageBox.information(self, 'Split', 'Select a clip first, then split it at the playhead.')
            return
        self.split_clip(*self.timeline.sel)

    def split_clip(self, ti, cid):
        c = self.find_clip(ti, cid)
        if not c:
            return
        t = self.timeline.playhead
        if not (c['start'] + 0.1 < t < c['start'] + c['dur'] - 0.1):
            self.statusBar().showMessage('Move the playhead inside the clip to split it.', 3000)
            return
        off = t - c['start']
        import copy as _copy
        c2 = _copy.deepcopy(c); c2['id'] = uuid.uuid4().hex[:8]
        right_dur = c['dur'] - off
        c['dur'] = off
        c['fade_out'] = 0.0
        c2['start'] = t
        c2['dur'] = right_dur
        c2['fade_in'] = 0.0
        c2['transition'] = {'type': 'none', 'dur': 1.0}
        if c2['kind'] in ('video', 'audio'):
            c2['in'] = c.get('in', 0) + off
        self.proj['tracks'][ti]['clips'].append(c2)
        self._clips_changed(); self.push_undo()

    def delete_selected(self):
        if self.timeline.sel:
            self.delete_clip(*self.timeline.sel)

    def ripple_delete_selected(self):
        if self.timeline.sel:
            self.ripple_delete_clip(*self.timeline.sel)

    def trim_selected(self):
        if self.timeline.sel:
            self.trim_clip_dialog(*self.timeline.sel)

    def delete_clip(self, ti, cid):
        t = self.proj['tracks'][ti]
        t['clips'] = [c for c in t['clips'] if c['id'] != cid]
        self.timeline.sel = None
        self._clips_changed(); self.push_undo()

    def ripple_delete_clip(self, ti, cid):
        """Delete the clip AND close the gap: later clips on the SAME track slide left
        by its duration (cf. plain delete_clip, which leaves the gap)."""
        t = self.proj['tracks'][ti]
        t['clips'] = ripple_delete(t['clips'], cid)
        self.timeline.sel = None
        self._clips_changed(); self.push_undo()

    def trim_clip_dialog(self, ti, cid):
        c = self.find_clip(ti, cid)
        if not c:
            return
        dlg = TrimDialog(c, self, self)
        if dlg.exec() == QDialog.Accepted:
            dlg.apply()
            self._clips_changed(); self.push_undo()

    def set_transition(self, ti, cid, ttype):
        c = self.find_clip(ti, cid)
        if c:
            c.setdefault('transition', {'dur': 1.0})['type'] = ttype
            self._clips_changed(); self.push_undo()

    def toggle_kenburns(self, ti, cid, on):
        c = self.find_clip(ti, cid)
        if c:
            c['kenburns'] = {'zoom': 1.3} if on else None
            self._clips_changed(); self.push_undo()

    def edit_selected(self):
        if self.timeline.sel:
            self.edit_clip(*self.timeline.sel)

    def edit_clip(self, ti, cid):
        c = self.find_clip(ti, cid)
        if not c:
            return
        dlg = ClipDialog(c, self, self)
        if dlg.exec() == QDialog.Accepted:
            dlg.apply()
            self._clips_changed(); self.push_undo()
            if hasattr(self, 'prop_title'):
                self._refresh_properties()

    def _new_track(self, kind):
        """Create & insert a fresh video/audio track. Video tracks go on top (so they
        composite over the ones below); audio at the bottom. Returns the track dict."""
        prefix = 'V' if kind == 'video' else 'A'
        used = {t['id'] for t in self.proj['tracks']}
        n = sum(1 for t in self.proj['tracks'] if t['kind'] == kind) + 1
        while f'{prefix}{n}' in used:
            n += 1
        tid = f'{prefix}{n}'
        tr = {'id': tid, 'kind': kind, 'name': 'Video' if kind == 'video' else 'Audio', 'clips': []}
        if kind == 'video':
            self.proj['tracks'].insert(0, tr)   # top = composited last (over the rest)
        else:
            self.proj['tracks'].append(tr)
        self._clips_changed(); self.push_undo()
        return tr

    def add_video_track(self):
        self._new_track('video')

    def add_track(self):
        kinds = ['Video track', 'Audio track']
        from PySide6.QtWidgets import QInputDialog
        choice, ok = QInputDialog.getItem(self, 'Add track', 'Type:', kinds, 0, False)
        if not ok:
            return
        self._new_track('video' if choice.startswith('Video') else 'audio')

    def track_settings(self, ti):
        """Per-track opacity + blend (video tracks) + Mute/Solo/Lock + target audio bus.
        Audio tracks get name + Mute/Solo/Lock + target bus. Defaults emit no extra
        render filters."""
        if ti is None or ti < 0 or ti >= len(self.proj['tracks']):
            return
        t = self.proj['tracks'][ti]
        is_video = t['kind'] == 'video'
        dlg = QDialog(self); dlg.setWindowTitle(f"Track {t['id']} settings")
        form = QFormLayout(dlg)
        nm = QLineEdit(t.get('name', '')); form.addRow('Name', nm)
        op = bl = None
        if is_video:
            op = QDoubleSpinBox(); op.setRange(0, 1); op.setSingleStep(0.05); op.setDecimals(3)
            op.setValue(float(t.get('opacity', 1.0) or 1.0)); form.addRow('Opacity', op)
            bl = QComboBox()
            for m in BLEND_MODES:
                bl.addItem(m.capitalize(), m)
            bl.setCurrentText((t.get('blend', 'normal') or 'normal').capitalize())
            form.addRow('Blend mode', bl)
        mrow = QWidget(); mh = QHBoxLayout(mrow); mh.setContentsMargins(0, 0, 0, 0)
        mute = QCheckBox('Mute'); mute.setChecked(bool(t.get('mute')))
        solo = QCheckBox('Solo'); solo.setChecked(bool(t.get('solo')))
        lock = QCheckBox('Lock'); lock.setChecked(bool(t.get('lock')))
        for cb in (mute, solo, lock):
            mh.addWidget(cb)
        form.addRow('Mute / Solo / Lock', mrow)
        bus = QComboBox(); bus.addItem('Master (direct)', None)
        for b in project_buses(self.proj):
            bus.addItem(b.get('name', b['id']), b['id'])
        cur_bus = t.get('target_bus')
        bi = bus.findData(cur_bus); bus.setCurrentIndex(bi if bi >= 0 else 0)
        form.addRow('Target audio bus', bus)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); form.addRow(bb)
        if dlg.exec() == QDialog.Accepted:
            t['name'] = nm.text() or t.get('name', '')
            if is_video:
                t['opacity'] = float(op.value())
                t['blend'] = bl.currentData()
            t['mute'] = mute.isChecked(); t['solo'] = solo.isChecked(); t['lock'] = lock.isChecked()
            t['target_bus'] = bus.currentData()
            self._clips_changed(); self.push_undo()

    def project_settings(self):
        dlg = QDialog(self); dlg.setWindowTitle('Project settings')
        form = QFormLayout(dlg)
        res = QComboBox(); presets = [('1920×1080 (Full HD)', 1920, 1080), ('1280×720 (HD)', 1280, 720),
                                      ('854×480 (SD)', 854, 480), ('640×480 (4:3)', 640, 480)]
        for lbl, w, h in presets:
            res.addItem(lbl, (w, h))
        cur = (self.proj['width'], self.proj['height'])
        for i, (_, w, h) in enumerate(presets):
            if (w, h) == cur:
                res.setCurrentIndex(i)
        form.addRow('Resolution', res)
        fps = QComboBox(); [fps.addItem(str(f), f) for f in (24, 25, 30, 60)]
        fps.setCurrentText(str(self.proj['fps']))
        form.addRow('Frame rate', fps)
        # auto-ducking: lower music under the chosen narration/voice track
        dk = self.proj.get('ducking') or {}
        duck_on = QCheckBox('Duck music under narration (sidechain)')
        duck_on.setChecked(bool(dk.get('enabled')))
        form.addRow('Auto-ducking', duck_on)
        key_cb = QComboBox()
        for t in self.proj['tracks']:
            key_cb.addItem(f"{t.get('name', t.get('id'))} ({t.get('id')})", t.get('id'))
        ki = key_cb.findData(dk.get('key_track'))
        if ki >= 0:
            key_cb.setCurrentIndex(ki)
        form.addRow('Narration (key) track', key_cb)
        amt = QDoubleSpinBox(); amt.setRange(1, 36); amt.setValue(float(dk.get('amount_db', 12) or 12))
        amt.setSuffix(' dB'); form.addRow('Duck amount', amt)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); form.addRow(bb)
        if dlg.exec() == QDialog.Accepted:
            w, h = res.currentData(); self.proj['width'] = w; self.proj['height'] = h
            self.proj['fps'] = fps.currentData()
            self.proj['ducking'] = {'enabled': duck_on.isChecked(), 'key_track': key_cb.currentData(),
                                    'amount_db': amt.value(), 'threshold': 0.05}
            self.refresh_still(); self.push_undo()

    # -- undo/redo (whole-project snapshots) -----------------------------------
    def push_undo(self):
        import copy as _copy
        self._undo.append(_copy.deepcopy(self.proj))
        self._undo = self._undo[-40:]
        self._redo.clear()
        self._refresh_title()

    def undo(self):
        import copy as _copy
        if len(self._undo) < 1:
            return
        self._redo.append(_copy.deepcopy(self.proj))
        self.proj = self._undo.pop()
        self.timeline.sel = None
        self._clips_changed(refresh_only=True)

    def redo(self):
        import copy as _copy
        if not self._redo:
            return
        self._undo.append(_copy.deepcopy(self.proj))
        self.proj = self._redo.pop()
        self._clips_changed(refresh_only=True)

    # -- view refresh ----------------------------------------------------------
    def _clips_changed(self, refresh_only=False):
        self.timeline.updateGeometry(); self.timeline.update()
        d = project_duration(self.proj)
        self.dur_lbl.setText(f'Movie length {int(d)//60}:{int(d)%60:02d}')
        self.refresh_still()
        if getattr(self, 'storyboard', None) is not None and self.view_stack.currentIndex() == 1:
            self.storyboard.rebuild()
        QTimer.singleShot(0, self._gen_waves)

    def _gen_waves(self):
        """Lazily render a waveform image per audio source for the timeline to paint."""
        if not FFMPEG:
            return
        made = False
        cache = os.path.join(tempfile.gettempdir(), 'justmovie_waves'); os.makedirs(cache, exist_ok=True)
        for tr in self.proj['tracks']:
            for c in tr['clips']:
                if c['kind'] != 'audio' or c['src'] in self.waves:
                    continue
                dst = os.path.join(cache, f"{abs(hash(c['src']))%999999}.png")
                try:
                    if not os.path.isfile(dst):
                        subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error', '-i', c['src'],
                                        '-filter_complex',
                                        'showwavespic=s=1400x120:colors=0x8fe3c8|0x8fe3c8',
                                        '-frames:v', '1', dst], capture_output=True, timeout=30)
                    img = QImage(dst)
                    self.waves[c['src']] = img if not img.isNull() else False
                    made = made or not img.isNull()
                except Exception:
                    self.waves[c['src']] = False
        if made:
            self.timeline.update()

    def _selection_changed(self):
        if getattr(self, 'storyboard', None) is not None:
            self.storyboard.refresh_selection()
        if hasattr(self, 'prop_title'):
            self._refresh_properties()

    def set_storyboard(self, on):
        """Swap the central dock area between the Timeline (default) and the
        StoryboardView. Keeps the menu action and toolbar button in sync."""
        on = bool(on)
        for w in (self.storyboard_act, self.sb_btn):
            if w.isChecked() != on:
                w.blockSignals(True); w.setChecked(on); w.blockSignals(False)
        if on:
            self.storyboard.rebuild()
            self.view_stack.setCurrentIndex(1)
        else:
            # back to the timeline — reflect any reorder done in the storyboard
            self.timeline.updateGeometry(); self.timeline.update()
            self.view_stack.setCurrentIndex(0)

    def zoom(self, factor):
        self.timeline.pps = max(8, min(400, self.timeline.pps * factor))
        self.timeline.updateGeometry(); self.timeline.update()

    def _clips_at_time(self, t):
        hits = []
        for ti, tr in enumerate(self.proj['tracks']):
            if tr['kind'] != 'video':
                continue
            for c in tr['clips']:
                if c['start'] <= t < c['start'] + c['dur']:
                    hits.append((ti, c))
        return hits

    def _compose_still(self, W, H, border=True):
        """Composite the frame at the current playhead (base clip + titles) into a QImage."""
        img = QImage(W, H, QImage.Format_RGB32); img.fill(QColor('#000'))
        p = QPainter(img)
        t = self.timeline.playhead
        hits = self._clips_at_time(t)
        # base: first video/image/opaque-colour clip (skip transparent-shape overlays)
        base = next((c for ti, c in hits if c['kind'] in ('video', 'image')
                     or (c['kind'] == 'color' and not cg_needs_alpha(c))), None)
        if base is not None and base['kind'] == 'color':
            p.drawImage(0, 0, render_cg_frame(cg_descriptor(base), W, H))
        elif base is not None:
            frame = self._frame_pixmap(base, t - base['start'], W, H)
            if frame is not None:
                p.drawPixmap(0, 0, frame)
        for ti, c in hits:
            if c['kind'] == 'color' and cg_needs_alpha(c):   # transparent shape overlay
                p.drawImage(0, 0, render_cg_frame(cg_descriptor(c), W, H))
            elif c['kind'] == 'text':
                self._paint_title(p, c['text'], W, H)
        if border:
            p.setPen(QColor('#445')); p.drawRect(0, 0, W - 1, H - 1)
        p.end()
        return img

    def refresh_still(self):
        """Render a representative still frame for the current playhead into the preview."""
        if self.video.isVisible():
            return
        self.still.setPixmap(QPixmap.fromImage(self._compose_still(480, 270)))

    def save_frame(self):
        """Save the frame at the current playhead to a PNG/JPEG via a file dialog."""
        if project_duration(self.proj) < 0.01:
            QMessageBox.information(self, 'Save frame', 'Add some clips to the timeline first.')
            return
        W, H = int(self.proj['width']), int(self.proj['height'])
        img = self._compose_still(W, H, border=False)
        t = self.timeline.playhead
        base = os.path.splitext(os.path.basename(self.path))[0] if self.path else 'movie'
        start = os.path.join(_just_dir('pics'), f'{base}-frame-{t:.2f}s.png')
        path, _ = QFileDialog.getSaveFileName(self, 'Save frame as image', start,
                                              'PNG image (*.png);;JPEG image (*.jpg)')
        if not path:
            return
        if not os.path.splitext(path)[1]:
            path += '.png'
        if img.save(path):
            self.statusBar().showMessage(f'Saved frame to {path}', 6000)
        else:
            QMessageBox.warning(self, 'Save frame', 'Could not save the image to:\n' + path)

    def storyboard_thumb(self, clip, W, H):
        """A still thumbnail for a storyboard card. Colour/shape clips render via
        render_cg_frame, titles paint their text on black, video/image reuse
        _frame_pixmap. Returns a QPixmap or None (no media / ffmpeg)."""
        try:
            if clip['kind'] == 'color':
                img = render_cg_frame(cg_descriptor(clip), W, H)
                return QPixmap.fromImage(img)
            if clip['kind'] == 'text':
                img = QImage(W, H, QImage.Format_RGB32); img.fill(QColor('#000'))
                p = QPainter(img)
                if clip.get('text'):
                    self._paint_title(p, clip['text'], W, H)
                p.end()
                return QPixmap.fromImage(img)
            return self._frame_pixmap(clip, 0, W, H)
        except Exception:
            return None

    def _frame_pixmap(self, clip, offset, W, H):
        if clip['kind'] == 'image':
            pm = QPixmap(clip['src'])
            if pm.isNull():
                return None
            return pm.scaled(W, H, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if clip['kind'] == 'video' and FFMPEG:
            cache = os.path.join(tempfile.gettempdir(), 'justmovie_frames')
            os.makedirs(cache, exist_ok=True)
            ts = clip.get('in', 0) + max(0, offset)
            key = f"{abs(hash(clip['src']))%99999}_{int(ts*4)}.jpg"
            dst = os.path.join(cache, key)
            if not os.path.isfile(dst):
                try:
                    subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error', '-ss', f'{ts:.2f}',
                                    '-i', clip['src'], '-frames:v', '1', '-vf', f'scale={W}:-1', dst],
                                   capture_output=True, timeout=15)
                except Exception:
                    return None
            pm = QPixmap(dst)
            return None if pm.isNull() else pm.scaled(W, H, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return None

    def _paint_title(self, p, txt, W, H):
        fam = txt.get('font')
        f = QFont(fam) if fam else QFont()
        f.setPixelSize(max(8, int(txt.get('size', 64) * H / self.proj['height'])))
        f.setBold(bool(txt.get('bold', True))); f.setItalic(bool(txt.get('italic')))
        p.setFont(f)
        p.setPen(QColor(txt.get('color', '#ffffff')))
        flags = {'left': Qt.AlignLeft, 'center': Qt.AlignHCenter, 'right': Qt.AlignRight}.get(txt.get('x'), Qt.AlignHCenter)
        flags |= {'top': Qt.AlignTop, 'center': Qt.AlignVCenter, 'bottom': Qt.AlignBottom}.get(txt.get('y'), Qt.AlignVCenter)
        p.drawText(QRect(10, 10, W - 20, H - 20), flags | Qt.TextWordWrap, txt.get('content', ''))

    # -- preview playback ------------------------------------------------------
    def _preview_signature(self):
        """Stable hash of everything that affects the rendered preview: the whole
        project plus the preview resolution/fps (half-res, from RenderWorker._dims).
        Any edit changes json.dumps(proj) so the cache invalidates automatically."""
        W, H, FPS = int(self.proj['width']), int(self.proj['height']), int(self.proj['fps'])
        pw = max(160, (W // 2) // 2 * 2); ph = max(90, (H // 2) // 2 * 2)
        payload = json.dumps(self.proj, sort_keys=True) + f'|preview|{pw}x{ph}@{FPS}'
        return hashlib.sha1(payload.encode('utf-8')).hexdigest()

    def _can_reuse_preview(self):
        """True when the cached preview file exists and still matches the project."""
        return (self._preview_hash is not None and self._preview_hash == self._preview_signature()
                and os.path.isfile(self._preview_path))

    def play_preview(self, force=False):
        if project_duration(self.proj) < 0.1:
            QMessageBox.information(self, 'Preview', 'Add some clips to the timeline first.')
            return
        if not force and self._can_reuse_preview():
            # instant: project unchanged since the last render — reuse the cached file
            self.statusBar().showMessage('Reusing cached preview (no re-render).', 3000)
            self._start_player(True, self._preview_path); return
        self._render_to(self._preview_path, preview=True, then=self._start_player)

    def refresh_preview(self):
        """Force a fresh render, bypassing the cache."""
        self.play_preview(force=True)

    def _start_player(self, ok, path):
        if not ok:
            QMessageBox.warning(self, 'Preview failed', path)
            return
        self._preview_hash = self._preview_signature()   # cache is now valid for this project
        self.still.hide(); self.video.show()
        # precompute the levels-meter envelope from the preview file (best-effort)
        try:
            self._level_env = audio_envelope(path, step=0.1)
        except Exception:
            self._level_env = []
        if hasattr(self, 'level_meter'):
            self.level_meter.reset()
        self.player.setSource(QUrl.fromLocalFile(path)); self.player.play()

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            if not self.video.isVisible():
                self.play_preview(); return
            self.player.play()

    def stop_preview(self):
        self.player.stop(); self.video.hide(); self.still.show()
        self.scrub.setEnabled(False); self.scrub.setRange(0, 0)
        if hasattr(self, 'level_meter'):
            self.level_meter.reset()
        self.refresh_still()

    def _scrub_released(self):
        self._scrub_grab = False
        self.player.setPosition(self.scrub.value())

    def _scrub_seek(self, ms):
        self.player.setPosition(int(ms))

    def _on_duration(self, d):
        self.scrub.setRange(0, int(d))
        self.scrub.setEnabled(self.video.isVisible() and d > 0)
        self._on_pos(self.player.position())

    def _on_pos(self, pos):
        dur = self.player.duration()
        if not self._scrub_grab:
            self.scrub.setValue(int(pos))
        self.time_lbl.setText(f'{pos//60000}:{(pos//1000)%60:02d} / {dur//60000}:{(dur//1000)%60:02d}')
        # drive the audio levels meter from the precomputed envelope at this position
        if hasattr(self, 'level_meter') and self._level_env:
            i = int((pos / 1000.0) / 0.1)
            if 0 <= i < len(self._level_env):
                l, r = self._level_env[i]
                self.level_meter.set_levels(l, r)

    def _playhead_moved(self, t):
        """Timeline playhead moved: if a current cached preview is loaded, scrub it to
        that time (instant); otherwise fall back to the still-frame preview."""
        if self.video.isVisible() and self._can_reuse_preview():
            self.player.setPosition(int(t * 1000)); return
        self.refresh_still()

    # -- levels meter / full-screen preview ------------------------------------
    def _toggle_levels_meter(self, on=None):
        if on is None:
            on = self.levels_act.isChecked()
        self._show_meter = bool(on)
        if hasattr(self, 'level_meter'):
            self.level_meter.setVisible(bool(on))

    def fullscreen_preview(self):
        """Pop the preview still/video onto a frameless full-screen window with a small
        transport overlay (X6 full-screen preview). Reuses the cached preview; Esc closes."""
        if project_duration(self.proj) < 0.1:
            QMessageBox.information(self, 'Full-screen preview', 'Add some clips first.')
            return
        dlg = QDialog(self, Qt.Window)
        dlg.setWindowTitle('Full-screen preview')
        v = QVBoxLayout(dlg); v.setContentsMargins(0, 0, 0, 0)
        lbl = QLabel(); lbl.setAlignment(Qt.AlignCenter); lbl.setStyleSheet('background:black;')
        lbl.setPixmap(QPixmap.fromImage(self._compose_still(1280, 720, border=False)))
        v.addWidget(lbl, 1)
        bar = QHBoxLayout()
        close = QPushButton('Close (Esc)'); close.clicked.connect(dlg.accept)
        bar.addStretch(1); bar.addWidget(close); bar.addStretch(1)
        v.addLayout(bar)
        dlg.showFullScreen(); dlg.exec()

    # -- audio buses / mixer ---------------------------------------------------
    def audio_buses_dialog(self):
        """Create/edit audio buses (Master + user buses) with per-bus gain / pan / FX.
        Tracks route to a bus via their track settings (Target audio bus)."""
        dlg = QDialog(self); dlg.setWindowTitle('Audio buses / mixer'); dlg.setMinimumWidth(460)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel('The <b>Master Bus</b> is always the final mix. Add user buses, then route\n'
                           'tracks to them (double-click a track header → Target audio bus).'))
        lst = QListWidget(); lst.setMaximumHeight(130); v.addWidget(lst)
        buses = [dict(b) for b in project_buses(self.proj)]

        def refresh():
            lst.clear()
            for b in buses:
                lst.addItem(f"{b.get('name', b['id'])}  ·  gain {float(b.get('gain',1.0)):.2f}×  "
                            f"pan {float(b.get('pan',0.0)):+.2f}  fx {len(b.get('afx') or [])}")
        refresh()
        # per-bus editor
        box = QGroupBox('Selected bus'); bf = QFormLayout(box); box.setVisible(False)
        nm = QLineEdit(); bf.addRow('Name', nm)
        gain = QDoubleSpinBox(); gain.setRange(0, 8); gain.setSingleStep(0.1); gain.setValue(1.0)
        bf.addRow('Gain ×', gain)
        pan = QDoubleSpinBox(); pan.setRange(-1, 1); pan.setSingleStep(0.1)
        bf.addRow('Pan (L↔R)', pan)
        afx_holder = {'ed': None}
        afx_box = QGroupBox('Bus effects'); afx_v = QVBoxLayout(afx_box); bf.addRow(afx_box)
        v.addWidget(box)

        def load(i):
            if not (0 <= i < len(buses)):
                box.setVisible(False); return
            b = buses[i]; box.setVisible(True)
            nm.setText(b.get('name', b['id'])); gain.setValue(float(b.get('gain', 1.0)))
            pan.setValue(float(b.get('pan', 0.0)))
            if afx_holder['ed'] is not None:
                afx_holder['ed'].setParent(None)
            ed = AudioFxEditor(b.get('afx') or []); afx_holder['ed'] = ed; afx_v.addWidget(ed)

        def commit():
            i = lst.currentRow()
            if 0 <= i < len(buses):
                buses[i]['name'] = nm.text() or buses[i]['id']
                buses[i]['gain'] = gain.value(); buses[i]['pan'] = pan.value()
                if afx_holder['ed'] is not None:
                    buses[i]['afx'] = afx_holder['ed'].result()
                refresh(); lst.setCurrentRow(i)
        lst.currentRowChanged.connect(load)

        row = QHBoxLayout()
        def add_bus():
            commit()
            bid = 'bus' + uuid.uuid4().hex[:6]
            buses.append({'id': bid, 'name': f'Bus {len(buses)+1}', 'gain': 1.0, 'pan': 0.0, 'afx': []})
            refresh(); lst.setCurrentRow(len(buses) - 1)
        def rm_bus():
            i = lst.currentRow()
            if 0 <= i < len(buses):
                rid = buses[i]['id']; buses.pop(i)
                for t in self.proj['tracks']:
                    if t.get('target_bus') == rid:
                        t['target_bus'] = None
                refresh(); lst.setCurrentRow(min(i, len(buses) - 1))
        ab = QPushButton('Add bus'); ab.clicked.connect(add_bus)
        rb = QPushButton('Remove bus'); rb.clicked.connect(rm_bus)
        ap = QPushButton('Apply edits'); ap.clicked.connect(commit)
        row.addWidget(ab); row.addWidget(rb); row.addWidget(ap); row.addStretch(1); v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(lambda: (commit(), dlg.accept())); bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        if dlg.exec() == QDialog.Accepted:
            self.proj['buses'] = buses
            self._clips_changed(); self.push_undo()
            self.statusBar().showMessage(f'{len(buses)} audio bus(es) configured.', 4000)

    # -- video groups ----------------------------------------------------------
    def video_groups_dialog(self):
        """Group video tracks and set a group-level opacity + blend (X6 Video Groups).
        Rendering multiplies the group opacity into each member track and overrides the
        member blend. Purely additive: no groups → render is unchanged."""
        vids = [t for t in self.proj['tracks'] if t['kind'] == 'video']
        dlg = QDialog(self); dlg.setWindowTitle('Video groups'); dlg.setMinimumWidth(460)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel('Group video tracks, then control the whole group’s opacity + blend.'))
        lst = QListWidget(); lst.setMaximumHeight(120); v.addWidget(lst)
        groups = [dict(g, track_ids=list(g.get('track_ids') or [])) for g in (self.proj.get('groups') or [])]

        def refresh():
            lst.clear()
            for g in groups:
                lst.addItem(f"{g.get('name','Group')}  ·  {len(g.get('track_ids') or [])} track(s)  "
                            f"·  op {float(g.get('opacity',1.0)):.2f}  {g.get('blend','normal')}")
        refresh()
        box = QGroupBox('Selected group'); bf = QFormLayout(box); box.setVisible(False); v.addWidget(box)
        nm = QLineEdit(); bf.addRow('Name', nm)
        op = QDoubleSpinBox(); op.setRange(0, 1); op.setSingleStep(0.05); op.setValue(1.0); bf.addRow('Opacity', op)
        bl = QComboBox()
        for m in BLEND_MODES:
            bl.addItem(m.capitalize(), m)
        bf.addRow('Blend', bl)
        checks = {}
        tbox = QWidget(); tv = QVBoxLayout(tbox); tv.setContentsMargins(0, 0, 0, 0)
        for t in vids:
            cb = QCheckBox(f"{t['id']} · {t.get('name','')}"); checks[t['id']] = cb; tv.addWidget(cb)
        bf.addRow('Member tracks', tbox)

        def load(i):
            if not (0 <= i < len(groups)):
                box.setVisible(False); return
            g = groups[i]; box.setVisible(True)
            nm.setText(g.get('name', 'Group')); op.setValue(float(g.get('opacity', 1.0)))
            bl.setCurrentText((g.get('blend', 'normal') or 'normal').capitalize())
            for tid, cb in checks.items():
                cb.setChecked(tid in (g.get('track_ids') or []))
        def commit():
            i = lst.currentRow()
            if 0 <= i < len(groups):
                groups[i]['name'] = nm.text() or 'Group'
                groups[i]['opacity'] = op.value(); groups[i]['blend'] = bl.currentData()
                groups[i]['track_ids'] = [tid for tid, cb in checks.items() if cb.isChecked()]
                refresh(); lst.setCurrentRow(i)
        lst.currentRowChanged.connect(load)
        row = QHBoxLayout()
        def add_g():
            commit()
            groups.append({'id': 'grp' + uuid.uuid4().hex[:6], 'name': f'Group {len(groups)+1}',
                           'track_ids': [], 'opacity': 1.0, 'blend': 'normal'})
            refresh(); lst.setCurrentRow(len(groups) - 1)
        def rm_g():
            i = lst.currentRow()
            if 0 <= i < len(groups):
                groups.pop(i); refresh(); lst.setCurrentRow(min(i, len(groups) - 1))
        ag = QPushButton('Add group'); ag.clicked.connect(add_g)
        rg = QPushButton('Remove'); rg.clicked.connect(rm_g)
        ap = QPushButton('Apply'); ap.clicked.connect(commit)
        row.addWidget(ag); row.addWidget(rg); row.addWidget(ap); row.addStretch(1); v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(lambda: (commit(), dlg.accept())); bb.rejected.connect(dlg.reject); v.addWidget(bb)
        if dlg.exec() == QDialog.Accepted:
            self.proj['groups'] = groups
            self._clips_changed(); self.push_undo()
            self.statusBar().showMessage(f'{len(groups)} video group(s) configured.', 4000)

    # -- batch convert ---------------------------------------------------------
    def convert_videos_dialog(self):
        """Standalone batch format conversion (X6 'Convert Video Files'): pick files +
        a target preset, transcode each to the shared Pictures/just a... folder."""
        pats = ('Video (*.mp4 *.mov *.avi *.mkv *.webm *.wmv *.m4v *.mpg *.mpeg);;All files (*)')
        start = self.settings.value('last_import', os.path.expanduser('~'))
        paths, _ = QFileDialog.getOpenFileNames(self, 'Choose videos to convert', start, pats)
        if not paths:
            return
        dlg = QDialog(self); dlg.setWindowTitle('Convert video files'); form = QFormLayout(dlg)
        form.addRow(QLabel(f'{len(paths)} file(s) selected.'))
        fmt = QComboBox()
        for k, lbl, _h, _sq in EXPORT_PRESETS:
            fmt.addItem(lbl, k)
        form.addRow('Convert to', fmt)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); form.addRow(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        preset = fmt.currentData(); ext, enc = export_args(preset, 20)
        outdir = os.path.join(_just_dir('pics'), 'converted'); os.makedirs(outdir, exist_ok=True)
        prog = QProgressDialog('Converting…', 'Cancel', 0, len(paths), self)
        prog.setWindowModality(Qt.WindowModal); prog.setMinimumDuration(0)
        done = 0
        for i, p in enumerate(paths):
            if prog.wasCanceled():
                break
            prog.setValue(i); prog.setLabelText(f'Converting {os.path.basename(p)}…')
            QApplication.processEvents()
            out = os.path.join(outdir, os.path.splitext(os.path.basename(p))[0] + ext)
            try:
                r = subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error', '-i', p, *enc, out],
                                   capture_output=True, text=True)
                if r.returncode == 0:
                    done += 1
            except Exception:
                pass
        prog.setValue(len(paths))
        QMessageBox.information(self, 'Convert', f'Converted {done} of {len(paths)} file(s) to:\n{outdir}')

    # -- disc authoring (DVD folder / ISO, software only — no physical burn) ---
    def author_disc(self):
        dlg = DiscAuthorDialog(self, self)
        dlg.exec()

    # -- export ----------------------------------------------------------------
    def export_movie(self):
        if project_duration(self.proj) < 0.1:
            QMessageBox.information(self, 'Export', 'Add some clips to the timeline first.')
            return
        # export options: resolution + quality preset (YouTube/disc-style sizes)
        dlg = QDialog(self); dlg.setWindowTitle('Export movie'); form = QFormLayout(dlg)
        res = QComboBox()
        res.addItem('Full HD — 1080p', 1080); res.addItem('HD — 720p (YouTube/web)', 720)
        res.addItem('SD — 480p (small file)', 480); res.addItem('Match project', self.proj['height'])
        res.setCurrentIndex(1)
        form.addRow('Size', res)
        fmt = QComboBox()
        for k, lbl, _h, _sq in EXPORT_PRESETS:
            fmt.addItem(lbl, k)
        form.addRow('Format / preset', fmt)
        qual = QComboBox()
        qual.addItem('Best quality (larger file)', 18); qual.addItem('Good (recommended)', 20)
        qual.addItem('Smaller file', 24); qual.setCurrentIndex(1)
        form.addRow('Quality', qual)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); form.addRow(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        out_h, crf = res.currentData(), qual.currentData()
        preset = fmt.currentData()
        pmeta = next((m for m in EXPORT_PRESETS if m[0] == preset), EXPORT_PRESETS[0])
        if pmeta[2]:            # preset forces its own export height (e.g. YouTube/Instagram 1080)
            out_h = pmeta[2]
        square = pmeta[3]
        ext, _args = export_args(preset, crf)
        base = os.path.splitext(os.path.basename(self.path))[0] if self.path else 'movie'
        start = os.path.join(_just_dir('pics'), base + ext)
        label = f'{ext[1:].upper()} video (*{ext})'
        path, _ = QFileDialog.getSaveFileName(self, 'Export movie', start, label)
        if not path:
            return
        if not path.lower().endswith(ext):
            path += ext
        self._render_to(path, preview=False, then=self._export_done,
                        out_h=out_h, crf=crf, preset=preset, square=square)

    def _export_done(self, ok, path):
        if ok:
            _justapps_recent('movie', path)
            self.statusBar().showMessage(f'Exported {path}', 6000)
            QMessageBox.information(self, 'Export complete', f'Your movie was saved to:\n{path}')
        else:
            QMessageBox.warning(self, 'Export failed', path)

    def _render_to(self, out, preview, then, out_h=None, crf=20, preset='mp4', square=False):
        if self.render_worker and self.render_worker.isRunning():
            QMessageBox.information(self, 'Busy', 'A render is already in progress.')
            return
        self.player.stop()
        dlg = QProgressDialog('Rendering…', 'Cancel', 0, 100, self)
        dlg.setWindowTitle('Rendering' if not preview else 'Building preview')
        dlg.setWindowModality(Qt.WindowModal); dlg.setMinimumDuration(0); dlg.setValue(0)
        w = RenderWorker(self.proj, out, preview=preview, out_h=out_h, crf=crf,
                         preset=preset, square=square)
        self.render_worker = w
        w.progress.connect(lambda pct, msg: (dlg.setValue(pct), dlg.setLabelText(msg)))
        dlg.canceled.connect(w.cancel)

        def finish(ok, res):
            dlg.reset()
            then(ok, res)
        w.done.connect(finish)
        w.start()

    # -- project IO ------------------------------------------------------------
    def new_project(self):
        self.proj = default_project(); self.path = None; self.timeline.sel = None
        self._undo.clear(); self._redo.clear()
        self._clips_changed(); self._refresh_title()

    def open_project(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(
                self, 'Open project', _just_dir('docs'),
                f'Projects (*{EXT} *{MVP_EXT});;MOVIEeditor projects (*{EXT});;'
                f'Serif MoviePlus projects (*{MVP_EXT});;All files (*)')
        if not path:
            return
        self._open_path(path)

    def _open_path(self, path):
        if path.lower().endswith(MVP_EXT):
            return self.load_movieplus(path)
        try:
            with open(path) as fh:
                data = json.load(fh)
            if data.get('format') != FMT:
                raise ValueError('Not a MOVIEeditor project file.')
            self.proj = data; self.path = path; self.timeline.sel = None
            self._undo.clear(); self._redo.clear()
            self._clips_changed(); self._refresh_title()
            _justapps_recent('movie', path)
            self.statusBar().showMessage(f'Opened {path}', 4000)
        except Exception as e:
            QMessageBox.warning(self, 'Open failed', str(e))

    # -- Serif MoviePlus (.mvp) ------------------------------------------------
    def movieplus_root(self):
        """The Serif-for-Linux reader, asking Jan for it only if it is missing."""
        root = mvp_reader_root(self.settings.value('serifRoot', '') or None)
        if root:
            return root
        QMessageBox.information(
            self, 'Open MoviePlus project',
            'Reading a Serif MoviePlus .mvp needs the Serif-for-Linux reader, which '
            'this app could not find.\n\nChoose the folder of the serif-linux '
            'checkout — the one that holds a “serif” folder with movieplus.py in it.')
        folder = QFileDialog.getExistingDirectory(self, 'Where is the serif-linux checkout?',
                                                  os.path.expanduser('~'))
        if not folder:
            return None
        root = mvp_reader_root(folder, only_hint=True)
        if not root:
            QMessageBox.warning(self, 'Open MoviePlus project',
                                f'{folder} does not hold serif/movieplus.py, so it '
                                'cannot read a .mvp.')
            return None
        self.settings.setValue('serifRoot', root)
        return root

    def open_movieplus(self):
        root = self.movieplus_root()
        if not root:
            return
        last = self.settings.value('mvpDir', os.path.expanduser('~'))
        path, _ = QFileDialog.getOpenFileName(self, 'Open MoviePlus project', last,
                                              f'Serif MoviePlus projects (*{MVP_EXT});;'
                                              'All files (*)')
        if not path:
            return
        self.settings.setValue('mvpDir', os.path.dirname(path))
        self.load_movieplus(path, root)

    def load_movieplus(self, path, root=None):
        """Open one .mvp on the timeline, and say what came across.

        The project is left **untitled**: a .mvp is read, never written, so
        saving has to ask for a .movp rather than quietly overwrite 2016 work
        with this app's idea of it.
        """
        root = root or self.movieplus_root()
        if not root:
            return False
        extra = self.settings.value('mvpMediaRoots', []) or []
        if isinstance(extra, str):
            extra = [extra]
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            proj, report = import_movieplus(path, root, extra)
        except Exception as ex:
            QMessageBox.warning(self, 'Open MoviePlus project',
                                f"Couldn't open {os.path.basename(path)}.\n\n{ex}")
            return False
        finally:
            QApplication.restoreOverrideCursor()
        self.proj = proj; self.path = None; self.timeline.sel = None
        self._undo.clear(); self._redo.clear()
        self._clips_changed(); self._refresh_title()
        self.settings.setValue('serifRoot', root)
        _justapps_recent('movie', path)
        self.statusBar().showMessage(
            f"Opened {os.path.basename(path)} — {report['clips']} clip(s), "
            f"{len(report['missing'])} missing", 8000)
        QMessageBox.information(self, 'Open MoviePlus project', mvp_summary(report))
        return True

    def relink_missing(self):
        """Point at a folder and fill in whichever named gaps are inside it."""
        gaps = mvp_gaps(self.proj)
        if not gaps:
            QMessageBox.information(self, 'Relink missing media',
                                    'Nothing on this timeline is missing.')
            return
        names = len({c['missing'].get('name') for _t, c in gaps})
        QMessageBox.information(
            self, 'Relink missing media',
            f'{len(gaps)} clip(s) on this timeline are named gaps — {names} file(s) '
            'this app could not find.\n\nChoose the folder (or the whole drive) to '
            'look in. Everything inside it is searched, so pointing at the folder '
            'the clips were in is much quicker than pointing at the drive.')
        folder = QFileDialog.getExistingDirectory(
            self, 'Look for the missing media in…',
            self.settings.value('mvpMediaDir', os.path.expanduser('~')))
        if not folder:
            return
        self.settings.setValue('mvpMediaDir', folder)
        prog = QProgressDialog(f'Looking in {folder}…', 'Cancel', 0, 0, self)
        prog.setWindowTitle('Relink missing media'); prog.setMinimumDuration(0)
        prog.setWindowModality(Qt.WindowModal)

        def tick(seen):
            prog.setLabelText(f'Looked at {seen:,} file(s) in {folder}…')
            QApplication.processEvents()
            return not prog.wasCanceled()

        relinked, remaining = mvp_relink(self.proj, folder, tick)
        prog.close()
        if relinked:
            # Remember the folder: the next .mvp opened looks here first, so a
            # drive that has been pointed at once stops needing to be.
            roots = list(self.settings.value('mvpMediaRoots', []) or [])
            if isinstance(roots, str):
                roots = [roots]
            if folder not in roots:
                self.settings.setValue('mvpMediaRoots', roots + [folder])
            self._clips_changed(); self.push_undo()
        QMessageBox.information(
            self, 'Relink missing media',
            f'{relinked} clip(s) relinked.' +
            (f'\n\n{remaining} are still missing. '
             'They may be on another disk, or gone.' if remaining else
             '\n\nNothing is missing from this timeline now.'))

    def save_project(self):
        if not self.path:
            return self.save_project_as()
        self._write(self.path)

    def save_project_as(self):
        start = self.path or os.path.join(_just_dir('docs'), 'movie' + EXT)
        path, _ = QFileDialog.getSaveFileName(self, 'Save project', start,
                                              f'MOVIEeditor projects (*{EXT})')
        if not path:
            return
        if not path.endswith(EXT):
            path += EXT
        self.path = path; self._write(path)

    def _write(self, path):
        self.proj['version'] = VERSION
        try:
            with open(path, 'w') as fh:
                json.dump(self.proj, fh, indent=1)
            _justapps_recent('movie', path)
            self._refresh_title()
            self.statusBar().showMessage(f'Saved {path}', 4000)
        except Exception as e:
            QMessageBox.warning(self, 'Save failed', str(e))

    def _refresh_title(self):
        name = os.path.basename(self.path) if self.path else 'Untitled'
        self.setWindowTitle(f'{name} — {APP}')

    def _open_doc(self, path):
        if not os.path.isfile(path):
            QMessageBox.information(self, 'Not installed', 'The documentation was not installed with the app.')
            return
        if not open_external(path, is_file=True):
            QMessageBox.warning(self, APP,
                                "Couldn't open a viewer for the documentation.\n\n"
                                f"The file is:\n{path}")
            return
        self.statusBar().showMessage(f'Opened {os.path.basename(path)}.', 4000)

    def startup(self):
        """Show the suite-style Startup Assistant and apply its chosen action. Additive —
        replaces the old simple wizard; the main window stays usable if it is dismissed."""
        dlg = StartupAssistant(self); self.startup_dlg = dlg
        dlg.exec()
        if dlg.result_new is not None:
            w, h, fps = dlg.result_new
            self.new_project()
            self.proj['width'], self.proj['height'], self.proj['fps'] = w, h, fps
            self._clips_changed(); self._refresh_title()
        elif dlg.result_path:
            self._open_path(dlg.result_path)
        elif dlg.result_quickmovie:
            self.quickmovie_wizard()

    # Back-compat alias (older callers / tests may reference startup_wizard).
    startup_wizard = startup

    def about(self):
        QMessageBox.about(self, f'About {APP}',
                          f'<b>{APP}</b><br>Version {VERSION}<br><br>'
                          'A clean-room home-video editor inspired by Serif MoviePlus X6.<br>'
                          'Timeline editing, transitions, titles, picture-in-picture, chroma key '
                          'and MP4 export — rendered with ffmpeg.<br><br>'
                          'Part of the just a... CREATORsuite.')


def main():
    QApplication.setDesktopFileName('movie')
    app = QApplication(sys.argv)
    app.setApplicationName('MOVIEeditor'); app.setApplicationDisplayName(APP)
    app.setOrganizationName(ORG); app.setApplicationVersion(VERSION)
    app.setWindowIcon(QIcon.fromTheme('movie'))
    w = Main(); w.show()
    args = [a for a in sys.argv[1:] if not a.startswith('-')]
    if args and os.path.isfile(args[0]):
        p = args[0]
        if p.lower().endswith((EXT, MVP_EXT)):
            QTimer.singleShot(0, lambda: w._open_path(p))
        elif kind_for_path(p):
            QTimer.singleShot(0, lambda: w._add_media_paths([p]))
    elif w.settings.value('showStartup', True, type=bool) and '--no-startup' not in sys.argv:
        QTimer.singleShot(0, w.startup)
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
