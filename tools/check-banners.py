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
    "draw":             dict(head="GRAPHIC",  tail="artist",  palette="amber"),
    "digitalartist":    dict(head="DIGITAL",  tail="artist",  palette="orchid"),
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


def render(key: str, spec: dict, out: Path) -> None:
    """Draw key's banner to out, through the same tool the repo ships."""
    subprocess.run(
        [sys.executable, str(MAKE), spec["head"], spec["tail"],
         "-p", spec["palette"], "-o", str(out)],
        check=True, capture_output=True)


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
    print(f"banners: OK -- {len(BANNERS)} apps, "
          f"{sum('drawn' not in s for s in BANNERS.values())} checked against their name")
    return 0


if __name__ == "__main__":
    sys.exit(main())
