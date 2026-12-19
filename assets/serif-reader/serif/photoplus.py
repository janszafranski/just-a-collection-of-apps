"""Read a PhotoPlus image: ``.spp``, either container.

PhotoPlus changed container at X3 and kept the extension, so a ``.spp`` is one
of two completely unrelated files and :func:`read` decides which by the bytes.
Both come out as the same :class:`Document`: a layer list with pixels in it.

* **X3 and later** -- a SerifXML ZIP, pixels in JPEG XR. 41 of the 45 ``.spp``
  files on this machine, including every Serif-shipped layered asset and
  everything X8 ever saved. Read by :func:`read_serifxml`, whose own section
  below describes the parts.
* **Before X3** -- an MS-CFB compound file, pixels raw inside an MFC object
  graph. Jan's ``passports.Spp`` and the synthetic fixtures. Read by
  :func:`read_ole2`, and the rest of this docstring is about that one.

How the pre-X3 file is built, outermost first
---------------------------------------------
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

What is verified and what is not, in the pre-X3 tier
----------------------------------------------------
Jan's archive holds exactly one pre-X3 PhotoPlus document, so this half of the
reader is written to say which of its findings that one file actually proves.
(The X3-or-later half is in a far better position: those files carry Serif's
own full-resolution flattened render of themselves, so :func:`check` can hold
the reader against the application pixel for pixel. It does.)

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
  The X3-or-later container spells the mode out by name, so this gap is the
  pre-X3 tier's alone -- see :data:`BLEND_MODES`.
* **Not verified: layer offset.** No field in ``CLayer::Serialize`` has been
  identified as one, and Jan's one document is a single full-canvas layer, so
  nothing in this tier could catch a wrong answer. Every layer therefore sits
  at (0, 0) and says so. The X3-or-later container keeps the offset in the
  layer's ``Transform`` and that *is* read -- see :data:`_TRANSFORM_TX`.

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
    "BLEND_MODES",
    "Layer",
    "Document",
    "read",
    "read_ole2",
    "read_serifxml",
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
        #: Classes in the order the stream named them. This is the *reading*
        #: of the stream, not what a back-reference indexes into -- see
        #: :attr:`load_array`.
        self.classes: list[MFCClass] = []
        #: MFC's load array, which is what a back-reference tag actually
        #: indexes: classes **and** objects in one 1-based numbering. A class
        #: named for the first time takes a slot and the object that follows
        #: it takes the next one, so the n'th class is almost never at index n.
        #:
        #: # verified against ``child labour poster.Dpp``, which uses its own
        #: back-references and so proves the numbering from the inside: the
        #: file writes a second ``CGuides`` through ``0x8005`` (``CGuides`` is
        #: the fifth slot: ``CSpread`` class, ``CSpread`` object, ``CPage``
        #: class, ``CPage`` object, ``CGuides`` class), a second ``CLeTable``
        #: through ``0x8010`` and a second ``CRefColour`` through ``0x8015``.
        #: A classes-only list puts those three at 5, 8 and 10. The numbering
        #: holds as far as ``0x80ae``, which is the file's ``CPolyCurveDo``.
        self.load_array: list[MFCClass | None] = []
        #: Whether a back-reference tag was resolved.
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
        null tag. A back-reference tag resolves through :attr:`load_array`, so
        a second ``CLayer`` is recognised even though its name appears once.

        Both forms put the object that follows into the load array, because
        MFC numbers it whether or not its class had to be named: that is the
        whole reason a back-reference does not index the classes alone.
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
            self.load_array.append(found)
            self.load_array.append(None)
            return found
        if tag & MFC_CLASS_TAG:
            index = (tag & ~MFC_CLASS_TAG) - 1
            known = self.load_array[index] if 0 <= index < len(self.load_array) else None
            if not isinstance(known, MFCClass):
                raise PhotoPlusError(
                    f"class back-reference {tag:#06x} at offset {start} points at "
                    f"slot {index + 1} of the {len(self.load_array)} written so "
                    "far, which is not a class"
                )
            self.used_back_reference = True
            self.load_array.append(None)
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
        saved_loaded = len(self.load_array)
        saved_flag = self.used_back_reference
        try:
            found = self.read_class()
        except PhotoPlusError:
            return None
        finally:
            self.pos = saved
            del self.classes[saved_classes:]
            del self.load_array[saved_loaded:]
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
#: module docstring: for the OLE2 tier this is a default, not a reading.
DEFAULT_BLEND = "svg:src-over"

#: Serif's own ``BlendMode`` spellings mapped to OpenRaster operators.
#:
#: # verified: these are the 15 distinct values of the attribute across the
#: 401 layers of the 40 SerifXML ``.spp`` assets on this machine. A layer that
#: carries no ``BlendMode`` at all -- 282 of the 401 -- is Normal: Serif omits
#: the attribute at its default, the same way it omits a zero ``rgb``.
#:
#: ``Dissolve`` is the one with no operator to map to. OpenRaster has no
#: dissolve and neither does SVG compositing, because it is not a per-pixel
#: function of the two colours at all -- it is a dither of the source alpha.
#: It is left out of this table deliberately so that :attr:`Layer.blend_mode`
#: falls back to Normal and ``_check_blends`` can say so by name, rather than
#: being mapped to something that merely looks similar.
BLEND_MODES = {
    "Normal": "svg:src-over",
    "Multiply": "svg:multiply",
    "Screen": "svg:screen",
    "Overlay": "svg:overlay",
    "Darken": "svg:darken",
    "Lighten": "svg:lighten",
    "Dodge": "svg:color-dodge",
    "Burn": "svg:color-burn",
    "Hardlight": "svg:hard-light",
    "Softlight": "svg:soft-light",
    "Difference": "svg:difference",
    "Hue": "svg:hue",
    "Saturation": "svg:saturation",
    "Colour": "svg:color",
    "Luminance": "svg:luminosity",
}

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
    #: Where the layer's top-left corner sits on the canvas, in pixels, and it
    #: may be negative. 0,0 for the whole OLE2 tier, where no offset field has
    #: been found; read from the layer's own ``Transform`` in the SerifXML one.
    x: int = 0
    y: int = 0
    #: Whether PhotoPlus had this layer showing. See :data:`_STATE_VISIBLE`.
    visible: bool = True
    #: The blend mode as the file spells it, e.g. ``"Softlight"``, or ``None``
    #: for a layer that names none -- which Serif writes to mean Normal.
    #: :attr:`blend_mode` is the same thing as an OpenRaster operator.
    serif_blend: str | None = None
    #: An 8-bit layer mask, white opaque, in *canvas* space -- it has its own
    #: size and origin and in Jan's assets they differ from the layer's.
    mask: bytes = b""
    mask_width: int = 0
    mask_height: int = 0
    mask_x: int = 0
    mask_y: int = 0
    #: Grey level outside :attr:`mask`'s own rectangle. See ``_read_xml_mask``.
    mask_default: int = 0
    #: The layer's own ``FXOrigin``, which is a second statement of :attr:`x`
    #: and :attr:`y` -- see ``_TRANSFORM_TX``. ``None`` where the file has no
    #: such field, which is the whole OLE2 tier.
    fx_origin: tuple[int, int] | None = None
    #: ``"raster"``, or the Serif class of a layer that is not one --
    #: ``"CAdjustmentLayer"`` and friends, which are carried so the stack keeps
    #: its shape and are reported as a gap rather than drawn.
    kind: str = "raster"

    @property
    def opacity(self) -> float:
        return max(0.0, min(1.0, self.opacity_percent / 100.0))

    @property
    def blend_mode(self) -> str:
        """This layer's blend mode as an OpenRaster compositing operator.

        For the OLE2 tier this is always :data:`DEFAULT_BLEND`, because no
        blend-mode field has been found in it. For the SerifXML tier it is a
        reading: see :data:`BLEND_MODES`.
        """
        if self.serif_blend is None:
            return DEFAULT_BLEND
        return BLEND_MODES.get(self.serif_blend, DEFAULT_BLEND)

    @property
    def has_pixels(self) -> bool:
        return bool(self.pixels)

    @property
    def has_mask(self) -> bool:
        return bool(self.mask)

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

    def mask_image(self):
        """This layer's mask as an 8-bit Pillow image, or ``None``."""
        from PIL import Image

        if not self.mask or not (self.mask_width and self.mask_height):
            return None
        expected = self.mask_width * self.mask_height
        payload = self.mask.ljust(expected, bytes([self.mask_default]))
        return Image.frombytes("L", (self.mask_width, self.mask_height),
                               payload[:expected])


