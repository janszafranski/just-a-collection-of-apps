#!/usr/bin/env python3
# just a... WEBcreator
# A desktop website designer for Linux, built on Qt 6 (PySide6).
# It follows your desktop theme: colours, accent, fonts and icons all come
# from the system (KDE Plasma colour scheme, Breeze/your icon theme, etc).

import sys, os, re, json, copy, uuid, base64, hashlib, math, tempfile, collections, html as H
import subprocess, shutil

try:
    from PySide6.QtCore import (Qt, QRectF, QPointF, QSizeF, QTimer, QSettings, QUrl,
                                QByteArray, QBuffer, QIODevice, QSize, QLineF, QEvent,
                                Signal, QMimeData, QPoint, QFileSystemWatcher,
                                QObject, QVariantAnimation, QEasingCurve)
    from PySide6.QtGui import (QAction, QActionGroup, QIcon, QPixmap, QImage, QPainter, QColor, QDrag,
                               QPen, QBrush, QFont, QFontMetrics, QPainterPath, QPalette, QTransform,
                               QTextDocument, QTextOption, QTextCursor, QTextCharFormat, QTextFormat,
                               QTextBlockFormat, QAbstractTextDocumentLayout, QKeySequence,
                               QDesktopServices, QPolygonF, QCursor, QLinearGradient, QRadialGradient)
    from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QGraphicsView, QGraphicsScene,
                                   QGraphicsItem, QGraphicsTextItem, QToolBar, QDockWidget,
                                   QLabel, QComboBox, QSpinBox, QDoubleSpinBox,
                                   QToolButton, QPushButton, QVBoxLayout, QHBoxLayout, QGridLayout,
                                   QFormLayout, QDialog, QDialogButtonBox, QLineEdit, QCheckBox,
                                   QRadioButton, QButtonGroup, QListWidget, QListWidgetItem,
                                   QTreeWidget, QTreeWidgetItem, QTreeWidgetItemIterator,
                                   QStackedWidget, QFileDialog, QTabWidget, QScrollArea,
                                   QMessageBox, QColorDialog, QSlider, QPlainTextEdit,
                                   QTableWidget, QTableWidgetItem, QMenu, QFrame, QSizePolicy,
                                   QGroupBox, QAbstractItemView, QStyle, QInputDialog)
except ImportError:
    print("just a... WEBcreator needs PySide6 (use your distro package, not pip, so it follows your theme):\n"
          "  Arch/CachyOS:        sudo pacman -S --needed pyside6\n"
          "  Debian/Ubuntu/Mint:  sudo apt install python3-pyside6.qtwidgets python3-pyside6.qtwebenginewidgets\n"
          "  Fedora:              sudo dnf install python3-pyside6\n"
          "  openSUSE:            sudo zypper install python3-PySide6")
    sys.exit(1)

APP = "just a... WEBcreator"
ORG = "justawebcreator"
EXT = ".webc"
VERSION = "1.35-00"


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


def _just_dir(kind):
    """The shared 'just a...' folder (kind='docs' → Documents, 'pics' → Pictures), created on demand."""
    base = os.path.expanduser('~/Documents' if kind == 'docs' else '~/Pictures')
    d = os.path.join(base, 'just a...')
    try: os.makedirs(d, exist_ok=True)
    except OSError: pass
    return d


def _justapps_recent(appkey, path):
    """Append to the shared recents log the CREATORsuite launcher reads."""
    import json, time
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


IMAGE_LIBRARY_DIR = os.path.expanduser('~/.local/share/justapps/images')
_IMG_EXTS = ('.jpg', '.jpeg', '.png', '.webp')


def scan_image_library(root=None):
    """Scan the local stock-photo library for LEAF directories that directly contain
    photos, and return them as pickable categories. Read live, never copied.

    Returns a list of (label, dirpath) sorted by label, where `label` is the directory's
    path relative to the images root (e.g. 'Premium Image Collection 6 / People'). A copy
    may still be streaming in, so a partial or absent library is handled gracefully."""
    root = root or IMAGE_LIBRARY_DIR
    root = os.path.realpath(os.path.expanduser(root))
    cats = []
    if not os.path.isdir(root):
        return cats
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
        dirnames.sort()
        has_img = any(f.lower().endswith(_IMG_EXTS) for f in filenames)
        if has_img:
            rel = os.path.relpath(dirpath, root)
            label = ' / '.join(rel.split(os.sep)) if rel != '.' else os.path.basename(root)
            cats.append((label, dirpath))
    cats.sort(key=lambda c: c[0].lower())
    return cats


def library_thumbnail(path, px=140):
    """Decode a thumbnail for `path` SMALL and FAST via QImageReader.setScaledSize —
    the source photos are ~6.7 MB each, so they must never be loaded at full size for a
    grid. Returns a QPixmap scaled to roughly px×px (or a null QPixmap on failure)."""
    from PySide6.QtGui import QImageReader, QPixmap, QImage
    from PySide6.QtCore import QSize
    rd = QImageReader(path)
    rd.setAutoTransform(True)
    sz = rd.size()
    if sz.isValid() and (sz.width() > px or sz.height() > px):
        if sz.width() >= sz.height():
            rd.setScaledSize(QSize(px, max(1, round(px * sz.height() / sz.width()))))
        else:
            rd.setScaledSize(QSize(max(1, round(px * sz.width() / sz.height())), px))
    img = rd.read()
    return QPixmap.fromImage(img) if not img.isNull() else QPixmap()


def library_picker(parent, title='Picture from Library'):
    """Shared Image-Library picker mirroring PAGEdesigner's bitmap_fill_dialog swatch
    grid: a Browse-for-image button, a category dropdown, and a scrollable thumbnail grid.
    Thumbnails are decoded small/fast via library_thumbnail (QImageReader scaled size) and
    only the CURRENT category's grid is built, rebuilt lazily on category change.

    Returns the chosen full image path, or None if cancelled / nothing chosen."""
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QComboBox, QScrollArea,
                                   QGridLayout, QToolButton, QWidget, QPushButton, QDialogButtonBox,
                                   QFileDialog)
    from PySide6.QtGui import QIcon
    chosen = {'path': None}
    dlg = QDialog(parent); dlg.setWindowTitle(title); dlg.resize(620, 640)
    v = QVBoxLayout(dlg)
    v.addWidget(QLabel('Browse your local stock-photo library by category and drop a photo '
                       'straight in — or Browse for any image on your computer.'))
    sel_lbl = QLabel('Nothing chosen yet.'); sel_lbl.setStyleSheet('color:palette(placeholder-text)')
    row = QHBoxLayout(); bbrowse = QPushButton('Browse for an image…')
    row.addWidget(bbrowse); row.addWidget(sel_lbl, 1); v.addLayout(row)

    def choose(path):
        chosen['path'] = path; sel_lbl.setText('Chosen: ' + os.path.basename(path))
        okbtn.setEnabled(True)

    def browse():
        p, _ = QFileDialog.getOpenFileName(dlg, 'Choose a picture', os.path.expanduser('~/Pictures'),
                                           'Pictures (*.png *.jpg *.jpeg *.gif *.webp);;All files (*)')
        if p: choose(p)
    bbrowse.clicked.connect(browse)

    cats = scan_image_library()
    if cats:
        v.addWidget(QLabel('<b>Image library</b> — pick a category, then click a photo:'))
        catcombo = QComboBox()
        for label, _d in cats: catcombo.addItem(label)
        v.addWidget(catcombo)
        area = QScrollArea(); area.setWidgetResizable(True); area.setMinimumHeight(360); v.addWidget(area, 1)
        holder = QWidget(); hv = QGridLayout(holder); area.setWidget(holder)

        def load_cat(idx):
            while hv.count():
                it = hv.takeAt(0); w = it.widget()
                if w: w.deleteLater()
            if idx < 0 or idx >= len(cats): return
            d = cats[idx][1]
            try:
                files = sorted([f for f in os.listdir(d) if f.lower().endswith(_IMG_EXTS)])[:120]
            except OSError:
                files = []
            for i, fn in enumerate(files):
                fp = os.path.join(d, fn)
                tb = QToolButton(); pm = library_thumbnail(fp, 140)
                if not pm.isNull(): tb.setIcon(QIcon(pm))
                tb.setIconSize(QSize(120, 120)); tb.setToolTip(fn)
                tb.setCursor(Qt.PointingHandCursor); tb.setAutoRaise(True)
                tb.clicked.connect(lambda _=0, fp=fp: choose(fp))
                hv.addWidget(tb, i // 4, i % 4)
        catcombo.currentIndexChanged.connect(load_cat); load_cat(0)
    else:
        note = QLabel('<span style="color:gray">No image library found at '
                      '~/.local/share/justapps/images yet — use Browse for an image instead.</span>')
        note.setWordWrap(True); v.addWidget(note)

    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    okbtn = bb.button(QDialogButtonBox.Ok); okbtn.setText('Use this photo'); okbtn.setEnabled(False)
    bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
    if dlg.exec() != QDialog.Accepted:
        return None
    return chosen['path']
# Bump when the default docks/toolbars change so a stale saved layout is discarded
# (restoreState ignores a state saved under a different version) and users see the new panels.
# v8: discard layouts that had collapsed the Site studio group (file-list + its toolbar) to zero.
LAYOUT_VERSION = 8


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


def _sniff_mime(data):
    """Detect image type from magic bytes (providers don't always honour the format asked)."""
    if data[:8] == b'\x89PNG\r\n\x1a\n': return 'png'
    if data[:3] == b'\xff\xd8\xff': return 'jpeg'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP': return 'webp'
    if data[:6] in (b'GIF87a', b'GIF89a'): return 'gif'
    return 'png'


def ai_generate_image(prompt, provider, settings):
    """Return (image_bytes, mime) for a text prompt.

    Providers:
      pollinations — FREE, no account, no key. Just needs internet.
      openai       — DALL·E; needs the user's OpenAI API key (settings 'aiOpenAIKey').
      stability    — Stable Diffusion; needs 'aiStabilityKey'.
    Default is pollinations so the feature works out of the box.
    """
    import urllib.request, urllib.parse, ssl, json as _json
    ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    provider = (provider or 'pollinations').lower()

    if provider == 'pollinations':
        # GET an image straight back. 1024px square, no logo.
        q = urllib.parse.quote(prompt)
        url = (f'https://image.pollinations.ai/prompt/{q}'
               f'?width=1024&height=1024&nologo=true&model=flux')
        req = urllib.request.Request(url, headers={'User-Agent': 'WEBcreator'})
        with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
            data = r.read()
        return data, _sniff_mime(data)

    if provider == 'openai':
        key = settings.value('aiOpenAIKey', '')
        if not key: raise RuntimeError('No OpenAI API key. Add it in Help ▸ Settings.')
        body = _json.dumps({'model': 'gpt-image-1', 'prompt': prompt, 'size': '1024x1024', 'n': 1}).encode()
        req = urllib.request.Request('https://api.openai.com/v1/images/generations', data=body,
                                     headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
            out = _json.loads(r.read())
        import base64 as _b64
        d = out['data'][0]
        if d.get('b64_json'): return _b64.b64decode(d['b64_json']), 'png'
        img_url = d['url']
        with urllib.request.urlopen(img_url, timeout=120, context=ctx) as r2:
            return r2.read(), 'png'

    if provider == 'stability':
        key = settings.value('aiStabilityKey', '')
        if not key: raise RuntimeError('No Stability API key. Add it in Help ▸ Settings.')
        # Stability v2 core: multipart form. Build minimal multipart body.
        boundary = '----wcboundary'
        parts = []
        for name, val in (('prompt', prompt), ('output_format', 'png'), ('aspect_ratio', '1:1')):
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{val}\r\n')
        bodyb = (''.join(parts) + f'--{boundary}--\r\n').encode()
        req = urllib.request.Request('https://api.stability.ai/v2beta/stable-image/generate/core', data=bodyb,
                                     headers={'Authorization': 'Bearer ' + key, 'Accept': 'image/*',
                                              'Content-Type': f'multipart/form-data; boundary={boundary}'})
        with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
            return r.read(), 'png'

    raise RuntimeError(f'Unknown AI provider: {provider}')


# Where updates come from: a public GitHub repository holding a copy of this
# file. UPDATE_PATH is where in that repository it sits — the top level if the
# app has a repository to itself, a subdirectory if it ships inside a bigger
# one. All three are overridable in the app (Help ▸ Update Settings…).
UPDATE_REPO = "janszafranski/just-a-collection-of-apps"
UPDATE_BRANCH = "main"     # that repository's default branch
UPDATE_PATH = "apps/webcreator/webcreator.py"

# ----------------------------------------------------------------------------
# Data model
# ----------------------------------------------------------------------------

def uid():
    return uuid.uuid4().hex[:8]

DEF = {
    'text':     dict(w=320, h=120, font='Noto Sans', size=16, color='#2b2b2b', html='<p>Type your text here. Frame text wraps inside the frame.</p>',
                     align='left', lh=1.5, pad=8, fill='', stroke='#333333', strokeW=0, radius=0, bold=False, italic=False, underline=False),
    'artistic': dict(w=300, h=54, font='Noto Sans', size=40, color='#1f2a30', html='<p>Artistic Text</p>', align='left', lh=1.15,
                     bold=True, italic=False, underline=False, fill='', stroke='#333333', strokeW=0, radius=0),
    'shape':    dict(w=200, h=140, shape='rect', fill='#9fc3d6', stroke='#2b3a42', strokeW=0, radius=0, dash='solid'),
    'line':     dict(w=240, h=2, stroke='#2b3a42', strokeW=2, flip=False, dash='solid'),
    'picture':  dict(w=320, h=220, src=None, fit='cover', radius=0, strokeW=0, stroke='#333333', fill='',
                     rollover=None, popup=None, popuptext=''),
    'lightbox': dict(w=320, h=220, src=None, full=None, fit='cover', radius=0, strokeW=0, stroke='#333333', fill='', caption=''),
    'nav':      dict(w=420, h=40, style='pills', orient='h', align='left', font='Noto Sans', size=15, bold=False, color='#1f2a30',
                     accent='#2a7d6b', accentInk='#ffffff', fill=''),
    'button':   dict(w=180, h=46, html='<p>Find out more</p>', font='Noto Sans', size=15, bold=True, italic=False, underline=False,
                     color='#ffffff', fill='#2a7d6b', radius=6, strokeW=0, stroke='#333333', align='center', lh=1.2),
    'table':    dict(w=480, h=160, font='Noto Sans', size=14, color='#2b2b2b', fill='#ffffff', stroke='#c9d1d6', head='#e9eff2',
                     cells=[['Heading', 'Heading', 'Heading'], ['Cell', 'Cell', 'Cell'], ['Cell', 'Cell', 'Cell']]),
    'html':     dict(w=300, h=120, code='<p style="font:14px sans-serif">Your HTML here</p>'),
    'gallery':  dict(w=600, h=300, images=[], interval=5, fade=0.5, fit='cover', radius=0, strokeW=0, stroke='#333333', fill=''),
    'share':    dict(w=480, h=40, nets=['facebook', 'x', 'linkedin', 'email'], style='colour', font='Arial', size=14, radius=6, gap=8),
    'form':     dict(w=360, h=300, font='Noto Sans', size=14, color='#2b2b2b', accent='#2a7d6b', fields=['Name', 'Email', 'Message'], submit='Send',
                     send='netlify', formspree='', email='', formname='contact', thanks='Thank you — your message has been sent.'),
    'search':   dict(w=360, h=46, font='Noto Sans', size=14, color='#2b2b2b', accent='#2a7d6b', placeholder='Search this site…', submit='Search', provider='google', scope='site'),
    'youtube':  dict(w=560, h=315, font='Noto Sans', size=13, video='', title='', radius=0),
    # Audio player — single track via src/url/title (old docs), OR a PLAYLIST via tracks=[{src,title}].
    # When tracks is present it publishes as a playlist (clickable list, auto-advance on ended).
    'audio':    dict(w=320, h=54, font='Noto Sans', size=13, src='', url='', title='', tracks=[], fill='#eef1f4', color='#2b2b2b', accent='#2a7d6b', radius=8),
    'map':      dict(w=480, h=320, font='Noto Sans', size=13, place='', zoom=14, marker='', radius=0),
    'vimeo':    dict(w=560, h=315, font='Noto Sans', size=13, video='', title='', radius=0),
    'newsfeed': dict(w=480, h=560, source=None, accent='#2a7d6b', cardbg='#ffffff', ink='#1f2a30',
                     font='Noto Sans', size=15, max=0, showdate=True, showimg=True, fill='', stroke='#333333', strokeW=0, radius=0),
    # Slider / carousel — several SLIDES, each a heading + caption + image + optional button.
    # Unlike the plain photo gallery (which only cross-fades images), a slide carries text and
    # a call-to-action over the image, with prev/next arrows, dots and optional auto-advance.
    'slider':   dict(w=720, h=380, slides=[], interval=5, auto=True, fit='cover', radius=0,
                     strokeW=0, stroke='#333333', fill='', accent='#2a7d6b', ink='#ffffff',
                     overlay=40, font='Noto Sans', arrows=True, dots=True, full=False, trans='slide'),
    # PayPal buy / donate button — publishes PayPal's own hosted-button form (no server).
    'paypal':   dict(w=200, h=60, mode='buynow', business='', hosted='', item='Item', amount='9.99',
                     currency='GBP', font='Noto Sans'),
    # --- Interactive add-ons (v1.18) ----------------------------------------
    # Text Rotator — a headline that cycles a list of phrases (fade or slide).
    'rotator':  dict(w=460, h=70, phrases=['Design', 'Build', 'Publish'], interval=2.2, effect='fade',
                     prefix='', suffix='', font='Noto Sans', size=34, color='#1f2a30', accent='#2a7d6b',
                     bold=True, italic=False, align='left', lh=1.2, fill='', stroke='#333333', strokeW=0, radius=0),
    # Accordion (FAQs) — question/answer items that expand/collapse.
    'accordion': dict(w=520, h=280, items=[dict(q='What do you offer?', a='A short, helpful answer goes here.'),
                                           dict(q='How much does it cost?', a='Explain your pricing here.')],
                      multi=False, font='Noto Sans', size=16, color='#2b2b2b', accent='#2a7d6b',
                      cardbg='#ffffff', fill='', stroke='#d4dade', strokeW=1, radius=8, openfirst=False),
    # Animated Skills Chart — labelled progress bars that fill when scrolled into view.
    'skills':   dict(w=440, h=260, bars=[dict(label='Design', pct=90), dict(label='Code', pct=75),
                                         dict(label='SEO', pct=60)], font='Noto Sans', size=15,
                     color='#2b2b2b', accent='#2a7d6b', track='#e4e9ec', showpct=True, height=18,
                     fill='', stroke='#333333', strokeW=0, radius=0),
    # Image Zoom — a picture that magnifies a region on hover/touch (lens or zoom).
    'imgzoom':  dict(w=340, h=260, src=None, mode='lens', zoom=2.4, fit='cover', radius=0,
                     strokeW=0, stroke='#333333', fill=''),
    # 360° Image Viewer — drag (or auto-spin) through an ordered sequence of frames.
    'spin360':  dict(w=360, h=300, frames=[], auto=False, speed=90, fit='contain', radius=0,
                     strokeW=0, stroke='#333333', fill='#f3f6f8'),
    # Background Video — a muted autoplay-loop section with an overlay tint + poster + content.
    'bgvideo':  dict(w=720, h=360, src='', url='', poster=None, overlay=40, tint='#000000',
                     heading='', caption='', btn='', btnlink='', font='Noto Sans', ink='#ffffff',
                     accent='#2a7d6b', radius=0, strokeW=0, stroke='#333333', fill=''),
    # Popup Contact Form — a button that opens a modal dialog carrying a contact form.
    'popupform': dict(w=200, h=48, label='Contact us', font='Noto Sans', size=15, bold=True,
                      color='#ffffff', fill='#2a7d6b', radius=6, strokeW=0, stroke='#333333',
                      title='Get in touch', accent='#2a7d6b',
                      fields=['Name', 'Email', 'Message'], submit='Send', send='netlify',
                      formspree='', email='', formname='popup-contact',
                      thanks='Thank you — your message has been sent.'),
    # Back to Top — a floating button that appears after scrolling (droppable object variant).
    'backtotop': dict(w=52, h=52, accent='#2a7d6b', ink='#ffffff', pos='right', radius=50,
                      after=400, label=''),
    # Page Flip — a flip-book / page-turning viewer over an ordered set of page images.
    'pageflip': dict(w=560, h=360, pages=[], spread='double', auto=False, speed=5.0,
                     fit='contain', radius=4, strokeW=1, stroke='#d4dade', fill='#2b2b2b', accent='#2a7d6b'),
    # --- Interactive add-ons (v1.20) ----------------------------------------
    # Before / After — two images stacked, a draggable divider wipes between them.
    'beforeafter': dict(w=480, h=320, before=None, after=None, start=50, labels=True,
                        beforelabel='Before', afterlabel='After', orient='horizontal', fit='cover',
                        accent='#ffffff', radius=0, strokeW=0, stroke='#333333', fill='#1b2227'),
    # Lightbox Gallery — a thumbnail grid that opens a full-screen overlay (prev/next/keys).
    'lbgallery': dict(w=560, h=320, images=[], captions={}, cols=3, gap=8, showcaps=True,
                      strip=True, fit='cover', radius=4, accent='#2a7d6b', fill='',
                      strokeW=0, stroke='#333333'),
    # Feature Tabs — a tabbed content panel (keyboard accessible, no-JS stacked fallback).
    'tabs':     dict(w=560, h=320, tabs=[dict(title='Tab one', body='<p>First panel.</p>'),
                                         dict(title='Tab two', body='<p>Second panel.</p>')],
                     active=0, orient='top', font='Noto Sans', size=16, color='#2b2b2b',
                     accent='#2a7d6b', cardbg='#ffffff', fill='', stroke='#d4dade', strokeW=1, radius=8),
    # News Ticker — a horizontal scrolling strip of headline items with an optional label.
    'ticker':   dict(w=640, h=48, items=[dict(text='Breaking: your headline here', href=''),
                                         dict(text='Another story scrolls past', href='')],
                     label='NEWS', speed=40, direction='left', pause=True, font='Noto Sans',
                     size=15, color='#ffffff', accent='#2a7d6b', fill='#1b2227', radius=6,
                     strokeW=0, stroke='#333333'),
    # Video Player — a real HTML5 <video> with poster + native controls (no Flash/library).
    'videoplayer': dict(w=640, h=360, src='', url='', poster=None, controls=True, autoplay=False,
                        loop=False, responsive=True, radius=4, strokeW=0, stroke='#333333', fill='#000000'),
    # Portfolio Grid — a filterable image grid (filter buttons by category, CSS transition).
    'portfolio': dict(w=640, h=420, items=[], cols=3, gap=10, alllabel='All', fit='cover',
                      showtitles=True, lightbox=True, font='Noto Sans', size=14, color='#2b2b2b',
                      accent='#2a7d6b', fill='', radius=6, strokeW=0, stroke='#333333'),
    # Hit / Visitor Counter — the classic WebPlus gadget, server-free.
    #   mode='local'  → honest PER-BROWSER count via localStorage (no global total, no service).
    #   mode='service'→ GLOBAL count via a CountAPI-style GET (user gives namespace+key); fetched+shown.
    # 'digits' pads the number; label text wraps the figure. Fully honest about what it counts.
    'hitcounter': dict(w=220, h=48, mode='local', label='Visitors: {n}', namespace='', key='',
                       api='https://api.countapi.xyz', digits=0, font='Noto Sans', size=16, bold=True,
                       color='#2b2b2b', fill='#eef1f4', accent='#2a7d6b', radius=8, strokeW=0, stroke='#333333'),
    # Panel — a styled container (background fill / border / corner radius / padding) that visually
    # groups other objects dropped on top of it. On publish it emits a wrapping <div> around the
    # objects whose centres fall inside it (X8 layout primitive). It carries no text; it is a box.
    'panel':    dict(w=360, h=240, fill='#f3f6f8', stroke='#d4dade', strokeW=1, radius=10, dash='solid', pad=16),
}
# A SLIDE in a slider object: heading / caption text over an image, with an optional button.
SLIDE_DEF = dict(image=None, heading='', caption='', btn='', link='')
# PayPal button modes: id, label, the <input name="cmd"> value PayPal expects.
PAYPAL_MODES = [('buynow', 'Buy Now', '_xclick'), ('cart', 'Add to Cart', '_cart'),
                ('donate', 'Donate', '_donations')]
PAYPAL_CURRENCIES = ['GBP', 'USD', 'EUR', 'AUD', 'CAD', 'JPY', 'NZD', 'CHF', 'SEK', 'PLN']
# Scroll-into-view animations: id, menu label, the CSS the shared observer toggles.
SCROLL_ANIMS = [('', 'None (no animation)'), ('fade-in', 'Fade in'), ('fade-up', 'Fade up'),
                ('fade-down', 'Fade down'), ('slide-left', 'Slide in from left'),
                ('slide-right', 'Slide in from right'), ('zoom', 'Zoom in')]
ANIM_LABELS = {k: v for k, v in SCROLL_ANIMS}
SHARE_NETS = [  # id, label, button colour, share address ({u} = page address, {t} = page title)
    ('facebook', 'Facebook', '#1877f2', 'https://www.facebook.com/sharer/sharer.php?u={u}'),
    ('x', 'X (Twitter)', '#111111', 'https://twitter.com/intent/tweet?url={u}&text={t}'),
    ('linkedin', 'LinkedIn', '#0a66c2', 'https://www.linkedin.com/sharing/share-offsite/?url={u}'),
    ('whatsapp', 'WhatsApp', '#1f9e57', 'https://wa.me/?text={t}%20{u}'),
    ('bluesky', 'Bluesky', '#1185fe', 'https://bsky.app/intent/compose?text={t}%20{u}'),
    ('reddit', 'Reddit', '#e0461b', 'https://www.reddit.com/submit?url={u}&title={t}'),
    ('pinterest', 'Pinterest', '#e60023', 'https://pinterest.com/pin/create/button/?url={u}&description={t}'),
    ('threads', 'Threads', '#000000', 'https://www.threads.net/intent/post?text={t}%20{u}'),
    ('email', 'Email', '#5a6872', 'mailto:?subject={t}&body={u}'),
]
NET = {n[0]: n for n in SHARE_NETS}

TYPE_NAMES = dict(text='Text frame', artistic='Artistic text', shape='QuickShape', line='Line', picture='Picture',
                  nav='Navigation bar', button='Button', table='Table', html='HTML fragment', form='Form', gallery='Photo gallery', share='Share buttons', search='Search box', youtube='YouTube video', map='Google Map', audio='Audio', vimeo='Vimeo video', lightbox='Lightbox image', newsfeed='News feed', slider='Slider / carousel', paypal='PayPal button',
                  rotator='Text rotator', accordion='Accordion (FAQs)', skills='Skills chart', imgzoom='Image zoom', spin360='360° viewer', bgvideo='Background video', popupform='Popup form', backtotop='Back to top', pageflip='Page flip',
                  beforeafter='Before / after', lbgallery='Lightbox gallery', tabs='Feature tabs', ticker='News ticker', videoplayer='Video player', portfolio='Portfolio grid',
                  panel='Panel')

def mk(t, x, y, w=None, h=None, **p):
    o = dict(id=uid(), type=t, x=x, y=y, rot=0, opacity=1.0, hidden=False, locked=False, link=None)
    o.update(copy.deepcopy(DEF[t]))
    if w is not None: o['w'] = w
    if h is not None: o['h'] = h
    o.update(p)
    return o

def slug(title, existing):
    base = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-') or 'page'
    name, i = base + '.html', 2
    while name in existing:
        name, i = f'{base}-{i}.html', i + 1
    return name

def index_section(p):
    # Generic section label from a page's file stem: the part before the first '-',
    # humanised. Flat hyphenated names (news-2024, about) thus group sensibly; any
    # site's page names produce usable sections without hard-coding.
    stem = re.sub(r'\.html?$', '', (p.get('file') or '').lower())
    head = stem.split('-', 1)[0] if '-' in stem else ''
    if not head or head in ('index',): return 'Main Pages'
    return re.sub(r'[-_]+', ' ', head).strip().title() or 'Main Pages'

def build_index_html(site, target_page_id=None):
    # Returns (html, count) — a grouped, hyperlinked site index as <p> lines using
    # wcpage:<id> links so they resolve both in-editor and on publish.
    groups = collections.OrderedDict()
    n = 0
    for p in site['pages']:
        if p['id'] == target_page_id: continue
        t = (p.get('title') or '').strip().lower()
        if t in ('index', 'sitemap') or 'site map' in t: continue
        groups.setdefault(index_section(p), []).append(p)
        n += 1
    def gkey(name):  # Main Pages first, then alphabetical
        return (0 if name == 'Main Pages' else 1, name.lower())
    lines = []
    for sec in sorted(groups, key=gkey):
        lines.append('<p><span style="font-size:22px; font-weight:bold; color:#0089c9;">%s</span></p>' % esc(sec))
        for p in sorted(groups[sec], key=lambda q: (q.get('title') or '').lower()):
            lines.append('<p>&#8226; <a href="wcpage:%s"><span style="text-decoration:underline; color:#0089c9;">%s</span></a></p>'
                         % (p['id'], esc(p.get('title') or p.get('file') or 'Page')))
    return ''.join(lines), n

def base_site(name, **kw):
    m = dict(id=uid(), name='Master A', bg='#ffffff', objects=[])
    s = dict(name=name, width=960, height=1100, bg='#ffffff', palette=[], masters=[m], pages=[], assets={})
    s.update(kw)
    add_page(s, 'Home', file='index.html')
    return s

def add_page(s, title, level=0, file=None, index=None, master=None):
    p = dict(id=uid(), title=title, file=file or slug(title, {q['file'] for q in s['pages']}),
             master=master or s['masters'][0]['id'], nav=True, level=level, height=None, bg='', objects=[])
    if index is None: s['pages'].append(p)
    else: s['pages'].insert(index, p)
    return p

def add_asset(site, data_uri):
    key = hashlib.sha1(data_uri.encode()).hexdigest()[:12]
    site.setdefault('assets', {})[key] = data_uri
    return key

# Dragging a thumbnail OUT of the Assets panel onto the page carries just the asset key
# under this private MIME type; dragging a picture file IN from another app carries file
# URLs (handled via picture_uri). These extensions are what we accept from outside drops.
ASSET_MIME = 'application/x-webcreator-asset'
IMG_DROP_EXTS = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.bmp', '.tif', '.tiff')

# ----------------------------------------------------------------------------
# Procedural artwork for the design templates (original, generated here)
# ----------------------------------------------------------------------------

def make_art(kind, cols, w=720, h=480):
    img = QImage(w, h, QImage.Format_RGB32)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing)
    c = [QColor(x) for x in cols]
    p.fillRect(0, 0, w, h, c[0]); p.setPen(Qt.NoPen)
    def wave(y0, amp, col):
        path = QPainterPath(); path.moveTo(0, y0)
        path.cubicTo(w * .3, y0 - amp, w * .6, y0 + amp, w, y0 - amp * .3)
        path.lineTo(w, h); path.lineTo(0, h); path.closeSubpath()
        p.setBrush(col); p.drawPath(path)
    if kind == 'waves':
        p.setBrush(c[3]); p.drawEllipse(QPointF(w * .76, h * .3), h * .15, h * .15)
        wave(h * .6, h * .16, c[2]); wave(h * .74, h * .12, c[1])
    elif kind == 'hills':
        p.setBrush(c[3]); p.drawEllipse(QPointF(w * .22, h * .3), h * .12, h * .12)
        for i, col in enumerate([c[2], c[1]]):
            path = QPainterPath(); y0 = h * (.58 + .14 * i); path.moveTo(0, h)
            path.lineTo(0, y0); path.quadTo(w * (.35 + .25 * i), y0 - h * .35, w, y0 + h * .05)
            path.lineTo(w, h); path.closeSubpath(); p.setBrush(col); p.drawPath(path)
    elif kind == 'blocks':
        p.setBrush(c[1]); p.drawRect(QRectF(w * .08, h * .18, w * .42, h * .64))
        p.setBrush(c[2]); p.drawRect(QRectF(w * .38, h * .38, w * .5, h * .44))
        p.setBrush(c[3]); p.drawEllipse(QPointF(w * .74, h * .26), h * .1, h * .1)
    elif kind == 'rings':
        for i, col in enumerate([c[1], c[2], c[3], c[0]]):
            r = h * (.42 - i * .1); p.setBrush(col); p.drawEllipse(QPointF(w * .5, h * .5), r, r)
    elif kind == 'grid':
        p.setPen(QPen(c[1], 3))
        for x in range(0, w, 60): p.drawLine(x, 0, x, h)
        for y in range(0, h, 60): p.drawLine(0, y, w, y)
        p.setPen(Qt.NoPen); p.setBrush(c[2]); p.drawEllipse(QPointF(w * .4, h * .55), h * .26, h * .2)
        p.setBrush(c[3]); p.drawEllipse(QPointF(w * .55, h * .45), 18, 18)
    elif kind == 'sun':
        p.setBrush(c[2]); p.drawEllipse(QPointF(w * .5, h * .62), h * .32, h * .32)
        p.setBrush(c[1]); p.drawRect(QRectF(0, h * .62, w, h * .38))
        p.setBrush(c[3]); p.drawRect(QRectF(0, h * .72, w, 6)); p.drawRect(QRectF(w * .2, h * .82, w * .6, 6))
    elif kind == 'stripes':
        for i in range(8):
            p.setBrush(c[1 + i % 3]); p.drawRect(QRectF(i * w / 8, h * (.2 + (i % 3) * .1), w / 8 - 10, h))
    p.end()
    ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); img.save(buf, 'PNG')
    return 'data:image/png;base64,' + bytes(ba.toBase64()).decode()


# ----------------------------------------------------------------------------
# Built-in Clip Art / Samples library (procedural, self-contained).
# Each motif is DRAWN here on a transparent canvas and registered as an ordinary
# picture asset (PNG data-URI), so it flows through the existing picture object →
# pixmap_for → publish_site pipeline unchanged and serialises correctly on publish.
# Grouped by theme for the Assets panel's "Samples" category.
# ----------------------------------------------------------------------------

# group label -> list of (key, display-name). Keys drive draw_clipart().
CLIPART_GROUPS = [
    ('Christmas',               [('xmas_tree', 'Christmas tree'), ('snowflake', 'Snowflake'),
                                 ('bauble', 'Bauble'), ('gift', 'Gift'), ('xmas_star', 'Star')]),
    ('Easter',                  [('easter_egg', 'Easter egg'), ('bunny', 'Bunny'),
                                 ('chick', 'Chick'), ('basket', 'Basket')]),
    ('Birthday',                [('balloon', 'Balloon'), ('cake', 'Cake'), ('party_hat', 'Party hat'),
                                 ('present', 'Present'), ('bunting', 'Bunting')]),
    ('Congratulations / New job',[('trophy', 'Trophy'), ('medal', 'Medal'),
                                 ('ribbon_banner', 'Ribbon banner'), ('briefcase', 'Briefcase')]),
    ('Certifications',          [('award_seal', 'Award seal'), ('laurel', 'Laurel wreath'),
                                 ('badge', 'Badge'), ('scroll', 'Scroll')]),
    ('Seasonal',                [('sun_motif', 'Sun'), ('heart', 'Heart')]),
]


def _ca_poly(p, pts, col):
    p.setPen(Qt.NoPen); p.setBrush(QColor(col))
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))


def draw_clipart(key, size=128):
    """Draw one clip-art motif to a transparent QPixmap `size`x`size`. Tasteful flat colours."""
    import math
    pm = QPixmap(size, size); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    S = size; u = S / 128.0   # draw on a 128 grid, scale by u
    def R(x, y, w, h): return QRectF(x * u, y * u, w * u, h * u)
    def P(x, y): return QPointF(x * u, y * u)
    def ell(cx, cy, rx, ry, col, pen=None, pw=0):
        p.setPen(QPen(QColor(pen), pw * u) if pen else Qt.NoPen)
        p.setBrush(QColor(col) if col else Qt.NoBrush); p.drawEllipse(QPointF(cx * u, cy * u), rx * u, ry * u)
    def rrect(x, y, w, h, r, col, pen=None, pw=0):
        p.setPen(QPen(QColor(pen), pw * u) if pen else Qt.NoPen)
        p.setBrush(QColor(col) if col else Qt.NoBrush); p.drawRoundedRect(R(x, y, w, h), r * u, r * u)
    def line(x1, y1, x2, y2, col, w=2):
        p.setPen(QPen(QColor(col), w * u, Qt.SolidLine, Qt.RoundCap)); p.drawLine(P(x1, y1), P(x2, y2))
    def poly(pts, col): _ca_poly(p, [(x * u, y * u) for x, y in pts], col)

    if key == 'xmas_tree':
        poly([(64, 20), (40, 56), (88, 56)], '#2e7d4f')
        poly([(64, 42), (34, 84), (94, 84)], '#2e7d4f')
        poly([(64, 66), (28, 108), (100, 108)], '#2e7d4f')
        rrect(58, 108, 12, 14, 1, '#7a5230')
        for cx, cy, c in ((52, 76, '#e4b64c'), (74, 70, '#d94f4f'), (60, 96, '#4f8fd9'), (80, 98, '#e4b64c')):
            ell(cx, cy, 3.4, 3.4, c)
        poly([(64, 8), (68, 18), (78, 18), (70, 25), (73, 35), (64, 29), (55, 35), (58, 25), (50, 18), (60, 18)], '#e4b64c')
    elif key == 'snowflake':
        p.save(); p.translate(64 * u, 64 * u)
        for _ in range(6):
            line(0, 0, 0, -46, '#4f8fd9', 4)
            line(0, -22, -11, -33, '#4f8fd9', 3); line(0, -22, 11, -33, '#4f8fd9', 3)
            line(0, -36, -8, -44, '#4f8fd9', 3); line(0, -36, 8, -44, '#4f8fd9', 3)
            p.rotate(60)
        p.restore(); ell(64, 64, 5, 5, '#2b6cb0')
    elif key == 'bauble':
        rrect(58, 18, 12, 10, 2, '#b8a24a'); line(64, 10, 64, 18, '#b8a24a', 3)
        ell(64, 70, 36, 36, '#d94f4f')
        p.setPen(QPen(QColor('#ffffff'), 2 * u)); p.setBrush(Qt.NoBrush)
        p.drawArc(R(40, 48, 48, 44), 20 * 16, 140 * 16)
        ell(52, 56, 7, 10, '#ffffff33')
    elif key == 'gift' or key == 'present':
        rrect(30, 54, 68, 58, 4, '#4f8fd9')
        p.setBrush(QColor('#e4b64c')); p.setPen(Qt.NoPen); p.drawRect(R(58, 54, 12, 58))
        p.drawRect(R(30, 74, 68, 12))
        poly([(64, 54), (46, 36), (52, 32), (64, 48)], '#e4b64c')
        poly([(64, 54), (82, 36), (76, 32), (64, 48)], '#e4b64c')
        ell(55, 42, 6, 8, '#e4b64c'); ell(73, 42, 6, 8, '#e4b64c')
    elif key == 'xmas_star':
        cx, cy, ro, ri = 64, 66, 48, 20
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5; rr = ro if i % 2 == 0 else ri
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        poly(pts, '#e4b64c')
    elif key == 'easter_egg':
        path = QPainterPath(); path.addEllipse(R(36, 30, 56, 72))
        p.setPen(Qt.NoPen); p.setBrush(QColor('#f3b6c9')); p.drawPath(path)
        p.setClipPath(path)
        p.setBrush(QColor('#8fc9e8')); p.drawRect(R(30, 52, 70, 10)); p.drawRect(R(30, 78, 70, 10))
        p.setPen(QPen(QColor('#ffffff'), 3 * u)); p.setBrush(Qt.NoBrush)
        for yy in (44, 70, 96):
            path2 = QPainterPath(); path2.moveTo(32 * u, yy * u)
            path2.cubicTo(48 * u, (yy - 8) * u, 80 * u, (yy + 8) * u, 96 * u, yy * u); p.drawPath(path2)
        p.setClipping(False)
    elif key == 'bunny':
        ell(50, 40, 9, 24, '#f0f0f3'); ell(78, 40, 9, 24, '#f0f0f3')
        ell(50, 40, 4, 14, '#f3b6c9'); ell(78, 40, 4, 14, '#f3b6c9')
        ell(64, 84, 28, 26, '#f0f0f3')
        ell(55, 80, 3.2, 3.2, '#333'); ell(73, 80, 3.2, 3.2, '#333')
        ell(64, 88, 3.4, 2.6, '#f3b6c9')
        p.setPen(QPen(QColor('#b7a9ad'), 1.4 * u))
        line(64, 90, 50, 94, '#b7a9ad', 1.2); line(64, 90, 50, 90, '#b7a9ad', 1.2)
        line(64, 90, 78, 94, '#b7a9ad', 1.2); line(64, 90, 78, 90, '#b7a9ad', 1.2)
    elif key == 'chick':
        ell(64, 74, 30, 28, '#f6d64a')
        ell(64, 46, 20, 19, '#f6d64a')
        ell(58, 44, 2.6, 2.6, '#333'); ell(70, 44, 2.6, 2.6, '#333')
        poly([(64, 48), (56, 54), (72, 54)], '#e08a2e')
        poly([(44, 92), (58, 86), (58, 98)], '#f6a623')
        poly([(84, 92), (70, 86), (70, 98)], '#f6a623')
    elif key == 'basket':
        poly([(28, 70), (100, 70), (92, 110), (36, 110)], '#b07a3c')
        p.setPen(QPen(QColor('#8a5e2a'), 2 * u))
        for x in range(34, 96, 10): line(x, 72, x - 4, 108, '#8a5e2a', 1.4)
        p.setPen(QPen(QColor('#7a5230'), 4 * u)); p.setBrush(Qt.NoBrush)
        p.drawArc(R(34, 36, 60, 48), 0, 180 * 16)
        for cx, cy, c in ((48, 66, '#f3b6c9'), (64, 62, '#8fc9e8'), (80, 66, '#f6d64a')):
            ell(cx, cy, 9, 7, c)
    elif key == 'balloon':
        ell(64, 50, 30, 36, '#d94f4f')
        ell(54, 38, 7, 10, '#ffffff44')
        poly([(64, 86), (60, 92), (68, 92)], '#a83b3b')
        p.setPen(QPen(QColor('#8a8f99'), 1.6 * u)); p.setBrush(Qt.NoBrush)
        path = QPainterPath(); path.moveTo(64 * u, 92 * u)
        path.cubicTo(74 * u, 104 * u, 54 * u, 112 * u, 64 * u, 122 * u); p.drawPath(path)
    elif key == 'cake':
        rrect(30, 70, 68, 40, 4, '#f3b6c9')
        rrect(30, 58, 68, 16, 4, '#ffffff')
        p.setPen(QPen(QColor('#d94f4f'), 2 * u)); p.setBrush(Qt.NoBrush)
        path = QPainterPath(); path.moveTo(30 * u, 66 * u)
        for i in range(4):
            x0 = 30 + i * 17
            path.cubicTo((x0 + 5) * u, 74 * u, (x0 + 12) * u, 74 * u, (x0 + 17) * u, 66 * u)
        p.drawPath(path)
        for cx in (44, 64, 84):
            line(cx, 40, cx, 58, '#4f8fd9', 2.4)
            poly([(cx, 32), (cx - 4, 40), (cx + 4, 40)], '#e4b64c')
    elif key == 'party_hat':
        poly([(64, 20), (40, 104), (88, 104)], '#4f8fd9')
        for i, c in enumerate(('#e4b64c', '#d94f4f', '#5bb85b')):
            yy = 44 + i * 20
            poly([(64 - (yy - 20) * 0.28, yy), (64 + (yy - 20) * 0.28, yy),
                  (64 + (yy - 14) * 0.28, yy + 6), (64 - (yy - 14) * 0.28, yy + 6)], c)
        ell(64, 18, 7, 7, '#d94f4f'); rrect(36, 104, 56, 8, 3, '#2b3a55')
    elif key == 'bunting':
        p.setPen(QPen(QColor('#8a8f99'), 1.6 * u)); p.setBrush(Qt.NoBrush)
        path = QPainterPath(); path.moveTo(10 * u, 36 * u); path.quadTo(64 * u, 64 * u, 118 * u, 36 * u); p.drawPath(path)
        cols = ['#d94f4f', '#4f8fd9', '#e4b64c', '#5bb85b', '#d94f4f']
        for i in range(5):
            x = 18 + i * 23; y = 38 + abs(i - 2) * 5
            poly([(x - 9, y), (x + 9, y), (x, y + 22)], cols[i])
    elif key == 'trophy':
        poly([(44, 28), (84, 28), (80, 58), (48, 58)], '#e4b64c')
        p.setPen(QPen(QColor('#c99a28'), 4 * u)); p.setBrush(Qt.NoBrush)
        p.drawArc(R(30, 30, 20, 26), 90 * 16, 160 * 16)
        p.drawArc(R(78, 30, 20, 26), -70 * 16, 160 * 16)
        rrect(60, 58, 8, 16, 1, '#c99a28')
        rrect(48, 74, 32, 8, 2, '#c99a28'); rrect(42, 82, 44, 10, 2, '#9c7a24')
    elif key == 'medal':
        line(52, 24, 60, 60, '#4f8fd9', 7); line(76, 24, 68, 60, '#d94f4f', 7)
        ell(64, 80, 26, 26, '#e4b64c'); ell(64, 80, 19, 19, '#f6d64a')
        cx, cy, ro, ri = 64, 80, 11, 5
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5; rr = ro if i % 2 == 0 else ri
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        poly(pts, '#c99a28')
    elif key == 'ribbon_banner':
        rrect(24, 44, 80, 30, 4, '#d94f4f')
        poly([(24, 44), (12, 58), (24, 72)], '#a83b3b')
        poly([(104, 44), (116, 58), (104, 72)], '#a83b3b')
        poly([(24, 74), (24, 88), (36, 74)], '#a83b3b')
        poly([(104, 74), (104, 88), (92, 74)], '#a83b3b')
    elif key == 'briefcase':
        rrect(28, 48, 72, 56, 5, '#7a5230')
        rrect(52, 36, 24, 16, 3, None, '#7a5230', 3)
        rrect(28, 68, 72, 8, 0, '#5e3f24')
        rrect(58, 70, 12, 8, 2, '#e4b64c')
    elif key == 'award_seal':
        cx, cy, ro, ri = 64, 56, 34, 28
        pts = []
        for i in range(24):
            a = i * math.pi / 12; rr = ro if i % 2 == 0 else ri
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        poly(pts, '#e4b64c'); ell(cx, cy, 22, 22, '#f6d64a')
        p.setPen(QPen(QColor('#c99a28'), 2 * u)); p.setBrush(Qt.NoBrush); p.drawEllipse(P(cx, cy), 22 * u, 22 * u)
        line(54, 86, 50, 112, '#d94f4f', 7); line(74, 86, 78, 112, '#4f8fd9', 7)
        p.setPen(QPen(QColor('#c99a28'), 3 * u)); p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPolygonF([P(55, 56), P(62, 64), P(74, 48)]))
    elif key == 'laurel':
        p.setPen(QPen(QColor('#5bb85b'), 3 * u)); p.setBrush(Qt.NoBrush)
        p.drawArc(R(34, 28, 60, 72), 40 * 16, 180 * 16)
        p.setBrush(QColor('#4a9e4a')); p.setPen(Qt.NoPen)
        import math as _m
        for side in (-1, 1):
            for i in range(6):
                a = _m.radians(120 + i * 18) * side if side > 0 else _m.radians(60 - i * 18)
                cx = 64 + side * (30 - i * 1.5); cy = 42 + i * 10
                p.save(); p.translate(cx * u, cy * u); p.rotate(side * (50 - i * 8))
                p.drawEllipse(QRectF(-3 * u, -6 * u, 6 * u, 12 * u)); p.restore()
        p.setPen(QPen(QColor('#c99a28'), 2 * u)); p.setBrush(Qt.NoBrush)
    elif key == 'badge':
        poly([(64, 18), (112, 46), (100, 104), (28, 104), (16, 46)], '#4f8fd9')
        poly([(64, 30), (100, 52), (90, 96), (38, 96), (28, 52)], '#6ea6e0')
        cx, cy, ro, ri = 64, 64, 22, 10
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5; rr = ro if i % 2 == 0 else ri
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        poly(pts, '#e4b64c')
    elif key == 'scroll':
        rrect(30, 30, 68, 68, 3, '#f3ead0')
        p.setPen(QPen(QColor('#7a5230'), 1.4 * u))
        for yy in (46, 56, 66, 76):
            line(42, yy, 86, yy, '#b7a68a', 1.2)
        ell(30, 36, 7, 12, '#c99a28'); ell(30, 92, 7, 12, '#c99a28')
        ell(98, 36, 7, 12, '#c99a28'); ell(98, 92, 7, 12, '#c99a28')
    elif key == 'sun_motif':
        p.save(); p.translate(64 * u, 64 * u)
        for _ in range(12):
            poly([(-3, -58), (3, -58), (0, -42)], '#f6a623'); p.rotate(30)
        p.restore(); ell(64, 64, 30, 30, '#f6d64a'); ell(64, 64, 30, 30, None, '#e4b64c', 2)
    elif key == 'heart':
        path = QPainterPath(); path.moveTo(64 * u, 102 * u)
        path.cubicTo(18 * u, 70 * u, 28 * u, 28 * u, 64 * u, 48 * u)
        path.cubicTo(100 * u, 28 * u, 110 * u, 70 * u, 64 * u, 102 * u)
        p.setPen(Qt.NoPen); p.setBrush(QColor('#d94f4f')); p.drawPath(path)
        p.setBrush(QColor('#ffffff33')); p.drawEllipse(R(44, 50, 14, 10))
    else:
        rrect(24, 24, 80, 80, 8, '#cccccc')
    p.end()
    return pm


def clipart_data_uri(key, size=256):
    pm = draw_clipart(key, size)
    ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); pm.save(buf, 'PNG')
    return 'data:image/png;base64,' + bytes(ba.toBase64()).decode()


# ----------------------------------------------------------------------------
# Design templates
# ----------------------------------------------------------------------------

SERIF, SANS = 'Noto Serif', 'Noto Sans'

def tpl_harbour():
    pal = ['#13324a', '#1f4e6e', '#e8dcc4', '#c2703d', '#f7f4ee', '#2b2b2b']
    s = base_site('Harbour & Co. Joinery', palette=pal)
    A = lambda k, cols: add_asset(s, make_art(k, cols))
    m = s['masters'][0]; m['bg'] = '#f7f4ee'
    home = s['pages'][0]
    about, serv, cont = add_page(s, 'About Us'), add_page(s, 'Services'), add_page(s, 'Contact')
    m['objects'] = [
        mk('shape', 0, 0, 960, 96, fill='#13324a'),
        mk('artistic', 40, 24, 320, 48, html='<p>Harbour &amp; Co.</p>', font=SERIF, size=34, color='#f7f4ee'),
        mk('nav', 430, 28, 490, 40, style='underline', align='right', color='#e8dcc4', accent='#c2703d', size=15),
        mk('shape', 0, 1020, 960, 80, fill='#13324a'),
        mk('text', 40, 1044, 880, 34, html='<p>© 2026 Harbour &amp; Co. Joinery · Unit 4, Quay Street · 01234 567890</p>', size=13, color='#e8dcc4', pad=0),
    ]
    home['objects'] = [
        mk('picture', 0, 96, 960, 380, src=A('waves', ['#1f4e6e', '#13324a', '#2c6a8f', '#e8dcc4'])),
        mk('artistic', 60, 230, 720, 74, html='<p>Joinery made to last</p>', font=SERIF, size=58, color='#ffffff'),
        mk('text', 60, 316, 560, 64, html='<p>Kitchens, staircases and restoration work, built by hand in our harbourside workshop.</p>', size=19, color='#f7f4ee', pad=0),
        mk('button', 60, 396, 200, 48, html='<p>See our services</p>', fill='#c2703d', link={'type': 'page', 'target': serv['id']}),
        mk('artistic', 60, 520, 400, 44, html='<p>What we do</p>', font=SERIF, size=30, color='#13324a'),
    ]
    cols = [('Fitted kitchens', 'Solid oak and painted tulipwood kitchens, designed around how you cook.', 'blocks'),
            ('Staircases', 'New staircases and careful repairs to old ones, from treads to handrails.', 'stripes'),
            ('Restoration', 'Sash windows, panelled doors and period details brought back to life.', 'sun')]
    for i, (t, d, k) in enumerate(cols):
        x = 60 + i * 300
        home['objects'] += [
            mk('picture', x, 580, 260, 170, src=A(k, ['#e8dcc4', '#1f4e6e', '#c2703d', '#13324a']), radius=4),
            mk('artistic', x, 766, 260, 30, html=f'<p>{t}</p>', font=SERIF, size=21, color='#13324a'),
            mk('text', x, 802, 260, 120, html=f'<p>{d}</p>', size=15, color='#2b2b2b', pad=0),
        ]
    about['objects'] = [
        mk('artistic', 60, 140, 400, 52, html='<p>About us</p>', font=SERIF, size=40, color='#13324a'),
        mk('text', 60, 212, 520, 380, size=16, color='#2b2b2b', pad=0, html=(
            '<p>We are a family workshop of five joiners on the harbour front. Everything we make is drawn, cut and finished in-house.</p>'
            '<p>We started out restoring sash windows for neighbours on the old quay. Twenty years later we build kitchens, staircases and furniture across the county, and we still restore windows.</p>'
            '<p>We use timber from managed forests and finish with oils and paints that are easy to repair.</p>')),
        mk('picture', 620, 212, 280, 360, src=A('rings', ['#e8dcc4', '#c2703d', '#1f4e6e', '#f7f4ee']), radius=4),
        mk('shape', 60, 640, 840, 150, fill='#e8dcc4', radius=4),
        mk('text', 96, 672, 768, 100, html='<p>“They rebuilt our staircase in a week and you would never know it wasn’t original.”</p>',
           font=SERIF, size=21, italic=True, color='#13324a', pad=0),
    ]
    serv['objects'] = [
        mk('artistic', 60, 140, 400, 52, html='<p>Services</p>', font=SERIF, size=40, color='#13324a'),
        mk('text', 60, 206, 700, 60, html='<p>Every job starts with a free visit and a written quote. Typical lead times and starting prices:</p>', size=16, pad=0),
        mk('table', 60, 280, 840, 230, size=15, head='#e8dcc4', stroke='#d3c7ad', cells=[
            ['Service', 'Typical lead time', 'From'], ['Fitted kitchens', '8–10 weeks', '£9,500'],
            ['Staircases', '6 weeks', '£4,200'], ['Sash window restoration', '2–3 weeks', '£650 per window'],
            ['Bespoke furniture', '4–6 weeks', '£1,200']]),
        mk('button', 60, 550, 200, 48, html='<p>Ask for a quote</p>', fill='#c2703d', link={'type': 'page', 'target': cont['id']}),
    ]
    cont['objects'] = [
        mk('artistic', 60, 140, 400, 52, html='<p>Contact</p>', font=SERIF, size=40, color='#13324a'),
        mk('text', 60, 212, 380, 200, size=16, pad=0, html=(
            '<p><b>Harbour &amp; Co. Joinery</b><br>Unit 4, Quay Street</p><p>Phone 01234 567890<br>Workshop open Monday to Friday, 8am to 5pm</p>')),
        mk('picture', 60, 420, 380, 260, src=A('grid', ['#e8dcc4', '#d3c7ad', '#1f4e6e', '#c2703d']), radius=4),
        mk('form', 520, 212, 380, 340, accent='#c2703d', fields=['Name', 'Email', 'Phone', 'Message'], submit='Send enquiry'),
    ]
    return s

def tpl_meadow():
    pal = ['#2f5d3a', '#6a9a4f', '#f1efe2', '#e3b23c', '#ffffff', '#26302a']
    s = base_site('Riverside Wellbeing Hub', palette=pal)
    A = lambda k, cols: add_asset(s, make_art(k, cols))
    m = s['masters'][0]; m['bg'] = '#f1efe2'
    home = s['pages'][0]
    groups, events, inv = add_page(s, 'Our Groups'), add_page(s, 'Events'), add_page(s, 'Get Involved')
    add_page(s, 'Volunteering', level=1)
    m['objects'] = [
        mk('artistic', 40, 28, 520, 46, html='<p>Riverside Wellbeing Hub</p>', font=SERIF, size=32, color='#2f5d3a'),
        mk('nav', 40, 92, 880, 42, style='pills', color='#26302a', accent='#2f5d3a', size=15, bold=True),
        mk('line', 40, 1010, 880, 2, stroke='#c9c5ad', strokeW=2),
        mk('text', 40, 1030, 880, 40, html='<p>Riverside Wellbeing Hub · Registered charity · The Old Boathouse, Mill Lane</p>', size=13, color='#4d5a50', pad=0),
    ]
    home['objects'] = [
        mk('picture', 40, 156, 880, 300, src=A('hills', ['#cfe0c3', '#6a9a4f', '#2f5d3a', '#e3b23c']), radius=16),
        mk('artistic', 40, 486, 520, 52, html='<p>Come as you are</p>', font=SERIF, size=40, color='#2f5d3a'),
        mk('text', 40, 548, 560, 140, size=17, color='#26302a', pad=0, html=(
            '<p>We run free, friendly groups for adults who want company, a change of scene or a bit of support. No referral needed: just turn up.</p>')),
        mk('button', 40, 680, 260, 50, html='<p>See this month’s events</p>', fill='#2f5d3a', radius=25, link={'type': 'page', 'target': events['id']}),
        mk('shape', 640, 486, 280, 230, fill='#ffffff', radius=16),
        mk('artistic', 664, 508, 240, 32, html='<p>Drop-in times</p>', font=SERIF, size=22, color='#2f5d3a'),
        mk('text', 664, 548, 240, 150, size=15, pad=0, html='<p>Tuesday 10am – 1pm<br>Thursday 1pm – 4pm<br>Saturday 10am – 12pm</p><p>Tea and biscuits always on.</p>'),
    ]
    gs = [('Gardening Club', 'Grow food and flowers in our riverside beds. Gloves and tools provided.'),
          ('Book Circle', 'One book a month, chosen together, talked about over coffee.'),
          ('Walking Group', 'An easy-paced hour along the river path, whatever the weather.'),
          ('Coffee & Chat', 'Our longest-running group: no plan, just good company.')]
    groups['objects'] = [mk('artistic', 40, 170, 500, 52, html='<p>Our groups</p>', font=SERIF, size=40, color='#2f5d3a')]
    for i, (t, d) in enumerate(gs):
        x, y = 40 + (i % 2) * 450, 250 + (i // 2) * 230
        groups['objects'] += [mk('shape', x, y, 430, 200, fill='#ffffff', radius=16),
                              mk('artistic', x + 24, y + 24, 380, 34, html=f'<p>{t}</p>', font=SERIF, size=24, color='#2f5d3a'),
                              mk('text', x + 24, y + 70, 380, 110, html=f'<p>{d}</p>', size=16, pad=0)]
    events['objects'] = [
        mk('artistic', 40, 170, 500, 52, html='<p>Events</p>', font=SERIF, size=40, color='#2f5d3a'),
        mk('table', 40, 250, 880, 260, size=15, head='#dfe8d6', stroke='#c9c5ad', cells=[
            ['Date', 'Group', 'Time', 'Where'], ['Tue 3rd', 'Coffee & Chat', '10am', 'Main room'],
            ['Thu 5th', 'Walking Group', '1pm', 'Meet at the gate'], ['Sat 7th', 'Gardening Club', '10am', 'Riverside beds'],
            ['Tue 10th', 'Book Circle', '11am', 'Library corner'], ['Thu 12th', 'Coffee & Chat', '1pm', 'Main room']]),
    ]
    inv['objects'] = [
        mk('artistic', 40, 170, 500, 52, html='<p>Get involved</p>', font=SERIF, size=40, color='#2f5d3a'),
        mk('text', 40, 240, 420, 220, size=16, pad=0, html='<p>Volunteers make the hub work. Lend a hand for an hour a week or help at a single event.</p><p>Leave your details and we will be in touch.</p>'),
        mk('form', 500, 240, 420, 360, accent='#2f5d3a', fields=['Name', 'Email', 'How would you like to help?'], submit='Send'),
    ]
    s['pages'][-1]['objects'] = [
        mk('artistic', 40, 170, 500, 52, html='<p>Volunteering</p>', font=SERIF, size=40, color='#2f5d3a'),
        mk('text', 40, 240, 600, 120, size=16, pad=0, html='<p>Roles include welcoming, group leading, gardening and making the tea.</p>')]
    return s

def tpl_folio():
    pal = ['#16181a', '#26292c', '#f2efe9', '#d9a441', '#8a9096', '#ffffff']
    s = base_site('Rowan Ellis Illustration', palette=pal, bg='#16181a')
    A = lambda k, cols: add_asset(s, make_art(k, cols))
    m = s['masters'][0]; m['bg'] = '#16181a'
    work = s['pages'][0]; work['title'] = 'Work'
    about, cont = add_page(s, 'About'), add_page(s, 'Contact')
    m['objects'] = [
        mk('artistic', 48, 40, 360, 40, html='<p>Rowan Ellis</p>', font=SANS, size=28, color='#f2efe9'),
        mk('nav', 520, 40, 392, 40, style='plain', align='right', color='#8a9096', accent='#d9a441', size=15),
        mk('text', 48, 1040, 864, 30, html='<p>Illustration for books, packaging and editorial · © 2026</p>', size=13, color='#8a9096', pad=0),
    ]
    kinds = ['rings', 'sun', 'blocks', 'waves', 'stripes', 'hills']
    palettes = [['#26292c', '#d9a441', '#f2efe9', '#c4553a'], ['#2d3b4a', '#1c2630', '#d9a441', '#f2efe9'],
                ['#f2efe9', '#26292c', '#d9a441', '#c4553a'], ['#1e3a3a', '#2f5d5d', '#4d8a7d', '#d9a441'],
                ['#f2efe9', '#c4553a', '#26292c', '#d9a441'], ['#3a2f45', '#6b4f7a', '#2a2233', '#d9a441']]
    titles = ['Night Garden', 'Low Tide', 'Paper City', 'Under the Pier', 'Market Day', 'Hill Fort']
    work['objects'] = [mk('artistic', 48, 120, 860, 70, html='<p>Pictures that tell the story.</p>', font=SERIF, size=48, color='#f2efe9', bold=False)]
    for i in range(6):
        x, y = 48 + (i % 3) * 296, 230 + (i // 3) * 380
        work['objects'] += [mk('picture', x, y, 272, 300, src=A(kinds[i], palettes[i])),
                            mk('text', x, y + 312, 272, 36, html=f'<p>{titles[i]}</p>', size=15, color='#f2efe9', pad=0)]
    about['objects'] = [
        mk('artistic', 48, 120, 600, 60, html='<p>About</p>', font=SERIF, size=48, color='#f2efe9', bold=False),
        mk('text', 48, 210, 520, 300, size=17, color='#d8d4cc', pad=0, html=(
            '<p>I draw with ink and gouache, then finish digitally. Most of my work is for picture books and food packaging.</p>'
            '<p>Recent clients include independent publishers, a cider maker and a city museum.</p>')),
        mk('picture', 620, 210, 292, 360, src=A('rings', ['#26292c', '#c4553a', '#d9a441', '#16181a'])),
    ]
    cont['objects'] = [
        mk('artistic', 48, 120, 600, 60, html='<p>Say hello</p>', font=SERIF, size=48, color='#f2efe9', bold=False),
        mk('text', 48, 210, 520, 80, html='<p>For commissions and availability, email me. I usually reply within two working days.</p>', size=17, color='#d8d4cc', pad=0),
        mk('button', 48, 310, 240, 50, html='<p>studio@rowanellis.example</p>', fill='#d9a441', color='#16181a', radius=0,
           link={'type': 'email', 'target': 'studio@rowanellis.example'}),
    ]
    return s

def tpl_blank(name='My Site', width=960, height=1100):
    s = base_site(name, width=width, height=height,
                  palette=['#1f2a30', '#2a7d6b', '#f4f1ea', '#e0a43a', '#ffffff', '#5d6a71'])
    s['masters'][0]['objects'] = [mk('nav', 40, 30, min(600, width - 80), 40)]
    return s

TEMPLATES = [('Harbour', 'Small business', tpl_harbour), ('Meadow', 'Community group', tpl_meadow),
             ('Folio', 'Portfolio', tpl_folio)]

# ----------------------------------------------------------------------------
# The 89 templates WebPlus X8 shipped
# ----------------------------------------------------------------------------
# serif-templates.json carries what Serif's own Startup Assistant needed to
# offer a template and nothing more: each one's page tree — the names, the
# filenames they publish as, and which page hangs off which — and the colour
# schemes its picker offered, with their twelve colours.
#
# It carries no artwork, no copy and no objects, because this app is a
# recreation and not a copy: the structure is Serif's, every page below is
# drawn here, from this file, in the scheme you pick. A site you start from
# Active gets Active's nine pages with Active's filenames in Active 01's
# colours, and then it is yours.

SERIF_CATALOGUE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'serif-templates.json')
_HERE = os.path.dirname(os.path.abspath(__file__))
QUICKSTART_GUIDE = next((p for p in (os.path.join(_HERE,'quickstart.pdf'), os.path.join(_HERE,'quickstart.html')) if os.path.isfile(p)), os.path.join(_HERE,'quickstart.pdf'))
MANUAL_GUIDE = next((p for p in (os.path.join(_HERE,'manual.pdf'), os.path.join(_HERE,'manual.html')) if os.path.isfile(p)), os.path.join(_HERE,'manual.pdf'))
BANNER_IMG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'banner.png')
_SERIF = None

def serif_catalogue():
    """The shipped catalogue, read once. An empty dict if it isn't there."""
    global _SERIF
    if _SERIF is None:
        try:
            with open(SERIF_CATALOGUE, encoding='utf-8') as fh:
                _SERIF = json.load(fh)
        except Exception:
            _SERIF = {}
    return _SERIF

def serif_tree(chooser_only=True):
    """[(category, [(surface, [row, ...]), ...]), ...] in the catalogue's order.

    ``chooser_only`` leaves out the eleven Sample documents, which Serif
    catalogued but never offered as something to start a site from.
    """
    out = []
    for row in serif_catalogue().get('templates', []):
        if chooser_only and not row.get('in_chooser'):
            continue
        cat, surf = row.get('category', ''), row.get('surface', '')
        if not out or out[-1][0] != cat:
            out.append((cat, []))
        surfaces = out[-1][1]
        if not surfaces or surfaces[-1][0] != surf:
            surfaces.append((surf, []))
        surfaces[-1][1].append(row)
    return out

#: What a catalogue category is called in the file list. The catalogue keeps
#: the name the disc used; the chooser shows the short one.
CATEGORY_LABELS = {'WebPlus X8 Pro Templates': 'Pro Templates'}

def category_label(cat):
    return CATEGORY_LABELS.get(cat, cat)

def serif_row(key):
    return next((r for r in serif_catalogue().get('templates', []) if r.get('key') == key), None)

def serif_schemes(row):
    """What the scheme picker offers: the template's own first, then the 21."""
    cat = serif_catalogue()
    return list(row.get('schemes') or []) + list(cat.get('generic_schemes') or [])

def serif_pages(row):
    """The page tree in tree order, which is not the order it is stored in.

    Four of the 89 — Bygone, Doodle, Eco, Quote — keep their nine Product
    sub-pages after Terms & Conditions, because that is the order Serif saved
    the spreads in. ``parent`` is what actually says which page a sub-page
    hangs off, and the Site tab nests by position, so walk the tree: each
    page, then its children, before the next one at its own level.
    """
    pages = list(row.get('pages') or [])
    kids = {}
    for i, p in enumerate(pages):
        kids.setdefault(p.get('parent', -1), []).append(i)
    out, seen = [], set()

    def walk(i, depth):
        if i in seen:
            return                                  # a loop; none on the disc has one
        seen.add(i)
        p = dict(pages[i]); p['depth'] = depth
        out.append(p)
        for child in kids.get(i, []):
            walk(child, depth + 1)

    for i in kids.get(-1, []):
        walk(i, 0)
    for i in range(len(pages)):                     # an orphan beats a lost page
        if i not in seen:
            walk(i, 0)
    return out

# --- scheme colours -> the roles a page layout actually needs ----------------
# Serif's twelve are numbered, not named, and what each number does is up to
# the template using it. So the roles are read off the colours themselves —
# the lightest is the paper, the darkest is the ink, the one with the most
# colour in it is the accent. Every one of the 138 schemes gets a usable
# answer that way, which guessing at Serif's intent would not give.

def _lum(c):
    col = QColor(c)
    f = lambda v: v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
    return .2126 * f(col.redF()) + .7152 * f(col.greenF()) + .0722 * f(col.blueF())

def _chroma(c):
    col = QColor(c)
    v = [col.red(), col.green(), col.blue()]
    return (max(v) - min(v)) / 255.0

def shade(c, pct):
    col = QColor(c)
    return (col.lighter(100 + pct) if pct > 0 else col.darker(100 - pct)).name()

def _ink_on(c):
    return '#ffffff' if _lum(c) < .45 else '#1b1b1b'

def scheme_roles(cols):
    uniq = list(dict.fromkeys(QColor(c).name() for c in (cols or []) if QColor(c).isValid()))
    if not uniq:
        uniq = ['#ffffff', '#3a3a3a', '#2a7d6b']
    by_lum = sorted(uniq, key=_lum)
    lights = [c for c in by_lum if _lum(c) >= .5] or [by_lum[-1]]
    darks = [c for c in by_lum if _lum(c) < .5] or [by_lum[0]]
    page = lights[-1]
    panel = lights[-2] if len(lights) > 1 else shade(page, -5)
    rule = lights[0] if len(lights) > 2 else shade(page, -14)
    mids = [c for c in uniq if .03 <= _lum(c) <= .7] or uniq
    accent = max(mids, key=lambda c: (round(_chroma(c), 2), -abs(_lum(c) - .22)))
    rest = [c for c in darks if c != accent] or darks
    bar = max(rest, key=_lum)
    ink = min(rest, key=_lum)
    if _lum(ink) > .3:
        ink = shade(bar, -40)
    return dict(page=page, panel=panel, rule=rule, bar=bar, barInk=_ink_on(bar),
                ink=ink, head=bar if _lum(bar) < .4 else ink,
                accent=accent, accentInk=_ink_on(accent),
                mute=shade(ink, 45) if _lum(ink) < .4 else shade(ink, -20))

# --- placeholder copy, varied per template so no two read the same ----------

def _pick(seq, key, salt=0):
    # 37 is prime and bigger than every list below, so a step of it never
    # lands back on the same entry — three cards on one page read as three.
    return seq[(sum(ord(c) for c in key) + salt * 37) % len(seq)]

SERIF_TAGLINE = [
    'Made properly, made to last', 'Everything in one place', 'Good work, close to home',
    'Simple, honest, done right', 'A warm welcome awaits', 'One thing, done well',
    'Clear advice and fair prices', 'Built around what you need',
]
SERIF_INTRO = [
    'This is the opening paragraph of your home page. Say who you are and what you do, in one or two plain sentences — it is the first thing anybody reads.',
    'Replace this with a short welcome. Visitors want to know what you offer and whether they are in the right place, and nothing else yet.',
    'A few lines here about what you do and who you do it for. Keep it short; the pages behind this one have room for the detail.',
    'Write your introduction here. One idea per sentence reads best on a screen, and the menu above takes people wherever they need to go next.',
]
SERIF_BODY = [
    'This is a text frame. Click it twice to type in it, and drag its handles to change its shape — the words reflow to fit.',
    'Everything on this page is an object you can move, resize or delete. Nothing here is fixed, and nothing is locked.',
    'The header and the menu live on a master page, so changing them once changes them on every page of the site.',
    'Add your own pictures with Insert ▸ Picture, or drop an image file straight onto the page.',
    'When the site reads the way you want it, File ▸ Publish writes plain HTML into a folder you can upload anywhere.',
]
SERIF_CARDS = [
    ('What we do', 'A short description of your main service or product, and who it suits.'),
    ('How it works', 'Three or four lines on what happens after someone gets in touch.'),
    ('Why us', 'What you do differently. Specifics read better here than adjectives.'),
    ('Get started', 'Tell people the one next step you want them to take, and make it easy.'),
    ('Where we are', 'Your area, your opening times, and how to find you.'),
    ('Who we help', 'The kind of customer, client or member you are looking for.'),
]
SERIF_ART = ['waves', 'hills', 'blocks', 'rings', 'grid', 'sun', 'stripes']

SERIF_KINDS = (
    (r'contact|enquir|e-?mail|find us|get in touch|book|reserv', 'contact'),
    (r'galler|photo|picture|portfolio|our work|showcase|image', 'gallery'),
    (r'price|rate|tariff|menu|package|plan|fee|cost|timetable|schedule|opening', 'table'),
    (r'product|service|room|class|course|treatment|what we do|facilit|range|shop', 'cards'),
    (r'term|privacy|condition|cookie|legal|disclaimer|policy', 'legal'),
    (r'link|resource|partner|supplier|useful', 'links'),
    (r'news|blog|article|event|diary|journal|update|press|offer', 'news'),
    (r'faq|question|help|support', 'faq'),
)

def serif_kind(name, index):
    if index == 0:
        return 'home'
    low = (name or '').lower()
    for pattern, kind in SERIF_KINDS:
        if re.search(pattern, low):
            return kind
    return 'about'

class _Flow:
    """Stack objects down a column and remember where the bottom got to."""

    def __init__(self, objects, x, y, w, gap=22):
        self.o, self.x, self.y, self.w, self.gap = objects, x, y, w, gap

    def add(self, kind, h, **kw):
        w = kw.pop('w', self.w)
        obj = mk(kind, kw.pop('x', self.x), self.y, w, h, **kw)
        self.o.append(obj)
        self.y += h + self.gap
        return obj

    def at(self, kind, x, y, w, h, **kw):
        obj = mk(kind, x, y, w, h, **kw)
        self.o.append(obj)
        self.y = max(self.y, y + h + self.gap)
        return obj

    def heading(self, text, C, size):
        return self.add('artistic', int(size * 1.35), html=f'<p>{H.escape(text)}</p>',
                        font=SERIF, size=size, color=C['head'], bold=False)

def serif_site(row, scheme=None):
    """Build an editable site from one catalogue row, in one colour scheme."""
    cat = serif_catalogue()
    offered = serif_schemes(row)
    if scheme not in offered:
        scheme = offered[0] if offered else None
    C = scheme_roles(cat.get('schemes', {}).get(scheme) or [])
    key = row.get('key') or row.get('name') or 'template'
    brand = row.get('name') or 'My Site'
    mobile = 'Mobile' in (row.get('surface') or '')
    W = 480 if mobile else 960
    M = 20 if mobile else 40
    CW = W - 2 * M
    top = 150 if mobile else 128

    s = base_site(brand, width=W, bg=C['page'],
                  palette=[C['bar'], C['accent'], C['page'], C['panel'], C['ink'], C['rule']])
    s['pages'] = []
    s['serif'] = {'key': key, 'name': brand, 'scheme': scheme,
                  'category': row.get('category', ''), 'surface': row.get('surface', '')}
    for p in serif_pages(row):
        add_page(s, p.get('name') or 'Page', level=max(0, int(p.get('depth') or 0)),
                 file=p.get('file') or None)
    if not s['pages']:
        add_page(s, 'Home', file='index.html')

    A = lambda i, light=False: add_asset(s, make_art(
        _pick(SERIF_ART, key, i),
        [C['panel'] if light else C['bar'], shade(C['bar'], 25 if light else -25),
         C['accent'], C['page']], 720, 480))
    title_size = 30 if mobile else 46
    head_size = 24 if mobile else 36

    second = s['pages'][1] if len(s['pages']) > 1 else None
    for i, page in enumerate(s['pages']):
        kind = serif_kind(page['title'], i)
        f = _Flow(page['objects'], M, top, CW)
        if kind == 'home':
            f.add('picture', 200 if mobile else 330, src=A(0), radius=4)
            f.add('artistic', int(title_size * 1.4), html=f'<p>{H.escape(brand)}</p>',
                  font=SERIF, size=title_size, color=C['head'], bold=False)
            f.add('text', 46 if mobile else 38, pad=0, size=17 if mobile else 20,
                  color=C['mute'], html=f"<p>{_pick(SERIF_TAGLINE, key)}</p>")
            f.add('text', 150 if mobile else 92, pad=0, size=15 if mobile else 17,
                  color=C['ink'], html=f'<p>{_pick(SERIF_INTRO, key)}</p>')
            btn = f.add('button', 48, w=min(CW, 240), html='<p>Find out more</p>',
                        fill=C['accent'], color=C['accentInk'], radius=4)
            if second:
                btn['link'] = {'type': 'page', 'target': second['id']}
            cards = [_pick(SERIF_CARDS, key, n) for n in range(3)]
            cw = CW if mobile else (CW - 2 * 24) // 3
            y0 = f.y
            for n, (t, d) in enumerate(cards):
                x = M if mobile else M + n * (cw + 24)
                y = y0 + (n * 330 if mobile else 0)
                f.at('picture', x, y, cw, 160, src=A(n + 1, light=True), radius=4)
                f.at('artistic', x, y + 176, cw, 30, html=f'<p>{H.escape(t)}</p>',
                     font=SERIF, size=20, color=C['head'], bold=False)
                f.at('text', x, y + 212, cw, 100, pad=0, size=15, color=C['ink'],
                     html=f'<p>{H.escape(d)}</p>')
        else:
            f.heading(page['title'], C, head_size)
            if kind == 'about':
                paras = ''.join(f'<p>{_pick(SERIF_BODY, key, n + i)}</p>' for n in range(3))
                if mobile:
                    f.add('text', 230, pad=0, size=15, color=C['ink'], html=paras)
                    f.add('picture', 200, src=A(i + 2, light=True), radius=4)
                else:
                    tw = int(CW * .56)
                    f.at('text', M, f.y, tw, 300, pad=0, size=16, color=C['ink'], html=paras)
                    f.at('picture', M + tw + 32, f.y, CW - tw - 32, 300,
                         src=A(i + 2, light=True), radius=4)
            elif kind == 'gallery':
                f.add('text', 50, pad=0, size=15, color=C['mute'],
                      html='<p>Replace these with your own pictures — Insert ▸ Picture, or drop an image file onto the page.</p>')
                across = 2 if mobile else 3
                tw = (CW - (across - 1) * 18) // across
                y0 = f.y
                for n in range(6):
                    f.at('picture', M + (n % across) * (tw + 18),
                         y0 + (n // across) * (int(tw * .72) + 18), tw, int(tw * .72),
                         src=A(n + i, light=n % 2 == 0), radius=4)
            elif kind == 'table':
                f.add('text', 50, pad=0, size=15, color=C['ink'],
                      html='<p>Type over these cells, and use Table ▸ Insert Row to add more.</p>')
                f.add('table', 200, size=14, color=C['ink'], fill=C['page'],
                      head=C['panel'], stroke=C['rule'],
                      cells=[['Item', 'Detail', 'From'],
                             ['First item', 'What it includes', '£00'],
                             ['Second item', 'What it includes', '£00'],
                             ['Third item', 'What it includes', '£00'],
                             ['Fourth item', 'What it includes', '£00']])
            elif kind == 'cards':
                f.add('text', 50, pad=0, size=15, color=C['ink'],
                      html='<p>One panel each. Copy a panel and its text to add another.</p>')
                across = 1 if mobile else 2
                tw = (CW - (across - 1) * 24) // across
                y0 = f.y
                for n in range(4):
                    x = M + (n % across) * (tw + 24)
                    y = y0 + (n // across) * 190
                    t, d = _pick(SERIF_CARDS, key, n + 2)
                    f.at('shape', x, y, tw, 170, fill=C['panel'], radius=4)
                    f.at('artistic', x + 20, y + 20, tw - 40, 30, html=f'<p>{H.escape(t)}</p>',
                         font=SERIF, size=20, color=C['head'], bold=False)
                    f.at('text', x + 20, y + 58, tw - 40, 96, pad=0, size=15, color=C['ink'],
                         html=f'<p>{H.escape(d)}</p>')
            elif kind == 'contact':
                if mobile:
                    f.add('text', 150, pad=0, size=15, color=C['ink'], html=(
                        f'<p><b>{H.escape(brand)}</b><br>Your address here</p>'
                        '<p>Phone 01234 567890<br>Open Monday to Friday</p>'))
                    f.add('form', 320, accent=C['accent'], color=C['ink'],
                          fields=['Name', 'Email', 'Message'], submit='Send')
                else:
                    tw = int(CW * .44)
                    f.at('text', M, f.y, tw, 180, pad=0, size=16, color=C['ink'], html=(
                        f'<p><b>{H.escape(brand)}</b><br>Your address here</p>'
                        '<p>Phone 01234 567890<br>Open Monday to Friday</p>'))
                    f.at('picture', M, f.y + 200, tw, 200, src=A(i, light=True), radius=4)
                    f.at('form', M + tw + 32, f.y, CW - tw - 32, 340, accent=C['accent'],
                         color=C['ink'], fields=['Name', 'Email', 'Phone', 'Message'],
                         submit='Send enquiry')
            elif kind == 'news':
                f.add('text', 46, pad=0, size=15, color=C['mute'],
                      html='<p>Newest at the top. Each entry is a heading and a text frame.</p>')
                for n in range(4):
                    f.add('artistic', 28, html=f'<p>Headline {n + 1}</p>', font=SERIF,
                          size=19, color=C['head'], bold=False)
                    f.add('text', 62, pad=0, size=15, color=C['ink'],
                          html=f'<p>{_pick(SERIF_BODY, key, n + i + 1)}</p>')
                    f.add('line', 2, stroke=C['rule'], strokeW=1)
            elif kind == 'faq':
                for n in range(4):
                    f.add('artistic', 26, html=f'<p>A question people ask ({n + 1})</p>',
                          font=SERIF, size=18, color=C['accent'], bold=False)
                    f.add('text', 60, pad=0, size=15, color=C['ink'],
                          html=f'<p>{_pick(SERIF_BODY, key, n + i)}</p>')
            elif kind == 'links':
                f.add('text', 46, pad=0, size=15, color=C['ink'],
                      html='<p>Select a line and use Insert ▸ Hyperlink to point it somewhere.</p>')
                for n in range(5):
                    f.add('text', 44, pad=0, size=16, color=C['accent'], underline=True,
                          html=f'<p>A useful link ({n + 1})</p>')
            else:                                     # legal
                f.add('text', 420, pad=0, size=14, color=C['ink'], html=''.join(
                    f'<p>{_pick(SERIF_BODY, key, n)}</p>' for n in range(5)) + (
                    '<p>This page is a placeholder. Write your own terms, or delete the '
                    'page from the Site tab if you do not need it.</p>'))

    bottom = max([max([o['y'] + o['h'] for o in p['objects']], default=0) for p in s['pages']],
                 default=0)
    s['height'] = int(max(900, bottom + (150 if mobile else 170)))

    m = s['masters'][0]
    m['bg'] = C['page']
    fy = s['height'] - (92 if mobile else 96)
    if mobile:
        m['objects'] = [
            mk('shape', 0, 0, W, 108, fill=C['bar']),
            mk('artistic', M, 22, CW, 34, html=f'<p>{H.escape(brand)}</p>', font=SERIF,
               size=24, color=C['barInk'], bold=False),
            mk('nav', M, 66, CW, 32, style='pills', align='center', size=13, color=C['barInk'],
               accent=C['accent'], accentInk=C['accentInk']),
            mk('line', M, fy, CW, 2, stroke=C['rule'], strokeW=2),
            mk('text', M, fy + 16, CW, 54, pad=0, size=12, color=C['mute'],
               html=f'<p>© {H.escape(brand)}. Made with just a... WEBcreator.</p>'),
        ]
    else:
        m['objects'] = [
            mk('shape', 0, 0, W, 96, fill=C['bar']),
            mk('artistic', M, 26, 380, 44, html=f'<p>{H.escape(brand)}</p>', font=SERIF,
               size=30, color=C['barInk'], bold=False),
            mk('nav', W - M - 480, 28, 480, 40, style='underline', align='right', size=15,
               color=C['barInk'], accent=C['accent'], accentInk=C['accentInk']),
            mk('shape', 0, fy, W, 96, fill=C['bar']),
            mk('text', M, fy + 24, CW, 48, pad=0, size=13, color=C['barInk'],
               html=f'<p>© {H.escape(brand)} · Your address here · 01234 567890</p>'),
        ]
    return s

# ----------------------------------------------------------------------------
# Painting objects (canvas, thumbnails)
# ----------------------------------------------------------------------------

_PIX = {}
_YT_THUMBS = {}   # YouTube video id -> QPixmap poster (for the editor canvas; None while in-flight/failed)
def pixmap_for(site, key):
    src = site.get('assets', {}).get(key)
    if not src: return None
    if key not in _PIX:
        pm = QPixmap(); pm.loadFromData(QByteArray.fromBase64(src.split(',', 1)[1].encode()))
        _PIX[key] = pm
    return _PIX[key]


# ---- image watermarking on publish (WebPlus "Watermarking") -----------------
# site['watermark'] = {enabled, kind:'text'|'image', text, src:<asset key of logo>,
#   pos:'br'|'bl'|'tr'|'tl'|'center'|'tile', opacity:0..100, scale:0..100, color:'#hex'}.
# Applied ONLY to the published copies on disk (never to site['assets']); the caller
# feeds in a decoded QImage and we return a NEW watermarked QImage (leaving the input
# untouched). We skip tiny/icon art by size so logos/buttons aren't stamped — see
# watermark_applies(). Text paints with drawText; image paints the scaled logo.

WATERMARK_MIN = 200  # size heuristic: only stamp "real" photos whose min(w,h) >= this

def watermark_applies(img):
    """True only for content-sized images — skip icons, buttons, small generated art."""
    return img is not None and not img.isNull() and min(img.width(), img.height()) >= WATERMARK_MIN

def _wm_logo_image(wm, site):
    """Decode the logo asset (if any) referenced by wm['src'] into a QImage, else None."""
    if not site: return None
    src = (site.get('assets', {}) or {}).get(wm.get('src'))
    if not src or ',' not in src: return None
    im = QImage()
    im.loadFromData(QByteArray.fromBase64(src.split(',', 1)[1].encode()))
    return None if im.isNull() else im

def apply_watermark(img, wm, site=None):
    """Composite the configured watermark onto a copy of QImage `img`; return the copy.
    Never mutates the input. `site` is needed only to resolve an image/logo watermark's
    asset. Positions: tl/tr/bl/br corners, center, or tile (repeat across the image)."""
    if img is None or img.isNull() or not wm or not wm.get('enabled'):
        return img
    out = img.convertToFormat(QImage.Format_ARGB32)          # a fresh editable copy
    W, H = out.width(), out.height()
    opacity = max(0.0, min(1.0, wm.get('opacity', 55) / 100.0))
    pos = wm.get('pos', 'br'); margin = max(8, int(min(W, H) * 0.03))
    p = QPainter(out); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setOpacity(opacity)
    try:
        if wm.get('kind') == 'image':
            logo = _wm_logo_image(wm, site)
            if logo is None or logo.isNull():
                p.end(); return out                           # nothing to stamp
            scale = max(1, min(100, int(wm.get('scale', 25)))) / 100.0
            tw = max(1, int(W * scale)); th = max(1, int(logo.height() * tw / max(1, logo.width())))
            stamp = logo.scaled(tw, th, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            tw, th = stamp.width(), stamp.height()
            if pos == 'tile':
                step_x = tw + margin; step_y = th + margin; y = margin
                while y < H:
                    x = margin
                    while x < W:
                        p.drawImage(x, y, stamp); x += step_x
                    y += step_y
            else:
                x, y = _wm_xy(pos, W, H, tw, th, margin)
                p.drawImage(x, y, stamp)
        else:  # text watermark
            text = (wm.get('text') or '').strip() or '© '
            col = QColor(wm.get('color', '#ffffff')); col.setAlpha(255)
            p.setPen(col)
            f = QFont('Arial'); scale = max(1, min(100, int(wm.get('scale', 25)))) / 100.0
            # font height scales with the image: scale% maps ~1.5%..30% of min dimension
            px = max(10, int(min(W, H) * (0.015 + scale * 0.12))); f.setPixelSize(px); f.setBold(True)
            p.setFont(f); fm = p.fontMetrics()
            tw = fm.horizontalAdvance(text); th = fm.height()
            if pos == 'tile':
                step_x = tw + margin * 3; step_y = th + margin * 3; y = margin + fm.ascent()
                while y < H + th:
                    x = margin
                    while x < W:
                        p.drawText(x, y, text); x += step_x
                    y += step_y
            else:
                x, y = _wm_xy(pos, W, H, tw, th, margin)
                p.drawText(x, y + fm.ascent(), text)
    finally:
        if p.isActive(): p.end()
    return out

def _wm_xy(pos, W, H, tw, th, margin):
    """Top-left pixel for a tw×th stamp placed in corner/center `pos`."""
    x = margin if pos in ('tl', 'bl') else (W - tw - margin if pos in ('tr', 'br') else (W - tw) // 2)
    y = margin if pos in ('tl', 'tr') else (H - th - margin if pos in ('bl', 'br') else (H - th) // 2)
    return max(0, x), max(0, y)


# ---- in-app picture adjustments (PhotoPlus-style, via Pillow) ----
try:
    from PIL import Image as _PILImage, ImageEnhance as _PILEnh, ImageOps as _PILOps, ImageFilter as _PILFilt
    _HAS_PIL = True
except Exception:
    _HAS_PIL = False

def _q2pil(img):
    im = img.convertToFormat(QImage.Format_RGBA8888)
    return _PILImage.frombytes('RGBA', (im.width(), im.height()), im.constBits().tobytes())

def _pil2q(pil):
    if pil.mode != 'RGBA': pil = pil.convert('RGBA')
    d = pil.tobytes('raw', 'RGBA')
    return QImage(d, pil.width, pil.height, QImage.Format_RGBA8888).convertToFormat(QImage.Format_ARGB32).copy()

def _pil_keepA(src, rgb):
    return _PILImage.merge('RGBA', rgb.convert('RGB').split() + (src.split()[3],))

PIC_ADJUST = [
    ('Auto Contrast', lambda p: _pil_keepA(p, _PILOps.autocontrast(p.convert('RGB'), cutoff=1))),
    ('Greyscale', lambda p: _pil_keepA(p, _PILOps.grayscale(p).convert('RGB'))),
    ('Sepia', lambda p: _pil_keepA(p, _PILOps.colorize(_PILOps.grayscale(p), black=(30, 16, 8), white=(255, 240, 200), mid=(150, 110, 70)))),
    ('Invert (Negative)', lambda p: _pil_keepA(p, _PILOps.invert(p.convert('RGB')))),
    (None, None),
    ('Brighter', lambda p: _pil_keepA(p, _PILEnh.Brightness(p.convert('RGB')).enhance(1.2))),
    ('Darker', lambda p: _pil_keepA(p, _PILEnh.Brightness(p.convert('RGB')).enhance(0.83))),
    ('More Contrast', lambda p: _pil_keepA(p, _PILEnh.Contrast(p.convert('RGB')).enhance(1.3))),
    ('More Saturation', lambda p: _pil_keepA(p, _PILEnh.Color(p.convert('RGB')).enhance(1.3))),
    ('Less Saturation', lambda p: _pil_keepA(p, _PILEnh.Color(p.convert('RGB')).enhance(0.7))),
    (None, None),
    ('Sharpen', lambda p: p.filter(_PILFilt.SHARPEN)),
    ('Blur', lambda p: p.filter(_PILFilt.GaussianBlur(2))),
]

ALIGN = {'left': Qt.AlignLeft, 'center': Qt.AlignHCenter, 'right': Qt.AlignRight, 'justify': Qt.AlignJustify}
DASH = {'solid': Qt.SolidLine, 'dashed': Qt.DashLine, 'dotted': Qt.DotLine}

def qfont(o):
    f = QFont(o.get('font', SANS)); f.setPixelSize(max(1, int(o.get('size', 16))))
    f.setBold(bool(o.get('bold'))); f.setItalic(bool(o.get('italic'))); f.setUnderline(bool(o.get('underline')))
    return f

# ---------------------------------------------------------------- Drop cap
def _first_letter_pos(html_src):
    """Index of the first visible text character of an HTML fragment (outside tags)."""
    i = 0; intag = False
    while i < len(html_src):
        c = html_src[i]
        if c == '<': intag = True
        elif c == '>': intag = False
        elif not intag and not c.isspace():
            return i
        i += 1
    return -1

def _lh_mult(o):
    lh = o.get('lh', 1.4)
    return 1.4 if lh == 'normal' else float(lh)

def _dropcap_image(o, lines=3):
    """(QImage of the first letter sized to ~`lines` lines, html with that letter
    replaced by a left-floated <img> placeholder). (None, original html) on failure."""
    html_src = o.get('html', '')
    pos = _first_letter_pos(html_src)
    if pos < 0 or html_src[pos] in '&<': return None, html_src
    letter = html_src[pos]
    try:
        base = o.get('size', 16) * _lh_mult(o); cap = max(12, int(base * lines))
        f = qfont(o); f.setBold(True); f.setPixelSize(cap)
        fm = QFontMetrics(f); gw = fm.horizontalAdvance(letter)
        img = QImage(gw + 8, int(base * lines) + 2, QImage.Format_ARGB32); img.fill(Qt.transparent)
        q = QPainter(img); q.setRenderHint(QPainter.Antialiasing | QPainter.TextAntialiasing)
        q.setFont(f); q.setPen(QColor(o.get('color', '#222222')))
        q.drawText(QPointF(2, fm.capHeight()), letter)   # cap-top aligned to the frame top
        q.end()
    except Exception:
        return None, html_src
    new = html_src[:pos] + '<img src="dropcap://cap" align="left">' + html_src[pos + 1:]
    return img, new

def _dropcap_web(inner, o):
    """Wrap the first letter of a published text fragment in a floated drop-cap span."""
    pos = _first_letter_pos(inner)
    if pos < 0 or inner[pos] in '&<': return inner
    size = round(o.get('size', 16) * _lh_mult(o) * 2.6)
    style = f"float:left;font-size:{size}px;line-height:.72;padding:4px 7px 0 0;font-weight:700"
    return inner[:pos] + f'<span style="{style}">{inner[pos]}</span>' + inner[pos + 1:]

# ---------------------------------------------------------------- Spell check
# A dictionary-backed checker. The word list is cached once in a shared folder
# (downloaded on first use if absent); a personal list sits beside it. If no
# dictionary can be loaded, ok() returns True for everything (never a false flag).
SPELL_DIR = os.path.expanduser('~/.local/share/justapps-spell')
SPELL_URL = 'https://raw.githubusercontent.com/dwyl/english-words/master/words_alpha.txt'
_SPELL = None

class SpellChecker:
    COMMON = set(('dont cant wont isnt arent wasnt werent didnt doesnt dont hasnt havent '
                  'wouldnt couldnt shouldnt im ive id ill youre youve youll hes shes theyre '
                  'theyve theyll weve wed lets thats whats heres theres its oclock').split())
    EXTRA = set(('analytics api apis app apps asperger aspergers aspie aspies autism autistic '
                 'autoplay backend blog blogs bluetooth chatbot chatbots checkbox checkboxes checkout '
                 'config cpu css dashboard dashboards dataset datasets dropdown dropdowns ecommerce '
                 'email emails emoji emojis faq faqs favicon frontend fullstack gif gonna gotta gpu '
                 'homepage html hyperlink hyperlinks internet intranet jpeg jpg json livestream '
                 'livestreams login logout metadata multimedia neurodivergent neurodiverse neurodiversity '
                 'neurotypical newsletter newsletters offline okay onboarding online password passwords '
                 'pdf plugin plugins png podcast podcasts ram realtime scalable sidebar sidebars signin '
                 'signout signup smartphone smartphones startup startups stim stimming stims svg thumbnail '
                 'thumbnails toolbar toolbars tooltip tooltips uri url urls username usernames vlog vlogs '
                 'wanna webpage webpages website websites wifi wireframe wordpress workflow workflows '
                 'wysiwyg xml').split())
    def __init__(self):
        self.words = set(); self.personal = set(); self.ready = False; self._load()
    def _load(self):
        for p in (os.path.join(SPELL_DIR, 'words.txt'), '/usr/share/dict/words',
                  '/usr/share/dict/british-english', '/usr/share/dict/american-english'):
            if os.path.isfile(p):
                try:
                    with open(p, encoding='utf-8', errors='ignore') as fh:
                        self.words = {l.strip().lower() for l in fh if l.strip()}
                    if self.words: self.ready = True; break
                except Exception: pass
        if self.ready: self.words |= self.EXTRA
        pf = os.path.join(SPELL_DIR, 'personal.txt')
        if os.path.isfile(pf):
            try:
                with open(pf, encoding='utf-8', errors='ignore') as fh:
                    self.personal = {l.strip().lower() for l in fh if l.strip()}
            except Exception: pass
    def try_download(self):
        try:
            import urllib.request
            os.makedirs(SPELL_DIR, exist_ok=True)
            data = urllib.request.urlopen(SPELL_URL, timeout=25).read()
            with open(os.path.join(SPELL_DIR, 'words.txt'), 'wb') as fh: fh.write(data)
            self.words = set(); self.ready = False; self._load(); return self.ready
        except Exception: return False
    def ok(self, w):
        if not self.ready: return True
        if len(w) <= 1 or any(c.isdigit() for c in w): return True
        lw = w.lower().replace('’', "'")
        if lw in self.personal: return True
        if lw.replace("'", '') in self.COMMON: return True
        if lw.endswith("'s"): lw = lw[:-2]
        lw = lw.replace("'", '')
        return (not lw) or (lw in self.words)
    def add_personal(self, w):
        w = w.lower(); self.personal.add(w)
        try:
            os.makedirs(SPELL_DIR, exist_ok=True)
            with open(os.path.join(SPELL_DIR, 'personal.txt'), 'a', encoding='utf-8') as fh: fh.write(w + '\n')
        except Exception: pass
    def suggest(self, w, limit=8):
        if not self.ready: return []
        w = w.lower(); letters = 'abcdefghijklmnopqrstuvwxyz'; e1 = set()
        splits = [(w[:i], w[i:]) for i in range(len(w) + 1)]
        for a, b in splits:
            if b: e1.add(a + b[1:])
            if len(b) > 1: e1.add(a + b[1] + b[0] + b[2:])
            for c in letters:
                if b: e1.add(a + c + b[1:])
                e1.add(a + c + b)
        cand = {x for x in e1 if x in self.words}
        return sorted(cand, key=lambda x: (x[0] != w[0], abs(len(x) - len(w)), x))[:limit]

def spell():
    global _SPELL
    if _SPELL is None: _SPELL = SpellChecker()
    return _SPELL

def _replace_word_in_html(html_src, old, new):
    """Replace whole-word `old` with `new` only in text (never inside tags)."""
    out = []
    for seg in re.split(r'(<[^>]+>)', html_src):
        out.append(seg if seg.startswith('<') else re.sub(r'\b' + re.escape(old) + r'\b', new, seg))
    return ''.join(out)

def make_doc(o):
    doc = QTextDocument(); doc.setDocumentMargin(0); doc.setDefaultFont(qfont(o))
    opt = QTextOption(); opt.setAlignment(ALIGN.get(o.get('align', 'left'), Qt.AlignLeft))
    if o['type'] == 'artistic': opt.setWrapMode(QTextOption.NoWrap)
    doc.setDefaultTextOption(opt)
    if o.get('dropcap') and o['type'] == 'text':
        cap_img, dhtml = _dropcap_image(o)
        if cap_img is not None:
            doc.addResource(QTextDocument.ImageResource, QUrl('dropcap://cap'), cap_img)
            doc.setHtml(dhtml)
        else:
            doc.setHtml(o.get('html', ''))
    else:
        doc.setHtml(o.get('html', ''))
    cur = QTextCursor(doc); blk = doc.begin(); gap = round(o.get('size', 16) * o.get('pgap', .6))
    while blk.isValid():
        cur.setPosition(blk.position())
        bf = blk.blockFormat(); bf.setTopMargin(0)
        bf.setBottomMargin(0 if not blk.next().isValid() or o['type'] != 'text' else gap)
        lh = o.get('lh', 1.4)
        if lh != 'normal':
            bf.setLineHeight(float(lh) * o.get('size', 16), 3)  # 3 = MinimumHeight, like CSS line-height
        if not bf.hasProperty(QTextBlockFormat.BlockAlignment):
            bf.setAlignment(ALIGN.get(o.get('align', 'left'), Qt.AlignLeft))
        cur.setBlockFormat(bf); blk = blk.next()
    pad = o.get('pad', 8) if o['type'] == 'text' else 0
    doc.setTextWidth(max(10, o['w'] - 2 * pad))
    return doc

TEXT_PROPS = {
    'font': ('FontFamilies', 'FontFamily'), 'size': ('FontPixelSize', 'FontPointSize'), 'color': ('ForegroundBrush',),
    'bold': ('FontWeight',), 'italic': ('FontItalic',), 'underline': ('FontUnderline', 'TextUnderlineStyle'),
}

def _prop_ids(keys):
    from PySide6.QtGui import QTextFormat
    return [getattr(QTextFormat.Property, n) for k in keys for n in TEXT_PROPS[k]]

def _doc_body(doc):
    m = re.search(r'<body[^>]*>(.*)</body>', doc.toHtml(), re.S)
    return m.group(1).strip() if m else doc.toHtml()

def clear_text_format(o, keys):
    """Remove formatting set on individual words for these settings, so the frame's own setting applies.
    Links keep their colour and underline."""
    if not o.get('html'): return o.get('html')
    doc = make_doc(o); ids = _prop_ids(keys); changed = False
    link_keep = set(_prop_ids([k for k in ('color', 'underline') if k in keys]))
    # read everything first: changing the text while stepping through it is not safe
    blocks, frags = [], []
    blk = doc.begin()
    while blk.isValid():
        bcf = blk.charFormat()
        if any(bcf.hasProperty(i) for i in ids):
            for i in ids: bcf.clearProperty(i)
            blocks.append((blk.position(), bcf))
        it = blk.begin()
        while not it.atEnd():
            f = it.fragment(); cf = f.charFormat()
            drop = [i for i in ids if cf.hasProperty(i) and not (cf.isAnchor() and i in link_keep)]
            if drop:
                for i in drop: cf.clearProperty(i)
                frags.append((f.position(), f.length(), cf))
            it += 1
        blk = blk.next()
    if not blocks and not frags: return o['html']
    cur = QTextCursor(doc)
    for pos, bcf in blocks:
        cur.setPosition(pos); cur.setBlockCharFormat(bcf)
    for pos, ln, cf in frags:
        cur.setPosition(pos); cur.setPosition(pos + ln, QTextCursor.KeepAnchor); cur.setCharFormat(cf)
    return _doc_body(doc)

def lift_text_format(o):
    """If every word shares one size / colour / font set on the words themselves, make it the frame's
    setting instead, so the toolbar shows and changes what you actually see."""
    if not o.get('html') or o['type'] not in ('text', 'artistic', 'button'): return False
    from PySide6.QtGui import QTextFormat
    P = QTextFormat.Property
    doc = make_doc(o); seen = {'size': set(), 'color': set(), 'font': set()}; n = 0
    blk = doc.begin()
    while blk.isValid():
        it = blk.begin()
        while not it.atEnd():
            f = it.fragment(); cf = f.charFormat()
            if f.text().strip() and not cf.isAnchor():
                n += 1
                seen['size'].add(cf.intProperty(P.FontPixelSize) if cf.hasProperty(P.FontPixelSize) else
                                 (round(cf.doubleProperty(P.FontPointSize) * 4 / 3) if cf.hasProperty(P.FontPointSize) else None))
                seen['color'].add(cf.foreground().color().name() if cf.hasProperty(P.ForegroundBrush) else None)
                fam = cf.fontFamilies() if cf.hasProperty(P.FontFamilies) else None
                seen['font'].add(fam[0] if fam else None)
            it += 1
        blk = blk.next()
    if not n: return False
    lift = {k: next(iter(v)) for k, v in seen.items() if len(v) == 1 and next(iter(v))}
    if not lift: return False
    for k, v in lift.items(): o[k] = v
    o['html'] = clear_text_format(o, list(lift))
    return True

def obj_pen(o):
    if o.get('strokeW', 0) > 0 and o.get('stroke'):
        pn = QPen(QColor(o['stroke']), o['strokeW']); pn.setStyle(DASH.get(o.get('dash', 'solid'), Qt.SolidLine))
        pn.setJoinStyle(Qt.MiterJoin); return pn
    return QPen(Qt.NoPen)

def grad_stops(g):
    """Normalised colour stops for a gradient dict → [(pos 0..1, '#rrggbb'), …].
    Prefers g['stops'] (multi-stop); falls back to the old 2-colour c1/c2 pair so
    documents saved before multi-stop gradients still render."""
    ss = g.get('stops')
    if ss:
        out = [(max(0.0, min(1.0, float(s.get('pos', 0)))), s.get('color', '#000000')) for s in ss]
        return sorted(out, key=lambda s: s[0]) or [(0, g.get('c1', '#ffffff')), (1, g.get('c2', '#000000'))]
    return [(0.0, g.get('c1', '#ffffff')), (1.0, g.get('c2', '#000000'))]


def obj_brush(o):
    g = o.get('grad')
    if g:
        w, h = o['w'], o['h']; stops = grad_stops(g)
        if g.get('type') == 'radial':
            rg = QRadialGradient(w / 2, h / 2, max(w, h) / 2)
            for pos, col in stops: rg.setColorAt(pos, QColor(col))
            return QBrush(rg)
        ang = math.radians(g.get('angle', 90))
        cx, cy, dx, dy = w / 2, h / 2, math.cos(ang), math.sin(ang)
        lg = QLinearGradient(cx - dx * w / 2, cy - dy * h / 2, cx + dx * w / 2, cy + dy * h / 2)
        for pos, col in stops: lg.setColorAt(pos, QColor(col))
        return QBrush(lg)
    return QBrush(QColor(o['fill'])) if o.get('fill') else QBrush(Qt.NoBrush)

def nav_items(site, o=None):
    # Returns a list of (top_level_page, [child_pages]) tuples. A page with level>0
    # nests as a drop-down child of the most recent level-0 page before it, in BOTH
    # automatic mode and the hand-picked (o['pages']) mode — so sub-pages always show
    # as a submenu rather than another top-level link.
    if o and o.get('pages'):
        byid = {q['id']: q for q in site['pages']}
        out = []
        for i in o['pages']:
            q = byid.get(i)
            if not q: continue
            if q.get('level') and out:
                out[-1][1].append(q)
            else:
                out.append((q, []))
        return out
    out = []
    for q in site['pages']:
        if not q.get('nav', True): continue
        if q.get('level'):
            if out: out[-1][1].append(q)
        else:
            out.append((q, []))
    return out

def nav_label(o, q):
    """Text shown for a nav item — a per-item custom label if the bar defines one, else the page title."""
    return ((o or {}).get('labels') or {}).get(q['id']) or q['title']

# ---------------------------------------------------------------- QuickShapes
# A gallery of preset shapes (PagePlus-style). A 'shape' object carries
# o['shape'] = one of QS_KEYS; 'rect'/'ellipse' keep their fast native paths,
# everything else is drawn from quickshape_path() on the canvas / in PDF, and
# published as an inline SVG <path> (so curves and gradients survive).
QUICKSHAPES = [
    ('rect', 'Rectangle'), ('ellipse', 'Ellipse'),
    ('triangle', 'Triangle'), ('rtriangle', 'Right triangle'),
    ('diamond', 'Diamond'), ('pentagon', 'Pentagon'),
    ('hexagon', 'Hexagon'), ('octagon', 'Octagon'),
    ('star5', 'Star (5-point)'), ('star6', 'Star (6-point)'),
    ('arrow', 'Arrow'), ('darrow', 'Double arrow'),
    ('chevron', 'Chevron'), ('plus', 'Cross'),
    ('parallelogram', 'Parallelogram'), ('trapezoid', 'Trapezoid'),
    ('heart', 'Heart'), ('lightning', 'Lightning bolt'),
    ('speech', 'Speech bubble'), ('cloud', 'Cloud'),
]
QS_KEYS = [k for k, _ in QUICKSHAPES]

def _qs_poly(pts):
    pp = QPainterPath(); pp.addPolygon(QPolygonF([QPointF(x, y) for x, y in pts])); pp.closeSubpath(); return pp

def quickshape_path(name, w, h):
    """A QPainterPath for a QuickShape filling the rect (0,0,w,h)."""
    cx, cy = w / 2, h / 2
    if name == 'ellipse':
        pp = QPainterPath(); pp.addEllipse(QRectF(0, 0, w, h)); return pp
    if name == 'triangle':  return _qs_poly([(cx, 0), (w, h), (0, h)])
    if name == 'rtriangle': return _qs_poly([(0, 0), (0, h), (w, h)])
    if name == 'diamond':   return _qs_poly([(cx, 0), (w, cy), (cx, h), (0, cy)])
    if name in ('pentagon', 'hexagon', 'octagon'):
        n = {'pentagon': 5, 'hexagon': 6, 'octagon': 8}[name]; off = -math.pi / 2
        return _qs_poly([(cx + cx * math.cos(off + i * 2 * math.pi / n),
                          cy + cy * math.sin(off + i * 2 * math.pi / n)) for i in range(n)])
    if name in ('star5', 'star6'):
        n = 5 if name == 'star5' else 6; off = -math.pi / 2; inner = 0.42 if n == 5 else 0.5
        pts = []
        for i in range(n * 2):
            k = 1.0 if i % 2 == 0 else inner; a = off + i * math.pi / n
            pts.append((cx + cx * k * math.cos(a), cy + cy * k * math.sin(a)))
        return _qs_poly(pts)
    if name == 'arrow':
        return _qs_poly([(0, h * .3), (w * .6, h * .3), (w * .6, 0), (w, cy),
                         (w * .6, h), (w * .6, h * .7), (0, h * .7)])
    if name == 'darrow':
        return _qs_poly([(0, cy), (w * .25, 0), (w * .25, h * .3), (w * .75, h * .3), (w * .75, 0),
                         (w, cy), (w * .75, h), (w * .75, h * .7), (w * .25, h * .7), (w * .25, h)])
    if name == 'chevron':
        return _qs_poly([(0, 0), (w * .6, 0), (w, cy), (w * .6, h), (0, h), (w * .4, cy)])
    if name == 'plus':
        t = 1 / 3
        return _qs_poly([(w * t, 0), (w * (1 - t), 0), (w * (1 - t), h * t), (w, h * t), (w, h * (1 - t)),
                         (w * (1 - t), h * (1 - t)), (w * (1 - t), h), (w * t, h), (w * t, h * (1 - t)),
                         (0, h * (1 - t)), (0, h * t), (w * t, h * t)])
    if name == 'parallelogram': return _qs_poly([(w * .25, 0), (w, 0), (w * .75, h), (0, h)])
    if name == 'trapezoid':     return _qs_poly([(w * .25, 0), (w * .75, 0), (w, h), (0, h)])
    if name == 'lightning':
        return _qs_poly([(w * .55, 0), (w * .1, h * .55), (w * .45, h * .55), (w * .3, h),
                         (w * .9, h * .4), (w * .52, h * .4)])
    if name == 'heart':
        pp = QPainterPath(); pp.moveTo(w * .5, h * .25)
        pp.cubicTo(w * .5, h * .1, w * .1, h * .1, w * .1, h * .35)
        pp.cubicTo(w * .1, h * .55, w * .35, h * .7, w * .5, h * .9)
        pp.cubicTo(w * .65, h * .7, w * .9, h * .55, w * .9, h * .35)
        pp.cubicTo(w * .9, h * .1, w * .5, h * .1, w * .5, h * .25); pp.closeSubpath(); return pp
    if name == 'speech':
        bh = h * .78; rad = min(w, bh) * .18
        pp = QPainterPath(); pp.addRoundedRect(QRectF(0, 0, w, bh), rad, rad)
        tail = QPainterPath(); tail.moveTo(w * .28, bh - 1); tail.lineTo(w * .2, h); tail.lineTo(w * .5, bh - 1)
        tail.closeSubpath(); return pp.united(tail)
    if name == 'cloud':
        def _ell(x, y, ww, hh):
            q = QPainterPath(); q.addEllipse(QRectF(x, y, ww, hh)); return q
        pp = _ell(w * .04, h * .45, w * .44, h * .48)
        for rc in [(w * .18, h * .12, w * .42, h * .62),
                   (w * .44, h * .22, w * .40, h * .54),
                   (w * .52, h * .45, w * .44, h * .48)]:
            pp = pp.united(_ell(*rc))
        return pp.simplified()
    pp = QPainterPath(); pp.addRect(QRectF(0, 0, w, h)); return pp

def qpath_to_svg_d(path):
    """Serialise a QPainterPath to an SVG path 'd' string."""
    d = []; i = 0; n = path.elementCount()
    while i < n:
        e = path.elementAt(i)
        if e.type == QPainterPath.MoveToElement: d.append(f'M{e.x:.2f} {e.y:.2f}'); i += 1
        elif e.type == QPainterPath.LineToElement: d.append(f'L{e.x:.2f} {e.y:.2f}'); i += 1
        elif e.type == QPainterPath.CurveToElement:
            c2 = path.elementAt(i + 1); ep = path.elementAt(i + 2)
            d.append(f'C{e.x:.2f} {e.y:.2f} {c2.x:.2f} {c2.y:.2f} {ep.x:.2f} {ep.y:.2f}'); i += 3
        else: i += 1
    return ' '.join(d) + ' Z'

def shape_svg(o):
    """Inline SVG for a QuickShape (anything other than a plain rect/ellipse)."""
    w, h = o['w'], o['h']; sw = o.get('strokeW', 0) if o.get('stroke') else 0
    ins = sw / 2
    path = quickshape_path(o.get('shape', 'rect'), max(1, w - sw), max(1, h - sw))
    d = qpath_to_svg_d(path)
    g = o.get('grad'); defs = ''; fill = 'none'
    if g:
        gid = 'qsg_' + re.sub(r'[^A-Za-z0-9]', '', str(o.get('id', 'x')))
        stps = ''.join(f'<stop offset="{pos * 100:.1f}%" stop-color="{col}"/>' for pos, col in grad_stops(g))
        if g.get('type') == 'radial':
            defs = f'<radialGradient id="{gid}" cx="50%" cy="50%" r="50%">{stps}</radialGradient>'
        else:
            rad = math.radians(g.get('angle', 90))
            x1, y1 = 50 - 50 * math.cos(rad), 50 - 50 * math.sin(rad)
            x2, y2 = 50 + 50 * math.cos(rad), 50 + 50 * math.sin(rad)
            defs = (f'<linearGradient id="{gid}" x1="{x1:.1f}%" y1="{y1:.1f}%" x2="{x2:.1f}%" y2="{y2:.1f}%">'
                    f'{stps}</linearGradient>')
        fill = f'url(#{gid})'
    elif o.get('fill'):
        fill = o['fill']
    stroke = ''
    if sw:
        da = {'dashed': f' stroke-dasharray="{sw * 4} {sw * 2}"', 'dotted': f' stroke-dasharray="{sw} {sw}"'}.get(o.get('dash'), '')
        stroke = f' stroke="{o.get("stroke")}" stroke-width="{sw}" stroke-linejoin="miter"{da}'
    return (f'<svg width="{w:g}" height="{h:g}" viewBox="0 0 {w:g} {h:g}" style="display:block;overflow:visible">'
            f'{("<defs>" + defs + "</defs>") if defs else ""}'
            f'<path d="{d}" transform="translate({ins:g},{ins:g})" fill="{fill}"{stroke}/></svg>')

# ---------------------------------------------------------------- Object effects
# Drop shadow / outer glow (PagePlus Filter Effects). o['shadow'] / o['glow'] =
# {dx,dy,blur,color,opacity}. Drawn as a blurred colour stamp behind the object
# (canvas + PDF, via draw_object_fx) and as a CSS filter at publish (fx_css).
def _rgba(hexcol, opacity):
    c = QColor(hexcol); return f"rgba({c.red()},{c.green()},{c.blue()},{opacity / 100.0:g})"

def obj_silhouette_path(o):
    """The filled outline of an object in local (0,0,w,h) coords — for effects."""
    t = o['type']; w, h = o['w'], o['h']; rad = o.get('radius', 0)
    pp = QPainterPath()
    if t == 'shape':
        sh = o.get('shape', 'rect')
        if sh == 'ellipse': pp.addEllipse(QRectF(0, 0, w, h))
        elif sh != 'rect' and sh in QS_KEYS: return quickshape_path(sh, w, h)
        elif rad: pp.addRoundedRect(QRectF(0, 0, w, h), rad, rad)
        else: pp.addRect(QRectF(0, 0, w, h))
        return pp
    if t == 'line': return None
    if rad: pp.addRoundedRect(QRectF(0, 0, w, h), rad, rad)
    else: pp.addRect(QRectF(0, 0, w, h))
    return pp

def _fx_image(path, w, h, color, blur, pad):
    """A blurred, solid-colour stamp of `path` (QImage) with `pad` margin all round.
    Blur is a downscale→smooth-upscale (a cheap Gaussian) — no QApplication needed."""
    W, H = int(w + 2 * pad), int(h + 2 * pad)
    base = QImage(W, H, QImage.Format_ARGB32_Premultiplied); base.fill(Qt.transparent)
    q = QPainter(base); q.setRenderHint(QPainter.Antialiasing)
    q.translate(pad, pad); q.setPen(Qt.NoPen); q.setBrush(QColor(color)); q.drawPath(path); q.end()
    if blur <= 0: return base
    f = max(2, int(round(blur / 1.5)))
    sw, sh = max(1, W // f), max(1, H // f)
    small = base.scaled(sw, sh, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return small.scaled(W, H, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)

def _box_blur(a, r):
    """Separable box blur of a float32 (H, W) array, radius r (no SciPy needed)."""
    import numpy as np
    if r <= 0:
        return a
    k = 2 * r + 1
    for axis in (0, 1):
        n = a.shape[axis]
        pad = [(0, 0), (0, 0)]; pad[axis] = (r + 1, r)
        c = np.cumsum(np.pad(a, pad, mode='edge'), axis=axis)
        lo = np.take(c, range(0, n), axis=axis)
        hi = np.take(c, range(k, k + n), axis=axis)
        a = (hi - lo) / k
    return a

# ---------------------------------------------------------------- Cutout Studio
# A full in-app background remover (the Serif suite's Cutout Studio), ported from
# PAGEdesigner. qimage_to_rgba/rgba_to_qimage below are the only new helpers it needs;
# it reuses the existing _box_blur (feather) rather than redefining it.
def qimage_to_rgba(qi):
    """QImage → contiguous (H, W, 4) uint8 RGBA numpy array."""
    import numpy as np
    qi = qi.convertToFormat(QImage.Format_RGBA8888)
    w, h, bpl = qi.width(), qi.height(), qi.bytesPerLine()
    buf = np.frombuffer(memoryview(qi.constBits()), np.uint8)
    return buf.reshape((h, bpl))[:, :w * 4].reshape((h, w, 4)).copy()

def rgba_to_qimage(arr):
    """(H, W, 4) uint8 RGBA numpy array → a self-owning QImage."""
    import numpy as np
    arr = np.ascontiguousarray(arr, np.uint8)
    h, w = arr.shape[:2]
    return QImage(arr.tobytes(), w, h, w * 4, QImage.Format_RGBA8888).copy()

class _CutoutView(QWidget):
    """The zoomable canvas inside Cutout Studio; forwards events to the dialog."""
    def __init__(self, dlg):
        super().__init__(); self.dlg = dlg
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
    def paintEvent(self, e): self.dlg._paint_view(self)
    def mousePressEvent(self, e): self.dlg._view_press(e)
    def mouseMoveEvent(self, e): self.dlg._view_move(e)
    def mouseReleaseEvent(self, e): self.dlg._view_release(e)

class CutoutStudio(QDialog):
    """Extract the subject of a picture from its background — the WebPlus Cutout Studio.

    Paint with the Discard (magic-wand flood), Keep and Erase brushes to build an alpha
    mask; the result is returned (OK) as a new RGBA image in ``self.result_rgba``."""
    WORK_MAX = 1200  # cap the working resolution so the flood fill stays snappy

    def __init__(self, parent, qimage):
        super().__init__(parent)
        import numpy as np
        self.setWindowTitle('Cutout Studio')
        self.result_rgba = None
        # decode + cap the working resolution
        w, h = qimage.width(), qimage.height()
        s = min(1.0, self.WORK_MAX / max(1, max(w, h)))
        if s < 1.0:
            qimage = qimage.scaled(max(1, int(w * s)), max(1, int(h * s)),
                                   Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.orig = qimage_to_rgba(qimage)                       # (H,W,4)
        self.rgb = self.orig[:, :, :3].astype(np.int32)
        H, W = self.orig.shape[:2]
        self.mask = np.where(self.orig[:, :, 3] > 8, np.uint8(255), np.uint8(0))
        self._undo = []
        self.mode = 'discard'
        self.brush = 24
        self.tol = 18
        self.feather = 1
        self.show_outline = True
        self.zoom = 1.0
        self._last = None

        root = QVBoxLayout(self)
        bar = QHBoxLayout(); root.addLayout(bar)
        self.mode_btns = {}
        for mid, lbl, tip in (('discard', 'Discard', 'Flood-remove the background you click on'),
                              ('keep', 'Keep', 'Paint back areas to keep'),
                              ('erase', 'Erase', 'Hand-erase stray areas')):
            b = QPushButton(lbl); b.setCheckable(True); b.setToolTip(tip)
            b.clicked.connect(lambda _=0, m=mid: self._set_mode(m))
            bar.addWidget(b); self.mode_btns[mid] = b
        self.mode_btns['discard'].setChecked(True)
        bar.addSpacing(12)
        bar.addWidget(QLabel('Brush:'))
        self.brush_sp = QSpinBox(); self.brush_sp.setRange(2, 200); self.brush_sp.setValue(self.brush)
        self.brush_sp.setSuffix(' px'); self.brush_sp.valueChanged.connect(lambda v: setattr(self, 'brush', v))
        bar.addWidget(self.brush_sp)
        bar.addWidget(QLabel('Grow tolerance:'))
        self.tol_sp = QSpinBox(); self.tol_sp.setRange(1, 100); self.tol_sp.setValue(self.tol)
        self.tol_sp.valueChanged.connect(lambda v: setattr(self, 'tol', v))
        bar.addWidget(self.tol_sp)
        self.outline_cb = QCheckBox('Show outline'); self.outline_cb.setChecked(True)
        self.outline_cb.toggled.connect(self._toggle_outline); bar.addWidget(self.outline_cb)
        bar.addStretch(1)
        undo_b = QPushButton('Undo'); undo_b.clicked.connect(self._undo_mask); bar.addWidget(undo_b)
        reset_b = QPushButton('Reset'); reset_b.clicked.connect(self._reset); bar.addWidget(reset_b)

        self.view = _CutoutView(self)
        self.scroll = QScrollArea(); self.scroll.setWidget(self.view)
        self.scroll.setAlignment(Qt.AlignCenter)
        self.scroll.setStyleSheet('QScrollArea{background:palette(mid);border:1px solid palette(dark)}')
        root.addWidget(self.scroll, 1)

        foot = QHBoxLayout(); root.addLayout(foot)
        foot.addWidget(QLabel('Zoom:'))
        self.zoom_sl = QSlider(Qt.Horizontal); self.zoom_sl.setRange(20, 400)
        self.zoom_sl.setFixedWidth(160); self.zoom_sl.valueChanged.connect(self._set_zoom_pct)
        foot.addWidget(self.zoom_sl)
        foot.addWidget(QLabel('Edge feather:'))
        self.feather_sp = QSpinBox(); self.feather_sp.setRange(0, 12); self.feather_sp.setValue(self.feather)
        self.feather_sp.valueChanged.connect(lambda v: setattr(self, 'feather', v))
        foot.addWidget(self.feather_sp)
        foot.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText('Apply cutout')
        bb.accepted.connect(self._accept); bb.rejected.connect(self.reject)
        foot.addWidget(bb)

        self.resize(860, 640)
        fit = max(0.2, min(2.0, 760 / max(1, W)))          # fit to the available width once shown
        self.zoom_sl.setValue(int(round(fit * 100)))

    # ---- state helpers
    def _push_undo(self):
        self._undo.append(self.mask.copy())
        if len(self._undo) > 16: self._undo.pop(0)

    def _undo_mask(self):
        if self._undo:
            self.mask = self._undo.pop(); self.view.update()

    def _reset(self):
        import numpy as np
        self._push_undo()
        self.mask = np.where(self.orig[:, :, 3] > 8, np.uint8(255), np.uint8(0))
        self.view.update()

    def _set_mode(self, m):
        self.mode = m
        for mid, b in self.mode_btns.items(): b.setChecked(mid == m)

    def _toggle_outline(self, on):
        self.show_outline = on; self.view.update()

    def _set_zoom_pct(self, pct):
        self.zoom = pct / 100.0
        H, W = self.orig.shape[:2]
        self.view.setFixedSize(max(1, int(W * self.zoom)), max(1, int(H * self.zoom)))
        self.view.update()

    # ---- painting
    def _composite(self):
        """Build the display RGBA: original pixels, dimmed+checker where discarded."""
        import numpy as np
        H, W = self.orig.shape[:2]
        keep = self.mask > 0
        out = self.orig.copy()
        yy, xx = np.mgrid[0:H, 0:W]                          # checkerboard behind discarded pixels
        chk = (((xx // 8) + (yy // 8)) & 1).astype(np.uint8)
        board = np.where(chk[..., None] == 1, np.uint8(200), np.uint8(235))
        board = np.repeat(board, 3, axis=2)
        disc = ~keep
        out[disc, :3] = board[disc]
        out[:, :, 3] = 255
        if self.show_outline:
            edge = keep & ~(np.roll(keep, 1, 0) & np.roll(keep, -1, 0)
                            & np.roll(keep, 1, 1) & np.roll(keep, -1, 1))
            out[edge] = (255, 40, 40, 255)
        return out

    def _paint_view(self, view):
        qi = rgba_to_qimage(self._composite())
        p = QPainter(view)
        p.setRenderHint(QPainter.SmoothPixmapTransform, self.zoom < 1.0)
        p.drawImage(QRectF(0, 0, view.width(), view.height()), qi)
        p.end()

    def _view_xy(self, e):
        x = int(e.position().x() / self.zoom); y = int(e.position().y() / self.zoom)
        H, W = self.orig.shape[:2]
        return max(0, min(W - 1, x)), max(0, min(H - 1, y))

    def _view_press(self, e):
        if e.button() != Qt.LeftButton: return
        self._push_undo(); self._last = None
        self._apply_at(*self._view_xy(e)); self.view.update()

    def _view_move(self, e):
        if not (e.buttons() & Qt.LeftButton): return
        self._apply_at(*self._view_xy(e)); self.view.update()

    def _view_release(self, e):
        self._last = None

    # ---- brush application
    def _disc(self, cx, cy, value):
        import numpy as np
        r = max(1, self.brush // 2)
        H, W = self.mask.shape
        y0, y1 = max(0, cy - r), min(H, cy + r + 1)
        x0, x1 = max(0, cx - r), min(W, cx + r + 1)
        yy, xx = np.mgrid[y0:y1, x0:x1]
        m = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
        self.mask[y0:y1, x0:x1][m] = value

    def _apply_at(self, x, y):
        if self.mode == 'keep':
            self._disc(x, y, 255)
        elif self.mode == 'erase':
            self._disc(x, y, 0)
        else:  # discard flood (magic wand) — only re-flood when crossing a new, still-kept pixel
            if self.mask[y, x] == 0: return
            if self._last is not None and self._last == (x, y): return
            self._last = (x, y)
            self._flood_discard(x, y)

    def _flood_discard(self, sx, sy):
        import numpy as np
        H, W = self.rgb.shape[:2]
        seed = self.rgb[sy, sx]
        thr = (self.tol / 100.0) * 441.673  # sqrt(3*255^2)
        d2 = ((self.rgb - seed) ** 2).sum(axis=2)
        similar = d2 <= (thr * thr)
        if not similar[sy, sx]: return
        out = np.zeros((H, W), bool)
        stack = [(sx, sy)]
        while stack:
            x, y = stack.pop()
            free = similar[y] & ~out[y]
            if not free[x]: continue
            lf = np.nonzero(~free[:x])[0]
            xl = lf[-1] + 1 if lf.size else 0
            rf = np.nonzero(~free[x + 1:])[0]
            xr = x + rf[0] if rf.size else W - 1
            out[y, xl:xr + 1] = True
            for yy in (y - 1, y + 1):
                if 0 <= yy < H:
                    cand = similar[yy, xl:xr + 1] & ~out[yy, xl:xr + 1]
                    idx = np.nonzero(cand)[0]
                    if idx.size:
                        starts = idx[np.concatenate(([True], np.diff(idx) > 1))]
                        for st in starts: stack.append((xl + int(st), yy))
        self.mask[out] = 0

    # ---- result
    def _accept(self):
        import numpy as np
        keep = (self.mask > 0).astype(np.float32)
        if self.feather > 0:
            keep = _box_blur(keep, self.feather)
        alpha = np.clip(keep * (self.orig[:, :, 3].astype(np.float32)), 0, 255)
        out = self.orig.copy()
        out[:, :, 3] = alpha.astype(np.uint8)
        self.result_rgba = out
        self.accept()

def _obj_layer(o, site, page, hide_text, edit, pad=0):
    """Render an object's body to its own transparent QImage, with `pad` px of
    transparent margin all round (so edges have room to blur into for feather). The
    object sits at (pad,pad). 1:1 logical px — plenty for reflection/feather/bevel."""
    w, h = max(1, int(math.ceil(o['w']))), max(1, int(math.ceil(o['h'])))
    W, H = w + 2 * pad, h + 2 * pad
    img = QImage(W, H, QImage.Format_ARGB32_Premultiplied); img.fill(Qt.transparent)
    lp = QPainter(img); lp.setRenderHint(QPainter.Antialiasing); lp.setRenderHint(QPainter.SmoothPixmapTransform)
    lp.translate(pad, pad)
    # Draw the body WITHOUT its own behind-effects (shadow/glow/reflection) — just the object.
    o2 = {k: v for k, v in o.items() if k not in ('shadow', 'glow', 'reflect', 'feather', 'bevel', 'agrad')}
    _paint_obj_body(lp, o2, site, page, hide_text, edit)
    lp.end()
    return img

def _blur_alpha_img(img, radius):
    """Return a copy of `img` whose ALPHA channel is box-blurred by `radius` (colour
    kept, premultiplied by the softened alpha). Uses _box_blur — no new deps."""
    import numpy as np
    if radius <= 0: return img
    src = img.convertToFormat(QImage.Format_ARGB32)   # un-premultiplied, straight ARGB
    W, H = src.width(), src.height()
    ptr = src.constBits(); arr = np.frombuffer(ptr, np.uint8).reshape((H, W, 4)).copy()  # BGRA on little-endian
    a = arr[:, :, 3].astype(np.float32)
    a = _box_blur(a, int(radius))
    arr[:, :, 3] = np.clip(a, 0, 255).astype(np.uint8)
    out = QImage(arr.data, W, H, QImage.Format_ARGB32).copy()
    return out

def draw_object_fx(p, o):
    """Draw outer glow and/or drop shadow behind an object (canvas + PDF)."""
    sh = o.get('shadow'); gl = o.get('glow')
    if not sh and not gl: return
    sil = obj_silhouette_path(o)
    if sil is None: return
    w, h = o['w'], o['h']
    if gl:
        blur = max(1, gl.get('blur', 12)); pad = blur + 6
        img = _fx_image(sil, w, h, gl.get('color', '#ffe08a'), blur, pad)
        p.save(); p.setOpacity(p.opacity() * gl.get('opacity', 70) / 100.0)
        p.drawImage(QPointF(-pad, -pad), img); p.drawImage(QPointF(-pad, -pad), img); p.restore()
    if sh:
        blur = max(0, sh.get('blur', 8)); pad = blur + 6
        img = _fx_image(sil, w, h, sh.get('color', '#000000'), blur, pad)
        p.save(); p.setOpacity(p.opacity() * sh.get('opacity', 45) / 100.0)
        p.drawImage(QPointF(sh.get('dx', 6) - pad, sh.get('dy', 6) - pad), img); p.restore()

def draw_object_reflect(p, o, site, page, hide_text, edit):
    """A mirrored copy of the object fading downward below it (PagePlus Reflection).
    Rendered BEHIND/below the object, so it sits under the real object's bottom edge."""
    rf = o.get('reflect')
    if not rf: return
    w, h = o['w'], o['h']
    img = _obj_layer(o, site, page, hide_text, edit)
    gap = float(rf.get('gap', 4)); op = max(0, min(100, rf.get('opacity', 50))) / 100.0
    fall = max(1.0, min(100, rf.get('falloff', 60))) / 100.0   # fraction of the height over which it fades to 0
    # top→bottom alpha fade, applied to the flipped copy with DestinationIn
    ref = QImage(img.size(), QImage.Format_ARGB32_Premultiplied); ref.fill(Qt.transparent)
    rp = QPainter(ref); rp.drawImage(0, 0, img.mirrored(False, True))   # vertical flip
    mg = QLinearGradient(0, 0, 0, h)                               # top of the reflection = object's edge
    mg.setColorAt(0.0, QColor(0, 0, 0, int(round(op * 255))))
    mg.setColorAt(min(1.0, fall), QColor(0, 0, 0, 0))
    if fall < 1.0: mg.setColorAt(1.0, QColor(0, 0, 0, 0))
    rp.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    rp.fillRect(QRectF(0, 0, img.width(), img.height()), QBrush(mg)); rp.end()
    p.save(); p.drawImage(QRectF(0, h + gap, w, h), ref); p.restore()

def draw_object_fx_over(p, o, site, page, hide_text, edit):
    """Feather and bevel/emboss — drawn as an OVERLAY after the object body, because
    they modify the object's own pixels/edges rather than sitting behind it."""
    fe = o.get('feather'); bv = o.get('bevel')
    if not fe and not bv: return
    w, h = o['w'], o['h']
    sil = obj_silhouette_path(o)
    if fe and fe.get('radius', 0) > 0:
        # Soft edges: re-render the body into a padded layer, blur its alpha, knock out
        # the crisp original within the silhouette, then stamp the feathered copy on top.
        rad = max(1, int(round(fe.get('radius', 6))))
        pad = rad + 2                                  # room for the edge to blur into
        img = _obj_layer(o, site, page, hide_text, edit, pad=pad)
        soft = _blur_alpha_img(img, rad)
        p.save()
        if sil is not None:
            p.setCompositionMode(QPainter.CompositionMode_DestinationOut)
            p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 255)); p.drawPath(sil)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.drawImage(QRectF(-pad, -pad, w + 2 * pad, h + 2 * pad), soft)
        p.restore()
    if bv:
        # Bevel/Emboss: a cheap inner 3-D edge. Clip to the silhouette, then draw a
        # light stroke offset toward the light and a dark stroke offset away from it.
        depth = max(1.0, float(bv.get('depth', 4))); soft = max(0.0, float(bv.get('soft', 2)))
        light = max(0, min(100, bv.get('light', 70))) / 100.0; ang = math.radians(bv.get('dir', 135))
        dx, dy = math.cos(ang), -math.sin(ang)   # screen y is down; dir measured maths-style
        if sil is None:
            sil = QPainterPath(); sil.addRect(QRectF(0, 0, w, h))
        p.save(); p.setClipPath(sil)
        pen_w = depth + soft
        hi = QColor(255, 255, 255, int(round(light * 170)))
        lo = QColor(0, 0, 0, int(round(light * 150)))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(hi, pen_w)); p.translate(dx * depth, dy * depth); p.drawPath(sil)
        p.translate(-2 * dx * depth, -2 * dy * depth)
        p.setPen(QPen(lo, pen_w)); p.drawPath(sil)
        p.restore()

def fx_css(o):
    """CSS implementing an object's filter effects at publish:
      shadow/glow → `filter: drop-shadow(...)`
      reflection  → `-webkit-box-reflect: below <gap> <fade-gradient>`
      bevel       → two `inset` box-shadows (an approximation of the 3-D edge)
    Feather is canvas/PDF-only (no faithful CSS), so it emits nothing here."""
    out = ''
    parts = []; sh = o.get('shadow'); gl = o.get('glow')
    if sh:
        parts.append(f"drop-shadow({sh.get('dx', 6):g}px {sh.get('dy', 6):g}px "
                     f"{max(0, sh.get('blur', 8)):g}px {_rgba(sh.get('color', '#000'), sh.get('opacity', 45))})")
    if gl:
        c = _rgba(gl.get('color', '#ffe08a'), gl.get('opacity', 70)); b = max(1, gl.get('blur', 12))
        parts.append(f"drop-shadow(0 0 {b:g}px {c}) drop-shadow(0 0 {b:g}px {c})")
    if parts: out += 'filter:' + ' '.join(parts) + ';'
    rf = o.get('reflect')
    if rf:
        op = max(0, min(100, rf.get('opacity', 50))) / 100.0
        fall = max(1, min(100, rf.get('falloff', 60)))   # % of height before fully faded
        gap = rf.get('gap', 4)
        grad = (f"linear-gradient(transparent 0%, transparent {max(0, 100 - fall):g}%, "
                f"rgba(255,255,255,{op:g}) 100%)")
        out += f"-webkit-box-reflect:below {gap:g}px {grad};"
    bv = o.get('bevel')
    if bv:
        depth = max(1, bv.get('depth', 4)); soft = max(0, bv.get('soft', 2))
        light = max(0, min(100, bv.get('light', 70))) / 100.0; ang = math.radians(bv.get('dir', 135))
        dx = math.cos(ang) * depth; dy = -math.sin(ang) * depth   # CSS y is down
        hi = f"rgba(255,255,255,{light * 0.7:g})"; lo = f"rgba(0,0,0,{light * 0.6:g})"
        out += (f"box-shadow:inset {dx:g}px {dy:g}px {soft:g}px {hi},"
                f"inset {-dx:g}px {-dy:g}px {soft:g}px {lo};")
    return out

def mask_css(o):
    """CSS mask-image implementing an object's transparency gradient (o['agrad']) at
    publish — a linear black→transparent fade whose alpha is the a1..a2 opacity."""
    ag = o.get('agrad')
    if not ag: return ''
    a1 = max(0, min(100, ag.get('a1', 100))) / 100.0; a2 = max(0, min(100, ag.get('a2', 0))) / 100.0
    deg = (90 - ag.get('angle', 0)) % 360   # maths CCW-from-+x → CSS CW-from-up
    grad = f"linear-gradient({deg:g}deg, rgba(0,0,0,{a1:g}) 0%, rgba(0,0,0,{a2:g}) 100%)"
    return f"-webkit-mask-image:{grad};mask-image:{grad};"

def anim_attr(o):
    """A `data-animate` attribute for an object's scroll-into-view animation ('' if none).
    It is emitted AFTER the style attribute so the publish `lift` regex still matches the
    class+style pair; the shared IntersectionObserver script in page_html reads it."""
    a = (o.get('anim') or '').strip()
    if not a:
        return ''
    return f' data-animate="{esc(a)}"'

# ---------------------------------------------------------------- Lines & arrowheads
def _line_ends(o):
    """The two endpoints (x1,y1,x2,y2) of a line object within its box."""
    pw = max(1, o.get('strokeW', 2)); w, h = o['w'], o['h']
    if h <= pw + 2: return (0, h / 2, w, h / 2)
    if w <= pw + 2: return (w / 2, 0, w / 2, h)
    if o.get('flip'): return (0, h, w, 0)
    return (0, 0, w, h)

def _arrowhead_pts(fx, fy, tx, ty, pw):
    """Triangle points for an arrowhead at (tx,ty) pointing away from (fx,fy)."""
    ang = math.atan2(ty - fy, tx - fx); size = 7 + pw * 2.2
    a1, a2 = ang + math.radians(152), ang - math.radians(152)
    return [(tx, ty), (tx + size * math.cos(a1), ty + size * math.sin(a1)),
            (tx + size * math.cos(a2), ty + size * math.sin(a2))]

def _svg_poly(pts, color):
    return f'<polygon points="{" ".join(f"{a:g},{b:g}" for a, b in pts)}" fill="{color}"/>'

def paint_obj(p, o, site, page, hide_text=False, edit=True):
    # Transparency gradient (o['agrad']): render the object to a temp layer, multiply
    # its alpha by a linear a1→a2 fade across `angle`, then draw the masked layer back.
    # Composes with flat opacity because we draw the layer at the painter's opacity.
    ag = o.get('agrad')
    if ag and o['type'] in ('shape', 'text', 'artistic', 'button', 'picture'):
        w, h = o['w'], o['h']
        sx = math.hypot(p.worldTransform().m11(), p.worldTransform().m12()) or 1  # device px per logical px
        sx = max(0.5, min(sx, 8))
        W, H = max(1, int(math.ceil(w * sx))), max(1, int(math.ceil(h * sx)))
        layer = QImage(W, H, QImage.Format_ARGB32_Premultiplied); layer.fill(Qt.transparent)
        lp = QPainter(layer)
        lp.setRenderHint(QPainter.Antialiasing); lp.setRenderHint(QPainter.SmoothPixmapTransform)
        lp.scale(sx, sx)
        _paint_obj_body(lp, o, site, page, hide_text, edit)   # object drawn opaque into the layer
        # alpha mask: a1..a2 opacity across the gradient angle, applied with DestinationIn
        ang = math.radians(ag.get('angle', 0)); dx, dy = math.cos(ang), math.sin(ang)
        mg = QLinearGradient(w / 2 - dx * w / 2, h / 2 - dy * h / 2, w / 2 + dx * w / 2, h / 2 + dy * h / 2)
        mg.setColorAt(0, QColor(0, 0, 0, int(round(max(0, min(100, ag.get('a1', 100))) * 2.55))))
        mg.setColorAt(1, QColor(0, 0, 0, int(round(max(0, min(100, ag.get('a2', 0))) * 2.55))))
        lp.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        lp.setPen(Qt.NoPen); lp.setBrush(QBrush(mg)); lp.drawRect(QRectF(0, 0, w, h))
        lp.end()
        p.drawImage(QRectF(0, 0, w, h), layer)              # at the painter's current opacity
        return
    _paint_obj_body(p, o, site, page, hide_text, edit)

def _paint_obj_body(p, o, site, page, hide_text=False, edit=True):
    t, w, h = o['type'], o['w'], o['h']
    r = QRectF(0, 0, w, h)
    rad = o.get('radius', 0)
    if o.get('reflect'): draw_object_reflect(p, o, site, page, hide_text, edit)
    draw_object_fx(p, o)
    def box():
        sw = o.get('strokeW', 0) if o.get('stroke') else 0
        rr = r.adjusted(sw / 2, sw / 2, -sw / 2, -sw / 2)
        p.setPen(obj_pen(o)); p.setBrush(obj_brush(o))
        if rad: p.drawRoundedRect(rr, rad, rad)
        else: p.drawRect(rr)
    if t == 'panel':
        # A styled container box. Rendered just like a filled/stroked rounded rectangle; the
        # objects that sit on top of it simply draw over it (and on publish are wrapped by it).
        sw = o.get('strokeW', 0) if o.get('stroke') else 0
        rr = r.adjusted(sw / 2, sw / 2, -sw / 2, -sw / 2)
        p.setPen(obj_pen(o)); p.setBrush(obj_brush(o))
        if rad: p.drawRoundedRect(rr, rad, rad)
        else: p.drawRect(rr)
    elif t == 'shape':
        sw = o.get('strokeW', 0); rr = r.adjusted(sw / 2, sw / 2, -sw / 2, -sw / 2)
        p.setPen(obj_pen(o)); p.setBrush(obj_brush(o))
        sh = o.get('shape', 'rect')
        if sh == 'ellipse': p.drawEllipse(rr)
        elif sh == 'rect' or sh not in QS_KEYS:
            p.drawRoundedRect(rr, rad, rad) if rad else p.drawRect(rr)
        else:
            p.save(); p.translate(rr.x(), rr.y())
            p.drawPath(quickshape_path(sh, rr.width(), rr.height())); p.restore()
    elif t == 'line':
        pw = max(1, o.get('strokeW', 2))
        pn = QPen(QColor(o.get('stroke', '#000')), pw); pn.setStyle(DASH.get(o.get('dash', 'solid'))); pn.setCapStyle(Qt.FlatCap)
        p.setPen(pn)
        x1, y1, x2, y2 = _line_ends(o)
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        arr = o.get('arrow', 'none')
        if arr != 'none':
            p.save(); p.setPen(Qt.NoPen); p.setBrush(QColor(o.get('stroke', '#000')))
            if arr in ('end', 'both'):
                p.drawPolygon(QPolygonF([QPointF(a, b) for a, b in _arrowhead_pts(x1, y1, x2, y2, pw)]))
            if arr in ('start', 'both'):
                p.drawPolygon(QPolygonF([QPointF(a, b) for a, b in _arrowhead_pts(x2, y2, x1, y1, pw)]))
            p.restore()
    elif t == 'picture':
        path = QPainterPath(); path.addRoundedRect(r, rad, rad)
        p.save(); p.setClipPath(path)
        pm = pixmap_for(site, o.get('src')) if o.get('src') else None
        if pm and not pm.isNull():
            pw_, ph_ = pm.width(), pm.height(); fit = o.get('fit', 'cover')
            if fit == 'stretch':
                p.drawPixmap(r, pm, QRectF(0, 0, pw_, ph_))
            elif fit == 'contain':
                sc = min(w / pw_, h / ph_); tw, th = pw_ * sc, ph_ * sc
                if o.get('fill'): p.fillRect(r, QColor(o['fill']))
                p.drawPixmap(QRectF((w - tw) / 2, (h - th) / 2, tw, th), pm, QRectF(0, 0, pw_, ph_))
            else:
                sc = max(w / pw_, h / ph_); sw_, sh_ = w / sc, h / sc
                p.drawPixmap(r, pm, QRectF((pw_ - sw_) / 2, (ph_ - sh_) / 2, sw_, sh_))
        else:
            p.fillRect(r, QColor('#dde2e5')); p.setPen(QPen(QColor('#b5bdc2'), 1))
            p.drawLine(r.topLeft(), r.bottomRight()); p.drawLine(r.topRight(), r.bottomLeft())
            if edit:
                f = QFont(); f.setPixelSize(13); p.setFont(f); p.setPen(QColor('#4b555b'))
                lbl = QRectF(0, h / 2 - 14, w, 28); p.fillRect(lbl.adjusted(w * .15, 0, -w * .15, 0), QColor('#dde2e5'))
                p.drawText(lbl, Qt.AlignCenter, 'Double-click to add a picture')
        p.restore()
        if o.get('strokeW', 0) > 0:
            p.setPen(obj_pen(o)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, rad, rad)
        if edit and (o.get('rollover') or o.get('popup') or (o.get('popuptext') or '').strip()):
            # A small corner badge marking a picture that has a hover rollover / pop-up set.
            bw = 56; br = QRectF(w - bw - 6, 6, bw, 18)
            p.setPen(Qt.NoPen); p.setBrush(QColor(42, 125, 107, 220)); p.drawRoundedRect(br, 9, 9)
            f = QFont(); f.setPixelSize(11); f.setBold(True); p.setFont(f); p.setPen(QColor('#ffffff'))
            p.drawText(br, Qt.AlignCenter, 'rollover')
    elif t == 'lightbox':
        # Same frame as a picture, plus a magnifier badge so it reads as "click to enlarge".
        path = QPainterPath(); path.addRoundedRect(r, rad, rad)
        p.save(); p.setClipPath(path)
        pm = pixmap_for(site, o.get('src')) if o.get('src') else None
        if pm and not pm.isNull():
            pw_, ph_ = pm.width(), pm.height(); fit = o.get('fit', 'cover')
            if fit == 'stretch':
                p.drawPixmap(r, pm, QRectF(0, 0, pw_, ph_))
            elif fit == 'contain':
                sc = min(w / pw_, h / ph_); tw, th = pw_ * sc, ph_ * sc
                if o.get('fill'): p.fillRect(r, QColor(o['fill']))
                p.drawPixmap(QRectF((w - tw) / 2, (h - th) / 2, tw, th), pm, QRectF(0, 0, pw_, ph_))
            else:
                sc = max(w / pw_, h / ph_); sw_, sh_ = w / sc, h / sc
                p.drawPixmap(r, pm, QRectF((pw_ - sw_) / 2, (ph_ - sh_) / 2, sw_, sh_))
        else:
            p.fillRect(r, QColor('#dde2e5')); p.setPen(QPen(QColor('#b5bdc2'), 1))
            p.drawLine(r.topLeft(), r.bottomRight()); p.drawLine(r.topRight(), r.bottomLeft())
            if edit:
                f = QFont(); f.setPixelSize(13); p.setFont(f); p.setPen(QColor('#4b555b'))
                lbl = QRectF(0, h / 2 - 14, w, 28); p.fillRect(lbl.adjusted(w * .15, 0, -w * .15, 0), QColor('#dde2e5'))
                p.drawText(lbl, Qt.AlignCenter, 'Double-click to add a picture')
        p.restore()
        # magnifier badge, bottom-right
        bs = max(18, min(w, h) * 0.18); bx, by = w - bs - 8, h - bs - 8
        p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 120))
        p.drawRoundedRect(QRectF(bx, by, bs, bs), bs * 0.22, bs * 0.22)
        p.setPen(QPen(QColor('#ffffff'), max(1.5, bs * 0.09))); p.setBrush(Qt.NoBrush)
        rr = bs * 0.26; cx2, cy2 = bx + bs * 0.42, by + bs * 0.42
        p.drawEllipse(QPointF(cx2, cy2), rr, rr)
        p.drawLine(QPointF(cx2 + rr * 0.7, cy2 + rr * 0.7), QPointF(bx + bs * 0.82, by + bs * 0.82))
        if o.get('strokeW', 0) > 0:
            p.setPen(obj_pen(o)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, rad, rad)
    elif t == 'gallery':
        imgs = o.get('images') or []
        pm = pixmap_for(site, imgs[0]) if imgs else None
        path = QPainterPath(); path.addRoundedRect(r, rad, rad)
        p.save(); p.setClipPath(path)
        if pm and not pm.isNull():
            pw_, ph_ = pm.width(), pm.height(); sc = max(w / pw_, h / ph_); sw_, sh_ = w / sc, h / sc
            p.drawPixmap(r, pm, QRectF((pw_ - sw_) / 2, (ph_ - sh_) / 2, sw_, sh_))
        else:
            p.fillRect(r, QColor('#dde2e5'))
        if edit:
            f = QFont(); f.setPixelSize(12); p.setFont(f)
            label = f'▶ Photo gallery · {len(imgs)} photo' + ('' if len(imgs) == 1 else 's') if imgs else 'Double-click to add photos'
            fm = QFontMetrics(f); lw = fm.horizontalAdvance(label) + 16
            lr = QRectF(8, h - 30, lw, 22) if imgs else QRectF((w - lw) / 2, h / 2 - 11, lw, 22)
            p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 150)); p.drawRoundedRect(lr, 4, 4)
            p.setPen(QColor('#ffffff')); p.drawText(lr, Qt.AlignCenter, label)
        p.restore()
    elif t == 'slider':
        # Canvas shows slide 1 (image + heading/caption/button overlay) plus a slide badge.
        slides = o.get('slides') or []
        s0 = slides[0] if slides else None
        path = QPainterPath(); path.addRoundedRect(r, rad, rad)
        p.save(); p.setClipPath(path)
        pm = pixmap_for(site, s0.get('image')) if s0 and s0.get('image') else None
        if pm and not pm.isNull():
            pw_, ph_ = pm.width(), pm.height(); sc = max(w / pw_, h / ph_); sw_, sh_ = w / sc, h / sc
            p.drawPixmap(r, pm, QRectF((pw_ - sw_) / 2, (ph_ - sh_) / 2, sw_, sh_))
        else:
            p.fillRect(r, QColor('#c6ccd1'))
        # darkening scrim so overlaid text is legible
        ov = max(0, min(100, o.get('overlay', 40)))
        if s0 and (s0.get('heading') or s0.get('caption') or s0.get('btn')) and ov:
            p.fillRect(r, QColor(0, 0, 0, int(ov * 255 / 100)))
        if s0 and (s0.get('heading') or s0.get('caption') or s0.get('btn')):
            ink = QColor(o.get('ink', '#ffffff'))
            ty = h / 2 - 20
            if s0.get('heading'):
                f = QFont(o.get('font', 'Noto Sans')); f.setPixelSize(max(16, int(h * 0.09))); f.setBold(True); p.setFont(f)
                p.setPen(ink); p.drawText(QRectF(20, ty, w - 40, h * 0.25), Qt.AlignCenter | Qt.TextWordWrap, s0['heading']); ty += h * 0.16
            if s0.get('caption'):
                f = QFont(o.get('font', 'Noto Sans')); f.setPixelSize(max(11, int(h * 0.05))); p.setFont(f)
                p.setPen(ink); p.drawText(QRectF(20, ty, w - 40, h * 0.18), Qt.AlignCenter | Qt.TextWordWrap, s0['caption']); ty += h * 0.12
            if s0.get('btn'):
                f = QFont(o.get('font', 'Noto Sans')); f.setPixelSize(max(11, int(h * 0.045))); f.setBold(True); p.setFont(f)
                fm = QFontMetrics(f); bw = fm.horizontalAdvance(s0['btn']) + 32
                br = QRectF((w - bw) / 2, ty + 6, bw, max(26, h * 0.1))
                p.setPen(Qt.NoPen); p.setBrush(QColor(o.get('accent', '#2a7d6b'))); p.drawRoundedRect(br, 6, 6)
                p.setPen(ink); p.drawText(br, Qt.AlignCenter, s0['btn'])
        # prev/next arrow hints + dots
        if o.get('arrows', True) and len(slides) > 1:
            p.setPen(QColor(255, 255, 255, 230)); f = QFont(); f.setPixelSize(max(18, int(h * 0.11))); f.setBold(True); p.setFont(f)
            p.drawText(QRectF(6, 0, 36, h), Qt.AlignCenter, '‹'); p.drawText(QRectF(w - 42, 0, 36, h), Qt.AlignCenter, '›')
        if o.get('dots', True) and slides:
            n = len(slides); dg = 14; tot = n * dg; dx = (w - tot) / 2
            for i in range(n):
                p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 235 if i == 0 else 120))
                p.drawEllipse(QPointF(dx + i * dg + dg / 2, h - 16), 4, 4)
        p.restore()
        if edit:
            f = QFont(); f.setPixelSize(12); p.setFont(f)
            label = f'▦ Slider · {len(slides)} slide' + ('' if len(slides) == 1 else 's') if slides else 'Double-click to add slides'
            fm = QFontMetrics(f); lw = fm.horizontalAdvance(label) + 16
            lr = QRectF(8, 8, lw, 22)
            p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 150)); p.drawRoundedRect(lr, 4, 4)
            p.setPen(QColor('#ffffff')); p.drawText(lr, Qt.AlignCenter, label)
        if o.get('strokeW', 0) > 0:
            p.setPen(obj_pen(o)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, rad, rad)
    elif t == 'paypal':
        mode = o.get('mode', 'buynow')
        label = dict((m[0], m[1]) for m in PAYPAL_MODES).get(mode, 'Buy Now')
        col = QColor('#ffc439') if mode != 'donate' else QColor('#0070ba')
        fg = QColor('#111111') if mode != 'donate' else QColor('#ffffff')
        p.setPen(QPen(QColor('#e0a800'), 1) if mode != 'donate' else Qt.NoPen)
        p.setBrush(col); p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), min(rad or 8, h / 2), min(rad or 8, h / 2))
        f = QFont(o.get('font', 'Noto Sans')); f.setPixelSize(max(12, int(h * 0.34))); f.setBold(True); p.setFont(f)
        p.setPen(fg)
        txt = 'PayPal  ' + label
        p.drawText(r, Qt.AlignCenter, txt)
        if edit and not o.get('business') and not o.get('hosted'):
            f2 = QFont(); f2.setPixelSize(10); p.setFont(f2); p.setPen(QColor(0, 0, 0, 160))
            p.drawText(QRectF(0, h - 14, w, 14), Qt.AlignCenter, 'double-click to set PayPal')
    elif t in ('text', 'artistic', 'button'):
        box()
        if not hide_text:
            doc = make_doc(o)
            pad = o.get('pad', 8) if t == 'text' else 0
            y = pad
            if t == 'button': y = (h - doc.size().height()) / 2
            ctx = QAbstractTextDocumentLayout.PaintContext()
            ctx.palette.setColor(QPalette.Text, QColor(o.get('color', '#000')))
            p.save(); p.setClipRect(r); p.translate(pad, y)
            doc.documentLayout().draw(p, ctx); p.restore()
    elif t == 'nav':
        if o.get('fill'): p.fillRect(r, QColor(o['fill']))
        f = qfont(o); p.setFont(f); fm = QFontMetrics(f)
        items = nav_items(site, o); padx, gap = int(o.get('pad', 14)), int(o.get('gap', 6))
        ih = fm.height() + 16
        acc, ink = QColor(o.get('accent', '#2a7d6b')), QColor(o.get('accentInk', '#ffffff'))
        style = o.get('style', 'pills')
        rects = []
        if o.get('orient') == 'v':
            y = 0
            for q, kids in items:
                rects.append((q, QRectF(0, y, w, ih))); y += ih + gap
        else:
            split = int(o.get('split') or 0)
            widths = [fm.horizontalAdvance(nav_label(o, q)) + 2 * padx for q, _ in items]
            if 0 < split < len(items):
                # Grouped bar: first `split` items pinned to the left, the rest pushed to the right edge.
                y0 = (h - ih) / 2; x = 0
                for i in range(split):
                    rects.append((items[i][0], QRectF(x, y0, widths[i], ih))); x += widths[i] + gap
                rx = w - (sum(widths[split:]) + gap * (len(items) - split - 1))
                for i in range(split, len(items)):
                    rects.append((items[i][0], QRectF(rx, y0, widths[i], ih))); rx += widths[i] + gap
            else:
                rows, row, rw = [], [], 0
                for (q, _), wi in zip(items, widths):
                    if row and rw + gap + wi > w: rows.append((row, rw)); row, rw = [], 0
                    rw += (gap if row else 0) + wi; row.append((q, wi))
                if row: rows.append((row, rw))
                y0 = (h - ih) / 2 if len(rows) == 1 else 0
                for row, rw in rows:
                    x = {'center': (w - rw) / 2, 'right': w - rw}.get(o.get('align', 'left'), 0)
                    for q, wi in row:
                        rects.append((q, QRectF(x, y0, wi, ih))); x += wi + gap
                    y0 += ih + gap
        for q, rr in rects:
            on = page is not None and q['id'] == page['id']
            col = QColor(o.get('color', '#000'))
            p.setPen(Qt.NoPen)
            if style == 'tabs':
                path = QPainterPath(); path.addRoundedRect(rr, 6, 6)
                p.fillPath(path, acc if on else QColor(0, 0, 0, 16))
                if on: col = ink
            elif style == 'pills' and on:
                p.setBrush(acc); p.drawRoundedRect(rr, ih / 2, ih / 2); col = ink
            elif style == 'underline' and on:
                p.fillRect(QRectF(rr.left(), rr.bottom() - 2, rr.width(), 2), acc)
            elif style == 'plain' and on:
                col = acc
            p.setPen(col); p.drawText(rr, Qt.AlignCenter, nav_label(o, q))
    elif t == 'table':
        cells = o.get('cells') or [['']]
        n, mcols = len(cells), max(len(rw) for rw in cells)
        rh, cw = h / n, w / mcols
        p.fillRect(r, QColor(o.get('fill') or '#ffffff'))
        p.fillRect(QRectF(0, 0, w, rh), QColor(o.get('head', '#eeeeee')))
        f = qfont(o); fb = QFont(f); fb.setBold(True)
        p.setPen(QPen(QColor(o.get('stroke', '#cccccc')), 1))
        for i in range(n + 1): p.drawLine(QPointF(0, min(i * rh, h - .5)), QPointF(w, min(i * rh, h - .5)))
        for j in range(mcols + 1): p.drawLine(QPointF(min(j * cw, w - .5), 0), QPointF(min(j * cw, w - .5), h))
        p.setPen(QColor(o.get('color', '#000')))
        for i, row in enumerate(cells):
            p.setFont(fb if i == 0 else f)
            for j, txt in enumerate(row):
                cr = QRectF(j * cw + 10, i * rh, cw - 20, rh)
                p.drawText(cr, Qt.AlignVCenter | Qt.AlignLeft, QFontMetrics(p.font()).elidedText(re.sub('<[^>]+>', '', str(txt)), Qt.ElideRight, int(cr.width())))
    elif t == 'form':
        f = qfont(o); p.setFont(f); fm = QFontMetrics(f)
        y, col = 0, QColor(o.get('color', '#222'))
        for fld in o.get('fields', []):
            p.setPen(col); p.drawText(QRectF(0, y, w, fm.height()), Qt.AlignLeft, fld); y += fm.height() + 4
            big = any(k in fld.lower() for k in ('message', 'help', 'comment', 'enquiry', 'details'))
            fh = 84 if big else fm.height() + 16
            p.setPen(QPen(QColor('#c9d1d6'), 1)); p.setBrush(QColor('#ffffff'))
            p.drawRoundedRect(QRectF(.5, y + .5, w - 1, fh), 6, 6); y += fh + 10
        bw = fm.horizontalAdvance(o.get('submit', 'Send')) + 40
        p.setPen(Qt.NoPen); p.setBrush(QColor(o.get('accent', '#2a7d6b')))
        br = QRectF(0, y, bw, fm.height() + 20); p.drawRoundedRect(br, 6, 6)
        fb = QFont(f); fb.setBold(True); p.setFont(fb); p.setPen(QColor('#ffffff'))
        p.drawText(br, Qt.AlignCenter, o.get('submit', 'Send'))
    elif t == 'search':
        f = qfont(o); p.setFont(f); fm = QFontMetrics(f)
        fb = QFont(f); fb.setBold(True)
        lbl = o.get('submit', 'Search'); bw = QFontMetrics(fb).horizontalAdvance(lbl) + 40; gap = 8
        iw = max(12, w - bw - gap)
        p.setPen(QPen(QColor('#c9d1d6'), 1)); p.setBrush(QColor('#ffffff'))
        p.drawRoundedRect(QRectF(.5, .5, iw - 1, h - 1), 6, 6)
        p.setPen(QColor('#9aa0a6'))
        p.drawText(QRectF(12, 0, iw - 20, h), Qt.AlignVCenter | Qt.AlignLeft, o.get('placeholder', 'Search…'))
        p.setPen(Qt.NoPen); p.setBrush(QColor(o.get('accent', '#2a7d6b')))
        br = QRectF(w - bw, 0, bw, h); p.drawRoundedRect(br, 6, 6)
        p.setFont(fb); p.setPen(QColor('#ffffff')); p.drawText(br, Qt.AlignCenter, lbl)
    elif t == 'audio':
        p.setPen(Qt.NoPen); p.setBrush(QColor(o.get('fill', '#eef1f4')))
        rr = o.get('radius', 8); p.drawRoundedRect(QRectF(0, 0, w, h), rr, rr)
        cr = min(h * 0.34, 15); cx, cy = cr + 12, h / 2
        p.setBrush(QColor(o.get('accent', '#2a7d6b'))); p.drawEllipse(QPointF(cx, cy), cr, cr)
        p.setBrush(QColor('#ffffff'))
        p.drawPolygon(QPolygonF([QPointF(cx - cr * 0.3, cy - cr * 0.45), QPointF(cx - cr * 0.3, cy + cr * 0.45), QPointF(cx + cr * 0.5, cy)]))
        lx = cx + cr + 12
        p.save(); p.setPen(QPen(QColor(o.get('color', '#2b2b2b')), 2)); p.setOpacity(0.2)
        p.drawLine(QPointF(lx, cy), QPointF(w - 12, cy)); p.restore()
        p.setPen(QColor(o.get('color', '#2b2b2b'))); p.setFont(qfont(o))
        trks = o.get('tracks') or []
        if trks:   # playlist mode — show track count, not a single-track caption
            cap = f'♪ Playlist · {len(trks)} track' + ('' if len(trks) == 1 else 's')
        else:
            cap = o.get('title') or ('Audio' if (o.get('src') or o.get('url')) else 'Audio — double-click to add a file or link')
        p.drawText(QRectF(lx, 2, w - lx - 10, h - 4), Qt.AlignLeft | Qt.AlignVCenter, cap)
    elif t == 'youtube':
        vid = re.sub(r'[^A-Za-z0-9_-]', '', o.get('video', ''))[:11]
        pm = _YT_THUMBS.get(vid) if vid else None
        if pm and not pm.isNull():   # draw the real poster, cropped to COVER the frame
            sp = pm.scaled(max(1, int(w)), max(1, int(h)), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.save(); p.setClipRect(QRectF(0, 0, w, h))
            p.drawPixmap(QRectF(0, 0, w, h), sp, QRectF((sp.width() - w) / 2, (sp.height() - h) / 2, w, h))
            p.restore()
        else:
            p.fillRect(QRectF(0, 0, w, h), QColor('#0f0f0f'))
        bw2 = max(16, min(w, h) * 0.16); cx, cy = w / 2, h / 2
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 0, 0, 235))
        p.drawRoundedRect(QRectF(cx - bw2, cy - bw2 * 0.7, bw2 * 2, bw2 * 1.4), bw2 * 0.35, bw2 * 0.35)
        p.setBrush(QColor('#ffffff'))
        p.drawPolygon(QPolygonF([QPointF(cx - bw2 * 0.28, cy - bw2 * 0.45), QPointF(cx - bw2 * 0.28, cy + bw2 * 0.45), QPointF(cx + bw2 * 0.5, cy)]))
        if not (pm and not pm.isNull()):
            cap = ('YouTube · ' + o['video']) if o.get('video') else 'YouTube video — double-click to add a link'
            p.setFont(qfont(o)); p.setPen(QColor('#aaaaaa'))
            p.drawText(QRectF(6, h - 24, w - 12, 20), Qt.AlignHCenter | Qt.AlignVCenter, cap)
    elif t == 'vimeo':
        # Editor placeholder — the embedded player appears on preview/publish.
        p.fillRect(QRectF(0, 0, w, h), QColor('#0f0f0f'))
        bw2 = max(16, min(w, h) * 0.16); cx, cy = w / 2, h / 2
        p.setPen(Qt.NoPen); p.setBrush(QColor(0x1a, 0xb7, 0xea, 235))   # Vimeo blue
        p.drawRoundedRect(QRectF(cx - bw2, cy - bw2 * 0.7, bw2 * 2, bw2 * 1.4), bw2 * 0.35, bw2 * 0.35)
        p.setBrush(QColor('#ffffff'))
        p.drawPolygon(QPolygonF([QPointF(cx - bw2 * 0.28, cy - bw2 * 0.45), QPointF(cx - bw2 * 0.28, cy + bw2 * 0.45), QPointF(cx + bw2 * 0.5, cy)]))
        cap = ('Vimeo · ' + o['video']) if o.get('video') else 'Vimeo video — double-click to add a link'
        p.setFont(qfont(o)); p.setPen(QColor('#aaaaaa'))
        p.drawText(QRectF(6, h - 24, w - 12, 20), Qt.AlignHCenter | Qt.AlignVCenter, cap)
    elif t == 'map':
        # Editor placeholder — the real interactive map only appears on preview/publish.
        p.fillRect(QRectF(0, 0, w, h), QColor('#e8eaed'))
        # faint "road" lines so it reads as a map
        p.setPen(QPen(QColor('#cfd4da'), 2))
        for gy in range(int(h / 48) + 1):
            p.drawLine(QPointF(0, gy * 48 + 24), QPointF(w, gy * 48 + 24))
        for gx in range(int(w / 48) + 1):
            p.drawLine(QPointF(gx * 48 + 24, 0), QPointF(gx * 48 + 24, h))
        # a map pin in the centre
        cx, cy = w / 2, h / 2 - 6; pin = max(14, min(w, h) * 0.12)
        p.setPen(Qt.NoPen); p.setBrush(QColor('#d93025'))
        p.drawEllipse(QPointF(cx, cy), pin, pin)
        p.drawPolygon(QPolygonF([QPointF(cx - pin * 0.7, cy + pin * 0.4), QPointF(cx + pin * 0.7, cy + pin * 0.4), QPointF(cx, cy + pin * 1.8)]))
        p.setBrush(QColor('#ffffff')); p.drawEllipse(QPointF(cx, cy), pin * 0.42, pin * 0.42)
        p.setFont(qfont(o)); p.setPen(QColor('#5f6368'))
        cap = ('Map · ' + o['place']) if o.get('place') else 'Google Map — double-click to set a location'
        p.drawText(QRectF(6, h - 26, w - 12, 20), Qt.AlignHCenter | Qt.AlignVCenter, cap)
    elif t == 'share':
        f = qfont(dict(o, bold=True)); p.setFont(f); fm = QFontMetrics(f)
        x, bh, gap = 0, fm.height() + 18, o.get('gap', 8)
        for nid in o.get('nets', []):
            if nid not in NET: continue
            _, label, col, _ = NET[nid]; bw = fm.horizontalAdvance(label) + 28
            br = QRectF(x, (h - bh) / 2, bw, bh)
            if o.get('style') == 'outline':
                p.setPen(QPen(QColor(col), 1.5)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(br.adjusted(.75, .75, -.75, -.75), o.get('radius', 6), o.get('radius', 6))
                p.setPen(QColor(col))
            else:
                p.setPen(Qt.NoPen); p.setBrush(QColor(col)); p.drawRoundedRect(br, o.get('radius', 6), o.get('radius', 6)); p.setPen(QColor('#ffffff'))
            p.drawText(br, Qt.AlignCenter, label); x += bw + gap
    elif t == 'html':
        p.setPen(QPen(QColor('#7a858b'), 1, Qt.DashLine)); p.setBrush(QColor(240, 243, 245, 230)); p.drawRect(r.adjusted(.5, .5, -.5, -.5))
        f = QFont('monospace'); f.setPixelSize(12); p.setFont(f); p.setPen(QColor('#3b454b'))
        first = (o.get('code', '').strip().splitlines() or [''])[0]
        p.drawText(r.adjusted(10, 8, -10, -8), Qt.AlignLeft | Qt.AlignTop, '</> HTML fragment (shows when you preview or publish)\n' + first)
    elif t == 'newsfeed':
        hub = page
        if o.get('source'):
            hub = next((q for q in site['pages'] if q['id'] == o['source']), page)
        items = news_items_for(site, hub, with_date=False) if page else []   # fast: no byline scan on repaint
        acc = QColor(o.get('accent', '#2a7d6b'))
        p.setPen(QPen(QColor('#d4dade'), 1)); p.setBrush(QColor('#f3f6f8'))
        p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), 8, 8)
        f = qfont(o); fb = QFont(f); fb.setBold(True)
        if not items:
            p.setFont(f); p.setPen(QColor('#8a949a'))
            p.drawText(r, Qt.AlignCenter, '📰 News Feed\nAdd news pages under this page, then they appear here.')
        else:
            y, cardh, gap, pad = 8.0, 66.0, 10.0, 8.0
            for it in items:
                if y + cardh > h - 2: break
                cr = QRectF(pad, y, w - 2 * pad, cardh)
                p.setPen(QPen(QColor('#dfe5e9'), 1)); p.setBrush(QColor('#ffffff')); p.drawRoundedRect(cr, 6, 6)
                tb = QRectF(cr.x() + 6, cr.y() + 6, cardh - 12, cardh - 12)
                p.setPen(Qt.NoPen); p.setBrush(QColor('#e7edf0')); p.drawRoundedRect(tb, 4, 4)
                tx = tb.right() + 10; tw = cr.right() - tx - 8
                p.setFont(fb); p.setPen(acc)
                p.drawText(QRectF(tx, cr.y() + 8, tw, 20), Qt.AlignVCenter | Qt.AlignLeft,
                           QFontMetrics(fb).elidedText(it['title'], Qt.ElideRight, int(tw)))
                p.setFont(f); p.setPen(QColor('#6b7378'))
                p.drawText(QRectF(tx, cr.y() + 30, tw, cardh - 36), Qt.TextWordWrap,
                           QFontMetrics(f).elidedText(it['excerpt'] or '', Qt.ElideRight, int(tw) * 2))
                y += cardh + gap
    elif t == 'rotator':
        box()
        f = qfont(dict(o, bold=o.get('bold', True))); p.setFont(f); fm = QFontMetrics(f)
        phrases = [x for x in (o.get('phrases') or []) if (x or '').strip()] or ['']
        txt = (o.get('prefix') or '') + phrases[0] + (o.get('suffix') or '')
        p.setPen(QColor(o.get('color', '#1f2a30')))
        p.drawText(QRectF(4, 0, w - 8, h), int(_q_align(o.get('align', 'left')) | Qt.AlignVCenter), txt)
        if edit:
            _badge(p, w, '↻ rotator · %d' % len(phrases))
    elif t == 'accordion':
        f = qfont(o); p.setFont(f); fm = QFontMetrics(f); fb = QFont(f); fb.setBold(True)
        items = o.get('items') or []; acc = QColor(o.get('accent', '#2a7d6b'))
        y = 0.0
        for i, it in enumerate(items):
            rh = fm.height() + 24
            if y + rh > h: break
            cr = QRectF(0, y, w, rh)
            p.setPen(QPen(QColor(o.get('stroke', '#d4dade')), 1)); p.setBrush(QColor(o.get('cardbg', '#ffffff')))
            p.drawRoundedRect(cr.adjusted(.5, .5, -.5, -.5), 8, 8)
            p.setFont(fb); p.setPen(QColor(o.get('color', '#2b2b2b')))
            p.drawText(cr.adjusted(14, 0, -30, 0), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(fb).elidedText(it.get('q', ''), Qt.ElideRight, int(w - 48)))
            p.setPen(acc); p.drawText(QRectF(w - 26, y, 20, rh), Qt.AlignCenter, '+')
            y += rh + 10
        if edit:
            _badge(p, w, '▸ FAQ · %d' % len(items))
    elif t == 'skills':
        f = qfont(o); p.setFont(f); fm = QFontMetrics(f)
        bars = o.get('bars') or []; acc = QColor(o.get('accent', '#2a7d6b')); trk = QColor(o.get('track', '#e4e9ec'))
        bh = int(o.get('height', 18)); gap = 12
        total = len(bars) * (bh + fm.height() + 6 + gap)
        y = max(0, (h - total) / 2)
        for b in bars:
            pct = max(0, min(100, int(b.get('pct', 0))))
            p.setPen(QColor(o.get('color', '#2b2b2b'))); p.setFont(QFont(f))
            p.drawText(QRectF(0, y, w, fm.height()), Qt.AlignLeft, b.get('label', ''))
            if o.get('showpct', True):
                p.drawText(QRectF(0, y, w, fm.height()), Qt.AlignRight, f'{pct}%')
            y += fm.height() + 5
            p.setPen(Qt.NoPen); p.setBrush(trk); p.drawRoundedRect(QRectF(0, y, w, bh), bh / 2, bh / 2)
            p.setBrush(acc); p.drawRoundedRect(QRectF(0, y, w * pct / 100, bh), bh / 2, bh / 2)
            y += bh + gap
        if edit:
            _badge(p, w, '▮ skills · %d' % len(bars))
    elif t == 'imgzoom':
        path = QPainterPath(); path.addRoundedRect(r, rad, rad); p.save(); p.setClipPath(path)
        pm = pixmap_for(site, o.get('src')) if o.get('src') else None
        if pm and not pm.isNull():
            pw_, ph_ = pm.width(), pm.height()
            if o.get('fit', 'cover') == 'contain':
                sc = min(w / pw_, h / ph_); tw, th = pw_ * sc, ph_ * sc
                p.fillRect(r, QColor('#f3f6f8')); p.drawPixmap(QRectF((w - tw) / 2, (h - th) / 2, tw, th), pm, QRectF(0, 0, pw_, ph_))
            else:
                sc = max(w / pw_, h / ph_); sw_, sh_ = w / sc, h / sc
                p.drawPixmap(r, pm, QRectF((pw_ - sw_) / 2, (ph_ - sh_) / 2, sw_, sh_))
        else:
            p.fillRect(r, QColor('#dde2e5')); p.setPen(QPen(QColor('#b5bdc2'), 1))
            p.drawLine(r.topLeft(), r.bottomRight()); p.drawLine(r.topRight(), r.bottomLeft())
            if edit:
                f = QFont(); f.setPixelSize(13); p.setFont(f); p.setPen(QColor('#4b555b'))
                p.drawText(QRectF(0, h / 2 - 14, w, 28), Qt.AlignCenter, 'Double-click to add a picture')
        # a loupe ring hint
        p.setPen(QPen(QColor(255, 255, 255, 220), 2)); p.setBrush(QColor(0, 0, 0, 30))
        lp = min(w, h) * 0.22; p.drawEllipse(QPointF(w * 0.62, h * 0.42), lp, lp)
        p.restore()
        if o.get('strokeW', 0) > 0:
            p.setPen(obj_pen(o)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, rad, rad)
        if edit:
            _badge(p, w, '🔍 %s zoom' % o.get('mode', 'lens'))
    elif t == 'spin360':
        frames = [k for k in (o.get('frames') or []) if k in site.get('assets', {})]
        p.fillRect(r, QColor(o.get('fill', '#f3f6f8')))
        pm = pixmap_for(site, frames[0]) if frames else None
        p.save(); path = QPainterPath(); path.addRoundedRect(r, rad, rad); p.setClipPath(path)
        if pm and not pm.isNull():
            pw_, ph_ = pm.width(), pm.height(); sc = min(w / pw_, h / ph_); tw, th = pw_ * sc, ph_ * sc
            p.drawPixmap(QRectF((w - tw) / 2, (h - th) / 2, tw, th), pm, QRectF(0, 0, pw_, ph_))
        p.restore()
        p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 140))
        br = QRectF(w / 2 - 58, h - 30, 116, 22); p.drawRoundedRect(br, 11, 11)
        f = QFont(); f.setPixelSize(12); p.setFont(f); p.setPen(QColor('#ffffff'))
        p.drawText(br, Qt.AlignCenter, '↺ drag to rotate' if frames else 'add frames')
        if edit:
            _badge(p, w, '360° · %d' % len(frames))
    elif t == 'bgvideo':
        p.save(); path = QPainterPath(); path.addRoundedRect(r, rad, rad); p.setClipPath(path)
        pm = pixmap_for(site, o.get('poster')) if o.get('poster') else None
        if pm and not pm.isNull():
            pw_, ph_ = pm.width(), pm.height(); sc = max(w / pw_, h / ph_); sw_, sh_ = w / sc, h / sc
            p.drawPixmap(r, pm, QRectF((pw_ - sw_) / 2, (ph_ - sh_) / 2, sw_, sh_))
        else:
            p.fillRect(r, QColor('#1b2227'))
        ov = max(0, min(100, int(o.get('overlay', 40))))
        if ov: p.fillRect(r, QColor(QColor(o.get('tint', '#000000')).red(), QColor(o.get('tint', '#000000')).green(),
                                    QColor(o.get('tint', '#000000')).blue(), int(ov * 255 / 100)))
        ink = QColor(o.get('ink', '#ffffff')); ty = h / 2 - 24
        if o.get('heading'):
            f = QFont(o.get('font', 'Noto Sans')); f.setPixelSize(max(16, int(h * 0.1))); f.setBold(True); p.setFont(f)
            p.setPen(ink); p.drawText(QRectF(20, ty, w - 40, h * 0.3), Qt.AlignCenter | Qt.TextWordWrap, o['heading']); ty += h * 0.18
        if o.get('caption'):
            f = QFont(o.get('font', 'Noto Sans')); f.setPixelSize(max(11, int(h * 0.05))); p.setFont(f)
            p.setPen(ink); p.drawText(QRectF(20, ty, w - 40, h * 0.16), Qt.AlignCenter | Qt.TextWordWrap, o['caption'])
        # a play glyph so it reads as video
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 60))
        p.drawEllipse(QPointF(w / 2, h - 40), 16, 16); p.setBrush(QColor('#ffffff'))
        p.drawPolygon(QPolygonF([QPointF(w / 2 - 5, h - 48), QPointF(w / 2 - 5, h - 32), QPointF(w / 2 + 8, h - 40)]))
        p.restore()
        if o.get('strokeW', 0) > 0:
            p.setPen(obj_pen(o)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, rad, rad)
        if edit:
            _badge(p, w, '▶ bg video')
    elif t == 'popupform':
        box()
        f = qfont(dict(o, bold=o.get('bold', True))); p.setFont(f); p.setPen(QColor(o.get('color', '#ffffff')))
        p.drawText(r, Qt.AlignCenter, o.get('label') or 'Contact us')
        if edit:
            _badge(p, w, '◳ popup form')
    elif t == 'backtotop':
        acc = QColor(o.get('accent', '#2a7d6b'))
        p.setPen(Qt.NoPen); p.setBrush(acc); p.drawEllipse(r.adjusted(1, 1, -1, -1))
        p.setPen(QColor(o.get('ink', '#ffffff')))
        lbl = o.get('label') or '↑'; f = QFont(o.get('font', 'Noto Sans')); f.setPixelSize(max(14, int(h * 0.42))); f.setBold(True); p.setFont(f)
        p.drawText(r, Qt.AlignCenter, lbl)
    elif t == 'pageflip':
        # A flip-book preview: a bound spread (one or two pages) centred on a dark mat,
        # with a spine line down the middle and a corner-curl hint.
        pages = [k for k in (o.get('pages') or []) if k in site.get('assets', {})]
        double = o.get('spread', 'double') == 'double'
        p.fillRect(r, QColor(o.get('fill', '#2b2b2b')))
        # the book area with a small margin inside the mat
        mx = max(8, w * 0.05); my = max(8, h * 0.08)
        book = QRectF(mx, my, w - 2 * mx, h - 2 * my)
        p.save(); path = QPainterPath(); path.addRoundedRect(book, 3, 3); p.setClipPath(path)
        def _draw_page(dst, key):
            pm = pixmap_for(site, key) if key else None
            p.fillRect(dst, QColor('#ffffff'))
            if pm and not pm.isNull():
                pw_, ph_ = pm.width(), pm.height()
                if o.get('fit', 'contain') == 'cover':
                    sc = max(dst.width() / pw_, dst.height() / ph_); sw_, sh_ = dst.width() / sc, dst.height() / sc
                    p.drawPixmap(dst, pm, QRectF((pw_ - sw_) / 2, (ph_ - sh_) / 2, sw_, sh_))
                else:
                    sc = min(dst.width() / pw_, dst.height() / ph_); tw, th = pw_ * sc, ph_ * sc
                    p.drawPixmap(QRectF(dst.x() + (dst.width() - tw) / 2, dst.y() + (dst.height() - th) / 2, tw, th),
                                 pm, QRectF(0, 0, pw_, ph_))
        if double:
            half = book.width() / 2
            _draw_page(QRectF(book.x(), book.y(), half, book.height()), pages[0] if pages else None)
            _draw_page(QRectF(book.x() + half, book.y(), half, book.height()), pages[1] if len(pages) > 1 else None)
            # spine shading
            grad = QColor(0, 0, 0, 60)
            p.fillRect(QRectF(book.center().x() - 8, book.y(), 16, book.height()), grad)
            p.setPen(QPen(QColor(0, 0, 0, 110), 1)); p.drawLine(QPointF(book.center().x(), book.y()), QPointF(book.center().x(), book.bottom()))
        else:
            _draw_page(book, pages[0] if pages else None)
        # corner curl hint (bottom-right)
        cs = min(book.width(), book.height()) * 0.18
        p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 40))
        p.drawPolygon(QPolygonF([QPointF(book.right() - cs, book.bottom()), QPointF(book.right(), book.bottom()),
                                 QPointF(book.right(), book.bottom() - cs)]))
        p.restore()
        if not pages and edit:
            f = QFont(); f.setPixelSize(13); p.setFont(f); p.setPen(QColor('#dfe4e7'))
            p.drawText(r, Qt.AlignCenter, 'Double-click to add pages')
        if o.get('strokeW', 0) > 0:
            rad = o.get('radius', 4); p.setPen(obj_pen(o)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, rad, rad)
        if edit:
            _badge(p, w, '📖 page flip · %d' % len(pages))
    elif t == 'beforeafter':
        # Two images stacked; the divider sits at `start` %. We draw the 'after' image full,
        # then clip the 'before' image to the divider's side, plus a handle on the seam.
        p.save(); path = QPainterPath(); path.addRoundedRect(r, rad, rad); p.setClipPath(path)
        p.fillRect(r, QColor(o.get('fill', '#1b2227')))
        cover = o.get('fit', 'cover') == 'cover'
        def _fit(dst, key):
            pm = pixmap_for(site, key) if key else None
            if not pm or pm.isNull(): return
            pw_, ph_ = pm.width(), pm.height()
            if cover:
                sc = max(dst.width() / pw_, dst.height() / ph_); sw_, sh_ = dst.width() / sc, dst.height() / sc
                p.drawPixmap(dst, pm, QRectF((pw_ - sw_) / 2, (ph_ - sh_) / 2, sw_, sh_))
            else:
                sc = min(dst.width() / pw_, dst.height() / ph_); tw, th = pw_ * sc, ph_ * sc
                p.drawPixmap(QRectF(dst.x() + (dst.width() - tw) / 2, dst.y() + (dst.height() - th) / 2, tw, th),
                             pm, QRectF(0, 0, pw_, ph_))
        vertical = o.get('orient', 'horizontal') == 'vertical'
        pos = max(0, min(100, int(o.get('start', 50)))) / 100.0
        _fit(r, o.get('after'))
        p.save()
        clip = QRectF(0, 0, w * pos, h) if not vertical else QRectF(0, 0, w, h * pos)
        p.setClipRect(clip); _fit(r, o.get('before')); p.restore()
        # divider line + handle
        acc = QColor(o.get('accent', '#ffffff')); p.setPen(QPen(acc, 2))
        if not vertical:
            dx = w * pos; p.drawLine(QPointF(dx, 0), QPointF(dx, h))
            p.setBrush(acc); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(dx, h / 2), 13, 13)
        else:
            dy = h * pos; p.drawLine(QPointF(0, dy), QPointF(w, dy))
            p.setBrush(acc); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(w / 2, dy), 13, 13)
        if o.get('labels', True):
            f = QFont('Arial'); f.setPixelSize(12); f.setBold(True); p.setFont(f)
            for txt, rect in ((o.get('beforelabel', 'Before'), QRectF(8, 8, w / 2 - 12, 20)),
                              (o.get('afterlabel', 'After'), QRectF(w / 2 + 4, 8, w / 2 - 12, 20))):
                tw = QFontMetrics(f).horizontalAdvance(txt) + 14
                br = QRectF(rect.x() if txt == o.get('beforelabel', 'Before') else rect.right() - tw, rect.y(), tw, 20)
                p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 150)); p.drawRoundedRect(br, 4, 4)
                p.setPen(QColor('#ffffff')); p.drawText(br, Qt.AlignCenter, txt)
        if not (o.get('before') or o.get('after')) and edit:
            f = QFont(); f.setPixelSize(13); p.setFont(f); p.setPen(QColor('#dfe4e7'))
            p.drawText(r, Qt.AlignCenter, 'Double-click to add before / after images')
        p.restore()
        if o.get('strokeW', 0) > 0:
            p.setPen(obj_pen(o)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, rad, rad)
        if edit:
            _badge(p, w, '◨ before / after')
    elif t == 'lbgallery':
        # A thumbnail grid preview.
        if o.get('fill'): p.fillRect(r, QColor(o['fill']))
        keys = [k for k in (o.get('images') or []) if k in site.get('assets', {})]
        cols = max(1, int(o.get('cols', 3))); gap = int(o.get('gap', 8))
        cover = o.get('fit', 'cover') == 'cover'
        cw = (w - gap * (cols - 1)) / cols if cols else w
        rows = max(1, (len(keys) + cols - 1) // cols) if keys else 1
        ch = cw * 0.72
        x = y = 0.0; cnt = 0
        for k in keys:
            if y + ch > h + ch: break
            cell = QRectF((cnt % cols) * (cw + gap), (cnt // cols) * (ch + gap), cw, ch)
            if cell.top() > h: break
            p.save(); cp = QPainterPath(); cp.addRoundedRect(cell, 3, 3); p.setClipPath(cp)
            p.fillRect(cell, QColor('#dde2e5'))
            pm = pixmap_for(site, k)
            if pm and not pm.isNull():
                pw_, ph_ = pm.width(), pm.height()
                if cover:
                    sc = max(cell.width() / pw_, cell.height() / ph_); sw_, sh_ = cell.width() / sc, cell.height() / sc
                    p.drawPixmap(cell, pm, QRectF((pw_ - sw_) / 2, (ph_ - sh_) / 2, sw_, sh_))
                else:
                    sc = min(cell.width() / pw_, cell.height() / ph_); tw, th = pw_ * sc, ph_ * sc
                    p.drawPixmap(QRectF(cell.x() + (cell.width() - tw) / 2, cell.y() + (cell.height() - th) / 2, tw, th), pm, QRectF(0, 0, pw_, ph_))
            p.restore(); cnt += 1
        if not keys and edit:
            f = QFont(); f.setPixelSize(13); p.setFont(f); p.setPen(QColor('#6b767c'))
            p.drawText(r, Qt.AlignCenter, 'Double-click to add gallery images')
        if o.get('strokeW', 0) > 0:
            p.setPen(obj_pen(o)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, rad, rad)
        if edit:
            _badge(p, w, '🔍 gallery · %d' % len(keys))
    elif t == 'tabs':
        tabs = o.get('tabs') or []; acc = QColor(o.get('accent', '#2a7d6b'))
        active = max(0, min(len(tabs) - 1, int(o.get('active', 0)))) if tabs else 0
        side = o.get('orient', 'top') == 'side'
        f = qfont(o); fb = QFont(f); fb.setBold(True); p.setFont(fb); fm = QFontMetrics(fb)
        if o.get('fill'): p.fillRect(r, QColor(o['fill']))
        if side:
            tabw = min(w * 0.34, 160); ty = 0.0
            for i, tb in enumerate(tabs):
                th_ = fm.height() + 18
                tr = QRectF(0, ty, tabw, th_)
                p.setPen(Qt.NoPen); p.setBrush(acc if i == active else QColor(o.get('cardbg', '#ffffff')))
                p.drawRect(tr)
                p.setPen(QColor('#ffffff') if i == active else QColor(o.get('color', '#2b2b2b')))
                p.drawText(tr.adjusted(12, 0, -6, 0), Qt.AlignVCenter | Qt.AlignLeft,
                           fm.elidedText(tb.get('title', ''), Qt.ElideRight, int(tabw - 18)))
                ty += th_
            panel = QRectF(tabw, 0, w - tabw, h)
            p.setPen(QPen(QColor(o.get('stroke', '#d4dade')), 1)); p.setBrush(QColor(o.get('cardbg', '#ffffff'))); p.drawRect(panel)
            if tabs:
                p.setFont(f); p.setPen(QColor(o.get('color', '#2b2b2b')))
                body = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', tabs[active].get('body', ''))).strip()
                p.drawText(panel.adjusted(14, 12, -14, -12), Qt.TextWordWrap | Qt.AlignTop, body)
        else:
            barh = fm.height() + 16; tx = 0.0
            for i, tb in enumerate(tabs):
                tw = fm.horizontalAdvance(tb.get('title', 'Tab')) + 28
                tr = QRectF(tx, 0, tw, barh)
                p.setPen(Qt.NoPen); p.setBrush(acc if i == active else QColor(o.get('cardbg', '#ffffff')))
                p.drawRoundedRect(QRectF(tr.x(), tr.y(), tr.width(), tr.height() + 6), 6, 6)
                p.setPen(QColor('#ffffff') if i == active else QColor(o.get('color', '#2b2b2b')))
                p.drawText(tr, Qt.AlignCenter, tb.get('title', 'Tab'))
                tx += tw + 4
            panel = QRectF(0, barh, w, h - barh)
            p.setPen(QPen(QColor(o.get('stroke', '#d4dade')), 1)); p.setBrush(QColor(o.get('cardbg', '#ffffff'))); p.drawRect(panel)
            if tabs:
                p.setFont(f); p.setPen(QColor(o.get('color', '#2b2b2b')))
                body = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', tabs[active].get('body', ''))).strip()
                p.drawText(panel.adjusted(14, 12, -14, -12), Qt.TextWordWrap | Qt.AlignTop, body)
        if edit:
            _badge(p, w, '▭ tabs · %d' % len(tabs))
    elif t == 'ticker':
        items = o.get('items') or []
        p.save(); path = QPainterPath(); path.addRoundedRect(r, rad, rad); p.setClipPath(path)
        p.fillRect(r, QColor(o.get('fill', '#1b2227')))
        acc = QColor(o.get('accent', '#2a7d6b')); f = qfont(o); p.setFont(f); fm = QFontMetrics(f)
        x0 = 0.0
        if (o.get('label') or '').strip():
            lbl = o['label']; lw = fm.horizontalAdvance(lbl) + 24
            p.setPen(Qt.NoPen); p.setBrush(acc); p.drawRect(QRectF(0, 0, lw, h))
            p.setPen(QColor('#ffffff')); fbL = QFont(f); fbL.setBold(True); p.setFont(fbL)
            p.drawText(QRectF(0, 0, lw, h), Qt.AlignCenter, lbl); p.setFont(f); x0 = lw
        p.setPen(QColor(o.get('color', '#ffffff')))
        tx = x0 + 14
        for it in items:
            txt = '•  ' + (it.get('text', '') if isinstance(it, dict) else str(it))
            tw = fm.horizontalAdvance(txt) + 20
            p.drawText(QRectF(tx, 0, tw, h), Qt.AlignVCenter | Qt.AlignLeft, txt)
            tx += tw
            if tx > w: break
        p.restore()
        if o.get('strokeW', 0) > 0:
            p.setPen(obj_pen(o)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, rad, rad)
        if edit:
            _badge(p, w, '≋ ticker · %d' % len(items))
    elif t == 'videoplayer':
        p.save(); path = QPainterPath(); path.addRoundedRect(r, rad, rad); p.setClipPath(path)
        pm = pixmap_for(site, o.get('poster')) if o.get('poster') else None
        if pm and not pm.isNull():
            pw_, ph_ = pm.width(), pm.height(); sc = max(w / pw_, h / ph_); sw_, sh_ = w / sc, h / sc
            p.drawPixmap(r, pm, QRectF((pw_ - sw_) / 2, (ph_ - sh_) / 2, sw_, sh_))
        else:
            p.fillRect(r, QColor(o.get('fill', '#000000')))
        # central play glyph
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 220))
        pr = min(w, h) * 0.17; p.drawEllipse(QPointF(w / 2, h / 2), pr, pr)
        p.setBrush(QColor(0, 0, 0, 180))
        p.drawPolygon(QPolygonF([QPointF(w / 2 - pr * 0.3, h / 2 - pr * 0.45), QPointF(w / 2 - pr * 0.3, h / 2 + pr * 0.45),
                                 QPointF(w / 2 + pr * 0.5, h / 2)]))
        has = bool((o.get('src') and o['src'] in site.get('assets', {})) or (o.get('url') or '').strip())
        if not has and edit:
            p.setPen(QColor('#cfd6da')); f = QFont(); f.setPixelSize(12); p.setFont(f)
            p.drawText(QRectF(0, h - 28, w, 20), Qt.AlignCenter, 'Double-click to choose a video')
        p.restore()
        if o.get('strokeW', 0) > 0:
            p.setPen(obj_pen(o)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, rad, rad)
        if edit:
            _badge(p, w, '▶ video')
    elif t == 'portfolio':
        if o.get('fill'): p.fillRect(r, QColor(o['fill']))
        items = o.get('items') or []; acc = QColor(o.get('accent', '#2a7d6b'))
        cats = []
        for it in items:
            c = (it.get('cat') or '').strip()
            if c and c not in cats: cats.append(c)
        f = qfont(o); fb = QFont(f); fb.setBold(True); p.setFont(fb); fm = QFontMetrics(fb)
        # filter bar
        bx = 0.0; barh = fm.height() + 12
        for i, lab in enumerate([o.get('alllabel', 'All')] + cats):
            bw = fm.horizontalAdvance(lab) + 22
            if bx + bw > w: break
            br = QRectF(bx, 0, bw, barh - 4)
            p.setPen(Qt.NoPen); p.setBrush(acc if i == 0 else QColor('#eef1f4'))
            p.drawRoundedRect(br, (barh - 4) / 2, (barh - 4) / 2)
            p.setPen(QColor('#ffffff') if i == 0 else QColor(o.get('color', '#2b2b2b')))
            p.drawText(br, Qt.AlignCenter, lab); bx += bw + 6
        # grid
        cols = max(1, int(o.get('cols', 3))); gap = int(o.get('gap', 10)); cover = o.get('fit', 'cover') == 'cover'
        gy = barh + 6; cw = (w - gap * (cols - 1)) / cols if cols else w; ch = cw * 0.72
        keys = [it for it in items if it.get('image') in site.get('assets', {})]
        for n, it in enumerate(keys):
            cell = QRectF((n % cols) * (cw + gap), gy + (n // cols) * (ch + gap), cw, ch)
            if cell.top() > h: break
            p.save(); cp = QPainterPath(); cp.addRoundedRect(cell, 4, 4); p.setClipPath(cp)
            p.fillRect(cell, QColor('#dde2e5'))
            pm = pixmap_for(site, it.get('image'))
            if pm and not pm.isNull():
                pw_, ph_ = pm.width(), pm.height()
                if cover:
                    sc = max(cell.width() / pw_, cell.height() / ph_); sw_, sh_ = cell.width() / sc, cell.height() / sc
                    p.drawPixmap(cell, pm, QRectF((pw_ - sw_) / 2, (ph_ - sh_) / 2, sw_, sh_))
                else:
                    sc = min(cell.width() / pw_, cell.height() / ph_); tw, th = pw_ * sc, ph_ * sc
                    p.drawPixmap(QRectF(cell.x() + (cell.width() - tw) / 2, cell.y() + (cell.height() - th) / 2, tw, th), pm, QRectF(0, 0, pw_, ph_))
            p.restore()
        if not items and edit:
            ff = QFont(); ff.setPixelSize(13); p.setFont(ff); p.setPen(QColor('#6b767c'))
            p.drawText(QRectF(0, barh, w, h - barh), Qt.AlignCenter, 'Double-click to add portfolio items')
        if o.get('strokeW', 0) > 0:
            p.setPen(obj_pen(o)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, rad, rad)
        if edit:
            _badge(p, w, '▦ portfolio · %d' % len(items))
    elif t == 'hitcounter':
        # Visitor/hit counter — canvas shows a styled placeholder figure (1234).
        p.setPen(Qt.NoPen)
        if o.get('fill'): p.setBrush(QColor(o['fill'])); p.drawRoundedRect(r, rad, rad)
        if o.get('strokeW', 0) > 0:
            p.setPen(obj_pen(o)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, rad, rad)
        f = qfont(o); f.setBold(bool(o.get('bold', True))); p.setFont(f)
        n = '1234'
        d = int(o.get('digits', 0) or 0)
        if d > 0: n = n.rjust(d, '0')
        txt = (o.get('label') or 'Visitors: {n}').replace('{n}', n)
        p.setPen(QColor(o.get('color', '#2b2b2b')))
        p.drawText(QRectF(8, 0, w - 16, h), Qt.AlignCenter, txt)
        if edit:
            mode = 'global' if o.get('mode') == 'service' else 'this browser'
            _badge(p, w, '👁 counter · %s' % mode)
    # Feather / bevel overlays — after the body, modifying the object's own edges.
    if o.get('feather') or o.get('bevel'):
        draw_object_fx_over(p, o, site, page, hide_text, edit)

def _q_align(a):
    return {'center': Qt.AlignHCenter, 'right': Qt.AlignRight, 'justify': Qt.AlignJustify}.get(a, Qt.AlignLeft)

def _badge(p, w, text):
    """Small top-left badge marking an interactive add-on on the editor canvas."""
    f = QFont(); f.setPixelSize(11); p.setFont(f); fm = QFontMetrics(f)
    bw = fm.horizontalAdvance(text) + 14; br = QRectF(6, 6, bw, 18)
    p.setPen(Qt.NoPen); p.setBrush(QColor(42, 125, 107, 220)); p.drawRoundedRect(br, 9, 9)
    p.setPen(QColor('#ffffff')); p.drawText(br, Qt.AlignCenter, text)

def placed(o, site, page_h):
    """A master object set to stay at the bottom of the page keeps its distance from the bottom edge."""
    if o.get('anchor') == 'bottom':
        return dict(o, y=o['y'] + (page_h - site['height']))
    return o

def page_objects(site, page):
    m = next((x for x in site['masters'] if x['id'] == page['master']), site['masters'][0])
    ph = page.get('height') or site['height']
    return [placed(o, site, ph) for o in m['objects']] + page['objects']

def render_page_image(site, page, width=240, crop=None):
    W, Hh = site['width'], page.get('height') or site['height']
    if crop: Hh = min(Hh, crop)
    sc = width / W
    img = QImage(int(width), int(Hh * sc), QImage.Format_ARGB32_Premultiplied)
    m = next((x for x in site['masters'] if x['id'] == page['master']), site['masters'][0])
    img.fill(QColor(page.get('bg') or m.get('bg') or site.get('bg') or '#ffffff'))
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform); p.scale(sc, sc)
    for o in page_objects(site, page):
        if o.get('hidden'): continue
        p.save(); p.translate(o['x'], o['y'])
        if o.get('rot'):
            p.translate(o['w'] / 2, o['h'] / 2); p.rotate(o['rot']); p.translate(-o['w'] / 2, -o['h'] / 2)
        p.setOpacity(o.get('opacity', 1)); paint_obj(p, o, site, page, edit=False); p.restore()
    p.end()
    return img

def render_page_to_image(site, page, out_w, out_h, src_rect=None, transparent=False, supersample=True):
    """Render a web page (or a sub-rectangle of it) to a QImage of exactly out_w × out_h px for the
    'Export As Picture' command. `src_rect` is a QRectF in page coordinates (px); None = whole page
    (site['width'] × the page's height). When `supersample` we render at 2× and smooth-scale down for
    crisp anti-aliased edges and text. `transparent` keeps an alpha channel (no page background painted);
    otherwise the page background (or white) is flattened in. Uses the shared paint_obj path so
    gradients/cutouts/effects all show — the same object loop as render_page_image."""
    out_w = max(1, int(round(out_w))); out_h = max(1, int(round(out_h)))
    ss = 2 if supersample else 1
    W, Hh = site['width'], page.get('height') or site['height']
    if src_rect is None: src_rect = QRectF(0, 0, W, Hh)
    rw = max(1e-6, src_rect.width()); rh = max(1e-6, src_rect.height())
    iw, ih = out_w * ss, out_h * ss
    img = QImage(iw, ih, QImage.Format_ARGB32_Premultiplied)
    if transparent:
        img.fill(Qt.transparent)
    else:
        m = next((x for x in site['masters'] if x['id'] == page['master']), site['masters'][0])
        img.fill(QColor(page.get('bg') or m.get('bg') or site.get('bg') or '#ffffff'))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform); p.setRenderHint(QPainter.TextAntialiasing)
    # map the chosen source rectangle onto the full image (independent x/y scale handles odd aspects)
    p.scale(iw / rw, ih / rh); p.translate(-src_rect.x(), -src_rect.y())
    for o in page_objects(site, page):
        if o.get('hidden'): continue
        p.save(); p.translate(o['x'], o['y'])
        if o.get('rot'):
            p.translate(o['w'] / 2, o['h'] / 2); p.rotate(o['rot']); p.translate(-o['w'] / 2, -o['h'] / 2)
        p.setOpacity(o.get('opacity', 1)); paint_obj(p, o, site, page, edit=False); p.restore()
    p.end()
    if ss != 1:
        img = img.scaled(out_w, out_h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return img

# ----------------------------------------------------------------------------
# Publishing to HTML
# ----------------------------------------------------------------------------

GOOGLE = {'Noto Sans', 'Noto Serif', 'Lora', 'Work Sans', 'Playfair Display', 'Montserrat', 'Merriweather',
          'Source Sans 3', 'Open Sans', 'Roboto', 'Lato', 'Raleway', 'Oswald', 'PT Serif', 'PT Sans'}

def css_font(f):
    lf = f.lower()
    fb = 'Georgia, serif' if any(k in lf for k in ('serif', 'lora', 'playfair', 'merriweather', 'georgia', 'times')) and 'sans' not in lf \
        else 'monospace' if ('mono' in lf or 'courier' in lf) else 'Arial, sans-serif'
    return f"'{f}', {fb}"

PUBLISH_CSS = """*{box-sizing:border-box}
html{color-scheme:only light}
body{margin:0;padding:0}
.obj-row{display:contents}
.pf-page{position:relative;margin:0 auto;overflow:hidden;font-family:Arial,sans-serif;color:#222;font-size:16px}
.obj{position:absolute;margin:0;display:block}
a.obj{color:inherit;text-decoration:none}
.obj-text{overflow-wrap:break-word}
.obj-artistic,.obj-button{overflow:hidden;overflow-wrap:break-word}
.obj p{margin:0}
.obj-text p{margin:0 0 calc(var(--pg,.6)*1em)}
.obj-text p:last-child{margin-bottom:0}
/* Paragraph studio: space before/after, first-line and block indent (unset = 0, no change). */
.obj-text p,.obj-text li{margin-top:var(--p-sb,0);padding-left:var(--p-pl,0);text-indent:var(--p-ti,0)}
.obj-text p{margin-bottom:calc(var(--pg,.6)*1em + var(--p-sa,0px))}
.obj-artistic{white-space:nowrap}
.obj-button{display:flex;flex-direction:column;justify-content:center}
.obj-picture img{width:100%;height:100%;display:block}
/* Rollover image — a second picture that fades in on hover/focus (self-contained, no JS). */
.obj-picture.has-rollover{position:absolute}
.obj-picture.has-rollover>img{position:absolute;inset:0}
.obj-picture.has-rollover>img.roll{opacity:0;transition:opacity .25s ease}
.obj-picture.has-rollover:hover>img.roll,.obj-picture.has-rollover:focus-within>img.roll{opacity:1}
/* Pop-up rollover — a small caption / image panel shown while the picture is hovered or focused. */
.obj-picture.has-popup{overflow:visible}
.obj-picture .pic-pop{position:absolute;left:50%;bottom:100%;transform:translate(-50%,-6px);min-width:120px;max-width:260px;
background:#1f2a30;color:#fff;border-radius:8px;padding:8px 11px;box-shadow:0 8px 24px rgba(0,0,0,.28);
font:14px/1.4 Arial,sans-serif;text-align:center;opacity:0;visibility:hidden;transition:opacity .18s ease;z-index:200;pointer-events:none}
.obj-picture .pic-pop img{width:100%;height:auto;display:block;border-radius:4px;margin-bottom:6px}
.obj-picture .pic-pop span{display:block}
.obj-picture .pic-pop::after{content:"";position:absolute;top:100%;left:50%;transform:translateX(-50%);border:7px solid transparent;border-top-color:#1f2a30}
.obj-picture.has-popup:hover .pic-pop,.obj-picture.has-popup:focus-within .pic-pop{opacity:1;visibility:visible}
.obj-nav{display:flex;flex-wrap:wrap;gap:6px;align-items:center;align-content:center;z-index:50}
.obj-nav.v{flex-direction:column;flex-wrap:nowrap;align-items:stretch}
.obj-nav .nav-links{list-style:none;margin:0;padding:0}
.obj-nav .nv{position:relative;list-style:none}
.obj-nav a{display:block;text-decoration:none;color:inherit;padding:8px var(--nvpad,14px);white-space:nowrap;text-align:center;line-height:1.2}
.obj-nav .nv.has-sub>a::after{content:"\\25BE";margin-left:.4em;font-size:.8em;opacity:.7}
.obj-nav .sub{list-style:none;margin:0;display:none;position:absolute;top:100%;left:0;min-width:100%;background:#fff;box-shadow:0 6px 18px rgba(0,0,0,.15);border-radius:6px;padding:4px;z-index:60}
.obj-nav .sub li{list-style:none}
.obj-nav .sub a{color:#222;text-align:left;border-radius:4px}
.obj-nav .sub a:hover,.obj-nav .sub a:focus{background:rgba(0,0,0,.06)}
/* Open the drop-down on hover AND on keyboard focus (so Tab reaches the sub-pages). */
.obj-nav .nv:hover>.sub,.obj-nav .nv:focus-within>.sub{display:block}
.nav-pills a.on{background:var(--na);color:var(--nai);border-radius:999px}
.nav-underline a.on{box-shadow:inset 0 -2px 0 var(--na)}
.nav-tabs>.nv>a{background:rgba(0,0,0,.06);border-radius:6px}
.nav-tabs>.nv>a.on{background:var(--na);color:var(--nai)}
/* Hamburger scaffolding — inert on desktop: the items lay out via display:contents
   exactly as before, and the burger/checkbox/backdrop are hidden. The @media block
   in a responsive publish switches this into a slide-in sidebar. */
.obj-nav .nav-toggle{display:none}
.obj-nav .nav-links{display:contents}
.obj-nav .nav-burger{display:none;flex-direction:column;justify-content:center;gap:5px;width:44px;height:44px;padding:9px;cursor:pointer;box-sizing:border-box}
.obj-nav .nav-burger .b{display:block;width:100%;height:3px;border-radius:2px;background:currentColor}
.obj-nav .nav-backdrop{display:none}
.nav-plain a.on{color:var(--na)}
/* News Feed — a scrollable list of story cards, rendered inline at publish */
.obj-newsfeed{overflow:hidden}
.nf-scroll{display:flex;flex-direction:column;gap:12px;height:100%;overflow-y:auto;overflow-x:hidden;padding:2px;-webkit-overflow-scrolling:touch}
.nf-card{display:flex;flex:0 0 auto;align-items:stretch;background:var(--nfbg,#fff);border:1px solid rgba(0,0,0,.1);border-radius:10px;overflow:hidden;text-decoration:none;color:var(--nfink,#1f2a30);box-shadow:0 1px 3px rgba(0,0,0,.08);transition:box-shadow .15s ease,transform .15s ease}
.nf-card:hover{box-shadow:0 5px 16px rgba(0,0,0,.17);transform:translateY(-1px)}
.nf-thumb{flex:0 0 104px;align-self:stretch;min-height:88px;background-size:cover;background-position:center;background-color:#e7edf0}
.nf-body{display:block;padding:12px 15px;min-width:0}
.nf-title{display:block;font-weight:700;font-size:1.03em;line-height:1.25;color:var(--nfacc,#2a7d6b);margin-bottom:3px}
.nf-date{display:block;font-size:.78em;opacity:.6;margin-bottom:6px}
.nf-excerpt{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;font-size:.9em;line-height:1.42;opacity:.92}
.nf-empty{display:block;padding:22px;text-align:center;opacity:.6}
/* Slider / carousel — a translateX track of full-bleed slides with text + a CTA button. */
.obj-slider{overflow:hidden;position:absolute}
.obj-slider .sl-track{display:flex;width:100%;height:100%;transition:transform .5s ease}
.obj-slider .sl-cell{position:relative;flex:0 0 100%;width:100%;height:100%;overflow:hidden}
.obj-slider .sl-img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}
.obj-slider .sl-blank{background:#c6ccd1}
.obj-slider .sl-cell::before{content:"";position:absolute;inset:0;background:rgba(0,0,0,var(--slov,.4))}
.obj-slider .sl-cap{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;
text-align:center;gap:.5em;padding:6% 8%;color:var(--slink,#fff);font-family:var(--slfont,Arial,sans-serif);z-index:2}
.obj-slider .sl-h{font-size:clamp(20px,4vw,42px);font-weight:800;line-height:1.1;text-shadow:0 2px 12px rgba(0,0,0,.45)}
.obj-slider .sl-c{font-size:clamp(13px,2vw,19px);max-width:36em;text-shadow:0 1px 8px rgba(0,0,0,.5)}
.obj-slider .sl-btn{display:inline-block;margin-top:.4em;background:var(--slacc,#2a7d6b);color:#fff;text-decoration:none;
font-weight:700;padding:.6em 1.4em;border-radius:7px;box-shadow:0 4px 14px rgba(0,0,0,.25)}
.obj-slider .sl-btn:hover{filter:brightness(1.07)}
.obj-slider .sl-nav{position:absolute;top:50%;transform:translateY(-50%);z-index:3;width:42px;height:42px;border:0;border-radius:50%;
background:rgba(0,0,0,.4);color:#fff;font-size:26px;line-height:1;cursor:pointer;display:flex;align-items:center;justify-content:center}
.obj-slider .sl-nav:hover{background:rgba(0,0,0,.62)}
.obj-slider .sl-prev{left:12px}.obj-slider .sl-next{right:12px}
.obj-slider .sl-dots{position:absolute;left:0;right:0;bottom:12px;z-index:3;display:flex;gap:9px;justify-content:center}
.obj-slider .sl-dot{width:9px;height:9px;padding:0;border:0;border-radius:50%;background:rgba(255,255,255,.5);cursor:pointer;transition:background .2s}
.obj-slider .sl-dot.on{background:#fff}
/* Full-width slider: break out of the fixed canvas to span the browser viewport. */
.obj-slider.sl-full{left:50%!important;width:100vw!important;margin-left:-50vw;max-width:none!important}
/* Blind / venetian (cross-fade) transition: cells stack and fade in place, no track slide. */
.obj-slider.sl-fade .sl-track{display:block;transition:none}
.obj-slider.sl-fade .sl-cell{position:absolute;inset:0;opacity:0;transition:opacity .6s ease}
.obj-slider.sl-fade .sl-cell:first-child,.obj-slider.sl-fade .sl-cell.sl-on{opacity:1}
/* --- Text rotator — a headline cycling through phrases (v1.18) --- */
.obj-rotator{overflow:hidden}
.obj-rotator .rt-line{display:inline-block}
.obj-rotator .rt-word{display:inline-block;color:var(--rtacc,#2a7d6b);transition:opacity .25s ease,transform .25s ease}
.obj-rotator .rt-word.rt-out{opacity:0}
.obj-rotator .rt-word.rt-slide.rt-out{transform:translateY(-.5em)}
@media(prefers-reduced-motion:reduce){.obj-rotator .rt-word{transition:none}}
/* --- Accordion (FAQs) --- */
.obj-accordion{display:block;padding:0}
.obj-accordion .ac-item{background:var(--accard,#fff);border:1px solid rgba(0,0,0,.1);border-radius:8px;margin:0 0 10px;overflow:hidden}
.obj-accordion .ac-q{display:flex;width:100%;justify-content:space-between;align-items:center;gap:10px;text-align:left;font:inherit;font-weight:700;color:inherit;background:transparent;border:0;cursor:pointer;padding:13px 16px}
.obj-accordion .ac-q:hover{color:var(--acacc,#2a7d6b)}
.obj-accordion .ac-ic{flex:none;width:1.2em;height:1.2em;line-height:1.1;text-align:center;font-weight:700;color:var(--acacc,#2a7d6b);transition:transform .2s ease}
.obj-accordion .ac-q[aria-expanded="true"] .ac-ic{transform:rotate(45deg)}
.obj-accordion .ac-a{padding:0 16px}
.obj-accordion .ac-ap{padding:0 0 14px;font-weight:400}
.obj-accordion .ac-ap p{margin:0 0 .5em}
/* --- Animated skills chart --- */
.obj-skills{overflow:hidden}
.obj-skills .sk-top{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:5px;font-weight:600}
.obj-skills .sk-pct{opacity:.7;font-size:.9em}
.obj-skills .sk-track{height:var(--skh,18px);background:var(--sktrack,#e4e9ec);border-radius:999px;overflow:hidden}
.obj-skills .sk-fill{height:100%;background:var(--skacc,#2a7d6b);border-radius:999px;transition:width 1.1s cubic-bezier(.22,.61,.36,1)}
@media(prefers-reduced-motion:reduce){.obj-skills .sk-fill{transition:none}}
/* --- Image zoom (lens / zoom-on-hover) --- */
.obj-imgzoom{position:absolute}
.obj-imgzoom .iz-img{width:100%;height:100%;display:block;transition:transform .12s ease}
.obj-imgzoom.iz-zoom{cursor:zoom-in}
.obj-imgzoom .iz-lens{display:none;position:absolute;width:150px;height:150px;border-radius:50%;transform:translate(-50%,-50%);pointer-events:none;box-shadow:0 0 0 2px #fff,0 4px 16px rgba(0,0,0,.35);background-repeat:no-repeat;z-index:4}
.obj-imgzoom.iz-zoom .iz-lens{display:none!important}
/* --- 360° image viewer --- */
.obj-spin360{position:absolute;cursor:ew-resize;background:#f3f6f8;touch-action:none;user-select:none}
.obj-spin360 .sp-f{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;transition:opacity .05s linear;pointer-events:none}
.obj-spin360 .sp-hint{position:absolute;left:50%;bottom:8px;transform:translateX(-50%);background:rgba(0,0,0,.55);color:#fff;font:12px/1 Arial,sans-serif;padding:5px 10px;border-radius:999px;pointer-events:none}
/* --- Background video section --- */
.obj-bgvideo{position:absolute;overflow:hidden;font-family:var(--bvfont,Arial,sans-serif)}
.obj-bgvideo .bv-v{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}
.obj-bgvideo .bv-tint{position:absolute;inset:0;background:var(--bvtint,#000);opacity:var(--bvov,.4)}
.obj-bgvideo .bv-cap{position:absolute;inset:0;z-index:2;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:.5em;padding:6% 8%;color:var(--bvink,#fff)}
.obj-bgvideo .bv-h{font-size:clamp(22px,4vw,44px);font-weight:800;line-height:1.1;text-shadow:0 2px 12px rgba(0,0,0,.45)}
.obj-bgvideo .bv-c{font-size:clamp(14px,2vw,20px);max-width:38em;text-shadow:0 1px 8px rgba(0,0,0,.5)}
.obj-bgvideo .bv-btn{display:inline-block;margin-top:.4em;background:var(--bvacc,#2a7d6b);color:#fff;text-decoration:none;font-weight:700;padding:.6em 1.4em;border-radius:7px;box-shadow:0 4px 14px rgba(0,0,0,.25)}
.obj-bgvideo .bv-btn:hover{filter:brightness(1.07)}
/* --- Popup contact form --- */
.obj-popupform{display:flex}
.obj-popupform .pf-open{font:inherit;font-weight:700;cursor:pointer;border:0;width:100%;height:100%;border-radius:inherit;background:transparent;color:inherit}
.pf-overlay{position:fixed;inset:0;z-index:9998;display:none;align-items:center;justify-content:center;background:rgba(0,0,0,.55);padding:20px}
.pf-overlay.on{display:flex}
.pf-overlay .pf-panel{position:relative;background:#fff;color:#222;border-radius:12px;box-shadow:0 20px 60px rgba(0,0,0,.4);padding:26px 26px 22px;width:min(440px,100%);max-height:90vh;overflow-y:auto;font:16px/1.5 Arial,sans-serif}
.pf-overlay .pf-title{margin:0 0 14px;font-size:1.3em;color:var(--pfacc,#2a7d6b)}
.pf-overlay .pf-close{position:absolute;top:10px;right:14px;border:0;background:transparent;font-size:28px;line-height:1;cursor:pointer;color:#888}
.pf-overlay .pf-close:hover{color:#222}
.pf-overlay label{display:block;margin-bottom:4px}
.pf-overlay input,.pf-overlay textarea{display:block;width:100%;font:inherit;padding:9px 11px;margin:4px 0 12px;border:1px solid #c9d1d6;border-radius:6px}
.pf-overlay textarea{height:96px;resize:vertical}
.pf-overlay button[type=submit]{font:inherit;font-weight:700;padding:11px 24px;border:0;border-radius:6px;background:var(--pfacc,#2a7d6b);color:#fff;cursor:pointer}
/* --- Back to top floating button --- */
.obj-backtotop{position:static!important;width:0!important;height:0!important;overflow:visible;pointer-events:none}
.obj-backtotop .bt-btn{position:fixed;bottom:24px;z-index:900;width:52px;height:52px;border:0;border-radius:50%;background:var(--btacc,#2a7d6b);color:var(--btink,#fff);font-size:22px;font-weight:700;line-height:1;cursor:pointer;box-shadow:0 6px 20px rgba(0,0,0,.28);opacity:0;visibility:hidden;transform:translateY(12px);transition:opacity .25s ease,transform .25s ease;pointer-events:auto}
.obj-backtotop.bt-right .bt-btn{right:24px}
.obj-backtotop.bt-left .bt-btn{left:24px}
.obj-backtotop.bt-show .bt-btn{opacity:1;visibility:visible;transform:none}
@media(prefers-reduced-motion:reduce){.obj-backtotop .bt-btn{transition:none}}
/* --- Page Flip — a flip-book / page-turning viewer (own CSS 3D transforms) --- */
.obj-pageflip{position:absolute;overflow:hidden;background:var(--pffill,#2b2b2b);display:flex;flex-direction:column;align-items:center;justify-content:center}
.obj-pageflip .pf-book{position:relative;flex:1 1 auto;width:100%;display:flex;align-items:center;justify-content:center;min-height:0}
.obj-pageflip .pf-stage{position:relative;height:90%;perspective:2000px}
.obj-pageflip .pf-leaf{position:relative;height:100%;background:#fff;box-shadow:0 10px 30px rgba(0,0,0,.4);display:flex;overflow:hidden}
.obj-pageflip .pf-half{position:relative;height:100%;overflow:hidden;background:#fff}
.obj-pageflip.pf-double .pf-half{box-shadow:inset 0 0 18px -8px rgba(0,0,0,.5)}
.obj-pageflip .pf-half img{width:100%;height:100%;display:block;object-fit:var(--pffit,contain);background:#fff;-webkit-user-drag:none;user-select:none}
.obj-pageflip .pf-spine{position:absolute;top:0;bottom:0;left:50%;width:2px;transform:translateX(-1px);background:rgba(0,0,0,.35);z-index:3;pointer-events:none}
/* the turning leaf sits above and rotates in 3D around the spine */
.obj-pageflip .pf-turn{position:absolute;top:0;height:100%;transform-style:preserve-3d;transition:transform .6s ease;z-index:4;pointer-events:none}
.obj-pageflip .pf-turn.pf-instant{transition:none}
.obj-pageflip .pf-turn .pf-face{position:absolute;inset:0;overflow:hidden;background:#fff;backface-visibility:hidden;box-shadow:0 0 24px -6px rgba(0,0,0,.45)}
.obj-pageflip .pf-turn .pf-face img{width:100%;height:100%;object-fit:var(--pffit,contain);background:#fff}
.obj-pageflip .pf-turn .pf-back{transform:rotateY(180deg)}
.obj-pageflip .pf-nav{display:flex;gap:10px;align-items:center;justify-content:center;padding:8px 0 2px;flex:0 0 auto}
.obj-pageflip .pf-btn{font:inherit;cursor:pointer;border:0;border-radius:6px;background:var(--pfacc,#2a7d6b);color:#fff;font-weight:700;width:34px;height:30px;line-height:1;opacity:.95}
.obj-pageflip .pf-btn:hover{filter:brightness(1.08)}
.obj-pageflip .pf-btn:disabled{opacity:.35;cursor:default}
.obj-pageflip .pf-count{color:#dfe4e7;font:13px/1 Arial,sans-serif;min-width:4em;text-align:center}
.obj-pageflip .pf-empty{color:#dfe4e7;font:14px/1.4 Arial,sans-serif;text-align:center;padding:1em}
@media(prefers-reduced-motion:reduce){.obj-pageflip .pf-turn{transition:none}}
/* Before / after — two stacked images; a draggable divider clips the top image. */
.obj-beforeafter{position:absolute;overflow:hidden;touch-action:none;user-select:none}
.obj-beforeafter .ba-img{position:absolute;inset:0;width:100%;height:100%;object-fit:var(--bafit,cover);display:block;-webkit-user-drag:none}
.obj-beforeafter .ba-before-wrap{position:absolute;inset:0;overflow:hidden;width:var(--bapos,50%);height:100%}
.obj-beforeafter.ba-vertical .ba-before-wrap{width:100%;height:var(--bapos,50%)}
.obj-beforeafter .ba-before-wrap .ba-img{width:var(--bafull,100%)}
.obj-beforeafter .ba-divider{position:absolute;top:0;bottom:0;left:var(--bapos,50%);width:2px;background:var(--baacc,#fff);transform:translateX(-1px);box-shadow:0 0 8px rgba(0,0,0,.4);pointer-events:none}
.obj-beforeafter.ba-vertical .ba-divider{top:var(--bapos,50%);left:0;right:0;bottom:auto;width:auto;height:2px;transform:translateY(-1px)}
.obj-beforeafter .ba-handle{position:absolute;left:var(--bapos,50%);top:50%;width:34px;height:34px;margin:-17px 0 0 -17px;border-radius:50%;background:var(--baacc,#fff);box-shadow:0 2px 10px rgba(0,0,0,.4);cursor:ew-resize;z-index:3;display:flex;align-items:center;justify-content:center;color:#333;font:14px/1 Arial,sans-serif}
.obj-beforeafter.ba-vertical .ba-handle{left:50%;top:var(--bapos,50%);cursor:ns-resize}
.obj-beforeafter .ba-handle::before{content:"\\2039\\203A"}
.obj-beforeafter.ba-vertical .ba-handle::before{content:"\\2039\\203A";transform:rotate(90deg)}
.obj-beforeafter .ba-lbl{position:absolute;top:10px;padding:3px 9px;border-radius:4px;background:rgba(0,0,0,.55);color:#fff;font:700 12px/1.3 Arial,sans-serif;z-index:2;pointer-events:none}
.obj-beforeafter .ba-lbl-before{left:10px}.obj-beforeafter .ba-lbl-after{right:10px}
/* Lightbox gallery — a thumbnail grid opening a full-screen overlay. */
.obj-lbgallery{position:absolute;overflow:auto}
.obj-lbgallery .lg-grid{display:grid;grid-template-columns:repeat(var(--lgcols,3),1fr);gap:var(--lggap,8px)}
.obj-lbgallery .lg-thumb{display:block;position:relative;overflow:hidden;border-radius:var(--lgrad,4px);aspect-ratio:4/3;background:#dde2e5;cursor:zoom-in}
.obj-lbgallery .lg-thumb img{width:100%;height:100%;object-fit:var(--lgfit,cover);display:block;transition:transform .3s ease}
.obj-lbgallery .lg-thumb:hover img{transform:scale(1.06)}
.lg-overlay{position:fixed;inset:0;z-index:9998;display:none;align-items:center;justify-content:center;background:rgba(0,0,0,.9);flex-direction:column}
.lg-overlay.on{display:flex}
.lg-overlay .lg-stage{position:relative;display:flex;align-items:center;justify-content:center;max-width:94vw;max-height:80vh;flex:1 1 auto;width:100%}
.lg-overlay .lg-big{max-width:92vw;max-height:78vh;box-shadow:0 10px 40px rgba(0,0,0,.5);border-radius:2px}
.lg-overlay .lg-cap{color:#fff;font:15px/1.4 Arial,sans-serif;text-align:center;padding:10px 20px 0;min-height:1em}
.lg-overlay .lg-nav{position:absolute;top:50%;transform:translateY(-50%);width:46px;height:46px;border:0;border-radius:50%;background:rgba(255,255,255,.14);color:#fff;font-size:26px;line-height:1;cursor:pointer}
.lg-overlay .lg-nav:hover{background:rgba(255,255,255,.28)}
.lg-overlay .lg-prev{left:2vw}.lg-overlay .lg-next{right:2vw}
.lg-overlay .lg-close{position:absolute;top:14px;right:20px;width:40px;height:40px;border:0;background:transparent;color:#fff;font-size:34px;line-height:1;cursor:pointer;opacity:.85}
.lg-overlay .lg-close:hover{opacity:1}
.lg-overlay .lg-strip{display:flex;gap:6px;overflow-x:auto;padding:10px;max-width:94vw;flex:0 0 auto}
.lg-overlay .lg-strip img{height:54px;width:auto;border-radius:3px;opacity:.5;cursor:pointer;flex:0 0 auto}
.lg-overlay .lg-strip img.on{opacity:1;outline:2px solid #fff}
/* Feature tabs — a row/column of tab buttons switching panes. */
.obj-tabs{position:absolute;overflow:hidden;display:flex;flex-direction:column;--tbacc:#2a7d6b}
.obj-tabs.tb-side{flex-direction:row}
.obj-tabs .tb-list{display:flex;flex-wrap:wrap;gap:4px;flex:0 0 auto}
.obj-tabs.tb-side .tb-list{flex-direction:column;flex-wrap:nowrap;min-width:33%;max-width:40%}
.obj-tabs .tb-tab{font:inherit;font-weight:700;cursor:pointer;border:0;background:var(--tbcard,#fff);color:inherit;padding:11px 18px;border-radius:6px 6px 0 0;opacity:.75;text-align:left}
.obj-tabs.tb-side .tb-tab{border-radius:6px 0 0 6px}
.obj-tabs .tb-tab[aria-selected="true"]{background:var(--tbacc,#2a7d6b);color:#fff;opacity:1}
.obj-tabs .tb-tab:focus-visible{outline:2px solid var(--tbacc,#2a7d6b);outline-offset:2px}
.obj-tabs .tb-panels{flex:1 1 auto;border:1px solid var(--tbstroke,#d4dade);background:var(--tbcard,#fff);overflow:auto;border-radius:0 6px 6px 6px}
.obj-tabs .tb-panel{padding:16px}
.obj-tabs .tb-panel[hidden]{display:none}
.obj-tabs .tb-panel h4{margin:0 0 .4em}
.obj-tabs .tb-panel p{margin:0 0 .6em}
.obj-tabs.tb-nojs .tb-list{display:none}
.obj-tabs.tb-nojs .tb-panel{display:block!important}
/* News ticker — a horizontal scrolling strip of headlines. */
.obj-ticker{position:absolute;overflow:hidden;display:flex;align-items:stretch;--tkacc:#2a7d6b}
.obj-ticker .tk-label{flex:0 0 auto;display:flex;align-items:center;padding:0 16px;background:var(--tkacc,#2a7d6b);color:#fff;font-weight:800;letter-spacing:.04em;z-index:2}
.obj-ticker .tk-view{position:relative;flex:1 1 auto;overflow:hidden;display:flex;align-items:center}
.obj-ticker .tk-move{display:flex;flex:none;white-space:nowrap;will-change:transform;animation:tk-scroll var(--tkdur,20s) linear infinite}
.obj-ticker.tk-right .tk-move{animation-direction:reverse}
.obj-ticker.tk-pause:hover .tk-move{animation-play-state:paused}
.obj-ticker .tk-item{display:inline-flex;align-items:center;padding:0 26px;position:relative}
.obj-ticker .tk-item::before{content:"\\2022";position:absolute;left:6px;opacity:.6}
.obj-ticker .tk-item a{color:inherit;text-decoration:none}
.obj-ticker .tk-item a:hover{text-decoration:underline}
@keyframes tk-scroll{from{transform:translateX(0)}to{transform:translateX(-50%)}}
@media(prefers-reduced-motion:reduce){.obj-ticker .tk-move{animation:none;flex-wrap:wrap;white-space:normal}.obj-ticker .tk-move .tk-dup{display:none}}
/* Video player — a native HTML5 <video>. */
.obj-videoplayer{position:absolute;overflow:hidden;background:#000;display:flex}
.obj-videoplayer video{width:100%;height:100%;display:block;object-fit:contain;background:#000}
.obj-videoplayer.vp-responsive{position:relative;height:auto;aspect-ratio:16/9}
/* Portfolio grid — a filterable image grid. */
.obj-portfolio{position:absolute;overflow:auto;--pgacc:#2a7d6b}
.obj-portfolio .pg-filters{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 12px}
.obj-portfolio .pg-fbtn{font:inherit;font-weight:700;cursor:pointer;border:0;border-radius:999px;background:#eef1f4;color:inherit;padding:7px 16px}
.obj-portfolio .pg-fbtn[aria-pressed="true"]{background:var(--pgacc,#2a7d6b);color:#fff}
.obj-portfolio .pg-grid{display:grid;grid-template-columns:repeat(var(--pgcols,3),1fr);gap:var(--pggap,10px)}
.obj-portfolio .pg-item{position:relative;overflow:hidden;border-radius:var(--pgrad,6px);background:#dde2e5;opacity:1;transform:scale(1);transition:opacity .35s ease,transform .35s ease}
.obj-portfolio .pg-item.pg-hide{opacity:0;transform:scale(.85);display:none}
.obj-portfolio .pg-item a,.obj-portfolio .pg-item .pg-wrap{display:block}
.obj-portfolio .pg-item img{width:100%;aspect-ratio:4/3;object-fit:var(--pgfit,cover);display:block;transition:transform .3s ease}
.obj-portfolio .pg-item:hover img{transform:scale(1.05)}
.obj-portfolio .pg-title{padding:8px 4px 2px;font-weight:600}
@media(prefers-reduced-motion:reduce){.obj-portfolio .pg-item,.obj-portfolio .pg-item img{transition:none}}
/* PayPal buy / donate button — PayPal's own hosted-button form, posted to paypal.com. */
.obj-paypal{display:flex;align-items:center;justify-content:center}
.obj-paypal .pp-btn{display:inline-flex;align-items:center;gap:7px;cursor:pointer;border:0;border-radius:6px;
font:inherit;font-weight:700;font-size:16px;padding:11px 22px;line-height:1;width:100%;height:100%;justify-content:center}
.obj-paypal .pp-btn .pp-logo{font-style:italic;font-weight:800}
.obj-paypal .pp-buy{background:#ffc439;color:#111;border:1px solid #e0a800}
.obj-paypal .pp-buy:hover{background:#f5bb2e}
.obj-paypal .pp-donate{background:#0070ba;color:#fff}
.obj-paypal .pp-donate:hover{background:#005ea6}
/* Scroll-into-view animations (opt-in per object). A shared IntersectionObserver adds
   .in when the element scrolls into view; prefers-reduced-motion disables all of it. */
[data-animate]{opacity:0;transition:opacity .7s ease,transform .7s ease;will-change:opacity,transform}
[data-animate].in{opacity:1;transform:none}
[data-animate="fade-up"]{transform:translateY(34px)}
[data-animate="fade-down"]{transform:translateY(-34px)}
[data-animate="slide-left"]{transform:translateX(-46px)}
[data-animate="slide-right"]{transform:translateX(46px)}
[data-animate="zoom"]{transform:scale(.88)}
@media(prefers-reduced-motion:reduce){[data-animate]{opacity:1!important;transform:none!important;transition:none!important}}
.obj-table table{width:100%;height:100%;border-collapse:collapse;table-layout:fixed}
.obj-table td{border:1px solid var(--tb);padding:0 10px}
.obj-table tr:first-child td{background:var(--th);font-weight:700}
.obj-form{display:flex;flex-direction:column;gap:4px}
.obj-form label{display:block}
.obj-form input,.obj-form textarea{display:block;width:100%;font:inherit;padding:8px 10px;margin:4px 0 10px;border:1px solid #c9d1d6;border-radius:6px;background:#fff;color:#222}
.obj-form textarea{height:84px;resize:vertical}
.obj-form button{align-self:flex-start;font:inherit;font-weight:700;padding:10px 20px;border:0;border-radius:6px;background:var(--na);color:#fff;cursor:pointer}
.obj-search{display:flex;gap:8px;align-items:stretch}
.obj-search input{flex:1;min-width:0;font:inherit;padding:8px 12px;border:1px solid #c9d1d6;border-radius:6px;background:#fff;color:#222}
.obj-search button{flex:none;font:inherit;font-weight:700;padding:10px 20px;border:0;border-radius:6px;background:var(--na);color:#fff;cursor:pointer}
.obj-youtube{overflow:hidden;background:#000}
.obj-youtube iframe{display:block;width:100%;height:100%;border:0}
.obj-vimeo{overflow:hidden;background:#000}
.obj-vimeo iframe{display:block;width:100%;height:100%;border:0}
.obj-map{overflow:hidden;background:#e8eaed}
.obj-map iframe{display:block;width:100%;height:100%;border:0}
.obj-lightbox{overflow:hidden;cursor:zoom-in}
.obj-lightbox img{width:100%;height:100%;display:block}
#lb-overlay{position:fixed;inset:0;z-index:9999;display:none;align-items:center;justify-content:center;background:rgba(0,0,0,.88);cursor:zoom-out}
#lb-overlay.on{display:flex}
#lb-overlay img{max-width:92vw;max-height:88vh;box-shadow:0 10px 40px rgba(0,0,0,.5);border-radius:2px}
#lb-overlay figcaption{position:absolute;bottom:18px;left:0;right:0;text-align:center;color:#fff;font:15px/1.4 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;padding:0 20px}
#lb-close{position:absolute;top:14px;right:20px;color:#fff;font-size:34px;line-height:1;cursor:pointer;opacity:.85;user-select:none}
#lb-close:hover{opacity:1}
"""

def esc(s): return H.escape(str(s), quote=True)

def sanitise_anchor(name, taken=None):
    """Turn arbitrary text into a URL-safe HTML id ([a-z0-9_-], lowercase).
    Spaces/punctuation collapse to a single '-'; uniqued against `taken` (a set
    of ids already in use) by appending -2, -3… Returns '' for empty input."""
    s = re.sub(r'[^A-Za-z0-9_-]+', '-', (name or '')).strip('-').lower()
    if not s: return ''
    # Avoid clashing with the auto-generated #oN wrapper ids used by the publish `lift`
    # pass (an anchor literally named "o1" would duplicate the first object's id).
    if re.fullmatch(r'o[0-9]+', s): s = 'a-' + s
    if taken and s in taken:
        base, n = s, 2
        while f'{base}-{n}' in taken: n += 1
        s = f'{base}-{n}'
    return s

def site_anchors(site):
    """Every object's published anchor id across the whole site, as
    {object_id: anchor_name}. Used by the link picker to list jump targets."""
    out = {}
    for layer in [p['objects'] for p in site.get('pages', [])] + [m['objects'] for m in site.get('masters', [])]:
        for o in layer:
            a = sanitise_anchor(o.get('anchor_name') or '')
            if a: out[o['id']] = a
    return out

def text_css(o):
    s = (f"font-family:{css_font(o.get('font', SANS))};font-size:{o.get('size', 16)}px;color:{o.get('color', '#222')};"
         f"text-align:{o.get('align', 'left')};font-weight:{700 if o.get('bold') else 400};"
         f"font-style:{'italic' if o.get('italic') else 'normal'};text-decoration:{'underline' if o.get('underline') else 'none'};"
         f"line-height:{o.get('lh', 1.4)};")
    s += para_css(o)
    return s

def para_css(o):
    """Frame-level character + paragraph settings from the Character / Paragraph studio tabs:
    tracking (letter-spacing), case (text-transform), space before/after a paragraph and
    first-line / block indents. Emitted on the frame so it applies to its whole text body."""
    s = ''
    tr = o.get('tracking')
    if tr: s += f"letter-spacing:{tr:g}px;"
    case = o.get('case')
    if case and case != 'none': s += f"text-transform:{case};"
    sb = o.get('spacebefore'); sa = o.get('spaceafter')
    ind = o.get('indent'); bi = o.get('blockindent')
    # Per-paragraph box settings go on child <p>/<li> via a scoped rule injected inline is not
    # possible in a style attr, so drive them with CSS custom properties the PUBLISH_CSS reads.
    if sb: s += f"--p-sb:{sb:g}px;"
    if sa: s += f"--p-sa:{sa:g}px;"
    if ind: s += f"--p-ti:{ind:g}px;"
    if bi: s += f"--p-pl:{bi:g}px;"
    return s

def grad_css(g):
    """A CSS linear-/radial-gradient() for a gradient dict, all stops included."""
    stops = ', '.join(f"{col} {pos * 100:.0f}%" for pos, col in grad_stops(g))
    if g.get('type') == 'radial':
        return f"radial-gradient(circle at 50% 50%, {stops})"
    # CSS angles run clockwise from "up"; our angle is maths-style (CCW from +x), so convert.
    return f"linear-gradient({(90 - g.get('angle', 90)) % 360:g}deg, {stops})"

def box_css(o):
    s = ''
    g = o.get('grad')
    if g: s += f"background:{grad_css(g)};"
    elif o.get('fill'): s += f"background:{o['fill']};"
    if o.get('strokeW', 0) > 0 and o.get('stroke'): s += f"border:{o['strokeW']}px {o.get('dash', 'solid')} {o['stroke']};"
    if o.get('radius'): s += f"border-radius:{o['radius']}px;"
    return s

def clean_html(fragment, site=None, asset=None):
    # Qt adds editor-only properties; drop them for the web.
    if site is not None:
        def repl(m):
            kind, val = m.group(1), m.group(2)
            if kind == 'page':
                pg = next((q for q in site['pages'] if q['id'] == val), None)
                return f'href="{esc(pg["file"]) if pg else "#"}"'
            return f'href="{esc(asset(val))}" target="_blank"' if asset and val in site.get('assets', {}) else 'href="#"'
        fragment = re.sub(r'href="wc(page|file):([^"]+)"', repl, fragment)
    fragment = re.sub(r'-qt-[a-z-]+:[^;"]*;?', '', fragment)
    fragment = re.sub(r'\s*style="\s*"', '', fragment)
    return fragment.strip()

# ---------------------------------------------------------------- News feed
# A News Feed object lists the sub-pages of the page it sits on (the two-level
# nav model: a level>0 page belongs to the preceding level-0 page). The cards
# are rendered inline at publish (NOT fetched) so they work offline / over
# file:// / in the in-app preview, and so search engines see the links.
_MON = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']
_MONIX = {m: i + 1 for i, m in enumerate(_MON)}

def page_children(site, hub):
    """Pages that belong under `hub` in the flat two-level model (the run of
    level>0 pages that follows a level-0 page, up to the next level-0 page)."""
    pages = site['pages']
    try:
        i = pages.index(hub)
    except ValueError:
        return []
    if hub.get('level'):
        return []                      # only a top-level page has children here
    out = []
    for p in pages[i + 1:]:
        if not p.get('level'):
            break
        out.append(p)
    return out

def _to_iso(s):
    """Parse 'YYYY-MM-DD', '15 Nov 2013', 'Nov 15, 2013' → 'YYYY-MM-DD' ('' if unparseable)."""
    s = (s or '').strip()
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})$', s)
    if m:
        return s
    m = re.match(r'(\d{1,2})\s+([A-Za-z]{3,9})\.?\s+(\d{4})$', s)
    if m:
        mo = _MONIX.get(m.group(2)[:3].lower())
        if mo:
            return f'{int(m.group(3)):04d}-{mo:02d}-{int(m.group(1)):02d}'
    m = re.match(r'([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})$', s)
    if m:
        mo = _MONIX.get(m.group(1)[:3].lower())
        if mo:
            return f'{int(m.group(3)):04d}-{mo:02d}-{int(m.group(2)):02d}'
    return ''

def _date_label(iso):
    """'2013-11-15' → '15 Nov 2013' for display (passes anything else through)."""
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', iso or '')
    if not m:
        return iso or ''
    y, mo, da = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return f'{da} {_MON[mo - 1].title()} {y}' if 1 <= mo <= 12 else iso

def news_date(page):
    """A page's published date as ISO: the explicit page['date'] if set, else a
    date lifted from a 'posted <date> by …' byline in the page text (the Google
    Sites imports carry these), else ''."""
    d = (page.get('date') or '').strip()
    if d:
        return _to_iso(d)
    txt = _page_text(page)
    m = re.search(r'posted\s+(?:on\s+)?(\d{1,2}\s+[A-Za-z]{3,9}\.?\s+\d{4}|[A-Za-z]{3,9}\.?\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2})', txt, re.I)
    if not m:
        m = re.search(r'\b(\d{1,2}\s+[A-Za-z]{3,9}\.?\s+\d{4})\b', txt)
    return _to_iso(m.group(1)) if m else ''

def _news_image_key(page, site):
    """Asset key for a card thumbnail: the page's first real picture, else its OG image."""
    for o in page.get('objects', []):
        if o.get('type') == 'picture' and o.get('src') and o['src'] in site.get('assets', {}):
            return o['src']
    og = (page.get('seo') or {}).get('og_image')
    return og if og in site.get('assets', {}) else None

def news_items_for(site, hub, with_date=True):
    """Ordered list of news-card dicts for the children of `hub`: newest-dated
    first, then undated pages in authored order. Set with_date=False to skip the
    (byline-scanning) date work — used for the fast editor-canvas preview."""
    items = []
    for p in page_children(site, hub):
        seo = p.get('seo') or {}
        excerpt = (seo.get('description') or '').strip()
        if not excerpt:
            excerpt = _seo_strip_meta(_page_text(p))[:160].rstrip(' ,;:-')
        items.append({'title': p.get('title', ''), 'file': p['file'],
                      'date': news_date(p) if with_date else '',
                      'excerpt': excerpt, 'image': _news_image_key(p, site)})
    if with_date:
        dated = [it for it in items if it['date']]
        undated = [it for it in items if not it['date']]
        dated.sort(key=lambda it: it['date'], reverse=True)
        return dated + undated
    return items

# -------------------------------------------- Add News from a Link (Phase 2)
# Given the raw bytes of an article URL, pull out the pieces a news story page
# needs: title, published date, a lead paragraph, a hero-image URL and the body
# as clean <p>/<h3> paragraphs. Deliberately regex-based (no external HTML
# parser) to keep WEBcreator one self-contained file; extraction is best-effort
# and the author reviews the resulting page like any other. The new page is made
# a sub-page of a chosen hub, so Phase 1's News Feed lists it automatically.
def _decode_html_bytes(raw):
    """Bytes → str, honouring a <meta charset> near the top when present."""
    if isinstance(raw, str):
        return raw
    enc = 'utf-8'
    m = re.search(rb'charset=["\']?\s*([a-zA-Z0-9_\-]+)', raw[:4096])
    if m:
        try: enc = m.group(1).decode('ascii').lower()
        except Exception: enc = 'utf-8'
    try:
        return raw.decode(enc, 'replace')
    except LookupError:
        return raw.decode('utf-8', 'replace')

def _meta_content(html, keys):
    """First <meta> content whose property/name/itemprop matches any of `keys`
    (handles content before or after the key attribute)."""
    for key in keys:
        k = re.escape(key)
        m = re.search(r'<meta[^>]+(?:property|name|itemprop)\s*=\s*["\']' + k
                      + r'["\'][^>]*?content\s*=\s*["\']([^"\']*)["\']', html, re.I)
        if not m:
            m = re.search(r'<meta[^>]+content\s*=\s*["\']([^"\']*)["\'][^>]*?(?:property|name|itemprop)\s*=\s*["\']'
                          + k + r'["\']', html, re.I)
        if m and m.group(1).strip():
            return H.unescape(m.group(1).strip())
    return ''

def _strip_tags(s):
    return re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()

def parse_article(raw, url=''):
    """Extract {title, date, excerpt, image, body_html, n_paras} from article HTML."""
    html = _decode_html_bytes(raw)
    title = _meta_content(html, ['og:title', 'twitter:title'])
    if not title:
        m = re.search(r'<title[^>]*>(.*?)</title>', html, re.I | re.S)
        if m: title = _strip_tags(m.group(1))
    if not title:
        m = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.I | re.S)
        if m: title = _strip_tags(m.group(1))
    # Drop a trailing " | Site Name" / " - Publisher" suffix that titles often carry.
    title = re.sub(r'\s*[\|–—\-]\s*[^|\-–—]{1,40}$', '', title).strip() or title
    raw_date = _meta_content(html, ['article:published_time', 'og:article:published_time', 'datePublished',
                                    'publishdate', 'publish-date', 'date', 'dc.date', 'parsely-pub-date'])
    if not raw_date:
        m = re.search(r'<time[^>]+datetime\s*=\s*["\']([^"\']+)["\']', html, re.I)
        if m: raw_date = m.group(1)
    date_iso = _to_iso((raw_date or '')[:10]) or _to_iso(_strip_tags(raw_date))
    excerpt = _meta_content(html, ['og:description', 'twitter:description', 'description'])
    image = _meta_content(html, ['og:image', 'og:image:url', 'og:image:secure_url', 'twitter:image', 'twitter:image:src'])
    # Body: prefer <article>/<main>, else <body>; then strip non-content blocks.
    scope = html
    for tag in ('article', 'main'):
        m = re.search(r'<' + tag + r'\b[^>]*>(.*?)</' + tag + r'>', html, re.I | re.S)
        if m and len(m.group(1)) > 200:
            scope = m.group(1); break
    else:
        m = re.search(r'<body\b[^>]*>(.*?)</body>', html, re.I | re.S)
        if m: scope = m.group(1)
    for tag in ('script', 'style', 'noscript', 'nav', 'header', 'footer', 'aside', 'form', 'figure', 'figcaption'):
        scope = re.sub(r'<' + tag + r'\b[^>]*>.*?</' + tag + r'>', ' ', scope, flags=re.I | re.S)
    paras = []
    for m in re.finditer(r'<(h2|h3|h4|p|li)\b[^>]*>(.*?)</\1>', scope, re.I | re.S):
        tag, txt = m.group(1).lower(), _strip_tags(m.group(2))
        if len(txt) < 2: continue
        if tag in ('h2', 'h3', 'h4'):
            if len(txt) < 80: paras.append(('h', txt))
        elif tag == 'li':
            paras.append(('li', txt))
        elif len(txt) >= 25:                       # drop one-line boilerplate paragraphs
            paras.append(('p', txt))
    body, nchars = [], 0
    for kind, txt in paras:
        if body and body[-1][1] == txt: continue   # de-dup consecutive repeats
        body.append((kind, txt)); nchars += len(txt)
        if nchars > 9000 or len(body) > 60: break
    if not excerpt:
        excerpt = next((t for k, t in body if k == 'p'), '')[:200]
    parts = []
    for kind, txt in body:
        if kind == 'h': parts.append(f'<h3>{H.escape(txt)}</h3>')
        elif kind == 'li': parts.append(f'<p>• {H.escape(txt)}</p>')
        else: parts.append(f'<p>{H.escape(txt)}</p>')
    return {'title': title or 'Untitled', 'date': date_iso, 'excerpt': excerpt.strip(),
            'image': image, 'body_html': '\n'.join(parts), 'n_paras': len(body)}

def obj_html(o, site, page, img):
    t = o['type']
    st = f"left:{o['x']:g}px;top:{o['y']:g}px;width:{o['w']:g}px;height:{o['h']:g}px;"
    if o.get('rot'): st += f"transform:rotate({o['rot']:g}deg);"
    if o.get('opacity', 1) < 1: st += f"opacity:{o['opacity']:g};"
    st += fx_css(o); st += mask_css(o)
    tag, attrs = 'div', ''
    L = o.get('link')
    if L and t not in ('nav', 'form'):
        href = '#'
        if L['type'] == 'page':
            pg = next((q for q in site['pages'] if q['id'] == L.get('target')), None); href = pg['file'] if pg else '#'
        elif L['type'] == 'url': href = L['target']; attrs += ' target="_blank" rel="noopener"'
        elif L['type'] == 'email': href = 'mailto:' + L['target']
        elif L['type'] == 'file': href = img(L['target']) if L['target'] in site.get('assets', {}) else '#'; attrs += ' target="_blank"'
        elif L['type'] == 'anchor':
            nm = sanitise_anchor(L.get('name') or '')
            tgt = L.get('page')
            if tgt and tgt != 'this' and (not page or tgt != page['id']):
                pg = next((q for q in site['pages'] if q['id'] == tgt), None)
                href = (pg['file'] if pg else '') + ('#' + nm if nm else '')
            else:
                href = '#' + nm if nm else '#'
        tag, attrs = 'a', f' href="{esc(href)}"' + attrs
    inner = ''
    extra_cls = ''   # appended to the object's class list (used by the picture rollover/popup)
    if t in ('text', 'artistic', 'button'):
        st += text_css(o) + box_css(o)
        if t == 'text': st += f"padding:{o.get('pad', 8)}px;--pg:{o.get('pgap', .6)};"
        inner = clean_html(o.get('html', ''), site, img)
        if o.get('dropcap') and t == 'text': inner = _dropcap_web(inner, o)
    elif t == 'panel':
        # Styled container: a box with fill/border/radius. box-sizing:border-box so the border
        # never grows the box past its placed size. Children (other objects) sit over it,
        # absolutely positioned, so they draw inside the panel on the page.
        st += box_css(o) + 'box-sizing:border-box;'
        if o.get('pad'): st += f"padding:{int(o.get('pad', 0))}px;"
    elif t == 'shape':
        sh = o.get('shape', 'rect')
        if sh in ('rect', 'ellipse'):
            st += box_css(o)
            if sh == 'ellipse': st += 'border-radius:50%;'
        else:
            inner = shape_svg(o)
    elif t == 'line':
        pw = max(1, o.get('strokeW', 2)); w, h = o['w'], o['h']; col = o.get('stroke')
        x1, y1, x2, y2 = _line_ends(o)
        da = {'dashed': f' stroke-dasharray="{pw * 4} {pw * 2}"', 'dotted': f' stroke-dasharray="{pw} {pw}"'}.get(o.get('dash'), '')
        arr = o.get('arrow', 'none'); heads = ''
        if arr in ('end', 'both'): heads += _svg_poly(_arrowhead_pts(x1, y1, x2, y2, pw), col)
        if arr in ('start', 'both'): heads += _svg_poly(_arrowhead_pts(x2, y2, x1, y1, pw), col)
        inner = (f'<svg width="{w:g}" height="{h:g}" style="overflow:visible;display:block">'
                 f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" stroke="{col}" stroke-width="{pw}"{da}/>'
                 f'{heads}</svg>')
    elif t == 'picture':
        st += box_css(o) + 'overflow:hidden;'
        fit = {'cover': 'cover', 'contain': 'contain', 'stretch': 'fill'}[o.get('fit', 'cover')]
        roll = o.get('rollover'); pop = o.get('popup'); poptxt = (o.get('popuptext') or '').strip()
        has_pop = bool(pop or poptxt)
        if o.get('src'):
            inner = f'<img src="{img(o["src"])}" alt="" style="object-fit:{fit}">'
            # Rollover image: a second <img> stacked on top that fades in on hover/focus
            # (pure CSS, self-contained — see .obj-picture.has-rollover rules in PUBLISH_CSS).
            if roll:
                inner += f'<img class="roll" src="{img(roll)}" alt="" style="object-fit:{fit}">'
            # Pop-up rollover: a small caption / image panel revealed when the picture is hovered.
            if has_pop:
                pbits = ''
                if pop: pbits += f'<img src="{img(pop)}" alt="">'
                if poptxt: pbits += f'<span>{esc(poptxt)}</span>'
                inner += f'<span class="pic-pop" role="tooltip">{pbits}</span>'
            # Behaviour-flag classes drive the self-contained CSS in PUBLISH_CSS. A pop-up must
            # escape the frame, so it needs overflow:visible and (when not already a link) a
            # tabindex so keyboard users can trigger :focus-within. The base class/style shape
            # the publish `lift` regex relies on is preserved via extra_cls + the shared return.
            extra_cls = (' has-rollover' if roll else '') + (' has-popup' if has_pop else '')
            if has_pop:
                st = st.replace('overflow:hidden;', 'overflow:visible;')
                if tag != 'a': attrs += ' tabindex="0"'
        else:
            st += 'background:#dde2e5;'
    elif t == 'lightbox':
        # Thumbnail that opens the full image in an overlay on click. The full image is
        # o['full'] if set, otherwise the thumbnail itself. The shared overlay markup,
        # CSS and JS are added once per page (see page_html / PUBLISH_CSS).
        st += box_css(o) + 'overflow:hidden;cursor:zoom-in;'
        fit = {'cover': 'cover', 'contain': 'contain', 'stretch': 'fill'}[o.get('fit', 'cover')]
        full_key = o.get('full') or o.get('src')
        cap = esc(o.get('caption') or '')
        if o.get('src'):
            thumb = f'<img src="{img(o["src"])}" alt="{cap}" style="object-fit:{fit}">'
            return (f'<a class="obj obj-lightbox" style="{st}" href="{img(full_key)}" '
                    f'data-lightbox="1"' + (f' data-caption="{cap}"' if cap else '') + f'>{thumb}</a>')
        st += 'background:#dde2e5;'
    elif t == 'nav':
        st += text_css(o) + f"--na:{o.get('accent')};--nai:{o.get('accentInk', '#fff')};"
        # Editable item spacing: gap between items, and horizontal padding inside each item.
        st += f"gap:{int(o.get('gap', 6))}px;--nvpad:{int(o.get('pad', 14))}px;"
        if o.get('fill'): st += f"background:{o['fill']};"
        st += 'justify-content:' + {'center': 'center', 'right': 'flex-end'}.get(o.get('align'), 'flex-start') + ';'
        cls = f" nav-{o.get('style', 'pills')}" + (' v' if o.get('orient') == 'v' else '')
        split = int(o.get('split') or 0)
        parts = []
        for idx, (q, kids) in enumerate(nav_items(site, o)):
            on = ' class="on"' if page and q['id'] == page['id'] or (page and page['id'] in [k['id'] for k in kids]) else ''
            # Multi-level drop-down: a page with sub-pages publishes a nested <ul class="sub">.
            # The submenu opens on hover AND on keyboard focus (:focus-within, see PUBLISH_CSS),
            # and the parent link advertises it to assistive tech via aria-haspopup.
            sub, haspop = '', ''
            if kids:
                sub = ('<ul class="sub">'
                       + ''.join(f'<li><a href="{esc(k["file"])}">{esc(nav_label(o, k))}</a></li>' for k in kids)
                       + '</ul>')
                haspop = ' aria-haspopup="true"'
            # The item at the split boundary gets margin-left:auto, which in a flex row pushes it
            # and every following item to the right edge (the "pin first N items left" grouping).
            push = ' style="margin-left:auto"' if split and idx == split else ''
            parts.append(f'<li class="nv{" has-sub" if kids else ""}"{push}><a href="{esc(q["file"])}"{on}{haspop}>{esc(nav_label(o, q))}</a>{sub}</li>')
        # A hamburger toggle + off-canvas panel: inert on desktop (the burger and the
        # checkbox are display:none, and .nav-links is display:contents so the items lay
        # out exactly as before), but on narrow screens the media query shows the burger
        # and slides the items in as a vertical sidebar. Pure CSS — the checkbox holds the
        # open/closed state; tapping a link navigates away and resets it on page load.
        tog = 'nvt-' + (o.get('id') or uid())
        return (f'<nav class="obj obj-nav{cls}" style="{st}">'
                f'<input type="checkbox" class="nav-toggle" id="{tog}" hidden>'
                f'<label class="nav-burger" for="{tog}" aria-label="Menu">'
                f'<span class="b"></span><span class="b"></span><span class="b"></span></label>'
                f'<ul class="nav-links">' + ''.join(parts) + '</ul>'
                f'<label class="nav-backdrop" for="{tog}" aria-hidden="true"></label></nav>')
    elif t == 'table':
        st += text_css(o) + f"--tb:{o.get('stroke')};--th:{o.get('head')};background:{o.get('fill') or '#fff'};"
        rows = ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in row) + '</tr>' for row in o.get('cells', []))
        inner = f'<table>{rows}</table>'
    elif t == 'form':
        st += text_css(o) + f"--na:{o.get('accent')};"
        send = o.get('send', 'netlify')
        fname = re.sub(r'[^A-Za-z0-9_-]+', '-', (o.get('formname') or 'contact')).strip('-') or 'contact'
        fl = ''
        for i, fld in enumerate(o.get('fields', [])):
            big = any(k in fld.lower() for k in ('message', 'help', 'comment', 'enquiry', 'details'))
            nm = re.sub(r'[^a-z0-9]+', '_', fld.lower()).strip('_') or f'field{i}'
            ctl = (f'<textarea name="{nm}"></textarea>' if big
                   else f'<input name="{nm}" type="{"email" if "email" in fld.lower() else "text"}">')
            fl += f'<label>{esc(fld)}{ctl}</label>'
        btn = f'<button type="submit">{esc(o.get("submit", "Send"))}</button>'
        if send == 'netlify':
            # Netlify Forms: data-netlify="true" + a hidden form-name field is all Netlify needs
            # to capture submissions (it post-processes the static HTML at deploy time).
            hidden = f'<input type="hidden" name="form-name" value="{esc(fname)}">'
            return (f'<form class="obj obj-form" style="{st}" name="{esc(fname)}" method="post" '
                    f'data-netlify="true" netlify-honeypot="bot-field">'
                    f'{hidden}<p hidden><label>Leave blank: <input name="bot-field"></label></p>'
                    f'{fl}{btn}</form>')
        if send == 'formspree' and (o.get('formspree') or '').strip():
            action = (o.get('formspree') or '').strip()
            return (f'<form class="obj obj-form" style="{st}" action="{esc(action)}" method="post">'
                    f'{fl}{btn}</form>')
        if send == 'email' and (o.get('email') or '').strip():
            # mailto: opens the visitor's own mail client with the fields pre-filled.
            action = 'mailto:' + (o.get('email') or '').strip()
            return (f'<form class="obj obj-form" style="{st}" action="{esc(action)}" method="post" '
                    f'enctype="text/plain">{fl}{btn}</form>')
        # Fallback (no handler configured yet) — keep the old safe placeholder behaviour.
        return (f'<form class="obj obj-form" style="{st}" method="post" action="#" '
                f'onsubmit="alert(\'Connect this form to a form handler (Form editor ▸ When submitted).\');return false">'
                f'{fl}{btn}</form>')
    elif t == 'search':
        st += text_css(o) + f"--na:{o.get('accent')};"
        action = {'google': 'https://www.google.com/search', 'bing': 'https://www.bing.com/search',
                  'duckduckgo': 'https://duckduckgo.com/'}.get(o.get('provider', 'google'), 'https://www.google.com/search')
        onsub = ''
        if o.get('scope', 'site') == 'site':
            b = (site.get('seo') or {}).get('base_url', '') or ''
            dom = re.sub(r'^https?://', '', b).strip('/').split('/')[0]
            if dom:   # restrict to the site by appending a site: operator on submit (no server needed)
                onsub = f" onsubmit=\"if(!/site:/.test(this.q.value))this.q.value+=' site:{dom}'\""
        return (f'<form class="obj obj-search" style="{st}" method="get" action="{action}" target="_blank" rel="noopener"{onsub}>'
                f'<input type="text" name="q" placeholder="{esc(o.get("placeholder", "Search…"))}" aria-label="Search">'
                f'<button type="submit">{esc(o.get("submit", "Search"))}</button></form>')
    elif t == 'audio':
        # Resolve a track's src (an asset key becomes a copied-in file; otherwise a raw URL).
        def _asrc(k):
            return img(k) if (k and k in site.get('assets', {})) else (k or '')
        cf = css_font(o.get('font', 'Noto Sans')); col = o.get('color', '#2b2b2b'); acc = o.get('accent', '#2a7d6b')
        st += (f"border-radius:{o.get('radius', 8):g}px;background:{o.get('fill', '#eef1f4')};"
               "display:flex;flex-direction:column;justify-content:center;gap:4px;padding:6px 12px;box-sizing:border-box;")
        # Build the track list: explicit playlist, else synthesise a 1-item list from the old src/url/title.
        tracks = []
        for tr in (o.get('tracks') or []):
            s = _asrc(tr.get('src', ''))
            if s: tracks.append((s, tr.get('title', '') or 'Track'))
        if not tracks:   # fallback — old single-track doc (src/url/title, no tracks)
            s = _asrc(o.get('src', '')) or (o.get('url') or '')
            if s: tracks.append((s, o.get('title', '') or ''))
        if not tracks:
            return (f'<div class="obj obj-audio" style="{st}">'
                    f'<span style="color:#888;font:13px sans-serif">No audio set</span></div>')
        if len(tracks) == 1:
            # Single track → simple player (identical to the old output: optional title + one <audio>).
            s, tt = tracks[0]
            ttl = f'<div style="font:600 13px {cf};color:{col}">{esc(tt)}</div>' if tt else ''
            return (f'<div class="obj obj-audio" style="{st}">{ttl}'
                    f'<audio controls preload="none" style="width:100%" src="{esc(s)}"></audio></div>')
        # Multi-track → playlist: one <audio> with N <source>s (and a JS-driven list below).
        uid_ = 'ap' + re.sub(r'[^A-Za-z0-9]', '', str(o.get('id', '')))[:10]
        sources = ''.join(f'<source src="{esc(s)}">' for s, _ in tracks)
        items = ''.join(
            f'<li data-src="{esc(s)}" style="padding:6px 8px;border-radius:5px;cursor:pointer;'
            f'font:14px {cf};color:{col}">{esc(tt or ("Track %d" % (i + 1)))}</li>'
            for i, (s, tt) in enumerate(tracks))
        data = json.dumps([s for s, _ in tracks])
        script = (
            f'<script>(function(){{var r=document.getElementById("{uid_}"),a=r.querySelector("audio"),'
            f'L=[].slice.call(r.querySelectorAll("li[data-src]")),src={data},i=0,A="{esc(acc)}";'
            'function hi(){L.forEach(function(x,n){x.style.background=n===i?A:"";'
            'x.style.color=n===i?"#fff":"";});}'
            'function play(n){i=(n+src.length)%src.length;a.src=src[i];hi();a.play();}'
            'L.forEach(function(x,n){x.addEventListener("click",function(){play(n);});});'
            'a.addEventListener("ended",function(){if(i<src.length-1)play(i+1);});'
            'hi();})();</script>')
        return (f'<div class="obj obj-audio obj-audio-playlist" id="{uid_}" style="{st}">'
                f'<audio controls preload="none" style="width:100%">{sources}</audio>'
                f'<ol style="list-style:none;margin:4px 0 0;padding:0;max-height:100%;overflow:auto">{items}</ol>'
                f'{script}</div>')
    elif t == 'youtube':
        vid = re.sub(r'[^A-Za-z0-9_-]', '', o.get('video', ''))[:11]
        st += f"border-radius:{o.get('radius', 0):g}px;overflow:hidden;background:#000;"
        if vid:
            return (f'<div class="obj obj-youtube" style="{st}">'
                    f'<iframe src="https://www.youtube-nocookie.com/embed/{vid}" title="{esc(o.get("title") or "YouTube video")}" '
                    f'allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" '
                    f'allowfullscreen loading="lazy"></iframe></div>')
        return f'<div class="obj obj-youtube" style="{st}"></div>'
    elif t == 'vimeo':
        vid = re.sub(r'[^0-9]', '', o.get('video', ''))
        st += f"border-radius:{o.get('radius', 0):g}px;overflow:hidden;background:#000;"
        if vid:
            return (f'<div class="obj obj-vimeo" style="{st}">'
                    f'<iframe src="https://player.vimeo.com/video/{vid}" title="{esc(o.get("title") or "Vimeo video")}" '
                    f'allow="autoplay; fullscreen; picture-in-picture" '
                    f'allowfullscreen loading="lazy"></iframe></div>')
        return f'<div class="obj obj-vimeo" style="{st}"></div>'
    elif t == 'map':
        # Embedded Google Map via the keyless maps "q=" embed (no API key needed).
        place = (o.get('place') or '').strip()
        st += f"border-radius:{o.get('radius', 0):g}px;overflow:hidden;"
        if place:
            import urllib.parse as _up
            q = _up.quote_plus(o.get('marker') or place)
            z = int(o.get('zoom', 14) or 14)
            src = f'https://www.google.com/maps?q={q}&z={z}&output=embed'
            return (f'<div class="obj obj-map" style="{st}">'
                    f'<iframe src="{esc(src)}" title="{esc(place)}" loading="lazy" '
                    f'referrerpolicy="no-referrer-when-downgrade" allowfullscreen></iframe></div>')
        return f'<div class="obj obj-map" style="{st}"></div>'
    elif t == 'html':
        inner = o.get('code', '')
    elif t == 'share':
        st += text_css(dict(o, bold=True)) + 'display:flex;flex-wrap:wrap;align-items:center;' + f"gap:{o.get('gap', 8)}px;"
        rad = o.get('radius', 6); links = ''
        for nid in o.get('nets', []):
            if nid not in NET: continue
            _, label, col, _ = NET[nid]
            look = (f'border:1.5px solid {col};color:{col};background:transparent' if o.get('style') == 'outline' else f'background:{col};color:#fff')
            ext = '' if nid == 'email' else ' target="_blank" rel="noopener"'
            links += f'<a data-net="{nid}" style="{look};padding:9px 14px;border-radius:{rad}px;text-decoration:none;line-height:1"{ext}>{esc(label)}</a>'
        tpl = json.dumps({n[0]: n[3] for n in SHARE_NETS})
        script = ('<script>(function(g){var u=encodeURIComponent(location.href),t=encodeURIComponent(document.title),m=' + tpl +
                  ';g.querySelectorAll("a[data-net]").forEach(function(a){a.href=m[a.dataset.net].replace("{u}",u).replace("{t}",t)})})(document.currentScript.parentNode)</script>')
        return f'<div class="obj obj-share" style="{st}">{links}{script}</div>'
    elif t == 'gallery':
        st += box_css(o) + 'overflow:hidden;'
        fade = o.get('fade', .5)
        fit = {'cover': 'cover', 'contain': 'contain', 'stretch': 'fill'}.get(o.get('fit', 'cover'), 'cover')
        keys = [k for k in o.get('images', []) if k in site.get('assets', {})]
        inner = ''.join(f'<img src="{img(k)}" alt="" style="position:absolute;left:0;top:0;width:100%;height:100%;object-fit:{fit};'
                        f'opacity:{1 if i == 0 else 0};transition:opacity {fade}s">' for i, k in enumerate(keys))
        if len(keys) > 1:
            inner += ('<script>(function(g){var s=g.querySelectorAll("img"),i=0;setInterval(function(){s[i].style.opacity=0;'
                      f'i=(i+1)%s.length;s[i].style.opacity=1}},{int(o.get("interval", 5) * 1000)})}})(document.currentScript.parentNode)</script>')
    elif t == 'newsfeed':
        hub = page
        if o.get('source'):
            hub = next((q for q in site['pages'] if q['id'] == o['source']), page)
        items = news_items_for(site, hub)
        if o.get('max'):
            items = items[:int(o['max'])]
        st += text_css(o) + box_css(o) + 'overflow:hidden;'
        st += f"--nfacc:{o.get('accent', '#2a7d6b')};--nfbg:{o.get('cardbg', '#ffffff')};--nfink:{o.get('ink', '#1f2a30')};"
        cards = []
        for it in items:
            thumb = (f'<span class="nf-thumb" style="background-image:url({img(it["image"])})"></span>'
                     if o.get('showimg', True) and it['image'] else '')
            dt = (f'<span class="nf-date">{esc(_date_label(it["date"]))}</span>'
                  if o.get('showdate', True) and it['date'] else '')
            cards.append(f'<a class="nf-card" href="{esc(it["file"])}">{thumb}'
                         f'<span class="nf-body"><span class="nf-title">{esc(it["title"])}</span>'
                         f'{dt}<span class="nf-excerpt">{esc(it["excerpt"])}</span></span></a>')
        empty = '<span class="nf-empty">No stories yet — add news pages under this one, then publish.</span>'
        inner = '<span class="nf-scroll">' + (''.join(cards) or empty) + '</span>'
        return f'<div class="obj obj-newsfeed" style="{st}"{anim_attr(o)}>{inner}</div>'
    elif t == 'slider':
        # Self-contained CSS/JS carousel: a track of slides (image + heading/caption/button),
        # prev/next arrows, dots, optional auto-advance, swipe-friendly (touch handlers in JS).
        st += box_css(o) + 'overflow:hidden;'
        fit = {'cover': 'cover', 'contain': 'contain', 'stretch': 'fill'}.get(o.get('fit', 'cover'), 'cover')
        ov = max(0, min(100, o.get('overlay', 40)))
        st += (f"--slacc:{o.get('accent', '#2a7d6b')};--slink:{o.get('ink', '#ffffff')};"
               f"--slov:{ov / 100:g};--slfont:{css_font(o.get('font', 'Noto Sans'))};")
        slides = o.get('slides') or []
        cells = []
        for s in slides:
            bg = (f'<img class="sl-img" src="{img(s["image"])}" alt="" style="object-fit:{fit}">'
                  if s.get('image') and s['image'] in site.get('assets', {}) else '<span class="sl-img sl-blank"></span>')
            cap = ''
            if s.get('heading'):
                cap += f'<span class="sl-h">{esc(s["heading"])}</span>'
            if s.get('caption'):
                cap += f'<span class="sl-c">{esc(s["caption"])}</span>'
            if s.get('btn'):
                href = '#'; tgt = ''
                L = s.get('link') or ''
                if isinstance(L, str) and L.strip():
                    if L.startswith('wcpage:'):
                        pg = next((q for q in site['pages'] if q['id'] == L[7:]), None); href = pg['file'] if pg else '#'
                    else:
                        href = L; tgt = ' target="_blank" rel="noopener"'
                cap += f'<a class="sl-btn" href="{esc(href)}"{tgt}>{esc(s["btn"])}</a>'
            cell_cap = f'<span class="sl-cap">{cap}</span>' if cap else ''
            cells.append(f'<div class="sl-cell">{bg}{cell_cap}</div>')
        track = f'<div class="sl-track">{"".join(cells)}</div>'
        arrows = ''
        if o.get('arrows', True) and len(slides) > 1:
            arrows = (f'<button class="sl-nav sl-prev" aria-label="Previous slide">&#8249;</button>'
                      f'<button class="sl-nav sl-next" aria-label="Next slide">&#8250;</button>')
        dots = ''
        if o.get('dots', True) and len(slides) > 1:
            dots = '<div class="sl-dots">' + ''.join(
                f'<button class="sl-dot" aria-label="Go to slide {i + 1}"></button>' for i in range(len(slides))) + '</div>'
        auto = int((o.get('interval', 5) or 5) * 1000) if (o.get('auto', True) and len(slides) > 1) else 0
        # Blind/venetian transition: cells cross-fade in place instead of sliding; a "full width"
        # slider breaks out of the fixed canvas to span the browser viewport. Both are opt-in and
        # backward-compatible (default slide/non-full behave exactly as before).
        trans = o.get('trans', 'slide')
        slide_cls = ' obj-slider' + (' sl-full' if o.get('full') else '') + (' sl-fade' if trans == 'blind' else '')
        script = ''
        if len(slides) > 1:
            # Pure-vanilla carousel: translateX track, dots/arrows, auto-advance (pausable on
            # hover), and touch-swipe. Scoped to this slider via currentScript.parentNode so no
            # id is needed (keeps the publish `lift` class+style pass and responsive #oN ids intact).
            # A blind/fade slider stacks cells and toggles a .sl-on class (CSS cross-fades opacity);
            # a sliding slider translates the track. go() branches on the data-trans flag so the one
            # shared script serves both.
            script = (f'<script>(function(){{var r=document.currentScript.parentNode;if(!r)return;'
                      'var tk=r.querySelector(".sl-track"),cells=r.querySelectorAll(".sl-cell"),'
                      'dots=r.querySelectorAll(".sl-dot"),n=cells.length,i=0,t=null,'
                      'fade=r.classList.contains("sl-fade");'
                      'function go(k){i=(k+n)%n;if(fade){cells.forEach(function(c,j){c.classList.toggle("sl-on",j===i)})}'
                      'else{tk.style.transform="translateX("+(-i*100)+"%)"}'
                      'dots.forEach(function(d,j){d.classList.toggle("on",j===i)})}'
                      'var pv=r.querySelector(".sl-prev"),nx=r.querySelector(".sl-next");'
                      'if(pv)pv.addEventListener("click",function(){go(i-1);rs()});'
                      'if(nx)nx.addEventListener("click",function(){go(i+1);rs()});'
                      'dots.forEach(function(d,j){d.addEventListener("click",function(){go(j);rs()})});'
                      f'var MS={auto};function rs(){{if(!MS)return;clearInterval(t);t=setInterval(function(){{go(i+1)}},MS)}}'
                      'r.addEventListener("mouseenter",function(){clearInterval(t)});'
                      'r.addEventListener("mouseleave",rs);'
                      'var sx=0;r.addEventListener("touchstart",function(e){sx=e.touches[0].clientX},{passive:true});'
                      'r.addEventListener("touchend",function(e){var dx=e.changedTouches[0].clientX-sx;'
                      'if(Math.abs(dx)>40){go(i+(dx<0?1:-1));rs()}},{passive:true});'
                      'go(0);rs();})();</script>')
        return (f'<div class="obj{slide_cls}" style="{st}"{anim_attr(o)}>'
                f'{track}{arrows}{dots}{script}</div>')
    elif t == 'paypal':
        # PayPal's own hosted-button form — posts to PayPal, no server of ours needed.
        mode = o.get('mode', 'buynow')
        cmd = dict((m[0], m[2]) for m in PAYPAL_MODES).get(mode, '_xclick')
        label = dict((m[0], m[1]) for m in PAYPAL_MODES).get(mode, 'Buy Now')
        cur = (o.get('currency') or 'GBP').upper()
        st += (f"display:flex;align-items:center;justify-content:center;"
               f"font-family:{css_font(o.get('font', 'Noto Sans'))};")
        hosted = (o.get('hosted') or '').strip()
        biz = (o.get('business') or '').strip()
        fields = [f'<input type="hidden" name="cmd" value="{esc(cmd)}">']
        if hosted:
            # A hosted button id supersedes the itemised fields (PayPal stores the item server-side).
            fields = ['<input type="hidden" name="cmd" value="_s-xclick">',
                      f'<input type="hidden" name="hosted_button_id" value="{esc(hosted)}">']
        else:
            fields.append(f'<input type="hidden" name="business" value="{esc(biz)}">')
            fields.append(f'<input type="hidden" name="currency_code" value="{esc(cur)}">')
            if o.get('item'):
                fields.append(f'<input type="hidden" name="item_name" value="{esc(o["item"])}">')
            amt = (o.get('amount') or '').strip()
            if mode == 'donate':
                if amt: fields.append(f'<input type="hidden" name="amount" value="{esc(amt)}">')
            else:
                fields.append(f'<input type="hidden" name="amount" value="{esc(amt or "0.00")}">')
        btn_cls = 'pp-donate' if mode == 'donate' else 'pp-buy'
        inner = (''.join(fields) +
                 f'<button type="submit" class="pp-btn {btn_cls}">'
                 f'<span class="pp-logo">PayPal</span> {esc(label)}</button>')
        return (f'<form class="obj obj-paypal" style="{st}" '
                f'action="https://www.paypal.com/cgi-bin/webscr" method="post" '
                f'target="_blank" rel="noopener"{anim_attr(o)}>{inner}</form>')
    elif t == 'rotator':
        # A headline that cycles a list of phrases. The static text + the first phrase are
        # in the markup (so a no-JS visitor and search engines see real content); a tiny
        # scoped script fades/slides through the rest. prefers-reduced-motion freezes it.
        st += text_css(dict(o, bold=o.get('bold', True))) + box_css(o)
        st += f"display:flex;align-items:center;--rtacc:{o.get('accent', '#2a7d6b')};"
        phrases = [p for p in (o.get('phrases') or []) if (p or '').strip()] or ['']
        eff = 'fade' if o.get('effect', 'fade') == 'fade' else 'slide'
        data = json.dumps(phrases, ensure_ascii=False)
        ms = int(max(0.4, o.get('interval', 2.2)) * 1000)
        pre = esc(o.get('prefix') or ''); suf = esc(o.get('suffix') or '')
        inner = (f'<span class="rt-line">{pre}<span class="rt-word rt-{eff}">{esc(phrases[0])}</span>{suf}</span>')
        script = ''
        if len(phrases) > 1:
            script = ('<script>(function(){var r=document.currentScript.parentNode;if(!r)return;'
                      'var el=r.querySelector(".rt-word"),p=' + data + f',i=0,MS={ms};'
                      'if(window.matchMedia&&window.matchMedia("(prefers-reduced-motion:reduce)").matches)return;'
                      'setInterval(function(){el.classList.add("rt-out");setTimeout(function(){'
                      'i=(i+1)%p.length;el.textContent=p[i];el.classList.remove("rt-out")},260)},MS)})();</script>')
        return f'<div class="obj obj-rotator" style="{st}"{anim_attr(o)}>{inner}{script}</div>'
    elif t == 'accordion':
        # Accessible FAQ list: each item is a <button aria-expanded> that toggles its panel.
        # One-open mode is handled in JS by closing the others; markup/CSS stay the same.
        st += text_css(o) + box_css(o)
        st += (f"--acacc:{o.get('accent', '#2a7d6b')};--accard:{o.get('cardbg', '#ffffff')};overflow-y:auto;")
        items = o.get('items') or []
        openfirst = bool(o.get('openfirst'))
        rows = []
        for i, it in enumerate(items):
            op = openfirst and i == 0
            rows.append(
                f'<div class="ac-item">'
                f'<button type="button" class="ac-q" aria-expanded="{"true" if op else "false"}">'
                f'<span>{esc(it.get("q", ""))}</span><span class="ac-ic" aria-hidden="true">+</span></button>'
                f'<div class="ac-a"{"" if op else " hidden"}><div class="ac-ap">{clean_html(it.get("a", ""), site, img)}</div></div>'
                f'</div>')
        multi = '1' if o.get('multi') else '0'
        script = ('<script>(function(){var r=document.currentScript.parentNode;if(!r)return;'
                  f'var multi={multi},qs=r.querySelectorAll(".ac-q");'
                  'qs.forEach(function(q){q.addEventListener("click",function(){'
                  'var open=q.getAttribute("aria-expanded")==="true",pan=q.nextElementSibling;'
                  'if(!multi&&!open){qs.forEach(function(o){if(o!==q){o.setAttribute("aria-expanded","false");'
                  'o.nextElementSibling.hidden=true}})}'
                  'q.setAttribute("aria-expanded",open?"false":"true");pan.hidden=open})})})();</script>')
        return f'<div class="obj obj-accordion" style="{st}"{anim_attr(o)}>{"".join(rows)}{script}</div>'
    elif t == 'skills':
        # Labelled progress bars that animate from 0 to their value when scrolled into view.
        # Each bar carries data-value; a scoped observer sets the width on first sight (and a
        # reduced-motion / no-IO fallback jumps straight to the value).
        st += text_css(o) + box_css(o)
        st += (f"--skacc:{o.get('accent', '#2a7d6b')};--sktrack:{o.get('track', '#e4e9ec')};"
               f"--skh:{int(o.get('height', 18))}px;display:flex;flex-direction:column;justify-content:center;gap:12px;")
        showpct = bool(o.get('showpct', True))
        rows = []
        for b in (o.get('bars') or []):
            pct = max(0, min(100, int(b.get('pct', 0))))
            pctl = f'<span class="sk-pct">{pct}%</span>' if showpct else ''
            rows.append(f'<div class="sk-row"><div class="sk-top"><span class="sk-label">{esc(b.get("label", ""))}</span>{pctl}</div>'
                        f'<div class="sk-track"><div class="sk-fill" data-value="{pct}" style="width:0%"></div></div></div>')
        script = ('<script>(function(){var r=document.currentScript.parentNode;if(!r)return;'
                  'var fills=r.querySelectorAll(".sk-fill");'
                  'function run(){fills.forEach(function(f){f.style.width=f.getAttribute("data-value")+"%"})}'
                  'if(window.matchMedia&&window.matchMedia("(prefers-reduced-motion:reduce)").matches||!("IntersectionObserver"in window)){run();return}'
                  'var io=new IntersectionObserver(function(es){es.forEach(function(en){if(en.isIntersecting){run();io.disconnect()}})},{threshold:.3});'
                  'io.observe(r)})();</script>')
        return f'<div class="obj obj-skills" style="{st}"{anim_attr(o)}>{"".join(rows)}{script}</div>'
    elif t == 'imgzoom':
        # A picture that magnifies a region on hover/touch. Lens mode shows a round loupe
        # following the pointer; zoom mode scales the whole image under the cursor. A scoped
        # script positions the background; it degrades to a plain picture with no JS.
        st += box_css(o) + 'overflow:hidden;'
        fit = {'cover': 'cover', 'contain': 'contain', 'stretch': 'fill'}.get(o.get('fit', 'cover'), 'cover')
        mode = o.get('mode', 'lens')
        if o.get('src'):
            src = img(o['src'])
            z = float(o.get('zoom', 2.4) or 2.4)
            inner = (f'<img class="iz-img" src="{esc(src)}" alt="" style="object-fit:{fit}">'
                     f'<span class="iz-lens" style="background-image:url({esc(src)})"></span>')
            script = ('<script>(function(){var r=document.currentScript.parentNode;if(!r)return;'
                      'var im=r.querySelector(".iz-img"),ln=r.querySelector(".iz-lens"),'
                      f'mode="{mode}",Z={z:g};'
                      'function at(e){var t=(e.touches&&e.touches[0])||e,b=r.getBoundingClientRect();'
                      'var x=(t.clientX-b.left)/b.width,y=(t.clientY-b.top)/b.height;'
                      'x=Math.max(0,Math.min(1,x));y=Math.max(0,Math.min(1,y));'
                      'if(mode==="zoom"){im.style.transformOrigin=(x*100)+"% "+(y*100)+"%";im.style.transform="scale("+Z+")"}'
                      'else{ln.style.display="block";ln.style.left=(x*b.width)+"px";ln.style.top=(y*b.height)+"px";'
                      'ln.style.backgroundSize=(b.width*Z)+"px "+(b.height*Z)+"px";'
                      'ln.style.backgroundPosition="-"+(x*b.width*Z-ln.offsetWidth/2)+"px -"+(y*b.height*Z-ln.offsetHeight/2)+"px"}}'
                      'function off(){im.style.transform="";ln.style.display="none"}'
                      'r.addEventListener("mousemove",at);r.addEventListener("mouseleave",off);'
                      'r.addEventListener("touchmove",function(e){at(e);e.preventDefault()},{passive:false});'
                      'r.addEventListener("touchend",off)})();</script>')
            return f'<div class="obj obj-imgzoom iz-{mode}" style="{st}"{anim_attr(o)}>{inner}{script}</div>'
        st += 'background:#dde2e5;'
        return f'<div class="obj obj-imgzoom" style="{st}"{anim_attr(o)}></div>'
    elif t == 'spin360':
        # Drag (or auto-spin) through an ordered sequence of frames to rotate a product.
        # All frames are in the markup (stacked, one visible); the script shows the frame
        # matching the drag offset. No frames → a hint box.
        st += box_css(o) + 'overflow:hidden;position:absolute;'
        fit = {'cover': 'cover', 'contain': 'contain', 'stretch': 'fill'}.get(o.get('fit', 'contain'), 'contain')
        frames = [k for k in (o.get('frames') or []) if k in site.get('assets', {})]
        if frames:
            imgs = ''.join(f'<img class="sp-f" src="{img(k)}" alt="" style="object-fit:{fit};opacity:{1 if i == 0 else 0}">'
                           for i, k in enumerate(frames))
            auto = int(o.get('speed', 90)) if o.get('auto') else 0
            script = ('<script>(function(){var r=document.currentScript.parentNode;if(!r)return;'
                      'var fs=r.querySelectorAll(".sp-f"),n=fs.length,i=0,dragging=false,sx=0,si=0,t=null;'
                      'function show(k){k=((k%n)+n)%n;if(k===i)return;fs[i].style.opacity=0;i=k;fs[i].style.opacity=1}'
                      f'var AUTO={auto};function spin(){{if(AUTO)t=setInterval(function(){{show(i+1)}},AUTO)}}'
                      'function stop(){clearInterval(t);t=null}'
                      'function down(e){dragging=true;stop();sx=((e.touches&&e.touches[0])||e).clientX;si=i}'
                      'function move(e){if(!dragging)return;var x=((e.touches&&e.touches[0])||e).clientX;'
                      'show(si+Math.round((x-sx)/(r.clientWidth/n)))}'
                      'function up(){dragging=false;spin()}'
                      'r.addEventListener("mousedown",down);window.addEventListener("mousemove",move);window.addEventListener("mouseup",up);'
                      'r.addEventListener("touchstart",down,{passive:true});r.addEventListener("touchmove",function(e){move(e);e.preventDefault()},{passive:false});'
                      'r.addEventListener("touchend",up);'
                      'if(window.matchMedia&&window.matchMedia("(prefers-reduced-motion:reduce)").matches)AUTO=0;spin()})();</script>')
            return (f'<div class="obj obj-spin360" style="{st}"{anim_attr(o)}>{imgs}'
                    f'<span class="sp-hint">&#8634; drag to rotate</span>{script}</div>')
        return f'<div class="obj obj-spin360" style="{st}"{anim_attr(o)}><span class="sp-hint">360° viewer — add frames</span></div>'
    elif t == 'bgvideo':
        # A muted autoplay-loop <video> as a section background, with an overlay tint, a poster
        # fallback and content (heading/caption/button) on top. Self-contained; no server.
        st += box_css(o) + 'overflow:hidden;position:absolute;'
        ov = max(0, min(100, int(o.get('overlay', 40))))
        st += f"--bvov:{ov / 100:g};--bvtint:{o.get('tint', '#000000')};--bvacc:{o.get('accent', '#2a7d6b')};--bvink:{o.get('ink', '#ffffff')};--bvfont:{css_font(o.get('font', 'Noto Sans'))};"
        vsrc = img(o['src']) if (o.get('src') and o['src'] in site.get('assets', {})) else (o.get('url') or '')
        poster = img(o['poster']) if (o.get('poster') and o['poster'] in site.get('assets', {})) else ''
        posat = f' poster="{esc(poster)}"' if poster else ''
        # MIME type for the <source> so the browser knows how to play it (from the asset
        # data-URI when embedded, else guessed from the URL's extension).
        vtype = ''
        if o.get('src') and o['src'] in site.get('assets', {}):
            _m = re.match(r'data:(video/[a-z0-9+.\-]+);base64,', site['assets'][o['src']])
            if _m: vtype = f' type="{_m.group(1)}"'
        elif vsrc:
            _ext = os.path.splitext(vsrc.split('?')[0])[1].lstrip('.').lower()
            _mm = {'mp4': 'video/mp4', 'webm': 'video/webm', 'ogv': 'video/ogg', 'mov': 'video/quicktime'}.get(_ext)
            if _mm: vtype = f' type="{_mm}"'
        vid = (f'<video class="bv-v" autoplay muted loop playsinline preload="auto"{posat}>'
               f'<source src="{esc(vsrc)}"{vtype}></video>' if vsrc
               else (f'<span class="bv-v" style="background:#1b2227 url({esc(poster)}) center/cover"></span>' if poster
                     else '<span class="bv-v" style="background:#1b2227"></span>'))
        cap = ''
        if o.get('heading'): cap += f'<span class="bv-h">{esc(o["heading"])}</span>'
        if o.get('caption'): cap += f'<span class="bv-c">{esc(o["caption"])}</span>'
        if o.get('btn'):
            href = '#'; tgt = ''
            L = (o.get('btnlink') or '').strip()
            if L.startswith('wcpage:'):
                pg = next((q for q in site['pages'] if q['id'] == L[7:]), None); href = pg['file'] if pg else '#'
            elif L:
                href = L; tgt = ' target="_blank" rel="noopener"'
            cap += f'<a class="bv-btn" href="{esc(href)}"{tgt}>{esc(o["btn"])}</a>'
        content = f'<span class="bv-cap">{cap}</span>' if cap else ''
        return (f'<div class="obj obj-bgvideo" style="{st}"{anim_attr(o)}>{vid}'
                f'<span class="bv-tint"></span>{content}</div>')
    elif t == 'popupform':
        # A button that opens a modal dialog carrying a contact form. The form reuses the
        # same submission wiring as the Form object (Netlify / Formspree / mailto). Closes
        # on backdrop / Esc; accessible (role=dialog, aria-modal, focus to the panel).
        st += f"display:flex;align-items:center;justify-content:center;font-family:{css_font(o.get('font', 'Noto Sans'))};"
        st += text_css(dict(o, align='center')) + box_css(o)
        pid = 'pf-' + (o.get('id') or uid())
        send = o.get('send', 'netlify')
        fname = re.sub(r'[^A-Za-z0-9_-]+', '-', (o.get('formname') or 'popup-contact')).strip('-') or 'popup-contact'
        fl = ''
        for i, fld in enumerate(o.get('fields', [])):
            big = any(k in fld.lower() for k in ('message', 'help', 'comment', 'enquiry', 'details'))
            nm = re.sub(r'[^a-z0-9]+', '_', fld.lower()).strip('_') or f'field{i}'
            ctl = (f'<textarea name="{nm}"></textarea>' if big
                   else f'<input name="{nm}" type="{"email" if "email" in fld.lower() else "text"}">')
            fl += f'<label>{esc(fld)}{ctl}</label>'
        btn = f'<button type="submit">{esc(o.get("submit", "Send"))}</button>'
        if send == 'netlify':
            hidden = f'<input type="hidden" name="form-name" value="{esc(fname)}">'
            formtag = (f'<form name="{esc(fname)}" method="post" data-netlify="true" netlify-honeypot="bot-field">'
                       f'{hidden}<p hidden><label>Leave blank: <input name="bot-field"></label></p>{fl}{btn}</form>')
        elif send == 'formspree' and (o.get('formspree') or '').strip():
            formtag = f'<form action="{esc((o.get("formspree") or "").strip())}" method="post">{fl}{btn}</form>'
        elif send == 'email' and (o.get('email') or '').strip():
            formtag = (f'<form action="mailto:{esc((o.get("email") or "").strip())}" method="post" '
                       f'enctype="text/plain">{fl}{btn}</form>')
        else:
            formtag = (f'<form method="post" action="#" '
                       f'onsubmit="alert(\'Connect this form to a form handler (Popup form editor).\');return false">{fl}{btn}</form>')
        modal = (f'<div class="pf-overlay" id="{pid}" role="dialog" aria-modal="true" aria-label="{esc(o.get("title") or "Contact")}" style="--pfacc:{o.get("accent", "#2a7d6b")}">'
                 f'<div class="pf-panel"><button type="button" class="pf-close" aria-label="Close">&times;</button>'
                 f'<h3 class="pf-title">{esc(o.get("title") or "Get in touch")}</h3>{formtag}</div></div>')
        script = ('<script>(function(){var r=document.currentScript.parentNode;if(!r)return;'
                  f'var ov=document.getElementById("{pid}"),b=r.querySelector(".pf-open");'
                  'function open(){ov.classList.add("on");var f=ov.querySelector("input,textarea,button");if(f)f.focus()}'
                  'function close(){ov.classList.remove("on")}'
                  'b.addEventListener("click",open);ov.querySelector(".pf-close").addEventListener("click",close);'
                  'ov.addEventListener("click",function(e){if(e.target===ov)close()});'
                  'document.addEventListener("keydown",function(e){if(e.key==="Escape")close()})})();</script>')
        return (f'<div class="obj obj-popupform" style="{st}"{anim_attr(o)}>'
                f'<button type="button" class="pf-open">{esc(o.get("label") or "Contact us")}</button>{modal}{script}</div>')
    elif t == 'backtotop':
        # A droppable floating "back to top" button (there is also a site-level option). It is
        # position:fixed, appears after scrolling past `after` px, and smooth-scrolls to the top.
        st += f"--btacc:{o.get('accent', '#2a7d6b')};--btink:{o.get('ink', '#ffffff')};"
        lbl = esc(o.get('label') or '')
        arrow = lbl or '&#8593;'
        after = int(o.get('after', 400))
        pos = 'left' if o.get('pos') == 'left' else 'right'
        script = ('<script>(function(){var r=document.currentScript.parentNode;if(!r)return;'
                  f'var A={after};function on(){{r.classList.toggle("bt-show",(window.scrollY||document.documentElement.scrollTop)>A)}}'
                  'window.addEventListener("scroll",on,{passive:true});on();'
                  'r.querySelector(".bt-btn").addEventListener("click",function(){'
                  'var rm=window.matchMedia&&window.matchMedia("(prefers-reduced-motion:reduce)").matches;'
                  'window.scrollTo({top:0,behavior:rm?"auto":"smooth"})})})();</script>')
        return (f'<div class="obj obj-backtotop bt-{pos}" style="{st}"{anim_attr(o)}>'
                f'<button type="button" class="bt-btn" aria-label="Back to top">{arrow}</button>{script}</div>')
    elif t == 'pageflip':
        # A flip-book / page-turning viewer. All pages are in the markup as plain <img> (so a
        # no-JS visitor and search engines see every page); a scoped script shows the current
        # leaf and animates a CSS-3D rotateY turn around the spine. Single or double spread,
        # optional auto-play. Fully self-contained — no library, no external references.
        st += box_css(o) + 'overflow:hidden;position:absolute;'
        st += (f"--pffill:{o.get('fill', '#2b2b2b')};--pfacc:{o.get('accent', '#2a7d6b')};"
               f"--pffit:{ {'cover': 'cover', 'contain': 'contain', 'stretch': 'fill'}.get(o.get('fit', 'contain'), 'contain') };")
        pages = [k for k in (o.get('pages') or []) if k in site.get('assets', {})]
        double = o.get('spread', 'double') == 'double'
        cls = 'obj-pageflip' + (' pf-double' if double else ' pf-single')
        if not pages:
            return (f'<div class="obj {cls}" style="{st}"{anim_attr(o)}>'
                    f'<span class="pf-empty">Page flip — add the book pages</span></div>')
        srcs = [img(k) for k in pages]
        data = json.dumps(srcs, ensure_ascii=False)
        per = 2 if double else 1          # pages shown per spread
        auto = int(max(1.0, float(o.get('speed', 5.0)) or 5.0) * 1000) if o.get('auto') else 0
        # Hidden source list (all pages, real content for no-JS + crawlers). The script lifts
        # these into the live leaf/turn layers.
        hidden = ''.join(f'<img class="pf-src" src="{esc(s)}" alt="Page {i + 1}" hidden>' for i, s in enumerate(srcs))
        stage = ('<div class="pf-stage"><div class="pf-leaf">'
                 + ('<div class="pf-half pf-left"></div><div class="pf-half pf-right"></div>' if double
                    else '<div class="pf-half pf-right"></div>')
                 + ('<div class="pf-spine"></div>' if double else '')
                 + '<div class="pf-turn" aria-hidden="true"><div class="pf-face pf-front"><img alt=""></div>'
                   '<div class="pf-face pf-back"><img alt=""></div></div>'
                 + '</div>')
        nav = ('<div class="pf-nav">'
               '<button type="button" class="pf-prev pf-btn" aria-label="Previous page">&#8249;</button>'
               '<span class="pf-count" aria-live="polite"></span>'
               '<button type="button" class="pf-next pf-btn" aria-label="Next page">&#8250;</button></div>')
        script = ('<script>(function(){var r=document.currentScript.parentNode;if(!r)return;'
                  f'var P={data},PER={per},AUTO={auto},DBL={1 if double else 0},'
                  'leaf=r.querySelector(".pf-leaf"),L=r.querySelector(".pf-left"),Rh=r.querySelector(".pf-right"),'
                  'turn=r.querySelector(".pf-turn"),tf=turn.querySelector(".pf-front img"),tb=turn.querySelector(".pf-back img"),'
                  'prev=r.querySelector(".pf-prev"),next=r.querySelector(".pf-next"),cnt=r.querySelector(".pf-count"),'
                  'n=P.length,spreads=Math.ceil(n/PER),s=0,busy=false,timer=null;'
                  'function pg(i){return (i>=0&&i<n)?P[i]:""}'
                  'function setImg(el,src){if(src){el.src=src;el.parentNode.style.visibility="visible"}else{el.removeAttribute("src");el.parentNode.style.visibility="hidden"}}'
                  'function render(){var base=s*PER;if(DBL){setImg(L.firstChild||L.appendChild(new Image()),pg(base));'
                  'setImg(Rh.firstChild||Rh.appendChild(new Image()),pg(base+1))}'
                  'else{setImg(Rh.firstChild||Rh.appendChild(new Image()),pg(base))}'
                  'prev.disabled=(s<=0);next.disabled=(s>=spreads-1);'
                  'cnt.textContent=DBL?((base+1)+(n>base+1?("-"+(base+2)):"")+" / "+n):((base+1)+" / "+n)}'
                  'function sizeTurn(){var h=leaf.clientHeight,halfw=leaf.clientWidth/(DBL?2:1);'
                  'turn.style.height=h+"px";turn.style.width=halfw+"px"}'
                  'var rm=window.matchMedia&&window.matchMedia("(prefers-reduced-motion:reduce)").matches;'
                  'function go(dir){if(busy)return;var ns=s+dir;if(ns<0||ns>=spreads)return;busy=true;sizeTurn();'
                  'var halfw=leaf.clientWidth/(DBL?2:1);'
                  'if(dir>0){turn.style.left=(DBL?halfw:0)+"px";turn.style.transformOrigin="left center";'
                  'setImg(tf,pg(s*PER+(DBL?1:0)));setImg(tb,pg(ns*PER));}'
                  'else{turn.style.left="0px";turn.style.transformOrigin="right center";'
                  'setImg(tf,pg(s*PER));setImg(tb,pg(ns*PER+(DBL?1:0)));}'
                  'turn.style.display="block";turn.classList.add("pf-instant");'
                  'turn.style.transform="rotateY(0deg)";void turn.offsetWidth;turn.classList.remove("pf-instant");'
                  'if(rm){finish()}else{turn.style.transform="rotateY("+(dir>0?-180:180)+"deg)";'
                  'var done=false;function finish2(){if(done)return;done=true;finish()}'
                  'turn.addEventListener("transitionend",finish2,{once:true});setTimeout(finish2,700)}'
                  'function finish(){s=ns;turn.style.display="none";turn.style.transform="rotateY(0deg)";render();busy=false}}'
                  'prev.addEventListener("click",function(){stop();go(-1)});'
                  'next.addEventListener("click",function(){stop();go(1)});'
                  'r.addEventListener("keydown",function(e){if(e.key==="ArrowLeft"){stop();go(-1)}else if(e.key==="ArrowRight"){stop();go(1)}});'
                  'r.tabIndex=0;'
                  'function start(){if(AUTO&&!rm&&spreads>1){timer=setInterval(function(){if(s>=spreads-1){s=-1;render();}go(1)},AUTO)}}'
                  'function stop(){if(timer){clearInterval(timer);timer=null}}'
                  'window.addEventListener("resize",sizeTurn);sizeTurn();render();start()})();</script>')
        return (f'<div class="obj {cls}" style="{st}"{anim_attr(o)}>'
                f'<div class="pf-book">{stage}{hidden}</div>{nav}{script}</div>')
    elif t == 'beforeafter':
        # Two images stacked; a draggable divider wipes between them. Both images are real
        # <img> in the markup (so no-JS and crawlers see them); a scoped script drags the seam.
        # No-JS fallback: the 'after' image fills the frame (the before-wrap sits above it).
        st += box_css(o) + 'overflow:hidden;position:absolute;'
        vertical = o.get('orient', 'horizontal') == 'vertical'
        fit = {'cover': 'cover', 'contain': 'contain', 'stretch': 'fill'}.get(o.get('fit', 'cover'), 'cover')
        start = max(0, min(100, int(o.get('start', 50))))
        st += f"--bapos:{start}%;--baacc:{o.get('accent', '#ffffff')};--bafit:{fit};"
        bsrc = img(o['before']) if (o.get('before') and o['before'] in site.get('assets', {})) else ''
        asrc = img(o['after']) if (o.get('after') and o['after'] in site.get('assets', {})) else ''
        cls = 'obj-beforeafter' + (' ba-vertical' if vertical else '')
        if not (bsrc or asrc):
            st += 'background:#1b2227;'
            return f'<div class="obj {cls}" style="{st}"{anim_attr(o)}></div>'
        labels = ''
        if o.get('labels', True):
            labels = (f'<span class="ba-lbl ba-lbl-before">{esc(o.get("beforelabel", "Before"))}</span>'
                      f'<span class="ba-lbl ba-lbl-after">{esc(o.get("afterlabel", "After"))}</span>')
        # The 'before' image inside the clipping wrapper must be as wide/tall as the whole
        # frame (not the wrapper) so it does not squash — the script keeps --bafull synced.
        afterimg = f'<img class="ba-img ba-after" src="{esc(asrc)}" alt="{esc(o.get("afterlabel", "After"))}">' if asrc else ''
        beforeimg = f'<img class="ba-img ba-before" src="{esc(bsrc)}" alt="{esc(o.get("beforelabel", "Before"))}">' if bsrc else ''
        script = ('<script>(function(){var r=document.currentScript.parentNode;if(!r)return;'
                  f'var V={1 if vertical else 0};'
                  'var wrap=r.querySelector(".ba-before-wrap"),bi=wrap&&wrap.querySelector(".ba-img"),'
                  'h=r.querySelector(".ba-handle");'
                  'function full(){if(bi){if(V){bi.style.height=r.clientHeight+"px";bi.style.width="100%"}'
                  'else{bi.style.width=r.clientWidth+"px";bi.style.height="100%"}}}'
                  'function set(pc){pc=Math.max(0,Math.min(100,pc));r.style.setProperty("--bapos",pc+"%")}'
                  'function at(e){var t=(e.touches&&e.touches[0])||e,b=r.getBoundingClientRect();'
                  'set(V?((t.clientY-b.top)/b.height*100):((t.clientX-b.left)/b.width*100))}'
                  'var drag=false;'
                  'function down(e){drag=true;at(e);e.preventDefault()}'
                  'function move(e){if(drag)at(e)}function up(){drag=false}'
                  'r.addEventListener("mousedown",down);window.addEventListener("mousemove",move);window.addEventListener("mouseup",up);'
                  'r.addEventListener("touchstart",down,{passive:false});r.addEventListener("touchmove",function(e){move(e);e.preventDefault()},{passive:false});window.addEventListener("touchend",up);'
                  'if(h){h.tabIndex=0;h.addEventListener("keydown",function(e){var p=parseFloat(r.style.getPropertyValue("--bapos"))||50;'
                  'if(e.key==="ArrowLeft"||e.key==="ArrowUp"){set(p-4);e.preventDefault()}else if(e.key==="ArrowRight"||e.key==="ArrowDown"){set(p+4);e.preventDefault()}})}'
                  'window.addEventListener("resize",full);full()})();</script>')
        return (f'<div class="obj {cls}" style="{st}"{anim_attr(o)}>{afterimg}'
                f'<div class="ba-before-wrap">{beforeimg}</div>'
                f'<div class="ba-divider"></div><div class="ba-handle" role="slider" aria-label="Reveal before / after" '
                f'aria-valuemin="0" aria-valuemax="100" aria-valuenow="{start}"></div>{labels}{script}</div>')
    elif t == 'lbgallery':
        # A thumbnail grid; clicking a thumb opens a shared full-screen overlay with prev/next,
        # keyboard (left/right/Esc), caption and an optional thumbnail strip. No-JS fallback:
        # each thumb is a plain <a> link to the full image, so it still opens.
        st += box_css(o) + 'position:absolute;'
        cols = max(1, int(o.get('cols', 3))); gap = int(o.get('gap', 8))
        fit = {'cover': 'cover', 'contain': 'contain', 'stretch': 'fill'}.get(o.get('fit', 'cover'), 'cover')
        st += f"--lgcols:{cols};--lggap:{gap}px;--lgfit:{fit};--lgrad:{o.get('radius', 4)}px;--lgacc:{o.get('accent', '#2a7d6b')};"
        keys = [k for k in (o.get('images') or []) if k in site.get('assets', {})]
        if not keys:
            return (f'<div class="obj obj-lbgallery" style="{st}"{anim_attr(o)}>'
                    f'<div class="lg-grid"></div></div>')
        caps = o.get('captions') or {}
        srcs = [img(k) for k in keys]
        capl = [str(caps.get(k, '') or '') for k in keys]
        thumbs = ''.join(
            f'<a class="lg-thumb" href="{esc(src)}" data-i="{i}"><img src="{esc(src)}" alt="{esc(capl[i])}" loading="lazy"></a>'
            for i, src in enumerate(srcs))
        data = json.dumps([dict(src=s, cap=capl[i]) for i, s in enumerate(srcs)], ensure_ascii=False)
        oid = 'lg-' + (o.get('id') or uid())
        showcaps = 1 if o.get('showcaps', o.get('showcaps', True)) else 0
        strip = 1 if o.get('strip', True) else 0
        overlay = (f'<div class="lg-overlay" id="{oid}" role="dialog" aria-modal="true" aria-label="Gallery">'
                   '<button type="button" class="lg-close" aria-label="Close">&times;</button>'
                   '<button type="button" class="lg-nav lg-prev" aria-label="Previous">&#8249;</button>'
                   '<div class="lg-stage"><img class="lg-big" src="" alt=""></div>'
                   '<button type="button" class="lg-nav lg-next" aria-label="Next">&#8250;</button>'
                   '<div class="lg-cap"></div><div class="lg-strip"></div></div>')
        script = ('<script>(function(){var r=document.currentScript.parentNode;if(!r)return;'
                  f'var D={data},CAP={showcaps},STRIP={strip},ov=document.getElementById("{oid}");if(!ov)return;'
                  'var big=ov.querySelector(".lg-big"),cap=ov.querySelector(".lg-cap"),strip=ov.querySelector(".lg-strip"),i=0;'
                  'if(STRIP){D.forEach(function(d,k){var t=new Image();t.src=d.src;t.setAttribute("data-i",k);'
                  't.addEventListener("click",function(){show(k)});strip.appendChild(t)})}else{strip.style.display="none"}'
                  'function show(k){i=(k+D.length)%D.length;big.src=D[i].src;big.alt=D[i].cap||"";'
                  'cap.textContent=CAP?(D[i].cap||""):"";cap.style.display=CAP?"":"none";'
                  'if(STRIP){Array.prototype.forEach.call(strip.children,function(c,n){c.className=n===i?"on":""})}}'
                  'function open(k){show(k);ov.classList.add("on");ov.querySelector(".lg-close").focus()}'
                  'function close(){ov.classList.remove("on")}'
                  'r.querySelectorAll(".lg-thumb").forEach(function(a){a.addEventListener("click",function(e){'
                  'e.preventDefault();open(parseInt(a.getAttribute("data-i"),10)||0)})});'
                  'ov.querySelector(".lg-prev").addEventListener("click",function(){show(i-1)});'
                  'ov.querySelector(".lg-next").addEventListener("click",function(){show(i+1)});'
                  'ov.querySelector(".lg-close").addEventListener("click",close);'
                  'ov.addEventListener("click",function(e){if(e.target===ov)close()});'
                  'document.addEventListener("keydown",function(e){if(!ov.classList.contains("on"))return;'
                  'if(e.key==="Escape")close();else if(e.key==="ArrowLeft")show(i-1);else if(e.key==="ArrowRight")show(i+1)})})();</script>')
        return (f'<div class="obj obj-lbgallery" style="{st}"{anim_attr(o)}>'
                f'<div class="lg-grid">{thumbs}</div>{overlay}{script}</div>')
    elif t == 'tabs':
        # A tabbed panel. All panes are in the markup; the script wires role=tab/tabpanel and
        # arrow-key navigation. A no-JS visitor gets every pane stacked with a heading (the
        # .tb-nojs class is removed by the script once JS runs).
        st += text_css(o) + box_css(o)
        st += f"--tbacc:{o.get('accent', '#2a7d6b')};--tbcard:{o.get('cardbg', '#ffffff')};--tbstroke:{o.get('stroke', '#d4dade')};"
        tabs = o.get('tabs') or []
        side = o.get('orient', 'top') == 'side'
        active = max(0, min(len(tabs) - 1, int(o.get('active', 0)))) if tabs else 0
        oid = 'tb-' + (o.get('id') or uid())
        cls = 'obj-tabs tb-nojs' + (' tb-side' if side else '')
        btns = []; panels = []
        for i, tb in enumerate(tabs):
            sel = 'true' if i == active else 'false'
            btns.append(f'<button type="button" role="tab" class="tb-tab" id="{oid}-t{i}" '
                        f'aria-controls="{oid}-p{i}" aria-selected="{sel}" tabindex="{0 if i == active else -1}">'
                        f'{esc(tb.get("title", "Tab"))}</button>')
            panels.append(f'<div role="tabpanel" class="tb-panel" id="{oid}-p{i}" aria-labelledby="{oid}-t{i}"'
                          f'{"" if i == active else " hidden"}>'
                          f'<h4>{esc(tb.get("title", "Tab"))}</h4>{clean_html(tb.get("body", ""), site, img)}</div>')
        script = ('<script>(function(){var r=document.currentScript.parentNode;if(!r)return;'
                  'r.classList.remove("tb-nojs");'
                  'var tabs=[].slice.call(r.querySelectorAll(".tb-tab")),pans=[].slice.call(r.querySelectorAll(".tb-panel"));'
                  'function sel(k){tabs.forEach(function(t,n){var on=n===k;t.setAttribute("aria-selected",on?"true":"false");'
                  't.tabIndex=on?0:-1;pans[n].hidden=!on});tabs[k].focus()}'
                  'tabs.forEach(function(t,n){t.addEventListener("click",function(){sel(n)});'
                  't.addEventListener("keydown",function(e){var k=null;'
                  'if(e.key==="ArrowRight"||e.key==="ArrowDown")k=(n+1)%tabs.length;'
                  'else if(e.key==="ArrowLeft"||e.key==="ArrowUp")k=(n-1+tabs.length)%tabs.length;'
                  'else if(e.key==="Home")k=0;else if(e.key==="End")k=tabs.length-1;'
                  'if(k!==null){sel(k);e.preventDefault()}})})})();</script>')
        return (f'<div class="obj {cls}" style="{st}"{anim_attr(o)}>'
                f'<div class="tb-list" role="tablist"{" aria-orientation=\"vertical\"" if side else ""}>{"".join(btns)}</div>'
                f'<div class="tb-panels">{"".join(panels)}</div>{script}</div>')
    elif t == 'ticker':
        # A horizontal scrolling strip. The items are duplicated so the CSS marquee loops
        # seamlessly (the duplicate is aria-hidden); prefers-reduced-motion drops the motion
        # and the duplicate (static wrapped list). No <marquee>. Speed = px/second → duration.
        st += box_css(o) + 'position:absolute;'
        st += (f"font-family:{css_font(o.get('font', 'Noto Sans'))};font-size:{o.get('size', 15)}px;"
               f"color:{o.get('color', '#ffffff')};--tkacc:{o.get('accent', '#2a7d6b')};")
        items = o.get('items') or []
        right = o.get('direction', 'left') == 'right'
        cls = 'obj-ticker' + (' tk-right' if right else '') + (' tk-pause' if o.get('pause', True) else '')
        if not items:
            return f'<div class="obj {cls}" style="{st}"{anim_attr(o)}><div class="tk-view"></div></div>'
        def _item(it, dup):
            txt = it.get('text', '') if isinstance(it, dict) else str(it)
            href = (it.get('href') or '').strip() if isinstance(it, dict) else ''
            inner_ = f'<a href="{esc(href)}">{esc(txt)}</a>' if href else esc(txt)
            return f'<span class="tk-item{" tk-dup" if dup else ""}">{inner_}</span>'
        seq = ''.join(_item(it, False) for it in items)
        dup = ''.join(_item(it, True) for it in items)
        label = f'<div class="tk-label">{esc(o["label"])}</div>' if (o.get('label') or '').strip() else ''
        # px/sec → seconds for one full loop (one copy width ~ items). We can't measure width
        # at publish, so the script sets the duration from the real measured width.
        speed = max(5, int(o.get('speed', 40)))
        script = ('<script>(function(){var r=document.currentScript.parentNode;if(!r)return;'
                  f'var mv=r.querySelector(".tk-move"),SPD={speed};'
                  'if(!mv)return;function dur(){var w=mv.scrollWidth/2;if(w>0)mv.style.setProperty("--tkdur",(w/SPD)+"s")}'
                  'if(window.matchMedia&&window.matchMedia("(prefers-reduced-motion:reduce)").matches)return;'
                  'dur();window.addEventListener("resize",dur)})();</script>')
        return (f'<div class="obj {cls}" style="{st}"{anim_attr(o)}>{label}'
                f'<div class="tk-view"><div class="tk-move">{seq}{dup}</div></div>{script}</div>')
    elif t == 'videoplayer':
        # A real HTML5 <video> with a poster + native controls. No Flash, no library. The
        # source may be an embedded asset (data-URI → copied file) or a pasted URL. No-JS: the
        # <video> element itself is the fallback (controls work without any script).
        responsive = bool(o.get('responsive', True))
        cls = 'obj-videoplayer' + (' vp-responsive' if responsive else '')
        st += box_css(o) + ('position:absolute;' if not responsive else '')
        vsrc = img(o['src']) if (o.get('src') and o['src'] in site.get('assets', {})) else (o.get('url') or '').strip()
        poster = img(o['poster']) if (o.get('poster') and o['poster'] in site.get('assets', {})) else ''
        if not vsrc:
            st += 'background:#000;'
            return f'<div class="obj {cls}" style="{st}"{anim_attr(o)}></div>'
        vtype = ''
        if o.get('src') and o['src'] in site.get('assets', {}):
            _m = re.match(r'data:(video/[a-z0-9+.\-]+);base64,', site['assets'][o['src']])
            if _m: vtype = f' type="{_m.group(1)}"'
        else:
            _ext = os.path.splitext(vsrc.split('?')[0])[1].lstrip('.').lower()
            _mm = {'mp4': 'video/mp4', 'webm': 'video/webm', 'ogv': 'video/ogg', 'mov': 'video/quicktime'}.get(_ext)
            if _mm: vtype = f' type="{_mm}"'
        attrs2 = ' playsinline preload="metadata"'
        if o.get('controls', True): attrs2 += ' controls'
        if o.get('autoplay'): attrs2 += ' autoplay muted'
        if o.get('loop'): attrs2 += ' loop'
        posat = f' poster="{esc(poster)}"' if poster else ''
        vid = (f'<video{attrs2}{posat}><source src="{esc(vsrc)}"{vtype}>'
               'Your browser does not support the video tag.</video>')
        return f'<div class="obj {cls}" style="{st}"{anim_attr(o)}>{vid}</div>'
    elif t == 'portfolio':
        # A filterable image grid. Every item is in the markup (so no-JS shows them all); the
        # script wires the filter buttons, toggling a .pg-hide class (CSS transition). Items may
        # link out, or open in the shared lightbox overlay. No-JS fallback: all items shown.
        st += text_css(o) + box_css(o) + 'position:absolute;'
        cols = max(1, int(o.get('cols', 3))); gap = int(o.get('gap', 10))
        fit = {'cover': 'cover', 'contain': 'contain', 'stretch': 'fill'}.get(o.get('fit', 'cover'), 'cover')
        st += f"--pgcols:{cols};--pggap:{gap}px;--pgfit:{fit};--pgrad:{o.get('radius', 6)}px;--pgacc:{o.get('accent', '#2a7d6b')};"
        items = [it for it in (o.get('items') or []) if it.get('image') in site.get('assets', {})]
        if not items:
            return f'<div class="obj obj-portfolio" style="{st}"{anim_attr(o)}><div class="pg-grid"></div></div>'
        cats = []
        for it in items:
            c = (it.get('cat') or '').strip()
            if c and c not in cats: cats.append(c)
        showtitles = bool(o.get('showtitles', True))
        uselb = bool(o.get('lightbox', True))
        oid = 'pf-' + (o.get('id') or uid())
        fbtns = [f'<button type="button" class="pg-fbtn" data-cat="*" aria-pressed="true">{esc(o.get("alllabel", "All"))}</button>']
        for c in cats:
            fbtns.append(f'<button type="button" class="pg-fbtn" data-cat="{esc(c)}" aria-pressed="false">{esc(c)}</button>')
        lb_overlay = ''
        srcs = [img(it['image']) for it in items]
        if uselb:
            data = json.dumps([dict(src=srcs[i], cap=(it.get('title') or '')) for i, it in enumerate(items)], ensure_ascii=False)
            lb_overlay = (f'<div class="lg-overlay" id="{oid}-lb" role="dialog" aria-modal="true" aria-label="Portfolio">'
                          '<button type="button" class="lg-close" aria-label="Close">&times;</button>'
                          '<button type="button" class="lg-nav lg-prev" aria-label="Previous">&#8249;</button>'
                          '<div class="lg-stage"><img class="lg-big" src="" alt=""></div>'
                          '<button type="button" class="lg-nav lg-next" aria-label="Next">&#8250;</button>'
                          '<div class="lg-cap"></div></div>')
        cells = []
        for i, it in enumerate(items):
            cat = esc((it.get('cat') or '').strip())
            title = f'<div class="pg-title">{esc(it.get("title", ""))}</div>' if (showtitles and it.get('title')) else ''
            imgtag = f'<img src="{esc(srcs[i])}" alt="{esc(it.get("title", ""))}" loading="lazy">'
            if uselb:
                inner_ = f'<div class="pg-wrap" data-i="{i}" role="button" tabindex="0">{imgtag}</div>'
            elif (it.get('href') or '').strip():
                inner_ = f'<a href="{esc((it.get("href") or "").strip())}" target="_blank" rel="noopener">{imgtag}</a>'
            else:
                inner_ = f'<div class="pg-wrap">{imgtag}</div>'
            cells.append(f'<figure class="pg-item" data-cat="{cat}">{inner_}{title}</figure>')
        lb_js = ''
        if uselb:
            lb_js = (f'var D={data},ov=document.getElementById("{oid}-lb");'
                     'if(ov){var big=ov.querySelector(".lg-big"),cap=ov.querySelector(".lg-cap"),vi=0;'
                     'function lshow(k){vi=(k+D.length)%D.length;big.src=D[vi].src;cap.textContent=D[vi].cap||""}'
                     'function lopen(k){lshow(k);ov.classList.add("on");ov.querySelector(".lg-close").focus()}'
                     'function lclose(){ov.classList.remove("on")}'
                     'r.querySelectorAll(".pg-wrap").forEach(function(wn){wn.addEventListener("click",function(){lopen(parseInt(wn.getAttribute("data-i"),10)||0)});'
                     'wn.addEventListener("keydown",function(e){if(e.key==="Enter"||e.key===" "){lopen(parseInt(wn.getAttribute("data-i"),10)||0);e.preventDefault()}})});'
                     'ov.querySelector(".lg-prev").addEventListener("click",function(){lshow(vi-1)});'
                     'ov.querySelector(".lg-next").addEventListener("click",function(){lshow(vi+1)});'
                     'ov.querySelector(".lg-close").addEventListener("click",lclose);'
                     'ov.addEventListener("click",function(e){if(e.target===ov)lclose()});'
                     'document.addEventListener("keydown",function(e){if(!ov.classList.contains("on"))return;'
                     'if(e.key==="Escape")lclose();else if(e.key==="ArrowLeft")lshow(vi-1);else if(e.key==="ArrowRight")lshow(vi+1)})}')
        script = ('<script>(function(){var r=document.currentScript.parentNode;if(!r)return;'
                  'var btns=[].slice.call(r.querySelectorAll(".pg-fbtn")),items=[].slice.call(r.querySelectorAll(".pg-item"));'
                  'function filter(cat){items.forEach(function(it){var m=(cat==="*"||it.getAttribute("data-cat")===cat);'
                  'it.classList.toggle("pg-hide",!m)});'
                  'btns.forEach(function(b){b.setAttribute("aria-pressed",b.getAttribute("data-cat")===cat?"true":"false")})}'
                  'btns.forEach(function(b){b.addEventListener("click",function(){filter(b.getAttribute("data-cat"))})});'
                  + lb_js +
                  '})();</script>')
        return (f'<div class="obj obj-portfolio" style="{st}"{anim_attr(o)}>'
                f'<div class="pg-filters">{"".join(fbtns)}</div>'
                f'<div class="pg-grid">{"".join(cells)}</div>{lb_overlay}{script}</div>')
    elif t == 'hitcounter':
        # Visitor/hit counter — server-free, two honest modes:
        #   'local'   — counts THIS BROWSER's visits via localStorage (NOT a global total).
        #   'service' — a GLOBAL count via a CountAPI-style GET (namespace+key); fetched + shown.
        # The number is written into the label where {n} appears (default "Visitors: {n}").
        cf = css_font(o.get('font', 'Noto Sans')); col = o.get('color', '#2b2b2b')
        weight = '700' if o.get('bold', True) else '400'
        st += (f"border-radius:{o.get('radius', 8):g}px;background:{o.get('fill', '#eef1f4')};"
               "display:flex;align-items:center;justify-content:center;box-sizing:border-box;padding:4px 10px;"
               f"font:{weight} {o.get('size', 16):g}px {cf};color:{col};")
        if o.get('strokeW', 0) > 0:
            st += f"border:{o.get('strokeW')}px solid {o.get('stroke', '#333333')};"
        label = o.get('label') or 'Visitors: {n}'
        parts = label.split('{n}', 1)
        pre, post = (esc(parts[0]), esc(parts[1])) if len(parts) == 2 else (esc(label) + ' ', '')
        digits = int(o.get('digits', 0) or 0)
        oid = 'hc' + re.sub(r'[^A-Za-z0-9]', '', str(o.get('id', '')))[:10]
        # The figure starts at the placeholder until JS updates it (no-JS visitors see the dash).
        inner_fig = f'<span class="hc-n" id="{oid}-n">—</span>'
        if o.get('mode') == 'service' and (o.get('namespace') or '').strip() and (o.get('key') or '').strip():
            api = (o.get('api') or 'https://api.countapi.xyz').rstrip('/')
            ns = re.sub(r'[^A-Za-z0-9_.\-]', '', (o.get('namespace') or '').strip())
            ky = re.sub(r'[^A-Za-z0-9_.\-]', '', (o.get('key') or '').strip())
            url = f'{api}/hit/{ns}/{ky}'
            # GLOBAL per-site hit (counts every page view across all visitors).
            script = (f'<script>(function(){{var e=document.getElementById("{oid}-n"),p={digits};'
                      f'fetch("{esc(url)}").then(function(r){{return r.json();}}).then(function(d){{'
                      'var v=(d&&d.value!=null)?d.value:0;e.textContent=p>0?String(v).padStart(p,"0"):String(v);'
                      '}).catch(function(){e.textContent="";});})();</script>')
        else:
            # LOCAL (honest): per-browser visit count via localStorage — NOT a global total.
            script = (f'<script>(function(){{var e=document.getElementById("{oid}-n"),p={digits},'
                      f'k="wc_hits_{oid}",v=0;try{{v=(parseInt(localStorage.getItem(k),10)||0)+1;'
                      'localStorage.setItem(k,v);}catch(_){v=1;}'
                      'e.textContent=p>0?String(v).padStart(p,"0"):String(v);})();</script>')
        return (f'<div class="obj obj-hitcounter" id="{oid}" style="{st}"{anim_attr(o)}>'
                f'<span>{pre}{inner_fig}{post}</span>{script}</div>')
    anc = sanitise_anchor(o.get('anchor_name') or '')
    anc_attr = f' data-anchor="{esc(anc)}"' if anc else ''
    cid, ccls, ccss, cattr = custom_obj_parts(o)
    st += ccss
    return (f'<{tag} class="obj obj-{t}{extra_cls}{ccls}" style="{st}"'
            f'{cid}{anc_attr}{attrs}{cattr}{anim_attr(o)}>{inner}</{tag}>')

def custom_obj_parts(o):
    """Advanced per-object HTML: a custom id, extra class list, inline CSS and arbitrary
    attributes a power user attaches via the Properties ▸ HTML section (X8 parity). Returns
    (id_attr, class_suffix, css_suffix, attr_suffix) ready to splice into the object tag.
    Everything is escaped; the attribute string is parsed as `name=value` per line (value
    optional), names restricted to a safe charset, so it cannot break out of the tag."""
    cid = (o.get('htmlid') or '').strip()
    id_attr = f' id="{esc(cid)}"' if cid else ''
    cls = (o.get('htmlclass') or '').strip()
    cls_suffix = (' ' + esc(cls)) if cls else ''
    css = (o.get('htmlcss') or '').strip().rstrip(';')
    css_suffix = (css + ';') if css else ''
    attr_suffix = ''
    for line in (o.get('htmlattrs') or '').splitlines():
        line = line.strip()
        if not line: continue
        if '=' in line:
            name, _, val = line.partition('=')
        else:
            name, val = line, ''
        name = re.sub(r'[^A-Za-z0-9:_-]', '', name.strip())
        if not name: continue
        val = val.strip().strip('"\'')
        attr_suffix += f' {name}="{esc(val)}"' if val else f' {name}'
    return id_attr, cls_suffix, css_suffix, attr_suffix

def _page_text(page):
    """Plain text of a page's text objects (tags stripped, whitespace tidied)."""
    return re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ',
                  ' '.join(o.get('html', '') for o in page.get('objects', []) if o.get('type') == 'text')))).strip()

# Small stop-word set for deriving a focus keyword from page text.
_SEO_STOP = set('the a an and or but of to in on at for with from by as is are was were be been '
                'this that these those it its it\'s you your we our they their he she his her i me my '
                'not no do does did can could will would should may might must have has had about into '
                'over under more most some any all each if then than so such up out off down who whom '
                'which what when where why how here there page site also them then just like get got one '
                'two will can’t don’t'.split())

def _seo_strip_meta(body):
    """Strip the Google-Sites 'posted <date> by <name> [ updated … ]' byline that
    begins most of the imported news pages, so the auto description starts on the
    real article text."""
    b = re.sub(r'^\s*posted\b[^\]]*\]\s*', '', body, flags=re.I)          # posted … [ updated … ]
    b = re.sub(r'^\s*posted\b.*?\bby\b\s+\S+(?:\s+\S+){0,3}\s*', '', b, flags=re.I)  # posted … by Name
    b = re.sub(r'^\s*(contributed by|by)\s+\S+(?:\s+\S+){0,3}\s*', '', b, flags=re.I)
    return b.strip()

def _auto_seo_fields(title, body, site_name, keep_title=''):
    """Heuristic SEO (no AI, instant): compelling title, a 120–160 char meta
    description from the page's own text, and a focus keyword. keep_title lets a
    caller preserve an existing hand-written title."""
    from collections import Counter
    # Drop a leading repeat of the page heading first, then strip any byline, so
    # the description doesn't start by echoing the title or the 'posted … by …'
    # metadata (which sits just under the title in reading order).
    clean = body
    t = title.strip()
    if t and clean[:len(t)].lower() == t.lower():
        clean = clean[len(t):].lstrip(' -–—:·|.').strip()
    clean = _seo_strip_meta(clean)
    # Description: first ~155 chars, cut at a word boundary, tidy trailing punctuation.
    desc = clean[:300].strip()
    if len(clean) > 155:
        cut = desc[:155]
        sp = cut.rfind(' ')
        if sp > 110: cut = cut[:sp]
        desc = cut.rstrip(' ,;:-') + '…'
    else:
        desc = desc.rstrip()
    # SEO title: page title, plus " | Site" when it still fits in ~60 chars.
    seo_title = (keep_title or '').strip()
    if not seo_title:
        seo_title = title.strip()
        if site_name and len(seo_title) + len(site_name) + 3 <= 60 and site_name.lower() not in seo_title.lower():
            seo_title = f'{seo_title} | {site_name}'
    # Focus keyword: most salient content word (title words weighted up).
    words = re.findall(r"[a-zA-Z][a-zA-Z'\-]{3,}", f'{title} {title} {clean}'.lower())
    freq = Counter(w for w in words if w not in _SEO_STOP and "'" not in w)
    keyword = freq.most_common(1)[0][0] if freq else ''
    return {'title': seo_title, 'description': desc, 'keyword': keyword}

def _ai_seo_fields(key, title, body, site_name, timeout=40):
    """AI SEO via OpenAI chat (needs an OpenAI key). Returns the same dict shape
    as _auto_seo_fields, or raises on any network/parse error so the caller can
    fall back to the heuristic."""
    import urllib.request, json as _json, ssl
    ctx = ssl.create_default_context()
    sysmsg = ('You are an SEO assistant. Given a web page, reply with ONLY a JSON object with keys '
              '"title", "description", "keyword". title = a compelling SEO title under 60 characters. '
              'description = a meta description between 120 and 160 characters, plain prose, no quotes. '
              'keyword = the single best focus keyphrase (1-4 words). No commentary.')
    usermsg = f'Website name: {site_name}\nPage heading: {title}\nPage text:\n{_seo_strip_meta(body)[:2000]}'
    payload = _json.dumps({'model': 'gpt-4o-mini',
                           'messages': [{'role': 'system', 'content': sysmsg},
                                        {'role': 'user', 'content': usermsg}],
                           'temperature': 0.4,
                           'response_format': {'type': 'json_object'}}).encode()
    req = urllib.request.Request('https://api.openai.com/v1/chat/completions', data=payload,
                                 headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        out = _json.loads(r.read())
    obj = _json.loads(out['choices'][0]['message']['content'])
    return {'title': (obj.get('title') or '').strip(),
            'description': (obj.get('description') or '').strip(),
            'keyword': (obj.get('keyword') or '').strip()}

def seo_head(site, page, img):
    """The page's SEO <head> block: effective title + all meta/OG/Twitter/
    canonical/robots/JSON-LD tags. Returns (effective_title, head_html).
    Falls back to the auto word-derived description so empty SEO publishes
    byte-for-byte as before (bar the title now coming from here)."""
    sseo = site.get('seo', {}) or {}
    pseo = page.get('seo', {}) or {}
    base = (sseo.get('base_url') or '').strip().rstrip('/')
    # Effective title: page override, else "{title} | {site name}"
    title = (pseo.get('title') or '').strip() or f'{page["title"]} | {site["name"]}'
    # Description: override, else auto from page words (same rule as before)
    desc = (pseo.get('description') or '').strip()
    if not desc:
        words = _page_text(page)
        if len(words) > 155: words = words[:152].rsplit(' ', 1)[0] + '…'
        desc = words
    out = []
    if desc: out.append(f'<meta name="description" content="{esc(desc)}">')
    # Byte-for-byte guard: when NOTHING SEO-related is configured (no site seo,
    # no page seo), emit only the description meta exactly as the old code did,
    # so unconfigured sites publish identically.
    configured = bool(sseo) or bool(pseo)
    if not configured:
        head = '\n'.join(out)
        return title, (head + '\n' if head else '')
    # Absolute OG image (needs a base_url to be absolute; skip otherwise)
    ogkey = (pseo.get('og_image') or sseo.get('og_image') or '').strip()
    og_abs = ''
    if ogkey:
        if re.match(r'https?://', ogkey):
            og_abs = ogkey
        elif base and ogkey in site.get('assets', {}):
            og_abs = base + '/' + img(ogkey).lstrip('/')
    page_url = (base + '/' + page['file']) if base else ''
    # Open Graph
    out.append('<meta property="og:type" content="website">')
    out.append(f'<meta property="og:title" content="{esc(title)}">')
    if desc: out.append(f'<meta property="og:description" content="{esc(desc)}">')
    if page_url: out.append(f'<meta property="og:url" content="{esc(page_url)}">')
    if base and site.get('name'): out.append(f'<meta property="og:site_name" content="{esc(site["name"])}">')
    if og_abs: out.append(f'<meta property="og:image" content="{esc(og_abs)}">')
    # Twitter card
    out.append('<meta name="twitter:card" content="summary_large_image">')
    tw = (sseo.get('twitter_site') or '').strip()
    if tw:
        if not tw.startswith('@'): tw = '@' + tw
        out.append(f'<meta name="twitter:site" content="{esc(tw)}">')
    out.append(f'<meta name="twitter:title" content="{esc(title)}">')
    if desc: out.append(f'<meta name="twitter:description" content="{esc(desc)}">')
    if og_abs: out.append(f'<meta name="twitter:image" content="{esc(og_abs)}">')
    # Canonical: explicit override, else base_url + file
    canon = (pseo.get('canonical') or '').strip() or page_url
    if canon: out.append(f'<link rel="canonical" href="{esc(canon)}">')
    # robots noindex
    if pseo.get('noindex'): out.append('<meta name="robots" content="noindex,nofollow">')
    # JSON-LD WebSite + Organization (home page only, needs org_name)
    org = (sseo.get('org_name') or '').strip()
    if org and page is site['pages'][0]:
        ld = {'@context': 'https://schema.org', '@graph': []}
        if base:
            ld['@graph'].append({'@type': 'WebSite', 'name': site.get('name', ''), 'url': base + '/'})
        ld['@graph'].append({'@type': (sseo.get('org_type') or 'Organization').strip() or 'Organization',
                             'name': org, **({'url': base + '/'} if base else {})})
        out.append(f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>')
    head = '\n'.join(out)
    return title, (head + '\n' if head else '')

def head_extra(site):
    """Site-wide custom <head> injection (v1.25): raw custom head code + GA4 gtag.
    Appended at the very end of every page's <head>. Returns '' when nothing set
    so unconfigured sites publish unchanged.

    - site['head_code']  : free-text RAW HTML (scripts, meta, verification tags) —
                           injected verbatim, by design (the user owns their site).
    - site['analytics_id']: a GA4 measurement id ("G-XXXX"); emits the standard
                           gtag.js snippet. The id is sanitised to [A-Za-z0-9-]
                           before it is ever interpolated into the markup, so a
                           hostile/garbled id can't break out of the attribute."""
    out = []
    ga = re.sub(r'[^A-Za-z0-9-]', '', (site.get('analytics_id') or '').strip())
    if ga:
        out.append(
            f'<script async src="https://www.googletagmanager.com/gtag/js?id={ga}"></script>\n'
            f'<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}'
            f'gtag("js",new Date());gtag("config","{ga}");</script>')
    raw = (site.get('head_code') or '').strip()
    if raw:
        out.append(raw)                          # RAW HTML, intentionally not escaped
    head = '\n'.join(out)
    return (head + '\n') if head else ''

def cookie_banner_html(site):
    """Self-contained cookie-consent banner (v1.25), injected before </body> on
    every page when site['cookie_consent']['enabled']. No external libraries: a
    fixed dark bar + Accept button + inline script that hides it and records the
    choice in localStorage['cc_ok'] so it stays dismissed on later visits.
    Returns '' when disabled."""
    cc = site.get('cookie_consent') or {}
    if not cc.get('enabled'): return ''
    text = esc(cc.get('text') or 'We use cookies to make this site work and to understand how it is used.')
    btn = esc(cc.get('button') or 'Accept')
    link = (cc.get('link') or '').strip()
    pos = 'top' if cc.get('pos') == 'top' else 'bottom'
    edge = 'top:0' if pos == 'top' else 'bottom:0'
    linkhtml = f' <a href="{esc(link)}" style="color:#9fd3ff">Privacy</a>' if link else ''
    return (
        f'<div id="cc-banner" style="position:fixed;left:0;right:0;{edge};z-index:2147483000;'
        f'display:none;background:#1b1f24;color:#eef1f4;padding:14px 18px;'
        f'font:14px/1.5 system-ui,-apple-system,Segoe UI,Arial,sans-serif;'
        f'box-shadow:0 0 20px rgba(0,0,0,.4)">'
        f'<div style="max-width:960px;margin:0 auto;display:flex;flex-wrap:wrap;'
        f'align-items:center;gap:12px;justify-content:space-between">'
        f'<span style="flex:1 1 260px">{text}{linkhtml}</span>'
        f'<button id="cc-ok" style="flex:0 0 auto;cursor:pointer;border:0;border-radius:6px;'
        f'background:#2a7d6b;color:#fff;padding:9px 20px;font:inherit;font-weight:600">{btn}</button>'
        f'</div></div>'
        f'<script>(function(){{var b=document.getElementById("cc-banner");'
        f'if(!b)return;try{{if(localStorage.getItem("cc_ok")){{return;}}}}catch(e){{}}'
        f'b.style.display="block";document.getElementById("cc-ok").onclick=function(){{'
        f'try{{localStorage.setItem("cc_ok","1");}}catch(e){{}}b.style.display="none";}};}})();</script>')

def protect_gate(site, page):
    """Basic access control for a protected page (v1.25). NOT real security: the
    full HTML (and so all page content) is downloadable by anyone — a client-side
    JS gate only DETERS CASUAL ACCESS, it does not keep a determined visitor out.
    We make that honest in the UI and in the emitted comment too.

    The password is never shipped in plaintext: we embed a SHA-256 hex of
    (salt + ':' + password) and compare against it in the browser via SubtleCrypto
    (with a tiny non-crypto fallback for non-secure contexts). On a match the real
    page content is revealed and the unlock is remembered in sessionStorage.

    Returns (head_css, overlay_html) to inject; ('','') when the page isn't
    protected. page_html hides the content with a body class until unlocked."""
    pr = page.get('protect') or {}
    pw = pr.get('password') or ''
    if not pr.get('enabled') or not pw: return '', ''
    salt = hashlib.sha256((site.get('name', '') + '|' + page.get('id', '') + '|cc-salt').encode('utf-8')).hexdigest()[:16]
    want = hashlib.sha256((salt + ':' + pw).encode('utf-8')).hexdigest()
    hint = esc(pr.get('hint') or '')
    key = 'pg_' + hashlib.sha256((page.get('id', '') + want).encode('utf-8')).hexdigest()[:12]
    hinthtml = f'<p id="pg-hint" style="color:#8a93a0;font-size:13px;margin:4px 0 0">{hint}</p>' if hint else ''
    css = ('<style>body.pg-locked>.pf-wrap,body.pg-locked>.pf-page{filter:blur(8px);'
           'pointer-events:none;user-select:none}</style>')
    # NOTE: client-side gate only — HTML is downloadable, this deters casual access, not real security.
    overlay = (
        f'<div id="pg-gate" style="position:fixed;inset:0;z-index:2147483600;'
        f'background:#11151a;display:flex;align-items:center;justify-content:center;'
        f'font:15px/1.5 system-ui,-apple-system,Segoe UI,Arial,sans-serif">'
        f'<form id="pg-form" style="background:#1b1f24;color:#eef1f4;padding:28px 26px;'
        f'border-radius:12px;max-width:340px;width:90%;box-shadow:0 10px 40px rgba(0,0,0,.5)">'
        f'<h2 style="margin:0 0 6px;font-size:18px">This page is protected</h2>'
        f'<p style="margin:0 0 14px;color:#9aa4b0;font-size:13px">Enter the password to view it.</p>'
        f'<input id="pg-pw" type="password" autofocus style="width:100%;box-sizing:border-box;'
        f'padding:11px 12px;border-radius:7px;border:1px solid #333b45;background:#0e1217;'
        f'color:#fff;font:inherit">'
        f'<p id="pg-err" style="color:#e8766a;font-size:13px;margin:8px 0 0;display:none">Wrong password.</p>'
        f'{hinthtml}'
        f'<button type="submit" style="margin-top:16px;width:100%;cursor:pointer;border:0;'
        f'border-radius:7px;background:#2a7d6b;color:#fff;padding:11px;font:inherit;font-weight:600">Unlock</button>'
        f'</form></div>'
        f'<script>/* Basic access control only — the page HTML is downloadable, so this'
        f' deters casual access, NOT a real secret. */(function(){{'
        f'var SALT="{salt}",WANT="{want}",KEY="{key}";'
        f'function reveal(){{var g=document.getElementById("pg-gate");if(g)g.remove();'
        f'document.body.classList.remove("pg-locked");}}'
        f'try{{if(sessionStorage.getItem(KEY)==="1"){{reveal();return;}}}}catch(e){{}}'
        f'function h(s){{if(window.crypto&&crypto.subtle){{return crypto.subtle.digest("SHA-256",'
        f'new TextEncoder().encode(s)).then(function(b){{return Array.from(new Uint8Array(b))'
        f'.map(function(x){{return x.toString(16).padStart(2,"0");}}).join("");}});}}'
        f'var h2=5381;for(var i=0;i<s.length;i++)h2=((h2<<5)+h2+s.charCodeAt(i))>>>0;'
        f'return Promise.resolve("fb"+h2.toString(16));}}'  # fallback hash tagged "fb" — won't match SHA-256 WANT
        f'var f=document.getElementById("pg-form");f.addEventListener("submit",function(ev){{'
        f'ev.preventDefault();var v=document.getElementById("pg-pw").value;'
        f'h(SALT+":"+v).then(function(hh){{if(hh===WANT){{try{{sessionStorage.setItem(KEY,"1");}}catch(e){{}}'
        f'reveal();}}else{{document.getElementById("pg-err").style.display="block";}}}});}});}})();</script>')
    return css, overlay

def page_html(site, page, img):
    m = next((x for x in site['masters'] if x['id'] == page['master']), site['masters'][0])
    objs = [o for o in page_objects(site, page) if not o.get('hidden')]
    fams = sorted({o.get('font') for o in objs if o.get('font') in GOOGLE})
    flink = ''
    if fams:
        q = '&'.join('family=' + f.replace(' ', '+') + ':ital,wght@0,400;0,700;1,400;1,700' for f in fams)
        flink = f'<link rel="preconnect" href="https://fonts.googleapis.com">\n<link rel="stylesheet" href="https://fonts.googleapis.com/css2?{q}&display=swap">\n'
    bg = page.get('bg') or m.get('bg') or site.get('bg') or '#fff'
    Hh = page.get('height') or site['height']
    # A run of 2+ small icon/button objects that sit side-by-side on one horizontal
    # band (e.g. a row of Facebook/X/LinkedIn icons) gets wrapped in <div class="obj-row">.
    # On desktop that wrapper is display:contents (zero effect — absolute positioning is
    # unchanged); on a phone the reflow lays the wrapper's children out as ONE shrinking
    # row instead of stacking them vertically. Only CONTIGUOUS objects are grouped, so the
    # 1:1 #oN ↔ objs mapping the mobile CSS relies on is preserved.
    def _rowable(o):
        return o.get('type') in ('picture', 'button') and o.get('w', 0) <= 220 and o.get('h', 0) <= 140
    # Same (y,x) ranking the mobile reflow uses for flex `order`; a row wrapper is given the
    # min rank of its members so the whole row sits where the icons were, not at the top.
    rank_of = {idx: rank for rank, idx in enumerate(sorted(range(len(objs)), key=lambda i: (objs[i]['y'], objs[i]['x'])))}
    inrun = {}
    i = 0
    while i < len(objs):
        j = i
        while j + 1 < len(objs):
            a, b = objs[j], objs[j + 1]
            same_band = abs((a['y'] + a.get('h', 0) / 2) - (b['y'] + b.get('h', 0) / 2)) <= max(28, 0.6 * max(a.get('h', 1), b.get('h', 1)))
            side_by_side = b['x'] >= a['x'] + a.get('w', 0) - 10          # b starts at/after a's right edge
            if _rowable(a) and _rowable(b) and same_band and side_by_side:
                j += 1
            else:
                break
        if j > i:
            for k in range(i, j + 1): inrun[k] = (i, j)
            i = j + 1
        else:
            i += 1
    pieces = []
    for k, o in enumerate(objs):
        r = inrun.get(k)
        if r and k == r[0]:
            ordr = min(rank_of[t] for t in range(r[0], r[1] + 1))
            pieces.append(f'<div class="obj-row" style="order:{ordr}">')
        pieces.append(obj_html(o, site, page, img))
        if r and k == r[1]: pieces.append('</div>')
    body = '\n'.join(pieces)
    # Lightbox overlay + script, added once per page, only if a lightbox image is present.
    lightbox = ''
    if any(o.get('type') == 'lightbox' and o.get('src') for o in objs):
        lightbox = (
            '<div id="lb-overlay" role="dialog" aria-modal="true">'
            '<span id="lb-close" aria-label="Close">&times;</span>'
            '<figure style="margin:0"><img id="lb-img" src="" alt=""><figcaption id="lb-cap"></figcaption></figure>'
            '</div>'
            '<script>(function(){var ov=document.getElementById("lb-overlay"),im=document.getElementById("lb-img"),'
            'cp=document.getElementById("lb-cap");function open(a){im.src=a.getAttribute("href");'
            'var c=a.getAttribute("data-caption")||"";cp.textContent=c;cp.style.display=c?"block":"none";'
            'ov.classList.add("on")}function close(){ov.classList.remove("on");im.src=""}'
            'document.querySelectorAll("a[data-lightbox]").forEach(function(a){a.addEventListener("click",'
            'function(e){e.preventDefault();open(a)})});ov.addEventListener("click",function(e){'
            'if(e.target!==im)close()});document.addEventListener("keydown",function(e){'
            'if(e.key==="Escape")close()});})();</script>')
    # Scroll-into-view animations: one shared IntersectionObserver, emitted once per page only
    # when an object opts in. It adds .in as each [data-animate] element scrolls into view, so
    # elements fade/slide/zoom up on scroll. prefers-reduced-motion is respected (the observer
    # bails out, and the CSS neutralises every rule), and a no-JS visitor still sees everything
    # (a final fallback reveals all after load).
    anim_js = ''
    if any((o.get('anim') or '').strip() for o in objs):
        anim_js = (
            '<script>(function(){var els=document.querySelectorAll("[data-animate]");'
            'if(!els.length)return;'
            'if(window.matchMedia&&window.matchMedia("(prefers-reduced-motion:reduce)").matches){'
            'els.forEach(function(e){e.classList.add("in")});return}'
            'if(!("IntersectionObserver"in window)){els.forEach(function(e){e.classList.add("in")});return}'
            'var io=new IntersectionObserver(function(es){es.forEach(function(en){'
            'if(en.isIntersecting){en.target.classList.add("in");io.unobserve(en.target)}})},'
            '{threshold:.12,rootMargin:"0px 0px -8% 0px"});'
            'els.forEach(function(e){io.observe(e)});'
            'window.addEventListener("load",function(){setTimeout(function(){'
            'els.forEach(function(e){e.classList.add("in")})},2600)});})();</script>')
    # --- Site-level add-ons (v1.18): back-to-top, snow, custom scrollbar -------
    # All three are opt-in via site[...] flags, emitted once per page only when enabled,
    # and self-contained. Snow and the back-to-top transition respect reduced-motion.
    extras_html, extras_css = [], []
    if site.get('backtotop'):
        bt = site.get('backtotop') or {}
        acc = bt.get('accent', '#2a7d6b'); ink = bt.get('ink', '#ffffff')
        pos = 'left' if bt.get('pos') == 'left' else 'right'
        after = int(bt.get('after', 400))
        extras_css.append(
            f'#site-top{{position:fixed;bottom:24px;{pos}:24px;z-index:900;width:50px;height:50px;border:0;'
            f'border-radius:50%;background:{acc};color:{ink};font-size:22px;font-weight:700;line-height:1;cursor:pointer;'
            'box-shadow:0 6px 20px rgba(0,0,0,.28);opacity:0;visibility:hidden;transform:translateY(12px);'
            'transition:opacity .25s ease,transform .25s ease}'
            '#site-top.on{opacity:1;visibility:visible;transform:none}'
            '@media(prefers-reduced-motion:reduce){#site-top{transition:none}}')
        extras_html.append(
            '<button id="site-top" type="button" aria-label="Back to top">&#8593;</button>'
            f'<script>(function(){{var b=document.getElementById("site-top"),A={after};'
            'function on(){b.classList.toggle("on",(window.scrollY||document.documentElement.scrollTop)>A)}'
            'window.addEventListener("scroll",on,{passive:true});on();'
            'b.addEventListener("click",function(){var rm=window.matchMedia&&window.matchMedia("(prefers-reduced-motion:reduce)").matches;'
            'window.scrollTo({top:0,behavior:rm?"auto":"smooth"})})})();</script>')
    if site.get('snow'):
        sn = site.get('snow') or {}
        col = sn.get('color', '#ffffff'); dens = int(sn.get('density', 60))
        extras_css.append('#snow-fx{position:fixed;inset:0;z-index:950;pointer-events:none}'
                          '@media(prefers-reduced-motion:reduce){#snow-fx{display:none}}')
        extras_html.append(
            '<canvas id="snow-fx" aria-hidden="true"></canvas>'
            '<script>(function(){if(window.matchMedia&&window.matchMedia("(prefers-reduced-motion:reduce)").matches)return;'
            'var c=document.getElementById("snow-fx"),x=c.getContext("2d"),W,Hh,'
            f'N={dens},COL="{esc(col)}",f=[];'
            'function sz(){W=c.width=innerWidth;Hh=c.height=innerHeight}sz();addEventListener("resize",sz);'
            'for(var i=0;i<N;i++)f.push({x:Math.random()*W,y:Math.random()*Hh,r:1+Math.random()*3,'
            's:.4+Math.random()*1.2,d:Math.random()*2*Math.PI});'
            'function draw(){x.clearRect(0,0,W,Hh);x.fillStyle=COL;x.beginPath();'
            'f.forEach(function(p){x.moveTo(p.x,p.y);x.arc(p.x,p.y,p.r,0,2*Math.PI)});x.fill();move()}'
            'function move(){f.forEach(function(p){p.d+=.01;p.y+=p.s;p.x+=Math.sin(p.d)*.6;'
            'if(p.y>Hh){p.y=-5;p.x=Math.random()*W}})}'
            'setInterval(draw,33)})();</script>')
    if site.get('scrollbar'):
        sb = site.get('scrollbar') or {}
        track = sb.get('track', '#eef1f4'); thumb = sb.get('thumb', '#2a7d6b'); wdt = int(sb.get('width', 12))
        extras_css.append(
            f'html{{scrollbar-width:thin;scrollbar-color:{thumb} {track}}}'
            f'::-webkit-scrollbar{{width:{wdt}px;height:{wdt}px}}'
            f'::-webkit-scrollbar-track{{background:{track}}}'
            f'::-webkit-scrollbar-thumb{{background:{thumb};border-radius:{wdt}px}}'
            f'::-webkit-scrollbar-thumb:hover{{filter:brightness(1.1)}}')
    extras_js = '\n'.join(extras_html)
    extras_css = '\n'.join(extras_css)
    # tidy: move each object's styling into the page's style block, keep the markup plain.
    # An object with a named anchor (data-anchor="…", emitted right after style=) keeps that
    # name as its id instead of the generated #oN; idmap[N] records the id each object ended
    # up with so the responsive mobile overrides below key off the same id. Objects with no
    # anchor are byte-identical to before (the optional group matches nothing).
    rules, n, idmap = [], [0], {}
    def lift(mm):
        n[0] += 1
        anc = sanitise_anchor(mm.group(4) or '') if mm.group(4) else ''
        oid = anc or f'o{n[0]}'
        idmap[n[0]] = oid
        rules.append(f'#{oid}{{{mm.group(3)}}}')
        return f'<{mm.group(1)} id="{oid}" class="{mm.group(2)}"'
    body = re.sub(r'<(div|a|nav|form) class="(obj [^"]*)" style="([^"]*)"(?: data-anchor="([^"]*)")?', lift, body)
    body = re.sub(r'<a>(.*?)</a>', r'\1', body, flags=re.S)                      # links that lead nowhere
    body = re.sub(r'<span>(.*?)</span>', r'\1', body, flags=re.S)
    body = body.replace('<img src=', '<img loading="lazy" decoding="async" src=')
    # SEO head block (title + description/OG/Twitter/canonical/robots/JSON-LD).
    # seo_head preserves the old auto word-derived description as its fallback,
    # so an unconfigured site publishes the same meta description as before.
    seo_title, seo = seo_head(site, page, img)
    # v1.25 publish-time injections, computed once and threaded into both templates:
    #   headx  = site-wide custom head code + GA4 gtag (end of <head>)
    #   cookie = cookie-consent banner + script (before </body>)
    #   gate_css / gate   = per-page basic-access-control overlay (css in <head>, overlay before </body>)
    #   body_cls = " class=\"pg-locked\"" so a protected page starts hidden until unlocked
    headx = head_extra(site)
    cookie = cookie_banner_html(site)
    gate_css, gate = protect_gate(site, page)
    body_cls = ' class="pg-locked"' if gate else ''
    bgpic = f' url({img(site["bgimage"])}) top left repeat' if site.get('bgimage') in site.get('assets', {}) else ''
    # Feed auto-discovery: one <link rel="alternate"> per News Feed hub so browsers
    # and readers find the RSS without hunting for the icon. Emitted on every page,
    # and only when an absolute base URL is set (same condition as the feed files).
    feedlinks = ''
    fbase = ((site.get('seo') or {}).get('base_url') or '').strip().rstrip('/')
    if fbase:
        seen, tags = set(), []
        for q in site['pages']:
            fobjs = page_objects(site, q)
            if not any(o.get('type') == 'newsfeed' for o in fobjs): continue
            fsrc = next((o.get('source') for o in fobjs if o.get('type') == 'newsfeed' and o.get('source')), None)
            fhub = next((r for r in site['pages'] if r['id'] == fsrc), q) if fsrc else q
            if fhub['file'] in seen: continue
            seen.add(fhub['file'])
            fstem = os.path.splitext(fhub['file'])[0]
            tags.append(f'<link rel="alternate" type="application/rss+xml" title="{esc(fhub.get("title") or site.get("name", ""))}" href="{esc(fbase + "/" + fstem + "-feed.xml")}">')
        if tags: feedlinks = '\n'.join(tags) + '\n'
    # Global smooth scrolling (opt-in via site['smooth']) — anchor jumps glide instead of
    # snapping. Disabled automatically for visitors who ask for reduced motion.
    smooth_css = ('\nhtml{scroll-behavior:smooth}\n@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}'
                  if site.get('smooth') else '')
    # --- Responsive publish (opt-in via site['responsive']) ---------------
    # The design stays a fixed-width, absolutely-positioned page; responsive
    # mode makes that whole page SCALE to fit any screen (so phones show the
    # full design shrunk-to-fit instead of a zoomed-in slice needing side-
    # scroll). Static mode is unchanged, byte-for-byte, when the flag is off.
    responsive = bool(site.get('responsive'))
    if responsive:
        viewport = 'width=device-width, initial-scale=1'
        # .pf-wrap is a full-width band; .pf-page is the fixed design, scaled by JS to
        # fill the window width — shrinking on narrow screens and growing on wide ones up
        # to MX (150%), after which it stays that size and is centred (so it never gets
        # absurdly large on big monitors). Centring is done by setting left, since the
        # scale transforms from the top-left corner.
        #
        # Below BRK the scale-to-fit model breaks down (a phone would shrink the whole
        # 970px design to thumbnail size), so instead the fixed canvas REFLOWS into a
        # single vertical column: .pf-page becomes a flexbox, every object goes full
        # width + auto height, and objects are re-sequenced top-to-bottom by their design
        # y-position via flex `order` (so the DOM is left untouched). The scale JS bails
        # out under BRK and clears its inline transform so the media query can take over.
        BRK = 760

        def _lum(c):
            """Relative luminance 0..1 of a #rgb/#rrggbb colour (0 if unparseable)."""
            mm = re.fullmatch(r'#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})', (c or '').strip())
            if not mm: return 0.0
            h = mm.group(1)
            if len(h) == 3: h = ''.join(ch * 2 for ch in h)
            r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
            return 0.2126 * r + 0.7152 * g + 0.0722 * b

        # #oN maps 1:1 to objs in order (lift() numbers them in emission order), so we can
        # emit per-object mobile overrides keyed by the same ids.
        mob = []
        for rank, idx in enumerate(sorted(range(len(objs)), key=lambda i: (objs[i]['y'], objs[i]['x']))):
            o = objs[idx]; N = idx + 1; t = o['type']
            # Cap each object at its design width so narrow text and small icons don't
            # balloon to full screen; wide objects still fill the viewport.
            r = f'order:{rank};max-width:{o["w"]:g}px;'
            if t == 'shape':
                r += 'display:none;'                                   # decorative framing — drop on mobile
            elif t in ('gallery', 'slider'):
                r += f'aspect-ratio:{o["w"]:g}/{o["h"]:g};'            # keep a box for the absolute-positioned slides
            elif t == 'youtube':
                r += 'aspect-ratio:16/9;'
            elif t in ('text', 'artistic', 'button') and not o.get('fill') and _lum(o.get('color', '#222')) > 0.62:
                # Light text that relied on a now-hidden backing shape for contrast —
                # give it its own dark chip so it stays legible.
                r += 'background:rgba(0,0,0,.55);padding:12px;border-radius:6px;'
            mob.append(f'#{idmap.get(N, "o" + str(N))}{{{r}}}')
        # The slide-in sidebar is tinted with the site's own background colour (so it reads
        # as part of the site, not a white slab); text/divider colours flip with its luminance.
        side_bg = site.get('bg') or bg or '#ffffff'
        dark_side = _lum(side_bg) <= 0.62
        side_fg = '#ffffff' if dark_side else '#1a1a1a'
        side_sub = 'rgba(255,255,255,.75)' if dark_side else '#555'
        side_line = 'rgba(255,255,255,.18)' if dark_side else 'rgba(0,0,0,.08)'
        mobile_css = (
            f'\n@media (max-width:{BRK}px){{'
            f'.pf-wrap{{overflow-x:visible}}'
            f'.pf-page{{position:static!important;left:auto!important;top:auto!important;width:100%!important;'
            f'height:auto!important;transform:none!important;overflow:visible!important;'
            f'display:flex;flex-direction:column;align-items:center}}'
            f'.obj{{position:relative!important;left:auto!important;top:auto!important;width:100%!important;'
            f'height:auto!important;margin:0 auto 14px!important;transform:none!important}}'
            f'.obj-picture img,.obj-line svg{{width:100%!important;height:auto!important}}'
            # Nav → hamburger sidebar on narrow screens.
            f'.obj-nav{{justify-content:flex-start!important;flex-wrap:nowrap!important;overflow:visible!important}}'
            f'.obj-nav .nav-burger{{display:inline-flex}}'
            f'.obj-nav .nav-links{{position:fixed;top:0;left:0;bottom:0;width:78%;max-width:320px;z-index:1000;'
            f'display:flex;flex-direction:column;flex-wrap:nowrap;align-items:stretch;gap:0;'
            f'background:{side_bg};color:{side_fg};box-shadow:2px 0 22px rgba(0,0,0,.35);padding:56px 0 24px;'
            f'overflow-y:auto;transform:translateX(-100%);transition:transform .25s ease}}'
            f'.obj-nav .nav-toggle:checked ~ .nav-links{{transform:none}}'
            f'.obj-nav .nav-links .nv{{position:static!important;width:100%}}'
            f'.obj-nav .nav-links .nv>a{{display:block;text-align:left;border-radius:0!important;color:{side_fg}!important;'
            f'box-shadow:none!important;background:transparent!important;padding:14px 22px;'
            f'border-bottom:1px solid {side_line}}}'
            f'.obj-nav .nav-links .nv>a.on{{background:var(--na)!important;color:var(--nai)!important}}'
            f'.obj-nav .nav-links .sub{{display:block;position:static;box-shadow:none;background:transparent;'
            f'padding:0;min-width:0}}'
            f'.obj-nav .nav-links .sub a{{padding:11px 22px 11px 40px;color:{side_sub};border-bottom:1px solid {side_line}}}'
            f'.obj-nav .nav-backdrop{{position:fixed;inset:0;background:rgba(0,0,0,.4);z-index:999}}'
            f'.obj-nav .nav-toggle:checked ~ .nav-backdrop{{display:block}}'
            # A detected icon/button row stays on ONE shrinking line instead of stacking.
            f'.obj-row{{display:flex!important;flex-flow:row nowrap;justify-content:center;align-items:center;'
            f'gap:12px;width:100%!important;margin:0 auto 14px!important}}'
            # width:auto drops the blanket 100%; the per-object #oN max-width (its design
            # width) still caps each icon, and flex-shrink lets them narrow only if the row
            # would otherwise overflow — so they always stay on one line.
            f'.obj-row>.obj{{position:relative!important;left:auto!important;top:auto!important;'
            f'width:auto!important;height:auto!important;margin:0!important;'
            f'flex:0 1 auto;min-width:0;transform:none!important}}'
            f'.obj-row>.obj img{{width:100%!important;height:auto!important}}'
            # News feed stays a bounded, self-scrolling box on phones (not a 60-card dump).
            f'.obj-newsfeed{{height:72vh!important;max-height:640px}}'
            + ''.join(mob) + '}')

        css = (f'html,body{{margin:0}}\nbody{{background:{site.get("bg") or bg}{bgpic}}}\n'
               f'.pf-wrap{{position:relative;width:100%;overflow-x:hidden}}\n'
               f'.pf-page{{position:absolute;top:0;left:0;width:{site["width"]}px;height:{Hh}px;background:{bg};'
               f'transform-origin:top left}}\n'
               + '\n'.join(rules) + mobile_css + smooth_css + ('\n' + extras_css if extras_css else ''))
        scale_js = (f'<script>(function(){{var W={site["width"]},MX=1.5,BRK={BRK},p=document.querySelector(".pf-page"),'
                    f'w=document.querySelector(".pf-wrap");function fit(){{var vw=w.clientWidth;'
                    f'if(vw<=BRK){{p.style.transform="";p.style.left="";w.style.height="";return}}'
                    f'var s=Math.min(vw/W,MX);p.style.transform="scale("+s+")";'
                    f'p.style.left=Math.max(0,(vw-W*s)/2)+"px";w.style.height=(p.offsetHeight*s)+"px"}}'
                    f'window.addEventListener("resize",fit);fit();}})();</script>')
        return (f'<!doctype html>\n<html lang="en-GB">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="{viewport}">\n'
                f'<meta name="color-scheme" content="light">\n'
                f'<title>{esc(seo_title)}</title>\n{seo}{feedlinks}<meta name="generator" content="{APP} {VERSION}">\n'
                f'{flink}<link rel="stylesheet" href="style.css">\n<style>\n{css}\n</style>\n{gate_css}{headx}</head>\n<body{body_cls}>\n'
                f'<div class="pf-wrap">\n<div class="pf-page">\n{body}\n</div>\n</div>\n{lightbox}\n{anim_js}\n{extras_js}\n{scale_js}\n{cookie}\n{gate}\n</body>\n</html>\n')
    # --- Static publish (default, fixed width) ----------------------------
    css = (f'body{{background:{site.get("bg") or bg}{bgpic}}}\n.pf-page{{width:{site["width"]}px;height:{Hh}px;background:{bg}}}\n'
           + '\n'.join(rules) + smooth_css + ('\n' + extras_css if extras_css else ''))
    return (f'<!doctype html>\n<html lang="en-GB">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width={site["width"]}">\n'
            f'<meta name="color-scheme" content="light">\n'
            f'<title>{esc(seo_title)}</title>\n{seo}<meta name="generator" content="{APP} {VERSION}">\n'
            f'{flink}<link rel="stylesheet" href="style.css">\n<style>\n{css}\n</style>\n{gate_css}{headx}</head>\n<body{body_cls}>\n'
            f'<div class="pf-page">\n{body}\n</div>\n{lightbox}\n{anim_js}\n{extras_js}\n{cookie}\n{gate}\n</body>\n</html>\n')

WEBSAFE_FONTS = {'arial', 'helvetica', 'helvetica neue', 'times new roman', 'times', 'georgia',
                 'courier new', 'courier', 'verdana', 'tahoma', 'trebuchet ms', 'segoe ui',
                 'sans-serif', 'serif', 'monospace', 'system-ui', 'ui-sans-serif'}

def _norm_fam(s):
    return re.sub(r'[^a-z0-9]', '', (s or '').lower())

def _fc_match(spec):
    """Resolve a fontconfig pattern to (family, file) via fc-match; None on failure."""
    try:
        out = subprocess.run(['fc-match', '-f', '%{family}|%{file}', spec],
                             capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return None
    if '|' not in out:
        return None
    fam, path = out.split('|', 1)
    return fam.strip(), path.strip()

def font_faces(site, folder, write_if_changed, written):
    """Self-host every installed, non-web-safe font the site uses, so the page looks the
    same in a visitor's browser. Returns the @font-face CSS ('' if none). A font that
    isn't installed on this machine has no file to ship, so it is skipped (keeps its
    fallback) and recorded in font_faces.skipped. Google families keep their <link>."""
    fams = set()
    for cont in site.get('masters', []) + site.get('pages', []):
        for o in cont.get('objects', []):
            if isinstance(o, dict) and o.get('font'):
                fams.add(o['font'])
    faces, skipped = [], []
    websafe = {_norm_fam(w) for w in WEBSAFE_FONTS}
    for fam in sorted(fams):
        if _norm_fam(fam) in websafe or fam in GOOGLE:
            continue
        base = _fc_match(fam)
        if not base or _norm_fam(base[0]) != _norm_fam(fam):
            skipped.append(fam); continue          # not installed here — nothing to ship
        os.makedirs(os.path.join(folder, 'fonts'), exist_ok=True)
        seen = set()
        for weight, style, spec in (('400', 'normal', fam), ('700', 'normal', fam + ':bold'),
                                    ('400', 'italic', fam + ':italic'), ('700', 'italic', fam + ':bold:italic')):
            r = _fc_match(spec)
            if not r or _norm_fam(r[0]) != _norm_fam(fam) or r[1] in seen:
                continue                            # missing or faux variant — the browser synthesises it
            seen.add(r[1])
            ext = (os.path.splitext(r[1])[1].lstrip('.') or 'ttf').lower()
            fmt = {'ttf': 'truetype', 'otf': 'opentype', 'ttc': 'truetype',
                   'woff2': 'woff2', 'woff': 'woff'}.get(ext, 'truetype')
            safe = re.sub(r'[^A-Za-z0-9._-]+', '-', fam).strip('-') + '-' + weight + ('i' if style == 'italic' else '') + '.' + ext
            try:
                with open(r[1], 'rb') as fh: blob = fh.read()
            except OSError:
                continue
            write_if_changed(os.path.join(folder, 'fonts', safe), blob, binary=True)
            written.append('fonts/' + safe)
            faces.append("@font-face{font-family:'%s';font-weight:%s;font-style:%s;font-display:swap;"
                         "src:url('fonts/%s') format('%s');}" % (fam, weight, style, safe, fmt))
    font_faces.skipped = skipped
    return '\n'.join(faces)

def publish_site(site, folder):
    os.makedirs(folder, exist_ok=True)
    written, imgs = [], {}
    def img(key):
        if key in imgs: return imgs[key]
        src = site['assets'].get(key, '')
        mt = re.match(r'data:image/([a-z0-9+]+);base64,', src)
        orig = site.get('assetnames', {}).get(key)
        if mt:
            ext = {'jpeg': 'jpg', 'svg+xml': 'svg'}.get(mt.group(1), mt.group(1))
            sub = 'images'; base = re.sub(r'[^A-Za-z0-9._-]+', '-', os.path.splitext(orig)[0]).strip('-') if orig else key
            name = f'images/{base or key}.{ext}'
        else:
            # Non-image (e.g. a background video / audio clip): keep the original name,
            # else coin one with an extension derived from the data-URI mime so browsers play it.
            mv = re.match(r'data:(?:video|audio)/([a-z0-9+.\-]+);base64,', src)
            vext = {'quicktime': 'mov', 'ogg': 'ogv', 'mpeg': 'mp3', 'mp4': 'mp4', 'webm': 'webm'}.get(mv.group(1), mv.group(1)) if mv else ''
            fallback = (key + ('.' + vext if vext else ''))
            sub = 'files'; name = 'files/' + re.sub(r'[^A-Za-z0-9._-]+', '-', orig or fallback)
        if name in imgs.values():
            stem, ext2 = os.path.splitext(name); name = f'{stem}-{key[:6]}{ext2}'
        os.makedirs(os.path.join(folder, sub), exist_ok=True)
        blob = base64.b64decode(src.split(',', 1)[1])
        # Watermark the PUBLISHED copy only (never site['assets']): decode the photo,
        # composite the mark, re-encode to the SAME format. Applies to real content
        # photos (min(w,h) >= 200px) — skips tiny icons, SVGs and non-image files.
        wm = site.get('watermark') or {}
        if wm.get('enabled') and mt and mt.group(1) not in ('svg+xml', 'gif'):
            _im = QImage(); _im.loadFromData(blob)
            if watermark_applies(_im):
                _marked = apply_watermark(_im, wm, site)
                _fmt = {'jpg': 'JPEG', 'jpeg': 'JPEG', 'png': 'PNG', 'webp': 'WEBP'}.get(ext, 'PNG')
                _ba = QByteArray(); _bf = QBuffer(_ba); _bf.open(QIODevice.WriteOnly)
                if _marked.save(_bf, _fmt): blob = bytes(_ba)
        dest = os.path.join(folder, name)
        try:
            with open(dest, 'rb') as fh: same = (fh.read() == blob)
        except FileNotFoundError:
            same = False
        if not same:
            with open(dest, 'wb') as fh: fh.write(blob)
        written.append(name); imgs[key] = name; return name
    # Incremental publish: only (re)write a file whose content has actually
    # changed. First publish writes everything; later ones touch only edits,
    # so re-uploading/syncing the folder transfers just the changes.
    def write_if_changed(path, text, binary=False):
        data = text if binary else text.encode('utf-8')
        try:
            with open(path, 'rb') as fh:
                if fh.read() == data: return False   # unchanged — leave it
        except FileNotFoundError:
            pass
        mode = 'wb'
        with open(path, mode) as fh: fh.write(data)
        return True

    changed_files = []
    faces = font_faces(site, folder, write_if_changed, written)
    css_path = os.path.join(folder, 'style.css')
    full_css = (faces + '\n' + PUBLISH_CSS) if faces else PUBLISH_CSS
    custom = (site.get('css') or '').strip()
    if custom: full_css += '\n\n/* ---- Custom CSS (Tools ▸ Custom CSS) ---- */\n' + custom + '\n'
    if write_if_changed(css_path, full_css): changed_files.append('style.css')
    written.append('style.css')
    pages_total = len(site['pages']); pages_changed = 0
    for p in site['pages']:
        fp = os.path.join(folder, p['file'])
        if write_if_changed(fp, page_html(site, p, img)):
            changed_files.append(p['file']); pages_changed += 1
        written.append(p['file'])
    # --- SEO site files: sitemap.xml (only with a base URL) + robots.txt -----
    base = ((site.get('seo') or {}).get('base_url') or '').strip().rstrip('/')
    if base:
        urls = ''.join(f'  <url><loc>{esc(base + "/" + p["file"])}</loc></url>\n' for p in site['pages'])
        sm = ('<?xml version="1.0" encoding="UTF-8"?>\n'
              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + urls + '</urlset>\n')
        if write_if_changed(os.path.join(folder, 'sitemap.xml'), sm): changed_files.append('sitemap.xml')
        written.append('sitemap.xml')
    robots = 'User-agent: *\nAllow: /\n' + (f'Sitemap: {base}/sitemap.xml\n' if base else '')
    if write_if_changed(os.path.join(folder, 'robots.txt'), robots): changed_files.append('robots.txt')
    written.append('robots.txt')
    # --- news.json: a machine-readable "database" of every news story, one entry
    # per hub page that carries a News Feed. Written whenever a feed exists; this
    # is the file Phase 2 ("Add News from a Link") and any external tool can read.
    hubs = []
    for p in site['pages']:
        if any(o.get('type') == 'newsfeed' for o in page_objects(site, p)):
            src = next((o.get('source') for o in page_objects(site, p) if o.get('type') == 'newsfeed' and o.get('source')), None)
            hub = next((q for q in site['pages'] if q['id'] == src), p) if src else p
            if hub['file'] not in [h['file'] for h in hubs]:
                hubs.append(hub)
    if hubs:
        feeds = {}
        for hub in hubs:
            feeds[hub['file']] = [
                {'title': it['title'], 'url': it['file'], 'date': it['date'],
                 'excerpt': it['excerpt'], 'image': (img(it['image']) if it['image'] else None)}
                for it in news_items_for(site, hub)]
        news = json.dumps({'feeds': feeds}, ensure_ascii=True, indent=1)
        if write_if_changed(os.path.join(folder, 'news.json'), news): changed_files.append('news.json')
        written.append('news.json')
        # --- RSS feed: one <hub-stem>-feed.xml per News Feed hub, so visitors can
        # subscribe in a reader. RSS needs absolute URLs, so only when a base URL is set.
        if base:
            import datetime as _dt
            _WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
            _RMO = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
            def _rfc822(iso):
                m = re.match(r'(\d{4})-(\d{2})-(\d{2})$', iso or '')
                if not m: return ''
                y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
                try: wd = _dt.date(y, mo, d).weekday()
                except ValueError: return ''
                return f'{_WD[wd]}, {d:02d} {_RMO[mo - 1]} {y} 00:00:00 +0000'
            chan_desc = esc((site.get('seo') or {}).get('description') or f'Latest news from {site.get("name", "")}')
            for hub in hubs:
                stem = os.path.splitext(hub['file'])[0]
                feed_url = f'{base}/{stem}-feed.xml'
                rows = []
                for it in news_items_for(site, hub):
                    link = f'{base}/{it["file"]}'
                    pd = _rfc822(it['date'])
                    rows.append('  <item>\n'
                                f'    <title>{esc(it["title"])}</title>\n'
                                f'    <link>{esc(link)}</link>\n'
                                f'    <guid isPermaLink="true">{esc(link)}</guid>\n'
                                + (f'    <pubDate>{pd}</pubDate>\n' if pd else '')
                                + f'    <description>{esc(it["excerpt"])}</description>\n'
                                '  </item>')
                rss = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                       '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n<channel>\n'
                       f'  <title>{esc(hub.get("title") or site.get("name", ""))}</title>\n'
                       f'  <link>{esc(base + "/" + hub["file"])}</link>\n'
                       f'  <description>{chan_desc}</description>\n'
                       f'  <atom:link href="{esc(feed_url)}" rel="self" type="application/rss+xml"/>\n'
                       + '\n'.join(rows) + '\n</channel>\n</rss>\n')
                fn = f'{stem}-feed.xml'
                if write_if_changed(os.path.join(folder, fn), rss): changed_files.append(fn)
                written.append(fn)
    publish_site.last_stats = {'pages_total': pages_total, 'pages_changed': pages_changed,
                               'changed_files': changed_files}
    return written


# ---- FTP / FTPS publish (WebPlus "Publish to host") -------------------------
# We upload a already-published folder tree to a web host via Python's stdlib
# ftplib (plain FTP or FTPS/TLS). No SFTP/SSH (that needs paramiko) — the dialog
# refuses SFTP with a clear note. The walker is factored out so it is testable
# with a mock FTP object: it walks `local_root`, creates each remote dir with
# mkd and sends each file with storbinary, under `remote_dir`.

def ftp_upload_tree(ftp, local_root, remote_dir='', progress=None):
    """Upload every file under `local_root` to `ftp` beneath `remote_dir`,
    creating directories as needed. `ftp` is any object exposing mkd/cwd/
    storbinary (ftplib.FTP/FTP_TLS or a mock). `progress(done, total, relpath)`
    is called per file. Returns the sorted list of remote paths uploaded."""
    remote_dir = (remote_dir or '').strip().strip('/')
    # Gather files first so we can report a total and upload deterministically.
    files = []
    for root, _dirs, names in os.walk(local_root):
        for nm in sorted(names):
            full = os.path.join(root, nm)
            rel = os.path.relpath(full, local_root).replace(os.sep, '/')
            files.append((full, rel))
    files.sort(key=lambda t: t[1])
    made = set(); sent = []
    def ensure_dir(path):
        # mkd each ancestor once; ignore "already exists" errors from the server.
        parts = [p for p in path.split('/') if p]
        cur = ''
        for part in parts:
            cur = (cur + '/' + part) if cur else part
            if cur in made: continue
            made.add(cur)
            try: ftp.mkd(cur)
            except Exception: pass   # dir already there (550) — harmless
    if remote_dir: ensure_dir(remote_dir)
    total = len(files)
    for i, (full, rel) in enumerate(files, 1):
        remote = (remote_dir + '/' + rel) if remote_dir else rel
        d = remote.rsplit('/', 1)[0] if '/' in remote else ''
        if d: ensure_dir(d)
        with open(full, 'rb') as fh:
            ftp.storbinary('STOR ' + remote, fh)
        sent.append(remote)
        if progress: progress(i, total, rel)
    return sorted(sent)

# ----------------------------------------------------------------------------
# Importing an existing website folder
# (Google Sites downloads, and ordinary HTML sites as a fallback)
# ----------------------------------------------------------------------------
from urllib.parse import unquote, urlsplit, parse_qs

FONT_SIZES = {'1': 10, '2': 13, '3': 16, '4': 18, '5': 24, '6': 32, '7': 48}
CSS_SIZES = {'xx-small': 9, 'x-small': 10, 'small': 13, 'medium': 16, 'large': 18, 'x-large': 24, 'xx-large': 32, 'smaller': 12, 'larger': 18}
SKIP_FILE = re.compile(r'^(google[0-9a-f]{6,}\.html|dewslider\.html|.*\.sitemap\.xml)$', re.I)
SKIP_DIRS = {'pagetemplates', 'system', '_files', 'css', 'js'}
ICON_WORDS = [('linkedin', 'LinkedIn'), ('facebook', 'Facebook'), ('twitter', 'Twitter'), ('youtube', 'YouTube'),
              ('google', 'Google'), ('rss', 'RSS'), ('feed', 'RSS'), ('mail', 'Email'), ('windows', 'Windows')]
MIME = {'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'png': 'image/png', 'gif': 'image/gif', 'webp': 'image/webp',
        'svg': 'image/svg+xml', 'pdf': 'application/pdf', 'zip': 'application/zip', 'doc': 'application/msword',
        'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'mp3': 'audio/mpeg', 'mp4': 'video/mp4',
        'bmp': 'image/bmp', 'tif': 'image/tiff', 'tiff': 'image/tiff', 'ico': 'image/x-icon'}

def css_px(v):
    v = (v or '').strip().lower().replace('!important', '').strip()
    if v in CSS_SIZES: return CSS_SIZES[v]
    m = re.match(r'^([\d.]+)\s*(px|pt|em|rem|%)?$', v)
    if not m: return None
    n = float(m.group(1)); u = m.group(2) or 'px'
    return max(6, round({'px': n, 'pt': n * 4 / 3, 'em': n * 16, 'rem': n * 16, '%': n * .16}[u]))

def parse_style(s):
    d = {}
    for part in (s or '').split(';'):
        if ':' in part:
            k, v = part.split(':', 1); d[k.strip().lower()] = v.strip()
    return d

def norm_color(v):
    v = (v or '').strip().lower()
    m = re.match(r'rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)', v)
    if m: return '#%02x%02x%02x' % tuple(min(255, int(x)) for x in m.groups())
    if re.match(r'^#[0-9a-f]{3}([0-9a-f]{3})?$', v): return v
    if re.match(r'^[a-z]+$', v) and v not in ('inherit', 'initial', 'transparent', 'currentcolor', 'none'): return v
    return None


class HtmlToBlocks:
    """Turns flowing HTML into blocks WEBcreator can lay out:
    ('text', html) · ('img', key, w, h, link, align) · ('hr',) · ('html', code, w, h)."""
    INLINE = {'span', 'font', 'b', 'strong', 'i', 'em', 'u', 'a', 'sub', 'sup', 'small', 'big', 'abbr', 'code', 'cite',
              'q', 's', 'strike', 'mark', 'label', 'nobr', 'wbr'}
    SKIP = {'script', 'style', 'noscript', 'object', 'embed', 'button', 'input', 'select', 'textarea', 'svg', 'head',
            'title', 'meta', 'link', 'map', 'area', 'canvas', 'audio', 'video', 'param'}

    def __init__(self, imgfn, linkfn):
        self.imgfn, self.linkfn = imgfn, linkfn
        self.blocks, self.paras, self.cur, self.stack, self.links = [], [], [], [], []
        self.align = None; self.ol = []

    def _open(self):
        if not self.cur: self.cur.append(''.join(o for o, _ in self.stack))

    def text(self, s):
        s = re.sub(r'\s+', ' ', s)
        if not self.cur:
            s = s.lstrip()
            if not s: return
        self._open(); self.cur.append(H.escape(s, quote=False))

    def inline(self, html):
        self._open(); self.cur.append(html)

    def flush_para(self):
        if not self.cur: return
        self.cur.append(''.join(c for _, c in reversed(self.stack)))
        h = ''.join(self.cur); self.cur = []
        h = re.sub(r'(?:\s*<br>)+\s*((?:</[a-z]+>\s*)*)$', r'\1', h)
        visible = re.sub(r'<[^>]+>|&nbsp;|\s', '', h)
        self.paras.append((self.align, h if visible else ''))

    def flush_text(self):
        self.flush_para()
        out, blank = [], True
        for al, h in self.paras:
            if not h:
                if not blank: out.append('<p>&nbsp;</p>')
                blank = True; continue
            blank = False
            out.append(f'<p align="{al}">{h}</p>' if al in ('center', 'right', 'justify') else f'<p>{h}</p>')
        while out and out[-1] == '<p>&nbsp;</p>': out.pop()
        if out: self.blocks.append(('text', ''.join(out)))
        self.paras = []

    def wrapper(self, el):
        st = parse_style(el.get('style')); css = []
        name = el.name; size = None
        if name == 'font' and el.get('size'): size = FONT_SIZES.get(el.get('size').strip().lstrip('+'))
        if 'font-size' in st: size = css_px(st['font-size']) or size
        if name == 'small': size = size or 12
        if name == 'big': size = size or 19
        if size: css.append(f'font-size:{size}px')
        col = norm_color(st.get('color') or (el.get('color') if name == 'font' else None))
        if col: css.append(f'color:{col}')
        fw = st.get('font-weight', '')
        if name in ('b', 'strong') or fw in ('bold', 'bolder', '600', '700', '800', '900'): css.append('font-weight:700')
        elif fw in ('normal', '400'): css.append('font-weight:400')
        if name in ('i', 'em', 'cite') or st.get('font-style') == 'italic': css.append('font-style:italic')
        if name == 'u' or 'underline' in st.get('text-decoration', ''): css.append('text-decoration:underline')
        if name in ('s', 'strike') or 'line-through' in st.get('text-decoration', ''): css.append('text-decoration:line-through')
        if name == 'sub': css.append('vertical-align:sub')
        if name == 'sup': css.append('vertical-align:super')
        return css

    def walk(self, el):
        from bs4 import NavigableString, Comment
        for ch in el.children:
            if isinstance(ch, Comment): continue
            if isinstance(ch, NavigableString): self.text(str(ch)); continue
            self.element(ch)

    def element(self, el):
        n = el.name
        st = parse_style(el.get('style'))
        if n in self.SKIP or st.get('display') == 'none': return
        if n == 'br': self.inline('<br>'); return
        if n == 'img': return self.image(el)
        if n == 'hr':
            self.flush_text(); self.blocks.append(('hr',)); return
        if n == 'iframe': return self.iframe(el)
        if n in self.INLINE:
            pushed = 0
            if n == 'a':
                href, link = self.linkfn(el.get('href'))
                self.links.append(link)
                if href:
                    self.stack.append((f'<a href="{H.escape(href)}">', '</a>')); pushed += 1
                    if self.cur: self.cur.append(self.stack[-1][0])
            css = self.wrapper(el)
            if css:
                self.stack.append((f'<span style="{";".join(css)}">', '</span>')); pushed += 1
                if self.cur: self.cur.append(self.stack[-1][0])
            self.walk(el)
            for _ in range(pushed):
                o, c = self.stack.pop()
                if self.cur: self.cur.append(c)
            if n == 'a': self.links.pop()
            return
        # block-level element
        self.flush_para()
        saved = self.align
        al = (st.get('text-align') or el.get('align') or '').lower()
        if al in ('left', 'center', 'right', 'justify'): self.align = None if al == 'left' else al
        if n == 'center': self.align = 'center'
        css = self.wrapper(el)
        hsize = {'h1': 32, 'h2': 26, 'h3': 21, 'h4': 18, 'h5': 16, 'h6': 14}.get(n)
        if hsize:
            css = [c for c in css if not c.startswith('font-size')] + [f'font-size:{hsize}px', 'font-weight:700']
        pushed = 0
        if css: self.stack.append((f'<span style="{";".join(css)}">', '</span>')); pushed = 1
        if n in ('ol', 'ul'): self.ol.append(0 if n == 'ol' else None)
        if n == 'li':
            if self.ol and self.ol[-1] is not None:
                self.ol[-1] += 1; self.text(f'{self.ol[-1]}. ')
            else: self.text('• ')
        if n == 'blockquote': self.stack.append(('<span style="font-style:italic">', '</span>')); pushed += 1
        self.walk(el)
        self.flush_para()
        if n in ('ol', 'ul'): self.ol.pop()
        for _ in range(pushed): self.stack.pop()
        if hsize: self.paras.append((None, ''))
        self.align = saved

    def image(self, el):
        key, w, h = self.imgfn(el.get('src'))
        st = parse_style(el.get('style'))
        aw = css_px(st.get('width')) or (int(el['width']) if (el.get('width') or '').isdigit() else None)
        ah = css_px(st.get('height')) or (int(el['height']) if (el.get('height') or '').isdigit() else None)
        if aw and ah: w, h = aw, ah
        elif aw and w and h: w, h = aw, round(h * aw / w)
        elif ah and w and h: w, h = round(w * ah / h), ah
        w, h = w or aw or 320, h or ah or 220
        link = next((l for l in reversed(self.links) if l), None)
        if w <= 72 and h <= 72:
            src = (el.get('src') or '').lower()
            label = next((lbl for k, lbl in ICON_WORDS if k in src), None) or (el.get('alt') or '').strip()
            if link and label: self.text(f' {label} ')
            return
        self.flush_text()
        self.blocks.append(('img', key, w, h, link, self.align))

    def iframe(self, el):
        src = el.get('src') or ''
        if 'gadgets/ifr' in src:
            q = parse_qs(urlsplit(src).fragment)
            src = (q.get('up_iframeURL') or [''])[0]
        if not src.startswith(('http://', 'https://', '//')): return
        w = int(el['width']) if (el.get('width') or '').isdigit() else 560
        h = int(el['height']) if (el.get('height') or '').isdigit() else 315
        self.flush_text()
        self.blocks.append(('html', f'<iframe src="{H.escape(src)}" width="{w}" height="{h}" style="border:0" allowfullscreen></iframe>', w, h))

    def convert(self, root):
        self.walk(root); self.flush_text(); return self.blocks


def import_site_folder(folder, progress=None, render=None):
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        raise RuntimeError('Importing needs Beautiful Soup.\nInstall it with:\n'
                           '  Arch/CachyOS:        sudo pacman -S --needed python-beautifulsoup4\n'
                           '  Debian/Ubuntu/Mint:  sudo apt install python3-bs4\n'
                           '  Fedora/openSUSE:     sudo dnf install python3-beautifulsoup4  (zypper on openSUSE)')
    folder = os.path.abspath(folder)
    paths = []
    for dp, dns, fns in os.walk(folder):
        dns[:] = sorted(d for d in dns if d.lower() not in SKIP_DIRS and not d.startswith('.'))
        for f in sorted(fns):
            if f.lower().endswith(('.html', '.htm')) and not SKIP_FILE.match(f): paths.append(os.path.join(dp, f))
    if not paths: raise RuntimeError('No web pages (.html files) were found in that folder.')

    def read(p):
        with open(p, 'rb') as fh: return BeautifulSoup(fh.read(), 'html.parser')

    def tick(i, n, msg):
        if progress and progress(i, n, msg) is False: raise RuntimeError('Import cancelled.')

    # first pass: titles and structure
    info = {}
    for i, p in enumerate(paths):
        tick(i, len(paths) * 2, f'Reading {os.path.relpath(p, folder)}')
        soup = read(p)
        main = soup.find(id='sites-canvas-main-content') or soup.find('main') or soup.find(id='content') or soup.body
        if main is None: continue
        pt = soup.find(id='sites-page-title')
        title = pt.get_text(' ', strip=True) if pt else ''
        full = soup.title.get_text(' ', strip=True) if soup.title else ''
        if not title: title = full.rsplit(' - ', 1)[0] if ' - ' in full else full
        if not title:
            h1 = soup.find('h1'); title = h1.get_text(' ', strip=True) if h1 else os.path.splitext(os.path.basename(p))[0]
        title = re.sub(r'\s+', ' ', title).strip()
        if not main.get_text(strip=True) and not main.find('img') and title.lower() not in ('home', 'index'): continue
        info[p] = dict(title=title, full=re.sub(r'\s+', ' ', full), soup=soup, main=main)
    if not info: raise RuntimeError('No pages with content were found in that folder.')

    def rel(src, href):
        path = unquote(urlsplit(href or '').path)
        if not path: return None
        return os.path.normpath(os.path.join(os.path.dirname(src), path))

    suffixes = [d['full'].rsplit(' - ', 1)[1] for d in info.values() if ' - ' in d['full']]
    name = max(set(suffixes), key=suffixes.count) if suffixes else os.path.basename(folder)
    home = next((p for p in (os.path.join(folder, 'home.html'), os.path.join(folder, 'index.html'))
                 if p in info and info[p]['title'].lower() != 'index'), None) \
        or next((p for p, d in info.items() if d['title'].lower() == 'home'), None) or next(iter(info))
    hs = info[home]['soup']
    top_nav = [rel(home, a.get('href')) for a in hs.select('.sites-header-nav a, #sites-chrome-header-horizontal-nav-container a') if a.get('href')]
    side_nav = [rel(home, a.get('href')) for a in hs.select('#sites-chrome-sidebar-left .sites-navigation a, #sites-chrome-sidebar-left .sites-sidebar-nav a') if a.get('href')]
    if not top_nav and not side_nav:
        nav_el = hs.find('nav')
        if nav_el: top_nav = [rel(home, a.get('href')) for a in nav_el.find_all('a', href=True)]
    top_nav = list(dict.fromkeys(p for p in top_nav if p in info))
    side_nav = list(dict.fromkeys(p for p in side_nav if p in info))
    logo_img = hs.select_one('#sites-header-title img, #logo-img-id')
    logo_src = logo_img.get('src') if logo_img else None

    # page order: menu pages first, each followed by its own sub-pages
    def parent_of(p):
        cand = os.path.dirname(p) + '.html'
        return cand if cand in info else None
    children = {p: [] for p in info}
    for p in info:
        par = parent_of(p)
        if par: children[par].append(p)
    order, placed = [], set()
    def place(p, level, nav):
        if p not in placed: order.append((p, level, nav)); placed.add(p)
    def place_sub(p):
        for c in sorted(children[p], key=lambda c: info[c]['title'].lower()):
            if c not in placed and c not in top_nav and c not in side_nav:
                place(c, 1, False); place_sub(c)
    for p in dict.fromkeys([home] + top_nav + side_nav):
        place(p, 0, True)
        if p != home: place_sub(p)
    for p in info:
        if p not in placed:
            par = parent_of(p)
            place(p, 1 if par and par in placed and par != home else 0, False); place_sub(p)

    s = base_site(name, width=960, height=900, bg='#eef1f4',
                  palette=['#3d85c6', '#1f4e79', '#eef1f4', '#ffffff', '#222222', '#e69138'])
    s['pages'] = []; s['assetnames'] = {}
    pid, used = {}, set()
    for p, level, nav in order:
        if p == home: fn = 'index.html'
        else:
            stem = re.sub(r'^home[/\\]', '', os.path.splitext(os.path.relpath(p, folder))[0])
            fn = slug(stem.replace(os.sep, '-'), used | {'index.html'})
        used.add(fn)
        pg = add_page(s, info[p]['title'], level, file=fn); pg['nav'] = nav; pid[p] = pg['id']

    file_cache = {}
    def add_file(path):
        if path in file_cache: return file_cache[path]
        try:
            with open(path, 'rb') as fh: data = fh.read()
        except OSError:
            file_cache[path] = None; return None
        ext = os.path.splitext(path)[1].lower().lstrip('.')
        key = add_asset(s, f'data:{MIME.get(ext, "application/octet-stream")};base64,' + base64.b64encode(data).decode())
        s['assetnames'][key] = os.path.basename(path); file_cache[path] = key; return key

    img_cache, missing = {}, set()
    def imgfn_for(src_page):
        def imgfn(src):
            if not src or src.startswith('data:') or re.match(r'^(https?:)?//', src): return None, 0, 0
            path = rel(src_page, src)
            if path in img_cache: return img_cache[path]
            res = (None, 0, 0)
            if path and os.path.isfile(path):
                from PySide6.QtGui import QImageReader
                sz = QImageReader(path).size()
                res = (add_file(path), sz.width() if sz.isValid() else 0, sz.height() if sz.isValid() else 0)
            else: missing.add(os.path.relpath(path, folder) if path else src)
            img_cache[path] = res; return res
        return imgfn

    def linkfn_for(src_page):
        def linkfn(href):
            if not href: return None, None
            href = href.strip()
            if href.startswith('#') or href.lower().startswith('javascript:'): return None, None
            if href.lower().startswith('mailto:'): return href, {'type': 'email', 'target': href[7:].split('?')[0]}
            if href.startswith('//'): href = 'https:' + href
            if re.match(r'^[a-z][a-z0-9+.-]*:', href, re.I): return href, {'type': 'url', 'target': href}
            path = rel(src_page, href)
            if not path: return None, None
            if path in pid: return 'wcpage:' + pid[path], {'type': 'page', 'target': pid[path]}
            if os.path.isfile(path):
                key = add_file(path)
                if key: return 'wcfile:' + key, {'type': 'file', 'target': key}
            return None, None
        return linkfn

    if render:
        layout_rendered(s, order, info, pid, home, imgfn_for, linkfn_for, render, lambda i, msg: tick(len(paths) + i * len(paths) // max(1, len(order)), len(paths) * 2, msg))
        s['_import_missing'] = sorted(missing)
        return s

    # master page laid out like the original: logo, top menu, side menu
    m = s['masters'][0]; m['bg'] = '#ffffff'
    y = 16
    key, lw, lh = imgfn_for(home)(logo_src) if logo_src else (None, 0, 0)
    if key and lw and lh:
        sc = min(1, 928 / lw, 220 / lh)
        m['objects'].append(mk('picture', 16, y, round(lw * sc), round(lh * sc), src=key, fit='contain',
                               link={'type': 'page', 'target': pid[home]}))
        y += round(lh * sc) + 12
    else:
        m['objects'].append(mk('artistic', 24, y + 8, 700, 48, html=f'<p>{H.escape(name)}</p>', size=34, color='#1f4e79'))
        y += 72
    if top_nav:
        ids = [pid[home]] + [pid[p] for p in top_nav if p != home]
        titles = [info[home]['title']] + [info[p]['title'] for p in top_nav if p != home]
        size, rows = 14, 1
        for size in (14, 13, 12):
            fm = QFontMetrics(qfont(dict(font=SANS, size=size)))
            if sum(fm.horizontalAdvance(t) + 28 for t in titles) + 6 * (len(titles) - 1) <= 928: break
        else:
            fm = QFontMetrics(qfont(dict(font=SANS, size=size))); rw, rows = 0, 1
            for t in titles:
                wi = fm.horizontalAdvance(t) + 28
                if rw and rw + 6 + wi > 928: rows += 1; rw = 0
                rw += (6 if rw else 0) + wi
        nh = rows * (fm.height() + 16) + (rows - 1) * 6
        m['objects'].append(mk('nav', 16, y, 928, max(40, nh), style='tabs', size=size, color='#1f4e79', accent='#3d85c6', pages=ids))
        y += max(40, nh) + 12
    content_x, content_w, side_bottom = 24, 912, y
    if side_nav:
        ids = [pid[p] for p in side_nav]
        nh = len(ids) * (QFontMetrics(qfont(dict(font=SANS, size=13))).height() + 22)
        m['objects'].append(mk('shape', 16, y, 196, nh + 24, fill='#eef1f4', radius=6))
        m['objects'].append(mk('nav', 28, y + 12, 172, nh, style='pills', orient='v', size=13, color='#1f4e79', accent='#3d85c6', pages=ids))
        content_x, content_w, side_bottom = 236, 700, y + nh + 40
    top = y + 8

    for i, (p, level, nav) in enumerate(order):
        tick(len(paths) + i * len(paths) // max(1, len(order)), len(paths) * 2, f'Laying out “{info[p]["title"]}”')
        pg = next(q for q in s['pages'] if q['id'] == pid[p])
        objs = pg['objects']; cy = top
        objs.append(mk('artistic', content_x, cy, content_w, 40, html=f'<p>{H.escape(info[p]["title"])}</p>', size=28, color='#3d85c6', bold=False))
        cy += 52
        for b in HtmlToBlocks(imgfn_for(p), linkfn_for(p)).convert(info[p]['main']):
            if b[0] == 'text':
                o = mk('text', content_x, cy, content_w, 40, html=b[1], size=15, color='#222222', lh=1.4, pad=0, pgap=0)
                o['h'] = max(20, math.ceil(make_doc(o).size().height()) + 6)
                objs.append(o); cy += o['h'] + 12
            elif b[0] == 'img':
                _, key, w, h, link, al = b
                if w > content_w: w, h = content_w, round(h * content_w / w)
                x = content_x + {'center': (content_w - w) // 2, 'right': content_w - w}.get(al, 0)
                objs.append(mk('picture', x, cy, w, h, src=key, fit='contain', link=link)); cy += h + 14
            elif b[0] == 'hr':
                objs.append(mk('line', content_x, cy + 4, content_w, 2, stroke='#c9d1d6', strokeW=1)); cy += 18
            elif b[0] == 'html':
                _, code, w, h = b
                w = min(w, content_w); objs.append(mk('html', content_x, cy, w, h, code=code)); cy += h + 14
        pg['height'] = max(700, cy + 60, side_bottom + 40)
    s['_import_missing'] = sorted(missing)
    return s


# --- Faithful import: lay pages out exactly where a browser draws them ---------

CAPTURE_JS = r"""(function () {
  // Records the rendered layout of a page: coloured boxes, pictures, embedded frames
  // and runs of text, with positions relative to the page's main wrapper.
  const root = document.getElementById('sites-chrome-everything') || document.body;
  const R = root.getBoundingClientRect();
  const sx = window.scrollX, sy = window.scrollY;
  const ox = R.left + sx, oy = R.top + sy;
  const EXCL = '#sites-chrome-adminfooter-container, .sites-adminfooter, #sites-canvas-bottom-panel, #sites-chrome-onebar-footer, #sites-chrome-main-wrapper-top-row script';
  const excluded = new Set(document.querySelectorAll(EXCL));
  function isExcluded(el) {
    for (let e = el; e; e = e.parentElement) if (excluded.has(e)) return true;
    return false;
  }
  function vis(el) {
    const cs = getComputedStyle(el);
    return cs.display !== 'none' && cs.visibility !== 'hidden' && parseFloat(cs.opacity || '1') > 0.05;
  }
  function visDeep(el) {
    for (let e = el; e && e !== document.documentElement; e = e.parentElement) if (!vis(e)) return false;
    return true;
  }
  function box(r) {
    return { x: Math.round(r.left + sx - ox), y: Math.round(r.top + sy - oy), w: Math.round(r.width), h: Math.round(r.height) };
  }
  const where = el => (el.closest('#sites-canvas') ? 'page' : 'master');
  const out = { width: Math.round(R.width), height: Math.round(Math.max(root.scrollHeight, R.height)),
                bodyBg: getComputedStyle(document.body).backgroundColor, rootBg: getComputedStyle(root).backgroundColor,
                items: [] };
  const cvEl = document.getElementById('sites-canvas') || document.querySelector('main') || root;
  out.canvas = box(cvEl.getBoundingClientRect());
  const bgOf = el => { const m = /url\(["']?([^"')]+)["']?\)/.exec(getComputedStyle(el).backgroundImage || ''); return m ? m[1] : ''; };
  out.bodyImg = bgOf(document.body) || bgOf(document.documentElement) || bgOf(root);

  // coloured boxes
  for (const el of root.querySelectorAll('*')) {
    if (isExcluded(el) || !visDeep(el)) continue;
    const cs = getComputedStyle(el);
    const bg = cs.backgroundColor;
    const bw = parseFloat(cs.borderTopWidth) || 0;
    const hasBg = bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent';
    const hasBorder = bw > 0 && cs.borderTopStyle !== 'none' && cs.borderTopColor !== 'rgba(0, 0, 0, 0)';
    if (!hasBg && !hasBorder) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 6 || r.height < 2) continue;
    if (el.tagName === 'A' || el.tagName === 'IMG' || el.tagName === 'SPAN' || el.tagName === 'FONT') continue;
    out.items.push(Object.assign({ kind: 'box', where: where(el), bg: hasBg ? bg : '', border: hasBorder ? cs.borderTopColor : '',
      bw: hasBorder ? bw : 0, radius: parseFloat(cs.borderTopLeftRadius) || 0, tag: el.tagName }, box(r)));
  }

  // pictures
  for (const img of root.querySelectorAll('img')) {
    if (isExcluded(img) || !visDeep(img)) continue;
    const r = img.getBoundingClientRect();
    if (r.width < 3 || r.height < 3) continue;
    const a = img.closest('a');
    out.items.push(Object.assign({ kind: 'img', where: where(img), src: img.getAttribute('src') || '',
      href: a ? a.getAttribute('href') : null, alt: img.getAttribute('alt') || '',
      nw: img.naturalWidth, nh: img.naturalHeight }, box(r)));
  }

  // embedded frames
  for (const f of root.querySelectorAll('iframe')) {
    if (isExcluded(f) || !visDeep(f)) continue;
    const r = f.getBoundingClientRect();
    if (r.width < 20 || r.height < 20) continue;
    out.items.push(Object.assign({ kind: 'iframe', where: where(f), src: f.getAttribute('src') || '' }, box(r)));
  }

  // runs of text
  const BLOCK = new Set(['block', 'table-cell', 'list-item', 'table', 'flex', 'grid', 'table-row', 'table-caption',
                         'table-row-group', 'flow-root', 'inline-block', 'inline-table']);
  const isBlockEl = el => BLOCK.has(getComputedStyle(el).display) || el.tagName === 'TABLE';
  function hasBlockDesc(el) {
    for (const d of el.querySelectorAll('*')) if (isBlockEl(d) && vis(d)) return true;
    return false;
  }
  function inlineNode(n) {
    if (n.nodeType === 3) return true;
    if (n.nodeType !== 1) return false;
    if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'IFRAME'].includes(n.tagName)) return false;
    if (!vis(n)) return false;
    return !isBlockEl(n) && !hasBlockDesc(n);
  }
  const pxs = v => Math.round(parseFloat(v));
  function styleDiff(cs, base) {
    const d = [];
    if (pxs(cs.fontSize) !== base.size) d.push('font-size:' + pxs(cs.fontSize) + 'px');
    if (cs.color !== base.color) d.push('color:' + cs.color);
    const bold = parseInt(cs.fontWeight) >= 600;
    if (bold !== base.bold) d.push('font-weight:' + (bold ? 700 : 400));
    const it = cs.fontStyle === 'italic';
    if (it !== base.italic) d.push('font-style:' + (it ? 'italic' : 'normal'));
    return d;
  }
  function decorated(el) {
    for (let e = el; e; e = e.parentElement) {
      const t = getComputedStyle(e).textDecorationLine || '';
      if (t.includes('underline')) return true;
      if (isBlockEl(e)) break;
    }
    return false;
  }
  const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  function ser(n, base) {
    if (n.nodeType === 3) {
      const t = n.textContent.replace(/\s+/g, ' ');
      if (!t) return '';
      const p = n.parentElement, cs = getComputedStyle(p);
      const d = styleDiff(cs, base);
      if (decorated(p) && !p.closest('a')) d.push('text-decoration:underline');
      return d.length ? '<span style="' + d.join(';') + '">' + esc(t) + '</span>' : esc(t);
    }
    if (n.nodeType !== 1 || !vis(n)) return '';
    const tag = n.tagName;
    if (tag === 'BR') return '<br>';
    if (tag === 'IMG') {
      const r = n.getBoundingClientRect();
      if (r.width <= 72 && r.height <= 72 && n.closest('a')) {
        const s = (n.getAttribute('src') || '').toLowerCase();
        const words = [['linkedin', 'LinkedIn'], ['facebook', 'Facebook'], ['twitter', 'Twitter'], ['youtube', 'YouTube'],
                       ['google', 'Google+'], ['rss', 'RSS'], ['feed', 'RSS'], ['mail', 'Email']];
        const w = words.find(x => s.includes(x[0]));
        return w ? ' ' + w[1] + ' ' : '';
      }
      return '';
    }
    let inner = '';
    for (const c of n.childNodes) inner += ser(c, base);
    if (tag === 'A' && n.getAttribute('href')) return '<a href="' + esc(n.getAttribute('href')) + '">' + inner + '</a>';
    return inner;
  }
  function runRect(nodes) {
    const rg = document.createRange();
    rg.setStartBefore(nodes[0]); rg.setEndAfter(nodes[nodes.length - 1]);
    let L = 1e9, T = 1e9, Rr = -1e9, B = -1e9;
    for (const q of rg.getClientRects()) {
      if (q.width < 1 || q.height < 1) continue;
      L = Math.min(L, q.left); T = Math.min(T, q.top); Rr = Math.max(Rr, q.right); B = Math.max(B, q.bottom);
    }
    if (L > Rr) return null;
    return { left: L, top: T, width: Rr - L, height: B - T };
  }
  const containers = [root, ...root.querySelectorAll('*')].filter(el =>
    !isExcluded(el) && visDeep(el) && !['SCRIPT', 'STYLE', 'NOSCRIPT', 'IFRAME', 'SELECT', 'TEXTAREA', 'BUTTON'].includes(el.tagName) &&
    (isBlockEl(el) || hasBlockDesc(el)));
  for (const el of containers) {
    const cs = getComputedStyle(el);
    const base = { size: pxs(cs.fontSize), color: cs.color, bold: parseInt(cs.fontWeight) >= 600, italic: cs.fontStyle === 'italic' };
    let run = [];
    const flush = () => {
      const nodes = run; run = [];
      if (!nodes.length) return;
      const text = nodes.map(n => n.textContent).join('').trim();
      const imgOnly = !text;
      if (imgOnly) return;
      const r = runRect(nodes);
      if (!r || r.width < 1) return;
      let html = nodes.map(n => ser(n, base)).join('').trim().replace(/^(<br>\s*)+|(\s*<br>)+$/g, '');
      if (!html) return;
      const lh = cs.lineHeight === 'normal' ? 'normal' : Math.round(parseFloat(cs.lineHeight) / base.size * 100) / 100;
      const blockW = el.getBoundingClientRect().width;
      out.items.push(Object.assign({ kind: 'text', where: where(el), html, size: base.size, color: cs.color, bold: base.bold,
        italic: base.italic, family: cs.fontFamily, align: cs.textAlign, lh, blockW: Math.round(blockW),
        blockX: Math.round(el.getBoundingClientRect().left + sx - ox) }, box(r)));
    };
    for (const c of el.childNodes) {
      if (inlineNode(c)) run.push(c);
      else flush();
    }
    flush();
  }

  // menus
  const nav = sel => [...document.querySelectorAll(sel)].filter(a => visDeep(a)).map(a => {
    const r = a.getBoundingClientRect(), cs = getComputedStyle(a);
    return Object.assign({ href: a.getAttribute('href'), text: a.textContent.trim().replace(/\s+/g, ' '), size: pxs(cs.fontSize),
      color: cs.color, family: cs.fontFamily, bold: parseInt(cs.fontWeight) >= 600 }, box(r));
  });
  out.topnav = nav('.sites-header-nav a, #sites-chrome-header-horizontal-nav-container a');
  out.sidenav = nav('#sites-chrome-sidebar-left .sites-navigation a, #sites-chrome-sidebar-left .sites-sidebar-nav a');
  return JSON.stringify(out);
})();
"""

def css_hex(v):
    if not v: return ''
    m = re.match(r'rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+))?', v)
    if m:
        if m.group(4) is not None and float(m.group(4)) < .05: return ''
        return '#%02x%02x%02x' % tuple(int(x) for x in m.groups()[:3])
    return v if v.startswith('#') else ''

def font_family(css):
    first = (css or '').split(',')[0].strip().strip('"\'').lower()
    table = {'arial': 'Arial', 'helvetica': 'Arial', 'sans-serif': 'Arial', 'verdana': 'Verdana', 'georgia': 'Georgia',
             'times new roman': 'Times New Roman', 'times': 'Times New Roman', 'serif': 'Times New Roman',
             'trebuchet ms': 'Trebuchet MS', 'tahoma': 'Tahoma', 'courier new': 'Courier New', 'monospace': 'Courier New',
             'open sans': 'Open Sans', 'roboto': 'Roboto', 'lato': 'Lato'}
    return table.get(first, first.title() if first else 'Arial')


class PageRenderer:
    """Loads a local page in Qt's web engine (offline: internet requests are blocked)
    and returns the measured layout from CAPTURE_JS."""
    def __init__(self, width=1280):
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWebEngineCore import QWebEngineUrlRequestInterceptor, QWebEngineProfile, QWebEnginePage

        class Offline(QWebEngineUrlRequestInterceptor):
            def interceptRequest(self, info):
                if info.requestUrl().scheme() not in ('file', 'data', 'qrc', 'blob'): info.block(True)
        self.profile = QWebEngineProfile()
        self.interceptor = Offline(); self.profile.setUrlRequestInterceptor(self.interceptor)
        self.view = QWebEngineView(); self.view.setPage(QWebEnginePage(self.profile, self.view))
        self.view.setAttribute(Qt.WA_DontShowOnScreen, True)
        self.view.resize(width, 1000); self.view.show()

    def __call__(self, path):
        from PySide6.QtCore import QEventLoop
        loop = QEventLoop(); res = {}
        def done(ok): res['ok'] = ok; loop.quit()
        self.view.loadFinished.connect(done)
        QTimer.singleShot(20000, loop.quit)
        self.view.load(QUrl.fromLocalFile(path)); loop.exec()
        self.view.loadFinished.disconnect(done)
        QTimer.singleShot(600, loop.quit); loop.exec()
        def got(v): res['data'] = v; loop.quit()
        self.view.page().runJavaScript(CAPTURE_JS, 0, got)
        QTimer.singleShot(20000, loop.quit); loop.exec()
        try: return json.loads(res.get('data') or 'null')
        except ValueError: return None

    def close(self):
        self.view.close(); self.view.deleteLater()


def layout_rendered(s, order, info, pid, home, imgfn_for, linkfn_for, render, tick):
    m = s['masters'][0]; first = True
    for i, (p, level, nav) in enumerate(order):
        tick(i, f'Laying out “{info[p]["title"]}”')
        cap = render(p)
        pg = next(q for q in s['pages'] if q['id'] == pid[p])
        if not cap:
            pg['objects'].append(mk('text', 40, 40, 600, 40, html='<p>This page could not be read.</p>')); continue
        W, Hp = cap['width'], cap['height']
        pagebg = css_hex(cap.get('rootBg')) or css_hex(cap.get('bodyBg')) or '#ffffff'
        if cap.get('bodyImg') and not cap['bodyImg'].startswith(('http:', 'https:', '//', 'data:')):
            bp = os.path.normpath(os.path.join(os.path.dirname(p), unquote(cap['bodyImg'])))
            im = QImage(bp)
            if not im.isNull():
                small = im.scaled(1, 1, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                pagebg = QColor(small.pixel(0, 0)).name()
        if first:
            xs = [it for it in cap['items'] if it['w'] < W - 4]
            L = min((it['x'] for it in xs), default=0); Rr = max((it['x'] + it['w'] for it in xs), default=W)
            shift = max(0, L - 16) if L > 40 else 0
            newW = min(W, Rr - shift + 16) if shift else W
            s['width'] = newW; s['height'] = Hp
            root_bg = css_hex(cap.get('rootBg'))
            m['bg'] = root_bg or pagebg; s['bg'] = pagebg
        for it in cap['items'] + (cap.get('topnav') or []) + (cap.get('sidenav') or []):
            it['x'] -= shift
            if 'blockX' in it: it['blockX'] -= shift
        cv = dict(cap.get('canvas') or {'x': 0, 'y': 0, 'w': W, 'h': Hp}); cv['x'] -= shift
        W = s['width']
        def is_master(it):
            return it['where'] == 'master' and (it['y'] + it['h'] <= cv['y'] + 4 or it['x'] + it['w'] <= cv['x'] + 4)
        def bounds(links):
            if not links: return None
            l = min(a['x'] for a in links); t = min(a['y'] for a in links)
            return (l, t, max(a['x'] + a['w'] for a in links), max(a['y'] + a['h'] for a in links))
        navboxes = [b for b in (bounds(cap.get('topnav')), bounds(cap.get('sidenav'))) if b]
        def in_nav(it):
            return any(it['x'] >= b[0] - 4 and it['y'] >= b[1] - 4 and it['x'] + it['w'] <= b[2] + 4 and it['y'] + it['h'] <= b[3] + 4 for b in navboxes)
        imgfn, linkfn = imgfn_for(p), linkfn_for(p)
        for it in cap['items']:
            master = is_master(it)
            if master and not first: continue
            target = m['objects'] if master else pg['objects']
            k = it['kind']
            if k == 'box':
                fill, border = css_hex(it['bg']), css_hex(it['border'])
                if not border and (not fill or fill == (m['bg'] if master else pagebg)): continue
                if it['w'] >= W - 2 and it['h'] >= Hp - 2: continue
                target.append(mk('shape', it['x'], it['y'], it['w'], it['h'], fill=fill, stroke=border or '#000000',
                                 strokeW=round(it['bw']) if border else 0, radius=round(it['radius'])))
            elif k == 'img':
                key = imgfn(it['src'])[0]
                link = linkfn(it['href'])[1] if it.get('href') else None
                if master and in_nav(it): continue
                target.append(mk('picture', it['x'], it['y'], it['w'], it['h'], src=key, fit='stretch', link=link))
            elif k == 'iframe':
                src = it['src']
                if 'gadgets/ifr' in src:
                    src = (parse_qs(urlsplit(src).fragment).get('up_iframeURL') or [''])[0]
                if not src.startswith(('http://', 'https://', '//')): continue
                target.append(mk('html', it['x'], it['y'], it['w'], it['h'],
                                 code=f'<iframe src="{H.escape(src)}" width="{it["w"]}" height="{it["h"]}" style="border:0" allowfullscreen></iframe>'))
            elif k == 'text':
                if master and in_nav(it): continue
                html = re.sub(r'rgba?\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*(?:,\s*[\d.]+)?\)', lambda mm: css_hex(mm.group(0)) or 'transparent', it['html'])
                def fix(mm):
                    href = H.unescape(mm.group(1)); new, _ = linkfn(href)
                    return f'<a href="{H.escape(new)}">' if new else '<a>'
                html = re.sub(r'<a href="([^"]*)">', fix, html)
                al = {'start': 'left', 'left': 'left', 'center': 'center', '-webkit-center': 'center', 'right': 'right',
                      'end': 'right', 'justify': 'justify'}.get(it['align'], 'left')
                lhv = 1.2 if it['lh'] == 'normal' else float(it['lh'])
                multi = it['h'] > it['size'] * max(1.0, lhv) * 1.6
                if al != 'left' or multi: x, w = it['blockX'], it['blockW']
                else: x, w = it['x'], max(it['w'] + 12, it['blockX'] + it['blockW'] - it['x'])
                w = max(10, min(w, W - x))
                o = mk('text', x, it['y'], w, it['h'] + 4, html=f'<p>{html}</p>', font=font_family(it['family']),
                       size=it['size'], color=css_hex(it['color']) or '#000000', bold=it['bold'], italic=it['italic'],
                       align=al, lh=it['lh'], pad=0, pgap=0)
                o['h'] = max(o['h'], math.ceil(make_doc(o).size().height()) + 2)
                target.append(o)
        if first:
            for key, orient in (('topnav', 'h'), ('sidenav', 'v')):
                links = cap.get(key) or []
                ids = []
                for a in links:
                    _, lk = linkfn(a['href'])
                    if lk and lk['type'] == 'page' and lk['target'] not in ids: ids.append(lk['target'])
                b = bounds(links)
                if not ids or not b: continue
                a0 = links[0]; col = css_hex(a0['color']) or '#1f4e79'
                m['objects'].append(mk('nav', b[0] - 14 if orient == 'h' else b[0] - 4, b[1] - 4, b[2] - b[0] + 28, b[3] - b[1] + 8,
                                       style='plain', orient=orient, font=font_family(a0['family']), size=a0['size'],
                                       bold=a0['bold'], color=col, accent=QColor(col).darker(170).name(), pages=ids))
        pg['height'] = max(Hp, 400)
        first = False

# ----------------------------------------------------------------------------
# Opening a Serif WebPlus site (.wpp)
#
# WebPlus never published its file format, so the reading is not done here: it
# is done by the `serif` package of Serif-for-Linux, which parses the SerifXML
# inside the .wpp and hands back pages, master pages, the site tree and every
# object on every page. This section is only the translation — WebPlus's model
# into this app's page/object dictionaries — so that a site Jan built in 2008
# opens here as pages he can edit, not as a read-only picture of itself.
#
# Two differences in the models are worth knowing, because they are the two
# places the translation approximates rather than copies:
#
#   * WebPlus measures in points and this app in pixels, so everything is
#     scaled by 96/72. Each WebPlus page may have its own width; this app has
#     one width for the site, so the widest page sets it.
#   * The Site Structure tree can be any depth. This app's tree is two deep,
#     so deeper pages keep their order and sit at the second level.
# ----------------------------------------------------------------------------

WPP_EXT = '.wpp'
WPP_PX = 96.0 / 72.0            # WebPlus works in points, this app in pixels

#: Picture formats no browser and no Qt build will open, which WebPlus happily
#: embedded. Counted and reported rather than written as bytes nothing can draw.
#:
#: ``.smf`` used to be in here and is not any more: a Serif metafile is not a
#: picture format at all, it is a little display list, and ``serif.metafile``
#: draws one as SVG — see ``wpp_metafile_asset``.
WPP_UNDISPLAYABLE = {'.wdp', '.hdp', '.jxr'}

#: Serif's own metafile. Vector, so it comes across as SVG rather than pixels.
WPP_METAFILE = '.smf'

#: Where a Serif-for-Linux checkout usually is. The installed `webwriter`
#: launcher is a symlink into the checkout, so that is tried first and is the
#: one that keeps working when the checkout moves.
WPP_READER_DIRS = ('~/src/serif-linux', '~/Documents/Development/serif-linux',
                   '~/serif-linux', '~/.local/opt/serif-linux')

#: The reader that travels with the app, as a last resort. A serif-linux
#: checkout is one machine's development tree: a fresh install does not have
#: one and a Windows .exe cannot have one, so Open > WebPlus Site would be a
#: menu item that only works on the machine the reader was written on. So
#: assets/serif-reader/ holds the modules this app imports, the installers copy
#: it in beside this file, and the Windows build bundles it
#: (tools/sync-serif-reader.py keeps it current).
#:
#: Last, deliberately: on Jan's own machine the checkout is the live reader and
#: the vendored copy is a snapshot of it, so the checkout keeps winning and his
#: work on it stays visible in the app.
WPP_READER_BUNDLED = (os.path.join(_HERE, 'serif-reader'),
                      os.path.join(os.path.dirname(os.path.dirname(_HERE)),
                                   'assets', 'serif-reader'))


def wpp_reader_root(hint=None, only_hint=False):
    """The Serif-for-Linux reader that can read a .wpp, or None.

    ``only_hint`` checks nothing but the folder given, which is what the
    "where is it?" dialog needs: falling back to somewhere else after Jan has
    pointed at a folder would use a reader he did not choose and say nothing.
    """
    import shutil
    tried = [hint] if hint else []
    if not only_hint:
        launcher = shutil.which('webwriter')
        if launcher:
            tried.append(os.path.dirname(os.path.dirname(os.path.realpath(launcher))))
        tried += [os.path.expanduser(p) for p in WPP_READER_DIRS]
        tried += list(WPP_READER_BUNDLED)
    for root in tried:
        if root and os.path.isfile(os.path.join(root, 'serif', 'webplus.py')):
            return os.path.realpath(root)
    return None


#: The copy of what WebPlus installed *with itself*, which Jan's publications
#: only name. A Serif background, social icon or placeholder is linked, not
#: embedded: the document records ``Embedded="0"`` and an absolute Windows path
#: into ``C:\Program Files\Serif\WebPlus\X8\Images``, and no pixels. Those
#: files came off Jan's own install media and ship in assets/theme-assets, so
#: the path resolves here instead of being counted as a gap.
#:
#: Same order as the reader, for the same reason: his archive copy first, the
#: copy installed with this app second.
WPP_THEME_ASSET_DIRS = (os.path.join(_HERE, 'theme-assets'),
                        os.path.join(os.path.dirname(os.path.dirname(_HERE)),
                                     'assets', 'theme-assets'))


def wpp_reader(root):
    if root not in sys.path:
        sys.path.insert(0, root)
    from serif import webplus
    from serif.serifxml import SerifContainer
    return webplus, SerifContainer


def wpp_theme_assets():
    """Point the reader at a copy of Serif's install-tree images.

    ``serif.themeassets`` looks for them beside Jan's document archive, which
    is one folder on one machine. Where that is not there, the copy installed
    with this app is, so ``SERIF_THEME_ASSETS`` names it — which is what makes
    the six background bands of his 2015 site draw on a machine that is not
    his. Called before the document is read, because the reader resolves the
    link while it reads.
    """
    try:
        from serif import themeassets
    except ImportError:
        return None
    if themeassets.available():
        return themeassets                 # his archive, or an override he set
    for cand in WPP_THEME_ASSET_DIRS:
        if os.path.isdir(cand):
            os.environ['SERIF_THEME_ASSETS'] = cand
            break
    return themeassets if themeassets.available() else None


def wpp_metafile_svg(path_on_disk, scheme=None):
    """One Serif metafile (``.smf``) as SVG, in this app's pixels, or None.

    ``serif.metafile`` writes its own ``width``/``height`` in points, which is
    what the metafile itself is measured in; everything here is in pixels, and
    a picture whose intrinsic size is 598 of the wrong unit lays out 25% small.
    The ``viewBox`` is left alone — that is the drawing's own coordinate space,
    and rescaling it as well would cancel the conversion out.
    """
    try:
        from serif import metafile
        svg = metafile.to_svg(path_on_disk, scheme_colours=scheme)
    except Exception:
        return None

    def to_px(m):
        return f'{m.group(1)}="{float(m.group(2)) * WPP_PX:.3f}px"'

    return re.sub(r'\b(width|height)="([0-9.]+)pt"', to_px, svg, count=2)


def _wpp_box(obj):
    """Where a WebPlus object sits, in this app's pixels, and its rotation.

    WebPlus stores a box plus a 2x2 matrix about the box's own centre — the
    same convention CSS and QGraphicsItem use — so the rotation comes straight
    out of the matrix and any scale in it is folded into the width and height.
    """
    a, b, c, d, e, f = obj.transform
    left, top, right, bottom = obj.render_bbox
    e += obj.edit_move[0]
    f += obj.edit_move[1]
    sx = math.hypot(a, b) or 1.0
    sy = math.hypot(c, d) or 1.0
    w = max(right - left, 0.0) * sx
    h = max(bottom - top, 0.0) * sy
    cx, cy = (left + right) / 2 + e, (top + bottom) / 2 + f
    return (round((cx - w / 2) * WPP_PX, 1), round((cy - h / 2) * WPP_PX, 1),
            max(1, round(w * WPP_PX)), max(1, round(h * WPP_PX)),
            round(math.degrees(math.atan2(b, a)), 2))


def _wpp_text_html(obj):
    """A WebPlus story as the HTML subset this app's text objects use."""
    scale = obj.text_scale or 1.0
    paras = []
    for para in (obj.story.paragraphs if obj.story else []):
        spans = []
        for run in para.runs:
            if run.inline is not None or not run.text:
                continue
            css = []
            if run.font: css.append(f"font-family:'{run.font}'")
            if run.size_pt: css.append(f'font-size:{max(1, round(run.size_pt * scale * WPP_PX))}px')
            if run.colour: css.append(f'color:{run.colour}')
            if run.weight: css.append(f'font-weight:{run.weight}')
            if run.italic: css.append('font-style:italic')
            if run.underline: css.append('text-decoration:underline')
            body = esc(run.text).replace('\n', '<br>')
            spans.append(f'<span style="{";".join(css)}">{body}</span>' if css else body)
        align = para.align if para.align in ALIGN else 'left'
        paras.append(f'<p style="text-align:{align}">{"".join(spans) or "&nbsp;"}</p>')
    return ''.join(paras) or '<p></p>'


def _wpp_text_face(obj):
    """The font, size, colour and leading to put on the object itself.

    Whichever face covers the most characters wins, so the object's own
    properties — the ones the Character tab shows and a click edits — describe
    the frame rather than whichever run happened to come first.
    """
    scale = obj.text_scale or 1.0
    weight = {}
    for para in (obj.story.paragraphs if obj.story else []):
        for run in para.runs:
            if run.inline is not None:
                continue
            key = (run.font, run.size_pt, run.colour, run.weight, run.italic, run.underline)
            weight[key] = weight.get(key, 0) + max(1, len(run.text))
    font, size, colour, wgt, italic, under = max(weight, key=weight.get) if weight else (None,) * 6
    first = next((p for p in (obj.story.paragraphs if obj.story else []) if p.runs), None)
    size_px = max(1, round((size or 12) * scale * WPP_PX))
    if first is None:
        lh = 1.3
    elif first.leading_is_relative:
        lh = round(first.rel_leading or 1.0, 3)
    else:
        lh = round((first.abs_leading * scale * WPP_PX) / size_px, 3) if first.abs_leading else 1.3
    return dict(font=font or SANS, size=size_px, color=colour or '#000000',
                bold=bool(wgt and wgt >= 600), italic=bool(italic), underline=bool(under),
                align=first.align if first and first.align in ALIGN else 'left',
                lh=max(0.6, min(4.0, lh)), pgap=0)


def _wpp_nav_style(obj):
    st = obj.nav_style or {}
    colour = st.get('colour') or '#1f4e79'
    accent = st.get('border') or QColor(colour).darker(150).name()
    return dict(style='tabs', orient='h' if st.get('horizontal', True) else 'v',
                font=st.get('font') or SANS,
                size=max(9, round((st.get('size_pt') or 11) * WPP_PX)),
                color=colour, accent=accent, accentInk='#ffffff',
                fill=st.get('background') or '')


def import_webplus_file(path, root, progress=None):
    """Read a WebPlus .wpp and return it as one of this app's sites.

    Everything the reader could not bring across is counted into the returned
    site's ``_wpp_notes``, because a silent gap in somebody's own 208-page site
    is worse than a sentence saying what is missing.
    """
    webplus, SerifContainer = wpp_reader(root)
    themeassets = wpp_theme_assets()
    notes = dict(skipped={}, placeholder={}, missing=0, undisplayable=0, linked=0, deep=0,
                 backgrounds=0, themed=0, warnings=[])

    def tick(i, n, msg):
        if progress and progress(i, n, msg) is False:
            raise RuntimeError('Opening the WebPlus site was cancelled.')

    tick(0, 100, f'Reading {os.path.basename(path)}…')
    wp = webplus.read(path)
    notes['warnings'] = list(wp.warnings)
    if not wp.pages:
        raise RuntimeError(f'{os.path.basename(path)} holds no pages, so there is no site in it '
                           'to open. A WebPlus file can also hold saved objects or design assets '
                           'rather than a website, and Serif’s own “My Designs.wpp” is one.')

    # --- the pages, in Site Structure order -------------------------------
    flat = []

    def walk(nodes, depth):
        for n in nodes:
            flat.append((n, depth))
            walk(n.children, depth + 1)
    walk(wp.tree, 0)
    seen = {id(n) for n, _ in flat}
    flat += [(p, 0) for p in wp.pages if id(p) not in seen]   # never drop a page
    if wp.home is not None:
        flat.sort(key=lambda it: 0 if it[0] is wp.home else 1)

    width_pt = max((p.page.width for p in wp.pages if p.page), default=595.0)
    site = base_site(wp.title or os.path.splitext(os.path.basename(path))[0],
                     width=max(320, round(width_pt * WPP_PX)),
                     height=max(200, round(max((p.page.height for p in wp.pages if p.page), default=842.0) * WPP_PX)),
                     palette=[c for c in (wp.document.scheme_colours or []) if c][:18])
    site['pages'] = []
    site['masters'] = []
    site['assetnames'] = {}

    masters = {}                                   # MasterPage letter -> master dict
    for m in wp.masters:
        d = dict(id=uid(), name=m.name or f'Master {m.letter}', bg='#ffffff', objects=[])
        masters[m.letter] = d
        site['masters'].append(d)
    none_master = dict(id=uid(), name='(None)', bg='#ffffff', objects=[])
    site['masters'].append(none_master)

    used_files, pages = set(), {}
    for sp, depth in flat:
        stem = sp.path.replace('/', '-') or (sp.name or 'page')
        file = stem if stem.lower().endswith(('.html', '.htm')) else stem + '.html'
        if file in used_files:
            file = slug(os.path.splitext(stem)[0], used_files)
        used_files.add(file)
        notes['deep'] = max(notes['deep'], depth)
        pg = add_page(site, sp.name or os.path.splitext(file)[0], depth, file=file,
                      master=(masters[sp.master.letter]['id'] if sp.master else none_master['id']))
        pg['nav'] = not sp.search_exclude and not sp.directory.startswith('_hidden')
        pg['bg'] = sp.background.colour or ''
        pg['height'] = max(200, round((sp.page.height if sp.page else 842.0) * WPP_PX))
        pages[id(sp)] = pg
    by_index = {i: pages[id(p)]['id'] for i, p in enumerate(wp.pages) if id(p) in pages}
    top_level = [p['id'] for p in site['pages'] if not p.get('level')]

    # --- the pictures ------------------------------------------------------
    assets = {}

    scheme = list(wp.document.scheme_colours or [])

    def svg_asset(svg, name):
        key = add_asset(site, 'data:image/svg+xml;base64,'
                        + base64.b64encode(svg.encode()).decode())
        site['assetnames'][key] = os.path.basename(str(name).replace('\\', '/'))
        return key

    def metafile_asset(path_on_disk, name=None):
        """One ``.smf`` on disk, drawn as SVG in this publication's own scheme.

        A theme graphic's fill is usually a *scheme* colour — the metafile
        carries the index and a baked value, and the ink Jan saw is whatever
        that index means in the document the graphic was used in — so the
        document's scheme goes in with it.
        """
        svg = wpp_metafile_svg(path_on_disk, scheme)
        if svg is None:
            notes['undisplayable'] += 1
            return None
        return svg_asset(svg, name or path_on_disk)

    def asset_for(part, name=None):
        """One embedded picture, as a data URI this app can keep in the site."""
        if not part:
            return None
        if part in assets:
            return assets[part]
        assets[part] = None
        ext = os.path.splitext(part)[1].lower()
        if ext in WPP_UNDISPLAYABLE:
            notes['undisplayable'] += 1
            return None
        if not container.has(part):
            notes['missing'] += 1
            return None
        data = container.binary(part)
        if ext == WPP_METAFILE:
            # A display list, not pixels, and serif.metafile reads it from a
            # path — so the embedded one goes through a temporary file. Small
            # (a kilobyte or two) and deleted either way.
            tmp = None
            try:
                fd, tmp = tempfile.mkstemp(suffix=WPP_METAFILE)
                with os.fdopen(fd, 'wb') as fh:
                    fh.write(data)
                key = metafile_asset(tmp, name or part)
            finally:
                if tmp:
                    try: os.unlink(tmp)
                    except OSError: pass
            assets[part] = key
            return key
        mime = MIME.get(ext.lstrip('.'), 'application/octet-stream')
        key = add_asset(site, f'data:{mime};base64,' + base64.b64encode(data).decode())
        site['assetnames'][key] = os.path.basename((name or part).replace('\\', '/'))
        assets[part] = key
        return key

    def file_asset(path_on_disk):
        if os.path.splitext(str(path_on_disk))[1].lower() == WPP_METAFILE:
            return metafile_asset(path_on_disk)
        try:
            data = open(path_on_disk, 'rb').read()
        except OSError:
            notes['missing'] += 1
            return None
        ext = os.path.splitext(str(path_on_disk))[1].lower().lstrip('.')
        key = add_asset(site, f'data:{MIME.get(ext, "application/octet-stream")};base64,'
                        + base64.b64encode(data).decode())
        site['assetnames'][key] = os.path.basename(str(path_on_disk))
        return key

    def theme_asset(filename):
        """A picture the publication only names, found in Serif's own install
        tree — the one case where a name is enough to recover the pixels."""
        if not filename or themeassets is None:
            return None
        found = themeassets.find(filename)
        if found is None:
            return None
        key = file_asset(found)
        if key:
            notes['themed'] += 1
        return key

    def link_for(link):
        if link is None:
            return None
        if link.page_index is not None and link.page_index in by_index:
            return {'type': 'page', 'target': by_index[link.page_index]}
        url = (link.url or '').strip()
        if not url:
            return None
        if url.lower().startswith('mailto:'):
            return {'type': 'email', 'target': url[7:].split('?')[0]}
        return {'type': 'url', 'target': url}

    # --- one object --------------------------------------------------------
    def convert(obj, out):
        """Translate one WebPlus object onto ``out``, a list of page objects."""
        if obj.kind == 'group':
            # A group's children carry page coordinates of their own — Serif's
            # own exporter emits them with no positioned wrapper — so a group
            # flattens by simply converting its children where they are.
            for child in obj.children:
                convert(child, out)
            return
        x, y, w, h, rot = _wpp_box(obj)
        common = dict(rot=rot, opacity=round(obj.fill_opacity, 3), link=link_for(obj.link),
                      hidden=bool(obj.hidden))
        stroke = dict(stroke=obj.stroke or '#333333',
                      strokeW=round((obj.stroke_width or 0) * WPP_PX, 2) if obj.stroke else 0)

        if obj.kind == 'text':
            kind = 'artistic' if obj.serif_class == 'ArtTextObject' else 'text'
            face = _wpp_text_face(obj)
            o = mk(kind, x, y, w, h, html=_wpp_text_html(obj), fill=obj.fill or '',
                   **face, **stroke, **common)
            if kind == 'text':
                o['pad'] = 0
            out.append(o)
        elif obj.kind == 'image':
            key = asset_for(obj.image_part, obj.image_name)
            if key is None and obj.image_name and not obj.image_part:
                # Linked rather than embedded, so the document holds a path and
                # no pixels. Serif's own install tree ships with this app, so
                # the path is worth following before calling it a gap.
                key = theme_asset(obj.image_name)
                if key is None:
                    notes['linked'] += 1
            out.append(mk('picture', x, y, w, h, src=key, fit='stretch', **stroke, **common))
        elif obj.kind in ('shape', 'ellipse', 'line'):
            if obj.kind == 'line' or (h <= 2 and obj.fill is None):
                out.append(mk('line', x, y, w, max(1, h),
                              stroke=obj.stroke or obj.fill or '#333333',
                              strokeW=max(1, round((obj.stroke_width or 1) * WPP_PX)), **common))
            else:
                out.append(mk('shape', x, y, w, h, shape='ellipse' if obj.kind == 'ellipse' else 'rect',
                              fill=obj.fill or '', **stroke, **common))
        elif obj.kind == 'nav':
            ids = [by_index[n.link.page_index] for n in obj.nav
                   if n.link is not None and n.link.page_index in by_index]
            style = _wpp_nav_style(obj)
            # WebPlus built most bars from the site tree when it published. Where
            # that is what this bar is, leave it automatic so it keeps up with
            # pages Jan adds; where it is a hand-picked list, pin the list.
            if ids and ids != top_level:
                style['pages'] = ids
            out.append(mk('nav', x, y, w, h, **style, **common))
        elif obj.kind == 'gallery':
            keys = [k for k in (asset_for(g.part, g.filename) for g in obj.gallery) if k]
            out.append(mk('gallery', x, y, w, h, images=keys, **stroke, **common))
        elif obj.kind == 'html':
            out.append(mk('html', x, y, w, h, code=obj.html or '', **common))
        elif obj.kind == 'link':
            # A hotspot: an invisible clickable region. It keeps its click and
            # becomes something Jan can see and move, rather than vanishing.
            out.append(mk('shape', x, y, w, h, fill='', stroke='', strokeW=0, **common))
        elif obj.kind in ('iframe', 'video', 'map', 'widget'):
            # Most of WebPlus's iframes point at another page of the same site,
            # and that target is on the object's link, not its external URL.
            name = obj.widget or 'Embedded page'
            inner = None
            if obj.link is not None and obj.link.page_index in by_index:
                target = next(q for q in site['pages'] if q['id'] == by_index[obj.link.page_index])
                inner = target['file']
            elif obj.external_url:
                inner = obj.external_url
            if inner:
                out.append(mk('html', x, y, w, h, **dict(common, link=None), code=(
                    f'<iframe src="{esc(inner)}" title="{esc(name)}" '
                    f'style="width:100%;height:100%;border:0" loading="lazy"></iframe>')))
            else:
                # Nothing to embed, but the object was somewhere and was some
                # size: keep the hole rather than silently closing it up.
                out.append(mk('html', x, y, w, h, **common,
                              code=f'<!-- WebPlus {esc(name)}: this object carried no address -->'))
                notes['placeholder'][name] = notes['placeholder'].get(name, 0) + 1
        elif obj.kind == 'form':
            fields, submit = [], 'Send'
            def fields_of(o):
                nonlocal submit
                for c in o.children:
                    if c.kind == 'input':
                        if c.input_kind in ('submit', 'button'):
                            submit = c.input_value or submit
                        else:
                            fields.append(c.input_placeholder or c.input_name or 'Field')
                    fields_of(c)
            fields_of(obj)
            out.append(mk('form', x, y, w, h, fields=fields or ['Name', 'Email', 'Message'],
                          submit=submit, **common))
        else:
            name = obj.widget or obj.serif_class or obj.kind
            notes['skipped'][name] = notes['skipped'].get(name, 0) + 1

    def backgrounds(sp, pg):
        """A WebPlus page background, as pictures behind everything else."""
        out = []
        for bg in sp.background.images:
            key = asset_for(bg.part, bg.filename) if bg.part else (
                file_asset(bg.theme_asset) if bg.theme_asset else theme_asset(bg.filename))
            if not key:
                continue
            if bg.theme_asset:
                notes['themed'] += 1
            pm = pixmap_for(site, key)
            iw = pm.width() if pm and not pm.isNull() else site['width']
            ih = pm.height() if pm and not pm.isNull() else 100
            w = site['width'] if bg.repeat in ('x', 'both') else iw
            h = pg['height'] if bg.repeat in ('y', 'both') else ih
            x = {'centre': (site['width'] - w) / 2, 'right': site['width'] - w}.get(bg.position_x, 0)
            y = {'centre': (pg['height'] - h) / 2, 'bottom': pg['height'] - h}.get(bg.position_y, 0)
            if bg.position_x == 'custom': x = bg.offset_x * WPP_PX
            if bg.position_y == 'custom': y = bg.offset_y * WPP_PX
            out.append(mk('picture', round(x, 1), round(y, 1), max(1, round(w)), max(1, round(h)),
                          src=key, fit='stretch', locked=True))
            notes['backgrounds'] += 1
        return out

    # --- walk the publication ---------------------------------------------
    filled = set()
    with SerifContainer.open(wp.path) as container:
        for i, (sp, _) in enumerate(flat):
            tick(i + 1, len(flat) + 1, f'Laying out “{sp.name}”')
            pg = pages[id(sp)]
            pg['objects'] = backgrounds(sp, pg)
            if sp.page is None:
                continue
            master = masters[sp.master.letter] if sp.master else none_master
            for layer in sp.page.layers:
                if not layer.visible:
                    continue
                if layer.is_master:
                    # Master objects are inherited into every page that uses the
                    # master, so the first page to use one fills it and the rest
                    # of them already show it.
                    if master['id'] in filled:
                        continue
                    for obj in layer.objects:
                        convert(obj, master['objects'])
                else:
                    for obj in layer.objects:
                        convert(obj, pg['objects'])
            filled.add(master['id'])

    site['masters'] = [m for m in site['masters']
                       if m['objects'] or any(p['master'] == m['id'] for p in site['pages'])]
    if not site['masters']:
        site['masters'] = [none_master]
    site['bg'] = next((p['bg'] for p in site['pages'] if p.get('bg')), '#ffffff')
    site['_wpp_notes'] = notes
    site['_wpp_source'] = os.path.abspath(path)
    return site


def wpp_summary(site, path, notes):
    """What came across, and what did not, in words."""
    pages, objects = len(site['pages']), sum(len(p['objects']) for p in site['pages'])
    objects += sum(len(m['objects']) for m in site['masters'])
    lines = [f'Opened “{os.path.basename(path)}”: {pages} page'
             f'{"" if pages == 1 else "s"}, {len(site["masters"])} master page'
             f'{"" if len(site["masters"]) == 1 else "s"}, {objects} objects, '
             f'{len(site.get("assets", {}))} pictures.', '']
    lines.append('Every page is editable here — WebPlus\'s own page order, master pages, '
                 'text, pictures and navigation bars. The original .wpp is only read and is '
                 f'never written to. Save this as a {EXT} file (File ▸ Save As) to keep your changes.')
    if notes.get('deep', 0) > 1:
        lines += ['', f'The Site Structure tree is {notes["deep"] + 1} levels deep and is shown '
                      'as WebPlus had it, in the Site tab.']
    gaps = []
    if notes.get('missing'):
        gaps.append(f'{notes["missing"]} picture(s) the publication names but does not carry')
    if notes.get('linked'):
        gaps.append(f'{notes["linked"]} picture(s) were linked rather than embedded, so only the '
                    'original path survives')
    if notes.get('undisplayable'):
        gaps.append(f'{notes["undisplayable"]} picture(s) are in a format nothing on Linux opens '
                    '(JPEG XR)')
    if notes.get('themed'):
        lines += ['', f'{notes["themed"]} picture(s) were not in the publication at all — WebPlus '
                      'linked them out of its own install folder and kept only the path. They are '
                      'drawn from the copy of that folder installed with this app, in this '
                      'publication’s own colour scheme.']
    if notes.get('placeholder'):
        worst = sorted(notes['placeholder'].items(), key=lambda kv: -kv[1])[:4]
        gaps.append('objects that had nothing to embed are kept as empty placeholders at their own '
                    'size and position: ' + ', '.join(f'{n} × {c}' for n, c in worst))
    if notes.get('skipped'):
        worst = sorted(notes['skipped'].items(), key=lambda kv: -kv[1])[:4]
        gaps.append('objects with no equivalent here were left out: '
                    + ', '.join(f'{n} × {c}' for n, c in worst))
    if gaps:
        lines += ['', 'What did not come across:'] + [f'• {g}' for g in gaps]
    return '\n'.join(lines)


# ----------------------------------------------------------------------------
# Icons — taken from your icon theme, with drawn fallbacks
# ----------------------------------------------------------------------------

def ticon(names, glyph='?'):
    for n in names:
        if QIcon.hasThemeIcon(n): return QIcon.fromTheme(n)
    if not glyph: return QIcon()  # no themed icon: toolbars show the action's text instead
    pm = QPixmap(32, 32); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QApplication.palette().color(QPalette.WindowText))
    f = QFont(); f.setPixelSize(17 if len(glyph) < 2 else 12); f.setBold(True); p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, glyph); p.end()
    return QIcon(pm)

def letter_icon(ch, italic=False, serif=True, size=23):
    """A single letter drawn in a serif face — used for the text tools so Artistic
    Text shows a fancy italic 'A' and Frame Text a plain serif 'T'."""
    pm = QPixmap(32, 32); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QApplication.palette().color(QPalette.WindowText))
    f = QFont('Georgia' if serif else 'Sans Serif')
    f.setStyleHint(QFont.Serif if serif else QFont.SansSerif)
    f.setPixelSize(size); f.setBold(True); f.setItalic(italic)
    p.setFont(f); p.drawText(pm.rect(), Qt.AlignCenter, ch); p.end()
    return QIcon(pm)

def list_icon():
    """A clear bulleted-list glyph (three dots + lines) — drawn so it never falls back
    to a blank/odd theme icon."""
    pm = QPixmap(32, 32); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    col = QApplication.palette().color(QPalette.WindowText)
    for y in (8, 16, 24):
        p.setPen(Qt.NoPen); p.setBrush(col); p.drawEllipse(QRectF(5, y - 2, 4.4, 4.4))
        p.setPen(QPen(col, 2.2)); p.drawLine(14, y, 27, y)
    p.end(); return QIcon(pm)

def add_button_icon():
    """A button outline with a '+' — distinct from the drag-to-size Button tool so the
    two no longer look like duplicates."""
    pm = QPixmap(32, 32); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    col = QApplication.palette().color(QPalette.WindowText)
    p.setPen(QPen(col, 2)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(QRectF(4, 10, 24, 12), 3, 3)
    p.setPen(QPen(col, 2.4)); p.drawLine(16, 13, 16, 19); p.drawLine(13, 16, 19, 16)
    p.end(); return QIcon(pm)

def studio_tab_icon(key):
    """A small, self-drawn representative icon for each right-side studio dock tab, so an
    adaptive (icon-only) tab bar still reads clearly when the full text labels won't fit.
    `key` is the panel's canonical name (Colour, Swatches, Line …). Returns a QIcon."""
    pm = QPixmap(22, 22); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    pal = QApplication.palette()
    ink = pal.color(QPalette.WindowText)
    acc = pal.color(QPalette.Highlight)
    def pen(w=1.6, c=None): p.setPen(QPen(c or ink, w)); p.setBrush(Qt.NoBrush)
    def glyph(ch, px=15, font='Sans Serif', italic=False):
        p.setPen(ink); f = QFont(font); f.setPixelSize(px); f.setBold(True); f.setItalic(italic)
        p.setFont(f); p.drawText(pm.rect(), Qt.AlignCenter, ch)
    k = key.lower()
    if k == 'colour':
        p.setPen(QPen(pal.color(QPalette.Mid), 1)); p.setBrush(QColor('#d94f4f'))
        p.drawRoundedRect(QRectF(3, 3, 16, 16), 3, 3)
    elif k == 'swatches':  # palette blob with daubs
        p.setPen(QPen(pal.color(QPalette.Mid), 1)); p.setBrush(pal.color(QPalette.Base))
        p.drawEllipse(QRectF(2.5, 3, 17, 16))
        for c, cx, cy in (('#d94f4f', 7, 8), ('#4f8fd9', 11.5, 7), ('#5bb85b', 14.5, 11), ('#e4b64c', 8, 13)):
            p.setPen(Qt.NoPen); p.setBrush(QColor(c)); p.drawEllipse(QRectF(cx - 1.6, cy - 1.6, 3.2, 3.2))
        p.setPen(Qt.NoPen); p.setBrush(pal.color(QPalette.Window)); p.drawEllipse(QRectF(12.5, 12.5, 4, 4))
    elif k == 'line':
        pen(2.2); p.drawLine(QPointF(4, 18), QPointF(18, 4))
    elif k == 'transparency':  # checkerboard
        p.setPen(Qt.NoPen)
        for ix in range(4):
            for iy in range(4):
                p.setBrush(QColor('#c9ccd0') if (ix + iy) % 2 else QColor('#f2f3f5'))
                p.drawRect(QRectF(3 + ix * 4, 3 + iy * 4, 4, 4))
    elif k == 'layers':  # stacked parallelograms
        for i, c in enumerate((QColor(acc).lighter(130), QColor(acc), QColor(acc).darker(130))):
            y = 5 + i * 4.3; p.setPen(QPen(pal.color(QPalette.Mid), 0.8)); p.setBrush(c)
            p.drawPolygon(QPolygonF([QPointF(11, y), QPointF(18, y + 2.2), QPointF(11, y + 4.4), QPointF(4, y + 2.2)]))
    elif k == 'fonts':
        glyph('F', 16, 'Georgia')
    elif k == 'character':
        glyph('A', 16, 'Georgia')
    elif k == 'paragraph':
        glyph('¶', 16, 'Georgia')
    elif k == 'align':  # left-aligned bars
        pen(1.9);
        for y, ln in ((6, 14), (10, 9), (14, 13), (18, 6)):
            p.drawLine(QPointF(4, y), QPointF(4 + ln, y))
    elif k == 'styles':  # star
        import math
        p.setPen(Qt.NoPen); p.setBrush(QColor('#e4b64c')); cx, cy, ro, ri = 11, 11, 8.5, 3.6
        pts = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5; rr = ro if i % 2 == 0 else ri
            pts.append(QPointF(cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        p.drawPolygon(QPolygonF(pts))
    elif k in ('task monitor', 'taskmonitor', 'task'):  # checklist
        for i, y in enumerate((5, 11, 17)):
            p.setPen(QPen(QColor('#5bb85b'), 1.8)); p.drawLine(QPointF(3, y), QPointF(5, y + 2)); p.drawLine(QPointF(5, y + 2), QPointF(8, y - 1.5))
            p.setPen(QPen(ink, 1.6)); p.drawLine(QPointF(11, y), QPointF(19, y))
    elif k == 'transform':  # two-headed resize arrow (NW-SE)
        pen(1.8); p.drawLine(QPointF(5, 5), QPointF(17, 17))
        p.setBrush(ink); p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(5, 5), QPointF(10, 5), QPointF(5, 10)]))
        p.drawPolygon(QPolygonF([QPointF(17, 17), QPointF(12, 17), QPointF(17, 12)]))
    elif k == 'site':
        pen(1.6); p.drawRect(QRectF(4, 5, 14, 12)); p.drawLine(QPointF(4, 9), QPointF(18, 9))
        p.setBrush(ink); p.setPen(Qt.NoPen); p.drawEllipse(QRectF(5.5, 6.3, 1.5, 1.5))
    elif k == 'assets':
        pen(1.6); p.drawRect(QRectF(4, 5, 14, 12))
        p.setBrush(acc); p.setPen(Qt.NoPen)
        p.drawEllipse(QRectF(7, 8, 3, 3))
        p.drawPolygon(QPolygonF([QPointF(5, 16), QPointF(10, 10), QPointF(13, 14), QPointF(15, 11.5), QPointF(17, 16)]))
    else:
        glyph(key[:1].upper() if key else '?')
    p.end(); return QIcon(pm)


def swatch_icon(col, size=16):
    pm = QPixmap(size, size); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    pal = QApplication.palette()
    p.setPen(QPen(pal.color(QPalette.Mid), 1))
    if col:
        p.setBrush(QColor(col)); p.drawRoundedRect(QRectF(.5, .5, size - 1, size - 1), 3, 3)
    else:
        p.setBrush(pal.color(QPalette.Base)); p.drawRoundedRect(QRectF(.5, .5, size - 1, size - 1), 3, 3)
        p.setPen(QPen(QColor('#d03b3b'), 1.5)); p.drawLine(QPointF(2, size - 2), QPointF(size - 2, 2))
    p.end(); return QIcon(pm)


class SpectrumBar(QWidget):
    """A 2-D colour spectrum (hue across, brightness down) like Serif's Colour tab.
    Click or drag to pick; on_pick gets a '#rrggbb' string, on_release ends the gesture."""
    def __init__(self, on_pick, on_release=None, parent=None):
        super().__init__(parent)
        self.on_pick, self.on_release = on_pick, on_release
        self.setMinimumHeight(160); self.setCursor(Qt.CrossCursor)  # TV-screen proportions

    def paintEvent(self, e):
        p = QPainter(self); r = self.rect(); w, h = self.width(), self.height()
        hue = QLinearGradient(0, 0, w, 0)
        for i in range(7): hue.setColorAt(i / 6, QColor.fromHsv((i * 60) % 360, 255, 255))
        p.fillRect(r, hue)
        wg = QLinearGradient(0, 0, 0, h); wg.setColorAt(0, QColor(255, 255, 255, 255)); wg.setColorAt(.5, QColor(255, 255, 255, 0))
        p.fillRect(r, wg)
        bg = QLinearGradient(0, 0, 0, h); bg.setColorAt(.5, QColor(0, 0, 0, 0)); bg.setColorAt(1, QColor(0, 0, 0, 255))
        p.fillRect(r, bg)
        p.setPen(QPen(QApplication.palette().color(QPalette.Mid), 1)); p.drawRect(0, 0, w - 1, h - 1); p.end()

    def _emit(self, e):
        img = self.grab().toImage()
        x = min(max(0, int(e.position().x())), self.width() - 1)
        y = min(max(0, int(e.position().y())), self.height() - 1)
        self.on_pick(QColor(img.pixel(x, y)).name())

    def mousePressEvent(self, e): self._emit(e)
    def mouseMoveEvent(self, e):
        if e.buttons(): self._emit(e)
    def mouseReleaseEvent(self, e):
        if self.on_release: self.on_release()


class CropWidget(QWidget):
    """Shows a picture scaled to fit and lets the user drag out a rectangle to keep.
    `changed` (if set) fires whenever the selection changes so a dialog can enable OK."""
    def __init__(self, img, parent=None):
        super().__init__(parent)
        self.img = img; self.sel = None; self._drag = None; self.changed = None
        self.setMinimumSize(360, 280); self.setCursor(Qt.CrossCursor)

    def _fit(self):
        w, h = self.width(), self.height()
        iw, ih = max(1, self.img.width()), max(1, self.img.height())
        s = min(w / iw, h / ih)
        dw, dh = iw * s, ih * s
        return QRectF((w - dw) / 2, (h - dh) / 2, dw, dh), s

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), self.palette().color(QPalette.Window).darker(130))
        disp, _ = self._fit()
        p.drawImage(disp, self.img)
        if self.sel:
            r = self.sel.intersected(disp)
            dim = QColor(0, 0, 0, 120); p.setPen(Qt.NoPen); p.setBrush(dim)
            # dim everything outside the selection
            p.drawRect(QRectF(disp.left(), disp.top(), disp.width(), r.top() - disp.top()))
            p.drawRect(QRectF(disp.left(), r.bottom(), disp.width(), disp.bottom() - r.bottom()))
            p.drawRect(QRectF(disp.left(), r.top(), r.left() - disp.left(), r.height()))
            p.drawRect(QRectF(r.right(), r.top(), disp.right() - r.right(), r.height()))
            pen = QPen(QColor('#ffffff'), 1.5, Qt.DashLine); p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawRect(r)
        p.end()

    def mousePressEvent(self, e):
        self._drag = e.position(); self.sel = QRectF(e.position(), e.position()); self.update()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.sel = QRectF(self._drag, e.position()).normalized(); self.update()
            if self.changed: self.changed()

    def mouseReleaseEvent(self, e):
        self._drag = None
        if self.changed: self.changed()

    def crop_rect_img(self):
        """The selection mapped to image pixel coords, or None if too small."""
        disp, s = self._fit()
        if not self.sel: return None
        r = self.sel.intersected(disp)
        if r.width() < 5 or r.height() < 5: return None
        return QRect(int((r.x() - disp.x()) / s), int((r.y() - disp.y()) / s),
                     max(1, int(r.width() / s)), max(1, int(r.height() / s)))


class ThumbGrid(QListWidget):
    """Icon grid whose thumbnails grow with the panel and reflow between columns:
    two columns at the default width, one when narrowed, more (and larger) when widened.
    Thumbnails can be dragged OUT onto the page to place them, and picture files dragged
    IN from another app are imported (emitted via `filesDropped`)."""
    filesDropped = Signal(list)   # list of local picture file paths dropped onto the panel

    def __init__(self, min_cell=86, max_cell=170, parent=None):
        super().__init__(parent)
        self._min, self._max = min_cell, max_cell
        self.setViewMode(QListWidget.IconMode); self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Static); self.setUniformItemSizes(True)
        self.setWordWrap(False); self.setSpacing(2)
        # Pin the vertical scrollbar on so the viewport width never changes when the
        # scrollbar would otherwise appear/disappear. That toggling was what made the
        # column count oscillate between 3 and 4 (and the thumbnails jitter in size).
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # Drag a thumbnail out to place it; accept picture files dropped in from elsewhere.
        # (Scrolling is by the wheel and the always-on scrollbar, not by dragging the body.)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.CopyAction)
        self.setAcceptDrops(True)
        self._press = None

    # Start the drag ourselves from the mouse handlers rather than relying on
    # QListView's built-in dispatch: in IconMode with Movement.Static the view
    # often never calls startDrag on real input, so dragging a thumbnail out did
    # nothing. Driving QDrag manually makes it work regardless of that quirk.
    def mousePressEvent(self, e):
        self._press = e.position().toPoint() if e.button() == Qt.LeftButton else None
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if ((e.buttons() & Qt.LeftButton) and self._press is not None
                and (e.position().toPoint() - self._press).manhattanLength() >= QApplication.startDragDistance()):
            it = self.itemAt(self._press); self._press = None
            if it and it.data(Qt.UserRole):
                self._begin_drag(it); return
        super().mouseMoveEvent(e)

    def _begin_drag(self, it):
        key = it.data(Qt.UserRole)
        md = QMimeData(); md.setData(ASSET_MIME, QByteArray(str(key).encode()))
        drag = QDrag(self); drag.setMimeData(md)
        pm = it.icon().pixmap(self.iconSize())
        if not pm.isNull():
            drag.setPixmap(pm); drag.setHotSpot(QPoint(pm.width() // 2, pm.height() // 2))
        drag.exec(Qt.CopyAction)

    def startDrag(self, actions):   # fallback if the view ever dispatches it
        it = self.currentItem()
        if it and it.data(Qt.UserRole): self._begin_drag(it)

    @staticmethod
    def _moz_url(md):
        """URL out of Firefox/Chrome's text/x-moz-url (UTF-16 'URL\\nTitle'), or None."""
        if not md.hasFormat('text/x-moz-url'): return None
        raw = bytes(md.data('text/x-moz-url'))
        for enc in ('utf-16', 'utf-8'):
            try:
                s = raw.decode(enc).split('\n', 1)[0].strip()
                if s.lower().startswith(('http://', 'https://')): return s
            except Exception:
                pass
        return None

    @staticmethod
    def _html_img(md):
        """First <img src="http…"> inside dropped text/html (how some browsers drag), or None."""
        if not md.hasHtml(): return None
        m = re.search(r'<img[^>]+src\s*=\s*["\']?(https?://[^"\'> ]+)', md.html(), re.I)
        return m.group(1) if m else None

    @staticmethod
    def _can_drop(md):
        """Cheap test (safe to call on every drag-move) for a droppable picture: a local
        image file, ANY web URL (dragged from a browser — extensionless CDN URLs included;
        validated as an image only on drop), an <img> in dropped HTML, or an embedded
        bitmap. Our own thumbnail drags (ASSET_MIME) are not 'drops in'."""
        if md.hasFormat(ASSET_MIME): return False
        if md.hasImage(): return True
        if md.hasUrls():
            for u in md.urls():
                if u.isLocalFile():
                    if os.path.splitext(u.toLocalFile())[1].lower() in IMG_DROP_EXTS: return True
                elif u.scheme() in ('http', 'https'):
                    return True
        return bool(ThumbGrid._html_img(md) or ThumbGrid._moz_url(md))

    @staticmethod
    def _image_sources(md):
        """Resolve a drop into picture sources, called once at drop time. Each is a
        tuple ('file', path) | ('url', http-url) | ('img', QImage). Local files win over
        remote URLs, which win over an embedded bitmap, so a single browser image isn't
        imported twice. Remote URLs keep ALL web links (not just .png/.jpg ones) — the
        downloader keeps a result only if the bytes actually decode as a picture."""
        if md.hasFormat(ASSET_MIME): return []
        files, remote = [], []
        if md.hasUrls():
            for u in md.urls():
                if u.isLocalFile():
                    p = u.toLocalFile()
                    if os.path.splitext(p)[1].lower() in IMG_DROP_EXTS: files.append(('file', p))
                elif u.scheme() in ('http', 'https'):
                    remote.append(('url', u.toString()))
        if files: return files
        if not remote:   # browsers that drag an <img> as HTML or a text/x-moz-url
            u = ThumbGrid._html_img(md) or ThumbGrid._moz_url(md)
            if u: remote.append(('url', u))
        if remote: return remote
        img = md.imageData()
        if isinstance(img, QImage) and not img.isNull(): return [('img', img)]
        return []

    def dragEnterEvent(self, e):
        (e.acceptProposedAction() if self._can_drop(e.mimeData()) else e.ignore())

    def dragMoveEvent(self, e):
        (e.acceptProposedAction() if self._can_drop(e.mimeData()) else e.ignore())

    def dropEvent(self, e):
        srcs = self._image_sources(e.mimeData())
        if srcs:
            e.acceptProposedAction(); self.filesDropped.emit(srcs)
        else:
            e.ignore()

    def resizeEvent(self, e):
        super().resizeEvent(e); self.relayout()

    def relayout(self):
        vw = self.viewport().width()
        cols = max(1, vw // self._min)
        cell = max(40, min(self._max, vw // cols - 2 * self.spacing() - 2))
        self.setIconSize(QSize(cell - 10, cell - 10)); self.setGridSize(QSize(cell, cell))
        for i in range(self.count()): self.item(i).setSizeHint(QSize(cell - 4, cell - 4))


TOOLS = [
    # id, label, theme icon names, fallback glyph, hint
    ('pointer', 'Pointer', ['tool-pointer', 'edit-select'], '↖', 'Click to select an object. Shift-click adds to the selection. Drag on empty space to select several.'),
    ('hand', 'Hand', ['transform-browse', 'tool-hand', 'hand'], '✋', 'Drag to scroll the page.'),
    ('zoom', 'Zoom', ['zoom-select', 'zoom-in'], '⌕', 'Click to zoom in. Shift-click to zoom out.'),
    (None,),
    ('artistic', 'Artistic Text', ['draw-text', 'format-text-bold'], 'A', 'Click to type artistic text, or drag to set its size. Resizing artistic text scales it.'),
    ('text', 'Creative Frame Text', ['insert-text-frame', 'text-frame-link', 'insert-text'], '¶', 'Drag to create a text frame, then type. Text wraps inside the frame.'),
    ('table', 'Table', ['insert-table', 'table'], '▦', 'Drag to place a table. Double-click a table to edit its cells.'),
    (None,),
    ('picture', 'Picture', ['insert-image', 'image-x-generic'], '▣', 'Drag to place a picture frame and choose a picture.'),
    ('lightbox', 'Lightbox Image', ['insert-image', 'zoom-in', 'image-x-generic'], '🔍', 'Drag to place a thumbnail that opens the full picture in an overlay when a visitor clicks it.'),
    ('gallery', 'Photo Gallery', ['view-presentation', 'folder-pictures', 'view-preview'], '▤', 'Drag to place a photo gallery, then choose the photos it shows in turn.'),
    ('rect', 'Rectangle', ['draw-rectangle'], '□', 'Drag to draw a rectangle. Hold Shift for a square.'),
    ('ellipse', 'Ellipse', ['draw-ellipse'], '○', 'Drag to draw an ellipse. Hold Shift for a circle.'),
    ('line', 'Line', ['draw-line'], '╱', 'Drag to draw a straight line.'),
    ('panel', 'Panel', ['view-grid', 'draw-rectangle', 'window'], '▭', 'Drag to place a Panel — a styled box (background, border, corner radius, padding) that groups the objects you put on top of it. On publish it wraps them in a div.'),
    (None,),
    ('nav', 'Navigation Bar', ['application-menu', 'view-list-details'], '☰', 'Drag to place a navigation bar. It lists the pages in your site automatically.'),
    ('button', 'Button', ['insert-button', 'dialog-ok'], '⬭', 'Drag to place a button, then give it a hyperlink.'),
    ('form', 'Form', ['view-form', 'document-edit'], '✎', 'Drag to place a contact form.'),
    ('search', 'Search Box', ['system-search', 'edit-find'], '⌕', 'Drag to place a search box — visitors type a term and it searches your site via Google, Bing or DuckDuckGo.'),
    ('share', 'Share Buttons', ['document-share', 'emblem-shared-symbolic', 'mail-forward'], '⇪', 'Drag to place a row of buttons that let visitors share the page on social media.'),
    ('html', 'HTML Code', ['text-html', 'code-context'], '</>', 'Drag to place an HTML fragment.'),
    ('youtube', 'YouTube Video', ['youtube', 'applications-multimedia', 'media-playback-start'], '▶', 'Drag to place a YouTube video that plays embedded in the page. Paste its link.'),
    ('vimeo', 'Vimeo Video', ['vimeo', 'applications-multimedia', 'media-playback-start'], '▶', 'Drag to place a Vimeo video that plays embedded in the page. Paste its link.'),
    ('audio', 'Audio', ['audio-x-generic', 'media-playback-start', 'audio-volume-high'], '♪', 'Drag to place an audio player. Choose a sound file or paste a link; it plays with the browser audio controls.'),
    ('map', 'Google Map', ['map', 'applications-geography', 'mark-location', 'find-location'], '📍', 'Drag to place an interactive Google Map, then type an address — no API key needed. Shows a pin where you are based.'),
    ('newsfeed', 'News Feed', ['application-rss+xml', 'view-list-details', 'rss'], '📰', 'Drag to place a scrolling News feed. It lists the sub-pages of the page it sits on automatically — every news story, newest first, each a card linking to its page.'),
    ('slider', 'Slider / Carousel', ['view-presentation', 'slideshow', 'view-preview'], '▦', 'Drag to place a slider, then add slides — each with a heading, caption, picture and an optional button. It publishes as a prev/next carousel with dots and auto-advance.'),
    ('paypal', 'PayPal Button', ['emblem-money', 'wallet-open', 'bookmark-new'], '💳', 'Drag to place a PayPal Buy Now, Add to Cart or Donate button. Set your PayPal email or hosted-button ID, the item and the price — it publishes PayPal’s own hosted-button form, no server needed.'),
    (None,),
    ('rotator', 'Text Rotator', ['format-text-bold', 'draw-text', 'view-refresh'], '↻', 'Drag to place a rotating headline that cycles through a list of phrases — great for “We Design / We Build / We Publish”. Set the phrases, speed and fade or slide.'),
    ('accordion', 'Accordion (FAQs)', ['view-list-details', 'application-menu', 'view-list-tree'], '▸', 'Drag to place an expand/collapse list of questions and answers (FAQs). Choose one-open or multi-open; it is fully keyboard-accessible when published.'),
    ('skills', 'Skills Chart', ['office-chart-bar', 'view-statistics', 'view-list-details'], '▮', 'Drag to place a set of labelled progress bars (label + %). Each bar animates from zero to its value when the visitor scrolls it into view.'),
    ('imgzoom', 'Image Zoom', ['zoom-in', 'insert-image', 'image-x-generic'], '🔍', 'Drag to place a picture that magnifies on hover or touch — a lens that follows the pointer, or zoom-the-whole-image. Ideal for product and detail shots.'),
    ('spin360', '360° Viewer', ['view-presentation', 'object-rotate-right', 'view-refresh'], '🔄', 'Drag to place a 360° product viewer. Add an ordered set of frames; visitors drag to rotate, or let it auto-spin.'),
    ('bgvideo', 'Background Video', ['applications-multimedia', 'video-x-generic', 'media-playback-start'], '🎬', 'Drag to place a muted, looping background video with an overlay tint and a heading/caption/button on top. Choose a video file or link, plus a poster image.'),
    ('popupform', 'Popup Form', ['view-form', 'mail-message-new', 'document-edit'], '✉', 'Drag to place a button that opens a contact form in a pop-up dialog. It uses the same submission options as the Form object (Netlify / Formspree / email).'),
    ('backtotop', 'Back to Top', ['go-top', 'go-up', 'arrow-up'], '⤒', 'Drag to place a floating “back to top” button that appears after the visitor scrolls down and glides back to the top. (You can also switch one on site-wide when you publish.)'),
    ('pageflip', 'Page Flip', ['book', 'x-office-address-book', 'view-pages-facing', 'view-presentation'], '📖', 'Drag to place a flip-book / page-turning viewer. Add an ordered set of page images (a magazine, brochure or booklet); visitors turn the pages with a 3D page-curl. Choose single pages or a two-page spread, and optional auto-play.'),
    ('beforeafter', 'Before / After', ['image-x-generic', 'view-split-left-right', 'object-flip-horizontal'], '◨', 'Drag to place a before/after image comparison. Choose a "before" and an "after" picture; visitors drag a divider to wipe between them (mouse or touch). Horizontal or vertical, with optional labels.'),
    ('lbgallery', 'Lightbox Gallery', ['view-presentation', 'folder-pictures', 'zoom-in'], '🖼', 'Drag to place a thumbnail gallery. Clicking a thumbnail opens the full picture in a full-screen overlay with prev/next arrows, keyboard control, captions and an optional thumbnail strip.'),
    ('tabs', 'Feature Tabs', ['view-list-details', 'application-menu', 'tab-new'], '▭', 'Drag to place a tabbed content panel — a row (or column) of tab buttons switching between panes of text. Keyboard-accessible; a no-JS visitor sees every pane stacked.'),
    ('ticker', 'News Ticker', ['application-rss+xml', 'media-seek-forward', 'view-list-details'], '≋', 'Drag to place a horizontal scrolling news ticker — a strip of headlines (each optionally linking somewhere) with an optional bold label on the left. Set the speed, direction and pause-on-hover.'),
    ('videoplayer', 'Video Player', ['video-x-generic', 'applications-multimedia', 'media-playback-start'], '▶', 'Drag to place an HTML5 video player with a poster image and native controls. Choose an MP4/WebM file or paste a link; options for autoplay, loop and responsive 16:9. No Flash, no external player.'),
    ('portfolio', 'Portfolio Grid', ['view-presentation', 'folder-pictures', 'view-filter'], '▦', 'Drag to place a filterable portfolio grid. Add items (picture + title + category); visitors use filter buttons to show only matching items, with a smooth transition. Items can open in a lightbox.'),
    ('hitcounter', 'Visitor Counter', ['view-statistics', 'office-chart-line', 'appointment-new'], '👁', 'Drag to place a classic visitor / hit counter — server-free. By default it counts visits from THIS browser (honest, per-device, via localStorage). Switch to “global” to show a shared total from a free CountAPI-style counter (give it a namespace and key).'),
]

class LinelessTree(QTreeWidget):
    """A tree that draws ONLY a ▸/▾ expand arrow for parent rows and NO connector lines
    (no vertical line through the arrows, no branch stubs). The arrow stays clickable."""
    def drawBranches(self, painter, rect, index):
        if not self.model().hasChildren(index):
            return  # leaf row: nothing (no line)
        from PySide6.QtGui import QPolygon
        from PySide6.QtCore import QPoint
        painter.save(); painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen); painter.setBrush(self.palette().text().color())
        cx = rect.right() - 10; cy = rect.center().y(); a = 4
        if self.isExpanded(index):
            tri = QPolygon([QPoint(cx - a, cy - a + 1), QPoint(cx + a, cy - a + 1), QPoint(cx, cy + a)])
        else:
            tri = QPolygon([QPoint(cx - a + 1, cy - a), QPoint(cx - a + 1, cy + a), QPoint(cx + a, cy)])
        painter.drawPolygon(tri); painter.restore()


# ----------------------------------------------------------------------------
# Canvas
# ----------------------------------------------------------------------------

class ObjItem(QGraphicsItem):
    def __init__(self, o, win, master=False):
        super().__init__()
        self.o, self.win, self.master, self.editing = o, win, master, False
        self.dy = 0
        self.sync()

    def sync(self):
        o = self.o
        self.prepareGeometryChange()
        self.setPos(o['x'], o['y'] + self.dy)
        self.setTransformOriginPoint(o['w'] / 2, o['h'] / 2)
        self.setRotation(o.get('rot', 0))
        self.setOpacity(o.get('opacity', 1))
        self.update()

    def boundingRect(self):
        pad = self.o.get('strokeW', 0) / 2 + 2
        if self.o['type'] == 'nav': pad += 40
        sh = self.o.get('shadow'); gl = self.o.get('glow')
        if sh: pad = max(pad, abs(sh.get('dx', 6)) + sh.get('blur', 8) + 8, abs(sh.get('dy', 6)) + sh.get('blur', 8) + 8)
        if gl: pad = max(pad, gl.get('blur', 12) + 8)
        fe = self.o.get('feather')
        if fe: pad = max(pad, fe.get('radius', 6) + 4)
        if self.o['type'] == 'line' and self.o.get('arrow', 'none') != 'none':
            pad = max(pad, 10 + self.o.get('strokeW', 2) * 2.5)
        # Reflection extends only DOWNWARD (object height + gap below), so widen the
        # bottom of the bounding rect rather than padding all four sides.
        rf = self.o.get('reflect'); bottom = 0.0
        if rf: bottom = self.o['h'] + rf.get('gap', 4) + 2
        return QRectF(-pad, -pad, self.o['w'] + 2 * pad, self.o['h'] + 2 * pad + bottom)

    def shape(self):
        path = QPainterPath(); path.addRect(QRectF(0, 0, self.o['w'], self.o['h'])); return path

    def paint(self, p, opt, widget=None):
        page = None if self.win.edit_master else self.win.page()
        paint_obj(p, self.o, self.win.site, page, hide_text=self.editing, edit=True)


class TextEditor(QGraphicsTextItem):
    def __init__(self, parent, win):
        super().__init__(parent); self.win = win

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        if e.reason() in (Qt.PopupFocusReason, Qt.ActiveWindowFocusReason): return
        QTimer.singleShot(0, self.win.finish_edit)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.win.finish_edit(); return
        super().keyPressEvent(e)

    def contextMenuEvent(self, e):
        """Right-click inside text: the usual Cut/Copy/Paste plus a Hyperlink entry
        that turns the highlighted words into a link."""
        from PySide6.QtWidgets import QMenu
        c = self.textCursor(); cb = QApplication.clipboard()
        hassel = c.hasSelection()
        m = QMenu()
        a_cut = m.addAction('Cut'); a_cut.setEnabled(hassel)
        a_copy = m.addAction('Copy'); a_copy.setEnabled(hassel)
        a_paste = m.addAction('Paste'); a_paste.setEnabled(bool(cb.text()))
        m.addSeparator()
        onlink = c.charFormat().isAnchor()
        a_link = m.addAction('Remove Link' if onlink and not hassel else 'Hyperlink…')
        a_link.setEnabled(hassel or onlink)
        m.addSeparator()
        a_all = m.addAction('Select All')
        chosen = m.exec(e.screenPos())
        if chosen is None: return
        if chosen is a_cut:
            cb.setText(c.selectedText()); c.removeSelectedText()
        elif chosen is a_copy:
            cb.setText(c.selectedText())
        elif chosen is a_paste:
            c.insertText(cb.text())
        elif chosen is a_all:
            c.select(QTextCursor.Document); self.setTextCursor(c)
        elif chosen is a_link:
            self.win.text_link_dialog()


class Canvas(QGraphicsView):
    HANDLES = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w']

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        self.setMouseTracking(True)
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setFrameShape(QFrame.NoFrame)
        self.setFocusPolicy(Qt.StrongFocus)
        self.zoom = 1.0
        self.drag = None
        self.marq = None
        self.ghost = None
        self._cross = None
        self.horizontalScrollBar().valueChanged.connect(lambda *_: win.update_rulers())
        self.verticalScrollBar().valueChanged.connect(lambda *_: win.update_rulers())
        self.setAcceptDrops(True); self.viewport().setAcceptDrops(True)   # drop assets or picture files onto the page

    # -- drag & drop onto the page
    def _accepts(self, md):
        return md.hasFormat(ASSET_MIME) or ThumbGrid._can_drop(md)

    def dragEnterEvent(self, e):
        (e.acceptProposedAction() if self._accepts(e.mimeData()) else e.ignore())

    def dragMoveEvent(self, e):
        (e.acceptProposedAction() if self._accepts(e.mimeData()) else e.ignore())

    def dropEvent(self, e):
        md = e.mimeData()
        pt = self.mapToScene(e.position().toPoint())
        if md.hasFormat(ASSET_MIME):
            self.win.place_asset_at(bytes(md.data(ASSET_MIME)).decode(), pt)
            e.acceptProposedAction(); return
        srcs = ThumbGrid._image_sources(md)
        if srcs:
            self.win.import_asset_files(srcs, place_at=pt); e.acceptProposedAction(); return
        e.ignore()

    # -- geometry
    def page_rect(self):
        return QRectF(0, 0, self.win.site['width'], self.win.page_h())

    def set_zoom(self, z, anchor=None):
        z = max(.1, min(8.0, z))
        if anchor is None: anchor = self.viewport().rect().center()
        before = self.mapToScene(anchor)
        self.zoom = z
        self.setTransform(QTransform.fromScale(z, z))
        after = self.mapToScene(anchor)
        d = (after - before)
        self.translate(d.x(), d.y())
        self.win.zoom_changed()

    def fit_width(self):
        # Never magnify past actual size: if the page is NARROWER than the viewport
        # (a wide/maximised window), show it at 100% — fixed width — instead of blowing
        # the 970px design up to 2-3× just to fill the canvas. Only shrink to fit when
        # the page is wider than the viewport.
        z = min(1.0, (self.viewport().width() - 60) / self.win.site['width'])
        self.set_zoom(z)
        self.centerOn(QPointF(self.win.site['width'] / 2, self.mapToScene(self.viewport().rect().center()).y()))

    # -- painting
    def drawBackground(self, p, rect):
        pal = self.palette()
        base = pal.color(QPalette.Window)
        paste = base.darker(118) if base.lightness() > 128 else base.darker(150)
        p.fillRect(rect, paste)
        pr = self.page_rect()
        p.fillRect(pr.translated(4 / self.zoom, 6 / self.zoom), QColor(0, 0, 0, 50))
        p.fillRect(pr, QColor(self.win.page_bg()))
        if self.win.show_grid:
            g = 20
            lum = QColor(self.win.page_bg()).lightness()
            col = QColor(0, 0, 0, 22) if lum > 128 else QColor(255, 255, 255, 26)
            pen = QPen(col, 0); p.setPen(pen)
            x = 0
            while x <= pr.width():
                p.drawLine(QPointF(x, 0), QPointF(x, pr.height())); x += g
            y = 0
            while y <= pr.height():
                p.drawLine(QPointF(0, y), QPointF(pr.width(), y)); y += g

    def handle_points(self, item):
        o = item.o; w, h = o['w'], o['h']
        loc = {'nw': (0, 0), 'n': (w / 2, 0), 'ne': (w, 0), 'e': (w, h / 2), 'se': (w, h), 's': (w / 2, h), 'sw': (0, h), 'w': (0, h / 2)}
        pts = {k: item.mapToScene(QPointF(*v)) for k, v in loc.items()}
        pts['rot'] = item.mapToScene(QPointF(w / 2, -22 / self.zoom))
        return pts

    def drawForeground(self, p, rect):
        win = self.win
        if win.crosshair and self._cross is not None:
            cp = QPen(QColor(110, 110, 120, 150), 0); cp.setCosmetic(True); p.setPen(cp)
            x, y = self._cross.x(), self._cross.y()
            p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
        hi = self.palette().color(QPalette.Highlight)
        cos = QPen(hi, 0); cos.setCosmetic(True)
        sel = win.sel_items()
        for it in sel:
            poly = it.mapToScene(QRectF(0, 0, it.o['w'], it.o['h']))
            pn = QPen(hi, 1.5); pn.setCosmetic(True)
            if it.o.get('locked'): pn.setStyle(Qt.DashLine)
            p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawPolygon(poly)
        if len(sel) == 1 and not sel[0].o.get('locked') and not win.editor:
            pts = self.handle_points(sel[0]); s = 4.5 / self.zoom
            p.setPen(cos)
            p.drawLine(pts['n'], pts['rot'])
            for k, pt in pts.items():
                p.setBrush(self.palette().color(QPalette.Base) if k != 'rot' else hi)
                pn = QPen(hi, 1.5); pn.setCosmetic(True); p.setPen(pn)
                if k == 'rot': p.drawEllipse(pt, s, s)
                else: p.drawRect(QRectF(pt.x() - s, pt.y() - s, 2 * s, 2 * s))
        for r_ in (self.marq, self.ghost):
            if r_:
                c = QColor(hi); c.setAlpha(40); p.setBrush(c); pn = QPen(hi, 1, Qt.DashLine); pn.setCosmetic(True); p.setPen(pn)
                p.drawRect(r_)
        # Grab grip at the page bottom edge: a short centred bar the user can drag to make
        # the page taller or shorter. Only on a normal page (not while editing a master).
        if not win.editor and not win.cur_master():
            pr = self.page_rect(); gw = 54 / self.zoom; th = 4 / self.zoom
            grip = QRectF(pr.width() / 2 - gw / 2, pr.height() - th / 2, gw, th)
            gc = QColor(hi); gc.setAlpha(150); p.setPen(Qt.NoPen); p.setBrush(gc)
            p.drawRoundedRect(grip, th / 2, th / 2)

    # -- hit testing
    def handle_at(self, vpos):
        sel = self.win.sel_items()
        if len(sel) != 1 or sel[0].o.get('locked'): return None
        for k, pt in self.handle_points(sel[0]).items():
            v = self.mapFromScene(pt)
            if abs(v.x() - vpos.x()) <= 6 and abs(v.y() - vpos.y()) <= 6: return k
        return None

    def obj_at(self, vpos, include_master=True):
        for it in self.items(vpos):
            if isinstance(it, ObjItem):
                return it
        return None

    def on_page_bottom(self, vpos):
        """True when the viewport point is on the page's bottom edge — the grab zone for
        dragging the page taller/shorter. Only on a normal page with the Pointer tool."""
        if self.win.editor or self.win.tool != 'pointer': return False
        pr = self.page_rect()
        bl = self.mapFromScene(QPointF(0, pr.height())); br = self.mapFromScene(QPointF(pr.width(), pr.height()))
        return abs(vpos.y() - bl.y()) <= 6 and (bl.x() - 12) <= vpos.x() <= (br.x() + 12)

    def snap(self, v):
        return round(v / 10) * 10 if self.win.snap_grid else round(v)

    # -- mouse
    def mousePressEvent(self, e):
        win = self.win; vpos = e.position().toPoint(); sp = self.mapToScene(vpos)
        if win._eyedrop:
            if e.button() == Qt.LeftButton:
                img = self.viewport().grab().toImage()
                r = img.devicePixelRatio() or 1
                win.eyedropped(img.pixelColor(int(vpos.x() * r), int(vpos.y() * r)).name())
            else:
                win.cancel_eyedropper()
            e.accept(); return
        if getattr(win, '_link_pick', False):
            win._link_pick = False; self.viewport().setCursor(Qt.ArrowCursor)
            if e.button() == Qt.LeftButton:
                it = self.obj_at(vpos)
                if it and not it.master and it.o['type'] not in ('nav', 'form', 'share'):
                    win.select([it.o['id']]); win.hyperlink_dialog()
                else:
                    win.hint('No linkable object there — click directly on a picture, text, button or box.')
            e.accept(); return
        if win.editor:
            if win.editor.sceneBoundingRect().contains(sp) and win.editor.isVisible():
                super().mousePressEvent(e); return
            win.finish_edit()
        self.setFocus()
        if e.button() == Qt.MiddleButton or (e.button() == Qt.LeftButton and win.tool == 'hand'):
            self.drag = dict(mode='pan', start=e.position(), h=self.horizontalScrollBar().value(), v=self.verticalScrollBar().value())
            self.viewport().setCursor(Qt.ClosedHandCursor); return
        if e.button() == Qt.RightButton:
            it = self.obj_at(vpos)
            if it and not it.master and it.o['id'] not in win.sel:
                win.select([it.o['id']])
            win.context_menu(e.globalPosition().toPoint(), it); return
        if e.button() != Qt.LeftButton: return
        if win.tool == 'pointer' and e.modifiers() & Qt.ControlModifier:
            it = self.obj_at(vpos)
            L = win.link_at(it, sp) if it else None
            if L: win.follow_link(L); return
        if win.tool == 'zoom':
            self.set_zoom(self.zoom / 1.25 if e.modifiers() & (Qt.ShiftModifier | Qt.AltModifier) else self.zoom * 1.25, vpos); return
        if win.tool == 'rotate':
            it = self.obj_at(vpos)
            if it and it.master:
                win.hint('That object is on the master page — edit the master to turn it.'); return
            if it and not it.o.get('locked'):
                win.select([it.o['id']])
                self.drag = dict(mode='rot', dir='rot', item=it, start=dict(it.o), pt=sp, snap=win.snapshot(), moved=False)
            else:
                win.hint('Click an object, then drag to turn it.')
            return
        if win.tool == 'crop':
            it = self.obj_at(vpos)
            if it and it.o['type'] == 'picture' and not it.o.get('locked') and it.o.get('src'):
                win.select([it.o['id']]); win.crop_picture(it.o)
            elif it and it.o['type'] == 'picture':
                win.hint('That picture frame has no image yet — double-click it to choose one first.')
            else:
                win.hint('Click a picture to crop it.')
            return
        hk = self.handle_at(vpos)
        if hk and win.tool == 'pointer':
            it = win.sel_items()[0]
            self.drag = dict(mode='rot' if hk == 'rot' else 'resize', dir=hk, item=it, start=dict(it.o), pt=sp, snap=win.snapshot(), moved=False)
            return
        if win.tool == 'pointer' and self.on_page_bottom(vpos):
            self.drag = dict(mode='pageh', pt=sp, start_h=win.page_h(), snap=win.snapshot(), moved=False)
            return
        if win.tool == 'pointer':
            it = self.obj_at(vpos)
            if it and it.master:
                win.hint(f"That object belongs to the master page “{win.master_of(win.page())['name']}”. Edit the master page to change it.")
                it = None
            if it:
                oid = it.o['id']
                if e.modifiers() & Qt.ShiftModifier:
                    win.select([x for x in win.sel if x != oid] if oid in win.sel else win.sel + [oid]); return
                if oid not in win.sel: win.select([oid])
                movers = [x for x in win.sel_items() if not x.o.get('locked')]
                self.drag = dict(mode='move', pt=sp, starts=[(x, x.o['x'], x.o['y']) for x in movers], snap=win.snapshot(), moved=False)
            else:
                if not e.modifiers() & Qt.ShiftModifier: win.select([])
                self.drag = dict(mode='marq', pt=sp, base=list(win.sel))
        else:
            self.drag = dict(mode='create', pt=sp, tool=win.tool)

    def mouseMoveEvent(self, e):
        win = self.win; vpos = e.position().toPoint(); sp = self.mapToScene(vpos)
        win.set_pos_label(sp)
        if win.crosshair:
            self._cross = sp; self.viewport().update()
        d = self.drag
        if not d:
            if win.editor: super().mouseMoveEvent(e); return
            if win.tool == 'pointer':
                it = self.obj_at(vpos, include_master=True)
                L = win.link_at(it, sp) if it else None
                if L:
                    words, ok = win.describe_link(L)
                    win.hint(('⚠ Broken link: ' if ok is False else 'Link → ') + words + '   (Ctrl+click to follow it)')
                    self._over_link = L
                    if e.modifiers() & Qt.ControlModifier: self.viewport().setCursor(Qt.PointingHandCursor); return
                elif getattr(self, '_over_link', None):
                    self._over_link = None; win.update_hint()
            hk = self.handle_at(vpos) if win.tool == 'pointer' else None
            cur = {'nw': Qt.SizeFDiagCursor, 'se': Qt.SizeFDiagCursor, 'ne': Qt.SizeBDiagCursor, 'sw': Qt.SizeBDiagCursor,
                   'n': Qt.SizeVerCursor, 's': Qt.SizeVerCursor, 'e': Qt.SizeHorCursor, 'w': Qt.SizeHorCursor}.get(hk)
            if hk == 'rot': cur = Qt.CrossCursor
            if cur is None:
                cur = {'pointer': Qt.ArrowCursor, 'hand': Qt.OpenHandCursor, 'zoom': Qt.PointingHandCursor}.get(win.tool, Qt.CrossCursor)
                if win.tool == 'pointer':
                    it = self.obj_at(vpos)
                    if it and not it.master and not it.o.get('locked'): cur = Qt.SizeAllCursor
            if not hk and self.on_page_bottom(vpos): cur = Qt.SizeVerCursor   # page-height grip wins over empty-space
            self.viewport().setCursor(cur)
            return
        if d['mode'] == 'pan':
            delta = e.position() - d['start']
            self.horizontalScrollBar().setValue(int(d['h'] - delta.x())); self.verticalScrollBar().setValue(int(d['v'] - delta.y())); return
        dx, dy = sp.x() - d['pt'].x(), sp.y() - d['pt'].y()
        if d['mode'] == 'move':
            if not d['moved'] and abs(dx) + abs(dy) < 2 / self.zoom: return
            if not d['moved']: win.push_undo(d['snap']); d['moved'] = True
            if e.modifiers() & Qt.ShiftModifier:
                if abs(dx) > abs(dy): dy = 0
                else: dx = 0
            for it, x0, y0 in d['starts']:
                it.o['x'], it.o['y'] = self.snap(x0 + dx), self.snap(y0 + dy); it.sync()
            win.live_update()
        elif d['mode'] == 'resize':
            it, s0, k = d['item'], d['start'], d['dir']
            if not d['moved']: win.push_undo(d['snap']); d['moved'] = True
            a = math.radians(-s0.get('rot', 0))
            lx, ly = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
            x, y, w, h = s0['x'], s0['y'], s0['w'], s0['h']
            if 'e' in k: w = s0['w'] + lx
            if 'w' in k: w = s0['w'] - lx; x = s0['x'] + lx
            if 's' in k: h = s0['h'] + ly
            if 'n' in k: h = s0['h'] - ly; y = s0['y'] + ly
            keep = (e.modifiers() & Qt.ShiftModifier) or (s0['type'] == 'artistic' and len(k) == 2) or (s0['type'] == 'picture' and len(k) == 2 and not e.modifiers() & Qt.ControlModifier)
            if keep and len(k) == 2 and s0['h']:
                ratio = s0['w'] / s0['h']
                if abs(w / ratio) > abs(h): h = w / ratio
                else: w = h * ratio
                if 'w' in k: x = s0['x'] + s0['w'] - w
                if 'n' in k: y = s0['y'] + s0['h'] - h
            minv = 2 if s0['type'] == 'line' else 8
            if w < minv:
                if 'w' in k: x -= (minv - w)
                w = minv
            if h < minv:
                if 'n' in k: y -= (minv - h)
                h = minv
            o = it.o
            o['x'], o['y'], o['w'], o['h'] = self.snap(x), self.snap(y), max(minv, self.snap(w) or minv), max(minv, self.snap(h) or minv)
            if o['type'] == 'artistic':
                o['size'] = max(4, round(s0['size'] * o['h'] / s0['h']))
            it.sync(); win.live_update()
        elif d['mode'] == 'rot':
            it = d['item']; c = it.mapToScene(QPointF(it.o['w'] / 2, it.o['h'] / 2))
            if not d['moved']: win.push_undo(d['snap']); d['moved'] = True
            ang = math.degrees(math.atan2(sp.y() - c.y(), sp.x() - c.x())) + 90
            if e.modifiers() & Qt.ShiftModifier: ang = round(ang / 15) * 15
            it.o['rot'] = round(((ang + 180) % 360) - 180, 1); it.sync(); win.live_update()
        elif d['mode'] == 'pageh':
            if not d['moved']: win.push_undo(d['snap']); d['moved'] = True
            newh = int(self.snap(max(200, d['start_h'] + dy)))
            win.set_page_height(newh)
            W = win.site['width']; self.scene().setSceneRect(QRectF(-300, -200, W + 600, newh + 400))
            win.live_update()
        elif d['mode'] in ('marq', 'create'):
            r_ = QRectF(d['pt'], sp).normalized()
            if d['mode'] == 'create' and e.modifiers() & Qt.ShiftModifier and d['tool'] in ('rect', 'ellipse', 'picture'):
                s_ = max(r_.width(), r_.height()); r_ = QRectF(r_.topLeft(), QSizeF(s_, s_))
            if d['mode'] == 'marq': self.marq = r_
            else: self.ghost = r_
            self.viewport().update()

    def mouseReleaseEvent(self, e):
        win = self.win; d = self.drag; self.drag = None
        if win.editor and not d: super().mouseReleaseEvent(e); return
        if not d: return
        sp = self.mapToScene(e.position().toPoint())
        if d['mode'] == 'pan':
            self.viewport().setCursor(Qt.OpenHandCursor if win.tool == 'hand' else Qt.ArrowCursor); return
        if d['mode'] == 'marq':
            r_ = self.marq; self.marq = None
            if r_ and r_.width() > 2:
                ids = [it.o['id'] for it in win.layer_items() if r_.contains(it.sceneBoundingRect().adjusted(2, 2, -2, -2)) and not it.o.get('hidden')]
                win.select(list(dict.fromkeys(d['base'] + ids)))
            else:
                self.viewport().update()
            return
        if d['mode'] == 'create':
            self.ghost = None
            r_ = QRectF(d['pt'], sp).normalized()
            win.create_object(d['tool'], d['pt'], sp, r_, e.modifiers() & Qt.ShiftModifier)
            return
        if d.get('moved'):
            win.dirty = True; win.refresh()

    def mouseDoubleClickEvent(self, e):
        win = self.win
        if win.editor: super().mouseDoubleClickEvent(e); return
        if win.tool != 'pointer': return
        it = self.obj_at(e.position().toPoint())
        if it and it.master:
            if it.o['type'] == 'nav' and not it.o.get('locked'):
                win.edit_object(it.o); return   # let the nav bar be edited straight from any page
            win.hint('This object is on the master page. Use Site ▸ Master Pages ▸ Edit to change it.'); return
        if it: win.edit_object(it.o)

    def wheelEvent(self, e):
        mods = e.modifiers()
        if mods & Qt.ShiftModifier:
            # Shift+wheel: horizontal scroll. Qt usually maps the wheel's Y delta onto the
            # horizontal bar when Shift is held, but do it explicitly so it works regardless
            # of which delta axis the mouse reports.
            d = e.angleDelta().x() or e.angleDelta().y()
            sb = self.horizontalScrollBar(); sb.setValue(sb.value() - d)
            e.accept(); return
        if mods & Qt.ControlModifier or not mods:
            # Plain wheel OR Ctrl+wheel: ZOOM in/out centred on the cursor (clamped by set_zoom).
            # (Vertical scrolling is still available via the scrollbar / arrow keys.)
            self.set_zoom(self.zoom * (1.15 if e.angleDelta().y() > 0 else 1 / 1.15), e.position().toPoint())
            e.accept(); return
        super().wheelEvent(e)

    def keyPressEvent(self, e):
        win = self.win
        if win._eyedrop and e.key() == Qt.Key_Escape:
            win.cancel_eyedropper(); return
        if win.editor: super().keyPressEvent(e); return
        k = e.key()
        if k in (Qt.Key_Delete, Qt.Key_Backspace): win.delete_sel(); return
        if k == Qt.Key_Escape:
            win.cancel_link_pick(); win.set_tool('pointer'); win.select([]); return
        if k in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down) and win.sel:
            step = 10 if e.modifiers() & Qt.ShiftModifier else 1
            dx = {Qt.Key_Left: -step, Qt.Key_Right: step}.get(k, 0); dy = {Qt.Key_Up: -step, Qt.Key_Down: step}.get(k, 0)
            win.commit()
            for o in win.sel_objs():
                if not o.get('locked'): o['x'] += dx; o['y'] += dy
            win.refresh(); return
        if k in (Qt.Key_Return, Qt.Key_Enter) and len(win.sel) == 1:
            win.edit_object(win.sel_objs()[0]); return
        super().keyPressEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e); self.win.update_rulers()


class CornerToggle(QWidget):
    """The ruler-intersection square: click to switch between the mouse pointer and
    the crosshair guide. Draws a NW-pointing arrow (mouse) or a crosshair (on)."""
    def __init__(self, win):
        super().__init__()
        self.win = win; self.setFixedSize(20, 20); self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Switch between the mouse pointer and the crosshair")

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette(); p.fillRect(self.rect(), pal.color(QPalette.Window).darker(112))
        ink = pal.color(QPalette.WindowText)
        if getattr(self.win, "crosshair", False):
            p.setPen(QPen(ink, 1.4))
            p.drawLine(10, 3, 10, 7); p.drawLine(10, 13, 10, 17)
            p.drawLine(3, 10, 7, 10); p.drawLine(13, 10, 17, 10)
            p.setPen(Qt.NoPen); p.setBrush(ink); p.drawEllipse(QPointF(10, 10), 1.2, 1.2)
        else:
            p.setPen(QPen(ink, 1.2)); p.setBrush(ink)
            p.drawPolygon(QPolygonF([QPointF(5, 4), QPointF(5, 15), QPointF(8, 12),
                                     QPointF(10.5, 17), QPointF(12, 16), QPointF(9.5, 11), QPointF(13, 11)]))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.win.toggle_crosshair(); self.update()


class Ruler(QWidget):
    def __init__(self, view, horiz):
        super().__init__()
        self.view, self.horiz, self.mouse = view, horiz, None
        if horiz: self.setFixedHeight(20)
        else: self.setFixedWidth(20)

    def paintEvent(self, ev):
        p = QPainter(self); pal = self.palette()
        bg = pal.color(QPalette.Window); fg = pal.color(QPalette.WindowText); dim = QColor(fg); dim.setAlpha(140)
        p.fillRect(self.rect(), bg)
        v = self.view; z = v.zoom
        o = v.mapFromScene(QPointF(0, 0))
        origin = o.x() if self.horiz else o.y()
        length = self.width() if self.horiz else self.height()
        major = next((m for m in (10, 20, 50, 100, 200, 500, 1000, 2000) if m * z >= 70), 2000)
        minor = major / (10 if major * z >= 100 else 5)
        # selection extent
        sel = v.win.sel_items()
        if sel:
            br = sel[0].sceneBoundingRect()
            for it in sel[1:]: br = br.united(it.sceneBoundingRect())
            a, b = (br.left(), br.right()) if self.horiz else (br.top(), br.bottom())
            hc = pal.color(QPalette.Highlight); hc.setAlpha(60)
            if self.horiz: p.fillRect(QRectF(origin + a * z, 0, (b - a) * z, 20), hc)
            else: p.fillRect(QRectF(0, origin + a * z, 20, (b - a) * z), hc)
        f = QFont(); f.setPixelSize(9); p.setFont(f)
        start = math.floor((-origin / z) / minor) * minor
        val = start
        while True:
            px = origin + val * z
            if px > length: break
            is_major = abs(val / major - round(val / major)) < 1e-6
            ln = 10 if is_major else 4
            p.setPen(dim)
            if self.horiz:
                p.drawLine(QPointF(px, 20 - ln), QPointF(px, 20))
                if is_major: p.setPen(fg); p.drawText(QPointF(px + 3, 9), f'{int(val)}')
            else:
                p.drawLine(QPointF(20 - ln, px), QPointF(20, px))
                if is_major:
                    p.save(); p.setPen(fg); p.translate(9, px + 3); p.rotate(90); p.drawText(QPointF(0, 0), f'{int(val)}'); p.restore()
            val += minor
        if self.mouse is not None:
            p.setPen(QPen(pal.color(QPalette.Highlight), 1))
            m = origin + self.mouse * z
            if self.horiz: p.drawLine(QPointF(m, 0), QPointF(m, 20))
            else: p.drawLine(QPointF(0, m), QPointF(20, m))
        p.setPen(pal.color(QPalette.Mid))
        if self.horiz: p.drawLine(0, 19, self.width(), 19)
        else: p.drawLine(19, 0, 19, self.height())

# ----------------------------------------------------------------------------
# Small widgets & dialogs
# ----------------------------------------------------------------------------

class ColorButton(QToolButton):
    def __init__(self, color, on_pick, title='Colour', allow_none=False, parent=None):
        super().__init__(parent)
        self.color, self.on_pick, self.title, self.allow_none = color, on_pick, title, allow_none
        self.setToolTip(title); self.setIcon(swatch_icon(color, 18)); self.setAutoRaise(True)
        # Every colour button gets a dropdown: choose in a dialog, pick from the
        # screen (eyedropper), and — when allowed — clear to None. The plain click
        # still opens the colour dialog, so existing behaviour is unchanged.
        m = QMenu(self)
        m.addAction('Choose colour…', self.pick)
        m.addAction(ticon(['color-picker', 'gtk-color-picker', 'tool-measure', 'input-tablet'], '⊙'),
                    'Pick from screen', self.pick_screen)
        if allow_none:
            m.addAction(swatch_icon('', 16), 'None', lambda: self.on_pick(''))
        self.setMenu(m); self.setPopupMode(QToolButton.MenuButtonPopup)
        self.clicked.connect(self.pick)

    def pick(self):
        # Build the colour dialog non-statically so we can drop an eyedropper
        # button right into it — "Pick from screen" sits in the popup itself,
        # next to the usual colour choices, not hidden in a menu.
        dlg = QColorDialog(QColor(self.color or '#ffffff'), self.window())
        dlg.setWindowTitle(self.title)
        dlg.setOption(QColorDialog.DontUseNativeDialog, True)   # so our button is shown
        eye = QPushButton(ticon(['color-picker', 'gtk-color-picker', 'tool-measure', 'input-tablet'], '⊙'),
                          '  Pick from screen')
        eye.setToolTip('Pick a colour from anywhere on your screen')
        def from_screen():
            hx = self._screen_hex()
            if hx:
                dlg.setCurrentColor(QColor(hx)); dlg.accept()
        eye.clicked.connect(from_screen)
        lay = dlg.layout()
        if lay is not None: lay.addWidget(eye)
        if dlg.exec() == QDialog.Accepted:
            c = dlg.currentColor()
            if c.isValid(): self.on_pick(c.name())

    @staticmethod
    def _screen_hex():
        """Grab one colour from anywhere on screen and return it as #rrggbb, or None.
        On Wayland (Hyprland) Qt's own eyedropper is unreliable, so shell out to a
        desktop picker: hyprpicker first, then grim+slurp."""
        if shutil.which('hyprpicker'):
            try:
                r = subprocess.run(['hyprpicker', '-a', '-f', 'hex'],
                                   capture_output=True, text=True, timeout=30)
                hx = ColorButton._valid_hex(r.stdout.strip())
                if hx: return hx
            except Exception:
                pass
        if shutil.which('grim') and shutil.which('slurp'):
            try:
                g = subprocess.run(['slurp', '-p'], capture_output=True, text=True, timeout=30)
                geom = g.stdout.strip()
                if geom:
                    f = os.path.join(tempfile.gettempdir(), 'webcreator_pick.png')
                    subprocess.run(['grim', '-g', geom, f], timeout=30, check=True)
                    img = QImage(f)
                    try: os.remove(f)
                    except OSError: pass
                    if not img.isNull():
                        return ColorButton._valid_hex(QColor(img.pixel(0, 0)).name())
            except Exception:
                pass
        return None

    def pick_screen(self):
        """Menu entry: pick a colour from the screen and apply it directly."""
        hx = self._screen_hex()
        if hx:
            self.on_pick(hx)

    @staticmethod
    def _valid_hex(s):
        s = (s or '').strip()
        if not s.startswith('#'): s = '#' + s
        return s.lower() if re.fullmatch(r'#[0-9a-fA-F]{6}', s) else None


def form_dialog(parent, title, rows, extra=None):
    dlg = QDialog(parent); dlg.setWindowTitle(title)
    lay = QVBoxLayout(dlg); form = QFormLayout(); lay.addLayout(form)
    for label, w in rows: form.addRow(label, w)
    if extra: lay.addWidget(extra)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    return dlg


class StartupAssistant(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win; self.result_site = None; self.result_path = None; self.result_import = False; self.result_update = False
        self.result_webplus = None; self.result_url = None
        self.setWindowTitle(f'{APP} — Startup Assistant'); self.resize(1040, 660)
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        # App banner across the very top of the welcome screen.
        if os.path.isfile(BANNER_IMG):
            _pm = QPixmap(BANNER_IMG)
            if not _pm.isNull():
                self.banner = QLabel(); self.banner.setAlignment(Qt.AlignCenter)
                self.banner.setPixmap(_pm.scaledToWidth(1040, Qt.SmoothTransformation))
                self.banner.setScaledContents(False); root.addWidget(self.banner)
        _body = QWidget(); root.addWidget(_body, 1)
        root = QVBoxLayout(_body); root.setContentsMargins(9, 9, 9, 9)
        self.upd = QFrame(); self.upd.setAutoFillBackground(True)
        pal = self.upd.palette(); pal.setColor(QPalette.Window, pal.color(QPalette.Highlight))
        pal.setColor(QPalette.WindowText, pal.color(QPalette.HighlightedText)); self.upd.setPalette(pal)
        ul = QHBoxLayout(self.upd); ul.setContentsMargins(12, 8, 8, 8)
        ic = QLabel(); ic.setPixmap(ticon(['system-software-update', 'update-none', 'download'], '↓').pixmap(22, 22)); ul.addWidget(ic)
        self.upd_label = QLabel(); self.upd_label.setWordWrap(True); ul.addWidget(self.upd_label, 1)
        self.upd_btn = QPushButton(); self.upd_btn.clicked.connect(self.do_update); ul.addWidget(self.upd_btn)
        self.upd.hide(); root.addWidget(self.upd)
        top = QHBoxLayout(); root.addLayout(top, 1)
        self.nav = QListWidget(); self.nav.setFixedWidth(210); self.nav.setIconSize(QSize(32, 32)); self.nav.setSpacing(4)
        for icon, text in ((ticon(['template', 'folder-templates', 'document-new-from-template'], 'T'), 'Use Design Template'),
                           (ticon(['document-new'], '+'), 'Start New Site'),
                           (ticon(['document-open'], '↥'), 'Open Saved Site')):
            self.nav.addItem(QListWidgetItem(icon, text))
        top.addWidget(self.nav)
        self.stack = QStackedWidget(); top.addWidget(self.stack, 1)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)

        # Templates — Serif's five steps: pick a branch, pick a template,
        # pick a colour scheme, untick the pages you don't want, open it.
        tp = QWidget(); tl = QVBoxLayout(tp)
        h = QLabel('<b>Choose a design template</b><br>Pick a design, choose a colour scheme, '
                   'untick any pages you don’t want, then open it.')
        h.setWordWrap(True); tl.addWidget(h)
        row = QHBoxLayout(); tl.addLayout(row, 1)

        left = QVBoxLayout(); row.addLayout(left)
        self.tfind = QLineEdit(); self.tfind.setPlaceholderText('Find a template…')
        self.tfind.setClearButtonEnabled(True); self.tfind.setFixedWidth(240)
        self.tfind.textChanged.connect(self.filter_templates); left.addWidget(self.tfind)
        self.ttree = QTreeWidget(); self.ttree.setHeaderHidden(True); self.ttree.setFixedWidth(240)
        left.addWidget(self.ttree, 1)
        self.tsites = {}            # (what, which, scheme) -> built site, built once
        self.build_template_tree()

        mid = QVBoxLayout(); row.addLayout(mid, 1)
        self.tprev = QLabel(); self.tprev.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.tprev.setMinimumSize(QSize(300, 280)); self.tprev.setFrameShape(QFrame.StyledPanel)
        # Ignored, so the preview fits the pane rather than the pane growing to
        # fit the preview: these are 480 and 960px pages in the same dialog.
        self.tprev.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self._tprev_img = None
        mid.addWidget(self.tprev, 1)
        self.tcap = QLabel(); self.tcap.setWordWrap(True); self.tcap.setTextFormat(Qt.RichText)
        mid.addWidget(self.tcap)

        pc = QVBoxLayout(); row.addLayout(pc)
        pc.addWidget(QLabel('Colour scheme:'))
        self.tscheme = QComboBox(); self.tscheme.setFixedWidth(210)
        self.tscheme.currentIndexChanged.connect(self.scheme_changed); pc.addWidget(self.tscheme)
        pc.addWidget(QLabel('Pages to include:'))
        self.plist = QListWidget(); self.plist.setFixedWidth(210); pc.addWidget(self.plist, 1)
        ob = QPushButton(ticon(['document-open'], ''), 'Open Template')
        ob.setDefault(True); ob.clicked.connect(self.open_template); pc.addWidget(ob)
        self.ttree.currentItemChanged.connect(lambda *_: self.show_template())
        self.ttree.itemDoubleClicked.connect(lambda *_: self.open_template())
        self.stack.addWidget(tp)

        # New
        npg = QWidget(); nl = QFormLayout(npg)
        nl.addRow(QLabel('<b>Start a new, blank site</b>'))
        self.nname = QLineEdit('My Site'); nl.addRow('Site name:', self.nname)
        # Defaults come from the last site made (stored in settings), falling back to 960x1100.
        def_w = str(win.settings.value('defaultWidth', '960'))
        def_h = int(win.settings.value('defaultHeight', 1100))
        self.nwidth = QComboBox(); self.nwidth.addItems(['960', '1000', '1200']); self.nwidth.setEditable(True)
        if self.nwidth.findText(def_w) < 0: self.nwidth.addItem(def_w)
        self.nwidth.setCurrentText(def_w); nl.addRow('Page width (px):', self.nwidth)
        self.nheight = QSpinBox(); self.nheight.setRange(200, 20000); self.nheight.setValue(def_h); nl.addRow('Page height (px):', self.nheight)
        self.nlayout = QComboBox()
        self.nlayout.addItem('Full width (one column)', 'full')
        self.nlayout.addItem('Two columns', '2col')
        self.nlayout.addItem('Three columns', '3col')
        self.nlayout.setToolTip('Lays guide text frames on the first page so you can drop content into columns.')
        nl.addRow('Column layout:', self.nlayout)
        self.nresp = QCheckBox('Responsive — scales to fit any screen (phones, tablets, desktop)')
        self.nresp.setToolTip('Off = classic fixed-width static site. On = the whole design shrinks to fit narrow screens.\nYou can also change this at Publish time.')
        nl.addRow('Screen:', self.nresp)
        cb = QPushButton(ticon(['document-new'], ''), 'Create Site'); cb.clicked.connect(self.create_new); nl.addRow('', cb)
        self.stack.addWidget(npg)

        # Open
        op = QWidget(); ol = QVBoxLayout(op)
        ol.addWidget(QLabel('<b>Open a saved site</b>'))
        self.rlist = QListWidget(); ol.addWidget(self.rlist, 1)
        for path in win.recent_files():
            it = QListWidgetItem(ticon(['application-x-webc', 'text-html', 'document-open'], ''), f'{os.path.basename(path)}\n{os.path.dirname(path)}')
            it.setData(Qt.UserRole, path); self.rlist.addItem(it)
        if not self.rlist.count(): self.rlist.addItem('No recent sites yet.')
        self.rlist.itemDoubleClicked.connect(self.open_recent)
        bh = QHBoxLayout(); ol.addLayout(bh)
        b2 = QPushButton(ticon(['document-open-folder', 'folder-open'], ''), 'Browse…'); b2.clicked.connect(self.browse); bh.addWidget(b2)
        from PySide6.QtWidgets import QToolButton as _ITB, QMenu as _IM
        imp = _ITB(); imp.setText('Import…'); imp.setIcon(ticon(['document-import'], ''))
        imp.setToolButtonStyle(Qt.ToolButtonTextBesideIcon); imp.setPopupMode(_ITB.InstantPopup)
        imp.setToolTip('Import a Serif WebPlus site, a website folder, or a web page from its URL')
        _im = _IM(imp)
        _im.addAction('WebPlus publication (.wpp)…', self.open_wpp)
        _im.addAction('Website folder…', self.import_site)
        _im.addAction('Web page from a URL…', self.import_url)
        imp.setMenu(_im); bh.addWidget(imp); bh.addStretch()
        self.stack.addWidget(op)

        bottom = QHBoxLayout(); root.addLayout(bottom)
        guide = QPushButton(ticon(['help-contents', 'system-help', 'help-browser'], '📖'), 'Quick Start Guide')
        guide.setToolTip('New here? A short guide to building and publishing a site with WEBcreator')
        guide.clicked.connect(win.open_quickstart); bottom.addWidget(guide)
        self.show_cb = QCheckBox('Show the Startup Assistant when the app opens')
        self.show_cb.setChecked(win.settings.value('showStartup', True, type=bool)); bottom.addWidget(self.show_cb); bottom.addStretch()
        openb = QPushButton(ticon(['document-open'], ''), 'Open')
        openb.setToolTip('Open the highlighted recent site (or Browse if none is selected)')
        openb.clicked.connect(self.open_highlighted)
        bottom.addWidget(openb)
        close = QPushButton('Close'); close.clicked.connect(self.reject); bottom.addWidget(close)
        self.nav.setCurrentRow(0); self.show_template()

        if getattr(win, 'update_source', None): self.show_update(win.update_version)

    def show_update(self, version):
        self.upd_label.setText(f'<b>A new version is available.</b> You have {VERSION}; version {version} is ready to install.')
        self.upd_btn.setText(f'Update to {version}'); self.upd.show()

    def do_update(self):
        self.result_update = True; self.accept()

    def done(self, r):
        self.win.settings.setValue('showStartup', self.show_cb.isChecked())
        if self.win.startup_dlg is self: self.win.startup_dlg = None
        super().done(r)

    # --- the template chooser ----------------------------------------------

    def build_template_tree(self):
        """The left-hand pane: our own designs, then Serif's own tree."""
        self.ttree.clear()
        ours = QTreeWidgetItem(self.ttree, ['Basic Templates'])
        for i, (name, kind, _fn) in enumerate(TEMPLATES):
            leaf = QTreeWidgetItem(ours, [f'{name} — {kind}'])
            leaf.setData(0, Qt.UserRole, ('ours', i))
        ours.setExpanded(True)
        for category, surfaces in serif_tree(chooser_only=False):
            node = QTreeWidgetItem(self.ttree, [category_label(category)])
            if not any(r.get('in_chooser') for _s, rows in surfaces for r in rows):
                node.setToolTip(0, 'Sample documents. Serif catalogued these but '
                                   'never offered them as something to start from.')
            for surface, rows in surfaces:
                under = QTreeWidgetItem(node, [surface or 'All']) if surface else node
                for r in rows:
                    leaf = QTreeWidgetItem(under, [r['name']])
                    leaf.setData(0, Qt.UserRole, ('serif', r['key']))
                    leaf.setToolTip(0, f"{len(r['pages'])} pages · {category_label(r['category'])}"
                                       + (f" · {r['surface']}" if r['surface'] else ''))
            node.setExpanded(category == 'Theme Layouts')
        first = ours.child(0)
        if first: self.ttree.setCurrentItem(first)

    def filter_templates(self, text):
        want = (text or '').strip().lower()
        it = QTreeWidgetItemIterator(self.ttree)
        while it.value():
            node = it.value()
            if node.data(0, Qt.UserRole):
                node.setHidden(bool(want) and want not in node.text(0).lower())
            it += 1
        for i in range(self.ttree.topLevelItemCount()):
            self.prune_branch(self.ttree.topLevelItem(i), bool(want))

    def prune_branch(self, node, searching):
        """Hide a branch with nothing left under it; open the ones with hits."""
        kids = [node.child(i) for i in range(node.childCount())]
        if not kids:
            return not node.isHidden()
        alive = [self.prune_branch(k, searching) for k in kids]
        node.setHidden(searching and not any(alive))
        if searching and any(alive): node.setExpanded(True)
        return any(alive)

    def chosen_template(self):
        it = self.ttree.currentItem()
        return it.data(0, Qt.UserRole) if it else None

    def template_site(self, what, which, scheme=None):
        """Build it once and keep it: 89 of these is too many to build eagerly."""
        key = (what, which, scheme)
        if key not in self.tsites:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self.tsites[key] = (TEMPLATES[which][2]() if what == 'ours'
                                    else serif_site(serif_row(which), scheme))
            finally:
                QApplication.restoreOverrideCursor()
        return self.tsites[key]

    def show_template(self, keep_scheme=False):
        chosen = self.chosen_template()
        self.plist.clear()
        if not chosen:
            self.tprev.clear(); self.tcap.clear(); self.tscheme.clear(); return
        what, which = chosen
        if not keep_scheme:
            self.tscheme.blockSignals(True); self.tscheme.clear()
            if what == 'serif':
                self.tscheme.addItems(serif_schemes(serif_row(which)))
            self.tscheme.setEnabled(what == 'serif')
            self.tscheme.blockSignals(False)
        scheme = self.tscheme.currentText() if what == 'serif' else None
        s = self.template_site(what, which, scheme or None)
        self._tprev_img = render_page_image(s, s['pages'][0], 560,
                                            crop=int(s['width'] * 1.45))
        self.fit_preview()
        if what == 'serif':
            r = serif_row(which)
            self.tcap.setText(
                f"<b>{H.escape(r['name'])}</b> — {H.escape(category_label(r['category']))}, "
                f"{H.escape(r['surface'])}<br>{len(r['pages'])} pages, "
                f"{s['width']}px wide, in {H.escape(scheme or '')}.")
        else:
            name, kind, _ = TEMPLATES[which]
            self.tcap.setText(f"<b>{H.escape(name)}</b> — {H.escape(kind)}<br>"
                              f"{len(s['pages'])} pages, {s['width']}px wide.")
        for i, p in enumerate(s['pages']):
            it = QListWidgetItem('    ' * min(3, p.get('level') or 0) + p['title'])
            it.setData(Qt.UserRole, p['id']); it.setCheckState(Qt.Checked)
            if i == 0:          # a site with no home page is not a site
                it.setFlags(Qt.ItemIsEnabled)
                it.setToolTip('Every site has a home page.')
            else:
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            self.plist.addItem(it)

    def fit_preview(self):
        # resize() is called in __init__, before this pane exists.
        if getattr(self, '_tprev_img', None) is None:
            if hasattr(self, 'tprev'): self.tprev.clear()
            return
        pm = QPixmap.fromImage(self._tprev_img)
        box = self.tprev.contentsRect().size() - QSize(12, 12)
        if box.width() > 40 and box.height() > 40:
            pm = pm.scaled(box, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.tprev.setPixmap(pm)

    def resizeEvent(self, ev):
        super().resizeEvent(ev); self.fit_preview()

    def scheme_changed(self, *_):
        if self.tscheme.isEnabled(): self.show_template(keep_scheme=True)

    def open_template(self):
        chosen = self.chosen_template()
        if not chosen: return
        what, which = chosen
        scheme = self.tscheme.currentText() if what == 'serif' else None
        s = copy.deepcopy(self.template_site(what, which, scheme or None))
        ticked = {self.plist.item(j).data(Qt.UserRole) for j in range(self.plist.count())
                  if self.plist.item(j).checkState() == Qt.Checked}
        ticked.add(s['pages'][0]['id'])
        # Unticking a page takes its sub-pages with it. The alternative is a
        # sub-page with no parent — in the Site tree, in the breadcrumb and in
        # every navigation bar on the site, which is where it would be seen.
        keep, dropped_at = set(), None
        for p in s['pages']:
            level = p.get('level') or 0
            if dropped_at is not None and level > dropped_at:
                continue
            dropped_at = None
            if p['id'] in ticked: keep.add(p['id'])
            else: dropped_at = level
        if not keep:
            QMessageBox.information(self, APP, 'Tick at least one page to include.'); return
        s['pages'] = [p for p in s['pages'] if p['id'] in keep]
        for o in [o for p in s['pages'] for o in p['objects']] + [o for m in s['masters'] for o in m['objects']]:
            if o.get('link') and o['link']['type'] == 'page' and o['link']['target'] not in keep: o['link'] = None
        if s['pages'] and not any(p['file'] == 'index.html' for p in s['pages']): s['pages'][0]['file'] = 'index.html'
        if s['pages'][0].get('level'): s['pages'][0]['level'] = 0
        self.result_site = s; self.accept()

    def create_new(self):
        try: w = max(320, min(4000, int(self.nwidth.currentText())))
        except ValueError: w = 960
        h = self.nheight.value()
        s = tpl_blank(self.nname.text().strip() or 'My Site', w, h)
        s['responsive'] = self.nresp.isChecked()
        # remember the size as the default for next time
        self.win.settings.setValue('defaultWidth', str(w)); self.win.settings.setValue('defaultHeight', h)
        # column layout: drop guide text frames on the first page
        layout = self.nlayout.currentData()
        ncol = {'2col': 2, '3col': 3}.get(layout, 1)
        if ncol > 1:
            margin, gap, top = 40, 24, 120
            colw = (w - 2 * margin - gap * (ncol - 1)) // ncol
            page = s['pages'][0]
            page.setdefault('objects', [])
            for i in range(ncol):
                x = margin + i * (colw + gap)
                page['objects'].append(mk('text', x, top, colw, max(300, h - top - 60),
                                          html=f'<p>Column {i + 1} — click to edit, or drag other items into place.</p>'))
        self.result_site = s
        self.accept()

    def open_recent(self, it):
        if it and it.data(Qt.UserRole): self.result_path = it.data(Qt.UserRole); self.accept()

    def open_highlighted(self):
        """Open the highlighted recent site. If none is selected, fall back to Browse."""
        it = self.rlist.currentItem()
        if it and it.data(Qt.UserRole):
            self.open_recent(it)
        else:
            self.browse()

    def import_site(self):
        self.result_import = True; self.accept()

    def import_url(self):
        from PySide6.QtWidgets import QInputDialog
        url, ok = QInputDialog.getText(self, 'Import web page', 'Web page address (URL):')
        if ok and url.strip():
            self.result_url = url.strip(); self.accept()

    def open_wpp(self):
        root = self.win.webplus_root()
        if not root: return
        last = self.win.settings.value('wppDir', os.path.expanduser('~'))
        path, _ = QFileDialog.getOpenFileName(self, 'Open WebPlus Site', last,
                                              f'WebPlus publications (*{WPP_EXT});;All files (*)')
        if not path: return
        self.win.settings.setValue('wppDir', os.path.dirname(path))
        self.result_webplus = (path, root); self.accept()

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Open Site', _just_dir('docs'), f'WEBcreator sites (*{EXT});;All files (*)')
        if path: self.result_path = path; self.accept()


# A single in-app preview window that shows the built site in a real web engine
# and lets you flip between Website (full desktop), Tablet and Phone widths —
# the embedded page is given exactly that CSS viewport, so a responsive site
# reflows for real (it hits the same @media breakpoints a real device would).
DEVICES = [
    ('website', 'Website', 'Full desktop browser width',   0,   0,   ['internet-web-browser', 'applications-internet']),
    ('tablet',  'Tablet',  'Tablet portrait (768×1024)',  768, 1024, ['computer', 'tablet', 'pda']),
    ('phone',   'Phone',   'Phone portrait (390×844)',    390,  844, ['phone', 'smartphone', 'pda']),
]


class DevicePreviewDialog(QDialog):
    def __init__(self, win, start_url, title_file):
        super().__init__(win)
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWidgets import QScrollArea, QToolButton
        self.win = win; self.start_url = start_url
        self.setWindowTitle(f'Preview — {title_file}')
        self.setWindowFlag(Qt.Window, True)
        self.resize(1180, 820)

        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)

        bar = QHBoxLayout(); bar.setContentsMargins(10, 8, 10, 8); bar.setSpacing(8)
        bar.addWidget(QLabel('Preview as:'))
        self.devgroup = QActionGroup(self); self.devgroup.setExclusive(True)
        self.devbtns = {}
        for mode, label, tip, _w, _h, icons in DEVICES:
            b = QToolButton(); b.setText(label); b.setIcon(ticon(icons, ''))
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setCheckable(True); b.setAutoRaise(True); b.setToolTip(tip)
            b.clicked.connect(lambda _=False, m=mode: self.set_device(m))
            bar.addWidget(b); self.devbtns[mode] = b
        bar.addSpacing(16)
        self.rotate = QToolButton(); self.rotate.setText('Rotate'); self.rotate.setIcon(ticon(['object-rotate-right', 'view-refresh'], '⟳'))
        self.rotate.setToolButtonStyle(Qt.ToolButtonTextBesideIcon); self.rotate.setAutoRaise(True)
        self.rotate.setToolTip('Swap width and height (portrait ↔ landscape)')
        self.rotate.clicked.connect(self.toggle_rotate); bar.addWidget(self.rotate)
        bar.addStretch()
        self.sizelbl = QLabel(''); self.sizelbl.setStyleSheet('color:palette(placeholder-text)'); bar.addWidget(self.sizelbl)
        obtn = QPushButton(ticon(['internet-web-browser'], ''), 'Open in Browser')
        obtn.setToolTip('Open this preview in your default web browser instead')
        obtn.clicked.connect(self.open_in_browser); bar.addWidget(obtn)
        barw = QWidget(); barw.setLayout(bar); barw.setStyleSheet('background:palette(window);color:palette(window-text);border-bottom:1px solid palette(mid)')
        root.addWidget(barw)

        # Light stage the "device" sits centred on.
        self.stage = QScrollArea(); self.stage.setWidgetResizable(True)
        self.stage.setStyleSheet('QScrollArea{background:palette(mid);border:none}')
        holder = QWidget(); holder.setStyleSheet('background:palette(mid)')
        hl = QVBoxLayout(holder); hl.setAlignment(Qt.AlignCenter)
        self.frame = QFrame()
        self.frame.setStyleSheet('QFrame{background:#fff;border:1px solid #111}')
        fl = QVBoxLayout(self.frame); fl.setContentsMargins(0, 0, 0, 0)
        self.view = QWebEngineView(); fl.addWidget(self.view)
        # Paint the web view white so a dark desktop palette never shows through any
        # uncovered area (matches a real browser, which defaults to a white canvas).
        self.view.page().setBackgroundColor(QColor('#ffffff'))
        hl.addWidget(self.frame)
        self.stage.setWidget(holder)
        root.addWidget(self.stage, 1)

        self.rotated = False
        self.view.load(QUrl.fromLocalFile(start_url))
        self.set_device('website')

    def _spec(self, mode):
        return next(d for d in DEVICES if d[0] == mode)

    def set_device(self, mode):
        self.mode = mode
        for m, b in self.devbtns.items(): b.setChecked(m == mode)
        _, _, _, w, h, _ = self._spec(mode)
        self.rotate.setEnabled(mode != 'website')
        if mode == 'website':
            # Fill the stage; no device frame, scroll inside the view like a browser.
            self.frame.setMaximumSize(16777215, 16777215)
            self.frame.setMinimumSize(0, 0)
            self.view.setMinimumSize(0, 0)
            self.frame.setStyleSheet('QFrame{background:#fff;border:none}')
            self.sizelbl.setText('Full width')
        else:
            if self.rotated: w, h = h, w
            self.frame.setStyleSheet('QFrame{background:#fff;border:1px solid #111}')
            self.frame.setFixedSize(w, h)
            self.view.setFixedSize(w, h)
            self.sizelbl.setText(f'{w} × {h} px')

    def toggle_rotate(self):
        self.rotated = not self.rotated
        if self.mode != 'website': self.set_device(self.mode)

    def open_in_browser(self):
        open_external(self.start_url, is_file=True)

# ----------------------------------------------------------------------------
# Main window
# ----------------------------------------------------------------------------

STANDARD = ['#000000', '#3a3a3a', '#757575', '#b0b0b0', '#e0e0e0', '#ffffff', '#7f1d1d', '#c0392b', '#e67e22', '#f1c40f',
            '#27ae60', '#16a085', '#2980b9', '#2c3e50', '#8e44ad', '#d35400', '#f5e6c8', '#dfe8e1']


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
        from PySide6.QtGui import QPainter, QColor
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        p.fillRect(self.rect(), pal.window().color().darker(108))
        edge = QColor(pal.mid().color())
        r = self.rect()
        if self.left: p.fillRect(r.right() - 1, r.top(), 1, r.height(), edge)
        else: p.fillRect(r.left(), r.top(), 1, r.height(), edge)
        # Arrow pointing into the window (▶ on the left edge, ◀ on the right edge).
        p.setPen(pal.text().color())
        f = QFont(); f.setPixelSize(11); p.setFont(f)
        arrow = '▸' if self.left else '◂'
        p.drawText(QRectF(0, 6, r.width(), 16), Qt.AlignCenter, arrow)
        # Side name rotated 90°, centred down the strip.
        p.save(); p.translate(r.width() / 2, r.height() / 2)
        p.rotate(90 if self.left else -90)
        f2 = QFont(); f2.setPixelSize(10); p.setFont(f2)
        p.drawText(QRectF(-r.height() / 2, -r.width() / 2, r.height(), r.width()),
                   Qt.AlignCenter, self.name)
        p.restore()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton: self.clicked.emit()
        super().mouseReleaseEvent(e)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings(ORG, 'WEBcreator')
        self.site = tpl_blank()
        self.path = None; self.dirty = False
        self.undo, self.redo = [], []
        self.cur_page = self.site['pages'][0]['id']
        self.edit_master = None
        self.sel = []
        self.tool = 'pointer'
        self.show_grid = self.settings.value('grid', False, type=bool)
        self.snap_grid = self.settings.value('snap', True, type=bool)
        self.crosshair = False
        self.editor = None; self.edit_id = None; self.edit_snap = None
        self._eyedrop = False
        self.clip = []
        self.items = {}
        self._ui_pending = False; self._updating = False
        self.sw_mode = 'fill'
        self.preview_dir = tempfile.mkdtemp(prefix='webcreator-preview-')
        self.startup_dlg = None

        self.setWindowIcon(ticon(['webcreator', 'applications-development-web', 'text-html'], 'W'))
        self.resize(1360, 860)
        self.build_canvas_area()
        self.load_bundled_fonts()
        self.build_actions()
        self.build_menus()
        self.build_toolbars()
        self.build_studio()
        self.build_status()
        self.restore_layout()
        self.style_separators()
        self.flatten_dock_tabs()
        self.setup_adaptive_tabs()
        self.refresh()
        QTimer.singleShot(0, self.flatten_dock_tabs)   # again once the tab bars are realised
        QTimer.singleShot(0, self.setup_adaptive_tabs)  # re-attach after tab bars are realised
        QTimer.singleShot(0, self.after_show)

    # ------------------------------------------------------------ helpers
    def page(self):
        return next((p for p in self.site['pages'] if p['id'] == self.cur_page), self.site['pages'][0])

    def master_of(self, p):
        return next((m for m in self.site['masters'] if m['id'] == p.get('master')), self.site['masters'][0])

    def cur_master(self):
        return next((m for m in self.site['masters'] if m['id'] == self.edit_master), None) if self.edit_master else None

    def layer(self):
        m = self.cur_master()
        return m['objects'] if m else self.page()['objects']

    def page_h(self):
        return self.site['height'] if self.edit_master else (self.page().get('height') or self.site['height'])

    def set_page_height(self, h):
        """Set the height of the current page (or the site default when editing a master).
        Used by dragging the page's bottom edge."""
        h = int(max(200, h))
        if self.edit_master: self.site['height'] = h
        else: self.page()['height'] = h

    def palette_accent(self):
        """Pick the most saturated 'accent' colour from the site palette (skipping
        whites/greys/near-black) for call-to-action buttons. Falls back to the app teal."""
        best, bs = '#2a7d6b', -1
        for hx in self.site.get('palette', []):
            c = QColor(hx)
            if not c.isValid(): continue
            _, s, v, _ = c.getHsv()
            if s < 60 or v < 40: continue
            if s > bs: best, bs = hx, s
        return best

    def ink_for(self, hx):
        """Black or white text, whichever reads better on the given background colour."""
        c = QColor(hx); lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
        return '#ffffff' if lum < 150 else '#222222'

    def page_bg(self):
        m = self.cur_master()
        if m: return m.get('bg') or self.site.get('bg') or '#ffffff'
        p = self.page(); return p.get('bg') or self.master_of(p).get('bg') or self.site.get('bg') or '#ffffff'

    def find(self, oid):
        for o in self.layer():
            if o['id'] == oid: return o
        return None

    def sel_objs(self):
        return [o for o in self.layer() if o['id'] in self.sel]

    def sel_items(self):
        return [self.items[i] for i in self.sel if i in self.items and not self.items[i].master]

    def layer_items(self):
        return [it for it in self.items.values() if not it.master]

    def snapshot(self):
        return json.dumps({k: v for k, v in self.site.items() if k != 'assets'})

    def push_undo(self, snap):
        self.undo.append(snap); self.undo = self.undo[-120:]; self.redo.clear(); self.dirty = True

    def commit(self):
        self.push_undo(self.snapshot())

    def restore(self, snap):
        assets = self.site.get('assets', {}); self.site = json.loads(snap); self.site['assets'] = assets

    def hint(self, text):
        self.hint_label.setText(text)

    # ------------------------------------------------------------ build UI
    def build_canvas_area(self):
        self.view = Canvas(self)
        self.rx, self.ry = Ruler(self.view, True), Ruler(self.view, False)
        corner = CornerToggle(self); self.corner_toggle = corner
        self.banner = QFrame(); bl = QHBoxLayout(self.banner); bl.setContentsMargins(10, 6, 10, 6)
        self.banner.setAutoFillBackground(True)
        pal = self.banner.palette(); pal.setColor(QPalette.Window, pal.color(QPalette.Highlight)); pal.setColor(QPalette.WindowText, pal.color(QPalette.HighlightedText))
        self.banner.setPalette(pal)
        self.banner_label = QLabel(); bl.addWidget(self.banner_label, 1)
        bb = QPushButton('Back to page'); bb.clicked.connect(lambda: self.goto_page(self.cur_page)); bl.addWidget(bb)
        self.banner.hide()
        w = QWidget(); g = QGridLayout(w); g.setContentsMargins(0, 0, 0, 0); g.setSpacing(0)
        g.addWidget(self.banner, 0, 0, 1, 2)
        g.addWidget(corner, 1, 0); g.addWidget(self.rx, 1, 1); g.addWidget(self.ry, 2, 0); g.addWidget(self.view, 2, 1)
        self.ruler_widgets = [corner, self.rx, self.ry]
        # An HTML source view that the toolbar toggle can swap in for the canvas.
        self.html_view = QPlainTextEdit(); self.html_view.setReadOnly(True)
        self.html_view.setLineWrapMode(QPlainTextEdit.NoWrap)
        mono = QFont('monospace'); mono.setStyleHint(QFont.Monospace); mono.setPointSize(10)
        self.html_view.setFont(mono)
        self.stack = QStackedWidget(); self.stack.addWidget(w); self.stack.addWidget(self.html_view)
        self.setCentralWidget(self.stack)
        self.view.setFocus()

    def toggle_html_view(self):
        """Swap the design canvas for a read-only view of the current page's HTML."""
        showing_html = self.stack.currentIndex() == 1
        if showing_html:
            self.stack.setCurrentIndex(0); self.view.setFocus()
            if 'htmlview' in self.a: self.a['htmlview'].setChecked(False)
            return
        if self.editor: self.finish_edit()
        p = self.page()
        if not p:
            self.hint('Open a page first.');
            if 'htmlview' in self.a: self.a['htmlview'].setChecked(False)
            return
        # Render the page's HTML exactly as it would publish.
        try:
            imgs = {}
            def img(key): return 'images/' + (self.site.get('assetnames', {}).get(key) or key)
            src = page_html(self.site, p, img)
        except Exception as ex:
            self.hint(f'Could not render HTML: {ex}'); return
        self.html_view.setPlainText(src)
        self.stack.setCurrentIndex(1)
        if 'htmlview' in self.a: self.a['htmlview'].setChecked(True)

    def act(self, text, slot, shortcut=None, icon=None, checkable=False, tip=None):
        a = QAction(text, self)
        if icon: a.setIcon(ticon(icon if isinstance(icon, list) else [icon], ''))
        if shortcut: a.setShortcut(QKeySequence(shortcut))
        if checkable: a.setCheckable(True)
        if tip: a.setStatusTip(tip)
        a.triggered.connect(slot)
        return a

    def build_actions(self):
        A = self.act
        self.a = dict(
            new=A('&New Site…', self.startup, QKeySequence.New, 'document-new'),
            open=A('&Open…', self.open_dialog, QKeySequence.Open, 'document-open'),
            save=A('&Save', self.save, QKeySequence.Save, 'document-save'),
            saveas=A('Save &As…', self.save_as, QKeySequence.SaveAs, 'document-save-as'),
            import_=None,
            siteprops=A('Settings…', self.site_props, None, ['configure', 'preferences-system', 'document-properties']),
            checklinks=A('Check &Links…', self.check_links, None, ['tools-check-spelling', 'insert-link', 'link']),
            prevpage=A('Preview &Page in Browser', self.preview_page, 'F12', ['document-preview', 'view-preview']),
            prevsite=A('Preview &Site in Browser', self.preview_site, 'Shift+F12', ['internet-web-browser', 'applications-internet']),
            prevwin=A('Preview in &Window (Website / Phone / Tablet)…', lambda: self.preview_device('current'), 'F11', ['document-preview', 'video-display', 'computer']),
            publish=A('&Publish…', self.publish_disk, None, ['document-export', 'folder-publicshare']),
            quit=A('&Quit', self.close, QKeySequence.Quit, 'application-exit'),
            undo=A('&Undo', self.do_undo, QKeySequence.Undo, 'edit-undo'),
            redo=A('&Redo', self.do_redo, QKeySequence.Redo, 'edit-redo'),
            cut=A('Cu&t', self.cut, QKeySequence.Cut, 'edit-cut'),
            copy=A('&Copy', self.copy, QKeySequence.Copy, 'edit-copy'),
            paste=A('&Paste', self.paste, QKeySequence.Paste, 'edit-paste'),
            dup=A('D&uplicate', self.duplicate, 'Ctrl+D', 'edit-duplicate'),
            delete=A('&Delete\tDel', self.delete_sel, None, 'edit-delete'),
            selall=A('Select &All', self.select_all, QKeySequence.SelectAll, 'edit-select-all'),
            rulers=A('&Rulers', self.toggle_rulers, None, None, True),
            grid=A('&Grid', self.toggle_grid, None, 'view-grid', True),
            snap=A('&Snap to Grid', self.toggle_snap, None, 'snap-to-grid', True),
            crosshair=A('Cross&hair', self.toggle_crosshair, None, ['crosshairs', 'tool-pointer', 'cursor-crosshair'], True),
            zin=A('Zoom &In', lambda: self.view.set_zoom(self.view.zoom * 1.25), QKeySequence.ZoomIn, 'zoom-in'),
            zout=A('Zoom &Out', lambda: self.view.set_zoom(self.view.zoom / 1.25), QKeySequence.ZoomOut, 'zoom-out'),
            z100=A('&Actual Size', lambda: self.view.set_zoom(1.0), 'Ctrl+1', 'zoom-original'),
            zfit=A('&Fit Page Width', self.view.fit_width, 'Ctrl+0', 'zoom-fit-width'),
            newpage=A('&Page…', self.insert_page_dialog, 'Ctrl+Shift+N', 'document-new'),
            index_page=A('&Index Page', self.insert_index_page, None, ['view-list-tree', 'view-list-text', 'format-list-unordered']),
            embed=A('&Embed (comments, forms…)…', self.embed_dialog, None, ['insert-object', 'text-html', 'applications-internet']),
            newsfromlink=A('News from a &Link…', self.news_from_link_dialog, None, ['application-rss+xml', 'download', 'insert-link']),
            link=A('&Hyperlink…', self.link_action, 'Ctrl+K', ['insert-link', 'link']),
            pageprops=A('Page P&roperties…', lambda: self.page_props(self.page()), None, 'document-properties'),
            bold=A('&Bold', lambda: self.text_style('bold'), QKeySequence.Bold, 'format-text-bold', True),
            italic=A('&Italic', lambda: self.text_style('italic'), QKeySequence.Italic, 'format-text-italic', True),
            underline=A('&Underline', lambda: self.text_style('underline'), QKeySequence.Underline, 'format-text-underline', True),
            aleft=A('Align &Left', lambda: self.set_prop('align', 'left'), None, 'format-justify-left'),
            acenter=A('Align &Centre', lambda: self.set_prop('align', 'center'), None, 'format-justify-center'),
            aright=A('Align &Right', lambda: self.set_prop('align', 'right'), None, 'format-justify-right'),
            ajust=A('&Justify', lambda: self.set_prop('align', 'justify'), None, 'format-justify-fill'),
            list_disc=A('• Bullet (disc)', lambda: self.text_list('disc'), None, 'format-list-unordered'),
            list_circle=A('◦ Bullet (circle)', lambda: self.text_list('circle'), None, 'format-list-unordered'),
            list_square=A('▪ Bullet (square)', lambda: self.text_list('square'), None, 'format-list-unordered'),
            list_decimal=A('1. 2. 3. (numbers)', lambda: self.text_list('decimal'), None, 'format-list-ordered'),
            list_loweralpha=A('a. b. c. (lower letters)', lambda: self.text_list('lower-alpha'), None, 'format-list-ordered'),
            list_upperalpha=A('A. B. C. (upper letters)', lambda: self.text_list('upper-alpha'), None, 'format-list-ordered'),
            list_lowerroman=A('i. ii. iii. (lower roman)', lambda: self.text_list('lower-roman'), None, 'format-list-ordered'),
            list_upperroman=A('I. II. III. (upper roman)', lambda: self.text_list('upper-roman'), None, 'format-list-ordered'),
            list_none=A('Remove list', lambda: self.text_list('none'), None, 'edit-clear'),
            front=A('Bring to &Front', lambda: self.order('front'), 'Ctrl+Shift+]', 'object-order-front'),
            fwd=A('Forward &One', lambda: self.order('fwd'), 'Ctrl+]', 'object-order-raise'),
            back1=A('Back O&ne', lambda: self.order('back1'), 'Ctrl+[', 'object-order-lower'),
            back=A('Send to &Back', lambda: self.order('back'), 'Ctrl+Shift+[', 'object-order-back'),
            about=A(f'&About {APP}', self.about, None, 'help-about'),
        )
        self.a['delete'].setIconText('Delete')
        self.a['import'] = self.act('&Import Website Folder…', self.import_folder, 'Ctrl+Shift+I', ['document-import', 'folder-download'])
        self.a['importtext'] = self.act('Import &Text…', self.import_text, None, ['document-import', 'insert-text', 'text-x-generic'],
                                        tip='Read a .txt, .html or Markdown file and drop its text onto the page as a text box')
        self.a['openwpp'] = self.act('Open &WebPlus Site…', self.open_webplus, 'Ctrl+Shift+O',
                                     ['document-open', 'document-import'],
                                     tip='Open a WebPlus .wpp publication as an editable site')
        del self.a['import_']
        self.a['rulers'].setChecked(self.settings.value('rulers', True, type=bool))
        self.a['grid'].setChecked(self.show_grid); self.a['snap'].setChecked(self.snap_grid)
        for k in ('cut', 'copy', 'paste', 'undo', 'redo', 'selall', 'bold', 'italic', 'underline'):
            self.a[k].setShortcutContext(Qt.WindowShortcut)

    def build_menus(self):
        mb = self.menuBar(); a = self.a
        # Custom CSS action — created here (menus build before toolbars) so it can appear
        # both in the Insert menu and on the left tool rail.
        a['css'] = QAction(ticon(['text-css', 'text-x-css'], '{ }'), 'Custom &CSS…', self)
        a['css'].setStatusTip('Add your own CSS style rules to the whole site'); a['css'].triggered.connect(self.css_dialog)
        def menu(title, items):
            m = mb.addMenu(title)
            for it in items:
                if it is None: m.addSeparator()
                elif isinstance(it, tuple): sub = m.addMenu(it[0]); [sub.addAction(x) if x else sub.addSeparator() for x in it[1]]
                else: m.addAction(it)
            return m
        self.a['exportpic'] = self.act('&Export As Picture…', self.export_picture, None, ['insert-image', 'image-x-generic', 'document-export'])
        self.a['exportpic'].setToolTip('Save the current page (or selection) as a PNG/JPEG/TIFF/BMP/WebP image')
        menu('&File', [a['new'], a['open'], self.recent_menu_action(), a['openwpp'], a['import'], None, a['save'], a['saveas'], a['exportpic'], None, a['checklinks'], None,
                       a['prevwin'], a['prevpage'], a['prevsite'], a['publish'], None, a['quit']])
        menu('&Edit', [a['undo'], a['redo'], None, a['cut'], a['copy'], a['paste'], a['dup'], a['delete'], None, a['selall']])
        self.view_menu = menu('&View', [a['rulers'], a['grid'], a['snap'], a['crosshair'], None, a['zin'], a['zout'], a['z100'], a['zfit'], None])
        ins = []
        for tid, label, *_ in [t for t in TOOLS if t[0] and t[0] not in ('pointer', 'hand', 'zoom')]:
            ins.append(self.act(label, lambda _=False, t=tid: self.insert_default(t), None, None))
            if tid == 'html': ins.append(a['css'])   # Custom CSS sits right after Insert ▸ HTML Code
        qs_acts = [self.act(lbl, lambda _=False, k=k: self.insert_quickshape(k), None, None) for k, lbl in QUICKSHAPES[2:]]
        ins.append(('QuickShapes', qs_acts))   # the preset-shape gallery beyond Rectangle/Ellipse
        # Contact-details submenu: drops a text frame showing a field from Site Properties
        contact_acts = [self.act(lbl, lambda _=False, fk=fld: self.insert_contact(fk), None, None)
                        for fld, lbl in (('name', 'Author / Name'), ('email', 'Email'), ('phone', 'Phone'),
                                         ('address', 'Address'), ('website', 'Website'), ('all', 'All contact details'))]
        menu('&Insert', [a['newpage'], a['index_page'], a['newsfromlink'],
                         self.act('Picture from &Library…', lambda: self.picture_from_library(), None,
                                  ['insert-image', 'image-x-generic', 'folder-pictures']), None]
                        + ins + [a['embed'], None, ('Contact details', contact_acts), None, a['importtext'], a['link']])
        list_sub = [a['list_disc'], a['list_circle'], a['list_square'], None,
                    a['list_decimal'], a['list_loweralpha'], a['list_upperalpha'],
                    a['list_lowerroman'], a['list_upperroman'], None, a['list_none']]
        menu('F&ormat', [a['bold'], a['italic'], a['underline'], None, a['aleft'], a['acenter'], a['aright'], a['ajust'],
                         None, ('Lists / Bullets', list_sub), None,
                         self.act('Chec&k Spelling…', lambda: self.spell_dialog(), 'F7', ['tools-check-spelling', 'gtk-spell-check']),
                         a['pageprops']])
        al = [self.act(n, lambda _=False, k=k: self.align(k), None, ic) for k, n, ic in (
            ('left', 'Align Left Edges', 'align-horizontal-left'), ('hcenter', 'Align Centres Horizontally', 'align-horizontal-center'),
            ('right', 'Align Right Edges', 'align-horizontal-right'), ('top', 'Align Top Edges', 'align-vertical-top'),
            ('vcenter', 'Align Middles Vertically', 'align-vertical-center'), ('bottom', 'Align Bottom Edges', 'align-vertical-bottom'),
            ('page', 'Centre on Page Horizontally', 'align-horizontal-center'))]
        al += [self.act(n, lambda _=False, k=k: self.align(k), None, ic) for k, n, ic in (
            ('disth', 'Space Evenly Across (Distribute)', 'distribute-horizontal-center'),
            ('distv', 'Space Evenly Down (Distribute)', 'distribute-vertical-center'))]
        self.a['lock'] = self.act('&Lock / Unlock', self.toggle_lock, 'Ctrl+L', ['object-locked', 'lock'])
        self.a['tomaster'] = self.act('Move Repeated Objects to &Master Page…', self.move_common_to_master, None, ['document-multiple', 'edit-copy'])
        menu('&Arrange', [a['front'], a['fwd'], a['back1'], a['back'], None, ('Align', al), None, self.a['lock'], None, self.a['tomaster']])
        # Preview and Publish sit on the menu bar as clickable items (text only, no icon,
        # so the words show), with SEO and Help after them. Preview is a small drop-down:
        # the in-app Website/Phone/Tablet window, plus the classic open-in-browser options.
        prev_menu = mb.addMenu('Preview')
        pw = self.act('Preview as Website / Phone / Tablet…', lambda: self.preview_device('current'))
        pw.setToolTip('Open an in-app preview window and switch between desktop, tablet and phone widths')
        prev_menu.addAction(pw); prev_menu.addSeparator()
        prev_menu.addAction(a['prevpage']); prev_menu.addAction(a['prevsite'])
        mb.addAction(self.act('Publish', self.publish_disk))
        self.a['seo_page'] = self.act('&This Page’s SEO…', self.seo_dialog, None, ['text-html', 'find', 'edit-find'])
        self.a['seo_page'].setToolTip('Search-engine title, description, focus keyword and social preview for this page')
        self.a['seo_site'] = self.act('&Site-wide SEO…', self.site_seo_dialog, None, ['configure', 'preferences-system'])
        self.a['seo_site'].setToolTip('Base web address, default social image, Twitter handle and organisation details')
        self.a['seo_auto'] = self.act('&Auto-generate SEO for all pages…', self.auto_seo, None, ['tools-wizard', 'system-run', 'text-html'])
        self.a['seo_auto'].setToolTip('Fill in titles, descriptions and keywords for every page automatically, then publish')
        menu('&SEO', [self.a['seo_auto'], None, self.a['seo_page'], None, self.a['seo_site']])
        self.a['htmlview'] = self.act('View &HTML', self.toggle_html_view, None, ['text-html', 'code-context', 'view-source'], checkable=True)
        self.a['htmlview'].setToolTip('Show the HTML source of this page (toggle)')
        self.a['update'] = self.act('Update Available', self.install_update, None, ['system-software-update', 'update-none', 'download'])
        self.a['update'].setVisible(False)
        self.a['checkupdate'] = self.act('Check for &Updates…', lambda: self.check_updates(quiet=False), None, ['system-software-update', 'view-refresh'])
        self.a['quickstart'] = self.act('&Quick Start Guide', self.open_quickstart, None, ['help-contents', 'system-help', 'help-browser'])
        self.a['userguide'] = self.act('&User Guide', self.open_manual, None, ['help-contents', 'help-browser', 'x-office-document'])
        self.a['updatesettings'] = self.act('&Settings…', self.update_settings, None, ['configure', 'preferences-system'])
        self.a['donate'] = self.act('&Buy Me a Coffee  ☕', lambda: open_external('https://buymeacoffee.com/IryQXWM5Id'),
                                    None, ['help-donate', 'emblem-favorite', 'face-smile-big'])
        self.a['donate'].setToolTip('Enjoying WEBcreator? Buy its maker a coffee — opens buymeacoffee.com in your browser')
        menu('&Help', [self.a['userguide'], self.a['quickstart'], None, self.a['update'], self.a['checkupdate'], self.a['updatesettings'], None, a['about'], None, self.a['donate']])

    def recent_menu_action(self):
        self.recent_menu = QMenu('Open &Recent', self)
        self.recent_menu.aboutToShow.connect(self.fill_recent)
        return self.recent_menu.menuAction()

    def fill_recent(self):
        self.recent_menu.clear()
        for p in self.recent_files():
            self.recent_menu.addAction(os.path.basename(p), lambda _=False, p=p: self.maybe_save() and self.load_path(p))
        if not self.recent_files(): self.recent_menu.addAction('(none)').setEnabled(False)

    def build_toolbars(self):
        # Standard toolbar
        tb = QToolBar('Standard'); tb.setObjectName('standard'); tb.setIconSize(QSize(20, 20)); self._std_toolbar = tb
        for k in ('new', 'open', 'save', None, 'undo', 'redo', None, 'cut', 'copy', 'paste', None, 'htmlview', None, 'update'):
            tb.addAction(self.a[k]) if k else tb.addSeparator()
        hw = tb.widgetForAction(self.a['htmlview'])
        if hw: hw.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.a['htmlview'].setIconText('HTML')
        uw = tb.widgetForAction(self.a['update'])
        if uw:
            uw.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            f = uw.font(); f.setBold(True); uw.setFont(f)
        self.addToolBar(Qt.TopToolBarArea, tb)
        # Insert toolbar sits alongside Standard on row 1. Only non-duplicate actions —
        # the object-insert icons already live on the left tool rail.
        ins = QToolBar('Insert'); ins.setObjectName('insert'); ins.setIconSize(QSize(20, 20))
        ss = QAction(ticon(['view-list-tree', 'gnumeric-object-matrix', 'view-sort-ascending'], '⊞'), 'Site Structure', self)
        ss.setToolTip('Site Structure — show the Site / Pages panel'); ss.triggered.connect(self.show_site_structure)
        ins.addAction(ss); ins.widgetForAction(ss).setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        ins.addSeparator()
        for k in ('aleft', 'acenter', 'aright'): ins.addAction(self.a[k])
        coffee = QAction(ticon(['help-donate', 'emblem-favorite', 'face-smile-big'], '☕'), 'Buy Me a Coffee', self)
        coffee.setToolTip('Insert a “Buy me a coffee” button, matched to the site palette (asks for your page link the first time)')
        coffee.triggered.connect(self.insert_coffee_button); self.a['coffee'] = coffee
        ins.addSeparator(); ins.addAction(coffee)
        cw = ins.widgetForAction(coffee)
        if cw: cw.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBar(Qt.TopToolBarArea, ins)
        # Companion "just a…" apps: edit images in PAINT, make documents/PDFs in PAGEdesigner.
        from PySide6.QtWidgets import QToolButton as _QTB, QMenu as _QM
        apps = QToolBar('Apps'); apps.setObjectName('apps'); apps.setIconSize(QSize(20, 20))
        paint_a = QAction(ticon(['draw-brush', 'krita', 'applications-graphics'], '🖌'), 'Edit in PAINTcanvas', self)
        paint_a.setToolTip('Edit the selected picture in just a… PAINTcanvas — save there and it updates here')
        paint_a.triggered.connect(lambda: self.edit_in_paint())
        apps.addAction(paint_a); apps.widgetForAction(paint_a).setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        docs_btn = _QTB(); docs_btn.setText('Documents'); docs_btn.setIcon(ticon(['x-office-document', 'application-pdf'], '📄'))
        docs_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon); docs_btn.setPopupMode(_QTB.InstantPopup)
        docs_btn.setToolTip('just a… PAGEdesigner — make print documents and PDFs')
        _dm = _QM(docs_btn)
        _dm.addAction('Open PAGEdesigner (documents / PDF)', lambda: self.launch_app('pagecreator', 'PAGEdesigner'))
        docs_btn.setMenu(_dm); apps.addWidget(docs_btn)
        self.addToolBar(Qt.TopToolBarArea, apps)
        # Context toolbar — same row; all top toolbars wrap onto more rows only when
        # the window is too narrow to hold them.
        self.ctx = QToolBar('Context'); self.ctx.setObjectName('context'); self.ctx.setIconSize(QSize(18, 18))
        self.addToolBar(Qt.TopToolBarArea, self.ctx)
        # Tools toolbar
        tt = QToolBar('Tools'); tt.setObjectName('tools'); tt.setIconSize(QSize(22, 22)); tt.setOrientation(Qt.Vertical)
        self.tool_group = QActionGroup(self); self.tool_actions = {}
        for t in TOOLS:
            if t[0] is None: tt.addSeparator(); continue
            tid, label, names, glyph, tip = t
            if tid == 'artistic':  icon = letter_icon('A', italic=True, serif=True, size=26)   # fancy A
            elif tid == 'text':    icon = letter_icon('T', italic=False, serif=True, size=23)   # serif T
            else:                  icon = ticon(names, glyph)
            a = QAction(icon, label, self); a.setCheckable(True); a.setToolTip(f'{label}\n{tip}')
            a.triggered.connect(lambda _=False, tid=tid: self.set_tool(tid))
            self.tool_group.addAction(a); tt.addAction(a); self.tool_actions[tid] = a
            if tid == 'html':
                self.a['css'].setToolTip('Custom CSS\nAdd your own CSS style rules to the whole site')
                tt.addAction(self.a['css'])
        self.tool_actions['pointer'].setChecked(True)
        self.addToolBar(Qt.LeftToolBarArea, tt)
        # Photo-tools toolbar — the Serif suite's PhotoPlus / PhotoLab / Cutout Studio
        # are replaced here by just a… PAINTcanvas, which opens the selected picture.
        photo = QToolBar('Photo tools'); photo.setObjectName('phototools'); photo.setIconSize(QSize(20, 20))
        # In-app Cutout Studio — a full background remover that stays inside WEBcreator
        # (the Edit-in-PAINTcanvas hand-off stays available too, right beside it).
        cut_a = QAction(ticon(['edit-cut', 'gimp-tool-scissors', 'image-crop'], '✂'), 'Cutout Studio', self)
        cut_a.setToolTip('Cutout Studio — remove the background of the selected picture, in-app')
        cut_a.triggered.connect(lambda: self.cutout_studio())
        photo.addAction(cut_a)
        w = photo.widgetForAction(cut_a)
        if w: w.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        for name, icons, glyph in (
            ('Edit Properties', ['document-properties', 'document-edit'], '≡'),
            ('PhotoLab (PAINTcanvas)', ['darktable', 'applications-graphics'], '◉'),
            ('Cutout (PAINTcanvas)', ['edit-cut', 'gimp-tool-scissors'], '✂'),
            ('Position Image', ['transform-move', 'object-align-horizontal-center'], '✥')):
            is_photo = 'PAINTcanvas' in name
            pa = QAction(ticon(icons, glyph), name, self)
            pa.setToolTip(('Edit the selected picture in just a… PAINTcanvas' if is_photo
                           else f'{name} — part of the Serif suite, not available in this clone'))
            pa.triggered.connect((lambda _=False: self.edit_in_paint()) if is_photo
                                 else (lambda _=False, n=name: self.serif_stub(n)))
            photo.addAction(pa)
            w = photo.widgetForAction(pa)
            if w: w.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBar(Qt.TopToolBarArea, photo)
        # Graphic tools for a clicked object: Rotate and Crop are live; the rest mirror
        # WebPlus's fuller tool set but aren't built yet.
        tt.addSeparator()
        for tid, label, names, glyph, tip in (
            ('rotate', 'Rotate', ['object-rotate-right', 'transform-rotate'], '⟳',
             'Click an object and drag to turn it. (Hold Shift to snap to 15°. You can also drag the round handle above any selected object.)'),
            ('crop', 'Crop Picture', ['transform-crop', 'image-crop'], '⌗',
             'Click a picture, then drag out the part you want to keep.')):
            a = QAction(ticon(names, glyph), label, self); a.setCheckable(True); a.setToolTip(f'{label}\n{tip}')
            a.triggered.connect(lambda _=False, tid=tid: self.set_tool(tid))
            self.tool_group.addAction(a); tt.addAction(a); self.tool_actions[tid] = a
        # Rollover is live (hover image-swap + pop-up on a picture); the rest are still stubs.
        roll = QAction(ticon(['view-preview', 'image-x-generic'], '◳'), 'Rollover', self)
        roll.setToolTip('Rollover\nGive the selected picture a hover image-swap and/or a pop-up panel.')
        roll.triggered.connect(lambda _=False: self.rollover_dialog()); tt.addAction(roll); self.a['rollover'] = roll
        for name, glyph in (('Node Edit', '✎'), ('Pen / Curve', '✐'), ('Hotspot', '⬚')):
            pt = QAction(ticon([], glyph), name, self); pt.setToolTip(f'{name} — not available in this clone yet')
            pt.triggered.connect(lambda _=False, n=name: self.hint(f'The {n} tool isn’t available in this clone yet.')); tt.addAction(pt)
        # The Insert-menu entries that aren't drawing tools, as icons at the foot of the rail.
        tt.addSeparator()
        blist = QAction(list_icon(), 'Bulleted List', self)
        blist.setToolTip('Bulleted List\nAdd a bulleted list to the page'); blist.triggered.connect(self.insert_bullet_list)
        tt.addAction(blist); self.a['blist'] = blist
        addbtn = QAction(add_button_icon(), 'Add Button', self)
        addbtn.setToolTip('Add Button\nDrop a ready-made button at the centre of the page'); addbtn.triggered.connect(self.insert_blank_button)
        tt.addAction(addbtn); self.a['addbtn'] = addbtn
        tt.addSeparator()
        tt.addAction(self.a['newpage']); tt.addAction(self.a['index_page']); tt.addAction(self.a['newsfromlink'])
        from PySide6.QtWidgets import QToolButton, QMenu
        cmenu = QMenu(self)
        for fld, lbl in (('name', 'Author / Name'), ('email', 'Email'), ('phone', 'Phone'),
                         ('address', 'Address'), ('website', 'Website'), ('all', 'All contact details')):
            cmenu.addAction(lbl, lambda _=False, fk=fld: self.insert_contact(fk))
        cbtn = QToolButton(); cbtn.setIcon(ticon(['contact-new', 'x-office-address-book', 'address-book-new'], '☎'))
        cbtn.setToolTip('Insert a contact detail from Settings'); cbtn.setMenu(cmenu)
        cbtn.setPopupMode(QToolButton.InstantPopup); tt.addWidget(cbtn)
        tt.addAction(self.a['link'])
        for t in (tb, ins, self.ctx, photo, tt):
            t.setMovable(True); self.view_menu.addAction(t.toggleViewAction())

    def build_status(self):
        sb = self.statusBar()
        self.hint_label = QLabel(); self.hint_label.setTextInteractionFlags(Qt.NoTextInteraction)
        sb.addWidget(self.hint_label, 1)
        self.pos_label = QLabel(); self.pos_label.setMinimumWidth(130)
        f = self.pos_label.font(); f.setFamily('monospace'); f.setStyleHint(QFont.Monospace); self.pos_label.setFont(f)
        sb.addPermanentWidget(self.pos_label)
        self.page_label = QLabel(); sb.addPermanentWidget(self.page_label)
        zo = QToolButton(); zo.setDefaultAction(self.a['zout']); zo.setAutoRaise(True); sb.addPermanentWidget(zo)
        self.zoom_box = QComboBox(); self.zoom_box.setEditable(True); self.zoom_box.setFixedWidth(84)
        self.zoom_box.addItems(['25%', '50%', '75%', '100%', '150%', '200%', '400%', 'Page width'])
        self.zoom_box.activated.connect(self.zoom_box_chosen)
        self.zoom_box.lineEdit().returnPressed.connect(lambda: self.zoom_box_chosen())
        sb.addPermanentWidget(self.zoom_box)
        zi = QToolButton(); zi.setDefaultAction(self.a['zin']); zi.setAutoRaise(True); sb.addPermanentWidget(zi)

    def zoom_box_chosen(self, *_):
        t = self.zoom_box.currentText().strip()
        if t.lower().startswith('page'): self.view.fit_width(); return
        try: self.view.set_zoom(float(t.rstrip('%')) / 100)
        except ValueError: self.zoom_changed()

    def zoom_changed(self):
        self.zoom_box.blockSignals(True); self.zoom_box.setEditText(f'{round(self.view.zoom * 100)}%'); self.zoom_box.blockSignals(False)
        self.update_rulers()

    def set_pos_label(self, sp):
        self.pos_label.setText(f'X {sp.x():6.0f}  Y {sp.y():6.0f}')
        self.rx.mouse, self.ry.mouse = sp.x(), sp.y(); self.rx.update(); self.ry.update()

    def update_rulers(self):
        self.rx.update(); self.ry.update()

    # ------------------------------------------------------------ Studio
    def dock(self, title, widget, name):
        d = QDockWidget(title, self); d.setObjectName(name)
        # A modest minimum lets the dock be dragged narrow (the tab bar's small minimum,
        # set in flatten_dock_tabs, is what actually frees the panel); list panels keep
        # reflowing their own content.
        widget.setMinimumWidth(min(widget.minimumWidth() or 180, 150))
        d.setWidget(widget)
        d.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.addDockWidget(Qt.RightDockWidgetArea, d); return d

    def _hide_dock_title(self, d):
        """Drop a dock's visible title. windowTitle='' clears the tab label (for a
        tabified dock); the empty title-bar widget hides the title strip when the dock
        is shown untabbed. Panel stays fully usable/resizable."""
        d.setWindowTitle(''); d.setTitleBarWidget(QWidget())

    def style_separators(self):
        """Deliberately set NO stylesheet on the main window. A QMainWindow stylesheet (even just
        for ::separator or QTabBar::tab) can collapse/hide tabbed dock panels — that is what made
        the Site file-list panel disappear — so the resize edge is provided only by the thin border
        on the Assets panel itself (set where that panel is built), and docks/tabs keep their native
        look."""
        self.setStyleSheet('')

    def _enable_hdrag(self, lst):
        """Let the list scroll by dragging the body (or the scrollbar) sideways/up-down, instead of
        moving items. Icon grids (IconMode) otherwise let you drag the icons around, and item views
        start a drag on press — both stop a drag from panning, so turn them off."""
        from PySide6.QtWidgets import QScroller, QListView
        lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        lst.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        lst.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        lst.setDragEnabled(False)
        lst.setDragDropMode(QAbstractItemView.NoDragDrop)
        try: lst.setMovement(QListView.Static)   # don't let icons be dragged out of place
        except Exception: pass
        QScroller.grabGesture(lst.viewport(), QScroller.LeftMouseButtonGesture)

    def _triangle_button(self, point_right, height=24, width=16, size=5, opaque=False):
        """A small button that PAINTS a plain filled triangle. '<' before a row, '>' after it.
        Auto-repeats when held; brightens on hover. `size` is the triangle half-height (bigger =
        bolder). `opaque=True` fills the button with the window colour first, so it cleanly sits
        'in front of' a tab instead of letting the tab show through. A disabled arrow stays clearly
        visible (just dimmed), not near-invisible, so it reads as an affordance even when idle."""
        from PySide6.QtWidgets import QAbstractButton
        from PySide6.QtGui import QPainter, QPolygon, QColor
        from PySide6.QtCore import QPoint
        win = self
        class TriangleButton(QAbstractButton):
            def __init__(self):
                super().__init__(); self._right = point_right; self._hover = False; self._opaque = opaque
                self.setFixedWidth(width); self.setFixedHeight(height)
                self.setAutoRepeat(True); self.setAutoRepeatInterval(60); self.setAutoRepeatDelay(300)
                self.setCursor(Qt.PointingHandCursor)
                self.setToolTip('Scroll ' + ('right' if point_right else 'left'))
            def enterEvent(self, _): self._hover = True; self.update()
            def leaveEvent(self, _): self._hover = False; self.update()
            def paintEvent(self, _):
                p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
                pal = self.palette()
                if self._opaque: p.fillRect(self.rect(), pal.window().color())
                if not self.isEnabled():
                    col = QColor(pal.text().color()); col.setAlpha(150)   # dimmed but still clearly there
                elif self._hover: col = pal.highlight().color()
                else: col = pal.text().color()
                r = self.rect(); cy = r.center().y(); x0 = r.left() + 4; x1 = r.right() - 4; a = size
                tri = (QPolygon([QPoint(x0, cy - a), QPoint(x0, cy + a), QPoint(x1, cy)]) if self._right
                       else QPolygon([QPoint(x1, cy - a), QPoint(x1, cy + a), QPoint(x0, cy)]))
                p.setPen(Qt.NoPen); p.setBrush(col); p.drawPolygon(tri)
        return TriangleButton()

    def _hscroll_row(self, widgets, step=90, spacing=4):
        """Lay a row of widgets inside a horizontal scroll area flanked by a '<' button
        on the LEFT and a '>' button on the RIGHT. The words keep their full text; when
        they don't all fit, clicking (or holding) an arrow scrolls the row. Arrows grey
        out at each end. Returns a container widget to drop into a layout."""
        from PySide6.QtWidgets import QScrollArea
        inner = QWidget(); il = QHBoxLayout(inner); il.setContentsMargins(0, 0, 0, 0); il.setSpacing(spacing)
        for w in widgets: il.addWidget(w)
        il.addStretch()
        area = QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QScrollArea.NoFrame)
        area.setWidget(inner)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        sb = area.horizontalScrollBar()
        left = self._triangle_button(False); right = self._triangle_button(True)
        left.clicked.connect(lambda: sb.setValue(sb.value() - step))
        right.clicked.connect(lambda: sb.setValue(sb.value() + step))
        box = QWidget(); row = QHBoxLayout(box); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(2)
        row.addWidget(left); row.addWidget(area, 1); row.addWidget(right)
        def refresh():
            left.setEnabled(sb.value() > sb.minimum())
            right.setEnabled(sb.value() < sb.maximum())
        sb.rangeChanged.connect(lambda *_: refresh()); sb.valueChanged.connect(lambda *_: refresh())
        refresh()
        return box

    def flatten_dock_tabs(self):
        """Flatten the docked-panel tab bars (Site / Swatches / Line / Transform / Layers …) so the
        tabs read as flat text with a highlight on the current one, not raised buttons on a bar.
        Styled on each QTabBar widget DIRECTLY — never on the main window — because a QMainWindow
        stylesheet collapses dock panels (which is what hid the file-list earlier)."""
        from PySide6.QtWidgets import QTabBar
        css = ('QTabBar::tab{background:transparent;border:0;padding:5px 7px;margin:0;color:palette(text);}'
               'QTabBar::tab:selected{background:palette(highlight);color:palette(highlighted-text);border-radius:4px;}'
               'QTabBar::tab:hover{background:palette(midlight);border-radius:4px;}'
               # reserve a strip of space inside the first and last tab so our ◀ / ▶ scroll
               # triangles sit cleanly BEFORE 'Site' and AFTER 'Layers' without covering the text.
               'QTabBar::tab:first{padding-left:26px;}'
               'QTabBar::tab:last{padding-right:26px;}'
               # the ◀ ▶ scroll buttons the tab bar shows when its tabs overflow: make them
               # flat plain triangles (transparent background, no box), not Qt's boxed default.
               'QTabBar QToolButton{width:0px;height:0px;border:none;margin:0;padding:0;}'
               'QTabBar::scroller{width:0px;}')   # hide Qt's < > ; we draw our own triangles
        docks = self.findChildren(QDockWidget)
        for tb in self.findChildren(QTabBar):
            tb.setStyleSheet(css)
            tb.setElideMode(Qt.ElideNone)   # keep the full tab name; scroll to the hidden ones
            tb.setExpanding(False)
            self._label_blank_tabs(tb)
            # In-panel tab bars honour minimumWidth; the QMainWindow dock tab bar is sized
            # by its minimumSizeHint, so it needs scroll buttons enabled to get a small
            # minimum (letting the panel shrink). Either way we draw our own ◀ ▶ triangles.
            in_panel = any(d.isAncestorOf(tb) for d in docks)
            tb.setUsesScrollButtons(not in_panel)
            tb.setMinimumWidth(40)
            self._add_tabbar_arrows(tb)

    def _label_blank_tabs(self, tb):
        """A tabified dock whose title was blanked (to hide its untabbed title bar) shows
        up here as an empty tab — rendered as a featureless highlighted block ('the blue
        square'). Give any blank tab a readable label so the row reads as normal tabs."""
        for i in range(tb.count()):
            if not tb.tabText(i).strip():
                tip = tb.tabToolTip(i).strip()
                tb.setTabText(i, tip or 'Site')

    def _add_tabbar_arrows(self, tb):
        """Flank a dock tab bar with a ◀ before the first tab and a ▶ after the last (the same
        plain painted triangles used elsewhere). They scroll the tab row left/right when it is
        wider than the panel. Both stay visible as a scroll affordance and simply grey out when
        there is nothing to scroll that way. Implemented as child widgets pinned to the bar."""
        if getattr(tb, '_arrowed', False): return
        tb._arrowed = True
        aw = 20
        left = self._triangle_button(False, height=tb.height() or 26, width=aw, size=6, opaque=True)
        right = self._triangle_button(True, height=tb.height() or 26, width=aw, size=6, opaque=True)
        left.setParent(tb); right.setParent(tb)

        def scroll_tabs(step):
            # Move the selection toward the hidden end so the bar scrolls it into view.
            i = tb.currentIndex() + step
            if 0 <= i < tb.count(): tb.setCurrentIndex(i)
        left.clicked.connect(lambda: scroll_tabs(-1))
        right.clicked.connect(lambda: scroll_tabs(+1))

        def reposition():
            h = tb.height()
            left.setFixedHeight(h); right.setFixedHeight(h)
            last = tb.count() - 1
            overflow = tb.sizeHint().width() > tb.width()
            # ◀ sits in the reserved pad before 'Site'; ▶ sits in the reserved pad just after the
            # last tab's text. If the row spills past the panel edge, pin ▶ to the right edge.
            left.move(0, 0)
            rx = tb.tabRect(last).right() - aw if last >= 0 else tb.width() - aw
            right.move(min(max(aw, rx), tb.width() - aw - 2), 0)
            # Only shown when a tab is actually hidden off either end — otherwise they're redundant.
            left.setVisible(overflow); right.setVisible(overflow)
            left.setEnabled(overflow and tb.currentIndex() > 0)
            right.setEnabled(overflow and tb.currentIndex() < last)
            left.raise_(); right.raise_()
        tb._reposition_arrows = reposition
        # Reposition on resize/selection changes via an event filter + signals.
        tb.currentChanged.connect(lambda *_: reposition())
        orig_resize = tb.resizeEvent
        def resizeEvent(ev):
            orig_resize(ev); reposition()
        tb.resizeEvent = resizeEvent
        QTimer.singleShot(0, reposition)

    # ------------------------------------------------------------ adaptive tabs
    def setup_adaptive_tabs(self):
        """FEATURE: adaptive studio tab labels. Give each tabified dock tab a representative
        icon and watch its tab bar's width. When the full text labels no longer fit, switch
        that bar to ICON-ONLY so every tab stays visible; widen it back to text when there's
        room. Native scroll buttons stay on, so the ◀ ▶ triangles only appear when even the
        icons overflow. The tooltip always carries the full panel name."""
        from PySide6.QtWidgets import QTabBar
        # Full text per tab is the dock's canonical name; remember it so we can measure it and
        # restore it. Tabs are matched by their current displayed text (blank tabs were already
        # relabelled by _label_blank_tabs, so 'Site' etc. are present).
        self._adaptive_bars = []
        for tb in self.findChildren(QTabBar):
            self._init_adaptive_bar(tb)

    def _init_adaptive_bar(self, tb):
        from PySide6.QtWidgets import QTabBar
        if getattr(tb, '_adaptive', False): return
        # Only adapt bars whose tabs correspond to our studio docks (text we recognise).
        full = [tb.tabText(i).strip() for i in range(tb.count())]
        if not full or not any(t for t in full): return
        tb._adaptive = True
        tb._full_labels = full
        tb.setToolTipDuration(-1)
        for i, name in enumerate(full):
            tb.setTabIcon(i, studio_tab_icon(name))
            if name: tb.setTabToolTip(i, name)
        tb.setElideMode(Qt.ElideNone)
        # Make sure the bar can shrink + show native scroll buttons when even icons overflow.
        tb.setUsesScrollButtons(True)
        tb._icon_only = None  # tri-state so the first apply always takes effect
        self._apply_adaptive_bar(tb)
        tb.installEventFilter(self)
        self._adaptive_bars.append(tb)

    def _apply_adaptive_bar(self, tb, icon_only=None):
        """Decide whether this bar shows text+icons or icons-only, based on its width."""
        from PySide6.QtGui import QFontMetrics
        if icon_only is None:
            full = getattr(tb, '_full_labels', None) or [tb.tabText(i) for i in range(tb.count())]
            fm = QFontMetrics(tb.font())
            # Width the row WANTS with full text: text + icon + padding per tab.
            want = 0
            for name in full:
                want += fm.horizontalAdvance(name or '') + 26 + 18
            want += 44  # the ◀ ▶ reserved pads flatten_dock_tabs adds to first/last tab
            icon_only = tb.width() > 0 and want > tb.width()
        if tb._icon_only == icon_only: return
        tb._icon_only = icon_only
        full = getattr(tb, '_full_labels', None) or [tb.tabText(i) for i in range(tb.count())]
        for i in range(tb.count()):
            name = full[i] if i < len(full) else tb.tabText(i)
            tb.setTabText(i, '' if icon_only else name)
            if name: tb.setTabToolTip(i, name)
        # When text is hidden, drop the first/last reserved text pads so icons centre cleanly.
        tb.setProperty('_iconOnly', icon_only)
        if hasattr(tb, '_reposition_arrows'):
            QTimer.singleShot(0, tb._reposition_arrows)

    def eventFilter(self, obj, ev):
        # Adaptive studio tabs: re-decide text vs icon-only whenever a watched tab bar resizes.
        if ev.type() == QEvent.Resize and getattr(obj, '_adaptive', False):
            self._apply_adaptive_bar(obj)
        return super().eventFilter(obj, ev)

    def _plainify(self, w):
        """Flat 'just a list' look — NO border box (they never had one), roomier rows than
        the original, and no text elision so long item names keep their full text."""
        w.setStyleSheet(
            'QListWidget,QTreeWidget{background:transparent;border:none;}'
            'QAbstractItemView::item{border:none;background:transparent;padding:6px 8px;min-height:22px;}'
            'QAbstractItemView::item:selected{background:palette(highlight);color:palette(highlighted-text);}')
        try: w.setTextElideMode(Qt.ElideNone)   # show the whole label, don't truncate to '…'
        except Exception: pass

    #: Where the installers put Jan's own licensed typefaces (assets/fonts).
    #: On Linux they also go through fc-cache, so Qt has already listed them
    #: from the system font database and registering them again would show
    #: every family twice. Windows has no fontconfig: the CREATORsuite
    #: launcher unpacks them to LOCALAPPDATA and each app registers them here.
    LICENSED_FONT_DIRS = (
        os.path.join(os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'),
                     'just-a-collection-of-apps', 'fonts'),
    )

    def register_licensed_fonts(self):
        """Register assets/fonts where the platform has not already done it.

        Returns the family names added, sorted; an empty list on Linux, where
        fontconfig owns the job.
        """
        if os.name != 'nt':
            return []
        from PySide6.QtGui import QFontDatabase
        fams, seen = [], set()
        for root in self.LICENSED_FONT_DIRS:
            if not os.path.isdir(root):
                continue
            for dirpath, _dirs, files in os.walk(root):
                for fn in sorted(files):
                    if not fn.lower().endswith(('.ttf', '.otf', '.ttc')):
                        continue
                    fid = QFontDatabase.addApplicationFont(os.path.join(dirpath, fn))
                    for fam in QFontDatabase.applicationFontFamilies(fid):
                        if fam and fam not in seen:
                            seen.add(fam); fams.append(fam)
        fams.sort(key=str.lower)
        return fams

    def load_bundled_fonts(self):
        """Register the display/script fonts that ship in the app's fonts/ folder so they
        appear in every font picker, and remember their names for the Fonts panel. These
        open-licence faces travel with the app even where they aren't installed."""
        from PySide6.QtGui import QFontDatabase
        self.bundled_fonts = []
        seen = set()
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts')
        if os.path.isdir(d):
            for fn in sorted(os.listdir(d)):
                if fn.lower().endswith(('.ttf', '.otf')):
                    fid = QFontDatabase.addApplicationFont(os.path.join(d, fn))
                    for fam in QFontDatabase.applicationFontFamilies(fid):
                        if fam not in seen:
                            seen.add(fam); self.bundled_fonts.append(fam)
        self.bundled_fonts.sort(key=str.lower)
        # Also surface the drop-in folder, listed separately in the Fonts panel.
        # Its contents ARE committed now (assets/fonts/just-a-fonts); this stays
        # because the folder is still a place to drop a face without reinstalling.
        self.user_fonts = []
        ud = os.path.expanduser('~/.local/share/fonts/just-a-fonts')
        if os.path.isdir(ud):
            useen = set(self.bundled_fonts)
            for fn in sorted(os.listdir(ud)):
                if fn.lower().endswith(('.ttf', '.otf')):
                    fid = QFontDatabase.addApplicationFont(os.path.join(ud, fn))
                    for fam in QFontDatabase.applicationFontFamilies(fid):
                        if fam and fam not in useen:
                            useen.add(fam); self.user_fonts.append(fam)
            self.user_fonts.sort(key=str.lower)
        # Jan's own licensed faces, on the platforms that need them said out
        # loud. No-op on Linux: the installer fc-cached them.
        self.register_licensed_fonts()

    def apply_font_family(self, fam):
        """Apply a font to the selected text (or the highlighted words if you're editing)."""
        if not (self.editor or any(o['type'] in ('text', 'artistic', 'button') for o in self.sel_objs())):
            self.hint('Select a text object first, then click a font.'); return
        self.set_prop('font', fam)
        self.hint(f'Applied font: {fam}')

    def _build_fonts_panel(self):
        """The Fonts studio tab: a filter box over collapsible groups (Bundled, then
        'My fonts' A–Z), group bodies built lazily on first expand so a large library
        doesn't slow startup."""
        from PySide6.QtWidgets import QScrollArea, QLineEdit, QToolButton
        import collections
        PANGRAM = 'The quick brown fox jumps over the lazy dog'
        wrap = QWidget(); v = QVBoxLayout(wrap); v.setContentsMargins(6, 8, 6, 6); v.setSpacing(6)
        v.addWidget(QLabel('<b>Fonts</b> — click a sample to apply it to the selected text.'))
        search = QLineEdit(); search.setPlaceholderText('Filter fonts…'); search.setClearButtonEnabled(True)
        v.addWidget(search)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget(); il = QVBoxLayout(inner); il.setContentsMargins(0, 0, 0, 0); il.setSpacing(0)
        scroll.setWidget(inner); v.addWidget(scroll, 1)

        def make_row(fam):
            b = QPushButton(PANGRAM); b.setCursor(Qt.PointingHandCursor); b.setToolTip(f'Apply {fam}')
            f = QFont(fam); f.setPixelSize(20); b.setFont(f)
            b.setStyleSheet('QPushButton{text-align:left;padding:6px 10px 0;border:0;'
                            'border-bottom:1px solid palette(mid);background:transparent}QPushButton:hover{background:palette(midlight)}')
            b.clicked.connect(lambda _=False, fam=fam: self.apply_font_family(fam))
            lab = QLabel(fam); lab.setStyleSheet('color:palette(placeholder-text);font-size:10px;padding:0 10px 6px;border-bottom:1px solid palette(mid)')
            row = QWidget(); rl = QVBoxLayout(row); rl.setContentsMargins(0, 0, 0, 0); rl.setSpacing(0)
            rl.addWidget(b); rl.addWidget(lab); return row

        groups = []
        if getattr(self, 'bundled_fonts', None):
            groups.append(('Bundled fonts', list(self.bundled_fonts)))
        uf = getattr(self, 'user_fonts', None) or []
        if uf:
            byl = collections.OrderedDict()
            for fam in uf:
                byl.setdefault(fam[0].upper() if fam[:1].isalpha() else '#', []).append(fam)
            for k, fams in byl.items():
                groups.append((f'My fonts · {k}', fams))

        self._font_sections = []
        for i, (title, fams) in enumerate(groups):
            hdr = QToolButton(); hdr.setCheckable(True); hdr.setChecked(i == 0); hdr.setCursor(Qt.PointingHandCursor)
            hdr.setStyleSheet('QToolButton{text-align:left;border:0;font-weight:700;color:palette(highlight);padding:8px 10px;background:palette(alternate-base)}')
            body = QWidget(); bl = QVBoxLayout(body); bl.setContentsMargins(0, 0, 0, 0); bl.setSpacing(0)
            st = {'title': title, 'fams': fams, 'hdr': hdr, 'body': body, 'bl': bl, 'built': False}
            def build_body(st=st):
                if st['built']:
                    return
                for fam in st['fams']:
                    st['bl'].addWidget(make_row(fam))
                st['built'] = True
            def toggle(open_, st=st, build_body=build_body):
                st['hdr'].setText(('▾ ' if open_ else '▸ ') + f"{st['title']}  ({len(st['fams'])})")
                if open_:
                    build_body()
                st['body'].setVisible(open_)
            hdr.toggled.connect(toggle)
            il.addWidget(hdr); il.addWidget(body)
            self._font_sections.append(st)
            toggle(i == 0)
        flat = QWidget(); fl2 = QVBoxLayout(flat); fl2.setContentsMargins(0, 0, 0, 0); fl2.setSpacing(0); flat.setVisible(False)
        il.addWidget(flat); il.addStretch()
        allfams = (getattr(self, 'bundled_fonts', None) or []) + uf

        def on_filter(q):
            q = q.strip().lower()
            while fl2.count():
                it = fl2.takeAt(0); w = it.widget()
                if w:
                    w.deleteLater()
            if not q:
                flat.setVisible(False)
                for st in self._font_sections:
                    st['hdr'].setVisible(True); st['body'].setVisible(st['hdr'].isChecked())
                return
            for st in self._font_sections:
                st['hdr'].setVisible(False); st['body'].setVisible(False)
            matches = [f for f in allfams if q in f.lower()][:300]
            for fam in matches:
                fl2.addWidget(make_row(fam))
            if not matches:
                fl2.addWidget(QLabel('<span style="color:gray">No fonts match.</span>'))
            flat.setVisible(True)
        search.textChanged.connect(on_filter)
        return wrap

    def build_studio(self):
        # Site
        sw = QWidget(); sl = QVBoxLayout(sw); sl.setContentsMargins(4, 4, 4, 4)
        # generous top+bottom margins → a clear gap separating the tab row above and the page list below
        self.site_name_label = QLabel(); self.site_name_label.setContentsMargins(0, 28, 0, 18)
        sl.addWidget(self.site_name_label)
        self.tree = LinelessTree(); self.tree.setHeaderHidden(True); self.tree.setColumnCount(1); self.tree.setIndentation(16)
        self.tree.itemClicked.connect(lambda it, _: self.goto_page(it.data(0, Qt.UserRole)))
        self.tree.itemDoubleClicked.connect(lambda it, _: self.page_props(self.page_by_id(it.data(0, Qt.UserRole))))
        self._plainify(self.tree); self._enable_hdrag(self.tree)
        sl.addWidget(self.tree, 3)
        ptb = QToolBar(); ptb.setIconSize(QSize(16, 16))
        for text, icon, slot in (('New page', 'document-new', self.insert_page_dialog), ('Delete page', 'edit-delete', self.delete_page),
                                 ('Move up', 'go-up', lambda: self.move_page(-1)), ('Move down', 'go-down', lambda: self.move_page(1)),
                                 ('Make sub-page', 'format-indent-more', lambda: self.indent_page(+1)),
                                 ('Promote one level', 'format-indent-less', lambda: self.indent_page(-1)),
                                 ('Page properties', 'document-properties', lambda: self.page_props(self.page()))):
            ptb.addAction(self.act(text, slot, None, icon))
        sl.addWidget(ptb)
        sl.addWidget(QLabel('<b>Master pages</b>'))
        self.mlist = QListWidget(); self.mlist.itemDoubleClicked.connect(lambda it: self.goto_master(it.data(Qt.UserRole)))
        self._plainify(self.mlist); self._enable_hdrag(self.mlist)
        sl.addWidget(self.mlist, 1)
        mtb = QToolBar(); mtb.setIconSize(QSize(16, 16))
        mtb.addAction(self.act('New master page', self.new_master, None, 'document-new'))
        mtb.addAction(self.act('Edit master page', lambda: self.mlist.currentItem() and self.goto_master(self.mlist.currentItem().data(Qt.UserRole)), None, 'document-edit'))
        mtb.addAction(self.act('Master properties', self.master_props, None, 'document-properties'))
        mtb.addAction(self.act('Delete master page', self.delete_master, None, 'edit-delete'))
        sl.addWidget(mtb)
        self.d_site = self.dock('Site', sw, 'site')
        # Keep the 'Site' windowTitle so its TAB reads 'Site' (not a blank blue square),
        # but still suppress the untabbed title strip with an empty title-bar widget.
        self.d_site.setTitleBarWidget(QWidget())

        # Swatches — sections spread out vertically; bigger swatch chips.
        SW = 28  # swatch chip size (px)
        cw = QWidget(); cl = QVBoxLayout(cw); cl.setContentsMargins(8, 10, 8, 8); cl.setSpacing(10)
        mrow = QHBoxLayout(); self.sw_group = QButtonGroup(self)
        for i, (k, lbl) in enumerate((('fill', 'Fill'), ('line', 'Line'), ('text', 'Text'))):
            b = QToolButton(); b.setText(lbl); b.setCheckable(True); b.setChecked(k == 'fill'); b.setToolButtonStyle(Qt.ToolButtonTextOnly)
            self.sw_group.addButton(b, i); mrow.addWidget(b)
        self.sw_group.idClicked.connect(lambda i: self.set_sw_mode(('fill', 'line', 'text')[i]))
        mrow.addStretch(); cl.addLayout(mrow)
        cl.addSpacing(10)   # gap between the Fill/Line/Text row and the swatch sections below
        cl.addWidget(QLabel('Site palette')); self.pal_grid = QGridLayout(); self.pal_grid.setSpacing(4); cl.addLayout(self.pal_grid)
        cl.addWidget(QLabel('Standard')); sg = QGridLayout(); sg.setSpacing(4); cl.addLayout(sg)
        none_b = QToolButton(); none_b.setIcon(swatch_icon('', SW)); none_b.setIconSize(QSize(SW, SW)); none_b.setToolTip('None'); none_b.setAutoRaise(True)
        none_b.clicked.connect(lambda: self.apply_swatch('')); sg.addWidget(none_b, 0, 0)
        for i, c in enumerate(STANDARD, 1):
            b = QToolButton(); b.setIcon(swatch_icon(c, SW)); b.setIconSize(QSize(SW, SW)); b.setToolTip(c); b.setAutoRaise(True)
            b.clicked.connect(lambda _=False, c=c: self.apply_swatch(c)); sg.addWidget(b, i // 7, i % 7)
        cb = QPushButton('Custom colour…'); cb.clicked.connect(self.custom_swatch); cl.addWidget(cb)
        ab = QPushButton('Add selected colour to site palette'); ab.clicked.connect(self.add_to_palette); cl.addWidget(ab)
        cl.addStretch()
        self.d_swatch = self.dock('Swatches', cw, 'swatches')

        # Colour — a live RGB / HSL mixer with spectrum, matching Serif's Colour tab.
        self._col_gesture = False; self._updating_col = False
        # bottom margin kept generous so the colour spectrum isn't jammed flush against the
        # Site / Swatches tab bar that sits directly below this dock — gives the tabs breathing room.
        cow = QWidget(); co = QVBoxLayout(cow); co.setContentsMargins(6, 6, 6, 18); co.setSpacing(7)
        crow = QHBoxLayout(); self.col_group = QButtonGroup(self)
        for i, (k, lbl) in enumerate((('fill', 'Fill'), ('line', 'Line'), ('text', 'Text'))):
            b = QToolButton(); b.setText(lbl); b.setCheckable(True); b.setChecked(k == 'fill'); b.setToolButtonStyle(Qt.ToolButtonTextOnly)
            self.col_group.addButton(b, i); crow.addWidget(b)
        self.col_group.idClicked.connect(lambda i: self.set_sw_mode(('fill', 'line', 'text')[i]))
        self.col_mode = QComboBox(); self.col_mode.addItems(['RGB', 'HSL']); self.col_mode.currentIndexChanged.connect(self.col_mode_changed)
        crow.addStretch(); crow.addWidget(self.col_mode); co.addLayout(crow)
        self.col_labels, self.col_sliders, self.col_spins = [], [], []
        cgrid = QGridLayout(); cgrid.setSpacing(5)
        for r in range(3):
            lab = QLabel(); s = QSlider(Qt.Horizontal); s.setRange(0, 255); sp = QSpinBox(); sp.setRange(0, 255); sp.setFixedWidth(56)
            s.valueChanged.connect(sp.setValue); sp.valueChanged.connect(s.setValue)
            s.valueChanged.connect(self.col_from_sliders)
            s.sliderReleased.connect(self.colour_end); sp.editingFinished.connect(self.colour_end)
            cgrid.addWidget(lab, r, 0); cgrid.addWidget(s, r, 1); cgrid.addWidget(sp, r, 2)
            self.col_labels.append(lab); self.col_sliders.append(s); self.col_spins.append(sp)
        co.addLayout(cgrid)
        hrow = QHBoxLayout(); hrow.addWidget(QLabel('Hex')); self.col_hex = QLineEdit(); self.col_hex.setMaxLength(7); self.col_hex.setFixedWidth(84)
        self.col_hex.editingFinished.connect(self.col_from_hex); hrow.addWidget(self.col_hex)
        self.col_preview = QFrame(); self.col_preview.setFixedSize(46, 24); self.col_preview.setFrameShape(QFrame.StyledPanel); hrow.addWidget(self.col_preview)
        self.eyedrop_btn = QToolButton(); self.eyedrop_btn.setCheckable(True)
        self.eyedrop_btn.setIcon(ticon(['color-picker', 'gtk-color-picker', 'tool-measure'], '⦿'))
        self.eyedrop_btn.setToolTip('Eyedropper — click the page to pick up a colour')
        self.eyedrop_btn.clicked.connect(self.start_eyedropper); hrow.addWidget(self.eyedrop_btn); hrow.addStretch()
        co.addLayout(hrow)
        self.spectrum = SpectrumBar(self.spectrum_pick, self.colour_end)
        self.spectrum.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        co.addWidget(self.spectrum, 1)  # fill the space below instead of wasting it on a stretch
        self.col_mode_changed()
        self.d_colour = self.dock('Colour', cow, 'colour'); self._hide_dock_title(self.d_colour)

        # Line — a gap above the first row and roomier spacing between rows
        lw = QWidget(); lf = QFormLayout(lw); lf.setContentsMargins(8, 16, 8, 8); lf.setVerticalSpacing(12)
        self.ln_w = QDoubleSpinBox(); self.ln_w.setRange(0, 60); self.ln_w.setSuffix(' px'); self.ln_w.setDecimals(1)
        self.ln_w.valueChanged.connect(lambda v: self.studio_set('strokeW', v))
        self.ln_style = QComboBox(); self.ln_style.addItems(['solid', 'dashed', 'dotted'])
        self.ln_style.currentTextChanged.connect(lambda v: self.studio_set('dash', v))
        self.ln_rad = QSpinBox(); self.ln_rad.setRange(0, 400); self.ln_rad.setSuffix(' px')
        self.ln_rad.valueChanged.connect(lambda v: self.studio_set('radius', v))
        lf.addRow('Width:', self.ln_w); lf.addRow('Style:', self.ln_style); lf.addRow('Corner radius:', self.ln_rad)
        self.d_line = self.dock('Line', lw, 'line')

        # Transparency — dropped down a little from the top
        tw = QWidget(); tl = QFormLayout(tw); tl.setContentsMargins(8, 22, 8, 8); tl.setVerticalSpacing(10)
        self.op_slider = QSlider(Qt.Horizontal); self.op_slider.setRange(0, 100)
        self.op_spin = QSpinBox(); self.op_spin.setRange(0, 100); self.op_spin.setSuffix(' %')
        self.op_slider.valueChanged.connect(self.op_spin.setValue)
        self.op_spin.valueChanged.connect(self.op_slider.setValue)
        self.op_spin.valueChanged.connect(lambda v: self.studio_set('opacity', 1 - v / 100))
        tl.addRow('Transparency:', self.op_slider); tl.addRow('', self.op_spin)
        self.d_trans = self.dock('Transparency', tw, 'transparency')

        # Transform — rows spread out vertically with a gap above
        xw = QWidget(); xf = QFormLayout(xw); xf.setContentsMargins(8, 12, 8, 8); xf.setVerticalSpacing(12); self.tf = {}
        for k, lbl, lo, hi, suf in (('x', 'X:', -5000, 20000, ' px'), ('y', 'Y:', -5000, 20000, ' px'), ('w', 'Width:', 1, 20000, ' px'),
                                    ('h', 'Height:', 1, 20000, ' px'), ('rot', 'Rotation:', -180, 180, '°')):
            sp = QDoubleSpinBox(); sp.setRange(lo, hi); sp.setSuffix(suf); sp.setDecimals(0 if k != 'rot' else 1)
            sp.valueChanged.connect(lambda v, k=k: self.studio_set(k, v)); xf.addRow(lbl, sp); self.tf[k] = sp
        self.anchor_cb = QCheckBox('Keep at bottom of every page')
        self.anchor_cb.setToolTip('For master page objects such as a footer: they stay the same distance from the bottom on pages of any height.')
        self.anchor_cb.toggled.connect(self.anchor_toggled)
        xf.addRow('', self.anchor_cb)
        self.d_xform = self.dock('Transform', xw, 'transform')

        # Layers
        yw = QWidget(); yl = QVBoxLayout(yw); yl.setContentsMargins(4, 4, 4, 4)
        self.layers = QListWidget(); self.layers.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.layers.itemSelectionChanged.connect(self.layers_selected)
        self.layers.itemDoubleClicked.connect(lambda it: self.edit_object(self.find(it.data(Qt.UserRole))) if self.find(it.data(Qt.UserRole)) else None)
        self._plainify(self.layers); self._enable_hdrag(self.layers)
        yl.addWidget(self.layers)
        ytb = QToolBar(); ytb.setIconSize(QSize(16, 16))
        ytb.addAction(self.act('Show / hide', self.toggle_hidden, None, ['view-visible', 'visibility']))
        ytb.addAction(self.a['lock'])
        ytb.addAction(self.a['fwd']); ytb.addAction(self.a['back1'])
        yl.addWidget(ytb)
        self.d_layers = self.dock('Layers', yw, 'layers')

        # Fonts — bundled + "My fonts"; collapsible groups, lazy-built, with a filter box.
        self.d_fonts = self.dock('Fonts', self._build_fonts_panel(), 'fonts')

        # Assets — a thumbnail library of every picture in the site (uploaded + AI-made).
        aw = QWidget(); aw.setObjectName('assetpanel'); aw.setMinimumWidth(104); al = QVBoxLayout(aw); al.setContentsMargins(4, 4, 4, 4); al.setSpacing(4)
        # a single thin edge on this panel's right side (same Mid colour as the rulers draw), so the
        # resize edge is visible on the left without putting a line beside the right-hand docks
        aw.setStyleSheet('#assetpanel{border-right:1px solid palette(mid);}')
        # Panel header: a proper 'Assets' title inside the panel (not the tiny top-left dock
        # title-bar text) — larger, with a little left/top padding so it reads as a heading.
        asset_title = QLabel('Assets')
        asset_title.setStyleSheet('font-size:15px; font-weight:bold; color:palette(text); padding:28px 2px 4px 8px;')
        al.addWidget(asset_title)
        browse = QPushButton(ticon(['folder-open', 'document-open'], ''), 'Browse…'); browse.setToolTip('Add every picture from a folder'); browse.clicked.connect(self.asset_browse_folder)
        add_file = QPushButton(ticon(['document-open'], ''), 'Open…'); add_file.clicked.connect(self.asset_add_file)
        add_ai = QPushButton(ticon(['applications-graphics'], ''), 'AI image…'); add_ai.clicked.connect(self.asset_add_ai)
        paint = QPushButton(ticon(['draw-brush', 'krita', 'applications-graphics'], '🖌'), 'Edit in PAINTcanvas')
        paint.setToolTip('Open the selected picture in just a… PAINTcanvas (or right-click an asset)')
        paint.clicked.connect(lambda: self.edit_in_paint())
        for b in (browse, add_file, add_ai, paint): b.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        # full words, no truncation — scroll the row with the < > arrows when it overflows
        al.addWidget(self._hscroll_row([browse, add_file, add_ai, paint]))
        self.asset_filter = 'all'; self.asset_cat_group = QButtonGroup(self); crow = QHBoxLayout(); crow.setSpacing(3)
        for i, (fk, lbl) in enumerate((('all', 'All'), ('pictures', 'Pictures'), ('graphics', 'Graphics'),
                                       ('samples', 'Clip Art'), ('library', 'Library'))):
            b = QToolButton(); b.setText(lbl); b.setCheckable(True); b.setChecked(fk == 'all'); b.setToolButtonStyle(Qt.ToolButtonTextOnly)
            if fk == 'library':
                b.setToolTip('Browse your stock-photo library — double-click or drag a photo onto the page')
            if fk == 'samples':
                b.setToolTip('Built-in Clip Art / Samples — grouped by theme; double-click or drag onto the page')
            b.clicked.connect(lambda _=False, fk=fk: self._set_asset_filter(fk))
            self.asset_cat_group.addButton(b, i); crow.addWidget(b)
        crow.addStretch(); al.addLayout(crow)
        self.lib_combo = QComboBox(); self.lib_combo.setVisible(False)
        self.lib_combo.currentIndexChanged.connect(lambda _=0: self.refresh_assets())
        al.addWidget(self.lib_combo)
        # Thumbnails sit in uniform framed boxes with no caption (the name is the tooltip).
        # ThumbGrid grows the icons with the panel and reflows between one and two columns.
        self.asset_list = ThumbGrid()
        self.asset_list.setStyleSheet(
            'QListWidget{background:transparent; border:none;}'
            'QListWidget::item{margin:3px;}'
            'QListWidget::item:selected{border:1px solid palette(highlight);}')
        self.asset_list.itemDoubleClicked.connect(self.asset_insert)
        self.asset_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.asset_list.customContextMenuRequested.connect(self.asset_context_menu)
        self.asset_list.filesDropped.connect(self.import_asset_files)
        al.addWidget(self.asset_list, 1)
        al.addWidget(QLabel('<span style="color:gray">Double-click or drag onto the page · drop pictures here to add · hover for the name.</span>'))
        self.d_assets = self.dock('Assets', aw, 'assets')
        self.d_assets.setWindowTitle('')   # keep windowTitle blank
        # Hide the empty dock title strip entirely: the in-panel 'Assets' heading is the title now, so
        # that strip only left 'Assets' stranded below it and wasted height the thumbnail list can use.
        self.d_assets.setTitleBarWidget(QWidget())

        # X8 text / layout studios (Character, Paragraph, Align / Distribute, Styles, Task Monitor).
        self.build_studio_x8()

        # Right side: Colour sits on top; below it, one tabbed group — the original
        # studio (Site / Swatches / Line / Transparency / Transform / Layers) that you
        # switch with its tabs, defaulting to Site.
        self.setTabPosition(Qt.RightDockWidgetArea, QTabWidget.North)
        self.splitDockWidget(self.d_colour, self.d_site, Qt.Vertical)
        for d in (self.d_swatch, self.d_line, self.d_trans, self.d_xform, self.d_layers, self.d_fonts,
                  self.d_char, self.d_para, self.d_align, self.d_styles, self.d_task):
            self.tabifyDockWidget(self.d_site, d)
            # Suppress each panel's own title strip: the tab above it already names the panel,
            # so the in-panel title is redundant. windowTitle is kept so the TAB stays labelled.
            d.setTitleBarWidget(QWidget())
        # Assets lives on the left, as a flyout tab, like Serif's Assets studio.
        self.addDockWidget(Qt.LeftDockWidgetArea, self.d_assets)
        self.d_colour.raise_(); self.d_site.raise_()
        self.resizeDocks([self.d_colour, self.d_site], [320, 410], Qt.Vertical)
        self.resizeDocks([self.d_assets], [196], Qt.Horizontal)  # two columns; narrow for one
        self.view_menu.addSeparator()
        sm = self.view_menu.addMenu('Studio')
        for d, lbl in ((self.d_site, 'Site'), (self.d_assets, 'Assets'), (self.d_swatch, 'Swatches'),
                       (self.d_colour, 'Colour'), (self.d_line, 'Line'), (self.d_trans, 'Transparency'),
                       (self.d_xform, 'Transform'), (self.d_layers, 'Layers'), (self.d_fonts, 'Fonts'),
                       (self.d_char, 'Character'), (self.d_para, 'Paragraph'), (self.d_align, 'Align'),
                       (self.d_styles, 'Styles'), (self.d_task, 'Task Monitor')):
            a = d.toggleViewAction()
            if not a.text(): a.setText(lbl)  # d_site/d_colour have a blank windowTitle (hidden dock title)
            sm.addAction(a)
        # A visible, obvious way to show/hide the Assets panel: a checkable 'Assets' button
        # on the Standard toolbar (the panel itself has no title bar to close it from).
        assets_toggle = self.d_assets.toggleViewAction()
        assets_toggle.setText('Assets'); assets_toggle.setIcon(ticon(['folder-pictures', 'image-x-generic', 'view-preview'], '🖼'))
        assets_toggle.setToolTip('Show or hide the Assets panel')
        if getattr(self, '_std_toolbar', None):
            self._std_toolbar.addSeparator()
            self._std_toolbar.addAction(assets_toggle)
            w = self._std_toolbar.widgetForAction(assets_toggle)
            if w: w.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.resizeDocks([self.d_site], [300], Qt.Horizontal)
        self.build_autohide()

    # ------------------------------------------------------------ X8 studios
    def build_studio_x8(self):
        """Build the five WebPlus-X8 studio tabs: Character, Paragraph, Align / Distribute,
        Styles and Task Monitor. Each is a right-side QDockWidget tabified into the studio
        stack by build_studio. They reuse the existing text-format / align / link machinery."""
        from PySide6.QtGui import QTextCursor, QTextCharFormat, QTextFormat
        self._x8_updating = False

        # --- Character ------------------------------------------------------
        cw = QWidget(); cl = QVBoxLayout(cw); cl.setContentsMargins(8, 14, 8, 8); cl.setSpacing(8)
        cl.addWidget(QLabel('<b>Character</b>'))
        self.ch_font = GroupedFontCombo(); self.ch_font.setMaximumWidth(220)
        self.ch_font.familyChanged.connect(lambda fam: self._x8_updating or self.set_prop('font', fam))
        cl.addWidget(self.ch_font)
        frow = QHBoxLayout()
        self.ch_size = QSpinBox(); self.ch_size.setRange(4, 400); self.ch_size.setSuffix(' px'); self.ch_size.setFixedWidth(84)
        self.ch_size.valueChanged.connect(lambda v: self._x8_updating or self.set_prop('size', v))
        frow.addWidget(QLabel('Size')); frow.addWidget(self.ch_size); frow.addStretch(); cl.addLayout(frow)
        brow = QHBoxLayout()
        for key, glyph, tip in (('bold', 'B', 'Bold'), ('italic', 'I', 'Italic'), ('underline', 'U', 'Underline')):
            b = QToolButton(); b.setText(glyph); b.setToolTip(tip); b.setAutoRaise(True); b.setFixedWidth(30)
            f = b.font(); f.setBold(key == 'bold'); f.setItalic(key == 'italic'); f.setUnderline(key == 'underline'); b.setFont(f)
            b.clicked.connect(lambda _=False, k=key: self.text_style(k)); brow.addWidget(b)
        # Strikethrough + super/subscript (editor-selection only — classic character formatting).
        for label, tip, fn in (('S̶', 'Strikethrough', lambda: self._char_strike()),
                               ('x²', 'Superscript', lambda: self._char_vertalign('super')),
                               ('x₂', 'Subscript', lambda: self._char_vertalign('sub'))):
            b = QToolButton(); b.setText(label); b.setToolTip(tip + ' (while editing text)'); b.setAutoRaise(True); b.setFixedWidth(30)
            b.clicked.connect(lambda _=False, f=fn: f()); brow.addWidget(b)
        brow.addStretch(); cl.addLayout(brow)
        trow = QHBoxLayout()
        self.ch_track = QDoubleSpinBox(); self.ch_track.setRange(-10, 40); self.ch_track.setDecimals(1); self.ch_track.setSuffix(' px'); self.ch_track.setFixedWidth(84)
        self.ch_track.valueChanged.connect(lambda v: self._x8_updating or self.set_prop('tracking', v))
        trow.addWidget(QLabel('Tracking')); trow.addWidget(self.ch_track); trow.addStretch(); cl.addLayout(trow)
        blrow = QHBoxLayout()
        self.ch_base = QSpinBox(); self.ch_base.setRange(-40, 40); self.ch_base.setSuffix(' px'); self.ch_base.setFixedWidth(84)
        self.ch_base.setToolTip('Baseline shift of the selected text (while editing)')
        self.ch_base.valueChanged.connect(lambda v: self._x8_updating or self._char_baseline(v))
        blrow.addWidget(QLabel('Baseline')); blrow.addWidget(self.ch_base); blrow.addStretch(); cl.addLayout(blrow)
        crow = QHBoxLayout()
        self.ch_case = QComboBox(); self.ch_case.addItems(['Normal', 'UPPERCASE', 'lowercase', 'Capitalize'])
        self.ch_case.currentIndexChanged.connect(lambda i: self._x8_updating or self.set_prop('case', ('none', 'uppercase', 'lowercase', 'capitalize')[i]))
        crow.addWidget(QLabel('Case')); crow.addWidget(self.ch_case, 1); cl.addLayout(crow)
        cl.addStretch()
        self.d_char = self.dock('Character', cw, 'character')

        # --- Paragraph ------------------------------------------------------
        pw = QWidget(); pf = QFormLayout(pw); pf.setContentsMargins(8, 14, 8, 8); pf.setVerticalSpacing(9)
        arow = QHBoxLayout(); self._para_align_btns = {}
        for how, glyph, tip in (('left', '☰', 'Align left'), ('center', '☲', 'Centre'),
                               ('right', '☱', 'Align right'), ('justify', '☷', 'Justify')):
            b = QToolButton(); b.setText(glyph); b.setToolTip(tip); b.setCheckable(True); b.setAutoRaise(True)
            b.clicked.connect(lambda _=False, h=how: self.set_prop('align', h)); arow.addWidget(b)
            self._para_align_btns[how] = b
        arow.addStretch(); aw = QWidget(); aw.setLayout(arow); pf.addRow('Align:', aw)
        self.pa_lh = QDoubleSpinBox(); self.pa_lh.setRange(0.8, 4.0); self.pa_lh.setSingleStep(0.1); self.pa_lh.setDecimals(2)
        self.pa_lh.valueChanged.connect(lambda v: self._x8_updating or self.set_prop('lh', v)); pf.addRow('Line spacing:', self.pa_lh)
        self.pa_sb = QSpinBox(); self.pa_sb.setRange(0, 200); self.pa_sb.setSuffix(' px')
        self.pa_sb.valueChanged.connect(lambda v: self._x8_updating or self.set_prop('spacebefore', v)); pf.addRow('Space before:', self.pa_sb)
        self.pa_sa = QSpinBox(); self.pa_sa.setRange(0, 200); self.pa_sa.setSuffix(' px')
        self.pa_sa.valueChanged.connect(lambda v: self._x8_updating or self.set_prop('spaceafter', v)); pf.addRow('Space after:', self.pa_sa)
        self.pa_ind = QSpinBox(); self.pa_ind.setRange(0, 400); self.pa_ind.setSuffix(' px')
        self.pa_ind.valueChanged.connect(lambda v: self._x8_updating or self.set_prop('indent', v)); pf.addRow('First-line indent:', self.pa_ind)
        self.pa_bi = QSpinBox(); self.pa_bi.setRange(0, 400); self.pa_bi.setSuffix(' px')
        self.pa_bi.valueChanged.connect(lambda v: self._x8_updating or self.set_prop('blockindent', v)); pf.addRow('Block indent:', self.pa_bi)
        lrow = QHBoxLayout()
        for style, glyph, tip in (('disc', '•', 'Bulleted list'), ('decimal', '1.', 'Numbered list'), ('none', '✕', 'Remove list')):
            b = QToolButton(); b.setText(glyph); b.setToolTip(tip + ' (while editing text)'); b.setAutoRaise(True)
            b.clicked.connect(lambda _=False, s=style: self.text_list(s)); lrow.addWidget(b)
        lrow.addStretch(); lw = QWidget(); lw.setLayout(lrow); pf.addRow('Bullets:', lw)
        self.d_para = self.dock('Paragraph', pw, 'paragraph')

        # --- Align / Distribute --------------------------------------------
        gw = QWidget(); gl = QVBoxLayout(gw); gl.setContentsMargins(8, 14, 8, 8); gl.setSpacing(8)
        gl.addWidget(QLabel('<b>Align</b>'))
        ag = QGridLayout(); ag.setSpacing(4)
        aligns = (('left', '├', 'Align left edges'), ('hcenter', '│', 'Align centres horizontally'),
                  ('right', '┤', 'Align right edges'), ('top', '┬', 'Align top edges'),
                  ('vcenter', '─', 'Align middles vertically'), ('bottom', '┴', 'Align bottom edges'))
        for i, (how, glyph, tip) in enumerate(aligns):
            b = QToolButton(); b.setText(glyph); b.setToolTip(tip); b.setAutoRaise(True); b.setFixedSize(34, 30)
            b.clicked.connect(lambda _=False, h=how: self.align(h)); ag.addWidget(b, i // 3, i % 3)
        gl.addLayout(ag)
        gl.addWidget(QLabel('<b>Distribute / space evenly</b>'))
        dg = QHBoxLayout()
        for how, text, tip in (('disth', 'Across', 'Space the selected objects evenly left-to-right'),
                              ('distv', 'Down', 'Space the selected objects evenly top-to-bottom')):
            b = QPushButton(text); b.setToolTip(tip); b.clicked.connect(lambda _=False, h=how: self.align(h)); dg.addWidget(b)
        gl.addLayout(dg)
        pb = QPushButton('Centre on page'); pb.clicked.connect(lambda: self.align('page')); gl.addWidget(pb)
        gl.addWidget(QLabel('<span style="color:gray">Select two or more objects to align; three or more to distribute.</span>'))
        gl.addStretch()
        self.d_align = self.dock('Align', gw, 'aligndock')

        # --- Styles gallery -------------------------------------------------
        yw = QWidget(); yl = QVBoxLayout(yw); yl.setContentsMargins(8, 14, 8, 8); yl.setSpacing(6)
        yl.addWidget(QLabel('<b>Styles</b>'))
        self.styles_list = QListWidget(); self.styles_list.itemDoubleClicked.connect(lambda it: self.apply_style(it.data(Qt.UserRole)))
        yl.addWidget(self.styles_list, 1)
        srow = QHBoxLayout()
        ap = QPushButton('Apply'); ap.clicked.connect(lambda: self.styles_list.currentItem() and self.apply_style(self.styles_list.currentItem().data(Qt.UserRole)))
        cap = QPushButton('Capture…'); cap.setToolTip('Save the selected object’s look as a new named style'); cap.clicked.connect(self.capture_style)
        dl = QPushButton('Delete'); dl.clicked.connect(self.delete_style)
        for b in (ap, cap, dl): srow.addWidget(b)
        yl.addLayout(srow)
        yl.addWidget(QLabel('<span style="color:gray">Double-click a style to apply it to the selected object(s).</span>'))
        self.d_styles = self.dock('Styles', yw, 'stylesdock')

        # --- Task Monitor ---------------------------------------------------
        tw = QWidget(); tl = QVBoxLayout(tw); tl.setContentsMargins(8, 14, 8, 8); tl.setSpacing(6)
        hdr = QHBoxLayout(); hdr.addWidget(QLabel('<b>Task Monitor</b>')); hdr.addStretch()
        rb = QToolButton(); rb.setText('↻'); rb.setToolTip('Re-check the site now'); rb.setAutoRaise(True)
        rb.clicked.connect(self.refresh_task_monitor); hdr.addWidget(rb); tl.addLayout(hdr)
        self.task_list = QListWidget(); self.task_list.itemDoubleClicked.connect(self._task_goto)
        tl.addWidget(self.task_list, 1)
        arow2 = QHBoxLayout()
        at = QPushButton('Add reminder…'); at.clicked.connect(self.add_task_reminder)
        rt = QPushButton('Remove'); rt.clicked.connect(self.remove_task_reminder)
        arow2.addWidget(at); arow2.addWidget(rt); tl.addLayout(arow2)
        tl.addWidget(QLabel('<span style="color:gray">Warnings are recomputed when you click ↻. Double-click to go to the item.</span>'))
        self.d_task = self.dock('Task Monitor', tw, 'taskmonitor')
        self.refresh_styles_list()
        QTimer.singleShot(0, self.refresh_task_monitor)

    # ---- Character helpers (editor-selection formatting) ------------------
    def _char_strike(self):
        from PySide6.QtGui import QTextCharFormat
        if not self.editor:
            self.hint('Double-click a text frame to edit it, then strike through the selected words.'); return
        c = self.editor.textCursor(); fmt = QTextCharFormat()
        fmt.setFontStrikeOut(not c.charFormat().fontStrikeOut())
        c.mergeCharFormat(fmt); self.editor.setTextCursor(c)

    def _char_vertalign(self, which):
        from PySide6.QtGui import QTextCharFormat
        if not self.editor:
            self.hint('Double-click a text frame to edit it, then apply super/subscript to the selection.'); return
        c = self.editor.textCursor(); cur = c.charFormat(); fmt = QTextCharFormat()
        want = QTextCharFormat.AlignSuperScript if which == 'super' else QTextCharFormat.AlignSubScript
        fmt.setVerticalAlignment(QTextCharFormat.AlignNormal if cur.verticalAlignment() == want else want)
        c.mergeCharFormat(fmt); self.editor.setTextCursor(c)

    def _char_baseline(self, px):
        from PySide6.QtGui import QTextCharFormat
        if not self.editor:
            self.hint('Baseline shift applies to the words you select while editing a text frame.'); return
        c = self.editor.textCursor(); fmt = QTextCharFormat()
        fmt.setBaselineOffset(-float(px) * 100.0 / max(1, self.ch_size.value()))
        c.mergeCharFormat(fmt); self.editor.setTextCursor(c)

    def refresh_x8_studio(self):
        """Mirror the selection into the Character / Paragraph tabs (called from update_ui)."""
        if not hasattr(self, 'd_char'): return
        self._x8_updating = True
        objs = [o for o in self.sel_objs() if o['type'] in ('text', 'artistic', 'button', 'nav', 'table', 'form', 'rotator')]
        o = objs[0] if objs else None
        texty = bool(o)
        for w in (self.ch_font, self.ch_size, self.ch_track, self.ch_case, self.ch_base,
                  self.pa_lh, self.pa_sb, self.pa_sa, self.pa_ind, self.pa_bi):
            w.setEnabled(texty)
        for b in self._para_align_btns.values(): b.setEnabled(texty)
        if o:
            self.ch_font.setCurrentFamily(o.get('font', SANS))
            self.ch_size.setValue(int(o.get('size', 16)))
            self.ch_track.setValue(float(o.get('tracking', 0) or 0))
            self.ch_base.setValue(int(o.get('baseline', 0) or 0))
            self.ch_case.setCurrentIndex({'none': 0, 'uppercase': 1, 'lowercase': 2, 'capitalize': 3}.get(o.get('case', 'none'), 0))
            self.pa_lh.setValue(float(o.get('lh', 1.4)))
            self.pa_sb.setValue(int(o.get('spacebefore', 0) or 0)); self.pa_sa.setValue(int(o.get('spaceafter', 0) or 0))
            self.pa_ind.setValue(int(o.get('indent', 0) or 0)); self.pa_bi.setValue(int(o.get('blockindent', 0) or 0))
            al = o.get('align', 'left')
            for how, b in self._para_align_btns.items(): b.setChecked(how == al)
        self._x8_updating = False
        self.refresh_styles_list()

    # ---- Styles gallery ---------------------------------------------------
    STYLE_KEYS = ('fill', 'stroke', 'strokeW', 'radius', 'dash', 'color', 'font', 'size',
                  'bold', 'italic', 'underline', 'align', 'lh', 'shadow', 'glow', 'reflect', 'grad')

    def _builtin_styles(self):
        return [
            ('Card', dict(fill='#ffffff', stroke='#e2e8ec', strokeW=1, radius=12,
                          shadow=dict(dx=0, dy=6, blur=18, color='#00000026'))),
            ('Primary button', dict(fill='#2a7d6b', color='#ffffff', radius=6, bold=True, strokeW=0)),
            ('Outline', dict(fill='', stroke='#2a7d6b', strokeW=2, radius=6, color='#2a7d6b')),
            ('Soft panel', dict(fill='#f3f6f8', stroke='', strokeW=0, radius=10)),
            ('Heading', dict(color='#1f2a30', size=34, bold=True, font='Montserrat', lh=1.15)),
            ('Subtle note', dict(color='#6b7378', size=14, italic=True)),
            ('Pill tag', dict(fill='#eef3f1', color='#2a7d6b', radius=40, bold=True, strokeW=0)),
        ]

    def refresh_styles_list(self):
        if not hasattr(self, 'styles_list'): return
        self.styles_list.blockSignals(True); self.styles_list.clear()
        for name, props in self._builtin_styles():
            it = QListWidgetItem('■  ' + name); it.setData(Qt.UserRole, ('builtin', name)); self.styles_list.addItem(it)
        for name in sorted((self.site.get('styles') or {}).keys()):
            it = QListWidgetItem('★  ' + name); it.setData(Qt.UserRole, ('user', name)); self.styles_list.addItem(it)
        self.styles_list.blockSignals(False)

    def _style_props(self, ref):
        kind, name = ref
        if kind == 'builtin':
            return dict(self._builtin_styles()).get(name)
        return (self.site.get('styles') or {}).get(name)

    def apply_style(self, ref):
        props = self._style_props(ref)
        objs = [o for o in self.sel_objs() if not o.get('locked')]
        if not props or not objs:
            self.hint('Select an object, then double-click a style to apply it.'); return
        self.commit()
        for o in objs:
            for k, v in props.items():
                o[k] = copy.deepcopy(v)
            if o.get('html') and any(k in TEXT_PROPS for k in props):
                o['html'] = clear_text_format(o, [k for k in props if k in TEXT_PROPS])
        self.refresh()
        self.hint(f'Applied style “{ref[1]}”.')

    def capture_style(self):
        objs = self.sel_objs()
        if not objs:
            self.hint('Select an object first, then Capture its look as a style.'); return
        name, ok = QInputDialog.getText(self, 'Capture Style', 'Name for this style:')
        if not ok or not name.strip(): return
        o = objs[0]; props = {k: copy.deepcopy(o[k]) for k in self.STYLE_KEYS if k in o and o.get(k) not in (None, '')}
        self.commit(); self.site.setdefault('styles', {})[name.strip()] = props
        self.dirty = True; self.refresh_styles_list()
        self.hint(f'Saved style “{name.strip()}”.')

    def delete_style(self):
        it = self.styles_list.currentItem()
        if not it: return
        kind, name = it.data(Qt.UserRole)
        if kind != 'user':
            self.hint('Built-in styles can’t be deleted. Only your captured styles can.'); return
        self.commit(); (self.site.get('styles') or {}).pop(name, None); self.dirty = True; self.refresh_styles_list()

    # ---- Task Monitor -----------------------------------------------------
    def refresh_task_monitor(self):
        if not hasattr(self, 'task_list'): return
        self.task_list.clear()
        findings = []   # (severity, text, page_id, obj_id)
        ICON = {'warn': '⚠', 'info': 'ℹ', 'todo': '☐', 'ok': '✔'}
        # 1) Broken links (reuse the link machinery).
        try:
            for r in self.all_links():
                _, ok = self.describe_link(r['link'])
                if r.get('link') and r['link'].get('type') != 'url' and not ok:
                    pid = r['owner']['id']
                    findings.append(('warn', f"Broken link on {r['where']}", pid, r['obj']['id']))
        except Exception:
            pass
        # 2) Per-page rules: title, pictures without alt text / oversized, empty pages.
        for p in self.site['pages']:
            objs = p['objects']
            if not (p.get('seotitle') or p.get('title')):
                findings.append(('warn', f"Page “{p.get('title') or p['file']}” has no title", p['id'], None))
            if not objs:
                findings.append(('info', f"Page “{p.get('title') or p['file']}” is empty", p['id'], None))
            for o in objs:
                if o['type'] in ('picture', 'lightbox', 'imgzoom') and o.get('src'):
                    if not (o.get('alt') or '').strip():
                        findings.append(('todo', f"Picture on “{p.get('title') or p['file']}” has no alt text", p['id'], o['id']))
                    asset = self.site.get('assets', {}).get(o.get('src'))
                    if isinstance(asset, str) and len(asset) > 1_400_000:
                        findings.append(('warn', f"Large image on “{p.get('title') or p['file']}” (~{len(asset)//1000}KB)", p['id'], o['id']))
                if o['type'] in ('button', 'nav') and not o.get('link') and o['type'] == 'button':
                    findings.append(('todo', f"Button on “{p.get('title') or p['file']}” has no link", p['id'], o['id']))
        # 3) Site-level reminders.
        if not (self.site.get('seo', {}).get('base') or self.site.get('baseurl')):
            findings.append(('info', 'No base web address set (Site-wide SEO) — social previews need it', None, None))
        if self.dirty:
            findings.append(('info', 'You have unsaved changes', None, None))
        # 4) User to-dos stored in the site.
        for td in self.site.get('todos', []):
            findings.append(('todo', td, None, None))
        if not findings:
            findings = [('ok', 'No problems found. Nice work!', None, None)]
        for sev, text, pid, oid in findings:
            it = QListWidgetItem(f"{ICON.get(sev, '')}  {text}")
            it.setData(Qt.UserRole, (pid, oid)); self.task_list.addItem(it)

    def _task_goto(self, it):
        pid, oid = it.data(Qt.UserRole) or (None, None)
        if pid and any(p['id'] == pid for p in self.site['pages']):
            self.goto_page(pid)
            if oid:
                self.select([oid])
                if self.items.get(oid): self.view.centerOn(self.items[oid])

    def add_task_reminder(self):
        text, ok = QInputDialog.getText(self, 'Add Reminder', 'Reminder / to-do:')
        if ok and text.strip():
            self.site.setdefault('todos', []).append(text.strip()); self.dirty = True; self.refresh_task_monitor()

    def remove_task_reminder(self):
        it = self.task_list.currentItem()
        if not it: return
        txt = it.text().split('  ', 1)[-1]
        todos = self.site.get('todos', [])
        if txt in todos: todos.remove(txt); self.dirty = True; self.refresh_task_monitor()

    # ---- Advanced per-object HTML (id / class / CSS / attributes) ---------
    def advanced_html_dialog(self, o):
        dlg = QDialog(self); dlg.setWindowTitle('Advanced HTML'); dlg.resize(520, 440); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('<b>Custom HTML for this object</b><br>'
                             '<span style="color:gray">These are emitted on the object’s tag when you publish. '
                             'For power users — leave blank if unsure.</span>'))
        form = QFormLayout(); lay.addLayout(form)
        e_id = QLineEdit(o.get('htmlid', '') or ''); e_id.setPlaceholderText('my-section'); form.addRow('HTML id:', e_id)
        e_cls = QLineEdit(o.get('htmlclass', '') or ''); e_cls.setPlaceholderText('promo featured'); form.addRow('Extra class(es):', e_cls)
        lay.addWidget(QLabel('Inline CSS (e.g. <code>box-shadow:0 2px 8px #0003; color:red</code>):'))
        e_css = QPlainTextEdit(o.get('htmlcss', '') or ''); e_css.setFixedHeight(80); lay.addWidget(e_css)
        lay.addWidget(QLabel('Attributes, one per line as <code>name=value</code> (value optional):'))
        e_at = QPlainTextEdit(o.get('htmlattrs', '') or ''); e_at.setFixedHeight(80)
        e_at.setPlaceholderText('data-aos=fade-up\nrole=region\naria-label=Promo'); lay.addWidget(e_at)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if dlg.exec() != QDialog.Accepted: return
        self.commit()
        for ob in self.sel_objs():
            if ob.get('locked'): continue
            ob['htmlid'] = e_id.text().strip()
            ob['htmlclass'] = e_cls.text().strip()
            ob['htmlcss'] = e_css.toPlainText().strip()
            ob['htmlattrs'] = e_at.toPlainText().strip()
        self.dirty = True; self.refresh()

    def build_autohide(self):
        """Wire the pinnable auto-hide helper to each side, add the pin buttons and View-menu
        toggles. Default is BOTH SIDES PINNED, so nothing collapses and the window is byte-identical
        to before — the strips/animations only ever appear once a side is unpinned."""
        left_docks = [self.d_assets]
        right_docks = [self.d_colour, self.d_site, self.d_swatch, self.d_line,
                       self.d_trans, self.d_xform, self.d_layers, self.d_fonts,
                       self.d_char, self.d_para, self.d_align, self.d_styles, self.d_task]
        self.ah_left = AutoHidePanels(self, left_docks, Qt.LeftDockWidgetArea, 'left', self._autohide_changed)
        self.ah_right = AutoHidePanels(self, right_docks, Qt.RightDockWidgetArea, 'right', self._autohide_changed)
        # View-menu toggles (checked = PINNED = stays open; uncheck = auto-hide to the edge strip).
        self.view_menu.addSeparator()
        self.act_pin_left = self.act('Pin &left panel open', lambda: self.ah_left.toggle_pinned(),
                                     None, None, checkable=True,
                                     tip='Uncheck to auto-hide the Assets panel to a thin strip (small screens)')
        self.act_pin_right = self.act('Pin &right panels open', lambda: self.ah_right.toggle_pinned(),
                                      None, None, checkable=True,
                                      tip='Uncheck to auto-hide the studio panels to a thin strip (small screens)')
        self.act_pin_left.setChecked(True); self.act_pin_right.setChecked(True)
        self.view_menu.addAction(self.act_pin_left); self.view_menu.addAction(self.act_pin_right)
        # Little 📌 pin buttons on the Standard toolbar — a discoverable, always-visible control.
        if getattr(self, '_std_toolbar', None):
            self._std_toolbar.addSeparator()
            self._std_toolbar.addAction(self.act_pin_left)
            self._std_toolbar.addAction(self.act_pin_right)
            for a in (self.act_pin_left, self.act_pin_right):
                w = self._std_toolbar.widgetForAction(a)
                if w:
                    a.setText('📌'); w.setToolButtonStyle(Qt.ToolButtonTextOnly)
        # Restore each side's persisted pin state (default True = pinned). Deferred so it runs
        # after restore_layout has realised the docks.
        QTimer.singleShot(0, self._apply_autohide_settings)

    def _apply_autohide_settings(self):
        for side, ah, act in (('pin_left', self.ah_left, self.act_pin_left),
                              ('pin_right', self.ah_right, self.act_pin_right)):
            pinned = self.settings.value(side, True, type=bool)
            act.setChecked(pinned)
            ah.set_pinned(pinned)

    def _autohide_changed(self, ah):
        """Called by a side when its pin state changes: keep the menu check + QSettings in sync."""
        act = self.act_pin_left if ah is getattr(self, 'ah_left', None) else self.act_pin_right
        key = 'pin_left' if ah is getattr(self, 'ah_left', None) else 'pin_right'
        if act.isChecked() != ah.is_pinned(): act.setChecked(ah.is_pinned())
        self.settings.setValue(key, ah.is_pinned())

    def restore_layout(self):
        g = self.settings.value('geometry'); s = self.settings.value('state')
        if g: self.restoreGeometry(g)
        if s: self.restoreState(s, LAYOUT_VERSION)
        self.toggle_rulers()
        # A restored layout can collapse the right-hand studio group to zero size, which hides the
        # Site file-list AND its toolbar buttons together. Self-heal once sizes are realised — twice,
        # since a single pass at t=0 can run before the dock sizes have settled and miss the collapse.
        QTimer.singleShot(0, self._ensure_studio_visible)
        QTimer.singleShot(200, self._ensure_studio_visible)

    def _ensure_studio_visible(self):
        """If the Site / Colour studio group came back hidden or collapsed to near-zero, give it a
        sane size and show it, so the Site file-list and its page buttons can never disappear."""
        for d in (self.d_colour, self.d_site, self.d_assets):
            try:
                if not d.isFloating() and not d.isVisible():
                    d.setVisible(True)
            except Exception:
                pass
        try:
            if self.d_site.height() < 60 or self.d_colour.height() < 60:
                self.resizeDocks([self.d_colour, self.d_site], [320, 410], Qt.Vertical)
                self.d_site.raise_()
            if self.d_assets.width() < 40:
                self.resizeDocks([self.d_assets], [196], Qt.Horizontal)
        except Exception:
            pass

    # ------------------------------------------------------------ refresh
    def refresh(self):
        if self.editor: self.finish_edit(); return
        if not any(p['id'] == self.cur_page for p in self.site['pages']): self.cur_page = self.site['pages'][0]['id']
        if self.edit_master and not self.cur_master(): self.edit_master = None
        ids = {o['id'] for o in self.layer()}
        self.sel = [i for i in self.sel if i in ids]
        self.rebuild_scene()
        self.schedule_ui()

    def rebuild_scene(self):
        sc = self.view.scene(); sc.clear(); self.items = {}
        W, Hh = self.site['width'], self.page_h()
        sc.setSceneRect(QRectF(-300, -200, W + 600, Hh + 400))
        z = 0
        if not self.edit_master:
            for o in self.master_of(self.page())['objects']:
                if o.get('hidden'): continue
                it = ObjItem(o, self, master=True)
                if o.get('anchor') == 'bottom': it.dy = Hh - self.site['height']; it.sync()
                it.setZValue(z); z += 1; sc.addItem(it); self.items['m:' + o['id']] = it
        for o in self.layer():
            if o.get('hidden'): continue
            it = ObjItem(o, self); it.setZValue(1000 + z); z += 1; sc.addItem(it); self.items[o['id']] = it
        rendered = self.layer() + (self.master_of(self.page())['objects'] if not self.edit_master else [])
        for o in rendered:
            if o.get('type') == 'youtube' and o.get('video'): self._ensure_yt_thumb(o['video'])
        self.view.viewport().update()

    def schedule_ui(self):
        if not self._ui_pending:
            self._ui_pending = True; QTimer.singleShot(0, self.update_ui)

    def update_ui(self):
        self._ui_pending = False
        self.update_title(); self.build_ctx(); self.refresh_site_tab(); self.refresh_palette(); self.refresh_colour(); self.refresh_props(); self.refresh_layers(); self.refresh_assets(); self.refresh_x8_studio()
        self.update_rulers(); self.update_hint()
        m = self.cur_master()
        self.banner.setVisible(bool(m))
        if m: self.banner_label.setText(f'Editing master page “{m["name"]}”. Changes appear on every page that uses it.')
        p = self.page()
        self.page_label.setText(f'Master: {m["name"]}' if m else f'Page {self.site["pages"].index(p) + 1} of {len(self.site["pages"])}: {p["title"]}')
        self.a['undo'].setEnabled(bool(self.undo)); self.a['redo'].setEnabled(bool(self.redo))
        has = bool(self.sel)
        for k in ('cut', 'copy', 'dup', 'delete', 'front', 'fwd', 'back1', 'back', 'link', 'lock'): self.a[k].setEnabled(has)
        self.a['paste'].setEnabled(bool(self.clip))

    def live_update(self):
        self.view.viewport().update(); self.update_rulers(); self.refresh_props()

    def update_title(self):
        if self.path:
            folder = os.path.dirname(self.path); home = os.path.expanduser('~')
            if folder == home or folder.startswith(home + os.sep): folder = '~' + folder[len(home):]
            name = f'{os.path.basename(self.path)} ({folder})'
        else:
            name = f'{self.site["name"]} (not saved yet)'
        self.setWindowTitle(f'{"● " if self.dirty else ""}{name} — {APP}')

    def update_hint(self):
        if self.sel:
            os_ = self.sel_objs()
            if len(os_) == 1:
                o = os_[0]
                extra = ' Double-click to edit the text.' if o['type'] in ('text', 'artistic', 'button') else \
                        ' Double-click to replace the picture.' if o['type'] == 'picture' else \
                        ' Double-click to edit the cells.' if o['type'] == 'table' else \
                        ' Double-click to choose its photos and timing.' if o['type'] == 'gallery' else \
                        ' Each button shares whichever page it is on. Double-click to choose the sites.' if o['type'] == 'share' else \
                        ' It updates automatically when you add or rename pages.' if o['type'] == 'nav' else \
                        ' Double-click to choose which page’s stories it lists. New stories appear automatically.' if o['type'] == 'newsfeed' else \
                        ' Double-click to add and edit its slides.' if o['type'] == 'slider' else \
                        ' Double-click to set the PayPal account, item and price.' if o['type'] == 'paypal' else ''
                self.hint(f'{TYPE_NAMES[o["type"]]} selected.{extra}' + (' (Locked)' if o.get('locked') else ''))
            else:
                self.hint(f'{len(os_)} objects selected. Drag to move them together.')
        else:
            t = next((x for x in TOOLS if x[0] == self.tool), None)
            self.hint(t[4] if t else '')

    # ------------------------------------------------------------ context toolbar
    def build_ctx(self):
        tb = self.ctx; tb.clear()
        objs = self.sel_objs(); o = objs[0] if objs else None
        def add(w): tb.addWidget(w); return w
        def label(t): l = QLabel(f' {t} '); add(l)
        def btn(icon, tip, slot, checked=None, glyph=''):
            a = QAction(ticon(icon if isinstance(icon, list) else [icon], glyph), tip, tb); a.triggered.connect(slot)
            if checked is not None: a.setCheckable(True); a.setChecked(checked)
            tb.addAction(a); return a
        if not o:
            m = self.cur_master()
            if m:
                label(f'Master page: {m["name"]}'); tb.addSeparator()
                label('Background'); add(ColorButton(m.get('bg'), lambda c: self.set_bg(c), 'Master page background'))
            else:
                p = self.page(); label(f'Page: {p["title"]}'); tb.addSeparator()
                label('Background'); add(ColorButton(self.page_bg(), lambda c: self.set_bg(c), 'Page background'))
                tb.addAction(self.a['pageprops']); tb.addAction(self.a['siteprops'])
            tb.addSeparator(); tb.addAction(self.a['grid']); tb.addAction(self.a['snap'])
            return
        types = {x['type'] for x in objs}
        label(TYPE_NAMES[o['type']] if len(objs) == 1 else f'{len(objs)} objects'); tb.addSeparator()
        textish = types & {'text', 'artistic', 'button', 'table', 'nav', 'form'}
        if textish and len(types) == 1 or (types <= {'text', 'artistic', 'button'}):
            fc = GroupedFontCombo(); fc.setCurrentFamily(o.get('font', SANS)); fc.setMaximumWidth(190)
            fc.familyChanged.connect(lambda fam: self.set_prop('font', fam)); add(fc)
            sz = QSpinBox(); sz.setRange(4, 400); sz.setValue(int(o.get('size', 16))); sz.setSuffix(' px'); sz.setToolTip('Font size')
            sz.editingFinished.connect(lambda: self.set_prop('size', sz.value())); add(sz)
            for k in ('bold', 'italic', 'underline'):
                a = self.a[k]; a.setChecked(bool(o.get(k))); tb.addAction(a)
            if types & {'text', 'artistic', 'button'}:
                tb.addSeparator()
                for k in ('aleft', 'acenter', 'aright', 'ajust'): tb.addAction(self.a[k])
            add(ColorButton(o.get('color'), lambda c: self.set_prop('color', c), 'Text colour'))
            tb.addSeparator()
        if types & {'shape', 'text', 'artistic', 'button', 'picture', 'panel'}:
            label('Fill'); add(ColorButton(o.get('fill'), lambda c: self.set_prop('fill', c), 'Fill colour', allow_none=True))
            from PySide6.QtWidgets import QToolButton as _FTB, QMenu as _FM
            fb = _FTB(); fb.setIcon(ticon(['fill-color', 'color-fill', 'format-fill-color'], '▣'))
            fb.setToolTip('Fill type — solid, gradient or none'); fb.setPopupMode(_FTB.InstantPopup)
            fm = _FM(fb)
            fm.addAction('Solid colour…', self.fill_solid)
            fm.addAction('Linear gradient…', lambda: self.gradient_dialog('linear'))
            fm.addAction('Radial (circular) gradient…', lambda: self.gradient_dialog('radial'))
            fm.addAction('Remove gradient', self.remove_gradient)
            fm.addSeparator()
            fm.addAction('Transparency gradient…', self.transparency_gradient_dialog)
            fm.addAction('Remove transparency gradient', self.remove_transparency_gradient)
            fm.addSeparator(); fm.addAction('No fill', self.fill_none)
            fb.setMenu(fm); add(fb)
        if types & {'shape', 'text', 'button', 'picture', 'line', 'panel'}:
            label('Line'); add(ColorButton(o.get('stroke'), lambda c: self.set_prop('stroke', c), 'Line colour'))
            lw = QSpinBox(); lw.setRange(0, 60); lw.setValue(int(o.get('strokeW', 0))); lw.setSuffix(' px'); lw.setToolTip('Line width')
            lw.editingFinished.connect(lambda: self.set_prop('strokeW', lw.value())); add(lw)
            dcb = QComboBox(); dcb.addItems(['Solid', 'Dashed', 'Dotted']); _dashes = ['solid', 'dashed', 'dotted']
            cur_d = o.get('dash', 'solid'); dcb.setCurrentIndex(_dashes.index(cur_d) if cur_d in _dashes else 0)
            dcb.setToolTip('Line / border style'); dcb.activated.connect(lambda i: self.set_prop('dash', _dashes[i])); add(dcb)
            tb.addSeparator()
        if types & set(self.FX_OBJ):
            btn(['tools-wizard', 'adjustlevels', 'image-adjust'], 'Filter effects — shadow, glow, reflection, feather & bevel…', self.effects_dialog, glyph='✦')
            tb.addSeparator()
        if objs:
            btn(['transform-move', 'transform-scale', 'object-rotate-right'], 'Transform — exact position, size & rotation…', self.transform_dialog, glyph='⤢')
            tb.addSeparator()
        if len(objs) == 1:
            t = o['type']
            if t == 'shape':
                cb = QComboBox()
                for k, lbl in QUICKSHAPES: cb.addItem(lbl, k)
                cur = o.get('shape', 'rect'); cb.setCurrentIndex(QS_KEYS.index(cur) if cur in QS_KEYS else 0)
                cb.setToolTip('QuickShape — morph this shape')
                cb.activated.connect(lambda i, cb=cb: self.set_prop('shape', cb.itemData(i))); add(cb)
            if t in ('shape', 'button', 'picture', 'text', 'panel'):
                rd = QSpinBox(); rd.setRange(0, 400); rd.setValue(int(o.get('radius', 0))); rd.setPrefix('Corners '); rd.setSuffix(' px')
                rd.editingFinished.connect(lambda: self.set_prop('radius', rd.value())); add(rd)
            if t == 'panel':
                pd = QSpinBox(); pd.setRange(0, 200); pd.setValue(int(o.get('pad', 16))); pd.setPrefix('Padding '); pd.setSuffix(' px')
                pd.setToolTip('Inner padding kept clear inside the panel'); pd.editingFinished.connect(lambda: self.set_prop('pad', pd.value())); add(pd)
                btn(['object-order-back'], 'Send panel to back (behind its contents)', lambda: self.order('back'), glyph='▭')
            if t == 'text':
                btn(['format-text-dropcap', 'format-text-direction-ltr'], 'Drop cap — large first letter',
                    lambda: self.set_prop('dropcap', not o.get('dropcap')), checked=bool(o.get('dropcap')), glyph='¶')
            if t == 'picture':
                btn(['insert-image', 'document-open'], 'Replace Picture…', lambda: self.pick_picture(o))
                cb = QComboBox(); cb.addItems(['Fill frame (crop)', 'Fit inside frame', 'Stretch'])
                cb.setCurrentIndex(['cover', 'contain', 'stretch'].index(o.get('fit', 'cover')))
                cb.activated.connect(lambda i: self.set_prop('fit', ['cover', 'contain', 'stretch'][i])); add(cb)
            if t == 'line':
                btn(['object-flip-vertical'], 'Flip line', lambda: self.set_prop('flip', not o.get('flip')), glyph='⇅')
                acb = QComboBox(); acb.addItems(['No arrows', 'Arrow at end', 'Arrow at start', 'Arrows both ends'])
                _arrows = ['none', 'end', 'start', 'both']; cur_a = o.get('arrow', 'none')
                acb.setCurrentIndex(_arrows.index(cur_a) if cur_a in _arrows else 0)
                acb.setToolTip('Arrowheads'); acb.activated.connect(lambda i: self.set_prop('arrow', _arrows[i])); add(acb)
            if t == 'nav':
                cb = QComboBox(); cb.addItems(['Pills', 'Underline', 'Tabs', 'Plain']); styles = ['pills', 'underline', 'tabs', 'plain']
                cb.setCurrentIndex(styles.index(o.get('style', 'pills'))); cb.activated.connect(lambda i: self.set_prop('style', styles[i])); add(cb)
                ob = QComboBox(); ob.addItems(['Horizontal', 'Vertical']); ob.setCurrentIndex(1 if o.get('orient') == 'v' else 0)
                ob.activated.connect(lambda i: self.set_prop('orient', 'v' if i else 'h')); add(ob)
                al = QComboBox(); al.addItems(['Left', 'Centre', 'Right']); als = ['left', 'center', 'right']
                al.setCurrentIndex(als.index(o.get('align', 'left'))); al.activated.connect(lambda i: self.set_prop('align', als[i])); add(al)
                label('Current page'); add(ColorButton(o.get('accent'), lambda c: self.set_prop('accent', c), 'Current page highlight'))
                add(ColorButton(o.get('accentInk'), lambda c: self.set_prop('accentInk', c), 'Current page text'))
                label('Bar'); add(ColorButton(o.get('fill'), lambda c: self.set_prop('fill', c), 'Bar background', allow_none=True))
            if t == 'table':
                btn(['document-edit'], 'Edit Table…', lambda: self.edit_object(o))
                label('Header'); add(ColorButton(o.get('head'), lambda c: self.set_prop('head', c), 'Header row colour'))
                label('Grid'); add(ColorButton(o.get('stroke'), lambda c: self.set_prop('stroke', c), 'Grid colour'))
            if t == 'form':
                btn(['document-edit'], 'Edit Form…', lambda: self.edit_object(o))
                label('Button'); add(ColorButton(o.get('accent'), lambda c: self.set_prop('accent', c), 'Button colour'))
            if t == 'search':
                btn(['system-search', 'edit-find'], 'Edit Search…', lambda: self.edit_object(o))
                label('Button'); add(ColorButton(o.get('accent'), lambda c: self.set_prop('accent', c), 'Button colour'))
            if t == 'youtube':
                btn(['document-edit'], 'Edit Video…', lambda: self.edit_object(o))
            if t == 'vimeo':
                btn(['document-edit'], 'Edit Video…', lambda: self.edit_object(o))
            if t == 'map':
                btn(['mark-location', 'document-edit'], 'Edit Location…', lambda: self.edit_object(o))
            if t == 'html':
                btn(['document-edit'], 'Edit HTML…', lambda: self.edit_object(o))
            if t == 'share':
                btn(['document-edit'], 'Choose Sites…', lambda: self.edit_object(o))
            if t == 'gallery':
                btn(['document-edit'], 'Edit Gallery…', lambda: self.edit_object(o))
            # Advanced ▸ HTML — a custom id, class, inline CSS and attributes carried into the published tag.
            adv = bool(o.get('htmlid') or o.get('htmlclass') or o.get('htmlcss') or o.get('htmlattrs'))
            btn(['text-css', 'text-x-css', 'tools-wizard'],
                'Advanced HTML — custom id, class, CSS and attributes…' + (' (set)' if adv else ''),
                lambda _=False, o=o: self.advanced_html_dialog(o), glyph='{ }')
            tb.addSeparator()
        tb.addAction(self.a['link'])
        tb.addSeparator()
        for k in ('front', 'back'): tb.addAction(self.a[k])
        tb.addAction(self.a['delete'])

    # ------------------------------------------------------------ Studio refresh
    def page_by_id(self, pid):
        return next((p for p in self.site['pages'] if p['id'] == pid), None)

    def show_site_structure(self):
        self.d_site.show(); self.d_site.raise_()

    def toggle_assets_pin(self, on):
        if on:
            self.d_assets.setFeatures(QDockWidget.NoDockWidgetFeatures)
            self.hint('Assets panel pinned open — it won’t move, float or close.')
        else:
            self.d_assets.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable | QDockWidget.DockWidgetClosable)
            self.hint('Assets panel unpinned.')

    def serif_stub(self, name):
        self.hint(f'{name} is part of the Serif suite and isn’t available in this clone.')
        QMessageBox.information(self, name,
                               f'{name} is part of the Serif suite (PhotoPlus / PhotoLab / Cutout Studio).\n\n'
                               'Those are separate Serif programs with no Linux equivalent, so this button '
                               'is here for parity with WebPlus but does not do anything.')

    def launch_imagepainter(self):
        self.edit_in_paint()

    def adjust_picture(self, key, func):
        """Apply a PhotoPlus-style adjustment to a picture's asset image, in place."""
        if not _HAS_PIL:
            QMessageBox.information(self, APP, 'In-app picture adjustments need the Pillow library '
                                   '(e.g. sudo pacman -S python-pillow). Or use Edit in PAINTcanvas.')
            return
        src = self.site.get('assets', {}).get(key)
        if not src or not src.startswith('data:image'): return
        try:
            qi = QImage(); qi.loadFromData(QByteArray.fromBase64(src.split(',', 1)[1].encode()))
            if qi.isNull(): return
            out = _pil2q(func(_q2pil(qi)))
            ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly)
            out.save(buf, 'PNG'); buf.close()
            self.commit()
            self.site['assets'][key] = 'data:image/png;base64,' + bytes(ba.toBase64()).decode()
            _PIX.pop(key, None); self.dirty = True; self.refresh(); self.hint('Picture adjusted.')
        except Exception as ex:
            QMessageBox.warning(self, APP, f'Could not adjust the picture:\n{ex}')

    def _pic_adjust_menu(self, menu, key):
        sub = menu.addMenu(ticon(['adjustlevels', 'image-adjust'], '◐'), 'Adjust Picture')
        for name, fn in PIC_ADJUST:
            if name is None: sub.addSeparator(); continue
            sub.addAction(name, lambda _=False, f=fn: self.adjust_picture(key, f))

    def _paint_exe(self):
        import shutil
        cmd = (self.settings.value('imagePainterCmd', '') or '').strip()
        if cmd and cmd.lower() != 'imagepainter':          # a custom editor set in Settings
            e = shutil.which(cmd) or (cmd if os.path.isabs(cmd) and os.path.exists(cmd) else None)
            if e: return e
        return shutil.which('paint') or os.path.expanduser('~/.local/bin/paint')

    def edit_in_paint(self, key=None):
        """Open an image in just a… PAINTcanvas. If `key` (or a selected picture) names a
        site asset, its picture is opened and re-imported when you save it there."""
        exe = self._paint_exe()
        if not os.path.exists(exe):
            if QMessageBox.question(self, 'Install PAINTcanvas',
                    'just a… PAINTcanvas isn’t installed yet.\n\nInstall it from the '
                    '“just a… CREATORsuite” launcher. Open the download page now?',
                    QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
                open_external('https://janszafranski.github.io/just-a-collection-of-apps/')
            return
        if key is None:
            o = next((o for o in self.sel_objs() if o.get('type') == 'picture' and o.get('src')), None)
            key = o['src'] if o else None
        if not key or key not in self.site.get('assets', {}):
            subprocess.Popen([exe], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.hint('Opened PAINTcanvas. Select a picture first to edit it directly.')
            return
        src = self.site['assets'][key]
        m = re.match(r'data:image/([a-z0-9+]+);base64,', src)
        ext = {'jpeg': 'jpg', 'svg+xml': 'svg'}.get(m.group(1), m.group(1)) if m else 'png'
        if ext not in ('png', 'jpg', 'jpeg'): ext = 'png'
        nm = self.site.get('assetnames', {}).get(key) or key
        base = re.sub(r'[^A-Za-z0-9._-]+', '-', os.path.splitext(nm)[0]).strip('-') or key[:8]
        path = os.path.join(_just_dir('pics'), f'{base}.{ext}')
        try:
            with open(path, 'wb') as fh: fh.write(base64.b64decode(src.split(',', 1)[1]))
        except Exception as ex:
            QMessageBox.warning(self, APP, f'Could not export the picture:\n{ex}'); return
        subprocess.Popen([exe, path], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.hint(f'Editing “{base}” in PAINTcanvas — save there (Ctrl+S) and it updates here.')
        self._watch_paint_edit(key, path)

    def _watch_paint_edit(self, key, path):
        if not hasattr(self, '_paint_watcher'):
            self._paint_watcher = QFileSystemWatcher(self); self._paint_watch = {}
            self._paint_watcher.fileChanged.connect(self._on_paint_saved)
        self._paint_watch[path] = key
        if path not in self._paint_watcher.files():
            self._paint_watcher.addPath(path)

    def _on_paint_saved(self, path):
        # editors replace the file on save, which drops the watch — re-arm, then re-import
        QTimer.singleShot(400, lambda: self._reimport_paint(path))

    def _reimport_paint(self, path):
        key = getattr(self, '_paint_watch', {}).get(path)
        if not key or not os.path.exists(path): return
        if path not in self._paint_watcher.files():
            self._paint_watcher.addPath(path)
        try:
            with open(path, 'rb') as fh: data = fh.read()
        except OSError:
            return
        ext = os.path.splitext(path)[1].lstrip('.').lower()
        mime = 'jpeg' if ext in ('jpg', 'jpeg') else (ext or 'png')
        self.site['assets'][key] = f'data:image/{mime};base64,' + base64.b64encode(data).decode()
        _PIX.pop(key, None); self.dirty = True
        self.refresh(); self.hint('Picture updated from PAINTcanvas.')

    def cutout_studio(self, o=None):
        """Open the in-app Cutout Studio on the selected picture; store the transparent
        result as a NEW asset and point the picture at it (same mechanism as an imported
        picture). Unlike Edit-in-PAINTcanvas this stays entirely inside WEBcreator."""
        if o is None:
            o = next((o for o in self.sel_objs() if o.get('type') == 'picture' and o.get('src')), None)
        if not o or o.get('type') != 'picture':
            self.hint('Select a picture first to cut out its background.'); return
        pm = pixmap_for(self.site, o.get('src'))
        if not pm or pm.isNull():
            self.hint('That picture has no image to cut out yet.'); return
        try:
            import numpy  # Cutout Studio needs NumPy for the flood/feather maths
        except ImportError:
            QMessageBox.information(self, APP, 'Cutout Studio needs the NumPy library '
                                   '(e.g. sudo pacman -S python-numpy). Or use Cutout in PAINTcanvas.')
            return
        dlg = CutoutStudio(self, pm.toImage())
        if not dlg.exec() or dlg.result_rgba is None: return
        qi = rgba_to_qimage(dlg.result_rgba)               # transparent-background RGBA
        ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); qi.save(buf, 'PNG'); buf.close()
        uri = 'data:image/png;base64,' + base64.b64encode(bytes(ba)).decode()
        self.commit()
        o['src'] = add_asset(self.site, uri)               # new key in the document image store
        o['fit'] = 'contain'                               # show the whole cut-out, not a cropped fill
        self.site.setdefault('assetnames', {})[o['src']] = 'Cutout'
        self.dirty = True; self.refresh()
        self.hint('Background removed. The cut-out picture replaces the original in this frame.')

    def export_picture(self):
        """Export the current page (or just the current selection) as a raster image:
        PNG / JPEG / TIFF / BMP / WebP. Size is chosen by scale %, DPI, or an explicit pixel
        width (height follows the aspect). Optional supersampling renders at 2× then smooth-
        scales down for crisp edges; PNG/WebP can keep a transparent background. A live preview
        updates as the options change. Uses render_page_to_image (the shared paint_obj path)."""
        page = self.page()
        Wpx = self.site['width']; Hpx = self.page_h()
        # Selection bounding box (page coords) if anything on the page is selected.
        sel = [o for o in self.sel_objs()] if not self.edit_master else []
        sel_rect = None
        if sel:
            x0 = min(o['x'] for o in sel); y0 = min(o['y'] for o in sel)
            x1 = max(o['x'] + o['w'] for o in sel); y1 = max(o['y'] + o['h'] for o in sel)
            sel_rect = QRectF(x0, y0, max(1, x1 - x0), max(1, y1 - y0))

        dlg = QDialog(self); dlg.setWindowTitle('Export As Picture'); dlg.setModal(True)
        root = QHBoxLayout(dlg)
        form = QFormLayout(); left = QVBoxLayout(); left.addLayout(form); root.addLayout(left, 1)

        area = QComboBox(); area.addItem('Whole page', 'page')
        if sel_rect is not None: area.addItem(f'Current selection ({len(sel)} object(s))', 'sel')
        form.addRow('Area:', area)

        fmt = QComboBox()
        for lbl, ext in [('PNG', 'png'), ('JPEG', 'jpg'), ('TIFF', 'tif'), ('BMP', 'bmp'), ('WebP', 'webp')]:
            fmt.addItem(lbl, ext)
        form.addRow('Format:', fmt)

        # Sizing: pick the method, then the value for that method.
        method = QComboBox()
        method.addItem('Scale %', 'scale'); method.addItem('DPI', 'dpi'); method.addItem('Width (pixels)', 'px')
        form.addRow('Size by:', method)
        scale = QSpinBox(); scale.setRange(5, 800); scale.setSuffix(' %'); scale.setValue(100)
        dpi = QSpinBox(); dpi.setRange(18, 1200); dpi.setSuffix(' dpi'); dpi.setValue(96)
        pxw = QSpinBox(); pxw.setRange(16, 20000); pxw.setSuffix(' px'); pxw.setValue(int(Wpx))
        form.addRow('Scale:', scale); form.addRow('Resolution:', dpi); form.addRow('Pixel width:', pxw)

        quality = QSlider(Qt.Horizontal); quality.setRange(0, 100); quality.setValue(90)
        qlbl = QLabel('90')
        quality.valueChanged.connect(lambda v: qlbl.setText(str(v)))
        qrow = QHBoxLayout(); qrow.addWidget(quality); qrow.addWidget(qlbl)
        qwrap = QWidget(); qwrap.setLayout(qrow); form.addRow('Quality:', qwrap)

        transp = QCheckBox('32-bit transparent background'); form.addRow('', transp)
        ssample = QCheckBox('Supersample (render 2× then downscale)'); ssample.setChecked(True); form.addRow('', ssample)
        dim = QLabel(''); dim.setStyleSheet('color:palette(placeholder-text)'); form.addRow('Output:', dim)

        prev = QLabel(); prev.setFixedSize(220, 260); prev.setAlignment(Qt.AlignCenter)
        prev.setStyleSheet('border:1px solid palette(mid); background:palette(base)')
        pv = QVBoxLayout(); pv.addWidget(QLabel('Preview')); pv.addWidget(prev); pv.addStretch(1); root.addLayout(pv)

        def src():
            return sel_rect if (area.currentData() == 'sel' and sel_rect is not None) else QRectF(0, 0, Wpx, Hpx)

        def out_size():
            r = src(); sw, sh = r.width(), r.height()
            m = method.currentData()
            if m == 'scale': f = scale.value() / 100.0; ow = sw * f
            elif m == 'dpi': f = dpi.value() / 96.0; ow = sw * f
            else: ow = pxw.value()
            ow = max(1, int(round(ow))); oh = max(1, int(round(ow * sh / max(1e-6, sw))))
            return ow, oh

        def can_alpha():
            return fmt.currentData() in ('png', 'webp')

        def refresh(*_):
            scale.setVisible(method.currentData() == 'scale'); form.labelForField(scale).setVisible(method.currentData() == 'scale')
            dpi.setVisible(method.currentData() == 'dpi'); form.labelForField(dpi).setVisible(method.currentData() == 'dpi')
            pxw.setVisible(method.currentData() == 'px'); form.labelForField(pxw).setVisible(method.currentData() == 'px')
            lossy = fmt.currentData() in ('jpg', 'webp')
            qwrap.setVisible(lossy); form.labelForField(qwrap).setVisible(lossy)
            transp.setEnabled(can_alpha())
            if not can_alpha(): transp.setChecked(False)
            ow, oh = out_size(); dim.setText(f'{ow} × {oh} px')
            # live preview: render a small thumbnail at the source aspect, then letterbox into the panel
            r = src(); pw = 200; ph = max(1, int(round(pw * r.height() / max(1e-6, r.width()))))
            img = render_page_to_image(self.site, page, pw, ph, src_rect=r,
                                       transparent=transp.isChecked() and can_alpha(), supersample=False)
            prev.setPixmap(QPixmap.fromImage(img).scaled(prev.width(), prev.height(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

        for wdg in (area, fmt, method): wdg.currentIndexChanged.connect(refresh)
        for sp in (scale, dpi, pxw): sp.valueChanged.connect(refresh)
        transp.toggled.connect(refresh)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText('Export')
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); left.addWidget(bb)
        refresh()
        if dlg.exec() != QDialog.Accepted: return

        ext = fmt.currentData()
        base = os.path.splitext(self.path or self.site.get('name') or 'website')[0]
        start = os.path.join(_just_dir('pics'), f'{os.path.basename(base)}.{ext}')
        filt = {'png': 'PNG image (*.png)', 'jpg': 'JPEG image (*.jpg *.jpeg)', 'tif': 'TIFF image (*.tif *.tiff)',
                'bmp': 'BMP image (*.bmp)', 'webp': 'WebP image (*.webp)'}[ext]
        path, _ = QFileDialog.getSaveFileName(self, 'Export As Picture', start, filt)
        if not path: return
        if not path.lower().endswith('.' + ext) and not (ext == 'jpg' and path.lower().endswith('.jpeg')):
            path += '.' + ext
        ow, oh = out_size()
        img = render_page_to_image(self.site, page, ow, oh, src_rect=src(),
                                   transparent=transp.isChecked() and can_alpha(), supersample=ssample.isChecked())
        qual = quality.value() if ext in ('jpg', 'webp') else -1
        qfmt = {'png': 'PNG', 'jpg': 'JPEG', 'tif': 'TIFF', 'bmp': 'BMP', 'webp': 'WEBP'}[ext]
        ok = img.save(path, qfmt, qual)
        if ok: self.hint(f'Exported {ow}×{oh} {qfmt} to {os.path.basename(path)}')
        else: QMessageBox.warning(self, APP, "Couldn't save that image.")

    def refresh_site_tab(self):
        self.site_name_label.setText(f'<b>{H.escape(self.site["name"])}</b> &nbsp;·&nbsp; {self.site["width"]} px wide')
        self.tree.clear(); cur = None
        # A page's level is its depth in the site, to any depth: a site imported
        # from WebPlus is commonly four deep, and showing it two deep would put
        # 168 of Woldingham Panto's 208 pages in one flat list.
        stack = []
        for p in self.site['pages']:
            it = QTreeWidgetItem([p['title'] + ('' if p.get('nav', True) else '  (not in navigation)')])
            it.setToolTip(0, f"{p['file']} · master: {self.master_of(p)['name']}")
            it.setIcon(0, ticon(['text-html', 'document-new'], ''))
            it.setData(0, Qt.UserRole, p['id'])
            lvl = min(int(p.get('level') or 0), len(stack))
            del stack[lvl:]
            if stack: stack[-1].addChild(it)
            else: self.tree.addTopLevelItem(it)
            stack.append(it)
            if p['id'] == self.cur_page and not self.edit_master: cur = it
        self.tree.expandAll()
        if cur: self.tree.setCurrentItem(cur)
        self.mlist.clear()
        for m in self.site['masters']:
            n = sum(1 for p in self.site['pages'] if p['master'] == m['id'])
            it = QListWidgetItem(ticon(['document-multiple', 'edit-copy'], ''), f"{m['name']}  ({n} page{'s' if n != 1 else ''})")
            it.setData(Qt.UserRole, m['id']); self.mlist.addItem(it)
            if m['id'] == self.edit_master: self.mlist.setCurrentItem(it)

    def refresh_palette(self):
        while self.pal_grid.count():
            w = self.pal_grid.takeAt(0).widget()
            if w: w.deleteLater()
        for i, c in enumerate(self.site.get('palette', [])):
            b = QToolButton(); b.setIcon(swatch_icon(c, 28)); b.setIconSize(QSize(28, 28)); b.setToolTip(c); b.setAutoRaise(True)
            b.clicked.connect(lambda _=False, c=c: self.apply_swatch(c)); self.pal_grid.addWidget(b, i // 7, i % 7)

    def refresh_props(self):
        self._updating = True
        objs = self.sel_objs(); o = objs[0] if objs else None
        for w in list(self.tf.values()) + [self.ln_w, self.ln_style, self.ln_rad, self.op_spin, self.op_slider]: w.setEnabled(bool(o))
        if o:
            for k, sp in self.tf.items(): sp.setValue(o.get(k, 0))
            self.ln_w.setValue(o.get('strokeW', 0)); self.ln_style.setCurrentText(o.get('dash', 'solid')); self.ln_rad.setValue(int(o.get('radius', 0)))
            v = round((1 - o.get('opacity', 1)) * 100); self.op_spin.setValue(v); self.op_slider.setValue(v)
            self.anchor_cb.setChecked(o.get('anchor') == 'bottom')
        self.anchor_cb.setVisible(bool(self.edit_master)); self.anchor_cb.setEnabled(bool(o))
        self._updating = False

    def refresh_layers(self):
        self.layers.blockSignals(True); self.layers.clear()
        for o in reversed(self.layer()):
            snippet = re.sub('<[^>]+>', ' ', o.get('html', '')).strip()
            snippet = re.sub(r'\s+', ' ', H.unescape(snippet))[:28]
            name = TYPE_NAMES[o['type']] + (f' — “{snippet}”' if snippet else '')
            flags = (' 🔒' if o.get('locked') else '') + (' (hidden)' if o.get('hidden') else '')
            it = QListWidgetItem(name + flags); it.setData(Qt.UserRole, o['id'])
            if o.get('hidden'): it.setForeground(self.palette().color(QPalette.PlaceholderText))
            self.layers.addItem(it)
            if o['id'] in self.sel: it.setSelected(True)
        if not self.edit_master:
            m = self.master_of(self.page())
            if m['objects']:
                sep = QListWidgetItem(f'Shown from master page “{m["name"]}” (edit the master to change)'); sep.setFlags(Qt.NoItemFlags)
                f = sep.font(); f.setItalic(True); sep.setFont(f); self.layers.addItem(sep)
                for o in reversed(m['objects']):
                    it = QListWidgetItem('    🔒 ' + TYPE_NAMES[o['type']]); it.setFlags(Qt.NoItemFlags)
                    it.setForeground(self.palette().color(QPalette.PlaceholderText)); self.layers.addItem(it)
        self.layers.blockSignals(False)

    def layers_selected(self):
        ids = [it.data(Qt.UserRole) for it in self.layers.selectedItems() if it.data(Qt.UserRole)]
        self.select(ids, from_layers=True)

    # ------------------------------------------------------------ selection & tools
    def select(self, ids, from_layers=False):
        self.sel = ids
        self.view.viewport().update()
        if from_layers:
            self.build_ctx(); self.refresh_props(); self.update_hint(); self.update_rulers()
            for k in ('cut', 'copy', 'dup', 'delete', 'front', 'fwd', 'back1', 'back', 'link', 'lock'): self.a[k].setEnabled(bool(ids))
        else:
            self.schedule_ui()

    def set_tool(self, tid):
        if self.editor: self.finish_edit()
        self.tool = tid; self.tool_actions[tid].setChecked(True)
        self.view.viewport().setCursor({'pointer': Qt.ArrowCursor, 'hand': Qt.OpenHandCursor, 'zoom': Qt.PointingHandCursor}.get(tid, Qt.CrossCursor))
        if tid in ('artistic', 'text') and getattr(self, 'd_fonts', None):
            self.d_fonts.show(); self.d_fonts.raise_()   # bring the Fonts panel forward when a text tool is picked
        self.update_hint()

    def select_all(self):
        if self.editor:
            c = self.editor.textCursor(); c.select(QTextCursor.Document); self.editor.setTextCursor(c); return
        self.select([o['id'] for o in self.layer() if not o.get('hidden')])

    # ------------------------------------------------------------ creating objects
    def create_object(self, tool, a, b, r_, shift):
        small = r_.width() < 6 and r_.height() < 6
        kind = {'rect': 'shape', 'ellipse': 'shape'}.get(tool, tool)
        if kind == 'line':
            if small: return
            w, h = abs(b.x() - a.x()), abs(b.y() - a.y())
            if shift:
                if w > h * 2: h = 0
                elif h > w * 2: w = 0
            o = mk('line', min(a.x(), b.x()), min(a.y(), b.y()), max(2, w), max(2, h), flip=(b.x() - a.x()) * (b.y() - a.y()) < 0)
            if h == 0: o['y'] = a.y() - 1
            if w == 0: o['x'] = a.x() - 1
        else:
            o = mk(kind, 0, 0)
            if kind == 'shape': o['shape'] = 'ellipse' if tool == 'ellipse' else 'rect'
            if small:
                o['x'], o['y'] = a.x(), a.y()
            else:
                o['x'], o['y'], o['w'], o['h'] = r_.x(), r_.y(), r_.width(), r_.height()
                if kind == 'artistic': o['size'] = max(6, round(r_.height() * .8))
        snap = self.view.snap
        o['x'], o['y'] = snap(o['x']), snap(o['y'])
        self.add_object(o)
        self.set_tool('pointer')
        if kind == 'panel': self.order('back')   # a container sits behind the objects you drop on it
        if kind in ('text', 'artistic', 'button'): self.start_edit(o, select_all=True)
        elif kind == 'picture': self.pick_picture(o)
        elif kind == 'lightbox': self.lightbox_dialog(o)
        elif kind == 'gallery': self.gallery_dialog(o)
        elif kind == 'slider': self.slider_dialog(o)
        elif kind == 'paypal': self.paypal_dialog(o)

    def insert_quickshape(self, key):
        c = self.view.mapToScene(self.view.viewport().rect().center())
        o = mk('shape', 0, 0); o['shape'] = key
        o['x'] = self.view.snap(max(0, c.x() - o['w'] / 2)); o['y'] = self.view.snap(max(0, c.y() - o['h'] / 2))
        self.add_object(o); self.set_tool('pointer')

    def insert_default(self, tool):
        c = self.view.mapToScene(self.view.viewport().rect().center())
        kind = {'rect': 'shape', 'ellipse': 'shape'}.get(tool, tool)
        o = mk(kind, 0, 0)
        if tool == 'ellipse': o['shape'] = 'ellipse'
        o['x'] = self.view.snap(max(0, c.x() - o['w'] / 2)); o['y'] = self.view.snap(max(0, c.y() - o['h'] / 2))
        self.add_object(o)
        if kind == 'panel': self.order('back')   # a container sits behind the objects you drop on it
        if kind == 'picture': self.pick_picture(o)
        elif kind == 'lightbox': self.lightbox_dialog(o)
        elif kind == 'gallery': self.gallery_dialog(o)
        elif kind == 'search': self.search_dialog(o)
        elif kind == 'youtube': self.youtube_dialog(o)
        elif kind == 'vimeo': self.vimeo_dialog(o)
        elif kind == 'audio': self.audio_dialog(o)
        elif kind == 'map': self.map_dialog(o)
        elif kind == 'slider': self.slider_dialog(o)
        elif kind == 'paypal': self.paypal_dialog(o)
        elif kind == 'rotator': self.rotator_dialog(o)
        elif kind == 'accordion': self.accordion_dialog(o)
        elif kind == 'skills': self.skills_dialog(o)
        elif kind == 'imgzoom': self.imgzoom_dialog(o)
        elif kind == 'spin360': self.spin360_dialog(o)
        elif kind == 'bgvideo': self.bgvideo_dialog(o)
        elif kind == 'popupform': self.popupform_dialog(o)
        elif kind == 'backtotop': self.backtotop_dialog(o)
        elif kind == 'pageflip': self.pageflip_dialog(o)
        elif kind == 'beforeafter': self.beforeafter_dialog(o)
        elif kind == 'lbgallery': self.lbgallery_dialog(o)
        elif kind == 'tabs': self.tabs_dialog(o)
        elif kind == 'ticker': self.ticker_dialog(o)
        elif kind == 'videoplayer': self.videoplayer_dialog(o)
        elif kind == 'portfolio': self.portfolio_dialog(o)
        elif kind == 'hitcounter': self.hitcounter_dialog(o)

    def launch_app(self, cmd, label):
        """Launch a sibling 'just a...' app, or explain how to install it."""
        import shutil
        exe = shutil.which(cmd) or os.path.expanduser('~/.local/bin/' + cmd)
        if os.path.exists(exe):
            try:
                subprocess.Popen([exe], start_new_session=True,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except Exception:
                pass
        QMessageBox.information(self, APP, f'“just a… {label}” isn’t installed yet.\n\n'
                               'Install it from the “just a… CREATORsuite” launcher.')

    def open_manual(self):
        """Open the full User Guide in an in-app window."""
        _p = MANUAL_GUIDE
        if os.path.isfile(_p):
            try:
                from PySide6.QtWebEngineWidgets import QWebEngineView
                from PySide6.QtWidgets import QDialog, QVBoxLayout
                from PySide6.QtCore import QUrl as _U, Qt as _Qt
                _dlg = QDialog(self); _dlg.setWindowTitle('just a... WEBcreator — User Guide'); _dlg.setWindowFlag(_Qt.Window, True); _dlg.resize(920, 840)
                _lay = QVBoxLayout(_dlg); _lay.setContentsMargins(0, 0, 0, 0)
                if _p.lower().endswith(".pdf"):
                    from PySide6.QtPdf import QPdfDocument
                    from PySide6.QtPdfWidgets import QPdfView
                    _pd = QPdfDocument(_dlg); _pd.load(_p)
                    _v = QPdfView(_dlg); _v.setDocument(_pd)
                    _v.setPageMode(QPdfView.PageMode.MultiPage); _v.setZoomMode(QPdfView.ZoomMode.FitToWidth)
                    self._doc_wins = getattr(self, "_doc_wins", []) + [_pd]
                else:
                    _v = QWebEngineView(_dlg); _v.load(_U.fromLocalFile(os.path.abspath(_p)))
                _lay.addWidget(_v)
                _dlg.show(); self._doc_wins = getattr(self, "_doc_wins", []) + [_dlg]; return
            except Exception:
                pass
        import shutil as _sh, subprocess as _sp
        _t = _p if os.path.isfile(_p) else "https://janszafranski.github.io/just-a-collection-of-apps/"
        _op = _sh.which("xdg-open")
        if _op:
            try:
                _sp.Popen([_op, _t], start_new_session=True, stdout=_sp.DEVNULL, stderr=_sp.DEVNULL); return
            except Exception:
                pass
        from PySide6.QtGui import QDesktopServices as _QDS
        from PySide6.QtCore import QUrl as _U2
        _QDS.openUrl(_U2.fromLocalFile(_t) if os.path.isfile(_t) else _U2(_t))

    def open_quickstart(self):
        """Open the Quick Start Guide in an in-app window."""
        _p = QUICKSTART_GUIDE
        if os.path.isfile(_p):
            try:
                from PySide6.QtWebEngineWidgets import QWebEngineView
                from PySide6.QtWidgets import QDialog, QVBoxLayout
                from PySide6.QtCore import QUrl as _U, Qt as _Qt
                _dlg = QDialog(self); _dlg.setWindowTitle('just a... WEBcreator — Quick Start'); _dlg.setWindowFlag(_Qt.Window, True); _dlg.resize(920, 840)
                _lay = QVBoxLayout(_dlg); _lay.setContentsMargins(0, 0, 0, 0)
                if _p.lower().endswith(".pdf"):
                    from PySide6.QtPdf import QPdfDocument
                    from PySide6.QtPdfWidgets import QPdfView
                    _pd = QPdfDocument(_dlg); _pd.load(_p)
                    _v = QPdfView(_dlg); _v.setDocument(_pd)
                    _v.setPageMode(QPdfView.PageMode.MultiPage); _v.setZoomMode(QPdfView.ZoomMode.FitToWidth)
                    self._doc_wins = getattr(self, "_doc_wins", []) + [_pd]
                else:
                    _v = QWebEngineView(_dlg); _v.load(_U.fromLocalFile(os.path.abspath(_p)))
                _lay.addWidget(_v)
                _dlg.show(); self._doc_wins = getattr(self, "_doc_wins", []) + [_dlg]; return
            except Exception:
                pass
        import shutil as _sh, subprocess as _sp
        _t = _p if os.path.isfile(_p) else "https://janszafranski.github.io/just-a-collection-of-apps/"
        _op = _sh.which("xdg-open")
        if _op:
            try:
                _sp.Popen([_op, _t], start_new_session=True, stdout=_sp.DEVNULL, stderr=_sp.DEVNULL); return
            except Exception:
                pass
        from PySide6.QtGui import QDesktopServices as _QDS
        from PySide6.QtCore import QUrl as _U2
        _QDS.openUrl(_U2.fromLocalFile(_t) if os.path.isfile(_t) else _U2(_t))

    def insert_coffee_button(self):
        """Toolbar one-click: drop a 'Buy me a coffee' button, coloured to match the
        site palette and linked to the user's page. The link is asked for once and
        remembered (in settings) so it works across sites too."""
        from PySide6.QtWidgets import QInputDialog
        url = (self.settings.value('bmcUrl', '') or '').strip()
        if not url:
            txt, ok = QInputDialog.getText(self, 'Buy Me a Coffee',
                'Your Buy Me a Coffee page — paste the link or just your username\n'
                '(e.g. https://buymeacoffee.com/IryQXWM5Id  or  IryQXWM5Id):')
            if not ok or not txt.strip(): return
            url = txt.strip()
        if not url.lower().startswith('http'):
            url = 'https://buymeacoffee.com/' + url.strip().strip('/').split('/')[-1]
        self.settings.setValue('bmcUrl', url)
        accent = self.palette_accent()
        c = self.view.mapToScene(self.view.viewport().rect().center())
        o = mk('button', 0, 0, w=200, h=44)
        o.update(html='<p>☕ Buy me a coffee</p>', font='Arial', size=14, bold=True,
                 align='center', radius=6, fill=accent, color=self.ink_for(accent),
                 link={'type': 'url', 'target': url})
        o['x'] = self.view.snap(max(0, c.x() - o['w'] / 2)); o['y'] = self.view.snap(max(0, c.y() - o['h'] / 2))
        self.add_object(o)
        self.hint(f'Added a Buy Me a Coffee button → {url}. Drag it where you like; the link is saved for next time.')

    def insert_contact(self, field):
        """Drop a text frame showing a contact detail from Site Properties.
        Email becomes a clickable mailto: link; website a clickable link."""
        c = self.site.get('contact', {})
        if not any(c.values()):
            QMessageBox.information(self, APP, 'No contact details yet.\n\nAdd them first in '
                                    'Help ▸ Settings (the “Contact details” fields).')
            return
        def esc_(s): return H.escape(s or '')
        rows = []
        if field == 'all':
            if c.get('name'): rows.append(f'<p><b>{esc_(c["name"])}</b></p>')
            if c.get('email'): rows.append(f'<p><a href="mailto:{esc_(c["email"])}">{esc_(c["email"])}</a></p>')
            if c.get('phone'): rows.append(f'<p>{esc_(c["phone"])}</p>')
            if c.get('address'): rows.append(f'<p>{esc_(c["address"])}</p>')
            if c.get('website'):
                u = c['website']; u = u if u.startswith('http') else 'https://' + u
                rows.append(f'<p><a href="{esc_(u)}">{esc_(c["website"])}</a></p>')
        else:
            v = c.get(field, '')
            if not v:
                QMessageBox.information(self, APP, f'The “{field}” field is empty in Settings (Help ▸ Settings).'); return
            if field == 'email': rows.append(f'<p><a href="mailto:{esc_(v)}">{esc_(v)}</a></p>')
            elif field == 'website':
                u = v if v.startswith('http') else 'https://' + v
                rows.append(f'<p><a href="{esc_(u)}">{esc_(v)}</a></p>')
            else: rows.append(f'<p>{esc_(v)}</p>')
        html = '\n'.join(rows)
        cc = self.view.mapToScene(self.view.viewport().rect().center())
        o = mk('text', 0, 0, 300, 40 + 22 * max(0, len(rows) - 1), html=html)
        o['x'] = self.view.snap(max(0, cc.x() - o['w'] / 2)); o['y'] = self.view.snap(max(0, cc.y() - o['h'] / 2))
        self.add_object(o)

    def insert_bullet_list(self):
        """Drop a text frame that already contains a bulleted list, ready to type over."""
        c = self.view.mapToScene(self.view.viewport().rect().center())
        html = '<ul><li>First item</li><li>Second item</li><li>Third item</li></ul>'
        o = mk('text', 0, 0, 340, 120, html=html)
        o['x'] = self.view.snap(max(0, c.x() - o['w'] / 2)); o['y'] = self.view.snap(max(0, c.y() - o['h'] / 2))
        self.add_object(o); self.start_edit(o, select_all=True)
        self.hint('Bulleted list added — type over the items; press Enter for another bullet.')

    def insert_blank_button(self):
        """Drop a ready-made button at the centre of the page, then let the user label it."""
        accent = self.palette_accent()
        c = self.view.mapToScene(self.view.viewport().rect().center())
        o = mk('button', 0, 0, w=160, h=44)
        o.update(html='<p>Button</p>', font='Arial', size=14, bold=True, align='center',
                 radius=6, fill=accent, color=self.ink_for(accent))
        o['x'] = self.view.snap(max(0, c.x() - o['w'] / 2)); o['y'] = self.view.snap(max(0, c.y() - o['h'] / 2))
        self.add_object(o); self.start_edit(o, select_all=True)
        self.hint('Button added — type its label, then use the Hyperlink tool (or Ctrl+K) to point it somewhere.')

    def css_dialog(self):
        """Edit site-wide custom CSS. It is written into style.css on preview/publish,
        so it styles every page. Handy for things the panels don't expose (letter-spacing,
        hover effects, media queries…)."""
        dlg = QDialog(self); dlg.setWindowTitle('Custom CSS'); dlg.resize(640, 480)
        v = QVBoxLayout(dlg)
        lbl = QLabel('CSS you add here is included on <b>every page</b> when you preview or publish.<br>'
                     'Target objects with ordinary selectors — e.g. <code>.obj-text { letter-spacing:.3px }</code> '
                     'or <code>.obj-button:hover { opacity:.85 }</code>.')
        lbl.setTextFormat(Qt.RichText); lbl.setWordWrap(True); v.addWidget(lbl)
        ed = QPlainTextEdit(); ed.setPlainText(self.site.get('css', ''))
        f = ed.font(); f.setFamily('monospace'); f.setStyleHint(QFont.Monospace); ed.setFont(f)
        ed.setPlaceholderText('/* Your CSS, e.g. */\nbody { scroll-behavior: smooth; }\n.obj-text a:hover { text-decoration: underline; }')
        v.addWidget(ed, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); v.addWidget(bb)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
        if not dlg.exec(): return
        new = ed.toPlainText()
        if new != self.site.get('css', ''):
            self.commit(); self.site['css'] = new; self.dirty = True
        self.hint('Custom CSS saved — it appears when you preview (F12) or publish.')

    def add_object(self, o):
        self.commit(); self.layer().append(o); self.sel = [o['id']]; self.refresh()

    # ------------------------------------------------------------ editing objects
    def edit_object(self, o):
        if not o or o.get('locked'): return
        t = o['type']
        if t in ('text', 'artistic', 'button'): self.start_edit(o)
        elif t == 'picture': self.pick_picture(o)
        elif t == 'lightbox': self.lightbox_dialog(o)
        elif t == 'table': self.table_dialog(o)
        elif t == 'html': self.html_dialog(o)
        elif t == 'form': self.form_dialog(o)
        elif t == 'search': self.search_dialog(o)
        elif t == 'youtube': self.youtube_dialog(o)
        elif t == 'vimeo': self.vimeo_dialog(o)
        elif t == 'audio': self.audio_dialog(o)
        elif t == 'map': self.map_dialog(o)
        elif t == 'gallery': self.gallery_dialog(o)
        elif t == 'share': self.share_dialog(o)
        elif t == 'nav': self.nav_dialog(o)
        elif t == 'newsfeed': self.newsfeed_dialog(o)
        elif t == 'slider': self.slider_dialog(o)
        elif t == 'paypal': self.paypal_dialog(o)
        elif t == 'rotator': self.rotator_dialog(o)
        elif t == 'accordion': self.accordion_dialog(o)
        elif t == 'skills': self.skills_dialog(o)
        elif t == 'imgzoom': self.imgzoom_dialog(o)
        elif t == 'spin360': self.spin360_dialog(o)
        elif t == 'bgvideo': self.bgvideo_dialog(o)
        elif t == 'popupform': self.popupform_dialog(o)
        elif t == 'backtotop': self.backtotop_dialog(o)
        elif t == 'pageflip': self.pageflip_dialog(o)
        elif t == 'beforeafter': self.beforeafter_dialog(o)
        elif t == 'lbgallery': self.lbgallery_dialog(o)
        elif t == 'tabs': self.tabs_dialog(o)
        elif t == 'ticker': self.ticker_dialog(o)
        elif t == 'videoplayer': self.videoplayer_dialog(o)
        elif t == 'portfolio': self.portfolio_dialog(o)
        elif t == 'hitcounter': self.hitcounter_dialog(o)

    def start_edit(self, o, select_all=False):
        it = self.items.get(o['id'])
        if not it: return
        self.select([o['id']])
        self.edit_snap = self.snapshot(); self.edit_id = o['id']
        ed = TextEditor(it, self); doc = make_doc(o); ed._doc = doc; ed.setDocument(doc)
        ed.setDefaultTextColor(QColor(o.get('color', '#000')))
        pad = o.get('pad', 8) if o['type'] == 'text' else 0
        ed.setTextWidth(max(10, o['w'] - 2 * pad))
        ed.setPos(pad, (o['h'] - doc.size().height()) / 2 if o['type'] == 'button' else pad)
        ed.setTextInteractionFlags(Qt.TextEditorInteraction)
        it.editing = True; it.update(); self.editor = ed
        self.set_sw_mode('text')   # so the Colour mixer / swatches land on the text you're editing
        ed.setFocus()
        c = ed.textCursor()
        if select_all: c.select(QTextCursor.Document)
        else: c.movePosition(QTextCursor.End)
        ed.setTextCursor(c)
        self.view.viewport().update()
        self.hint('Typing. Click outside the text or press Esc to finish.')

    def finish_edit(self):
        ed = self.editor
        if not ed: return
        self.editor = None
        o = self.find(self.edit_id); it = self.items.get(self.edit_id)
        html = ed.document().toHtml()
        m = re.search(r'<body[^>]*>(.*)</body>', html, re.S)
        frag = m.group(1).strip() if m else html
        if o and frag != o.get('html'):
            plain = ed.document().toPlainText().strip()
            self.push_undo(self.edit_snap)
            if not plain and o['type'] in ('text', 'artistic'):
                self.layer().remove(o); self.sel = []
            else:
                o['html'] = frag
                if o['type'] == 'artistic':
                    o['w'] = max(o['w'], math.ceil(ed.document().idealWidth()) + 4)
            self.dirty = True
        if it: it.editing = False
        try: ed.setParentItem(None); self.view.scene().removeItem(ed)
        except RuntimeError: pass
        self.refresh()

    def text_style(self, key):
        if self.editor:
            c = self.editor.textCursor(); fmt = QTextCharFormat(); cur = c.charFormat()
            if key == 'bold': fmt.setFontWeight(QFont.Normal if cur.fontWeight() > QFont.Normal else QFont.Bold)
            elif key == 'italic': fmt.setFontItalic(not cur.fontItalic())
            else: fmt.setFontUnderline(not cur.fontUnderline())
            c.mergeCharFormat(fmt); self.editor.setTextCursor(c); return
        objs = [o for o in self.sel_objs() if o['type'] in ('text', 'artistic', 'button', 'nav', 'table', 'form')]
        if not objs: return
        val = not objs[0].get(key)
        self.commit()
        for o in objs:
            o[key] = val
            if o.get('html'): o['html'] = clear_text_format(o, [key])
        self.refresh()

    def text_list(self, style):
        """Turn the selected paragraphs into a bulleted/numbered list.
        style: 'disc', 'circle', 'square', 'decimal', 'lower-alpha', 'upper-alpha',
               'lower-roman', 'upper-roman', or 'none' to remove the list."""
        if not self.editor:
            self.hint('Double-click a text frame to edit it, then choose a list style.')
            return
        from PySide6.QtGui import QTextListFormat
        c = self.editor.textCursor()
        if style == 'none':
            lst = c.currentList()
            if lst:
                # unwrap: remove each block from the list
                blk = c.block()
                fmt = blk.blockFormat(); fmt.setObjectIndex(-1)
                c.setBlockFormat(fmt)
            self.editor.setTextCursor(c); return
        STYLES = {'disc': QTextListFormat.ListDisc, 'circle': QTextListFormat.ListCircle,
                  'square': QTextListFormat.ListSquare, 'decimal': QTextListFormat.ListDecimal,
                  'lower-alpha': QTextListFormat.ListLowerAlpha, 'upper-alpha': QTextListFormat.ListUpperAlpha,
                  'lower-roman': QTextListFormat.ListLowerRoman, 'upper-roman': QTextListFormat.ListUpperRoman}
        lf = QTextListFormat(); lf.setStyle(STYLES.get(style, QTextListFormat.ListDisc)); lf.setIndent(1)
        c.createList(lf)
        self.editor.setTextCursor(c)

    def set_prop(self, key, val):
        if self.editor and key in ('font', 'size', 'color'):
            c = self.editor.textCursor()
            if c.hasSelection():          # change only the selected words
                fmt = QTextCharFormat()
                if key == 'font': fmt.setFontFamilies([val])
                elif key == 'size': fmt.setProperty(QTextFormat.Property.FontPixelSize, int(val))
                else: fmt.setForeground(QColor(val))
                c.mergeCharFormat(fmt); self.editor.setTextCursor(c); self.editor.setFocus(); return
        if self.editor: self.finish_edit()
        objs = self.sel_objs()
        if not objs: return
        self.commit()
        for o in objs:
            if o.get('locked'): continue
            o[key] = val
            if key in TEXT_PROPS and o.get('html'):
                o['html'] = clear_text_format(o, [key])
                if o['type'] == 'text':   # grow the frame so bigger text isn't cut off
                    o['h'] = max(o['h'], math.ceil(make_doc(o).size().height()) + 2 * o.get('pad', 8) + 2)
            if key == 'align' and 'html' in o:
                o['html'] = re.sub(r'\s+align="\w+"', '', o['html'])
            if key == 'size' and o['type'] == 'artistic':
                o['h'] = max(o['h'], round(val * 1.35))
        self.refresh()

    def studio_set(self, key, val):
        if self._updating: return
        objs = self.sel_objs()
        if not objs: return
        self.commit()
        for o in objs:
            if o.get('locked'): continue
            if key == 'h' and o['type'] == 'artistic' and o['h']: o['size'] = max(4, round(o['size'] * val / o['h']))
            o[key] = val
        for o in objs:
            it = self.items.get(o['id'])
            if it: it.sync()
        self.view.viewport().update(); self.update_rulers()
        self.update_title()

    def set_bg(self, c):
        self.commit()
        m = self.cur_master()
        if m: m['bg'] = c
        else: self.page()['bg'] = c
        self.refresh()

    def apply_swatch(self, c):
        objs = self.sel_objs()
        if not objs:
            if self.sw_mode == 'fill': self.set_bg(c)
            return
        self.commit()
        self._apply_colour(objs, c)
        self.refresh()

    def _apply_colour(self, objs, c):
        """Set the current swatch colour (fill / line / text) on objs. No undo or refresh."""
        key = {'fill': 'fill', 'line': 'stroke', 'text': 'color'}[self.sw_mode]
        for o in objs:
            if o.get('locked'): continue
            if key == 'fill' and o['type'] == 'nav' and o.get('style') != 'plain' and c: o['accent'] = c
            elif key == 'fill' and o['type'] == 'form': o['accent'] = c or o['accent']
            elif key == 'stroke' and c and o['type'] != 'line' and not o.get('strokeW'): o['stroke'] = c; o['strokeW'] = 2
            elif key == 'color' and not c: continue
            else: o[key] = c

    # ------------------------------------------------------------ Colour mixer
    def _col_is_hsl(self):
        return self.col_mode.currentText() == 'HSL'

    def col_mode_changed(self, *_):
        self._updating_col = True
        caps = ('H', 'S', 'L') if self._col_is_hsl() else ('R', 'G', 'B')
        rng = (359, 100, 100) if self._col_is_hsl() else (255, 255, 255)
        for lab, cap, s, sp, hi in zip(self.col_labels, caps, self.col_sliders, self.col_spins, rng):
            lab.setText(cap); s.setRange(0, hi); sp.setRange(0, hi)
        self._updating_col = False
        self.refresh_colour()

    def _set_sliders_from(self, c):
        self._updating_col = True
        if self._col_is_hsl():
            vals = [max(0, c.hslHue()), round(c.hslSaturation() * 100 / 255), round(c.lightness() * 100 / 255)]
        else:
            vals = [c.red(), c.green(), c.blue()]
        for s, sp, v in zip(self.col_sliders, self.col_spins, vals): s.setValue(v); sp.setValue(v)
        self._updating_col = False
        self.col_hex.setText(c.name())
        self.col_preview.setStyleSheet(f'background:{c.name()}; border:1px solid palette(mid);')

    def _sliders_colour(self):
        a, b, c = [s.value() for s in self.col_sliders]
        return QColor.fromHsl(a, round(b * 255 / 100), round(c * 255 / 100)) if self._col_is_hsl() else QColor(a, b, c)

    def col_from_sliders(self, *_):
        if self._updating_col: return
        self.colour_live(self._sliders_colour().name())

    def col_from_hex(self):
        t = self.col_hex.text().strip()
        if not t.startswith('#'): t = '#' + t
        c = QColor(t)
        if c.isValid():
            self._set_sliders_from(c); self.colour_live(c.name()); self.colour_end()

    def spectrum_pick(self, hexc):
        self._set_sliders_from(QColor(hexc)); self.colour_live(hexc)

    def set_sw_mode(self, mode):
        """Point the swatches/mixer at fill, line or text — keep both toggle rows in step."""
        self.sw_mode = mode
        i = ('fill', 'line', 'text').index(mode)
        for grp in (getattr(self, 'sw_group', None), getattr(self, 'col_group', None)):
            if grp and grp.button(i): grp.button(i).setChecked(True)
        self.refresh_colour()

    def _text_colour_target(self):
        """True when a colour should land on the text being edited, not the whole frame."""
        return self.editor is not None and self.sw_mode == 'text'

    def refresh_colour(self):
        if not hasattr(self, 'col_sliders'): return
        if self._text_colour_target():
            self._set_sliders_from(self.editor.textCursor().charFormat().foreground().color()); return
        objs = self.sel_objs(); key = {'fill': 'fill', 'line': 'stroke', 'text': 'color'}[self.sw_mode]
        c = objs[0].get(key) if objs else None
        if not c and not objs and self.sw_mode == 'fill':
            m = self.cur_master(); c = m.get('bg') if m else self.page_bg()
        self._set_sliders_from(QColor(c) if c else QColor('#000000'))

    def colour_live(self, hexc):
        """Apply a colour from the mixer, coalescing a drag into one undo step."""
        self.col_hex.setText(hexc); self.col_preview.setStyleSheet(f'background:{hexc}; border:1px solid palette(mid);')
        if self._text_colour_target():       # colour the selected words (or the next ones typed)
            ed = self.editor; c = ed.textCursor()
            fmt = QTextCharFormat(); fmt.setForeground(QColor(hexc))
            c.mergeCharFormat(fmt); ed.setTextCursor(c)
            return
        objs = self.sel_objs()
        if not objs: return
        if not self._col_gesture: self.commit(); self._col_gesture = True
        self._apply_colour(objs, hexc)
        for o in objs:
            it = self.items.get(o['id'])
            if it: it.sync()
        self.view.viewport().update()

    def colour_end(self, *_):
        if self._text_colour_target():
            self._col_gesture = False; return
        objs = self.sel_objs()
        if not objs:
            if self.sw_mode == 'fill': self.apply_swatch(self.col_hex.text())
            self._col_gesture = False; return
        if self._col_gesture:
            self._col_gesture = False; self.refresh()

    # ------------------------------------------------------------ eyedropper
    def start_eyedropper(self, *_):
        self._eyedrop = True
        if hasattr(self, 'eyedrop_btn'): self.eyedrop_btn.setChecked(True)
        self.view.viewport().setCursor(Qt.CrossCursor)
        self.hint('Eyedropper: click anywhere on the page to pick up that colour. Esc to cancel.')

    def cancel_eyedropper(self):
        self._eyedrop = False
        if hasattr(self, 'eyedrop_btn'): self.eyedrop_btn.setChecked(False)
        self.view.viewport().setCursor(Qt.ArrowCursor)

    def eyedropped(self, hexc):
        """A pixel was sampled from the canvas — load it into the mixer and apply to the current target."""
        self.cancel_eyedropper()
        self._set_sliders_from(QColor(hexc))
        if self.editor or self.sel_objs():
            self.colour_live(hexc); self.colour_end()
        self.hint(f'Picked {hexc}')

    def custom_swatch(self):
        c = QColorDialog.getColor(QColor('#2a7d6b'), self, 'Custom colour')
        if c.isValid(): self.apply_swatch(c.name())

    def add_to_palette(self):
        objs = self.sel_objs()
        if not objs: self.hint('Select an object first. Its fill (or text) colour is added to the site palette.'); return
        key = {'fill': 'fill', 'line': 'stroke', 'text': 'color'}[self.sw_mode]
        c = objs[0].get(key)
        if c and c not in self.site['palette']:
            self.commit(); self.site['palette'].append(c); self.refresh()

    # ------------------------------------------------------------ dialogs for objects
    def pick_picture(self, o):
        # Offer a file OR an AI-generated image.
        box = QMessageBox(self); box.setWindowTitle('Add a picture'); box.setIcon(QMessageBox.Question)
        box.setText('Where should the picture come from?')
        bf = box.addButton('From a file…', QMessageBox.AcceptRole)
        ba_ = box.addButton('Create with AI…', QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() is ba_:
            self.ai_picture(o); return
        if box.clickedButton() is not bf: return
        path, _ = QFileDialog.getOpenFileName(self, 'Choose a picture', os.path.expanduser('~/Pictures'),
                                              'Pictures (*.png *.jpg *.jpeg *.gif *.webp *.svg);;All files (*)')
        if not path: return
        ext = os.path.splitext(path)[1].lower().lstrip('.')
        mime = {'jpg': 'jpeg', 'jpeg': 'jpeg', 'png': 'png', 'gif': 'gif', 'webp': 'webp', 'svg': 'svg+xml'}.get(ext)
        with open(path, 'rb') as fh: data = fh.read()
        if not mime or mime == 'svg+xml':
            img = QImage(path)
            if img.isNull(): QMessageBox.warning(self, APP, "That file couldn't be read as a picture."); return
            ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); img.save(buf, 'PNG'); data = bytes(ba); mime = 'png'
        uri = f'data:image/{mime};base64,' + base64.b64encode(data).decode()
        self._apply_picture(o, uri)

    def rollover_dialog(self, o=None):
        """Set a picture's rollover image (swaps in on hover) and/or pop-up rollover
        (a small image+caption panel revealed on hover). Pure CSS on publish — no server."""
        o = o or next((q for q in self.sel_objs() if q['type'] == 'picture'), None)
        if o is None or o.get('type') != 'picture':
            self.hint('Select a picture first, then choose the Rollover tool to give it a hover effect.')
            return
        dlg = QDialog(self); dlg.setWindowTitle('Rollover and Pop-up'); dlg.setMinimumWidth(460)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('<b>Rollover image</b> — a second picture that appears while the mouse is over this one.'))
        rrow = QHBoxLayout()
        rstat = QLabel('Set' if o.get('rollover') else 'None'); rstat.setStyleSheet('color:palette(placeholder-text)')
        rpick = QPushButton('Choose image…'); rclear = QPushButton('Clear')
        rrow.addWidget(rstat, 1); rrow.addWidget(rpick); rrow.addWidget(rclear); lay.addLayout(rrow)
        lay.addSpacing(8)
        lay.addWidget(QLabel('<b>Pop-up rollover</b> — a little panel (image and/or caption) that pops up on hover.'))
        prow = QHBoxLayout()
        pstat = QLabel('Set' if o.get('popup') else 'None'); pstat.setStyleSheet('color:palette(placeholder-text)')
        ppick = QPushButton('Choose image…'); pclear = QPushButton('Clear')
        prow.addWidget(pstat, 1); prow.addWidget(ppick); prow.addWidget(pclear); lay.addLayout(prow)
        ptxt = QLineEdit(o.get('popuptext') or '')
        pf = QFormLayout(); pf.addRow('Pop-up caption:', ptxt); lay.addLayout(pf)
        state = {'rollover': o.get('rollover'), 'popup': o.get('popup')}

        def choose(key, statlbl):
            uri = self._load_image_uri('Choose an image')
            if uri:
                state[key] = add_asset(self.site, uri); statlbl.setText('Set')
        rpick.clicked.connect(lambda: choose('rollover', rstat))
        rclear.clicked.connect(lambda: (state.update(rollover=None), rstat.setText('None')))
        ppick.clicked.connect(lambda: choose('popup', pstat))
        pclear.clicked.connect(lambda: (state.update(popup=None), pstat.setText('None')))
        note = QLabel('The main picture shows on the page; the rollover swap and pop-up appear '
                      'on the published site when a visitor hovers (or tabs to) the picture.')
        note.setWordWrap(True); note.setStyleSheet('color:palette(placeholder-text)'); lay.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if dlg.exec():
            self.commit()
            o['rollover'] = state['rollover']; o['popup'] = state['popup']
            o['popuptext'] = ptxt.text().strip()
            self.select([o['id']]); self.refresh()
            self.hint('Rollover set. Preview it in the browser via Device Preview or by publishing.')

    def crop_picture(self, o):
        """Interactive crop: drag out the part of the image to keep. The kept region is
        saved as a new picture and the frame's height is set to match it (no distortion)."""
        pm = pixmap_for(self.site, o.get('src'))
        if not pm or pm.isNull():
            self.hint('That picture has no image to crop yet.'); return
        img = pm.toImage()
        dlg = QDialog(self); dlg.setWindowTitle('Crop Picture'); dlg.resize(600, 500)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel('Drag a rectangle over the part of the picture you want to keep.'))
        cw = CropWidget(img); v.addWidget(cw, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); v.addWidget(bb)
        ok = bb.button(QDialogButtonBox.Ok); ok.setEnabled(False)
        cw.changed = lambda: ok.setEnabled(cw.crop_rect_img() is not None)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
        if not dlg.exec(): return
        cr = cw.crop_rect_img()
        if not cr: return
        cropped = img.copy(cr)
        ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); cropped.save(buf, 'PNG')
        uri = 'data:image/png;base64,' + base64.b64encode(bytes(ba)).decode()
        self.commit()
        o['src'] = add_asset(self.site, uri)
        o['h'] = max(8, round(o['w'] * cr.height() / cr.width()))
        self.set_tool('pointer'); self.refresh()
        self.hint('Picture cropped. Drag its handles to resize, or the round handle to turn it.')

    def _apply_picture(self, o, uri):
        self.commit(); o['src'] = add_asset(self.site, uri)
        pm = pixmap_for(self.site, o['src'])
        if pm and not pm.isNull() and o['w'] == DEF['picture']['w'] and o['h'] == DEF['picture']['h']:
            o['h'] = round(o['w'] * pm.height() / pm.width())
        self.refresh()

    def _uri_for_path(self, path):
        """Embed an image file as a data: URI, matching pick_picture/_load_image_uri."""
        ext = os.path.splitext(path)[1].lower().lstrip('.')
        mime = {'jpg': 'jpeg', 'jpeg': 'jpeg', 'png': 'png', 'gif': 'gif', 'webp': 'webp', 'svg': 'svg+xml'}.get(ext)
        try:
            with open(path, 'rb') as fh: data = fh.read()
        except OSError:
            return None
        if not mime or mime == 'svg+xml':
            img = QImage(path)
            if img.isNull(): return None
            ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); img.save(buf, 'PNG'); data = bytes(ba); mime = 'png'
        return f'data:image/{mime};base64,' + base64.b64encode(data).decode()

    def insert_picture_from_path(self, path):
        """Core (testable) insert used by Insert ▸ Picture from Library…: embed the image
        file exactly as pick_picture does and add a new picture object centred on the page,
        sized to the image's aspect. Returns the new object, or None on failure."""
        if not path or not os.path.isfile(path): return None
        uri = self._uri_for_path(path)
        if not uri: return None
        o = mk('picture', 0, 0, DEF['picture']['w'], DEF['picture']['h'], fit='stretch')
        o['src'] = add_asset(self.site, uri)
        pm = pixmap_for(self.site, o['src'])
        if pm and not pm.isNull():
            o['h'] = round(o['w'] * pm.height() / pm.width())
        try:
            cc = self.view.mapToScene(self.view.viewport().rect().center())
            o['x'] = self.view.snap(max(0, cc.x() - o['w'] / 2)); o['y'] = self.view.snap(max(0, cc.y() - o['h'] / 2))
        except Exception:
            pass
        self.add_object(o)
        return o

    def picture_from_library(self):
        """Insert ▸ Picture from Library… — pick a photo from the local stock library
        (or Browse) and insert it through the normal picture pipeline."""
        path = library_picker(self, 'Picture from Library')
        if not path: return
        o = self.insert_picture_from_path(path)
        if o is None:
            QMessageBox.warning(self, APP, "That file couldn't be read as a picture.")
            return
        self.set_tool('pointer')
        self.hint('Picture inserted from the library — drag its handles to resize or reposition it.')

    def _load_image_uri(self, title='Choose a picture'):
        """Pick an image file and return it as a data: URI (or None)."""
        path, _ = QFileDialog.getOpenFileName(self, title, os.path.expanduser('~/Pictures'),
                                              'Pictures (*.png *.jpg *.jpeg *.gif *.webp *.svg);;All files (*)')
        if not path: return None
        ext = os.path.splitext(path)[1].lower().lstrip('.')
        mime = {'jpg': 'jpeg', 'jpeg': 'jpeg', 'png': 'png', 'gif': 'gif', 'webp': 'webp', 'svg': 'svg+xml'}.get(ext)
        with open(path, 'rb') as fh: data = fh.read()
        if not mime or mime == 'svg+xml':
            qimg = QImage(path)
            if qimg.isNull():
                QMessageBox.warning(self, APP, "That file couldn't be read as a picture."); return None
            ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); qimg.save(buf, 'PNG'); data = bytes(ba); mime = 'png'
        return f'data:image/{mime};base64,' + base64.b64encode(data).decode()

    def lightbox_dialog(self, o):
        """Set the lightbox's thumbnail (and, optionally, a larger full image + caption).
        The visitor sees the thumbnail; clicking it opens the full image in an overlay."""
        has_img = bool(o.get('src'))
        box = QMessageBox(self); box.setWindowTitle('Lightbox image'); box.setIcon(QMessageBox.Question)
        box.setText('A lightbox shows a thumbnail that opens the full picture when clicked.\n\n'
                    'What would you like to do?')
        b_thumb = box.addButton('Choose thumbnail…', QMessageBox.AcceptRole)
        b_full = box.addButton('Set full image…', QMessageBox.AcceptRole) if has_img else None
        b_cap = box.addButton('Caption…', QMessageBox.AcceptRole) if has_img else None
        box.addButton(QMessageBox.Cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked is b_thumb:
            uri = self._load_image_uri('Choose the thumbnail image')
            if not uri: return
            self.commit()
            o['src'] = add_asset(self.site, uri)
            if not o.get('full'): o['full'] = o['src']   # default: enlarge the same image
            pm = pixmap_for(self.site, o['src'])
            if pm and not pm.isNull() and o['w'] == DEF['lightbox']['w'] and o['h'] == DEF['lightbox']['h']:
                o['h'] = round(o['w'] * pm.height() / pm.width())
            self.refresh()
        elif b_full is not None and clicked is b_full:
            uri = self._load_image_uri('Choose the full-size image shown when clicked')
            if not uri: return
            self.commit(); o['full'] = add_asset(self.site, uri); self.refresh()
            self.hint('Full-size image set — it opens when a visitor clicks the thumbnail.')
        elif b_cap is not None and clicked is b_cap:
            cap, ok = QInputDialog.getText(self, 'Caption', 'Caption shown under the enlarged image (optional):',
                                           text=o.get('caption', ''))
            if ok:
                self.commit(); o['caption'] = cap.strip(); self.refresh()

    # ------------------------------------------------------------ Assets panel
    def _set_asset_filter(self, fk):
        self.asset_filter = fk
        is_lib = (fk == 'library')
        if hasattr(self, 'lib_combo'):
            self.lib_combo.setVisible(is_lib)
            if is_lib and self.lib_combo.count() == 0:
                for label, path in scan_image_library():
                    self.lib_combo.addItem(label, path)
                if self.lib_combo.count() == 0:
                    self.lib_combo.addItem('No stock library installed', '')
        self.refresh_assets()

    def _fill_library_assets(self):
        """Fill the Assets grid with photos from the chosen stock-library category."""
        cat = self.lib_combo.currentData() if hasattr(self, 'lib_combo') else None
        if cat and os.path.isdir(cat):
            exts = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp')
            for f in sorted(x for x in os.listdir(cat) if x.lower().endswith(exts)):
                p = os.path.join(cat, f)
                pm = library_thumbnail(p, 80)
                icon = QIcon(pm) if pm and not pm.isNull() else QIcon()
                it = QListWidgetItem(icon, '')
                it.setData(Qt.UserRole, p); it.setData(Qt.UserRole + 1, 'lib'); it.setToolTip(f)
                self.asset_list.addItem(it)
        if hasattr(self.asset_list, 'relayout'): self.asset_list.relayout()

    def _fill_samples_assets(self):
        """Fill the Assets grid with the built-in Clip Art / Samples library, grouped by
        theme. Each motif is drawn procedurally and registered as an ordinary picture asset
        (so double-click / drag use the normal picture pipeline and it publishes correctly).
        Unused clip-art assets are dropped automatically on save — see write()."""
        cmap = self.site.setdefault('_clipart', {})   # motif key -> asset key (per-site cache)
        for group, items in CLIPART_GROUPS:
            # A non-selectable header row naming the theme.
            hdr = QListWidgetItem(group)
            hdr.setFlags(Qt.NoItemFlags)
            f = hdr.font(); f.setBold(True); hdr.setFont(f)
            hdr.setData(Qt.UserRole + 2, 'header')
            self.asset_list.addItem(hdr)
            for motif, label in items:
                ak = cmap.get(motif)
                if not ak or ak not in self.site.get('assets', {}):
                    ak = add_asset(self.site, clipart_data_uri(motif))
                    self.site.setdefault('assetnames', {})[ak] = label
                    cmap[motif] = ak
                pm = pixmap_for(self.site, ak)
                icon = QIcon(pm.scaled(80, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation)) if pm and not pm.isNull() else QIcon()
                it = QListWidgetItem(icon, '')
                it.setData(Qt.UserRole, ak); it.setToolTip(label)
                self.asset_list.addItem(it)
        if hasattr(self.asset_list, 'relayout'): self.asset_list.relayout()

    def refresh_assets(self):
        """Fill the Assets panel with a thumbnail of every image in the site."""
        if not hasattr(self, 'asset_list'): return
        self.asset_list.clear()
        if getattr(self, 'asset_filter', 'all') == 'library':
            self._fill_library_assets(); return
        if getattr(self, 'asset_filter', 'all') == 'samples':
            self._fill_samples_assets(); return
        names = self.site.get('assetnames', {})
        flt = getattr(self, 'asset_filter', 'all')
        for key, uri in self.site.get('assets', {}).items():
            if not isinstance(uri, str) or not uri.startswith('data:image'): continue
            is_svg = 'svg' in uri[:20]
            if flt == 'graphics' and not is_svg: continue
            if flt == 'pictures' and is_svg: continue
            pm = pixmap_for(self.site, key)
            icon = QIcon(pm.scaled(80, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation)) if pm and not pm.isNull() else QIcon()
            it = QListWidgetItem(icon, '')
            it.setData(Qt.UserRole, key); it.setToolTip(names.get(key, key))
            self.asset_list.addItem(it)
        if hasattr(self.asset_list, 'relayout'): self.asset_list.relayout()

    def asset_browse_folder(self):
        d = QFileDialog.getExistingDirectory(self, 'Add every picture from a folder', os.path.expanduser('~/Pictures'))
        if not d: return
        exts = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg')
        files = [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.lower().endswith(exts)]
        if not files: self.hint('No pictures found in that folder.'); return
        self.commit(); added = 0
        for path in files:
            uri = self.picture_uri(path)
            if not uri: continue
            k = add_asset(self.site, uri); self.site.setdefault('assetnames', {})[k] = os.path.basename(path); added += 1
        self.refresh_assets(); self.hint(f'Added {added} picture(s) to Assets — double-click one to place it.')

    def asset_add_file(self):
        paths, _ = QFileDialog.getOpenFileNames(self, 'Add pictures to assets', os.path.expanduser('~/Pictures'),
                                                'Pictures (*.png *.jpg *.jpeg *.gif *.webp *.svg *.bmp *.tif *.tiff)')
        if not paths: return
        self.commit(); added = 0
        for path in paths:
            uri = self.picture_uri(path)
            if not uri: continue
            k = add_asset(self.site, uri)
            self.site.setdefault('assetnames', {})[k] = os.path.basename(path); added += 1
        self.refresh_assets()
        self.hint(f'Added {added} picture(s) to Assets — double-click one to place it on the page.')

    def asset_add_ai(self):
        o = {'type': 'picture', 'x': 0, 'y': 0, 'w': DEF['picture']['w'], 'h': DEF['picture']['h']}
        # Reuse the AI generation flow, but only to register the asset (not place it).
        from PySide6.QtWidgets import QProgressDialog
        c = self.site.get('contact', {})  # noqa (keeps behaviour parallel to ai_picture)
        self.ai_picture(o)
        self.refresh_assets()

    def asset_insert(self, it):
        if it and it.data(Qt.UserRole + 1) == 'lib':     # a stock-library photo (file path)
            self.insert_picture_from_path(it.data(Qt.UserRole)); return
        key = it.data(Qt.UserRole) if it else None
        if not key: return
        cc = self.view.mapToScene(self.view.viewport().rect().center())
        self.place_asset_at(key, cc)

    def _picture_at(self, key, scene_pt, off=0):
        """Build (but don't add) a picture object for `key`, sized to the asset's aspect
        ratio and centred on `scene_pt` (snapped to the grid). `off` cascades multiples."""
        o = mk('picture', 0, 0)
        pm = pixmap_for(self.site, key)
        if pm and not pm.isNull():
            o['h'] = round(o['w'] * pm.height() / pm.width())
        o['src'] = key
        o['x'] = self.view.snap(max(0, scene_pt.x() - o['w'] / 2 + off))
        o['y'] = self.view.snap(max(0, scene_pt.y() - o['h'] / 2 + off))
        return o

    def place_asset_at(self, key, scene_pt):
        """Place an existing asset as a picture on the current page at `scene_pt`.
        Used by double-click (page centre) and by dragging a thumbnail onto the page."""
        if not key or key not in self.site.get('assets', {}): return
        self.add_object(self._picture_at(key, scene_pt))

    def _ensure_yt_thumb(self, vid):
        """Fetch a YouTube video's poster thumbnail (async, non-blocking) so the editor
        canvas shows the real still rather than a blank box. Fetched once per id and
        cached; the published page already shows YouTube's own poster via the player."""
        vid = re.sub(r'[^A-Za-z0-9_-]', '', vid or '')[:11]
        if not vid or vid in _YT_THUMBS: return
        _YT_THUMBS[vid] = None   # mark in-flight so we only request it once
        from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
        if not hasattr(self, 'nam'): self.nam = QNetworkAccessManager(self)
        req = QNetworkRequest(QUrl(f'https://img.youtube.com/vi/{vid}/hqdefault.jpg')); req.setTransferTimeout(12000)
        reply = self.nam.get(req)
        def done():
            try:
                if reply.error() == QNetworkReply.NoError:
                    pm = QPixmap(); pm.loadFromData(bytes(reply.readAll()))
                    if not pm.isNull(): _YT_THUMBS[vid] = pm; self.view.viewport().update()
            finally:
                reply.deleteLater()
        reply.finished.connect(done)

    def _download(self, url):
        """Fetch bytes from an http(s) URL for a picture dragged in from a web browser.
        Deliberately uses urllib (not QNetworkAccessManager + a nested QEventLoop): a
        nested event loop is unsafe while QtWebEngine — which the preview uses — is live,
        and could freeze the app. This blocks the GUI thread briefly under a wait cursor
        instead. Returns the raw bytes (capped at 25 MB), or None on any error/timeout."""
        import urllib.request
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'WEBcreator'})
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.read(25 * 1024 * 1024) or None
        except Exception:
            return None

    def _source_uri(self, src):
        """Turn a dropped picture source into (data_uri, display_name), or (None, None).
        `src` is ('file', path) | ('url', http-url) | ('img', QImage)."""
        kind, val = src
        if kind == 'file':
            return self.picture_uri(val), os.path.basename(val)
        if kind == 'img':
            ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); val.save(buf, 'PNG')
            return 'data:image/png;base64,' + bytes(ba.toBase64()).decode(), 'image'
        if kind == 'url':
            data = self._download(val)
            if not data: return None, None
            from urllib.parse import urlparse, unquote
            path = urlparse(val).path
            name = os.path.basename(unquote(path)) or 'image'
            ext = os.path.splitext(path)[1].lower().lstrip('.')
            mime = {'jpg': 'jpeg', 'jpeg': 'jpeg', 'png': 'png', 'gif': 'gif', 'webp': 'webp', 'svg': 'svg+xml'}.get(ext)
            if mime:
                return f'data:image/{mime};base64,' + base64.b64encode(data).decode(), name
            img = QImage()
            if img.loadFromData(data):
                ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); img.save(buf, 'PNG')
                return 'data:image/png;base64,' + bytes(ba.toBase64()).decode(), name
            return None, None
        return None, None

    def import_asset_files(self, sources, place_at=None):
        """Register dropped pictures as assets. `sources` is a list of ('file', path) /
        ('url', http-url) / ('img', QImage) — a bare string is treated as a local file
        path (so the file picker can reuse this). If `place_at` (a scene point) is given,
        also drop each onto the current page; the whole import+placement is one undo step."""
        norm = [('file', s) if isinstance(s, str) else tuple(s) for s in sources]
        remote = any(k == 'url' for k, _ in norm)
        if remote: QApplication.setOverrideCursor(Qt.WaitCursor)
        added = []
        try:
            for src in norm:
                uri, name = self._source_uri(src)
                if not uri: continue
                if not added: self.commit()   # one undo snapshot before the first change
                k = add_asset(self.site, uri)
                self.site.setdefault('assetnames', {})[k] = name or 'image'
                added.append(k)
        finally:
            if remote: QApplication.restoreOverrideCursor()
        if not added:
            QMessageBox.warning(self, APP, "No pictures could be read from that drop."); return
        self.refresh_assets()
        if place_at is None:
            self.hint(f'Added {len(added)} picture(s) to Assets — double-click one to place it.'); return
        off, ids = 0, []
        for k in added:
            o = self._picture_at(k, place_at, off); self.layer().append(o); ids.append(o['id']); off += 24
        self.sel = ids; self.refresh()
        self.hint(f'Added {len(added)} picture(s) and placed them on the page.')

    def asset_context_menu(self, pos):
        """Right-click a thumbnail in the Assets panel: insert it, or delete the asset
        from the site (with a warning if it's currently used on a page)."""
        it = self.asset_list.itemAt(pos)
        if not it: return
        key = it.data(Qt.UserRole)
        if not key: return
        name = self.site.get('assetnames', {}).get(key, key)
        m = QMenu(self)
        m.addAction(ticon(['insert-image', 'gtk-add'], ''), 'Insert on page', lambda: self.asset_insert(it))
        m.addAction(ticon(['draw-brush', 'krita'], '🖌'), 'Edit in PAINTcanvas', lambda: self.edit_in_paint(key))
        m.addSeparator()
        m.addAction(ticon(['edit-delete', 'trash-empty'], ''), 'Delete asset…', lambda: self.delete_asset(key))
        m.exec(self.asset_list.viewport().mapToGlobal(pos))

    def _asset_usage(self, key):
        """How many objects (across all pages and masters) reference this asset key."""
        n = 0
        for coll in (self.site.get('pages', []), self.site.get('masters', [])):
            for pg in coll:
                for o in pg.get('objects', []):
                    if o.get('src') == key or (o.get('srcs') and key in o.get('srcs')):
                        n += 1
        return n

    def delete_asset(self, key):
        """Remove an image from the site's asset library. Warns first if it's in use."""
        name = self.site.get('assetnames', {}).get(key, key)
        used = self._asset_usage(key)
        if used:
            msg = (f'“{name}” is used {used} time(s) on your pages.\n\n'
                   'Deleting it will leave those picture boxes empty. Delete it anyway?')
        else:
            msg = f'Delete “{name}” from your assets? This cannot be undone.'
        if QMessageBox.question(self, APP, msg, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.commit()
        self.site.get('assets', {}).pop(key, None)
        self.site.get('assetnames', {}).pop(key, None)
        self.dirty = True
        self.refresh_assets()
        self.hint(f'Deleted “{name}” from assets.')

    def ai_picture(self, o):
        """Generate an image from a text prompt. Provider is set in Site Properties;
        default is Pollinations (free, no account). OpenAI/Stability need an API key."""
        dlg = QDialog(self); dlg.setWindowTitle('Create an image with AI'); dlg.setMinimumWidth(460)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel('<b>Describe the picture you want:</b>'))
        prompt = QPlainTextEdit(); prompt.setPlaceholderText('e.g. a calm watercolour of a lighthouse at dawn, soft colours')
        prompt.setFixedHeight(80); v.addWidget(prompt)
        prov = self.settings.value('aiProvider', 'pollinations')
        v.addWidget(QLabel(f'<span style="color:gray">Using: <b>{prov}</b> — change in Help ▸ Settings.</span>'))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText('Generate')
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
        if dlg.exec() != QDialog.Accepted: return
        text = prompt.toPlainText().strip()
        if not text: return
        from PySide6.QtWidgets import QProgressDialog
        prog = QProgressDialog('Generating image…', None, 0, 0, self)
        prog.setWindowModality(Qt.ApplicationModal); prog.setMinimumDuration(0); prog.show()
        QApplication.processEvents()
        try:
            data, mime = ai_generate_image(text, prov, self.settings)
        except Exception as ex:
            prog.close(); QMessageBox.warning(self, APP, f'Image generation failed.\n{ex}'); return
        prog.close()
        if not data:
            QMessageBox.warning(self, APP, 'No image was returned. Try a different description, or check your internet / API key.')
            return
        uri = f'data:image/{mime};base64,' + base64.b64encode(data).decode()
        self._apply_picture(o, uri)

    def text_to_table(self):
        """Turn the selected text frame's lines into a table, splitting columns on a delimiter."""
        from PySide6.QtWidgets import QComboBox
        objs = [o for o in self.sel_objs() if o['type'] in ('text', 'artistic', 'button') and o.get('html')]
        if not objs:
            QMessageBox.information(self, APP, 'Select a text frame to convert to a table.'); return
        o = objs[0]
        txt = re.sub(r'</p\s*>|<br\s*/?>|</li\s*>', '\n', o['html'], flags=re.I)
        txt = H.unescape(re.sub(r'<[^>]+>', '', txt))
        lines = [ln.strip() for ln in txt.split('\n') if ln.strip()]
        if not lines:
            QMessageBox.information(self, APP, 'That text frame has no text.'); return
        det = 0
        if any('\t' in ln for ln in lines): det = 1
        elif any(';' in ln for ln in lines): det = 3
        elif any(',' in ln for ln in lines): det = 2
        cb = QComboBox(); cb.addItems(['Two or more spaces', 'Tabs', 'Commas', 'Semicolons', 'Whole line (one column)'])
        cb.setCurrentIndex(det)
        dlg = form_dialog(self, 'Convert Text to Table', [('Split columns on:', cb)],
                          QLabel(f'{len(lines)} line(s) will become table rows; the first row is the header.'))
        if not dlg.exec(): return
        splitters = [r'\s{2,}', '\t', ',', ';', None]; sp = splitters[cb.currentIndex()]
        def split(ln):
            if sp is None: return [ln]
            if sp in ('\t', ',', ';'): return [c.strip() for c in ln.split(sp)]
            return [c.strip() for c in re.split(sp, ln)]
        cells = [[H.escape(c) for c in split(ln)] for ln in lines]
        ncol = max(len(r) for r in cells)
        for r in cells: r.extend([''] * (ncol - len(r)))
        self.commit()
        t = mk('table', o['x'], o['y'], max(120, o['w']), 0); t['cells'] = cells
        for k in ('font', 'size', 'color'):
            if o.get(k): t[k] = o[k]
        t['h'] = max(60, len(cells) * (int(t.get('size', 14)) + 16) + 8)
        L = self.layer(); L.append(t)
        if o in L: L.remove(o)
        self.sel = [t['id']]; self.refresh()

    def table_dialog(self, o):
        cells = o.get('cells') or [['']]
        dlg = QDialog(self); dlg.setWindowTitle('Edit Table'); dlg.resize(620, 380); lay = QVBoxLayout(dlg)
        top = QHBoxLayout(); lay.addLayout(top)
        rs = QSpinBox(); rs.setRange(1, 60); rs.setValue(len(cells)); cs = QSpinBox(); cs.setRange(1, 20); cs.setValue(max(len(r) for r in cells))
        top.addWidget(QLabel('Rows:')); top.addWidget(rs); top.addWidget(QLabel('Columns:')); top.addWidget(cs); top.addStretch()
        tw = QTableWidget(len(cells), cs.value()); lay.addWidget(tw)
        for i, row in enumerate(cells):
            for j, v in enumerate(row): tw.setItem(i, j, QTableWidgetItem(re.sub('<[^>]+>', '', str(v))))
        rs.valueChanged.connect(tw.setRowCount); cs.valueChanged.connect(tw.setColumnCount)
        lay.addWidget(QLabel('The first row is the header row.'))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if dlg.exec():
            self.commit()
            o['cells'] = [[H.escape(tw.item(i, j).text()) if tw.item(i, j) else '' for j in range(tw.columnCount())] for i in range(tw.rowCount())]
            self.refresh()

    def picture_uri(self, path):
        ext = os.path.splitext(path)[1].lower().lstrip('.')
        mime = {'jpg': 'jpeg', 'jpeg': 'jpeg', 'png': 'png', 'gif': 'gif', 'webp': 'webp'}.get(ext)
        if mime:
            with open(path, 'rb') as fh: return f'data:image/{mime};base64,' + base64.b64encode(fh.read()).decode()
        img = QImage(path)
        if img.isNull(): return None
        ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); img.save(buf, 'PNG')
        return 'data:image/png;base64,' + bytes(ba.toBase64()).decode()

    def share_dialog(self, o):
        dlg = QDialog(self); dlg.setWindowTitle('Share Buttons'); lay = QVBoxLayout(dlg)
        lab = QLabel('Visitors click a button to share the page they are on. Tick the sites to show; drag to change the order.')
        lab.setWordWrap(True); lay.addWidget(lab)
        lst = QListWidget(); lst.setDragDropMode(QAbstractItemView.InternalMove); lay.addWidget(lst)
        order = list(o.get('nets', [])) + [n[0] for n in SHARE_NETS if n[0] not in o.get('nets', [])]
        for nid in order:
            it = QListWidgetItem(swatch_icon(NET[nid][2], 16), NET[nid][1]); it.setData(Qt.UserRole, nid)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked if nid in o.get('nets', []) else Qt.Unchecked)
            lst.addItem(it)
        form = QFormLayout(); lay.addLayout(form)
        style = QComboBox(); style.addItems(['Coloured buttons', 'Outlined buttons']); style.setCurrentIndex(1 if o.get('style') == 'outline' else 0)
        size = QSpinBox(); size.setRange(9, 32); size.setSuffix(' px'); size.setValue(int(o.get('size', 14)))
        form.addRow('Look:', style); form.addRow('Text size:', size)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if dlg.exec():
            self.commit()
            o['nets'] = [lst.item(i).data(Qt.UserRole) for i in range(lst.count()) if lst.item(i).checkState() == Qt.Checked]
            o['style'] = 'outline' if style.currentIndex() else 'colour'; o['size'] = size.value()
            self.refresh()

    def nav_dialog(self, o):
        """Edit the navigation bar: which pages it lists, their order and labels, the
        left/right grouping, plus spacing, size and look."""
        dlg = QDialog(self); dlg.setWindowTitle('Navigation Bar'); dlg.resize(460, 560); lay = QVBoxLayout(dlg)
        lab = QLabel('Choose which pages appear, in what order. Drag an item to reorder it, '
                     'or double-click it to change the text shown in the bar.')
        lab.setWordWrap(True); lay.addWidget(lab)

        byid = {q['id']: q for q in self.site['pages']}
        lst = QListWidget(); lst.setDragDropMode(QAbstractItemView.InternalMove); lst.setMinimumHeight(200)
        lay.addWidget(lst, 1)

        def disp(pid, label):
            title = byid.get(pid, {}).get('title', '(page deleted)')
            return f'{label}      —  {title}' if label and label != title else title

        def add_row(pid, label=''):
            it = QListWidgetItem(disp(pid, label))
            it.setData(Qt.UserRole, pid); it.setData(Qt.UserRole + 1, label); lst.addItem(it)

        seed = o.get('pages')
        if seed:
            labels = o.get('labels') or {}
            for pid in seed:
                if pid in byid: add_row(pid, labels.get(pid, ''))
        else:   # bar is in automatic mode — seed the editor from the pages it currently shows
            for q, _ in nav_items(self.site, o): add_row(q['id'], '')

        def add_page():
            present = {lst.item(i).data(Qt.UserRole) for i in range(lst.count())}
            choices = [q for q in self.site['pages'] if q['id'] not in present]
            if not choices:
                QMessageBox.information(dlg, 'Navigation Bar', 'Every page is already in this bar.'); return
            names = [f'{q["title"]}   ({q["file"]})' for q in choices]
            name, ok = QInputDialog.getItem(dlg, 'Add page', 'Add which page to the bar?', names, 0, False)
            if ok and name in names: add_row(choices[names.index(name)]['id'], '')

        def rename():
            it = lst.currentItem()
            if not it: return
            pid = it.data(Qt.UserRole); title = byid.get(pid, {}).get('title', '')
            text, ok = QInputDialog.getText(dlg, 'Item label', 'Text shown in the bar for this page:',
                                            text=(it.data(Qt.UserRole + 1) or title))
            if ok:
                label = text.strip()
                if label == title: label = ''
                it.setData(Qt.UserRole + 1, label); it.setText(disp(pid, label))

        def remove():
            for it in lst.selectedItems(): lst.takeItem(lst.row(it))

        def move(d):
            r = lst.currentRow(); n = r + d
            if 0 <= r < lst.count() and 0 <= n < lst.count():
                it = lst.takeItem(r); lst.insertItem(n, it); lst.setCurrentRow(n)

        lst.itemDoubleClicked.connect(lambda *_: rename())
        row = QHBoxLayout(); lay.addLayout(row)
        for text, icon, fn in (('Add page…', 'list-add', add_page), ('Remove', 'list-remove', remove),
                               ('Rename…', 'document-edit', rename),
                               ('Move Up', 'go-up', lambda: move(-1)), ('Move Down', 'go-down', lambda: move(1))):
            b = QPushButton(ticon([icon], ''), text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()

        form = QFormLayout(); lay.addLayout(form)
        pin = QSpinBox(); pin.setRange(0, 99); pin.setValue(int(o.get('split') or 0))
        pin.setToolTip('Keep this many items on the left; everything after them is pushed to the right edge. 0 = off.')
        style = QComboBox(); style.addItems(['Plain', 'Pills', 'Underline', 'Tabs'])
        style.setCurrentIndex({'plain': 0, 'pills': 1, 'underline': 2, 'tabs': 3}.get(o.get('style', 'pills'), 1))
        align = QComboBox(); align.addItems(['Left', 'Centre', 'Right'])
        align.setCurrentIndex({'left': 0, 'center': 1, 'right': 2}.get(o.get('align', 'left'), 0))
        size = QSpinBox(); size.setRange(8, 32); size.setSuffix(' px'); size.setValue(int(o.get('size', 15)))
        gap = QSpinBox(); gap.setRange(0, 60); gap.setSuffix(' px'); gap.setValue(int(o.get('gap', 6)))
        pad = QSpinBox(); pad.setRange(0, 40); pad.setSuffix(' px'); pad.setValue(int(o.get('pad', 14)))
        bold = QCheckBox('Bold'); bold.setChecked(bool(o.get('bold')))
        form.addRow('Pin to left, rest right:', pin)
        form.addRow('Look:', style); form.addRow('Align:', align)
        form.addRow('Text size:', size); form.addRow('Space between items:', gap)
        form.addRow('Padding inside items:', pad); form.addRow('', bold)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if dlg.exec():
            self.commit()
            pages, labels = [], {}
            for i in range(lst.count()):
                it = lst.item(i); pid = it.data(Qt.UserRole); lb = it.data(Qt.UserRole + 1)
                pages.append(pid)
                if lb: labels[pid] = lb
            o['pages'] = pages
            if labels: o['labels'] = labels
            else: o.pop('labels', None)
            sp = min(int(pin.value()), len(pages))
            if sp > 0: o['split'] = sp
            else: o.pop('split', None)
            o['style'] = ['plain', 'pills', 'underline', 'tabs'][style.currentIndex()]
            o['align'] = ['left', 'center', 'right'][align.currentIndex()]
            o['size'] = size.value(); o['gap'] = gap.value(); o['pad'] = pad.value(); o['bold'] = bold.isChecked()
            self.refresh()

    def gallery_dialog(self, o):
        dlg = QDialog(self); dlg.setWindowTitle('Photo Gallery'); dlg.resize(560, 460); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('The photos are shown one after another, in this order.'))
        lst = QListWidget(); lst.setIconSize(QSize(96, 48)); lst.setDragDropMode(QAbstractItemView.InternalMove); lay.addWidget(lst)
        def add_item(key):
            pm = pixmap_for(self.site, key)
            it = QListWidgetItem(QIcon(pm.scaled(96, 48, Qt.KeepAspectRatio, Qt.SmoothTransformation)) if pm else QIcon(),
                                 self.site.get('assetnames', {}).get(key, 'Photo'))
            it.setData(Qt.UserRole, key); lst.addItem(it)
        for k in o.get('images', []): add_item(k)
        row = QHBoxLayout(); lay.addLayout(row)
        def add():
            paths, _ = QFileDialog.getOpenFileNames(dlg, 'Add photos', os.path.expanduser('~/Pictures'), 'Pictures (*.png *.jpg *.jpeg *.gif *.webp)')
            for pth in paths:
                uri = self.picture_uri(pth)
                if uri:
                    key = add_asset(self.site, uri); self.site.setdefault('assetnames', {})[key] = os.path.basename(pth); add_item(key)
        def remove():
            for it in lst.selectedItems(): lst.takeItem(lst.row(it))
        def move(d):
            r_ = lst.currentRow(); n = r_ + d
            if 0 <= r_ < lst.count() and 0 <= n < lst.count():
                it = lst.takeItem(r_); lst.insertItem(n, it); lst.setCurrentRow(n)
        for text, icon, fn in (('Add Photos…', 'list-add', add), ('Remove', 'list-remove', remove),
                               ('Move Up', 'go-up', lambda: move(-1)), ('Move Down', 'go-down', lambda: move(1))):
            b = QPushButton(ticon([icon], ''), text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        form = QFormLayout(); lay.addLayout(form)
        iv = QDoubleSpinBox(); iv.setRange(1, 60); iv.setSuffix(' s'); iv.setValue(o.get('interval', 5)); form.addRow('Show each photo for:', iv)
        fd = QDoubleSpinBox(); fd.setRange(0, 5); fd.setSingleStep(.1); fd.setSuffix(' s'); fd.setValue(o.get('fade', .5)); form.addRow('Fade between photos:', fd)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if lst.count() == 0: QTimer.singleShot(0, add)
        if dlg.exec():
            self.commit()
            o['images'] = [lst.item(i).data(Qt.UserRole) for i in range(lst.count())]
            o['interval'] = iv.value(); o['fade'] = fd.value()
            self.refresh()

    def slider_dialog(self, o):
        from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QCheckBox, QSpinBox, QWidget
        slides = [copy.deepcopy(s) for s in (o.get('slides') or [])]
        dlg = QDialog(self); dlg.setWindowTitle('Slider / Carousel'); dlg.resize(640, 560); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('Each slide shows a picture with a heading, caption and an optional button, '
                             'in this order. The published carousel adds prev/next arrows and dots.'))
        body = QHBoxLayout(); lay.addLayout(body, 1)
        lst = QListWidget(); lst.setMaximumWidth(200); body.addWidget(lst)
        # Editor panel for the selected slide.
        panel = QWidget(); pform = QFormLayout(panel); body.addWidget(panel, 1)
        heading = QLineEdit(); caption = QPlainTextEdit(); caption.setMaximumHeight(72)
        btn = QLineEdit(); btn.setPlaceholderText('e.g. Learn more (leave blank for no button)')
        linkpg = QComboBox(); linkpg.addItem('— no link / set a web address below —', None)
        for p in self.site['pages']: linkpg.addItem(('    ' if p.get('level') else '') + p['title'], p['id'])
        linkurl = QLineEdit(); linkurl.setPlaceholderText('https://example.org  (used if no page is chosen)')
        imgname = QLabel('No picture chosen'); pickbtn = QPushButton('Choose Picture…')
        cur = {'img': None}
        def set_imgname():
            k = cur['img']
            imgname.setText(self.site.get('assetnames', {}).get(k, 'Picture set') if k else 'No picture chosen')
        def pick_img():
            pth, _ = QFileDialog.getOpenFileName(dlg, 'Slide picture', os.path.expanduser('~/Pictures'),
                                                 'Pictures (*.png *.jpg *.jpeg *.gif *.webp)')
            if pth:
                uri = self.picture_uri(pth)
                if uri:
                    k = add_asset(self.site, uri); self.site.setdefault('assetnames', {})[k] = os.path.basename(pth)
                    cur['img'] = k; set_imgname()
        pickbtn.clicked.connect(pick_img)
        imgrow = QHBoxLayout(); imgrow.addWidget(imgname, 1); imgrow.addWidget(pickbtn)
        imgw = QWidget(); imgw.setLayout(imgrow)
        pform.addRow('Picture:', imgw); pform.addRow('Heading:', heading); pform.addRow('Caption:', caption)
        pform.addRow('Button text:', btn); pform.addRow('Button → page:', linkpg); pform.addRow('Button → URL:', linkurl)
        panel.setEnabled(False)
        active = {'i': -1}
        def save_active():
            i = active['i']
            if not (0 <= i < len(slides)): return
            L = ''
            if linkpg.currentData(): L = 'wcpage:' + linkpg.currentData()
            elif linkurl.text().strip(): L = linkurl.text().strip()
            slides[i] = dict(image=cur['img'], heading=heading.text(), caption=caption.toPlainText(),
                             btn=btn.text().strip(), link=L)
            lst.item(i).setText(f'{i + 1}. ' + (slides[i]['heading'] or slides[i]['btn'] or 'Slide'))
        def load_slide(i):
            active['i'] = i
            if not (0 <= i < len(slides)):
                panel.setEnabled(False); return
            panel.setEnabled(True); s = slides[i]
            cur['img'] = s.get('image'); set_imgname()
            heading.setText(s.get('heading', '')); caption.setPlainText(s.get('caption', '')); btn.setText(s.get('btn', ''))
            L = s.get('link') or ''
            if isinstance(L, str) and L.startswith('wcpage:'):
                linkpg.setCurrentIndex(max(0, linkpg.findData(L[7:]))); linkurl.setText('')
            else:
                linkpg.setCurrentIndex(0); linkurl.setText(L if isinstance(L, str) else '')
        def on_row(new_row):
            # Persist edits to the slide we are leaving before showing the new one.
            if active['i'] != new_row:
                save_active()
            load_slide(new_row)
        lst.currentRowChanged.connect(on_row)
        for i, s in enumerate(slides):
            lst.addItem(f'{i + 1}. ' + (s.get('heading') or s.get('btn') or 'Slide'))
        row = QHBoxLayout(); lay.addLayout(row)
        def renumber():
            for i in range(lst.count()):
                lst.item(i).setText(f'{i + 1}. ' + (slides[i]['heading'] or slides[i]['btn'] or 'Slide'))
        def add_slide():
            save_active(); slides.append(copy.deepcopy(SLIDE_DEF))
            lst.addItem(f'{lst.count() + 1}. Slide'); lst.setCurrentRow(lst.count() - 1)
        def del_slide():
            save_active(); i = lst.currentRow()
            if 0 <= i < len(slides):
                slides.pop(i); lst.takeItem(i); renumber()
                active['i'] = -1; load_slide(lst.currentRow())
        def mv(d):
            save_active(); i = lst.currentRow(); j = i + d
            if 0 <= i < len(slides) and 0 <= j < len(slides):
                slides[i], slides[j] = slides[j], slides[i]
                it = lst.takeItem(i); lst.insertItem(j, it); lst.setCurrentRow(j); renumber()
        for text, ic, fn in (('Add Slide', 'list-add', add_slide), ('Remove', 'list-remove', del_slide),
                             ('Up', 'go-up', lambda: mv(-1)), ('Down', 'go-down', lambda: mv(1))):
            b = QPushButton(ticon([ic], ''), text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        # global options
        opt = QFormLayout(); lay.addLayout(opt)
        auto = QCheckBox('Advance slides automatically'); auto.setChecked(o.get('auto', True))
        iv = QDoubleSpinBox(); iv.setRange(1, 60); iv.setSuffix(' s'); iv.setValue(o.get('interval', 5))
        arrows = QCheckBox('Show prev / next arrows'); arrows.setChecked(o.get('arrows', True))
        dots = QCheckBox('Show dots'); dots.setChecked(o.get('dots', True))
        ovr = QSpinBox(); ovr.setRange(0, 90); ovr.setSuffix(' %'); ovr.setValue(int(o.get('overlay', 40)))
        acc = [o.get('accent', '#2a7d6b')]; accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#2a7d6b'), 'Button colour')
        ink = [o.get('ink', '#ffffff')]; inkb = ColorButton(ink[0], lambda c: ink.__setitem__(0, c or '#ffffff'), 'Text colour')
        full = QCheckBox('Full width (span the whole browser)'); full.setChecked(bool(o.get('full')))
        trans = QComboBox(); trans.addItems(['Slide', 'Blind (cross-fade)'])
        trans.setCurrentIndex(1 if o.get('trans') == 'blind' else 0)
        opt.addRow('', auto); opt.addRow('Each slide for:', iv); opt.addRow('', arrows); opt.addRow('', dots)
        opt.addRow('', full); opt.addRow('Transition:', trans)
        opt.addRow('Image darkening:', ovr); opt.addRow('Button colour:', accb); opt.addRow('Text colour:', inkb)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if slides: lst.setCurrentRow(0)
        else: QTimer.singleShot(0, add_slide)
        if dlg.exec():
            save_active()
            self.commit()
            o['slides'] = slides
            o.update(auto=auto.isChecked(), interval=iv.value(), arrows=arrows.isChecked(),
                     dots=dots.isChecked(), overlay=ovr.value(), accent=acc[0], ink=ink[0],
                     full=full.isChecked(), trans='blind' if trans.currentIndex() == 1 else 'slide')
            self.refresh()

    def paypal_dialog(self, o):
        from PySide6.QtWidgets import QComboBox
        mode = QComboBox(); [mode.addItem(lbl, mid) for mid, lbl, _ in PAYPAL_MODES]
        mode.setCurrentIndex(max(0, next((i for i, (mid, *_) in enumerate(PAYPAL_MODES) if mid == o.get('mode', 'buynow')), 0)))
        biz = QLineEdit(o.get('business', '')); biz.setPlaceholderText('you@example.com  (your PayPal account email)')
        hosted = QLineEdit(o.get('hosted', '')); hosted.setPlaceholderText('optional — a PayPal hosted button ID')
        item = QLineEdit(o.get('item', 'Item'))
        amount = QLineEdit(o.get('amount', '9.99')); amount.setPlaceholderText('e.g. 9.99  (blank on Donate = let the donor choose)')
        cur = QComboBox(); cur.addItems(PAYPAL_CURRENCIES)
        cur.setCurrentIndex(max(0, PAYPAL_CURRENCIES.index(o.get('currency', 'GBP')) if o.get('currency', 'GBP') in PAYPAL_CURRENCIES else 0))
        note = QLabel('Enter either your PayPal email (with an item and price) or a PayPal hosted-button ID. '
                      'The button publishes as PayPal’s own secure hosted form — payments go straight to '
                      'PayPal, with no server of your own.'); note.setWordWrap(True); note.setStyleSheet('color:palette(placeholder-text)')
        def upd():
            has_hosted = bool(hosted.text().strip())
            for w in (biz, item, amount, cur): w.setEnabled(not has_hosted)
        hosted.textChanged.connect(lambda *_: upd()); upd()
        dlg = form_dialog(self, 'PayPal Button',
                          [('Button type:', mode), ('PayPal email:', biz), ('Hosted button ID:', hosted),
                           ('Item name:', item), ('Price / amount:', amount), ('Currency:', cur)], note)
        if dlg.exec():
            self.commit()
            o.update(mode=mode.currentData(), business=biz.text().strip(), hosted=hosted.text().strip(),
                     item=item.text().strip() or 'Item', amount=amount.text().strip(), currency=cur.currentText())
            self.refresh()

    # ----------------------------------------------- Interactive add-ons (v1.18)
    def rotator_dialog(self, o):
        from PySide6.QtWidgets import QComboBox, QDoubleSpinBox
        phrases = QPlainTextEdit('\n'.join(o.get('phrases', []))); phrases.setMinimumHeight(120)
        pre = QLineEdit(o.get('prefix', '')); suf = QLineEdit(o.get('suffix', ''))
        eff = QComboBox(); eff.addItems(['Fade', 'Slide up'])
        eff.setCurrentIndex(0 if o.get('effect', 'fade') == 'fade' else 1)
        iv = QDoubleSpinBox(); iv.setRange(0.4, 20); iv.setSingleStep(.1); iv.setSuffix(' s'); iv.setValue(o.get('interval', 2.2))
        acc = [o.get('accent', '#2a7d6b')]; accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#2a7d6b'), 'Rotating-word colour')
        dlg = form_dialog(self, 'Text Rotator',
                          [('Phrases (one per line):', phrases), ('Fixed text before:', pre),
                           ('Fixed text after:', suf), ('Effect:', eff), ('Change every:', iv),
                           ('Word colour:', accb)],
                          QLabel('The heading cycles through your phrases. The fixed text stays put; '
                                 'only the coloured word changes. Published as self-contained HTML/JS; '
                                 'frozen for visitors who prefer reduced motion.'))
        if dlg.exec():
            self.commit()
            o['phrases'] = [x.strip() for x in phrases.toPlainText().splitlines() if x.strip()] or ['Design']
            o['prefix'] = pre.text(); o['suffix'] = suf.text()
            o['effect'] = 'fade' if eff.currentIndex() == 0 else 'slide'
            o['interval'] = iv.value(); o['accent'] = acc[0]
            self.refresh()

    def accordion_dialog(self, o):
        from PySide6.QtWidgets import QCheckBox, QWidget
        items = [dict(q=it.get('q', ''), a=it.get('a', '')) for it in (o.get('items') or [])]
        dlg = QDialog(self); dlg.setWindowTitle('Accordion (FAQs)'); dlg.resize(620, 520); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('Each item is a question that expands to show its answer when clicked.'))
        body = QHBoxLayout(); lay.addLayout(body, 1)
        lst = QListWidget(); lst.setMaximumWidth(200); body.addWidget(lst)
        panel = QWidget(); pform = QFormLayout(panel); body.addWidget(panel, 1)
        q = QLineEdit(); a = QPlainTextEdit(); a.setMinimumHeight(140)
        pform.addRow('Question:', q); pform.addRow('Answer:', a); panel.setEnabled(False)
        active = {'i': -1}
        def save_active():
            i = active['i']
            if 0 <= i < len(items):
                items[i] = dict(q=q.text(), a=a.toPlainText())
                lst.item(i).setText(f'{i + 1}. ' + (items[i]['q'] or 'Item'))
        def load(i):
            active['i'] = i
            if not (0 <= i < len(items)): panel.setEnabled(False); return
            panel.setEnabled(True); q.setText(items[i]['q']); a.setPlainText(items[i]['a'])
        def on_row(nr):
            if active['i'] != nr: save_active()
            load(nr)
        lst.currentRowChanged.connect(on_row)
        for i, it in enumerate(items): lst.addItem(f'{i + 1}. ' + (it['q'] or 'Item'))
        row = QHBoxLayout(); lay.addLayout(row)
        def renumber():
            for i in range(lst.count()): lst.item(i).setText(f'{i + 1}. ' + (items[i]['q'] or 'Item'))
        def add_it():
            save_active(); items.append(dict(q='New question', a='')); lst.addItem(f'{lst.count() + 1}. New question'); lst.setCurrentRow(lst.count() - 1)
        def del_it():
            save_active(); i = lst.currentRow()
            if 0 <= i < len(items): items.pop(i); lst.takeItem(i); renumber(); active['i'] = -1; load(lst.currentRow())
        def mv(d):
            save_active(); i = lst.currentRow(); j = i + d
            if 0 <= i < len(items) and 0 <= j < len(items):
                items[i], items[j] = items[j], items[i]; it = lst.takeItem(i); lst.insertItem(j, it); lst.setCurrentRow(j); renumber()
        for text, ic, fn in (('Add', 'list-add', add_it), ('Remove', 'list-remove', del_it), ('Up', 'go-up', lambda: mv(-1)), ('Down', 'go-down', lambda: mv(1))):
            b = QPushButton(ticon([ic], ''), text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        opt = QFormLayout(); lay.addLayout(opt)
        multi = QCheckBox('Allow several open at once (otherwise one at a time)'); multi.setChecked(bool(o.get('multi')))
        openf = QCheckBox('Open the first item to begin with'); openf.setChecked(bool(o.get('openfirst')))
        acc = [o.get('accent', '#2a7d6b')]; accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#2a7d6b'), 'Accent colour')
        opt.addRow('', multi); opt.addRow('', openf); opt.addRow('Accent colour:', accb)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if items: lst.setCurrentRow(0)
        else: QTimer.singleShot(0, add_it)
        if dlg.exec():
            save_active(); self.commit()
            o['items'] = items or [dict(q='Question', a='Answer')]
            o.update(multi=multi.isChecked(), openfirst=openf.isChecked(), accent=acc[0])
            self.refresh()

    def skills_dialog(self, o):
        from PySide6.QtWidgets import QCheckBox, QSpinBox, QWidget
        bars = [dict(label=b.get('label', ''), pct=int(b.get('pct', 0))) for b in (o.get('bars') or [])]
        dlg = QDialog(self); dlg.setWindowTitle('Skills Chart'); dlg.resize(560, 480); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('Each bar has a label and a percentage. Bars fill from zero when scrolled into view.'))
        body = QHBoxLayout(); lay.addLayout(body, 1)
        lst = QListWidget(); lst.setMaximumWidth(200); body.addWidget(lst)
        panel = QWidget(); pform = QFormLayout(panel); body.addWidget(panel, 1)
        lab = QLineEdit(); pct = QSpinBox(); pct.setRange(0, 100); pct.setSuffix(' %')
        pform.addRow('Label:', lab); pform.addRow('Value:', pct); panel.setEnabled(False)
        active = {'i': -1}
        def save_active():
            i = active['i']
            if 0 <= i < len(bars):
                bars[i] = dict(label=lab.text(), pct=pct.value())
                lst.item(i).setText(f'{bars[i]["label"] or "Skill"} — {bars[i]["pct"]}%')
        def load(i):
            active['i'] = i
            if not (0 <= i < len(bars)): panel.setEnabled(False); return
            panel.setEnabled(True); lab.setText(bars[i]['label']); pct.setValue(bars[i]['pct'])
        def on_row(nr):
            if active['i'] != nr: save_active()
            load(nr)
        lst.currentRowChanged.connect(on_row)
        for b in bars: lst.addItem(f'{b["label"] or "Skill"} — {b["pct"]}%')
        row = QHBoxLayout(); lay.addLayout(row)
        def add_it():
            save_active(); bars.append(dict(label='Skill', pct=70)); lst.addItem('Skill — 70%'); lst.setCurrentRow(lst.count() - 1)
        def del_it():
            save_active(); i = lst.currentRow()
            if 0 <= i < len(bars): bars.pop(i); lst.takeItem(i); active['i'] = -1; load(lst.currentRow())
        def mv(d):
            save_active(); i = lst.currentRow(); j = i + d
            if 0 <= i < len(bars) and 0 <= j < len(bars):
                bars[i], bars[j] = bars[j], bars[i]; it = lst.takeItem(i); lst.insertItem(j, it); lst.setCurrentRow(j)
        for text, ic, fn in (('Add', 'list-add', add_it), ('Remove', 'list-remove', del_it), ('Up', 'go-up', lambda: mv(-1)), ('Down', 'go-down', lambda: mv(1))):
            b = QPushButton(ticon([ic], ''), text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        opt = QFormLayout(); lay.addLayout(opt)
        showp = QCheckBox('Show the percentage'); showp.setChecked(o.get('showpct', True))
        ht = QSpinBox(); ht.setRange(6, 60); ht.setSuffix(' px'); ht.setValue(int(o.get('height', 18)))
        acc = [o.get('accent', '#2a7d6b')]; accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#2a7d6b'), 'Bar colour')
        trk = [o.get('track', '#e4e9ec')]; trkb = ColorButton(trk[0], lambda c: trk.__setitem__(0, c or '#e4e9ec'), 'Track colour')
        opt.addRow('', showp); opt.addRow('Bar height:', ht); opt.addRow('Bar colour:', accb); opt.addRow('Track colour:', trkb)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if bars: lst.setCurrentRow(0)
        else: QTimer.singleShot(0, add_it)
        if dlg.exec():
            save_active(); self.commit()
            o['bars'] = bars or [dict(label='Skill', pct=70)]
            o.update(showpct=showp.isChecked(), height=ht.value(), accent=acc[0], track=trk[0])
            self.refresh()

    def imgzoom_dialog(self, o):
        from PySide6.QtWidgets import QComboBox, QDoubleSpinBox
        chosen = [o.get('src')]
        pick = QPushButton('Choose Picture…')
        name = QLabel(self.site.get('assetnames', {}).get(chosen[0], 'Picture set') if chosen[0] else 'No picture chosen')
        def choose():
            uri = self._load_image_uri('Choose the picture to magnify')
            if uri:
                chosen[0] = add_asset(self.site, uri); name.setText('Picture set')
        pick.clicked.connect(choose)
        prow = QHBoxLayout(); prow.addWidget(name, 1); prow.addWidget(pick); pw = QWidget(); pw.setLayout(prow)
        mode = QComboBox(); mode.addItems(['Lens (magnifying loupe)', 'Zoom (scale whole image)'])
        mode.setCurrentIndex(0 if o.get('mode', 'lens') == 'lens' else 1)
        z = QDoubleSpinBox(); z.setRange(1.2, 6); z.setSingleStep(.1); z.setSuffix('×'); z.setValue(o.get('zoom', 2.4))
        dlg = form_dialog(self, 'Image Zoom', [('Picture:', pw), ('Style:', mode), ('Magnification:', z)],
                          QLabel('Shows a magnified region as the visitor hovers (or touches on mobile). '
                                 'Great for product and detail shots.'))
        if dlg.exec():
            self.commit()
            o['src'] = chosen[0]; o['mode'] = 'lens' if mode.currentIndex() == 0 else 'zoom'; o['zoom'] = z.value()
            self.refresh()

    def spin360_dialog(self, o):
        from PySide6.QtWidgets import QCheckBox, QSpinBox
        frames = list(o.get('frames') or [])
        dlg = QDialog(self); dlg.setWindowTitle('360° Image Viewer'); dlg.resize(560, 460); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('Add the frames in rotation order (e.g. a turntable sequence). '
                             'Visitors drag left/right to rotate the product.'))
        lst = QListWidget(); lst.setIconSize(QSize(80, 60)); lst.setDragDropMode(QAbstractItemView.InternalMove); lay.addWidget(lst)
        def add_item(key):
            pm = pixmap_for(self.site, key)
            it = QListWidgetItem(QIcon(pm.scaled(80, 60, Qt.KeepAspectRatio, Qt.SmoothTransformation)) if pm else QIcon(),
                                 self.site.get('assetnames', {}).get(key, 'Frame'))
            it.setData(Qt.UserRole, key); lst.addItem(it)
        for k in frames: add_item(k)
        row = QHBoxLayout(); lay.addLayout(row)
        def add():
            paths, _ = QFileDialog.getOpenFileNames(dlg, 'Add frames', os.path.expanduser('~/Pictures'),
                                                    'Pictures (*.png *.jpg *.jpeg *.gif *.webp)')
            for pth in paths:
                uri = self.picture_uri(pth)
                if uri:
                    key = add_asset(self.site, uri); self.site.setdefault('assetnames', {})[key] = os.path.basename(pth); add_item(key)
        def remove():
            for it in lst.selectedItems(): lst.takeItem(lst.row(it))
        for text, icon, fn in (('Add Frames…', 'list-add', add), ('Remove', 'list-remove', remove)):
            b = QPushButton(ticon([icon], ''), text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        opt = QFormLayout(); lay.addLayout(opt)
        auto = QCheckBox('Auto-spin when idle'); auto.setChecked(bool(o.get('auto')))
        sp = QSpinBox(); sp.setRange(20, 400); sp.setSuffix(' ms/frame'); sp.setValue(int(o.get('speed', 90)))
        opt.addRow('', auto); opt.addRow('Auto-spin speed:', sp)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if lst.count() == 0: QTimer.singleShot(0, add)
        if dlg.exec():
            self.commit()
            o['frames'] = [lst.item(i).data(Qt.UserRole) for i in range(lst.count())]
            o['auto'] = auto.isChecked(); o['speed'] = sp.value()
            self.refresh()

    def pageflip_dialog(self, o):
        from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox
        pages = list(o.get('pages') or [])
        dlg = QDialog(self); dlg.setWindowTitle('Page Flip'); dlg.resize(560, 500); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('Add the book / magazine pages in reading order. Visitors turn them with a '
                             '3D page-curl; every page is also in the published markup, so search engines '
                             'see them. Published fully self-contained — no library, no external links.'))
        lst = QListWidget(); lst.setIconSize(QSize(60, 80)); lst.setDragDropMode(QAbstractItemView.InternalMove); lay.addWidget(lst)
        def add_item(key):
            pm = pixmap_for(self.site, key)
            it = QListWidgetItem(QIcon(pm.scaled(60, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation)) if pm else QIcon(),
                                 self.site.get('assetnames', {}).get(key, 'Page'))
            it.setData(Qt.UserRole, key); lst.addItem(it)
        for k in pages: add_item(k)
        row = QHBoxLayout(); lay.addLayout(row)
        def add():
            paths, _ = QFileDialog.getOpenFileNames(dlg, 'Add pages', os.path.expanduser('~/Pictures'),
                                                    'Pictures (*.png *.jpg *.jpeg *.gif *.webp)')
            for pth in paths:
                uri = self.picture_uri(pth)
                if uri:
                    key = add_asset(self.site, uri); self.site.setdefault('assetnames', {})[key] = os.path.basename(pth); add_item(key)
        def remove():
            for it in lst.selectedItems(): lst.takeItem(lst.row(it))
        for text, icon, fn in (('Add Pages…', 'list-add', add), ('Remove', 'list-remove', remove)):
            b = QPushButton(ticon([icon], ''), text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        opt = QFormLayout(); lay.addLayout(opt)
        spread = QComboBox(); spread.addItem('Two-page spread (book)', 'double'); spread.addItem('Single page', 'single')
        spread.setCurrentIndex(0 if o.get('spread', 'double') == 'double' else 1)
        fit = QComboBox()
        for lbl_, val in (('Fit whole page (contain)', 'contain'), ('Fill the frame (cover)', 'cover'), ('Stretch', 'stretch')):
            fit.addItem(lbl_, val)
        fit.setCurrentIndex(['contain', 'cover', 'stretch'].index(o.get('fit', 'contain')) if o.get('fit', 'contain') in ('contain', 'cover', 'stretch') else 0)
        auto = QCheckBox('Turn pages automatically'); auto.setChecked(bool(o.get('auto')))
        sp = QDoubleSpinBox(); sp.setRange(1.0, 30.0); sp.setSingleStep(0.5); sp.setSuffix(' s/turn'); sp.setValue(float(o.get('speed', 5.0)))
        opt.addRow('Layout:', spread); opt.addRow('Page sizing:', fit); opt.addRow('', auto); opt.addRow('Auto-turn speed:', sp)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if lst.count() == 0: QTimer.singleShot(0, add)
        if dlg.exec():
            self.commit()
            o['pages'] = [lst.item(i).data(Qt.UserRole) for i in range(lst.count())]
            o['spread'] = spread.currentData(); o['fit'] = fit.currentData()
            o['auto'] = auto.isChecked(); o['speed'] = sp.value()
            self.refresh()

    # ----------------------------------------------- Interactive add-ons (v1.20)
    def beforeafter_dialog(self, o):
        from PySide6.QtWidgets import QComboBox, QSpinBox, QCheckBox
        before = [o.get('before')]; after = [o.get('after')]
        bb = QPushButton(self.site.get('assetnames', {}).get(before[0], 'Before image set — change…') if before[0] else 'Choose BEFORE image…')
        ab = QPushButton(self.site.get('assetnames', {}).get(after[0], 'After image set — change…') if after[0] else 'Choose AFTER image…')
        def choose(slot, btn, label):
            uri = self._load_image_uri(f'Choose the {label} image')
            if uri:
                slot[0] = add_asset(self.site, uri); btn.setText(f'{label} image set — change…')
        bb.clicked.connect(lambda: choose(before, bb, 'Before'))
        ab.clicked.connect(lambda: choose(after, ab, 'After'))
        orient = QComboBox(); orient.addItem('Horizontal drag (vertical divider)', 'horizontal'); orient.addItem('Vertical drag (horizontal divider)', 'vertical')
        orient.setCurrentIndex(0 if o.get('orient', 'horizontal') == 'horizontal' else 1)
        fit = QComboBox()
        for lbl_, val in (('Fill the frame (cover)', 'cover'), ('Fit whole image (contain)', 'contain'), ('Stretch', 'stretch')):
            fit.addItem(lbl_, val)
        fit.setCurrentIndex(['cover', 'contain', 'stretch'].index(o.get('fit', 'cover')) if o.get('fit', 'cover') in ('cover', 'contain', 'stretch') else 0)
        start = QSpinBox(); start.setRange(0, 100); start.setSuffix(' %'); start.setValue(int(o.get('start', 50)))
        labels = QCheckBox('Show Before / After labels'); labels.setChecked(bool(o.get('labels', True)))
        blab = QLineEdit(o.get('beforelabel', 'Before')); alab = QLineEdit(o.get('afterlabel', 'After'))
        acc = [o.get('accent', '#ffffff')]; accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#ffffff'), 'Divider colour')
        dlg = form_dialog(self, 'Before / After',
                          [('Before image:', bb), ('After image:', ab), ('Drag direction:', orient),
                           ('Image sizing:', fit), ('Start position:', start), ('', labels),
                           ('Before label:', blab), ('After label:', alab), ('Divider colour:', accb)],
                          QLabel('Two images stacked; visitors drag the divider to wipe between them. '
                                 'Works with mouse and touch. Published fully self-contained; a no-JS '
                                 'visitor sees the "after" image.'))
        if dlg.exec():
            self.commit()
            o['before'] = before[0] if before[0] in self.site.get('assets', {}) else None
            o['after'] = after[0] if after[0] in self.site.get('assets', {}) else None
            o.update(orient=orient.currentData(), fit=fit.currentData(), start=start.value(),
                     labels=labels.isChecked(), beforelabel=blab.text() or 'Before',
                     afterlabel=alab.text() or 'After', accent=acc[0])
            self.refresh()

    def lbgallery_dialog(self, o):
        from PySide6.QtWidgets import QCheckBox, QSpinBox
        images = list(o.get('images') or []); caps = dict(o.get('captions') or {})
        dlg = QDialog(self); dlg.setWindowTitle('Lightbox Gallery'); dlg.resize(600, 540); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('A thumbnail grid. Clicking a thumbnail opens the full picture in a '
                             'full-screen overlay with prev/next arrows and keyboard support. Give '
                             'each picture an optional caption. Published fully self-contained.'))
        lst = QListWidget(); lst.setIconSize(QSize(80, 60)); lst.setDragDropMode(QAbstractItemView.InternalMove); lay.addWidget(lst)
        def add_item(key):
            pm = pixmap_for(self.site, key)
            it = QListWidgetItem(QIcon(pm.scaled(80, 60, Qt.KeepAspectRatio, Qt.SmoothTransformation)) if pm else QIcon(),
                                 caps.get(key, '') or self.site.get('assetnames', {}).get(key, 'Image'))
            it.setData(Qt.UserRole, key); it.setFlags(it.flags() | Qt.ItemIsEditable); lst.addItem(it)
        for k in images: add_item(k)
        lay.addWidget(QLabel('Double-click a row to edit its caption.'))
        row = QHBoxLayout(); lay.addLayout(row)
        def add():
            paths, _ = QFileDialog.getOpenFileNames(dlg, 'Add images', os.path.expanduser('~/Pictures'),
                                                    'Pictures (*.png *.jpg *.jpeg *.gif *.webp)')
            for pth in paths:
                uri = self.picture_uri(pth)
                if uri:
                    key = add_asset(self.site, uri); self.site.setdefault('assetnames', {})[key] = os.path.basename(pth); add_item(key)
        def remove():
            for it in lst.selectedItems(): lst.takeItem(lst.row(it))
        for text, icon, fn in (('Add Images…', 'list-add', add), ('Remove', 'list-remove', remove)):
            b = QPushButton(ticon([icon], ''), text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        opt = QFormLayout(); lay.addLayout(opt)
        cols = QSpinBox(); cols.setRange(1, 8); cols.setValue(int(o.get('cols', 3)))
        gap = QSpinBox(); gap.setRange(0, 40); gap.setSuffix(' px'); gap.setValue(int(o.get('gap', 8)))
        showcaps = QCheckBox('Show captions in the overlay'); showcaps.setChecked(bool(o.get('showcaps', True)))
        strip = QCheckBox('Show a thumbnail strip in the overlay'); strip.setChecked(bool(o.get('strip', True)))
        acc = [o.get('accent', '#2a7d6b')]; accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#2a7d6b'), 'Accent colour')
        opt.addRow('Columns:', cols); opt.addRow('Gap:', gap); opt.addRow('', showcaps); opt.addRow('', strip); opt.addRow('Accent colour:', accb)
        bbx = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bbx.accepted.connect(dlg.accept); bbx.rejected.connect(dlg.reject); lay.addWidget(bbx)
        if lst.count() == 0: QTimer.singleShot(0, add)
        if dlg.exec():
            self.commit()
            keys = [lst.item(i).data(Qt.UserRole) for i in range(lst.count())]
            newcaps = {}
            for i in range(lst.count()):
                it = lst.item(i); k = it.data(Qt.UserRole)
                txt = it.text().strip()
                if txt and txt != self.site.get('assetnames', {}).get(k, ''): newcaps[k] = txt
            o['images'] = keys; o['captions'] = newcaps
            o.update(cols=cols.value(), gap=gap.value(), showcaps=showcaps.isChecked(),
                     strip=strip.isChecked(), accent=acc[0])
            self.refresh()

    def tabs_dialog(self, o):
        from PySide6.QtWidgets import QComboBox, QWidget
        tabs = [dict(title=t.get('title', ''), body=t.get('body', '')) for t in (o.get('tabs') or [])]
        dlg = QDialog(self); dlg.setWindowTitle('Feature Tabs'); dlg.resize(640, 540); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('A tabbed content panel. Each tab has a title and body text (basic HTML '
                             'allowed, e.g. <b>…</b>, <p>…</p>). Published keyboard-accessible; a no-JS '
                             'visitor sees every pane stacked with its heading.'))
        body = QHBoxLayout(); lay.addLayout(body, 1)
        lst = QListWidget(); lst.setMaximumWidth(200); body.addWidget(lst)
        panel = QWidget(); pform = QFormLayout(panel); body.addWidget(panel, 1)
        title = QLineEdit(); text = QPlainTextEdit(); text.setMinimumHeight(180)
        pform.addRow('Tab title:', title); pform.addRow('Body:', text); panel.setEnabled(False)
        active_e = {'i': -1}
        def save_active():
            i = active_e['i']
            if 0 <= i < len(tabs):
                tabs[i] = dict(title=title.text(), body=text.toPlainText())
                lst.item(i).setText(f'{i + 1}. ' + (tabs[i]['title'] or 'Tab'))
        def load(i):
            active_e['i'] = i
            if not (0 <= i < len(tabs)): panel.setEnabled(False); return
            panel.setEnabled(True); title.setText(tabs[i]['title']); text.setPlainText(tabs[i]['body'])
        def on_row(nr):
            if active_e['i'] != nr: save_active()
            load(nr)
        lst.currentRowChanged.connect(on_row)
        for i, t in enumerate(tabs): lst.addItem(f'{i + 1}. ' + (t['title'] or 'Tab'))
        row = QHBoxLayout(); lay.addLayout(row)
        def renumber():
            for i in range(lst.count()): lst.item(i).setText(f'{i + 1}. ' + (tabs[i]['title'] or 'Tab'))
        def add_it():
            save_active(); tabs.append(dict(title='New tab', body='')); lst.addItem(f'{lst.count() + 1}. New tab'); lst.setCurrentRow(lst.count() - 1)
        def del_it():
            save_active(); i = lst.currentRow()
            if 0 <= i < len(tabs): tabs.pop(i); lst.takeItem(i); renumber(); active_e['i'] = -1; load(lst.currentRow())
        def mv(d):
            save_active(); i = lst.currentRow(); j = i + d
            if 0 <= i < len(tabs) and 0 <= j < len(tabs):
                tabs[i], tabs[j] = tabs[j], tabs[i]; it = lst.takeItem(i); lst.insertItem(j, it); lst.setCurrentRow(j); renumber()
        for text_, ic, fn in (('Add', 'list-add', add_it), ('Remove', 'list-remove', del_it), ('Up', 'go-up', lambda: mv(-1)), ('Down', 'go-down', lambda: mv(1))):
            b = QPushButton(ticon([ic], ''), text_); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        opt = QFormLayout(); lay.addLayout(opt)
        orient = QComboBox(); orient.addItem('Tabs on top', 'top'); orient.addItem('Tabs on the side', 'side')
        orient.setCurrentIndex(0 if o.get('orient', 'top') == 'top' else 1)
        acc = [o.get('accent', '#2a7d6b')]; accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#2a7d6b'), 'Active-tab colour')
        opt.addRow('Layout:', orient); opt.addRow('Active-tab colour:', accb)
        bbx = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bbx.accepted.connect(dlg.accept); bbx.rejected.connect(dlg.reject); lay.addWidget(bbx)
        if tabs: lst.setCurrentRow(0)
        else: QTimer.singleShot(0, add_it)
        if dlg.exec():
            save_active(); self.commit()
            o['tabs'] = tabs or [dict(title='Tab one', body='')]
            o['active'] = min(o.get('active', 0), len(o['tabs']) - 1)
            o.update(orient=orient.currentData(), accent=acc[0])
            self.refresh()

    def ticker_dialog(self, o):
        from PySide6.QtWidgets import QComboBox, QSpinBox, QCheckBox, QWidget
        items = [dict(text=it.get('text', ''), href=it.get('href', '')) if isinstance(it, dict) else dict(text=str(it), href='')
                 for it in (o.get('items') or [])]
        dlg = QDialog(self); dlg.setWindowTitle('News Ticker'); dlg.resize(600, 500); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('A horizontal scrolling strip of headlines, each optionally linking somewhere. '
                             'Published as a self-contained CSS/JS marquee; visitors who prefer reduced '
                             'motion see a static list instead.'))
        body = QHBoxLayout(); lay.addLayout(body, 1)
        lst = QListWidget(); lst.setMaximumWidth(220); body.addWidget(lst)
        panel = QWidget(); pform = QFormLayout(panel); body.addWidget(panel, 1)
        htext = QLineEdit(); href = QLineEdit(); href.setPlaceholderText('optional https://… or leave blank')
        pform.addRow('Headline:', htext); pform.addRow('Link → URL:', href); panel.setEnabled(False)
        active_e = {'i': -1}
        def save_active():
            i = active_e['i']
            if 0 <= i < len(items):
                items[i] = dict(text=htext.text(), href=href.text().strip())
                lst.item(i).setText(f'{i + 1}. ' + (items[i]['text'] or 'Headline'))
        def load(i):
            active_e['i'] = i
            if not (0 <= i < len(items)): panel.setEnabled(False); return
            panel.setEnabled(True); htext.setText(items[i]['text']); href.setText(items[i].get('href', ''))
        def on_row(nr):
            if active_e['i'] != nr: save_active()
            load(nr)
        lst.currentRowChanged.connect(on_row)
        for i, it in enumerate(items): lst.addItem(f'{i + 1}. ' + (it['text'] or 'Headline'))
        row = QHBoxLayout(); lay.addLayout(row)
        def renumber():
            for i in range(lst.count()): lst.item(i).setText(f'{i + 1}. ' + (items[i]['text'] or 'Headline'))
        def add_it():
            save_active(); items.append(dict(text='New headline', href='')); lst.addItem(f'{lst.count() + 1}. New headline'); lst.setCurrentRow(lst.count() - 1)
        def del_it():
            save_active(); i = lst.currentRow()
            if 0 <= i < len(items): items.pop(i); lst.takeItem(i); renumber(); active_e['i'] = -1; load(lst.currentRow())
        def mv(d):
            save_active(); i = lst.currentRow(); j = i + d
            if 0 <= i < len(items) and 0 <= j < len(items):
                items[i], items[j] = items[j], items[i]; it = lst.takeItem(i); lst.insertItem(j, it); lst.setCurrentRow(j); renumber()
        for text_, ic, fn in (('Add', 'list-add', add_it), ('Remove', 'list-remove', del_it), ('Up', 'go-up', lambda: mv(-1)), ('Down', 'go-down', lambda: mv(1))):
            b = QPushButton(ticon([ic], ''), text_); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        opt = QFormLayout(); lay.addLayout(opt)
        label = QLineEdit(o.get('label', 'NEWS')); label.setPlaceholderText('leave blank for no label')
        speed = QSpinBox(); speed.setRange(5, 300); speed.setSuffix(' px/s'); speed.setValue(int(o.get('speed', 40)))
        direction = QComboBox(); direction.addItem('Scroll left', 'left'); direction.addItem('Scroll right', 'right')
        direction.setCurrentIndex(0 if o.get('direction', 'left') == 'left' else 1)
        pause = QCheckBox('Pause when the visitor hovers'); pause.setChecked(bool(o.get('pause', True)))
        acc = [o.get('accent', '#2a7d6b')]; accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#2a7d6b'), 'Label colour')
        opt.addRow('Left label:', label); opt.addRow('Speed:', speed); opt.addRow('Direction:', direction); opt.addRow('', pause); opt.addRow('Label colour:', accb)
        bbx = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bbx.accepted.connect(dlg.accept); bbx.rejected.connect(dlg.reject); lay.addWidget(bbx)
        if items: lst.setCurrentRow(0)
        else: QTimer.singleShot(0, add_it)
        if dlg.exec():
            save_active(); self.commit()
            o['items'] = items or [dict(text='Headline', href='')]
            o.update(label=label.text(), speed=speed.value(), direction=direction.currentData(),
                     pause=pause.isChecked(), accent=acc[0])
            self.refresh()

    def videoplayer_dialog(self, o):
        from PySide6.QtWidgets import QCheckBox
        chosen = [o.get('src', '')]
        pick = QPushButton(self.site.get('assetnames', {}).get(chosen[0], 'Choose video file…') if chosen[0] else 'Choose video file…')
        url = QLineEdit(o.get('url', '')); url.setPlaceholderText('…or paste a video URL (mp4/webm)')
        def choose():
            path, _ = QFileDialog.getOpenFileName(self, 'Choose video', os.path.expanduser('~'),
                                                  'Video (*.mp4 *.webm *.ogv *.mov);;All files (*)')
            if not path: return
            with open(path, 'rb') as fh: data = fh.read()
            ext = os.path.splitext(path)[1].lower().lstrip('.')
            mime = {'mp4': 'mp4', 'webm': 'webm', 'ogv': 'ogg', 'mov': 'quicktime'}.get(ext, ext)
            key = add_asset(self.site, f'data:video/{mime};base64,' + base64.b64encode(data).decode())
            self.site.setdefault('assetnames', {})[key] = os.path.basename(path)
            chosen[0] = key; pick.setText(os.path.basename(path)); url.clear()
        pick.clicked.connect(choose)
        poster = [o.get('poster')]
        pbtn = QPushButton('Choose poster image…' if not poster[0] else 'Poster set — change…')
        def choose_poster():
            uri = self._load_image_uri('Choose the poster / fallback image')
            if uri: poster[0] = add_asset(self.site, uri); pbtn.setText('Poster set — change…')
        pbtn.clicked.connect(choose_poster)
        controls = QCheckBox('Show player controls'); controls.setChecked(bool(o.get('controls', True)))
        autoplay = QCheckBox('Autoplay (muted)'); autoplay.setChecked(bool(o.get('autoplay')))
        loop = QCheckBox('Loop'); loop.setChecked(bool(o.get('loop')))
        responsive = QCheckBox('Responsive 16:9 (scales to fit width)'); responsive.setChecked(bool(o.get('responsive', True)))
        dlg = form_dialog(self, 'Video Player',
                          [('Video file:', pick), ('…or video URL:', url), ('Poster image:', pbtn),
                           ('', controls), ('', autoplay), ('', loop), ('', responsive)],
                          QLabel('A standard HTML5 video player with native controls — no Flash, no '
                                 'external player library. The poster shows before play. Published fully '
                                 'self-contained (embedded files are copied into the site).'))
        if dlg.exec():
            self.commit()
            o['src'] = chosen[0] if chosen[0] in self.site.get('assets', {}) else ''
            o['url'] = url.text().strip(); o['poster'] = poster[0]
            o.update(controls=controls.isChecked(), autoplay=autoplay.isChecked(),
                     loop=loop.isChecked(), responsive=responsive.isChecked())
            self.refresh()

    def portfolio_dialog(self, o):
        from PySide6.QtWidgets import QComboBox, QSpinBox, QCheckBox, QWidget
        items = [dict(image=it.get('image'), title=it.get('title', ''), cat=it.get('cat', '')) for it in (o.get('items') or [])]
        dlg = QDialog(self); dlg.setWindowTitle('Portfolio Grid'); dlg.resize(660, 560); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('A responsive image grid with category filter buttons. Give each item a '
                             'picture, a title and a category; the filters are built from the categories. '
                             'Published fully self-contained; a no-JS visitor sees every item.'))
        bodyl = QHBoxLayout(); lay.addLayout(bodyl, 1)
        lst = QListWidget(); lst.setMaximumWidth(220); lst.setIconSize(QSize(60, 46)); bodyl.addWidget(lst)
        panel = QWidget(); pform = QFormLayout(panel); bodyl.addWidget(panel, 1)
        cur = {'img': None}
        imgname = QLabel('No picture chosen'); pickbtn = QPushButton('Choose Picture…')
        def set_imgname():
            k = cur['img']; imgname.setText(self.site.get('assetnames', {}).get(k, 'Picture set') if k else 'No picture chosen')
        def pick_img():
            uri = self._load_image_uri('Item picture')
            if uri:
                k = add_asset(self.site, uri); cur['img'] = k; set_imgname()
        pickbtn.clicked.connect(pick_img)
        imgrow = QHBoxLayout(); imgrow.addWidget(imgname, 1); imgrow.addWidget(pickbtn); imgw = QWidget(); imgw.setLayout(imgrow)
        title = QLineEdit(); cat = QLineEdit(); cat.setPlaceholderText('e.g. Web, Print, Photography')
        pform.addRow('Picture:', imgw); pform.addRow('Title:', title); pform.addRow('Category:', cat); panel.setEnabled(False)
        active_e = {'i': -1}
        def label_for(it): return (it.get('title') or '') + (f'  [{it.get("cat")}]' if it.get('cat') else '') or 'Item'
        def save_active():
            i = active_e['i']
            if 0 <= i < len(items):
                items[i] = dict(image=cur['img'], title=title.text(), cat=cat.text().strip())
                lst.item(i).setText(f'{i + 1}. ' + label_for(items[i]))
        def load(i):
            active_e['i'] = i
            if not (0 <= i < len(items)): panel.setEnabled(False); return
            panel.setEnabled(True); cur['img'] = items[i].get('image'); set_imgname()
            title.setText(items[i].get('title', '')); cat.setText(items[i].get('cat', ''))
        def on_row(nr):
            if active_e['i'] != nr: save_active()
            load(nr)
        lst.currentRowChanged.connect(on_row)
        for i, it in enumerate(items): lst.addItem(f'{i + 1}. ' + label_for(it))
        row = QHBoxLayout(); lay.addLayout(row)
        def renumber():
            for i in range(lst.count()): lst.item(i).setText(f'{i + 1}. ' + label_for(items[i]))
        def add_it():
            save_active(); items.append(dict(image=None, title='New item', cat='')); lst.addItem(f'{lst.count() + 1}. New item'); lst.setCurrentRow(lst.count() - 1)
        def del_it():
            save_active(); i = lst.currentRow()
            if 0 <= i < len(items): items.pop(i); lst.takeItem(i); renumber(); active_e['i'] = -1; load(lst.currentRow())
        def mv(d):
            save_active(); i = lst.currentRow(); j = i + d
            if 0 <= i < len(items) and 0 <= j < len(items):
                items[i], items[j] = items[j], items[i]; it = lst.takeItem(i); lst.insertItem(j, it); lst.setCurrentRow(j); renumber()
        for text_, ic, fn in (('Add', 'list-add', add_it), ('Remove', 'list-remove', del_it), ('Up', 'go-up', lambda: mv(-1)), ('Down', 'go-down', lambda: mv(1))):
            b = QPushButton(ticon([ic], ''), text_); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        opt = QFormLayout(); lay.addLayout(opt)
        cols = QSpinBox(); cols.setRange(1, 8); cols.setValue(int(o.get('cols', 3)))
        gap = QSpinBox(); gap.setRange(0, 40); gap.setSuffix(' px'); gap.setValue(int(o.get('gap', 10)))
        alllabel = QLineEdit(o.get('alllabel', 'All'))
        showtitles = QCheckBox('Show item titles'); showtitles.setChecked(bool(o.get('showtitles', True)))
        uselb = QCheckBox('Open items in a lightbox overlay (otherwise link out)'); uselb.setChecked(bool(o.get('lightbox', True)))
        acc = [o.get('accent', '#2a7d6b')]; accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#2a7d6b'), 'Accent colour')
        opt.addRow('Columns:', cols); opt.addRow('Gap:', gap); opt.addRow('“All” button:', alllabel)
        opt.addRow('', showtitles); opt.addRow('', uselb); opt.addRow('Accent colour:', accb)
        bbx = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bbx.accepted.connect(dlg.accept); bbx.rejected.connect(dlg.reject); lay.addWidget(bbx)
        if items: lst.setCurrentRow(0)
        else: QTimer.singleShot(0, add_it)
        if dlg.exec():
            save_active(); self.commit()
            o['items'] = [it for it in items if it.get('image')]
            o.update(cols=cols.value(), gap=gap.value(), alllabel=alllabel.text() or 'All',
                     showtitles=showtitles.isChecked(), lightbox=uselb.isChecked(), accent=acc[0])
            self.refresh()

    def bgvideo_dialog(self, o):
        from PySide6.QtWidgets import QComboBox, QSpinBox
        chosen = [o.get('src', '')]
        pick = QPushButton(self.site.get('assetnames', {}).get(chosen[0], 'Choose video file…') if chosen[0] else 'Choose video file…')
        url = QLineEdit(o.get('url', '')); url.setPlaceholderText('…or paste a video URL (mp4/webm)')
        def choose():
            path, _ = QFileDialog.getOpenFileName(self, 'Choose background video', os.path.expanduser('~'),
                                                  'Video (*.mp4 *.webm *.ogv *.mov);;All files (*)')
            if not path: return
            with open(path, 'rb') as fh: data = fh.read()
            ext = os.path.splitext(path)[1].lower().lstrip('.')
            mime = {'mp4': 'mp4', 'webm': 'webm', 'ogv': 'ogg', 'mov': 'quicktime'}.get(ext, ext)
            key = add_asset(self.site, f'data:video/{mime};base64,' + base64.b64encode(data).decode())
            self.site.setdefault('assetnames', {})[key] = os.path.basename(path)
            chosen[0] = key; pick.setText(os.path.basename(path)); url.clear()
        pick.clicked.connect(choose)
        poster = [o.get('poster')]
        pbtn = QPushButton('Choose poster image…' if not poster[0] else 'Poster set — change…')
        def choose_poster():
            uri = self._load_image_uri('Choose the poster / fallback image')
            if uri: poster[0] = add_asset(self.site, uri); pbtn.setText('Poster set — change…')
        pbtn.clicked.connect(choose_poster)
        heading = QLineEdit(o.get('heading', '')); caption = QLineEdit(o.get('caption', ''))
        btn = QLineEdit(o.get('btn', '')); btnlink = QLineEdit(o.get('btnlink', '')); btnlink.setPlaceholderText('https://…')
        ov = QSpinBox(); ov.setRange(0, 90); ov.setSuffix(' %'); ov.setValue(int(o.get('overlay', 40)))
        tint = [o.get('tint', '#000000')]; tintb = ColorButton(tint[0], lambda c: tint.__setitem__(0, c or '#000000'), 'Overlay tint')
        ink = [o.get('ink', '#ffffff')]; inkb = ColorButton(ink[0], lambda c: ink.__setitem__(0, c or '#ffffff'), 'Text colour')
        acc = [o.get('accent', '#2a7d6b')]; accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#2a7d6b'), 'Button colour')
        dlg = form_dialog(self, 'Background Video',
                          [('Video file:', pick), ('…or video URL:', url), ('Poster image:', pbtn),
                           ('Heading:', heading), ('Caption:', caption), ('Button text:', btn), ('Button → URL:', btnlink),
                           ('Overlay darkening:', ov), ('Overlay tint:', tintb), ('Text colour:', inkb), ('Button colour:', accb)],
                          QLabel('A muted, looping video fills the section as a background, with your '
                                 'heading/caption/button on top. The poster shows before the video loads '
                                 'and on devices that block autoplay. Published fully self-contained.'))
        if dlg.exec():
            self.commit()
            o['src'] = chosen[0] if chosen[0] in self.site.get('assets', {}) else ''
            o['url'] = url.text().strip(); o['poster'] = poster[0]
            o.update(heading=heading.text(), caption=caption.text(), btn=btn.text().strip(),
                     btnlink=btnlink.text().strip(), overlay=ov.value(), tint=tint[0], ink=ink[0], accent=acc[0])
            self.refresh()

    def popupform_dialog(self, o):
        from PySide6.QtWidgets import QComboBox
        label = QLineEdit(o.get('label', 'Contact us'))
        title = QLineEdit(o.get('title', 'Get in touch'))
        fields = QPlainTextEdit('\n'.join(o.get('fields', []))); fields.setMinimumHeight(110)
        sub = QLineEdit(o.get('submit', 'Send'))
        modes = [('netlify', 'Netlify Forms (recommended when published to Netlify)'),
                 ('formspree', 'Formspree (paste your form endpoint)'),
                 ('email', 'Email the visitor’s own mail app (mailto:)')]
        send = QComboBox(); send.addItems([lbl for _, lbl in modes])
        send.setCurrentIndex(next((i for i, (k, _) in enumerate(modes) if k == o.get('send', 'netlify')), 0))
        fname = QLineEdit(o.get('formname', 'popup-contact'))
        fspree = QLineEdit(o.get('formspree', '')); fspree.setPlaceholderText('https://formspree.io/f/xxxxxxxx')
        email = QLineEdit(o.get('email', '')); email.setPlaceholderText('you@example.com')
        acc = [o.get('accent', '#2a7d6b')]; accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#2a7d6b'), 'Accent colour')
        note = QLabel(); note.setWordWrap(True); note.setStyleSheet('color:palette(placeholder-text)')
        def upd():
            k = modes[send.currentIndex()][0]
            fname.setEnabled(k == 'netlify'); fspree.setEnabled(k == 'formspree'); email.setEnabled(k == 'email')
            note.setText('The form opens in a pop-up dialog and submits the same way as a normal Form object. '
                         'It closes on the backdrop or Esc.')
        send.currentIndexChanged.connect(lambda *_: upd()); upd()
        dlg = form_dialog(self, 'Popup Contact Form',
                          [('Button text:', label), ('Dialog title:', title), ('Fields (one per line):', fields),
                           ('Submit button:', sub), ('When submitted:', send), ('Form name (Netlify):', fname),
                           ('Formspree endpoint:', fspree), ('Send to email:', email), ('Accent colour:', accb)], note)
        if dlg.exec():
            self.commit()
            o['label'] = label.text().strip() or 'Contact us'; o['title'] = title.text().strip() or 'Get in touch'
            o['fields'] = [x.strip() for x in fields.toPlainText().splitlines() if x.strip()] or ['Name', 'Email', 'Message']
            o['submit'] = sub.text() or 'Send'; o['send'] = modes[send.currentIndex()][0]
            o['formname'] = fname.text().strip() or 'popup-contact'; o['formspree'] = fspree.text().strip()
            o['email'] = email.text().strip(); o['accent'] = acc[0]
            self.refresh()

    def backtotop_dialog(self, o):
        from PySide6.QtWidgets import QComboBox, QSpinBox
        pos = QComboBox(); pos.addItems(['Bottom right', 'Bottom left'])
        pos.setCurrentIndex(0 if o.get('pos', 'right') == 'right' else 1)
        after = QSpinBox(); after.setRange(50, 4000); after.setSingleStep(50); after.setSuffix(' px'); after.setValue(int(o.get('after', 400)))
        lab = QLineEdit(o.get('label', '')); lab.setPlaceholderText('leave blank for an ↑ arrow')
        acc = [o.get('accent', '#2a7d6b')]; accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#2a7d6b'), 'Button colour')
        ink = [o.get('ink', '#ffffff')]; inkb = ColorButton(ink[0], lambda c: ink.__setitem__(0, c or '#ffffff'), 'Icon colour')
        dlg = form_dialog(self, 'Back to Top', [('Position:', pos), ('Appear after:', after),
                          ('Label (optional):', lab), ('Button colour:', accb), ('Icon colour:', inkb)],
                          QLabel('A floating button that appears once the visitor scrolls down past the chosen '
                                 'distance, and glides the page back to the top. You can also switch one on '
                                 'for the whole site when you publish.'))
        if dlg.exec():
            self.commit()
            o['pos'] = 'right' if pos.currentIndex() == 0 else 'left'
            o['after'] = after.value(); o['label'] = lab.text().strip(); o['accent'] = acc[0]; o['ink'] = ink[0]
            self.refresh()

    def anim_dialog(self):
        """Set the scroll-into-view animation on the selected object(s). The effect shows in
        Device Preview and in the published site, not on the editor canvas."""
        from PySide6.QtWidgets import QComboBox
        objs = self.sel_objs()
        if not objs: return
        combo = QComboBox(); [combo.addItem(lbl, aid) for aid, lbl in SCROLL_ANIMS]
        cur = (objs[0].get('anim') or '')
        combo.setCurrentIndex(max(0, next((i for i, (aid, _) in enumerate(SCROLL_ANIMS) if aid == cur), 0)))
        dlg = form_dialog(self, 'Animate on Scroll', [('Animation:', combo)],
                          QLabel('The element animates into view as the visitor scrolls down to it — '
                                 'in Device Preview and on the published site. It has no effect on the '
                                 'editor canvas, and is switched off automatically for visitors who '
                                 'prefer reduced motion.'))
        if dlg.exec():
            self.commit()
            aid = combo.currentData()
            for o in objs:
                if aid: o['anim'] = aid
                else: o.pop('anim', None)
            self.refresh()

    def html_dialog(self, o):
        ed = QPlainTextEdit(o.get('code', '')); f = ed.font(); f.setFamily('monospace'); f.setStyleHint(QFont.Monospace); ed.setFont(f)
        dlg = QDialog(self); dlg.setWindowTitle('Edit HTML Fragment'); dlg.resize(620, 400); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('This code is placed into the page exactly as written when you preview or publish.')); lay.addWidget(ed)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if dlg.exec(): self.commit(); o['code'] = ed.toPlainText(); self.refresh()

    def form_dialog(self, o):
        fields = QPlainTextEdit('\n'.join(o.get('fields', []))); fields.setMinimumHeight(140)
        sub = QLineEdit(o.get('submit', 'Send'))
        # How the form actually sends — all three are static-host friendly (no backend to run).
        modes = [('netlify', 'Netlify Forms (recommended — zero setup when published to Netlify)'),
                 ('formspree', 'Formspree (paste your form endpoint)'),
                 ('email', 'Email the visitor’s own mail app (mailto:)')]
        send = QComboBox(); send.addItems([lbl for _, lbl in modes])
        send.setCurrentIndex(next((i for i, (k, _) in enumerate(modes) if k == o.get('send', 'netlify')), 0))
        fname = QLineEdit(o.get('formname', 'contact'))
        fspree = QLineEdit(o.get('formspree', '')); fspree.setPlaceholderText('https://formspree.io/f/xxxxxxxx')
        email = QLineEdit(o.get('email', '')); email.setPlaceholderText('you@example.com')
        note = QLabel(); note.setWordWrap(True); note.setStyleSheet('color:palette(placeholder-text)')
        def upd():
            k = modes[send.currentIndex()][0]
            fname.setEnabled(k == 'netlify'); fspree.setEnabled(k == 'formspree'); email.setEnabled(k == 'email')
            note.setText({
                'netlify': 'Netlify detects the form automatically when you publish to Netlify — nothing else to do. '
                           'Submissions appear in your Netlify dashboard under Forms.',
                'formspree': 'Create a free form at formspree.io, copy its endpoint URL and paste it above. '
                             'Submissions are emailed to you.',
                'email': 'Opens the visitor’s own email program with the answers filled in. Works anywhere, '
                         'but relies on the visitor having email set up.'}[k])
        send.currentIndexChanged.connect(lambda *_: upd()); upd()
        dlg = form_dialog(self, 'Edit Form',
                          [('Fields (one per line):', fields), ('Button text:', sub),
                           ('When submitted:', send), ('Form name (Netlify):', fname),
                           ('Formspree endpoint:', fspree), ('Send to email:', email)], note)
        if dlg.exec():
            self.commit()
            o['fields'] = [x.strip() for x in fields.toPlainText().splitlines() if x.strip()]
            o['submit'] = sub.text() or 'Send'
            o['send'] = modes[send.currentIndex()][0]
            o['formname'] = fname.text().strip() or 'contact'
            o['formspree'] = fspree.text().strip()
            o['email'] = email.text().strip()
            o['h'] = max(o['h'], 60 + 70 * len(o['fields'])); self.refresh()

    def search_dialog(self, o):
        provs = [('google', 'Google'), ('bing', 'Bing'), ('duckduckgo', 'DuckDuckGo')]
        prov = QComboBox(); prov.addItems([lbl for _, lbl in provs])
        prov.setCurrentIndex(next((i for i, (k, _) in enumerate(provs) if k == o.get('provider', 'google')), 0))
        scope = QComboBox(); scope.addItems(['This site only', 'The whole web'])
        scope.setCurrentIndex(0 if o.get('scope', 'site') == 'site' else 1)
        ph = QLineEdit(o.get('placeholder', 'Search this site…'))
        sub = QLineEdit(o.get('submit', 'Search'))
        base = (self.site.get('seo') or {}).get('base_url', '')
        note = QLabel('Visitors type a term and are taken to the chosen search engine — no server needed. '
                      + ('“This site only” restricts results to ' + base + ' (works best once that engine has indexed the site).'
                         if base else 'Set a web address in Settings to enable “this site only” search.'))
        note.setWordWrap(True)
        dlg = form_dialog(self, 'Search Box', [('Search engine:', prov), ('Search scope:', scope),
                          ('Placeholder text:', ph), ('Button label:', sub)], note)
        if dlg.exec():
            self.commit()
            o['provider'] = provs[prov.currentIndex()][0]
            o['scope'] = 'site' if scope.currentIndex() == 0 else 'web'
            o['placeholder'] = ph.text() or 'Search…'
            o['submit'] = sub.text() or 'Search'
            self.refresh()

    @staticmethod
    def _youtube_id(s):
        """Pull the 11-char video id out of any YouTube link (watch, youtu.be, embed, shorts) or a bare id."""
        s = (s or '').strip()
        if re.fullmatch(r'[A-Za-z0-9_-]{11}', s): return s
        m = re.search(r'(?:v=|/embed/|/shorts/|youtu\.be/)([A-Za-z0-9_-]{11})', s)
        return m.group(1) if m else ''

    def youtube_dialog(self, o):
        url = QLineEdit('https://youtu.be/' + o['video'] if o.get('video') else '')
        url.setPlaceholderText('https://www.youtube.com/watch?v=…   or   https://youtu.be/…')
        title = QLineEdit(o.get('title', ''))
        dlg = form_dialog(self, 'YouTube Video', [('YouTube link or ID:', url), ('Title (optional):', title)],
                          QLabel('Paste a YouTube link — the video plays embedded right in the page when published.'))
        if dlg.exec():
            vid = self._youtube_id(url.text())
            if not vid:
                QMessageBox.warning(self, APP, "That doesn't look like a YouTube link, so nothing was changed."); return
            self.commit(); o['video'] = vid; o['title'] = title.text().strip(); self.refresh()

    @staticmethod
    def _vimeo_id(s):
        """Pull the numeric video id out of any Vimeo link (vimeo.com/123, player.vimeo.com/video/123) or a bare id."""
        s = (s or '').strip()
        if re.fullmatch(r'\d{6,}', s): return s
        m = re.search(r'vimeo\.com/(?:video/|channels/[^/]+/|groups/[^/]+/videos/)?(\d{6,})', s)
        return m.group(1) if m else ''

    def vimeo_dialog(self, o):
        url = QLineEdit('https://vimeo.com/' + o['video'] if o.get('video') else '')
        url.setPlaceholderText('https://vimeo.com/123456789   or   player.vimeo.com/video/123456789')
        title = QLineEdit(o.get('title', ''))
        dlg = form_dialog(self, 'Vimeo Video', [('Vimeo link or ID:', url), ('Title (optional):', title)],
                          QLabel('Paste a Vimeo link — the video plays embedded right in the page when published.'))
        if dlg.exec():
            vid = self._vimeo_id(url.text())
            if not vid:
                QMessageBox.warning(self, APP, "That doesn't look like a Vimeo link, so nothing was changed."); return
            self.commit(); o['video'] = vid; o['title'] = title.text().strip(); self.refresh()

    def _choose_audio_asset(self):
        """Pop the file chooser for an audio file; embed it as an asset and return (key, name)
        or (None, None) if cancelled. Shared by the single-track and playlist editors."""
        path, _ = QFileDialog.getOpenFileName(self, 'Choose audio', os.path.expanduser('~'),
                                              'Audio (*.mp3 *.ogg *.wav *.m4a *.aac *.flac);;All files (*)')
        if not path: return None, None
        with open(path, 'rb') as fh: data = fh.read()
        ext = os.path.splitext(path)[1].lower().lstrip('.')
        mime = {'mp3': 'mpeg', 'm4a': 'mp4', 'aac': 'aac', 'ogg': 'ogg', 'wav': 'wav', 'flac': 'flac'}.get(ext, ext)
        key = add_asset(self.site, f'data:audio/{mime};base64,' + base64.b64encode(data).decode())
        self.site.setdefault('assetnames', {})[key] = os.path.basename(path)
        return key, os.path.basename(path)

    def audio_dialog(self, o):
        """Edit the audio player. A PLAYLIST of tracks (title + file/URL) with add/remove/reorder;
        an old single-track doc (src/url/title, no tracks) loads as a one-item list and still
        publishes as a simple one-track player when left with a single track."""
        from PySide6.QtWidgets import QWidget
        # Seed the working list from tracks, else synthesise one from the old src/url/title.
        tracks = [dict(src=tr.get('src', ''), title=tr.get('title', '')) for tr in (o.get('tracks') or [])]
        if not tracks and (o.get('src') or o.get('url') or o.get('title')):
            tracks = [dict(src=(o.get('src') or o.get('url') or ''), title=o.get('title', ''))]
        dlg = QDialog(self); dlg.setWindowTitle('Audio Player / Playlist'); dlg.resize(620, 480); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('An HTML5 audio player. Add one track for a simple player, or several for a '
                             'playlist — visitors click a track to play it and it auto-advances to the next '
                             'when one ends. Choose a file to embed it, or paste a link.'))
        bodyl = QHBoxLayout(); lay.addLayout(bodyl, 1)
        lst = QListWidget(); lst.setMaximumWidth(240); bodyl.addWidget(lst)
        panel = QWidget(); pform = QFormLayout(panel); bodyl.addWidget(panel, 1)
        cur = {'src': ''}
        srcname = QLabel('No file / link'); pickbtn = QPushButton('Choose file…')
        url = QLineEdit(); url.setPlaceholderText('…or paste a URL (mp3/ogg/wav)')
        title = QLineEdit()
        def set_srcname():
            k = cur['src']
            srcname.setText(self.site.get('assetnames', {}).get(k, 'File embedded') if (k and k in self.site.get('assets', {}))
                            else ('No file / link' if not k else 'Link set'))
        def pick_file():
            key, name = self._choose_audio_asset()
            if key: cur['src'] = key; url.clear(); set_srcname()
        pickbtn.clicked.connect(pick_file)
        srow = QHBoxLayout(); srow.addWidget(srcname, 1); srow.addWidget(pickbtn); sw = QWidget(); sw.setLayout(srow)
        pform.addRow('Title:', title); pform.addRow('Audio file:', sw); pform.addRow('…or URL:', url); panel.setEnabled(False)
        def url_changed():
            if url.text().strip(): cur['src'] = url.text().strip(); set_srcname()
        url.textChanged.connect(lambda *_: url_changed())
        active = {'i': -1}
        def label_for(it): return it.get('title') or self.site.get('assetnames', {}).get(it.get('src'), '') or (it.get('src') or 'Track')
        def save_active():
            i = active['i']
            if 0 <= i < len(tracks):
                tracks[i] = dict(src=cur['src'], title=title.text().strip())
                lst.item(i).setText(f'{i + 1}. ' + label_for(tracks[i]))
        def load(i):
            active['i'] = i
            if not (0 <= i < len(tracks)): panel.setEnabled(False); return
            panel.setEnabled(True); it = tracks[i]
            cur['src'] = it.get('src', '')
            k = it.get('src', '')
            if k and k not in self.site.get('assets', {}): url.setText(k)
            else: url.clear()
            set_srcname(); title.setText(it.get('title', ''))
        def on_row(nr):
            if active['i'] != nr: save_active()
            load(nr)
        lst.currentRowChanged.connect(on_row)
        for i, it in enumerate(tracks): lst.addItem(f'{i + 1}. ' + label_for(it))
        row = QHBoxLayout(); lay.addLayout(row)
        def renumber():
            for i in range(lst.count()): lst.item(i).setText(f'{i + 1}. ' + label_for(tracks[i]))
        def add_it():
            save_active(); tracks.append(dict(src='', title='New track')); lst.addItem(f'{lst.count() + 1}. New track'); lst.setCurrentRow(lst.count() - 1)
        def del_it():
            save_active(); i = lst.currentRow()
            if 0 <= i < len(tracks): tracks.pop(i); lst.takeItem(i); renumber(); active['i'] = -1; load(lst.currentRow())
        def mv(d):
            save_active(); i = lst.currentRow(); j = i + d
            if 0 <= i < len(tracks) and 0 <= j < len(tracks):
                tracks[i], tracks[j] = tracks[j], tracks[i]; it = lst.takeItem(i); lst.insertItem(j, it); lst.setCurrentRow(j); renumber()
        for text_, ic, fn in (('Add', 'list-add', add_it), ('Remove', 'list-remove', del_it), ('Up', 'go-up', lambda: mv(-1)), ('Down', 'go-down', lambda: mv(1))):
            b = QPushButton(ticon([ic], ''), text_); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        bbx = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bbx.accepted.connect(dlg.accept); bbx.rejected.connect(dlg.reject); lay.addWidget(bbx)
        if tracks: lst.setCurrentRow(0)
        else: QTimer.singleShot(0, add_it)
        if dlg.exec():
            save_active(); self.commit()
            keep = [t for t in tracks if t.get('src')]
            o['tracks'] = keep
            # Keep the old single fields in sync for a 1-track list so old-doc round-trips stay clean.
            if len(keep) == 1:
                s = keep[0]['src']
                o['src'] = s if s in self.site.get('assets', {}) else ''
                o['url'] = '' if s in self.site.get('assets', {}) else s
                o['title'] = keep[0].get('title', '')
            else:
                o['src'] = ''; o['url'] = ''; o['title'] = ''
            self.refresh()

    def hitcounter_dialog(self, o):
        """Properties for the visitor/hit counter. Honest about what it counts: 'This browser only'
        is a per-device localStorage count; 'Global' uses a free CountAPI-style service (namespace+key)."""
        from PySide6.QtWidgets import QComboBox, QSpinBox
        mode = QComboBox(); mode.addItem('This browser only (private, per-device)', 'local')
        mode.addItem('Global total (free CountAPI service)', 'service')
        mode.setCurrentIndex(1 if o.get('mode') == 'service' else 0)
        label = QLineEdit(o.get('label', 'Visitors: {n}')); label.setPlaceholderText('Visitors: {n}')
        ns = QLineEdit(o.get('namespace', '')); ns.setPlaceholderText('e.g. mysite.com')
        key = QLineEdit(o.get('key', '')); key.setPlaceholderText('e.g. homepage_visits')
        api = QLineEdit(o.get('api', 'https://api.countapi.xyz'))
        digits = QSpinBox(); digits.setRange(0, 12); digits.setValue(int(o.get('digits', 0) or 0))
        acc = [o.get('color', '#2b2b2b')]; accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#2b2b2b'), 'Text colour')
        fill = [o.get('fill', '#eef1f4')]; fillb = ColorButton(fill[0], lambda c: fill.__setitem__(0, c or ''), 'Background')
        note = QLabel()
        def on_mode():
            svc = mode.currentData() == 'service'
            ns.setEnabled(svc); key.setEnabled(svc); api.setEnabled(svc)
            note.setText('Counts a shared TOTAL across all visitors via a free counter service — give it '
                         'a unique namespace and key.' if svc else
                         'Counts visits from THIS browser only (stored on the visitor’s own device). It is '
                         'NOT a global total — each device keeps its own number.')
        mode.currentIndexChanged.connect(lambda *_: on_mode()); on_mode()
        note.setWordWrap(True)
        dlg = form_dialog(self, 'Visitor Counter',
                          [('Counts:', mode), ('Label (use {n}):', label), ('Namespace:', ns), ('Key:', key),
                           ('Service URL:', api), ('Pad to digits:', digits), ('Text colour:', accb), ('Background:', fillb)],
                          note)
        if dlg.exec():
            self.commit()
            o.update(mode=mode.currentData(), label=label.text() or 'Visitors: {n}',
                     namespace=ns.text().strip(), key=key.text().strip(),
                     api=api.text().strip() or 'https://api.countapi.xyz', digits=digits.value(),
                     color=acc[0], fill=fill[0])
            self.refresh()

    def embed_dialog(self):
        """Insert a third-party embed — the static-site alternative to WebPlus 'smart
        objects': comments (Disqus), a mailing-list signup (Mailchimp), a Google Form,
        or any custom HTML/iframe. Drops an HTML-fragment object."""
        from PySide6.QtWidgets import QComboBox, QPlainTextEdit
        PRESETS = [('Comments (Disqus)', 'disqus', 'Your Disqus shortname', 'yoursite'),
                   ('Mailing list (Mailchimp)', 'mailchimp', 'Mailchimp form action URL', ''),
                   ('Form (Google Forms)', 'gform', 'Google Form URL (…/viewform)', ''),
                   ('Custom embed / iframe', 'custom', '', '')]
        kind = QComboBox(); [kind.addItem(p[0]) for p in PRESETS]
        field = QLineEdit()
        code = QPlainTextEdit(); code.setPlaceholderText('Paste full embed HTML / <iframe> here'); code.setFixedHeight(90)
        def on_kind():
            _, k, ph, ex = PRESETS[kind.currentIndex()]
            field.setPlaceholderText(ph)
            if not field.text(): field.setText(ex)
            field.setVisible(k != 'custom'); code.setVisible(k == 'custom')
        kind.currentIndexChanged.connect(lambda *_: on_kind()); on_kind()
        dlg = form_dialog(self, 'Insert Embed', [('Service:', kind), ('Value:', field), ('Custom HTML:', code)],
                          QLabel('Embed a third-party service — comments, a signup form, a Google Form — or paste any\n'
                                 'HTML. These are the static-site alternatives to WebPlus “smart objects”.'))
        if not dlg.exec(): return
        _, k, _, _ = PRESETS[kind.currentIndex()]; val = field.text().strip()
        if k == 'disqus' and val:
            html = (f'<div id="disqus_thread"></div><script>(function(){{var d=document,s=d.createElement("script");'
                    f's.src="https://{esc(val)}.disqus.com/embed.js";s.setAttribute("data-timestamp",+new Date());'
                    f'(d.head||d.body).appendChild(s);}})();</script>')
        elif k == 'mailchimp' and val:
            html = (f'<form action="{esc(val)}" method="post" target="_blank" style="font:inherit;display:flex;gap:8px">'
                    f'<input type="email" name="EMAIL" placeholder="Your email" required style="flex:1;padding:9px">'
                    f'<button type="submit" style="padding:9px 16px">Subscribe</button></form>')
        elif k == 'gform' and val:
            src = val if 'embedded=true' in val else (val + ('&' if '?' in val else '?') + 'embedded=true')
            html = f'<iframe src="{esc(src)}" width="100%" height="560" frameborder="0" style="border:0">Loading…</iframe>'
        else:
            html = code.toPlainText().strip()
        if not html:
            QMessageBox.information(self, APP, 'Nothing to embed — fill in the value or paste HTML.'); return
        self.commit()
        o = mk('html', 60, 60, 480, 320, code=html)
        self.add_object(o); self.refresh()
        self.hint('Embed inserted — preview or publish to see it live.')

    FILL_OBJ = ('shape', 'text', 'picture', 'button')
    FX_OBJ = ('shape', 'text', 'artistic', 'picture', 'button', 'table', 'gallery')

    def effects_dialog(self):
        from PySide6.QtWidgets import QSpinBox, QCheckBox
        objs = [o for o in self.sel_objs() if o['type'] in self.FX_OBJ]
        if not objs: return
        o0 = objs[0]; s0 = o0.get('shadow') or {}; g0 = o0.get('glow') or {}
        s_on = QCheckBox('Enable drop shadow'); s_on.setChecked(bool(o0.get('shadow')))
        sdx = QSpinBox(); sdx.setRange(-100, 100); sdx.setSuffix(' px'); sdx.setValue(int(s0.get('dx', 6)))
        sdy = QSpinBox(); sdy.setRange(-100, 100); sdy.setSuffix(' px'); sdy.setValue(int(s0.get('dy', 6)))
        sbl = QSpinBox(); sbl.setRange(0, 80); sbl.setSuffix(' px'); sbl.setValue(int(s0.get('blur', 8)))
        sop = QSpinBox(); sop.setRange(0, 100); sop.setSuffix(' %'); sop.setValue(int(s0.get('opacity', 45)))
        scol = [s0.get('color', '#000000')]
        scb = ColorButton(scol[0], lambda c: scol.__setitem__(0, c or '#000000'), 'Shadow colour')
        g_on = QCheckBox('Enable outer glow'); g_on.setChecked(bool(o0.get('glow')))
        gbl = QSpinBox(); gbl.setRange(1, 80); gbl.setSuffix(' px'); gbl.setValue(int(g0.get('blur', 12)))
        gop = QSpinBox(); gop.setRange(0, 100); gop.setSuffix(' %'); gop.setValue(int(g0.get('opacity', 70)))
        gcol = [g0.get('color', '#ffd54a')]
        gcb = ColorButton(gcol[0], lambda c: gcol.__setitem__(0, c or '#ffd54a'), 'Glow colour')
        # --- Reflection (mirrored fading copy below the object) ---
        r0 = o0.get('reflect') or {}
        r_on = QCheckBox('Enable reflection'); r_on.setChecked(bool(o0.get('reflect')))
        rop = QSpinBox(); rop.setRange(0, 100); rop.setSuffix(' %'); rop.setValue(int(r0.get('opacity', 50)))
        rfall = QSpinBox(); rfall.setRange(1, 100); rfall.setSuffix(' %'); rfall.setValue(int(r0.get('falloff', 60)))
        rgap = QSpinBox(); rgap.setRange(0, 100); rgap.setSuffix(' px'); rgap.setValue(int(r0.get('gap', 4)))
        # --- Feather (soft-blurred edges) ---
        f0 = o0.get('feather') or {}
        f_on = QCheckBox('Enable feather (soft edge)'); f_on.setChecked(bool(o0.get('feather')))
        frad = QSpinBox(); frad.setRange(1, 60); frad.setSuffix(' px'); frad.setValue(int(f0.get('radius', 6)))
        # --- Bevel / Emboss (approximate inner 3-D edge) ---
        b0 = o0.get('bevel') or {}
        b_on = QCheckBox('Enable bevel / emboss'); b_on.setChecked(bool(o0.get('bevel')))
        bdep = QSpinBox(); bdep.setRange(1, 40); bdep.setSuffix(' px'); bdep.setValue(int(b0.get('depth', 4)))
        bsoft = QSpinBox(); bsoft.setRange(0, 40); bsoft.setSuffix(' px'); bsoft.setValue(int(b0.get('soft', 2)))
        blight = QSpinBox(); blight.setRange(0, 100); blight.setSuffix(' %'); blight.setValue(int(b0.get('light', 70)))
        bdir = QSpinBox(); bdir.setRange(0, 359); bdir.setSuffix(' °'); bdir.setValue(int(b0.get('dir', 135)))
        rows = [('', s_on), ('Offset across:', sdx), ('Offset down:', sdy), ('Shadow blur:', sbl),
                ('Shadow strength:', sop), ('Shadow colour:', scb),
                ('', g_on), ('Glow spread:', gbl), ('Glow strength:', gop), ('Glow colour:', gcb),
                ('', r_on), ('Reflection strength:', rop), ('Reflection fade:', rfall), ('Reflection gap:', rgap),
                ('', f_on), ('Feather radius:', frad),
                ('', b_on), ('Bevel depth:', bdep), ('Bevel softness:', bsoft),
                ('Bevel light:', blight), ('Light direction:', bdir)]
        dlg = form_dialog(self, 'Filter Effects', rows,
                          QLabel('Shadow and glow lift an object off the page; reflection mirrors it below; '
                                 'feather softens the edges; bevel adds a 3-D edge. All preview live. '
                                 'Shadow/glow/reflection/bevel also publish as CSS; feather is print/PDF only.'))
        if not dlg.exec(): return
        self.commit()
        for o in objs:
            if s_on.isChecked():
                o['shadow'] = {'dx': sdx.value(), 'dy': sdy.value(), 'blur': sbl.value(),
                               'opacity': sop.value(), 'color': scol[0]}
            else: o.pop('shadow', None)
            if g_on.isChecked():
                o['glow'] = {'blur': gbl.value(), 'opacity': gop.value(), 'color': gcol[0]}
            else: o.pop('glow', None)
            if r_on.isChecked():
                o['reflect'] = {'opacity': rop.value(), 'falloff': rfall.value(), 'gap': rgap.value()}
            else: o.pop('reflect', None)
            if f_on.isChecked():
                o['feather'] = {'radius': frad.value()}
            else: o.pop('feather', None)
            if b_on.isChecked():
                o['bevel'] = {'depth': bdep.value(), 'soft': bsoft.value(),
                              'light': blight.value(), 'dir': bdir.value()}
            else: o.pop('bevel', None)
        self.refresh()

    def _collect_misspellings(self):
        import html as _h
        sp = spell(); word_re = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?"); res = {}; seen = set()
        for pg in self.site['pages']:
            for o in page_objects(self.site, pg):
                if o.get('type') not in ('text', 'artistic', 'button') or not o.get('html'): continue
                if o['id'] in seen: continue
                seen.add(o['id'])
                text = _h.unescape(re.sub(r'<[^>]+>', ' ', o['html']))
                for m in word_re.finditer(text):
                    w = m.group(0)
                    if not sp.ok(w): res.setdefault(w, []).append(o)
        return res

    def spell_dialog(self):
        from PySide6.QtWidgets import QDialog, QListWidget, QHBoxLayout, QVBoxLayout, QPushButton, QLineEdit
        sp = spell()
        if not sp.ready:
            if QMessageBox.question(self, 'Spell Check', 'No spelling dictionary is installed yet.\n\n'
                    'Download a free English word list now (about 4 MB, one time)?',
                    QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
                return
            QApplication.setOverrideCursor(Qt.WaitCursor); okk = sp.try_download(); QApplication.restoreOverrideCursor()
            if not okk:
                QMessageBox.warning(self, 'Spell Check', 'Could not download a dictionary. Check your internet '
                    'connection, or install one with your package manager (for example hunspell-en_gb).')
                return
        miss = self._collect_misspellings()
        if not miss:
            QMessageBox.information(self, 'Spell Check', 'No misspellings found. ✓'); return
        dlg = QDialog(self); dlg.setWindowTitle('Spell Check'); dlg.resize(500, 340)
        lay = QHBoxLayout(dlg)
        left = QListWidget()
        for w in sorted(miss, key=str.lower): left.addItem(w)
        lay.addWidget(left, 1)
        right = QVBoxLayout(); lay.addLayout(right, 1)
        sugg = QListWidget(); changeto = QLineEdit()
        right.addWidget(QLabel('Suggestions:')); right.addWidget(sugg, 1)
        right.addWidget(QLabel('Change to:')); right.addWidget(changeto)
        bChange = QPushButton('Change All'); bIgnore = QPushButton('Ignore')
        bAdd = QPushButton('Add to Dictionary'); bClose = QPushButton('Close')
        for b in (bChange, bIgnore, bAdd, bClose): right.addWidget(b)
        def refresh_sugg(*_):
            sugg.clear(); it = left.currentItem()
            if not it: changeto.clear(); return
            s = sp.suggest(it.text())
            for x in s: sugg.addItem(x)
            changeto.setText(s[0] if s else it.text())
        left.currentItemChanged.connect(refresh_sugg)
        sugg.currentItemChanged.connect(lambda *_: changeto.setText(sugg.currentItem().text()) if sugg.currentItem() else None)
        def drop_current():
            it = left.currentItem()
            if it: miss.pop(it.text(), None); left.takeItem(left.row(it))
            if left.count() == 0: dlg.accept()
        def do_change():
            it = left.currentItem()
            if not it: return
            w = it.text(); new = changeto.text().strip()
            if not new or new == w: return
            self.commit()
            for o in miss.get(w, []): o['html'] = _replace_word_in_html(o.get('html', ''), w, new)
            self.refresh(); drop_current()
        def do_add():
            it = left.currentItem()
            if it: sp.add_personal(it.text())
            drop_current()
        bChange.clicked.connect(do_change); bIgnore.clicked.connect(drop_current)
        bAdd.clicked.connect(do_add); bClose.clicked.connect(dlg.accept)
        if left.count(): left.setCurrentRow(0)
        dlg.exec()

    def transform_dialog(self):
        """Type an exact position, size and rotation for the selection."""
        from PySide6.QtWidgets import QDoubleSpinBox
        objs = self.sel_objs()
        if not objs: return
        o0 = objs[0]
        bx = min(o['x'] for o in objs); by = min(o['y'] for o in objs)
        def spin(val, lo, hi, suf='px'):
            s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(1); s.setSuffix(' ' + suf); s.setValue(float(val)); return s
        sx = spin(bx, -20000, 100000); sy = spin(by, -20000, 100000)
        sw = spin(o0['w'], 1, 100000); sh = spin(o0['h'], 1, 100000)
        sr = spin(o0.get('rot', 0), -360, 360, '°')
        many = len(objs) > 1
        note = ('Position moves the whole selection; size applies to the first object; '
                'rotation applies to each.') if many else 'Exact position, size and rotation of the object.'
        rows = [('X (left):', sx), ('Y (top):', sy), ('Width:', sw), ('Height:', sh), ('Rotation:', sr)]
        dlg = form_dialog(self, 'Transform', rows, QLabel(note))
        if not dlg.exec(): return
        self.commit()
        dx = sx.value() - bx; dy = sy.value() - by
        for o in objs:
            o['x'] += dx; o['y'] += dy; o['rot'] = sr.value()
        o0['w'] = max(1, sw.value()); o0['h'] = max(1, sh.value())
        self.refresh()

    def gradient_dialog(self, kind='linear'):
        from PySide6.QtWidgets import (QSpinBox, QDoubleSpinBox, QVBoxLayout, QHBoxLayout,
                                       QScrollArea, QWidget, QPushButton)
        if not isinstance(kind, str): kind = 'linear'          # guard against QAction's checked bool
        objs = [o for o in self.sel_objs() if o['type'] in self.FILL_OBJ]
        if not objs: return
        g0 = objs[0].get('grad') or {}
        stops = list(grad_stops(g0))                            # [(pos, '#rrggbb'), …] incl. 2-stop fallback
        dlg = QDialog(self); dlg.setWindowTitle(('Radial' if kind == 'radial' else 'Linear') + ' Gradient'); dlg.resize(420, 420)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel('Add, move or recolour the gradient stops. Position runs 0 (start) to 1 (end).'))
        # Scrollable list of stop rows; each holds a mutable [pos, color] model entry.
        model = [[p, c] for p, c in stops]
        host = QWidget(); vl = QVBoxLayout(host); vl.setContentsMargins(0, 0, 0, 0)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setWidget(host); v.addWidget(sa, 1)
        def rebuild():
            while vl.count():
                it = vl.takeAt(0); w = it.widget()
                if w: w.setParent(None)
            for i, ent in enumerate(model):
                row = QWidget(); hl = QHBoxLayout(row); hl.setContentsMargins(0, 0, 0, 0)
                ps = QDoubleSpinBox(); ps.setRange(0.0, 1.0); ps.setSingleStep(0.05); ps.setDecimals(2); ps.setValue(ent[0])
                ps.valueChanged.connect(lambda val, e=ent: e.__setitem__(0, val))
                cb = ColorButton(ent[1], lambda c, e=ent: e.__setitem__(1, c or '#000000'), 'Stop colour')
                rm = QPushButton('✕'); rm.setFixedWidth(30); rm.setToolTip('Remove this stop')
                rm.setEnabled(len(model) > 2)
                rm.clicked.connect(lambda _=False, e=ent: (model.remove(e), rebuild()))
                hl.addWidget(QLabel(f'{i + 1}.')); hl.addWidget(ps); hl.addWidget(cb); hl.addWidget(rm); hl.addStretch()
                vl.addWidget(row)
            vl.addStretch()
        rebuild()
        add = QPushButton('＋ Add stop')
        add.clicked.connect(lambda: (model.append([1.0, '#000000']), rebuild()))
        v.addWidget(add)
        ang = QSpinBox(); ang.setRange(0, 360); ang.setSuffix('°'); ang.setValue(int(g0.get('angle', 90)))
        if kind == 'linear':
            arow = QHBoxLayout(); arow.addWidget(QLabel('Angle:')); arow.addWidget(ang); arow.addStretch(); v.addLayout(arow)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
        if not dlg.exec(): return
        norm = sorted(([max(0.0, min(1.0, p)), c] for p, c in model), key=lambda s: s[0]) or [[0, '#fff'], [1, '#000']]
        self.commit()
        for o in objs:
            o['grad'] = {'type': kind, 'angle': ang.value(),
                         'stops': [{'pos': round(p, 4), 'color': c} for p, c in norm],
                         'c1': norm[0][1], 'c2': norm[-1][1]}   # keep c1/c2 for old-reader fallback
        self.refresh()

    def remove_gradient(self):
        objs = [o for o in self.sel_objs() if o.get('grad')]
        if not objs: return
        self.commit()
        for o in objs: o.pop('grad', None)
        self.refresh()

    # Transparency gradient (o['agrad']) — a linear alpha fade across the object.
    # Works on pictures, shapes and text frames; composes with the flat opacity.
    AGRAD_OBJ = ('shape', 'text', 'artistic', 'button', 'picture')

    def transparency_gradient_dialog(self):
        from PySide6.QtWidgets import QSpinBox
        objs = [o for o in self.sel_objs() if o['type'] in self.AGRAD_OBJ]
        if not objs: return
        a0 = objs[0].get('agrad') or {}
        ang = QSpinBox(); ang.setRange(0, 360); ang.setSuffix('°'); ang.setValue(int(a0.get('angle', 0)))
        a1 = QSpinBox(); a1.setRange(0, 100); a1.setSuffix(' %'); a1.setValue(int(a0.get('a1', 100)))
        a2 = QSpinBox(); a2.setRange(0, 100); a2.setSuffix(' %'); a2.setValue(int(a0.get('a2', 0)))
        dlg = form_dialog(self, 'Transparency Gradient',
                          [('Angle:', ang), ('Start opacity:', a1), ('End opacity:', a2)],
                          QLabel('Fades the object across the angle, from the start opacity to the end opacity.'))
        if not dlg.exec(): return
        self.commit()
        for o in objs: o['agrad'] = {'type': 'linear', 'angle': ang.value(), 'a1': a1.value(), 'a2': a2.value()}
        self.refresh()

    def remove_transparency_gradient(self):
        objs = [o for o in self.sel_objs() if o.get('agrad')]
        if not objs: return
        self.commit()
        for o in objs: o.pop('agrad', None)
        self.refresh()

    def fill_solid(self):
        from PySide6.QtWidgets import QColorDialog
        objs = [o for o in self.sel_objs() if o['type'] in self.FILL_OBJ]
        if not objs: return
        c = QColorDialog.getColor(QColor(objs[0].get('fill') or '#2a7d6b'), self, 'Fill colour')
        if not c.isValid(): return
        self.commit()
        for o in objs: o['fill'] = c.name(); o.pop('grad', None)
        self.refresh()

    def fill_none(self):
        objs = [o for o in self.sel_objs() if o['type'] in self.FILL_OBJ]
        if not objs: return
        self.commit()
        for o in objs: o['fill'] = ''; o.pop('grad', None)
        self.refresh()

    def map_dialog(self, o):
        from PySide6.QtWidgets import QSpinBox
        place = QLineEdit(o.get('place', ''))
        place.setPlaceholderText('e.g.  14 Ladywell Apartments, Dover CT16 1DJ   or   London')
        marker = QLineEdit(o.get('marker', ''))
        marker.setPlaceholderText('(optional) exact pin label / address if different')
        zoom = QSpinBox(); zoom.setRange(1, 21); zoom.setValue(int(o.get('zoom', 14) or 14))
        zoom.setToolTip('1 = whole world, 14 = town, 18+ = street level')
        dlg = form_dialog(self, 'Google Map',
                          [('Location / address:', place), ('Pin label (optional):', marker), ('Zoom level:', zoom)],
                          QLabel('Type an address or place name and it appears as an interactive Google Map '
                                 'when you preview or publish — no API key or account needed.'))
        if dlg.exec():
            self.commit()
            o['place'] = place.text().strip()
            o['marker'] = marker.text().strip()
            o['zoom'] = zoom.value()
            self.refresh()

    def newsfeed_dialog(self, o):
        from PySide6.QtWidgets import QComboBox, QSpinBox, QCheckBox
        src = QComboBox(); src.addItem('This page (its own sub-pages)', None)
        for p in self.site['pages']:
            if not p.get('level'): src.addItem(p['title'], p['id'])
        cur = o.get('source')
        src.setCurrentIndex(max(0, src.findData(cur)) if cur else 0)
        mx = QSpinBox(); mx.setRange(0, 999); mx.setSpecialValueText('All'); mx.setValue(int(o.get('max', 0) or 0))
        showdate = QCheckBox('Show each story’s date'); showdate.setChecked(o.get('showdate', True))
        showimg = QCheckBox('Show thumbnails'); showimg.setChecked(o.get('showimg', True))
        acc = [o.get('accent', '#2a7d6b')]
        accb = ColorButton(acc[0], lambda c: acc.__setitem__(0, c or '#2a7d6b'), 'Heading / accent colour')
        dlg = form_dialog(self, 'News Feed', [('Stories from:', src), ('Maximum stories:', mx),
                          ('', showdate), ('', showimg), ('Accent colour:', accb)],
                          QLabel('Lists the sub-pages of the chosen page as cards, newest first.\n'
                                 'New stories appear automatically whenever you publish.'))
        if dlg.exec():
            self.commit()
            o.update(source=src.currentData(), max=mx.value(), showdate=showdate.isChecked(),
                     showimg=showimg.isChecked(), accent=acc[0])
            self.refresh()

    # ------------------------------------------------------------ hyperlinks
    def link_to_href(self, L):
        if not L: return ''
        return {'page': 'wcpage:', 'file': 'wcfile:', 'email': 'mailto:'}.get(L['type'], '') + L['target']

    def href_to_link(self, href):
        if not href: return None
        for pre, kind in (('wcpage:', 'page'), ('wcfile:', 'file'), ('mailto:', 'email')):
            if href.startswith(pre): return {'type': kind, 'target': href[len(pre):]}
        return {'type': 'url', 'target': href}

    def describe_link(self, L):
        """Where a link goes, in words, and whether it can work."""
        if not L: return 'No link', None
        t, v = L['type'], L.get('target', '')
        if t == 'page':
            pg = self.page_by_id(v)
            return (f'Page in this site: {pg["title"]}', True) if pg else ('Page that no longer exists', False)
        if t == 'file':
            name = self.site.get('assetnames', {}).get(v, 'document')
            return (f'Document: {name}', True) if v in self.site.get('assets', {}) else ('Document that is missing', False)
        if t == 'email': return f'Email: {v}', True
        if t == 'anchor':
            nm = L.get('name', ''); pg = L.get('page')
            where = 'this page' if (not pg or pg == 'this') else ((self.page_by_id(pg) or {}).get('title') or 'a missing page')
            return f'Anchor “{nm}” on {where}', bool(nm)
        return f'Website: {v}', None

    def documents(self):
        an = self.site.get('assetnames', {})
        return [(k, an.get(k, 'document')) for k, v in self.site.get('assets', {}).items() if not v.startswith('data:image/')]

    def ask_link(self, L, title='Hyperlink'):
        """Returns a link, None for 'no link', or False if cancelled."""
        L = L or {}
        dlg = QDialog(self); dlg.setWindowTitle(title); dlg.setMinimumWidth(560); lay = QVBoxLayout(dlg)
        grp = QButtonGroup(dlg); rbs = {}; form = QGridLayout(); lay.addLayout(form)
        pages = QComboBox(); [pages.addItem(('    ' if p.get('level') else '') + p['title'], p['id']) for p in self.site['pages']]
        url = QLineEdit(L.get('target', '') if L.get('type') == 'url' else ''); url.setPlaceholderText('https://www.example.org/page')
        mail = QLineEdit(L.get('target', '') if L.get('type') == 'email' else ''); mail.setPlaceholderText('name@example.org')
        docs = QComboBox()
        for k, n in sorted(self.documents(), key=lambda d: d[1].lower()): docs.addItem(n, k)
        docrow = QWidget(); dl = QHBoxLayout(docrow); dl.setContentsMargins(0, 0, 0, 0); dl.addWidget(docs, 1)
        add = QPushButton(ticon(['document-open'], ''), 'Add a File…'); dl.addWidget(add)
        def add_file():
            path, _ = QFileDialog.getOpenFileName(dlg, 'Choose a document to link to', os.path.expanduser('~/Documents'),
                                                  'Documents (*.pdf *.doc *.docx *.odt *.xls *.xlsx *.ods *.ppt *.pptx *.zip *.txt *.mp3 *.mp4 *.jpg *.png);;All files (*)')
            if not path: return
            ext = os.path.splitext(path)[1].lower().lstrip('.')
            with open(path, 'rb') as fh: data = fh.read()
            k = add_asset(self.site, f'data:{MIME.get(ext, "application/octet-stream")};base64,' + base64.b64encode(data).decode())
            self.site.setdefault('assetnames', {})[k] = os.path.basename(path)
            if docs.findData(k) < 0: docs.addItem(os.path.basename(path), k)
            docs.setCurrentIndex(docs.findData(k)); rbs['file'].setChecked(True)
        add.clicked.connect(add_file)
        # Anchor targets: scan every object in the site for a named anchor. Each entry stores
        # (page_id, anchor_name); a link to one jumps to that object (same- or cross-page).
        anchors = QComboBox()
        pg_of = {}
        for p in self.site['pages']:
            for o in p['objects']:
                a = sanitise_anchor(o.get('anchor_name') or '')
                if a: pg_of[o['id']] = p
        for p in self.site['pages']:
            for o in p['objects']:
                a = sanitise_anchor(o.get('anchor_name') or '')
                if a: anchors.addItem(f'{a}  —  {p["title"]}', (p['id'], a))
        if anchors.count() == 0: anchors.addItem('(no anchors yet — set one via “Anchor name…”)', (None, ''))
        rows = (('none', 'No link', None), ('page', 'A page in this site', pages), ('anchor', 'An anchor (jump target)', anchors),
                ('url', 'A website', url), ('file', 'A document (PDF, Word…)', docrow), ('email', 'An email address', mail))
        for i, (k, lbl, w) in enumerate(rows):
            rb = QRadioButton(lbl); grp.addButton(rb); rbs[k] = rb; form.addWidget(rb, i, 0)
            if w: form.addWidget(w, i, 1)
        if L.get('type') == 'page': pages.setCurrentIndex(max(0, pages.findData(L.get('target'))))
        if L.get('type') == 'file' and docs.findData(L.get('target')) >= 0: docs.setCurrentIndex(docs.findData(L.get('target')))
        if L.get('type') == 'anchor':
            want = (L.get('page'), sanitise_anchor(L.get('name') or ''))
            i = anchors.findData(want)
            if i >= 0: anchors.setCurrentIndex(i)
        rbs.get(L.get('type') or 'none', rbs['none']).setChecked(True)
        anchors.activated.connect(lambda *_: rbs['anchor'].setChecked(True))
        pages.activated.connect(lambda *_: rbs['page'].setChecked(True)); url.textEdited.connect(lambda *_: rbs['url'].setChecked(True))
        mail.textEdited.connect(lambda *_: rbs['email'].setChecked(True)); docs.activated.connect(lambda *_: rbs['file'].setChecked(True))
        if L.get('type') == 'url':
            tb = QPushButton(ticon(['internet-web-browser'], ''), 'Open in Browser')
            tb.clicked.connect(lambda: open_external(url.text().strip())); form.addWidget(tb, 2, 2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if not dlg.exec(): return False
        if rbs['page'].isChecked(): return {'type': 'page', 'target': pages.currentData()}
        if rbs['anchor'].isChecked():
            pid, nm = anchors.currentData() or (None, '')
            if nm: return {'type': 'anchor', 'page': ('this' if pid == (self.page() or {}).get('id') else pid), 'name': nm}
        if rbs['url'].isChecked() and url.text().strip():
            u = url.text().strip(); return {'type': 'url', 'target': u if re.match(r'^[a-z]+:', u, re.I) else 'https://' + u}
        if rbs['file'].isChecked() and docs.currentData(): return {'type': 'file', 'target': docs.currentData()}
        if rbs['email'].isChecked() and mail.text().strip(): return {'type': 'email', 'target': mail.text().strip()}
        return None

    def hyperlink_dialog(self):
        if self.editor: return self.text_link_dialog()
        objs = [o for o in self.sel_objs() if o['type'] not in ('nav', 'form', 'share')]
        if not objs:
            self.hint('Select a picture, button or box to link it, or double-click into text and select some words.'); return
        link = self.ask_link(objs[0].get('link'), 'Hyperlink for ' + TYPE_NAMES[objs[0]['type']].lower())
        if link is False: return
        self.commit()
        for o in objs: o['link'] = link
        self.refresh()
        self.hint(('Link set: ' + self.describe_link(link)[0]) if link else 'Link removed.')

    def anchor_dialog(self):
        """Set/clear an object's named anchor — a jump target. The published object's
        wrapper div gets id="{name}", so a link to #{name} (or {page}#{name}) scrolls to it."""
        from PySide6.QtWidgets import QInputDialog
        objs = self.sel_objs()
        if not objs: return
        o = objs[0]
        cur = o.get('anchor_name') or ''
        txt, ok = QInputDialog.getText(self, 'Anchor name',
                                       'A short name for this jump target (letters, numbers, dashes).\n'
                                       'Leave blank to remove. Link to it with the Hyperlink dialog.',
                                       text=cur)
        if not ok: return
        self.commit()
        # Unique the new id against every OTHER object's anchor across the whole site.
        taken = {sanitise_anchor(x.get('anchor_name') or '')
                 for lay in [p['objects'] for p in self.site['pages']] + [mm['objects'] for mm in self.site['masters']]
                 for x in lay if x is not o}
        taken.discard('')
        name = sanitise_anchor(txt, taken)
        if name: o['anchor_name'] = name
        else: o.pop('anchor_name', None)
        self.refresh()
        self.hint(f'Anchor set: #{name}' if name else 'Anchor removed.')

    def link_action(self):
        """The Hyperlink toolbar button / Ctrl+K. Links the highlighted words while
        editing text, or the selected object; with nothing chosen it arms a one-click
        'pick' so the next object clicked on the page gets the link popup."""
        if self.editor: return self.text_link_dialog()
        if self.sel: return self.hyperlink_dialog()
        self._link_pick = True
        self.view.viewport().setCursor(Qt.PointingHandCursor)
        self.hint('Click the object on the page you want to add a link to (Esc to cancel).')

    def cancel_link_pick(self):
        if getattr(self, '_link_pick', False):
            self._link_pick = False; self.view.viewport().setCursor(Qt.ArrowCursor); self.update_hint()

    def text_link_dialog(self):
        ed = self.editor; c = ed.textCursor()
        if not c.hasSelection():
            href = c.charFormat().anchorHref()
            if not href:
                self.hint('Select the words you want to turn into a link, then choose Hyperlink again (Ctrl+K).'); return
            # select the whole existing link around the cursor
            b = c.block(); it = b.begin()
            while not it.atEnd():
                f = it.fragment()
                if f.charFormat().anchorHref() == href and f.position() <= c.position() <= f.position() + f.length():
                    c.setPosition(f.position()); c.setPosition(f.position() + f.length(), QTextCursor.KeepAnchor); break
                it += 1
        cur = self.href_to_link(c.charFormat().anchorHref() if c.charFormat().isAnchor() else '')
        link = self.ask_link(cur, 'Link selected text')
        ed.setFocus()
        if link is False: ed.setTextCursor(c); return
        o = self.find(self.edit_id)
        fmt = QTextCharFormat()
        if link:
            fmt.setAnchor(True); fmt.setAnchorHref(self.link_to_href(link))
            fmt.setForeground(QColor('#1155cc')); fmt.setFontUnderline(True)
        else:
            fmt.setAnchor(False); fmt.setAnchorHref('')
            fmt.setForeground(QColor((o or {}).get('color', '#000000'))); fmt.setFontUnderline(False)
        c.mergeCharFormat(fmt); ed.setTextCursor(c)
        self.hint(('Link set: ' + self.describe_link(link)[0]) if link else 'Link removed.')

    def link_at(self, it, sp):
        """The link under a point on the canvas: the object's own link, or a link inside its text."""
        o = it.o
        if o['type'] in ('text', 'artistic', 'button') and o.get('html') and 'href=' in o['html']:
            key = (o['id'], o['html'], o['w'], o.get('size'), o.get('font'))
            cache = self.__dict__.setdefault('_doc_cache', {})
            if key not in cache:
                if len(cache) > 200: cache.clear()
                cache[key] = make_doc(o)
            doc = cache[key]; pad = o.get('pad', 8) if o['type'] == 'text' else 0
            y0 = (o['h'] - doc.size().height()) / 2 if o['type'] == 'button' else pad
            lp = it.mapFromScene(sp) - QPointF(pad, y0)
            href = doc.documentLayout().anchorAt(lp)
            if href: return self.href_to_link(href)
        return o.get('link')

    def follow_link(self, L):
        if not L: return
        t, v = L['type'], L['target']
        if t == 'page' and self.page_by_id(v): self.goto_page(v)
        elif t == 'url': open_external(v)
        elif t == 'email': open_external('mailto:' + v)
        elif t == 'file' and v in self.site.get('assets', {}):
            name = re.sub(r'[^A-Za-z0-9._-]+', '-', self.site.get('assetnames', {}).get(v, v))
            path = os.path.join(self.preview_dir, name)
            with open(path, 'wb') as fh: fh.write(base64.b64decode(self.site['assets'][v].split(',', 1)[1]))
            open_external(path, is_file=True)

    # ------------------------------------------------------------ link checker
    def all_links(self):
        rows = []
        layers = [(p, p['title'], p['objects']) for p in self.site['pages']] + \
                 [(m, f'Master page: {m["name"]}', m['objects']) for m in self.site['masters']]
        for owner, where, objs in layers:
            for o in objs:
                if o.get('link'):
                    rows.append(dict(owner=owner, where=where, obj=o, kind='obj', link=o['link'], label=TYPE_NAMES[o['type']], n=0))
                seen = collections.Counter()
                for m in re.finditer(r'<a\s[^>]*href="([^"]*)"[^>]*>(.*?)</a>', o.get('html', ''), re.S):
                    href = H.unescape(m.group(1)); seen[href] += 1
                    txt = re.sub(r'\s+', ' ', H.unescape(re.sub('<[^>]+>', '', m.group(2)))).strip() or '(link)'
                    rows.append(dict(owner=owner, where=where, obj=o, kind='text', link=self.href_to_link(href), href=href,
                                     label=f'“{txt[:60]}”', n=seen[href] - 1))
        return rows

    def check_links(self):
        if self.editor: self.finish_edit()
        rows = self.all_links()
        dlg = QDialog(self); dlg.setWindowTitle('Check Links'); dlg.resize(1000, 600); lay = QVBoxLayout(dlg)
        summary = QLabel(); summary.setWordWrap(True); lay.addWidget(summary)
        top = QHBoxLayout(); lay.addLayout(top)
        show = QComboBox(); show.addItems(['All links', 'Problems only', 'Website links', 'Links to pages', 'Documents', 'Email'])
        top.addWidget(QLabel('Show:')); top.addWidget(show); top.addStretch()
        test = QPushButton(ticon(['network-connect', 'view-refresh'], ''), 'Test Website Links'); top.addWidget(test)
        tbl = QTableWidget(0, 4); tbl.setHorizontalHeaderLabels(['Page', 'Link', 'Goes to', 'Status'])
        tbl.setEditTriggers(QAbstractItemView.NoEditTriggers); tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        tbl.verticalHeader().hide(); tbl.setWordWrap(False)
        hh = tbl.horizontalHeader(); hh.setStretchLastSection(True)
        for i, wdt in enumerate((230, 250, 330)): tbl.setColumnWidth(i, wdt)
        lay.addWidget(tbl, 1)
        bot = QHBoxLayout(); lay.addLayout(bot)
        bot.addWidget(QLabel('Double-click a row to go to it.')); bot.addStretch()
        change = QPushButton(ticon(['insert-link', 'document-edit'], ''), 'Change Link…'); bot.addWidget(change)
        close = QPushButton('Close'); close.clicked.connect(dlg.accept); bot.addWidget(close)
        web = {}   # url -> (ok: True/False/None, words)
        good, bad, warn = QColor('#2e7d32'), QColor('#c62828'), QColor('#b26a00')

        def status(r):
            words, ok = self.describe_link(r['link'])
            if r['link'] and r['link']['type'] == 'url':
                res = web.get(r['link']['target'])
                if res: return words, res[1], res[0]
                return words, 'Not tested yet', None
            return words, ('Works' if ok else 'Broken'), ok

        def fill():
            mode = show.currentIndex(); tbl.setRowCount(0); n_bad = n_ok = n_unk = 0
            for r in rows:
                words, st, ok = status(r)
                if ok is False: n_bad += 1
                elif ok: n_ok += 1
                else: n_unk += 1
                t = (r['link'] or {}).get('type')
                if mode == 1 and ok is not False: continue
                if mode == 2 and t != 'url': continue
                if mode == 3 and t != 'page': continue
                if mode == 4 and t != 'file': continue
                if mode == 5 and t != 'email': continue
                i = tbl.rowCount(); tbl.insertRow(i)
                for j, v in enumerate((r['where'], r['label'], words, st)):
                    it = QTableWidgetItem(v); it.setToolTip(v); tbl.setItem(i, j, it)
                tbl.item(i, 0).setData(Qt.UserRole, rows.index(r))
                if ok is not None: tbl.item(i, 3).setForeground(good if ok else bad)
                elif st != 'Not tested yet': tbl.item(i, 3).setForeground(warn)
            untested = sum(1 for r in rows if r['link'] and r['link']['type'] == 'url' and r['link']['target'] not in web)
            summary.setText(f'<b>{len(rows)} links.</b> {n_ok} work, <span style="color:{bad.name()}">{n_bad} broken</span>, {n_unk} to check'
                            + (f' ({untested} website links not tested yet: click <i>Test Website Links</i>, it needs an internet connection).' if untested else '.'))
        show.currentIndexChanged.connect(fill)

        def current():
            i = tbl.currentRow()
            return rows[tbl.item(i, 0).data(Qt.UserRole)] if i >= 0 and tbl.item(i, 0) else None

        def go(*_):
            r = current()
            if not r: return
            if r['owner'] in self.site['masters']: self.goto_master(r['owner']['id'])
            else: self.goto_page(r['owner']['id'])
            self.select([r['obj']['id']])
            it = self.items.get(r['obj']['id'])
            if it: self.view.centerOn(it)
        tbl.cellDoubleClicked.connect(go)

        def change_link():
            r = current()
            if not r: return
            link = self.ask_link(r['link'], 'Change Link')
            if link is False: return
            self.commit(); o = r['obj']
            if r['kind'] == 'obj': o['link'] = link
            else:
                old = 'href="' + H.escape(r['href'], quote=True) + '"'
                parts = o['html'].split(old)
                if len(parts) > r['n'] + 1:
                    if link:
                        o['html'] = old.join(parts[:r['n'] + 1]) + 'href="' + H.escape(self.link_to_href(link), quote=True) + '"' + old.join(parts[r['n'] + 1:])
                    else:   # unlink: keep the words
                        m = re.compile(r'<a\s[^>]*' + re.escape(old) + r'[^>]*>(.*?)</a>', re.S)
                        hits = list(m.finditer(o['html']))
                        if len(hits) > r['n']:
                            h = hits[r['n']]; o['html'] = o['html'][:h.start()] + h.group(1) + o['html'][h.end():]
            rows[:] = self.all_links(); self.refresh(); fill()
        change.clicked.connect(change_link)

        def run_test():
            from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
            urls = sorted({r['link']['target'] for r in rows if r['link'] and r['link']['type'] == 'url' and r['link']['target'] not in web})
            if not urls: return
            nam = QNetworkAccessManager(dlg); queue = list(urls); live = [0]; total = len(urls)
            test.setEnabled(False); test.setText('Checking the internet connection…')
            def probe_done(pr):
                ok = pr.attribute(QNetworkRequest.HttpStatusCodeAttribute) is not None
                why = pr.errorString(); pr.deleteLater()
                if not ok:
                    test.setText('Test Website Links'); test.setEnabled(True)
                    QMessageBox.warning(dlg, 'Check Links', "Couldn't reach the internet, so website links can't be tested right now.\n\n" + why)
                    return
                start_next()
            pr = nam.get(QNetworkRequest(QUrl('https://www.wikipedia.org/')))
            pr.metaDataChanged.connect(lambda: pr.attribute(QNetworkRequest.HttpStatusCodeAttribute) and pr.abort())
            pr.finished.connect(lambda: probe_done(pr))
            def start_next():
                while queue and live[0] < 6:
                    u = queue.pop(0); live[0] += 1
                    req = QNetworkRequest(QUrl(u)); req.setTransferTimeout(15000)
                    req.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.NoLessSafeRedirectPolicy)
                    req.setRawHeader(b'User-Agent', b'Mozilla/5.0 (X11; Linux x86_64) WEBcreator-link-check')
                    rep_ = nam.get(req); rep_.setProperty('u', u)
                    rep_.metaDataChanged.connect(lambda r_=rep_: r_.attribute(QNetworkRequest.HttpStatusCodeAttribute) and r_.abort())
                    rep_.finished.connect(lambda r_=rep_: done(r_))
            def done(r_):
                u = r_.property('u'); code = r_.attribute(QNetworkRequest.HttpStatusCodeAttribute); err = r_.error()
                if code:
                    code = int(code)
                    if code < 400: web[u] = (True, 'Works')
                    elif code in (404, 410): web[u] = (False, f'Broken: page not found ({code})')
                    elif code in (401, 403, 405, 429, 999): web[u] = (None, f'Site refused the check ({code}); open it to be sure')
                    else: web[u] = (False if code >= 500 else None, f'Site error ({code})')
                elif err == QNetworkReply.HostNotFoundError: web[u] = (False, 'Broken: website no longer exists')
                elif err in (QNetworkReply.TimeoutError, QNetworkReply.OperationCanceledError): web[u] = (None, 'No reply (site slow or down)')
                else: web[u] = (False, 'Broken: ' + r_.errorString()[:60])
                r_.deleteLater(); live[0] -= 1
                test.setText(f'Testing… {len([x for x in urls if x in web])} of {total}')
                if len([x for x in urls if x in web]) % 10 == 0 or not queue: fill()
                if queue: start_next()
                elif live[0] == 0: test.setText('Test Website Links'); test.setEnabled(True); fill()
        test.clicked.connect(run_test)
        fill(); dlg.exec()

    # ------------------------------------------------------------ pages
    def goto_page(self, pid):
        if self.editor: self.finish_edit()
        if not pid: return
        self.cur_page = pid; self.edit_master = None; self.sel = []; self.refresh()

    def goto_master(self, mid):
        if self.editor: self.finish_edit()
        self.edit_master = mid; self.sel = []; self.refresh()

    def insert_page_dialog(self):
        title = QLineEdit('New Page')
        pos = QComboBox(); pos.addItems(['After the current page', 'Before the current page', 'At the end of the site'])
        sub = QCheckBox('Make it a sub-page (shows in a drop-down menu)')
        mas = QComboBox(); [mas.addItem(m['name'], m['id']) for m in self.site['masters']]
        mas.setCurrentIndex(max(0, mas.findData(self.page()['master'])))
        dlg = form_dialog(self, 'Insert Page', [('Page name:', title), ('Position:', pos), ('Master page:', mas), ('', sub)])
        title.selectAll()
        if not dlg.exec(): return
        self.commit()
        i = self.site['pages'].index(self.page())
        idx = {0: i + 1, 1: i, 2: len(self.site['pages'])}[pos.currentIndex()]
        if idx == 1 and False: pass
        lvl = 1 if sub.isChecked() and idx > 0 else 0
        p = add_page(self.site, title.text().strip() or 'New Page', lvl, index=idx, master=mas.currentData())
        if idx == 0 and self.site['pages'][1]['file'] == 'index.html': pass
        self.goto_page(p['id'])

    def insert_index_page(self):
        # Auto-generate a grouped, hyperlinked index of every other page in the site.
        existing = next((p for p in self.site['pages']
                         if (p.get('title') or '').strip().lower() in ('index', 'sitemap')
                         or 'index' in (p.get('title') or '').lower()
                         or 'sitemap' in (p.get('file') or '').lower()
                         or p.get('file') == 'index-2.html'), None)
        target = None
        if existing:
            b = QMessageBox(self); b.setWindowTitle('Insert Index Page')
            b.setText(f'An index page (“{existing["title"]}”) already exists.')
            b.setInformativeText('Update that page, or create a new one?')
            upd = b.addButton('Update existing', QMessageBox.AcceptRole)
            new = b.addButton('Create new', QMessageBox.ActionRole)
            b.addButton(QMessageBox.Cancel); b.exec()
            if b.clickedButton() is upd: target = existing
            elif b.clickedButton() is new: target = None
            else: return
        self.commit()
        if target is None:
            target = add_page(self.site, 'Index', master=self.page()['master'])
        html, n = build_index_html(self.site, target['id'])
        txt = next((o for o in target['objects'] if o['type'] == 'text'), None)
        if txt is None:
            txt = mk('text', 28, 262, self.site['width'] - 56, 120)
            target['objects'].append(txt)
        txt['html'] = html
        h = 262 + 40 + n * 24 + sum(28 for _ in range(html.count('font-size:22px'))) + 40
        txt['w'] = self.site['width'] - 56
        txt['h'] = max(120, h - 262)
        target['height'] = max(self.site['height'], h)
        self.goto_page(target['id']); self.refresh()
        QMessageBox.information(self, APP, f'Index page {"updated" if existing and target is existing else "created"} with {n} links.')

    def news_from_link_dialog(self):
        """Fetch a web article and turn it into a news-story sub-page under a chosen
        hub, so the hub's News Feed lists it automatically on the next publish."""
        from PySide6.QtWidgets import QComboBox
        url = QLineEdit(); url.setPlaceholderText('https://example.com/news/their-article'); url.setMinimumWidth(440)
        feed_hubs = [p['id'] for p in self.site['pages']
                     if not p.get('level') and any(o.get('type') == 'newsfeed' for o in page_objects(self.site, p))]
        hubs = [p for p in self.site['pages'] if not p.get('level')]
        hub = QComboBox()
        for p in hubs:
            hub.addItem(p['title'] + ('   ★ has a News Feed' if p['id'] in feed_hubs else ''), p['id'])
        # Default to the current page's hub (walk back to the nearest level-0 page).
        cur = self.page(); cur_hub = cur['id']
        if cur.get('level'):
            i = self.site['pages'].index(cur)
            for q in reversed(self.site['pages'][:i]):
                if not q.get('level'): cur_hub = q['id']; break
        default = cur_hub if cur_hub in [h['id'] for h in hubs] else (feed_hubs[0] if feed_hubs else hubs[0]['id'])
        hub.setCurrentIndex(max(0, hub.findData(default)))
        info = QLabel('Paste a news article’s web address. WEBcreator fetches the page and builds a new '
                      'story sub-page — heading, date, lead image and text — under the page you choose, '
                      'where its News Feed will list it automatically.\n\nAlways review the imported text, '
                      'and only republish content you have the right to use.')
        info.setWordWrap(True)
        dlg = form_dialog(self, 'Add News from a Link',
                          [('Article URL:', url), ('Add as a story under:', hub)], info)
        if not dlg.exec(): return
        link = url.text().strip()
        if not link: return
        if not re.match(r'https?://', link, re.I): link = 'https://' + link
        hub_page = next((p for p in self.site['pages'] if p['id'] == hub.currentData()), None)
        if not hub_page: return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: data = self._download(link)
        finally: QApplication.restoreOverrideCursor()
        if not data:
            QMessageBox.warning(self, APP, 'Could not fetch that web address.\n\nCheck the link and your '
                                'internet connection. Some sites block automated downloads.')
            return
        art = parse_article(data, link)
        if not art['body_html'] and art['title'] == 'Untitled':
            QMessageBox.warning(self, APP, 'Fetched the page but couldn’t find an article in it.\n\nSome sites '
                                'build their text with JavaScript, which this importer can’t read.')
            return
        self.commit()
        idx = self.site['pages'].index(hub_page) + 1       # newest child first in authored order
        p = add_page(self.site, art['title'], level=1, index=idx, master=hub_page['master'])
        if art['date']: p['date'] = art['date']
        p['seo'] = {'description': art['excerpt'][:300]}
        p['source_url'] = link
        cx, cw, y = 28, self.site['width'] - 56, 262
        img_key = None
        if art['image']:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try: idata = self._download(art['image'])
            finally: QApplication.restoreOverrideCursor()
            qi = QImage()
            if idata and qi.loadFromData(idata) and not qi.isNull():
                ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); qi.save(buf, 'PNG')
                img_key = add_asset(self.site, 'data:image/png;base64,' + bytes(ba.toBase64()).decode())
                self.site.setdefault('assetnames', {})[img_key] = (re.sub(r'[^\w -]+', '', art['title'])[:40] or 'news') + '.png'
                ar = (qi.height() / qi.width()) if qi.width() else 0.6
                ih = int(max(140, min(360, cw * ar)))
                p['objects'].append(mk('picture', cx, y, cw, ih, src=img_key, fit='cover'))
                p['seo']['og_image'] = img_key
                y += ih + 24
        head = f'<h1>{H.escape(art["title"])}</h1>'
        datel = f'<p><i>{_date_label(art["date"])}</i></p>' if art['date'] else ''
        body = art['body_html'] or f'<p>{H.escape(art["excerpt"])}</p>'
        txt = mk('text', cx, y, cw, 300, html=head + datel + body)
        # Rough height so nothing is clipped on arrival; the author can resize the frame.
        blocks = body.count('<p') + body.count('<h3') + 2
        cpl = max(20, int(cw / (txt['size'] * 0.52)))
        lines = blocks + len(_strip_tags(head + datel + body)) // cpl
        txt['h'] = max(160, int(lines * txt['size'] * 1.7) + 40)
        p['objects'].append(txt)
        p['height'] = max(self.site['height'], y + txt['h'] + 60)
        self.goto_page(p['id']); self.refresh()
        bits = [('date ' + _date_label(art['date'])) if art['date'] else 'no date found',
                'lead image' if img_key else 'no image', f'{art["n_paras"]} paragraph(s)']
        QMessageBox.information(self, APP,
            f'Created the story “{art["title"]}” under “{hub_page["title"]}”.\n\n'
            f'Imported: {", ".join(bits)}.\n\nReview and edit it like any page — it appears in the '
            'News Feed when you publish.')

    def delete_page(self):
        if len(self.site['pages']) < 2: QMessageBox.information(self, APP, 'A site needs at least one page.'); return
        p = self.page()
        if QMessageBox.question(self, 'Delete Page', f'Delete the page “{p["title"]}” and everything on it?') != QMessageBox.Yes: return
        self.commit(); i = self.site['pages'].index(p); self.site['pages'].remove(p)
        if p['file'] == 'index.html': self.site['pages'][0]['file'] = 'index.html'
        if self.site['pages'][0].get('level'): self.site['pages'][0]['level'] = 0
        for q in self.site['pages']:
            for o in q['objects']:
                if o.get('link') and o['link'].get('target') == p['id']: o['link'] = None
        self.cur_page = self.site['pages'][max(0, i - 1)]['id']; self.sel = []; self.refresh()

    def move_page(self, d):
        ps = self.site['pages']; p = self.page(); i = ps.index(p); j = i + d
        if not 0 <= j < len(ps): return
        self.commit(); ps[i], ps[j] = ps[j], ps[i]
        if ps[0].get('level'): ps[0]['level'] = 0
        self.refresh()

    def indent_page(self, step):
        """Move the current page one level in or out, not to a fixed level.

        An imported WebPlus site nests as deep as it likes, so "make sub-page"
        has to mean one step in from where this page already is.
        """
        ps = self.site['pages']; p = self.page(); i = ps.index(p)
        if step > 0 and i == 0: self.hint('The first page cannot be a sub-page.'); return
        ceiling = (int(ps[i - 1].get('level') or 0) + 1) if i else 0
        lvl = max(0, min(int(p.get('level') or 0) + step, ceiling))
        if lvl == int(p.get('level') or 0): return
        self.commit(); p['level'] = lvl; self.refresh()

    def page_props(self, p):
        if not p: return
        title = QLineEdit(p['title']); file = QLineEdit(p['file'])
        mas = QComboBox(); [mas.addItem(m['name'], m['id']) for m in self.site['masters']]; mas.setCurrentIndex(max(0, mas.findData(p['master'])))
        nav = QCheckBox('Include this page in navigation bars'); nav.setChecked(p.get('nav', True))
        date = QLineEdit(p.get('date', '') or '')
        date.setPlaceholderText('e.g. 2026-11-22 or 15 Nov 2013 — used to order News feeds (optional)')
        date.setToolTip('Published date for this story. Leave blank and a News Feed will fall back to any\n'
                        '“posted …” date in the page text, or the page order.')
        hh = QSpinBox(); hh.setRange(0, 30000); hh.setSpecialValueText('Site default'); hh.setValue(p.get('height') or 0); hh.setSuffix(' px')
        bgc = [p.get('bg', '')]
        bgb = ColorButton(p.get('bg') or self.master_of(p).get('bg'), lambda c: (bgc.__setitem__(0, c), bgb.setIcon(swatch_icon(c or self.master_of(p).get('bg'), 18))), 'Page background', allow_none=True)
        bgb.setToolTip('Choose None to use the master page background')
        # v1.25 basic access control. Holds the protect dict; the button text reflects
        # whether it's on. HONEST label: this is NOT real security (see protect_gate).
        prot = [dict(p.get('protect') or {})]
        def _prot_label():
            return 'Protected (password set)' if (prot[0].get('enabled') and prot[0].get('password')) else 'Not protected'
        protb = QPushButton('Protect this page…  —  ' + _prot_label())
        def _prot_dlg():
            d = prot[0]
            pw = QLineEdit(d.get('password', '')); pw.setPlaceholderText('Leave blank to turn protection off')
            hint = QLineEdit(d.get('hint', '')); hint.setPlaceholderText('Password hint shown on the gate (optional)')
            note = QLabel('Basic access control only: the page is gated with a password prompt in the '
                          'browser. It deters casual access — it is NOT real security, because the page '
                          'content is still downloadable. Don’t use it for genuine secrets.')
            note.setWordWrap(True); note.setStyleSheet('color:#b06a1e')
            od = form_dialog(self, 'Protect this page', [('Password:', pw), ('Hint:', hint)], note)
            if od.exec():
                p2 = pw.text()
                prot[0] = dict(enabled=bool(p2), password=p2, hint=hint.text().strip()) if p2 else {}
                protb.setText('Protect this page…  —  ' + _prot_label())
        protb.clicked.connect(_prot_dlg)
        dlg = form_dialog(self, 'Page Properties', [('Page name:', title), ('File name:', file), ('Master page:', mas), ('Height:', hh),
                                                     ('Published date:', date), ('Background:', bgb), ('', nav), ('Access:', protb)])
        if not dlg.exec(): return
        fn = re.sub(r'[^A-Za-z0-9._-]+', '-', file.text().strip()) or slug(title.text(), set())
        if not fn.lower().endswith(('.html', '.htm')): fn += '.html'
        if any(q['file'] == fn and q is not p for q in self.site['pages']):
            QMessageBox.warning(self, APP, f'Another page already uses the file name {fn}.'); return
        self.commit()
        p.update(title=title.text().strip() or p['title'], file=fn, master=mas.currentData(), nav=nav.isChecked(),
                 height=hh.value() or None, bg=bgc[0], date=date.text().strip())
        if prot[0].get('password'): p['protect'] = prot[0]          # v1.25: keep only when set, stay byte-stable
        else: p.pop('protect', None)
        self.refresh()

    def site_props(self):
        # Site properties were merged into the single Settings dialog (Help ▸
        # Settings); this stays so the page toolbar's button still works.
        return self.update_settings()

    def seo_dialog(self):
        """Per-page SEO editor (Yoast-style) for the current page: title/description
        overrides, focus keyword, no-index, social image, plus a live readability
        check panel that grades the page against the focus keyword."""
        if self.editor: self.finish_edit()
        p = self.page()
        if not p: return
        seo = dict(p.get('seo', {}) or {})
        t = QLineEdit(seo.get('title', ''))
        t.setPlaceholderText(f'{p["title"]} | {self.site["name"]}  (default if blank)')
        d = QPlainTextEdit(seo.get('description', '')); d.setFixedHeight(80)
        d.setPlaceholderText('Blank = auto-generated from the page text')
        kw = QLineEdit(seo.get('keyword', ''))
        noindex = QCheckBox('Hide this page from search engines (noindex)')
        noindex.setChecked(bool(seo.get('noindex')))
        # OG image picker — reuse the Site Properties "choose picture" pattern.
        ogpic = [seo.get('og_image') or '']
        ogb = QPushButton(self.site.get('assetnames', {}).get(ogpic[0], ogpic[0] or 'Site default / none')
                          if ogpic[0] else 'Site default / none')
        ogm = QMenu(ogb)
        def choose_og():
            path, _ = QFileDialog.getOpenFileName(self, 'Social preview image', os.path.expanduser('~/Pictures'),
                                                  'Pictures (*.png *.jpg *.jpeg *.gif *.webp)')
            uri = self.picture_uri(path) if path else None
            if uri:
                k = add_asset(self.site, uri); self.site.setdefault('assetnames', {})[k] = os.path.basename(path)
                ogpic[0] = k; ogb.setText(os.path.basename(path))
        ogm.addAction('Choose picture…', choose_og)
        ogm.addAction('Use site default / none', lambda: (ogpic.__setitem__(0, ''), ogb.setText('Site default / none')))
        ogb.setMenu(ogm)
        dchars = QLabel(); kwlist = QLabel(); kwlist.setWordWrap(True); kwlist.setTextFormat(Qt.RichText)
        def analyse():
            txt = d.toPlainText().strip()
            eff_title = t.text().strip() or f'{p["title"]} | {self.site["name"]}'
            eff_desc = txt or _page_text(p)
            n = len(txt)
            colour = 'green' if 120 <= n <= 160 else ('orange' if n else 'gray')
            dchars.setText(f'<span style="color:{colour}">{n} characters</span> '
                           f'(Google shows about 120–160)')
            k = kw.text().strip().lower()
            body = _page_text(p).lower()
            first_para = (body.split('. ')[0] if body else '')
            def line(ok, warn, label):
                mark = '✓' if ok else ('⚠' if warn else '✗')
                col = 'green' if ok else ('orange' if warn else '#c0392b')
                return f'<span style="color:{col}">{mark} {esc(label)}</span>'
            if not k:
                kwlist.setText('<i style="color:gray">Enter a focus keyword to see the keyword checks.</i>')
                return
            tl, dl = len(eff_title), len(eff_desc)
            rows = [
                line(k in eff_title.lower(), False, 'Focus keyword is in the SEO title'),
                line(k in eff_desc.lower(), False, 'Focus keyword is in the meta description'),
                line(k in first_para, k in body, 'Focus keyword appears in the first paragraph'),
                line(30 <= tl <= 60, 0 < tl < 30 or 60 < tl <= 70, f'SEO title length is good (30–60) — now {tl}'),
                line(120 <= dl <= 160, 0 < dl < 120 or 160 < dl <= 180, f'Meta description length is good (120–160) — now {dl}'),
            ]
            kwlist.setText('<br>'.join(rows))
        d.textChanged.connect(analyse); t.textChanged.connect(analyse); kw.textChanged.connect(analyse)
        analyse()
        panel = QGroupBox('Readability & keyword check')
        pv = QVBoxLayout(panel); pv.addWidget(dchars); pv.addWidget(kwlist)
        dlg = form_dialog(self, f'SEO — {p["title"]}',
                          [('SEO title:', t), ('Meta description:', d), ('Focus keyword:', kw),
                           ('Social image:', ogb), ('', noindex)], panel)
        if not dlg.exec(): return
        self.commit()
        new = {'title': t.text().strip(), 'description': d.toPlainText().strip(),
               'keyword': kw.text().strip(), 'og_image': ogpic[0], 'noindex': noindex.isChecked()}
        # keep any canonical already stored; drop empty keys to stay tidy / byte-stable
        if p.get('seo', {}).get('canonical'): new['canonical'] = p['seo']['canonical']
        new = {k: v for k, v in new.items() if v}
        if new: p['seo'] = new
        else: p.pop('seo', None)
        self.dirty = True; self.hint('Page SEO saved.')

    def site_seo_dialog(self):
        """Site-wide SEO defaults: base web address (needed for canonical URLs,
        sitemap and absolute social images), default social image, Twitter handle
        and organisation details (for JSON-LD)."""
        if self.editor: self.finish_edit()
        seo = dict(self.site.get('seo', {}) or {})
        base = QLineEdit(seo.get('base_url', '')); base.setPlaceholderText('https://www.your-site.com')
        tw = QLineEdit(seo.get('twitter_site', '')); tw.setPlaceholderText('@yourhandle (optional)')
        org = QLineEdit(seo.get('org_name', ''))
        ot = QComboBox()
        for v in ('Organization', 'LocalBusiness', 'Person', 'Corporation', 'NGO', 'EducationalOrganization'):
            ot.addItem(v, v)
        ot.setCurrentIndex(max(0, ot.findData(seo.get('org_type', 'Organization'))))
        ogpic = [seo.get('og_image') or '']
        ogb = QPushButton(self.site.get('assetnames', {}).get(ogpic[0], ogpic[0] or 'Choose picture…')
                          if ogpic[0] else 'Choose picture…')
        ogm = QMenu(ogb)
        def choose_og():
            path, _ = QFileDialog.getOpenFileName(self, 'Default social image', os.path.expanduser('~/Pictures'),
                                                  'Pictures (*.png *.jpg *.jpeg *.gif *.webp)')
            uri = self.picture_uri(path) if path else None
            if uri:
                k = add_asset(self.site, uri); self.site.setdefault('assetnames', {})[k] = os.path.basename(path)
                ogpic[0] = k; ogb.setText(os.path.basename(path))
        ogm.addAction('Choose picture…', choose_og)
        ogm.addAction('No default image', lambda: (ogpic.__setitem__(0, ''), ogb.setText('Choose picture…')))
        ogb.setMenu(ogm)
        dlg = form_dialog(self, 'Site-wide SEO',
                          [('Web address (base URL):', base), ('Default social image:', ogb),
                           ('Twitter / X handle:', tw), ('Organisation name:', org), ('Organisation type:', ot)],
                          QLabel('A base web address lets the site build canonical links, a sitemap.xml and '
                                 'absolute social-preview image URLs when you publish.'))
        if not dlg.exec(): return
        self.commit()
        new = {'base_url': base.text().strip().rstrip('/'), 'og_image': ogpic[0],
               'twitter_site': tw.text().strip(), 'org_name': org.text().strip(), 'org_type': ot.currentData()}
        # Only keep org_type when there's an org_name; drop empties to stay byte-stable
        if not new['org_name']: new.pop('org_type', None)
        new = {k: v for k, v in new.items() if v}
        if new: self.site['seo'] = new
        else: self.site.pop('seo', None)
        self.dirty = True; self.hint('Site-wide SEO saved.')

    def auto_seo(self):
        """Fill in SEO (title + meta description + focus keyword) for every page
        automatically, from each page's own text — then offer to publish. If an
        OpenAI key is set in Settings, the text can be AI-written; otherwise a
        fast built-in generator is used. Existing hand-written SEO is kept unless
        the user asks to overwrite."""
        if self.editor: self.finish_edit()
        pages = self.site['pages']
        key = self.settings.value('aiOpenAIKey', '') or ''

        # One dialog gathers the choices: scope, overwrite, and (if available) AI.
        dlg = QDialog(self); dlg.setWindowTitle('Auto-generate SEO'); dlg.setMinimumWidth(480)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel('<b>Generate search-engine titles, descriptions and keywords '
                           'for your pages.</b>'))
        only_missing = QRadioButton('Only pages that have no SEO yet'); only_missing.setChecked(True)
        all_over = QRadioButton('Every page — overwrite what’s already there')
        v.addWidget(only_missing); v.addWidget(all_over)
        use_ai = QCheckBox('Write the text with AI (OpenAI) — slower, higher quality')
        if key:
            use_ai.setToolTip('Uses the OpenAI key from Settings')
        else:
            use_ai.setEnabled(False)
            use_ai.setText('Write the text with AI (OpenAI) — add an OpenAI key in Help ▸ Settings to enable')
        v.addWidget(use_ai)
        note = QLabel('The built-in generator writes a tidy description from each page’s own text — '
                      'no account needed, and it’s instant.')
        note.setWordWrap(True); note.setStyleSheet('color:palette(placeholder-text)'); v.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText('Generate')
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
        if not dlg.exec(): return
        overwrite = all_over.isChecked()
        ai = use_ai.isChecked() and bool(key)

        self.commit()
        from PySide6.QtWidgets import QProgressDialog
        prog = QProgressDialog('Generating SEO…', 'Cancel', 0, len(pages), self)
        prog.setWindowTitle(APP); prog.setWindowModality(Qt.WindowModal); prog.setMinimumDuration(0)
        site_name = self.site.get('name', '')
        done = ai_used = ai_failed = 0
        for i, p in enumerate(pages):
            if prog.wasCanceled(): break
            prog.setValue(i); prog.setLabelText(f'Generating SEO… ({i + 1}/{len(pages)})\n{p["title"]}')
            QApplication.processEvents()
            cur = dict(p.get('seo', {}) or {})
            has_all = cur.get('title') and cur.get('description') and cur.get('keyword')
            if has_all and not overwrite:
                continue
            # Body in visual reading order (top-to-bottom, left-to-right) so the
            # description flows like the page, not in object-creation order.
            ordered = sorted((o for o in p['objects'] if o.get('type') == 'text'),
                             key=lambda o: (o.get('y', 0), o.get('x', 0)))
            body = re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ',
                          ' '.join(o.get('html', '') for o in ordered)))).strip()
            if not body.strip():
                continue
            fields = None
            if ai:
                try:
                    fields = _ai_seo_fields(key, p['title'], body, site_name); ai_used += 1
                except Exception:
                    ai_failed += 1
            if not fields:
                fields = _auto_seo_fields(p['title'], body, site_name,
                                          keep_title=('' if overwrite else cur.get('title', '')))
            # Keep any existing value unless overwriting (or the field is empty).
            merged = dict(cur)
            for k2, val in fields.items():
                if val and (overwrite or not cur.get(k2)):
                    merged[k2] = val
            merged = {k2: val for k2, val in merged.items() if val}
            if merged:
                p['seo'] = merged; done += 1
        prog.setValue(len(pages))

        self.dirty = True; self.update_title()
        msg = f'SEO generated for {done} page(s).'
        if ai: msg += f'\nAI wrote {ai_used}; '  + (f'{ai_failed} fell back to the built-in generator.' if ai_failed else 'no fallbacks needed.')
        if not (self.site.get('seo') or {}).get('base_url'):
            msg += ('\n\nTip: set your web address in SEO ▸ Site-wide SEO so the site can build a '
                    'sitemap.xml and proper links.')
        msg += '\n\nPublish the updated site now?'
        if QMessageBox.question(self, APP, msg, QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) == QMessageBox.Yes:
            self.publish_disk()
        else:
            self.hint(f'SEO generated for {done} page(s). Publish when you’re ready.')

    def new_master(self):
        self.commit()
        n = len(self.site['masters'])
        m = dict(id=uid(), name=f'Master {chr(65 + n % 26)}', bg='#ffffff', objects=[])
        self.site['masters'].append(m); self.goto_master(m['id'])

    def master_props(self):
        it = self.mlist.currentItem()
        m = next((x for x in self.site['masters'] if it and x['id'] == it.data(Qt.UserRole)), None)
        if not m: return
        name = QLineEdit(m['name']); bgc = [m.get('bg', '#ffffff')]
        bgb = ColorButton(bgc[0], lambda c: (bgc.__setitem__(0, c), bgb.setIcon(swatch_icon(c, 18))), 'Background')
        dlg = form_dialog(self, 'Master Page Properties', [('Name:', name), ('Background:', bgb)])
        if dlg.exec(): self.commit(); m['name'] = name.text().strip() or m['name']; m['bg'] = bgc[0]; self.refresh()

    def delete_master(self):
        it = self.mlist.currentItem()
        if not it: return
        if len(self.site['masters']) < 2: QMessageBox.information(self, APP, 'A site needs at least one master page.'); return
        mid = it.data(Qt.UserRole); m = next(x for x in self.site['masters'] if x['id'] == mid)
        if QMessageBox.question(self, 'Delete Master Page', f'Delete “{m["name"]}”? Pages that use it will switch to another master page.') != QMessageBox.Yes: return
        self.commit(); self.site['masters'].remove(m)
        for p in self.site['pages']:
            if p['master'] == mid: p['master'] = self.site['masters'][0]['id']
        if self.edit_master == mid: self.edit_master = None
        self.refresh()

    # ------------------------------------------------------------ edit ops
    def do_undo(self):
        if self.editor: self.editor.document().undo(); return
        if not self.undo: return
        self.redo.append(self.snapshot()); self.restore(self.undo.pop()); self.dirty = True; self.refresh()

    def do_redo(self):
        if self.editor: self.editor.document().redo(); return
        if not self.redo: return
        self.undo.append(self.snapshot()); self.restore(self.redo.pop()); self.dirty = True; self.refresh()

    def copy(self):
        if self.editor: self.editor.textCursor().selection() and QApplication.clipboard().setText(self.editor.textCursor().selectedText()); return
        self.clip = copy.deepcopy(self.sel_objs()); self.a['paste'].setEnabled(bool(self.clip))

    def cut(self):
        if self.editor:
            c = self.editor.textCursor(); QApplication.clipboard().setText(c.selectedText()); c.removeSelectedText(); return
        self.copy(); self.delete_sel()

    def paste(self):
        if self.editor: self.editor.textCursor().insertText(QApplication.clipboard().text()); return
        if not self.clip: return
        self.commit(); new = []
        for o in copy.deepcopy(self.clip):
            o['id'] = uid(); o['x'] += 16; o['y'] += 16; self.layer().append(o); new.append(o['id'])
        self.clip = [dict(o, x=o['x'] + 16, y=o['y'] + 16) for o in self.clip]
        self.sel = new; self.refresh()

    def duplicate(self):
        if not self.sel: return
        self.commit(); new = []
        for o in copy.deepcopy(self.sel_objs()):
            o['id'] = uid(); o['x'] += 16; o['y'] += 16; o['locked'] = False; self.layer().append(o); new.append(o['id'])
        self.sel = new; self.refresh()

    def delete_sel(self):
        if self.editor: return
        objs = [o for o in self.sel_objs() if not o.get('locked')]
        if not objs: return
        self.commit()
        for o in objs: self.layer().remove(o)
        self.sel = []; self.refresh()

    def order(self, how):
        L = self.layer(); objs = self.sel_objs()
        if not objs: return
        self.commit()
        if how == 'front':
            for o in objs: L.remove(o); L.append(o)
        elif how == 'back':
            for o in reversed(objs): L.remove(o); L.insert(0, o)
        elif how == 'fwd':
            for o in reversed(objs):
                i = L.index(o)
                if i < len(L) - 1: L[i], L[i + 1] = L[i + 1], L[i]
        elif how == 'back1':
            for o in objs:
                i = L.index(o)
                if i > 0: L[i], L[i - 1] = L[i - 1], L[i]
        self.refresh()

    def align(self, how):
        objs = [o for o in self.sel_objs() if not o.get('locked')]
        if not objs: return
        if how in ('disth', 'distv'):
            # Distribute / space evenly: needs at least 3 objects to have a gap to even out.
            if len(objs) < 3:
                self.hint('Select three or more objects to distribute them evenly.'); return
            self.commit()
            if how == 'disth':
                objs.sort(key=lambda o: o['x'] + o['w'] / 2)
                lo = objs[0]['x'] + objs[0]['w'] / 2; hi = objs[-1]['x'] + objs[-1]['w'] / 2
                step = (hi - lo) / (len(objs) - 1)
                for i, o in enumerate(objs[1:-1], 1): o['x'] = round(lo + i * step - o['w'] / 2)
            else:
                objs.sort(key=lambda o: o['y'] + o['h'] / 2)
                lo = objs[0]['y'] + objs[0]['h'] / 2; hi = objs[-1]['y'] + objs[-1]['h'] / 2
                step = (hi - lo) / (len(objs) - 1)
                for i, o in enumerate(objs[1:-1], 1): o['y'] = round(lo + i * step - o['h'] / 2)
            self.refresh(); return
        self.commit()
        if how == 'page' or len(objs) == 1:
            W, Hh = self.site['width'], self.page_h()
            for o in objs:
                if how in ('page', 'hcenter'): o['x'] = round((W - o['w']) / 2)
                elif how == 'left': o['x'] = 0
                elif how == 'right': o['x'] = W - o['w']
                elif how == 'top': o['y'] = 0
                elif how == 'bottom': o['y'] = Hh - o['h']
                elif how == 'vcenter': o['y'] = round((Hh - o['h']) / 2)
        else:
            l = min(o['x'] for o in objs); r = max(o['x'] + o['w'] for o in objs)
            t = min(o['y'] for o in objs); b = max(o['y'] + o['h'] for o in objs)
            for o in objs:
                if how == 'left': o['x'] = l
                elif how == 'right': o['x'] = r - o['w']
                elif how == 'hcenter': o['x'] = round((l + r - o['w']) / 2)
                elif how == 'top': o['y'] = t
                elif how == 'bottom': o['y'] = b - o['h']
                elif how == 'vcenter': o['y'] = round((t + b - o['h']) / 2)
        self.refresh()

    def anchor_toggled(self, v):
        if self._updating: return
        self.studio_set('anchor', 'bottom' if v else None)
        if v: self.make_room_at_bottom()

    def make_room_at_bottom(self, quiet=False):
        """Pages grow where needed, so master objects kept at the bottom never cover page content."""
        grown = 0
        for m in self.site['masters']:
            anchored = [o for o in m['objects'] if o.get('anchor') == 'bottom' and not o.get('hidden')]
            if not anchored: continue
            need = self.site['height'] - min(o['y'] for o in anchored)        # depth of the bottom area
            for p in self.site['pages']:
                if p['master'] != m['id'] or not p['objects']: continue
                ph = p.get('height') or self.site['height']
                bottom = max(o['y'] + o['h'] for o in p['objects'] if not o.get('hidden')) if any(not o.get('hidden') for o in p['objects']) else 0
                extra = bottom + 16 - (ph - need)
                if extra > 0: p['height'] = round(ph + extra); grown += 1
        if grown:
            self.refresh()
            if not quiet: self.hint(f'Made {grown} page(s) taller so the bottom of the master page doesn\'t cover their content.')
        return grown

    def find_repeated(self, share=.8):
        """Objects that appear on most pages using the same master: same kind, same content, same
        horizontal place, and either the same distance from the top or from the bottom."""
        an = self.site.get('assetnames', {})
        def text(o): return re.sub(r'\s+', ' ', H.unescape(re.sub('<[^>]+>', '', o.get('html', '') or o.get('code', '')))).strip()
        def key(o): return (o['type'], o.get('src') or '', text(o), json.dumps(o.get('images')), o.get('shape'), o.get('fill', ''))
        found = []
        for m in self.site['masters']:
            pages = [p for p in self.site['pages'] if p['master'] == m['id']]
            if len(pages) < 2: continue
            groups = {}
            for p in pages:
                ph = p.get('height') or self.site['height']
                for o in p['objects']:
                    if o['type'] == 'shape' and not o.get('fill') and not o.get('strokeW'): continue
                    if o['type'] in ('text', 'artistic', 'button') and not text(o): continue
                    groups.setdefault(key(o), []).append((p, o, ph))
            have = {key(o) for o in m['objects']}
            for k, occ in groups.items():
                pg = {p['id'] for p, _, _ in occ}
                if len(pg) < max(2, share * len(pages)): continue
                geo = collections.Counter((round(o['x']), round(o['w']), round(o['h'])) for _, o, _ in occ).most_common(1)[0][0]
                tops = collections.Counter(round(o['y']) for _, o, _ in occ)
                bots = collections.Counter(round(ph - o['y']) for _, o, ph in occ)
                (top, nt), (bot, nb) = tops.most_common(1)[0], bots.most_common(1)[0]
                if max(nt, nb) < .8 * len(occ): continue          # not in a consistent place
                anchor = 'bottom' if nb > nt else None
                model = next(o for _, o, _ in occ if (round(o['x']), round(o['w']), round(o['h'])) == geo)
                label = an.get(k[1]) or k[2][:60] or TYPE_NAMES[k[0]]
                found.append(dict(master=m, objs=[(p, o) for p, o, _ in occ], model=model, anchor=anchor,
                                  y=top if not anchor else self.site['height'] - bot, pages=len(pg), total=len(pages),
                                  label=f'{TYPE_NAMES[k[0]]}: {label}', already=k in have))
        return found

    def move_common_to_master(self):
        if self.editor: self.finish_edit()
        found = self.find_repeated()
        if not found:
            QMessageBox.information(self, 'Move to Master Page', 'No object appears on most pages, so there is nothing to move.\n\n'
                                    'Objects already on a master page are shown on every page that uses it.'); return
        dlg = QDialog(self); dlg.setWindowTitle('Move Repeated Objects to Master Page'); dlg.resize(620, 360); lay = QVBoxLayout(dlg)
        lab = QLabel('These objects are repeated on most pages. Tick the ones to keep once, on the master page; '
                     'the copies on the individual pages are removed. Your existing master page is kept as it is.')
        lab.setWordWrap(True); lay.addWidget(lab)
        lst = QListWidget(); lay.addWidget(lst)
        for i, f in enumerate(found):
            where = 'kept at the bottom of every page' if f['anchor'] else 'same place on every page'
            extra = ' · already on the master page' if f['already'] else ''
            it = QListWidgetItem(f"{f['label']}\n    on {f['pages']} of {f['total']} pages · {where}{extra}")
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked); it.setData(Qt.UserRole, i); lst.addItem(it)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.button(QDialogButtonBox.Ok).setText('Move to Master Page')
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if not dlg.exec(): return
        chosen = [found[lst.item(i).data(Qt.UserRole)] for i in range(lst.count()) if lst.item(i).checkState() == Qt.Checked]
        if not chosen: return
        self.commit(); removed = 0
        for f in chosen:
            if not f['already']:
                o = copy.deepcopy(f['model']); o['id'] = uid(); o['y'] = f['y']; o['locked'] = False
                if f['anchor']: o['anchor'] = 'bottom'
                f['master']['objects'].append(o)
            for p, o in f['objs']:
                if o in p['objects']: p['objects'].remove(o); removed += 1
        self.sel = []; self.refresh(); self.make_room_at_bottom(quiet=True)
        self.hint(f'Moved {len(chosen)} object(s) to the master page and removed {removed} copies from the pages.')

    def toggle_lock(self):
        objs = self.sel_objs()
        if not objs: return
        self.commit(); v = not objs[0].get('locked')
        for o in objs: o['locked'] = v
        self.refresh()

    def toggle_hidden(self):
        ids = [it.data(Qt.UserRole) for it in self.layers.selectedItems() if it.data(Qt.UserRole)]
        objs = [o for o in self.layer() if o['id'] in ids]
        if not objs: return
        self.commit(); v = not objs[0].get('hidden')
        for o in objs: o['hidden'] = v
        if v: self.sel = []
        self.refresh()

    def context_menu(self, gpos, hit=None):
        m = QMenu(self)
        if hit is not None and hit.master:
            # Master-page objects aren't selectable on a normal page, but the nav bar is the one
            # thing people routinely want to change, so offer it right here under the cursor.
            mo = hit.o
            if mo['type'] == 'nav':
                m.addAction(ticon(['application-menu', 'view-list-details'], '☰'),
                            'Edit navigation bar…', lambda: self.edit_object(mo))
            cur = self.page()
            if cur and cur.get('master'):
                m.addAction(ticon(['document-edit'], ''), 'Edit master page…',
                            lambda: self.goto_master(cur['master']))
            if not m.isEmpty(): m.exec(gpos)
            return
        if self.sel:
            for k in ('cut', 'copy', 'paste', 'dup', 'delete'): m.addAction(self.a[k])
            m.addSeparator(); m.addAction(self.a['link'])
            ar = m.addMenu('Arrange'); [ar.addAction(self.a[k]) for k in ('front', 'fwd', 'back1', 'back')]
            m.addAction(self.a['lock'])
            o = self.sel_objs()[0]
            if o['type'] in ('text', 'artistic', 'button'): m.addAction('Edit Text', lambda: self.start_edit(o))
            if o['type'] in ('text', 'artistic', 'button') and o.get('html'):
                m.addAction(ticon(['insert-table', 'table'], ''), 'Convert to Table…', self.text_to_table)
            if o['type'] == 'picture':
                m.addAction('Replace Picture…', lambda: self.pick_picture(o))
                m.addAction(ticon(['view-preview'], '◳'), 'Rollover and Pop-up…', lambda: self.rollover_dialog(o))
                if o.get('src'):
                    m.addAction(ticon(['draw-brush', 'krita'], '🖌'), 'Edit in PAINTcanvas', lambda: self.edit_in_paint(o['src']))
                    self._pic_adjust_menu(m, o['src'])
            if o['type'] in ('table', 'form', 'html'): m.addAction('Edit…', lambda: self.edit_object(o))
            if o['type'] in self.FX_OBJ: m.addAction('Filter Effects…', self.effects_dialog)
            m.addAction(ticon(['chronometer', 'media-playback-start'], '✦'),
                        'Animate on Scroll…' + ('  (' + ANIM_LABELS.get(o.get('anim', ''), '') + ')' if o.get('anim') else ''),
                        self.anim_dialog)
            m.addAction('Transform — Position & Size…', self.transform_dialog)
            cur_anc = sanitise_anchor(o.get('anchor_name') or '')
            m.addAction(ticon(['bookmark-new', 'bookmarks'], '⚓'),
                        'Anchor name…' + (f'  ({cur_anc})' if cur_anc else ''), self.anchor_dialog)
        else:
            m.addAction(self.a['paste']); m.addSeparator(); m.addAction(self.a['pageprops']); m.addAction(self.a['newpage'])
        m.exec(gpos)

    def toggle_rulers(self):
        on = self.a['rulers'].isChecked()
        for w in self.ruler_widgets: w.setVisible(on)
        self.settings.setValue('rulers', on)

    def toggle_crosshair(self, *_):
        self.crosshair = not self.crosshair
        a = self.a.get("crosshair")
        if a is not None and a.isChecked() != self.crosshair:
            a.blockSignals(True); a.setChecked(self.crosshair); a.blockSignals(False)
        self.view.viewport().setCursor(Qt.CrossCursor if self.crosshair else Qt.ArrowCursor)
        self.view.viewport().update()
        if getattr(self, "corner_toggle", None): self.corner_toggle.update()

    def toggle_grid(self):
        self.show_grid = self.a['grid'].isChecked(); self.settings.setValue('grid', self.show_grid); self.view.viewport().update()

    def toggle_snap(self):
        self.snap_grid = self.a['snap'].isChecked(); self.settings.setValue('snap', self.snap_grid)

    # ------------------------------------------------------------ files
    def recent_files(self):
        r = self.settings.value('recent', [], type=list) or []
        return [p for p in r if isinstance(p, str) and os.path.exists(p)]

    def add_recent(self, path):
        r = [path] + [p for p in self.recent_files() if p != path]
        self.settings.setValue('recent', r[:10])
        _justapps_recent('webcreator', path)

    def maybe_save(self):
        if self.editor: self.finish_edit()
        if not self.dirty: return True
        r = QMessageBox.question(self, APP, f'Save changes to “{self.site["name"]}” before closing it?',
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if r == QMessageBox.Save: return self.save()
        return r == QMessageBox.Discard

    def set_site(self, site, path=None):
        _PIX.clear()   # drop the cached asset pixmaps so a reopened/updated file shows its current images
        for layer in [p['objects'] for p in site['pages']] + [m['objects'] for m in site['masters']]:
            for i, o in enumerate(layer):
                if o['type'] == 'html' and 'class="share"' in o.get('code', '') and 'data-net' in o.get('code', ''):
                    nets = [{'fb': 'facebook', 'li': 'linkedin', 'mail': 'email'}.get(n, n) for n in re.findall(r'data-net="(\w+)"', o['code'])]
                    n = mk('share', o['x'], o['y'], o['w'], o['h'], nets=[x for x in nets if x in NET]); n['id'] = o['id']
                    for k in ('anchor', 'locked', 'hidden'):
                        if o.get(k): n[k] = o[k]
                    layer[i] = n
        for layer in [p['objects'] for p in site['pages']] + [m['objects'] for m in site['masters']]:
            for o in layer:
                if o['type'] in ('text', 'artistic', 'button') and 'style=' in o.get('html', ''): lift_text_format(o)
        self.site = site; self.site.setdefault('assets', {}); self.path = path; self.dirty = False
        self.undo, self.redo = [], []; self.cur_page = site['pages'][0]['id']; self.edit_master = None; self.sel = []
        _PIX.clear(); self.refresh(); QTimer.singleShot(0, self.view.fit_width)

    def startup(self):
        if not self.maybe_save(): return
        dlg = StartupAssistant(self); self.startup_dlg = dlg
        if dlg.exec():
            if dlg.result_update: self.install_update(); return
            if dlg.result_site: self.set_site(dlg.result_site)
            elif dlg.result_path: self.load_path(dlg.result_path)
            elif dlg.result_webplus: self.load_webplus(*dlg.result_webplus)
            elif dlg.result_url: self.open_url_as_site(dlg.result_url)
            elif dlg.result_import: self.import_folder(skip_save_check=True)

    def import_text(self):
        """Read a .txt, .html/.htm or Markdown file and drop its text onto the current
        page as a text box. HTML keeps basic structure; plain text and Markdown become
        paragraphs (blank-line separated), with simple Markdown headings/emphasis."""
        last = self.settings.value('importTextDir', os.path.expanduser('~'))
        path, _ = QFileDialog.getOpenFileName(self, 'Import Text — choose a file', last,
                                              'Text, Word and web files (*.txt *.text *.md *.markdown *.docx *.html *.htm);;All files (*)')
        if not path: return
        self.settings.setValue('importTextDir', os.path.dirname(path))
        ext = os.path.splitext(path)[1].lower()
        if ext == '.docx':
            try:
                import docx
            except ImportError:
                QMessageBox.warning(self, 'Import Text',
                    'Reading a Word .docx needs the python-docx package.\n'
                    'Install it:  sudo pacman -S python-docx   (or: pip install python-docx)'); return
            try:
                d = docx.Document(path)
            except Exception as ex:
                QMessageBox.warning(self, 'Import Text', f"Couldn't open that Word file.\n{ex}"); return
            paras = []
            for pa in d.paragraphs:
                txt = (pa.text or '').strip()
                if not txt: continue
                style = (pa.style.name or '').lower() if pa.style else ''
                if 'heading' in style:
                    paras.append(f'<h3>{H.escape(txt)}</h3>')
                else:
                    paras.append(f'<p>{H.escape(txt)}</p>')
            html = '\n'.join(paras)
        else:
            try:
                with open(path, 'rb') as fh:
                    raw = fh.read()
                text = raw.decode('utf-8', errors='replace')
            except OSError as ex:
                QMessageBox.warning(self, 'Import Text', f"Couldn't read that file.\n{ex}"); return
            html = self._text_to_html(text, ext)
        if not html:
            QMessageBox.warning(self, 'Import Text', 'That file had no readable text in it.'); return
        # place a text box near the top-left of the current view, a comfortable width
        c = self.view.mapToScene(self.view.viewport().rect().center())
        o = mk('text', 0, 0)
        o['w'] = min(640, max(320, self.site['width'] - 80))
        o['h'] = 400
        o['html'] = html
        o['x'] = self.view.snap(max(0, c.x() - o['w'] / 2))
        o['y'] = self.view.snap(max(0, c.y() - o['h'] / 2))
        self.add_object(o)
        self.set_tool('pointer')
        self.hint(f'Imported text from “{os.path.basename(path)}”. Drag its handles to resize the box.')

    def _text_to_html(self, text, ext):
        """Convert file contents to the simple <p>/<h3>/<b>/<i> HTML the text boxes use."""
        if ext in ('.html', '.htm'):
            try:
                from bs4 import BeautifulSoup
            except ImportError:
                BeautifulSoup = None
            if BeautifulSoup is not None:
                soup = BeautifulSoup(text, 'html.parser')
                for bad in soup(['script', 'style', 'head', 'nav', 'footer']):
                    bad.decompose()
                root = soup.body or soup
                parts = []
                for el in root.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'li', 'blockquote']):
                    t = re.sub(r'\s+', ' ', el.get_text(' ', strip=True))
                    if not t: continue
                    if el.name in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
                        parts.append(f'<h3>{H.escape(t)}</h3>')
                    elif el.name == 'li':
                        parts.append(f'<p>• {H.escape(t)}</p>')
                    else:
                        parts.append(f'<p>{H.escape(t)}</p>')
                if parts:
                    return ''.join(parts)
            # fall through to plain-text handling if bs4 missing or found nothing
            text = re.sub(r'<[^>]+>', ' ', text)
            text = H.unescape(text)
        # plain text / markdown: blocks separated by blank lines
        is_md = ext in ('.md', '.markdown')
        blocks = re.split(r'\n\s*\n', text.strip())
        out = []
        for blk in blocks:
            blk = blk.strip()
            if not blk: continue
            if is_md:
                mh = re.match(r'^(#{1,6})\s+(.*)$', blk)
                if mh:
                    out.append(f'<h3>{self._md_inline(mh.group(2).strip())}</h3>'); continue
                # list block: each line starting with - or *
                lines = blk.splitlines()
                if all(re.match(r'^\s*[-*+]\s+', ln) for ln in lines):
                    for ln in lines:
                        item = re.sub(r'^\s*[-*+]\s+', '', ln)
                        out.append(f'<p>• {self._md_inline(item.strip())}</p>')
                    continue
                out.append('<p>' + self._md_inline(' '.join(l.strip() for l in blk.splitlines())) + '</p>')
            else:
                joined = ' '.join(l.strip() for l in blk.splitlines())
                out.append(f'<p>{H.escape(joined)}</p>')
        return ''.join(out)

    @staticmethod
    def _md_inline(s):
        """Escape then apply **bold** / *italic* Markdown to a single line."""
        s = H.escape(s)
        s = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', s)
        s = re.sub(r'(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)', r'<i>\1</i>', s)
        return s

    def open_url_as_site(self, url):
        """Import a single web page from its URL as a new one-page site."""
        if not re.match(r'https?://', url, re.I): url = 'https://' + url
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: data = self._download(url)
        finally: QApplication.restoreOverrideCursor()
        if not data:
            QMessageBox.warning(self, APP, 'Could not fetch that web address.\n\nCheck the link and your internet connection.'); return
        art = parse_article(data, url)
        site = tpl_blank(art['title'] or 'Imported page')
        W = site['width']
        head = mk('text', 28, 60, W - 56, 70, html=f'<h1>{esc(art["title"])}</h1>')
        body = mk('text', 28, 150, W - 56, 500, html=art.get('body_html') or f'<p>{esc(art.get("excerpt", ""))}</p>')
        site['pages'][0]['objects'] = [head, body]
        site['pages'][0]['height'] = max(site['height'], 760)
        self.set_site(site); self.dirty = True; self.update_title()
        self.hint(f'Imported “{art["title"]}” from the web — edit and lay it out as you like.')

    def import_folder(self, skip_save_check=False):
        if not skip_save_check and not self.maybe_save(): return
        last = self.settings.value('importDir', os.path.expanduser('~'))
        folder = QFileDialog.getExistingDirectory(self, 'Import Website Folder — choose the folder that holds the site', last)
        if not folder: return
        self.settings.setValue('importDir', os.path.dirname(folder))
        from PySide6.QtWidgets import QProgressDialog
        pd = QProgressDialog('Reading pages…', 'Cancel', 0, 100, self); pd.setWindowTitle('Import Website'); pd.setMinimumDuration(0)
        pd.setWindowModality(Qt.WindowModal)
        def progress(i, n, msg):
            pd.setMaximum(n); pd.setValue(i); pd.setLabelText(msg); QApplication.processEvents()
            return not pd.wasCanceled()
        renderer = None
        try:
            renderer = PageRenderer()
        except Exception:
            renderer = None   # web engine not installed: use the simpler flowing layout
        try:
            site = import_site_folder(folder, progress, render=renderer)
        except Exception as ex:
            if renderer: renderer.close()
            pd.close(); QMessageBox.warning(self, 'Import Website', str(ex)); return
        pd.close()
        if renderer: renderer.close()
        missing = site.pop('_import_missing', [])
        self.set_site(site); self.dirty = True; self.update_title()
        msg = (f'Imported {len(site["pages"])} pages from “{os.path.basename(folder)}”.\n\n'
               'Pages were rebuilt from the original layout: check each one and tidy anything that moved. '
               f'Save the site (File ▸ Save As) to keep it as a {EXT} file.')
        if missing: msg += f'\n\n{len(missing)} picture(s) referred to by the pages were not in the folder, for example: {missing[0]}'
        QMessageBox.information(self, 'Import Website', msg)

    def open_dialog(self):
        if not self.maybe_save(): return
        start = os.path.dirname(self.path) if self.path else os.path.expanduser('~')
        path, _ = QFileDialog.getOpenFileName(self, 'Open Site', start, f'WEBcreator sites (*{EXT});;All files (*)')
        if path: self.load_path(path)

    # ------------------------------------------------- Serif WebPlus (.wpp)
    def webplus_root(self, ask=True):
        """The Serif-for-Linux checkout that reads a .wpp, asking for it once."""
        root = wpp_reader_root(self.settings.value('serifRoot', '') or None)
        if root or not ask: return root
        QMessageBox.information(
            self, 'Open WebPlus Site',
            'Reading a WebPlus .wpp needs the Serif-for-Linux reader, which this app '
            "could not find.\n\nChoose the folder of the serif-linux checkout — the one "
            'that holds a “serif” folder with webplus.py in it.')
        folder = QFileDialog.getExistingDirectory(self, 'Where is the serif-linux checkout?',
                                                  os.path.expanduser('~'))
        if not folder: return None
        root = wpp_reader_root(folder, only_hint=True)
        if not root:
            QMessageBox.warning(self, 'Open WebPlus Site',
                                f'{folder} does not hold serif/webplus.py, so it cannot read a .wpp.')
            return None
        self.settings.setValue('serifRoot', root)
        return root

    def open_webplus(self, skip_save_check=False):
        if not skip_save_check and not self.maybe_save(): return
        root = self.webplus_root()
        if not root: return
        last = self.settings.value('wppDir', os.path.expanduser('~'))
        path, _ = QFileDialog.getOpenFileName(self, 'Open WebPlus Site', last,
                                              f'WebPlus publications (*{WPP_EXT});;All files (*)')
        if not path: return
        self.settings.setValue('wppDir', os.path.dirname(path))
        return self.load_webplus(path, root)

    def load_webplus(self, path, root=None):
        root = root or self.webplus_root()
        if not root: return False
        from PySide6.QtWidgets import QProgressDialog
        pd = QProgressDialog('Reading the publication…', 'Cancel', 0, 100, self)
        pd.setWindowTitle('Open WebPlus Site'); pd.setMinimumDuration(0)
        pd.setWindowModality(Qt.WindowModal)
        def progress(i, n, msg):
            pd.setMaximum(n); pd.setValue(i); pd.setLabelText(msg); QApplication.processEvents()
            return not pd.wasCanceled()
        try:
            site = import_webplus_file(path, root, progress)
        except Exception as ex:
            pd.close()
            QMessageBox.warning(self, 'Open WebPlus Site',
                                f"Couldn't open {os.path.basename(path)}.\n\n{ex}")
            return False
        pd.close()
        notes = site.pop('_wpp_notes', {})
        site.pop('_wpp_source', None)
        self.set_site(site); self.dirty = True; self.update_title()
        self.settings.setValue('serifRoot', root)
        QMessageBox.information(self, 'Open WebPlus Site', wpp_summary(site, path, notes))
        return True

    def load_path(self, path):
        try:
            with open(path, encoding='utf-8') as fh: data = json.load(fh)
            site = data.get('site', data)
            assert site.get('pages') and site.get('masters')
        except Exception as ex:
            QMessageBox.warning(self, APP, f"Couldn't open {os.path.basename(path)}.\nIt isn't a {APP} site file, or it is damaged.\n\n{ex}")
            return False
        self.set_site(site, path); self.add_recent(path); return True

    def save(self):
        if self.editor: self.finish_edit()
        if not self.path: return self.save_as()
        return self.write(self.path)

    def save_as(self):
        if self.editor: self.finish_edit()
        start = self.path or os.path.join(_just_dir('docs'), re.sub(r'[^\w -]+', '', self.site['name']).strip() + EXT)
        path, _ = QFileDialog.getSaveFileName(self, 'Save Site As', start, f'WEBcreator sites (*{EXT})')
        if not path: return False
        if not path.endswith(EXT): path += EXT
        return self.write(path)

    def write(self, path):
        try:
            used = set()
            for o in [o for p in self.site['pages'] for o in p['objects']] + [o for m in self.site['masters'] for o in m['objects']]:
                if o.get('src'): used.add(o['src'])
                used.update(o.get('images') or [])
                if o.get('link') and o['link'].get('type') == 'file': used.add(o['link'].get('target'))
                used.update(re.findall(r'wcfile:([0-9a-f]+)', o.get('html', '')))
            if self.site.get('bgimage'): used.add(self.site['bgimage'])
            out = dict(self.site); out['assets'] = {k: v for k, v in self.site['assets'].items() if k in used}
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as fh: json.dump({'app': APP, 'version': VERSION, 'site': out}, fh)
            os.replace(tmp, path)
        except OSError as ex:
            QMessageBox.warning(self, APP, f"Couldn't save to {path}.\n{ex}"); return False
        self.path = path; self.dirty = False; self.add_recent(path); self.update_title()
        self.hint(f'Saved to {path}'); return True

    # ------------------------------------------------------------ preview & publish
    def preview_page(self):
        if self.editor: self.finish_edit()
        self._preview(self.page()['file'])

    def preview_site(self):
        if self.editor: self.finish_edit()
        self._preview(self.site['pages'][0]['file'])

    def _build_preview(self, file):
        """Build the whole site into the preview folder and return the full path
        to `file` within it (or None, having shown a warning, on failure)."""
        try:
            for f in os.listdir(self.preview_dir):
                fp = os.path.join(self.preview_dir, f)
                if os.path.isfile(fp): os.remove(fp)
            publish_site(self.site, self.preview_dir)
        except Exception as ex:
            # Catch ANY build error (a bad image used to crash this and kill preview silently).
            QMessageBox.warning(self, APP, f"Couldn't build the preview.\n{ex}"); return None
        target = os.path.join(self.preview_dir, file)
        if not os.path.exists(target):
            QMessageBox.warning(self, APP, "The preview page couldn't be found after building."); return None
        return target

    def _preview(self, file):
        target = self._build_preview(file)
        if not target: return
        if not open_external(target, is_file=True):
            QMessageBox.warning(self, APP, "Couldn't open a web browser to show the preview.")
            return
        self.hint('Preview opened in your web browser.')

    def preview_device(self, which='current'):
        """In-app preview with Website / Tablet / Phone widths. `which` picks the
        start page: 'current' = the page being edited, 'home' = the site's first page."""
        if self.editor: self.finish_edit()
        file = self.page()['file'] if which == 'current' else self.site['pages'][0]['file']
        target = self._build_preview(file)
        if not target: return
        dlg = DevicePreviewDialog(self, target, os.path.basename(file))
        dlg.show()
        self._device_preview = dlg   # keep a reference so it isn't garbage-collected
        self.hint('Preview window opened — switch between Website, Tablet and Phone at the top.')

    # ------------------------------------------------------------ Netlify CLI
    def _netlify_cli_token(self):
        """The auth token from an existing `netlify-cli login`
        (~/.config/netlify/config.json). Returns '' if not logged in.

        We read it ourselves and pass it on to the CLI as NETLIFY_AUTH_TOKEN so
        a deploy works no matter what minimal environment the app was launched
        in (a desktop/GUI launcher often has a different HOME/XDG_CONFIG_HOME, so
        the CLI can fail to find its own login and report 'Unauthorized: could
        not retrieve project' even though the user is signed in)."""
        try:
            with open(os.path.expanduser('~/.config/netlify/config.json')) as fh:
                cfg = json.load(fh)
        except (OSError, ValueError):
            return ''
        users = cfg.get('users') or {}
        # Prefer the active user id if the config names one, else any with a token.
        uid = cfg.get('userId')
        order = ([users[uid]] if uid in users else []) + [u for k, u in users.items() if k != uid]
        for info in order:
            tok = ((info or {}).get('auth') or {}).get('token')
            if tok: return tok.strip()
        return ''

    def netlify_token(self):
        """A Netlify access token: env NETLIFY_AUTH_TOKEN wins, then a stored
        ~/.config/webcreator/netlify_token, then an existing netlify-cli login."""
        tok = (os.environ.get('NETLIFY_AUTH_TOKEN') or '').strip()
        if tok: return tok
        try:
            with open(os.path.expanduser('~/.config/webcreator/netlify_token')) as fh:
                tok = fh.read().strip()
                if tok: return tok
        except OSError:
            pass
        return self._netlify_cli_token()

    def netlify_ready(self):
        """True if we can deploy without asking the user to sign in — a token
        from the env, a stored file, or an existing netlify-cli login."""
        return bool(self.netlify_token())

    def _netlify_env(self):
        env = dict(os.environ)
        tok = self.netlify_token()
        if tok: env['NETLIFY_AUTH_TOKEN'] = tok
        return env

    def _netlify_cmd(self):
        """The command to run the Netlify CLI. Prefer a globally installed
        binary (fast — no npx resolution), falling back to `npx --yes netlify-cli`."""
        for exe in ('netlify', 'netlify-cli', 'ntl'):
            p = shutil.which(exe)
            if p: return [p]
        return ['npx', '--yes', 'netlify-cli']

    def _run_netlify(self, args, timeout=300, busy_msg=None):
        """Run the Netlify CLI with <args>; return (ok, stdout, stderr). ok is
        False on a missing CLI, a timeout, a cancel or a non-zero exit.

        Runs via QProcess with a local event loop so the GUI stays alive while
        the deploy uploads: the 'please wait' dialog keeps animating (not frozen)
        and the user can Cancel. subprocess.run would block the UI thread and the
        dialog would look hung — which is exactly what made publishing feel stuck."""
        from PySide6.QtCore import QProcess, QProcessEnvironment, QEventLoop, QTimer
        from PySide6.QtWidgets import QProgressDialog
        cmd = self._netlify_cmd() + list(args)
        proc = QProcess(self)
        qenv = QProcessEnvironment.systemEnvironment()
        tok = self.netlify_token()
        if tok: qenv.insert('NETLIFY_AUTH_TOKEN', tok)
        proc.setProcessEnvironment(qenv)
        out, err = [], []
        proc.readyReadStandardOutput.connect(
            lambda: out.append(bytes(proc.readAllStandardOutput()).decode('utf-8', 'replace')))
        proc.readyReadStandardError.connect(
            lambda: err.append(bytes(proc.readAllStandardError()).decode('utf-8', 'replace')))
        loop = QEventLoop()
        st = {'cancelled': False, 'timed_out': False}
        proc.finished.connect(lambda *a: loop.quit())
        # Cancellable, animated busy dialog (indeterminate 0..0 range = spinning).
        dlg = QProgressDialog(busy_msg or 'Working with Netlify…', 'Cancel', 0, 0, self)
        dlg.setWindowTitle(APP); dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0); dlg.setAutoClose(False); dlg.setAutoReset(False); dlg.setValue(0)
        dlg.canceled.connect(lambda: (st.__setitem__('cancelled', True), proc.kill(), loop.quit()))
        dlg.show()
        tmr = QTimer(); tmr.setSingleShot(True)
        tmr.timeout.connect(lambda: (st.__setitem__('timed_out', True), proc.kill(), loop.quit()))
        tmr.start(int(timeout * 1000))
        proc.start(cmd[0], cmd[1:])
        if not proc.waitForStarted(5000):
            tmr.stop(); dlg.close()
            return False, '', ('Node.js / npx was not found. Install Node.js to deploy straight to Netlify, '
                               'or use the drag-and-drop option below.')
        loop.exec()
        tmr.stop(); dlg.close()
        if proc.state() != QProcess.NotRunning:
            proc.kill(); proc.waitForFinished(2000)
        out_s, err_s = ''.join(out), ''.join(err)
        if st['cancelled']:
            return False, out_s, 'Publishing was cancelled.'
        if st['timed_out']:
            return False, out_s, f'Netlify took longer than {timeout} seconds and was stopped.'
        ok = proc.exitStatus() == QProcess.NormalExit and proc.exitCode() == 0
        return ok, out_s, err_s

    def _netlify_not_authed(self, out, err):
        blob = (out + '\n' + err).lower()
        return ('not logged in' in blob or 'not authenticated' in blob or 'no auth' in blob
                or 'netlify_auth_token' in blob or 'login' in blob and 'netlify' in blob)

    def publish_netlify(self, folder, files=None):
        """Deploy the published folder to the SAME Netlify site every time (so
        re-publishing updates the live site instead of creating a duplicate).
        Links to a site first if we haven't got one stored. On success shows a
        short popup with how many pages/files changed, not the full guide."""
        import os as _os
        net = self.site.setdefault('netlify', {})
        if not self.netlify_ready():
            if QMessageBox.question(self, APP,
                    'To update your live Netlify site from here you need to connect your Netlify '
                    'account once.\n\nEither run “npx netlify-cli login” in a terminal, or paste a '
                    'Netlify personal access token now (it will be saved to '
                    '~/.config/webcreator/netlify_token).\n\nPaste a token now?') == QMessageBox.Yes:
                tok, ok = QInputDialog.getText(self, 'Netlify token', 'Netlify personal access token:',
                                               QLineEdit.Password)
                if ok and tok.strip():
                    cfg = _os.path.expanduser('~/.config/webcreator'); _os.makedirs(cfg, exist_ok=True)
                    with open(_os.path.join(cfg, 'netlify_token'), 'w') as fh: fh.write(tok.strip())
                    try: _os.chmod(_os.path.join(cfg, 'netlify_token'), 0o600)
                    except OSError: pass
                else:
                    return
            else:
                return
        if not net.get('site_id'):
            if not self.link_netlify(): return
        self.hint('Deploying to Netlify…')
        ok, out, err = self._run_netlify(
            ['deploy', '--prod', '--dir', folder, '--site', net['site_id']],
            busy_msg='Deploying to Netlify — uploading your site…\n\n'
                     'This can take a minute or two (longer the first time).\n'
                     'You can keep working, or Cancel to stop.')
        if not ok and 'cancelled' in err.lower():
            return
        if not ok and self._netlify_not_authed(out, err):
            QMessageBox.warning(self, APP, 'Netlify says you are not signed in.\n\nRun '
                                '“npx netlify-cli login” in a terminal once, then try again.')
            return
        m = re.search(r'https?://[^\s]+', out)
        live = m.group(0) if m else (net.get('url') or '')
        tail = '\n'.join((out + '\n' + err).strip().splitlines()[-12:])
        if ok:
            # Short, friendly confirmation: how much changed this publish.
            stats = getattr(publish_site, 'last_stats', None) or {}
            nch = stats.get('pages_changed'); tot = stats.get('pages_total')
            nfiles = len(stats.get('changed_files', []) or [])
            if tot is None:
                changed_line = ''
            elif nch == 0:
                changed_line = 'No pages had changed since last time — the live site is already up to date.'
            else:
                changed_line = (f'{nch} of {tot} page(s) changed'
                                + (f' ({nfiles} file(s) uploaded)' if nfiles else '')
                                + ' — only the changes were sent.')
            dlg = QDialog(self); dlg.setWindowTitle('Live site updated'); dlg.setMinimumWidth(460)
            dv = QVBoxLayout(dlg)
            head = QLabel('<b>Your live site was updated.</b>'
                          + (f'<br>{esc(live)}' if live else ''))
            head.setWordWrap(True); head.setTextFormat(Qt.RichText); dv.addWidget(head)
            if changed_line:
                cl = QLabel(changed_line); cl.setWordWrap(True); cl.setStyleSheet('color:palette(placeholder-text)'); dv.addWidget(cl)
            row = QHBoxLayout()
            if live:
                b = QPushButton('Open the live site'); b.clicked.connect(lambda: open_external(live)); row.addWidget(b)
            opt = QPushButton('Publishing options…')
            opt.setToolTip('Change which Netlify site to update, or see other ways to host (drag-drop, GitHub Pages…)')
            opt.clicked.connect(lambda: (dlg.accept(), self.go_online(folder, files if files is not None
                                                                      else publish_site(self.site, folder))))
            row.addWidget(opt); row.addStretch(); dv.addLayout(row)
            bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(dlg.reject); bb.accepted.connect(dlg.accept)
            dv.addWidget(bb); dlg.exec()
        else:
            dlg = QDialog(self); dlg.setWindowTitle('Netlify deploy'); dlg.setMinimumWidth(600)
            dv = QVBoxLayout(dlg)
            dv.addWidget(QLabel('<b>The deploy did not finish.</b> Details below; the drag-and-drop '
                                'option still works as a fallback.'))
            log = QPlainTextEdit(tail); log.setReadOnly(True); log.setFixedHeight(180); dv.addWidget(log)
            row = QHBoxLayout()
            gb = QPushButton('Other ways to publish…')
            gb.clicked.connect(lambda: (dlg.accept(), self.go_online(folder, files if files is not None
                                                                     else publish_site(self.site, folder))))
            row.addWidget(gb); row.addStretch(); dv.addLayout(row)
            bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(dlg.reject); bb.accepted.connect(dlg.accept)
            dv.addWidget(bb); dlg.exec()

    def _run_shell(self, script, cwd=None, timeout=300, busy_msg=None):
        """Run a bash <script> (one -c string) behind a cancellable, animated
        'please wait' dialog so the GUI stays alive during a network push.
        Mirrors _run_netlify's QProcess pattern. Returns (ok, stdout, stderr)."""
        from PySide6.QtCore import QProcess, QProcessEnvironment, QEventLoop, QTimer
        from PySide6.QtWidgets import QProgressDialog
        bash = shutil.which('bash') or '/bin/bash'
        proc = QProcess(self)
        proc.setProcessEnvironment(QProcessEnvironment.systemEnvironment())
        if cwd: proc.setWorkingDirectory(cwd)
        out, err = [], []
        proc.readyReadStandardOutput.connect(
            lambda: out.append(bytes(proc.readAllStandardOutput()).decode('utf-8', 'replace')))
        proc.readyReadStandardError.connect(
            lambda: err.append(bytes(proc.readAllStandardError()).decode('utf-8', 'replace')))
        loop = QEventLoop()
        st = {'cancelled': False, 'timed_out': False}
        proc.finished.connect(lambda *a: loop.quit())
        dlg = QProgressDialog(busy_msg or 'Working…', 'Cancel', 0, 0, self)
        dlg.setWindowTitle(APP); dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0); dlg.setAutoClose(False); dlg.setAutoReset(False); dlg.setValue(0)
        dlg.canceled.connect(lambda: (st.__setitem__('cancelled', True), proc.kill(), loop.quit()))
        dlg.show()
        tmr = QTimer(); tmr.setSingleShot(True)
        tmr.timeout.connect(lambda: (st.__setitem__('timed_out', True), proc.kill(), loop.quit()))
        tmr.start(int(timeout * 1000))
        proc.start(bash, ['-c', script])
        if not proc.waitForStarted(5000):
            tmr.stop(); dlg.close()
            return False, '', 'Could not start bash to run the publish commands.'
        loop.exec()
        tmr.stop(); dlg.close()
        if proc.state() != QProcess.NotRunning:
            proc.kill(); proc.waitForFinished(2000)
        out_s, err_s = ''.join(out), ''.join(err)
        if st['cancelled']:
            return False, out_s, 'Publishing was cancelled.'
        if st['timed_out']:
            return False, out_s, f'The publish took longer than {timeout} seconds and was stopped.'
        ok = proc.exitStatus() == QProcess.NormalExit and proc.exitCode() == 0
        return ok, out_s, err_s

    def publish_github(self, folder, files=None):
        """Deploy <folder> to this site's GitHub Pages repo. Per-site: only a site
        carrying a site['github'] config comes here (the app still defaults to
        Netlify everywhere else). Writes .nojekyll + CNAME so Pages keeps serving
        the custom domain, then commits the published folder and pushes over SSH.

        The push adopts the remote tip first (fetch + soft reset) so a re-publish
        is always a fast-forward — the folder is a build artifact, so the app's
        output is the source of truth, not the local git history."""
        import shlex
        gh = self.site.get('github') or {}
        repo = gh.get('repo', '')
        remote = gh.get('remote') or (f'git@github.com:{repo}.git' if repo else '')
        branch = gh.get('branch') or 'main'
        cname = gh.get('cname', '')
        if not remote:
            QMessageBox.warning(self, APP, 'This site has no GitHub repository configured.')
            return
        self.hint('Publishing to GitHub Pages…')
        q = shlex.quote
        lines = ['set -e', f'cd {q(folder)}',
                 'git init -q 2>/dev/null || true',
                 'git config user.name "Jan Szafranski" 2>/dev/null || true',
                 'git config user.email "jan.szafranski@gmail.com" 2>/dev/null || true',
                 '> .nojekyll']
        if cname:
            lines.append(f'printf %s {q(cname)} > CNAME')   # keep the custom domain on every push
        lines += [f'git remote remove origin 2>/dev/null || true',
                  f'git remote add origin {q(remote)}',
                  f'if git fetch -q origin {q(branch)} 2>/dev/null; then git reset --soft origin/{q(branch)} || true; fi',
                  'git add -A',
                  f'git commit -q -m "Publish from WEBcreator $(date -u +%Y-%m-%dT%H:%M:%SZ)" || true',
                  f'git push origin HEAD:{q(branch)}']
        ok, out, err = self._run_shell(
            '\n'.join(lines), cwd=folder, timeout=300,
            busy_msg='Publishing to GitHub Pages — pushing your site…\n\n'
                     'This uploads only the changes and usually takes a few seconds.\n'
                     'You can Cancel to stop.')
        if not ok and 'cancelled' in (err or '').lower():
            return
        live = gh.get('url') or (f'https://{cname}' if cname else (f'https://github.com/{repo}' if repo else ''))
        tail = '\n'.join((out + '\n' + err).strip().splitlines()[-14:])
        if ok:
            dlg = QDialog(self); dlg.setWindowTitle('Live site updated'); dlg.setMinimumWidth(480)
            dv = QVBoxLayout(dlg)
            head = QLabel('<b>Your live site was published to GitHub Pages.</b>'
                          + (f'<br>{esc(live)}' if live else ''))
            head.setWordWrap(True); head.setTextFormat(Qt.RichText); dv.addWidget(head)
            note = QLabel('GitHub Pages can take up to a minute to show the change after a push.')
            note.setWordWrap(True); note.setStyleSheet('color:palette(placeholder-text)'); dv.addWidget(note)
            row = QHBoxLayout()
            if live:
                b = QPushButton('Open the live site'); b.clicked.connect(lambda: open_external(live)); row.addWidget(b)
            of = QPushButton('Open the folder'); of.clicked.connect(lambda: open_external(folder, is_file=True))
            row.addWidget(of); row.addStretch(); dv.addLayout(row)
            bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(dlg.reject); bb.accepted.connect(dlg.accept)
            dv.addWidget(bb); dlg.exec()
        else:
            dlg = QDialog(self); dlg.setWindowTitle('GitHub publish'); dlg.setMinimumWidth(620)
            dv = QVBoxLayout(dlg)
            dv.addWidget(QLabel('<b>The publish did not finish.</b> Details below. Your files are still '
                                'saved in the published folder, so nothing was lost.'))
            log = QPlainTextEdit(tail or 'No output.'); log.setReadOnly(True); log.setFixedHeight(200); dv.addWidget(log)
            bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(dlg.reject); bb.accepted.connect(dlg.accept)
            dv.addWidget(bb); dlg.exec()

    def link_netlify(self):
        """Pick an existing Netlify site to publish to (or create one), and store
        its id/name on the site so future publishes update that same site."""
        self.hint('Fetching your Netlify sites…')
        ok, out, err = self._run_netlify(['sites:list', '--json'], timeout=120)
        if not ok:
            if self._netlify_not_authed(out, err):
                QMessageBox.warning(self, APP, 'Netlify says you are not signed in.\n\nRun '
                                    '“npx netlify-cli login” in a terminal once, then try again.')
            else:
                QMessageBox.warning(self, APP, f'Could not list your Netlify sites.\n\n{err.strip() or out.strip()}')
            return False
        try:
            sites = json.loads(out[out.index('['):])
        except (ValueError, json.JSONDecodeError):
            sites = []
        names = [s.get('name', '(unnamed)') for s in sites]
        choices = names + ['➕ Create a new Netlify site…']
        pick, okp = QInputDialog.getItem(self, 'Link to Netlify',
                                         'Choose the Netlify site to publish to:', choices, 0, False)
        if not okp: return False
        if pick == choices[-1]:
            nm, okn = QInputDialog.getText(self, 'New Netlify site', 'Name for the new site (letters, numbers, dashes):')
            if not (okn and nm.strip()): return False
            cok, cout, cerr = self._run_netlify(['sites:create', '--name', nm.strip(), '--json'], timeout=120)
            if not cok:
                QMessageBox.warning(self, APP, f'Could not create the site.\n\n{cerr.strip() or cout.strip()}')
                return False
            try:
                s = json.loads(cout[cout.index('{'):])
            except (ValueError, json.JSONDecodeError):
                QMessageBox.warning(self, APP, 'The site was created but its details could not be read.'); return False
        else:
            s = sites[names.index(pick)]
        self.site['netlify'] = {'site_id': s.get('site_id') or s.get('id', ''),
                                'name': s.get('name', ''), 'url': s.get('ssl_url') or s.get('url', '')}
        self.dirty = True
        return bool(self.site['netlify']['site_id'])

    def publish_disk(self):
        """Publish = pick Static or Responsive, then show the 'put it online'
        guide. The site files are written automatically to a per-site folder —
        the user never has to think about folders or file browsers.
        """
        if self.editor: self.finish_edit()
        # Step 1: Static or Responsive. No folder browser, no 'to disk'.
        dlg = QDialog(self); dlg.setWindowTitle('Publish your site')
        dlg.setModal(True)
        dl = QVBoxLayout(dlg)
        dl.addWidget(QLabel('<b>Publish your site</b><br>How should it look on different screens?'))
        rb_static = QRadioButton('Static — fixed width (classic; best on desktop)')
        rb_resp = QRadioButton('Responsive — scales to fit any screen (phones, tablets, desktop)')
        (rb_resp if self.site.get('responsive') else rb_static).setChecked(True)
        dl.addWidget(rb_static); dl.addWidget(rb_resp)
        note = QLabel('Responsive keeps your exact design and shrinks the whole page to fit '
                      'narrow screens, so visitors see the full layout without side-scrolling.')
        note.setWordWrap(True); note.setStyleSheet('color:palette(placeholder-text)'); dl.addWidget(note)
        from PySide6.QtWidgets import QCheckBox as _QCheckBox
        from PySide6.QtWidgets import QHBoxLayout as _QHBoxLayout, QPushButton as _QPushButton
        smooth = _QCheckBox('Smooth scrolling — anchor jumps glide instead of snapping')
        smooth.setChecked(bool(self.site.get('smooth'))); dl.addWidget(smooth)
        # v1.25 site-wide publish options: cookie banner, custom head code + GA, each a
        # tick plus an "Options…" button (same pattern as the add-ons below). Edits are
        # held in `tmp` so re-ticking the box doesn't lose them.
        cook = _QCheckBox('Cookie-consent banner on every page')
        cook.setChecked(bool((self.site.get('cookie_consent') or {}).get('enabled')))
        head = _QCheckBox('Custom head code / Google Analytics')
        head.setChecked(bool((self.site.get('head_code') or '').strip() or (self.site.get('analytics_id') or '').strip()))
        tmp25 = {'cookie_consent': dict(self.site.get('cookie_consent') or {}),
                 'head_code': self.site.get('head_code') or '', 'analytics_id': self.site.get('analytics_id') or ''}
        def _cc_opts():
            from PySide6.QtWidgets import QComboBox as _C
            d = tmp25['cookie_consent']
            txt = QLineEdit(d.get('text', '')); txt.setPlaceholderText('We use cookies to make this site work…')
            btn = QLineEdit(d.get('button', '')); btn.setPlaceholderText('Accept')
            lnk = QLineEdit(d.get('link', '')); lnk.setPlaceholderText('https://… privacy policy (optional)')
            pos = _C(); pos.addItems(['Bottom of page', 'Top of page']); pos.setCurrentIndex(1 if d.get('pos') == 'top' else 0)
            od = form_dialog(self, 'Cookie-consent banner',
                             [('Banner text:', txt), ('Button label:', btn), ('Privacy link:', lnk), ('Position:', pos)],
                             QLabel('Shown once; the visitor’s choice is remembered in their browser. No external scripts.'))
            if od.exec():
                tmp25['cookie_consent'] = dict(enabled=True, text=txt.text().strip(), button=btn.text().strip(),
                                               link=lnk.text().strip(), pos='top' if pos.currentIndex() == 1 else 'bottom')
                cook.setChecked(True)
        def _head_opts():
            ga = QLineEdit(tmp25['analytics_id']); ga.setPlaceholderText('G-XXXXXXXXXX (optional)')
            hc = QPlainTextEdit(tmp25['head_code']); hc.setMinimumHeight(140)
            hc.setPlaceholderText('Raw HTML injected into every page’s <head> — scripts, meta, verification tags…')
            od = form_dialog(self, 'Custom head code & Analytics',
                             [('Google Analytics measurement ID (G-…):', ga),
                              ('Custom head code (scripts, meta, verification tags):', hc)],
                             QLabel('Head code is inserted verbatim (raw HTML). The Analytics ID emits the standard '
                                    'gtag.js snippet. Only add code from sources you trust.'))
            if od.exec():
                tmp25['analytics_id'] = ga.text().strip(); tmp25['head_code'] = hc.toPlainText()
                head.setChecked(True)
        # v1.26 watermarking: stamp every published PHOTO (min 200px) with text or a
        # logo. Settings live in site['watermark']; held in tmp25 so Options… survives
        # a re-tick. Only the published copies are marked — site['assets'] stay clean.
        wmk = _QCheckBox('Watermark published photos')
        wmk.setChecked(bool((self.site.get('watermark') or {}).get('enabled')))
        tmp25['watermark'] = dict(self.site.get('watermark') or {})
        def _wm_opts():
            from PySide6.QtWidgets import QComboBox as _C, QSpinBox as _S
            d = tmp25['watermark']
            kind = _C(); kind.addItems(['Text', 'Image / logo']); kind.setCurrentIndex(1 if d.get('kind') == 'image' else 0)
            txt = QLineEdit(d.get('text', '')); txt.setPlaceholderText('© Your Name')
            col = [d.get('color', '#ffffff')]; colb = ColorButton(col[0], lambda c: col.__setitem__(0, c or '#ffffff'), 'Text colour')
            # logo picker (reuse the OG-image pattern)
            logo = [d.get('src') or '']
            lgb = _QPushButton(self.site.get('assetnames', {}).get(logo[0], 'Choose logo…') if logo[0] else 'Choose logo…')
            def pick_logo():
                path, _ = QFileDialog.getOpenFileName(self, 'Watermark logo', os.path.expanduser('~/Pictures'),
                                                      'Pictures (*.png *.jpg *.jpeg *.gif *.webp)')
                uri = self.picture_uri(path) if path else None
                if uri:
                    k = add_asset(self.site, uri); self.site.setdefault('assetnames', {})[k] = os.path.basename(path)
                    logo[0] = k; lgb.setText(os.path.basename(path))
            lgb.clicked.connect(pick_logo)
            pos = _C(); _poslist = ['br', 'bl', 'tr', 'tl', 'center', 'tile']
            pos.addItems(['Bottom right', 'Bottom left', 'Top right', 'Top left', 'Centre', 'Tiled (repeat)'])
            pos.setCurrentIndex(_poslist.index(d.get('pos', 'br')) if d.get('pos', 'br') in _poslist else 0)
            op = _S(); op.setRange(5, 100); op.setSuffix(' %'); op.setValue(int(d.get('opacity', 55)))
            sc = _S(); sc.setRange(5, 100); sc.setSuffix(' %'); sc.setValue(int(d.get('scale', 25)))
            od = form_dialog(self, 'Watermark',
                             [('Watermark:', kind), ('Text:', txt), ('Text colour:', colb),
                              ('Logo image:', lgb), ('Position:', pos), ('Opacity:', op), ('Size:', sc)],
                             QLabel('Only real photos (at least 200px on the short side) are stamped; '
                                    'icons and small graphics are left alone. Your originals are never changed.'))
            if od.exec():
                tmp25['watermark'] = dict(enabled=True, kind='image' if kind.currentIndex() == 1 else 'text',
                                          text=txt.text(), color=col[0], src=logo[0] or None,
                                          pos=_poslist[pos.currentIndex()], opacity=op.value(), scale=sc.value())
                wmk.setChecked(True)
        for cb, fn in ((cook, _cc_opts), (head, _head_opts), (wmk, _wm_opts)):
            r = _QHBoxLayout(); r.addWidget(cb, 1); ob = _QPushButton('Options…'); ob.clicked.connect(fn); r.addWidget(ob); dl.addLayout(r)
        # Site-wide add-ons (v1.18): back-to-top, snow, custom scrollbar. Each a tick plus a
        # small "Options…" button; stored as site[...] dicts (None/absent = off).
        from PySide6.QtWidgets import QHBoxLayout as _QHBoxLayout, QPushButton as _QPushButton
        btt = _QCheckBox('Floating “back to top” button on every page')
        btt.setChecked(bool(self.site.get('backtotop')))
        snow = _QCheckBox('Falling-snow effect (festive overlay)')
        snow.setChecked(bool(self.site.get('snow')))
        sbar = _QCheckBox('Custom scrollbar colours')
        sbar.setChecked(bool(self.site.get('scrollbar')))
        # temp holders so Options… edits survive even if the box is re-ticked
        tmp = {'backtotop': dict(self.site.get('backtotop') or {}),
               'snow': dict(self.site.get('snow') or {}),
               'scrollbar': dict(self.site.get('scrollbar') or {})}
        def _bt_opts():
            from PySide6.QtWidgets import QComboBox as _C, QSpinBox as _S
            d = tmp['backtotop']; pos = _C(); pos.addItems(['Bottom right', 'Bottom left'])
            pos.setCurrentIndex(0 if d.get('pos', 'right') == 'right' else 1)
            af = _S(); af.setRange(50, 4000); af.setSingleStep(50); af.setSuffix(' px'); af.setValue(int(d.get('after', 400)))
            ac = [d.get('accent', '#2a7d6b')]; acb = ColorButton(ac[0], lambda c: ac.__setitem__(0, c or '#2a7d6b'), 'Button colour')
            ik = [d.get('ink', '#ffffff')]; ikb = ColorButton(ik[0], lambda c: ik.__setitem__(0, c or '#ffffff'), 'Icon colour')
            od = form_dialog(self, 'Back to Top — site-wide', [('Position:', pos), ('Appear after:', af), ('Button colour:', acb), ('Icon colour:', ikb)])
            if od.exec():
                tmp['backtotop'] = dict(pos='right' if pos.currentIndex() == 0 else 'left', after=af.value(), accent=ac[0], ink=ik[0]); btt.setChecked(True)
        def _snow_opts():
            from PySide6.QtWidgets import QSpinBox as _S
            d = tmp['snow']; dn = _S(); dn.setRange(10, 300); dn.setValue(int(d.get('density', 60)))
            cl = [d.get('color', '#ffffff')]; clb = ColorButton(cl[0], lambda c: cl.__setitem__(0, c or '#ffffff'), 'Snow colour')
            od = form_dialog(self, 'Snow Effect', [('Flakes:', dn), ('Colour:', clb)])
            if od.exec():
                tmp['snow'] = dict(density=dn.value(), color=cl[0]); snow.setChecked(True)
        def _sb_opts():
            from PySide6.QtWidgets import QSpinBox as _S
            d = tmp['scrollbar']; wd = _S(); wd.setRange(4, 28); wd.setSuffix(' px'); wd.setValue(int(d.get('width', 12)))
            tr = [d.get('track', '#eef1f4')]; trb = ColorButton(tr[0], lambda c: tr.__setitem__(0, c or '#eef1f4'), 'Track colour')
            th = [d.get('thumb', '#2a7d6b')]; thb = ColorButton(th[0], lambda c: th.__setitem__(0, c or '#2a7d6b'), 'Thumb colour')
            od = form_dialog(self, 'Custom Scrollbar', [('Width:', wd), ('Track colour:', trb), ('Thumb colour:', thb)])
            if od.exec():
                tmp['scrollbar'] = dict(width=wd.value(), track=tr[0], thumb=th[0]); sbar.setChecked(True)
        for cb, fn in ((btt, _bt_opts), (snow, _snow_opts), (sbar, _sb_opts)):
            r = _QHBoxLayout(); r.addWidget(cb, 1); ob = _QPushButton('Options…'); ob.clicked.connect(fn); r.addWidget(ob); dl.addLayout(r)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText('Publish')
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); dl.addWidget(bb)
        if dlg.exec() != QDialog.Accepted: return
        self.site['responsive'] = rb_resp.isChecked()
        self.site['smooth'] = smooth.isChecked()
        # v1.25 options. Cookie consent keeps its text/link under the enabled flag.
        cc = tmp25['cookie_consent']; cc['enabled'] = cook.isChecked()
        self.site['cookie_consent'] = cc if cook.isChecked() else {**cc, 'enabled': False}
        # Head code / GA only stored when the box is ticked; cleared when off so an
        # unconfigured site publishes unchanged.
        self.site['head_code'] = tmp25['head_code'] if head.isChecked() else ''
        self.site['analytics_id'] = tmp25['analytics_id'] if head.isChecked() else ''
        # Watermark: store the dict with the final enabled flag; off = keep settings but disabled.
        wmd = tmp25['watermark']; wmd['enabled'] = wmk.isChecked()
        self.site['watermark'] = wmd
        self.site['backtotop'] = tmp['backtotop'] if btt.isChecked() else None
        self.site['snow'] = tmp['snow'] if snow.isChecked() else None
        self.site['scrollbar'] = tmp['scrollbar'] if sbar.isChecked() else None
        # Step 2: write the files automatically to a stable per-site folder.
        base = re.sub(r'[^A-Za-z0-9 ._-]+', '', (self.site.get('name') or 'My Site')).strip() or 'My Site'
        folder = self.site.get('publishDir')
        if not folder:
            root = os.path.expanduser('~/Published Sites')
            folder = os.path.join(root, base)
            self.site['publishDir'] = folder
        from PySide6.QtWidgets import QProgressDialog
        _wait = QProgressDialog('Publishing site files…', None, 0, 0, self)
        _wait.setWindowTitle(APP); _wait.setWindowModality(Qt.WindowModal)
        _wait.setMinimumDuration(0); _wait.setValue(0)
        _wait.show(); QApplication.processEvents(); QApplication.processEvents()
        try:
            os.makedirs(folder, exist_ok=True)
            files = publish_site(self.site, folder)
        except OSError as ex:
            _wait.close()
            QMessageBox.warning(self, APP, f"Could not save the site files.\n{ex}"); return
        _wait.close()
        self.settings.setValue('publishDir', folder)
        # Step 3: where to go next.
        # If this site is ALREADY linked to a Netlify site, don't re-present the
        # whole "how to put it online" guide — the user has published before and
        # just wants the live site updated. Deploy straight away and show a short
        # "done" popup with how many pages/files changed. Only an unpublished
        # site (no stored Netlify link) gets the full first-time hosting guide.
        # Per-site publish target. A site carrying a github config publishes to
        # its GitHub Pages repo; everything else keeps the app-wide Netlify default.
        if (self.site.get('github') or {}).get('repo') or (self.site.get('github') or {}).get('remote'):
            self.publish_github(folder, files)
        elif (self.site.get('netlify') or {}).get('site_id') and self.netlify_ready():
            self.publish_netlify(folder, files)
        else:
            self.go_online(folder, files)

    def go_online(self, folder, files):
        """Guide a non-technical user from a published folder to a live website.

        We can't put the site online for them (that needs their own hosting
        account), so this explains the options in plain English and opens the
        right website for each. Netlify Drop is the recommended, no-account,
        drag-and-drop route; GitHub Pages is offered for people who use GitHub.
        """
        import os as _os
        first_page = _os.path.join(folder, self.site['pages'][0]['file'])
        dlg = QDialog(self); dlg.setWindowTitle('Your site is ready — put it online')
        dlg.setMinimumWidth(620)
        dlg.setModal(True)              # never let it hide behind the main window
        dlg.setWindowModality(Qt.ApplicationModal)
        root = QVBoxLayout(dlg)

        stats = getattr(publish_site, 'last_stats', None)
        if stats and stats['pages_changed'] < stats['pages_total']:
            nch = stats['pages_changed']
            summary = (f'<b>Your website is up to date.</b> '
                       f'{nch if nch else "No"} page(s) changed this time '
                       f'({stats["pages_total"]} total) — only the changes were written into:')
        else:
            summary = (f'<b>Your website is built.</b> '
                       f'{len(self.site["pages"])} page(s) were saved into:')
        head = QLabel(f'{summary}<br><code>{folder}</code>')
        head.setWordWrap(True); head.setTextFormat(Qt.RichText); root.addWidget(head)

        row0 = QHBoxLayout()
        b_view = QPushButton('Preview it now'); b_view.setToolTip('Open the site in your web browser to check it')
        b_view.clicked.connect(lambda: open_external(first_page, is_file=True))
        b_open = QPushButton('Open the folder'); b_open.setToolTip('Open the folder of files you will upload')
        b_open.clicked.connect(lambda: open_external(folder, is_file=True))
        row0.addWidget(b_view); row0.addWidget(b_open); row0.addStretch(); root.addLayout(row0)

        intro = QLabel('To put it on the internet so others can visit, you upload these files to a '
                       '<b>web host</b>. Here are three free ways, easiest first:')
        intro.setWordWrap(True); intro.setTextFormat(Qt.RichText); root.addWidget(intro)

        # --- Publish to Netlify (CLI) — updates the SAME live site every time ---
        net = self.site.get('netlify', {}) or {}
        g0 = QGroupBox('★  Publish to Netlify  —  update my live site (recommended)')
        v0 = QVBoxLayout(g0)
        if net.get('site_id'):
            linked = (f'Linked to your Netlify site <b>{esc(net.get("name", ""))}</b>'
                      + (f' — <code>{esc(net.get("url", ""))}</code>' if net.get('url') else '') + '.<br>')
        else:
            linked = 'Not linked to a Netlify site yet — the first time, you pick which site to update.<br>'
        t0 = QLabel(linked + 'This updates your <b>existing</b> live site in place (no duplicate sites), '
                    'and only the changed files are sent. Needs Node.js and a one-off Netlify sign-in.')
        t0.setWordWrap(True); t0.setTextFormat(Qt.RichText); v0.addWidget(t0)
        h0 = QHBoxLayout()
        pb = QPushButton('Update my live site' if net.get('site_id') else 'Link & publish to Netlify')
        pb.setDefault(True)
        pb.clicked.connect(lambda: self.publish_netlify(folder, files))
        lk = QPushButton('Change which site…')
        lk.clicked.connect(lambda: self.link_netlify())
        h0.addWidget(pb); h0.addWidget(lk); h0.addStretch(); v0.addLayout(h0)
        root.addWidget(g0)

        fb = QLabel('<i>No Netlify account yet? Use drag-and-drop instead:</i>')
        fb.setTextFormat(Qt.RichText); fb.setStyleSheet('color:palette(placeholder-text)'); root.addWidget(fb)

        # --- Netlify Drop (recommended) ---
        g1 = QGroupBox('1.  Netlify Drop  —  easiest, recommended')
        v1 = QVBoxLayout(g1)
        t1 = QLabel('No sign-up needed to start. You literally <b>drag the published folder</b> onto the '
                    'Netlify Drop page and your site is live in seconds, with a free web address like '
                    '<code>your-site.netlify.app</code>.<br><br>'
                    '<b>Steps:</b> 1) Click “Open Netlify Drop”.  2) Drag the folder (use “Open the folder” above) '
                    'onto the dotted box in the browser.  3) Wait a few seconds — it gives you your live link.')
        t1.setWordWrap(True); t1.setTextFormat(Qt.RichText); v1.addWidget(t1)
        h1 = QHBoxLayout()
        nb = QPushButton('Open Netlify Drop'); nb.setDefault(True)
        nb.clicked.connect(lambda: open_external('https://app.netlify.com/drop'))
        of = QPushButton('Open the folder to drag')
        of.clicked.connect(lambda: open_external(folder, is_file=True))
        h1.addWidget(nb); h1.addWidget(of); h1.addStretch(); v1.addLayout(h1)
        root.addWidget(g1)

        # --- GitHub Pages (for GitHub users) ---
        g2 = QGroupBox('2.  GitHub Pages  —  if you already use GitHub')
        v2 = QVBoxLayout(g2)
        t2 = QLabel('If you have a GitHub account, you can host the site free at '
                    '<code>yourname.github.io</code>. Create a new repository, upload these files, then turn on '
                    '“Pages” in the repository’s Settings. The button below opens the guide.')
        t2.setWordWrap(True); t2.setTextFormat(Qt.RichText); v2.addWidget(t2)
        h2 = QHBoxLayout()
        gb1 = QPushButton('New GitHub repository')
        gb1.clicked.connect(lambda: open_external('https://github.com/new'))
        gb2 = QPushButton('How to turn on Pages')
        gb2.clicked.connect(lambda: open_external('https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site'))
        h2.addWidget(gb1); h2.addWidget(gb2); h2.addStretch(); v2.addLayout(h2)
        root.addWidget(g2)

        # --- FTP / FTPS to your own web host ---
        gf = QGroupBox('3.  FTP / FTPS  —  upload to your own web host')
        vf = QVBoxLayout(gf)
        tf = QLabel('If your host gave you FTP details (host, username, password), upload the site '
                    'straight to it from here — great for traditional hosting (cPanel, shared hosting, etc.). '
                    'FTPS (TLS) is supported for a secure connection; SFTP/SSH is not.')
        tf.setWordWrap(True); tf.setTextFormat(Qt.RichText); vf.addWidget(tf)
        hf = QHBoxLayout()
        fb1 = QPushButton('Upload via FTP…')
        fb1.clicked.connect(lambda: self.publish_ftp(folder))
        hf.addWidget(fb1); hf.addStretch(); vf.addLayout(hf)
        root.addWidget(gf)

        # --- Cloudflare Pages (alternative) ---
        g3 = QGroupBox('3.  Cloudflare Pages  —  another free option')
        v3 = QVBoxLayout(g3)
        t3 = QLabel('Similar to Netlify. Free hosting at <code>your-site.pages.dev</code>; needs a free account.')
        t3.setWordWrap(True); t3.setTextFormat(Qt.RichText); v3.addWidget(t3)
        cb_ = QPushButton('Open Cloudflare Pages')
        cb_.clicked.connect(lambda: open_external('https://pages.cloudflare.com/'))
        hc = QHBoxLayout(); hc.addWidget(cb_); hc.addStretch(); v3.addLayout(hc)
        root.addWidget(g3)

        # --- Your own web address (domain) ---
        g4 = QGroupBox('Want your own name, like  www.your-name.co.uk ?')
        v4 = QVBoxLayout(g4)
        t4 = QLabel('The free addresses above work straight away. If you later want your <b>own</b> web address, '
                    'you <b>buy a domain name</b> (about £8–12 a year) from a registrar and point it at your host — '
                    'all three hosts above have a “custom domain” setting with instructions. You can always do this '
                    'later; your free address keeps working in the meantime.')
        t4.setWordWrap(True); t4.setTextFormat(Qt.RichText); v4.addWidget(t4)
        root.addWidget(g4)

        tip = QLabel('<i>Tip: whenever you change your site, just Publish again and re-upload (or re-drag) the '
                     'folder — your web address stays the same.</i>')
        tip.setWordWrap(True); tip.setTextFormat(Qt.RichText); tip.setStyleSheet('color:palette(placeholder-text)'); root.addWidget(tip)

        bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(dlg.reject); bb.accepted.connect(dlg.accept)
        root.addWidget(bb)
        dlg.show(); dlg.raise_(); dlg.activateWindow()
        dlg.exec()

    def publish_ftp(self, folder):
        """Collect FTP/FTPS connection details, then upload the published `folder`
        tree to the host via ftplib. Settings (minus the password unless the user
        opts to remember it) persist in QSettings. SFTP is refused with a note."""
        s = self.settings
        dlg = QDialog(self); dlg.setWindowTitle('Upload via FTP'); dlg.setMinimumWidth(460)
        v = QVBoxLayout(dlg); form = QFormLayout(); v.addLayout(form)
        proto = QComboBox(); proto.addItems(['FTP (plain)', 'FTPS (TLS/SSL)', 'SFTP (SSH)'])
        proto.setCurrentIndex(int(s.value('ftp/proto', 0) or 0))
        host = QLineEdit(s.value('ftp/host', '') or ''); host.setPlaceholderText('ftp.example.com')
        port = QSpinBox(); port.setRange(1, 65535); port.setValue(int(s.value('ftp/port', 21) or 21))
        user = QLineEdit(s.value('ftp/user', '') or '')
        pw = QLineEdit(s.value('ftp/pw', '') or ''); pw.setEchoMode(QLineEdit.Password)
        rdir = QLineEdit(s.value('ftp/dir', '') or ''); rdir.setPlaceholderText('/public_html  (blank = home)')
        passive = QCheckBox('Passive mode (recommended)'); passive.setChecked(s.value('ftp/passive', 'true') != 'false')
        remember = QCheckBox('Remember password'); remember.setChecked(bool(s.value('ftp/pw', '')))
        form.addRow('Protocol:', proto); form.addRow('Host:', host); form.addRow('Port:', port)
        form.addRow('Username:', user); form.addRow('Password:', pw); form.addRow('Remote folder:', rdir)
        v.addWidget(passive); v.addWidget(remember)
        note = QLabel(''); note.setWordWrap(True); note.setStyleSheet('color:#c0392b'); v.addWidget(note)
        # Plain FTP uses 21, FTPS implicit sometimes 990 — leave port to the user; just
        # warn when SFTP is picked (we don't do SSH) and offer the FTPS/FTP alternatives.
        def on_proto(i):
            if i == 2:
                note.setText('SFTP (SSH) is not supported here — only FTP and FTPS (TLS). '
                             'Pick FTP or FTPS, or use your host’s file manager for SFTP.')
            else:
                note.setText('')
        proto.currentIndexChanged.connect(on_proto); on_proto(proto.currentIndex())
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText('Upload')
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
        if dlg.exec() != QDialog.Accepted: return
        if proto.currentIndex() == 2:
            QMessageBox.information(self, APP, 'SFTP (SSH) is not supported. Only FTP and FTPS (TLS) '
                                    'can be used to upload from here.')
            return
        # Persist settings (password only if asked to remember).
        s.setValue('ftp/proto', proto.currentIndex()); s.setValue('ftp/host', host.text().strip())
        s.setValue('ftp/port', port.value()); s.setValue('ftp/user', user.text().strip())
        s.setValue('ftp/dir', rdir.text().strip()); s.setValue('ftp/passive', 'true' if passive.isChecked() else 'false')
        s.setValue('ftp/pw', pw.text() if remember.isChecked() else '')
        if not host.text().strip():
            QMessageBox.warning(self, APP, 'Please enter the host name.'); return
        self._do_ftp_upload(folder, proto.currentIndex() == 1, host.text().strip(), port.value(),
                            user.text().strip(), pw.text(), rdir.text().strip(), passive.isChecked())

    def _do_ftp_upload(self, folder, use_tls, host, port, user, pw, rdir, passive):
        """Open the connection and upload the tree behind a progress dialog."""
        import ftplib
        from PySide6.QtWidgets import QProgressDialog
        total = sum(len(f) for _r, _d, f in os.walk(folder)) or 1
        prog = QProgressDialog('Connecting…', 'Cancel', 0, total, self)
        prog.setWindowTitle(APP); prog.setWindowModality(Qt.WindowModal); prog.setMinimumDuration(0)
        prog.setValue(0); prog.show(); QApplication.processEvents()
        ftp = None
        try:
            ftp = (ftplib.FTP_TLS() if use_tls else ftplib.FTP())
            ftp.connect(host, int(port or 21), timeout=30)
            ftp.login(user, pw)
            if use_tls:
                try: ftp.prot_p()      # secure the data channel too
                except Exception: pass
            ftp.set_pasv(bool(passive))
            cancelled = {'v': False}
            def on_progress(done, tot, rel):
                prog.setLabelText(f'Uploading {rel}…'); prog.setMaximum(tot); prog.setValue(done)
                QApplication.processEvents()
                if prog.wasCanceled(): cancelled['v'] = True; raise RuntimeError('cancelled')
            sent = ftp_upload_tree(ftp, folder, rdir, progress=on_progress)
            prog.close()
            self.hint(f'Uploaded {len(sent)} file(s) via {"FTPS" if use_tls else "FTP"}.')
            QMessageBox.information(self, APP, f'Upload finished — {len(sent)} file(s) sent to {esc(host)}.')
        except RuntimeError:
            prog.close(); self.hint('FTP upload cancelled.')
        except Exception as ex:
            prog.close()
            QMessageBox.warning(self, APP, f'FTP upload failed:\n{ex}')
        finally:
            if ftp is not None:
                try: ftp.quit()
                except Exception:
                    try: ftp.close()
                    except Exception: pass

    # ------------------------------------------------------------ updates
    def update_repo(self):
        return (self.settings.value('updateRepo', '') or UPDATE_REPO).strip().strip('/')

    def update_url(self):
        repo, branch = self.update_repo(), (self.settings.value('updateBranch', '') or UPDATE_BRANCH)
        path = (self.settings.value('updatePath', '') or UPDATE_PATH).strip().strip('/')
        return f'https://raw.githubusercontent.com/{repo}/{branch}/{path}'

    def fetch_catalogue(self):
        """After an update, fetch serif-templates.json if it isn't here yet.

        Check for Updates replaces one file — this one. A machine that
        updated into a version which knows about the 89 templates would
        otherwise have the code and not the catalogue, and quietly offer
        three templates instead of ninety-two. It sits beside this file in
        the repository, so the URL is the update URL with the name swapped.
        """
        if os.path.exists(SERIF_CATALOGUE) or not self.update_repo():
            return
        from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
        if not hasattr(self, 'nam'): self.nam = QNetworkAccessManager(self)
        url = self.update_url().rsplit('/', 1)[0] + '/' + os.path.basename(SERIF_CATALOGUE)
        req = QNetworkRequest(QUrl(url)); req.setTransferTimeout(20000)
        reply = self.nam.get(req)

        def done():
            global _SERIF
            try:
                if reply.error() != QNetworkReply.NoError: return
                data = bytes(reply.readAll())
                json.loads(data)                     # don't write half a catalogue
                with open(SERIF_CATALOGUE, 'wb') as fh: fh.write(data)
                _SERIF = None
            except Exception:
                pass
            finally:
                reply.deleteLater()
        reply.finished.connect(done)

    def check_updates(self, quiet=True):
        if not self.update_repo():
            if not quiet: self.update_settings()
            return
        from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
        if not hasattr(self, 'nam'): self.nam = QNetworkAccessManager(self)
        req = QNetworkRequest(QUrl(self.update_url()))
        req.setAttribute(QNetworkRequest.CacheLoadControlAttribute, QNetworkRequest.AlwaysNetwork)
        req.setRawHeader(b'Cache-Control', b'no-cache'); req.setTransferTimeout(20000)
        reply = self.nam.get(req)
        if not quiet: self.hint('Checking for updates…')
        reply.finished.connect(lambda: self.update_checked(reply, quiet))

    def update_checked(self, reply, quiet):
        from PySide6.QtNetwork import QNetworkReply
        try:
            if reply.error() != QNetworkReply.NoError:
                if not quiet:
                    QMessageBox.warning(self, 'Check for Updates', f"Couldn't reach the update source:\n{self.update_url()}\n\n{reply.errorString()}\n\n"
                                        'Check the repository name in Help ▸ Update Settings, and that the repository is public.')
                return
            data = bytes(reply.readAll())
        finally:
            reply.deleteLater()
        m = re.search(rb'^VERSION = "([^"]+)"', data, re.M)
        if not m or APP.encode() not in data:
            if not quiet: QMessageBox.warning(self, 'Check for Updates', "The file in the repository isn't a copy of this app.")
            return
        latest = m.group(1).decode()
        vt = lambda v: tuple(int(x) for x in re.findall(r'\d+', v)[:4])
        if vt(latest) > vt(VERSION):
            self.update_source, self.update_version = data, latest
            self.a['update'].setText(f'Update to {latest}'); self.a['update'].setVisible(True)
            self.a['update'].setToolTip(f'Version {latest} is available (you have {VERSION}). Click to update.')
            self.hint(f'Version {latest} of {APP} is available. Click “Update to {latest}” in the toolbar.')
            if self.startup_dlg: self.startup_dlg.show_update(latest)
        else:
            self.a['update'].setVisible(False)
            if not quiet: QMessageBox.information(self, 'Check for Updates', f'You have the latest version ({VERSION}).')

    def install_update(self):
        data, ver = getattr(self, 'update_source', None), getattr(self, 'update_version', '')
        if not data: self.check_updates(quiet=False); return
        target = os.path.realpath(os.path.abspath(__file__))
        if QMessageBox.question(self, 'Update', f'Update {APP} from {VERSION} to {ver}?\n\nYour current version is kept as a backup.') != QMessageBox.Yes:
            return
        try:
            compile(data, 'webcreator.py', 'exec')
        except SyntaxError as ex:
            QMessageBox.warning(self, 'Update', f'The downloaded version is incomplete or damaged, so nothing was changed.\n{ex}'); return
        try:
            import shutil
            shutil.copy2(target, target + '.bak')
            tmp = target + '.new'
            with open(tmp, 'wb') as fh: fh.write(data)
            os.chmod(tmp, os.stat(target).st_mode)
            os.replace(tmp, target)
        except OSError as ex:
            QMessageBox.warning(self, 'Update', f"Couldn't replace {target}.\n{ex}"); return
        self.a['update'].setVisible(False); self.update_source = None
        self.fetch_catalogue()
        if QMessageBox.question(self, 'Update', f'Updated to {ver}. Restart now to use it?') == QMessageBox.Yes and self.maybe_save():
            self.dirty = False
            self.settings.setValue('geometry', self.saveGeometry()); self.settings.setValue('state', self.saveState(LAYOUT_VERSION))
            args = [a for a in sys.argv[1:]]
            if self.path and self.path not in args: args = [self.path]
            os.execv(sys.executable, [sys.executable, target] + args)
        else:
            self.hint(f'Updated to {ver}. The new version starts next time you open the app.')

    def update_settings(self):
        """The single Settings dialog (Help ▸ Settings). Merges what used to be a
        separate File ▸ Site Properties dialog: site design, contact details, AI
        image provider, image editor and the software-update source — all in one
        place, so there are no longer two overlapping 'settings' dialogs."""
        from PySide6.QtWidgets import QScrollArea
        s = self.site
        # --- Site design ---
        name = QLineEdit(s['name'])
        w = QSpinBox(); w.setRange(320, 4000); w.setValue(s['width']); w.setSuffix(' px')
        h = QSpinBox(); h.setRange(200, 30000); h.setValue(s['height']); h.setSuffix(' px')
        bgc = [s.get('bg', '#ffffff')]
        bgb = ColorButton(bgc[0], lambda c: (bgc.__setitem__(0, c), bgb.setIcon(swatch_icon(c, 18))), 'Browser background')
        pic = [s.get('bgimage')]
        picb = QPushButton(s.get('assetnames', {}).get(pic[0], 'Choose picture…') if pic[0] else 'Choose picture…')
        picm = QMenu(picb)
        def choose_pic():
            path, _ = QFileDialog.getOpenFileName(self, 'Background picture', os.path.expanduser('~/Pictures'), 'Pictures (*.png *.jpg *.jpeg *.gif *.webp)')
            uri = self.picture_uri(path) if path else None
            if uri:
                k = add_asset(s, uri); s.setdefault('assetnames', {})[k] = os.path.basename(path)
                pic[0] = k; picb.setText(os.path.basename(path))
        picm.addAction('Choose picture…', choose_pic)
        picm.addAction('No picture', lambda: (pic.__setitem__(0, None), picb.setText('Choose picture…')))
        picb.setMenu(picm)
        # --- Contact / author details ---
        c = s.get('contact', {})
        c_name = QLineEdit(c.get('name', '')); c_name.setPlaceholderText('Your name / the site author')
        c_email = QLineEdit(c.get('email', '')); c_email.setPlaceholderText('name@example.org')
        c_phone = QLineEdit(c.get('phone', ''))
        c_addr = QLineEdit(c.get('address', ''))
        c_web = QLineEdit(c.get('website', '')); c_web.setPlaceholderText('example.org')
        # --- AI image provider ---
        ai_prov = QComboBox()
        ai_prov.addItem('Pollinations (free, no account)', 'pollinations')
        ai_prov.addItem('OpenAI (DALL·E — needs API key)', 'openai')
        ai_prov.addItem('Stability (Stable Diffusion — needs API key)', 'stability')
        ai_prov.setCurrentIndex(max(0, ai_prov.findData(self.settings.value('aiProvider', 'pollinations'))))
        ai_key = QLineEdit(self.settings.value('aiOpenAIKey', '') or self.settings.value('aiStabilityKey', ''))
        ai_key.setEchoMode(QLineEdit.Password); ai_key.setPlaceholderText('Only needed for OpenAI / Stability')
        # --- Tools & software updates ---
        painter = QLineEdit(self.settings.value('imagePainterCmd', '') or ''); painter.setPlaceholderText('paint (just a… PAINTcanvas)')
        repo = QLineEdit(self.update_repo()); repo.setPlaceholderText('yourname/webcreator')
        branch = QLineEdit(self.settings.value('updateBranch', '') or UPDATE_BRANCH)
        path = QLineEdit(self.settings.value('updatePath', '') or UPDATE_PATH); path.setPlaceholderText('webcreator.py')
        auto = QCheckBox('Check for updates when the app starts'); auto.setChecked(self.settings.value('autoUpdate', True, type=bool))

        def section(txt, hint):
            lab = QLabel(hint); lab.setStyleSheet('color:palette(placeholder-text)'); return (f'— {txt} —', lab)
        rows = [section('Site', 'Name, size and background of this site'),
                ('Site name:', name), ('Page width:', w), ('Default page height:', h),
                ('Browser background:', bgb), ('Background picture:', picb),
                section('Contact details', 'Used by Insert ▸ Contact details'),
                ('Author / name:', c_name), ('Email:', c_email), ('Phone:', c_phone),
                ('Address:', c_addr), ('Website:', c_web),
                section('AI images', 'Used by Insert ▸ Picture ▸ Create with AI'),
                ('Image generator:', ai_prov), ('API key (if needed):', ai_key),
                section('Tools & updates', 'Image editor, and where app updates come from'),
                ('Image editor (blank = PAINTcanvas):', painter),
                ('GitHub repository:', repo), ('Branch:', branch), ('File in it:', path), ('', auto)]

        # The merged form is long, so make the dialog scrollable.
        dlg = QDialog(self); dlg.setWindowTitle('Settings'); dlg.resize(560, 660)
        outer = QVBoxLayout(dlg)
        area = QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QScrollArea.NoFrame)
        inner = QWidget(); form = QFormLayout(inner)
        for lbl, wdg in rows: form.addRow(lbl, wdg)
        area.setWidget(inner); outer.addWidget(area, 1)
        note = QLabel('The browser background (and picture, tiled) fills the window around your pages when '
                      f'published. App updates are read from the public repository above.\nNow: {self.update_url()}')
        note.setWordWrap(True); note.setStyleSheet('color:palette(placeholder-text)'); outer.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); outer.addWidget(bb)
        if not dlg.exec(): return

        # --- Save: site design (incl. footer shift when the default height changes) ---
        self.commit()
        dh = h.value() - s['height']
        for m in s['masters']:
            for o in m['objects']:
                if o.get('anchor') == 'bottom': o['y'] += dh
        s.update(name=name.text().strip() or s['name'], width=w.value(), height=h.value(), bg=bgc[0], bgimage=pic[0])
        s['contact'] = {'name': c_name.text().strip(), 'email': c_email.text().strip(),
                        'phone': c_phone.text().strip(), 'address': c_addr.text().strip(),
                        'website': c_web.text().strip()}
        # --- Save: AI provider ---
        prov = ai_prov.currentData(); self.settings.setValue('aiProvider', prov)
        k = ai_key.text().strip()
        if prov == 'openai': self.settings.setValue('aiOpenAIKey', k)
        elif prov == 'stability': self.settings.setValue('aiStabilityKey', k)
        # --- Save: tools & updates ---
        self.settings.setValue('imagePainterCmd', painter.text().strip())
        self.settings.setValue('updateRepo', repo.text().strip()); self.settings.setValue('updateBranch', branch.text().strip() or UPDATE_BRANCH)
        self.settings.setValue('updatePath', path.text().strip() or UPDATE_PATH)
        self.settings.setValue('autoUpdate', auto.isChecked())
        self.dirty = True; self.update_title(); self.refresh()
        if repo.text().strip(): self.check_updates(quiet=False)

    def about(self):
        dlg = QDialog(self); dlg.setWindowTitle(f'About {APP}')
        v = QVBoxLayout(dlg); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        # Banner across the top (scaled to the dialog width).
        if os.path.isfile(BANNER_IMG):
            pm = QPixmap(BANNER_IMG)
            if not pm.isNull():
                bl = QLabel(); bl.setPixmap(pm.scaledToWidth(560, Qt.SmoothTransformation))
                bl.setAlignment(Qt.AlignCenter); v.addWidget(bl)
        body = QLabel(f'<p>Version {VERSION}</p>'
                      '<p>A desktop website designer. Lay out pages freely, share headers and footers on master pages, '
                      'preview in your browser and publish plain HTML to a folder.</p>'
                      f'<p style="color:gray">Built with Qt {QApplication.instance().applicationVersion() or ""} — '
                      'it follows your desktop theme.</p>')
        body.setWordWrap(True); body.setTextFormat(Qt.RichText)
        body.setContentsMargins(18, 14, 18, 8); v.addWidget(body)
        bb = QDialogButtonBox(QDialogButtonBox.Ok); bb.accepted.connect(dlg.accept)
        bb.setContentsMargins(12, 0, 12, 12); v.addWidget(bb)
        dlg.exec()

    # ------------------------------------------------------------ window
    def after_show(self):
        if self.settings.value('autoUpdate', True, type=bool) and self.update_repo():
            self.check_updates(quiet=True)
        self.view.fit_width(); self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().minimum())
        self.view.centerOn(QPointF(self.site['width'] / 2, 300))
        args = [a for a in sys.argv[1:] if not a.startswith('-')]
        if args and os.path.exists(args[0]) and args[0].lower().endswith(WPP_EXT): self.load_webplus(args[0])
        elif args and os.path.exists(args[0]): self.load_path(args[0])
        elif self.settings.value('showStartup', True, type=bool) and '--no-startup' not in sys.argv:
            self.startup()

    def changeEvent(self, e):
        if e.type() == QEvent.PaletteChange:
            self.schedule_ui(); self.view.viewport().update()
        super().changeEvent(e)

    def closeEvent(self, e):
        if not self.maybe_save(): e.ignore(); return
        self.settings.setValue('geometry', self.saveGeometry()); self.settings.setValue('state', self.saveState(LAYOUT_VERSION))
        try:
            import shutil; shutil.rmtree(self.preview_dir, ignore_errors=True)
        except Exception: pass
        e.accept()


def main():
    QApplication.setDesktopFileName('webcreator')
    app = QApplication(sys.argv)
    app.setApplicationName('WEBcreator'); app.setApplicationDisplayName(APP); app.setOrganizationName(ORG)
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(QIcon.fromTheme('webcreator'))
    w = MainWindow(); w.show()
    _args = [a for a in sys.argv[1:] if not a.startswith('-')]
    if _args and os.path.isfile(_args[0]):
        QTimer.singleShot(0, lambda: w.load_path(_args[0]))
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
