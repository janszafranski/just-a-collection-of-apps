"""A site model for WebPlus publications: the pages, and how they link.

``serif.pageplus`` reads a ``.wpp`` the way it reads a ``.ppp`` -- as a stack of
pages with objects on them. That is most of a website but it is not a website:
what makes one is that the pages have *names* and *file names*, sit in a tree,
carry a background that is not on any page object, and link to each other.

All of that is in ``document.xml`` under ``<WebSiteProp>``, and none of it is
reachable from a page. This module is the join:

``WebSiteProp/RootPage``  the site tree -- page name, output file name, nesting
``HomePage``              which page is ``index.html``
``WebPageProperties``     per page: background colour, background images,
                          a redirect, whether site search indexes it
``DocColours``            the four hyperlink colours of the whole site
``<WebPageProperties _ref>`` in each spread: which spread *is* which page
``MasterSpreads``         in each spread's layer: which master page it uses

A link stores its destination as an index into the spread order
(``serif.webobjects.read_link``), so resolving one to a file name needs both
halves and therefore lives here.
"""

from __future__ import annotations

import posixpath
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from . import pageplus, themeassets
from .pageplus import Document, Link, NavItem, Object, Page
from .serifxml import SerifContainer, pt

__all__ = [
    "Background",
    "BackgroundImage",
    "MasterPage",
    "Site",
    "SitePage",
    "read",
    "relative_href",
    "select_pages",
]

#: The three spellings of a navigation bar -- the theme-graphic one, the X8
#: button one, and the one Serif's own script draws. ``serif.webobjects``
#: reads all three into ``kind="nav"``; this module needs to tell a bar that
#: *could* have been generated at publish time from a social-share strip,
#: which is also ``kind="nav"`` and never is.
#:
#: The value is **how deep the generated tree goes**, because the two kinds of
#: bar show different amounts of the site. A menu is the top level with one
#: level of drop-down under it, which is what WebPlus's default settings give
#: it and what Serif's own stored preview of ``ladystella2.wpp`` shows. Every
#: ``ScriptNavBarObject`` in the 89 shipped templates is ``wp_navbar_sitemap``,
#: whose ``WriteMenu`` recurses on ``childArray`` with no depth limit -- a site
#: map is the whole site -- so that one is filled to the bottom.
_NAVBAR_DEPTH: dict[str, int | None] = {
    "ThemeGraphicNavBarObject": 2,
    "ButtonNavBarObject": 2,
    "ScriptNavBarObject": None,
}


def relative_href(target: str, from_directory: str) -> str:
    """``target``, which is relative to the top of the site, seen from a page.

    The exported site is opened off a disk as often as off a server, so every
    link in it is relative. A page in ``_hidden/9tlk9ssl/`` reaches the home
    page as ``../../index.html``; a page at the top reaches it unchanged.

    Anything that is already absolute -- a URL, a ``data:`` image, a path from
    the server root -- is handed back untouched, because it does not depend on
    where it is read from.
    """
    if not from_directory or not target:
        return target
    if target.startswith("/") or ":" in target.split("/", 1)[0]:
        return target
    return posixpath.relpath(target, from_directory)


@dataclass
class BackgroundImage:
    """One layer of a page background.

    A WebPlus page background is a stack of these, each positioned and tiled
    independently -- which is how Jan's 2015 site puts five coloured bands down
    a 3835pt page. They are not page objects: no amount of reading the spread
    finds them, and a render without them is a white page with his text
    floating on it.
    """

    part: str | None
    #: Where the image came from, which is the only thing left of one the
    #: publication links rather than embeds.
    filename: str | None = None
    #: For one WebPlus installed with itself and left out of the document: the
    #: local copy of it, found by ``serif.themeassets``. ``part`` stays
    #: ``None`` for these -- there is no container member to read -- so this is
    #: the second place the export looks before deciding a background is gone.
    theme_asset: Path | None = None
    #: ``"none"``, ``"x"``, ``"y"`` or ``"both"`` -- CSS's ``background-repeat``
    #: by another name, because that is what WebPlus wrote it out as.
    repeat: str = "none"
    position_x: str = "left"
    position_y: str = "top"
    offset_x: float = 0.0
    offset_y: float = 0.0
    fixed: bool = False


