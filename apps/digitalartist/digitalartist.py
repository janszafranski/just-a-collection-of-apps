#!/usr/bin/env python3
# just a... DIGITALartist — a natural-media painting studio modelled on ArtRage 6:
# a REAL paint engine (not a plain raster brush). Paint is a 3-D, lit, wet material
# sitting on a textured canvas — every layer tracks four coupled physical quantities:
#   colour (pigment RGB) + alpha (coverage) + wet (wetness) + height (impasto depth),
# over a shared, lit canvas grain. Dry media catch the canvas tooth; wet oil mixes
# wet-on-wet; thick paint builds height and catches the light; the palette knife
# smears existing paint; watercolour bleeds by diffusion.
#
# The painting sibling of just a... PAINTcanvas (raster) and just a... DRAW (vector),
# in the "just a..." CREATORsuite. Clean-room replica written from published docs.
# Single file, PySide6 (UI + compositing) + NumPy (the paint engine) + Pillow (IO).
import sys, os, math, json, base64, time, shutil, subprocess

try:
    from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QLabel, QColorDialog,
                                   QFileDialog, QMessageBox, QDialog, QVBoxLayout, QHBoxLayout,
                                   QPushButton, QComboBox, QSlider, QCheckBox, QFormLayout,
                                   QDialogButtonBox, QListWidget, QListWidgetItem, QFrame,
                                   QGroupBox, QToolButton, QGridLayout, QLineEdit, QSpinBox,
                                   QButtonGroup, QSizePolicy, QScrollArea, QStackedWidget,
                                   QStyle, QStyleOptionSlider)
    from PySide6.QtGui import (QImage, QPainter, QPen, QColor, QBrush, QPixmap, QAction, QIcon,
                               QKeySequence, QCursor, QFont, QPainterPath, QActionGroup,
                               QLinearGradient, QConicalGradient, QPolygonF, QTransform,
                               QPalette, QStandardItem, QStandardItemModel, QFontDatabase)
    from PySide6.QtCore import (Qt, QPoint, QPointF, QRect, QRectF, QSize, QSettings,
                                QObject, QTimer, QEvent, Signal)
except ImportError:
    sys.stderr.write("just a... DIGITALartist needs PySide6, NumPy and Pillow "
                     "(use your distro packages, not pip):\n"
                     "    sudo pacman -S --needed pyside6 python-numpy python-pillow\n")
    sys.exit(1)

try:
    import numpy as np
except ImportError:
    sys.stderr.write("just a... DIGITALartist needs NumPy:  sudo pacman -S --needed python-numpy\n")
    sys.exit(1)

try:
    from PIL import Image
except ImportError:
    sys.stderr.write("just a... DIGITALartist needs Pillow:  sudo pacman -S --needed python-pillow\n")
    sys.exit(1)

APP = "just a... DIGITALartist"
ORG = "justadigitalartist"
VERSION = "1.1-00"
NATIVE_EXT = ".ardigital"


# ===================================================================== shared plumbing
def open_external(target, is_file=False):
    """Open a URL or local file/folder in the user's default app.

    Qt's QDesktopServices.openUrl is broken on some Wayland desktops: it can
    return True and still open nothing, so even checking its result does not
    catch the failure (JAN-197). xdg-open honours the user's defaults and works
    there, so we use it first and fall back to Qt only if it isn't available.

    A local .html page is a *preview of a website*, so it must open in a web
    BROWSER — not whatever happens to be registered for .html files (which can
    be an office suite or a browser the desktop can't keep open). We launch the
    default web browser directly for HTML; everything else uses xdg-open.

    The body is kept in step with the copies in the other apps: every app here
    installs as one standalone .py (install.sh copies the single file), so there
    is no shared module to import it from (JAN-196).
    """
    is_html = is_file and str(target).lower().endswith(('.html', '.htm'))
    try:
        if is_html:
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


def _just_dir(kind):
    """The shared 'just a...' folder (kind='docs' → Documents, 'pics' → Pictures)."""
    base = os.path.expanduser('~/Documents' if kind == 'docs' else '~/Pictures')
    d = os.path.join(base, 'just a...')
    try: os.makedirs(d, exist_ok=True)
    except OSError: pass
    return d


def _justapps_recent(appkey, path):
    """Append to the shared recents log the CREATORsuite launcher reads."""
    try:
        d = os.path.expanduser('~/.local/share/justapps'); os.makedirs(d, exist_ok=True)
        f = os.path.join(d, 'recents.json')
        try:
            with open(f) as fh: data = json.load(fh)
        except Exception: data = []
        data = [e for e in data if isinstance(e, dict) and e.get('path') != path]
        data.insert(0, {'app': appkey, 'path': path, 't': int(time.time())})
        with open(f, 'w') as fh: json.dump(data[:50], fh)
    except Exception: pass


def q2pil(img):
    im = img.convertToFormat(QImage.Format_RGBA8888)
    return Image.frombytes('RGBA', (im.width(), im.height()), im.constBits().tobytes())


def pil2q(pil):
    if pil.mode != 'RGBA':
        pil = pil.convert('RGBA')
    data = pil.tobytes('raw', 'RGBA')
    return QImage(data, pil.width, pil.height, QImage.Format_RGBA8888).convertToFormat(QImage.Format_ARGB32).copy()


def arr_to_b64png(a):
    """Encode a float HxW (0..1) or HxWx3 (0..1) NumPy array to a base64 PNG string,
    so the native .ardigital container round-trips the colour/wet/height buffers."""
    import io
    a = np.clip(a, 0.0, 1.0)
    if a.ndim == 2:
        im = Image.fromarray((a * 255.0 + 0.5).astype('uint8'), 'L')
    else:
        im = Image.fromarray((a * 255.0 + 0.5).astype('uint8'), 'RGB')
    buf = io.BytesIO(); im.save(buf, 'PNG')
    return base64.b64encode(buf.getvalue()).decode('ascii')


def b64png_to_arr(s, channels=1):
    """Decode a base64 PNG (from arr_to_b64png) back to a float32 array in 0..1."""
    import io
    im = Image.open(io.BytesIO(base64.b64decode(s)))
    im = im.convert('RGB' if channels == 3 else 'L')
    return np.asarray(im).astype(np.float32) / 255.0


# ===================================================================== font grouping
# FontManager-style grouping, shared verbatim across the just a... CREATORsuite
# (classifier copied from PAGEdesigner). Used by the Text tool (Phase 2) and swatches.
FONT_CATEGORY_ORDER = ['Sans serif', 'Serif', 'Slab serif', 'Display',
                       'Script', 'Handwriting', 'Monospace']


def font_category(name):
    n = (name or '').lower()
    def has(*ks): return any(k in n for k in ks)
    if has('mono', 'consol', 'courier', ' code', 'inconsolata', 'jetbrains', 'source code'):
        return 'Monospace'
    if has('script', 'brush', 'pacifico', 'lobster', 'dancing', 'satisfy', 'allura',
           'great vibes', 'cursive', 'calligraph', 'vibes'):
        return 'Script'
    if has('hand', 'marker', 'permanent', 'indie', 'caveat', 'amatic', 'kalam'):
        return 'Handwriting'
    if has('slab', 'rockwell', 'zilla'):
        return 'Slab serif'
    if has('black', 'ultra', 'heavy', 'poster', 'display', 'anton', 'bungee', 'bangers',
           'bebas', 'oswald', 'teko', 'orbitron'):
        return 'Display'
    if has('serif', 'times', 'georgia', 'garamond', ' roman', 'playfair', 'merriweather',
           'lora', 'noto serif', 'baskerville', 'liberation serif'):
        return 'Serif'
    return 'Sans serif'


class GroupedFontCombo(QComboBox):
    """System-font combo grouped by broad style (shared CREATORsuite widget)."""
    def __init__(self, parent=None):
        super().__init__(parent)
        import collections
        fams = QFontDatabase.families()
        cats = collections.OrderedDict((c, []) for c in FONT_CATEGORY_ORDER)
        for f in fams:
            cats[font_category(f)].append(f)
        model = QStandardItemModel(self)
        for cat, items in cats.items():
            if not items:
                continue
            head = QStandardItem('— %s —' % cat)
            head.setFlags(Qt.NoItemFlags)
            f = head.font(); f.setBold(True); head.setFont(f)
            model.appendRow(head)
            for name in sorted(items):
                it = QStandardItem(name); model.appendRow(it)
        self.setModel(model)
        i = self.findText('Noto Sans')
        if i >= 0: self.setCurrentIndex(i)


