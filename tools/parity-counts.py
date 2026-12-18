#!/usr/bin/env python3
"""Count an app's parity register, so no card has to write a total down.

    python3 tools/parity-counts.py            # every app, totals and sections
    python3 tools/parity-counts.py --app paint
    python3 tools/parity-counts.py --quiet    # the one-line totals only

This is the recipe `docs/FEATURE-PARITY.md` used to carry in prose, run instead
of asked for. Its own words, before this file existed:

    A card that ticks a box or adds cases has to move two totals and a
    composition line at the head of a 1,400-line file, and card after card has
    moved the boxes and left the totals.

It then wrote the fix out as two greps and asked each card to run them. Cards
did not, repeatedly and by name — JAN-689, JAN-698 and JAN-691 each added cases
and none moved a total, and the head of the document was claiming 109 cases
against a suite of 117 and 100 ticks against 103 boxes when it was next read.

Two separate things go wrong when a derived number is kept by hand, and this
file is here for both:

1. *It is wrong.* A total nobody recomputed is a total that drifted, and a
   register whose head disagrees with its body is worth less than one with no
   head at all.

2. *It is a merge conflict.* Two totals and a composition line, at a fixed place
   in one file, that **every** card has to rewrite — so any two cards conflict
   there by construction, whatever different boxes they ticked. Measured on
   16 December 2026: of five pull requests conflicting over WEBcreator, the
   register's share of the conflict was these lines and nothing else. The
   per-section boxes, which is where the cards' real work was, merged clean
   (JAN-715).

So the numbers are not written in the register any more. The register carries
the boxes; this carries the arithmetic.

*What is counted, and why from two places.* Ticks and open boxes come from the
register's own `- [x]` / `- [ ]` markers, which is what a box *is*. Cases come
from `def test_` in `test_parity.py`, which is what a case is — not from the
suite's own run, so this stays a 30 ms text count rather than a PySide6 import.
`python3 -m unittest -v test_parity` remains the thing that proves the cases
pass; this only says how many there are to prove.

*Why it takes an app.* It was WEBcreator-only until JAN-226, which gave
PAINTcanvas its first register and its first suite. Both halves sit at a fixed
place inside the app's own directory, so the second app cost one entry in
`APPS` and no new arithmetic — and the third will cost the same.
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: Every app that keeps a register, by its directory name under ``apps/``.
APPS = ("webcreator", "paint")


def paths(app: str):
    """``(register, suite)`` for one app. Both are at a fixed place inside it."""
    base = ROOT / "apps" / app
    return base / "docs" / "FEATURE-PARITY.md", base / "test_parity.py"

#: A box, at the start of a line, with the indent the register uses.
BOX = re.compile(r"^\s*- \[([x ])\]", re.MULTILINE)
#: "## A. The window  (guide ch. 1-2, p. 11)" -> the letter and the title.
SECTION = re.compile(r"^## ([A-Z])\. +(.+?)\s*(?:\(guide|$)", re.MULTILINE)
#: A case. The suite is plain unittest, so this is every one of them.
CASE = re.compile(r"^\s*def (test_\w+)", re.MULTILINE)


def sections(text: str):
    """[(letter, title, ticked, open)], in the register's own order.

    Boxes above the first section heading belong to no section — there are none
    today, and a day when there are should show up as a discrepancy between the
    section rows and the total rather than be silently absorbed into section A.
    """
    heads = list(SECTION.finditer(text))
    rows = []
    for i, head in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = text[head.start():end]
        marks = [m.group(1) for m in BOX.finditer(body)]
        rows.append((head.group(1), head.group(2).strip(),
                     marks.count("x"), marks.count(" ")))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quiet", action="store_true",
                    help="the one-line totals only")
    ap.add_argument("--app", choices=APPS, action="append",
                    help="count one app (repeatable); default is all of them")
    args = ap.parse_args()

    for app in (args.app or APPS):
        if count(app, quiet=args.quiet) != 0:
            return 2
    return 0


def count(app: str, quiet: bool = False) -> int:
    """Print one app's totals, and its per-section breakdown unless quiet."""
    register, suite = paths(app)
    for path in (register, suite):
        if not path.is_file():
            print(f"not found: {path.relative_to(ROOT)}", file=sys.stderr)
            return 2

    text = register.read_text(encoding="utf-8")
    marks = [m.group(1) for m in BOX.finditer(text)]
    ticked, opened = marks.count("x"), marks.count(" ")
    cases = len(set(CASE.findall(suite.read_text(encoding="utf-8"))))

    print(f"{app}: {ticked} ticked, {opened} open or declined, "
          f"{ticked + opened} boxes; {cases} cases in test_parity.py")
    if quiet:
        return 0

    rows = sections(text)
    print()
    for letter, title, yes, no in rows:
        tail = f", {no} open" if no else ""
        print(f"  {letter}. {title:<34} {yes} ticked{tail}")

    # A box outside every section would otherwise go unmentioned; see sections().
    placed = sum(yes + no for _l, _t, yes, no in rows)
    if placed != ticked + opened:
        print(f"\n  note: {ticked + opened - placed} box(es) are above the first "
              f"'## X.' heading and are in the total but in no section")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
