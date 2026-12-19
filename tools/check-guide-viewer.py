#!/usr/bin/env python3
"""Does every app open its guides in the same window, with Close, Print and Full Screen?

Jan's handwritten review of 18 December 2026 reports the same gap four separate
times, once per app he happened to try:

    (All)           "Manuals don't open, nor quick guide."
    (WEB)           "Help > User guide works, but can't be closed, enlarged, nor
                     print off. Help > quick start is the same."
    (CREATORsuite)  "User guide opens ... but no close (or print, fullscreen,
                     options on it)."
    (MOVIE / PAINT) "like in all apps ... there is no fullscreen/close/print."
    (GRAPHIC)       "user + quick guides have buttons ... but don't look like all
                     the other guides (in other apps)."

Four reports, one defect, and the reason it is one defect is that there were six
copies of the same seventeen lines: a bare `QDialog`, a `QVBoxLayout` at zero
margins, and a `QPdfView`/`QWebEngineView` as its only child. Nothing to close it
with but the window manager's own button, nothing to print with at all, and six
places to fix it in. MOVIEeditor made it seven by not opening a window at all --
it handed the file to `xdg-open` and let whatever answered be the guide, which is
why its chrome matched nothing.

    tools/check-guide-viewer.py          # non-zero if an app grows its own viewer again
    tools/check-guide-viewer.py --live   # also open every guide and work the toolbar
    tools/check-guide-viewer.py --write  # stamp the guide viewer kit into the apps

`KIT` below is the one window, stamped one copy per app by `--write` exactly the
way `check-flat.py` stamps the flat chrome kit and `check-theme.py` the desktop
theme kit. Each app installs as one standalone `.py` (install.sh copies the
single file), so a shared module is not available to import from -- a stamped
block checked for drift is this tree's way of having one implementation anyway
(JAN-196).

**The static side** asks five things of each app: that its copy of the kit has
not drifted, that every guide it bundles is opened through `open_guide()`, that
no guide entry point builds a window of its own, that each guide it is expected
to ship is *offered* -- a Help entry carrying that guide's name -- and that it
offers nothing it does not ship. The third matters in a year: `QDialog` is three
lines away at any time, and a seventh copy would reach Jan looking like the first
six. The last two are JAN-766's, and are the reason that card existed at all:
the launcher shipped no Quick Start *and* had no Quick Start entry, and because
nothing measured either side against the other, the whole defect reached Jan as
"nor quick guide" with every check in this tree green behind it.

**The live side** opens each guide for real and works the toolbar, because
"there is a Close button" and "Close closes" are different claims and it was the
first that was true. It asserts the actions are there, that Full Screen goes both
ways, that the window remembers the size it was left at, and that Print reaches
a printer -- printed to a PDF in a temp directory, so the check needs no paper.

**What each app is expected to ship is a table** (`EXPECTED`), not a reading of
the disk. The difference is the whole of JAN-744's regression hole: while
DIGITALartist shipped nothing, this check measured the exemption *from the files
on disk*, so "has no guides" excused "has no Help entries" and the run still
passed. The reasoning was that the exemption would lapse by itself the day the
guides landed -- and it did. What it did not do was stop excusing them again if
they ever went away: measured on 18 December, with JAN-744's four files deleted
from the merged tree, the check printed `note: digitalartist ships no
manual/quickstart` and exited **0**. A check that cannot tell a document that was
deleted from one that was never written is not a guard on the document.

So the expectation is written down, and as of JAN-766 every app is held to all
of it: the launcher was the one genuine short, and its Quick Start now ships.
`EXPECTED` keeps the shape that let that be said, because an exemption that has
to be typed out is one somebody has to argue for.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS_DIR = os.path.join(REPO, 'apps')

#: The same seven apps check-flat.py and check-theme.py list: drawartist is an
#: empty shim and page_assets.py / page_templates.py are data modules.
APPS = [
    'collectionofapps',
    'digitalartist',
    'draw',
    'movie',
    'pagecreator',
    'paint',
    'webcreator',
]

#: The Help entry points, and the document each one shows. The value is the
#: basename without a suffix: an app ships `manual.pdf` or `manual.html` and
#: picks whichever it has, so the check looks for either.
ENTRIES = {
    'open_manual': 'manual',
    'open_quickstart': 'quickstart',
}

#: The name each entry point goes by in the Help menu. A document on disk and a
#: method in the file are not an offer to the user: the launcher had
#: `open_manual` wired to `User Guide` and a Quick Start that was neither, and a
#: method nothing calls would read here exactly like one that is on the menu.
#:
#: Matched as a substring of the label with the accelerator and the ellipsis
#: taken off, so '&Quick Start…' and '&Quick Start Guide' both count. Not an
#: exact match, because the suite is not of one mind about the longer name --
#: MOVIEeditor and the launcher say "Quick Start", GRAPHICartist, PAGEdesigner
#: and WEBcreator say "Quick Start Guide" -- and that disagreement is a wording
#: question, not the defect this is here to catch (JAN-766).
LABELS = {
    'open_manual': 'User Guide',
    'open_quickstart': 'Quick Start',
}

#: What each app is expected to ship, written down rather than read off the disk.
#: See the note in the module docstring: measuring the expectation from the files
#: present is what let DIGITALartist's absence excuse itself, and would have let
#: JAN-744's four documents be deleted again without the check noticing.
#:
#: There are no exemptions left. The launcher was the last one and JAN-766 closed
#: it; an app added here is expected to ship and offer both guides from the day
#: its name goes in, and anything less is a fault with a reason attached rather
#: than a `note:` that passes.
EXPECTED = {app: set(ENTRIES) for app in APPS}

#: What to do about a guide whose shortcut section is missing or stale, by app.
#: WEBcreator's is not the same answer as everyone else's: its four guides are
#: 8.4 MB of generated artefact and a branch that commits them conflicts with
#: every other branch that did the same, so they are refreshed on main by
#: `--publish` while a plain run writes into build/webcreator/ (JAN-715).
REMEDY = {
    None: "Rebuild it with the app's tools/build-*manual.py.",
    'webcreator': 'Refresh it on main with `python3 tools/build-webmanual.py --publish`; '
                  'a branch must not commit these (JAN-715), so this is expected to fail '
                  'on a branch that changed the generator, and clears on main.',
    'collectionofapps': 'It is hand-kept and has no generator: run '
                        '`python3 tools/guide_shortcuts.py --write`.',
}

BEGIN = "# --- guide viewer kit -- generated by tools/check-guide-viewer.py --write ----"
END = "# --- end guide viewer kit -----------------------------------------------------"

# =============================================================================
# The kit. Change it here and run --write; there is nowhere else to change it.
#
# It takes its own imports under private names so that it is the same text in
# all seven apps regardless of what each one happens to import at the top -- the
# flat chrome kit and the desktop theme kit do the same, for the same reason.
#
# Two things it deliberately does not re-implement. `flat_toolbar()` dresses the
# bar, so the guide window is the same grey as every other bar in the suite --
# which is the whole of Jan's GRAPHIC note, that its guides "don't look like all
# the other guides". And `open_external()` is the fallback, so the xdg-open /
# default-browser dance of JAN-197 is still written once in each app rather than
# twice.
# =============================================================================
KIT = r'''# The guide window's base class, taken under a private name for the same reason
# every other import in this block is: a class statement needs its base resolved
# at import time, and no two apps spell their QDialog import the same way.
from PySide6.QtWidgets import QDialog as _GuideBase

# One guide window for the whole suite (JAN-740). Jan, reviewing the suite on
# 18 December 2026, reported the same thing four times in one page -- the guide
# opens and then there is no way to close it, print it, or make it bigger:
#
#   (WEB)  "Help > User guide works, but can't be closed, enlarged, nor print
#           off. Help > quick start is the same."
#   (suite) "User guide opens ... but no close (or print, fullscreen, options)."
#
# It was four reports of one defect because it was six copies of one bare
# QDialog. This is the window all of them became: a toolbar with Close, Print,
# Full Screen and zoom, and the document under it.
#
# Every button also has a key, because Jan asked for keyboard shortcuts in the
# help ("Add keyboard shortcuts in all help bits") and a guide window that lists
# shortcuts and answers none of its own would be a poor advertisement: Esc or
# Ctrl+W closes, Ctrl+P prints, F11 goes full screen, Ctrl+- / Ctrl++ zoom and
# Ctrl+0 fits the width.

#: The published copy, used when an app was installed without its documents.
GUIDE_SITE = 'https://janszafranski.github.io/just-a-collection-of-apps/'

#: Where a guide window's size is remembered. Its own store rather than the
#: app's QSettings, because this block is the same text in all seven apps and
#: each app's ORG differs. The key carries the app directory and the document,
#: so GRAPHIC's User Guide and its Quick Start keep their own size, and so do
#: the same two in PAGEdesigner.
GUIDE_SETTINGS = ('justapps', 'guides')


def guide_key(path):
    """The settings key a guide's window geometry is remembered under."""
    import os as _gos
    folder = _gos.path.basename(_gos.path.dirname(_gos.path.abspath(path)))
    return f'{folder}/{_gos.path.splitext(_gos.path.basename(path))[0]}'


