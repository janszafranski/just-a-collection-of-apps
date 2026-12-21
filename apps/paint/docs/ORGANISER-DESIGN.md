# The organiser mode — where it lives, before any of it is built

Jan decided the shape on JAN-793 on 19 December 2026: PhotoStack X8's organiser
is **a mode inside PAINTcanvas**, not a second application. One app, one
installer, JAN-220's build order unchanged. What is being built is section **L**
of `FEATURE-PARITY.md` beside this file; this note answers the five questions
that have to be settled before the first line of it, because each of them is
cheap now and expensive after there is a catalogue full of Jan's photos. A sixth
has since been added at the end — what the Map view's tiles come from — because
the register leaves that open rather than deciding it, and a choice the register
defers is a choice this note is where to record.

It is deliberately short. It is not a specification of the Library view — that
is the register's job, section by section.

## 1. Where the catalogue lives, and what is in it

**A SQLite database at `$XDG_DATA_HOME/justapps/paint/library.sqlite3`**
(`~/.local/share/justapps/paint/library.sqlite3` by default), through the
standard library's `sqlite3`.

*Why a database and not a JSON file.* Chapter 5 is five filters that compose,
chapter 3 is sorting and grouping over six different keys, and a smart album
(p. 29) is a saved search with AND/OR over date, format, name, tag, rating and a
map boundary. That is a `WHERE` clause. The alternative — one JSON file read into
memory and filtered in Python — is the thing that makes PhotoStack's own claim
("significantly faster than other photo managers") false on a collection the size
of Jan's, and it has no answer at all for "a photo imported later joins the smart
album by itself".

*Why `sqlite3` and not `QSqlDatabase`.* `QtSql` is a separate module plus a
driver plugin to ship and detect; `sqlite3` is in every Python this app can run
on. `install.sh` already works hard to keep the dependency list at PySide6,
Pillow and NumPy, with OpenCV and `rawpy` optional — the organiser must not add
a sixth.

*Why under `justapps/` and not in `QSettings`.* `QSettings` holds preferences —
window geometry, dock state, which mode you were last in. A catalogue of twenty
thousand photos is data. `~/.local/share/justapps/` is already where this suite
keeps data the apps share (`images/`, `frames/`, `recents.json`), so it is the
directory a backup of Jan's work already covers.

The schema, one table per noun, with the joins the filters need:

