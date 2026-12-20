#!/usr/bin/env python3
"""Does the font list still size itself without measuring 711 typefaces?

    tools/check-font-combo.py            # both halves
    tools/check-font-combo.py --source   # the four copies agree, without Qt
    tools/check-font-combo.py --live     # build each combo and read its rows
    tools/check-font-combo.py --census   # what each family would cost, and why

What this is the guard for
--------------------------
`GroupedFontCombo` builds ~716 rows and gives every family row a preview `QFont`
of its own. A row with a font of its own is sized by measuring *that* font, and
Qt will not do it from a cache that survives: measured on this machine over 711
families, cold,

    QFont(family) + setPointSize, all               0.9 ms
    QFontMetrics(f).height(), all                  667   ms
    QFontMetrics(f).horizontalAdvance(name), all  3038   ms

so shaping each family name in a face of its own is the bill, and it was being
paid at startup in every app that carries one of these in its main window.
Measured on JAN-885: of WEBcreator's 3336ms to build and show its window, 2236ms
was this one constructor. PAINTcanvas and DRAWmaster paid the same; PAGEcreator
(no font combo in the window), MOVIEeditor (its copy is in a dialog) and
DIGITALartist (its copy sets no per-item font) did not.

**Nothing read the number it was buying.** A combo's drop-down is as wide as the
combo, not as wide as its widest row: hinting every row at 40px, and again at
900px, both leave WEBcreator's popup at 255px -- the same 255px it has with no
hint at all. The widths were measured and discarded.

**And the heights it bought were empty.** Row heights ranged 12px to 61px
(median 20) because a line height belongs to the face, not to the glyphs. The
tall rows are the non-Latin Noto faces -- Khitan Small Script 61px, Tibetan 42,
Duployan 45 -- which cannot draw the Latin family name they preview at all, so
Qt draws it in a fallback at ~18px inside a 61px row. Over all 711 families,
**not one draws ink taller than the 20px a uniform row leaves** (`--census`
re-measures that). Qt's own `QFontComboBox` sizes from the view's font for the
same reason.

So JAN-885 gave every row one size, taken from the UI face at the preview point
size, and turned `setUniformItemSizes` on so the view asks for it once.

Why the check is written this way
---------------------------------
**It does not assert a time.** This repository runs on Jan's own desktop, where
a 2.7s test case has been measured at 312s under swap, so a guard with a
millisecond threshold in it reports the box and not the code. The invariant that
*makes* it fast is countable instead: every row carries the same size hint, and
that hint is the one the UI face predicts. A constructor that goes back to
measuring per family cannot satisfy that, whatever the machine is doing.

**It checks all four copies are still one widget.** `webcreator`, `draw`,
`paint` and `movie` carry the block byte-identically and JAN-874 and JAN-885
both had to patch four files; a fix that reaches three of them is the failure
this half exists to catch. DIGITALartist's copy is deliberately different -- it
sets no per-item font, so it never had the fault -- and is required to stay out.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS_DIR = os.path.join(REPO, 'apps')

#: The apps carrying the shared widget, which must stay byte-identical.
SHARED = ['webcreator', 'draw', 'paint', 'movie']
#: The one that carries a copy of its own, and is expected not to match.
APART = 'digitalartist'

START = '# ===================================================================== font grouping'
END = '# ====================================================================='
#: The preview point size `_build` gives every family row.
PREVIEW_PT = 11


def path(key):
    return os.path.join(APPS_DIR, key, key + '.py')


def block(key):
    """The font-grouping section of one app's source, headers included."""
    with open(path(key), encoding='utf-8') as fh:
        src = fh.read()
    i = src.index(START)
    return src[i:src.index(END, i + len(START))]


# ---------------------------------------------------------------- source pass

def source():
    rc = 0
    digests = {k: hashlib.sha256(block(k).encode()).hexdigest() for k in SHARED}
    if len(set(digests.values())) == 1:
        print(f'the four copies agree  ({next(iter(digests.values()))[:16]})')
    else:
        rc = 1
        print('the shared font widget has drifted between apps:', file=sys.stderr)
        for k, d in digests.items():
            print(f'  {k:<14} {d[:16]}', file=sys.stderr)

    apart = hashlib.sha256(block(APART).encode()).hexdigest()
    if apart in digests.values():
        rc = 1
        print(f'{APART} now carries the shared block; it is meant to keep its own '
              f'simpler copy with no per-item font', file=sys.stderr)

    for key in SHARED:
        text = block(key)
        for want in ('def _size_rows_uniformly(self, rows):',
                     'self._size_rows_uniformly(rows)',
                     'view.setUniformItemSizes(True)'):
            if want not in text:
                rc = 1
                print(f'{key}: {want!r} is gone -- the list is measuring per '
                      f'family again (JAN-885)', file=sys.stderr)
    return rc


# ------------------------------------------------------------------ live pass

