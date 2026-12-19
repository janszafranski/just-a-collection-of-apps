"""A document model for PagePlus (and WebPlus) SerifXML publications.

This is the module the whole project was waiting on real files for. It turns one
of Jan's ``.ppp`` documents into pages, layers and objects with his text, his
colours and his images attached -- the structure, not a picture of it.

What it reads, in the order the container presents it:

``summary.xml``       which app and version wrote the file, title, page count
``document.xml``      page size, and the colour scheme that scheme-indexed
                      fills refer to
``stylesheet.xml``    the named paragraph/character styles, with inheritance
``story/N.xml``       the text, as paragraphs of runs
``spreads/N.xml``     one spread per page: layers, and the objects on them
``masterspreads/N``   the objects a page inherits from its master
``resources.xml``     bitmap resources, mapping an object to a ZIP member

Scope, stated rather than implied: **this reads the SerifXML era only.** 21 of
Jan's 46 documents are the pre-X3 OLE2 era and this module will refuse them
cleanly -- see ``docs/format-findings.md`` for why that tier is a separate job.

Every object on a page is accounted for. Classes with no geometry support yet
become ``kind="unsupported"`` carrying their Serif class name, so that
``serif-inspect --report`` can count exactly what is missing instead of a page
quietly losing objects. That count is the honest measure of this reader.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from . import webobjects
from .identify import ERA_SERIFXML, identify
from .serifxml import (
    IDENTITY,
    SerifContainer,
    SerifXMLError,
    apply_tint,
    colour_of,
    decode_rgb,
    parse_pair,
    parse_rect,
    parse_transform,
    pt,
)

__all__ = [
    "Column",
    "Document",
    "GalleryImage",
    "Layer",
    "Link",
    "NavItem",
    "Object",
    "Page",
    "Paragraph",
    "Story",
    "StyleSheet",
    "TextRun",
    "read",
]

# --- which Serif classes we understand ---------------------------------------

#: Text frames. A frame carries no text itself: it points at a story, and
#: several frames may point at the *same* story when the text is linked.
_FRAME_CLASSES = {"Frame", "ArtTextObject"}
#: Tables. A table is not a frame with one story -- it is a *container* of
#: cells, each of which is its own frame with its own story, and reading it as
#: a frame finds no ``Layout`` and no ``Column`` and places nothing at all.
_TABLE_CLASSES = {"TableObject"}
#: Placed images. ``PictureObject`` is the picture *frame* -- in Jan's files it
#: is often an empty placeholder with no resource attached, which is a real
#: state of his documents and not a failure to read one.
#: ``ECommBitmapButtonObject`` is a WebPlus shopping-cart button, which is a
#: bitmap with a hyperlink on it and nothing else.
_BITMAP_CLASSES = {
    "BitmapObject", "PictureObject", "CGalleryImage", "SMetaFileObject",
    "ECommBitmapButtonObject",
}
#: Shapes with real path geometry inside them.
_CURVE_CLASSES = {"PolyCurveObject", "CurveObject", "DrawingObject"}
#: Parametric shapes -- rectangles, ellipses and the rest of the QuickShape set.
_QUICKSHAPE_CLASSES = {"QuickShape"}
#: Containers whose children are objects in their own right.
#:
#: A WebPlus rollover is *not* one of them, which is what it looks like: it is
#: a picture with one image per pointer state, and reading it as a group found
#: no children and drew nothing. 125 of them across Jan's sites, including the
#: photomontage that is the whole middle of ``IT-Ltd2.wpp``'s home page.
_GROUP_CLASSES = {"GroupObject", "LogoObject"}

#: Child elements of a layer that are structure, not objects on the page.
_NOT_OBJECTS = {
    "Info", "HorizontalGuides", "VerticalGuides", "MasterSpreads", "LineStyle",
    "WrapOutline", "Pages", "WebPageProperties", "Layout", "NumberFormat",
    "BrushFill", "PenFill", "Columns", "Qs", "PolyCurve", "ClipArea",
}

#: Paragraph alignment. Inferred, not documented: the only value that appears
#: on a style named "Title" in Jan's files is 2, and a centred title is the
#: PagePlus default -- which fixes the order as Left/Right/Centre/Justify.
_ALIGNMENT = {0: "left", 1: "right", 2: "center", 3: "justify"}

#: Vertical alignment inside a table cell. ``VAlignType`` appears on
#: ``TableCellProxy`` and on nothing else in Jan's archive -- never on a
#: ``Frame`` -- so it is read here and not on the general frame path.
#:
#: # verified: every centred cell of ``Publication1__1.ppp`` carries an
#: ``ArtisticOrigin`` whose y is exactly the midpoint of its own ``FlowBox``
#: (cell 0,0: FlowBox 1000..84446, origin 42723 = (1000+84446)/2), while the
#: one ``VAlignType="0"`` cell in the file has an origin of 73000 in a box of
#: 1000..267572, which is nowhere near its midpoint. So for a centred cell the
#: origin is the centre of the text *block*, not the first baseline.
_VALIGN = {0: "top", 1: "center", 2: "bottom"}

#: What PagePlus draws for a border whose ``LineStyle`` carries no width. The
#: table rules in ``Publication1__1.ppp`` are stored exactly that way and are
#: plainly visible in Serif's own ``preview.jpg``, so zero cannot mean "none".
_HAIRLINE_PT = 0.25


# --- text --------------------------------------------------------------------


@dataclass
class TextRun:
    """A span of characters sharing one set of attributes."""

    text: str
    font: str | None = None
    size_pt: float | None = None
    weight: int | None = None
    italic: bool = False
    underline: bool = False
    colour: str | None = None
    style: str | None = None
    #: An image sitting *in* the text rather than beside it. PagePlus stores it
    #: as a ``<glyph>`` holding a whole ``BitmapObject``, which is how six of
    #: the seven photographs in ``Publication1__1.ppp`` are placed -- they are
    #: not page objects at all, so a reader that only walks the spread never
    #: sees them. A run carrying one has no characters.
    inline: "Object | None" = None

    @property
    def bold(self) -> bool:
        return bool(self.weight and self.weight >= 600)


@dataclass
class Paragraph:
    runs: list[TextRun] = field(default_factory=list)
    style: str | None = None
    align: str = "left"
    #: Leading. ``LeadingType="0"`` means ``RelLeading`` is a multiple of the
    #: font size; anything else means ``AbsLeading`` is an absolute measure.
    leading_is_relative: bool = True
    rel_leading: float = 1.0
    abs_leading: float = 0.0
    space_before: float = 0.0
    space_after: float = 0.0
    first_indent: float = 0.0
    left_indent: float = 0.0
    right_indent: float = 0.0

    @property
    def text(self) -> str:
        return "".join(run.text for run in self.runs)


@dataclass
class Story:
    """One flow of text, shared by every frame in a linked chain."""

    id: str
    paragraphs: list[Paragraph] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(p.text for p in self.paragraphs)

    @property
    def inline_objects(self) -> list["Object"]:
        """Objects anchored in the text, in reading order."""
        return [run.inline for p in self.paragraphs for run in p.runs if run.inline is not None]

    @property
    def is_empty(self) -> bool:
        # A story whose only content is an anchored picture has no characters
        # and is emphatically not empty -- six of this archive's photographs
        # are exactly that, and treating them as empty drops them again.
        return not self.text.strip() and not self.inline_objects


@dataclass
class StyleSheet:
    """Named styles with ``baseName`` inheritance resolved on demand."""

    #: name -> (baseName, glyph attributes, paragraph attributes)
    styles: dict[str, tuple[str | None, dict[str, str], dict[str, str]]] = field(default_factory=dict)
    _glyph_cache: dict[str, dict[str, str]] = field(default_factory=dict)
    _para_cache: dict[str, dict[str, str]] = field(default_factory=dict)

    def _resolve(self, name: str | None, which: int, cache: dict[str, dict[str, str]]) -> dict[str, str]:
        if not name:
            return {}
        cached = cache.get(name)
        if cached is not None:
            return cached
        # Guard against a cycle in baseName: a corrupt chain should not hang.
        chain: list[str] = []
        seen: set[str] = set()
        current: str | None = name
        while current and current in self.styles and current not in seen:
            seen.add(current)
            chain.append(current)
            current = self.styles[current][0]
        merged: dict[str, str] = {}
        for style_name in reversed(chain):
            merged.update(self.styles[style_name][which])
        cache[name] = merged
        return merged

    def glyph(self, name: str | None) -> dict[str, str]:
        return self._resolve(name, 1, self._glyph_cache)

    def paragraph(self, name: str | None) -> dict[str, str]:
        return self._resolve(name, 2, self._para_cache)


# --- page objects ------------------------------------------------------------


@dataclass
class Column:
    """One column of a text frame, in the frame's own coordinates."""

    x: float
    y: float
    width: float
    height: float
    #: Where the first baseline sits, which is not the top of the column.
    origin_x: float
    origin_y: float
    #: ``"top"``, ``"center"`` or ``"bottom"``, from a table cell's
    #: ``VAlignType``. For anything but ``"top"`` the origin above is the
    #: centre or foot of the text block rather than its first baseline, and a
    #: renderer has to measure the text before it knows where to start.
    valign: str = "top"


