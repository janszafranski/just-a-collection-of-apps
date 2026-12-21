#!/usr/bin/env python3
"""PAINTcanvas's organiser mode, half one — the catalogue, the scanner, the files.

This is the half of PhotoStack X8's organiser that has no window on it *and* no
grid either: the catalogue, the scanner, what the user puts on a photo, the EXIF
and IPTC reader and writer, Import and Include, the archive, the lifelong edit
history, Share without its dialog, and the shared thumbnail cache on disk.
``docs/ORGANISER-DESIGN.md`` beside this file is the note it is parts 1 and 3
of; its part 5 is the rule that put this text in three files instead of one.

So **nothing here imports PySide6 at module scope.** ``import organiser_store``
works on a machine with no Qt at all; the two classes that genuinely need Qt —
:class:`FolderWatcher` and :class:`ScanPool` — import it when they are built.
Everything else is plain Python and the standard library's ``sqlite3``.

The pieces, in the order the guide introduces them:

* :class:`Catalogue` — the SQLite database at
  ``$XDG_DATA_HOME/justapps/paint/library.sqlite3``, with the schema the design
  note writes out, ``schema_version`` from the first commit, and the indices
  chapter 5's filters read through.
* :func:`scan_folder` / :func:`scan_directory` / :meth:`Catalogue.rescan` — the
  scanner. A walk that compares each file's ``(path, mtime, size)`` with its
  catalogue row, batched, one transaction per batch, and **interruptible**,
  which is the direct answer to the forum's t269: a PhotoStack that would not
  shut down and held a quarter of a CPU with its window already gone.
* :func:`import_photos` / :func:`include_folder` — chapter 2's *Import* and
  *Include*, which are two different things (guide p. 16) and are the pair the
  register asks to be told apart.
* :func:`archive` — "back up your collection … or just new photos added since
  your last back up" (p. 6). The catalogue is what makes the incremental half
  cheap, because it knows what arrived when; the destination is what makes it
  correct, because it knows what is already there.
* :func:`develop` and :meth:`Catalogue.edits_of` — "all edits are permanently
  available in a History, beyond your current editing session", and "without
  original photos being overwritten" (p. 6). The editor's History dock is
  per-session undo over one open document; this is the ``edit`` table, and it is
  still there next week.
* :func:`share_items` / :func:`share_export` / :func:`apply_watermarks` /
  :func:`email_photos` / :func:`pan_source_rect` — chapter 7, minus its window.
  The Share dialog's own order is the thing to preserve: it asks *what*
  (Selection, Quick album, named album) before it asks *how*, and every one of
  those is a function here rather than a copy inside each method's pane. The
  watermark goes on the **shared copy** and never on the original, which is why
  :func:`share_export` has no code path that opens the source for writing.
* :func:`ensure_thumbnail` / :func:`invalidate_thumbnail` — the freedesktop
  thumbnail cache, which is a function of a path and a size and nothing else.
  It is on this side rather than beside the grid that draws from it because
  :func:`delete_photos` and the editor's ``Main._write`` both call into it, and
  a store that imported the view would be the one circle part 5 forbids.

What is **not** here is the Library itself: where a cell lands, which band a
photo is under, and the Qt widgets that paint them are ``organiser_view.py``,
which imports this module and is never imported by it. ``organiser.py`` is the
name the rest of the app still uses and re-exports both.
"""

import contextlib
import getpass
import json
import os
import re
import shutil
import sqlite3
import struct
import threading
import time

#: Bumped whenever the schema below changes, and written into ``schema_version``
#: on creation. A migration path that exists before there is anything to migrate
#: costs one table and one ``if``; added later it costs somebody's photo library
#: (``docs/ORGANISER-DESIGN.md``, part 1, rule 2). Version 2 is the first time
#: that path carried anything: ``photo.added_at`` and ``archive_run``, which the
#: incremental archive needs, arrived after version 1 had already written
#: catalogues. Version 3 adds ``photo.genre``, which is the ninth of the keys
#: *Grouping photos* (p. 35) bands the grid by.
SCHEMA_VERSION = 3

#: The schema, copied from ``docs/ORGANISER-DESIGN.md`` part 1 — one table per
#: noun, with the joins the filters need. The comments are the note's own and
#: say which page of the PhotoStack guide each column is there for.
SCHEMA_SQL = """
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
"""

#: One statement block per version, applied in order by :meth:`Catalogue._migrate`
#: to a catalogue written by an older build. Each block has to leave the database
#: in the state :data:`SCHEMA_SQL` would have created from nothing — the suite
#: checks that by migrating a database it has deliberately pushed back to
#: version 1 and comparing what comes out.
MIGRATIONS = {
    2: """
ALTER TABLE photo ADD COLUMN added_at REAL;
CREATE INDEX photo_added ON photo(added_at);
CREATE TABLE archive_run (
  id INTEGER PRIMARY KEY, dest TEXT NOT NULL, at REAL NOT NULL,
  copied INTEGER NOT NULL DEFAULT 0, bytes INTEGER NOT NULL DEFAULT 0,
  complete INTEGER NOT NULL DEFAULT 0);
CREATE INDEX archive_run_dest ON archive_run(dest, at);
CREATE INDEX edit_photo ON edit(photo_id, at);
""",
    3: """
ALTER TABLE photo ADD COLUMN genre TEXT;
""",
}

#: What the scanner considers a photo. Everything PAINTcanvas can open, plus the
#: raw suffixes the optional decoder handles (``docs/RAW-DECODER.md``) — a raw
#: file belongs in the Library whether or not this machine can develop it, or
#: the catalogue would forget half of a card the moment ``rawpy`` is absent.
PHOTO_SUFFIXES = frozenset("""
    jpg jpeg jpe jfif png gif bmp tif tiff webp ppm pgm pbm pnm tga ico xbm xpm
    spp psd heic heif avif
    cr2 cr3 nef nrw arw srf sr2 orf rw2 raf dng pef srw raw 3fr erf mrw kdc dcr
""".split())

#: How many files the scanner stats before it commits and looks up to see
#: whether it has been asked to stop. Small enough that closing the window is
#: not a visible wait, big enough that twenty thousand photos are not twenty
#: thousand transactions.
SCAN_BATCH = 200

# The columns the scanner owns: everything it can re-derive from the file, and
# nothing the user put there. Part 1's rule 1 — "the catalogue is a cache of the
# disk plus the facts only it holds" — is this tuple. Rating, quick tags, album
# membership, stacks and tags are absent from it on purpose, so a rescan can
# never eat them.
_SCANNED_COLUMNS = (
    'mtime', 'size', 'kind', 'width', 'height', 'duration',
    'taken_at', 'created_at', 'modified_at', 'lat', 'lon',
    'caption', 'author', 'copyright',
    'camera_make', 'camera_model', 'iso', 'focal_len',
    'exposure', 'aperture', 'flash', 'white_balance',
)

#: Insert a photo, or refresh the scanned columns of one already there. The
#: upsert rather than ``INSERT OR REPLACE`` is the same rule again: ``REPLACE``
#: deletes the row and writes a new one, which would take the rating, the quick
#: tags, the caption and -- through ``ON DELETE CASCADE`` -- every album and tag
#: the photo was in with it. The clash this guards against is real: the watcher
#: can insert a file between the rescan reading its snapshot and writing it.
#:
#: ``added_at`` is set on the insert and absent from the update, for the same
#: reason the rating is: when a photo joined the Library is a fact only the
#: catalogue holds, and a rescan that reset it would hand every refreshed photo
#: back to the next incremental archive as though it had just arrived.
_UPSERT_PHOTO_SQL = (
    'INSERT INTO photo (path, folder_id, added_at, %(cols)s) '
    'VALUES (?, ?, ?, %(marks)s) '
    'ON CONFLICT(path) DO UPDATE SET %(sets)s'
    % {'cols': ', '.join(_SCANNED_COLUMNS),
       'marks': ', '.join('?' * len(_SCANNED_COLUMNS)),
       'sets': ', '.join('%s = excluded.%s' % (c, c) for c in _SCANNED_COLUMNS)})


# --------------------------------------------------------------------------
# What the user puts on a photo — tags, stars and quick tags (ch. 3, pp. 40-43)
# --------------------------------------------------------------------------

#: What separates one level of a tag path from the next, in every direction a
#: nested tag is written or read: ``ensure_tag_path``, ``tag_path``, the band
#: title *Grouping photos* draws, and the keywords :func:`read_keywords` finds
#: on a file. One constant because a hierarchy spelled two ways is two
#: hierarchies — ``Places/Harbour`` arriving beside ``Places|Harbour`` is the
#: bug, and it is silent.
TAG_SEPARATOR = '/'

#: The separators a *file* may have used, which is not our choice to make.
#: Lightroom and Bridge write ``Places|Harbour`` into XMP, Windows and some
#: cameras write ``Places/Harbour``, and a keyword with neither is one level
#: deep. All three arrive as the same branch.
TAG_PATH_SEPARATORS = '/|>'

#: The preset action tags the guide ships (p. 42). Ordinary top-level tags —
#: see :meth:`Catalogue.ensure_action_tags` for why they are not a fifth kind
#: of thing.
ACTION_TAGS = ('Reviewed', 'To Fix', 'To Print', 'To Share')

#: Nought to five stars (p. 43). 0 is *unrated* and is a bucket of its own, not
#: a missing value: the guide's Not rated filter is a thing you can click.
RATING_MAX = 5

#: The Quick tags (p. 43), as bits of ``photo.quick``, each with the label the
#: guide gives its *on* state and the label it gives its *off* state. The pair
#: of labels is the whole reason this is a table and not two booleans — chapter
#: 5 filters on *Not flagged* and *Not rejected* by name, and the words belong
#: beside the bit rather than in whichever panel got there first.
QUICK_FLAGGED, QUICK_REJECTED = 1, 2
QUICK_TAGS = (
    ('flagged', QUICK_FLAGGED, 'Flagged', 'Not flagged'),
    ('rejected', QUICK_REJECTED, 'Rejected', 'Not rejected'),
)
QUICK_KEYS = tuple(k for k, _, _, _ in QUICK_TAGS)
QUICK_BITS = {k: b for k, b, _, _ in QUICK_TAGS}


def _as_list(photos):
    """One photo or many, as many. A path is one photo and not six characters."""
    if isinstance(photos, (str, bytes, int)) or isinstance(photos, dict):
        return [photos]
    return list(photos)


def _tag_parts(path):
    """``'Places / Harbour'`` → ``['Places', 'Harbour']``, blanks dropped.

    Blanks are dropped rather than refused because they are what a trailing
    separator means, and a file's keyword list is full of them.
    """
    if isinstance(path, (list, tuple)):
        parts = list(path)
    else:
        parts = re.split('[%s]' % re.escape(TAG_PATH_SEPARATORS), path or '')
    return [p.strip() for p in parts if p and p.strip()]


def _ancestor_ids(catalogue, tag_id):
    """Every tag above this one, nearest first. Cycle-safe, as ``tag_path`` is."""
    out, seen = [], {tag_id}
    row = catalogue.tag(tag_id)
    while row is not None and row['parent_id'] is not None:
        if row['parent_id'] in seen:                            # pragma: no cover
            break
        seen.add(row['parent_id'])
        out.append(row['parent_id'])
        row = catalogue.tag(row['parent_id'])
    return out


def quick_tags_for(row):
    """Which Quick tags this row carries, in the guide's order."""
    bits = int(row.get('quick') or 0)
    return tuple(k for k, bit, _, _ in QUICK_TAGS if bits & bit)


def quick_tag_title(row):
    """What a *Grouping photos* band of Quick tags is called (p. 35).

    A photo with both is under one band naming both, rather than under two: the
    bands partition the grid, and a thumbnail that appeared twice would be
    selected twice by one double-click on a title bar.
    """
    held = quick_tags_for(row)
    if not held:
        return 'No quick tag'
    labels = {k: on for k, _, on, _ in QUICK_TAGS}
    return ', '.join(labels[k] for k in held)


# --------------------------------------------------------------------------
# Keywords already written on a file — "tags ... arrive as tags" (p. 40)
# --------------------------------------------------------------------------

def read_keywords(path):
    """Every tag the *file* already carries, as paths, de-duplicated and sorted.

    Three places hold keywords and a real collection has all three, so all
    three are read and the results are merged rather than the first hit winning:

    * **XMP ``dc:subject``** — what Lightroom, Bridge, digiKam and darktable
      write, and the only one of the three that is a list by construction;
    * **IPTC-IIM 2:25** — the Photoshop APP13 block, which is what PhotoStack's
      own contemporaries wrote and is still in anything that passed through
      Photoshop CS;
    * **EXIF ``XPKeywords`` (0x9C9E)** — Windows Explorer's *Tags* field, UTF-16
      and semicolon-separated, which is where a photo tagged on Jan's old PC
      would have it.

    Merged and not first-hit because the three disagree in practice: a file
    tagged in Lightroom and then edited in Photoshop carries XMP and IPTC that
    have drifted apart, and taking either alone loses whichever the user did
    last. Nesting survives — ``Places|Harbour`` from XMP and ``Places/Harbour``
    from Explorer are one branch, which is what :data:`TAG_PATH_SEPARATORS` is
    for.

    A file Pillow cannot open, or one with no metadata at all, gets ``[]``. No
    new dependency: this is the same Pillow ``read_metadata`` already uses.
    """
    found = []
    try:
        from PIL import Image
    except ImportError:                                         # pragma: no cover
        return found
    try:
        with Image.open(path) as img:
            found += _xmp_subjects(img)
            found += _iptc_keywords(img)
            found += _xp_keywords(img)
    except Exception:
        return found
    out = []
    for raw in found:
        path_text = TAG_SEPARATOR.join(_tag_parts(raw))
        if path_text and path_text not in out:
            out.append(path_text)
    return sorted(out)


def _xmp_subjects(img):
    """``dc:subject`` out of the XMP packet, however deeply Pillow nests it.

    ``Image.getxmp`` hands back the XML as nested dictionaries, and how deep
    ``subject`` sits depends on whether the writer used an ``rdf:Bag``, an
    ``rdf:Seq`` or a bare value — so this walks for the key rather than
    indexing a path that holds for one writer's files.
    """
    try:
        xmp = img.getxmp()
    except Exception:                                           # pragma: no cover
        return []
    return _strings_under(_find_key(xmp, 'subject'))


def _iptc_keywords(img):
    try:
        from PIL import IptcImagePlugin
        info = IptcImagePlugin.getiptcinfo(img) or {}
    except Exception:                                           # pragma: no cover
        return []
    return [v.decode('utf-8', 'replace') if isinstance(v, bytes) else str(v)
            for v in _as_list(info.get((2, 25)) or [])]


def _xp_keywords(img):
    """Explorer's *Tags*: UTF-16-LE, NUL-terminated, semicolons between."""
    try:
        raw = img.getexif().get(0x9C9E)
    except Exception:                                           # pragma: no cover
        return []
    if isinstance(raw, bytes):
        raw = raw.decode('utf-16-le', 'replace')
    if not isinstance(raw, str):
        return []
    return raw.replace('\x00', '').split(';')


def _find_key(blob, want):
    """The first value under *want*, anywhere in nested dicts and lists."""
    if isinstance(blob, dict):
        if want in blob:
            return blob[want]
        for value in blob.values():
            found = _find_key(value, want)
            if found is not None:
                return found
    elif isinstance(blob, list):
        for value in blob:
            found = _find_key(value, want)
            if found is not None:
                return found
    return None


def _strings_under(blob):
    if blob is None:
        return []
    if isinstance(blob, str):
        return [blob]
    if isinstance(blob, dict):
        out = []
        for value in blob.values():
            out += _strings_under(value)
        return out
    if isinstance(blob, (list, tuple)):
        out = []
        for value in blob:
            out += _strings_under(value)
        return out
    return []                                                   # pragma: no cover


# --------------------------------------------------------------------------
# Where the catalogue lives
# --------------------------------------------------------------------------

def data_dir():
    """``$XDG_DATA_HOME/justapps/paint``, the suite's own data directory.

    Not ``QSettings``: that holds preferences — window geometry, dock state,
    which mode you were last in. A catalogue of twenty thousand photos is data,
    and ``~/.local/share/justapps/`` is already where this suite keeps the data
    its apps share (``images/``, ``frames/``, ``recents.json``), so it is the
    directory a backup of Jan's work already covers.
    """
    base = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
    return os.path.join(base, 'justapps', 'paint')


def catalogue_path():
    """The database file itself."""
    return os.path.join(data_dir(), 'library.sqlite3')


def is_photo(path):
    """Does the scanner consider this file a photo?"""
    return os.path.splitext(path)[1].lower().lstrip('.') in PHOTO_SUFFIXES


# --------------------------------------------------------------------------
# EXIF — read on insert, and again when the file changes underneath us
# --------------------------------------------------------------------------

def _exif_number(value):
    """Pillow hands back ``IFDRational`` for most numeric tags."""
    try:
        return float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _exif_text(value):
    if isinstance(value, bytes):
        value = value.decode('utf-8', 'replace')
    if value is None:
        return None
    value = str(value).strip().strip('\x00').strip()
    return value or None


def _exif_timestamp(value):
    """``"2013:08:08 14:30:00"`` — EXIF's own format — to a POSIX timestamp.

    EXIF dates carry no zone, so they are read as local time, which is what the
    camera's clock was set to and what the guide's *Date Taken* column means.
    """
    text = _exif_text(value)
    if not text:
        return None
    for fmt in ('%Y:%m:%d %H:%M:%S', '%Y-%m-%d %H:%M:%S', '%Y:%m:%d'):
        try:
            return time.mktime(time.strptime(text[:len(time.strftime(fmt))], fmt))
        except (ValueError, OverflowError):
            continue
    return None


def _exposure_text(seconds):
    """``1/125`` rather than ``0.008``, which is what a camera and the guide say."""
    if not seconds or seconds <= 0:
        return None
    if seconds >= 1:
        return ('%g' % seconds) + ' sec'
    return '1/%d' % round(1.0 / seconds)


def _gps_degrees(coordinate, ref):
    """EXIF stores a position as three rationals and a hemisphere letter."""
    try:
        d, m, s = (float(v) for v in coordinate)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    deg = d + m / 60.0 + s / 3600.0
    if str(ref).upper().startswith(('S', 'W')):
        deg = -deg
    return deg


_FLASH_FIRED = {0: 'Did not fire', 1: 'Fired'}
_WHITE_BALANCE = {0: 'Auto', 1: 'Manual'}


def read_metadata(path):
    """Everything about a photo that the file itself knows.

    The three dates (guide p. 34 sorts on all three, which is why the catalogue
    keeps three columns and not one), the dimensions, the camera fields, the
    geo-tag (p. 54) and the IPTC text the metadata panel will later edit.

    Pillow and not an EXIF library: ``install.sh`` works hard to keep the
    dependency list at PySide6, Pillow and NumPy, and the organiser is forbidden
    from adding a sixth. A file Pillow cannot open — a raw this machine has no
    decoder for, a truncated download — still gets its ``stat`` fields and its
    row; it simply has no EXIF, which is the honest answer rather than no row.
    """
    st = os.stat(path)
    meta = {
        'mtime': st.st_mtime,
        'size': st.st_size,
        'kind': os.path.splitext(path)[1].lower().lstrip('.') or None,
        'width': None, 'height': None, 'duration': None,
        'taken_at': None,
        # st_ctime and not a birth time: Linux has no portable creation stamp,
        # and the guide's "File Creation Date" is the nearest thing the kernel
        # will say. It is a real, distinct date, which is what p. 34 sorts on.
        'created_at': st.st_ctime,
        'modified_at': st.st_mtime,
        'lat': None, 'lon': None,
        'caption': None, 'author': None, 'copyright': None,
        'camera_make': None, 'camera_model': None, 'iso': None, 'focal_len': None,
        'exposure': None, 'aperture': None, 'flash': None, 'white_balance': None,
    }
    try:
        from PIL import ExifTags, Image
    except ImportError:                                         # pragma: no cover
        return meta
    try:
        with Image.open(path) as img:
            meta['width'], meta['height'] = img.size
            exif = img.getexif()
    except Exception:
        return meta
    if not exif:
        return meta

    base = ExifTags.Base
    get = exif.get

    def ifd(which):
        try:
            return exif.get_ifd(which)
        except Exception:                                       # pragma: no cover
            return {}

    photo_ifd = ifd(base.ExifOffset.value) or {}

    def tag(name, default=None):
        key = getattr(base, name).value
        if key in photo_ifd:
            return photo_ifd[key]
        return get(key, default)

    meta['taken_at'] = (_exif_timestamp(tag('DateTimeOriginal'))
                        or _exif_timestamp(tag('DateTimeDigitized'))
                        or _exif_timestamp(tag('DateTime')))
    # *File Creation Date* (p. 45) when the file itself has an opinion. Linux has
    # no settable creation stamp at all — ``st_ctime`` is the inode's change time
    # and the kernel moves it on every write — so *Changing date and time* could
    # not make a change to it stick if the only place it lived were the stat. It
    # lives in EXIF's ``DateTimeDigitized``, which is exactly "when the image was
    # digitised", and the stat is the fallback for a file with no such tag. A
    # photo with no Date Taken at all borrows the digitised stamp for both, which
    # is the fallback chain above and what every other photo manager does.
    meta['created_at'] = (_exif_timestamp(tag('DateTimeDigitized'))
                          or meta['created_at'])
    meta['caption'] = _exif_text(tag('ImageDescription'))
    meta['author'] = _exif_text(tag('Artist'))
    meta['copyright'] = _exif_text(tag('Copyright'))
    meta['camera_make'] = _exif_text(tag('Make'))
    meta['camera_model'] = _exif_text(tag('Model'))

    iso = tag('ISOSpeedRatings')
    if isinstance(iso, (list, tuple)):
        iso = iso[0] if iso else None
    iso = _exif_number(iso)
    meta['iso'] = int(iso) if iso else None

    meta['focal_len'] = _exif_number(tag('FocalLength'))
    meta['aperture'] = _exif_number(tag('FNumber'))
    meta['exposure'] = _exposure_text(_exif_number(tag('ExposureTime')))

    flash = _exif_number(tag('Flash'))
    if flash is not None:
        meta['flash'] = _FLASH_FIRED.get(int(flash) & 1)
    balance = _exif_number(tag('WhiteBalance'))
    if balance is not None:
        meta['white_balance'] = _WHITE_BALANCE.get(int(balance))

    gps = ifd(base.GPSInfo.value) or {}
    if gps:
        lat = _gps_degrees(gps.get(ExifTags.GPS.GPSLatitude.value),
                           gps.get(ExifTags.GPS.GPSLatitudeRef.value, 'N'))
        lon = _gps_degrees(gps.get(ExifTags.GPS.GPSLongitude.value),
                           gps.get(ExifTags.GPS.GPSLongitudeRef.value, 'E'))
        if lat is not None and lon is not None:
            meta['lat'], meta['lon'] = lat, lon
    return meta


# --------------------------------------------------------------------------
# Chapter 4 — Map boundaries (p. 57): the geometry, which needs no map
# --------------------------------------------------------------------------
#
# "Draw a boundary segment by segment and close it on its first point, name it,
# and an album can be *photos taken on Paradise Island*." Strip the map off that
# sentence and what is left is a named list of latitude/longitude vertices and
# the question *is this photo inside it*, which is arithmetic over two numbers a
# column already holds. That is where this box's weight is, and it is why none of
# the three functions here knows what a tile is.
#
# Three decisions, each of which could have been made the easy and wrong way:
#
# 1. **A point exactly on the outline is inside.** A user who drew the line
#    through a harbour wall meant the harbour wall. Ray casting on its own gives
#    whichever answer the floating-point lands on, which is the one kind of
#    answer a boundary must not give — so the edge is tested for first and
#    answered explicitly.
# 2. **A polygon is closed by the *drawing*, not by the data.** The guide closes
#    one by clicking its first point again, so the gesture naturally produces a
#    list whose last vertex repeats its first. :func:`close_polygon` drops that
#    repeat rather than storing it: a ring is implicitly closed, and a stored
#    duplicate is a zero-length edge that every consumer then has to skip.
# 3. **Longitude is unwrapped before anything is compared.** A boundary drawn
#    across the 180th meridian arrives as vertices at +179 and −179, and a naive
#    ray cast reads that as a polygon stretching the whole way round the world
#    the other way — so the Fiji case would hold every photo on Earth except the
#    ones actually in it. Both the polygon and the point being tested are shifted
#    onto one continuous run of longitude first. Latitude needs none of this:
#    there is no wrap at a pole, only a limit.

#: Beyond this and a point is at a pole, where a boundary has no inside.
MAX_LATITUDE = 90.0


def close_polygon(points):
    """The vertex ring for a boundary drawn segment by segment, p. 57.

    Takes ``(lat, lon)`` pairs in the order they were clicked and returns them as
    a list of ``[lat, lon]`` floats with the closing click — a repeat of the
    first point — and any other consecutive repeat removed. Fewer than three
    distinct vertices is an error: two points are a line, and a line has no
    inside, so a boundary made of one would be a smart album that is empty for a
    reason nobody could see.
    """
    ring = []
    for point in points:
        lat, lon = (float(v) for v in point)
        if not -MAX_LATITUDE <= lat <= MAX_LATITUDE:
            raise ValueError('latitude is −90 to 90, not %r' % (lat,))
        if not -180.0 <= lon <= 180.0:
            raise ValueError('longitude is −180 to 180, not %r' % (lon,))
        if ring and ring[-1] == [lat, lon]:
            continue
        ring.append([lat, lon])
    # The closing click, which is the gesture and not a vertex.
    while len(ring) > 1 and ring[0] == ring[-1]:
        ring.pop()
    if len(ring) < 3:
        raise ValueError('a boundary is at least three points, got %d' % len(ring))
    return ring


def _unwrapped(ring):
    """*ring*'s longitudes on one continuous run — decision 3 above.

    A polygon whose longitudes span more than half the world is read as one that
    crosses the 180th meridian rather than one that wraps the long way round, and
    its western vertices are shifted up by a full turn. Returns
    ``(ring, shifted)`` so the point being tested can be shifted to match.
    """
    lons = [lon for _lat, lon in ring]
    if not lons or max(lons) - min(lons) <= 180.0:
        return (ring, False)
    return ([[lat, lon + 360.0 if lon < 0 else lon] for lat, lon in ring], True)


def point_in_polygon(lat, lon, polygon):
    """Is ``(lat, lon)`` inside *polygon*? A vertex or an edge counts as inside.

    *polygon* is a ring of ``(lat, lon)`` pairs or the JSON text of one, which is
    the form :class:`Catalogue` stores. Ray casting, horizontally, counting the
    edges the ray crosses — the standard algorithm, with decision 1's explicit
    on-the-line test in front of it because the standard algorithm has no opinion
    there.
    """
    if isinstance(polygon, (str, bytes)):
        polygon = json.loads(polygon)
    ring = [[float(a), float(b)] for a, b in polygon]
    if len(ring) < 3:
        return False
    ring, shifted = _unwrapped(ring)
    lat, lon = float(lat), float(lon)
    if shifted and lon < 0:
        lon += 360.0
    inside = False
    for n in range(len(ring)):
        y1, x1 = ring[n - 1]
        y2, x2 = ring[n]
        if _on_segment(lat, lon, y1, x1, y2, x2):
            return True
        if (y1 > lat) != (y2 > lat):
            # Where this edge crosses the latitude of the point. ``y2 != y1``
            # here by the test above, so the division is safe.
            at = x1 + (lat - y1) * (x2 - x1) / (y2 - y1)
            if lon < at:
                inside = not inside
    return inside


