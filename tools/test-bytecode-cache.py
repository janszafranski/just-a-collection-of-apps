#!/usr/bin/env python3
"""Break the bytecode-cache protection on purpose and check the gate notices.

    python3 tools/test-bytecode-cache.py        # ~1s, non-zero if it does not

A test of tools/check-all.py rather than a guard, so it is deliberately not
named `check-*.py` -- that glob is what check-all.py runs, and a test that
mutates the working tree must not be in it.

What it is about
----------------
tools/check-all.py's "A stale bytecode cache can make every one of them lie".
Most guards `exec_module` a source file; CPython's default cache is keyed on
`(mtime, size)` alone; so a size-neutral edit reverted inside one second leaves
a `.pyc` that makes the next import run code that is in no commit and in no
working file. On JAN-959 that cost four runs, and it produced both a guard
accusing a correct tree and a guard passing a broken one.

check-all.py answers it in two places and this file breaks both:

  * `PYTHONDONTWRITEBYTECODE=1` in each guard's environment, so a run creates
    no cache. Checked by running one guard and looking for a `.pyc`.
  * `clear_bytecode_caches()` before the first guard, so a run reads no cache
    an earlier *direct* `python3 tools/check-...` left. Checked by poisoning
    `tools/__pycache__` on purpose and asserting the gate still goes red.

Why the second case needs a poisoned cache and not merely a mutation: with the
flag set and the sweep working there is nothing to be stale, so a mutation on
its own proves nothing about either mechanism -- it would pass with both of them
deleted. The case has to begin from the state a direct run leaves behind, which
is why case 2 writes the cache with a plain `python3` first.

The mutation
------------
`{e(n['ancestor'])}` -> `a predecessor name` in tools/build-site.py. Eighteen
characters for eighteen, so the file's size does not change, and the mtime is
put back with os.utime -- the two halves of the cache key, both held. The effect
is that `_native_block` stops naming the ancestor, which is one of the three
facts check-native-blocks.py requires every native block to carry, so that guard
is the one that must go red. check-native-blocks.py is used because it is the
cheapest guard that imports build-site.py: 0.05s, so the whole of this file is
about a second.

The mutation is undone in a `finally`, and the test refuses to start if
tools/build-site.py is already dirty -- the undo is a write-back of the bytes
read at the start, and it would otherwise eat work.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
GENERATOR = ROOT / "tools" / "build-site.py"
GUARD = "native-blocks"

#: Eighteen characters for eighteen, so the file's size is unchanged. See this
#: file's docstring for why it is this expression and not another.
OLD = "{e(n['ancestor'])}"
NEW = "a predecessor name"

#: Files that must export PYTHONDONTWRITEBYTECODE themselves, because they run
#: guards or mutate sources without going through check-all.py's `run_one`.
#: Checked as text: the line is one somebody tidying imports would not think
#: twice about deleting, and nothing else would notice.
EXPORTERS = (
    "tools/hooks/pre-push",
    "tools/test-check-site-fresh.sh",
    "tools/test-check-webmanual-fresh.sh",
)

PASS = 0
FAIL = 0


def ok(what: str) -> None:
    global PASS
    PASS += 1
    print(f"  ok    {what}")


def bad(what: str, detail: str) -> None:
    global FAIL
    FAIL += 1
    print(f"  FAIL  {what}")
    print(f"        {detail}")


def caches() -> list[str]:
    """Every compiled module in the checkout, as repo-relative paths.

    The `.pyc` files and not the `__pycache__` directories: an empty
    `tools/__pycache__` is a legitimate thing to find after a run, because
    check-banners.py keeps a scratch PNG in there and makes the directory
    itself. A full `--push` run leaves exactly that -- the directory, nothing
    in it -- and asserting on the directory would have called that a fault.
    """
    return sorted(str(p.relative_to(ROOT)) for p in ROOT.rglob("*.pyc")
                  if ".git" not in p.parts and "node_modules" not in p.parts)


def run_gate() -> tuple[int, str]:
    done = subprocess.run([sys.executable, "tools/check-all.py",
                           "--only", GUARD, "--verbose"],
                          cwd=ROOT, capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr


def run_guard_directly() -> tuple[int, str]:
    """A bare `python3 tools/check-native-blocks.py`, which writes a cache.

    Deliberately without check-all.py's environment: this is the edit-loop
    invocation the fault was found in, and case 2 needs the cache it leaves.
    """
    env = dict(os.environ)
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    done = subprocess.run([sys.executable, f"tools/check-{GUARD}.py"],
                          cwd=ROOT, env=env, capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr


def main() -> int:
    dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain",
                            "--", "tools/build-site.py"],
                           capture_output=True, text=True).stdout.strip()
    if dirty:
        print("test-bytecode-cache: refusing to run.", file=sys.stderr)
        print("  This test rewrites tools/build-site.py and puts the original "
              "bytes back, so it must be clean first.", file=sys.stderr)
        print(f"  {dirty}", file=sys.stderr)
        return 2

    original = GENERATOR.read_bytes()
    if OLD.encode() not in original:
        print(f"test-bytecode-cache: {OLD} is no longer in "
              f"tools/build-site.py, so this test's mutation would do nothing. "
              f"Pick another size-neutral edit that stops _native_block naming "
              f"one of the facts check-native-blocks.py requires, and say so "
              f"in the docstring.", file=sys.stderr)
        return 2
    assert len(OLD) == len(NEW), "the mutation must not change the file's size"

    keep = (GENERATOR.stat().st_atime_ns, GENERATOR.stat().st_mtime_ns)

    def mutate(to: bytes) -> None:
        GENERATOR.write_bytes(to)
        os.utime(GENERATOR, ns=keep)     # the other half of the cache key

    print("test-bytecode-cache: 4 case(s)")
    try:
        # 1. The sweep must not invent a fault. A gate that went red on a clean
        #    tree would be worse than the cache.
        rc, out = run_gate()
        if rc == 0:
            ok("a pristine tree through check-all.py is still green")
        else:
            bad("a pristine tree through check-all.py is still green",
                f"exit {rc}: {out.strip().splitlines()[-1] if out.strip() else '(said nothing)'}")

        # 2. The case from JAN-959: a cache written by a direct run, then a
        #    size-neutral mutation inside the same second. The direct run is
        #    expected to be fooled -- that is the fault, and nothing in this
        #    repository can stop it -- and the gate is expected not to be.
        mutate(original)                       # pristine, and give it a cache
        run_guard_directly()
        if not caches():
            # A precondition and not a case: with no cache to poison there is
            # nothing for case 2 to be about, and reporting it as a pass would
            # be the quietest possible way for this file to stop testing
            # anything. The two causes are a PYTHONDONTWRITEBYTECODE inherited
            # from whoever ran this -- run_guard_directly() drops it, so that
            # would mean a -B or a PYTHONPYCACHEPREFIX -- and the guard no
            # longer importing build-site.py.
            print("test-bytecode-cache: a direct `python3 "
                  f"tools/check-{GUARD}.py` left no .pyc, so there is no cache "
                  f"for case 2 to poison and this test cannot answer its own "
                  f"question.", file=sys.stderr)
            return 2
        mutate(original.replace(OLD.encode(), NEW.encode()))

        direct_rc, _ = run_guard_directly()
        gate_rc, gate_out = run_gate()
        if gate_rc != 0:
            ok(f"check-all.py sees through a poisoned cache "
               f"(direct run said {direct_rc}, gate said {gate_rc})")
        else:
            bad("check-all.py sees through a poisoned cache",
                "the gate passed a tree whose _native_block cannot name its "
                "ancestor -- clear_bytecode_caches() is not running before the "
                "guards, or not reaching tools/__pycache__")

        # 3. And having run, it must have left nothing behind for the next run
        #    to be fooled by.
        left = caches()
        if not left:
            ok("a check-all.py run leaves no compiled module in the checkout")
        else:
            bad("a check-all.py run leaves no compiled module in the checkout",
                f"found: {', '.join(left)} -- PYTHONDONTWRITEBYTECODE is not "
                f"reaching the guards")
    finally:
        GENERATOR.write_bytes(original)
        os.utime(GENERATOR, ns=keep)

    # 4. The callers that do not come through run_one.
    missing = [f for f in EXPORTERS
               if "PYTHONDONTWRITEBYTECODE" not in (ROOT / f).read_text()]
    if not missing:
        ok(f"{len(EXPORTERS)} caller(s) outside run_one still export the flag")
    else:
        bad(f"{len(EXPORTERS)} caller(s) outside run_one still export the flag",
            f"no PYTHONDONTWRITEBYTECODE in: {', '.join(missing)}")

    print(f"\ntest-bytecode-cache: {PASS} ok, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
