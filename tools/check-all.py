#!/usr/bin/env python3
"""Run every guard in tools/ and every app's unit suite and say which ones are
red, then say whether what is installed on this machine is what is in this
checkout.

    tools/check-all.py             # all of them in their default modes, ~96s,
                                   # non-zero if any is red. What a push to
                                   # `main` runs -- see "Which mode a push runs"
    tools/check-all.py --fast      # the cheap ones, ~6s
    tools/check-all.py --push      # what a push to a *branch* runs
    tools/check-all.py --portable  # what CI runs: the ones a foreign machine
                                   # can answer
    tools/check-all.py --list      # what would run, and what each one costs
    tools/check-all.py --only hints --only theme   # substring match, for a loop

Why this file exists
--------------------
Jan asked for two things on JAN-723, and said the second one twice: *"Please
add them to all apps as a matter of urgency, and remember to add them whenever
something new is added to any of the apps."* The first half landed. The second
half is what a guard is *for*, and on 19 December 2026 (JAN-765) the measured
state of this repository was:

  * fourteen `tools/check-*.py` guards, each encoding something Jan asked for
    once and each able to prove its own point -- `check-hints.py` was broken on
    purpose three ways that day and caught all three;
  * `.github/workflows/` holding one file, `windows-build.yml`, which calls no
    guard;
  * `.git/hooks/` holding only the stock `.sample` files, `core.hooksPath`
    unset;
  * no Makefile, no run-checks.sh, and `grep -rn check-hints` finding nothing
    outside the tool itself but comments.

So all fourteen fired only when somebody remembered to type the command, which
is the same failure mode as remembering to add a hint. Contrast GRAPHICartist,
where the same hint work landed as `everyControlInTheWindowHasAHintThatSaysSomething`
inside ctest, and ctest is what the build guardrail runs: that one gates.

**The guards are discovered, not listed.** `tools/check-*.py` is globbed on
every run. That is the whole point of the card and it is not a convenience: a
hand-maintained list is a second place to remember, and this repository has
already shown it will not be remembered. `check-layout-memory.py` landed with
JAN-741 four days after JAN-765 counted thirteen guards, and it arrived in
exactly the same position as the other thirteen, with nothing running it. Under
a glob it was gated the moment it was committed.

What each guard is run as
-------------------------
Its **default mode** -- no arguments. Every one of these files documents the
bare invocation as "non-zero if <the thing Jan asked for> has slipped", and the
extra modes (`--live`, `--gesture`, `--census`, `--write`) are either slower
re-statements of the same question or they mutate the tree. `--write` in
particular would turn a gate into an auto-fixer, which is the opposite of a
gate. So: defaults, and one documented exception below.

Guards run **one at a time**. Not for simplicity -- `subprocess` would fan out
in four lines -- but because this is Jan's own 8-core desktop and the capacity
rule for it is one compile or test run on the machine at a time. Four Qt
processes loading PySide6 against 16 GB shared with Jan's browser is how a
timing becomes an artefact of swap. Sequential also makes the per-guard seconds
below mean something.

Guards run **offscreen**. `QT_QPA_PLATFORM` is set to `offscreen` unless the
caller already set it, so a run neither needs a display nor throws seven app
windows across Jan's screen while he is working. Confirmed on this box: all
fourteen pass headless.

The one exception: check-webmanual-fresh.py
-------------------------------------------
Its default mode asks *"are the committed WEBcreator guides what the generator
produces right now?"*, and since JAN-715 the committed guides are refreshed on
`main` by `--publish` and never on a branch. So on a branch that touched
WEBcreator's content the default mode is red by construction, for something
that is not that branch's fault and that the branch must not fix. A gate that
is red by construction is a gate people pass `--no-verify` to.

The question that *is* answerable about a branch is the one the guard's own
`--branch` mode asks: "did this branch commit a guide it should not have?"
So `--push` substitutes it.

Which mode a push runs, and why `--push` is not the mode for `main`
-------------------------------------------------------------------
`--push` is named for a push to a **branch**, and the sentence this docstring
used to end on -- "the default mode still runs on `main`, where it is the thing
that says the refresh is due" -- was describing something nothing ran. JAN-840
measured what the two gates actually asked of a push to `main`, and the answer
was: `--push` on both sides, so `--branch` on both sides, so on the one commit
that is allowed to touch the guides the guard asked the one question it must
not.

It does not merely pass trivially there. `--branch` is a
`git diff --name-only origin/main...HEAD`, and at pre-push time on a refresh
push `origin/main` is the commit *before* the refresh -- so the range is exactly
the refresh commit, and the guard names its four guides as the JAN-715 fault and
stops the push. Measured at `c94e3d9` with `origin/main` at `c94e3d9^`: *"this
branch changes 4 committed guide(s)"*, exit 1. The only way past would be
`git push --no-verify`, which drops every guard rather than the one that is
asking the wrong question. (`c94e3d9` itself went in from a clone with no
hook installed, so nothing asked -- which is the other half of JAN-840.)

So **the hook** chooses by the push's target ref:

    push to a branch   tools/check-all.py --push
    push to main       tools/check-all.py

`tools/hooks/pre-push` already has the target ref on its stdin. **No third mode
flag is needed**, and that is worth saying because it was the obvious design and
it is wrong: `--push` differs from a plain run by exactly the one `PUSH_ARGS`
substitution, so "default mode for a push to main" is already spelled "no mode
flag". A `--main` that was a synonym for no flags would be a third name for one
thing and a fourth place to keep in step.

**CI does not choose, and that asymmetry is measured.** It runs `--push
--portable` on every event, `push: main` included. JAN-840's option (2) was to
make `push: main` run the default mode there, on the reasoning that CI is the
half that covers a clone nobody installed the hook into. That was tried, through
`workflow_dispatch` on `jan840-gate-mode` (run `50562694987`), and came back:

    webmanual-fresh: 16 problem(s)
      apps/webcreator/manual.html: stale (pictures only -- the prose matches, a
        capture has changed); 3769740 -> 3821744 bytes
      apps/webcreator/quickstart.html: stale (pictures only ...); 513102 -> 517290
    check-all: 12 of 16 guard(s), 11 ok, 1 not ok, 62.8s

*"pictures only -- the prose matches"* is the guard naming the cause itself.
`build-webmanual.py` does not embed committed pictures; it grabs them from live
offscreen windows (`widget.grab()`, its line 114). So its **default mode is
cause 1 in `NOT_PORTABLE`'s commentary below** -- a re-render compared against a
committed artefact, which asks about one machine's rasteriser -- and the default
mode on a runner is a check red by construction, which `--portable` exists to
prevent.

That is not an argument for a `NOT_PORTABLE` line, because the guard is
perfectly portable in its `--branch` mode: that mode is a `git diff` and it runs
in CI today. **Portability is a property of the mode and not of the file**, and
`NOT_PORTABLE` is keyed by filename. One entry does not earn a second mechanism
for that, so the asymmetry lives here, in prose, measured: the rebuild is the
hook's, on the machine that can answer it, and CI asks the branch question
everywhere.

The cost of that is stated plainly rather than papered over: **CI does not cover
the refresh commit.** An ungated clone can still push a stale refresh to `main`
and the workflow will not say so. Nothing in this repository can fix that --
`core.hooksPath` cannot be committed -- which is why "An ungated clone says so"
below is not a nicety.

The cost is one guard getting slower and nothing else: check-webmanual-fresh.py
measured 31.9s rebuilding and comparing, against 1.5s for `--branch`. And one
behaviour change with teeth: **a merge to `main` that changes WEBcreator's guide
source is now red until the refresh commit is in the same push.** That is
deliberate. It is
the behaviour that makes the window JAN-814 found -- main's guides behind main's
source for a day and five source commits -- impossible rather than merely
noticed afterwards. Do the merge, run
`python3 tools/build-webmanual.py --publish`, commit `apps/webcreator/` on its
own as a single-parent commit (JAN-715), and push the two together.

check-site-fresh.py needs none of this, and that was checked rather than
assumed: it has no `--branch` mode, it is not in `PUSH_ARGS`, and so `--push`
has always run it in its default mode. It is `--portable` that keeps it off a
foreign runner, which is a different question with a different answer.

What the fourteen cost, measured 19 December 2026
-------------------------------------------------
One run each, this box, offscreen, sequential, nothing else building:

    check-flat.py              29.7s     check-guide-viewer.py       1.6s
    check-theme.py             21.7s     check-paint-effects.py      0.6s
    check-webmanual-fresh.py   15.8s     check-launcher-columns.py   0.5s
    check-hints.py             12.5s     check-readout.py            0.3s
    check-site-fresh.py        10.5s     check-coffee-link.py        0.1s
    check-banners.py            2.5s     check-layout-memory.py      0.1s
                                         check-right-drag-pan.py     0.1s
                                         check-native-blocks.py      0.1s

    total 96.1s; the five above 10s are 90.2s of it, the other nine are 5.9s.

96 seconds is inside what a push can pay, so `--push` runs all of them and
`--fast` exists for an edit loop rather than for the gate. That is a judgement
about a push, not about a keystroke: the five expensive ones are expensive
because they load Qt and re-render real artefacts, which is exactly the half
that a static read cannot replace. Dropping them from the gate would leave the
gate watching the nine things that were never the problem.

`SLOW` below is therefore a statement of which guards cost over ten seconds,
not a list of guards anyone may skip. A guard this file has never heard of is
never in it -- a new guard runs in every mode, including `--fast`, because the
failure this whole file exists to stop is a guard nobody runs.

Which of them a foreign machine can answer
------------------------------------------
Five cannot, and this was run rather than assumed -- four `ubuntu-latest` runs,
installing every library the guards turned out to need, each one added because a
*named* guard failed without it: Noto for the banner draw, poppler-utils for the
PDF covers, gstreamer and libva for QtMultimedia. Every other guard passes
there. The five that do not are not faults, and `NOT_PORTABLE` below is the
list rather than this paragraph's count:

  * `check-banners.py` re-renders each banner through Pillow/FreeType and
    compares the bytes. Both of the two it re-renders differ there, with
    identical Noto faces installed -- a different FreeType hints the same glyphs
    differently.
  * `check-site-fresh.py` re-renders docs/ and compares about a hundred preview
    JPEGs pixel for pixel. Every one differs.
  * `check-hints.py` drives each app's live widget tree, and MOVIEeditor's holds
    a QMediaPlayer and a QVideoWidget. That run had not returned after 600s,
    against 12.5s here, and the earlier runs without QtMultimedia installed did
    not do better -- they failed earlier, with the app exiting on its own
    dependency message and the guard able to say only "movie: could not be
    measured".
  * `check-canvas-desk.py` builds PAINTcanvas's and MOVIEeditor's real windows
    and reads the desk back under a light palette and then a dark one, so it
    holds that same live widget tree, twice. It gave no verdict after 180s --
    identically in runs 50491882652, 50504483695 and 50518875444, every guards
    run since it landed -- against 23.6s here. It arrived in 5450c60 (JAN-757)
    without a line here, and the twelve red runs that followed are what
    `--portable` is for: 180s against 23.6s is a hang, not a slow box, so the
    answer is this line and not a looser `--timeout`.

The first two are the wall `test-check-site-fresh.sh` already records about
chooser.png: it renders differently offscreen, so checking it "would fail
forever on anything but the machine that committed" it. A guard that compares a
re-render against a committed artefact is asking about this machine's
rasteriser, and only this machine can answer.

A fifth would be here if portability were a property of files rather than of
modes. `check-webmanual-fresh.py` in its **default** mode is the same wall
again: `build-webmanual.py` grabs its pictures from live offscreen windows
rather than embedding committed ones, and on `ubuntu-latest` that mode reported
16 problems, every one of them *"stale (pictures only -- the prose matches, a
capture has changed)"* (run `50562694987`, JAN-840). It is not in `NOT_PORTABLE`
because the mode CI actually runs it in -- `--branch`, a `git diff` -- is
perfectly portable, and it passes there on every pull request. See "Which mode a
push runs" above for what that costs.

Hence two gates rather than one, and `tools/hooks/README.md` for why they are
that way round: the pre-push hook is authoritative because it runs on the
machine that owns the artefacts, and `--portable` is what CI runs so a red X on
a pull request means something. Note what the split is *not* -- the
`NOT_PORTABLE` entries are not excused anywhere. They run in the full run and in
`--push`, which is the gate, and `--portable` names each of them in its output
on the way past.

An ungated clone says so
------------------------
The authoritative gate is per clone and cannot be committed -- `core.hooksPath`
lives in `.git/config` -- so a fresh clone of this repository has no gate at all
until somebody runs `tools/install-hooks.sh`. That is not hypothetical: JAN-840
pushed `c94e3d9`, 8 MB of published artefact, to `main` from a clone made
minutes earlier, and nothing ran. This fleet makes a lot of fresh clones --
nineteen worktrees of this repository were live the day the hook was installed,
and the install covered the clone they shared, not the next one anybody makes.

So every run of this file ends by saying whether the clone it is in has the
hook. It is a **note and not a verdict**: it never touches the exit status, and
it is suppressed when `CI` is set, because a GitHub runner's clone has no hook
and never will. Making it red would be a check that is red by construction,
which is the thing `--portable` exists to avoid and the thing `--no-verify`
gets taught by.

And one question that is not about the checkout at all
------------------------------------------------------
Every guard above asks whether the tree is sound. A run also ends by asking
whether **the machine** holds what the tree says it does -- `install.sh --check`
for each of `apps/*/install.sh`, discovered by the same kind of glob and for the
same reason.

It is here because it was nowhere. `install.sh --check` has been able to answer
"is what is installed what is in this checkout" since it was written, and
`grep -rn 'install.sh --check'` found the installers' own help text and nothing
else: no hook, no workflow, no script. So it fired only when somebody
remembered to type it seven times -- the same failure mode as remembering to
add a hint, which is the whole of this file. What that cost is measured: on
20 December 2026 all seven applications on Jan's machine were installed from
`b4c3c6a`, three commits behind `main`, with every guard above green, and it
was the *third* hand reinstall in a week (JAN-759, JAN-883, JAN-900).

Three properties, all of them deliberate and all of them matching `gate_note`:

  * **a note and never a verdict.** Not installing is a legitimate state --
    most runs of this file are an agent checking a branch with no intention of
    touching Jan's menu -- and a red gate on that is one nobody could clear
    without installing. See `install_drift`.
  * **not under `CI`, not under `--fast`, not under `--only`.** A runner has no
    ~/.local; `--fast` is the edit loop and this costs three times what that
    whole mode does; `--only` named one guard. A plain run, `--push` and
    `--portable` all ask.
  * **quiet when the stamp's commit is the only thing that differs.** Every
    branch is a commit or more ahead of what is installed for most of its life,
    and the first run of this reported all seven applications over a commit
    that touched nothing but `tools/`. When the only finding is the stamp, the
    byte comparison beside it has already said every installed file matches
    this checkout, so nothing a person could see is missing. `behind_only`,
    and it is not applied to a payload that is AHEAD of or DIVERGED from the
    checkout -- those are JAN-368 and are nobody's ordinary state.
  * **concurrently**, which is the one place this file fans out, against the
    "one at a time" rule above. That rule is about Qt processes and PySide6
    against 16 GB; these are shell, `cp` and `sha256sum`. They also spend most
    of their time hashing the same font root, so together they read it once
    into the page cache instead of seven times: 69.2s one at a time, 17.3s
    together, measured on this box.

17.3s rather than the 5 minutes it would have been is itself a change this card
made, in `tools/install-common.sh`: a reference install was copying all 817
licensed typefaces into a throwaway tree that `jaca_check` then skipped.

A stale bytecode cache can make every one of them lie
-----------------------------------------------------
Most of the guards here do not read an app's source, they **run** it:
`importlib.util.spec_from_file_location` then `exec_module`, on
`tools/build-site.py` and on each `apps/*/*.py`. Thirty files in `tools/` do it
between them -- twenty-four in their own process, and six more that write a
child program out and run it under a second `python3`. Every one of those
imports writes a `.pyc` beside the source, and CPython's default cache is
**timestamp-validated**: the key is exactly `(mtime, size)`.

So a source file that changes without its mtime or its size changing keeps the
old cache, and the guard then executes code that is not in the repository. That
is not hypothetical and it is not rare in this fleet, because driving a guard
red is done by mutating a source, importing it and reverting -- the technique
`test-check-site-fresh.sh` is built on and the right one. Measured here on
2026-12-22, Python 3.14.8, on `build-site.py` with one size-neutral edit --
`{e(n['ancestor'])}` for `a predecessor name`, both 18 characters -- and its
mtime put back, so that `_native_block` can no longer name the ancestor
`check-native-blocks.py` requires it to name:

    1. pristine          python3 tools/check-native-blocks.py  -> 0, "each describes its own app"
    2. mutated           python3 tools/check-native-blocks.py  -> 0, "each describes its own app"   ***
       same tree, same second, through this file                -> 1, RED

    pyc flags  : 0   (0 = timestamp-validated, not hash-based)
    pyc records: mtime=1797947341 size=73520
    src actual : mtime=1797947341 size=73520

Line 2 is a guard passing a tree that is broken in exactly the way that guard
exists to catch, because the `.pyc` it imported was compiled from the file as it
was a second earlier. `git status` is clean, `git diff` is empty and `git grep`
finds nothing: there is no artefact of the fault anywhere a person would look
except inside `tools/__pycache__`. It cost four runs on JAN-959 before anyone
saw it, and it fails in both directions -- `check-site-fresh.py` reported RED
against a tree that was provably correct, and `check-shot-coverage.py` reported
OK while running a generator with a cap removed. A false red teaches people
`--no-verify`; a false green is worse, and both were one afternoon's work.

Two things here, and they answer different halves (JAN-966):

  * **nothing this file starts writes a cache.**
    `PYTHONDONTWRITEBYTECODE=1` in each guard's environment, which the
    interpreter obeys and which every grandchild inherits -- and the guards do
    start grandchildren: `check-theme.py`, `check-checked-plate.py` and
    `check-guide-viewer.py` among them write a child program out and run it
    under a second `python3`, and that child is where their import happens. Set
    in the environment rather than as `sys.dont_write_bytecode` here, because
    this file imports nothing it owns; what needs the flag is the thirty
    processes below it.
  * **and nothing it inherits is read.** `clear_bytecode_caches` deletes every
    `__pycache__` in the checkout before the first guard runs. The flag above
    cannot help a cache that was already poisoned by a direct
    `python3 tools/check-site-fresh.py` in somebody's edit loop, and the gate's
    whole value is that its verdict is about the tree it is standing in.
    Measured on this checkout: 48ms on the first call, 18ms once the directory
    tree is in the page cache, against the 193s a `--push` run of all 29 guards
    took on 2026-12-22. `tools/__pycache__` is gitignored, so nothing depends on
    it existing -- `check-banners.py` keeps a scratch PNG in there and makes the
    directory itself, which is why a full run still ends with that directory
    present and empty, and why `test-bytecode-cache.py` asserts on `.pyc` files
    rather than on the directory.

Neither is optional and neither is a note: a guard whose verdict cannot be
trusted is not a guard. What is deliberately *not* done is making the cache
hash-based (`py_compile` with `CHECKED_HASH`): it is the correct fix for a
cache worth keeping, and this one is not worth keeping. None of these guards is
import-bound -- all 29 of them are 193 seconds of Qt and rasterising, and
`check-native-blocks.py`, the lightest of them and so the one in which a cold
import is the largest share of anything, measured 0.05s cold against 0.04s
warm. Ten milliseconds, once, is the whole of what the cache was buying.

What this does not reach is a guard an agent runs **by hand**. The way to run
one in a loop is `tools/check-all.py --only <part-of-its-name> --verbose`, which
comes through here and is what the pre-push hook prints when a guard goes red;
`tools/hooks/pre-push`, `test-check-site-fresh.sh` and
`test-check-webmanual-fresh.sh` export the variable themselves, so the gate and
both mutate-and-revert harnesses are covered. A bare
`python3 tools/check-site-fresh.py` still writes a cache, and the next run
through this file sweeps it.

The four guards-on-the-guard
----------------------------
`test-check-site-fresh.sh` (~9 min) and `test-check-webmanual-fresh.sh` (~1
min) break those two guards on purpose and check they notice. They are tests of
a guard rather than guards, they mutate the working tree and require it clean,
and they take six times what everything here takes together.

`test-pre-push.sh` (~1s) is the third and is about "Which mode a push runs"
rather than about a guard: it feeds `tools/hooks/pre-push` the ref lines git
would, and checks which mode comes out. Eight cases, no guard run -- the hook finds its
runner through `git rev-parse --show-toplevel`, so each case runs the real hook
inside a scratch `git init` whose `tools/check-all.py` records its arguments
instead of doing anything. It exists because the mode is now parsed from input,
and a decision made from parsed input can quietly start coming out the other
way.

`test-bytecode-cache.py` (~1s) is the fourth and is about this file rather than
about a guard: it poisons `tools/__pycache__` the way a direct run does, makes
the size-neutral edit of "A stale bytecode cache can make every one of them
lie", and asserts that the gate goes red where a bare
`python3 tools/check-native-blocks.py` on the same tree in the same second says
OK. Both mechanisms are checked separately, and it was confirmed to fail with
either one deleted: without the sweep the gate passes the broken tree, without
`PYTHONDONTWRITEBYTECODE` the run leaves a `.pyc` behind. It exists because
neither mechanism has any visible effect when it is working -- there is no
output to notice the absence of -- and the fault it prevents is one that
survives `git status`, `git diff` and `git grep`.

None of the four is globbed (`check-*.py` matches neither `test-check-*.sh`,
`test-pre-push.sh` nor `test-bytecode-cache.py`, and `test-install-*.sh` below
matches none of them either) and none is run from a push. Run the one whose
subject you changed.

The install suites are run, and one of them is not
-------------------------------------------------
`tools/test-install-*.sh` is globbed beside `check-*.py` and every match runs
as a guard, under `bash`, in every mode (JAN-912). Until then nothing ran them:
`test-install-guard.sh` held 111 cases -- 25 of them there only to notice
`jaca_init` stop calling `jaca_install_source_scope` -- and the first time this
file ran it, it was already red on `main` over a count of "all seven
applications" that socialscheduler had made eight. Nobody had seen, because
nobody ran it. That is the whole argument of this file again, and the reason
these are discovered by a glob rather than listed.

Measured on this box, 27 December 2026:

    test-install-guard.sh          8.3s   a static read and scratch repos
    test-install-destinations.sh 119.2s   sandboxed real installs; in SLOW
    test-install-drift.sh         68.0s   not run, see NOT_SUITES

`test-install-drift.sh` matches the glob and is the one exclusion, by name, in
`NOT_SUITES`. It is a guard-on-*this*-file in the class of the four above: it
runs `check-all.py` itself, so running it from here would be this file starting
itself, and it rewrites `apps/draw/draw.py` and needs a real `~/.local` to
compare against, neither of which a gate or a runner may assume. A new
`test-install-*.sh` is run the day it lands, as a new guard is.

**The sibling copies are not this checkout's question.** `test-install-guard.sh`
ends by reading `tools/install-source-guard.sh` out of graphicartist's and
pagedesigner's `main`, and a sibling it cannot find is a failure there on
purpose. Asked from here, that makes a branch of this repository red for the
state of another repository's `main`, which the branch neither caused nor can
fix -- red by construction, again -- and on a runner, where there are no
siblings at all, it is red on path alone. So `run_one` gives every guard
`ISG_SIBLINGS=none` unless the caller has exported a value: the suite's own way
of saying "deliberately not checking the siblings here". The fleet question is
JAN-527's. To ask it, export `ISG_SIBLINGS=/path/to/graphicartist:/path/to/pagedesigner`
(or empty, for the suite's own search beside the main checkout, which finds
nothing from a managed Paperclip workspace) and run `--only install-guard`.

The app suites are run too
--------------------------
`apps/*/test_*.py` is globbed after the install suites and every match runs as
a guard, as `python3 apps/<app>/test_<x>.py` from the top of the checkout
(JAN-873). Until then nothing here ran any of them. Measured 20 December 2026:
`main` at `752f4e7` was green in CI and red in its own `apps/paint/test_parity.py`,
on `test_every_case_is_cited_and_every_citation_exists` -- the case that
`check-parity-register.py`'s docstring names as the enforcement of the
register's central rule, "enforced where the cases are". Nothing went there.
`main` carried it for five hours with a green badge, and a second agent hit it
cold and filed JAN-869 for it.

**One guard per suite, not one guard for all of them**, and that is the point
rather than tidiness. The suites are not all cheap and not all portable, so each
needs its own line in `SLOW` and `NOT_PORTABLE`, its own `--timeout`, its own
row in the output and its own `--only`. A single `check-app-suites.py` would
have had to rebuild all four of those inside itself, and on a runner its one
timeout would have covered five minutes of suites against the workflow's 180s.
In those two sets an app suite is keyed by its path from the top -- see
`name_of` -- because four apps each have a `test_howto.py`.

Each suite is its own process, which is also how each of them is written to
be run: every one builds its own `QApplication` at import and ends in
`unittest.main()`, whose exit status is 1 on a failure, so RED, CRASH and
TIMEOUT mean here what they mean for a guard. A skipped case is a pass, as
unittest says it is -- `apps/paint/test_parity.py` skips 19 here for `rawpy`
and `.spp` samples, and those are the suite's own decision about its own
dependencies, not this file's.

Measured on this box, 30 December 2026, one at a time, offscreen, through this
file:

    apps/paint/test_howto.py       100.1s   apps/digitalartist/test_punch.py  8.7s
    apps/draw/test_punch.py         72.0s   apps/pagecreator/test_picture_fit 8.5s
    apps/webcreator/test_howto.py   67.8s   apps/webcreator/test_parity.py    5.8s
    apps/movie/test_howto.py        36.1s   ...and eleven more under 5s each
    apps/paint/test_parity.py       24.7s

    total 344.5s, 19 suites; the five above 10s are in SLOW.

That is the largest single addition the gate has had, and it is paid rather
than trimmed for the reason the guards' 96 seconds was: the expensive suites
are expensive because they drive the real windows, which is the half a static
read cannot replace. `apps/movie/test_howto.py` builds `movie.Main()` and so
went into `NOT_PORTABLE` the day it joined, under cause 2.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"

#: Guards measured at over ten seconds on this box, 19 December 2026. `--fast`
#: skips these and says so by name; see this file's docstring for why that is a
#: cost note and not a licence. A guard absent from this set is run by every
#: mode, which is deliberate -- an unmeasured newcomer must never be skipped.
SLOW = {
    "check-flat.py",
    "check-theme.py",
    "check-checked-plate.py",
    "check-webmanual-fresh.py",
    "check-hints.py",
    "check-site-fresh.py",
    "check-about-links.py",
    "check-panel-tone.py",
    "test-install-destinations.sh",
    # The app suites over ten seconds, measured 30 December 2026 (JAN-873).
    "apps/draw/test_punch.py",
    "apps/movie/test_howto.py",
    "apps/paint/test_howto.py",
    "apps/paint/test_parity.py",
    "apps/webcreator/test_howto.py",
}

#: Matches of `test-install-*.sh` that are not run, and why. See this file's
#: "The install suites are run, and one of them is not".
NOT_SUITES = {
    "test-install-drift.sh":
        "runs check-all.py itself, rewrites apps/draw/draw.py and needs a real "
        "~/.local -- a test of this file, run by hand when install_drift changes",
}

#: Guards whose default mode asks a question a *branch* cannot answer, and the
#: arguments that ask the answerable one instead. Applied by `--push` only.
#: One entry, reasoned about at length in this file's docstring.
PUSH_ARGS = {
    "check-webmanual-fresh.py": ["--branch"],
}

#: Guards that cannot answer on a machine other than the one that committed the
#: artefacts, and what a foreign machine said instead. `--portable` skips these
#: and names them; it is what the GitHub Actions workflow runs. Every reason
#: here was measured on ubuntu-latest, not reasoned about -- see
#: tools/hooks/README.md for the runs.
#:
#: A guard this file has never heard of is not in here either, so a newcomer
#: runs in CI too. If it turns out not to be portable, CI says so on the first
#: pull request and somebody adds a line -- which is the direction to fail in.
#: That is exactly how check-hints.py got its line.
#:
#: **A handful out of the whole set is not drift; it is two causes, and both are
#: known in advance.** JAN-841 asked whether a quarter of the guards being
#: unanswerable means the gate is not worth the name, and the answer is in what
#: these entries have in common rather than in how many there are -- which is
#: also why no count is written out here, since `len(NOT_PORTABLE)` against
#: `len(guards())` is the only one that cannot go stale:
#:
#:   1. it compares a re-render against a committed artefact -- check-banners.py
#:      and check-site-fresh.py. That asks about one machine's rasteriser, so by
#:      construction only that machine can answer it. Unfixable, and known
#:      before the guard is written.
#:   2. it `exec_module`s an app's own source and builds that app's MainWindow,
#:      *for `movie`* -- check-hints.py, check-canvas-desk.py and
#:      check-about-links.py. MOVIEeditor's
#:      MainWindow builds a QMediaPlayer and a QVideoWidget, and that
#:      construction has never returned on ubuntu-latest: 600s for one guard,
#:      180s for the other, against 12.5s and 23.6s here.
#:
#: Note what cause 2 is *not*: "touches Qt". Most of what CI does run
#: builds a real QApplication and real widgets and finishes in seconds, and
#: check-flat.py builds QMainWindows by the dozen. The line is MOVIEeditor's
#: own window, and a guard that builds it will hang here -- so write the line
#: when the guard is written rather than after twelve red runs, which is what
#: check-canvas-desk.py cost. A cap on the length of this dict would not have
#: caught either of these: it would have fired on the commit that fixed them.
NOT_PORTABLE = {
    "check-banners.py":
        "re-renders each banner through Pillow/FreeType and compares the bytes; "
        "on ubuntu-latest with the same Noto faces installed, both of the two "
        "re-rendered banners differ by rasteriser output",
    "check-site-fresh.py":
        "re-renders docs/ and compares ~100 preview JPEGs pixel for pixel; on "
        "ubuntu-latest every one of them differs. test-check-site-fresh.sh "
        "already records the same of chooser.png -- it renders differently "
        "offscreen, so checking it 'would fail forever on anything but the "
        "machine that committed' it",
    "check-hints.py":
        "drives each app's live widget tree, and MOVIEeditor's holds a "
        "QMediaPlayer and a QVideoWidget; on ubuntu-latest that run had not "
        "returned after 600s against 12.5s here. Give the runner no QtMultimedia "
        "and it fails differently rather than better -- the import raises, the "
        "app exits on its own dependency message and the guard can only report "
        "'movie: could not be measured'",
    "check-canvas-desk.py":
        "builds PAINTcanvas's and MOVIEeditor's real windows offscreen and reads "
        "the desk back under a light palette and then a dark one, so it holds "
        "the same live widget tree check-hints.py does -- MOVIEeditor's "
        "QMediaPlayer and QVideoWidget included -- and holds it twice. On "
        "ubuntu-latest it gave no verdict after 180s, identically in runs "
        "50491882652, 50504483695 and 50518875444, against 23.6s here. 180s is "
        "the workflow's own --timeout and 180 against 23.6 is a hang rather "
        "than a slow box, so a looser limit would buy a longer red tick and not "
        "an answer",
    "check-about-links.py":
        "opens each app's real Help ▸ About and triggers its real Help menu item, "
        "so it builds the same live widget tree check-hints.py does -- "
        "MOVIEeditor's QMediaPlayer and QVideoWidget included -- and builds it "
        "twice per app, once with open_external() answering True and once False. "
        "Written straight into this dict on the day the guard landed rather than "
        "after the red runs check-canvas-desk.py cost: cause 2 above is known in "
        "advance, and this guard is squarely in it (JAN-750), measured at 37.7s "
        "here",
    "check-checked-plate.py":
        "builds six apps' real windows offscreen, MOVIEeditor's among them, and "
        "wears four palettes on each -- so it holds the same live widget tree "
        "check-hints.py does, QMediaPlayer and QVideoWidget included, and holds "
        "it four times over. Written into this dict on the day the guard landed "
        "rather than after the red runs check-canvas-desk.py cost: cause 2 above "
        "is known in advance and this guard is squarely in it (JAN-889), "
        "measured at 104s here",
    "check-panel-tone.py":
        "builds the five docked apps' real windows offscreen, MOVIEeditor's "
        "among them, and switches each dark -> light -> dark, so it holds the "
        "same live widget tree check-hints.py does, QMediaPlayer and "
        "QVideoWidget included. On ubuntu-latest it gave no verdict after 180s "
        "in run 51678017915 against 24.7s here, which is cause 2 above (JAN-1014)",
    "apps/movie/test_howto.py":
        "builds MOVIEeditor's real window (`movie.Main()`), QMediaPlayer and "
        "QVideoWidget included, which is cause 2 above. Written in on the day "
        "the app suites joined the gate rather than after the red runs "
        "check-canvas-desk.py cost (JAN-873); 33.9s here",
}

#: A guard that has not finished in this many seconds has hung, and a hung
#: guard must not hold a push open indefinitely. Four times the slowest measured
#: run would be 120s; this is deliberately looser than that, because the
#: expensive five slow down under anything else running on the machine and a
#: timeout that fires on a busy box is a timeout that teaches people to skip
#: the gate. Raise it with --timeout rather than editing it.
TIMEOUT = 600

#: What tools/install-hooks.sh sets core.hooksPath to. Relative on purpose, so
#: that every worktree of a clone resolves it against its own top -- see that
#: file for why an absolute path would be wrong.
HOOKS_PATH = "tools/hooks"


#: Directories `clear_bytecode_caches` walks past rather than into. `.git`
#: holds no Python; a vendored `node_modules` holds somebody else's, and its
#: caches are not this repository's business to delete. Correctness and not
#: speed: the whole walk is tens of milliseconds with or without them.
UNSWEPT = {".git", "node_modules"}


def clear_bytecode_caches() -> None:
    """Delete every `__pycache__` in the checkout, before any guard runs.

    See this file's "A stale bytecode cache can make every one of them lie".
    The short of it: most guards `exec_module` a source file, CPython's default
    cache is keyed on `(mtime, size)` alone, and a size-neutral edit reverted
    inside the same second -- which is how a guard is driven red -- leaves a
    cache that makes the next import run code the repository does not contain.
    `PYTHONDONTWRITEBYTECODE=1` in `run_one` stops this run creating one; this
    stops it *reading* one left by a direct `python3 tools/check-...` earlier.

    Discovered and not listed, for the reason `guards()` is: the guards import
    `tools/build-site.py`, each `apps/*/*.py` and `assets/serif-reader/serif/`,
    and the next thing they import will be covered the day it lands.

    Silent. There is nothing for a reader to do about it, and a note printed on
    most runs is one that teaches people to scroll past the notes below that do
    want reading. Failures are swallowed for the same reason: a directory that
    will not open or will not delete is a permissions fault in somebody's
    checkout, not a verdict about the tree, and a crash here would take the
    whole gate down over housekeeping.

    Symlinked directories are not followed. `apps/*/assets` is a real
    directory in this repository, but a checkout where one of them points at a
    shared tree elsewhere is somebody's arrangement, and deleting through it
    would reach outside the checkout this run is about.
    """
    pending = [ROOT]
    while pending:
        try:
            entries = list(pending.pop().iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.is_symlink() or not entry.is_dir():
                continue
            if entry.name == "__pycache__":
                shutil.rmtree(entry, ignore_errors=True)
            elif entry.name not in UNSWEPT:
                pending.append(entry)


def guards() -> list[Path]:
    """Every guard in tools/ except this file, which the glob also matches,
    then every install suite except those in `NOT_SUITES`, then every app's
    unit suite."""
    return (sorted(p for p in TOOLS.glob("check-*.py")
                   if p.name != Path(__file__).name)
            + sorted(p for p in TOOLS.glob("test-install-*.sh")
                     if p.name not in NOT_SUITES)
            + sorted(ROOT.glob("apps/*/test_*.py")))


def name_of(path: Path) -> str:
    """What a guard is called in `SLOW`, `NOT_PORTABLE`, `--only` and the
    output. A file in tools/ by its filename, as it always was; an app suite by
    its path from the top, because `test_howto.py` alone names four suites."""
    return (path.name if path.parent == TOOLS
            else path.relative_to(ROOT).as_posix())


def installers() -> list[Path]:
    """Every apps/*/install.sh, discovered the way the guards are.

    Not a list, for the reason the glob above is not a list: an eighth
    application is covered the day its installer lands rather than when
    somebody remembers this file exists.
    """
    return sorted(ROOT.glob("apps/*/install.sh"))


