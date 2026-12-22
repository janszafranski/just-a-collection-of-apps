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
  * a block that hides the other build's menu entry names *its own* restore
    command and does not call `--uninstall` the reversal. `--uninstall` removes
    only the files the rebuild installed, so after it the hidden entry is still
    hidden and the menu has neither app in it -- the Python build installed,
    runnable and invisible. The two sentences were correct separately and wrong
    together;
  * every `./install.sh` command the block prints is one that app declares, or
    one every installer here has. This is the same fault as the build recipe's,
    one paragraph further down: the undo sentence said `./install.sh --restore`
    literally, which is PAGEdesigner's flag and correct while PAGEdesigner was
    the only app on that branch. GRAPHICartist's installer takes
    `--restore-draw` and has no `--restore`, so the day it took its menu name
    over the page would have printed, under a `git clone` of *its* repository,
    the one command in the paragraph that errors -- read by the one reader who
    had decided he wanted his old menu entry back (JAN-523);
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

#: Required on top of REQUIRED when `replaces` is True, and meaningless when it
#: is False: only a block that says it hid the other build's menu entry has an
#: undo for that to name. Kept separate from REQUIRED so a `replaces=False`
#: dict is not made to carry a command its page never prints.
REQUIRED_WHEN_REPLACES = ("restore",)

#: What the installer's default label ends with, per repository, when no
#: `install` override is given. Read off each installer's own LABEL= lines.
#: A `--replace`-style flag is what drops the suffix. Matched by prefix, which
#: is why `--replace-draw` needs no entry of its own.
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
        if n.get("replaces"):
            missing += [r for r in REQUIRED_WHEN_REPLACES if r not in n]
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

        # A command is only *the other app's* when it is not also the start of
        # this app's own: `./install.sh --restore` is a substring of
        # `./install.sh --restore-draw`, so a plain `in` test reports every
        # GRAPHICartist block as carrying PAGEdesigner's undo command. The
        # boundary is "not followed by another flag character".
        def present_as_command(value: str) -> bool:
            return re.search(re.escape(html.escape(value)) + r"(?![\w-])", block) is not None

        # `linux_only=False` is a claim that a Windows build exists, so the
        # block must link it and carry the SmartScreen warning (JAN-977).
        if not n["linux_only"]:
            w = n.get("windows") or {}
            if not w.get("url") or not present(w["url"]):
                faults.append(f"{key}: linux_only is False but the block links no Windows installer")
            if "Run anyway" not in block:
                faults.append(f"{key}: Windows download without the SmartScreen warning")
            if n["repo"] + "/releases/" not in w.get("url", ""):
                faults.append(f"{key}: Windows installer is not from {n['repo']}'s own Releases")

        # Its own facts must be in it.
        for label, value in (("dir", n["dir"]), ("binary", n["binary"]),
                             ("ancestor", n["ancestor"])):
            if not present(value):
                faults.append(f"{key}: block never mentions its {label} ({value!r})")

        # No other rebuild's facts may be. `install` and `restore` are in this
        # loop because leaking one of them is the fault with teeth: the block
        # is a recipe that clones *this* repository, so the other app's flag
        # does not merely read oddly, it does not exist in the checkout the
        # reader has in front of him. That is how `./install.sh --restore` came
        # to be published under a `git clone .../graphicartist` for the one
        # reader who wanted his old menu entry back (JAN-523).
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
            for label in ("install", "restore"):
                value = o.get(label)
                if value and value != n.get(label) and present_as_command(value):
                    faults.append(
                        f"{key}: block carries {other['key']}'s {label} command "
                        f"({value!r}), which does not exist in {n['dir']}")

        # Its own build commands, in order, must be the ones printed.
        for line in n["build"]:
            if not present(line):
                faults.append(f"{key}: build line not in the printed recipe: {line!r}")

        # The printed installer command has to be the one that produces the
        # label the prose quotes.
        install = n.get("install", "./install.sh")
        if not present(install):
            faults.append(f"{key}: installer command {install!r} is not printed")

        # And the general form of the leak above, which is the one with teeth,
        # because it does not depend on the other app declaring the flag that
        # leaked. The fault shape is a flag written into `_native_block`'s prose
        # rather than read off the dict: for as long as PAGEdesigner was the
        # only app on the replaces=True branch, `./install.sh --restore` was
        # correct there and a literal, so the branch was right for its one
        # caller and wrong for every later one -- the same mistake, in the undo
        # sentence, that the `native` dict exists to have stopped making in the
        # build recipe. Every install.sh command the block prints must therefore
        # be one this app declares, or one every installer in the collection
        # has (`--uninstall`, `--check`).
        allowed = {install, "./install.sh", "./install.sh --uninstall",
                   "./install.sh --check"}
        if n.get("restore"):
            allowed.add(n["restore"])
            allowed.add("./install.sh " + n["restore"].rsplit(" ", 1)[-1])
        printed = set(re.findall(r"\./install\.sh(?:\s+--[\w-]+)?", html.unescape(block)))
        for command in sorted(printed - allowed):
            faults.append(
                f"{key}: block prints {command!r}, which is not a command this app "
                f"declares -- its installer is {n['dir']}/install.sh")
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
        # installed, still runnable, simply invisible. The restore flag is the
        # undo of hiding. Checked on the rendered block rather than on
        # `replaces`, because the fault is the pairing of those two sentences,
        # and the pairing is what a future edit would reunite.
        #
        # `restore` and not the literal string `--restore`: that literal was
        # what this check looked for, and it is PAGEdesigner's flag. It passed
        # on a GRAPHICartist block naming it, which is the fault rather than
        # the evidence -- the printed recipe clones graphicartist, whose
        # installer takes `--restore-draw` and has no `--restore` at all. The
        # question this check is for is whether the page says how to undo it,
        # and only the app's own command answers that.
        if "hides that build&#x27;s entry" in block or "hides that build's entry" in block:
            if "--uninstall</code> reverses it" in block:
                faults.append(
                    f"{key}: block says it hides the other build's entry, then calls "
                    f"--uninstall the reversal; --uninstall does not unhide")
            restore = n.get("restore")
            if not restore:
                faults.append(
                    f"{key}: block hides the other build's entry and the native dict "
                    f"has no 'restore', so the page cannot say how to undo it")
            elif not present(restore):
                faults.append(
                    f"{key}: block hides the other build's entry without naming "
                    f"{restore!r}, so the page never says how to undo it")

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
