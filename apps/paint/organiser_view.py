#!/usr/bin/env python3
"""PAINTcanvas's organiser mode, half two — the Library, its map, and its widgets.

Part 5 of ``docs/ORGANISER-DESIGN.md`` splits the organiser on one rule, and
this is the far side of it: everything that exists to *draw* the Library.
``organiser_store.py`` is the catalogue, the scanner and the files; this module
imports it and is never imported by it, so the dependency runs one way and the
circle the note's part 5 warns about cannot form.

Three layers, in the order they are built on each other:

* **The arithmetic** — where a thumbnail lands, how big it is drawn inside its
  cell, which cells a rubber band covers, what a page of Page Down is, which
  rows survive chapter 5's filters, how they sort and which band each falls
  under. All of it is a function of numbers and a catalogue row, so the
  register's cases for the grid run on a machine with no window system at all.
* **The map's arithmetic** (chapter 4, p. 53) — the Mercator projection, the
  tile list for a viewport, the tile cache and the pin clustering. The geometry
  a *boundary* is made of is in ``organiser_store.py`` instead, because a smart
  album's ``WHERE`` clause needs it and a map does not.
* **The widgets**, which are the only Qt in either half and are built on first
  use rather than defined at import — so ``import organiser_view`` still works
  on a machine with no PySide6, and the arithmetic above is testable without a
  window. ``organiser.OrganiserView`` resolves through the module
  ``__getattr__`` at the foot of this file, so nothing that uses them has to
  know.

The widgets are deliberately thin. Every number they draw with is one of the
functions above, so the hard half of this view is tested without a window and
the painting is arithmetic somebody else already checked.
"""

import contextlib
import hashlib
import json
import math
import os
import tempfile
import threading
import time

from organiser_store import (
    CONDITION_FIELDS, Catalogue, DATE_FIELDS, GROUP_EMPTY, ImportSelection,
    ImportSource, LARGE_PX, METADATA_FIELDS, METADATA_GROUPS, QUICK_TAGS,
    RATING_MAX, SHARE_METHODS, SHARE_SCOPES, SLIDE_SECONDS, THUMB_SIZES,
    TRANSFER_OPTIONS, WATERMARK_DEFAULTS, _EDITOR_HINTS, _as_timestamp,
    album_from_quick, album_from_selection, apply_watermarks, cache_dir_root,
    clear_geotag, create_folder, data_dir, day_label, default_share_dir,
    delete_photos, email_available, email_photos, ensure_thumbnail, human_size,
    import_photos, import_sources, include_folder, invalidate_thumbnail,
    local_day, metadata_panel, move_photos, pan_source_rect, photo_candidates,
    quick_tag_title, raw_metadata, remove_folder, rename_folder, set_geotag,
    set_metadata, set_quick, set_time, share_export, share_items, share_preset,
    share_presets, shift_time, watermarks_available)

# --------------------------------------------------------------------------
# The Library's arithmetic — guide ch. 3, pp. 22-34, with no Qt in it
# --------------------------------------------------------------------------
# Where a thumbnail lands, how big it is drawn, which cells a rubber band
# covers, what a page of Page Down is, which fields are written on a thumbnail
# and which badges it carries are all functions of numbers and a catalogue row.
# They are here, at module scope, rather than inside the widgets below, for the
# same reason the catalogue is: a case that asks "does the magnification slider
# keep the aspect ratio" should be able to ask it without a window, and a widget
# whose geometry is a pure function is a widget whose painting is a formality.

#: The magnification slider's range (guide p. 23), in pixels on a cell's edge.
#: 64 is four columns of contact sheet on a narrow window; 512 is two per row
#: and is where the grid stops reading `large` and reads the original.
ZOOM_MIN, ZOOM_MAX, ZOOM_STEP = 64, 512, 32

#: Gap between cells and the height of a group's grey title bar (p. 35).
CELL_GAP, BAND_HEAD = 8, 22

#: How much of a cell the caption takes when View ▸ Photo Details is on.
DETAIL_LINE = 13


def clamp_zoom(px):
    return max(ZOOM_MIN, min(ZOOM_MAX, int(px)))


def fit_within(width, height, box):
    """``(w, h)`` of a ``width × height`` photo drawn inside a ``box`` square.

    The whole of *"keeps each thumbnail's aspect ratio"* (p. 23). Never zero and
    never larger than the box on either edge, so a 4000 × 3 panorama in a 64 px
    cell is 64 × 1 rather than 64 × 0 and disappearing.
    """
    if not width or not height or width <= 0 or height <= 0:
        return (box, box)
    scale = box / float(max(width, height))
    return (max(1, int(round(width * scale))), max(1, int(round(height * scale))))


def thumbnail_size_for(cell):
    """Which cached size a cell of this many pixels should read (note part 2).

    ``large`` is scaled down for everything up to 256 px, and only above that
    does the grid read the original — which is why two cached sizes are enough.
    """
    return 'large' if cell <= LARGE_PX else None


def grid_columns(viewport_width, cell, gap=CELL_GAP):
    """How many cells fit across. At least one, however narrow the window."""
    return max(1, int((max(0, viewport_width) - gap) // (cell + gap)) or 1)


def cell_height(cell, detail_count=0):
    """A cell is square, plus a caption strip per detail that is switched on."""
    return cell + DETAIL_LINE * max(0, int(detail_count))


def library_layout(bands, columns, cell, detail_count=0, gap=CELL_GAP,
                   head=BAND_HEAD, collapsed=()):
    """Lay the grid out. ``bands`` is ``[(title, [photo index, …]), …]``.

    Returns ``(cells, heads, height)``: ``cells`` maps a photo's index to its
    ``(x, y, w, h)``, ``heads`` is one ``(x, y, w, h)`` per *titled* band — the
    grey title bar p. 35 describes and p. 24 says a double-click on selects the
    band — and ``height`` is what the scrolled widget has to be.

    A band with no title (the ungrouped Library is one band called ``None``)
    gets no bar and no gap for one, so grouping off is an ordinary grid.

    *collapsed* is the band *titles* that are rolled up (p. 35). A collapsed
    band keeps its title bar — that is what you click to get it back — and
    contributes no cells and no height beyond the bar. Titles and not indices,
    because the bands are rebuilt on every relayout and a band's position in the
    list changes the moment a photo is rated; its name does not.
    """
    ch = cell_height(cell, detail_count)
    collapsed = set(collapsed)
    cells, heads, y = {}, [], gap
    width = columns * (cell + gap) + gap
    for title, members in bands:
        if title is not None:
            heads.append((gap, y, width - 2 * gap, head))
            y += head + gap
            if title in collapsed:
                continue
        for n, index in enumerate(members):
            row, col = divmod(n, columns)
            cells[index] = (gap + col * (cell + gap), y + row * (ch + gap), cell, ch)
        if members:
            y += ((len(members) + columns - 1) // columns) * (ch + gap)
    return cells, heads, max(y, gap)


def rows_per_page(viewport_height, cell, detail_count=0, gap=CELL_GAP):
    """A Page Down (p. 23) is a viewport's worth of rows, and never nought."""
    ch = cell_height(cell, detail_count) + gap
    return max(1, int(max(0, viewport_height) // ch))


def rects_touching(band, rects):
    """Which of ``rects`` a rubber band ``(x, y, w, h)`` covers (p. 24).

    *Covers* is intersection and not containment: PhotoStack's rubber band
    takes in a thumbnail the band clips the corner of, and a band that had to
    enclose a whole 256 px cell would select nothing on a first short drag.
    """
    bx, by, bw, bh = band
    bx2, by2 = bx + bw, by + bh
    out = []
    for index, (x, y, w, h) in rects.items():
        if x < bx2 and bx < x + w and y < by2 and by < y + h:
            out.append(index)
    return sorted(out)


def rect_at(point, rects):
    """Which rect contains ``(x, y)``, or ``None``."""
    px, py = point
    for index, (x, y, w, h) in rects.items():
        if x <= px < x + w and y <= py < y + h:
            return index
    return None


# -- View ▸ Photo Details, p. 32 -------------------------------------------

#: The details the guide lists, in its order, with the key each is toggled by.
#: *All* is not in here; it is the menu's own entry and sets every one of them.
DETAIL_FIELDS = (
    ('rating', 'Rating'),
    ('date_taken', 'Date Taken'),
    ('time_taken', 'Time Taken'),
    ('name', 'File Name'),
    ('size', 'File Size'),
    ('dimensions', 'Dimensions'),
    ('camera', 'Camera'),
    ('tags', 'Tags'),
)
DETAIL_KEYS = tuple(k for k, _ in DETAIL_FIELDS)


def _stamp(row):
    taken = row.get('taken_at') or row.get('modified_at')
    return time.localtime(taken) if taken else None


def detail_lines(row, details):
    """The lines View ▸ Photo Details writes on one thumbnail.

    One line per detail that is switched on, in the guide's order, and a detail
    the file has nothing to say about still gets its line — a grid where some
    thumbnails are a line taller than their neighbours is a grid that jumps
    about as you scroll.
    """
    when = _stamp(row)
    out = []
    for key in DETAIL_KEYS:
        if key not in details:
            continue
        if key == 'rating':
            stars = int(row.get('rating') or 0)
            out.append('★' * stars + '☆' * (5 - stars))
        elif key == 'date_taken':
            out.append(time.strftime('%d/%m/%Y', when) if when else '—')
        elif key == 'time_taken':
            out.append(time.strftime('%H:%M', when) if when else '—')
        elif key == 'name':
            out.append(os.path.basename(row.get('path') or ''))
        elif key == 'size':
            out.append(human_size(row.get('size')))
        elif key == 'dimensions':
            w, h = row.get('width'), row.get('height')
            out.append('%d × %d' % (w, h) if w and h else '—')
        elif key == 'camera':
            out.append(' '.join(x for x in (row.get('camera_make'),
                                            row.get('camera_model')) if x) or '—')
        elif key == 'tags':
            out.append(', '.join(row.get('tags') or ()) or '—')
    return out


# -- the overlay badges, p. 32 ---------------------------------------------

#: The five the guide names, in its order, with the glyph each is drawn as and
#: what it means. The facts behind them are set by the cards that own them —
#: tagging (p. 40), albums (p. 25), geo-tagging (p. 54), Develop view, the Quick
#: album (p. 28) — and read here through `Catalogue.library_rows`. This card
#: builds the mechanism; the badges light up as those cards land.
BADGES = (
    ('tagged', '🏷', 'Tagged'),
    ('album', '❏', 'In an album'),
    ('geotagged', '📍', 'Geo-tagged — click to show on the map'),
    ('edited', '✎', 'Edited in Develop view'),
    ('quick', '★', 'In the Quick album'),
)
BADGE_KEYS = tuple(k for k, _, _ in BADGES)


def badges_for(row):
    """Which badges this photo carries, in the guide's order.

    The row's own columns and nothing else, so the five are five independent
    facts and a case can turn one on without touching the other four.
    """
    present = {
        'tagged': bool(row.get('tagged')) or bool(row.get('tags')),
        'album': bool(row.get('in_album')),
        'geotagged': bool(row.get('geotagged'))
                     or (row.get('lat') is not None and row.get('lon') is not None),
        'edited': bool(row.get('edited')),
        # ``in_quick`` and *not* ``photo.quick``: they are two different things
        # with confusingly similar names. ``in_quick`` is membership of the
        # Quick *album* (p. 28), which is what this badge reports;
        # ``photo.quick`` holds the Quick *tag* bits (p. 43), Flagged and
        # Rejected. Reading both lit the Quick-album badge on every flagged
        # photo — harmless while nothing set the bits, and wrong the moment
        # JAN-851 did.
        'quick': bool(row.get('in_quick')),
    }
    return tuple(k for k in BADGE_KEYS if present[k])


# -- Filtering, guide ch. 5 pp. 61-66, and the smart search of p. 5 ---------
#
# Five sections and one mechanism: a node clicked on the Organize tab narrows
# the Library to it, several nodes take several, and **the filters compose**
# (p. 5, "combine search criteria as filters for fine control"). So the view
# does not keep five booleans; it keeps one :data:`filters` mapping of
# ``category → keys``, and this is the function that spends it.
#
# **Two rules, and they are different rules.** Across categories the filter set
# is an *intersection*: an album and a rating together is the photos that are in
# the album **and** at that rating, not the last node clicked and not the union.
# Within one category it is a *union*, because several keys in one category is
# what Ctrl-clicking two albums means, and a Library narrowed to "in both
# albums" by clicking two of them is nobody's reading of the gesture. `L-28` is
# a box of its own precisely because the chapter asserts composition and no
# section demonstrates it.
#
# **Why it filters rows and does not build a WHERE clause.** The Library is
# already in memory — :meth:`Catalogue.library_rows` is the one query the grid
# refreshes from, and it carries the tags, the tag paths and the albums the
# bands need. A second query per filter would be a second round trip on every
# click to say something the rows can already answer; what *does* go to SQL is
# the two questions a row cannot answer about itself, which are album
# membership (a smart album is a saved search and must be re-evaluated) and the
# tag *branch* (a photo tagged ``Places/Harbour`` is a photo in ``Places``).
# Chapter 5's own claim about speed is a claim about the catalogue, and the
# catalogue is what answers those two.

#: ``category: label`` — the five the chapter gives a section each, plus the
#: Quick tags, which p. 64 folds into *Filter by tag* and which are a group of
#: their own on the tab because their nodes are states rather than things.
FILTER_FIELDS = (
    ('folder', 'Folder'),
    ('album', 'Album'),
    ('date', 'Date taken'),
    ('tag', 'Tag'),
    ('quick', 'Quick tag'),
    ('rating', 'Rating'),
)
FILTER_CATEGORIES = tuple(k for k, _ in FILTER_FIELDS)
FILTER_LABELS = dict(FILTER_FIELDS)

#: The four nodes p. 64's Quick tag filter offers: each bit's *on* state and its
#: *off* state, as ``key: (bit, wanted)``. ``not-flagged`` is a filter and not
#: the absence of one, which is why the off labels live in :data:`QUICK_TAGS`
#: beside the bits rather than in whichever panel needed them first.
QUICK_FILTERS = tuple(
    pair for key, bit, on, off in QUICK_TAGS
    for pair in ((key, bit, True, on), ('not-' + key, bit, False, off)))
QUICK_FILTER_KEYS = tuple(k for k, _, _, _ in QUICK_FILTERS)
QUICK_FILTER_BITS = {k: (bit, want) for k, bit, want, _ in QUICK_FILTERS}
QUICK_FILTER_LABELS = {k: label for k, _, _, label in QUICK_FILTERS}

#: The key that means *the bucket with nothing in that field* — p. 64's **Not
#: tagged**, which the guide sells as how you tell a processed photo from an
#: unprocessed one, and p. 63's *No date*. ``None`` and not a string, so it
#: cannot collide with a tag id or a day.
FILTER_NONE = None


def filter_rows(catalogue, rows, filters=None, search=None):
    """Chapter 5's filters over *rows*, composed. A new list.

    *filters* is ``{category: (key, …)}`` over :data:`FILTER_CATEGORIES`; a
    category present with no keys filters nothing. *search* is p. 5's keyword
    box, applied last because it is the one condition that goes to SQL.

    What a key is, per category:

    * ``folder`` — a folder path, matching that folder **and everything under
      it**, which is p. 62 read against p. 21's real hierarchy: clicking
      *Holiday* when *Holiday/Harbour* is inside it shows both.
    * ``album`` — an album id. A smart album is re-evaluated rather than read,
      so "smart albums filter identically" (p. 61) is true by construction and
      not by a second code path.
    * ``date`` — a :func:`local_day` key, or :data:`FILTER_NONE` for *No date*.
    * ``tag`` — a tag id, matching the **branch** under it, or
      :data:`FILTER_NONE` for *Not tagged*.
    * ``quick`` — one of :data:`QUICK_FILTER_KEYS`. These union within one *bit*
      and intersect across the two, which is the only reading of "the Quick tags
      in any combination" that is useful: *Flagged* and *Not flagged* together
      is "either", and *Flagged* with *Not rejected* is both.
    * ``rating`` — ``0``–``5``, matched **exactly** and not "or better" (p. 66),
      with ``0`` the unrated bucket.
    """
    out = list(rows)
    for category, keys in (filters or {}).items():
        if category not in FILTER_CATEGORIES:
            raise ValueError('no such filter: %r' % (category,))
        keys = tuple(keys)
        if not keys:
            continue
        out = [r for r in out if _FILTER_MATCH[category](catalogue, r, keys)]
    if search:
        wanted = set(catalogue.search(search))
        out = [r for r in out if r['id'] in wanted]
    return out


def _folder_filter(_catalogue, row, keys):
    path = row.get('path') or ''
    return any(path == key or path.startswith(key.rstrip(os.sep) + os.sep)
               for key in keys)


def _album_filter(catalogue, row, keys):
    wanted = set()
    for key in keys:
        wanted.update(catalogue.album_photo_ids(key))
    return row['id'] in wanted


def _date_filter(_catalogue, row, keys):
    return local_day(row.get('taken_at') or None) in set(keys)


def _tag_filter(catalogue, row, keys):
    if FILTER_NONE in keys and not (row.get('tags') or row.get('tagged')):
        return True
    wanted = set()
    for key in keys:
        if key is not FILTER_NONE:
            wanted.update(catalogue.photos_tagged(key))
    return row['id'] in wanted


def _quick_filter(_catalogue, row, keys):
    bits = int(row.get('quick') or 0)
    wanted = {}
    for key in keys:
        bit, want = QUICK_FILTER_BITS[key]
        wanted.setdefault(bit, set()).add(want)
    # Union within a bit, intersection across the two — see :func:`filter_rows`.
    return all(bool(bits & bit) in states for bit, states in wanted.items())


def _rating_filter(_catalogue, row, keys):
    return int(row.get('rating') or 0) in {int(k) for k in keys}


#: ``category: matcher`` — one per filter, taking ``(catalogue, row, keys)``. A
#: dict for the same reason :data:`CONDITION_SQL` is one: the Map view's
#: boundary filter is a key added here and nothing else changing.
_FILTER_MATCH = {
    'folder': _folder_filter,
    'album': _album_filter,
    'date': _date_filter,
    'tag': _tag_filter,
    'quick': _quick_filter,
    'rating': _rating_filter,
}


def prune_filters(catalogue, filters):
    """Drop filter keys whose thing has gone. ``(filters, dropped)``.

    A folder removed from the Library, an album deleted from another window, a
    tag the user has just deleted: the node is gone and the key cannot be
    matched. It is dropped rather than raising at a repaint, and dropped **key
    by key** rather than by clearing the set — a deleted album must not widen
    the Library back out past a rating the user also chose, which is what
    throwing the whole filter away would do.
    """
    out, dropped = {}, []
    for category, keys in (filters or {}).items():
        kept = []
        for key in keys:
            if _filter_key_lives(catalogue, category, key):
                kept.append(key)
            else:
                dropped.append((category, key))
        if kept:
            out[category] = tuple(kept)
    return (out, dropped)


def _filter_key_lives(catalogue, category, key):
    if category == 'album':
        return catalogue.album(key) is not None
    if category == 'tag':
        return key is FILTER_NONE or catalogue.tag(key) is not None
    if category == 'quick':
        return key in QUICK_FILTER_BITS
    if category == 'rating':
        return 0 <= int(key) <= RATING_MAX
    # A day is a day and a folder path is a prefix: neither needs a row to be
    # matched against, and a folder dropped from the Library whose files are
    # still on the disk is still a prefix the user can have clicked.
    return True


# -- Sorting photos, p. 34 -------------------------------------------------

#: View ▸ Sort By, with the guide's six criteria in the guide's own order, each
#: with the label the menu shows and the ``photo`` column it reads.
#:
#: **Three of the six are dates**, and that is the reason the schema keeps three
#: date columns rather than one: *Date Taken* is the EXIF the camera wrote,
#: *File Creation Date* is ``st_ctime``, and *File Modified Date* is
#: ``st_mtime``. They are three different facts and they genuinely disagree — a
#: photo shot in 2013, copied off a card last month and re-saved yesterday has a
#: different answer to each — so a Library that kept one of them could not offer
#: the other two sorts at all.
SORT_FIELDS = (
    ('taken', 'Date Taken', 'taken_at'),
    ('created', 'File Creation Date', 'created_at'),
    ('modified', 'File Modified Date', 'modified_at'),
    ('rating', 'Rating', 'rating'),
    ('name', 'File Name', 'path'),
    ('duration', 'Duration', 'duration'),
)
SORT_KEYS = tuple(k for k, _, _ in SORT_FIELDS)
SORT_COLUMNS = {k: c for k, _, c in SORT_FIELDS}

#: What the Library opens on. The file name, because it is the only one of the
#: six every photo is guaranteed to have an answer for.
SORT_DEFAULT = 'name'


def sort_value(row, key):
    """What one row sorts by under *key*.

    The file name sorts case-insensitively on the *basename*, because sorting a
    Library by name and getting it by directory is not what anybody asked for;
    everything else is the column.
    """
    if key == 'name':
        return os.path.basename(row.get('path') or '').lower()
    return row.get(SORT_COLUMNS[key])


def sort_rows(rows, key=SORT_DEFAULT, descending=False):
    """The guide's Sort By, ascending or descending (p. 34). A new list.

    Two decisions that the guide does not make and the code has to:

    * **A row with nothing to say sorts last, in both directions.** A photo with
      no EXIF date has no place on a timeline, and a video's duration on a JPEG
      is not nought — it is unknown. Sending the unknowns to the end of
      *descending* as well as of *ascending* keeps them out of the way of the
      answer rather than putting them at the top of it, which is what ``None``
      compared as a small number would do.
    * **Ties break on the path.** Six photos at three stars have an order
      whatever the sort says, and if it is not stated it is whatever SQLite
      happened to return. A grid that reshuffles its unrated half every refresh
      is a grid nobody can click twice.
    """
    if key not in SORT_COLUMNS:
        raise ValueError('no such sort: %r' % (key,))
    ordered = sorted(
        rows,
        key=lambda row: (os.path.basename(row.get('path') or '').lower(),
                         row.get('path') or ''))
    known = [r for r in ordered if sort_value(r, key) is not None]
    unknown = [r for r in ordered if sort_value(r, key) is None]
    known.sort(key=lambda row: sort_value(row, key), reverse=bool(descending))
    return known + unknown


# -- Grouping photos, p. 35 -------------------------------------------------

#: The nine the guide lists, in its order, with the label the menu shows. *None*
#: is the tenth entry on that menu and is ``None`` here rather than a key, and
#: *Auto* is an eleventh that resolves to one of these — see
#: :data:`AUTO_GROUP_FOR` for what it resolves against and why that lives here
#: rather than in the view.
GROUP_FIELDS = (
    ('album', 'Album'),
    ('folder', 'Folder'),
    ('date', 'Date Taken'),
    ('type', 'File Type'),
    ('rating', 'Rating'),
    ('tag', 'Tag'),
    ('quicktag', 'QuickTag'),
    ('genre', 'Music Genre'),
)
GROUP_KEYS = tuple(k for k, _ in GROUP_FIELDS)

#: *Auto* follows what is selected on the Organize tab (p. 35), and the tab's
#: selection is the ``(what, key)`` scope pair :meth:`OrganiserView.set_scope`
#: already keeps. So Auto is a lookup from one to the other, and it is a
#: constant here rather than a branch in the view because it is a statement
#: about the guide and not about a widget: choosing a folder bands by folder,
#: choosing an album bands by album, choosing a tag bands by tag, choosing a
#: rating bands by rating, and choosing nothing bands by nothing.
AUTO_GROUP_FOR = {'folder': 'folder', 'album': 'album', 'tag': 'tag',
                  'rating': 'rating'}


def group_titles(row, key):
    """Every band this row belongs under, which for two keys is more than one.

    A photo can be in several albums and carry several tags, and the guide bands
    the grid by album and by tag — so one photo is under each album it is in. It
    is listed in each rather than in the first, because a band called *Holiday*
    that is missing a photo in *Holiday* is simply wrong, and the alternative
    (one band per *combination*) is a grid with as many bands as photos.

    Quick tags go the other way and share one band naming both, because there
    are only three combinations of two bits and *Flagged, Rejected* reads
    better than a photo appearing twice. :func:`quick_tag_title` is where that
    choice is written down.
    """
    if key == 'album':
        return tuple(row.get('albums') or ()) or (GROUP_EMPTY['album'],)
    if key == 'tag':
        return tuple(row.get('tag_paths') or row.get('tags') or ()) \
            or (GROUP_EMPTY['tag'],)
    return (group_title(row, key),)


def group_title(row, key):
    """The single band title for the seven keys that have exactly one."""
    if key == 'folder':
        return (row.get('folder_path') or os.path.dirname(row.get('path') or '')
                or GROUP_EMPTY['folder'])
    if key == 'date':
        # ``taken_at`` only, and *not* ``_stamp``'s fall back to the modified
        # time. The key is called Date Taken and Sort By reads the same column
        # for it, so a photo with no EXIF date has to land in *No date* under
        # both — otherwise grouping and sorting by the one key disagree, and a
        # file with no EXIF gets banded under the day it was last written as
        # though that were when it was shot.
        # ``local_day`` and then ``day_label``, which is the same pair chapter
        # 5's *Date taken* category cuts its days with — so a band bar and a tab
        # node naming the same day cannot drift apart (p. 63).
        return day_label(local_day(row.get('taken_at') or None))
    if key == 'type':
        return (row.get('kind') or '?').upper()
    if key == 'quicktag':
        return quick_tag_title(row)
    if key == 'genre':
        return row.get('genre') or GROUP_EMPTY['genre']
    if key == 'rating':
        stars = int(row.get('rating') or 0)
        return '★' * stars if stars else GROUP_EMPTY['rating']
    raise ValueError('no such grouping: %r' % (key,))


def band_order(title, key, rows_at=()):
    """What a band sorts by, which is not always its title.

    Three of the keys would come out wrong sorted by the words on the bar, and
    the grid is explicitly orderable (p. 35: "ascending or descending"), so
    sorting the bands is the feature rather than an accident of ``dict`` order:

    * **Date Taken** reads ``dd/mm/yyyy``, which sorts 01/01/2014 before
      02/02/2013. Bands by date sort by the *timestamp* of the photos in them.
    * **Rating** reads ``★★★``, and whether three stars sort above four by
      string comparison is a question about a glyph. They sort by the number.
    * Every key's **empty band goes last**, whichever way the rest is pointing.
      *Not rated* is not a rating below one star; it is the absence of one, and
      it belongs at the end of the list rather than at the top of it.
    """
    empty = title == GROUP_EMPTY.get(key)
    if key == 'date':
        stamps = [r.get('taken_at') for r in rows_at]
        stamps = [s for s in stamps if s is not None]
        return (1 if empty else 0, min(stamps) if stamps else 0.0, title)
    if key == 'rating':
        return (1 if empty else 0, len(title), title)
    return (1 if empty else 0, 0, title.lower())


def group_bands(rows, key=None, descending=False):
    """``[(title, [index, …]), …]``. ``key=None`` is one untitled band.

    The bands are ordered by :func:`band_order` and reversed for *descending*,
    and the indices *within* a band keep the order ``rows`` arrived in — which
    is the Sort By the user chose. Grouping re-bands the grid; it does not
    re-sort inside the bands, and the two controls are separate on the guide's
    View menu for that reason.
    """
    if key is None:
        return [(None, list(range(len(rows))))]
    if key not in GROUP_KEYS:
        raise ValueError('no such grouping: %r' % (key,))
    bands = {}
    for index, row in enumerate(rows):
        for title in group_titles(row, key):
            bands.setdefault(title, []).append(index)
    if key == 'folder':
        bands = _folder_band_names(bands)
    ordered = sorted(bands.items(),
                     key=lambda pair: band_order(pair[0], key,
                                                 [rows[i] for i in pair[1]]))
    if descending:
        # The empty band stays at the end rather than being flipped to the
        # front: `band_order` puts it in its own leading rank, so the reverse is
        # taken over the bands that have an answer and that rank is re-appended.
        head = [b for b in ordered if b[0] != GROUP_EMPTY.get(key)]
        tail = [b for b in ordered if b[0] == GROUP_EMPTY.get(key)]
        ordered = list(reversed(head)) + tail
    return ordered


def _folder_band_names(bands):
    """A band is named by its folder, not by the path to it.

    "Harbour 2013" is what the title bar should say. Two folders with the same
    leaf name are a real case (2013/holiday and 2014/holiday), and they keep
    their full paths rather than being silently merged or indistinguishable.
    """
    paths = sorted(bands)
    leaves = [os.path.basename(p.rstrip(os.sep)) or p for p in paths]
    return {(path if leaves.count(leaf) > 1 else leaf): bands[path]
            for leaf, path in zip(leaves, paths)}


# -- Stacking photos, p. 38 -------------------------------------------------

def collapse_stacks(rows, expanded=()):
    """What the grid shows: a stack is one thumbnail unless it is expanded.

    "Several thumbnails collapsed to one" is a thing the *view* does to rows the
    catalogue hands over whole, so this is a filter over a row list and not a
    second query: a collapsed stack is its top row, carrying ``stack_size`` so
    the cell can say how many are behind it, and an expanded one is all of its
    members in the order they already had.

    A stack whose top is missing from *rows* — scoped out by a folder, filtered
    out by an album — shows its first remaining member rather than disappearing.
    A photo that is in the Library and matches the scope must appear somewhere,
    and "behind a thumbnail that is not on screen" is nowhere.
    """
    expanded = set(expanded)
    has_top = {r['stack_id'] for r in rows
               if r.get('stack_id') is not None and r.get('stack_top')}
    out, shown = [], set()
    for row in rows:
        stack_id = row.get('stack_id')
        if stack_id is None or stack_id in expanded:
            out.append(row)
            continue
        if stack_id in shown:
            continue
        if row.get('stack_top') or stack_id not in has_top:
            shown.add(stack_id)
            out.append(row)
    return out


def stacks_in(rows):
    """``{stack_id: [row, …]}`` over the rows given, in their own order."""
    out = {}
    for row in rows:
        if row.get('stack_id') is not None:
            out.setdefault(row['stack_id'], []).append(row)
    return out


def flyout_lines(row):
    """The hover flyout's text (p. 22): "the file's metadata", as it has it.

    Every field the Metadata tab will later make editable, minus the ones that
    are already written on the thumbnail by a detail — so hovering tells you
    something the grid is not already saying.
    """
    when = _stamp(row)
    lines = [os.path.basename(row.get('path') or ''),
             os.path.dirname(row.get('path') or '')]
    pairs = [
        ('Taken', time.strftime('%d/%m/%Y %H:%M', when) if when else None),
        ('Size', human_size(row.get('size'))),
        ('Pixels', '%s × %s' % (row.get('width'), row.get('height'))
                   if row.get('width') else None),
        ('Camera', ' '.join(x for x in (row.get('camera_make'),
                                        row.get('camera_model')) if x) or None),
        ('ISO', row.get('iso')),
        ('Focal length', '%g mm' % row['focal_len'] if row.get('focal_len') else None),
        ('Exposure', row.get('exposure')),
        ('Aperture', 'f/%g' % row['aperture'] if row.get('aperture') else None),
        ('Caption', row.get('caption')),
        ('Author', row.get('author')),
        ('Copyright', row.get('copyright')),
        ('Tags', ', '.join(row.get('tags') or ()) or None),
        ('Geo-tag', '%.5f, %.5f' % (row['lat'], row['lon'])
                    if row.get('lat') is not None and row.get('lon') is not None
                    else None),
    ]
    lines += ['%s: %s' % (k, v) for k, v in pairs if v not in (None, '', '—')]
    return lines


# --------------------------------------------------------------------------
# Chapter 4 — Mapping (p. 53): the arithmetic a map view is made of
# --------------------------------------------------------------------------
#
# **The tile source, decided on JAN-854.** The guide's map is an embedded Google
# map with a Street View tool, and the register declines that as written: the
# 2013 path needs an API key and carries terms this app cannot take on, and
# Street View needs an account. What the register leaves open is "a map view over
# a tile source that does not", and this is where that choice is written down.
#
# *PAINTcanvas ships with no tile source configured.* The Map view opens on a
# graticule — a latitude/longitude grid drawn by this app, over which the pins
# and everything the box actually asks for work exactly as they would over
# photographs of the ground. Nothing is fetched, no key exists to be missing, no
# terms are accepted on Jan's behalf, and the view is useful offline, which for a
# photo library that lives on one laptop is not a consolation prize: the question
# it answers is *where are these photos relative to each other and to a
# coordinate*, and a grid answers it.
#
# A tile source is then a URL template the user turns on in the type toolbar —
# :data:`MAP_TYPES`, which is the *map type* control p. 53 names. One preset is
# offered, OpenStreetMap's standard layer, because it needs no key and no
# account; choosing it is the user's acceptance of its tile usage policy, and
# when it is on the view draws the attribution the policy requires and sends an
# identifying User-Agent. A tile is fetched once and cached on disk, so panning
# back over ground already seen costs nothing. "Custom" takes any ``{z}/{x}/{y}``
# template, which is what makes this work with a local set of tiles on a drive —
# the fully offline map, for which the fetcher accepts ``file://``.
#
# Why that is a decision and not a question for Jan: the default takes on no
# terms, no key and no network at all, so there is nothing here that costs him
# money, data or a commitment. Turning a source on is one click, reversible, and
# his to make when he wants a map under the pins.
#
# The projection is **Web Mercator** (EPSG:3857), because that is what every
# ``{z}/{x}/{y}`` tile set on Earth is drawn in, including a local one. The
# functions below are all pure: a pin's position, the tiles a viewport covers and
# which pins group into one are arithmetic over two floats, and the register's
# cases for them touch no Qt.

#: What a drag out of the Photos pane carries (p. 54). A private type as well as
#: ``text/uri-list``, so a drop from the grid is told apart from a drop of files
#: off the desktop even though both name paths.
PHOTO_MIME = 'application/x-paintcanvas-photos'

#: One tile, in pixels. 256 is the size every slippy-map tile set uses.
TILE_PX = 256

#: Zoom levels the view offers. 0 is the whole world in one tile; 19 is a street.
MAP_ZOOM_MIN, MAP_ZOOM_MAX = 0, 19

#: The latitude Web Mercator stops at — the projection sends a pole to infinity,
#: so every tile set in this projection is cut here, at ±85.0511°.
MERCATOR_LIMIT = 85.05112878

#: Two pins closer than this on screen are drawn as one grouped pin. 28 px is a
#: little wider than the pin glyph, so pins that would overlap group and pins
#: that merely sit near each other do not.
PIN_GROUP_PX = 28

#: The type toolbar's entries (p. 53): ``(key, label, url template,
#: attribution)``. The first is the default and fetches nothing. *Custom* takes
#: its template from the ``map/tiles`` setting, which is how a local tile set on
#: a drive is used — :func:`tile_url` accepts ``file://`` for exactly that.
MAP_TYPES = (
    ('grid', 'No Map (grid)', None, None),
    ('osm', 'Street Map', 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
     '© OpenStreetMap contributors'),
    ('custom', 'Custom Tiles…', None, None),
)

#: Sent with every tile request. The OpenStreetMap tile usage policy asks for a
#: User-Agent that identifies the application and can be contacted, and a request
#: that does not carry one is refused outright.
TILE_USER_AGENT = ('PAINTcanvas/1.0 (just-a-collection-of-apps; '
                   'https://github.com/janszafranski/just-a-collection-of-apps)')


def clamp_latitude(lat):
    """Latitude as Web Mercator can draw it — see :data:`MERCATOR_LIMIT`."""
    return max(-MERCATOR_LIMIT, min(MERCATOR_LIMIT, float(lat)))


def wrap_longitude(lon):
    """Longitude back into −180…180, because panning east does not stop."""
    lon = math.fmod(float(lon) + 180.0, 360.0)
    return (lon + 360.0 if lon < 0 else lon) - 180.0


def project(lat, lon, zoom):
    """``(lat, lon)`` to pixels from the top-left of the world at this zoom.

    The standard Web Mercator forward transform. The world at zoom *z* is
    ``256 × 2**z`` pixels square, which is what makes a tile's own pixel offset
    a division and the whole view a translation.
    """
    scale = float(TILE_PX << int(zoom))
    lat = clamp_latitude(lat)
    x = (wrap_longitude(lon) + 180.0) / 360.0 * scale
    sin = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + sin) / (1 - sin)) / (4 * math.pi)) * scale
    return (x, y)


def unproject(x, y, zoom):
    """World pixels back to ``(lat, lon)`` — what a drop on the map means."""
    scale = float(TILE_PX << int(zoom))
    lon = wrap_longitude(x / scale * 360.0 - 180.0)
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / scale))))
    return (lat, lon)


