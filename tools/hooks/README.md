# Two gates, and which one is authoritative

`tools/check-all.py` runs every `tools/check-*.py`, every
`tools/test-install-*.sh` but `NOT_SUITES` (JAN-912), and every app's
`apps/*/test_*.py` unit suite (JAN-873). Two things run it:

| | runs | covers | authoritative? |
|---|---|---|---|
| `pre-push` (this directory) | **every** guard, `--push` | the clone it is installed into | **yes** |
| `.github/workflows/guards.yml` | every guard **except `NOT_PORTABLE`**, `--push --portable` | every clone, including one nobody installed the hook into — but never the refresh commit's own question | no — required on `main`, bypassable |

Neither row carries a count on purpose. Guards are discovered by glob
(`TOOLS.glob("check-*.py")`, then `test-install-*.sh`, then `apps/*/test_*.py`), the number has gone 13 → 14 → 16 → 23 since
JAN-723, and every place that wrote it out in English drifted without anything
noticing. It went 22 → 23 in the hour it took to write this paragraph, when
`check-howto.py` landed in `c7e36cb`. So ask the repository instead:

```
$ ls tools/check-*.py | grep -vc check-all.py     # every guard
$ python3 tools/check-all.py --portable --list    # and which ones CI leaves out
```

**The hook picks the mode from where the push is going** (JAN-840), and that is
the one thing to know before reading the rest:

| push target | the hook runs | CI runs |
|---|---|---|
| a branch | `--push` | `--push --portable` |
| `main` | no mode flag — every guard in its default mode | `--push --portable`, **the same as a branch** |

