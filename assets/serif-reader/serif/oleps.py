"""The OLE property set: ``\\x05SummaryInformation`` and its thumbnail.

Every pre-X3 Serif document carries one of these, because every application
built on MFC's ``COleDocument`` got one for free. It is the stream that says
``Serif PagePlus 7.0`` or ``Serif DrawPlus 4.0`` -- which is how the whole
legacy tier was dated -- and it is where the application stored the thumbnail
Windows Explorer used to show. That thumbnail is the only picture of the
document Serif itself drew, so it is the ground truth every reader in this
project scores itself against.

This is **not** Serif's format. It is [MS-OLEPS], Microsoft's own published
property set, and it reads identically in a ``.Spp``, a ``.ppp`` and a
``.Dpp``. It lived inside ``serif/photoplus.py`` until a second reader needed
it (JAN-105) and importing the PhotoPlus reader to get at forty lines of
Microsoft's format was the wrong shape.

What is here is only what Jan's archive exercises: one property set, one
section, ``VT_LPSTR`` strings and a ``VT_CF`` clipboard thumbnail. There is no
writer, and nothing here reaches the network.
"""

from __future__ import annotations

import io
import struct
from dataclasses import dataclass, field

__all__ = [
    "PropertySet",
    "read",
    "CF_DIB",
    "dib_length",
    "dib_image",
    "PID_TITLE",
    "PID_AUTHOR",
    "PID_LAST_AUTHOR",
    "PID_THUMBNAIL",
    "PID_APP",
]

# --- [MS-OLEPS] 2.25: the SummaryInformation property identifiers -----------

PID_TITLE = 2
PID_SUBJECT = 3
PID_AUTHOR = 4
PID_KEYWORDS = 5
PID_COMMENTS = 6
PID_LAST_AUTHOR = 8
PID_REVISION = 9
PID_THUMBNAIL = 17
PID_APP = 18

#: [MS-OLEPS] 2.15: property types. Only the two Serif actually writes.
VT_LPSTR = 30
VT_CF = 71

#: Windows clipboard format for a device-independent bitmap.
CF_DIB = 8

#: A BITMAPFILEHEADER is 14 bytes: "BM", file size, two reserved words, and
#: the offset to the pixels. Prepending one turns a bare DIB into a ``.bmp``
#: that Pillow will open -- on the clipboard there is no file, so there is no
#: file header.
_BMP_FILE_HEADER = 14

#: Offset of the section count in the property set header, and of the first
#: section's offset (which follows a 16-byte FMTID).
_OFF_SECTION_COUNT = 24
_OFF_FIRST_SECTION = 28 + 16


@dataclass
class PropertySet:
    """What one ``\\x05SummaryInformation`` stream says."""

    title: str | None = None
    subject: str | None = None
    author: str | None = None
    last_author: str | None = None
    #: The producing application, verbatim: ``"Serif DrawPlus 4.0"``.
    app: str | None = None
    #: The thumbnail as a bare DIB -- a BITMAPINFOHEADER and its pixels, with
    #: the clipboard format word stripped and the trailing slack trimmed off.
    thumbnail: bytes = b""
    warnings: list[str] = field(default_factory=list)

    def image(self):
        """The thumbnail as a Pillow image, or ``None`` if there is none."""
        return dib_image(self.thumbnail)


def read(payload: bytes) -> PropertySet:
    """Read one property set. Never raises for a malformed one."""
    found = PropertySet()
    try:
        sections, = struct.unpack_from("<I", payload, _OFF_SECTION_COUNT)
        if sections < 1:
            found.warnings.append("the property set declares no sections")
            return found
        section, = struct.unpack_from("<I", payload, _OFF_FIRST_SECTION)
        count, = struct.unpack_from("<I", payload, section + 4)
        for index in range(count):
            pid, offset = struct.unpack_from("<II", payload, section + 8 + 8 * index)
            at = section + offset
            kind, = struct.unpack_from("<I", payload, at)
            if kind == VT_LPSTR:
                _read_string(payload, at, pid, found)
            elif kind == VT_CF and pid == PID_THUMBNAIL:
                _read_thumbnail(payload, at, found)
    except struct.error as exc:
        found.warnings.append(f"SummaryInformation is malformed: {exc}")
    return found


