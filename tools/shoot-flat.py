#!/usr/bin/env python3
"""Shoot the flat chrome -- one PNG per region, out of the real app windows.

JAN-205 asks for a screenshot in front of Jan before the rest of the flat sweep
lands, and the same four regions have to be re-shot every time the palette
underneath them moves: once for JAN-206 (the apps started following the desktop)
and again for JAN-208 (the desk rung). Rebuilding the renderer by hand each time
is how a before/after ends up not being the same two windows, so it lives here.

    tools/shoot-flat.py                       # shoot every region, live scheme
    tools/shoot-flat.py --only paint          # one app
    tools/shoot-flat.py --scheme FILE         # a scheme file instead of his
    tools/shoot-flat.py --rev 439fd3a         # the same regions at a revision
    tools/shoot-flat.py --list                # what it would shoot

The colours are **not** chosen here. Each app resolves its own palette through
`theme_resolve()` the way it does when Jan starts it, off
`~/.local/state/caelestia/scheme.json` -- so what comes out is the flat look on
the scheme he actually has, and `--scheme` only ever points that read somewhere
else (a fixture under tools/fixtures, say) rather than overriding a role.

A before/after is two runs and a revision:

    tools/shoot-flat.py --out /tmp/shots/after
    tools/shoot-flat.py --rev bfe6943 --out /tmp/shots/before

`--rev` checks that revision out into a throwaway git worktree and runs *this*
copy of the script inside it, because the script does not exist back there. A
revision older than JAN-206 cannot resolve a palette at all and would come up in
Fusion grey, so it is handed the one the current code resolves: the two halves
differ in chrome and in nothing else, which is the only thing a before/after is
allowed to be about.

One thing it cannot do. There is no display in an agent run, so these are
`QWidget.grab()` renders on Qt's offscreen platform -- exact in shape and
colour, but not a photograph of his session. `tools/shoot-on-session.sh` is the
other venue, on a headless output of Jan's live Hyprland, and the only one that
can answer a question about where a window ended up.

PAGEdesigner and WEBcreator are still not in the table, but NOT for the reason
this said until JAN-547, which was that their `MainWindow` constructor blocks
for minutes on I/O outside a session. Measured with `faulthandler`, that
constructor takes 2.2 s and 1.3 s. What blocks is `after_show()`, on a MODAL
dialog -- the Startup Assistant, or the "Couldn't open ..." warning raised
because `after_show` treats `sys.argv[1]` as a document and a probe harness had
left its own path there. `exec()` on a modal is an event loop waiting for a
click that offscreen can never arrive, so it looks exactly like a slow
constructor and never ends.

Both open offscreen in 3.5 s and 1.3 s given a clean `sys.argv` and their own
`--no-startup`. Adding them here is therefore a question of giving the probe a
whole-window mode and those two arguments, not of fixing either app.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: The live scheme file, which is also what the apps read when nothing overrides
#: them. Named rather than resolved through $HOME so that an agent run with a
#: sandboxed home still shoots Jan's colours and not Fusion grey.
LIVE_SCHEME = "/home/jan/.local/state/caelestia/scheme.json"

#: What to shoot. `attr` is the item view on the main window; the frame actually
#: grabbed is the dock or panel around it, because the whole point of R4 is that
#: there is no longer a seam between the two. `items` is only there so a fresh
#: window is not an empty box -- a shot of nothing says nothing about a list.
SHOTS = [
    ("paint", "PAINTcanvas -- Layers panel", "layer_list",
     ["Background", "Sketch", "Flat colour", "Shading", "Highlights", "Texture"]),
    ("paint", "PAINTcanvas -- History panel", "history_list",
     ["New image", "Brush", "Brush", "Fill", "Gradient fill", "Eraser"]),
    ("draw", "GRAPHICartist -- Layers", "layer_list",
     ["Background", "Outline", "Fill", "Shadow"]),
    ("draw", "GRAPHICartist -- Brushes", "brush_list",
     ["Round 12", "Round 32", "Flat 24", "Airbrush", "Pencil"]),
    ("digitalartist", "DIGITALartist -- Layers pod", "layer_list",
     ["Background", "Underpaint", "Detail", "Glaze"]),
    ("movie", "MOVIEeditor -- Media", "media",
     ["beach.mp4", "titles.png", "theme.mp3", "interview.mov", "logo.svg"]),
    ("collectionofapps", "CREATORsuite -- Your files", "files_list",
     ["poster.jacp", "flyer.jadp", "sketch.japc", "trailer.jamp", "site.jawp"]),
    # Enough rows that the view has to scroll: a scroll bar that is not on
    # screen says nothing about what a scroll bar looks like (Jan, 4 December).
    ("paint", "PAINTcanvas -- Layers scrolling", "layer_list",
     [f"Layer {i}" for i in range(1, 41)]),
    ("collectionofapps", "CREATORsuite -- Your files scrolling", "files_list",
     [f"project-{i:02d}.jacp" for i in range(1, 41)]),
]

#: Chrome that is not a list, and so cannot be a region in SHOTS: `grabs` names
#: widgets on the main window and the shot is the rectangle round the lot of
#: them, plus `pad` pixels of whatever they sit on.
#:
#: The launcher's window buttons are here because a border-radius Qt has dropped
#: is only visible at the corner of the thing (JAN-216): a shot of the whole
#: window puts that corner twenty pixels wide in the top right of 760x480 and
#: settles nothing. Anchoring the crop on the widgets rather than on a fixed rect
#: means it stays on them whatever height the popup opens at.
#:
#: There is one of them left: the top-right close X went on 11 December, so the
#: banner carries only the ? menu, and asking for `close_btn` here failed every
#: run over this app for a fortnight (JAN-512). The label stays plural because it
#: names the chrome -- the `winbtn` pill, sized off `Launcher.WINBTN` -- rather
#: than counting the buttons wearing it, and because that keeps the filename the
#: same as the JAN-216 shots it is compared against.
GRABS = [
    ("collectionofapps", "CREATORsuite -- window buttons", ["help_btn"], 6),
]

#: Qt names the main window differently in each app and always has.
WINDOW_CLASSES = ("Main", "MainWindow", "Launcher")

PROBE = r'''
import importlib.util, json, os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QDockWidget
app = QApplication(["shoot-flat"])
path, attr, items, out, classes, whole, given, grabs, pad = json.loads(sys.argv[1])

spec = importlib.util.spec_from_file_location("appmod", path)
mod = importlib.util.module_from_spec(spec); sys.modules["appmod"] = mod
spec.loader.exec_module(mod)

if hasattr(mod, "theme_resolve"):
    # The same call the app's own main() makes, so the palette is resolved from
    # the scheme file rather than left at Fusion grey.
    if hasattr(mod, "theme_follow_desktop"):
        mod.theme_follow_desktop(app)
    pal, polarity, source = mod.theme_resolve(
        mod.theme_mode() if hasattr(mod, "theme_mode") else "auto")
elif given:
    # A revision older than JAN-206 has no resolver at all and would come up in
    # Fusion grey -- which would make a before/after a comparison of two
    # different palettes rather than of the chrome. So it is handed the one the
    # current code resolves, and the two halves are on the same colours.
    from PySide6.QtGui import QColor, QPalette as _QP
    pal, polarity, source = _QP(), given.pop("_polarity"), "handed in"
    for role, hexes in given.items():
        for grp, col in zip((_QP.Active, _QP.Inactive, _QP.Disabled), hexes):
            pal.setColor(grp, getattr(_QP, role), QColor(col))
else:
    pal, polarity, source = None, "?", "qt"
if pal is not None:
    app.setPalette(pal)

cls = next((getattr(mod, n) for n in classes if hasattr(mod, n)), None)
if cls is None:
    raise SystemExit("no main window class in " + path)
win = cls()
win.resize(1280, 860)
win.show()
# The one piece of chrome an app's main() sets rather than its window: the
# scroll bars, which go on the application (`flat_scroll`). Mirrored here so a
# shot is of the app as it runs and not of the app minus its last line. Guarded
# because a revision older than this does not have it, and that is the `before`.
if hasattr(mod, "flat_scroll"):
    mod.flat_scroll(win)
app.processEvents()

def report(size):
    print(json.dumps({"out": out, "polarity": polarity, "source": source,
                      "window": app.palette().window().color().name(),
                      "size": size}))

if grabs:
    # A crop round named widgets rather than a region: there is no list to fill
    # and no panel to climb to, and the rectangle is worked out from where the
    # widgets actually ended up.
    from PySide6.QtCore import QRect
    rect = QRect()
    for name in grabs:
        w = getattr(win, name, None)
        if w is None:
            # Still a failure and not a warning. Anchoring on widgets is what
            # keeps the crop right when one *moves*; a name that has gone is the
            # other thing, and carrying on would save a shot labelled for chrome
            # it no longer holds -- or, once the last name goes, a grab of an
            # empty rect. Only GRABS can put that right, so say so.
            raise SystemExit(f"{name} is not on {cls.__name__} -- drop it from "
                             f"GRABS in tools/shoot-flat.py, or correct the name")
        rect = rect.united(QRect(w.mapTo(win, w.rect().topLeft()), w.size()))
    rect = rect.adjusted(-pad, -pad, pad, pad).intersected(win.rect())
    win.grab(rect).save(out)
    report([rect.width(), rect.height()])
    raise SystemExit(0)

owner = win if hasattr(win, attr) else None
view = getattr(win, attr, None)
if view is None:
    # The launcher's two file lists live on a FilePane inside the window, not
    # on the window; a pane is as good a place to keep a list as a QMainWindow.
    from PySide6.QtWidgets import QWidget
    owner = next((w for w in win.findChildren(QWidget) if hasattr(w, attr)), None)
    view = getattr(owner, attr, None) if owner is not None else None
if view is None:
    raise SystemExit(attr + " is on neither " + cls.__name__ + " nor anything in it")
while view.count() > 0:
    view.takeItem(0)
for text in items:
    view.addItem(text)
view.setCurrentRow(0)
view.setVisible(True)   # an empty list hides itself behind a "nothing here yet"
if owner is not None and hasattr(owner, "empty"):
    owner.empty.hide()  # ...and that placeholder would otherwise stay up
app.processEvents()

# Climb to the dock or panel the list sits in: a bare list crops away the very
# seam that is supposed to have gone.
frame, w = view, view.parentWidget()
for _ in range(6):
    if w is None or w is win:
        break           # DIGITALartist's pods are not docks; stop at the pod,
    frame = w           # not at the whole window, which --window is for
    if isinstance(w, QDockWidget):
        break
    w = w.parentWidget()
if isinstance(frame, QDockWidget):
    # A dock that starts tabbed behind another one lays out at nothing, and a
    # 100x67 render of it is a bug in the shot rather than news about the look.
    frame.setVisible(True)
    frame.raise_()
    app.processEvents()
if whole:
    frame = win
frame.grab().save(out)
report([frame.width(), frame.height()])
'''


DUMP = r'''
import importlib.util, json, os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication
app = QApplication(["shoot-flat"])
spec = importlib.util.spec_from_file_location("appmod", sys.argv[1])
mod = importlib.util.module_from_spec(spec); sys.modules["appmod"] = mod
spec.loader.exec_module(mod)
pal, polarity, _ = mod.theme_resolve("auto")
if pal is None:
    raise SystemExit("nothing on this machine resolved a palette")
out = {"_polarity": polarity}
for role in dir(QPalette.ColorRole):
    r = getattr(QPalette.ColorRole, role, None)
    if isinstance(r, QPalette.ColorRole) and role not in ("NColorRoles", "NoRole"):
        out[role] = [pal.color(g, r).name() for g in
                     (QPalette.Active, QPalette.Inactive, QPalette.Disabled)]
print(json.dumps(out))
'''


def resolve_palette(root: Path, scheme: str) -> dict:
    """The palette the current code resolves, as plain hex, for handing to a
    revision that cannot resolve one for itself."""
    env = dict(os.environ, JUSTA_SCHEME_FILE=scheme, QT_QPA_PLATFORM="offscreen")
    r = subprocess.run([sys.executable, "-c", DUMP,
                        str(root / "apps" / "paint" / "paint.py")],
                       env=env, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        tail = [ln for ln in r.stderr.strip().splitlines() if ln.strip()]
        raise SystemExit(f"shoot-flat: could not resolve a palette to hand over "
                         f"-- {tail[-1] if tail else 'no output'}")
    return json.loads(r.stdout.strip().splitlines()[-1])


def shoot(root: Path, out_dir: Path, only: str | None, scheme: str,
          whole: bool = False, given: dict | None = None) -> int:
    """Run one subprocess per region. One app that cannot start is one missing
    shot and a named failure, not a lost run."""
    env = dict(os.environ, JUSTA_SCHEME_FILE=scheme, QT_QPA_PLATFORM="offscreen")
    out_dir.mkdir(parents=True, exist_ok=True)
    bad = 0
    jobs = [(app, label, attr, items, [], 0) for app, label, attr, items in SHOTS]
    # A crop is already a crop, so --window has nothing to say about one: it is
    # the whole window that is being asked for instead.
    if not whole:
        jobs += [(app, label, None, [], grabs, pad)
                 for app, label, grabs, pad in GRABS]
    for app, label, attr, items, grabs, pad in jobs:
        if only and app != only:
            continue
        stem = label.replace(" -- ", "-").replace(" ", "-").lower()
        out = out_dir / (stem + ("-window" if whole else "") + ".png")
        arg = json.dumps([str(root / "apps" / app / f"{app}.py"), attr, items,
                          str(out), list(WINDOW_CLASSES), whole, given, grabs, pad])
        r = subprocess.run([sys.executable, "-c", PROBE, arg], env=env,
                           capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            tail = [ln for ln in r.stderr.strip().splitlines() if ln.strip()]
            print(f"{label}: FAILED -- {tail[-1] if tail else 'no output'}")
            bad += 1
            continue
        got = json.loads(r.stdout.strip().splitlines()[-1])
        print(f"{label}: {got['size'][0]}x{got['size'][1]}  "
              f"{got['polarity']} from {got['source']}, window {got['window']}  "
              f"-> {out}")
    return bad


def rev_worktree(rev: str):
    """A throwaway worktree at `rev`, with this script copied into it."""
    tmp = Path(tempfile.mkdtemp(prefix="shoot-flat-", dir=os.environ.get(
        "PAPERCLIP_RUN_SCRATCH_DIR") or tempfile.gettempdir()))
    tree = tmp / "tree"
    subprocess.run(["git", "-C", str(ROOT), "worktree", "add", "--detach",
                    str(tree), rev], check=True, capture_output=True, text=True)
    shutil.copy2(__file__, tree / "tools" / Path(__file__).name)
    return tmp, tree


def main() -> int:
    ap = argparse.ArgumentParser(description="Shoot the flat chrome.")
    ap.add_argument("--only", metavar="APP", help="just this app")
    ap.add_argument("--scheme", default=LIVE_SCHEME, metavar="FILE",
                    help=f"scheme file to resolve from (default {LIVE_SCHEME})")
    ap.add_argument("--rev", metavar="REV", help="shoot a git revision instead")
    ap.add_argument("--out", default="shots", metavar="DIR", help="where the PNGs go")
    ap.add_argument("--window", action="store_true",
                    help="grab the whole main window, not just the panel -- which "
                         "is where a panel and the canvas beside it can be told "
                         "apart, or found to be the same colour")
    ap.add_argument("--list", action="store_true", help="print the table and stop")
    ap.add_argument("--palette", metavar="FILE",
                    help="use this dumped palette for apps that cannot resolve "
                         "one -- how --rev gives a pre-JAN-206 revision the same "
                         "colours as the after half")
    a = ap.parse_args()

    if a.list:
        for app, label, attr, _ in SHOTS:
            print(f"{app:17s} {attr:14s} {label}")
        for app, label, grabs, _ in GRABS:
            print(f"{app:17s} {'+'.join(grabs):14s} {label}")
        return 0
    if not Path(a.scheme).exists():
        print(f"shoot-flat: no scheme file at {a.scheme} -- "
              f"the apps would fall back to Fusion grey, which is not what to "
              f"put in front of anybody. Pass --scheme.")
        return 2

    out_dir = Path(a.out).resolve()
    if not a.rev:
        given = json.loads(Path(a.palette).read_text()) if a.palette else None
        return 1 if shoot(ROOT, out_dir, a.only, a.scheme, a.window, given) else 0

    tmp, tree = rev_worktree(a.rev)
    try:
        dump = tmp / "palette.json"
        dump.write_text(json.dumps(resolve_palette(ROOT, a.scheme)))
        r = subprocess.run([sys.executable, str(tree / "tools" / Path(__file__).name),
                            "--out", str(out_dir), "--scheme", a.scheme,
                            "--palette", str(dump)]
                           + (["--only", a.only] if a.only else [])
                           + (["--window"] if a.window else []))
        return r.returncode
    finally:
        subprocess.run(["git", "-C", str(ROOT), "worktree", "remove", "--force",
                        str(tree)], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