@dataclass
class Document:
    """One PhotoPlus image, as much of it as we could read."""

    path: Path
    width: int = 0
    height: int = 0
    layers: list[Layer] = field(default_factory=list)
    #: Serif's own thumbnail from ``SCFFPreview``, as stored (a TIFF) in the
    #: OLE2 tier, or ``preview.jpg`` in the SerifXML one.
    preview: bytes = b""
    #: The same thumbnail again, as the CF_DIB in SummaryInformation.
    thumbnail: bytes = b""
    #: Serif's *full-size* flattened render of the whole document, as stored --
    #: ``flattened.png``, SerifXML tier only. Unlike the thumbnail this is
    #: ground truth at the document's own resolution, which is what lets
    #: :func:`check` measure the reader against Serif pixel for pixel.
    flattened: bytes = b""
    title: str | None = None
    app: str | None = None
    #: Which container this came out of: ``"ole2"`` or ``"serifxml"``.
    container: str = "ole2"
    #: Pixels per inch, as the SerifXML document header states it. 0 when the
    #: file does not say, which is the whole OLE2 tier.
    resolution: int = 0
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
        """Serif's own thumbnail as a Pillow image, or ``None``.

        ``SCFFPreview``'s TIFF in the OLE2 tier, ``preview.jpg`` in the
        SerifXML one. Pillow identifies both from their own bytes.
        """
        from PIL import Image

        if not self.preview:
            return None
        return Image.open(io.BytesIO(self.preview))

    def flattened_image(self):
        """Serif's own full-size flattened render, or ``None``.

        SerifXML tier only, and the best ground truth this reader has anywhere:
        it is the whole document, at the document's own pixel size, rendered by
        PhotoPlus itself. See :func:`check`.
        """
        from PIL import Image

        if not self.flattened:
            return None
        return Image.open(io.BytesIO(self.flattened))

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

        **Normal only, deliberately.** Every layer is composited source-over
        whatever its :attr:`Layer.blend_mode` says, so for a document with a
        non-Normal layer in it this is an approximation and
        :meth:`blend_modes_not_composited` is how many. Two reasons it is not
        worth doing properly here: ``.ora`` carries the layers and their modes
        themselves, so the real compositor is the one in whatever opens the
        ``.ora``; and PAINTcanvas already has all fifteen of these modes in
        NumPy, so a second implementation in Pillow would be a second set of
        rounding to argue about. This exists for the ground-truth check and for
        ``--png``, not as the output.

        What it *does* honour, because each of them changes the picture rather
        than refining it: layer offsets, layer visibility, layer opacity and
        layer masks.
        """
        from PIL import Image

        if not self.width or not self.height:
            return None
        canvas = Image.new("RGBA", (self.width, self.height), (255, 255, 255, 0))
        for layer in self.layers:
            if not layer.visible:
                continue
            image = layer.image()
            if image is None:
                continue
            if image.mode != "RGBA":
                image = image.convert("RGBA")
            alpha = image.getchannel("A")
            if layer.opacity < 1.0:
                alpha = alpha.point(lambda value: int(value * layer.opacity))
            image.putalpha(alpha)
            placed = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
            placed.paste(image, (layer.x, layer.y))
            mask = self._mask_over_canvas(layer)
            if mask is not None:
                from PIL import ImageChops

                placed.putalpha(ImageChops.multiply(placed.getchannel("A"), mask))
            canvas = Image.alpha_composite(canvas, placed)
        return canvas

    def _mask_over_canvas(self, layer: Layer):
        """One layer's mask placed on the canvas, or ``None`` if it has none.

        The mask has its own rectangle, which in Jan's assets is not the
        layer's, so it is placed on a canvas-sized image of
        :attr:`Layer.mask_default` rather than pasted onto the layer.
        """
        from PIL import Image

        source = layer.mask_image()
        if source is None:
            return None
        out = Image.new("L", (self.width, self.height), layer.mask_default)
        out.paste(source, (layer.mask_x, layer.mask_y))
        return out

    def blend_modes_not_composited(self) -> list[str]:
        """Blend modes :meth:`composite` drew as Normal, worst case first.

        Empty for a document whose every layer is Normal, which is the whole
        OLE2 tier and 14 of the 40 SerifXML assets on this machine.
        """
        found = [layer.serif_blend for layer in self.layers
                 if layer.visible and layer.serif_blend
                 and layer.serif_blend != "Normal"]
        return sorted(set(found))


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
    """Read a PhotoPlus image, from either container.

    A ``.spp`` is a ZIP from X3 onwards and an MS-CFB before it, and the two
    share nothing but the extension. Which one this is is decided by the file's
    own first bytes rather than by its name, because Jan's archive has the
    pre-X3 one under ``.Spp`` and the X3-or-later one under ``.spp`` and that
    is a filesystem accident, not a rule.

    Raises :class:`PhotoPlusError` only when the container itself is neither.
    Anything wrong *inside* a readable container is recorded on the document --
    an unreadable layer is a gap with a number on it, not an exception.
    """
    path = Path(path)
    try:
        with path.open("rb") as handle:
            head = handle.read(2)
    except OSError as exc:
        raise PhotoPlusError(f"{path.name}: {exc.strerror or exc}") from exc
    if head == b"PK":
        return read_serifxml(path)
    return read_ole2(path)


def read_ole2(path: str | Path) -> Document:
    """Read a pre-X3 PhotoPlus image: the MS-CFB container. See :func:`read`."""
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


# --- the X3-or-later SerifXML container --------------------------------------

#: Parts a SerifXML ``.spp`` keeps its pixels, its stack and its renders in.
_XML_DOCUMENT = "document.xml"
_XML_LAYER_PREFIX = "Layer/"
_XML_PREVIEW = "preview.jpg"
_XML_FLATTENED = "flattened.png"

#: Bit 0 of a layer's ``State`` is whether PhotoPlus had it showing.
#:
#: # verified against Serif's own ``flattened.png``, which is the only reading
#: of this field that can be checked from the outside: ``backboards04.spp``
#: has eleven layers, ten at ``State="9"`` and one ("CD Right", a 2681x3776
#: bitmap mostly off the right edge) at ``State="8"``. Composite all eleven and
#: the result correlates +0.911 with Serif's own flattened render; drop the one
#: whose bit 0 is clear and it correlates **+1.000 at mean absolute difference
#: 0.000** -- an exact match, 3300x2550, pixel for pixel. Drawing it instead is
#: the whole of the difference between those two numbers.
#:
#: Five of the 40 assets here carry a ``State="8"`` layer. Scored both ways,
#: all layers drawn versus bit 0 honoured::
#:
#:     backboards04   +0.9103 -> +1.0000     'CD Right'
#:     backboards06   +0.8501 -> +0.9995     'rock (front)'
#:     backboards02   +0.9750 -> +0.9999     'Layer 12'
#:     metals04       +0.6296 -> +0.7125     'Layer 5', 'Layer 3'
#:     metals01       +0.3646 -> +0.3531     'Layer 14 copy 5'
#:
#: The top three are the decisive ones: every layer in them is Normal, so
#: nothing else is in the way and hiding the right layer is the whole of the
#: gain. The bottom two are dominated by blend modes this composite does not
#: apply -- ``metals01`` sits at +0.36 either way, which is why its slight move
#: the other direction is not evidence of anything. No file where the question
#: can be asked cleanly answers it any way but this one.
#:
#: What the remaining bits mean is not known; 9, 8, 11 and 35 are the four
#: values that occur, and 11 and 35 both have bit 0 set.
_STATE_VISIBLE = 0x01

#: A layer's position lives in elements 6 and 7 of its 3x3 ``Transform``.
#:
#: # verified twice over. Against ``flattened.png`` as above -- the exact match
#: is only reached with every layer at its own offset, and ``backboards04``'s
#: eleven run from (-976,-1025) to (2422,349), so top-left for all of them is
#: not a near miss. And from *inside* the file, by :data:`_FX_ORIGIN_BASE`.
_TRANSFORM_TX = 6
_TRANSFORM_TY = 7

#: What a layer's ``FXOrigin`` is measured back from: the second, independent
#: statement of the offset above, and the one check that needs nothing outside
#: the document.
#:
#: # verified: across the 403 layers of the 40 SerifXML ``.spp`` assets on this
#: machine, ``FXOrigin`` is exactly ``(1024 - tx, 1024 - ty)`` on **401**. Two
#: separately written fields agreeing on 401 layers is not a coincidence, so
#: ``_check_fx_origin`` asserts it per document and a layer that breaks it gets
#: a warning rather than being quietly trusted.
#:
#: **The two exceptions are both in ``transparency_01.spp``**, and there the
#: ``Transform`` is the one to believe: composited at the offsets this reader
#: takes from it, that file matches its own ``flattened.png`` -- so Serif wrote
#: an ``FXOrigin`` that no longer describes where the layer is. Which is the
#: whole reason this disagreement is a warning and not a correction.
_FX_ORIGIN_BASE = 1024

#: Serif's ``ColourOrder`` for the pixels inside a ``LockedBitmap``, and what
#: that means once ``JxrDecApp`` has already normalised the channels.
#:
#: # verified: compositing ``backboards04.spp`` from the decoder's output as it
#: comes gives the +1.000/0.000 exact match above; swapping red and blue first
#: gives +0.974. So ``ColourOrder="Bgr"`` describes the order *in the JPEG XR
#: stream*, which the decoder has already dealt with by the time we see a PNG,
#: and a reader that "corrects" it is the reader that breaks it.
_XML_COLOUR_ORDERS = ("Bgr", "Mono")


def read_serifxml(path: str | Path) -> Document:
    """Read an X3-or-later PhotoPlus image: the SerifXML container.

    The shape of one, from ``woods01.spp`` and the 39 other Serif-authored
    assets it was read against:

    * ``document.xml`` -- ``NumLayers``, ``DocSize`` (in **pixels**, not the
      thousandths of a point the rest of SerifXML uses), ``Resolution``,
      ``BitsPerChannel``;
    * ``Layer/1.xml`` -- the stack, **bottom layer first**, one ``<_item>``
      each, carrying name, size, offset, opacity, visibility, blend mode, an
      optional mask and an optional list of layer effects;
    * ``images/NNNNNNNN.wdp`` -- the pixels, one JPEG XR per bitmap, named by a
      ``_bin_`` reference from the layer that owns them;
    * ``preview.jpg`` and ``flattened.png`` -- Serif's own thumbnail and its own
      full-resolution flattened render. The second is why this reader can be
      checked rather than merely inspected; see :func:`check`.

    Bottom-first is measured, not assumed. Composited in the order written,
    ``backboards04.spp`` matches Serif's ``flattened.png`` exactly; composited
    in reverse it comes out a single flat colour, because the layer Serif puts
    at the bottom is opaque and covers the canvas, so the correlation is not
    merely poor but undefined. ``transparency_01.spp``, whose bottom layer does
    not cover everything, gives the number instead: +1.000 as written, +0.002
    reversed.

    What is *not* read, and is reported rather than skipped: adjustment layers
    (``CAdjustmentLayer`` and its ``AdjustmentParams``), layer effects
    (``DropShadow`` on 30 layers here) and Blend Ranges. Each is carried as a
    note so the gap arrives with the pixels.
    """
    from .serifxml import SerifContainer, SerifXMLError

    path = Path(path)
    doc = Document(path=path, container="serifxml")

    try:
        container = SerifContainer.open(path)
    except SerifXMLError as exc:
        raise PhotoPlusError(
            f"{path.name} is not a readable PhotoPlus image: {exc}"
        ) from exc

    with container:
        try:
            header = container.part(_XML_DOCUMENT)
        except SerifXMLError as exc:
            raise PhotoPlusError(f"{path.name}: {exc}") from exc

        doc.width, doc.height = _xml_pixel_pair(header.get("DocSize"))
        doc.resolution = _xml_int(header.get("Resolution"), 0)
        # :attr:`Document.title` and :attr:`Document.app` stay None here, and
        # that is the reading: unlike the OLE2 tier, which carries an OLE
        # property set, this container records neither a document title nor a
        # producer string anywhere. Filling them in from the filename would be
        # putting a guess in a field whose whole job is to report what the file
        # says -- ``serif.identify`` is where "which app, which version" is
        # answered, and it answers it from the extension and says so.
        if container.has(_XML_PREVIEW):
            doc.preview = container.binary(_XML_PREVIEW)
        if container.has(_XML_FLATTENED):
            doc.flattened = container.binary(_XML_FLATTENED)

        parts = container.numbered_parts(_XML_LAYER_PREFIX)
        if not parts:
            doc.warnings.append(
                f"the container holds no {_XML_LAYER_PREFIX}N.xml part, so it "
                "names no layers: " + ", ".join(sorted(container.names)[:8])
            )
        for name in parts:
            try:
                root = container.part(name)
            except SerifXMLError as exc:
                doc.warnings.append(f"part {name} could not be read: {exc}")
                continue
            for holder in root.iter("Layer"):
                for item in holder:
                    doc.layers.append(_read_xml_layer(container, item, doc))

        doc.container_warnings = list(container.repairs)
        handled = {_XML_DOCUMENT, _XML_PREVIEW, _XML_FLATTENED}
        doc.unread_streams = {
            name: container.size(name)
            for name in container.names
            if name not in handled and not name.startswith(_XML_LAYER_PREFIX)
            and not name.startswith("images/")
        }
        declared = _xml_int(header.get("NumLayers"), -1)

    doc.classes = sorted({layer.kind for layer in doc.layers})
    if declared >= 0 and declared != len(doc.layers):
        doc.warnings.append(
            f"the document header says {declared} layers but the stack holds "
            f"{len(doc.layers)}"
        )
    _check_fx_origin(doc)
    _check_blends(doc)
    return doc


def _xml_int(value: str | None, default: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _xml_pixel_pair(text: str | None) -> tuple[int, int]:
    """``"3300,2550"`` -> ``(3300, 2550)``.

    Not ``serifxml.parse_pair``, which divides by 1000: PhotoPlus is the one
    Serif application whose geometry is in *pixels*, because a raster document
    has no other natural unit. A document read through ``parse_pair`` would
    come out 3.3 points wide.
    """
    if not text:
        return 0, 0
    parts = text.split(",")
    if len(parts) != 2:
        return 0, 0
    return max(0, _xml_int(parts[0])), max(0, _xml_int(parts[1]))


def _xml_offset(text: str | None) -> tuple[int, int]:
    """A layer's ``Transform`` as an integer pixel offset. See the data above."""
    from .serifxml import parse_array

    typecode, items = parse_array(text)
    if typecode != "d" or len(items) != 9:
        return 0, 0
    try:
        return (round(float(items[_TRANSFORM_TX])),
                round(float(items[_TRANSFORM_TY])))
    except ValueError:
        return 0, 0