@dataclass
class Link:
    """A hyperlink on an object: where a click on it went.

    ``page_index`` is an index into this document's own spreads, which is what
    WebPlus stores -- see ``serif.webobjects.read_link`` for how that was
    established and checked. Resolving it to a page, and to that page's file
    name, is :mod:`serif.webplus`'s job, because it needs the site tree.
    """

    kind: str
    url: str | None = None
    page_index: int | None = None
    title: str | None = None
    target: str | None = None
    #: For an e-commerce link: who was being paid, and what the button said.
    provider: str | None = None
    description: str | None = None
    #: The form fields a shopping-cart link posted, as they are in the file.
    fields: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class GalleryImage:
    """One picture in a photo gallery. ``part`` is a ZIP member, if embedded."""

    part: str | None
    filename: str | None = None
    caption: str | None = None


@dataclass
class NavItem:
    """One entry of a navigation bar, with the pages below it."""

    title: str
    link: Link | None = None
    children: list["NavItem"] = field(default_factory=list)


@dataclass
class Object:
    """Anything that sits on a page."""

    kind: str
    serif_class: str
    bbox: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    transform: tuple[float, float, float, float, float, float] = IDENTITY
    label: str | None = None

    # text
    story: Story | None = None
    columns: list[Column] = field(default_factory=list)
    #: Identity of the linked-frame chain this frame belongs to, and its place
    #: in it. Two frames with the same chain id show one story between them.
    chain: str | None = None
    chain_index: int = 0
    #: What "shrink text to fit the frame" settled on. PagePlus stores the
    #: factor it computed rather than the shrunk point sizes, so a reader that
    #: ignores it renders every auto-fitted frame at up to twice the right size.
    #:
    #: # verified: the two title frames of ``Publication1a.ppp`` carry
    #: ``TextScale="0.547"`` and ``"0.526"`` on a 42pt style, and Serif's own
    #: ``preview.jpg`` in the same file shows a title of roughly 22pt.
    text_scale: float = 1.0

    # fills
    fill: str | None = None
    stroke: str | None = None
    stroke_width: float = 0.0
    #: A linear gradient as ``(x1, y1, x2, y2, [colours])`` in object
    #: coordinates, when the fill is one. ``fill`` still holds the first stop
    #: so a consumer that ignores gradients gets a sensible flat colour.
    gradient: tuple[float, float, float, float, list[str]] | None = None
    #: A tiled picture fill as ``(image part, origin, x edge, y edge)`` in
    #: object coordinates: the tile's own corner and the two vectors that span
    #: it, which is how DrawPlus's ``WinDEFillBitmap`` stores one. Vectors
    #: rather than a width and a height, because a fill can be rotated with
    #: the shape it fills. ``fill`` still holds a flat colour, so a consumer
    #: that ignores patterns gets something sensible.
    pattern: tuple[
        str, tuple[float, float], tuple[float, float], tuple[float, float]
    ] | None = None
    fill_opacity: float = 1.0
    stroke_opacity: float = 1.0

    # geometry
    #: Subpaths, each a list of ``("line"|"curve", points...)`` segments.
    paths: list[list[tuple[float, float]]] = field(default_factory=list)
    svg_path: str | None = None
    closed: bool = True

    # image
    image_part: str | None = None
    image_name: str | None = None
    pixel_size: tuple[int, int] | None = None
    #: The colour PagePlus draws as transparent in this picture, as
    #: ``#rrggbb``, from the object's ``CTransparencyAttributes``. See
    #: ``_read_object``.
    transparent_colour: str | None = None

    children: list[Object] = field(default_factory=list)

    # --- the web ---
    #: WebPlus's own name for the object (``nav_1``, ``btn_2``, ``panel_3``).
    #: Buttons address panels by it, so it has to survive the read.
    object_id: str | None = None
    #: A click on this object went somewhere. Any object can carry one.
    link: Link | None = None
    #: Jan's own HTML, pasted into the page, verbatim.
    html: str | None = None
    gallery: list[GalleryImage] = field(default_factory=list)
    nav: list[NavItem] = field(default_factory=list)
    #: A navigation bar's own font and colours, which are not the page's.
    nav_style: dict[str, object] = field(default_factory=dict)
    #: What this widget is, in words, for a placeholder that cannot be drawn
    #: offline -- a YouTube video, a Google map, a dead Serif web service.
    widget: str | None = None
    external_url: str | None = None
    #: One field of a form: ``text``, ``textarea``, ``select``, ``captcha``,
    #: ``search`` or ``search-results``.
    input_kind: str | None = None
    input_name: str | None = None
    input_value: str | None = None
    input_placeholder: str | None = None
    options: list[tuple[str, str]] = field(default_factory=list)
    form_action: str | None = None
    #: A slider's off-screen panels and a pop-out panel's closed state.
    hidden: bool = False
    #: ``(action class, target object id, event)`` for a button that shows a
    #: panel or drives a slider.
    actions: list[tuple[str, str, str]] = field(default_factory=list)

    # --- the canvas ---
    #: Where the canvas editor (``serif.canvas``) dragged this object, in
    #: points, in *page* coordinates. Added to the object's own transform, so
    #: it is right for a group and for a rotated object as well as for a plain
    #: box: a CSS matrix translates in the parent's space whatever its linear
    #: part is.
    edit_move: tuple[float, float] = (0.0, 0.0)
    #: The size the canvas resized this object to, as
    #: ``(left, top, right, bottom)`` in points, in the same space as
    #: ``bbox``. ``bbox`` keeps what Serif wrote, always: an edit is a diff
    #: held in a sidecar beside the exported site, so re-reading the
    #: publication can never lose Jan's own geometry. A renderer draws
    #: ``render_bbox``.
    edit_box: tuple[float, float, float, float] | None = None
    #: Stacking order the canvas gave it, if any. ``None`` means "wherever the
    #: document put it".
    edit_z: int | None = None
    #: The canvas's address for this object, when it is not the one its
    #: position in the page implies -- an object the canvas *added* keeps its
    #: own name, so that adding a second one does not renumber the first.
    edit_path: str | None = None

    @property
    def render_bbox(self) -> tuple[float, float, float, float]:
        """The box to draw this object in: the canvas's, or Serif's."""
        return self.edit_box if self.edit_box is not None else self.bbox

    @property
    def width(self) -> float:
        return self.bbox[2] - self.bbox[0]

    @property
    def height(self) -> float:
        return self.bbox[3] - self.bbox[1]


