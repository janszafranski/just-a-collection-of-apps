# shellcheck shell=bash
# emit-payload.sh — build one application's payload into a throwaway tree, and
# say what it consists of.
#
#   tools/emit-payload.sh <installer dir> <output root>
#
# Prints `  <sha256>  <relative path>` for every file emitted, sorted by path,
# in the format `.installed-from` uses for its own manifest.
#
# Why this file exists
# --------------------
# Two callers want a pristine install of a checkout, built somewhere that is not
# Jan's session, and neither of them wants to install:
#
#   install.sh --check           compares such a tree against what is on the
#                                machine, file by file, so that a file added to
#                                an installer is covered the day it is added.
#   installed-payload.sh         compares two of them, built from two commits,
#                                to answer whether the commits between them
#                                change anything that lands (JAN-938).
#
# `--check` had the recipe inline and was the only caller. The second caller is
# the reason it is a file: the recipe is five environment variables that have to
# be exactly right, and the failure mode of getting one wrong is not an error —
# it is an install into the agent run's sandbox, or worse into Jan's real
# directories, reported as a successful comparison. That is the kind of thing
# this collection has already learnt not to keep two copies of.
#
# What the mode does, and why each part of it matters
# ---------------------------------------------------
#   JACA_REFERENCE_BUILD=1    tells install-common.sh and every apps/*/install.sh
#                             that this is a reference build. They then skip the
#                             install-source guard (there is no payload to guard
#                             and no stamp to write), the private PySide6
#                             environment (~150 MB of pip, and a network round
#                             trip), the licensed typefaces, and the desktop
#                             database refresh. Without it this would take
#                             minutes and touch the session.
#   XDG_SESSION_PATHS_*       redirects all four destinations into the output
#                             root. The resolver beside this file deliberately
#                             ignores $HOME and $XDG_DATA_HOME — an agent run
#                             rewrites both — so these overrides, and not the
#                             environment, are the only way to move it.
#
# The output root is created if it is not there and is NOT emptied first: a
# caller that reuses a directory would otherwise be comparing one emission
# against the remains of the last one, and this cannot tell the difference. The
# callers both hand it a fresh `mktemp -d`.
#
# What the manifest leaves out, and why, is the list `install-source-guard.sh`
# arrived at for the stamp: the stamp itself, compiled bytecode (Python rewrites
# a .pyc under the install directory on first import, so its bytes change with
# no edit anywhere — JAN-246), and a `venv/` that a reference build never
# produces but a caller pointed at a real payload would. Repeated here rather
# than shared because this file is the one that knows what an emitted payload
# consists of, and because `installed-payload.sh` must not have to source the
# guard to ask the question.
#
# NOT listed in any apps/*/packaging/installed-paths, deliberately: this builds
# a comparison, it does not install anything, and an edit to it cannot change a
# file that lands on the machine.
#
# A library and a command, the same way install-source-guard.sh is, and for the
# same reason: install-common.sh sources it so that `--check` has the recipe,
# and installed-payload.sh runs it out of an extracted tree where there is no
# shell to source it into. No shell options are set at the top — this file is
# sourced into seven installers running under `set -euo pipefail`, and a library
# that changes its caller's options is a library that breaks one of them.

#: Emit <installer dir>'s payload into <output root>. Returns the installer's
#: own exit status; its output goes to stderr, because the caller's stdout is
#: the manifest.
emit_payload() { # emit_payload <installer dir> <output root>
    local app="$1" out="$2"
    [ -x "$app/install.sh" ] || [ -r "$app/install.sh" ] || return 2
    mkdir -p "$out" || return 2

    JACA_REFERENCE_BUILD=1 \
    XDG_SESSION_PATHS_HOME="$out" \
    XDG_SESSION_PATHS_XDG_CONFIG_HOME="$out/config" \
    XDG_SESSION_PATHS_XDG_DATA_HOME="$out/share" \
    XDG_SESSION_PATHS_BIN_DIR="$out/bin" \
        bash "$app/install.sh" >&2
}

#: Echo `  <sha256>  <relative path>` for every file under a tree, sorted by
#: path and indented by two spaces — the format `.installed-from` records.
#:
#: One `sha256sum` over the whole list rather than one per file: the largest
#: payload in this fleet is 1,502 files, and 1,502 processes to answer one
#: question is how a check ends up too slow to leave switched on.
emit_payload_manifest() { # emit_payload_manifest <tree>
    ( cd "$1" 2>/dev/null || exit 0
      find . -type f \
          ! -name '.installed-from' \
          ! -name '*.pyc' \
          ! -path '*/__pycache__/*' \
          ! -path '*/venv/*' \
          -print0 2>/dev/null \
        | xargs -0 -r sha256sum 2>/dev/null \
        | sed -E 's|^([0-9a-f]{64})  \./|  \1  |' \
        | LC_ALL=C sort -k2 )
}

if [ "${BASH_SOURCE[0]}" = "${0}" ]; then
    set -uo pipefail
    # From line 2 to the first line that is not a comment. `installed-vs-landed.sh`
    # stops its own copy of this at `set -uo pipefail`, which this file no longer
    # has at the top — see above — so it stops at the end of the comment block
    # instead, which is the thing it actually means.
    [ "$#" -eq 2 ] || {
        sed -n '2,${/^#:/q;/^[^#]/q;p;}' "${BASH_SOURCE[0]}" >&2
        exit 2
    }
    emit_payload "$1" "$2" || exit $?
    emit_payload_manifest "$2"
fi
