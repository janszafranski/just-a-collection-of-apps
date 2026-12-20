#!/usr/bin/env python3
"""Check WEBcreator's manual is what tools/build-webmanual.py would produce now.

    python3 tools/check-webmanual-fresh.py            # ~15s, exits 1 when stale
    python3 tools/check-webmanual-fresh.py --verbose  # show the generator's output
    python3 tools/check-webmanual-fresh.py --branch   # ~40ms, before a pull request

The point is the same one tools/check-site-fresh.py makes about docs/: a
generator change that sits on main with stale artefacts beside it publishes
itself as a side effect of the next unrelated rebuild (1b79b8e). But this file
exists for a second reason, which is the one that bit JAN-417 and JAN-418.

build-webmanual.py segfaulted. It had segfaulted for some time -- the last
commit to touch apps/webcreator/manual.html before JAN-418 was fc188bd -- and
nobody knew, because nothing ran it. JAN-417 needed one paragraph in the manual
and could not regenerate the file to get it, so the paragraph went in by hand.
A generator nobody runs is a generator nobody knows is broken, and the cheapest
way to know is to run it: this check fails on a crash exactly as it fails on a
stale page, and a run that cannot produce the artefacts is reported as a crash
rather than as a mysterious diff.

What makes this simple is that the generator is deterministic: two runs produce
byte-identical manual.html and quickstart.html, every one of the 93 embedded
screenshots included, so the comparison is a byte comparison and there is no
tolerance to tune.

*That claim was wrong for a month, and how it was wrong is worth keeping.* It
used to read "measured, twice, not assumed". Two runs is not a measurement of
determinism. JAN-418 had fixed the device-preview capture's worst race and this
file then checked the fix by running the generator twice and seeing the same
bytes -- but what remained was a coin flip, so two runs agreed half the time,
and the paragraph saying so was written on one of those halves. JAN-881
measured ten consecutive runs on one clone with no display and got five reds,
always this one figure of ninety-four, always the same 1172 bytes; a wider
sweep got four different figures out of the same unchanged tree. The capture
is omitted on a platform that cannot composite it now (build-webmanual.py's
_can_composite_web), so the claim above is true again -- but it is only ever
worth as many runs as somebody actually ran. Eight, here, and eight identical.

If a future change makes some capture non-deterministic again, this check will
say so loudly -- but, as JAN-881 showed, it will say so on *some* runs, which
reads as a flaky guard rather than as a non-reproducible artefact. Read an
intermittent red here as the latter until you have ruled it out: run it ten
times, not twice.

Three things to know about the comparison:

1. *The build date is normalised, in both of the two places it is stamped.*
   build-webmanual.py writes date.today() into each file's footer
   ("generated 2026-12-06") and date.today().strftime("%B %Y") onto each cover
   ("December 2026"). Without normalising those, every page looks stale the day
   after it is built. Each pattern is counted and a pattern that matched
   nothing is a failure, not a pass: a lint that goes green because its regex
   stopped matching is worse than no lint.

2. *The PDFs are not compared.* manual.pdf and quickstart.pdf are printed from
   the HTML by QtWebEngine and carry their own timestamps and object ids, so two
   runs produce different bytes from identical input. They are checked for
   existence only -- their content is the HTML's, and that is compared in full.
   So the rebuild runs --no-pdf, which is also what makes this check take 15s
   rather than several minutes.

3. *The generator is run into a scratch directory.* OUT is a module-level
   constant, so it is reassigned after import, exactly as check-site-fresh.py
   does with DOCS. Nothing under the repository is written by a run of this
   check; `git status` is as clean after one as before it.

*Who this check is now speaking to.* As of JAN-715 a plain
`python3 tools/build-webmanual.py` writes into `build/webcreator/`, not into
the app, and the committed guides are refreshed on main by `--publish`. That
makes the window this check reports a real and expected one rather than a fault:
after a card that changed the guide's source lands, main's committed guides are
behind main's source until the refresh commit, and *this file is what says the
refresh is due*. So read a failure here as "run the refresh", not as "somebody
forgot" -- and read a failure on a **branch** as "that branch committed a guide
it should not have".
"""
import argparse
import contextlib
import importlib.util
import io
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "apps" / "webcreator"
GENERATOR = ROOT / "tools" / "build-webmanual.py"

