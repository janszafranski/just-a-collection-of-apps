# shellcheck shell=bash
# install-common.sh — the parts every apps/*/install.sh here shares: the
# destinations, resolved from the desktop SESSION rather than from the shell
# the installer happens to be running in, plus --where and --check, plus the
# guard that stops one branch's install taking another branch's off the
# machine.
#
# Why this file exists
# --------------------
# Every installer in this repository used to open with the same three lines:
#
#     BIN="$HOME/.local/bin"
#     DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
#     APPS="$DATA/applications"
#
# which trusts the environment the installer was started in. An installer here
# is very often run by an agent, and an agent run rewrites both $HOME and
# $XDG_DATA_HOME into a /tmp sandbox that is deleted when the run ends:
#
#     HOME=/tmp/paperclip-ai-.../   XDG_DATA_HOME=/tmp/.../share
#
# The script then installed the app completely, correctly and verifiably into a
# directory that disappeared with the run — and reported success. Getting the
# CREATORsuite row onto Jan's machine needed
#
#     HOME=/home/jan XDG_DATA_HOME=/home/jan/.local/share bash install.sh
#
# which is a thing no user should have to know (JAN-78, JAN-157).
#
# tools/xdg-session-paths.sh answers "where does this user's session actually
# look"; this file is the house shape built on top of it:
#
#   jaca_init <dir> <id> <label> "$@"   parse the flags, resolve destinations,
#                                       refuse a tree `main` has moved past,
#                                       and serve --where / --check / --help
#   jaca_install_desktop_entry          write the menu entry, keeping any hide
#                                       stamp the live one carries
#   $JACA_REFERENCE                     non-empty inside a --check reference
#                                       build: skip anything with a side
#                                       effect outside the throwaway tree
#
# Which commit is installed, and whether it is one that carries `main`, is
# tools/install-source-guard.sh — sourced here, so all seven applications are
# guarded and stamped without a line in any of their installers. The guard runs
# from jaca_init; the stamp is written from an EXIT trap, for the reason set out
# beside it.
#
# Nothing in here is specific to one app.

# Both of these live beside this file, in a repository checkout and in an app
# directory copied out on its own alike.
_JACA_TOOLS="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=xdg-session-paths.sh
. "$_JACA_TOOLS/xdg-session-paths.sh"
# shellcheck source=install-source-guard.sh
. "$_JACA_TOOLS/install-source-guard.sh"

# Set by --check in the reference build it starts, and by nothing else. A
# reference build writes into a throwaway tree, so it must not download a
# private Python environment, refresh the desktop's caches, or print the
# "Done, open it from your menu" ending.
JACA_REFERENCE="${JACA_REFERENCE_BUILD:-}"

JACA_CHECK=0
JACA_WHERE=0

jaca_help() {
    cat <<HELP
$JACA_LABEL — installs into the directories your desktop session reads.

  install.sh            install or upgrade
  install.sh --where    print the destinations, and where each one came from
  install.sh --check    report whether the install matches this checkout AND
                        whether it is where your session will find it
  install.sh --force    install even when main holds commits this tree does
                        not — a deliberate one-off, recorded as one
  install.sh --help     this text

Nothing here needs root. The destinations are resolved from the SESSION's
environment, never from this shell's — see tools/xdg-session-paths.sh for why
that distinction is load-bearing.

An install replaces the whole application, not just the change the branch you
are on made to it, so installing from a tree that main has moved past takes
other people's landed work off this machine. That is refused rather than
warned about; tools/install-source-guard.sh is the guard and the reasoning.
HELP
}

