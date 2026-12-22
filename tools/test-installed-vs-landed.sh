#!/usr/bin/env bash
# Tests what tools/installed-vs-landed.sh SAYS, as opposed to what it decides.
#
#   tools/test-installed-vs-landed.sh          # ~20s, no compiler, no build lock
#
# Not globbed by `check-*.py` and nothing runs it from a push, the same as
# `test-installed-payload.sh` and `test-install-drift.sh`: run it when you change
# what the sweep prints.
#
# `test-installed-payload.sh` beside this one covers the two questions — the
# input stage and the output stage — and covers them well. What neither it nor
# anything else covered is the sentence the sweep prints once those questions
# have answered, and that sentence is where JAN-939 came from.
#
# The sweep classifies rather than counts, deliberately, so that a README merge
# does not turn it red (see "Behind by what" in its header). JAN-938 then split
# the trigger from the verdict so that an installer edit which emits no
# different byte does not either. Both of those are about the VERDICT. The
# finding text underneath kept printing whichever path list had answered under
# one fixed sentence, `missing from the machine:` — and the path those findings
# led with is `tools/install-common.sh`, which every manifest in this collection
# lists as a trigger and which no installer copies or ever should. A card was
# opened, triaged and carried across two agents on the reading that a shared
# installer had failed to reach the machine. It had not. The sweep had said
# something it was not in a position to know.
#
# So the cases here are about wording, and each one pins a claim to the evidence
# that entitles the sweep to make it:
#
#   emitted   the output stage ran, emitted both payloads and compared them
#             byte for byte. `missing from the machine` is then a measurement,
#             and names a file in the payload.
#   matched   only the input stage answered — no re-emit recipe in that
#             repository, or `--strict`. The list is then repository source
#             paths that a conservative manifest matched, which is not a
#             statement about the machine at all.
#   neither   a gap that touches nothing installed, under `--strict`. There is
#             no list, so there must be no label either; this used to print the
#             sentence with nothing after it.
#
# `--strict` stands in for the real-world input-branch case. It reaches the same
# branch by the same route a repository with no `tools/emit-payload.sh` does —
# graphicartist and pagedesigner, where re-emitting means a 400-second Qt link —
# without this suite needing a second repository on the machine to be present
# and fetched.
#
# How the sweep is driven: `XDG_SESSION_PATHS_HOME` points its session resolver
# at a throwaway home holding one hand-written `.installed-from`, and `--no-fetch`
# keeps it off the network. Nothing here installs, builds or writes outside that
# directory. The commits are looked up in the canonical clone rather than
# hard-coded, because the sweep compares against that clone's `origin/main` and
# a hard-coded pair would start failing the next time something lands.
set -uo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
SWEEP="$REPO/tools/installed-vs-landed.sh"

PASS=0
FAIL=0
ok()  { PASS=$((PASS + 1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf '  FAIL  %s\n' "$1"; printf '        %s\n' "$2"; }

# The sweep resolves a stamp to the canonical clone under ~/src by project name
# and compares against ITS origin/main, so that is the clone these commits have
# to come from — asking the worktree this suite is run from would name commits
# the sweep then cannot see.
SRCROOT="$(getent passwd "$(id -un)" 2>/dev/null | cut -d: -f6)/src"
[ -d "$SRCROOT" ] || SRCROOT="$HOME/src"
CANON="$SRCROOT/just-a-collection-of-apps"
if [ ! -d "$CANON/.git" ] || ! git -C "$CANON" rev-parse --verify --quiet origin/main >/dev/null; then
    echo "test-installed-vs-landed: no canonical clone with an origin/main at $CANON; skipping" >&2
    exit 0
fi
LANDED="$(git -C "$CANON" rev-parse origin/main)"

WORK="$(mktemp -d "${TMPDIR:-/tmp}/ivl-test.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

#: Run the sweep with one application stamped at one commit, and echo
#: everything it said. Both streams: the findings go to stderr and the summary
#: table to stdout, and a test about the wording wants the lot.
sweep_at() { # sweep_at <app> <commit> [extra args...]
    local app="$1" commit="$2"
    shift 2
    local home="$WORK/home"
    rm -rf "$home"
    mkdir -p "$home/.local/share/$app"
    # `files:` is not read by the sweep — it reads `commit:`, `branch:` and
    # `state:` — but a stamp without one is not a shape install.sh can produce,
    # and a fixture that could not have come out of the real writer is a fixture
    # that can pass while the real thing is broken.
    {
        printf 'commit: %s\n' "$commit"
        printf 'branch: main\nstate: clean\n'
        printf 'installed: 1970-01-01T00:00:00Z\n'
        printf 'source: %s\n' "$WORK/gone"
        printf 'guard: carries main\nfiles:\n'
        printf '  %064d  banner.png\n' 0
    } >"$home/.local/share/$app/.installed-from"
    XDG_SESSION_PATHS_HOME="$home" "$SWEEP" --no-fetch --repo "$CANON" "$@" 2>&1
}

#: Echo the parent of the newest commit on origin/main that touched <path>, so
#: that a sweep stamped there has exactly that change in its gap.
parent_of_newest_touching() { # parent_of_newest_touching <path>
    local commit
    commit="$(git -C "$CANON" rev-list -1 "$LANDED" -- "$1")" || return 1
    [ -n "$commit" ] || return 1
    git -C "$CANON" rev-parse --verify --quiet "$commit^"
}

echo "installed-vs-landed, what it says about a gap:"

# ---- emitted: the strong sentence, earned -----------------------------------
# A commit that edits the launcher itself. The output stage re-emits both
# payloads, finds them different, and names the emitted file — at which point
# "missing from the machine" is something the sweep has measured.
if base="$(parent_of_newest_touching apps/collectionofapps/collectionofapps.py)" && [ -n "$base" ]; then
    out="$(sweep_at collectionofapps "$base")"
    case "$out" in
        *"missing from the machine: "*collectionofapps.py*)
            ok "a changed payload file is reported missing from the machine, and named" ;;
        *) bad "a changed payload file is reported missing from the machine, and named" \
               "$(printf '%s' "$out" | tr '\n' '|')" ;;
    esac
    # The emitted path, not the repository path. `share/collectionofapps/...`
    # is what the installer lays down; `apps/collectionofapps/...` is where it
    # was read from, and only one of those is on Jan's machine.
    case "$out" in
        *"missing from the machine: apps/"*)
            bad "names the emitted file rather than the source path" \
                "$(printf '%s' "$out" | tr '\n' '|')" ;;
        *) ok "names the emitted file rather than the source path" ;;
    esac