# ===================================================================== colour blend modes
# The colour blend-mode family (ArtRage + Photoshop-standard). NumPy array compositor,
# adapted from paint.py's BLENDS/blend_arrays. Each takes base,top float HxWx3 in 0..1.
BLEND_MODES = ['Normal', 'Multiply', 'Screen', 'Overlay', 'Darken', 'Lighten',
               'Color Dodge', 'Color Burn', 'Soft Light', 'Hard Light',
               'Difference', 'Addition', 'Subtract']


def blend_arrays(base, top, mode):
    """Blend two float HxWx3 arrays (0..1) by a colour blend mode. Returns HxWx3."""
    b = base; t = top
    if mode == 'Normal':
        return t
    if mode == 'Multiply':
        return b * t
    if mode == 'Screen':
        return 1.0 - (1.0 - b) * (1.0 - t)
    if mode == 'Overlay':
        return np.where(b < 0.5, 2 * b * t, 1.0 - 2 * (1.0 - b) * (1.0 - t))
    if mode == 'Darken':
        return np.minimum(b, t)
    if mode == 'Lighten':
        return np.maximum(b, t)
    if mode == 'Color Dodge':
        return np.clip(b / np.clip(1.0 - t, 1e-4, 1.0), 0.0, 1.0)
    if mode == 'Color Burn':
        return 1.0 - np.clip((1.0 - b) / np.clip(t, 1e-4, 1.0), 0.0, 1.0)
    if mode == 'Soft Light':
        return np.where(t < 0.5, b - (1 - 2 * t) * b * (1 - b),
                        b + (2 * t - 1) * (np.where(b < 0.25,
                        ((16 * b - 12) * b + 4) * b, np.sqrt(np.clip(b, 0, 1))) - b))
    if mode == 'Hard Light':
        return np.where(t < 0.5, 2 * b * t, 1.0 - 2 * (1.0 - b) * (1.0 - t))
    if mode == 'Difference':
        return np.abs(b - t)
    if mode == 'Addition':
        return np.clip(b + t, 0.0, 1.0)
    if mode == 'Subtract':
        return np.clip(b - t, 0.0, 1.0)
    return t


# ===================================================================== engine helpers
def _value_noise(h, w, scale, seed=0):
    """A single octave of smooth value noise, bilinearly upsampled. 0..1 float HxW.
    Generated tileably so the canvas grain repeats without seams."""
    scale = max(2.0, float(scale))
    gh = int(math.ceil(h / scale)) + 2
    gw = int(math.ceil(w / scale)) + 2
    rng = np.random.default_rng(seed)
    grid = rng.random((gh, gw)).astype(np.float32)
    big = Image.fromarray((grid * 255).astype('uint8'), 'L').resize((w, h), Image.BILINEAR)
    return np.asarray(big).astype(np.float32) / 255.0


def _turbulence(h, w, scale, octaves=4, seed=0):
    """Fractal turbulence: sum several octaves of value noise. ~0..1 float HxW."""
    total = np.zeros((h, w), np.float32)
    amp = 1.0; amp_sum = 0.0; s = float(scale)
    for o in range(max(1, int(octaves))):
        total += _value_noise(h, w, s, seed=seed + o * 101) * amp
        amp_sum += amp; amp *= 0.5; s = max(2.0, s / 2.0)
    return total / max(1e-6, amp_sum)


def _surface_normals(height, scale=3.0):
    """Surface normals (nx,ny,nz) of a height field, from its gradient."""
    gy, gx = np.gradient(height.astype(np.float32))
    nx = -gx * scale; ny = -gy * scale; nz = np.ones_like(height)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    return nx / norm, ny / norm, nz / norm


def _light_vector(angle_deg, elevation_deg):
    """Unit light direction from a compass angle (0°=right, CCW) and an elevation."""
    a = math.radians(angle_deg); e = math.radians(elevation_deg)
    lx = math.cos(a) * math.cos(e); ly = -math.sin(a) * math.cos(e); lz = math.sin(e)
    n = math.sqrt(lx * lx + ly * ly + lz * lz) + 1e-9
    return lx / n, ly / n, lz / n


def _blur_float(a, radius):
    """Separable box-ish Gaussian blur of a float HxW array, via Pillow. radius in px."""
    if radius < 0.5:
        return a.copy()
    from PIL import ImageFilter
    lo, hi = float(a.min()), float(a.max())
    rng = (hi - lo) or 1.0
    norm = ((a - lo) / rng * 255.0).astype('uint8')
    im = Image.fromarray(norm, 'L').filter(ImageFilter.GaussianBlur(radius=float(radius)))
    return np.asarray(im).astype(np.float32) / 255.0 * rng + lo


def _blur_rgb(a, radius):
    """Gaussian blur of a float HxWx3 array in 0..1."""
    if radius < 0.5:
        return a.copy()
    from PIL import ImageFilter
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype('uint8'), 'RGB')
    im = im.filter(ImageFilter.GaussianBlur(radius=float(radius)))
    return np.asarray(im).astype(np.float32) / 255.0


def _bilinear_sample(buf, sx, sy):
    """Bilinearly sample a float HxW or HxWx3 buffer at float coords sx,sy (same shape
    as sx/sy grids). Clamped at the edges. Used by the palette-knife smear (§2.4)."""
    h, w = buf.shape[:2]
    sx = np.clip(sx, 0, w - 1.001); sy = np.clip(sy, 0, h - 1.001)
    x0 = np.floor(sx).astype(np.int32); y0 = np.floor(sy).astype(np.int32)
    x1 = x0 + 1; y1 = y0 + 1
    fx = (sx - x0); fy = (sy - y0)
    if buf.ndim == 3:
        fx = fx[..., None]; fy = fy[..., None]
    v00 = buf[y0, x0]; v10 = buf[y0, x1]; v01 = buf[y1, x0]; v11 = buf[y1, x1]
    top = v00 * (1 - fx) + v10 * fx
    bot = v01 * (1 - fx) + v11 * fx
    return top * (1 - fy) + bot * fy


def dab_mask(r, h, w, cx, cy, hardness):
    """Return (region-slice, soft radial falloff mask m in 0..1) for a dab of radius r
    centred at (cx,cy) on an HxW canvas, limited to the dab's bounding box. `hardness`
    0..1 sets how sharp the edge is (0 = very soft airbrush, 1 = near-solid)."""
    r = max(1.0, float(r))
    y0 = max(0, int(cy - r)); y1 = min(h, int(cy + r) + 1)
    x0 = max(0, int(cx - r)); x1 = min(w, int(cx + r) + 1)
    if y0 >= y1 or x0 >= x1:
        return None, None
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / r
    # cosine falloff, then a hardness-driven power/plateau
    m = np.clip(0.5 + 0.5 * np.cos(np.pi * np.clip(d, 0.0, 1.0)), 0.0, 1.0)
    inner = 0.15 + 0.8 * float(hardness)
    m = np.clip((m - (1 - inner)) / max(1e-3, inner), 0.0, 1.0)
    m = m * (d <= 1.0)
    return (slice(y0, y1), slice(x0, x1)), m.astype(np.float32)


# ===================================================================== the paint layer
class PaintLayer:
    """Four coupled NumPy float32 buffers = ArtRage's physical paint model.
        color  HxWx3  pigment RGB (0..1)      — the visible colour
        alpha  HxW    coverage (0..1)         — how much paint is here
        wet    HxW    wetness (0..1)          — 1 fresh, 0 dry (Insta-Dry / drying zero it)
        height HxW    impasto depth (0..1+)   — accumulates with thick media, lit at render
    plus a lazily-filled wet_color (the pigment currently in suspension on the wet film)."""
    def __init__(self, h, w, name='Layer'):
        self.h = h; self.w = w
        self.color = np.ones((h, w, 3), np.float32)
        self.alpha = np.zeros((h, w), np.float32)
        self.wet = np.zeros((h, w), np.float32)
        self.height = np.zeros((h, w), np.float32)
        self.name = name
        self.visible = True
        self.opacity = 1.0
        self.blend = 'Normal'

    def clear(self):
        self.color[:] = 1.0; self.alpha[:] = 0.0; self.wet[:] = 0.0; self.height[:] = 0.0

    def dry(self):
        """Dry the whole layer (end-of-session / Insta-Dry): wetness → 0."""
        self.wet[:] = 0.0

    # ---- native-format serialization (round-trips all four buffers) ----
    def to_dict(self):
        # height can exceed 1.0 (impasto accumulates); store a scale so the 8-bit PNG
        # round-trips the full relief rather than clipping it.
        hmax = float(self.height.max()) or 1.0
        return dict(name=self.name, visible=self.visible, opacity=self.opacity, blend=self.blend,
                    height_scale=hmax,
                    color=arr_to_b64png(self.color), alpha=arr_to_b64png(self.alpha),
                    wet=arr_to_b64png(self.wet),
                    height=arr_to_b64png(self.height / hmax))

    @classmethod
    def from_dict(cls, d, h, w):
        ly = cls(h, w, d.get('name', 'Layer'))
        ly.visible = bool(d.get('visible', True))
        ly.opacity = float(d.get('opacity', 1.0))
        ly.blend = d.get('blend', 'Normal')
        try:
            ly.color = b64png_to_arr(d['color'], 3)
            ly.alpha = b64png_to_arr(d['alpha'], 1)
            ly.wet = b64png_to_arr(d['wet'], 1)
            ly.height = b64png_to_arr(d['height'], 1) * float(d.get('height_scale', 1.0))
        except Exception:
            pass
        return ly


