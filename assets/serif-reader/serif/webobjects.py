"""The WebPlus-only objects: the widgets a page of a website is made of.

``serif.pageplus`` reads the part of a document that a printed page and a web
page have in common -- frames, pictures, shapes, groups, tables. A WebPlus
publication is mostly that, and then it is the 41 classes in
:data:`WEB_CLASSES`, which have no print equivalent at all: navigation bars,
rollover buttons, hotspots, embedded HTML, iframes, galleries, forms, panels,
sliders, a map, a video.

Those classes are *the page* in Jan's websites rather than decoration on it.
Measured before any of this existed: 1823 of the 46441 page objects in his
archive were unplaced and every one of them was in a ``.wpp`` file, and the two
documents whose first page is mostly theme graphics were the only two in the
whole archive that read emptier than the preview Serif itself stored in them
(JAN-91).

Eleven of the 41 occur in no document of Jan's and in WebPlus X8's **own 89
shipped templates** -- 202 objects, 0.84% of the 23,998 on them, and every one
of them something Serif put on a page it offers to start a site from
(JAN-118). ``tests/test_templates.py`` is the corpus that holds them.

Four things in here were established from Jan's own files, because there is no
specification. Each is marked ``# verified:`` with what it was checked against.
Two more were established from the templates and from a script Serif ships
inside them, and are marked the same way.

Nothing here touches the network. A YouTube video, a Google map, a Serif
web-resource widget, a Flash video player and six social-network callbacks
cannot be rendered offline and are not faked: they become placeholders of the
right geometry carrying what the document says about them, which is honest and
still tells you what is on the page.
"""

from __future__ import annotations

import re
from xml.etree import ElementTree

from .serifxml import SerifContainer, parse_pair, parse_rect, parse_transform, pt

__all__ = [
    "WEB_CLASSES",
    "read_web_object",
    "read_link",
]


# --- the class tables --------------------------------------------------------

#: An invisible shape whose only job is to be clickable.
_HOTSPOT = {"HotSpot"}
#: Jan's own HTML, pasted into the page. Carried verbatim in an attribute.
_HTML = {"HTMLFragmentObject"}
#: Another page, or another site, shown inside this one.
_IFRAME = {"IFrameObject", "IWebServiceObject"}
_VIDEO = {"YoutubeObject"}
_MAP = {"GoogleMapsObject"}
#: Galleries. All three keep their pictures *in the document*, which is why a
#: Flash gallery from 2008 is still recoverable: the Flash player is gone, the
#: JPEGs are not.
_GALLERY = {"PhotoGalleryObject", "FlashPhotoGalleryObject", "FlashSlideGalleryObject"}
#: An instance of a theme graphic: a button, a logo, a bullet. The artwork is
#: not in the object -- it is a template in ``document.xml`` which the object
#: points at, stretches and overrides the text of.
_THEME = {"ThemeGraphicObject", "ThemeGraphicObjectRollover", "ThemeGraphicObjectRolloverAuto"}
#: A navigation bar: a theme graphic plus the site tree it walks.
_NAVBAR = {"ThemeGraphicNavBarObject"}
#: The same bar as WebPlus X8 rebuilt it. Not a new kind of object -- a new
#: *spelling* of one: the site tree moved from ``CustomTree`` on the object into
#: ``NavTreeOptions/HyperlinkTree``, the font and colours from
#: ``MenuProperties`` into ``MenuOptions/TextOptions``, and the artwork from a
#: shared theme graphic to one ``ButtonDesignObject`` repeated per link.
_BUTTON_NAVBAR = {"ButtonNavBarObject"}
#: Containers that hold a whole layer of ordinary objects.
_PANEL = {"WebPanelObject", "WebSliderObject", "WebSliderPanelObject"}
#: Forms: a container of fields, plus a submit action.
_FORM = {"WebFormObject", "ECommFormObject"}
#: One field of a form, and what kind of control it is.
_INPUT = {
    "WebFormEditObject": "text",
    "WebFormTextAreaObject": "textarea",
    "WebFormCaptchaObject": "captcha",
    "PaypalComboboxObject": "select",
    #: A date field with a calendar picker beside it. The picker was drawn by
    #: WebPlus's own script and its eight colours are in ``DatePickerInfo``;
    #: the field itself is a date field, which a browser now draws for free.
    "WebFormDateObject": "date",
}
#: A button whose artwork is a design with one group of objects per state.
_BUTTON = {"ButtonObject"}
#: A button that is only a word: the text is an attribute, not a story.
_TEXT_BUTTON = {"ButtonTextObject"}
#: ``WebFormButtonObject``'s ``ButtonType``, as an HTML input type.
_BUTTON_TYPES = {"Submit": "submit", "Reset": "reset", "Button": "button"}
_SEARCH = {"SiteSearchQueryObject": "search", "SiteSearchObject": "search-results"}
_SOCIAL = {"SocialNetworkingButtonStrip"}
#: A picture with one image per pointer state. ``RolloverObject`` keeps them in
#: ``<State><Image/></State>``; ``PopupRolloverObject`` is a thumbnail with a
#: second, larger picture that appears over the page when the pointer is on it.
_ROLLOVER = {"RolloverObject", "PopupRolloverObject"}
#: The third spelling of a navigation bar, and the only one that is not drawn
#: by WebPlus at all: the bar is one of **Serif's own scripts**, named on the
#: object and shipped inside the document. See :func:`_script_bar_style`.
_SCRIPT_NAVBAR = {"ScriptNavBarObject"}
#: A form's submit button, which is a button in the HTML sense rather than one
#: of the ``ButtonObject`` artworks above: its label is an attribute and the
#: browser draws it.
_FORM_BUTTON = {"WebFormButtonObject"}
#: Text set along a curve. Not web-only in Serif's own terms -- PagePlus and
#: DrawPlus both have it -- but no document of Jan's carries one and the three
#: that have ever been measured are on WebPlus X8's Pro Templates, so it is
#: read here with them rather than in a module it has no evidence in.
_PATH_TEXT = {"PathTextObject"}
#: Classes whose whole content is a call to somebody else's server.
#:
#: Four of them are gone (``FlowplayerObject`` is a 2010 Flash video player)
#: and the rest are live network callbacks. ``docs/webwriter-new-sites.md`` §6
#: settles all seven the same way, which is also how ``panto.wpp``'s videos
#: and its 18 PayPal forms already read: **a labelled box carrying its own
#: address, and nothing fetched.** A reported box is the intended output here,
#: so this is a placement and not a gap -- what it must never become is an
#: ``src``, a ``poster`` or a ``data``.
_OFFSITE = {
    "FlowplayerObject",
    "FacebookLikeButtonObject",
    "FacebookLikeFeedObject",
    "FacebookActivityFeedObject",
    "TwitterTweetButtonObject",
    "TwitterFollowButtonObject",
    "GooglePlusOneButtonObject",
}

