#!/usr/bin/env python3
"""Build the demo documents the site's screenshots are taken of.

    tools/make-shot-docs.py --into DIR            # build them all under DIR
    tools/make-shot-docs.py --into DIR --path KEY # print one document's path
    tools/make-shot-docs.py --list

`DIR` is a shadow $HOME -- see tools/shoot-site.sh, which builds one as a
symlink farm so that nothing a photographed app writes lands in Jan's own data
directory. Everything here is written inside it: `Documents/just a...`,
`Pictures/just a...` and `.local/share/justapps/recents.json`.

Why the documents are generated rather than kept as fixtures
------------------------------------------------------------
Two reasons, and the second is the one that matters.

The site's captions make claims about what is in the picture -- "the Media bin
on the left, a live preview above the multi-track timeline (video, overlay and
audio)" is three tracks and a bin, by name. A fixture committed once and shot
again a year later keeps the caption honest only by luck. Generating the
project from this file means the caption and the document are edited in the
same place, which is as close to "checked" as prose about a picture gets.

And the alternative was shooting Jan's own documents, which is what the set
before this one did: `shot-hub.png` as committed on 27 November is a
photograph of his personal file library, filenames legible, published on a
GitHub Pages site. One of the filenames in his Recent list today is not
something to put on a marketing page. The launcher's whole subject is a file
list, so there is no framing that avoids it -- the only fix is to give the app
a different set of files to find, which is what this does.

The names here are deliberately the same family `tools/shoot-flat.py` already
uses for its seeded list views, so the two tools do not describe two different
imaginary users.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import random
import subprocess
import sys
import time
import uuid
from pathlib import Path

# PAGEdesigner's and WEBcreator's document code is imported below for its own
# `mk()`/`tpl_*()`, and that pulls in Qt. There is no display in the run that
# builds these, so say so before anything imports PySide6 -- otherwise the
# import aborts with "could not connect to display" and the failure reads as a
# missing dependency.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent

#: Document key -> path relative to the farm home. `shoot-site.sh` asks for
#: these by key, so the layout is settled in one place.
DOCS = {
    "paint": "Pictures/just a.../harbour-sunset.png",
    "movie": "Documents/just a.../summer-trip.movp",
    "pagecreator": "Documents/just a.../cafe-menu.pagc",
    "webcreator": "Documents/just a.../harbour-studio.webc",
}

#: The launcher's Recent list, newest first. Only entries whose path exists are
#: shown (collectionofapps.load_recents filters on os.path.isfile), so these are
#: real files in the farm and not invented rows.
RECENTS = [
    ("movie", "Documents/just a.../summer-trip.movp"),
    ("paint", "Pictures/just a.../harbour-sunset.png"),
    ("pagecreator", "Documents/just a.../cafe-menu.pagc"),
    ("webcreator", "Documents/just a.../harbour-studio.webc"),
    ("paint", "Pictures/just a.../garden-steps.png"),
]

#: Files that only ever need to EXIST, because the launcher lists them and
#: nothing opens them in a shot. Written with a minimal valid body all the same:
#: a zero-byte file that an app would refuse is not a file to advertise.
#: More rows for the launcher's file list, each a real document of the right
#: kind: (relative path, app key, template name or None for that app's first).
#: Nothing opens these in a shot -- they are there so the list is a list -- but
#: they are built the same way as the two that do open, because a file the
#: launcher offers and the app then refuses is worse than no row at all.
FILLER = [
    ("Documents/just a.../quay-street-flyer.pagc", "pagecreator", "Sale flyer"),
    ("Documents/just a.../winter-newsletter.pagc", "pagecreator", "Community newsletter"),
    ("Documents/just a.../summer-fete-poster.pagc", "pagecreator", "Event poster"),
    ("Documents/just a.../village-fete.webc", "webcreator", "Meadow"),
]

# ----------------------------------------------------------------- pictures


def _qcolor_lerp(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def paint_harbour_sunset(path: Path):
    """A photograph-shaped picture for PAINTcanvas to have open.

    Drawn rather than shipped: a JPEG of a real place is someone's copyright
    and a 2 MB blob in a repository that has no other binaries of its own.
    What the shot needs of it is only that the canvas is not empty and that the
    histogram beside it has something to describe, so a wide tonal range
    matters more than the subject.
    """
    from PIL import Image, ImageDraw, ImageFilter

    W, H = 1400, 900
    img = Image.new("RGB", (W, H), "#101820")
    d = ImageDraw.Draw(img)

    # sky: a vertical ramp through sunset colours, drawn a row at a time
    sky = [(28, 32, 64), (120, 64, 96), (226, 118, 86), (248, 196, 118)]
    horizon = int(H * 0.56)
    for y in range(horizon):
        t = y / max(1, horizon - 1)
        seg = min(int(t * (len(sky) - 1)), len(sky) - 2)
        local = t * (len(sky) - 1) - seg
        d.line([(0, y), (W, y)], fill=_qcolor_lerp(sky[seg], sky[seg + 1], local))

    # sun, low and large
    sx, sy, sr = int(W * 0.63), int(horizon * 0.80), 78
    for r in range(sr + 60, sr, -2):
        a = (sr + 60 - r) / 60.0
        d.ellipse([sx - r, sy - r, sx + r, sy + r],
                  fill=_qcolor_lerp((238, 150, 96), (255, 238, 184), a))
    d.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(255, 246, 206))

    # water: the sky again, darker, with a broken reflection under the sun
    for y in range(horizon, H):
        t = (y - horizon) / max(1, H - horizon - 1)
        d.line([(0, y), (W, y)], fill=_qcolor_lerp((96, 72, 92), (16, 22, 38), t))
    # The glitter path under the sun. Broken into short dashes of varying
    # length and brightness rather than one line per row: full-width rows at an
    # even spacing read as a machine-drawn ladder, which is what the first cut
    # of this picture looked like at 100% zoom in PAINTcanvas.
    for i in range(96):
        t = i / 95.0
        y = horizon + int((H - horizon) * t ** 1.6)
        spread = 24 + int(150 * t)
        fade = 1.0 - t * 0.85
        for k in range(3 + (i % 3)):
            seed = (i * 73 + k * 157) % 211
            cx = sx + (seed - 105) * spread // 105
            half = 6 + (seed % 23)
            d.line([(cx - half, y), (cx + half, y)],
                   fill=_qcolor_lerp((96, 74, 92), (255, 232, 182), fade),
                   width=1 + (seed % 2))

    # headland and harbour wall, flat silhouettes
    d.polygon([(0, horizon), (0, horizon - 120), (190, horizon - 170),
               (360, horizon - 96), (520, horizon)], fill=(22, 28, 40))
    d.rectangle([W - 430, horizon - 26, W, horizon + 14], fill=(26, 32, 44))
    for i in range(7):
        x = W - 400 + i * 58
        d.rectangle([x, horizon - 26 - (18 + (i % 3) * 14), x + 34, horizon - 26],
                    fill=(30, 37, 50))

    # two masts and hulls
    for hx, hs in ((int(W * 0.30), 1.0), (int(W * 0.44), 0.72)):
        hy = horizon + int(26 * hs)
        d.polygon([(hx - int(70 * hs), hy), (hx + int(70 * hs), hy),
                   (hx + int(50 * hs), hy + int(26 * hs)),
                   (hx - int(48 * hs), hy + int(26 * hs))], fill=(14, 18, 28))
        d.line([(hx, hy), (hx, hy - int(150 * hs))], fill=(14, 18, 28), width=max(2, int(4 * hs)))
        d.polygon([(hx + 3, hy - int(146 * hs)), (hx + int(58 * hs), hy - int(16 * hs)),
                   (hx + 3, hy - int(16 * hs))], fill=(236, 226, 206))

    img = img.filter(ImageFilter.SMOOTH)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "PNG")
    return path


def paint_garden_steps(path: Path):
    """A second picture, so the launcher's file list is a list and not an item."""
    from PIL import Image, ImageDraw, ImageFilter

    W, H = 1100, 740
    img = Image.new("RGB", (W, H), "#2b3a2a")
    d = ImageDraw.Draw(img)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=_qcolor_lerp((58, 78, 52), (22, 30, 22), y / (H - 1)))
    for i in range(9):
        y = 150 + i * 62
        d.rectangle([160 + i * 18, y, W - 160 - i * 18, y + 34],
                    fill=_qcolor_lerp((196, 186, 168), (122, 116, 104), i / 8.0))
    for cx, cy, r, col in ((150, 240, 90, (84, 124, 66)), (960, 300, 110, (68, 104, 58)),
                           (250, 600, 120, (52, 86, 48)), (880, 640, 96, (74, 112, 62))):
        d.ellipse([cx - r, cy - r, cx + r, cy + int(r * 0.8)], fill=col)
    img = img.filter(ImageFilter.SMOOTH)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "PNG")
    return path


