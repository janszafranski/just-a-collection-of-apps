"""Identify Serif documents: which app wrote it, and which format era it is in.

This is deliberately the *first* module in the project, because the whole
recreation splits on one boundary that a user cannot see from the filename:

  * **SerifXML era** (X3, ~2009, onwards) -- a ZIP container holding XML parts
    whose root element is ``SerifXML version="1.0"``. Readable with nothing but
    the Python standard library.
  * **OLE2 era** (pre-X3) -- a Microsoft Compound File Binary container holding
    undocumented binary streams. The container is readable; the streams inside
    are a reverse-engineering job.

Provenance for the signatures below is PRONOM, the UK National Archives format
registry (see ``docs/format-findings.md``), not guesswork:

  * ``fmt/1518``  Serif PhotoPlus Image X3 onwards -- ZIP container; byte
    sequences ``SerifXML version="1.0"`` and ``DocSize=`` within the first 64
    bytes of ``Root.xml`` / ``document.xml``.
  * ``fmt/1529``  Serif PagePlus Publication X3 -- ZIP container; byte sequences
    ``SerifXML version="1.0"`` (first 64 bytes) and ``Serif PagePlus 13``
    (first 128 bytes) within ``Root.xml`` / ``summary.xml``.
  * ``fmt/1523``  Serif DrawPlus Drawing X3 -- same SerifXML/ZIP arrangement.

Nothing here opens, patches or circumvents a Serif binary, and nothing here
needs the network.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

# --- container magic ---------------------------------------------------------

ZIP_MAGIC = b"PK\x03\x04"
# MS-CFB section 2.2: the compound file header signature.
OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
# A third container, found under JAN-100 in `callie_pp.ppx` on the Seagate:
# neither a ZIP nor an OLE2 file but its own small format, six ASCII bytes of
# signature followed immediately by a JPEG preview of the design. Recorded
# because reporting it as "unrecognised container" told Jan nothing, and the
# file is not corrupt -- it is a PagePlus design pack rather than a
# publication.
PPX_MAGIC = b"!#PPX "

ERA_SERIFXML = "serifxml"
ERA_OLE2 = "ole2"
ERA_UNKNOWN = "unknown"

# --- what the SerifXML parts are called -------------------------------------

# PRONOM names these three; matching is case-insensitive because the casing of
# parts inside a ZIP is not something we get to rely on.
ROOT_PART_NAMES = ("root.xml", "document.xml", "summary.xml")

SERIFXML_MARKER = b'SerifXML version="1.0"'
DOCSIZE_MARKER = b"DocSize="

# How much of a part to read when hunting for markers. PRONOM looks in the
# first 64-128 bytes; we read more so a stray XML declaration or BOM ahead of
# the root element cannot hide the marker from us.
_SNIFF_BYTES = 4096

# The product string Serif writes into the container, e.g. "Serif PagePlus 13".
_PRODUCT_RE = re.compile(rb"Serif\s+(PhotoPlus|PagePlus|DrawPlus|WebPlus|MoviePlus|CraftArtist)\s*([0-9A-Za-z.]{0,8})")

# The whole version quad out of ``AppName="Serif WebPlus 16,0,2,26"``. Serif
# writes it comma-separated there and dot-separated in the save history, hence
# both separators.
_APPNAME_RE = re.compile(
    rb'AppName="Serif\s+(PhotoPlus|PagePlus|DrawPlus|WebPlus|MoviePlus|CraftArtist)'
    rb'\s*([0-9]+(?:[.,][0-9]+)*)'
)

# ``<SerifXML version="1.0" app_version="8.0.2.21" ...>`` -- the version on the
# root element itself, which is where **MoviePlus** puts it and the only place
# it puts it. A ``.mvp`` has no ``summary.xml``, writes no ``AppName=`` and
# names no product anywhere in its XML, so without this every one of Jan's 30
# MoviePlus projects reports its version as ``None`` (JAN-106).
#
# It is a *fallback*, deliberately tried after ``AppName=`` and the product
# string: it carries no product name, only digits, so it cannot say which app
# wrote the file -- and the three apps that do write ``AppName=`` never write
# ``app_version=`` at all, so nothing already identified changes.
_APP_VERSION_RE = re.compile(rb'<SerifXML\b[^>]*\sapp_version="([0-9]+(?:[.,][0-9]+)*)"')

# Every version that ever saved this document, oldest first, out of
# ``<SaveHistory><_item _value="Serif WebPlus 10.0"/>...``. This is the only
# place in the archive that records a document's whole editing life.
_SAVE_HISTORY_RE = re.compile(
    rb'_value="Serif\s+(?:PhotoPlus|PagePlus|DrawPlus|WebPlus|MoviePlus|CraftArtist)'
    rb'\s*([0-9]+(?:[.,][0-9]+)*)"'
)

# --- version number -> the name Serif sold it under -------------------------
#
# Jan owned PhotoPlus Ultimate X8, PagePlus X8, WebPlus X8 and MoviePlus X3,
# and reasonably asked why this project kept talking about X2 and X3 (JAN-100).
# The answer is that a document records the *internal* version that saved it,
# not a marketing name, so "Serif PagePlus 18" has to be translated before it
# means anything to him. The translation is kept here rather than in a comment
# because `tests/test_identify.py` checks the anchored rows against his own
# files.
#
# Provenance, because a wrong row here would mislabel his archive:
#
# * **PagePlus 13 = X3** is PRONOM's, quoted in this module's docstring:
#   fmt/1529 is "Serif PagePlus Publication X3" and matches the byte string
#   "Serif PagePlus 13". Counting up from that anchor gives 18 = X8, which is
#   the version that saved seven of Jan's publications.
# * **WebPlus 16 = X8** is anchored at both ends by his own documents.
#   `IT-Ltd2013.wpp` says `AppName="Serif WebPlus 16,0,2,26"` with
#   `CompileTime="Mar 10 2015"`, and X8 was the last WebPlus Serif shipped;
#   `IT-Ltd2-2008.wpp`, saved in April 2008, says 11, and X2 was the WebPlus
#   on sale in 2008. The gap between them is one short because **WebPlus had
#   no X3** -- Serif went X2 -> X4 -- which is exactly the kind of thing that
#   makes counting from a single anchor wrong.
# * **PhotoPlus** follows the same numbering as PagePlus, and is marked
#   unverified below because nothing in Jan's archive checks it: his one
#   PhotoPlus file is pre-X3 OLE2 and carries no SerifXML version at all.
# * **DrawPlus is deliberately absent.** His two drawings say "DrawPlus 4.0"
#   and "5.0", from before the X series began, and nothing here establishes
#   where the X numbering started. A guess would be indistinguishable from a
#   fact once it is in a table.
RELEASE_NAMES: dict[str, dict[int, str]] = {
    # 19 = X9 is the row added for JAN-100's second question: X8 was the disc
    # Jan had to hand, not the last release. PagePlus is the *only* one of his
    # products that had a release after X8 -- see LAST_RELEASE below. X9 is
    # version 19.0, released 16 November 2015.
    "PagePlus": {12: "X2", 13: "X3", 14: "X4", 15: "X5", 16: "X6", 17: "X7", 18: "X8", 19: "X9"},
    "WebPlus": {11: "X2", 12: "X4", 13: "X5", 14: "X6", 15: "X7", 16: "X8"},
    "PhotoPlus": {12: "X2", 13: "X3", 14: "X4", 15: "X5", 16: "X6", 17: "X7", 18: "X8"},
    # One row, from Jan's own installer: the bundle `Serif_MoviePlus_X6.zip`
    # on the NAS has `Serif.MoviePlus.X6.v8.0.0.14/` as its first entry, so
    # MoviePlus X6 is internal version 8 -- MoviePlus never joined the shared
    # numbering the other products use. Nothing establishes X2..X5, and they
    # are left out rather than interpolated; X6 was the last MoviePlus.
    "MoviePlus": {8: "X6"},
}

#: Products whose table above is not checked against a document of Jan's.
#:
#: PhotoPlus's rows are not a guess -- Wikipedia's release list runs
#: PhotoPlus 11 (2006) -> X2 (2007) -> X3 -> ... -> X8 (10 Aug 2015) with no
#: gap and no skipped name, which puts X2 at 12 and X8 at 18, the same
#: numbering as PagePlus. But his one PhotoPlus file is pre-X3 OLE2 and
#: carries no SerifXML version at all, so no file of his can catch an error
#: here.
#:
#: MoviePlus's single row has three artifacts behind it and is listed anyway,
#: because all three agree about the *same* version and nothing checks any
#: other: the installer bundle `Serif.MoviePlus.X6.v8.0.0.14`, the 30 projects
#: fetched under JAN-106 (every one `app_version="8.0.2.21"`), and the
#: `Documents/MoviePlus X6` working folder on his Windows machine. A table
#: anchored at one point can still be wrong at every other point.
RELEASES_UNVERIFIED = ("PhotoPlus", "MoviePlus")


@dataclass(frozen=True)
class LastRelease:
    """The last version of a product Serif ever shipped."""

    #: Serif's name for it, e.g. ``"X9"``.
    name: str
    #: The internal version number, or ``None`` where it is not established.
    version: int | None
    #: When it shipped, as Serif's own release history records it.
    released: str
    #: Anything a reader of this table needs to know, in one sentence.
    note: str = ""


# --- the ceiling: the last version of each product Serif ever shipped -------
#
# JAN-100 again, and the more important half of it. Jan's first point was that
# he owned X8, not X2/X3. His second was that **X8 was not the newest either**
# -- those were the discs he happened to have, and later versions were
# downloaded -- and that the recreations had better be aimed at the last
# version of each app rather than at whatever he happened to save a file with.
#
# That is a question the project could not previously answer, because nothing
# in it wrote down where the format stops. It does now, and the answer is
# mostly reassuring: for four of his five products **X8 is the last version
# Serif ever shipped**. PagePlus is the one exception, by a single release.
#
# Provenance: Serif's own release history as recorded by Wikipedia's version
# tables for each product (consulted 7 November 2026) plus, for MoviePlus,
# Jan's own installer. Dates are included so a wrong row is falsifiable.
# Nothing here is inferred from a file of Jan's -- his archive's newest save
# is PagePlus 18 and WebPlus 16, which is below this ceiling by construction.
LAST_RELEASE: dict[str, LastRelease] = {
    "PagePlus": LastRelease(
        "X9", 19, "16 November 2015",
        "The only one of Jan's products with a release after X8. Last build "
        "19.0.2.22, 28 April 2017.",
    ),
    "WebPlus": LastRelease(
        "X8", 16, "2013",
        "Serif announced in March 2016 that X8 would be the final WebPlus and "
        "that nothing would replace it; sales ended around December 2016.",
    ),
    "PhotoPlus": LastRelease(
        "X8", 18, "10 August 2015",
        "Legacy on the arrival of Affinity Photo; no further updates.",
    ),
    "DrawPlus": LastRelease(
        "X8", None, "23 March 2015",
        "DrawPlus went X6 (2013) straight to X8 (2015) with no X7, so its "
        "internal version number cannot be counted to and is left unset.",
    ),
    "MoviePlus": LastRelease(
        "X6", 8, "2012",
        "Internal version 8.0.0.14, from the installer on Jan's own NAS.",
    ),
    # Added under JAN-100's third question -- "I bought, downloaded and
    # installed ALL serif's apps". PanoramaPlus is the sixth product his own
    # records prove he had: `PanoramaPlus X4` is in the £225 Loyalty Value
    # Deal on his order screenshot, and `PanoramaPlus.rar` (171 MiB,
    # PanoramaPlus 3, 2006) is on the Seagate. No internal version number is
    # established, because no `.pap` of his exists to read one out of.
    "PanoramaPlus": LastRelease(
        "X4", None, "2011",
        "Serif's last panorama product; discontinued without replacement. "
        "Jan owned it, but no PanoramaPlus project of his survives, so there "
        "is nothing here for a reader to be behind.",
    ),
}


# --- what Jan actually licensed, which is a third separate question --------
#
# JAN-100 asked three things over the course of a day and the project kept
# answering with whichever of them it had a table for:
#
#   1. which version *saved* this file        -> the file's own SaveHistory
#   2. which version was the *last* one made  -> LAST_RELEASE, above
#   3. which version did **I own**             -> this, and nothing had it
#
# Conflating 1 and 3 is what cost him an afternoon believing the recreations
# were aimed at software he never used. So this is written down separately,
# with its source, and it is allowed to disagree with both of the others.
#
# Provenance: Serif support reading his own account, 1 September 2022, kept
# verbatim in `serif-archive/provenance/`. Note that it is *not* exhaustive --
# Serif answered about the products Jan had named -- so absence from this
# table means "no first-party record found", never "he did not own it".
LICENCED_EDITIONS: dict[str, str] = {
    "DrawPlus": "X6",
    "PagePlus": "X8",
    "PhotoPlus": "X8",
    "MoviePlus": "X6",
    # Not in that email, but established by his own disks: the WebPlus X8
    # Electronic Software Delivery package is on the Seagate and five of his
    # sites were last saved by WebPlus 16.0.4.32.
    "WebPlus": "X8",
    # From his earlier order screenshot, order E12999DXD, the Loyalty Value
    # Deal; install media (PanoramaPlus 3) is on the Seagate too.
    "PanoramaPlus": "X4",
}

#: There is no first-party record of a **PagePlus X9** licence, which is the
#: one product with a release after X8 -- Serif's own account listing says X8,
#: and no `.ppp` on any disk of his is version 19. Recorded as a negative
#: because "we looked and it is not there" is worth keeping; a later receipt
#: could still overturn it.
NO_LICENCE_RECORD_FOR = ("PagePlus X9", "DrawPlus X8", "CraftArtist")


def licenced_edition(app: str | None) -> str | None:
    """The edition of ``app`` Jan is recorded as owning, if any is recorded."""
    return LICENCED_EDITIONS.get(app) if app else None


def last_release(app: str | None) -> LastRelease | None:
    """The last version of ``app`` Serif ever shipped, where it is recorded."""
    return LAST_RELEASE.get(app) if app else None


def newest_known_version(app: str | None) -> int | None:
    """The highest internal version this reader has a *name* for."""
    table = RELEASE_NAMES.get(app) if app else None
    return max(table) if table else None


def version_number(version: str | None) -> int | None:
    """The leading integer of ``"18,0,2,26"``; ``None`` if it is not one."""
    if not version:
        return None
    head = re.split(r"[.,]", version, maxsplit=1)[0]
    try:
        return int(head)
    except ValueError:
        return None


def release_name(app: str | None, version: str | None) -> str | None:
    """Serif's name for an internal version, e.g. ``("WebPlus", "16")`` -> ``X8``.

    ``None`` when the product has no table, the version predates the X series,
    or the string is not a version at all. A caller showing this to Jan should
    fall back to the raw number rather than to silence: "WebPlus 10" is still
    more use than nothing.
    """
    if not app or not version:
        return None
    table = RELEASE_NAMES.get(app)
    if table is None:
        return None
    head = version_number(version)
    return table.get(head) if head is not None else None


# --- extension -> app -------------------------------------------------------

# Only extensions we have a source for. An unknown extension is reported as
# unknown rather than guessed at: a wrong app label here would send the reader
# down the wrong XML vocabulary.
EXTENSION_APPS = {
    ".spp": "PhotoPlus",   # PRONOM fmt/1518
    ".ppp": "PagePlus",    # PRONOM fmt/1529
    ".ppb": "PagePlus",    # PRONOM fmt/1529
    ".ppx": "PagePlus",    # PRONOM fmt/1529
    ".dpp": "DrawPlus",    # PRONOM fmt/1523
    ".dpa": "DrawPlus",    # PRONOM fmt/1523
    ".wpp": "WebPlus",     # extension in common use; era still to be confirmed
    # No PRONOM record exists for MoviePlus. This row is from Jan's own 30
    # projects (JAN-106), which is better provenance than a registry entry:
    # every one is a ZIP whose `document.xml` is `<SerifXML version="1.0"
    # app_version="8.0.2.21" ...>` with a `CMoviePlusTimeline` as its first
    # child element. The extension was the whole reason the archive spent
    # three days believing he had no video projects -- the sweep asked for
    # `.mpl`, and a Serif MoviePlus project is `.mvp`.
    ".mvp": "MoviePlus",
    # PanoramaPlus, added under JAN-100 after Jan said he had bought and
    # installed *every* Serif application. The extension is not a guess and
    # not from a registry: his own `PanoramaPlus.rar` install media on the
    # Seagate carries `PanoramaPlus/Samples/Golf (from video).pap`, so a
    # PanoramaPlus project is `.pap`. Asking for the right extension is the
    # whole lesson of `.mvp` above -- and this time the answer is a true zero:
    # no `.pap` exists on the Seagate, the NAS index or Google Drive.
    ".pap": "PanoramaPlus",
}

# Which open-source engine the recreation of each app sits on. See
# docs/engine-decision.md -- recorded here so `serif-inspect` can tell Jan
# where a given file of his is heading.
APP_ENGINES = {
    "PhotoPlus": "Krita",
    "DrawPlus": "Inkscape",
    "PagePlus": "Scribus",
    # Not Scribus, deliberately: a website already has a layout engine. See
    # docs/webwriter.md. This said "(not planned)" until v0.5 built it.
    "WebPlus": "the browser, and its own canvas",
    "MoviePlus": "(not planned -- Kdenlive already does this)",
    "CraftArtist": "(undecided)",
    # Jan owned it (order E12999DXD) and the install media is on the Seagate,
    # but no project of his survives anywhere -- so there is nothing to port.
    "PanoramaPlus": "(not planned -- no document found; Hugin already does this)",
}


@dataclass
class Identification:
    """What we can say about one file without a format specification."""

    path: Path
    era: str = ERA_UNKNOWN
    app: str | None = None
    #: App as claimed by the file's own contents, where it says so.
    app_from_contents: str | None = None
    #: App as implied by the filename extension.
    app_from_extension: str | None = None
    product_version: str | None = None
    #: Every Serif version that ever saved this document, oldest first, as the
    #: document's own ``SaveHistory`` records it. Empty for the OLE2 tier,
    #: which keeps no such list.
    save_history: list[str] = field(default_factory=list)
    #: Names of the entries inside the container, for a ZIP or an OLE2 file.
    parts: list[str] = field(default_factory=list)
    #: Which root part carried the SerifXML marker.
    marker_part: str | None = None
    #: Which module reads this pre-X3 container's streams, where one does.
    #: ``None`` for the SerifXML tier, and for an OLE2 part layout nothing
    #: here has a reader for yet -- pre-X3 PagePlus, as of JAN-105.
    ole2_reader: str | None = None
    has_docsize: bool = False
    size_bytes: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def readable_today(self) -> bool:
        """True when some reader in this project opens this file's pages.

        It used to mean "SerifXML", because for a year that was the only tier
        anything read. Two readers of the OLE2 tier exist now --
        ``serif.photoplus`` since JAN-101 and ``serif.drawplusole2`` since
        JAN-105 -- so the question is which part layout is inside, not which
        container. Pre-X3 PagePlus is still a no, and
        :attr:`ole2_reader` is what says which.
        """
        return self.era == ERA_SERIFXML or self.ole2_reader is not None

    @property
    def engine(self) -> str | None:
        return APP_ENGINES.get(self.app) if self.app else None

    @property
    def release(self) -> str | None:
        """Serif's name for the version that saved this, e.g. ``"X8"``."""
        return release_name(self.app, self.product_version)

    @property
    def last_release(self) -> LastRelease | None:
        """The last version of this document's app Serif ever shipped."""
        return last_release(self.app)

    @property
    def at_last_release(self) -> bool | None:
        """Was this saved by the last version Serif ever shipped?

        ``None`` when the question cannot be answered: no version recorded in
        the container (the whole OLE2 tier), no recorded last release, or a
        last release whose internal number is not established (DrawPlus).
        """
        final = self.last_release
        mine = version_number(self.product_version)
        if final is None or final.version is None or mine is None:
            return None
        return mine >= final.version

    @property
    def standing(self) -> str | None:
        """Where this save sits against the end of the product's life.

        The sentence Jan asked for on JAN-100: not just which version saved a
        document, but whether that version was the last one there was.
        """
        final = self.last_release
        if final is None:
            return None
        mine = version_number(self.product_version)
        if mine is None:
            return f"the last {self.app} was {final.name} ({final.released})"
        if final.version is None:
            return (
                f"the last {self.app} was {final.name} ({final.released}); its "
                "internal version number is not established, so this cannot be "
                "placed against it"
            )
        if mine > final.version:
            return (
                f"newer than {final.name}, which Serif shipped as the last "
                f"{self.app} -- so either this table is wrong or the file is not "
                "what it says"
            )
        if mine == final.version:
            return f"{final.name} is the last {self.app} Serif ever shipped"
        shown = release_name(self.app, str(final.version)) or final.name
        return (
            f"superseded by {shown} ({final.version}), {final.released} -- the "
            f"last {self.app} Serif shipped"
        )

    @property
    def version_description(self) -> str:
        """The version as it should be shown to Jan: ``"WebPlus 16 (X8)"``.

        Both halves, never just one. The number is what is in the file and the
        X name is what he bought, and either on its own is the thing that made
        JAN-100 confusing.
        """
        if not self.app:
            return "unknown"
        if not self.product_version:
            # The OLE2 tier has no SerifXML version. Saying so beats an
            # implied "version 0".
            return f"{self.app}, version not recorded in the container"
        shown = f"{self.app} {self.product_version}"
        name = self.release
        if name:
            return f"{shown} ({name})"
        return shown