#: Every WebPlus class this module can place.
WEB_CLASSES = (
    _HOTSPOT | _HTML | _IFRAME | _VIDEO | _MAP | _GALLERY | _THEME | _NAVBAR
    | _BUTTON_NAVBAR | _SCRIPT_NAVBAR | _PANEL | _FORM | set(_INPUT) | _BUTTON
    | _TEXT_BUTTON | _FORM_BUTTON | set(_SEARCH) | _SOCIAL | _ROLLOVER
    | _PATH_TEXT | _OFFSITE
)

#: Children of a theme graphic that are the *other* state -- what the button
#: looks like under the pointer. A page at rest shows the first state, so these
#: are read and set aside rather than drawn over the top of it.
#:
#: # verified: re-measured over all 13 of Jan's WebPlus documents after the
#: 7 Nov 2026 sweep, by instrumenting :func:`_instantiate` rather than by
#: grepping. Every template the reader instantiates labels its children from
#: one vocabulary: ``Back`` (542), ``Text`` (535), ``TextOver`` (534),
#: ``Normal`` (118), ``Over`` (104), and 24 children with no ``Label`` at all.
#: ``Text`` and ``TextOver`` are always a pair of identical ``ArtTextObject``s
#: differing only in fill, which is what a rollover is.
#:
#: Three further labels exist in the archive and are deliberately not here:
#: ``Bar`` in ``ladystella2.wpp`` and ``LeftDiv``/``RightDiv`` in ``panto.wpp``
#: are rules and dividers on ``Vertical Navbar`` templates. Those templates
#: belong to navigation bars, which take the ``_NAVBAR`` branch and are never
#: instantiated, so the labels never reach this table. Said out loud because
#: the earlier wording was "this vocabulary and no other", which was true of
#: what the reader sees and false of the archive.
_OVER_LABELS = {"TextOver", "Over", "Down", "Highlight", "Selected"}

#: Element names inside a widget that are settings rather than objects.
_NOT_WIDGET_OBJECTS = {"ColumnProxy", "S2DCurve", "Page", "Layer"}

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


# --- hyperlinks --------------------------------------------------------------


def read_link(element: ElementTree.Element) -> "Link | None":
    """The ``<Hyperlink>`` on an object, if it carries one.

    ``LinkPage`` is **a zero-based index into the document's spreads**, not into
    the site tree and not a page number. That matters: the two orders differ in
    every one of Jan's sites, because the site tree is how he arranged his
    pages and the spread order is the order he created them in.

    # verified: ``IT-Ltd2.wpp``'s navigation bar links ``about``/``shop``/
    ``contact``/``blog``/``search site`` as ``LinkPage`` 7/8/9/10/11, and
    spreads 8..12 (one-based) are exactly those five pages. Six of its links
    also carry the *published* URL they used to point at, in ``LinkText``, and
    five of the six name the same page this rule resolves to -- an independent
    check that does not depend on the file's own ordering. All 4828 page links
    across the 13 documents now in the archive land inside the spread count; it
    was 176 across four sites when the rule was established, and the enlarged
    corpus has not produced an exception.
    """
    from .pageplus import Link, _class_of

    hyperlink = element.find("Hyperlink")
    if hyperlink is None:
        return None
    kind = (hyperlink.get("Type") or "").lower() or "url"
    raw_page = hyperlink.get("LinkPage")
    page_index: int | None = None
    if raw_page:
        try:
            page_index = int(float(raw_page))
        except ValueError:
            page_index = None
    target = hyperlink.find("Target")
    link = Link(
        kind=kind,
        url=hyperlink.get("LinkText") or None,
        page_index=page_index,
        title=hyperlink.get("Title") or None,
        target=(target.get("TargetType") if target is not None else None),
    )
    action = hyperlink.find("ECommActionInfo")
    if action is not None:
        link.kind = "ecommerce"
        link.provider = action.get("Provider")
        link.description = action.get("Description")
        link.url = action.get("ScriptUrl") or link.url
    values = hyperlink.find("NameValueList")
    if values is not None:
        link.fields = [
            (item.get("first") or "", item.get("second") or "")
            for item in values.findall("_item")
        ]
    if _class_of(hyperlink) and link.kind == "":
        link.kind = "url"
    return link


# --- theme graphics ----------------------------------------------------------


def _params(element: ElementTree.Element) -> tuple[dict[str, str], dict[str, ElementTree.Element]]:
    """A theme graphic instance's overrides: its text, and its fills.

    ``<Params><TextParams><_item><_first _value="Text"/><_second _value="books"/>``
    is how the word on a button is stored. The artwork is shared between every
    button of the set; only this says which one says "books".
    """
    texts: dict[str, str] = {}
    fills: dict[str, ElementTree.Element] = {}
    holder = element.find("Params")
    if holder is None:
        return texts, fills
    for item in holder.findall("TextParams/_item"):
        first, second = item.find("_first"), item.find("_second")
        if first is not None and second is not None and first.get("_value"):
            texts[first.get("_value") or ""] = second.get("_value") or ""
    for item in holder.findall("FillParams/_item"):
        first, second = item.find("_first"), item.find("_second")
        if first is not None and second is not None and first.get("_value"):
            fills[first.get("_value") or ""] = second
    return texts, fills