# ===================================================================== the document / engine
class Document(QObject):
    """Holds the layer stack + the SHARED canvas grain and lighting. All the paint
    operations (grain-modulated deposit, wet-on-wet mixing, impasto, knife smear,
    watercolour bleed) and the lit composite live here — this is the paint engine."""
    changed = Signal()

    def __init__(self, w=1000, h=700, ppi=72):
        super().__init__()
        self.w = int(w); self.h = int(h); self.ppi = ppi
        # shared canvas grain: a tileable height field (the paper/canvas tooth)
        self.grain = _turbulence(self.h, self.w, scale=7.0, octaves=4, seed=4242)
        self.grain = (self.grain - self.grain.min()) / (float(np.ptp(self.grain)) or 1.0)
        self.grain_depth = 0.55           # how strongly grain breaks up dry media
        self.light_angle = 135.0          # compass degrees
        self.light_elev = 45.0
        self.light_intensity = 1.0
        self.layers = [PaintLayer(self.h, self.w, 'Layer 1')]
        self.active = 0
        # the running "colour on the brush" (wet-on-wet carry) — reset by Auto Clean
        self.carry = None

    @property
    def layer(self):
        return self.layers[self.active]

    def new_layer(self, name=None):
        n = name or ('Layer %d' % (len(self.layers) + 1))
        ly = PaintLayer(self.h, self.w, n)
        self.layers.insert(self.active + 1, ly)
        self.active += 1
        return ly

    def delete_layer(self, i):
        if len(self.layers) <= 1:
            return
        del self.layers[i]
        self.active = max(0, min(self.active, len(self.layers) - 1))

    def move_layer(self, i, j):
        if 0 <= i < len(self.layers) and 0 <= j < len(self.layers):
            self.layers.insert(j, self.layers.pop(i))
            self.active = j

    # ---------------------------------------------------------------- stroke primitives
    def begin_stroke(self, auto_clean=True):
        """Start a stroke: a fresh (empty) brush unless Auto Clean is off (keep carry)."""
        if auto_clean or self.carry is None:
            self.carry = None

    # ---- dry-media deposit (Pencil / Pastel / Felt) : grain catches the tooth ----
    def deposit_dry(self, ly, cx, cy, r, hardness, color, pressure, grain_catch,
                    softness=0.0, height_amt=0.0):
        """Grain-modulated deposit (§2.1). At low pressure only grain HIGH-points
        receive pigment (dry-brush / pencil skip); at high pressure the area fills."""
        reg, m = dab_mask(r, self.h, self.w, cx, cy, hardness)
        if reg is None:
            return None
        g = self.grain[reg]
        # tooth gate: pixels where grain exceeds a pressure-set threshold get paint.
        # grain_catch 0 = ignore grain (smooth), 1 = strongly broken by tooth.
        thresh = (1.0 - pressure) * grain_catch
        gate = np.clip((g - thresh) / max(1e-3, (1.0 - thresh)), 0.0, 1.0)
        gate = 1.0 - grain_catch + grain_catch * gate
        # softness spreads/darkens (6B lead): soften the mask edge a touch
        dep = np.clip(m * gate * pressure * (0.55 + 0.45 * (1 - softness)), 0.0, 1.0)
        col = np.asarray(color, np.float32)
        a = ly.alpha[reg]
        new_a = a + (1 - a) * dep
        # pigment blends onto existing by how much we just laid down
        w = np.clip(dep, 0, 1)[..., None]
        ly.color[reg] = ly.color[reg] * (1 - w) + col * w
        ly.alpha[reg] = new_a
        if height_amt > 0:
            ly.height[reg] += dep * height_amt
        return reg

    # ---- wet oil deposit (the signature wet-on-wet mixing, §2.2) ----
    def deposit_oil(self, ly, cx, cy, r, hardness, color, pressure, loading, thinners,
                    insta_dry, thickness, pickup=0.5):
        """Wet-on-wet colour mixing. The brush deposits its colour AND picks up wet
        surface colour, carrying a running 'colour on the brush'. With Insta-Dry OFF
        the new stroke remixes with the still-wet pigment underneath (yellow+blue →
        a muddied green in linear RGB). Insta-Dry ON treats everything as dry (stack)."""
        reg, m = dab_mask(r, self.h, self.w, cx, cy, hardness)
        if reg is None:
            return None
        my = np.asarray(color, np.float32)
        if self.carry is None:
            self.carry = my.copy()
        surf = ly.color[reg]                # pigment currently on the canvas
        wet_here = ly.wet[reg] * ly.alpha[reg]   # how wet & painted each pixel is
        # read the wet colour under the dab (only pickupable where already wet & painted)
        if not insta_dry:
            wmask = m * wet_here
            s = float(wmask.sum())
            if s > 1e-4:
                picked = (surf * wmask[..., None]).reshape(-1, 3).sum(0) / s
                # the brush remembers what it dragged through
                self.carry = self.carry * (1 - pickup) + picked * pickup
        # brush colour = fresh paint (Loading) vs carried mix (1-Loading)
        brush_col = loading * my + (1 - loading) * self.carry
        # deposit strength: loading-limited, thinned down by Thinners
        strength = pressure * (0.4 + 0.6 * loading)
        mix = np.clip(m * (1 - 0.7 * thinners) * strength, 0.0, 1.0)[..., None]
        # WET-ON-WET: where the surface is still wet the fresh brush colour does NOT
        # fully cover — it mixes with the wet pigment underneath (blue dragged through
        # wet yellow pulls the transition toward green). Insta-Dry OFF lets this happen;
        # ON stacks opaquely (blue stays blue). The wetter the surface, the more it mixes.
        if not insta_dry:
            wet_blend = (0.85 * wet_here)[..., None]
        else:
            wet_blend = 0.0
        applied = brush_col * (1 - wet_blend) + surf * wet_blend
        ly.color[reg] = surf * (1 - mix) + applied * mix
        ly.alpha[reg] = np.maximum(ly.alpha[reg], (m * strength))
        if insta_dry:
            ly.wet[reg] = 0.0
        else:
            ly.wet[reg] = np.maximum(ly.wet[reg], m)       # mark freshly wet
        # thick oil builds height (impasto, §2.3)
        if thickness > 0:
            ly.height[reg] += np.clip(m * strength, 0, 1) * thickness
        return reg

    # ---- palette-knife smear (displacement / pickup, §2.4) ----
    def smear_knife(self, ly, cx, cy, r, hardness, dxdy, smudge):
        """Move existing paint along the stroke rather than adding new paint: sample
        the layer one step 'back' along the drag and blend it forward under the dab
        mask — smears colour, alpha AND height. If there's nothing to smear, no-op."""
        reg, m = dab_mask(r, self.h, self.w, cx, cy, hardness)
        if reg is None:
            return None
        ys, xs = reg
        h, w = self.h, self.w
        yy, xx = np.mgrid[ys, xs].astype(np.float32)
        dx, dy = dxdy
        # sample source behind the drag; strength of pull = mask * smudge. Scale the
        # per-dab step up so each dab actually transports paint a visible distance
        # (otherwise a 1-px interpolation step barely moves anything).
        back = 3.0 + r * 0.25
        mag = math.hypot(dx, dy) or 1.0
        sx = xx - dx / mag * back; sy = yy - dy / mag * back
        pull = np.clip(m * smudge, 0.0, 1.0)
        pw = pull[..., None]
        src_c = _bilinear_sample(ly.color, sx, sy)
        src_a = _bilinear_sample(ly.alpha, sx, sy)
        src_h = _bilinear_sample(ly.height, sx, sy)
        src_w = _bilinear_sample(ly.wet, sx, sy)
        ly.color[reg] = ly.color[reg] * (1 - pw) + src_c * pw
        ly.alpha[reg] = ly.alpha[reg] * (1 - pull) + src_a * pull
        ly.height[reg] = ly.height[reg] * (1 - pull) + src_h * pull
        ly.wet[reg] = np.maximum(ly.wet[reg] * (1 - pull) + src_w * pull, m * 0.3)
        return reg

    # ---- eraser (lifts colour + alpha + height toward bare canvas) ----
    def erase(self, ly, cx, cy, r, hardness, pressure, opacity):
        reg, m = dab_mask(r, self.h, self.w, cx, cy, hardness)
        if reg is None:
            return None
        lift = np.clip(m * pressure * opacity, 0.0, 1.0)
        ly.alpha[reg] *= (1 - lift)
        ly.height[reg] *= (1 - lift)
        ly.wet[reg] *= (1 - lift)
        # fade colour back toward white as coverage goes
        kw = lift[..., None]
        ly.color[reg] = ly.color[reg] * (1 - kw) + 1.0 * kw
        return reg

    # ---- watercolour deposit (soft wet deposit; bleed happens at stroke end) ----
    def deposit_watercolour(self, ly, cx, cy, r, hardness, color, pressure, thinners,
                            loading, paper_wet):
        reg, m = dab_mask(r, self.h, self.w, cx, cy, hardness)
        if reg is None:
            return None
        col = np.asarray(color, np.float32)
        strength = pressure * (0.3 + 0.7 * loading) * (1 - 0.6 * thinners)
        dep = np.clip(m * strength, 0.0, 1.0)
        w = dep[..., None]
        ly.color[reg] = ly.color[reg] * (1 - w) + col * w
        ly.alpha[reg] = np.maximum(ly.alpha[reg], dep)
        # wet film: Paper Wet starts a wider, wetter region (so it bleeds further)
        wet_amt = m * (0.5 + 0.5 * paper_wet)
        ly.wet[reg] = np.maximum(ly.wet[reg], wet_amt)
        return reg

    def watercolour_bleed(self, ly, bleed_rate=0.6, iters=6, dry_rate=0.82, region=None):
        """Iterative diffusion on the wet film (§2.5) — approximates wet-into-wet
        spreading and soft feathered edges. Bounded iterations so it stays interactive;
        NOT a fluid sim. Run at stroke end over the stroke's bounding box."""
        if region is None:
            region = (slice(0, self.h), slice(0, self.w))
        ys, xs = region
        c = ly.color[ys, xs].copy()
        a = ly.alpha[ys, xs].copy()
        wet = ly.wet[ys, xs].copy()
        if wet.max() < 1e-3:
            return
        for _ in range(int(iters)):
            wm = wet[..., None]
            flow_c = _blur_rgb(c * wm, 2.0) - c * wm
            c = np.clip(c + bleed_rate * flow_c, 0.0, 1.0)
            flow_a = _blur_float(a * wet, 2.0) - a * wet
            a = np.clip(a + bleed_rate * flow_a, 0.0, 1.0)
            wet *= dry_rate
        ly.color[ys, xs] = c
        ly.alpha[ys, xs] = a
        ly.wet[ys, xs] = wet

    # ---------------------------------------------------------------- the lit composite
    def shade_field(self, height):
        """shade = light the grain + the paint height together (§2.5/2.6). Returns an
        HxW float multiplier (~0..1.3): ambient + diffuse Lambert + a little specular,
        so the canvas tooth AND thick-paint relief catch the adjustable light."""
        # combine canvas tooth and paint height into one relief
        relief = self.grain * self.grain_depth + height * 2.2
        nx, ny, nz = _surface_normals(relief, scale=3.0)
        lx, ly, lz = _light_vector(self.light_angle, self.light_elev)
        ndotl = np.clip(nx * lx + ny * ly + nz * lz, 0.0, 1.0)
        amb = 0.72
        diff = 0.5 * self.light_intensity
        shade = amb + diff * ndotl
        # specular glint on steep paint ridges
        spec = np.clip(ndotl, 0, 1) ** 24 * 0.35 * self.light_intensity
        shade = shade + spec * np.clip(height * 3, 0, 1)
        return shade.astype(np.float32)

    def composite(self):
        """Render the whole painting to an HxWx3 uint8 array: for each visible layer,
        light its (grain+height) → tint by colour → premultiply by alpha*opacity →
        blend onto the accumulator with its colour blend mode."""
        # start on a lit paper-white canvas (the bare grain shows through)
        base_shade = self.shade_field(np.zeros((self.h, self.w), np.float32))
        out = np.ones((self.h, self.w, 3), np.float32) * base_shade[..., None]
        out = np.clip(out, 0, 1)
        for ly in self.layers:
            if not ly.visible or ly.opacity <= 0:
                continue
            shade = self.shade_field(ly.height)
            lit = np.clip(ly.color * shade[..., None], 0.0, 1.0)
            a = (ly.alpha * ly.opacity)[..., None]
            blended = blend_arrays(out, lit, ly.blend)
            out = out * (1 - a) + blended * a
        return (np.clip(out, 0, 1) * 255 + 0.5).astype('uint8')

    def composite_qimage(self):
        arr = self.composite()
        h, w = arr.shape[:2]
        buf = np.ascontiguousarray(arr)
        img = QImage(buf.data, w, h, 3 * w, QImage.Format_RGB888)
        return img.copy()

    # ---------------------------------------------------------------- save / load
    def to_project(self):
        return dict(app='digitalartist', version=VERSION, w=self.w, h=self.h, ppi=self.ppi,
                    light_angle=self.light_angle, light_elev=self.light_elev,
                    light_intensity=self.light_intensity, grain_depth=self.grain_depth,
                    grain=arr_to_b64png(self.grain), active=self.active,
                    layers=[ly.to_dict() for ly in self.layers])

    @classmethod
    def from_project(cls, d):
        doc = cls(d.get('w', 1000), d.get('h', 700), d.get('ppi', 72))
        doc.light_angle = d.get('light_angle', 135.0)
        doc.light_elev = d.get('light_elev', 45.0)
        doc.light_intensity = d.get('light_intensity', 1.0)
        doc.grain_depth = d.get('grain_depth', 0.55)
        try:
            doc.grain = b64png_to_arr(d['grain'], 1)
        except Exception:
            pass
        doc.layers = [PaintLayer.from_dict(ld, doc.h, doc.w) for ld in d.get('layers', [])]
        if not doc.layers:
            doc.layers = [PaintLayer(doc.h, doc.w, 'Layer 1')]
        doc.active = min(d.get('active', 0), len(doc.layers) - 1)
        return doc


