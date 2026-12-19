# Two gates, and which one is authoritative

`tools/check-all.py` runs every `tools/check-*.py`. Two things run it:

| | runs | covers | authoritative? |
|---|---|---|---|
| `pre-push` (this directory) | all **14**, `--push`, **77s** | the clone it is installed into | **yes** |
| `.github/workflows/guards.yml` | **11**, `--push --portable`, ~35s | every clone, including one nobody installed the hook into | no |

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

**Eleven of the fourteen then pass on a foreign machine. Three cannot:**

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

The first two are not news to the repository. `tools/test-check-site-fresh.sh`
already excludes the two `chooser.png` photographs for exactly this, in as many
words:

> they are shot from a live dialog and render differently offscreen, so
> checking them would fail forever on anything but the machine that committed
> them

A guard that compares a re-render against a committed artefact is asking a
question about one machine's rasteriser, and only that machine can answer it.

So the hook is the gate. Put those three guards on a foreign runner and every
pull request carries a red X for something that is not a fault — and a check
that is red by construction is a check people learn to scroll past, which is
the precise failure this whole card exists to end. The workflow therefore runs
`--portable`, which skips those three **and names each of them, with its
measured reason, in the log on the way past**, so "not run here" never reads as
"passed". None of the three is excused anywhere: all fourteen run in the full
run and in `--push`, which is the gate.

## What each one does not cover, said plainly

**The hook** is per clone and cannot be committed: `core.hooksPath` lives in
`.git/config`, so a fresh clone has no gate until somebody runs
`tools/install-hooks.sh`. It is also bypassable with `git push --no-verify`.
That is what the workflow is for — it covers the clone nobody installed, and it
is why the hook's own message asks you to say in the pull request which guard
you overrode.

**The workflow** cannot answer for the two guards above, and it runs after the
push rather than before it.

Between them: nothing reaches `main` without all fourteen having been asked on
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