def _xml_fx_origin(text: str | None) -> tuple[int, int] | None:
    """``"1024,570"`` -> ``(1024, 570)``, or ``None`` where there is no field.

    Signed, unlike :func:`_xml_pixel_pair`: a layer far enough down the canvas
    puts its ``FXOrigin`` negative, as ``"1023,-888"`` does in ``woods01``.
    """
    if not text:
        return None
    parts = text.split(",")
    if len(parts) != 2:
        return None
    return _xml_int(parts[0]), _xml_int(parts[1])


def _read_xml_layer(container, item, doc: Document) -> Layer:
    """One ``<_item>`` of a ``Layer/N.xml`` part."""
    kind = (item.get("_class") or "").split("::")[-1] or "raster"
    width, height = _xml_pixel_pair(item.get("Size"))
    x, y = _xml_offset(item.get("Transform"))
    opacity = _xml_int(item.get("Opacity"), 100)
    state = _xml_int(item.get("State"), _STATE_VISIBLE)

    layer = Layer(
        name=item.get("Name") or "(unnamed)",
        width=width,
        height=height,
        opacity_percent=opacity if 0 <= opacity <= 100 else 100,
        flags=state,
        x=x,
        y=y,
        visible=bool(state & _STATE_VISIBLE),
        serif_blend=item.get("BlendMode"),
        fx_origin=_xml_fx_origin(item.get("FXOrigin")),
        kind=kind,
    )
    if not 0 <= opacity <= 100:
        doc.warnings.append(
            f"layer {layer.name!r}: opacity field reads {opacity}, not 0-100; "
            "treating the layer as fully opaque"
        )

    bitmap = item.find("Bitmap")
    locked = bitmap.find("LockedBitmap") if bitmap is not None else None
    if locked is None:
        layer.gap = (
            f"a {kind} carries no bitmap"
            if kind != "CLayer" else "the layer record holds no bitmap"
        )
        if kind != "CLayer":
            doc.warnings.append(
                f"layer {layer.name!r} is a {kind}, which this reader carries "
                "in the stack but does not apply"
            )
        return layer
    layer.bitmap_class = (bitmap.get("_class") or "").split("::")[-1] or None
    _read_xml_bitmap(container, locked, layer, doc)

    mask = item.find("Mask")
    if mask is not None:
        _read_xml_mask(container, mask, layer, doc)
    effects = [child.tag for child in item.findall("Effects/*")]
    if effects:
        doc.warnings.append(
            f"layer {layer.name!r} carries {len(effects)} layer effect(s) this "
            "reader does not apply: " + ", ".join(sorted(set(effects)))
        )
    return layer