# ===================================================================== tool definitions
# Each tool = a medium id + its real ArtRage sliders (spec §1). The Tool-Settings strip
# shows these; the canvas dispatches each dab to the matching Document.deposit_* method.
TOOLS = [
    dict(id='pencil', name='Pencil', glyph='✏', size=10,
         params=[('Softness', 0.3), ('Grain', 0.8), ('Tilt', 0.0)]),
    dict(id='oil', name='Oil Brush', glyph='🖌', size=28,
         params=[('Loading', 0.8), ('Thinners', 0.1), ('Thickness', 0.5),
                 ('Insta-Dry', 0.0), ('Auto Clean', 1.0)]),
    dict(id='watercolour', name='Watercolor', glyph='💧', size=34,
         params=[('Thinners', 0.4), ('Loading', 0.7), ('Color Bleed', 0.6),
                 ('Paper Wet', 1.0), ('Insta-Dry', 0.0)]),
    dict(id='knife', name='Palette Knife', glyph='🔪', size=30,
         params=[('Smudge', 0.8)]),
    dict(id='airbrush', name='Airbrush', glyph='💨', size=40,
         params=[('Opacity', 0.5), ('Hardness', 0.15)]),
    dict(id='eraser', name='Eraser', glyph='🧽', size=28,
         params=[('Softness', 0.4), ('Opacity', 1.0)]),
]
TOOL_BY_ID = {t['id']: t for t in TOOLS}


# ===================================================================== colour picker
def hls_to_rgb(h, l, s):
    import colorsys
    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0, min(1, l)), max(0, min(1, s)))
    return (r, g, b)


def rgb_to_hls(r, g, b):
    import colorsys
    return colorsys.rgb_to_hls(r, g, b)


