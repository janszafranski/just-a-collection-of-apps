#!/usr/bin/env python3
"""Check docs/ is what tools/build-site.py would produce right now.

Four commits changed the site generator and shipped stale pages behind it:

  * 317a5e5, c036781 and 425fc1b on jan210-collection-points-at-rebuild all
    changed tools/build-site.py; none of them regenerated docs/. The committed
    docs/pagedesigner.html contained the rebuild block *zero* times while the
    generator beside it had been producing that block for hours, so merging the
    branch would have published nothing;
  * b154344 on jan317-feature-page-both-builds was the same shape an hour
    later.

Both were caught by a person reading `git show --stat` and noticing no path
under docs/. Nothing else looked, which is why PR #7 went into draft instead of
being merged -- a generator change sitting on main with stale pages is worse
than a no-op, because the next person to regenerate the site for an unrelated
app publishes the earlier change as a side effect of their own commit.

    python3 tools/check-site-fresh.py            # ~11s, exits 1 when stale
    python3 tools/check-site-fresh.py --verbose  # show the generator's output

There is deliberately no --fast. build-site.py has one and passing it through
looked worth doing until it was timed. The flag exists only on the generator,
so that is where the delta has to be measured: 7.4s with --fast against 9.0s
without, medians of five runs each. The 92 previews are therefore ~1.5s of a
check that takes 10.8s end to end, and the cost really is loading webcreator
and photographing its dialog rather than the renders. A second and a half does
not buy a mode that leaves 92 files unchecked.

Those figures read 74s, 80s and "six seconds" until 2026-12-13 and do not
reproduce; the conclusion survives the correction, but the margin is
proportionally thinner than it was -- the previews are 14% of a run rather
than 7.5% of one. Timed on c548040, clean worktree, QT_QPA_PLATFORM=offscreen,
on the 8-core i7-7820HQ desktop everything here is built on.

Three things make this harder than diffing a rebuild, all measured on main
rather than guessed:

1. *The generator reads part of its own output.* _grid_section() loads the
   template galleries from docs/assets/<dir>/manifest.json and returns ""
   when that file is missing, and main() builds sitemap.xml's url list from
   DOCS.glob("*.html"). Generating into an empty directory therefore produces a
   *different* site -- pagedesigner.html loses its 18-tile gallery and the
   sitemap loses welcome.html, 12 urls instead of 13 -- and the diff reports
   staleness that is not there. So docs/ is copied into the scratch directory
   first and the generator is run over the copy.

2. *The build date.* build-site.py stamps date.today() into every page footer
   and into every sitemap.xml <lastmod>. That is 25 occurrences across 13 files
   and it is every ISO date in docs/ -- there are no others. A naive diff fails
   every day after the commit, so those two contexts are normalised on both
   sides. They are matched by the text around them; if that wording changes the
   patterns stop matching, and the check says so instead of going quietly
   green.

3. *Both chooser.png files, which are not checked at all.* The generator
   photographs a live dialog, so docs/assets/chooser.png and
   apps/webcreator/assets/chooser.png are rewritten on every run. JAN-358 read
   that as a pure re-encode -- 138528 -> 138171 bytes with an
   ImageChops.difference bounding box of None -- and it is not. That None came
   from the Pillow trap described under same_pixels() below; the pixels really
   do differ, in a 326x280 box at (480, 335, 806, 615). Cropping it shows the
   template preview laid out a few pixels lower and at a slightly different
   height: the committed shot was taken on a real session and a rebuild here
   renders the dialog with offscreen metrics. That difference is the machine,
   not staleness, and no amount of tolerance separates the two. So both files
   are skipped by name and said to be skipped. Every *other* image -- the 92
   previews, the banners, the screenshot and the icon -- is deterministic
   across runs and compared as decoded pixels.

The 92 template previews look like the same class of thing as chooser.png and
are not. They are re-rendered on every run, so every run gets a chance to
disagree -- but the rendering reproduces. The previews committed on 2026-11-10
came back byte-for-byte identical from a rebuild on 2026-12-13, all 92 of them,
426 commits later, and nothing in the text stack had moved in between:
noto-fonts, freetype2, harfbuzz, fontconfig, qt6-base and pyside6 were all
installed on or before 2026-10-21. That is the font set these pictures are
deterministic against. The nav bars are what carries the difference when there
is one; they ask for the 'nav' default font, 'Noto Sans' at a 15px pixel size,
which fc-match here resolves to /usr/share/fonts/noto/NotoSans-Regular.ttf.

e18f063 ("The rebuild is not an early preview any more") replaced all 92 with a
rendering this box cannot produce, inside a commit about page copy -- the exact
shape this file was written to catch, which is how it was found. The geometry of
those renders was identical to the pixel: same nav rows, same item widths, same
left and right extents, so the same horizontalAdvance() for every label. Only
the anti-aliased coverage of the smallest text differed -- ~15% more ink on the
white-on-dark nav labels and nothing else in the frame, with every other 8x8
block decoding bit-identically, which rules out a different JPEG encoder and so
a different Qt. No fontconfig hintstyle, autohint, rgba or lcdfilter setting, no
FREETYPE_PROPERTIES interpreter version and none of the platform plugins
installed here reproduces it. It reads as the chooser.png story one step
removed: a build run somewhere that rasterises text differently from
QT_QPA_PLATFORM=offscreen. JAN-574 reverted the 92 rather than adopt them.

So the previews stay strict, with no tolerance. A rebuild that disagrees with
them is either a real generator change or a build run outside the offscreen
path, and both of those are worth the red.

build-site.py needs no new flag to be redirected: DOCS is a module-level
constant, so it is reassigned after import. It does write one file outside
DOCS -- apps/webcreator/assets/chooser.png, copied for the app's README -- so
that file is saved before the run and restored afterwards, including on a
crash. Nothing else under the repository is touched; `git status` is as clean
after a run as before one, and tools/test-check-site-fresh.sh checks that.

What this does *not* catch: a file committed under docs/ that nothing produces
any more. build-site.py never deletes, and docs/ legitimately holds 18 paths it
does not own (welcome.html, the shot-*.png screenshots, the
assets/{draw,page,paint} galleries), so an orphan is indistinguishable from
another tool's output. Everything the generator does write is checked, in both
directions.
"""
import argparse
import contextlib
import importlib.util
import io
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
GENERATOR = ROOT / "tools" / "build-site.py"