def clamp_map_zoom(zoom):
    return max(MAP_ZOOM_MIN, min(MAP_ZOOM_MAX, int(zoom)))


def map_origin(centre, zoom, size):
    """The world pixel at the viewport's top-left corner.

    *centre* is ``(lat, lon)`` and *size* is ``(width, height)``. Every other
    function here is this subtraction, which is why it is written once.
    """
    width, height = size
    cx, cy = project(centre[0], centre[1], zoom)
    return (cx - width / 2.0, cy - height / 2.0)


def tiles_for(centre, zoom, size):
    """``(z, x, y, px, py)`` per tile the viewport covers, in draw order.

    ``px``/``py`` are where the tile's top-left corner lands in the widget. Tiles
    off the top or bottom of the world are dropped — there is nothing above the
    north pole to draw — and columns wrap, because panning east past the 180th
    meridian arrives in the Pacific rather than at a wall.
    """
    zoom = clamp_map_zoom(zoom)
    width, height = size
    ox, oy = map_origin(centre, zoom, size)
    span = 1 << zoom
    first_x, first_y = math.floor(ox / TILE_PX), math.floor(oy / TILE_PX)
    out = []
    for ty in range(first_y, math.floor((oy + height) / TILE_PX) + 1):
        if ty < 0 or ty >= span:
            continue
        for tx in range(first_x, math.floor((ox + width) / TILE_PX) + 1):
            out.append((zoom, tx % span, ty,
                        int(round(tx * TILE_PX - ox)), int(round(ty * TILE_PX - oy))))
    return out


def tile_url(template, z, x, y):
    """One tile's URL from a ``{z}/{x}/{y}`` template, or ``None`` for no source."""
    if not template:
        return None
    return (template.replace('{z}', str(z)).replace('{x}', str(x))
            .replace('{y}', str(y)))


def tile_cache_path(template, z, x, y):
    """Where a fetched tile is kept — one directory per source, keyed by its URL.

    Under the app's own cache rather than the shared thumbnail cache: a map tile
    is not a thumbnail of anything, and nothing else on the desktop wants it.
    """
    digest = hashlib.md5((template or '').encode('utf-8')).hexdigest()[:12]
    return os.path.join(cache_dir_root(), 'justapps', 'paint', 'tiles',
                        digest, str(z), str(x), '%d.png' % y)


def custom_tile_template():
    """The user's own ``{z}/{x}/{y}`` template, from settings or the environment.

    ``QSettings`` is where the Map view writes it, but this module may not import
    Qt, so the environment is read first and is also what makes a local tile set
    usable from a script. Either may be ``file://``, which is the fully offline
    map: a directory of tiles on a drive, no network at all.
    """
    from_env = os.environ.get('PAINT_MAP_TILES')
    if from_env:
        return from_env.strip() or None
    try:                                                    # pragma: no cover
        from PySide6.QtCore import QSettings
    except ImportError:
        return None
    value = QSettings('justapps', 'paint').value('map/tiles')   # pragma: no cover
    return (str(value).strip() or None) if value else None      # pragma: no cover


