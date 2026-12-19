"""The SerifXML container, and the primitive value types inside it.

Everything from the X3 generation onwards -- PhotoPlus, PagePlus, DrawPlus and
WebPlus alike -- is a ZIP archive of XML parts whose root element is
``SerifXML version="1.0"``. This module is the one place that knows how to open
that container and how to read Serif's scalar encodings; the per-app document
models (``serif.pageplus``) sit on top of it and only deal in meaning.

Three things in here were established by reading Jan's own documents rather
than from any specification, because no public specification exists. Each is
marked ``# verified:`` with what it was checked against, so a later surprise
can be traced back to the evidence rather than argued about.

Nothing here touches the network, and nothing here reads a Serif binary.
"""

from __future__ import annotations

import re
import struct
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

__all__ = [
    "SerifContainer",
    "SerifXMLError",
    "UNITS_PER_POINT",
    "apply_tint",
    "decode_cmyk",
    "decode_rgb",
    "parse_array",
    "parse_pair",
    "parse_rect",
    "parse_transform",
    "pt",
    "repair_picture",
]


class SerifXMLError(Exception):
    """The container is not a readable SerifXML document."""


#: Serif stores all geometry as integers in thousandths of a PostScript point.
#:
#: # verified: every ``PageSize size=`` in Jan's 24 SerifXML documents is
#: ``595275,841889`` for A4, and A4 is 595.276 x 841.890 pt. Dividing by 1000
#: also lands ``Height="10000"`` on the 10 pt body text that PagePlus shows.
UNITS_PER_POINT = 1000.0

_SERIFXML_ROOT = "SerifXML"

#: The C0 control characters XML 1.0 forbids outright -- there is not even a
#: character reference for them -- yet which Serif writes raw into story text.
#: Everything below 0x20 except tab, newline and carriage return.
#:
#: # verified: across Jan's 24 SerifXML containers exactly one byte value
#: offends, 0x16, twice, both in ``ladystella2.wpp``'s ``story.xml`` and both
#: alone in a paragraph of their own. Two bytes cost that file all 190 of its
#: stories and left 387 text frames blank, because one ``ParseError`` discards
#: a whole part.
_FORBIDDEN_C0 = bytes(b for b in range(0x20) if b not in (0x09, 0x0A, 0x0D))
_FORBIDDEN_C0_RE = re.compile(b"[" + re.escape(_FORBIDDEN_C0) + b"]")

# "_arr_<typecode>:<count>:<item>;<item>;..."  Items may themselves contain
# commas (a point is "x,y"), so the separator is the semicolon only.
_ARRAY_RE = re.compile(r"^_arr_(\w+):(\d+):(.*)$", re.S)


def pt(value: float | int | str | None, default: float = 0.0) -> float:
    """One Serif geometry integer as points."""
    if value is None or value == "":
        return default
    try:
        return float(value) / UNITS_PER_POINT
    except (TypeError, ValueError):
        return default


def parse_array(text: str | None) -> tuple[str, list[str]]:
    """``"_arr_d:6:1;0;0;0;1;5"`` -> ``("d", ["1", "0", "0", "0", "1", "5"])``.

    The declared count is believed over the item count only to the extent of
    being returned; a mismatch is the caller's problem to notice, because
    truncating or padding here would silently invent geometry.
    """
    if not text:
        return "", []
    match = _ARRAY_RE.match(text.strip())
    if not match:
        return "", []
    typecode, _count, body = match.groups()
    if body == "":
        return typecode, []
    return typecode, body.split(";")


def parse_pair(text: str | None, default: tuple[float, float] = (0.0, 0.0)) -> tuple[float, float]:
    """``"595275,841889"`` -> that size in points."""
    if not text:
        return default
    parts = text.split(",")
    if len(parts) != 2:
        return default
    return pt(parts[0]), pt(parts[1])


