#!/usr/bin/env bash
# Tests tools/check-no-personal-data.py against faults we introduce ourselves.
#
#   tools/test-check-no-personal-data.sh          # ~10s, seven cases
#   tools/test-check-no-personal-data.sh --real   # + the JAN-846 leak itself, ~40s
#
# Nothing in the tree is edited: every fault is a file in a temp directory,
# passed to the guard by path. The made-up address is assembled at run time
# (ADDR below), because spelt out whole in this tracked file it would be a hit
# for the guard's own default run -- which is how CI first caught it.
#
#   1. the committed tree, with no local literals list, must pass
#   2. a postcode in source text must fail
#   3. ... and the report must not contain it -- CI logs on a public repo are
#      public, and a guard that echoes the match is the third incident
#   4. the same postcode drawn into a PNG must fail under --deep: the two real
#      incidents were both pixels
#   5. a /home/<user>/ path in a published file must fail
#   6. a string from a local literals list must fail, ignoring case and spacing,
#      and must not be echoed either
#   7. the allowlisted JAN-846 placeholder must pass -- the quiet case, tested
#      as hard as the loud ones
#
# --real fetches refs/pull/107/head (535ced6), which JAN-846 found still serves
# a WEBcreator guide built from the real address, and requires --deep to fail
# on the picture at manual.html:649. That is the positive the card asked for;
# it is opt-in because it needs the network and half a minute of OCR.
set -uo pipefail
export PYTHONDONTWRITEBYTECODE=1

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$HERE/.." && pwd)"
CHECK="$HERE/check-no-personal-data.py"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export PERSONAL_DATA_LITERALS="$TMP/no-such-list"
export ADDR="12 Nowhere ""Lane, Testtown ZZ9 9""ZZ"   # postcode-shaped, and nobody's

fails=0
pass() { printf 'ok    %s\n' "$1"; }
fail() { printf 'FAIL  %s\n' "$1"; fails=$((fails + 1)); }
expect() {  # expect <0|1> <name> <out-file> -- <guard args...>
    local want="$1" name="$2" out="$3"; shift 4
    python3 "$CHECK" "$@" >"$out" 2>&1
    local got=$?
    if [ "$got" = "$want" ]; then pass "$name"; else fail "$name (exit $got, wanted $want)"; sed 's/^/      /' "$out"; fi
}

expect 0 "1 committed tree passes" "$TMP/1.out" --

printf "addr = '%s'\n" "$ADDR" >"$TMP/leak.py"
expect 1 "2 postcode in source fails" "$TMP/2.out" -- "$TMP/leak.py"
if grep -q 'ZZ9' "$TMP/2.out"; then fail "3 report echoes the match"; else pass "3 report does not echo the match"; fi

python3 - "$TMP/leak.png" <<'EOF'
import os, sys
from PIL import Image, ImageDraw, ImageFont
im = Image.new("RGB", (700, 60), "white")
try:
    font = ImageFont.truetype("DejaVuSans.ttf", 22)
except OSError:
    font = ImageFont.load_default(size=22)
ImageDraw.Draw(im).text((10, 15), "Location: " + os.environ["ADDR"], fill="black", font=font)
im.save(sys.argv[1])
EOF
expect 1 "4 postcode in a picture fails under --deep" "$TMP/4.out" -- --deep "$TMP/leak.png"

printf '<p>Saved to /home/someone/Documents/letter.pdf</p>\n' >"$TMP/manual.html"
expect 1 "5 home path in a published file fails" "$TMP/5.out" -- "$TMP/manual.html"

printf '# comment\nsecret  STREET-name\n' >"$TMP/literals"
printf "x = 'the Secret Street Name is here'\n" >"$TMP/lit.py"
PERSONAL_DATA_LITERALS="$TMP/literals" expect 1 "6 local literal fails" "$TMP/6.out" -- "$TMP/lit.py"
if grep -qi 'secret' "$TMP/6.out"; then fail "6 report echoes the literal"; fi

printf "p = 'e.g.  221B Baker Street, London NW1 6XE   or   Paris'\n" >"$TMP/ok.py"
expect 0 "7 allowlisted placeholder passes" "$TMP/7.out" -- "$TMP/ok.py"

if [ "${1:-}" = "--real" ]; then
    git -C "$ROOT" fetch -q origin refs/pull/107/head 2>/dev/null
    if git -C "$ROOT" cat-file -e 535ced6:apps/webcreator/manual.html 2>/dev/null; then
        git -C "$ROOT" show 535ced6:apps/webcreator/manual.html >"$TMP/manual-535ced6.html"
        expect 1 "real: 535ced6's guide fails under --deep" "$TMP/r.out" -- --deep "$TMP/manual-535ced6.html"
        grep -q 'manual-535ced6.html:649 ' "$TMP/r.out" && pass "real: names the picture at line 649" \
            || fail "real: did not name line 649"
    else
        fail "real: could not fetch 535ced6"
    fi
fi

[ "$fails" = 0 ] && echo "test-check-no-personal-data: all ok" || echo "test-check-no-personal-data: $fails failed"
[ "$fails" = 0 ]
