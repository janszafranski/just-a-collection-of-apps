#!/usr/bin/env python3
"""The keyboard shortcuts section every guide now carries, read off the app itself.

Jan, on the last line of his 18 December review, under *(All sites)*:

    "Add keyboard shortcuts in all help bits."

The five manual generators each build their guides by driving the live app --
the screenshots are the real window, the transition and effect tables are read
out of the app's own lists -- and a shortcut list is the same kind of thing. So
it is collected from the window's own `QAction`s rather than typed out: a key
that changes in the app changes in the guide at the next build, and a key that
exists only in the guide cannot.

    from guide_shortcuts import collect, chapter, section

    IM["shortcuts"] = collect(window)       # while the window is up, in capture()
    ...chapter(IM.get("shortcuts"), K)      # a Reference chapter in the manual
    ...section(IM.get("shortcuts"), K)      # one section in the Quick Start

Grouped by the menu each action hangs off, because that is the order Jan would
look for them in, and a flat alphabetical list of ninety keys is a table nobody
reads. Actions that are not on any menu -- a tool the canvas binds directly --
come last under one heading of their own.

`tools/check-guide-viewer.py` is what stops a regenerated guide from quietly
losing the section again: a guide HTML with no shortcuts block fails it.
"""
from __future__ import annotations

import html as H


def _clean(text):
    """A menu or action label as a person reads it: no ampersand, no ellipsis."""
    return (text or '').replace('&&', '\0').replace('&', '').replace('\0', '&') \
                       .replace('...', '').replace('…', '').strip()


def _keys(action):
    """Every key sequence bound to an action, as text, '' if it has none."""
    return [s.toString() for s in action.shortcuts() if not s.isEmpty()]


def _walk(menu, trail, out, seen):
    """Every shortcut under a menu, recursing into its submenus."""
    for act in menu.actions():
        if act.isSeparator():
            continue
        sub = act.menu()
        if sub is not None:
            _walk(sub, trail + [_clean(act.text())], out, seen)
            continue
        keys = _keys(act)
        if not keys:
            continue
        label = ' ▸ '.join(trail + [_clean(act.text())]) if trail else _clean(act.text())
        if (label, tuple(keys)) in seen:
            continue
        seen.add((label, tuple(keys)))
        out.append((label, keys))


def collect(window):
    """What the window answers to, as [(group, [(label, [keys])])].

    Takes the window rather than the module because a shortcut is a property of
    the built window: menus are assembled in the constructor, and several of
    these apps add actions to the canvas and the docks as well as to the bar.
    """
    from PySide6.QtGui import QAction
    groups, seen = [], set()
    bar = window.menuBar() if hasattr(window, 'menuBar') else None
    menus = []
    if bar is not None:
        for act in bar.actions():
            if act.menu() is not None:
                menus.append((_clean(act.text()), act.menu()))
    for title, menu in menus:
        found = []
        _walk(menu, [], found, seen)
        if found:
            groups.append((title, found))

    # Anything bound outside the menus -- a tool key on the canvas, a dock's own
    # action. One heading, because they have no menu to be grouped under.
    loose = []
    for act in window.findChildren(QAction):
        keys = _keys(act)
        label = _clean(act.text())
        if not keys or not label:
            continue
        if (label, tuple(keys)) in seen:
            continue
        seen.add((label, tuple(keys)))
        loose.append((label, keys))
    if loose:
        groups.append(('Elsewhere in the window', sorted(loose)))
    return groups


#: The guide window's own keys. Written here rather than read off the app,
#: because the window does not exist until a guide is opened and this guide is
#: being built -- but it is the same window in all seven apps (JAN-740), so one
#: list is the truth for all of them. `tools/check-guide-viewer.py` compares
#: this against the keys the real window carries, so it cannot drift from it.
VIEWER = ('Reading this guide', [
    ('Close the guide', ['Esc', 'Ctrl+W']),
    ('Print the guide', ['Ctrl+P']),
    ('Full screen, and back out of it', ['F11']),
    ('Smaller / bigger', ['Ctrl+-', 'Ctrl++']),
    ('Fit the page to the window', ['Ctrl+0']),
])