def _retext(obj: "Object", text: str) -> None:
    """Replace a template frame's story with one that says ``text``.

    A new :class:`Story` rather than an edit: the template's story is shared by
    every instance of the theme graphic in the document, so writing to it would
    make all of Jan's buttons say whatever the last one said.
    """
    from .pageplus import Paragraph, Story, TextRun

    template = obj.story
    runs = [run for para in template.paragraphs for run in para.runs] if template else []
    sample = runs[0] if runs else TextRun(text="")
    run = TextRun(
        text=text,
        font=sample.font,
        size_pt=sample.size_pt,
        weight=sample.weight,
        italic=sample.italic,
        underline=sample.underline,
        colour=sample.colour,
        style=sample.style,
    )
    align = template.paragraphs[0].align if template and template.paragraphs else "center"
    story = Story(id=f"{obj.serif_class}:text")
    story.paragraphs.append(Paragraph(runs=[run], align=align))
    obj.story = story


def _apply_fills(obj: "Object", doc: "Document", fills: dict[str, ElementTree.Element]) -> None:
    """Push a theme graphic's colour overrides onto the artwork it instantiates.

    The parameter names are the theme designer's, not Serif's, so they are
    matched on the words in them rather than on an enumeration -- Jan's four
    sites between them use ``Back Colour``, ``Normal Colour``, ``Over Colour``,
    ``Text Colour`` and ``Text Over Colour``.
    """
    from .pageplus import _fill_colour

    text_colour = None
    back_colour = None
    for name, element in fills.items():
        lowered = name.lower()
        if "over" in lowered:
            continue  # the pointer-down state; the page at rest is not it
        colour = _fill_colour(doc, element)
        if colour is None:
            continue
        if "text" in lowered:
            text_colour = colour
        else:
            back_colour = colour
    if text_colour and obj.story is not None:
        for para in obj.story.paragraphs:
            for run in para.runs:
                run.colour = text_colour
    if back_colour and obj.kind in {"shape", "ellipse"}:
        obj.fill = back_colour


def _instantiate(
    container: SerifContainer,
    doc: "Document",
    element: ElementTree.Element,
    obj: "Object",
    resources: dict,
    read_object,
) -> None:
    """Read the artwork a ``ThemeGraphic*`` instance points at.

    The instance carries geometry and overrides; the drawing is a template in
    ``document.xml``, in its own coordinates. The two are reconciled by scaling
    the template's bounding box onto the instance's, which is also what the
    instance's own ``Scale`` attribute says for a plain button.

    # verified: ``IT-Ltd2.wpp``'s ``books`` button has instance BBox
    66734x27427 against template 53563x19885 and ``Scale="1.24589,1.37928"``;
    66734/53563 = 1.2459 and 27427/19885 = 1.3793. The ratio is computed rather
    than read because a navigation bar's ``Scale`` is not that ratio -- there
    the template is one button repeated, and the bar is handled separately.
    """
    from .pageplus import Object

    template = container.resolve(element.find("ThemeGraphic"))
    if template is None:
        return
    texts, fills = _params(element)
    label = texts.get("Text")

    t_left, t_top, t_right, t_bottom = parse_rect(template.get("BBox"))
    left, top, right, bottom = obj.bbox
    scale_x = (right - left) / (t_right - t_left) if t_right > t_left else 1.0
    scale_y = (bottom - top) / (t_bottom - t_top) if t_bottom > t_top else 1.0

    inner = Object(
        kind="group",
        serif_class=template.get("ThemeGraphicName") or "ThemeGraphic",
        bbox=(t_left, t_top, t_right, t_bottom),
        transform=(scale_x, 0.0, 0.0, scale_y, 0.0, 0.0),
    )
    for child in template.findall("_item"):
        from .pageplus import _class_of

        if not child.get("_class") or _class_of(child) in _NOT_WIDGET_OBJECTS:
            continue
        if (child.get("Label") or "") in _OVER_LABELS:
            continue
        drawn = read_object(container, doc, child, resources)
        if (child.get("Label") or "") == "Text" and label is not None:
            _retext(drawn, label)
        _apply_fills(drawn, doc, fills)
        inner.children.append(drawn)
    obj.children.append(inner)
    obj.label = obj.label or label


# --- navigation bars ---------------------------------------------------------


def _nav_items(element: ElementTree.Element) -> list["NavItem"]:
    """A navigation bar's links, from the site tree it carries.

    A bar stores the branch of Jan's site tree it shows: one element for the
    page it sits on, ``<Sibling>`` for each page beside it and ``<Child>`` for
    each page below. That is the navigation of his site, recoverable without
    guessing from the page order.

    X8 moved that branch from ``CustomTree`` on the object into
    ``NavTreeOptions/HyperlinkTree`` and kept everything inside it identical,
    so both spellings are read here rather than in two functions.

    # verified: ``IT-Ltd2013.wpp`` is Jan's ``IT-Ltd2.wpp`` re-saved by X8.
    Both files hold one bar with ``ObjectID="nav_1"`` at ``BBox``
    ``0,0,306358,15672`` under the same ``Transform``; the X5 save's
    ``CustomTree`` and the X8 save's ``HyperlinkTree`` both read ``home`` plus
    ``about``/``shop``/``contact``/``blog``/``search site`` at ``LinkPage``
    7/8/9/10/11. Two saves of one bar, and the same six links out of each.
    """
    from .pageplus import Link, NavItem

    def read(node: ElementTree.Element) -> NavItem:
        raw = node.get("LinkPage")
        page_index: int | None = None
        if raw:
            try:
                page_index = int(float(raw))
            except ValueError:
                page_index = None
        link = None
        if page_index is not None or node.get("LinkText"):
            link = Link(
                kind=(node.get("Type") or "page").lower(),
                url=node.get("LinkText") or None,
                page_index=page_index,
                title=node.get("Title") or None,
            )
        item = NavItem(title=node.get("Title") or "", link=link)
        for child in node.findall("Child"):
            item.children.append(read(child))
        return item

    tree = element.find("CustomTree")
    if tree is None:
        tree = element.find("NavTreeOptions/HyperlinkTree")
    if tree is None:
        return []
    items = [read(tree)]
    for sibling in tree.findall("Sibling"):
        items.append(read(sibling))
    return items