@dataclass
class Background:
    colour: str | None = None
    images: list[BackgroundImage] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return self.colour is None and not self.images


@dataclass
class MasterPage:
    """One master page, as WebPlus's Pages tab lists it.

    A master is a spread like any other -- ``masterspreads/1.xml`` -- and
    ``serif.pageplus`` already reads its *objects*, because every page that
    uses one inherits them and a render without them is missing its header.
    What is not read there, and is read here, is the master as an **entry**:
    the thing Jan picks from in the Pages tab and sees stamped on each page
    row as ``[A]``.

    Nothing in any of Jan's twelve publications names a master. There is no
    ``PageName`` on a masterspread and nothing under ``WebSiteProp`` that
    refers to one, so the letter is **positional** -- the first masterspread
    part is A, the second is B -- which is exactly how WebPlus itself names
    them until somebody renames one, and the photographed Pages tab shows
    ``[A]`` and ``[B]`` against pages of a two-master site.
    """

    #: Position in the masterspread order, from zero.
    index: int
    #: ``A``, ``B``, ... -- what the Pages tab stamps on a page row.
    letter: str
    #: ``Master A``: WebPlus's own default name, which is all the file says.
    name: str
    #: The container part it was read from, so a caller can go back to it.
    part: str
    #: The ``_id`` a spread's ``MasterSpreads`` points at.
    identifier: str | None = None
    #: Pages using it. The Pages tab shows the count and `--check` reports a
    #: master nothing uses, which is true of neither of Jan's but is the kind
    #: of thing he would want told rather than hidden.
    pages: list["SitePage"] = field(default_factory=list)


@dataclass
class SitePage:
    """One page of the site: a spread, and everything WebPlus knows about it."""

    #: Position in the spread order. This is what a hyperlink's ``LinkPage``
    #: means, and it is **not** the position in the site tree.
    index: int
    name: str
    filename: str
    #: The directory WebPlus publishes this page into, relative to the top of
    #: the site and with ``/`` separators: ``""`` for a page at the top, which
    #: is 706 of Jan's 711. ``panto.wpp`` puts three pages behind
    #: ``_hidden/9tlk9ssl/`` and two more behind ``_hidden/``, and an admin
    #: page hidden on purpose has to stay hidden here too (JAN-117).
    directory: str = ""
    page: Page | None = None
    background: Background = field(default_factory=Background)
    children: list["SitePage"] = field(default_factory=list)
    parent: "SitePage | None" = None
    #: WebPlus's own "do not index this page" flag.
    search_exclude: bool = False
    #: Where this page sent a visitor on arrival, if it did.
    redirect: str | None = None
    #: The master page it uses, or ``None`` -- which is a real answer and not
    #: a gap: 57 of ``IT-Ltd2.wpp``'s 87 spreads carry an empty ``<_item/>``
    #: in ``MasterSpreads``, which is WebPlus's "(None)".
    master: MasterPage | None = None

    @property
    def path(self) -> str:
        """Where the page is published: its directory and its file name.

        This, and not ``filename``, is what two pages have to differ in before
        one of them is overwriting the other.
        """
        return f"{self.directory}/{self.filename}" if self.directory else self.filename

    @property
    def depth(self) -> int:
        depth, node = 0, self.parent
        while node is not None:
            depth += 1
            node = node.parent
        return depth


