#!/usr/bin/env python3
"""Re-inline docs/welcome.html's six app pictures from docs/assets/.

    python3 tools/refresh-welcome-shots.py            # rewrite welcome.html
    python3 tools/refresh-welcome-shots.py --check    # exit 1 if it is stale
    python3 tools/refresh-welcome-shots.py --verbose  # sizes and qualities

Why this exists
---------------
`docs/welcome.html` is the one page under docs/ that `tools/build-site.py` does
not generate -- `check-site-fresh.py` lists it first among the paths it owns
nothing of -- and it carries its pictures as inlined base64 JPEGs rather than as
`<img src="assets/...">`, so it is also the one page no screenshot refresh
reaches. Nothing in the repository connected it to `docs/assets/`, and nothing
could tell it had drifted.

It drifted. Measured 2026-12-14 on JAN-596: the file was last touched on
3 December and its six app pictures were all PRE-RESTYLE -- light Fusion
windows, the old PAGEdesigner with two rows of word buttons and a cream canvas,
the old GRAPHICartist with a grey page -- while every shot the rest of the site
serves had been re-taken on 13 December for JAN-537 and JAN-573. Jan named this
page specifically ("update the website .../welcome.html"), and he was right to:
it is the landing page, so it was the first thing a visitor saw and the last
thing anybody had looked at.

A hand-edit would have fixed the file and left the next refresh in the same
position, so the connection is this script instead. `--check` is the half that
matters -- run it beside `check-site-fresh.py` and the page cannot go quiet
again.

What it does NOT touch
----------------------
The six pictures in the right-hand column (Desktop Manager, Shakefree Mouse,
OpenClaw, the launcher, the cheat-sheet, the desktop icons) are other projects
with no file under `docs/assets/`, so there is nothing here to refresh them
from and they are left exactly as they are. Only the cards in the Creative
column, which are keyed below by the page each one links to.

Size, and the crop
------------------
The pictures that were there ran 37--52 kB each and the page is 890 kB of
base64 as a result; a landing page is the wrong place to double that. Two
things keep it near where it was.

Each picture is first CROPPED to the aspect ratio its own card displays --
`.card .thumb` is `aspect-ratio:16/9` and `.card.lead .thumb` is `16/10`, both
with `object-fit:cover; object-position:top center`. So the browser was
throwing the bottom third of every one of these away at render time, and
inlining it was paying for pixels nobody could see. Cropping here is exactly
what `cover` does, which is why nothing visible changes. If those two CSS rules
change, change `ASPECT` below with them.

Then it is resized to `WIDTH` and encoded at the highest JPEG quality that
still fits `BUDGET`, searching down from 90. The qualities that search lands on
are printed by `--verbose`, and a picture that cannot be made to fit at quality
40 is a failure rather than a silently fat page.

What `--check` compares, and the one way it can be red without being right
--------------------------------------------------------------------------
Bytes: the base64 in the file against the base64 this would write. That is
strict on purpose -- it is the only comparison that catches a screenshot that
was replaced under `docs/assets/` and never re-inlined, which is the whole
fault -- and it inherits JPEG encoding as a dependency, so a Pillow or libjpeg
upgrade can turn it red on a page nobody has touched. `check-site-fresh.py`
makes the same trade for its 92 template previews and its header reasons it
through; the answer is the same here. Re-run without `--check` and commit the
result, after looking at the pictures to be sure that is all it was.
"""
import argparse
import base64
import io
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
WELCOME = ROOT / "docs" / "welcome.html"
ASSETS = ROOT / "docs" / "assets"

WIDTH = 1200
BUDGET = 60 * 1024
LEAD, CARD = 16 / 10, 16 / 9   # the two `aspect-ratio` rules in welcome.html

SITE = "https://janszafranski.github.io/just-a-collection-of-apps/"

# the card's own href -> the picture under docs/assets/, its card's aspect
# ratio, and the alt text.
#
# Keyed by href because that is the only thing in the markup that names which
# application a card is for: the <img> has no class, no id and no filename.
#
# The alt text lives here rather than in the file for the same reason the
# figcaptions live in build-site.py -- a picture that is re-taken and a sentence
# that is not is how the site described a Media bin that was empty (JAN-537).
# GRAPHICartist's said "QuickShapes gallery" over a frame that has not shown the
# gallery since the shots moved to the rebuild on JAN-573.
CARDS = [
    (SITE, "shot-hub.png", LEAD,
     "The CREATORsuite hub — apps on the left, your work on the right"),
    (SITE + "webcreator.html", "screenshot.png", CARD,
     "just a… WEBcreator laying out a web page"),
    (SITE + "pagedesigner.html", "shot-page.png", CARD,
     "just a… PAGEdesigner laying out an event poster"),
    (SITE + "paintcanvas.html", "shot-paint.png", CARD,
     "just a… PAINTcanvas editing an image with layers"),
    (SITE + "graphicartist.html", "shot-draw-illustration.png", CARD,
     "just a… GRAPHICartist with a finished illustration on the page"),
    (SITE + "movieeditor.html", "shot-movie.png", CARD,
     "just a… MOVIEeditor timeline video editor"),
]


def encode(path, aspect, verbose=False):
    """`path` as a base64 JPEG that fits BUDGET, and the quality it took."""
    im = Image.open(path).convert("RGB")
    im = im.crop((0, 0, im.width, min(im.height, round(im.width / aspect))))
    if im.width > WIDTH:
        im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
    for quality in range(90, 39, -5):
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
        if buf.tell() <= BUDGET:
            if verbose:
                print(f"   {path.name}: {im.width}x{im.height}, q{quality}, "
                      f"{buf.tell() / 1024:.0f} kB")
            return base64.b64encode(buf.getvalue()).decode("ascii"), quality
    sys.exit(f"{path.name} will not fit {BUDGET // 1024} kB even at quality 40")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="do not write; exit 1 if welcome.html is not what this would produce")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    text = WELCOME.read_text(encoding="utf-8")
    out = text
    for href, shot, aspect, alt in CARDS:
        path = ASSETS / shot
        if not path.exists():
            sys.exit(f"no such screenshot: {path}")
        # The <img> inside the <a class="thumb"> that links to this page. The
        # ribbon span sits between them on the lead card, so the gap is matched
        # rather than assumed away -- and non-greedily, so a card whose <img>
        # went missing cannot reach forward into the next card's.
        pattern = re.compile(
            r'(<a class="thumb" href="' + re.escape(href) + r'">.*?<img )src="[^"]*" alt="[^"]*"',
            re.S)
        if not pattern.search(out):
            sys.exit(f"no card in welcome.html links to {href}")
        data, _ = encode(path, aspect, args.verbose)
        out = pattern.sub(
            lambda m: f'{m.group(1)}src="data:image/jpeg;base64,{data}" alt="{alt}"',
            out, count=1)

    if out == text:
        print(f"welcome-shots: OK -- {len(CARDS)} pictures match docs/assets/")
        return 0
    if args.check:
        print("welcome-shots: STALE -- docs/welcome.html does not carry the current "
              "docs/assets/ pictures. Run tools/refresh-welcome-shots.py.", file=sys.stderr)
        return 1
    WELCOME.write_text(out, encoding="utf-8")
    print(f"welcome-shots: rewrote {len(CARDS)} pictures in docs/welcome.html "
          f"({len(text) / 1024:.0f} kB -> {len(out) / 1024:.0f} kB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
