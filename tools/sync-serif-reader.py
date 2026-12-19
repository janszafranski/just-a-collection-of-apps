#!/usr/bin/env python3
"""Vendor the Serif-for-Linux reader into assets/serif-reader/.

PAGEdesigner and WEBcreator read real PagePlus (.ppp) and WebPlus (.wpp)
publications through the `serif` package from Jan's serif-linux checkout. That
checkout lives on one disk, has no git remote, and is not something a fresh
machine or a Windows .exe has — so without it the 698 PagePlus templates that
ship in assets/pageplus-templates are a catalogue of files nothing can open.

So the reader travels with the apps, the same way the typefaces and the
templates now do: `assets/serif-reader/serif/` is a copy of exactly the modules
the two apps' import graph needs, the installers put it beside the app, and
build-windows-exe.ps1 bundles it into the .exe.

This script is how that copy is made, rather than it being hand-copied:

    tools/sync-serif-reader.py            # refresh from the serif-linux checkout
    tools/sync-serif-reader.py --check    # is the vendored copy current?

--check is what notices drift. It exits non-zero when the checkout holds a
different reader from the vendored one, and says which modules differ; it exits
0 and says so when there is no checkout to compare against, because that is the
normal case on CI and on any machine that is not Jan's.

The module list is NOT hard-coded. It is the import closure of ROOTS -- the
modules the apps import by name -- walked through the package's own imports, so
a reader that grows a new internal dependency gets it vendored on the next sync
instead of failing at run time with an ImportError the way `appnames` did when
this was first assembled by hand. EXCLUDE is the one hand-maintained part of
that, and says why for each entry.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import os
import shutil
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(REPO, 'assets', 'serif-reader', 'serif')

#: What the apps import by name (pagecreator.py / webcreator.py: wpp_reader,
#: wpp_theme_assets; movie.py: mvp_reader). `themeassets` and `metafile` are
#: the pair that make a linked theme background *draw* rather than count as a
#: gap: themeassets finds the file a document only names, metafile turns a
#: .smf into SVG. `movieplus` reads the timeline out of a MoviePlus .mvp so
#: MOVIEeditor can open Jan's thirty projects (JAN-194); it imports nothing of
#: the other five, so vendoring it costs one file. `photoplus` reads a
#: PhotoPlus .spp so PAINTcanvas can open one instead of showing a blank page
#: (JAN-271); it brings `ole2` and `oleps` with it, which `identify` wants
#: anyway now that it looks inside the OLE2 tier, and -- since JAN-786 taught it
#: the X3-or-later container -- `jpegxr` too, because every pixel in such a
#: document is JPEG XR and a shipped PAINTcanvas with no `jpegxr` would decline
#: all 41 of the X8-era .spp files on this machine.
ROOTS = ('pageplus', 'webplus', 'serifxml', 'themeassets', 'metafile', 'movieplus',
         'photoplus')

#: Modules the closure reaches but that are deliberately NOT vendored, and the
#: reason each one is not. This is the only hand-maintained part of the module
#: list and it is a short list on purpose -- every entry is a promise that no
#: shipped code path imports it, and `--check` will not catch a broken promise.
#:
#: `previewcheck` is how the readers are *measured*, not how they are used:
#: `photoplus.check()` scores the reader's own composite against Serif's
#: thumbnail, and that is a development question asked by `bin/photoeditor
#: --inspect` and by the serif-linux test suite. It is imported inside that one
#: function and nowhere else, and vendoring it would drag `canvas`,
#: `htmlexport` and `svgexport` in behind it -- 250 KB of HTML and SVG export
#: into the .exe so that a correlation nothing in the app computes could be
#: computed. PAINTcanvas calls `read()`, never `check()`. (`jpegxr` was on that
#: list of hangers-on until JAN-786, and is now vendored in its own right: the
#: reader needs it to decode a layer, not only to score one.)
EXCLUDE = ('previewcheck',)

#: Where serif-linux usually is. Same list the apps search, so "the reader this
#: was vendored from" and "the reader the app would use" are the same thing.
CHECKOUTS = ('~/src/serif-linux', '~/Documents/Development/serif-linux',
             '~/serif-linux', '~/.local/opt/serif-linux')


def find_checkout(hint=None):
    for p in ([hint] if hint else []) + list(CHECKOUTS):
        root = os.path.expanduser(p)
        if os.path.isfile(os.path.join(root, 'serif', 'webplus.py')):
            return os.path.realpath(root)
    return None


def closure(pkg):
    """The modules in <pkg> that ROOTS need, directly or transitively.

    Follows relative imports (`from . import x`, `from .x import y`) and the
    absolute form the package also uses internally (`from serif import x`).

    Anything in EXCLUDE is not walked and not returned, so a module reached
    only through one stops at it rather than pulling its subtree along.
    """
    need, seen, missing = set(ROOTS) - set(EXCLUDE), set(), set()
    while need - seen:
        name = sorted(need - seen)[0]
        seen.add(name)
        path = os.path.join(pkg, name + '.py')
        if not os.path.isfile(path):
            missing.add(name)
            continue
        with open(path, encoding='utf-8') as fh:
            tree = ast.parse(fh.read(), filename=path)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.level == 1 and node.module:
                    need.add(node.module.split('.')[0])
                elif node.level == 1:
                    need.update(a.name for a in node.names)
                elif node.module == 'serif':
                    need.update(a.name for a in node.names)
                elif node.module and node.module.startswith('serif.'):
                    need.add(node.module.split('.')[1])
            elif isinstance(node, ast.Import):
                for a in node.names:
                    if a.name.startswith('serif.'):
                        need.add(a.name.split('.')[1])
        need -= set(EXCLUDE)
    # __init__.py always travels: without it `serif` is not a package.
    return sorted(seen - missing) + ['__init__'], sorted(missing)


def digest(path):
    with open(path, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--from', dest='src', metavar='DIR',
                    help='the serif-linux checkout to vendor from')
    ap.add_argument('--check', action='store_true',
                    help='compare instead of copying; non-zero if they differ')
    args = ap.parse_args()

    root = find_checkout(args.src)
    if not root:
        if args.check:
            print('no serif-linux checkout on this machine — '
                  'nothing to compare the vendored reader against (this is fine)')
            return 0
        print('error: no serif-linux checkout found. Looked in:', file=sys.stderr)
        for p in CHECKOUTS:
            print('  ' + p, file=sys.stderr)
        return 2

    pkg = os.path.join(root, 'serif')
    mods, missing = closure(pkg)
    if missing:
        print(f'error: {root} is missing {", ".join(missing)}.py, which the reader imports',
              file=sys.stderr)
        return 2

    if args.check:
        bad = []
        for m in mods:
            src, dst = os.path.join(pkg, m + '.py'), os.path.join(DEST, m + '.py')
            if not os.path.isfile(dst):
                bad.append(f'{m}.py: in {root} but not vendored')
            elif digest(src) != digest(dst):
                bad.append(f'{m}.py: differs from {root}')
        extra = sorted(f[:-3] for f in os.listdir(DEST)
                       if f.endswith('.py')) if os.path.isdir(DEST) else []
        for m in extra:
            if m not in mods:
                bad.append(f'{m}.py: vendored but no longer needed')
        if bad:
            print(f'assets/serif-reader is out of date against {root}:', file=sys.stderr)
            for line in bad:
                print('  ' + line, file=sys.stderr)
            print('\nRun tools/sync-serif-reader.py to refresh it.', file=sys.stderr)
            return 1
        print(f'OK — assets/serif-reader matches {root} ({len(mods)} modules)')
        return 0

    os.makedirs(DEST, exist_ok=True)
    for stale in sorted(os.listdir(DEST)):
        if stale.endswith('.py') and stale[:-3] not in mods:
            os.remove(os.path.join(DEST, stale))
            print(f'  - {stale} (no longer imported)')
    changed = 0
    for m in mods:
        src, dst = os.path.join(pkg, m + '.py'), os.path.join(DEST, m + '.py')
        if os.path.isfile(dst) and digest(src) == digest(dst):
            continue
        shutil.copy2(src, dst)
        changed += 1
        print(f'  + {m}.py')
    total = sum(os.path.getsize(os.path.join(DEST, m + '.py')) for m in mods)
    print(f'{len(mods)} modules, {total / 1024:.0f} KB, from {root} '
          f'({changed} changed)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
