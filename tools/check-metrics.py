#!/usr/bin/env python3
"""Do the three builds still share one radius vocabulary?

    tools/check-metrics.py                            # this repository only
    tools/check-metrics.py --ga DIR --pd DIR          # all three
    tools/check-metrics.py --ga DIR --pd DIR --table  # print what it holds them to

`spec/shared-metrics.json` is one table committed **byte-identical** to
`just-a-collection-of-apps`, `graphicartist` and `pagedesigner`. This holds every
place each of the three states a radius or a scroll-bar metric against it.

Why a cross-repo check and not three local ones
-----------------------------------------------
Three local ones is what we had. The colour half of JAN-204 converged -- 20
`QPalette` roles through an identical chain, a 6% ladder with a 2.0 L* floor in
all three -- and the metrics did not come with it, because nothing compared the
numbers. Each build grew its own scale under a green guard:

    build              control  floating  flush  pill
    Python suite       6        6         0      999
    PAGEdesigner       3        6         0      defined, never used
    GRAPHICartist      4        8         --     no token at all

So the same button was 6px round in PAINTcanvas, 3px in PAGEdesigner and 4px in
GRAPHICartist. Three green guards in three repositories is exactly how that
survived, and a fourth green guard in a fourth place would not have caught it
either. The numbers have to live in **one** file that all three read.

Two halves, and the local half runs everywhere
----------------------------------------------
**Local** (always): every statement of a shared metric inside this checkout, held
against this checkout's own copy of the table. `tools/check-flat.py` calls this
half, so the suite's existing guard fails on a drift with no new wiring.

**Cross-repo** (needs `--ga` / `--pd`): the sibling's copy of the table must be
the same bytes, and that sibling's own statements must match it. The byte check
is the half that matters: the local half of all three passes happily if somebody
edits the table in one repository and its own tokens in the same commit. Only
comparing the files catches that, and only something that can see two checkouts
at once can compare them.

A sibling that is not given is reported **SKIPPED**, named, and the exit stays 0
-- a sibling that is given and missing is a fault. Silence is not a pass here:
the whole failure this exists to stop looked like three passes.

Where each build states a number
--------------------------------
    just-a-collection-of-apps  tools/check-flat.py's KIT (the apps are held
                               against KIT by check-flat.py itself, so the kit
                               is the only statement here)
    graphicartist              mockups/tokens.css (canonical), spec/tokens.json
                               (generated from it), docs/DESIGN-TOKENS.md §5.2
    pagedesigner               docs/DESIGN-TOKENS.md (canonical),
                               spec/tokens.json (generated from it),
                               app/src/app/Flat.h
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TABLE = "spec/shared-metrics.json"

#: The repository each `spellings` column belongs to, by its directory's own
#: identity rather than by what the caller named the directory.
HERE = "just-a-collection-of-apps"


def load_table(root: Path) -> dict:
    return json.loads((root / TABLE).read_text(encoding="utf-8"))


def want(table: dict) -> dict[str, int]:
    return {k: v["px"] for k, v in table["metrics"].items()}


# --- reading a number out of each build's own files ---------------------------
#
# Each reader returns {statement: {metric: px}}, where `statement` is the file
# the number was read out of, spelt the way a reader of the fault message would
# have to go and look at it. A metric a build does not spell is simply absent --
# `spellings` in the table says which those are and why.


def _css_tokens(text: str, names: list[str]) -> dict[str, int]:
    """`  --radius: 6px;` out of a CSS custom-property block.

    Only the base `:root`. An `@media` override states the same name again and
    is a different number on purpose (`--hairline` is 2 above 1.5dppx), so
    taking the last match would read the override as the value.
    """
    out: dict[str, int] = {}
    base = text.split("@media")[0]
    for name in names:
        m = re.search(rf"^\s*{re.escape(name)}\s*:\s*(\d+)px\s*;", base, re.M)
        if m:
            out[name] = int(m.group(1))
    return out


def _md_table(text: str, names: list[str]) -> dict[str, int]:
    """`| `--radius` | 6 | buttons, fields, panels |` out of a markdown table."""
    out: dict[str, int] = {}
    for name in names:
        m = re.search(rf"^\|\s*`{re.escape(name)}`\s*\|\s*(\d+)\s*\|", text, re.M)
        if m:
            out[name] = int(m.group(1))
    return out


def _unspell(found: dict[str, int], spelling: dict[str, str]) -> dict[str, int]:
    """Turn a build's own token names back into the table's row names."""
    back = {v: k for k, v in spelling.items()}
    return {back[k]: v for k, v in found.items() if k in back}


def read_suite(root: Path, spelling: dict[str, str]) -> dict[str, dict[str, int]]:
    kit = (root / "tools" / "check-flat.py").read_text(encoding="utf-8")
    found: dict[str, int] = {}
    for row, name in spelling.items():
        if row == "scrollbar-thumb":
            continue                      # derived in the kit, checked as derived
        m = re.search(rf"^{re.escape(name)} = (\d+)$", kit, re.M)
        if m:
            found[row] = int(m.group(1))
    return {"tools/check-flat.py (KIT)": found}


def read_graphicartist(root: Path, spelling: dict[str, str]) -> dict[str, dict[str, int]]:
    names = sorted(spelling.values())
    css = (root / "mockups" / "tokens.css").read_text(encoding="utf-8")
    doc = (root / "docs" / "DESIGN-TOKENS.md").read_text(encoding="utf-8")
    gen = json.loads((root / "spec" / "tokens.json").read_text(encoding="utf-8"))
    shared = gen.get("shared", {})
    from_json = {n: shared[n[2:]] for n in names
                 if isinstance(shared.get(n[2:]), int)}
    return {
        "mockups/tokens.css": _unspell(_css_tokens(css, names), spelling),
        "spec/tokens.json": _unspell(from_json, spelling),
        "docs/DESIGN-TOKENS.md": _unspell(_md_table(doc, names), spelling),
    }


def read_pagedesigner(root: Path, spelling: dict[str, str]) -> dict[str, dict[str, int]]:
    names = sorted(spelling.values())
    doc = (root / "docs" / "DESIGN-TOKENS.md").read_text(encoding="utf-8")
    gen = json.loads((root / "spec" / "tokens.json").read_text(encoding="utf-8"))
    metrics = gen.get("metrics", {})
    from_json = {n: metrics[n]["px"] for n in names
                 if isinstance(metrics.get(n, {}).get("px"), int)}
    flat = (root / "app" / "src" / "app" / "Flat.h").read_text(encoding="utf-8")
    cpp: dict[str, int] = {}
    for row, ident in (("radius-flush", "RadiusFlush"),
                       ("radius-control", "RadiusCard"),
                       ("radius-pill", "RadiusPill")):
        m = re.search(rf"^constexpr int {ident} = (\d+);", flat, re.M)
        if m:
            cpp[row] = int(m.group(1))
    return {
        "docs/DESIGN-TOKENS.md": _unspell(_md_table(doc, names), spelling),
        "spec/tokens.json": _unspell(from_json, spelling),
        "app/src/app/Flat.h": cpp,
    }


READERS = {
    HERE: read_suite,
    "graphicartist": read_graphicartist,
    "pagedesigner": read_pagedesigner,
}


# --- the checks ---------------------------------------------------------------


def derived_faults(table: dict) -> list[str]:
    """The one row the table computes rather than states."""
    px = want(table)
    room, inset, thumb = (px["scrollbar-room"], px["scrollbar-inset"],
                          px["scrollbar-thumb"])
    if room - 2 * inset != thumb:
        return [f"{TABLE}: scrollbar-thumb is {thumb} but scrollbar-room {room} "
                f"less twice scrollbar-inset {inset} is {room - 2 * inset}"]
    return []


def build_faults(build: str, root: Path, table: dict) -> list[str]:
    """Every statement of a shared metric in one checkout, against the table."""
    spelling = table["spellings"][build]
    px = want(table)
    faults = []
    for where, found in READERS[build](root, spelling).items():
        for row, got in sorted(found.items()):
            if got != px[row]:
                faults.append(f"{build}: {where} states {spelling.get(row, row)} "
                              f"= {got}, and {TABLE} says {row} is {px[row]}")
        missing = [r for r in spelling if r not in found and r != "scrollbar-thumb"]
        # A statement that names none of the rows has moved or been renamed, and
        # a check that reads nothing is the failure mode this guard is about.
        if not found and spelling:
            faults.append(f"{build}: {where} states none of the shared metrics -- "
                          f"it has moved, or the format this reads has changed")
        elif missing and where.endswith(("tokens.css", "DESIGN-TOKENS.md")):
            faults.append(f"{build}: {where} does not state "
                          f"{', '.join(spelling[r] for r in sorted(missing))}")
    return faults


def local_faults(root: Path = ROOT) -> list[str]:
    """This repository against its own copy of the table. No siblings needed.

    `tools/check-flat.py` calls this, so the suite's own guard carries it.
    """
    table = load_table(root)
    return derived_faults(table) + build_faults(HERE, root, table)


def peer_faults(build: str, root: Path, mine: dict, mine_bytes: bytes) -> list[str]:
    """A sibling checkout: the same table, and its own numbers against it."""
    theirs = root / TABLE
    if not theirs.is_file():
        return [f"{build}: {root} has no {TABLE} -- the shared table has to be "
                f"committed to all three, byte for byte"]
    if theirs.read_bytes() != mine_bytes:
        return [f"{build}: its {TABLE} is not the same bytes as ours. One table, "
                f"three copies: whoever changed it changed one copy. "
                f"diff {ROOT / TABLE} {theirs}"]
    return build_faults(build, root, mine)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ga", metavar="DIR", help="a graphicartist checkout")
    ap.add_argument("--pd", metavar="DIR", help="a pagedesigner checkout")
    ap.add_argument("--table", action="store_true",
                    help="print the table these are held to and stop")
    args = ap.parse_args()

    table = load_table(ROOT)
    px = want(table)

    if args.table:
        print(f"{TABLE}, the one table all three are held to:\n")
        cols = ["row", "px", HERE, "graphicartist", "pagedesigner"]
        rows = [[row, str(n)] + [table["spellings"][b].get(row, "--")
                                 for b in cols[2:]]
                for row, n in px.items()]
        wide = [max(len(r[i]) for r in [cols] + rows) for i in range(len(cols))]
        for r in [cols] + rows:
            print("  " + "  ".join(c.ljust(w) for c, w in zip(r, wide)).rstrip())
        return 0

    mine_bytes = (ROOT / TABLE).read_bytes()
    faults = local_faults(ROOT)
    skipped = []

    for build, given in (("graphicartist", args.ga), ("pagedesigner", args.pd)):
        if not given:
            skipped.append(build)
            continue
        root = Path(given).resolve()
        if not root.is_dir():
            faults.append(f"{build}: {root} is not a directory")
            continue
        faults += peer_faults(build, root, table, mine_bytes)

    if faults:
        print(f"{len(faults)} fault(s):", file=sys.stderr)
        for f in faults:
            print(f"  {f}", file=sys.stderr)
        print(f"\nOne radius vocabulary across the three builds (JAN-871). The values"
              f"\nare in {TABLE}, which is the same bytes in all three"
              f"\nrepositories; --table prints it with each build's own spelling.",
              file=sys.stderr)
        return 1

    checked = [HERE] + [b for b in ("graphicartist", "pagedesigner")
                        if b not in skipped]
    print(f"metrics: OK -- {len(checked)} of 3 build(s) share one radius "
          f"vocabulary ({', '.join(checked)})")
    if skipped:
        # Named, and not counted as a pass. Three passes in three places is the
        # state this check exists because of.
        flag = {"graphicartist": "--ga", "pagedesigner": "--pd"}
        it = "it" if len(skipped) == 1 else "them"
        print(f"metrics: SKIPPED {', '.join(skipped)} -- no checkout given, so "
              f"this run says nothing about {it}. Pass "
              f"{' '.join(flag[b] + ' DIR' for b in skipped)} to include {it}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