def parse_rect(
    text: str | None,
    default: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
) -> tuple[float, float, float, float]:
    """``BBox``/``Rect``/``PathBBox`` -> ``(left, top, right, bottom)`` in points.

    # verified: in ``Publication1a.ppp`` the spread's ``BBox`` bottom (805889)
    is exactly the bottom edge of the lowest frame on the page, and its top
    (113074) the top edge of the highest. So y increases *downwards*, the same
    direction as SVG and PDF, and no axis flip is needed anywhere.
    """
    if not text:
        return default
    parts = text.split(",")
    if len(parts) != 4:
        return default
    return pt(parts[0]), pt(parts[1]), pt(parts[2]), pt(parts[3])


#: The identity transform, in SVG's ``matrix(a b c d e f)`` order.
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def parse_transform(text: str | None) -> tuple[float, float, float, float, float, float]:
    """A Serif ``Transform`` as an SVG ``matrix()`` tuple.

    Serif writes ``_arr_d:6:a;b;e;c;d;f`` -- two rows of a 2x3 affine, so
    ``x' = a*x + b*y + e`` and ``y' = c*x + d*y + f``. SVG's ``matrix(a b c d e
    f)`` means ``x' = a*x + c*y + e``, i.e. *column*-major, so the middle two
    elements swap. Translations are unaffected, which is exactly why this is
    worth a comment: a wrong order here is invisible on the 90% of objects that
    are axis-aligned and silently mirrors every rotated one.

    # verified: ``horrorSIG.ppp`` spread 2 holds a rotated QuickShape with
    ``1;0.0286;...;-0.0286;...`` -- a +b/-c pair, which is a rotation only when
    read in the row-major order above.
    """
    typecode, items = parse_array(text)
    if typecode != "d" or len(items) != 6:
        return IDENTITY
    try:
        a, b, e, c, d, f = (float(v) for v in items)
    except ValueError:
        return IDENTITY
    # Offsets are geometry and so are in thousandths of a point; the four
    # scale/rotate terms are plain ratios and must not be divided.
    return (a, c, b, d, e / UNITS_PER_POINT, f / UNITS_PER_POINT)


def apply_transform(
    matrix: tuple[float, float, float, float, float, float],
    x: float,
    y: float,
) -> tuple[float, float]:
    """Map one point through an SVG-order matrix."""
    a, b, c, d, e, f = matrix
    return a * x + c * y + e, b * x + d * y + f


def decode_rgb(value: str | int | None) -> str | None:
    """A ``CRGBColour rgb=`` integer as ``#rrggbb``.

    # verified: Serif's own colour names in ``document.xml`` pin the byte
    order -- ``name="Red" rgb="255"``, ``name="Green" rgb="65280"``,
    ``name="Blue" rgb="16711680"``. So the low byte is red: it is Windows
    ``COLORREF`` (0x00bbggrr), not the 0xrrggbb a reader would assume.
    """
    if value is None or value == "":
        return None
    try:
        packed = int(value)
    except (TypeError, ValueError):
        return None
    red = packed & 0xFF
    green = (packed >> 8) & 0xFF
    blue = (packed >> 16) & 0xFF
    return f"#{red:02x}{green:02x}{blue:02x}"


def decode_cmyk(value: str | int | None) -> str | None:
    """A ``CCMYKColour kymc=`` integer as ``#rrggbb``.

    The attribute name is the byte order, low byte first: K, Y, M, C.

    # verified: ``name="Cyan" kymc="4278190080"`` is 0xFF000000 -> C=255, and
    ``name="Yellow" kymc="65280"`` is 0x0000FF00 -> Y=255.

    The conversion to RGB is the naive one, deliberately. A colour-managed
    conversion needs the document's ICC profile, and Jan's files mostly say
    ``ICCProfile="(none)"``; pretending to more accuracy than that would be
    worse than being obviously approximate.
    """
    if value is None or value == "":
        return None
    try:
        packed = int(value)
    except (TypeError, ValueError):
        return None
    k = (packed & 0xFF) / 255.0
    y = ((packed >> 8) & 0xFF) / 255.0
    m = ((packed >> 16) & 0xFF) / 255.0
    c = ((packed >> 24) & 0xFF) / 255.0
    red = round(255 * (1 - min(1.0, c + k)))
    green = round(255 * (1 - min(1.0, m + k)))
    blue = round(255 * (1 - min(1.0, y + k)))
    return f"#{red:02x}{green:02x}{blue:02x}"


