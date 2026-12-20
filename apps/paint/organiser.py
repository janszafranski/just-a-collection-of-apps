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
  note writes out, ``schema_version`` from the first commit, and the indices the
  filters in chapter 5 will need.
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
"""

import contextlib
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
#: catalogues.
SCHEMA_VERSION = 2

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
# 3. **The map boundary is a slot, not a stub.** ``boundary`` is a known field
#    with no builder yet — the polygon test is the *Mapping* box's (p. 53), and
#    it fills the slot by adding one key to :data:`CONDITION_SQL`. Until then
#    asking for one raises rather than silently matching nothing, because a smart
#    album that quietly returns no photos is indistinguishable from one that
#    correctly returns no photos.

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


#: ``field: builder`` — one fragment builder per condition field. A dict and not
#: an ``if`` chain because the *Mapping* box (p. 53) fills the ``boundary`` slot
#: by adding a key here, and nothing else about smart albums has to change for
#: it. :func:`smart_where` raises for a field that is in
#: :data:`CONDITION_FIELDS` and absent from this.
CONDITION_SQL = {
    'date': _date_condition,
    'format': _format_condition,
    'name': _name_condition,
    'tag': _tag_condition,
    'rating': _rating_condition,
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

    # -- tags (tag-on-import; the hierarchy itself is p. 40's box) ----------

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

    def tag_photo(self, photo_id, tag_id):
        with self._lock:
            self.db.execute(
                'INSERT OR IGNORE INTO photo_tag (photo_id, tag_id) VALUES (?, ?)',
                (photo_id, tag_id))
            self.db.commit()

    def tags_of(self, photo_id):
        return [r['name'] for r in self.query(
            'SELECT tag.name FROM tag JOIN photo_tag ON photo_tag.tag_id = tag.id '
            'WHERE photo_tag.photo_id = ? ORDER BY tag.name', (photo_id,))]

    def tag_path(self, tag_id):
        """``'Holiday/Harbour'`` — the tag with every parent above it.

        The flat name is what a thumbnail and the Organize tab show; the path is
        what goes *into the file*, because IPTC keywords are flat strings and the
        slash is the convention every other photo manager reads a hierarchy out
        of. The forum's t699 — "can I carry the tag hierarchy to a new PC" — is
        answered by this string and not by the catalogue.
        """
        parts = []
        while tag_id is not None:
            rows = self.query('SELECT name, parent_id FROM tag WHERE id = ?',
                              (tag_id,))
            if not rows:
                break
            parts.append(rows[0]['name'])
            tag_id = rows[0]['parent_id']
        return '/'.join(reversed(parts))

    def tag_paths_of(self, photo_id):
        return sorted(self.tag_path(r['tag_id']) for r in self.query(
            'SELECT tag_id FROM photo_tag WHERE photo_id = ?', (photo_id,)))

    def ensure_tag_path(self, path):
        """``'Holiday/Harbour'`` to a tag id, making each level that is missing."""
        parent_id = None
        for part in [p.strip() for p in str(path).split('/') if p.strip()]:
            parent_id = self.ensure_tag(part, parent_id)
        if parent_id is None:
            raise ValueError('not a tag: %r' % (path,))
        return parent_id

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

    def set_rating(self, photo, stars):
        """Nought to five (p. 43). 0 is unrated, and out of range is an error.

        Clamping would turn a typo into a silent demotion of a five-star photo;
        the panel and p. 43's number keys both hand over a number they already
        know is in range, so the only caller that can get here with 7 is a bug.
        """
        stars = int(stars)
        if not 0 <= stars <= 5:
            raise ValueError('a rating is 0 to 5 stars, not %d' % stars)
        photo_id = self.photo_id(photo)
        with self._lock:
            self.db.execute('UPDATE photo SET rating = ? WHERE id = ?',
                            (stars, photo_id))
            self.db.commit()
        return stars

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
      (SELECT f.path FROM folder f WHERE f.id = p.folder_id)           AS folder_path
    FROM photo p ORDER BY p.path
    """

    def library_rows(self):
        """Every photo in the Library, as the grid wants it: one dict per photo.

        Dicts and not ``sqlite3.Row`` because the grid adds keys of its own
        (the tag list, which is a second query, and nothing else so far) and a
        ``Row`` is read-only.
        """
        rows = []
        for r in self.query(self._LIBRARY_SQL):
            row = dict(r)
            row['tags'] = self.tags_of(row['id'])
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

    __slots__ = ('added', 'refreshed', 'removed', 'interrupted')

    def __init__(self, added=0, refreshed=0, removed=0, interrupted=False):
        self.added = added
        self.refreshed = refreshed
        self.removed = removed
        self.interrupted = interrupted

    @property
    def changed(self):
        return self.added + self.refreshed + self.removed

    def __iadd__(self, other):
        self.added += other.added
        self.refreshed += other.refreshed
        self.removed += other.removed
        self.interrupted = self.interrupted or other.interrupted
        return self

    def __repr__(self):
        return ('ScanResult(added=%d, refreshed=%d, removed=%d, interrupted=%r)'
                % (self.added, self.refreshed, self.removed, self.interrupted))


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
                should_stop=None, progress=None):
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
        with catalogue._lock:
            for path, folder_id, meta, row in work:
                if row is None:
                    catalogue.db.execute(_UPSERT_PHOTO_SQL,
                                         (path, folder_id, arrived)
                                         + tuple(meta.get(c) for c in _SCANNED_COLUMNS))
                    result.added += 1
                else:
                    catalogue._write_scanned(row['id'], meta)
                    result.refreshed += 1
            catalogue.db.commit()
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

