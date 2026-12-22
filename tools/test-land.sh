#!/usr/bin/env bash
# Tests what tools/land.sh installs, in a repository that ships several
# applications and in one that ships one.
#
#   tools/test-land.sh          # ~10s, no compiler, no build lock, no network
#
# Not globbed by `check-*.py` and nothing runs it from a push, the same as
# `test-installed-vs-landed.sh` and `test-installed-payload.sh`: run it when you
# change what landing decides.
#
# What this pins, and why
# -----------------------
# JAN-951. `land.sh` was written against graphicartist and pagedesigner, one
# application each, and in the collection it did two things wrong:
#
#   * it asked `installed_payload_changes` with no `<app>`, so it looked for
#     `app/packaging/installed-paths` and `packaging/installed-paths`, found
#     neither — the seven manifests here are at
#     `apps/<id>/packaging/installed-paths` (JAN-913) — and fell through to the
#     documented conservative fallback, which echoes the whole diff.
#     `--dry-run 167` on 22 December 2026 listed 52 paths including
#     `docs/sitemap.xml`. Safe, and it means the manifest that exists precisely
#     to keep a doc-only merge off the build lock was never consulted in the
#     repository that holds seven of them.
#
#   * it then died on `[ -x ./install.sh ]`, which has never existed here.
#     Installing in the collection is `apps/<id>/install.sh`, seven of them. So
#     every collection merge that touched a payload stopped at that line — and
#     `draw`, `pagecreator` and `webcreator` were on Jan's machine without
#     `draw.py`, `pagecreator.py` and four WEBcreator files that had landed.
#
# So the cases are: does it narrow per application, does it finish, and — the
# second half of the card, and the reason the single-application fixture is here
# at all — does the repository it was already correct in still see exactly what
# it saw before.
#
# On fixtures and not on the real repositories: a test of the landing path has to
# run the install path, and these installers write into the session's real data
# directory. A fixture is a throwaway repository with a throwaway remote and an
# installer that does nothing but record that it ran and write the stamp the real
# ones write, which is what the proof step at the end of `land.sh` reads.
# `XDG_SESSION_PATHS_HOME` points the session resolver at the fixture's own home,
# so nothing here reads or writes anything of Jan's.
#
# Driven through `--no-merge`, which is the whole script bar `gh pr merge` —
# there is no PR to merge and no GitHub to merge it on. `gh` is stubbed to fail
# because `--dry-run` asks it for the PR head even under `--no-merge`, and a
# fixture must not make a network call to be told what it already knows.
set -uo pipefail

SELF="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
LAND="$SELF/land.sh"

# shellcheck source=fixture-git.sh
. "$SELF/fixture-git.sh"
fixture_git_require || exit 2