_STRING_FIELDS = {
    PID_TITLE: "title",
    PID_SUBJECT: "subject",
    PID_AUTHOR: "author",
    PID_LAST_AUTHOR: "last_author",
    PID_APP: "app",
}


def _read_string(payload: bytes, at: int, pid: int, found: PropertySet) -> None:
    field_name = _STRING_FIELDS.get(pid)
    if field_name is None:
        return
    length, = struct.unpack_from("<I", payload, at + 4)
    text = payload[at + 8:at + 8 + length].split(b"\x00")[0]
    setattr(found, field_name, text.decode("latin-1").strip() or None)


def _read_thumbnail(payload: bytes, at: int, found: PropertySet) -> None:
    """The ``VT_CF`` thumbnail, trimmed to the DIB's own declared length.

    [MS-OLEPS] 2.11: a ``ClipboardData`` is ``Size``, then ``Format``, then
    ``Data``, and ``Size`` counts ``Format`` *and* ``Data``. So the payload
    ends at ``at + 8 + Size``, and reading it as ``at + 4 + Size`` -- which is
    what this code did while it lived in ``serif/photoplus.py`` -- cuts the
    last four bytes off every thumbnail in the archive.

    That was invisible in the ``.Spp``, whose clipboard record carries sixteen
    bytes of slack past the end of its DIB, and fatal in the two ``.Dpp``,
    whose records carry none: 21,636 bytes arrived where a 72x100 24bpp DIB
    needs 40 + 72*100*3 = 21,640, and Pillow refused the image as truncated.

    The length is then taken from the ``BITMAPINFOHEADER`` rather than from
    the record, because the record over-reports on the ``.Spp`` and a DIB
    states its own size exactly.
    """
    size, = struct.unpack_from("<I", payload, at + 4)
    blob = payload[at + 12:at + 8 + size]
    if blob[:4] == struct.pack("<I", CF_DIB):
        blob = blob[4:]
    exact = dib_length(blob)
    if exact is None:
        found.warnings.append(
            f"the thumbnail is {len(blob)} bytes and carries no "
            "BITMAPINFOHEADER this reader understands"
        )
        found.thumbnail = blob
        return
    if exact > len(blob):
        found.warnings.append(
            f"the thumbnail header asks for {exact:,} bytes and the record "
            f"holds {len(blob):,}"
        )
    found.thumbnail = blob[:exact]


def dib_length(dib: bytes) -> int | None:
    """How long *dib* says it is, header and pixels, or ``None``.

    Rows are padded to a four-byte boundary; a negative height means the rows
    are stored top-down and does not change the length.
    """
    if len(dib) < 40:
        return None
    header_size, width, height = struct.unpack_from("<Iii", dib, 0)
    bit_count, compression = struct.unpack_from("<HI", dib, 14)
    if header_size < 40 or not bit_count or compression:
        # A compressed DIB (RLE, or an embedded JPEG/PNG) does not have a
        # length that can be computed from its geometry. None of Jan's are.
        return None
    palette = (1 << bit_count) * 4 if bit_count <= 8 else 0
    stride = ((width * bit_count + 31) // 32) * 4
    return header_size + palette + stride * abs(height)


def dib_image(dib: bytes):
    """A bare DIB as a Pillow image, by giving it the file header it lacks."""
    from PIL import Image

    if len(dib) < 40:
        return None
    header_size, = struct.unpack_from("<I", dib, 0)
    bit_count, = struct.unpack_from("<H", dib, 14)
    palette = (1 << bit_count) * 4 if bit_count <= 8 else 0
    offset = _BMP_FILE_HEADER + header_size + palette
    bmp = (
        b"BM"
        + struct.pack("<IHHI", _BMP_FILE_HEADER + len(dib), 0, 0, offset)
        + dib
    )
    try:
        image = Image.open(io.BytesIO(bmp))
        image.load()
    except (OSError, SyntaxError):
        return None
    return image
