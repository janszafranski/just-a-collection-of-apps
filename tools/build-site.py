#!/usr/bin/env python3
"""Build docs/ — the site at janszafranski.github.io/just-a-collection-of-apps.

Everything on the site is generated from the apps themselves. The template
pictures are not screenshots and not anybody else's artwork: each one is the
home page *just a... WEBcreator* actually builds when you pick that template,
rendered by the app's own painting code through PySide6.

    python3 tools/build-site.py            # docs/
    python3 tools/build-site.py --fast     # skip the 92 renders

Needs pyside6. Runs headless.
"""

from __future__ import annotations

import argparse
import html
import importlib.util
import json
import os
import pwd
import shutil
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_features import FEATURES, NATIVE_FEATURES  # noqa: E402  per-app feature catalogues

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "apps" / "webcreator" / "webcreator.py"
DOCS = ROOT / "docs"
SITE = "just a... CREATORsuite"
BASE = "https://janszafranski.github.io/just-a-collection-of-apps/"  # trailing slash
AUTHOR = "Jan Szafranski"
REPO = "https://github.com/janszafranski/just-a-collection-of-apps"
OG_DEFAULT = "assets/shot-hub.png"

# One-line, plain-text SEO descriptions (≈155 chars) keyed by page slug.
DESC = {
    "index.html": "A small family of simple, familiar creative apps for Linux — website designer, "
        "print & PDF, photo editor and vector drawing. Ground-up recreations you already know how "
        "to use. No subscription, no cloud.",
    "creatorsuite.html": "CREATORsuite: the launcher and file hub for the just a… creative apps on "
        "Linux — your apps on one side, everything you have made on the other.",
    "webcreator.html": "Design a website by laying pages out and publish plain HTML, on Linux — a "
        "ground-up recreation in the spirit of WebPlus, starting from 92 templates. Saves .webc.",
    "pagedesigner.html": "Lay out print documents and newsletters page by page and export a vector "
        "PDF, on Linux and Windows — text that flows between columns, master pages and guides. Saves .pagc.",
    "paintcanvas.html": "A layer-based photo and image editor for Linux — paint, retouch, "
        "adjustments and filters, in the spirit of PhotoPlus. Saves PNG and JPEG.",
    "graphicartist.html": "A vector drawing editor for Linux and Windows — shapes, freehand, a QuickShapes gallery "
        "and effects — saved as editable, scalable SVG.",
    "movieeditor.html": "A home-video editor for Linux — a multi-track timeline with trimming, "
        "transitions, titles, slow-motion, picture-in-picture and chroma key, in the spirit of "
        "MoviePlus. Renders an MP4 with ffmpeg.",
}
# schema.org applicationCategory per slug.
CATEGORY = {
    "creatorsuite.html": "UtilitiesApplication", "webcreator.html": "DesignApplication",
    "pagedesigner.html": "DesignApplication", "paintcanvas.html": "DesignApplication",
    "graphicartist.html": "DesignApplication",
    "movieeditor.html": "MultimediaApplication",
}
# Pages that have been renamed. The old URL stays on the site as a redirect so
# nothing that already links to it breaks; it is kept out of the sitemap and
# marked noindex so search engines settle on the new address. DRAW has carried
# four addresses, so every one of the old ones points straight at the current
# page rather than chaining drawmaster -> graphicsartist -> graphicartist: a
# reader on the oldest link should arrive in one hop, and a chain of
# meta-refreshes is a page that visibly flickers through two stale titles.
REDIRECTS = {"drawmaster.html": "graphicartist.html",
             "graphicsartist.html": "graphicartist.html",
             "drawartist.html": "graphicartist.html"}

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def load_app():
    spec = importlib.util.spec_from_file_location("webcreator", APP)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["webcreator"] = mod
    spec.loader.exec_module(mod)
    return mod


CSS = """
:root {
  color-scheme: light dark;
  --bg: #ffffff; --fg: #1b1d1f; --mute: #5c6368;
  --line: #e2e5e8; --card: #f7f8f9; --accent: #1d6f63;
}
@media (prefers-color-scheme: dark) {
  :root { --bg: #15181a; --fg: #e8eaec; --mute: #9aa3a9;
          --line: #2a2f33; --card: #1c2023; --accent: #6fc3b4; }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font: 16px/1.6
       system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", sans-serif; }
.wrap { max-width: 1120px; margin: 0 auto; padding: 0 24px 72px; }
header.top { border-bottom: 1px solid var(--line); margin-bottom: 40px; }
header.top .wrap { padding-top: 28px; padding-bottom: 28px; }
h1 { font-size: 2.1rem; margin: 0 0 .2em; letter-spacing: -.01em; }
h2 { font-size: 1.4rem; margin: 2.4em 0 .6em; }
h3 { font-size: 1.05rem; margin: 0 0 .3em; }
a { color: var(--accent); }
p { max-width: 70ch; }
.lede { font-size: 1.12rem; color: var(--fg); }
.mute { color: var(--mute); }
.small { font-size: .88rem; }
nav.crumbs { font-size: .9rem; margin-bottom: 1rem; }
img.shot { width: 100%; border: 1px solid var(--line); border-radius: 8px;
           display: block; margin: 1.5rem 0; }
table { border-collapse: collapse; width: 100%; margin: 1rem 0; }
th, td { text-align: left; padding: .55rem .7rem; border-bottom: 1px solid var(--line);
         vertical-align: top; }
th { font-size: .82rem; text-transform: uppercase; letter-spacing: .05em; color: var(--mute); }
pre { background: var(--card); border: 1px solid var(--line); border-radius: 8px;
      padding: 14px 16px; overflow-x: auto; font-size: .9rem; }
code { font-family: ui-monospace, "JetBrains Mono", Menlo, monospace; font-size: .92em; }
.apps { display: grid; gap: 20px; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); }
.app { border: 1px solid var(--line); border-radius: 10px; padding: 20px; background: var(--card); }
.filter { position: sticky; top: 0; background: var(--bg); padding: 14px 0 12px;
          border-bottom: 1px solid var(--line); z-index: 2; margin-bottom: 18px; }
.filter input { width: 100%; max-width: 420px; padding: 9px 12px; font: inherit;
                border: 1px solid var(--line); border-radius: 7px;
                background: var(--card); color: var(--fg); }
.grid { display: grid; gap: 18px; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); }
.tile { border: 1px solid var(--line); border-radius: 9px; overflow: hidden;
        background: var(--card); display: flex; flex-direction: column; }
.tile img { width: 100%; display: block; border-bottom: 1px solid var(--line);
            background: #fff; }
.tile .body { padding: 11px 13px 13px; }
.tile .name { font-weight: 600; }
.tile .meta { color: var(--mute); font-size: .83rem; margin-top: .15em; }
.tile details { margin-top: .5em; font-size: .85rem; }
.tile summary { cursor: pointer; color: var(--accent); }
.tile ol { margin: .5em 0 0; padding-left: 1.3em; color: var(--mute); }
.swatches { display: flex; gap: 3px; margin-top: .55em; }
.swatches i { width: 14px; height: 14px; border-radius: 3px; display: block;
              border: 1px solid rgba(128,128,128,.35); }
footer { border-top: 1px solid var(--line); margin-top: 56px; padding-top: 20px;
         color: var(--mute); font-size: .88rem; }
.none { color: var(--mute); padding: 2rem 0; display: none; }
"""

FILTER_JS = """
(function () {
  var box = document.getElementById('q'), none = document.getElementById('none');
  if (!box) return;
  var tiles = [].slice.call(document.querySelectorAll('.tile'));
  var heads = [].slice.call(document.querySelectorAll('[data-section]'));
  function run() {
    var q = box.value.trim().toLowerCase(), hits = 0;
    tiles.forEach(function (t) {
      var on = !q || t.dataset.find.indexOf(q) !== -1;
      t.style.display = on ? '' : 'none';
      if (on) hits++;
    });
    heads.forEach(function (h) {
      var live = [].slice.call(document.querySelectorAll(
        '.tile[data-section="' + h.dataset.section + '"]'))
        .some(function (t) { return t.style.display !== 'none'; });
      h.style.display = live ? '' : 'none';
      var g = document.getElementById('g-' + h.dataset.section);
      if (g) g.style.display = live ? '' : 'none';
    });
    none.style.display = hits ? 'none' : 'block';
  }
  box.addEventListener('input', run);
  run();
})();
"""


def _head(title, desc, slug, og_image, jsonld=""):
    """The full <head>: unique title/description, canonical, Open Graph, Twitter,
    favicon and optional JSON-LD structured data."""
    canonical = BASE + ("" if slug == "index.html" else slug)
    og_abs = BASE + (og_image or OG_DEFAULT)
    e = html.escape
    tags = [
        f'<title>{e(title)}</title>',
        f'<meta name="description" content="{e(desc)}">',
        '<meta name="robots" content="index, follow">',
        f'<meta name="author" content="{e(AUTHOR)}">',
        f'<link rel="canonical" href="{e(canonical)}">',
        '<meta name="theme-color" content="#1d6f63">',
        '<link rel="icon" href="assets/icon.png" sizes="any">',
        '<link rel="apple-touch-icon" href="assets/icon.png">',
        '<link rel="stylesheet" href="style.css">',
        '<meta property="og:type" content="website">',
        f'<meta property="og:site_name" content="{e(SITE)}">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(desc)}">',
        f'<meta property="og:url" content="{e(canonical)}">',
        f'<meta property="og:image" content="{e(og_abs)}">',
        '<meta property="og:locale" content="en_GB">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{e(title)}">',
        f'<meta name="twitter:description" content="{e(desc)}">',
        f'<meta name="twitter:image" content="{e(og_abs)}">',
    ]
    if jsonld:
        tags.append(f'<script type="application/ld+json">{jsonld}</script>')
    return "\n".join(tags)