def _read_xml_bitmap(container, locked, layer: Layer, doc: Document) -> None:
    """The pixels one ``<LockedBitmap>`` points at, decoded out of JPEG XR.

    The declared ``Width``/``Height`` are checked against the decoder's own
    reading of the stream rather than trusted, which is the same invariant the
    OLE2 path gets from ``width x height x depth/8 == declared``: if the two
    disagree we have the wrong member and saying so beats 33 MB of plausible
    pixels at the wrong stride.
    """
    member = _xml_member(locked.get("Image"))
    depth = _xml_int(locked.get("bitDepth"), 0)
    declared = (_xml_int(locked.get("Width")), _xml_int(locked.get("Height")))
    order = locked.get("ColourOrder")
    layer.bits_per_pixel = depth

    if declared != (0, 0) and declared != (layer.width, layer.height):
        doc.warnings.append(
            f"layer {layer.name!r}: the layer says {layer.width}x{layer.height} "
            f"but its bitmap says {declared[0]}x{declared[1]}; using the bitmap's"
        )
        layer.width, layer.height = declared
    if order not in _XML_COLOUR_ORDERS:
        doc.warnings.append(
            f"layer {layer.name!r}: ColourOrder is {order!r}, which is neither "
            + " nor ".join(_XML_COLOUR_ORDERS)
            + "; the channels are taken as the decoder hands them over"
        )
    if depth not in PIXEL_MODES:
        layer.gap = (
            f"{depth} bits per pixel; this reader handles "
            + ", ".join(str(bits) for bits in sorted(PIXEL_MODES))
        )
        doc.warnings.append(f"layer {layer.name!r}: {layer.gap}")
        return

    image = _decode_member(container, member, layer, doc)
    if image is None:
        return
    if image.size != (layer.width, layer.height):
        layer.gap = (
            f"the layer declares {layer.width}x{layer.height} but "
            f"{member} decodes to {image.size[0]}x{image.size[1]}"
        )
        doc.warnings.append(f"layer {layer.name!r}: {layer.gap}")
        return

    # Back to the raw bytes the rest of this module already speaks, so that
    # Layer.image(), composite() and every consumer of them stay one code path
    # across both containers. 32bpp goes out as BGRA because that is what
    # PIXEL_MODES says a 32bpp PhotoPlus layer is.
    if depth == 32:
        layer.pixels = image.convert("RGBA").tobytes("raw", "BGRA")
    elif depth == 24:
        layer.pixels = image.convert("RGB").tobytes("raw", "BGR")
    else:
        layer.pixels = image.convert("L").tobytes()
    del image