class ImportSelection:
    """The import dialog's grid, without the dialog.

    The guide's p. 13 grid is "what is on the device" with a tick per photo and
    Check All / Uncheck All over it. That is a model, and keeping it one means
    the tick is testable without a window and the dialog that lands in phase 10b
    is a view of it rather than the thing itself.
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

    __slots__ = ('photo_ids', 'paths', 'skipped')

    def __init__(self):
        self.photo_ids = []
        self.paths = []
        self.skipped = []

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
        user comes to believe their photos were copied.

    *rename* is a template over ``{n}`` (1-based, in grid order), ``{name}``
    (the stem) and ``{ext}`` (``.jpg``, with the dot) — ``'holiday-{n:03d}{ext}'``
    gives ``holiday-001.jpg``. A name already taken in *dest* gains a ``-1``
    rather than overwriting: nothing in an import destroys a file that was
    already there.

    *tags* is tag-on-import: every photo that comes in gets them.
    """
    if mode not in ('import', 'include'):
        raise ValueError("mode is 'import' or 'include', not %r" % (mode,))
    if isinstance(selection, ImportSelection):
        chosen = selection.ticked()
    else:
        chosen = [os.path.abspath(p) for p in selection]

    if mode == 'include':
        greyed = [name for name, value in (('a destination folder', dest),
                                          ('rename', rename),
                                          ('delete from the device', delete_from_device))
                  if value]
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


def cache_dir(size='normal'):
    """``$XDG_CACHE_HOME/thumbnails/<size>``, shared with the whole desktop."""
    if size not in THUMB_SIZES:
        raise ValueError('no such thumbnail size: %r' % (size,))
    base = os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache')
    return os.path.join(base, 'thumbnails', size)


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
                   head=BAND_HEAD):
    """Lay the grid out. ``bands`` is ``[(title, [photo index, …]), …]``.

    Returns ``(cells, heads, height)``: ``cells`` maps a photo's index to its
    ``(x, y, w, h)``, ``heads`` is one ``(x, y, w, h)`` per *titled* band — the
    grey title bar p. 35 describes and p. 24 says a double-click on selects the
    band — and ``height`` is what the scrolled widget has to be.

    A band with no title (the ungrouped Library is one band called ``None``)
    gets no bar and no gap for one, so grouping off is an ordinary grid.
    """
    ch = cell_height(cell, detail_count)
    cells, heads, y = {}, [], gap
    width = columns * (cell + gap) + gap
    for title, members in bands:
        if title is not None:
            heads.append((gap, y, width - 2 * gap, head))
            y += head + gap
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
        'quick': bool(row.get('in_quick')) or bool(row.get('quick')),
    }
    return tuple(k for k in BADGE_KEYS if present[k])


