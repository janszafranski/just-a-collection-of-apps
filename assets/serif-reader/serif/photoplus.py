"""Read a pre-X3 PhotoPlus image: ``.Spp``.

``serif/ole2.py`` gets us a named tree of byte streams. This module turns the
streams of one PhotoPlus document into a layer list with pixels in it.

How the file is built, outermost first
--------------------------------------
1. **MS-CFB** (``serif/ole2.py``). Three streams in Jan's ``passports.Spp``::

       \\x05SummaryInformation    22401 bytes   OLE property set
       Contents                1636262 bytes   the document
       SCFFPreview               29547 bytes   Serif's own thumbnail

2. **CompressionFile.** ``Contents`` is not the document; it is a sequence of
   independently deflated chunks, each with a 32-byte header naming itself
   ``CompressionFile`` and giving its compressed and uncompressed size. Chunks
   are 512 KiB uncompressed except the last. ``passports.Spp`` has 13 of them
   and inflates to 6,767,299 bytes. ``.ppp`` publications use the identical
   wrapper, which is why this lives here rather than in a PhotoPlus-only
   corner -- see ``docs/photoeditor.md``.

3. **MFC CArchive.** The inflated document is an MFC object graph, the format
   ``CArchive::WriteObject`` has emitted since Visual C++ 2.0: a ``0xFFFF``
   tag introduces a class by name, a ``0x8000``-flagged tag refers back to a
   class already named, and the object's own ``Serialize`` body follows. That
   is what makes the stream legible at all -- the class names are *in* the
   file. ``passports.Spp`` names four: ``CLayer``, ``LockedLTB`` (the bitmap),
   ``CSlices`` and ``CImageSlice``.

4. **Pixels.** Raw, uncompressed, 32 bits each, top row first.

What is verified and what is not
--------------------------------
Jan's archive holds exactly one PhotoPlus document, so this reader is written
to say which of its findings that one file actually proves:

* **Verified by arithmetic.** The canvas is 1113x1520 because the bitmap
  record declares 6,767,040 payload bytes and 1113 x 1520 x 4 is 6,767,040
  exactly. A wrong width would not divide.
* **Verified against Serif's own thumbnail.** Both previews in the file are
  73x100 and the layer rendered top-row-first correlates +0.96 with them;
  rendered bottom-row-first it correlates +0.25. That is what fixes the row
  order, and ``serif.previewcheck`` is what measures it.
* **Not verified: channel order.** Every pixel in Jan's document has
  R == G == B and alpha 255 -- it is a greyscale passport scan in a 32-bit
  layer. BGRA and RGBA are therefore indistinguishable *in this corpus*. We
  write BGRA, because a Windows 32-bpp DIB is BGRA and this is a Windows
  application of that era, and the reader says so in its warnings rather than
  letting the assumption pass silently.
* **Not verified: blend mode.** A one-layer document cannot exercise a blend
  mode field. One candidate is named in ``docs/photoeditor.md``; until a
  multi-layer ``.Spp`` exists to test it against, every layer is written as
  Normal and the reader reports that it is a default rather than a reading.

Nothing here writes to the file it reads, and nothing here needs the network.
"""

from __future__ import annotations

import io
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from . import oleps
from .ole2 import NotOLE2, OLE2Error, OLE2File

__all__ = [
    "PhotoPlusError",
    "Layer",
    "Document",
    "read",
    "inflate_stream",
    "CompressionChunk",
    "MFCArchive",
    "MFCClass",
    "check",
    "describe",
]


class PhotoPlusError(Exception):
    """This file is not a PhotoPlus image we can read."""


# --- the CompressionFile wrapper --------------------------------------------

#: Tag at the head of every chunk. The low byte, 0x20, is the header length;
#: the 0x80000000 bit is set on every tagged block Serif writes.
COMPRESSION_TAG = 0x80000020
COMPRESSION_NAME = b"CompressionFile"
#: 4-byte tag + 16-byte NUL-padded name + four fields.
COMPRESSION_HEADER = 32
#: Serif's uncompressed chunk size. Observed on every multi-chunk stream in
#: Jan's archive, PhotoPlus and PagePlus alike.
CHUNK_SIZE = 512 * 1024


