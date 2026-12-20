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
"""

import os
import re
import shutil
import sqlite3
import threading
import time

#: Bumped whenever the schema below changes, and written into ``schema_version``
#: on creation. A migration path that exists before there is anything to migrate
#: costs one table and one ``if``; added later it costs somebody's photo library
#: (``docs/ORGANISER-DESIGN.md``, part 1, rule 2).
SCHEMA_VERSION = 1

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

CREATE INDEX photo_folder ON photo(folder_id);
CREATE INDEX photo_taken  ON photo(taken_at);
CREATE INDEX photo_rating ON photo(rating);
CREATE INDEX photo_stack  ON photo(stack_id);
CREATE INDEX photo_tag_t  ON photo_tag(tag_id);
CREATE INDEX album_photo_a ON album_photo(album_id);
"""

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
_UPSERT_PHOTO_SQL = (
    'INSERT INTO photo (path, folder_id, %(cols)s) VALUES (?, ?, %(marks)s) '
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
        # version < SCHEMA_VERSION is where migrations go, in order. There are
        # none yet, which is the whole point of having the table on day one.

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
                (path, folder_id) + tuple(meta.get(c) for c in _SCANNED_COLUMNS))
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
        with catalogue._lock:
            for path, folder_id, meta, row in work:
                if row is None:
                    catalogue.db.execute(_UPSERT_PHOTO_SQL,
                                         (path, folder_id)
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
