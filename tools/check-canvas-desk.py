#!/usr/bin/env python3
"""Is the desk a picture stands on the same dark grey in both schemes?

Jan's handwritten review of 18 December 2026, of MOVIEeditor and then — asked
what "same as above" meant and answering "Everything" — of PAINTcanvas:

    "make the canvas dark grey in both light/dark modes"

Every other desk in the suite follows the desktop. `flat_desk_colour` works it
out from the window, stepping away from the paper, and that is right for a page:
a page is a document held by chrome, and the chrome is the desktop's business
(JAN-206). It is not right for a picture. The desk is the surround a colour is
judged against, so a desk the desktop moves from #000000 to #e5e5e5 shows the
same photograph two different ways, and which one Jan is looking at depends on
what time of day his scheme switched.

    tools/check-canvas-desk.py          # non-zero if a canvas desk follows the scheme again

Two jobs, for the two ways this can be lost.

**The wiring has to be there, and the old wiring has to be gone.** The static
pass reads the app's source and requires the named constant and both wrappers —
and then requires that no `flat_desk` or `flat_desk_colour` call is left in the
app's own code. The flat ratchet in `check-flat.py` cannot say that second half:
it counts `canvas_desk` and `flat_desk` in the same bucket, deliberately, so a
revert from one to the other keeps the count where it was and passes. This is the
check that notices.

**And the grey has to reach the glass.** The runtime pass builds the real window
offscreen, wears a light palette and then a dark one, and reads the desk back
three ways each time: the colour the self-painting surfaces use, the sheet on the
stage whose viewport Qt draws, and the pixels that actually came out of that
viewport. A constant nothing paints with would pass the static pass on its own.

MOVIEeditor is the other app Jan asked this of, and JAN-747 landed it: both
entries in `DESKS` now carry a grey and both are held up. A third app that wants
this is added with its constant, a `STAGES` entry saying where its desk shows,
and nothing else — or with `None`, which this check reads as "not yet", names in
its output and does not fail on, so the list can name the whole of what Jan asked
for rather than only the part that is done.
"""
from __future__ import annotations

import os
import re
import sys
import tempfile

# Before Qt: the window this builds restores a remembered layout, and it must
# read a throwaway settings file rather than Jan's own.
_HOME = tempfile.mkdtemp(prefix='check-canvas-desk-')
os.environ['HOME'] = _HOME
os.environ['XDG_CONFIG_HOME'] = os.path.join(_HOME, '.config')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['JUSTA_THEME'] = 'auto'

import importlib.util  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS_DIR = os.path.join(REPO, 'apps')

#: Which apps hold their desk still, and the grey each one holds it at. `None`
#: means the app is expected to want this and has not had it yet; it is reported
#: and not failed on, so this file names the whole of what Jan asked for rather
#: than only the part that is done.
DESKS = {
    'paint': '#303030',
    'movie': '#303030',       # JAN-747
}

#: The app's own code is everything outside the stamped kit blocks. `flat_desk`
#: is defined inside the flat chrome kit and calls `flat_desk_colour` there, so a
#: search for leftover calls has to skip it or it finds the kit every time.
KIT_MARKS = ('# --- flat chrome kit', '# --- end flat chrome kit')
#: The glass kit (JAN-1138) is stamped the same way, and its `glass_tints` names
#: `flat_desk_colour` as the tint of the *chrome* desk under glass. It never
#: reaches a canvas desk: the picture desks here stay solid and #303030 with
#: glass on, which the live glass check in check-flat.py measures.
GLASS_MARKS = ('# --- glass kit', '# --- end glass kit')

#: Desks that still follow the desktop on purpose, per app, with the reason.
#:
#: The static pass's rule is "no scheme-following desk left in the app's own
#: code", and on PAINTcanvas that is the whole truth: every desk it has holds a
#: picture. MOVIEeditor is not that app. Its *canvas* is the film surround, and
#: that is what Jan asked to hold still -- but it also paints a desk behind the
#: empty timeline, and that one is chrome in the ordinary way: it is judged
#: against the track rows beside it rather than against a frame of footage, its
#: floor is the ordinary dL* 2.0 and not the page edge's 8.0, and JAN-217
#: measured what happens if it is given the page-edge treatment instead -- it
#: comes out *above* the rows and the empty timeline becomes the most prominent
#: thing in the panel.
#:
#: So the exception is named, with the line it is allowed on, rather than the
#: rule being softened to "mostly". Matched as a substring of the stripped
#: source line, so moving the call is fine and changing what it does is not.
KEEPS = {
    'movie': (
        ('desk = flat_desk_colour(self)',
         'the empty timeline below the last track: chrome read against the track '
         'rows, not a film (JAN-217, argued at the call site)'),
    ),
}