def jsonld_app(name, slug, desc, og_image, os_name="Linux"):
    data = {
        "@context": "https://schema.org", "@type": "SoftwareApplication",
        "name": name, "description": desc,
        "applicationCategory": CATEGORY.get(slug, "DesignApplication"),
        "operatingSystem": os_name, "url": BASE + slug,
        "screenshot": BASE + (og_image or OG_DEFAULT),
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        "author": {"@type": "Person", "name": AUTHOR},
        "isAccessibleForFree": True,
    }
    return json.dumps(data, ensure_ascii=False)


def jsonld_site():
    return json.dumps({
        "@context": "https://schema.org", "@type": "WebSite",
        "name": SITE, "url": BASE, "description": DESC["index.html"],
        "author": {"@type": "Person", "name": AUTHOR},
    }, ensure_ascii=False)


def page(title, body, crumbs="", *, desc=None, slug="index.html",
         og_image=None, jsonld=""):
    if desc is None:
        desc = DESC.get(slug, DESC["index.html"])
    return f"""<!DOCTYPE html>
<html lang="en-GB">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{_head(title, desc, slug, og_image, jsonld)}
<header class="top"><div class="wrap">
<h1><a href="index.html" style="color:inherit;text-decoration:none">{html.escape(SITE)}</a></h1>
<p class="mute" style="margin:0">Simple applications for Linux, each one a ground-up recreation.</p>
</div></header>
<div class="wrap">
{crumbs}
{body}
<footer>Built from the source in
<a href="{REPO}">janszafranski/just-a-collection-of-apps</a>
on {date.today().isoformat()}. Every template picture on this site is rendered
by the app itself.</footer>
</div>
</html>
"""


# Jan's own wording, as he left it in README.md. Kept verbatim on purpose: the
# git page and the front page are meant to say the same thing, and the README is
# the one he edits. If you change it there, change it here.
# (Four typos fixed on 12 Nov 2026 at his request, in both places at once.)
INTRO = """
<p class="lede">Simple applications for people who want to work using old
familiar workflows but don't want to learn a new workflow from a more powerful, but
complex app like the <strong>ARTcraft</strong> ones. Use familiar menus,
toolbars, a page in front of you: open it and get on with the job. No
subscription, no account, no cloud, no tutorial, just save ordinary files to
ordinary folders on your own disk.</p>

<p>Each one is a <strong>ground-up recreation</strong> of an easy-to-use app,
written for Linux. Not a port, nor wrapper, nor fork: new code that borrows the
shape of a retired old app, rather than the thing itself. If you already know
how to do something in one of these popular British apps, you should be able to
do it here without learning anything new &mdash; the same menus in the same
places, the same words for the same jobs, the same order of operations.</p>

<p>The excellent ARTcraft suites do a great deal, and are perfect for familiar
users but for those of us used to apps that are no longer with us, this isn't a
replacement for tools like those of ARTcraft... they are a re-creation of
British alternatives many of us used and brings them back and makes them
quick.</p>

<p class="mute">These are not a replacement for the big suites and not trying to
be. If you need what ARTcraft can do, use ARTcraft.</p>
"""