def _read_xml_mask(container, mask, layer: Layer, doc: Document) -> None:
    """One layer's ``<Mask>``: an 8-bit region, in canvas space.

    ``DefaultColour`` is the grey level *outside* the mask's own ``Rect``, and
    it matters: the mask rectangle is the canvas in most of Jan's assets but
    the layer it masks is often bigger, so what happens beyond the rectangle
    decides whether the overhang shows.
    """
    locked = mask.find("Bitmap/LockedBitmap")
    if locked is None:
        doc.warnings.append(
            f"layer {layer.name!r} is masked but its mask carries no bitmap"
        )
        return
    rect = (mask.get("Rect") or "0,0,0,0").split(",")
    left, top = (_xml_int(rect[0]), _xml_int(rect[1])) if len(rect) == 4 else (0, 0)
    offset_x, offset_y = _xml_offset(mask.get("Transform"))
    layer.mask_x, layer.mask_y = left + offset_x, top + offset_y
    layer.mask_default = _xml_int(mask.get("DefaultColour"), 0) & 0xFF
    layer.mask_width = _xml_int(locked.get("Width"))
    layer.mask_height = _xml_int(locked.get("Height"))

    image = _decode_member(container, _xml_member(locked.get("Image")), layer, doc)
    if image is None:
        layer.mask_width = layer.mask_height = 0
        return
    if image.size != (layer.mask_width, layer.mask_height):
        doc.warnings.append(
            f"layer {layer.name!r}: its mask declares "
            f"{layer.mask_width}x{layer.mask_height} but decodes to "
            f"{image.size[0]}x{image.size[1]}; the mask was not applied"
        )
        layer.mask_width = layer.mask_height = 0
        return
    layer.mask = image.convert("L").tobytes()