def decode_mono(element: ElementTree.Element) -> str | None:
    """``CMonoColour`` -- a single greyscale channel."""
    raw = element.get("grey", element.get("mono", element.get("value")))
    if raw is None:
        # A bare <colour _class="CMonoColour"/> with no channel is black, the
        # same way a bare CRGBColour is: Serif omits zero-valued attributes.
        return "#000000"
    try:
        level = int(raw) & 0xFF
    except (TypeError, ValueError):
        return None
    return f"#{level:02x}{level:02x}{level:02x}"


def apply_tint(colour: str | None, tint: str | int | None) -> str | None:
    """A Serif ``tint`` applied to the ink it sits beside.

    ``tint`` is a sibling attribute of ``kymc``/``rgb``/``index`` on the same
    ``<colour>`` element, running -100..+100, and it was thrown away. Two of
    valposter's shapes are the same ``CCMYKColour name="Serif 10-08"`` with the
    same ``kymc`` and tints of 23 and 36, so they came out as one identical
    saturated blue where Serif's own preview shows two distinguishable pale
    ones. **234 non-zero tints across 16 of the 19 publications.**

    # verified: back-solved from Serif's own thumbnail of valposter, which is
    the only specification available offline. Sampling the two shapes gives
    (129, 196, 237) at tint 23 and (154, 207, 241) at tint 36. Reading a
    positive tint as *blend toward white by t%* and inverting gives a base ink
    of (91.4, 178.4, 231.6) from the first and (97.2, 180.0, 233.1) from the
    second -- two different tints of one ink agreeing to within six levels,
    which a wrong rule would not do. Negative tints are read as the mirror,
    darkening toward black by |t|%.

    What this does *not* fix is the ink itself: the same arithmetic puts the
    true base near (94, 179, 232) against the (82, 229, 255) ``decode_cmyk``
    returns. That gap is the deliberate naive CMYK conversion documented
    there, and it is a separate question from the tint.
    """
    if colour is None or tint in (None, ""):
        return colour
    try:
        amount = int(tint)
    except (TypeError, ValueError):
        return colour
    if amount == 0:
        return colour
    fraction = max(-100, min(100, amount)) / 100.0
    target = 255 if fraction > 0 else 0
    weight = abs(fraction)
    channels = (colour[1:3], colour[3:5], colour[5:7])
    try:
        levels = [int(channel, 16) for channel in channels]
    except ValueError:
        return colour
    mixed = [round(level + (target - level) * weight) for level in levels]
    return "#%02x%02x%02x" % tuple(mixed)