```sql
CREATE TABLE schema_version (v INTEGER NOT NULL);

CREATE TABLE folder (
  id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE,
  parent_id INTEGER REFERENCES folder(id),
  watched INTEGER NOT NULL DEFAULT 1);          -- ch. 2 p. 16

CREATE TABLE photo (
  id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE,
  folder_id INTEGER REFERENCES folder(id),
  added_at REAL,                                -- when it joined the Library, ch. 1 p. 6
  mtime REAL, size INTEGER, kind TEXT,          -- what the scanner compares
  width INTEGER, height INTEGER, duration REAL, -- duration: ch. 3 p. 34 sorts on it
  taken_at REAL, created_at REAL, modified_at REAL,   -- three dates, ch. 3 p. 34
  rating INTEGER NOT NULL DEFAULT 0,            -- ch. 3 p. 43, 0 = unrated
  quick INTEGER NOT NULL DEFAULT 0,             -- Quick-tag bits, ch. 3 p. 43
  genre TEXT,                                   -- Music Genre, ch. 3 p. 35 groups on it
  lat REAL, lon REAL,                           -- ch. 4 p. 54
  stack_id INTEGER, stack_top INTEGER NOT NULL DEFAULT 0,   -- ch. 3 p. 38
  caption TEXT, author TEXT, copyright TEXT,    -- the editable IPTC, ch. 3 p. 49
  camera_make TEXT, camera_model TEXT, iso INTEGER, focal_len REAL,
  exposure TEXT, aperture REAL, flash TEXT, white_balance TEXT);

CREATE TABLE album (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('album','smart','quick')),
  query TEXT);                                  -- JSON conditions, smart only
CREATE TABLE album_photo (
  album_id INTEGER NOT NULL REFERENCES album(id) ON DELETE CASCADE,
  photo_id INTEGER NOT NULL REFERENCES photo(id) ON DELETE CASCADE,
  PRIMARY KEY (album_id, photo_id));

CREATE TABLE tag (                              -- ch. 3 p. 42: any depth
  id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  parent_id INTEGER REFERENCES tag(id));
CREATE TABLE photo_tag (
  photo_id INTEGER NOT NULL REFERENCES photo(id) ON DELETE CASCADE,
  tag_id INTEGER NOT NULL REFERENCES tag(id) ON DELETE CASCADE,
  PRIMARY KEY (photo_id, tag_id));

CREATE TABLE boundary (                         -- ch. 4 p. 57
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, polygon TEXT NOT NULL);

CREATE TABLE edit (                             -- "lifelong edit history", p. 6
  id INTEGER PRIMARY KEY,
  photo_id INTEGER NOT NULL REFERENCES photo(id) ON DELETE CASCADE,
  at REAL NOT NULL, kind TEXT NOT NULL, params TEXT);

CREATE TABLE archive_run (                      -- "archive the collection", p. 6
  id INTEGER PRIMARY KEY, dest TEXT NOT NULL, at REAL NOT NULL,
  copied INTEGER NOT NULL DEFAULT 0, bytes INTEGER NOT NULL DEFAULT 0,
  complete INTEGER NOT NULL DEFAULT 0);         -- only a complete run is a watermark

CREATE INDEX photo_folder ON photo(folder_id);
CREATE INDEX photo_taken  ON photo(taken_at);
CREATE INDEX photo_rating ON photo(rating);
CREATE INDEX photo_stack  ON photo(stack_id);
CREATE INDEX photo_added  ON photo(added_at);
CREATE INDEX photo_tag_t  ON photo_tag(tag_id);
CREATE INDEX album_photo_a ON album_photo(album_id);
CREATE INDEX edit_photo ON edit(photo_id, at);
CREATE INDEX archive_run_dest ON archive_run(dest, at);
```

Two rules go with it, and both are there to be testable:

1. **The catalogue is a cache of the disk plus the facts only it holds.**
   Everything the scanner can re-derive — path, mtime, size, dimensions, EXIF —
   may be thrown away and rebuilt. Everything the *user* put there must not be,
   so ratings, tags, captions, authors, copyright and geo-tags are **also written
   back into the file's own EXIF/IPTC** wherever the format has a field. Chapter
   3 p. 49 says PhotoStack's metadata tab *is* EXIF and IPTC, and the forum's
   t699 is a user asking whether the tag hierarchy can be carried to a new PC;
   writing back is how that answer is yes even if the catalogue is lost.

   Rule 1's write-back landed on JAN-852, and three decisions in it are worth
   naming here because they are the sort a later card would otherwise have to
   rediscover from the code:

   * **A JPEG is rewritten segment by segment, never re-encoded.**
     `_rewrite_jpeg` replaces the APP1 (Exif) and APP13 (Photoshop/IPTC)
     segments and copies the entropy-coded scan across byte for byte. Loading a
     photo into Pillow and saving it again recompresses it, which is a visible
     and *cumulative* loss every time somebody corrects a caption. The suite
     compares the bytes from `SOS` on, either side of a write.
   * **The modification time is put back.** A caption is not the photo being
     modified: the pixels did not change, so the shared thumbnail's
     `Thumb::MTime` (part 2) is still true and *File Modified Date* should not
     jump to today because somebody fixed a name. The one exception is a write
     that *is* a change to File Modified Date.
   * **File Creation Date lives in EXIF's `DateTimeDigitized`.** Linux has no
     settable creation stamp — `st_ctime` is the inode's change time and the
     kernel moves it on every write — so p. 45's change to it could not stick
     anywhere but the file's own tag. `read_metadata` prefers that tag and falls
     back to the stat, which is also why the same read is where the honesty of
     "the change is permanent" is tested: throw the catalogue away, rescan, and
     the date is still there.

   Where the format has no field, nothing is invented. PNG carries EXIF in an
   `eXIf` chunk and has nowhere at all for IPTC; a BMP has neither, and the
   panel greys the six out rather than taking an edit the file could not hold.
   `write_metadata` reports what reached the disk and what the format could not
   keep, so "it writes the file" never quietly becomes false.