@dataclass
class Site:
    """A WebPlus publication as a website."""

    path: Path
    document: Document
    #: Every page, in spread order.
    pages: list[SitePage] = field(default_factory=list)
    #: The top of the site tree, each entry carrying its children.
    tree: list[SitePage] = field(default_factory=list)
    #: The master pages, in the order the parts are numbered, which is the
    #: order their letters run in.
    masters: list[MasterPage] = field(default_factory=list)
    home: SitePage | None = None
    title: str | None = None
    #: ``link``, ``hover``, ``active`` and ``visited``, as the site set them.
    link_colours: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    #: The navigation bars that carry no page list of their own, and so were
    #: built from the site tree by :func:`_fill_automatic_navbars`, each with
    #: the name it had before that function described it. Kept because they
    #: are the one part of the site that is a *function* of the tree: change
    #: which pages the site has and they have to be built again
    #: (:func:`select_pages`). A bar that read its own list out of the file is
    #: not in here, because that list is Serif's and is not ours to rewrite.
    generated_navbars: list[tuple[Object, str | None]] = field(default_factory=list)

    def page_at(self, index: int) -> SitePage | None:
        return self.pages[index] if 0 <= index < len(self.pages) else None

    def href(self, link: Link | None, from_directory: str = "") -> str | None:
        """Where a click goes, as something a browser can follow.

        A link to another page of the site becomes the path to that page *from
        the page the link is on*, so the exported site navigates offline from
        a subdirectory as well as from the top. A link to the outside world is
        left exactly as Jan wrote it, including the ones that point at sites
        that no longer exist -- rewriting those would be inventing history.
        """
        if link is None:
            return None
        if link.page_index is not None:
            target = self.page_at(link.page_index)
            if target is not None:
                return relative_href(target.path, from_directory)
            self.warnings.append(
                f"A link points at page {link.page_index}, which is past the end of "
                f"the {len(self.pages)} pages in this publication."
            )
        return link.url


# --- reading -----------------------------------------------------------------

_REPEAT = {"X": "x", "Y": "y", "XY": "both", "Both": "both", "None": "none"}
_POSITION_X = {"Centre": "centre", "Center": "centre", "Left": "left", "Right": "right", "Custom": "custom"}
_POSITION_Y = {"Centre": "centre", "Center": "centre", "Top": "top", "Bottom": "bottom", "Custom": "custom"}


def _publish_directory(
    element: ElementTree.Element | None, name: str, warnings: list[str]
) -> str:
    """The directory a page publishes into, from its ``WebSiteDirConn``.

    WebPlus stores it the way Windows writes a folder -- ``_hidden\\9tlk9ssl\\``
    -- so the separators are turned round and the trailing one dropped. The
    attribute is absent on 706 of Jan's 711 pages and that is the ordinary
    case, not a gap: those pages publish at the top of the site.

    A path that would climb out of the output directory is refused and said
    out loud rather than followed. Nothing in the archive does this, but what
    arrives here is a path out of a document file, and a document that asked
    to be written to ``..\\..\\`` would otherwise be obeyed.
    """
    if element is None:
        return ""
    connection = element.find("WebSiteDirConn")
    saved = connection.get("SavedPath") if connection is not None else None
    if not saved:
        return ""
    parts = [part for part in saved.replace("\\", "/").split("/") if part and part != "."]
    if not parts:
        return ""
    if saved[0] in "\\/" or ":" in parts[0] or ".." in parts:
        warnings.append(
            f"The page {name!r} publishes to {saved!r}, which is outside the site. "
            f"It was written at the top of the site instead."
        )
        return ""
    return "/".join(parts)