# Parse the flags, resolve the destinations, and answer --where/--check/--help
# before returning. Deliberately sets the caller's BIN/DATA/APPS/MIME/APPDIR:
# those are the names every installer here already used, and the whole point is
# that they stop being derived from $HOME.
jaca_init() { # jaca_init <installer dir> <id> <label> [args...]
    JACA_SELF="$1"
    JACA_ID="$2"
    JACA_LABEL="$3"
    shift 3

    local arg
    for arg in "$@"; do
        case "$arg" in
            --check) JACA_CHECK=1 ;;
            --where) JACA_WHERE=1 ;;
            # One escape, shared with the `cmake --install` path in
            # pagedesigner, which has no flags to pass: the flag sets the
            # environment variable the guard actually reads.
            --force) INSTALL_SOURCE_GUARD_FORCE=1 ;;
            -h|--help) jaca_help; exit 0 ;;
            *) printf 'unknown option: %s (try --help)\n' "$arg" >&2; exit 2 ;;
        esac
    done

    xdg_session_paths_resolve
    BIN="$XDGS_BIN_DIR"
    DATA="$XDGS_DATA_HOME"
    APPS="$DATA/applications"
    MIME="$DATA/mime"
    APPDIR="$DATA/$JACA_ID"

    if [ "$JACA_WHERE" = 1 ]; then
        jaca_where
        exit 0
    fi
    if [ "$JACA_CHECK" = 1 ]; then
        jaca_check
    fi

    # Past here we are installing. Two things happen in that case and in no
    # other: the tree is checked against `main`, and the commit it carries is
    # recorded beside the payload when the install finishes.
    #
    # Not in a reference build. One runs this same installer into a throwaway
    # tree from this same checkout, so the guard would reach the same verdict
    # twice — and a refusal would surface as "could not build a reference
    # install" rather than as the sentence the guard wrote. --check answers the
    # ancestry question itself, through jaca_check below.
    if [ -z "$JACA_REFERENCE" ]; then
        # $APPDIR as well as the checkout. The guard's second question is
        # whether this tree carries the commit already installed there, and it
        # cannot ask that without being shown the payload — two sibling
        # branches each one ahead of `main` are indistinguishable from each
        # other by topology alone, and that is JAN-412. $APPDIR is resolved a
        # few lines above, before anything installs, for exactly this.
        install_source_guard "$JACA_SELF" "$APPDIR"

        # An EXIT trap rather than a line at the bottom of seven installers.
        # Not for brevity: the eighth application added tomorrow is stamped the
        # day it is added rather than when someone remembers this file, which
        # is the same bargain --check's reference build strikes. It is handed
        # $? so that an install that died halfway leaves no stamp claiming a
        # commit whose files are not all there, and it prints nothing, because
        # the last word of a successful install should still be "open it from
        # your menu".
        #
        # Nothing here sets another EXIT trap — jaca_check's is set further
        # down a path that exits inside it, so the two never meet. An app
        # installer that needs one of its own has to call
        # jaca_trap_record_source from it.
        trap 'jaca_trap_record_source $?' EXIT

        printf '%s — installing for your session:\n' "$JACA_LABEL"
        xdg_session_paths_report
        echo
    fi
}

#: Write the installed commit beside the payload. Called from the EXIT trap
#: above with the script's exit status, so a failed install stamps nothing.
jaca_trap_record_source() { # jaca_trap_record_source <exit status>
    [ "$1" = 0 ] || return 0
    install_source_record "$JACA_SELF" "$APPDIR" || true
}

# ---- assets/ ---------------------------------------------------------------
# The fonts and PagePlus templates are repository resources like any other
# (assets/README.md says why they stopped being held out of git). They are
# shared by the whole suite rather than owned by one app, so finding and
# installing them lives here rather than six times over.

#: Echo the path of the repository's assets/ directory, or nothing.
#: An app directory is sometimes copied out on its own, without the rest of the
#: checkout around it — the same reason this file is looked for in two places.
jaca_assets_dir() {
    local c
    for c in "$JACA_SELF/../../assets" "$JACA_SELF/assets" "$_JACA_TOOLS/../assets"; do
        if [ -d "$c" ]; then (cd -- "$c" && pwd); return 0; fi
    done
    return 1
}