# Each app: its page, banner, one-line tag, blurb, feature bullets, deps, and an
# optional real screenshot. The site is a card per app plus a page per app.
APPS_META = [
    dict(key="webcreator", slug="webcreator.html", title="WEBcreator",
         banner="banner-webcreator.png", tag="Website designer", ext=".webc",
         blurb="Design a website by laying pages out — drag text, pictures, buttons and "
               "menus where you want them, share the header on a master page, preview in your "
               "browser, and publish plain HTML you can upload anywhere.",
         feats=["Lay pages out freely; master pages for shared headers and menus",
                "Text, pictures, shapes, nav bars (with drop-down submenus), galleries, forms, tables",
                "Character & Paragraph studio tabs; named Styles gallery; Align / Distribute panel",
                "Task Monitor panel flags broken links, missing alt text and oversized images",
                "Panel container objects; per-object custom id / class / CSS / attributes",
                "Multi-stop & transparency gradients; filter effects — reflection, feather, bevel",
                "In-app Cutout Studio to knock out a picture's background; Export as Picture",
                "Image watermarking on publish; cookie-consent banner; analytics / custom head code",
                "Password-protected pages; publish by FTP/FTPS; opens Serif WebPlus .wpp sites",
                "Optional glass look, off until you switch it on: a frosted window on Hyprland "
                "and Windows 11 22H2 or later, with the web page kept solid; the menus join in "
                "where the desktop frosts pop-ups, and the window opens already glass"],
         deps="sudo pacman -S --needed pyside6 python-beautifulsoup4 qt6-webengine"),
    dict(key="pagecreator", slug="pagedesigner.html", title="PAGEdesigner",
         banner="banner-pagecreator.png", tag="Print documents & PDF", ext=".pagc",
         blurb="Design print documents page by page — text frames that flow between columns, "
               "master pages, guides and page numbers — then export a vector PDF.",
         feats=["Text-frame columns, autoflow, AutoFit, overflow link button, baseline grid",
                "Multiple named master pages (A/B/C) with per-page assignment; guides, page numbers",
                "Schemes, Text Styles, Paragraph and Align studio tabs; Space-evenly distribute",
                "CMYK colour mode, named spot colours and a Print/eBook colour intent",
                "Crop by Shift-dragging a picture's handles, or to a selection; decorative picture frames",
                "Pixel tools on pictures: Magic Wand, lassos, Brush, Eraser, Eyedropper, click-to-fill",
                "Layers with Flatten; Text Effects and Curve; Brand Kit, Picture Grid, Resize Publication",
                "Fill & Transparency tools; live colour-scheme switch; Group / Ungroup",
                "Tables with AutoFormats; Calendar wizard, CSV mail merge, My Templates",
                "698 PagePlus X8 publications in the Startup Assistant — business packs, "
                "greeting cards and home packs, each opened for real at its own page size",
                "Vector PDF export with PDF/X-style profiles; eBook export; Export as Picture",
                "Glass, light or dark: the bars and panels frost the desktop behind them while "
                "the page stays solid paper, the menus join in where the desktop frosts pop-ups, "
                "and the window opens already glass — off until you tick View ▸ Appearance ▸ Glass"],
         based="PagePlus",
         grid=dict(dir="page", heading="Start from a template",
                   note="Ready-made designs — posters, flyers, menus, newsletters, business cards, "
                        "certificates, invitations and more. Each one is drawn by the app itself; pick "
                        "one and replace the placeholder text and pictures with your own.",
                   ph="Filter templates by name or category…"),
         # Both pictures are the NATIVE REBUILD since 2026-12-14, taken by
         # `tools/shoot-pagedesigner.sh`. They were `pagecreator` frames from
         # `tools/shoot-site.sh` until then, and that was the whole reason none
         # of JAN-509, -511, -464, -465, -541, -476 or -596 was visible anywhere
         # on this site: the page that would have shown the restyle was
         # photographing the other application. Jan settled which one it should
         # be on JAN-596 -- the rebuild, and this copy to match it -- which is
         # the answer JAN-573 had already given for the drawing app.
         #
         # Both captions describe what is in the frame and nothing beside it.
         # The pair they replaced named a "Layers and Transform" panel the
         # window does not open with and "paper sizes" the assistant does not
         # lead with, which is what happens when a shot is re-taken and the
         # prose under it is not (JAN-537). The pair THEY replaced named "the
         # colour, Pages and Master pages panels", which the rebuild groups
         # differently, and "your recent work one click away", which is a route
         # in the assistant rather than anything in the frame.
         shots_of="The pictures below are the native rebuild — the compiled C++/Qt "
                  "PAGEdesigner described at the foot of this page, which is the one your "
                  "applications menu opens. The Python build that the install lines further "
                  "down give you is the same app in a different coat: two rows of word "
                  "buttons rather than one row of icons, and a light window.",
         gallery=[("shot-page.png", "An event poster on the page — one row of tools above it, the "
                   "tool rail and the Assets browser down the left, and the Pages · Layers · "
                   "Preflight, Character · Paragraph and Colour · Swatches · Line stacks to the "
                   "right of the canvas."),
                  ("shot-page-start.png", "The Startup Assistant: ready-made designs grouped by the "
                   "job — posters and flyers, newsletters and menus, stationery and personal cards — "
                   "each with a live preview at its own page size, and Open, New Publication, My "
                   "Templates and your PagePlus library beside them."),
                  # JAN-1135: glass is the desktop frosting the wallpaper behind
                  # the window, so these two come off Jan's live Hyprland
                  # through shoot-pagedesigner.sh's glass rows, not --screenshot.
                  ("shot-page-glass-dark.png", "Glass, dark: View ▸ Appearance ▸ Glass on. The menu "
                   "bar, the icon bars, the Studio panels and the area round the page are frosted "
                   "over the desktop's wallpaper; the page stays solid paper, and there is no line "
                   "under the icon bar."),
                  ("shot-page-glass-light.png", "Glass, light: the same window with Appearance set to "
                   "Light, where the bars carry near-black text. Menus, pulldowns and tooltips are "
                   "glass too where the desktop frosts pop-ups; dialogs stay solid in both.")],
         # `replaces=True`, unlike the drawing app's: this rebuild has taken
         # the plain menu name over from the Python build and hidden its entry
         # (`./install.sh --replace`, JAN-210). The build lines are its own —
         # one CMake tree at the repository root and no node step — and its
         # Qt6Pdf dependency is why qt6-webengine is in the dependency line
         # where GRAPHICartist has nodejs.
         native=dict(repo="https://github.com/janszafranski/pagedesigner",
                     dir="pagedesigner",
                     label="just a… PAGEdesigner",
                     ancestor="PagePlus X8",
                     binary="build/pagedesigner",
                     build=["cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo",
                            "cmake --build build"],
                     install="./install.sh --replace",
                     restore="./install.sh --restore",
                     replaces=True,
                     # JAN-1110: its guide, synced from the rebuild's docs/guide/.
                     guide="manual/pagedesigner",
                     # JAN-977: built on windows-latest by the repository's own
                     # .github/workflows/windows.yml and smoke-started there.
                     # Pinned to the tag, not releases/latest: the asset name
                     # carries the version, so a /latest/ link to this name
                     # 404s the day the next release goes up, and the size and
                     # version printed beside it are this tag's.
                     linux_only=False,
                     windows=dict(
                         url="https://github.com/janszafranski/pagedesigner/releases/download/"
                             "v2.612-03/PAGEdesigner-2.612-03-windows-x64-setup.exe",
                         version="2.612-03", date="31 Dec 2026", size="58.3 MB",
                         missing="spell check, colour profiles and opening PagePlus "
                                 "(<code>.ppp</code>) files and asset packs"),
                     deps="sudo pacman -S --needed cmake ninja qt6-base qt6-svg "
                          "qt6-webengine jxrlib"),
         deps="sudo pacman -S --needed pyside6 python-beautifulsoup4"),
    dict(key="paint", slug="paintcanvas.html", title="PAINTcanvas",
         banner="banner-paint.png", tag="Photo & image editor", ext=".png / .jpg",
         shot="shot-paint.png",
         blurb="A layer-based image editor — paint and draw, retouch photos, and apply "
               "adjustments and filters — in the spirit of PhotoPlus.",
         feats=["Layers with blend modes (23 of them), opacity, masks, groups and adjustment layers",
                "Editable text layers + Character tab; Histogram, Info (with colour samplers), Brush Tip tabs",
                "Adjust: shadow/highlight, selective colour, vibrance, transfer colour, HSL shift, "
                "curves, levels, threshold, posterize + PhotoFix studio",
                "Live Crop tool (pixel-precise); Filter Gallery and Lens Correction studios",
                "2D layer effects (inner shadow/glow, emboss, outline), Fill layers, Blend Ranges",
                "Retouch: clone, heal, sponge, red-eye, dodge, burn, smudge, blur/sharpen brushes",
                "Studios: Cutout, Warp/Liquify, PhotoFix; panorama & HDR merge; selective focus",
                "Filters (surface blur, add noise, defringe) and drop shadow/glow on transparency",
                "Optional glass look, off until you switch it on: a frosted window on Hyprland "
                "and Windows 11 22H2 or later, with the picture and its grey desk kept solid; the menus join in "
                "where the desktop frosts pop-ups, and the window opens already glass"],
         based="PhotoPlus",
         grid=dict(dir="paint", heading="Adjustments & filters, on one photo",
                   note="The same picture through every adjustment and filter in the app. None of these "
                        "is a stock example — each one is produced by PAINTcanvas's own image code.",
                   ph="Filter effects by name…"),
         gallery=[("shot-paint.png", "Paint and retouch with layers, blend modes and the Adjust and "
                   "Filter menus — the familiar darkroom, on Linux.")],
         deps="sudo pacman -S --needed pyside6 python-pillow python-numpy"),
    dict(key="draw", slug="graphicartist.html", title="GRAPHICartist",
         banner="banner-draw.png", tag="Vector drawing", ext=".svg",
         blurb="A vector editor — shapes, lines, freehand and polylines, a QuickShapes gallery "
               "and drop-shadow/glow effects — saved as scalable SVG it can re-open and keep editing.",
         feats=["Shapes, lines, Bézier pen, B-Spline, freehand, QuickShapes, artistic & frame text",
                "A punch well: drop a transparent PNG on it and punch its shape through a "
                "picture — without converting the picture to curves",
                "Full node editing (add/delete/convert); Blend tool; AutoTrace a bitmap to vectors",
                "Perspective & Envelope (mesh warp); Roughen; Knife; Instant 3D extrude",
                "Brushes, Pressure, Align and Navigator studio tabs; natural-media brush library",
                "Vector Flood Fill and Replicate (grid) tools; Startup Assistant; Hairline strokes",
                "Multi-stop & transparency gradients; filter effects (reflection/feather/bevel)",
                "Insert Picture + Cutout Studio + PhotoLab; character spacing; pinnable panels",
                "Export PNG / vector PDF (PDF/X-style) / Export as Picture; send to PAINTcanvas",
                "Re-opens its own SVGs losslessly — infinitely scalable output",
                "Optional glass look, off until you switch it on: a frosted window on Hyprland "
                "and Windows 11 22H2 or later that opens already glass, with the page kept solid "
                "paper and the menus joining in where the desktop frosts pop-ups"],
         based="DrawPlus",
         grid=dict(dir="draw", heading="The QuickShapes",
                   note="Twenty ready-made shapes, each one drawn by the app itself. Drag a shape onto "
                        "the page, then resize, recolour and add effects.",
                   ph="Filter shapes by name…"),
         # All three are the native rebuild, by `tools/shoot-graphicartist.sh`
         # and JAN-573. The note says so for the same reason PAGEdesigner's
         # does -- see `shots_of` there.
         shots_of="The three pictures below are the native rebuild — the compiled C++/Qt "
                  "GRAPHICartist described at the foot of this page, which is the one your "
                  "applications menu opens. The Python build that the install lines further "
                  "down give you is the same app with a plainer window.",
         gallery=[("shot-draw-illustration.png", "A finished illustration — QuickShapes, a gradient-"
                   "filled star and circle, a Bézier spiral, text running along a curve and flowing "
                   "frame text — with the Colour, Brushes and Layers panels to the right."),
                  ("shot-draw-canvas.png", "A fresh canvas ready to draw — rulers, the tool palette "
                   "down the left and the Colour, Brushes and Layers panels to the right."),
                  ("shot-draw-stencils.png", "The Stencils panel open on a set of frame shapes, with "
                   "the Transparency and Arrange studio tabs — drop a shape and shape it on the page.")],
         # `replaces=True` since 2026-12-13, and the trigger was measured rather
         # than reported: `tools/check-rename-gate.mjs` in that repository reads
         # Gate OPEN at 12 of 12, `origin/main` carries the P9 chain
         # (`jan136-export-overlay` is an ancestor), and on Jan's machine
         # `graphicartist.desktop` is `Name=just a... GRAPHICartist` with
         # `draw.desktop` `NoDisplay=true` — one visible entry, no suffix. The
         # prose this flag turns on says "It is what your applications menu
         # opens now", so publishing it before all three were true was the whole
         # fault JAN-523 was written against.
         #
         # Its undo flag is **not** PAGEdesigner's. This installer's pair is
         # `--replace-draw` / `--restore-draw` (graphicartist/install.sh:67-68);
         # `./install.sh --restore` does not exist in that repository and would
         # send a reader to a command that errors.
         native=dict(repo="https://github.com/janszafranski/graphicartist",
                     dir="graphicartist",
                     label="just a… GRAPHICartist",
                     ancestor="DrawPlus X8",
                     binary="app/build/graphicartist",
                     build=["node tools/build-ui-spec.mjs && node tools/build-tokens.mjs",
                            "cmake -S app -B app/build -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo",
                            "cmake --build app/build"],
                     install="./install.sh --replace-draw",
                     restore="./install.sh --restore-draw",
                     replaces=True,
                     # JAN-976 step 9: the repository's Release v2.612-01. Pinned
                     # to the tag so the size and version printed stay true.
                     # Rebuilt 31 Dec 2026 from graphicartist bd15ad5, the glass
                     # merge, the same commit as the Linux install (JAN-1137).
                     linux_only=False,
                     windows=dict(
                         url="https://github.com/janszafranski/graphicartist/releases/download/"
                             "v2.612-01/graphicartist-windows-x64-setup.exe",
                         version="2.612-01", date="31 Dec 2026", size="24.9 MB"),
                     deps="sudo pacman -S --needed cmake ninja nodejs qt6-base qt6-svg"),
         deps="sudo pacman -S --needed pyside6"),
    dict(key="movie", slug="movieeditor.html", title="MOVIEeditor",
         banner="banner-movie.png", tag="Home-video editor", ext=".movp",
         shot="shot-movie.png",
         blurb="Edit home video on a multi-track timeline — trim and split clips, cross-fade between "
               "shots, add titles, slow-motion, picture-in-picture and chroma key — then render an MP4. "
               "Every format works out of the box: no key, no unlock, no activation, ever.",
         feats=["Multi-track timeline with per-track Mute/Solo/Lock; trim/split, ripple & roll edits",
                "Keyframe/envelope animation of opacity, position, scale, zoom and volume",
                "Transitions, titles (animations, styles, rolling/crawling credits), CG & gradient clips",
                "Ken Burns, picture-in-picture, chroma key, pseudo-3D transforms, clip masks",
                "Adjustments — exposure, shadows/highlights, clarity, vibrance, noise reduction, stabilise",
                "Audio mixer with buses, a live levels meter, EQ/reverb/compressor and auto-ducking",
                "QuickMovie theme gallery, Video groups, Storyboard, markers & chapters, disc authoring",
                "Imports MP4, MOV, AVI, MKV, WebM, WMV, MPG and camcorder AVCHD (MTS/M2TS/TS)",
                "Exports MP4/WebM/MOV/MKV/AVI/MPG with YouTube & Instagram presets — ffmpeg does the work",
                "Every format works out of the box, H.264 and AAC included — no key, no unlock, "
                "no activation, ever",
                "Optional glass look, off until you switch it on: a frosted window on Hyprland "
                "and Windows 11 22H2 or later, with the preview and the clips kept solid; the menus join in "
                "where the desktop frosts pop-ups, and the window opens already glass"],
         based="MoviePlus",
         # Not "a real recording", which the shot it captioned did not show
         # either: that frame had an empty Media bin and a black preview.
         gallery=[("shot-movie.png", "A cut in progress: the Media bin of sample title cards on the "
                   "left, a live preview above the multi-track timeline — video, overlay and audio, "
                   "with fades and a cross-fade drawn on the clips — and the Storyboard view, "
                   "trim/split and transitions a click away.")],
         deps="sudo pacman -S --needed pyside6 ffmpeg"),
]

