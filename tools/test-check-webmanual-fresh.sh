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
# The staleness is made by editing apps/webcreator/manual.html in place and
# putting it back afterwards, including on a crash or a Ctrl-C. The file is
# 3.5 MB of committed artefact; losing it to an interrupted test would be a
# poor trade for a lint, so the restore is a trap and the test refuses to start
# if the working copy is already dirty.
set -uo pipefail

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

printf '%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
