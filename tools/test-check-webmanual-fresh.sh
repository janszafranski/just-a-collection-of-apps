#!/usr/bin/env bash
# Tests tools/check-webmanual-fresh.py against a manual we make stale ourselves.
#
#   tools/test-check-webmanual-fresh.sh          # ~1 min, three generator runs
#
# check-webmanual-fresh.py exists because build-webmanual.py segfaulted for
# some time and nobody knew (JAN-418): a generator nobody runs is a generator
# nobody knows is broken. That makes this test the same shape of argument one
# level up — a freshness check that has quietly stopped detecting is worse than
# none, because it also stops anyone looking by hand.
#
# So the case that must stay *quiet* is tested as hard as the ones that must
# shout:
#
#   - the committed manual, which must pass and exit 0
#   - a word changed in the prose, which must be reported as stale prose
#   - a screenshot swapped for another one, which must be reported as a
#     changed picture rather than as changed prose, because after an app change
#     that is expected news and after a generator change it is not
#
# and since JAN-715, the --branch mode beside them: the committed guides are
# refreshed on main and never on a branch, so the check that enforces that has
# its own five cases at the foot of this file. Two of those are about naming
# the base, because --branch compares against a remote-tracking ref and a
# clone that has not fetched reports main's commits as the branch's (JAN-814).
#
# The staleness is made by editing apps/webcreator/manual.html in place and
# putting it back afterwards, including on a crash or a Ctrl-C. The file is
# 3.5 MB of committed artefact; losing it to an interrupted test would be a
# poor trade for a lint, so the restore is a trap and the test refuses to start
# if the working copy is already dirty.
set -uo pipefail

# What this one mutates is a committed .html and not a source file, so the
# JAN-966 fault cannot come from this test's own edits. The export is here
# anyway because the guard it drives imports build-webmanual.py, which
# exec_modules apps/webcreator/webcreator.py -- so this test is one of the
# things that leaves a (mtime, size)-keyed cache behind for the next run to
# read. tools/check-all.py's "A stale bytecode cache can make every one of them
# lie" has the measurement.
export PYTHONDONTWRITEBYTECODE=1

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
CHECK="$HERE/check-webmanual-fresh.py"
MANUAL="$HERE/../apps/webcreator/manual.html"
[ -f "$CHECK" ] || { printf 'not found: %s\n' "$CHECK" >&2; exit 2; }
[ -f "$MANUAL" ] || { printf 'not found: %s\n' "$MANUAL" >&2; exit 2; }

if ! git -C "$HERE/.." diff --quiet -- apps/webcreator/manual.html; then
    printf 'apps/webcreator/manual.html has uncommitted changes; this test '\
'rewrites it and will not run over work in progress\n' >&2
    exit 2
fi