#: What `install_source_check` writes when the stamp beside a payload names an
#: earlier commit than the checkout's. A finding, and a true one -- but on its
#: own it is the ordinary state of a branch rather than a fault, and see
#: `behind_only` for why that distinction has to be made here.
BEHIND = "commit(s) behind this checkout"


def behind_only(output: str) -> bool:
    """Is the stamp's commit the ONLY thing `--check` found.

    Every branch is ahead of what is installed for most of its life -- you
    commit, and the install is a commit behind until you install again. So the
    first run of this after it was written reported all seven applications, on
    a branch whose one commit touched nothing but `tools/`, and the note would
    have fired on essentially every run in this fleet. A note on the normal
    case is one people stop reading, along with the real findings beside it,
    which is the argument this repository keeps relearning.

    What makes it safe to pass over is what the rest of `--check` is: a byte
    comparison of every installed file against a reference install built from
    this checkout. If the ONLY finding is the stamp's commit, then every byte
    of the payload already matches this checkout and there is nothing a person
    could see that is missing -- the commits in between touched something that
    is not installed. The moment one of them does touch the payload, there is a
    second finding and this returns False.

    Not applied to the other three relations `install_source_check` can report.
    A payload AHEAD of this checkout, a DIVERGED one and a commit this
    repository does not have at all are each the JAN-368 fault -- another
    branch's install sitting on this machine -- and none of them is the
    ordinary state of anything.
    """
    found = [ln.strip() for ln in output.splitlines()
             if ln.strip().startswith("- ")]
    return bool(found) and all(BEHIND in ln for ln in found)