2. **`schema_version` from the first commit.** A migration path that exists
   before there is anything to migrate costs one table and one `if`; added later
   it costs somebody's photo library.

Rule 2 earned itself on JAN-856, three cards after it was written, and again on
JAN-851. The schema above is **version 3**; version 1 shipped on JAN-848 and had
neither `photo.added_at` nor `archive_run`, both of which chapter 1's *archive
the collection* (p. 6) needs, and version 3 added `photo.genre` for the ninth of
the keys *Grouping photos* (p. 35) bands the grid by. So `organiser.MIGRATIONS`
holds a block per version and `Catalogue._migrate` walks forward one at a time,
each in its own transaction — and a catalogue Jan's machine already wrote gains
the column and the table on next open rather than having to be thrown away. That
walk is a *chain* and not a special case for the newest build, which is what the
suite measures: it takes a current catalogue back to version 1 and requires one
open to bring it all the way forward. Three of the columns there are worth their
own sentence:

* **`photo.added_at` is a fact only the catalogue holds**, like the rating, so
  it is set on insert and never on refresh. It is what makes "just new photos
  added since your last back up" answerable at all: `created_at` is `st_ctime`,
  a fact about the disk, and a file copied off a card last night is not a photo
  that joined the Library last night.
* **`archive_run` is kept per destination, and only a complete run counts.** A
  watermark taken from an interrupted run, or from one that could not write a
  copy, would make the photos it never reached older than the watermark for
  ever after and so back them up never. The incremental selection narrows which
  photos are *looked at*; what is copied is then decided by comparing each one
  with the copy already at the destination, which is what makes leaving the
  watermark alone cheap rather than expensive. Restoring a copy deleted off the
  drive is the whole-collection run — the other half of the guide's sentence.
* **`photo.genre` is there because the guide groups on it, and nothing fills it
  in yet.** *Grouping photos* lists Music Genre among its nine keys, so the key
  exists and bands the grid the moment a row carries one; what does not exist is
  a reader to set it, because `PHOTO_SUFFIXES` admits no audio file to the
  Library and Pillow would have nothing to say about one if it did. A column
  with a setter and no scanner is the honest shape of that: the band is real and
  tested, and the gap is named rather than hidden behind an empty group.

No thumbnail blobs in the database — that is the next question, and it has a
better answer than a BLOB column.

## 2. How thumbnails are cached

**The freedesktop Thumbnail Managing Standard**, which the rest of Jan's desktop
already implements: `$XDG_CACHE_HOME/thumbnails/normal/<md5 of the file:// URI>.png`
at 128 px and `large/` at 256 px, each carrying `Thumb::URI` and `Thumb::MTime`
PNG text chunks, and a thumbnail is stale exactly when its `Thumb::MTime` does
not match the file's.

*Why the shared cache rather than our own directory.* A thumbnail the file
manager has already rendered is one this app does not render, and one this app
renders is one the file manager then gets for free. Jan's machine is 8 cores and
16 GB shared with his browser; the cheapest work is work somebody else did.

*Why two sizes are enough.* The magnification slider (ch. 3 p. 23) scales the
256 px `large` thumbnail down for everything below 256 px, and only above that
does the grid read the original. The maximised view (double-click, p. 23) reads
the original always.

*Where the work happens.* A `QThreadPool` owned by the organiser view, with a
bounded queue, decoding with Pillow — which is already a dependency, and which
reads the EXIF orientation tag the grid needs to show a portrait shot the right
way up. Qt does nothing but blit the result, and the GUI thread never decodes.
In memory, a bounded `QPixmapCache` in front of the disk cache, so scrolling back
up a long grid does not re-read PNGs.

*What makes this testable without a window.* Generating and validating a
thumbnail is a function of a path and a size; the stale check is a function of
two numbers. The register's cases for this box touch no Qt.

## 3. How watched folders are noticed

Two mechanisms, and the note has to be explicit about why one is not enough.