PASS=0
FAIL=0
ok()  { PASS=$((PASS + 1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf '  FAIL  %s\n' "$1"; printf '        %s\n' "$2"; }

WORK="$(mktemp -d "${TMPDIR:-/tmp}/webmanual-fresh-test.XXXXXX")"
cp "$MANUAL" "$WORK/manual.html.orig"
trap 'cp "$WORK/manual.html.orig" "$MANUAL"; rm -rf "$WORK"' EXIT INT TERM

run_check() {           # -> exit code, output in $OUT
    OUT="$(python3 "$CHECK" 2>&1)"
    return $?
}

printf 'check-webmanual-fresh:\n'

# 1. The committed manual is what the generator produces.
if run_check; then
    ok "the committed manual passes"
else
    bad "the committed manual passes" "exited non-zero: $OUT"
fi

# 2. A word of prose changed. Picked out of the body text, not a heading or an
#    attribute, so the edit cannot be anything but prose.
python3 - "$MANUAL" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
needle = "every picture is produced by the app itself"
assert needle in s, "the footer wording moved; this test needs updating"
p.write_text(s.replace(needle, "every picture is produced by a badger", 1),
             encoding="utf-8")
PY
if run_check; then
    bad "changed prose is reported" "exited 0 over an edited manual"
elif printf '%s' "$OUT" | grep -q 'stale (prose)'; then
    ok "changed prose is reported as prose"
else
    bad "changed prose is reported as prose" "said: $OUT"
fi
cp "$WORK/manual.html.orig" "$MANUAL"

# 3. A screenshot swapped for a different one. The manual embeds 90-odd of
#    them; giving the first the second's bytes changes a picture and nothing
#    else, which the check should name as a picture.
python3 - "$MANUAL" <<'PY'
import re, sys, pathlib
p = pathlib.Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
hits = list(re.finditer(r"data:image/[a-z]+;base64,[A-Za-z0-9+/=]+", s))
assert len(hits) > 1, "expected several embedded images"
first, second = hits[0], hits[1]
p.write_text(s[:first.start()] + second.group(0) + s[first.end():],
             encoding="utf-8")
PY
if run_check; then
    bad "a changed picture is reported" "exited 0 over a swapped screenshot"
elif printf '%s' "$OUT" | grep -q 'pictures only'; then
    ok "a changed picture is reported as a picture"
else
    bad "a changed picture is reported as a picture" "said: $OUT"
fi
cp "$WORK/manual.html.orig" "$MANUAL"

# 4. --branch, the mode that keeps a branch from carrying a committed guide at
#    all (JAN-715). It is a `git diff --name-only` and the three ways it can
#    stop checking are: looking at the wrong paths, going quiet when git fails,
#    and reporting a clean branch as dirty. One case each, and none of them
#    needs a commit -- the bases are picked out of the history that is here.
if OUT="$(python3 "$CHECK" --branch HEAD 2>&1)"; then
    ok "--branch calls a branch with no guide changes clean"
else
    bad "--branch calls a branch with no guide changes clean" "said: $OUT"
fi

# The base is a remote-tracking ref by default, so it is only as fresh as the
# last fetch, and a stale one reports main's commits as the branch's (JAN-814).
# Naming the commit is what lets a reader tell that red from a real one, so the
# output must carry it -- in the clean case and in the dirty one below.
HEAD_SHA="$(git -C "$HERE/.." rev-parse --short HEAD)"
if printf '%s' "$OUT" | grep -q "$HEAD_SHA"; then
    ok "--branch names the commit it compared against"
else
    bad "--branch names the commit it compared against" \
        "no $HEAD_SHA in: $OUT"
fi

# The commit before the last one that touched manual.pdf. HEAD differs from it
# in that file by construction, so --branch must say so.
GUIDE_REV="$(git -C "$HERE/.." log -1 --format=%H -- apps/webcreator/manual.pdf)"
if [ -n "$GUIDE_REV" ] && git -C "$HERE/.." rev-parse -q --verify "$GUIDE_REV^" >/dev/null; then
    OUT="$(python3 "$CHECK" --branch "$GUIDE_REV^" 2>&1)"
    if [ $? -eq 0 ]; then
        bad "--branch reports a guide change" "exited 0 against $GUIDE_REV^"
    elif printf '%s' "$OUT" | grep -q 'apps/webcreator/manual.pdf'; then
        ok "--branch reports a guide change, naming the file"
    else
        bad "--branch reports a guide change, naming the file" "said: $OUT"
    fi
    BASE_SHA="$(git -C "$HERE/.." rev-parse --short "$GUIDE_REV^")"
    if printf '%s' "$OUT" | grep -q "$BASE_SHA"; then
        ok "--branch names the base in the report too, not only when clean"
    else
        bad "--branch names the base in the report too, not only when clean" \
            "no $BASE_SHA in: $OUT"
    fi
else
    printf '  skip  --branch reports a guide change (no such commit here)\n'
fi

OUT="$(python3 "$CHECK" --branch no-such-ref-xyzzy 2>&1)"
if [ $? -eq 0 ]; then
    bad "--branch refuses an unknown base" "exited 0, so a typo reads as clean"
else
    ok "--branch refuses an unknown base rather than passing"
fi

printf '%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