def guide_view(parent, path):
    """The widget that shows `path`, as a (widget, kind, document) triple.

    Raises rather than returning None when the document cannot be shown, so the
    caller can say *why* it fell back. The six dialogs this replaced each wrapped
    their construction in `except Exception: pass` and then opened `xdg-open`
    instead, which is how "the manual opens in some other program" and "PySide6
    has no QtPdf here" arrived at Jan looking identical (JAN-754).
    """
    import os as _gos
    from PySide6.QtCore import QUrl as _GUrl
    if path.lower().endswith('.pdf'):
        from PySide6.QtPdf import QPdfDocument as _GPdfDoc
        from PySide6.QtPdfWidgets import QPdfView as _GPdfView
        doc = _GPdfDoc(parent)
        err = doc.load(path)
        if err != _GPdfDoc.Error.None_:
            raise RuntimeError(f'the PDF would not load ({err.name})')
        view = _GPdfView(parent)
        view.setDocument(doc)
        view.setPageMode(_GPdfView.PageMode.MultiPage)
        view.setZoomMode(_GPdfView.ZoomMode.FitToWidth)
        return view, 'pdf', doc
    try:
        from PySide6.QtWebEngineWidgets import QWebEngineView as _GWeb
    except ImportError:
        # No Chromium in this build of PySide6. The guides are self-contained
        # HTML with their pictures inlined as data URIs, which QTextBrowser can
        # read, so the guide still opens in the app -- smaller, but here.
        from PySide6.QtWidgets import QTextBrowser as _GText
        view = _GText(parent)
        view.setOpenExternalLinks(True)
        with open(path, encoding='utf-8', errors='replace') as fh:
            view.setHtml(fh.read())
        return view, 'text', None
    view = _GWeb(parent)
    view.load(_GUrl.fromLocalFile(_gos.path.abspath(path)))
    return view, 'web', None