@dataclass
class Layer:
    name: str
    is_master: bool = False
    visible: bool = True
    objects: list[Object] = field(default_factory=list)


@dataclass
class Page:
    number: int
    width: float
    height: float
    layers: list[Layer] = field(default_factory=list)

    @property
    def objects(self) -> list[Object]:
        return [obj for layer in self.layers for obj in layer.objects]


@dataclass
class Document:
    path: Path
    app: str | None = None
    app_version: str | None = None
    title: str | None = None
    author: str | None = None
    declared_page_count: int | None = None
    page_size: tuple[float, float] = (0.0, 0.0)
    page_size_name: str | None = None
    scheme_colours: list[str | None] = field(default_factory=list)
    stylesheet: StyleSheet = field(default_factory=StyleSheet)
    stories: dict[str, Story] = field(default_factory=dict)
    pages: list[Page] = field(default_factory=list)
    preview: str | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def unsupported(self) -> list[str]:
        """Serif class names found on a page that this reader cannot place."""
        names: list[str] = []

        def walk(objects: list[Object]) -> None:
            for obj in objects:
                if obj.kind == "unsupported":
                    names.append(obj.serif_class)
                walk(obj.children)

        for page in self.pages:
            walk(page.objects)
        return names

    def all_objects(self) -> list[Object]:
        """Everything placed on a page, including pictures anchored in text.

        An anchored picture is not reachable by walking the spread -- it hangs
        off a story -- so leaving it out let a document lose six photographs
        while this list still reported every object as placed.
        """
        out: list[Object] = []
        seen: set[int] = set()

        def walk(objects: list[Object]) -> None:
            for obj in objects:
                out.append(obj)
                if obj.story is not None and id(obj.story) not in seen:
                    # A linked chain shares one story; count its pictures once.
                    seen.add(id(obj.story))
                    out.extend(obj.story.inline_objects)
                walk(obj.children)

        for page in self.pages:
            walk(page.objects)
        return out


# --- reading -----------------------------------------------------------------


def _class_of(element: ElementTree.Element) -> str:
    """The leaf of ``_class``; Serif namespaces some of them (``Story::...``)."""
    return (element.get("_class") or "").split("::")[-1]


def _read_summary(container: SerifContainer, doc: Document) -> None:
    root = container.optional_part("summary.xml")
    if root is None:
        doc.warnings.append("No summary.xml: title, author and page count unknown.")
        return
    summary = root.find("Summary")
    if summary is None:
        return
    raw = summary.get("AppName") or ""
    doc.title = summary.get("Title") or None
    doc.author = summary.get("Author") or summary.get("LastAuthor") or None
    count = summary.get("PageCount")
    if count and count.isdigit():
        doc.declared_page_count = int(count)
    # "Serif PagePlus 14,0,5,27" -- comma-separated version, Windows style.
    words = raw.replace(",", ".").split()
    if len(words) >= 2 and words[0] == "Serif":
        doc.app = words[1]
        doc.app_version = words[2] if len(words) > 2 else None


def _read_document_part(container: SerifContainer, doc: Document) -> None:
    root = container.optional_part("document.xml")
    if root is None:
        doc.warnings.append("No document.xml: falling back to each spread's own page rectangle.")
        return
    page_size = root.find(".//PageSize")
    if page_size is not None:
        doc.page_size = parse_pair(page_size.get("size"))
        doc.page_size_name = page_size.get("name") or None
    scheme = root.find("CurrentScheme")
    colours = scheme.find("Colours") if scheme is not None else None
    if colours is None:
        # WebPlus X8 does not fill ``CurrentScheme`` in: its palette hangs off
        # the first colour that uses it, as ``<scheme _class="ColourScheme">``
        # written out in full. Without this every scheme-indexed colour in
        # ``ITLtd2015.wpp`` resolves to nothing -- which is all four of its
        # hyperlink colours and the borders of its form.
        inline = next(
            (element for element in root.iter() if _class_of(element) == "ColourScheme"),
            None,
        )
        colours = inline.find("Colours") if inline is not None else None
    if colours is not None:
        doc.scheme_colours = [colour_of(item) for item in colours.findall("_item")]


def _read_stylesheet(container: SerifContainer, doc: Document) -> None:
    root = container.optional_part("stylesheet.xml")
    if root is None:
        return
    for style in root.iter("_item"):
        if _class_of(style) != "CStyle":
            continue
        name = style.get("name")
        if not name:
            continue
        glyph = container.resolve(style.find("GlyphDelta"))
        para = container.resolve(style.find("ParaDelta"))
        doc.stylesheet.styles[name] = (
            style.get("baseName"),
            dict(glyph.attrib) if glyph is not None else {},
            dict(para.attrib) if para is not None else {},
        )