# The one file build-site.py writes outside DOCS (the app's README shows the
# same picture). Saved and restored so a check never dirties the working tree.
# Its content is not compared, for the reason given under 3. above.
SIDE_OUTPUT = ROOT / "apps" / "webcreator" / "assets" / "chooser.png"

# Photographs of a live dialog: they come out differently on a session and
# offscreen, so they carry no freshness signal. Skipped, and reported as
# skipped rather than quietly passed.
UNCHECKABLE = {Path("assets/chooser.png")}

# Compared as decoded pixels, because the chooser screenshot re-encodes.
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
TEXT_SUFFIXES = {".html", ".xml", ".txt", ".css", ".json", ".md", ".svg", ""}

_DATE = r"\d{4}-\d{2}-\d{2}"

# The two places build-site.py stamps date.today(), anchored on the text around
# them so a genuine date elsewhere in a page stays a real difference. Each one
# is counted, and a pattern that matches nothing is reported: the quiet failure
# here is a lint that passes for the wrong reason.
DATE_PATTERNS = (
    ("sitemap lastmod",
     re.compile(rf"(<lastmod>){_DATE}(</lastmod>)"),
     r"\1BUILD-DATE\2"),
    ("page footer",
     re.compile(rf"(\non ){_DATE}(\. Every template picture)"),
     r"\1BUILD-DATE\2"),
)


def load_generator():
    """Import build-site.py, whose name is not a Python identifier."""
    spec = importlib.util.spec_from_file_location("build_site", GENERATOR)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(GENERATOR.parent))
    spec.loader.exec_module(module)
    return module


def regenerate(into: Path, verbose: bool):
    """Rebuild the site into `into`, seeded with the committed docs/."""
    shutil.copytree(DOCS, into, dirs_exist_ok=True)
    generator = load_generator()
    generator.DOCS = into

    saved = SIDE_OUTPUT.read_bytes() if SIDE_OUTPUT.exists() else None
    chatter = io.StringIO()
    try:
        quiet = contextlib.nullcontext() if verbose \
            else contextlib.redirect_stdout(chatter)
        with quiet:
            rc = generator.main([])
        if rc:
            raise SystemExit(f"site-fresh: build-site.py exited {rc}")
    finally:
        if saved is not None:
            SIDE_OUTPUT.write_bytes(saved)


def normalise(text: str, counts: dict) -> str:
    for name, pattern, replacement in DATE_PATTERNS:
        text, hits = pattern.subn(replacement, text)
        counts[name] = counts.get(name, 0) + hits
    return text


