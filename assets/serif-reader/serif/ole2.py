"""Read the pre-X3 container: OLE2 / Microsoft Compound File Binary.

``serif/serifxml.py`` reads the X3-and-later tier, which is a ZIP of XML and
therefore needs nothing but the standard library. Everything *older* than X3 --
PhotoPlus's ``.Spp``, and sixteen of Jan's ``.ppp`` publications -- sits in a
different container entirely: MS-CFB, the same compound file that holds a
``.doc`` or an ``.xls``. ``serif/identify.py`` already spots it by magic and
says, correctly, that nothing in the project can read a byte of it.

This module is that byte. It is deliberately *only* the container: it hands
back a named tree of byte streams and makes no claim about what is inside
them. Serif's stream payloads are undocumented and are decoded in
``serif/photoplus.py``; the filesystem they sit in is documented, public and
small, which is why it is written out here rather than taken on faith.

Why not ``olefile``
-------------------
``olefile`` is pure Python and would do this job. It is not installed on Jan's
machine, and the project does not reach the network -- not at build time and
not when output is opened (``tests/test_webplus.py`` enforces that). Adding a
dependency Jan would have to fetch to open his own twenty-year-old files is
the wrong trade for ~250 lines of a format that has not changed since 1998.
The structure below follows [MS-CFB], Microsoft's own published specification,
section by section; the section numbers are in the comments so the next reader
can check the code against the document rather than against this docstring.

What it does not do
-------------------
No writing, ever. Jan's archive is read-only input, and a container writer
would be the one piece of this project that could damage an original. Reads
are also bounded: a corrupt FAT in a 20-year-old file must raise, not spin
forever allocating sectors, so every chain walk is capped by the number of
sectors the file can physically hold.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path

__all__ = [
    "OLE2Error",
    "NotOLE2",
    "DirEntry",
    "OLE2File",
    "ENTRY_EMPTY",
    "ENTRY_STORAGE",
    "ENTRY_STREAM",
    "ENTRY_ROOT",
]

# --- [MS-CFB] 2.2: the header ------------------------------------------------

MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

_HEADER_SIZE = 512

# [MS-CFB] 2.2 header fields we use, as (offset, struct format).
_OFF_MINOR_VERSION = 0x18
_OFF_MAJOR_VERSION = 0x1A
_OFF_BYTE_ORDER = 0x1C
_OFF_SECTOR_SHIFT = 0x1E
_OFF_MINI_SECTOR_SHIFT = 0x20
_OFF_DIR_SECTOR_COUNT = 0x28
_OFF_FAT_SECTOR_COUNT = 0x2C
_OFF_FIRST_DIR_SECTOR = 0x30
_OFF_MINI_CUTOFF = 0x38
_OFF_FIRST_MINIFAT_SECTOR = 0x3C
_OFF_MINIFAT_SECTOR_COUNT = 0x40
_OFF_FIRST_DIFAT_SECTOR = 0x44
_OFF_DIFAT_SECTOR_COUNT = 0x48
_OFF_DIFAT = 0x4C
#: [MS-CFB] 2.2: the header carries the first 109 DIFAT entries inline.
_HEADER_DIFAT_ENTRIES = 109

_BYTE_ORDER_LE = 0xFFFE

# --- [MS-CFB] 2.3: special FAT sector values --------------------------------

MAXREGSECT = 0xFFFFFFFA
DIFSECT = 0xFFFFFFFC
FATSECT = 0xFFFFFFFD
ENDOFCHAIN = 0xFFFFFFFE
FREESECT = 0xFFFFFFFF

# --- [MS-CFB] 2.6.1: directory entry object types ---------------------------

ENTRY_EMPTY = 0
ENTRY_STORAGE = 1
ENTRY_STREAM = 2
ENTRY_ROOT = 5

_ENTRY_SIZE = 128
NOSTREAM = 0xFFFFFFFF

_TYPE_NAMES = {
    ENTRY_EMPTY: "empty",
    ENTRY_STORAGE: "storage",
    ENTRY_STREAM: "stream",
    ENTRY_ROOT: "root",
}


class OLE2Error(Exception):
    """The compound file is malformed in a way that stops us reading it."""


class NotOLE2(OLE2Error):
    """The file does not start with the compound file signature."""


@dataclass
class DirEntry:
    """One entry in the compound file's directory ([MS-CFB] 2.6.1).

    A storage is a directory, a stream is a file, and the root is both -- it is
    the top storage *and* the container for the mini stream.
    """

    index: int
    name: str
    entry_type: int
    start_sector: int
    size: int
    left: int = NOSTREAM
    right: int = NOSTREAM
    child: int = NOSTREAM
    clsid: bytes = b""
    #: Slash-joined path from the root, e.g. ``"Images/Layer0"``. The root's
    #: own name is not part of it: Serif writes junk there often enough that
    #: using it as a path prefix would make paths unstable between files.
    path: str = ""
    children: list["DirEntry"] = field(default_factory=list)

    @property
    def is_stream(self) -> bool:
        return self.entry_type == ENTRY_STREAM

    @property
    def is_storage(self) -> bool:
        return self.entry_type in (ENTRY_STORAGE, ENTRY_ROOT)

    @property
    def type_name(self) -> str:
        return _TYPE_NAMES.get(self.entry_type, f"type{self.entry_type}")


def _u16(buf: bytes, offset: int) -> int:
    return struct.unpack_from("<H", buf, offset)[0]


def _u32(buf: bytes, offset: int) -> int:
    return struct.unpack_from("<I", buf, offset)[0]


def _u64(buf: bytes, offset: int) -> int:
    return struct.unpack_from("<Q", buf, offset)[0]


class OLE2File:
    """A read-only view of one compound file.

    Use it as a context manager, or call :meth:`close`. The whole file is read
    into memory on open: the largest file in Jan's archive is 1.7 MB, and
    holding it means a chain walk is a list index rather than a seek, which
    makes a corrupt chain cheap to detect rather than expensive to survive.
    """

    def __init__(self, data: bytes, *, name: str = "<bytes>") -> None:
        self._data = data
        self.name = name
        self.warnings: list[str] = []
        self._parse_header()
        self._read_fat()
        self._read_directory()
        self._read_minifat()

    # --- construction -------------------------------------------------------

    @classmethod
    def open(cls, path: str | Path) -> "OLE2File":
        """Open a compound file from disk. Read-only; the file is never held."""
        path = Path(path)
        data = path.read_bytes()
        return cls(data, name=path.name)

    def close(self) -> None:
        self._data = b""

    def __enter__(self) -> "OLE2File":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # --- [MS-CFB] 2.2 -------------------------------------------------------

    def _parse_header(self) -> None:
        data = self._data
        if len(data) < _HEADER_SIZE:
            raise NotOLE2(
                f"{self.name}: {len(data)} bytes is too short to be a compound file"
            )
        if data[:8] != MAGIC:
            raise NotOLE2(f"{self.name}: no compound file signature")

        self.minor_version = _u16(data, _OFF_MINOR_VERSION)
        self.major_version = _u16(data, _OFF_MAJOR_VERSION)
        byte_order = _u16(data, _OFF_BYTE_ORDER)
        if byte_order != _BYTE_ORDER_LE:
            # Big-endian compound files were specified but never shipped.
            raise OLE2Error(
                f"{self.name}: byte order mark 0x{byte_order:04x}, not little-endian"
            )

        sector_shift = _u16(data, _OFF_SECTOR_SHIFT)
        if sector_shift not in (9, 12):
            raise OLE2Error(f"{self.name}: sector shift {sector_shift} is not 9 or 12")
        self.sector_size = 1 << sector_shift

        mini_shift = _u16(data, _OFF_MINI_SECTOR_SHIFT)
        if mini_shift != 6:
            raise OLE2Error(f"{self.name}: mini sector shift {mini_shift} is not 6")
        self.mini_sector_size = 1 << mini_shift

        self.dir_sector_count = _u32(data, _OFF_DIR_SECTOR_COUNT)
        self.fat_sector_count = _u32(data, _OFF_FAT_SECTOR_COUNT)
        self.first_dir_sector = _u32(data, _OFF_FIRST_DIR_SECTOR)
        self.mini_cutoff = _u32(data, _OFF_MINI_CUTOFF)
        self.first_minifat_sector = _u32(data, _OFF_FIRST_MINIFAT_SECTOR)
        self.minifat_sector_count = _u32(data, _OFF_MINIFAT_SECTOR_COUNT)
        self.first_difat_sector = _u32(data, _OFF_FIRST_DIFAT_SECTOR)
        self.difat_sector_count = _u32(data, _OFF_DIFAT_SECTOR_COUNT)

        # How many sectors the file physically holds. Every chain walk is
        # capped by this, so a FAT loop raises instead of running forever.
        self.sector_count = max(0, (len(data) - _HEADER_SIZE)) // self.sector_size

    # --- sectors ------------------------------------------------------------

    def _sector_offset(self, sector: int) -> int:
        # [MS-CFB] 2.2: the header occupies the first sector. With a 4096-byte
        # sector the header is still 512 bytes but is padded out to a full one.
        return _HEADER_SIZE + sector * self.sector_size if self.sector_size == 512 \
            else self.sector_size * (sector + 1)

    def _sector(self, sector: int) -> bytes:
        if sector < 0 or sector > MAXREGSECT:
            raise OLE2Error(f"{self.name}: sector {sector:#x} is not a real sector")
        start = self._sector_offset(sector)
        chunk = self._data[start:start + self.sector_size]
        if len(chunk) < self.sector_size:
            # A truncated final sector is common in a recovered archive. Pad
            # rather than refuse: the streams before it are still readable, and
            # the caller is told.
            if not chunk:
                raise OLE2Error(
                    f"{self.name}: sector {sector} starts past the end of the file "
                    f"({start} > {len(self._data)})"
                )
            self.warnings.append(
                f"sector {sector} is truncated: {len(chunk)} of {self.sector_size} bytes"
            )
            chunk = chunk.ljust(self.sector_size, b"\x00")
        return chunk

    # --- [MS-CFB] 2.5 (DIFAT) and 2.3 (FAT) ---------------------------------

    def _difat(self) -> list[int]:
        """Every FAT sector number, in order."""
        data = self._data
        entries = [
            _u32(data, _OFF_DIFAT + 4 * i) for i in range(_HEADER_DIFAT_ENTRIES)
        ]
        # Then the DIFAT sector chain. Each DIFAT sector is (n-1) FAT sector
        # numbers followed by the next DIFAT sector.
        per_sector = self.sector_size // 4
        sector = self.first_difat_sector
        seen: set[int] = set()
        while sector not in (ENDOFCHAIN, FREESECT) and sector <= MAXREGSECT:
            if sector in seen or len(seen) > self.sector_count:
                raise OLE2Error(f"{self.name}: DIFAT chain loops at sector {sector}")
            seen.add(sector)
            block = self._sector(sector)
            entries.extend(_u32(block, 4 * i) for i in range(per_sector - 1))
            sector = _u32(block, 4 * (per_sector - 1))
        return [s for s in entries if s <= MAXREGSECT]

    def _read_fat(self) -> None:
        fat: list[int] = []
        difat = self._difat()
        if len(difat) < self.fat_sector_count:
            self.warnings.append(
                f"header claims {self.fat_sector_count} FAT sectors but the DIFAT "
                f"lists {len(difat)}"
            )
        for sector in difat:
            block = self._sector(sector)
            fat.extend(struct.unpack_from(f"<{self.sector_size // 4}I", block, 0))
        self.fat = fat

    def _chain(self, start: int) -> list[int]:
        """The sector chain beginning at *start* ([MS-CFB] 2.3)."""
        chain: list[int] = []
        sector = start
        seen: set[int] = set()
        while sector != ENDOFCHAIN and sector <= MAXREGSECT:
            if sector in seen:
                raise OLE2Error(
                    f"{self.name}: sector chain from {start} loops back to {sector}"
                )
            if sector >= len(self.fat):
                raise OLE2Error(
                    f"{self.name}: sector {sector} is outside the FAT "
                    f"({len(self.fat)} entries)"
                )
            seen.add(sector)
            chain.append(sector)
            if len(chain) > self.sector_count + 1:
                raise OLE2Error(f"{self.name}: sector chain from {start} does not end")
            sector = self.fat[sector]
        if sector in (FREESECT,):
            self.warnings.append(
                f"sector chain from {start} runs into free space instead of ending"
            )
        return chain

    def _read_chain(self, start: int, size: int | None = None) -> bytes:
        parts = [self._sector(s) for s in self._chain(start)]
        payload = b"".join(parts)
        return payload if size is None else payload[:size]

    # --- [MS-CFB] 2.6: the directory ----------------------------------------

    def _read_directory(self) -> None:
        raw = self._read_chain(self.first_dir_sector)
        entries: list[DirEntry] = []
        for index in range(len(raw) // _ENTRY_SIZE):
            entries.append(self._parse_entry(raw, index))
        self.entries = entries

        self.root = next((e for e in entries if e.entry_type == ENTRY_ROOT), None)
        if self.root is None:
            raise OLE2Error(f"{self.name}: no root directory entry")

        # The directory is a red-black tree per storage; we only need the
        # containment, so walk siblings and children and ignore the colour.
        self._link(self.root, self.root.child, "")

        self._by_path = {
            e.path: e for e in entries if e.path and e.entry_type != ENTRY_EMPTY
        }
        orphans = [
            e for e in entries
            if e.entry_type in (ENTRY_STREAM, ENTRY_STORAGE) and not e.path
        ]
        if orphans:
            self.warnings.append(
                f"{len(orphans)} directory entries are not reachable from the root: "
                + ", ".join(sorted(e.name for e in orphans)[:6])
            )

    def _parse_entry(self, raw: bytes, index: int) -> DirEntry:
        base = index * _ENTRY_SIZE
        name_bytes = raw[base:base + 64]
        name_len = _u16(raw, base + 0x40)
        # name_len counts bytes *including* the UTF-16 terminator.
        if 0 < name_len <= 64:
            name = name_bytes[:name_len].decode("utf-16-le", "replace").rstrip("\x00")
        else:
            name = name_bytes.decode("utf-16-le", "replace").rstrip("\x00")
        entry_type = raw[base + 0x42]
        size = _u64(raw, base + 0x78)
        if self.major_version == 3:
            # [MS-CFB] 2.6.1: with a 512-byte sector the high 4 bytes of the
            # size must be ignored -- some writers leave garbage there.
            size &= 0xFFFFFFFF
        return DirEntry(
            index=index,
            name=name,
            entry_type=entry_type,
            start_sector=_u32(raw, base + 0x74),
            size=size,
            left=_u32(raw, base + 0x44),
            right=_u32(raw, base + 0x48),
            child=_u32(raw, base + 0x4C),
            clsid=bytes(raw[base + 0x50:base + 0x60]),
        )

    def _link(self, parent: DirEntry, index: int, prefix: str) -> None:
        """Attach the sibling tree rooted at *index* under *parent*."""
        # Iterative, with an explicit stack: the tree is balanced in practice
        # but a corrupt file could make it a 3000-deep list.
        stack = [index]
        seen: set[int] = set()
        while stack:
            current = stack.pop()
            if current == NOSTREAM or current >= len(self.entries):
                continue
            if current in seen:
                self.warnings.append(f"directory tree loops at entry {current}")
                continue
            seen.add(current)
            entry = self.entries[current]
            if entry.entry_type == ENTRY_EMPTY:
                continue
            entry.path = f"{prefix}{entry.name}"
            parent.children.append(entry)
            stack.extend((entry.left, entry.right))
            if entry.is_storage and entry.child != NOSTREAM:
                self._link(entry, entry.child, f"{entry.path}/")
        parent.children.sort(key=lambda e: e.name.lower())

    # --- [MS-CFB] 2.4: the mini FAT and mini stream -------------------------

    def _read_minifat(self) -> None:
        if self.first_minifat_sector in (ENDOFCHAIN, FREESECT):
            self.minifat: list[int] = []
            self._mini_stream = b""
            return
        raw = self._read_chain(self.first_minifat_sector)
        self.minifat = list(struct.unpack_from(f"<{len(raw) // 4}I", raw, 0))
        # The mini stream itself lives in the root entry's sector chain.
        assert self.root is not None
        if self.root.start_sector in (ENDOFCHAIN, FREESECT):
            self._mini_stream = b""
        else:
            self._mini_stream = self._read_chain(self.root.start_sector)

    def _read_mini_chain(self, start: int, size: int) -> bytes:
        parts: list[bytes] = []
        sector = start
        seen: set[int] = set()
        while sector != ENDOFCHAIN and sector <= MAXREGSECT:
            if sector in seen:
                raise OLE2Error(f"{self.name}: mini chain from {start} loops")
            if sector >= len(self.minifat):
                raise OLE2Error(
                    f"{self.name}: mini sector {sector} is outside the mini FAT "
                    f"({len(self.minifat)} entries)"
                )
            seen.add(sector)
            offset = sector * self.mini_sector_size
            chunk = self._mini_stream[offset:offset + self.mini_sector_size]
            if not chunk:
                self.warnings.append(
                    f"mini sector {sector} is past the end of the mini stream"
                )
                break
            parts.append(chunk)
            sector = self.minifat[sector]
        return b"".join(parts)[:size]

    # --- the public surface -------------------------------------------------

    def listdir(self, *, streams_only: bool = False) -> list[str]:
        """Every path in the container, depth-first, parents before children."""
        out: list[str] = []

        def walk(entry: DirEntry) -> None:
            for child in entry.children:
                if not streams_only or child.is_stream:
                    out.append(child.path)
                if child.is_storage:
                    walk(child)

        assert self.root is not None
        walk(self.root)
        return out

    def exists(self, path: str) -> bool:
        return path in self._by_path

    def entry(self, path: str) -> DirEntry:
        try:
            return self._by_path[path]
        except KeyError:
            raise KeyError(f"{self.name}: no such stream or storage: {path!r}") from None

    def size(self, path: str) -> int:
        return self.entry(path).size

    def read(self, path: str) -> bytes:
        """The bytes of one stream.

        Short streams live in the mini stream, long ones in their own sector
        chain; the cutoff is in the header ([MS-CFB] 2.2) and is 4096 in
        practice. Callers do not need to know which.
        """
        entry = self.entry(path)
        if not entry.is_stream:
            raise OLE2Error(f"{self.name}: {path!r} is a {entry.type_name}, not a stream")
        if entry.size == 0:
            return b""
        if entry.size < self.mini_cutoff:
            payload = self._read_mini_chain(entry.start_sector, entry.size)
        else:
            payload = self._read_chain(entry.start_sector, entry.size)
        if len(payload) < entry.size:
            self.warnings.append(
                f"{path}: directory says {entry.size} bytes, chain yielded {len(payload)}"
            )
        return payload

    def describe(self) -> str:
        """The container's own shape, for ``docs/photoeditor.md`` and the CLI."""
        lines = [
            f"{self.name}: compound file v{self.major_version}.{self.minor_version}, "
            f"{self.sector_size}-byte sectors, {len(self.fat)} FAT entries, "
            f"{len(self.entries)} directory entries",
        ]
        for path in self.listdir():
            entry = self.entry(path)
            # Escape the name: OLE property-set streams are named with a
            # leading U+0005, and a bare print of it looks like an ordinary
            # "SummaryInformation" that then fails to open by that name.
            shown = path.encode("unicode_escape").decode("ascii")
            if entry.is_stream:
                head = self.read(path)[:8]
                lines.append(
                    f"  {shown:<40} {entry.size:>9} bytes  {head.hex(' ')}"
                )
            else:
                lines.append(f"  {shown:<40} {'(storage)':>9}")
        for warning in self.warnings:
            lines.append(f"  warning: {warning}")
        return "\n".join(lines)


def is_ole2(path: str | Path) -> bool:
    """Whether *path* starts with the compound file signature."""
    try:
        with Path(path).open("rb") as handle:
            return handle.read(8) == MAGIC
    except OSError:
        return False