def _on_segment(lat, lon, y1, x1, y2, x2):
    """Is the point on the segment, to within a tolerance a drag can hit?

    ``1e-9`` degrees is a tenth of a millimetre at the equator: far below
    anything a geo-tag means, and far above the error of the cross product below
    on coordinates of this size.
    """
    cross = (x2 - x1) * (lat - y1) - (y2 - y1) * (lon - x1)
    if abs(cross) > 1e-9:
        return False
    return (min(x1, x2) - 1e-9 <= lon <= max(x1, x2) + 1e-9
            and min(y1, y2) - 1e-9 <= lat <= max(y1, y2) + 1e-9)


#: Parsed rings by the JSON they came from, so the SQL function below parses one
#: boundary once per query rather than once per photo. Bounded, because the
#: alternative is a cache that grows with every boundary ever queried in a
#: session; a dozen is more boundaries than the guide's own example needs.
_RING_CACHE = {}


def _inside_boundary(lat, lon, polygon):
    """The SQLite function behind the ``boundary`` condition. ``1``/``0``.

    Registered on the connection rather than spelled out of SQL arithmetic: a
    ray cast is a loop over the vertices, and SQLite has no loop. Photos with no
    geo-tag never reach this — the condition's own ``IS NOT NULL`` guard stops
    them — and a boundary row that has gone is ``0`` rather than an error,
    because a query is not the place to discover a deleted boundary.
    :meth:`Catalogue.delete_boundary` is, and it refuses.
    """
    if lat is None or lon is None or not polygon:
        return 0
    ring = _RING_CACHE.get(polygon)
    if ring is None:
        if len(_RING_CACHE) > 12:
            _RING_CACHE.clear()
        ring = _RING_CACHE[polygon] = json.loads(polygon)
    return 1 if point_in_polygon(lat, lon, ring) else 0


# --------------------------------------------------------------------------
# Smart albums — chapter 3, p. 29: a saved search, not a list
# --------------------------------------------------------------------------
#
# "This is the box the catalogue's schema exists for." A smart album is a set of
# conditions over Date Taken, File Format, Name, Tag, Rating and a map boundary,
# combined with AND or OR, and **re-evaluated** — so it is a ``WHERE`` clause,
# and the work here is turning one condition into one SQL fragment and its
# parameters. Nothing is cached and nothing is materialised: ``album_photo`` has
# no rows for a smart album at all, which is what makes "a photo imported later
# and matching joins the album by itself" true by construction rather than by a
# hook somebody has to remember to call from every path that adds a photo.
#
# Three decisions are worth naming, because each is a thing that could have been
# done the easy and wrong way:
#
# 1. **The conditions are checked when they are written, not when they are
#    run.** A smart album is saved once and read for years; a typo in a field
#    name that only shows up as an empty album in six months is the bug this
#    guards against. :func:`smart_search` normalises and checks, and
#    :meth:`Catalogue.create_album` goes through it.
# 2. **``since`` is relative and ``after`` is absolute**, which is why the guide
#    lists both. ``after`` takes an instant; ``since`` takes a number of days and
#    is measured from *now* every time the album is read. An album that says
#    "the last thirty days" and means "after 20 November 2026" is not a smart
#    album.
# 3. **The map boundary was a slot, not a stub**, and JAN-854 filled it: the
#    ``boundary`` field has a builder now, :func:`_boundary_condition`, and
#    nothing else about smart albums changed for it — one key in
#    :data:`CONDITION_SQL` and one function on the connection, exactly as this
#    paragraph promised. :func:`smart_where` still raises for a field that is in
#    :data:`CONDITION_FIELDS` and absent from :data:`CONDITION_SQL`, because a
#    smart album that quietly returns no photos is indistinguishable from one
#    that correctly returns no photos.

#: ``field: (operators, …)`` — the conditions the guide's dialog offers, p. 29.
CONDITION_FIELDS = {
    'date': ('on', 'before', 'after', 'between', 'since'),
    'format': ('is', 'is not'),
    'name': ('is', 'contains', 'starts with', 'ends with'),
    'tag': ('is', 'is not'),
    'rating': ('is', 'at least', 'at most'),
    'boundary': ('inside', 'outside'),
}

#: How two conditions are joined. The guide's own two words.
MATCH_MODES = {'all': 'AND', 'any': 'OR'}


def smart_search(conditions=(), match='all'):
    """Normalise and check a saved search. Returns ``{'match', 'conditions'}``.

    Every condition arrives as ``{'field', 'op', 'value'}`` and leaves the same
    shape with the field and the operator checked against
    :data:`CONDITION_FIELDS`, so what goes into ``album.query`` is something a
    later build can still read. A condition this build cannot *run* — the map
    boundary — still normalises, because an album saved by a build that has the
    Map view must survive being opened by one that does not.
    """
    if match not in MATCH_MODES:
        raise ValueError('match is "all" or "any", not %r' % (match,))
    out = []
    for condition in conditions:
        field = condition['field']
        op = condition.get('op')
        if field not in CONDITION_FIELDS:
            raise ValueError('no such condition field: %r' % (field,))
        if op not in CONDITION_FIELDS[field]:
            raise ValueError('%s cannot be %r — only %s'
                             % (field, op, ', '.join(CONDITION_FIELDS[field])))
        value = condition.get('value')
        if op == 'between' and (not isinstance(value, (list, tuple)) or len(value) != 2):
            raise ValueError('"between" wants two dates, got %r' % (value,))
        out.append({'field': field, 'op': op,
                    'value': list(value) if isinstance(value, tuple) else value})
    return {'match': match, 'conditions': out}


def smart_where(conditions, match='all'):
    """``(sql, params)`` for the ``WHERE`` of a smart album's photo query.

    The photo table is aliased ``p`` by every caller. An empty condition list is
    ``0`` and not ``1``: a smart album with no conditions matches **nothing**,
    because a half-built album that silently holds the whole Library is how
    somebody comes to delete twenty thousand photos out of one.
    """
    if isinstance(conditions, dict):          # a whole saved search, as stored
        conditions, match = conditions['conditions'], conditions['match']
    if match not in MATCH_MODES:
        raise ValueError('match is "all" or "any", not %r' % (match,))
    parts, params = [], []
    for condition in conditions:
        field = condition['field']
        builder = CONDITION_SQL.get(field)
        if builder is None:
            if field not in CONDITION_FIELDS:
                raise ValueError('no such condition field: %r' % (field,))
            raise NotImplementedError(
                'the %s condition lands with the Mapping box (p. 53); '
                'this build cannot evaluate it' % field)
        sql, bound = builder(condition.get('op'), condition.get('value'))
        parts.append('(%s)' % sql)
        params.extend(bound)
    if not parts:
        return ('0', [])
    return ((' %s ' % MATCH_MODES[match]).join(parts), params)


def _as_timestamp(value):
    """A UNIX timestamp from a timestamp, a ``date``/``datetime``, or ISO text.

    Three forms because three callers have three different things to hand: the
    dialog has a ``QDate``, which gives a ``date``; the catalogue has a float;
    and the JSON in ``album.query`` has whichever of those survived
    ``json.dumps`` — a float or a string.

    The colons are EXIF's own separator (``2013:08:08 14:30:00``), which the
    Metadata tab's *Date Taken* box shows back to the user and takes typed in —
    so text copied out of a file's raw EXIF is text this accepts.
    """
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if hasattr(value, 'timetuple'):                     # date / datetime
        return time.mktime(value.timetuple()[:8] + (-1,))
    if isinstance(value, str):
        text = value.strip().replace('T', ' ')
        for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d',
                    '%Y:%m:%d %H:%M:%S', '%Y:%m:%d %H:%M', '%Y:%m:%d'):
            try:
                return time.mktime(time.strptime(text, fmt))
            except ValueError:
                continue
    raise ValueError('not a date: %r' % (value,))


def _day_bounds(value):
    """``(start, end)`` of the local day *value* falls in, as timestamps.

    *on* a date is a day and not an instant, and the day is the local one: a
    photo taken at nine in the evening on the 8th was taken on the 8th wherever
    UTC thinks it was.
    """
    start = time.mktime(time.localtime(_as_timestamp(value))[:3] + (0, 0, 0, 0, 0, -1))
    return (start, start + 86400.0)


def local_day(stamp):
    """``'YYYY-MM-DD'`` for the local day *stamp* falls in; ``None`` for ``None``.

    The one answer to "which day is this photo on", shared by three callers that
    would otherwise each have their own: chapter 5's *Date taken* category
    (p. 63), the grid's Date Taken bands (p. 35) and the date filter itself. ISO
    and not ``dd/mm/yyyy`` because this is the *key* — it sorts, it survives
    ``json.dumps``, and :func:`_as_timestamp` reads it back; the day's label is
    :func:`day_label`'s job.

    It is also registered on the connection as ``localday`` so the SQL that
    lists the days present cuts them exactly where the Python that bands the
    grid cuts them.
    """
    if stamp is None:
        return None
    return time.strftime('%Y-%m-%d', time.localtime(float(stamp)))


#: What a band is called when the photo has no answer for the key. Named rather
#: than left out, because chapter 5 sells the empty buckets as a feature — "tell
#: the processed photos from the unprocessed ones" is the *Not tagged* band.
#:
#: It is here, and not beside :data:`GROUP_FIELDS` in ``organiser_view.py`` with
#: the rest of the grouping, for one reason: :func:`day_label` below reads it,
#: and a store that imported the view would be the circle part 5 of the design
#: note split this file to avoid.
GROUP_EMPTY = {
    'album': 'Not in an album',
    'date': 'No date',
    'tag': 'Not tagged',
    'quicktag': 'No quick tag',
    'genre': 'No genre',
    'rating': 'Not rated',
    'folder': 'No folder',
    'type': '?',
}


def day_label(day):
    """``'2013-08-08'`` → ``'08/08/2013'`` — the guide's own date format.

    The same words the grid writes on a Date Taken band bar, so the tab and the
    bar name a day identically; the band's is cut by :func:`group_title` out of
    the same :func:`local_day`.
    """
    if not day:
        return GROUP_EMPTY['date']
    return '%s/%s/%s' % (day[8:10], day[5:7], day[0:4])


def human_size(n):
    """``1536`` → ``'1.5 KB'`` — a file size as both halves write it.

    On this side of the split because :func:`_field_text` reads it for the
    Metadata panel's *File Size* row; also read by :func:`detail_lines` and
    :func:`flyout_lines` in ``organiser_view.py``, which is the point of there
    being one of it — a photo's size reads the same under the thumbnail as it
    does in the panel.
    """
    if not n:
        return '—'
    n = float(n)
    for unit in ('bytes', 'KB', 'MB', 'GB'):
        if n < 1024 or unit == 'GB':
            return ('%d %s' if unit == 'bytes' else '%.1f %s') % (n, unit)
        n /= 1024.0


def _casefold(text):
    return None if text is None else str(text).casefold()


def _date_condition(op, value):
    # NULL is not a date: a photo with no Date Taken matches no date condition,
    # rather than falling through SQL's three-valued logic into "maybe".
    if op == 'on':
        start, end = _day_bounds(value)
        return ('p.taken_at >= ? AND p.taken_at < ?', [start, end])
    if op == 'before':
        return ('p.taken_at IS NOT NULL AND p.taken_at < ?', [_as_timestamp(value)])
    if op == 'after':
        return ('p.taken_at > ?', [_as_timestamp(value)])
    if op == 'between':
        first, last = sorted(_as_timestamp(v) for v in value)
        return ('p.taken_at >= ? AND p.taken_at <= ?', [first, last])
    # 'since': the last N days, measured now — see decision 2 above.
    return ('p.taken_at >= ?', [time.time() - float(value) * 86400.0])


def _format_condition(op, value):
    kind = str(value).strip().lower().lstrip('.')
    if op == 'is':
        return ('p.kind = ?', [kind])
    # ``IS NOT`` and not ``<>``: a raw this machine could not identify has a NULL
    # kind, and "File Format is not JPEG" is true of it.
    return ('p.kind IS NOT ?', [kind])


def _name_condition(op, value):
    pattern = {'is': '%s', 'contains': '%%%s%%',
               'starts with': '%s%%', 'ends with': '%%%s'}[op]
    # ``basename`` is registered on the connection rather than spelled out of
    # ``rtrim``/``replace``: the SQL idiom for it misreads a path whose directory
    # name repeats inside it, and a folder called ``2013`` under ``2013`` is not
    # an exotic case.
    return ("basename(p.path) LIKE ? ESCAPE '\\'",
            [pattern % re.sub(r'([\\%_])', r'\\\1', str(value))])


def _tag_condition(op, value):
    exists = ('EXISTS(SELECT 1 FROM photo_tag pt JOIN tag t ON t.id = pt.tag_id '
              'WHERE pt.photo_id = p.id AND t.name = ?)')
    return (exists if op == 'is' else 'NOT ' + exists, [str(value)])


def _rating_condition(op, value):
    sql = {'is': 'p.rating = ?', 'at least': 'p.rating >= ?',
           'at most': 'p.rating <= ?'}[op]
    return (sql, [int(value)])


def _boundary_condition(op, value):
    """*inside* / *outside* a named map boundary — p. 57's smart-album condition.

    The polygon is **not** bound into the statement; the boundary's row is joined
    to and read at query time, so redrawing the outline of Paradise Island
    changes which photos the album holds without the album being touched. That is
    the whole claim of a smart album — it is a query and not a list.

    *value* is the boundary's ``id``, which is what the dialog writes, because a
    boundary somebody renames must not empty the album that uses it. A name is
    accepted too, for a query written by hand or carried in from elsewhere.

    **A photo with no geo-tag is neither inside nor outside.** It is nowhere, and
    the same three-valued-logic rule the date condition states applies: an
    un-tagged photo matches no boundary condition in either direction, rather
    than falling into *outside* and quietly making "everywhere but the island"
    mean "everything I never geo-tagged".
    """
    column = 'b.id = ?' if isinstance(value, int) and not isinstance(value, bool) else 'b.name = ?'
    found = ('EXISTS(SELECT 1 FROM boundary b WHERE %s '
             'AND inside_boundary(p.lat, p.lon, b.polygon))' % column)
    tagged = 'p.lat IS NOT NULL AND p.lon IS NOT NULL'
    return ('%s AND %s%s' % (tagged, '' if op == 'inside' else 'NOT ', found),
            [value])


#: ``field: builder`` — one fragment builder per condition field. A dict and not
#: an ``if`` chain because the *Mapping* box (p. 53) filled the ``boundary`` slot
#: by adding a key here, and nothing else about smart albums had to change for
#: it (JAN-854). :func:`smart_where` raises for a field that is in
#: :data:`CONDITION_FIELDS` and absent from this.
CONDITION_SQL = {
    'date': _date_condition,
    'format': _format_condition,
    'name': _name_condition,
    'tag': _tag_condition,
    'rating': _rating_condition,
    'boundary': _boundary_condition,
}


# --------------------------------------------------------------------------
# The catalogue
# --------------------------------------------------------------------------