# What the generator writes. The HTML is compared; the PDFs are printed from it
# and are not reproducible byte for byte, so they are only required to exist.
COMPARED = ("manual.html", "quickstart.html")
REQUIRED = ("manual.pdf", "quickstart.pdf")

_ISO = r"\d{4}-\d{2}-\d{2}"
_MONTH = (r"January|February|March|April|May|June|July|August|September|"
          r"October|November|December")

# The two places build-webmanual.py stamps today's date, each anchored on the
# text around it so a date that is genuinely part of the prose stays a real
# difference. Counted, so a pattern that silently stops matching is reported.
DATE_PATTERNS = (
    ("footer", re.compile(rf"(· generated ){_ISO}( ·)"), r"\1BUILD-DATE\2"),
    ("cover", re.compile(rf'(<div class="cv-date">)(?:{_MONTH}) \d{{4}}(</div>)'),
     r"\1BUILD-DATE\2"),
)


def load_generator():
    """Import build-webmanual.py, whose name is not a Python identifier.

    Importing it builds a QApplication and loads webcreator.py, which is most of
    what the run costs; there is nothing to do about that, and nothing that wants
    doing, because running the generator is the point.
    """
    spec = importlib.util.spec_from_file_location("build_webmanual", GENERATOR)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(GENERATOR.parent))
    spec.loader.exec_module(module)
    return module


def regenerate(into: Path, verbose: bool) -> str:
    """Rebuild the manual and the quick start into `into`.

    Returns the Qt platform plugin the rebuild ran under, which both messages
    this check prints then name. That is not decoration: every figure in the
    guides is a grab of a live widget, so this comparison is only meaningful
    between two runs on the same platform, and a verdict that does not say
    which one it is cannot be checked by the person reading it (JAN-881).
    """
    into.mkdir(parents=True, exist_ok=True)

    generator = load_generator()
    generator.OUT = into
    generator._REAL_ARGS = ["--no-pdf"]
    # Every grab goes through this one file on its way from Qt to Pillow, and it
    # lives in tools/ by default. A check that leaves a .png behind in the tree it
    # is checking is a check people turn off, so it is moved to the scratch
    # directory with everything else.
    generator._TMP = into / "_tmp_grab.png"

    chatter = io.StringIO()
    quiet = contextlib.nullcontext() if verbose \
        else contextlib.redirect_stdout(chatter)
    with quiet:
        generator.main()
    return generator.app.platformName()


def normalise(text: str, counts: dict) -> str:
    for name, pattern, replacement in DATE_PATTERNS:
        text, hits = pattern.subn(replacement, text)
        counts[name] = counts.get(name, 0) + hits
    return text


def excerpt(committed: str, built: str, limit: int = 6) -> list:
    """The first few lines that differ, short enough to read.

    Every screenshot is a base64 data URI on its own stretch of line, so a line
    that differs is often megabytes wide. They are cut to something a terminal
    can show, and a difference that is *only* in the base64 is named as such --
    that is a changed screenshot, which is a different kind of news from changed
    prose.
    """
    import difflib
    lines = []
    for line in difflib.unified_diff(committed.splitlines(), built.splitlines(),
                                     "committed", "rebuilt", n=0, lineterm=""):
        if line.startswith(("---", "+++")):
            continue
        if len(line) > 160:
            line = line[:157] + "..."
        lines.append(line)
        if len(lines) == limit:
            lines.append("... (truncated)")
            break
    return lines