def _background(
    container: SerifContainer,
    document: Document,
    element: ElementTree.Element | None,
    resources: dict[str, tuple[str | None, str | None, tuple[int, int] | None]],
) -> Background:
    background = Background()
    if element is None:
        return background
    background.colour = pageplus._resolve_colour(document, element.find("BkgrndCol"))
    holder = element.find("Images")
    items = holder.findall("_item") if holder is not None else []
    if not items and element.find("Image") is not None:
        items = [element]
    for item in items:
        reference = item.find("Image")
        resolved = container.resolve(reference) if reference is not None else None
        identifier = resolved.get("_id") if resolved is not None else (
            reference.get("_ref") if reference is not None else None
        )
        member, filename, _pixels = resources.get(identifier or "", (None, None, None))
        if member is None and filename is None and resolved is not None:
            # A theme background WebPlus installed with itself rather than one
            # of Jan's pictures: listed with ``Embedded="0"`` and no data, so
            # the pixels were never in the document and are not recoverable
            # from it. Recorded by name instead of dropped, because "this page
            # had a background and here is what it was called" is a true and
            # useful thing to say, and a silently white page is not.
            filename = resolved.get("FileName")
        # ...and since JAN-107 the name is sometimes enough: Jan's own install
        # media is on his Seagate drive, and the 14 files his documents link
        # out of it are copied into the archive. Looked up only when the
        # document carried no pixels, so an embedded picture is never second-
        # guessed against a file on disk.
        asset = themeassets.find(filename) if member is None else None
        background.images.append(
            BackgroundImage(
                part=member,
                filename=filename,
                theme_asset=asset,
                repeat=_REPEAT.get(item.get("Repeat") or "", "none"),
                position_x=_POSITION_X.get(item.get("PositionTypeX") or "", "left"),
                position_y=_POSITION_Y.get(item.get("PositionTypeY") or "", "top"),
                offset_x=pt(item.get("PositionX")),
                offset_y=pt(item.get("PositionY")),
                fixed=(item.get("Attachment") == "Fixed"),
            )
        )
    return background


def _link_colours(document: Document, root: ElementTree.Element) -> dict[str, str]:
    """The four hyperlink colours of the whole site.

    They are scheme colours in Jan's 2015 site and literal ones in his 2008
    site, which is why they are resolved through the document's palette rather
    than read directly: ``colour_of`` returns nothing for a scheme index, by
    design, because only the document knows what index 9 is.
    """
    colours: dict[str, str] = {}
    doc_colours = root.find(".//DocColours")
    if doc_colours is None:
        return colours
    for tag, name in (
        ("LinkColour", "link"),
        ("LinkColourHover", "hover"),
        ("LinkColourActive", "active"),
        ("LinkColourVisited", "visited"),
        # The pre-X8 spelling, in the 2008 publication.
        ("HlinkCol", "link"),
        ("HlinkHovCol", "hover"),
        ("HlinkActCol", "active"),
        ("HlinkFolCol", "visited"),
    ):
        if name in colours:
            continue
        colour = pageplus._resolve_colour(document, doc_colours.find(tag))
        if colour:
            colours[name] = colour
    return colours


def _spread_page_ids(container: SerifContainer) -> list[str | None]:
    """For each spread, in order, the ``_id`` of its page properties.

    This is the join between the two halves of a WebPlus document: the spreads
    hold the objects and the site tree holds the names, and only
    ``<WebPageProperties _ref="1334"/>`` at the end of a spread says which is
    which. Jan's ``IT-Ltd2.wpp`` has 87 pages whose tree order and spread order
    differ almost everywhere -- the tree is how he arranged his site, the
    spreads are the order he made the pages in -- so pairing them by position
    would mislabel nearly every page.

    It is the reference that identifies the page, not the first element with
    that tag: an object on the page can carry a ``WebPageProperties`` of its
    own, written in full rather than as a reference. ``panto.wpp``'s spread 152
    holds nineteen of them -- one per PayPal form, then the page's -- and
    WebPlus X8's own 89 shipped templates do it on 204 of their 472 pages. So
    the reference wins wherever one exists, as it does for the master above.
    """
    identifiers: list[str | None] = []
    for name in container.numbered_parts("spreads/"):
        try:
            root = container.part(name)
        except Exception:  # a part this reader cannot parse is still a page
            identifiers.append(None)
            continue
        identifiers.append(next(
            (reference.get("_ref")
             for reference in root.iterfind(".//WebPageProperties")
             if reference.get("_ref")),
            None,
        ))
    return identifiers


def _letter(index: int) -> str:
    """``A``, ``B``, ... ``Z``, ``AA`` -- a spreadsheet column, as WebPlus counts.

    No publication of Jan's has more than two masters, so the second branch is
    never taken by his files. It is here rather than a cap at ``Z`` because a
    27th master silently sharing a letter with the first would be a lie on the
    page rows, and a letter nobody can read is better than a wrong one.
    """
    letters = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(ord("A") + remainder) + letters
    return letters