def _run_attributes(
    doc: Document,
    inherited: dict[str, str],
    span: ElementTree.Element,
) -> dict[str, str]:
    """Merge a span's named character style and its direct overrides."""
    merged = dict(inherited)
    style_name = span.get("Style")
    if style_name:
        merged.update(doc.stylesheet.glyph(style_name))
    for key, value in span.attrib.items():
        if key not in {"_class", "_id", "_ref", "SpellStatus"}:
            merged[key] = value
    return merged


def _make_run(doc: Document, text: str, attrs: dict[str, str]) -> TextRun:
    size = attrs.get("Height")
    weight = attrs.get("Weight")
    return TextRun(
        text=text,
        font=attrs.get("FontFace"),
        size_pt=pt(size) if size else None,
        weight=int(weight) if weight and weight.isdigit() else None,
        italic=attrs.get("IsItalic") == "1",
        underline=attrs.get("UnderlineType", "0") not in ("0", ""),
        colour=attrs.get("_colour"),
        style=attrs.get("Style"),
    )


_IGNORED_ATTRS = {"_class", "_id", "_ref", "SpellStatus"}


def _fore_colour(doc: Document, container: SerifContainer, item: ElementTree.Element) -> str | None:
    """``<_item _first="ForeColor">`` -- the text colour, as a nested fill."""
    second = container.resolve(item.find("_second"))
    if second is None:
        return None
    return _fill_colour(doc, second.find("Fill"))


def _collect_runs(
    doc: Document,
    container: SerifContainer,
    element: ElementTree.Element,
    inherited: dict[str, str],
    runs: list[TextRun],
    resources: dict[str, tuple[str | None, str | None, tuple[int, int] | None]] | None = None,
) -> None:
    """Flatten one paragraph into a flat list of attributed runs.

    Serif has two ways of attributing characters and uses both, sometimes in
    the same document:

    * a wrapping ``<span>`` carrying the attributes, as in a template; and
    * a self-closing ``<delta _ref="..."/>`` that *switches* attributes for
      everything after it, with the characters sitting in the element's tail.

    The second form is what artistic text uses, and missing it is not a subtle
    error: every run falls back to the style default and a 7pt label renders at
    12pt. Hence the running ``state`` below rather than a pure recursion.

    ``xml:space="preserve"`` is on the story, so no text may be stripped.
    """
    state = _run_attributes(doc, inherited, element) if element.tag == "span" else dict(inherited)
    if element.text and element.tag in {"span", "p"}:
        runs.append(_make_run(doc, element.text, state))
    for child in element:
        tag = child.tag
        if tag == "span":
            _collect_runs(doc, container, child, state, runs, resources)
        elif tag == "delta":
            resolved = container.resolve(child)
            if resolved is not None:
                state.update(
                    {k: v for k, v in resolved.attrib.items() if k not in _IGNORED_ATTRS}
                )
                # A delta carries its colour as a child, not an attribute, so
                # updating from attrib alone leaves coloured text black.
                for item in resolved.findall("_item"):
                    if item.get("_first") == "ForeColor":
                        colour = _fore_colour(doc, container, item)
                        if colour:
                            state["_colour"] = colour
        elif tag == "_item" and child.get("_first") == "ForeColor":
            colour = _fore_colour(doc, container, child)
            if colour:
                state["_colour"] = colour
        elif tag == "glyph":
            # A glyph is a non-character: a line break, a field such as a
            # phone number, or a whole object anchored in the text. Fields
            # carry their value in `details`; an anchored object carries a
            # nested <object>, and dropping that loses a placed picture.
            kind = _class_of(child)
            anchored = child.find("object")
            if anchored is not None and resources is not None:
                run = _make_run(doc, "", state)
                run.inline = _read_object(container, doc, anchored, resources)
                runs.append(run)
            elif "Break" in kind:
                runs.append(_make_run(doc, "\n", state))
            elif child.get("details"):
                runs.append(_make_run(doc, child.get("details") or "", state))
        if child.tail:
            runs.append(_make_run(doc, child.tail, state))
    if element.tag == "p" and not runs:
        # An empty paragraph is a blank line and a blank line has a size: the
        # ``<delta>`` is still there, setting it. ``Publication1__1.ppp`` puts
        # 4pt gaps between its headings and its body that way, and guessing
        # 12pt for them stretched every table cell past its own height.
        runs.append(_make_run(doc, "", state))


def _read_stories(
    container: SerifContainer,
    doc: Document,
    resources: dict[str, tuple[str | None, str | None, tuple[int, int] | None]],
) -> None:
    for name in container.names:
        if not (name == "story.xml" or name.startswith("story/")) or not name.endswith(".xml"):
            continue
        try:
            root = container.part(name)
        except SerifXMLError as exc:
            doc.warnings.append(str(exc))
            continue
        # Serif wraps a story in ``<_object>`` in some files and ``<_item>`` in
        # others, and it is not a version split: ``ITLtd2015.wpp`` uses
        # ``_object`` and ``IT-Ltd2.wpp`` next to it uses ``_item``. Matching
        # only ``_object`` silently returned *no text at all* for six of Jan's
        # publications -- 2194 frames across 357 pages -- while the reader went
        # on reporting every one of those frames as placed.
        for obj in root.iter():
            if obj.tag not in ("_object", "_item") or _class_of(obj) != "CStoryProxy":
                continue
            identifier = obj.get("_id")
            if not identifier:
                continue
            story = Story(id=identifier)
            # Artistic text sets its own point size per run and says so here,
            # so the named style's Height must not be inherited for it.
            excludes_size = obj.get("StyleExcludesSize") == "1"
            for para in obj.findall("p"):
                delta = container.resolve(para.find("paraDelta"))
                style_name = (delta.get("Style") if delta is not None else None) or para.get("Style")
                para_attrs = dict(doc.stylesheet.paragraph(style_name))
                if delta is not None:
                    para_attrs.update(delta.attrib)
                align_raw = para_attrs.get("AlignType")
                align = _ALIGNMENT.get(int(align_raw), "left") if align_raw and align_raw.isdigit() else "left"

                def number(key: str, default: float = 0.0) -> float:
                    raw = para_attrs.get(key)
                    try:
                        return float(raw) if raw not in (None, "") else default
                    except ValueError:
                        return default

                paragraph = Paragraph(
                    style=style_name,
                    align=align,
                    leading_is_relative=para_attrs.get("LeadingType", "0") == "0",
                    rel_leading=number("RelLeading", 1.0) or 1.0,
                    abs_leading=pt(para_attrs.get("AbsLeading")),
                    space_before=pt(para_attrs.get("SpaceBefore")),
                    space_after=pt(para_attrs.get("SpaceAfter")),
                    first_indent=pt(para_attrs.get("FirstIndent")),
                    left_indent=pt(para_attrs.get("LeftIndent")),
                    right_indent=pt(para_attrs.get("RightIndent")),
                )
                inherited = dict(doc.stylesheet.glyph(style_name))
                if excludes_size:
                    inherited.pop("Height", None)
                _collect_runs(doc, container, para, inherited, paragraph.runs, resources)
                story.paragraphs.append(paragraph)
            doc.stories[identifier] = story


