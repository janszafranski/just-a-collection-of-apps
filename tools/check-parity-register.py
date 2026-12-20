#!/usr/bin/env python3
"""Every parity box carries its own id, no id is used twice, and no box is both
ticked and open.

    tools/check-parity-register.py            # every app with a register
    tools/check-parity-register.py --app paint
    tools/check-parity-register.py --self-test

Why this file exists
--------------------
On 19 December 2026 six open pull requests in this repository all conflicted on
`apps/paint/docs/FEATURE-PARITY.md` and nothing else (JAN-835). The obvious
reading is that each branch appends its own rows and whichever lands first
conflicts the rest, so the resolution is "keep both sides" and the real fix is a
merge driver that unions them.

Landing the six showed that reading to be wrong, and it is worth writing down
because the wrong fix is worse than no fix. Seven of the twelve conflicting
regions were not appends at all. They were two branches **editing the same box**
because both had learned something about it:

  * JAN-784 read Serif's videos and JAN-785 read the forum, and both wrote a box
    for customisable keyboard shortcuts, and both wrote one for batch processing.
    Two sources, one gap, two boxes.
  * JAN-786 ticked layer offsets, JAN-789 ticked the adjustment-layer mask,
    JAN-788 ticked colour modes and the swatch set, JAN-790 ticked filter layers
    and 3D effects, JAN-791 ticked editable shapes and the brush library -- each
    against a box `main` still carried as open.
  * JAN-784 *corrected* the colour-modes box (X8's document modes are
    RGB/Greyscale/Lab at 8 or 16 bits -- not CMYK, indexed or duotone) and
    JAN-787 ticked eighteen printing boxes, while branches written earlier still
    carried the superseded wording.

A union merge driver automates exactly the mistake that needed judgement: it
would have produced a register asserting a thing and its refutation a few lines
apart, with `parity-counts.py` counting one gap as two and a built feature as
still open. Splitting the register into one file per section would be worse
still for this class -- two branches that both discover the keyboard-shortcuts
gap would then write two files, nothing would conflict, and the duplicate would
ship silently. A loud conflict is better than a quiet double-count.

So the register stays one hand-edited file, and what is mechanised is the
invariant that no mechanism can be trusted to preserve.

The ids, and what they bought (JAN-839)
---------------------------------------
Until JAN-839 a box had no identity but its prose, so a branch could only say
which box it meant by quoting it -- which is why two branches could not touch
the same section without colliding on text, and why a reader could not tell "the
same box, reworded" from "a second box about the same thing" except by reading
both. Every box now opens with a short id, written once and never reused:

    - [x] `A-07` The JAN-204 theme rule: flat, follows light/dark on its own ...

The letter is the section the box sits in; the number is its position in that
section when the ids were written, and it does **not** move again. A branch
addresses a box by id -- tick `E-04`, add `E-19`, reword `H-03` -- which is what
lets two branches edit different boxes in one section without touching the same
line. `FEATURE-PARITY.md` carries that rule for its own readers, beside "What
holds a tick up".

What this changed here is that asking "are these two the same box?" stopped
being a guess at the prose and became an exact question, and that two checks
which were not possible at all before became possible. The guess is kept anyway,
as a sixth question -- see below.

The five checks
---------------
1. **Every box has an id.** A box added without one is a box nothing can refer
   to, and it is also the only way checks 2 to 4 can be dodged.
2. **An id's letter is the section it sits in.** Catches a box moved between
   sections with its id left behind, which would otherwise read as a fact about
   a chapter it is no longer under.
3. **No id is used twice.** Exact, where the old fingerprint was a guess.
4. **No box is ticked in one place and open in another.** A special case of 3
   reported in its own words, because it is the one that corrupts the counts:
   `parity-counts.py` would report a built feature as still open.
5. **No conflict marker survives a resolution.**

The one-to-one between ticked boxes and cases is checked separately and both
ways round, by `test_every_case_is_cited_and_every_citation_exists` in
`test_parity.py` -- the register's own rule, enforced where the cases are.

The blunt fingerprint is kept, and why
--------------------------------------
Ids cannot catch the JAN-784/JAN-785 case that started all of this. Two branches
that each *discover* the keyboard-shortcuts gap write two new boxes, and the two
take different ids -- `A-19` and `A-20`, both valid, both unique, and one of
them a duplicate of the other in everything but its number. An id tells you two
boxes are the same box; it cannot tell you two boxes are about the same thing.

So the heuristic stays as a sixth question, now asked only between boxes with
*different* ids: the lead of a box -- its bolded phrase if it has one, otherwise
its first line -- with the id, code spans, parentheticals and stop words
removed, reduced to its first four significant words. Blunt on purpose: it has
to match a box reworded by one branch against the same box reworded by another,
and those two will not agree on punctuation, page citation or emphasis. It is
not trying to understand the boxes, only to notice that two of them open the
same way.

Measured on the registers as they stand: 466 boxes, every one with an id, 0
collisions of either kind. `--self-test` breaks the register on purpose six ways
-- at least one per check, and two for the duplicate id, because a duplicate
with matching ticks and a duplicate with differing ticks are reported in
different words -- and requires every one of them to be caught, so the guard
proves its own point the way `check-hints.py` does.
"""