def _lies_along_its_long_side(element: ElementTree.Element) -> bool:
    """Which way a bar runs, when the bar does not say.

    Only some bars say which way they run. For the rest the shape of the bar is
    the answer, and it is not a close call: the automatic column down the left
    of ``ladystella2.wpp`` is 143x156, and ``panto.wpp``'s is 115x376.
    """
    left, top, right, bottom = parse_rect(element.get("BBox"))
    return (right - left) >= (bottom - top)


def _menu_style(doc: "Document", element: ElementTree.Element) -> dict[str, object]:
    """The bar's own font and colours, which are not the page's."""
    from .pageplus import _resolve_colour

    props = element.find("MenuProperties")
    if props is None:
        return {}
    style: dict[str, object] = {}
    size = props.get("FontSize")
    if size:
        style["size_pt"] = pt(size)
    if props.get("FontName"):
        style["font"] = props.get("FontName")
    for key, tag in (("colour", "FontColour"), ("background", "MenuColour"), ("border", "BorderColour")):
        colour = _resolve_colour(doc, props.find(tag))
        if colour:
            style[key] = colour
    raw = element.get("Horizontal")
    if raw is not None:
        style["horizontal"] = raw in ("-1", "1")
    else:
        style["horizontal"] = _lies_along_its_long_side(element)
    return style


def _button_bar_style(doc: "Document", element: ElementTree.Element) -> dict[str, object]:
    """The same three colours and the font, where X8 put them.

    ``MenuOptions/TextOptions`` is the X8 spelling of ``MenuProperties``, with
    every field renamed: ``FontColour`` is ``NormalColour``, ``MenuColour`` is
    ``NormalBkColour``, ``FontName`` is ``Font``.

    ``TextSize`` is a **plain point size** where ``MenuProperties/FontSize``
    was Serif's thousandths of a point, so it is not passed through
    :func:`~serif.serifxml.pt`. Reading ``TextSize="11"`` as Serif units would
    render Jan's navigation at 0.011pt.

    # verified: the colour slots carry the same values through the rename, in
    both of Jan's re-saved pairs and in both of the ways he stores a colour.
    ``IT-Ltd2.wpp``'s ``MenuProperties`` gives ``FontColour`` scheme index 0
    and ``MenuColour`` index 3; ``IT-Ltd2013.wpp``'s ``TextOptions`` gives
    ``NormalColour`` index 0 and ``NormalBkColour`` index 3, against a palette
    identical in both files -- so both saves resolve that bar to #bad7db on
    #cbdc98. ``ladystella2.wpp`` stores literal ``CRGBColour``s instead, and
    all seven of its bars resolve to #00a99d on #ffffff with a #b16395 border
    through ``MenuProperties``, as do all seven of ``ladystella2020.wpp``'s
    through ``TextOptions``. Eight bars over the two pairs, and the two saves
    of each agree on every colour and on which way it runs.

    The point size is the one thing that does *not* survive: 8.5pt became 11pt
    and 9pt became 12pt. That is X8 applying its own default to the drop-down,
    not the file losing anything, and it is why the sizes are read rather than
    asserted equal.
    """
    from .pageplus import _resolve_colour

    options = element.find("MenuOptions/TextOptions")
    style: dict[str, object] = {}
    if options is not None:
        size = options.get("TextSize")
        if size:
            try:
                style["size_pt"] = float(size)
            except ValueError:
                pass
        if options.get("Font"):
            style["font"] = options.get("Font")
        for key, tag in (
            ("colour", "NormalColour"),
            ("background", "NormalBkColour"),
            ("border", "BorderColour"),
        ):
            colour = _resolve_colour(doc, options.find(tag))
            if colour:
                style[key] = colour
    appearance = element.find("AppearanceOptions")
    raw = appearance.get("Vertical") if appearance is not None else None
    if raw is not None:
        # Stated the other way up from the theme bar's ``Horizontal``, and in
        # the same VB truth values: ``-1`` and ``1`` are both true.
        style["horizontal"] = raw not in ("-1", "1")
    else:
        style["horizontal"] = _lies_along_its_long_side(element)
    return style


#: The element a script bar wraps each link in, read out of its own selector,
#: and whether that puts one link on each line. Serif's six all say ``p``. The
#: inline two are here because a script that wrapped its links in one would be
#: a *row*, and falling back to the shape of the box -- which for a 225x225pt
#: bar answers nothing -- would get that wrong without saying so.
_BLOCK_PER_LINK = {"p": True, "div": True, "li": False, "span": False}

_SELECTOR_LEVEL_RE = re.compile(r"([A-Za-z]+)\.level(\d+)")