def _read_resources(container: SerifContainer) -> dict[str, tuple[str | None, str | None, tuple[int, int] | None]]:
    """``_id`` -> (ZIP member, original filename, pixel size) for each bitmap.

    The member is ``None`` for a resource the publication *links* rather than
    embeds. Those are listed in ``resources.xml`` like any other, with
    ``Embedded="0"`` and no ``Data``, and skipping them entirely made the
    reader report a linked image as a resource that was not in the file --
    pointing the blame at the parser rather than at the absent original.
    """
    resources: dict[str, tuple[str | None, str | None, tuple[int, int] | None]] = {}
    root = container.optional_part("resources.xml")
    if root is None:
        return resources
    for obj in root.iter("_object"):
        if "BitmapResource" not in _class_of(obj):
            continue
        identifier = obj.get("_id")
        if not identifier:
            continue
        data = obj.get("Data")
        # Data="_bin_images\00000000.png" names a ZIP member: drop the
        # "_bin_" marker and turn Windows separators into ZIP ones.
        member = data.replace("_bin_", "", 1).replace("\\", "/") if data else None
        size: tuple[int, int] | None = None
        raw = obj.get("OriginalSize") or ""
        bits = raw.split(",")
        if len(bits) == 2 and all(b.strip().lstrip("-").isdigit() for b in bits):
            size = (int(bits[0]), int(bits[1]))
        resources[identifier] = (member, obj.get("FileName"), size)
    return resources


def _resolve_colour(doc: Document, colour_element: ElementTree.Element | None) -> str | None:
    """One ``<colour>``/palette entry, including scheme-indexed ones.

    A ``SchemeColour`` carries its ``tint`` the same way a literal one does --
    110 of the archive's 390 tinted colour elements are scheme-indexed -- so
    the tint is applied here, after the palette lookup, rather than in
    ``colour_of``, which never sees the resolved ink.
    """
    if colour_element is None:
        return None
    if _class_of(colour_element) == "SchemeColour":
        raw = colour_element.get("index")
        if raw and raw.lstrip("-").isdigit():
            index = int(raw)
            if 0 <= index < len(doc.scheme_colours):
                return apply_tint(doc.scheme_colours[index], colour_element.get("tint"))
        return None
    return colour_of(colour_element)


def _gradient_stops(doc: Document, element: ElementTree.Element) -> list[str]:
    """The colour stops of a gradient fill, in order."""
    holder = element.find("colours")
    if holder is None:
        return []
    stops: list[str] = []
    for item in holder.findall("_item"):
        stops.append(_resolve_colour(doc, item) or "#000000")
    return stops


def _fill_colour(doc: Document, element: ElementTree.Element | None) -> str | None:
    """Resolve a ``BrushFill``/``PenFill``/``Fill`` to one ``#rrggbb``.

    A gradient collapses to its first stop here; the full stop list travels
    separately on the object so a renderer that can draw gradients does, and
    one that cannot still gets a colour in the right family rather than a hole
    in the page. 15 of Jan's shapes are gradients, and they are big ones --
    whole background panels -- so returning ``None`` for them was visible.
    """
    if element is None:
        return None
    kind = _class_of(element)
    if kind == "CFillNone":
        return None
    if kind != "CFillSolid":
        stops = _gradient_stops(doc, element)
        if stops:
            return stops[0]
    colour_element = element.find("colour")
    if colour_element is None:
        colour_element = element.find(".//colour")
    return _resolve_colour(doc, colour_element)


def _read_gradient(
    doc: Document, element: ElementTree.Element | None
) -> tuple[float, float, float, float, list[str]] | None:
    if element is None or _class_of(element) != "CFillLinear":
        return None
    stops = _gradient_stops(doc, element)
    if len(stops) < 2:
        return None
    x1, y1 = parse_pair(element.get("start"))
    x2, y2 = parse_pair(element.get("end"))
    if (x1, y1) == (x2, y2):
        return None
    return (x1, y1, x2, y2, stops)


def _read_opacity(element: ElementTree.Element | None) -> float:
    """``BrushTransparency``/``PenTransparency`` as an SVG opacity, 0..1.

    Serif paints transparency as a greyscale fill. The level is the *opacity*,
    not the transparency: a value of 51 means 20% opaque.

    # verified: page 1 of ``Olivish Menu 2010.ppp`` lays a white rectangle with
    ``mono="51"`` over a cream background. Sampling Serif's own preview inside
    that rectangle gives RGB (253,245,199) against a (254,243,187) background,
    which solves to an alpha of 0.17 -- i.e. 51/255, not 1 - 51/255.
    """
    if element is None:
        return 1.0
    colour = element.find("colour")
    if colour is None or _class_of(colour) != "CMonoColour":
        return 1.0
    raw = colour.get("mono", colour.get("grey"))
    if raw is None:
        return 1.0
    try:
        return max(0.0, min(1.0, int(raw) / 255.0))
    except ValueError:
        return 1.0


def _read_line_style(element: ElementTree.Element | None) -> float:
    if element is None or _class_of(element) == "CLineStyleNone":
        return 0.0
    return pt(element.get("width"), 0.0)


def _curve_to_path(curve: ElementTree.Element) -> list[tuple[str, list[tuple[float, float]]]]:
    """One ``S2DCurve`` as a list of path segments.

    Point types are a bitfield. ``0x20`` marks a Bezier control point and
    anything without it is an on-curve node.

    # verified: across Jan's ``.ppp`` files only 16, 33, 34, 36, 49, 50 and 52
    occur. Every value with ``0x20`` set appears in matched pairs (33 with 49,
    34 with 50, 36 with 52, each pair in exactly equal counts), which is what
    two control points per cubic segment looks like; 16 alone lacks the bit and
    is three times as common, which is what the nodes between them look like.
    """
    from .serifxml import parse_array

    _ptype, raw_points = parse_array(curve.get("points"))
    _ttype, raw_types = parse_array(curve.get("types"))
    points: list[tuple[float, float]] = []
    for item in raw_points:
        bits = item.split(",")
        if len(bits) == 2:
            points.append((pt(bits[0]), pt(bits[1])))
    types: list[int] = []
    for item in raw_types:
        try:
            types.append(int(item))
        except ValueError:
            types.append(16)
    while len(types) < len(points):
        types.append(16)

    segments: list[tuple[str, list[tuple[float, float]]]] = []
    pending: list[tuple[float, float]] = []
    started = False
    for point, flags in zip(points, types):
        if flags & 0x20:
            pending.append(point)
            continue
        if not started:
            segments.append(("move", [point]))
            started = True
        elif len(pending) >= 2:
            segments.append(("curve", [pending[-2], pending[-1], point]))
        else:
            segments.append(("line", [point]))
        pending = []
    return segments