CI not following the hook here is measured and not an oversight — the one guard
that differs cannot answer on a runner in that mode. [Which mode a push
runs](#which-mode-a-push-runs) has both measurements, and the plain consequence:
**CI does not cover the refresh commit.**

One guard differs between the two hook modes, and it is the whole of the
difference:
`check-webmanual-fresh.py` measured **31.9s** rebuilding WEBcreator's guides
and comparing them, against **1.5s** for `--branch`. About thirty seconds, and
nothing else changes. On a branch that rebuild cannot be green and must not be
attempted; on `main` it is the only question worth asking —
[Which mode a push runs](#which-mode-a-push-runs) has the measurement that
settles it.

Whole-run totals are not quoted here on purpose. Two were taken on 20 December
2026 — 156.5s for the default mode and 173.5s for `--push`, which is the wrong
way round — and the second one ran while another agent held the build lock, at
load 5.9 against 2.3: `check-flat.py` alone read 62.3s against 41.7s in the
first. On a shared box the per-guard delta is the comparable number and a pair
of totals taken twenty minutes apart is not.

Install the hook with `tools/install-hooks.sh`; `--check` says how it stands and
`--uninstall` takes it off. One run covers every worktree of the clone, because
`core.hooksPath` lives in the shared `.git/config` — and this fleet had
nineteen worktrees of this repository live when it was installed on 19 December
2026 — `install-hooks.sh` counts them back at you rather than leaving that as a
claim. **A clone nobody has run it in now says so**: see [An ungated clone says
so](#an-ungated-clone-says-so).

## Why that way round and not the other

JAN-765 asked for the pre-push hook **or** a workflow on `pull_request`, picked
and justified. The honest way to pick was to run both, so both were run.

On `ubuntu-latest`, installing every library the guards turned out to need —
each one added because a *named* guard failed without it, not copied from a
template:

| library | the guard that needed it |
|---|---|
| `fonts-noto-core` | `check-banners.py`. `make-banner.py` draws with `NotoSans-{Bold,Regular,Italic}` out of `/usr/share/fonts/truetype/noto`; without them it raised and the guard crashed rather than reporting. |
| `poppler-utils` | `check-banners.py` again. `pdfimages` is how it reads each guide PDF's cover; without it, 6 of 7 apps came back "covers unchecked". |
| `libgstreamer1.0-0`, `libgstreamer-plugins-base1.0-0`, `libva2`, `libva-drm2` | `check-hints.py`. `from PySide6.QtMultimedia import ...` raised `libva-drm.so.2: cannot open shared object file`, MOVIEeditor exited on its own dependency message, and the guard could only say `movie: could not be measured`. |
| `libegl1`, `libxkbcommon0`, `libnss3` and the rest | the offscreen platform plugin, and QtWebEngine for the two generators. |

**All but the five in `NOT_PORTABLE` then pass on a foreign machine. Those
five cannot:**

* `check-banners.py` re-renders each banner through Pillow/FreeType and
  compares the bytes. With identical Noto faces installed, **both** of the two
  it re-renders differ — a different FreeType hints the same glyphs
  differently.
* `check-site-fresh.py` re-renders `docs/` and compares about a hundred preview
  JPEGs pixel for pixel. **Every one** differs, e.g.
  `docs/previews/theme-layouts-mobile-websites-bygone.jpg: pixels differ in (15, 15, 440, 689)`.
* `check-hints.py` drives each app's live widget tree, and MOVIEeditor's holds a
  `QMediaPlayer` and a `QVideoWidget`. Once `libva` made that import succeed,
  the guard **had not returned after 600 seconds** there — against 12.5s here.
  Installing less does not help: without QtMultimedia the app exits on its own
  dependency message and the guard can only report
  `movie: could not be measured`. This is the entry the `--portable` design
  predicted — a guard CI finds it cannot answer gets one line with the
  measurement beside it — and it is also why CI now passes `--timeout 180`, so
  the next such guard costs three minutes rather than ten.
* `check-canvas-desk.py` is the next such guard, and it cost exactly that. It
  builds PAINTcanvas's and MOVIEeditor's real windows and reads the desk back
  under a light palette and then a dark one, so it holds the same live widget
  tree `check-hints.py` does, twice over. It **gave no verdict after 180s**
  there — against 23.6s here — identically in runs `50491882652`, `50504483695`
  and `50518875444`. It landed in `5450c60` (JAN-757) with no line here, and
  **every guards run from that commit to JAN-841 was red on it and nothing
  else**: twelve consecutive failures, each one `12 ok, 1 not ok`. That is the
  design working late rather than not working — CI did say so on the first pull
  request — and it is the measured cost of nobody writing the line down for a
  day.
* `check-about-links.py` is the third in that family, and it is the one that
  shows the lesson took: it opens each app's real Help ▸ About and triggers the
  real Help menu item, twice per app, so it holds MOVIEeditor's window the same
  way. Its line went into `NOT_PORTABLE` **on the day the guard landed**
  (JAN-750), from cause 2 below rather than from a red run — 37.7s here, never
  attempted there. This section had no bullet for it until JAN-840's rebase,
  which is the same drift the counts above had.

The first two are not news to the repository. `tools/test-check-site-fresh.sh`
already excludes the two `chooser.png` photographs for exactly this, in as many
words:

> they are shot from a live dialog and render differently offscreen, so
> checking them would fail forever on anything but the machine that committed
> them

A guard that compares a re-render against a committed artefact is asking a
question about one machine's rasteriser, and only that machine can answer it.

So the hook is the gate. Put those five guards on a foreign runner and every
pull request carries a red X for something that is not a fault — and a check
that is red by construction is a check people learn to scroll past, which is
the precise failure this whole card exists to end. The workflow therefore runs
`--portable`, which skips those five **and names each of them, with its
measured reason, in the log on the way past**, so "not run here" never reads as
"passed". None of the five is excused anywhere: every guard runs in the full
run and in `--push`, which is the gate.

## Which mode a push runs

`--push` substitutes `check-webmanual-fresh.py --branch` for its default mode,
and the reason is sound: since JAN-715 the committed guides are refreshed on
`main` by `--publish`, so a branch that touched WEBcreator's source cannot make
them match and must not try. The default mode on a branch is red by
construction, and a check that is red by construction is a check people pass
`--no-verify` to.

**But `--push` is named for a push to a branch, and until JAN-840 it was what
both gates ran for a push to `main` as well.** The sentence
`tools/check-all.py` used to end that argument on — *"the default mode still
runs on `main`, where it is the thing that says the refresh is due"* — was
describing something nothing ran.

It is not that `--branch` passes trivially on `main`. It is worse than that.
`--branch` is a `git diff --name-only origin/main...HEAD`, and at pre-push time
on a refresh push `origin/main` is the commit *before* the refresh — so the
range is exactly the refresh commit, and the guard reports its own four guides
as the JAN-715 fault. Measured at `c94e3d9` with `origin/main` at `c94e3d9^`:

```
$ python3 tools/check-webmanual-fresh.py --branch
webmanual-fresh: this branch carries committed guides (JAN-715)
  this branch changes 4 committed guide(s), ...
      apps/webcreator/manual.html
      apps/webcreator/manual.pdf
      apps/webcreator/quickstart.html
      apps/webcreator/quickstart.pdf
      drop them from the branch ... and rebuild for yourself ...
exit=1
```

So with the hook installed, the one commit the guides are *allowed* to come in
on is the one commit the gate stops, and the only way past is
`git push --no-verify`, which drops every guard rather than the one asking the
wrong question. `c94e3d9` did not hit that, because it went in from a
clone with no hook — which is the other half of this card.

The default mode on **the same commit** is the other side of the A/B, and it is
why this is a correction and not merely a different answer:

```
$ python3 tools/check-all.py --push --only webmanual     # the old gate
     0.4s  check-webmanual-fresh.py --branch  RED
$ python3 tools/check-all.py --only webmanual            # the new one
    35.6s  check-webmanual-fresh.py  webmanual-fresh: OK -- manual.html and
                                     quickstart.html match a fresh run
```

The fix is that `tools/hooks/pre-push` reads the target and chooses. It already
has `<local ref> <local sha> <remote ref> <remote sha>` on its stdin, and sets
the mode from whether any `<remote ref>` is `refs/heads/main`. A **deletion sets
no mode** — it carries no tree — so `git push origin :main` alongside a branch
still runs the branch mode. A push carrying `main` **and** a branch runs the
`main` mode, which is the stricter of the two for the one guard that differs.

### Why CI does not do the same, which was tried and measured

JAN-840's second option was to make `guards.yml` run the default mode on
`push: main` — nearly free, and depending on nobody having installed anything,
which is exactly the right shape given the hook is per clone. **It does not
work.** Because the change also sends `workflow_dispatch` down the default-mode
path, it could be measured without merging, on `jan840-gate-mode`
([run `50562694987`](https://github.com/janszafranski/just-a-collection-of-apps/actions/runs/50562694987)):

```
webmanual-fresh: 16 problem(s)
  apps/webcreator/manual.html: stale (pictures only -- the prose matches,
    a capture has changed); 3769740 -> 3821744 bytes
  apps/webcreator/quickstart.html: stale (pictures only ...); 513102 -> 517290
check-all: 12 of 16 guard(s), 11 ok, 1 not ok, 62.8s
  RED      check-webmanual-fresh.py
```

*"pictures only — the prose matches"* is the guard naming the cause itself.
`build-webmanual.py` does not embed committed pictures — it grabs them from
live offscreen windows (`widget.grab()`, its line 114) — so its default mode is
the same wall as `check-banners.py` and `check-site-fresh.py`: a re-render
compared against a committed artefact asks about one machine's rasteriser.
The default mode on `push: main` would therefore be a check **red by
construction on every push to main**, which is the precise failure `--portable`
exists to prevent.

It gets no `NOT_PORTABLE` line either, because the guard is perfectly portable
in the mode CI actually runs it in: `--branch` is a `git diff` and it passes on
every pull request. **Portability is a property of the mode, not of the file**,
and `NOT_PORTABLE` is keyed by filename. One entry does not earn a second
mechanism, so this stays written down rather than encoded.

**The consequence, said plainly: CI does not cover the refresh commit.** An
ungated clone can still push a stale refresh to `main` and the workflow will not
say so. Nothing in this repository fixes that — `core.hooksPath` cannot be
committed — which is why the next section is not a nicety.

**No third mode flag was added, and that is deliberate.** `--push` differs from
a plain run by exactly one `PUSH_ARGS` substitution, so "default mode for a push
to main" is already spelled "no mode flag". A `--main` would have been a third
name for one thing and a fourth place to keep in step.

The selection has its own test, `tools/test-pre-push.sh` — eight cases, about a
second, no guard run. It is there because the mode is now parsed out of stdin,
and a decision made from parsed input can quietly start coming out the other
way. It was checked against a hook deliberately broken to never match `main`:
three of the eight fail.

`check-site-fresh.py` needed nothing, and that was checked rather than assumed:
it has no `--branch` mode and is not in `PUSH_ARGS`, so `--push` has always run
it in its default mode. What keeps it off a runner is `--portable`, a different
question with a different answer.

### The one behaviour change, which has teeth

On a push to `main` the default mode rebuilds and compares, so **a merge to
`main` that changes WEBcreator's guide source is red until the refresh commit is
in the same push.** That is the behaviour that makes the window JAN-814 found —
`main`'s guides behind `main`'s source for a day and five source commits —
impossible rather than noticed afterwards. The sequence is: do the merge, run
`python3 tools/build-webmanual.py --publish`, commit `apps/webcreator/` on its
own as a single-parent commit (JAN-715), push the two together. `--no-verify`
remains the deliberate override, and the hook still asks you to name it in the
pull request.

## An ungated clone says so

`core.hooksPath` lives in `.git/config` and `git clone` does not copy hooks, so
**a clone nobody has run `tools/install-hooks.sh` in has no gate at all.** That
was measured the hard way: JAN-814 pushed `c94e3d9` — 8 MB of published
artefact, four files — to `main` from a clone made minutes earlier, and nothing
ran. The push-to-`main` workflow run that followed is a record after the fact,
not a gate. The commit was fine, but only because `check-all.py` was run on it
by hand, which is the failure mode this whole directory exists to end.

So every run of `tools/check-all.py` now ends by saying whether the clone it is
in has the hook:

```
note: this clone has no pre-push gate -- core.hooksPath is unset, so a push from
here runs none of the above. `tools/install-hooks.sh` installs it, once per
clone and for every worktree of it (JAN-840)
```

It is a **note and never a verdict** — it does not touch the exit status, and
`CI` suppresses it, because a GitHub runner's clone has no hook and never will.
A red line nobody on a runner can act on is a red line people learn to scroll
past, which is the same argument `--portable` is built on. A clone pointed at
some other hooks directory on purpose gets a different sentence rather than
being told it is unprotected.

## What each one does not cover, said plainly

**The hook** is per clone and cannot be committed: `core.hooksPath` lives in
`.git/config`, so a fresh clone has no gate until somebody runs
`tools/install-hooks.sh` — it now says so on every `check-all.py` run, but
saying so is not gating. It is also bypassable with `git push --no-verify`.
That is what the workflow is for — it covers the clone nobody installed, and it
is why the hook's own message asks you to say in the pull request which guard
you overrode.

**The workflow** cannot answer for the five guards above, it runs after the push
rather than before it, and — measured on JAN-840 — it cannot ask the refresh
commit's own question either, in any mode it can run. On `push: main` it asks
the branch question, which on `main` is trivially true.

It is also a *required* status check on `main` since JAN-842, and the honest
reading of that word is narrower than it sounds. The required context is
`tools/check-all.py` — the `job.name` below, which is why renaming the job
would silently stop requiring it.

**It is now a repository ruleset rather than classic branch protection**, and
that swap is the part JAN-842's wording got wrong. Measured on 20 December
2026:

```
$ gh api repos/.../branches/main/protection
Branch not protected (HTTP 404)
$ gh api repos/.../rulesets --jq '.[].name'
main: required checks (JAN-863)          # active since 10:21 that morning
```

Under the **classic** protection JAN-842 described, a push over a red or absent
required check succeeded with `enforce_admins: false` and printed `Bypassed
rule violations`, and was rejected `GH006` with it true — both halves measured
on a throwaway protected branch. But that printed line went to the *pushing
client's stderr and nowhere else*: GitHub kept no server-side record of it, so
"a deliberate, named act instead of silence" was true only for whoever typed it
and for nobody who came later. JAN-842 claimed more than it had.

A ruleset does keep that record, and the record is queryable:

```
$ gh api 'repos/.../rulesets/rule-suites?ref=refs/heads/main' \
    --jq '.[]|"\(.pushed_at) \(.actor_name) \(.result) \(.after_sha[0:7])"'
2026-12-20T14:54:56+00:00 janszafranski bypass 76c6173
2026-12-20T14:48:43+00:00 janszafranski pass   c20a55d
...
```

and one `rule-suites/<id>` names the rule, not merely the fact:

```
"result": "bypass",
"rule_evaluations": [
  { "rule_type": "required_status_checks", "result": "fail",
    "rule_source": { "name": "main: required checks (JAN-863)" },
    "details": "Required status check \"tools/check-all.py\" is expected." },
```

A record nobody queries is the same silence in a different place, so the daily
board sweep reads `rule_suite_result=bypass` for all three repositories and
reports any row with its actor, timestamp and sha: pagedesigner's
`tools/bypass-sweep.py`, added by JAN-876.

**But read what a `bypass` row actually is before treating one as a
confession**, because the sweep will see these routinely. `76c6173` is the
WEBcreator guide refresh, pushed straight to `main` by the hook in main mode
with all 23 guards green and no `--no-verify`, and it is recorded as a bypass —
because a *required status check cannot have run on a commit that does not
exist yet*, and JAN-715 requires the refresh to be a single-parent commit on
`main` rather than a pull request. JAN-876 measured `rule_suite_result=bypass`
as `[]` at 14:53 on 20 December 2026; this push produced the repository's first
row at 14:54:56, two minutes later. So:

* **Every direct push to `main` is a `bypass` row, by construction** — the
  guide refresh above most of all, and that cannot be arranged away while
  JAN-715 holds.
* A `bypass` row therefore does not mean "somebody dodged a red run". It means
  "no check had run yet". Read `rule_evaluations[].details`, and for a push to
  `main` read whether the hook ran — which is what the hook's own output in the
  pushing terminal is for.
* A merge *through* a pull request reads `pass`, because the check ran on the
  head commit first. `c20a55d`, this card's own merge, is one.

So the ledger is real, is now exercised, and is a weaker signal than its name
suggests. A sweep that treats every row as a fault will cry wolf once per guide
refresh.

What has *not* changed: `bypass_actors` is `RepositoryRole 5` (admin) at
`bypass_mode: always`, so `current_user_can_bypass` reads `always` for the only
account that exists here. `janszafranski` is the whole access list and the
agents push as him, so the bypass is in reach of every actor on the repository.
The check still does not stop a merge over a red run; it is the same bargain
`--no-verify` strikes above, now with a server-side ledger behind it rather
than a line on one terminal. A check that actually binds the agents and still
leaves Jan alone needs them to stop sharing his GitHub identity, which is the
rest of JAN-863.

Between them: nothing reaches `main` without every guard having been asked on
the machine that can answer them, or without a `--no-verify` somebody has to
admit to — **and on a clone where somebody ran `tools/install-hooks.sh`.** That
last clause is the honest limit of the hook and no amount of code in this
repository removes it; what JAN-840 changed is that an ungated clone now says
which it is.

## A newcomer is never skipped

`SLOW` and `NOT_PORTABLE` in `tools/check-all.py` are both closed sets of names,
and a guard neither of them has heard of is in neither. So a guard added
tomorrow runs in **every** mode — the full run, `--fast`, and CI. If it turns
out not to be portable, CI says so on the first pull request and somebody adds
one line with the measurement beside it. That is the direction to fail in: the
failure this is all built against is a guard nobody runs. `check-hints.py` is
not a hypothetical here — that is exactly how it got its line.

## The guards run with no bytecode cache, and that is not housekeeping

`tools/hooks/pre-push` exports `PYTHONDONTWRITEBYTECODE=1` before it runs
anything, and `tools/check-all.py` sets the same variable for every guard and
deletes every `__pycache__` in the checkout before the first one starts.

That is a correctness measure and not a tidy-up. Most guards do not read an
app's source, they `exec_module` it, and CPython's default bytecode cache is
keyed on `(mtime, size)` alone — so a source file edited and put back inside one
second, with the edit happening to be size-neutral, keeps the cache from before
the edit and the guard then runs code that is in no commit and in no working
file. Mutate-and-revert is exactly how a guard is driven red, which is the right
way to test one, so this is not a corner case in this fleet: it is the normal
technique meeting an unsound cache.

On JAN-959 it cost four runs before anyone read the `.pyc`, and it went wrong
in both directions — `check-site-fresh.py` red against a tree that was provably
correct, and `check-shot-coverage.py` green while running a generator with a cap
removed. Nothing a person would look at shows it: `git status` is clean,
`git diff` is empty, `git grep` finds nothing, and the only artefact is inside
`tools/__pycache__`. A false red teaches people `--no-verify`; a false green
teaches nobody anything, which is worse.

The reasoning in full, with the measurement, is in `tools/check-all.py`'s "A
stale bytecode cache can make every one of them lie", and
`tools/test-bytecode-cache.py` breaks both halves on purpose (JAN-966). What
neither reaches is a guard run by hand — `python3 tools/check-site-fresh.py`
still writes a cache. Drive one in a loop with
`tools/check-all.py --only <part-of-its-name> --verbose`, which is what the hook
prints when a guard goes red and which comes through the sweep.

## Deleting a branch does not wait for the guards

`git push origin :topic` pushes no commits, so there is no tree to check. The
hook reads the all-zeroes local sha out of its stdin and lets the deletion
through. Making a delete wait 77 seconds on an unrelated working copy is how a
hook gets uninstalled.

## One thing to know about `--branch`

`check-webmanual-fresh.py --branch` diffs against whatever `origin/main` points
at **locally**. A clone or worktree with a stale `git fetch` gets a false red —
measured on JAN-765, where a probe clone inherited the local repository's stale
`main` (`e5f7adf`) rather than the real `origin/main` (`205f534`) and the guard
duly reported four committed guides a branch had never touched. `git fetch`
before trusting that one. Raised as its own card.
