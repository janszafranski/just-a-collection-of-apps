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
| `serif-reader/` | the `serif` package that opens a `.ppp` or a `.wpp`, 224 KB |
| `theme-assets/` | the 14 pictures Serif installed with itself and Jan's publications only name, 292 KB |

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

### `serif-reader/`

The templates above are *opened*, not recreated: picking one reads the real
`.ppp` and gives you the template at its own page size with its own artwork.
What reads it is the `serif` package from Jan's **serif-linux** project — and
that is a development checkout on one disk, with no git remote. PAGEdesigner
and WEBcreator looked for it in `~/src/serif-linux` and three siblings, and
asked for a folder when they could not find one.

Which is fine on Jan's machine and nowhere else. A fresh clone has no checkout;
a Windows `.exe` cannot have one at all. So the 698 templates would install and
not one of them would open, and `Open ▸ WebPlus Site` was a menu item that only
worked on the machine the reader was written on.

So the reader travels too. `serif-reader/serif/` is ten modules, 224 KB of
pure Python — `pageplus`, `webplus`, `serifxml`, `themeassets`, `metafile` and
the five they import, which is the whole of what these two apps use and none of
the reader's own UI. It is generated, not hand-copied:

```
tools/sync-serif-reader.py          # refresh it from the serif-linux checkout
tools/sync-serif-reader.py --check  # has the checkout moved on without it?
```

The module list is the import closure of the three the apps name, walked
through the package's own imports — so a reader that grows a new internal
dependency gets it on the next sync, rather than failing at run time with an
`ImportError` the way `appnames` did when this was first assembled by hand.

A checkout, where there is one, still wins: `WPP_READER_BUNDLED` is tried
*after* `WPP_READER_DIRS`, so on Jan's machine the live reader is the one the
app uses and his work on it stays visible. The vendored copy is the floor, not
the ceiling.

### `theme-assets/`

A Serif publication stores a picture one of two ways. One of Jan's own is
**embedded** — the bytes are in the ZIP and the document is self-contained. One
of Serif's own, a theme background or a social-media icon, is **linked**: the
document records `Embedded="0"` and an absolute Windows path into the install
directory, and nothing else. The pixels were never in the file, and no amount of
reading it harder produces them.

`ITLtd2015.wpp` is the case that made it matter. Its home page is six background
bands, every one of them linked, so it opened as a white page with his text
floating on it while Serif's own thumbnail *inside the same file* shows it
striped. These 14 files are the complete set of install-tree paths named by any
document in his archive, mined from his own WebPlus X8 install media; see
`theme-assets/README.md`.

Five of them are `.smf`, Serif's own metafile — a small display list, not a
picture format — which is why `serif.metafile` travels with the reader and turns
one into SVG in the hosting publication's own colour scheme. The apps ask for
them through `wpp_theme_assets()`, which points `SERIF_THEME_ASSETS` at this
copy; Jan's archive copy wins where it exists, on the same principle as the
reader.

## Where it goes

| | Linux | Windows |
| --- | --- | --- |
| fonts | every `install.sh` copies them to `$XDG_DATA_HOME/fonts/just-a-licensed/` and runs `fc-cache`, so every program on the machine sees them | the CREATORsuite launcher installs them once into the user's font directory on first run |
| PagePlus templates | `apps/pagecreator/install.sh` copies them to `$APPDIR/pageplus-templates/` | bundled into `just a... PAGEdesigner.exe` |
| the reader | `apps/pagecreator/install.sh` and `apps/webcreator/install.sh` copy it to `$APPDIR/serif-reader/` | bundled into `just a... PAGEdesigner.exe` and `just a... WEBcreator.exe` |
| theme images | the same two installers copy them to `$APPDIR/theme-assets/` | bundled into the same two executables |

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

`serif-reader/` is the exception: that is Jan's own code, from his own
serif-linux project, and publishing it raises nothing. It reads Serif's file
formats and contains none of Serif's software.

## What is deliberately not here

`~/serif-archive/theme-assets/proof/` and its `INDEX.tsv` / `CAB-ENTRIES.tsv` —
the before-and-after screenshots and the full index of the install media,
including everything that was *not* kept. Archive bookkeeping about where the 14
pictures came from, not resources any app opens. They stay in the archive, which
is where a later question about the media gets answered.

The 437 MB of Serif's stock photography on the same media is not here either,
and was never mined: only the files Jan's own documents name were kept.