class GuideWindow(_GuideBase):
    """A bundled guide, in a window that can be closed, printed and enlarged."""

    #: What the zoom buttons walk through. Coarse on purpose: this is a document
    #: being read, not a drawing being measured, so four steps either side of
    #: 100% is the whole useful range and a 1% spin box would be in the way.
    GUIDE_ZOOMS = (0.5, 0.67, 0.8, 1.0, 1.25, 1.5, 2.0, 3.0)

    def __init__(self, parent, path, title):
        super().__init__(parent)
        from PySide6.QtCore import Qt as _GQt
        from PySide6.QtWidgets import QToolBar as _GToolBar, QVBoxLayout as _GVBox
        self.guide_path = path
        self.setWindowTitle(title)
        # A real window and not a dialog-shaped box: a frame, a maximise button,
        # a place on the taskbar, and a size the user can drag. Jan's "can't be
        # ... enlarged" was partly this.
        self.setWindowFlag(_GQt.Window, True)
        self.setSizeGripEnabled(True)
        self._guide_zoom = 1.0
        self._guide_geom = None
        self._guide_printer = None
        self._guide_pending_print = None

        lay = _GVBox(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.guide_bar = _GToolBar(self)
        self.guide_bar.setMovable(False)
        self.guide_bar.setFloatable(False)
        lay.addWidget(self.guide_bar)
        self.guide_widget, self.guide_kind, self.guide_doc = guide_view(self, path)
        lay.addWidget(self.guide_widget, 1)
        # Chromium loads the page in its own time, and prints nothing at all if
        # asked before it has one. The flag is how a Ctrl+P in the first second
        # waits for the page instead of being quietly dropped.
        self._guide_loaded = self.guide_kind != 'web'
        if self.guide_kind == 'web':
            self.guide_widget.loadFinished.connect(self._guide_page_loaded)
        self._guide_build_bar()
        flat_toolbar(self.guide_bar, labels=False)
        self._guide_restore()

    # -- the bar ------------------------------------------------------------

    def _guide_act(self, text, keys, slot, tip):
        from PySide6.QtGui import QAction as _GAction, QKeySequence as _GKeySeq
        act = _GAction(text, self)
        if keys:
            act.setShortcuts([_GKeySeq(k) for k in keys])
        act.setToolTip(tip)
        act.triggered.connect(slot)
        self.guide_bar.addAction(act)
        return act

    def _guide_build_bar(self):
        from PySide6.QtWidgets import QLabel as _GLabel, QSizePolicy as _GPolicy, QWidget as _GWidget
        # Close first, because "no close" is the complaint, and the first thing
        # in a bar is the thing that gets found.
        self.guide_close = self._guide_act(
            'Close', ('Esc', 'Ctrl+W'), self.close, 'Close this guide (Esc)')
        self.guide_print = self._guide_act(
            'Print…', ('Ctrl+P',), self.guide_do_print, 'Print this guide (Ctrl+P)')
        self.guide_full = self._guide_act(
            'Full Screen', ('F11',), self.guide_toggle_fullscreen,
            'Fill the screen with this guide (F11)')
        self.guide_full.setCheckable(True)
        self.guide_bar.addSeparator()
        self._guide_act('−', ('Ctrl+-',), lambda: self.guide_step_zoom(-1), 'Smaller (Ctrl+-)')
        self.guide_readout = _GLabel('100%', self.guide_bar)
        self.guide_readout.setMinimumWidth(46)
        self.guide_bar.addWidget(self.guide_readout)
        self._guide_act('+', ('Ctrl++', 'Ctrl+='), lambda: self.guide_step_zoom(1), 'Bigger (Ctrl++)')
        self._guide_act('Fit Width', ('Ctrl+0',), self.guide_fit_width,
                        'Fit the page to the window (Ctrl+0)')
        spacer = _GWidget(self.guide_bar)
        spacer.setSizePolicy(_GPolicy.Expanding, _GPolicy.Preferred)
        self.guide_bar.addWidget(spacer)
        self._guide_act('Open Outside', (), self.guide_open_external,
                        'Open this guide in the desktop’s own viewer')

    # -- what the buttons do -------------------------------------------------

    def guide_toggle_fullscreen(self):
        """F11, both ways. The toolbar stays visible full screen -- a guide you
        cannot get out of is the defect this window exists to fix."""
        if self.isFullScreen():
            self.showNormal()
        else:
            self._guide_geom = self.saveGeometry()
            self.showFullScreen()
        self.guide_full.setChecked(self.isFullScreen())

    def reject(self):
        """Esc. Out of full screen first, out of the window second."""
        if self.isFullScreen():
            self.guide_toggle_fullscreen()
            return
        super().reject()

    def guide_step_zoom(self, by):
        zooms = list(self.GUIDE_ZOOMS)
        near = min(range(len(zooms)), key=lambda i: abs(zooms[i] - self._guide_zoom))
        self._guide_zoom = zooms[max(0, min(len(zooms) - 1, near + by))]
        self._guide_apply_zoom()

    def guide_fit_width(self):
        if self.guide_kind == 'pdf':
            from PySide6.QtPdfWidgets import QPdfView as _GPdfView
            self.guide_widget.setZoomMode(_GPdfView.ZoomMode.FitToWidth)
            self.guide_readout.setText('Fit')
            return
        self._guide_zoom = 1.0
        self._guide_apply_zoom()

    def _guide_apply_zoom(self):
        if self.guide_kind == 'pdf':
            from PySide6.QtPdfWidgets import QPdfView as _GPdfView
            self.guide_widget.setZoomMode(_GPdfView.ZoomMode.Custom)
            self.guide_widget.setZoomFactor(self._guide_zoom)
        elif self.guide_kind == 'web':
            self.guide_widget.setZoomFactor(self._guide_zoom)
        else:
            # QTextBrowser has no zoom factor; the base font is the same lever.
            font = self.guide_widget.font()
            base = getattr(self, '_guide_base_pt', None)
            if base is None:
                base = self._guide_base_pt = font.pointSizeF()
            font.setPointSizeF(base * self._guide_zoom)
            self.guide_widget.setFont(font)
        self.guide_readout.setText(f'{round(self._guide_zoom * 100)}%')

    def guide_do_print(self):
        """Ctrl+P. A PDF guide is rendered page by page onto the printer; an HTML
        one is handed to whichever view is showing it."""
        from PySide6.QtPrintSupport import QPrinter as _GPrinter, QPrintDialog as _GPrintDialog
        printer = _GPrinter(_GPrinter.HighResolution)
        printer.setDocName(self.windowTitle())
        if _GPrintDialog(printer, self).exec() != _GPrintDialog.Accepted:
            return False
        return self.guide_print_to(printer)

    #: What a guide page is rastered at before it goes onto the sheet. A printer
    #: here reports 1200 dpi, and an A4 page at 1200 dpi is 9916x14016 pixels --
    #: a 556 MB image, 127 of them for WEBcreator's manual, on a machine with
    #: 16 GB in it. The pictures in these guides are screenshots, so there is no
    #: detail above ~150 dpi to lose; the painter scales each page onto the sheet.
    GUIDE_PRINT_DPI = 150

    def guide_print_to(self, printer):
        """Print to an already-configured QPrinter. Split out from the dialog so
        that --live can print to a file and check that something came out.

        The printer's page range is honoured, so "print off" page 5 of the guide
        prints page 5 and not all 127 of them.
        """
        from PySide6.QtCore import QRectF as _GRectF, QSize as _GSize
        from PySide6.QtGui import QPainter as _GPainter
        from PySide6.QtPrintSupport import QPrinter as _GPrinter
        if self.guide_kind == 'pdf':
            area = printer.pageRect(_GPrinter.DevicePixel)
            wanted = printer.pageRanges()
            pages = [p for p in range(self.guide_doc.pageCount())
                     if wanted.isEmpty() or wanted.contains(p + 1)]
            painter = _GPainter()
            if not pages or not painter.begin(printer):
                return False
            try:
                for nth, page in enumerate(pages):
                    if nth:
                        printer.newPage()
                    size = self.guide_doc.pagePointSize(page)
                    if size.width() <= 0 or size.height() <= 0:
                        continue
                    image = self.guide_doc.render(page, _GSize(
                        max(1, round(size.width() / 72 * self.GUIDE_PRINT_DPI)),
                        max(1, round(size.height() / 72 * self.GUIDE_PRINT_DPI))))
                    scale = min(area.width() / size.width(), area.height() / size.height())
                    painter.drawImage(_GRectF(area.x(), area.y(),
                                              size.width() * scale, size.height() * scale), image)
            finally:
                painter.end()
            return True
        if self.guide_kind == 'web':
            # Chromium prints asynchronously and needs the printer to outlive
            # this call, so it is parked on the window until printFinished.
            self._guide_printer = printer
            if not self._guide_loaded:
                self._guide_pending_print = printer
            else:
                self.guide_widget.print(printer)
            return True
        self.guide_widget.document().print_(printer)
        return True

    def _guide_page_loaded(self, ok):
        self._guide_loaded = bool(ok)
        waiting, self._guide_pending_print = self._guide_pending_print, None
        if ok and waiting is not None:
            self.guide_widget.print(waiting)

    def guide_open_external(self):
        open_external(self.guide_path, is_file=True)

    # -- remembering the size ------------------------------------------------

    def _guide_restore(self):
        from PySide6.QtCore import QSettings as _GSettings
        saved = _GSettings(*GUIDE_SETTINGS).value(guide_key(self.guide_path) + '/geometry')
        if not (saved is not None and self.restoreGeometry(saved)):
            self.resize(920, 840)

    def closeEvent(self, event):
        from PySide6.QtCore import QSettings as _GSettings
        # Never remember a full-screen geometry: the size stashed on the way in
        # is the one the window should come back as.
        geom = self._guide_geom if self.isFullScreen() else self.saveGeometry()
        if geom is not None:
            store = _GSettings(*GUIDE_SETTINGS)
            store.setValue(guide_key(self.guide_path) + '/geometry', geom)
        super().closeEvent(event)


def open_guide(parent, path, title, url=GUIDE_SITE):
    """Open a bundled guide in the suite's shared viewer.

    Returns True when the in-app window opened. When it did not, the reason is
    said out loud and the document is handed to the desktop -- the same fallback
    as before, but no longer a silent one.

    Opening the same guide twice raises the window that is already up instead of
    stacking a second copy behind it.
    """
    import os as _gos
    from PySide6.QtWidgets import QMessageBox as _GMsg
    open_windows = getattr(parent, '_guide_wins', None)
    if open_windows is None:
        open_windows = parent._guide_wins = {}
    showing = open_windows.get(path)
    if showing is not None and showing.isVisible():
        showing.raise_()
        showing.activateWindow()
        return True
    if not _gos.path.isfile(path):
        _GMsg.information(parent, title,
                          'That guide was not installed with the app.\n\n'
                          'Opening the published copy in a browser instead.')
        open_external(url)
        return False
    try:
        window = GuideWindow(parent, path, title)
    except Exception as exc:
        _GMsg.warning(parent, title,
                      f'This guide could not be shown in the app:\n{exc}\n\n'
                      f'Opening it in the desktop’s own viewer instead.\n\n{path}')
        open_external(path, is_file=True)
        return False
    open_windows[path] = window
    window.show()
    window.raise_()
    window.activateWindow()
    return True
'''

def source(app):
    return os.path.join(APPS_DIR, app, f'{app}.py')


def kit_block(text):
    """The app's copy of the kit, or None if it has not been stamped in."""
    if BEGIN not in text or END not in text:
        return None
    return text.split(BEGIN, 1)[1].split(END, 1)[0].strip('\n') + '\n'


def body(text):
    """The app's own code, with its copy of the kit cut out. The kit calls
    `open_guide` itself, so a rule asked of the uncut text would pass on every
    app for free."""
    block = kit_block(text)
    return text.replace(block, '') if block else text


def entry(tree, name):
    """The `def name(self, ...)` node anywhere in the app, or None."""
    return next((n for n in ast.walk(tree)
                 if isinstance(n, ast.FunctionDef) and n.name == name), None)


def calls_in(node, name):
    return sum(1 for n in ast.walk(node)
               if isinstance(n, ast.Call) and getattr(n.func, 'id', None) == name)


def plain(label):
    """A menu label as a person reads it: no accelerator, no ellipsis."""
    return (label.replace('&&', '\0').replace('&', '').replace('\0', '&')
                 .replace('...', '').replace('…', '').strip())


def offers(tree, name):
    """The labels the app offers `self.name` under.

    One call that carries both a string and `self.name` is what a menu entry is,
    in every shape the seven apps write one: `addAction('&Quick Start', self.f)`,
    `addAction(self.act('&Quick Start', self.f))` -- matched on the inner call --
    and `_act(menu, 'Quick Start', self.f)`. Asking for the label and the slot of
    the *same* call is what makes this a check on what the user is offered rather
    than on what the file happens to contain.
    """
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        args = list(node.args) + [kw.value for kw in node.keywords]
        if not any(isinstance(a, ast.Attribute) and a.attr == name for a in args):
            continue
        found += [plain(a.value) for a in args
                  if isinstance(a, ast.Constant) and isinstance(a.value, str)]
    return found


def guides(app):
    """The guide documents the app actually ships, by entry point."""
    found = {}
    for func, stem in ENTRIES.items():
        for suffix in ('.pdf', '.html'):
            if os.path.isfile(os.path.join(APPS_DIR, app, stem + suffix)):
                found[func] = stem + suffix
                break
    return found


def static(app):
    faults = []
    path = source(app)
    if not os.path.isfile(path):
        return [f'{app}: {os.path.relpath(path, REPO)} is missing']
    with open(path, encoding='utf-8') as fh:
        text = fh.read()

    block = kit_block(text)
    if block is None:
        faults.append(f'{app}: no guide viewer kit -- run tools/check-guide-viewer.py --write')
    elif block != KIT:
        faults.append(f'{app}: its copy of the guide viewer kit has drifted from '
                      f'tools/check-guide-viewer.py -- run --write')

    tree = ast.parse(body(text))
    for func, document in sorted(guides(app).items()):
        node = entry(tree, func)
        if node is None:
            faults.append(f'{app}: ships {document} but has no {func}() to open it from')
            continue
        if not calls_in(node, 'open_guide'):
            faults.append(f'{app}: {func}() does not go through open_guide() -- the '
                          f'guide opens in some window of its own, which is how six '
                          f'apps ended up with six different ones (JAN-740)')
        own = [n for n in ast.walk(node) if isinstance(n, ast.Call)
               and getattr(n.func, 'id', None) in ('QDialog', 'QMainWindow')]
        if own:
            faults.append(f'{app}: {func}() builds its own window -- the guide window '
                          f'is GuideWindow in the kit, and there is one of it')
    have = set(guides(app))
    for func in sorted(EXPECTED[app] - have):
        faults.append(f'{app}: ships no {ENTRIES[func]}.pdf or .html, so Help has '
                      f'nothing for {func}() to open (JAN-744)')

    # The two sides against each other (JAN-766). A document nothing offers and
    # an offer with no document are the same defect read from either end, and
    # either one reaches Jan as "the quick guide doesn't open".
    for func, label in sorted(LABELS.items()):
        shown = offers(tree, func)
        if func in EXPECTED[app] and not any(label in s for s in shown):
            why = (f'{func}() is not defined' if entry(tree, func) is None
                   else f'{func}() is defined and nothing offers it'
                   if not shown else f'{func}() is offered as {shown} instead')
            faults.append(f'{app}: nothing in Help is labelled {label!r} -- {why}. '
                          f'A guide the menu does not name is a guide nobody opens '
                          f'(JAN-766)')
        if shown and func not in have:
            faults.append(f'{app}: Help offers {label!r} but the app ships no '
                          f'{ENTRIES[func]}.pdf or .html, so pressing it falls through '
                          f'to the published copy in a browser (JAN-766)')

    # No app is exempt as this is written, so this says nothing today. It is the
    # exemption mechanism keeping itself visible: anyone who narrows EXPECTED for
    # an app gets a line saying so on every run, with the card to argue it in,
    # rather than a quietly shorter expectation nobody reads.
    if set(ENTRIES) - EXPECTED[app]:
        missing = ', '.join(sorted(ENTRIES[f] for f in set(ENTRIES) - EXPECTED[app]))
        faults.append(f'note: {app} is not expected to ship a {missing} -- it is '
                      f'exempted by name in EXPECTED, not by absence, so this is a '
                      f'decision somebody made and not a gap that went unnoticed')
    return faults


#: The probe for --live, run in a subprocess because a QApplication is a
#: once-per-process thing and seven apps are seven of them.
#:
#: Offscreen is right here: every assertion is about what the window is made of
#: and what its buttons do when triggered, not about what a compositor draws.
#: Full screen is the one that could reasonably be doubted offscreen, so it is
#: asserted through isFullScreen() -- the window state Qt tracks -- rather than
#: by measuring the screen.
PROBE = r'''
import importlib.util, json, os, sys, tempfile
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
app_py, guide, title, remedy = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
work = tempfile.mkdtemp(prefix='check-guide-')
# Its own settings root, so the geometry case measures this run and not whatever
# size Jan last left his own guide window at.
os.environ['XDG_CONFIG_HOME'] = os.path.join(work, 'config')
os.environ['XDG_STATE_HOME'] = os.path.join(work, 'state')

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtGui import QPageRanges
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QWidget
from PySide6.QtPrintSupport import QPrinter

# Nothing here may open a modal box: a fallback that popped a warning would
# otherwise hang the check instead of failing it.
said = []
for _n in ('information', 'warning', 'critical', 'question', 'about'):
    setattr(QMessageBox, _n, staticmethod(lambda *a, _n=_n, **k: said.append(_n) or 0))

app = QApplication(['check-guide-viewer'])
spec = importlib.util.spec_from_file_location('appmod', app_py)
mod = importlib.util.module_from_spec(spec); sys.modules['appmod'] = mod
spec.loader.exec_module(mod)

faults = []


def check(ok, why):
    if not ok:
        faults.append(why)


def until(signal, seconds):
    """Run the event loop until `signal` fires, or give up after `seconds`."""
    seen = []
    loop = QEventLoop()
    signal.connect(lambda *a: seen.append(a) or loop.quit())
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()
    return seen


host = QWidget()
opened = mod.open_guide(host, guide, title)
check(opened, f'open_guide() returned {opened!r} for {os.path.basename(guide)} '
              f'-- it fell back to the desktop instead of opening in the app')
def report():
    print(json.dumps({'faults': faults, 'keys': sorted(
        (a.text(), sorted(k.toString() for k in a.shortcuts()))
        for a in win.guide_bar.actions() if a.text())}))


if not opened:
    print(json.dumps({'faults': faults, 'keys': []})); sys.exit(0)
win = host._guide_wins[guide]

# 1. The chrome Jan asked for, by name, on the bar itself and not only as a key.
labels = [a.text() for a in win.guide_bar.actions() if a.text()]
for want in ('Close', 'Print…', 'Full Screen', 'Fit Width'):
    check(want in labels, f'no {want!r} on the guide toolbar -- found {labels}')
keys = {a.text(): [k.toString() for k in a.shortcuts()] for a in win.guide_bar.actions()}
check('Esc' in keys.get('Close', []), f'Close has no Esc key: {keys.get("Close")}')
check('Ctrl+P' in keys.get('Print…', []), f'Print has no Ctrl+P: {keys.get("Print…")}')
check('F11' in keys.get('Full Screen', []), f'Full Screen has no F11: {keys.get("Full Screen")}')

# 2. Full screen goes both ways. A guide that fills the screen and cannot be got
#    out of would be a worse defect than the one this replaced.
win.show()
win.guide_full.trigger()
check(win.isFullScreen(), 'Full Screen did not make the window full screen')
check(win.guide_full.isChecked(), 'Full Screen is on but its button does not say so')
win.guide_full.trigger()
check(not win.isFullScreen(), 'Full Screen would not go back -- the guide is stuck')

# 3. Zoom moves, and says what it moved to.
before = win.guide_readout.text()
win.guide_step_zoom(1)
check(win.guide_readout.text() != before,
      f'zooming in changed nothing: still {before}')
win.guide_fit_width()
check(win.guide_readout.text() in ('Fit', '100%'),
      f'Fit Width left the readout at {win.guide_readout.text()!r}')

# 4. Print reaches a printer. Printed to a PDF so the check needs no paper, and
#    the file has to have something in it: Chromium's print is asynchronous and
#    an empty file is exactly what a dropped callback leaves behind.
#
#    Two pages, asked for by range. These guides run to 127 pages and the range
#    is the thing that keeps "print off page 5" from printing all of them, so
#    asking for a range is both the fast way to check and a case worth checking.
out = os.path.join(work, 'printed.pdf')
printer = QPrinter(QPrinter.HighResolution)
printer.setOutputFormat(QPrinter.PdfFormat)
printer.setOutputFileName(out)
ranges = QPageRanges(); ranges.addRange(1, 2)
printer.setPageRanges(ranges)
if win.guide_kind == 'web':
    # The page has to be there before Chromium can print it. Asked for here so
    # that the kit's own wait-for-the-page is not what is being measured.
    check(bool(until(win.guide_widget.loadFinished, 60)),
          'the web view never finished loading the guide')
check(win.guide_print_to(printer) is not False, 'guide_print_to() refused the printer')
if win.guide_kind == 'web':
    done = until(win.guide_widget.printFinished, 120)
    check(bool(done) and done[0][0], f'the web view never finished printing: {done}')
check(os.path.isfile(out) and os.path.getsize(out) > 1000,
      f'printing produced {os.path.getsize(out) if os.path.isfile(out) else "no file"} bytes')
if win.guide_kind == 'pdf' and os.path.isfile(out):
    from PySide6.QtPdf import QPdfDocument
    printed = QPdfDocument()
    printed.load(out)
    check(printed.pageCount() == 2,
          f'asked for pages 1-2 and got {printed.pageCount()} page(s) -- the print '
          f'range is ignored, so "print off page 5" prints the whole guide')

# 6. The guide the app opens lists the app's keys -- the last line of Jan's page,
#    "add keyboard shortcuts in all help bits". Measured on the document itself
#    and not on the HTML it was printed from, because the apps open the PDF when
#    they have one, and a stale PDF beside a fresh page is exactly how a section
#    gets written and never seen. Two phrases, not one: "Keyboard shortcuts"
#    alone is in the table of contents whether the chapter is there or not.
#
#    Matched with the spaces taken out of both sides, because the spaces in
#    extracted PDF text are not the document's. QtWebEngine writes each run as
#    a TJ array of positioned glyphs, and pdfium turns a position adjustment it
#    thinks is wide enough back into a space -- so a row that lands on a
#    near-empty page comes out "Fit t h e p a g e t o t h e win d o w" while
#    the same row mid-page comes out clean. Measured on WEBcreator's
#    manual.pdf, where those keys spill onto page 127 and render perfectly
#    (JAN-760). Dropping the spaces keeps the glyphs and their order, which is
#    what the check is actually asking about.
WANT = ('Keyboard shortcuts', 'Fit the page to the window')
def squash(text):
    return ''.join(text.split())
if win.guide_kind == 'pdf':
    pages = []
    for page in range(win.guide_doc.pageCount()):
        pages.append(win.guide_doc.getAllText(page).text())
        if all(squash(w) in squash(' '.join(pages)) for w in WANT):
            break
    body = ' '.join(pages)
else:
    with open(guide, encoding='utf-8', errors='replace') as fh:
        body = fh.read()
body = squash(body)
for want in WANT:
    check(squash(want) in body, f'the guide this app opens does not say {want!r} -- its '
                                f'keyboard shortcut section is missing or stale. {remedy}')

# 5. The size survives being closed and opened again.
win.resize(640, 480)
win.close()
check(not win.isVisible(), 'Close did not close the guide window')
again = mod.open_guide(host, guide, title)
check(again, 'the guide would not open a second time')
if again:
    second = host._guide_wins[guide]
    check(second is not win, 'the second open handed back the closed window')
    size = (second.size().width(), second.size().height())
    check(size == (640, 480), f'the guide came back at {size}, not the 640x480 it was left at')
    second.close()

check(not said, f'a message box was raised during the probe: {said}')
report()
'''


def live(app):
    """Open every guide the app ships and work its toolbar."""
    faults = []
    for func, document in sorted(guides(app).items()):
        path = os.path.join(APPS_DIR, app, document)
        title = f'{app} — {func}'
        remedy = REMEDY.get(app, REMEDY[None])
        try:
            proc = subprocess.run([sys.executable, '-c', PROBE, source(app), path,
                                   title, remedy],
                                  capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            faults.append(f'{app}: the --live probe did not finish for {document} '
                          f'within 300s -- a guide window that takes five minutes to '
                          f'print is a guide window that does not print')
            continue
        tail = (proc.stdout or '').strip().splitlines()
        try:
            said = json.loads(tail[-1]) if tail else None
        except ValueError:
            said = None
        if not isinstance(said, dict):
            faults.append(f'{app}: the --live probe did not finish for {document} '
                          f'(exit {proc.returncode})')
            for line in (proc.stderr or '').strip().splitlines()[-12:]:
                faults.append(f'  {line}')
            continue
        for fault in said['faults']:
            faults.append(f'{app} ({document}): {fault}')
        faults += viewer_keys(app, document, said['keys'])
    return faults


def viewer_keys(app, document, keys):
    """The keys the guides *say* the guide window has, against the ones it has.

    guide_shortcuts.VIEWER is typed out rather than read off the window -- the
    window does not exist while a guide is being built -- so this is what stops
    the two from drifting. A guide that lists a key the window does not answer to
    is worse than a guide that lists none.
    """
    sys.path.insert(0, os.path.join(REPO, 'tools'))
    import guide_shortcuts
    listed = {k for _, ks in guide_shortcuts.VIEWER[1] for k in ks}
    real = {k for _, ks in keys for k in ks}
    missing = sorted(listed - real)
    if missing:
        return [f'{app} ({document}): the guides list {missing} for the guide window '
                f'and it does not answer to them -- guide_shortcuts.VIEWER has drifted '
                f'from the kit']
    return []


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--write', action='store_true',
                    help='stamp KIT into every app (after the VERSION line)')
    ap.add_argument('--live', action='store_true',
                    help='also open every guide and work its toolbar (needs PySide6)')
    args = ap.parse_args()

    if args.write:
        return write()

    faults, notes = [], []
    for app in APPS:
        for fault in static(app):
            (notes if fault.startswith('note:') else faults).append(fault)

    if args.live:
        try:
            import PySide6                                        # noqa: F401
        except ImportError:
            notes.append('note: PySide6 is not installed here, so --live was skipped')
        else:
            for app in APPS:
                faults += live(app)

    for note in notes:
        print(note)
    if faults:
        print(f'{len(faults)} fault(s):', file=sys.stderr)
        for fault in faults:
            print(f'  {fault}' if not fault.startswith('  ') else fault, file=sys.stderr)
        print('\nThere is one guide window in this suite and it is GuideWindow in the'
              '\nkit above: Close, Print, Full Screen and zoom, in every app, looking'
              '\nthe same in each. Open guides with open_guide(self, PATH, TITLE) and'
              '\nchange the window in tools/check-guide-viewer.py, then run --write.',
              file=sys.stderr)
        return 1
    shipped = sum(len(guides(app)) for app in APPS)
    print(f'guide viewer: OK — {len(APPS)} apps share one guide window, and the '
          f'{shipped} guides they ship all open in it')
    return 0


def write():
    """Stamp KIT into every app, after its VERSION line or over the old copy."""
    for app in APPS:
        path = source(app)
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        new = f'{BEGIN}\n{KIT}{END}\n'
        if BEGIN in text and END in text:
            head, rest = text.split(BEGIN, 1)
            tail = rest.split(END, 1)[1].lstrip('\n')
            out = head + new + '\n' + tail
        else:
            lines = text.splitlines(keepends=True)
            at = next((i for i, ln in enumerate(lines) if ln.startswith('VERSION')), None)
            if at is None:
                print(f'{app}: no VERSION line to stamp the kit after', file=sys.stderr)
                return 1
            out = ''.join(lines[:at + 1]) + '\n\n' + new + ''.join(lines[at + 1:])
        if out != text:
            with open(path, 'w', encoding='utf-8') as fh:
                fh.write(out)
            print(f'{app}: guide viewer kit written')
        else:
            print(f'{app}: guide viewer kit already current')
    return 0


if __name__ == '__main__':
    sys.exit(main())
