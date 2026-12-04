#!/usr/bin/env python3
# just a... CREATORsuite — a tiny launcher for the "just a..." app family.
#
# Shows a banner header and a row per app. An INSTALLED app's banner launches it
# when clicked, and gets an "Update" button at the right edge of its banner when a
# newer build is available. An app that ISN'T installed shows an "Install" button.
#
# LINUX: an app is a <key>.py under ~/.local/share; Install downloads the repo
# and runs the app's own install.sh; Update compares VERSION in the repo .py.
# WINDOWS: an app is a standalone <key>.exe under %LOCALAPPDATA%; Install/Update
# download that .exe straight from the latest GitHub Release (no Python needed),
# and launching runs the .exe. Apps with no Windows build show "coming".
import os, re, sys, subprocess, json, shutil

try:
    from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QLabel, QPushButton,
                                   QVBoxLayout, QHBoxLayout, QFrame, QScrollArea, QSizePolicy,
                                   QListWidget, QListWidgetItem, QToolButton)
    from PySide6.QtGui import QPixmap, QIcon, QCursor, QColor, QPainter, QFont, QAction, QDesktopServices
    from PySide6.QtCore import Qt, QUrl, QProcess, QTimer, QSize, QFileSystemWatcher, QSettings
    from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
except ImportError:
    sys.stderr.write("just a... CREATORsuite needs PySide6 (use your distro package):\n"
                     "    sudo pacman -S --needed pyside6\n")
    sys.exit(1)

APP = "just a... CREATORsuite"
ORG = "justacollectionofapps"
VERSION = "1.7-00"

HERE = os.path.dirname(os.path.abspath(__file__))
SHARE = os.path.dirname(HERE)            # ~/.local/share
BANNER_IMG = os.path.join(HERE, 'banner.png')
MANUAL = os.path.join(HERE, 'manual.html')
ICON = os.path.join(HERE, 'icon.png')
BMC_QR = os.path.join(HERE, 'bmc-qr.png')       # Buy-Me-a-Coffee QR (links to BMC_URL)
BMC_URL = 'https://buymeacoffee.com/IryQXWM5Id'

UPDATE_REPO = "janszafranski/just-a-collection-of-apps"
UPDATE_BRANCH = "main"
RAW = f"https://raw.githubusercontent.com/{UPDATE_REPO}/{UPDATE_BRANCH}"
TARBALL = f"https://github.com/{UPDATE_REPO}/archive/refs/heads/{UPDATE_BRANCH}.tar.gz"
# Windows ships each app as a standalone .exe on the GitHub Release, not as a
# .py under ~/.local. The launcher runs on Windows too, so there it detects,
# launches and installs/updates those .exe files instead of the Linux scripts.
RELEASE_DL = f"https://github.com/{UPDATE_REPO}/releases/latest/download"
API_LATEST = f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"
IS_WINDOWS = (os.name == 'nt')
# Where the launcher keeps the apps it installs on Windows (one <key>.exe each,
# plus a <key>.json marker recording which release build is installed).
WIN_APPS_DIR = os.path.join(os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'),
                            'just-a-collection-of-apps')

# ---- the GRAPHICartist slot ------------------------------------------------
# There are two builds of GRAPHICartist and only one product, so the column
# shows ONE row for it, in the place the drawing app has always sat — fourth,
# between PAINTcanvas and DIGITALartist. Two rows wearing the same artwork,
# which is what used to be here, is one app's banner shown twice.
#
# Which build fills the slot is decided by what is actually on the machine:
#
#   * Windows gets the Python build. The native rebuild is a Linux Qt binary;
#     there is no Windows .exe of it to offer, so on Windows the Python one is
#     not the "old" GRAPHICartist, it is the only one.
#   * Linux gets the native build once its installer has put it in
#     ~/.local/bin, and the Python build until then. The fallback matters: the
#     native row cannot install itself (its source is another repository), so
#     filling the slot with it unconditionally would hand a machine without it
#     a row that does nothing.

#: The Python build: a .py under ~/.local/share/draw, and the .exe on Windows.
DRAW_PY = dict(
    key='draw', dir='apps/draw', name='just a... GRAPHICartist',
    winexe='just.a.GRAPHICartist.exe',
    desc='Draw with vectors — shapes, lines and paths — and save a scalable SVG.')

#: The native rebuild: a Qt/C++ binary, not a .py, and it lives in its own
#: repository rather than under apps/ here. `native` is what that costs —
#: there is no <key>.py to read a VERSION out of and no install.sh in this
#: tarball to run, so the row neither offers Install nor checks for updates; it
#: only launches what its own installer put in ~/.local/bin. Its label is read
#: from the desktop entry that installer wrote, because the installer offers a
#: choice of two (see its --help) and the row should say whichever one Jan
#: picked rather than guess.
DRAW_QT = dict(
    key='graphicartist', native=True, bannerdir='apps/draw',
    name='just a... GRAPHICartist',
    # What the description must not do is name as missing something the window
    # plainly has: rulers, a units selector and the Grid/Guides/Snap toggles
    # are all there to be seen on opening it, and so is the Startup Assistant
    # — it is the *first* thing on screen, with eleven page presets, the recent
    # list and the guides. Chapter A's "Startup screen" box is unticked for the
    # templates it does not offer, which is not the same as not being there.
    #
    # What is actually absent is the frame's memory: nothing about the last run
    # is restored (no QSettings or saveState anywhere in app/src), and the
    # Studio dock cannot be floated or saved as a layout (it is not a
    # QDockWidget).
    desc='The native rebuild — the same drawing app in C++, faster and closer to '
         'DrawPlus. Pre-release: nothing about your last run is restored, and '
         'panels cannot be floated or saved as a layout.')

GRAPHIC_SLOT = DRAW_PY if (
    IS_WINDOWS or not os.path.isfile(
        os.path.join(os.path.expanduser('~/.local/bin'), DRAW_QT['key']))
) else DRAW_QT

# The app family. Each app is a directory under ~/.local/share/<key>/ holding
# <key>.py, with a launcher at ~/.local/bin/<key>. `dir` is the app's folder in
# the repository (holds <key>.py, banner.png and install.sh).
APPS = [
    dict(key='webcreator',  dir='apps/webcreator',  name='just a... WEBcreator',
         winexe='just.a.WEBcreator.exe',
         desc='Design a website by laying pages out, then publish it as plain HTML.'),
    dict(key='pagecreator', dir='apps/pagecreator', name='just a... PAGEdesigner',
         winexe='just.a.PAGEdesigner.exe',
         desc='Design print documents page by page, then export them as PDF.'),
    dict(key='paint', dir='apps/paint', name='just a... PAINTcanvas',
         winexe='just.a.PAINTcanvas.exe',
         desc='Edit and paint images — brush, shapes, fill and text — then save a PNG or JPG.'),
    GRAPHIC_SLOT,
    dict(key='digitalartist', dir='apps/digitalartist', name='just a... DIGITALartist',
         desc='Paint with natural media — oil, watercolour, pencil and palette knife on real canvas.'),
    dict(key='movie', dir='apps/movie', name='just a... MOVIEeditor',
         winexe='just.a.MOVIEeditor.exe',
         desc='Edit home video on a timeline — trim, transitions, titles — and export an MP4.'),
    # add more apps here
]

# ---- the shared "just a..." file world -------------------------------------
HOME = os.path.expanduser('~')
JUST_DOCS = os.path.join(HOME, 'Documents', 'just a...')
JUST_PICS = os.path.join(HOME, 'Pictures', 'just a...')
JUST_DIRS = [JUST_DOCS, JUST_PICS]
RECENTS_FILE = os.path.join(HOME, '.local/share/justapps/recents.json')