def source(app):
    return os.path.join(APPS_DIR, app, f'{app}.py')


def own_code(text):
    """`text` with the flat chrome kit cut out, as a list of (lineno, line)."""
    out, inside = [], False
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith((KIT_MARKS[0], GLASS_MARKS[0])):
            inside = True
        elif line.startswith((KIT_MARKS[1], GLASS_MARKS[1])):
            inside = False
            continue
        if not inside:
            out.append((n, line))
    return out


#: A symbol named in prose rather than called, in this repo's one convention for
#: it: `flat_desk` in backticks. A real call can never be preceded by a backtick,
#: so cutting these spans out of a line before scanning it is exact rather than a
#: heuristic -- and it matters, because the note explaining *why* a desk stopped
#: using `flat_desk` has to be able to write the name down.
BACKTICKED = re.compile(r'`[^`]*`')


def code_on(line):
    """`line` with its `#` comment and its backticked prose cut out."""
    if line.lstrip().startswith('#'):
        return ''
    return BACKTICKED.sub('', line.split('#', 1)[0])


def calls(text, fn):
    """Every (lineno, line) in the app's own code that really calls `fn`."""
    return [(n, line) for n, line in own_code(text) if fn in code_on(line)]


def static(app, grey):
    """What the source has to say. Returns a list of faults."""
    with open(source(app), encoding='utf-8') as fh:
        text = fh.read()
    bad = []
    if f"CANVAS_DESK = '{grey}'" not in text:
        bad.append(f'{app}: no `CANVAS_DESK = {grey!r}` — the one place the tone is written')
    for fn in ('def canvas_desk(', 'def canvas_desk_colour('):
        if fn not in text:
            bad.append(f'{app}: no `{fn.split("(")[0][4:]}` — '
                       'the scroll area and the self-painting surfaces need one each')
    keeps = KEEPS.get(app, ())
    for fn in ('flat_desk(', 'flat_desk_colour('):
        for n, line in calls(text, fn):
            if any(k in line.strip() for k, _why in keeps):
                continue              # named in KEEPS, with the reason
            bad.append(f'{app}:{n}: a desk went back to `{fn[:-1]}`, which follows the '
                       f'scheme — {line.strip()[:70]}')
    # An exception nothing uses is an exception nobody noticed going stale.
    for k, why in keeps:
        if not any(k in code_on(line) for _n, line in own_code(text)):
            bad.append(f'{app}: KEEPS names `{k}` ({why}) and the app no longer calls it — '
                       'drop the exception rather than leaving it standing')
    return bad


def _everywhere(x, y, w, h):
    return True


def _paint_stage(mod, win, qapp):
    """PAINTcanvas: one picture scrolled on one scroll area."""
    # Zoom the picture down so there is desk left to look at: at 100% the canvas
    # can cover the whole viewport and the grey would be a deduction rather than
    # a measurement.
    win.canvas.set_zoom(0.08)
    qapp.processEvents()
    img = win.scroll.viewport().grab().toImage()
    return win.scroll, img, _everywhere, 3, 'viewport'


def _movie_stage(mod, win, qapp):
    """MOVIEeditor: a letterbox -- the film fills the middle, the desk is the ring.

    No zoom to reach for and nothing to clear off it: the film is a child widget
    laid out inside `LETTERBOX_M` of margin, so the desk is that ring and is that
    ring whatever is playing. Counting the whole grab would be counting the
    footage, which is the document and is meant to be black.
    """
    m = mod.LETTERBOX_M
    img = win.preview_desk.grab().toImage()
    return (win.preview_desk, img,
            lambda x, y, w, h: x < m or y < m or x >= w - m or y >= h - m,
            1, 'margin ring')


#: How to read the desk off each app's built window.
#:
#: Not one widget twice: the *stage* is what carries the tone in its sheet, and
#: the pixels have to be read somewhere the document is not sitting. The two apps
#: hold a picture in genuinely different furniture -- a scroll area and a
#: letterbox -- so each says where its own desk is rather than the check
#: assuming PAINTcanvas's shape and MOVIEeditor having to grow a scroll area it
#: has no use for.
STAGES = {
    'paint': _paint_stage,
    'movie': _movie_stage,
}


