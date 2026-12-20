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

*Counted by id, since JAN-839.* Every box opens with its own id — ``- [x]
`A-07` The JAN-204 theme rule …`` — so what is tallied below is **ids**, not
checkbox lines. The difference matters in exactly one case and it is the case
that cost JAN-835 a merge: a box duplicated by a resolution is one id written
twice, and counting lines would report one gap as two or one built feature as
still open. Counting ids reports it once, and the line under each app's totals
says the duplicate is there. Naming it and refusing it is
`tools/check-parity-register.py`'s job, not this file's; this one is arithmetic.

Each section row also carries its **next free id**, which is how a branch adding
a box picks one without counting fifty boxes by hand. Two branches that both ask
on the same day get the same answer and collide on one line — which is the right
failure: a loud conflict over an id beats two boxes for one gap merging clean.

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

#: A box, at the start of a line, with the indent the register uses, and the id
#: it has carried since JAN-839. The id is optional *here* so an un-numbered box
#: is counted and reported rather than vanishing from the arithmetic;
#: `check-parity-register.py` is what refuses it.
BOX = re.compile(r"^\s*- \[([x ])\](?: `([A-Z]-\d{2})`)?", re.MULTILINE)
#: "## A. The window  (guide ch. 1-2, p. 11)" -> the letter and the title.
SECTION = re.compile(r"^## ([A-Z])\. +(.+?)\s*(?:\(guide|$)", re.MULTILINE)
#: A case. The suite is plain unittest, so this is every one of them.
CASE = re.compile(r"^\s*def (test_\w+)", re.MULTILINE)


def unfenced(text: str) -> str:
    """The register with its fenced blocks blanked, line for line.

    Both registers open with a worked example of what a box looks like, inside a
    fence, and an example is not a box. Blanked rather than dropped so the
    document keeps its line count and a section still slices out as one stretch.
    Everything downstream reads this, never the raw text.
    """
    out, fenced = [], False
    for line in text.split("\n"):
        if line.startswith("```"):
            fenced = not fenced
            out.append("")
        else:
            out.append("" if fenced else line)
    return "\n".join(out)


def tally(text: str):
    """``(ticked, open, boxes, unnumbered)`` over one stretch of a register.

    Ticks and open boxes are counted over *ids*, so a box duplicated by a
    resolution counts once — see this file's docstring. ``boxes`` is the raw
    checkbox-line count, which is what makes the duplicate visible: a register
    with more lines than ids has one, and a register with any ``unnumbered`` has
    a box nothing can refer to.
    """
    marks = {}
    boxes = unnumbered = 0
    for m in BOX.finditer(text):
        boxes += 1
        if m.group(2) is None:
            unnumbered += 1
        else:
            marks[m.group(2)] = m.group(1)
    return (sum(v == "x" for v in marks.values()),
            sum(v == " " for v in marks.values()),
            boxes, unnumbered)


def next_free(text: str, letter: str) -> str:
    """The id a new box in this section takes: one past the highest written.

    One *past the highest*, not the first gap. A deleted box's id is retired
    with it — reusing it would point two cards, two commit messages and two
    conversations at two different boxes, which is the whole thing ids exist to
    stop.
    """
    used = [int(m.group(2)[2:]) for m in BOX.finditer(text)
            if m.group(2) and m.group(2)[0] == letter]
    return f"{letter}-{max(used) + 1 if used else 1:02d}"


def sections(text: str):
    """[(letter, title, ticked, open, next free id)], in the register's own order.

    Boxes above the first section heading belong to no section — there are none
    today, and a day when there are should show up as a discrepancy between the
    section rows and the total rather than be silently absorbed into section A.
    """
    heads = list(SECTION.finditer(text))
    rows = []
    for i, head in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = text[head.start():end]
        yes, no, _boxes, _un = tally(body)
        rows.append((head.group(1), head.group(2).strip(), yes, no,
                     next_free(body, head.group(1))))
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

    text = unfenced(register.read_text(encoding="utf-8"))
    ticked, opened, lines, unnumbered = tally(text)
    cases = len(set(CASE.findall(suite.read_text(encoding="utf-8"))))

    print(f"{app}: {ticked} ticked, {opened} open or declined, "
          f"{ticked + opened} boxes; {cases} cases in test_parity.py")

    # Both of these mean the register is red; say which, and leave the refusing
    # to the guard. See this file's docstring for why ids and not lines.
    if unnumbered:
        print(f"  note: {unnumbered} checkbox line(s) carry no id and are in no "
              f"count above — run tools/check-parity-register.py")
    if lines - unnumbered > ticked + opened:
        print(f"  note: {lines - unnumbered - ticked - opened} id(s) are written "
              f"more than once — run tools/check-parity-register.py")
    if quiet:
        return 0

    rows = sections(text)
    print()
    for letter, title, yes, no, nxt in rows:
        tail = f", {no} open" if no else ""
        row = f"  {letter}. {title:<34} {yes} ticked{tail}"
        # A couple of the titles are longer than the column; pad, never collide.
        print(f"{row}{' ' * max(2, 62 - len(row))}next: {nxt}")

    # A box outside every section would otherwise go unmentioned; see sections().
    placed = sum(yes + no for _l, _t, yes, no, _n in rows)
    if placed != ticked + opened:
        print(f"\n  note: {ticked + opened - placed} box(es) are above the first "
              f"'## X.' heading and are in the total but in no section")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
