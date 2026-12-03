#!/usr/bin/env python3
"""Generate a 'just a...' app banner in the house style.

The banner family is a 1200x320 PNG: a bilinear four-corner gradient, the words
'just a...' set small and italic above, and the app name below in two weights --
the first part bold and white, the rest regular and tinted.

Metrics here were measured off the existing banners (banner-draw.png,
banner-pagecreator.png, banner-webcreator.png) so a regenerated banner drops
straight into the set: 'just a...' ink starts at x=150 with its top at y=55, the
name's ink starts at x=164 and sits on a baseline at y=254.

    tools/make-banner.py GRAPHIC artist -o docs/assets/banner-draw.png

Palettes are named per app so the blues, purples and greys stay put.
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFont

# Four-corner gradients, sampled from the banners already in the set.
PALETTES = {
    # just a... DRAWmaster / GRAPHICartist
    "blue": dict(
        tl=(47, 127, 176), tr=(23, 63, 89), bl=(45, 122, 170), br=(21, 58, 82),
        tagline=(167, 195, 213), head=(255, 255, 255), tail=(178, 192, 201),
    ),
    # just a... DRAWartist
    "indigo": dict(
        tl=(43, 108, 150), tr=(24, 55, 86), bl=(41, 103, 145), br=(22, 50, 79),
        tagline=(167, 195, 213), head=(255, 255, 255), tail=(178, 192, 201),
    ),
    # just a... PAINTcanvas
    "violet": dict(
        tl=(122, 79, 176), tr=(58, 38, 89), bl=(117, 76, 170), br=(54, 35, 82),
        tagline=(205, 190, 225), head=(255, 255, 255), tail=(201, 192, 210),
    ),
    # just a... DIGITALartist -- built from its launcher badge colour (#8e5bb0),
    # kept clear of DRAWartist's indigo and PAINTcanvas's violet.
    "orchid": dict(
        tl=(142, 91, 176), tr=(67, 43, 84), bl=(137, 88, 170), br=(63, 40, 78),
        tagline=(212, 194, 228), head=(255, 255, 255), tail=(205, 194, 214),
    ),
    # just a... COLLECTIONofapps (the launcher)
    "slate": dict(
        tl=(38, 42, 50), tr=(61, 67, 77), bl=(38, 42, 50), br=(61, 67, 77),
        tagline=(168, 175, 188), head=(255, 255, 255), tail=(190, 196, 206),
    ),
    # just a... GRAPHICartist -- warm amber, lighter top-left to deep burnt-amber
    # bottom-right, in the same style as the blues. Superseded by 'gold' below;
    # kept because it is what shipped between 2 and 3 December.
    "amber": dict(
        tl=(214, 142, 46), tr=(140, 82, 18), bl=(206, 135, 42), br=(130, 74, 15),
        tagline=(240, 221, 186), head=(255, 255, 255), tail=(243, 220, 184),
    ),
    # just a... GRAPHICartist -- the amber taken yellow (Jan, 3 Dec). Same four
    # corners and the same mostly-horizontal fall as the amber, with the left
    # pair's hue moved from ~33 deg to ~48 deg. The right pair is held nearer
    # the amber's hue and given MORE chroma rather than less: a straight hue
    # rotation of the dark corners lands on olive, which reads as a dirty
    # banner rather than a yellow one. Deep honey instead.
    "gold": dict(
        tl=(232, 186, 46), tr=(158, 104, 8), bl=(224, 178, 42), br=(148, 96, 8),
        tagline=(252, 238, 186), head=(255, 255, 255), tail=(252, 236, 178),
    ),
    # just a... GRAPHICartist -- true orange, lighter top-left to deep burnt-orange.
    "orange": dict(
        tl=(240, 140, 38), tr=(168, 70, 12), bl=(232, 132, 34), br=(156, 62, 10),
        tagline=(250, 222, 190), head=(255, 255, 255), tail=(250, 220, 186),
    ),
}

FONT_DIRS = ["/usr/share/fonts/noto", "/usr/share/fonts/truetype/noto"]
FACES = {"bold": "NotoSans-Bold.ttf", "regular": "NotoSans-Regular.ttf",
         "italic": "NotoSans-Italic.ttf"}

W, H = 1200, 320
TAGLINE = "just a..."
TAGLINE_X, TAGLINE_TOP = 150, 55      # where the italic ink starts
NAME_X, NAME_BASELINE = 164, 254      # where the name's ink starts and sits
NAME_RIGHT_LIMIT = 1150               # PAGEcreator, the longest name in the set
NAME_SIZE_MAX = 149                   # DRAWmaster's size; shrink only to fit


def font_path(face):
    for d in FONT_DIRS:
        p = os.path.join(d, FACES[face])
        if os.path.isfile(p):
            return p
    sys.exit(f"Noto Sans ({FACES[face]}) not found in {FONT_DIRS}")


def gradient(pal):
    """Bilinear blend of the four corner colours, as the originals do it."""
    im = Image.new("RGB", (W, H))
    px = im.load()
    tl, tr, bl, br = pal["tl"], pal["tr"], pal["bl"], pal["br"]
    for y in range(H):
        fy = y / (H - 1)
        left = [tl[i] + (bl[i] - tl[i]) * fy for i in range(3)]
        right = [tr[i] + (br[i] - tr[i]) * fy for i in range(3)]
        for x in range(W):
            fx = x / (W - 1)
            px[x, y] = tuple(round(left[i] + (right[i] - left[i]) * fx) for i in range(3))
    return im


def fit_name_size(head, tail):
    """Largest size at which 'head'+'tail' still clears the right margin."""
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    for size in range(NAME_SIZE_MAX, 59, -1):
        fb = ImageFont.truetype(font_path("bold"), size)
        fr = ImageFont.truetype(font_path("regular"), size)
        width = probe.textlength(head, font=fb) + probe.textlength(tail, font=fr)
        if NAME_X + width <= NAME_RIGHT_LIMIT:
            return size, fb, fr
    sys.exit(f"'{head}{tail}' will not fit the banner at any usable size")


def build(head, tail, palette):
    pal = PALETTES[palette]
    im = gradient(pal)
    d = ImageDraw.Draw(im)

    fi = ImageFont.truetype(font_path("italic"), 53)
    ink = fi.getbbox(TAGLINE)
    d.text((TAGLINE_X - ink[0], TAGLINE_TOP - ink[1]), TAGLINE, font=fi, fill=pal["tagline"])

    size, fb, fr = fit_name_size(head, tail)
    d.text((NAME_X, NAME_BASELINE), head, font=fb, fill=pal["head"], anchor="ls")
    d.text((NAME_X + d.textlength(head, font=fb), NAME_BASELINE), tail,
           font=fr, fill=pal["tail"], anchor="ls")
    return im, size


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("head", help="the bold, white part of the name, e.g. GRAPHIC")
    ap.add_argument("tail", help="the regular, tinted part, e.g. artist")
    ap.add_argument("-p", "--palette", default="blue", choices=sorted(PALETTES),
                    help="gradient and text colours (default: blue)")
    ap.add_argument("-o", "--out", action="append", required=True,
                    help="output PNG; repeat to write the same banner to several paths")
    args = ap.parse_args()

    im, size = build(args.head, args.tail, args.palette)
    for path in args.out:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        im.save(path)
        print(f"wrote {path} ({W}x{H}, name set at {size}px)")


if __name__ == "__main__":
    main()