def _xml_member(reference: str | None) -> str:
    r"""``"_bin_images\00000003.wdp"`` -> ``"images/00000003.wdp"``.

    The ``_bin_`` prefix is SerifXML's marker for "this attribute names a
    binary part rather than holding a value", and the separator is a Windows
    backslash in every one of the 442 references on this machine.
    """
    if not reference:
        return ""
    name = reference.replace("\\", "/")
    prefix = "_bin_"
    if name.startswith(prefix):
        name = name[len(prefix):]
    return name


def _decode_member(container, member: str, layer: Layer, doc: Document):
    """One ``images/`` member as a Pillow image, or ``None`` with a reason."""
    import io

    from PIL import Image, UnidentifiedImageError

    from . import jpegxr

    if not member:
        layer.gap = "its bitmap names no picture to read"
        doc.warnings.append(f"layer {layer.name!r}: {layer.gap}")
        return None
    if not container.has(member):
        layer.gap = f"its bitmap names {member}, which is not in the container"
        doc.warnings.append(f"layer {layer.name!r}: {layer.gap}")
        return None

    payload = container.binary(member)
    if not jpegxr.is_jpegxr(member):
        try:
            return Image.open(io.BytesIO(payload))
        except (UnidentifiedImageError, OSError) as exc:
            layer.gap = f"{member} is not a picture this reader can open: {exc}"
            doc.warnings.append(f"layer {layer.name!r}: {layer.gap}")
            return None

    reason = jpegxr.unavailable_reason()
    if reason:
        layer.gap = f"{member} is JPEG XR and {reason}"
        doc.warnings.append(f"layer {layer.name!r}: {layer.gap}")
        return None
    png = jpegxr.decode_png(member, payload)
    if png is None:
        layer.gap = f"{member} is JPEG XR and the decoder would not read it"
        doc.warnings.append(f"layer {layer.name!r}: {layer.gap}")
        return None
    return Image.open(io.BytesIO(png))


