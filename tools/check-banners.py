#!/usr/bin/env python3
"""Check every app banner says the right name, once, in the right places.

Three separate banner faults shipped on 2026-12-02 and each one was committed
as a fix:

  * the launcher's *DIGITALartist* row showed a *DRAWartist* banner -- the two
    files were byte-identical;
  * DRAW's banner was "regenerated with the new name" twice and still read
    DRAWmaster both times;
  * the GRAPHICartist rename updated docs/assets/banner-draw.png but not
    apps/draw/banner.png -- and build-site.py copies apps -> docs, so the next
    site build would have put the old name back.

A fourth followed: DRAW's banner was redrawn amber by hand without BANNERS
being told, so the check went red and stayed red. If you change a banner,
change its row below -- that row is what the artwork is checked against.

None of them is visible in a diff: a PNG shows as `Bin 46271 -> 47889 bytes`.
So the name on the artwork is checked by *re-rendering* it. BANNERS below says
what each app's banner must say, make-banner.py draws it the same way every
time, and a mismatch is a byte difference.

    python3 tools/check-banners.py          # check
    python3 tools/check-banners.py --write  # redraw the ones that are wrong

Apps whose banners predate make-banner.py are listed with `drawn="by hand"`:
the tool reproduces them closely but not to the byte, so their name is not
checked. Renaming one of those means generating it, which moves it onto the
check. Everything else -- the app/docs pair matching, the 1200x320 size, and
no two apps sharing one image -- is checked for every app.

A fifth fault, on 2026-12-03, was in a place nothing above looks: the banner is
also the *cover of the guide PDFs*, which make_pdfs.py bakes in. Recolouring
apps/draw/banner.png left manual.pdf and quickstart.pdf wearing the superseded
artwork, so `Help > User Guide` opened on the old colour while the launcher,
the app and the website were all on the new one. QtWebEngine re-encodes the
cover, so the bytes cannot be compared; the colour can, and the two palettes
were 14 degrees of hue apart. Hence the cover check below -- it samples the
cover and the banner at the same points and fails when they disagree.
"""

from __future__ import annotations

import argparse
import filecmp
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAKE = ROOT / "tools" / "make-banner.py"
SIZE = (1200, 320)

# key -> what the banner reads and how it is drawn. head is the bold white part,
# tail the tinted one, so ("GRAPHIC", "artist") is `just a... GRAPHICartist`.
BANNERS = {
    "draw":             dict(head="GRAPHIC",  tail="artist",  palette="orange"),
    "digitalartist":    dict(head="DIGITAL",  tail="artist",  palette="blue"),
    "collectionofapps": dict(drawn="by hand"),
    "webcreator":       dict(drawn="by hand"),
    "pagecreator":      dict(drawn="by hand"),
    "paint":            dict(drawn="by hand"),
    "movie":            dict(drawn="by hand"),
}


def app_banner(key: str) -> Path:
    return ROOT / "apps" / key / "banner.png"


def site_banner(key: str) -> Path:
    return ROOT / "docs" / "assets" / f"banner-{key}.png"


#: The guides whose cover page is the app's banner (see tools/make_pdfs.py).
GUIDES = ("manual.pdf", "quickstart.pdf")

#: How far apart two renderings of the same artwork may be, per channel, at the
#: sample points below. Measured on all ten covers the suite ships: a cover
#: built from its own banner comes back *identical*, delta 0, because the print
#: path embeds it at full size. The gold cover against the orange banner that
#: replaced it was 45 away. 12 is headroom for a print path that one day
#: rescales, and still nowhere near telling two palettes apart.
COVER_TOLERANCE = 12

#: Relative points to compare, as fractions of the image. The four corners of
#: the gradient (inset, so the rounded cover corner is not sampled) plus the
#: midpoints, which is where the two weights of the name sit.
COVER_POINTS = ((.06, .12), (.94, .12), (.06, .88), (.94, .88),
                (.5, .12), (.5, .88), (.06, .5), (.94, .5))


def render(key: str, spec: dict, out: Path) -> None:
    """Draw key's banner to out, through the same tool the repo ships."""
    subprocess.run(
        [sys.executable, str(MAKE), spec["head"], spec["tail"],
         "-p", spec["palette"], "-o", str(out)],
        check=True, capture_output=True)


def cover_image(pdf: Path, into: Path):
    """The banner off a guide PDF's first page, as QtWebEngine re-encoded it.

    pdfimages writes every image on the page; the cover's is the one shaped
    like a banner, so the widest-aspect image wins rather than the first.
    """
    from PIL import Image

    subprocess.run(["pdfimages", "-f", "1", "-l", "1", "-png",
                    str(pdf), str(into / "p")], check=True, capture_output=True)
    best = None
    for out in sorted(into.glob("p-*.png")):
        im = Image.open(out).convert("RGB")
        if im.width < 200:
            continue  # an icon or a rule, not the cover artwork
        if best is None or im.width / im.height > best.width / best.height:
            best = im
    return best