def install_drift(timeout: int) -> list[str]:
    """`install.sh --check` for every application, as lines to print.

    Empty when every install is this checkout, which is the quiet case and the
    usual one.

    Why this is here
    ----------------
    `install.sh --check` has answered "is what is on this machine what is in
    this checkout" since it was written, and until now **nothing in this
    repository ran it**. `grep -rn 'install.sh --check'` found the installers'
    own help text and nothing else -- no hook, no workflow, no script. So the
    only way the question got asked was a person remembering to type it seven
    times, and the measurement is what that cost: all seven applications were
    installed from b4c3c6a, three commits behind `main`, on 20 December 2026
    while every guard above was green, and that was the *third* hand reinstall
    in a week (JAN-759, JAN-883, JAN-900). The fault Jan saw on his screen --
    docks that had gone backwards -- is invisible to a check nobody runs.

    This file, because this file is what everything in this repository goes
    through, and because there is nowhere earlier to put it. GRAPHICartist puts
    its caller after the compile in `tools/run-app.sh` (JAN-243); here there is
    no compile to come after, so the moment that corresponds to it is the run
    that asks whether the tree is sound. Not in a workflow, for the reason
    `gate_note` is not in one either: the question is about this machine's
    ~/.local and a GitHub runner does not have one.

    A note and never a verdict -- the caller must not let it reach the exit
    status. Not installing is a legitimate state: most runs of this file are an
    agent checking a branch with no intention of touching Jan's menu, and a red
    gate on that would be one nobody could clear without installing, which is
    worse than the drift. What it buys is that the drift stops being invisible.

    Concurrently, which is the one place this file fans out and so wants its
    reason stated against the docstring's "guards run one at a time". That rule
    is about four Qt processes loading PySide6 against 16 GB; these are shell,
    `cp` and `sha256sum`, and they load no Qt at all. The seven of them also
    spend most of their time hashing **the same** font root, so running them
    together reads it once into the page cache instead of seven times -- which
    is not a guess: measured on this box 2026-12-20, 69.2s one at a time
    against 17.3s together.
    """
    found = installers()
    if not found:
        return []
    running = []
    for path in found:
        try:
            running.append((path, subprocess.Popen(
                ["bash", str(path), "--check"], cwd=ROOT,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)))
        except OSError as exc:  # no bash: not this file's business to die of
            return [f"could not run {path.relative_to(ROOT)} --check: {exc}"]

    drifted = []
    for path, proc in running:
        try:
            output, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            output, _ = proc.communicate()
            drifted.append((path, f"(no verdict after {timeout}s)"))
            continue
        if proc.returncode != 0 and not behind_only(output):
            drifted.append((path, output))

    if not drifted:
        return []

    # Truncated per application, rather than reproduced whole. On a machine
    # with no install at all --check is right about every file it names and
    # that is hundreds of them; hundreds of lines after a guard run is the
    # shape of warning that teaches people to scroll past this one. The count
    # is kept so that nothing is hidden.
    #
    # The findings only. --check's own output is its verdict, then its
    # findings, then the destination report it ends every run with -- and a
    # blind `[:4]` took "home /home/jan" and "config /home/jan/.config-ii"
    # into the warning while leaving the second real finding out of it. The
    # findings are the `  - ` bullets; anything with none (a timeout, or
    # "could not build a reference install") falls back to its opening lines,
    # which is where such a thing says what went wrong.
    lines = ["the installed applications are not this checkout:"]
    for path, output in drifted:
        rel = path.relative_to(ROOT)
        said = [ln.rstrip() for ln in output.splitlines() if ln.strip()]
        found = [ln.strip() for ln in said if ln.strip().startswith("- ")]
        lines.append("  " + (said[0] if said else "(said nothing)"))
        if found:
            lines += ["    " + ln for ln in found[:3]]
            if len(found) > 3:
                lines.append(f"    ...and {len(found) - 3} more finding(s)"
                             f" -- bash {rel} --check")
        else:
            lines += ["    " + ln for ln in said[1:4]]
        lines.append(f"    `bash {rel}` puts this checkout in the menu"
                     f" and on the PATH")
    return lines