def _sniff_serifxml(path: Path, ident: Identification) -> None:
    """Look inside a ZIP container for the SerifXML markers."""
    try:
        with zipfile.ZipFile(path) as zf:
            ident.parts = zf.namelist()
            candidates = [n for n in ident.parts if n.lower().lstrip("/") in ROOT_PART_NAMES]
            # If none of the documented root parts are present, still check any
            # top-level .xml: a version we have no PRONOM record for may name
            # its parts differently, and finding the marker is what matters.
            if not candidates:
                candidates = [
                    n for n in ident.parts
                    if n.lower().endswith(".xml") and "/" not in n.strip("/")
                ]
            # Every candidate is read, not just the first one carrying the
            # marker. This used to return on the first, and for a .wpp the
            # first is `document.xml`, which has the marker and no version in
            # it -- so every one of Jan's websites identified with
            # `product_version = None` while `summary.xml`, one entry further
            # on, said `AppName="Serif WebPlus 16,0,2,26"`. That is the whole
            # of JAN-100's "why are you building for earlier versions": the
            # version was in his files all along and the reader walked past it.
            found = False
            for name in candidates:
                try:
                    with zf.open(name) as part:
                        head = part.read(_SNIFF_BYTES)
                except (KeyError, OSError, zipfile.BadZipFile):
                    continue
                if SERIFXML_MARKER not in head:
                    continue
                if not found:
                    ident.era = ERA_SERIFXML
                    ident.marker_part = name
                    found = True
                if DOCSIZE_MARKER in head:
                    ident.has_docsize = True

                # `AppName=` is the version that *last saved* the document and
                # is preferred over a bare product string, which can be any
                # mention of Serif anywhere in the part.
                match = _APPNAME_RE.search(head) or _PRODUCT_RE.search(head)
                if match and ident.product_version is None:
                    ident.app_from_contents = match.group(1).decode("ascii")
                    version = match.group(2).decode("ascii").strip()
                    ident.product_version = version or None
                elif match and ident.app_from_contents is None:
                    ident.app_from_contents = match.group(1).decode("ascii")

                # Last resort: the bare `app_version=` on the root element,
                # which is the only version a MoviePlus project records. It
                # names no product, so it can supply a version but can never
                # set `app_from_contents` -- a `.mvp` is identified as
                # MoviePlus by its extension and its `CMoviePlusTimeline`,
                # not by this number.
                if ident.product_version is None:
                    version_only = _APP_VERSION_RE.search(head)
                    if version_only:
                        ident.product_version = version_only.group(1).decode("ascii")

                if not ident.save_history:
                    ident.save_history = [
                        m.group(1).decode("ascii")
                        for m in _SAVE_HISTORY_RE.finditer(head)
                    ]
            if found:
                return
            ident.notes.append(
                "ZIP container with no SerifXML marker in its root XML parts -- "
                "not a Serif document, or a part layout we have not seen."
            )
    except zipfile.BadZipFile:
        ident.notes.append("Starts with a ZIP signature but will not open as a ZIP (truncated?).")


