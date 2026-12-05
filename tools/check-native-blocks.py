#!/usr/bin/env python3
"""Check each rebuilt app's "native rebuild" block describes *that* app.

Two apps here have been rebuilt as native Qt/C++ programs in their own
repositories -- GRAPHICartist and PAGEdesigner -- and `_native_block()` in
tools/build-site.py publishes a clone-and-build recipe for each.

The reason this check exists is the shape that function had when PAGEdesigner
became the second caller. It read its `native` dict for the repo, the label and
the dependency line, which made it look like a template, and then hardcoded
everything else from the first app: `cd graphicartist`, a `node
tools/build-ui-spec.mjs` step, `cmake -S app -B app/build`, the binary at
`app/build/graphicartist`, and "DrawPlus X8". PAGEdesigner has one CMake tree at
its repository root, no node step, a binary at `build/pagedesigner` and
PagePlus X8 as its ancestor. Adding a `native=` dict and stopping there would
have published, under PAGEdesigner's name, a recipe that cannot build it -- and
nothing would have failed, because the page would still render.

So the facts live in the dict and this checks that none of them leak:

  * every `native` dict carries the keys `_native_block` relies on;
  * each rendered block contains its own directory, binary and ancestor;
  * each rendered block contains *no other* rebuild's directory, binary,
    ancestor or build commands;
  * the quoted menu label matches the installer command that is printed. This
    is not pedantry: PAGEdesigner's plain `./install.sh` installs as
    "just a... PAGEdesigner (rebuild)" and only `--replace` gives it the plain
    name, so a block that promises the plain name while printing the bare
    command is a recipe for a different menu entry than the sentence beside it;
  * `linux_only` is present. welcome.html gives every app a Windows Install
    button and both rebuilds are Linux binaries, so a rebuild page that says
    nothing about platform tells a Windows visitor the rebuild is what he is
    running (JAN-318). The key may be False -- that is a claim someone made --
    but it may not be absent, because absent reads as "no such thing";
  * a block that hides the other build's menu entry names `--restore` and does
    not call `--uninstall` the reversal. `--uninstall` removes only the files
    the rebuild installed, so after it the hidden entry is still hidden and the
    menu has neither app in it -- the Python build installed, runnable and
    invisible. The two sentences were correct separately and wrong together;
  * the `<p>` tags balance, since the prose is assembled from two branches.

    python3 tools/check-native-blocks.py

No network and no Qt: it imports build-site.py and calls the one function.
"""

from __future__ import annotations

import html
import importlib.util
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

#: Keys `_native_block` reads. `install` is optional and defaults to
#: "./install.sh"; everything else must be present or the page is a guess.
REQUIRED = ("repo", "dir", "label", "deps", "build", "binary", "ancestor", "replaces",
            "linux_only")

#: What the installer's default label ends with, per repository, when no
#: `install` override is given. Read off each installer's own LABEL= lines.
#: A `--replace`-style flag is what drops the suffix.
PLAIN_NAME_FLAGS = ("--replace",)


def load_build_site():
    path = ROOT / "tools" / "build-site.py"
    spec = importlib.util.spec_from_file_location("build_site_for_check", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main() -> int:
    bs = load_build_site()
    metas = [m for m in bs.APPS_META if m.get("native")]
    faults: list[str] = []

    if not metas:
        print("no app declares a native rebuild", file=sys.stderr)
        return 1

    for meta in metas:
        key, n = meta["key"], meta["native"]
        missing = [r for r in REQUIRED if r not in n]
        for required in missing:
            faults.append(f"{key}: native dict has no {required!r}")
        if missing:
            # Rendering would raise on the first absent key, and the apps after
            # this one still deserve checking, so skip only this app.
            continue

        block = bs._native_block(meta)

        # The block is HTML, and the commands go through html.escape on the way
        # in -- `&&` is `&amp;&amp;` by the time it is on the page -- so every
        # comparison below is against the escaped form of the fact, not the raw
        # one. Comparing raw would report a build line as missing when it is
        # there, correctly escaped.
        def present(value: str) -> bool:
            return html.escape(value) in block

        # Its own facts must be in it.
        for label, value in (("dir", n["dir"]), ("binary", n["binary"]),
                             ("ancestor", n["ancestor"])):
            if not present(value):
                faults.append(f"{key}: block never mentions its {label} ({value!r})")

        # No other rebuild's facts may be.
        for other in metas:
            if other["key"] == key:
                continue
            o = other["native"]
            for label, value in (("dir", o["dir"]), ("binary", o["binary"]),
                                 ("ancestor", o["ancestor"]),
                                 *(("build line", line) for line in o["build"])):
                if present(value):
                    faults.append(
                        f"{key}: block carries {other['key']}'s {label} ({value!r})")

        # Its own build commands, in order, must be the ones printed.
        for line in n["build"]:
            if not present(line):
                faults.append(f"{key}: build line not in the printed recipe: {line!r}")

        # The printed installer command has to be the one that produces the
        # label the prose quotes.
        install = n.get("install", "./install.sh")
        if not present(install):
            faults.append(f"{key}: installer command {install!r} is not printed")
        bare = not any(flag in install for flag in PLAIN_NAME_FLAGS)
        suffixed = n["label"].rstrip().endswith(")")
        if bare and not suffixed:
            faults.append(
                f"{key}: block quotes the plain label {n['label']!r} but prints "
                f"{install!r}, which installs the suffixed one")
        if not bare and suffixed:
            faults.append(
                f"{key}: block prints {install!r} to take the plain name over but "
                f"quotes the suffixed label {n['label']!r}")

        # A block that says it hides the other build's menu entry may not then
        # offer `--uninstall` as the undo. That command removes this build's
        # own files and never touches the other build's .desktop, so following
        # it leaves a menu with neither app in it -- the hidden one still
        # installed, still runnable, simply invisible. `--restore` is the undo
        # of hiding. Checked on the rendered block rather than on `replaces`,
        # because the fault is the pairing of those two sentences, and the
        # pairing is what a future edit would reunite.
        if "hides that build&#x27;s entry" in block or "hides that build's entry" in block:
            if "--uninstall</code> reverses it" in block:
                faults.append(
                    f"{key}: block says it hides the other build's entry, then calls "
                    f"--uninstall the reversal; --uninstall does not unhide")
            if "--restore" not in block:
                faults.append(
                    f"{key}: block hides the other build's entry without naming "
                    f"--restore, so the page never says how to undo it")

        # The prose is assembled from two branches, so the tags can unbalance.
        # `<p\b` and not "<p", because every block also has a <pre> in it.
        opened = len(re.findall(r"<p\b", block))
        closed = block.count("</p>")
        if opened != closed:
            faults.append(f"{key}: {opened} <p> against {closed} </p>")

    if faults:
        print(f"{len(faults)} fault(s):", file=sys.stderr)
        for f in faults:
            print(f"  {f}", file=sys.stderr)
        return 1

    names = ", ".join(m["key"] for m in metas)
    print(f"{len(metas)} native rebuild block(s) ({names}): each describes its own app")
    return 0


if __name__ == "__main__":
    sys.exit(main())