def _script_bar_style(doc: "Document", element: ElementTree.Element) -> dict[str, object]:
    """The font and colours of a bar one of Serif's own scripts draws.

    This is the third spelling of a navigation bar and it is not a record with
    fields like the other two. It is a *tree of named options* under
    ``NavBarStyle/ScriptNavBarOptionTree``, and the names are **CSS
    selectors**, because the option is a line of the stylesheet WebPlus writes
    out beside the page:

    ``%selector% p.level0, %selector% p.level0 a:link, ...``   link text style
    ``%selector% p.level0 a:hover, %selector% p.level0 a:active``  rollover
    ``div%selector%``                                         the bar's own box

    So the top level's font and colour are read out of the option whose
    selector says ``level0``, and ``p`` in that same selector is what each link
    is wrapped in -- which settles which way the bar runs without guessing from
    its shape, as the other two bars have to.

    ``Height`` is a **plain point size**, read as the X8 button bar's
    ``TextSize`` is and for the same reason: 9 as Serif's thousandths of a
    point would render Jan's navigation at 0.009pt.

    # verified: against the script itself rather than against the markup it
    produced, because the markup was never saved. ``images/00000000.js`` in
    each of ``Sample06``-``Sample11`` is WebPlus's own ``wp_navbar_sitemap``,
    2,254 bytes, and it settles three things this reader would otherwise have
    to assume. ``var tag = 'p';`` -- every link, at every depth, is a ``<p>``,
    so the bar is a column and not a row. ``WriteMenu`` recurses on
    ``navbaritem.childArray`` with no depth limit, and ``m_iMaxStyleLevel``
    only caps *which* ``levelN`` class is reused -- so the bar is the whole
    site tree, which is why ``serif.webplus`` fills this one to full depth
    where it stops a drop-down menu at two. And the script's only output is
    ``document.write`` of a ``<div>``, an ``<a href>`` per page and an ``<hr>``
    per separator: there is no remote reference anywhere in it, so a bar the
    reader draws from the tree is the bar Serif's script drew.
    """
    from .pageplus import _resolve_colour

    style: dict[str, object] = {}
    tree = element.find("NavBarStyle/ScriptNavBarOptionTree")
    if tree is None:
        style["horizontal"] = _lies_along_its_long_side(element)
        return style

    wrapper: str | None = None
    for option in tree.iter("_item"):
        kind = (option.get("_class") or "").split("::")[-1]
        name = option.get("Name") or ""
        if kind == "ScriptNavBarOptionBackground" and "background" not in style:
            # The bar's own box, selected as ``div%selector%`` rather than per
            # level. Serif's six ship it empty, which is a transparent bar and
            # not a missing value.
            colour = _resolve_colour(doc, option.find("Colour"))
            if colour:
                style["background"] = colour
            continue
        if kind != "ScriptNavBarOptionTextStyle" or "colour" in style:
            continue
        match = _SELECTOR_LEVEL_RE.search(name)
        if match is None or match.group(2) != "0":
            continue
        wrapper = match.group(1).lower()
        text = option.find("Colour")
        if text is None:
            continue
        if text.get("Font"):
            style["font"] = text.get("Font")
        height = text.get("Height")
        if height:
            try:
                style["size_pt"] = float(height)
            except ValueError:
                pass
        colour = _resolve_colour(doc, text.find("Colour"))
        if colour:
            style["colour"] = colour
    if wrapper in _BLOCK_PER_LINK:
        style["horizontal"] = not _BLOCK_PER_LINK[wrapper]
    else:
        style["horizontal"] = _lies_along_its_long_side(element)
    return style


# --- galleries ---------------------------------------------------------------


def _gallery_images(element: ElementTree.Element) -> list["GalleryImage"]:
    """The pictures in a gallery, as ZIP members.

    A gallery image points at its pixels with ``Ticket="_bin_images\\0000.jpg"``
    rather than through ``resources.xml`` like every other picture in the
    format, which is why they were invisible to the reader: the resource table
    does not list them at all.
    """
    from .pageplus import GalleryImage

    images: list[GalleryImage] = []
    for item in element.iter("_item"):
        if (item.get("_class") or "").split("::")[-1] != "CGalleryImage":
            continue
        ticket = item.get("Ticket")
        member = ticket.replace("_bin_", "", 1).replace("\\", "/") if ticket else None
        images.append(
            GalleryImage(
                part=member,
                filename=item.get("FileName"),
                caption=item.get("Caption") or None,
            )
        )
    if images:
        return images
    # A Flash gallery from the 2008 era lists its pictures by their path on the
    # Windows machine that made it and embeds nothing. Recording them is still
    # worth doing: it is the list of what the page showed.
    for item in element.findall("Image"):
        if item.get("Filename"):
            images.append(GalleryImage(part=None, filename=item.get("Filename")))
    return images


# --- containers --------------------------------------------------------------


def _read_layers(
    container: SerifContainer,
    doc: "Document",
    element: ElementTree.Element,
    obj: "Object",
    resources: dict,
    read_object,
) -> None:
    """Objects inside a widget that holds a layer of its own.

    A panel, a slider, a form and a button design are each a little spread: the
    objects on them are ordinary frames, pictures and shapes, one level down
    inside an ``<_item _class="Layer">``. Reading the widget as a group puts the
    *layer* in the tree as an unsupported object and loses everything on it.
    """
    from .pageplus import _class_of

    for layer in element.findall("_item"):
        if _class_of(layer) != "Layer":
            continue
        for child in layer.findall("_item"):
            if not child.get("_class") or _class_of(child) in _NOT_WIDGET_OBJECTS:
                continue
            obj.children.append(read_object(container, doc, child, resources))


def _read_button(
    container: SerifContainer,
    doc: "Document",
    element: ElementTree.Element,
    obj: "Object",
    resources: dict,
    read_object,
) -> None:
    """A ``ButtonObject``'s artwork: the first state that draws anything.

    ``ButtonDesign/States`` holds one ``DrawingObject`` per state. Which state
    is which is not labelled, and in Jan's one file the first of them is empty
    -- so the rule is the first state with artwork in it, and the rest are the
    pointer states a page at rest does not show. Approximate by construction,
    and marked so.
    """
    from .pageplus import _class_of

    design = element.find("ButtonDesign")
    if design is None:
        return
    states = design.find("States")
    for state in states.findall("_item") if states is not None else []:
        children = [
            child for child in state.findall("_item")
            if child.get("_class") and _class_of(child) not in _NOT_WIDGET_OBJECTS
        ]
        if not children:
            continue
        for child in children:
            obj.children.append(read_object(container, doc, child, resources))
        break