else
    bad "a changed payload file is reported missing from the machine, and named" \
        "no commit on origin/main touches apps/collectionofapps/collectionofapps.py"
fi

# ---- matched: the conservative sentence, for a conservative answer ----------
# `--strict` skips the output stage, which is the branch a repository with no
# tools/emit-payload.sh is always in. The list is then source paths a manifest
# matched, and tools/install-common.sh is the one that matches most often — it
# is in all seven manifests because the installer reads it, and no installer
# copies it. This is the JAN-939 sentence itself.
if base="$(parent_of_newest_touching tools/install-common.sh)" && [ -n "$base" ]; then
    out="$(sweep_at collectionofapps "$base" --strict)"
    case "$out" in
        *"installed paths the gap changes: "*tools/install-common.sh*)
            ok "a matched trigger path is reported as matched, not as missing" ;;
        *) bad "a matched trigger path is reported as matched, not as missing" \
               "$(printf '%s' "$out" | tr '\n' '|')" ;;
    esac
    case "$out" in
        *"missing from the machine"*)
            bad "never claims a sourced installer is missing from the machine" \
                "$(printf '%s' "$out" | tr '\n' '|')" ;;
        *) ok "never claims a sourced installer is missing from the machine" ;;
    esac
else
    bad "a matched trigger path is reported as matched, not as missing" \
        "no commit on origin/main touches tools/install-common.sh"
fi

# ---- neither: no list, so no label -----------------------------------------
# A gap that touches nothing this application installs is not a finding at all
# by default; under --strict it is, and it has no paths to show. The label used
# to be printed anyway, with an empty list after the colon.
base=""
for candidate in $(git -C "$CANON" rev-list -40 "$LANDED"); do
    changed="$(git -C "$CANON" show --name-only --format= "$candidate")"
    printf '%s\n' "$changed" | grep -qE \
        '^(apps/collectionofapps/|assets/fonts|tools/(install-common|install-source-guard|xdg-session-paths)\.sh)' \
        && continue
    base="$(git -C "$CANON" rev-parse --verify --quiet "$candidate^")" || true
    [ -n "$base" ] && break
done
if [ -n "$base" ]; then
    out="$(sweep_at collectionofapps "$base" --strict)"
    case "$out" in
        *"commit(s) behind origin/main"*) ;;
        *) bad "a gap installing nothing is still a finding under --strict" \
               "$(printf '%s' "$out" | tr '\n' '|')"; out="" ;;
    esac
    if [ -n "$out" ]; then
        case "$out" in
            *"the gap changes:"*|*"missing from the machine:"*)
                bad "a finding with no paths prints no path label" \
                    "$(printf '%s' "$out" | tr '\n' '|')" ;;
            *) ok "a finding with no paths prints no path label" ;;
        esac
    fi
else
    bad "a finding with no paths prints no path label" \
        "no commit in the last 40 on origin/main leaves the collectionofapps manifest alone"
fi

printf '%s\n' "$PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
