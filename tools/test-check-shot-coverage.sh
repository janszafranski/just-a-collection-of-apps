#!/usr/bin/env bash
# Tests tools/check-shot-coverage.py against faults we introduce ourselves.
#
#   tools/test-check-shot-coverage.sh        # ~2s, six cases, no Qt and no session
#
# The guard proves two different things and both of them are invisible when
# they break, which is the argument for testing the guard rather than trusting
# it:
#
#   - JAN-959's rule, that every cap the site publishes has a shooter behind
#     it. A cap with no shooter is replaced by hand or not at all, and the
#     hand-composed November set drifting from its own captions is what that
#     costs.
#   - JAN-967's rule, that the shooter's output then SURVIVES the next
#     `build-site.py` run. `shoot-site.sh` wrote `screenshot.png` into
#     `docs/assets/` while build-site.py's `main()` copied the app's own copy
#     over that path on every run, so a re-shoot was reverted with no error
#     and nothing red. It had never bitten -- both copies were identical to
#     the byte -- so there was no symptom to notice, only the next person to
#     re-shoot.
#
# A guard against a silent fault that has itself gone silent is worse than no
# guard, because it also stops anyone looking by hand. So the case that must
# stay QUIET is tested as hard as the five that must shout:
#
#   1. the committed tree, which must pass and exit 0
#   2. `dir:` dropped from shoot-site.sh's screenshot.png row -- the shot goes
#      back into docs/assets/ and build-site.py clobbers it. This is JAN-967
#      itself, and on main before that card this case is what main looked like.
#   3. build-site.py's propagating copy deleted -- the mirror fault. The shot
#      is no longer clobbered and no longer reaches the page either, which is
#      exactly as quiet and is the fault the JAN-967 fix could have introduced.
#   4. OUT_DIR renamed, so the guard cannot tell where a shooter writes
#   5. the SHOTS table emptied, so the guard cannot see what a shooter shoots
#   6. a cap renamed in the SHOTS table, which orphans the published cap and
#      the shooter row in one edit (JAN-959's two rules, in both directions)
#
# 4 and 5 are the ones worth the most. They are this file's subject matter one
# level up: a guard that reads another file's table passes vacuously the day
# that table moves, and "no faults" then means "I read nothing" rather than
# "nothing is wrong".
#
# The faults are made by editing tools/shoot-site.sh and tools/build-site.py in
# place and putting them back afterwards, including on a crash or a Ctrl-C --
# so the restore is a trap, and the test refuses to start if either file is
# already dirty.
set -uo pipefail

# This test mutates build-site.py, and the guard it drives imports exactly that
# file through `exec_module`. That makes it one of the things that leaves a
# (mtime, size)-keyed bytecode cache behind, and the mutations here are small
# enough to land on the same size -- which is the whole of JAN-966, and would
# have this test read its own previous case's build-site.py. See
# tools/check-all.py's "A stale bytecode cache can make every one of them lie".
export PYTHONDONTWRITEBYTECODE=1

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$HERE/.." && pwd)"
CHECK="$HERE/check-shot-coverage.py"
SHOOTER="$HERE/shoot-site.sh"
BUILDER="$HERE/build-site.py"
for f in "$CHECK" "$SHOOTER" "$BUILDER"; do
    [ -f "$f" ] || { printf 'not found: %s\n' "$f" >&2; exit 2; }
done

if ! git -C "$ROOT" diff --quiet -- tools/shoot-site.sh tools/build-site.py; then
    printf 'tools/shoot-site.sh or tools/build-site.py has uncommitted changes; '\
'this test rewrites both and will not run over work in progress\n' >&2
    exit 2
fi

PASS=0
FAIL=0
ok()  { PASS=$((PASS + 1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf '  FAIL  %s\n' "$1"; printf '        %s\n' "$2"; }

WORK="$(mktemp -d "${TMPDIR:-/tmp}/shot-coverage-test.XXXXXX")"
cp "$SHOOTER" "$WORK/shoot-site.sh"
cp "$BUILDER" "$WORK/build-site.py"
restore() {
    cp "$WORK/shoot-site.sh" "$SHOOTER"
    cp "$WORK/build-site.py" "$BUILDER"
}
trap 'restore; rm -rf "$WORK"' EXIT

# Run the guard and say what it did. Writes the output to $OUT for the caller
# to grep, and echoes the exit status.
run_guard() {  # run_guard -> rc, output in $OUT
    OUT="$(python3 "$CHECK" 2>&1)"
    return $?
}

# A case that must be reported: make the edit, expect a non-zero exit and a
# fault whose text names the thing. The message is asserted and not just the
# exit code, because five of these six would exit 1 on the wrong fault and a
# guard that is right for the wrong reason is the next person's afternoon.
expect_fault() {  # expect_fault <name> <text the fault must contain>
    local name="$1" want="$2"
    if run_guard; then
        bad "$name" "exited 0; the fault was not reported at all"
    elif [[ "$OUT" != *"$want"* ]]; then
        bad "$name" "reported something else: ${OUT//$'\n'/ | }"
    else
        ok "$name"
    fi
    restore
}

printf '\ncheck-shot-coverage.py, six cases\n\n'

# ---- 1. the committed tree, which must be quiet -------------------------
if run_guard; then
    ok "the committed tree passes"
else
    bad "the committed tree passes" "exited non-zero: ${OUT//$'\n'/ | }"
fi

# ---- 2. JAN-967 itself --------------------------------------------------
sed -i 's| --no-startup dir:apps/webcreator/assets| --no-startup|' "$SHOOTER"
expect_fault "a shot written where build-site.py copies over it is reported" \
             "a re-shoot is reverted by the next build"

# ---- 3. the mirror fault ------------------------------------------------
python3 - "$BUILDER" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1])
text = p.read_text(encoding="utf-8")
copy = ('    shutil.copy2(ROOT / "apps" / "webcreator" / "assets" / "screenshot.png",\n'
        '                 DOCS / "assets" / "screenshot.png")\n')
if copy not in text:
    sys.exit("the screenshot.png copy is not where this test expects it in build-site.py")
p.write_text(text.replace(copy, ""), encoding="utf-8")
PY
expect_fault "a shot that never reaches the page is reported" \
             "never reaches the page"

# ---- 4. the guard cannot see where a shooter writes ---------------------
sed -i 's|^OUT_DIR="\$here/docs/assets"|OUT_DIR="${SOMEWHERE_ELSE}"|' "$SHOOTER"
expect_fault "a shooter with no readable OUT_DIR is reported" \
             "no OUT_DIR default parsed"

# ---- 5. the guard cannot see what a shooter shoots ----------------------
python3 - "$SHOOTER" <<'PY'
import re, sys, pathlib
p = pathlib.Path(sys.argv[1])
text = p.read_text(encoding="utf-8")
new, n = re.subn(r'^SHOTS="\n.*?^"$', 'SHOTS="\n"', text, flags=re.S | re.M)
if n != 1:
    sys.exit(f"expected one SHOTS block in shoot-site.sh, found {n}")
p.write_text(new, encoding="utf-8")
PY
expect_fault "a shooter with an emptied SHOTS table is reported" \
             "no SHOTS rows parsed"

# ---- 6. JAN-959's two rules, in one edit --------------------------------
sed -i 's|^shot-hub\.png |shot-hubb.png |' "$SHOOTER"
expect_fault "a cap whose shooter row was renamed is reported" \
             "no shooter takes it"

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ] || exit 1