def runtime(app, grey):
    """What the built window actually paints. Returns a list of faults."""
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication

    qapp = QApplication.instance() or QApplication([])
    spec = importlib.util.spec_from_file_location(f'{app}mod', source(app))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f'{app}mod'] = mod
    spec.loader.exec_module(mod)

    # The two ends of Jan's own desktop, as JAN-206 measures them: his Light
    # override, and catppuccin mocha. A desk that holds still across these two
    # holds still across anything between them.
    schemes = (('light', '#f2f2f2', '#1b1b1b'), ('dark', '#0d0d0d', '#e6e6e6'))

    def wear(window, text):
        """Put the scheme on, and run the restyle a scheme change runs.

        The palette alone is not enough here. Under the offscreen platform a
        scroll area that is a child of a QMainWindow is not delivered the
        PaletteChange that `flat_restyle` listens for — measured; a *top-level*
        one is — so a sheet stamped at build time would simply stay put and this
        check would pass a desk that does follow the scheme by never giving it
        the chance to move. Calling each widget's own `_flat_restyle` is the path
        a real scheme change takes, so the question asked is the right one: with
        the restyle actually run, does the tone move?
        """
        pal = QPalette()
        for grp in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
            pal.setColor(grp, QPalette.Window, QColor(window))
            pal.setColor(grp, QPalette.WindowText, QColor(text))
            pal.setColor(grp, QPalette.Base, QColor(window))
            pal.setColor(grp, QPalette.Text, QColor(text))
        qapp.setPalette(pal)
        mod.theme_repolish()
        for w in qapp.allWidgets():
            restyle = getattr(w, '_flat_restyle', None)
            if restyle is not None:
                try:
                    restyle()
                except RuntimeError:
                    pass                    # deleted underneath us mid-walk
        qapp.sendPostedEvents()
        qapp.processEvents()

    wear(schemes[0][1], schemes[0][2])
    win = mod.Main()
    win.resize(1180, 820)
    win.show()
    qapp.processEvents()

    bad, seen = [], {}
    for name, window, text in schemes:
        wear(window, text)
        stage, img, keep, step, where = STAGES[app](mod, win, qapp)

        colour = mod.canvas_desk_colour().name()
        sheet = stage.styleSheet()
        # The commonest colour where the desk shows rather than one sampled
        # pixel: a scrollbar, the chequerboard or the picture itself can sit
        # under any point picked in advance.
        tally = {}
        for y in range(0, img.height(), step):
            for x in range(0, img.width(), step):
                if keep(x, y, img.width(), img.height()):
                    c = QColor(img.pixel(x, y)).name()
                    tally[c] = tally.get(c, 0) + 1
        top = max(tally, key=tally.get) if tally else None
        seen[name] = (colour, top)

        print(f'  {app} {name:5} window={window}  canvas_desk_colour()={colour}  '
              f'{where} mostly {top} ({tally.get(top, 0)}/{sum(tally.values())})')
        if colour != grey:
            bad.append(f'{app} ({name}): canvas_desk_colour() is {colour}, not {grey}')
        if f'background:{grey}' not in sheet:
            bad.append(f'{app} ({name}): the stage sheet does not paint {grey} — {sheet.strip()[:70]}')
        if top != grey:
            bad.append(f'{app} ({name}): the {where} came out mostly {top}, not {grey}')

    if seen['light'] != seen['dark']:
        bad.append(f'{app}: the desk moved when the scheme did — {seen["light"]} then '
                   f'{seen["dark"]} — which is the whole of what Jan asked not to happen')
    win.close()
    return bad


def main():
    faults, held, waiting = [], [], []
    for app, grey in DESKS.items():
        if grey is None:
            waiting.append(app)
            continue
        faults += static(app, grey)
        faults += runtime(app, grey)
        held.append(f'{app} at {grey}')

    for app in waiting:
        print(f'note: {app} has not had this yet — that is JAN-747, and it is named in '
              'DESKS rather than left out, so the day it lands this check holds it up')

    if faults:
        print(f'\n{len(faults)} fault(s):')
        for f in faults:
            print('  ' + f)
        print('\nA picture is judged against the desk it sits on, so that desk is the\n'
              'one surface in the suite that does not follow the desktop (JAN-757).\n'
              'The tone is argued at CANVAS_DESK in the app and excused by name in\n'
              "check-theme.py's ALLOWED; change it there and nowhere else.")
        return 1
    print(f'\ncanvas desk: OK — {", ".join(held)}, in both schemes, and the scheme '
          'does not move it')
    return 0


if __name__ == '__main__':
    sys.exit(main())