@dataclass
class SerifContainer:
    """An open SerifXML document: its parts, and an index of its objects.

    Serif's XML is a serialised object graph, not a tree: an element carrying
    ``_id`` is a definition, and ``_ref`` elsewhere -- *in any part* -- points
    at it. Styles, stories and bitmap resources are all reached that way, so
    the index has to span the whole archive rather than one part.
    """

    path: Path
    _zip: zipfile.ZipFile
    _parsed: dict[str, ElementTree.Element]
    _ids: dict[str, ElementTree.Element] | None = None
    #: What had to be worked around to parse this container at all. A document
    #: model should copy these into its own warnings: they are statements about
    #: the file, and the reader stayed silent about them for too long.
    repairs: list[str] = field(default_factory=list)

    @classmethod
    def open(cls, path: str | Path) -> SerifContainer:
        path = Path(path)
        try:
            archive = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError) as exc:
            raise SerifXMLError(f"{path}: not a readable ZIP container ({exc})") from exc
        return cls(path=path, _zip=archive, _parsed={})

    def close(self) -> None:
        self._zip.close()

    def __enter__(self) -> SerifContainer:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # --- parts ---------------------------------------------------------------

    @property
    def names(self) -> list[str]:
        return self._zip.namelist()

    def has(self, name: str) -> bool:
        return name in self._zip.namelist()

    def binary(self, name: str) -> bytes:
        return self._zip.read(name)

    def size(self, name: str) -> int:
        """A part's uncompressed size, without reading it.

        For saying "and this is what I did not read, in bytes" about a
        container whose unread parts run to 16 MB apiece.
        """
        try:
            return self._zip.getinfo(name).file_size
        except KeyError:
            return 0

    def part(self, name: str) -> ElementTree.Element:
        """One XML part, parsed and cached. Raises ``SerifXMLError``."""
        cached = self._parsed.get(name)
        if cached is not None:
            return cached
        try:
            raw = self._zip.read(name)
        except KeyError as exc:
            raise SerifXMLError(f"{self.path}: no part named {name}") from exc
        # Serif writes a UTF-8 BOM ahead of the XML declaration, which
        # ElementTree rejects when handed bytes.
        raw = raw.lstrip(b"\xef\xbb\xbf")
        try:
            root = ElementTree.fromstring(raw)
        except ElementTree.ParseError as exc:
            # Before blaming the file, try the one malformation Serif is known
            # to write: a raw C0 control character in the middle of text. XML
            # has no way to carry one, so it has to go -- but dropping two
            # unprintable bytes is a far smaller loss than dropping the part
            # they sit in, which is how one file lost all of its text.
            repaired, dropped = _FORBIDDEN_C0_RE.subn(b"", raw)
            if not dropped:
                raise SerifXMLError(f"{self.path}: part {name} is not valid XML ({exc})") from exc
            try:
                root = ElementTree.fromstring(repaired)
            except ElementTree.ParseError:
                raise SerifXMLError(f"{self.path}: part {name} is not valid XML ({exc})") from exc
            codes = ", ".join(sorted({f"0x{m[0]:02x}" for m in _FORBIDDEN_C0_RE.findall(raw)}))
            self.repairs.append(
                f"Part {name} is not well-formed XML: it carries {dropped} control "
                f"character(s) ({codes}) that XML cannot represent. They were dropped "
                "so the rest of the part could be read."
            )
        if root.tag != _SERIFXML_ROOT:
            raise SerifXMLError(
                f"{self.path}: part {name} has root <{root.tag}>, expected <SerifXML>"
            )
        self._parsed[name] = root
        return root

    def optional_part(self, name: str) -> ElementTree.Element | None:
        """Like :meth:`part`, but ``None`` for a part that is absent."""
        if not self.has(name):
            return None
        return self.part(name)

    def numbered_parts(self, prefix: str) -> list[str]:
        """``spreads/1.xml``, ``spreads/2.xml``, ... in numeric order.

        Sorting matters: ``spreads/10.xml`` sorts before ``spreads/2.xml``
        lexically, which would silently reorder the pages of any document with
        ten or more of them -- and six of Jan's have sixteen.
        """
        found: list[tuple[int, str]] = []
        for name in self._zip.namelist():
            if not name.startswith(prefix) or not name.endswith(".xml"):
                continue
            stem = name[len(prefix):-len(".xml")]
            found.append((int(stem) if stem.isdigit() else 1 << 30, name))
        return [name for _order, name in sorted(found)]

    # --- the object graph ----------------------------------------------------

    def _build_index(self) -> dict[str, ElementTree.Element]:
        index: dict[str, ElementTree.Element] = {}
        for name in self._zip.namelist():
            if not name.endswith(".xml"):
                continue
            try:
                root = self.part(name)
            except SerifXMLError:
                continue
            for element in root.iter():
                identifier = element.get("_id")
                if identifier is not None and identifier not in index:
                    index[identifier] = element
        return index

    def resolve(self, element: ElementTree.Element | None) -> ElementTree.Element | None:
        """Follow ``_ref`` to its definition; pass a definition straight back.

        Returns ``None`` for a dangling reference rather than raising, because a
        20-year-old document with one broken link should still open.
        """
        if element is None:
            return None
        ref = element.get("_ref")
        if ref is None:
            return element
        if self._ids is None:
            self._ids = self._build_index()
        return self._ids.get(ref)

    def by_id(self, identifier: str) -> ElementTree.Element | None:
        if self._ids is None:
            self._ids = self._build_index()
        return self._ids.get(identifier)