def _rows(found, K):
    out = []
    for label, keys in found:
        shown = ' or '.join(K(H.escape(k)) for k in keys)
        out.append(f'<tr><td>{H.escape(label)}</td><td>{shown}</td></tr>')
    return ''.join(out)


def _table(found, K):
    return (f'<table class="ref"><tr><th>Command</th><th>Keys</th></tr>'
            f'{_rows(found, K)}</table>')


def _lede(groups):
    total = sum(len(found) for _, found in groups)
    return (f'<p class="lede">The {total} keys this app answers to, grouped by the menu '
            f'each command sits on, and then the keys of the window you are reading this '
            f'in. Read out of the program itself when this guide was built, so it is what '
            f'the app really does and not what it once did.</p>')


def _unavailable(what):
    """What to say when the window could not be built. Said out loud on purpose:
    an empty section would read as "this app has no shortcuts"."""
    return (f'<p class="lede">The shortcut list could not be read from the app when this '
            f'{what} was built. Every command\'s key is also shown beside it in the '
            f'program\'s own menus.</p>')


def _none_of_its_own():
    """The launcher's case, and a true sentence rather than an empty table: it is
    frameless, has no menu bar, and every command on it is one click."""
    return ('<p class="lede">This app binds no keyboard shortcuts of its own — every '
            'command on it is a single click. The window you are reading this in has '
            'keys of its own, below.</p>')


def _intro(groups, what):
    if groups is None:
        return _unavailable(what)
    return _lede(groups) if groups else _none_of_its_own()


def _heading(name):
    return name if name in ('Elsewhere in the window', VIEWER[0]) else f'{name} menu'


def chapter(groups, K, title='Keyboard shortcuts'):
    """A manual chapter: (title, intro, [(heading, body)]) -- one section per menu,
    and the guide window's own keys last.

    `None` means the window could not be read; `[]` means it was read and binds
    nothing. They are different sentences, and saying the second as the first
    would be a lie about the app.
    """
    intro = _intro(groups, 'manual')
    secs = [(_heading(name), _table(found, K)) for name, found in list(groups or []) + [VIEWER]]
    return (title, intro, secs)


def section(groups, K, title='Keyboard shortcuts'):
    """A Quick Start section: (title, body) -- the same tables, one after another."""
    body = [_intro(groups, 'guide')]
    for name, found in list(groups or []) + [VIEWER]:
        body.append(f'<h3>{H.escape(_heading(name))}</h3>{_table(found, K)}')
    return (title, ''.join(body))


# =============================================================================
# The one guide that has no generator.
#
# The five creative apps build their guides with tools/build-*manual.py, and
# they take the section above through chapter() and section(). The launcher has
# no generator: apps/collectionofapps/manual.html says "generated guide" in its
# own footer and nothing in this tree writes it -- it has been hand-edited since
# (fc188bd renamed GRAPHICartist inside it) -- and its quickstart.html was
# authored by hand beside it (JAN-766). So their section is stamped in between
# markers, the same way the apps carry their kits, and --write refreshes it from
# the live launcher rather than from somebody's memory.
# =============================================================================
import json
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: app directory -> the guides in it that nothing regenerates. Both of the
#: launcher's are hand-kept, and its quickstart.pdf is printed from the HTML
#: below by tools/make_pdfs.py, so --write is the step that comes first (JAN-766).
HAND_KEPT = {'collectionofapps': ('manual.html', 'quickstart.html')}

BEGIN = '<!-- shortcuts: generated by tools/guide_shortcuts.py --write -->'
END = '<!-- end shortcuts -->'