def live(keys):
    """Build each app's combo in its own process and read the rows back."""
    rc = 0
    for key in keys:
        out = subprocess.run(
            [sys.executable, os.path.abspath(__file__), '--one', key],
            capture_output=True, text=True,
            env={**os.environ, 'QT_QPA_PLATFORM':
                 os.environ.get('QT_QPA_PLATFORM', 'offscreen')})
        sys.stdout.write(out.stdout)
        if out.returncode:
            rc = 1
            sys.stderr.write(out.stderr[-2000:])
    return rc


def one(key):
    """In a fresh process: does this app's combo size every row the same, and is
    that size the one the UI face predicts?"""
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QFont, QFontMetrics

    src = path(key)
    sys.argv = [src, '--no-startup']
    app = QApplication([src])
    spec = importlib.util.spec_from_file_location('m', src)
    mod = importlib.util.module_from_spec(spec)
    sys.modules['m'] = mod
    spec.loader.exec_module(mod)

    combo = mod.GroupedFontCombo()
    model, view = combo.model(), combo.view()
    rc = 0

    if not view.uniformItemSizes():
        rc = 1
        print(f'{key}: the view is not on uniformItemSizes, so it will measure '
              f'rows one by one', file=sys.stderr)

    hints = {(model.item(i).sizeHint().width(), model.item(i).sizeHint().height())
             for i in range(combo.count())}
    if len(hints) != 1:
        rc = 1
        print(f'{key}: {len(hints)} distinct row size hints, expected 1 -- rows '
              f'are being sized from their own typeface again (JAN-885)',
              file=sys.stderr)
        return rc
    width, height = next(iter(hints))

    ui = QFont()
    ui.setPointSize(PREVIEW_PT)
    fm = QFontMetrics(ui)
    if height < fm.height():
        rc = 1
        print(f'{key}: a {height}px row is shorter than the {fm.height()}px the '
              f'UI face needs, so previews will be cut', file=sys.stderr)

    # The heights the view really lays out, which is the thing a reader sees.
    drawn = {view.visualRect(model.index(i, 0)).height()
             for i in range(combo.count())}
    drawn.discard(0)
    if len(drawn) != 1:
        rc = 1
        print(f'{key}: the view laid out {len(drawn)} different row heights '
              f'{sorted(drawn)} from one hint', file=sys.stderr)

    if not rc:
        print(f'{key}: {combo.count()} rows, one hint {width}x{height}, '
              f'uniform rows {sorted(drawn)[0]}px')
    return rc


# ---------------------------------------------------------------- census pass

def census():
    """Re-measure the claim the fix rests on: no family draws ink taller than a
    uniform row leaves. Reports the cost of each pass as well, for the record."""
    import time
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QFont, QFontDatabase, QFontMetrics

    QApplication([])
    fams = [f for f in QFontDatabase.families() if not f.startswith('.')]
    ui = QFont()
    ui.setPointSize(PREVIEW_PT)
    room = QFontMetrics(ui).height()
    print(f'{len(fams)} families, UI face {ui.family()!r} at {PREVIEW_PT}pt, '
          f'uniform text box {room}px')

    def cost(label, fn):
        s = time.perf_counter()
        fn()
        print(f'  {label:<46}{(time.perf_counter() - s) * 1000:8.1f} ms')

    fonts = [QFont(f, PREVIEW_PT) for f in fams]
    cost('QFontMetrics(f).height(), all', lambda: [QFontMetrics(f).height() for f in fonts])
    cost('QFontMetrics(f).horizontalAdvance(name), all',
         lambda: [QFontMetrics(f).horizontalAdvance(n) for f, n in zip(fonts, fams)])

    over = [(QFontMetrics(f).tightBoundingRect(n).height(), n)
            for f, n in zip(fonts, fams)]
    over = sorted((h, n) for h, n in over if h > room)
    if over:
        print(f'{len(over)} families draw ink taller than {room}px:', file=sys.stderr)
        for h, n in over:
            print(f'  ink {h:>4}  {n}', file=sys.stderr)
        return 1
    print(f'no family draws ink taller than {room}px, so a uniform row cuts nothing')
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--source', action='store_true',
                    help='the four copies agree, and still size uniformly')
    ap.add_argument('--live', action='store_true',
                    help='build each combo and read its rows back')
    ap.add_argument('--census', action='store_true',
                    help='re-measure the ink and the cost behind the fix')
    ap.add_argument('--app', help='limit the live pass to one app')
    ap.add_argument('--one', help=argparse.SUPPRESS)   # the subprocess half of --live
    args = ap.parse_args()

    if args.one:
        return one(args.one)
    if args.census:
        return census()

    rc = 0
    if args.live or not args.source:
        rc |= live([args.app] if args.app else SHARED)
    if args.source or not args.live:
        rc |= source()
    return rc


if __name__ == '__main__':
    sys.exit(main())
