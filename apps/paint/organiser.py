#!/usr/bin/env python3
"""PAINTcanvas's organiser mode — the catalogue, the scanner, watched folders.

This is the half of PhotoStack X8's organiser that has no window on it. The
shape was decided by Jan on JAN-793: an organiser *mode* inside PAINTcanvas,
not a second application. ``docs/ORGANISER-DESIGN.md`` beside this file answers
the five questions that had to be settled first; this module is parts 1 and 3
of that note, and it lives beside ``paint.py`` rather than in it for the three
reasons the note's part 5 gives — chiefly that a catalogue, a ``stat`` scanner
and an EXIF reader have nothing to do with the open document, and have to be
testable without building a ``Main``.

So **nothing here imports PySide6 at module scope.** ``import organiser`` works
on a machine with no Qt at all; the two classes that genuinely need Qt —
:class:`FolderWatcher` and :class:`ScanPool` — import it when they are built.
The catalogue, the scanner, the EXIF reader and the import are plain Python and
the standard library's ``sqlite3``.

The three pieces, in the order the guide introduces them:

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
"""

import contextlib
import getpass
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import struct
import tempfile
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


def day_label(day):
    """``'2013-08-08'`` → ``'08/08/2013'`` — the guide's own date format.

    The same words the grid writes on a Date Taken band bar, so the tab and the
    bar name a day identically; the band's is cut by :func:`group_title` out of
    the same :func:`local_day`.
    """
    if not day:
        return GROUP_EMPTY['date']
    return '%s/%s/%s' % (day[8:10], day[5:7], day[0:4])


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


def human_size(n):
    if not n:
        return '—'
    n = float(n)
    for unit in ('bytes', 'KB', 'MB', 'GB'):
        if n < 1024 or unit == 'GB':
            return ('%d %s' if unit == 'bytes' else '%.1f %s') % (n, unit)
        n /= 1024.0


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

#: What a band is called when the photo has no answer for the key. Named rather
#: than left out, because chapter 5 sells the empty buckets as a feature — "tell
#: the processed photos from the unprocessed ones" is the *Not tagged* band.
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