def _segments_to_svg(segments: list[tuple[str, list[tuple[float, float]]]], close: bool) -> str:
    out: list[str] = []
    for kind, points in segments:
        if kind == "move":
            out.append(f"M {points[0][0]:.3f} {points[0][1]:.3f}")
        elif kind == "line":
            out.append(f"L {points[0][0]:.3f} {points[0][1]:.3f}")
        else:
            (c1x, c1y), (c2x, c2y), (ex, ey) = points
            out.append(f"C {c1x:.3f} {c1y:.3f} {c2x:.3f} {c2y:.3f} {ex:.3f} {ey:.3f}")
    if close and out:
        out.append("Z")
    return " ".join(out)


def _clip_path(element: ElementTree.Element, close: bool) -> str | None:
    """The ``ClipArea`` of an object as an SVG path, or ``None`` if it has none.

    The clip's points are in the object's own coordinate space, the same space
    the bounding box is in, so the result needs no transform of its own.
    """
    holder = element.find("ClipArea")
    if holder is None:
        return None
    pieces = []
    for curve in holder.findall("_item"):
        if _class_of(curve) != "S2DCurve":
            continue
        segments = _curve_to_path(curve)
        if segments:
            pieces.append(_segments_to_svg(segments, close))
    return " ".join(pieces) or None


def _story_for(
    container: SerifContainer, doc: Document, reference: ElementTree.Element | None
) -> Story | None:
    """The story a ``<Story _ref="...">`` points at, warning if it is absent."""
    if reference is None:
        return None
    resolved = container.resolve(reference)
    story_id = resolved.get("_id") if resolved is not None else reference.get("_ref")
    if not story_id:
        return None
    story = doc.stories.get(story_id)
    if story is None:
        doc.warnings.append(f"Frame references story {story_id}, which is not in the file.")
    return story


def _cell_border(
    doc: Document, cell: ElementTree.Element, tag: str, start: tuple[float, float], end: tuple[float, float]
) -> Object | None:
    """One cell edge as a drawable line, if the cell gives it a pen."""
    border = cell.find(tag)
    if border is None:
        return None
    colour = _fill_colour(doc, border.find("PenFill"))
    style = border.find("LineStyle")
    if colour is None or style is None or _class_of(style) == "CLineStyleNone":
        return None
    (x1, y1), (x2, y2) = start, end
    line = Object(
        kind="shape",
        serif_class=tag,
        bbox=(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)),
        svg_path=f"M {x1:.3f} {y1:.3f} L {x2:.3f} {y2:.3f}",
        closed=False,
    )
    line.stroke = colour
    line.stroke_width = _read_line_style(style) or _HAIRLINE_PT
    return line


def _read_table(
    container: SerifContainer,
    doc: Document,
    element: ElementTree.Element,
    obj: Object,
    resources: dict[str, tuple[str | None, str | None, tuple[int, int] | None]],
) -> None:
    """Expand a ``TableObject`` into one text frame per cell.

    A table's text is not reachable from the table: it hangs off
    ``Table/cells/_item/Layout/Story``, one story per cell, with the cell's own
    ``Column`` beside it. Reading the table as an ordinary frame finds neither
    -- ``Layout`` and ``Column`` are not its children -- so it used to fall
    back to one empty full-size column and place nothing. Every cell's text
    and every picture anchored in it was lost, silently, while the object
    itself still counted as placed.

    Cell geometry is in the table's own coordinates, so the cells become
    children of the table and inherit its transform.
    """
    table = element.find("Table")
    if table is None:
        return
    holder = table.find("cells")
    borders: list[Object] = []
    for cell in holder.findall("_item") if holder is not None else []:
        if _class_of(cell) != "TableCellProxy":
            continue
        left, top, right, bottom = parse_rect(cell.get("Rect"))
        if right <= left or bottom <= top:
            # Serif keeps a zero- or negative-width cell for every column and
            # row past the table's edge -- they are the ones its own story
            # names "Cell #REF!" -- and nothing can be shown in one.
            continue
        layout = cell.find("Layout")
        frame = Object(
            kind="text",
            serif_class="TableCellProxy",
            bbox=(left, top, right, bottom),
            label=cell.get("Coord"),
        )
        frame.fill = _fill_colour(doc, cell.find("BrushFill"))
        frame.gradient = _read_gradient(doc, cell.find("BrushFill"))
        frame.story = _story_for(container, doc, layout.find("Story") if layout is not None else None)
        valign = _VALIGN.get(int(cell.get("VAlignType") or 0), "top")
        for proxy in cell.findall("Column"):
            flow_left, flow_top, flow_right, flow_bottom = parse_rect(proxy.get("FlowBox"))
            origin = parse_pair(proxy.get("ArtisticOrigin"), (flow_left, flow_top))
            frame.columns.append(
                Column(
                    x=flow_left, y=flow_top,
                    width=flow_right - flow_left, height=flow_bottom - flow_top,
                    origin_x=origin[0], origin_y=origin[1], valign=valign,
                )
            )
        if not frame.columns:
            frame.columns.append(
                Column(x=left, y=top, width=right - left, height=bottom - top,
                       origin_x=left, origin_y=top, valign=valign)
            )
        obj.children.append(frame)
        for tag, start, end in (
            ("BorderTop", (left, top), (right, top)),
            ("BorderLeft", (left, top), (left, bottom)),
        ):
            border = _cell_border(doc, cell, tag, start, end)
            if border is not None:
                borders.append(border)
    # Rules last, so a later cell's background cannot paint over the rule an
    # earlier cell drew along the edge they share.
    obj.children.extend(borders)


