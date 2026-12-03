#!/usr/bin/env python3
"""Does every app still take its colours from the desktop?

Jan's session is a Material You scheme regenerated from his wallpaper, so a
colour written into an app is a colour that will be wrong by the next
wallpaper. On 3 December 2026 the whole suite moved to palette() references
for chrome; this is what stops the next hand-written #2b2f36 from creeping
back in unnoticed, the way a banner read DRAWmaster three times in one day
because nothing was watching.

    tools/check-theme.py            # non-zero if a new hardcoded chrome colour appears

**It is not a ban on colour.** Four kinds of colour are legitimate and are
allowed by name, because each is something other than chrome:

  paper      the document's own surface — a page is white because paper is
  letterbox  the black a video sits in
  signal     a state: mute, record, the playhead, "update available", a warning
  swatch     a colour button showing the colour it is

Anything else — a panel, a bar, a border, a label, a desk — belongs to the
desktop, and writing a literal into it is what this catches.

The check reads `setStyleSheet(...)` calls out of the app sources with `ast`
rather than by grepping lines, so a sheet split over several lines or built
from a constant is still seen as one string.
"""
from __future__ import annotations

import ast
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS = os.path.join(REPO, 'apps')

#: A colour literal in a stylesheet: #abc, #aabbcc, or a CSS colour word.
COLOUR = re.compile(r'#[0-9a-fA-F]{3,8}\b|\b(?:gray|grey|white|black|red|silver)\b(?=\s*[;\'"}]|$)')

#: What a stylesheet is allowed to say in so many words, and why. Matched
#: against the *whole* sheet text: a sheet that mentions one of these is this
#: kind of thing and is left alone.
ALLOWED = (
    # paper and letterbox — the document, not the window
    ('QFrame{background:#fff', 'paper: the page in the preview'),
    ("background:#ffffff;border:1px solid palette(dark)", 'paper: a page thumbnail'),
    ('background:black', 'letterbox: the video frame'),
    ('background:#111', 'letterbox: a video thumbnail'),
    # signals — states, which have to stay recognisable in any theme
    ('#c0392b', 'signal: update available / a warning'),
    ('#d9483b', 'signal: update available, hovered'),
    ('#e04b4b', 'signal: recording'),
    ('#b06a1e', 'signal: a caution note'),
    ('rgba(192,57,43,.95)', 'signal: the close button'),
    ('#27ae60', 'signal: text fits'),
    # the row badge sits on the banner artwork rather than on the window, and
    # artwork does not change with the theme
    ('#rowbadge', 'artwork: a label drawn on the banner'),
)

#: Colour written by the app from a value it is showing rather than choosing:
#: a swatch is the colour it is. These are f-strings, so the literal in the
#: source is the ink ON the swatch, picked for contrast against it.
SWATCH = re.compile(r'\{c\.name\(\)\}|\{col\.name\(\)\}|\{hexc\}|\{hexv\}|\{initial\}|%s|'
                    r'\{self\.[a-z_]+\.name\(\)\}|background:\{')


def sheets(path):
    """Every string handed to setStyleSheet in one file, with its line."""
    with open(path, encoding='utf-8') as fh:
        tree = ast.parse(fh.read(), filename=path)
    consts = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) \
                and isinstance(node.value.value, str):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    consts[t.id] = (node.value.value, node.lineno)
    out = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == 'setStyleSheet' and node.args):
            continue
        arg = node.args[0]
        if isinstance(arg, ast.Name) and arg.id in consts:
            text, line = consts[arg.id]
            out.append((line, text))
        else:
            out.append((node.lineno, ast.get_source_segment(open(path, encoding='utf-8').read(), arg)
                        or ast.dump(arg)))
    return out


def offences(path):
    bad = []
    for line, text in sheets(path):
        if text is None:
            continue
        if SWATCH.search(text):
            continue
        if any(token in text for token, _ in ALLOWED):
            continue
        for m in COLOUR.finditer(text):
            bad.append((line, m.group(0), ' '.join(text.split())[:90]))
    return bad


def main():
    files = []
    for app in sorted(os.listdir(APPS)):
        d = os.path.join(APPS, app)
        if not os.path.isdir(d):
            continue
        files += [os.path.join(d, f) for f in sorted(os.listdir(d))
                  if f.endswith('.py') and not f.startswith('test_')]
    total, failed = 0, 0
    for f in files:
        bad = offences(f)
        total += 1
        if bad:
            failed += 1
            rel = os.path.relpath(f, REPO)
            print(f'{rel}: {len(bad)} hardcoded colour(s) in chrome', file=sys.stderr)
            for line, colour, context in bad:
                print(f'  {rel}:{line}: {colour}   {context}', file=sys.stderr)
    if failed:
        print('\nChrome takes its colours from the desktop: use palette(window),'
              '\npalette(base), palette(text), palette(mid), palette(highlight)…'
              '\nIf this really is paper, a letterbox, a signal or a swatch, say so'
              '\nin ALLOWED at the top of this file and give the reason.', file=sys.stderr)
        return 1
    print(f'theme: OK — {total} app sources, every chrome colour comes from the palette')
    return 0


if __name__ == '__main__':
    sys.exit(main())
