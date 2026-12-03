# assets/ — the resources the apps are made of

Everything in here is committed and installed like any other resource in this
repository. Clone the repo on a new machine, run the installers, and the apps
come up with the fonts and templates they had on the old one.

That is a deliberate reversal. Until 3 December 2026 the licensed material was
held out of git: the `.ppp` publications, their preview JPEGs and the font discs
stayed in `~/serif-archive` and on Jan's Drive, and the apps shipped only the
metadata catalogues that describe them. The apps then worked fully on the one
machine that had the archive and were missing a whole feature anywhere else — a
fresh install got PAGEdesigner with no PagePlus section and font pickers with
575 families missing. Jan's call, in his words: *the content should be included
on git just like everything else… treated as normal resources (so if I get a new
machine and install my apps again, I get EVERYTHING, regardless of origin).*

## What is here

| | |
| --- | --- |
| `fonts/` | 817 typefaces, 575 families, 55 MB |
| `pageplus-templates/` | 698 PagePlus X8 publications and their preview JPEGs, 44 MB |

### `fonts/`

Three roots, each keeping the provenance the archive recorded:

| root | faces | where they came from |
| --- | --- | --- |
| `serif-bitstream/from-*/` | 209 | the Serif and PaintShop Pro packages Jan owns |
| `windows-own/from-*/` | 40 | Jan's own Windows machine image and PowerDirector 10 |
| `just-a-fonts/` | 568 | his drop-in collection, mixed origin |

`MANIFEST.tsv` lists every face with the family and subfamily the font itself
declares, its size and its SHA-256. It is the check that what is installed is
what is committed.

Faces that appear in more than one root are shipped once, from the root that
records where they came from — 110 duplicates were dropped on the way in. These
are the deduplicated, installed faces rather than the raw archive, so this is
what Jan actually has, not what was on the discs.

The 64 open-licence display faces the apps have always bundled are **not** here.
They live in `apps/pagecreator/fonts/`, symlinked into the other apps, and are
bundled into each app's own build. Different provenance, different mechanism;
both are installed.

### `pageplus-templates/`

`Templates/` holds the 698 `.ppp` files and `gallery/` their preview JPEGs,
under the paths `apps/pagecreator/pageplus-templates.json` names in its `ppp`
and `preview` fields. The catalogue is the index; this is what it indexes. Both
have to be present for PAGEdesigner to offer the section — see
`pageplus_available()`.

## Where it goes

| | Linux | Windows |
| --- | --- | --- |
| fonts | every `install.sh` copies them to `$XDG_DATA_HOME/fonts/just-a-licensed/` and runs `fc-cache`, so every program on the machine sees them | the CREATORsuite launcher installs them once into the user's font directory on first run |
| PagePlus templates | `apps/pagecreator/install.sh` copies them to `$APPDIR/pageplus-templates/` | bundled into `just a... PAGEdesigner.exe` |

The launcher is the delivery vehicle on Windows for the same reason `fc-cache`
is on Linux: one payload installed once, visible to every app, rather than the
same 55 MB inside each of six one-file executables and unpacked to `%TEMP%` on
every single launch.

## What this means

This material is licensed to Jan — Serif packages he bought, faces off his own
Windows image, a personal font collection. Committing it to a **public**
repository publishes it to everyone, which is not the same thing as keeping his
own copy of it. That is understood and is the instruction. If it should instead
travel in a private repository the installers pull from, the mechanism is the
same and only the remote changes.

## What is deliberately not here

`~/serif-archive/theme-assets/webplus-x8/` — the WebPlus X8 theme images. No app
reads them: WEBcreator recreates Serif's 89 templates procedurally from
`serif-templates.json`, which references no artwork at all. Shipping them would
be shipping data nothing opens. They are one wired-up asset browser away from
being useful, and that is a feature rather than a resource move.
