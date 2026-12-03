"""Serif's own metafile, ``.smf``, as SVG.

A ``.smf`` is a SerifXML container like every other X3-and-later Serif file --
``serif.serifxml`` opens it unchanged -- but what is inside is not a document
model. It is a *display list*: a flat sequence of ``SMR``-prefixed drawing
records, nested inside transform records, in paint order. There are no objects,
no pages and no styles, which is why this is its own small module rather than
another branch of ``serif.pageplus``.

Jan needs this because six of them are the background of one of his sites.
``ITLtd2015.wpp`` puts five coloured bands and a gradient strip down its home
page, and every one of them is a ``.smf`` that WebPlus X8 installed with itself
and never stored in the document (JAN-88). Until his install media turned up on
the Seagate drive (JAN-107) they could only be named, not drawn.

**What is implemented, and nothing more.** The six files that Jan's documents
actually reference use exactly three record classes, so exactly three are
handled:

``SMRTransform``     a 2x3 affine, with the records it applies to as children
``SMRClipOutline``   a clip region, applying to the records that follow it
``SMRPolyCurve``     one filled and/or stroked path

Anything else is skipped and *reported*, by name, through
:attr:`Metafile.unsupported` -- the same bargain the rest of this project
makes. A metafile that drew something this module cannot draw would otherwise
come out as a quietly incomplete picture, and a quietly incomplete picture is
indistinguishable from a correct one.

**Scheme colours.** A theme graphic's fill is usually a *scheme* colour: the
file carries ``SchemeIndex="6"`` beside a baked ``rgb``, and the ink the user
saw is whatever that index means in the publication the graphic was used in.
So :func:`to_svg` takes the hosting document's scheme, and falls back to the
baked value when it has none.

# verified: ``MR10005.smf`` carries ``SchemeIndex="6" rgb="4933712"``, and
4933712 decoded as the Windows ``COLORREF`` that ``decode_rgb`` documents is
``#50484b`` -- which is exactly entry 6 of ``ITLtd2015.wpp``'s own scheme.
``MR10007`` (index 0, ``#38b3a2``) and ``MR10008`` (index 1, ``#4ebfd5``)
agree the same way. Two independent readings of the same ink matching on three
files is what says the index order and the byte order are both right.

Nothing here touches the network, and nothing here runs a Serif binary.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from . import pageplus
from .serifxml import (
    IDENTITY,
    SerifContainer,
    SerifXMLError,
    apply_tint,
    apply_transform,
    decode_rgb,
    parse_array,
    parse_rect,
    parse_transform,
    pt,
)

__all__ = ["Metafile", "read", "to_svg"]

#: The records this module draws. Everything outside it is reported.
_DRAWN = {"SMRTransform", "SMRClipOutline", "SMRPolyCurve"}


def _class_of(element: ElementTree.Element) -> str:
    return (element.get("_class") or "").split("::")[-1]


def _compose(
    outer: tuple[float, float, float, float, float, float],
    inner: tuple[float, float, float, float, float, float],
) -> tuple[float, float, float, float, float, float]:
    """``outer`` then ``inner``, both in SVG ``matrix(a b c d e f)`` order."""
    a1, b1, c1, d1, e1, f1 = outer
    a2, b2, c2, d2, e2, f2 = inner
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def _polypolygons(element: ElementTree.Element) -> list[list[tuple[float, float]]]:
    """An ``<Outline><Polypolygons>`` as one point list per contour.

    ``Counts`` says how many of the flat ``Points`` list belong to each
    contour, which is the only thing that separates two rings of one clip from
    one ring drawn twice.
    """
    holder = element.find("Outline")
    if holder is None:
        return []
    contours: list[list[tuple[float, float]]] = []
    for group in holder.iter("Polypolygons"):
        for item in group.findall("_item"):
            _ptype, raw_points = parse_array(item.get("Points"))
            points: list[tuple[float, float]] = []
            for raw in raw_points:
                bits = raw.split(",")
                if len(bits) == 2:
                    points.append((pt(bits[0]), pt(bits[1])))
            _ctype, raw_counts = parse_array(item.get("Counts"))
            counts = [int(c) for c in raw_counts if c.lstrip("-").isdigit()]
            if not counts:
                if points:
                    contours.append(points)
                continue
            start = 0
            for count in counts:
                contour = points[start:start + count]
                if contour:
                    contours.append(contour)
                start += count
    return contours


def _contours_to_path(
    contours: list[list[tuple[float, float]]],
    matrix: tuple[float, float, float, float, float, float],
) -> str:
    pieces: list[str] = []
    for contour in contours:
        moved = [apply_transform(matrix, x, y) for x, y in contour]
        out = [f"M {moved[0][0]:.3f} {moved[0][1]:.3f}"]
        out += [f"L {x:.3f} {y:.3f}" for x, y in moved[1:]]
        out.append("Z")
        pieces.append(" ".join(out))
    return " ".join(pieces)


def _fill_colour(
    element: ElementTree.Element | None, scheme: list[str | None]
) -> str | None:
    """One ``<fill>`` as ``#rrggbb``, resolving a scheme index if it has one.

    A metafile writes a scheme colour as a plain ``CRGBColour`` carrying an
    extra ``SchemeIndex`` attribute -- *not* as the ``SchemeColour`` class a
    publication uses -- so ``pageplus._resolve_colour`` cannot be used here.
    The baked ``rgb`` is kept as the fallback: it is the theme's own default
    scheme, which is the right answer when the caller has no scheme to offer.
    """
    if element is None or _class_of(element) == "CFillNone":
        return None
    colour = element.find("colour")
    if colour is None:
        colour = element.find(".//colour")
    if colour is None:
        return None
    tint = colour.get("tint")
    raw_index = colour.get("SchemeIndex")
    if raw_index is not None and raw_index.lstrip("-").isdigit():
        index = int(raw_index)
        if 0 <= index < len(scheme) and scheme[index]:
            return apply_tint(scheme[index], tint)
    return apply_tint(decode_rgb(colour.get("rgb")), tint)


@dataclass
class Metafile:
    """One ``.smf``: where it came from, how big it is, and what it draws."""

    path: Path
    #: ``(left, top, right, bottom)`` in points, from the file's own ``Bounds``.
    bounds: tuple[float, float, float, float]
    #: SVG fragments, in paint order.
    shapes: list[str] = field(default_factory=list)
    #: Record classes this module does not draw, with how many of each.
    unsupported: dict[str, int] = field(default_factory=dict)

    @property
    def width(self) -> float:
        return self.bounds[2] - self.bounds[0]

    @property
    def height(self) -> float:
        return self.bounds[3] - self.bounds[1]

    @property
    def complete(self) -> bool:
        """Whether every record in the file was drawn."""
        return not self.unsupported

    def to_svg(self) -> str:
        left, top, right, bottom = self.bounds
        width = max(self.width, 0.0) or 1.0
        height = max(self.height, 0.0) or 1.0
        note = ""
        if self.unsupported:
            missed = ", ".join(
                f"{name} x{count}" for name, count in sorted(self.unsupported.items())
            )
            note = (
                f"\n<!-- {self.path.name} also holds record(s) this reader does not "
                f"draw: {missed}. What is below is the rest of the file, not all of "
                "it. -->"
            )
        body = "\n".join(self.shapes)
        return (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width:.3f}pt" height="{height:.3f}pt" '
            f'viewBox="{left:.3f} {top:.3f} {width:.3f} {height:.3f}">'
            f"{note}\n{body}\n</svg>\n"
        )


def read(path: str | Path, *, scheme_colours: list[str | None] | None = None) -> Metafile:
    """Read one ``.smf``. Raises ``SerifXMLError`` if it is not one."""
    path = Path(path)
    scheme = list(scheme_colours or [])
    with SerifContainer.open(path) as container:
        if not container.has("document.xml"):
            raise SerifXMLError(f"{path}: no document.xml, so not a Serif metafile")
        root = container.part("document.xml")
    drawing = Metafile(path=path, bounds=parse_rect(root.get("Bounds")))
    _walk(root.find("Records"), IDENTITY, None, drawing, scheme)
    return drawing


#: Prefix of the ``clipPath`` ids this module mints.
_CLIP_PREFIX = "smf-clip"


def _walk(
    records: ElementTree.Element | None,
    matrix: tuple[float, float, float, float, float, float],
    clip: str | None,
    drawing: Metafile,
    scheme: list[str | None],
) -> None:
    """Draw one ``<Records>`` list, in order, under ``matrix`` and ``clip``.

    A clip record is not a container: it applies to the records that *follow*
    it in the same list, and an outline with no contours takes the clip off
    again. So the clip travels along this loop rather than down the recursion.

    # verified: ``MR10006.smf`` holds, in one list, a ``SMRClipOutline`` with
    ``FillModes="_arr_i:1:1"`` and a 4540..15781 rectangle, then the
    ``SMRPolyCurve``, then a second ``SMRClipOutline`` with
    ``FillModes="_arr_i:0:"`` and no contours. The polycurve is -4540..19272
    wide, the file's own ``Bounds`` is 0..11242, and only clipping it to the
    first outline gives those bounds -- so the clip does apply to the following
    sibling, and the empty one does end it.
    """
    if records is None:
        return
    for element in records:
        kind = _class_of(element)
        if kind == "SMRTransform":
            inner = _compose(matrix, parse_transform(element.get("Transform")))
            _walk(element.find("Records"), inner, clip, drawing, scheme)
        elif kind == "SMRClipOutline":
            contours = _polypolygons(element)
            if not contours:
                clip = None
                continue
            path = _contours_to_path(contours, matrix)
            name = f"{_CLIP_PREFIX}-{len(drawing.shapes)}"
            drawing.shapes.append(
                f'<clipPath id="{name}" clip-rule="evenodd">'
                f'<path d="{path}"/></clipPath>'
            )
            clip = name
        elif kind == "SMRPolyCurve":
            shape = _polycurve_svg(element, matrix, clip, scheme)
            if shape:
                drawing.shapes.append(shape)
        elif kind:
            drawing.unsupported[kind] = drawing.unsupported.get(kind, 0) + 1


def _polycurve_svg(
    element: ElementTree.Element,
    matrix: tuple[float, float, float, float, float, float],
    clip: str | None,
    scheme: list[str | None],
) -> str | None:
    holder = element.find("Curve")
    if holder is None:
        return None
    pieces: list[str] = []
    for curve in holder.findall("_item"):
        if _class_of(curve) != "S2DCurve":
            continue
        segments = pageplus._curve_to_path(curve)
        if not segments:
            continue
        moved = [
            (kind, [apply_transform(matrix, x, y) for x, y in points])
            for kind, points in segments
        ]
        pieces.append(pageplus._segments_to_svg(moved, close=True))
    if not pieces:
        return None

    brush = element.find("Brush")
    pen = element.find("Pen")
    fill = _fill_colour(brush.find("fill") if brush is not None else None, scheme)
    stroke = _fill_colour(pen.find("fill") if pen is not None else None, scheme)
    width = pageplus._read_line_style(
        pen.find("linestyle") if pen is not None else None
    )
    attributes = [f'd="{" ".join(pieces)}"']
    attributes.append(f'fill="{fill}"' if fill else 'fill="none"')
    if stroke and width > 0:
        attributes.append(f'stroke="{stroke}" stroke-width="{width:.3f}"')
    # ``FillMode="1"`` is the only value in Jan's six files; it is Serif's
    # alternate (even-odd) mode, which is what makes a ring a ring.
    if element.get("FillMode") == "1":
        attributes.append('fill-rule="evenodd"')
    if clip:
        attributes.append(f'clip-path="url(#{clip})"')
    return "<path " + " ".join(attributes) + "/>"


def to_svg(path: str | Path, *, scheme_colours: list[str | None] | None = None) -> str:
    """One ``.smf`` as a standalone SVG document."""
    return read(path, scheme_colours=scheme_colours).to_svg()