HUB_META = dict(key="collectionofapps", slug="creatorsuite.html", title="CREATORsuite",
    banner="banner-collectionofapps.png", tag="The launcher & file hub", ext="",
    shot="shot-hub.png",
    blurb="The home for the whole family: a two-pane hub with your apps on the left and "
          "everything you have made on the right — a Recent list and a browser of your "
          "“just a…” folders, so you can jump straight back into a project.",
    feats=["Launch any app, or filter the file list to one app",
           "Recent files across every app, newest first",
           "Import older files you saved before the shared folders existed",
           "Updates each app from GitHub, and installs ones you don't have yet",
           "One place for everything you make"],
    gallery=[("shot-hub.png", "Your apps down one side, everything you have made down the other — "
              "a Recent list and a browser of your “just a…” folders.")],
    deps="sudo pacman -S --needed pyside6")


def _guide_links(n):
    """The rebuild's own User Guide and Quick Start, published beside its page.

    The four files are the ones `guidegen` writes into the rebuild's
    `docs/guide/` and Help ▸ User Guide opens; `tools/sync-pagedesigner-guide.sh`
    copies them under `docs/<guide>/`. This generator only links to them, so the
    copy is whatever was last synced, never a second rendering of the guide."""
    g = n.get("guide")
    if not g:
        return ""
    return f"""
<p class="small mute"><b>The manual, online:</b> the
<a href="{g}/manual.html">User Guide</a> (<a href="{g}/manual.pdf">PDF</a>) and the
<a href="{g}/quickstart.html">Quick Start</a> (<a href="{g}/quickstart.pdf">PDF</a>) &mdash;
the same guide Help &rsaquo; User Guide opens in the application.</p>"""


def _native_block(meta):
    """The C++/Qt rebuild of an app, where one exists.

    It lives in its own repository, so this is a signpost and not an install
    block: there is no clone-and-run line that would work here. Deliberately
    carries no parity figure — the number lives in the other repository's own
    FEATURE-PARITY.md and would go stale here silently, with nothing on this
    side able to notice.

    Every app-specific fact comes out of the `native` dict, because two apps
    have a rebuild now and they do not build the same way: GRAPHICartist has a
    node step and an `-S app -B app/build` tree, PAGEdesigner has neither.
    This function used to read its dict for the repo, label and deps and then
    hardcode everything else, which made it look reusable while being one
    app's story — a second caller would have published a clone-and-build
    recipe that does not build it. Required keys:

      ``repo``      the GitHub URL, without the .git
      ``dir``       the directory `git clone` leaves behind
      ``label``     the menu entry the installer writes, verbatim
      ``deps``      the one-line dependency command for Arch
      ``build``     the build commands, in order, as a list of lines
      ``binary``    what install.sh installs, relative to the checkout
      ``install``   the installer command that actually produces ``label``.
                    Not always a bare ``./install.sh``: PAGEdesigner's plain
                    run installs as "… (rebuild)", and only ``--replace``
                    gives it the name this page quotes, so printing the bare
                    command would be a recipe for a different menu entry than
                    the sentence underneath promises.
      ``restore``   the command that hands the plain menu name back to the
                    Python build. Required under ``replaces=True`` and unused
                    otherwise. **Not a shared string:** PAGEdesigner's
                    installer takes ``--restore`` and GRAPHICartist's takes
                    ``--restore-draw``, and each repository has only its own.
                    This branch hard-coded ``./install.sh --restore`` in three
                    places while PAGEdesigner was the only caller, so the day
                    GRAPHICartist took the name over the page would have named
                    a flag that does not exist in the checkout it had just told
                    the reader to clone -- the undo half of the
                    ``install``-vs-``label`` fault that
                    tools/check-native-blocks.py already catches on the way in.
      ``ancestor``  the Serif application it is faithful to
      ``replaces``  True if it takes the plain menu name over from the Python
                    build, False if it installs alongside it. This decides the
                    heading and five sentences that are flatly untrue under
                    the other answer, so it is not cosmetic -- including which
                    command undoes the install, because under ``True`` there
                    are two of them and ``--uninstall`` is not the one that
                    gives the other build its menu entry back.
      ``linux_only``
                    True while no Windows artifact of the rebuild exists, which
                    adds the paragraph saying so. Both rebuilds are Linux Qt
                    binaries and welcome.html offers a Windows Install button
                    for every app, pointing at the *Python* build's .exe, so
                    without this the page tells a Windows visitor that the
                    rebuild is what he is running (JAN-318). Flip it to False
                    the day there is a Windows build; the check in
                    tools/check-native-blocks.py requires the key either way,
                    because omitting it is the direction that lies.
      ``windows``   required when ``linux_only`` is False: the rebuild's
                    unsigned Windows installer -- ``url``, ``version``,
                    ``date``, ``size``, and optionally ``missing`` (HTML, what
                    the Windows build does not do yet). Emits the Windows
                    download paragraph with the SmartScreen warning.

    The ``replaces=False`` branch was written to reproduce the page this
    function used to emit character for character, so that adding the second
    app provably changed only the second app's page. That no longer holds, on
    purpose: the branch's two "early preview" sentences went stale when
    GRAPHICartist's rebuild finished its phase plan, and are gone. What
    tools/check-native-blocks.py checks is unchanged and has never been the
    byte comparison -- it checks that each block carries its own app's facts
    and no other app's, and that the label it quotes is the one the installer
    command it prints actually produces.
    """
    n = meta.get("native")
    if not n:
        return ""
    e = html.escape
    build = "\n".join(e(line) for line in n["build"])
    if n.get("replaces"):
        status = "&middot; now the one in your menu"
        # Past tense: it is finished, and it is what his menu opens.
        tense = "has been rebuilt"
        # The undo command comes off the dict, like `install` does and for the
        # same reason. These three sentences said `./install.sh --restore`
        # literally while PAGEdesigner was the only app on this branch, and
        # that flag exists in PAGEdesigner's installer and nowhere else:
        # GRAPHICartist's pair is `--replace-draw` / `--restore-draw`
        # (graphicartist/install.sh:67-68). So the day a second app took its
        # menu name over, this branch would have printed, underneath a recipe
        # that clones *that* repository, the one command in the paragraph that
        # errors out -- and the reader following it is a reader who has already
        # decided he wants his old menu entry back. `--restore` is quoted a
        # second time in the reversal's parenthesis, which is why the short
        # flag is derived from the command rather than written out again.
        restore = n["restore"]
        restore_flag = restore.rsplit(" ", 1)[-1]
        standing = (f"""It is what your applications menu
opens now. The Python build on this page is still installed and still runs &mdash; the
rebuild hides its menu entry, it does not remove the app.</p>
<p class="small mute"><b>Changing your mind is one command.</b>
<code>{e(restore)}</code> hands the plain menu name back to the Python build.
""")
        menu_effect = (f"It then takes the menu name <b>{e(n['label'])}</b> over from the\n"
                       "Python build and hides that build's entry")
        # `--uninstall` removes this build's own files and nothing else: it
        # never touches the Python build's .desktop (pagedesigner/install.sh
        # :192-220 -- the only place that line is stripped again is
        # `--restore`, :137; graphicartist/install.sh:546 is the same shape,
        # and stamps who hid the entry so `--restore-draw` can undo exactly
        # that). So naming it as the undo of a sentence whose second half is
        # "and hides that build's entry" sends the reader to a menu with
        # neither app in it, the Python app still installed and still runnable
        # and simply invisible. The undo of hiding is the restore flag; the
        # undo of installing is `--uninstall`, and on this branch they are two
        # different commands.
        reversal = (f"<code>{e(restore)}</code> puts that entry back,\n"
                    "<code>./install.sh --uninstall</code> removes this build (it leaves the\n"
                    f"Python build&rsquo;s entry hidden, so run <code>{e(restore_flag)}</code> "
                    "too if you\nwant it in your menu) and")
    else:
        status = "&middot; installed alongside the Python build"
        # Past tense on this branch too, which makes it the same string in both
        # and is the point: the tense is about whether the rebuild is finished,
        # and `replaces` is about whose name is in the menu. They were conflated
        # while the only rebuild that had finished was also the only one that had
        # taken the name over. Keep the two branches' copy separate even when a
        # line of it agrees, so that the next thing to diverge can.
        tense = "has been rebuilt"
        # This branch used to say "early preview" and that the Python build was
        # "the complete one and the one to use for real work". Both were
        # measured and true when written and both went stale without anything
        # noticing: GRAPHICartist's rebuild reached the end of its phase plan on
        # 2026-12-12 (chapter A ticked through, which is what
        # tools/check-rename-gate.mjs in that repository gates the menu rename
        # on) while this page still called it early and still sent a reader to
        # the other build for real work.
        #
        # What replaces them is deliberately not a better claim in the same
        # shape. No parity figure and no "which one is further on" goes on this
        # page, for the reason the paragraph below already gives: the number
        # lives in the rebuild's own repository and nothing on this side could
        # notice it going stale, which is exactly how the heading above came to
        # read "early preview" for an app that was not. So this branch now
        # states only what `replaces=False` *is* -- two builds installed, the
        # Python one untouched -- and leaves maturity to the linked checklist.
        standing = ("""It installs alongside the Python build above
and is listed separately in the launcher, so trying it costs you nothing.</p>
<p class="small mute"><b>Both builds stay installed.</b> Nothing on this page removes or
replaces the Python build above, and that build is still the one Windows gets. """)
        menu_effect = (f"It then puts the app in your\n"
                       f"menu as <b>{e(n['label'])}</b> and leaves the Python build exactly "
                       "where it is")
        # True here, and the wording this function emitted before there was a
        # second app: nothing but this build's own entry was added, so removing
        # it is the whole reversal.
        reversal = "<code>./install.sh --uninstall</code> reverses it and"
    # Leading newline inside the string, not around the placeholder, so that a
    # rebuild with a Windows build one day emits the page with no blank line
    # where this paragraph used to be.
    platform = ("""
<p class="small mute"><b>Linux only.</b> The rebuild is a compiled Linux program; there is
no Windows build of it. On Windows the <a href="welcome.html">Install button on the
all-the-apps page</a> downloads the Python build described above, and that is the one to
use there &mdash; nothing on this page changes what Windows gets.</p>""").rstrip("\n") \
        if n.get("linux_only") else ""
    w = n.get("windows")
    if w:
        missing = (f" Not in the Windows build yet: {w['missing']}." if w.get("missing") else "")
        platform += f"""
<p class="small mute"><b>On Windows:</b> <a href="{e(w['url'])}">download the installer</a>
(version {e(w['version'])}, {e(w['date'])}, {e(w['size'])}) and run it. It installs for
your user only and needs no administrator rights.{missing}</p>
<p class="small mute"><b>Windows will warn you first.</b> The installer is not code-signed,
so SmartScreen says it does not recognise the app: choose <b>More info</b>, then
<b>Run anyway</b>. The Linux instructions below are not needed on Windows.</p>"""
    return f"""
<h2>The native rebuild <span class="mute small" style="font-weight:400">{status}</span></h2>
<p class="small mute">{e(meta['title'])} {tense} from scratch as a native
C++/Qt application &mdash; the same app, compiled, with {e(n['ancestor'])}&rsquo;s own menus and
panels rather than an approximation of them. {standing}The rebuild&rsquo;s own
<a href="{n['repo']}/blob/main/docs/FEATURE-PARITY.md">feature-parity checklist</a> is the
honest, current answer on what it does and does not do yet &mdash; it is kept there, beside
the code, rather than copied here where it would quietly go out of date.</p>{_guide_links(n)}{platform}
<pre><code>{e(n['deps'])}
git clone {n['repo']}.git
cd {e(n['dir'])}
{build}
{e(n.get('install', './install.sh'))}</code></pre>
<p class="small mute">Compiled, not interpreted, so unlike the apps above this one has to be
built before it can be installed &mdash; <code>install.sh</code> installs
<code>{e(n['binary'])}</code>, it does not compile it. {menu_effect};
{reversal}
<code>./install.sh --check</code> says whether what is installed matches the checkout.
Source: <a href="{n['repo']}">{e(n['repo'].replace('https://', ''))}</a>.</p>"""