PASS=0
FAIL=0
ok()  { PASS=$((PASS + 1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf '  FAIL  %s\n' "$1"; printf '        %s\n' "$2"; }
flat() { printf '%s' "$1" | tr '\n' '|'; }

WORK="$(mktemp -d "${TMPDIR:-/tmp}/land-test.XXXXXX")" || exit 2
trap 'rm -rf "$WORK"' EXIT

# `gh` must not be reached. The stub fails the way an unreadable PR does, which
# is the path `--dry-run --no-merge` takes.
mkdir -p "$WORK/bin"
printf '#!/bin/sh\nexit 1\n' >"$WORK/bin/gh"
chmod +x "$WORK/bin/gh"
export PATH="$WORK/bin:$PATH"

# An installer that records that it ran and stamps the payload the way the real
# `install.sh` does. The proof step at the end of `land.sh` reads that stamp, so
# an installer that did not write one would fail the landing for the wrong
# reason. The payload directory is named after the installer's own directory,
# which is how `installed-vs-landed.sh` names an application.
INSTALLER='#!/usr/bin/env bash
set -euo pipefail
SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$(basename "$SELF")"
PAYLOAD="$FIXTURE_HOME/.local/share/$APP"
mkdir -p "$PAYLOAD"
{
    printf "commit: %s\n" "$(git -C "$SELF" rev-parse HEAD)"
    printf "branch: main\nstate: clean\n"
    printf "installed: 1970-01-01T00:00:00Z\n"
    printf "source: %s\n" "$(git -C "$SELF" rev-parse --show-toplevel)"
    printf "guard: carries main\nfiles:\n"
    printf "  %064d  %s.py\n" 0 "$APP"
} >"$PAYLOAD/.installed-from"
printf "installed %s\n" "$APP" >>"$FIXTURE_HOME/installers-run"
'

#: Make an empty clone of a fresh bare remote, on main.
make_clone() { # make_clone <name>
    fgit init -q --bare -b main "$WORK/$1.git" || return 1
    fgit clone -q "$WORK/$1.git" "$WORK/$1" 2>/dev/null || return 1
    fgit -C "$WORK/$1" symbolic-ref HEAD refs/heads/main
}

#: Write a manifest, a payload file and an installer at <dir>, for an
#: application whose id is that directory's name.
#:
#: The manifest names only its own directory. `tools/install-common.sh` is in
#: every real manifest here, because the installer writes a here-document into
#: the menu entry; it is left out of these so that the fixture's gap is
#: unambiguous.
make_payload() { # make_payload <dir> <id> <manifest entry>
    mkdir -p "$1/packaging"
    printf '# what reaches an installed build\n%s\n' "$3" >"$1/packaging/installed-paths"
    printf 'print("%s")\n' "$2" >"$1/$2.py"
    printf '%s' "$INSTALLER" >"$1/install.sh"
    chmod +x "$1/install.sh"
}

#: Stamp <app> at <commit>, as an install out of <repo> would have.
stamp_at() { # stamp_at <app> <commit> <repo>
    local payload="$HOME_DIR/.local/share/$1"
    mkdir -p "$payload"
    {
        printf 'commit: %s\n' "$2"
        printf 'branch: main\nstate: clean\n'
        printf 'installed: 1970-01-01T00:00:00Z\n'
        printf 'source: %s\n' "$3"
        printf 'guard: carries main\nfiles:\n'
        printf '  %064d  %s.py\n' 0 "$1"
    } >"$payload/.installed-from"
}

#: Run land.sh in <repo>, with the session pointed at this case's home. Both
#: streams: the decisions go to stdout and the declines to stderr, and the cases
#: here are about both.
land_in() { # land_in <repo> <args...>
    local repo="$1"
    shift
    ( cd "$repo" && FIXTURE_HOME="$HOME_DIR" XDG_SESSION_PATHS_HOME="$HOME_DIR" \
        bash "$LAND" "$@" 2>&1 | without_launcher_noise )
}

# ---- a repository that ships several applications ---------------------------
COLLECTION="$WORK/collection"
HOME_DIR="$WORK/home-collection"
make_clone collection || exit 2
make_payload "$COLLECTION/apps/one" one apps/one
make_payload "$COLLECTION/apps/two" two apps/two
mkdir -p "$COLLECTION/docs"
printf 'a doc\n' >"$COLLECTION/docs/note.md"
fgit -C "$COLLECTION" add -A
fgit -C "$COLLECTION" commit -q -m "two applications"
fgit -C "$COLLECTION" push -q origin main 2>/dev/null
BASE="$(fgit -C "$COLLECTION" rev-parse HEAD)"

# One commit that changes one application's payload and one document. The
# document is the point: it is what the conservative fallback used to put in
# front of whoever ran this.
printf 'print("two, again")\n' >"$COLLECTION/apps/two/two.py"
printf 'a doc, edited\n' >"$COLLECTION/docs/note.md"
fgit -C "$COLLECTION" commit -q -am "two changes, one of them installed"
fgit -C "$COLLECTION" push -q origin main 2>/dev/null
[ "$BASE" != "$(fgit -C "$COLLECTION" rev-parse HEAD)" ] ||
    { echo "test-land: the collection fixture did not advance" >&2; exit 2; }

stamp_at one "$BASE" "$COLLECTION"
stamp_at two "$BASE" "$COLLECTION"

echo "land.sh in a repository that ships several applications:"

OUT="$(land_in "$COLLECTION" --dry-run --no-merge)"
case "$OUT" in
    *"install two, because"*"apps/two/two.py"*)
        ok "names the application whose payload the gap changes" ;;
    *) bad "names the application whose payload the gap changes" "$(flat "$OUT")" ;;