def cover_problems(key: str, banner: Path, write: bool) -> list[str]:
    """Compare each guide PDF's cover with the banner it is supposed to be."""
    import shutil
    import tempfile

    from PIL import Image

    guides = [p for p in (ROOT / "apps" / key / g for g in GUIDES) if p.is_file()]
    if not guides:
        return []
    if shutil.which("pdfimages") is None:
        # Saying nothing here is how the fault got out in the first place.
        return [f"apps/{key} ships {len(guides)} guide PDF(s) but pdfimages "
                f"(poppler-utils) is not installed, so their covers are unchecked"]

    want = Image.open(banner).convert("RGB")
    stale: list[Path] = []
    problems: list[str] = []
    for pdf in guides:
        with tempfile.TemporaryDirectory() as tmp:
            got = cover_image(pdf, Path(tmp))
            if got is None:
                problems.append(f"apps/{key}/{pdf.name} has no cover image on "
                                f"page 1 -- it should open on the banner")
                continue
            worst = 0
            for fx, fy in COVER_POINTS:
                a = want.getpixel((int(want.width * fx), int(want.height * fy)))
                b = got.getpixel((int(got.width * fx), int(got.height * fy)))
                worst = max(worst, max(abs(x - y) for x, y in zip(a, b)))
            if worst > COVER_TOLERANCE:
                stale.append(pdf)
                problems.append(
                    f"apps/{key}/{pdf.name}'s cover is not apps/{key}/banner.png "
                    f"-- {worst} apart per channel, so `Help > User Guide` shows "
                    f"the superseded artwork")

    if stale and write:
        try:
            subprocess.run([sys.executable, str(ROOT / "tools" / "make_pdfs.py"), key],
                           check=True, capture_output=True)
        except (subprocess.CalledProcessError, OSError) as exc:
            return [f"could not rebuild apps/{key}'s guide PDFs: {exc}"]
        print(f"rebuilt apps/{key}/manual.pdf and quickstart.pdf on the new banner")
        return [p for p in problems if "cover is not" not in p]
    return problems


def check(write: bool) -> list[str]:
    from PIL import Image

    problems: list[str] = []
    seen: dict[bytes, str] = {}
    scratch = ROOT / "tools" / "__pycache__" / "banner-check.png"
    scratch.parent.mkdir(exist_ok=True)

    for key, spec in BANNERS.items():
        src = app_banner(key)
        if not src.is_file():
            problems.append(f"apps/{key}/banner.png is missing")
            continue

        if Image.open(src).size != SIZE:
            problems.append(
                f"apps/{key}/banner.png is {Image.open(src).size[0]}x"
                f"{Image.open(src).size[1]}, not {SIZE[0]}x{SIZE[1]}")

        # Two apps with the same artwork is one app's banner on another's row.
        data = src.read_bytes()
        if data in seen:
            problems.append(
                f"apps/{key}/banner.png is byte-identical to "
                f"apps/{seen[data]}/banner.png -- one of them is the wrong name")
        else:
            seen[data] = key

        # Does it say what it should? Only answerable for generated banners.
        if "drawn" not in spec:
            render(key, spec, scratch)
            if not filecmp.cmp(src, scratch, shallow=False):
                name = f"just a... {spec['head']}{spec['tail']}"
                if write:
                    render(key, spec, src)
                    print(f"redrew apps/{key}/banner.png as {name}")
                else:
                    problems.append(
                        f"apps/{key}/banner.png is not the banner for {name} -- "
                        f"rerun with --write, or `tools/make-banner.py "
                        f"{spec['head']} {spec['tail']} -p {spec['palette']}`")

        # The banner is also the cover of this app's guide PDFs, which bake it
        # in rather than reading it, so recolouring it leaves them behind.
        problems += cover_problems(key, src, write)

        # docs/assets is build-site.py's copy of apps/, so a banner fixed only
        # on the site is undone by the next site build.
        dst = site_banner(key)
        if not dst.is_file():
            continue  # app has no site page yet; build-site.py writes it when it does
        if not filecmp.cmp(src, dst, shallow=False):
            if write:
                dst.write_bytes(src.read_bytes())
                print(f"copied apps/{key}/banner.png -> docs/assets/banner-{key}.png")
            else:
                problems.append(
                    f"docs/assets/banner-{key}.png differs from "
                    f"apps/{key}/banner.png -- the site copy is stale or was "
                    f"edited instead of the source")

    scratch.unlink(missing_ok=True)
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true",
                    help="redraw and re-copy instead of reporting")
    problems = check(ap.parse_args().write)
    if problems:
        print(f"banners: {len(problems)} problem(s)", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1
    covers = sum((ROOT / "apps" / k / g).is_file()
                 for k in BANNERS for g in GUIDES)
    print(f"banners: OK -- {len(BANNERS)} apps, "
          f"{sum('drawn' not in s for s in BANNERS.values())} checked against their "
          f"name, {covers} guide covers checked against their banner")
    return 0


if __name__ == "__main__":
    sys.exit(main())
