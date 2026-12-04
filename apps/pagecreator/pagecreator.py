#!/usr/bin/env python3
# just a... PAGEdesigner
# A desktop publishing (DTP) app for Linux, built on Qt 6 (PySide6).
# It follows your desktop theme: colours, accent, fonts and icons all come
# from the system (KDE Plasma colour scheme, Breeze/your icon theme, etc).

import sys, os, re, json, copy, uuid, base64, hashlib, math, tempfile, collections, html as H
import subprocess, shutil

try:
    from PySide6.QtCore import (Qt, QRectF, QPointF, QSizeF, QTimer, QSettings, QUrl,
                                QByteArray, QBuffer, QIODevice, QSize, QLineF, QEvent, QFileSystemWatcher,
                                Signal, QMimeData, QPoint, QObject, QVariantAnimation, QEasingCurve)
    from PySide6.QtGui import (QAction, QActionGroup, QIcon, QPixmap, QImage, QPainter, QColor, QDrag,
                               QPen, QBrush, QFont, QFontMetrics, QPainterPath, QPalette, QTransform,
                               QTextDocument, QTextOption, QTextCursor, QTextCharFormat, QTextFormat,
                               QTextBlockFormat, QAbstractTextDocumentLayout, QKeySequence,
                               QDesktopServices, QPolygonF, QCursor, QLinearGradient, QRadialGradient)
    from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QGraphicsView, QGraphicsScene,
                                   QGraphicsItem, QGraphicsTextItem, QToolBar, QDockWidget,
                                   QLabel, QComboBox, QFontComboBox, QSpinBox, QDoubleSpinBox,
                                   QToolButton, QPushButton, QVBoxLayout, QHBoxLayout, QGridLayout,
                                   QFormLayout, QDialog, QDialogButtonBox, QLineEdit, QCheckBox,
                                   QRadioButton, QButtonGroup, QListWidget, QListWidgetItem,
                                   QTreeWidget, QTreeWidgetItem, QTreeWidgetItemIterator,
                                   QStackedWidget, QFileDialog, QTabWidget,
                                   QMessageBox, QColorDialog, QSlider, QPlainTextEdit,
                                   QTableWidget, QTableWidgetItem, QMenu, QFrame, QSizePolicy,
                                   QGroupBox, QAbstractItemView, QStyle, QInputDialog)
except ImportError:
    print("just a... PAGEdesigner needs PySide6 (use your distro package, not pip, so it follows your theme):\n"
          "  Arch/CachyOS:        sudo pacman -S --needed pyside6\n"
          "  Debian/Ubuntu/Mint:  sudo apt install python3-pyside6.qtwidgets python3-pyside6.qtwebenginewidgets\n"
          "  Fedora:              sudo dnf install python3-pyside6\n"
          "  openSUSE:            sudo zypper install python3-PySide6")
    sys.exit(1)

APP = "just a... PAGEdesigner"
ORG = "justapagecreator"
EXT = ".pagc"
VERSION = "1.49-00"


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

# ---- font style grouping (FontManager-style) -------------------------------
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
        req = urllib.request.Request(url, headers={'User-Agent': 'PAGEdesigner'})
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
UPDATE_PATH = "apps/pagecreator/pagecreator.py"

# ----------------------------------------------------------------------------
# Data model
# ----------------------------------------------------------------------------

def uid():
    return uuid.uuid4().hex[:8]

DEF = {
    'text':     dict(w=320, h=120, font='Noto Sans', size=16, color='#2b2b2b', html='<p>Type your text here. Frame text wraps inside the frame.</p>',
                     align='left', lh=1.5, pad=8, fill='', stroke='#333333', strokeW=0, radius=0, bold=False, italic=False, underline=False,
                     cols=1, colgap=16),
    'artistic': dict(w=300, h=54, font='Noto Sans', size=40, color='#1f2a30', html='<p>Artistic Text</p>', align='left', lh=1.15,
                     bold=True, italic=False, underline=False, fill='', stroke='#333333', strokeW=0, radius=0),
    'shape':    dict(w=200, h=140, shape='rect', fill='#9fc3d6', stroke='#2b3a42', strokeW=0, radius=0, dash='solid'),
    'line':     dict(w=240, h=2, stroke='#2b3a42', strokeW=2, flip=False, dash='solid'),
    'picture':  dict(w=320, h=220, src=None, fit='cover', radius=0, strokeW=0, stroke='#333333', fill=''),
    'nav':      dict(w=420, h=40, style='pills', orient='h', align='left', font='Noto Sans', size=15, bold=False, color='#1f2a30',
                     accent='#2a7d6b', accentInk='#ffffff', fill=''),
    'button':   dict(w=180, h=46, html='<p>Find out more</p>', font='Noto Sans', size=15, bold=True, italic=False, underline=False,
                     color='#ffffff', fill='#2a7d6b', radius=6, strokeW=0, stroke='#333333', align='center', lh=1.2),
    'table':    dict(w=480, h=160, font='Noto Sans', size=14, color='#2b2b2b', fill='#ffffff', stroke='#c9d1d6', head='#e9eff2',
                     cells=[['Heading', 'Heading', 'Heading'], ['Cell', 'Cell', 'Cell'], ['Cell', 'Cell', 'Cell']]),
    'html':     dict(w=300, h=120, code='<p style="font:14px sans-serif">Your HTML here</p>'),
    'gallery':  dict(w=600, h=300, images=[], interval=5, fade=0.5, fit='cover', radius=0, strokeW=0, stroke='#333333', fill=''),
    'share':    dict(w=480, h=40, nets=['facebook', 'x', 'linkedin', 'email'], style='colour', font='Arial', size=14, radius=6, gap=8),
    'form':     dict(w=360, h=300, font='Noto Sans', size=14, color='#2b2b2b', accent='#2a7d6b', fields=['Name', 'Email', 'Message'], submit='Send'),
    'search':   dict(w=360, h=46, font='Noto Sans', size=14, color='#2b2b2b', accent='#2a7d6b', placeholder='Search this site…', submit='Search', provider='google', scope='site'),
    'youtube':  dict(w=560, h=315, font='Noto Sans', size=13, video='', title='', radius=0),
    'map':      dict(w=480, h=320, font='Noto Sans', size=13, place='', zoom=14, marker='', radius=0),
    'vimeo':    dict(w=560, h=315, font='Noto Sans', size=13, video='', title='', radius=0),
    'newsfeed': dict(w=480, h=560, source=None, accent='#2a7d6b', cardbg='#ffffff', ink='#1f2a30',
                     font='Noto Sans', size=15, max=0, showdate=True, showimg=True, fill='', stroke='#333333', strokeW=0, radius=0),
    'chart':    dict(w=380, h=260, kind='bar', title='Quarterly sales', font='Noto Sans', ink='#243137',
                     axis='#9aa4ab', grid='#e6ebee', fill='#ffffff', stroke='#d6dde2', strokeW=1, radius=6,
                     data=[['Q1', 12], ['Q2', 19], ['Q3', 9], ['Q4', 16]],
                     colors=['#2a7d6b', '#5b8def', '#f4c96b', '#e8556b', '#9b6fcf', '#49c5b6', '#f2a35e', '#7fb4e8']),
    'qr':       dict(w=160, h=160, text='https://janszafranski.github.io/just-a-collection-of-apps/',
                     dark='#000000', light='#ffffff', quiet=4, fill='', stroke='', strokeW=0, radius=0),
}
SHARE_NETS = [  # id, label, button colour, share address ({u} = page address, {t} = page title)
    ('facebook', 'Facebook', '#1877f2', 'https://www.facebook.com/sharer/sharer.php?u={u}'),
    ('x', 'X (Twitter)', '#111111', 'https://twitter.com/intent/tweet?url={u}&text={t}'),
    ('linkedin', 'LinkedIn', '#0a66c2', 'https://www.linkedin.com/sharing/share-offsite/?url={u}'),
    ('whatsapp', 'WhatsApp', '#1f9e57', 'https://wa.me/?text={t}%20{u}'),
    ('bluesky', 'Bluesky', '#1185fe', 'https://bsky.app/intent/compose?text={t}%20{u}'),
    ('reddit', 'Reddit', '#e0461b', 'https://www.reddit.com/submit?url={u}&title={t}'),
    ('threads', 'Threads', '#000000', 'https://www.threads.net/intent/post?text={t}%20{u}'),
    ('email', 'Email', '#5a6872', 'mailto:?subject={t}&body={u}'),
]
NET = {n[0]: n for n in SHARE_NETS}

TYPE_NAMES = dict(text='Text frame', artistic='Artistic text', shape='QuickShape', line='Line', picture='Picture',
                  nav='Navigation bar', button='Button', table='Table', html='HTML fragment', form='Form', gallery='Photo gallery', share='Share buttons', search='Search box', youtube='YouTube video', map='Google Map', chart='Chart', qr='QR code')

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
    s = dict(name=name, width=794, height=1123, bg='#ffffff', palette=[], masters=[m], pages=[], assets={})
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
# Built-in Clip Art / Samples library — tasteful flat-colour motifs, drawn
# PROCEDURALLY as scalable VECTOR SVG (self-contained, no downloads/binaries).
# Each motif becomes an SVG asset placed on the page as an editable picture object.
# Grouped by theme for the Assets panel's "Clip Art" view.
# ----------------------------------------------------------------------------

def _svg_doc(body, w=240, h=240):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
            f'width="{w}" height="{h}">{body}</svg>')

def _clipart_body(key):
    """Return the SVG inner markup for a clip-art motif `key` on a 240×240 canvas.
    Flat colours, simple shapes — editable by resizing the resulting picture object."""
    # --- shorthand builders --------------------------------------------------
    def circ(cx, cy, r, f, extra=''): return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{f}" {extra}/>'
    def rect(x, y, w, h, f, rx=0, extra=''): return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{f}" {extra}/>'
    def path(d, f, extra=''): return f'<path d="{d}" fill="{f}" {extra}/>'
    def line(x1, y1, x2, y2, c, w=4): return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="{w}" stroke-linecap="round"/>'
    def poly(pts, f, extra=''): return f'<polygon points="{pts}" fill="{f}" {extra}/>'
    def star(cx, cy, r, f, n=5, inner=0.42):
        pts = []
        for i in range(n * 2):
            ang = math.pi / n * i - math.pi / 2
            rr = r if i % 2 == 0 else r * inner
            pts.append(f'{cx + rr * math.cos(ang):.1f},{cy + rr * math.sin(ang):.1f}')
        return poly(' '.join(pts), f)
    GOLD, GOLD2 = '#d4a537', '#b7861f'
    RED, GREEN, BLUE = '#c0392b', '#2e8b57', '#2c6fb0'

    # ---- Certificate decor --------------------------------------------------
    if key == 'seal':
        body = ''
        # scalloped rosette rim
        pts = []
        for i in range(24):
            ang = math.pi / 12 * i; rr = 108 if i % 2 == 0 else 96
            pts.append(f'{120 + rr * math.cos(ang):.1f},{120 + rr * math.sin(ang):.1f}')
        body += poly(' '.join(pts), GOLD2)
        body += circ(120, 120, 86, GOLD)
        body += circ(120, 120, 72, '#f6e7bd')
        body += circ(120, 120, 72, 'none', f'stroke="{GOLD2}" stroke-width="3"')
        body += star(120, 108, 34, GOLD2)
        # two ribbon tails
        body += poly('98,178 86,232 114,214 120,232', RED)
        body += poly('142,178 154,232 126,214 120,232', '#9e2c22')
        return body
    if key == 'rosette':
        body = ''
        for i in range(16):
            ang = math.pi / 8 * i
            body += f'<ellipse cx="{120 + 56 * math.cos(ang):.1f}" cy="{96 + 56 * math.sin(ang):.1f}" rx="20" ry="11" fill="{BLUE}" transform="rotate({math.degrees(ang):.0f} {120 + 56 * math.cos(ang):.1f} {96 + 56 * math.sin(ang):.1f})"/>'
        body += circ(120, 96, 42, '#f0f4fa')
        body += circ(120, 96, 42, 'none', f'stroke="{BLUE}" stroke-width="3"')
        body += star(120, 96, 22, GOLD)
        body += poly('96,132 84,224 118,200 120,224', BLUE)
        body += poly('144,132 156,224 122,200 120,224', '#204f80')
        return body
    if key == 'laurel':
        body = ''
        for side in (-1, 1):
            for i in range(9):
                t = i / 8.0; ang = math.radians(-150 * side * (1 - t) + side * 15)
                x = 120 + side * (18 + 86 * math.sin(t * 1.6)); y = 210 - 150 * t
                body += f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="16" ry="7" fill="{GREEN}" transform="rotate({(-40 * side):.0f} {x:.1f} {y:.1f})"/>'
        body += f'<path d="M120 212 Q96 120 120 54 Q144 120 120 212" fill="none" stroke="{GREEN}" stroke-width="4"/>'
        return body
    if key == 'ribbon-banner':
        body = ''
        body += poly('30,112 60,96 60,144 30,128', GOLD2)
        body += poly('210,112 180,96 180,144 210,128', GOLD2)
        body += rect(54, 92, 132, 56, RED, 6)
        body += f'<rect x="54" y="92" width="132" height="56" rx="6" fill="none" stroke="#9e2c22" stroke-width="3"/>'
        return body
    if key == 'flourish':
        return (f'<path d="M20 60 Q110 20 120 90 Q130 20 220 60" fill="none" stroke="{GOLD2}" stroke-width="5" stroke-linecap="round"/>'
                f'<path d="M20 60 Q60 60 70 100" fill="none" stroke="{GOLD2}" stroke-width="4" stroke-linecap="round"/>'
                f'<path d="M220 60 Q180 60 170 100" fill="none" stroke="{GOLD2}" stroke-width="4" stroke-linecap="round"/>'
                + circ(120, 92, 7, GOLD2))
    if key == 'rule-border':
        return (f'<rect x="14" y="14" width="212" height="212" fill="none" stroke="{GOLD2}" stroke-width="5"/>'
                f'<rect x="26" y="26" width="188" height="188" fill="none" stroke="{GOLD2}" stroke-width="2"/>'
                + ''.join(circ(c[0], c[1], 6, GOLD) for c in ((26, 26), (214, 26), (26, 214), (214, 214))))

    # ---- Christmas ----------------------------------------------------------
    if key == 'xmas-tree':
        body = rect(110, 196, 20, 30, '#7a4a21')
        for i, y in enumerate((70, 112, 154)):
            w = 60 + i * 34
            body += poly(f'120,{y} {120 - w / 2:.0f},{y + 60} {120 + w / 2:.0f},{y + 60}', GREEN)
        body += star(120, 56, 20, GOLD)
        for c, col in (((96, 150), RED), ((140, 130), '#e0b020'), ((112, 180), BLUE), ((132, 176), RED)):
            body += circ(c[0], c[1], 7, col)
        return body
    if key == 'snowflake':
        body = ''
        for i in range(6):
            ang = math.radians(60 * i)
            x2 = 120 + 92 * math.cos(ang); y2 = 120 + 92 * math.sin(ang)
            body += line(120, 120, x2, y2, '#8ec5e8', 6)
            mx = 120 + 50 * math.cos(ang); my = 120 + 50 * math.sin(ang)
            for s in (-1, 1):
                a2 = ang + s * math.radians(40)
                body += line(mx, my, mx + 26 * math.cos(a2), my + 26 * math.sin(a2), '#8ec5e8', 5)
        body += circ(120, 120, 10, '#cfe7f6')
        return body
    if key == 'bauble':
        body = rect(112, 34, 16, 18, GOLD2, 3)
        body += rect(104, 26, 32, 12, GOLD, 4)
        body += circ(120, 130, 78, RED)
        body += path('M60 120 Q120 90 180 120 Q120 150 60 120', '#e07a6e')
        body += circ(96, 104, 16, '#ffffff', 'opacity="0.35"')
        return body
    if key == 'gift':
        body = rect(48, 104, 144, 112, '#2c6fb0', 8)
        body += rect(48, 84, 144, 32, '#245f98', 6)
        body += rect(112, 84, 16, 132, GOLD)
        body += rect(48, 136, 144, 14, GOLD)
        body += path('M120 84 C96 48 66 66 120 84 C144 48 174 66 120 84', RED)
        return body
    if key == 'star':
        body = star(120, 118, 96, GOLD, 5, 0.46)
        body += star(120, 118, 54, '#f3dd92', 5, 0.46)
        return body

    # ---- Easter -------------------------------------------------------------
    if key == 'easter-egg':
        body = f'<ellipse cx="120" cy="128" rx="74" ry="96" fill="#f4c7d8"/>'
        body += f'<path d="M46 118 Q120 92 194 118" fill="none" stroke="{BLUE}" stroke-width="10"/>'
        body += f'<path d="M50 156 Q120 182 190 156" fill="none" stroke="{GREEN}" stroke-width="10" stroke-dasharray="14 10"/>'
        for x in (84, 120, 156):
            body += circ(x, 100, 7, GOLD)
        return body
    if key == 'bunny':
        body = f'<ellipse cx="94" cy="70" rx="18" ry="54" fill="#f3f3f3"/>'
        body += f'<ellipse cx="146" cy="70" rx="18" ry="54" fill="#f3f3f3"/>'
        body += f'<ellipse cx="94" cy="76" rx="9" ry="34" fill="#f4c7d8"/>'
        body += f'<ellipse cx="146" cy="76" rx="9" ry="34" fill="#f4c7d8"/>'
        body += circ(120, 150, 62, '#f3f3f3')
        body += circ(100, 140, 7, '#333') + circ(140, 140, 7, '#333')
        body += circ(120, 158, 9, '#f08a9e')
        body += circ(178, 196, 20, '#ffffff')
        return body
    if key == 'basket':
        body = path('M54 120 Q120 70 186 120', 'none', f'stroke="{GOLD}" stroke-width="10"')
        for c, col in (((100, 96), '#f4c7d8'), ((140, 96), '#bfe3ff'), ((120, 84), '#cdeccd')):
            body += f'<ellipse cx="{c[0]}" cy="{c[1]}" rx="18" ry="22" fill="{col}"/>'
        body += path('M56 120 L68 208 L172 208 L184 120 Z', '#a9772f')
        for x in range(64, 180, 16):
            body += line(x, 124, x + 4, 204, '#8a5f22', 5)
        body += rect(56, 118, 128, 12, '#7a5320', 4)
        return body

    # ---- Birthday -----------------------------------------------------------
    if key == 'balloon':
        body = f'<ellipse cx="120" cy="104" rx="66" ry="80" fill="{RED}"/>'
        body += poly('112,182 128,182 120,198', RED)
        body += f'<path d="M120 198 Q140 214 116 228" fill="none" stroke="#555" stroke-width="3"/>'
        body += f'<ellipse cx="98" cy="78" rx="16" ry="24" fill="#ffffff" opacity="0.3"/>'
        return body
    if key == 'cake':
        body = rect(52, 140, 136, 72, '#f4c7d8', 8)
        body += rect(52, 118, 136, 30, '#fff3f7', 8)
        body += path('M52 128 q17 18 34 0 q17 18 34 0 q17 18 34 0 q17 18 34 0 L186 148 L52 148 Z', '#fff3f7')
        body += rect(116, 78, 8, 38, GOLD)
        body += f'<path d="M120 66 q-10 10 0 16 q10 -6 0 -16" fill="{RED}"/>'
        for x, col in ((78, BLUE), (120, GREEN), (162, RED)):
            body += circ(x, 176, 6, col)
        return body
    if key == 'party-hat':
        body = poly('120,36 72,196 168,196', '#2c6fb0')
        for i in range(4):
            body += f'<path d="M{80 + i * 6} {176 - i * 38} q20 -10 40 0" fill="none" stroke="{GOLD}" stroke-width="6"/>'
        body += circ(120, 36, 12, RED)
        body += f'<ellipse cx="120" cy="196" rx="52" ry="12" fill="#245f98"/>'
        return body
    if key == 'bunting':
        body = f'<path d="M14 54 Q120 92 226 54" fill="none" stroke="#777" stroke-width="3"/>'
        cols = [RED, GOLD, GREEN, BLUE, RED, GOLD]
        for i in range(6):
            x = 26 + i * 38; y = 58 + (abs(2.5 - i)) * 4
            body += poly(f'{x},{y} {x + 30},{y} {x + 15},{y + 40}', cols[i])
        return body

    # ---- Congratulations / New job -----------------------------------------
    if key == 'trophy':
        body = path('M80 48 L160 48 L156 104 Q120 134 84 104 Z', GOLD)
        body += path('M80 60 Q46 60 52 92 Q58 112 84 104', 'none', f'stroke="{GOLD2}" stroke-width="8"')
        body += path('M160 60 Q194 60 188 92 Q182 112 156 104', 'none', f'stroke="{GOLD2}" stroke-width="8"')
        body += rect(112, 124, 16, 36, GOLD2)
        body += rect(86, 158, 68, 16, GOLD)
        body += rect(74, 174, 92, 20, GOLD2, 3)
        body += star(120, 78, 18, '#fff3c4')
        return body
    if key == 'medal':
        body = poly('96,30 118,120 90,120', BLUE)
        body += poly('144,30 122,120 150,120', RED)
        body += circ(120, 158, 54, GOLD)
        body += circ(120, 158, 42, GOLD2)
        body += star(120, 158, 26, '#fff3c4')
        return body
    if key == 'congrats-ribbon':
        body = circ(120, 92, 54, GOLD)
        body += circ(120, 92, 40, GOLD2)
        body += star(120, 92, 22, '#fff3c4')
        body += poly('92,132 72,224 116,196 120,222', RED)
        body += poly('148,132 168,224 124,196 120,222', '#9e2c22')
        return body

    # ---- Certifications -----------------------------------------------------
    if key == 'badge':
        body = poly('120,24 150,44 186,42 192,78 216,104 198,136 204,172 168,182 146,212 120,196 94,212 72,182 36,172 42,136 24,104 48,78 54,42 90,44', BLUE)
        body += circ(120, 112, 56, '#eef4fb')
        body += star(120, 104, 30, GOLD)
        body += rect(88, 150, 64, 8, '#204f80')
        return body
    if key == 'scroll':
        body = rect(60, 56, 120, 128, '#f6ecd2')
        body += f'<path d="M60 56 Q48 68 60 80 L60 56 Z" fill="#e2d2a8"/>'
        for y in (84, 104, 124, 144):
            body += line(78, y, 162, y, '#b7a173', 4)
        body += f'<rect x="48" y="44" width="144" height="18" rx="9" fill="#c8a24a"/>'
        body += f'<rect x="48" y="178" width="144" height="18" rx="9" fill="#c8a24a"/>'
        body += circ(170, 150, 18, RED)
        return body
    if key == 'cert-laurel':
        body = ''
        for side in (-1, 1):
            for i in range(7):
                t = i / 6.0; x = 120 + side * (26 + 70 * math.sin(t * 1.4)); y = 198 - 140 * t
                body += f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="15" ry="7" fill="{GOLD}" transform="rotate({(-35 * side):.0f} {x:.1f} {y:.1f})"/>'
        body += rect(96, 112, 48, 10, GOLD2, 4)
        body += star(120, 96, 22, GOLD)
        return body
    if key == 'cert-seal':
        body = ''
        pts = []
        for i in range(20):
            ang = math.pi / 10 * i; rr = 100 if i % 2 == 0 else 88
            pts.append(f'{120 + rr * math.cos(ang):.1f},{120 + rr * math.sin(ang):.1f}')
        body += poly(' '.join(pts), '#2c6fb0')
        body += circ(120, 120, 78, '#eef4fb')
        body += circ(120, 120, 78, 'none', f'stroke="#204f80" stroke-width="3"')
        body += star(120, 120, 36, GOLD)
        return body
    return circ(120, 120, 60, '#cccccc')

# Category → list of (motif key, display name). ~26 motifs.
CLIPART = [
    ('Certificate decor', [
        ('seal', 'Award seal'), ('rosette', 'Prize rosette'), ('laurel', 'Laurel wreath'),
        ('ribbon-banner', 'Ribbon banner'), ('flourish', 'Corner flourish'), ('rule-border', 'Double-rule border'),
    ]),
    ('Christmas', [
        ('xmas-tree', 'Christmas tree'), ('snowflake', 'Snowflake'), ('bauble', 'Bauble'),
        ('gift', 'Gift'), ('star', 'Star'),
    ]),
    ('Easter', [
        ('easter-egg', 'Easter egg'), ('bunny', 'Bunny'), ('basket', 'Easter basket'),
    ]),
    ('Birthday', [
        ('balloon', 'Balloon'), ('cake', 'Birthday cake'), ('party-hat', 'Party hat'), ('bunting', 'Bunting'),
    ]),
    ('Congratulations / New job', [
        ('trophy', 'Trophy'), ('medal', 'Medal'), ('congrats-ribbon', 'Award ribbon'),
    ]),
    ('Certifications', [
        ('cert-seal', 'Certified seal'), ('cert-laurel', 'Laurel badge'), ('badge', 'Star badge'),
        ('scroll', 'Diploma scroll'),
    ]),
]

def clipart_uri(key):
    """SVG data URI for a clip-art motif (base64 so it round-trips through add_asset)."""
    svg = _svg_doc(_clipart_body(key)).encode('utf-8')
    return 'data:image/svg+xml;base64,' + base64.b64encode(svg).decode()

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

def tpl_blank(name='Untitled', width=794, height=1123):
    s = base_site(name, width=width, height=height,
                  palette=['#1f2a30', '#2a7d6b', '#f4f1ea', '#e0a43a', '#ffffff', '#5d6a71'])
    s['masters'][0]['objects'] = []          # print docs start with a clean master (no web nav)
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
# Prefer the PDF (cover + contents, opens in the in-app viewer); fall back to the HTML.
QUICKSTART_GUIDE = next((p for p in (os.path.join(_HERE, 'quickstart.pdf'), os.path.join(_HERE, 'quickstart.html')) if os.path.isfile(p)), os.path.join(_HERE, 'quickstart.pdf'))
MANUAL_GUIDE = next((p for p in (os.path.join(_HERE, 'manual.pdf'), os.path.join(_HERE, 'manual.html')) if os.path.isfile(p)), os.path.join(_HERE, 'manual.pdf'))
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

# ----------------------------------------------------------------------------
# The 698 templates in Jan's PagePlus X8 Premium Template Pack
# ----------------------------------------------------------------------------
# Two halves, like the WebPlus catalogue above: pageplus-templates.json holds
# the names, page sizes, page counts and colour schemes of all 698 (built by
# tools/pageplus-catalogue.py), and the pack itself is the .ppp files and
# Serif's own preview JPEGs. BOTH ship now — the pack is a repository resource
# as of 3 Dec 2026, see assets/README.md — so a fresh install has the templates
# rather than only an index of templates it does not have. The section still
# disappears when the pack cannot be found, because that is still possible
# (a source checkout without assets/, an archive kept on another drive).
#
# The difference from WebPlus is that these ARE openable: a .ppp is read for
# real by the serif reader, so picking one starts a document that is the
# template, at its own page size, rather than a recreation of it. Which is why
# the reader travels with the app too, in assets/serif-reader — see
# WPP_READER_BUNDLED. Templates nothing can open would be half a feature.

PAGEPLUS_CATALOGUE = os.path.join(_HERE, 'pageplus-templates.json')

#: Where the template pack is. The first entry is the one that matters now: the
#: pack is a repository resource (assets/pageplus-templates), the installer
#: copies it in beside this file and the Windows build bundles it, so a fresh
#: install has the templates rather than only the index of them. The rest are
#: the archive on Jan's own disk, kept so a machine that already has it keeps
#: working, and so a pack kept elsewhere can still be named with
#: PAGEDESIGNER_PAGEPLUS_TEMPLATES.
PAGEPLUS_ARCHIVE_DIRS = (os.path.join(_HERE, 'pageplus-templates'),
                         '~/serif-archive/pageplus-templates',
                         '~/Documents/Development/serif-archive/pageplus-templates',
                         '~/.local/share/pagedesigner/pageplus-templates')
_PAGEPLUS = None


def pageplus_catalogue():
    """The shipped metadata catalogue, read once. An empty dict if it isn't there."""
    global _PAGEPLUS
    if _PAGEPLUS is None:
        try:
            with open(PAGEPLUS_CATALOGUE, encoding='utf-8') as fh:
                _PAGEPLUS = json.load(fh)
        except Exception:
            _PAGEPLUS = {}
    return _PAGEPLUS


def pageplus_archive():
    """The folder holding the .ppp files and their previews, or None.

    Not memoised: it is three isdir() calls, and the answer changing (an
    external drive mounted, the archive renamed) should be noticed.
    """
    tried = [os.environ.get('PAGEDESIGNER_PAGEPLUS_TEMPLATES') or '']
    tried += [os.path.expanduser(p) for p in PAGEPLUS_ARCHIVE_DIRS]
    for root in tried:
        if root and os.path.isdir(os.path.join(root, 'Templates')) and \
                os.path.isdir(os.path.join(root, 'gallery')):
            return os.path.realpath(root)
    return None


def pageplus_available():
    """Is there anything to offer: both the catalogue and the files it describes."""
    return bool(pageplus_catalogue().get('templates')) and pageplus_archive() is not None


def pageplus_tree():
    """[(family, [(pack, [(group, [row, ...]), ...]), ...]), ...] in catalogue order.

    Three levels because the pack has three: Serif filed the greeting cards
    under an occasion — Happy Birthday ▸ Dad, Holidays ▸ Christmas — and the
    business packs flat. A group of '' means the templates sit straight under
    the pack, which is the common case; the catalogue is sorted so that each
    family, pack and group is one contiguous run.
    """
    out = []
    for row in pageplus_catalogue().get('templates', []):
        fam, pack, grp = row.get('family', ''), row.get('pack', ''), row.get('group', '')
        if not out or out[-1][0] != fam:
            out.append((fam, []))
        packs = out[-1][1]
        if not packs or packs[-1][0] != pack:
            packs.append((pack, []))
        groups = packs[-1][1]
        if not groups or groups[-1][0] != grp:
            groups.append((grp, []))
        groups[-1][1].append(row)
    return out


def pageplus_row(key):
    return next((r for r in pageplus_catalogue().get('templates', []) if r.get('key') == key), None)


def pageplus_schemes(row):
    """What the scheme picker offers: the template's own first, then the other 76."""
    own = list(row.get('schemes') or [])
    return own + [n for n in (pageplus_catalogue().get('generic_schemes') or []) if n not in own]


def pageplus_label(row):
    """What to call a template inside its pack.

    "Alpine — Brochure" is just the Brochure once you are already in Alpine,
    but a greeting card's name is all there is to tell it from the other nine
    in its pack, so that one is left whole.
    """
    name, pack = row.get('name') or '', row.get('pack') or ''
    for dash in (' — ', ' - '):
        if pack and name.startswith(pack + dash):
            return name[len(pack) + len(dash):]
    return name


def pageplus_files(row, archive=None):
    """(.ppp path, preview path) inside the archive, each None if it isn't there.

    The catalogue describes 698 and Jan's archive holds 698, but it is his
    archive: a half-restored copy should grey one template out, not break the
    page it is on.
    """
    root = archive or pageplus_archive()
    if not root:
        return None, None
    def under(sub, rel):
        p = os.path.join(root, sub, rel) if rel else None
        return p if p and os.path.isfile(p) else None
    return under('Templates', row.get('ppp')), under('gallery', row.get('preview'))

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

# --- live scheme switching (PagePlus "dynamic scheme colouring") -------------
# Template objects hold literal hex, not role tags, so we re-colour by remapping:
# site['serif']['rolemap'] (set in serif_site) says which hex each role currently
# is; to change a role we swap its old hex -> new hex across EVERY object via
# map_colors (the same walker Replace Colour uses: fill/stroke/color/head/accent/
# accentInk/cardbg/ink/dark/light/axis/grid, grad.c1/c2, colors[] gradient stops,
# page+master bg, palette, and #hex inside html). These are standalone (no GUI)
# so they can be unit-tested and reused from the Schemes dialog.

def _diff_rolemaps(old, new):
    """[(old_hex, new_hex), ...] for roles in BOTH maps whose colour actually changes.
    Longest role-list first so a shared old colour maps to the role we hit first; a
    swap only fires on an EXACT normalised-hex match, so order rarely matters."""
    pairs = []
    for role, nhex in (new or {}).items():
        ohex = (old or {}).get(role)
        if norm_hex(ohex) and norm_hex(nhex) and norm_hex(ohex) != norm_hex(nhex):
            pairs.append((norm_hex(ohex), norm_hex(nhex)))
    return pairs

def remap_colours(site, pairs):
    """Swap a batch of (old_hex, new_hex) across the whole publication in one pass,
    so chained roles (A->B while B->C) don't cascade. Returns props changed."""
    table = {o: n for o, n in pairs}
    n = [0]
    def fn(c):
        h = norm_hex(c)
        if h in table:
            n[0] += 1; return table[h]
        return c
    map_colors(site, fn)
    return n[0]

def apply_scheme(site, new_cols, new_name=None):
    """Re-colour `site` into a new scheme given its raw colour list. Uses the stored
    role->hex map as the 'from' side, computes the new map from new_cols, and swaps
    each role everywhere. Updates site['serif'] rolemap/scheme/cols. Returns props
    changed (0 if the site isn't template-based / nothing to do)."""
    serif = (site or {}).get('serif')
    if not isinstance(serif, dict):
        return 0
    old = serif.get('rolemap') or {}
    new = scheme_roles(new_cols or [])
    changed = remap_colours(site, _diff_rolemaps(old, new))
    serif['rolemap'] = dict(new)
    serif['cols'] = list(new_cols or [])
    if new_name is not None:
        serif['scheme'] = new_name
    return changed

def remap_role(site, role, new_hex):
    """Edit one scheme colour: swap this role's current hex -> new_hex everywhere and
    update the stored rolemap. Returns props changed."""
    serif = (site or {}).get('serif')
    if not isinstance(serif, dict):
        return 0
    old = (serif.get('rolemap') or {}).get(role)
    if not (norm_hex(old) and norm_hex(new_hex)):
        return 0
    changed = remap_colours(site, [(norm_hex(old), norm_hex(new_hex))]) if norm_hex(old) != norm_hex(new_hex) else 0
    serif.setdefault('rolemap', {})[role] = norm_hex(new_hex)
    return changed

# --- placeholder copy, varied per template so no two read the same ----------

def _pick(seq, key, salt=0):
    # 37 is prime and bigger than every list below, so a step of it never
    # lands back on the same entry — three cards on one page read as three.
    return seq[(sum(ord(c) for c in key) + salt * 37) % len(seq)]

# Greeking copy for Insert ▸ Fill with Placeholder Text (F5) — classic lorem ipsum.
LOREM_SENTENCES = [
    "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore et dolore magna aliqua.",
    "Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat.",
    "Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla pariatur.",
    "Excepteur sint occaecat cupidatat non proident, sunt in culpa qui officia deserunt mollit anim id est laborum.",
    "Sed ut perspiciatis unde omnis iste natus error sit voluptatem accusantium doloremque laudantium, totam rem aperiam.",
    "Nemo enim ipsam voluptatem quia voluptas sit aspernatur aut odit aut fugit, sed quia consequuntur magni dolores.",
    "Neque porro quisquam est, qui dolorem ipsum quia dolor sit amet, consectetur, adipisci velit.",
    "Quis autem vel eum iure reprehenderit qui in ea voluptate velit esse quam nihil molestiae consequatur.",
    "At vero eos et accusamus et iusto odio dignissimos ducimus qui blanditiis praesentium voluptatum deleniti.",
    "Et harum quidem rerum facilis est et expedita distinctio nam libero tempore, cum soluta nobis est eligendi.",
]

def lorem_html(paragraphs=3, sentences=4, salt=0):
    """Return `paragraphs` of lorem-ipsum as <p> HTML blocks."""
    out = []
    i = salt
    for _ in range(max(1, paragraphs)):
        s = [LOREM_SENTENCES[i % len(LOREM_SENTENCES)] for i in range(i, i + max(1, sentences))]
        i += max(1, sentences)
        out.append('<p>' + ' '.join(s) + '</p>')
    return ''.join(out)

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
    raw = cat.get('schemes', {}).get(scheme) or []
    C = scheme_roles(raw)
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
    # Record the scheme's role->hex map (and the raw colour list) so the doc can
    # be re-coloured live later: a scheme switch becomes "swap each role's old hex
    # for its new hex everywhere" — see apply_scheme() / remap_role() below.
    s['serif'] = {'key': key, 'name': brand, 'scheme': scheme,
                  'category': row.get('category', ''), 'surface': row.get('surface', ''),
                  'rolemap': dict(C), 'cols': list(raw)}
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
               html=f'<p>© {H.escape(brand)}. Made with just a... PAGEdesigner.</p>'),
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
# When a PDF "Web / screen" export is in progress this holds down-rasterised copies of
# oversized embedded pictures (keyed by asset id). pixmap_for consults it first so the
# whole paint_obj path transparently draws the smaller images — keeping the file small —
# without touching the shared editor cache. Cleared again as soon as the export finishes.
_PIX_OVERRIDE = {}

def pixmap_for(site, key):
    if key in _PIX_OVERRIDE: return _PIX_OVERRIDE[key]
    src = site.get('assets', {}).get(key)
    if not src: return None
    if key not in _PIX:
        pm = QPixmap(); pm.loadFromData(QByteArray.fromBase64(src.split(',', 1)[1].encode()))
        _PIX[key] = pm
    return _PIX[key]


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

# ---- PhotoLab: live multi-slider image correction (PagePlus "Adjusting and
# Correcting Images"). Pure function so it can be unit-tested headless. params are
# percentages centred on 0: brightness/contrast/saturation/sharpness are enhance
# factors 1 + v/100 (so +50 → 1.5×, -50 → 0.5×); temperature is a warm/cool tint
# (+ warms: scale R up / B down; - cools: the reverse); hue rotates the HSV hue by
# v degrees. Alpha is preserved. All adjustments are no-ops at 0.
def apply_photolab(pil, params):
    src = pil if pil.mode == 'RGBA' else pil.convert('RGBA')
    a = src.split()[3]
    rgb = src.convert('RGB')
    def f(v): return max(0.05, 1.0 + v / 100.0)          # enhance factor from a ±% value
    b = params.get('brightness', 0); c = params.get('contrast', 0)
    s = params.get('saturation', 0); sh = params.get('sharpness', 0)
    temp = params.get('temperature', 0); hue = params.get('hue', 0)
    if b: rgb = _PILEnh.Brightness(rgb).enhance(f(b))
    if c: rgb = _PILEnh.Contrast(rgb).enhance(f(c))
    if s: rgb = _PILEnh.Color(rgb).enhance(f(s))
    if sh: rgb = _PILEnh.Sharpness(rgb).enhance(f(sh))
    if temp:
        # warm/cool: at ±100 shift R/B channels by ±~0.3× around 1.0
        rf = 1.0 + 0.3 * temp / 100.0; bf = 1.0 - 0.3 * temp / 100.0
        R, G, B = rgb.split()
        R = R.point(lambda px: min(255, int(px * rf)))
        B = B.point(lambda px: min(255, int(px * bf)))
        rgb = _PILImage.merge('RGB', (R, G, B))
    if hue:
        h, sv, vv = rgb.convert('HSV').split()
        d = int(round(hue * 255 / 360.0)) % 256
        h = h.point(lambda px: (px + d) % 256)
        rgb = _PILImage.merge('HSV', (h, sv, vv)).convert('RGB')
    return _PILImage.merge('RGBA', rgb.split() + (a,))

# ---- Cutout Studio (adapted from GRAPHICartist): remove a picture's background ----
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
    """Extract the subject of a picture from its background — the PagePlus Cutout Studio.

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


class PhotoLabDialog(QDialog):
    """PagePlus PhotoLab: live sliders (Brightness/Contrast/Saturation/Sharpness/
    Warmth/Hue) over a before/after preview. OK → self.params holds the chosen
    adjustment; the caller runs apply_photolab() once at full resolution."""
    SLIDERS = [('brightness', 'Brightness', -100, 100), ('contrast', 'Contrast', -100, 100),
               ('saturation', 'Saturation', -100, 100), ('sharpness', 'Sharpness', -100, 200),
               ('temperature', 'Warmth', -100, 100), ('hue', 'Hue', -180, 180)]
    PREV_MAX = 320  # preview working size (full-res is applied only on OK)

    def __init__(self, parent, qimage):
        super().__init__(parent)
        self.setWindowTitle('PhotoLab — Adjust Picture')
        self.params = {k: 0 for k, _, _, _ in self.SLIDERS}
        # a small PIL copy for the live preview; the real image is adjusted on OK
        w, h = qimage.width(), qimage.height()
        s = min(1.0, self.PREV_MAX / max(1, max(w, h)))
        if s < 1.0:
            qimage = qimage.scaled(max(1, int(w * s)), max(1, int(h * s)),
                                   Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self._before_q = qimage.convertToFormat(QImage.Format_ARGB32)
        self._prev_pil = _q2pil(self._before_q) if _HAS_PIL else None

        root = QVBoxLayout(self)
        pics = QHBoxLayout(); root.addLayout(pics)
        bcol = QVBoxLayout(); acol = QVBoxLayout(); pics.addLayout(bcol); pics.addLayout(acol)
        self._before_lbl = QLabel(); self._before_lbl.setAlignment(Qt.AlignCenter)
        self._after_lbl = QLabel(); self._after_lbl.setAlignment(Qt.AlignCenter)
        self._before_lbl.setPixmap(QPixmap.fromImage(self._before_q))
        bcol.addWidget(QLabel('<b>Before</b>', alignment=Qt.AlignCenter)); bcol.addWidget(self._before_lbl, 1)
        acol.addWidget(QLabel('<b>After</b>', alignment=Qt.AlignCenter)); acol.addWidget(self._after_lbl, 1)

        grid = QGridLayout(); root.addLayout(grid)
        self._sl = {}; self._val = {}
        for row, (key, name, lo, hi) in enumerate(self.SLIDERS):
            grid.addWidget(QLabel(name), row, 0)
            sl = QSlider(Qt.Horizontal); sl.setRange(lo, hi); sl.setValue(0); sl.setMinimumWidth(220)
            vl = QLabel('0'); vl.setMinimumWidth(34); vl.setAlignment(Qt.AlignRight)
            sl.valueChanged.connect(lambda v, k=key, l=vl: self._on_slide(k, v, l))
            grid.addWidget(sl, row, 1); grid.addWidget(vl, row, 2)
            self._sl[key] = sl; self._val[key] = vl

        # debounce the preview so dragging stays smooth
        self._timer = QTimer(self); self._timer.setSingleShot(True); self._timer.setInterval(90)
        self._timer.timeout.connect(self._render_preview)

        br = QHBoxLayout(); root.addLayout(br)
        reset = QPushButton('Reset'); reset.clicked.connect(self._reset); br.addWidget(reset); br.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); br.addWidget(bb)
        if not _HAS_PIL:
            bb.button(QDialogButtonBox.Ok).setEnabled(False)
            self._after_lbl.setText('Pillow not available')
        self._render_preview()

    def _on_slide(self, key, v, lbl):
        self.params[key] = v; lbl.setText(str(v)); self._timer.start()

    def _reset(self):
        for k, sl in self._sl.items(): sl.setValue(0)

    def _render_preview(self):
        if not _HAS_PIL or self._prev_pil is None: return
        try:
            out = apply_photolab(self._prev_pil, self.params)
            self._after_lbl.setPixmap(QPixmap.fromImage(_pil2q(out)))
        except Exception:
            self._after_lbl.setText('—')

    def is_identity(self):
        return not any(self.params.values())


ALIGN = {'left': Qt.AlignLeft, 'center': Qt.AlignHCenter, 'right': Qt.AlignRight, 'justify': Qt.AlignJustify}
DASH = {'solid': Qt.SolidLine, 'dashed': Qt.DashLine, 'dotted': Qt.DotLine}

def qfont(o):
    f = QFont(o.get('font', SANS)); f.setPixelSize(max(1, int(o.get('size', 16))))
    f.setBold(bool(o.get('bold'))); f.setItalic(bool(o.get('italic'))); f.setUnderline(bool(o.get('underline')))
    # Character-dialog typography: letter/word tracking (px) + small caps on the frame's font.
    tr = o.get('tracking', 0)
    if tr: f.setLetterSpacing(QFont.AbsoluteSpacing, float(tr))
    ws = o.get('wordspacing', 0)
    if ws: f.setWordSpacing(float(ws))
    if o.get('smallcaps'): f.setCapitalization(QFont.SmallCaps)
    return f

# Baseline grid: the active publication's baseline pitch (px, 0 = off), stamped here at
# paint/overflow time so make_doc() — a module-level function that only sees the object —
# can snap a frame's line-height onto the grid when o['snapbaseline'] is on. Module global
# (not an object key) so it never persists into the saved document.
BASELINE_PX = 0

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

def _merge_tokens(s, rec):
    """Replace {{field}} tokens in a string with CSV record values (unknown tokens kept)."""
    def repl(m):
        key = m.group(1).strip()
        return H.escape(str(rec.get(key, ''))) if key in rec else m.group(0)
    return re.sub(r'\{\{\s*([^}]+?)\s*\}\}', repl, s)

def _replace_word_in_html(html_src, old, new):
    """Replace whole-word `old` with `new` only in text (never inside tags)."""
    out = []
    for seg in re.split(r'(<[^>]+>)', html_src):
        out.append(seg if seg.startswith('<') else re.sub(r'\b' + re.escape(old) + r'\b', new, seg))
    return ''.join(out)

def _text_find_pattern(find, match_case):
    """A regex matching `find` (plain user text) within an HTML text node. The needle is
    HTML-escaped first so it matches the stored, escaped form (e.g. '&' -> '&amp;') and
    the surrounding entities/markup are left byte-for-byte untouched."""
    return re.compile(re.escape(esc(find)), 0 if match_case else re.IGNORECASE)

def _replace_text_in_html(html_src, find, repl, match_case=True, count=0):
    """Tag-safe substring replace: swap `find` for `repl` only in the text nodes of
    `html_src`, never inside a tag (so attributes/markup stay intact). Returns
    (new_html, n_replaced). `count=0` replaces every occurrence; `count=1` replaces at
    most one occurrence across the whole string."""
    if not find:
        return html_src, 0
    pat = _text_find_pattern(find, match_case)
    repl_esc = esc(repl)
    budget = [count] if count else None   # None = unlimited; else a shared remaining-count
    out = []
    n = 0
    for seg in re.split(r'(<[^>]+>)', html_src):
        if seg.startswith('<') or not seg:
            out.append(seg); continue
        if budget is not None:
            if budget[0] <= 0:
                out.append(seg); continue
            new_txt, k = pat.subn(repl_esc, seg, count=budget[0]); budget[0] -= k
        else:
            new_txt, k = pat.subn(repl_esc, seg)
        n += k
        out.append(new_txt)
    return ''.join(out), n

def _count_text_in_html(html_src, find, match_case=True):
    """Count tag-safe occurrences of `find` in the text nodes of `html_src`."""
    if not find:
        return 0
    pat = _text_find_pattern(find, match_case)
    n = 0
    for seg in re.split(r'(<[^>]+>)', html_src):
        if seg.startswith('<') or not seg:
            continue
        n += len(pat.findall(seg))
    return n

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
        # Baseline-grid snap: force this frame's line pitch up to the nearest multiple of the
        # publication baseline that is >= the natural line height, so successive lines land on
        # the grid. Only when the frame opts in (snapbaseline) and a grid is active.
        if o.get('snapbaseline') and BASELINE_PX > 0:
            natural = (1.4 if lh == 'normal' else float(lh)) * o.get('size', 16)
            snapped = math.ceil(natural / BASELINE_PX - 1e-9) * BASELINE_PX
            bf.setLineHeight(float(snapped), 3)  # 3 = MinimumHeight
        elif lh != 'normal':
            bf.setLineHeight(float(lh) * o.get('size', 16), 3)  # 3 = MinimumHeight, like CSS line-height
        if not bf.hasProperty(QTextBlockFormat.BlockAlignment):
            bf.setAlignment(ALIGN.get(o.get('align', 'left'), Qt.AlignLeft))
        cur.setBlockFormat(bf); blk = blk.next()
    pad = o.get('pad', 8) if o['type'] == 'text' else 0
    doc.setTextWidth(max(10, o['w'] - 2 * pad))
    return doc

def _free_segments(inner_w, top, bot, excl):
    """Horizontal segments of [0, inner_w] free of any exclusion rect over the band
    [top, bot]. Used to flow text around wrap objects."""
    segs = [(0.0, inner_w)]
    for (x1, y1, x2, y2) in excl:
        if y2 <= top or y1 >= bot or x2 <= x1:
            continue
        bx1, bx2 = max(0.0, x1), min(inner_w, x2)
        out = []
        for sx1, sx2 in segs:
            if bx2 <= sx1 or bx1 >= sx2: out.append((sx1, sx2)); continue
            if sx1 < bx1: out.append((sx1, bx1))
            if bx2 < sx2: out.append((bx2, sx2))
        segs = out
    return [(a, b) for a, b in segs if b - a > 4]

def draw_wrapped_text(p, doc, inner_w, pad, excl, color):
    """Lay out doc's blocks line-by-line, flowing each line into the widest free
    horizontal segment (so text wraps around overlapping wrap objects)."""
    p.save(); p.setPen(QColor(color)); y = 0.0
    blk = doc.begin()
    while blk.isValid():
        lay = blk.layout(); lay.beginLayout()
        while True:
            line = lay.createLine()
            if not line.isValid(): break
            line.setLineWidth(inner_w); lh = line.height(); tries = 0
            while True:
                segs = _free_segments(inner_w, y, y + lh, excl)
                if segs: break
                below = [y2 for (x1, y1, x2, y2) in excl if y2 > y and y1 < y + lh]
                if not below or tries > 400: segs = [(0.0, inner_w)]; break
                y = max(below); tries += 1
            seg = max(segs, key=lambda s: s[1] - s[0])
            line.setLineWidth(seg[1] - seg[0]); line.setPosition(QPointF(seg[0], y))
            y += lh
        lay.endLayout(); lay.draw(p, QPointF(pad, pad))
        y += blk.blockFormat().bottomMargin()
        blk = blk.next()
    p.restore()

def wrap_exclusions(o, site, page, pad):
    """Exclusion rects (in o's inner text coords) for sibling objects marked wrap
    that overlap this text frame."""
    ox, oy, ow, oh, GAP = o['x'], o['y'], o['w'], o['h'], 7
    excl = []
    for q in page_objects(site, page):
        if q.get('id') == o.get('id') or not q.get('wrap') or q.get('hidden'): continue
        qx1, qy1 = q['x'] - GAP, q['y'] - GAP
        qx2, qy2 = q['x'] + q['w'] + GAP, q['y'] + q['h'] + GAP
        if qx2 <= ox or qx1 >= ox + ow or qy2 <= oy or qy1 >= oy + oh: continue
        excl.append(((qx1 - ox) - pad, (qy1 - oy) - pad, (qx2 - ox) - pad, (qy2 - oy) - pad))
    return excl

def flow_chain(page, o, site=None):
    """The ordered list of text frames in o's linked-text story. The story's text
    lives on the head frame; followers render slices of it. When `site` is given the
    chain is resolved across ALL pages (frame ids are globally unique) so a story can
    autoflow onto later pages; otherwise it stays page-local (original behaviour)."""
    if page is None and site is None:
        return [o]
    if site is not None:
        byid = {x['id']: x for p in site['pages'] for x in p.get('objects', [])}
    else:
        byid = {x['id']: x for x in page.get('objects', [])}
    head = byid.get(o.get('flow_head')) or o
    chain, seen, cur = [head], {head['id']}, head
    while cur.get('flow_next') in byid and cur['flow_next'] not in seen:
        cur = byid[cur['flow_next']]; chain.append(cur); seen.add(cur['id'])
    return chain

def _page_of(site, oid):
    """The page dict holding the object with this id (None if unplaced)."""
    for p in site['pages']:
        if any(x['id'] == oid for x in p.get('objects', [])):
            return p
    return None

def _chain_capacity(chain):
    """Total vertical capacity (px) of a linked story, measured EXACTLY as paint_obj
    does: each frame holds `h - 2*pad` of the shared document (clamped to >=1), summed."""
    pad = chain[0].get('pad', 8)
    return sum(max(1, cf['h'] - 2 * pad) for cf in chain)

# Autoflow clones the tail frame's whole dict for each continuation, so EVERY layout
# prop (w/h, pad, pgap, cols, colgap, font, size, lh, align, fill, stroke, snapbaseline…)
# is carried over. Only these per-object / story-ownership keys must NOT be copied.
_AUTOFLOW_DROP = ('id', 'html', 'flow_head', 'flow_next', 'link', 'anchor', 'name', 'locked')

def autoflow(site, head, limit=50, add_page_fn=None):
    """Continue an overflowing linked-text story into NEW frames on following pages
    until nothing overflows. Pure data operation on `site` — no GUI. Returns a dict
    with counts/the frames & pages added so callers can report and (un)do.

    Algorithm:
      * Resolve the full cross-page chain; the head frame owns the html.
      * While the shared document is taller than the chain's summed capacity
        (same test paint_obj uses) and we're under `limit`:
          - clone the current TAIL frame's geometry/layout onto the NEXT page
            (creating one, same size/master, if there is no next page),
          - link it: old tail's flow_next -> new id, new frame's flow_head = head id,
          - re-measure with the new capacity and repeat.
    `add_page_fn(after_page)` lets the GUI create a page its own way; the default
    appends a plain page cloning the previous page's height/master/bg."""
    head = flow_chain(None, head, site)[0]          # normalise to the story's head
    if head['type'] != 'text':
        return dict(ok=False, reason='nottext', added=0, pages=0)
    doc_h = make_doc(head).size().height()
    chain = flow_chain(None, head, site)
    if doc_h <= _chain_capacity(chain) + 1:
        return dict(ok=False, reason='fits', added=0, pages=0, chain=len(chain))

    def default_add_page(after):
        idx = site['pages'].index(after)
        p = dict(id=uid(), title=f"{after.get('title', 'Page')} (cont.)",
                 file=slug('page', {q['file'] for q in site['pages']}),
                 master=after.get('master', site['masters'][0]['id']), nav=False,
                 level=after.get('level', 0), height=after.get('height'), bg='', objects=[])
        site['pages'].insert(idx + 1, p); return p
    mk_page = add_page_fn or default_add_page

    added_frames, added_pages, n = [], [], 0
    while doc_h > _chain_capacity(chain) + 1 and n < limit:
        tail = chain[-1]
        tp = _page_of(site, tail['id']) or site['pages'][0]
        ti = site['pages'].index(tp)
        if ti + 1 < len(site['pages']):
            nxt = site['pages'][ti + 1]
        else:
            nxt = mk_page(tp); added_pages.append(nxt)
        clone = {k: copy.deepcopy(v) for k, v in tail.items() if k not in _AUTOFLOW_DROP}
        clone['id'] = uid(); clone['flow_head'] = head['id']; clone['flow_next'] = None
        nxt['objects'].append(clone)
        tail['flow_next'] = clone['id']
        added_frames.append(clone); chain.append(clone); n += 1
    return dict(ok=True, added=len(added_frames), pages=len(added_pages),
                chain=len(chain), frames=added_frames, newpages=added_pages,
                overflow=doc_h > _chain_capacity(chain) + 1)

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

def pixmap_from_src(src):
    """A QPixmap from a data: URI or a file path (None if it can't be loaded)."""
    if not src:
        return None
    pm = QPixmap()
    try:
        if src.startswith('data:'):
            pm.loadFromData(QByteArray.fromBase64(src.split(',', 1)[1].encode()))
        else:
            pm.load(src)
    except Exception:
        return None
    return pm if not pm.isNull() else None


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
    img = o.get('fillimg')
    if img:
        pm = pixmap_from_src(img)
        if pm:
            if o.get('fillmode') == 'tile':
                return QBrush(pm)   # repeats at natural size
            w = max(1, int(round(o['w']))); h = max(1, int(round(o['h'])))
            return QBrush(pm.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
    g = o.get('grad')
    if g:
        w, h = o['w'], o['h']; stops = grad_stops(g)
        if g.get('type') == 'radial':
            if g.get('path') and 'x0' in g:
                cx, cy = g['x0'] * w, g['y0'] * h
                rad = math.hypot((g.get('x1', 1) - g['x0']) * w, (g.get('y1', 1) - g['y0']) * h) or max(w, h) / 2
                rg = QRadialGradient(cx, cy, rad)
            else:
                rg = QRadialGradient(w / 2, h / 2, max(w, h) / 2)
            for pos, col in stops: rg.setColorAt(pos, QColor(col))
            return QBrush(rg)
        if g.get('path') and all(k in g for k in ('x0', 'y0', 'x1', 'y1')):
            # Interactive Fill-Tool path: explicit start/end in frame-relative coords.
            lg = QLinearGradient(g['x0'] * w, g['y0'] * h, g['x1'] * w, g['y1'] * h)
        else:
            ang = math.radians(g.get('angle', 90))
            cx, cy, dx, dy = w / 2, h / 2, math.cos(ang), math.sin(ang)
            lg = QLinearGradient(cx - dx * w / 2, cy - dy * h / 2, cx + dx * w / 2, cy + dy * h / 2)
        for pos, col in stops: lg.setColorAt(pos, QColor(col))
        return QBrush(lg)
    return QBrush(QColor(o['fill'])) if o.get('fill') else QBrush(Qt.NoBrush)


# --------------------------------------------------- global colour find/replace
_HEXRE = re.compile(r'#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?\b')


def norm_hex(c):
    """Normalise a colour to lower-case 6-digit #rrggbb, or None if it isn't a hex colour."""
    if not isinstance(c, str):
        return None
    c = c.strip()
    m = re.fullmatch(r'#([0-9a-fA-F]{3})', c)
    if m:
        return '#' + ''.join(ch * 2 for ch in m.group(1)).lower()
    if re.fullmatch(r'#[0-9a-fA-F]{6}', c):
        return c.lower()
    return None


def map_colors(site, fn):
    """Call fn(hex)->hex on every colour used anywhere in the publication (object
    fills, strokes, text, gradients, table/chart/nav colours, page backgrounds and
    the palette). Used for both scanning (fn records) and replacing (fn swaps)."""
    SCALAR = ('fill', 'stroke', 'color', 'head', 'accent', 'accentInk', 'cardbg',
              'ink', 'dark', 'light', 'axis', 'grid')
    for cont in site.get('masters', []) + site.get('pages', []):
        if norm_hex(cont.get('bg')):
            cont['bg'] = fn(cont['bg'])
        for o in cont.get('objects', []):
            for k in SCALAR:
                if norm_hex(o.get(k)):
                    o[k] = fn(o[k])
            g = o.get('grad')
            if isinstance(g, dict):
                for ck in ('c1', 'c2'):
                    if norm_hex(g.get(ck)):
                        g[ck] = fn(g[ck])
            cols = o.get('colors')
            if isinstance(cols, list):
                o['colors'] = [fn(c) if norm_hex(c) else c for c in cols]
            h = o.get('html')
            if isinstance(h, str) and '#' in h:
                o['html'] = _HEXRE.sub(lambda m: fn(m.group(0)) if norm_hex(m.group(0)) else m.group(0), h)
    if norm_hex(site.get('bg')):
        site['bg'] = fn(site['bg'])
    pal = site.get('palette')
    if isinstance(pal, list):
        site['palette'] = [fn(c) if norm_hex(c) else c for c in pal]

def nav_items(site, o=None):
    if o and o.get('pages'):
        byid = {q['id']: q for q in site['pages']}
        return [(byid[i], []) for i in o['pages'] if i in byid]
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
    ('burst', 'Starburst'), ('seal', 'Badge seal'),
    ('ribbon', 'Ribbon banner'), ('pennant', 'Pennant'),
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
    if name in ('burst', 'seal'):
        n, inner = (16, 0.66) if name == 'burst' else (24, 0.9)
        off = -math.pi / 2; pts = []
        for i in range(n * 2):
            k = 1.0 if i % 2 == 0 else inner; a = off + i * math.pi / n
            pts.append((cx + cx * k * math.cos(a), cy + cy * k * math.sin(a)))
        return _qs_poly(pts)
    if name == 'ribbon':
        return _qs_poly([(0, 0), (w, 0), (w * .88, cy), (w, h), (0, h), (w * .12, cy)])
    if name == 'pennant':
        return _qs_poly([(0, 0), (w, 0), (w * .74, cy), (w, h), (0, h)])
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
    elif o.get('fillimg'):
        pid = 'qsp_' + re.sub(r'[^A-Za-z0-9]', '', str(o.get('id', 'x')))
        if o.get('fillmode') == 'tile':
            t = min(w, h) / 3 or 1
            defs = (f'<pattern id="{pid}" patternUnits="userSpaceOnUse" width="{t:g}" height="{t:g}">'
                    f'<image href="{o["fillimg"]}" width="{t:g}" height="{t:g}" preserveAspectRatio="xMidYMid slice"/></pattern>')
        else:   # stretch to fill the whole shape
            defs = (f'<pattern id="{pid}" patternContentUnits="objectBoundingBox" width="1" height="1">'
                    f'<image href="{o["fillimg"]}" width="1" height="1" preserveAspectRatio="none"/></pattern>')
        fill = f'url(#{pid})'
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

def _obj_layer(o, site, page, hide_text, edit, pad=0):
    """Render an object's body to its own transparent QImage, with `pad` px of
    transparent margin all round (so edges have room to blur into for feather). The
    object sits at (pad,pad). 1:1 logical px — plenty for reflection/feather/bevel.
    Reuses the temp-layer trick from paint_obj."""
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
    """Draw reflection, outer glow and/or drop shadow BEHIND an object (canvas + PDF).
    (Reflection/feather/bevel need the object rendered to a layer — those branches are
    only taken when a `site`/`page` aren't needed, i.e. they re-render the body here.)"""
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
        # Soft edges: re-render the body, blur its alpha, then draw it back ON TOP of a
        # version with the hard body erased. Simpler & robust: erase the object's own
        # footprint (DestinationOut by the sharp silhouette) then stamp the feathered copy.
        rad = max(1, int(round(fe.get('radius', 6))))
        pad = rad + 2                                  # room for the edge to blur into
        img = _obj_layer(o, site, page, hide_text, edit, pad=pad)
        soft = _blur_alpha_img(img, rad)
        p.save()
        if sil is not None:
            # knock out the crisp original within the silhouette so only the soft copy shows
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
    Feather is canvas/PDF-only (no faithful CSS — `filter:blur` would blur colour too),
    so it emits nothing here."""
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

# ============================================================ Charts & QR codes
# Two object types PagePlus offered that this app was missing. Both render through
# paint_obj (so they appear on the canvas AND in the exported PDF).

def _chart_data(o):
    out = []
    for row in (o.get('data') or []):
        try:
            out.append((str(row[0]), float(row[1])))
        except (ValueError, TypeError, IndexError):
            pass
    return out


def paint_chart(p, o):
    """Draw a bar, column, pie or line chart in local coords (0,0 .. w,h)."""
    from PySide6.QtGui import QPainterPath
    w, h = float(o['w']), float(o['h'])
    data = _chart_data(o)
    ink = QColor(o.get('ink', '#243137'))
    cols = o.get('colors') or ['#2a7d6b']
    kind = o.get('kind', 'bar')
    fnt = QFont(o.get('font', 'Noto Sans')); fnt.setPixelSize(12)
    # frame
    rad = o.get('radius', 6)
    r = QRectF(0, 0, w, h)
    if o.get('fill'):
        p.setPen(Qt.NoPen); p.setBrush(QColor(o['fill']))
        p.drawRoundedRect(r, rad, rad) if rad else p.drawRect(r)
    if o.get('strokeW', 0) > 0 and o.get('stroke'):
        p.setPen(QPen(QColor(o['stroke']), o['strokeW'])); p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), rad, rad) if rad else p.drawRect(r)
    pad = 14.0
    top = pad
    title = (o.get('title') or '').strip()
    if title:
        tf = QFont(o.get('font', 'Noto Sans')); tf.setPixelSize(15); tf.setBold(True)
        p.setFont(tf); p.setPen(ink)
        p.drawText(QRectF(pad, 6, w - 2 * pad, 22), Qt.AlignLeft | Qt.AlignVCenter, title)
        top = 30
    if not data:
        p.setFont(fnt); p.setPen(QColor('#8a949b'))
        p.drawText(r, Qt.AlignCenter, 'Double-click to add chart data')
        return
    maxv = max((v for _, v in data), default=1) or 1

    if kind == 'pie':
        total = sum(v for _, v in data) or 1
        d = min(w - 2 * pad, h - top - pad - 16)
        cx, cy = pad + d / 2, top + d / 2
        rect = QRectF(cx - d / 2, cy - d / 2, d, d)
        ang = 90 * 16
        p.setPen(QPen(QColor('#ffffff'), 2))
        for i, (lbl, v) in enumerate(data):
            span = -int(round(v / total * 360 * 16))
            p.setBrush(QColor(cols[i % len(cols)]))
            p.drawPie(rect, ang, span); ang += span
        # legend
        p.setFont(fnt); lx = cx + d / 2 + 16; ly = top
        for i, (lbl, v) in enumerate(data):
            p.setPen(Qt.NoPen); p.setBrush(QColor(cols[i % len(cols)]))
            p.drawRect(QRectF(lx, ly, 11, 11))
            p.setPen(ink); p.drawText(QRectF(lx + 16, ly - 3, w - lx - 16, 17), Qt.AlignLeft | Qt.AlignVCenter,
                                      f'{lbl}  ({v:g})')
            ly += 19
        return

    # axes area (bar/column/line)
    axl, axb = pad + 4, h - pad - 16
    axr, axt = w - pad, top + 4
    p.setPen(QPen(QColor(o.get('grid', '#e6ebee')), 1))
    for g in range(1, 4):
        gy = axt + (axb - axt) * g / 4
        p.drawLine(QPointF(axl, gy), QPointF(axr, gy))
    p.setPen(QPen(QColor(o.get('axis', '#9aa4ab')), 1.4))
    p.drawLine(QPointF(axl, axt), QPointF(axl, axb)); p.drawLine(QPointF(axl, axb), QPointF(axr, axb))
    n = len(data); slot = (axr - axl) / n
    p.setFont(fnt)
    if kind == 'line':
        pts = []
        for i, (lbl, v) in enumerate(data):
            x = axl + slot * (i + 0.5); y = axb - (axb - axt) * (v / maxv)
            pts.append(QPointF(x, y))
        p.setPen(QPen(QColor(cols[0]), 2.5)); p.setBrush(Qt.NoBrush)
        for i in range(len(pts) - 1):
            p.drawLine(pts[i], pts[i + 1])
        p.setBrush(QColor(cols[0])); p.setPen(QPen(QColor('#ffffff'), 1.5))
        for pt in pts:
            p.drawEllipse(pt, 3.5, 3.5)
        for i, (lbl, v) in enumerate(data):
            p.setPen(QColor('#5c6b73'))
            p.drawText(QRectF(axl + slot * i, axb + 2, slot, 15), Qt.AlignCenter, lbl)
    else:  # bar / column
        bw = slot * 0.6
        for i, (lbl, v) in enumerate(data):
            bh = (axb - axt) * (v / maxv)
            x = axl + slot * i + (slot - bw) / 2
            p.setPen(Qt.NoPen); p.setBrush(QColor(cols[i % len(cols)]))
            p.drawRect(QRectF(x, axb - bh, bw, bh))
            p.setPen(QColor('#5c6b73'))
            p.drawText(QRectF(axl + slot * i, axb + 2, slot, 15), Qt.AlignCenter, lbl)


# ---- QR Code generator: byte mode, ECC level M, versions 1-10 ----
_QR_EC_M = {
    1: (10, [(1, 16)]), 2: (16, [(1, 28)]), 3: (26, [(1, 44)]), 4: (18, [(2, 32)]),
    5: (24, [(2, 43)]), 6: (16, [(4, 27)]), 7: (18, [(4, 31)]), 8: (22, [(2, 38), (2, 39)]),
    9: (22, [(3, 36), (2, 37)]), 10: (26, [(4, 43), (1, 44)]),
}
_QR_ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
             7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50]}
_QR_CAP_M = {1: 14, 2: 26, 3: 42, 4: 62, 5: 84, 6: 106, 7: 122, 8: 152, 9: 180, 10: 213}

_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11d
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(n):
    g = [1]
    for i in range(n):
        g2 = [0] * (len(g) + 1)
        for j in range(len(g)):
            g2[j] ^= _gf_mul(g[j], 1)
            g2[j + 1] ^= _gf_mul(g[j], _GF_EXP[i])
        g = g2
    return g


def _rs_ecc(data, n):
    g = _rs_generator(n)
    res = list(data) + [0] * n
    for i in range(len(data)):
        c = res[i]
        if c:
            for j in range(len(g)):
                res[i + j] ^= _gf_mul(g[j], c)
    return res[len(data):]


def qr_matrix(text):
    """Return a 2D list (0/1) for the smallest fitting QR (byte mode, ECC M)."""
    raw = text.encode('utf-8')
    ver = next((v for v in range(1, 11) if len(raw) <= _QR_CAP_M[v]), 10)
    ecc_per, groups = _QR_EC_M[ver]
    total_data = sum(nb * dc for nb, dc in groups)
    # bit stream: mode 0100 + length + bytes
    bits = []
    def put(val, ln):
        for i in range(ln - 1, -1, -1):
            bits.append((val >> i) & 1)
    put(0b0100, 4)
    put(len(raw), 8 if ver < 10 else 16)
    for b in raw:
        put(b, 8)
    # terminator + pad to byte
    cap = total_data * 8
    for _ in range(min(4, cap - len(bits))):
        bits.append(0)
    while len(bits) % 8:
        bits.append(0)
    codewords = [int(''.join(str(b) for b in bits[i:i + 8]), 2) for i in range(0, len(bits), 8)]
    pads = [0xEC, 0x11]
    i = 0
    while len(codewords) < total_data:
        codewords.append(pads[i % 2]); i += 1
    # split into blocks, compute ecc
    blocks, eccs = [], []
    idx = 0
    for nb, dc in groups:
        for _ in range(nb):
            blk = codewords[idx:idx + dc]; idx += dc
            blocks.append(blk); eccs.append(_rs_ecc(blk, ecc_per))
    # interleave data then ecc
    stream = []
    maxd = max(len(b) for b in blocks)
    for i in range(maxd):
        for b in blocks:
            if i < len(b): stream.append(b[i])
    for i in range(ecc_per):
        for e in eccs:
            stream.append(e[i])
    databits = []
    for cw in stream:
        for i in range(7, -1, -1):
            databits.append((cw >> i) & 1)

    size = 17 + 4 * ver
    m = [[None] * size for _ in range(size)]
    res = [[False] * size for _ in range(size)]  # function-module reservation

    def place_finder(r, c):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                rr, cc = r + dr, c + dc
                if 0 <= rr < size and 0 <= cc < size:
                    inr = 0 <= dr <= 6 and 0 <= dc <= 6
                    ring = dr in (0, 6) or dc in (0, 6)
                    core = 2 <= dr <= 4 and 2 <= dc <= 4
                    m[rr][cc] = 1 if (inr and (ring or core)) else 0
                    res[rr][cc] = True
    place_finder(0, 0); place_finder(0, size - 7); place_finder(size - 7, 0)
    # timing
    for i in range(size):
        if m[6][i] is None:
            m[6][i] = 1 if i % 2 == 0 else 0; res[6][i] = True
        if m[i][6] is None:
            m[i][6] = 1 if i % 2 == 0 else 0; res[i][6] = True
    # alignment
    ap = _QR_ALIGN[ver]
    for ar in ap:
        for ac in ap:
            if res[ar][ac]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    rr, cc = ar + dr, ac + dc
                    ring = dr in (-2, 2) or dc in (-2, 2)
                    center = dr == 0 and dc == 0
                    m[rr][cc] = 1 if (ring or center) else 0; res[rr][cc] = True
    # dark module + reserve format areas
    m[size - 8][8] = 1; res[size - 8][8] = True
    for i in range(9):
        for (rr, cc) in [(8, i), (i, 8)]:
            if 0 <= rr < size and 0 <= cc < size and not res[rr][cc]:
                res[rr][cc] = True; m[rr][cc] = m[rr][cc] if m[rr][cc] is not None else 0
    for i in range(8):
        res[8][size - 1 - i] = True; res[size - 1 - i][8] = True
    # place data in zigzag
    di = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rng = range(size - 1, -1, -1) if upward else range(size)
        for row in rng:
            for c in (col, col - 1):
                if not res[row][c] and m[row][c] is None:
                    bit = databits[di] if di < len(databits) else 0; di += 1
                    m[row][c] = bit
        upward = not upward
        col -= 2

    def mask_fn(k):
        return [
            lambda r, c: (r + c) % 2 == 0,
            lambda r, c: r % 2 == 0,
            lambda r, c: c % 3 == 0,
            lambda r, c: (r + c) % 3 == 0,
            lambda r, c: (r // 2 + c // 3) % 2 == 0,
            lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
            lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
            lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
        ][k]

    def penalty(mat):
        pen = 0
        # rule 1: runs of >=5 in rows and cols
        for line in list(mat) + [list(x) for x in zip(*mat)]:
            run = 1
            for i in range(1, size):
                if line[i] == line[i - 1]:
                    run += 1
                else:
                    if run >= 5: pen += 3 + (run - 5)
                    run = 1
            if run >= 5: pen += 3 + (run - 5)
        # rule 2: 2x2 blocks
        for r in range(size - 1):
            for c in range(size - 1):
                if mat[r][c] == mat[r][c + 1] == mat[r + 1][c] == mat[r + 1][c + 1]:
                    pen += 3
        # rule 3: finder-like 1011101 + 0000
        pat1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0]
        pat2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1]
        for line in list(mat) + [list(x) for x in zip(*mat)]:
            for i in range(size - 11 + 1):
                seg = line[i:i + 11]
                if seg == pat1 or seg == pat2: pen += 40
        # rule 4: dark proportion
        dark = sum(sum(row) for row in mat)
        ratio = dark * 100 // (size * size)
        pen += min(abs(ratio - 50) // 5, 20) * 10 if False else (abs(ratio - 50) // 5) * 10
        return pen

    best, best_pen, best_k = None, None, 0
    for k in range(8):
        fn = mask_fn(k)
        mat = [[(m[r][c] ^ 1) if (not res[r][c] and fn(r, c)) else (m[r][c] or 0)
                for c in range(size)] for r in range(size)]
        # format info for ECC M (01) + mask k
        fmt = _qr_format_bits(k)
        for i in range(6): mat[8][i] = fmt[i]
        mat[8][7] = fmt[6]; mat[8][8] = fmt[7]; mat[7][8] = fmt[8]
        for i in range(9, 15): mat[14 - i][8] = fmt[i]
        for i in range(8): mat[size - 1 - i][8] = fmt[i]
        for i in range(8, 15): mat[8][size - 15 + i] = fmt[i]
        pen = penalty(mat)
        if best_pen is None or pen < best_pen:
            best, best_pen, best_k = mat, pen, k
    return best


def _qr_format_bits(mask):
    # ECC level M = 0b00, 5-bit data = (00 << 3) | mask
    data = (0b00 << 3) | mask
    v = data << 10
    g = 0b10100110111
    for i in range(14, 9, -1):
        if (v >> i) & 1:
            v ^= g << (i - 10)
    bits = (data << 10) | (v & 0x3ff)
    bits ^= 0b101010000010010
    return [(bits >> (14 - i)) & 1 for i in range(15)]


def paint_qr(o, p):
    """Draw a QR code for o['text'] in local coords (0,0 .. w,h)."""
    w, h = float(o['w']), float(o['h'])
    text = (o.get('text') or '').strip() or ' '
    try:
        mat = qr_matrix(text)
    except Exception:
        p.fillRect(QRectF(0, 0, w, h), QColor('#f2f2f2'))
        p.setPen(QColor('#8a949b')); p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, 'QR error')
        return
    n = len(mat); quiet = int(o.get('quiet', 4))
    units = n + 2 * quiet
    side = min(w, h)
    cell = side / units
    ox = (w - cell * units) / 2 + quiet * cell
    oy = (h - cell * units) / 2 + quiet * cell
    p.fillRect(QRectF((w - side) / 2, (h - side) / 2, side, side), QColor(o.get('light', '#ffffff')))
    p.setPen(Qt.NoPen); p.setBrush(QColor(o.get('dark', '#000000')))
    for r in range(n):
        for c in range(n):
            if mat[r][c]:
                p.drawRect(QRectF(ox + c * cell, oy + r * cell, cell + 0.5, cell + 0.5))


def _draw_picture_content(p, o, pm, r, w, h, rad):
    """Draw a picture's pixmap into rect r honouring fit + pan/zoom (Framed Picture
    Positioning). Caller sets clipping/feathering. img_zoom scales the source, pan_x/pan_y
    (-1..1) slide it within the slack; stretch ignores pan/zoom (it already fills exactly)."""
    pw_, ph_ = pm.width(), pm.height(); fit = o.get('fit', 'cover')
    z = max(0.1, float(o.get('img_zoom', 1.0))); px = float(o.get('pan_x', 0.0)); py = float(o.get('pan_y', 0.0))
    if fit == 'stretch':
        p.drawPixmap(r, pm, QRectF(0, 0, pw_, ph_))
    elif fit == 'contain':
        sc = min(w / pw_, h / ph_) * z; tw, th = pw_ * sc, ph_ * sc
        if o.get('fill'): p.fillRect(r, QColor(o['fill']))
        ox = (w - tw) / 2 + px * abs(w - tw) / 2
        oy = (h - th) / 2 + py * abs(h - th) / 2
        p.drawPixmap(QRectF(ox, oy, tw, th), pm, QRectF(0, 0, pw_, ph_))
    else:
        sc = max(w / pw_, h / ph_) * z; sw_, sh_ = w / sc, h / sc
        sx = min(max(0.0, (pw_ - sw_) / 2 + px * (pw_ - sw_) / 2), max(0.0, pw_ - sw_))
        sy = min(max(0.0, (ph_ - sh_) / 2 + py * (ph_ - sh_) / 2), max(0.0, ph_ - sh_))
        p.drawPixmap(r, pm, QRectF(sx, sy, sw_, sh_))


def _feather_grads(w, h, fe):
    """Four edge linear gradients (black=keep, transparent=drop) whose intersection, applied
    with DestinationIn, fades the alpha to 0 within `fe` px of each edge of a w×h rect."""
    out = []
    opq = QColor(0, 0, 0, 255); clr = QColor(0, 0, 0, 0)
    for (x0, y0, x1, y1) in ((0, 0, fe, 0), (w, 0, w - fe, 0), (0, 0, 0, fe), (0, h, 0, h - fe)):
        g = QLinearGradient(x0, y0, x1, y1); g.setColorAt(0, clr); g.setColorAt(1, opq)
        out.append(g)
    return out


def paint_obj(p, o, site, page, hide_text=False, edit=True):
    global BASELINE_PX
    BASELINE_PX = site.get('baseline', 0) if site else 0   # so make_doc can snap onto the grid
    # Transparency gradient (o['agrad']): render the object to a temp layer, multiply
    # its alpha by a linear a1→a2 fade across `angle`, then draw the masked layer back.
    # Composes with flat opacity because we draw the layer at the painter's opacity.
    ag = o.get('agrad')
    if ag and o['type'] not in ('nav', 'form', 'search', 'youtube', 'map'):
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
        if ag.get('path') and all(k in ag for k in ('x0', 'y0', 'x1', 'y1')):
            mg = QLinearGradient(ag['x0'] * w, ag['y0'] * h, ag['x1'] * w, ag['y1'] * h)
        else:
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
    if t == 'shape':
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
        pm = pixmap_for(site, o.get('src')) if o.get('src') else None
        feather = float(o.get('crop_feather', 0) or 0)
        # Non-destructive crop: inset the clip region by the stored crop fractions, and/or
        # clip to an irregular/shape path. The picture content still fills the full frame,
        # so cropping just hides the trimmed-away parts (Square / Irregular / Crop-to-Shape).
        crop = o.get('crop'); crop_path = o.get('crop_path')
        _crop_applied = False
        if (crop and any(crop.get(k, 0) for k in ('l', 't', 'r', 'b'))) or crop_path:
            p.save()
            if crop_path:
                cp = QPainterPath()
                poly = QPolygonF([QPointF(px * w, py * h) for px, py in crop_path])
                cp.addPolygon(poly); cp.closeSubpath(); p.setClipPath(cp)
            else:
                cx0 = w * crop.get('l', 0.0); cy0 = h * crop.get('t', 0.0)
                cx1 = w * (1 - crop.get('r', 0.0)); cy1 = h * (1 - crop.get('b', 0.0))
                p.setClipRect(QRectF(cx0, cy0, max(1.0, cx1 - cx0), max(1.0, cy1 - cy0)))
            _crop_applied = True
        # Feather: render the picture into an offscreen layer, then fade its alpha to 0
        # within `feather` px of each edge (same DestinationIn masking as agrad). Only when
        # there's an actual image — the placeholder keeps its hard edge.
        if feather > 0 and pm and not pm.isNull():
            sx = math.hypot(p.worldTransform().m11(), p.worldTransform().m12()) or 1
            sx = max(0.5, min(sx, 8))
            W, H = max(1, int(math.ceil(w * sx))), max(1, int(math.ceil(h * sx)))
            layer = QImage(W, H, QImage.Format_ARGB32_Premultiplied); layer.fill(Qt.transparent)
            lp = QPainter(layer); lp.setRenderHint(QPainter.Antialiasing); lp.setRenderHint(QPainter.SmoothPixmapTransform)
            lp.scale(sx, sx)
            _draw_picture_content(lp, o, pm, r, w, h, rad)
            # inset feather mask: opaque interior, linear fade to 0 over `feather` px at each edge
            fe = min(feather, min(w, h) / 2.0)
            lp.setCompositionMode(QPainter.CompositionMode_DestinationIn); lp.setPen(Qt.NoPen)
            for g in _feather_grads(w, h, fe):
                lp.setBrush(QBrush(g)); lp.drawRect(QRectF(0, 0, w, h))
            lp.end()
            p.drawImage(QRectF(0, 0, w, h), layer)
        else:
            # Decorative picture frames: clip to the frame's outline shape when set.
            fs = o.get('frameshape')
            path = QPainterPath()
            if fs and fs in QS_KEYS and fs not in ('rect',):
                if fs == 'ellipse': path.addEllipse(r)
                else: path = quickshape_path(fs, w, h)
            else:
                path.addRoundedRect(r, rad, rad)
            p.save(); p.setClipPath(path)
            if pm and not pm.isNull():
                _draw_picture_content(p, o, pm, r, w, h, rad)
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
        if _crop_applied: p.restore()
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
    elif t == 'chart':
        paint_chart(p, o)
    elif t == 'qr':
        paint_qr(o, p)
    elif t in ('text', 'artistic', 'button'):
        box()
        if not hide_text:
            if o.get('pagenum') and page is not None and site is not None:
                num = (site['pages'].index(page) + 1) if page in site['pages'] else 1
                o = dict(o, html=(o.get('html') or '<p>#</p>').replace('#', str(num)))
            pad = o.get('pad', 8) if t == 'text' else 0
            chained = t == 'text' and (o.get('flow_head') or o.get('flow_next'))
            chain = flow_chain(page, o, site) if chained else [o]
            head = chain[0]
            doc = make_doc(head)
            ctx = QAbstractTextDocumentLayout.PaintContext()
            ctx.palette.setColor(QPalette.Text, QColor(head.get('color', '#000')))
            if len(chain) > 1:
                idx = next((i for i, cf in enumerate(chain) if cf['id'] == o['id']), 0)
                offset = sum(max(1, cf['h'] - 2 * pad) for cf in chain[:idx])
                p.save(); p.setClipRect(r); p.translate(pad, pad - offset)
                doc.documentLayout().draw(p, ctx); p.restore()
                last = idx == len(chain) - 1
                overflow = doc.size().height() > offset + (h - 2 * pad) + 1
            else:
                cols = int(head.get('cols', 1)) if t == 'text' else 1
                excl = wrap_exclusions(o, site, page, pad) if (t == 'text' and page is not None and cols <= 1) else []
                if cols > 1:
                    # Newspaper columns: flow one document down column 1, then 2… by
                    # clipping each column rect and translating the doc up by a column's height.
                    gap = head.get('colgap', 16)
                    colw = max(10, (w - 2 * pad - (cols - 1) * gap) / cols)
                    colh = max(1.0, h - 2 * pad)
                    doc.setTextWidth(colw)
                    p.save(); p.setClipRect(r)
                    for ci in range(cols):
                        cx = pad + ci * (colw + gap)
                        p.save(); p.setClipRect(QRectF(cx, pad, colw, colh))
                        p.translate(cx, pad - ci * colh)
                        doc.documentLayout().draw(p, ctx); p.restore()
                    p.restore()
                    last, overflow = True, doc.size().height() > cols * colh + 1
                elif excl:
                    p.save(); p.setClipRect(r)
                    draw_wrapped_text(p, doc, w - 2 * pad, pad, excl, head.get('color', '#000'))
                    p.restore()
                    last, overflow = True, False
                else:
                    y = pad
                    if t == 'button': y = (h - doc.size().height()) / 2
                    p.save(); p.setClipRect(r); p.translate(pad, y)
                    doc.documentLayout().draw(p, ctx); p.restore()
                    last, overflow = True, (t == 'text' and doc.size().height() > (h - 2 * pad) + 1)
            # Overflow marker (editor only — never printed): a small red box with ▾.
            if edit and t == 'text' and overflow and last:
                s = 11.0; mr = QRectF(w - s - 1, h - s - 1, s, s)
                p.setPen(Qt.NoPen); p.setBrush(QColor('#d0352b')); p.drawRect(mr)
                p.setPen(QColor('#ffffff')); fnt = QFont('Noto Sans'); fnt.setPixelSize(9); fnt.setBold(True); p.setFont(fnt)
                p.drawText(mr, Qt.AlignCenter, '▾')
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
    if o.get('feather') or o.get('bevel'):
        draw_object_fx_over(p, o, site, page, hide_text, edit)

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
    """Render a page (or a sub-rectangle of it) to a QImage of exactly out_w × out_h px for the
    'Export As Picture' command. `src_rect` is a QRectF in page coordinates (px); None = whole page.
    When `supersample` we render at 2× and smooth-scale down for crisp anti-aliased edges and text.
    `transparent` keeps an alpha channel (no page background painted); otherwise the page background
    (or white) is flattened in. Uses the shared paint_obj path so gradients/cutouts/effects all show."""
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

def paint_page_vector(painter, site, page, Wpx, Hpx):
    """Paint one document page's objects onto `painter` at its current origin, vector —
    the same path export_pdf/print_document use. Does NOT fill the background."""
    for o in page_objects(site, page):
        if o.get('hidden'): continue
        painter.save(); painter.translate(o['x'], o['y'])
        if o.get('rot'):
            painter.translate(o['w'] / 2, o['h'] / 2); painter.rotate(o['rot']); painter.translate(-o['w'] / 2, -o['h'] / 2)
        painter.setOpacity(o.get('opacity', 1)); paint_obj(painter, o, site, page, edit=False); painter.restore()
        painter.setOpacity(1)

# ----------------------------------------------------------------------------
# Canva bridge — PowerPoint (.pptx), PDF and images in and out
# ----------------------------------------------------------------------------
# Canva has no public local document format: you cannot open a ".canva" file.
# What Canva's own Upload (import) and Download (export) support is PowerPoint,
# PDF and images, so this is the real bridge both ways. PPTX is the round-trip
# format Canva both reads and writes, so our export writes a valid minimal
# OOXML .pptx (one slide per page: a full-page raster of the design, with each
# text frame overlaid as a real editable PowerPoint text box) and our import
# reads a .pptx (Canva's or PowerPoint's) back into pages.

EMU = 914400                 # English Metric Units per inch (OOXML)
EMU_PER_PX = EMU // 96       # 9525 — our canvas is a 96dpi coordinate system

def _emu(px): return int(round(px * EMU_PER_PX))
def _px_from_emu(e): return int(round(e / EMU_PER_PX))

def _xml_esc(s):
    return (str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            .replace('"', '&quot;'))

def _obj_text(o):
    """Plain text of a text/artistic/button object (its HTML flattened to text)."""
    h = o.get('html', '') or ''
    # turn block/line breaks into newlines before stripping the rest of the tags
    h = re.sub(r'<\s*br\s*/?>', '\n', h, flags=re.I)
    h = re.sub(r'</\s*(p|div|li|h[1-6])\s*>', '\n', h, flags=re.I)
    return re.sub(r'[ \t]+\n', '\n', H.unescape(re.sub(r'<[^>]+>', '', h))).strip()

def _hex6(color, default='000000'):
    """An #rrggbb / rgb(...) colour as a bare 6-hex string for OOXML."""
    c = QColor(color) if color else None
    if c is not None and c.isValid():
        return '%02X%02X%02X' % (c.red(), c.green(), c.blue())
    return default

def _png_bytes(img):
    """A QImage as PNG bytes."""
    ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); img.save(buf, 'PNG')
    return bytes(ba)

# --- minimal shared OOXML parts (slide master / layout / theme) --------------
_PPTX_MASTER = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
    '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
    '<p:grpSpPr/></p:spTree></p:cSld>'
    '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
    'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
    '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>')
_PPTX_LAYOUT = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">'
    '<p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
    '<p:grpSpPr/></p:spTree></p:cSld><p:clrMapOvr><a:overrideClrMapping/></p:clrMapOvr></p:sldLayout>')
_PPTX_THEME = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Office Theme">'
    '<a:themeElements><a:clrScheme name="Office">'
    '<a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>'
    '<a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>'
    '<a:dk2><a:srgbClr val="44546A"/></a:dk2><a:lt2><a:srgbClr val="E7E6E6"/></a:lt2>'
    '<a:accent1><a:srgbClr val="4472C4"/></a:accent1><a:accent2><a:srgbClr val="ED7D31"/></a:accent2>'
    '<a:accent3><a:srgbClr val="A5A5A5"/></a:accent3><a:accent4><a:srgbClr val="FFC000"/></a:accent4>'
    '<a:accent5><a:srgbClr val="5B9BD5"/></a:accent5><a:accent6><a:srgbClr val="70AD47"/></a:accent6>'
    '<a:hlink><a:srgbClr val="0563C1"/></a:hlink><a:folHlink><a:srgbClr val="954F72"/></a:folHlink>'
    '</a:clrScheme><a:fontScheme name="Office">'
    '<a:majorFont><a:latin typeface="Calibri Light"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
    '<a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont>'
    '</a:fontScheme><a:fmtScheme name="Office">'
    '<a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
    '<a:lnStyleLst><a:ln w="6350"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
    '<a:ln w="12700"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
    '<a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
    '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle>'
    '<a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
    '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>'
    '</a:fmtScheme></a:themeElements></a:theme>')

def _pptx_txbox(shid, name, x, y, w, h, text, size_pt, hexcol):
    """A <p:sp> text box: positioned/sized in EMU, carrying plain text split into
    paragraphs, at an approximate font size (half-points) and colour."""
    runs = []
    for para in (text.split('\n') or ['']):
        if para.strip() == '':
            runs.append('<a:p/>')
        else:
            runs.append(
                '<a:p><a:r><a:rPr lang="en-US" dirty="0" sz="%d"><a:solidFill><a:srgbClr val="%s"/></a:solidFill></a:rPr>'
                '<a:t>%s</a:t></a:r></a:p>' % (max(100, int(size_pt * 100)), hexcol, _xml_esc(para)))
    body = ''.join(runs) or '<a:p/>'
    return (
        '<p:sp><p:nvSpPr><p:cNvPr id="%d" name="%s"/>'
        '<p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
        '<p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
        '<p:txBody><a:bodyPr wrap="square" rtlCol="0"><a:spAutoFit/></a:bodyPr><a:lstStyle/>%s</p:txBody></p:sp>'
        % (shid, _xml_esc(name), _emu(x), _emu(y), _emu(w), _emu(h), body))

def _pptx_pic(shid, name, rid, x, y, w, h):
    """A <p:pic> picture, referencing media by relationship id."""
    return (
        '<p:pic><p:nvPicPr><p:cNvPr id="%d" name="%s"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr>'
        '<p:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
        '<p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
        % (shid, _xml_esc(name), rid, _emu(x), _emu(y), _emu(w), _emu(h)))

def write_canva_pptx(site, path, raster_scale=1.5):
    """Write `site` as a valid minimal .pptx — one slide per page. Each slide gets a
    full-bleed raster of the page as its background picture, then every text / artistic
    / button object is overlaid as a real, editable PowerPoint text box so it stays
    editable in Canva. Pictures and shapes remain baked into the background raster (v1)."""
    import zipfile
    Wpx = site['width']
    def pageH(pg): return pg.get('height') or site['height']
    files = {}
    media = {}        # media filename -> bytes
    # per-slide presentation bookkeeping
    slide_rels = {}   # slide index -> list of (rId, type, target)
    n = len(site['pages'])

    for i, page in enumerate(site['pages'], start=1):
        Hpx = pageH(page)
        # 1) full-page raster background
        raster = render_page_image(site, page, width=max(1, int(Wpx * raster_scale)))
        mname = 'media/image%d.png' % i
        media[mname] = _png_bytes(raster)
        rels = [('rId1', 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout', '../slideLayouts/slideLayout1.xml'),
                ('rId2', 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/image', '../' + mname)]
        shapes = [_pptx_pic(10, 'Background', 'rId2', 0, 0, Wpx, Hpx)]
        shid = 11
        # 2) overlay each text object as an editable text box
        for o in page_objects(site, page):
            if o.get('hidden') or o.get('type') not in ('text', 'artistic', 'button'):
                continue
            txt = _obj_text(o)
            if not txt:
                continue
            shapes.append(_pptx_txbox(shid, 'Text %d' % shid, o['x'], o['y'],
                                      o.get('w', 100), o.get('h', 40), txt,
                                      o.get('size', 16), _hex6(o.get('color'))))
            shid += 1
        rels_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    + ''.join('<Relationship Id="%s" Type="%s" Target="%s"/>' % r for r in rels)
                    + '</Relationships>')
        slide_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                     '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                     'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
                     'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
                     '<p:cSld><p:spTree>'
                     '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
                     + ''.join(shapes) +
                     '</p:spTree></p:cSld><p:clrMapOvr><a:overrideClrMapping/></p:clrMapOvr></p:sld>')
        files['ppt/slides/slide%d.xml' % i] = slide_xml
        files['ppt/slides/_rels/slide%d.xml.rels' % i] = rels_xml
        slide_rels[i] = rels

    # presentation.xml — slide size from page 0, one sldId per slide
    sldW, sldH = _emu(Wpx), _emu(pageH(site['pages'][0]))
    sld_ids = ''.join('<p:sldId id="%d" r:id="rId%d"/>' % (255 + i, i) for i in range(1, n + 1))
    files['ppt/presentation.xml'] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId%d"/></p:sldMasterIdLst>'
        '<p:sldIdLst>%s</p:sldIdLst>'
        '<p:sldSz cx="%d" cy="%d"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>'
        % (n + 1, sld_ids, sldW, sldH))
    # presentation rels: one per slide + the slide master
    pres_rels = [('rId%d' % i, 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide',
                  'slides/slide%d.xml' % i) for i in range(1, n + 1)]
    pres_rels.append(('rId%d' % (n + 1), 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster',
                      'slideMasters/slideMaster1.xml'))
    pres_rels.append(('rId%d' % (n + 2), 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme',
                      'theme/theme1.xml'))
    files['ppt/_rels/presentation.xml.rels'] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + ''.join('<Relationship Id="%s" Type="%s" Target="%s"/>' % r for r in pres_rels)
        + '</Relationships>')

    # slide master (+rels → layout + theme) and the single blank layout (+rels → master)
    files['ppt/slideMasters/slideMaster1.xml'] = _PPTX_MASTER
    files['ppt/slideMasters/_rels/slideMaster1.xml.rels'] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
        '</Relationships>')
    files['ppt/slideLayouts/slideLayout1.xml'] = _PPTX_LAYOUT
    files['ppt/slideLayouts/_rels/slideLayout1.xml.rels'] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        '</Relationships>')
    files['ppt/theme/theme1.xml'] = _PPTX_THEME

    # package-level parts
    files['_rels/.rels'] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        '</Relationships>')
    slide_overrides = ''.join(
        '<Override PartName="/ppt/slides/slide%d.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>' % i
        for i in range(1, n + 1))
    files['[Content_Types].xml'] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
        + slide_overrides + '</Types>')

    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        # [Content_Types].xml first is conventional and keeps some readers happy
        z.writestr('[Content_Types].xml', files.pop('[Content_Types].xml'))
        for name, data in files.items():
            z.writestr(name, data)
        for name, data in media.items():
            z.writestr('ppt/' + name, data)
    return n

# --- PPTX import -------------------------------------------------------------
_NS = {
    'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'rel': 'http://schemas.openxmlformats.org/package/2006/relationships',
    'ct': 'http://schemas.openxmlformats.org/package/2006/content-types',
}

def read_canva_pptx(path):
    """Read a .pptx (ours, Canva's or PowerPoint's) into a new site dict. Builds pages
    in presentation sldIdLst order, mapping p:pic → picture objects (media embedded as a
    data-URI) and text-carrying p:sp → text frames. Returns a tpl_blank-based site."""
    import zipfile, xml.etree.ElementTree as ET
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        def xml(n):
            return ET.fromstring(z.read(n)) if n in names else None

        # slide size from presentation.xml (default A-ish if absent)
        pres = xml('ppt/presentation.xml')
        sldW_px = sldH_px = None
        if pres is not None:
            sz = pres.find('p:sldSz', _NS)
            if sz is not None:
                sldW_px = _px_from_emu(int(sz.get('cx', 0))) or None
                sldH_px = _px_from_emu(int(sz.get('cy', 0))) or None
        sldW_px = sldW_px or 960
        sldH_px = sldH_px or 540

        # slide order: resolve presentation rels r:id -> slide part
        pres_rels = xml('ppt/_rels/presentation.xml.rels')
        rid2target = {}
        if pres_rels is not None:
            for rel in pres_rels.findall('rel:Relationship', _NS):
                rid2target[rel.get('Id')] = rel.get('Target')
        slide_parts = []
        if pres is not None:
            lst = pres.find('p:sldIdLst', _NS)
            if lst is not None:
                for sid in lst.findall('p:sldId', _NS):
                    rid = sid.get('{%s}id' % _NS['r'])
                    tgt = rid2target.get(rid)
                    if tgt:
                        slide_parts.append('ppt/' + tgt.lstrip('/').replace('../', ''))
        if not slide_parts:   # fall back to any slideN.xml, numerically
            slide_parts = sorted((n for n in names if re.match(r'ppt/slides/slide\d+\.xml$', n)),
                                 key=lambda s: int(re.search(r'(\d+)', s).group(1)))

        site = tpl_blank(os.path.splitext(os.path.basename(path))[0], max(50, sldW_px), max(50, sldH_px))
        first = True
        for spart in slide_parts:
            tree = xml(spart)
            if tree is None:
                continue
            # this slide's rels (for r:embed -> media)
            base = spart.rsplit('/', 1)[-1]
            rels = xml('ppt/slides/_rels/%s.rels' % base)
            embed2media = {}
            if rels is not None:
                for rel in rels.findall('rel:Relationship', _NS):
                    if rel.get('Type', '').endswith('/image'):
                        tgt = rel.get('Target', '')
                        embed2media[rel.get('Id')] = 'ppt/' + re.sub(r'^\.\./', '', tgt.lstrip('/'))
            objs = []
            tree_el = tree.find('p:cSld/p:spTree', _NS)
            if tree_el is None:
                page = site['pages'][0] if first else add_page(site, 'Slide')
                first = False
                continue
            for sp in tree_el:
                tag = sp.tag.split('}')[-1]
                if tag == 'pic':
                    blip = sp.find('.//a:blip', _NS)
                    rid = blip.get('{%s}embed' % _NS['r']) if blip is not None else None
                    mpart = embed2media.get(rid)
                    if not mpart or mpart not in names:
                        continue
                    data = z.read(mpart)
                    ext = os.path.splitext(mpart)[1].lstrip('.').lower() or 'png'
                    mime = {'jpg': 'jpeg', 'jpeg': 'jpeg', 'gif': 'gif', 'svg': 'svg+xml'}.get(ext, 'png')
                    uri = 'data:image/%s;base64,%s' % (mime, base64.b64encode(data).decode())
                    off = sp.find('.//a:off', _NS); ext_el = sp.find('.//a:ext', _NS)
                    x = _px_from_emu(int(off.get('x', 0))) if off is not None else 0
                    y = _px_from_emu(int(off.get('y', 0))) if off is not None else 0
                    w = _px_from_emu(int(ext_el.get('cx', 0))) if ext_el is not None else sldW_px
                    h = _px_from_emu(int(ext_el.get('cy', 0))) if ext_el is not None else sldH_px
                    key = add_asset(site, uri)
                    site.setdefault('assetnames', {})[key] = os.path.basename(mpart)
                    objs.append(mk('picture', x, y, max(1, w), max(1, h), src=key, fit='stretch'))
                elif tag == 'sp':
                    txt = '\n'.join(''.join(t.text or '' for t in para.findall('.//a:t', _NS))
                                    for para in sp.findall('.//a:p', _NS)).strip('\n')
                    if not txt.strip():
                        continue
                    off = sp.find('.//a:off', _NS); ext_el = sp.find('.//a:ext', _NS)
                    x = _px_from_emu(int(off.get('x', 0))) if off is not None else 40
                    y = _px_from_emu(int(off.get('y', 0))) if off is not None else 40
                    w = _px_from_emu(int(ext_el.get('cx', 0))) if ext_el is not None else 320
                    h = _px_from_emu(int(ext_el.get('cy', 0))) if ext_el is not None else 60
                    sz_el = sp.find('.//a:rPr[@sz]', _NS)
                    size = int(round(int(sz_el.get('sz')) / 100.0)) if (sz_el is not None and sz_el.get('sz')) else 16
                    clr = sp.find('.//a:rPr/a:solidFill/a:srgbClr', _NS)
                    color = ('#' + clr.get('val')) if (clr is not None and clr.get('val')) else '#2b2b2b'
                    html = ''.join('<p>%s</p>' % esc(line) for line in txt.split('\n')) or '<p></p>'
                    objs.append(mk('text', x, y, max(1, w), max(1, h), html=html,
                                   size=max(6, size), color=color))
            page = site['pages'][0] if first else add_page(site, 'Slide')
            first = False
            page['height'] = max(50, sldH_px)
            page['objects'] = objs
        if first:   # no slides at all — leave the one blank page tpl_blank made
            pass
        return site

# ----------------------------------------------------------------------------
# Print imposition — arranging document pages N-per-sheet / as a folded booklet
# ----------------------------------------------------------------------------

# layout key -> (label, columns, rows). 'booklet' is special (2 pages per sheet side,
# reordered for saddle-stitch folding).
IMPOSITION = {
    '1up':     ('1-up (normal — one page per sheet)', 1, 1),
    '2up':     ('2-up (two pages per sheet)', 2, 1),
    '4up':     ('4-up (four pages per sheet)', 2, 2),
    'booklet': ('Booklet (saddle-stitch folding order)', 2, 1),
}

# PDF publishing profiles. Each entry: (label, bleed-default-mm, marks-default, img_cap_px, conformance).
#   bleed/marks are only *presets* for the 1-up dialog controls; 'force' profiles disable them so
#   press output always carries trim info.  img_cap caps the longest side of embedded pictures when set
#   (Web profile only, for a smaller RGB file).  conformance is a short string recorded in the PDF
#   metadata/keywords so a prepress operator can see which profile was chosen.
# IMPORTANT: 'x1a'/'x3' are *PDF/X-style* only. QPdfWriter cannot embed a real ICC output intent or do
#   true CMYK separation, so this does NOT produce a conformant PDF/X file — it forces bleed + crop marks
#   on and tags the metadata with the intended standard so the file can be handed to a RIP/preflight that
#   does the real conversion. We never claim actual PDF/X conformance.
PDF_PROFILES = {
    'web':   ('Web / screen (RGB, compressed)',        0,  False, 1600, ''),
    'print': ('Print (high quality)',                  0,  False, None, ''),
    'x1a':   ('PDF/X-1a-style (press-ready, CMYK intent)', 3, True,  None, 'PDF/X-1a:2001 (approx — CMYK intent, no embedded ICC)'),
    'x3':    ('PDF/X-3-style (press-ready)',           3,  True,  None, 'PDF/X-3:2002 (approx — no embedded ICC)'),
}

def booklet_order(n):
    """Saddle-stitch page order for `n` document pages. Pages are padded with blanks
    (None) up to a multiple of 4. Returns a flat list of page indices (0-based) or None,
    two per sheet side, in print order: outer-back, outer-front, inner-front, inner-back…
    e.g. 4 pages -> [3, 0, 1, 2]; 6 pages -> [5,0,1,4,3,2 ...] padded to 8."""
    total = ((n + 3) // 4) * 4
    pages = list(range(n)) + [None] * (total - n)
    seq = []
    lo, hi = 0, total - 1
    while lo < hi:
        seq.append(pages[hi]); seq.append(pages[lo])   # one sheet side (left, right) = last, first
        lo += 1; hi -= 1
        seq.append(pages[lo]); seq.append(pages[hi])   # the other side
        lo += 1; hi -= 1
    return seq

def imposition_sheets(n_pages, layout):
    """Given a page count and a layout key, return a list of 'sheets', each a list of
    page indices (0-based) or None (blank slot) laid left-to-right, top-to-bottom."""
    if layout == 'booklet':
        order = booklet_order(n_pages)
        return [order[i:i + 2] for i in range(0, len(order), 2)]
    _, cols, rows = IMPOSITION.get(layout, IMPOSITION['1up'])
    per = cols * rows
    slots = list(range(n_pages))
    sheets = []
    for i in range(0, max(1, len(slots)), per):
        grp = slots[i:i + per]
        grp += [None] * (per - len(grp))
        sheets.append(grp)
    return sheets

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
.obj-artistic{white-space:nowrap}
.obj-button{display:flex;flex-direction:column;justify-content:center}
.obj-picture img{width:100%;height:100%;display:block}
.obj-nav{display:flex;flex-wrap:wrap;gap:6px;align-items:center;align-content:center;z-index:50}
.obj-nav.v{flex-direction:column;flex-wrap:nowrap;align-items:stretch}
.obj-nav .nv{position:relative}
.obj-nav a{display:block;text-decoration:none;color:inherit;padding:8px var(--nvpad,14px);white-space:nowrap;text-align:center;line-height:1.2}
.obj-nav .sub{display:none;position:absolute;top:100%;left:0;min-width:100%;background:#fff;box-shadow:0 6px 18px rgba(0,0,0,.15);border-radius:6px;padding:4px;z-index:60}
.obj-nav .sub a{color:#222;text-align:left;border-radius:4px}
.obj-nav .sub a:hover{background:rgba(0,0,0,.06)}
.obj-nav .nv:hover .sub{display:block}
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
.obj-map{overflow:hidden;background:#e8eaed}
.obj-map iframe{display:block;width:100%;height:100%;border:0}
"""

def esc(s): return H.escape(str(s), quote=True)

def text_css(o):
    s = (f"font-family:{css_font(o.get('font', SANS))};font-size:{o.get('size', 16)}px;color:{o.get('color', '#222')};"
         f"text-align:{o.get('align', 'left')};font-weight:{700 if o.get('bold') else 400};"
         f"font-style:{'italic' if o.get('italic') else 'normal'};text-decoration:{'underline' if o.get('underline') else 'none'};"
         f"line-height:{o.get('lh', 1.4)};")
    # Character dialog: tracking / word spacing / small caps.
    if o.get('tracking'): s += f"letter-spacing:{o['tracking']}px;"
    if o.get('wordspacing'): s += f"word-spacing:{o['wordspacing']}px;"
    if o.get('smallcaps'): s += "font-variant:small-caps;"
    if o.get('type') == 'text' and int(o.get('cols', 1)) > 1:
        s += f"column-count:{int(o['cols'])};column-gap:{o.get('colgap', 16)}px;"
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
    if o.get('fillimg'):
        if o.get('fillmode') == 'tile':
            s += f"background-image:url({o['fillimg']});background-repeat:repeat;"
        else:
            s += f"background-image:url({o['fillimg']});background-size:cover;background-position:center;background-repeat:no-repeat;"
    elif o.get('grad'): s += f"background:{grad_css(o['grad'])};"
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
        tag, attrs = 'a', f' href="{esc(href)}"' + attrs
    inner = ''
    if t in ('text', 'artistic', 'button'):
        st += text_css(o) + box_css(o)
        if t == 'text': st += f"padding:{o.get('pad', 8)}px;--pg:{o.get('pgap', .6)};"
        inner = clean_html(o.get('html', ''), site, img)
        if o.get('dropcap') and t == 'text': inner = _dropcap_web(inner, o)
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
        if o.get('src'):
            # Pan/zoom inside the frame → object-position (pan) + a scale transform (zoom),
            # about the same origin so it matches the canvas. stretch ignores pan/zoom.
            z = max(0.1, float(o.get('img_zoom', 1.0))); px = float(o.get('pan_x', 0.0)); py = float(o.get('pan_y', 0.0))
            ist = f'object-fit:{fit};width:100%;height:100%;'
            if o.get('fit', 'cover') != 'stretch' and (z != 1.0 or px or py):
                X, Y = 50 + px * 50, 50 + py * 50
                ist += f'object-position:{X:g}% {Y:g}%;transform:scale({z:g});transform-origin:{X:g}% {Y:g}%;'
            # Feather the crop edges: two CSS mask gradients (H + V) fade the edges to transparent,
            # matching the canvas/PDF. Prefixed for WebKit. (Published only; falls back to a hard edge.)
            fe = float(o.get('crop_feather', 0) or 0)
            if fe > 0:
                g = (f"linear-gradient(to right,transparent,#000 {fe:g}px,#000 calc(100% - {fe:g}px),transparent),"
                     f"linear-gradient(to bottom,transparent,#000 {fe:g}px,#000 calc(100% - {fe:g}px),transparent)")
                st += f"-webkit-mask:{g};mask:{g};-webkit-mask-composite:source-in;mask-composite:intersect;"
            inner = f'<img src="{img(o["src"])}" alt="" style="{ist}">'
        else: st += 'background:#dde2e5;'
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
            sub = ''
            if kids:
                sub = '<div class="sub">' + ''.join(f'<a href="{esc(k["file"])}">{esc(k["title"])}</a>' for k in kids) + '</div>'
            # The item at the split boundary gets margin-left:auto, which in a flex row pushes it
            # and every following item to the right edge (the "pin first N items left" grouping).
            push = ' style="margin-left:auto"' if split and idx == split else ''
            parts.append(f'<div class="nv"{push}><a href="{esc(q["file"])}"{on}>{esc(nav_label(o, q))}</a>{sub}</div>')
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
                f'<div class="nav-links">' + ''.join(parts) + '</div>'
                f'<label class="nav-backdrop" for="{tog}" aria-hidden="true"></label></nav>')
    elif t == 'table':
        st += text_css(o) + f"--tb:{o.get('stroke')};--th:{o.get('head')};background:{o.get('fill') or '#fff'};"
        rows = ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in row) + '</tr>' for row in o.get('cells', []))
        inner = f'<table>{rows}</table>'
    elif t == 'form':
        st += text_css(o) + f"--na:{o.get('accent')};"
        fl = ''
        for i, fld in enumerate(o.get('fields', [])):
            big = any(k in fld.lower() for k in ('message', 'help', 'comment', 'enquiry', 'details'))
            nm = re.sub(r'[^a-z0-9]+', '_', fld.lower()).strip('_') or f'field{i}'
            ctl = f'<textarea name="{nm}"></textarea>' if big else f'<input name="{nm}" type="{"email" if "email" in fld.lower() else "text"}">'
            fl += f'<label>{esc(fld)}{ctl}</label>'
        return (f'<form class="obj obj-form" style="{st}" method="post" action="#" onsubmit="alert(\'Connect this form to a form handler on your web host.\');return false">'
                f'{fl}<button type="submit">{esc(o.get("submit", "Send"))}</button></form>')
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
    elif t == 'youtube':
        vid = re.sub(r'[^A-Za-z0-9_-]', '', o.get('video', ''))[:11]
        st += f"border-radius:{o.get('radius', 0):g}px;overflow:hidden;background:#000;"
        if vid:
            return (f'<div class="obj obj-youtube" style="{st}">'
                    f'<iframe src="https://www.youtube-nocookie.com/embed/{vid}" title="{esc(o.get("title") or "YouTube video")}" '
                    f'allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" '
                    f'allowfullscreen loading="lazy"></iframe></div>')
        return f'<div class="obj obj-youtube" style="{st}"></div>'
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
        return f'<div class="obj obj-newsfeed" style="{st}">{inner}</div>'
    return f'<{tag} class="obj obj-{t}" style="{st}"{attrs}>{inner}</{tag}>'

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
    # tidy: move each object's styling into the page's style block, keep the markup plain
    rules, n = [], [0]
    def lift(mm):
        n[0] += 1; rules.append(f'#o{n[0]}{{{mm.group(3)}}}')
        return f'<{mm.group(1)} id="o{n[0]}" class="{mm.group(2)}"'
    body = re.sub(r'<(div|a|nav|form) class="(obj [^"]*)" style="([^"]*)"', lift, body)
    body = re.sub(r'<a>(.*?)</a>', r'\1', body, flags=re.S)                      # links that lead nowhere
    body = re.sub(r'<span>(.*?)</span>', r'\1', body, flags=re.S)
    body = body.replace('<img src=', '<img loading="lazy" decoding="async" src=')
    # SEO head block (title + description/OG/Twitter/canonical/robots/JSON-LD).
    # seo_head preserves the old auto word-derived description as its fallback,
    # so an unconfigured site publishes the same meta description as before.
    seo_title, seo = seo_head(site, page, img)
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
            elif t == 'gallery':
                r += f'aspect-ratio:{o["w"]:g}/{o["h"]:g};'            # keep a box for the absolute-positioned slides
            elif t == 'youtube':
                r += 'aspect-ratio:16/9;'
            elif t in ('text', 'artistic', 'button') and not o.get('fill') and _lum(o.get('color', '#222')) > 0.62:
                # Light text that relied on a now-hidden backing shape for contrast —
                # give it its own dark chip so it stays legible.
                r += 'background:rgba(0,0,0,.55);padding:12px;border-radius:6px;'
            mob.append(f'#o{N}{{{r}}}')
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
               + '\n'.join(rules) + mobile_css)
        scale_js = (f'<script>(function(){{var W={site["width"]},MX=1.5,BRK={BRK},p=document.querySelector(".pf-page"),'
                    f'w=document.querySelector(".pf-wrap");function fit(){{var vw=w.clientWidth;'
                    f'if(vw<=BRK){{p.style.transform="";p.style.left="";w.style.height="";return}}'
                    f'var s=Math.min(vw/W,MX);p.style.transform="scale("+s+")";'
                    f'p.style.left=Math.max(0,(vw-W*s)/2)+"px";w.style.height=(p.offsetHeight*s)+"px"}}'
                    f'window.addEventListener("resize",fit);fit();}})();</script>')
        return (f'<!doctype html>\n<html lang="en-GB">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="{viewport}">\n'
                f'<meta name="color-scheme" content="light">\n'
                f'<title>{esc(seo_title)}</title>\n{seo}{feedlinks}<meta name="generator" content="{APP} {VERSION}">\n'
                f'{flink}<link rel="stylesheet" href="style.css">\n<style>\n{css}\n</style>\n</head>\n<body>\n'
                f'<div class="pf-wrap">\n<div class="pf-page">\n{body}\n</div>\n</div>\n{scale_js}\n</body>\n</html>\n')
    # --- Static publish (default, fixed width) ----------------------------
    css = (f'body{{background:{site.get("bg") or bg}{bgpic}}}\n.pf-page{{width:{site["width"]}px;height:{Hh}px;background:{bg}}}\n'
           + '\n'.join(rules))
    return (f'<!doctype html>\n<html lang="en-GB">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width={site["width"]}">\n'
            f'<meta name="color-scheme" content="light">\n'
            f'<title>{esc(seo_title)}</title>\n{seo}<meta name="generator" content="{APP} {VERSION}">\n'
            f'{flink}<link rel="stylesheet" href="style.css">\n<style>\n{css}\n</style>\n</head>\n<body>\n'
            f'<div class="pf-page">\n{body}\n</div>\n</body>\n</html>\n')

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
            sub = 'files'; name = 'files/' + re.sub(r'[^A-Za-z0-9._-]+', '-', orig or key)
        if name in imgs.values():
            stem, ext2 = os.path.splitext(name); name = f'{stem}-{key[:6]}{ext2}'
        os.makedirs(os.path.join(folder, sub), exist_ok=True)
        blob = base64.b64decode(src.split(',', 1)[1])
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
#: draws one as SVG — see ``wpp_metafile_svg``.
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
#: one and a Windows .exe cannot have one, which would leave the 698 PagePlus
#: templates in assets/pageplus-templates as an index of files nothing can
#: open. So assets/serif-reader/ holds the modules this app imports, the
#: installers copy it in beside this file, and the Windows build bundles it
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


#: The copy of what Serif installed *with itself*, which Jan's publications
#: only name. A Serif background, social icon or placeholder is linked, not
#: embedded: the document records ``Embedded="0"`` and an absolute Windows path
#: into ``C:\Program Files\Serif\...``, and no pixels. Those files came off
#: Jan's own install media and ship in assets/theme-assets, so the path
#: resolves here instead of being counted as a gap.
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
    a linked theme background draw on a machine that is not his. Called before
    the document is read, because the reader resolves the link while it reads.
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


def import_pageplus_file(path, root):
    """Read a PagePlus .ppp and return it as one of this app's print documents.

    PagePlus and WebPlus share the same SerifXML object model, so this reuses the
    WebPlus mapping helpers (_wpp_box/_wpp_text_html/_wpp_text_face) and reads
    embedded pictures straight out of the publication's SerifContainer."""
    wpp_reader(root)                                   # puts `serif` on sys.path
    themeassets = wpp_theme_assets()
    from serif import pageplus
    from serif.serifxml import SerifContainer
    doc = pageplus.read(path)
    if not doc.pages:
        raise RuntimeError(f'{os.path.basename(path)} holds no pages to open (it may be a saved-'
                           'designs or assets file rather than a publication).')
    W_pt = doc.page_size[0] or max((p.width for p in doc.pages), default=595.0)
    H_pt = doc.page_size[1] or max((p.height for p in doc.pages), default=842.0)
    site = base_site(doc.title or os.path.splitext(os.path.basename(path))[0],
                     width=max(50, round(W_pt * WPP_PX)), height=max(50, round(H_pt * WPP_PX)),
                     palette=[c for c in (doc.scheme_colours or []) if c][:18])
    site['pages'] = []
    site['assetnames'] = {}
    notes = dict(missing=0, unsupported=0, linked=0, themed=0, pages=len(doc.pages))
    assets = {}
    scheme = list(doc.scheme_colours or [])
    with SerifContainer.open(path) as container:
        def asset_for(part, name=None):
            if not part:
                return None
            if part in assets:
                return assets[part]
            assets[part] = None
            ext = os.path.splitext(part)[1].lower()
            if not container.has(part):
                notes['missing'] += 1
                return None
            data = container.binary(part)
            if ext == WPP_METAFILE:
                # Serif's own metafile: a display list rather than pixels, and
                # serif.metafile reads it from a path, so the embedded one goes
                # through a temporary file. A kilobyte or two, deleted either way.
                tmp, key = None, None
                try:
                    fd, tmp = tempfile.mkstemp(suffix=WPP_METAFILE)
                    with os.fdopen(fd, 'wb') as fh:
                        fh.write(data)
                    svg = wpp_metafile_svg(tmp, scheme)
                finally:
                    if tmp:
                        try: os.unlink(tmp)
                        except OSError: pass
                if svg is None:
                    notes['unsupported'] += 1
                else:
                    key = add_asset(site, 'data:image/svg+xml;base64,'
                                    + base64.b64encode(svg.encode()).decode())
                    site['assetnames'][key] = os.path.basename((name or part).replace('\\', '/'))
                assets[part] = key
                return key
            mime = MIME.get(ext.lstrip('.'), 'application/octet-stream')
            key = add_asset(site, f'data:{mime};base64,' + base64.b64encode(data).decode())
            site['assetnames'][key] = os.path.basename((name or part).replace('\\', '/'))
            assets[part] = key
            return key

        def theme_asset(filename):
            """A picture the publication only names, found in Serif's own
            install tree — the one case where a name recovers the pixels."""
            if not filename or themeassets is None:
                return None
            found = themeassets.find(filename)
            if found is None:
                return None
            if os.path.splitext(str(found))[1].lower() == WPP_METAFILE:
                svg = wpp_metafile_svg(found, scheme)
                if svg is None:
                    return None
                key = add_asset(site, 'data:image/svg+xml;base64,'
                                + base64.b64encode(svg.encode()).decode())
            else:
                try:
                    data = open(found, 'rb').read()
                except OSError:
                    return None
                ext = os.path.splitext(str(found))[1].lower().lstrip('.')
                key = add_asset(site, f'data:{MIME.get(ext, "application/octet-stream")};base64,'
                                + base64.b64encode(data).decode())
            site['assetnames'][key] = os.path.basename(str(found))
            notes['themed'] += 1
            return key

        def convert(obj, out):
            if obj.kind == 'group':
                for child in obj.children:
                    convert(child, out)
                return
            x, y, w, h, rot = _wpp_box(obj)
            common = dict(rot=rot, opacity=round(obj.fill_opacity, 3), hidden=bool(obj.hidden))
            stroke = dict(stroke=obj.stroke or '#333333',
                          strokeW=round((obj.stroke_width or 0) * WPP_PX, 2) if obj.stroke else 0)
            if obj.kind == 'text':
                kind = 'artistic' if obj.serif_class == 'ArtTextObject' else 'text'
                o = mk(kind, x, y, w, h, html=_wpp_text_html(obj), fill=obj.fill or '',
                       **_wpp_text_face(obj), **stroke, **common)
                if kind == 'text':
                    o['pad'] = 0
                out.append(o)
            elif obj.kind == 'image':
                key = asset_for(obj.image_part, obj.image_name)
                if key is None and obj.image_name and not obj.image_part:
                    # Referenced externally rather than stored in the .ppp. If
                    # it is one of Serif's own, the install tree ships with this
                    # app and the name is enough to get the pixels back.
                    key = theme_asset(obj.image_name)
                    if key is None:
                        notes['linked'] += 1
                out.append(mk('picture', x, y, w, h, src=key, fit='stretch', **stroke, **common))
            elif obj.kind in ('shape', 'ellipse', 'line'):
                if obj.kind == 'line' or (h <= 2 and obj.fill is None):
                    out.append(mk('line', x, y, w, max(1, h), stroke=obj.stroke or obj.fill or '#333333',
                                  strokeW=max(1, round((obj.stroke_width or 1) * WPP_PX)), **common))
                else:
                    out.append(mk('shape', x, y, w, h, shape='ellipse' if obj.kind == 'ellipse' else 'rect',
                                  fill=obj.fill or '', **stroke, **common))
            else:
                notes['unsupported'] += 1

        for i, page in enumerate(doc.pages):
            pg = add_page(site, f'Page {i + 1}')
            pg['height'] = max(50, round((page.height or H_pt) * WPP_PX))
            out = []
            for obj in page.objects:
                convert(obj, out)
            pg['objects'] = out
    site['_ppp_notes'] = notes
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
        lines += ['', f'{notes["themed"]} picture(s) were not in the publication at all — Serif '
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


def dock_tab_icon(name):
    """A small representative icon for each right-studio dock tab, so the tab bar can
    drop to ICON-ONLY when the full text labels no longer fit (see _setup_adaptive_tabs).
    Procedurally painted so it never depends on a theme icon being present. `name` is the
    dock objectName; returns a QIcon (empty for unknown names)."""
    pm = QPixmap(32, 32); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    col = QApplication.palette().color(QPalette.WindowText)
    acc = QApplication.palette().color(QPalette.Highlight)
    def pen(w=2.0, c=None): p.setPen(QPen(c or col, w)); p.setBrush(Qt.NoBrush)
    def fill(c): p.setPen(Qt.NoPen); p.setBrush(c)
    def rr(x, y, w, h, r=3): p.drawRoundedRect(QRectF(x, y, w, h), r, r)
    def txt(s, px=16, bold=True, serif=False):
        f = QFont('Georgia' if serif else 'Sans Serif'); f.setStyleHint(QFont.Serif if serif else QFont.SansSerif)
        f.setPixelSize(px); f.setBold(bold); p.setFont(f); p.setPen(col); p.drawText(pm.rect(), Qt.AlignCenter, s)
    if name == 'colour':                       # filled colour square
        fill(acc); rr(6, 6, 20, 20, 4)
    elif name == 'swatches':                   # a palette / row of swatches
        for i, c in enumerate(('#e05a5a', '#e0b84a', '#4a9de0', '#5ac07a')):
            fill(QColor(c)); rr(5 + (i % 2) * 12, 5 + (i // 2) * 12, 10, 10, 2)
    elif name == 'line':                        # diagonal line
        pen(2.6); p.drawLine(QPointF(6, 26), QPointF(26, 6))
    elif name == 'transparency':                # checkerboard
        fill(QColor('#bbbbbb'))
        for gx in range(4):
            for gy in range(4):
                if (gx + gy) % 2 == 0: p.drawRect(QRectF(5 + gx * 5.5, 5 + gy * 5.5, 5.5, 5.5))
        pen(1.2); rr(5, 5, 22, 22, 2)
    elif name == 'transform':                   # resize arrows (diagonal double-head)
        pen(2.2); p.drawLine(QPointF(8, 24), QPointF(24, 8))
        for a, b, c, d in ((8, 24, 8, 17), (8, 24, 15, 24), (24, 8, 24, 15), (24, 8, 17, 8)):
            p.drawLine(QPointF(a, b), QPointF(c, d))
    elif name == 'layers':                      # stacked layers (diamonds)
        for i, dy in enumerate((16, 11, 6)):
            fill(acc if i == 2 else col); p.setOpacity(1 - i * 0.18)
            p.drawPolygon(QPolygonF([QPointF(16, dy), QPointF(26, dy + 5), QPointF(16, dy + 10), QPointF(6, dy + 5)]))
        p.setOpacity(1.0)
    elif name == 'fonts':                       # stylised F
        txt('F', 20, serif=True)
    elif name == 'textstyles':                  # Aa
        txt('Aa', 14, serif=True)
    elif name == 'paragraph':                   # pilcrow
        txt('¶', 20, serif=True)
    elif name == 'align':                        # align bars (left-aligned ragged rows)
        pen(2.2)
        for y, w in ((8, 20), (14, 12), (20, 18), (26, 10)):
            p.drawLine(QPointF(6, y), QPointF(6 + w, y))
    elif name == 'schemes':                     # a row of swatches
        for i, c in enumerate(('#2b6cb0', '#38a169', '#dd6b20', '#d53f8c')):
            fill(QColor(c)); rr(4 + i * 6.5, 11, 5.5, 10, 1)
    elif name == 'preflighttab':                # checklist (ticks + lines)
        pen(2.0, QColor('#2e9e5b'))
        for y in (9, 17, 25):
            p.drawLine(QPointF(6, y), QPointF(9, y + 3)); p.drawLine(QPointF(9, y + 3), QPointF(13, y - 3))
        pen(2.0);
        for y in (9, 17, 25): p.drawLine(QPointF(17, y), QPointF(27, y))
    elif name in ('arrange', 'site'):           # stacked rectangles (arrange / pages)
        pen(2.0)
        rr(6, 7, 14, 10, 2); fill(acc); rr(12, 15, 14, 10, 2)
    else:
        p.end(); return QIcon()
    p.end(); return QIcon(pm)


class _AdaptiveTabWatcher(QObject):
    """Tiny event filter attached to a single QTabBar: on every Resize it re-runs the
    adaptive text/icon callback so the bar flips to icon-only (or back) as the panel is
    dragged narrower/wider. Kept separate from the main window's own eventFilter."""
    def __init__(self, tb, cb):
        super().__init__(tb); self._cb = cb
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Resize:
            try: self._cb()
            except Exception: pass
        return False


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
        if it.data(Qt.UserRole + 1) == 'clipart':
            # Register the clip-art motif as a real SVG asset now so the drag carries a
            # genuine asset key the page's dropEvent can place like any other asset.
            win = self.window()
            if hasattr(win, 'site'):
                key = add_asset(win.site, clipart_uri(key))
                name = next((n for _c, ms in CLIPART for k, n in ms if k == it.data(Qt.UserRole)), key)
                win.site.setdefault('assetnames', {})[key] = name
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
        self.setIconSize(QSize(cell - 10, cell - 10))
        # A category header (UserRole+2 == 'hdr') spans the full row so the groups read as
        # titled sections; thumbnails keep the uniform grid cell. With headers present we must
        # turn OFF uniformItemSizes (otherwise every item is forced to the first item's hint)
        # and drop the fixed gridSize so the full-width header forces the next thumbnail to wrap.
        has_hdr = any(self.item(i).data(Qt.UserRole + 2) == 'hdr' for i in range(self.count()))
        self.setUniformItemSizes(not has_hdr)
        self.setGridSize(QSize() if has_hdr else QSize(cell, cell))
        for i in range(self.count()):
            it = self.item(i)
            if it.data(Qt.UserRole + 2) == 'hdr':
                it.setSizeHint(QSize(max(40, vw - 6), 24))
            else:
                it.setSizeHint(QSize(cell - 4, cell - 4))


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
    ('gallery', 'Photo Gallery', ['view-presentation', 'folder-pictures', 'view-preview'], '▤', 'Drag to place a photo gallery, then choose the photos it shows in turn.'),
    ('rect', 'Rectangle', ['draw-rectangle'], '□', 'Drag to draw a rectangle. Hold Shift for a square.'),
    ('ellipse', 'Ellipse', ['draw-ellipse'], '○', 'Drag to draw an ellipse. Hold Shift for a circle.'),
    ('line', 'Line', ['draw-line'], '╱', 'Drag to draw a straight line.'),
    (None,),
    ('nav', 'Navigation Bar', ['application-menu', 'view-list-details'], '☰', 'Drag to place a navigation bar. It lists the pages in your site automatically.'),
    ('button', 'Button', ['insert-button', 'dialog-ok'], '⬭', 'Drag to place a button, then give it a hyperlink.'),
    ('form', 'Form', ['view-form', 'document-edit'], '✎', 'Drag to place a contact form.'),
    ('search', 'Search Box', ['system-search', 'edit-find'], '⌕', 'Drag to place a search box — visitors type a term and it searches your site via Google, Bing or DuckDuckGo.'),
    ('share', 'Share Buttons', ['document-share', 'emblem-shared-symbolic', 'mail-forward'], '⇪', 'Drag to place a row of buttons that let visitors share the page on social media.'),
    ('html', 'HTML Code', ['text-html', 'code-context'], '</>', 'Drag to place an HTML fragment.'),
    ('youtube', 'YouTube Video', ['youtube', 'applications-multimedia', 'media-playback-start'], '▶', 'Drag to place a YouTube video that plays embedded in the page. Paste its link.'),
    ('map', 'Google Map', ['map', 'applications-geography', 'mark-location', 'find-location'], '📍', 'Drag to place an interactive Google Map, then type an address — no API key needed. Shows a pin where you are based.'),
    ('newsfeed', 'News Feed', ['application-rss+xml', 'view-list-details', 'rss'], '📰', 'Drag to place a scrolling News feed. It lists the sub-pages of the page it sits on automatically — every news story, newest first, each a card linking to its page.'),
]

# Web-only object tools, hidden in this print build (kept in the engine so files
# that already contain them still open — just not offered as something to add).
WEB_TOOLS = frozenset({'nav', 'button', 'form', 'search', 'share', 'html',
                       'youtube', 'map', 'newsfeed', 'gallery'})

# Preset paragraph/character text styles (Format ▸ Text Styles) — applied to a text frame.
TEXT_STYLE_PRESETS = {
    'Title':     dict(font='Noto Sans', size=36, bold=True,  italic=False, color='#1f2a30'),
    'Heading 1': dict(size=26, bold=True,  italic=False),
    'Heading 2': dict(size=20, bold=True,  italic=False),
    'Heading 3': dict(size=16, bold=True,  italic=False),
    'Body':      dict(size=14, bold=False, italic=False, color='#2b2b2b'),
    'Caption':   dict(size=11, bold=False, italic=True,  color='#5d6a71'),
}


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


def smart_snap(mr, cands, thresh, do_equal=True):
    """Dynamic-alignment maths for the smart guides (Illustrator/PagePlus style).
    Pure function so it can be unit-tested without a GUI.

    mr    : the moving object's rect as (x, y, w, h).
    cands : list of candidate rects (x, y, w, h) — every OTHER visible object plus
            synthetic rects for the page box / margin box (so their edges & centres
            are candidates too).
    thresh: snap distance in SCENE units (caller scales screen px by the zoom).
    do_equal: also look for equal-gap spacing between two neighbours.

    Returns (ddx, ddy, guides) where ddx/ddy are the extra offset to add to the
    moving rect to land it exactly on alignment, and guides is a list of tuples:
      ('v', x, y0, y1) vertical line  or  ('h', y, x0, x1) horizontal line,
      ('gap', ...) markers for equal spacing.
    All geometry is axis-independent: x and y are snapped separately."""
    mx, my, mw, mh = mr
    # key coordinates of the mover: (edge value, kind) — left/centre/right, top/mid/bot
    mxs = [(mx, 'l'), (mx + mw / 2, 'c'), (mx + mw, 'r')]
    mys = [(my, 't'), (my + mh / 2, 'm'), (my + mh, 'b')]
    bestx = besty = None            # (penalty, snapped_mover_edge, target_value, span_lo, span_hi)
    for c in cands:
        cx, cy, cw, ch = c
        cxs = [cx, cx + cw / 2, cx + cw]
        cys = [cy, cy + ch / 2, cy + ch]
        for mval, _ in mxs:
            for tv in cxs:
                d = abs(mval - tv)
                if d <= thresh and (bestx is None or d < bestx[0]):
                    lo, hi = min(cy, my), max(cy + ch, my + mh)
                    bestx = (d, mval, tv, lo, hi)
        for mval, _ in mys:
            for tv in cys:
                d = abs(mval - tv)
                if d <= thresh and (besty is None or d < besty[0]):
                    lo, hi = min(cx, mx), max(cx + cw, mx + mw)
                    besty = (d, mval, tv, lo, hi)
    ddx = ddy = 0.0
    guides = []
    if bestx is not None:
        ddx = bestx[2] - bestx[1]
        gx = bestx[2]
        guides.append(('v', gx, bestx[3], bestx[4]))
    if besty is not None:
        ddy = besty[2] - besty[1]
        gy = besty[2]
        guides.append(('h', gy, besty[3], besty[4]))
    # -- equal-spacing: if the mover sits horizontally between two others with a near
    # -- equal gap, nudge it to balance the two gaps. Vertical centres must roughly line
    # -- up so it reads as a row (ditto a column for the vertical case). Only runs when x
    # -- (resp. y) was not already locked by an edge/centre snap, to avoid fighting it.
    if do_equal:
        if bestx is None:
            eq = _equal_gap(mx, mw, my, mh, cands, thresh, axis='x')
            if eq is not None:
                ddx, g = eq; guides.extend(g)
        if besty is None:
            eq = _equal_gap(my, mh, mx, mw, cands, thresh, axis='y')
            if eq is not None:
                ddy, g = eq; guides.extend(g)
    return ddx, ddy, guides


def _equal_gap(pos, size, opos, osize, cands, thresh, axis):
    """Find a left/right (or top/bottom) neighbour pair that brackets the mover on the
    given axis and whose gaps to the mover can be equalised within threshold. Returns
    (delta, guide-markers) or None. Neighbours must overlap the mover on the cross axis
    so the result reads as a genuine row/column."""
    lo = pos; hi = pos + size
    def span(c):   # (start, end) on the working axis, (ostart, oend) on the cross axis
        if axis == 'x': return c[0], c[0] + c[2], c[1], c[1] + c[3]
        return c[1], c[1] + c[3], c[0], c[0] + c[2]
    left = [c for c in cands if span(c)[1] <= lo + thresh]      # fully to the low side
    right = [c for c in cands if span(c)[0] >= hi - thresh]     # fully to the high side
    def crosses(c):
        _, _, cs, ce = span(c)
        return cs < opos + osize and ce > opos
    left = [c for c in left if crosses(c)]; right = [c for c in right if crosses(c)]
    if not left or not right: return None
    L = max(left, key=lambda c: span(c)[1]); R = min(right, key=lambda c: span(c)[0])
    Le = span(L)[1]; Rs = span(R)[0]
    centre = (Le + Rs) / 2 - size / 2          # mover pos that balances the two gaps
    d = centre - pos
    if abs(d) > thresh: return None
    gap = (Rs - Le - size) / 2
    if gap < 1: return None
    newlo = pos + d; newhi = newlo + size
    if axis == 'x':
        y = opos + osize / 2
        g = [('gap', 'h', Le, newlo, y), ('gap', 'h', newhi, Rs, y)]
    else:
        x = opos + osize / 2
        g = [('gap', 'v', Le, newlo, x), ('gap', 'v', newhi, Rs, x)]
    return d, g


# ----------------------------------------------------------------------------
# Ruler units & interactive guides (pure helpers — unit-testable, no GUI)
# ----------------------------------------------------------------------------
# Document unit choices. Canvas geometry is always stored in scene px @96dpi;
# these only change how the rulers label ticks and how readouts are formatted.
UNITS = ('px', 'cm', 'mm', 'in', 'pt')
# Scene px per one of each unit, assuming 96 px = 1 inch.
_PER_UNIT = {'px': 1.0, 'in': 96.0, 'cm': 96.0 / 2.54, 'mm': 96.0 / 25.4, 'pt': 96.0 / 72.0}

def px_to_unit(px, unit):
    """Convert a scene-px measurement into the chosen document unit."""
    return px / _PER_UNIT.get(unit, 1.0)

def unit_to_px(val, unit):
    """Convert a value in the chosen unit back to scene px."""
    return val * _PER_UNIT.get(unit, 1.0)

def fmt_unit(px, unit):
    """Format a scene-px value as a short labelled string in the chosen unit."""
    v = px_to_unit(px, unit)
    return f'{v:.0f}' if unit in ('px', 'pt') else f'{v:.2f}'

def ruler_major_px(unit, zoom):
    """Pick the tick spacing for a ruler in SCENE px, so labels stay ~>=70 screen px
    apart and fall on tidy round numbers in the chosen unit. Returns (major_px,
    minor_px, label-decimals)."""
    if unit == 'px':
        major = next((m for m in (10, 20, 50, 100, 200, 500, 1000, 2000) if m * zoom >= 70), 2000)
        return major, major / (10 if major * zoom >= 100 else 5), 0
    per = _PER_UNIT[unit]
    # candidate step sizes expressed in the unit (nice 1/2/5 decades)
    if unit == 'in':
        steps = (0.25, 0.5, 1, 2, 5, 10, 20)
    elif unit == 'pt':
        steps = (10, 20, 50, 100, 200, 500, 1000)
    else:  # cm / mm
        steps = (0.5, 1, 2, 5, 10, 20, 50, 100, 200) if unit == 'cm' else (5, 10, 20, 50, 100, 200, 500)
    step = next((s for s in steps if s * per * zoom >= 70), steps[-1])
    major = step * per
    minor = major / (4 if unit == 'in' and step in (0.25, 0.5, 1, 2) else 5)
    dec = 0 if (unit == 'pt' or step >= 1) else (2 if step < 0.5 else 1)
    return major, minor, dec

def guide_hit_test(guides, sp_x, sp_y, tol):
    """Which ruler guide (if any) is under a scene point, within tolerance (scene px).
    Returns ('v', index) / ('h', index) for the nearest grabbed guide, else None.
    Vertical guides are matched on x, horizontal on y; the closest wins."""
    best = None; bestd = tol
    for i, gx in enumerate(guides.get('v', [])):
        d = abs(sp_x - gx)
        if d <= bestd: best, bestd = ('v', i), d
    for i, gy in enumerate(guides.get('h', [])):
        d = abs(sp_y - gy)
        if d <= bestd: best, bestd = ('h', i), d
    return best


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
        self._ruler_pull = None     # ('v'|'h', scene-coord) while pulling a new guide off a ruler
        self._smart = []            # transient smart-guide lines for the current drag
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
        if self.win.booklet:
            return                                  # spreads draw themselves as scene items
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
        # Non-printing margin guide (DTP): a faint dashed rectangle inset from the page
        # edge. On-screen only — the PDF export uses a separate paint path, so it never prints.
        if not win.booklet and not win.cur_master():
            inset = win.site.get('margin_mm', 12.7) / 25.4 * 96
            pr = self.page_rect()
            if 0 < inset * 2 < pr.width() and inset * 2 < pr.height():
                gp = QPen(QColor(90, 130, 200, 130), 0, Qt.DashLine); gp.setCosmetic(True)
                p.setPen(gp); p.setBrush(Qt.NoBrush)
                p.drawRect(QRectF(inset, inset, pr.width() - 2 * inset, pr.height() - 2 * inset))
        # Column/row guides (non-printing): drawn across the page.
        g = win.site.get('guides')
        if g and getattr(win, 'show_guides', True) and not win.booklet and not win.cur_master():
            pr = self.page_rect(); gp = QPen(QColor(0, 150, 190, 150), 0); gp.setCosmetic(True); p.setPen(gp)
            for gx in g.get('v', []): p.drawLine(QPointF(gx, 0), QPointF(gx, pr.height()))
            for gy in g.get('h', []): p.drawLine(QPointF(0, gy), QPointF(pr.width(), gy))
        # Live preview while pulling a new guide off a ruler, or dragging an existing one.
        if self._ruler_pull is not None:
            ax, c = self._ruler_pull; pr = self.page_rect()
            pp = QPen(QColor(0, 150, 190, 200), 0, Qt.DashLine); pp.setCosmetic(True); p.setPen(pp)
            if ax == 'v': p.drawLine(QPointF(c, rect.top()), QPointF(c, rect.bottom()))
            else: p.drawLine(QPointF(rect.left(), c), QPointF(rect.right(), c))
        # Baseline grid (non-printing): faint horizontal lines at the publication's baseline
        # pitch, as a typesetting aid. Editor overlay only (drawForeground) — never exported/printed.
        bl = win.site.get('baseline', 0)
        if bl and getattr(win, 'show_baseline', False) and not win.booklet and not win.cur_master():
            pr = self.page_rect()
            bp = QPen(QColor(120, 160, 210, 70), 0); bp.setCosmetic(True); p.setPen(bp)
            y = float(bl)
            while y < pr.height():
                p.drawLine(QPointF(0, y), QPointF(pr.width(), y)); y += bl
        # Dynamic alignment (smart) guides: transient magenta lines drawn only while an
        # object is being dragged/resized onto alignment. Editor overlay only — never saved,
        # exported or printed (this is drawForeground, not paint_obj).
        if self._smart:
            sg = QPen(QColor('#e5308a'), 0); sg.setCosmetic(True); p.setPen(sg); p.setBrush(Qt.NoBrush)
            t = 3 / self.zoom
            for g in self._smart:
                if g[0] == 'v':
                    _, gx, y0, y1 = g; p.drawLine(QPointF(gx, y0), QPointF(gx, y1))
                elif g[0] == 'h':
                    _, gy, x0, x1 = g; p.drawLine(QPointF(x0, gy), QPointF(x1, gy))
                elif g[0] == 'gap':      # equal-spacing marker: a short bracket across the gap
                    _, ori, a0, a1, cross = g
                    if ori == 'h':
                        p.drawLine(QPointF(a0, cross), QPointF(a1, cross))
                        for xx in (a0, a1): p.drawLine(QPointF(xx, cross - t), QPointF(xx, cross + t))
                    else:
                        p.drawLine(QPointF(cross, a0), QPointF(cross, a1))
                        for yy in (a0, a1): p.drawLine(QPointF(cross - t, yy), QPointF(cross + t, yy))
        # Grab grip at the page bottom edge: a short centred bar the user can drag to make
        # the page taller or shorter. Only on a normal page (not while editing a master).
        if not win.editor and not win.cur_master():
            pr = self.page_rect(); gw = 54 / self.zoom; th = 4 / self.zoom
            grip = QRectF(pr.width() / 2 - gw / 2, pr.height() - th / 2, gw, th)
            gc = QColor(hi); gc.setAlpha(150); p.setPen(Qt.NoPen); p.setBrush(gc)
            p.drawRoundedRect(grip, th / 2, th / 2)
        # Interactive crop handles (Square Crop tool): hollow square grips on the current
        # crop outline of the selected picture.
        if win.tool == 'cropsq' and len(sel) == 1 and sel[0].o.get('type') == 'picture' and not sel[0].o.get('locked'):
            it = sel[0]; o = it.o; c = o.get('crop') or {}
            x0 = o['w'] * c.get('l', 0.0); y0 = o['h'] * c.get('t', 0.0)
            x1 = o['w'] * (1 - c.get('r', 0.0)); y1 = o['h'] * (1 - c.get('b', 0.0))
            outline = it.mapToScene(QRectF(x0, y0, x1 - x0, y1 - y0))
            pn = QPen(QColor('#ff8c1a'), 1.6); pn.setCosmetic(True); p.setPen(pn); p.setBrush(Qt.NoBrush)
            p.drawPolygon(outline)
            s = 5 / self.zoom
            for pt in self.crop_handle_points(it).values():
                p.setBrush(QColor('#fff8f0')); p.drawRect(QRectF(pt.x() - s, pt.y() - s, 2 * s, 2 * s))
        # Fill / Transparency tool path: a line with round start/end handles.
        if win.tool in ('fill', 'transp') and len(sel) == 1 and not sel[0].o.get('locked'):
            it = sel[0]; o = it.o; key = 'grad' if win.tool == 'fill' else 'agrad'
            g = o.get(key)
            if g and all(k in g for k in ('x0', 'y0', 'x1', 'y1')):
                a = it.mapToScene(QPointF(g['x0'] * o['w'], g['y0'] * o['h']))
                b = it.mapToScene(QPointF(g['x1'] * o['w'], g['y1'] * o['h']))
                pn = QPen(QColor('#1a9cff'), 1.6); pn.setCosmetic(True); p.setPen(pn)
                p.drawLine(a, b)
                s = 5 / self.zoom
                ca = QColor(g.get('c1', '#ffffff')) if key == 'grad' else QColor('#ffffff')
                cb = QColor(g.get('c2', '#000000')) if key == 'grad' else QColor('#1a9cff')
                p.setBrush(ca); p.drawEllipse(a, s, s); p.setBrush(cb); p.drawEllipse(b, s, s)

    # -- hit testing
    def handle_at(self, vpos):
        sel = self.win.sel_items()
        if len(sel) != 1 or sel[0].o.get('locked'): return None
        for k, pt in self.handle_points(sel[0]).items():
            v = self.mapFromScene(pt)
            if abs(v.x() - vpos.x()) <= 6 and abs(v.y() - vpos.y()) <= 6: return k
        return None

    def crop_handle_points(self, it):
        """Scene points of the 8 crop handles for a picture, placed on the CURRENT
        (cropped) frame outline so you grab the visible edges."""
        o = it.o; c = o.get('crop') or {}
        x0 = o['w'] * c.get('l', 0.0); y0 = o['h'] * c.get('t', 0.0)
        x1 = o['w'] * (1 - c.get('r', 0.0)); y1 = o['h'] * (1 - c.get('b', 0.0))
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        pts = {'nw': (x0, y0), 'n': (mx, y0), 'ne': (x1, y0), 'e': (x1, my),
               'se': (x1, y1), 's': (mx, y1), 'sw': (x0, y1), 'w': (x0, my)}
        return {k: it.mapToScene(QPointF(px, py)) for k, (px, py) in pts.items()}

    def crop_handle_at(self, vpos, it):
        for k, pt in self.crop_handle_points(it).items():
            v = self.mapFromScene(pt)
            if abs(v.x() - vpos.x()) <= 7 and abs(v.y() - vpos.y()) <= 7: return k
        return None

    def obj_at(self, vpos, include_master=True):
        for it in self.items(vpos):
            if isinstance(it, ObjItem):
                return it
        return None

    def guides_shown(self):
        """Guides are only interactive when they're drawn (same gate as drawForeground)."""
        win = self.win
        return bool(getattr(win, 'show_guides', True)) and not win.booklet and not win.cur_master()

    def guide_at(self, vpos):
        """Which ruler guide (if any) is under a viewport point, within ~5 screen px.
        Returns ('v'|'h', index) or None. Delegates the maths to guide_hit_test."""
        if not self.guides_shown(): return None
        g = self.win.site.get('guides')
        if not g: return None
        sp = self.mapToScene(vpos)
        return guide_hit_test(g, sp.x(), sp.y(), 5 / self.zoom)

    def on_page_bottom(self, vpos):
        """True when the viewport point is on the page's bottom edge — the grab zone for
        dragging the page taller/shorter. Only on a normal page with the Pointer tool."""
        if self.win.editor or self.win.tool != 'pointer': return False
        pr = self.page_rect()
        bl = self.mapFromScene(QPointF(0, pr.height())); br = self.mapFromScene(QPointF(pr.width(), pr.height()))
        return abs(vpos.y() - bl.y()) <= 6 and (bl.x() - 12) <= vpos.x() <= (br.x() + 12)

    def snap(self, v):
        return round(v / 10) * 10 if self.win.snap_grid else round(v)

    def smart_candidates(self, moving_ids):
        """Rects of every other non-hidden object on the page, plus synthetic page &
        margin boxes, as alignment candidates for the smart guides. Only unrotated
        objects contribute (and only axis-aligned movers snap) — rotated geometry has
        no meaningful axis-aligned edges."""
        cands = []
        for it in self.win.layer_items():
            o = it.o
            if o['id'] in moving_ids or o.get('hidden') or o.get('rot', 0): continue
            cands.append((o['x'], o['y'], o['w'], o['h']))
        pr = self.page_rect()
        cands.append((0, 0, pr.width(), pr.height()))               # page box: edges + centre lines
        if not self.win.cur_master():
            inset = self.win.site.get('margin_mm', 12.7) / 25.4 * 96
            if 0 < inset * 2 < pr.width() and inset * 2 < pr.height():
                cands.append((inset, inset, pr.width() - 2 * inset, pr.height() - 2 * inset))
        return cands

    def apply_smart(self, mx, my, mw, mh, moving_ids):
        """Run the smart-guide snap for a mover rect, stash the guide lines for
        drawForeground, and return the snapped (x, y). Falls back to identity when the
        feature is off or the mover is rotated."""
        self._smart = []
        if not getattr(self.win, 'smart_guides', True):
            return mx, my
        thresh = 6 / self.zoom                     # ~6 screen px regardless of zoom
        ddx, ddy, guides = smart_snap((mx, my, mw, mh), self.smart_candidates(moving_ids), thresh)
        self._smart = guides
        return mx + ddx, my + ddy

    def snap_resize_edges(self, x, y, w, h, k, oid):
        """Snap the edges that a resize handle moves ('n'/'s'/'e'/'w' in k) to the
        nearest candidate x/y coordinate, holding the opposite edge fixed. Lights up a
        guide for each snapped edge. Returns the adjusted (x, y, w, h)."""
        thresh = 6 / self.zoom
        cands = self.smart_candidates([oid])
        xs, ys = set(), set()
        for cx, cy, cw, ch in cands:
            xs.update((cx, cx + cw / 2, cx + cw)); ys.update((cy, cy + ch / 2, cy + ch))
        def near(v, pool):
            best = None
            for t in pool:
                dd = abs(v - t)
                if dd <= thresh and (best is None or dd < abs(v - best)): best = t
            return best
        if 'e' in k:
            t = near(x + w, xs)
            if t is not None: w = t - x; self._smart.append(('v', t, y, y + h))
        if 'w' in k:
            t = near(x, xs)
            if t is not None: w += (x - t); x = t; self._smart.append(('v', t, y, y + h))
        if 's' in k:
            t = near(y + h, ys)
            if t is not None: h = t - y; self._smart.append(('h', t, x, x + w))
        if 'n' in k:
            t = near(y, ys)
            if t is not None: h += (y - t); y = t; self._smart.append(('h', t, x, x + w))
        return x, y, w, h

    # -- mouse
    def mouseDoubleClickEvent(self, e):
        win = self.win
        if win.booklet:
            sp = self.mapToScene(e.position().toPoint())
            for idx, r in win._booklet_rects:
                if r.contains(sp):
                    win.edit_page_from_booklet(idx); e.accept(); return
            return
        return super().mouseDoubleClickEvent(e)

    def mousePressEvent(self, e):
        win = self.win; vpos = e.position().toPoint(); sp = self.mapToScene(vpos)
        if win.booklet:
            win.hint('Booklet view — double-click a page to edit it, or turn off Booklet View to edit.')
            return                                  # overview only; no object editing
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
        if win.tool in ('cropsq',):
            # Interactive on-canvas crop (Square / Irregular-free with Shift). Grab a crop
            # handle on the selected picture, else select the picture under the cursor.
            it = self.obj_at(vpos)
            cur = win.sel_items()
            if cur and cur[0].o.get('type') == 'picture':
                hk = self.crop_handle_at(vpos, cur[0])
                if hk:
                    self.drag = dict(mode='cropsq', item=cur[0], dir=hk, start=dict(cur[0].o),
                                     crop=dict(cur[0].o.get('crop') or {}), pt=sp,
                                     snap=win.snapshot(), moved=False,
                                     free=bool(e.modifiers() & Qt.ShiftModifier)); return
            if it and it.o['type'] == 'picture' and not it.o.get('locked'):
                win.select([it.o['id']]); self.viewport().update()
                win.hint('Drag the square handles on the picture edges/corners to crop it (non-destructive). Hold Shift while dragging a corner for a free (irregular) crop.')
            else:
                win.hint('Click a picture, then drag its crop handles.')
            return
        if win.tool == 'cropshape':
            win.crop_to_shape(); return
        if win.tool in ('fill', 'transp'):
            it = self.obj_at(vpos)
            if it and not it.master and not it.o.get('locked'):
                win.select([it.o['id']])
                key = 'grad' if win.tool == 'fill' else 'agrad'
                self.drag = dict(mode='gradpath', item=it, key=key, pt=sp,
                                 snap=win.snapshot(), moved=False)
            else:
                win.hint('Click an object, then drag to set its '
                         + ('gradient fill path.' if win.tool == 'fill' else 'transparency path.'))
            return
        hk = self.handle_at(vpos)
        if hk and win.tool == 'pointer':
            it = win.sel_items()[0]
            self.drag = dict(mode='rot' if hk == 'rot' else 'resize', dir=hk, item=it, start=dict(it.o), pt=sp, snap=win.snapshot(), moved=False)
            return
        if win.tool == 'pointer' and self.on_page_bottom(vpos):
            self.drag = dict(mode='pageh', pt=sp, start_h=win.page_h(), snap=win.snapshot(), moved=False)
            return
        # Grab an existing ruler guide (takes precedence over marquee/empty-space; a
        # guide drag never creates or selects objects). Only when the guide is actually
        # drawn and nothing is being resized/rotated.
        if win.tool == 'pointer':
            gh = self.guide_at(vpos)
            if gh is not None:
                ax, idx = gh
                self.drag = dict(mode='guide', axis=ax, idx=idx, snap=win.snapshot(), moved=False)
                self._ruler_pull = (ax, win.site['guides'][ax][idx]); self.viewport().update()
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
            if not hk and win.tool == 'pointer':
                gh = self.guide_at(vpos)
                if gh is not None:                       # hovering a guide → move cursor
                    self.viewport().setCursor(Qt.SplitHCursor if gh[0] == 'v' else Qt.SplitVCursor)
                    win.hint('Drag to move this guide, or drag it off the page (or double-click) to remove it.')
                    return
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
        if d['mode'] == 'guide':
            if not d['moved']: win.push_undo(d['snap']); d['moved'] = True
            c = self.snap(sp.x() if d['axis'] == 'v' else sp.y())   # respect grid snap
            win.move_guide(d['axis'], d['idx'], c)
            self._ruler_pull = (d['axis'], c)
            win.set_pos_label(sp); self.viewport().update(); return
        dx, dy = sp.x() - d['pt'].x(), sp.y() - d['pt'].y()
        if d['mode'] == 'move':
            if not d['moved'] and abs(dx) + abs(dy) < 2 / self.zoom: return
            if not d['moved']: win.push_undo(d['snap']); d['moved'] = True
            if e.modifiers() & Qt.ShiftModifier:
                if abs(dx) > abs(dy): dy = 0
                else: dx = 0
            # grid snap first (rounds the raw move), then smart guides take precedence by
            # adjusting the whole selection's bounding box onto any nearby alignment.
            pts = [(it, self.snap(x0 + dx), self.snap(y0 + dy)) for it, x0, y0 in d['starts']]
            self._smart = []
            if not (e.modifiers() & Qt.AltModifier):   # hold Alt to suppress smart snapping
                bx = min(nx for _, nx, _ in pts); by = min(ny for _, _, ny in pts)
                bw = max(nx + it.o['w'] for it, nx, _ in pts) - bx
                bh = max(ny + it.o['h'] for it, _, ny in pts) - by
                mids = [it.o['id'] for it, _, _ in pts]
                sx, sy = self.apply_smart(bx, by, bw, bh, mids)
                adx, ady = sx - bx, sy - by
                pts = [(it, nx + adx, ny + ady) for it, nx, ny in pts]
            for it, nx, ny in pts:
                it.o['x'], it.o['y'] = nx, ny; it.sync()
            win.live_update(); self.viewport().update()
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
            x, y, w, h = self.snap(x), self.snap(y), max(minv, self.snap(w) or minv), max(minv, self.snap(h) or minv)
            # smart guides on the edges being dragged (unrotated, un-aspect-locked only)
            self._smart = []
            if getattr(win, 'smart_guides', True) and not s0.get('rot', 0) and not (keep and len(k) == 2) and not (e.modifiers() & Qt.AltModifier):
                x, y, w, h = self.snap_resize_edges(x, y, w, h, k, o['id'])
            o['x'], o['y'], o['w'], o['h'] = x, y, max(minv, w), max(minv, h)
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
        elif d['mode'] == 'cropsq':
            if not d['moved']: win.push_undo(d['snap']); d['moved'] = True
            it, s0, k = d['item'], d['start'], d['dir']
            o = it.o; w, h = max(1.0, s0['w']), max(1.0, s0['h'])
            a = math.radians(-s0.get('rot', 0))
            lx, ly = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
            c = dict(d['crop']); cl = c.get('l', 0.0); ct = c.get('t', 0.0); cr = c.get('r', 0.0); cb = c.get('b', 0.0)
            if 'w' in k: cl = min(0.9, max(0.0, c.get('l', 0.0) + lx / w))
            if 'e' in k: cr = min(0.9, max(0.0, c.get('r', 0.0) - lx / w))
            if 'n' in k: ct = min(0.9, max(0.0, c.get('t', 0.0) + ly / h))
            if 's' in k: cb = min(0.9, max(0.0, c.get('b', 0.0) - ly / h))
            if cl + cr > 0.95: cl = c.get('l', 0.0); cr = c.get('r', 0.0)
            if ct + cb > 0.95: ct = c.get('t', 0.0); cb = c.get('b', 0.0)
            o['crop'] = {'l': round(cl, 4), 't': round(ct, 4), 'r': round(cr, 4), 'b': round(cb, 4)}
            if not d.get('free'): o.pop('crop_path', None)   # a plain square crop clears any irregular clip
            it.sync(); win.live_update(); self.viewport().update()
        elif d['mode'] == 'gradpath':
            if not d['moved']: win.push_undo(d['snap']); d['moved'] = True
            it = d['item']; o = it.o
            p0 = it.mapFromScene(d['pt']); p1 = it.mapFromScene(sp)
            w = max(1.0, o['w']); h = max(1.0, o['h'])
            g = dict(o.get(d['key']) or {})
            g['x0'] = round(p0.x() / w, 4); g['y0'] = round(p0.y() / h, 4)
            g['x1'] = round(p1.x() / w, 4); g['y1'] = round(p1.y() / h, 4)
            g['path'] = True
            if d['key'] == 'grad':
                g.setdefault('type', 'linear')
                g.setdefault('c1', o.get('fill') or '#ffffff'); g.setdefault('c2', '#000000')
            else:
                g.setdefault('a1', 100); g.setdefault('a2', 0)
            o[d['key']] = g; it.sync(); win.live_update(); self.viewport().update()
        elif d['mode'] in ('marq', 'create'):
            r_ = QRectF(d['pt'], sp).normalized()
            if d['mode'] == 'create' and e.modifiers() & Qt.ShiftModifier and d['tool'] in ('rect', 'ellipse', 'picture'):
                s_ = max(r_.width(), r_.height()); r_ = QRectF(r_.topLeft(), QSizeF(s_, s_))
            if d['mode'] == 'marq': self.marq = r_
            else: self.ghost = r_
            self.viewport().update()

    def mouseReleaseEvent(self, e):
        win = self.win; d = self.drag; self.drag = None
        if self._smart: self._smart = []; self.viewport().update()   # smart guides are drag-only
        if win.editor and not d: super().mouseReleaseEvent(e); return
        if not d: return
        sp = self.mapToScene(e.position().toPoint())
        if d['mode'] == 'pan':
            self.viewport().setCursor(Qt.OpenHandCursor if win.tool == 'hand' else Qt.ArrowCursor); return
        if d['mode'] == 'guide':
            self._ruler_pull = None
            pr = self.page_rect()
            off = (sp.x() < 0 or sp.x() > pr.width()) if d['axis'] == 'v' else (sp.y() < 0 or sp.y() > pr.height())
            if off:                                  # dragged off the page edge → delete it
                win.delete_guide(d['axis'], d['idx'])
                win.hint('Guide removed.')
            win.dirty = True; win.refresh(); return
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
        gh = self.guide_at(e.position().toPoint())    # double-click a guide to remove it
        if gh is not None:
            win.commit(); win.delete_guide(gh[0], gh[1]); win.refresh()
            win.hint('Guide removed.'); return
        it = self.obj_at(e.position().toPoint())
        if it and it.master:
            if it.o['type'] == 'nav' and not it.o.get('locked'):
                win.edit_object(it.o); return   # let the nav bar be edited straight from any page
            win.hint('This object is on the master page. Use Site ▸ Master Pages ▸ Edit to change it.'); return
        if it: win.edit_object(it.o)

    def wheelEvent(self, e):
        mods = e.modifiers()
        # Shift+wheel = horizontal scroll (nudge the horizontal bar by the wheel delta).
        if mods & Qt.ShiftModifier:
            d = e.angleDelta().y() or e.angleDelta().x()
            sb = self.horizontalScrollBar()
            sb.setValue(sb.value() - (d // 2 if d else 0)); e.accept(); return
        # Ctrl+wheel OR plain wheel over the canvas = ZOOM, centred on the cursor
        # (clamped to min/max inside set_zoom). Plain-wheel zoom is the user's request.
        up = e.angleDelta().y() > 0
        self.set_zoom(self.zoom * (1.15 if up else 1 / 1.15), e.position().toPoint())
        e.accept()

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
        self._pulling = False                    # True while dragging a new guide off this ruler
        self.setMouseTracking(True)
        if horiz: self.setFixedHeight(20)
        else: self.setFixedWidth(20)

    def _unit(self):
        return self.view.win.site.get('units', 'px')

    def paintEvent(self, ev):
        p = QPainter(self); pal = self.palette()
        bg = pal.color(QPalette.Window); fg = pal.color(QPalette.WindowText); dim = QColor(fg); dim.setAlpha(140)
        p.fillRect(self.rect(), bg)
        v = self.view; z = v.zoom; unit = self._unit()
        o = v.mapFromScene(QPointF(0, 0))
        origin = o.x() if self.horiz else o.y()
        length = self.width() if self.horiz else self.height()
        # Tick spacing is chosen in the active unit (converted back to scene px).
        major, minor, dec = ruler_major_px(unit, z)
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
            lbl = f'{px_to_unit(val, unit):.{dec}f}'   # tick value shown in the active unit
            if self.horiz:
                p.drawLine(QPointF(px, 20 - ln), QPointF(px, 20))
                if is_major: p.setPen(fg); p.drawText(QPointF(px + 3, 9), lbl)
            else:
                p.drawLine(QPointF(20 - ln, px), QPointF(20, px))
                if is_major:
                    p.save(); p.setPen(fg); p.translate(9, px + 3); p.rotate(90); p.drawText(QPointF(0, 0), lbl); p.restore()
            val += minor
        if self.mouse is not None:
            p.setPen(QPen(pal.color(QPalette.Highlight), 1))
            m = origin + self.mouse * z
            if self.horiz: p.drawLine(QPointF(m, 0), QPointF(m, 20))
            else: p.drawLine(QPointF(0, m), QPointF(20, m))
        p.setPen(pal.color(QPalette.Mid))
        if self.horiz: p.drawLine(0, 19, self.width(), 19)
        else: p.drawLine(19, 0, 19, self.height())

    # -- drag a new guide out of the ruler (PagePlus Guide Tool). The horizontal
    # ruler yields a VERTICAL guide that tracks cursor-x; the vertical ruler a
    # HORIZONTAL guide at cursor-y. The guide is only committed to the page on
    # release (so a mis-pull can be cancelled by dropping back on the ruler).
    def _scene_coord(self, ev):
        """Map a ruler-local mouse position to the scene axis this ruler pulls."""
        win = self.view.win
        gp = self.mapToGlobal(ev.position().toPoint())
        vp = self.view.viewport().mapFromGlobal(gp)
        sp = self.view.mapToScene(vp)
        return sp, win.view.snap(sp.x() if self.horiz else sp.y())

    def mousePressEvent(self, ev):
        win = self.view.win
        if ev.button() != Qt.LeftButton or win.booklet or win.cur_master():
            return super().mousePressEvent(ev)
        self._pulling = True
        _, c = self._scene_coord(ev)
        # show the live position straight away (reuses the canvas crosshair line)
        self.view._ruler_pull = ('v' if self.horiz else 'h', c); self.view.viewport().update()
        win.hint(f'Drag onto the page to place a guide ({fmt_unit(c, self._unit())} {self._unit()}).')

    def mouseMoveEvent(self, ev):
        if not self._pulling: return super().mouseMoveEvent(ev)
        win = self.view.win; sp, c = self._scene_coord(ev)
        self.view._ruler_pull = ('v' if self.horiz else 'h', c); self.view.viewport().update()
        win.set_pos_label(sp)

    def mouseReleaseEvent(self, ev):
        if not self._pulling: return super().mouseReleaseEvent(ev)
        self._pulling = False
        win = self.view.win; self.view._ruler_pull = None; self.view.viewport().update()
        sp, c = self._scene_coord(ev)
        pr = self.view.page_rect()
        axis = 'v' if self.horiz else 'h'
        if pr.contains(sp):                      # dropped on the page → keep the guide
            win.commit(); win.add_guide(axis, c); win.refresh()
            win.hint(f'Guide placed at {fmt_unit(c, self._unit())} {self._unit()}. Drag it off the page or double-click to remove it.')
        else:
            win.update_hint()

    # -- right-click to choose the document unit
    def contextMenuEvent(self, ev):
        win = self.view.win; cur = win.site.get('units', 'px')
        m = QMenu(self); m.addAction('Ruler units').setEnabled(False); m.addSeparator()
        names = {'px': 'Pixels', 'cm': 'Centimetres', 'mm': 'Millimetres', 'in': 'Inches', 'pt': 'Points'}
        for u in UNITS:
            a = m.addAction(f'{names[u]}  ({u})'); a.setCheckable(True); a.setChecked(u == cur)
            a.triggered.connect(lambda _=False, uu=u: win.set_units(uu))
        m.exec(ev.globalPos())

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
    # Print document presets (name, width mm, height mm, pages) — this is a DTP app,
    # so you start from a paper size, not a website template.
    PRESETS = [
        ('Documents', [
            ('A4', 210, 297, 1), ('A4 Landscape', 297, 210, 1), ('A5', 148, 210, 1),
            ('A3', 297, 420, 1), ('US Letter', 216, 279, 1), ('US Legal', 216, 356, 1)]),
        ('Business', [
            ('Business Card', 85, 55, 1), ('Letterhead', 210, 297, 1), ('DL Flyer', 99, 210, 1),
            ('Postcard', 148, 105, 1), ('Comp. Slip', 210, 99, 1)]),
        ('Booklet & Folded', [
            ('A5 Booklet', 148, 210, 4), ('A4 Booklet', 210, 297, 4),
            ('Greeting Card', 105, 148, 4), ('Tri-fold', 297, 210, 1)]),
        ('Large Format', [
            ('A3 Poster', 297, 420, 1), ('A2 Poster', 420, 594, 1), ('A1 Poster', 594, 841, 1)]),
    ]

    def __init__(self, win):
        super().__init__(win)
        from PySide6.QtWidgets import (QGridLayout, QToolButton, QScrollArea, QDoubleSpinBox)
        self.win = win
        self.result_site = None; self.result_path = None; self.result_pageplus = False; self.result_importfile = None
        self.result_update = False; self.result_import = False; self.result_webplus = None
        self.result_pptemplate = None
        self.setWindowTitle(f'{APP} — Startup Assistant'); self.resize(900, 640)
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        if os.path.isfile(BANNER_IMG):
            pm = QPixmap(BANNER_IMG)
            if not pm.isNull():
                self.banner = QLabel(); self.banner.setAlignment(Qt.AlignCenter)
                self.banner.setPixmap(pm.scaledToWidth(900, Qt.SmoothTransformation))
                root.addWidget(self.banner)
        body = QWidget(); root.addWidget(body, 1)
        root = QVBoxLayout(body); root.setContentsMargins(12, 10, 12, 10)
        # new-version banner (kept from the shared updater)
        self.upd = QFrame(); self.upd.setAutoFillBackground(True)
        pal = self.upd.palette(); pal.setColor(QPalette.Window, pal.color(QPalette.Highlight))
        pal.setColor(QPalette.WindowText, pal.color(QPalette.HighlightedText)); self.upd.setPalette(pal)
        ul = QHBoxLayout(self.upd); ul.setContentsMargins(12, 8, 8, 8)
        ic = QLabel(); ic.setPixmap(ticon(['system-software-update', 'update-none', 'download'], '↓').pixmap(22, 22)); ul.addWidget(ic)
        self.upd_label = QLabel(); self.upd_label.setWordWrap(True); ul.addWidget(self.upd_label, 1)
        self.upd_btn = QPushButton(); self.upd_btn.clicked.connect(self.do_update); ul.addWidget(self.upd_btn)
        self.upd.hide(); root.addWidget(self.upd)

        top = QHBoxLayout(); root.addLayout(top, 1)
        self.nav = QListWidget(); self.nav.setFixedWidth(170); self.nav.setIconSize(QSize(28, 28)); self.nav.setSpacing(4)
        for icon, text in ((ticon(['bookmark-new', 'view-preview', 'document-new'], '✦'), 'Design Templates'),
                           (ticon(['folder-templates', 'bookmarks', 'folder'], '★'), 'My Templates'),
                           (ticon(['document-new'], '+'), 'New Publication'),
                           (ticon(['document-open'], '↥'), 'Open')):
            self.nav.addItem(QListWidgetItem(icon, text))
        top.addWidget(self.nav)
        self.stack = QStackedWidget(); top.addWidget(self.stack, 1)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)

        # --- New Publication: a grid of paper-size presets --------------------
        area = QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QFrame.NoFrame)
        inner = QWidget(); area.setWidget(inner); nl = QVBoxLayout(inner)
        nl.addWidget(QLabel('<b>Start a new publication</b> — choose a paper size, or set your own.'))
        for cat, items in self.PRESETS:
            lab = QLabel(cat); lab.setStyleSheet('font-weight:600;margin-top:10px'); nl.addWidget(lab)
            grid = QGridLayout(); grid.setSpacing(8); nl.addLayout(grid)
            for i, (name, wmm, hmm, pages) in enumerate(items):
                b = QToolButton(); b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
                b.setIcon(self._preset_icon(wmm, hmm)); b.setIconSize(QSize(58, 58))
                sub = f'{wmm:g}×{hmm:g}mm' + (f' · {pages}pp' if pages > 1 else '')
                b.setText(f'{name}\n{sub}'); b.setFixedSize(128, 112)
                b.setAutoRaise(True); b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(lambda _=0, n=name, w=wmm, h=hmm, p=pages: self.make_doc(n, w, h, p))
                grid.addWidget(b, i // 4, i % 4)
        cl = QLabel('Custom size'); cl.setStyleSheet('font-weight:600;margin-top:10px'); nl.addWidget(cl)
        cr = QHBoxLayout(); nl.addLayout(cr)
        self.cw = QDoubleSpinBox(); self.cw.setRange(10, 3000); self.cw.setValue(210); self.cw.setSuffix(' mm'); self.cw.setDecimals(0)
        self.ch = QDoubleSpinBox(); self.ch.setRange(10, 3000); self.ch.setValue(297); self.ch.setSuffix(' mm'); self.ch.setDecimals(0)
        self.cp = QSpinBox(); self.cp.setRange(1, 500); self.cp.setValue(1); self.cp.setPrefix('pages: ')
        cbtn = QPushButton(ticon(['document-new'], ''), 'Create')
        cbtn.clicked.connect(lambda: self.make_doc('Untitled', self.cw.value(), self.ch.value(), self.cp.value()))
        cr.addWidget(QLabel('W')); cr.addWidget(self.cw); cr.addWidget(QLabel('H')); cr.addWidget(self.ch)
        cr.addWidget(self.cp); cr.addWidget(cbtn); cr.addStretch()
        nl.addStretch()
        self.stack.addWidget(area)

        # --- Open --------------------------------------------------------------
        op = QWidget(); ol = QVBoxLayout(op)
        ol.addWidget(QLabel('<b>Open a publication</b>'))
        self.rlist = QListWidget(); ol.addWidget(self.rlist, 1)
        for path in win.recent_files():
            it = QListWidgetItem(ticon(['document', 'x-office-document'], ''), f'{os.path.basename(path)}\n{os.path.dirname(path)}')
            it.setData(Qt.UserRole, path); self.rlist.addItem(it)
        if not self.rlist.count():
            self.rlist.addItem('No recent publications yet.')
        self.rlist.itemDoubleClicked.connect(self.open_recent)
        bh = QHBoxLayout(); ol.addLayout(bh)
        b2 = QPushButton(ticon(['document-open-folder', 'folder-open'], ''), 'Browse…'); b2.clicked.connect(self.browse); bh.addWidget(b2)
        b3 = QPushButton(ticon(['document-import'], ''), 'Open PagePlus…')
        b3.setToolTip('Open a PagePlus .ppp publication as an editable document'); b3.clicked.connect(self.open_ppp); bh.addWidget(b3)
        bh.addStretch()
        self.stack.addWidget(op)

        # --- Design Templates: a gallery of ready-made layouts (put first) -----
        self.stack.insertWidget(0, self._templates_page(win))
        # --- My Templates: the user's own imported library (e.g. purchased .ppp) -
        self.stack.insertWidget(1, self._my_templates_page(win))
        # --- PagePlus Templates: the X8 Premium pack, when its archive is on disk.
        # Left out entirely when it is not, rather than offering 698 dead thumbnails.
        if pageplus_available():
            self.nav.insertItem(2, QListWidgetItem(
                ticon(['folder-pictures', 'view-preview', 'folder-templates'], '◰'), 'PagePlus Templates'))
            self.stack.insertWidget(2, self._pageplus_page(win))

        bottom = QHBoxLayout(); root.addLayout(bottom)
        imp = QPushButton(ticon(['document-import', 'document-open'], ''), 'Import…')
        imp.setToolTip('Import a Serif PagePlus (.ppp) publication or a PDF document'); imp.clicked.connect(self.do_import)
        bottom.addWidget(imp)
        qs = QPushButton(ticon(['help-contents', 'system-help', 'help-browser'], ''), 'Quick Start')
        qs.clicked.connect(win.open_quickstart); bottom.addWidget(qs)
        self.show_cb = QCheckBox('Show this when PAGEdesigner opens')
        self.show_cb.setChecked(win.settings.value('showStartup', True, type=bool)); bottom.addWidget(self.show_cb)
        bottom.addStretch()
        close = QPushButton('Close'); close.clicked.connect(self.reject); bottom.addWidget(close)
        self.nav.setCurrentRow(0)
        if getattr(win, 'update_source', None): self.show_update(win.update_version)

    def _preset_icon(self, wmm, hmm):
        from PySide6.QtGui import QIcon
        S = 58; pm = QPixmap(S, S); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
        scale = (S - 12) / max(wmm, hmm)
        w, h = wmm * scale, hmm * scale
        x, y = (S - w) / 2, (S - h) / 2
        p.fillRect(QRectF(x + 2, y + 3, w, h), QColor(0, 0, 0, 40))
        p.fillRect(QRectF(x, y, w, h), QColor('#ffffff'))
        p.setPen(QPen(QColor('#9aa4ab'))); p.drawRect(QRectF(x, y, w, h))
        p.setPen(QPen(QColor('#cdd4d9')))
        yy = y + 6
        while yy < y + h - 4:
            p.drawLine(QPointF(x + 5, yy), QPointF(x + w - 5, yy)); yy += 5
        p.end()
        return QIcon(pm)

    def _load_templates(self):
        try:
            import importlib.util as _I
            p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'page_templates.py')
            spec = _I.spec_from_file_location('page_templates', p)
            mod = _I.module_from_spec(spec); spec.loader.exec_module(mod)
            return mod.TEMPLATES()
        except Exception:
            return []

    def _tpl_thumb(self, tpl, w=150):
        from PySide6.QtGui import QImage, QPainter, QPixmap
        pw, ph = tpl['w'], tpl['h']
        scale = w / pw
        img = QImage(max(1, int(pw * scale)), max(1, int(ph * scale)), QImage.Format_RGB32)
        img.fill(Qt.white)
        p = QPainter(img); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        p.scale(scale, scale)
        for (ty, x, y, ww, hh, props) in tpl['objs']:
            o = mk(ty, x, y, ww, hh, **props)
            p.save(); p.translate(x, y)
            try: paint_obj(p, o, None, None, edit=False)
            except Exception: pass
            p.restore()
        p.setPen(QPen(QColor('#d6dde2'), 1)); p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(0.5, 0.5, pw - 1, ph - 1))
        p.end()
        return QPixmap.fromImage(img)

    def _templates_folder(self, win):
        return win.settings.value('templatesFolder', '', type=str) or os.path.expanduser('~/Documents/pageplus-templates')

    def _my_templates_page(self, win):
        from PySide6.QtWidgets import QScrollArea
        self._mytpl_win = win
        self._mytpl_area = QScrollArea(); self._mytpl_area.setWidgetResizable(True); self._mytpl_area.setFrameShape(QFrame.NoFrame)
        self._rebuild_my_templates()
        return self._mytpl_area

    def _rebuild_my_templates(self):
        """(Re)build the My Templates grid from the user's chosen .ppp library folder."""
        from PySide6.QtWidgets import QGridLayout, QToolButton
        import collections
        win = self._mytpl_win
        folder = self._templates_folder(win)
        inner = QWidget(); vl = QVBoxLayout(inner)
        hdr = QHBoxLayout(); vl.addLayout(hdr)
        hdr.addWidget(QLabel('<b>My Templates</b> — your own PagePlus library. Click one to start a new document from it.'))
        hdr.addStretch()
        chg = QPushButton(ticon(['folder-open', 'document-open-folder'], ''), 'Choose folder…')
        chg.clicked.connect(self._choose_templates_folder); hdr.addWidget(chg)
        vl.addWidget(QLabel(f'<span style="color:#78848c">{folder}</span>'))
        ppps = []
        if os.path.isdir(folder):
            for dp, _dn, fns in os.walk(folder):
                for f in fns:
                    if f.lower().endswith('.ppp'):
                        ppps.append(os.path.join(dp, f))
        ppps.sort(key=lambda p: os.path.basename(p).lower())
        if not ppps:
            vl.addWidget(QLabel('No PagePlus (.ppp) templates found here.\n'
                                'Click “Choose folder…” to point at your purchased template library.'))
            vl.addStretch(); self._mytpl_area.setWidget(inner); return
        vl.addWidget(QLabel(f'<span style="color:#78848c">{len(ppps)} templates</span>'))
        groups = collections.OrderedDict()
        for p in ppps:
            base = os.path.splitext(os.path.basename(p))[0]
            cat = base.split('__')[0] if '__' in base else (os.path.basename(os.path.dirname(p)) or 'Templates')
            groups.setdefault(cat, []).append(p)
        self._tpl_jobs = []   # (button, path) pairs for lazy thumbnail rendering
        for cat, items in groups.items():
            lab = QLabel(f'{cat}  ·  {len(items)}'); lab.setStyleSheet('font-weight:600;margin-top:12px'); vl.addWidget(lab)
            grid = QGridLayout(); grid.setSpacing(8); vl.addLayout(grid)
            for i, p in enumerate(items):
                base = os.path.splitext(os.path.basename(p))[0]
                name = base.split('__')[-1].replace('_', ' ')
                b = QToolButton(); b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
                b.setIcon(self._preset_icon(210, 297)); b.setIconSize(QSize(72, 96))
                b.setText(name); b.setFixedSize(132, 128); b.setAutoRaise(True); b.setCursor(Qt.PointingHandCursor)
                b.setToolTip(p)
                b.clicked.connect(lambda _=0, path=p: self._open_my_template(path))
                grid.addWidget(b, i // 4, i % 4)
                self._tpl_jobs.append((b, p))
        vl.addStretch()
        self._mytpl_area.setWidget(inner)
        QTimer.singleShot(50, self._render_tpl_thumbs)   # fill real previews in the background

    def _render_tpl_thumbs(self):
        from PySide6.QtGui import QIcon
        jobs = getattr(self, '_tpl_jobs', None)
        if not jobs:
            return
        for _ in range(3):                      # a few per tick keeps the dialog responsive
            if not jobs:
                return
            b, p = jobs.pop(0)
            try:
                pm = self._ppp_thumb(p)
                if pm is not None:
                    b.setIcon(QIcon(pm))
            except Exception:
                pass
        QTimer.singleShot(0, self._render_tpl_thumbs)

    def _ppp_thumb(self, path, w=120):
        """A cached page-1 preview of a .ppp template (rendered via the app's own page
        renderer). Cached to disk by path+mtime so it's instant after the first pass."""
        import hashlib
        from PySide6.QtGui import QPixmap
        st = os.stat(path)
        cdir = os.path.expanduser('~/.cache/pagedesigner/tplthumbs'); os.makedirs(cdir, exist_ok=True)
        cf = os.path.join(cdir, hashlib.md5(f'{path}:{st.st_mtime_ns}:{w}'.encode()).hexdigest() + '.png')
        if os.path.isfile(cf):
            pm = QPixmap(cf)
            if not pm.isNull():
                return pm
        root = self._mytpl_win.webplus_root()
        if not root:
            return None
        site = import_pageplus_file(path, root)
        pages = site.get('pages') or []
        if not pages:
            return None
        img = render_page_image(site, pages[0], width=w)
        if img is None or img.isNull():
            return None
        img.save(cf, 'PNG')
        return QPixmap.fromImage(img)

    def _choose_templates_folder(self):
        d = QFileDialog.getExistingDirectory(self, 'Choose your templates folder', self._templates_folder(self._mytpl_win))
        if d:
            self._mytpl_win.settings.setValue('templatesFolder', d)
            self._rebuild_my_templates()

    def _open_my_template(self, path):
        # start a NEW document from the template (import, not open-in-place), reusing the
        # existing .ppp import path so it never overwrites the original template file.
        self.result_importfile = path; self.accept()

    # --- PagePlus Templates: the X8 Premium pack ----------------------------
    # Shaped like WEBcreator's WebPlus chooser: the tree of what there is on the
    # left, the one you are looking at on the right. 698 is far too many for a
    # grid, and they come in packs — a Brochure, a Flyer and nine more that match
    # it — so the tree is family ▸ pack ▸ template, which is how the pack is sold.
    #
    # Thumbnails are Serif's own preview JPEGs out of the archive, loaded when a
    # pack is opened rather than all 698 up front: opening a pack is thirteen
    # small files, and nobody opens all 54.

    PP_THUMB = 38

    def _pageplus_page(self, win):
        from PySide6.QtWidgets import QSplitter
        self._pp_win = win
        self._pp_archive = pageplus_archive()
        cat = pageplus_catalogue()
        rows = cat.get('templates') or []

        page = QWidget(); vl = QVBoxLayout(page)
        vl.addWidget(QLabel(
            f'<b>{H.escape(cat.get("catalogue") or "PagePlus templates")}</b> — {len(rows)} of your own '
            'PagePlus X8 templates, in packs that match. Pick one to start a publication from it; '
            'the template file itself is never written to.'))
        self.ppsearch = QLineEdit(); self.ppsearch.setClearButtonEnabled(True)
        self.ppsearch.setPlaceholderText('Search by name, pack or kind…')
        self.ppsearch.textChanged.connect(self._pp_filter)
        vl.addWidget(self.ppsearch)

        split = QSplitter(Qt.Horizontal); vl.addWidget(split, 1)
        self.pptree = QTreeWidget(); self.pptree.setHeaderHidden(True)
        self.pptree.setIconSize(QSize(self.PP_THUMB, self.PP_THUMB))
        self.pptree.setMinimumWidth(240)
        def leaves(under, rows):
            for r in rows:
                leaf = QTreeWidgetItem(under, [pageplus_label(r)])
                leaf.setData(0, Qt.UserRole, r['key'])
                leaf.setToolTip(0, f'{r["name"]} — {r["w_mm"]:g} × {r["h_mm"]:g} mm, '
                                   f'{r["spreads"]} page(s)')
        for family, packs in pageplus_tree():
            total = sum(len(rows) for _p, groups in packs for _g, rows in groups)
            fnode = QTreeWidgetItem(self.pptree, [f'{family}  ·  {total}'])
            for pack, groups in packs:
                n = sum(len(rows) for _g, rows in groups)
                pnode = QTreeWidgetItem(fnode, [f'{pack}  ·  {n}'])
                for grp, rows in groups:
                    # No group: the templates hang off the pack itself.
                    leaves(QTreeWidgetItem(pnode, [f'{grp}  ·  {len(rows)}']) if grp else pnode, rows)
            fnode.setExpanded(True)
        self.pptree.currentItemChanged.connect(lambda *_: self._pp_show())
        self.pptree.itemExpanded.connect(self._pp_thumbs_for)
        self.pptree.itemActivated.connect(lambda *_: self._pp_create())
        split.addWidget(self.pptree)

        right = QWidget(); rl = QVBoxLayout(right); rl.setContentsMargins(12, 0, 0, 0)
        self.ppprev = QLabel(); self.ppprev.setAlignment(Qt.AlignCenter)
        self.ppprev.setMinimumSize(260, 300)
        # Ignored both ways: the preview fits the pane it is given, rather than the
        # pane growing to fit a 400px JPEG and shoving the tree out of the dialog.
        self.ppprev.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.ppprev.setStyleSheet('background:palette(base);border:1px solid palette(mid)')
        # Refit on the label's own resize, not the dialog's: the splitter and the
        # stacked page settle after the dialog has finished resizing, so sizing the
        # preview from the dialog hands it a box the pane no longer has.
        self.ppprev.installEventFilter(self)
        rl.addWidget(self.ppprev, 1)
        self.ppcap = QLabel(); self.ppcap.setWordWrap(True); self.ppcap.setMinimumHeight(56)
        self.ppcap.setAlignment(Qt.AlignTop); rl.addWidget(self.ppcap)
        self.ppsw = QLabel(); self.ppsw.setToolTip('The scheme this template is drawn in. '
                                                   'Format ▸ Colour Scheme can swap it for any of the others.')
        rl.addWidget(self.ppsw)
        self.ppbtn = QPushButton(ticon(['document-new'], ''), 'Start from this template')
        self.ppbtn.clicked.connect(self._pp_create); rl.addWidget(self.ppbtn)
        split.addWidget(right)
        split.setSizes([280, 560])

        first = self.pptree.topLevelItem(0)
        if first and first.childCount():
            first.child(0).setExpanded(True)
            self.pptree.setCurrentItem(first.child(0).child(0) or first.child(0))
        return page

    def _pp_thumbs_for(self, node):
        """Serif's own preview, shrunk to a tree icon, for every leaf under `node`.

        Each one is centred on a square of the same size whatever shape it is, so
        a landscape compliment slip and a portrait flyer leave their names in the
        same column instead of a ragged edge.
        """
        from PySide6.QtGui import QIcon
        S = self.PP_THUMB
        for i in range(node.childCount()):
            leaf = node.child(i)
            if leaf.childCount():
                continue                        # a pack or group: wait until it is opened
            if not leaf.data(0, Qt.UserRole) or not leaf.icon(0).isNull():
                continue
            row = pageplus_row(leaf.data(0, Qt.UserRole))
            _ppp, prev = pageplus_files(row or {}, self._pp_archive)
            if not prev:
                continue
            pm = QPixmap(prev)
            if pm.isNull():
                continue
            pm = pm.scaled(S, S, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            square = QPixmap(S, S); square.fill(Qt.transparent)
            pr = QPainter(square)
            pr.drawPixmap((S - pm.width()) // 2, (S - pm.height()) // 2, pm)
            pr.end()
            leaf.setIcon(0, QIcon(square))

    def _pp_current(self):
        it = self.pptree.currentItem()
        key = it.data(0, Qt.UserRole) if it else None
        return pageplus_row(key) if key else None

    def _pp_fit_preview(self):
        """Scale the preview we are holding into whatever room the pane now has."""
        pm = getattr(self, '_pp_img', None)
        if pm is None or pm.isNull():
            return
        box = self.ppprev.contentsRect().size() - QSize(16, 16)
        if box.width() > 40 and box.height() > 40:
            pm = pm.scaled(box, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.ppprev.setPixmap(pm)

    def _pp_show(self):
        row = self._pp_current()
        if not row:
            self._pp_img = None
            self.ppprev.setText('<i>Pick a template on the left.</i>')
            self.ppcap.clear(); self.ppsw.clear(); self.ppbtn.setEnabled(False); return
        ppp, prev = pageplus_files(row, self._pp_archive)
        self._pp_img = QPixmap(prev) if prev else None
        if self._pp_img is None or self._pp_img.isNull():
            self._pp_img = None
            self.ppprev.setText('<i>No preview for this one.</i>')
        else:
            self._pp_fit_preview()
        paper = row.get('paper') or f'{row["w_mm"]:g} × {row["h_mm"]:g} mm'
        self.ppcap.setText(
            f'<b>{H.escape(row["name"])}</b> — {H.escape(row.get("kind") or "")}<br>'
            f'{H.escape(paper)} · {row["w_mm"]:g} × {row["h_mm"]:g} mm · {row["spreads"]} page(s), '
            f'{row["masters"]} master page(s)'
            + ('' if ppp else '<br><span style="color:#b04a1f">This one is not in the '
                               'archive on disk, so it cannot be opened.</span>'))
        cols = [c for c in (pageplus_catalogue().get('schemes', {}).get(
            (row.get('schemes') or [None])[0]) or []) if norm_hex(c)][:11]
        if cols:
            pm = QPixmap(14 * len(cols), 16); pm.fill(Qt.transparent)
            pr = QPainter(pm)
            for i, c in enumerate(cols): pr.fillRect(i * 14, 0, 13, 16, QColor(c))
            pr.end(); self.ppsw.setPixmap(pm)
        else:
            self.ppsw.clear()
        self.ppbtn.setEnabled(bool(ppp))

    def _pp_filter(self, text):
        """Hide the leaves that don't match, then the packs with nothing left."""
        want = (text or '').strip().lower()
        it = QTreeWidgetItemIterator(self.pptree)
        while it.value():
            node = it.value()
            key = node.data(0, Qt.UserRole)
            if key:
                row = pageplus_row(key) or {}
                hay = f'{row.get("name", "")} {row.get("pack", "")} {row.get("kind", "")}'.lower()
                node.setHidden(bool(want) and want not in hay)
            it += 1
        for i in range(self.pptree.topLevelItemCount()):
            self._pp_prune(self.pptree.topLevelItem(i), bool(want))

    def _pp_prune(self, node, searching):
        kids = [node.child(i) for i in range(node.childCount())]
        if not kids:
            return not node.isHidden()
        alive = [self._pp_prune(k, searching) for k in kids]
        node.setHidden(searching and not any(alive))
        if searching and any(alive):
            node.setExpanded(True); self._pp_thumbs_for(node)
        return any(alive)

    def _pp_create(self):
        row = self._pp_current()
        if row and pageplus_files(row, self._pp_archive)[0]:
            self.result_pptemplate = row; self.accept()

    def eventFilter(self, obj, ev):
        if obj is getattr(self, 'ppprev', None) and ev.type() == QEvent.Resize:
            self._pp_fit_preview()
        return super().eventFilter(obj, ev)

    def _templates_page(self, win):
        from PySide6.QtWidgets import QScrollArea, QGridLayout, QToolButton
        tpls = self._load_templates()
        area = QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QFrame.NoFrame)
        inner = QWidget(); area.setWidget(inner); vl = QVBoxLayout(inner)
        if not tpls:
            vl.addWidget(QLabel('Design templates are unavailable (page_templates.py not found).'))
            return area
        vl.addWidget(QLabel('<b>Start from a design</b> — pick a template, then replace the placeholder '
                            'text and pictures with your own, and print or export a PDF.'))
        cats = {}
        for t in tpls:
            cats.setdefault(t['cat'], []).append(t)
        for cat in sorted(cats):
            lab = QLabel(cat); lab.setStyleSheet('font-weight:600;margin-top:12px;color:palette(highlight)'); vl.addWidget(lab)
            grid = QGridLayout(); grid.setSpacing(12); grid.setColumnStretch(4, 1); vl.addLayout(grid)
            for i, t in enumerate(cats[cat]):
                b = QToolButton(); b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
                pm = self._tpl_thumb(t, 150)
                b.setIcon(pm); b.setIconSize(pm.size())
                b.setText(t['name']); b.setCursor(Qt.PointingHandCursor); b.setAutoRaise(True)
                b.setFixedWidth(178); b.setToolTip(f'Create a {t["name"].lower()} from this template')
                b.clicked.connect(lambda _=0, tt=t: self.make_from_template(tt))
                grid.addWidget(b, i // 4, i % 4, Qt.AlignLeft | Qt.AlignTop)
        vl.addStretch()
        return area

    def make_from_template(self, tpl):
        s = tpl_blank(tpl['name'], tpl['w'], tpl['h'])
        s['pages'][0]['title'] = tpl['name']
        s['pages'][0]['objects'] = [mk(ty, x, y, w, h, **props) for (ty, x, y, w, h, props) in tpl['objs']]
        self.result_site = s; self.accept()

    def make_doc(self, name, wmm, hmm, pages):
        to_px = lambda m: int(round(m / 25.4 * 96))
        s = tpl_blank(name, to_px(wmm), to_px(hmm))
        if s['pages']:
            s['pages'][0]['title'] = 'Page 1'
        for i in range(1, int(pages)):
            add_page(s, f'Page {i + 1}')
        self.result_site = s; self.accept()

    def open_recent(self, it):
        if it and it.data(Qt.UserRole): self.result_path = it.data(Qt.UserRole); self.accept()

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Open Publication', _just_dir('docs'),
                                              f'PAGEdesigner publications (*{EXT});;All files (*)')
        if path: self.result_path = path; self.accept()

    def open_ppp(self):
        self.result_pageplus = True; self.accept()

    def do_import(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Import', os.path.expanduser('~'),
                                              'All importable (*.ppp *.pdf *.pptx *.png *.jpg *.jpeg *.svg);;'
                                              'PagePlus publication (*.ppp);;PDF document (*.pdf);;'
                                              'From Canva — PowerPoint (*.pptx);;Images (*.png *.jpg *.jpeg *.svg);;All files (*)')
        if path:
            self.result_importfile = path; self.accept()

    def show_update(self, version):
        self.upd_label.setText(f'<b>A new version is available.</b> You have {VERSION}; version {version} is ready to install.')
        self.upd_btn.setText(f'Update to {version}'); self.upd.show()

    def do_update(self):
        self.result_update = True; self.accept()

    def done(self, r):
        self.win.settings.setValue('showStartup', self.show_cb.isChecked())
        if self.win.startup_dlg is self: self.win.startup_dlg = None
        super().done(r)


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

# Built-in PagePlus-style colour schemes (5 scheme colours each) shown in the Schemes
# studio tab when no template catalogue schemes are available. Clicking one remaps the
# publication's colours via apply_scheme (same engine the Colour Scheme dialog uses).
BUILTIN_SCHEMES = {
    'Harbour':   ['#1f4e6e', '#2c6a8f', '#e8dcc4', '#c2703d', '#13324a'],
    'Meadow':    ['#2f5d3a', '#6a9a4f', '#cfe0c3', '#e3b23c', '#1b3a24'],
    'Slate':     ['#2c3e50', '#34495e', '#95a5a6', '#e74c3c', '#ecf0f1'],
    'Berry':     ['#6d214f', '#b33771', '#f8c291', '#2c2c54', '#f5f3ce'],
    'Citrus':    ['#d35400', '#f39c12', '#f1c40f', '#27ae60', '#2c3e50'],
    'Mono':      ['#111111', '#444444', '#888888', '#bbbbbb', '#f2f2f2'],
    'Ocean':     ['#013a63', '#2a6f97', '#61a5c2', '#a9d6e5', '#012a4a'],
    'Terracotta':['#7f4f24', '#b08968', '#e6ccb2', '#936639', '#582f0e'],
}


def doc_schemes(site):
    """{name: colours} the scheme pickers can offer this publication.

    Its own template's scheme first — a document started from one of the 698
    PagePlus templates carries that pack's colours, and those exist nowhere but
    its catalogue — then the rest of that catalogue, then the built-ins, so the
    list is never empty whichever template (or none) a document came from.
    """
    serif = (site or {}).get('serif')
    key = serif.get('key') if isinstance(serif, dict) else None
    offered = {}

    pp_row = pageplus_row(key) if key else None
    if pp_row:
        pp = pageplus_catalogue()
        for nm in pageplus_schemes(pp_row):
            cols = pp.get('schemes', {}).get(nm)
            if cols: offered[nm] = cols

    wp = serif_catalogue()
    wp_row = serif_row(key) if key else None
    for nm in (serif_schemes(wp_row) if wp_row else list(wp.get('generic_schemes') or [])):
        cols = wp.get('schemes', {}).get(nm)
        if cols: offered.setdefault(nm, cols)

    for nm, cols in BUILTIN_SCHEMES.items():
        offered.setdefault(nm, cols)
    return offered


from PySide6.QtWidgets import QScrollArea


class _DockScroll(QScrollArea):
    """A scroll area for dock panels that lets the dock shrink BELOW the panel's
    natural width. Unlike setWidgetResizable(True) — which adopts the child's
    minimum and then refuses to shrink further — this expands the child to fill
    when the panel is wide, but lets it keep its natural size and SCROLL when the
    panel is narrower. That makes the right studio panel draggable small, with the
    tab bar's ◀ ▶ arrows taking over, like the left side."""
    def resizeEvent(self, e):
        super().resizeEvent(e)
        wdg = self.widget()
        if wdg is not None:
            vp = self.viewport().size()
            mh = wdg.minimumSizeHint()
            wdg.resize(max(vp.width(), mh.width()), max(vp.height(), mh.height()))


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
        self.settings = QSettings(ORG, 'PAGEdesigner')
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
        self.show_guides = True
        u = self.settings.value('units', 'px', type=str)                          # ruler/readout unit
        self.site['units'] = u if u in UNITS else 'px'
        self.show_baseline = self.settings.value('baseline', False, type=bool)   # baseline-grid overlay (editor only)
        self.smart_guides = self.settings.value('smartguides', True, type=bool)   # dynamic alignment guides
        self.booklet = False                 # Booklet view: all pages as facing spreads (print)
        self._booklet_rects = []
        self.editor = None; self.edit_id = None; self.edit_snap = None
        self._eyedrop = False
        self.clip = []
        self.items = {}
        self._ui_pending = False; self._updating = False
        self.sw_mode = 'fill'
        self.preview_dir = tempfile.mkdtemp(prefix='webcreator-preview-')
        self.startup_dlg = None

        self.setWindowIcon(ticon(['pagecreator', 'x-office-document', 'application-pdf'], 'P'))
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
        self.refresh()
        QTimer.singleShot(0, self.flatten_dock_tabs)   # again once the tab bars are realised
        QTimer.singleShot(0, self.after_show)

    # ------------------------------------------------------------ helpers
    def page(self):
        return next((p for p in self.site['pages'] if p['id'] == self.cur_page), self.site['pages'][0])

    def master_of(self, p):
        return next((m for m in self.site['masters'] if m['id'] == p.get('master')), self.site['masters'][0])

    def master_letter(self, mid):
        """The A/B/C… identifier for a master page (its position in the list)."""
        for i, m in enumerate(self.site['masters']):
            if m['id'] == mid: return chr(65 + i) if i < 26 else str(i + 1)
        return '?'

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
            new=A('&New…', self.startup, QKeySequence.New, 'document-new'),
            open=A('&Open…', self.open_dialog, QKeySequence.Open, 'document-open'),
            save=A('&Save', self.save, QKeySequence.Save, 'document-save'),
            saveas=A('Save &As…', self.save_as, QKeySequence.SaveAs, 'document-save-as'),
            import_=None,
            siteprops=A('Settings…', self.site_props, None, ['configure', 'preferences-system', 'document-properties']),
            docsetup=A('Document Set&up…', self.document_setup, None, ['document-page-setup', 'document-properties', 'configure']),
            printdoc=A('&Print…', self.print_document, QKeySequence.Print, ['document-print', 'printer']),
            preflight=A('Pre&flight Check…', self.preflight, None, ['tools-check-spelling', 'dialog-ok-apply']),
            checklinks=A('Check &Links…', self.check_links, None, ['tools-check-spelling', 'insert-link', 'link']),
            prevpage=A('Preview Page in Browser', self.preview_page, None, ['document-preview', 'view-preview']),
            prevsite=A('Preview Site in Browser', self.preview_site, None, ['internet-web-browser', 'applications-internet']),
            prevwin=A('Preview in Window', lambda: self.preview_device('current'), None, ['document-preview', 'video-display', 'computer']),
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
            smartguides=A('S&mart Guides', self.toggle_smart_guides, None, ['snap-orthogonal', 'snap-bounding-box', 'view-guides'], True),
            baseline=A('&Baseline Grid', self.toggle_baseline, None, ['view-grid', 'format-line-spacing-triple'], True),
            baselineset=A('Baseline Grid &Spacing…', self.baseline_dialog, None, ['view-grid', 'configure', 'format-line-spacing-normal']),
            guides=A('&Guides && Columns…', self.guides_dialog, None, ['view-guides', 'view-grid', 'configure']),
            booklet=A('&Booklet View', self.toggle_booklet, None, ['view-pages-facing', 'view-book', 'x-office-document'], True),
            zin=A('Zoom &In', lambda: self.view.set_zoom(self.view.zoom * 1.25), QKeySequence.ZoomIn, 'zoom-in'),
            zout=A('Zoom &Out', lambda: self.view.set_zoom(self.view.zoom / 1.25), QKeySequence.ZoomOut, 'zoom-out'),
            z100=A('&Actual Size', lambda: self.view.set_zoom(1.0), 'Ctrl+1', 'zoom-original'),
            zfit=A('&Fit Page Width', self.view.fit_width, 'Ctrl+0', 'zoom-fit-width'),
            newpage=A('&Page…', self.insert_page_dialog, 'Ctrl+Shift+N', 'document-new'),
            pagenum=A('Page &Number Field', self.insert_page_number, None, ['insert-page-number', 'text-field', 'insert-text']),
            placepdf=A('Place P&DF…', self.place_pdf, None, ['application-pdf', 'insert-image']),
            index_page=A('&Index Page', self.insert_index_page, None, ['view-list-tree', 'view-list-text', 'format-list-unordered']),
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
        self.a['openwpp'] = self.act('Open &WebPlus Site…', self.open_webplus, 'Ctrl+Shift+O',
                                     ['document-open', 'document-import'],
                                     tip='Open a WebPlus .wpp publication as an editable site')
        self.a['openppp'] = self.act('Open &PagePlus…', self.open_pageplus, None,
                                     ['document-open', 'document-import'],
                                     tip='Open a PagePlus .ppp publication as an editable document')
        del self.a['import_']
        self.a['rulers'].setChecked(self.settings.value('rulers', True, type=bool))
        self.a['grid'].setChecked(self.show_grid); self.a['snap'].setChecked(self.snap_grid)
        self.a['smartguides'].setChecked(self.smart_guides)
        self.a['baseline'].setChecked(self.show_baseline)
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
        export_sub = [self.act('As &Picture (PNG / JPEG…)…', self.export_picture, None, ['image-x-generic', 'camera-photo', 'insert-image']),
                      self.act('For &Canva (PowerPoint / PDF / Images)…', self.export_canva, None, ['document-export', 'document-send'])]
        import_canva_act = self.act('From &Canva (PowerPoint / PDF / Image)…', lambda: self.import_canva(), None, ['document-import', 'document-open'])
        menu('&File', [a['new'], a['open'], self.recent_menu_action(), a['openppp'], import_canva_act, None, a['save'], a['saveas'],
                       ('Export', export_sub), None, a['docsetup'], a['preflight'],
                       self.act('Print / PDF &Preview…', self.print_preview_dialog, None, ['document-print-preview', 'document-preview', 'document-print']),
                       a['printdoc'], None, a['quit']])
        menu('&Edit', [a['undo'], a['redo'], None, a['cut'], a['copy'], a['paste'], a['dup'], a['delete'], None, a['selall'], None,
                       self.act('Find && &Replace…', self.find_replace_dialog, 'Ctrl+H', ['edit-find-replace', 'edit-find'])])
        self.view_menu = menu('&View', [a['booklet'], None, a['rulers'], a['grid'], a['snap'], a['smartguides'], a['crosshair'], a['guides'], a['baseline'], a['baselineset'], None, a['zin'], a['zout'], a['z100'], a['zfit'], None])
        ins = []
        for tid, label, *_ in [t for t in TOOLS if t[0] and t[0] not in ('pointer', 'hand', 'zoom') and t[0] not in WEB_TOOLS]:
            ins.append(self.act(label, lambda _=False, t=tid: self.insert_default(t), None, None))
            if tid == 'html': ins.append(a['css'])   # Custom CSS sits right after Insert ▸ HTML Code
        qs_acts = [self.act(lbl, lambda _=False, k=k: self.insert_quickshape(k), None, None) for k, lbl in QUICKSHAPES[2:]]
        ins.append(('QuickShapes', qs_acts))   # the preset-shape gallery beyond Rectangle/Ellipse
        # Contact-details submenu: drops a text frame showing a field from Site Properties
        contact_acts = [self.act(lbl, lambda _=False, fk=fld: self.insert_contact(fk), None, None)
                        for fld, lbl in (('name', 'Author / Name'), ('email', 'Email'), ('phone', 'Phone'),
                                         ('address', 'Address'), ('website', 'Website'), ('all', 'All contact details'))]
        menu('&Insert', [a['newpage'], a['pagenum'], a['placepdf'],
                         self.act('Picture from &Library…', lambda: self.picture_from_library(), None,
                                  ['insert-image', 'image-x-generic', 'folder-pictures']),
                         self.act('Fill with &Placeholder Text', lambda: self.fill_placeholder_text(), 'F5',
                                  ['insert-text', 'text-field', 'edit-paste']), None] + ins + [None,
                         self.act('&Asset…', lambda: self.insert_asset_dialog(), None, ['insert-object', 'star-shape', 'shapes']),
                         self.act('&Chart…', lambda: self.chart_dialog(), None, ['office-chart-bar', 'x-office-spreadsheet', 'view-statistics']),
                         self.act('&QR Code…', lambda: self.qr_dialog(), None, ['view-barcode-qr', 'insert-barcode', 'view-barcode']),
                         self.act('Calendar…', lambda: self.calendar_wizard(), None, ['view-calendar', 'office-calendar', 'x-office-calendar']),
                         self.act('Mail Merge…', lambda: self.mail_merge(), None, ['mail-send', 'document-send', 'mail-message-new']), None,
                         self.act('&Table of Contents…', lambda: self.insert_toc(), None, ['view-list-text', 'format-list-ordered', 'view-list-tree']),
                         self.act('&Update Table of Contents', lambda: self.update_toc(), None, ['view-refresh', 'reload'])])
        list_sub = [a['list_disc'], a['list_circle'], a['list_square'], None,
                    a['list_decimal'], a['list_loweralpha'], a['list_upperalpha'],
                    a['list_lowerroman'], a['list_upperroman'], None, a['list_none']]
        style_acts = [self.act(n, lambda _=False, n=n: self.apply_text_style(n), None, None) for n in TEXT_STYLE_PRESETS]
        menu('F&ormat', [a['bold'], a['italic'], a['underline'], None, a['aleft'], a['acenter'], a['aright'], a['ajust'],
                         None, ('Text Styles', style_acts), ('Lists / Bullets', list_sub),
                         self.act('C&haracter…', lambda: self.character_dialog(), None,
                                  ['format-text-character', 'format-font-size-more', 'preferences-desktop-font']),
                         self.act('Text Frame &Columns…', lambda: self.text_columns_dialog(), None,
                                  ['view-split-left-right', 'format-text-columns', 'view-column']),
                         self.act('Auto&flow Text', lambda: self.autoflow_text(), None,
                                  ['format-text-flow', 'insert-link', 'go-next']), None,
                         self.act('Colour &Scheme…', lambda: self.scheme_dialog(), None, ['preferences-desktop-color', 'color-management', 'gtk-select-color']),
                         self.act('&Replace Colour…', lambda: self.replace_colour_dialog(), None, ['color-picker', 'gtk-select-color', 'preferences-desktop-color']),
                         self.act('&Picture Fill…', lambda: self.bitmap_fill_dialog(), None, ['insert-image', 'fill-color', 'view-preview']),
                         self.act('Remove Picture Fill', lambda: self.clear_fill_image(), None, None),
                         None,
                         self.act('&Cutout Studio…', lambda: self.cutout_studio(), None,
                                  ['edit-cut', 'tools-wizard', 'image-crop']),
                         self.act('Photo&Lab…', lambda: self.open_photolab(), None,
                                  ['adjustlevels', 'image-adjust', 'tools-wizard']),
                         None,
                         self.act('&Transparency Gradient…', lambda: self.transparency_gradient_dialog(), None,
                                  ['fill-gradient-linear', 'color-gradient', 'adjustcurves']),
                         self.act('Remove Transparency Gradient', lambda: self.remove_transparency_gradient(), None, None),
                         None,
                         self.act('Chec&k Spelling…', lambda: self.spell_dialog(), 'F7', ['tools-check-spelling', 'gtk-spell-check']),
                         a['pageprops']])
        al = [self.act(n, lambda _=False, k=k: self.align(k), None, ic) for k, n, ic in (
            ('left', 'Align Left Edges', 'align-horizontal-left'), ('hcenter', 'Align Centres Horizontally', 'align-horizontal-center'),
            ('right', 'Align Right Edges', 'align-horizontal-right'), ('top', 'Align Top Edges', 'align-vertical-top'),
            ('vcenter', 'Align Middles Vertically', 'align-vertical-center'), ('bottom', 'Align Bottom Edges', 'align-vertical-bottom'),
            ('page', 'Centre on Page Horizontally', 'align-horizontal-center'))]
        al += [None,
               self.act('Space Evenly Across', lambda: self.distribute('h'), None, ['distribute-horizontal-center', 'align-horizontal-center']),
               self.act('Space Evenly Down', lambda: self.distribute('v'), None, ['distribute-vertical-center', 'align-vertical-center'])]
        self.a['lock'] = self.act('&Lock / Unlock', self.toggle_lock, 'Ctrl+L', ['object-locked', 'lock'])
        self.a['group'] = self.act('&Group', self.group_sel, 'Ctrl+G', ['object-group', 'merge'])
        self.a['ungroup'] = self.act('&Ungroup', self.ungroup_sel, 'Ctrl+Shift+G', ['object-ungroup', 'split'])
        self.a['tomaster'] = self.act('Move Repeated Objects to &Master Page…', self.move_common_to_master, None, ['document-multiple', 'edit-copy'])
        menu('&Arrange', [a['front'], a['fwd'], a['back1'], a['back'], None, ('Align', al), None,
                          self.a['group'], self.a['ungroup'], None, self.a['lock'], None, self.a['tomaster']])
        # Export to PDF sits on the menu bar as a clickable item (text, no icon).
        mb.addAction(self.act('Export PDF…', self.export_pdf, 'Ctrl+E', None))
        mb.addAction(self.act('Export eBook…', self.export_ebook, None, None))
        self.a['seo_page'] = self.act('&This Page’s SEO…', self.seo_dialog, None, ['text-html', 'find', 'edit-find'])
        self.a['seo_page'].setToolTip('Search-engine title, description, focus keyword and social preview for this page')
        self.a['seo_site'] = self.act('&Site-wide SEO…', self.site_seo_dialog, None, ['configure', 'preferences-system'])
        self.a['seo_site'].setToolTip('Base web address, default social image, Twitter handle and organisation details')
        self.a['seo_auto'] = self.act('&Auto-generate SEO for all pages…', self.auto_seo, None, ['tools-wizard', 'system-run', 'text-html'])
        self.a['seo_auto'].setToolTip('Fill in titles, descriptions and keywords for every page automatically, then publish')
        self.a['htmlview'] = self.act('View &HTML', self.toggle_html_view, None, ['text-html', 'code-context', 'view-source'], checkable=True)
        self.a['htmlview'].setToolTip('Show the HTML source of this page (toggle)')
        self.a['update'] = self.act('Update Available', self.install_update, None, ['system-software-update', 'update-none', 'download'])
        self.a['update'].setVisible(False)
        self.a['checkupdate'] = self.act('Check for &Updates…', lambda: self.check_updates(quiet=False), None, ['system-software-update', 'view-refresh'])
        self.a['quickstart'] = self.act('&Quick Start Guide', self.open_quickstart, None, ['help-contents', 'system-help', 'help-browser'])
        self.a['userguide'] = self.act('&User Guide', self.open_manual, None, ['help-contents', 'help-browser', 'x-office-document'])
        self.a['welcome'] = self.act('&Welcome Screen…', self.startup, None, ['go-home', 'user-home', 'window-new'])
        self.a['welcome'].setToolTip('Open the Startup Assistant — tick “Show this when PAGEdesigner opens” to see it on every launch')
        self.a['updatesettings'] = self.act('&Settings…', self.update_settings, None, ['configure', 'preferences-system'])
        self.a['donate'] = self.act('&Buy Me a Coffee  ☕', lambda: open_external('https://buymeacoffee.com/IryQXWM5Id'),
                                    None, ['help-donate', 'emblem-favorite', 'face-smile-big'])
        self.a['donate'].setToolTip('Enjoying PAGEdesigner? Buy its maker a coffee — opens buymeacoffee.com in your browser')
        menu('&Help', [self.a['welcome'], None, self.a['userguide'], self.a['quickstart'], None, self.a['update'], self.a['checkupdate'], self.a['updatesettings'], None, a['about'], None, self.a['donate']])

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
        for k in ('new', 'open', 'save', None, 'undo', 'redo', None, 'cut', 'copy', 'paste', None, 'update'):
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
        ss = QAction(ticon(['view-list-tree', 'gnumeric-object-matrix', 'view-sort-ascending'], '⊞'), 'Pages', self)
        ss.setToolTip('Pages — show the Pages panel'); ss.triggered.connect(self.show_site_structure)
        ins.addAction(ss); ins.widgetForAction(ss).setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        ins.addSeparator()
        for k in ('aleft', 'acenter', 'aright'): ins.addAction(self.a[k])
        coffee = QAction(ticon(['help-donate', 'emblem-favorite', 'face-smile-big'], '☕'), 'Buy Me a Coffee', self)
        coffee.setToolTip('Insert a “Buy me a coffee” button, matched to the site palette (asks for your page link the first time)')
        coffee.triggered.connect(self.insert_coffee_button); self.a['coffee'] = coffee
        self.addToolBar(Qt.TopToolBarArea, ins)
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
            if tid in WEB_TOOLS: continue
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
        # Companion "just a…" apps — the family's image editor (PAINT) and website maker.
        photo = QToolBar('Apps'); photo.setObjectName('apps'); photo.setIconSize(QSize(20, 20))
        for label, cmd, icons, glyph in (
                ('Edit in PAINTcanvas', 'paint', ['draw-brush', 'krita', 'applications-graphics'], '🖌'),
                ('WEBcreator', 'webcreator', ['applications-internet', 'internet-web-browser'], '🌐')):
            nm = 'PAINTcanvas' if cmd == 'paint' else 'WEBcreator'
            pa = QAction(ticon(icons, glyph), label, self)
            pa.setToolTip('Edit the selected picture in just a… PAINTcanvas' if cmd == 'paint' else f'Open just a… {nm}')
            pa.triggered.connect((lambda _=False: self.edit_in_paint()) if cmd == 'paint'
                                 else (lambda _=False, c=cmd, n=nm: self.launch_app(c, n)))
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
            ('crop', 'Crop Picture (dialog)', ['transform-crop', 'image-crop'], '⌗',
             'Click a picture, then drag out the part you want to keep.'),
            ('cropsq', 'Square Crop', ['transform-crop', 'image-crop'], '⊡',
             'Click a picture, then drag the edge/corner handles on the page to crop it non-destructively. Shift-drag for irregular (free) crop.'),
            ('cropshape', 'Crop to Shape', ['image-crop', 'draw-path'], '◈',
             'Select a picture and an overlapping shape, then pick this tool to clip the picture to the shape.'),
            ('fill', 'Fill Tool', ['fill-color', 'color-gradient', 'fill-gradient-linear'], '◧',
             'Drag across an object to set its gradient fill path. Drag the start/end handles to adjust.'),
            ('transp', 'Transparency Tool', ['fill-gradient-linear', 'color-gradient'], '◪',
             'Drag across an object to set a transparency path (solid → clear). Drag the handles to adjust.')):
            a = QAction(ticon(names, glyph), label, self); a.setCheckable(True); a.setToolTip(f'{label}\n{tip}')
            a.triggered.connect(lambda _=False, tid=tid: self.set_tool(tid))
            self.tool_group.addAction(a); tt.addAction(a); self.tool_actions[tid] = a
        for name, glyph in (('Node Edit', '✎'), ('Pen / Curve', '✐')):
            pt = QAction(ticon([], glyph), name, self); pt.setToolTip(f'{name} — not available in this clone yet')
            pt.triggered.connect(lambda _=False, n=name: self.hint(f'The {n} tool isn’t available in this clone yet.')); tt.addAction(pt)
        # The Insert-menu entries that aren't drawing tools, as icons at the foot of the rail.
        tt.addSeparator()
        blist = QAction(list_icon(), 'Bulleted List', self)
        blist.setToolTip('Bulleted List\nAdd a bulleted list to the page'); blist.triggered.connect(self.insert_bullet_list)
        tt.addAction(blist); self.a['blist'] = blist
        addbtn = QAction(add_button_icon(), 'Add Button', self)
        addbtn.setToolTip('Add Button\nDrop a ready-made button at the centre of the page'); addbtn.triggered.connect(self.insert_blank_button)
        self.a['addbtn'] = addbtn
        tt.addSeparator()
        tt.addAction(self.a['newpage'])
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
        u = self.site.get('units', 'px')
        self.pos_label.setText(f'X {fmt_unit(sp.x(), u):>7}  Y {fmt_unit(sp.y(), u):>7} {u}')
        self.rx.mouse, self.ry.mouse = sp.x(), sp.y(); self.rx.update(); self.ry.update()

    def update_rulers(self):
        self.rx.update(); self.ry.update()

    # -- interactive ruler guides (drag-from-ruler / move / delete). The list
    # mutations are factored out here so they can be unit-tested without a mouse.
    def _guides(self):
        g = self.site.setdefault('guides', {'v': [], 'h': []})
        g.setdefault('v', []); g.setdefault('h', [])
        return g

    def add_guide(self, axis, val):
        """Add a vertical ('v') guide at scene-x=val, or horizontal ('h') at scene-y=val.
        Returns the new guide's index in its list."""
        lst = self._guides()[axis]
        lst.append(round(float(val), 1))
        return len(lst) - 1

    def move_guide(self, axis, idx, val):
        """Relocate guide #idx on the given axis to scene coordinate val."""
        self._guides()[axis][idx] = round(float(val), 1)

    def delete_guide(self, axis, idx):
        """Remove guide #idx on the given axis."""
        del self._guides()[axis][idx]

    def set_units(self, unit):
        """Set the document ruler unit and persist the choice (QSettings)."""
        if unit not in UNITS: return
        self.site['units'] = unit
        self.settings.setValue('units', unit)
        self.update_rulers()
        if self.view.drag is None: self.set_pos_label(QPointF(0, 0))
        self.update_hint()

    # ------------------------------------------------------------ Studio
    def dock(self, title, widget, name):
        d = QDockWidget(title, self); d.setObjectName(name)
        # The panel is set directly (NOT wrapped in a scroll area): list panels like
        # Assets reflow/resize their own thumbnails as the dock widens, which a wrapper
        # was preventing. The dock still shrinks because the tab bar now has a small
        # minimum (scroll buttons) — see flatten_dock_tabs. A small floor keeps controls
        # usable; narrower than that, the ◀ ▶ tabs scroll.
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
               # Hide Qt's OWN scroll buttons (the boxed < > pair it parks at one end when a
               # dock tab bar overflows). We draw our own ◀ / ▶ TriangleButtons instead — one
               # before the first tab and one after the last — matching the left Assets bar.
               # (Those are QAbstractButtons, not QToolButtons, so this rule doesn't touch them.)
               'QTabBar QToolButton{width:0px;height:0px;border:none;margin:0;padding:0;}'
               # the real lever: collapse the SCROLLER (the strip holding Qt's < > buttons) to 0.
               'QTabBar::scroller{width:0px;}')
        docks = self.findChildren(QDockWidget)
        for tb in self.findChildren(QTabBar):
            tb.setStyleSheet(css)
            tb.setElideMode(Qt.ElideNone)   # keep the full tab name; scroll to the hidden ones
            tb.setExpanding(False)
            self._label_blank_tabs(tb)
            # Is this a tab bar living INSIDE a panel (e.g. Assets' Browse/Open), or the
            # QMainWindow-managed dock tab bar for the right studio group?
            in_panel = any(d.isAncestorOf(tb) for d in docks)
            if in_panel:
                # Normal layout honours minimumWidth, so our hand-drawn ◀ ▶ arrows work —
                # this is the left Assets bar the user likes.
                tb.setUsesScrollButtons(False)
                tb.setMinimumWidth(40)
                self._add_tabbar_arrows(tb)
            else:
                # The dock tab bar is sized by the dock layout using its minimumSizeHint,
                # which with no scroll buttons is the FULL width of every tab — that is what
                # pins the right panel open and won't let it shrink. Enabling scroll buttons
                # gives it a small minimum (panel drags narrow) and Qt scrolls the tabs,
                # styled flat as ◀ ▶ by the CSS above.
                tb.setUsesScrollButtons(True)
                tb.setMinimumWidth(40)
                self._add_tabbar_arrows(tb)   # same hand-drawn ◀ ▶ triangles as the left bar
                self._setup_adaptive_tabs(tb)  # drop to icon-only when the text no longer fits

    # map a tab's display text → the dock objectName used by dock_tab_icon()
    _TAB_ICON_KEYS = {
        'Pages': 'site', 'Colour': 'colour', 'Swatches': 'swatches', 'Line': 'line',
        'Transparency': 'transparency', 'Transform': 'transform', 'Layers': 'layers',
        'Fonts': 'fonts', 'Text Styles': 'textstyles', 'Paragraph': 'paragraph',
        'Align': 'align', 'Schemes': 'schemes', 'Preflight': 'preflighttab', 'Arrange': 'arrange',
    }

    def _setup_adaptive_tabs(self, tb):
        """Give each right-studio dock tab a representative icon and, by filtering the bar's
        QEvent.Resize, switch the WHOLE bar to ICON-ONLY the moment the full text labels no
        longer fit — so every tab stays visible instead of overflowing. When even the icons
        don't fit, the bar's scroll affordance (the ◀ ▶ arrows) takes over. Full name = tooltip."""
        if getattr(tb, '_adaptive', False): return
        tb._adaptive = True
        # Remember each tab's full text, attach its icon, keep the text as the tooltip.
        tb._full_text = {}
        for i in range(tb.count()):
            t = tb.tabText(i).strip()
            tb._full_text[i] = t
            if not tb.tabToolTip(i).strip(): tb.setTabToolTip(i, t)
            key = self._TAB_ICON_KEYS.get(t)
            if key:
                ic = dock_tab_icon(key)
                if not ic.isNull(): tb.setTabIcon(i, ic)
        tb._icon_only = None

        def text_fits():
            # Width the bar WOULD want with full text vs. the width it has.
            total = 0
            for i in range(tb.count()):
                total += tb.fontMetrics().horizontalAdvance(tb._full_text.get(i, tb.tabText(i))) + 52
            return total <= tb.width()

        def apply():
            # (re)label every tab, syncing current icons in case the title was relabelled later
            for i in range(tb.count()):
                t = tb.tabText(i).strip() or tb._full_text.get(i, '')
                if t and t != '●':
                    tb._full_text[i] = t
                    if not tb.tabToolTip(i).strip(): tb.setTabToolTip(i, t)
                    key = self._TAB_ICON_KEYS.get(t)
                    if key and tb.tabIcon(i).isNull():
                        ic = dock_tab_icon(key)
                        if not ic.isNull(): tb.setTabIcon(i, ic)
            want_icon = not text_fits()
            if want_icon == tb._icon_only: return
            tb._icon_only = want_icon
            for i in range(tb.count()):
                has_icon = not tb.tabIcon(i).isNull()
                if want_icon and has_icon:
                    tb.setTabText(i, '')          # icon-only: hide the text, keep the icon + tooltip
                else:
                    tb.setTabText(i, tb._full_text.get(i, ''))

        tb._apply_adaptive = apply
        # Re-evaluate on every resize of this bar (via an event filter on the bar itself —
        # a dedicated single-purpose QObject so it doesn't collide with the main window's
        # auto-hide eventFilter), and once now.
        tb._adaptive_watch = _AdaptiveTabWatcher(tb, apply)
        tb.installEventFilter(tb._adaptive_watch)
        QTimer.singleShot(0, apply)

    def _label_blank_tabs(self, tb):
        """A tabified dock whose title was blanked (to hide its untabbed title bar) shows
        up here as an empty tab — rendered as a featureless highlighted block ('the blue
        square'). Give any blank tab a readable label so the row reads as normal tabs."""
        for i in range(tb.count()):
            if not tb.tabText(i).strip():
                tip = tb.tabToolTip(i).strip()
                tb.setTabText(i, tip or 'Pages')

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
        appear in every font picker — and remember their family names for the Fonts panel.
        These are the open-licence (SIL OFL / Apache) faces Serif's packages bundled, so
        they travel with the app even on a machine that doesn't have them installed."""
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
        # Its contents ARE committed now (assets/fonts/just-a-fonts) and the
        # installer puts them in just-a-licensed/ — this stays because the
        # folder is still a place to drop a face without reinstalling.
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
        'My fonts' A–Z). Group bodies build lazily on first expand, so a large library
        (hundreds of faces) doesn't slow startup."""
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

        uf = getattr(self, 'user_fonts', None) or []
        allf, seen = [], set()
        for fam in list(getattr(self, 'bundled_fonts', None) or []) + list(uf):
            if fam not in seen:
                seen.add(fam); allf.append(fam)
        # Group by style (FontManager-style): Sans / Serif / Script / Display / …
        groups = [(cat, fams) for cat, fams in group_fonts_by_style(allf).items()]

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
            toggle(i == 0)   # label + open the first group only
        # flat filtered results holder (shown only while filtering)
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
        # Per-page master assignment (A/B/C… identifiers) and a Promote control bar.
        arow = QHBoxLayout(); arow.setContentsMargins(0, 2, 0, 0); arow.setSpacing(5)
        arow.addWidget(QLabel('This page uses:'))
        self.master_assign = QComboBox()
        self.master_assign.setToolTip('Choose which master page this page (or the selected pages) uses.')
        self.master_assign.activated.connect(self._assign_master_from_combo)
        arow.addWidget(self.master_assign, 1)
        sl.addLayout(arow)
        mbar = QToolBar(); mbar.setIconSize(QSize(16, 16))
        mbar.addAction(self.act('Apply to all pages', self.assign_master_all, None, ['edit-copy', 'document-multiple']))
        mbar.addAction(self.act('Apply to odd pages', lambda: self.assign_master_parity('odd'), None, None))
        mbar.addAction(self.act('Apply to even pages', lambda: self.assign_master_parity('even'), None, None))
        mbar.addAction(self.act('Promote page objects to master', self.promote_to_master, None, ['go-up', 'document-export']))
        sl.addWidget(mbar)
        self.d_site = self.dock('Pages', sw, 'site')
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
        spb = QPushButton('Add spot colour…')
        spb.setToolTip('Name the current mixer colour as a named spot colour (stored with CMYK for print hand-off).')
        spb.clicked.connect(self.add_spot_colour); cl.addWidget(spb)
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
        self.col_mode = QComboBox(); self.col_mode.addItems(['RGB', 'HSL', 'CMYK']); self.col_mode.currentIndexChanged.connect(self.col_mode_changed)
        crow.addStretch(); crow.addWidget(self.col_mode); co.addLayout(crow)
        self.col_labels, self.col_sliders, self.col_spins = [], [], []
        cgrid = QGridLayout(); cgrid.setSpacing(5)
        for r in range(4):   # 4 rows: RGB/HSL use the first three; CMYK uses all four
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

        # Fonts — bundled + "My fonts" (your own installed faces); collapsible groups,
        # built lazily, with a type-to-filter box (PagePlus's "Fonts" studio tab).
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
        for i, (fk, lbl) in enumerate((('all', 'All'), ('pictures', 'Pictures'), ('graphics', 'Graphics'), ('clipart', 'Clip Art'), ('library', 'Library'))):
            b = QToolButton(); b.setText(lbl); b.setCheckable(True); b.setChecked(fk == 'all'); b.setToolButtonStyle(Qt.ToolButtonTextOnly)
            if fk == 'library':
                b.setToolTip('Browse your stock-photo library — double-click or drag a photo onto the page')
            if fk == 'clipart':
                b.setToolTip('Built-in clip art — certificate decor and seasonal motifs; double-click or drag one onto the page')
            b.clicked.connect(lambda _=False, fk=fk: self._set_asset_filter(fk))
            self.asset_cat_group.addButton(b, i); crow.addWidget(b)
        crow.addStretch(); al.addLayout(crow)
        # Stock-library category chooser — only shown in 'Library' mode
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

        # Right side: Colour sits on top; below it, one tabbed group — the original
        # studio (Site / Swatches / Line / Transparency / Transform / Layers) that you
        # switch with its tabs, defaulting to Site.
        self.setTabPosition(Qt.RightDockWidgetArea, QTabWidget.North)
        self.splitDockWidget(self.d_colour, self.d_site, Qt.Vertical)
        for d in (self.d_swatch, self.d_line, self.d_trans, self.d_xform, self.d_layers, self.d_fonts):
            self.tabifyDockWidget(self.d_site, d)
            # Suppress each panel's own title strip: the tab above it already names the panel,
            # so the in-panel title is redundant. windowTitle is kept so the TAB stays labelled.
            d.setTitleBarWidget(QWidget())
        # Assets lives on the left, as a flyout tab, like Serif's Assets studio.
        self.addDockWidget(Qt.LeftDockWidgetArea, self.d_assets)
        self.d_colour.raise_(); self.d_site.raise_()
        self.resizeDocks([self.d_colour, self.d_site], [320, 410], Qt.Vertical)
        self.resizeDocks([self.d_assets], [196], Qt.Horizontal)  # two columns; narrow for one
        # Open the right studio at a sensible width (not pinned wide to show all 7 tab labels).
        # The tab bar scrolls (◀ ▶) when narrowed; drag the splitter to resize, like the left.
        self.resizeDocks([self.d_site], [280], Qt.Horizontal)
        self.view_menu.addSeparator()
        sm = self.view_menu.addMenu('Studio'); self._studio_menu = sm
        for d, lbl in ((self.d_site, 'Pages'), (self.d_assets, 'Assets'), (self.d_swatch, 'Swatches'),
                       (self.d_colour, 'Colour'), (self.d_line, 'Line'), (self.d_trans, 'Transparency'),
                       (self.d_xform, 'Transform'), (self.d_layers, 'Layers'), (self.d_fonts, 'Fonts')):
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
        self.build_x9_studio()
        self.build_autohide()

    def build_x9_studio(self):
        """The PagePlus X9 right-hand Studio tabs that most logic already backs:
        Schemes, Text Styles, Paragraph, Align (with Space Evenly), and Preflight.
        Each is a QDockWidget tabified into the right studio group."""
        # ---- Schemes tab (swatch-strip list; clicking re-colours the publication) ----
        schw = QWidget(); scl = QVBoxLayout(schw); scl.setContentsMargins(6, 10, 6, 6); scl.setSpacing(6)
        scl.addWidget(QLabel('<b>Colour schemes</b>'))
        scl.addWidget(QLabel('<span style="color:gray">Click a scheme to re-colour the whole publication.</span>'))
        self.schemes_list = QListWidget(); self._plainify(self.schemes_list); self._enable_hdrag(self.schemes_list)
        self.schemes_list.itemClicked.connect(self._apply_scheme_from_tab)
        scl.addWidget(self.schemes_list, 1)
        edit_sch = QPushButton('Edit scheme colours…'); edit_sch.clicked.connect(self.scheme_dialog)
        scl.addWidget(edit_sch)
        self.d_schemes = self.dock('Schemes', schw, 'schemes'); self.d_schemes.setTitleBarWidget(QWidget())

        # ---- Text Styles tab ----
        tsw = QWidget(); tsl = QVBoxLayout(tsw); tsl.setContentsMargins(6, 10, 6, 6); tsl.setSpacing(6)
        tsl.addWidget(QLabel('<b>Text styles</b>'))
        self.styles_list = QListWidget(); self._plainify(self.styles_list); self._enable_hdrag(self.styles_list)
        for n in TEXT_STYLE_PRESETS: self.styles_list.addItem(QListWidgetItem(n))
        self.styles_list.itemDoubleClicked.connect(lambda it: self.apply_text_style(it.text()))
        self.styles_list.setToolTip('Double-click a style to apply it to the selected text / frame.')
        tsl.addWidget(self.styles_list, 1)
        apply_st = QPushButton('Apply to selection'); apply_st.clicked.connect(
            lambda: self.styles_list.currentItem() and self.apply_text_style(self.styles_list.currentItem().text()))
        tsl.addWidget(apply_st)
        self.d_styles = self.dock('Text Styles', tsw, 'textstyles'); self.d_styles.setTitleBarWidget(QWidget())

        # ---- Paragraph tab ----
        pw = QWidget(); pfl = QFormLayout(pw); pfl.setContentsMargins(8, 14, 8, 8); pfl.setVerticalSpacing(10)
        self.para_align = QComboBox(); self.para_align.addItems(['Left', 'Centre', 'Right', 'Justify'])
        self.para_align.activated.connect(lambda i: self.set_prop('align', ['left', 'center', 'right', 'justify'][i]))
        pfl.addRow('Alignment:', self.para_align)
        self.para_lh = QDoubleSpinBox(); self.para_lh.setRange(0.8, 4.0); self.para_lh.setSingleStep(0.05); self.para_lh.setValue(1.4)
        self.para_lh.valueChanged.connect(lambda v: self.set_prop('lh', round(v, 2)))
        pfl.addRow('Line spacing:', self.para_lh)
        self.para_after = QDoubleSpinBox(); self.para_after.setRange(0.0, 3.0); self.para_after.setSingleStep(0.1); self.para_after.setValue(0.6)
        self.para_after.setToolTip('Gap after each paragraph, as a fraction of the text size.')
        self.para_after.valueChanged.connect(lambda v: self.set_prop('pgap', round(v, 2)))
        pfl.addRow('Space after (×size):', self.para_after)
        self.para_snap = QCheckBox('Align to baseline grid')
        self.para_snap.toggled.connect(lambda v: self.set_prop('snapbaseline', bool(v)))
        pfl.addRow('', self.para_snap)
        self.para_hyphen = QCheckBox('Auto-hyphenate')
        self.para_hyphen.toggled.connect(lambda v: self.set_prop('hyphenate', bool(v)))
        pfl.addRow('', self.para_hyphen)
        self.d_para = self.dock('Paragraph', pw, 'paragraph'); self.d_para.setTitleBarWidget(QWidget())

        # ---- Align tab (align + Space Evenly / distribute) ----
        aw = QWidget(); avl = QVBoxLayout(aw); avl.setContentsMargins(8, 12, 8, 8); avl.setSpacing(8)
        avl.addWidget(QLabel('<b>Align</b>'))
        ag = QGridLayout(); ag.setSpacing(4)
        for i, (k, lbl, ic) in enumerate((
                ('left', 'Left edges', 'align-horizontal-left'), ('hcenter', 'Centres (H)', 'align-horizontal-center'),
                ('right', 'Right edges', 'align-horizontal-right'), ('top', 'Top edges', 'align-vertical-top'),
                ('vcenter', 'Middles (V)', 'align-vertical-center'), ('bottom', 'Bottom edges', 'align-vertical-bottom'))):
            b = QToolButton(); b.setIcon(ticon([ic], '≡')); b.setToolTip(lbl); b.setAutoRaise(True)
            b.clicked.connect(lambda _=False, k=k: self.align(k)); ag.addWidget(b, i // 3, i % 3)
        avl.addLayout(ag)
        avl.addWidget(QLabel('<b>Space evenly</b>'))
        dr = QHBoxLayout()
        bx = QPushButton(ticon(['distribute-horizontal-center', 'align-horizontal-center'], '↔'), ' Across')
        bx.setToolTip('Space the selected objects evenly across (equal horizontal gaps)')
        bx.clicked.connect(lambda: self.distribute('h')); dr.addWidget(bx)
        by = QPushButton(ticon(['distribute-vertical-center', 'align-vertical-center'], '↕'), ' Down')
        by.setToolTip('Space the selected objects evenly down (equal vertical gaps)')
        by.clicked.connect(lambda: self.distribute('v')); dr.addWidget(by)
        avl.addLayout(dr)
        cp = QPushButton('Centre on page'); cp.clicked.connect(lambda: self.align('page')); avl.addWidget(cp)
        avl.addStretch()
        self.d_align = self.dock('Align', aw, 'align'); self.d_align.setTitleBarWidget(QWidget())

        # ---- Preflight tab (dockable results list + Check / Locate / Fix) ----
        prw = QWidget(); prl = QVBoxLayout(prw); prl.setContentsMargins(6, 10, 6, 6); prl.setSpacing(6)
        prl.addWidget(QLabel('<b>Preflight</b>'))
        orow = QHBoxLayout(); orow.addWidget(QLabel('For:'))
        self.preflight_target = QComboBox(); self.preflight_target.addItems(['Print / PDF', 'eBook / EPUB'])
        orow.addWidget(self.preflight_target, 1); prl.addLayout(orow)
        self.preflight_list = QListWidget(); self._plainify(self.preflight_list)
        self.preflight_list.itemDoubleClicked.connect(self._preflight_locate)
        prl.addWidget(self.preflight_list, 1)
        prbtn = QHBoxLayout()
        b_chk = QPushButton('Check'); b_chk.clicked.connect(self.run_preflight_tab); prbtn.addWidget(b_chk)
        b_loc = QPushButton('Locate'); b_loc.clicked.connect(lambda: self._preflight_locate(self.preflight_list.currentItem())); prbtn.addWidget(b_loc)
        prl.addLayout(prbtn)
        self.d_preflight = self.dock('Preflight', prw, 'preflighttab'); self.d_preflight.setTitleBarWidget(QWidget())

        # Tabify the new docks into the right studio group and register View-menu toggles.
        new_docks = [self.d_schemes, self.d_styles, self.d_para, self.d_align, self.d_preflight]
        for d in new_docks:
            self.tabifyDockWidget(self.d_site, d)
        self.d_site.raise_()
        sm = getattr(self, '_studio_menu', None)
        if sm is not None:
            sm.addSeparator()
            for d, lbl in ((self.d_schemes, 'Schemes'), (self.d_styles, 'Text Styles'),
                           (self.d_para, 'Paragraph'), (self.d_align, 'Align'), (self.d_preflight, 'Preflight')):
                a = d.toggleViewAction(); a.setText(lbl); sm.addAction(a)
        self._x9_docks = new_docks
        self.refresh_schemes_tab()

    def refresh_schemes_tab(self):
        """Populate the Schemes tab with swatch-strip previews of the offered schemes."""
        if not hasattr(self, 'schemes_list'): return
        self.schemes_list.clear()
        try:
            offered = doc_schemes(self.site)
        except Exception:
            offered = dict(BUILTIN_SCHEMES)
        from PySide6.QtGui import QPainter as _QP
        for nm, cols in offered.items():
            cols = [c for c in cols if norm_hex(c)][:6]
            if not cols: continue
            it = QListWidgetItem('  ' + nm); it.setData(Qt.UserRole, nm)
            pm = QPixmap(72, 18); pm.fill(Qt.transparent)
            pr = _QP(pm)
            for i, c in enumerate(cols): pr.fillRect(i * 12, 0, 12, 18, QColor(c))
            pr.end(); it.setIcon(QIcon(pm))
            self.schemes_list.addItem(it)

    def _apply_scheme_from_tab(self, it):
        nm = it.data(Qt.UserRole)
        if not nm: return
        cols = None
        try:
            cols = doc_schemes(self.site).get(nm)
        except Exception:
            cols = None
        if not cols: cols = BUILTIN_SCHEMES.get(nm)
        if cols:
            self.commit(); apply_scheme(self.site, cols, nm); self.refresh()
            self.hint(f'Applied the “{nm}” colour scheme to the whole publication.')
        else:
            self.scheme_dialog()

    def run_preflight_tab(self):
        """Populate the Preflight dock list. Reuses preflight_issues() if present, else a
        small built-in set of common DTP checks."""
        self.preflight_list.clear()
        issues = []
        try:
            issues = self.preflight_issues() if hasattr(self, 'preflight_issues') else []
        except Exception:
            issues = []
        if not issues:
            issues = self._basic_preflight()
        if not issues:
            self.preflight_list.addItem(QListWidgetItem('✓ No problems found.'))
            return
        for msg, oid, pid in issues:
            it = QListWidgetItem('⚠ ' + msg)
            it.setData(Qt.UserRole, (oid, pid)); self.preflight_list.addItem(it)

    def _basic_preflight(self):
        """Lightweight preflight: empty picture frames, off-page objects, missing text.
        Returns (message, object_id, page_id) tuples."""
        out = []
        for p in self.site['pages']:
            W = self.site['width']; Hh = p.get('height') or self.site['height']
            for o in p.get('objects', []):
                if o.get('type') == 'picture' and not o.get('src'):
                    out.append((f"Empty picture frame on “{p['title']}”.", o['id'], p['id']))
                if o['x'] + o['w'] < 0 or o['y'] + o['h'] < 0 or o['x'] > W or o['y'] > Hh:
                    out.append((f"Object off the page on “{p['title']}”.", o['id'], p['id']))
                if o.get('type') == 'text' and o.get('flow_next') and o.get('_overflow'):
                    out.append((f"Text overflow on “{p['title']}”.", o['id'], p['id']))
        return out

    def _preflight_locate(self, it):
        if not it: return
        data = it.data(Qt.UserRole)
        if not data: return
        oid, pid = data
        if pid and pid != self.cur_page:
            self.cur_page = pid; self.edit_master = None; self.refresh()
        if oid:
            self.select([oid])
            its = self.sel_items()
            if its: self.view.centerOn(its[0])

    def build_autohide(self):
        """Wire the pinnable auto-hide helper to each side, add the pin buttons and View-menu
        toggles. Default is BOTH SIDES PINNED, so nothing collapses and the window is byte-identical
        to before — the strips/animations only ever appear once a side is unpinned."""
        left_docks = [self.d_assets]
        right_docks = [self.d_colour, self.d_site, self.d_swatch, self.d_line,
                       self.d_trans, self.d_xform, self.d_layers, self.d_fonts,
                       self.d_schemes, self.d_styles, self.d_para, self.d_align, self.d_preflight]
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

    def toggle_booklet(self):
        if self.editor: self.finish_edit()
        self.booklet = not self.booklet
        self.a['booklet'].setChecked(self.booklet)
        self.sel = []
        self.rebuild_scene()
        if self.booklet:
            self.view.fitInView(self.view.scene().sceneRect(), Qt.KeepAspectRatio)
            self.view.zoom = self.view.transform().m11()
        else:
            self.view.set_zoom(1.0)
        self.schedule_ui()

    def edit_page_from_booklet(self, idx):
        """Leave booklet view and open page `idx` for single-page editing."""
        if 0 <= idx < len(self.site['pages']):
            self.cur_page = self.site['pages'][idx]['id']
        self.booklet = False; self.a['booklet'].setChecked(False)
        self.rebuild_scene(); self.view.set_zoom(1.0); self.schedule_ui()

    def rebuild_booklet(self):
        """Lay every page out as facing-page spreads: page 1 alone (cover, on the
        right), then pairs 2-3, 4-5 … Each page is a rendered pixmap; double-click
        one to edit it. Read-only overview, so no ObjItems."""
        from PySide6.QtWidgets import QGraphicsPixmapItem
        sc = self.view.scene(); sc.clear(); self.items = {}
        self._booklet_rects = []
        pages = self.site['pages']; W = self.site['width']
        GAP_Y, SHADOW = 70, 7
        # group into spreads (reading order): [0] alone, then [1,2],[3,4],…
        spreads = [[0]] if pages else []
        i = 1
        while i < len(pages):
            spreads.append([i, i + 1] if i + 1 < len(pages) else [i]); i += 2
        y, max_right = 0.0, W * 2
        for row in spreads:
            x = W if (len(row) == 1 and row[0] == 0) else 0.0   # cover sits on the right half
            row_h = 0.0
            for idx in row:
                p = pages[idx]; Hh = p.get('height') or self.site['height']
                img = render_page_image(self.site, p, width=W)
                it = QGraphicsPixmapItem(QPixmap.fromImage(img)); it.setPos(x, y); it.setZValue(1)
                sc.addItem(it)
                sc.addRect(QRectF(x + SHADOW, y + SHADOW, W, Hh), QPen(Qt.NoPen), QColor(0, 0, 0, 45))
                sc.addRect(QRectF(x, y, W, Hh), QPen(QColor('#9aa4ab')))
                lbl = sc.addSimpleText(str(idx + 1)); lbl.setBrush(QColor('#5d6a71'))
                lbl.setPos(x + 6, y + Hh + 6); lbl.setZValue(2)
                self._booklet_rects.append((idx, QRectF(x, y, W, Hh)))
                x += W; row_h = max(row_h, Hh)
            max_right = max(max_right, x)
            y += row_h + GAP_Y
        sc.setSceneRect(QRectF(-60, -60, max_right + 120, max(y, 200) + 60))
        self.view.viewport().update()

    def rebuild_scene(self):
        if self.booklet:
            self.rebuild_booklet(); return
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
        self.update_title(); self.build_ctx(); self.refresh_site_tab(); self.refresh_palette(); self.refresh_colour(); self.refresh_props(); self.refresh_layers(); self.refresh_assets()
        self.update_rulers(); self.update_hint()
        m = self.cur_master()
        self.banner.setVisible(bool(m))
        if m: self.banner_label.setText(f'Editing master page “{m["name"]}”. Changes appear on every page that uses it.')
        p = self.page()
        self.page_label.setText(f'Booklet view — {len(self.site["pages"])} pages' if self.booklet
                                else (f'Master: {m["name"]}' if m else f'Page {self.site["pages"].index(p) + 1} of {len(self.site["pages"])}: {p["title"]}'))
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
                        ' Double-click to choose which page’s stories it lists. New stories appear automatically.' if o['type'] == 'newsfeed' else ''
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
                tb.addAction(self.a['pageprops'])
            tb.addSeparator(); tb.addAction(self.a['grid']); tb.addAction(self.a['snap'])
            return
        types = {x['type'] for x in objs}
        label(TYPE_NAMES.get(o['type'], o['type'].title()) if len(objs) == 1 else f'{len(objs)} objects'); tb.addSeparator()
        textish = types & {'text', 'artistic', 'button', 'table', 'nav', 'form'}
        if textish and len(types) == 1 or (types <= {'text', 'artistic', 'button'}):
            fc = QFontComboBox(); fc.setCurrentFont(QFont(o.get('font', SANS))); fc.setMaximumWidth(190)
            fc.currentFontChanged.connect(lambda f: self.set_prop('font', f.family())); add(fc)
            sz = QSpinBox(); sz.setRange(4, 400); sz.setValue(int(o.get('size', 16))); sz.setSuffix(' px'); sz.setToolTip('Font size')
            sz.editingFinished.connect(lambda: self.set_prop('size', sz.value())); add(sz)
            for k in ('bold', 'italic', 'underline'):
                a = self.a[k]; a.setChecked(bool(o.get(k))); tb.addAction(a)
            if types & {'text', 'artistic', 'button'}:
                tb.addSeparator()
                for k in ('aleft', 'acenter', 'aright', 'ajust'): tb.addAction(self.a[k])
            add(ColorButton(o.get('color'), lambda c: self.set_prop('color', c), 'Text colour'))
            tb.addSeparator()
        if types & {'shape', 'text', 'artistic', 'button', 'picture'}:
            label('Fill'); add(ColorButton(o.get('fill'), lambda c: self.set_prop('fill', c), 'Fill colour', allow_none=True))
            from PySide6.QtWidgets import QToolButton as _FTB, QMenu as _FM
            fb = _FTB(); fb.setIcon(ticon(['fill-color', 'color-fill', 'format-fill-color'], '▣'))
            fb.setToolTip('Fill type — solid, gradient or none'); fb.setPopupMode(_FTB.InstantPopup)
            fm = _FM(fb)
            fm.addAction('Solid colour…', self.fill_solid)
            fm.addAction('Linear gradient…', lambda: self.gradient_dialog('linear'))
            fm.addAction('Radial (circular) gradient…', lambda: self.gradient_dialog('radial'))
            fm.addSeparator(); fm.addAction('No fill', self.fill_none)
            fb.setMenu(fm); add(fb)
        if types & {'shape', 'text', 'button', 'picture', 'line'}:
            label('Line'); add(ColorButton(o.get('stroke'), lambda c: self.set_prop('stroke', c), 'Line colour'))
            lw = QSpinBox(); lw.setRange(0, 60); lw.setValue(int(o.get('strokeW', 0))); lw.setSuffix(' px'); lw.setToolTip('Line width')
            lw.editingFinished.connect(lambda: self.set_prop('strokeW', lw.value())); add(lw)
            dcb = QComboBox(); dcb.addItems(['Solid', 'Dashed', 'Dotted']); _dashes = ['solid', 'dashed', 'dotted']
            cur_d = o.get('dash', 'solid'); dcb.setCurrentIndex(_dashes.index(cur_d) if cur_d in _dashes else 0)
            dcb.setToolTip('Line / border style'); dcb.activated.connect(lambda i: self.set_prop('dash', _dashes[i])); add(dcb)
            tb.addSeparator()
        if types & set(self.FX_OBJ):
            btn(['tools-wizard', 'adjustlevels', 'image-adjust'], 'Effects — drop shadow & glow…', self.effects_dialog, glyph='✦')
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
                btn(['insert-image', 'image-crop'], 'Convert to Picture Frame — turn this shape into an empty frame for a photo',
                    self.convert_to_picture_frame, glyph='▣')
            if t in ('shape', 'button', 'picture', 'text'):
                rd = QSpinBox(); rd.setRange(0, 400); rd.setValue(int(o.get('radius', 0))); rd.setPrefix('Corners '); rd.setSuffix(' px')
                rd.editingFinished.connect(lambda: self.set_prop('radius', rd.value())); add(rd)
            if t == 'text':
                btn(['format-text-dropcap', 'format-text-direction-ltr'], 'Drop cap — large first letter',
                    lambda: self.set_prop('dropcap', not o.get('dropcap')), checked=bool(o.get('dropcap')), glyph='¶')
                btn(['view-grid', 'format-line-spacing-triple'], 'Align to baseline grid — snap lines onto the publication baseline grid (View ▸ Baseline Grid)',
                    lambda: self.set_prop('snapbaseline', not o.get('snapbaseline')), checked=bool(o.get('snapbaseline')), glyph='≡')
                # On-frame LINK button with red/green overflow state + AutoFlow.
                overflow = self._frame_overflows(o)
                link_icon = ['insert-link', 'text-frame-link'] if not overflow else ['insert-link', 'dialog-warning']
                link_glyph = '⛓' if not overflow else '⚠'
                la = btn(link_icon, 'Link this frame to another frame (chain the text). '
                         + ('⚠ This frame OVERFLOWS — link it or AutoFlow.' if overflow else '✓ No overflow.'),
                         self.frame_link_button, glyph=link_glyph)
                lw = tb.widgetForAction(la) if la else None
                if lw:
                    lw.setStyleSheet('QToolButton{color:%s; font-weight:bold;}' % ('#c0392b' if overflow else '#27ae60'))
                btn(['format-text-flow', 'go-next'], 'AutoFlow — spill overflow into new frames/pages', self.autoflow_text, glyph='⤵')
                # AutoFit flyout: No AutoFit / Shrink Text / AutoFit / Auto-Frame + one-off Fit/Enlarge/Shrink.
                from PySide6.QtWidgets import QToolButton as _QTB, QMenu as _QM
                afb = _QTB(); afb.setText('AutoFit'); afb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
                afb.setIcon(ticon(['zoom-fit-best', 'format-text-flow'], '⤢'))
                afb.setPopupMode(_QTB.InstantPopup); afm = _QM(afb)
                cur_af = o.get('autofit', 'none')
                for key, lbl in (('none', 'No AutoFit'), ('shrink', 'Shrink Text on Overflow'),
                                 ('fit', 'AutoFit (grow/shrink to frame)'), ('frame', 'Auto-Frame (new frames/pages)')):
                    a = afm.addAction(lbl); a.setCheckable(True); a.setChecked(cur_af == key)
                    a.triggered.connect(lambda _=False, k=key: self.set_autofit(k))
                afm.addSeparator()
                afm.addAction('Fit Text to Frame now', lambda: self.fit_text_to_frame('fit'))
                afm.addAction('Enlarge Text to Frame', lambda: self.fit_text_to_frame('enlarge'))
                afm.addAction('Shrink Text to Frame', lambda: self.fit_text_to_frame('shrink'))
                afb.setMenu(afm); tb.addWidget(afb)
            if t == 'picture':
                btn(['insert-image', 'document-open'], 'Replace Picture…', lambda: self.pick_picture(o))
                btn(['edit-cut', 'tools-wizard', 'image-crop'], 'Cutout Studio — remove the background…',
                    lambda: self.cutout_studio(o), glyph='✂')
                btn(['adjustlevels', 'image-adjust', 'tools-wizard'], 'PhotoLab — adjust brightness, colour, warmth…',
                    lambda: self.open_photolab(o), glyph='◐')
                cb = QComboBox(); cb.addItems(['Fill frame (crop)', 'Fit inside frame', 'Stretch'])
                cb.setCurrentIndex(['cover', 'contain', 'stretch'].index(o.get('fit', 'cover')))
                cb.activated.connect(lambda i: self.set_prop('fit', ['cover', 'contain', 'stretch'][i])); add(cb)
                # Pan / zoom the picture inside its frame (Framed Picture Positioning).
                self._pic_pos_sliders(add, label, o)
                # Feather the crop edge: a soft alpha fade inset from the frame edge (px).
                label('Feather'); ft = QSpinBox(); ft.setRange(0, 200); ft.setSuffix(' px')
                ft.setValue(int(o.get('crop_feather', 0)))
                ft.setToolTip('Softly fade the picture edges inward (0 = hard edge)')
                ft.editingFinished.connect(lambda ft=ft: self.set_prop('crop_feather', ft.value())); add(ft)
                if o.get('crop') or o.get('crop_path'):
                    btn(['edit-undo', 'transform-crop'], 'Reset Crop — show the whole picture again', self.reset_crop, glyph='⟲')
                btn(['document-properties', 'image-crop'], 'Frame Properties — frame, picture position & effects…',
                    lambda: self.frame_properties(o), glyph='▦')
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
            if t == 'map':
                btn(['mark-location', 'document-edit'], 'Edit Location…', lambda: self.edit_object(o))
            if t == 'html':
                btn(['document-edit'], 'Edit HTML…', lambda: self.edit_object(o))
            if t == 'share':
                btn(['document-edit'], 'Choose Sites…', lambda: self.edit_object(o))
            if t == 'gallery':
                btn(['document-edit'], 'Edit Gallery…', lambda: self.edit_object(o))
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

    def _paint_exe(self):
        import shutil
        cmd = (self.settings.value('imagePainterCmd', '') or '').strip()
        if cmd and cmd.lower() != 'imagepainter':          # a custom editor set in Settings
            e = shutil.which(cmd) or (cmd if os.path.isabs(cmd) and os.path.exists(cmd) else None)
            if e: return e
        return shutil.which('paint') or os.path.expanduser('~/.local/bin/paint')

    def edit_in_paint(self, key=None):
        """Open an image in just a… PAINTcanvas. If `key` (or a selected picture) names an
        asset, that picture is opened and re-imported when you save it there."""
        exe = self._paint_exe()
        if not os.path.exists(exe):
            if QMessageBox.question(self, 'Install PAINTcanvas',
                    'just a… PAINTcanvas isn’t installed yet.\n\nInstall it from the '
                    '“just a… CREATORsuite” launcher. Open the download page now?',
                    QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
                url = 'https://janszafranski.github.io/just-a-collection-of-apps/'
                if not open_external(url):
                    QMessageBox.warning(self, APP,
                                        "Couldn't open a web browser for the download page.\n\n"
                                        f"The address is:\n{url}")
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
            lett = self.master_letter(m['id'])
            it = QListWidgetItem(ticon(['document-multiple', 'edit-copy'], ''), f"{lett} · {m['name']}  ({n} page{'s' if n != 1 else ''})")
            it.setData(Qt.UserRole, m['id']); self.mlist.addItem(it)
            if m['id'] == self.edit_master: self.mlist.setCurrentItem(it)
        # Keep the per-page 'assign master' combo in sync with the current page/master set.
        if getattr(self, 'master_assign', None) is not None:
            self.master_assign.blockSignals(True)
            self.master_assign.clear()
            for m in self.site['masters']:
                self.master_assign.addItem(f"{self.master_letter(m['id'])} · {m['name']}", m['id'])
            if not self.edit_master:
                cur_mid = self.page().get('master')
                idx = self.master_assign.findData(cur_mid)
                if idx >= 0: self.master_assign.setCurrentIndex(idx)
                self.master_assign.setEnabled(True)
            else:
                self.master_assign.setEnabled(False)
            self.master_assign.blockSignals(False)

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
        # Grouping: selecting any member of a group selects the whole group (so it
        # moves/scales as one), unless a group is being entered for direct edit.
        if ids and not getattr(self, '_enter_group', False):
            groups = {o['group'] for o in self.layer() if o['id'] in ids and o.get('group')}
            if groups:
                ids = list(dict.fromkeys(ids + [o['id'] for o in self.layer() if o.get('group') in groups]))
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
        self.view.viewport().update()   # crop / fill / transparency overlays appear or clear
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
        if kind in ('text', 'artistic', 'button'): self.start_edit(o, select_all=True)
        elif kind == 'picture': self.pick_picture(o)
        elif kind == 'gallery': self.gallery_dialog(o)

    def insert_quickshape(self, key):
        c = self.view.mapToScene(self.view.viewport().rect().center())
        o = mk('shape', 0, 0); o['shape'] = key
        o['x'] = self.view.snap(max(0, c.x() - o['w'] / 2)); o['y'] = self.view.snap(max(0, c.y() - o['h'] / 2))
        self.add_object(o); self.set_tool('pointer')

    TABLE_AUTOFORMATS = {
        'Plain':      dict(fill='#ffffff', head='#f0f0f0', stroke='#c9d1d6', color='#2b2b2b'),
        'Classic':    dict(fill='#ffffff', head='#2c3e50', stroke='#2c3e50', color='#2b2b2b', headink='#ffffff'),
        'Blue banded':dict(fill='#eef4fb', head='#2980b9', stroke='#aecbe6', color='#1f2a30', headink='#ffffff'),
        'Green':      dict(fill='#eef7ee', head='#27ae60', stroke='#bfe3c6', color='#1f2a30', headink='#ffffff'),
        'Warm':       dict(fill='#fbf3e8', head='#c2703d', stroke='#e4cdb0', color='#3a2a1a', headink='#ffffff'),
        'Minimal':    dict(fill='#ffffff', head='#ffffff', stroke='#e0e0e0', color='#2b2b2b'),
    }

    def create_table_dialog(self):
        """PagePlus Create Table dialog: rows × columns + an AutoFormat preset."""
        dlg = QDialog(self); dlg.setWindowTitle('Create Table'); dlg.resize(340, 260)
        v = QVBoxLayout(dlg); form = QFormLayout()
        rows = QSpinBox(); rows.setRange(1, 60); rows.setValue(3)
        cols = QSpinBox(); cols.setRange(1, 30); cols.setValue(3)
        header = QCheckBox('First row is a header'); header.setChecked(True)
        fmt = QComboBox(); fmt.addItems(list(self.TABLE_AUTOFORMATS.keys()))
        form.addRow('Rows:', rows); form.addRow('Columns:', cols)
        form.addRow('', header); form.addRow('AutoFormat:', fmt)
        v.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); v.addWidget(bb)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
        if not dlg.exec(): return
        nr, nc = rows.value(), cols.value()
        af = self.TABLE_AUTOFORMATS[fmt.currentText()]
        cells = []
        for r in range(nr):
            if r == 0 and header.isChecked():
                cells.append(['Heading'] * nc)
            else:
                cells.append(['Cell'] * nc)
        c = self.view.mapToScene(self.view.viewport().rect().center())
        o = mk('table', 0, 0)
        o['cells'] = cells
        o['w'] = max(120, 120 * nc); o['h'] = max(80, 30 * nr)
        o['fill'] = af['fill']; o['head'] = af['head']; o['stroke'] = af['stroke']; o['color'] = af['color']
        if af.get('headink'): o['headink'] = af['headink']
        o['autoformat'] = fmt.currentText()
        o['x'] = self.view.snap(max(0, c.x() - o['w'] / 2)); o['y'] = self.view.snap(max(0, c.y() - o['h'] / 2))
        self.add_object(o); self.set_tool('pointer')
        self.hint(f'Inserted a {nr}×{nc} table ({fmt.currentText()}). Double-click to edit its cells.')

    def insert_default(self, tool):
        if tool == 'table':
            self.create_table_dialog(); return
        c = self.view.mapToScene(self.view.viewport().rect().center())
        kind = {'rect': 'shape', 'ellipse': 'shape'}.get(tool, tool)
        o = mk(kind, 0, 0)
        if tool == 'ellipse': o['shape'] = 'ellipse'
        o['x'] = self.view.snap(max(0, c.x() - o['w'] / 2)); o['y'] = self.view.snap(max(0, c.y() - o['h'] / 2))
        self.add_object(o)
        if kind == 'picture': self.pick_picture(o)
        elif kind == 'gallery': self.gallery_dialog(o)
        elif kind == 'search': self.search_dialog(o)
        elif kind == 'youtube': self.youtube_dialog(o)
        elif kind == 'map': self.map_dialog(o)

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

    GUIDE_URL = 'https://janszafranski.github.io/just-a-collection-of-apps/pagedesigner.html'

    def _show_doc(self, path, title):
        """Open a bundled guide in an IN-APP window — PDFs (cover + contents) in the
        Qt PDF viewer, or HTML in a web view. No external browser or file-association
        is needed. Falls back to the system viewer / the online copy only if that fails."""
        if os.path.isfile(path):
            from PySide6.QtWidgets import QDialog, QVBoxLayout
            if path.lower().endswith('.pdf'):
                try:
                    from PySide6.QtPdf import QPdfDocument
                    from PySide6.QtPdfWidgets import QPdfView
                    dlg = QDialog(self); dlg.setWindowTitle(title)
                    dlg.setWindowFlag(Qt.Window, True); dlg.resize(840, 940)
                    lay = QVBoxLayout(dlg); lay.setContentsMargins(0, 0, 0, 0)
                    d = QPdfDocument(dlg); d.load(path)
                    v = QPdfView(dlg); v.setDocument(d)
                    v.setPageMode(QPdfView.PageMode.MultiPage); v.setZoomMode(QPdfView.ZoomMode.FitToWidth)
                    lay.addWidget(v); dlg.show()
                    self._doc_wins = getattr(self, '_doc_wins', []) + [dlg, d]
                    return
                except Exception:
                    pass
            else:
                try:
                    from PySide6.QtWebEngineWidgets import QWebEngineView
                    dlg = QDialog(self); dlg.setWindowTitle(title)
                    dlg.setWindowFlag(Qt.Window, True); dlg.resize(920, 840)
                    lay = QVBoxLayout(dlg); lay.setContentsMargins(0, 0, 0, 0)
                    v = QWebEngineView(dlg); lay.addWidget(v)
                    v.load(QUrl.fromLocalFile(os.path.abspath(path)))
                    dlg.show()
                    self._doc_wins = getattr(self, '_doc_wins', []) + [dlg]
                    return
                except Exception:
                    pass
            open_external(path, is_file=True)   # last resort: the system's PDF/HTML viewer
        else:
            open_external(self.GUIDE_URL)

    def open_manual(self):
        """Open the full User Guide in an in-app window."""
        self._show_doc(MANUAL_GUIDE, 'just a... PAGEdesigner — User Guide')

    def open_quickstart(self):
        """Open the Quick Start Guide in an in-app window."""
        self._show_doc(QUICKSTART_GUIDE, 'just a... PAGEdesigner — Quick Start')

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

    def fill_placeholder_text(self):
        """Fill the selected (or being-edited) text frame with lorem-ipsum greeking —
        PagePlus's F5 'fill with placeholder text'."""
        if self.editor: self.finish_edit()
        objs = [o for o in self.sel_objs() if o['type'] in ('text', 'artistic') and not o.get('locked')]
        if not objs:
            QMessageBox.information(self, APP, 'Select a text frame first, then Fill with Placeholder Text (F5).')
            return
        self.commit()
        for o in objs:
            if o['type'] == 'artistic':
                o['html'] = '<p>Your heading here</p>'
            else:
                pad = o.get('pad', 8); size = max(6, o.get('size', 16)); lh = float(o.get('lh', 1.4) or 1.4)
                lines = max(1, int((o['h'] - 2 * pad) / (size * lh)))
                cols = max(1, int(o.get('cols', 1)))
                paras = max(1, round(lines * cols / 4))
                o['html'] = lorem_html(paras, 4, salt=sum(ord(c) for c in o['id']))
        self.refresh()
        self.hint('Filled with placeholder text. Type to replace it, or press F5 again for more.')

    def text_columns_dialog(self):
        """Split the selected text frame(s) into newspaper columns (PagePlus frame columns)."""
        objs = [o for o in self.sel_objs() if o['type'] == 'text' and not o.get('locked')]
        if not objs:
            QMessageBox.information(self, APP, 'Select a text frame first, then set its columns.')
            return
        cur = int(objs[0].get('cols', 1))
        n, ok = QInputDialog.getInt(self, 'Text Frame Columns', 'Number of columns:', cur, 1, 6)
        if not ok: return
        gap = int(objs[0].get('colgap', 16))
        if n > 1:
            g, ok2 = QInputDialog.getInt(self, 'Text Frame Columns', 'Gap between columns (px):', gap, 0, 200)
            if ok2: gap = g
        self.commit()
        for o in objs:
            o['cols'] = n; o['colgap'] = gap
        self.refresh()
        self.hint(f'Text frame set to {n} column' + ('' if n == 1 else 's') + '.')

    def character_dialog(self):
        """PagePlus-style Character dialog: letter spacing (tracking), word spacing and
        small caps. Applies to the selected text object(s) as frame-wide settings, or — when
        a text frame is open for editing with a selection — to just the selected run."""
        from PySide6.QtWidgets import QSpinBox
        # Seed defaults from the first selected object / the frame being edited.
        objs = [o for o in self.sel_objs() if o['type'] in ('text', 'artistic', 'button', 'nav', 'table', 'form')]
        if not objs and not self.editor:
            QMessageBox.information(self, APP, 'Select a text object first (or double-click one to edit),\nthen open Character…')
            return
        seed = objs[0] if objs else {}
        tr = QSpinBox(); tr.setRange(-20, 60); tr.setSuffix(' px'); tr.setValue(int(seed.get('tracking', 0)))
        tr.setToolTip('Extra space between letters (tracking). 0 = normal.')
        wr = QSpinBox(); wr.setRange(-20, 80); wr.setSuffix(' px'); wr.setValue(int(seed.get('wordspacing', 0)))
        wr.setToolTip('Extra space between words. 0 = normal.')
        sc = QCheckBox('Small caps'); sc.setChecked(bool(seed.get('smallcaps')))
        editing_run = bool(self.editor and self.editor.textCursor().hasSelection())
        note = ('Applies to the selected text run.' if editing_run
                else 'Applies to the whole text frame.' if objs or self.editor
                else '')
        dlg = form_dialog(self, 'Character',
                          [('Letter spacing:', tr), ('Word spacing:', wr), ('', sc)],
                          QLabel(note + '\nSmall caps applies to the whole frame.') if note else None)
        if not dlg.exec(): return
        # Live editor, text selected → letter/word spacing go on the selected run (small caps
        # stays a frame setting, matching the doc default-font behaviour).
        if editing_run:
            c = self.editor.textCursor(); fmt = QTextCharFormat()
            fmt.setFontLetterSpacingType(QFont.AbsoluteSpacing); fmt.setFontLetterSpacing(float(tr.value()))
            fmt.setFontWordSpacing(float(wr.value()))
            c.mergeCharFormat(fmt); self.editor.setTextCursor(c); self.editor.setFocus()
            eo = self.find(self.edit_id)
            if eo is not None and sc.isChecked() != bool(eo.get('smallcaps')):
                self.set_prop('smallcaps', sc.isChecked())
            return
        for key, val in (('tracking', tr.value()), ('wordspacing', wr.value()), ('smallcaps', sc.isChecked())):
            self.set_prop(key, val)
        self.hint('Character formatting applied.')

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

    def place_pdf(self):
        """Place a page of a PDF as a graphic (rasterised at 2× for crispness)."""
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtCore import QSize, QBuffer, QByteArray, QIODevice
        from PySide6.QtWidgets import QInputDialog
        path, _ = QFileDialog.getOpenFileName(self, 'Place PDF', self.settings.value('placePdfDir', os.path.expanduser('~')), 'PDF documents (*.pdf)')
        if not path: return
        self.settings.setValue('placePdfDir', os.path.dirname(path))
        doc = QPdfDocument(self)
        if doc.load(path) != QPdfDocument.Error.None_ or doc.pageCount() < 1:
            QMessageBox.warning(self, APP, "Couldn't read that PDF."); return
        pg = 0
        if doc.pageCount() > 1:
            n, ok = QInputDialog.getInt(self, 'Place PDF', f'Which page? (1–{doc.pageCount()})', 1, 1, doc.pageCount())
            if not ok: return
            pg = n - 1
        sz = doc.pagePointSize(pg)
        wpx, hpx = sz.width() * 96 / 72, sz.height() * 96 / 72
        img = doc.render(pg, QSize(max(1, int(wpx * 2)), max(1, int(hpx * 2))))
        if img.isNull():
            QMessageBox.warning(self, APP, "Couldn't render that PDF page."); return
        ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); img.save(buf, 'PNG')
        key = add_asset(self.site, 'data:image/png;base64,' + bytes(ba.toBase64()).decode())
        self.site.setdefault('assetnames', {})[key] = (re.sub(r'[^\w -]+', '', os.path.basename(path))[:40] or 'placed') + '.png'
        o = mk('picture', 40, 40, round(wpx), round(hpx), src=key, fit='stretch'); o['placed_pdf'] = os.path.basename(path)
        self.add_object(o)
        self.hint(f'Placed page {pg + 1} of {os.path.basename(path)}.')

    def insert_page_number(self):
        o = mk('text', self.site['width'] // 2 - 40, (self.page_h() or self.site['height']) - 54, 80, 28,
               html='<p>#</p>', align='center'); o['pagenum'] = True; o['pad'] = 2
        self.add_object(o)
        self.hint('Page-number field added — put it on a master page so it shows on every page.')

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
        elif t == 'table': self.table_dialog(o)
        elif t == 'html': self.html_dialog(o)
        elif t == 'form': self.form_dialog(o)
        elif t == 'search': self.search_dialog(o)
        elif t == 'youtube': self.youtube_dialog(o)
        elif t == 'map': self.map_dialog(o)
        elif t == 'gallery': self.gallery_dialog(o)
        elif t == 'share': self.share_dialog(o)
        elif t == 'nav': self.nav_dialog(o)
        elif t == 'newsfeed': self.newsfeed_dialog(o)
        elif t == 'chart': self.chart_dialog(o)
        elif t == 'qr': self.qr_dialog(o)

    def flow_head_obj(self, o):
        """A linked follower frame is edited at its story's head frame."""
        byid = {x['id']: x for x in self.layer()}
        return byid.get(o.get('flow_head'), o)

    def link_text_frames(self):
        byid = {x['id']: x for x in self.layer()}
        objs = [byid[i] for i in self.sel if i in byid and byid[i]['type'] == 'text']   # selection order
        if len(objs) < 2:
            self.hint('Select two or more text frames, then Link — they flow in selection order.'); return
        self.commit()
        head = objs[0]
        for i, o in enumerate(objs):
            o['flow_head'] = head['id']
            o['flow_next'] = objs[i + 1]['id'] if i + 1 < len(objs) else None
            if i > 0: o['html'] = ''          # the story lives on the head frame
        self.refresh(); self.hint(f'Linked {len(objs)} text frames — text flows between them.')

    def unlink_text_frames(self):
        objs = [o for o in self.sel_objs() if o.get('flow_head')]
        if not objs: return
        self.commit()
        for o in objs:
            o.pop('flow_head', None); o.pop('flow_next', None)
        self.refresh(); self.hint('Unlinked text frames.')

    def autoflow_text(self, o=None):
        """Continue an overflowing text story into new linked frames on following
        pages (one undo step). Takes the selected frame (or `o`) as the story anchor."""
        o = o or (self.sel_objs()[0] if self.sel_objs() else None)
        if not o or o['type'] != 'text':
            self.hint('Autoflow works on a text frame — select one first.'); return
        head = flow_chain(None, o, self.site)[0]            # the story's head owns the text
        if make_doc(head).size().height() <= _chain_capacity(flow_chain(None, head, self.site)) + 1:
            self.hint('Nothing to autoflow — the text already fits.'); return
        self.commit()
        # Let autoflow create pages via add_page so they are well-formed like any new page.
        def add_cont_page(after):
            return add_page(self.site, f"{after.get('title', 'Page')} (cont.)",
                            level=after.get('level', 0), master=after.get('master'),
                            index=self.site['pages'].index(after) + 1)
        res = autoflow(self.site, head, add_page_fn=add_cont_page)
        if not res.get('ok'):
            self.hint('Nothing to autoflow — the text already fits.'); return
        self.refresh()
        pp = f" across {res['pages']} new page{'s' if res['pages'] != 1 else ''}" if res['pages'] else ''
        tail = 'but it still overflows (frame limit reached)' if res.get('overflow') else 'the story now fits'
        self.hint(f"Autoflowed into {res['added']} new frame{'s' if res['added'] != 1 else ''}{pp} — {tail}.")

    def _frame_overflows(self, o):
        """True if a text frame's story doesn't fit in its chain (red link state)."""
        if not o or o.get('type') != 'text': return False
        try:
            head = flow_chain(None, o, self.site)[0]
            return make_doc(head).size().height() > _chain_capacity(flow_chain(None, head, self.site)) + 1
        except Exception:
            return False

    def frame_link_button(self):
        """On-frame Link button: if two+ frames are selected, link them; otherwise start
        the pick-a-frame-to-link-to flow (or unlink if already linked)."""
        objs = [o for o in self.sel_objs() if o.get('type') == 'text']
        if len(objs) >= 2:
            self.link_text_frames(); return
        if len(objs) == 1 and objs[0].get('flow_next'):
            if QMessageBox.question(self, 'Unlink', 'This frame is linked. Unlink the text chain?') == QMessageBox.Yes:
                self.unlink_text_frames()
            return
        # One frame, not yet linked: enter link-pick mode if the engine supports it, else hint.
        if hasattr(self, 'start_link_pick'):
            self.start_link_pick()
        else:
            self.hint('Select this frame and the next frame together, then press the Link button to chain them.')

    def set_autofit(self, mode):
        """Per-frame continuous AutoFit mode: none / shrink / fit / frame (Auto-Frame)."""
        objs = [o for o in self.sel_objs() if o.get('type') == 'text']
        if not objs: self.hint('Select a text frame first.'); return
        self.commit()
        for o in objs: o['autofit'] = mode
        # Apply the one-off effect immediately for shrink/fit so the user sees it.
        if mode in ('shrink', 'fit'):
            self.fit_text_to_frame('fit', commit=False)
        elif mode == 'frame':
            self.build_ctx(); self.autoflow_text(objs[0]); return
        self.refresh()
        labels = {'none': 'No AutoFit', 'shrink': 'Shrink Text on Overflow', 'fit': 'AutoFit', 'frame': 'Auto-Frame'}
        self.hint(f'AutoFit set to “{labels.get(mode, mode)}”.')

    def fit_text_to_frame(self, how='fit', commit=True):
        """One-off Fit / Enlarge / Shrink Text: scale the frame's font size so the text
        exactly fills (or fits) the frame height."""
        objs = [o for o in self.sel_objs() if o.get('type') in ('text', 'artistic')]
        if not objs: self.hint('Select a text frame first.'); return
        if commit: self.commit()
        for o in objs:
            pad = o.get('pad', 8) if o['type'] == 'text' else 0
            target_h = max(1, o['h'] - 2 * pad)
            size = max(4, int(o.get('size', 16)))
            # Binary-search the size that best fills the frame.
            def fits(sz):
                probe = dict(o, size=sz)
                probe['html'] = clear_text_format(probe, ['size']) if o.get('html') else o.get('html', '')
                return make_doc(probe).size().height() <= target_h
            lo, hi = 4, 400
            if how == 'shrink' and fits(size):
                continue   # already fits; shrink only when overflowing
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if fits(mid): lo = mid
                else: hi = mid - 1
            new_size = lo
            if how == 'shrink': new_size = min(size, new_size)
            if how == 'enlarge': new_size = max(size, new_size)
            o['size'] = new_size
            if o.get('html'): o['html'] = clear_text_format(o, ['size'])
        self.refresh()
        self.hint('Text fitted to the frame.')

    def frame_properties(self, o):
        """3-tab Frame Properties for a picture frame: General (padding/fit/frame shape),
        Picture (pan/zoom/feather) and Effects (corner radius, stroke)."""
        if not o or o.get('type') != 'picture': return
        from PySide6.QtWidgets import QTabWidget as _QTab
        dlg = QDialog(self); dlg.setWindowTitle('Frame Properties'); dlg.resize(380, 360)
        v = QVBoxLayout(dlg); tabs = _QTab(); v.addWidget(tabs, 1)
        # -- General
        g = QWidget(); gf = QFormLayout(g)
        fit = QComboBox(); fit.addItems(['Fill frame (crop)', 'Fit inside frame', 'Stretch'])
        fit.setCurrentIndex(['cover', 'contain', 'stretch'].index(o.get('fit', 'cover')))
        gf.addRow('Picture fit:', fit)
        shp = QComboBox()
        for k, lbl in QUICKSHAPES: shp.addItem(lbl, k)
        cur_fs = o.get('frameshape', 'rect'); shp.setCurrentIndex(QS_KEYS.index(cur_fs) if cur_fs in QS_KEYS else 0)
        gf.addRow('Frame shape:', shp)
        tabs.addTab(g, 'General')
        # -- Picture
        pic = QWidget(); pf = QFormLayout(pic)
        zoom = QDoubleSpinBox(); zoom.setRange(0.1, 8.0); zoom.setSingleStep(0.05); zoom.setValue(float(o.get('img_zoom', 1.0)))
        pf.addRow('Zoom:', zoom)
        panx = QDoubleSpinBox(); panx.setRange(-1.0, 1.0); panx.setSingleStep(0.05); panx.setValue(float(o.get('pan_x', 0.0)))
        pany = QDoubleSpinBox(); pany.setRange(-1.0, 1.0); pany.setSingleStep(0.05); pany.setValue(float(o.get('pan_y', 0.0)))
        pf.addRow('Pan X:', panx); pf.addRow('Pan Y:', pany)
        feat = QSpinBox(); feat.setRange(0, 200); feat.setSuffix(' px'); feat.setValue(int(o.get('crop_feather', 0)))
        pf.addRow('Feather:', feat)
        tabs.addTab(pic, 'Picture')
        # -- Effects
        fx = QWidget(); ff = QFormLayout(fx)
        rad = QSpinBox(); rad.setRange(0, 400); rad.setSuffix(' px'); rad.setValue(int(o.get('radius', 0)))
        ff.addRow('Corner radius:', rad)
        sw = QSpinBox(); sw.setRange(0, 60); sw.setSuffix(' px'); sw.setValue(int(o.get('strokeW', 0)))
        ff.addRow('Border width:', sw)
        tabs.addTab(fx, 'Effects')
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); v.addWidget(bb)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
        if not dlg.exec(): return
        self.commit()
        o['fit'] = ['cover', 'contain', 'stretch'][fit.currentIndex()]
        o['frameshape'] = shp.currentData()
        o['img_zoom'] = round(zoom.value(), 3); o['pan_x'] = round(panx.value(), 3); o['pan_y'] = round(pany.value(), 3)
        o['crop_feather'] = feat.value(); o['radius'] = rad.value(); o['strokeW'] = sw.value()
        self.refresh(); self.hint('Frame properties updated.')

    def start_edit(self, o, select_all=False):
        o = self.flow_head_obj(o)        # edit a linked story at its head frame
        it = self.items.get(o['id'])
        if not it: return
        self.select([o['id']])
        self.edit_snap = self.snapshot(); self.edit_id = o['id']
        global BASELINE_PX; BASELINE_PX = self.site.get('baseline', 0)   # baseline-grid snap during editing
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

    def apply_text_style(self, name):
        st = TEXT_STYLE_PRESETS.get(name)
        if not st: return
        objs = [o for o in self.sel_objs() if o['type'] in ('text', 'artistic', 'button')]
        if not objs:
            self.hint('Select a text frame, then apply a style.'); return
        self.commit()
        for o in objs:
            o.setdefault('italic', False); o.setdefault('bold', False)
            o.update({'bold': False, 'italic': False})          # reset, then apply the style's attrs
            o.update(st); o['style_name'] = name
            clear_text_format(o, ['font', 'size', 'bold', 'italic', 'color'])   # drop per-word overrides so the frame style shows
        self.refresh(); self.hint(f'Applied the “{name}” style.')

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

    def _pic_pos_sliders(self, add, label, o):
        """Zoom + horizontal/vertical pan sliders for a picture, live-updating the frame.
        One undo step per drag: commit on press, then just mutate the object and repaint."""
        def mk(key, lo, hi, cur, tip, to_val, pct):
            sl = QSlider(Qt.Horizontal); sl.setRange(lo, hi); sl.setFixedWidth(90)
            sl.setValue(int(round(pct))); sl.setToolTip(tip)
            sl.sliderPressed.connect(self.commit)                       # one undo step per gesture
            def live(v):
                for q in self.sel_objs():
                    if not q.get('locked'): q[key] = to_val(v)
                self.view.viewport().update(); self.dirty = True
            sl.valueChanged.connect(live)
            return sl
        label('Zoom')
        add(mk('img_zoom', 50, 300, None, 'Zoom the picture inside its frame (50–300%)',
               lambda v: v / 100.0, float(o.get('img_zoom', 1.0)) * 100))
        label('Pan X')
        add(mk('pan_x', -100, 100, None, 'Slide the picture left/right inside its frame',
               lambda v: v / 100.0, float(o.get('pan_x', 0.0)) * 100))
        label('Pan Y')
        add(mk('pan_y', -100, 100, None, 'Slide the picture up/down inside its frame',
               lambda v: v / 100.0, float(o.get('pan_y', 0.0)) * 100))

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
        global BASELINE_PX; BASELINE_PX = self.site.get('baseline', 0)   # so make_doc height-fit honours the grid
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

    def _col_is_cmyk(self):
        return self.col_mode.currentText() == 'CMYK'

    def col_mode_changed(self, *_):
        self._updating_col = True
        if self._col_is_cmyk():
            caps = ('C', 'M', 'Y', 'K'); rng = (100, 100, 100, 100)
        elif self._col_is_hsl():
            caps = ('H', 'S', 'L'); rng = (359, 100, 100)
        else:
            caps = ('R', 'G', 'B'); rng = (255, 255, 255)
        for i, (lab, s, sp) in enumerate(zip(self.col_labels, self.col_sliders, self.col_spins)):
            on = i < len(caps)
            lab.setVisible(on); s.setVisible(on); sp.setVisible(on)
            if on:
                lab.setText(caps[i]); s.setRange(0, rng[i]); sp.setRange(0, rng[i])
        self._updating_col = False
        self.refresh_colour()

    def _set_sliders_from(self, c):
        self._updating_col = True
        if self._col_is_cmyk():
            cy = c.toCmyk(); vals = [round(cy.cyanF() * 100), round(cy.magentaF() * 100),
                                     round(cy.yellowF() * 100), round(cy.blackF() * 100)]
        elif self._col_is_hsl():
            vals = [max(0, c.hslHue()), round(c.hslSaturation() * 100 / 255), round(c.lightness() * 100 / 255)]
        else:
            vals = [c.red(), c.green(), c.blue()]
        for s, sp, v in zip(self.col_sliders, self.col_spins, vals): s.setValue(v); sp.setValue(v)
        self._updating_col = False
        self.col_hex.setText(c.name())
        self.col_preview.setStyleSheet(f'background:{c.name()}; border:1px solid palette(mid);')

    def _sliders_colour(self):
        v = [s.value() for s in self.col_sliders]
        if self._col_is_cmyk():
            return QColor.fromCmykF(v[0] / 100, v[1] / 100, v[2] / 100, v[3] / 100)
        if self._col_is_hsl():
            return QColor.fromHsl(v[0], round(v[1] * 255 / 100), round(v[2] * 255 / 100))
        return QColor(v[0], v[1], v[2])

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

    def add_spot_colour(self):
        """Name the current mixer colour as a named SPOT colour. Stored in site['spots']
        with its CMYK breakdown for print hand-off, and added to the palette for reuse."""
        hexc = self.col_hex.text().strip() or '#000000'
        c = QColor(hexc)
        if not c.isValid(): self.hint('Pick a valid colour first.'); return
        name, ok = QInputDialog.getText(self, 'Add Spot Colour', 'Spot colour name:')
        if not ok or not name.strip(): return
        cy = c.toCmyk()
        spot = {'name': name.strip(), 'hex': c.name(),
                'cmyk': [round(cy.cyanF() * 100), round(cy.magentaF() * 100),
                         round(cy.yellowF() * 100), round(cy.blackF() * 100)]}
        self.commit()
        spots = self.site.setdefault('spots', [])
        spots[:] = [s for s in spots if s.get('name') != spot['name']] + [spot]
        if c.name() not in self.site['palette']: self.site['palette'].append(c.name())
        self.site.setdefault('swatchnames', {})[c.name()] = name.strip()
        self.refresh()
        self.hint(f'Spot colour “{name.strip()}” added (CMYK {spot["cmyk"][0]}/{spot["cmyk"][1]}/{spot["cmyk"][2]}/{spot["cmyk"][3]}).')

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

    def reset_crop(self):
        """Clear any non-destructive crop (square / irregular / shape clip) on the selection."""
        objs = [o for o in self.sel_objs() if o.get('type') == 'picture']
        if not objs: self.hint('Select a cropped picture first.'); return
        self.commit()
        for o in objs:
            o.pop('crop', None); o.pop('crop_path', None)
        self.refresh(); self.hint('Crop reset — the whole picture shows again.')

    def crop_to_shape(self):
        """Crop-to-Shape: clip the selected picture to an overlapping shape's outline.
        Select a picture and a shape (rect / ellipse / QuickShape), then run this. The
        picture's crop_path is stored in frame-relative (0..1) coordinates and the shape
        is removed (its outline now masks the picture)."""
        objs = self.sel_objs()
        pics = [o for o in objs if o.get('type') == 'picture']
        shapes = [o for o in objs if o.get('type') in ('shape',)]
        if len(pics) != 1 or not shapes:
            self.hint('Select one picture and an overlapping shape, then use Crop to Shape.')
            self.set_tool('pointer'); return
        pic = pics[0]; shp = shapes[0]
        w = max(1.0, pic['w']); h = max(1.0, pic['h'])
        # Build the shape's outline in the picture's local coordinates (0..1 fractions).
        sh = shp.get('shape', 'rect'); sw = shp['w']; shh = shp['h']
        local = QPainterPath()
        if sh == 'ellipse':
            local.addEllipse(QRectF(0, 0, sw, shh))
        elif sh in QS_KEYS:
            local = quickshape_path(sh, sw, shh)
        else:
            rad = shp.get('radius', 0)
            local.addRoundedRect(QRectF(0, 0, sw, shh), rad, rad) if rad else local.addRect(QRectF(0, 0, sw, shh))
        poly = local.toFillPolygon()
        pts = []
        for i in range(poly.count()):
            sp = poly.at(i)
            # shape-local → scene → picture-local (fractions). Ignores rotation of either
            # (approximate but faithful for the common unrotated case).
            scene_x = shp['x'] + sp.x(); scene_y = shp['y'] + sp.y()
            pts.append((round((scene_x - pic['x']) / w, 4), round((scene_y - pic['y']) / h, 4)))
        if len(pts) < 3:
            self.hint('That shape is too small to crop to.'); self.set_tool('pointer'); return
        self.commit()
        pic['crop_path'] = pts
        pic.pop('crop', None)
        self.layer().remove(shp)
        self.sel = [pic['id']]
        self.set_tool('pointer'); self.refresh()
        self.hint('Picture cropped to the shape. Use the Crop tool handles or Reset Crop to change it.')

    def convert_to_picture_frame(self):
        """Convert a selected plain shape into an empty Picture Frame (decorative frame),
        so a photo can be dropped into it. Keeps size/position; switches type to 'picture'."""
        objs = [o for o in self.sel_objs() if o.get('type') == 'shape']
        if not objs: self.hint('Select a shape to convert to a picture frame.'); return
        self.commit()
        for o in objs:
            o['type'] = 'picture'; o.setdefault('fit', 'cover'); o.setdefault('src', None)
            o['frameshape'] = o.get('shape', 'rect')   # remember the outline for the frame
        self.refresh()
        self.hint('Converted to a picture frame — double-click to drop a photo in, then pan/zoom it within the frame.')

    def _selected_picture(self):
        """The single selected picture object that has an image, or None (with a hint)."""
        objs = self.sel_objs()
        if len(objs) != 1 or objs[0].get('type') != 'picture':
            self.hint('Select a single picture first.'); return None
        o = objs[0]
        if not o.get('src') or not pixmap_for(self.site, o['src']) or pixmap_for(self.site, o['src']).isNull():
            self.hint('That picture has no image yet — add one first.'); return None
        return o

    def cutout_studio(self, o=None):
        """Open Cutout Studio on the selected picture; store the transparent result as a
        NEW asset and point the picture at it (same mechanism as an imported picture)."""
        o = o or self._selected_picture()
        if not o: return
        pm = pixmap_for(self.site, o.get('src'))
        if not pm or pm.isNull():
            self.hint('That picture has no image to cut out yet.'); return
        dlg = CutoutStudio(self, pm.toImage())
        if not dlg.exec() or dlg.result_rgba is None: return
        qi = rgba_to_qimage(dlg.result_rgba)               # transparent-background RGBA
        ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); qi.save(buf, 'PNG')
        uri = 'data:image/png;base64,' + base64.b64encode(bytes(ba)).decode()
        self.commit()
        o['src'] = add_asset(self.site, uri)               # new key in the document image store
        self.site.setdefault('assetnames', {})[o['src']] = 'Cutout'
        self.refresh()
        self.hint('Background removed. The cut-out picture replaces the original in this frame.')

    def open_photolab(self, o=None):
        """PhotoLab: live Brightness/Contrast/Saturation/Sharpness/Warmth/Hue sliders over the
        selected picture. On OK, apply_photolab() runs once at full resolution and the result is
        stored as a NEW asset (same store pattern as adjust_picture)."""
        if not _HAS_PIL:
            QMessageBox.information(self, APP, 'PhotoLab needs the Pillow library '
                                   '(e.g. sudo pacman -S python-pillow). Or use Edit in PAINTcanvas.')
            return
        o = o or self._selected_picture()
        if not o: return
        key = o.get('src'); src = self.site.get('assets', {}).get(key)
        if not src or not src.startswith('data:image'):
            self.hint('That picture has no image to adjust yet.'); return
        pm = pixmap_for(self.site, key)
        dlg = PhotoLabDialog(self, pm.toImage())
        if not dlg.exec() or dlg.is_identity(): return
        try:
            qi = QImage(); qi.loadFromData(QByteArray.fromBase64(src.split(',', 1)[1].encode()))
            if qi.isNull(): return
            out = _pil2q(apply_photolab(_q2pil(qi), dlg.params))   # full-res, once
            ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); out.save(buf, 'PNG'); buf.close()
            uri = 'data:image/png;base64,' + bytes(ba.toBase64()).decode()
            self.commit()
            o['src'] = add_asset(self.site, uri)               # NEW asset, keep the original
            self.site.setdefault('assetnames', {})[o['src']] = 'PhotoLab'
            self.dirty = True; self.refresh(); self.hint('PhotoLab adjustment applied.')
        except Exception as ex:
            QMessageBox.warning(self, APP, f'Could not apply PhotoLab:\n{ex}')

    def _apply_picture(self, o, uri):
        self.commit(); o['src'] = add_asset(self.site, uri)
        pm = pixmap_for(self.site, o['src'])
        if pm and not pm.isNull() and o['w'] == DEF['picture']['w'] and o['h'] == DEF['picture']['h']:
            o['h'] = round(o['w'] * pm.height() / pm.width())
        self.refresh()

    # ------------------------------------------------------------ Assets panel
    def _set_asset_filter(self, fk):
        self.asset_filter = fk
        is_lib = (fk == 'library')
        if hasattr(self, 'lib_combo'):
            self.lib_combo.setVisible(is_lib)
            if is_lib and self.lib_combo.count() == 0:    # populate categories on first use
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

    def _fill_clipart_assets(self):
        """Fill the Assets grid with the built-in, procedurally-drawn Clip Art / Samples
        library, grouped under category headers. Each thumbnail carries its motif key;
        double-click / drag inserts it onto the page as an editable SVG picture object."""
        hdr_col = self.palette().color(QPalette.Highlight)
        for cat, motifs in CLIPART:
            h = QListWidgetItem(cat)
            h.setFlags(Qt.NoItemFlags)
            h.setData(Qt.UserRole + 2, 'hdr')
            f = h.font(); f.setBold(True); f.setPointSizeF(f.pointSizeF() + 0.5); h.setFont(f)
            h.setForeground(hdr_col)
            self.asset_list.addItem(h)
            for mkey, name in motifs:
                pm = QPixmap()
                pm.loadFromData(base64.b64decode(clipart_uri(mkey).split(',', 1)[1]))
                icon = QIcon(pm.scaled(80, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation)) if not pm.isNull() else QIcon()
                it = QListWidgetItem(icon, '')
                it.setData(Qt.UserRole, mkey); it.setData(Qt.UserRole + 1, 'clipart')
                it.setToolTip(f'{name} — {cat}')
                self.asset_list.addItem(it)
        if hasattr(self.asset_list, 'relayout'): self.asset_list.relayout()

    def place_clipart(self, mkey, scene_pt):
        """Register a clip-art motif as an SVG asset and place it on the current page as an
        editable picture object centred on `scene_pt`."""
        if not mkey: return
        key = add_asset(self.site, clipart_uri(mkey))
        name = next((n for _c, ms in CLIPART for k, n in ms if k == mkey), mkey)
        self.site.setdefault('assetnames', {})[key] = name
        self.place_asset_at(key, scene_pt)

    def refresh_assets(self):
        """Fill the Assets panel with a thumbnail of every image in the site."""
        if not hasattr(self, 'asset_list'): return
        self.asset_list.clear()
        if getattr(self, 'asset_filter', 'all') == 'library':
            self._fill_library_assets(); return
        if getattr(self, 'asset_filter', 'all') == 'clipart':
            self._fill_clipart_assets(); return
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
        if paths: self._add_asset_paths(paths)

    def asset_add_folder(self):
        d = QFileDialog.getExistingDirectory(self, 'Add every picture in a folder', os.path.expanduser('~/Pictures'))
        if not d: return
        exts = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.bmp', '.tif', '.tiff')
        paths = [os.path.join(dp, f) for dp, _dn, fns in os.walk(d) for f in fns if f.lower().endswith(exts)]
        if paths: self._add_asset_paths(sorted(paths))
        else: self.hint('No pictures found in that folder.')

    def _add_asset_paths(self, paths):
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
        cc = self.view.mapToScene(self.view.viewport().rect().center())
        if it and it.data(Qt.UserRole + 1) == 'clipart':  # a built-in clip-art motif
            self.place_clipart(it.data(Qt.UserRole), cc); return
        key = it.data(Qt.UserRole) if it else None
        if not key: return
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

    def insert_picture_from_path(self, path):
        """Core (testable) insert used by Insert ▸ Picture from Library…: embed the image
        file exactly as pick_picture does (same data-URI embedding/aspect sizing) and add a
        new picture object centred on the page. Returns the new object, or None on failure."""
        if not path or not os.path.isfile(path): return None
        try:
            uri = self.picture_uri(path)
        except OSError:
            return None
        if not uri: return None
        key = add_asset(self.site, uri)
        try:
            cc = self.view.mapToScene(self.view.viewport().rect().center())
        except Exception:
            cc = QPointF(self.site['width'] / 2, self.site['height'] / 2)
        o = self._picture_at(key, cc)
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
            req = urllib.request.Request(url, headers={'User-Agent': 'PAGEdesigner'})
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

    def html_dialog(self, o):
        ed = QPlainTextEdit(o.get('code', '')); f = ed.font(); f.setFamily('monospace'); f.setStyleHint(QFont.Monospace); ed.setFont(f)
        dlg = QDialog(self); dlg.setWindowTitle('Edit HTML Fragment'); dlg.resize(620, 400); lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('This code is placed into the page exactly as written when you preview or publish.')); lay.addWidget(ed)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if dlg.exec(): self.commit(); o['code'] = ed.toPlainText(); self.refresh()

    def form_dialog(self, o):
        fields = QPlainTextEdit('\n'.join(o.get('fields', []))); fields.setMinimumHeight(140)
        sub = QLineEdit(o.get('submit', 'Send'))
        dlg = form_dialog(self, 'Edit Form', [('Fields (one per line):', fields), ('Button text:', sub)],
                          QLabel('Published forms need a form handler on your web host to send their contents.'))
        if dlg.exec():
            self.commit(); o['fields'] = [x.strip() for x in fields.toPlainText().splitlines() if x.strip()]; o['submit'] = sub.text() or 'Send'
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
        rows = (('none', 'No link', None), ('page', 'A page in this publication', pages), ('url', 'A website', url),
                ('file', 'A document (PDF, Word…)', docrow), ('email', 'An email address', mail))
        for i, (k, lbl, w) in enumerate(rows):
            rb = QRadioButton(lbl); grp.addButton(rb); rbs[k] = rb; form.addWidget(rb, i, 0)
            if w: form.addWidget(w, i, 1)
        if L.get('type') == 'page': pages.setCurrentIndex(max(0, pages.findData(L.get('target'))))
        if L.get('type') == 'file' and docs.findData(L.get('target')) >= 0: docs.setCurrentIndex(docs.findData(L.get('target')))
        rbs.get(L.get('type') or 'none', rbs['none']).setChecked(True)
        pages.activated.connect(lambda *_: rbs['page'].setChecked(True)); url.textEdited.connect(lambda *_: rbs['url'].setChecked(True))
        mail.textEdited.connect(lambda *_: rbs['email'].setChecked(True)); docs.activated.connect(lambda *_: rbs['file'].setChecked(True))
        if L.get('type') == 'url':
            tb = QPushButton(ticon(['internet-web-browser'], ''), 'Open in Browser')
            tb.clicked.connect(lambda: open_external(url.text().strip())); form.addWidget(tb, 2, 2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if not dlg.exec(): return False
        if rbs['page'].isChecked(): return {'type': 'page', 'target': pages.currentData()}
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
                    req.setRawHeader(b'User-Agent', b'Mozilla/5.0 (X11; Linux x86_64) PAGEdesigner-link-check')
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

    def calendar_wizard(self):
        """Insert a month calendar as a table."""
        import calendar, datetime
        from PySide6.QtWidgets import QComboBox, QSpinBox
        today = datetime.date.today()
        mcb = QComboBox(); mcb.addItems([calendar.month_name[i] for i in range(1, 13)]); mcb.setCurrentIndex(today.month - 1)
        ycb = QSpinBox(); ycb.setRange(1900, 2200); ycb.setValue(today.year)
        start = QComboBox(); start.addItems(['Monday', 'Sunday'])
        dlg = form_dialog(self, 'Calendar', [('Month:', mcb), ('Year:', ycb), ('Week starts on:', start)],
                          QLabel('Inserts a month calendar as a table you can restyle and edit.'))
        if not dlg.exec(): return
        fwd = 0 if start.currentIndex() == 0 else 6
        cal = calendar.Calendar(fwd); mon = mcb.currentIndex() + 1; yr = ycb.value()
        names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
        head = names[fwd:] + names[:fwd]
        cells = [head] + [[str(d) if d else '' for d in wk] for wk in cal.monthdayscalendar(yr, mon)]
        c = self.view.mapToScene(self.view.viewport().rect().center())
        t = mk('table', 0, 0, 430, 0); t['cells'] = cells
        t['x'] = self.view.snap(max(0, c.x() - 215)); t['y'] = self.view.snap(max(0, c.y() - 120))
        t['h'] = max(120, len(cells) * 34 + 8)
        self.add_object(t)

    def chart_dialog(self, o=None):
        """Insert or edit a bar / line / pie chart."""
        from PySide6.QtWidgets import QComboBox, QLineEdit, QPlainTextEdit
        editing = o is not None
        kinds = [('bar', 'Bar chart'), ('line', 'Line chart'), ('pie', 'Pie chart')]
        kcb = QComboBox()
        for k, lbl in kinds: kcb.addItem(lbl, k)
        if editing:
            kcb.setCurrentIndex(next((i for i, (k, _) in enumerate(kinds) if k == o.get('kind')), 0))
        title = QLineEdit(o.get('title') if editing else 'Quarterly sales')
        box = QPlainTextEdit(); box.setFixedHeight(120)
        rows = (o.get('data') if editing else None) or [['Q1', 12], ['Q2', 19], ['Q3', 9], ['Q4', 16]]
        box.setPlainText('\n'.join(f'{r[0]}, {r[1]:g}' for r in rows))
        dlg = form_dialog(self, 'Chart', [('Type:', kcb), ('Title:', title), ('Data:', box)],
                          QLabel('One “label, value” per line — for example:  Q1, 12'))
        if not dlg.exec(): return
        parsed = []
        for line in box.toPlainText().splitlines():
            line = line.strip()
            if not line: continue
            if ',' in line:
                a, _, b = line.rpartition(',')
            else:
                parts = line.rsplit(None, 1)
                if len(parts) != 2: continue
                a, b = parts
            try:
                parsed.append([a.strip(), float(b.strip())])
            except ValueError:
                continue
        if not parsed:
            QMessageBox.warning(self, APP, 'No valid data rows — use “label, value” on each line.'); return
        if editing:
            self.commit(); o['kind'] = kcb.currentData(); o['title'] = title.text(); o['data'] = parsed; self.refresh()
        else:
            c = self.view.mapToScene(self.view.viewport().rect().center())
            obj = mk('chart', 0, 0, 380, 260)
            obj['kind'] = kcb.currentData(); obj['title'] = title.text(); obj['data'] = parsed
            obj['x'] = self.view.snap(max(0, c.x() - 190)); obj['y'] = self.view.snap(max(0, c.y() - 130))
            self.add_object(obj)

    def qr_dialog(self, o=None):
        """Insert or edit a QR code."""
        from PySide6.QtWidgets import QLineEdit
        editing = o is not None
        txt = QLineEdit(o.get('text') if editing else 'https://')
        dlg = form_dialog(self, 'QR Code', [('Links to:', txt)],
                          QLabel('A web address, an email (mailto:…), a phone number (tel:…) or any text.'))
        if not dlg.exec(): return
        val = txt.text().strip()
        if not val: return
        if editing:
            self.commit(); o['text'] = val; self.refresh()
        else:
            c = self.view.mapToScene(self.view.viewport().rect().center())
            obj = mk('qr', 0, 0, 160, 160); obj['text'] = val
            obj['x'] = self.view.snap(max(0, c.x() - 80)); obj['y'] = self.view.snap(max(0, c.y() - 80))
            self.add_object(obj)

    def _load_assets(self):
        try:
            import importlib.util as _I
            p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'page_assets.py')
            spec = _I.spec_from_file_location('page_assets', p); mod = _I.module_from_spec(spec); spec.loader.exec_module(mod)
            return mod.ASSETS()
        except Exception:
            return []

    def _asset_thumb(self, a, box=110):
        from PySide6.QtGui import QImage, QPainter, QPixmap
        w, h = a['w'], a['h']; scale = min(box / w, box / h)
        img = QImage(max(1, int(w * scale)), max(1, int(h * scale)), QImage.Format_ARGB32); img.fill(Qt.transparent)
        p = QPainter(img); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        p.scale(scale, scale)
        for (ty, x, y, ww, hh, props) in a['objs']:
            o = mk(ty, x, y, ww, hh, **props)
            p.save(); p.translate(x, y)
            try: paint_obj(p, o, None, None, edit=False)
            except Exception: pass
            p.restore()
        p.end()
        return QPixmap.fromImage(img)

    def insert_asset(self, a):
        """Drop an asset's objects onto the current page, centred, all selected."""
        c = self.view.mapToScene(self.view.viewport().rect().center())
        ox = self.view.snap(max(0, c.x() - a['w'] / 2)); oy = self.view.snap(max(0, c.y() - a['h'] / 2))
        self.commit()
        ids = []
        for (ty, x, y, ww, hh, props) in a['objs']:
            o = mk(ty, ox + x, oy + y, ww, hh, **props)
            self.layer().append(o); ids.append(o['id'])
        self.sel = ids
        self.refresh()
        self.hint(f'Inserted {a["name"].lower()} — drag it where you like; everything stays editable.')

    def insert_asset_dialog(self):
        """A gallery of ready-made callouts, badges, banners, arrows and decorations."""
        from PySide6.QtWidgets import (QDialog, QVBoxLayout, QScrollArea, QGridLayout,
                                       QToolButton, QWidget, QFrame)
        assets = self._load_assets()
        if not assets:
            self.hint('The asset library is unavailable (page_assets.py not found).'); return
        dlg = QDialog(self); dlg.setWindowTitle('Insert an asset'); dlg.setWindowFlag(Qt.Window, True); dlg.resize(760, 650)
        outer = QVBoxLayout(dlg); outer.setContentsMargins(0, 0, 0, 0)
        area = QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QFrame.NoFrame); outer.addWidget(area)
        inner = QWidget(); area.setWidget(inner); vl = QVBoxLayout(inner)
        vl.addWidget(QLabel('<b>Assets</b> — click one to drop it on the page. Everything stays editable: '
                            'recolour it, retype the words, resize it.'))
        cats = {}
        for a in assets:
            cats.setdefault(a['cat'], []).append(a)
        for cat in ('Callouts', 'Badges', 'Banners', 'Arrows & pointers', 'Decorative'):
            if cat not in cats:
                continue
            lab = QLabel(cat); lab.setStyleSheet('font-weight:600;margin-top:12px;color:palette(highlight)'); vl.addWidget(lab)
            grid = QGridLayout(); grid.setSpacing(10); grid.setColumnStretch(5, 1); vl.addLayout(grid)
            for i, a in enumerate(cats[cat]):
                b = QToolButton(); b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
                pm = self._asset_thumb(a, 112)
                b.setIcon(pm); b.setIconSize(pm.size())
                b.setText(a['name']); b.setCursor(Qt.PointingHandCursor); b.setAutoRaise(True); b.setFixedWidth(140)
                b.clicked.connect(lambda _=0, aa=a: (self.insert_asset(aa), dlg.accept()))
                grid.addWidget(b, i // 5, i % 5, Qt.AlignLeft | Qt.AlignTop)
        vl.addStretch()
        dlg.show(); self._asset_dlg = dlg

    def mail_merge(self):
        """Duplicate the current page once per CSV record, replacing {{field}} tokens."""
        import csv, copy
        path, _ = QFileDialog.getOpenFileName(self, 'Choose a CSV data file', '', 'CSV files (*.csv);;All files (*)')
        if not path: return
        try:
            with open(path, newline='', encoding='utf-8-sig') as fh:
                data = list(csv.DictReader(fh))
        except Exception as e:
            QMessageBox.warning(self, APP, f'Could not read that CSV file:\n{e}'); return
        data = [r for r in data if any((v or '').strip() for v in r.values())]
        if not data:
            QMessageBox.information(self, APP, 'That CSV has no data rows.'); return
        fields = [f for f in data[0].keys() if f]
        if QMessageBox.question(self, 'Mail Merge',
                f'Found {len(data)} record(s).\n\nFields you can use as {{{{tokens}}}} in text and table cells:\n  '
                + ', '.join(fields) + '\n\nThis duplicates the CURRENT page once per record. Continue?',
                QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
            return
        base = self.page(); self.commit()
        idx = self.site['pages'].index(base) + 1; first_new = None
        for n, rec in enumerate(data):
            label = (rec.get(fields[0], '') or f'Record {n + 1}').strip() if fields else f'Record {n + 1}'
            np = add_page(self.site, f'{base["title"]} — {label}', level=base.get('level', 0),
                          index=idx + n, master=base.get('master'))
            objs = []
            for o in base['objects']:
                no = copy.deepcopy(o); no['id'] = uid()
                if no.get('html'): no['html'] = _merge_tokens(no['html'], rec)
                if no.get('cells'): no['cells'] = [[_merge_tokens(cl, rec) for cl in row] for row in no['cells']]
                objs.append(no)
            np['objects'] = objs
            if first_new is None: first_new = np['id']
        self.goto_page(first_new)
        QMessageBox.information(self, APP, f'Created {len(data)} merged page(s). Review them before printing or exporting.')

    def insert_page_dialog(self):
        title = QLineEdit('New Page')
        pos = QComboBox(); pos.addItems(['After the current page', 'Before the current page', 'At the end of the publication'])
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
        title = QLineEdit(p['title'])
        mas = QComboBox(); [mas.addItem(m['name'], m['id']) for m in self.site['masters']]; mas.setCurrentIndex(max(0, mas.findData(p['master'])))
        hh = QSpinBox(); hh.setRange(0, 30000); hh.setSpecialValueText('Document default'); hh.setValue(p.get('height') or 0); hh.setSuffix(' px')
        bgc = [p.get('bg', '')]
        bgb = ColorButton(p.get('bg') or self.master_of(p).get('bg'), lambda c: (bgc.__setitem__(0, c), bgb.setIcon(swatch_icon(c or self.master_of(p).get('bg'), 18))), 'Page background', allow_none=True)
        bgb.setToolTip('Choose None to use the master page background')
        dlg = form_dialog(self, 'Page Properties', [('Page name:', title), ('Master page:', mas),
                                                    ('Page height:', hh), ('Background:', bgb)])
        if not dlg.exec(): return
        self.commit()
        p.update(title=title.text().strip() or p['title'], master=mas.currentData(),
                 height=hh.value() or None, bg=bgc[0])
        self.refresh()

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
                                 'Shadow/glow/reflection/bevel also publish as CSS; feather is print/PDF only. '
                                 'Tip: a drop shadow with blur 0 becomes a solid offset outline.'))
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

    def _find_replace_targets(self):
        """Every text-bearing object across all pages AND master pages, de-duplicated
        (a master object placed on several pages is the same dict), in a stable order."""
        out, seen = [], set()
        for m in self.site.get('masters', []):
            for o in m.get('objects', []):
                if o.get('type') in ('text', 'artistic', 'button') and o.get('html') and o['id'] not in seen:
                    seen.add(o['id']); out.append(o)
        for pg in self.site['pages']:
            for o in pg.get('objects', []):
                if o.get('type') in ('text', 'artistic', 'button') and o.get('html') and o['id'] not in seen:
                    seen.add(o['id']); out.append(o)
        return out

    def find_replace_dialog(self):
        """Find text across every text / artistic / button object on all pages and
        replace it — tag-safe, so the HTML markup is never corrupted. Match-case,
        Replace (first match) and Replace All."""
        from PySide6.QtWidgets import QLineEdit
        dlg = QDialog(self); dlg.setWindowTitle('Find & Replace'); dlg.resize(440, 0)
        v = QVBoxLayout(dlg); form = QFormLayout(); v.addLayout(form)
        find = QLineEdit(); repl = QLineEdit()
        try:
            if self.editor and self.editor.textCursor().hasSelection():
                find.setText(self.editor.textCursor().selectedText())
        except Exception:
            pass
        form.addRow('Find what:', find); form.addRow('Replace with:', repl)
        case = QCheckBox('Match case'); case.setChecked(False); form.addRow('', case)
        info = QLabel('Searches the text on every page (and master pages). Replacement is '
                      'tag-safe, so formatting stays intact.')
        info.setWordWrap(True); info.setStyleSheet('color:palette(placeholder-text)'); v.addWidget(info)
        row = QHBoxLayout(); row.addStretch()
        bReplace = QPushButton('Replace'); bAll = QPushButton('Replace All'); bClose = QPushButton('Close')
        for b in (bReplace, bAll, bClose): row.addWidget(b)
        v.addLayout(row)
        def total():
            f = find.text()
            if not f: return 0
            return sum(_count_text_in_html(o.get('html', ''), f, case.isChecked()) for o in self._find_replace_targets())
        def do_replace(all_):
            f = find.text()
            if not f:
                self.hint('Type the text to find first.'); return
            targets = self._find_replace_targets()
            if total() == 0:
                QMessageBox.information(self, 'Find & Replace', f'“{f}” was not found.'); return
            self.commit()
            done = 0
            for o in targets:
                if not all_ and done:
                    break
                remaining = 0 if all_ else (1 - done)
                new_html, k = _replace_text_in_html(o.get('html', ''), f, repl.text(),
                                                    match_case=case.isChecked(), count=remaining)
                if k:
                    o['html'] = new_html; done += k
            if done:
                self.dirty = True; self.refresh()
                self.hint(f'Replaced {done} occurrence' + ('' if done == 1 else 's') + f' of “{f}”.')
            else:
                self.hint(f'“{f}” was not found.')
        bReplace.clicked.connect(lambda: do_replace(False))
        bAll.clicked.connect(lambda: do_replace(True))
        bClose.clicked.connect(dlg.accept)
        dlg.exec()

    def _toc_entries(self, exclude_id=None):
        """(title, page-number) for each document page, in order. Page number mirrors the
        'Page Number Field' numbering (1-based position in site['pages'])."""
        out = []
        for i, p in enumerate(self.site['pages'], 1):
            if p['id'] == exclude_id: continue
            out.append((p.get('title') or p.get('file') or f'Page {i}', i))
        return out

    def _toc_html(self, title, exclude_id=None):
        """Build the HTML for a Table of Contents text frame: an optional heading, then one
        hyperlinked line per page with a dot leader and the page number. wcpage:<id> links
        resolve both in-editor and on publish, matching the site-index object."""
        lines = []
        if title:
            lines.append('<p><span style="font-size:22px; font-weight:bold;">%s</span></p>' % esc(title))
        for p in self.site['pages']:
            if p['id'] == exclude_id: continue
            n = self.site['pages'].index(p) + 1
            lines.append('<p><a href="wcpage:%s"><span style="text-decoration:none; color:inherit;">%s</span></a>'
                         '&nbsp;&middot;&nbsp;%d</p>'
                         % (p['id'], esc(p.get('title') or p.get('file') or 'Page'), n))
        return ''.join(lines)

    def insert_toc(self):
        """Insert a Table of Contents — a normal editable text frame listing every page
        with its page number. Remembers it is a TOC (toc=True) so it can be regenerated."""
        from PySide6.QtWidgets import QLineEdit
        title = QLineEdit('Contents')
        skip = QCheckBox('Leave out the page this TOC sits on'); skip.setChecked(True)
        dlg = form_dialog(self, 'Table of Contents', [('Heading:', title), ('', skip)],
                          QLabel('Lists every page and its page number. It is an ordinary text\n'
                                 'frame afterwards — edit it freely, or use Insert ▸ Update Table\n'
                                 'of Contents to rebuild it from the current page list.'))
        if not dlg.exec(): return
        page = self.page()
        exclude = page['id'] if skip.isChecked() else None
        html = self._toc_html(title.text().strip(), exclude)
        c = self.view.mapToScene(self.view.viewport().rect().center())
        o = mk('text', 0, 0, 340, max(120, 28 + 26 * (len(self.site['pages']) + 1)))
        o['html'] = html
        o['toc'] = True; o['toc_title'] = title.text().strip(); o['toc_skip_self'] = skip.isChecked()
        o['x'] = self.view.snap(max(0, c.x() - o['w'] / 2)); o['y'] = self.view.snap(max(0, c.y() - o['h'] / 2))
        self.add_object(o)
        self.hint('Table of Contents inserted — it is an ordinary text frame you can style and edit.')

    def update_toc(self):
        """Rebuild every Table-of-Contents frame in the document from the current pages."""
        tocs = [o for pg in self.site['pages'] for o in pg.get('objects', []) if o.get('toc')]
        tocs += [o for m in self.site.get('masters', []) for o in m.get('objects', []) if o.get('toc')]
        if not tocs:
            self.hint('No Table of Contents to update — insert one from the Insert menu first.'); return
        self.commit()
        for o in tocs:
            owner = next((pg for pg in self.site['pages'] if o in pg.get('objects', [])), None)
            exclude = owner['id'] if (o.get('toc_skip_self') and owner) else None
            o['html'] = self._toc_html(o.get('toc_title', 'Contents'), exclude)
        self.dirty = True; self.refresh()
        self.hint(f'Updated {len(tocs)} Table of Contents.')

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
        if not objs:
            self.hint('Select a picture, shape or text frame first.'); return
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

    def toggle_wrap(self):
        objs = [o for o in self.sel_objs() if o['type'] in ('picture', 'shape')]
        if not objs: return
        self.commit()
        v = not objs[0].get('wrap')
        for o in objs: o['wrap'] = v
        self.refresh()
        self.hint('Overlapping frame text now wraps around this object.' if v else 'Text wrap turned off.')

    def scheme_dialog(self):
        """PagePlus-style Colour Scheme panel: pick a different scheme for the current
        template to re-colour the whole document live, or click a role swatch to edit
        that one scheme colour. Works retroactively via the stored role->hex rolemap
        (see apply_scheme / remap_role); doc_schemes decides what is on offer, which
        for a blank doc is the built-ins and for a template is its own scheme first."""
        from PySide6.QtWidgets import (QListWidget, QListWidgetItem, QHBoxLayout, QVBoxLayout,
                                        QGridLayout, QWidget, QScrollArea)
        serif = self.site.get('serif') if isinstance(self.site.get('serif'), dict) else None
        offered = doc_schemes(self.site)   # ordered {name: cols}

        # Blank doc with no template: synthesise a rolemap from the most-used colours
        # so the swatch editor still works (no scheme list to switch between though).
        if not serif:
            used = {}
            map_colors(self.site, lambda c: (used.__setitem__(norm_hex(c), used.get(norm_hex(c), 0) + 1) if norm_hex(c) else None) or c)
            top = [h for h, _ in sorted(used.items(), key=lambda kv: -kv[1]) if h][:8]
            if not top:
                self.hint('Colour schemes apply to template-based documents — this page has no colours to remap yet.')
                return
            self.site['serif'] = serif = {'key': None, 'name': self.site.get('name', 'Document'),
                                          'scheme': None, 'rolemap': {('colour %d' % (i + 1)): h for i, h in enumerate(top)}}

        dlg = QDialog(self); dlg.setWindowTitle('Colour Scheme'); dlg.resize(480, 560)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel('<b>Colour scheme.</b> Pick a scheme to re-colour the whole publication at '
                           'once, or click a swatch below to change just that one colour everywhere.'))

        lst = QListWidget(); names = list(offered.keys())
        for nm in names:
            it = QListWidgetItem('  ' + nm); it.setData(Qt.UserRole, nm)
            cols = [c for c in offered[nm] if norm_hex(c)][:6]
            pm = QPixmap(72, 20); pm.fill(Qt.transparent)
            from PySide6.QtGui import QPainter
            pr = QPainter(pm)
            for i, c in enumerate(cols or ['#cccccc']):
                pr.fillRect(i * 12, 0, 12, 20, QColor(c))
            pr.end(); it.setIcon(QIcon(pm))
            lst.addItem(it)
        cur = serif.get('scheme')
        if cur in names:
            lst.setCurrentRow(names.index(cur))
        elif names:
            lst.setCurrentRow(0)
        if names:
            v.addWidget(QLabel('Available schemes:')); v.addWidget(lst, 1)
        else:
            v.addWidget(QLabel('<i>No alternative schemes for this document — you can still edit the '
                               'colours below.</i>'))

        # Per-role swatch grid, rebuilt from the live rolemap after every change.
        v.addWidget(QLabel('Scheme colours — click to change one everywhere:'))
        area = QScrollArea(); area.setWidgetResizable(True); area.setMaximumHeight(180); v.addWidget(area)
        holder = QWidget(); grid = QGridLayout(holder); area.setWidget(holder)

        def rebuild_swatches():
            while grid.count():
                it = grid.takeAt(0); w = it.widget()
                if w:
                    w.deleteLater()
            rm = serif.get('rolemap') or {}
            for i, role in enumerate(rm):
                grid.addWidget(QLabel(role), i // 2, (i % 2) * 2)
                def edit(c, role=role):
                    if norm_hex(c) and norm_hex(c) != norm_hex((serif.get('rolemap') or {}).get(role)):
                        self.commit()
                        n = remap_role(self.site, role, c)
                        self.refresh(); rebuild_swatches()
                        self.hint('Changed %s in %d place(s).' % (role, n))
                grid.addWidget(ColorButton(rm[role], edit, 'Change the "%s" colour' % role),
                               i // 2, (i % 2) * 2 + 1)
        rebuild_swatches()

        def apply_selected():
            it = lst.currentItem()
            if not it:
                return
            nm = it.data(Qt.UserRole); cols = offered.get(nm)
            if not cols or nm == serif.get('scheme'):
                return
            self.commit()
            n = apply_scheme(self.site, cols, nm)
            self.refresh(); rebuild_swatches()
            self.hint('Switched to scheme "%s" — %d colour(s) remapped.' % (nm, n))

        bb = QDialogButtonBox()
        if names:
            ap = bb.addButton('Apply scheme', QDialogButtonBox.ApplyRole)
            ap.clicked.connect(apply_selected)
            lst.itemDoubleClicked.connect(lambda *_: apply_selected())
        bb.addButton(QDialogButtonBox.Close).clicked.connect(dlg.accept)
        v.addWidget(bb)
        dlg.exec()

    def replace_colour_dialog(self):
        """Find a colour used anywhere in the publication and replace it everywhere."""
        from PySide6.QtWidgets import QListWidget, QListWidgetItem, QHBoxLayout, QVBoxLayout
        used = {}
        def rec(c):
            n = norm_hex(c)
            if n:
                used[n] = used.get(n, 0) + 1
            return c
        map_colors(self.site, rec)
        if not used:
            self.hint('No colours found to replace.'); return
        dlg = QDialog(self); dlg.setWindowTitle('Replace Colour'); dlg.resize(440, 460)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel('<b>Replace a colour everywhere.</b> Pick a colour used in this publication, '
                           'then the colour to change it to. It is swapped on every page at once.'))
        lst = QListWidget()
        for hx, ct in sorted(used.items(), key=lambda kv: -kv[1]):
            it = QListWidgetItem(f'   {hx}      used {ct}×'); it.setData(Qt.UserRole, hx)
            pm = QPixmap(26, 26); pm.fill(QColor(hx)); it.setIcon(QIcon(pm))
            lst.addItem(it)
        lst.setCurrentRow(0); v.addWidget(lst, 1)
        to = ['#000000']
        row = QHBoxLayout(); row.addWidget(QLabel('Change to:'))
        row.addWidget(ColorButton(to[0], lambda c: to.__setitem__(0, c or '#000000'), 'New colour'))
        row.addStretch(); v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText('Replace')
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
        if not dlg.exec() or not lst.currentItem():
            return
        src = lst.currentItem().data(Qt.UserRole); dst = to[0]
        if norm_hex(src) == norm_hex(dst):
            return
        self.commit()
        n = [0]
        def swap(c):
            if norm_hex(c) == norm_hex(src):
                n[0] += 1; return dst
            return c
        map_colors(self.site, swap)
        self.refresh()
        self.hint(f'Replaced {src} with {dst} in {n[0]} place(s).')

    def bitmap_fill_dialog(self):
        """Fill the selected shape(s) with a picture or a texture (stretched or tiled).
        Offers a Browse-for-image option AND a picker over the local texture library at
        ~/.local/share/justapps/textures (your own installed textures — read live, never
        copied into the app)."""
        import base64, mimetypes, os
        from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QComboBox, QScrollArea,
                                       QGridLayout, QToolButton, QWidget, QPushButton, QDialogButtonBox)
        from PySide6.QtGui import QPixmap, QIcon
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        objs = [o for o in self.sel_objs() if o['type'] in ('shape', 'text', 'button')]
        if not objs:
            self.hint('Select a shape, text box or button first, then choose a picture fill.'); return
        TEXDIR = os.path.expanduser('~/.local/share/justapps/textures')
        chosen = {'uri': None, 'name': None}

        def to_uri(path, maxpx=900):
            pm = QPixmap(path)
            if pm.isNull():
                try:
                    data = open(path, 'rb').read(); mime = mimetypes.guess_type(path)[0] or 'image/png'
                    return 'data:%s;base64,%s' % (mime, base64.b64encode(data).decode())
                except Exception:
                    return None
            if pm.width() > maxpx:
                pm = pm.scaledToWidth(maxpx, Qt.SmoothTransformation)
            ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); pm.save(buf, 'JPEG', 85)
            return 'data:image/jpeg;base64,' + base64.b64encode(bytes(ba)).decode()

        dlg = QDialog(self); dlg.setWindowTitle('Picture / Texture Fill'); dlg.resize(560, 580)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel('Fill the selected shape with a picture or a texture instead of a flat colour. '
                           'Outline, corners and shadow still apply over the top.'))
        sel_lbl = QLabel('No fill image chosen yet.'); sel_lbl.setStyleSheet('color:palette(placeholder-text)')
        row = QHBoxLayout(); bbrowse = QPushButton('Browse for an image…'); row.addWidget(bbrowse); row.addWidget(sel_lbl, 1)
        v.addLayout(row)

        def browse():
            p, _ = QFileDialog.getOpenFileName(dlg, 'Choose a fill picture', _just_dir('pics'),
                                               'Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif);;All files (*)')
            if p:
                u = to_uri(p)
                if u:
                    chosen.update(uri=u, name=os.path.basename(p)); sel_lbl.setText('Chosen: ' + chosen['name'])
        bbrowse.clicked.connect(browse)

        # Recursive scan: every leaf folder that directly holds images becomes a
        # category, labelled by its path relative to the library (so nested collections
        # like "Edge Library Backgrounds / Ageing Textures / Rust" all show).
        def _scan_tex(root):
            out = []
            if os.path.isdir(root):
                for dp, _dns, fns in os.walk(root):
                    if any(f.lower().endswith(('.jpg', '.jpeg', '.png')) for f in fns):
                        rel = os.path.relpath(dp, root)
                        out.append(('Textures' if rel == '.' else rel.replace(os.sep, ' / '), dp))
            out.sort(key=lambda t: t[0].lower())
            return out

        def _tex_thumb(fp, px=90):
            from PySide6.QtGui import QImageReader
            r = QImageReader(fp); r.setAutoTransform(True); sz = r.size()
            if sz.isValid() and max(sz.width(), sz.height()) > px:
                if sz.width() >= sz.height():
                    r.setScaledSize(QSize(px, max(1, round(sz.height() * px / sz.width()))))
                else:
                    r.setScaledSize(QSize(max(1, round(sz.width() * px / sz.height())), px))
            im = r.read()
            return QPixmap.fromImage(im) if not im.isNull() else QPixmap()

        cats = _scan_tex(TEXDIR)
        if cats:
            v.addWidget(QLabel('<b>Texture library</b> — click a swatch to use it:'))
            catcombo = QComboBox()
            for lbl, dp in cats:
                catcombo.addItem(lbl, dp)
            v.addWidget(catcombo)
            area = QScrollArea(); area.setWidgetResizable(True); area.setMinimumHeight(280); v.addWidget(area, 1)
            holder = QWidget(); hv = QGridLayout(holder); area.setWidget(holder)

            def load_cat(idx):
                while hv.count():
                    it = hv.takeAt(0); w = it.widget()
                    if w:
                        w.deleteLater()
                d = catcombo.itemData(idx)
                if not d:
                    return
                files = sorted([f for f in os.listdir(d) if f.lower().endswith(('.jpg', '.jpeg', '.png'))])[:120]
                for i, fn in enumerate(files):
                    fp = os.path.join(d, fn)
                    tb = QToolButton(); tb.setIcon(QIcon(_tex_thumb(fp, 90))); tb.setIconSize(QSize(90, 90)); tb.setToolTip(fn)
                    tb.setCursor(Qt.PointingHandCursor); tb.setAutoRaise(True)
                    tb.clicked.connect(lambda _=0, fp=fp, fn=fn: (chosen.update(uri=to_uri(fp), name=fn), sel_lbl.setText('Chosen: ' + fn)))
                    hv.addWidget(tb, i // 4, i % 4)
            catcombo.currentIndexChanged.connect(load_cat); load_cat(0)
        else:
            v.addWidget(QLabel('<span style="color:gray">No local texture library found at '
                               '~/.local/share/justapps/textures — use Browse for an image.</span>'))

        mrow = QHBoxLayout(); mrow.addWidget(QLabel('How should it fit?'))
        mode = QComboBox(); mode.addItem('Stretch to fill the shape', 'stretch'); mode.addItem('Tile (repeat)', 'tile')
        mrow.addWidget(mode); mrow.addStretch(); v.addLayout(mrow)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText('Apply fill'); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        if dlg.exec() != QDialog.Accepted or not chosen['uri']:
            return
        self.commit()
        for o in objs:
            o['fillimg'] = chosen['uri']; o['fillmode'] = mode.currentData()
        self.refresh()
        self.hint('Picture fill applied — use Format ▸ Remove Picture Fill to go back to a colour.')

    def clear_fill_image(self):
        objs = [o for o in self.sel_objs() if o.get('fillimg')]
        if not objs:
            self.hint('Nothing selected has a picture fill.'); return
        self.commit()
        for o in objs:
            o.pop('fillimg', None); o.pop('fillmode', None)
        self.refresh()
        self.hint('Picture fill removed.')

    def guides_dialog(self):
        """Column/row guides laid inside the page margin — the DTP layout grid.
        Non-printing. Columns=1 and Rows=1 means no extra guides."""
        from PySide6.QtWidgets import QSpinBox, QDoubleSpinBox
        mm_px = self.site.get('margin_mm', 12.7) / 25.4 * 96
        cols = QSpinBox(); cols.setRange(1, 20); cols.setValue(self.site.get('cols', 1))
        cgut = QDoubleSpinBox(); cgut.setRange(0, 50); cgut.setDecimals(0); cgut.setSuffix(' mm'); cgut.setValue(self.site.get('colgut', 5))
        rows = QSpinBox(); rows.setRange(1, 20); rows.setValue(self.site.get('rows', 1))
        rgut = QDoubleSpinBox(); rgut.setRange(0, 50); rgut.setDecimals(0); rgut.setSuffix(' mm'); rgut.setValue(self.site.get('rowgut', 5))
        show = QCheckBox('Show guides'); show.setChecked(getattr(self, 'show_guides', True))
        dlg = form_dialog(self, 'Guides & Columns',
                          [('Columns:', cols), ('Column gutter:', cgut), ('Rows:', rows), ('Row gutter:', rgut), ('', show)],
                          QLabel('Guides are laid inside the page margin to divide it into columns and rows.\n'
                                 'They are on-screen aids only and never print. Set both to 1 to clear them.'))
        if not dlg.exec(): return
        self.commit()
        W, H = self.site['width'], self.site['height']
        if cols.value() == 1 and rows.value() == 1:
            self.site['guides'] = {'v': [], 'h': []}
        else:
            cg, rg = cgut.value() / 25.4 * 96, rgut.value() / 25.4 * 96
            cw = (W - 2 * mm_px - (cols.value() - 1) * cg) / cols.value()
            rh = (H - 2 * mm_px - (rows.value() - 1) * rg) / rows.value()
            v, x = [], mm_px
            for _ in range(cols.value()):
                v += [round(x, 1), round(x + cw, 1)]; x += cw + cg
            h, y = [], mm_px
            for _ in range(rows.value()):
                h += [round(y, 1), round(y + rh, 1)]; y += rh + rg
            self.site['guides'] = {'v': sorted(set(v)), 'h': sorted(set(h))}
        self.site.update(cols=cols.value(), colgut=cgut.value(), rows=rows.value(), rowgut=rgut.value())
        self.show_guides = show.isChecked()
        self.refresh()

    def document_setup(self):
        """Print page setup: pick a standard size (mm) or a custom one, and
        orientation. Canvas units are px @96dpi, so 1 px = 1/96 inch and the
        chosen millimetre size prints at true physical size (and exports to a
        correctly-sized PDF)."""
        from PySide6.QtWidgets import QComboBox, QDoubleSpinBox
        PRESETS = [('A4', 210, 297), ('A5', 148, 210), ('A6', 105, 148), ('A3', 297, 420),
                   ('US Letter', 216, 279), ('US Legal', 216, 356), ('Custom…', 0, 0)]
        to_px = lambda m: int(round(m / 25.4 * 96))
        to_mm = lambda p: p / 96 * 25.4
        combo = QComboBox(); [combo.addItem(n) for n, _, _ in PRESETS]
        wmm = QDoubleSpinBox(); wmm.setRange(10, 2000); wmm.setDecimals(0); wmm.setSuffix(' mm')
        hmm = QDoubleSpinBox(); hmm.setRange(10, 2000); hmm.setDecimals(0); hmm.setSuffix(' mm')
        land = QCheckBox('Landscape')
        marg = QDoubleSpinBox(); marg.setRange(0, 100); marg.setDecimals(0); marg.setSuffix(' mm')
        marg.setValue(round(self.site.get('margin_mm', 12.7)))
        cw, ch = round(to_mm(self.site['width'])), round(to_mm(self.site['height']))
        portrait_w, portrait_h = min(cw, ch), max(cw, ch)
        wmm.setValue(cw); hmm.setValue(ch); land.setChecked(self.site['width'] > self.site['height'])
        combo.setCurrentIndex(next((i for i, (n, w, h) in enumerate(PRESETS[:-1])
                                    if (w, h) == (portrait_w, portrait_h)), len(PRESETS) - 1))
        def on_preset():
            _, w, h = PRESETS[combo.currentIndex()]
            if w:
                wmm.setValue(h if land.isChecked() else w)
                hmm.setValue(w if land.isChecked() else h)
        combo.currentIndexChanged.connect(lambda *_: on_preset())
        def on_orient():
            if PRESETS[combo.currentIndex()][1]:          # a named preset → re-apply with orientation
                on_preset()
            else:                                          # custom → just swap width/height
                a, b = wmm.value(), hmm.value(); wmm.setValue(b); hmm.setValue(a)
        land.toggled.connect(lambda *_: on_orient())
        intent = QComboBox(); intent.addItems(['Print / PDF', 'eBook / Web'])
        intent.setCurrentIndex(0 if self.site.get('intent', 'print') == 'print' else 1)
        intent.setToolTip('Destination for this publication. Print/PDF composes for paper; eBook/Web for screens.')
        colmode = QComboBox(); colmode.addItems(['RGB', 'CMYK'])
        colmode.setCurrentIndex(1 if self.site.get('colormode', 'rgb') == 'cmyk' else 0)
        colmode.setToolTip('Primary colour mode. CMYK is an approximate on-screen preview — the PDF '
                           'writer still emits RGB (labelled honestly); hand off to a RIP for true separations.')
        dlg = form_dialog(self, 'Document Setup',
                          [('Page size:', combo), ('Width:', wmm), ('Height:', hmm), ('', land),
                           ('Margin guide:', marg), ('Intent:', intent), ('Primary colour mode:', colmode)],
                          QLabel('Applies to the whole document. Objects keep their positions;\n'
                                 'a bigger page gives more room, a smaller one may clip edges.\n'
                                 'The margin guide is a non-printing on-screen guide only.'))
        if not dlg.exec():
            return
        w, h = to_px(wmm.value()), to_px(hmm.value())
        if land.isChecked() and w < h: w, h = h, w
        if not land.isChecked() and w > h: w, h = h, w
        self.commit()
        self.site['width'], self.site['height'] = w, h
        self.site['margin_mm'] = marg.value()
        self.site['intent'] = 'print' if intent.currentIndex() == 0 else 'ebook'
        self.site['colormode'] = 'cmyk' if colmode.currentIndex() == 1 else 'rgb'
        for p in self.site['pages']:
            if p.get('height'):
                p['height'] = max(p['height'], h)
        self.refresh()
        self.hint(f'Document set to {wmm.value():.0f}×{hmm.value():.0f} mm ({w}×{h} px).')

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

    def _assign_master_from_combo(self, _idx):
        mid = self.master_assign.currentData()
        if not mid or self.edit_master: return
        # Assign to all selected pages in the tree if several are selected, else the current page.
        sel = [it.data(0, Qt.UserRole) for it in self.tree.selectedItems()]
        pages = [p for p in self.site['pages'] if p['id'] in sel] or [self.page()]
        self.commit()
        for p in pages: p['master'] = mid
        self.refresh()
        self.hint(f'Master {self.master_letter(mid)} applied to {len(pages)} page' + ('s.' if len(pages) != 1 else '.'))

    def assign_master_all(self):
        mid = self.master_assign.currentData()
        if not mid: return
        self.commit()
        for p in self.site['pages']: p['master'] = mid
        self.refresh(); self.hint(f'Master {self.master_letter(mid)} applied to every page.')

    def assign_master_parity(self, which):
        mid = self.master_assign.currentData()
        if not mid: return
        self.commit(); n = 0
        for i, p in enumerate(self.site['pages']):
            # page 1 is "odd" (1-based)
            is_odd = (i % 2 == 0)
            if (which == 'odd' and is_odd) or (which == 'even' and not is_odd):
                p['master'] = mid; n += 1
        self.refresh(); self.hint(f'Master {self.master_letter(mid)} applied to {n} {which} page' + ('s.' if n != 1 else '.'))

    def promote_to_master(self):
        """Promote the selected page objects onto the page's master (so they repeat on every
        page that uses that master). Thin wrapper over the existing move-to-master flow."""
        if self.edit_master: self.hint('Already editing a master page.'); return
        objs = [o for o in self.sel_objs() if not o.get('locked')]
        if not objs:
            self.hint('Select the page objects to promote to the master page first.'); return
        m = self.master_of(self.page())
        self.commit()
        for o in objs:
            self.page()['objects'].remove(o); m['objects'].append(o)
        self.sel = []
        self.refresh()
        self.hint(f'{len(objs)} object(s) promoted to master “{m["name"]}”. Edit the master to move them.')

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

    def group_sel(self):
        """Group the selected objects so they move/scale as one (Arrange ▸ Group)."""
        objs = self.sel_objs()
        if len(objs) < 2:
            self.hint('Select two or more objects to group them.'); return
        self.commit()
        gid = uid()
        for o in objs: o['group'] = gid
        self.refresh()
        self.hint(f'{len(objs)} objects grouped. Select any one to move them together; Ungroup (Ctrl+Shift+G) to split.')

    def ungroup_sel(self):
        """Ungroup the selected group(s) (Arrange ▸ Ungroup)."""
        objs = [o for o in self.sel_objs() if o.get('group')]
        if not objs:
            self.hint('Select a group to ungroup.'); return
        self.commit()
        for o in objs: o.pop('group', None)
        self.refresh()
        self.hint('Ungrouped.')

    def align(self, how):
        objs = [o for o in self.sel_objs() if not o.get('locked')]
        if not objs: return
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

    def distribute(self, axis):
        """Space Evenly: equalise the gaps between three or more selected objects along
        the given axis ('h' = across, 'v' = down). Edge objects stay put; the rest are
        spread so the gaps between them are equal (PagePlus Align tab ▸ Space Evenly)."""
        objs = [o for o in self.sel_objs() if not o.get('locked')]
        if len(objs) < 3:
            self.hint('Select three or more objects to space them evenly.'); return
        self.commit()
        if axis == 'h':
            objs.sort(key=lambda o: o['x'])
            lo = objs[0]['x']; hi = objs[-1]['x'] + objs[-1]['w']
            total_w = sum(o['w'] for o in objs)
            gap = (hi - lo - total_w) / (len(objs) - 1)
            x = lo
            for o in objs:
                o['x'] = round(x); x += o['w'] + gap
        else:
            objs.sort(key=lambda o: o['y'])
            lo = objs[0]['y']; hi = objs[-1]['y'] + objs[-1]['h']
            total_h = sum(o['h'] for o in objs)
            gap = (hi - lo - total_h) / (len(objs) - 1)
            y = lo
            for o in objs:
                o['y'] = round(y); y += o['h'] + gap
        self.refresh()
        self.hint('Objects spaced evenly.')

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
            if o['type'] == 'text':
                n_text = sum(1 for i in self.sel if (self.find(i) or {}).get('type') == 'text')
                if n_text >= 2: m.addAction(ticon(['insert-link', 'link'], ''), 'Link Text Frames', self.link_text_frames)
                if o.get('flow_head'): m.addAction('Unlink Text Frames', self.unlink_text_frames)
                # Offer autoflow when this story overflows its frame(s) — measured as paint_obj does.
                head = flow_chain(None, o, self.site)[0]
                if make_doc(head).size().height() > _chain_capacity(flow_chain(None, head, self.site)) + 1:
                    m.addAction(ticon(['format-text-flow', 'go-next'], ''), 'Autoflow from here',
                                lambda _=0, oo=o: self.autoflow_text(oo))
            if o['type'] in ('text', 'artistic', 'button') and o.get('html'):
                m.addAction(ticon(['insert-table', 'table'], ''), 'Convert to Table…', self.text_to_table)
            if o['type'] in ('shape', 'text', 'picture', 'button'):
                m.addAction('Linear Gradient Fill…', lambda: self.gradient_dialog('linear'))
                m.addAction('Radial Gradient Fill…', lambda: self.gradient_dialog('radial'))
                if o.get('grad'): m.addAction('Remove Gradient', self.remove_gradient)
            if o['type'] in self.AGRAD_OBJ:
                m.addAction('Transparency Gradient…', self.transparency_gradient_dialog)
                if o.get('agrad'): m.addAction('Remove Transparency Gradient', self.remove_transparency_gradient)
            if o['type'] in self.FX_OBJ:
                m.addAction('Effects — Shadow & Glow…', self.effects_dialog)
            m.addAction('Transform — Position & Size…', self.transform_dialog)
            if o['type'] in ('picture', 'shape'):
                m.addAction('Stop Wrapping Text' if o.get('wrap') else 'Wrap Text Around This', self.toggle_wrap)
            if o['type'] == 'picture':
                m.addAction('Replace Picture…', lambda: self.pick_picture(o))
                if o.get('src'):
                    m.addAction(ticon(['edit-cut', 'tools-wizard', 'image-crop'], '✂'), 'Cutout Studio…', lambda: self.cutout_studio(o))
                    m.addAction(ticon(['adjustlevels', 'image-adjust', 'tools-wizard'], '◐'), 'PhotoLab…', lambda: self.open_photolab(o))
                    m.addAction(ticon(['draw-brush', 'krita'], '🖌'), 'Edit in PAINTcanvas', lambda: self.edit_in_paint(o['src']))
                    self._pic_adjust_menu(m, o['src'])
            if o['type'] in ('table', 'form', 'html'): m.addAction('Edit…', lambda: self.edit_object(o))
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

    def toggle_baseline(self):
        self.show_baseline = self.a['baseline'].isChecked(); self.settings.setValue('baseline', self.show_baseline)
        self.view.viewport().update()

    def baseline_dialog(self):
        """Set the publication's baseline-grid pitch (px; 0 = off). PagePlus 'Baseline Grid'.
        The overlay is editor-only; text frames with 'Align to baseline grid' snap their line
        pitch onto it so body text across columns/frames lines up."""
        from PySide6.QtWidgets import QSpinBox
        sp = QSpinBox(); sp.setRange(0, 400); sp.setSuffix(' px'); sp.setValue(int(self.site.get('baseline', 0)))
        sp.setToolTip('Spacing between baseline lines. 0 turns the baseline grid off.')
        dlg = form_dialog(self, 'Baseline Grid', [('Baseline spacing:', sp)],
                          QLabel('The baseline grid is an on-screen aid (it never prints).\n'
                                 'Turn a text frame’s “Align to baseline grid” on to snap its\n'
                                 'lines onto the grid. Set 0 to switch the grid off.'))
        if not dlg.exec(): return
        self.commit()
        self.site['baseline'] = int(sp.value())
        if self.site['baseline'] > 0 and not self.show_baseline:   # show it once it's set
            self.show_baseline = True; self.a['baseline'].setChecked(True); self.settings.setValue('baseline', True)
        self.refresh()
        self.hint(f'Baseline grid set to {sp.value()} px.' if sp.value() else 'Baseline grid off.')

    def toggle_snap(self):
        self.snap_grid = self.a['snap'].isChecked(); self.settings.setValue('snap', self.snap_grid)

    def toggle_smart_guides(self):
        self.smart_guides = self.a['smartguides'].isChecked(); self.settings.setValue('smartguides', self.smart_guides)

    # ------------------------------------------------------------ files
    def recent_files(self):
        r = self.settings.value('recent', [], type=list) or []
        return [p for p in r if isinstance(p, str) and os.path.exists(p)]

    def add_recent(self, path):
        r = [path] + [p for p in self.recent_files() if p != path]
        self.settings.setValue('recent', r[:10])
        _justapps_recent('pagecreator', path)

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
            elif dlg.result_pageplus: self.open_pageplus()
            elif dlg.result_importfile: self.import_startup_file(dlg.result_importfile)
            elif dlg.result_pptemplate: self.open_pageplus_template(dlg.result_pptemplate)
            elif dlg.result_webplus: self.load_webplus(*dlg.result_webplus)
            elif dlg.result_import: self.import_folder(skip_save_check=True)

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
        path, _ = QFileDialog.getOpenFileName(self, 'Open Publication', start, f'PAGEdesigner publications (*{EXT});;All files (*)')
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

    def import_startup_file(self, path):
        """Route a file chosen from the startup Import button: a PagePlus .ppp opens
        as a document; a PDF becomes a new document with each page placed."""
        low = path.lower()
        if low.endswith('.ppp'):
            root = self.webplus_root()
            if not root: return
            try:
                self.set_site(import_pageplus_file(path, root)); self.dirty = True; self.update_title()
            except Exception as ex:
                QMessageBox.warning(self, APP, f"Couldn't open {os.path.basename(path)}.\n\n{ex}")
        elif low.endswith('.pdf'):
            self.open_pdf_as_doc(path)
        elif low.endswith(('.pptx', '.png', '.jpg', '.jpeg', '.svg')):
            self.import_canva(path)

    def open_pdf_as_doc(self, path):
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtCore import QSize, QByteArray, QBuffer, QIODevice
        doc = QPdfDocument(self)
        if doc.load(path) != QPdfDocument.Error.None_ or doc.pageCount() < 1:
            QMessageBox.warning(self, APP, "Couldn't read that PDF."); return
        def place(pg):
            s = doc.pagePointSize(pg); wpx, hpx = round(s.width() * 96 / 72), round(s.height() * 96 / 72)
            im = doc.render(pg, QSize(max(1, wpx * 2), max(1, hpx * 2)))
            ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); im.save(buf, 'PNG')
            return wpx, hpx, 'data:image/png;base64,' + bytes(ba.toBase64()).decode()
        w0, h0, uri0 = place(0)
        site = tpl_blank(os.path.splitext(os.path.basename(path))[0], max(50, w0), max(50, h0))
        k0 = add_asset(site, uri0); site.setdefault('assetnames', {})[k0] = 'pdf-page-1.png'
        site['pages'][0]['objects'] = [mk('picture', 0, 0, max(50, w0), max(50, h0), src=k0, fit='stretch')]
        for pg in range(1, doc.pageCount()):
            w2, h2, uri = place(pg); k = add_asset(site, uri)
            p = add_page(site, f'Page {pg + 1}'); p['height'] = max(50, h2)
            p['objects'] = [mk('picture', 0, 0, max(50, w2), max(50, h2), src=k, fit='stretch')]
        self.set_site(site); self.dirty = True; self.update_title()
        self.hint(f'Imported {doc.pageCount()} page(s) from {os.path.basename(path)}.')

    def open_pageplus(self):
        if not self.maybe_save(): return
        root = self.webplus_root()                         # same serif-linux reader library
        if not root: return
        last = self.settings.value('pppDir', os.path.expanduser('~'))
        path, _ = QFileDialog.getOpenFileName(self, 'Open PagePlus Publication', last,
                                              'PagePlus publications (*.ppp);;All files (*)')
        if not path: return
        self.settings.setValue('pppDir', os.path.dirname(path))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            site = import_pageplus_file(path, root)
        except Exception as ex:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, 'Open PagePlus', f"Couldn't open {os.path.basename(path)}.\n\n{ex}")
            return False
        QApplication.restoreOverrideCursor()
        notes = site.pop('_ppp_notes', {})
        self.set_site(site); self.dirty = True; self.update_title()
        self.settings.setValue('serifRoot', root)
        msg = f'Opened {os.path.basename(path)} — {notes.get("pages", len(site["pages"]))} page(s).'
        extra = []
        if notes.get('missing'): extra.append(f'{notes["missing"]} picture(s) not embedded')
        if notes.get('linked'): extra.append(f'{notes["linked"]} linked picture(s) (stored outside the file)')
        if notes.get('unsupported'): extra.append(f'{notes["unsupported"]} object(s) not yet supported')
        if notes.get('themed'):
            msg += (f'\n\n{notes["themed"]} picture(s) were not in the publication at all — Serif '
                    'linked them out of its own install folder and kept only the path. They are '
                    'drawn from the copy of that folder installed with this app.')
        if extra: msg += '\n\nNot brought across: ' + ', '.join(extra) + '.'
        QMessageBox.information(self, 'Open PagePlus', msg)
        return True

    def open_pageplus_template(self, row):
        """Start a new publication from one of the 698 PagePlus X8 Premium templates.

        It imports the .ppp rather than opening it in place, so the document has
        no path and the template in the archive is never written to — and because
        it is the real file being read, the page comes out at the template's own
        size with its own artwork, not a recreation of it.

        The catalogue row is what gives the new document its scheme: tagging
        site['serif'] with the pack's scheme name and colours is what puts that
        scheme in the Colour Scheme picker, and the rolemap is what lets picking
        a different one re-colour the whole publication (see apply_scheme).
        """
        root = self.webplus_root()                         # same serif-linux reader library
        if not root: return False
        path = pageplus_files(row)[0]
        if not path:
            QMessageBox.warning(self, 'PagePlus Templates',
                                f'“{row.get("name")}” is in the catalogue but not in the template '
                                'archive on this machine, so there is nothing to open.')
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            site = import_pageplus_file(path, root)
        except Exception as ex:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, 'PagePlus Templates',
                                f'Couldn\'t start from “{row.get("name")}”.\n\n{ex}')
            return False
        QApplication.restoreOverrideCursor()
        notes = site.pop('_ppp_notes', {})
        site['name'] = row.get('name') or site.get('name')
        scheme = (row.get('schemes') or [None])[0]
        cols = [c for c in (pageplus_catalogue().get('schemes', {}).get(scheme) or []) if norm_hex(c)]
        site['serif'] = {'key': row.get('key'), 'name': site['name'], 'scheme': scheme,
                         'cols': cols, 'rolemap': dict(scheme_roles(cols))}
        self.set_site(site); self.dirty = True; self.update_title()
        self.settings.setValue('serifRoot', root)
        # Serif shipped these templates with their photos LINKED to the PagePlus
        # asset library rather than stored in the .ppp — the only picture any of
        # the 698 holds is PagePlus's own preview.jpg — so the picture frames
        # arrive empty by design. Say so, or the empty frames read as a failure.
        msg = (f'Started “{site["name"]}” — {notes.get("pages", len(site["pages"]))} page(s) at '
               f'{row["w_mm"]:g} × {row["h_mm"]:g} mm'
               + (f', scheme “{scheme}”.' if scheme else '.'))
        if notes.get('linked'):
            msg += (f' {notes["linked"]} picture frame(s) are empty — the template links its '
                    'photos rather than storing them; double-click one to put your own in.')
        self.hint(msg + ' Save As to keep it; the template itself is untouched.')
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
        path, _ = QFileDialog.getSaveFileName(self, 'Save Publication As', start, f'PAGEdesigner publications (*{EXT})')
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

    def preflight(self):
        """Scan the document for common print problems: off-page objects, empty or
        low-resolution pictures, and text that overflows its frame."""
        from PySide6.QtWidgets import QTextEdit
        site = self.site; issues = []
        for pi, page in enumerate(site['pages']):
            Wp, Hp = site['width'], page.get('height') or site['height']
            tag = f'Page {pi + 1}'
            for o in page['objects']:
                nm = TYPE_NAMES.get(o['type'], o['type'])
                if o['x'] < -2 or o['y'] < -2 or o['x'] + o['w'] > Wp + 2 or o['y'] + o['h'] > Hp + 2:
                    issues.append(f'{tag}: a {nm} extends past the page edge (set a bleed if intentional).')
                if o['type'] == 'picture' and not o.get('src'):
                    issues.append(f'{tag}: a picture frame has no image.')
                elif o['type'] == 'picture':
                    pm = pixmap_for(site, o['src'])
                    if pm and not pm.isNull() and o['w'] > 0:
                        dpi = pm.width() / (o['w'] / 96.0)
                        if dpi < 150:
                            issues.append(f'{tag}: a picture is low-resolution ({dpi:.0f} dpi here; 300 dpi is ideal for print).')
                if o['type'] == 'text' and not o.get('flow_next') and not o.get('flow_head') and not o.get('pagenum'):
                    pad = o.get('pad', 8)
                    if make_doc(o).size().height() > o['h'] - 2 * pad + 1:
                        issues.append(f'{tag}: a text frame has more text than fits (overflow).')
        dlg = QDialog(self); dlg.setWindowTitle('Preflight Check'); dlg.resize(540, 420)
        v = QVBoxLayout(dlg)
        if issues:
            v.addWidget(QLabel(f'<b>{len(issues)} issue(s) to check before printing:</b>'))
            te = QTextEdit(); te.setReadOnly(True); te.setPlainText('\n'.join(f'•  {i}' for i in issues)); v.addWidget(te)
        else:
            v.addWidget(QLabel('✓  No problems found — the document looks ready to print or export.'))
        bb = QDialogButtonBox(QDialogButtonBox.Ok); bb.accepted.connect(dlg.accept); v.addWidget(bb)
        dlg.exec()

    def _render_sheet_image(self, pages, sheet, cols, rows, slot_w=230):
        """Compose one imposed sheet (list of page indices / None) into a single preview
        image, `cols`×`rows` document pages laid left-to-right, top-to-bottom."""
        Hpx = pages[0].get('height') or self.site['height']; Wpx = self.site['width']
        sc = slot_w / Wpx; sw = int(Wpx * sc); sh = int(Hpx * sc)
        img = QImage(sw * cols, sh * rows, QImage.Format_ARGB32_Premultiplied)
        img.fill(QColor('#ffffff'))
        p = QPainter(img)
        for slot, idx in enumerate(sheet):
            if idx is None: continue
            cell = render_page_image(self.site, pages[idx], width=slot_w)
            p.drawImage((slot % cols) * sw, (slot // cols) * sh, cell)
        p.setPen(QColor('#b7bec4'))
        for c in range(1, cols): p.drawLine(c * sw, 0, c * sw, sh * rows)
        for rr in range(1, rows): p.drawLine(0, rr * sh, sw * cols, rr * sh)
        p.end()
        return img

    def print_preview_dialog(self):
        """Show every page (or imposed sheet) as it will print/export, then print or save
        a PDF from here. The layout selector mirrors the Export-PDF imposition options."""
        from PySide6.QtWidgets import QScrollArea, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QComboBox
        pages = self.site.get('pages', [])
        if not pages:
            self.hint('There is nothing to preview yet.'); return
        dlg = QDialog(self); dlg.setWindowTitle('Print / PDF Preview'); dlg.resize(640, 820)
        outer = QVBoxLayout(dlg)
        top = QHBoxLayout()
        head = QLabel(); head.setWordWrap(True); top.addWidget(head, 1)
        top.addWidget(QLabel('Layout:'))
        imp = QComboBox()
        for k, (lbl, *_rc) in IMPOSITION.items(): imp.addItem(lbl.split(' (')[0], k)
        imp.setCurrentIndex(max(0, imp.findData(self.site.get('imposition', '1up'))))
        top.addWidget(imp)
        outer.addLayout(top)
        area = QScrollArea(); area.setWidgetResizable(True)
        area.setStyleSheet('QScrollArea{background:palette(mid);border:1px solid palette(dark)}')
        outer.addWidget(area, 1)
        def rebuild():
            layout = imp.currentData()
            inner = QWidget(); col = QVBoxLayout(inner); col.setSpacing(18); col.setContentsMargins(16, 16, 16, 16)
            if layout == '1up':
                head.setText(f'<b>{len(pages)} page{"s" if len(pages) != 1 else ""}</b> — exactly how your document '
                             'will print and export.')
                for i, pg in enumerate(pages, 1):
                    img = render_page_image(self.site, pg, width=460)
                    lab = QLabel(); lab.setPixmap(QPixmap.fromImage(img)); lab.setAlignment(Qt.AlignCenter)
                    lab.setStyleSheet('background:#ffffff;border:1px solid palette(dark)')
                    col.addWidget(lab, 0, Qt.AlignHCenter)
                    cap = QLabel(f'Page {i}' + (f' — {pg.get("title")}' if pg.get('title') else ''))
                    cap.setAlignment(Qt.AlignHCenter); cap.setStyleSheet('color:palette(window-text);font-size:12px')
                    col.addWidget(cap)
            else:
                _, cols, rows = IMPOSITION[layout]
                if layout == 'booklet': cols, rows = 2, 1
                sheets = imposition_sheets(len(pages), layout)
                head.setText(f'<b>{len(pages)} page{"s" if len(pages) != 1 else ""}</b> imposed as '
                             f'{IMPOSITION[layout][0].split(" (")[0]} — {len(sheets)} sheet'
                             f'{"s" if len(sheets) != 1 else ""} to print.')
                for si, sheet in enumerate(sheets, 1):
                    img = self._render_sheet_image(pages, sheet, cols, rows)
                    lab = QLabel(); lab.setPixmap(QPixmap.fromImage(img)); lab.setAlignment(Qt.AlignCenter)
                    lab.setStyleSheet('background:#ffffff;border:1px solid palette(dark)')
                    col.addWidget(lab, 0, Qt.AlignHCenter)
                    nums = ', '.join('blank' if x is None else str(x + 1) for x in sheet)
                    cap = QLabel(f'Sheet {si} — pages {nums}')
                    cap.setAlignment(Qt.AlignHCenter); cap.setStyleSheet('color:palette(window-text);font-size:12px')
                    col.addWidget(cap)
            col.addStretch()
            area.setWidget(inner)
        imp.currentIndexChanged.connect(lambda *_: (self.site.__setitem__('imposition', imp.currentData()), rebuild()))
        rebuild()
        row = QHBoxLayout(); row.addStretch()
        bprint = QPushButton('Print…'); bpdf = QPushButton('Export PDF…'); bclose = QPushButton('Close')
        for b in (bprint, bpdf, bclose):
            row.addWidget(b)
        outer.addLayout(row)
        bprint.clicked.connect(lambda: (dlg.accept(), self.print_document()))
        bpdf.clicked.connect(lambda: (dlg.accept(), self.export_pdf(imp.currentData())))
        bclose.clicked.connect(dlg.reject)
        dlg.exec()

    def print_document(self):
        """Print to a physical printer via the system print dialog. Renders each page
        with the same paint_obj path as PDF export, scaled to the printer's resolution."""
        from PySide6.QtPrintSupport import QPrinter, QPrintDialog
        from PySide6.QtGui import QPageSize
        from PySide6.QtCore import QSizeF
        site = self.site; Wpx = site['pages'] and site['width']; pages = site['pages']
        if not pages: return
        def psize(Hpx): return QPageSize(QSizeF(Wpx / 96 * 25.4, Hpx / 96 * 25.4), QPageSize.Millimeter)
        printer = QPrinter(QPrinter.HighResolution); printer.setDocName(site.get('name') or 'Document')
        printer.setPageSize(psize(pages[0].get('height') or site['height']))
        dlg = QPrintDialog(printer, self); dlg.setWindowTitle('Print')
        if dlg.exec() != QPrintDialog.Accepted: return
        scale = printer.resolution() / 96.0
        painter = QPainter(printer)
        try:
            for i, page in enumerate(pages):
                Hpx = page.get('height') or site['height']
                if i:
                    printer.setPageSize(psize(Hpx)); printer.newPage()
                painter.save(); painter.scale(scale, scale)
                m = next((x for x in site['masters'] if x['id'] == page['master']), site['masters'][0])
                painter.fillRect(QRectF(0, 0, Wpx, Hpx), QColor(page.get('bg') or m.get('bg') or site.get('bg') or '#ffffff'))
                for o in page_objects(site, page):
                    if o.get('hidden'): continue
                    painter.save(); painter.translate(o['x'], o['y'])
                    if o.get('rot'):
                        painter.translate(o['w'] / 2, o['h'] / 2); painter.rotate(o['rot']); painter.translate(-o['w'] / 2, -o['h'] / 2)
                    painter.setOpacity(o.get('opacity', 1)); paint_obj(painter, o, site, page, edit=False); painter.restore()
                painter.restore()
        finally:
            painter.end()
        self.hint(f'Sent {len(pages)} page(s) to the printer.')

    def export_ebook(self):
        """Export the document's text as a reflowable EPUB eBook (PagePlus-style)."""
        import zipfile, html as _html, re, uuid as _uuid
        start = os.path.splitext(self.path or self.site.get('name') or 'document')[0] + '.epub'
        path, _ = QFileDialog.getSaveFileName(self, 'Export eBook', start, 'EPUB eBooks (*.epub)')
        if not path: return
        if not path.lower().endswith('.epub'): path += '.epub'
        title = os.path.splitext(os.path.basename(path))[0] or 'Document'
        chapters = []
        for pi, pg in enumerate(self.site['pages'], 1):
            objs = [o for o in pg.get('objects', []) if o.get('type') in ('text', 'artistic') and not o.get('hidden')]
            objs.sort(key=lambda o: (round(o.get('y', 0)), round(o.get('x', 0))))
            body = []
            for o in objs:
                h = (o.get('html') or '').strip()
                if not h: continue
                if o['type'] == 'artistic':
                    txt = re.sub('<[^>]+>', '', h).strip()
                    if txt: body.append('<h2>' + _html.escape(txt) + '</h2>')
                else:
                    body.append(h)
            if body:
                chapters.append((pg.get('title') or f'Page {pi}', '\n'.join(body)))
        if not chapters:
            QMessageBox.information(self, APP, 'No text to export — an eBook is built from the text on your pages.'); return

        def xhtml(ttl, inner):
            return ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
                    '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en">\n'
                    f'<head><meta charset="utf-8"/><title>{_html.escape(ttl)}</title>'
                    '<link rel="stylesheet" href="style.css"/></head>\n'
                    f'<body>{inner}</body>\n</html>\n')
        man, spine, nav = [], [], []
        files = {}
        for i, (ttl, inner) in enumerate(chapters, 1):
            fn = f'chap{i}.xhtml'; files['OEBPS/' + fn] = xhtml(ttl, inner)
            man.append(f'<item id="c{i}" href="{fn}" media-type="application/xhtml+xml"/>')
            spine.append(f'<itemref idref="c{i}"/>')
            nav.append(f'<li><a href="{fn}">{_html.escape(ttl)}</a></li>')
        files['OEBPS/style.css'] = ('body{font-family:Georgia,serif;line-height:1.6;margin:1.2em;}'
                                    'h1,h2{font-family:sans-serif;} img{max-width:100%;}')
        files['OEBPS/nav.xhtml'] = ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="en">\n'
            '<head><meta charset="utf-8"/><title>Contents</title></head>\n<body>'
            '<nav epub:type="toc" id="toc"><h1>Contents</h1><ol>' + ''.join(nav) + '</ol></nav></body></html>\n')
        files['OEBPS/content.opf'] = ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid">\n'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f'<dc:identifier id="bookid">urn:uuid:{_uuid.uuid4()}</dc:identifier>'
            f'<dc:title>{_html.escape(title)}</dc:title><dc:language>en</dc:language>'
            '<meta property="dcterms:modified">2026-01-01T00:00:00Z</meta></metadata>\n'
            '<manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
            '<item id="css" href="style.css" media-type="text/css"/>' + ''.join(man) + '</manifest>\n'
            '<spine>' + ''.join(spine) + '</spine>\n</package>\n')
        files['META-INF/container.xml'] = ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
            '</rootfiles></container>\n')
        try:
            with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
                z.writestr('mimetype', 'application/epub+zip', compress_type=zipfile.ZIP_STORED)
                for name, data in files.items():
                    z.writestr(name, data)
        except Exception as e:
            QMessageBox.warning(self, APP, f'Could not write the eBook:\n{e}'); return
        self.hint(f'Exported eBook: {os.path.basename(path)} ({len(chapters)} chapter' + ('' if len(chapters) == 1 else 's') + ').')

    def export_pdf(self, layout=None):
        """Export to a vector PDF. 1-up (the default) gives one document page per sheet,
        with optional bleed and printer crop marks. 2-up / 4-up / Booklet impose several
        document pages onto larger sheets (booklet = saddle-stitch folding order). Reuses
        paint_obj so text stays text and shapes stay vector. `layout` may be preset by a
        caller (e.g. the Print preview); otherwise it is chosen in the dialog."""
        from PySide6.QtGui import QPdfWriter, QPageSize
        from PySide6.QtCore import QSizeF, QMarginsF
        from PySide6.QtWidgets import QDoubleSpinBox, QComboBox
        # Publishing profile — presets bleed/marks and records a conformance note (see PDF_PROFILES).
        prof = QComboBox()
        for k, (lbl, *_r) in PDF_PROFILES.items(): prof.addItem(lbl, k)
        prof.setCurrentIndex(max(0, prof.findData(self.site.get('pdf_profile', 'print'))))
        bleed = QDoubleSpinBox(); bleed.setRange(0, 20); bleed.setDecimals(0); bleed.setSuffix(' mm'); bleed.setValue(self.site.get('bleed_mm', 0))
        marks = QCheckBox('Add printer crop marks'); marks.setChecked(bool(self.site.get('crop_marks', False)))
        imp = QComboBox()
        for k, (lbl, *_rc) in IMPOSITION.items(): imp.addItem(lbl, k)
        preset = layout if layout in IMPOSITION else self.site.get('imposition', '1up')
        imp.setCurrentIndex(max(0, imp.findData(preset)))
        def sync_profile(*_):
            # Preset the bleed/marks controls to the profile's defaults; press profiles force them on.
            k = prof.currentData(); _lbl, bdef, mdef, _cap, conf = PDF_PROFILES[k]
            forced = bool(conf)        # the PDF/X-style profiles force (and lock) bleed + marks
            if k != 'print':           # 'print' keeps whatever the user last set
                if not bleed.value(): bleed.setValue(bdef)
                marks.setChecked(mdef)
            sync_enable()
            if forced:
                if not bleed.value(): bleed.setValue(bdef)
                marks.setChecked(True); bleed.setEnabled(False); marks.setEnabled(False)
        def sync_enable(*_):
            one = imp.currentData() == '1up'; forced = bool(PDF_PROFILES[prof.currentData()][4])
            bleed.setEnabled(one and not forced); marks.setEnabled(one and not forced)
        prof.currentIndexChanged.connect(sync_profile)
        imp.currentIndexChanged.connect(sync_enable); sync_profile()
        dlg = form_dialog(self, 'Export PDF', [('Profile:', prof), ('Layout:', imp), ('Bleed:', bleed), ('', marks)],
                          QLabel('Profile presets bleed/crop marks for web or press. The PDF/X-style profiles\n'
                                 'force trim info on and tag the file for prepress (approximate — no embedded ICC\n'
                                 'and no true CMYK conversion; a RIP/preflight does the real press conversion).\n'
                                 'Layout imposes pages onto larger sheets: 2-up/4-up fit several per sheet,\n'
                                 'Booklet orders them for folding. Bleed and crop marks apply to the 1-up layout.'))
        if not dlg.exec(): return
        profile = prof.currentData()
        self.site['pdf_profile'] = profile
        layout = imp.currentData()
        self.site['imposition'] = layout
        start = os.path.splitext(self.path or self.site.get('name') or 'document')[0] + '.pdf'
        path, _ = QFileDialog.getSaveFileName(self, 'Export PDF', start, 'PDF documents (*.pdf)')
        if not path: return
        if not path.lower().endswith('.pdf'): path += '.pdf'
        site = self.site; Wpx = site['width']; pages = site['pages']
        def mm(px): return px / 96.0 * 25.4
        def pageH(pg): return pg.get('height') or site['height']
        def page_bg(pg):
            m = next((x for x in site['masters'] if x['id'] == pg['master']), site['masters'][0])
            return QColor(pg.get('bg') or m.get('bg') or site.get('bg') or '#ffffff')
        plbl, _pbd, _pmd, img_cap, conf = PDF_PROFILES[profile]
        # Web profile: down-rasterise any oversized embedded pictures into a temporary override
        # so the exported file stays small (shared editor cache is left untouched; cleared below).
        _PIX_OVERRIDE.clear()
        if img_cap:
            for k in site.get('assets', {}):
                pm = pixmap_for(site, k)
                if pm and not pm.isNull() and max(pm.width(), pm.height()) > img_cap:
                    _PIX_OVERRIDE[k] = pm.scaled(img_cap, img_cap, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        w = QPdfWriter(path); w.setResolution(96); w.setTitle(site.get('name') or 'Document')
        # Record the chosen profile in the PDF metadata. The conformance string for the PDF/X-style
        # profiles is advisory only — a prepress operator / RIP reads it; it is NOT real PDF/X.
        try:
            w.setCreator(f'{APP} {VERSION}')
            tag = plbl + ((' — ' + conf) if conf else '')
            if hasattr(w, 'setDocumentXmpMetadata'):
                pass   # QPdfWriter has no simple keyword setter; title carries the human-readable tag
            w.setTitle((site.get('name') or 'Document') + f'  [{tag}]')
        except Exception:
            pass

        if layout == '1up':
            self.site['bleed_mm'] = bleed.value(); self.site['crop_marks'] = marks.isChecked()
            bpx = bleed.value() / 25.4 * 96
            mark = marks.isChecked()
            ext = (bpx + 18) if mark else bpx          # page grows by this on every side
            def setsize(Hpx):
                w.setPageSize(QPageSize(QSizeF(mm(Wpx + 2 * ext), mm(Hpx + 2 * ext)), QPageSize.Millimeter))
                w.setPageMargins(QMarginsF(0, 0, 0, 0))
            def crop(painter, Wp, Hp):
                pen = QPen(QColor('#000')); pen.setWidthF(0.5); painter.setPen(pen)
                L, gap = 18.0, max(0.0, bpx)
                for cx, cy in ((ext, ext), (ext + Wp, ext), (ext, ext + Hp), (ext + Wp, ext + Hp)):
                    sx = -1 if cx < ext + Wp / 2 else 1
                    sy = -1 if cy < ext + Hp / 2 else 1
                    painter.drawLine(QPointF(cx + sx * gap, cy), QPointF(cx + sx * (gap + L), cy))
                    painter.drawLine(QPointF(cx, cy + sy * gap), QPointF(cx, cy + sy * (gap + L)))
            setsize(pageH(pages[0]))
            painter = QPainter(w)
            try:
                for i, page in enumerate(pages):
                    Hpx = pageH(page)
                    if i: setsize(Hpx); w.newPage()
                    painter.fillRect(QRectF(ext - bpx, ext - bpx, Wpx + 2 * bpx, Hpx + 2 * bpx), page_bg(page))
                    painter.save(); painter.translate(ext, ext)
                    painter.setClipRect(QRectF(-bpx, -bpx, Wpx + 2 * bpx, Hpx + 2 * bpx))
                    paint_page_vector(painter, site, page, Wpx, Hpx)
                    painter.restore()
                    if mark: crop(painter, Wpx, Hpx)
            finally:
                painter.end(); _PIX_OVERRIDE.clear()
            extra = [f'{bleed.value():.0f}mm bleed'] if bleed.value() else []
            if mark: extra.append('crop marks')
            self.hint(f'Exported {len(pages)} page(s)' + (f' ({", ".join(extra)})' if extra else '') + f' to {os.path.basename(path)}')
            return

        # ---- Imposed layouts (2-up / 4-up / booklet) ----
        # Uniform page size for the grid (booklet/N-up assume a consistent trim).
        Hpx = pageH(pages[0])
        _, cols, rows = IMPOSITION[layout]
        if layout == 'booklet': cols, rows = 2, 1
        sheet_w = Wpx * cols; sheet_h = Hpx * rows
        sheets = imposition_sheets(len(pages), layout)
        w.setPageSize(QPageSize(QSizeF(mm(sheet_w), mm(sheet_h)), QPageSize.Millimeter))
        w.setPageMargins(QMarginsF(0, 0, 0, 0))
        painter = QPainter(w)
        try:
            for si, sheet in enumerate(sheets):
                if si: w.newPage()
                for slot, idx in enumerate(sheet):
                    if idx is None: continue
                    pg = pages[idx]
                    cx = (slot % cols) * Wpx; cy = (slot // cols) * Hpx
                    painter.save(); painter.translate(cx, cy)
                    painter.fillRect(QRectF(0, 0, Wpx, Hpx), page_bg(pg))
                    painter.setClipRect(QRectF(0, 0, Wpx, Hpx))
                    paint_page_vector(painter, site, pg, Wpx, Hpx)
                    painter.restore()
        finally:
            painter.end(); _PIX_OVERRIDE.clear()
        self.hint(f'Exported {len(pages)} page(s) as {IMPOSITION[layout][0].split(" (")[0]} '
                  f'on {len(sheets)} sheet(s) to {os.path.basename(path)}')

    # ------------------------------------------------- Canva bridge
    def export_canva(self, fmt=None, path=None, folder=None):
        """Export the document in a format Canva can Upload: PowerPoint (.pptx),
        PDF, or one PNG per page. PPTX is the round-trip format Canva both reads and
        writes. `fmt`/`path`/`folder` let a caller (and the headless tests) drive it
        without the dialog; left None, a small dialog asks."""
        if fmt is None:
            from PySide6.QtWidgets import QComboBox
            pick = QComboBox()
            pick.addItem('PowerPoint (.pptx) — editable text over the design', 'pptx')
            pick.addItem('PDF — one page per sheet', 'pdf')
            pick.addItem('Images — one PNG per page', 'images')
            note = QLabel("Canva has no file you can open directly: this bridges through the "
                          "formats Canva's Upload supports. PowerPoint (.pptx) is the round-trip "
                          "format Canva both reads and writes — your text frames stay editable.")
            note.setWordWrap(True); note.setStyleSheet('color:palette(placeholder-text)')
            dlg = form_dialog(self, 'For Canva', [('Format:', pick)], note)
            if not dlg.exec(): return
            fmt = pick.currentData()
        if fmt == 'pdf':
            return self.export_pdf('1up')
        base = os.path.splitext(self.path or self.site.get('name') or 'document')[0]
        if fmt == 'images':
            if folder is None:
                folder = QFileDialog.getExistingDirectory(self, 'For Canva — choose a folder for the page images',
                                                           os.path.dirname(self.path) if self.path else os.path.expanduser('~'))
                if not folder: return
            Wpx = self.site['width']
            for i, page in enumerate(self.site['pages'], start=1):
                img = render_page_image(self.site, page, width=max(1, int(Wpx * 1.5)))
                img.save(os.path.join(folder, 'page-%03d.png' % i), 'PNG')
            self.hint(f'Exported {len(self.site["pages"])} page image(s) to {folder}')
            return folder
        # PowerPoint (.pptx)
        if path is None:
            start = base + '.pptx'
            path, _ = QFileDialog.getSaveFileName(self, 'For Canva — PowerPoint', start, 'PowerPoint presentations (*.pptx)')
            if not path: return
            if not path.lower().endswith('.pptx'): path += '.pptx'
        try:
            n = write_canva_pptx(self.site, path)
        except Exception as ex:
            QMessageBox.warning(self, APP, f"Couldn't write the PowerPoint file.\n\n{ex}"); return
        self.hint(f'Exported {n} slide(s) to {os.path.basename(path)} — upload it to Canva.')
        return path

    # ------------------------------------------------- Export As Picture
    def export_picture(self):
        """Export the current page (or just the current selection) as a raster image:
        PNG / JPEG / TIFF / BMP / WebP. Size is chosen by scale %, DPI, or an explicit pixel
        width (height follows the aspect). Optional supersampling renders at 2× then smooth-
        scales down for crisp edges; PNG/WebP can keep a transparent background. A live preview
        updates as the options change. Uses render_page_to_image (the shared paint_obj path)."""
        from PySide6.QtWidgets import (QComboBox, QSpinBox, QSlider,
                                       QVBoxLayout, QHBoxLayout, QFormLayout, QDialogButtonBox)
        if self.editor: self.finish_edit()
        page = self.page()
        Wpx = self.site['width']; Hpx = page.get('height') or self.site['height']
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
        base = os.path.splitext(self.path or self.site.get('name') or 'document')[0]
        start = f'{base}.{ext}'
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

    def import_canva(self, path=None, skip_save_check=False):
        """Import a design Canva can Download: PowerPoint (.pptx), PDF or an image.
        Canva has no openable file of its own; .pptx is the round-trip Canva writes."""
        if path is None:
            if not skip_save_check and not self.maybe_save(): return
            last = self.settings.value('canvaDir', os.path.expanduser('~'))
            path, _ = QFileDialog.getOpenFileName(
                self, 'From Canva', last,
                'Canva-compatible files (*.pptx *.pdf *.png *.jpg *.jpeg *.svg);;'
                'PowerPoint (*.pptx);;PDF (*.pdf);;Images (*.png *.jpg *.jpeg);;SVG (*.svg);;All files (*)')
            if not path: return
            self.settings.setValue('canvaDir', os.path.dirname(path))
        low = path.lower()
        if low.endswith('.pdf'):
            return self.open_pdf_as_doc(path)
        if low.endswith('.pptx'):
            try:
                site = read_canva_pptx(path)
            except Exception as ex:
                QMessageBox.warning(self, APP, f"Couldn't read that PowerPoint file.\n\n{ex}"); return
            self.set_site(site); self.dirty = True; self.update_title()
            self.hint(f'Imported {len(site["pages"])} page(s) from {os.path.basename(path)}.')
            return site
        if low.endswith('.svg'):
            # SVG: Canva exports flattened SVGs that we don't parse into native objects.
            # Rasterise it to a full-page picture so the design still comes across.
            img = QImage(path)
            if img.isNull():
                QMessageBox.warning(self, APP, "Couldn't read that SVG."); return
        else:   # .png / .jpg / .jpeg and anything else Qt can read as an image
            img = QImage(path)
            if img.isNull():
                QMessageBox.warning(self, APP, "Couldn't read that image."); return
        wpx, hpx = max(1, img.width()), max(1, img.height())
        ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); img.save(buf, 'PNG')
        uri = 'data:image/png;base64,' + bytes(ba.toBase64()).decode()
        site = tpl_blank(os.path.splitext(os.path.basename(path))[0], wpx, hpx)
        key = add_asset(site, uri)
        site.setdefault('assetnames', {})[key] = os.path.basename(path)
        site['pages'][0]['objects'] = [mk('picture', 0, 0, wpx, hpx, src=key, fit='stretch')]
        self.set_site(site); self.dirty = True; self.update_title()
        self.hint(f'Imported {os.path.basename(path)} as a 1-page document.')
        return site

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
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText('Publish')
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); dl.addWidget(bb)
        if dlg.exec() != QDialog.Accepted: return
        self.site['responsive'] = rb_resp.isChecked()
        # Step 2: write the files automatically to a stable per-site folder.
        base = re.sub(r'[^A-Za-z0-9 ._-]+', '', (self.site.get('name') or 'Untitled')).strip() or 'Untitled'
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

    # ------------------------------------------------------------ updates
    def update_repo(self):
        return (self.settings.value('updateRepo', '') or UPDATE_REPO).strip().strip('/')

    def update_url(self):
        repo, branch = self.update_repo(), (self.settings.value('updateBranch', '') or UPDATE_BRANCH)
        path = (self.settings.value('updatePath', '') or UPDATE_PATH).strip().strip('/')
        return f'https://raw.githubusercontent.com/{repo}/{branch}/{path}'

    def fetch_catalogue(self):
        """After an update, fetch the template catalogues that aren't here yet.

        Check for Updates replaces one file — pagecreator.py. A machine that
        updated into a version which knows about the 89 WebPlus templates, or
        the 698 PagePlus ones, would otherwise have the code and not the
        catalogue: it would quietly offer three templates instead of ninety-two,
        or leave the PagePlus section out with the archive sitting right there.
        Both sit beside this file in the repository, so each URL is the update
        URL with the name swapped.
        """
        if not self.update_repo():
            return
        from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
        for path in (SERIF_CATALOGUE, PAGEPLUS_CATALOGUE):
            if os.path.exists(path):
                continue
            if not hasattr(self, 'nam'): self.nam = QNetworkAccessManager(self)
            url = self.update_url().rsplit('/', 1)[0] + '/' + os.path.basename(path)
            req = QNetworkRequest(QUrl(url)); req.setTransferTimeout(20000)
            reply = self.nam.get(req)

            def done(reply=reply, path=path):
                global _SERIF, _PAGEPLUS
                try:
                    if reply.error() != QNetworkReply.NoError: return
                    data = bytes(reply.readAll())
                    json.loads(data)                 # don't write half a catalogue
                    with open(path, 'wb') as fh: fh.write(data)
                    if path == SERIF_CATALOGUE: _SERIF = None
                    else: _PAGEPLUS = None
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
        """The single Settings dialog (Help ▸ Settings): document details, contact
        details for letterheads/business documents, the AI image provider, the image
        editor and where app updates come from."""
        from PySide6.QtWidgets import QScrollArea
        s = self.site
        name = QLineEdit(s['name'])
        bgc = [s.get('bg', '#ffffff')]
        bgb = ColorButton(bgc[0], lambda c: (bgc.__setitem__(0, c), bgb.setIcon(swatch_icon(c, 18))), 'Page background')
        c = s.get('contact', {})
        c_name = QLineEdit(c.get('name', '')); c_name.setPlaceholderText('Your name or organisation')
        c_email = QLineEdit(c.get('email', '')); c_email.setPlaceholderText('name@example.org')
        c_phone = QLineEdit(c.get('phone', ''))
        c_addr = QLineEdit(c.get('address', ''))
        ai_prov = QComboBox()
        ai_prov.addItem('Pollinations (free, no account)', 'pollinations')
        ai_prov.addItem('OpenAI (DALL·E — needs API key)', 'openai')
        ai_prov.addItem('Stability (Stable Diffusion — needs API key)', 'stability')
        ai_prov.setCurrentIndex(max(0, ai_prov.findData(self.settings.value('aiProvider', 'pollinations'))))
        ai_key = QLineEdit(self.settings.value('aiOpenAIKey', '') or self.settings.value('aiStabilityKey', ''))
        ai_key.setEchoMode(QLineEdit.Password); ai_key.setPlaceholderText('Only needed for OpenAI / Stability')
        painter = QLineEdit(self.settings.value('imagePainterCmd', '') or ''); painter.setPlaceholderText('paint (just a… PAINTcanvas)')
        repo = QLineEdit(self.update_repo()); repo.setPlaceholderText('yourname/pagecreator')
        branch = QLineEdit(self.settings.value('updateBranch', '') or UPDATE_BRANCH)
        path = QLineEdit(self.settings.value('updatePath', '') or UPDATE_PATH); path.setPlaceholderText('pagecreator.py')
        auto = QCheckBox('Check for updates when the app starts'); auto.setChecked(self.settings.value('autoUpdate', True, type=bool))

        def section(txt, hint):
            lab = QLabel(hint); lab.setStyleSheet('color:palette(placeholder-text)'); return (f'— {txt} —', lab)
        rows = [section('Document', 'Name and page background of this document'),
                ('Document name:', name), ('Page background:', bgb),
                section('Contact details', 'For letterheads and business documents'),
                ('Name / organisation:', c_name), ('Email:', c_email),
                ('Phone:', c_phone), ('Address:', c_addr),
                section('AI images', 'Used by Insert ▸ Picture ▸ Create with AI'),
                ('Image generator:', ai_prov), ('API key (if needed):', ai_key),
                section('Tools & updates', 'Image editor, and where app updates come from'),
                ('Image editor (blank = PAINTcanvas):', painter),
                ('GitHub repository:', repo), ('Branch:', branch), ('File in it:', path), ('', auto)]

        dlg = QDialog(self); dlg.setWindowTitle('Settings'); dlg.resize(560, 600)
        outer = QVBoxLayout(dlg)
        area = QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QScrollArea.NoFrame)
        inner = QWidget(); form = QFormLayout(inner)
        for lbl, wdg in rows: form.addRow(lbl, wdg)
        area.setWidget(inner); outer.addWidget(area, 1)
        note = QLabel(f'App updates are read from the public repository above.\nNow: {self.update_url()}')
        note.setWordWrap(True); note.setStyleSheet('color:palette(placeholder-text)'); outer.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); outer.addWidget(bb)
        if not dlg.exec(): return

        self.commit()
        s.update(name=name.text().strip() or s['name'], bg=bgc[0])
        s['contact'] = {'name': c_name.text().strip(), 'email': c_email.text().strip(),
                        'phone': c_phone.text().strip(), 'address': c_addr.text().strip()}
        prov = ai_prov.currentData(); self.settings.setValue('aiProvider', prov)
        k = ai_key.text().strip()
        if prov == 'openai': self.settings.setValue('aiOpenAIKey', k)
        elif prov == 'stability': self.settings.setValue('aiStabilityKey', k)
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
                      '<p>A desktop publishing app. Lay out print pages freely, share headers and footers on master '
                      'pages, see your document as a booklet, and export it to PDF.</p>'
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
        if args and os.path.exists(args[0]) and args[0].lower().endswith('.ppp'):
            root = self.webplus_root()
            if root:
                try: self.set_site(import_pageplus_file(args[0], root))
                except Exception as ex: QMessageBox.warning(self, APP, f"Couldn't open {os.path.basename(args[0])}.\n\n{ex}")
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
    QApplication.setDesktopFileName('pagecreator')
    app = QApplication(sys.argv)
    app.setApplicationName('PAGEdesigner'); app.setApplicationDisplayName(APP); app.setOrganizationName(ORG)
    app.setApplicationVersion(VERSION)
    w = MainWindow(); w.show()
    _args = [a for a in sys.argv[1:] if not a.startswith('-')]
    if _args and os.path.isfile(_args[0]):
        QTimer.singleShot(0, lambda: w.load_path(_args[0]))
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