class Catalogue:
    """The SQLite database the Library is a view of.

    ``check_same_thread=False`` and a lock around every statement, because the
    scanner runs on :class:`ScanPool`'s threads while the grid reads on the GUI
    thread. One connection with a lock rather than one per thread, so a reader
    never sees a batch half-written.
    """

    def __init__(self, path=None):
        self.path = path or catalogue_path()
        if self.path != ':memory:':
            os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self.db.execute('PRAGMA foreign_keys = ON')
            if self.path != ':memory:':
                self.db.execute('PRAGMA journal_mode = WAL')
            # A smart album's Name condition is about the file's name and not the
            # path to it (p. 29). Python's own ``basename`` through
            # ``create_function`` rather than the ``rtrim``/``replace`` idiom,
            # which misreads a path whose directory name repeats inside it.
            self.db.create_function('basename', 1, os.path.basename,
                                    deterministic=True)
            # Chapter 5's *Filter by date* (p. 63) groups the Library into the
            # days it actually has photos on, and the grid's own Date Taken
            # bands (p. 35) are cut by :func:`group_title` out of
            # ``time.localtime``. Both go through :func:`local_day`, so the tab
            # and the grid agree *by construction* rather than by two
            # implementations of "which day is this" happening to match —
            # SQLite's own ``date(…, 'localtime')`` reads the zone database
            # separately and need not agree about a historical DST change.
            self.db.create_function('localday', 1, local_day, deterministic=True)
            # *Smart search* (p. 5) is case-insensitive, and SQL ``LIKE`` is
            # case-insensitive for ASCII only — so ``Café`` would not be found
            # by ``café``. ``str.casefold`` is Unicode's own answer and costs
            # one more registration.
            self.db.create_function('casefold', 1, _casefold, deterministic=True)
            # A map boundary's condition (p. 57) is a ray cast over the ring's
            # vertices, and SQLite has no loop to do it with. Same mechanism and
            # same reason as the three above.
            self.db.create_function('inside_boundary', 3, _inside_boundary,
                                    deterministic=True)
            self._migrate()

    # -- lifecycle ---------------------------------------------------------

    def close(self):
        with self._lock:
            self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def _migrate(self):
        have = {r[0] for r in self.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if 'schema_version' not in have:
            self.db.executescript(SCHEMA_SQL)
            self.db.execute('INSERT INTO schema_version (v) VALUES (?)',
                            (SCHEMA_VERSION,))
            self.db.commit()
            return
        row = self.db.execute('SELECT v FROM schema_version').fetchone()
        version = row[0] if row else 0
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                'this catalogue was written by a newer PAINTcanvas '
                '(schema %d, this build understands %d): %s'
                % (version, SCHEMA_VERSION, self.path))
        # Forward, one version at a time, each in its own transaction, so a
        # migration that fails half way leaves the version it has not finished
        # unclaimed rather than claiming it. This is the path part 1's rule 2
        # bought on day one; version 2 is the first thing to walk down it.
        for step in range(version + 1, SCHEMA_VERSION + 1):
            self.db.executescript(MIGRATIONS[step])
            self.db.execute('UPDATE schema_version SET v = ?', (step,))
            self.db.commit()

    @property
    def schema_version(self):
        with self._lock:
            row = self.db.execute('SELECT v FROM schema_version').fetchone()
        return row[0] if row else 0

    # -- plumbing ----------------------------------------------------------

    def execute(self, sql, params=()):
        with self._lock:
            return self.db.execute(sql, params)

    def query(self, sql, params=()):
        """A list of plain dicts — nothing outside this module holds a cursor."""
        with self._lock:
            return [dict(r) for r in self.db.execute(sql, params).fetchall()]

    # -- folders -----------------------------------------------------------

    def ensure_folder(self, path, watched=True, parent_id=None):
        """The folder row for *path*, created if it is new. Returns its id.

        An existing row's ``watched`` flag is raised but never lowered here:
        *Include folder* watches, and only *Remove from the Library* unwatches.
        """
        path = os.path.abspath(path)
        with self._lock:
            row = self.db.execute('SELECT id, watched FROM folder WHERE path = ?',
                                  (path,)).fetchone()
            if row:
                if watched and not row['watched']:
                    self.db.execute('UPDATE folder SET watched = 1 WHERE id = ?',
                                    (row['id'],))
                    self.db.commit()
                return row['id']
            cur = self.db.execute(
                'INSERT INTO folder (path, parent_id, watched) VALUES (?, ?, ?)',
                (path, parent_id, 1 if watched else 0))
            self.db.commit()
            return cur.lastrowid

    def folder(self, path):
        rows = self.query('SELECT * FROM folder WHERE path = ?',
                          (os.path.abspath(path),))
        return rows[0] if rows else None

    def watched_roots(self):
        """The watched folders, outermost first, with nested ones dropped.

        A watch on ``~/Pictures`` already covers ``~/Pictures/2013``, and
        rescanning the pair would stat the inner tree twice.
        """
        paths = sorted(r['path'] for r in
                       self.query('SELECT path FROM folder WHERE watched = 1'))
        roots = []
        for path in paths:
            if not any(path == r or path.startswith(r + os.sep) for r in roots):
                roots.append(path)
        return roots

    def folders(self, parent_id=False):
        """Folder rows. ``parent_id=False`` is every one; ``None`` the roots."""
        if parent_id is False:
            return self.query('SELECT * FROM folder ORDER BY path')
        if parent_id is None:
            return self.query(
                'SELECT * FROM folder WHERE parent_id IS NULL ORDER BY path')
        return self.query('SELECT * FROM folder WHERE parent_id = ? ORDER BY path',
                          (parent_id,))

    def move_rows(self, old_root, new_root):
        """Carry every row under *old_root* across to *new_root*. One transaction.

        This is the half of *Rename Folder* (p. 21) that the guide's own sentence
        — "changes the folder's name in PhotoStack **and Windows**" — makes
        unavoidable. The file moves, so the row has to move with it: a row left
        pointing at the old path is an orphan, and the next rescan would delete it
        and re-insert the photo as a stranger, losing the rating, the tags, the
        captions and every album it was in. Rewriting the paths in place keeps the
        photo ids, so the memberships are untouched.

        Both the folder's own row and every descendant folder's, because
        ``folder.path`` is absolute and a rename moves a whole subtree at once.
        Returns ``(folders, photos)`` — how many rows of each were carried.
        """
        old_root = os.path.abspath(old_root)
        new_root = os.path.abspath(new_root)
        if old_root == new_root:
            return (0, 0)
        old_prefix, new_prefix = old_root + os.sep, new_root + os.sep
        cut = len(old_prefix)
        like, esc = _like_prefix(old_prefix), '\\'
        with self._lock:
            # ``substr(path, cut)`` and not ``replace``: the old prefix can occur
            # again further down the path (``/photos/2013/photos/x.jpg``), and
            # ``replace`` would rewrite that occurrence too.
            folders = self.db.execute(
                'UPDATE folder SET path = ? || substr(path, ?) '
                'WHERE path LIKE ? ESCAPE ?',
                (new_prefix, cut + 1, like, esc)).rowcount
            photos = self.db.execute(
                'UPDATE photo SET path = ? || substr(path, ?) '
                'WHERE path LIKE ? ESCAPE ?',
                (new_prefix, cut + 1, like, esc)).rowcount
            folders += self.db.execute(
                'UPDATE folder SET path = ? WHERE path = ?',
                (new_root, old_root)).rowcount
            self.db.commit()
        return (folders, photos)

    def forget_folder(self, path):
        """Drop the folder's rows and its photos' rows. No file is touched.

        *Remove from the Library* (p. 21) with the box unticked: the Library
        stops knowing about the folder, and everything in it stays on the disk.
        Deleting the files is the caller's second, explicit step.
        """
        path = os.path.abspath(path)
        like, esc = _like_prefix(path + os.sep), '\\'
        with self._lock:
            photos = self.db.execute(
                'DELETE FROM photo WHERE path = ? OR path LIKE ? ESCAPE ?',
                (path, like, esc)).rowcount
            folders = self.db.execute(
                'DELETE FROM folder WHERE path = ? OR path LIKE ? ESCAPE ?',
                (path, like, esc)).rowcount
            self.db.commit()
        return (folders, photos)

    # -- photos ------------------------------------------------------------

    def photo(self, path):
        rows = self.query('SELECT * FROM photo WHERE path = ?',
                          (os.path.abspath(path),))
        return rows[0] if rows else None

    def photos(self, folder_id=None):
        if folder_id is None:
            return self.query('SELECT * FROM photo ORDER BY path')
        return self.query('SELECT * FROM photo WHERE folder_id = ? ORDER BY path',
                          (folder_id,))

    def photo_paths(self):
        return [r['path'] for r in self.query('SELECT path FROM photo ORDER BY path')]

    def count_photos(self):
        with self._lock:
            return self.db.execute('SELECT COUNT(*) FROM photo').fetchone()[0]

    def add_photo(self, path, folder_id=None, meta=None):
        """Insert or refresh one photo from the file on disk. Returns its id.

        Used by the import, which brings photos in one at a time with a
        progress bar in front of it; the scanner has :func:`scan_folder`, which
        does the same work a batch and a transaction at a time.
        """
        path = os.path.abspath(path)
        if folder_id is None:
            folder_id = self.ensure_folder(os.path.dirname(path), watched=False)
        meta = read_metadata(path) if meta is None else meta
        with self._lock:
            row = self.db.execute('SELECT id FROM photo WHERE path = ?',
                                  (path,)).fetchone()
            if row:
                self._write_scanned(row['id'], meta)
                self.db.execute('UPDATE photo SET folder_id = ? WHERE id = ?',
                                (folder_id, row['id']))
                self.db.commit()
                return row['id']
            cur = self.db.execute(
                _UPSERT_PHOTO_SQL,
                (path, folder_id, time.time())
                + tuple(meta.get(c) for c in _SCANNED_COLUMNS))
            self.db.commit()
            return cur.lastrowid

    def _write_scanned(self, photo_id, meta):
        """Refresh only the columns the scanner owns. Caller holds the lock."""
        self.db.execute(
            'UPDATE photo SET %s WHERE id = ?'
            % ', '.join('%s = ?' % c for c in _SCANNED_COLUMNS),
            tuple(meta.get(c) for c in _SCANNED_COLUMNS) + (photo_id,))

    def remove_photo(self, path):
        """Forget a photo. The file is not touched — deleting one is p. 49's box."""
        with self._lock:
            self.db.execute('DELETE FROM photo WHERE path = ?',
                            (os.path.abspath(path),))
            self.db.commit()

    # -- tags, and the hierarchy of them (p. 40) ---------------------------
    # ``tag.parent_id`` is a self-reference and nothing here caps how deep it
    # goes, because the guide does not: "nested to any depth". So the depth is
    # a property of the rows rather than of the schema, and the only thing the
    # writes below have to defend is the one shape a parent pointer can take
    # that is not a tree — a tag reparented under its own descendant, which
    # would leave a ring of tags with no root and ``tag_path`` walking it for
    # ever. :meth:`nest_tag` refuses that and nothing else.

    def ensure_tag(self, name, parent_id=None):
        with self._lock:
            row = self.db.execute(
                'SELECT id FROM tag WHERE name = ? AND parent_id IS ?',
                (name, parent_id)).fetchone()
            if row:
                return row['id']
            cur = self.db.execute('INSERT INTO tag (name, parent_id) VALUES (?, ?)',
                                  (name, parent_id))
            self.db.commit()
            return cur.lastrowid

    def ensure_tag_path(self, path, parent_id=None):
        """``'Places/Harbour/Boats'`` → the leaf's id, creating what is missing.

        One call for a whole branch, because that is how a nested tag arrives
        from anywhere that is not the Organize tab: a keyword written on a file
        (:func:`read_keywords`) and a drag that lands three levels down are both
        a path, and spelling them out level by level at every call site is how
        two of them come to disagree about which separator they use.
        """
        parts = _tag_parts(path)
        if not parts:
            # Not a silent ``None``. ``tag_photo(photo_id, None)`` writes a
            # ``photo_tag`` row with a NULL tag, which belongs to no tag, shows
            # up in no band and cannot be detached from the Organize tab
            # (JAN-852 refused it first, on the Metadata tab's Tags box).
            raise ValueError('not a tag: %r' % (path,))
        for part in parts:
            parent_id = self.ensure_tag(part, parent_id)
        return parent_id

    def tag(self, tag):
        """One tag's row, from an id or a ``'Places/Harbour'`` path."""
        if isinstance(tag, int):
            rows = self.query('SELECT * FROM tag WHERE id = ?', (tag,))
            return rows[0] if rows else None
        parent_id, row = None, None
        for part in _tag_parts(tag):
            rows = self.query('SELECT * FROM tag WHERE name = ? AND parent_id IS ?',
                              (part, parent_id))
            if not rows:
                return None
            row = rows[0]
            parent_id = row['id']
        return row

    def tag_id(self, tag):
        """A tag id from an id or a path. Raises rather than inventing one."""
        if isinstance(tag, int):
            return tag
        row = self.tag(tag)
        if row is None:
            raise KeyError('no such tag: %s' % (tag,))
        return row['id']

    def tags(self, parent_id=False):
        """Every tag, or the children of one. ``parent_id=None`` is the top level.

        ``False`` and not ``None`` for "all of them", for the same reason
        :meth:`folders` uses it: ``None`` is a real answer here — it is the
        top-level label the guide drags a tag onto to promote it — so it cannot
        also be the word for "never mind the parent".
        """
        if parent_id is False:
            return self.query('SELECT * FROM tag ORDER BY name')
        return self.query('SELECT * FROM tag WHERE parent_id IS ? ORDER BY name',
                          (parent_id,))

    def tag_path(self, tag):
        """``'Places/Harbour/Boats'`` — the tag and every parent above it."""
        row = self.tag(tag) if not isinstance(tag, int) else None
        tag_id = row['id'] if row is not None else self.tag_id(tag)
        parts, seen = [], set()
        while tag_id is not None and tag_id not in seen:
            seen.add(tag_id)
            rows = self.query('SELECT name, parent_id FROM tag WHERE id = ?', (tag_id,))
            if not rows:
                break
            parts.append(rows[0]['name'])
            tag_id = rows[0]['parent_id']
        return TAG_SEPARATOR.join(reversed(parts))

    def tag_depth(self, tag):
        """How many levels down this tag sits. A top-level tag is 1."""
        return len(_tag_parts(self.tag_path(tag)))

    def tag_paths(self):
        """``{id: 'Places/Harbour'}`` for every tag, out of **one** query.

        :meth:`tag_path` walks the parents a row at a time, which is right for
        one tag and wrong for a Library: the grid needs a path per tag per
        photo on every refresh, and that is thousands of statements through the
        same lock the grid is reading rows under. The whole table is small —
        a tag per subject, not per photo — so it is cheaper to read all of it
        once and resolve the paths in memory.
        """
        rows = {r['id']: (r['name'], r['parent_id'])
                for r in self.query('SELECT id, name, parent_id FROM tag')}
        paths = {}

        def resolve(tag_id):
            if tag_id in paths:
                return paths[tag_id]
            name, parent_id = rows[tag_id]
            # A ring would recurse for ever, and `nest_tag` is what stops one
            # being written. Guarded anyway, because a catalogue on disk can
            # have been written by a build where it was not.
            paths[tag_id] = name
            if parent_id is not None and parent_id in rows:
                paths[tag_id] = TAG_SEPARATOR.join((resolve(parent_id), name))
            return paths[tag_id]

        for tag_id in rows:
            resolve(tag_id)
        return paths

    def tag_descendants(self, tag):
        """Every tag beneath this one, at any depth, ids only."""
        out, stack = [], [self.tag_id(tag)]
        while stack:
            for row in self.tags(stack.pop()):
                out.append(row['id'])
                stack.append(row['id'])
        return sorted(out)

    def rename_tag(self, tag, name):
        """*Rename* from the Organize tab. The branch beneath it comes along.

        Nothing moves, because a child points at its parent's *id* and not at
        its name — which is the whole reason the hierarchy is a parent pointer
        and not a path string in a column.
        """
        tag_id = self.tag_id(tag)
        name = (name or '').strip()
        if not name:
            raise ValueError('a tag needs a name')
        with self._lock:
            self.db.execute('UPDATE tag SET name = ? WHERE id = ?', (name, tag_id))
            self.db.commit()
        return tag_id

    def nest_tag(self, tag, parent):
        """Drag one tag onto another (p. 42). ``parent=None`` is the top level.

        The one refusal is a cycle: a tag dragged onto its own descendant would
        leave that branch pointing in a ring, with no root to reach it from and
        nothing to draw it under. The guide's gesture cannot express it — you
        cannot drop a tag on a child it is carrying — but the method can be
        called, so it says no here rather than writing a catalogue that cannot
        be read back.
        """
        tag_id = self.tag_id(tag)
        parent_id = None if parent is None else self.tag_id(parent)
        if parent_id == tag_id or (parent_id is not None
                                   and parent_id in self.tag_descendants(tag_id)):
            raise ValueError('a tag cannot be nested under itself')
        with self._lock:
            self.db.execute('UPDATE tag SET parent_id = ? WHERE id = ?',
                            (parent_id, tag_id))
            self.db.commit()
        return tag_id

    def promote_tag(self, tag, to=None):
        """Drag a tag back up (p. 42) — to a grandparent, or to the top level.

        The guide gives promotion two targets and they are the same write, so
        this is :meth:`nest_tag` with a default: ``to=None`` is the top-level
        *Tags* label, and any ancestor is a plain reparent. What it adds is the
        refusal that belongs to *promotion* rather than to nesting — promoting
        to something that is not above the tag is a demotion wearing the wrong
        name, and silently doing it is how a branch ends up somewhere nobody
        dragged it.
        """
        tag_id = self.tag_id(tag)
        if to is not None:
            target = self.tag_id(to)
            if target not in _ancestor_ids(self, tag_id):
                raise ValueError('promotion goes to an ancestor, and %r is not one'
                                 % (self.tag_path(target),))
            return self.nest_tag(tag_id, target)
        return self.nest_tag(tag_id, None)

    def delete_tag(self, tag):
        """Forget a tag and the branch under it. No photo is touched.

        ``photo_tag`` cascades, so the photos lose the tag and keep everything
        else — which is the difference between detaching a tag and deleting a
        photo, and the guide is emphatic about it in both directions.
        """
        tag_id = self.tag_id(tag)
        doomed = [tag_id] + self.tag_descendants(tag_id)
        # Deepest first. ``tag.parent_id`` is a foreign key onto ``tag.id``, so
        # deleting a parent while a child still points at it is an
        # ``IntegrityError`` — and the natural order to collect a branch in is
        # exactly the wrong order to delete it in. Sorted by depth rather than
        # recursed, so one statement list does the whole branch.
        order = sorted(doomed, key=self.tag_depth, reverse=True)
        with self._lock:
            self.db.executemany('DELETE FROM tag WHERE id = ?',
                                [(i,) for i in order])
            self.db.commit()
        return doomed

    def tag_photo(self, photo_id, tag_id):
        with self._lock:
            self.db.execute(
                'INSERT OR IGNORE INTO photo_tag (photo_id, tag_id) VALUES (?, ?)',
                (photo_id, tag_id))
            self.db.commit()

    def untag_photo(self, photo, tag):
        """Detach a tag — a photo dragged off a tag, or a tag off a photo.

        "Either way round" is one row going in ``photo_tag`` and one row coming
        out of it, which is why the two gestures are one method: the direction
        of the drag is the view's business and not the catalogue's.
        """
        with self._lock:
            cur = self.db.execute(
                'DELETE FROM photo_tag WHERE photo_id = ? AND tag_id = ?',
                (self.photo_id(photo), self.tag_id(tag)))
            self.db.commit()
            return cur.rowcount

    def tags_of(self, photo_id):
        return [r['name'] for r in self.query(
            'SELECT tag.name FROM tag JOIN photo_tag ON photo_tag.tag_id = tag.id '
            'WHERE photo_tag.photo_id = ? ORDER BY tag.name', (photo_id,))]

    def set_tags(self, photo, names):
        """Replace a photo's tags with *names*, which may be slash-paths.

        The Metadata tab's *Tags* box is a list the user edits whole, so this
        replaces rather than adds — p. 40's drag-one-on, drag-one-off gestures
        are that box's own and go through :meth:`tag_photo`. Tags no longer on
        any photo are *left standing*: a tag is a thing the user made, and a
        hierarchy that deleted its own branches as the last photo left them
        would be unbuildable.
        """
        photo_id = self.photo_id(photo)
        wanted = {self.ensure_tag_path(n) for n in names if str(n).strip()}
        with self._lock:
            self.db.execute('DELETE FROM photo_tag WHERE photo_id = ?', (photo_id,))
            for tag_id in sorted(wanted):
                self.db.execute(
                    'INSERT OR IGNORE INTO photo_tag (photo_id, tag_id) VALUES (?, ?)',
                    (photo_id, tag_id))
            self.db.commit()
        return self.tag_paths_of(photo_id)

    def tag_paths_of(self, photo):
        """This photo's tags as full paths, so a nested one says where it sits."""
        return sorted(self.tag_path(r['tag_id']) for r in self.query(
            'SELECT tag_id FROM photo_tag WHERE photo_id = ?',
            (self.photo_id(photo),)))

    def photos_tagged(self, tag, descendants=True):
        """Photo ids carrying this tag — and, by default, anything under it.

        A parent tag answers for its branch, which is the point of nesting: a
        photo tagged *Places/Harbour* is a photo in *Places*. This is the one
        question the band (p. 35) and the filter (p. 64) both ask, which is why
        it is a method and not either of their business.
        """
        ids = [self.tag_id(tag)]
        if descendants:
            ids += self.tag_descendants(ids[0])
        marks = ', '.join('?' * len(ids))
        return [r['photo_id'] for r in self.query(
            'SELECT DISTINCT photo_id FROM photo_tag WHERE tag_id IN (%s) '
            'ORDER BY photo_id' % marks, ids)]

    # -- the preset action tags, p. 42 --------------------------------------

    def ensure_action_tags(self):
        """The four the guide ships with: Reviewed, To Fix, To Print, To Share.

        Top-level and ordinary — the guide presents them as tags you are given
        rather than a fifth kind of thing, so they are rows in ``tag`` like any
        other and can be renamed, nested and deleted. What makes them presets is
        that they are there before you make one.
        """
        return [self.ensure_tag(name) for name in ACTION_TAGS]

    # -- Rating photos, p. 43 ------------------------------------------------

    def set_rating(self, photos, stars):
        """Nought to five stars over one photo or many. Returns how many moved.

        One method for both of the guide's gestures — photos dragged onto a star
        and a star dragged onto photos — and for the number keys, because all
        three say the same thing to the catalogue. Out of range raises: a rating
        quietly clamped to five is a rating the user did not set, and the keys
        above 5 are how that would happen daily.
        """
        stars = int(stars)
        if not 0 <= stars <= RATING_MAX:
            raise ValueError('a rating is 0 to %d stars, not %r' % (RATING_MAX, stars))
        ids = [self.photo_id(p) for p in _as_list(photos)]
        with self._lock:
            self.db.executemany('UPDATE photo SET rating = ? WHERE id = ?',
                                [(stars, i) for i in ids])
            self.db.commit()
        return len(ids)

    def rating_of(self, photo):
        rows = self.query('SELECT rating FROM photo WHERE id = ?',
                          (self.photo_id(photo),))
        return int(rows[0]['rating']) if rows else 0

    def photos_rated(self, stars):
        """Photo ids at *exactly* this rating — 0 being the Not rated bucket."""
        return [r['id'] for r in self.query(
            'SELECT id FROM photo WHERE rating = ? ORDER BY id', (int(stars),))]

    # -- the Quick tags, p. 43 -----------------------------------------------

    def set_quick_tag(self, photos, which, on=True):
        """Flagged / Not flagged and Rejected / Not rejected, as two bits.

        **Rejected deletes nothing.** It is a mark, and the guide is explicit
        that it is there so a reject can be found later and dealt with — or
        unmarked — rather than being an irreversible act dressed as a tag. So
        this writes one bit of ``photo.quick`` and touches no file, no
        ``photo`` row beyond that column, and nothing in ``photo_tag``.

        Two bits and not two columns because the pair is a set a photo can hold
        any combination of: a photo can be flagged *and* rejected, which is how
        "I marked this to come back to, and having come back to it I am
        rejecting it" is said.
        """
        bit = QUICK_BITS.get(which)
        if bit is None:
            raise ValueError('no such quick tag: %r' % (which,))
        ids = [self.photo_id(p) for p in _as_list(photos)]
        sql = ('UPDATE photo SET quick = quick | ? WHERE id = ?' if on else
               'UPDATE photo SET quick = quick & ~? WHERE id = ?')
        with self._lock:
            self.db.executemany(sql, [(bit, i) for i in ids])
            self.db.commit()
        return len(ids)

    def quick_tags_of(self, photo):
        rows = self.query('SELECT quick FROM photo WHERE id = ?',
                          (self.photo_id(photo),))
        return quick_tags_for({'quick': rows[0]['quick'] if rows else 0})

    # -- Stacking photos, p. 38 ----------------------------------------------
    # A stack is ``photo.stack_id`` shared by its members and ``photo.stack_top``
    # set on exactly one of them. No ``stack`` table: a stack has no name, no
    # date and nothing else of its own that the member rows do not already
    # carry, so a table for it would hold one column and a join.

    def create_stack(self, photos, top=None):
        """Collapse several photos into one. Returns the new stack's id.

        *top* is the face of the stack; the first photo given is the default,
        which is what the guide's "stack the selection" does. Fewer than two is
        refused — a stack of one is a photo, and letting one exist would put a
        stack badge on a thumbnail that expands to itself.
        """
        ids = [self.photo_id(p) for p in _as_list(photos)]
        seen = list(dict.fromkeys(ids))
        if len(seen) < 2:
            raise ValueError('a stack is two photos or more')
        face = self.photo_id(top) if top is not None else seen[0]
        if face not in seen:
            raise ValueError('the stack top has to be in the stack')
        with self._lock:
            row = self.db.execute('SELECT MAX(stack_id) AS n FROM photo').fetchone()
            stack_id = int(row['n'] or 0) + 1
            self.db.executemany(
                'UPDATE photo SET stack_id = ?, stack_top = ? WHERE id = ?',
                [(stack_id, 1 if i == face else 0, i) for i in seen])
            self.db.commit()
        return stack_id

    def stack_of(self, photo):
        """The stack this photo is in, or ``None``."""
        rows = self.query('SELECT stack_id FROM photo WHERE id = ?',
                          (self.photo_id(photo),))
        return rows[0]['stack_id'] if rows else None

    def stack_members(self, stack_id):
        """Every photo in the stack, the top first and the rest by path."""
        return self.query(
            'SELECT * FROM photo WHERE stack_id = ? ORDER BY stack_top DESC, path',
            (stack_id,))

    def stack_top(self, stack_id):
        rows = self.query(
            'SELECT * FROM photo WHERE stack_id = ? AND stack_top = 1', (stack_id,))
        return rows[0] if rows else None

    def set_stack_top(self, photo):
        """*Set Stack Top* — which thumbnail the collapsed stack shows.

        Exactly one member carries the flag, so this clears the stack's other
        members in the same transaction as it sets this one. A stack showing two
        faces is a grid that draws the photo twice.
        """
        photo_id = self.photo_id(photo)
        stack_id = self.stack_of(photo_id)
        if stack_id is None:
            raise ValueError('that photo is not in a stack')
        with self._lock:
            self.db.execute('UPDATE photo SET stack_top = 0 WHERE stack_id = ?',
                            (stack_id,))
            self.db.execute('UPDATE photo SET stack_top = 1 WHERE id = ?', (photo_id,))
            self.db.commit()
        return stack_id

    def add_to_stack(self, stack_id, photos):
        """Photos dragged onto a stack. They join it; the top does not change."""
        ids = [self.photo_id(p) for p in _as_list(photos)]
        if self.stack_top(stack_id) is None:
            raise ValueError('no such stack: %r' % (stack_id,))
        with self._lock:
            self.db.executemany(
                'UPDATE photo SET stack_id = ?, stack_top = 0 WHERE id = ?',
                [(stack_id, i) for i in ids])
            self.db.commit()
        return len(ids)

    def remove_from_stack(self, photo):
        """*Remove from Stack* — one photo leaves, the rest stay stacked.

        Two consequences follow and both are here rather than at the call site.
        A stack left with one member is dissolved, for the reason
        :meth:`create_stack` refuses to make one. And a stack that has just lost
        its *top* is given a new one, because the alternative is a stack the
        grid cannot draw: the collapsed cell reads the top and there would not
        be one.
        """
        photo_id = self.photo_id(photo)
        stack_id = self.stack_of(photo_id)
        if stack_id is None:
            return None
        with self._lock:
            self.db.execute(
                'UPDATE photo SET stack_id = NULL, stack_top = 0 WHERE id = ?',
                (photo_id,))
            self.db.commit()
        rest = self.stack_members(stack_id)
        if len(rest) < 2:
            self.unstack(stack_id)
            return None
        if self.stack_top(stack_id) is None:
            self.set_stack_top(rest[0]['id'])
        return stack_id

    def unstack(self, stack_id):
        """*Unstack* — the stack goes, every photo in it stays."""
        with self._lock:
            cur = self.db.execute(
                'UPDATE photo SET stack_id = NULL, stack_top = 0 WHERE stack_id = ?',
                (stack_id,))
            self.db.commit()
            return cur.rowcount

    # -- Music Genre, which p. 35 groups on -----------------------------------

    def set_genre(self, photos, genre):
        """The ninth grouping key's column. See the design note's part 1.

        There is no reader behind this: the Library admits no audio file, so
        nothing sets a genre by itself. The setter is here because the band is,
        and a grouping key whose column can never hold anything is a band that
        can never be tested.
        """
        ids = [self.photo_id(p) for p in _as_list(photos)]
        with self._lock:
            self.db.executemany('UPDATE photo SET genre = ? WHERE id = ?',
                                [(genre or None, i) for i in ids])
            self.db.commit()
        return len(ids)

    # -- the edit history, which outlives the session (p. 6) ---------------

    def photo_id(self, photo):
        """A photo id from an id or a path, so callers may hand over either.

        Raises rather than inventing a row: an edit recorded against a photo the
        Library has never heard of is an edit nobody will ever find again.
        """
        if isinstance(photo, int):
            return photo
        row = self.photo(photo)
        if row is None:
            raise KeyError('not in the Library: %s' % (photo,))
        return row['id']

    def record_edit(self, photo, kind, params=None, result=None, at=None):
        """Write one line of the History. Returns its id.

        *kind* is what was done ('brightness', 'rotate', 'rating'); *params* is
        what it was asked for; *result* is the file it produced, if it produced
        one. The three go into ``edit.params`` as one JSON object so the table
        stays the four columns the design note gives it — photo, timestamp, kind,
        params — rather than growing a column per caller.

        *at* exists so a caller can record when the edit actually happened; it
        defaults to now. It is what makes "an edit made yesterday" something a
        test can state rather than wait a day for.
        """
        photo_id = self.photo_id(photo)
        payload = json.dumps({'params': dict(params or {}), 'result': result},
                             sort_keys=True)
        with self._lock:
            cur = self.db.execute(
                'INSERT INTO edit (photo_id, at, kind, params) VALUES (?, ?, ?, ?)',
                (photo_id, float(time.time() if at is None else at), kind, payload))
            self.db.commit()
            return cur.lastrowid

    def edits_of(self, photo, newest_first=True):
        """This photo's History: every edit ever recorded against it.

        Not the editor's History dock, which is per-session undo over the open
        document and goes when the document closes. These rows are in the
        catalogue, so they are still here next week — which is the whole of the
        guide's "beyond your current editing session".
        """
        rows = self.query(
            'SELECT id, at, kind, params FROM edit WHERE photo_id = ? '
            'ORDER BY at %s, id %s' % (('DESC', 'DESC') if newest_first
                                       else ('ASC', 'ASC')),
            (self.photo_id(photo),))
        for row in rows:
            payload = json.loads(row.pop('params') or '{}')
            row['params'] = payload.get('params') or {}
            row['result'] = payload.get('result')
        return rows

    # -- archive runs: what the incremental half remembers (p. 6) ----------

    def last_archive(self, dest, complete_only=True):
        """The most recent archive run to *dest*, or ``None``.

        ``complete_only`` is the honest default. A run that was interrupted, or
        that could not copy something, has not seen the whole collection, so
        taking its timestamp as the watermark would hand the photos it never
        reached to no run at all — they would be older than the watermark for
        ever after, and the backup would be quietly short.
        """
        rows = self.query(
            'SELECT * FROM archive_run WHERE dest = ? %s ORDER BY at DESC LIMIT 1'
            % ('AND complete = 1' if complete_only else ''),
            (os.path.abspath(dest),))
        return rows[0] if rows else None

    def record_archive_run(self, dest, at, copied, size, complete):
        with self._lock:
            cur = self.db.execute(
                'INSERT INTO archive_run (dest, at, copied, bytes, complete) '
                'VALUES (?, ?, ?, ?, ?)',
                (os.path.abspath(dest), float(at), int(copied), int(size),
                 1 if complete else 0))
            self.db.commit()
            return cur.lastrowid

    def archive_runs(self, dest=None):
        if dest is None:
            return self.query('SELECT * FROM archive_run ORDER BY at, id')
        return self.query('SELECT * FROM archive_run WHERE dest = ? ORDER BY at, id',
                          (os.path.abspath(dest),))

    # -- albums (p. 25), the Quick album (p. 28), smart albums (p. 29) ------
    #
    # Three kinds behind one noun, and the ``album.kind`` column is what keeps
    # them honest:
    #
    # * ``'album'`` — a named list. ``album_photo`` holds the membership, a photo
    #   may be in as many as it likes, and nothing is copied: the rows are photo
    #   *ids*.
    # * ``'quick'`` — the one fixed album (p. 28). Exactly one row ever, and it
    #   refuses to be renamed or deleted, because the guide says it cannot be.
    # * ``'smart'`` — a saved search (p. 29). ``album.query`` holds the
    #   conditions as JSON and ``album_photo`` holds **nothing**: membership is
    #   evaluated on every read, which is the whole of "a photo imported later
    #   and matching joins the album by itself".

    #: The Quick album's name. One album, fixed, and the name is not the user's
    #: to change — :meth:`rename_album` refuses it.
    QUICK_ALBUM = 'Quick Album'

    def ensure_album(self, name, kind='album'):
        with self._lock:
            row = self.db.execute('SELECT id FROM album WHERE name = ? AND kind = ?',
                                  (name, kind)).fetchone()
            if row:
                return row['id']
            cur = self.db.execute('INSERT INTO album (name, kind) VALUES (?, ?)',
                                  (name, kind))
            self.db.commit()
            return cur.lastrowid

    def quick_album(self):
        """The Quick album's id, created on first use. There is only ever one."""
        return self.ensure_album(self.QUICK_ALBUM, kind='quick')

    def albums(self, kind=None):
        if kind is None:
            return self.query('SELECT * FROM album ORDER BY kind, name')
        return self.query('SELECT * FROM album WHERE kind = ? ORDER BY name', (kind,))

    def album(self, album):
        """One album row from an id or a name, or ``None``."""
        if isinstance(album, int):
            rows = self.query('SELECT * FROM album WHERE id = ?', (album,))
        else:
            rows = self.query('SELECT * FROM album WHERE name = ? ORDER BY id',
                              (album,))
        return rows[0] if rows else None

    def album_id(self, album):
        """An album id from an id, a name or a row. Raises rather than inventing."""
        if isinstance(album, dict):
            return album['id']
        row = self.album(album)
        if row is None:
            raise KeyError('no such album: %r' % (album,))
        return row['id']

    def create_album(self, name, photos=(), kind='album', conditions=None,
                     match='all'):
        """A new album, optionally with the selection already in it (p. 25).

        *Create empty* and *create from the selection* are one call with an empty
        or a full *photos*, because they differ in nothing else. A smart album
        takes *conditions* instead and never takes *photos*: its membership is
        not a thing anybody puts rows into.
        """
        name = (name or '').strip()
        if not name:
            raise ValueError('an album needs a name')
        if kind == 'quick':
            raise ValueError('there is only one Quick album: use quick_album()')
        if kind not in ('album', 'smart'):
            raise ValueError('no such kind of album: %r' % (kind,))
        if kind == 'smart':
            if photos:
                raise ValueError('a smart album is a query, not a list of photos')
            query = json.dumps(smart_search(conditions or (), match), sort_keys=True)
        elif conditions:
            raise ValueError('only a smart album has conditions')
        else:
            query = None
        with self._lock:
            cur = self.db.execute(
                'INSERT INTO album (name, kind, query) VALUES (?, ?, ?)',
                (name, kind, query))
            album_id = cur.lastrowid
            self.db.commit()
        for photo in photos:
            self.add_to_album(album_id, self.photo_id(photo))
        return album_id

    def rename_album(self, album, name):
        """Rename an album. The Quick album refuses (p. 28)."""
        row = self.album(album if isinstance(album, (int, str)) else album['id'])
        if row is None:
            raise KeyError('no such album: %r' % (album,))
        if row['kind'] == 'quick':
            raise ValueError('the Quick album cannot be renamed')
        name = (name or '').strip()
        if not name:
            raise ValueError('an album needs a name')
        with self._lock:
            self.db.execute('UPDATE album SET name = ? WHERE id = ?',
                            (name, row['id']))
            self.db.commit()
        return row['id']

    def delete_album(self, album):
        """Delete an album. The photos stay; the Quick album refuses (p. 28).

        ``album_photo`` is cleared by ``ON DELETE CASCADE``, and that is the only
        thing that goes: the rows it held were photo *ids*, so no photo is so
        much as read, let alone deleted.
        """
        row = self.album(album if isinstance(album, (int, str)) else album['id'])
        if row is None:
            raise KeyError('no such album: %r' % (album,))
        if row['kind'] == 'quick':
            raise ValueError('the Quick album cannot be deleted')
        with self._lock:
            self.db.execute('DELETE FROM album WHERE id = ?', (row['id'],))
            self.db.commit()
        return row['id']

    def add_to_album(self, album_id, photo_id):
        row = self.album(album_id)
        if row is not None and row['kind'] == 'smart':
            raise ValueError('a smart album is a query: nothing is put into it')
        with self._lock:
            self.db.execute(
                'INSERT OR IGNORE INTO album_photo (album_id, photo_id) VALUES (?, ?)',
                (album_id, photo_id))
            self.db.commit()

    def remove_from_album(self, album, photo):
        """*Delete from Album* (p. 25) — which deletes nothing but the membership.

        The guide is explicit that this is not deleting the photo, and the
        distinction is the whole reason the box exists: one row out of
        ``album_photo``, and the ``photo`` row and the file on the disk are not
        touched.
        """
        album_id = self.album_id(album)
        photo_id = self.photo_id(photo)
        with self._lock:
            gone = self.db.execute(
                'DELETE FROM album_photo WHERE album_id = ? AND photo_id = ?',
                (album_id, photo_id)).rowcount
            self.db.commit()
        return bool(gone)

    def album_photo_ids(self, album):
        """The photo ids in this album — evaluated, if it is a smart one."""
        row = self.album(album if isinstance(album, (int, str)) else album['id'])
        if row is None:
            raise KeyError('no such album: %r' % (album,))
        if row['kind'] == 'smart':
            # The whole saved search and not just its conditions: `match` is half
            # of what the album means, and a caller that forgets it silently
            # turns every OR album into an AND one.
            where, params = smart_where(self.smart_query(row['id']))
            return [r['id'] for r in self.query(
                'SELECT p.id FROM photo p WHERE %s ORDER BY p.path' % where, params)]
        return [r['photo_id'] for r in self.query(
            'SELECT ap.photo_id FROM album_photo ap JOIN photo p ON p.id = ap.photo_id '
            'WHERE ap.album_id = ? ORDER BY p.path', (row['id'],))]

    def album_photos(self, album):
        """The photo rows in this album, in path order."""
        ids = self.album_photo_ids(album)
        if not ids:
            return []
        return self.query(
            'SELECT * FROM photo WHERE id IN (%s) ORDER BY path'
            % ', '.join('?' * len(ids)), ids)

    def albums_of(self, photo):
        """Which albums this photo is in, smart ones included.

        The smart ones are asked rather than looked up, for the same reason the
        membership is not stored: the answer is only true as of now.
        """
        photo_id = self.photo_id(photo)
        out = [r['name'] for r in self.query(
            'SELECT a.name FROM album a JOIN album_photo ap ON ap.album_id = a.id '
            'WHERE ap.photo_id = ? ORDER BY a.name', (photo_id,))]
        for row in self.albums('smart'):
            if photo_id in self.album_photo_ids(row['id']):
                out.append(row['name'])
        return sorted(out)

    # -- smart albums: the conditions, editable one at a time (p. 29) -------

    def smart_query(self, album):
        """The saved search behind a smart album, as ``{'match', 'conditions'}``."""
        row = self.album(album if isinstance(album, (int, str)) else album['id'])
        if row is None:
            raise KeyError('no such album: %r' % (album,))
        if row['kind'] != 'smart':
            raise ValueError('%r is not a smart album' % (row['name'],))
        return (smart_search(**json.loads(row['query']))
                if row['query'] else smart_search((), 'all'))

    def smart_conditions(self, album):
        return self.smart_query(album)['conditions']

    def set_smart_query(self, album, conditions=None, match=None):
        """Rewrite a smart album's search. Returns the stored query.

        *conditions* or *match* alone, so "AND or OR" is one call that does not
        have to restate the conditions — which is what the guide's Match combo is.
        """
        current = self.smart_query(album)
        album_id = self.album_id(album)
        query = smart_search(
            current['conditions'] if conditions is None else conditions,
            current['match'] if match is None else match)
        with self._lock:
            self.db.execute('UPDATE album SET query = ? WHERE id = ?',
                            (json.dumps(query, sort_keys=True), album_id))
            self.db.commit()
        return query

    def set_condition(self, album, index, condition):
        """Replace one condition. "Editable afterwards, condition by condition."

        A smart album with four conditions is edited by changing the third, and a
        caller that has to hand back all four to do it will sooner or later hand
        back three.
        """
        conditions = list(self.smart_conditions(album))
        conditions[index] = condition                 # IndexError, rather than append
        return self.set_smart_query(album, conditions)

    def add_condition(self, album, condition):
        return self.set_smart_query(
            album, list(self.smart_conditions(album)) + [condition])

    def remove_condition(self, album, index):
        conditions = list(self.smart_conditions(album))
        del conditions[index]
        return self.set_smart_query(album, conditions)

    # -- what chapter 5's filters are offered over -------------------------

    def dates_present(self, descending=True):
        """The days the Library actually has photos on — p. 63's own category.

        ``[{'date', 'label', 'count'}, …]``, newest first, with a final row for
        *No date* when there are photos without one. ``date`` is a
        :func:`local_day` key and ``label`` the ``dd/mm/yyyy`` the band bars use.

        **"Expands to the dates actually present"** is the whole of this method,
        and it is why the days come off the catalogue rather than out of a
        calendar widget: a tree of every day since the oldest photo is a date
        picker, and a date picker cannot tell you that you shot nothing in
        February. One ``GROUP BY`` and not a walk of the rows, because the
        category is rebuilt on every refresh and a Library is twenty thousand
        photos.

        The day is cut by ``localday``, which is :func:`local_day` registered on
        the connection, so this list and the grid's Date Taken bands (p. 35)
        cannot disagree about which day a photo taken at half past eleven at
        night is on.

        The *No date* row goes **last whichever way the rest is pointing**,
        which is the rule :func:`band_order` already states for every empty
        bucket: the absence of a date is not the oldest date.
        """
        rows = self.query(
            'SELECT localday(taken_at) AS date, COUNT(*) AS count '
            'FROM photo GROUP BY date ORDER BY (date IS NULL) ASC, date %s'
            % ('DESC' if descending else 'ASC'))
        return [{'date': r['date'], 'label': day_label(r['date']),
                 'count': r['count']} for r in rows]

    def search(self, text):
        """*Smart search* (p. 5): photo ids whose name, caption or tags match.

        "Key words helping you drill down" — and it is a different thing from
        chapter 5's five filters, which narrow by a node you clicked. This is
        typing, and over the catalogue it is **one query**: three ``OR`` ed
        conditions on the ``photo`` row rather than three passes to be
        intersected in Python, because the whole claim the catalogue exists to
        make is that a question about twenty thousand photos is a ``WHERE``
        clause.

        Two decisions the guide does not make:

        * **Several words are ANDed**, each matching any of the three fields. A
          box where typing a second word *widens* the answer is a box nobody
          uses twice, and "harbour sunset" plainly means both.
        * **The match is Unicode-case-insensitive**, through the ``casefold``
          registered on the connection. SQL ``LIKE`` folds ASCII only, so
          ``café`` would not have found ``Café`` — which is a word Jan's
          captions have in them.

        Blank text matches the whole Library, because an empty search box is not
        a search.
        """
        words = [w for w in str(text or '').split() if w]
        if not words:
            return [r['id'] for r in self.query(
                'SELECT id FROM photo ORDER BY path')]
        parts, params = [], []
        for word in words:
            like = '%%%s%%' % re.sub(r'([\\%_])', r'\\\1', word.casefold())
            parts.append(
                "(casefold(basename(p.path)) LIKE ? ESCAPE '\\' "
                " OR casefold(IFNULL(p.caption, '')) LIKE ? ESCAPE '\\' "
                " OR EXISTS(SELECT 1 FROM photo_tag pt JOIN tag t ON t.id = pt.tag_id"
                "           WHERE pt.photo_id = p.id"
                "             AND casefold(t.name) LIKE ? ESCAPE '\\'))")
            params += [like, like, like]
        return [r['id'] for r in self.query(
            'SELECT p.id FROM photo p WHERE %s ORDER BY p.path'
            % ' AND '.join(parts), params)]

    # -- map boundaries (p. 57) -------------------------------------------

    def create_boundary(self, name, points):
        """Store a named polygon. Returns its id.

        *points* are the vertices in the order they were clicked, closing repeat
        and all: :func:`close_polygon` is what turns a drawing into a ring, and
        it is called here rather than by the caller so a boundary written by the
        Map view and one written by a test go through the same door.
        """
        name = str(name).strip()
        if not name:
            raise ValueError('a boundary needs a name')
        ring = close_polygon(points)
        with self._lock:
            if self.db.execute('SELECT 1 FROM boundary WHERE name = ?',
                               (name,)).fetchone():
                raise ValueError('there is already a boundary called %r' % name)
            cur = self.db.execute(
                'INSERT INTO boundary (name, polygon) VALUES (?, ?)',
                (name, json.dumps(ring)))
            self.db.commit()
            return cur.lastrowid

    def boundary(self, boundary):
        """One boundary row by id or by name, or ``None``."""
        column = 'id' if isinstance(boundary, int) and not isinstance(boundary, bool) else 'name'
        rows = self.query('SELECT * FROM boundary WHERE %s = ?' % column, (boundary,))
        return rows[0] if rows else None

    def boundaries(self):
        """Every boundary, in name order — the Map view's own list."""
        return self.query('SELECT * FROM boundary ORDER BY name')

    def boundary_id(self, boundary):
        row = self.boundary(boundary)
        if row is None:
            raise KeyError('no such map boundary: %r' % (boundary,))
        return row['id']

    def boundary_ring(self, boundary):
        """The vertex ring, as a list of ``[lat, lon]``."""
        row = self.boundary(boundary)
        if row is None:
            raise KeyError('no such map boundary: %r' % (boundary,))
        return json.loads(row['polygon'])

    def set_boundary_ring(self, boundary, points):
        """Redraw one. Every album conditioned on it answers differently at once."""
        ring = close_polygon(points)
        with self._lock:
            self.db.execute('UPDATE boundary SET polygon = ? WHERE id = ?',
                            (json.dumps(ring), self.boundary_id(boundary)))
            self.db.commit()
        return ring

    def rename_boundary(self, boundary, name):
        name = str(name).strip()
        if not name:
            raise ValueError('a boundary needs a name')
        boundary_id = self.boundary_id(boundary)
        with self._lock:
            clash = self.db.execute(
                'SELECT 1 FROM boundary WHERE name = ? AND id <> ?',
                (name, boundary_id)).fetchone()
            if clash:
                raise ValueError('there is already a boundary called %r' % name)
            self.db.execute('UPDATE boundary SET name = ? WHERE id = ?',
                            (name, boundary_id))
            self.db.commit()
        return name

    def albums_using_boundary(self, boundary):
        """The smart albums whose search names this boundary, by name.

        A condition stores the boundary's ``id``; a hand-written one may store
        the name. Both are looked for, because both are things
        :func:`_boundary_condition` will happily run.
        """
        row = self.boundary(boundary)
        if row is None:
            raise KeyError('no such map boundary: %r' % (boundary,))
        wanted = (row['id'], row['name'])
        out = []
        for album in self.albums('smart'):
            for condition in self.smart_conditions(album['id']):
                if condition['field'] == 'boundary' and condition['value'] in wanted:
                    out.append(album['name'])
                    break
        return sorted(out)

    def delete_boundary(self, boundary, force=False):
        """Forget a boundary. **Refuses while a smart album is conditioned on it.**

        Deleting it out from under one would leave an album that returns nothing
        and says nothing, which is the failure the whole ``boundary`` slot was
        written to avoid. *force* is for a caller that has already told the user
        which albums it will empty.
        """
        row = self.boundary(boundary)
        if row is None:
            raise KeyError('no such map boundary: %r' % (boundary,))
        using = self.albums_using_boundary(row['id'])
        if using and not force:
            raise ValueError('%r is the boundary of %s'
                             % (row['name'], ', '.join(repr(n) for n in using)))
        with self._lock:
            self.db.execute('DELETE FROM boundary WHERE id = ?', (row['id'],))
            self.db.commit()
        return using

    # -- what the Library grid reads --------------------------------------

    #: Every scanned column, plus the five facts the overlay badges on p. 32
    #: report. They are computed in SQL rather than in five queries per
    #: thumbnail because the grid asks for them once per refresh and a library
    #: is twenty thousand photos: `EXISTS` stops at the first matching row and
    #: uses the indices the schema already declares.
    _LIBRARY_SQL = """
    SELECT p.*,
      EXISTS(SELECT 1 FROM photo_tag pt WHERE pt.photo_id = p.id)      AS tagged,
      EXISTS(SELECT 1 FROM album_photo ap JOIN album a ON a.id = ap.album_id
             WHERE ap.photo_id = p.id AND a.kind <> 'quick')           AS in_album,
      (p.lat IS NOT NULL AND p.lon IS NOT NULL)                        AS geotagged,
      EXISTS(SELECT 1 FROM edit e WHERE e.photo_id = p.id)             AS edited,
      EXISTS(SELECT 1 FROM album_photo ap JOIN album a ON a.id = ap.album_id
             WHERE ap.photo_id = p.id AND a.kind = 'quick')            AS in_quick,
      (SELECT f.path FROM folder f WHERE f.id = p.folder_id)           AS folder_path,
      (SELECT COUNT(*) FROM photo s WHERE p.stack_id IS NOT NULL
             AND s.stack_id = p.stack_id)                              AS stack_size
    FROM photo p ORDER BY p.path
    """

    def library_rows(self):
        """Every photo in the Library, as the grid wants it: one dict per photo.

        Dicts and not ``sqlite3.Row`` because the grid adds keys of its own —
        the tags, the tags as *paths*, and the albums the photo is in, all of
        which *Grouping photos* (p. 35) bands on — and a ``Row`` is read-only.

        Those three are **three queries for the whole Library**, not three per
        photo. The tags used to be one query per row, which is a thousand
        statements on a thousand photos and was affordable only while nothing
        else needed the same treatment; grouping by album and by tag needs the
        other two, and three N+1s on every refresh is the grid going quiet for a
        second every time a star is pressed. The paths come from
        :meth:`tag_paths`, which is the third query, for the same reason.
        """
        tags, tag_paths, albums = {}, {}, {}
        paths_by_tag = self.tag_paths()
        for r in self.query(
                'SELECT pt.photo_id, pt.tag_id, t.name FROM photo_tag pt '
                'JOIN tag t ON t.id = pt.tag_id ORDER BY t.name'):
            tags.setdefault(r['photo_id'], []).append(r['name'])
            tag_paths.setdefault(r['photo_id'], []).append(
                paths_by_tag.get(r['tag_id'], r['name']))
        for r in self.query(
                'SELECT ap.photo_id, a.name FROM album_photo ap '
                "JOIN album a ON a.id = ap.album_id WHERE a.kind <> 'quick' "
                'ORDER BY a.name'):
            albums.setdefault(r['photo_id'], []).append(r['name'])
        rows = []
        for r in self.query(self._LIBRARY_SQL):
            row = dict(r)
            row['tags'] = tags.get(row['id'], [])
            row['tag_paths'] = sorted(tag_paths.get(row['id'], []))
            row['albums'] = albums.get(row['id'], [])
            row['quick_tags'] = quick_tags_for(row)
            rows.append(row)
        return rows

    # -- the rescan, which is the source of truth --------------------------

    def rescan(self, should_stop=None, batch=SCAN_BATCH):
        """Walk every watched folder. Returns one merged :class:`ScanResult`.

        This is what runs on entering the organiser and on demand, and it is the
        half that answers "a file added while the app was closed" — a
        ``QFileSystemWatcher`` reports nothing that happened while there was no
        process to report it to.
        """
        total = ScanResult()
        for root in self.watched_roots():
            total += scan_folder(self, root, should_stop=should_stop, batch=batch)
            if total.interrupted:
                break
        return total