def colour_of(element: ElementTree.Element | None) -> str | None:
    """A Serif ``<colour>``/``<BkgrndCol>`` element as ``#rrggbb``.

    Scheme colours are *not* resolved here -- they are an index into the
    document's palette, which only ``serif.pageplus`` has. It returns ``None``
    for them so the caller can look the index up rather than guess a colour.
    Their ``tint`` is applied by that caller, after the index is resolved.
    """
    if element is None:
        return None
    kind = (element.get("_class") or "").split("::")[-1]
    if kind == "CRGBColour":
        base = decode_rgb(element.get("rgb", "0"))
    elif kind == "CCMYKColour":
        base = decode_cmyk(element.get("kymc", "0"))
    elif kind == "CMonoColour":
        base = decode_mono(element)
    elif kind == "CRegistrationColour":
        base = "#000000"
    else:
        return None
    return apply_tint(base, element.get("tint"))


# --- pictures the container stores in a shape nothing else reads --------------

#: The size of a ``BITMAPFILEHEADER``: "BM", total size, two reserved shorts,
#: and the offset of the pixels. 14 bytes, and the only thing standing between
#: five of Jan's pictures and any renderer on this machine.
_BMP_FILE_HEADER = 14

#: ``BITMAPINFOHEADER`` and its successors, by their leading size field.
#: Anything else is not a DIB and is left alone.
_DIB_HEADER_SIZES = {40, 52, 56, 108, 124}


def repair_picture(name: str, payload: bytes) -> bytes:
    """One picture out of the container, in a shape a renderer will accept.

    **A Serif ``.bmp`` member is not a BMP file.** It is the *DIB* -- a
    ``BITMAPINFOHEADER``, its palette and its pixels -- with the 14-byte
    ``BITMAPFILEHEADER`` left off, which is how Windows passes a bitmap around
    in memory and is not a file any decoder will open. Written out verbatim it
    is a picture nothing can draw.

    # verified: all five ``.bmp`` members across Jan's archive start with the
    bytes ``28 00 00 00`` -- decimal 40, a ``BITMAPINFOHEADER`` size field --
    rather than with ``BM``. ``horrorSIG68.ppp``'s is 1600x956 at 24bpp, and
    its pixel data is exactly 1600*956*3 bytes long, so the header is the only
    thing missing. With the 14 bytes prepended Inkscape draws it; without them
    it reports "Unrecognised image file format".

    Everything else is returned unchanged, and JPEG XR (``.wdp``) still does
    not belong here: a ``.wdp`` member is not damaged, so there is no header to
    put back, and "repair" was never the right word for it.

    What *was* wrong in this docstring until 3 Dec 2026 is the reason it gave.
    It said there is simply no JPEG XR decoder on this machine (JAN-92,
    JAN-98) -- true when it was written, and a claim about an install rather
    than about a format. ``jxrlib`` ships ``JxrDecApp``, ImageMagick's JPEG XR
    delegate has always shelled out to it, and one ``pacman`` away a ``.wdp``
    decodes. Doing it is :mod:`serif.jpegxr`'s job and not this function's: it
    is a conversion with a subprocess and a cache behind it, and this function
    is fourteen bytes of header and no I/O at all (JAN-115).
    """
    if not name.lower().endswith((".bmp", ".dib")):
        return payload
    if payload[:2] == b"BM" or len(payload) < 40:
        return payload
    try:
        header_size, width, height, _planes, bits = struct.unpack("<Iii HH", payload[:16])
        colours_used = struct.unpack("<I", payload[32:36])[0]
    except struct.error:
        return payload
    if header_size not in _DIB_HEADER_SIZES:
        return payload
    palette = 0
    if bits <= 8:
        palette = (colours_used or (1 << bits)) * 4
    offset = _BMP_FILE_HEADER + header_size + palette
    total = _BMP_FILE_HEADER + len(payload)
    return b"BM" + struct.pack("<IHHI", total, 0, 0, offset) + payload