def attach_image(
    container: SerifContainer,
    doc: Document,
    element: ElementTree.Element,
    obj: Object,
    resources: dict[str, tuple[str | None, str | None, tuple[int, int] | None]],
    reference: ElementTree.Element | None = None,
) -> None:
    """Find an object's pixels and hang them on it.

    Serif points at a bitmap in three different ways and uses all three in the
    same file: ``<BitmapResource _ref>`` for a placed picture, ``<Image _ref>``
    for a rollover or a pop-up, and ``Ticket="_bin_images\\0000.jpg"`` for a
    gallery picture, which is not in ``resources.xml`` at all. Each of the
    latter two was a silently empty picture before this was one function.
    """
    # PagePlus keys one colour out of a picture rather than storing an alpha
    # channel for it, and that colour lives on the object and not on the bitmap
    # resource. It was ignored, so the children photograph at the top of
    # valposter -- stored flattened onto black, with Colour="0" beside it --
    # arrived in Scribus sitting in a solid black box.
    #
    # verified: two publications, two unusual key colours, each exactly
    # matching the background of its own bitmap. valposter says Colour="0" and
    # its .bmp has pure black corners; ``Olivish Menu 2010`` says
    # Colour="16711422" = (254,254,254) and the corners of the bitmaps it
    # applies to are exactly (254,254,254). 53 archive-wide.
    transparency = element.find("TransparencyAttributes")
    if transparency is not None:
        obj.transparent_colour = decode_rgb(transparency.get("Colour"))
    if reference is None:
        reference = element.find("BitmapResource")
    if reference is None:
        reference = element.find("Image")
    resolved = container.resolve(reference) if reference is not None else None
    identifier = resolved.get("_id") if resolved is not None else (
        reference.get("_ref") if reference is not None else None
    )
    ticket = element.get("Ticket")
    if ticket and reference is None:
        obj.image_part = ticket.replace("_bin_", "", 1).replace("\\", "/")
        obj.image_name = element.get("FileName")
        raw_size = (element.get("OriginalSize") or "").split(",")
        if len(raw_size) == 2 and all(bit.strip().lstrip("-").isdigit() for bit in raw_size):
            obj.pixel_size = (int(raw_size[0]), int(raw_size[1]))
    elif identifier and identifier in resources:
        member, filename, pixels = resources[identifier]
        obj.image_part, obj.image_name, obj.pixel_size = member, filename, pixels
        if member is None:
            doc.warnings.append(
                f"Image {filename or identifier} is linked, not embedded: the publication "
                "records where it came from but does not carry its pixels."
            )
    elif identifier:
        doc.warnings.append(f"Image object references resource {identifier}, which is not in resources.xml.")


def _read_object(
    container: SerifContainer,
    doc: Document,
    element: ElementTree.Element,
    resources: dict[str, tuple[str | None, str | None, tuple[int, int] | None]],
) -> Object:
    serif_class = _class_of(element)
    obj = Object(
        kind="unsupported",
        serif_class=serif_class,
        bbox=parse_rect(element.get("BBox")),
        transform=parse_transform(element.get("Transform")),
        label=element.get("Label"),
    )
    obj.fill = _fill_colour(doc, element.find("BrushFill"))
    obj.gradient = _read_gradient(doc, element.find("BrushFill"))
    obj.stroke = _fill_colour(doc, element.find("PenFill"))
    obj.stroke_width = _read_line_style(element.find("LineStyle"))
    obj.fill_opacity = _read_opacity(element.find("BrushTransparency"))
    obj.stroke_opacity = _read_opacity(element.find("PenTransparency"))
    obj.object_id = element.get("ObjectID")
    # WebPlus writes CSS visibility for a web object straight into the file.
    # A pop-out search panel and a slider's off-screen panels are stored on the
    # page like anything else and are ``Hidden="1"`` -- so exporting them
    # visible puts a panel across the top of the page that nobody asked for.
    css = element.find("CssProperties")
    if css is not None:
        if css.get("Hidden") == "1":
            obj.hidden = True
        opacity = css.get("Opacity")
        if opacity and opacity.isdigit() and int(opacity) < 100:
            obj.fill_opacity = min(obj.fill_opacity, int(opacity) / 100.0)
    # A hyperlink is not a property of web *widgets* only: a WebPlus text
    # frame, picture or shape carries one the same way, and that is how most of
    # a page of Jan's sites is navigable at all.
    obj.link = webobjects.read_link(element)

    if serif_class in _FRAME_CLASSES:
        obj.kind = "text"
        layout = container.resolve(element.find("Layout"))
        if layout is not None:
            obj.chain = layout.get("_id") or element.find("Layout").get("_ref")
            scale = layout.get("TextScale")
            if scale:
                try:
                    obj.text_scale = float(scale) or 1.0
                except ValueError:
                    pass
            story_ref = layout.find("Story")
            if story_ref is None:
                story_ref = element.find("Story")
            obj.story = _story_for(container, doc, story_ref)
        raw_index = element.get("FrameIndex")
        obj.chain_index = int(raw_index) if raw_index and raw_index.isdigit() else 0
        # A frame wraps its columns in <Columns>; artistic text has a single
        # bare <Column>. Both are ColumnProxy and mean the same thing.
        proxies = list(element.findall("Columns/_item")) + list(element.findall("Column"))
        for proxy in proxies:
            left, top, right, bottom = parse_rect(proxy.get("FlowBox"))
            origin = parse_pair(proxy.get("ArtisticOrigin"), (left, top))
            obj.columns.append(
                Column(
                    x=left, y=top, width=right - left, height=bottom - top,
                    origin_x=origin[0], origin_y=origin[1],
                )
            )
        if not obj.columns:
            left, top, right, bottom = obj.bbox
            obj.columns.append(
                Column(x=left, y=top, width=right - left, height=bottom - top,
                       origin_x=left, origin_y=top)
            )

    elif serif_class in _TABLE_CLASSES:
        obj.kind = "group"
        _read_table(container, doc, element, obj, resources)

    elif serif_class in _BITMAP_CLASSES:
        obj.kind = "image"
        attach_image(container, doc, element, obj, resources)

    elif serif_class in _QUICKSHAPE_CLASSES:
        obj.kind = "shape"
        shape = element.find("Qs")
        shape_class = _class_of(shape) if shape is not None else ""
        left, top, right, bottom = obj.bbox
        if shape_class == "S2DQuickEllipse":
            obj.svg_path = None
            obj.kind = "ellipse"
        else:
            # A QuickShape may carry a ``ClipArea`` holding an explicit
            # ``S2DCurve``, exactly as a PolyCurveObject does, and this branch
            # used to ignore it and flood the shape to its whole bounding box
            # while the ``_CURVE_CLASSES`` branch below read the same element.
            # valposter's white diagonal band is one: a clipped S2DQuickRect
            # that should sit over the cyan and instead covered a quarter of
            # the page. Three archive-wide, all S2DQuickRect -- for which the
            # clip *is* the drawn shape, since a rectangle clipped to a region
            # inside it is that region. (A clipped ellipse would be the
            # intersection rather than the clip; there is not one.)
            obj.svg_path = _clip_path(element, close=True)
            if obj.svg_path is None:
                # Every other QuickShape falls back to its bounding rectangle,
                # which is exact for S2DQuickRect (the overwhelming majority)
                # and an obvious over-approximation for the rest.
                if shape_class not in {"S2DQuickRect", ""}:
                    doc.warnings.append(
                        f"QuickShape of type {shape_class} drawn as its bounding box."
                    )
                obj.svg_path = (
                    f"M {left:.3f} {top:.3f} L {right:.3f} {top:.3f} "
                    f"L {right:.3f} {bottom:.3f} L {left:.3f} {bottom:.3f} Z"
                )

    elif serif_class in _CURVE_CLASSES:
        obj.kind = "shape"
        pieces: list[str] = []
        close = element.get("FillOpenCurve") != "0" or obj.fill is not None
        # Geometry before clip. A curve that carries both is a shape *and* the
        # region it is clipped to, and the shape is the better answer; three
        # objects in ``ladystella2.wpp`` are that way round. (The QuickShape
        # branch above is the opposite case on purpose: there the clip is the
        # drawn shape, because a rectangle clipped to a region inside itself is
        # that region.)
        for container_tag in ("PolyCurve", ".", "ClipArea"):
            holder = element.find(container_tag) if container_tag != "." else element
            if holder is None:
                continue
            # Serif writes the same curve encoding under two different names:
            # ``<_item _class="S2DCurve">`` in a PagePlus publication, and a
            # bare ``<curve points= types=>`` child in a WebPlus one. Matching
            # only the first left 867 shapes -- 15 drawings on the master page
            # of ``ladystella2.wpp``, inherited by all 57 of its pages --
            # counted as unsupported, which was the largest single gap in the
            # archive.
            curves = [c for c in holder.findall("_item") if _class_of(c) == "S2DCurve"]
            curves.extend(holder.findall("curve"))
            if not curves:
                continue
            for curve in curves:
                segments = _curve_to_path(curve)
                if segments:
                    pieces.append(_segments_to_svg(segments, close))
            break
        obj.svg_path = " ".join(pieces) or None
        obj.closed = close
        if obj.svg_path is None:
            obj.kind = "unsupported"

    elif serif_class in _GROUP_CLASSES:
        obj.kind = "group"
        for child in element.findall("_item"):
            if _class_of(child) and child.get("_class") and _class_of(child) not in {"ColumnProxy", "S2DCurve"}:
                obj.children.append(_read_object(container, doc, child, resources))

    elif serif_class in webobjects.WEB_CLASSES:
        # The 30 classes a website has and a printed page does not. They are
        # the page in Jan's WebPlus sites, not decoration on it.
        webobjects.read_web_object(container, doc, element, obj, resources, _read_object)

    return obj