#: Read in a subprocess: a QApplication is a once-per-process thing, and the
#: launcher is one of seven apps this may have to ask.
PROBE = r'''
import importlib.util, json, os, sys
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
source, tools = sys.argv[1], sys.argv[2]
# The app reads sys.argv itself (pagecreator and webcreator look for
# --no-startup), so it is replaced before the module is imported.
sys.argv = ['guide-shortcuts', '--no-startup']
sys.path.insert(0, tools)
import guide_shortcuts
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
# Nothing here may block on a modal box or a dialog's own event loop.
for _n in ('information', 'warning', 'critical', 'question', 'about'):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: 0))
QDialog.exec = lambda self, *a, **k: 0
app = QApplication(['guide-shortcuts'])
spec = importlib.util.spec_from_file_location('appmod', source)
mod = importlib.util.module_from_spec(spec); sys.modules['appmod'] = mod
spec.loader.exec_module(mod)
win = next(getattr(mod, n) for n in ('Main', 'MainWindow', 'Launcher', 'Hub')
           if hasattr(mod, n))()
win.setAttribute(Qt.WA_DontShowOnScreen, True)
win.show()
for _ in range(12):
    app.processEvents()
print(json.dumps(guide_shortcuts.collect(win)))
'''


def read(app):
    """The app's shortcuts, read from a live window, or None if it would not build."""
    source = os.path.join(REPO, 'apps', app, f'{app}.py')
    done = subprocess.run([sys.executable, '-c', PROBE, source,
                           os.path.join(REPO, 'tools')],
                          capture_output=True, text=True, timeout=180)
    tail = (done.stdout or '').strip().splitlines()
    try:
        return [(name, [(label, keys) for label, keys in found])
                for name, found in json.loads(tail[-1])] if tail else None
    except (ValueError, TypeError):
        print(f'{app}: could not read its shortcuts (exit {done.returncode})',
              file=sys.stderr)
        for line in (done.stderr or '').strip().splitlines()[-10:]:
            print(f'  {line}', file=sys.stderr)
        return None


def block(groups):
    """The stamped section, as it goes into a hand-kept guide."""
    title, body = section(groups, lambda x: f'<kbd>{x}</kbd>')
    return f'{BEGIN}\n<h2 id="shortcuts">{H.escape(title)}</h2>\n{body}\n{END}\n'


def stamp(html, made):
    """`html` with the shortcuts block refreshed, or added above its footer."""
    if BEGIN in html and END in html:
        head, rest = html.split(BEGIN, 1)
        return head + made + rest.split(END, 1)[1].lstrip('\n')
    at = html.rfind('</main>')
    if at < 0:
        at = html.rfind('</body>')
    if at < 0:
        return None
    return html[:at] + made + html[at:]


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--write', action='store_true',
                    help='refresh the block in every hand-kept guide')
    args = ap.parse_args()
    faults = total = 0
    for app, guides in sorted(HAND_KEPT.items()):
        # One reading of the app for all of its guides: `read` drives a live
        # window in a subprocess, and the keys do not differ between them.
        made = block(read(app)) if args.write else None
        for guide in guides:
            total += 1
            path = os.path.join(REPO, 'apps', app, guide)
            html = open(path, encoding='utf-8').read()
            if not args.write:
                if BEGIN not in html or END not in html:
                    print(f'{app}/{guide}: no shortcuts section -- run '
                          f'tools/guide_shortcuts.py --write', file=sys.stderr)
                    faults += 1
                continue
            out = stamp(html, made)
            if out is None:
                print(f'{app}/{guide}: no </main> or </body> to put the section above',
                      file=sys.stderr)
                faults += 1
                continue
            if out != html:
                open(path, 'w', encoding='utf-8').write(out)
                print(f'{app}/{guide}: shortcuts section written')
            else:
                print(f'{app}/{guide}: shortcuts section already current')
    if not faults and not args.write:
        print(f'guide shortcuts: OK — {total} hand-kept guide(s) carry the section')
    return 1 if faults else 0


if __name__ == '__main__':
    sys.exit(main())
