"""What a Serif MoviePlus ``.mvp`` project is, and what it points at.

This is a **reader of the container, not a recreation of the application**.
``docs/engine-decision.md`` says MoviePlus is "not planned -- Kdenlive already
does this", and JAN-106 did not change that; it fetched Jan's 30 projects off
the Seagate and asked what is in them, so that the decision can be made on
evidence instead of on the belief that he had no video work at all.

## The answer to "what is a .mvp"

**ZIP plus SerifXML**, the same arrangement as his publications and websites --
not the OLE2 tier, and not a third thing. Measured on all 30 of his projects
and on 18 of Serif's own shipped templates, every one of them::

    document.xml     <SerifXML version="1.0" app_version="8.0.2.21"
                      root="C:\\Users\\Jan\\OneDrive\\Documents">
                       <timeline _class="CMoviePlusTimeline">
                     the timeline: CVideoTrack / CAudioTrack per layer, each
                     `_ref`-ing a source by id
    Sources.xml      one `<_object _class="CVideoFileSource" name= path=>` per
                     clip actually on the timeline, with its transitions,
                     motion envelopes and keyframes
    gallery.xml      the media basket -- everything he gathered for the
                     project, whether or not it ended up on the timeline
    LinkSets.xml     which sources move together when one is dragged
    export.xml       the render settings, as a nested escaped SerifXML blob
                     (`General - 1080p PAL 16:9`, H.264, 9 Mbit)
    auxiliary.xml    the preview/proxy cache: `<preview_files subfolder=>` and
                     absolute paths into `Documents\\MoviePlus X6\\Preview Files`
    story.xml,       present only where he used titles -- the text and its
    stylesheet.xml   formatting
    Root.xml         the part index, naming the parts above in order

Three consequences worth having before anyone writes a reader:

1. **The era question needs no work.** ``serif.identify`` already returns
   ``serifxml`` for these, and the version too, once ``.mvp`` is in
   ``EXTENSION_APPS`` and ``app_version=`` is read off the root element --
   which is the only place MoviePlus records a version. There is no
   ``summary.xml`` and no ``AppName=`` in a ``.mvp``.
2. **Nothing is embedded.** A ``.mvp`` is 3.5 KB to 93 KB because it holds no
   media whatsoever -- only paths. That is why ``media_references`` below
   exists, and why "do these files still mean anything" is a question about
   Jan's disks rather than about his projects.
3. **The paths are Windows paths, relative to a root the document names.**
   ``root="C:\\Users\\Jan\\OneDrive\\Documents"`` on the root element, and then
   ``path="..\\Pictures\\patreon.png"`` against it. Note where ``..`` lands:
   ``..\\Pictures`` is ``OneDrive\\Pictures``, while ``..\\..\\Documents`` is the
   *local* ``C:\\Users\\Jan\\Documents``, not the OneDrive one. Resolving these
   by hand is how you conclude a clip is missing when it is not.

Nothing here opens, patches or circumvents a Serif binary, and nothing here
needs the network.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path, PureWindowsPath

#: The part that every ``.mvp`` has and that carries the version and the root.
DOCUMENT_PART = "document.xml"

#: The element that makes a ZIP of SerifXML a *MoviePlus* project rather than
#: a publication or a website. Checked rather than trusting the extension.
TIMELINE_CLASS = "CMoviePlusTimeline"

#: What MoviePlus counts time in. Every ``translation``, ``range``, ``offset``
#: and transition ``duration`` in a ``.mvp`` is an integer number of these.
#:
#: Nothing in the file says so, and getting it wrong does not look like an
#: error -- it looks like a project whose clips are all in the wrong places,
#: which is a thing you can stare straight at and not see. So it is derived,
#: and from two independent kinds of evidence that ``tests/test_movieplus.py``
#: re-checks rather than from one that merely fits.
#:
#: **His own finished films say so.** Three of the thirty projects were
#: rendered and the renders survive, measured in JAN-106:
#:
#:     rape1.mvp              1,193.7 s     rape1MGTOW.mp4          19m54s
#:     xpallodoc response.mvp   914.1 s     xpallodoc response.mp4  15m14s
#:     kropotkin.mvp            874.7 s     kropotkin.mp4           14m34s
#:
#: Three exact matches, to within a second on a quarter of an hour. At half
#: this tick all three come out at exactly twice their own film's length.
#:
#: **And no clip can run past the end of its own source.** Each file source
#: caches how long MoviePlus found the file to be (``format/@samples``), so
#: ``range/@right`` has to land inside it. At this tick 17 of the 359 video
#: clips with a cached length overrun it, which is what you would expect of a
#: file replaced after it was cut; at half this tick 182 of 359 do, which is
#: not a thing that can happen to half an archive.
#:
#: The number itself: 88,200 x 100,000, which divides every rate MoviePlus can
#: hold -- 44,100 and 48,000 samples, 24/25/30 frames, and the 1001-denominator
#: NTSC rates -- so one tick serves sound and picture at once. One frame is a
#: whole number of ticks at all three rates Jan used: 352,800,000 at 25,
#: 294,294,000 at 30000/1001, 367,867,500 at 24000/1001.
TICKS_PER_SECOND = 8_820_000_000

#: ``frame_rate="23.976"`` is written decimal and means the exact NTSC-film
#: rate, not 23.976 on the nose. Kept as fractions because that is what makes
#: a frame a whole number of ticks.
FRAME_RATES = {
    "23.976": Fraction(24000, 1001),
    "29.97": Fraction(30000, 1001),
    "59.94": Fraction(60000, 1001),
}

_ROOT_RE = re.compile(r'<SerifXML\b[^>]*\sroot="([^"]*)"')
_APP_VERSION_RE = re.compile(r'<SerifXML\b[^>]*\sapp_version="([^"]*)"')

#: A clip placed on the timeline. MoviePlus writes the class as
#: ``CVideoFileSource`` for both pictures and video (an image is a video source
#: with one sample), ``CAudioFileSource`` for sound, and ``CVideoProcSource``
#: for a generated one such as a colour or a QuickMovie's own effect.
#:
#: **One ``_object`` per placement, not per file.** ``answers to skeptiks.mvp``
#: has 173 of these pointing at 35 distinct files -- ``MTLkKp6Gc.png`` is
#: ``_id="166"`` and ``_id="180"``, the same picture cut in twice. Which number
#: you want depends on the question: ``Project.media`` is the distinct files,
#: because "does this still exist" is asked of a file, and ``Project.placements``
#: is the count of cuts, because that is the size of a conversion job.
_SOURCE_RE = re.compile(
    r'<_object\b[^>]*\s_class="(C\w*Source)"[^>]*?\sname="([^"]*)"'
    r'[^>]*?\spath="([^"]*)"'
)

#: Any source object at all, with or without a ``path``. Counted so that the
#: ones *without* a path are visible rather than silently skipped.
_ANY_SOURCE_RE = re.compile(r'<_object\b[^>]*\s_class="(C\w*Source)"')

#: ``<_object _id="7" _class="CDrawSource" name="Text">`` -- an on-screen title.
#: It has **no ``path``**, because it is not a file: it is text Jan typed, and
#: the text itself is in ``story.xml`` with its formatting in
#: ``stylesheet.xml``. These are the reason a project can have 43 more source
#: objects than it has media files, and they are his work as much as the
#: footage is.
TITLE_CLASS = "CDrawSource"

#: ``<_object _class="CVideoProcSource" name="QuickShape 1">`` -- a *generated*
#: source: a QuickShape, a colour, a QuickMovie's own background. No path
#: because there is no file, same as a title.
GENERATED_CLASS = "CVideoProcSource"

#: The source classes that legitimately carry no ``path``. Anything else
#: without one is a surprise, and ``read`` records it as a note rather than
#: skipping it quietly -- which is how JAN-100's missing ``.wpp`` version went
#: unnoticed through four sweeps.
PATHLESS_CLASSES = (TITLE_CLASS, GENERATED_CLASS)

#: An item in the media basket, which is a superset of what is on the timeline.
_MEDIA_ITEM_RE = re.compile(
    r'<_item\b[^>]*\s_class="CMediaItem"[^>]*?\sname="([^"]*)"[^>]*?\spath="([^"]*)"'
)

#: ``<preview_files subfolder="credits\" docpath="...\credits.mvp">`` -- the
#: project's own name for its proxy cache, and the path it was last saved to.
_SUBFOLDER_RE = re.compile(r'<preview_files\b[^>]*\ssubfolder="([^"]*)"')
_DOCPATH_RE = re.compile(r'<preview_files\b[^>]*\sdocpath="([^"]*)"')


@dataclass(frozen=True)
class MediaReference:
    """One clip a project points at, as the project spells it."""

    #: The name MoviePlus shows in the media pane.
    name: str
    #: Exactly the ``path=`` attribute, Windows separators and all.
    raw_path: str
    #: Whether it is on the timeline (``Sources.xml``) or only gathered into
    #: the media basket (``gallery.xml``). Both are his work; only the first is
    #: in the edit.
    on_timeline: bool

    @property
    def is_absolute(self) -> bool:
        """``C:\\Program Files (x86)\\Serif\\...`` rather than a relative path.

        True for MoviePlus's own shipped backgrounds, which he used in
        ``uncommon intro``, and for nothing else of his.
        """
        return PureWindowsPath(self.raw_path).is_absolute()


@dataclass(frozen=True)
class Transition:
    """A cross-fade or audio fade at one end of a clip.

    MoviePlus writes these **per clip**, not between clips: the clip carries an
    ``in_transition`` and an ``out_transition``, and a cross-fade between two
    clips on one track is the two of them overlapping by its duration. That is
    why ``Track.clips`` can overlap and why an importer must not treat an
    overlap as corruption -- 380 of the 414 overlaps across Jan's thirty
    timelines are exactly one of these durations.

    ``duration`` is absent on a transition MoviePlus is drawing at its default
    length, which is why ``seconds`` can be ``0.0`` on a transition that is
    nonetheless there.
    """

    name: str
    seconds: float


@dataclass(frozen=True)
class Title:
    """The words of one on-screen title, out of ``story.xml``.

    A ``CDrawSource`` has no ``path`` because it is not a file; it holds a
    ``column`` reference into ``story.xml``, where the text Jan typed is, with
    its formatting in ``stylesheet.xml``. 246 of these across his projects, and
    no backup gap can touch them.
    """

    #: The paragraphs, newline-joined, exactly as typed.
    text: str
    #: Point size off ``Height=`` (Serif counts in 1/1000 pt), or ``None``
    #: where the title inherits the stylesheet's default.
    points: float | None = None
    #: ``FontFace=``, e.g. ``"Humanst521 BT"``.
    font: str | None = None
    #: ``"left"`` / ``"center"`` / ``"right"`` off ``AlignType``.
    align: str = "center"
    #: Where the title sits, as a fraction of the frame away from its centre,
    #: y **downwards** -- the sign convention ``FlowBox`` uses, where a line's
    #: top edge is the smaller number. ``(0.0, 0.0)`` is dead centre.
    offset: tuple[float, float] = (0.0, 0.0)
    #: What the title was then scaled by on screen, off the first column of
    #: its motion matrix. 103 of his 246 titles carry one, between 0.69 and
    #: 1.33, so ``points`` alone is the size he *chose* and ``points * scale``
    #: is the size it was *drawn* at.
    scale: float = 1.0


@dataclass
class Clip:
    """One placement on one track: a cut, with its trim and its fades.

    Exactly one per source object -- checked across all 66 projects, where
    every one of the 2,223 sources is referenced by exactly one track item, so
    "a clip" and "a source" are the same thing in a ``.mvp`` even when two
    clips are the same file.

    ``start``/``end`` are seconds on the **timeline**; ``source_in`` is seconds
    into the file. MoviePlus stores the first as ``range`` plus
    ``transform/translation/@ll`` and the second as ``range/@left`` alone, so a
    clip dragged left has a negative translation and a trimmed one a positive
    ``left``.
    """

    #: ``_id`` in ``Sources.xml``. Stable within one project, nothing more.
    source_id: str
    #: ``video`` | ``audio`` | ``title`` | ``generated``. A still picture is a
    #: ``video`` clip with ``still`` set, because that is how MoviePlus holds
    #: it -- a video source with one sample.
    kind: str
    #: What MoviePlus shows on the clip: a filename, or ``"Text"`` for a title.
    name: str
    #: The ``path=`` attribute, Windows separators and all, or ``None`` for a
    #: title or a generated source, which have no file.
    raw_path: str | None
    start: float
    end: float
    source_in: float = 0.0
    #: ``transform/@scale``: a time stretch. 1.0 on 95% of Jan's clips; where
    #: it is not, the clip was slowed or sped up and ``source_in`` is the
    #: position before that stretch, so a conversion that ignores it puts the
    #: clip in the right place with the wrong footage inside it.
    time_scale: float = 1.0
    in_transition: Transition | None = None
    out_transition: Transition | None = None
    #: ``opacity=`` where MoviePlus recorded one, else ``None`` for opaque.
    opacity: float | None = None
    muted: bool = False
    reversed_: bool = False
    #: ``samples="1"``: a picture rather than footage.
    still: bool = False
    #: ``repeat_mode``: what MoviePlus does when the clip is longer than the
    #: file. ``"Static"`` holds the last frame, ``"Loop"`` starts it again.
    #: This is not a detail -- it is the explanation for 16 of the 18 clips in
    #: his projects that are trimmed past the end of their own source, and an
    #: importer without it either refuses them or cuts them short.
    repeat: str | None = None
    #: ``format/@samples``: frames for a video source, samples for an audio
    #: one. 0 where MoviePlus never probed the file.
    source_samples: int = 0
    #: The words, for a ``title``.
    title: Title | None = None

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


@dataclass
class Track:
    """One lane of the timeline, with the clips on it in start order.

    MoviePlus nests tracks in ``CVideoGroup``s, which is how it does
    picture-in-picture and grouped effects; ``group`` is the names of those
    groups outermost-first, so a flat list of tracks does not lose the fact
    that two of them were composited together before the result went over the
    rest.
    """

    name: str
    #: ``video`` or ``audio``.
    kind: str
    group: tuple[str, ...] = ()
    clips: list[Clip] = field(default_factory=list)

    @property
    def end(self) -> float:
        return max((c.end for c in self.clips), default=0.0)


@dataclass
class Project:
    """One ``.mvp``, read without opening a single byte of media."""

    path: Path
    #: ``app_version`` off the root element: ``"8.0.2.21"``.
    app_version: str | None = None
    #: The document's own ``root=``, which every relative path is against.
    document_root: str | None = None
    #: Where MoviePlus last saved it, out of ``auxiliary.xml``.
    saved_as: str | None = None
    #: The proxy-cache subfolder, which MoviePlus names after the document.
    preview_subfolder: str | None = None
    parts: list[str] = field(default_factory=list)
    #: The **distinct** files this project points at, timeline first. A file
    #: cut in twice appears once; see ``placements`` for the other count.
    media: list[MediaReference] = field(default_factory=list)
    #: How many source objects ``Sources.xml`` holds -- one per cut, so
    #: always >= ``len(on_timeline)``. The size of a conversion job.
    placements: int = 0
    #: On-screen titles: ``CDrawSource`` objects, which carry no path because
    #: they are text rather than a file. Counted here so that the gap between
    #: ``placements`` and the media is accounted for rather than unexplained.
    titles: int = 0
    notes: list[str] = field(default_factory=list)
    #: Whether ``document.xml`` holds a ``CMoviePlusTimeline``. This, not the
    #: extension, is what makes the file a MoviePlus project -- the same reason
    #: ``serif.identify`` trusts a document's contents over its name.
    is_movieplus: bool = False
    #: The timeline itself: the tracks top-to-bottom as MoviePlus lists them,
    #: with the clips on each. Empty where ``document.xml`` could not be
    #: parsed, which ``notes`` then says.
    tracks: list[Track] = field(default_factory=list)
    #: ``frame_rate`` off the project's own format, exact: ``Fraction(25)``,
    #: ``Fraction(24000, 1001)``.
    frame_rate: Fraction | None = None
    #: ``(720, 576)`` -- the stored frame, which for PAL is **not** the shape
    #: it is shown at; see ``pixel_aspect_ratio``.
    frame_size: tuple[int, int] | None = None
    #: 1.4568 on his PAL widescreen projects: 720x576 shown as 16:9. A
    #: conversion that ignores it squeezes a widescreen edit into 5:4.
    pixel_aspect_ratio: float | None = None

    @property
    def on_timeline(self) -> list[MediaReference]:
        return [m for m in self.media if m.on_timeline]

    @property
    def uses_titles(self) -> bool:
        """He used the title tool, so there is text to recover as well as a cut."""
        return "story.xml" in self.parts

    @property
    def duration(self) -> float:
        """How long the edit runs, in seconds."""
        return max((t.end for t in self.tracks), default=0.0)

    @property
    def display_size(self) -> tuple[int, int] | None:
        """The frame as it was meant to be *seen*, pixel aspect applied.

        ``720x576`` at 1.4568 is a 1049x576 picture, which is 16:9 within
        rounding -- and a 16:9 edit is what Jan made, whatever the stored
        frame says.
        """
        if not self.frame_size:
            return None
        width, height = self.frame_size
        if not self.pixel_aspect_ratio or self.pixel_aspect_ratio == 1.0:
            return width, height
        return max(2, round(width * self.pixel_aspect_ratio)), height

    def clips(self) -> list[Clip]:
        """Every placement on every track, in timeline order."""
        return sorted((c for t in self.tracks for c in t.clips),
                      key=lambda c: (c.start, c.end))


def resolve(reference: MediaReference | Clip, document_root: str | None) -> PureWindowsPath | None:
    """Where a clip was, as an absolute Windows path.

    ``None`` when the document names no root and the path is relative, which is
    the one case where the reference cannot be placed. An absolute reference
    needs no root and is returned as it stands. Also ``None`` for a ``Clip``
    with no path at all -- a title or a generated source was never a file.

    Takes a ``MediaReference`` (the question "does this file still exist", off
    the basket as well as the timeline) or a ``Clip`` (the same question asked
    of one cut, which is what an editor opening the project needs). The two
    carry the same ``raw_path``; nothing else of either is used.
    """
    if not reference.raw_path:
        return None
    raw = PureWindowsPath(reference.raw_path)
    if raw.is_absolute():
        # `PureWindowsPath` keeps `..` segments; a shipped-template path has
        # none, so there is nothing to normalise away here.
        return raw
    if not document_root:
        return None
    # `PureWindowsPath` does not collapse `..` (it cannot, without knowing
    # whether a segment is a symlink), so do it by hand. These are paths out of
    # a 2016 Windows profile; there is nothing to resolve them against.
    parts: list[str] = list(PureWindowsPath(document_root).parts)
    for part in raw.parts:
        if part == "..":
            # Never walk past the drive: `C:\` is parts[0] and stays.
            if len(parts) > 1:
                parts.pop()
        elif part != ".":
            parts.append(part)
    return PureWindowsPath(*parts)


def _read_part(zf: zipfile.ZipFile, name: str) -> str | None:
    try:
        with zf.open(name) as part:
            return part.read().decode("utf-8", "replace")
    except (KeyError, OSError, zipfile.BadZipFile):
        return None


def _seconds(ticks: str | int | None) -> float:
    """One MoviePlus time as seconds. ``None`` and ``""`` are zero."""
    if ticks in (None, ""):
        return 0.0
    try:
        return int(ticks) / TICKS_PER_SECOND
    except (TypeError, ValueError):
        return 0.0


def _frame_rate(text: str | None) -> Fraction | None:
    if not text:
        return None
    if text in FRAME_RATES:
        return FRAME_RATES[text]
    try:
        return Fraction(text).limit_denominator(1001)
    except (TypeError, ValueError):
        return None


def _transition(element: ET.Element | None) -> Transition | None:
    if element is None:
        return None
    return Transition(name=element.get("name") or "", seconds=_seconds(element.get("duration")))


def _title_text(column: ET.Element, deltas: dict[str, ET.Element]) -> Title:
    """One ``CTextColumn`` out of ``story.xml``, as words and a size.

    The size is on whichever of three places MoviePlus last wrote it: a
    ``<span>`` around the run, a ``<delta>`` the paragraph points at (which
    lives in ``stylesheet.xml``, not here), or the stylesheet default. Taking
    the first one found, largest-first within a paragraph, is what makes a
    two-size title report the size of its heading rather than its footnote.
    """
    paragraphs: list[str] = []
    points: float | None = None
    font: str | None = None
    align = "center"
    for para in column.iter("p"):
        paragraphs.append("".join(para.itertext()))
        align = {"0": "left", "1": "center", "2": "right"}.get(para.get("AlignType"), align)
        carriers = list(para.iter("span")) + [
            deltas[ref] for ref in (d.get("_ref") for d in para.iter("delta"))
            if ref in deltas
        ]
        for carrier in carriers:
            height = carrier.get("Height")
            if height and (points is None or float(height) / 1000.0 > points):
                points = float(height) / 1000.0
            font = font or carrier.get("FontFace")
    return Title(text="\n".join(paragraphs).strip(), points=points, font=font, align=align)


#: Serif counts text in 1/1000 pt and screens in pixels at 96 dpi, so a point
#: is 4/3 of a pixel. 120,000 on ``amistics`` is a 120 pt title = 160 px on its
#: 1080-tall frame, and its ``FlowBox`` is 499,200 units wide -- 34.7% of the
#: frame, which is what eight characters of Verdana at 160 px measure. That
#: cross-check is the only reason to believe the unit.
POINTS_PER_PIXEL = 0.75


def _titles(story: str | None, stylesheet: str | None) -> dict[str, Title]:
    """``story.xml`` as ``{column id: Title}``, or ``{}`` if there is none."""
    if not story:
        return {}
    deltas: dict[str, ET.Element] = {}
    for part in (stylesheet, story):
        if not part:
            continue
        try:
            root = ET.fromstring(part)
        except ET.ParseError:
            continue
        for obj in root.iter("_object"):
            if obj.get("_class") == "Story::CGlyphAttsDelta" and obj.get("_id"):
                deltas[obj.get("_id")] = obj
    try:
        root = ET.fromstring(story)
    except ET.ParseError:
        return {}
    return {
        obj.get("_id"): _title_text(obj, deltas)
        for obj in root.iter("_object")
        if obj.get("_class") == "CTextColumn" and obj.get("_id")
    }


def _title_for(source: ET.Element, titles: dict[str, Title]) -> Title | None:
    """The words on one ``CDrawSource``, through its column reference.

    The reference is written twice: once on the ``prototype``, which is the
    empty column MoviePlus made when the title was created, and once on the
    keyframe ``value``, which is the one holding what Jan typed. Reading the
    prototype gets you 246 empty titles.
    """
    column = None
    for envelope in source.iter("envelope"):
        if envelope.get("internal_name") != "TextSource":
            continue
        for value in envelope.iter("value"):
            ref = value.find("column")
            if ref is not None and ref.get("_ref") in titles:
                column = ref.get("_ref")
        if column is None:
            for proto in envelope.iter("prototype"):
                ref = proto.find("column")
                if ref is not None and ref.get("_ref") in titles:
                    column = ref.get("_ref")
    return titles.get(column) if column else None


def _title_placement(source: ET.Element) -> tuple[tuple[float, float], float]:
    """Where a title sits and what it was scaled by, off its motion envelope.

    ``lt_t="0.217,-0.304"`` is a fraction of the frame away from its centre,
    y **downwards**: that is the sign ``FlowBox`` uses, where a line of text
    runs from a negative top edge to a positive bottom one.

    ``lt_s="_arr_d:6:0.895;0;0;0;0.895;0"`` is the 2x3 matrix that follows,
    whose first entry is the horizontal scale. Only that one is taken: a title
    Jan stretched unevenly is not something this records, and all 103 of the
    scaled ones scale both axes alike.
    """
    offset, scale = (0.0, 0.0), 1.0
    for motion in source.iter("Motion"):
        for value in motion.iter("value"):
            raw = value.get("lt_t")
            if raw:
                try:
                    x, y = (float(n) for n in raw.split(",", 1))
                    offset = (x, y)
                except ValueError:
                    pass
            matrix = value.get("lt_s")
            if matrix:
                try:
                    scale = float(matrix.rsplit(":", 1)[-1].split(";")[0])
                except (IndexError, ValueError):
                    pass
            if raw or matrix:
                return offset, scale
    return offset, scale


#: ``_class`` -> what to call it. ``CVideoFileSource`` covers stills as well as
#: footage, which is why ``Clip.still`` exists rather than a fifth kind.
_SOURCE_KINDS = {
    "CVideoFileSource": "video",
    "CAudioFileSource": "audio",
    TITLE_CLASS: "title",
    GENERATED_CLASS: "generated",
}


def _clip(source: ET.Element, titles: dict[str, Title]) -> Clip:
    """One source object as a placement on a track."""
    transform = source.find("transform")
    translation = transform.find("translation") if transform is not None else None
    shift = _seconds(translation.get("ll") if translation is not None else None)
    extent = source.find("range")
    left = _seconds(extent.get("left") if extent is not None else None)
    right = _seconds(extent.get("right") if extent is not None else None)
    fmt = source.find("format")
    samples = int((fmt.get("samples") if fmt is not None else None) or 0)
    kind = _SOURCE_KINDS.get(source.get("_class"), "generated")
    opacity = source.get("opacity")
    clip = Clip(
        source_id=source.get("_id") or "",
        kind=kind,
        name=source.get("name") or "",
        raw_path=source.get("path"),
        start=left + shift,
        end=right + shift,
        source_in=left,
        time_scale=float((transform.get("scale") if transform is not None else None) or 1.0),
        in_transition=_transition(source.find("in_transition")),
        out_transition=_transition(source.find("out_transition")),
        opacity=float(opacity) if opacity is not None else None,
        muted=source.get("mute") == "1",
        reversed_=source.get("reverse") == "1",
        still=samples == 1,
        source_samples=samples,
        repeat=(source.get("repeat_mode") or "").strip() or None,
    )
    if kind == "title":
        title = _title_for(source, titles)
        if title is not None:
            offset, scale = _title_placement(source)
            clip.title = Title(text=title.text, points=title.points, font=title.font,
                               align=title.align, offset=offset, scale=scale)
    return clip


#: The classes a track can be wrapped in. ``CVideoMaster`` appears nested
#: inside a ``CVideoGroup`` in one of Jan's projects, which is why this is a
#: set of containers to descend through rather than a fixed three levels.
_TRACK_GROUPS = ("CVideoMaster", "CVideoGroup", "CAudioMaster")

_TRACK_KINDS = {"CVideoTrack": "video", "CAudioTrack": "audio"}


def _tracks(document: str, sources: str | None, titles: dict[str, Title],
            notes: list[str]) -> list[Track]:
    """The timeline, as tracks in the order MoviePlus lists them.

    Video tracks first and audio tracks after, each in document order, which
    for a video track is top-of-the-stack first: ``credits.mvp`` lists
    ``text2``, ``text3``, ``Video Track``, and its two titles are over its
    footage. Groups are flattened -- a track keeps the names of the groups it
    was in, and nothing else of them.
    """
    try:
        root = ET.fromstring(document)
    except ET.ParseError as exc:
        notes.append(f"{DOCUMENT_PART} is not parsable XML: {exc}")
        return []
    placements: dict[str, Clip] = {}
    if sources:
        try:
            for source in ET.fromstring(sources).iter("_object"):
                if source.get("_class", "").endswith("Source") and source.get("_id"):
                    placements[source.get("_id")] = _clip(source, titles)
        except ET.ParseError as exc:
            notes.append(f"Sources.xml is not parsable XML: {exc}")

    tracks: list[Track] = []
    dangling = 0

    def descend(element: ET.Element, group: tuple[str, ...]) -> None:
        nonlocal dangling
        for child in element:
            cls = child.get("_class")
            if cls in _TRACK_KINDS:
                clips = []
                for item in child.findall("_item"):
                    ref = item.get("_ref")
                    if ref is None:
                        continue
                    if ref not in placements:
                        dangling += 1
                        continue
                    clips.append(placements[ref])
                clips.sort(key=lambda c: (c.start, c.end))
                tracks.append(Track(name=child.get("name") or cls, kind=_TRACK_KINDS[cls],
                                    group=group, clips=clips))
            elif cls in _TRACK_GROUPS:
                inner = group
                if cls == "CVideoGroup":
                    inner = group + (child.get("name") or cls,)
                descend(child, inner)

    timeline = root.find("timeline")
    descend(timeline if timeline is not None else root, ())
    if dangling:
        notes.append(
            f"{dangling} track item(s) reference a source id that is not in "
            "Sources.xml, so that cut is not in the timeline read here."
        )
    return [t for t in tracks if t.kind == "video"] + [t for t in tracks if t.kind == "audio"]


#: ``<format frame_rate="25" interlace="TopFirst"><format frame_size="720,576"
#: pixel_aspect_ratio="1.4568"/></format>`` on the ``CVideoMaster``. The outer
#: element carries the rate and the inner one the shape, which is why this
#: wants a parse rather than one regular expression.
def _format(document: str) -> tuple[Fraction | None, tuple[int, int] | None, float | None]:
    """The project's own rate, frame and pixel aspect, or three ``None``s."""
    try:
        root = ET.fromstring(document)
    except ET.ParseError:
        return None, None, None
    for element in root.iter():
        if element.get("_class") != "CVideoMaster":
            continue
        outer = element.find("format")
        if outer is None:
            break
        inner = outer.find("format")
        size = (inner.get("frame_size") if inner is not None else None) or ""
        aspect = inner.get("pixel_aspect_ratio") if inner is not None else None
        try:
            width, height = (int(n) for n in size.split(",", 1))
        except ValueError:
            width = height = 0
        return (
            _frame_rate(outer.get("frame_rate")),
            (width, height) if width and height else None,
            float(aspect) if aspect else None,
        )
    return None, None, None


