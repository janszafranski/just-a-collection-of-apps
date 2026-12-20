# Two gates, and which one is authoritative

`tools/check-all.py` runs every `tools/check-*.py`. Two things run it:

| | runs | covers | authoritative? |
|---|---|---|---|
| `pre-push` (this directory) | all **14**, `--push`, **77s** | the clone it is installed into | **yes** |
| `.github/workflows/guards.yml` | **11**, `--push --portable`, ~35s | every clone, including one nobody installed the hook into | no — required on `main`, bypassable |

Install the hook with `tools/install-hooks.sh`; `--check` says how it stands and
`--uninstall` takes it off. One run covers every worktree of the clone, because
`core.hooksPath` lives in the shared `.git/config` — and this fleet had
nineteen worktrees of this repository live when it was installed on 19 December
2026 — `install-hooks.sh` counts them back at you rather than leaving that as a
claim.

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

**Twelve of the sixteen then pass on a foreign machine. Four cannot:**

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

The first two are not news to the repository. `tools/test-check-site-fresh.sh`
already excludes the two `chooser.png` photographs for exactly this, in as many
words:

> they are shot from a live dialog and render differently offscreen, so
> checking them would fail forever on anything but the machine that committed
> them

A guard that compares a re-render against a committed artefact is asking a
question about one machine's rasteriser, and only that machine can answer it.

So the hook is the gate. Put those four guards on a foreign runner and every
pull request carries a red X for something that is not a fault — and a check
that is red by construction is a check people learn to scroll past, which is
the precise failure this whole card exists to end. The workflow therefore runs
`--portable`, which skips those four **and names each of them, with its
measured reason, in the log on the way past**, so "not run here" never reads as
"passed". None of the four is excused anywhere: all sixteen run in the full
run and in `--push`, which is the gate.

## What each one does not cover, said plainly

**The hook** is per clone and cannot be committed: `core.hooksPath` lives in
`.git/config`, so a fresh clone has no gate until somebody runs
`tools/install-hooks.sh`. It is also bypassable with `git push --no-verify`.
That is what the workflow is for — it covers the clone nobody installed, and it
is why the hook's own message asks you to say in the pull request which guard
you overrode.

**The workflow** cannot answer for the four guards above, and it runs after the
push rather than before it.

It is also a *required* status check on `main` since JAN-842, and the honest
reading of that word is narrower than it sounds. Branch protection there sets
`enforce_admins: false`, so that a gate we added can never lock Jan out of his
own repository — and `janszafranski` is the only account on the repository,
with the agents pushing as him as well, so the admin bypass is in reach of
every actor that exists here. Both halves were measured on a throwaway
protected branch on 20 December 2026: with `enforce_admins: false` a push over
an absent required check succeeded and printed `Bypassed rule violations`;
with it true the identical push was rejected `GH006`. So the check does not
stop a merge over a red run. It makes one a deliberate, named act instead of
the silence under which twelve pull requests went in (JAN-841), which is the
same bargain `--no-verify` already strikes above. A check that actually binds
the agents and still leaves Jan alone needs them to stop sharing his GitHub
identity, which is JAN-863.

Between them: nothing reaches `main` without all sixteen having been asked on
the machine that can answer them, or without a `--no-verify` somebody has to
admit to.

## A newcomer is never skipped

`SLOW` and `NOT_PORTABLE` in `tools/check-all.py` are both closed sets of names,
and a guard neither of them has heard of is in neither. So a guard added
tomorrow runs in **every** mode — the full run, `--fast`, and CI. If it turns
out not to be portable, CI says so on the first pull request and somebody adds
one line with the measurement beside it. That is the direction to fail in: the
failure this is all built against is a guard nobody runs. `check-hints.py` is
not a hypothetical here — that is exactly how it got its line.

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