import argparse
import collections
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: Words that carry no identity. Dropped before the first four are taken, so
#: "A brush library" and "The brush library" fingerprint alike.
STOP = {
    'a', 'an', 'the', 'and', 'or', 'of', 'to', 'in', 'is', 'are', 'on', 'that',
    'it', 'its', 'for', 'with', 'not', 'no', 'as', 'at', 'by', 'from', 'this',
}

#: "## A. The window and its chrome  (guide ch. 1, p. 1)" -> the letter.
SECTION = re.compile(r'^## ([A-Z])\. ')
#: A box opens a line. Leading whitespace is allowed, matching the regex
#: `parity-counts.py` counts with: a box the counter counts and this guard did
#: not see is a box that could be added without an id and never refused.
BOX_START = re.compile(r'^\s*- \[([x ])\] (.*)$')
#: The id, which opens the body: "`A-07` The JAN-204 theme rule ...".
BOX_ID = re.compile(r'^`([A-Z])-(\d{2})` ')
#: Git's own three, exactly as it writes them -- seven characters and a name, or
#: seven on their own. Narrow on purpose: `=======` under a line is a setext
#: heading, and a guard that cannot tell those apart is a guard nobody trusts.
MARKER = re.compile(r'^(<<<<<<< |>>>>>>> |=======$)', re.M)


class Box:
    """One box: where it sits, whether it is ticked, its id, and its first line.

    Only the first line is kept. A box's continuation lines are its evidence and
    its citations, and neither of the two questions asked here -- which box is
    this, and does another box open the same way -- is asked of them.
    """

    def __init__(self, line_no, section, mark, head):
        self.line_no = line_no
        self.section = section
        self.mark = mark
        self.head = head
        found = BOX_ID.match(head)
        self.id = f"{found.group(1)}-{found.group(2)}" if found else None
        self.letter = found.group(1) if found else None

    @property
    def lead(self):
        """The box's first line, trimmed for a fault message."""
        return ' '.join(self.head.split())[:78]


def boxes(text):
    """Every box in a register, in document order, each knowing its section.

    Fenced blocks are skipped. Both registers open with a worked example of what
    a box looks like, inside a fence, and an example is not a box -- counting one
    would report its id as a duplicate of the real box it was copied from.
    """
    found, section, fenced = [], None, False
    for line_no, line in enumerate(text.split('\n'), 1):
        if line.startswith('```'):
            fenced = not fenced
            continue
        if fenced:
            continue
        head = SECTION.match(line)
        if head:
            section = head.group(1)
            continue
        start = BOX_START.match(line)
        if start:
            found.append(Box(line_no, section, start.group(1), start.group(2)))
    return found


def fingerprint(box):
    """The blunt identity of a box -- see this file's docstring."""
    first = BOX_ID.sub('', box.head.strip())
    bold = re.match(r'\*\*(.+?)\*\*', first)
    lead = bold.group(1) if bold else first
    lead = re.sub(r'`[^`]*`', ' ', lead)       # case names, code spans
    lead = re.sub(r'\(.*?\)', ' ', lead)       # (guide p. 48), (JAN-790)
    lead = re.sub(r'[^a-z ]', ' ', lead.lower())
    words = [w for w in lead.split() if w not in STOP]
    return ' '.join(words[:4])


def check_text(text, label):
    """Returns (box count, list of fault strings). Indented strings are detail."""
    faults = []
    found = boxes(text)

    # 5. A resolution left half-done. First, because nothing below means much
    #    while both sides of a conflict are still in the file.
    if MARKER.search(text):
        bad = sorted({m.group(1).strip() for m in MARKER.finditer(text)})
        faults.append(f"{label}: conflict marker(s) left in the file: "
                      f"{', '.join(bad)}")

    # 1. Every box has an id.
    for box in found:
        if box.id is None:
            faults.append(f"{label}:{box.line_no}: a box has no id -- give it the "
                          f"next free one from `tools/parity-counts.py`")
            faults.append(f"    [{box.mark}] {box.lead}")

    # 2. An id's letter is the section it sits in.
    for box in found:
        if box.id and box.section and box.letter != box.section:
            faults.append(f"{label}:{box.line_no}: `{box.id}` sits in section "
                          f"{box.section}, not {box.letter}")
            faults.append(f"    [{box.mark}] {box.lead}")

    # 3 and 4. No id twice, and the ticked/open case in its own words.
    by_id = collections.defaultdict(list)
    for box in found:
        if box.id:
            by_id[box.id].append(box)
    for box_id, hits in sorted(by_id.items()):
        if len(hits) < 2:
            continue
        if {h.mark for h in hits} == {'x', ' '}:
            why = "ticked in one place and open in another"
        else:
            why = f"used {len(hits)} times"
        faults.append(f"{label}: `{box_id}` is {why}")
        for hit in hits:
            faults.append(f"    line {hit.line_no}: [{hit.mark}] {hit.lead}")

    # The sixth question, which the ids cannot answer: two *different* boxes
    # that open the same way. See this file's docstring.
    by_lead = collections.defaultdict(list)
    for box in found:
        if box.id and len(by_id[box.id]) == 1:
            fp = fingerprint(box)
            if fp:
                by_lead[fp].append(box)
    for fp, hits in sorted(by_lead.items()):
        if len(hits) < 2:
            continue
        faults.append(f"{label}: {len(hits)} boxes open the same way -- "
                      f"\"{fp}\" -- so one of them may be a second box about a "
                      f"thing already registered")
        for hit in hits:
            faults.append(f"    {hit.id}: [{hit.mark}] {hit.lead}")

    return len(found), faults