# which file extensions belong to which app, and the reverse
APP_EXTS = {'webcreator': ['.webc'], 'pagecreator': ['.pagc'],
            'draw': ['.svg'], 'paint': ['.png', '.jpg', '.jpeg'],
            'digitalartist': ['.ardigital'], 'movie': ['.movp', '.mp4'],
            # Empty, not absent. The Qt build takes no file on its command
            # line yet, so a row of its .jai documents would be a list of
            # things that do nothing when clicked. An empty list filters to
            # nothing; leaving the key out would filter to everything.
            'graphicartist': []}
EXT_APP = {e: k for k, exts in APP_EXTS.items() for e in exts}
# Seeded from both GRAPHICartist builds, not just the one with a row: the file
# pane names the app a file opens in, and an .svg still opens in the Python
# build whichever build is showing in the column above it.
APP_LABELS = {a['key']: a['name'] for a in APPS + [DRAW_PY, DRAW_QT]}
# badge glyph + colour for non-image files (image files show a real thumbnail)
APP_BADGE = {'webcreator': ('W', '#1f6f63'), 'pagecreator': ('P', '#9e2f2f'),
             'draw': ('D', '#3a6ea5'),
             'paint': ('A', '#b5651d'), 'digitalartist': ('✦', '#8e5bb0'),
             'movie': ('M', '#e67e22')}
IMG_EXTS = ('.png', '.jpg', '.jpeg', '.bmp', '.gif', '.webp')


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


def load_recents():
    import json
    try:
        with open(RECENTS_FILE) as fh:
            data = json.load(fh)
    except Exception:
        return []
    out = []
    for e in data:
        if isinstance(e, dict) and isinstance(e.get('path'), str) and os.path.isfile(e['path']):
            out.append(e)
    return out


def scan_files():
    """Every file in the two 'just a...' folders, newest first: {path, app, mtime}."""
    items = []
    for d in JUST_DIRS:
        if not os.path.isdir(d):
            continue
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for name in names:
            p = os.path.join(d, name)
            if not os.path.isfile(p):
                continue
            app = EXT_APP.get(os.path.splitext(name)[1].lower())
            if not app:
                continue
            try:
                mt = os.path.getmtime(p)
            except OSError:
                mt = 0
            items.append({'path': p, 'app': app, 'mtime': mt})
    items.sort(key=lambda x: -x['mtime'])
    return items


def _log_recent(appkey, path):
    import json, time
    try:
        d = os.path.dirname(RECENTS_FILE); os.makedirs(d, exist_ok=True)
        try:
            with open(RECENTS_FILE) as fh: data = json.load(fh)
        except Exception: data = []
        data = [e for e in data if isinstance(e, dict) and e.get('path') != path]
        data.insert(0, {'app': appkey, 'path': path, 't': int(time.time())})
        with open(RECENTS_FILE, 'w') as fh: json.dump(data[:50], fh)
    except Exception: pass


def find_importable():
    """Native project files living OUTSIDE the 'just a...' folders — the user's older work.
    Reads WEB/PAGE recent-file settings plus a shallow scan of the usual folders.
    Only GRAPHICartist-made SVGs (with the embedded tag) count; foreign SVGs are skipped."""
    found = {}
    for org, appn, key in (('justawebcreator', 'WEBcreator', 'webcreator'),
                           ('justapagecreator', 'PAGEdesigner', 'pagecreator')):
        try:
            r = QSettings(org, appn).value('recent', [], type=list) or []
            for p in r:
                if isinstance(p, str) and os.path.isfile(p): found[p] = key
        except Exception:
            pass
    skip = {'node_modules', '__pycache__', '.git', 'Android', 'Sdk'}
    for dirpath, dirnames, filenames in os.walk(HOME):
        depth = dirpath[len(HOME):].count(os.sep)
        if depth >= 2:
            dirnames[:] = []
        dirnames[:] = [d for d in dirnames if not d.startswith('.') and d not in skip]
        if os.path.abspath(dirpath) in (os.path.abspath(JUST_DOCS), os.path.abspath(JUST_PICS)):
            continue
        for fn in filenames:
            ext = os.path.splitext(fn)[1].lower()
            if ext not in ('.webc', '.pagc', '.svg'):
                continue
            p = os.path.join(dirpath, fn)
            if p in found:
                continue
            if ext == '.svg':
                try:
                    with open(p, encoding='utf-8', errors='ignore') as fh:
                        if 'justadraw1:' not in fh.read(4000): continue
                except Exception:
                    continue
            found[p] = EXT_APP.get(ext)
    out = []
    for p, app in found.items():
        if os.path.dirname(p) in (JUST_DOCS, JUST_PICS):
            continue
        try: mt = os.path.getmtime(p)
        except OSError: mt = 0
        out.append({'path': p, 'app': app, 'mtime': mt})
    out.sort(key=lambda x: -x['mtime'])
    return out


def make_file_icon(app, path):
    ext = os.path.splitext(path)[1].lower()
    if ext in IMG_EXTS:
        pm = QPixmap(path)
        if not pm.isNull():
            return QIcon(pm.scaled(QSize(44, 44), Qt.KeepAspectRatio, Qt.SmoothTransformation))
    glyph, col = APP_BADGE.get(app, ('•', '#555'))
    pm = QPixmap(44, 44); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen); p.setBrush(QColor(col)); p.drawRoundedRect(3, 3, 38, 38, 9, 9)
    p.setPen(QColor('#ffffff')); f = QFont('Noto Sans'); f.setPixelSize(22); f.setBold(True); p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, glyph); p.end()
    return QIcon(pm)


def read_local_version(py_path):
    try:
        with open(py_path, 'r', encoding='utf-8', errors='replace') as fh:
            head = fh.read(8000)
        m = re.search(r'^VERSION = "([^"]+)"', head, re.M)
        return m.group(1) if m else None
    except OSError:
        return None


def read_local_app_name(py_path):
    try:
        with open(py_path, 'r', encoding='utf-8', errors='replace') as fh:
            head = fh.read(8000)
        m = re.search(r'^APP = "([^"]+)"', head, re.M)
        return m.group(1) if m else None
    except OSError:
        return None


def read_desktop_name(key):
    """The Name= a native app's own installer wrote into its menu entry.

    Read rather than assumed because GRAPHICartist (Qt) installs under either
    of two labels — a "(Qt preview)" one beside the Python build, or the plain
    name in place of it — and the row has to say the same thing the app menu
    does. Entries sit in applications/ beside the app payloads, so SHARE —
    the directory this launcher was itself installed into — locates them.
    """
    path = os.path.join(SHARE, 'applications', key + '.desktop')
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as fh:
            for line in fh:
                if line.startswith('Name='):
                    return line[5:].strip() or None
    except OSError:
        pass
    return None


def ver_tuple(v):
    return tuple(int(x) for x in re.findall(r'\d+', v or '')[:4])


# ---- Windows app store (one <key>.exe + <key>.json marker under WIN_APPS_DIR) --
def win_exe_path(key):
    return os.path.join(WIN_APPS_DIR, key + '.exe')