**A rescan is the source of truth.** On entering the organiser, and on demand,
every watched folder is walked and each file's `(path, mtime, size)` compared
with its catalogue row: new rows inserted, changed rows refreshed, missing rows
removed. Batched, one transaction per batch, on the same thread pool as the
thumbnails, and *interruptible* — which is the direct answer to the forum's t269,
a PhotoStack that would not shut down and held a quarter of a CPU while the
window was already gone. The pool is owned by the window and joined on close.

**A `QFileSystemWatcher` makes "as soon as they appear" true while the app is
open** (that is the guide's promise, ch. 2 p. 16), and nothing more, because:

* it does not recurse — one watch per directory, not per tree;
* each directory costs an inotify watch out of a per-user pool shared with every
  other watcher on the desktop — `fs.inotify.max_user_watches`, measured at
  524,288 on this machine but set per distribution and far lower on some — and
  the failure when that pool runs out is silent: the watch is simply not added,
  and the app stops noticing anything without saying so;
* it reports nothing that happened while the app was closed.

So the watcher subscribes to the watched roots plus the directories currently on
screen, and a `directoryChanged` signal triggers a scan **of that one directory**,
not of the tree. Everything else arrives at the next rescan. The register asks
for both halves separately — a file added while the app is open, and a file added
while it was closed — because they are two mechanisms and a test of one is not
evidence for the other.

## 4. How the two modes share one process

`Main`'s central widget becomes a **`QStackedWidget`**: index 0 is the existing
canvas scroll area, index 1 is the organiser. One window, one menu bar, one
geometry, one theme.

* A single `Main._set_mode('edit'|'organise')` flips the stack, hides the
  editor's docks (Layers, Colour, Info, History) and shows the organiser's
  (Organize, Metadata), and swaps the two mode-specific menus. Everything else on
  the menu bar — File, Edit, View, Help — stays put.
* The mode is a `QSettings` key, so the app reopens where you left it, and the
  Startup Assistant gains a *Browse your photos* entry beside the existing ones.
* **Chapter 6's hand-off becomes a method call.** `OrganiserView` asks
  `Main.open_in_editor(path)`, which opens the document and sets the mode;
  coming back is `_set_mode('organise')`, and the organiser invalidates that
  photo's thumbnail when the editor saves. No second process, no file-type
  registration, no waiting on another program — which is the entire reason the
  section disappears from the register as a hand-off and reappears as a mode
  switch.
* The View ▸ Appearance override and the theme watcher (**A**) are
  window-level and need no change at all.

*Why not a second top-level window.* Two windows is two geometries, two dock
states and two appearance overrides to keep in step, and JAN-742 has already
pinned per-window layout memory ("a panel you closed stays closed, and the
flyout keeps your width") in all five apps — a second window would need its own
copy of all of it, and the first bug would be the two disagreeing.

## 5. Which file: beside `paint.py`, not in it

**`apps/paint/organiser.py`**, imported by `paint.py`, with its own
`install -Dm644` line in `apps/paint/install.sh`. That is one app and one
installer — AC 5 of JAN-829, JAN-220 untouched — and it is the collection's
existing pattern: `pagecreator.py` already imports `page_templates.py` and
`page_assets.py`, both installed exactly that way. It is three files and three
such lines since JAN-893, on the rule at the foot of this part; `organiser.py`
is still the only name anything outside the organiser says.

Three reasons, in the order they matter:

1. **Nothing in the organiser is about the open document.** `paint.py` is 18,734
   lines on `183be30` — the card quoted 14,361 at `307d232`, and phases 1–9
   landed in between — and what makes a file that size navigable is that
   everything in it is about one picture: layers, a compositor, adjustments,
   filters, tools. A catalogue, a `stat` scanner, a thumbnail cache and a grid of
   twenty thousand files share none of that.
2. **The catalogue and the scanner must be testable without a window.**
   `test_parity.py` builds the real `Main` for the chrome cases, which costs an
   offscreen Qt application per case. Most of the organiser's register lines are
   about SQL, `stat` and EXIF; those cases should `import organiser` and touch no
   Qt, which is far easier across a module boundary than inside a file that
   imports PySide6 at the top.
3. **It keeps the mode switch honest.** If the organiser can only reach the
   editor through `Main`'s public methods — `open_in_editor`, `_set_mode` — then
   "an organiser mode in one process" cannot quietly rot into "the editor and the
   organiser share globals". A module boundary is the cheapest way to hold a
   decision in place.

What stays in `paint.py`: the `QStackedWidget`, `_set_mode`, the dock and menu
swap, the Startup Assistant entry, and `open_in_editor(path)`. That is the whole
of the editor's side of the contract, and it should be under a hundred lines.

If `organiser.py` passes roughly 3,000 lines it splits again on the same rule —
`organiser_store.py` for the catalogue and the scanner, `organiser_view.py` for
the grid and the tabs — and the installer gains one more line. The register's
cases stay in `test_parity.py` either way: `test_every_case_is_cited_and_every_citation_exists`
reads that file and that file only, and a second suite would put the organiser
outside the check that holds the register up.

### The split, as done on JAN-893

That threshold was passed during JAN-850 at roughly 3,900 lines and the split
was deferred four times — by JAN-850, JAN-851, JAN-852 and JAN-855 — each time
for the same good reason, that a move of whole sections in the same commit as
three new boxes buries the three boxes in a diff nobody can read. By the time it
was done the file was **11,164 lines**, and it was done on its own card with no
box ticked and no behaviour in it. What each deferral recorded as "the thing the
card that does it must get right" is kept below, in the past tense, because
those facts are still the reasons the seam is where it is.

**What landed.** Three files, all three installed by `apps/paint/install.sh`:

* **`organiser.py`**, 100 lines, is the name `paint.py` and `test_parity.py`
  still import. It binds every module-level name of both halves into its own
  namespace — private ones included, and by copying `vars()` rather than by
  listing, because a hand-maintained `__all__` is a third place to remember a
  name and `tools/check-all.py` globs its guards rather than listing them for
  exactly that reason. Not one call site in `paint.py` or `test_parity.py`
  changed, which is what kept this a move.
* **`organiser_store.py`**, ~5,550 lines: the catalogue, the scanner, what the
  user puts on a photo, the keyword and EXIF readers, the EXIF/IPTC writer and
  the JPEG segment rewriter, Import and Include, folders and albums, the date
  changes, deleting, geo-tagging, the archive, the edit history, sharing without
  its window, the two Qt-shaped scanner pieces, and the thumbnail cache on disk.
* **`organiser_view.py`**, ~5,690 lines: the Library's arithmetic, the map's
  arithmetic, and the eleven widget classes behind `__getattr__`.

**The dependency runs one way.** `organiser_view` imports `organiser_store` by
name and `organiser_store` imports nothing of the view, which is the property
the whole arrangement is for and the only one a later card can break by
accident. Two leaves had to move to get it: `human_size`, because the metadata
panel's *File Size* row reads it as well as the grid's detail lines, and
`GROUP_EMPTY`, because `day_label` reads its `'date'` entry. Both went to the
**store**, away from the neighbours they read best beside, and both say so in a
comment where they now are. They are the whole of the diff that is not a move.

**The thumbnail cache went to the store**, not to the view as the deferral notes
assumed. It is a function of a path and a size, it touches no Qt, and
`delete_photos` and the editor's `Main._write` both call `invalidate_thumbnail`
— so putting it with the grid that draws from it would have made the store
import the view, which is the one circle this part exists to prevent. The
*in-memory* half, `ThumbnailLoader` and its `QPixmapCache`, is Qt and is in the
view where it belongs.

**And `mock.patch.object(organiser, …)` still means what it meant.** This is the
one hazard none of the four deferrals saw. A re-exported name has more than one
binding — `email_photos` is defined in the store, imported by name into the view
so `ShareDialog.share` can call it, and copied into `organiser` — so patching
the copy would have left the dialog calling the original, and the case would
have passed or failed having proved nothing. `organiser.py` therefore writes a
set attribute through to every half that holds the name. Three cases rest on it
(`_free_name`, `email_photos` and `shutil`); the mechanism is in the shim so the
fourth does not have to know.

**What the rule now says about the halves.** Both are over 3,000 lines, so on its
own terms this rule points at a further split. It should not be taken on the
strength of the line count alone: the next seam that is a *move* rather than a
rewrite is the map, which is a self-contained `organiser_map.py` of about 400
lines of arithmetic plus `TileLoader`, `MapCanvas` and `MapView`, and the one
after it is the sharing half. Neither is owed until a card has a reason beyond
arithmetic, and the four deferrals above are the record of what happens when one
is taken for its own sake while other cards are open on the file.

**The four things the deferrals said to get right, and how they were.**
`SCHEMA_SQL`, `SCHEMA_VERSION` and `catalogue_path` are reachable off
`organiser` by name, with 108 of the names `paint.py` and `test_parity.py` use
checked explicitly. The no-Qt probe passes for all three modules, not just the
one it drives. The file-writing half went to the store whole, as the JAN-852
note asked. And the SQLite functions below stayed with their queries, which is
the next paragraph.

**Three functions are registered on the SQLite connection** — `basename`,
`localday` and `casefold` — and each of them is the *Python* answer to a question
SQL would answer differently:

* `basename` because the `rtrim`/`replace` idiom misreads a path whose
  directory name repeats inside it;
* `localday` because `date(…, 'unixepoch', 'localtime')` reads the zone database
  separately from `time.localtime`, and chapter 5's *Date taken* category (p. 63)
  and the grid's Date Taken bands (p. 35) must cut a day in the same place or a
  shot taken at half past eleven at night lands under two different dates;
* `casefold` because SQL `LIKE` folds ASCII only, and p. 5's smart search has to
  find `Café` from `café`.

They are registered in `Catalogue.__init__` and spent in SQL strings a long way
from it, so a split that moved the connection and left a query behind — or the
reverse — would have failed as a bare `no such function` at the moment somebody
filtered by date. `local_day` in particular has **three** callers across the two
halves: the SQL in `dates_present`, the filter in `filter_rows`, and
`group_title` in the view's row shaping. It is defined in `organiser_store.py`
beside the connection that registers it and imported by name into
`organiser_view.py`, so all three read the same function.

JAN-854 added a **fourth** registered function, `inside_boundary`, on exactly
the same footing and with exactly the same hazard: it is registered in
`Catalogue.__init__` and spent in a SQL string built by `_boundary_condition`,
which is in the smart-album section a long way above. Both are in the store,
together with the polygon geometry they stand on — `close_polygon`,
`point_in_polygon` and the ring cache — because a smart album's `WHERE` clause
needs it and a map does not. The Map *view's* maths (`project`, `tiles_for`,
`map_pins`, `graticule_lines`, `fit_bounds`) went with the Library view's layout
arithmetic instead: it is read by `MapCanvas` and by the register's cases and by
nothing else.

JAN-855 — chapter 7's sharing — took the file to roughly **8,700**, and gave the
split a clean seam along with a fourth thing to get right. The sharing half is
self-contained: `share_items`, the watermarker, `share_export`, the two halves
of the email hand-off and `pan_source_rect` read nothing of the catalogue beyond
`album_photos` and `quick_album`, so they could have gone either way — and they
went with the **store**, because `share_export` is the third function in the
organiser that writes a photo to disk and it is written to the same two rules
`develop` and `archive` are (`_free_name`, then `.part` and `os.replace`), which
a reader checking one of the three should find beside the other two.

And one decision in the sharing half is worth naming here, because it is the
sort a later card would otherwise re-derive wrongly. **The watermarker is a port
of WEBcreator's, not a second design.** JAN-677 found that WEBcreator's had been
silently dropped by a refactor and put back, and the lesson was that nobody
could tell there was only meant to be one; so the port keeps its promise (a
*new* image, the input never mutated), its corner/centre/tile positions, its
opacity-and-scale pair and its "too small to be a photograph" guard, and says so
in its own comment block. What it could not keep is the mechanism —
WEBcreator's is `QImage`/`QPainter` and resolves its logo out of `site['assets']`
— so it is Pillow here, for part 5's reason above. The *one* place a `QImage`
meets it is Share ▸ Print, and `OrganiserView._stamp` makes the round trip
through Pillow rather than growing a second implementation: three lines against
the exact failure JAN-677 is a card about.

There are **eleven** widget classes behind `__getattr__`: `ThumbnailLoader`,
`LibraryGrid`, `MetadataPanel`, `Slideshow`, `ShareDialog`, JAN-854's
`TileLoader`, `MapCanvas` and `MapView`, JAN-864's `ImportGrid` and
`ImportDialog`, and `OrganiserView` over all of them. They are in
`organiser_view.py` now, and `organiser.py` resolves them one module further
along — the lazy half of the re-export, so that importing the organiser still
needs no Qt.

## 6. What the map is drawn on — the tile source, decided on JAN-854

This was not one of the five. It became a sixth because the register declines
the guide's map *as written* and leaves the box open over "a tile source that
does not" need a key or terms, which is a decision somebody has to take and
write down rather than a thing to pick in a paint handler. JAN-854's card said:
pick it, write the choice down, and raise it only if it is a decision Jan has to
take. It is not, and this section is why.

**PAINTcanvas ships with no tile source configured.** The Map view opens on a
latitude/longitude **graticule** this app draws itself, in the window's own
palette, and the pins, the panning, the zoom, the drag-to-place, the pin bubble
and the Photos pane work over it exactly as they would over photographs of the
ground.

*Why that is the default and not a fallback.* The question the Map view answers
is *where were these photos taken, relative to each other and to a coordinate*,
and a labelled grid answers it. What tiles add is recognising the coastline,
which is worth having and is not worth a key, an account, a terms-of-service
this app accepts on Jan's behalf, or a feature that stops working on a train.
A default of "nothing is fetched" also means the Map view cannot leak which
photographs somebody is looking at to a tile server, which is a thing to decide
on purpose rather than by importing a widget.

*How a source is turned on.* `organiser.MAP_TYPES` is the *map type* control
p. 53 names, and it has three entries: **No Map (grid)**, the default; **Street
Map**, OpenStreetMap's standard layer, which needs no key and no account —
choosing it is the user's own acceptance of its tile usage policy, and when it
is on the canvas draws the attribution the policy asks for and every request
carries `TILE_USER_AGENT`, an identifying User-Agent, without which the service
refuses outright; and **Custom Tiles…**, any `{z}/{x}/{y}` template out of the
`map/tiles` setting or `PAINT_MAP_TILES`. A tile is fetched once, through
`urllib` — no sixth dependency — onto `$XDG_CACHE_HOME/justapps/paint/tiles/`,
keyed by a digest of the template so two sources never overwrite each other, and
a fetch that fails is remembered as failed so panning over a hole does not
re-ask on every repaint.

*Why `file://` matters more than it looks.* `fetch_tile` goes through
`urllib.request`, so a template may be a `file://` one — a directory of tiles on
a drive. That is the wholly offline map for somebody who wants real ground under
the pins and no network at all, and it is also what makes the register's tile
case real evidence: the fetcher, the disk cache and the painter under test are
the shipping ones, and the suite touches no network.

*What stays declined.* Street View. It needs an account, and unlike tiles there
is no keyless equivalent to put in its place, so there is nothing to leave the
box open over.

*Why this is not a question for Jan.* The default takes on no key, no terms, no
account and no network, so nothing here costs him money, data or a commitment he
would have to undo. Turning a source on is one click in the type toolbar and
reversible, and it is his to make when he wants ground under the pins — which is
a preference, not a fork in the build.

The projection is **Web Mercator** (EPSG:3857), because that is what every
`{z}/{x}/{y}` tile set on Earth is drawn in, a local one included. Everything
the canvas draws with — where a pin lands, which tiles a viewport covers, which
pins group into one, where a graticule line falls, what a drop means in degrees —
is a pure function above the Qt boundary in `organiser.py`, so the hard half of
this view is tested with no window and the painting is arithmetic somebody else
already checked. Two of those functions carry a decision worth naming here
because the obvious version of each is wrong: a pin is wrapped to the copy
nearest the **viewport** rather than nearest zero, or a view panned east loses
its pins off the left edge; and a *grouped* pin is not draggable, per p. 54,
which is `len(pin['paths']) == 1` and is decided in `map_pins` rather than in a
mouse handler.