def _sniff_ole2(path: Path, ident: Identification) -> None:
    """Look inside an MS-CFB container: which app, and can we read the page?

    The OLE2 tier used to be reported as one undifferentiated
    reverse-engineering job, which was true when it was written and has not
    been since JAN-101. It is three different answers now, and a file that
    opens should not be told it does not.

    The producing application is in the standard OLE property set rather than
    anywhere Serif-specific, so this costs one stream read and is the only
    place in this tier either the product or its version is written down --
    ``Serif DrawPlus 4.0``, ``Serif PagePlus 7.0``.
    """
    from . import oleps
    from .ole2 import OLE2Error, OLE2File

    try:
        with OLE2File.open(path) as container:
            ident.parts = container.listdir()
            if _OLE2_SUMMARY in container.listdir(streams_only=True):
                found = oleps.read(container.read(_OLE2_SUMMARY))
                # "Serif DrawPlus 4.0" -- product then version, Windows style.
                words = (found.app or "").split()
                if len(words) >= 2 and words[0] == "Serif":
                    ident.app_from_contents = words[1]
                    if len(words) > 2:
                        ident.product_version = words[2]
    except (OLE2Error, OSError) as exc:
        # Still the pre-X3 tier -- the eight bytes said so and they are not
        # ambiguous. What it is not is a container we can look inside, and
        # saying which of the two is wrong is the whole value of this note.
        ident.notes.append(
            "Pre-X3 OLE2 container by its signature, but it will not open as "
            f"one, so it is the reverse-engineering tier and unreadable even "
            f"there: {exc}"
        )
        return

    ident.ole2_reader = next(
        (name for marker, name in _OLE2_READERS if any(
            part == marker or part.startswith(marker + "/") for part in ident.parts
        )),
        None,
    )
    if ident.ole2_reader:
        ident.notes.append(
            f"Pre-X3 OLE2 container, and {ident.ole2_reader} reads it. The "
            "container is standard and the streams inside are undocumented, so "
            "this is reverse-engineering checked against Serif's own thumbnail "
            "of the document rather than against a specification."
        )
    else:
        ident.notes.append(
            "Pre-X3 OLE2 container, and no reader here knows this part layout, "
            "so it is still the reverse-engineering tier. It holds: "
            + ", ".join(sorted(ident.parts)[:8])
        )