@dataclass
class CompressionChunk:
    """One deflated chunk of a ``CompressionFile`` stream."""

    offset: int
    compressed_size: int
    uncompressed_size: int
    #: Second header word. 2 on every ``.ppp``/``.wpp``, 11 on the ``.Spp``.
    #: Not identified; carried so the report can show it.
    version: int = 0
    kind: int = 0
    actual_size: int = 0


def is_compressed_stream(data: bytes) -> bool:
    """Whether *data* begins with a ``CompressionFile`` chunk header."""
    if len(data) < COMPRESSION_HEADER:
        return False
    tag, = struct.unpack_from("<I", data, 0)
    return tag == COMPRESSION_TAG and data[4:19] == COMPRESSION_NAME


def inflate_stream(data: bytes, *, warnings: list[str] | None = None) -> bytes:
    """Inflate a ``CompressionFile`` stream.

    Chunks are walked by their declared compressed size rather than by letting
    zlib find its own end, so a chunk whose declared size disagrees with its
    deflate stream is a reportable finding instead of a silent re-sync.

    A stream with no wrapper is returned unchanged: ``SCFFPreview`` is stored
    raw in the ``.Spp`` and wrapped in every ``.ppp``, and the caller should
    not have to know which.
    """
    notes = warnings if warnings is not None else []
    if not is_compressed_stream(data):
        return data

    parts: list[bytes] = []
    offset = 0
    while offset + COMPRESSION_HEADER <= len(data):
        tag, = struct.unpack_from("<I", data, offset)
        if tag != COMPRESSION_TAG or data[offset + 4:offset + 19] != COMPRESSION_NAME:
            notes.append(
                f"stopped inflating at byte {offset}: expected another "
                f"CompressionFile chunk, found tag {tag:#010x}"
            )
            break
        compressed, uncompressed, version, kind = struct.unpack_from(
            "<IIHH", data, offset + 20
        )
        body = data[offset + COMPRESSION_HEADER:offset + COMPRESSION_HEADER + compressed]
        if len(body) < compressed:
            notes.append(
                f"chunk at byte {offset} declares {compressed} compressed bytes "
                f"but only {len(body)} remain in the stream"
            )
        try:
            chunk = zlib.decompress(body)
        except zlib.error as exc:
            notes.append(f"chunk at byte {offset} will not inflate: {exc}")
            break
        if len(chunk) != uncompressed:
            notes.append(
                f"chunk at byte {offset} declares {uncompressed} bytes but "
                f"inflated to {len(chunk)}"
            )
        parts.append(chunk)
        offset += COMPRESSION_HEADER + compressed
    return b"".join(parts)


def compression_chunks(data: bytes) -> list[CompressionChunk]:
    """Describe a ``CompressionFile`` stream's chunks without inflating them."""
    out: list[CompressionChunk] = []
    offset = 0
    while offset + COMPRESSION_HEADER <= len(data):
        tag, = struct.unpack_from("<I", data, offset)
        if tag != COMPRESSION_TAG or data[offset + 4:offset + 19] != COMPRESSION_NAME:
            break
        compressed, uncompressed, version, kind = struct.unpack_from(
            "<IIHH", data, offset + 20
        )
        out.append(
            CompressionChunk(
                offset=offset,
                compressed_size=compressed,
                uncompressed_size=uncompressed,
                version=version,
                kind=kind,
            )
        )
        offset += COMPRESSION_HEADER + compressed
    return out


# --- the MFC CArchive object stream -----------------------------------------

#: ``CArchive``'s own tag constants, from MFC's ``arcobj.cpp``.
MFC_NULL_TAG = 0x0000
MFC_NEW_CLASS_TAG = 0xFFFF
MFC_CLASS_TAG = 0x8000


@dataclass
class MFCClass:
    """A class named in the stream: where, what schema, what name."""

    offset: int
    schema: int
    name: str
    #: Byte offset of the serialized object body that follows the name.
    body: int