def gate_note() -> str | None:
    """Whether this clone has the pre-push gate, as a line to print, or None.

    This is the answer to "a clone nobody has run tools/install-hooks.sh in has
    no gate at all, and nothing says so" (JAN-840). The run that notices is this
    one, because this file is what everything goes through.

    A note and never a verdict: the caller must not let it reach the exit
    status. CI's clone has no hook and never will, so `CI` suppresses it
    entirely rather than printing a line every GitHub run that nobody can act
    on.

    Reading the config and not `.git/hooks/pre-push`: core.hooksPath is what
    install-hooks.sh sets and what git obeys, and it is shared by every worktree
    of the clone. A clone pointed somewhere else on purpose gets a different
    sentence rather than being told it is unprotected -- install-hooks.sh
    refuses to overwrite that case too.
    """
    if os.environ.get("CI"):
        return None
    try:
        done = subprocess.run(
            ["git", "-C", str(ROOT), "config", "--get", "core.hooksPath"],
            capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None  # no git, or no repository: not this file's business
    have = done.stdout.strip()
    if have == HOOKS_PATH:
        return None
    if have:
        return (f"this clone's core.hooksPath is {have}, not {HOOKS_PATH}, so "
                f"tools/hooks/pre-push is not what runs on a push here")
    return ("this clone has no pre-push gate -- core.hooksPath is unset, so a "
            "push from here runs none of the above. `tools/install-hooks.sh` "
            "installs it, once per clone and for every worktree of it (JAN-840)")


def verdict_line(output: str) -> str:
    """A guard's own last word, for the table's right-hand column."""
    lines = [ln.rstrip() for ln in output.splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def run_one(path: Path, args: list[str], timeout: int) -> tuple[str, float, str]:
    """Run one guard. Returns (result, seconds, captured output).

    `result` is one of ok / RED / CRASH / TIMEOUT. The three failure words are
    separated because they want different reactions: RED is the guard doing its
    job, CRASH is the guard itself being broken -- which has happened here
    before, and a guard that cannot run is not a guard that passed -- and
    TIMEOUT is usually the machine, not the code.
    """
    env = dict(os.environ)
    # Not setdefault on os.environ itself: the child gets its own copy, so a
    # guard that wants a real display can still be given one by exporting
    # QT_QPA_PLATFORM before calling this.
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    # No bytecode cache, ever, from anything this file starts. Most guards
    # exec_module an app's source, CPython's default cache is keyed on
    # (mtime, size) alone, and a size-neutral revert inside one second leaves
    # the guard importing code the repository does not contain -- JAN-966, and
    # this file's "A stale bytecode cache can make every one of them lie".
    #
    # Assigned and not setdefault, against QT_QPA_PLATFORM above: there is no
    # caller who wants a guard to write one. The interpreter reads it on
    # startup, so the guards that write a child program out and run it under a
    # second python3 inherit it without knowing they have.
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    # test-install-guard.sh's sibling copies are another repository's question
    # -- see this file's "The install suites are run". setdefault, so that a
    # caller who exports ISG_SIBLINGS (even empty, for the suite's own default
    # search) is still asking it.
    env.setdefault("ISG_SIBLINGS", "none")
    # None of git's repository-locating variables, which git exports into the
    # pre-push hook this file is run from (githooks(7)). Every guard runs with
    # cwd=ROOT and finds the repository from there; what these variables do
    # instead is aim a guard's *scratch* repositories at the real clone. The
    # first push after the install suites joined (JAN-912) put
    # test-install-guard.sh's fixture commits and branches into this clone and
    # set its core.bare = true. The list is git's own, so it cannot go stale.
    try:
        for name in subprocess.run(
                ["git", "rev-parse", "--local-env-vars"], capture_output=True,
                text=True, timeout=30).stdout.split():
            env.pop(name, None)
    except (OSError, subprocess.SubprocessError):
        pass  # no git: then nothing in env can point at a repository either

    started = time.monotonic()
    try:
        proc = subprocess.run(
            ["bash" if path.suffix == ".sh" else sys.executable, str(path), *args],
            cwd=ROOT, env=env, timeout=timeout,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
    except subprocess.TimeoutExpired as exc:
        spent = time.monotonic() - started
        out = (exc.output or "") if isinstance(exc.output, str) else ""
        return "TIMEOUT", spent, out + f"\n(no verdict after {timeout}s)"
    spent = time.monotonic() - started

    if proc.returncode == 0:
        return "ok", spent, proc.stdout
    # 1 is every guard here saying "a fault". Anything else -- a traceback's 2,
    # a segfault's -11, argparse's 2 -- is the guard not having run.
    return ("RED" if proc.returncode == 1 else "CRASH"), spent, proc.stdout


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="Guards are discovered, not listed: anything matching "
               "tools/check-*.py, tools/test-install-*.sh or apps/*/test_*.py "
               "is run.")
    ap.add_argument("--fast", action="store_true",
                    help=f"skip the {len(SLOW)} guards measured over 10s "
                         f"(~6s instead of ~96s); they are named when skipped")
    ap.add_argument("--push", action="store_true",
                    help="what a push to a *branch* runs: every guard, with "
                         "check-webmanual-fresh.py in its --branch mode. A push "
                         "to main runs no mode flag at all -- see this file's "
                         "'Which mode a push runs'")
    ap.add_argument("--portable", action="store_true",
                    help=f"skip the {len(NOT_PORTABLE)} guards that can only "
                         f"answer on the machine that committed the artefacts; "
                         f"what CI runs, and they are named when skipped")
    ap.add_argument("--only", action="append", metavar="SUBSTRING", default=[],
                    help="run only guards whose filename contains this; "
                         "repeatable")
    ap.add_argument("--list", action="store_true",
                    help="print what would run and stop")
    ap.add_argument("--timeout", type=int, default=TIMEOUT, metavar="SECONDS",
                    help=f"per-guard limit before a guard is called hung "
                         f"(default {TIMEOUT})")
    ap.add_argument("--verbose", action="store_true",
                    help="print every guard's full output, not just the red ones'")
    args = ap.parse_args()

    found = guards()
    if not found:
        print(f"check-all: no tools/check-*.py under {TOOLS} -- that is either "
              f"the wrong directory or a repository that has lost its guards",
              file=sys.stderr)
        return 2

    selected, skipped = [], []
    for path in found:
        if args.only and not any(s in name_of(path) for s in args.only):
            continue
        if args.portable and name_of(path) in NOT_PORTABLE:
            skipped.append((name_of(path), NOT_PORTABLE[name_of(path)]))
            continue
        if args.fast and name_of(path) in SLOW:
            skipped.append((name_of(path), "over 10s, skipped by --fast"))
            continue
        selected.append(path)

    if args.only and not selected:
        print(f"check-all: nothing matched {args.only}; "
              f"have: {', '.join(name_of(p) for p in found)}", file=sys.stderr)
        return 2

    argv_for = (lambda n: PUSH_ARGS.get(n, [])) if args.push else (lambda n: [])

    gate = gate_note()

    # Why those three conditions and not just `--fast`: `CI` because a runner's
    # ~/.local holds no installed application and never will, so the answer
    # there is "all seven are missing" on every run -- the same reasoning that
    # suppresses the gate note; `--only` because a caller who named one guard
    # asked for one guard; `--fast` because it is the edit loop's mode and 17s
    # is three times what that mode costs in total. A plain run, a `--push` and
    # a `--portable` all ask -- `--portable` included, because what makes an
    # install unanswerable is the machine being foreign, which `CI` is the test
    # for, and a developer running `--portable` locally has a ~/.local.
    ask_installs = not (os.environ.get("CI") or args.fast or args.only)

    if args.list:
        for path in selected:
            extra = " ".join(argv_for(name_of(path)))
            cost = " (over 10s)" if name_of(path) in SLOW else ""
            print(f"  {name_of(path)}{' ' + extra if extra else ''}{cost}")
        for name, why in skipped:
            print(f"  {name}  -- skipped: {why}")
        if ask_installs:
            print(f"  ...then `install.sh --check` for each of "
                  f"{len(installers())} application(s), together, ~17s")
        if gate:
            print(f"\nnote: {gate}")
        return 0

    # Before the first guard and after --list has returned: --list runs nothing,
    # so it has nothing to be poisoned by. Unconditional in every other mode,
    # --only and --fast included, because the mode a guard is driven red in *is*
    # --only and that is the loop the fault was found in (JAN-966).
    clear_bytecode_caches()

    width = max(len(name_of(p)) for p in selected)
    tty = sys.stdout.isatty()
    results = []
    total = 0.0

    print(f"{len(selected)} guard(s), one at a time, "
          f"{os.environ.get('QT_QPA_PLATFORM', 'offscreen')}:")
    for path in selected:
        extra = argv_for(name_of(path))
        shown = name_of(path) + ("" if not extra else " " + " ".join(extra))
        # Say which guard is running before running it, and overwrite the line
        # with its result: the slow five take half a minute each, and a push
        # that shows nothing for 96 seconds looks hung. Only on a terminal --
        # a log file or a CI pane keeps the carriage return literally and would
        # end up with the half-written line still in it.
        if tty:
            print(f"  {'...':>7}  {shown}", end="\r", flush=True)
        result, spent, output = run_one(path, extra, args.timeout)
        total += spent
        results.append((name_of(path), shown, result, spent, output))
        note = verdict_line(output)[:90] if result == "ok" else result
        print(f"  {spent:6.1f}s  {shown:<{width}}  {note}", flush=True)

    bad = [r for r in results if r[2] != "ok"]

    # After the guards and before the summary, which is where GRAPHICartist's
    # caller sits relative to its own build: the guards above are about the
    # checkout, and this is the one question that is about the machine. Its own
    # timeout rather than --timeout's, because what it waits for is seven `cp`
    # and `sha256sum` runs and not a Qt window -- 17.3s measured, so 120s is
    # already seven times the worst case.
    drift = []
    if ask_installs:
        if tty:
            print(f"  {'...':>7}  install.sh --check x{len(installers())}",
                  end="\r", flush=True)
        drift = install_drift(120)
        if tty:
            print(" " * 48, end="\r")

    for name, shown, result, spent, output in results:
        if result == "ok" and not args.verbose:
            continue
        print(f"\n---- {shown}: {result} after {spent:.1f}s "
              f"{'-' * max(0, 46 - len(shown) - len(result))}")
        print(output.rstrip() or "(said nothing)")

    print()
    # Named, every time, on the way past: a guard that is skipped silently is a
    # guard nobody runs, which is the thing this file exists to stop.
    for name, why in skipped:
        print(f"not run: {name} -- {why}")
    # Same block and the same reason: what this run did not cover. A clone with
    # no hook means every line above was voluntary. Never part of `bad`.
    if gate:
        print(f"note: {gate}")
    # And the same again for the machine. Never part of `bad` either -- see
    # install_drift for why a red gate here would be the wrong trade.
    for i, line in enumerate(drift):
        print(f"note: {line}" if i == 0 else line)
    tally = (f"{len(results)} of {len(found)} guard(s), "
             f"{len(results) - len(bad)} ok, {len(bad)} not ok, {total:.1f}s")
    if not bad:
        print(f"check-all: OK -- {tally}")
        return 0
    print(f"check-all: {tally}", file=sys.stderr)
    for name, shown, result, spent, _ in bad:
        print(f"  {result:<8} {shown}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