def _read_layer(
    container: SerifContainer,
    doc: Document,
    element: ElementTree.Element,
    resources: dict[str, tuple[str | None, str | None, tuple[int, int] | None]],
    is_master: bool,
) -> Layer:
    info = element.find("Info")
    layer = Layer(
        name=(info.get("Name") if info is not None else None) or "Layer",
        is_master=is_master,
    )
    for child in element.findall("_item"):
        if child.tag in _NOT_OBJECTS or not child.get("_class"):
            continue
        if _class_of(child) in {"ColumnProxy", "S2DCurve", "Page"}:
            continue
        layer.objects.append(_read_object(container, doc, child, resources))
    return layer


def _master_spread_for(container: SerifContainer, layer_element: ElementTree.Element) -> ElementTree.Element | None:
    holder = layer_element.find("MasterSpreads")
    if holder is None:
        return None
    for item in holder.findall("_item"):
        resolved = container.resolve(item)
        if resolved is not None and item.get("_ref"):
            return resolved
    return None


def _read_spread(
    container: SerifContainer,
    doc: Document,
    name: str,
    number: int,
    resources: dict[str, tuple[str | None, str | None, tuple[int, int] | None]],
) -> Page | None:
    try:
        root = container.part(name)
    except SerifXMLError as exc:
        doc.warnings.append(str(exc))
        return None
    spread = next((item for item in root.findall("_item") if _class_of(item) == "Spread"), None)
    if spread is None:
        return None

    width, height = doc.page_size
    page_element = spread.find("Pages/_item")
    if page_element is not None:
        left, top, right, bottom = parse_rect(page_element.get("Rect"))
        if right > left and bottom > top:
            width, height = right - left, bottom - top
    page = Page(number=number, width=width, height=height)

    for layer_element in spread.findall("_item"):
        if _class_of(layer_element) != "Layer":
            continue
        master = _master_spread_for(container, layer_element)
        if master is not None:
            for master_layer in master.findall("_item"):
                if _class_of(master_layer) != "Layer":
                    continue
                inherited = _read_layer(container, doc, master_layer, resources, is_master=True)
                if inherited.objects:
                    page.layers.append(inherited)
        page.layers.append(_read_layer(container, doc, layer_element, resources, is_master=False))
    return page


def read(path: str | Path, *,
         scheme_colours: Sequence[str | None] | None = None) -> Document:
    """Read one SerifXML publication into a :class:`Document`.

    Raises ``SerifXMLError`` for a pre-X3 file or a non-Serif file: an empty
    ``Document`` would be a worse answer than a clear refusal.

    *scheme_colours* is how a new site gets the colour scheme Jan chose, and
    it is the whole mechanism -- twelve colours in, and every scheme-indexed
    colour in the document resolves through them (``docs/webwriter-new-sites``
    §3.7). It is applied here, between ``document.xml`` and the first story,
    because :func:`_scheme_colour` resolves at *parse* time: a scheme set
    afterwards would be a list nothing had read, and repainting the objects
    that had already resolved would be the second answer this project does not
    want. A list shorter than the document's own leaves the slots past its end
    as the document had them, which is the only sane reading of eleven colours
    offered against twelve.
    """
    path = Path(path)
    ident = identify(path)
    if ident.era != ERA_SERIFXML:
        detail = ident.notes[0] if ident.notes else f"container era: {ident.era}"
        raise SerifXMLError(f"{path}: not a SerifXML-era document -- {detail}")

    doc = Document(path=path)
    with SerifContainer.open(path) as container:
        _read_summary(container, doc)
        _read_document_part(container, doc)
        if scheme_colours is not None:
            for index, colour in enumerate(scheme_colours):
                if index < len(doc.scheme_colours):
                    doc.scheme_colours[index] = colour
                else:
                    doc.scheme_colours.append(colour)
        _read_stylesheet(container, doc)
        # Resources first: a story may have a picture anchored in it, and the
        # picture needs the resource table to find its pixels.
        resources = _read_resources(container)
        _read_stories(container, doc, resources)
        if container.has("preview.jpg"):
            doc.preview = "preview.jpg"

        spreads = container.numbered_parts("spreads/")
        for number, name in enumerate(spreads, start=1):
            page = _read_spread(container, doc, name, number, resources)
            if page is not None:
                doc.pages.append(page)

        # What the container had to repair to be parsed at all is a finding
        # about the document, so it belongs in the same list as the rest.
        doc.warnings.extend(container.repairs)

    if doc.declared_page_count and doc.declared_page_count != len(doc.pages):
        doc.warnings.append(
            f"summary.xml declares {doc.declared_page_count} pages but the file has "
            f"{len(doc.pages)} spread part(s); using the spreads."
        )
    return doc