def _read_masters(container: SerifContainer) -> list[MasterPage]:
    """The master pages, in part order, which is the order of their letters."""
    masters: list[MasterPage] = []
    for index, name in enumerate(container.numbered_parts("masterspreads/")):
        identifier = None
        try:
            spread = container.part(name).find("_item")
        except Exception:  # a master this reader cannot parse is still a master
            spread = None
        if spread is not None:
            identifier = spread.get("_id")
        letter = _letter(index)
        masters.append(
            MasterPage(index=index, letter=letter, name=f"Master {letter}",
                       part=name, identifier=identifier)
        )
    return masters


def _spread_master_ids(container: SerifContainer) -> list[str | None]:
    """For each spread, in order, the ``_id`` of the master page it uses.

    A spread's layers carry ``<MasterSpreads>``, and the one that matters
    holds either ``<_item _ref="2034"/>`` -- that master -- or an empty
    ``<_item/>``, which is WebPlus's "(None)" and not a failure to read. Both
    occur in ``IT-Ltd2.wpp``: 29 spreads on master A, one on master B, and 57
    on no master at all.

    A spread with more than one layer referring to more than one master is not
    something WebPlus's own UI can make -- the master is a property of the
    page -- so the first reference found wins rather than inventing a page
    with two masters.
    """
    identifiers: list[str | None] = []
    for name in container.numbered_parts("spreads/"):
        found: str | None = None
        try:
            root = container.part(name)
        except Exception:
            identifiers.append(None)
            continue
        for reference in root.iterfind(".//MasterSpreads/_item"):
            if reference.get("_ref"):
                found = reference.get("_ref")
                break
        identifiers.append(found)
    return identifiers


