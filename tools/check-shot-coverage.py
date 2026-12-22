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

And does the shot SURVIVE the next build?
-----------------------------------------
Having a shooter is not the same as that shooter's output reaching the page,
and JAN-967 is the case where it did not. `build-site.py`'s `main()` copies
`apps/webcreator/assets/screenshot.png` over `docs/assets/screenshot.png` on
every run, unconditionally; `shoot-site.sh` wrote its `screenshot.png` into
`docs/assets/`. So a re-shoot lasted until the next build of the site for any
unrelated reason and was then silently replaced by the app's copy. Nothing
errored and nothing went red -- the two files were identical to the byte
(`f796c17c...`) when the card was raised, so it had never once bitten, and the
first person it bit would have had no way to tell what had eaten their work.

This guard did not catch that, and the card said so in as many words: it checked
that a cap had *a* shooter, not that the shooter's output survived. It does now,
as two rules about build-site.py's `shutil.copy2` calls, which are the only
thing in this repository that writes one cap over another:

  * **not clobbered** -- the path a shooter writes is never the DESTINATION of a
    copy. Be the head of the chain or be overwritten; there is no third state.
  * **reaches the page** -- a shooter writing somewhere other than `docs/assets/`
    is only useful if build-site.py then copies it there, so that copy must
    exist. This is the mirror fault and exactly as quiet: delete the propagating
    copy and a re-shoot updates the app's README and never the site.

Together they say the shooter writes the head of the copy chain and the chain
reaches the page. That is a statement about paths, so it is answered by reading
build-site.py's AST -- no shooting, no Qt, and true on a machine with no
compositor. A shoot-then-build-then-compare would be the literal reading of
"does it survive", and it cannot run here: three of the four shots need a live
Hyprland session, an installed build and Jan's own scheme (see
`shoot-site.sh`'s header), so it would be a guard that only ever ran on one
desk. The rule is what regresses; the bytes are downstream of it.

Where a shooter writes is read from the shooter, not kept here -- `OUT_DIR="`
for its default and a row's own `dir:<path>` where it has one, which is the
same discipline as the cap list: a second copy of the fact is the fault being
guarded against.

    python3 tools/check-shot-coverage.py
    python3 tools/check-shot-coverage.py --list   # the mapping, and say nothing else

No network, no Qt, no repository but this one, and nothing is shot: it imports
build-site.py for its tables and reads four files as text (JAN-959, JAN-967).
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

#: Where the site serves its caps from, relative to the repository root. Both
#: rules below are stated against this one directory.
PUBLISHED_DIR = "docs/assets"

#: A shooter's default output directory, as the script's own `OUT_DIR="` line.
#: All three write `"$here/<path>"`, `$here` being the repository root.
OUT_DIR_DEFAULT = re.compile(r'^OUT_DIR="\$here/([^"]+)"', re.M)

#: A row naming its own destination instead of taking `OUT_DIR`. Only
#: `shoot-site.sh`'s `screenshot.png` has one today; the token is read for every
#: row of every shooter so the next one costs no change here (JAN-967).
ROW_DIR = re.compile(r'(?:^|\s)dir:(\S+)')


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


def shooter_caps() -> tuple[dict[str, list[tuple[str, str]]], list[str]]:
    """Every cap something here can retake, cap -> [(shooter, path it writes)].

    The path is repository-relative and names the file rather than its
    directory, so it can be compared straight against a copy destination.

    Second return is the shooters this guard could not read, as finished
    sentences. That is this guard breaking rather than the site being wrong,
    and the distinction is the whole reason they are reported separately: an
    emptied table would otherwise read as "nothing to check".
    """
    caps: dict[str, list[tuple[str, str]]] = {}
    unreadable: list[str] = []

    for name in SHELL_SHOOTERS:
        text = (TOOLS / name).read_text(encoding="utf-8")

        block = SHOTS_BLOCK.search(text)
        rows = [] if block is None else [
            line for line in block.group(1).splitlines() if line.split()]
        if not rows:
            unreadable.append(f"{name}: no SHOTS rows parsed -- the table moved, "
                              f"and this guard cannot see what it shoots")
            continue

        # Where the rows without a `dir:` of their own land. A shooter with no
        # `OUT_DIR="$here/..."` is one this guard does not understand, which is
        # worth saying: assuming docs/assets/ here would check the wrong path
        # and pass.
        out_dir = OUT_DIR_DEFAULT.search(text)
        if out_dir is None:
            unreadable.append(f"{name}: no OUT_DIR default parsed -- this guard "
                              f"cannot tell where its shots are written")
            continue
        default_dir = out_dir.group(1).rstrip("/")

        for line in rows:
            cap = line.split()[0]
            own = ROW_DIR.search(line)
            where = own.group(1).rstrip("/") if own else default_dir
            caps.setdefault(cap, []).append((name, f"{where}/{cap}"))

    # build-site.py's own `grab_chooser()`, which saves under DOCS / "assets".
    for cap in SELF_SHOT_CAP.findall(build_site_source()):
        caps.setdefault(cap, []).append(("build-site.py", f"{PUBLISHED_DIR}/{cap}"))

    return caps, unreadable