# --------------------------------------------------------------------------
# The scanner
# --------------------------------------------------------------------------

class ScanResult:
    """What one walk did, and whether it got to the end of it."""

    __slots__ = ('added', 'refreshed', 'removed', 'interrupted', 'tagged')

    def __init__(self, added=0, refreshed=0, removed=0, interrupted=False,
                 tagged=0):
        self.added = added
        self.refreshed = refreshed
        self.removed = removed
        self.interrupted = interrupted
        #: Tags adopted off the files themselves (p. 40). Counted and not folded
        #: into ``added`` because it answers a different question: a walk that
        #: added a hundred photos and adopted nothing found a hundred files with
        #: no keywords on them, which is a fact about the collection, not a
        #: failure of the walk.
        self.tagged = tagged

    @property
    def changed(self):
        return self.added + self.refreshed + self.removed

    def __iadd__(self, other):
        self.added += other.added
        self.refreshed += other.refreshed
        self.removed += other.removed
        self.tagged += other.tagged
        self.interrupted = self.interrupted or other.interrupted
        return self

    def __repr__(self):
        return ('ScanResult(added=%d, refreshed=%d, removed=%d, interrupted=%r, '
                'tagged=%d)' % (self.added, self.refreshed, self.removed,
                                self.interrupted, self.tagged))


def adopt_keywords(catalogue, path, photo=None):
    """Give a photo the tags its *file* already carries. Returns how many.

    The nesting in a keyword survives the trip: ``Places|Harbour`` written by
    Lightroom becomes the tag *Harbour* under the tag *Places*, at whatever
    depth the keyword goes, through :meth:`Catalogue.ensure_tag_path`. That is
    the forum's t699 answered from the other end — a hierarchy written into the
    files is a hierarchy that survives the catalogue being lost, and this is the
    half that reads it back.
    """
    keywords = read_keywords(path)
    if not keywords:
        return 0
    photo_id = catalogue.photo_id(path if photo is None else photo)
    for keyword in keywords:
        catalogue.tag_photo(photo_id, catalogue.ensure_tag_path(keyword))
    return len(keywords)


def _walk_photos(root, recursive):
    """``(directory, path, stat)`` for every photo under *root*.

    ``os.scandir`` and not ``os.walk``: the directory entry already carries the
    ``stat`` on Linux, so a tree of twenty thousand photos costs one syscall per
    file rather than two. A directory that cannot be read is skipped rather than
    aborting the walk — an unreadable corner of ``~/Pictures`` must not stop the
    rest of it being catalogued.
    """
    stack = [root]
    while stack:
        directory = stack.pop()
        try:
            entries = sorted(os.scandir(directory), key=lambda e: e.name)
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if recursive and not entry.name.startswith('.'):
                        stack.append(entry.path)
                elif entry.is_file(follow_symlinks=False) and is_photo(entry.name):
                    yield directory, entry.path, entry.stat()
            except OSError:
                continue


def scan_folder(catalogue, root, recursive=True, batch=SCAN_BATCH,
                should_stop=None, progress=None, keywords=True):
    """Compare a folder on disk with the catalogue, and make the catalogue agree.

    New files are inserted with their EXIF read, files whose ``(mtime, size)``
    moved are refreshed, and rows whose file has gone are removed. One
    transaction per *batch*, and ``should_stop()`` is asked between every file,
    so closing the window stops this inside a batch rather than at the end of
    twenty thousand photos.

    **An interrupted scan removes nothing.** It has not finished looking, so a
    row it has not reached yet is not evidence the file is gone — deleting on a
    partial walk is how a catalogue eats a library when a laptop is shut.
    Removals wait for a walk that ran to the end.

    **Keywords are adopted on insert and never on refresh** (p. 40: "tags
    already on a file ... arrive as tags"), which is the same rule
    ``added_at`` follows and it is rule 1 of the design note's part 1 read
    carefully. Reading a file's keywords is not *eating* user data the way a
    ``REPLACE`` would be — but doing it on every refresh would put back a tag
    the user had deliberately detached, every time the file was touched, and
    that is indistinguishable from eating the detachment. So it happens once,
    when the photo joins the Library, and after that the catalogue's tags are
    the user's. *keywords* is the switch for a caller that wants the rows and
    not the tags; nothing in the app turns it off.
    """
    root = os.path.abspath(root)
    result = ScanResult()
    if not os.path.isdir(root):
        return result

    where = ('path LIKE ? ESCAPE ?' if recursive
             else 'path LIKE ? ESCAPE ? AND instr(substr(path, ?), ?) = 0')
    like = _like_prefix(root + os.sep)
    params = ([like, '\\'] if recursive
              else [like, '\\', len(root) + 2, os.sep])
    known = {r['path']: r for r in catalogue.query(
        'SELECT id, path, mtime, size FROM photo WHERE ' + where, params)}

    # watched=False: scanning a folder is not the same as watching it. Only
    # *Include folder* watches (p. 16), and ensure_folder never lowers the flag,
    # so rescanning a watched root leaves it watched. Without this, a
    # directoryChanged on a directory that merely happened to be on screen would
    # quietly enrol it, and the next rescan would walk a tree nobody added.
    folder_ids = {root: catalogue.ensure_folder(root, watched=False)}
    seen = set()
    pending = []

    def flush():
        if not pending:
            return
        # The EXIF read happens *before* the lock is taken. Decoding a JPEG
        # header is file I/O, and holding the catalogue's lock across a batch of
        # it would block the grid's reads on the GUI thread for as long as the
        # disk takes. The lock covers the writes and nothing else.
        work = [(path, folder_ids[directory], read_metadata(path), known.get(path))
                for directory, path in pending]
        arrived = time.time()
        fresh = []
        with catalogue._lock:
            for path, folder_id, meta, row in work:
                if row is None:
                    catalogue.db.execute(_UPSERT_PHOTO_SQL,
                                         (path, folder_id, arrived)
                                         + tuple(meta.get(c) for c in _SCANNED_COLUMNS))
                    fresh.append(path)
                    result.added += 1
                else:
                    catalogue._write_scanned(row['id'], meta)
                    result.refreshed += 1
            catalogue.db.commit()
        if keywords:
            for path in fresh:
                result.tagged += adopt_keywords(catalogue, path)
        if progress:
            progress(result)
        del pending[:]

    for directory, path, st in _walk_photos(root, recursive):
        if should_stop is not None and should_stop():
            flush()
            result.interrupted = True
            return result
        seen.add(path)
        row = known.get(path)
        if row is not None and row['mtime'] == st.st_mtime and row['size'] == st.st_size:
            continue                      # (path, mtime, size) agree: nothing to do
        if directory not in folder_ids:
            _ensure_chain(catalogue, root, directory, folder_ids)
        pending.append((directory, path))
        if len(pending) >= batch:
            flush()
    flush()

    gone = [p for p in known if p not in seen]
    if gone:
        with catalogue._lock:
            for chunk in range(0, len(gone), batch):
                batch_paths = gone[chunk:chunk + batch]
                catalogue.db.execute(
                    'DELETE FROM photo WHERE path IN (%s)'
                    % ', '.join('?' * len(batch_paths)), batch_paths)
                result.removed += len(batch_paths)
            catalogue.db.commit()
    return result


def _ensure_chain(catalogue, root, directory, folder_ids):
    """Folder rows for *directory* and every directory between it and *root*.

    ``folder.parent_id`` is a real hierarchy, so a row has to be able to name
    its parent — and a subdirectory with no photos of its own still sits between
    two that have them. Walking up from the directory and filling in on the way
    back down is how the chain holds even when the walk reached the child first.
    """
    chain = []
    here = directory
    while here not in folder_ids:
        chain.append(here)
        parent = os.path.dirname(here)
        if parent == here or not here.startswith(root + os.sep):
            break
        here = parent
    for path in reversed(chain):
        folder_ids[path] = catalogue.ensure_folder(
            path, watched=False, parent_id=folder_ids.get(os.path.dirname(path)))


def scan_directory(catalogue, directory):
    """Scan **one** directory, not the tree beneath it.

    This is what a ``QFileSystemWatcher`` ``directoryChanged`` triggers. The
    watcher does not recurse and reports the directory that changed, so a scan
    of its whole tree would be work nobody asked for — on ``~/Pictures`` with a
    deep archive under it, a great deal of work, every time a file is saved.
    """
    return scan_folder(catalogue, directory, recursive=False)


def _like_prefix(prefix):
    """``LIKE`` pattern matching paths under *prefix*, with its wildcards tamed.

    A directory called ``100_%`` off a camera card is a real thing, and without
    this it would match half the catalogue.
    """
    return re.sub(r'([\\%_])', r'\\\1', prefix) + '%'


# --------------------------------------------------------------------------
# Chapter 2 — Importing (p. 13) and Including (p. 16)
# --------------------------------------------------------------------------

#: The transfer options p. 16 greys out for *Include*, as ``(keyword, label)``
#: pairs in the guide's own order. **One table, read from both ends**:
#: :func:`import_photos` builds its refusal from it and ``ImportDialog`` greys
#: exactly these controls from it. The card that asked for the dialog put it
#: best — a dialog that greys a control the model would also reject is one bug,
#: not two — and the only way to keep that true as either side changes is for
#: there to be one list and not a copy of it in the window.
TRANSFER_OPTIONS = (('dest', 'a destination folder'),
                    ('rename', 'rename'),
                    ('delete_from_device', 'delete from the device'))

#: Where a card, a camera, a USB drive or a disc lands on this desktop, with
#: ``{user}`` for the account that mounted it. udisks2 uses the first; the
#: second and third are what older automounters and ``/etc/fstab`` entries use,
#: and Jan's machine has only the first — which is precisely why the picker
#: reads the directories rather than assuming one of them.
MEDIA_ROOTS = ('/run/media/{user}', '/media/{user}', '/media')

#: The filesystems a mounted disc has. A disc under ``/run/media`` would
#: otherwise be indistinguishable from a memory card, and p. 13 lists them
#: separately because ejecting one and unplugging the other are different acts.
OPTICAL_FILESYSTEMS = ('iso9660', 'udf')


class ImportSource:
    """One entry in the device picker: where it is, what to call it, what it is.

    *kind* is ``'disc'`` for an optical mount and ``'device'`` for everything
    else the desktop has mounted — which is all p. 13's card, camera and USB
    drive, because on Linux all three are a mounted directory and only the label
    tells them apart. ``'folder'`` is what *Browse…* hands back.
    """

    __slots__ = ('path', 'label', 'kind')

    def __init__(self, path, label=None, kind='device'):
        self.path = os.path.abspath(path)
        self.label = label or os.path.basename(self.path) or self.path
        self.kind = kind

    def __eq__(self, other):
        return (isinstance(other, ImportSource) and other.path == self.path
                and other.label == self.label and other.kind == self.kind)

    def __hash__(self):
        return hash((self.path, self.label, self.kind))

    def __repr__(self):
        return 'ImportSource(%r, %r, %r)' % (self.path, self.label, self.kind)


def mount_table(path='/proc/mounts'):
    """``[(device, mountpoint, filesystem), …]`` as the kernel reports it.

    A parameter rather than a constant so a case can hand in a table of its own:
    there is no way to mount a disc on the machine the suite runs on, and a
    picker that could only be tested by inserting a CD is a picker that is not
    tested.

    The mountpoint is unescaped: the kernel writes a space as ``\\040`` and a
    tab, a newline and a backslash as their octal too, and those four are all it
    escapes. Substituting just those rather than running the field through
    ``unicode_escape`` is deliberate — the latter would decode the UTF-8 bytes of
    a volume called *Zdjęcia* as Latin-1 and hand back a name no directory has.
    """
    out = []
    try:
        with open(path, encoding='utf-8') as fh:
            lines = fh.read().splitlines()
    except OSError:
        return out
    for line in lines:
        parts = line.split()
        if len(parts) < 3:
            continue
        point = re.sub(r'\\(0[0-7][0-7]|134)',
                       lambda m: chr(int(m.group(1), 8)), parts[1])
        out.append((parts[0], point, parts[2]))
    return out


def optical_mounts(mounts=None):
    """Which mounted directories are a disc — p. 13's fifth source."""
    table = mount_table() if mounts is None else list(mounts)
    return [point for _device, point, kind in table
            if kind in OPTICAL_FILESYSTEMS]


def import_sources(user=None, roots=None, mounts=None):
    """The device picker's list, read off the running desktop. Guide p. 13.

    Every folder the desktop has mounted for this user under
    :data:`MEDIA_ROOTS`, plus any disc in :func:`optical_mounts` that is not
    already one of them. *Browse…* is the dialog's own button and is not in here,
    because it is a gesture rather than a device.

    A disc mounted by udisks appears twice — once as a directory under
    ``/run/media/<user>`` and once in the mount table as ``iso9660`` — and comes
    back **once**, as a disc: "eject the disc" and "unplug the card" are
    different sentences and the picker has to pick one.
    """
    user = user or getpass.getuser()
    roots = MEDIA_ROOTS if roots is None else roots
    discs = {os.path.abspath(p) for p in optical_mounts(mounts)}
    found, out = set(), []
    for template in roots:
        root = template.format(user=user)
        try:
            names = sorted(os.listdir(root))
        except OSError:                 # not there, or not ours to read
            continue
        for name in names:
            path = os.path.join(root, name)
            if not os.path.isdir(path) or path in found:
                continue
            found.add(path)
            out.append(ImportSource(path, name,
                                    'disc' if path in discs else 'device'))
    for path in sorted(discs):
        if path not in found and os.path.isdir(path):
            found.add(path)
            out.append(ImportSource(path, os.path.basename(path) or path, 'disc'))
    return out