#: Install assets/fonts into the session's font directory, so every program on
#: the machine sees them and not just this suite — the Linux half of "a new
#: machine gets EVERYTHING". Idempotent: unchanged faces are left alone.
#:
#: The destination is one directory, `just-a-licensed`, holding the roots
#: assets/fonts uses, so the provenance survives the install and an uninstall
#: is one `rm -rf`.
#: A face that is already installed SOMEWHERE ELSE under the font root is left
#: where it is rather than installed a second time. Jan's machine already has
#: 249 of these, put there by serif-archive/tools/fontinstall.py before any of
#: them were in git; copying them in again would give fontconfig two identical
#: files per family to choose between, which is the exact thing fontinstall.py
#: refuses to do. Identity is the SHA-256, not the name.
jaca_install_licensed_fonts() {
    local assets dest n copied skipped src rel out sum other
    assets="$(jaca_assets_dir)" || return 0
    [ -d "$assets/fonts" ] || return 0

    dest="$DATA/fonts/just-a-licensed"
    n="$(find "$assets/fonts" -type f \( -iname '*.ttf' -o -iname '*.otf' -o -iname '*.ttc' \) | wc -l)"
    [ "$n" -gt 0 ] || return 0
    printf '\033[1;36m::\033[0m %s\n' "Installing $n licensed typefaces"

    copied=0; skipped=0
    while IFS= read -r src; do
        rel="${src#"$assets/fonts/"}"
        out="$dest/$rel"
        [ -f "$out" ] && { skipped=$((skipped + 1)); continue; }

        # Same basename elsewhere under the font root: compare the bytes before
        # deciding it is the same face.
        other=""
        if [ -d "$DATA/fonts" ]; then
            sum="$(sha256sum "$src" | cut -d' ' -f1)"
            while IFS= read -r cand; do
                # find printing nothing still feeds one empty line through a
                # heredoc, and sha256sum '' is an error per face, 817 times.
                [ -n "$cand" ] || continue
                case "$cand" in "$dest"/*) continue ;; esac
                if [ "$(sha256sum "$cand" | cut -d' ' -f1)" = "$sum" ]; then other="$cand"; break; fi
            done <<EOF
$(find "$DATA/fonts" -type f -name "$(basename "$src")" 2>/dev/null)
EOF
        fi
        if [ -n "$other" ]; then skipped=$((skipped + 1)); continue; fi

        install -Dm644 "$src" "$out"
        copied=$((copied + 1))
    done <<EOF
$(find "$assets/fonts" -type f \( -iname '*.ttf' -o -iname '*.otf' -o -iname '*.ttc' \) | sort)
EOF

    # The manifest travels with them: it is how "what is installed is what is
    # committed" is answerable on the machine rather than only in the checkout.
    [ -f "$assets/fonts/MANIFEST.tsv" ] && install -Dm644 "$assets/fonts/MANIFEST.tsv" "$dest/MANIFEST.tsv"

    printf '   %s\n' "$copied installed, $skipped already on this machine"
    if [ -z "$JACA_REFERENCE" ] && [ "$copied" -gt 0 ]; then
        command -v fc-cache >/dev/null && fc-cache -f "$dest" >/dev/null 2>&1 || true
    fi
}

#: Copy a directory out of assets/ into the app's payload, where the app looks
#: for it. Used for the PagePlus templates, which only PAGEdesigner reads.
jaca_install_asset_tree() { # jaca_install_asset_tree <name> [dest name]
    local assets src dest
    assets="$(jaca_assets_dir)" || return 0
    src="$assets/$1"
    [ -d "$src" ] || return 0
    dest="$APPDIR/${2:-$1}"
    printf '\033[1;36m::\033[0m %s\n' "Installing $1 ($(du -sh "$src" | cut -f1))"
    install -d "$dest"
    cp -ru "$src/." "$dest/" 2>/dev/null || cp -r "$src/." "$dest/"
}

jaca_where() {
    printf '%s destinations:\n' "$JACA_LABEL"
    xdg_session_paths_report
    echo
    printf '  %-14s %s\n' 'command' "$BIN/$JACA_ID"
    printf '  %-14s %s\n' 'payload' "$APPDIR"
    # Which commit the payload actually came from, read back out of it — the
    # one question about an install that the checkout you are standing in
    # cannot answer (JAN-368).
    install_source_report "$APPDIR"
    printf '  %-14s %s\n' 'menu'    "$APPS/$JACA_ID.desktop"
    printf '  %-14s %s\n' 'icons'   "$DATA/icons/hicolor/<size>/apps/$JACA_ID.png"
    if [ "${JACA_MIME:-0}" = 1 ]; then
        printf '  %-14s %s\n' 'file type' "$MIME/packages/$JACA_ID.xml"
    fi
    # These installers write no config root at all — the apps do, through
    # QSettings, under the session's XDG_CONFIG_HOME. Naming where that is
    # beats implying this script puts something there.
    printf '  %-14s %s\n' 'settings' "under $XDGS_CONFIG_HOME (the app writes it, not this script)"
}

# ---- the menu entry, and the hide stamp another repository may have put on it --
#
# The Qt build of GRAPHICartist ships its own menu entry under the same name as
# apps/draw's, and resolves the collision with
# `graphicartist/install.sh --replace-draw`, which appends
#
#     NoDisplay=true
#     X-GraphicArtist-Hidden-By=graphicartist
#
# to apps/draw's entry rather than deleting another repository's file — so
# `--restore-draw` can undo exactly what it did. Jan chose that hide on JAN-252.
#
# The Qt build of PAGEdesigner does the same thing to apps/pagecreator's entry,
# with `pagedesigner/install.sh --replace` / `--restore` and a stamp reading
#
#     NoDisplay=true
#     X-PAGEdesigner-Hidden-By=pagedesigner
#
# Jan chose that hide too, on JAN-252 (`pagedesigner_menu` = replace), and it
# is why the second pattern below matches `X-<anything>-Hidden-By=` rather than
# GRAPHICartist's spelling: the pattern was already general enough to cover a
# second app for free, and that was checked against the real stamp rather than
# assumed (JAN-210). A third rebuild needs no change here either.
#
# Two things here have to agree about those two lines, which is why the patterns
# are written once: --check must not call a hidden entry a stale install, and
# install must not drop the stamp while rewriting the entry. It used to. Every
# installer here rewrote its entry unconditionally, so a routine reinstall
# reverted the decision and put two identically named entries back in the menu
# (JAN-254).
_JACA_HIDDEN_PATTERNS=(-e '^NoDisplay=true$' -e '^X-[A-Za-z-]*-Hidden-By=')

#: Echo the hide stamp on a desktop entry, in file order, or nothing.
jaca_hidden_lines() { # jaca_hidden_lines <entry>
    [ -f "$1" ] || return 0
    grep "${_JACA_HIDDEN_PATTERNS[@]}" "$1" || true
}

#: `xdg-mime default`, under the SESSION's XDG roots rather than this shell's.
#:
#: Every destination in here is resolved through xdg-session-paths.sh, and
#: `xdg-mime` was the one thing that was not: it reads XDG_CONFIG_HOME out of
#: the environment it is handed, so run from a shell whose roots are not the
#: session's — an agent sandbox, a systemd unit, a terminal with a stale
#: export — it writes the preference into a mimeapps.list the desktop never
#: reads. That is JAN-78's fault in a different file, and worse for being
#: silent: the install reports success and the double-click still opens the
#: other application. Found while adding the .ppp association in JAN-263,
#: which went into a /tmp mimeapps.list on its first run and looked fine.
#:
#: XDG_DATA_HOME as well as XDG_CONFIG_HOME, because xdg-mime looks the entry
#: up under the data roots before it will record a preference for it.
jaca_xdg_mime_default() { # jaca_xdg_mime_default <entry> <type>...
    command -v xdg-mime >/dev/null || return 0
    local entry="$1" type
    shift
    for type in "$@"; do
        HOME="$XDGS_HOME" \
        XDG_CONFIG_HOME="$XDGS_CONFIG_HOME" \
        XDG_DATA_HOME="$XDGS_DATA_HOME" \
            xdg-mime default "$entry" "$type" 2>/dev/null || true
    done
}

#: Echo the entry that opens <type> today, under the same roots. Nothing when
#: no handler is registered or xdg-mime is not installed.
#:
#: Ask this BEFORE an entry starts claiming a type it did not claim before.
#: With no preference recorded the desktop takes the first handler in cache
#: order, so merely claiming a type can take it: adding
#: `application/x-serif-webplus` to WEBcreator moved Jan's 12 existing WebPlus
#: sites off `just a WEBwriter` without anyone choosing that (JAN-263). Paired
#: with jaca_xdg_mime_default afterwards, this records what was already there
#: instead of making the choice.
jaca_mime_default() { # jaca_mime_default <type>
    command -v xdg-mime >/dev/null || return 0
    HOME="$XDGS_HOME" \
    XDG_CONFIG_HOME="$XDGS_CONFIG_HOME" \
    XDG_DATA_HOME="$XDGS_DATA_HOME" \
        xdg-mime query default "$1" 2>/dev/null || true
}

#: Install this app's menu entry, carrying across any hide stamp.
#:
#: The shipped .desktop says `Exec=<id>`, which only works if the command
#: directory is on PATH — and a desktop launcher often has a shorter PATH than
#: your shell — so the absolute path is written in here.
jaca_install_desktop_entry() {
    local src="$JACA_SELF/$JACA_ID.desktop" dest="$APPS/$JACA_ID.desktop" hidden
    hidden="$(jaca_hidden_lines "$dest")"
    install -d "$APPS"
    sed "s|^Exec=$JACA_ID|Exec=$BIN/$JACA_ID|" "$src" > "$dest"
    if [ -n "$hidden" ]; then
        printf '%s\n' "$hidden" >> "$dest"
    fi
    chmod 644 "$dest"
}

# cmp, except that a desktop entry another installer has HIDDEN still counts as
# the entry this checkout writes. Calling that a stale install would be a false
# alarm, and one nothing here can fix.
jaca_same() { # jaca_same <reference file> <live file>
    if cmp -s "$1" "$2"; then
        return 0
    fi
    case "$2" in
        *.desktop) ;;
        *) return 1 ;;
    esac
    local stripped
    stripped="$(grep -v "${_JACA_HIDDEN_PATTERNS[@]}" "$2" || true)"
    [ "$stripped" = "$(cat "$1")" ]
}

#: Is every face in assets/fonts on this machine? Names the first few that are
#: not, and the count, into the array named by $1.
#:
#: By content, not by path: the installer deliberately does not re-copy a face
#: already installed elsewhere under the font root, so "is it at
#: fonts/just-a-licensed/<root>/<name>" is the wrong question and
#: "is this exact face anywhere fontconfig looks" is the right one.
jaca_check_licensed_fonts() { # jaca_check_licensed_fonts <array name>
    local -n _out="$1"
    local assets missing=0 shown=0 src sum
    assets="$(jaca_assets_dir)" || return 0
    [ -d "$assets/fonts" ] || return 0
    [ -d "$DATA/fonts" ] || { _out+=("no fonts are installed under $DATA/fonts"); return 0; }

    # One pass over what is installed, then a lookup per committed face.
    local installed
    installed="$(find "$DATA/fonts" -type f \( -iname '*.ttf' -o -iname '*.otf' -o -iname '*.ttc' \) \
        -exec sha256sum {} + 2>/dev/null | cut -d' ' -f1 | sort -u)"

    while IFS= read -r src; do
        [ -n "$src" ] || continue
        sum="$(sha256sum "$src" | cut -d' ' -f1)"
        case "$installed" in
            *"$sum"*) ;;
            *)  missing=$((missing + 1))
                if [ "$shown" -lt 5 ]; then
                    _out+=("the typeface ${src#"$assets/fonts/"} is not installed under $DATA/fonts")
                    shown=$((shown + 1))
                fi ;;
        esac
    done <<EOF
$(find "$assets/fonts" -type f \( -iname '*.ttf' -o -iname '*.otf' -o -iname '*.ttc' \))
EOF

    if [ "$missing" -gt 5 ]; then
        _out+=("...and $((missing - 5)) more of the licensed typefaces (run install.sh)")
    fi
}

# --check. Four questions, and the last two are the ones that were never asked.
#
#   1. Does what is installed match this checkout? Answered by building a
#      pristine reference install into a throwaway tree and comparing it file
#      by file, so a file added to an installer tomorrow is covered the day it
#      is added rather than when someone remembers to list it here.
#   2. Is it in the directories this session reads, with nothing of this app
#      orphaned in the ones it does not?
#   3. Is the resolver that answered (2) actually resolving anything? Every
#      check above would also pass against a one-line "$HOME/.local/share", so
#      the negative control below asserts it disagrees with the rules it
#      replaced under a simulated agent sandbox. Without that, --check on an
#      agent-installed tree is a green tick for an install in /tmp.
#   4. WHICH COMMIT is installed? (1) says whether the files differ from this
#      checkout; it cannot say which of nine live worktrees they came from, and
#      that is the question Jan was left with when four of the seven
#      applications quietly went back to another branch (JAN-368). Read out of
#      the stamp beside the payload rather than inferred.
jaca_check() {
    local stale=() work file relative live interpreter orphan default_data line
    local lib="$_JACA_TOOLS/xdg-session-paths.sh"
    local note

    work="$(mktemp -d "${TMPDIR:-/tmp}/jaca-check.XXXXXX")"
    trap 'rm -rf "$work"' EXIT

    if ! JACA_REFERENCE_BUILD=1 \
         XDG_SESSION_PATHS_HOME="$work" \
         XDG_SESSION_PATHS_XDG_CONFIG_HOME="$work/config" \
         XDG_SESSION_PATHS_XDG_DATA_HOME="$work/share" \
         XDG_SESSION_PATHS_BIN_DIR="$work/bin" \
         bash "$JACA_SELF/install.sh" >"$work/log" 2>&1; then
        printf 'could not build a reference install from %s:\n' "$JACA_SELF" >&2
        cat "$work/log" >&2
        exit 1
    fi

    # The menu entry embeds the install paths, so put the real ones back before
    # comparing. Only the entries: they are the only text files holding a path,
    # and sed -i across a tree of PNGs is a way to corrupt one.
    if [ -d "$work/share/applications" ]; then
        find "$work/share/applications" -type f -exec \
            sed -i "s|$work/bin|$BIN|g; s|$work/share|$DATA|g; s|$work|$XDGS_HOME|g" {} +
    fi

    while IFS= read -r -d '' file; do
        relative="${file#"$work/share/"}"
        # The licensed typefaces are checked below instead, by family rather
        # than by path. jaca_install_licensed_fonts leaves a face that is
        # already installed elsewhere under the font root where it is, so a
        # machine that had 249 of them before any were in git legitimately has
        # fewer files HERE than a pristine reference tree does. Comparing paths
        # would call that 790 stale files; the question that matters is whether
        # every committed face is on the machine at all.
        #
        # Compiled bytecode is skipped for a different reason: it is generated,
        # not installed. Python rewrites a .pyc under the install directory the
        # first time the app imports the bundled `serif` reader, so its bytes
        # stop matching the reference tree's while saying nothing at all about
        # whether the source beside it is current. MOVIEeditor reported exactly
        # that as "2 problem(s)" on an install that was byte-for-byte this
        # checkout (JAN-246). .gitignore already calls __pycache__ generated;
        # the cost of comparing it anyway is that --check cries wolf, and a
        # --check that cries wolf gets ignored along with its real findings —
        # the same run that raised those two also caught PAINTcanvas genuinely
        # missing JAN-195. The source files are still compared, bytecode or no.
        case "$relative" in
            fonts/just-a-licensed/*) continue ;;
            *__pycache__/*|*.pyc) continue ;;
        esac
        live="$DATA/$relative"
        if [ ! -e "$live" ]; then
            stale+=("$live is missing")
        elif ! jaca_same "$file" "$live"; then
            stale+=("$live is not the version in this checkout")
        fi
    done < <(find "$work/share" -type f -print0)

    # Every face in assets/fonts is installed SOMEWHERE under the font root.
    jaca_check_licensed_fonts stale

    # The launcher is checked rather than compared. A reference build
    # provisions no private Python environment, so the interpreter it would
    # name is not the one the real install chose — and what matters about the
    # launcher is not its text but whether it runs the app that is installed.
    if [ ! -x "$BIN/$JACA_ID" ]; then
        stale+=("the $JACA_ID command is not at $BIN/$JACA_ID")
    else
        if ! grep -q -- "$APPDIR/$JACA_ID.py" "$BIN/$JACA_ID"; then
            stale+=("$BIN/$JACA_ID does not run $APPDIR/$JACA_ID.py")
        fi
        interpreter="$(sed -n 's/^exec "\([^"]*\)".*/\1/p' "$BIN/$JACA_ID" | head -1)"
        if [ -n "$interpreter" ] && ! "$interpreter" -c 'import PySide6' >/dev/null 2>&1; then
            stale+=("$BIN/$JACA_ID runs $interpreter, which cannot import PySide6")
        fi
    fi

    # --- the destination question --------------------------------------------
    # An install can match this checkout exactly and still sit in a directory
    # the session never reads. Where the session's data root is not the XDG
    # default, an earlier run against the default left a copy there, and it is
    # the copy the menu and the CREATORsuite launcher would not see.
    default_data="$XDGS_HOME/.local/share"
    if [ "$default_data" != "$DATA" ]; then
        for orphan in "$default_data/$JACA_ID" \
                      "$default_data/applications/$JACA_ID.desktop"; do
            if [ -e "$orphan" ]; then
                stale+=("$orphan is in a root your session does not read (it reads $DATA)")
            fi
        done
    fi

    while IFS= read -r line; do
        if [ -n "$line" ]; then
            stale+=("$line")
        fi
    done < <(jaca_negative_control "$lib")

    # --- which commit ---------------------------------------------------------
    # A divergence here is the JAN-368 symptom by itself: this payload came
    # from a branch that is not the one in front of you, so a change one of
    # them made is not on the machine. The note is the other case — an install
    # made before any of this existed — and is printed rather than counted,
    # because a --check that cries wolf gets ignored along with its real
    # findings.
    install_source_check "$JACA_SELF" "$APPDIR" stale
    note="$(install_source_check_note "$APPDIR")"

    if [ "${#stale[@]}" -eq 0 ]; then
        printf '%s matches this checkout and is where your session looks:\n' "$JACA_LABEL"
        xdg_session_paths_report
        printf '  %-14s %s\n' 'payload' "$APPDIR"
        printf '  %-14s %s\n' 'command' "$BIN/$JACA_ID"
        install_source_report "$APPDIR"
        [ -n "$note" ] && printf '  %-14s %s\n' 'note' "$note"
        exit 0
    fi

    printf '%s: %s problem(s)\n' "$JACA_LABEL" "${#stale[@]}" >&2
    printf '  - %s\n' "${stale[@]}" >&2
    [ -n "$note" ] && printf '  (%s)\n' "$note" >&2
    echo >&2
    xdg_session_paths_report >&2
    install_source_report "$APPDIR" >&2
    echo >&2
    printf 'Fix it with:  bash %s/install.sh\n' "$JACA_SELF" >&2
    exit 1
}