def describe(name: str, committed: bytes, built: bytes, counts: dict):
    """Lines describing how one file is stale, or None when it matches."""
    left = normalise(committed.decode("utf-8"), counts)
    right = normalise(built.decode("utf-8"), counts)
    if left == right:
        return None

    # Which half moved is the first thing anybody reading this wants to know: a
    # changed screenshot after an app change is expected news, changed prose
    # after a generator change is the thing this check is here to catch.
    def without_pictures(s):
        return re.sub(r"data:image/[a-z]+;base64,[A-Za-z0-9+/=]+", "IMG", s)

    what = ("pictures only -- the prose matches, a capture has changed"
            if without_pictures(left) == without_pictures(right)
            else "prose")
    return [f"apps/webcreator/{name}: stale ({what}); "
            f"{len(committed)} -> {len(built)} bytes"] + \
           [f"    {line}" for line in excerpt(left, right)]


#: Everything under apps/webcreator/ that build-webmanual.py writes. A branch
#: that changes any of them is the JAN-715 fault happening again.
GUIDES = COMPARED + REQUIRED


def describe_base(base: str) -> str:
    """`base` as the commit it actually resolves to here, for the output.

    `--branch` defaults to `origin/main`, which is a *remote-tracking* ref: it
    is only as fresh as the last `git fetch` in this particular clone, and
    nothing about reading it says so. On JAN-765 a probe clone inherited a
    `main` 37 commits behind the real one (e5f7adf against 205f534) and this
    check duly reported four committed guides the branch had never touched -- a
    false red that read exactly like a true one, because the output named the
    branch's files but not the base they were compared against.

    Fetching here instead was the other option and is the wrong one: this mode
    exists to be the 40 ms check before a pull request, it is what the pre-push
    hook and CI run, and a guard that reaches the network can fail for reasons
    that have nothing to do with the repository. Naming the commit costs one
    more `git log -1` and lets the reader see the staleness themselves.
    """
    import subprocess
    try:
        done = subprocess.run(
            ["git", "-C", str(ROOT), "log", "-1", "--format=%h, committed %cs",
             base, "--"],
            capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return base
    if done.returncode != 0 or not done.stdout.strip():
        return base
    return f"{base} ({done.stdout.strip()})"


def base_is_remote_tracking(base: str) -> bool:
    """Whether `base` names a refs/remotes/ ref, whose freshness is a fetch."""
    import subprocess
    try:
        done = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "--symbolic-full-name", base],
            capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.stdout.strip().startswith("refs/remotes/")


