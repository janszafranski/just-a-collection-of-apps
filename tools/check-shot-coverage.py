#!/usr/bin/env python3
"""Check every app cap the site publishes still has a shooter behind it.

Each of the ten app screenshots on the site can now be re-taken by a command,
but the mapping from cap to command is spread across four files and written
down in none:

    shot-hub.png, shot-paint.png, shot-movie.png,
    screenshot.png                                  tools/shoot-site.sh
    shot-page.png, shot-page-start.png              tools/shoot-pagedesigner.sh
    shot-draw-illustration.png, -canvas.png,
    -stencils.png                                   tools/shoot-graphicartist.sh
    chooser.png                                     tools/build-site.py

Nothing checked that the mapping was complete. Measured on main at 252c8fd:
`APPS_META`/`HUB_META` are read by build-site.py, check-native-blocks.py and
site_features.py, and by nothing that knows which shooter owns which cap. So a
cap added to a page with no shooter behind it, and a shooter row naming a cap
the site has dropped, were both found by a person or not at all -- which is how
the hand-composed November set drifted from its own captions in the first place
(`tools/shoot-site.sh`'s header, on JAN-537: `shot-movie.png` captioned "the
Media bin on the left" over an empty bin).

`tools/check-site-fresh.py` does not answer this. It checks docs/ matches what
build-site.py would emit right now -- not that each emitted `<img>` has a way
to be retaken.

Why the cap list is not kept in this file
----------------------------------------
Because a second copy of it is the fault being guarded against. The caps are
read out of build-site.py's own `APPS_META`/`HUB_META` -- the tables that write
the `<img>` tags -- so a cap added to the site is in scope the moment the table
row lands, rather than when somebody remembers this file exists. That is the
same rule `tools/check-all.py` applies to guards and installers, and it is why
this file needs no entry there: `guards()` globs `check-*.py`, so naming it
this gets it run by every mode and by CI.

The WEBcreator block, which is the awkward part
-----------------------------------------------
`screenshot.png` and `chooser.png` are written into a hand-built block in
`build_webcreator()` rather than through an `APPS_META` `gallery=` entry, so
reading the tables alone misses both and would report them as shooter rows
naming caps no page uses -- backwards, and the two most load-bearing caps on
the site.

They are not hardcoded here either. A hand-composed cap is exactly an
`<img class="shot">` whose `src` is a *literal* filename rather than an
f-string hole, because every table-driven tag interpolates (`assets/{img}`,
`assets/{hub['shot']}`). Matching on that finds the two without naming them,
and finds a third the day someone hand-writes one into another page. The cap is
attributed to the function that writes it, since a hand-built block has no
table row to name a slug with.

What counts as a shooter
------------------------
The three shell shooters each hold their caps in a `SHOTS="..."` block whose
first column is the file written, and build-site.py takes `chooser.png` itself
in `grab_chooser()`. Both are read as text: a `--list` run of each shooter
would be the scripts' own answer, but two of the three resolve a session HOME
and a foreign repository checkout before they parse an argument, and this guard
has to answer on CI where neither exists.

    python3 tools/check-shot-coverage.py
    python3 tools/check-shot-coverage.py --list   # the mapping, and say nothing else

No network, no Qt, no repository but this one, and nothing is shot: it imports
build-site.py for its tables and reads four files as text (JAN-959).
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"

#: The shell shooters, each holding its caps in a `SHOTS="` heredoc whose first
#: whitespace-separated column is the file it writes. The remaining columns
#: differ per shooter -- app/document/options, surface, or a `cli:`/`suite:`
#: recipe -- and none of them is this guard's business.
SHELL_SHOOTERS = ("shoot-site.sh", "shoot-pagedesigner.sh", "shoot-graphicartist.sh")

#: The `SHOTS="` block itself. Anchored both ends so a `SHOTS` mentioned in a
#: shooter's header prose cannot be mistaken for the table.
SHOTS_BLOCK = re.compile(r'^SHOTS="\n(.*?)^"$', re.S | re.M)

#: A cap composed into a page by hand rather than through a table row: an
#: `<img class="shot">` whose src names a file instead of interpolating one.
#: `[^"{}]+` is what excludes the table-driven tags -- every one of those is an
#: f-string hole, so the brace is the discriminator and not a guess.
HAND_BUILT_CAP = re.compile(r'<img class="shot"[^>]*src="assets/([^"{}]+)"')

#: A cap build-site.py photographs itself -- `grab_chooser()`'s one `.save()`.
#: Deliberately narrower than any write under `DOCS / "assets"`: main() also
#: copies `screenshot.png` and the favicon there, and a copy is not a shooter.
SELF_SHOT_CAP = re.compile(r'\.save\(str\(DOCS\s*/\s*"assets"\s*/\s*"([^"]+)"\)\)')


def build_site_source() -> str:
    return (TOOLS / "build-site.py").read_text(encoding="utf-8")


def load_build_site():
    """build-site.py as a module, for its tables.

    It imports PySide6 inside main() and not at module scope, so this costs no
    Qt -- the same reason check-native-blocks.py can do it.
    """
    spec = importlib.util.spec_from_file_location("build_site", TOOLS / "build-site.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["build_site"] = mod
    spec.loader.exec_module(mod)
    return mod


def _enclosing_function(tree: ast.AST, line: int) -> str | None:
    """The innermost `def` containing `line`, by name."""
    best = None
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.lineno <= line <= (node.end_lineno or node.lineno):
            if best is None or node.lineno > best.lineno:
                best = node
    return best.name if best else None


def site_caps() -> dict[str, list[str]]:
    """Every app cap the site puts on a page, cap -> where the page says so.

    Read out of build-site.py's tables rather than by grepping the built HTML,
    so this is right for a page that has not been rebuilt yet.
    """
    mod = load_build_site()
    caps: dict[str, list[str]] = {}

    def use(name: str, where: str) -> None:
        where_list = caps.setdefault(name, [])
        if where not in where_list:
            where_list.append(where)

    for meta in list(mod.APPS_META) + [mod.HUB_META]:
        names = [meta["shot"]] if meta.get("shot") else []
        names += [name for name, _caption in meta.get("gallery", [])]
        for name in names:
            use(name, meta["slug"])

    # The hand-composed blocks, which no table row mentions.
    source = build_site_source()
    tree = ast.parse(source)
    for m in HAND_BUILT_CAP.finditer(source):
        line = source.count("\n", 0, m.start()) + 1
        func = _enclosing_function(tree, line)
        use(m.group(1), f"{func}()" if func else f"build-site.py:{line}")

    return caps


def shooter_caps() -> tuple[dict[str, list[str]], list[str]]:
    """Every cap something here can retake, cap -> the shooters that take it.

    Second return is the shooters that parsed to nothing, which is this guard
    breaking rather than the site being wrong and is worth saying so.
    """
    caps: dict[str, list[str]] = {}
    empty: list[str] = []

    for name in SHELL_SHOOTERS:
        block = SHOTS_BLOCK.search((TOOLS / name).read_text(encoding="utf-8"))
        rows = [] if block is None else [
            line.split()[0] for line in block.group(1).splitlines() if line.split()]
        if not rows:
            empty.append(name)
        for cap in rows:
            caps.setdefault(cap, []).append(name)

    for cap in SELF_SHOT_CAP.findall(build_site_source()):
        caps.setdefault(cap, []).append("build-site.py")

    return caps, empty


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--list", action="store_true",
                    help="print the cap -> shooter mapping and exit 0")
    args = ap.parse_args(argv)

    caps = site_caps()
    shooters, empty = shooter_caps()

    if args.list:
        print(f"{'CAP':<28} {'SHOOTER':<24} USED BY")
        for cap in sorted(set(caps) | set(shooters)):
            who = ", ".join(shooters.get(cap, [])) or "-- none --"
            where = ", ".join(caps.get(cap, [])) or "-- no page --"
            print(f"{cap:<28} {who:<24} {where}")
        return 0

    faults: list[str] = []

    # The two guards against this file silently passing because what it reads
    # moved. Without them an emptied table reads as "nothing to check".
    for name in empty:
        faults.append(f"{name}: no SHOTS rows parsed -- the table moved, and this "
                      f"guard cannot see what it shoots")
    if not caps:
        faults.append("build-site.py: no caps found in APPS_META/HUB_META -- the "
                      "tables moved, and this guard is reading nothing")

    for cap, where in sorted(caps.items()):
        if cap not in shooters:
            faults.append(f"{cap}: published on {', '.join(where)} and no shooter "
                          f"takes it -- it can only be replaced by hand")

    for cap, who in sorted(shooters.items()):
        if cap not in caps:
            faults.append(f"{cap}: {', '.join(who)} shoots it and no page uses it -- "
                          f"either the row is stale or a page lost its <img>")

    if faults:
        print(f"{len(faults)} fault(s) in site shot coverage:", file=sys.stderr)
        for f in faults:
            print(f"  {f}", file=sys.stderr)
        return 1

    pages = len({w for where in caps.values() for w in where})
    print(f"shot-coverage: OK -- {len(caps)} published cap(s) across {pages} page(s), "
          f"every one re-shootable by "
          f"{len({s for who in shooters.values() for s in who})} shooter(s), "
          f"and no shooter row naming a cap the site has dropped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