# The negative control. A resolver that always answered "$HOME/.local/share"
# would satisfy every check above, and that answer is the entire bug: run both
# of the rules this repository used to use against an agent's environment, and
# assert the resolver does NOT agree with either of them.
#
# Config is included even though no installer here writes a config root. It is
# the destination JAN-78 was about and the one the apps themselves use, so a
# vendored copy of the resolver that had quietly become the old rule would be
# caught here rather than the next time someone's settings went missing.
# Prints one line per problem, nothing when the control passes.
jaca_negative_control() { # jaca_negative_control <resolver>
    local lib="$1"
    local sandbox name resolved old

    sandbox="$(mktemp -d "${TMPDIR:-/tmp}/jaca-sandbox.XXXXXX")"
    mkdir -p "$sandbox/config" "$sandbox/share"

    # Each row is: the destination, the resolver's variable for it, and the old
    # rule it replaced — the rule written out as shell, and then actually run,
    # so this cannot drift from what the rule really did.
    local rows=(
        "config root|XDGS_CONFIG_HOME|\$HOME/.config"
        "config root|XDGS_CONFIG_HOME|\${XDG_CONFIG_HOME:-\$HOME/.config}"
        "data root|XDGS_DATA_HOME|\${XDG_DATA_HOME:-\$HOME/.local/share}"
        "command directory|XDGS_BIN_DIR|\$HOME/.local/bin"
    )
    local row what var rule
    for row in "${rows[@]}"; do
        IFS='|' read -r what var rule <<<"$row"

        # env -i, so the resolver answers with nothing of this shell leaking
        # in: exactly what an agent run carries, and nothing else.
        resolved="$(env -i PATH="$PATH" \
            HOME="$sandbox" \
            XDG_CONFIG_HOME="$sandbox/config" \
            XDG_DATA_HOME="$sandbox/share" \
            bash -c '. "$0"; xdg_session_paths_resolve; eval "printf %s \"\$$1\""' \
            "$lib" "$var")"
        old="$(env -i PATH="$PATH" \
            HOME="$sandbox" \
            XDG_CONFIG_HOME="$sandbox/config" \
            XDG_DATA_HOME="$sandbox/share" \
            bash -c "printf %s \"$rule\"")"

        if [ "$resolved" = "$old" ]; then
            printf 'the resolver still answers the old "%s" rule for the %s under a simulated agent sandbox (%s) — tools/xdg-session-paths.sh is not resolving anything\n' \
                "$rule" "$what" "$resolved"
        fi
        # Belt and braces: whatever the old rules did, no destination may be
        # inside the sandbox, because the sandbox is the directory that
        # disappears when the run ends.
        case "$resolved" in
            "$sandbox"*) printf 'the resolver put the %s inside a simulated agent sandbox (%s)\n' \
                "$what" "$resolved" ;;
        esac
    done

    rm -rf "$sandbox"
}
