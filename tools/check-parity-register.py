#!/usr/bin/env python3
"""No parity box is written twice, and no box is both ticked and open.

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
invariant that no mechanism can be trusted to preserve:

  1. no two boxes in a register say the same thing;
  2. no box is ticked in one place and open in another;
  3. no conflict marker survives a resolution.

The one-to-one between ticked boxes and cases is checked separately and both
ways round, by `test_every_case_is_cited_and_every_citation_exists` in
`test_parity.py` -- the register's own rule, enforced where the cases are.

How a box is fingerprinted, and why it is deliberately blunt
-----------------------------------------------------------
The lead of a box -- its bolded phrase if it has one, otherwise its first line
-- with code spans, parentheticals and stop words removed, reduced to its first
four significant words. Blunt on purpose: it has to match a box reworded by one
branch against the same box reworded by another, and those two will not agree
on punctuation, page citation or emphasis. It is not trying to understand the
boxes, only to notice that two of them open the same way.

Measured on the register as it stands: 281 boxes, 0 collisions. Measured on the
two duplicates this guard was written after -- the 3D-layer-effects and
effects-as-properties boxes, each left present twice, once ticked and once open,
during the JAN-835 merge of PR #102 -- it reports both. `--self-test` is that
measurement, so the guard proves its own point the way `check-hints.py` does.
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

BOX = re.compile(r'^- \[([ x])\] (.+?)(?=^- \[|^\n|^#)', re.S | re.M)
MARKER = re.compile(r'^(<<<<<<< |>>>>>>> |=======$)', re.M)


def fingerprint(body):
    """The blunt identity of a box -- see this file's docstring."""
    first = body.strip().split('\n')[0].strip()
    bold = re.match(r'\*\*(.+?)\*\*', first)
    lead = bold.group(1) if bold else first
    lead = re.sub(r'`[^`]*`', ' ', lead)       # case names, code spans
    lead = re.sub(r'\(.*?\)', ' ', lead)       # (guide p. 48), (JAN-790)
    lead = re.sub(r'[^a-z ]', ' ', lead.lower())
    words = [w for w in lead.split() if w not in STOP]
    return ' '.join(words[:4])


def check_text(text, label, out=sys.stderr):
    """Returns (box count, list of fault strings)."""
    faults = []

    if MARKER.search(text):
        bad = sorted({m.group(1).strip() for m in MARKER.finditer(text)})
        faults.append(f"{label}: conflict marker(s) left in the file: {', '.join(bad)}")

    boxes = BOX.findall(text)
    seen = collections.defaultdict(list)
    for mark, body in boxes:
        fp = fingerprint(body)
        if fp:
            seen[fp].append((mark, ' '.join(body.strip().split('\n')[0].split())[:72]))

    for fp, hits in sorted(seen.items()):
        if len(hits) < 2:
            continue
        marks = {m for m, _ in hits}
        if marks == {'x', ' '}:
            why = "ticked in one place and open in another"
        else:
            why = f"written {len(hits)} times"
        faults.append(f"{label}: a box is {why} -- \"{fp}\"")
        for mark, line in hits:
            faults.append(f"    [{mark}] {line}")

    return len(boxes), faults


def registers(app=None):
    found = sorted(ROOT.glob("apps/*/docs/FEATURE-PARITY.md"))
    if app:
        found = [p for p in found if p.parts[-3] == app]
    return found


def self_test():
    """Break the register on purpose, two ways, and require both to be caught."""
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
    print(f"self-test: {n} boxes, clean")

    ok = True

    # 1. the JAN-835 duplicate: the same box present twice, once ticked, once open.
    anchor = "- [ ] A Layer Effects *library*"
    if anchor not in clean:
        print("self-test: the anchor this check was measured against has moved; "
              "point it at any open box and re-measure", file=sys.stderr)
        return 1
    duped = clean.replace(anchor, (
        "- [ ] **3D layer effects (p. 58).** None. No bump map, no pattern map.\n"
        + anchor), 1)
    _, faults = check_text(duped, "duped")
    if any("ticked in one place and open in another" in f for f in faults):
        print("self-test: a box both ticked and open is caught")
    else:
        print("self-test: FAILED to catch a box both ticked and open", file=sys.stderr)
        ok = False

    # 2. a resolution left half-done.
    _, faults = check_text(clean + "\n=======\n", "markered")
    if any("conflict marker" in f for f in faults):
        print("self-test: a surviving conflict marker is caught")
    else:
        print("self-test: FAILED to catch a conflict marker", file=sys.stderr)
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
          f"({apps}), none written twice, none both ticked and open")
    return 0


if __name__ == "__main__":
    sys.exit(main())