def same_pixels(a: bytes, b: bytes):
    """True when two encoded images decode to the same pixels.

    The verdict is a comparison of the decoded pixel buffers, deliberately not
    `ImageChops.difference(...).getbbox()`. That reads as the obvious way to do
    this and it is a trap: getbbox() grew an `alpha_only` argument in Pillow 10
    that defaults to True, so on an RGBA difference -- where the alpha channel
    is 255-255 = 0 everywhere -- it answers None for *every* pair of images,
    whatever their colours. This check compared 102 images that way first and
    passed them all, including one with a deliberately inverted pixel. The
    bounding box below is only ever used to describe a difference already
    found, and it is taken after the empty alpha band is dropped.
    """
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return a == b, "Pillow is not installed, so bytes were compared"
    with Image.open(io.BytesIO(a)) as ia, Image.open(io.BytesIO(b)) as ib:
        if ia.size != ib.size:
            return False, f"{ia.size[0]}x{ia.size[1]} vs {ib.size[0]}x{ib.size[1]}"
        left, right = ia.convert("RGBA"), ib.convert("RGBA")
        if left.tobytes() == right.tobytes():
            return True, None
        box = ImageChops.difference(left, right).convert("RGB").getbbox()
    return False, f"pixels differ in {box}"


def excerpt(committed: str, built: str, limit: int = 6) -> list:
    """The first few lines that differ, short enough to read."""
    import difflib
    lines = []
    for line in difflib.unified_diff(committed.splitlines(), built.splitlines(),
                                     "committed", "rebuilt", n=0, lineterm=""):
        if line.startswith(("---", "+++")):
            continue
        lines.append(line if len(line) <= 160 else line[:157] + "...")
        if len(lines) == limit:
            lines.append("... (truncated)")
            break
    return lines


def compare_file(rel: Path, committed: bytes, built: bytes, counts: dict):
    """Lines describing how one path is stale, or None when it matches."""
    suffix = rel.suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        ok, note = same_pixels(committed, built)
        if ok:
            return None
        return [f"docs/{rel}: {note or 'image differs'} "
                f"({len(committed)} -> {len(built)} bytes)"]
    if suffix not in TEXT_SUFFIXES:
        if committed == built:
            return None
        return [f"docs/{rel}: bytes differ "
                f"({len(committed)} -> {len(built)})"]

    try:
        left = committed.decode("utf-8")
        right = built.decode("utf-8")
    except UnicodeDecodeError:
        return None if committed == built else [f"docs/{rel}: bytes differ"]

    left_n = normalise(left, counts)
    right_n = normalise(right, counts)
    if left_n == right_n:
        return None
    return [f"docs/{rel}: stale -- a rebuild does not match what is committed"] \
        + [f"    {line}" for line in excerpt(left_n, right_n)]


def check(verbose: bool):
    problems = []
    counts = {}
    with tempfile.TemporaryDirectory(prefix="check-site-fresh-") as tmp:
        built_root = Path(tmp) / "docs"
        regenerate(built_root, verbose)

        committed = {p.relative_to(DOCS) for p in DOCS.rglob("*") if p.is_file()}
        built = {p.relative_to(built_root)
                 for p in built_root.rglob("*") if p.is_file()}
        skipped = (built | committed) & UNCHECKABLE
        built -= UNCHECKABLE
        committed -= UNCHECKABLE

        for rel in sorted(built - committed):
            problems.append(f"docs/{rel}: the generator writes this and it is "
                            f"not committed")
        for rel in sorted(built & committed):
            found = compare_file(rel, (DOCS / rel).read_bytes(),
                                 (built_root / rel).read_bytes(), counts)
            if found:
                problems.extend(found)
        checked = len(built & committed)
        # + the apps/webcreator copy, which is the same photograph.
        skipped = len(skipped) + 1

    for name, _pattern, _replacement in DATE_PATTERNS:
        if not counts.get(name):
            problems.append(
                f"the '{name}' build-date pattern matched nothing. Either "
                f"build-site.py stopped stamping the date there or the wording "
                f"around it changed; until DATE_PATTERNS in this file is "
                f"updated, every page will look stale a day after it is built")
    return problems, checked, skipped, counts


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--verbose", action="store_true",
                    help="let build-site.py print its own progress")
    args = ap.parse_args()

    problems, checked, skipped, counts = check(args.verbose)
    if problems:
        print(f"site-fresh: {len(problems)} problem(s) -- regenerate with "
              f"`python3 tools/build-site.py` and commit docs/", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1
    stamps = ", ".join(f"{n} {name}" for name, n in sorted(counts.items()))
    print(f"site-fresh: OK -- {checked} files under docs/ match a fresh build; "
          f"build dates normalised: {stamps}; "
          f"{skipped} chooser screenshots not checked (see --help)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