class ImportSelection:
    """The import dialog's grid, without the dialog.

    The guide's p. 13 grid is "what is on the device" with a tick per photo and
    Check All / Uncheck All over it. That is a model, and keeping it one means
    the tick is testable without a window and :class:`ImportDialog` below is a
    view of it rather than the thing itself.
    """

    def __init__(self, paths, ticked=True):
        self._order = [os.path.abspath(p) for p in paths]
        self._ticks = {p: bool(ticked) for p in self._order}

    def __len__(self):
        return len(self._order)

    @property
    def paths(self):
        return list(self._order)

    def is_ticked(self, path):
        return self._ticks.get(os.path.abspath(path), False)

    def set_ticked(self, path, on=True):
        path = os.path.abspath(path)
        if path not in self._ticks:
            raise KeyError('%s is not on this device' % path)
        self._ticks[path] = bool(on)

    def check_all(self):
        for path in self._order:
            self._ticks[path] = True

    def uncheck_all(self):
        for path in self._order:
            self._ticks[path] = False

    def ticked(self):
        return [p for p in self._order if self._ticks[p]]


def photo_candidates(source, recursive=True):
    """What the import grid shows for a folder, a card, a USB drive or a disc.

    All four are a mounted directory on Linux, which is why there is one
    function and not four: the device picker chooses the directory, and this
    lists the photos on it.
    """
    return [path for _, path, _ in _walk_photos(os.path.abspath(source), recursive)]


class ImportResult:
    """Which photos came in, where they landed, and what was left behind."""

    __slots__ = ('photo_ids', 'paths', 'skipped', 'tagged')

    def __init__(self):
        self.photo_ids = []
        self.paths = []
        self.skipped = []
        #: Tags adopted off the files themselves, as :class:`ScanResult` counts
        #: them — the same fact arriving down the other of the two import paths.
        self.tagged = 0

    def __len__(self):
        return len(self.photo_ids)


def import_photos(catalogue, selection, mode='import', dest=None, rename=None,
                  delete_from_device=False, tags=()):
    """Bring photos into the Library. Guide pp. 13–16.

    *mode* is the distinction on p. 16, and it is the one that matters:

    ``'import'``
        copies each ticked file into *dest*, optionally renaming it by a
        template and optionally deleting it from the device afterwards. The
        catalogue row points at the copy, because that is the file the Library
        now owns.
    ``'include'``
        leaves every file exactly where it is and catalogues it in place. The
        guide greys the transfer options out; here they are *refused*, because a
        destination silently ignored is worse than one rejected — it is how a
        user comes to believe their photos were copied. Which options those are
        is :data:`TRANSFER_OPTIONS`, and the dialog greys that same table, so the
        greying and the refusal cannot drift apart.

    *rename* is a template over ``{n}`` (1-based, in grid order), ``{name}``
    (the stem) and ``{ext}`` (``.jpg``, with the dot) — ``'holiday-{n:03d}{ext}'``
    gives ``holiday-001.jpg``. A name already taken in *dest* gains a ``-1``
    rather than overwriting: nothing in an import destroys a file that was
    already there.

    *tags* is tag-on-import: every photo that comes in gets them. Tags the
    *files* already carry arrive as well, through :func:`adopt_keywords`, and
    are added to these rather than replacing them.
    """
    if mode not in ('import', 'include'):
        raise ValueError("mode is 'import' or 'include', not %r" % (mode,))
    if isinstance(selection, ImportSelection):
        chosen = selection.ticked()
    else:
        chosen = [os.path.abspath(p) for p in selection]

    if mode == 'include':
        given = {'dest': dest, 'rename': rename,
                 'delete_from_device': delete_from_device}
        greyed = [label for key, label in TRANSFER_OPTIONS if given[key]]
        if greyed:
            raise ValueError(
                'Include leaves the files where they are, so the transfer '
                'options are greyed out: ' + ', '.join(greyed))
    elif not dest:
        raise ValueError('Import copies to a chosen folder, so it needs one')

    if mode == 'import':
        dest = os.path.abspath(dest)
        os.makedirs(dest, exist_ok=True)
        # Not watched: p. 16 gives watching to *Include folder* and to nothing
        # else, so an import destination is a folder photos were put in, not one
        # the app has undertaken to keep up with. Including it is one more
        # deliberate act, which is the right number.
        folder_id = catalogue.ensure_folder(dest, watched=False)
    else:
        folder_id = None

    tag_ids = [catalogue.ensure_tag(t) for t in tags]
    result = ImportResult()
    for n, source in enumerate(chosen, 1):
        if not os.path.isfile(source):
            result.skipped.append(source)
            continue
        if mode == 'include':
            target = source
            here = catalogue.ensure_folder(os.path.dirname(source), watched=False)
        else:
            target = _free_name(dest, _import_name(source, n, rename))
            shutil.copy2(source, target)
            if delete_from_device and os.path.getsize(target) == os.path.getsize(source):
                os.remove(source)
            here = folder_id
        photo_id = catalogue.add_photo(target, folder_id=here)
        for tag_id in tag_ids:
            catalogue.tag_photo(photo_id, tag_id)
        # ...and the tags the file brought with it (p. 40), which are *added to*
        # the tag-on-import ones rather than replacing them. A card tagged
        # "Holiday" on the way in, holding photos somebody already keyworded
        # "Harbour", should end up with both: neither the user at the import
        # dialog nor the user who keyworded the file was wrong.
        result.tagged += adopt_keywords(catalogue, target, photo_id)
        result.photo_ids.append(photo_id)
        result.paths.append(target)
    return result


def _import_name(source, n, rename):
    name, ext = os.path.splitext(os.path.basename(source))
    if not rename:
        return name + ext
    return rename.format(n=n, name=name, ext=ext)


def _free_name(directory, filename):
    target = os.path.join(directory, filename)
    if not os.path.exists(target):
        return target
    stem, ext = os.path.splitext(filename)
    n = 1
    while os.path.exists(os.path.join(directory, '%s-%d%s' % (stem, n, ext))):
        n += 1
    return os.path.join(directory, '%s-%d%s' % (stem, n, ext))


def include_folder(catalogue, path, tags=(), should_stop=None, batch=SCAN_BATCH):
    """*Include folder*, p. 16 — which does two things, not one.

    Every photo in the folder joins the Library, **and** the folder is watched,
    so anything added later appears "as soon as they appear". Both halves are
    this one call, because a folder added without being watched is the bug the
    guide's sentence is written against.
    """
    path = os.path.abspath(path)
    if not os.path.isdir(path):
        raise ValueError('not a folder: %s' % path)
    catalogue.ensure_folder(path, watched=True)
    result = scan_folder(catalogue, path, should_stop=should_stop, batch=batch)
    if tags:
        tag_ids = [catalogue.ensure_tag(t) for t in tags]
        for row in catalogue.query(
                'SELECT id FROM photo WHERE path LIKE ? ESCAPE ?',
                (_like_prefix(path + os.sep), '\\')):
            for tag_id in tag_ids:
                catalogue.tag_photo(row['id'], tag_id)
    return result


# --------------------------------------------------------------------------
# Chapter 3 — Managing folders (p. 21)
# --------------------------------------------------------------------------
#
# The guide is unusually explicit that this is the *real* hierarchy and not a
# view of one: "Rename Folder: Changes the folder's name in PhotoStack **and
# Windows**", and Remove offers to delete the contents off the disk. So every
# function here does two things — the disk, and the catalogue — and the order
# matters in both directions:
#
# * **Rename does the disk first.** If ``os.rename`` fails, nothing has been
#   written to the catalogue and the Library still describes the disk
#   accurately. Rewriting the rows first and then failing to move the files
#   would leave every row an orphan.
# * **Remove does the catalogue first**, for the mirror reason: the catalogue is
#   a cache of the disk, so a folder forgotten whose files are still there is
#   recoverable by including it again, while files deleted whose rows survive
#   leave the Library pointing at nothing.
#
# And the default is the safe one. *Remove from the Library* leaves the files
# alone unless it is asked, in as many words, to delete them.


def create_folder(catalogue, parent, name, watched=None):
    """*Create Folder* (p. 21) — on the disk, then in the catalogue.

    ``watched`` defaults to whatever the parent is: a new folder inside a watched
    tree is already covered by the parent's watch, and one made outside any
    watched folder should not quietly enrol itself.
    """
    parent = os.path.abspath(parent)
    if not os.path.isdir(parent):
        raise ValueError('not a folder: %s' % parent)
    if not name or os.sep in name or name in ('.', '..'):
        raise ValueError('not a folder name: %r' % (name,))
    path = os.path.join(parent, name)
    if os.path.exists(path):
        raise ValueError('already there: %s' % path)
    os.mkdir(path)
    parent_row = catalogue.folder(parent)
    if watched is None:
        watched = bool(parent_row and parent_row['watched'])
    catalogue.ensure_folder(path, watched=watched,
                            parent_id=parent_row['id'] if parent_row else None)
    return path


def rename_folder(catalogue, path, name):
    """*Rename Folder* (p. 21) — "in PhotoStack **and** Windows". Returns the path.

    The file moves, so the rows move with it: :meth:`Catalogue.move_rows` keeps
    every photo id, which is what keeps the ratings, the tags, the captions and
    the album memberships attached to a photo that has just been moved. The
    alternative — leaving the rows and letting the next rescan notice — loses all
    of it, because to a rescan a renamed file is a file that went and a stranger
    that arrived.
    """
    path = os.path.abspath(path)
    if not os.path.isdir(path):
        raise ValueError('not a folder: %s' % path)
    if not name or os.sep in name or name in ('.', '..'):
        raise ValueError('not a folder name: %r' % (name,))
    target = os.path.join(os.path.dirname(path), name)
    if target == path:
        return path
    if os.path.exists(target):
        raise ValueError('already there: %s' % target)
    os.rename(path, target)                  # the disk first — see the note above
    catalogue.move_rows(path, target)
    return target


def remove_folder(catalogue, path, delete_files=False):
    """*Remove from the Library* (p. 21). The files stay unless asked otherwise.

    ``delete_files`` is the guide's own tick box, and it is ``False``: a user who
    meant "stop watching this" and got "delete two thousand photos" has lost
    something no undo in this app can give back. When it *is* asked for, the
    folder goes to the desktop's Trash **whole** rather than being walked and
    unlinked — one move, reversible from the file manager, and the files that
    were never photos go with their folder instead of being left behind in an
    empty tree.

    Returns a :class:`RemoveResult`.
    """
    path = os.path.abspath(path)
    result = RemoveResult(path)
    result.folders, result.photos = catalogue.forget_folder(path)
    if delete_files and os.path.isdir(path):
        result.trashed = trash(path)
    return result


class RemoveResult:
    """What *Remove from the Library* forgot, and where the folder went."""

    __slots__ = ('path', 'folders', 'photos', 'trashed')

    def __init__(self, path):
        self.path = path
        self.folders = self.photos = 0
        #: Where in the Trash the folder landed, or ``None`` if it was left alone.
        self.trashed = None

    def __repr__(self):
        return ('<RemoveResult %s folders=%d photos=%d trashed=%r>'
                % (self.path, self.folders, self.photos, self.trashed))


def move_photos(catalogue, paths, dest):
    """Photos dragged between folders (p. 21). The rows follow the files.

    One file at a time and the catalogue updated per file, because a drag of
    four hundred photos that fails on the three hundredth must leave the
    Library describing where the first two hundred and ninety-nine actually are.
    """
    dest = os.path.abspath(dest)
    if not os.path.isdir(dest):
        raise ValueError('not a folder: %s' % dest)
    folder_row = catalogue.folder(dest)
    folder_id = (folder_row['id'] if folder_row
                 else catalogue.ensure_folder(dest, watched=False))
    moved = []
    for source in [paths] if isinstance(paths, str) else list(paths):
        source = os.path.abspath(source)
        if os.path.dirname(source) == dest:
            continue
        target = _free_name(dest, os.path.basename(source))
        shutil.move(source, target)
        with catalogue._lock:
            catalogue.db.execute(
                'UPDATE photo SET path = ?, folder_id = ? WHERE path = ?',
                (target, folder_id, source))
            catalogue.db.commit()
        moved.append(target)
    return moved


def trash(path):
    """Send a file to the desktop's Trash, per the XDG trash specification.

    ``~/.local/share/Trash/files`` with a ``.trashinfo`` beside it in ``info``,
    which is what makes *Restore* work in the file manager. *Deleting photos*
    (p. 49) is its own box and will want this too; it is here because the one
    destructive branch of *Remove from the Library* must not be an ``unlink``.
    """
    path = os.path.abspath(path)
    home = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
    bin_dir = os.path.join(home, 'Trash')
    files, info = os.path.join(bin_dir, 'files'), os.path.join(bin_dir, 'info')
    os.makedirs(files, exist_ok=True)
    os.makedirs(info, exist_ok=True)
    target = _free_name(files, os.path.basename(path))
    # The .trashinfo is written first: a file in `files` with no `info` beside it
    # is an orphan the file manager cannot restore or even name.
    with open(os.path.join(info, os.path.basename(target) + '.trashinfo'),
              'w', encoding='utf-8') as fh:
        fh.write('[Trash Info]\nPath=%s\nDeletionDate=%s\n'
                 % (path, time.strftime('%Y-%m-%dT%H:%M:%S')))
    shutil.move(path, target)
    return target


# --------------------------------------------------------------------------
# Chapter 3 — Creating albums (p. 25) and the Quick album (p. 28)
# --------------------------------------------------------------------------
#
# The catalogue holds all of the behaviour; what is here is the two creation
# routes the guide names that are not just "a new empty album": *from the
# selection*, and *from the Quick album*. Both are one call so that the dialog
# behind them has nothing to get wrong.


def album_from_selection(catalogue, name, paths):
    """*Create album from selection* (p. 25). Nothing is copied.

    The album holds photo ids, so a photo already in three albums is in four and
    there is still one file on the disk — which is the claim the guide makes and
    the one this is written to keep.
    """
    return catalogue.create_album(name, photos=[catalogue.photo_id(p) for p in paths])


def album_from_quick(catalogue, name, empty=False):
    """*Create album from the Quick album* (p. 28).

    ``empty=True`` is the guide's "and clear it afterwards": the Quick album is
    a staging area, and the point of turning it into a real album is usually to
    start the next one.
    """
    quick = catalogue.quick_album()
    album_id = catalogue.create_album(name, photos=catalogue.album_photo_ids(quick))
    if empty:
        for photo_id in catalogue.album_photo_ids(quick):
            catalogue.remove_from_album(quick, photo_id)
    return album_id


def set_quick(catalogue, photo, on=True):
    """The thumbnail's corner (p. 28): in the Quick album, or out of it."""
    quick = catalogue.quick_album()
    photo_id = catalogue.photo_id(photo)
    if on:
        catalogue.add_to_album(quick, photo_id)
    else:
        catalogue.remove_from_album(quick, photo_id)
    return bool(on)


# --------------------------------------------------------------------------
# Chapter 3 — Viewing and adding metadata (p. 49), which writes the file
# --------------------------------------------------------------------------
#
# "PhotoStack's Metadata tab *is* EXIF and IPTC" — so the panel is not a view of
# the catalogue with the catalogue's spelling on it. It is a view of the file,
# six of whose rows can be typed into, and typing into one **writes the file**.
# That is the design note's part 1 rule 1 cashed out: everything the scanner can
# re-derive may be thrown away and rebuilt, so the facts the *user* put there
# have to live somewhere a rebuild cannot reach, and the only such place is the
# photo itself. It is also the answer to the forum's t699, a user asking whether
# the tag hierarchy can be carried to a new PC: it can, because it is in the
# JPEGs, and the catalogue is losable rather than precious.
#
# Three decisions carry the write:
#
# 1. **A JPEG is rewritten segment by segment, not re-encoded.** Loading a photo
#    into Pillow and saving it again recompresses it — a visible, cumulative loss
#    every time somebody fixes a caption. :func:`write_metadata` reads the file's
#    bytes, replaces the APP1 (Exif) and APP13 (Photoshop/IPTC) segments and
#    copies the entropy-coded scan across untouched, so the pixels after a
#    caption edit are the same bytes they were before it. The suite asserts that
#    directly.
# 2. **The modification time is put back.** A caption is not the photo being
#    modified: the pixels did not change, so the thumbnail the rest of the
#    desktop has cached is still true (``Thumb::MTime``, part 2) and *File
#    Modified Date* should not jump to today because somebody read the panel and
#    corrected a name. The one exception is a write that *is* a change to File
#    Modified Date, which is the next section's business.
# 3. **Where the format has no field, nothing is invented.** PNG carries EXIF in
#    an ``eXIf`` chunk and has nowhere at all to put IPTC; a BMP has neither. So
#    :func:`write_metadata` reports what reached the disk and what the format
#    could not hold, rather than claiming a write it did not make — and the panel
#    says so under the fields.

#: The Metadata tab, row by row, in the guide's order: ``(key, label, group,
#: editable)``. **Six are editable** — Date Taken, Caption, Tags, Rating, Author
#: and Copyright — and the rest are the guide's "uneditable fields are greyed
#: out": a camera's make is a fact about the camera, and a panel that let it be
#: typed over would be offering to make the file lie.
METADATA_FIELDS = (
    ('name',          'File Name',          'file',   False),
    ('folder',        'Folder',             'file',   False),
    ('size',          'File Size',          'file',   False),
    ('kind',          'File Type',          'file',   False),
    ('dimensions',    'Dimensions',         'file',   False),
    ('created_at',    'File Creation Date', 'file',   False),
    ('modified_at',   'File Modified Date', 'file',   False),
    ('taken_at',      'Date Taken',         'photo',  True),
    ('caption',       'Caption',            'photo',  True),
    ('tags',          'Tags',               'photo',  True),
    ('rating',        'Rating',             'photo',  True),
    ('author',        'Author',             'photo',  True),
    ('copyright',     'Copyright',          'photo',  True),
    ('camera_make',   'Camera Make',        'camera', False),
    ('camera_model',  'Camera Model',       'camera', False),
    ('iso',           'ISO',                'shoot',  False),
    ('focal_len',     'Focal Length',       'shoot',  False),
    ('exposure_bias', 'Exposure',           'shoot',  False),
    ('aperture',      'Aperture',           'shoot',  False),
    ('exposure',      'Shutter Speed',      'shoot',  False),
    ('flash',         'Flash',              'shoot',  False),
    ('white_balance', 'White Balance',      'shoot',  False),
)

#: The panel's four headings, in the guide's order. *File properties* first,
#: because the question the panel is usually opened to answer is "which file is
#: this and where is it".
METADATA_GROUPS = (('file', 'File Properties'), ('photo', 'Photo'),
                   ('camera', 'Camera'), ('shoot', 'Shoot Details'))

#: The six, as a tuple, because more than one thing needs to know which they are.
EDITABLE_FIELDS = tuple(k for k, _l, _g, edit in METADATA_FIELDS if edit)

#: What each of the six says on hover. They live beside the field list rather
#: than in ``paint.CONTROL_HINTS`` because the hint kit keys on a control's
#: *label*, and a line edit in a form has none — the label beside it is a
#: separate widget. Jan, JAN-724: a control that does not say what it does is a
#: control nobody can use.
_EDITOR_HINTS = {
    'taken_at': 'When the photo was taken. Changing it writes the date into the '
                'photo’s own EXIF, permanently',
    'caption': 'A line about the photo, written into its EXIF and IPTC so it '
               'travels with the file',
    'tags': 'Tags, separated by commas. Use a slash to nest one inside another '
            '(Holiday/Harbour) — they are written into the photo’s keywords, so '
            'they survive even if the Library does not',
    'rating': 'Nought to five stars. Written into the photo as well as the '
              'Library, so other programs can see it',
    'author': 'Who took the photo, written into its EXIF and IPTC',
    'copyright': 'The copyright line, written into the photo so it travels with '
                 'the file',
}

#: ``Shutter Speed`` is the catalogued exposure *time* (``1/125 sec``), which is
#: what a camera engraves on the dial; ``Exposure`` is the exposure *bias* the
#: photographer dialled in on top of it. Two different numbers under two names
#: the guide lists separately, and the bias is the one field on the panel that is
#: read off the file rather than out of the catalogue — nothing sorts, groups or
#: filters on it, so it buys a column in twenty thousand rows nothing would read.
_PANEL_FROM_FILE = ('exposure_bias',)

#: Which EXIF tag each editable field is, and in which IFD. ``'exif'`` is the
#: Exif sub-IFD (0x8769) where the dates belong; ``'ifd0'`` is the main image
#: directory, which is where the IPTC-ish text and Windows' rating live.
_EXIF_WRITES = {
    'taken_at':   (('exif', 'DateTimeOriginal'),),
    'caption':    (('ifd0', 'ImageDescription'),),
    'author':     (('ifd0', 'Artist'),),
    'copyright':  (('ifd0', 'Copyright'),),
    'rating':     (('ifd0', 'Rating'), ('ifd0', 'RatingPercent')),
}

#: IPTC-NAA record 2 datasets, by number. Caption, By-line, Copyright Notice and
#: Keywords are the four of the six that IPTC has a home for; Date Taken is EXIF's
#: and a rating is nobody's standard but Microsoft's.
_IPTC_WRITES = {'caption': 120, 'author': 80, 'copyright': 116, 'tags': 25}

#: Enough of IPTC's own names for *More Iptc* to read as a structure rather than
#: as numbers. Anything not here keeps its ``record:dataset`` pair, which is what
#: "the raw structure" means — the panel is not the place to hide a field.
_IPTC_NAMES = {
    (1, 90): 'Coded Character Set', (2, 5): 'Object Name', (2, 25): 'Keywords',
    (2, 55): 'Date Created', (2, 60): 'Time Created', (2, 80): 'By-line',
    (2, 85): 'By-line Title', (2, 90): 'City', (2, 95): 'Province/State',
    (2, 101): 'Country', (2, 105): 'Headline', (2, 110): 'Credit',
    (2, 115): 'Source', (2, 116): 'Copyright Notice', (2, 120): 'Caption/Abstract',
    (2, 122): 'Writer/Editor',
}

#: The datasets IPTC allows more than one of. Only Keywords matters here, and it
#: matters because the tag hierarchy is carried as several of them.
_IPTC_REPEATED = frozenset([(2, 25)])

#: What :func:`write_metadata` can put where. A JPEG takes both containers and
#: takes them losslessly; a PNG has an ``eXIf`` chunk and no IPTC at all. Every
#: other format the scanner catalogues — BMP, GIF, the raws — is read-only as far
#: as this app is concerned, and says so rather than pretending.
_WRITABLE = {'jpg': 'exif+iptc', 'jpeg': 'exif+iptc', 'jpe': 'exif+iptc',
             'jfif': 'exif+iptc', 'png': 'exif'}


def metadata_container(path):
    """``'exif+iptc'``, ``'exif'`` or ``None`` — what this file can be told."""
    return _WRITABLE.get(os.path.splitext(path)[1].lower().lstrip('.'))


class MetadataField:
    """One row of the Metadata tab: what it says, and whether it can be typed in.

    ``value`` is the raw thing (a timestamp, an integer rating, a list of tags)
    so an editor can be built on it; ``text`` is what the panel writes when it is
    not being edited. ``editable`` is the guide's grey: ``False`` either because
    the field is a fact about the camera, or because this *file* has nowhere to
    keep an answer — a caption typed into a BMP would be a caption the catalogue
    holds and the photo does not, which is the one thing rule 1 forbids.
    """

    __slots__ = ('key', 'label', 'group', 'value', 'text', 'editable')

    def __init__(self, key, label, group, value, text, editable):
        self.key, self.label, self.group = key, label, group
        self.value, self.text, self.editable = value, text, editable

    def __repr__(self):
        return ('<MetadataField %s=%r%s>'
                % (self.key, self.text, '' if self.editable else ' greyed'))


def _field_text(key, value, row):
    """One row's display text. ``'—'`` for "the file does not say"."""
    if key in ('taken_at', 'created_at', 'modified_at'):
        return (time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(value))
                if value else '—')
    if key == 'size':
        return human_size(value)
    if key == 'dimensions':
        w, h = row.get('width'), row.get('height')
        return '%d × %d' % (w, h) if w and h else '—'
    if key == 'rating':
        stars = int(value or 0)
        return '★' * stars + '☆' * (5 - stars)
    if key == 'tags':
        return ', '.join(value or ()) or '—'
    if key == 'kind':
        return (value or '—').upper()
    if key == 'focal_len':
        return '%g mm' % value if value else '—'
    if key == 'aperture':
        return 'f/%g' % value if value else '—'
    if key == 'exposure_bias':
        return '%+.1f EV' % value if value is not None else '—'
    return '—' if value in (None, '') else str(value)


def metadata_panel(catalogue, photo):
    """The Metadata tab for one photo: a list of :class:`MetadataField`.

    Read off the **file** — ``read_metadata`` opens it and the raw EXIF is asked
    for the exposure bias — joined with the two facts only the catalogue holds,
    the rating and the tags. Reading the file rather than the row is the point of
    the box: the guide's panel is EXIF and IPTC, and a panel that showed a stale
    catalogue row would be the one place in the app where "the file is the
    record" stopped being true.
    """
    photo_id = catalogue.photo_id(photo)
    row = dict(catalogue.query('SELECT * FROM photo WHERE id = ?', (photo_id,))[0])
    path = row['path']
    if os.path.exists(path):
        row.update(read_metadata(path))
        # The sub-IFD first and IFD0 second, as ``read_metadata``'s own ``tag``
        # does: a camera writes the shoot details into the sub-IFD, but a file
        # written by a program that did not bother still has them, one level up.
        exif = raw_metadata(path)['exif']
        row['exposure_bias'] = _exif_number(
            exif.get('Exif', {}).get('ExposureBiasValue',
                                     exif.get('Image', {}).get('ExposureBiasValue')))
    row['name'] = os.path.basename(path)
    row['folder'] = os.path.dirname(path)
    row['tags'] = catalogue.tag_paths_of(photo_id)
    writable = metadata_container(path)
    out = []
    for key, label, group, editable in METADATA_FIELDS:
        value = row.get(key)
        out.append(MetadataField(key, label, group, value,
                                 _field_text(key, value, row),
                                 bool(editable and writable)))
    return out