def registers(app=None):
    found = sorted(ROOT.glob("apps/*/docs/FEATURE-PARITY.md"))
    if app:
        found = [p for p in found if p.parts[-3] == app]
    return found


#: Each break is (name, how to make it, the words the fault must carry). One per
#: check, so a check deleted from `check_text` fails the self-test by name.
def breaks(clean):
    #: Two real box leads, one open and one ticked. Whole lines, so a reword
    #: makes the self-test say the anchor moved rather than quietly pass.
    OPEN = ("- [ ] `E-29` A Layer Effects *library*: a tab of saved effect "
            "combinations in user")
    TICK = "- [x] `C-01` Add and delete a layer (p. 22) — `test_add_and_delete_a_layer`"
    return [
        ("a box with no id",
         lambda t: t.replace(OPEN, OPEN.replace("`E-29` ", ""), 1),
         "a box has no id"),
        ("an id in the wrong section",
         lambda t: t.replace(OPEN, OPEN.replace("`E-29`", "`L-29`"), 1),
         "`L-29` sits in section E, not L"),
        ("an id used twice",
         lambda t: t.replace(OPEN, OPEN + "\n" + OPEN, 1),
         "`E-29` is used 2 times"),
        ("the JAN-835 duplicate: the same box ticked and open",
         lambda t: t.replace(TICK, TICK.replace("[x]", "[ ]") + "\n" + TICK, 1),
         "`C-01` is ticked in one place and open in another"),
        ("two different boxes opening the same way",
         lambda t: t.replace(OPEN, OPEN.replace("`E-29`", "`E-98`") + "\n" + OPEN, 1),
         "boxes open the same way"),
        ("a surviving conflict marker",
         lambda t: t + "\n=======\n",
         "conflict marker"),
    ]


def self_test():
    """Break the register on purpose, once per check, and require each catch."""
    paths = registers("paint")
    if not paths:
        print("self-test: apps/paint has no register to break", file=sys.stderr)
        return 1
    clean = paths[0].read_text()

    n, faults = check_text(clean, "clean")
    if faults:
        print(f"self-test: the register is already red, so a break proves nothing "
              f"({len(faults)} fault lines)", file=sys.stderr)
        return 1
    print(f"self-test: {n} boxes, every one with an id, clean")

    ok = True
    for name, break_it, wanted in breaks(clean):
        broken = break_it(clean)
        if broken == clean:
            print(f"self-test: the anchor for \"{name}\" has moved; point it at "
                  f"any box in the register and re-measure", file=sys.stderr)
            ok = False
            continue
        _, faults = check_text(broken, "broken")
        if any(wanted in f for f in faults):
            print(f"self-test: {name} is caught")
        else:
            print(f"self-test: FAILED to catch {name}", file=sys.stderr)
            for f in faults:
                print(f"    saw: {f}", file=sys.stderr)
            ok = False

    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--app", help="just this app (default: every app with a register)")
    ap.add_argument("--self-test", action="store_true",
                    help="break the register on purpose and require the breaks to be caught")
    args = ap.parse_args()

    if args.self_test:
        return self_test()

    paths = registers(args.app)
    if not paths:
        print("parity-register: no FEATURE-PARITY.md found" +
              (f" for {args.app}" if args.app else ""), file=sys.stderr)
        return 1

    total, faults = 0, []
    for path in paths:
        n, f = check_text(path.read_text(), str(path.relative_to(ROOT)))
        total += n
        faults += f

    if faults:
        print(f"{len([f for f in faults if not f.startswith('    ')])} fault(s):",
              file=sys.stderr)
        for f in faults:
            print(f"  {f}" if not f.startswith("    ") else f, file=sys.stderr)
        return 1

    apps = ", ".join(p.parts[-3] for p in paths)
    print(f"parity-register: OK -- {total} boxes across {len(paths)} register(s) "
          f"({apps}), every one with an id, none used twice, none both ticked "
          f"and open")
    return 0


if __name__ == "__main__":
    sys.exit(main())
