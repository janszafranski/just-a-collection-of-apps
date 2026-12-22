#!/usr/bin/env bash
# Tests tools/installed-payload.sh — the two questions `installed-vs-landed.sh`
# and `land.sh` ask about a gap between what is installed and what landed.
#
#   tools/test-installed-payload.sh
#
# There are two of them and they are deliberately not the same question:
#
#   installed_payload_changes     the INPUT. Did a path that reaches an
#                                 installed build change. Conservative on
#                                 purpose — every manifest here lists
#                                 tools/install-common.sh, because the installer
#                                 writes a here-document into the menu entry.
#   installed_payload_emit_diff   the OUTPUT. Re-emit the payload at both
#                                 commits and compare the files. This is what
#                                 decides the verdict (JAN-938).
#
# Why a suite: the output stage exists to turn a red verdict green, and the way
# it can be wrong is to do that when something really did change. So the case
# that matters most here is the NEGATIVE one — a commit that genuinely alters a
# payload file must come back as a difference, naming the file, and must do so
# in the same run in which its five neighbours come back identical. A stage that
# answered "identical" to everything would pass a test suite that only ever
# showed it identical payloads, and would then hide the next real gap. JAN-938's
# card was explicit that a classifier whose failure mode is hiding a real gap is
# worse than the honest conservative answer it replaces; these cases are what
# makes the claim that this one fails the other way checkable.
#
# Every case runs against a throwaway `--shared --no-checkout` clone and builds
# its commits with plumbing, so nothing here touches the working tree of the
# checkout it is run from — which in this fleet is routinely one of a dozen live
# worktrees, and a suite that committed into it would fail or pass by accident.
# No checkout is needed because the thing under test reads commits with
# `git archive`, not from a working tree.
set -uo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=installed-payload.sh
. "$REPO/tools/installed-payload.sh"

