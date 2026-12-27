#!/usr/bin/env bash
# Tests that every apps/*/install.sh resolves its destinations from the desktop
# session rather than from the shell it is run in.
#
#   tools/test-install-destinations.sh
#
# The point of this file is the negative controls. A test that only asserted
# "--where prints /home/jan/..." would pass just as happily against the old
# three lines these installers used to open with,
#
#     BIN="$HOME/.local/bin"
#     DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
#     APPS="$DATA/applications"
#
# when it is run from a normal login shell — which is the only shell anyone
# ever runs a test suite from. So each installer is interrogated under an
# environment shaped exactly like an agent run's ($HOME and $XDG_DATA_HOME
# rewritten into a /tmp sandbox that is deleted when the run ends), and the
# suite also runs the old rules against that same environment to prove they
# land in the sandbox and that the test can therefore bite. See JAN-78 for the
# five installers this had already caught out, and JAN-157 for these seven.
set -uo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
APPS=(collectionofapps digitalartist draw movie pagecreator paint socialscheduler webcreator)

PASS=0
FAIL=0
PYC_SEEN=0
ok()  { PASS=$((PASS + 1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf '  FAIL  %s\n' "$1"; printf '        %s\n' "$2"; }

REAL_HOME="$(getent passwd "$(id -u)" | cut -d: -f6)"
SANDBOX="$(mktemp -d "${TMPDIR:-/tmp}/jaca-test-sandbox.XXXXXX")"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/jaca-test.XXXXXX")"
trap 'rm -rf "$SANDBOX" "$WORK"' EXIT
mkdir -p "$SANDBOX/config" "$SANDBOX/share" "$SANDBOX/.local/bin"

# An agent run, in its exact shape: a throwaway home, and XDG roots inside it.
agent_env=(HOME="$SANDBOX"
           XDG_CONFIG_HOME="$SANDBOX/config"
           XDG_DATA_HOME="$SANDBOX/share"
           XDG_STATE_HOME="$SANDBOX/state")

echo "the real home is $REAL_HOME; the simulated agent sandbox is $SANDBOX"
echo

# --- the negative control, first ---------------------------------------------
# Everything below is only meaningful if the rules these installers used to use
# would have failed in this environment. Check that before checking anything
# else, so a sandbox that stopped being a sandbox is reported as a broken test
# rather than as seven passing installers.
echo "negative control — the rules these installers replaced:"
for rule in '$HOME/.local/bin' \
            '${XDG_DATA_HOME:-$HOME/.local/share}' \
            '$HOME/.config' \
            '${XDG_CONFIG_HOME:-$HOME/.config}'; do
    answer="$(env "${agent_env[@]}" bash -c "printf %s \"$rule\"")"
    case "$answer" in
        "$SANDBOX"*) ok "\"$rule\" lands in the sandbox ($answer)" ;;
        *) bad "\"$rule\" lands in the sandbox" \
               "got '$answer', so this environment does not reproduce an agent run" ;;
    esac
done
echo