def _check_fx_origin(doc: Document) -> None:
    """Hold the offset reading up against the file's second opinion on it.

    See :data:`_TRANSFORM_TX`. This is the one check in the SerifXML path that
    needs nothing outside the document, so unlike the ``flattened.png``
    comparison it runs on every read.
    """
    for layer in doc.layers:
        origin = layer.fx_origin
        if origin is None:
            continue
        expected = (_FX_ORIGIN_BASE - layer.x, _FX_ORIGIN_BASE - layer.y)
        if origin != expected:
            doc.warnings.append(
                f"layer {layer.name!r}: it is placed at ({layer.x}, {layer.y}) "
                f"from its Transform, but its own FXOrigin {origin} implies "
                f"{(_FX_ORIGIN_BASE - origin[0], _FX_ORIGIN_BASE - origin[1])}; "
                "the two disagree, so check this layer's position by eye"
            )


def _check_blends(doc: Document) -> None:
    """Say which blend modes were read but have no operator to map to."""
    unmapped = sorted({
        layer.serif_blend for layer in doc.layers
        if layer.serif_blend and layer.serif_blend not in BLEND_MODES
    })
    if unmapped:
        doc.warnings.append(
            "blend mode(s) with no OpenRaster equivalent, written as Normal: "
            + ", ".join(unmapped)
        )