# ----------------------------------------------------------------- movie


def _ffmpeg(args):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *args], check=True)


def movie_media(home: Path):
    """The clips the project points at: one video, one still, one audio bed.

    A real .mp4 and a real audio file, because MOVIEeditor runs `ffprobe` over
    whatever a clip names and a clip whose duration came back 0 draws as a
    sliver on the timeline. Generated with ffmpeg, which is already this app's
    declared dependency.
    """
    pics = home / "Pictures" / "just a..."
    docs = home / "Documents" / "just a..."
    pics.mkdir(parents=True, exist_ok=True)
    docs.mkdir(parents=True, exist_ok=True)

    clip = pics / "harbour-walk.mp4"
    if not clip.exists():
        # A moving subject rather than a test card: the preview pane is most of
        # this screenshot, and a colour-bar frame in it reads as a fault.
        #
        # Both `seed=` are load-bearing and both default to -1, which is "pick a
        # random one" (`ffmpeg -h filter=life`, `-h filter=gradients`). This file
        # is regenerated into a fresh farm on every run -- `tools/shoot-site.sh`
        # rebuilds `Pictures/just a...` rather than linking it through -- so an
        # unseeded `life` grid meant a DIFFERENT nine seconds of video every
        # time, and `docs/assets/shot-movie.png` is mostly a preview pane with a
        # frame of it in. That was 6.4% of the shot changing between two runs
        # from one commit, in a 478x268 box over the preview, after the
        # compositor side of JAN-837 had been fixed and the other three files
        # had gone byte-identical. 20261220 is the card's date and means nothing
        # else; any constant would do, and only being constant matters.
        _ffmpeg(["-f", "lavfi", "-i",
                 "gradients=s=1280x720:c0=0x14233c:c1=0xc8743c:x0=0:y0=0:x1=1280:y1=720"
                 ":d=9:speed=0.12:seed=20261220,format=yuv420p",
                 "-f", "lavfi", "-i", "life=s=1280x720:mold=10:r=30:ratio=0.08:death_color=#101820"
                 ":life_color=#f0c98a:stitch=0:seed=20261220",
                 "-filter_complex", "[1:v]format=yuva420p,colorchannelmixer=aa=0.22[o];"
                                    "[0:v][o]overlay=shortest=1,format=yuv420p",
                 "-t", "9", "-r", "30", str(clip)])

    still = pics / "quayside.png"
    if not still.exists():
        paint_garden_steps(still)

    bed = pics / "harbour-theme.mp3"
    if not bed.exists():
        _ffmpeg(["-f", "lavfi", "-i", "sine=frequency=220:duration=9",
                 "-f", "lavfi", "-i", "sine=frequency=330:duration=9",
                 "-filter_complex", "[0:a][1:a]amix=inputs=2,volume=0.4",
                 "-b:a", "96k", str(bed)])
    return clip, still, bed