def branch_problems(base: str) -> list:
    """Guides this branch changes relative to `base`, as problems.

    This is the half of JAN-715 that stops it recurring. Making a plain
    generator run write to build/ keeps a card from committing a guide by
    accident; this keeps it from doing so on purpose, and it is the cheap check
    to run before opening a pull request. It is a `git diff --name-only` and
    nothing else -- 40 ms, no QApplication, no rebuild.
    """
    import subprocess
    paths = [f"apps/webcreator/{n}" for n in GUIDES]
    try:
        done = subprocess.run(
            ["git", "-C", str(ROOT), "diff", "--name-only", f"{base}...HEAD",
             "--"] + paths,
            capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        return [f"could not ask git what this branch changes: {exc}"]
    if done.returncode != 0:
        # An unknown base is a bad invocation, not a clean branch; saying
        # nothing here is how a check stops checking without anyone noticing.
        return [f"git could not compare against '{base}': "
                f"{done.stderr.strip() or 'no such revision'}"]
    changed = [p for p in done.stdout.split() if p]
    if not changed:
        return []
    return [f"this branch changes {len(changed)} committed guide(s), which is "
            f"what makes branches conflict on bytes nobody can merge:"] + \
           [f"    {p}" for p in changed] + \
           ["    drop them from the branch (`git checkout %s -- apps/webcreator/`) "
            "and rebuild for yourself with a plain `python3 "
            "tools/build-webmanual.py`, which writes to build/webcreator/" % base]


def check(verbose: bool):
    problems = []
    counts = {}

    for name in REQUIRED:
        if not (OUT / name).exists():
            problems.append(f"apps/webcreator/{name}: the generator writes this "
                            f"and it is not committed")

    with tempfile.TemporaryDirectory(prefix="check-webmanual-fresh-") as tmp:
        built_root = Path(tmp) / "webcreator"
        platform = regenerate(built_root, verbose)

        for name in COMPARED:
            rebuilt = built_root / name
            if not rebuilt.exists():
                problems.append(f"apps/webcreator/{name}: the generator ran but "
                                f"did not write it")
                continue
            committed = OUT / name
            if not committed.exists():
                problems.append(f"apps/webcreator/{name}: the generator writes "
                                f"this and it is not committed")
                continue
            found = describe(name, committed.read_bytes(), rebuilt.read_bytes(),
                             counts)
            if found:
                problems.extend(found)

    for name, _pattern, _replacement in DATE_PATTERNS:
        if not counts.get(name):
            problems.append(
                f"the '{name}' build-date pattern matched nothing. Either "
                f"build-webmanual.py stopped stamping the date there or the "
                f"wording around it changed; until DATE_PATTERNS in this file is "
                f"updated, the manual will look stale a day after it is built")
    return problems, counts, platform


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--verbose", action="store_true",
                    help="let build-webmanual.py print its own progress")
    ap.add_argument("--branch", nargs="?", const="origin/main", metavar="BASE",
                    help="instead of rebuilding, check that this branch changes "
                         "none of the committed guides (default base origin/main, "
                         "which is as fresh as this clone's last fetch and no "
                         "fresher; the commit compared against is named in the "
                         "output). Fast; run it before opening a pull request")
    args = ap.parse_args()

    if args.branch:
        where = describe_base(args.branch)
        problems = branch_problems(args.branch)
        if problems:
            print("webmanual-fresh: this branch carries committed guides, "
                  "compared against %s (JAN-715)" % where, file=sys.stderr)
            for p in problems:
                print(f"  {p}", file=sys.stderr)
            if base_is_remote_tracking(args.branch):
                print("  if that is not the commit %s is really on, this clone "
                      "has not fetched lately and the report above is about "
                      "main's commits rather than this branch's: `git fetch` "
                      "and run this again (JAN-814)" % args.branch,
                      file=sys.stderr)
            return 1
        print("webmanual-fresh: OK -- compared against %s, this branch changes "
              "none of %s, so it cannot conflict with another branch over them"
              % (where, ", ".join(GUIDES)))
        return 0

    problems, counts, platform = check(args.verbose)
    if problems:
        print("webmanual-fresh: %d problem(s) -- on main, refresh with "
              "`python3 tools/build-webmanual.py --publish` and commit "
              "apps/webcreator/ on its own. On a branch, this means the branch "
              "is carrying a guide it should not: drop those files from it and "
              "rebuild for yourself with a plain run, which writes to "
              "build/webcreator/ (JAN-715)" % len(problems), file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        # Which platform rendered the comparison is part of the verdict. Every
        # figure is a grab of a live widget, so a rebuild on one platform and a
        # committed guide published from another differ for a reason that has
        # nothing to do with freshness -- and the reader cannot tell which they
        # are looking at unless the check says (JAN-881).
        print("  this answer is about the '%s' Qt platform, which is what "
              "rendered the rebuild. The committed guides are only comparable "
              "against a run on the platform they were published from" %
              platform, file=sys.stderr)
        return 1
    stamps = ", ".join(f"{n} {name}" for name, n in sorted(counts.items()))
    print("webmanual-fresh: OK -- manual.html and quickstart.html match a fresh "
          "run of build-webmanual.py on the '%s' Qt platform; build dates "
          "normalised: %s; manual.pdf and quickstart.pdf present (see --help "
          "for why their bytes are not compared)" % (platform, stamps))
    return 0


if __name__ == "__main__":
    sys.exit(main())