def read(path: str | Path, *,
         scheme_colours: Sequence[str | None] | None = None,
         pages: Iterable[str] | None = None) -> Site:
    """Read one ``.wpp`` publication as a site.

    The pages come from :func:`serif.pageplus.read`; everything that makes them
    a *site* comes from ``document.xml``. A publication with no site structure
    at all -- an empty WebPlus template, which Jan has one of -- still reads,
    with one page per spread named after its number, because a reader that
    refuses is less use than one that says what it found.

    *scheme_colours* is handed straight to :func:`serif.pageplus.read` and is
    how a new site is written in the colour scheme Jan picked off the chooser;
    see that function for why it is a read-time argument and not a repaint.

    *pages* is the other half of starting a site from a template: the pages
    Serif's step 4 left ticked, by file name. It is applied here rather than
    by the caller because the automatic navigation bars are built from the
    site tree a few lines below, and a bar built from all nine pages and then
    corrected is a bar that has to be built twice. ``None`` -- every path into
    one of Jan's own publications -- reads the whole site, which is what it has
    always done. See :func:`select_pages`.
    """
    path = Path(path)
    document = pageplus.read(path, scheme_colours=scheme_colours)
    site = Site(path=path, document=document, title=document.title)

    with SerifContainer.open(path) as container:
        resources = pageplus._read_resources(container)
        spread_ids = _spread_page_ids(container)
        site.masters = _read_masters(container)
        masters_by_id = {
            master.identifier: master
            for master in site.masters if master.identifier
        }
        spread_masters = _spread_master_ids(container)
        root = container.optional_part("document.xml")
        properties: dict[str, ElementTree.Element] = {}
        tree_order: list[tuple[str, ElementTree.Element, str | None]] = []

        if root is not None:
            site.link_colours = _link_colours(document, root)
            site_prop = root.find(".//WebSiteProp")
            root_page = site_prop.find("RootPage") if site_prop is not None else None

            def walk(node: ElementTree.Element, parent_uid: str | None) -> None:
                for item in node.findall("_item"):
                    page_properties = item.find("PageProperties")
                    if page_properties is None:
                        continue
                    identifier = page_properties.get("_id") or ""
                    properties[identifier] = page_properties
                    tree_order.append((identifier, page_properties, parent_uid))
                    walk(item, identifier)

            if root_page is not None:
                walk(root_page, None)

        by_id: dict[str, SitePage] = {}
        for index, identifier in enumerate(spread_ids):
            element = properties.get(identifier or "")
            name = (element.get("PageName") if element is not None else None) or f"Page {index + 1}"
            filename = (element.get("FileName") if element is not None else None) or (
                "index.html" if index == 0 else f"page{index + 1}.html"
            )
            redirect = None
            if element is not None:
                redirect_link = element.find("RedirectLink")
                redirect = redirect_link.get("LinkText") if redirect_link is not None else None
            site_page = SitePage(
                index=index,
                name=name,
                filename=filename,
                directory=_publish_directory(element, name, site.warnings),
                page=document.pages[index] if index < len(document.pages) else None,
                background=_background(
                    container, document,
                    element.find("BackgroundInfo") if element is not None else None,
                    resources,
                ),
                search_exclude=(element is not None and element.get("SmartSearchExclude") == "1"),
                redirect=redirect,
            )
            master = masters_by_id.get(
                spread_masters[index] if index < len(spread_masters) else None
            )
            if master is not None:
                site_page.master = master
                master.pages.append(site_page)
            site.pages.append(site_page)
            if identifier:
                by_id[identifier] = site_page

        # The tree, in Jan's own order, over the pages found above.
        for identifier, _element, parent_id in tree_order:
            child = by_id.get(identifier)
            if child is None:
                continue
            parent = by_id.get(parent_id or "")
            if parent is not None and parent is not child:
                child.parent = parent
                parent.children.append(child)
            else:
                site.tree.append(child)

        if not site.tree:
            site.tree = list(site.pages)
            if root is not None and properties:
                site.warnings.append(
                    "The site tree does not name any of this publication's spreads; "
                    "pages are listed in the order they appear in the file."
                )

        # ``path`` and not ``filename``: ``panto.wpp`` has three pages called
        # ``index.html`` and only one of them is at the top of the site. The
        # other two are the pages Jan hid, and neither is his home page.
        site.home = next((page for page in site.pages if page.path == "index.html"), None)
        if site.home is None and site.pages:
            site.home = site.tree[0] if site.tree else site.pages[0]

    if pages is not None:
        select_pages(site, pages)
    _fill_automatic_navbars(site)
    site.warnings.extend(document.warnings)
    return site


# --- choosing which pages a site has ----------------------------------------


def _objects_of(site: Site) -> Iterator[Object]:
    """Every object a link could be on, once each.

    A master page's objects are reached through the pages that use it: the
    reader inherits them into each page's layers rather than keeping the
    master as a page of its own, which matters here because a theme's
    navigation bar and its footer links are master objects. ``seen`` is what
    makes a shared one relinked once rather than once per page.
    """
    seen: set[int] = set()

    def walk(objects: list[Object]) -> Iterator[Object]:
        for obj in objects:
            if id(obj) in seen:
                continue
            seen.add(id(obj))
            yield obj
            if obj.story is not None:
                yield from walk(obj.story.inline_objects)
            yield from walk(obj.children)

    for site_page in site.pages:
        if site_page.page is not None:
            yield from walk(site_page.page.objects)


