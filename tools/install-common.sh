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
# beside it. What it asks "is the tree clean?" about is the application's own
# apps/<id>/packaging/installed-paths and not the whole repository, which with
# seven applications in it is a different question — jaca_install_source_scope.
#
# Nothing in here is specific to one app.

# All three live beside this file, in a repository checkout and in an app
# directory copied out on its own alike.
_JACA_TOOLS="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=xdg-session-paths.sh
. "$_JACA_TOOLS/xdg-session-paths.sh"
# shellcheck source=install-source-guard.sh
. "$_JACA_TOOLS/install-source-guard.sh"
# shellcheck source=emit-payload.sh
. "$_JACA_TOOLS/emit-payload.sh"

# Set by --check in the reference build it starts, and by nothing else. A
# reference build writes into a throwaway tree, so it must not download a
# private Python environment, refresh the desktop's caches, or print the
# "Done, open it from your menu" ending.
JACA_REFERENCE="${JACA_REFERENCE_BUILD:-}"

JACA_CHECK=0
JACA_WHERE=0
# Which payload files no longer hold the bytes the last install wrote there.
# Filled by jaca_check and read by jaca_payload_edited; empty everywhere else,
# and declared here so that reading it never depends on jaca_check having run.
JACA_EDITED=()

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

#: Tell the guard which paths THIS application copies, so that `state:` in its
#: stamp is asked about those and not about all seven applications at once.
#:
#: Unscoped, the question is "is anything in this repository uncommitted", and
#: with seven applications in it the answer is yes nearly always — measured on
#: JAN-488: `draw`, `paint` and `pagecreator` were each installed from `main` at
#: f4003c5, every installed file in all three was byte-identical to f4003c5, and
#: all three stamps said `uncommitted changes`, because
#: apps/collectionofapps/collectionofapps.py had live work in it and none of the
#: three copies it. `--check` turns a dirty state into "the files are not
#: necessarily that commit's", so that sentence was printed almost always and
#: was almost always false. A guard that always reports a problem is one the eye
#: learns to skip, and this one has real findings.
#:
#: The list is a file rather than logic here, because the question "what does
#: this application install" is answered by the installer next door and has to
#: be edited beside it — apps/<id>/packaging/installed-paths, which is also the
#: name and format pagedesigner uses, one convention across the three repos.
#:
#: Absent from a stripped application directory copied out on its own, in which
#: case this leaves the scope empty and the guard asks the whole tree, which is
#: what it did before this was here. That is also the right answer for a
#: single-application repository, and is why the guard's default is unset.
jaca_install_source_scope() {
    local list="$JACA_SELF/packaging/installed-paths"
    [ -r "$list" ] || return 0
    INSTALL_SOURCE_SCOPE="$(sed -e '/^[[:space:]]*#/d' -e '/^[[:space:]]*$/d' "$list")"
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
        jaca_install_source_scope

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
#:
#: Not in a reference build, and that is a measurement rather than a tidy-up.
#: jaca_check skips `fonts/just-a-licensed/*` when it compares the reference
#: tree against the live one — the question it asks about these faces is
#: jaca_check_licensed_fonts's "is every committed face on the machine at all",
#: asked of `$DATA/fonts` and the checkout and not of the throwaway tree. So
#: every byte copied here in a reference build is copied to be skipped. It is
#: not a small number: `$DATA` is an empty temporary directory there, so the
#: "already on this machine" path can never hit and all 817 faces are copied,
#: every time, for every app. Measured on this box 2026-12-20: one reference
#: install took 16.0s with the copy and 0.4s without, taking `install.sh
#: --check` for one application from 48s to 8s and all seven of them from
#: 5 minutes to 69.2s one at a time -- 17.3s run together, which is what
#: tools/check-all.py now does after every guard run. That is the difference
#: between a check something runs for you and the check nobody ran through
#: JAN-759, JAN-883 and JAN-900.
jaca_install_licensed_fonts() {
    local assets dest n copied skipped src rel out sum other
    assets="$(jaca_assets_dir)" || return 0
    [ -d "$assets/fonts" ] || return 0
    [ -z "$JACA_REFERENCE" ] || return 0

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

#: Was <path, relative to the data root> edited after it was installed? Reads
#: the list jaca_check built, so asking it per file costs nothing.
#:
#: False for anything outside the payload directory. The menu entry, the icons
#: and the command are installed elsewhere under the data root and are not in
#: the manifest, so there is nothing to answer with — and each of them is
#: generated or rewritten by the installer rather than a file anyone edits by
#: hand. The payload is where the .py that IS edited by hand lives, which is
#: every instance of this fault so far.
jaca_payload_edited() { # jaca_payload_edited <path relative to DATA>
    local rel="$1" e
    case "$rel" in
        "$JACA_ID/"*) rel="${rel#"$JACA_ID/"}" ;;
        *) return 1 ;;
    esac
    for e in "${JACA_EDITED[@]:-}"; do
        [ "$e" = "$rel" ] && return 0
    done
    return 1
}