def _install_block(meta):
    return f"""<h2>Install {html.escape(meta['title'])}</h2>
<p class="small mute">Install the dependencies for your distribution, then clone and run the
installer. Nothing needs root except the dependency line.</p>
<p class="small mute">Arch / CachyOS / Manjaro:</p>
<pre><code>{html.escape(meta['deps'])}</code></pre>
<p class="small mute">Then, on any distribution:</p>
<pre><code>git clone https://github.com/janszafranski/just-a-collection-of-apps.git
just-a-collection-of-apps/apps/{meta['key']}/install.sh</code></pre>
<p class="small mute">Only PySide6 is strictly required &mdash; use your distribution's package,
not pip, so the app follows your desktop theme. The installer checks the rest and tells you
what, if anything, is missing. There is an <code>uninstall.sh</code> beside it.</p>"""


def build_index(counts):
    cards = []
    for m in APPS_META:
        feats = "".join(f"<li>{html.escape(f)}</li>" for f in m["feats"][:3])
        cards.append(f"""<div class="app">
  <a href="{m['slug']}"><img src="assets/{m['banner']}" alt="just a… {html.escape(m['title'])}"
     style="width:100%;border-radius:8px;display:block;margin-bottom:12px"></a>
  <h3><a href="{m['slug']}">just a&hellip; {html.escape(m['title'])}</a></h3>
  <p class="mute small" style="margin:.1em 0 .5em">{html.escape(m['tag'])}{' &middot; saves <code>'+html.escape(m['ext'])+'</code>' if m['ext'] else ''}</p>
  <p class="small">{html.escape(m['blurb'])}</p>
  <ul class="small mute" style="margin:.3em 0 .6em;padding-left:1.2em">{feats}</ul>
  <p class="small"><a href="{m['slug']}">Features &amp; install &rsaquo;</a></p>
</div>""")
    hub = HUB_META
    callout = """
<p class="lede" style="border:1px solid var(--line);border-left:4px solid var(--accent);
border-radius:10px;background:var(--card);padding:16px 18px;margin:1.6em 0">
Want the quick tour? <a href="welcome.html"><b>See the whole family &mdash; creative apps and
desktop tools &mdash; on one page &rsaquo;</b></a>
</p>"""
    body = INTRO + callout + f"""
<h2 style="margin-top:1.4em">just a&hellip; {html.escape(hub['title'])} &mdash; the launcher</h2>
<p>{html.escape(hub['blurb'])}</p>
<a href="{hub['slug']}"><img class="shot" src="assets/{hub['shot']}" alt="The CREATORsuite hub"></a>
<p class="small"><a href="{hub['slug']}">About the launcher &amp; how to install it &rsaquo;</a></p>

<h2 style="margin-top:2em">The apps</h2>
<div class="apps">
{''.join(cards)}
</div>

<h2>Install</h2>
<p>Each app installs and updates on its own. Clone once, then run whichever installers you
want &mdash; nothing needs root beyond the dependency line.</p>
<pre><code>git clone https://github.com/janszafranski/just-a-collection-of-apps.git
cd just-a-collection-of-apps
apps/collectionofapps/install.sh   # the launcher / hub
apps/webcreator/install.sh
apps/pagecreator/install.sh
apps/paint/install.sh
apps/draw/install.sh
apps/movie/install.sh</code></pre>
<p class="mute small">Each app checks the repository for a newer version of itself (and the
launcher shows an Update button), and each has an <code>uninstall.sh</code> beside its installer.</p>
"""
    (DOCS / "index.html").write_text(
        page(f"{SITE} — familiar creative apps for Linux", body,
             slug="index.html", og_image=OG_DEFAULT, jsonld=jsonld_site()),
        encoding="utf-8")


def _og_for(m):
    if m.get("gallery"):
        return f"assets/{m['gallery'][0][0]}"
    return f"assets/{m['shot']}" if m.get("shot") else f"assets/{m['banner']}"