# --- the ground-truth check -------------------------------------------------

def check(doc: Document, grid: int | None = None):
    """Score the reader's own composite against Serif's own render of it.

    This is the PagePlus arrangement from ``serif/previewcheck.py`` applied to
    the raster tier, and it is here for the same reason: counting layers can
    only report what the reader *found*. A document whose pixel offsets were
    four bytes out would still report one layer at 1113x1520 and still produce
    a 2.9 MB ``.ora`` -- of noise. The correlation is what notices.

    **The two tiers give very different ground truth, and this prefers the
    better one.** A pre-X3 ``.Spp`` carries a 73x100 thumbnail, so the check is
    coarse by necessity. A SerifXML ``.spp`` carries ``flattened.png`` --
    Serif's own render of the whole document at the document's own resolution.
    Against that the comparison is not an approximation at all: on
    ``backboards04.spp`` this reader's composite matches it at correlation
    +1.000 and mean absolute difference 0.000. So when a flattened render is
    present it is used, and at a finer grid, because there is no thumbnail
    blur to hide behind.

    A document with a non-Normal blend mode in it will not match, and that is
    :meth:`Document.composite` being honest rather than this being wrong: ask
    :meth:`Document.blend_modes_not_composited` before reading the number.

    Returns a :class:`serif.previewcheck.Comparison`, or raises
    :class:`serif.previewcheck.PreviewMissing` when the file carries nothing to
    check against.
    """
    from .previewcheck import GRID, PreviewMissing, compare

    truth = doc.flattened_image()
    if truth is None:
        truth = doc.preview_image() or doc.thumbnail_image()
        grid = GRID if grid is None else grid
    elif grid is None:
        #: Both images are the full document here, so the grid can be fine
        #: enough to localise a misplaced layer rather than only a missing one.
        grid = 128
    if truth is None:
        raise PreviewMissing(f"{doc.path.name} carries no preview image")
    composite = doc.composite()
    if composite is None:
        raise PreviewMissing(f"{doc.path.name} produced no image to compare")

    def png(image) -> bytes:
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, format="PNG")
        return buffer.getvalue()

    return compare(png(composite), png(truth), grid=grid)


# --- reporting ---------------------------------------------------------------

def describe(doc: Document) -> str:
    """One document, in enough detail to tell whether it read correctly."""
    lines = [
        f"{doc.path.name}",
        f"  container    {doc.container}",
        f"  title        {doc.title or '(untitled)'}",
        f"  app          {doc.app or '(the file does not say)'}",
        f"  canvas       {doc.width} x {doc.height} px"
        + (f" at {doc.resolution} dpi" if doc.resolution else ""),
        f"  layers       {len(doc.layers)}, "
        f"{len(doc.layers_with_pixels)} with pixels, "
        f"{doc.pixel_bytes:,} bytes of pixel data",
    ]
    for index, layer in enumerate(doc.layers, 1):
        detail = (
            f"{layer.width}x{layer.height} at ({layer.x}, {layer.y}), "
            f"{layer.bits_per_pixel}bpp, opacity {layer.opacity_percent}%, "
            f"{layer.blend_mode}"
            + ("" if layer.visible else ", hidden")
            + (f", masked {layer.mask_width}x{layer.mask_height}"
               if layer.has_mask else "")
        )
        lines.append(f"  layer {index:<6} {layer.name!r}: {detail}")
        if layer.gap:
            lines.append(f"    NOT READ   {layer.gap}")
    lines += [
        f"  preview      {len(doc.preview):,} bytes"
        if doc.preview else "  preview      none",
        f"  flattened    {len(doc.flattened):,} bytes of Serif's own render"
        if doc.flattened else "  flattened    none",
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