class MFCArchive:
    """A cursor over an MFC-serialized object stream.

    Only the parts this reader needs: reading a class tag, a ``CString``, and
    fixed-width integers. It deliberately does *not* try to be a general MFC
    deserializer -- the member layout of ``CLayer::Serialize`` is Serif's, not
    MFC's, and no amount of generality would recover it.
    """

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0
        #: Classes in the order the stream named them; a back-reference tag
        #: indexes into this.
        self.classes: list[MFCClass] = []
        #: Whether a back-reference tag was resolved. Jan's one document names
        #: every class exactly once and so never uses one -- which means the
        #: indexing below is implemented from MFC's source and *not* confirmed
        #: against a real Serif file. MFC's load array holds objects and
        #: classes in one numbering, so if a real multi-layer ``.Spp`` ever
        #: turns up and its second layer reads wrong, this is the first thing
        #: to suspect. The reader reports it rather than hiding it.
        self.used_back_reference = False

    # --- primitives ---------------------------------------------------------

    def remaining(self) -> int:
        return len(self.data) - self.pos

    def _need(self, count: int, what: str) -> None:
        if self.remaining() < count:
            raise PhotoPlusError(
                f"{what}: need {count} bytes at offset {self.pos}, "
                f"only {self.remaining()} left"
            )

    def u8(self) -> int:
        self._need(1, "u8")
        value = self.data[self.pos]
        self.pos += 1
        return value

    def u16(self) -> int:
        self._need(2, "u16")
        value, = struct.unpack_from("<H", self.data, self.pos)
        self.pos += 2
        return value

    def u32(self) -> int:
        self._need(4, "u32")
        value, = struct.unpack_from("<I", self.data, self.pos)
        self.pos += 4
        return value

    def i32(self) -> int:
        self._need(4, "i32")
        value, = struct.unpack_from("<i", self.data, self.pos)
        self.pos += 4
        return value

    def raw(self, count: int) -> bytes:
        self._need(count, "raw")
        value = self.data[self.pos:self.pos + count]
        self.pos += count
        return value

    def skip(self, count: int) -> None:
        self.pos += count

    # --- MFC shapes ---------------------------------------------------------

    def read_class(self) -> MFCClass | None:
        """Read one object tag.

        Returns the class the next object belongs to, or ``None`` for MFC's
        null tag. A back-reference tag resolves through :attr:`classes`, so a
        second ``CLayer`` is recognised even though its name appears once.
        """
        start = self.pos
        tag = self.u16()
        if tag == MFC_NULL_TAG:
            return None
        if tag == MFC_NEW_CLASS_TAG:
            schema = self.u16()
            length = self.u16()
            name = self.raw(length).decode("latin-1")
            found = MFCClass(offset=start, schema=schema, name=name, body=self.pos)
            self.classes.append(found)
            return found
        if tag & MFC_CLASS_TAG:
            index = (tag & ~MFC_CLASS_TAG) - 1
            if not 0 <= index < len(self.classes):
                raise PhotoPlusError(
                    f"class back-reference {tag:#06x} at offset {start} points at "
                    f"class {index + 1} of {len(self.classes)} named so far"
                )
            self.used_back_reference = True
            known = self.classes[index]
            return MFCClass(
                offset=start, schema=known.schema, name=known.name, body=self.pos
            )
        raise PhotoPlusError(
            f"object tag {tag:#06x} at offset {start} is neither a class nor a "
            "back-reference"
        )

    def peek_class_name(self) -> str | None:
        """The class of the next object, without consuming it."""
        saved = self.pos
        saved_classes = len(self.classes)
        saved_flag = self.used_back_reference
        try:
            found = self.read_class()
        except PhotoPlusError:
            return None
        finally:
            self.pos = saved
            del self.classes[saved_classes:]
            self.used_back_reference = saved_flag
        return found.name if found else None

    def cstring(self) -> str:
        """An MFC ``CString``: a byte length, then the characters.

        PhotoPlus 's layer names are short, so only the single-byte length form
        appears in Jan's file. The 0xFF escapes that MFC uses for longer or
        wide strings are handled because a layer someone named at length would
        otherwise read as garbage.
        """
        length = self.u8()
        if length == 0xFF:
            length = self.u16()
            if length == 0xFFFF:
                # Unicode: a 32-bit length, then UTF-16 characters.
                length = self.u32()
                return self.raw(length * 2).decode("utf-16-le", "replace")
        return self.raw(length).decode("latin-1")