PASS=0
FAIL=0
ok()  { PASS=$((PASS + 1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf '  FAIL  %s\n' "$1"; printf '        %s\n' "$2"; }

WORK="$(mktemp -d "${TMPDIR:-/tmp}/ip-test.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

CLONE="$WORK/repo"
git clone --shared --no-checkout --quiet "$REPO" "$CLONE" \
    || { echo "could not clone $REPO" >&2; exit 1; }

BASE="$(git -C "$CLONE" rev-parse HEAD)"

#: Echo the commit that is $BASE with one path replaced by the contents of
#: stdin, or with that path deleted when stdin is empty and $2 is `delete`.
#:
#: Plumbing, through a temporary index: the point is a commit in the object
#: store and nothing in anybody's working tree.
commit_with() { # commit_with <path> [delete] < <contents>
    local path="$1" mode="${2-}" blob filemode
    export GIT_INDEX_FILE="$WORK/index"
    rm -f "$GIT_INDEX_FILE"
    git -C "$CLONE" read-tree "$BASE"
    if [ "$mode" = delete ]; then
        git -C "$CLONE" update-index --force-remove "$path"
    else
        # The file's own mode, not a hardcoded 100644: the installers are 100755
        # and a suite that silently flipped them would be testing a tree nobody
        # has.
        filemode="$(git -C "$CLONE" ls-tree "$BASE" -- "$path" | cut -d' ' -f1)"
        blob="$(git -C "$CLONE" hash-object -w --stdin)"
        git -C "$CLONE" update-index --add --cacheinfo "${filemode:-100644},$blob,$path"
    fi
    git -C "$CLONE" commit-tree "$(git -C "$CLONE" write-tree)" -p "$BASE" -m 'test commit' \
        <<<'' 2>/dev/null
    unset GIT_INDEX_FILE
}

echo "installed-payload.sh"

# --- the instrument has to be there at all --------------------------------
if git -C "$CLONE" cat-file -e "$BASE:tools/emit-payload.sh" 2>/dev/null; then
    ok "the checkout under test carries tools/emit-payload.sh"
else
    bad "the checkout under test carries tools/emit-payload.sh" \
        "without it every case below answers 'cannot tell' and proves nothing"
    printf '\n  %s passed, %s FAILED\n' "$PASS" "$FAIL"
    exit 1
fi

# --- a change to the installer that emits the same payload ------------------
# The JAN-938 case itself: tools/install-common.sh is in all seven manifests, so
# the input says "go and look"; a comment added to it changes nothing that comes
# out, so the output says "nothing differs". Both halves are asserted, because
# the whole design is that they disagree here.
COMMENT_ONLY="$( { git -C "$CLONE" show "$BASE:tools/install-common.sh"; \
                   printf '\n# a comment, which installs nothing\n'; } \
                 | commit_with tools/install-common.sh )"

if [ -z "$COMMENT_ONLY" ]; then
    bad "building a test commit" "commit_with produced no commit"
else
    changed="$(installed_payload_changes "$CLONE" "$BASE" "$COMMENT_ONLY" movie | sort -u)"
    case "$changed" in
        *tools/install-common.sh*)
            ok "the input still reports an installer edit as reaching the payload" ;;
        *)  bad "the input still reports an installer edit as reaching the payload" \
                "installed_payload_changes said: ${changed:-<nothing>}" ;;
    esac

    if out="$(installed_payload_emit_diff "$CLONE" "$BASE" "$COMMENT_ONLY" movie)"; then
        if [ -z "$out" ]; then
            ok "the output reports an installer comment as emitting an identical payload"
        else
            bad "the output reports an installer comment as emitting an identical payload" \
                "it named: $(printf '%s' "$out" | tr '\n' ' ')"
        fi
    else
        bad "the output reports an installer comment as emitting an identical payload" \
            "installed_payload_emit_diff could not answer"
    fi

    # --- a commit the repository being asked does not have -------------------
    # JAN-944. `land.sh --dry-run` measures against `gh pr view --json
    # headRefOid`, which is a commit the canonical clone has no object for until
    # somebody fetches the branch. `git diff` fails on a missing object, and
    # with the failure swallowed the empty output read as "nothing installed
    # changed" — so a PR of two files under `app/src` was reported as needing no
    # reinstall. The wrong answer and the right one are the same empty string,
    # which is why this has to be a RETURN CODE and not a smaller diff.
    #
    # The fixture is the real shape of the fault rather than a made-up sha:
    # $COMMENT_ONLY is a genuine commit, built above in $CLONE, and $CLONE is a
    # `--shared` clone, so its new objects live in $CLONE and $REPO cannot see
    # them. One commit, present in one repository and absent from the other,
    # exactly as a PR head is. $REPO is only ever read here — two `rev-parse`s
    # that fail — so this still touches nobody's working tree.
    if installed_payload_changes "$REPO" "$BASE" "$COMMENT_ONLY" movie >/dev/null 2>&1; then
        bad "a 'to' commit the repository does not have declines to answer" \
            "it returned success, which the caller reads as 'nothing installed changed'"
    else
        ok "a 'to' commit the repository does not have declines to answer"
    fi

    # The other way round too: `land.sh` passes the INSTALLED commit as `from`,
    # and a machine installed from a branch that has since been deleted is a
    # commit this repository may equally not have.
    if installed_payload_changes "$REPO" "$COMMENT_ONLY" "$BASE" movie >/dev/null 2>&1; then
        bad "a 'from' commit the repository does not have declines to answer" \
            "it returned success, which the caller reads as 'nothing installed changed'"
    else
        ok "a 'from' commit the repository does not have declines to answer"
    fi
fi