def raw_metadata(path):
    """*More Exif* and *More Iptc* (p. 49): the raw structure, not a summary.

    ``{'exif': {<ifd name>: {<tag name>: value}}, 'iptc': {<dataset>: value}}``.
    The EXIF half keeps the file's own directories apart — ``Image`` is IFD0,
    ``Exif`` the sub-IFD a camera writes the shoot details into, ``GPSInfo`` the
    geo-tag — because flattening them is exactly the structure the two expanders
    exist to show. A tag with no name in Pillow's table keeps its number, and an
    IPTC dataset with no name keeps its ``record:dataset`` pair: the expanders
    are where a field goes when the panel above has no row for it, so hiding one
    here would leave it nowhere.
    """
    out = {'exif': {}, 'iptc': {}}
    try:
        from PIL import ExifTags, Image, IptcImagePlugin
    except ImportError:                                         # pragma: no cover
        return out
    try:
        img = Image.open(path)
    except Exception:
        return out
    with img:
        try:
            exif = img.getexif()
        except Exception:                                       # pragma: no cover
            exif = None
        if exif:
            out['exif']['Image'] = _named_tags(exif, ExifTags.TAGS)
            for attr, name, table in (('ExifOffset', 'Exif', ExifTags.TAGS),
                                      ('GPSInfo', 'GPSInfo', ExifTags.GPSTAGS),
                                      ('Interop', 'Interop', ExifTags.TAGS)):
                key = getattr(ExifTags.Base, attr, None)
                if key is None:                                 # pragma: no cover
                    continue
                try:
                    sub = exif.get_ifd(key.value)
                except Exception:                               # pragma: no cover
                    sub = None
                if sub:
                    out['exif'][name] = _named_tags(sub, table)
            # The pointers *to* the sub-directories are plumbing, not metadata,
            # and reading "ExifOffset: 136" off a panel tells nobody anything.
            for pointer in ('ExifOffset', 'GPSInfo', 'Interop'):
                out['exif']['Image'].pop(pointer, None)
        try:
            iptc = IptcImagePlugin.getiptcinfo(img)
        except Exception:                                       # pragma: no cover
            iptc = None
        for (record, dataset), value in (iptc or {}).items():
            name = _IPTC_NAMES.get((record, dataset), '%d:%03d' % (record, dataset))
            if isinstance(value, list) or (record, dataset) in _IPTC_REPEATED:
                # Pillow hands back a bare value for a dataset that happened to
                # appear once. Keywords is repeatable *by definition*, so a photo
                # with one tag and a photo with three must not be two shapes.
                items = value if isinstance(value, list) else [value]
                out['iptc'][name] = [_exif_text(v) for v in items]
            else:
                out['iptc'][name] = _exif_text(value)
    return out


def _named_tags(ifd, table):
    return dict((table.get(k, k), v) for k, v in ifd.items())


class MetadataWrite:
    """What reached the disk, and what the format had nowhere to put.

    ``skipped`` is not a failure and not a silence: PNG has no IPTC container, so
    a tag list written to one lives in the catalogue alone and the panel says as
    much under the field. ``container`` is ``None`` for a file that can hold
    neither, in which case nothing was written at all.
    """

    __slots__ = ('path', 'container', 'written', 'skipped')

    def __init__(self, path, container):
        self.path, self.container = path, container
        self.written, self.skipped = [], []

    def __bool__(self):
        return bool(self.written)

    def __repr__(self):
        return ('<MetadataWrite %s %s written=%r skipped=%r>'
                % (os.path.basename(self.path), self.container,
                   self.written, self.skipped))


def write_metadata(path, fields, keep_mtime=True):
    """Write the editable fields into the file's own EXIF and IPTC.

    *fields* is a mapping over :data:`EDITABLE_FIELDS`; a key outside it is an
    error rather than a no-op, because a panel that quietly dropped the one field
    somebody renamed is how "it writes the file" becomes false without a test
    noticing. Returns a :class:`MetadataWrite`.

    For a JPEG this is a **segment rewrite**: the APP1 and APP13 blocks are
    replaced and the compressed scan is copied across byte for byte, so repeated
    metadata edits cost no image quality at all. For a PNG it is Pillow's ``eXIf``
    chunk, which means a re-save — lossless, because PNG is.
    """
    path = os.path.abspath(path)
    unknown = sorted(set(fields) - set(EDITABLE_FIELDS))
    if unknown:
        raise ValueError('not an editable metadata field: %s' % ', '.join(unknown))
    container = metadata_container(path)
    out = MetadataWrite(path, container)
    if container is None:
        out.skipped = sorted(fields)
        return out
    takes_iptc = container == 'exif+iptc'
    for key in fields:
        (out.written if (key in _EXIF_WRITES or (takes_iptc and key in _IPTC_WRITES))
         else out.skipped).append(key)
    out.written.sort()
    out.skipped.sort()
    if not out.written:
        return out

    st = os.stat(path)
    exif_bytes = _exif_bytes_with(path, fields)
    if takes_iptc:
        # ``None`` and not an empty record: a write of nothing but a rating has no
        # business touching APP13 at all, and rewriting it would be the one path
        # that could disturb a resource this app did not put there.
        iptc = (_iptc_bytes_with(path, fields)
                if set(fields) & set(_IPTC_WRITES) else None)
        _rewrite_jpeg(path, exif_bytes, iptc)
    else:
        _resave_with_exif(path, exif_bytes)
    if keep_mtime:
        # Decision 2 at the head of this section: the pixels did not change, so
        # neither does *File Modified Date* and neither does the shared
        # thumbnail cache's view of whether its PNG is still good.
        os.utime(path, (st.st_atime, st.st_mtime))
    return out


def _resave_with_exif(path, exif_bytes):
    """A PNG written out again with a new ``eXIf`` chunk, through a temporary.

    PNG has no segment to swap, so this is a real re-save — lossless, because the
    format is, but it rewrites the whole file, and it goes through a scratch name
    and ``os.replace`` for the same reason the JPEG path does: a power cut in the
    middle of a caption must not be a photograph gone.
    """
    from PIL import Image
    scratch = path + '.paint-tmp'
    with Image.open(path) as img:
        img.load()
        img.save(scratch, format=img.format, exif=exif_bytes)
    os.replace(scratch, path)
    return path


def _exif_bytes_with(path, fields):
    """This file's EXIF, with the given fields written into it, as TIFF bytes.

    The existing block is read and *edited* rather than replaced: a geo-tag, a
    camera's own fields and the maker note are things this app did not write and
    has no business dropping because somebody fixed a caption.
    """
    from PIL import Image
    from PIL.ExifTags import Base
    exif = Image.Exif()
    try:
        with Image.open(path) as img:
            exif = img.getexif() or exif
    except Exception:                                           # pragma: no cover
        pass
    sub = exif.get_ifd(Base.ExifOffset.value)
    for key, value in fields.items():
        for which, name in _EXIF_WRITES.get(key, ()):
            tag = getattr(Base, name).value
            encoded = _exif_value(key, name, value)
            target = sub if which == 'exif' else exif
            if encoded is None:
                target.pop(tag, None)
            else:
                target[tag] = encoded
            # A date a camera wrote into IFD0 as well as into the sub-IFD would
            # otherwise be left behind disagreeing with the one just written, and
            # whichever reader preferred IFD0 would show the old answer.
            if which == 'exif' and tag in exif:
                if encoded is None:
                    exif.pop(tag, None)
                else:
                    exif[tag] = encoded
    return exif.tobytes()


def _exif_value(key, name, value):
    """One field as the tag wants it, or ``None`` to delete the tag."""
    if key == 'taken_at':
        return (time.strftime('%Y:%m:%d %H:%M:%S', time.localtime(_as_timestamp(value)))
                if value not in (None, '') else None)
    if key == 'rating':
        stars = int(value or 0)
        if name == 'RatingPercent':
            # Windows Explorer's own mapping, which is not stars times twenty:
            # one star is 1% so that "rated at all" and "rated one star" are
            # different answers, and five is 99 rather than 100.
            return (None, 1, 25, 50, 75, 99)[stars] if stars else None
        return stars or None
    text = '' if value is None else str(value).strip()
    return text or None


def _iptc_bytes_with(path, fields):
    """This file's IPTC-NAA record, with the given fields written into it.

    Read, edited, written back, for the same reason as the EXIF: a city, a
    headline or a credit some other program put in the file is not this panel's
    to throw away.
    """
    existing = raw_metadata(path)['iptc'] if os.path.exists(path) else {}
    by_pair = {}
    for pair, name in _IPTC_NAMES.items():
        if name in existing:
            by_pair[pair] = existing[name]
    for name, value in existing.items():
        if ':' in name and name not in _IPTC_NAMES.values():
            record, dataset = name.split(':', 1)
            with contextlib.suppress(ValueError):
                by_pair[(int(record), int(dataset))] = value
    for key, value in fields.items():
        dataset = _IPTC_WRITES.get(key)
        if dataset is None:
            continue
        if key == 'tags':
            by_pair[(2, dataset)] = [t for t in (value or ()) if str(t).strip()]
        else:
            text = '' if value is None else str(value).strip()
            by_pair[(2, dataset)] = text
    # 1:90 is how a reader is told the bytes below are UTF-8 rather than Latin-1,
    # and a caption with an accent in it is wrong without it.
    by_pair[(1, 90)] = '\x1b%G'
    out = bytearray()
    for (record, dataset) in sorted(by_pair):
        value = by_pair[(record, dataset)]
        for item in (value if isinstance(value, list) else [value]):
            if item in (None, ''):
                continue
            raw = item if isinstance(item, bytes) else str(item).encode('utf-8')
            out += struct.pack('>BBBH', 0x1C, record, dataset, len(raw)) + raw
    return bytes(out)


_IRB_HEAD = b'Photoshop 3.0\x00'
_IPTC_RESOURCE = 0x0404


def _photoshop_irb(iptc, existing=b''):
    """An IPTC record wrapped in the Photoshop image-resource block a JPEG wants.

    ``Photoshop 3.0\\0`` then ``8BIM`` resources, of which id 0x0404 is where
    every reader — Pillow's ``getiptcinfo`` included — looks for IPTC in a JPEG.

    *existing* is the APP13 segment already in the file, and its **other**
    resources are carried across: a clipping path, a colour-sampler set or a
    Photoshop thumbnail is somebody else's work, and dropping it because a
    caption was typed here would be this app vandalising a file it was only
    asked to annotate.
    """
    body = bytearray(_IRB_HEAD)
    for resource_id, name, data in _irb_resources(existing):
        if resource_id == _IPTC_RESOURCE:
            continue
        body += _irb_resource(resource_id, name, data)
    body += _irb_resource(_IPTC_RESOURCE, b'\x00\x00', iptc)
    return bytes(body)


def _irb_resource(resource_id, name, data):
    block = b'8BIM' + struct.pack('>H', resource_id) + name
    block += struct.pack('>I', len(data)) + data
    return block + (b'\x00' if len(data) % 2 else b'')   # padded to even length


def _irb_resources(payload):
    """``(id, raw pascal name, data)`` per ``8BIM`` resource in an APP13 payload."""
    if not payload.startswith(_IRB_HEAD):
        return
    i = len(_IRB_HEAD)
    while i + 12 <= len(payload):
        if payload[i:i + 4] != b'8BIM':
            return
        resource_id = struct.unpack('>H', payload[i + 4:i + 6])[0]
        name_len = payload[i + 6]
        name_end = i + 7 + name_len
        name_end += (name_end - (i + 6)) % 2              # name field is even
        name = payload[i + 6:name_end]
        size = struct.unpack('>I', payload[name_end:name_end + 4])[0]
        start = name_end + 4
        yield resource_id, name, payload[start:start + size]
        i = start + size + (size % 2)


def _app13_in(data):
    """The APP13 payload already in these JPEG bytes, or ``b''``."""
    for marker, payload in _jpeg_segments(data):
        if marker == 0xED and payload.startswith(_IRB_HEAD):
            return payload
    return b''


def _jpeg_segments(data):
    """``(marker, payload)`` for every marker segment up to the scan."""
    i = 2
    while i < len(data) - 1:
        if data[i] != 0xFF:                                     # pragma: no cover
            return
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if marker in (0xDA, 0xD9):
            return
        length = struct.unpack('>H', data[i + 2:i + 4])[0]
        yield marker, data[i + 4:i + 2 + length]
        i += 2 + length


def _rewrite_jpeg(path, exif_bytes=None, iptc=None):
    """Replace a JPEG's APP1 and APP13 segments, leaving the image data alone.

    Walk the markers from ``SOI`` to ``SOS``, copy every segment that is not one
    of the two being replaced, write the new ones, then copy the compressed scan
    and everything after it **verbatim**. No decode, no re-encode, no quality
    lost — which is the whole reason this exists instead of ``Image.save``.
    """
    with open(path, 'rb') as fh:
        data = fh.read()
    if data[:2] != b'\xff\xd8':
        raise ValueError('not a JPEG: %s' % path)
    new = []
    if exif_bytes is not None:
        new.append((0xE1, b'Exif\x00\x00' + exif_bytes))
    if iptc is not None:
        irb = _photoshop_irb(iptc, _app13_in(data))
        new.append((0xED, irb))
    replacing = {marker for marker, _ in new}
    out = bytearray(b'\xff\xd8')
    i = 2
    while i < len(data) - 1:
        if data[i] != 0xFF:                                     # pragma: no cover
            raise ValueError('not a JPEG segment at %d in %s' % (i, path))
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if marker in (0xDA, 0xD9):
            break
        length = struct.unpack('>H', data[i + 2:i + 4])[0]
        if marker not in replacing:
            out += data[i:i + 2 + length]
        i += 2 + length
    for marker, payload in new:
        out += bytes((0xFF, marker)) + struct.pack('>H', len(payload) + 2) + payload
    out += data[i:]
    # A temporary beside the photo and a rename: a power cut in the middle of
    # ``open(path, 'wb')`` is a photo gone, and this app is not allowed to be the
    # reason Jan loses one to a caption.
    scratch = path + '.paint-tmp'
    with open(scratch, 'wb') as fh:
        fh.write(bytes(out))
    os.replace(scratch, path)
    return path


def set_metadata(catalogue, photo, **fields):
    """Edit one photo's metadata: the file first, then the catalogue row.

    The file first for the same reason *Rename Folder* moves the file first — if
    the write fails, nothing has been written to the catalogue and the Library is
    still describing the photo accurately. Returns the :class:`MetadataWrite`.

    The catalogue is then brought back into line *by re-reading the file*, not by
    trusting what was asked for, so the row and the photo cannot drift apart: a
    date EXIF rounded to the second is the date the Library shows.
    """
    photo_id = catalogue.photo_id(photo)
    row = catalogue.query('SELECT path FROM photo WHERE id = ?', (photo_id,))[0]
    path = row['path']
    if 'taken_at' in fields and fields['taken_at'] not in (None, ''):
        fields = dict(fields, taken_at=_as_timestamp(fields['taken_at']))
    result = write_metadata(path, fields)
    with catalogue._lock:
        catalogue._write_scanned(photo_id, read_metadata(path))
        catalogue.db.commit()
    if 'rating' in fields:
        catalogue.set_rating(photo_id, fields['rating'] or 0)
    if 'tags' in fields:
        catalogue.set_tags(photo_id, fields['tags'] or ())
    return result


# --------------------------------------------------------------------------
# Chapter 3 — Changing date and time (p. 45)
# --------------------------------------------------------------------------
#
# Two gestures over three dates. One photo at a time is the Metadata tab's *Date
# Taken* box, which is :func:`set_metadata` above; in bulk it is Edit ▸ Time
# Zone, and that is this section:
#
# * **relative** — add or remove days, hours and minutes, *preserving the
#   differences between shots*. That is the whole point of the dialog and the
#   reason it is not "set them all": a morning's forty photographs taken on a
#   camera whose clock was an hour out are forty photographs an hour out, and
#   the sequence between them is the only record of what happened when. A
#   relative shift keeps it; anything else destroys it.
# * **specific** — every selected photo to one instant, which the guide offers
#   beside it and which is for the scanned box of prints with no times at all.
#
# "The change is permanent", says the guide, so this writes the file. Each of the
# three dates has somewhere in the file to go, and the third needed a decision:
# Date Taken is EXIF's ``DateTimeOriginal``, File Modified Date is the file's own
# ``mtime`` (and EXIF's ``DateTime``, which is defined as the file's change
# time), and **File Creation Date is EXIF's ``DateTimeDigitized``**, because
# Linux has no settable creation stamp — see ``read_metadata`` above, which reads
# it back from the same place.

#: The three dates p. 45 offers, with the guide's label for each.
DATE_FIELDS = (('taken_at', 'Date Taken'),
               ('created_at', 'File Creation Date'),
               ('modified_at', 'File Modified Date'))
DATE_KEYS = tuple(k for k, _ in DATE_FIELDS)

#: Which EXIF tag each of the three is, and in which directory.
_DATE_TAGS = {'taken_at': ('exif', 'DateTimeOriginal'),
              'created_at': ('exif', 'DateTimeDigitized'),
              'modified_at': ('ifd0', 'DateTime')}


class TimeChange:
    """What a date change did: ``moved`` is ``(path, before, after)`` per photo.

    ``amount`` is the seconds asked for by a relative shift, or the instant asked
    for by a specific one — which of the two it is, is which function made it.
    """

    __slots__ = ('field', 'amount', 'moved')

    def __init__(self, field, amount=None):
        self.field, self.amount = field, amount
        self.moved = []

    def __len__(self):
        return len(self.moved)

    def gaps(self):
        """The intervals between the photos after the change, in order.

        The relative shift's own claim, as a number a case can compare with the
        same list from before it ran.
        """
        after = sorted(a for _p, _b, a in self.moved if a is not None)
        return [b - a for a, b in zip(after, after[1:])]

    def __repr__(self):
        return '<TimeChange %s %r on %d photos>' % (self.field, self.amount,
                                                    len(self.moved))


def shift_time(catalogue, photos, field='taken_at', days=0, hours=0, minutes=0,
               seconds=0):
    """*Relative* (p. 45): move every selected photo by the same amount.

    The differences between the shots survive, because every photo moves by one
    delta rather than to one instant — which is the difference between fixing a
    camera's clock and erasing the morning.

    A photo with no date at all in the chosen field is **left alone** rather than
    given one measured from the epoch: nothing plus an hour is still nothing, and
    the alternative is a Library full of photographs taken in January 1970.
    """
    delta = (((days * 24.0 + hours) * 60.0 + minutes) * 60.0) + seconds
    change = TimeChange(field, delta)
    for path, before in _dates_of(catalogue, photos, field):
        after = None if before is None else before + delta
        if after is not None:
            _write_date(catalogue, path, field, after)
        change.moved.append((path, before, after))
    return change


def set_time(catalogue, photos, when, field='taken_at'):
    """*Specific* (p. 45): every selected photo to one instant.

    Which is destructive of the sequence, deliberately and by the user's choice —
    the dialog offers this beside the relative shift, and the box of scanned
    prints it is for has no sequence to destroy.
    """
    when = _as_timestamp(when)
    change = TimeChange(field, when)
    for path, before in _dates_of(catalogue, photos, field):
        _write_date(catalogue, path, field, when)
        change.moved.append((path, before, when))
    return change


def _dates_of(catalogue, photos, field):
    """``(path, current value)`` per photo, in path order, validating the field."""
    if field not in DATE_KEYS:
        raise ValueError('not one of the three dates: %r' % (field,))
    out = []
    for photo in ([photos] if isinstance(photos, (str, int)) else list(photos)):
        photo_id = catalogue.photo_id(photo)
        row = catalogue.query('SELECT path, %s AS d FROM photo WHERE id = ?' % field,
                              (photo_id,))[0]
        out.append((row['path'], row['d']))
    return sorted(out)


def _write_date(catalogue, path, field, when):
    """One date, into the file and then into the row. The file is the record."""
    which, name = _DATE_TAGS[field]
    container = metadata_container(path)
    if container:
        text = time.strftime('%Y:%m:%d %H:%M:%S', time.localtime(when))
        exif_bytes = _exif_bytes_with_raw(path, {(which, name): text})
        st = os.stat(path)
        if container == 'exif+iptc':
            _rewrite_jpeg(path, exif_bytes)         # a date is EXIF's, not IPTC's
        else:
            _resave_with_exif(path, exif_bytes)
        # File Modified Date is the one field whose write *is* the stat: the EXIF
        # tag records it, and `os.utime` is what makes the file agree. For the
        # other two the stamp is put back, as `write_metadata` does.
        os.utime(path, (st.st_atime, when if field == 'modified_at' else st.st_mtime))
    photo_id = catalogue.photo_id(path)
    with catalogue._lock:
        catalogue._write_scanned(photo_id, read_metadata(path))
        if not container:
            # Nowhere in the file to keep it, so the catalogue keeps it alone and
            # the panel says so. Written after the refresh, or the refresh would
            # immediately read the unchanged file back over it.
            catalogue.db.execute('UPDATE photo SET %s = ? WHERE id = ?' % field,
                                 (when, photo_id))
        catalogue.db.commit()
    return when


def _exif_bytes_with_raw(path, tags):
    """Like :func:`_exif_bytes_with`, but keyed by ``(ifd, tag name)`` directly."""
    from PIL import Image
    from PIL.ExifTags import Base
    exif = Image.Exif()
    try:
        with Image.open(path) as img:
            exif = img.getexif() or exif
    except Exception:                                           # pragma: no cover
        pass
    sub = exif.get_ifd(Base.ExifOffset.value)
    for (which, name), value in tags.items():
        tag = getattr(Base, name).value
        (sub if which == 'exif' else exif)[tag] = value
        if which == 'exif' and tag in exif:
            exif[tag] = value
    return exif.tobytes()


# --------------------------------------------------------------------------
# Chapter 3 — Deleting photos (p. 49)
# --------------------------------------------------------------------------
#
# "Click Yes to send the photo to the recycle bin." The guide is specific about
# *where* a deleted photo goes, and on this desktop that is the XDG trash
# specification — ``~/.local/share/Trash/files`` with the ``.trashinfo`` beside
# it that makes *Restore* in the file manager work. :func:`trash` above already
# does it for the destructive half of *Remove from the Library*; this is the box
# it was written for. **Nothing here unlinks.**
#
# The order is the opposite of *Remove from the Library*'s, and deliberately:
# that one forgets the rows first because the folder is being forgotten and the
# files are usually staying. Here the file is the thing going, and a row left
# pointing at a file that has gone is **self-healing** — the next rescan removes
# rows whose file is missing, which is `scan_folder`'s last block. A file trashed
# whose row was already deleted, by contrast, has lost its rating and its tags
# for nothing. So: the Trash first, the row second.


class DeleteResult:
    """Where the photos went and how many rows went with them."""

    __slots__ = ('trashed', 'rows', 'missing')

    def __init__(self):
        #: ``(path, path in the Trash)`` per photo actually moved.
        self.trashed = []
        self.rows = 0
        #: Rows whose file had already gone. Their rows still go.
        self.missing = []

    def __len__(self):
        return len(self.trashed) + len(self.missing)

    def __repr__(self):
        return ('<DeleteResult trashed=%d missing=%d rows=%d>'
                % (len(self.trashed), len(self.missing), self.rows))


def delete_photos(catalogue, photos, confirmed=False):
    """The Delete key's *Yes* (p. 49). To the Trash, and out of the Library.

    ``confirmed`` is the dialog, and it defaults to ``False``: this is the one
    gesture in the grid that costs photos, and a caller that has not asked the
    user gets a refusal rather than a deletion. The view's ``delete_selection``
    puts the guide's Yes/No box in front of it with *No* as the default button.
    """
    if not confirmed:
        raise ValueError('deleting photos needs the confirmation (p. 49)')
    result = DeleteResult()
    for photo in ([photos] if isinstance(photos, (str, int)) else list(photos)):
        photo_id = catalogue.photo_id(photo)
        row = catalogue.query('SELECT path FROM photo WHERE id = ?', (photo_id,))[0]
        path = row['path']
        if os.path.exists(path):
            result.trashed.append((path, trash(path)))
        else:
            result.missing.append(path)
        with catalogue._lock:
            catalogue.db.execute('DELETE FROM photo WHERE id = ?', (photo_id,))
            catalogue.db.commit()
        result.rows += 1
        invalidate_thumbnail(path)
    return result


# --------------------------------------------------------------------------
# Chapter 4 — Geo-Tagging (p. 54), which writes the file
# --------------------------------------------------------------------------
#
# The reading half has been here since the first commit: ``read_metadata`` pulls
# GPSLatitude/GPSLongitude out of the EXIF GPS IFD and the scanner writes them
# into ``photo.lat`` / ``photo.lon``, which is why the Library grid has had a 📍
# badge since JAN-849. This section is the *writing* half — placing a photo on
# the map, dragging its pin, and *Delete Geo-Tag* — and it obeys the same rule
# the metadata panel does: **the file is the record.**
#
# That rule is not decoration here. A geo-tag is a fact only the user holds: the
# camera did not know where it was, so nothing in the catalogue can be
# re-derived by a rescan, and a geo-tag that lived only in ``library.sqlite3``
# would be gone with it. It is also the field with the most obvious reason to
# travel — a photo mailed to somebody, or opened in any other viewer, carries
# where it was taken with it or does not.
#
# Three decisions:
#
# 1. **The GPS block is a third IFD, and it is edited rather than replaced.** A
#    camera that wrote a position also wrote GPSVersionID, a timestamp, an
#    altitude and sometimes a satellite count, and a drag of the pin is not a
#    reason to lose any of them. :func:`_exif_bytes_with_gps` reads the existing
#    directory through ``Image.Exif.get_ifd`` and puts four tags into it.
# 2. **Deleting a geo-tag empties the block rather than leaving a blank one.**
#    A GPSLatitude of 0°0′0″ N is the Gulf of Guinea, not "nowhere", and that is
#    exactly the bug that puts a holiday snap on Null Island in every other
#    program that reads the file. *Delete Geo-Tag* removes the four tags and the
#    pointer to the directory that held them.
# 3. **The modification time is put back**, as the metadata panel's writes do
#    and for the same reason: the pixels did not change, so the thumbnail the
#    rest of the desktop has cached is still true.
#
# Degrees arrive as a float — that is what a drag on a map produces and what the
# catalogue stores — and leave as EXIF's three rationals and a hemisphere letter.
# The conversion goes through integer thousandths of a second of arc rather than
# a chain of floating-point multiplications, so a position written and read back
# is the same position to about a centimetre rather than to whatever the last
# rounding left.


class GeoWrite:
    """Where a geo-tag reached, per photo — the same honesty as a metadata write.

    ``written`` are the photos whose own file now carries the position;
    ``skipped`` are the ones whose format has nowhere to put it, and for those
    the catalogue holds it alone. ``cleared`` is the delete half.
    """

    __slots__ = ('written', 'skipped', 'cleared')

    def __init__(self):
        self.written, self.skipped, self.cleared = [], [], []

    def __len__(self):
        return len(self.written) + len(self.skipped)

    def __bool__(self):
        return bool(self.written or self.skipped)

    def __repr__(self):
        return ('<GeoWrite written=%d skipped=%d cleared=%d>'
                % (len(self.written), len(self.skipped), len(self.cleared)))


def _gps_rationals(degrees):
    """One coordinate as EXIF's three rationals: degrees, minutes, seconds.

    Through integer thousandths of a second of arc, so the three values are exact
    rather than a float's best effort and a round trip through
    :func:`_gps_degrees` lands within about a centimetre. The sign is the
    hemisphere letter's business, not these three numbers'.
    """
    from PIL.TiffImagePlugin import IFDRational
    total = int(round(abs(float(degrees)) * 3600000))
    deg, rest = divmod(total, 3600000)
    minutes, thousandths = divmod(rest, 60000)
    return (IFDRational(deg, 1), IFDRational(minutes, 1),
            IFDRational(thousandths, 1000))