def select_pages(site: Site, pages: Iterable[str]) -> tuple[str, ...]:
    """Give the site these pages and no others. Returns what was left out.

    This is Serif's step 4 -- *uncheck any pages you don't want* -- done to a
    site that has already been read, and it is the one part of writing a new
    site that is not a copy of something (``docs/webwriter-new-sites.md`` §4).
    Dropping a page is not dropping a row, because three things in a WebPlus
    site are stated as *positions in the spread order*:

    * **every hyperlink.** ``Link.page_index`` is an index into the spreads,
      so removing one page moves the target of every link after it. Left
      alone, a new site missing its Gallery would have its Contact Us button
      opening Article 02 -- which is worse than the page not being there,
      because it looks like it works.
    * **every automatic navigation bar.** Those bars are a function of the
      site tree and WebPlus built them at publish time; they are rebuilt here
      from the tree that is left (:attr:`Site.generated_navbars`).
    * **the tree and the masters**, which both hold the pages by reference.

    A page is named by its file -- ``aboutus.html`` -- or by its published
    path, and two rules are applied over and above the names given:

    * **the home page always stays.** A site with no home page is not a site.
    * **a page that stays brings its ancestors with it.** Asked for a
      sub-page whose parent is not wanted, this keeps the parent rather than
      leave a page that nothing on the site can navigate to. The chooser's own
      tick boxes go the other way round -- unticking a parent clears its
      sub-pages (:meth:`serif.templates.Template.selected`) -- and the two
      agree on every one of the 89 templates, which ``tests/test_project.py``
      asserts rather than assumes.

    Links pointing at a page that went are emptied rather than repointed:
    ``None`` is a link that does nothing, and a guess would be a link that
    goes somewhere Jan did not ask for. Navigation entries pointing at one are
    dropped outright, because an entry in a menu that does nothing is worse
    than an entry that is not in the menu.
    """
    if not site.pages:
        return ()
    wanted = set(pages)
    home = site.home or (site.tree[0] if site.tree else site.pages[0])

    def ticked(page: SitePage) -> bool:
        return page is home or page.filename in wanted or page.path in wanted

    # A ticked page keeps itself *and every page above it*, which is the
    # ancestor rule stated as the one walk that cannot get it backwards: from
    # each page that was asked for, upwards. Written this way round because
    # the other way round -- keep a page if any ancestor of it is ticked -- is
    # the same sentence read in the wrong direction, and since the home page
    # is always ticked and almost every page hangs off it, it keeps the whole
    # site and unticking a page does nothing at all. The ``not in`` guard is
    # also what stops a tree with a loop in it from spinning here.
    kept: set[int] = set()
    for page in site.pages:
        if not ticked(page):
            continue
        node: SitePage | None = page
        while node is not None and id(node) not in kept:
            kept.add(id(node))
            node = node.parent

    keep = [page for page in site.pages if id(page) in kept]
    left_out = tuple(page.path for page in site.pages if id(page) not in kept)
    if not left_out:
        return ()

    moved = {page.index: position for position, page in enumerate(keep)}

    def relink(link: Link | None) -> None:
        if link is not None and link.page_index is not None:
            link.page_index = moved.get(link.page_index)

    def prune(items: list[NavItem]) -> list[NavItem]:
        out = []
        for item in items:
            item.children = prune(item.children)
            if (item.link is not None and item.link.kind == "page"
                    and item.link.page_index is not None
                    and item.link.page_index not in moved):
                continue
            relink(item.link)
            out.append(item)
        return out

    for obj in _objects_of(site):
        relink(obj.link)
        if obj.nav:
            obj.nav = prune(obj.nav)

    site.pages = keep
    for position, page in enumerate(keep):
        page.index = position
    for page in keep:
        page.children = [one for one in page.children if id(one) in kept]
        if page.parent is not None and id(page.parent) not in kept:
            page.parent = None
    for master in site.masters:
        master.pages = [one for one in master.pages if id(one) in kept]

    def trim(branch: list[SitePage]) -> list[SitePage]:
        out = []
        for page in branch:
            if id(page) in kept:
                page.children = trim(page.children)
                out.append(page)
            else:
                out.extend(trim(page.children))
        return out

    site.tree = trim(site.tree) or list(keep)
    site.home = home if id(home) in kept else keep[0]

    # The generated bars are a function of the tree that has just changed, so
    # they are built again rather than edited: editing is what ``prune`` just
    # did to the bars carrying Serif's own list, and it is the wrong operation
    # for a bar whose list was never in the file at all. Empty when this runs
    # from inside :func:`read`, where the bars have not been built yet and the
    # fill a few lines below sees the tree this function left.
    for bar, label in site.generated_navbars:
        _build_navbar(site, bar, label)

    site.warnings.append(
        f"{len(left_out)} page(s) of this publication were not wanted and are "
        f"not in this site: {', '.join(left_out)}."
    )
    return left_out