GRID_JS = """
(function(){
  var q=document.getElementById('gq'), grid=document.getElementById('ggrid'),
      none=document.getElementById('gnone'), tiles=[].slice.call(grid.children);
  function run(){var v=q.value.trim().toLowerCase(), n=0;
    tiles.forEach(function(t){var m=t.getAttribute('data-text').indexOf(v)>=0;
      t.style.display=m?'':'none'; if(m)n++;});
    none.style.display=n?'none':'block';}
  q.addEventListener('input', run); run();
})();
"""


def _grid_section(m):
    g = m.get("grid")
    if not g:
        return ""
    manifest = DOCS / "assets" / g["dir"] / "manifest.json"
    if not manifest.exists():
        return ""
    import json as _json
    items = _json.loads(manifest.read_text())
    e = html.escape
    tiles = "".join(
        f'<div class="tile" data-text="{e(it["tags"].lower())}">'
        f'<img src="assets/{it["file"]}" alt="{e(it["label"])}" loading="lazy">'
        f'<div class="body"><div class="name">{e(it["label"])}</div>'
        f'<div class="meta">{e(it["meta"])}</div></div></div>'
        for it in items)
    return f"""<h2>{e(g['heading'])} <span class="mute" style="font-weight:400">&middot; {len(items)}</span></h2>
<p class="small mute">{e(g['note'])}</p>
<div class="filter"><input id="gq" type="search" placeholder="{e(g['ph'])}" autocomplete="off"></div>
<p class="none" id="gnone">Nothing matches that.</p>
<div class="grid" id="ggrid">{tiles}</div>
<script>{GRID_JS}</script>
"""


def _app_body(m):
    e = html.escape
    based = (f'<p class="mute" style="margin:-.3em 0 1em">A ground-up recreation in the spirit of '
             f'Serif&rsquo;s <b>{e(m["based"])}</b> &mdash; the same menus, in the same places.</p>'
             if m.get("based") else "")
    gallery = ""
    for img, cap in m.get("gallery", []):
        gallery += (f'<figure style="margin:0 0 1.8em"><img class="shot" style="margin-bottom:.5em" '
                    f'src="assets/{img}" alt="{e(cap)}">'
                    f'<figcaption class="mute small">{e(cap)}</figcaption></figure>\n')
    feats = "".join(f"<li>{e(f)}</li>" for f in m["feats"])
    # The hub page leads with its screenshot (right under the banner); every other app
    # keeps the shot in an 'A closer look' section lower down.
    is_hub = (m.get("key") == "collectionofapps")
    hero = ""
    if is_hub and m.get("gallery"):
        img, cap = m["gallery"][0]
        hero = (f'<figure style="margin:.3em 0 1.6em"><img class="shot" style="margin-bottom:.5em" '
                f'src="assets/{img}" alt="{e(cap)}"><figcaption class="mute small">{e(cap)}</figcaption></figure>\n')
    # Which of the two builds the pictures are of, said out loud.
    #
    # Both apps that have a rebuild now show the REBUILD in "A closer look"
    # while "Install <app>" directly below still installs the Python one, and a
    # reader with no way of telling them apart would reasonably take the
    # pictures for pictures of the thing the install line gives them. They are
    # not: the rebuild's menu bar, chrome and panels are all different. GRAPHIC-
    # artist's page has had that gap since JAN-573 and PAGEdesigner's since
    # JAN-596; one line closes both. Only set where a `native=` block exists to
    # explain it -- the other five apps have one build and need no note.
    shots_note = (f'<p class="mute small" style="margin:-.6em 0 1.4em">{e(m["shots_of"])}</p>\n'
                  if m.get("shots_of") else "")
    tour = "" if is_hub else (f"<h2>A closer look</h2>\n{shots_note}{gallery}" if gallery else "")
    return f"""<nav class="crumbs mute"><a href="index.html">{e(SITE)}</a> &rsaquo; just a&hellip; {e(m['title'])}</nav>
<h2 style="margin-top:0">just a&hellip; {e(m['title'])}</h2>
<img class="shot" src="assets/{m['banner']}" alt="just a… {e(m['title'])}">
{hero}{based}
<p class="lede">{e(m['blurb'])}</p>
{tour}
{_grid_section(m)}
<h2>What it does</h2>
<ul>{feats}</ul>
{feature_link(m)}
{_install_block(m)}{_native_block(m)}
<p class="small mute"><a href="index.html">&lsaquo; Back to all the apps</a></p>
"""


def feature_slug(m):
    """The full-feature-list page slug for an app, or None if it has no catalogue."""
    if m["key"] not in FEATURES:
        return None
    return "features-" + m["key"] + ".html"


def feature_link(m, *, cls="small"):
    """A prominent 'Full feature list' link for an app's detail page."""
    slug = feature_slug(m)
    if not slug:
        return ""
    return (f'<p class="{cls}" style="margin:.2em 0 1.4em">'
            f'<a href="{slug}"><b>Full feature list &rarr;</b></a> '
            f'<span class="mute">&mdash; every tool, panel and effect, grouped by category.</span></p>')


def _feature_sections(cats, *, level=2):
    """One heading-and-list per category, with the category's own count beside it.

    ``level`` is 2 on a page with one build on it and 3 where a build's own
    heading has taken the `<h2>`. The stylesheet gives `h3` no top margin
    because its other use is inside a card, so one is set here; at level 2 the
    style attribute is empty and the markup is character for character what
    this function emitted before it took a level at all, which is what keeps
    the four one-build feature pages untouched by the two-build one.
    """
    e = html.escape
    style = ' style="margin:2em 0 .4em"' if level == 3 else ""
    out = []
    for cat, items in cats.items():
        # feature strings may carry HTML entities (&amp; &deg; …) on purpose — emit raw
        lis = "".join(f"<li>{it}</li>" for it in items)
        out.append(
            f'<h{level}{style}>{e(cat)} <span class="mute small" style="font-weight:400">'
            f'&middot; {len(items)}</span></h{level}>\n<ul>{lis}</ul>')
    return "".join(out)


def _not_carried_section(pairs, other):
    """What the other build does and this one does not, with the reason for each.

    The counterpart of a feature list, and the reason a two-build page is worth
    the machinery: both lists are long, so the difference between them is the
    part nobody would find by reading each in turn. Sourced from the rebuild's
    own gap audit, whose rule is that nothing may be lost silently — so an
    entry with no reason settled yet says so here rather than being left out
    until it has one.

    `what` and `why` carry deliberate HTML (`<code>`, `<b>`, a link) for the
    same reason the feature strings do, and are emitted raw.
    """
    items = "".join(f"<li><b>{what}</b> &mdash; {why}</li>" for what, why in pairs)
    return (f'<h3 style="margin:2em 0 .4em">What the {other} does and this one does not '
            f'<span class="mute small" style="font-weight:400">&middot; {len(pairs)}'
            f'</span></h3>\n'
            f'<p class="small mute">Every one of them, because a list of what is missing is '
            f'the half of this comparison that is easy to leave out. Each is either '
            f'deliberate, with the reason, or says where it has got to instead.</p>\n'
            f'<ul>{items}</ul>')


def build_feature_pages():
    """One comprehensive 'Full feature list' page per app, from site_features.

    An app whose C++/Qt rebuild has taken its plain menu name over gets **both**
    builds on the page, one after the other, because the page this one is linked
    from installs both and either can be the one in the menu —
    `site_features.NATIVE_FEATURES` carries that reasoning at length. Every
    other app gets the single list it always got, emitted byte for byte as
    before.
    """
    by_key = {m["key"]: m for m in APPS_META + [HUB_META]}
    for key, cats in FEATURES.items():
        m = by_key.get(key)
        if not m:
            continue
        e = html.escape
        total = sum(len(v) for v in cats.values())
        based = (f' &mdash; in the spirit of Serif&rsquo;s <b>{e(m["based"])}</b>'
                 if m.get("based") else "")
        native = NATIVE_FEATURES.get(key)
        if native:
            ntotal = sum(len(v) for v in native["cats"].values())
            counts = (f'The native rebuild: {ntotal} features in {len(native["cats"])} groups. '
                      f'The Python build: {total} in {len(cats)}.')
            lede = (f'<p class="lede">Everything {e(m["title"])} can do{based}. There are two '
                    f'builds of it and this page lists both, grouped by category.\n'
                    f'<span class="mute">{counts}</span></p>')
            sections = f"""<p class="small"><a href="#rebuild">The native rebuild</a>
&middot; <a href="#python">The Python build</a></p>
<h2 id="rebuild">The native rebuild <span class="mute small"
style="font-weight:400">&middot; the one in your menu</span></h2>
<p class="small mute">{native['note']}</p>
{_feature_sections(native['cats'], level=3)}
{_not_carried_section(native['not_carried'], "Python build")}
<h2 id="python">The Python build <span class="mute small"
style="font-weight:400">&middot; still installed</span></h2>
<p class="small mute">{native['python_note']}</p>
{_feature_sections(cats, level=3)}"""
            desc = (f"The complete feature list for just a… {m['title']}, both builds: "
                    f"{ntotal} in the native C++/Qt rebuild and {total} in the Python build, "
                    f"grouped by category.")
        else:
            lede = (f'<p class="lede">Everything {e(m["title"])} can do{based}, grouped by '
                    f'category.\n<span class="mute">{total} features in {len(cats)} groups.'
                    f'</span></p>')
            sections = _feature_sections(cats)
            desc = (f"The complete feature list for just a… {m['title']}: {total} tools, panels, "
                    f"effects and export options, grouped by category.")
        body = f"""<nav class="crumbs mute"><a href="index.html">{e(SITE)}</a> &rsaquo;
<a href="{m['slug']}">just a&hellip; {e(m['title'])}</a> &rsaquo; Full feature list</nav>
<h2 style="margin-top:0">just a&hellip; {e(m['title'])} &mdash; full feature list</h2>
{lede}
<p class="small"><a href="{m['slug']}">&lsaquo; Back to the {e(m['title'])} page</a></p>
{sections}
<p class="small mute" style="margin-top:2em"><a href="{m['slug']}">&lsaquo; Back to the
{e(m['title'])} page</a> &middot; <a href="index.html">all the apps</a></p>"""
        slug = feature_slug(m)
        name = f"just a... {m['title']} — full feature list"
        (DOCS / slug).write_text(
            page(name, body, slug=slug, og_image=_og_for(m), desc=desc),
            encoding="utf-8")


