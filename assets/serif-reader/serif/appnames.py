"""The four applications' own names, in one place.

Jan renamed the applications on 7 November 2026 (JAN-100). They are no longer
called after Serif's products:

    PagePlus   ->  just a PAGEpublisher   (pagepublisher)
    WebPlus    ->  just a WEBwriter       (webwriter)
    PhotoPlus  ->  just a PHOTOeditor     (photoeditor)
    DrawPlus   ->  just a DRAWcreator     (drawcreator)

**One rule decides which name a given sentence or string should use, and it is
worth stating because a blanket rename would have been wrong:**

* Our *application* is ``just a WEBwriter``. Anything Jan sees as the program
  speaking -- the command he types, the menu entry, an error message, a window
  title, the directory his built sites live in -- uses the new name.
* Serif's *product* and its *file format* keep Serif's name, because that is
  what they are called and renaming them would make the project lie about what
  it reads. ``panto.wpp`` is a WebPlus X8 document whoever opens it; the MIME
  type stays ``application/x-serif-webplus``; ``serif/webplus.py`` is the
  reader for Serif's WebPlus format and keeps that name; and a sentence like
  "WebPlus stored its own thumbnail inside the file" is about Serif's program,
  not ours.

That is nominative use -- naming the format you read -- and it is the same
reason ``serif/ole2.py`` says Microsoft.

The old commands still work. ``webplus panto.wpp`` is installed beside
``webwriter panto.wpp`` as an alias, because two years of Jan's own notes, and
every comment on JAN-81 through JAN-105, say ``webplus``. An alias costs one
symlink; a name he types that no longer exists costs him a search.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AppName:
    """What one of the four applications is called, in each of its roles."""

    #: Serif's product, whose documents this application opens. Not a name for
    #: our program -- see the module docstring.
    serif: str
    #: Our application, as Jan sees it. Menu entry, banners, messages.
    name: str
    #: The command he types, and the directory under ``~/.local/opt``.
    command: str
    #: The command this application used to be called, kept as an alias.
    legacy_command: str
    #: The freedesktop ``GenericName`` -- what kind of program it is.
    generic: str
    #: The one-line ``Comment`` for the menu entry.
    comment: str
    #: The open-source engine the recreation sits on.
    engine: str

    @property
    def icon(self) -> str:
        """The icon name, which must match the installed ``.svg``'s stem."""
        return self.command


PAGEPUBLISHER = AppName(
    serif="PagePlus",
    name="just a PAGEpublisher",
    command="pagepublisher",
    legacy_command="pageplus",
    generic="Desktop Publishing",
    comment="Open and edit Serif PagePlus publications",
    engine="Scribus",
)

WEBWRITER = AppName(
    serif="WebPlus",
    name="just a WEBwriter",
    command="webwriter",
    legacy_command="webplus",
    generic="Website Design",
    comment="Open a Serif WebPlus website, browse it, and lay its pages out",
    engine="the browser, and its own canvas",
)

PHOTOEDITOR = AppName(
    serif="PhotoPlus",
    name="just a PHOTOeditor",
    command="photoeditor",
    legacy_command="photoplus",
    generic="Image Editing",
    comment="Open a Serif PhotoPlus image and edit it in Krita",
    engine="Krita",
)

DRAWCREATOR = AppName(
    serif="DrawPlus",
    name="just a DRAWcreator",
    command="drawcreator",
    legacy_command="drawplus",
    generic="Vector Drawing",
    comment="Draw, and open Serif DrawPlus drawings",
    engine="Inkscape",
)

#: In the order the applications were built, which is the order of how many of
#: Jan's documents each one had to open.
APPS: tuple[AppName, ...] = (PAGEPUBLISHER, WEBWRITER, PHOTOEDITOR, DRAWCREATOR)

BY_SERIF = {app.serif: app for app in APPS}
BY_COMMAND = {app.command: app for app in APPS}
BY_LEGACY_COMMAND = {app.legacy_command: app for app in APPS}


def for_serif_app(serif_app: str | None) -> AppName | None:
    """Which of our applications opens documents written by ``serif_app``.

    Takes Serif's product name -- the one ``serif.identify`` reports out of a
    document's own contents -- and returns ours, or ``None`` for a product we
    have not recreated (MoviePlus, CraftArtist).
    """
    if not serif_app:
        return None
    return BY_SERIF.get(serif_app)


def directory(serif_app: str | None) -> str | None:
    """The archive directory documents written by ``serif_app`` belong in.

    ``directory("WebPlus")`` is ``"webwriter"`` -- our application's command,
    because the layout is by which of our applications opens the file.
    ``directory("MoviePlus")`` is ``"movieplus"``, and that is this module's
    rule rather than an exception to it: there is no application of ours to
    name, so Serif's product keeps Serif's name. Jan's 30 MoviePlus projects
    had to land somewhere when they arrived (JAN-106), and
    ``documents/movieplus/`` says what they are without claiming we have
    written anything that opens them.

    It follows that the day there *is* something of ours -- if
    ``docs/engine-decision.md``'s "not planned -- Kdenlive already does this"
    is ever revisited now that the projects exist -- adding the ``AppName``
    above is what renames the directory, and this function is the only place
    that then has to agree.

    ``None`` only for no product at all, which is the one case where nothing
    can be said.
    """
    if not serif_app:
        return None
    app = for_serif_app(serif_app)
    return app.command if app else serif_app.lower()


def display(serif_app: str | None) -> str:
    """Our application's name for a Serif product, or the product's own name.

    Used where a message has to name the program that will open a file:
    ``display("WebPlus")`` is ``"just a WEBwriter"``, while
    ``display("MoviePlus")`` is ``"MoviePlus"``, there being nothing of ours to
    name.
    """
    app = for_serif_app(serif_app)
    return app.name if app else (serif_app or "")