def _read_text_button(doc: "Document", element: ElementTree.Element, obj: "Object") -> None:
    """``ButtonTextObject`` -- a word on a button, as an attribute.

    The size is not in the file. It is estimated from the button's own height,
    which is the only measure of it available offline, and the estimate is
    recorded as a warning rather than presented as the document's own value.
    """
    from .pageplus import Column, Paragraph, Story, TextRun, _resolve_colour

    text = element.get("Text") or ""
    style = element.find("Style")
    left, top, right, bottom = obj.bbox
    size = max(6.0, min(24.0, (bottom - top) * 0.55))
    run = TextRun(
        text=text,
        font=(style.get("Font") if style is not None else None),
        size_pt=size,
        weight=700 if (style is not None and (style.get("Weight") or "").lower() == "bold") else None,
        colour=_resolve_colour(doc, style.find("Colour")) if style is not None else None,
    )
    align = (style.get("TextAlign") if style is not None else "centre") or "centre"
    story = Story(id=f"button:{element.get('ObjectID') or text}")
    story.paragraphs.append(
        Paragraph(runs=[run], align={"centre": "center", "left": "left", "right": "right"}.get(align, "center"))
    )
    obj.kind = "text"
    obj.story = story
    obj.columns.append(
        Column(
            x=left, y=top, width=right - left, height=bottom - top,
            origin_x=left + (right - left) / 2 if align == "centre" else left,
            origin_y=top + (bottom - top) / 2 + size * 0.35,
            valign="top",
        )
    )
    doc.warnings.append(
        f"Button text {text!r} has no stored point size; estimated {size:.1f}pt from the button height."
    )


# --- text on a path ----------------------------------------------------------


_PATH_TEXT_ALIGN = {"Center": "center", "Centre": "center", "Left": "left",
                    "Right": "right", "Justify": "justify"}


def _read_path_text(
    container: SerifContainer,
    doc: "Document",
    element: ElementTree.Element,
    obj: "Object",
) -> None:
    """``PathTextObject`` -- a story composed along a curve.

    It is artistic text with one extra level of indirection. A ``Frame`` and an
    ``ArtTextObject`` carry their ``Layout``, ``Story`` and ``Column`` as their
    own children, which is why :mod:`serif.pageplus` finds them; here each runs
    along a curve, so there is one ``<_item _class="PathTextCurve">`` per curve
    and the three live inside *that*. Read as a frame, the object has no layout
    and no column and places nothing at all.

    ``<Path>`` holds the baseline as an ``S2DCurve``. The text is set straight
    along the column instead, and a warning says so per object: following the
    curve means composing glyph by glyph against an arc length, which is a
    renderer's job rather than a reader's, and the words -- which are the
    headline of two of Serif's seven Pro Templates -- are in the right place
    and at the right size without it.

    # verified: against the three in the 89 templates -- nine placements of
    them, because two are on a master that several pages use.
    ``ProTemplates004`` spread 1 composes story 441, "THAT'S YOU & YOUR
    BUSINESS / SOARING TO THE TOP!", and ``ProTemplates006``'s master A
    composes story 419, "STACK & STONE" -- the name of the template. Both were
    rendering as nothing: an unplaced object is reported, and then the
    exporters draw no box for it. All three carry ``Align="Center"`` on a
    ``PathTextLayout``, one ``<Column>`` whose ``ArtisticOrigin`` is the middle
    of its ``FlowBox``, and a seven-point ``S2DCurve`` under ``<Path>`` -- a
    shallow arc, which is what centred artistic text on a path looks like.

    ``AlignOveridesPara="1"`` on the layout is load-bearing and is obeyed: the
    two Pro Template headlines are stored ``right`` and ``left`` in their own
    paragraphs and Serif centres both. Obeying it copies the paragraphs rather
    than writing to them, for the reason :func:`_retext` gives -- a story
    belongs to ``doc.stories`` and can be shared.
    """
    from dataclasses import replace

    from .pageplus import Column, Story, _story_for

    curves = [
        curve for curve in element.findall("Curves/_item")
        if (curve.get("_class") or "").split("::")[-1] == "PathTextCurve"
    ]
    if not curves:
        return
    layout = curves[0].find("Layout")
    reference = layout.find("Story") if layout is not None else None
    if reference is None:
        reference = curves[0].find("Story")
    story = _story_for(container, doc, reference)
    if story is None:
        return
    obj.kind = "text"
    obj.story = story
    align = _PATH_TEXT_ALIGN.get(
        (layout.get("Align") if layout is not None else None) or "", None
    )
    if align is not None and layout.get("AlignOveridesPara") == "1":
        obj.story = Story(
            id=story.id,
            paragraphs=[replace(para, align=align) for para in story.paragraphs],
        )
    for curve in curves:
        for proxy in curve.findall("Column"):
            left, top, right, bottom = parse_rect(proxy.get("FlowBox"))
            origin = parse_pair(proxy.get("ArtisticOrigin"), (left, top))
            obj.columns.append(
                Column(x=left, y=top, width=right - left, height=bottom - top,
                       origin_x=origin[0], origin_y=origin[1])
            )
    doc.warnings.append(
        f"Text on a path ({_plain_text(obj.story.text)[:40]!r}) is set straight along its "
        "column; the curve it was composed on is in the file but is not followed."
    )


# --- somebody else's server --------------------------------------------------