def _tree_items(pages: list[SitePage], depth: int | None) -> list["NavItem"]:
    """A branch of the site tree as navigation-bar entries, ``depth`` levels deep.

    ``depth=1`` is the pages given and none of their children; ``None`` is all
    the way down. See :data:`_NAVBAR_DEPTH` for which bar gets which.
    """
    from .pageplus import NavItem

    items: list[NavItem] = []
    for page in pages:
        item = NavItem(title=page.name, link=Link(kind="page", page_index=page.index))
        if depth is None or depth > 1:
            item.children.extend(
                _tree_items(page.children, None if depth is None else depth - 1)
            )
        items.append(item)
    return items


def _build_navbar(site: Site, obj: Object, label: str | None) -> None:
    """Fill one generated bar from the site tree, and say so in its name.

    Its own function because it happens twice: once when the site is read,
    and again if :func:`select_pages` takes pages out from under it. The
    label is passed in rather than read back off ``widget``, which by then
    holds the sentence this function wrote last time.
    """
    obj.nav = _tree_items(site.tree, _NAVBAR_DEPTH[obj.serif_class])
    obj.widget = (
        f"{label or 'Navigation bar'}, generated from the site tree "
        f"({len(obj.nav)} links)"
    )


def _fill_automatic_navbars(site: Site) -> int:
    """Give an automatic navigation bar the links WebPlus would have given it.

    A navigation bar comes in two kinds and the file does not call them by
    different names. One carries its own page list: the pages are in the object
    and ``serif.webobjects`` reads them. The other carries nothing at all -- it
    is *generated from the site tree when the site is published*, so the object
    holds only the theme and the font, and reading it honestly produces an
    empty bar.

    Jan's automatic bars are the main menu of their site: a 7-item column down
    the left of ``ladystella2.wpp`` and a 10-item column on ``panto.wpp``,
    which is exactly the number of top-level pages each site has. So the bar is
    filled from the top of the tree, which is what WebPlus does for one with
    its default settings, and what the preview Serif stored in
    ``ladystella2.wpp`` shows down the left-hand side.

    This applies to all three spellings of the object. ``ladystella2020.wpp``
    is the X8 re-save of ``ladystella2.wpp``, and its seven bars are
    ``ButtonNavBarObject``s carrying the same empty ``NavTreeOptions`` with the
    same ``FactoryType`` of ``SameLevel`` or ``ChildLevel`` -- so they are
    generated at publish time exactly as the X5 save's were.

    The third is a ``ScriptNavBarObject``, and it is the same situation read
    out of a different file: the six in WebPlus X8's own ``Sample06``-
    ``Sample11`` carry ``<NavTreeOptions AllowEmpty="1"><Target/>`` and no tree
    whatever, and the script that draws them -- shipped in the document, and
    quoted in ``serif.webobjects._script_bar_style`` -- takes its ``navtree``
    as an argument. WebPlus supplied it at publish time; here the site does.
    What differs is only the depth: see :data:`_NAVBAR_DEPTH`.
    """
    from .pageplus import Object

    if not site.tree:
        return 0

    filled = 0

    def walk(objects: list[Object]) -> None:
        nonlocal filled
        for obj in objects:
            if obj.kind == "nav" and not obj.nav and obj.serif_class in _NAVBAR_DEPTH:
                # A script bar is the only one of the three with a name of its
                # own -- Serif's ``NavBarDescription``, "Site Map 2" -- and
                # ``serif.webobjects`` leaves it in ``widget`` to be kept here.
                label = obj.widget if obj.serif_class == "ScriptNavBarObject" else None
                _build_navbar(site, obj, label)
                site.generated_navbars.append((obj, label))
                filled += 1
            walk(obj.children)

    for site_page in site.pages:
        if site_page.page is not None:
            walk(site_page.page.objects)
    if filled:
        site.warnings.append(
            f"{filled} navigation bar(s) carry no page list of their own: WebPlus built them "
            "from the site tree when publishing, and so does this reader."
        )
    return filled