def read(path: str | Path) -> Project:
    """Read one ``.mvp``. Never raises for a foreign or damaged file."""
    path = Path(path)
    project = Project(path=path)
    try:
        zf = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as exc:
        project.notes.append(f"Not a readable ZIP container: {exc}")
        return project

    with zf:
        project.parts = zf.namelist()

        document = _read_part(zf, DOCUMENT_PART)
        if document is None:
            project.notes.append(
                f"No {DOCUMENT_PART}: a ZIP, but not a MoviePlus project."
            )
            return project
        project.is_movieplus = TIMELINE_CLASS in document
        if not project.is_movieplus:
            project.notes.append(
                f"{DOCUMENT_PART} has no {TIMELINE_CLASS} -- SerifXML, but not "
                "a MoviePlus timeline."
            )
        match = _APP_VERSION_RE.search(document)
        project.app_version = match.group(1) if match else None
        match = _ROOT_RE.search(document)
        project.document_root = match.group(1) if match else None

        auxiliary = _read_part(zf, "auxiliary.xml") or ""
        match = _SUBFOLDER_RE.search(auxiliary)
        project.preview_subfolder = match.group(1).rstrip("\\/") if match else None
        match = _DOCPATH_RE.search(auxiliary)
        project.saved_as = match.group(1) if match else None

        # Timeline first, so that a clip both on the timeline and in the basket
        # is recorded as the stronger of the two.
        seen: set[tuple[str, str]] = set()
        for part_name, pattern, on_timeline in (
            ("Sources.xml", _SOURCE_RE, True),
            ("gallery.xml", _MEDIA_ITEM_RE, False),
        ):
            text = _read_part(zf, part_name)
            if text is None:
                continue
            if on_timeline:
                sources = _ANY_SOURCE_RE.findall(text)
                project.placements = len(sources)
                project.titles = sources.count(TITLE_CLASS)
                pathless = project.placements - len(pattern.findall(text))
                expected = sum(sources.count(c) for c in PATHLESS_CLASSES)
                if pathless > expected:
                    project.notes.append(
                        f"{pathless - expected} source object(s) in "
                        f"{part_name} carry no path and are not a title or a "
                        "generated source. Something is being walked past."
                    )
            for found in pattern.finditer(text):
                groups = found.groups()
                name, raw_path = groups[-2], groups[-1]
                key = (name.lower(), raw_path.lower())
                if key in seen:
                    continue
                seen.add(key)
                project.media.append(
                    MediaReference(name=name, raw_path=raw_path, on_timeline=on_timeline)
                )

        project.frame_rate, project.frame_size, project.pixel_aspect_ratio = _format(document)
        project.tracks = _tracks(
            document,
            _read_part(zf, "Sources.xml"),
            _titles(_read_part(zf, "story.xml"), _read_part(zf, "stylesheet.xml")),
            project.notes,
        )
        placed = sum(len(t.clips) for t in project.tracks)
        if placed != project.placements:
            project.notes.append(
                f"{project.placements} source object(s) but {placed} on the "
                "timeline. A cut is in the file and not in the tracks."
            )

    return project


def media_references(path: str | Path) -> list[tuple[MediaReference, PureWindowsPath | None]]:
    """Every clip a project points at, paired with where it was.

    The short answer to "is this recoverable work or a list of filenames",
    which is the question JAN-106 was asked to settle.
    """
    project = read(path)
    return [(m, resolve(m, project.document_root)) for m in project.media]