# --- --where, under that environment -----------------------------------------
# Every path the installer would write to must be under the real home, and none
# may be inside the sandbox. The "from:" lines are skipped: they are prose that
# quotes the rejected sandbox value on purpose, which is the resolver reporting
# correctly rather than a destination.
echo "--where destinations:"
for app in "${APPS[@]}"; do
    where="$(env "${agent_env[@]}" bash "$REPO/apps/$app/install.sh" --where 2>&1)"
    if [ -z "$where" ]; then
        bad "$app --where prints its destinations" "it printed nothing"
        continue
    fi
    problems=""
    while read -r path; do
        case "$path" in
            "$SANDBOX"*) problems+="$path is inside the sandbox; " ;;
            "$REAL_HOME"|"$REAL_HOME"/*) ;;
            *) problems+="$path is outside $REAL_HOME; " ;;
        esac
    done < <(printf '%s\n' "$where" | grep -v 'from:' | grep -o '/[^ ]*')
    if [ -z "$problems" ]; then
        ok "$app resolves every destination under $REAL_HOME"
    else
        bad "$app resolves every destination under $REAL_HOME" "$problems"
    fi
done
echo

# --- the bytecode the JAN-246 cases below need --------------------------------
# Those cases need a .pyc inside a reference install, and a .pyc is generated
# rather than committed: .gitignore calls __pycache__ generated, and the only
# one an install ever carries is whatever the interpreter happened to leave in
# assets/serif-reader after something imported the vendored reader. A fresh
# clone has never imported it, so the guard found nothing, and the PYC_SEEN
# backstop at the bottom turned "the cases did not run" into a FAIL on every
# new worktree while passing in a checkout somebody had run an app from
# (JAN-901). Compile them here instead of hoping the tree already has some.
#
# It has to be the repository's copy and not the installed one: jaca_check
# walks the REFERENCE tree and compares each file it finds to the live one, so
# bytecode that exists only in the live install is never visited at all and the
# rewrite case below could not bite. Compiling here puts the same bytes on both
# sides, so this adds nothing to the problem count — which the first case then
# asserts. The output is gitignored and is byte-for-byte what running any of
# these apps writes, so it is left where it lands rather than cleaned up.
if ! python3 -m compileall -q "$REPO/assets/serif-reader/serif" \
        >"$WORK/compileall.log" 2>&1; then
    bad "the vendored serif reader compiles to bytecode" \
        "$(tail -3 "$WORK/compileall.log")"
fi

# --- --check bites ------------------------------------------------------------
# A --check that cannot fail is decoration. Build a reference install into a
# throwaway tree, point --check at it, then damage it and require --check to
# notice. JACA_REFERENCE_BUILD keeps this offline: no apt, no pip, no caches.
echo "--check notices a damaged install:"
for app in "${APPS[@]}"; do
    tree="$WORK/$app"
    mkdir -p "$tree"
    if ! JACA_REFERENCE_BUILD=1 \
         XDG_SESSION_PATHS_HOME="$tree" \
         XDG_SESSION_PATHS_XDG_CONFIG_HOME="$tree/config" \
         XDG_SESSION_PATHS_XDG_DATA_HOME="$tree/share" \
         XDG_SESSION_PATHS_BIN_DIR="$tree/bin" \
         bash "$REPO/apps/$app/install.sh" >"$tree/log" 2>&1; then
        bad "$app builds a reference install" "$(tail -3 "$tree/log")"
        continue
    fi

    check() { # check <extra env...>
        JACA_REFERENCE_BUILD= \
        XDG_SESSION_PATHS_HOME="$tree" \
        XDG_SESSION_PATHS_XDG_CONFIG_HOME="$tree/config" \
        XDG_SESSION_PATHS_XDG_DATA_HOME="$tree/share" \
        XDG_SESSION_PATHS_BIN_DIR="$tree/bin" \
            bash "$REPO/apps/$app/install.sh" --check 2>&1 \
            | grep -c '^  - ' || true
    }

    # How many problems --check reports about an install it just built. Not
    # asserted to be zero: on a machine with no PySide6 at all the launcher
    # cannot run, and that is a true finding rather than a test failure.
    before="$(check)"

    # Generated bytecode is not the install. The interpreter rewrites a .pyc
    # under the install directory the first time the app imports the package
    # beside it, so comparing those bytes reported "2 problem(s)" against a
    # MOVIEeditor install that was byte-for-byte the checkout (JAN-246).
    # Rewrite one where an app bundles one and require the count to stay put —
    # then damage a source file in that same package, to prove the skip is
    # scoped to the bytecode and has not blunted the tree it sits in.
    pyc="$(find "$tree/share/$app" -name '*.pyc' -print -quit 2>/dev/null)"
    if [ -n "$pyc" ]; then
        PYC_SEEN=$((PYC_SEEN + 1))
        name="${pyc#"$tree/share/"}"

        printf 'rewritten by tools/test-install-destinations.sh' >> "$pyc"
        noisy="$(check)"
        if [ "$noisy" -eq "$before" ]; then
            ok "$app --check ignores a rewritten $name (still $before problems)"
        else
            bad "$app --check ignores a rewritten $name" \
                "it reported $before problems before the rewrite and $noisy after"
        fi

        rm -f "$pyc"
        gone="$(check)"
        if [ "$gone" -eq "$before" ]; then
            ok "$app --check ignores a deleted $name (still $before problems)"
        else
            bad "$app --check ignores a deleted $name" \
                "it reported $before problems before and $gone with the bytecode gone"
        fi

        # The source the bytecode was compiled from, in the same directory.
        src="$(find "${pyc%/__pycache__/*}" -maxdepth 1 -name '*.py' -print -quit)"
        if [ -z "$src" ]; then
            bad "$app bundles source beside $name" "no .py in ${pyc%/__pycache__/*}"
        else
            cp -p "$src" "$tree/pristine.py"
            printf '\n# damaged by tools/test-install-destinations.sh\n' >> "$src"
            stale="$(check)"
            if [ "$stale" -gt "$before" ]; then
                ok "$app --check still reports a stale ${src#"$tree/share/"} ($before → $stale problems)"
            else
                bad "$app --check still reports a stale ${src#"$tree/share/"}" \
                    "it reported $before problems before the damage and $stale after — skipping bytecode has blunted the check"
            fi
            cp -p "$tree/pristine.py" "$src"
            rm -f "$tree/pristine.py"
        fi
    fi

    payload="$tree/share/$app/$app.py"
    if [ ! -f "$payload" ]; then
        bad "$app installs $app.py" "no $payload after a reference build"
        continue
    fi
    printf '\n# damaged by tools/test-install-destinations.sh\n' >> "$payload"
    after="$(check)"
    if [ "$after" -gt "$before" ]; then
        ok "$app --check reports the damaged $app.py ($before → $after problems)"
    else
        bad "$app --check reports the damaged $app.py" \
            "it reported $before problems before the damage and $after after"
    fi

    rm -f "$payload"
    missing="$(check)"
    if [ "$missing" -gt "$before" ]; then
        ok "$app --check reports the missing $app.py ($before → $missing problems)"
    else
        bad "$app --check reports the missing $app.py" \
            "it reported $before problems before and $missing with the file gone"
    fi
done

# The bytecode cases above are inside an "if the app bundles one" guard, so a
# suite where no app did would report them as nothing at all rather than as a
# gap. MOVIEeditor, PAGEdesigner, PAINT and WEBcreator all bundle the `serif`
# reader, which is what the compileall above compiles; if that stops being
# true, the JAN-246 regression has stopped being tested and this says so.
if [ "$PYC_SEEN" -eq 0 ]; then
    bad "some app bundles compiled bytecode to exercise (JAN-246)" \
        "no .pyc in any reference install, so the bytecode cases ran against nothing"
fi
echo

# --- a reinstall keeps a hide stamp another repository put on the entry --------
# Every installer here used to rewrite its menu entry unconditionally, which
# dropped the two lines `graphicartist/install.sh --replace-draw` appends to
# hide the Python build's entry. So a routine reinstall reverted Jan's JAN-252
# decision and put two identically named GRAPHICartist entries back in his menu
# (JAN-254). Reinstall each app over its own reference install twice — once
# plain, once with a stamp on the entry — and require the stamp to survive, the
# unstamped entry not to change at all, and --check to stay quiet either way.
echo "a reinstall keeps the hide stamp (JAN-254):"
STAMP='NoDisplay=true
X-GraphicArtist-Hidden-By=graphicartist'

build() { # build <app> <tree>
    JACA_REFERENCE_BUILD=1 \
    XDG_SESSION_PATHS_HOME="$2" \
    XDG_SESSION_PATHS_XDG_CONFIG_HOME="$2/config" \
    XDG_SESSION_PATHS_XDG_DATA_HOME="$2/share" \
    XDG_SESSION_PATHS_BIN_DIR="$2/bin" \
        bash "$REPO/apps/$1/install.sh" >"$2/log" 2>&1
}

# How many problems --check reports about the install in a tree.
problems() { # problems <app> <tree>
    JACA_REFERENCE_BUILD= \
    XDG_SESSION_PATHS_HOME="$2" \
    XDG_SESSION_PATHS_XDG_CONFIG_HOME="$2/config" \
    XDG_SESSION_PATHS_XDG_DATA_HOME="$2/share" \
    XDG_SESSION_PATHS_BIN_DIR="$2/bin" \
        bash "$REPO/apps/$1/install.sh" --check 2>&1 \
        | grep -c '^  - ' || true
}

for app in "${APPS[@]}"; do
    tree="$WORK/hide-$app"
    mkdir -p "$tree"
    if ! build "$app" "$tree"; then
        bad "$app builds a reference install to reinstall over" "$(tail -3 "$tree/log")"
        continue
    fi
    entry="$tree/share/applications/$app.desktop"
    if [ ! -f "$entry" ]; then
        bad "$app installs $app.desktop" "no $entry after a reference build"
        continue
    fi
    cp -p "$entry" "$tree/pristine.desktop"
    quiet="$(problems "$app" "$tree")"

    # Unstamped: a reinstall must not add anything of its own.
    if ! build "$app" "$tree"; then
        bad "$app reinstalls over an unstamped entry" "$(tail -3 "$tree/log")"
        continue
    fi
    if cmp -s "$tree/pristine.desktop" "$entry"; then
        ok "$app leaves an unstamped $app.desktop byte-identical"
    else
        bad "$app leaves an unstamped $app.desktop byte-identical" \
            "$(diff "$tree/pristine.desktop" "$entry" | tr '\n' ' ')"
    fi

    # Stamped, the way --replace-draw stamps it.
    printf '%s\n' "$STAMP" >> "$entry"
    cp -p "$entry" "$tree/stamped.desktop"
    if ! build "$app" "$tree"; then
        bad "$app reinstalls over a stamped entry" "$(tail -3 "$tree/log")"
        continue
    fi
    if grep -q '^NoDisplay=true$' "$entry" && grep -q '^X-GraphicArtist-Hidden-By=' "$entry"; then
        ok "$app leaves a stamped $app.desktop hidden"
    else
        bad "$app leaves a stamped $app.desktop hidden" \
            "the stamp is gone after a reinstall: $(cat "$entry" | tr '\n' ' ')"
    fi
    if cmp -s "$tree/stamped.desktop" "$entry"; then
        ok "$app keeps the stamped $app.desktop byte-identical"
    else
        bad "$app keeps the stamped $app.desktop byte-identical" \
            "$(diff "$tree/stamped.desktop" "$entry" | tr '\n' ' ')"
    fi

    # And --check still calls a hidden entry the entry this checkout writes.
    stamped="$(problems "$app" "$tree")"
    if [ "$stamped" -eq "$quiet" ]; then
        ok "$app --check stays quiet about a hidden $app.desktop (still $quiet problems)"
    else
        bad "$app --check stays quiet about a hidden $app.desktop" \
            "it reported $quiet problems unstamped and $stamped stamped"
    fi
done
echo

# --- an install carries every file the app reads from beside itself -----------
# Each app names the files it loads from its own directory as
# os.path.join(HERE, '<file>') — HERE being the installed payload directory —
# and almost every such read is guarded by os.path.isfile, so a file the
# installer forgot is not an error but a quietly missing feature: a source-tree
# run shows CREATORsuite's Buy-Me-a-Coffee QR and an installed one did not
# (JAN-911). So read the names out of the source, and require every one that
# exists beside the source to exist beside the installed payload. A name with
# no file in the source tree (icon.png, written from icon-256.png; a manual.pdf
# an app does not ship) has nothing to compare and is skipped.
echo "an install carries what the app reads from beside itself (JAN-911):"
for app in "${APPS[@]}"; do
    tree="$WORK/reads-$app"
    mkdir -p "$tree"
    if ! build "$app" "$tree"; then
        bad "$app builds a reference install to look inside" "$(tail -3 "$tree/log")"
        continue
    fi
    names="$(grep -ohE "os\.path\.join\(_?HERE, *'[^'/]+'\)" "$REPO/apps/$app/$app.py" \
             | sed -E "s/.*'([^']+)'\)/\1/" | sort -u)"
    if [ -z "$names" ]; then
        bad "$app names files it reads from beside itself" \
            "no os.path.join(HERE, '...') in apps/$app/$app.py, so this case checks nothing"
        continue
    fi
    missing=""
    checked=0
    for f in $names; do
        [ -f "$REPO/apps/$app/$f" ] || continue
        checked=$((checked + 1))
        [ -f "$tree/share/$app/$f" ] || missing+="$f "
    done
    if [ -z "$missing" ]; then
        ok "$app installs all $checked file(s) it reads from beside itself"
    else
        bad "$app installs every file it reads from beside itself" \
            "not installed: $missing— the app reads these from $tree/share/$app"
    fi
done
echo

# --- the flags themselves -----------------------------------------------------
echo "flags:"
for app in "${APPS[@]}"; do
    if env "${agent_env[@]}" bash "$REPO/apps/$app/install.sh" --help >/dev/null 2>&1; then
        ok "$app --help exits 0"
    else
        bad "$app --help exits 0" "it exited $?"
    fi
    # An unrecognised flag must not fall through into an install: --wehre used
    # to install, silently and completely.
    env "${agent_env[@]}" bash "$REPO/apps/$app/install.sh" --wehre >/dev/null 2>&1
    status=$?
    if [ "$status" -eq 2 ]; then
        ok "$app rejects an unknown flag"
    else
        bad "$app rejects an unknown flag" "exited $status, expected 2"
    fi
done
echo

printf '%s passed, %s failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