def build_app_pages(counts):
    for m in APPS_META + [HUB_META]:
        if m["key"] == "webcreator":
            continue   # WEBcreator's own rich page (templates gallery) is built separately
        name = f"just a... {m['title']}"
        og = _og_for(m)
        desc = DESC.get(m["slug"], m["blurb"])
        (DOCS / m["slug"]).write_text(
            page(name, _app_body(m), slug=m["slug"], og_image=og, desc=desc,
                 jsonld=jsonld_app(name, m["slug"], desc, og,
                                   "Linux, Windows" if (m.get("native") or {}).get("windows")
                                   else "Linux")),
            encoding="utf-8")


def build_redirects():
    """Keep renamed URLs alive.

    GitHub Pages serves static files only, so a 301 is not available; a
    meta-refresh plus a canonical link to the new page is the standard
    substitute, and the visible line covers anyone with scripting or refresh
    turned off.

    The app's name is read out of APPS_META by the slug being redirected to,
    not written in here: a stub that greets you with the previous rename's
    name is the same bug as the stale page it replaced.
    """
    titles = {m["slug"]: m["title"] for m in APPS_META}
    for old, new in REDIRECTS.items():
        if new not in titles:
            sys.exit(f"redirect target {new} is not an app page")
        # A rename that edits the slug with sed turns the entry for the page
        # being renamed *to* into old == new, and the stub would then be
        # written over the real page. Refuse rather than delete a page.
        if old == new:
            sys.exit(f"redirect {old} points at itself")
        if old in titles:
            sys.exit(f"redirect {old} is a live app page, not an old address")
        name = html.escape(titles[new])
        (DOCS / old).write_text(f"""<!DOCTYPE html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<title>Moved &mdash; just a&hellip; {name}</title>
<meta name="robots" content="noindex, follow">
<link rel="canonical" href="{BASE}{new}">
<meta http-equiv="refresh" content="0; url={new}">
</head>
<body>
<p>This page is now at <a href="{new}">just a&hellip; {name}</a>.</p>
</body>
</html>
""", encoding="utf-8")


SECTIONS = (
    ("ours", "Basic Templates", "Three originals that ship with the app &mdash; "
     "a small business, a community group and a portfolio."),
    ("theme-desktop", "Theme Layouts &mdash; Desktop", "Thirty-two starting points: "
     "a full page tree, three colour schemes of their own, and room to work."),
    ("theme-mobile", "Theme Layouts &mdash; Mobile", "The same thirty-two as "
     "narrow, single-column sites."),
    ("pro-desktop", "Pro Templates &mdash; Desktop", "Seven complete sites rather "
     "than starting points &mdash; longer page trees, deeper structure."),
    ("pro-mobile", "Pro Templates &mdash; Mobile", "The same seven, narrow."),
    ("samples", "Sample Sites", "Eleven more page trees from the same catalogue. "
     "They were sample documents rather than things to start a site from, and "
     "they are here because a page tree is a page tree."),
)

SECTION_OF = {
    ("Theme Layouts", "Desktop Websites"): "theme-desktop",
    ("Theme Layouts", "Mobile Websites"): "theme-mobile",
    ("WebPlus X8 Pro Templates", "Desktop Websites"): "pro-desktop",
    ("WebPlus X8 Pro Templates", "Mobile Websites"): "pro-mobile",
}


def render_previews(wc, fast):
    """One JPEG per template: the home page the app actually builds."""
    out = DOCS / "previews"
    out.mkdir(parents=True, exist_ok=True)
    tiles = []

    def shot(site, key):
        name = f"{key}.jpg"
        if not fast:
            img = wc.render_page_image(site, site['pages'][0], 460,
                                       crop=int(site['width'] * 1.5))
            img.save(str(out / name), "JPG", 84)
        return name

    for i, (nm, kind, fn) in enumerate(wc.TEMPLATES):
        site = fn()
        key = "ours-" + nm.lower()
        tiles.append(dict(section="ours", name=nm, sub=kind, key=key,
                          picture=shot(site, key), scheme="", colours=site['palette'],
                          pages=[p['title'] for p in site['pages']]))

    for row in wc.serif_catalogue().get("templates", []):
        section = SECTION_OF.get((row["category"], row["surface"]), "samples")
        site = wc.serif_site(row)
        scheme = site["serif"]["scheme"]
        cols = wc.serif_catalogue()["schemes"].get(scheme, [])
        tiles.append(dict(
            section=section, name=row["name"],
            sub=f"{len(row['pages'])} pages · {row['surface'] or row['category']}",
            key=row["key"], picture=shot(site, row["key"]), scheme=scheme,
            colours=list(dict.fromkeys(cols))[:8],
            pages=[p["name"] for p in wc.serif_pages(row)]))
        print(f"   {row['key']}", flush=True)
    return tiles