def _literal_path(node: ast.AST) -> str | None:
    """`ROOT / "apps" / "x" / "y.png"` as "apps/x/y.png", or None.

    None for anything whose spelling this cannot settle statically -- a bare
    name like `favicon_src`, or an f-string hole like `f"banner-{key}.png"`.
    Those are reported by `--list` rather than guessed at: a hole cannot
    collide with a cap's literal filename, so skipping one is safe, and saying
    so is how the day it stops being safe gets noticed.
    """
    parts: list[str] = []
    while isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        if not isinstance(node.right, ast.Constant) or not isinstance(node.right.value, str):
            return None
        parts.append(node.right.value)
        node = node.left
    if not isinstance(node, ast.Name):
        return None
    base = {"ROOT": "", "DOCS": "docs"}.get(node.id)
    if base is None:
        return None
    parts.reverse()
    return "/".join(([base] if base else []) + parts)


def build_site_copies() -> tuple[list[tuple[str, str]], list[str]]:
    """Every `shutil.copy2(src, dst)` build-site.py makes, repo-relative.

    Second return is the calls whose DESTINATION would not resolve, for
    `--list`. These are the only writes in this repository that can put one
    file's bytes over another's, which is what makes them the whole of the
    survival rule.

    It is the destination that has to resolve and not the source, because a
    copy with an unreadable source still lands on a readable path: `copy2(
    favicon_src, DOCS / "assets" / "icon.png")` would clobber a cap shot to
    `icon.png` just as thoroughly for the source being a bare name. Such a
    source is carried through as its own source text, which matches no
    repository path, so a cap depending on that copy to reach the page reads
    as a fault rather than as a pass -- the safe way round for a guard that
    cannot see.
    """
    tree = ast.parse(build_site_source())
    pairs: list[tuple[str, str]] = []
    unresolved: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or len(node.args) < 2:
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr == "copy2"):
            continue
        dst = _literal_path(node.args[1])
        if dst is None:
            unresolved.append(f"build-site.py:{node.lineno}: copy2 "
                              f"{ast.unparse(node.args[0])} -> "
                              f"{ast.unparse(node.args[1])}")
            continue
        pairs.append((_literal_path(node.args[0]) or ast.unparse(node.args[0]), dst))
    return pairs, unresolved


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--list", action="store_true",
                    help="print the cap -> shooter mapping and exit 0")
    args = ap.parse_args(argv)

    caps = site_caps()
    shooters, unreadable = shooter_caps()
    copies, unresolved = build_site_copies()
    copied_over = {dst: src for src, dst in copies}

    def shooter_names(cap: str) -> list[str]:
        return [name for name, _path in shooters.get(cap, [])]

    if args.list:
        print(f"{'CAP':<28} {'SHOOTER':<24} {'WRITTEN TO':<32} USED BY")
        for cap in sorted(set(caps) | set(shooters)):
            who = ", ".join(shooter_names(cap)) or "-- none --"
            written = ", ".join(sorted({p for _n, p in shooters.get(cap, [])})) \
                or "-- nowhere --"
            where = ", ".join(caps.get(cap, [])) or "-- no page --"
            print(f"{cap:<28} {who:<24} {written:<32} {where}")
        print()
        print("build-site.py copies:")
        for src, dst in copies:
            print(f"  {src} -> {dst}")
        for line in unresolved:
            print(f"  {line}  (paths not statically resolvable, not checked)")
        return 0

    faults: list[str] = []

    # The guards against this file silently passing because what it reads
    # moved. Without them an emptied table reads as "nothing to check".
    faults.extend(unreadable)
    if not caps:
        faults.append("build-site.py: no caps found in APPS_META/HUB_META -- the "
                      "tables moved, and this guard is reading nothing")
    if not copies:
        faults.append("build-site.py: no resolvable shutil.copy2 calls -- it copies "
                      "the WEBcreator cap and the favicon, so this guard is reading "
                      "nothing and the survival rules below check against an empty set")

    for cap, where in sorted(caps.items()):
        if cap not in shooters:
            faults.append(f"{cap}: published on {', '.join(where)} and no shooter "
                          f"takes it -- it can only be replaced by hand")

    for cap, who in sorted(shooters.items()):
        if cap not in caps:
            faults.append(f"{cap}: {', '.join(shooter_names(cap))} shoots it and no "
                          f"page uses it -- either the row is stale or a page lost "
                          f"its <img>")

    # Does the shot survive the next build? (JAN-967, and see the header.)
    for cap, written in sorted(shooters.items()):
        if cap not in caps:
            continue  # already faulted above; its destination means nothing
        for name, path in written:
            # Not clobbered: be the head of the copy chain, or be overwritten.
            if path in copied_over:
                faults.append(
                    f"{cap}: {name} writes {path} and build-site.py copies "
                    f"{copied_over[path]} over it -- a re-shoot is reverted by the "
                    f"next build of the site, with no error and nothing red. Shoot "
                    f"the source of that copy instead, or stop making it")
            # Reaches the page: a shot outside docs/assets/ is only published if
            # build-site.py carries it there.
            published = f"{PUBLISHED_DIR}/{cap}"
            if path != published and copied_over.get(published) != path:
                faults.append(
                    f"{cap}: {name} writes {path}, the site serves {published}, and "
                    f"build-site.py does not copy the one to the other -- a re-shoot "
                    f"never reaches the page")

    if faults:
        print(f"{len(faults)} fault(s) in site shot coverage:", file=sys.stderr)
        for f in faults:
            print(f"  {f}", file=sys.stderr)
        return 1

    pages = len({w for where in caps.values() for w in where})
    print(f"shot-coverage: OK -- {len(caps)} published cap(s) across {pages} page(s), "
          f"every one re-shootable by "
          f"{len({n for written in shooters.values() for n, _p in written})} shooter(s), "
          f"no shooter row naming a cap the site has dropped, and every shot the head "
          f"of build-site.py's copy chain rather than a destination in it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