# -- grouping, far enough for p. 24's double-click -------------------------

#: *Grouping photos* (p. 35) is its own box on its own card — the collapse, the
#: previous/next arrows, the Auto that follows the Organize tab and the other
#: four keys belong to it. What is here is the band structure, because p. 24's
#: "double-click a group's title bar for everything in that group" cannot be
#: built, let alone tested, without a group to double-click.
GROUP_KEYS = ('folder', 'date', 'type', 'rating')


def group_bands(rows, key=None):
    """``[(title, [index, …]), …]``. ``key=None`` is one untitled band."""
    if key is None:
        return [(None, list(range(len(rows))))]
    if key not in GROUP_KEYS:
        raise ValueError('no such grouping: %r' % (key,))
    bands = {}
    for index, row in enumerate(rows):
        bands.setdefault(group_title(row, key), []).append(index)
    bands = sorted(bands.items())
    if key != 'folder':
        return bands
    # A band is named by its folder, not by the path to it: "Harbour 2013" is
    # what the title bar should say. Two folders with the same leaf name are a
    # real case (2013/holiday and 2014/holiday), and they keep their full paths
    # rather than being silently merged or silently indistinguishable.
    leaves = [os.path.basename(path.rstrip(os.sep)) or path for path, _ in bands]
    return [(path if leaves.count(leaf) > 1 else leaf, members)
            for leaf, (path, members) in zip(leaves, bands)]


def group_title(row, key):
    if key == 'folder':
        return row.get('folder_path') or os.path.dirname(row.get('path') or '')
    if key == 'date':
        when = _stamp(row)
        return time.strftime('%d/%m/%Y', when) if when else 'No date'
    if key == 'type':
        return (row.get('kind') or '?').upper()
    stars = int(row.get('rating') or 0)
    return '★' * stars if stars else 'Not rated'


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
_WIDGET_NAMES = ('ThumbnailLoader', 'LibraryGrid', 'MetadataPanel', 'OrganiserView')


def __getattr__(name):                                      # PEP 562
    if name in _WIDGET_NAMES:
        if not _WIDGETS:
            _WIDGETS.update(_build_widgets())
        return _WIDGETS[name]
    raise AttributeError('module %r has no attribute %r' % (__name__, name))