#: What each of them is, in the words WebPlus's own Insert menu uses.
_OFFSITE_LABELS = {
    "FacebookLikeButtonObject": "Facebook Like button",
    "FacebookLikeFeedObject": "Facebook Like Box",
    "FacebookActivityFeedObject": "Facebook Activity Feed",
    "TwitterTweetButtonObject": "Twitter Tweet button",
    "TwitterFollowButtonObject": "Twitter Follow button",
    "GooglePlusOneButtonObject": "Google +1 button",
    "FlowplayerObject": "Video player",
}


def _offsite(
    container: SerifContainer, element: ElementTree.Element, serif_class: str
) -> tuple[str, str | None]:
    """What one of the seven :data:`_OFFSITE` classes was, and where it pointed.

    Every one of them shares the page it sits on when ``UseCurrentPage="1"``,
    which is 31 of the 35 occurrences in Serif's 89 templates and means there
    is no address to carry: the box says what the widget was and stops there.
    The other four name a site, and a follow button names an account.

    ``FlowplayerObject`` is the one that is not a callback. It is a 2010 Flash
    player with its clip in a ``<FileClip>``, and in 33 of Serif's 34 that clip
    is ``Embedded="0"`` -- so the file says which video the page played and
    does not contain it, and the clip's name is the honest label.
    ``ThemeLayouts018``'s has no ``<Clips>`` element at all, which is an empty
    player and the reason the label is assembled from what is there.
    """
    if serif_class == "FlowplayerObject":
        clip = container.resolve(element.find("Clips/_item/Files/_item/_second"))
        name = _filename(clip.get("FileName") if clip is not None else None)
        fmt = element.get("Format") or ""
        label = f"Video player: {name}" if name else "Video player"
        if fmt:
            label += f" ({fmt})"
        if name and clip.get("Embedded") == "0":
            label += " -- not embedded"
        return label, None

    if element.get("UseCurrentPage") == "1":
        return _OFFSITE_LABELS[serif_class], None
    if serif_class == "TwitterFollowButtonObject":
        user = element.get("User")
        label = _OFFSITE_LABELS[serif_class]
        if not user:
            return label, None
        # Built from the account name the way the YouTube and Google Maps
        # placeholders above are built from an id and a pair of coordinates:
        # the file names the account, not an address.
        return f"{label}: @{user}", f"https://twitter.com/{user}"
    url = element.get("PageURL") or element.get("Site")
    return _OFFSITE_LABELS[serif_class], url or None


def _filename(raw: str | None) -> str | None:
    """The leaf of a Windows path, which is all a dead link is good for."""
    if not raw:
        return None
    return raw.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] or None


# --- the entry point ---------------------------------------------------------


def read_web_object(
    container: SerifContainer,
    doc: "Document",
    element: ElementTree.Element,
    obj: "Object",
    resources: dict,
    read_object,
) -> None:
    """Place one WebPlus widget. ``obj`` arrives as ``kind="unsupported"``."""
    serif_class = obj.serif_class

    if serif_class in _HOTSPOT:
        obj.kind = "link"
        polygon = element.get("Polygon")
        if polygon:
            obj.svg_path = _polygon_path(polygon)

    elif serif_class in _HTML:
        obj.kind = "html"
        annotation = element.find("HTMLAnnotation")
        obj.html = annotation.get("Value") if annotation is not None else None
        if obj.html:
            obj.widget = _plain_text(obj.html)[:120] or None

    elif serif_class in _IFRAME:
        obj.kind = "iframe"
        obj.widget = element.get("Name") or "Embedded page"
        if serif_class == "IWebServiceObject":
            # A Serif web-resource widget: a server-side feature hosted on
            # serifwebresources.com, which has not existed for years. The
            # target is kept because it says what the thing was.
            obj.widget = element.get("Name") or "Serif web resource"
            obj.external_url = element.get("Target")

    elif serif_class in _VIDEO:
        obj.kind = "video"
        video_id = element.get("YoutubeId")
        obj.widget = f"YouTube video {video_id}" if video_id else "YouTube video"
        obj.external_url = f"https://www.youtube.com/watch?v={video_id}" if video_id else None

    elif serif_class in _MAP:
        obj.kind = "map"
        where = element.get("MapLocationSearch") or ""
        obj.widget = f"Google map: {where}" if where else "Google map"
        lat, long = element.get("MapLatitude"), element.get("MapLongitude")
        if lat and long:
            obj.external_url = f"https://www.openstreetmap.org/?mlat={lat}&mlon={long}#map={element.get('MapZoom') or 15}/{lat}/{long}"

    elif serif_class in _GALLERY:
        obj.kind = "gallery"
        obj.gallery = _gallery_images(element)
        kind = element.get("GalleryType") or ""
        obj.widget = f"Gallery of {len(obj.gallery)} pictures" + (f" ({kind})" if kind and not kind.isdigit() else "")

    elif serif_class in _THEME:
        obj.kind = "group"
        _instantiate(container, doc, element, obj, resources, read_object)

    elif serif_class in _NAVBAR:
        obj.kind = "nav"
        obj.nav = _nav_items(element)
        obj.nav_style = _menu_style(doc, element)
        obj.widget = f"Navigation bar, {len(obj.nav)} links"

    elif serif_class in _BUTTON_NAVBAR:
        # The artwork is not read, for the same reason the theme bar's is not:
        # the bar is one button design repeated once per link, so the links and
        # the style are the bar and the exporters draw it from those.
        obj.kind = "nav"
        obj.nav = _nav_items(element)
        obj.nav_style = _button_bar_style(doc, element)
        obj.widget = f"Navigation bar, {len(obj.nav)} links"

    elif serif_class in _SCRIPT_NAVBAR:
        # Nothing of the bar's artwork is read, as for the other two: this one
        # has none. It is a name -- ``ScriptName="wp_navbar_sitemap"`` -- and
        # the links and the style, and ``serif.webplus`` supplies the links,
        # because a script bar is built from the site tree at publish time.
        obj.kind = "nav"
        obj.nav = _nav_items(element)
        obj.nav_style = _script_bar_style(doc, element)
        obj.widget = element.get("NavBarDescription") or element.get("ScriptName") or None

    elif serif_class in _PANEL:
        obj.kind = "group"
        _read_layers(container, doc, element, obj, resources, read_object)
        if element.get("Hidden") == "1":
            # A slider's off-screen panels, and a pop-out panel's closed state.
            obj.hidden = True
        obj.widget = element.get("Name") or None

    elif serif_class in _FORM:
        obj.kind = "form"
        obj.form_action = element.get("Action")
        action = element.find("ECommActionInfo")
        if action is not None:
            obj.form_action = action.get("ScriptUrl") or obj.form_action
            obj.widget = action.get("Description") or None
        _read_layers(container, doc, element, obj, resources, read_object)

    elif serif_class in _INPUT:
        obj.kind = "input"
        obj.input_kind = _INPUT[serif_class]
        obj.input_name = element.get("Name")
        obj.input_value = element.get("InitialText")
        obj.input_placeholder = element.get("Placeholder")
        for item in element.findall("Items/_item"):
            obj.options.append((item.get("Name") or "", item.get("Value") or ""))

    elif serif_class in _BUTTON:
        obj.kind = "group"
        _read_button(container, doc, element, obj, resources, read_object)
        actions = element.find("WebActionList")
        for item in actions.findall("_item") if actions is not None else []:
            obj.actions.append(
                (
                    (item.get("_class") or "").split("::")[-1],
                    item.get("Id") or "",
                    item.get("Event") or item.get("Action") or "",
                )
            )

    elif serif_class in _FORM_BUTTON:
        # The submit button of a form, which the browser draws. Every one of
        # the 74 in Serif's templates is ``ButtonType="Submit"``, 73 of them
        # labelled "Submit" and one "OK"; the type is read rather than assumed
        # because the format has the other two and a reset button that
        # submitted would be worse than one that did nothing.
        obj.kind = "input"
        obj.input_kind = _BUTTON_TYPES.get(element.get("ButtonType") or "", "button")
        obj.input_name = element.get("Name")
        obj.input_value = element.get("ButtonLabel")

    elif serif_class in _TEXT_BUTTON:
        _read_text_button(doc, element, obj)

    elif serif_class in _PATH_TEXT:
        _read_path_text(container, doc, element, obj)

    elif serif_class in _OFFSITE:
        obj.kind = "widget"
        obj.widget, obj.external_url = _offsite(container, element, serif_class)

    elif serif_class in _SEARCH:
        obj.kind = "input"
        obj.input_kind = _SEARCH[serif_class]
        obj.input_name = element.get("FrameName") or element.get("ObjectID")
        obj.widget = "Site search" if obj.input_kind == "search" else "Search results"

    elif serif_class in _ROLLOVER:
        _read_rollover(container, doc, element, obj, resources)

    elif serif_class in _SOCIAL:
        obj.kind = "nav"
        obj.nav = _social_items(element)
        obj.widget = f"Share buttons: {', '.join(item.title for item in obj.nav)}"

    if obj.object_id is None:
        obj.object_id = element.get("ObjectID")