esac
case "$OUT" in
    *"not install one"*) ok "leaves the application the gap does not touch alone" ;;
    *) bad "leaves the application the gap does not touch alone" "$(flat "$OUT")" ;;
esac
# The fallback's signature. A manifest that was never found means the whole diff
# is echoed, and the whole diff here contains a document.
case "$OUT" in
    *docs/note.md*) bad "reads the per-application manifests rather than echoing the whole diff" "$(flat "$OUT")" ;;
    *) ok "reads the per-application manifests rather than echoing the whole diff" ;;
esac

# The `die` this used to reach is unconditional: no top-level install.sh, no
# landing, whatever the manifests said.
OUT="$(land_in "$COLLECTION" --no-merge)"
case "$OUT" in
    *"no ./install.sh"*) bad "does not demand a top-level install.sh" "$(flat "$OUT")" ;;
    *) ok "does not demand a top-level install.sh" ;;
esac
RAN="$(cat "$HOME_DIR/installers-run" 2>/dev/null)"
case "$RAN" in
    *"installed two"*) ok "runs the application's own installer" ;;
    *) bad "runs the application's own installer" "ran: $(flat "$RAN"); said: $(flat "$OUT")" ;;
esac
case "$RAN" in
    *"installed one"*) bad "installs only the applications the gap reached" "ran: $(flat "$RAN")" ;;
    *) ok "installs only the applications the gap reached" ;;
esac
# The whole point of the script: it proved the result rather than trusting the
# installer's exit status.
case "$OUT" in
    *"is what Jan runs"*) ok "checks the install against what landed, and passes" ;;
    *) bad "checks the install against what landed, and passes" "$(flat "$OUT")" ;;
esac

# ---- a repository that ships one --------------------------------------------
# graphicartist and pagedesigner, which this script was written against and was
# already correct for. The card that moved it per-application asked for this path
# to be left exactly as it was, so these pin the sentence as well as the verdict:
# one manifest at the top, one `./install.sh`, and no application named anywhere
# because there is no application to name.
SINGLE="$WORK/single"
HOME_DIR="$WORK/home-single"
make_clone single || exit 2
make_payload "$SINGLE" single single.py
fgit -C "$SINGLE" add -A
fgit -C "$SINGLE" commit -q -m "one application"
fgit -C "$SINGLE" push -q origin main 2>/dev/null
BASE="$(fgit -C "$SINGLE" rev-parse HEAD)"
printf 'print("single, again")\n' >"$SINGLE/single.py"
fgit -C "$SINGLE" commit -q -am "a payload change"
fgit -C "$SINGLE" push -q origin main 2>/dev/null
stamp_at single "$BASE" "$SINGLE"

echo "land.sh in a repository that ships one:"

OUT="$(land_in "$SINGLE" --dry-run --no-merge)"
case "$OUT" in
    *"   install, because these reach an installed build:"*single.py*)
        ok "says what it said before, with no application named" ;;
    *) bad "says what it said before, with no application named" "$(flat "$OUT")" ;;
esac

OUT="$(land_in "$SINGLE" --no-merge)"
case "$OUT" in
    *"is what Jan runs"*) ok "lands through ./install.sh and proves it" ;;
    *) bad "lands through ./install.sh and proves it" "$(flat "$OUT")" ;;
esac
RAN="$(cat "$HOME_DIR/installers-run" 2>/dev/null)"
case "$RAN" in
    *"installed single"*) ok "ran the repository's own ./install.sh" ;;
    *) bad "ran the repository's own ./install.sh" "ran: $(flat "$RAN"); said: $(flat "$OUT")" ;;
esac

printf '%s\n' "$PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