def _build_widgets():
    from PySide6.QtCore import QEvent, QObject, QRect, QRunnable, Qt, QThreadPool, Signal
    from PySide6.QtGui import (QColor, QFont, QImage, QPainter, QPalette, QPen,
                               QPixmap, QPixmapCache)
    from PySide6.QtWidgets import (QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                                   QMenu, QMessageBox, QPushButton, QScrollArea,
                                   QSizePolicy, QSlider, QSpinBox, QToolButton,
                                   QToolTip, QTreeWidget, QTreeWidgetItem,
                                   QVBoxLayout, QWidget)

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

        def __init__(self, loader=None, parent=None):
            super().__init__(parent)
            self.rows = []
            self.selection = set()
            self.current = 0
            self.cell = 128
            self.details = set()
            self.group_key = None
            self.maximised = None
            self.scroll = None
            self.loader = loader or ThumbnailLoader(self)
            self.loader.decoded.connect(lambda *_: self.update())
            self._cells, self._heads, self._bands = {}, [], []
            self._band = None
            self._press = None
            self.setMouseTracking(True)
            self.setFocusPolicy(Qt.StrongFocus)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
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

        # -- grouping, enough for p. 24's double-click ----------------------

        def set_group_key(self, key):
            self.group_key = key
            self.relayout()

        def bands(self):
            return list(self._bands)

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
            self._bands = group_bands(self.rows, self.group_key)
            self._cells, self._heads, height = library_layout(
                self._bands, self.columns(), self.cell, len(self.details))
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
            index = self._at(pos)
            if index is not None:
                qx, qy, qw, qh = self.quick_rect(index)
                if qx <= pos.x() < qx + qw and qy <= pos.y() < qy + qh:
                    # The corner is the gesture, so it does not also select:
                    # p. 28's whole point is collecting photos as you pass them.
                    self.quick_toggled.emit(self.path(index), not self.in_quick(index))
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
            super().mouseMoveEvent(e)

        def mouseReleaseEvent(self, e):
            if self._band is not None:
                self.select(rects_touching(self._band, self._cells))
            self._band = self._press = None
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
            else:
                super().keyPressEvent(e)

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
                p.drawText(QRect(x + 6, y, w - 12, h), Qt.AlignVCenter | Qt.AlignLeft,
                           self._bands[n][0] or '')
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

    class OrganiserView(QWidget):
        """The organiser mode's whole central widget — index 1 of ``Main``'s stack.

        It owns the grid, the magnification slider with Zoom In / Zoom Out either
        side of it (p. 23), the two docks the mode swaps in, and the two menus
        the mode swaps in. It reaches the editor through ``Main``'s public
        methods only — ``open_in_editor`` and ``_set_mode`` — which is the module
        boundary the design note's part 5 is there to hold in place.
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
            self.zoom.setFixedWidth(160)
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
            root.addWidget(self.area, 1)

            self.zoom.setValue(self.grid.cell)
            self.grid.activated.connect(self.open_in_editor)
            self.grid.selection_changed.connect(self._refresh_metadata)
            self.grid.map_requested.connect(self._map_requested)
            self.grid.quick_toggled.connect(self._quick_toggled)
            self.grid.delete_requested.connect(self.delete_selection)
            self._organize_tree = None
            self.metadata = None
            #: ``None`` for the whole Library, else ``('folder', path)`` or
            #: ``('album', id)`` — what the Organize tab last chose.
            self.scope = None
            self._scoping = False

        # -- the catalogue behind it -----------------------------------------

        def open_catalogue(self):
            if self.catalogue is None:
                os.makedirs(data_dir(), exist_ok=True)
                self.catalogue = Catalogue()
            return self.catalogue

        def refresh(self):
            """Reload the grid, the Organize tab and the count from the catalogue."""
            rows = self.scoped_rows(self.open_catalogue().library_rows())
            self.grid.set_photos(rows)
            self.count_lbl.setText('%d photo%s' % (len(rows), '' if len(rows) == 1 else 's'))
            self._refresh_organize()
            return rows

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
                chosen = self.grid.selected_paths()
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
            if self.win is not None:
                self.win.statusBar().showMessage(
                    'Map view is not built yet — %s is geo-tagged.'
                    % os.path.basename(path), 4000)

        # -- the two docks the mode swaps in -----------------------------------

        def docks(self, win):
            """``(Organize, Metadata)``, built with ``Main``'s own ``_dock``.

            The Organize tab is still shallow — its filters are chapter 5, on
            their own card. The Metadata tab is now p. 49's own panel: the
            guide's rows, six of them editable, and the two raw expanders.
            """
            tree = QTreeWidget()
            tree.setHeaderHidden(True)
            tree.currentItemChanged.connect(self._scope_chosen)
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
            chosen = self.scope
            # The guard covers the whole rebuild and not only the reselect at the
            # end: `QTreeWidget.clear()` emits `currentItemChanged(None, old)`,
            # which without this reads as "the user chose nothing" and throws the
            # scope away. Measured — scope to an album, star a thumbnail, and the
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
            tags = QTreeWidgetItem(['Tags'])
            tree.addTopLevelItem(tags)
            for row in self.catalogue.query('SELECT name FROM tag ORDER BY name'):
                tags.addChild(QTreeWidgetItem([row['name']]))
            tags.setExpanded(True)
            folders.setExpanded(True)
            if chosen is not None:
                self._select_scope(chosen)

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

        def _select_scope(self, scope):
            """Put the highlight back on the node the grid is scoped to."""
            stack = [self._organize_tree.topLevelItem(n)
                     for n in range(self._organize_tree.topLevelItemCount())]
            while stack:
                item = stack.pop()
                if item.data(0, Qt.UserRole) == scope:
                    self._organize_tree.setCurrentItem(item)
                    return True
                stack.extend(item.child(n) for n in range(item.childCount()))
            return False

        # -- what the grid is showing: everything, a folder, or an album -------

        def _scope_chosen(self, item, _previous=None):
            # Every rebuild of the tree is two ``currentItemChanged``s of its own
            # — one from ``clear()`` and one from putting the highlight back — and
            # neither is the user choosing anything. Without the guard, choosing a
            # folder would refresh, which would reselect, which would refresh.
            if self._scoping:
                return
            self.set_scope(item.data(0, Qt.UserRole) if item is not None else None)

        def set_scope(self, scope):
            """Show the whole Library (``None``), one folder tree, or one album.

            *Open folder* (p. 21) and clicking an album (p. 25) are the same
            gesture on the same tab, so they are one method — and because a smart
            album's membership is a query, scoping to one re-evaluates it rather
            than reading anything that was stored.
            """
            self.scope = scope
            self.refresh()
            return self.grid.rows

        def scoped_rows(self, rows):
            if self.scope is None:
                return rows
            what, key = self.scope
            if what == 'folder':
                prefix = key.rstrip(os.sep) + os.sep
                return [r for r in rows
                        if r['path'] == key or r['path'].startswith(prefix)]
            if self.catalogue.album(key) is None:
                # The album went while the grid was scoped to it — deleted from
                # another window, or its catalogue replaced. Fall back to the
                # whole Library rather than raising at a repaint.
                self.scope = None
                return rows
            wanted = set(self.catalogue.album_photo_ids(key))
            return [r for r in rows if r['id'] in wanted]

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
            m.addAction(win.act('Show the &Whole Library',
                                lambda: self.set_scope(None)))
            m.addSeparator()
            # *Delete Photos* carries no shortcut of its own: the Delete key is
            # handled by the grid, which is the only widget it should mean this
            # on. A window-wide ``Del`` would be live in the editor too, where it
            # would offer to delete photographs while a document is open.
            m.addAction(win.act('De&lete Photos…', self.delete_selection))
            m.addSeparator()
            m.addAction(win.act('Select &All', self.grid.select_all, 'Ctrl+A'))
            m.addAction(win.act('&Maximise / Restore', self.grid.toggle_maximise))
            m.addSeparator()
            m.addAction(win.act('Zoom &In', self.zoom_in))
            m.addAction(win.act('Zoom &Out', self.zoom_out))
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

        # -- the folder half, which the catalogue already has ------------------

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
            paths = self.grid.selected_paths() if paths is None else paths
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
            album_id = (album_from_selection(cat, name, self.grid.selected_paths())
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
            paths = self.grid.selected_paths() if paths is None else paths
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
            paths = self.grid.selected_paths() if paths is None else paths
            cat = self.open_catalogue()
            for path in paths:
                cat.remove_from_album(album, path)
            self.refresh()
            return len(paths)

        def add_to_quick(self, paths=None):
            paths = self.grid.selected_paths() if paths is None else paths
            cat = self.open_catalogue()
            for path in paths:
                set_quick(cat, path, True)
            self.refresh()
            return len(paths)

        def _quick_toggled(self, path, wanted):
            set_quick(self.open_catalogue(), path, wanted)
            self.refresh()
            return wanted

        # -- Deleting photos, p. 49 ---------------------------------------------

        def delete_selection(self, paths=None, confirmed=None):
            """The Delete key's dialog, and then the Trash (p. 49).

            The default button is *No*. The guide's box is a Yes/No, and this is
            the one gesture in the Library that costs photographs — so the key
            that is next to Backspace does not delete anything by itself, and the
            text says where the photos are going, because "deleted" and "in the
            Trash, restorable" are two different promises.
            """
            paths = self.grid.selected_paths() if paths is None else paths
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
            paths = self.grid.selected_paths() if paths is None else paths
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
            if self.catalogue is not None:
                self.catalogue.close()

    return {'ThumbnailLoader': ThumbnailLoader, 'LibraryGrid': LibraryGrid,
            'MetadataPanel': MetadataPanel, 'OrganiserView': OrganiserView}