def _read_rollover(
    container: SerifContainer,
    doc: "Document",
    element: ElementTree.Element,
    obj: "Object",
    resources: dict,
) -> None:
    """A rollover, and the picture it shows when the pointer is not on it.

    ``RolloverObject`` stores one ``<State>`` per pointer state and the first
    of them is the page at rest. ``PopupRolloverObject`` is a thumbnail with a
    ``PopupDrawObject`` holding the big version, which is how Jan's panto site
    shows 83 production photographs: the page carries both pictures, so the
    pop-up is recoverable rather than lost with the JavaScript that drove it.

    The pop-up becomes a hidden child, at its own size. A renderer that ignores
    hidden objects draws the page at rest, which is what Serif's own preview
    shows; one that does not can put the hover back.
    """
    from .pageplus import Object, attach_image

    obj.kind = "image"
    state = element.find("State")
    attach_image(
        container, doc, element, obj, resources,
        reference=(state.find("Image") if state is not None else None),
    )
    popup = element.find("PopupDrawObject")
    if popup is None:
        return
    child = Object(
        kind="image",
        serif_class="PopupDrawObject",
        bbox=parse_rect(popup.get("BBox")),
        transform=parse_transform(popup.get("Transform")),
        hidden=True,
    )
    attach_image(container, doc, popup, child, resources)
    if child.image_part:
        obj.children.append(child)


def _social_items(element: ElementTree.Element) -> list["NavItem"]:
    from .pageplus import NavItem

    items: list[NavItem] = []
    for button in element.findall("Buttons/_item"):
        name = (button.get("_class") or "").split("::")[-1]
        items.append(NavItem(title=name.replace("ShareButton", "") or name, link=None))
    return items


def _polygon_path(raw: str) -> str | None:
    """A hotspot's clickable region: ``Polygon="_arr_p:4:0,0;24470,0;..."``."""
    from .serifxml import parse_array

    typecode, items = parse_array(raw)
    if not items:
        return None
    points: list[tuple[float, float]] = []
    for item in items:
        bits = item.split(",")
        if len(bits) == 2:
            points.append((pt(bits[0]), pt(bits[1])))
    if len(points) < 3:
        return None
    head = f"M {points[0][0]:.3f} {points[0][1]:.3f}"
    rest = " ".join(f"L {x:.3f} {y:.3f}" for x, y in points[1:])
    return f"{head} {rest} Z"


def _plain_text(html: str) -> str:
    """The words in an HTML fragment, for a caption or a report line."""
    text = _TAG_RE.sub(" ", html)
    for entity, char in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"')):
        text = text.replace(entity, char)
    return _WS_RE.sub(" ", text).strip()