def _exif_bytes_with_gps(path, lat, lon):
    """This file's EXIF with the GPS directory written, or emptied for ``None``.

    Like :func:`_exif_bytes_with`, the existing block is read and edited: the
    maker note, the camera's own fields and the dates are not this function's to
    drop. Decision 2 above is the ``else`` branch — the four tags and the pointer
    both go, rather than being set to zero.
    """
    from PIL import Image
    from PIL.ExifTags import GPS, Base
    exif = Image.Exif()
    try:
        with Image.open(path) as img:
            exif = img.getexif() or exif
    except Exception:                                           # pragma: no cover
        pass
    gps = exif.get_ifd(Base.GPSInfo.value)
    if lat is None or lon is None:
        # The version id goes with them: it says which revision of the GPS tag
        # set the position was written against, and there is no position left for
        # it to be about.
        for tag in (GPS.GPSVersionID, GPS.GPSLatitudeRef, GPS.GPSLatitude,
                    GPS.GPSLongitudeRef, GPS.GPSLongitude):
            gps.pop(tag.value, None)
        if not gps:
            # Nothing else in the directory, so the directory goes too. A JPEG
            # left carrying an empty GPS IFD reads as "geo-tagged, somehow" to
            # anything that tests the pointer rather than the tags.
            gps.clear()
            exif.pop(Base.GPSInfo.value, None)
    else:
        gps[GPS.GPSVersionID.value] = b'\x02\x03\x00\x00'
        gps[GPS.GPSLatitudeRef.value] = 'N' if lat >= 0 else 'S'
        gps[GPS.GPSLatitude.value] = _gps_rationals(lat)
        gps[GPS.GPSLongitudeRef.value] = 'E' if lon >= 0 else 'W'
        gps[GPS.GPSLongitude.value] = _gps_rationals(lon)
    return exif.tobytes()


def set_geotag(catalogue, photos, lat, lon):
    """Place one or more photos at ``(lat, lon)``, writing the files. p. 54.

    This is *Place on map* — a drag from the Photos pane — and a pin dragged to a
    new position; both are the same write. ``None, None`` is *Delete Geo-Tag*,
    which :func:`clear_geotag` spells out.

    The file is written first and the row is then **refreshed from it**, so the
    catalogue cannot disagree with the photo: what the Library shows is what
    another program reading the JPEG would show. For a format with nowhere to put
    it the row is written on its own and the photo is reported in ``skipped``.
    """
    if lat is not None or lon is not None:
        if lat is None or lon is None:
            raise ValueError('a geo-tag is a latitude and a longitude, not one')
        lat, lon = float(lat), float(lon)
        # A drag that left the map, or a typed coordinate with the two swapped.
        if not -MAX_LATITUDE <= lat <= MAX_LATITUDE:
            raise ValueError('latitude is −90 to 90, not %r' % (lat,))
        if not -180.0 <= lon <= 180.0:
            raise ValueError('longitude is −180 to 180, not %r' % (lon,))
    out = GeoWrite()
    for photo in ([photos] if isinstance(photos, (str, int)) else list(photos)):
        photo_id = catalogue.photo_id(photo)
        path = catalogue.query('SELECT path FROM photo WHERE id = ?',
                               (photo_id,))[0]['path']
        container = metadata_container(path)
        if container:
            st = os.stat(path)
            exif_bytes = _exif_bytes_with_gps(path, lat, lon)
            if container == 'exif+iptc':
                # A position is EXIF's; IPTC's own location datasets are a city
                # and a country typed by hand, which is a different field.
                _rewrite_jpeg(path, exif_bytes)
            else:
                _resave_with_exif(path, exif_bytes)
            # Decision 3, to the nanosecond: a stamp put back as a float second
            # is a stamp moved, and the thumbnail cache compares whole seconds
            # but an incremental archive compares `st_mtime_ns`.
            os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
            out.written.append(path)
        else:
            out.skipped.append(path)
        with catalogue._lock:
            catalogue._write_scanned(photo_id, read_metadata(path))
            if not container:
                catalogue.db.execute(
                    'UPDATE photo SET lat = ?, lon = ? WHERE id = ?',
                    (lat, lon, photo_id))
            catalogue.db.commit()
        if lat is None:
            out.cleared.append(path)
    return out


def clear_geotag(catalogue, photos):
    """*Delete Geo-Tag* (p. 54) — from the pin's bubble or a thumbnail's menu."""
    return set_geotag(catalogue, photos, None, None)


def geotagged_rows(catalogue):
    """Every photo the map has a pin for, in path order."""
    return catalogue.query(
        'SELECT * FROM photo WHERE lat IS NOT NULL AND lon IS NOT NULL '
        'ORDER BY path')


# --------------------------------------------------------------------------
# Archive the collection — chapter 1's Key Features, p. 6
# --------------------------------------------------------------------------
#
# "Back up your collection to an external drive or other media with a simple
# process for your whole collection, or just new photos added since your last
# back up." Nothing in ``paint.py`` writes anything anywhere but the file you
# saved, so all of this is new, and two decisions carry it:
#
# 1. **The catalogue narrows; the destination decides.** ``photo.added_at`` says
#    what arrived since the last complete run, which is the guide's own wording
#    ("new photos added since your last back up") and keeps an incremental run
#    from reading twenty thousand files it has already copied. What is then
#    actually copied is decided by comparing each candidate with the copy at the
#    destination, so a watermark that is too old costs a ``stat`` and never a
#    wrong answer — which is what makes it safe for an interrupted or holed run
#    to leave the watermark where it was. What an incremental run cannot do is
#    notice a copy deleted off the drive *before* the watermark; that is the
#    whole-collection run, and it is the other half of the guide's sentence.
# 2. **It says what it did not do.** A photo whose file has gone, and a copy that
#    could not be written, are counted and named rather than folded into a total
#    — and a run with either does not become the next watermark.

class ArchiveResult:
    """What one archive run did, and what it could not do.

    ``copied`` and ``skipped`` are counts because a backup of twenty thousand
    photos is twenty thousand uninteresting lines; ``missing`` and ``failed``
    are lists because those are the ones somebody has to look at. ``failed``
    holds ``(path, reason)``.
    """

    __slots__ = ('considered', 'copied', 'copied_bytes', 'skipped',
                 'missing', 'failed', 'interrupted', 'dest', 'at')

    def __init__(self, dest=None, at=None):
        self.dest = dest
        self.at = at
        self.considered = 0
        self.copied = 0
        self.copied_bytes = 0
        self.skipped = 0
        self.missing = []
        self.failed = []
        self.interrupted = False

    @property
    def complete(self):
        """Did this run see the whole collection and get everything it wanted?

        Only a complete run is a watermark. An interrupted one has not finished
        looking; one that failed to write a copy has a hole in it, and the next
        run has to be given the chance to fill it.
        """
        return not self.interrupted and not self.failed

    def __repr__(self):
        return ('ArchiveResult(considered=%d, copied=%d, bytes=%d, skipped=%d, '
                'missing=%d, failed=%d, interrupted=%r)'
                % (self.considered, self.copied, self.copied_bytes, self.skipped,
                   len(self.missing), len(self.failed), self.interrupted))


def archive_target(dest, path):
    """Where *path* lands under *dest*: the same absolute path, mirrored.

    ``/home/jan/Pictures/2013/harbour.jpg`` becomes
    ``<dest>/home/jan/Pictures/2013/harbour.jpg``. Two watched folders called
    ``Photos`` on different drives are a real thing and a flattened archive
    would have one overwrite the other; mirroring the absolute path is the one
    layout that cannot collide, and it makes restoring a copy back rather than a
    puzzle. It is what ``rsync -R`` writes, for the same reason.
    """
    drive, rest = os.path.splitdrive(os.path.abspath(path))
    return os.path.join(os.path.abspath(dest), rest.lstrip('/\\'))


#: How far two modification times may be apart and still be the same file. The
#: guide's destination is "an external drive or other media", and a great deal of
#: removable media is still FAT-formatted, where a timestamp is stored to the
#: nearest two seconds — so an exact compare would re-copy the entire collection
#: on every run, for ever. This is ``rsync --modify-window=2``, and it exists for
#: exactly this reason.
ARCHIVE_MODIFY_WINDOW = 2.0


def _is_current_copy(source_stat, target):
    """Is the copy at *target* this file, unchanged? Size and mtime, as elsewhere.

    The same pair the scanner compares against the catalogue, deliberately: a
    backup that re-reads a 40 MB raw because a byte-for-byte compare is purer is
    a backup nobody runs twice.
    """
    try:
        st = os.stat(target)
    except OSError:
        return False
    return (st.st_size == source_stat.st_size
            and abs(st.st_mtime - source_stat.st_mtime) <= ARCHIVE_MODIFY_WINDOW)


def archive(catalogue, dest, incremental=True, should_stop=None, progress=None):
    """Copy the collection to an external drive or other media. Guide p. 6.

    With *incremental* true — "just new photos added since your last back up" —
    only photos that joined the Library after the last **complete** run to this
    same *dest* are considered. A different drive has its own history, so its
    first run copies everything even if another drive was backed up this morning;
    that is the point of keeping the run against a destination rather than a date
    against the catalogue.

    *should_stop* is asked between every photo, for the reason the scanner has
    one: this runs on :class:`ScanPool`, the pool is joined when the window
    closes, and a backup that keeps writing to a drive after the app has gone is
    the forum's t269 with worse consequences. An interrupted run keeps every
    copy it finished — they are correct, and the next run will skip them — but
    does not become the watermark.

    ``shutil.copy2`` and not ``copy``: the modification time has to survive, or
    the next run cannot tell its own copy from a stale one.
    """
    at = time.time()
    result = ArchiveResult(dest=os.path.abspath(dest), at=at)
    since = None
    if incremental:
        last = catalogue.last_archive(dest)
        since = last['at'] if last else None

    if since is None:
        rows = catalogue.query('SELECT path FROM photo ORDER BY path')
    else:
        # IS NULL as well: a row written by schema 1 has no added_at, and a
        # photo of unknown vintage belongs in the backup rather than out of it.
        rows = catalogue.query(
            'SELECT path FROM photo WHERE added_at > ? OR added_at IS NULL '
            'ORDER BY path', (since,))

    for row in rows:
        if should_stop is not None and should_stop():
            result.interrupted = True
            break
        path = row['path']
        result.considered += 1
        try:
            st = os.stat(path)
        except OSError:
            # The catalogue is a cache of the disk and this corner of it is out
            # of date. Not an error — the next rescan drops the row — but not
            # something to count as backed up either.
            result.missing.append(path)
            continue
        target = archive_target(dest, path)
        if _is_current_copy(st, target):
            result.skipped += 1
            continue
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(path, target)
        except OSError as exc:
            result.failed.append((path, str(exc)))
            continue
        result.copied += 1
        result.copied_bytes += st.st_size
        if progress:
            progress(result)

    catalogue.record_archive_run(dest, at, result.copied, result.copied_bytes,
                                 result.complete)
    return result


# --------------------------------------------------------------------------
# The lifelong edit history, and developing without overwriting — p. 6
# --------------------------------------------------------------------------
#
# "Make as many changes as you like without original photos being overwritten.
# All edits are permanently available in a History, beyond your current editing
# session." Both halves are promises this app did not previously keep: the
# editor's History dock is per-session undo over one open document, and its
# adjustment layers are non-destructive *within* that document. Neither survives
# the file being closed, and an organiser that develops photos where they lie
# needs something that does.
#
# So the history is the ``edit`` table, and developing writes a **new file**.
# Not "writes the original carefully", not "writes it unless you say otherwise":
# :func:`develop` has no code path that opens the original for writing, and the
# register's case hashes the bytes either side to say so.

#: What :func:`develop` can do to a photo. Pillow and not ``paint.py``'s own
#: adjustments, because part 5 of the design note forbids this module from
#: importing Qt — and because the organiser's develop is the quick pass the
#: guide's chapter 6 describes, with *Edit in PhotoPlus* (the mode switch) there
#: for everything else.
DEVELOPMENTS = ('brightness', 'contrast', 'colour', 'sharpness',
                'greyscale', 'rotate')

#: What goes between the stem and the suffix of a developed copy.
DEVELOPED_SUFFIX = '-edited'


class DevelopResult:
    """The new file, its catalogue row, and the line it added to the History."""

    __slots__ = ('path', 'photo_id', 'source', 'edit_id')

    def __init__(self, path, photo_id, source, edit_id):
        self.path = path
        self.photo_id = photo_id
        self.source = source
        self.edit_id = edit_id

    def __repr__(self):
        return 'DevelopResult(path=%r, from=%r)' % (self.path, self.source)


def _apply_development(img, kind, params):
    """One adjustment, on a Pillow image. Returns the new image."""
    from PIL import ImageEnhance, ImageOps
    if img.mode == 'P':
        img = img.convert('RGBA' if 'transparency' in img.info else 'RGB')
    if kind == 'greyscale':
        return ImageOps.grayscale(img)
    if kind == 'rotate':
        return img.rotate(float(params.get('degrees', 90)), expand=True)
    enhancer = {'brightness': ImageEnhance.Brightness,
                'contrast': ImageEnhance.Contrast,
                'colour': ImageEnhance.Color,
                'sharpness': ImageEnhance.Sharpness}[kind]
    return enhancer(img).enhance(float(params.get('amount', 1.0)))


def develop(catalogue, path, kind, params=None, dest=None, at=None):
    """Develop a photo into a **new** file, and write the edit into the History.

    *dest* is the directory the copy goes in, defaulting to the original's own —
    which is where an organiser working in place would put it. The name is the
    original's stem plus :data:`DEVELOPED_SUFFIX`, and :func:`_free_name` gives
    the second development of the same photo a ``-1`` rather than letting it
    stand on the first.

    Three things guard the promise, in the order they fire:

    * the target is refused if it is the original, by path and by inode, so no
      combination of *dest* and an already-``-edited`` name can land back on it;
    * the new image is written to a temporary file in the destination directory
      and then :func:`os.replace`-d into place, so a full disk or a crash leaves
      either the old file or the new one and never half of either;
    * the edit is recorded against **the original's** row, because "all edits
      are permanently available in a History" is a promise about the photo you
      edited, not about the copy that came out.

    Returns a :class:`DevelopResult`. Raises ``ValueError`` for a *kind* this
    does not do, and ``RuntimeError`` if Pillow is absent — the organiser does
    not pretend to have developed a photo it could not open.
    """
    if kind not in DEVELOPMENTS:
        raise ValueError('not something this develops: %r (try %s)'
                         % (kind, ', '.join(DEVELOPMENTS)))
    try:
        from PIL import Image
    except ImportError:                                         # pragma: no cover
        raise RuntimeError('developing a photo needs Pillow, which is missing')

    source = os.path.abspath(path)
    photo_id = catalogue.photo_id(source)
    params = dict(params or {})
    directory = os.path.abspath(dest) if dest else os.path.dirname(source)
    os.makedirs(directory, exist_ok=True)
    stem, suffix = os.path.splitext(os.path.basename(source))
    target = _free_name(directory, stem + DEVELOPED_SUFFIX + suffix)
    if os.path.abspath(target) == source or (
            os.path.exists(target) and os.path.samefile(target, source)):
        raise ValueError('developing would overwrite the original: %s' % source)

    with Image.open(source) as img:
        exif = img.info.get('exif')
        # The format comes from the file Pillow just read, not from the name it
        # is about to be written under: the write goes to a ``.part`` first, and
        # Pillow would have no idea what a ``.part`` is.
        fmt = img.format
        developed = _apply_development(img, kind, params)
    # A temporary beside the target, not in /tmp: os.replace is only atomic
    # within one filesystem, and the whole point of it here is that the
    # destination directory never holds a half-written photo.
    scratch = target + '.part'
    try:
        developed.save(scratch, format=fmt, **({'exif': exif} if exif else {}))
        os.replace(scratch, target)
    finally:
        if os.path.exists(scratch):
            os.remove(scratch)

    developed_id = catalogue.add_photo(target)
    edit_id = catalogue.record_edit(photo_id, kind, params=params,
                                    result=target, at=at)
    return DevelopResult(target, developed_id, source, edit_id)


# --------------------------------------------------------------------------
# Sharing — chapter 7, pp. 95-116, without the window on it
# --------------------------------------------------------------------------
#
# "Sharing your photos takes place from a single Share dialog" (p. 97), and the
# dialog's own order is the thing to get right: it asks **what** before it asks
# **how**. Every one of the guide's methods repeats the same step 4 — *Select an
# Items to Export / Print / Email option*, with the same three answers — and only
# then reshapes itself for the method. So the "what" is one function here
# (:func:`share_items`) and not a copy inside each method's pane, which is the
# shape section **I**'s existing export and print paths do not have: they share
# the open document and never ask.
#
# What is in this half: the question, the watermarker, the resize-and-quality
# pass that writes the shared copy, and the two halves of the email hand-off.
# What is not: the dialog, which is Qt and sits with the other widgets at the
# foot of the file.

#: The guide's sharing methods (p. 97), as ``(key, label, verb)`` — the verb is
#: what the bottom-right button says, which p. 100 is explicit about ("click
#: Export, Print, Email, or Upload"). *Upload* is absent on purpose and not by
#: omission: ``L-41``-``L-43`` of the register decline Facebook, Flickr and
#: Dropbox on their 2013 APIs, and an Upload button that could only ever put up
#: an apology is worse than a dialog that offers three things it can do.
SHARE_METHODS = (
    ('export', 'Export Images', 'Export'),
    ('print', 'Print', 'Print'),
    ('email', 'Email', 'Email'),
)

#: *Choosing items for sharing* (p. 98): "the currently selected photos, all
#: photos in a previously created album, or photos in a Quick album".
SHARE_SCOPES = (
    ('selection', 'Selection'),
    ('quick', 'Quick Album'),
    ('album', 'Album'),
)


def share_items(catalogue, scope='selection', selection=(), album=None):
    """Which photos a share acts on — p. 98's question, answered once.

    *scope* is one of :data:`SHARE_SCOPES`' keys. ``'selection'`` takes the
    paths the grid handed in and asks the catalogue nothing; ``'quick'`` and
    ``'album'`` ask it, so a Quick album filled in another session shares
    correctly on a grid with nothing selected at all.

    Returns a list of paths in the order the guide's own preview pane shows them
    — the selection in the order it was given, an album in path order, which is
    what :meth:`Catalogue.album_photos` already returns. Paths that are no
    longer on the disk are dropped, because a share is about to open each of
    them and a missing file is not an error worth refusing the other nine for.
    """
    if scope == 'selection':
        paths = [os.path.abspath(p) for p in selection]
    elif scope == 'quick':
        paths = [r['path'] for r in catalogue.album_photos(catalogue.quick_album())]
    elif scope == 'album':
        if album is None:
            return []
        row = catalogue.album(album)
        if row is None:
            return []
        paths = [r['path'] for r in catalogue.album_photos(row['id'])]
    else:
        raise ValueError('no such sharing scope: %r (try %s)'
                         % (scope, ', '.join(k for k, _ in SHARE_SCOPES)))
    return [p for p in paths if os.path.isfile(p)]


# -- Watermarking photos, p. 112 -------------------------------------------
#
# WEBcreator has one of these already — ``apply_watermark`` in
# ``apps/webcreator/webcreator.py``, the one JAN-677 found a refactor had
# silently dropped and put back — and the card asks that it be read before a
# second is written. It was. This is a **port of its shape rather than a second
# design**: the same promise that the input image is never mutated and a new one
# comes back, the same corner/centre/tile positions, the same opacity-and-scale
# pair, the same "skip anything too small to be a photograph" guard.
#
# What could not be reused is the mechanism. WEBcreator's is ``QImage`` and
# ``QPainter`` and resolves its logo out of ``site['assets']``; part 5 of
# ``docs/ORGANISER-DESIGN.md`` forbids this module from importing Qt at module
# scope, and each app in the collection is self-contained, so there is no import
# that would reach it. Pillow is what every other pixel in this file goes
# through, and it is what the watermark goes through too.
#
# The guide's own shape sits on top of that: a **Presets** tab of ready
# watermarks chosen at share time (p. 113), a **Custom** tab that adds several at
# once out of a *Watermarks available* list (p. 114), and **placeholders** so a
# preset can carry your own text (p. 114's note, and p. 115's "it therefore makes
# sense to change the watermark to reflect your own details").

#: Only stamp something big enough to be a photograph. WEBcreator's number, for
#: WEBcreator's reason: a 48 px icon with "CONFIDENTIAL" across it is not a
#: protected photo, it is a ruined button.
WATERMARK_MIN = 200

#: Where a stamp sits, as ``(key, label)``. The five corners-and-middle of
#: WEBcreator's ``_wm_xy`` plus its tile, which is the one the guide's repeating
#: cross preset needs.
WATERMARK_POSITIONS = (
    ('tl', 'Top left'), ('tr', 'Top right'), ('bl', 'Bottom left'),
    ('br', 'Bottom right'), ('centre', 'Centre'), ('tile', 'Tiled'),
)

#: What a placeholder stands for, and what it stands for when nobody has said.
#: ``My Company`` and the year are the guide's own defaults, named on p. 115 —
#: "your previewed photo will show a watermark displaying 'My Company' and the
#: year. It therefore makes sense to change the watermark to reflect your own
#: details!" — which is exactly the sentence this table is here to make true.
WATERMARK_DEFAULTS = {
    'company': 'My Company',
    'author': '',
    'title': '',
}

#: The placeholders a preset's text may carry, in the square-bracket form the
#: Text field shows them in. ``[year]`` and ``[date]`` are answered from the
#: clock rather than from the table above, because a year somebody typed last
#: January is a year that is now wrong.
WATERMARK_PLACEHOLDERS = ('company', 'author', 'title', 'year', 'date', 'filename')

#: The *Watermarks available* list (p. 114). Each is a plain dict so a user's
#: own — built from one of these, p. 115 step 4 — is the same kind of thing with
#: no class to subclass. ``text`` carries placeholders; ``mark`` is a drawn
#: glyph for the two the guide shows as a shape rather than as words ("some
#: watermarks will show as a cross, show a padlock symbol, or display the text
#: 'CONFIDENTIAL'").
WATERMARK_PRESETS = (
    {'name': 'Watermarked', 'text': 'Watermarked [year]', 'pos': 'br',
     'opacity': 55, 'scale': 25, 'colour': (255, 255, 255)},
    {'name': 'Company Name', 'text': '[company] [year]', 'pos': 'br',
     'opacity': 55, 'scale': 25, 'colour': (255, 255, 255)},
    {'name': 'Copyright', 'text': '© [year] [company]', 'pos': 'bl',
     'opacity': 70, 'scale': 20, 'colour': (255, 255, 255)},
    {'name': 'CONFIDENTIAL', 'text': 'CONFIDENTIAL', 'pos': 'centre',
     'opacity': 40, 'scale': 45, 'colour': (255, 60, 60)},
    {'name': 'Cross', 'mark': 'cross', 'pos': 'tile',
     'opacity': 25, 'scale': 30, 'colour': (255, 255, 255)},
    {'name': 'Padlock', 'mark': 'padlock', 'pos': 'tr',
     'opacity': 60, 'scale': 15, 'colour': (255, 255, 255)},
)


def watermarks_available():
    """The *Watermarks available* list, by name, in the guide's own order."""
    return tuple(w['name'] for w in WATERMARK_PRESETS)


def watermark_preset(name):
    """One preset by name, as a fresh dict the caller may edit.

    A copy and not the table's own row: p. 115 step 5 is the user replacing the
    placeholder text in a preset they selected, and a dialog that handed out the
    module constant would have the next share carry the last user's company.
    """
    for w in WATERMARK_PRESETS:
        if w['name'] == name:
            return dict(w)
    raise ValueError('no such watermark: %r (try %s)'
                     % (name, ', '.join(watermarks_available())))


def expand_placeholders(text, values=None, when=None, path=None):
    """Put the user's own details into a preset's text (p. 114).

    ``[company]``, ``[author]`` and ``[title]`` come out of *values*, falling
    back to :data:`WATERMARK_DEFAULTS`; ``[year]`` and ``[date]`` come off the
    clock; ``[filename]`` off the photo being stamped. An unknown placeholder is
    **left exactly as it was written** rather than emptied — a watermark reading
    ``[copyrite]`` is a typo somebody can see and fix, and one reading nothing at
    all is a watermark that silently stopped protecting the photo.
    """
    if not text:
        return ''
    stamp = time.localtime(when) if when is not None else time.localtime()
    table = dict(WATERMARK_DEFAULTS)
    table.update({k: v for k, v in (values or {}).items() if v is not None})
    table['year'] = time.strftime('%Y', stamp)
    table['date'] = time.strftime('%d %B %Y', stamp)
    table['filename'] = os.path.basename(path) if path else ''

    def one(match):
        key = match.group(1).strip().lower()
        if key in table:
            return str(table[key])
        return match.group(0)

    return re.sub(r'\[([^\[\]]*)\]', one, text)


def watermark_applies(image):
    """True only for something content-sized — WEBcreator's size guard, kept."""
    return bool(image is not None
                and min(image.size) >= WATERMARK_MIN)


def _watermark_xy(pos, box_w, box_h, mark_w, mark_h, margin):
    """Top-left pixel for a ``mark_w`` x ``mark_h`` stamp in corner/centre *pos*.

    WEBcreator's ``_wm_xy``, spelled out rather than nested into one expression:
    it is the piece a reader of either app comes to this function to check.
    """
    if pos in ('tl', 'bl'):
        x = margin
    elif pos in ('tr', 'br'):
        x = box_w - mark_w - margin
    else:
        x = (box_w - mark_w) // 2
    if pos in ('tl', 'tr'):
        y = margin
    elif pos in ('bl', 'br'):
        y = box_h - mark_h - margin
    else:
        y = (box_h - mark_h) // 2
    return max(0, int(x)), max(0, int(y))


def _watermark_font(px):
    """A font of roughly *px* pixels, out of the fonts this app already ships.

    ``apps/paint/fonts`` is installed beside ``paint.py`` and already carries
    the typefaces the text tool offers, so a watermark needs no font of its own
    and no fontconfig lookup that could come back with nothing. Pillow's
    built-in bitmap font is the fallback, which draws small but draws.
    """
    from PIL import ImageFont
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts')
    for name in ('Anton.ttf', 'ArchivoBlack.ttf', 'AlegreyaSansSC-Regular.ttf'):
        candidate = os.path.join(here, name)
        if os.path.isfile(candidate):
            try:
                return ImageFont.truetype(candidate, max(8, int(px)))
            except Exception:                                   # pragma: no cover
                break
    try:
        return ImageFont.load_default(max(8, int(px)))
    except TypeError:                                           # pragma: no cover
        return ImageFont.load_default()


def _draw_mark(draw, kind, box, colour, width):
    """The two watermarks the guide draws as a shape and not as words."""
    x, y, w, h = box
    if kind == 'cross':
        draw.line((x, y, x + w, y + h), fill=colour, width=width)
        draw.line((x + w, y, x, y + h), fill=colour, width=width)
        return
    # A padlock: a body, and a shackle over it.
    body = (x, int(y + h * 0.45), x + w, y + h)
    draw.rectangle(body, outline=colour, width=width)
    draw.arc((int(x + w * 0.2), y, int(x + w * 0.8), int(y + h * 0.7)),
             start=180, end=360, fill=colour, width=width)