def win_read_marker(key):
    """The release build currently installed for this app, or {} if unknown."""
    try:
        with open(os.path.join(WIN_APPS_DIR, key + '.json'), 'r', encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def win_write_marker(key, data):
    try:
        os.makedirs(WIN_APPS_DIR, exist_ok=True)
        with open(os.path.join(WIN_APPS_DIR, key + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(data, fh)
    except OSError:
        pass


# ---- the shared licensed resources, on Windows ------------------------------
# On Linux every install.sh copies assets/fonts into the session's font
# directory and runs fc-cache, and every program on the machine sees them. This
# is the Windows half of that: the launcher carries the payload and unpacks it
# once into LOCALAPPDATA, and each app registers that directory at startup
# (register_licensed_fonts in draw/paint/pagecreator/webcreator).
#
# It is the launcher that carries it, rather than each app, because these are
# one-file PyInstaller builds: the same 55 MB inside six executables is 330 MB
# of release assets, and a one-file build unpacks its whole bundle to %TEMP%
# on EVERY launch. Delivered once, read from disk thereafter.
WIN_FONTS_DIR = os.path.join(WIN_APPS_DIR, 'fonts')
#: Written beside the unpacked fonts so a later launcher knows the payload it
#: unpacked is the payload it is carrying, and skips the copy when it is.
WIN_FONTS_STAMP = os.path.join(WIN_FONTS_DIR, '.installed-from.json')


def bundled_asset_dir(name):
    """<bundle>/<name> when running from a PyInstaller build, else None.

    PyInstaller unpacks --add-data next to the entry point, so this is the same
    question as "is there a <name> directory beside me".
    """
    here = os.path.dirname(os.path.abspath(__file__))
    d = os.path.join(here, name)
    return d if os.path.isdir(d) else None


def win_install_fonts():
    """Unpack the bundled typefaces to LOCALAPPDATA, once. Returns how many.

    Silent and best-effort: a launcher that cannot write its font cache should
    still open and still launch apps.
    """
    if not IS_WINDOWS:
        return 0
    src = bundled_asset_dir('licensed-fonts')
    if not src:
        return 0
    want = sum(len([f for f in files
                    if f.lower().endswith(('.ttf', '.otf', '.ttc'))])
               for _d, _s, files in os.walk(src))
    try:
        with open(WIN_FONTS_STAMP, encoding='utf-8') as fh:
            if json.load(fh).get('faces') == want:
                return 0            # already unpacked, and the same payload
    except (OSError, ValueError):
        pass
    n = 0
    try:
        for dirpath, _dirs, files in os.walk(src):
            rel = os.path.relpath(dirpath, src)
            out = WIN_FONTS_DIR if rel == '.' else os.path.join(WIN_FONTS_DIR, rel)
            os.makedirs(out, exist_ok=True)
            for fn in files:
                dst = os.path.join(out, fn)
                if not os.path.exists(dst):
                    shutil.copy2(os.path.join(dirpath, fn), dst)
                if fn.lower().endswith(('.ttf', '.otf', '.ttc')):
                    n += 1
        with open(WIN_FONTS_STAMP, 'w', encoding='utf-8') as fh:
            json.dump({'faces': want}, fh)
    except OSError:
        return n
    return n


class AppRow(QFrame):
    """One app: its banner (click to launch when installed), a short description,
    and an Update or Install button pinned to the top-right of the banner."""
    def __init__(self, win, info, launcher, py_path, banner_path, display_name, desc='', installed=True):
        super().__init__()
        self.win = win
        self.info = info
        self.launcher = launcher
        self.py_path = py_path
        self.banner_path = banner_path
        self.display_name = display_name
        self.installed = installed
        # On Windows an app with no .exe build yet can't be installed from here.
        self.no_windows = IS_WINDOWS and not info.get('winexe')
        # Nor can a native app on Linux: it is a compiled binary in another
        # repository, so there is no install.sh in this tarball to run.
        self.no_source = bool(info.get('native')) and not IS_WINDOWS
        self._win_update_url = None
        self.setObjectName('approw')

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignCenter)
        self._pm = QPixmap(banner_path) if (banner_path and os.path.isfile(banner_path)) else None
        if self._pm is None or self._pm.isNull():
            self._pm = None
            self.logo.setText(display_name)
            self.logo.setStyleSheet('font-size:22px;font-weight:bold;padding:26px;'
                                       'color:palette(window-text);background:palette(base);')
        lay.addWidget(self.logo)

        # The banner is artwork, one per product, so two builds of the same
        # product wear the same one — and display_name, the thing that tells
        # them apart, is only ever drawn when that artwork is *missing*. Which
        # made the GRAPHICartist rows identical on screen: the same amber
        # banner twice, differing only in their descriptions. Whatever the
        # resolved name carries in trailing brackets is the distinguishing
        # part, so put that on the banner where the eye already is.
        m = re.search(r'\(([^()]+)\)\s*$', display_name or '')
        self.badge_text = m.group(1) if m else ''
        self.badge = QLabel(self.badge_text, self)
        self.badge.setObjectName('rowbadge')
        # Only while there IS artwork: with none, the whole name is the banner
        # and a badge would repeat its last two words. A not-installed row
        # fetches its banner from the repo, so this is asked again below.
        self.badge.setVisible(bool(self.badge_text) and self._pm is not None)

        if not installed:
            self.setStyleSheet('#approw{}')      # dimmed look via opacity on the logo
            self.logo.setStyleSheet(self.logo.styleSheet() + 'opacity:.6;')

        if desc:
            self.caption = QLabel(desc)
            self.caption.setObjectName('appdesc')
            self.caption.setWordWrap(True)
            self.caption.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            lay.addWidget(self.caption)

        self._wire_launch()

        # Update button (installed apps) — top-right of the banner
        self.update_btn = QPushButton('Update', self)
        self.update_btn.setObjectName('updatebtn')
        self.update_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.update_btn.setVisible(False)
        self.update_btn.clicked.connect(self.do_update)
        self.update_data = None
        self.update_version = None

        # Install button (not-installed apps) — top-right of the banner
        self.install_btn = QPushButton('Install', self)
        self.install_btn.setObjectName('installbtn')
        self.install_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.install_btn.setVisible(not installed)
        self.install_btn.clicked.connect(self.do_install)
        self._proc = None

        if self.no_windows:
            # Can't install it here yet — say so plainly instead of offering Install.
            self.install_btn.setText('Windows version coming'); self.install_btn.setEnabled(False)
            self.install_btn.setToolTip('This app has no Windows build yet.')
            self.install_btn.setVisible(True)
        elif self.no_source and not installed:
            # Same shape as above, and for the same reason: an Install button
            # that cannot work is worse than one that says why.
            self.install_btn.setText('Build it from source'); self.install_btn.setEnabled(False)
            self.install_btn.setToolTip('The native build has its own repository.\n'
                                        'Build it there, then run its install.sh.')
            self.install_btn.setVisible(True)

        # On Linux installed apps already have a local banner; not-installed ones
        # (and every app on Windows, which has no local banner) fetch it from the repo.
        if (not installed) or IS_WINDOWS:
            self.win.fetch_banner(self)          # pull the banner from the repo to show it

    def _wire_launch(self):
        # Single click filters the file pane to this app; double click opens the app.
        self.logo.setCursor(QCursor(Qt.PointingHandCursor))
        self.logo.mousePressEvent = lambda e: self.win.select_app(self)
        self.logo.mouseDoubleClickEvent = lambda e: self.launch()
        if hasattr(self, 'caption'):
            self.caption.setCursor(QCursor(Qt.PointingHandCursor))
            self.caption.mousePressEvent = lambda e: self.win.select_app(self)
            self.caption.mouseDoubleClickEvent = lambda e: self.launch()

    def set_selected(self, on):
        self.setStyleSheet('#approw{background:palette(highlight);}' if on
                           else '#approw{background:transparent;}')

    def set_banner_width(self, w):
        self._bw = w
        if self._pm is not None and not self._pm.isNull():
            self.logo.setPixmap(self._pm.scaledToWidth(w, Qt.SmoothTransformation))
        if hasattr(self, 'caption'):
            # A word-wrapped QLabel reports a sizeHint for a width it guesses at,
            # and the column's layout believes it: the longest description came
            # out a line and a half short. The column is exactly `w` wide, so ask
            # the label what it needs at that width and hold it to the answer.
            self.caption.setMinimumHeight(self.caption.heightForWidth(w))
        QTimer.singleShot(0, lambda: (self._place_btn(self.update_btn), self._place_btn(self.install_btn)))

    def set_banner_pixmap(self, pm):
        """Called when a not-installed app's banner has been downloaded."""
        if pm is None or pm.isNull():
            return
        self._pm = pm
        self.logo.setText('')
        self.logo.setStyleSheet('' if self.installed else 'opacity:.6;')
        self.badge.setVisible(bool(self.badge_text))
        self.set_banner_width(getattr(self, '_bw', self.width() or 320))

    def _place_btn(self, btn):
        if btn.isVisible():
            btn.adjustSize()
            btn.move(self.width() - btn.width() - 12, 12)
            btn.raise_()
        self._place_badge()

    def _place_badge(self):
        """Top-right of the banner, under the button if one is up there too.

        Both can be showing at once — a not-installed native row has "Build it
        from source" in that corner — and 12px from the top is where the house
        puts things, so the badge takes the next line down rather than a
        different corner."""
        if not self.badge.isVisible():
            return
        self.badge.adjustSize()
        btn = next((b for b in (self.update_btn, self.install_btn) if b.isVisible()), None)
        y = 12 + (btn.height() + 6 if btn is not None else 0)
        self.badge.move(self.width() - self.badge.width() - 12, y)
        self.badge.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place_btn(self.update_btn)
        self._place_btn(self.install_btn)

    def launch(self):
        # Open the app fresh (no file). The hub stays open as a launching pad.
        if not self.installed:
            return
        self.win.run_cmd(self.info['key'])

    # ---- update (installed apps) ----
    def offer_update(self, version, data):
        self.update_version = version
        self.update_data = data
        self.update_btn.setText(f'Update to {version}')
        self.update_btn.setToolTip(f'Version {version} is available. Click to install.')
        self.update_btn.setVisible(True)
        self._place_btn(self.update_btn)

    # ---- Windows: offer/apply an update by re-downloading the .exe ----
    def offer_update_win(self, url, marker):
        self._win_update_url = url
        self._win_update_marker = marker
        self.update_btn.setText('Update')
        self.update_btn.setToolTip('A newer build is available. Click to download it.')
        self.update_btn.setVisible(True)
        self._place_btn(self.update_btn)

    def on_win_installed(self, is_update):
        """A Windows .exe finished downloading into WIN_APPS_DIR."""
        self.installed = True
        self.install_btn.setVisible(False)
        self._wire_launch()
        if self._pm is not None and not self._pm.isNull():
            self.logo.setStyleSheet('')          # undim now it's installed
        if is_update:
            self.update_btn.setText('Updated'); self.update_btn.setEnabled(False)
            self.update_btn.setVisible(True); self._win_update_url = None
            self._place_btn(self.update_btn)

    def do_update(self):
        if IS_WINDOWS:
            if self._win_update_url:
                self.win.win_download(self, self._win_update_url, is_update=True)
            return
        if not self.update_data:
            return
        try:
            compile(self.update_data, os.path.basename(self.py_path), 'exec')
        except SyntaxError:
            self.update_btn.setText('Download damaged'); self.update_btn.setEnabled(False); return
        try:
            import shutil
            if os.path.isfile(self.py_path):
                shutil.copy2(self.py_path, self.py_path + '.bak')
            tmp = self.py_path + '.new'
            with open(tmp, 'wb') as fh:
                fh.write(self.update_data)
            os.chmod(tmp, os.stat(self.py_path).st_mode if os.path.isfile(self.py_path) else 0o755)
            os.replace(tmp, self.py_path)
        except OSError as ex:
            self.update_btn.setText("Couldn't update"); self.update_btn.setToolTip(str(ex)); self.update_btn.setEnabled(False); return
        self.update_btn.setText('Updated — relaunch'); self.update_btn.setEnabled(False); self.update_data = None

    # ---- install (not-installed apps) ----
    def do_install(self):
        if IS_WINDOWS:
            name = self.info.get('winexe')
            if name:
                self.win.win_download(self, f"{RELEASE_DL}/{name}", is_update=False)
            return
        if self._proc is not None or self.no_source:
            return
        self.install_btn.setEnabled(False); self.install_btn.setText('Installing…'); self._place_btn(self.install_btn)
        appdir = self.info['dir']
        script = (
            'set -e; tmp="$(mktemp -d)"; trap \'rm -rf "$tmp"\' EXIT; '
            f'curl -fsSL "{TARBALL}" | tar -xz -C "$tmp" --strip-components=1; '
            f'bash "$tmp/{appdir}/install.sh"'
        )
        self._proc = QProcess(self)
        self._proc.setProcessChannelMode(QProcess.MergedChannels)
        self._proc.finished.connect(self._install_done)
        self._proc.errorOccurred.connect(lambda *_: self._install_done(1, None))
        self._proc.start('bash', ['-lc', script])

    def _install_done(self, code, status):
        out = ''
        try:
            out = bytes(self._proc.readAllStandardOutput()).decode(errors='replace') if self._proc else ''
        except Exception:
            pass
        self._proc = None
        if code == 0 and os.path.isfile(self.py_path):
            self.installed = True
            self.install_btn.setVisible(False)
            self.display_name = read_local_app_name(self.py_path) or self.display_name
            if os.path.isfile(self.banner_path):
                self.set_banner_pixmap(QPixmap(self.banner_path))
                self.logo.setStyleSheet('')
            self._wire_launch()
            self.win.check_update(self)
        else:
            self.install_btn.setEnabled(True); self.install_btn.setText('Install failed — retry')
            self.install_btn.setToolTip((out or 'Install did not complete.')[-600:])
            self._place_btn(self.install_btn)


class FilePane(QWidget):
    """The right-hand hub: a collapsible Recent list and a full file list for the
    two 'just a...' folders, filtered to the selected app. Open a file to launch it."""
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.filter_app = None
        self.setObjectName('filepane')
        v = QVBoxLayout(self); v.setContentsMargins(12, 12, 12, 12); v.setSpacing(6)

        self.title = QLabel('Your files'); self.title.setObjectName('panetitle'); v.addWidget(self.title)
        head = QHBoxLayout()
        self.sub = QLabel('Everything you make with the apps, in one place.')
        self.sub.setObjectName('panesub'); self.sub.setWordWrap(True)
        head.addWidget(self.sub, 1)
        self.import_btn = QPushButton('Import older files…'); self.import_btn.setObjectName('importbtn')
        self.import_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.import_btn.setToolTip('Find projects you saved before, and copy them into your “just a...” folders')
        self.import_btn.clicked.connect(lambda: self.win.import_dialog())
        head.addWidget(self.import_btn, 0, Qt.AlignTop)
        v.addLayout(head)

        self.rec_toggle = QToolButton(); self.rec_toggle.setObjectName('section')
        self.rec_toggle.setText('▾  Recent'); self.rec_toggle.setCheckable(True); self.rec_toggle.setChecked(True)
        self.rec_toggle.setCursor(QCursor(Qt.PointingHandCursor)); self.rec_toggle.clicked.connect(self.toggle_recent)
        v.addWidget(self.rec_toggle)
        self.rec_list = QListWidget(); self.rec_list.setObjectName('filelist'); self.rec_list.setMaximumHeight(140)
        self.rec_list.setIconSize(QSize(32, 32))
        self.rec_list.itemActivated.connect(self.open_item); self.rec_list.itemDoubleClicked.connect(self.open_item)
        v.addWidget(self.rec_list)

        self.files_lbl = QLabel('All files'); self.files_lbl.setObjectName('section'); v.addWidget(self.files_lbl)
        self.files_list = QListWidget(); self.files_list.setObjectName('filelist'); self.files_list.setIconSize(QSize(32, 32))
        self.files_list.itemActivated.connect(self.open_item); self.files_list.itemDoubleClicked.connect(self.open_item)
        v.addWidget(self.files_list, 1)
        self.empty = QLabel(''); self.empty.setObjectName('empty'); self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignCenter); v.addWidget(self.empty, 1)

        self.watcher = QFileSystemWatcher(self)
        for d in JUST_DIRS:
            try: os.makedirs(d, exist_ok=True)
            except OSError: pass
            if os.path.isdir(d): self.watcher.addPath(d)
        self.watcher.directoryChanged.connect(lambda _=None: self.refresh())
        self.refresh()

    def toggle_recent(self):
        on = self.rec_toggle.isChecked()
        self.rec_list.setVisible(on)
        self.rec_toggle.setText(('▾' if on else '▸') + '  Recent')

    def set_filter(self, app_key):
        self.filter_app = app_key
        name = APP_LABELS.get(app_key)
        self.title.setText(name if name else 'Your files')
        self.files_lbl.setText((name + ' files') if name else 'All files')
        self.refresh()

    def _add(self, listw, path, app, mtime=None):
        import time
        it = QListWidgetItem(make_file_icon(app, path), os.path.basename(path))
        folder = os.path.dirname(path).replace(HOME, '~')
        when = ('  ·  ' + time.strftime('%d %b %Y', time.localtime(mtime))) if mtime else ''
        it.setToolTip(f'{path}{when}\nOpens in {APP_LABELS.get(app, app)}')
        it.setData(Qt.UserRole, (app, path))
        listw.addItem(it)

    def refresh(self):
        # `is not None` below, not a plain truth test: an app with an empty
        # extension list means "none of these files are mine", and a falsy
        # test turns that into "all of them".
        exts = APP_EXTS.get(self.filter_app)
        self.rec_list.clear()
        for e in load_recents():
            if self.filter_app and e.get('app') != self.filter_app:
                continue
            self._add(self.rec_list, e['path'], e.get('app', ''))
        if self.rec_list.count() == 0:
            it = QListWidgetItem('Nothing opened recently'); it.setFlags(Qt.NoItemFlags); self.rec_list.addItem(it)

        self.files_list.clear(); n = 0
        for f in scan_files():
            if exts is not None and os.path.splitext(f['path'])[1].lower() not in exts:
                continue
            self._add(self.files_list, f['path'], f['app'], f['mtime']); n += 1
        if n == 0:
            self.files_list.hide(); self.empty.show()
            where = APP_LABELS.get(self.filter_app, 'the apps')
            self.empty.setText(f'No files yet.\n\nMake something in {where} and save it —\nit will show up here automatically.')
        else:
            self.empty.hide(); self.files_list.show()

    def open_item(self, it):
        d = it.data(Qt.UserRole)
        if d:
            self.win.launch_file(d[0], d[1])

    def open_current(self):
        """Open whichever list has a highlighted, real file — the full list
        first, then Recent. Returns True if something was opened."""
        for lw in (self.files_list, self.rec_list):
            it = lw.currentItem()
            if it is not None and it.isSelected() and it.data(Qt.UserRole):
                self.open_item(it); return True
        return False


class Launcher(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP)
        self.nam = QNetworkAccessManager(self)
        self.BANNER_W = 224
        self.selected_key = None

        # A centred, frameless popup dialog rather than an ordinary window.
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        central = QWidget(); central.setObjectName('popuproot'); self.setCentralWidget(central)
        outer = QVBoxLayout(central); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)

        # TOP — the title banner, spanning the full width over both panes
        self.header = QLabel(); self.header.setObjectName('headerbanner'); self.header.setAlignment(Qt.AlignCenter)
        self.header.setMinimumWidth(0)
        self._header_pm = QPixmap(BANNER_IMG) if os.path.isfile(BANNER_IMG) else None
        if self._header_pm is None or self._header_pm.isNull():
            self._header_pm = None
            self.header.setText(APP)
            self.header.setStyleSheet('font-size:22px;font-weight:bold;padding:30px;'
                                         'background:palette(base);color:palette(window-text);')
        outer.addWidget(self.header)

        # BODY — the apps column beside the file hub
        body = QHBoxLayout(); body.setContentsMargins(0, 0, 0, 0); body.setSpacing(0)
        outer.addLayout(body, 1)

        # LEFT column — a row per app, inside a scroll area. The rows used to sit
        # in a bare layout, which made the popup as tall as the app list rather
        # than the size asked for below: at seven apps the column wanted 886px on
        # an 800px screen, so every description was clipped mid-sentence. Scrolling
        # puts the window size back under this file's control, and the suite can
        # grow past seven apps without the popup growing with it.
        leftw = QWidget(); leftw.setObjectName('leftcol'); leftw.setFixedWidth(self.BANNER_W)
        left = QVBoxLayout(leftw); left.setContentsMargins(0, 0, 0, 0); left.setSpacing(0)
        self.rows = []
        self.rows_layout = left
        self.build_rows()
        left.addStretch(1)
        self.leftscroll = QScrollArea(); self.leftscroll.setObjectName('leftscroll')
        self.leftscroll.setWidget(leftw); self.leftscroll.setWidgetResizable(True)
        self.leftscroll.setFrameShape(QFrame.NoFrame)
        self.leftscroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.leftscroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        # Reserve the scrollbar's width instead of letting it sit over the
        # banners, so a banner is the same size whether the column scrolls or
        # not: 10 is the width the stylesheet below gives that scrollbar, plus 1
        # for the column's right-hand border.
        self.leftscroll.setFixedWidth(self.BANNER_W + 10 + 1)
        body.addWidget(self.leftscroll)

        # RIGHT — the file hub
        self.filepane = FilePane(self)
        body.addWidget(self.filepane, 1)

        # RIGHT — a slim actions strip: open the file selected in the hub, close
        # the window, and a Buy-Me-a-Coffee QR to tap or scan.
        side = QWidget(); side.setObjectName('sidebar'); side.setFixedWidth(148)
        sv = QVBoxLayout(side); sv.setContentsMargins(12, 12, 12, 12); sv.setSpacing(8)
        self.ok_btn = QPushButton('OK'); self.ok_btn.setObjectName('sideok')
        self.ok_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.ok_btn.setToolTip('Open the file selected in the list')
        self.ok_btn.clicked.connect(self.open_selected_file)
        sv.addWidget(self.ok_btn)
        self.sideclose_btn = QPushButton('Close'); self.sideclose_btn.setObjectName('sideclose')
        self.sideclose_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.sideclose_btn.setToolTip('Close this window (Esc)')
        self.sideclose_btn.clicked.connect(self.close)
        sv.addWidget(self.sideclose_btn)
        sv.addStretch(1)
        self.qr_lbl = QLabel(); self.qr_lbl.setObjectName('bmcqr'); self.qr_lbl.setAlignment(Qt.AlignCenter)
        self.qr_lbl.setCursor(QCursor(Qt.PointingHandCursor))
        self.qr_lbl.setToolTip('Buy me a coffee — tap, or scan with your phone')
        if os.path.isfile(BMC_QR):
            self.qr_lbl.setPixmap(QPixmap(BMC_QR).scaledToWidth(118, Qt.SmoothTransformation))
        else:
            self.qr_lbl.setText('☕')
        self.qr_lbl.mousePressEvent = lambda e: self.buy_coffee()
        qcap = QLabel('Buy me a coffee'); qcap.setObjectName('bmccap')
        qcap.setAlignment(Qt.AlignCenter); qcap.setWordWrap(True)
        sv.addWidget(self.qr_lbl); sv.addWidget(qcap)
        body.addWidget(side)

        self._scale_header()

        # Frameless window controls, overlaid on the top-right of the banner.
        from PySide6.QtWidgets import QMenu
        self.help_btn = QToolButton(central); self.help_btn.setObjectName('winbtn')
        self.help_btn.setText('?'); self.help_btn.setCursor(Qt.PointingHandCursor); self.help_btn.setToolTip('Help')
        self.help_btn.setPopupMode(QToolButton.InstantPopup)
        hm = QMenu(self.help_btn); hm.addAction('User Guide', self.open_manual); hm.addAction('About', self.about)
        hm.addSeparator(); hm.addAction('Buy Me a Coffee  ☕', self.buy_coffee)
        self.help_btn.setMenu(hm)
        self.close_btn = QToolButton(central); self.close_btn.setObjectName('closebtn')
        self.close_btn.setText('✕'); self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.setToolTip('Close (Esc)'); self.close_btn.clicked.connect(self.close)
        for b in (self.help_btn, self.close_btn):
            b.setFixedSize(20, 20)

        # Every colour here is a palette() reference, so the popup is whatever
        # colour the desktop is. It used to be a fixed dark slate — #1c1f24
        # panels, #dfe3e8 text — which looked right beside a dark Plasma theme
        # and like a foreign window beside Jan's (MaterialYouLight, generated
        # from his wallpaper: a lavender #e9eaf4 window and an olive #4b6723
        # highlight). Qt resolves palette() against the live palette, so this
        # follows a theme *change* too, rather than being correct until the
        # next wallpaper (Jan, 3 Dec).
        #
        # Three colours are deliberately not palette references, because they
        # are not chrome: the update pill stays red because "there is an update"
        # is a signal and not a surface; the row badge stays a translucent dark
        # pill because it sits on the banner artwork rather than on the window,
        # and artwork does not change with the theme; and the close button's
        # hover stays red for the same reason as every other close button.
        self.setStyleSheet('''
            QMainWindow { background: transparent; }
            #popuproot { background: palette(window); border: 1px solid palette(mid); }
            #winbtn, #closebtn { background: palette(button); color: palette(button-text);
                border: none; border-radius: 10px; font-size: 13px; font-weight: 700; }
            #winbtn:hover { background: palette(midlight); }
            #closebtn:hover { background: rgba(192,57,43,.95); color: #ffffff; }
            #winbtn::menu-indicator, #closebtn::menu-indicator { image: none; width: 0; }
            #leftscroll { background: palette(window); border: none;
                border-right: 1px solid palette(mid); }
            #leftcol { background: palette(window); }
            #leftscroll QScrollBar:vertical { background: palette(window); width: 10px; margin: 0; }
            #leftscroll QScrollBar::handle:vertical { background: palette(mid);
                border-radius: 5px; min-height: 24px; }
            #leftscroll QScrollBar::handle:vertical:hover { background: palette(dark); }
            #leftscroll QScrollBar::add-line:vertical, #leftscroll QScrollBar::sub-line:vertical { height: 0; }
            #leftscroll QScrollBar::add-page:vertical, #leftscroll QScrollBar::sub-page:vertical { background: none; }
            #approw { background: transparent; }
            #appdesc { color: palette(placeholder-text); font-size: 12px;
                padding: 9px 14px 13px 14px; background: palette(base); }
            #updatebtn { padding: 7px 14px; border-radius: 8px; font-weight: 600; font-size: 12px;
                background: #c0392b; color: #ffffff; border: 1px solid rgba(255,255,255,.25); }
            #updatebtn:hover { background: #d9483b; }
            #updatebtn:disabled { background: palette(mid); color: palette(placeholder-text); }
            #installbtn { padding: 7px 14px; border-radius: 8px; font-weight: 600; font-size: 12px;
                background: palette(highlight); color: palette(highlighted-text);
                border: 1px solid palette(mid); }
            #installbtn:hover { background: palette(dark); }
            #installbtn:disabled { background: palette(mid); color: palette(placeholder-text); }
            /* A label, not a button, and it sits on the banner artwork rather
               than on the window: dark and quiet so it reads as a note on the
               picture rather than something else to click. */
            #rowbadge { padding: 3px 8px; border-radius: 7px; font-size: 11px; font-weight: 600;
                background: rgba(18,21,26,.72); color: #f0f2f4; border: 1px solid rgba(255,255,255,.22); }
            #filepane { background: palette(window); }
            #panetitle { color: palette(window-text); font-size: 18px; font-weight: 700; }
            #panesub { color: palette(placeholder-text); font-size: 12px; }
            QToolButton#section { color: palette(window-text); font-size: 13px; font-weight: 600;
                border: none; padding: 6px 0; text-align: left; }
            QLabel#section { color: palette(placeholder-text); font-size: 12px; font-weight: 600;
                padding-top: 4px; }
            #filelist { background: palette(base); border: 1px solid palette(mid); border-radius: 8px;
                color: palette(text); padding: 4px; outline: none; }
            #filelist::item { padding: 7px; border-radius: 6px; }
            #filelist::item:selected { background: palette(highlight); color: palette(highlighted-text); }
            #empty { color: palette(placeholder-text); font-size: 13px; }
            #importbtn { background: palette(button); color: palette(button-text);
                border: 1px solid palette(mid); border-radius: 7px; padding: 5px 10px; font-size: 11px; }
            #importbtn:hover { background: palette(midlight); }
            #sidebar { background: palette(window); border-left: 1px solid palette(mid); }
            #sideok, #sideclose { padding: 8px 10px; border-radius: 8px;
                font-weight: 600; font-size: 13px; border: 1px solid palette(mid); }
            #sideok { background: palette(highlight); color: palette(highlighted-text); }
            #sideok:hover { background: palette(dark); }
            #sideclose { background: palette(button); color: palette(button-text); }
            #sideclose:hover { background: palette(midlight); }
            /* White plate under the QR so it scans whatever the desktop theme. */
            #bmcqr { background: #ffffff; border: 1px solid palette(mid);
                border-radius: 10px; padding: 5px; }
            #bmccap { color: palette(placeholder-text); font-size: 11px; }
        ''')

        for row in self.rows:
            row.set_banner_width(self.BANNER_W)
        screen = QApplication.primaryScreen().availableGeometry()
        w = min(760, int(screen.width() * 0.98))
        # The popup is as tall as its banners: the app column is not to scroll
        # while there is screen to show it on (Jan, 3 Dec). So the only cap on
        # the height is the screen — _fit_height asks the column what it needs
        # and the window becomes that. 480 is just the height to open at before
        # the rows have been measured; showEvent corrects it.
        self._max_h = int(screen.height() * 0.9)
        self.setFixedSize(w, min(480, self._max_h))
        self._position_winbtns()
        self._center_on_screen()

        if IS_WINDOWS:
            self.win_check_all()
        else:
            for row in self.rows:
                # Native apps have no <key>.py in this repo to compare a
                # VERSION against, so there is nothing here to check.
                if row.installed and not row.info.get('native'):
                    self.check_update(row)

    def open_selected_file(self):
        """The side 'OK' button: open the file highlighted in the hub. If none
        is selected, nudge the user rather than doing nothing."""
        if not self.filepane.open_current():
            from PySide6.QtWidgets import QToolTip
            QToolTip.showText(self.ok_btn.mapToGlobal(self.ok_btn.rect().center()),
                              'Select a file in the list first', self.ok_btn)

    def select_app(self, row):
        key = row.info['key']
        self.selected_key = None if self.selected_key == key else key
        for r in self.rows:
            r.set_selected(r.info['key'] == self.selected_key)
        self.filepane.set_filter(self.selected_key)

    def run_cmd(self, key, args=None):
        args = args or []
        if IS_WINDOWS:
            exe = win_exe_path(key)
            if not os.path.isfile(exe):
                return
            if not QProcess.startDetached(exe, [str(a) for a in args]):
                try: os.startfile(exe)   # last resort (ignores args)
                except OSError: pass
            return
        launcher = os.path.join(os.path.expanduser('~/.local/bin'), key)
        try:
            subprocess.Popen(['setsid', launcher] + args, start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            try: QProcess.startDetached(launcher, args)
            except Exception: pass

    def launch_file(self, app, path):
        self.run_cmd(app, [path])

    def open_manual(self):
        """Open the User Guide in an in-app window (falls back to the browser)."""
        _p = MANUAL
        if os.path.isfile(_p):
            try:
                from PySide6.QtWebEngineWidgets import QWebEngineView
                from PySide6.QtWidgets import QDialog, QVBoxLayout
                from PySide6.QtCore import QUrl as _U, Qt as _Qt
                _dlg = QDialog(self); _dlg.setWindowTitle('just a... CREATORsuite — User Guide'); _dlg.setWindowFlag(_Qt.Window, True); _dlg.resize(920, 840)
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


    def buy_coffee(self):
        if not open_external(BMC_URL):
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, APP,
                                "Couldn't open a web browser for the Buy Me a Coffee page.\n\n"
                                f"The address is:\n{BMC_URL}")

    def about(self):
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.about(self, APP, f'<b>{APP}</b><br>Version {VERSION}<br><br>'
                          'A home for the “just a...” apps and the files you make with them.')

    def import_dialog(self):
        from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QListWidget,
                                       QListWidgetItem, QPushButton, QLabel, QDialogButtonBox, QMessageBox)
        import shutil
        btn = self.filepane.import_btn
        btn.setText('Searching…'); btn.setEnabled(False); QApplication.processEvents()
        cands = find_importable()
        btn.setText('Import older files…'); btn.setEnabled(True)
        dlg = QDialog(self); dlg.setWindowTitle('Import older files'); dlg.resize(600, 480)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel('Projects found outside your “just a...” folders. Tick the ones to copy in — '
                           'the originals are left exactly where they are.'))
        lw = QListWidget(); lw.setIconSize(QSize(40, 40)); v.addWidget(lw, 1)
        for c in cands:
            it = QListWidgetItem(make_file_icon(c['app'], c['path']),
                                 f"{os.path.basename(c['path'])}      {os.path.dirname(c['path']).replace(HOME, '~')}")
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Unchecked)
            it.setToolTip(c['path']); it.setData(Qt.UserRole, c); lw.addItem(it)
        if not cands:
            it = QListWidgetItem('Nothing to import — everything is already in place.'); it.setFlags(Qt.NoItemFlags); lw.addItem(it)
        row = QHBoxLayout()
        ball = QPushButton('Select all'); bnone = QPushButton('Select none')
        ball.clicked.connect(lambda: [lw.item(i).setCheckState(Qt.Checked) for i in range(lw.count()) if lw.item(i).data(Qt.UserRole)])
        bnone.clicked.connect(lambda: [lw.item(i).setCheckState(Qt.Unchecked) for i in range(lw.count()) if lw.item(i).data(Qt.UserRole)])
        row.addWidget(ball); row.addWidget(bnone); row.addStretch(1); v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText('Copy in')
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
        if not dlg.exec():
            return
        n = 0
        for i in range(lw.count()):
            it = lw.item(i); c = it.data(Qt.UserRole)
            if not c or it.checkState() != Qt.Checked:
                continue
            ext = os.path.splitext(c['path'])[1].lower()
            dest_dir = JUST_PICS if ext in IMG_EXTS else JUST_DOCS
            try: os.makedirs(dest_dir, exist_ok=True)
            except OSError: pass
            dest = os.path.join(dest_dir, os.path.basename(c['path']))
            b, e = os.path.splitext(dest); k = 1
            while os.path.exists(dest):
                dest = f'{b} ({k}){e}'; k += 1
            try:
                shutil.copy2(c['path'], dest); _log_recent(c['app'], dest); n += 1
            except Exception:
                pass
        self.filepane.refresh()
        QMessageBox.information(self, APP, f'Copied {n} file(s) into your “just a...” folders.'
                               if n else 'No files were copied.')

    def _center_on_screen(self):
        screen = QApplication.primaryScreen().availableGeometry()
        fg = self.frameGeometry(); fg.moveCenter(screen.center()); self.move(fg.topLeft())

    def _scale_header(self):
        """Keep the banner spanning the full window width, over both panes."""
        if getattr(self, '_header_pm', None) and not self._header_pm.isNull():
            w = self.centralWidget().width() or self.width()
            if w > 0:
                self.header.setPixmap(self._header_pm.scaledToWidth(w, Qt.SmoothTransformation))

    def _fit_height(self):
        """Size the popup to its rows, so the app column does not scroll.

        It still can: the scroll area stays, and the screen is still the limit
        — a suite of twenty apps on a short screen would scroll rather than run
        off the bottom. But at the size the suite actually is, the window is
        the height of its banners and the scrollbar never appears.
        """
        if not getattr(self, 'rows', None):
            return
        # heightForWidth, not sizeHint: the descriptions are word-wrapped labels,
        # and their sizeHint is the one-line guess that under-measures them.
        inner = self.leftscroll.widget()
        rows_h = inner.heightForWidth(self.leftscroll.viewport().width())
        need = self.header.height() + rows_h + 2
        h = max(260, min(need, self._max_h))
        if h != self.height():
            self.setFixedSize(self.width(), h)

    def _position_winbtns(self):
        if not hasattr(self, 'close_btn'):
            return
        m = 8
        self.close_btn.move(self.width() - 20 - m, m)
        self.help_btn.move(self.width() - 20 - m - 20 - 6, m)
        self.close_btn.raise_(); self.help_btn.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._scale_header()
        self._position_winbtns()

    def showEvent(self, e):
        super().showEvent(e)
        self._scale_header()
        self._fit_height()
        self._center_on_screen()
        self._position_winbtns()

    def mousePressEvent(self, e):
        # Drag the frameless popup by its banner.
        if e.button() == Qt.LeftButton and e.position().y() <= self.header.height():
            handle = self.windowHandle()
            if handle is not None:
                handle.startSystemMove(); return
        super().mousePressEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close(); return
        super().keyPressEvent(e)

    def build_rows(self):
        names = {}
        for info in APPS:
            key = info['key']
            if IS_WINDOWS:
                # Each app is a standalone .exe under WIN_APPS_DIR; no local .py
                # or banner, so the banner is fetched from the repo (see AppRow).
                py_path = launcher = win_exe_path(key)
                banner_path = ''
                installed = bool(info.get('winexe')) and os.path.isfile(py_path)
                name = info.get('name') or key
            elif info.get('native'):
                # A compiled binary, so "installed" is the command itself
                # rather than a script under ~/.local/share. Its own
                # install.sh still puts the banner and a VERSION file beside
                # the other apps' payloads, which is what the row draws.
                app_dir = os.path.join(SHARE, key)
                py_path = os.path.join(app_dir, 'VERSION')
                launcher = os.path.join(os.path.expanduser('~/.local/bin'), key)
                banner_path = os.path.join(app_dir, 'banner.png')
                installed = os.path.isfile(launcher)
                name = (read_desktop_name(key) if installed else None) or info.get('name') or key
            else:
                app_dir = os.path.join(SHARE, key)
                py_path = os.path.join(app_dir, key + '.py')
                launcher = os.path.join(os.path.expanduser('~/.local/bin'), key)
                banner_path = os.path.join(app_dir, 'banner.png')
                installed = os.path.isfile(py_path)
                name = (read_local_app_name(py_path) if installed else None) or info.get('name') or key
            # Two rows reading the same thing is the same problem two menu
            # entries are, and it is reachable: the Qt GRAPHICartist installs
            # under either a "(Qt preview)" label or the plain name, and on
            # the second of those its entry matches the Python build's
            # exactly. The native row is the one that gives way, because the
            # Python build is the incumbent and this is the newcomer.
            if name in names:
                name = f'{name} (Qt)' if info.get('native') else f'{name} ({key})'
            names[name] = key
            APP_LABELS[key] = name

            row = AppRow(self, info, launcher, py_path, banner_path, name, info.get('desc', ''), installed)
            self.rows_layout.addWidget(row)
            self.rows.append(row)

    def fetch_banner(self, row):
        """Download a not-installed app's banner from the repo so its row looks right.

        `bannerdir` is for an app whose code lives elsewhere but whose artwork
        is still ours: the Qt GRAPHICartist wears the same amber banner as the
        Python one, which is the point — one piece of artwork per product, not
        one per build.
        """
        url = f"{RAW}/{row.info.get('bannerdir') or row.info['dir']}/banner.png"
        req = QNetworkRequest(QUrl(url)); req.setTransferTimeout(20000)
        reply = self.nam.get(req)
        def done():
            try:
                if reply.error() == QNetworkReply.NoError:
                    pm = QPixmap(); pm.loadFromData(bytes(reply.readAll()))
                    row.set_banner_pixmap(pm)
                    # A row that arrives with artwork is taller than the row
                    # that was holding its place, and the window is sized to
                    # the rows. Measure again — on Windows every row comes
                    # this way, so without this the popup keeps the height it
                    # had when every banner was still a line of text.
                    QTimer.singleShot(0, self._fit_height)
            finally:
                reply.deleteLater()
        reply.finished.connect(done)

    def check_update(self, row):
        path = row.info['dir'] + '/' + row.info['key'] + '.py'
        url = f"{RAW}/{path}"
        req = QNetworkRequest(QUrl(url))
        req.setAttribute(QNetworkRequest.CacheLoadControlAttribute, QNetworkRequest.AlwaysNetwork)
        req.setRawHeader(b'Cache-Control', b'no-cache'); req.setTransferTimeout(20000)
        reply = self.nam.get(req)
        reply.finished.connect(lambda: self.update_checked(reply, row))

    def update_checked(self, reply, row):
        try:
            if reply.error() != QNetworkReply.NoError:
                return
            data = bytes(reply.readAll())
        finally:
            reply.deleteLater()
        m = re.search(rb'^VERSION = "([^"]+)"', data, re.M)
        if not m:
            return
        remote = m.group(1).decode()
        local = read_local_version(row.py_path)
        if local is None:
            return
        if ver_tuple(remote) > ver_tuple(local):
            row.offer_update(remote, data)

    # ---- Windows: detect updates and download .exe installs ------------------
    def win_ensure_release(self, cb):
        """Fetch the latest GitHub release's asset list once, then call cb()."""
        if getattr(self, '_win_assets', None) is not None:
            cb(); return
        req = QNetworkRequest(QUrl(API_LATEST))
        req.setRawHeader(b'User-Agent', b'just-a-CREATORsuite')
        req.setRawHeader(b'Accept', b'application/vnd.github+json')
        req.setAttribute(QNetworkRequest.CacheLoadControlAttribute, QNetworkRequest.AlwaysNetwork)
        req.setTransferTimeout(20000)
        reply = self.nam.get(req)
        def done():
            assets = {}
            try:
                if reply.error() == QNetworkReply.NoError:
                    rel = json.loads(bytes(reply.readAll()).decode('utf-8', 'replace'))
                    for a in rel.get('assets', []):
                        if a.get('name'):
                            assets[a['name']] = a
            except (ValueError, TypeError):
                assets = {}
            finally:
                reply.deleteLater()
            self._win_assets = assets
            cb()
        reply.finished.connect(done)

    def win_check_all(self):
        self.win_ensure_release(self._win_apply_updates)

    def _win_apply_updates(self):
        assets = getattr(self, '_win_assets', None) or {}
        for row in self.rows:
            name = row.info.get('winexe')
            if not name or not row.installed:
                continue
            asset = assets.get(name)
            if not asset:
                continue
            latest = asset.get('updated_at') or ''
            have = win_read_marker(row.info['key']).get('updated_at') or ''
            if latest and latest != have:
                url = asset.get('browser_download_url') or f"{RELEASE_DL}/{name}"
                row.offer_update_win(url, latest)

    def win_download(self, row, url, is_update):
        """Download an app's .exe into WIN_APPS_DIR, then mark it installed."""
        key = row.info['key']; name = row.info.get('winexe')
        btn = row.update_btn if is_update else row.install_btn
        verb = 'Updating' if is_update else 'Installing'
        btn.setEnabled(False); btn.setText(verb + '…'); row._place_btn(btn)
        # Make sure we know the release metadata so we can stamp the marker.
        if getattr(self, '_win_assets', None) is None:
            self.win_ensure_release(lambda: self.win_download(row, url, is_update)); return
        req = QNetworkRequest(QUrl(url))
        req.setRawHeader(b'User-Agent', b'just-a-CREATORsuite')
        req.setTransferTimeout(180000)
        reply = self.nam.get(req)
        def prog(rcv, tot):
            if tot > 0:
                btn.setText(f'{verb} {int(rcv * 100 / tot)}%'); row._place_btn(btn)
        def done():
            try:
                data = bytes(reply.readAll()) if reply.error() == QNetworkReply.NoError else b''
            finally:
                reply.deleteLater()
            ok = False
            if data[:2] == b'MZ':                       # a genuine Windows executable
                try:
                    os.makedirs(WIN_APPS_DIR, exist_ok=True)
                    exe = win_exe_path(key); tmp = exe + '.new'
                    with open(tmp, 'wb') as fh:
                        fh.write(data)
                    os.replace(tmp, exe)
                    marker = (self._win_assets or {}).get(name, {}).get('updated_at')
                    win_write_marker(key, {'updated_at': marker, 'name': name})
                    ok = True
                except OSError:
                    ok = False
            if ok:
                row.on_win_installed(is_update)
            else:
                btn.setEnabled(True)
                btn.setText('Update' if is_update else 'Install failed — retry')
                row._place_btn(btn)
        reply.downloadProgress.connect(prog)
        reply.finished.connect(done)


def main():
    QApplication.setDesktopFileName('collectionofapps')
    app = QApplication(sys.argv)
    app.setApplicationName('COLLECTIONofApps')
    app.setApplicationDisplayName(APP)
    app.setOrganizationName(ORG)
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(QIcon(ICON) if os.path.isfile(ICON) else QIcon.fromTheme('collectionofapps'))
    # Before any window: on Windows this is what puts Jan's typefaces on the
    # machine, and the apps launched from here read them off disk.
    win_install_fonts()
    w = Launcher()
    w.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
