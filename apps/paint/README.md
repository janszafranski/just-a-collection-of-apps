# just a... PAINTcanvas

A layer-based photo and image editor for Linux. Open a photograph, straighten
and crop it, fix the exposure, paint and retouch on top of it in a layer stack,
put some text on it, and save a picture. It follows your desktop theme — Plasma
colours, accent, fonts and icons.

<p align="center"><img src="banner.png" alt="just a... PAINTcanvas" width="820"></p>

One of the **[just a... CREATORsuite](../../README.md)** — simple applications
for people who want to do what the excellent **ARTcraft** apps do without
learning everything new, and without needing the powerful, complicated half.
Every one of them is a ground-up recreation rather than a port or a fork.
PAINTcanvas takes its shape from Serif's **PhotoPlus**: the same menus in the
same places, the same words for the same jobs.

## What it is for

**The everyday raster editor: the one you open to work on a picture.** It is
the app for the job that starts "I have a photograph and I want to change it" —
correct it, retouch it, build something on top of it, and get an ordinary
`.png` or `.jpg` back out at the end.

It is deliberately *not* an archive tool. There are two other raster things in
this estate and they do different jobs:

| | What it is for | Reads | Writes |
| --- | --- | --- | --- |
| **just a... PAINTcanvas** (this app) | **Editing a picture today.** The PhotoPlus-shaped editor you work in. | PNG, JPEG, BMP, GIF, WebP, and a pre-X3 PhotoPlus `.Spp` **as its layers** | PNG, JPEG (+ WebP/GIF/BMP on export) — **flattened** |
| **just a PHOTOeditor** (`serif-linux`) | **Getting old work back.** Reads Jan's pre-X3 PhotoPlus `.Spp` files and hands them to Krita as layered OpenRaster. A reader and converter, not an editor. | `.Spp` (pre-X3) | `.ora` |
| **PaintShop Pro for Linux** | **The big photo editor.** Krita rebadged, for the heavy jobs, and it opens `.pspimage` with its layers intact. | `.pspimage`, the usual | its own, layered |

So: PAINTcanvas is where you *do the work*; PHOTOeditor is how you *recover*
work you did twenty years ago and carry on in Krita; PaintShop Pro is what you
reach for when the job is bigger than PAINTcanvas. PAINTcanvas does not read
`.pspimage` and is not meant to — PaintShop Pro already does, properly.

### Opening a PhotoPlus `.Spp`

A pre-X3 PhotoPlus image opens here as a **layer stack** — the layers Serif
saved, with their names and their opacities, not a flattened snapshot (JAN-271).
It is read by the same `serif.photoplus` module PHOTOeditor uses, which travels
with the app in `serif-reader/`; a `serif-linux` checkout is used in preference
where there is one.

Both applications stay installed and a `.spp` keeps opening in whichever one
you had it opening in — installing PAINTcanvas does not take the file type over.
To switch:

```bash
xdg-mime default paint.desktop application/x-serif-photoplus   # or photoeditor.desktop
```

Two honest limits, because they came with the pixels. **PhotoPlus's blend-mode
field has not been found**, so every layer arrives Normal — a document that used
Multiply will look wrong until it is set by hand. And **X3-and-later PhotoPlus
images are not read**: those are the newer SerifXML container and nothing here
opens one yet. PAINTcanvas says which of the two it is hit rather than opening
an empty page.

## What it does

| | |
| --- | --- |
| **Layers** | A full stack: 23 blend modes, opacity, layer masks (and masks from a selection), groups, non-destructive adjustment layers, fill layers (solid / gradient / pattern), editable text layers, blend ranges, and 2D layer effects — drop and inner shadow, outer and inner glow, emboss, pillow emboss, colour fill, outline. |
| **Adjust** | PhotoFix Studio (everything live in one panel), brightness/contrast, levels, curves, hue/saturation, vibrance, channel mixer, colour temperature, colour balance, threshold, posterize, gradient map, shadow/highlight, selective colour, Transfer Colour, HSL add/subtract. |
| **Photo FX** | Bevels and edges, distorts, textures, lens flare, Lens Correction Studio. |
| **Image** | Resize, smart-upscale Enlarge, canvas size, crop to selection, trim transparent border, straighten, rotate and flip, overlays, Place Texture, frames and edges. |
| **Backgrounds** | Cutout Studio and Smart Mask, for taking a subject off its background. |
| **Several photos at once** | Merge Photos to Panorama, and Merge Photos to HDR from a bracketed set. |
| **Out** | Save as PNG or JPEG; **Export…** adds WebP, GIF and BMP with a quality slider and a live size estimate; **Reduce File Size** targets a size or a quality and can use AVIF or WebP. |

## What it does not do yet

**Saving flattens.** `File ▸ Save` composites the whole stack down to one
picture, because PAINTcanvas has no document format of its own — a layer
stack, its masks, its groups and its adjustment layers last as long as the
window is open and no longer. Build something up over an evening, save it, and
what comes back tomorrow is the flat result.

This is the one real gap, and it is the next decision rather than a bug: see
**JAN-195** on the board. (For comparison, GRAPHICartist saves `.svg` and can
re-open it and keep editing; PAINTcanvas has nothing equivalent.)

It also has no `uninstall.sh` yet, unlike the other apps.

## Install

`pyside6` is required. Adjustments and filters need `pillow` and `numpy`;
Merge to Panorama and Merge to HDR additionally want `opencv`. Use the distro
packages rather than pip, or the app will not pick up your desktop theme.

**Arch / CachyOS / Manjaro**
```
sudo pacman -S --needed pyside6 python-pillow python-numpy python-opencv
```

**Debian / Ubuntu / Mint / Pop!_OS**
```
sudo apt install python3-pyside6.qtwidgets python3-pil python3-numpy python3-opencv
```

**Fedora**
```
sudo dnf install python3-pyside6 python3-pillow python3-numpy python3-opencv
```

Then, on any distro:
```
bash install.sh
```

If `pyside6` isn't available as a distro package, the installer sets up a
private environment for the app instead. It also pulls in the system pieces Qt
needs on a fresh Mint/Ubuntu (`libxcb-cursor0`, `python3-venv`, `python3-pip`)
so the app actually opens a window.

Then open **just a... PAINTcanvas** from the application menu, or run `paint`.
The installer answers two questions without installing anything:

```bash
bash install.sh --where    # where it would install, and why there
bash install.sh --check    # is what's installed current, and in the right place
```

**Help ▸ User Guide** and **Help ▸ Quick Start** open the bundled guides, and
**Help ▸ Welcome Screen…** brings back the startup assistant. Note that
PAINTcanvas has no **Check for Updates…** item yet, although the suite README
says every app has one — `install.sh --check` is the way to ask for now.