def _stamp_size(watermark, box_w, box_h, text, font=None):
    """How big one stamp is, before it is placed. ``(w, h, font)``."""
    scale = max(1, min(100, int(watermark.get('scale', 25)))) / 100.0
    if watermark.get('mark'):
        side = max(8, int(min(box_w, box_h) * scale * 0.6))
        return side, side, None
    # The font height scales with the photo, exactly as WEBcreator's does, so
    # the same preset reads the same on a phone snap and on a 24 megapixel file.
    px = max(10, int(min(box_w, box_h) * (0.015 + scale * 0.12)))
    font = font or _watermark_font(px)
    left, top, right, bottom = font.getbbox(text or ' ')
    return max(1, right - left), max(1, bottom - top), font


def apply_watermark(image, watermark, values=None, when=None, path=None):
    """Composite one watermark onto a **copy** of a Pillow *image*.

    The input is never mutated — the promise WEBcreator's version makes and the
    reason both of them convert before they draw. Returns the new image; returns
    the input unchanged when the photo is too small to be worth stamping
    (:func:`watermark_applies`) or the watermark has nothing to draw.
    """
    from PIL import Image, ImageDraw
    if image is None or not watermark:
        return image
    if not watermark_applies(image):
        return image
    text = expand_placeholders(watermark.get('text'), values, when, path)
    if not text and not watermark.get('mark'):
        return image

    out = image.convert('RGBA')
    box_w, box_h = out.size
    margin = max(8, int(min(box_w, box_h) * 0.03))
    alpha = int(round(max(0, min(100, int(watermark.get('opacity', 55)))) * 2.55))
    colour = tuple(watermark.get('colour', (255, 255, 255))) + (alpha,)
    width = max(1, int(min(box_w, box_h) * 0.004))
    mark_w, mark_h, font = _stamp_size(watermark, box_w, box_h, text)
    # Drawn on a transparent layer and alpha-composited rather than straight onto
    # the photo: a tiled stamp overlaps itself at the edges, and painting with a
    # translucent ink twice over makes those overlaps darker than the rest.
    layer = Image.new('RGBA', out.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    pos = watermark.get('pos', 'br')
    if pos == 'tile':
        step_x, step_y = mark_w + margin * 2, mark_h + margin * 2
        for y in range(margin, box_h, step_y):
            for x in range(margin, box_w, step_x):
                _place(draw, watermark, (x, y, mark_w, mark_h), text, font,
                       colour, width)
    else:
        x, y = _watermark_xy(pos, box_w, box_h, mark_w, mark_h, margin)
        _place(draw, watermark, (x, y, mark_w, mark_h), text, font, colour, width)
    out.alpha_composite(layer)
    if image.mode == 'RGBA':
        return out
    # Back to the mode it came in as, except for a palette: quantising a
    # watermark back into 256 colours is how a stamp turns into a stain, so a
    # GIF's shared copy comes out as RGB and is saved as one.
    return out.convert('RGB' if image.mode in ('P', 'L', '1') else image.mode)


def _place(draw, watermark, box, text, font, colour, width):
    if watermark.get('mark'):
        _draw_mark(draw, watermark['mark'], box, colour, width)
    else:
        # ``anchor='lt'`` and the bbox's own offset, so the box measured by
        # ``_stamp_size`` is the box the glyphs land in -- a descender hanging
        # off the bottom of a corner stamp is the tell that it was not.
        left, top, _right, _bottom = font.getbbox(text or ' ')
        draw.text((box[0] - left, box[1] - top), text, font=font, fill=colour)


def apply_watermarks(image, watermarks=(), values=None, when=None, path=None):
    """The *Watermarks used* list (p. 116) — several, in order, onto one copy.

    The Custom tab's whole point: "select it in the Watermarks available list
    and then click Add", several times over. Each is composited onto the result
    of the one before, so a tiled cross under a corner padlock is both.
    """
    out = image
    for watermark in watermarks or ():
        if isinstance(watermark, str):
            watermark = watermark_preset(watermark)
        out = apply_watermark(out, watermark, values, when, path)
    return out


# -- Writing the shared copy, pp. 99-101 ------------------------------------

#: The preset thumbnails (p. 99), per method. The guide's own table says what
#: each method's presets vary: Export is "photo quality options, metadata
#: control, watermark options", Email is "photo size options, photo quality
#: options, compression and watermark options". So a preset is a long edge, a
#: quality, whether the metadata rides along, and which watermark — which is
#: four fields and not a class.
#:
#: ``long_edge`` of 0 means "leave the photo the size it is".
SHARE_PRESETS = {
    'export': (
        {'key': 'original', 'label': 'Original size, best quality',
         'long_edge': 0, 'quality': 95, 'metadata': True, 'watermark': None},
        {'key': 'large', 'label': 'Large — 2048 px',
         'long_edge': 2048, 'quality': 90, 'metadata': True, 'watermark': None},
        {'key': 'watermarked', 'label': 'Watermarked',
         'long_edge': 2048, 'quality': 90, 'metadata': True,
         'watermark': 'Watermarked'},
        {'key': 'company', 'label': 'Company Name',
         'long_edge': 2048, 'quality': 90, 'metadata': True,
         'watermark': 'Company Name'},
    ),
    'email': (
        {'key': 'small', 'label': 'Small — 800 px',
         'long_edge': 800, 'quality': 80, 'metadata': False, 'watermark': None},
        {'key': 'medium', 'label': 'Medium — 1600 px',
         'long_edge': 1600, 'quality': 85, 'metadata': False, 'watermark': None},
        {'key': 'confidential', 'label': 'Confidential',
         'long_edge': 1600, 'quality': 85, 'metadata': False,
         'watermark': 'CONFIDENTIAL'},
    ),
    # Print's presets are layouts and not file sizes -- "multi-picture layouts
    # (using various paper sizes) ... and contact sheets" (p. 99) -- so they
    # name a mode of ``paint.py``'s print engine and carry no quality at all.
    # The watermark still rides along, because a contact sheet of somebody
    # else's photographs is exactly what a watermark is for.
    'print': (
        {'key': 'single', 'label': 'One photo per sheet',
         'mode': 'single', 'cols': 1, 'rows': 1, 'watermark': None},
        {'key': 'layout', 'label': 'Multi-picture layout — 2 × 2',
         'mode': 'layout', 'cols': 2, 'rows': 2, 'watermark': None},
        {'key': 'contact', 'label': 'Contact sheet — 4 × 5',
         'mode': 'contact', 'cols': 4, 'rows': 5, 'watermark': None},
    ),
}

#: Where exported copies go when nobody has said otherwise. "Your photos will
#: automatically be saved to the default pictures location on your computer"
#: (p. 101 step 5), and the Share dialog shows it with a Browse beside it.
SHARE_SUFFIX = '-shared'


def share_presets(method):
    """The preset thumbnails this method offers, as fresh dicts."""
    return tuple(dict(p) for p in SHARE_PRESETS.get(method, ()))


def share_preset(method, key):
    for preset in SHARE_PRESETS.get(method, ()):
        if preset['key'] == key:
            return dict(preset)
    raise ValueError('no %s preset called %r (try %s)'
                     % (method, key, ', '.join(p['key'] for p in SHARE_PRESETS.get(method, ()))))


def default_share_dir():
    """``~/Pictures`` if the desktop has one, else the home directory."""
    pictures = os.path.expanduser('~/Pictures')
    return pictures if os.path.isdir(pictures) else os.path.expanduser('~')


class ShareResult:
    """What a share wrote, and what it could not. Both, always.

    ``copies`` are the files that landed, in the order the items were shared;
    ``skipped`` is ``(path, reason)`` for each one that did not, so a share of
    forty photos that could open thirty-nine says which the fortieth was rather
    than reporting forty.
    """

    __slots__ = ('method', 'dest', 'copies', 'skipped', 'watermarked')

    def __init__(self, method, dest, copies, skipped=(), watermarked=0):
        self.method = method
        self.dest = dest
        self.copies = list(copies)
        self.skipped = list(skipped)
        self.watermarked = int(watermarked)

    def __len__(self):
        return len(self.copies)

    def __repr__(self):
        return ('ShareResult(method=%r, copies=%d, skipped=%d, watermarked=%d)'
                % (self.method, len(self.copies), len(self.skipped), self.watermarked))


def _fit_long_edge(image, long_edge):
    from PIL import Image
    if not long_edge or max(image.size) <= long_edge:
        return image
    scale = float(long_edge) / max(image.size)
    return image.resize((max(1, int(round(image.width * scale))),
                        max(1, int(round(image.height * scale)))),
                       Image.LANCZOS)


def share_export(paths, dest=None, preset=None, watermarks=(), values=None,
                 method='export', when=None):
    """Write the shared **copy** of each photo. The original is never opened
    for writing, and the register's case hashes its bytes to say so.

    That is the one sentence p. 112 and p. 100 both turn on — "exporting leaves
    your original file intact", and a watermark that reached the original would
    be a watermark Jan could not take off. So this function has no code path
    that writes *path*: it reads, it resizes, it stamps, and it writes a new
    name in *dest*, which defaults to the pictures folder and not to the
    original's own directory.

    *watermarks* is the Custom tab's used-list, on top of whichever the preset
    names; a preset's own is applied first, as the dialog stacks them.
    """
    from PIL import Image
    preset = dict(preset or {})
    dest = os.path.abspath(dest or default_share_dir())
    os.makedirs(dest, exist_ok=True)
    marks = []
    if preset.get('watermark'):
        marks.append(preset['watermark'])
    marks.extend(watermarks or ())

    copies, skipped, stamped = [], [], 0
    for path in paths:
        source = os.path.abspath(path)
        stem, suffix = os.path.splitext(os.path.basename(source))
        target = _free_name(dest, stem + SHARE_SUFFIX + (suffix or '.jpg'))
        if os.path.abspath(target) == source or (
                os.path.exists(target) and os.path.samefile(target, source)):
            skipped.append((source, 'the shared copy would be the original'))
            continue
        try:
            with Image.open(source) as img:
                img.load()
                fmt = img.format or 'JPEG'
                exif = img.info.get('exif') if preset.get('metadata', True) else None
                shared = _fit_long_edge(img, preset.get('long_edge'))
                if shared is img:
                    shared = img.copy()
        except Exception as why:
            skipped.append((source, str(why) or why.__class__.__name__))
            continue
        marked = apply_watermarks(shared, marks, values, when, source)
        if marked is not shared:
            stamped += 1
        if fmt in ('JPEG', 'JPG') and marked.mode != 'RGB':
            marked = marked.convert('RGB')
        kw = {}
        if preset.get('quality') and fmt in ('JPEG', 'WEBP'):
            kw['quality'] = int(preset['quality'])
        if exif:
            kw['exif'] = exif
        # ``.part`` then ``os.replace``, as ``develop`` does: a full disk leaves
        # either nothing or a whole photo, never half of one.
        scratch = target + '.part'
        try:
            marked.save(scratch, format=fmt, **kw)
            os.replace(scratch, target)
        finally:
            if os.path.exists(scratch):
                os.remove(scratch)
        copies.append(target)
    return ShareResult(method, dest, copies, skipped, stamped)


# -- Using email, p. 103 ----------------------------------------------------
#
# "PhotoStack uses your default email client to send photos" and attaches the
# files to a new message. On Linux that is ``xdg-email --attach``, out of the
# same ``xdg-utils`` this collection already leans on for ``xdg-mime`` and
# ``xdg-open`` -- which makes this the only one of chapter 7's four hand-offs
# whose 2013 mechanism still works as written. The other half of p. 103 step 5,
# *Save to folder*, needs no mail program at all and is the answer on a machine
# with none.

#: The program that opens the user's own mail client. One name, in one place,
#: because the register's case patches the runner and not the string.
EMAIL_PROGRAM = 'xdg-email'


class EmailResult:
    """Whether the mail program was reached, and with what."""

    __slots__ = ('argv', 'attached', 'ok', 'reason')

    def __init__(self, argv, attached, ok, reason=''):
        self.argv = list(argv)
        self.attached = list(attached)
        self.ok = bool(ok)
        self.reason = reason

    def __repr__(self):
        return 'EmailResult(ok=%r, attached=%d)' % (self.ok, len(self.attached))


def email_available():
    """True when ``xdg-email`` is on the PATH. Asked rather than assumed: the
    dialog greys *Attach to new email message* out and leaves *Save to folder*
    live, which is the honest shape of a machine with no mail client."""
    return shutil.which(EMAIL_PROGRAM) is not None


def email_photos(paths, subject=None, body=None, to=None, runner=None):
    """Attach *paths* to a new message in the user's own mail program (p. 103).

    One ``--attach`` per file, which is what ``xdg-email`` takes and is why this
    is a list and not a comma-joined string: a photograph called
    ``holiday, 2013.jpg`` is a file and not two.

    *runner* is ``subprocess.run`` by default and is the seam the register's
    case uses — opening Jan's mail client during a test run is not evidence of
    anything and is extremely rude.
    """
    attach = [os.path.abspath(p) for p in paths if os.path.isfile(p)]
    argv = [EMAIL_PROGRAM]
    if subject:
        argv += ['--subject', str(subject)]
    if body:
        argv += ['--body', str(body)]
    for path in attach:
        argv += ['--attach', path]
    if to:
        argv.append(str(to))
    if not attach:
        return EmailResult(argv, attach, False, 'nothing to attach')
    if runner is None:
        if not email_available():
            return EmailResult(argv, attach, False,
                               '%s is not installed' % EMAIL_PROGRAM)
        import subprocess
        runner = subprocess.run
    try:
        completed = runner(argv, check=False)
    except Exception as why:                                    # pragma: no cover
        return EmailResult(argv, attach, False, str(why))
    code = getattr(completed, 'returncode', 0)
    return EmailResult(argv, attach, code == 0,
                       '' if code == 0 else '%s exited %s' % (EMAIL_PROGRAM, code))


def save_to_folder(paths, dest):
    """p. 103 step 5's other half: the attachments, in a folder, for later.

    A copy and not a move, and into a destination of its own, so the offline
    half of the email path is as safe as the online one — the Library's photos
    stay exactly where they are.
    """
    dest = os.path.abspath(dest)
    os.makedirs(dest, exist_ok=True)
    copies, skipped = [], []
    for path in paths:
        source = os.path.abspath(path)
        if not os.path.isfile(source):
            skipped.append((source, 'not on the disk'))
            continue
        target = _free_name(dest, os.path.basename(source))
        if os.path.abspath(target) == source:
            skipped.append((source, 'the copy would be the original'))
            continue
        shutil.copy2(source, target)
        copies.append(target)
    return ShareResult('email', dest, copies, skipped)


# -- Creating slideshows, p. 112 -------------------------------------------
#
# "All or selected photos ... presented in a simple ready-to-go slideshow. With
# an attractive panning transition between each photo." The window half is at
# the foot of this file with the other widgets; the pan is arithmetic and lives
# here, where it can be measured without a screen.

#: How long one photo is held, in seconds. The guide gives no number; this is
#: slow enough to look at a photograph and fast enough that a selection of
#: twenty is not an evening.
SLIDE_SECONDS = 5.0

#: How far in the pan zooms. 1.0 would be no pan at all; much more than this and
#: a 2 megapixel photo visibly softens as it is enlarged past its own pixels.
SLIDE_ZOOM = 1.18


def pan_source_rect(img_w, img_h, box_w, box_h, t, zoom=SLIDE_ZOOM, across=0):
    """Which part of the photo fills the screen at progress *t* — the pan.

    Returns ``(x, y, w, h)`` in the photo's own pixels: a window of it, *zoom*
    times smaller than the whole in the dimension that has room to move, slid
    from one end to the other as *t* goes 0 → 1. Drawn into a box of the screen's
    aspect, that is the guide's "attractive panning transition", and it is a
    function of five numbers with no Qt in it at all.

    The window keeps **the box's** aspect and not the photo's, so the photo
    always covers the screen — a pan that showed letterboxing on one frame and
    not the next would be worse than no pan. *across* alternates the direction,
    so consecutive photos do not all slide the same way.
    """
    img_w, img_h = max(1, int(img_w)), max(1, int(img_h))
    box_w, box_h = max(1, int(box_w)), max(1, int(box_h))
    t = min(1.0, max(0.0, float(t)))
    zoom = max(1.0, float(zoom))
    # The largest window of the photo with the box's aspect: this is the
    # "fill the screen" crop, before the zoom takes a bite out of it.
    if img_w * box_h >= img_h * box_w:
        full_h = float(img_h)
        full_w = full_h * box_w / box_h
    else:
        full_w = float(img_w)
        full_h = full_w * box_h / box_w
    w, h = full_w / zoom, full_h / zoom
    slack_x, slack_y = img_w - w, img_h - h
    # Pan along whichever axis has the most room, which on a photo whose shape
    # already matches the screen is the one the zoom just made.
    travel = 1.0 - t if across % 2 else t
    if slack_x >= slack_y:
        x, y = slack_x * travel, max(0.0, slack_y / 2.0)
    else:
        x, y = max(0.0, slack_x / 2.0), slack_y * travel
    return (int(round(x)), int(round(y)),
            max(1, int(round(w))), max(1, int(round(h))))


# --------------------------------------------------------------------------
# The two Qt-shaped pieces — part 3 of the design note
# --------------------------------------------------------------------------

def _runnable(fn):
    """A ``QRunnable`` around a callable, built only when Qt is actually here."""
    from PySide6.QtCore import QRunnable

    class _Task(QRunnable):
        def run(self):
            try:
                fn()
            except Exception:                                   # pragma: no cover
                import traceback
                traceback.print_exc()

    task = _Task()
    task.setAutoDelete(True)
    return task


class ScanPool:
    """The threads the organiser's scans run on, **joined on close**.

    This is the forum's t269 answered directly: a PhotoStack that would not shut
    down and held a quarter of a CPU with its window already gone. The window
    owns one of these and calls :meth:`close` in ``closeEvent``; every scan it
    submits is handed :meth:`stopping` as its ``should_stop``, so the walk stops
    inside its current batch instead of at the end of the library.

    Two threads by default, not eight. Jan's machine is 8 cores and 16 GB shared
    with his browser, and a scanner that takes the whole machine to list files
    is the complaint, not the feature.
    """

    def __init__(self, max_threads=2):
        from PySide6.QtCore import QThreadPool
        self._pool = QThreadPool()
        self._pool.setMaxThreadCount(max(1, int(max_threads)))
        self._stop = threading.Event()

    def stopping(self):
        """Pass this straight to :func:`scan_folder` as ``should_stop``."""
        return self._stop.is_set()

    def submit(self, fn):
        if self._stop.is_set():
            return False
        self._pool.start(_runnable(fn))
        return True

    def active(self):
        return self._pool.activeThreadCount()

    def close(self, timeout_ms=5000):
        """Ask every running scan to stop, then wait for it. Returns whether it did."""
        self._stop.set()
        return self._pool.waitForDone(timeout_ms)


class FolderWatcher:
    """A ``QFileSystemWatcher`` over the watched roots and what is on screen.

    It is what makes the guide's "as soon as they appear" (p. 16) true *while
    the app is open*, and nothing more. The design note's part 3 says why it is
    not enough on its own, and all three reasons are load-bearing:

    * it does not recurse — one watch per directory, not per tree;
    * each directory costs an inotify watch out of a per-user pool shared with
      every other watcher on the desktop, and the failure when that pool runs
      out is *silent*: the watch is simply not added and the app stops noticing
      anything without saying so. :meth:`failed` is this class's answer — the
      directories Qt refused are kept, so a view can say so;
    * it reports nothing that happened while the app was closed.

    So this subscribes to the watched roots plus the directories currently on
    screen, a ``directoryChanged`` scans **that one directory**, and everything
    else waits for :meth:`Catalogue.rescan`.
    """

    def __init__(self, catalogue, pool=None, on_scanned=None):
        from PySide6.QtCore import QFileSystemWatcher
        self.catalogue = catalogue
        self.pool = pool
        self.on_scanned = on_scanned
        self._roots = []
        self._visible = []
        self._failed = set()
        self._watcher = QFileSystemWatcher()
        self._watcher.directoryChanged.connect(self._directory_changed)

    # -- what is watched ---------------------------------------------------

    def watch_roots(self, paths=None):
        """The watched folders themselves. Defaults to the catalogue's own list."""
        if paths is None:
            paths = self.catalogue.watched_roots()
        self._roots = [os.path.abspath(p) for p in paths]
        self._sync()

    def watch_visible(self, paths):
        """The directories the grid is currently showing — replaces the last set."""
        self._visible = [os.path.abspath(p) for p in paths]
        self._sync()

    def watched(self):
        return sorted(self._watcher.directories())

    def failed(self):
        """Directories Qt would not watch — usually an exhausted inotify pool."""
        return sorted(self._failed)

    def stop(self):
        directories = self._watcher.directories()
        if directories:
            self._watcher.removePaths(directories)
        self._roots = []
        self._visible = []

    def _sync(self):
        want = {p for p in self._roots + self._visible if os.path.isdir(p)}
        have = set(self._watcher.directories())
        if have - want:
            self._watcher.removePaths(sorted(have - want))
        add = sorted(want - have)
        if add:
            # addPaths returns the ones it could *not* add, which is the only
            # notice given that the inotify pool is full.
            self._failed = set(self._watcher.addPaths(add))
        self._failed &= want

    # -- what a change does ------------------------------------------------

    def _directory_changed(self, directory):
        if self.pool is not None:
            self.pool.submit(lambda: self._scan(directory))
        else:
            self._scan(directory)

    def _scan(self, directory):
        result = scan_directory(self.catalogue, directory)
        if self.on_scanned:
            self.on_scanned(directory, result)
        return result


# --------------------------------------------------------------------------
# The thumbnail cache — the design note's part 2
# --------------------------------------------------------------------------
# The freedesktop Thumbnail Managing Standard, which the rest of Jan's desktop
# already implements: `$XDG_CACHE_HOME/thumbnails/normal/<md5 of the file:// URI>.png`
# at 128 px and `large/` at 256 px, each carrying `Thumb::URI` and `Thumb::MTime`
# PNG text chunks, and a thumbnail is stale exactly when its `Thumb::MTime` does
# not match the file's. A thumbnail the file manager has already rendered is one
# this app does not render, and one this app renders the file manager then gets
# for free.
#
# Everything below is a function of a path and a size, and the stale check is a
# function of two numbers, so none of it touches Qt and the register's cases for
# this box run on a machine with no window system at all.

#: The standard's two sizes, in pixels on the longest edge.
THUMB_SIZES = {'normal': 128, 'large': 256}

#: Above this the grid reads the original rather than scaling `large` up, which
#: is the design note's reason two sizes are enough.
LARGE_PX = THUMB_SIZES['large']


def cache_dir_root():
    """``$XDG_CACHE_HOME``, or the specification's default for it."""
    return os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache')


def cache_dir(size='normal'):
    """``$XDG_CACHE_HOME/thumbnails/<size>``, shared with the whole desktop."""
    if size not in THUMB_SIZES:
        raise ValueError('no such thumbnail size: %r' % (size,))
    return os.path.join(cache_dir_root(), 'thumbnails', size)


def file_uri(path):
    """The ``file://`` URI the standard hashes, which is what makes the cache shared.

    Percent-encoded the way the spec and every file manager encode it, so a
    photo with a space in its name hashes to the thumbnail Nautilus or Dolphin
    already wrote for it rather than to one only this app can find.
    """
    from urllib.parse import quote
    return 'file://' + quote(os.path.abspath(path))


def thumbnail_path(path, size='normal'):
    """Where this photo's thumbnail of this size lives. No I/O."""
    import hashlib
    digest = hashlib.md5(file_uri(path).encode('utf-8')).hexdigest()
    return os.path.join(cache_dir(size), digest + '.png')


def thumbnail_tags(thumb):
    """The ``Thumb::`` text chunks out of a thumbnail PNG, or ``{}``."""
    try:
        from PIL import Image
    except ImportError:                                         # pragma: no cover
        return {}
    try:
        with Image.open(thumb) as img:
            return {k: v for k, v in (img.text or {}).items()
                    if k.startswith('Thumb::')}
    except Exception:
        return {}


def thumbnail_is_stale(path, thumb=None, size='normal'):
    """Is the cached thumbnail for ``path`` missing or out of date?

    Stale is *exactly* "``Thumb::MTime`` does not match the file's" — not "the
    thumbnail is older than the file", which gets a restored backup wrong, and
    not a size comparison, which gets a crop that kept the byte count wrong.
    A thumbnail with no ``Thumb::MTime`` at all is stale: it was written by
    something that is not following the standard and cannot be trusted.
    """
    thumb = thumb or thumbnail_path(path, size)
    if not os.path.isfile(thumb):
        return True
    stamp = thumbnail_tags(thumb).get('Thumb::MTime')
    if stamp is None:
        return True
    try:
        return int(stamp) != int(os.stat(path).st_mtime)
    except (OSError, ValueError):
        return True


def make_thumbnail(path, size='normal'):
    """Render ``path`` into the shared cache and return the thumbnail's path.

    Pillow, on whatever thread the caller is on — :class:`ThumbnailLoader` is
    what keeps that off the GUI thread. ``exif_transpose`` because a portrait
    shot off a camera is a landscape JPEG plus an orientation tag, and a grid
    that ignores it shows half of Jan's library on its side.

    Written to a temporary name in the same directory and renamed over, so a
    half-written PNG is never visible to the file manager sharing this cache;
    0700 on the directory and 0600 on the file, as the standard requires.
    Returns ``None`` if the file is not an image this machine can decode, which
    is the honest answer for a raw with no decoder rather than a broken image.
    """
    try:
        from PIL import Image, ImageOps
        from PIL.PngImagePlugin import PngInfo
    except ImportError:                                         # pragma: no cover
        return None
    try:
        st = os.stat(path)
        with Image.open(path) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((THUMB_SIZES[size], THUMB_SIZES[size]), Image.LANCZOS)
            img = img.convert('RGBA')
    except Exception:
        return None
    info = PngInfo()
    info.add_text('Thumb::URI', file_uri(path))
    info.add_text('Thumb::MTime', str(int(st.st_mtime)))
    info.add_text('Thumb::Size', str(st.st_size))
    info.add_text('Software', 'PAINTcanvas')
    out = thumbnail_path(path, size)
    directory = os.path.dirname(out)
    os.makedirs(directory, exist_ok=True)
    try:
        os.chmod(directory, 0o700)
    except OSError:                                             # pragma: no cover
        pass
    tmp = out + '.%d.tmp' % os.getpid()
    try:
        img.save(tmp, 'PNG', pnginfo=info)
        os.chmod(tmp, 0o600)
        os.replace(tmp, out)
    except Exception:                                           # pragma: no cover
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        return None
    return out


def ensure_thumbnail(path, size='normal'):
    """The cached thumbnail for ``path``, rendering it only if it is stale."""
    thumb = thumbnail_path(path, size)
    if not thumbnail_is_stale(path, thumb, size):
        return thumb
    return make_thumbnail(path, size)


def invalidate_thumbnail(path):
    """Forget both cached sizes of ``path``. Returns how many were there.

    This is the editor's side of chapter 6's hand-off: ``Main._write`` calls it
    so that coming back to the organiser shows the photo as it was just saved
    and not as it was opened.
    """
    gone = 0
    for size in THUMB_SIZES:
        thumb = thumbnail_path(path, size)
        try:
            os.unlink(thumb)
            gone += 1
        except OSError:
            pass
    return gone