_OLE2_SUMMARY = "\x05SummaryInformation"

#: A stream or storage that says which reader opens this container, best
#: first. ``Spreads`` is DrawPlus 4/5 naming its page; ``Contents`` is the
#: one-opaque-blob convention PhotoPlus and pre-X3 PagePlus share, and
#: ``serif.photoplus`` is the only reader of it today.
_OLE2_READERS: tuple[tuple[str, str], ...] = (
    ("Spreads", "serif.drawplusole2"),
    ("Contents", "serif.photoplus"),
)


def identify(path: str | Path) -> Identification:
    """Identify one file. Never raises for an unreadable or foreign file."""
    path = Path(path)
    ident = Identification(path=path)
    ident.app_from_extension = EXTENSION_APPS.get(path.suffix.lower())

    try:
        stat = path.stat()
        ident.size_bytes = stat.st_size
        with path.open("rb") as handle:
            magic = handle.read(8)
    except OSError as exc:
        ident.notes.append(f"Cannot read: {exc.strerror or exc}")
        return ident

    # A file can have the right name, the right size and the right date and
    # still hold nothing. Jan's Seagate carries ten `.ppp` and `.wpp` like
    # that: Dropbox and OneDrive "online-only" placeholders, copied to the
    # backup drive as sparse files, so the directory entry claims 340,402
    # bytes while not one block is allocated and every byte reads as zero.
    #
    # This matters more than it sounds. Every sweep before this one
    # reconciled file *names* against the archive, and a placeholder answers a
    # name check perfectly -- so the one failure mode that cannot be caught by
    # looking at filenames is a document that appears to be safely backed up
    # and is in fact empty. Saying "unrecognised container (first bytes: 00 00
    # ...)" buries that; saying "placeholder" makes it actionable.
    allocated = getattr(stat, "st_blocks", None)
    if stat.st_size and not magic.strip(b"\x00") and allocated is not None and allocated * 512 * 2 < stat.st_size:
        ident.notes.append(
            f"Empty placeholder, not a document: the name claims "
            f"{stat.st_size:,} bytes but only {allocated * 512:,} are "
            "allocated and the file reads as zeros. This is how a cloud "
            "'online-only' file looks once it has been copied to another "
            "disk -- the bytes were never on the drive. Look for a real copy "
            "elsewhere; do not count this one as recovered."
        )
        # The extension is all there is to go on, and it is still worth
        # saying: "a PagePlus document is missing from here" beats "something
        # is missing from here".
        ident.app = ident.app_from_extension
        return ident

    if magic.startswith(ZIP_MAGIC):
        _sniff_serifxml(path, ident)
    elif magic == OLE2_MAGIC:
        ident.era = ERA_OLE2
        _sniff_ole2(path, ident)
    elif magic.startswith(PPX_MAGIC):
        ident.notes.append(
            "Serif design pack (`!#PPX`), not a publication: a small "
            "container holding a JPEG preview and the design's own data. "
            "Neither of the two document tiers, and not something Scribus "
            "has an equivalent of, so nothing imports it today."
        )
    elif magic[:5] == b"<?xml" or magic.lstrip()[:7] == b"<Serif":
        ident.notes.append("Bare XML, not a container -- unexpected for a Serif document.")
    else:
        ident.notes.append(f"Unrecognised container (first bytes: {magic.hex(' ') or 'empty file'}).")

    # The file's own claim wins over the extension; a renamed file is common in
    # a 20-year archive, a file that lies about its own product string is not.
    ident.app = ident.app_from_contents or ident.app_from_extension

    if (
        ident.app_from_contents
        and ident.app_from_extension
        and ident.app_from_contents != ident.app_from_extension
    ):
        ident.notes.append(
            f"Extension says {ident.app_from_extension} but the file says "
            f"{ident.app_from_contents}; trusting the file."
        )

    # A document saved by a version above the top of the table is the one case
    # where this reader is out of date rather than merely incomplete, and it
    # has to say so out loud. Silence here is what cost Jan an afternoon on
    # JAN-100: a `.wpp` whose version the reader never looked at reported no
    # version at all, and nothing flagged that as odd.
    newest = newest_known_version(ident.app)
    mine = version_number(ident.product_version)
    if newest is not None and mine is not None and mine > newest:
        named = release_name(ident.app, str(newest)) or str(newest)
        ident.notes.append(
            f"Saved by {ident.app} {ident.product_version}, which is newer than "
            f"any version this reader has a name for (newest known: {newest} = "
            f"{named}). The container will still open; a newer version may have "
            "renamed or added object types, and those are reported as "
            "unsupported rather than silently dropped. Worth a line in "
            "serif/identify.py."
        )

    return ident