def _clip(cid, src, kind, name, start, dur, **over):
    """One timeline clip in MOVIEeditor's own shape.

    Mirrors movie.py's new_clip() -- every key it writes, because _open_path
    only checks `format` and then hands the dict straight to the timeline, so a
    missing key is a KeyError in a paint event rather than a refusal to open.
    """
    c = {
        "id": cid, "src": src, "kind": kind, "name": name,
        "start": float(start), "dur": float(dur), "in": 0.0, "src_dur": float(dur),
        "volume": 1.0, "pan": 0.0, "fade_in": 0.0, "fade_out": 0.0,
        "audio_fx": [], "transition": {"type": "none", "dur": 1.0},
        "kenburns": None, "chroma": None, "opacity": 1.0, "opacity_to": None,
        "speed": 1.0, "adjust": None, "effect": "none", "effects": [], "rotate": 0.0,
        "crop": None, "transform": None, "transform3d": None, "blend": "normal",
        "mask": None, "pip": None, "color": "#3366cc", "cg": None, "reverse": False,
        "freeze": None, "keyframes": None, "text": None,
    }
    c.update(over)
    return c


def movie_project(home: Path, path: Path):
    clip, still, bed = movie_media(home)
    title = _clip("t1a2b3c4", None, "text", "Title", 0.0, 3.0,
                  text={"content": "Summer trip", "size": 72, "color": "#ffffff",
                        "bg": "#000000", "x": "center", "y": "center", "box": False,
                        "bold": True, "italic": False, "outline": 0, "anim": "fade",
                        "scroll": "none", "scroll_speed": 0},
                  fade_out=0.6)
    proj = {
        "format": "justamovie1", "version": "1.17-01",
        "width": 1280, "height": 720, "fps": 30,
        "tracks": [
            {"id": "V2", "kind": "video", "name": "Overlay", "clips": [title]},
            {"id": "V1", "kind": "video", "name": "Video", "clips": [
                _clip("c1d2e3f4", str(clip), "video", clip.name, 0.0, 9.0,
                      fade_in=0.5),
                _clip("c5d6e7f8", str(still), "image", still.name, 9.0, 4.0,
                      transition={"type": "crossfade", "dur": 1.0},
                      kenburns={"zoom": 1.12, "x": 0.5, "y": 0.45}),
            ]},
            {"id": "A1", "kind": "audio", "name": "Audio", "clips": [
                _clip("a1b2c3d4", str(bed), "audio", bed.name, 0.0, 9.0,
                      volume=0.5, fade_out=1.5),
            ]},
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(proj, indent=1))
    return path


# ----------------------------------------------- PAGEdesigner and WEBcreator


def _load_app(name: str, path: Path):
    """Import one of the apps as a module, for its own document code.

    These two documents are built by calling what the Startup Assistant calls
    -- `tpl_blank` + `mk` over a `page_templates` entry for PAGEdesigner, and a
    `TEMPLATES` builder for WEBcreator -- rather than by writing their JSON out
    of this file. A document shape hand-rolled here would be a second,
    unversioned implementation of a format that already has one, and it would
    go stale the first time either app added a key.

    Importing is enough: both guard `main()` behind `__name__`, and nothing at
    module level needs a QApplication. Qt is needed, though -- `mk()` builds
    QFont/QColor-bearing defaults -- so the caller runs offscreen.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _write_site(app, site, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(
        {"app": app.APP, "version": app.VERSION, "site": site}))
    return path


def page_document(path: Path, template: str):
    pc = _load_app("pagecreator", ROOT / "apps/pagecreator/pagecreator.py")
    pt = _load_app("page_templates", ROOT / "apps/pagecreator/page_templates.py")
    tpl = next((t for t in pt.TEMPLATES() if t["name"] == template), None)
    if tpl is None:
        names = ", ".join(sorted(t["name"] for t in pt.TEMPLATES()))
        raise SystemExit(f"no PAGEdesigner template named {template!r}; have: {names}")
    site = pc.tpl_blank(tpl["name"], tpl["w"], tpl["h"])
    site["pages"][0]["title"] = tpl["name"]
    site["pages"][0]["objects"] = [
        pc.mk(ty, x, y, w, h, **props) for (ty, x, y, w, h, props) in tpl["objs"]]
    return _write_site(pc, site, path)


def web_document(path: Path, template: str):
    wc = _load_app("webcreator", ROOT / "apps/webcreator/webcreator.py")
    build_site = next((fn for name, _tag, fn in wc.TEMPLATES if name == template), None)
    if build_site is None:
        names = ", ".join(name for name, _t, _f in wc.TEMPLATES)
        raise SystemExit(f"no WEBcreator template named {template!r}; have: {names}")
    return _write_site(wc, build_site(), path)


# ----------------------------------------------------------------- build


@contextlib.contextmanager
def _settled_ids(seed: int = 20261220):
    """`uuid.uuid4` made a function of `seed` for the length of a build.

    Every object both apps put in a document gets its id from
    `uuid.uuid4().hex[:8]` -- `apps/webcreator/webcreator.py` line 3512 and
    `apps/pagecreator/pagecreator.py` line 3652 -- so two builds of
    `harbour-studio.webc` from one commit differ in every id in the file, and
    the four `.pagc` documents the same way. uuid4 draws from
    `os.urandom` and so cannot be seeded; replacing it for the duration is the
    way to hold it still, and these ids are the app's internal handles, not
    anything the reader of a document sees.

    It does NOT reach the pixels, and that was measured rather than assumed:
    two farms built with different seeds, so every id in
    `harbour-studio.webc` differs, photographed through the same shooter, came
    back **byte-identical**. `refresh_assets()` walks `site['assets']` in
    insertion order, not id order, so nothing on screen is keyed to these.

    It is held constant anyway, for the one reason that survives that result:
    without it, two builds of the farm differ in every id in four documents, and
    anybody diffing two farms to find out why a shot moved has to read past that
    noise first. This run spent a chunk of JAN-837 doing exactly that before the
    seed test ruled it out. Fixing it costs ten lines and retires the question.

    Patched on the `uuid` module rather than in the apps: both reach it through
    the one module object, and the apps are not the thing with a reproducibility
    requirement. 20261220 is the card's date and only being constant matters.

    `recents.json`'s `time.time()` below is deliberately NOT frozen. It is
    nondeterministic in the same way and does not reach any of the four shots --
    `shot-hub.png` is the one that renders those rows and it has come back
    byte-identical on every run of this fix -- and a pinned epoch would make the
    launcher's own relative-time labels drift as the wall clock left it behind,
    which would be a worse kind of unreproducible: one that needs a calendar
    rather than a second run to see.
    """
    rng = random.Random(seed)
    real = uuid.uuid4
    uuid.uuid4 = lambda: uuid.UUID(int=rng.getrandbits(128), version=4)
    try:
        yield
    finally:
        uuid.uuid4 = real


def build(home: Path):
    with _settled_ids():
        return _build(home)


def _build(home: Path):
    paint_harbour_sunset(home / DOCS["paint"])
    paint_garden_steps(home / "Pictures/just a.../garden-steps.png")
    movie_project(home, home / DOCS["movie"])
    page_document(home / DOCS["pagecreator"], "Café menu")
    web_document(home / DOCS["webcreator"], "Harbour")

    for rel, app, template in FILLER:
        p = home / rel
        if p.exists():
            continue
        (page_document if app == "pagecreator" else web_document)(p, template)

    # The launcher reads this file and shows the rows whose paths exist. Written
    # newest-first with descending timestamps so the order on screen is the
    # order here rather than whatever the dict happened to iterate as.
    recents = home / ".local/share/justapps/recents.json"
    recents.parent.mkdir(parents=True, exist_ok=True)
    now = int(time.time())
    recents.write_text(json.dumps(
        [{"app": app, "path": str(home / rel), "t": now - i * 1800}
         for i, (app, rel) in enumerate(RECENTS)]))
    return home


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--into", type=Path, help="the farm home to build into")
    ap.add_argument("--path", metavar="KEY",
                    help="print the path of one document instead of building")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args(argv)

    if args.list:
        for key, rel in DOCS.items():
            print(f"{key:<10} {rel}")
        return 0
    if not args.into:
        ap.error("--into is required")
    if args.path:
        rel = DOCS.get(args.path)
        if not rel:
            print(f"no such document: {args.path}", file=sys.stderr)
            return 2
        print(args.into / rel)
        return 0
    build(args.into)
    print(f"demo documents built under {args.into}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