def fetch_tile(template, z, x, y, timeout=8.0):
    """Fetch one tile into the cache if it is not there, and return its path.

    ``None`` if there is no source or the fetch failed, which the canvas draws as
    a hole — never as a crash and never as a retry on every paint;
    :class:`TileLoader` remembers the failure.

    ``urllib`` and not a new dependency: the install list is PySide6, Pillow and
    NumPy and the organiser is forbidden from adding a sixth. It also means
    ``file://`` works, which is what makes a local tile set on a drive — the
    fully offline map — the same code path as a remote one.
    """
    url = tile_url(template, z, x, y)
    if not url:
        return None
    path = tile_cache_path(template, z, x, y)
    if os.path.exists(path):
        return path
    import urllib.error
    import urllib.request
    request = urllib.request.Request(url, headers={'User-Agent': TILE_USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
    except (urllib.error.URLError, OSError, ValueError):
        return None
    if not payload:
        return None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # Through a scratch name, so a tile half written by an interrupted fetch is
    # never read back as a tile.
    scratch = path + '.part'
    with open(scratch, 'wb') as fh:
        fh.write(payload)
    os.replace(scratch, path)
    return path


def map_pins(rows, centre, zoom, size, group_px=PIN_GROUP_PX, margin=64):
    """One pin per geo-tagged photo, pins that would overlap drawn as one.

    Returns a list of dicts: ``x``, ``y`` (the pin's point, in widget pixels),
    ``lat``, ``lon``, ``paths`` and ``rows``. A pin with more than one path is a
    **grouped** pin, and p. 54 is explicit that a grouped pin is not dragged to a
    new position — several photos do not share one place to be moved to. The view
    reads ``len(paths) == 1`` for that, which is why the grouping happens here
    and not in the paint handler.

    Pins more than *margin* outside the viewport are dropped: a library with
    twenty thousand photos in it has twenty thousand candidate pins and the three
    on screen are the ones worth drawing.
    """
    width, height = size
    ox, oy = map_origin(centre, zoom, size)
    span = float(TILE_PX << clamp_map_zoom(zoom))
    placed = []
    for row in rows:
        lat, lon = row.get('lat'), row.get('lon')
        if lat is None or lon is None:
            continue
        wx, wy = project(lat, lon, zoom)
        # The same place is reachable at ±360° of longitude once the view has
        # been panned round the world, so the copy nearest the *viewport* is the
        # one drawn — nearest the viewport and not nearest zero, which would put
        # a pin off the left edge of a view that had been panned east.
        x = wx - ox
        middle = width / 2.0
        while x - middle > span / 2:
            x -= span
        while middle - x > span / 2:
            x += span
        y = wy - oy
        if not (-margin <= x <= width + margin and -margin <= y <= height + margin):
            continue
        for pin in placed:
            if abs(pin['x'] - x) <= group_px and abs(pin['y'] - y) <= group_px:
                pin['paths'].append(row['path'])
                pin['rows'].append(row)
                break
        else:
            placed.append({'x': x, 'y': y, 'lat': lat, 'lon': lon,
                           'paths': [row['path']], 'rows': [row]})
    return placed


def pin_at(point, pins, radius=PIN_GROUP_PX):
    """The pin under a click, or ``None`` — the topmost, which is the last drawn."""
    x, y = point
    for pin in reversed(pins):
        if abs(pin['x'] - x) <= radius and abs(pin['y'] - y) <= radius:
            return pin
    return None


def graticule_lines(centre, zoom, size):
    """``('lat'|'lon', degrees, pixel)`` per grid line across the viewport.

    The default map: a latitude/longitude grid, at a spacing that keeps roughly
    four to eight lines on screen whatever the zoom, so the view reads as a map
    of somewhere rather than as graph paper.
    """
    width, height = size
    ox, oy = map_origin(centre, zoom, size)
    step = graticule_step(zoom)
    out = []
    # Longitudes: the projection is linear in longitude, so these are even.
    left = unproject(ox, oy, zoom)[1]
    right = unproject(ox + width, oy, zoom)[1]
    if right < left:                       # the viewport crosses the meridian
        right += 360.0
    span = float(TILE_PX << clamp_map_zoom(zoom))
    degrees = math.floor(left / step) * step
    while degrees <= right:
        # The copy of this meridian that falls in the viewport, the same way a
        # pin is placed: a view straddling the 180th has lines on both sides of
        # it, and projecting the wrapped degrees alone would put every line past
        # the dateline a world away and drop it.
        base = project(0, wrap_longitude(degrees), zoom)[0] - ox
        for x in (base, base + span, base - span):
            if -1 <= x <= width + 1:
                out.append(('lon', wrap_longitude(degrees), int(round(x))))
                break
        degrees += step
    # Latitudes are not linear, so each is projected rather than interpolated.
    top = unproject(ox, oy, zoom)[0]
    bottom = unproject(ox, oy + height, zoom)[0]
    degrees = math.ceil(bottom / step) * step
    while degrees <= top + step:
        if -MERCATOR_LIMIT <= degrees <= MERCATOR_LIMIT:
            y = project(degrees, 0, zoom)[1] - oy
            if -1 <= y <= height + 1:
                out.append(('lat', degrees, int(round(y))))
        degrees += step
    return out


#: Degrees between graticule lines, by zoom. Halving at every second zoom rather
#: than at every one, because the eye reads 10°, 5°, 1° as round numbers and
#: 11.25° as noise.
_GRATICULE_STEPS = (60, 30, 20, 10, 10, 5, 2, 1, 0.5, 0.2, 0.1,
                    0.05, 0.02, 0.01, 0.005, 0.002, 0.001,
                    0.0005, 0.0002, 0.0001)


def graticule_step(zoom):
    return _GRATICULE_STEPS[clamp_map_zoom(zoom)]


def format_position(lat, lon):
    """A position as the pin bubble and the status bar write it, p. 54."""
    return ('%.5f°%s, %.5f°%s'
            % (abs(lat), 'N' if lat >= 0 else 'S',
               abs(lon), 'E' if lon >= 0 else 'W'))


def bounds_of(rows):
    """``(south, west, north, east)`` around every geo-tagged row, or ``None``.

    What *Zoom to fit* needs, and what the Map view opens on the first time:
    somewhere the photos actually are rather than the Atlantic off Africa, which
    is where a map centred on ``0, 0`` always opens.
    """
    points = [(r['lat'], r['lon']) for r in rows
              if r.get('lat') is not None and r.get('lon') is not None]
    if not points:
        return None
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    return (min(lats), min(lons), max(lats), max(lons))


def fit_bounds(bounds, size, padding=48):
    """``(centre, zoom)`` that puts *bounds* inside *size*. The opposite of panning.

    The largest zoom at which the whole span still fits, which is the answer to
    "show me my photos": one photo gets a street, a holiday gets a coastline, and
    a lifetime gets the world.
    """
    south, west, north, east = bounds
    centre = ((south + north) / 2.0, (west + east) / 2.0)
    width = max(1, size[0] - 2 * padding)
    height = max(1, size[1] - 2 * padding)
    for zoom in range(MAP_ZOOM_MAX, MAP_ZOOM_MIN, -1):
        x1, y1 = project(north, west, zoom)
        x2, y2 = project(south, east, zoom)
        if abs(x2 - x1) <= width and abs(y2 - y1) <= height:
            return (centre, zoom)
    return (centre, MAP_ZOOM_MIN)


# --------------------------------------------------------------------------
# The Library view — guide ch. 3 pp. 22-32, and chapter 6's hand-off
# --------------------------------------------------------------------------
# These are the only things in this module that are Qt, and they are built on
# first use rather than defined at import, so the promise at the top of the file
# still holds: ``import organiser`` works on a machine with no PySide6, and the
# catalogue, the scanner and the thumbnail cache above are testable without a
# window. ``organiser.OrganiserView`` resolves through the module ``__getattr__``
# below, so nothing that uses them has to know.
#
# The widgets themselves are deliberately thin. Every number they draw with —
# where a cell lands, how big a thumbnail is inside it, which cells a rubber band
# covers, what a page is, which details are written and which badges are carried
# — is one of the functions above, so the hard half of this view is tested
# without a window and the painting is arithmetic somebody else already checked.

_WIDGETS = {}
_WIDGET_NAMES = ('ThumbnailLoader', 'LibraryGrid', 'TileLoader', 'MapCanvas',
                 'MapView', 'MetadataPanel', 'Slideshow', 'ShareDialog',
                 'ImportGrid', 'ImportDialog', 'OrganiserView')


def __getattr__(name):                                      # PEP 562
    if name in _WIDGET_NAMES:
        if not _WIDGETS:
            _WIDGETS.update(_build_widgets())
        return _WIDGETS[name]
    raise AttributeError('module %r has no attribute %r' % (__name__, name))


def _build_widgets():
    from PySide6.QtCore import (QEvent, QMimeData, QObject, QPoint, QRect,
                                QRunnable, Qt, QThreadPool, QTimer, QUrl, Signal)
    from PySide6.QtGui import (QBrush, QColor, QDrag, QFont, QImage, QPainter,
                               QPalette, QPen, QPixmap, QPixmapCache,
                               QPolygonF)
    from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox,
                                   QComboBox, QDialog, QDialogButtonBox,
                                   QFormLayout,
                                   QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                                   QListWidget, QListWidgetItem, QMenu,
                                   QMessageBox, QPushButton, QRadioButton,
                                   QScrollArea, QSizePolicy, QSlider, QSpinBox,
                                   QSplitter, QStackedWidget, QTabWidget,
                                   QToolButton, QToolTip, QTreeWidget,
                                   QTreeWidgetItem, QVBoxLayout, QWidget)

    def palette_mix(base, toward, t):
        """*t* of the way from one palette colour to another.

        The map's grid lines have to read on a light theme and a dark one, and
        the only honest source for "a faint line on this window" is the window's
        own palette. ``paint.flat_step`` does the same arithmetic for the editor,
        but importing ``paint`` from here would make the module boundary the
        design note's part 5 exists for into a circle.
        """
        return QColor(*[int(round(a + t * (b - a)))
                        for a, b in zip(base.getRgb()[:3], toward.getRgb()[:3])])

    class _Job(QRunnable):
        def __init__(self, fn):
            super().__init__()
            self._fn = fn
            self.setAutoDelete(True)

        def run(self):
            try:
                self._fn()
            except Exception:                               # pragma: no cover
                import traceback
                traceback.print_exc()

    class ThumbnailLoader(QObject):
        """Thumbnails off the GUI thread, with a bounded cache in front.

        The design note's part 2, as machinery: Pillow renders into the shared
        freedesktop cache on a bounded ``QThreadPool``, the PNG is read into a
        ``QImage`` on that same thread, and the GUI thread does nothing but turn
        the finished ``QImage`` into a ``QPixmap`` and blit it. **The GUI thread
        never decodes** — not the thumbnail, and not the original the maximised
        view reads either, which is the one that would actually be felt on a
        twenty-four megapixel file.

        In front of the disk cache is a bounded ``QPixmapCache``, so scrolling
        back up a long grid re-reads nothing. The key is the *cached size* and
        not the cell size, so dragging the magnification slider scales a pixmap
        that is already in memory instead of asking the pool for a new one on
        every tick.
        """

        #: Emitted on the GUI thread once ``path``'s pixmap is in the cache.
        decoded = Signal(str, str)
        _loaded = Signal(str, str, QImage)

        #: Two threads, as the scanner uses: Jan's machine is 8 cores and 16 GB
        #: shared with his browser, and a grid that takes the whole machine to
        #: draw itself is the complaint, not the feature.
        def __init__(self, parent=None, max_threads=2, max_pending=64,
                     cache_kb=32 * 1024):
            super().__init__(parent)
            self._pool = QThreadPool()
            self._pool.setMaxThreadCount(max(1, int(max_threads)))
            self._max_pending = max(1, int(max_pending))
            self._pending = set()
            self._stop = threading.Event()
            QPixmapCache.setCacheLimit(int(cache_kb))
            self._loaded.connect(self._store)

        @staticmethod
        def key(path, kind):
            return 'paint-organiser:%s:%s' % (kind, path)

        def cached(self, path, box):
            """The pixmap if it is already in memory, else ``None``. No I/O."""
            return QPixmapCache.find(self.key(path, thumbnail_size_for(box) or 'full'))

        def pixmap(self, path, box):
            """The pixmap for ``path`` at a cell of ``box`` px, or ``None`` yet.

            ``None`` means "ask again on the next paint" — never "no thumbnail".
            The grid draws a frame in the meantime and repaints when
            :attr:`decoded` says the pixmap has landed.
            """
            kind = thumbnail_size_for(box) or 'full'
            pm = QPixmapCache.find(self.key(path, kind))
            if pm is not None:
                return pm
            self.request(path, kind)
            return None

        def request(self, path, kind='large'):
            """Queue one decode. Beyond ``max_pending`` the request is dropped
            rather than queued, which is what *bounded* means: a thirty-thousand
            photo library must not become thirty thousand live jobs. The grid
            re-asks for what is on screen the next time it paints."""
            job = (path, kind)
            if (self._stop.is_set() or job in self._pending
                    or len(self._pending) >= self._max_pending):
                return False
            self._pending.add(job)
            self._pool.start(_Job(lambda: self._work(path, kind)))
            return True

        def _work(self, path, kind):
            """On a pool thread: render if stale, then decode. No Qt painting."""
            if self._stop.is_set():          # the window is closing: do not start
                return
            if kind == 'full':
                image = QImage(path)
            else:
                thumb = ensure_thumbnail(path, kind)
                image = QImage(thumb) if thumb else QImage()
            self._loaded.emit(path, kind, image)

        def _store(self, path, kind, image):
            self._pending.discard((path, kind))
            if not image.isNull():
                QPixmapCache.insert(self.key(path, kind), QPixmap.fromImage(image))
            self.decoded.emit(path, kind)

        def invalidate(self, path):
            """Drop both cached sizes, in memory and on disk (chapter 6)."""
            for kind in list(THUMB_SIZES) + ['full']:
                QPixmapCache.remove(self.key(path, kind))
            return invalidate_thumbnail(path)

        def close(self, timeout_ms=5000):
            """Stop queueing, then wait for what is already decoding.

            The same rule :class:`ScanPool` is written to -- forum t269, a
            PhotoStack that would not shut down -- applied to the other pool the
            window owns. Jobs that have not started are refused rather than run.
            """
            self._stop.set()
            return self._pool.waitForDone(timeout_ms)

    class LibraryGrid(QWidget):
        """The thumbnail grid, its selection, and the maximised view (pp. 22-32).

        Selection is *"the precursor to performing an operation"* (p. 24), so
        this widget's selection is its public surface: every later card in
        chapters 3-7 operates on :meth:`selected_paths`.
        """

        selection_changed = Signal()
        #: Double-clicked, or Enter — chapter 6's hand-off asks ``Main`` for it.
        activated = Signal(str)
        #: The geo-tag badge was clicked, which is how p. 32 reaches chapter 4.
        map_requested = Signal(str)
        #: The thumbnail's corner was clicked — the Quick album's one gesture
        #: (p. 28). ``(path, wanted)``, and the view does the catalogue work, so
        #: the grid stays a view of rows and nothing else.
        quick_toggled = Signal(str, bool)
        #: The Delete key (p. 49). A signal and not a deletion: the confirmation
        #: and the Trash belong to the view, and a grid that could delete a photo
        #: on its own is a grid one stray key press from costing Jan a photograph.
        delete_requested = Signal()
        #: A 0-5 key was pressed over the selection (p. 43). The view writes it,
        #: for the same reason ``quick_toggled`` is a signal: the grid holds rows
        #: and has never held a catalogue.
        rate_requested = Signal(int)
        #: A collapsed stack's cell was double-clicked, or an expanded one's —
        #: ``(stack_id, wanted)``, p. 38.
        stack_toggled = Signal(int, bool)

        def __init__(self, loader=None, parent=None):
            super().__init__(parent)
            self.rows = []
            self.selection = set()
            self.current = 0
            self.cell = 128
            self.details = set()
            self.group_key = None
            self.group_descending = False
            #: Which bands are rolled up, by title (p. 35) — see
            #: :func:`library_layout` for why the title and not the position.
            self.collapsed = set()
            self.maximised = None
            self.scroll = None
            self.loader = loader or ThumbnailLoader(self)
            self.loader.decoded.connect(lambda *_: self.update())
            self._cells, self._heads, self._bands = {}, [], []
            self._band = None
            self._press = None
            #: Where a press landed on a thumbnail, so a drag off it can start
            #: (p. 54: a photo is placed on the map by dragging it out of here).
            self._drag_from = None
            self.setMouseTracking(True)
            self.setFocusPolicy(Qt.StrongFocus)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            # The thumbnail's own context menu, which p. 54 puts *Delete
            # Geo-Tag* on. The menu itself is the view's — it needs the
            # catalogue — so the grid only reports the gesture.
            self.setContextMenuPolicy(Qt.CustomContextMenu)
            self.relayout()

        # -- what is in it -------------------------------------------------

        def set_photos(self, rows):
            self.rows = list(rows)
            self.selection = {i for i in self.selection if i < len(self.rows)}
            self.current = min(self.current, max(0, len(self.rows) - 1))
            if self.maximised is not None and self.maximised >= len(self.rows):
                self.maximised = None
            self.relayout()
            self.selection_changed.emit()

        def row(self, index):
            return self.rows[index]

        def path(self, index):
            return self.rows[index]['path']

        # -- the magnification slider, p. 23 --------------------------------

        def set_cell(self, px):
            self.cell = clamp_zoom(px)
            self.relayout()

        def zoom_in(self):
            self.set_cell(self.cell + ZOOM_STEP)
            return self.cell

        def zoom_out(self):
            self.set_cell(self.cell - ZOOM_STEP)
            return self.cell

        # -- View ▸ Photo Details, p. 32 ------------------------------------

        def set_detail(self, key, on=True):
            if key not in DETAIL_KEYS:
                raise ValueError('no such detail: %r' % (key,))
            self.details.add(key) if on else self.details.discard(key)
            self.relayout()

        def set_all_details(self, on=True):
            self.details = set(DETAIL_KEYS) if on else set()
            self.relayout()

        def detail_lines(self, index):
            return detail_lines(self.rows[index], self.details)

        def badges(self, index):
            return badges_for(self.rows[index])

        def flyout_text(self, index):
            """The hover flyout (p. 22), as the tooltip shows it."""
            return '\n'.join(flyout_lines(self.rows[index]))

        # -- Grouping photos, p. 35 ------------------------------------------

        def set_group_key(self, key, descending=None):
            """Band the grid by one of :data:`GROUP_KEYS`, or ``None`` for no bands.

            Changing the key clears the collapsed set, because the titles it
            held were the *old* key's: *Harbour* collapsed under Folder is not
            *Harbour* collapsed under Tag, and carrying the name across would
            roll up a band the user never touched.
            """
            if key is not None and key not in GROUP_KEYS:
                raise ValueError('no such grouping: %r' % (key,))
            if key != self.group_key:
                self.collapsed = set()
            self.group_key = key
            if descending is not None:
                self.group_descending = bool(descending)
            self.relayout()
            return self.group_key

        def set_group_descending(self, descending=True):
            self.group_descending = bool(descending)
            self.relayout()
            return self.group_descending

        def bands(self):
            return list(self._bands)

        def band_titles(self):
            return [title for title, _ in self._bands]

        def band_index(self, title):
            for n, (name, _) in enumerate(self._bands):
                if name == title:
                    return n
            return None

        def is_collapsed(self, n):
            title = self._bands[n][0]
            return title is not None and title in self.collapsed

        def collapse_band(self, n, collapse=True):
            """Roll a band up or back down (p. 35). Returns whether it is rolled up.

            The selection is left alone. A collapsed band's photos are still
            selected, still operated on by the next thing you do, and come back
            selected when it opens — hiding a thumbnail is not deselecting it,
            and the guide's collapse is a way to get a long grid out of the way
            rather than a way to change what you are working on.
            """
            title = self._bands[n][0]
            if title is None:
                return False
            self.collapsed.add(title) if collapse else self.collapsed.discard(title)
            self.relayout()
            return title in self.collapsed

        def expand_band(self, n):
            return self.collapse_band(n, False)

        def toggle_band(self, n):
            return self.collapse_band(n, not self.is_collapsed(n))

        def collapse_all_bands(self, collapse=True):
            self.collapsed = ({t for t, _ in self._bands if t is not None}
                              if collapse else set())
            self.relayout()
            return set(self.collapsed)

        def go_to_band(self, n):
            """The previous/next arrows on a title bar (p. 35): scroll to a band.

            Clamped rather than wrapped, and it returns the band it landed on so
            a caller can tell that it did not move. Wrapping from the last band
            to the first is how somebody loses their place in twenty thousand
            photos.
            """
            if not self._bands:
                return None
            n = max(0, min(len(self._bands) - 1, int(n)))
            if self.scroll is not None and n < len(self._heads):
                bar = self.scroll.verticalScrollBar()
                bar.setValue(max(0, self._heads[n][1] - CELL_GAP))
            self.update()
            return n

        def band_of(self, index):
            """Which band a photo's cell sits in — the one the arrows step from."""
            for n, (_title, members) in enumerate(self._bands):
                if index in members:
                    return n
            return None

        def band_arrow_rects(self, n):
            """``{'toggle', 'prev', 'next'}`` → rect, on band *n*'s title bar.

            The chevron is on the left and the two arrows on the right, and they
            are **separate rects from the bar itself** on purpose: p. 24 gives a
            double-click on the bar to selecting the band, and a single click
            anywhere on it to collapsing would mean the first half of that
            double-click rolled the band up under the gesture. Three small
            targets and a bar that still does what p. 24 says it does.
            """
            if n >= len(self._heads):
                return {}
            x, y, w, h = self._heads[n]
            return {'toggle': (x + 2, y + 2, h - 4, h - 4),
                    'prev': (x + w - 2 * h, y + 2, h - 4, h - 4),
                    'next': (x + w - h, y + 2, h - 4, h - 4)}

        def _band_arrow_at(self, pos):
            for n in range(len(self._heads)):
                for which, (x, y, w, h) in self.band_arrow_rects(n).items():
                    if x <= pos.x() < x + w and y <= pos.y() < y + h:
                        return (n, which)
            return None

        # -- geometry -------------------------------------------------------

        def columns(self):
            return grid_columns(self._viewport_width(), self.cell)

        def _viewport_width(self):
            if self.scroll is not None:
                return self.scroll.viewport().width()
            return self.width() or 640

        def _viewport_height(self):
            if self.scroll is not None:
                return self.scroll.viewport().height()
            return self.height() or 480

        def relayout(self):
            self._bands = group_bands(self.rows, self.group_key,
                                      self.group_descending)
            # Bands that have gone — the key changed, or the last photo in one
            # was re-rated — stop being collapsed. Keeping the title would roll
            # a band of the same name up again if one ever came back, which is a
            # grid remembering something nobody asked it to.
            self.collapsed &= {t for t, _ in self._bands if t is not None}
            self._cells, self._heads, height = library_layout(
                self._bands, self.columns(), self.cell, len(self.details),
                collapsed=self.collapsed)
            self.setMinimumHeight(0 if self.maximised is not None else height)
            self.update()

        def resizeEvent(self, e):
            super().resizeEvent(e)
            self.relayout()

        def cell_rects(self):
            return dict(self._cells)

        def head_rects(self):
            return list(self._heads)

        def thumb_rect(self, index):
            """Where this thumbnail's *pixels* land — the aspect-ratio claim.

            The cell is square; the picture inside it is the picture's own shape,
            centred, never cropped and never stretched, at every magnification.
            """
            x, y, w, _h = self._cells[index]
            row = self.rows[index]
            tw, th = fit_within(row.get('width'), row.get('height'), w)
            return (x + (w - tw) // 2, y + (self.cell - th) // 2, tw, th)

        def badge_rects(self, index):
            """One rect per badge this photo carries, along the cell's top edge."""
            x, y, w, _h = self._cells[index]
            step = max(12, min(20, self.cell // 7))
            out = {}
            for n, key in enumerate(self.badges(index)):
                out[key] = (x + w - (n + 1) * step - 2, y + 2, step, step)
            return out

        def quick_rect(self, index):
            """The corner that adds a photo to the Quick album (p. 28).

            The *top-left* corner, where the badges are the top-right: the one
            gesture the Quick album has must not land on the badge that reports
            it, or clicking the star to see what it means would turn it off.
            """
            x, y, w, _h = self._cells[index]
            step = max(12, min(20, self.cell // 7))
            return (x + 2, y + 2, step, step)

        def in_quick(self, index):
            return 'quick' in self.badges(index)

        # -- Stacking photos, p. 38 ------------------------------------------
        # The collapsing itself is `collapse_stacks` and the view's, because it
        # decides *which rows exist*; what the grid owns is the cell that says a
        # stack is there and the gesture that opens it.

        def stack_at(self, index):
            """The stack this cell belongs to, or ``None``."""
            return self.rows[index].get('stack_id')

        def stack_size(self, index):
            """How many photos are behind this one, counting it. 0 if unstacked."""
            return int(self.rows[index].get('stack_size') or 0)

        def stack_rect(self, index):
            """The badge that says "and n more", and the gesture that opens it.

            Bottom-left, which is the one corner nothing else has claimed: the
            Quick album has the top-left (p. 28) and the five overlay badges have
            the top-right (p. 32). A gesture of its own rather than the cell's
            double-click, because double-click already maximises the photo
            (p. 23) and a stack's face is a photo somebody will want to look at.
            """
            x, y, _w, _h = self._cells[index]
            step = max(12, min(20, self.cell // 7))
            return (x + 2, y + self.cell - step - 2, step, step)

        def expanded_stacks(self):
            """Which stacks are open. The view holds the set; this reads it back.

            The grid is handed whichever rows the view decided on, so "is this
            stack expanded" is answerable off the rows themselves: a stack with
            more than one cell on screen is open.
            """
            seen = {}
            for row in self.rows:
                if row.get('stack_id') is not None:
                    seen[row['stack_id']] = seen.get(row['stack_id'], 0) + 1
            return {k for k, n in seen.items() if n > 1}

        # -- selection, p. 24 ------------------------------------------------

        def select(self, indices, emit=True):
            self.selection = {i for i in indices if 0 <= i < len(self.rows)}
            if emit:
                self.selection_changed.emit()
            self.update()

        def select_all(self):
            """Ctrl+A — "everything displayed", which is every row the grid holds."""
            self.select(range(len(self.rows)))
            return sorted(self.selection)

        def select_band(self, n):
            """Double-clicking a group's title bar selects that group (p. 24)."""
            self.select(self._bands[n][1])
            return sorted(self.selection)

        def selected_paths(self):
            return [self.rows[i]['path'] for i in sorted(self.selection)]

        # -- the maximised view, p. 23 ---------------------------------------

        def toggle_maximise(self, index=None):
            """Double-click maximises within the Library, and again comes back."""
            if self.maximised is None:
                self.maximised = self.current if index is None else index
                self.current = self.maximised
                self.loader.pixmap(self.path(self.maximised), ZOOM_MAX + 1)
            else:
                self.maximised = None
            self.relayout()
            return self.maximised

        # -- Page Up / Page Down, p. 23 --------------------------------------

        def page(self, delta):
            """A page through the grid, or one photo through the maximised view.

            Two different things under one key, which is what p. 23 asks for:
            maximised there is one photo on screen, so a page *is* the next one.
            Returns the index the view is now on.
            """
            if not self.rows:
                return 0
            if self.maximised is not None:
                self.maximised = max(0, min(len(self.rows) - 1,
                                            self.maximised + (1 if delta > 0 else -1)))
                self.current = self.maximised
                self.loader.pixmap(self.path(self.maximised), ZOOM_MAX + 1)
                self.update()
                return self.current
            step = self.columns() * rows_per_page(self._viewport_height(), self.cell,
                                                  len(self.details))
            self.current = max(0, min(len(self.rows) - 1, self.current + delta * step))
            self._scroll_to(self.current)
            self.update()
            return self.current

        def _scroll_to(self, index):
            rect = self._cells.get(index)
            if rect is None or self.scroll is None:
                return
            bar = self.scroll.verticalScrollBar()
            top, height = rect[1], rect[3]
            # The gap above the row comes with it: a thumbnail flush against the
            # top edge reads as a clipped one, and paging back to the first row
            # should land on the top of the grid rather than one gap below it.
            if top - CELL_GAP <= bar.value():
                bar.setValue(max(0, top - CELL_GAP))
            elif top + height > bar.value() + self.scroll.viewport().height():
                bar.setValue(top + height - self.scroll.viewport().height())

        # -- input ------------------------------------------------------------

        def _at(self, pos):
            return rect_at((pos.x(), pos.y()), self._cells)

        def _head_at(self, pos):
            for n, (x, y, w, h) in enumerate(self._heads):
                if x <= pos.x() < x + w and y <= pos.y() < y + h:
                    return n
            return None

        def mousePressEvent(self, e):
            pos = e.position().toPoint()
            arrow = self._band_arrow_at(pos)
            if arrow is not None:
                n, which = arrow
                if which == 'toggle':
                    self.toggle_band(n)
                else:
                    self.go_to_band(n + (1 if which == 'next' else -1))
                return
            index = self._at(pos)
            if index is not None:
                qx, qy, qw, qh = self.quick_rect(index)
                if qx <= pos.x() < qx + qw and qy <= pos.y() < qy + qh:
                    # The corner is the gesture, so it does not also select:
                    # p. 28's whole point is collecting photos as you pass them.
                    self.quick_toggled.emit(self.path(index), not self.in_quick(index))
                    return
                stack_id = self.stack_at(index)
                if stack_id is not None:
                    sx, sy, sw, sh = self.stack_rect(index)
                    if sx <= pos.x() < sx + sw and sy <= pos.y() < sy + sh:
                        self.stack_toggled.emit(
                            int(stack_id), stack_id not in self.expanded_stacks())
                        return
                for key, (bx, by, bw, bh) in self.badge_rects(index).items():
                    if key == 'geotagged' and bx <= pos.x() < bx + bw and by <= pos.y() < by + bh:
                        self.map_requested.emit(self.path(index))
                        break
                self.current = index
                if e.modifiers() & Qt.ControlModifier:
                    self.selection.symmetric_difference_update({index})
                    self.selection_changed.emit()
                    self.update()
                else:
                    self.select([index])
                self._press = None
                self._drag_from = (pos.x(), pos.y())
            else:
                # Not on a thumbnail: this is the start of a rubber band (p. 24).
                self._press = (pos.x(), pos.y())
                if not e.modifiers() & Qt.ControlModifier:
                    self.select([])
            super().mousePressEvent(e)

        def mouseMoveEvent(self, e):
            if self._press is not None and (e.buttons() & Qt.LeftButton):
                pos = e.position().toPoint()
                x0, y0 = self._press
                self._band = (min(x0, pos.x()), min(y0, pos.y()),
                              abs(pos.x() - x0), abs(pos.y() - y0))
                self.select(rects_touching(self._band, self._cells))
            elif self._drag_from is not None and (e.buttons() & Qt.LeftButton):
                pos = e.position().toPoint()
                x0, y0 = self._drag_from
                if (abs(pos.x() - x0) + abs(pos.y() - y0)
                        >= QApplication.startDragDistance()):
                    self._drag_from = None
                    self.start_drag()
                    return
            super().mouseMoveEvent(e)

        def start_drag(self):
            """Carry the selected photos out of the grid as a Qt drag.

            The Map view is the only thing that takes the drop so far (p. 54,
            *placing a photo on the map*), and the payload is the selection and
            not the one thumbnail under the cursor: dragging four photos onto one
            place is the guide's own gesture for a day on one beach.
            """
            paths = self.selected_paths()
            if not paths:
                return None
            data = QMimeData()
            data.setData(PHOTO_MIME, '\n'.join(paths).encode('utf-8'))
            data.setUrls([QUrl.fromLocalFile(p) for p in paths])
            drag = QDrag(self)
            drag.setMimeData(data)
            pm = self.loader.cached(paths[0], self.cell)
            if pm is not None:
                drag.setPixmap(pm.scaled(64, 64, Qt.KeepAspectRatio,
                                         Qt.SmoothTransformation))
            drag.exec(Qt.CopyAction)
            return paths

        def mouseReleaseEvent(self, e):
            if self._band is not None:
                self.select(rects_touching(self._band, self._cells))
            self._band = self._press = self._drag_from = None
            self.update()
            super().mouseReleaseEvent(e)

        def mouseDoubleClickEvent(self, e):
            # No `super()` call on a gesture this widget handled: QWidget's own
            # double-click default re-delivers the event to mousePressEvent, and
            # a press on a title bar is the start of a rubber band -- which
            # cleared the very selection the title bar had just made.
            pos = e.position().toPoint()
            head = self._head_at(pos)
            if head is not None:
                self.select_band(head)
                return
            index = self._at(pos)
            if index is not None or self.maximised is not None:
                self.toggle_maximise(index)
                return
            super().mouseDoubleClickEvent(e)

        def keyPressEvent(self, e):
            if e.key() == Qt.Key_PageDown:
                self.page(1)
            elif e.key() == Qt.Key_PageUp:
                self.page(-1)
            elif e.key() == Qt.Key_A and e.modifiers() & Qt.ControlModifier:
                self.select_all()
            elif e.key() in (Qt.Key_Return, Qt.Key_Enter) and self.rows:
                self.activated.emit(self.path(self.current))
            elif e.key() == Qt.Key_Delete and self.selection:
                self.delete_requested.emit()
            elif self._rating_key(e) is not None:
                self.rate_requested.emit(self._rating_key(e))
            else:
                super().keyPressEvent(e)

        @staticmethod
        def _rating_key(e):
            """0-5 on the number row or the keypad, and nothing else (p. 43).

            Only with no modifier: Ctrl+1 and Alt+2 belong to whatever the window
            binds them to, and a grid that swallowed them would make the rating
            keys the reason a shortcut elsewhere stopped working. The keypad is
            included because a photographer going through a shoot one star at a
            time is using the hand that is not on the mouse.
            """
            if e.modifiers() & ~Qt.KeypadModifier != Qt.NoModifier:
                return None
            for stars in range(RATING_MAX + 1):
                if e.key() == getattr(Qt, 'Key_%d' % stars):
                    return stars
            return None

        def event(self, e):
            if e.type() == QEvent.ToolTip and self.rows:
                index = self._at(e.pos())
                if index is not None:
                    QToolTip.showText(e.globalPos(), self.flyout_text(index), self)
                    return True
                QToolTip.hideText()
            return super().event(e)

        # -- painting -----------------------------------------------------------

        def paintEvent(self, _e):
            p = QPainter(self)
            pal = self.palette()
            p.fillRect(self.rect(), pal.color(QPalette.Base))
            if self.maximised is not None:
                self._paint_maximised(p)
                return
            font = QFont(self.font())
            font.setPixelSize(max(8, DETAIL_LINE - 3))
            for n, (x, y, w, h) in enumerate(self._heads):
                p.fillRect(QRect(x, y, w, h), pal.color(QPalette.Mid))
                p.setPen(pal.color(QPalette.WindowText))
                arrows = self.band_arrow_rects(n)
                # The title is inset past the chevron on the left and stops
                # before the two arrows on the right, so a long folder name is
                # elided rather than drawn under them.
                p.drawText(QRect(x + h + 4, y, w - 3 * h - 8, h),
                           Qt.AlignVCenter | Qt.AlignLeft,
                           '%s  (%d)' % (self._bands[n][0] or '',
                                         len(self._bands[n][1])))
                for which, glyph in (('toggle', '▸' if self.is_collapsed(n) else '▾'),
                                     ('prev', '◂'), ('next', '▸')):
                    ax, ay, aw, ah = arrows[which]
                    p.drawText(QRect(ax, ay, aw, ah), Qt.AlignCenter, glyph)
            for index, rect in self._cells.items():
                self._paint_cell(p, index, rect, pal, font)
            if self._band is not None:
                p.setPen(QPen(pal.color(QPalette.Highlight), 1, Qt.DashLine))
                p.drawRect(QRect(*self._band))

        def _paint_cell(self, p, index, rect, pal, font):
            x, y, w, h = rect
            if index in self.selection:
                p.fillRect(QRect(x - 2, y - 2, w + 4, h + 4),
                           pal.color(QPalette.Highlight))
            pm = self.loader.pixmap(self.path(index), self.cell)
            tx, ty, tw, th = self.thumb_rect(index)
            if pm is not None and not pm.isNull():
                p.drawPixmap(QRect(tx, ty, tw, th), pm)
            else:
                p.setPen(QPen(pal.color(QPalette.Mid)))
                p.drawRect(QRect(tx, ty, max(1, tw - 1), max(1, th - 1)))
            if self.details:
                p.setFont(font)
                p.setPen(pal.color(QPalette.HighlightedText if index in self.selection
                                   else QPalette.Text))
                for n, line in enumerate(self.detail_lines(index)):
                    p.drawText(QRect(x, y + self.cell + n * DETAIL_LINE, w, DETAIL_LINE),
                               Qt.AlignHCenter | Qt.AlignVCenter, line)
            glyphs = dict((k, g) for k, g, _t in BADGES)
            for key, (bx, by, bw, bh) in self.badge_rects(index).items():
                p.fillRect(QRect(bx, by, bw, bh), QColor(0, 0, 0, 110))
                p.setPen(QColor('#ffffff'))
                p.drawText(QRect(bx, by, bw, bh), Qt.AlignCenter, glyphs[key])
            # The Quick album's corner (p. 28): a hollow star until the photo is
            # in it, so the gesture is discoverable without being loud.
            qx, qy, qw, qh = self.quick_rect(index)
            p.setPen(QColor(255, 255, 255, 200 if self.in_quick(index) else 110))
            p.drawText(QRect(qx, qy, qw, qh), Qt.AlignCenter,
                       '★' if self.in_quick(index) else '☆')
            # The stack badge (p. 38): how many are behind this one, and the
            # thing you click to see them. Drawn only when there is a stack, so
            # an ordinary photo's bottom-left corner stays empty.
            if self.stack_at(index) is not None:
                sx, sy, sw, sh = self.stack_rect(index)
                p.fillRect(QRect(sx, sy, sw, sh), QColor(0, 0, 0, 140))
                p.setPen(QColor('#ffffff'))
                p.drawText(QRect(sx, sy, sw, sh), Qt.AlignCenter,
                           '▾' if self.stack_at(index) in self.expanded_stacks()
                           else str(self.stack_size(index)))

        def _paint_maximised(self, p):
            path = self.path(self.maximised)
            pm = self.loader.pixmap(path, ZOOM_MAX + 1)
            box = self.rect().adjusted(8, 8, -8, -8)
            if pm is None or pm.isNull():
                p.setPen(QPen(self.palette().color(QPalette.Mid)))
                p.drawRect(box)
                return
            tw, th = fit_within(pm.width(), pm.height(), min(box.width(), box.height()))
            p.drawPixmap(QRect(box.x() + (box.width() - tw) // 2,
                               box.y() + (box.height() - th) // 2, tw, th), pm)

    class TileLoader(QObject):
        """Map tiles off the GUI thread, cached on disk, fetched at most once.

        The same shape as :class:`ThumbnailLoader` and for the same reasons: a
        bounded pool, a bounded set of pending jobs, a ``QPixmapCache`` in front
        of the disk, and **the GUI thread never decodes and never waits on the
        network**. What it adds is that a tile which is not on disk is fetched,
        and that a fetch which fails is remembered as failed so panning over a
        hole does not re-ask for it on every paint.

        With no template — the shipped default — nothing is fetched at all and
        :meth:`pixmap` always answers ``None``, which the canvas draws as the
        graticule. That is the decision at the head of the Mapping section, as
        machinery: no key, no terms, no network.
        """

        decoded = Signal()
        _loaded = Signal(str, QImage)

        def __init__(self, parent=None, template=None, max_threads=2,
                     max_pending=24, timeout=8.0):
            super().__init__(parent)
            self._pool = QThreadPool()
            self._pool.setMaxThreadCount(max(1, int(max_threads)))
            self._max_pending = max(1, int(max_pending))
            self._pending = set()
            self._failed = set()
            self._stop = threading.Event()
            self._template = template or None
            self._timeout = float(timeout)
            self._loaded.connect(self._store)

        @property
        def template(self):
            return self._template

        def set_template(self, template):
            """Change the tile source. Drops what the old one had pending."""
            self._template = template or None
            self._pending.clear()
            self._failed.clear()
            return self._template

        @staticmethod
        def key(template, z, x, y):
            return 'paint-tiles:%s:%d/%d/%d' % (template or '', z, x, y)

        def cached(self, z, x, y):
            return QPixmapCache.find(self.key(self._template, z, x, y))

        def pixmap(self, z, x, y):
            """This tile if it is in memory, else ``None`` and a job queued."""
            if not self._template:
                return None
            pm = self.cached(z, x, y)
            if pm is not None:
                return pm
            self.request(z, x, y)
            return None

        def request(self, z, x, y):
            job = (self._template, z, x, y)
            if (self._stop.is_set() or not self._template or job in self._pending
                    or job in self._failed
                    or len(self._pending) >= self._max_pending):
                return False
            self._pending.add(job)
            template = self._template
            self._pool.start(_Job(lambda: self._work(template, z, x, y)))
            return True

        def _work(self, template, z, x, y):
            if self._stop.is_set():
                return
            path = fetch_tile(template, z, x, y, timeout=self._timeout)
            self._loaded.emit(self.key(template, z, x, y),
                              QImage(path) if path else QImage())

        def _store(self, key, image):
            for job in [j for j in self._pending if self.key(*j) == key]:
                self._pending.discard(job)
                if image.isNull():
                    self._failed.add(job)
            if not image.isNull():
                QPixmapCache.insert(key, QPixmap.fromImage(image))
            self.decoded.emit()

        def close(self, timeout_ms=5000):
            self._stop.set()
            return self._pool.waitForDone(timeout_ms)

    class MapCanvas(QWidget):
        """The map itself: tiles or a graticule, the pins, panning and zoom.

        Every number it draws with is one of the pure functions in the Mapping
        section above — where a pin lands, which tiles a viewport covers, where
        a grid line falls, what a drop means in degrees — so the hard half of
        this view is tested with no window and this class is a paint handler and
        four mouse events.

        The gestures, in the guide's own words (pp. 53-54): drag to pan, the
        wheel to zoom, drag a photo out of the Photos pane to place it, drag a
        **single** pin to move it, and click a pin for its bubble. A *grouped*
        pin does not move: several photos do not share one place to be moved to,
        and the guide says so.
        """

        #: A pin was clicked — ``(x, y)`` in this widget, for the bubble.
        pin_clicked = Signal(int, int)
        #: Photos were dropped on the map at a position: ``(paths, lat, lon)``.
        photos_placed = Signal(list, float, float)
        #: A single pin was dragged to a new position: ``(paths, lat, lon)``.
        pin_moved = Signal(list, float, float)
        #: *Draw Boundary* was closed on its first point (p. 57).
        boundary_closed = Signal()
        #: The view moved or zoomed, so the status bar can say where it is.
        view_changed = Signal()

        def __init__(self, loader=None, parent=None):
            super().__init__(parent)
            self.rows = []
            self.centre = (51.5, -0.1)
            self.zoom = 3
            self.map_type = MAP_TYPES[0][0]
            self.loader = loader or TileLoader(self)
            self.loader.decoded.connect(self.update)
            self.pins = []
            #: ``(name, ring)`` per saved boundary, drawn behind the pins. A
            #: boundary that vanished the moment it was named would be a shape
            #: nobody could check against the photographs it is meant to hold.
            self.boundaries = []
            #: The ring being drawn, if *Draw Boundary* is on (p. 57).
            self.drawing = None
            self._pan = None
            self._dragging = None
            self._drag_to = None
            self._pressed_pin = None
            self.setMinimumHeight(160)
            self.setAcceptDrops(True)
            self.setFocusPolicy(Qt.StrongFocus)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            self.setContextMenuPolicy(Qt.CustomContextMenu)

        # -- what is on it ---------------------------------------------------

        def set_photos(self, rows):
            self.rows = list(rows)
            self.relayout()

        def set_boundaries(self, rows):
            """The saved outlines, as ``{'name', 'polygon'}`` rows or pairs."""
            self.boundaries = [
                (row['name'], json.loads(row['polygon']))
                if isinstance(row, dict) else (row[0], list(row[1]))
                for row in rows]
            self.update()
            return self.boundaries

        def size_tuple(self):
            return (max(1, self.width()), max(1, self.height()))

        def relayout(self):
            self.pins = map_pins(self.rows, self.centre, self.zoom,
                                 self.size_tuple())
            self.update()

        def set_centre(self, lat, lon):
            self.centre = (clamp_latitude(lat), wrap_longitude(lon))
            self.relayout()
            self.view_changed.emit()
            return self.centre

        def set_zoom(self, zoom):
            self.zoom = clamp_map_zoom(zoom)
            self.relayout()
            self.view_changed.emit()
            return self.zoom

        def zoom_in(self):
            return self.set_zoom(self.zoom + 1)

        def zoom_out(self):
            return self.set_zoom(self.zoom - 1)

        def zoom_to_photos(self):
            """*Show me my photos* — the view the Map opens on. ``False`` if none."""
            bounds = bounds_of(self.rows)
            if bounds is None:
                return False
            (lat, lon), zoom = fit_bounds(bounds, self.size_tuple())
            self.centre, self.zoom = (clamp_latitude(lat), wrap_longitude(lon)), zoom
            self.relayout()
            self.view_changed.emit()
            return True

        def set_map_type(self, key):
            """The type toolbar, p. 53. Returns the template now in force."""
            template = None
            for name, _label, url, _credit in MAP_TYPES:
                if name == key:
                    self.map_type = key
                    template = url
                    break
            else:
                raise ValueError('no such map type: %r' % (key,))
            if key == 'custom':
                template = custom_tile_template()
            self.loader.set_template(template)
            self.update()
            return template

        def attribution(self):
            """What the source asks to be shown, drawn whenever its tiles are."""
            if not self.loader.template:
                return None
            for name, _label, _url, credit in MAP_TYPES:
                if name == self.map_type:
                    return credit or self.loader.template
            return None                                     # pragma: no cover

        # -- coordinates ------------------------------------------------------

        def position_at(self, point):
            """``(lat, lon)`` under a point in this widget — what a drop means."""
            ox, oy = map_origin(self.centre, self.zoom, self.size_tuple())
            return unproject(ox + point[0], oy + point[1], self.zoom)

        def point_for(self, lat, lon):
            ox, oy = map_origin(self.centre, self.zoom, self.size_tuple())
            x, y = project(lat, lon, self.zoom)
            return (int(round(x - ox)), int(round(y - oy)))

        def pin_under(self, point):
            return pin_at(point, self.pins)

        # -- panning, zooming, and the two drags ------------------------------

        def mousePressEvent(self, e):
            pos = e.position().toPoint()
            pin = self.pin_under((pos.x(), pos.y()))
            if self.drawing is not None and e.button() == Qt.LeftButton:
                self.add_vertex(self.position_at((pos.x(), pos.y())))
                return
            if pin is not None and e.button() == Qt.LeftButton:
                # p. 54: a single pin is dragged, a grouped pin is not. The
                # bubble opens on *release*, not here: a press that both starts
                # a drag and puts a modal menu over the map is a press after
                # which the drag can no longer happen.
                self._dragging = pin if len(pin['paths']) == 1 else None
                self._pressed_pin = pin
                self._drag_to = None
                return
            if e.button() == Qt.LeftButton:
                self._pan = (pos.x(), pos.y(), self.centre)
            super().mousePressEvent(e)

        def mouseMoveEvent(self, e):
            pos = e.position().toPoint()
            if self._dragging is not None and (e.buttons() & Qt.LeftButton):
                self._drag_to = (pos.x(), pos.y())
                self.update()
                return
            if self._pan is not None and (e.buttons() & Qt.LeftButton):
                x0, y0, centre = self._pan
                ox, oy = map_origin(centre, self.zoom, self.size_tuple())
                lat, lon = unproject(ox - (pos.x() - x0) + self.width() / 2.0,
                                     oy - (pos.y() - y0) + self.height() / 2.0,
                                     self.zoom)
                self.centre = (clamp_latitude(lat), wrap_longitude(lon))
                self.relayout()
                self.view_changed.emit()
                return
            super().mouseMoveEvent(e)

        def mouseReleaseEvent(self, e):
            if self._dragging is not None and self._drag_to is not None:
                lat, lon = self.position_at(self._drag_to)
                paths = list(self._dragging['paths'])
                self._dragging = self._drag_to = self._pressed_pin = None
                self.pin_moved.emit(paths, lat, lon)
                return
            pressed = self._pressed_pin
            self._dragging = self._drag_to = self._pan = None
            self._pressed_pin = None
            if pressed is not None:
                # Pressed on a pin and let go without moving: that is a click,
                # and a click on a pin is its bubble (p. 57).
                pos = e.position().toPoint()
                self.pin_clicked.emit(pos.x(), pos.y())
                return
            super().mouseReleaseEvent(e)

        def wheelEvent(self, e):
            steps = e.angleDelta().y()
            if steps:
                # Zoom about the cursor, not about the middle: zooming in on a
                # pin should keep that pin under the pointer, which is what
                # every map does and the only thing that makes the wheel usable.
                pos = e.position().toPoint()
                before = self.position_at((pos.x(), pos.y()))
                self.zoom = clamp_map_zoom(self.zoom + (1 if steps > 0 else -1))
                after = self.position_at((pos.x(), pos.y()))
                self.centre = (clamp_latitude(self.centre[0] + before[0] - after[0]),
                               wrap_longitude(self.centre[1] + before[1] - after[1]))
                self.relayout()
                self.view_changed.emit()
                e.accept()
                return
            super().wheelEvent(e)                           # pragma: no cover

        def resizeEvent(self, e):
            self.relayout()
            super().resizeEvent(e)

        # -- the drop that places a photo, p. 54 -------------------------------

        def dragEnterEvent(self, e):
            if e.mimeData().hasFormat(PHOTO_MIME):
                e.acceptProposedAction()
            else:                                           # pragma: no cover
                super().dragEnterEvent(e)

        def dragMoveEvent(self, e):
            if e.mimeData().hasFormat(PHOTO_MIME):
                e.acceptProposedAction()
            else:                                           # pragma: no cover
                super().dragMoveEvent(e)

        def dropEvent(self, e):
            data = e.mimeData()
            if not data.hasFormat(PHOTO_MIME):
                return super().dropEvent(e)                 # pragma: no cover
            paths = [p for p in bytes(data.data(PHOTO_MIME)).decode('utf-8').split('\n') if p]
            pos = e.position().toPoint()
            lat, lon = self.position_at((pos.x(), pos.y()))
            e.acceptProposedAction()
            self.photos_placed.emit(paths, lat, lon)
            return None

        # -- Draw Boundary, p. 57 ----------------------------------------------

        def start_drawing(self):
            """Begin a boundary. Each click adds a segment; the first closes it."""
            self.drawing = []
            self.update()
            return self.drawing

        def add_vertex(self, point):
            """One click of *Draw Boundary*. Returns ``True`` once it has closed.

            Clicking the first point again is what closes the ring, which is the
            guide's own gesture; on screen "the first point again" is within a
            pin's width of it, because nobody hits one pixel twice.
            """
            if self.drawing is None:
                raise RuntimeError('no boundary is being drawn')
            lat, lon = (float(point[0]), float(point[1]))
            if len(self.drawing) >= 3:
                first = self.point_for(*self.drawing[0])
                here = self.point_for(lat, lon)
                if (abs(first[0] - here[0]) <= PIN_GROUP_PX // 2
                        and abs(first[1] - here[1]) <= PIN_GROUP_PX // 2):
                    self.update()
                    self.boundary_closed.emit()
                    return True
            self.drawing.append((lat, lon))
            self.update()
            return False

        def cancel_drawing(self):
            self.drawing = None
            self.update()

        # -- painting -----------------------------------------------------------

        def paintEvent(self, _e):
            p = QPainter(self)
            size = self.size_tuple()
            palette = self.palette()
            p.fillRect(self.rect(), palette.color(QPalette.Base))
            drew_tiles = self._paint_tiles(p, size)
            if not drew_tiles:
                self._paint_graticule(p, size)
            self._paint_boundaries(p)
            self._paint_pins(p)
            if drew_tiles:
                self._paint_attribution(p)

        def _paint_tiles(self, p, size):
            """Returns whether anything was drawn — a hole is not a map."""
            if not self.loader.template:
                return False
            drawn = 0
            for z, x, y, px, py in tiles_for(self.centre, self.zoom, size):
                pm = self.loader.pixmap(z, x, y)
                if pm is not None and not pm.isNull():
                    p.drawPixmap(px, py, pm)
                    drawn += 1
            return drawn > 0

        def _paint_graticule(self, p, size):
            """The default map: the grid, labelled, in the window's own palette."""
            line = QColor(palette_mix(self.palette().color(QPalette.Base),
                                      self.palette().color(QPalette.Text), 0.18))
            p.setPen(QPen(line, 1))
            font = QFont(p.font())
            font.setPointSizeF(max(6.5, font.pointSizeF() - 2))
            for kind, degrees, at in graticule_lines(self.centre, self.zoom, size):
                if kind == 'lon':
                    p.drawLine(at, 0, at, size[1])
                else:
                    p.drawLine(0, at, size[0], at)
            p.setFont(font)
            p.setPen(QPen(palette_mix(self.palette().color(QPalette.Base),
                                      self.palette().color(QPalette.Text), 0.55)))
            for kind, degrees, at in graticule_lines(self.centre, self.zoom, size):
                text = '%g°%s' % (abs(degrees),
                                  ('N' if degrees >= 0 else 'S') if kind == 'lat'
                                  else ('E' if degrees >= 0 else 'W'))
                if kind == 'lon':
                    p.drawText(QRect(at + 3, size[1] - 16, 70, 14),
                               Qt.AlignLeft | Qt.AlignVCenter, text)
                else:
                    p.drawText(QRect(3, at - 15, 70, 14),
                               Qt.AlignLeft | Qt.AlignBottom, text)

        def _paint_boundaries(self, p):
            # The saved outlines first, in a quieter ink than the one being
            # drawn: they are context, and the one under the cursor is the work.
            for name, ring in self.boundaries:
                points = [QPoint(*self.point_for(lat, lon)) for lat, lon in ring]
                if len(points) < 3:
                    continue                                # pragma: no cover
                p.setPen(QPen(QColor(120, 140, 170, 200), 1, Qt.DashLine))
                p.setBrush(QBrush(QColor(120, 140, 170, 28)))
                p.drawPolygon(QPolygonF([q.toPointF() for q in points]))
                p.setPen(QPen(QColor(90, 105, 130)))
                top = min(points, key=lambda q: q.y())
                p.drawText(QRect(top.x() - 80, top.y() - 18, 160, 14),
                           Qt.AlignHCenter | Qt.AlignVCenter, name)
            if not self.drawing:
                return
            points = [QPoint(*self.point_for(lat, lon)) for lat, lon in self.drawing]
            p.setPen(QPen(QColor('#d08030'), 2))
            p.setBrush(QBrush(QColor(208, 128, 48, 40)))
            if len(points) >= 3:
                p.drawPolygon(QPolygonF([q.toPointF() for q in points]))
            elif len(points) == 2:
                p.drawLine(points[0], points[1])
            p.setBrush(QBrush(QColor('#d08030')))
            for n, q in enumerate(points):
                r = 5 if n == 0 else 3        # the first is the one that closes it
                p.drawEllipse(q, r, r)

        def _paint_pins(self, p):
            """One pin per group, with the count on a grouped one (p. 54)."""
            p.setRenderHint(QPainter.Antialiasing, True)
            for pin in self.pins:
                x, y = int(round(pin['x'])), int(round(pin['y']))
                if pin is self._dragging and self._drag_to is not None:
                    x, y = self._drag_to
                grouped = len(pin['paths']) > 1
                p.setPen(QPen(QColor('#ffffff'), 1))
                p.setBrush(QBrush(QColor('#c03a2b' if not grouped else '#2b6cc0')))
                # A teardrop: the circle is the head and the triangle its point,
                # which is the pixel that is actually at the coordinate.
                p.drawPolygon(QPolygonF([QPoint(x, y).toPointF(),
                                         QPoint(x - 6, y - 10).toPointF(),
                                         QPoint(x + 6, y - 10).toPointF()]))
                p.drawEllipse(QPoint(x, y - 16), 8, 8)
                if grouped:
                    p.setPen(QPen(QColor('#ffffff')))
                    f = QFont(p.font())
                    f.setPointSizeF(max(6.0, f.pointSizeF() - 2.5))
                    p.setFont(f)
                    p.drawText(QRect(x - 10, y - 24, 20, 16), Qt.AlignCenter,
                               str(len(pin['paths'])))
            p.setRenderHint(QPainter.Antialiasing, False)

        def _paint_attribution(self, p):
            text = self.attribution()
            if not text:
                return                                      # pragma: no cover
            f = QFont(p.font())
            f.setPointSizeF(max(6.5, f.pointSizeF() - 2))
            p.setFont(f)
            box = QRect(0, self.height() - 16, self.width() - 4, 14)
            p.fillRect(QRect(self.width() - p.fontMetrics().horizontalAdvance(text) - 10,
                             self.height() - 16,
                             p.fontMetrics().horizontalAdvance(text) + 10, 15),
                       QColor(255, 255, 255, 170))
            p.setPen(QPen(QColor('#303030')))
            p.drawText(box, Qt.AlignRight | Qt.AlignVCenter, text)

    class MapView(QWidget):
        """Chapter 4's whole view: the type toolbar, the map, the Photos pane.

        *"A Map view beside the Library"* (p. 53) — so this is the second page of
        the organiser's own stack, not a second window and not a second mode of
        ``Main``. The Library and the Map are two views of one mode of one
        window, and the window's menu bar, docks, geometry and theme are the same
        in both.

        The Photos pane beneath is **the same** :class:`LibraryGrid` class the
        Library is, sharing the same :class:`ThumbnailLoader`: a photo dragged
        out of it onto the map is the gesture p. 54 describes, and a second grid
        implementation would have been a second set of bugs.
        """

        def __init__(self, view=None, parent=None):
            super().__init__(parent if parent is not None else view)
            self.view = view
            loader = view.loader if view is not None else None
            root = QVBoxLayout(self)
            root.setContentsMargins(0, 0, 0, 0)
            root.setSpacing(0)

            bar = QHBoxLayout()
            bar.setContentsMargins(8, 6, 8, 6)
            self.type_box = QComboBox()
            self.type_box.setToolTip(
                'Which tiles the map is drawn on. PAINTcanvas ships with none: '
                'the grid needs no account, no key and no network')
            for key, label, _url, _credit in MAP_TYPES:
                self.type_box.addItem(label, key)
            self.type_box.currentIndexChanged.connect(self._type_chosen)
            bar.addWidget(QLabel('Map:'))
            bar.addWidget(self.type_box)
            self.where_lbl = QLabel('')
            bar.addWidget(self.where_lbl)
            bar.addStretch(1)
            self.fit_btn = QPushButton('Zoom to Photos')
            self.fit_btn.setToolTip('Move the map to where the geo-tagged photos are')
            bar.addWidget(self.fit_btn)
            self.zoom_out_btn = QToolButton()
            self.zoom_out_btn.setText('−')
            self.zoom_out_btn.setToolTip('Zoom Out — more of the world')
            bar.addWidget(self.zoom_out_btn)
            self.zoom_in_btn = QToolButton()
            self.zoom_in_btn.setText('+')
            self.zoom_in_btn.setToolTip('Zoom In — closer to the ground')
            bar.addWidget(self.zoom_in_btn)
            root.addLayout(bar)

            self.canvas = MapCanvas(TileLoader(self), self)
            #: The Photos pane beneath (p. 53), in a splitter so it can be made
            #: as tall as the user wants without the map disappearing.
            self.pane = LibraryGrid(loader, self)
            self.pane.set_cell(96)
            pane_area = QScrollArea()
            pane_area.setWidgetResizable(True)
            pane_area.setWidget(self.pane)
            self.pane.scroll = pane_area
            self.splitter = QSplitter(Qt.Vertical)
            self.splitter.addWidget(self.canvas)
            self.splitter.addWidget(pane_area)
            self.splitter.setStretchFactor(0, 3)
            self.splitter.setStretchFactor(1, 1)
            root.addWidget(self.splitter, 1)

            self.fit_btn.clicked.connect(self.canvas.zoom_to_photos)
            self.zoom_in_btn.clicked.connect(self.canvas.zoom_in)
            self.zoom_out_btn.clicked.connect(self.canvas.zoom_out)
            self.canvas.view_changed.connect(self._say_where)
            self._say_where()

        def _type_chosen(self, index):
            self.canvas.set_map_type(self.type_box.itemData(index))

        def _say_where(self):
            self.where_lbl.setText('%s  ·  z%d'
                                   % (format_position(*self.canvas.centre),
                                      self.canvas.zoom))

        def set_photos(self, rows, boundaries=()):
            """The same rows in both halves: the pins, and the pane they come from."""
            self.canvas.set_photos(rows)
            self.canvas.set_boundaries(boundaries)
            self.pane.set_photos(rows)
            return rows

    class MetadataPanel(QWidget):
        """The Metadata tab (p. 49) — a view of the file, six rows of it typed in.

        Every number and every string on it comes from :func:`metadata_panel`,
        which reads the photo; this widget is a form that renders a list of
        :class:`MetadataField` and hands six of them back. So what the panel
        *says* is tested without a window, and what is tested here is the part
        that can only be: that the greyed rows are disabled, that the six take an
        edit, and that applying one reaches the disk.

        *More Exif* and *More Iptc* are two expanders over
        :func:`raw_metadata` — the file's directories kept apart, which is what
        "the raw structure" means and what an expander is for.
        """

        def __init__(self, view=None, catalogue=None, parent=None):
            super().__init__(parent)
            self.view = view
            self.catalogue = catalogue
            self.photo = None
            self.labels, self.editors = {}, {}
            root = QVBoxLayout(self)
            root.setContentsMargins(6, 6, 6, 6)
            root.setSpacing(4)
            self.heading = QLabel('—')
            self.heading.setWordWrap(True)
            root.addWidget(self.heading)
            for group, title in METADATA_GROUPS:
                head = QLabel(title)
                head.setStyleSheet('font-weight: bold;')
                root.addWidget(head)
                form = QFormLayout()
                form.setContentsMargins(0, 0, 0, 6)
                form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
                for key, label, where, editable in METADATA_FIELDS:
                    if where != group:
                        continue
                    form.addRow(label + ':', self._row_widget(key, editable))
                root.addLayout(form)
            self.apply_btn = QPushButton('Apply')
            self.apply_btn.setToolTip(
                'Write these six fields into the photo’s own EXIF and IPTC')
            self.apply_btn.clicked.connect(self.apply)
            root.addWidget(self.apply_btn)
            self.note = QLabel('')
            self.note.setWordWrap(True)
            root.addWidget(self.note)
            # The two expanders. Collapsed, because the raw structure of a camera
            # JPEG is two hundred rows and the panel above it is the answer to the
            # question that was actually asked.
            self.exif_btn, self.exif_tree = self._expander(root, 'More Exif')
            self.iptc_btn, self.iptc_tree = self._expander(root, 'More Iptc')
            root.addStretch(1)
            self.show_photo(None)

        def _row_widget(self, key, editable):
            if not editable:
                lbl = QLabel('—')
                lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
                self.labels[key] = lbl
                return lbl
            if key == 'rating':
                editor = QSpinBox()
                editor.setRange(0, 5)                     # p. 43: nought to five
                editor.setSuffix(' ★')
            else:
                editor = QLineEdit()
                editor.setPlaceholderText(
                    {'taken_at': 'YYYY-MM-DD HH:MM:SS',
                     'tags': 'Holiday, Holiday/Harbour'}.get(key, ''))
                editor.returnPressed.connect(self.apply)
            # Every one of the six says what it writes and where it goes: these
            # are the controls in this app that change the photo on the disk
            # rather than the Library's idea of it (JAN-724, JAN-852).
            editor.setToolTip(_EDITOR_HINTS[key])
            self.editors[key] = editor
            return editor

        def _expander(self, root, title):
            button = QToolButton()
            button.setText('▸ ' + title)
            button.setCheckable(True)
            button.setToolTip('Show the raw structure the file actually carries')
            tree = QTreeWidget()
            tree.setHeaderHidden(True)
            tree.setMinimumHeight(140)
            tree.hide()
            button.toggled.connect(
                lambda on, b=button, t=tree, n=title: self._expanded(on, b, t, n))
            root.addWidget(button)
            root.addWidget(tree)
            return button, tree

        def _expanded(self, on, button, tree, title):
            button.setText(('▾ ' if on else '▸ ') + title)
            tree.setVisible(bool(on))
            self.refresh_raw()          # fills this one, or empties it

        # -- what it is showing -------------------------------------------

        def show_photo(self, photo=None):
            """Point the panel at one photo, or at nothing.

            Nothing is the honest answer for an empty selection *and* for several:
            the guide's tab is one photo's metadata, and a form showing the first
            of eight selected photos is a form somebody will type into believing
            it applies to all eight.
            """
            self.photo = photo
            fields = self.fields()
            for key, editor in self.editors.items():
                editor.setEnabled(False)
            for key, lbl in self.labels.items():
                lbl.setText('—')
                lbl.setEnabled(False)
            self.apply_btn.setEnabled(False)
            self.note.setText('')
            if not fields:
                self.heading.setText('—')
                self.refresh_raw()
                return []
            self.heading.setText(os.path.basename(
                next(f.value for f in fields if f.key == 'name') or ''))
            for field in fields:
                if field.key in self.labels:
                    self.labels[field.key].setText(field.text)
                    # The guide's grey: a row the file *has* an answer for is
                    # readable, and one it does not is dimmed. Either way it is
                    # not editable, which is what `editable` already said.
                    self.labels[field.key].setEnabled(field.text != '—')
                    continue
                editor = self.editors[field.key]
                editor.setEnabled(field.editable)
                if field.key == 'rating':
                    editor.setValue(int(field.value or 0))
                elif field.key == 'tags':
                    editor.setText(', '.join(field.value or ()))
                elif field.key == 'taken_at':
                    editor.setText('' if not field.value else time.strftime(
                        '%Y-%m-%d %H:%M:%S', time.localtime(field.value)))
                else:
                    editor.setText('' if field.value is None else str(field.value))
            writable = all(f.editable for f in fields if f.key in self.editors)
            self.apply_btn.setEnabled(writable)
            if not writable:
                self.note.setText('This file format cannot carry EXIF or IPTC, '
                                  'so these fields are the Library’s alone.')
            self.refresh_raw()
            return fields

        def fields(self):
            cat = self._catalogue()
            if self.photo is None or cat is None:
                return []
            try:
                return metadata_panel(cat, self.photo)
            except (KeyError, IndexError):          # the photo left the Library
                return []

        def _catalogue(self):
            """The catalogue if one is **already** open, and never one opened here.

            ``open_catalogue()`` would create the SQLite file, and this panel is
            built by ``OrganiserView.docks`` while ``Main.__init__`` is still
            running — so asking it here would have every launch of the *editor*
            create a photo catalogue it never looks at. Measured: the suite grew
            an unclosed connection to Jan's own `library.sqlite3` the moment
            this panel appeared. By the time the panel has a photo to show, the
            Library has been refreshed and the catalogue is open.
            """
            if self.catalogue is not None:
                return self.catalogue
            return getattr(self.view, 'catalogue', None)

        def refresh_raw(self):
            """Fill whichever expander is open. A closed one holds no rows at all.

            Closed and empty rather than closed and stale: the two expanders are
            a read of the file, and a tree still holding the last photo's EXIF
            behind a shut button is a tree that will show it to the next photo
            for the instant between opening and reloading.
            """
            self.exif_tree.clear()
            self.iptc_tree.clear()
            if not (self.exif_btn.isChecked() or self.iptc_btn.isChecked()):
                return {}
            cat = self._catalogue()
            raw = {'exif': {}, 'iptc': {}}
            if self.photo is not None and cat is not None:
                with contextlib.suppress(KeyError, IndexError):
                    raw = raw_metadata(cat.query(
                        'SELECT path FROM photo WHERE id = ?',
                        (cat.photo_id(self.photo),))[0]['path'])
            if self.exif_btn.isChecked():
                for ifd, tags in raw['exif'].items():
                    branch = QTreeWidgetItem([ifd])
                    self.exif_tree.addTopLevelItem(branch)
                    for name, value in tags.items():
                        branch.addChild(QTreeWidgetItem(['%s: %s' % (name, value)]))
                    branch.setExpanded(True)
            if self.iptc_btn.isChecked():
                for name, value in raw['iptc'].items():
                    self.iptc_tree.addTopLevelItem(QTreeWidgetItem(
                        ['%s: %s' % (name, ', '.join(value)
                                     if isinstance(value, list) else value)]))
            return raw

        # -- the write ------------------------------------------------------

        def typed(self):
            """The six, as the editors currently hold them."""
            out = {}
            for key, editor in self.editors.items():
                if key == 'rating':
                    out[key] = editor.value()
                elif key == 'tags':
                    out[key] = [t.strip() for t in editor.text().split(',')
                                if t.strip()]
                elif key == 'taken_at':
                    text = editor.text().strip()
                    out[key] = _as_timestamp(text) if text else None
                else:
                    out[key] = editor.text().strip() or None
            return out

        def apply(self):
            """Write the six into the file, then show what the file now says.

            The panel is re-read from the photo afterwards rather than left
            showing what was typed: if EXIF rounded the date or the format could
            not keep the tags, the panel should say so in the same second rather
            than next time it is opened.
            """
            cat = self._catalogue()
            if self.photo is None or cat is None:
                return None
            try:
                wanted = self.typed()
            except ValueError:
                self.note.setText('That is not a date. Try 2013-08-08 14:30:00.')
                return None
            result = set_metadata(cat, self.photo, **wanted)
            self.show_photo(self.photo)
            if result.skipped:
                self.note.setText(
                    'Written to the Library but not to the file: %s — this format '
                    'has nowhere to keep %s.'
                    % (', '.join(result.skipped),
                       'them' if len(result.skipped) > 1 else 'it'))
            if self.view is not None:
                self.view.refresh()
            return result

    class Slideshow(QWidget):
        """*Creating slideshows*, p. 112 — the selection, full screen, panning.

        A top-level widget and not a page of ``Main``'s stack: full screen means
        over the menu bar, the docks and the status bar, and a stack page is
        inside all three. It is parented to the window all the same, so closing
        PAINTcanvas with a slideshow running takes the slideshow with it.

        Everything about *where* the picture lands is :func:`pan_source_rect`,
        which is five numbers and no Qt — so the panning transition is measured
        without a screen and this class does nothing but blit. Decoding goes
        through the organiser's own :class:`ThumbnailLoader`, which means the GUI
        thread never opens a 24 megapixel file, and the photo after the one on
        screen is asked for while the one on screen is still being looked at.

        The guide gives it two callers. Chapter 7 is View ▸ Slideshow over the
        Library's selection; chapter 4's pin bubble offers "view slideshow" over
        the photos at one pin (p. 57), which is the same widget over a different
        list — hence :meth:`start` taking paths and the class knowing nothing
        about the grid, the catalogue or the map.
        """

        #: Emitted when the show ends, however it ended — Esc, the last photo,
        #: or the window closing under it. The view puts focus back on the grid.
        finished = Signal()

        def __init__(self, loader=None, parent=None, seconds=SLIDE_SECONDS):
            super().__init__(parent)
            self.setWindowFlag(Qt.Window, True)
            self.setWindowTitle('Slideshow')
            self.setAutoFillBackground(True)
            palette = self.palette()
            palette.setColor(QPalette.Window, QColor(0, 0, 0))
            self.setPalette(palette)
            self.setFocusPolicy(Qt.StrongFocus)
            self.loader = loader
            self.paths = []
            self.index = 0
            self.paused = False
            #: 0.0 → 1.0 across one photo's hold. The pan reads it; the timer
            #: moves it; pausing stops the timer and so stops both.
            self.progress = 0.0
            self.seconds = max(0.5, float(seconds))
            self._own_loader = None
            #: Which loader :attr:`decoded` is wired to, so a second ``start``
            #: over the same loader does not stack a second repaint on every
            #: thumbnail the Library decodes for the rest of the session.
            self._connected = None

            self.control = QWidget(self)
            row = QHBoxLayout(self.control)
            row.setContentsMargins(10, 6, 10, 6)
            # Previous / Pause (Play) / Next, in the guide's own order and with
            # the guide's own three labels. The middle one is the one that
            # changes its text, because it is one button with two states and
            # the guide writes it as "Pause (Play)".
            self.prev_btn = QToolButton(); self.prev_btn.setText('◀ Previous')
            self.play_btn = QToolButton(); self.play_btn.setText('❚❚ Pause')
            self.next_btn = QToolButton(); self.next_btn.setText('Next ▶')
            self.close_btn = QToolButton(); self.close_btn.setText('✕ Close')
            self.prev_btn.setToolTip('Previous photo')
            self.play_btn.setToolTip('Pause or resume the slideshow')
            self.next_btn.setToolTip('Next photo')
            self.close_btn.setToolTip('Leave the slideshow (Esc)')
            self.prev_btn.clicked.connect(self.previous_slide)
            self.play_btn.clicked.connect(self.toggle_pause)
            self.next_btn.clicked.connect(self.next_slide)
            self.close_btn.clicked.connect(self.stop)
            for button in (self.prev_btn, self.play_btn, self.next_btn,
                           self.close_btn):
                row.addWidget(button)
            self.caption = QLabel('')
            row.addStretch(1)
            row.addWidget(self.caption)

            self._timer = QTimer(self)
            self._timer.setInterval(40)              # 25 frames a second
            self._timer.timeout.connect(self._tick)

        # -- running it ----------------------------------------------------

        def start(self, paths, loader=None):
            """Show *paths*, full screen, from the first of them.

            Returns the number of photos the show is over; ``0`` and nothing
            happens, because a full-screen black rectangle is not what "select
            one or more thumbnails" was asked to produce.
            """
            paths = [p for p in (paths or []) if os.path.isfile(p)]
            if not paths:
                return 0
            if loader is not None:
                self.loader = loader
            if self.loader is None:
                self.loader = self._own_loader = ThumbnailLoader(self)
            if self.loader is not self._connected:
                self.loader.decoded.connect(self._decoded)
                self._connected = self.loader
            self.paths = list(paths)
            self.index = 0
            self.progress = 0.0
            self.paused = False
            self.play_btn.setText('❚❚ Pause')
            self.showFullScreen()
            self.raise_()
            self.activateWindow()
            self.setFocus()
            self._show_index(0)
            self._timer.start()
            return len(self.paths)

        def _show_index(self, index):
            self.index = index % max(1, len(self.paths))
            self.progress = 0.0
            path = self.paths[self.index]
            self.caption.setText('%s   (%d of %d)'
                                 % (os.path.basename(path), self.index + 1,
                                    len(self.paths)))
            # The one on screen, and then the one after it: the pool is bounded
            # and the queue is short, so pre-fetching exactly one is the whole
            # of "the next photo is ready when this one is done".
            self.loader.pixmap(path, ZOOM_MAX + 1)
            if len(self.paths) > 1:
                self.loader.request(self.paths[(self.index + 1) % len(self.paths)],
                                    'full')
            self.update()

        def _decoded(self, path, _kind):
            if self.paths and path == self.paths[self.index]:
                self.update()

        def _tick(self):
            if self.paused or not self.paths:
                return
            self.progress += self._timer.interval() / 1000.0 / self.seconds
            if self.progress >= 1.0:
                self.next_slide()
            else:
                self.update()

        # -- the slideshow control, p. 112 ----------------------------------

        def next_slide(self):
            """*Next*. Wraps, so a show of three is a show and not a countdown."""
            if not self.paths:
                return None
            self._show_index(self.index + 1)
            return self.index

        def previous_slide(self):
            """*Previous*, and it wraps the other way for the same reason."""
            if not self.paths:
                return None
            self._show_index(self.index - 1)
            return self.index

        def toggle_pause(self):
            """*Pause (Play)* — one button, two states, as the guide writes it.

            Pausing stops the pan as well as the advance. A photo that kept
            creeping across the screen while the control said *Play* would be a
            pause that did not pause.
            """
            self.paused = not self.paused
            self.play_btn.setText('▶ Play' if self.paused else '❚❚ Pause')
            return self.paused

        def stop(self):
            """Leave the slideshow. Esc, the Close button, and ``closeEvent``
            all come through here, so there is one way out and not three."""
            self._timer.stop()
            if self.isVisible():
                self.hide()
            if self._own_loader is not None:
                self._own_loader.close()
                self._own_loader = None
                self.loader = self._connected = None
            self.finished.emit()
            return True

        def keyPressEvent(self, event):
            """Esc leaves "at any time", which is the guide's own promise; the
            arrow keys and the space bar are the control's three buttons under
            the fingers that are already on the keyboard."""
            key = event.key()
            if key == Qt.Key_Escape:
                self.stop()
                return
            if key in (Qt.Key_Right, Qt.Key_Down, Qt.Key_PageDown):
                self.next_slide()
                return
            if key in (Qt.Key_Left, Qt.Key_Up, Qt.Key_PageUp):
                self.previous_slide()
                return
            if key == Qt.Key_Space:
                self.toggle_pause()
                return
            super().keyPressEvent(event)

        def closeEvent(self, event):
            self.stop()
            super().closeEvent(event)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            hint = self.control.sizeHint()
            self.control.setGeometry(
                max(0, (self.width() - hint.width()) // 2),
                max(0, self.height() - hint.height() - 24),
                min(self.width(), hint.width()), hint.height())

        def paintEvent(self, _event):
            painter = QPainter(self)
            painter.fillRect(self.rect(), QColor(0, 0, 0))
            if not self.paths:
                return
            pixmap = self.loader.cached(self.paths[self.index], ZOOM_MAX + 1) \
                if self.loader is not None else None
            if pixmap is None or pixmap.isNull():
                return
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            x, y, w, h = pan_source_rect(pixmap.width(), pixmap.height(),
                                         max(1, self.width()), max(1, self.height()),
                                         self.progress, across=self.index)
            painter.drawPixmap(self.rect(), pixmap, QRect(x, y, w, h))

    class ShareDialog(QDialog):
        """*The Share dialog*, p. 97 — one dialog over every sharing method.

        "Sharing your photos takes place from a single Share dialog", and it
        "changes to be specific to that type of sharing". Both halves are the
        point: a method row at the top, one pane per method underneath, and
        **above both of them the question the guide asks first** — *Items to
        share*: Selection, Quick Album, or a named Album (p. 98). That question
        is the thing section **I**'s export and print paths do not have. They
        share the open document and never ask which photos, because until the
        organiser there was only ever one.

        What the dialog itself decides is nothing. Which photos is
        :func:`share_items`, what a preset means is :data:`SHARE_PRESETS`, the
        copy is :func:`share_export`, the mail is :func:`email_photos` and the
        stamp is :func:`apply_watermarks` — every one of them above and testable
        with no window. This is the form over them.
        """

        def __init__(self, view=None, parent=None, catalogue=None, selection=()):
            super().__init__(parent if parent is not None else view)
            self.setWindowTitle('Share')
            self.view = view
            self.catalogue = catalogue
            self.selection = list(selection)
            self.result_share = None
            root = QVBoxLayout(self)

            # -- how: the method row (p. 97) --------------------------------
            methods = QHBoxLayout()
            self.method_buttons = {}
            for key, label, _verb in SHARE_METHODS:
                button = QToolButton()
                button.setText(label)
                button.setCheckable(True)
                button.setToolTip('Share these photos by %s' % label.lower())
                button.clicked.connect(lambda _on=False, k=key: self.set_method(k))
                methods.addWidget(button)
                self.method_buttons[key] = button
            methods.addStretch(1)
            root.addLayout(methods)

            # -- what: items to share (p. 98), asked before any of the rest ---
            items = QHBoxLayout()
            items.addWidget(QLabel('Items to share:'))
            self.scope_box = QComboBox()
            for key, label in SHARE_SCOPES:
                self.scope_box.addItem(label, key)
            self.scope_box.currentIndexChanged.connect(self._scope_changed)
            items.addWidget(self.scope_box)
            self.album_box = QComboBox()
            self.album_box.setToolTip('Which album to share')
            self.album_box.currentIndexChanged.connect(lambda _n: self._count())
            items.addWidget(self.album_box, 1)
            root.addLayout(items)
            self.count_lbl = QLabel('')
            root.addWidget(self.count_lbl)

            # -- the presets, and the Custom tab beside them (pp. 99, 114) ----
            self.tabs = QTabWidget()
            presets = QWidget()
            preset_box = QVBoxLayout(presets)
            self.preset_list = QListWidget()
            self.preset_list.setToolTip(
                'Presets group the quality, the size and the watermark under one '
                'choice (guide p. 99)')
            preset_box.addWidget(self.preset_list)
            self.tabs.addTab(presets, 'Presets')

            custom = QWidget()
            custom_box = QVBoxLayout(custom)
            custom_box.addWidget(QLabel('Watermarks available'))
            self.available = QListWidget()
            self.available.setSelectionMode(QAbstractItemView.ExtendedSelection)
            for name in watermarks_available():
                self.available.addItem(name)
            custom_box.addWidget(self.available)
            buttons = QHBoxLayout()
            self.add_btn = QPushButton('Add')
            self.remove_btn = QPushButton('Remove')
            self.add_btn.clicked.connect(self.add_watermarks)
            self.remove_btn.clicked.connect(self.remove_watermarks)
            buttons.addWidget(self.add_btn)
            buttons.addWidget(self.remove_btn)
            buttons.addStretch(1)
            custom_box.addLayout(buttons)
            custom_box.addWidget(QLabel('Watermarks used'))
            self.used = QListWidget()
            self.used.setSelectionMode(QAbstractItemView.ExtendedSelection)
            custom_box.addWidget(self.used)
            # p. 115 step 5: "replace placeholder text in the Text field". One
            # field, because every preset's placeholders resolve through the
            # same table and ``[company]`` is the one the guide actually names.
            placeholder = QHBoxLayout()
            placeholder.addWidget(QLabel('Your own text for [company]:'))
            self.company = QLineEdit()
            self.company.setPlaceholderText(WATERMARK_DEFAULTS['company'])
            self.company.setToolTip(
                'Presets carrying [company] show this instead — p. 114’s '
                'watermark placeholders')
            placeholder.addWidget(self.company, 1)
            custom_box.addLayout(placeholder)
            self.tabs.addTab(custom, 'Custom')
            root.addWidget(self.tabs, 1)

            # -- the method's own options (p. 98) -----------------------------
            self.options = QGroupBox('Options')
            form = QFormLayout(self.options)
            self.location = QLineEdit(default_share_dir())
            browse = QPushButton('Browse…')
            browse.clicked.connect(self._browse)
            where = QHBoxLayout()
            where.addWidget(self.location, 1)
            where.addWidget(browse)
            self.location_row = QWidget()
            self.location_row.setLayout(where)
            self.location_label = QLabel('Location:')
            form.addRow(self.location_label, self.location_row)
            # Email's own option, p. 103 step 5: the mail program, or a folder.
            self.attach = QRadioButton('Attach to new email message')
            self.to_folder = QRadioButton('Save to folder')
            self.attach.setChecked(True)
            if not email_available():
                # No mail client on the machine: say so and leave the half that
                # needs none live, rather than offering a button that cannot work.
                self.attach.setEnabled(False)
                self.attach.setText('Attach to new email message '
                                    '(no mail program installed)')
                self.to_folder.setChecked(True)
            form.addRow('Email:', self.attach)
            form.addRow('', self.to_folder)
            root.addWidget(self.options)

            # -- and the one button that does it (p. 100) ---------------------
            self.buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
            self.go = self.buttons.addButton('Export', QDialogButtonBox.AcceptRole)
            self.buttons.rejected.connect(self.reject)
            self.go.clicked.connect(self.share)
            root.addWidget(self.buttons)

            self.method = None
            self.set_method(SHARE_METHODS[0][0])
            self.refresh_albums()

        # -- the dialog reshaping itself, p. 97 ------------------------------

        def set_method(self, method):
            """Switch methods: the preset list, the options and the button text
            all change, and the *Items to share* question above them does not."""
            self.method = method
            for key, button in self.method_buttons.items():
                button.setChecked(key == method)
            self.go.setText(dict((k, v) for k, _l, v in SHARE_METHODS)[method])
            self.preset_list.clear()
            for preset in share_presets(method):
                item = QListWidgetItem(preset['label'])
                item.setData(Qt.UserRole, preset['key'])
                self.preset_list.addItem(item)
            if self.preset_list.count():
                self.preset_list.setCurrentRow(0)
            emailing = method == 'email'
            printing = method == 'print'
            self.attach.setVisible(emailing)
            self.to_folder.setVisible(emailing)
            # Print writes no files, so it has no Location; email has one only
            # for the *Save to folder* half, and export always does (p. 98).
            for widget in (self.location_row, self.location_label):
                widget.setVisible(not printing)
            self._count()
            return method

        def chosen_preset(self):
            item = self.preset_list.currentItem()
            if item is None:
                return {}
            return share_preset(self.method, item.data(Qt.UserRole))

        def chosen_watermarks(self):
            """The Custom tab's *Watermarks used* list, with the user's own text
            already in it — which is what makes p. 114's placeholders real."""
            return [self.used.item(n).text() for n in range(self.used.count())]

        def watermark_values(self):
            typed = self.company.text().strip()
            return {'company': typed} if typed else {}

        def add_watermarks(self):
            """*Add* (p. 114 step 3) — several at once, which is the guide's own
            wording: "select which watermarks you want to use", plural."""
            already = set(self.chosen_watermarks())
            added = []
            for item in self.available.selectedItems():
                if item.text() not in already:
                    self.used.addItem(item.text())
                    added.append(item.text())
            return added

        def remove_watermarks(self):
            """"Remove any unwanted watermarks from the list" (p. 116)."""
            gone = [item.text() for item in self.used.selectedItems()]
            for item in self.used.selectedItems():
                self.used.takeItem(self.used.row(item))
            return gone

        # -- what: p. 98's question, and the count under it -------------------

        def refresh_albums(self):
            """The named albums, for the *Album* answer's drop-down list."""
            self.album_box.clear()
            cat = self._catalogue()
            if cat is not None:
                for row in cat.albums('album'):
                    self.album_box.addItem(row['name'], row['id'])
            self._scope_changed()
            return self.album_box.count()

        def scope(self):
            return self.scope_box.currentData()

        def _scope_changed(self, *_a):
            self.album_box.setEnabled(self.scope() == 'album')
            self._count()

        def items(self):
            """The photos this share is about to act on — :func:`share_items`."""
            cat = self._catalogue()
            if cat is None:
                return list(self.selection) if self.scope() == 'selection' else []
            return share_items(cat, self.scope(), self.selection,
                               self.album_box.currentData())

        def _count(self):
            count = len(self.items())
            self.count_lbl.setText('%d photo%s to share'
                                   % (count, '' if count == 1 else 's'))
            self.go.setEnabled(count > 0)
            return count

        def _catalogue(self):
            if self.catalogue is not None:
                return self.catalogue
            if self.view is not None:
                return self.view.open_catalogue()
            return None

        def _browse(self):
            from PySide6.QtWidgets import QFileDialog
            where = QFileDialog.getExistingDirectory(
                self, 'Where the shared copies go', self.location.text())
            if where:
                self.location.setText(where)
            return where

        # -- and doing it, p. 100 ---------------------------------------------

        def share(self):
            """*Export*, *Print* or *Email*, over the items the question chose.

            Accepts the dialog on success, as p. 100's step does — the sharing
            *is* the dialog's purpose, so finishing it closes it — and leaves it
            open when there was nothing to share, because a dialog that vanishes
            having done nothing is indistinguishable from one that worked.
            """
            paths = self.items()
            if not paths:
                return None
            preset = self.chosen_preset()
            marks = self.chosen_watermarks()
            values = self.watermark_values()
            if self.method == 'print':
                sheets = self.view.print_items(paths, preset, marks, values) \
                    if self.view is not None else None
                # A cancelled print dialog is 0 sheets, and a Share dialog that
                # closed itself on that would have the user believing the
                # photographs went to the printer.
                result = sheets or None
            elif self.method == 'email' and self.attach.isChecked():
                # The copies go to a directory of their own under the system
                # temporary folder and are **left there**: the mail program has
                # only been handed paths, and deleting them on the way out would
                # attach nothing to a message nobody has sent yet.
                prepared = share_export(paths, os.path.join(
                    tempfile.gettempdir(), 'paintcanvas-email'),
                    preset, marks, values, method='email')
                result = email_photos(prepared.copies,
                                      subject='Photos from PAINTcanvas')
            elif self.method == 'email':
                result = share_export(paths, self.location.text(), preset, marks,
                                      values, method='email')
            else:
                result = share_export(paths, self.location.text(), preset, marks,
                                      values, method='export')
            self.result_share = result
            if result is not None:
                self.accept()
            return result

    class ImportGrid(QWidget):
        """The import dialog's grid — a *view* of :class:`ImportSelection` (p. 13).

        A thumbnail per candidate with its tick, and nothing else. No selection,
        no rating, no badges and no flyout, because none of those exist yet for a
        photo that is still on the card: the only question this grid asks is the
        one the guide puts on it, which is whether a photo is coming in.

        It borrows the Library's two halves rather than growing its own. The
        geometry is :func:`library_layout`, so a cell lands where a Library cell
        would, and the pictures come through the same :class:`ThumbnailLoader`
        and therefore the same shared freedesktop cache — which is why importing
        a card is not also rendering every thumbnail a second time, once for this
        window and once for the Library it is about to join.
        """

        #: A tick went on or off, or the grid was pointed at another device.
        ticks_changed = Signal()

        def __init__(self, loader=None, parent=None):
            super().__init__(parent)
            self.selection = ImportSelection([])
            self.cell = 128
            self.loader = loader or ThumbnailLoader(self)
            self.loader.decoded.connect(lambda *_: self.update())
            self._cells = {}
            self.scroll = None
            self.setFocusPolicy(Qt.StrongFocus)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            self.relayout()

        # -- what is on the device -------------------------------------------

        def set_selection(self, selection):
            self.selection = selection
            self.relayout()
            self.ticks_changed.emit()
            return selection

        def paths(self):
            return self.selection.paths

        def ticked(self):
            return self.selection.ticked()

        def path(self, index):
            return self.selection.paths[index]

        # -- the grid ----------------------------------------------------------

        def columns(self):
            width = (self.scroll.viewport().width() if self.scroll is not None
                     else self.width() or 640)
            return grid_columns(width, self.cell)

        def relayout(self):
            self._cells, _heads, height = library_layout(
                [(None, list(range(len(self.selection))))],
                self.columns(), self.cell)
            self.setMinimumHeight(height)
            self.update()

        def resizeEvent(self, e):
            super().resizeEvent(e)
            self.relayout()

        def cell_rects(self):
            return dict(self._cells)

        def tick_rect(self, index):
            """The tick's own box, in the cell's top-left corner.

            Where the Library draws the Quick album's star, for the same reason:
            it is the corner a thumbnail has least in and the one a photograph
            can afford to have a glyph over.
            """
            x, y, w, _h = self._cells[index]
            step = max(12, min(20, self.cell // 7))
            return (x + 2, y + 2, step, step)

        def set_cell(self, px):
            self.cell = clamp_zoom(px)
            self.relayout()

        # -- the tick, and the two buttons over it ------------------------------

        def toggle(self, index):
            path = self.path(index)
            self.selection.set_ticked(path, not self.selection.is_ticked(path))
            self.ticks_changed.emit()
            self.update()
            return self.selection.is_ticked(path)

        def check_all(self):
            self.selection.check_all()
            self.ticks_changed.emit()
            self.update()

        def uncheck_all(self):
            self.selection.uncheck_all()
            self.ticks_changed.emit()
            self.update()

        def _at(self, pos):
            return rect_at((pos.x(), pos.y()), self._cells)

        def mousePressEvent(self, e):
            """The whole cell is the tick.

            Not the glyph alone: there is nothing else to do to a photo on a card,
            so a click anywhere on it can only have meant the one thing, and a
            12 px target for the only gesture in the window would be a window that
            is hard to use for no reason.
            """
            index = self._at(e.position().toPoint())
            if index is not None:
                self.toggle(index)
            else:
                super().mousePressEvent(e)

        def paintEvent(self, _e):
            p = QPainter(self)
            pal = self.palette()
            p.fillRect(self.rect(), pal.color(QPalette.Base))
            for index, (x, y, w, h) in self._cells.items():
                on = self.selection.is_ticked(self.path(index))
                # The *unticked* photo is the one drawn differently, not the
                # ticked one. Every photo on a card arrives ticked, so marking
                # the ticked ones would be a wall of highlight with the two that
                # matter hiding in it; faded means "this one is staying behind"
                # and the grid at rest is an ordinary grid.
                p.setOpacity(1.0 if on else 0.35)
                pm = self.loader.pixmap(self.path(index), self.cell)
                if pm is not None and not pm.isNull():
                    tw, th = fit_within(pm.width(), pm.height(), w)
                    p.drawPixmap(QRect(x + (w - tw) // 2, y + (self.cell - th) // 2,
                                       tw, th), pm)
                else:
                    # The frame the Library draws while a decode is in flight. A
                    # card of a thousand photos is a thousand decodes the pool
                    # hands over as they land, and a grid that drew nothing until
                    # they all had would look broken for the whole of it.
                    p.setPen(QPen(pal.color(QPalette.Mid)))
                    p.drawRect(QRect(x, y, w - 1, self.cell - 1))
                p.setOpacity(1.0)
                tx, ty, tw, th = self.tick_rect(index)
                p.fillRect(QRect(tx, ty, tw, th),
                           pal.color(QPalette.Highlight) if on
                           else QColor(0, 0, 0, 110))
                p.setPen(QColor('#ffffff'))
                p.drawText(QRect(tx, ty, tw, th), Qt.AlignCenter, '☑' if on else '☐')

    class ImportDialog(QDialog):
        """*Importing photos*, p. 13 — the window over a model that was finished first.

        Four things, and the guide's own order: the device, the grid of what is
        on it, Import-or-Include, and the transfer options that choice enables.
        The dialog decides none of them. What is on a device is
        :func:`photo_candidates`, which device there is to pick is
        :func:`import_sources`, the ticks are :class:`ImportSelection` and the
        copying is :func:`import_photos` — every one of them above, and under
        test with no window at all.

        **The greying and the refusal are one table.** :data:`TRANSFER_OPTIONS`
        says which controls *Include* greys, and the same table is what
        :func:`import_photos` refuses by. A dialog that greys a control the model
        would also reject is one bug and not two, and the only way to keep that
        true as either side changes is to have the two sides read from the same
        list — which is what :attr:`option_widgets` is keyed by.
        """

        def __init__(self, view=None, parent=None, catalogue=None, loader=None,
                     sources=None):
            super().__init__(parent if parent is not None else view)
            self.setWindowTitle('Import Photos')
            self.view = view
            self.catalogue = catalogue
            #: The :class:`ImportResult` once *Import* has run, else ``None``.
            self.result_import = None
            #: Which device the grid is currently holding, so that refilling the
            #: picker does not throw away ticks the user has already set.
            self._device = None
            root = QVBoxLayout(self)

            # -- 1. the device picker (p. 13), read off the running desktop ----
            devices = QHBoxLayout()
            devices.addWidget(QLabel('Device:'))
            self.device_box = QComboBox()
            self.device_box.setToolTip(
                'Which card, camera, USB drive or disc to bring photos in from')
            self.device_box.currentIndexChanged.connect(self._device_changed)
            devices.addWidget(self.device_box, 1)
            browse = QPushButton('Browse…')
            browse.setToolTip('Any other folder or local drive')
            browse.clicked.connect(self.browse_for_device)
            devices.addWidget(browse)
            refresh = QPushButton('Refresh')
            refresh.setToolTip('Look again — a card plugged in since this opened')
            refresh.clicked.connect(lambda: self.look_again())
            devices.addWidget(refresh)
            root.addLayout(devices)

            # -- 2. the grid, with Check All / Uncheck All over it --------------
            over = QHBoxLayout()
            self.count_lbl = QLabel('')
            over.addWidget(self.count_lbl)
            over.addStretch(1)
            self.check_btn = QPushButton('Check All')
            self.check_btn.clicked.connect(lambda: self.grid.check_all())
            over.addWidget(self.check_btn)
            self.uncheck_btn = QPushButton('Uncheck All')
            self.uncheck_btn.clicked.connect(lambda: self.grid.uncheck_all())
            over.addWidget(self.uncheck_btn)
            root.addLayout(over)

            self.grid = ImportGrid(loader if loader is not None else
                                   (view.loader if view is not None else None), self)
            self.area = QScrollArea()
            self.area.setWidgetResizable(True)
            self.area.setWidget(self.grid)
            self.grid.scroll = self.area
            self.grid.ticks_changed.connect(self._count)
            root.addWidget(self.area, 1)

            # -- 3. Import or Include, p. 16 ------------------------------------
            modes = QHBoxLayout()
            self.import_mode = QRadioButton('Import — copy them into a folder')
            self.include_mode = QRadioButton('Include — leave them where they are')
            self.import_mode.setChecked(True)
            self.import_mode.toggled.connect(self._mode_changed)
            modes.addWidget(self.import_mode)
            modes.addWidget(self.include_mode)
            modes.addStretch(1)
            root.addLayout(modes)

            # -- the transfer options the choice enables ------------------------
            self.options = QGroupBox('Transfer options')
            form = QFormLayout(self.options)
            self.dest = QLineEdit(os.path.expanduser('~/Pictures'))
            dest_browse = QPushButton('Browse…')
            dest_browse.clicked.connect(self.browse_for_dest)
            where = QHBoxLayout()
            where.addWidget(self.dest, 1)
            where.addWidget(dest_browse)
            self.dest_row = QWidget()
            self.dest_row.setLayout(where)
            form.addRow('Copy to:', self.dest_row)
            self.rename = QLineEdit()
            self.rename.setPlaceholderText('holiday-{n:03d}{ext}')
            self.rename.setToolTip(
                'Rename as they come in — {n} is the number, {name} the old name '
                'and {ext} the extension')
            form.addRow('Rename:', self.rename)
            self.delete_from_device = QCheckBox(
                'Delete from the device once the copy is verified')
            form.addRow('', self.delete_from_device)
            #: Keyed by :data:`TRANSFER_OPTIONS`, which is the point — see the
            #: class docstring. ``dest`` greys the row and not the field, so the
            #: Browse… button beside it goes with it.
            self.option_widgets = {'dest': self.dest_row,
                                   'rename': self.rename,
                                   'delete_from_device': self.delete_from_device}
            root.addWidget(self.options)

            # -- 4. tag-on-import, p. 13 ----------------------------------------
            tags = QHBoxLayout()
            tags.addWidget(QLabel('Tag them:'))
            self.tags = QLineEdit()
            self.tags.setPlaceholderText('Holiday, Harbour')
            self.tags.setToolTip(
                'Tags every photo coming in gets, on top of any the files '
                'already carry')
            tags.addWidget(self.tags, 1)
            tags.addStretch(0)
            root.addLayout(tags)

            self.buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
            self.go = self.buttons.addButton('Import', QDialogButtonBox.AcceptRole)
            self.buttons.rejected.connect(self.reject)
            self.go.clicked.connect(self.run_import)
            root.addWidget(self.buttons)

            self.refresh_devices(sources)
            self._mode_changed()

        # -- 1. the device picker ------------------------------------------------

        def refresh_devices(self, sources=None):
            """Fill the picker off the desktop, keeping the device already chosen.

            *sources* is for the suite, which has no card to plug in: a list of
            :class:`ImportSource` stands in for what the desktop reports, and
            everything after this line is the running dialog.
            """
            if sources is None:
                sources = import_sources()
            was = self.device_box.currentData()
            self.device_box.blockSignals(True)
            self.device_box.clear()
            for source in sources:
                self.device_box.addItem(self._device_label(source), source.path)
            self.device_box.blockSignals(False)
            if was is not None and self.device_box.findData(was) >= 0:
                self.device_box.setCurrentIndex(self.device_box.findData(was))
            else:
                # ``setCurrentIndex(0)`` after a ``clear()`` is not a change, so
                # it would not reach ``_device_changed`` — the first device has
                # to be read in explicitly or the grid opens empty beside a
                # picker that is showing the card.
                self._device_changed()
            return self.device_box.count()

        @staticmethod
        def _device_label(source):
            """What the picker calls a device: its name, then what it is.

            The volume label on its own is what the file manager shows and is
            what Jan recognises; the kind is appended because p. 13's list keeps
            a disc apart from a card and so should the one control that stands
            for both.
            """
            kind = {'disc': 'disc', 'device': 'card or drive'}.get(source.kind)
            return '%s (%s)' % (source.label, kind) if kind else source.label

        def device(self):
            """The folder the grid is reading, or ``None`` if there is none."""
            return self.device_box.currentData()

        def set_device(self, path):
            """Point the grid at *path*, adding it to the picker if it is new."""
            path = os.path.abspath(path)
            at = self.device_box.findData(path)
            if at < 0:
                self.device_box.blockSignals(True)
                self.device_box.addItem(
                    self._device_label(ImportSource(path, kind='folder')), path)
                self.device_box.blockSignals(False)
                at = self.device_box.count() - 1
            if self.device_box.currentIndex() == at:
                self._device_changed()
            else:
                self.device_box.setCurrentIndex(at)
            return path

        def look_again(self):
            """The *Refresh* button: the device list, and this device's photos.

            Both, because the two things it is pressed for are a card plugged in
            since the window opened and a card written to since it was read.
            """
            count = self.refresh_devices()
            self.reload()
            return count

        def browse_for_device(self):
            """*Browse…* — p. 13's "another local drive", which is any folder."""
            from PySide6.QtWidgets import QFileDialog
            start = self.device() or os.path.expanduser('~')
            path = QFileDialog.getExistingDirectory(
                self, 'Which folder or drive to import from', start)
            return self.set_device(path) if path else None

        def _device_changed(self, *_a):
            """Read a *different* device in. The same one again is left alone, so
            that refilling the picker does not drop ticks the user has set."""
            if self.device() == self._device:
                return self.grid.paths()
            return self.reload()

        def reload(self):
            """What is on the chosen device, read again, every photo ticked."""
            self._device = path = self.device()
            candidates = photo_candidates(path) if path else []
            self.grid.set_selection(ImportSelection(candidates))
            return candidates

        # -- 2. the grid's count ---------------------------------------------------

        def _count(self):
            ticked, total = len(self.grid.ticked()), len(self.grid.paths())
            if not total:
                self.count_lbl.setText('No photos on this device'
                                       if self.device() else 'No device')
            else:
                self.count_lbl.setText('%d of %d photo%s ticked'
                                       % (ticked, total, '' if total == 1 else 's'))
            for widget in (self.check_btn, self.uncheck_btn):
                widget.setEnabled(bool(total))
            self.go.setEnabled(bool(ticked))
            return ticked

        # -- 3. Import or Include, and the greying ----------------------------------

        def mode(self):
            return 'import' if self.import_mode.isChecked() else 'include'

        def set_mode(self, mode):
            if mode not in ('import', 'include'):
                raise ValueError("mode is 'import' or 'include', not %r" % (mode,))
            (self.import_mode if mode == 'import' else self.include_mode) \
                .setChecked(True)
            return self.mode()

        def _mode_changed(self, *_a):
            """Grey exactly what :func:`import_photos` would refuse, and no more."""
            importing = self.mode() == 'import'
            for key, _label in TRANSFER_OPTIONS:
                self.option_widgets[key].setEnabled(importing)
            self.options.setToolTip(
                '' if importing else
                'Include leaves the photos where they are, so there is nothing '
                'to copy, rename or delete (guide p. 16)')
            self.go.setText('Import' if importing else 'Include')
            self._count()
            return importing

        def transfer_options(self):
            """The keywords to hand :func:`import_photos`, as the controls stand.

            Under *Include* this is empty — not "the fields, ignored". A greyed
            field whose value is still passed is the bug the model's refusal
            exists to catch, and a dialog that relied on being caught would be
            relying on an exception the user would then see.
            """
            if self.mode() == 'include':
                return {}
            return {'dest': self.dest.text().strip() or None,
                    'rename': self.rename.text().strip() or None,
                    'delete_from_device': self.delete_from_device.isChecked()}

        def browse_for_dest(self):
            from PySide6.QtWidgets import QFileDialog
            where = QFileDialog.getExistingDirectory(
                self, 'Where the imported photos go', self.dest.text())
            if where:
                self.dest.setText(where)
            return where

        # -- 4. tag-on-import, and doing it -------------------------------------------

        def chosen_tags(self):
            """The tag field, split the way the Library's own tag paths are."""
            return [t.strip() for t in self.tags.text().split(',') if t.strip()]

        def _catalogue(self):
            if self.catalogue is not None:
                return self.catalogue
            if self.view is not None:
                return self.view.open_catalogue()
            return None

        def run_import(self):
            """Bring the ticked photos in, then close — :func:`import_photos`.

            A failed import leaves the dialog standing, as the Share dialog does
            and for the same reason: a window that vanished having done nothing
            is indistinguishable from one that worked.
            """
            cat = self._catalogue()
            if cat is None or not self.grid.ticked():
                return None
            try:
                result = import_photos(cat, self.grid.selection, mode=self.mode(),
                                       tags=self.chosen_tags(),
                                       **self.transfer_options())
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, 'Import', str(exc))
                return None
            self.result_import = result
            if self.view is not None:
                self.view.refresh()
            self.accept()
            return result

    class OrganiserView(QWidget):
        """The organiser mode's whole central widget — index 1 of ``Main``'s stack.

        It owns the grid, the magnification slider with Zoom In / Zoom Out either
        side of it (p. 23), the Map view beside it (p. 53), the two docks the
        mode swaps in, and the two menus the mode swaps in. It reaches the editor
        through ``Main``'s public methods only — ``open_in_editor`` and
        ``_set_mode`` — which is the module boundary the design note's part 5 is
        there to hold in place.

        **The Library and the Map are two views of this one widget**, on a stack
        of its own (``self.views``), which is the shape p. 53 asks for: *"a Map
        view beside the Library"*. Not a second window and not a second mode of
        ``Main`` — the menu bar, the docks, the geometry, the theme and the
        selection are the same in both, and switching costs a
        ``setCurrentIndex``.
        """

        def __init__(self, win=None, catalogue=None, parent=None):
            super().__init__(parent if parent is not None else win)
            self.win = win
            self.catalogue = catalogue
            self.loader = ThumbnailLoader(self)
            self.grid = LibraryGrid(self.loader, self)
            root = QVBoxLayout(self)
            root.setContentsMargins(0, 0, 0, 0)
            root.setSpacing(0)

            bar = QHBoxLayout()
            bar.setContentsMargins(8, 6, 8, 6)
            self.count_lbl = QLabel('')
            bar.addWidget(self.count_lbl)
            bar.addStretch(1)
            # "From above your workspace, click Share" — p. 100 step 2, and the
            # same sentence opens every one of chapter 7's methods. A button on
            # the Library's own bar rather than only a menu entry, because that
            # is where the guide puts it and it is the gesture the whole chapter
            # hangs off.
            self.share_btn = QToolButton()
            self.share_btn.setText('Share…')
            self.share_btn.setToolTip(
                'Share — export, print or email the selection, an album or the '
                'Quick album')
            self.share_btn.clicked.connect(self.share)
            bar.addWidget(self.share_btn)
            # *Creating slideshows*, p. 112. Beside Share because they are the
            # two things chapter 7 does with a selection, and because the guide
            # reaches both of them from above the workspace.
            self.slideshow_btn = QToolButton()
            self.slideshow_btn.setText('Slideshow')
            self.slideshow_btn.setToolTip(
                'Slideshow — the selected photos full screen, Esc to leave')
            self.slideshow_btn.clicked.connect(self.slideshow)
            bar.addWidget(self.slideshow_btn)
            # *Smart search*, p. 5. On the Library's own bar and not on the
            # Organize tab, because it is the one narrowing gesture that is not
            # a node: chapter 5 filters by what you clicked, this is typing.
            self.search_box = QLineEdit()
            self.search_box.setPlaceholderText('Search names, captions and tags')
            self.search_box.setClearButtonEnabled(True)
            # A range and not a fixed width. Three cards have each added a
            # control to this bar, and a bar made of fixed widths sets a floor
            # under the whole window: at JAN-854 the organiser could not be
            # narrower than 582 px, which is a window Jan cannot have. The
            # register's own paging case is what noticed.
            self.search_box.setMinimumWidth(110)
            self.search_box.setMaximumWidth(220)
            self.search_box.setToolTip(
                'Smart search — key words over file names, captions and tags')
            self.search_box.textChanged.connect(self.set_search)
            bar.addWidget(self.search_box)
            # Library / Map, in the guide's own order. Two buttons and not a
            # combo box, because there are two and both should be one click.
            self.library_btn = QToolButton()
            self.library_btn.setText('Library')
            self.library_btn.setCheckable(True)
            self.library_btn.setChecked(True)
            self.library_btn.setToolTip('The thumbnail grid')
            self.library_btn.clicked.connect(lambda: self.set_view('library'))
            bar.addWidget(self.library_btn)
            self.map_btn = QToolButton()
            self.map_btn.setText('Map')
            self.map_btn.setCheckable(True)
            self.map_btn.setToolTip('Where the geo-tagged photos were taken')
            self.map_btn.clicked.connect(lambda: self.set_view('map'))
            bar.addWidget(self.map_btn)
            # Zoom Out, the slider, Zoom In — in the guide's own order, which is
            # why these are three controls and not a combo box.
            self.zoom_out_btn = QToolButton()
            self.zoom_out_btn.setText('−')
            self.zoom_out_btn.setToolTip('Zoom Out — smaller thumbnails')
            self.zoom_out_btn.clicked.connect(self.zoom_out)
            bar.addWidget(self.zoom_out_btn)
            self.zoom = QSlider(Qt.Horizontal)
            self.zoom.setRange(ZOOM_MIN, ZOOM_MAX)
            self.zoom.setSingleStep(ZOOM_STEP)
            self.zoom.setPageStep(ZOOM_STEP * 2)
            self.zoom.setMinimumWidth(80)
            self.zoom.setMaximumWidth(160)
            self.zoom.setToolTip('Magnification — how big each thumbnail is drawn')
            self.zoom.valueChanged.connect(self.grid.set_cell)
            bar.addWidget(self.zoom)
            self.zoom_in_btn = QToolButton()
            self.zoom_in_btn.setText('+')
            self.zoom_in_btn.setToolTip('Zoom In — larger thumbnails')
            self.zoom_in_btn.clicked.connect(self.zoom_in)
            bar.addWidget(self.zoom_in_btn)
            root.addLayout(bar)

            self.area = QScrollArea()
            self.area.setWidgetResizable(True)
            self.area.setWidget(self.grid)
            self.grid.scroll = self.area

            # Index 0 the Library, index 1 the Map — p. 53's "beside".
            self.views = QStackedWidget()
            self.views.addWidget(self.area)
            self.map = MapView(self)
            self.views.addWidget(self.map)
            root.addWidget(self.views, 1)
            #: ``'library'`` or ``'map'``.
            self.view_mode = 'library'
            self._map_fitted = False

            self.zoom.setValue(self.grid.cell)
            for grid in (self.grid, self.map.pane):
                grid.activated.connect(self.open_in_editor)
                grid.selection_changed.connect(self._refresh_metadata)
                grid.map_requested.connect(self._map_requested)
                grid.quick_toggled.connect(self._quick_toggled)
                grid.customContextMenuRequested.connect(
                    lambda pos, g=grid: self._photo_menu(g, pos))
            self.grid.delete_requested.connect(self.delete_selection)
            self.grid.rate_requested.connect(self.rate_selection)
            self.grid.stack_toggled.connect(self._stack_toggled)
            self.map.pane.delete_requested.connect(self.delete_selection)
            self.map.canvas.photos_placed.connect(self.place_on_map)
            self.map.canvas.pin_moved.connect(self.place_on_map)
            self.map.canvas.pin_clicked.connect(self._pin_clicked)
            self.map.canvas.boundary_closed.connect(self.finish_boundary)
            self._organize_tree = None
            self.metadata = None
            #: ``None``, else ``('folder', path)``, ``('album', id)``,
            #: ``('tag', id)``, ``('date', day)``, ``('quick', key)`` or
            #: ``('rating', stars)`` — the **one** node the Organize tab was last
            #: on. It is what *Auto* grouping (p. 35) follows and what
            #: :meth:`chosen_folder` and its two siblings read, both of which are
            #: questions about a single node; which photos the Library shows is
            #: :attr:`filters` and can be several.
            self.scope = None
            #: Chapter 5's filter set: ``{category: (key, …)}``, intersected
            #: across categories and unioned within one — :func:`filter_rows`.
            #: A dict and not six attributes because *composition* is the
            #: chapter's own claim (p. 5) and six attributes is six places to
            #: forget one.
            self.filters = {}
            #: *Smart search*, p. 5 — the keyword box's text, applied after the
            #: filters and over the whole catalogue.
            self.search_text = ''
            self._scoping = False
            #: View ▸ Sort By (p. 34) and View ▸ Group By (p. 35). The sort is
            #: applied to the rows the catalogue returns; the grouping is handed
            #: to the grid, which bands what it is given.
            self.sort_key = SORT_DEFAULT
            self.sort_descending = False
            #: ``'auto'`` is kept here as itself rather than resolved on the
            #: spot, because *Auto* has to keep following the Organize tab as the
            #: tab changes — resolving it once would make it "whatever was
            #: selected when you chose Auto", which is not what p. 35 says.
            self.group_choice = None
            #: Which stacks are open (p. 38), by stack id.
            self.expanded_stacks = set()
            self._sort_actions = self._group_actions = ()
            #: The running slideshow (p. 112), built on first use. One per view:
            #: two full-screen windows over the same Library is not a thing the
            #: guide offers and is a second Esc the user has to find.
            self.show_window = None

        # -- the catalogue behind it -----------------------------------------

        def open_catalogue(self):
            if self.catalogue is None:
                os.makedirs(data_dir(), exist_ok=True)
                self.catalogue = Catalogue()
            return self.catalogue

        def refresh(self):
            """Reload both views, the Organize tab and the count from the catalogue.

            The order of the three steps is the order the guide's View menu puts
            them in, and it matters: the filters decide *which* photos (ch. 5),
            Sort By decides their order (p. 34), stacks decide which of them are
            a cell of their own (p. 38), and Group By bands what is left (p. 35).
            Sorting after collapsing would sort the stack tops among themselves
            and then have to put the expanded members back somewhere; sorting
            first and collapsing second keeps a stack where its top sorted to.
            """
            cat = self.open_catalogue()
            rows = self.scoped_rows(cat.library_rows())
            rows = sort_rows(rows, self.sort_key, self.sort_descending)
            rows = collapse_stacks(rows, self.expanded_stacks)
            self.grid.set_group_key(self.group_key())
            self.grid.set_photos(rows)
            # The Map's pins and its Photos pane are the same rows under the same
            # scope: a folder chosen on the Organize tab narrows the map too, or
            # the two views would be showing two different libraries.
            self.map.set_photos(rows, cat.boundaries())
            pinned = sum(1 for r in rows if r.get('lat') is not None)
            self.count_lbl.setText(
                '%d photo%s%s' % (len(rows), '' if len(rows) == 1 else 's',
                                  ', %d on the map' % pinned if pinned else ''))
            self._refresh_organize()
            return rows

        # -- Sorting photos, p. 34 --------------------------------------------

        def set_sort(self, key=None, descending=None):
            """View ▸ Sort By. Returns ``(key, descending)`` as it now stands."""
            if key is not None:
                if key not in SORT_COLUMNS:
                    raise ValueError('no such sort: %r' % (key,))
                self.sort_key = key
            if descending is not None:
                self.sort_descending = bool(descending)
            self.refresh()
            return (self.sort_key, self.sort_descending)

        def sort_menu(self, win=None):
            """View ▸ Sort By (p. 34): the six criteria, then Ascending/Descending.

            One checkable entry per criterion in the guide's order, and the
            direction as two more at the bottom rather than as a modifier on each
            — which is how the guide draws it, and it is also the only shape that
            does not need twelve entries.
            """
            m = QMenu('&Sort By', win if win is not None else self)
            actions = []
            for key, label, _column in SORT_FIELDS:
                a = m.addAction(label)
                a.setCheckable(True)
                a.setChecked(key == self.sort_key)
                a.triggered.connect(lambda _on=False, k=key: self._sort_chosen(k))
                actions.append((key, a))
            m.addSeparator()
            for down, label in ((False, 'Ascending'), (True, 'Descending')):
                a = m.addAction(label)
                a.setCheckable(True)
                a.setChecked(down == self.sort_descending)
                a.triggered.connect(
                    lambda _on=False, d=down: self._sort_direction_chosen(d))
                actions.append(('descending' if down else 'ascending', a))
            self._sort_actions = tuple(actions)
            return m

        def _sort_chosen(self, key):
            self.set_sort(key)
            self._tick(self._sort_actions, key, SORT_KEYS)

        def _sort_direction_chosen(self, descending):
            self.set_sort(descending=descending)
            self._tick(self._sort_actions, 'descending' if descending else 'ascending',
                       ('ascending', 'descending'))

        # -- Grouping photos, p. 35 -------------------------------------------

        def set_group(self, choice, descending=None):
            """View ▸ Group By: one of :data:`GROUP_KEYS`, ``None``, or ``'auto'``."""
            if choice not in (None, 'auto') and choice not in GROUP_KEYS:
                raise ValueError('no such grouping: %r' % (choice,))
            self.group_choice = choice
            if descending is not None:
                self.grid.set_group_descending(descending)
            self.refresh()
            return self.group_key()

        def group_key(self):
            """What the grid should band by *now* — Auto resolved against the tab.

            Resolved on every refresh rather than when Auto was chosen, which is
            the whole of "an Auto that follows what is selected on the Organize
            tab": choosing Auto and then clicking a folder has to band by folder,
            and so does clicking an album after that.
            """
            if self.group_choice != 'auto':
                return self.group_choice
            if self.scope is None:
                return None
            return AUTO_GROUP_FOR.get(self.scope[0])

        def group_menu(self, win=None):
            """View ▸ Group By (p. 35): the nine keys, None, Auto, and a direction."""
            m = QMenu('&Group By', win if win is not None else self)
            actions = []
            for key, label in GROUP_FIELDS:
                a = m.addAction(label)
                a.setCheckable(True)
                a.setChecked(key == self.group_choice)
                a.triggered.connect(lambda _on=False, k=key: self._group_chosen(k))
                actions.append((key, a))
            m.addSeparator()
            for choice, label in ((None, 'None'), ('auto', 'Auto')):
                a = m.addAction(label)
                a.setCheckable(True)
                a.setChecked(choice == self.group_choice)
                a.triggered.connect(lambda _on=False, c=choice: self._group_chosen(c))
                actions.append((choice, a))
            m.addSeparator()
            for down, label in ((False, 'Ascending'), (True, 'Descending')):
                a = m.addAction(label)
                a.setCheckable(True)
                a.setChecked(down == self.grid.group_descending)
                a.triggered.connect(
                    lambda _on=False, d=down: self._group_direction_chosen(d))
                actions.append(('descending' if down else 'ascending', a))
            self._group_actions = tuple(actions)
            return m

        def _group_chosen(self, choice):
            self.set_group(choice)
            self._tick(self._group_actions, choice, GROUP_KEYS + (None, 'auto'))

        def _group_direction_chosen(self, descending):
            self.set_group(self.group_choice, descending)
            self._tick(self._group_actions,
                       'descending' if descending else 'ascending',
                       ('ascending', 'descending'))

        @staticmethod
        def _tick(actions, chosen, among):
            """Keep a set of checkable menu entries behaving as one radio group.

            ``QActionGroup`` would do this, and does not: these menus are rebuilt
            whenever the window asks for one, and an action group outliving its
            actions is how the second menu ends up unable to tick anything.
            """
            for key, action in actions:
                if key in among:
                    action.setChecked(key == chosen)

        def collapse_band(self, title=None, collapse=True):
            """Roll a band up by *title*, or the band the current photo is in."""
            n = (self.grid.band_of(self.grid.current) if title is None
                 else self.grid.band_index(title))
            if n is None:
                return None
            return self.grid.collapse_band(n, collapse)

        # -- Library / Map, two views of one window (p. 53) -------------------

        def set_view(self, which):
            """Show the Library grid or the Map. Returns the view now showing."""
            which = 'map' if which == 'map' else 'library'
            self.view_mode = which
            self.views.setCurrentIndex(1 if which == 'map' else 0)
            self.library_btn.setChecked(which == 'library')
            self.map_btn.setChecked(which == 'map')
            # The magnification slider is the grid's, and the Map has a zoom of
            # its own on its own bar; leaving a dead slider on the bar is the
            # kind of control JAN-724 is about.
            for widget in (self.zoom, self.zoom_in_btn, self.zoom_out_btn):
                widget.setVisible(which == 'library')
            # The first time the Map is opened it goes to where the photos are.
            # After that it stays where the user left it: a view that re-fitted
            # every time would undo the pan they just made.
            if which == 'map' and not self._map_fitted:
                self._map_fitted = self.map.canvas.zoom_to_photos()
            return which

        def show_on_map(self, path=None):
            """Switch to the Map and centre it on one photo. ``False`` if un-tagged."""
            if path is None:
                chosen = self.selected_paths()
                path = chosen[0] if chosen else None
            row = None
            for candidate in self.map.canvas.rows:
                if candidate['path'] == path:
                    row = candidate
                    break
            self.set_view('map')
            if row is None or row.get('lat') is None:
                return False
            self.map.canvas.set_centre(row['lat'], row['lon'])
            if self.map.canvas.zoom < 10:
                self.map.canvas.set_zoom(12)
            return True

        def active_grid(self):
            """Whichever thumbnail grid the user is looking at.

            Every operation in chapters 3 to 7 is over *the selection* (p. 24),
            and the Map's Photos pane is a selection too — a photo picked there
            and sent to the editor, tagged or deleted must mean the same thing it
            does in the Library. One accessor rather than twenty call sites that
            each have to remember which view is up.
            """
            return self.map.pane if self.view_mode == 'map' else self.grid

        def selected_paths(self):
            return self.active_grid().selected_paths()

        # -- zoom -------------------------------------------------------------

        def zoom_in(self):
            self.zoom.setValue(clamp_zoom(self.grid.cell + ZOOM_STEP))
            return self.grid.cell

        def zoom_out(self):
            self.zoom.setValue(clamp_zoom(self.grid.cell - ZOOM_STEP))
            return self.grid.cell

        # -- chapter 6's hand-off ----------------------------------------------

        def open_in_editor(self, path=None):
            """Ask the one window to show the editor with this photo open.

            A method call and not a process: there is no other program to launch,
            nothing to register a file type with, and nothing to wait on. This is
            the whole of *Editing photos in Serif PhotoPlus* (p. 89) under the
            shape Jan chose on JAN-793.
            """
            if path is None:
                chosen = self.selected_paths()
                path = chosen[0] if chosen else None
            if not path or self.win is None:
                return False
            return bool(self.win.open_in_editor(path))

        def invalidate(self, path):
            """The editor saved this photo, so its thumbnail is a lie. Drop it."""
            gone = self.loader.invalidate(path)
            self.grid.update()
            return gone

        def _map_requested(self, path):
            """The 📍 badge on a thumbnail (p. 32) — show me where that was."""
            self.show_on_map(path)

        # -- chapter 4: geo-tagging (p. 54) ------------------------------------

        def place_on_map(self, paths, lat, lon):
            """A photo dropped on the map, or a pin dragged. Writes the files.

            Both gestures are this one call, because both mean the same thing:
            *this photo was taken here*. What comes back says what reached the
            disk, and a format that cannot carry a position says so rather than
            leaving the Library quietly disagreeing with the photo.
            """
            cat = self.open_catalogue()
            known = {row['path'] for row in self.map.canvas.rows}
            paths = [p for p in paths if p in known]
            if not paths:
                return None
            result = set_geotag(cat, paths, lat, lon)
            self.refresh()
            if self.win is not None:
                note = '%s placed at %s' % (
                    os.path.basename(paths[0]) if len(paths) == 1
                    else '%d photos' % len(paths), format_position(lat, lon))
                if result.skipped:
                    note += (' — %d could not carry it in the file, so the '
                             'Library holds it alone' % len(result.skipped))
                self.win.statusBar().showMessage(note, 6000)
            return result

        def delete_geotag(self, paths=None):
            """*Delete Geo-Tag* (p. 54) — the pin's bubble and the thumbnail menu."""
            paths = self.selected_paths() if paths is None else list(paths)
            tagged = {row['path'] for row in self.map.canvas.rows
                      if row.get('lat') is not None}
            paths = [p for p in paths if p in tagged]
            if not paths:
                return None
            result = clear_geotag(self.open_catalogue(), paths)
            self.refresh()
            if self.win is not None:
                self.win.statusBar().showMessage(
                    'Geo-tag deleted from %s'
                    % (os.path.basename(paths[0]) if len(paths) == 1
                       else '%d photos' % len(paths)), 4000)
            return result

        def _pin_clicked(self, x, y):
            pin = self.map.canvas.pin_under((x, y))
            if pin is None:
                return                                      # pragma: no cover
            self.pin_menu(pin).exec(self.map.canvas.mapToGlobal(QPoint(x, y)))

        def pin_menu(self, pin):
            """The pin's bubble (p. 57), as a menu rather than a floating card.

            The guide gives the bubble *view slideshow* and *Delete Geo-Tag*;
            both are here, and the slideshow is chapter 7's own
            :meth:`slideshow` called with the pin's list rather than a second
            one — which is what that method's docstring already said this would
            do. The hand-off to the editor is the third entry, because every
            other thumbnail in the app has it.
            """
            paths = list(pin['paths'])
            menu = QMenu(self.map.canvas)
            header = menu.addAction(
                os.path.basename(paths[0]) if len(paths) == 1
                else '%d photos here' % len(paths))
            header.setEnabled(False)
            where = menu.addAction(format_position(pin['lat'], pin['lon']))
            where.setEnabled(False)
            menu.addSeparator()
            if len(paths) == 1:
                menu.addAction('Open in the &Editor',
                               lambda: self.open_in_editor(paths[0]))
            menu.addAction('&View Slideshow', lambda: self.slideshow(paths))
            menu.addAction('&Delete Geo-Tag', lambda: self.delete_geotag(paths))
            if len(paths) > 1:
                # p. 54 is explicit: a grouped pin is not dragged. Saying so is
                # better than a drag that silently does nothing.
                note = menu.addAction('Grouped pins cannot be dragged — zoom in')
                note.setEnabled(False)
            return menu

        def photo_menu(self, grid, index):
            """A thumbnail's own context menu, which p. 54 puts Delete Geo-Tag on.

            Built and returned rather than shown: the gesture that pops it is
            :meth:`_photo_menu` below, and keeping the two apart is what lets the
            register's cases read the entries and fire them without a modal menu
            standing in front of the suite.
            """
            if index not in grid.selection:
                grid.select([index])
            paths = grid.selected_paths()
            row = grid.row(index)
            tagged = {r['path'] for r in grid.rows if r.get('lat') is not None}
            menu = QMenu(grid)
            menu.addAction('Open in the &Editor', lambda: self.open_in_editor(paths[0]))
            menu.addSeparator()
            show = menu.addAction('Show on the &Map', lambda: self.show_on_map(paths[0]))
            show.setEnabled(row.get('lat') is not None)
            drop = menu.addAction('&Delete Geo-Tag', lambda: self.delete_geotag(paths))
            drop.setEnabled(bool(tagged.intersection(paths)))
            menu.addSeparator()
            menu.addAction('&Delete Photos…', lambda: self.delete_selection(paths))
            self._hint(menu)
            return menu

        def _photo_menu(self, grid, pos):
            index = grid._at(pos)
            if index is None:
                return None
            menu = self.photo_menu(grid, index)
            menu.exec(grid.mapToGlobal(pos))
            return menu

        # -- chapter 4: map boundaries (p. 57) ---------------------------------

        def draw_boundary(self, points=None, name=None):
            """*Draw Boundary*: start the gesture, or take a ring and name it.

            With no *points* this arms the canvas and returns — the user then
            clicks a vertex at a time and closes the ring on its first point,
            and :meth:`finish_boundary` is what the closing click reaches. With
            *points* it is the whole thing at once, which is how a test and a
            later import both drive it.
            """
            if points is None:
                self.set_view('map')
                self.map.canvas.start_drawing()
                if self.win is not None:
                    self.win.statusBar().showMessage(
                        'Click a corner at a time, and close the boundary on its '
                        'first point.', 8000)
                return None
            return self.finish_boundary(points, name)

        def finish_boundary(self, points=None, name=None):
            """Name and store the ring that has just been closed. Returns its id."""
            ring = self.map.canvas.drawing if points is None else list(points)
            self.map.canvas.cancel_drawing()
            if not ring:
                return None
            if name is None:
                name = self._ask('Name the boundary',
                                 'A smart album can then hold the photos inside it:')
            if not name:
                return None
            try:
                boundary_id = self.open_catalogue().create_boundary(name, ring)
            except ValueError as exc:
                self._refuse(str(exc))
                return None
            self.refresh()          # the new outline joins the ones on the map
            if self.win is not None:
                self.win.statusBar().showMessage(
                    '“%s” saved — %d corners. Use it as a smart album condition.'
                    % (name, len(ring)), 6000)
            return boundary_id

        def album_from_boundary(self, boundary=None, name=None):
            """The guide's own example: *photos taken on Paradise Island* (p. 57)."""
            cat = self.open_catalogue()
            rows = cat.boundaries()
            if not rows:
                self._refuse('There are no map boundaries yet. Draw one on the '
                             'Map view first.')
                return None
            if boundary is None:
                boundary = self._ask(
                    'Album from a boundary',
                    'Which boundary? (%s)' % ', '.join(r['name'] for r in rows),
                    rows[0]['name'])
                if not boundary:
                    return None
            row = cat.boundary(boundary)
            if row is None:
                self._refuse('There is no boundary called “%s”.' % boundary)
                return None
            if name is None:
                name = self._ask('Album from a boundary', 'Name the album:',
                                 'Photos taken on %s' % row['name'])
            if not name:
                return None
            album_id = cat.create_album(
                name, kind='smart',
                conditions=[{'field': 'boundary', 'op': 'inside',
                             'value': row['id']}])
            self.refresh()
            return album_id

        # -- the two docks the mode swaps in -----------------------------------

        def docks(self, win):
            """``(Organize, Metadata)``, built with ``Main``'s own ``_dock``.

            The Organize tab is chapter 5's own control surface: every node on it
            is a filter, several of them compose, and the categories are the
            chapter's five sections plus the Quick tags. The Metadata tab is
            p. 49's own panel: the guide's rows, six of them editable, and the
            two raw expanders.
            """
            tree = QTreeWidget()
            tree.setHeaderHidden(True)
            # Extended, which is where chapter 5's Shift-click and Ctrl-click come
            # from: Qt's own extended selection *is* the guide's gesture, and a
            # hand-rolled modifier check in ``mousePressEvent`` would be a second,
            # worse copy of it that does not handle the keyboard.
            tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
            tree.itemSelectionChanged.connect(self._scope_chosen)
            tree.setContextMenuPolicy(Qt.CustomContextMenu)
            tree.customContextMenuRequested.connect(self._organize_menu)
            self._organize_tree = tree
            body = QWidget()
            v = QVBoxLayout(body)
            v.setContentsMargins(6, 6, 6, 6)
            v.addWidget(tree, 1)
            rescan = QPushButton('Rescan Library')
            rescan.setToolTip('Walk every watched folder and bring the Library up to date')
            rescan.clicked.connect(self.rescan)
            v.addWidget(rescan)

            self.metadata = MetadataPanel(self)
            # A scroll area because the panel is twenty-two rows and two trees,
            # and a dock the user has narrowed must not clip the Apply button
            # off the bottom of the one gesture that writes the file.
            mbody = QScrollArea()
            mbody.setWidgetResizable(True)
            mbody.setWidget(self.metadata)
            self._refresh_organize()
            return (win._dock('Organize', body), win._dock('Metadata', mbody))

        def _refresh_organize(self):
            """Rebuild the Organize tab: folders, albums, smart albums, tags.

            The folders are **nested**, because p. 21's hierarchy is the real one
            — a flat list of absolute paths was what this tab had while the
            catalogue was all there was, and it cannot show a folder inside a
            folder, which is the thing the box is about.
            """
            tree = self._organize_tree
            if tree is None or self.catalogue is None:
                return
            chosen = [(category, key) for category, keys in self.filters.items()
                      for key in keys]
            # The guard covers the whole rebuild and not only the reselect at the
            # end: `QTreeWidget.clear()` emits its selection signals, which
            # without this read as "the user chose nothing" and throw the filter
            # set away. Measured — filter to an album, star a thumbnail, and the
            # grid jumped back to the whole Library.
            self._scoping = True
            try:
                self._build_organize(tree, chosen)
            finally:
                self._scoping = False

        def _build_organize(self, tree, chosen):
            tree.clear()
            folders = QTreeWidgetItem(['Folders'])
            tree.addTopLevelItem(folders)
            self._add_folder_items(folders, self.catalogue.folders(parent_id=None))
            for label, kind in (('Albums', 'album'), ('Smart Albums', 'smart'),
                                ('Quick Album', 'quick')):
                head = QTreeWidgetItem([label])
                tree.addTopLevelItem(head)
                for row in self.catalogue.albums(kind):
                    item = QTreeWidgetItem([row['name']])
                    item.setData(0, Qt.UserRole, ('album', row['id']))
                    head.addChild(item)
                head.setExpanded(True)
            # *Filter by date*, p. 63. **Collapsed by default**, which the guide
            # says in as many words and which is not a style choice: the days are
            # the days the Library has photos on, so this category is as tall as
            # the collection is long and would push the tags and the ratings off
            # the bottom of the tab on first open.
            dates = QTreeWidgetItem([FILTER_LABELS['date']])
            tree.addTopLevelItem(dates)
            for day in self.catalogue.dates_present():
                item = QTreeWidgetItem(['%s  (%d)' % (day['label'], day['count'])])
                item.setData(0, Qt.UserRole, ('date', day['date']))
                dates.addChild(item)
            dates.setExpanded(False)
            tags = QTreeWidgetItem(['Tags'])
            tree.addTopLevelItem(tags)
            self._add_tag_items(tags, self.catalogue.tags(parent_id=None))
            # *Not tagged*, p. 64 — the bucket the guide sells the whole filter
            # on: "tell the processed photos from the unprocessed ones". Last
            # under Tags, which is where every other empty bucket in this app
            # goes (:func:`band_order`), and a sibling of the tags rather than a
            # tag, because it is the absence of one.
            untagged = QTreeWidgetItem([GROUP_EMPTY['tag']])
            untagged.setData(0, Qt.UserRole, ('tag', FILTER_NONE))
            tags.addChild(untagged)
            tags.setExpanded(True)
            # The Quick tags (p. 43), filtered on by p. 64 — both states of both
            # bits, because *Not flagged* is a filter you can click and not the
            # absence of one.
            quick = QTreeWidgetItem([FILTER_LABELS['quick'] + 's'])
            tree.addTopLevelItem(quick)
            for key in QUICK_FILTER_KEYS:
                item = QTreeWidgetItem([QUICK_FILTER_LABELS[key]])
                item.setData(0, Qt.UserRole, ('quick', key))
                quick.addChild(item)
            quick.setExpanded(True)
            # Ratings (p. 43), five stars and the Not rated bucket. They are on
            # the tab because the guide's rating gesture is a drag *onto* one of
            # them, because *Auto* grouping follows whatever is selected here,
            # and because p. 66 filters on them — and p. 66 matches the level
            # **exactly**, so the five are five nodes and not a threshold.
            ratings = QTreeWidgetItem(['Ratings'])
            tree.addTopLevelItem(ratings)
            for stars in range(RATING_MAX, -1, -1):
                item = QTreeWidgetItem(['★' * stars if stars
                                        else GROUP_EMPTY['rating']])
                item.setData(0, Qt.UserRole, ('rating', stars))
                ratings.addChild(item)
            ratings.setExpanded(True)
            folders.setExpanded(True)
            if chosen:
                self._select_scope(chosen)

        def _add_tag_items(self, parent_item, rows):
            """One item per tag, its children beneath it, to any depth (p. 42).

            The same recursion the folders get, for the same reason: the nesting
            is the feature, and a flat list of leaf names cannot show a tag
            inside a tag. The full path goes on the tooltip so two *Harbour*
            tags under different parents can be told apart.
            """
            for row in rows:
                item = QTreeWidgetItem([row['name']])
                item.setToolTip(0, self.catalogue.tag_path(row['id']))
                item.setData(0, Qt.UserRole, ('tag', row['id']))
                parent_item.addChild(item)
                self._add_tag_items(item, self.catalogue.tags(row['id']))
                item.setExpanded(True)

        def _add_folder_items(self, parent_item, rows):
            """One item per folder, its children beneath it, recursively.

            The folder's own name on the row and the path to it on hover: a tab
            full of elided absolute paths tells nobody anything.
            """
            for row in rows:
                item = QTreeWidgetItem([os.path.basename(row['path'].rstrip(os.sep))
                                        or row['path']])
                item.setToolTip(0, row['path'])
                item.setData(0, Qt.UserRole, ('folder', row['path']))
                parent_item.addChild(item)
                self._add_folder_items(item, self.catalogue.folders(row['id']))
                item.setExpanded(True)

        def _select_scope(self, chosen):
            """Put the highlight back on every node the filter set holds.

            Every one and not just the current: a set of three nodes that came
            back from a rebuild highlighting one of them is a tab that disagrees
            with the grid it is filtering, and the next click would then be read
            against a selection the user cannot see.

            A node whose category expands only when it is used — a day under the
            collapsed *Date taken* (p. 63) — is **expanded to**, so a filter on a
            day is visible rather than hidden behind a closed chevron.
            """
            wanted = {tuple(c) for c in chosen}
            scope = tuple(self.scope) if self.scope else None
            matched, current = [], None
            stack = [self._organize_tree.topLevelItem(n)
                     for n in range(self._organize_tree.topLevelItemCount())]
            while stack:
                item = stack.pop()
                data = item.data(0, Qt.UserRole)
                if data is not None and tuple(data) in wanted:
                    matched.append(item)
                    if tuple(data) == scope:
                        current = item
                stack.extend(item.child(n) for n in range(item.childCount()))
            # The current item **first**: in an extended selection
            # ``setCurrentItem`` is a click, and a click clears everything else —
            # so highlighting the other two before it would undo them.
            if current is not None:
                self._organize_tree.setCurrentItem(current)
            for item in matched:
                item.setSelected(True)
                parent = item.parent()
                while parent is not None:
                    parent.setExpanded(True)
                    parent = parent.parent()
            return len(matched)

        # -- what the grid is showing: everything, a folder, or an album -------

        def _scope_chosen(self, *_args):
            """The Organize tab's selection changed — rebuild the filter set.

            Read off ``selectedItems`` and not off the item handed in, because
            the tree is an **extended** selection: Ctrl-click adds a node and
            Shift-click takes a run of them, which is chapter 5's "several", and
            an answer taken from one item cannot see the other four.
            """
            # Every rebuild of the tree is two selection changes of its own — one
            # from ``clear()`` and one from putting the highlight back — and
            # neither is the user choosing anything. Without the guard, choosing a
            # folder would refresh, which would reselect, which would refresh.
            if self._scoping or self._organize_tree is None:
                return
            chosen = [item.data(0, Qt.UserRole)
                      for item in self._organize_tree.selectedItems()]
            current = self._organize_tree.currentItem()
            scope = None if current is None else current.data(0, Qt.UserRole)
            self.set_filters(
                [c for c in chosen if c is not None],
                scope=scope if scope in chosen else None)

        def set_scope(self, scope):
            """Narrow the Library to one node on the Organize tab, or ``None``.

            *Open folder* (p. 21), clicking an album (p. 25) and chapter 5's five
            filters are the same gesture on the same tab, so they are one method
            — and because a smart album's membership is a query, scoping to one
            re-evaluates it rather than reading anything that was stored
            (p. 61, "smart albums filter identically").

            This is the one-node case of :meth:`set_filters`, kept because *one
            node* is what every caller outside the tree has: the context menu,
            the Library menu and ``Auto`` grouping all mean a single thing.
            """
            return self.set_filters([] if scope is None else [scope], scope=scope)

        def set_filters(self, chosen, scope=None):
            """Replace the whole filter set with *chosen*, a list of nodes.

            Each node is a ``(category, key)`` pair as the tab's items carry it;
            several in one category union, several categories intersect
            (:func:`filter_rows`). *scope* is which of them is "the node the tab
            is on" for *Auto* grouping and the context menu — the current item,
            or ``None`` when the selection is a run rather than a click.
            """
            filters = {}
            for category, key in chosen:
                if category not in FILTER_CATEGORIES:
                    raise ValueError('no such filter: %r' % (category,))
                keys = filters.setdefault(category, [])
                if key not in keys:
                    keys.append(key)
            self.filters = {k: tuple(v) for k, v in filters.items()}
            self.scope = scope if scope is not None else (
                chosen[0] if len(chosen) == 1 else None)
            self.refresh()
            return self.grid.rows

        def clear_filters(self):
            """*Show All Photos* — every filter off and the search box empty.

            Chapter 5 gives no gesture for this and needs one: once a filter set
            can hold several nodes in several categories, "back to the whole
            Library" is not one click on a tree that has no node for it.
            """
            self.search_box.clear()                       # fires set_search
            self.search_text = ''
            return self.set_filters([])

        # -- Smart search, p. 5 ------------------------------------------------

        def set_search(self, text):
            """The keyword box: narrow by what was typed, over the catalogue."""
            text = str(text or '')
            if text == self.search_text:
                return self.grid.rows
            self.search_text = text
            if self.search_box.text() != text:
                self.search_box.setText(text)
            self.refresh()
            return self.grid.rows

        def scoped_rows(self, rows):
            """The rows chapter 5's filters and p. 5's search box leave.

            The filter set is pruned first, so a filter on an album somebody
            deleted from another window drops *that key* and leaves the rest of
            the set standing — see :func:`prune_filters` for why dropping the
            whole set would be wrong.
            """
            if not self.filters and not self.search_text:
                return rows
            self.filters, dropped = prune_filters(self.catalogue, self.filters)
            if dropped and self.scope in dropped:
                self.scope = None
            return filter_rows(self.catalogue, rows, self.filters,
                               self.search_text)

        def _refresh_metadata(self):
            """Point the Metadata tab at the selection, when it is one photo.

            p. 49's tab is one photo's metadata. Several selected shows nothing
            rather than the first of them, because a form that offers to write
            one caption while eight photos are highlighted is a trap.
            """
            if self.metadata is None:
                return None
            chosen = sorted(self.grid.selection)
            photo = (self.grid.row(chosen[0])['id'] if len(chosen) == 1 else None)
            self.metadata.show_photo(photo)
            if len(chosen) > 1:
                self.metadata.heading.setText('%d photos selected' % len(chosen))
            return photo

        # -- the two menus the mode swaps in -----------------------------------

        def menu(self, win):
            """The *Library* menu — the organiser's own, swapped in by the mode."""
            m = QMenu('&Library', win.menuBar())
            # Chapter 2's own entry, above the folder one: p. 13 is how photos
            # arrive off a device and p. 16 is how a folder already on the disk
            # joins, and the guide teaches them in that order.
            m.addAction(win.act('&Import Photos…', self.import_photos))
            m.addAction(win.act('&Include Folder…', self.include_folder))
            m.addAction(win.act('&Rescan Library', self.rescan))
            m.addSeparator()
            # Managing folders (p. 21) — on the folder the Organize tab is on.
            m.addAction(win.act('&New Folder…', self.new_folder))
            m.addAction(win.act('Re&name Folder…', self.rename_folder))
            m.addAction(win.act('Remove Folder from the Library…', self.remove_folder))
            m.addSeparator()
            # Creating albums (p. 25), the Quick album (p. 28), smart ones (p. 29).
            m.addAction(win.act('New &Album…', self.new_album))
            m.addAction(win.act('New Album from &Selection…',
                                lambda: self.new_album(from_selection=True)))
            m.addAction(win.act('New Album from the &Quick Album…',
                                self.new_album_from_quick))
            m.addAction(win.act('New S&mart Album…', self.new_smart_album))
            m.addSeparator()
            m.addAction(win.act('Add to the &Quick Album', self.add_to_quick))
            m.addAction(win.act('&Delete from Album', self.remove_from_album))
            # ``clear_filters`` and not ``set_scope(None)``: chapter 5's filters
            # compose with p. 5's search box, so "the whole Library" has to empty
            # the box too — otherwise the one entry on the menu that promises
            # everything hands back whatever was still typed.
            m.addAction(win.act('Show the &Whole Library', self.clear_filters))
            m.addSeparator()
            # *Delete Photos* carries no shortcut of its own: the Delete key is
            # handled by the grid, which is the only widget it should mean this
            # on. A window-wide ``Del`` would be live in the editor too, where it
            # would offer to delete photographs while a document is open.
            m.addAction(win.act('De&lete Photos…', self.delete_selection))
            m.addSeparator()
            # Tagging (p. 40), rating (p. 43) and the Quick tags (p. 43), all
            # over the selection — which is p. 24's "selection is the precursor
            # to performing an operation" read literally.
            m.addAction(win.act('New &Tag…', self.new_tag))
            m.addAction(win.act('&Assign the Chosen Tag', self.tag_selection))
            m.addAction(win.act('Detach the Chosen &Tag', self.untag_selection))
            m.addAction(win.act('Add the Preset Action Tags', self.add_action_tags))
            m.addSeparator()
            rate = m.addMenu('&Rate')
            for stars in range(RATING_MAX, -1, -1):
                rate.addAction(win.act(
                    '★' * stars if stars else 'Not rated',
                    lambda s=stars: self.rate_selection(s), str(stars)))
            flags = m.addMenu('&Quick Tags')
            for key, _bit, on_label, off_label in QUICK_TAGS:
                flags.addAction(win.act(on_label,
                                        lambda k=key: self.set_quick_tag(k, True)))
                flags.addAction(win.act(off_label,
                                        lambda k=key: self.set_quick_tag(k, False)))
            m.addSeparator()
            # Stacking (p. 38). *Remove from Stack* is not *Delete*, and the
            # entries say so by sitting beside Unstack rather than beside
            # anything that touches a file.
            m.addAction(win.act('&Stack the Selection', self.stack_selection))
            m.addAction(win.act('&Unstack', self.unstack_selection))
            m.addAction(win.act('Set Stack &Top', self.set_stack_top))
            m.addAction(win.act('Add the Selection to the Stack', self.add_to_stack))
            m.addAction(win.act('&Remove from Stack', self.remove_from_stack))
            m.addSeparator()
            # Chapter 4 — the Map view, the geo-tag and the boundary (pp. 53-57).
            m.addAction(win.act('&Library View', lambda: self.set_view('library')))
            m.addAction(win.act('Ma&p View', lambda: self.set_view('map')))
            m.addAction(win.act('Show on the Ma&p', self.show_on_map))
            m.addAction(win.act('Delete &Geo-Tag', self.delete_geotag))
            m.addAction(win.act('Draw a Map &Boundary', self.draw_boundary))
            m.addAction(win.act('Album from a Bo&undary…', self.album_from_boundary))
            m.addSeparator()
            m.addAction(win.act('Select &All', self.grid.select_all, 'Ctrl+A'))
            m.addAction(win.act('&Maximise / Restore', self.grid.toggle_maximise))
            m.addSeparator()
            m.addAction(win.act('Zoom &In', self.zoom_in))
            m.addAction(win.act('Zoom &Out', self.zoom_out))
            m.addSeparator()
            # Chapter 7. One entry and not four: "sharing your photos takes
            # place from a single Share dialog" (p. 97), and the method is a
            # choice *inside* it rather than four menu entries that each open
            # three-quarters of the same window.
            m.addAction(win.act('&Share…', self.share))
            m.addAction(win.act('Slidesho&w', self.slideshow))
            m.addSeparator()
            m.addAction(win.act('&Edit Photo in PAINTcanvas', self.open_in_editor))
            return m

        def details_menu(self, win=None):
            """View ▸ Photo Details (p. 32): one entry per detail, plus *All*."""
            m = QMenu('Photo &Details', win if win is not None else self)
            for key, label in DETAIL_FIELDS:
                a = m.addAction(label)
                a.setCheckable(True)
                a.toggled.connect(lambda on, k=key: self.grid.set_detail(k, on))
            m.addSeparator()
            allow = m.addAction('All')
            allow.setCheckable(True)
            allow.toggled.connect(self._set_all_details)
            self._details_actions = list(m.actions())
            return m

        def _set_all_details(self, on):
            for a in self._details_actions:
                if a.isCheckable() and a.text() != 'All':
                    a.setChecked(on)

        # -- chapter 2: the device half (p. 13) and the folder half (p. 16) ----

        def import_dialog(self, sources=None):
            """The *Import Photos* window, over this view's catalogue and loader.

            Built and handed back rather than built and shown, so that the one
            case this box is ticked on can drive the real dialog without a modal
            loop — :meth:`import_photos` is the menu's half.
            """
            return ImportDialog(self, None, catalogue=self.open_catalogue(),
                                sources=sources)

        def import_photos(self):
            """*Library ▸ Import Photos…*, p. 13."""
            dialog = self.import_dialog()
            dialog.exec()
            return dialog.result_import

        def include_folder(self):
            from PySide6.QtWidgets import QFileDialog
            start = os.path.expanduser('~/Pictures')
            path = QFileDialog.getExistingDirectory(
                self, 'Include folder in the Library',
                start if os.path.isdir(start) else os.path.expanduser('~'))
            if not path:
                return None
            result = include_folder(self.open_catalogue(), path)
            self.refresh()
            return result

        def rescan(self):
            result = self.open_catalogue().rescan()
            self.refresh()
            return result

        # -- Managing folders, p. 21 -------------------------------------------

        def chosen_folder(self):
            """The folder the Organize tab is on, or ``None``."""
            if self.scope and self.scope[0] == 'folder':
                return self.scope[1]
            return None

        def new_folder(self, parent=None, name=None):
            parent = parent or self.chosen_folder()
            if parent is None:
                return None
            if name is None:
                name = self._ask('New Folder', 'Name of the new folder in %s:'
                                 % os.path.basename(parent.rstrip(os.sep)))
            if not name:
                return None
            path = create_folder(self.open_catalogue(), parent, name)
            self.refresh()
            return path

        def rename_folder(self, path=None, name=None):
            """*Rename Folder* — "in PhotoStack and Windows", so the file moves."""
            path = path or self.chosen_folder()
            if path is None:
                return None
            if name is None:
                name = self._ask('Rename Folder', 'New name:',
                                 os.path.basename(path.rstrip(os.sep)))
            if not name:
                return None
            target = rename_folder(self.open_catalogue(), path, name)
            if self.scope == ('folder', path):
                self.scope = ('folder', target)
            self.refresh()
            return target

        def remove_folder(self, path=None, delete_files=None):
            """*Remove from the Library*, with the guide's tick box in front of it.

            The dialog's default button is *Keep the files*, and the destructive
            answer is a separate button rather than a checkbox somebody can leave
            ticked from last time: this is the one gesture in the Organize tab
            that can cost photos.
            """
            path = path or self.chosen_folder()
            if path is None:
                return None
            if delete_files is None:
                from PySide6.QtWidgets import QMessageBox
                box = QMessageBox(self)
                box.setWindowTitle('Remove from the Library')
                box.setText('Remove “%s” from the Library?'
                            % os.path.basename(path.rstrip(os.sep)))
                box.setInformativeText(
                    'The photos can stay on the disk, or go to the Trash with '
                    'the folder.')
                keep = box.addButton('Keep the Files', QMessageBox.AcceptRole)
                box.addButton('Move to Trash', QMessageBox.DestructiveRole)
                box.addButton(QMessageBox.Cancel)
                box.setDefaultButton(keep)
                box.exec()
                clicked = box.clickedButton()
                if clicked is None or box.buttonRole(clicked) == QMessageBox.RejectRole:
                    return None
                delete_files = clicked is not keep
            result = remove_folder(self.open_catalogue(), path, delete_files)
            if self.scope == ('folder', path):
                self.scope = None
            self.refresh()
            return result

        def move_to_folder(self, dest, paths=None):
            """Photos dragged from the grid onto a folder (p. 21)."""
            paths = self.selected_paths() if paths is None else paths
            moved = move_photos(self.open_catalogue(), paths, dest)
            self.refresh()
            return moved

        # -- Creating albums, p. 25, and the Quick album, p. 28 -----------------

        def chosen_album(self):
            if self.scope and self.scope[0] == 'album':
                return self.scope[1]
            return None

        def new_album(self, name=None, from_selection=False):
            """*Create album*, empty or from the selection — one dialog, p. 25."""
            if name is None:
                name = self._ask('New Album', 'Name of the new album:')
            if not name:
                return None
            cat = self.open_catalogue()
            album_id = (album_from_selection(cat, name, self.selected_paths())
                        if from_selection else cat.create_album(name))
            self.refresh()
            return album_id

        def new_album_from_quick(self, name=None, empty=False):
            if name is None:
                name = self._ask('New Album', 'Name for the Quick album’s photos:')
            if not name:
                return None
            album_id = album_from_quick(self.open_catalogue(), name, empty)
            self.refresh()
            return album_id

        def rename_album(self, album=None, name=None):
            album = self.chosen_album() if album is None else album
            if album is None:
                return None
            cat = self.open_catalogue()
            row = cat.album(album)
            if row is None:
                return None
            if row['kind'] == 'quick':
                return self._refuse('The Quick album cannot be renamed.')
            if name is None:
                name = self._ask('Rename Album', 'New name:', row['name'])
            if not name:
                return None
            cat.rename_album(album, name)
            self.refresh()
            return album

        def delete_album(self, album=None):
            """Delete an album. The photos stay — p. 25 is explicit about it."""
            album = self.chosen_album() if album is None else album
            if album is None:
                return None
            cat = self.open_catalogue()
            row = cat.album(album)
            if row is None:
                return None
            if row['kind'] == 'quick':
                return self._refuse('The Quick album cannot be deleted.')
            cat.delete_album(album)
            if self.scope == ('album', row['id']):
                self.scope = None
            self.refresh()
            return row['id']

        def add_to_album(self, album, paths=None):
            paths = self.selected_paths() if paths is None else paths
            cat = self.open_catalogue()
            album_id = cat.album_id(album)
            for path in paths:
                cat.add_to_album(album_id, cat.photo_id(path))
            self.refresh()
            return album_id

        def remove_from_album(self, album=None, paths=None):
            """*Delete from Album* — which does not delete the photo (p. 25)."""
            album = self.chosen_album() if album is None else album
            if album is None:
                return None
            paths = self.selected_paths() if paths is None else paths
            cat = self.open_catalogue()
            for path in paths:
                cat.remove_from_album(album, path)
            self.refresh()
            return len(paths)

        def add_to_quick(self, paths=None):
            paths = self.selected_paths() if paths is None else paths
            cat = self.open_catalogue()
            for path in paths:
                set_quick(cat, path, True)
            self.refresh()
            return len(paths)

        def _quick_toggled(self, path, wanted):
            set_quick(self.open_catalogue(), path, wanted)
            self.refresh()
            return wanted

        # -- Sharing, chapter 7 -------------------------------------------------

        def share(self, method=None):
            """Open the Share dialog over the current selection (p. 95).

            The selection is handed in rather than read back by the dialog,
            because *Selection* is only one of the three answers to p. 98's
            question and the other two come out of the catalogue — the dialog
            asks :func:`share_items`, which is the one place that decision lives.
            """
            dialog = ShareDialog(self, self.win or self,
                                 catalogue=self.open_catalogue(),
                                 selection=self.grid.selected_paths())
            if method:
                dialog.set_method(method)
            dialog.exec()
            if dialog.result_share is not None:
                self.refresh()
            return dialog.result_share

        def print_items(self, paths, preset=None, watermarks=(), values=None):
            """Share ▸ Print: a Library selection onto paper (p. 102).

            Several *different* pictures on one sheet, which is exactly the
            thing section **I** of the register says this app cannot do — the
            print boxes there are ticked over the open document, and what they
            had never been handed was a selection. The watermark rides along and
            is applied to the **image on its way to the paper**, never to the
            file: nothing in this method opens a photo for writing.
            """
            from PySide6.QtGui import QImage
            from PySide6.QtPrintSupport import QPrinter, QPrintDialog
            if self.win is None or not paths:
                return None
            preset = dict(preset or {})
            marks = ([preset['watermark']] if preset.get('watermark') else []) \
                + list(watermarks or ())
            images = []
            for path in paths:
                image = QImage(path)
                if image.isNull():
                    continue
                if marks:
                    image = self._stamp(image, marks, values, path)
                images.append(image)
            if not images:
                return None
            printer = QPrinter(QPrinter.HighResolution)
            printer.setDocName('%s photos' % len(images))
            if QPrintDialog(printer, self).exec() != QPrintDialog.Accepted:
                return 0
            dpi = float(printer.resolution() or 300)
            sheets = self.win.print_selection_to(
                printer, images, paths,
                dict(cols=preset.get('cols', 1), rows=preset.get('rows', 1),
                     mode=preset.get('mode', 'single'), dpi=dpi,
                     margin=5.0 / 25.4 * dpi, gap=2.0 / 25.4 * dpi),
                dict(label='Filename'))
            if self.win is not None:
                self.win.statusBar().showMessage(
                    'Printed %d sheet%s' % (sheets, '' if sheets == 1 else 's'),
                    4000)
            return sheets

        @staticmethod
        def _stamp(image, marks, values, path):
            """One ``QImage`` through the Pillow watermarker and back.

            The watermarker is Pillow because part 5 of the design note keeps Qt
            out of this module's no-window half, and what the printer wants is a
            ``QImage``. Rather than write the stamp twice, the picture makes the
            round trip: it is the print path, once per photo, and it is three
            lines against a second implementation that could disagree with the
            first — which is precisely what JAN-677 found WEBcreator had.
            """
            from PIL import Image
            from PySide6.QtGui import QImage
            # ``RGBA8888`` and not whatever the file decoded to, because that is
            # the one format whose scanlines are exactly ``width * 4`` bytes at
            # any width — so Qt's rows and Pillow's rows line up with no stride
            # arithmetic between them.
            rgba = image.convertToFormat(QImage.Format_RGBA8888)
            pil = Image.frombytes('RGBA', (rgba.width(), rgba.height()),
                                  rgba.constBits().tobytes())
            marked = apply_watermarks(pil, marks, values, path=path)
            data = marked.convert('RGBA').tobytes()
            out = QImage(data, marked.width, marked.height, marked.width * 4,
                         QImage.Format_RGBA8888)
            # ``QImage`` over a Python buffer does not own its bytes, and the
            # buffer dies with this frame: copy before returning it.
            return out.copy()

        # -- Creating slideshows, p. 112 ---------------------------------------

        def slideshow(self, paths=None):
            """View ▸ Slideshow: "all or selected photos", full screen.

            *All or selected* literally — an empty selection shows the whole
            Library as it currently stands, filters and search included, which
            is the only reading of "all" that respects chapter 5. Chapter 4's
            pin bubble (p. 57) calls the same method with its own list.
            """
            if paths is None:
                paths = self.grid.selected_paths() or [r['path'] for r in self.grid.rows]
            if not paths:
                return 0
            if self.show_window is None:
                self.show_window = Slideshow(self.loader, self.win or self)
                self.show_window.finished.connect(self.grid.setFocus)
            return self.show_window.start(paths, self.loader)

        # -- Deleting photos, p. 49 ---------------------------------------------

        def delete_selection(self, paths=None, confirmed=None):
            """The Delete key's dialog, and then the Trash (p. 49).

            The default button is *No*. The guide's box is a Yes/No, and this is
            the one gesture in the Library that costs photographs — so the key
            that is next to Backspace does not delete anything by itself, and the
            text says where the photos are going, because "deleted" and "in the
            Trash, restorable" are two different promises.
            """
            paths = self.selected_paths() if paths is None else paths
            if not paths:
                return None
            if confirmed is None:
                box = QMessageBox(self)
                box.setWindowTitle('Delete Photos')
                box.setText('Delete %s?'
                            % ('“%s”' % os.path.basename(paths[0]) if len(paths) == 1
                               else '%d photos' % len(paths)))
                box.setInformativeText(
                    'The %s to the Trash, so %s can be restored from there.'
                    % ('photo goes' if len(paths) == 1 else 'photos go',
                       'it' if len(paths) == 1 else 'they'))
                box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
                box.setDefaultButton(QMessageBox.No)
                confirmed = box.exec() == QMessageBox.Yes
            if not confirmed:
                return None
            result = delete_photos(self.open_catalogue(), paths, confirmed=True)
            self.grid.select([])
            self.refresh()
            if self.win is not None and result.trashed:
                self.win.statusBar().showMessage(
                    '%d photo%s moved to the Trash — restore from the file manager.'
                    % (len(result.trashed), '' if len(result.trashed) == 1 else 's'),
                    6000)
            return result

        # -- Changing date and time, p. 45 --------------------------------------

        def change_time(self, paths=None, field='taken_at', relative=True,
                        amount=None):
            """Edit ▸ Time Zone: a relative shift, or one instant for them all.

            *amount* is ``(days, hours, minutes)`` for a relative shift and a date
            for a specific one; ``None`` asks, which is the dialog. The relative
            half is the default because it is the one that keeps the morning in
            order.
            """
            paths = self.selected_paths() if paths is None else paths
            if not paths:
                return self._refuse('Select the photos whose date is to change.')
            if amount is None:
                amount = (self._ask_shift(field) if relative else self._ask(
                    'Set Date and Time',
                    'Set %s of every selected photo to:' % dict(DATE_FIELDS)[field],
                    time.strftime('%Y-%m-%d %H:%M:%S')))
                if not amount:
                    return None
            cat = self.open_catalogue()
            try:
                if relative:
                    days, hours, minutes = ((0, 0, amount)
                                            if isinstance(amount, (int, float))
                                            else amount)
                    change = shift_time(cat, paths, field=field, days=days,
                                        hours=hours, minutes=minutes)
                else:
                    change = set_time(cat, paths, amount, field=field)
            except ValueError as exc:
                return self._refuse(str(exc))
            self.refresh()
            self._refresh_metadata()
            if self.win is not None:
                self.win.statusBar().showMessage(
                    '%s changed on %d photo%s — written into the files, not just '
                    'the Library.' % (dict(DATE_FIELDS)[field], len(change),
                                      '' if len(change) == 1 else 's'), 6000)
            return change

        def _ask_shift(self, field):
            """p. 45's three boxes: days, hours, minutes, each able to go negative.

            Three and not one, because "take an hour off" and "it is three days
            out" are both things a camera's clock does, and asking for 4,320
            minutes is asking the user to do arithmetic the dialog should.
            """
            from PySide6.QtWidgets import QDialog, QDialogButtonBox
            dlg = QDialog(self)
            dlg.setWindowTitle('Time Zone')
            form = QFormLayout(dlg)
            form.addRow(QLabel('Add to or take off %s of every selected photo. '
                               'The gaps between the shots are kept.'
                               % dict(DATE_FIELDS)[field]))
            boxes = []
            for label, limit in (('Days', 3650), ('Hours', 48), ('Minutes', 600)):
                spin = QSpinBox()
                spin.setRange(-limit, limit)
                form.addRow(label + ':', spin)
                boxes.append(spin)
            buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            buttons.accepted.connect(dlg.accept)
            buttons.rejected.connect(dlg.reject)
            form.addRow(buttons)
            if dlg.exec() != QDialog.Accepted:
                return None
            shift = tuple(b.value() for b in boxes)
            return shift if any(shift) else None
        # -- Tagging photos, p. 40 ----------------------------------------------
        # Every one of these is "a drag, either way round", and the pair of
        # directions is one method each: dragging photos onto a tag and dragging
        # a tag onto photos say the same thing, and which way the mouse went is
        # not a fact the catalogue should be able to tell.

        def chosen_tag(self):
            """The tag the Organize tab is on, or ``None``."""
            if self.scope and self.scope[0] == 'tag':
                return self.scope[1]
            return None

        def tag_selection(self, tag=None, paths=None):
            """Assign a tag to the selected photos. *tag* may be a path."""
            tag = self.chosen_tag() if tag is None else tag
            if tag is None:
                return None
            cat = self.open_catalogue()
            tag_id = (cat.ensure_tag_path(tag) if isinstance(tag, str)
                      else cat.tag_id(tag))
            paths = self.grid.selected_paths() if paths is None else paths
            for path in paths:
                cat.tag_photo(cat.photo_id(path), tag_id)
            self.refresh()
            return len(paths)

        def untag_selection(self, tag=None, paths=None):
            """Detach a tag from the selected photos. The photos stay."""
            tag = self.chosen_tag() if tag is None else tag
            if tag is None:
                return None
            cat = self.open_catalogue()
            paths = self.grid.selected_paths() if paths is None else paths
            gone = sum(cat.untag_photo(path, tag) for path in paths)
            self.refresh()
            return gone

        def new_tag(self, name=None, parent=None):
            """*New Tag* from the Organize tab, under the tag it is sitting on."""
            parent = self.chosen_tag() if parent is None else parent
            if name is None:
                name = self._ask('New Tag', 'Name of the new tag:')
            if not name:
                return None
            tag_id = self.open_catalogue().ensure_tag(name.strip(), parent)
            self.refresh()
            return tag_id

        def rename_tag(self, tag=None, name=None):
            tag = self.chosen_tag() if tag is None else tag
            if tag is None:
                return None
            cat = self.open_catalogue()
            if name is None:
                name = self._ask('Rename Tag', 'New name:', cat.tag(tag)['name'])
            if not name:
                return None
            cat.rename_tag(tag, name)
            self.refresh()
            return tag

        def nest_tag(self, tag, parent):
            """One tag dragged onto another (p. 42), at any depth.

            A cycle is refused by the catalogue and reported on the status bar
            rather than raised at a drop: a drag that cannot be honoured should
            say why and leave the tree as it was.
            """
            try:
                self.open_catalogue().nest_tag(tag, parent)
            except ValueError as why:
                return self._refuse(str(why))
            self.refresh()
            return tag

        def promote_tag(self, tag=None, to=None):
            """A tag dragged to a grandparent, or to the top-level *Tags* label."""
            tag = self.chosen_tag() if tag is None else tag
            if tag is None:
                return None
            try:
                self.open_catalogue().promote_tag(tag, to)
            except ValueError as why:
                return self._refuse(str(why))
            self.refresh()
            return tag

        def delete_tag(self, tag=None):
            tag = self.chosen_tag() if tag is None else tag
            if tag is None:
                return None
            gone = self.open_catalogue().delete_tag(tag)
            if self.scope == ('tag', tag):
                self.scope = None
            self.refresh()
            return gone

        def add_action_tags(self):
            """The four presets the guide ships with (p. 42)."""
            made = self.open_catalogue().ensure_action_tags()
            self.refresh()
            return made

        # -- the Quick tags, p. 43 ----------------------------------------------

        def set_quick_tag(self, which, on=True, paths=None):
            """Flag or reject the selection. **Rejecting deletes nothing.**

            It writes one bit and refreshes. There is no file operation here and
            there is not meant to be: the guide's Rejected is a mark you can take
            off again, and *Deleting photos* (p. 49) is a different box with a
            confirmation and the Trash in front of it.
            """
            paths = self.grid.selected_paths() if paths is None else paths
            if not paths:
                return 0
            marked = self.open_catalogue().set_quick_tag(paths, which, on)
            self.refresh()
            return marked

        def reject_selection(self, on=True):
            return self.set_quick_tag('rejected', on)

        def flag_selection(self, on=True):
            return self.set_quick_tag('flagged', on)

        # -- Rating photos, p. 43 -----------------------------------------------

        def rate_selection(self, stars, paths=None):
            """Nought to five stars over the selection — the keys and the drag.

            This is what ``LibraryGrid.rate_requested`` lands in, so the number
            keys, a drag onto a star on the Organize tab and a menu entry are all
            one path through to the catalogue.
            """
            paths = self.grid.selected_paths() if paths is None else paths
            if not paths:
                return 0
            rated = self.open_catalogue().set_rating(paths, stars)
            self.refresh()
            return rated

        # -- Stacking photos, p. 38 ---------------------------------------------

        def stack_selection(self, paths=None, top=None):
            """*Stack* the selection into one thumbnail. Returns the stack's id."""
            paths = self.grid.selected_paths() if paths is None else paths
            try:
                stack_id = self.open_catalogue().create_stack(paths, top)
            except ValueError as why:
                return self._refuse(str(why))
            self.refresh()
            return stack_id

        def unstack_selection(self, stack_id=None):
            """*Unstack* — the stack goes, the photos stay."""
            stack_id = self.selected_stack() if stack_id is None else stack_id
            if stack_id is None:
                return None
            gone = self.open_catalogue().unstack(stack_id)
            self.expanded_stacks.discard(stack_id)
            self.refresh()
            return gone

        def set_stack_top(self, path=None):
            """*Set Stack Top* — which photo the collapsed stack shows."""
            if path is None:
                chosen = self.grid.selected_paths()
                path = chosen[0] if chosen else None
            if path is None:
                return None
            try:
                stack_id = self.open_catalogue().set_stack_top(path)
            except ValueError as why:
                return self._refuse(str(why))
            self.refresh()
            return stack_id

        def add_to_stack(self, stack_id=None, paths=None):
            """Photos dragged onto a stack (p. 38)."""
            stack_id = self.selected_stack() if stack_id is None else stack_id
            if stack_id is None:
                return None
            paths = self.grid.selected_paths() if paths is None else paths
            added = self.open_catalogue().add_to_stack(stack_id, paths)
            self.refresh()
            return added

        def remove_from_stack(self, paths=None):
            """*Remove from Stack* — one photo leaves, the rest stay stacked."""
            paths = self.grid.selected_paths() if paths is None else paths
            cat = self.open_catalogue()
            for path in paths:
                cat.remove_from_stack(path)
            self.refresh()
            return len(paths)

        def selected_stack(self):
            """The stack the selection is in, if it is all in one."""
            stacks = {self.open_catalogue().stack_of(p)
                      for p in self.grid.selected_paths()}
            stacks.discard(None)
            return stacks.pop() if len(stacks) == 1 else None

        def expand_stack(self, stack_id, expand=True):
            """Show every photo in a stack, or collapse it back to one (p. 38)."""
            stack_id = int(stack_id)
            if expand:
                self.expanded_stacks.add(stack_id)
            else:
                self.expanded_stacks.discard(stack_id)
            self.refresh()
            return stack_id in self.expanded_stacks

        def _stack_toggled(self, stack_id, wanted):
            return self.expand_stack(stack_id, wanted)

        def stack_with_sources(self, path, sources):
            """A generated picture, kept with the frames it came from (p. 38).

            This is the one line of section L that reaches into the editor: the
            guide wants a stack *"for a generated panorama kept with its
            sources"*, so ``Main`` tells the organiser what it stitched and the
            result lands on top of its own frames rather than loose in the grid.

            Two rules it is written to:

            * **The result is the stack top.** It is the picture that was asked
              for; the brackets behind it are working material.
            * **Sources the Library has never heard of are not stacked.** A
              panorama stitched from files outside the Library has nothing to be
              kept *with*, and inventing rows for them would enrol folders nobody
              included — which is the one thing p. 16 is careful about.
            """
            cat = self.open_catalogue()
            known = [p for p in sources if cat.photo(p) is not None]
            if not known:
                return None
            photo_id = cat.add_photo(path)
            stack_id = cat.create_stack([photo_id] + [cat.photo_id(p) for p in known],
                                        top=photo_id)
            self.refresh()
            return stack_id

        # -- Creating smart albums, p. 29 ---------------------------------------

        def new_smart_album(self, name=None, conditions=None, match='all'):
            """A saved search. The conditions are the caller's, or the dialog's.

            The dialog is one row per condition with a field, an operator and a
            value, which is :data:`CONDITION_FIELDS` rendered — so a condition
            field added later (the map boundary, p. 53) appears in it without
            this method changing at all.
            """
            if name is None:
                name = self._ask('New Smart Album', 'Name of the smart album:')
            if not name:
                return None
            if conditions is None:
                conditions = self._ask_condition()
                if conditions is None:
                    return None
            album_id = self.open_catalogue().create_album(
                name, kind='smart', conditions=conditions, match=match)
            self.refresh()
            return album_id

        def _ask_condition(self):
            """One condition, through the three combos the guide's dialog has."""
            from PySide6.QtWidgets import QInputDialog
            fields = sorted(CONDITION_FIELDS)
            field, ok = QInputDialog.getItem(self, 'Condition', 'Match on:',
                                             fields, 0, False)
            if not ok:
                return None
            ops = list(CONDITION_FIELDS[field])
            op, ok = QInputDialog.getItem(self, 'Condition', '%s:' % field,
                                          ops, 0, False)
            if not ok:
                return None
            if field == 'boundary':
                # A boundary is picked from the ones that exist and stored by
                # id, because a boundary somebody renames must not empty the
                # album that uses it (see `_boundary_condition`).
                rows = self.open_catalogue().boundaries()
                if not rows:
                    self._refuse('There are no map boundaries yet. Draw one on '
                                 'the Map view first.')
                    return None
                names = [r['name'] for r in rows]
                chosen, ok = QInputDialog.getItem(self, 'Condition', 'Boundary:',
                                                  names, 0, False)
                if not ok:
                    return None
                return [{'field': field, 'op': op,
                         'value': rows[names.index(chosen)]['id']}]
            value, ok = QInputDialog.getText(self, 'Condition', 'Value:')
            if not ok:
                return None
            return [{'field': field, 'op': op, 'value': value}]

        # -- the Organize tab's context menu -------------------------------------

        def _organize_menu(self, pos):
            tree = self._organize_tree
            item = tree.itemAt(pos)
            if item is None:
                return None
            what = item.data(0, Qt.UserRole)
            m = self._hint(QMenu(tree))
            if what and what[0] == 'folder':
                path = what[1]
                m.addAction('Open Folder', lambda: self.set_scope(('folder', path)))
                m.addAction('New Folder…', lambda: self.new_folder(path))
                m.addAction('Rename Folder…', lambda: self.rename_folder(path))
                m.addAction('Remove from the Library…',
                            lambda: self.remove_folder(path))
            elif what and what[0] == 'album':
                album_id = what[1]
                row = self.open_catalogue().album(album_id)
                m.addAction('Open Album', lambda: self.set_scope(('album', album_id)))
                if row and row['kind'] != 'quick':
                    m.addAction('Rename Album…', lambda: self.rename_album(album_id))
                    m.addAction('Delete Album', lambda: self.delete_album(album_id))
                if row and row['kind'] == 'album':
                    m.addAction('Add the Selection',
                                lambda: self.add_to_album(album_id))
                    m.addAction('Delete the Selection from Album',
                               lambda: self.remove_from_album(album_id))
            elif what and what[0] == 'tag':
                tag_id = what[1]
                m.addAction('Show the Tag', lambda: self.set_scope(('tag', tag_id)))
                m.addAction('New Tag Inside…', lambda: self.new_tag(parent=tag_id))
                m.addAction('Rename Tag…', lambda: self.rename_tag(tag_id))
                m.addAction('Assign to the Selection',
                            lambda: self.tag_selection(tag_id))
                m.addAction('Detach from the Selection',
                            lambda: self.untag_selection(tag_id))
                if self.open_catalogue().tag(tag_id)['parent_id'] is not None:
                    m.addAction('Promote to the Top Level',
                                lambda: self.promote_tag(tag_id))
                m.addAction('Delete Tag', lambda: self.delete_tag(tag_id))
            elif what and what[0] == 'rating':
                stars = what[1]
                m.addAction('Show the Rating',
                            lambda: self.set_scope(('rating', stars)))
                m.addAction('Give the Selection this Rating',
                            lambda: self.rate_selection(stars))
            else:
                m.addAction('Show the Whole Library', lambda: self.set_scope(None))
            m.exec(tree.viewport().mapToGlobal(pos))
            return m

        def _hint(self, menu):
            """Put a menu built after ``__init__`` through the window's hint kit.

            ``paint.install_menu_hints`` reaches the menus standing at the end of
            ``Main.__init__`` and no others, so a menu built on a right-click is
            exactly the hint-blind case the kit's own comment names. The import
            is late because ``paint`` imports *this* module and not the other way
            round, and absent when a case builds the view on its own.
            """
            try:
                import paint
            except ImportError:                             # pragma: no cover
                return menu
            return paint.hint_menu(menu)

        def _ask(self, title, prompt, text=''):
            from PySide6.QtWidgets import QInputDialog
            name, ok = QInputDialog.getText(self, title, prompt, text=text)
            return name.strip() if ok else None

        def _refuse(self, message):
            """Say no where the guide says no, rather than doing nothing."""
            if self.win is not None:
                self.win.statusBar().showMessage(message, 4000)
            return None

        def shutdown(self):
            self.loader.close()
            self.map.canvas.loader.close()      # the tile pool is joined too
            if self.catalogue is not None:
                self.catalogue.close()

    # Every name in ``_WIDGET_NAMES``, because a name in that tuple and not in
    # this dict is an ``AttributeError`` turned into a ``KeyError`` — the three
    # map widgets were in the tuple alone until this card noticed.
    return {'ThumbnailLoader': ThumbnailLoader, 'LibraryGrid': LibraryGrid,
            'TileLoader': TileLoader, 'MapCanvas': MapCanvas, 'MapView': MapView,
            'MetadataPanel': MetadataPanel, 'Slideshow': Slideshow,
            'ShareDialog': ShareDialog, 'ImportGrid': ImportGrid,
            'ImportDialog': ImportDialog, 'OrganiserView': OrganiserView}