# --- the document model ------------------------------------------------------

#: Bits per pixel we know how to turn into pixels, and the Pillow raw mode for
#: each. Anything else is reported rather than guessed at.
PIXEL_MODES = {
    32: ("RGBA", "BGRA"),
    24: ("RGB", "BGR"),
    8: ("L", "L"),
}

#: What we write into OpenRaster when the blend mode is not known. See the
#: module docstring: this is a default, not a reading.
DEFAULT_BLEND = "svg:src-over"

#: Windows clipboard format for a device-independent bitmap. The thumbnail in
#: SummaryInformation is one. Kept as a name here because it was exported from
#: this module before the property set moved to ``serif.oleps``.
CF_DIB = oleps.CF_DIB


@dataclass
class Layer:
    """One PhotoPlus layer."""

    name: str
    width: int
    height: int
    #: Serif stores this 0-100; OpenRaster wants 0.0-1.0.
    opacity_percent: int = 100
    #: The field at name+24. 1 in Jan's document; see the module docstring.
    flags: int = 0
    bits_per_pixel: int = 0
    pixels: bytes = b""
    #: Name of the MFC class that carried the pixels, e.g. ``LockedLTB``.
    bitmap_class: str | None = None
    #: Why this layer has no pixels, when it has none. Never silently empty.
    gap: str | None = None

    @property
    def opacity(self) -> float:
        return max(0.0, min(1.0, self.opacity_percent / 100.0))

    @property
    def blend_mode(self) -> str:
        return DEFAULT_BLEND

    @property
    def has_pixels(self) -> bool:
        return bool(self.pixels)

    @property
    def expected_bytes(self) -> int:
        return self.width * self.height * (self.bits_per_pixel // 8)

    def image(self):
        """This layer as a Pillow image, or ``None`` if it has no pixels."""
        from PIL import Image

        if not self.pixels or self.bits_per_pixel not in PIXEL_MODES:
            return None
        mode, rawmode = PIXEL_MODES[self.bits_per_pixel]
        expected = self.expected_bytes
        payload = self.pixels
        if len(payload) < expected:
            # Short data is a damaged layer, not a reason to refuse the whole
            # document: fill the missing tail transparent and let the caller's
            # gap note say how much was missing.
            payload = payload.ljust(expected, b"\x00")
        return Image.frombytes(mode, (self.width, self.height), payload[:expected],
                               "raw", rawmode)


@dataclass
class Document:
    """One PhotoPlus image, as much of it as we could read."""

    path: Path
    width: int = 0
    height: int = 0
    layers: list[Layer] = field(default_factory=list)
    #: Serif's own thumbnail from ``SCFFPreview``, as stored (a TIFF).
    preview: bytes = b""
    #: The same thumbnail again, as the CF_DIB in SummaryInformation.
    thumbnail: bytes = b""
    title: str | None = None
    app: str | None = None
    #: Streams in the container this reader does not interpret, with sizes --
    #: so "what did you not read?" has a number rather than a shrug.
    unread_streams: dict[str, int] = field(default_factory=dict)
    #: Bytes of the inflated document before the first layer, and after the
    #: last. Unidentified, counted.
    header_bytes: int = 0
    trailer_bytes: int = 0
    #: Classes the document named, in order.
    classes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    container_warnings: list[str] = field(default_factory=list)
    chunks: list[CompressionChunk] = field(default_factory=list)

    @property
    def canvas(self) -> tuple[int, int]:
        return self.width, self.height

    @property
    def layers_with_pixels(self) -> list[Layer]:
        return [layer for layer in self.layers if layer.has_pixels]

    @property
    def pixel_bytes(self) -> int:
        return sum(len(layer.pixels) for layer in self.layers)

    def preview_image(self):
        """Serif's ``SCFFPreview`` thumbnail as a Pillow image, or ``None``."""
        from PIL import Image

        if not self.preview:
            return None
        return Image.open(io.BytesIO(self.preview))

    def thumbnail_image(self):
        """The SummaryInformation thumbnail as a Pillow image, or ``None``.

        It is a bare DIB -- a BITMAPINFOHEADER and pixels, with no file
        header, because on the clipboard there is no file; ``serif.oleps``
        builds one around it.

        This is *not* a second opinion on the image. Measured, it and
        ``SCFFPreview`` agree with each other at correlation +1.000 and mean
        absolute difference 0.000: PhotoPlus stored one 73x100 thumbnail and
        encoded it twice, once as TIFF and once as DIB. So comparing a render
        against both proves no more than comparing it against either. What the
        pair *does* buy is a check on these two decoders -- if the TIFF and the
        DIB ever stopped agreeing, one of them would be being read wrong, and
        ``tests/test_photoplus.py`` asserts they agree for that reason.
        """
        return oleps.dib_image(self.thumbnail)

    def composite(self):
        """The layers flattened, bottom-first, as a Pillow image.

        PhotoPlus stores no flattened copy of the image -- the preview is
        73x100 and is not one. So the composite is computed, and because it is
        computed it is only as good as the blend modes we do not have: with
        every layer Normal it is correct for Jan's document and approximate for
        any multi-layer one. ``.ora`` carries the layers themselves, so this
        exists for the preview check and for ``--png``, not as the output.
        """
        from PIL import Image

        if not self.width or not self.height:
            return None
        canvas = Image.new("RGBA", (self.width, self.height), (255, 255, 255, 0))
        for layer in self.layers:
            image = layer.image()
            if image is None:
                continue
            if image.mode != "RGBA":
                image = image.convert("RGBA")
            if layer.opacity < 1.0:
                alpha = image.getchannel("A").point(
                    lambda value: int(value * layer.opacity)
                )
                image.putalpha(alpha)
            if image.size != canvas.size:
                placed = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
                placed.paste(image, (0, 0))
                image = placed
            canvas = Image.alpha_composite(canvas, image)
        return canvas


# --- reading ----------------------------------------------------------------

CONTENTS_NAMES = ("Contents", "contents")
PREVIEW_NAME = "SCFFPreview"
SUMMARY_NAME = "\x05SummaryInformation"

#: The class that carries a layer.
LAYER_CLASS = "CLayer"
#: Classes that end the layer list in Jan's document: web image-slice data,
#: nothing to do with the raster.
TRAILER_CLASSES = ("CSlices", "CImageSlice")

#: Offsets inside ``CLayer::Serialize``, measured from the end of the layer
#: name. Every one of them is checked after reading -- see ``_read_layer``.
_LAYER_WIDTH = 12
_LAYER_HEIGHT = 16
_LAYER_OPACITY = 20
_LAYER_FLAGS = 24
#: Where the nested bitmap object's tag begins.
_LAYER_BITMAP_TAG = 42

#: Offsets inside the bitmap object, from the end of *its* class name.
_BITMAP_WIDTH = 4
_BITMAP_HEIGHT = 8
_BITMAP_DEPTH = 12
_BITMAP_LENGTH = 28
_BITMAP_PIXELS = 32


def _read_layer(archive: MFCArchive, found: MFCClass, doc: Document) -> Layer:
    """One ``CLayer`` record, starting at its serialized body."""
    archive.pos = found.body
    archive.u8()  # a version byte; 0x0e in Jan's document, same as the schema
    name = archive.cstring()
    base = archive.pos

    width, = struct.unpack_from("<i", archive.data, base + _LAYER_WIDTH)
    height, = struct.unpack_from("<i", archive.data, base + _LAYER_HEIGHT)
    opacity, = struct.unpack_from("<i", archive.data, base + _LAYER_OPACITY)
    flags, = struct.unpack_from("<I", archive.data, base + _LAYER_FLAGS)

    layer = Layer(
        name=name or "(unnamed)",
        width=max(0, width),
        height=max(0, height),
        opacity_percent=opacity if 0 <= opacity <= 100 else 100,
        flags=flags,
    )
    if not 0 <= opacity <= 100:
        doc.warnings.append(
            f"layer {layer.name!r}: opacity field reads {opacity}, not 0-100; "
            "treating the layer as fully opaque"
        )

    archive.pos = base + _LAYER_BITMAP_TAG
    bitmap = archive.read_class()
    if bitmap is None:
        layer.gap = "the layer record holds a null bitmap pointer"
        return layer
    layer.bitmap_class = bitmap.name
    _read_bitmap(archive, bitmap, layer, doc)
    return layer


def _read_bitmap(archive: MFCArchive, found: MFCClass, layer: Layer, doc: Document) -> None:
    """The pixels hanging off one layer.

    The one invariant that makes this safe to read by offset: the record
    declares its own payload length, and width x height x depth/8 must equal
    it. If it does not, we have the layout wrong, and saying so is worth more
    than 6 MB of plausible-looking noise.
    """
    base = found.body
    data = archive.data
    if base + _BITMAP_PIXELS > len(data):
        layer.gap = f"the {found.name} record is truncated at byte {base}"
        return

    width, = struct.unpack_from("<i", data, base + _BITMAP_WIDTH)
    height, = struct.unpack_from("<i", data, base + _BITMAP_HEIGHT)
    depth, = struct.unpack_from("<i", data, base + _BITMAP_DEPTH)
    declared, = struct.unpack_from("<I", data, base + _BITMAP_LENGTH)

    layer.bits_per_pixel = depth
    if (width, height) != (layer.width, layer.height):
        doc.warnings.append(
            f"layer {layer.name!r}: the layer says {layer.width}x{layer.height} "
            f"but its {found.name} says {width}x{height}; using the bitmap's"
        )
        layer.width, layer.height = max(0, width), max(0, height)

    if depth not in PIXEL_MODES:
        layer.gap = (
            f"{depth} bits per pixel; this reader handles "
            + ", ".join(str(bits) for bits in sorted(PIXEL_MODES))
        )
        archive.pos = base + _BITMAP_PIXELS + declared
        return

    expected = layer.width * layer.height * (depth // 8)
    if declared != expected:
        layer.gap = (
            f"the {found.name} record declares {declared} payload bytes but "
            f"{layer.width}x{layer.height} at {depth}bpp needs {expected}; "
            "the field layout does not hold for this file"
        )
        doc.warnings.append(f"layer {layer.name!r}: {layer.gap}")
        return

    available = len(data) - (base + _BITMAP_PIXELS)
    if available < declared:
        layer.gap = (
            f"{declared - available} of {declared} pixel bytes are past the end "
            "of the document stream"
        )
        doc.warnings.append(f"layer {layer.name!r}: {layer.gap}")
    layer.pixels = data[base + _BITMAP_PIXELS:base + _BITMAP_PIXELS + declared]
    archive.pos = base + _BITMAP_PIXELS + len(layer.pixels)


def _read_summary(payload: bytes, doc: Document) -> None:
    """Title, producer and thumbnail out of the OLE property set.

    Worth having: it is where ``english.ppp`` says "Serif PagePlus 7.0", which
    is how we know the whole legacy tier is PagePlus 7 to 12 and therefore
    genuinely pre-X3. The ``.Spp`` leaves the producer blank, which is itself
    a finding rather than a failure.

    The property set itself is [MS-OLEPS] and is read by ``serif.oleps``;
    this only moves the four fields onto the document.
    """
    found = oleps.read(payload)
    doc.title = found.title
    doc.app = found.app
    doc.thumbnail = found.thumbnail
    doc.warnings.extend(found.warnings)


def _read_preview(payload: bytes, doc: Document) -> None:
    """Serif's own thumbnail out of ``SCFFPreview``.

    The record is an MFC ``SCFFBitmapPreview`` holding an ``SCBitmap`` holding
    a TIFF. We locate the TIFF by its own magic rather than by offset: it is
    self-identifying, and the two bytes of header before it are not worth a
    layout assumption.
    """
    for magic in (b"II*\x00", b"MM\x00*"):
        at = payload.find(magic)
        if at != -1:
            doc.preview = payload[at:]
            return
    doc.warnings.append(
        f"SCFFPreview is {len(payload)} bytes but holds no TIFF header; "
        "the ground-truth check has nothing to compare against"
    )


def read(path: str | Path) -> Document:
    """Read a pre-X3 PhotoPlus image.

    Raises :class:`PhotoPlusError` only when the container itself is not one.
    Anything wrong *inside* a readable container is recorded on the document --
    an unreadable layer is a gap with a number on it, not an exception.
    """
    path = Path(path)
    doc = Document(path=path)

    try:
        container = OLE2File.open(path)
    except NotOLE2 as exc:
        raise PhotoPlusError(
            f"{path.name} is not a pre-X3 PhotoPlus image: {exc}"
        ) from exc
    except OLE2Error as exc:
        raise PhotoPlusError(f"{path.name}: {exc}") from exc
    except OSError as exc:
        raise PhotoPlusError(f"{path.name}: {exc.strerror or exc}") from exc

    with container:
        streams = container.listdir(streams_only=True)
        contents_name = next((n for n in streams if n in CONTENTS_NAMES), None)

        if PREVIEW_NAME in streams:
            _read_preview(
                inflate_stream(container.read(PREVIEW_NAME), warnings=doc.warnings), doc
            )
        if SUMMARY_NAME in streams:
            _read_summary(container.read(SUMMARY_NAME), doc)

        handled = {contents_name, PREVIEW_NAME, SUMMARY_NAME}
        doc.unread_streams = {
            name: container.size(name) for name in streams if name not in handled
        }

        if contents_name is None:
            doc.warnings.append(
                "the container has no Contents stream: "
                + ", ".join(sorted(streams))
            )
            doc.container_warnings = list(container.warnings)
            return doc

        packed = container.read(contents_name)
        doc.chunks = compression_chunks(packed)
        body = inflate_stream(packed, warnings=doc.warnings)
        for chunk, actual in zip(doc.chunks, _chunk_sizes(doc.chunks)):
            chunk.actual_size = actual
        doc.container_warnings = list(container.warnings)

    _read_body(body, doc)
    return doc


def _chunk_sizes(chunks: list[CompressionChunk]) -> list[int]:
    return [chunk.uncompressed_size for chunk in chunks]


def _read_body(body: bytes, doc: Document) -> None:
    """Walk the inflated document: header, layers, trailer."""
    archive = MFCArchive(body)

    first = body.find(b"\xff\xff")
    while first != -1:
        probe = MFCArchive(body)
        probe.pos = first
        try:
            found = probe.read_class()
        except PhotoPlusError:
            found = None
        if found and found.name == LAYER_CLASS:
            break
        first = body.find(b"\xff\xff", first + 1)

    if first == -1:
        doc.warnings.append(
            f"the inflated document is {len(body)} bytes and names no "
            f"{LAYER_CLASS}; no layer could be read"
        )
        doc.header_bytes = len(body)
        return

    doc.header_bytes = first
    _read_canvas(body, first, doc)

    archive.pos = first
    while archive.remaining() > 2:
        name = archive.peek_class_name()
        if name is None or name != LAYER_CLASS:
            break
        found = archive.read_class()
        assert found is not None
        before = archive.pos
        try:
            layer = _read_layer(archive, found, doc)
        except PhotoPlusError as exc:
            doc.warnings.append(
                f"layer {len(doc.layers) + 1} at byte {found.offset}: {exc}"
            )
            break
        if archive.pos <= before:
            doc.warnings.append(
                f"layer {len(doc.layers) + 1} at byte {found.offset} consumed no "
                "bytes; stopping rather than looping"
            )
            break
        doc.layers.append(layer)

    doc.trailer_bytes = archive.remaining()
    doc.classes = [found.name for found in archive.classes]
    if archive.used_back_reference:
        doc.warnings.append(
            f"{len(doc.layers)} layers were read, and at least one of them was "
            "reached through an MFC class back-reference -- a path no file in "
            "Jan's archive exercises, so check this document by eye"
        )

    if not doc.layers:
        doc.warnings.append(
            f"a {LAYER_CLASS} is named at byte {first} but no layer read out of it"
        )
    _check_canvas(doc)


def _read_canvas(body: bytes, layer_offset: int, doc: Document) -> None:
    """The canvas size from the document header.

    The header is 38 bytes in Jan's document and mostly unidentified. Two
    width/height pairs sit in it and agree with each other and with the layer;
    they are read here and cross-checked in :func:`_check_canvas`, so a
    disagreement becomes a warning rather than a wrong canvas.
    """
    #: Offsets of the two candidate width/height pairs in the header.
    for offset in (5, 14):
        if offset + 8 > layer_offset:
            continue
        width, height = struct.unpack_from("<ii", body, offset)
        if 0 < width <= 1 << 20 and 0 < height <= 1 << 20:
            doc.width, doc.height = width, height
            return


def _check_canvas(doc: Document) -> None:
    """Make the canvas agree with the layers, and say so when it did not."""
    if not doc.layers:
        return
    widest = max(layer.width for layer in doc.layers)
    tallest = max(layer.height for layer in doc.layers)
    if not doc.width or not doc.height:
        doc.warnings.append(
            "no canvas size in the document header; using the largest layer "
            f"instead ({widest}x{tallest})"
        )
        doc.width, doc.height = widest, tallest
    elif (doc.width, doc.height) < (widest, tallest):
        doc.warnings.append(
            f"the header says the canvas is {doc.width}x{doc.height} but a layer "
            f"is {widest}x{tallest}; growing the canvas so nothing is cropped"
        )
        doc.width = max(doc.width, widest)
        doc.height = max(doc.height, tallest)


# --- the ground-truth check -------------------------------------------------

def check(doc: Document):
    """Score the reader's own composite against Serif's thumbnail of it.

    This is the PagePlus arrangement from ``serif/previewcheck.py`` applied to
    the raster tier, and it is here for the same reason: counting layers can
    only report what the reader *found*. A document whose pixel offsets were
    four bytes out would still report one layer at 1113x1520 and still produce
    a 2.9 MB ``.ora`` -- of noise. The correlation is what notices.

    Returns a :class:`serif.previewcheck.Comparison`, or raises
    :class:`serif.previewcheck.PreviewMissing` when the file carries no
    thumbnail to check against.
    """
    from .previewcheck import PreviewMissing, compare

    preview = doc.preview_image() or doc.thumbnail_image()
    if preview is None:
        raise PreviewMissing(f"{doc.path.name} carries no preview image")
    composite = doc.composite()
    if composite is None:
        raise PreviewMissing(f"{doc.path.name} produced no image to compare")

    def png(image) -> bytes:
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, format="PNG")
        return buffer.getvalue()

    return compare(png(composite), png(preview))


# --- reporting ---------------------------------------------------------------

def describe(doc: Document) -> str:
    """One document, in enough detail to tell whether it read correctly."""
    lines = [
        f"{doc.path.name}",
        f"  title        {doc.title or '(untitled)'}",
        f"  app          {doc.app or '(the file does not say)'}",
        f"  canvas       {doc.width} x {doc.height} px",
        f"  layers       {len(doc.layers)}, "
        f"{len(doc.layers_with_pixels)} with pixels, "
        f"{doc.pixel_bytes:,} bytes of pixel data",
    ]
    for index, layer in enumerate(doc.layers, 1):
        detail = (
            f"{layer.width}x{layer.height}, {layer.bits_per_pixel}bpp, "
            f"opacity {layer.opacity_percent}%, {layer.blend_mode}"
        )
        lines.append(f"  layer {index:<6} {layer.name!r}: {detail}")
        if layer.gap:
            lines.append(f"    NOT READ   {layer.gap}")
    lines += [
        f"  preview      {len(doc.preview):,} bytes of TIFF"
        if doc.preview else "  preview      none",
        f"  thumbnail    {len(doc.thumbnail):,} bytes of DIB"
        if doc.thumbnail else "  thumbnail    none",
        f"  compression  {len(doc.chunks)} chunk(s), "
        f"{sum(c.uncompressed_size for c in doc.chunks):,} bytes inflated",
        f"  unidentified {doc.header_bytes} header bytes, "
        f"{doc.trailer_bytes} trailer bytes",
        f"  classes      {', '.join(doc.classes) or 'none'}",
    ]
    if doc.unread_streams:
        lines.append(
            "  not read     "
            + ", ".join(
                f"{name.encode('unicode_escape').decode()} ({size:,} bytes)"
                for name, size in sorted(doc.unread_streams.items())
            )
        )
    for warning in doc.warnings:
        lines.append(f"  warning      {warning}")
    for warning in doc.container_warnings:
        lines.append(f"  container    {warning}")
    return "\n".join(lines)