def build_webcreator(tiles):
    by_section = {}
    for t in tiles:
        by_section.setdefault(t["section"], []).append(t)

    chunks = []
    for key, title, blurb in SECTIONS:
        rows = by_section.get(key) or []
        if not rows:
            continue
        chunks.append(f'<h2 data-section="{key}">{title} '
                      f'<span class="mute small">({len(rows)})</span></h2>'
                      f'<p class="mute small" data-section="{key}">{blurb}</p>'
                      f'<div class="grid" id="g-{key}">')
        for t in rows:
            find = " ".join([t["name"], t["sub"], t["scheme"]] + t["pages"]).lower()
            sw = "".join(f'<i style="background:{html.escape(c)}"></i>'
                         for c in (t["colours"] or [])[:8])
            pages = "".join(f"<li>{html.escape(p)}</li>" for p in t["pages"])
            scheme = (f'<div class="meta">{html.escape(t["scheme"])}</div>'
                      if t["scheme"] else "")
            chunks.append(f"""<div class="tile" data-section="{key}" data-find="{html.escape(find)}">
<img src="previews/{html.escape(t['picture'])}" alt="{html.escape(t['name'])} home page" loading="lazy">
<div class="body"><div class="name">{html.escape(t['name'])}</div>
<div class="meta">{html.escape(t['sub'])}</div>{scheme}
<div class="swatches">{sw}</div>
<details><summary>{len(t['pages'])} pages</summary><ol>{pages}</ol></details>
</div></div>""")
        chunks.append("</div>")

    total = len(tiles)
    body = f"""<nav class="crumbs mute"><a href="index.html">{html.escape(SITE)}</a> &rsaquo; just a&hellip; WEBcreator</nav>
<h2 style="margin-top:0">just a&hellip; WEBcreator</h2>
<p class="lede">A desktop website designer for Linux. Lay pages out freely, put
the header and the menu on a master page so every page shares them, preview in
your browser, and publish plain HTML to a folder you can upload anywhere.</p>
<p>It is a <strong>ground-up recreation</strong> of the easy end of a desktop web
designer: menus where you expect them, a toolbar, a page in front of you, and a
Site tree down the side. If you have used one of the <strong>ARTcraft</strong>
apps to lay out a page, nothing here should need learning. The powerful,
complicated half &mdash; the parts most people never open &mdash; is not here on
purpose.</p>
<img class="shot" src="assets/screenshot.png" alt="just a... WEBcreator: menu bar, toolbar, tool palette, canvas and the Site tree">

<h2>What it does</h2>
<table>
<tr><th>New site</th><td>From any of {total} templates, or empty, through the Startup Assistant</td></tr>
<tr><th>Pages</th><td>Add, delete, reorder, nest &mdash; the Site tab draws the tree to whatever depth it has</td></tr>
<tr><th>Master pages</th><td>Create, edit and assign per page, so headers and menus are written once</td></tr>
<tr><th>Objects</th><td>Text, pictures, shapes, buttons, navigation bars, tables, forms, embedded HTML &mdash; drag, resize, rotate, align</td></tr>
<tr><th>Publish</th><td>Plain HTML and CSS into a folder, with your own filenames. No build step, nothing to host but files</td></tr>
<tr><th>Opens</th><td>Its own <code>.webc</code> sites, a website folder, and a Serif <strong>WebPlus</strong> <code>.wpp</code> publication &mdash; read-only on your original</td></tr>
<tr><th>Glass</th><td>Optional, and off until you tick View &#9656; Appearance &#9656; Glass: the bars and panels frost the desktop behind them, light or dark, while the web page stays solid. The menus and drop-down lists join in where the desktop frosts pop-ups, and the window opens already glass. On Hyprland, and on Windows 11 22H2 or later</td></tr>
</table>
{feature_link(next(x for x in APPS_META if x['key'] == 'webcreator'))}

<h2>Install</h2>
<p class="small mute">Install the dependencies for your distribution, then clone and run the
installer. Nothing here needs root &mdash; only the dependency line uses <code>sudo</code>.</p>

<h3>Arch / CachyOS / Manjaro</h3>
<pre><code>sudo pacman -S --needed pyside6 python-beautifulsoup4 qt6-webengine</code></pre>

<h3>Debian / Ubuntu / Mint / Pop!_OS</h3>
<pre><code>sudo apt install python3-pyside6.qtwidgets python3-pyside6.qtwebenginewidgets python3-bs4</code></pre>

<details><summary>Other distributions</summary>
<p class="small mute" style="margin-top:.6em">Fedora:</p>
<pre><code>sudo dnf install python3-pyside6 python3-beautifulsoup4</code></pre>
<p class="small mute">openSUSE:</p>
<pre><code>sudo zypper install python3-PySide6 python3-beautifulsoup4</code></pre>
<p class="small mute">Any distro (last resort &mdash; see the note below about pip):</p>
<pre><code>pip install --user pyside6 beautifulsoup4</code></pre>
</details>

<p class="small mute" style="margin-top:1em">Then, on any distro:</p>
<pre><code>git clone https://github.com/janszafranski/just-a-collection-of-apps.git
just-a-collection-of-apps/apps/webcreator/install.sh</code></pre>

<p class="small mute">Only PySide6 is required. <strong>Use your distribution's package, not
pip</strong> &mdash; the pip wheel ships its own Qt, so the app will not pick up your
desktop theme (fonts, colours, dark mode). <code>beautifulsoup4</code> is for
importing a website folder, and the Qt WebEngine package makes such an import match
the original layout. The installer checks for each and tells you what, if anything,
is missing &mdash; it never needs root itself.</p>

<h2 id="templates">{total} templates</h2>
<img class="shot" src="assets/chooser.png" alt="The Startup Assistant: the template tree, a preview, the colour scheme picker and the page tick boxes">
<p>Pick one on the left, pick a colour scheme, untick any pages you don't want,
and open it. Eighty-nine of these follow the page trees of the templates
<strong>Serif WebPlus X8</strong> shipped &mdash; the page names, the filenames
each page publishes as, which page hangs off which, and the colour schemes that
template was drawn in, read off the install disc.</p>
<p><strong>The pictures below are not Serif's.</strong> No artwork, copy or code
of theirs is used or redistributed here. Every picture on this page is the home
page WEBcreator itself builds from that template, drawn by the app in its own
procedural artwork, in that template's first colour scheme. The structure is the
part that was worth recreating; the drawing is ours.</p>

<div class="filter"><input id="q" type="search" placeholder="Filter {total} templates by name, page or colour scheme&hellip;" autocomplete="off"></div>
<p class="none" id="none">Nothing matches that.</p>
{''.join(chunks)}
<script>{FILTER_JS}</script>
"""
    wc_name, wc_slug, wc_og = "just a... WEBcreator", "webcreator.html", "assets/screenshot.png"
    wc_desc = DESC[wc_slug]
    (DOCS / "webcreator.html").write_text(
        page(wc_name, body, slug=wc_slug, og_image=wc_og, desc=wc_desc,
             jsonld=jsonld_app(wc_name, wc_slug, wc_desc, wc_og)),
        encoding="utf-8")


def session_scheme_path(wc):
    """Where the desktop's scheme really is, from a process that is not his.

    `wc.theme_scheme_path()` resolves through $XDG_STATE_HOME / $HOME, which is
    right inside a launched app and wrong here: this script is very often run by
    an agent, and an agent run rewrites HOME to a /tmp sandbox that holds no
    scheme at all. The lookup then finds nothing, `theme_resolve()` answers
    ('light', 'qt'), and the grab below is a Fusion #efefef dialog -- which is
    exactly what `docs/assets/chooser.png` had been since 2 Dec while every
    other shot on the site was dark (JAN-451).

    So: the app's own answer first, because JUSTA_SCHEME_FILE and a real
    XDG_STATE_HOME are both deliberate and `tools/check-theme.py --live` drives
    this path from a fixture. Only when that names nothing that exists does this
    fall through to the real home from the passwd database -- the same rule
    `tools/xdg-session-paths.sh` uses, and for the same reason.
    """
    asked = Path(wc.theme_scheme_path())
    if asked.exists():
        return asked
    real_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    return real_home / ".local" / "state" / "caelestia" / "scheme.json"


def grab_chooser(wc):
    """A real screenshot of the Startup Assistant, taken off-screen.

    Wearing the desktop's palette, which is the part that is easy to miss. The
    dialog is built here against a bare QApplication, and the suite's palette is
    installed by `theme_follow_desktop()` in each app's own main() -- which this
    script never calls. The palette is therefore set directly and put back
    afterwards: the 92 template previews are rendered after this returns, they
    are checked byte-for-byte by `tools/check-site-fresh.py`, and a palette left
    behind here would be a palette they were rendered under.
    """
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QPalette
    from PySide6.QtWidgets import QApplication, QTreeWidgetItemIterator
    app = QApplication.instance()
    scheme = wc.theme_read_scheme(str(session_scheme_path(wc)))
    pal = wc.theme_palette_from_scheme(scheme) if scheme is not None else None
    if pal is None:
        print("chooser.png: no desktop scheme found — the dialog will be "
              "photographed in Qt's own palette, not his", file=sys.stderr)
    was = QPalette(app.palette())
    try:
        if pal is not None:
            polarity = wc.theme_polarity(pal.color(QPalette.Window))
            app.setPalette(pal)
            try:
                QGuiApplication.styleHints().setColorScheme(
                    Qt.ColorScheme.Dark if polarity == "dark" else Qt.ColorScheme.Light)
            except (AttributeError, RuntimeError):
                pass                        # a hint, and a no-op on some platforms
        win = wc.MainWindow()
        dlg = wc.StartupAssistant(win)
        dlg.setAttribute(Qt.WA_DontShowOnScreen, True)
        dlg.resize(1040, 660)
        dlg.show()
        it = QTreeWidgetItemIterator(dlg.ttree)
        while it.value():
            data = it.value().data(0, Qt.UserRole)
            if data and data[0] == "serif" and data[1].endswith("stack-stone"):
                dlg.ttree.setCurrentItem(it.value())
                break
            it += 1
        dlg.show_template()
        (DOCS / "assets").mkdir(parents=True, exist_ok=True)
        dlg.grab().save(str(DOCS / "assets" / "chooser.png"))
    finally:
        app.setPalette(was)
    # The app's own README shows the same picture.
    shutil.copy2(DOCS / "assets" / "chooser.png",
                 ROOT / "apps" / "webcreator" / "assets" / "chooser.png")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fast", action="store_true",
                    help="rewrite the HTML without re-rendering the previews")
    args = ap.parse_args(argv)

    from PySide6.QtWidgets import QApplication
    wc = load_app()
    app = QApplication.instance() or QApplication([])

    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / "style.css").write_text(CSS, encoding="utf-8")
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS / "assets").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "apps" / "webcreator" / "assets" / "screenshot.png",
                 DOCS / "assets" / "screenshot.png")
    # favicon: the suite's own 2×2 family icon
    favicon_src = ROOT / "apps" / "collectionofapps" / "icon-256.png"
    if favicon_src.exists():
        shutil.copy2(favicon_src, DOCS / "assets" / "icon.png")
    # each app's banner becomes its card header / page hero
    for key in ("collectionofapps", "webcreator", "pagecreator", "paint", "draw",
                "movie"):
        src = ROOT / "apps" / key / "banner.png"
        if src.exists():
            shutil.copy2(src, DOCS / "assets" / f"banner-{key}.png")
    grab_chooser(wc)

    tiles = render_previews(wc, args.fast)
    counts = {"total": len(tiles)}
    build_index(counts)
    build_app_pages(counts)
    build_webcreator(tiles)
    build_feature_pages()
    build_redirects()

    # sitemap.xml + robots.txt — redirect stubs are left out on purpose
    pages = sorted(p.name for p in DOCS.glob("*.html") if p.name not in REDIRECTS)
    urls = "".join(
        f"  <url><loc>{BASE}{'' if p == 'index.html' else p}</loc>"
        f"<lastmod>{date.today().isoformat()}</lastmod>"
        f"<priority>{'1.0' if p == 'index.html' else '0.7'}</priority></url>\n"
        for p in pages)
    (DOCS / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}</urlset>\n", encoding="utf-8")
    (DOCS / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {BASE}sitemap.xml\n", encoding="utf-8")

    print(f":: {len(tiles)} templates, {len(APPS_META)} app pages, "
          f"{len(FEATURES)} full-feature-list pages, "
          f"{len(pages)} pages + sitemap/robots -> {DOCS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
