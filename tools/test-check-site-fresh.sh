#!/usr/bin/env bash
# Tests tools/check-site-fresh.py by breaking docs/ on purpose and checking it
# notices.
#
#   tools/test-check-site-fresh.sh
#
# check-site-fresh.py is the only thing that looks at whether a build-site.py
# change was actually regenerated into docs/. Four commits shipped without
# that (317a5e5, c036781, 425fc1b and b154344) and all four were caught by a
# person reading `git show --stat`, so the detector has no second line of
# defence: if it stops detecting, nobody is looking at all.
#
# tools/check-native-blocks.py is why this file exists. It had two bugs before
# it ever caught anything real -- a `<pre>` that matched `<p`, and a
# missing-key guard that leaked between apps -- and in both cases it was
# exiting 0 and being believed. check-site-fresh.py then did exactly the same
# thing on its first run: it compared 102 images with
# `ImageChops.difference(a, b).getbbox() is None`, which is the obvious idiom
# and is wrong, because getbbox() takes an alpha_only argument that defaults to
# True and the alpha band of a difference is zero everywhere. It passed every
# image it was given, including one with a deliberately inverted pixel. A lint
# that passes for the wrong reason is worse than no lint, so the cases that
# must stay *quiet* are tested as hard as the four that must shout:
#
#   - a clean tree must pass, on a day that is not the committed build date,
#     and must leave `git status` exactly as it found it
#   - a re-encoded image must read as unchanged and a one-pixel edit must not
#     (the alpha_only trap above, pinned)
#   - the two chooser.png photographs must stay excluded: they are shot from a
#     live dialog and render differently offscreen, so checking them would fail
#     forever on anything but the machine that committed them
#   - a build-site.py change that was never regenerated must name the pages
#   - a regeneration reverted out of one committed page must name that page
#   - a page the generator writes that nobody committed must be called out
#   - and if the footer wording drifts away from the date patterns, the check
#     must say so rather than going quiet
#
# This is slow: six of the cases run the real generator, which loads webcreator
# and photographs its dialog, so budget about 85 seconds each and nine minutes
# for the file. A stub generator would test the diffing and not the thing that
# actually breaks.
#
# The mutations are made in the working tree and undone by a trap. The test
# refuses to start unless docs/, apps/ and tools/build-site.py are clean,
# because the undo is `git checkout --` and it would otherwise eat work.
#
# This file is the reason JAN-966 exists, and it is the one that must not be
# caught by it. It mutates tools/build-site.py and puts it back, and
# check-site-fresh.py *imports* that file -- so any `.pyc` left in
# tools/__pycache__ is keyed on (mtime, size) alone and a size-neutral edit
# reverted inside one second keeps it, which makes the guard read code that is
# in no commit and in no working file. Both halves are needed: the export stops
# a cache being written, the rm stops one an earlier direct run left from being
# read. See tools/check-all.py's "A stale bytecode cache can make every one of
# them lie" for the measurement.
set -u

export PYTHONDONTWRITEBYTECODE=1

cd "$(dirname "$0")/.."
rm -rf tools/__pycache__
ROOT=$(pwd)
CHECK="python3 tools/check-site-fresh.py"
GUARDED="docs apps/webcreator/assets tools/build-site.py"