# --- and a real pair that really changes nothing installed -------------------
# The control for the two above. A guard that declined to answer everything
# would pass them and would then make `land.sh` build on every doc-only merge,
# which is the four minutes of build lock the manifest exists to avoid. So:
# tools/land.sh is in no manifest, and a commit that touches only it must come
# back EMPTY and ZERO — the one combination that means "nothing installed
# changed".
NOT_INSTALLED="$( { git -C "$CLONE" show "$BASE:tools/land.sh"; \
                    printf '\n# a comment in a file nothing installs\n'; } \
                  | commit_with tools/land.sh )"

if out="$(installed_payload_changes "$CLONE" "$BASE" "$NOT_INSTALLED" movie)"; then
    if [ -z "$out" ]; then
        ok "a commit touching no installed path answers 'nothing', and answers"
    else
        bad "a commit touching no installed path answers 'nothing', and answers" \
            "it named: $(printf '%s' "$out" | tr '\n' ' ')"
    fi
else
    bad "a commit touching no installed path answers 'nothing', and answers" \
        "it declined to answer about two commits it has both of"
fi

# --- a change that really does alter a payload file -------------------------
# The case the stage must not get wrong. Asked of `movie`, which installs
# movie.py, and of `draw`, which does not — one run, two answers, so a stage
# that simply echoed its input or simply answered "identical" fails here.
PAYLOAD="$( { git -C "$CLONE" show "$BASE:apps/movie/movie.py"; \
              printf '\n# this one lands on the machine\n'; } \
            | commit_with apps/movie/movie.py )"

if out="$(installed_payload_emit_diff "$CLONE" "$BASE" "$PAYLOAD" movie)"; then
    case "$out" in
        'share/movie/movie.py') ok "a changed payload file is reported, and named" ;;
        '') bad "a changed payload file is reported, and named" \
               "it reported an IDENTICAL payload for a commit that changes movie.py" ;;
        *)  bad "a changed payload file is reported, and named" \
               "expected share/movie/movie.py, got: $(printf '%s' "$out" | tr '\n' ' ')" ;;
    esac
else
    bad "a changed payload file is reported, and named" \
        "installed_payload_emit_diff could not answer"
fi

if out="$(installed_payload_emit_diff "$CLONE" "$BASE" "$PAYLOAD" draw)"; then
    if [ -z "$out" ]; then
        ok "another application's payload is untouched by it"
    else
        bad "another application's payload is untouched by it" \
            "draw reported: $(printf '%s' "$out" | tr '\n' ' ')"
    fi
else
    bad "another application's payload is untouched by it" \
        "installed_payload_emit_diff could not answer"
fi

# --- a repository that cannot re-emit ---------------------------------------
# graphicartist and pagedesigner are this case for real: no emit-payload.sh,
# because re-emitting a Qt payload is a 400-second link. It must answer "cannot
# tell" — a non-zero return — and NOT an empty difference, because the caller
# reads an empty difference as "identical" and would turn a real finding green.
NO_RECIPE="$(commit_with tools/emit-payload.sh delete </dev/null)"
if installed_payload_emit_diff "$CLONE" "$BASE" "$NO_RECIPE" movie >/dev/null 2>&1; then
    bad "a repository with no emit-payload.sh declines to answer" \
        "it returned success, which the caller reads as 'identical'"
else
    ok "a repository with no emit-payload.sh declines to answer"
fi

# --- an application that is not in the tree ---------------------------------
if installed_payload_emit_diff "$CLONE" "$BASE" "$PAYLOAD" nosuchapp >/dev/null 2>&1; then
    bad "an unknown application declines to answer" \
        "it returned success for an application with no install.sh"
else
    ok "an unknown application declines to answer"
fi

# --- and with no application named at all ------------------------------------
# installed_payload_changes takes an empty app (a one-application repository);
# this one cannot, because it has to pick an installer to run.
if installed_payload_emit_diff "$CLONE" "$BASE" "$PAYLOAD" "" >/dev/null 2>&1; then
    bad "no application named declines to answer" "it returned success"
else
    ok "no application named declines to answer"
fi

printf '\n  %s passed, %s FAILED\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