#: Print, to stderr, what the edited payload files actually differ by, against
#: the reference build at <reference share dir> — and the command to see the
#: rest after this process has deleted that tree.
#:
#: This runs INSTEAD of "Fix it with: bash .../install.sh", and that
#: substitution is the whole of JAN-472's sharper half. The detection was
#: already there: --check correctly reported the installed launcher was "not
#: the version in this checkout" and then recommended the one command that
#: discards 487 lines of uncommitted work. A report that names the right file
#: and the wrong remedy is worse than no report, because it gets acted on.
jaca_report_edited() { # jaca_report_edited <reference share dir>
    local share="$1" rel ref live counts added removed source
    printf 'DO NOT start with install.sh.\n' >&2
    printf '\n' >&2
    printf '%s file(s) were edited after they were installed, in\n' "${#JACA_EDITED[@]}" >&2
    printf '  %s\n' "$APPDIR" >&2
    printf '\n' >&2
    printf 'Those changes are in no commit — they were made there, not in a checkout — so\n' >&2
    printf 'an install copies this checkout over the only copy of them, and nothing can\n' >&2
    printf 'put them back. What they differ by, against what this checkout would install:\n' >&2
    printf '\n' >&2
    for rel in "${JACA_EDITED[@]}"; do
        ref="$share/$JACA_ID/$rel"
        live="$APPDIR/$rel"
        if [ ! -f "$ref" ]; then
            printf '  %s   (this checkout installs no such file)\n' "$rel" >&2
        elif ! grep -Iqs . "$live"; then
            # A line count is a lie about a PNG. `grep -I` is the cheap way to
            # ask "is this text at all": it refuses to match in a binary file,
            # so a failure here with the file non-empty means binary.
            printf '  %s   (binary, %s bytes here against %s installed fresh)\n' \
                "$rel" "$(wc -c <"$live")" "$(wc -c <"$ref")" >&2
        else
            # One diff, counted twice. Two `diff` runs over a 3,000-line file
            # per edited file is a measurable wait for the same answer.
            counts="$(diff "$ref" "$live" | cut -c1 | sort | uniq -c || true)"
            added="$(printf '%s\n' "$counts" | awk '$2==">"{print $1}')"
            removed="$(printf '%s\n' "$counts" | awk '$2=="<"{print $1}')"
            printf '  %s   +%s -%s lines\n' "$rel" "${added:-0}" "${removed:-0}" >&2
        fi
        # And the command to read the whole thing. The reference tree goes away
        # with this process, so it has to name something that outlives it: the
        # installer directory is where the payload's own files are copied from,
        # so for those — which is every file this has ever fired on — it is
        # both durable and exact. Text only; `diff -u` on a PNG answers
        # "Binary files differ", which the line above already said better.
        source="$JACA_SELF/$rel"
        if [ -f "$source" ] && grep -Iqs . "$live"; then
            printf '    diff -u %s \\\n            %s\n' "$source" "$live" >&2
        fi
    done
    printf '\n' >&2
    printf 'Keep them by landing them here first: copy each one into this checkout, commit\n' >&2
    printf 'it, and then install. Drop them by installing over them deliberately.\n' >&2
    printf '\n' >&2
    printf 'Everything else: bash %s/install.sh\n' "$JACA_SELF" >&2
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
#   5. For each file that (1) found differing: WHY does it differ? Two causes,
#      and the advice for them is opposite. A stale install differs because the
#      checkout moved on, and `install.sh` is the fix. An install somebody
#      edited in place differs because it holds work no commit has, and
#      `install.sh` is the thing that destroys it. This used to report both as
#      "is not the version in this checkout" and then print "Fix it with: bash
#      .../install.sh" under both — recommending, as the fix, the exact command
#      that makes the second case irrecoverable (JAN-472). The stamp's file
#      manifest is what tells them apart: still the bytes that install wrote
#      means stale, no longer those bytes means edited here.
jaca_check() {
    local stale=() work file relative live interpreter orphan default_data line
    local lib="$_JACA_TOOLS/xdg-session-paths.sh"
    local note rel ref

    work="$(mktemp -d "${TMPDIR:-/tmp}/jaca-check.XXXXXX")"
    trap 'rm -rf "$work"' EXIT

    # Asked once, up front, and before the reference build has had a chance to
    # take four seconds: which payload files no longer hold the bytes the last
    # install wrote there. Empty for a payload whose stamp predates the
    # manifest, in which case everything below behaves exactly as it did.
    JACA_EDITED=()
    while IFS= read -r line; do
        [ -n "$line" ] && JACA_EDITED+=("$line")
    done < <(install_source_edited_files "$APPDIR")

    # The recipe for a reference build lives in tools/emit-payload.sh, which is
    # the only place that knows it. It was inline here while --check was its
    # only caller; installed-payload.sh now wants the same thing for a different
    # pair of commits (JAN-938), and five environment variables that have to be
    # exactly right are not a thing to keep two copies of — getting one wrong is
    # not an error, it is an install into the caller's real directories reported
    # as a successful comparison.
    if ! emit_payload "$JACA_SELF" "$work" 2>"$work/log"; then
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
            # An edited one is reported below instead, once, in its own words.
            # Below rather than here because the manifest can name a file this
            # checkout does not install at all — which this loop never visits,
            # and which would then be edited work reported by nothing.
            jaca_payload_edited "$relative" \
                || stale+=("$live is not the version in this checkout")
        fi
    done < <(find "$work/share" -type f -print0)

    # The files that differ because somebody edited them HERE, as opposed to
    # because the checkout moved on. Same list the footer explains; said as a
    # problem first so that it is counted among the problems.
    for rel in "${JACA_EDITED[@]:-}"; do
        [ -n "$rel" ] || continue
        stale+=("$APPDIR/$rel has changes this checkout has never seen — it was edited after it was installed, and install.sh would overwrite them")
    done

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
    if [ "${#JACA_EDITED[@]}" -gt 0 ]; then
        jaca_report_edited "$work/share"
    else
        printf 'Fix it with:  bash %s/install.sh\n' "$JACA_SELF" >&2
    fi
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