class HLSPicker(QWidget):
    """The Natural H / L / S picker: an outer HUE arc ring + a large inner square where
    Luminance runs left→right and Saturation top→bottom (ArtRage's default LS/H mode)."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(190, 190)
        self.h = 0.0; self.l = 0.5; self.s = 0.9
        self._drag = None

    def set_hls(self, h, l, s):
        self.h, self.l, self.s = h, l, s
        self.update()

    def set_rgb(self, r, g, b):
        self.h, self.l, self.s = rgb_to_hls(r, g, b)
        self.update()

    def rgb(self):
        return hls_to_rgb(self.h, self.l, self.s)

    def _geom(self):
        w = self.width(); cx = w / 2; cy = w / 2
        ro = w / 2 - 4; ri = ro - 20
        sq = ri * 0.96 / math.sqrt(2)
        return cx, cy, ro, ri, sq

    def paintEvent(self, ev):
        cx, cy, ro, ri, sq = self._geom()
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        # hue ring
        grad = QConicalGradient(cx, cy, 0)
        for i in range(0, 361, 30):
            r, g, b = hls_to_rgb(i / 360.0, 0.5, 1.0)
            grad.setColorAt(i / 360.0, QColor.fromRgbF(r, g, b))
        p.setBrush(QBrush(grad)); p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(cx, cy), ro, ro)
        p.setBrush(self.palette().window())
        p.drawEllipse(QPointF(cx, cy), ri, ri)
        # hue marker
        ang = self.h * 2 * math.pi
        mx = cx + math.cos(ang) * (ro - 10); my = cy - math.sin(ang) * (ro - 10)
        p.setPen(QPen(Qt.white, 2)); p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(mx, my), 5, 5)
        # inner LS square at the current hue
        img = QImage(64, 64, QImage.Format_RGB32)
        for yy in range(64):
            sv = yy / 63.0
            for xx in range(64):
                lv = xx / 63.0
                r, g, b = hls_to_rgb(self.h, lv, sv)
                img.setPixelColor(xx, yy, QColor.fromRgbF(r, g, b))
        p.drawImage(QRectF(cx - sq, cy - sq, sq * 2, sq * 2), img)
        p.setPen(QPen(Qt.black, 1)); p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(cx - sq, cy - sq, sq * 2, sq * 2))
        # LS marker
        px = cx - sq + self.l * sq * 2; py = cy - sq + self.s * sq * 2
        p.setPen(QPen(Qt.white, 2)); p.drawEllipse(QPointF(px, py), 5, 5)
        p.setPen(QPen(Qt.black, 1)); p.drawEllipse(QPointF(px, py), 6, 6)
        p.end()

    def mousePressEvent(self, ev):
        self._hit(ev.position());

    def mouseMoveEvent(self, ev):
        if ev.buttons():
            self._hit(ev.position())

    def _hit(self, pos):
        cx, cy, ro, ri, sq = self._geom()
        dx = pos.x() - cx; dy = pos.y() - cy
        dist = math.hypot(dx, dy)
        if self._drag == 'ring' or (self._drag is None and dist > ri):
            self._drag = 'ring'
            self.h = (math.atan2(-dy, dx) / (2 * math.pi)) % 1.0
        else:
            self._drag = 'sq'
            self.l = max(0, min(1, (pos.x() - (cx - sq)) / (sq * 2)))
            self.s = max(0, min(1, (pos.y() - (cy - sq)) / (sq * 2)))
        self.update(); self.changed.emit()

    def mouseReleaseEvent(self, ev):
        self._drag = None


# ===================================================================== pod widgets
class Pod(QFrame):
    """A dark 'Lights Out' pod panel (ArtRage-style floating control group)."""
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setObjectName('pod')
        self.setFrameShape(QFrame.StyledPanel)
        lay = QVBoxLayout(self); lay.setContentsMargins(8, 6, 8, 8); lay.setSpacing(5)
        hdr = QLabel(title); hdr.setObjectName('podhdr')
        lay.addWidget(hdr)
        self.body = QVBoxLayout(); self.body.setSpacing(4)
        lay.addLayout(self.body)


class LabeledSlider(QWidget):
    """A compact labelled 0..100 slider with a live value readout (Tool Settings strip)."""
    changed = Signal(float)

    def __init__(self, label, value=0.5, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(6)
        self.lab = QLabel(label); self.lab.setFixedWidth(74)
        self.sld = QSlider(Qt.Horizontal); self.sld.setRange(0, 100)
        self.sld.setValue(int(value * 100))
        self.val = QLabel('%d%%' % int(value * 100)); self.val.setFixedWidth(34)
        lay.addWidget(self.lab); lay.addWidget(self.sld, 1); lay.addWidget(self.val)
        self.sld.valueChanged.connect(self._on)

    def _on(self, v):
        self.val.setText('%d%%' % v); self.changed.emit(v / 100.0)

    def value(self):
        return self.sld.value() / 100.0

    def set_value(self, f):
        self.sld.setValue(int(f * 100))


# ===================================================================== the canvas widget
class Canvas(QWidget):
    """The painting surface: pans/zooms, dispatches pointer strokes to the engine,
    and blits the lit composite. Alt-click = eyedropper."""
    def __init__(self, doc, main):
        super().__init__()
        self.doc = doc; self.main = main
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.zoom = 1.0
        self.pan = QPointF(0, 0)
        self.flip_h = False; self.flip_v = False
        self._painting = False
        self._panning = False
        self._last = None
        self._pan_start = None
        self._dirty = None      # accumulated stroke bbox for watercolour bleed
        self._cache = None
        self.refresh_cache()

    def refresh_cache(self):
        self._cache = self.doc.composite_qimage()
        self.update()

    # ---- coordinate transforms ----
    def _img_rect(self):
        w = self.doc.w * self.zoom; h = self.doc.h * self.zoom
        x = (self.width() - w) / 2 + self.pan.x()
        y = (self.height() - h) / 2 + self.pan.y()
        return QRectF(x, y, w, h)

    def _to_image(self, pos):
        r = self._img_rect()
        ix = (pos.x() - r.x()) / self.zoom
        iy = (pos.y() - r.y()) / self.zoom
        if self.flip_h: ix = self.doc.w - ix
        if self.flip_v: iy = self.doc.h - iy
        return ix, iy

    def paintEvent(self, ev):
        p = QPainter(self)
        # The desk around the canvas: chrome, so the desktop's own grey
        # rather than a fixed #1a1c1f. The canvas itself is below and is
        # whatever colour the painting says it is.
        p.fillRect(self.rect(), self.palette().window().color().darker(112))
        r = self._img_rect()
        p.save()
        if self.flip_h or self.flip_v:
            p.translate(r.center())
            p.scale(-1 if self.flip_h else 1, -1 if self.flip_v else 1)
            p.translate(-r.center())
        p.drawImage(r, self._cache)
        p.restore()
        p.setPen(QPen(self.palette().shadow().color(), 1)); p.setBrush(Qt.NoBrush)
        p.drawRect(r)
        p.end()

    # ---- pointer → stroke ----
    def mousePressEvent(self, ev):
        if ev.button() == Qt.MiddleButton or (ev.button() == Qt.LeftButton and
                                               ev.modifiers() & Qt.ShiftModifier):
            self._panning = True; self._pan_start = (ev.position(), QPointF(self.pan))
            return
        ix, iy = self._to_image(ev.position())
        if ev.modifiers() & Qt.AltModifier:
            self.main.eyedrop(ix, iy); return
        if ev.button() == Qt.LeftButton:
            self.main.push_undo()
            self.doc.begin_stroke(auto_clean=self.main.tool_param('Auto Clean', 1.0) > 0.5)
            self._painting = True
            self._last = (ix, iy)
            self._dirty = None
            self._stamp(ix, iy, ix, iy)
            self.refresh_cache()

    def mouseMoveEvent(self, ev):
        if self._panning:
            start, p0 = self._pan_start
            self.pan = p0 + (ev.position() - start)
            self.update(); return
        if self._painting:
            ix, iy = self._to_image(ev.position())
            lx, ly = self._last
            self._stamp(lx, ly, ix, iy)
            self._last = (ix, iy)
            self.refresh_cache()

    def mouseReleaseEvent(self, ev):
        if self._panning:
            self._panning = False; return
        if self._painting:
            self._painting = False
            self._finish_stroke()
            self.refresh_cache()

    def wheelEvent(self, ev):
        f = 1.0015 ** ev.angleDelta().y()
        self.zoom = max(0.1, min(16.0, self.zoom * f))
        self.update()

    def _merge_dirty(self, reg):
        if reg is None:
            return
        ys, xs = reg
        box = (ys.start, ys.stop, xs.start, xs.stop)
        if self._dirty is None:
            self._dirty = box
        else:
            a, b, c, d = self._dirty
            self._dirty = (min(a, box[0]), max(b, box[1]), min(c, box[2]), max(d, box[3]))

    def _stamp(self, x0, y0, x1, y1):
        """Subdivide the segment into dabs (~size*0.25 spacing) and stamp each — the
        region-limited dab-interpolation loop. Dispatch per medium to the engine."""
        doc = self.doc; ly = doc.layer
        tool = self.main.tool
        size = self.main.size
        r = max(1.0, size / 2.0)
        spacing = max(1.0, r * 0.35)
        dist = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(dist / spacing))
        col = self.main.color_rgb()
        press = self.main.pressure
        P = self.main.tool_param
        for i in range(n + 1):
            t = i / n if n else 0
            cx = x0 + (x1 - x0) * t; cy = y0 + (y1 - y0) * t
            reg = None
            if tool == 'pencil':
                reg = doc.deposit_dry(ly, cx, cy, r, 0.85, col, press,
                                      grain_catch=P('Grain', 0.8), softness=P('Softness', 0.3))
            elif tool == 'airbrush':
                reg = doc.deposit_dry(ly, cx, cy, r, P('Hardness', 0.15), col,
                                      press * P('Opacity', 0.5) * 0.4, grain_catch=0.0)
            elif tool == 'oil':
                reg = doc.deposit_oil(ly, cx, cy, r, 0.8, col, press,
                                      loading=P('Loading', 0.8), thinners=P('Thinners', 0.1),
                                      insta_dry=P('Insta-Dry', 0.0) > 0.5,
                                      thickness=P('Thickness', 0.5) * 0.12)
            elif tool == 'watercolour':
                reg = doc.deposit_watercolour(ly, cx, cy, r, 0.7, col, press,
                                              thinners=P('Thinners', 0.4), loading=P('Loading', 0.7),
                                              paper_wet=P('Paper Wet', 1.0))
            elif tool == 'knife':
                dx = (x1 - x0) / max(1, n); dy = (y1 - y0) / max(1, n)
                dmag = math.hypot(dx, dy)
                if dmag > 0.01:
                    reg = doc.smear_knife(ly, cx, cy, r, 0.9, (dx, dy), P('Smudge', 0.8))
            elif tool == 'eraser':
                reg = doc.erase(ly, cx, cy, r, 1 - P('Softness', 0.4), press, P('Opacity', 1.0))
            self._merge_dirty(reg)

    def _finish_stroke(self):
        """At stroke end: watercolour runs its bounded bleed over the stroke bbox."""
        tool = self.main.tool
        if tool == 'watercolour' and self._dirty is not None:
            P = self.main.tool_param
            if P('Insta-Dry', 0.0) <= 0.5:
                a, b, c, d = self._dirty
                pad = 18
                reg = (slice(max(0, a - pad), min(self.doc.h, b + pad)),
                       slice(max(0, c - pad), min(self.doc.w, d + pad)))
                self.doc.watercolour_bleed(self.doc.layer, bleed_rate=P('Color Bleed', 0.6),
                                           iters=6, region=reg)
            else:
                self.doc.layer.dry()


# ===================================================================== main window
# The app's chrome, in the desktop's own colours.
#
# This was a hand-written dark skin — #24262b panels, #d7dadf text — which is
# a theme of its own and not the one the desktop is wearing. Every colour is a
# palette() reference now, so the pods, menus and fields are whatever the
# session says they are, and they follow a theme *change* rather than being
# right until the next one (Jan, 3 Dec). The shape of the sheet is unchanged:
# the same selectors and the same geometry, only the colours moved.
#
# The canvas is deliberately not in here. A painting is painted on paper, and
# the paper is the colour the painting says it is, not the colour the desktop
# happens to be.
THEME_QSS = """
QMainWindow, QWidget { background:palette(window); color:palette(window-text); }
#pod { background:palette(window); border:1px solid palette(mid); border-radius:9px; }
#podhdr { color:palette(placeholder-text); font-weight:bold; font-size:11px; padding-bottom:2px; }
QLabel { color:palette(window-text); font-size:11px; }
QPushButton, QToolButton { background:palette(button); border:1px solid palette(mid);
                           border-radius:5px; padding:4px 8px; color:palette(button-text); }
