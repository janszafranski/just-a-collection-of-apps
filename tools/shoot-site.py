#!/usr/bin/env python3
"""Re-shoot the app screenshots the site publishes (JAN-451).

    tools/shoot-site.py --list                 # the caps, their apps, their scenes
    tools/shoot-site.py --check                # which ones can be shot today
    tools/shoot-site.py --only paint           # shoot one app, into a scratch dir
    tools/shoot-site.py --only paint --publish # ...and overwrite the published PNG

Every app shot on the site was composed by hand in November and committed as a
binary, with no record of how. That is why they could not simply be re-taken
after the restyle: there was nothing to re-run. This is that missing thing.

**The list is not kept here.** `--list` reads `APPS_META` and `HUB_META` out of
build-site.py, which is what actually writes the `<img>` tags, and matches them
against the scene table in site_scenes.py. A cap added to the site with no scene
behind it, or a scene left pointing at a cap the site has dropped, is a `--check`
failure. Keeping a second copy of the list in this file is how those two drift
apart, so there isn't one.

**The scheme is Jan's, not Qt's.** Each app resolves its own palette through its
`theme_resolve()`, off `~/.local/state/caelestia/scheme.json`, exactly as it does
when he starts it. Without that an agent run has no scheme to find and every app
comes up in Fusion grey -- a photograph of a desktop that does not exist, which
has already been paid for twice on this card's history. `--scheme` only ever
points that read somewhere else; it never overrides a role.

**One subprocess per cap.** An app that cannot start is one missing shot and a
named failure, not a lost run. Same reason shoot-flat.py does it, and the probe
below is that script's, with the region-cropping dropped (these are whole
windows) and a scene call added.

Two things it cannot do, both inherited and both real:

  * There is no display in an agent run, so these are `QWidget.grab()` renders on
    Qt's offscreen platform. Exact in shape and colour; not a photograph of his
    session. For PAGEdesigner's C++ rebuild there is a real session shooter --
    `tools/shoot-on-session.sh` in the pagedesigner repo -- which is the right
    tool there and is not this one.
  * WEBcreator's `MainWindow` blocks for minutes on I/O when started outside a
    session (shoot-flat.py found the same), so `screenshot.png` is not shot here
    even once it has a scene.

**Which PAGEdesigner?** There are two, and they are different programs with one
name. `apps/pagecreator/pagecreator.py` is the PySide6 original, and it is the
one docs/pagedesigner.html documents -- its install block is `pyside6`.
`/home/jan/.local/bin/pagedesigner` is the C++17/Qt6 rebuild, and it is the one
that got the restyle the site is being re-shot for. Capping the rebuild would
put a window on a page whose install instructions build the other program. That
is a decision about the site, not about this script, and it is not made here.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
ASSETS = DOCS / "assets"

#: The live scheme, which is also what the apps read when nothing overrides them.
#: Named rather than resolved through $HOME so that an agent run with a sandboxed
#: home still shoots Jan's colours and not Fusion grey.
LIVE_SCHEME = "/home/jan/.local/state/caelestia/scheme.json"

#: Qt names the main window differently in each app and always has.
WINDOW_CLASSES = ("Main", "MainWindow", "Launcher")

#: cap filename -> (app directory under apps/, scene function in site_scenes,
#: window size). The app and the size belong here rather than in site_scenes
#: because they are about *starting* the app, which is this file's job.
#:
#: Sizes are the published caps' own, rounded: a replacement that reflows the
#: page is a worse replacement however good the window looks.
SHOTS = {
    "shot-paint.png":             ("paint",            "paint_canvas",       (1200, 760)),
    "shot-page.png":              ("pagecreator",      "page_layout",        (1200, 760)),
    "shot-page-start.png":        ("pagecreator",      "page_start",         (1000, 700)),
    "shot-draw-illustration.png": ("draw",             "draw_illustration",  (1200, 760)),
    "shot-draw-canvas.png":       ("draw",             "draw_canvas",        (1200, 760)),
    "shot-draw-stencils.png":     ("draw",             "draw_stencils",      (1200, 760)),
    "shot-movie.png":             ("movie",            "movie_timeline",     (1280, 800)),
    "shot-hub.png":               ("collectionofapps", "hub",                (1000, 700)),
    "screenshot.png":             ("webcreator",       "webcreator_window",  (1280, 800)),
    "chooser.png":                ("webcreator",       "webcreator_chooser", (1000, 700)),
}

#: Caps still in docs/assets that no page references. Left alone by this script
#: -- deleting files is not shooting them -- but reported by --check, because
#: "the old caps replaced rather than added alongside" is a thing this card is
#: measured on and these five are the alongside.
ORPHANS = ("shot-draw.png", "shot-draw-brush.png", "shot-draw-export.png",
           "shot-draw-moon.png", "shot-quickshapes.png")


def site_caps() -> dict[str, list[str]]:
    """Every app cap the site puts on a page, cap -> the pages using it.

    Read out of build-site.py's own tables rather than by grepping the built
    HTML, so this is right for a page that has not been rebuilt yet.
    """
    spec = importlib.util.spec_from_file_location(
        "build_site", Path(__file__).resolve().parent / "build-site.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["build_site"] = mod
    spec.loader.exec_module(mod)

    caps: dict[str, list[str]] = {}
    for meta in list(mod.APPS_META) + [mod.HUB_META]:
        names = [meta["shot"]] if meta.get("shot") else []
        names += [name for name, _caption in meta.get("gallery", [])]
        for name in names:
            caps.setdefault(name, [])
            if meta["slug"] not in caps[name]:
                caps[name].append(meta["slug"])

    # WEBcreator's two are written into a hand-built block rather than through
    # APPS_META's gallery, so the tables above do not mention them.
    caps.setdefault("screenshot.png", []).append("webcreator.html")
    caps.setdefault("chooser.png", []).append("webcreator.html")
    return caps


PROBE = r'''
import importlib.util, json, os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
app = QApplication(["shoot-site"])
path, scene_name, out, classes, size, tools = json.loads(sys.argv[1])

spec = importlib.util.spec_from_file_location("appmod", path)
mod = importlib.util.module_from_spec(spec); sys.modules["appmod"] = mod
spec.loader.exec_module(mod)

# The same two calls the app's own main() makes, so the palette is resolved from
# the scheme file rather than left at Fusion grey.
if hasattr(mod, "theme_follow_desktop"):
    mod.theme_follow_desktop(app)
pal, polarity, source = mod.theme_resolve(
    mod.theme_mode() if hasattr(mod, "theme_mode") else "auto")
if pal is None:
    raise SystemExit("nothing on this machine resolved a palette")
app.setPalette(pal)

cls = next((getattr(mod, n) for n in classes if hasattr(mod, n)), None)
if cls is None:
    raise SystemExit("no main window class in " + path)
win = cls()
win.resize(*size)
win.show()
# Scroll-bar chrome is set by main() on the application, not by the window.
if hasattr(mod, "flat_scroll"):
    mod.flat_scroll(win)
app.processEvents()

sys.path.insert(0, tools)
import site_scenes
getattr(site_scenes, scene_name)(mod, win, app)
app.processEvents()

win.grab().save(out)
print(json.dumps({"polarity": polarity, "source": source,
                  "window": app.palette().window().color().name(),
                  "size": [win.width(), win.height()]}))
'''


def shoot(cap: str, out_dir: Path, scheme: str) -> bool:
    """Shoot one cap. True if it landed."""
    app_key, scene_name, size = SHOTS[cap]
    out = out_dir / cap
    out.parent.mkdir(parents=True, exist_ok=True)
    arg = json.dumps([str(ROOT / "apps" / app_key / f"{app_key}.py"), scene_name,
                      str(out), list(WINDOW_CLASSES), list(size),
                      str(Path(__file__).resolve().parent)])
    env = dict(os.environ, JUSTA_SCHEME_FILE=scheme, QT_QPA_PLATFORM="offscreen")
    r = subprocess.run([sys.executable, "-c", PROBE, arg], env=env,
                       capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        tail = [ln for ln in r.stderr.strip().splitlines() if ln.strip()]
        print(f"  {cap}: FAILED -- {tail[-1] if tail else 'no output'}")
        return False
    got = json.loads(r.stdout.strip().splitlines()[-1])
    print(f"  {cap}: {got['size'][0]}x{got['size'][1]}  {got['polarity']} from "
          f"{got['source']}, window {got['window']}  -> {out}")
    return True


def check() -> int:
    """Line up the site's caps against the scene table and say what is missing."""
    caps = site_caps()
    import site_scenes

    bad = 0
    print(f":: {len(caps)} app caps on the site\n")
    for cap in sorted(caps):
        pages = ", ".join(sorted(caps[cap]))
        if cap not in SHOTS:
            print(f"  {cap:30s} NO ENTRY -- used by {pages}")
            bad += 1
            continue
        app_key, scene_name, _size = SHOTS[cap]
        scene = getattr(site_scenes, scene_name, None)
        if scene is None:
            print(f"  {cap:30s} scene '{scene_name}' is not in site_scenes.py")
            bad += 1
            continue
        try:
            scene(None, None, None)
            state = "ready"
        except site_scenes.NoScene as e:
            state = f"no scene yet -- {e}"
            bad += 1
        except Exception:
            state = "ready"      # it got past the stub and failed on a None window
        print(f"  {cap:30s} {app_key:17s} {state}")

    for cap in SHOTS:
        if cap not in caps:
            print(f"  {cap:30s} IN TABLE BUT NOT ON THE SITE")
            bad += 1

    here = [n for n in ORPHANS if (ASSETS / n).exists()]
    if here:
        print(f"\n:: {len(here)} cap(s) in docs/assets that no page uses, and that "
              f"this script does not shoot:\n   " + "\n   ".join(here))
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description="Re-shoot the site's app screenshots.")
    ap.add_argument("--only", metavar="APP", help="just this app's caps")
    ap.add_argument("--scheme", default=LIVE_SCHEME, metavar="FILE",
                    help=f"scheme file to resolve from (default {LIVE_SCHEME})")
    ap.add_argument("--out", metavar="DIR",
                    help="where the PNGs go (default: a scratch dir, NOT docs/)")
    ap.add_argument("--publish", action="store_true",
                    help="write straight into docs/assets/, replacing the "
                         "published caps. Off by default on purpose.")
    ap.add_argument("--list", action="store_true", help="print the table and stop")
    ap.add_argument("--check", action="store_true",
                    help="line the table up against the site and stop")
    a = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent))

    if a.list:
        caps = site_caps()
        for cap, (app_key, scene_name, size) in SHOTS.items():
            print(f"{cap:30s} {app_key:17s} {scene_name:20s} {size[0]}x{size[1]}  "
                  f"{', '.join(sorted(caps.get(cap, ['(not on the site)'])))}")
        return 0
    if a.check:
        return 1 if check() else 0

    if not Path(a.scheme).exists():
        print(f"shoot-site: no scheme file at {a.scheme} -- the apps would fall "
              f"back to Fusion grey, which is not what to put on a website. "
              f"Pass --scheme.")
        return 2

    if a.publish:
        out_dir = ASSETS
    elif a.out:
        out_dir = Path(a.out).resolve()
    else:
        out_dir = Path(os.environ.get("PAPERCLIP_RUN_SCRATCH_DIR", ".")) / "site-shots"

    want = [c for c in SHOTS if not a.only or SHOTS[c][0] == a.only]
    if not want:
        print(f"shoot-site: no caps for app '{a.only}'. --list shows the apps.")
        return 2

    print(f":: {len(want)} cap(s) -> {out_dir}")
    bad = sum(0 if shoot(c, out_dir, a.scheme) else 1 for c in want)
    if bad:
        print(f":: {bad} of {len(want)} did not land")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