PASS=0
FAIL=0
ok()  { PASS=$((PASS + 1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf '  FAIL  %s\n' "$1"; printf '        %s\n' "$2"; }

if [ -n "$(git -C "$ROOT" status --porcelain -- $GUARDED)" ]; then
    printf 'test-check-site-fresh: refusing to run.\n' >&2
    printf '  This test edits the paths below and undoes it with `git checkout\n' >&2
    printf '  --`, so they must be clean first. Uncommitted:\n' >&2
    git -C "$ROOT" status --short -- $GUARDED >&2
    exit 2
fi

restore() { git -C "$ROOT" checkout --quiet -- $GUARDED; }
# INT/TERM as well as EXIT: an earlier version of this file was killed by a
# timeout part-way through and left the mutated build-site.py behind, which
# then quietly contaminated the next thing that read the repository.
trap restore EXIT INT TERM HUP

OUT=""
RC=0
run_check() {                                     # run_check -> $OUT, $RC
    OUT=$($CHECK 2>&1)
    RC=$?
}

# expect_loud <what> <regex ...> -- non-zero exit and every regex present
expect_loud() {
    local what=$1; shift
    if [ "$RC" -eq 0 ]; then
        bad "$what" "exited 0; it should have failed. Output: $OUT"
        return
    fi
    local missing=""
    for re in "$@"; do
        printf '%s\n' "$OUT" | grep -qE -- "$re" || missing="$missing [$re]"
    done
    if [ -n "$missing" ]; then
        bad "$what" "failed, but these did not appear:$missing. Output: $OUT"
    else
        ok "$what"
    fi
}

# ------------------------------------------------------------ the quiet case
printf '\nA clean tree, checked today:\n'

BEFORE=$(git -C "$ROOT" status --porcelain)
run_check
if [ "$RC" -eq 0 ]; then
    ok "a docs/ that matches its generator passes"
else
    bad "a docs/ that matches its generator passes" \
        "exited $RC. If this is the only failure here, docs/ really is stale -- regenerate it before trusting the rest of this file. Output: $OUT"
fi

COMMITTED_DATE=$(grep -oE '<lastmod>[0-9]{4}-[0-9]{2}-[0-9]{2}</lastmod>' \
                 docs/sitemap.xml | head -1 | grep -oE '[0-9]{4}-[0-9]{2}-[0-9]{2}')
if [ "$COMMITTED_DATE" = "$(date +%F)" ]; then
    printf '  skip  the build date was tolerated: docs/ was built today, so nothing moved\n'
elif [ "$RC" -eq 0 ]; then
    ok "the build date moved ($COMMITTED_DATE -> $(date +%F)) and was tolerated"
else
    bad "the build date moved and was tolerated" "the clean check failed"
fi

AFTER=$(git -C "$ROOT" status --porcelain)
if [ "$BEFORE" = "$AFTER" ]; then
    ok "a run leaves the working tree as it found it"
else
    bad "a run leaves the working tree as it found it" \
        "git status changed. Before: [$BEFORE] After: [$AFTER]"
fi

# ----------------------------------------------- the alpha_only trap, pinned
printf '\nThe image comparison itself:\n'

python3 - <<'PY'
import io, importlib.util, sys
spec = importlib.util.spec_from_file_location("csf", "tools/check-site-fresh.py")
csf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(csf)
from PIL import Image, ImageChops

im = Image.open(csf.DOCS / "assets" / "chooser.png").convert("RGB")
a, b = io.BytesIO(), io.BytesIO()
im.save(a, "PNG", optimize=False, compress_level=1)
im.save(b, "PNG", optimize=True, compress_level=9)
if a.getvalue() == b.getvalue():
    sys.exit("BAD the two encodings came out identical; this test proves nothing")

same, note = csf.same_pixels(a.getvalue(), b.getvalue())
if not same:
    sys.exit(f"BAD a re-encode read as a difference: {note}")

flipped = im.copy()
px = im.getpixel((0, 0))
flipped.putpixel((0, 0), tuple(255 - c for c in px))
c = io.BytesIO()
flipped.save(c, "PNG")
same, note = csf.same_pixels(a.getvalue(), c.getvalue())
if same:
    sys.exit("BAD one inverted pixel read as identical")

# And show the idiom this replaced would still have got it wrong, so nobody
# simplifies same_pixels() back to it.
naive = ImageChops.difference(
    Image.open(io.BytesIO(a.getvalue())).convert("RGBA"),
    Image.open(io.BytesIO(c.getvalue())).convert("RGBA")).getbbox()
if naive is not None:
    print(f"note: getbbox() now reports {naive}; this Pillow may have changed "
          f"its alpha_only default, which is fine -- same_pixels() does not "
          f"rely on it either way")
print(f"GOOD re-encode same, inverted pixel caught at {note}")
PY
case "$?" in
    0) ok "a re-encode passes and a one-pixel edit does not" ;;
    *) bad "a re-encode passes and a one-pixel edit does not" "see the message above" ;;
esac

# ------------------------------------------- the chooser photographs excluded
printf '\nThe chooser screenshots, which cannot be checked off this machine:\n'

python3 - <<'PY'
from PIL import Image
from pathlib import Path
p = Path("docs/assets/chooser.png")
im = Image.open(p).convert("RGB")
for x in range(200):                              # an obvious scribble
    im.putpixel((x, 10), (255, 0, 255))
im.save(p)
PY
run_check
if [ "$RC" -eq 0 ]; then
    ok "a visibly edited chooser.png does not fail the check"
else
    bad "a visibly edited chooser.png does not fail the check" \
        "exited $RC -- the exclusion in UNCHECKABLE has stopped working, and this check will now fail on every machine but one. Output: $OUT"
fi
restore

# ------------------------------------------------- generator changed, docs not
printf '\nThe fault this exists for -- build-site.py changed, docs/ not rebuilt:\n'

python3 - <<'PY'
from pathlib import Path
import sys
p = Path("tools/build-site.py")
s = p.read_text()
old = "each one a ground-up recreation."
if s.count(old) != 1:
    sys.exit(f"BAD the strapline this test edits appears {s.count(old)} times")
p.write_text(s.replace(old, old + " STALE-TEST."))
PY
run_check
expect_loud "an unregenerated generator change names the pages" \
    'docs/index\.html: stale' 'docs/pagedesigner\.html: stale' 'STALE-TEST'
restore

# --------------------------------------------- a regeneration reverted again
printf '\n317a5e5 undone -- a block taken back out of one committed page:\n'

python3 - <<'PY'
from pathlib import Path
import sys
p = Path("docs/pagedesigner.html")
lines = p.read_text().splitlines(keepends=True)
kept = [ln for ln in lines if 'id="ggrid"' not in ln]
if len(kept) == len(lines):
    sys.exit("BAD no gallery grid line in docs/pagedesigner.html")
p.write_text("".join(kept))
PY
run_check
expect_loud "a page missing a block its generator writes is named" \
    'docs/pagedesigner\.html: stale' 'ggrid'
restore

# -------------------------------------------- a generated page not committed
printf '\nA page the generator writes that nobody committed:\n'

rm -f docs/features-paint.html
run_check
expect_loud "an uncommitted generated page is called out" \
    'docs/features-paint\.html: the generator writes this'
restore

# ------------------------------------------------- the date patterns drifting
printf '\nThe footer wording drifting away from the date patterns:\n'

python3 - <<'PY'
from pathlib import Path
import sys
old, new = ". Every template picture", ". Every template image"
g = Path("tools/build-site.py")
s = g.read_text()
if old not in s:
    sys.exit("BAD build-site.py no longer contains the footer wording")
g.write_text(s.replace(old, new))
# Regenerated pages would carry the new wording too, so both sides lose the
# anchor. That is the case where the check must not fall quiet.
for page in Path("docs").glob("*.html"):
    t = page.read_text()
    if old in t:
        page.write_text(t.replace(old, new))
PY
run_check
expect_loud "a date pattern that stops matching is reported, not ignored" \
    "'page footer' build-date pattern matched nothing"
restore

# ------------------------------------------------------------------ the tally
printf '\n%s passed, %s failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