QPushButton:hover, QToolButton:hover { background:palette(midlight); }
QToolButton:checked { background:palette(highlight); color:palette(highlighted-text);
                      border-color:palette(dark); }
QComboBox, QLineEdit, QSpinBox { background:palette(base); border:1px solid palette(mid);
                                 border-radius:4px; padding:2px 5px; color:palette(text); }
QListWidget { background:palette(base); border:1px solid palette(mid); color:palette(text); }
QSlider::groove:horizontal { height:4px; background:palette(mid); border-radius:2px; }
QSlider::handle:horizontal { background:palette(highlight); width:12px; margin:-5px 0;
                             border-radius:6px; }
QMenuBar { background:palette(window); }
QMenuBar::item:selected { background:palette(highlight); color:palette(highlighted-text); }
QMenu { background:palette(window); border:1px solid palette(mid); }
QMenu::item:selected { background:palette(highlight); color:palette(highlighted-text); }
"""


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings(ORG, 'DIGITALartist')
        self.setWindowTitle(APP)
        self.resize(1280, 820)
        self.setStyleSheet(THEME_QSS)
        self.doc = Document(1000, 700)
        self.tool = 'oil'
        self.size = 28
        self.pressure = 0.85
        self.path = None
        self.undo_stack = []
        self.redo_stack = []
        self._tool_sliders = {}

        self.canvas = Canvas(self.doc, self)
        self.setCentralWidget(self.canvas)

        self._build_menu()
        self._build_tools_pod()
        self._build_colour_pod()
        self._build_layers_pod()
        self._reposition_pods()
        self.select_tool('oil')

    # ---------------------------------------------------------------- menu
    def _build_menu(self):
        m = self.menuBar()
        fm = m.addMenu('&File')
        fm.addAction('&New…', self.new_doc, QKeySequence.New)
        fm.addAction('&Open…', self.open_file, QKeySequence.Open)
        fm.addAction('&Save', self.save_file, QKeySequence.Save)
        fm.addAction('Save &As…', lambda: self.save_file(True), QKeySequence.SaveAs)
        fm.addSeparator()
        fm.addAction('&Export Image (PNG/JPG)…', self.export_image)
        fm.addSeparator()
        fm.addAction('&Quit', self.close, QKeySequence.Quit)
        em = m.addMenu('&Edit')
        em.addAction('&Undo', self.undo, QKeySequence.Undo)
        em.addAction('&Redo', self.redo, QKeySequence.Redo)
        vm = m.addMenu('&View')
        vm.addAction('Zoom &In', lambda: self._zoom(1.25), QKeySequence.ZoomIn)
        vm.addAction('Zoom &Out', lambda: self._zoom(0.8), QKeySequence.ZoomOut)
        vm.addAction('&Fit', self.zoom_fit, 'Ctrl+0')
        vm.addSeparator()
        vm.addAction('Quick Flip &Horizontal', self.flip_h, 'H')
        vm.addAction('Quick Flip &Vertical', self.flip_v, 'V')
        cm = m.addMenu('&Canvas')
        cm.addAction('&Lighting…', self.edit_lighting)
        hm = m.addMenu('&Help')
        hm.addAction('&About', lambda: QMessageBox.about(self, APP,
            '%s %s\nA natural-media painting studio modelled on ArtRage 6.\n'
            'Paint is a 3-D, lit, wet material on a textured canvas.' % (APP, VERSION)))
        hm.addSeparator()
        hm.addAction('Buy Me a Coffee  ☕', self.buy_coffee)

    # ---------------------------------------------------------------- tools pod

    def buy_coffee(self):
        url = 'https://buymeacoffee.com/IryQXWM5Id'
        if not open_external(url):
            QMessageBox.warning(self, APP,
                                "Couldn't open a web browser for the Buy Me a Coffee page.\n\n"
                                f"The address is:\n{url}")

    def _build_tools_pod(self):
        self.tools_pod = Pod('Tools', self)
        grid = QGridLayout(); grid.setSpacing(4)
        self.tool_group = QButtonGroup(self); self.tool_group.setExclusive(True)
        for i, t in enumerate(TOOLS):
            b = QToolButton(); b.setCheckable(True); b.setText(t['glyph'])
            b.setToolTip(t['name']); b.setFixedSize(40, 40)
            f = b.font(); f.setPixelSize(18); b.setFont(f)
            b.clicked.connect(lambda _=False, tid=t['id']: self.select_tool(tid))
            self.tool_group.addButton(b)
            grid.addWidget(b, i // 3, i % 3)
            t['_btn'] = b
        self.tools_pod.body.addLayout(grid)
        # size + pressure (global)
        self.size_sld = LabeledSlider('Size', self.size / 100.0)
        self.size_sld.changed.connect(self._set_size)
        self.press_sld = LabeledSlider('Pressure', self.pressure)
        self.press_sld.changed.connect(lambda v: setattr(self, 'pressure', v))
        self.tools_pod.body.addWidget(self.size_sld)
        self.tools_pod.body.addWidget(self.press_sld)
        # tool-settings strip (rebuilt per tool)
        sep = QFrame(); sep.setFrameShape(QFrame.HLine)
        self.tools_pod.body.addWidget(sep)
        self.tool_name_lbl = QLabel('')
        self.tool_name_lbl.setStyleSheet('font-weight:bold;color:palette(window-text);')
        self.tools_pod.body.addWidget(self.tool_name_lbl)
        self.tool_strip = QVBoxLayout(); self.tool_strip.setSpacing(3)
        self.tools_pod.body.addLayout(self.tool_strip)
        self.tools_pod.adjustSize()

    def _set_size(self, v):
        self.size = max(1, int(v * 100))

    def select_tool(self, tid):
        self.tool = tid
        t = TOOL_BY_ID[tid]
        if t.get('_btn'):
            t['_btn'].setChecked(True)
        self.size = t['size']; self.size_sld.set_value(self.size / 100.0)
        self.tool_name_lbl.setText(t['name'])
        # rebuild the tool-settings strip
        while self.tool_strip.count():
            it = self.tool_strip.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        self._tool_sliders = {}
        for pname, pdef in t['params']:
            if pname in ('Insta-Dry', 'Auto Clean', 'Precise', 'Art Pen'):
                cb = QCheckBox(pname); cb.setChecked(pdef > 0.5)
                cb._val = lambda c=cb: 1.0 if c.isChecked() else 0.0
                self.tool_strip.addWidget(cb)
                self._tool_sliders[pname] = cb
            else:
                sld = LabeledSlider(pname, pdef)
                self.tool_strip.addWidget(sld)
                self._tool_sliders[pname] = sld
        self.tools_pod.adjustSize()
        self._reposition_pods()

    def tool_param(self, name, default=0.0):
        w = self._tool_sliders.get(name)
        if w is None:
            return default
        if isinstance(w, QCheckBox):
            return 1.0 if w.isChecked() else 0.0
        return w.value()

    # ---------------------------------------------------------------- colour pod
    def _build_colour_pod(self):
        self.colour_pod = Pod('Color', self)
        self.picker = HLSPicker()
        self.picker.changed.connect(self._colour_changed)
        self.colour_pod.body.addWidget(self.picker, 0, Qt.AlignHCenter)
        # swatch preview + precise entry
        row = QHBoxLayout()
        self.swatch = QLabel(); self.swatch.setFixedSize(42, 28)
        self.swatch.setStyleSheet('border:1px solid palette(shadow);')
        row.addWidget(self.swatch)
        self.hex_edit = QLineEdit(); self.hex_edit.setFixedWidth(84)
        self.hex_edit.setPlaceholderText('#rrggbb')
        self.hex_edit.returnPressed.connect(self._hex_entered)
        row.addWidget(self.hex_edit)
        eyeb = QToolButton(); eyeb.setText('⦿'); eyeb.setToolTip('Eyedropper (Alt-click canvas)')
        row.addWidget(eyeb)
        self.colour_pod.body.addLayout(row)
        # RGB spin entry
        rgbrow = QHBoxLayout()
        self.rgb_spins = []
        for ch in 'RGB':
            sp = QSpinBox(); sp.setRange(0, 255); sp.setPrefix(ch + ' ')
            sp.valueChanged.connect(self._rgb_spin_changed)
            rgbrow.addWidget(sp); self.rgb_spins.append(sp)
        self.colour_pod.body.addLayout(rgbrow)
        # samples / swatches
        self.colour_pod.body.addWidget(QLabel('Samples'))
        sw = QGridLayout(); sw.setSpacing(2)
        self.samples = []
        preset = ['#000000', '#ffffff', '#c0392b', '#e67e22', '#f1c40f', '#27ae60',
                  '#2980b9', '#8e44ad', '#795548', '#ecf0f1', '#2c3e50', '#16a085']
        for i, c in enumerate(preset):
            b = QToolButton(); b.setFixedSize(20, 20)
            b.setStyleSheet('background:%s;border:1px solid palette(shadow);' % c)
            b.clicked.connect(lambda _=False, cc=c: self._set_hex(cc))
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            sw.addWidget(b, i // 6, i % 6)
        addb = QToolButton(); addb.setText('+'); addb.setFixedSize(20, 20)
        addb.setToolTip('Store current colour')
        addb.clicked.connect(self._store_sample)
        sw.addWidget(addb, 1, 6)
        self._sample_grid = sw; self._sample_n = len(preset)
        self.colour_pod.body.addLayout(sw)
        self._refresh_swatch()

    def _store_sample(self):
        r, g, b = self.color_rgb()
        c = '#%02x%02x%02x' % (int(r * 255), int(g * 255), int(b * 255))
        b2 = QToolButton(); b2.setFixedSize(20, 20)
        b2.setStyleSheet('background:%s;border:1px solid palette(shadow);' % c)
        b2.clicked.connect(lambda _=False, cc=c: self._set_hex(cc))
        self._sample_grid.addWidget(b2, self._sample_n // 6, self._sample_n % 6)
        self._sample_n += 1

    def _refresh_swatch(self):
        r, g, b = self.picker.rgb()
        R, G, B = int(r * 255), int(g * 255), int(b * 255)
        self.swatch.setStyleSheet('background:#%02x%02x%02x;border:1px solid palette(shadow);' % (R, G, B))
        self.hex_edit.setText('#%02x%02x%02x' % (R, G, B))
        for sp, v in zip(self.rgb_spins, (R, G, B)):
            sp.blockSignals(True); sp.setValue(v); sp.blockSignals(False)

    def _colour_changed(self):
        self._refresh_swatch()

    def _hex_entered(self):
        self._set_hex(self.hex_edit.text())

    def _set_hex(self, s):
        c = QColor(s)
        if c.isValid():
            self.picker.set_rgb(c.redF(), c.greenF(), c.blueF())
            self._refresh_swatch()

    def _rgb_spin_changed(self):
        r, g, b = [sp.value() / 255.0 for sp in self.rgb_spins]
        self.picker.set_rgb(r, g, b); self._refresh_swatch()

    def color_rgb(self):
        return self.picker.rgb()

    def eyedrop(self, ix, iy):
        x = int(ix); y = int(iy)
        if 0 <= x < self.doc.w and 0 <= y < self.doc.h:
            arr = self.canvas._cache
            c = arr.pixelColor(x, y)
            self.picker.set_rgb(c.redF(), c.greenF(), c.blueF())
            self._refresh_swatch()

    # ---------------------------------------------------------------- layers pod
    def _build_layers_pod(self):
        self.layers_pod = Pod('Layers', self)
        self.layers_pod.setFixedWidth(200)
        self.layer_list = QListWidget()
        self.layer_list.currentRowChanged.connect(self._layer_selected)
        self.layers_pod.body.addWidget(self.layer_list)
        btns = QHBoxLayout()
        for txt, fn, tip in [('+', self.add_layer, 'Add'), ('🗑', self.del_layer, 'Delete'),
                             ('▲', lambda: self.move_layer(1), 'Up'),
                             ('▼', lambda: self.move_layer(-1), 'Down')]:
            b = QToolButton(); b.setText(txt); b.setToolTip(tip); b.clicked.connect(fn)
            btns.addWidget(b)
        self.layers_pod.body.addLayout(btns)
        self.blend_combo = QComboBox(); self.blend_combo.addItems(BLEND_MODES)
        self.blend_combo.currentTextChanged.connect(self._blend_changed)
        self.layers_pod.body.addWidget(self.blend_combo)
        self.op_sld = LabeledSlider('Opacity', 1.0)
        self.op_sld.changed.connect(self._opacity_changed)
        self.layers_pod.body.addWidget(self.op_sld)
        self._refresh_layers()

    def _refresh_layers(self):
        self.layer_list.blockSignals(True)
        self.layer_list.clear()
        for i in range(len(self.doc.layers) - 1, -1, -1):
            ly = self.doc.layers[i]
            it = QListWidgetItem(('● ' if ly.visible else '○ ') + ly.name)
            it.setData(Qt.UserRole, i)
            self.layer_list.addItem(it)
        # select the active
        for row in range(self.layer_list.count()):
            if self.layer_list.item(row).data(Qt.UserRole) == self.doc.active:
                self.layer_list.setCurrentRow(row); break
        self.layer_list.blockSignals(False)
        ly = self.doc.layer
        self.blend_combo.blockSignals(True); self.blend_combo.setCurrentText(ly.blend)
        self.blend_combo.blockSignals(False)
        self.op_sld.set_value(ly.opacity)

    def _layer_selected(self, row):
        if row < 0: return
        it = self.layer_list.item(row)
        if it:
            self.doc.active = it.data(Qt.UserRole)
            self._refresh_layers()

    def _blend_changed(self, m):
        self.doc.layer.blend = m; self.canvas.refresh_cache()

    def _opacity_changed(self, v):
        self.doc.layer.opacity = v; self.canvas.refresh_cache()

    def add_layer(self):
        self.push_undo(); self.doc.new_layer(); self._refresh_layers(); self.canvas.refresh_cache()

    def del_layer(self):
        self.push_undo(); self.doc.delete_layer(self.doc.active)
        self._refresh_layers(); self.canvas.refresh_cache()

    def move_layer(self, d):
        i = self.doc.active; j = i + d
        if 0 <= j < len(self.doc.layers):
            self.push_undo(); self.doc.move_layer(i, j)
            self._refresh_layers(); self.canvas.refresh_cache()

    def keyPressEvent(self, ev):
        # toggle active-layer visibility with 'x'
        if ev.key() == Qt.Key_X:
            self.doc.layer.visible = not self.doc.layer.visible
            self._refresh_layers(); self.canvas.refresh_cache()
        else:
            super().keyPressEvent(ev)

    # ---------------------------------------------------------------- pod layout
    def _reposition_pods(self):
        margin = 12
        self.tools_pod.adjustSize(); self.colour_pod.adjustSize()
        th = self.tools_pod.height(); tw = self.tools_pod.width()
        self.tools_pod.move(margin, self.height() - th - margin)
        cw = self.colour_pod.width(); ch = self.colour_pod.height()
        self.colour_pod.move(self.width() - cw - margin, self.height() - ch - margin)
        self.layers_pod.adjustSize()
        self.layers_pod.move(self.width() - self.layers_pod.width() - margin, 40)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._reposition_pods()

    # ---------------------------------------------------------------- view ops
    def _zoom(self, f):
        self.canvas.zoom = max(0.1, min(16.0, self.canvas.zoom * f)); self.canvas.update()

    def zoom_fit(self):
        pad = 60
        zx = (self.canvas.width() - pad) / self.doc.w
        zy = (self.canvas.height() - pad) / self.doc.h
        self.canvas.zoom = max(0.1, min(zx, zy)); self.canvas.pan = QPointF(0, 0)
        self.canvas.update()

    def flip_h(self):
        self.canvas.flip_h = not self.canvas.flip_h; self.canvas.update()

    def flip_v(self):
        self.canvas.flip_v = not self.canvas.flip_v; self.canvas.update()

    def edit_lighting(self):
        dlg = QDialog(self); dlg.setWindowTitle('Canvas Lighting')
        form = QFormLayout(dlg)
        ang = QSlider(Qt.Horizontal); ang.setRange(0, 360); ang.setValue(int(self.doc.light_angle))
        elev = QSlider(Qt.Horizontal); elev.setRange(5, 85); elev.setValue(int(self.doc.light_elev))
        inten = QSlider(Qt.Horizontal); inten.setRange(0, 200); inten.setValue(int(self.doc.light_intensity * 100))
        form.addRow('Angle', ang); form.addRow('Elevation', elev); form.addRow('Intensity', inten)
        def apply():
            self.doc.light_angle = ang.value(); self.doc.light_elev = elev.value()
            self.doc.light_intensity = inten.value() / 100.0; self.canvas.refresh_cache()
        for s in (ang, elev, inten): s.valueChanged.connect(apply)
        bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(dlg.accept)
        form.addRow(bb); dlg.exec()

    # ---------------------------------------------------------------- undo
    def push_undo(self):
        snap = self.doc.to_project()
        self.undo_stack.append(snap)
        if len(self.undo_stack) > 20:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def _restore(self, snap):
        act = self.doc.active
        self.doc = Document.from_project(snap)
        self.canvas.doc = self.doc
        self._refresh_layers(); self.canvas.refresh_cache()

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(self.doc.to_project())
            self._restore(self.undo_stack.pop())

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(self.doc.to_project())
            self._restore(self.redo_stack.pop())

    # ---------------------------------------------------------------- files
    def new_doc(self):
        dlg = QDialog(self); dlg.setWindowTitle('New Painting')
        form = QFormLayout(dlg)
        wsp = QSpinBox(); wsp.setRange(16, 8000); wsp.setValue(1000)
        hsp = QSpinBox(); hsp.setRange(16, 8000); hsp.setValue(700)
        form.addRow('Width (px)', wsp); form.addRow('Height (px)', hsp)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
        form.addRow(bb)
        if dlg.exec():
            self.doc = Document(wsp.value(), hsp.value())
            self.canvas.doc = self.doc; self.path = None
            self.undo_stack.clear(); self.redo_stack.clear()
            self._refresh_layers(); self.zoom_fit(); self.canvas.refresh_cache()
            self.setWindowTitle(APP)

    def save_file(self, save_as=False):
        if self.path is None or save_as:
            d = _just_dir('docs')
            p, _ = QFileDialog.getSaveFileName(self, 'Save Painting', d,
                                               'DIGITALartist (*%s)' % NATIVE_EXT)
            if not p: return
            if not p.endswith(NATIVE_EXT): p += NATIVE_EXT
            self.path = p
        try:
            with open(self.path, 'w') as fh:
                json.dump(self.doc.to_project(), fh)
            _justapps_recent('digitalartist', self.path)
            self.setWindowTitle('%s — %s' % (APP, os.path.basename(self.path)))
        except Exception as e:
            QMessageBox.critical(self, APP, 'Save failed: %s' % e)

    def open_file(self):
        d = _just_dir('docs')
        p, _ = QFileDialog.getOpenFileName(self, 'Open Painting', d,
                                           'DIGITALartist (*%s)' % NATIVE_EXT)
        if p:
            self.load_path(p)

    def load_path(self, p):
        try:
            with open(p) as fh:
                data = json.load(fh)
            self.doc = Document.from_project(data)
            self.canvas.doc = self.doc; self.path = p
            self.undo_stack.clear(); self.redo_stack.clear()
            self._refresh_layers(); self.zoom_fit(); self.canvas.refresh_cache()
            _justapps_recent('digitalartist', p)
            self.setWindowTitle('%s — %s' % (APP, os.path.basename(p)))
        except Exception as e:
            QMessageBox.critical(self, APP, 'Open failed: %s' % e)

    def export_image(self):
        d = _just_dir('pics')
        p, _ = QFileDialog.getSaveFileName(self, 'Export Image', d,
                                           'PNG (*.png);;JPEG (*.jpg)')
        if not p: return
        arr = self.doc.composite()
        im = Image.fromarray(arr, 'RGB')
        try:
            if p.lower().endswith(('.jpg', '.jpeg')):
                im.save(p, quality=94)
            else:
                if not p.lower().endswith('.png'): p += '.png'
                im.save(p)
            _justapps_recent('digitalartist', p)
        except Exception as e:
            QMessageBox.critical(self, APP, 'Export failed: %s' % e)


def main():
    QApplication.setDesktopFileName('digitalartist')
    app = QApplication(sys.argv)
    app.setApplicationName('DIGITALartist'); app.setApplicationDisplayName(APP)
    app.setOrganizationName(ORG); app.setApplicationVersion(VERSION)
    app.setWindowIcon(QIcon.fromTheme('digitalartist'))
    w = Main()
    args = [a for a in sys.argv[1:] if not a.startswith('-')]
    if args and os.path.isfile(args[0]) and args[0].endswith(NATIVE_EXT):
        w.load_path(args[0])
    w.show()
    QTimer.singleShot(0, w.zoom_fit)
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
