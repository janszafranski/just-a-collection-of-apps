"""Where Jan's own Serif documents live, and how to ask for one.

Jan asked for his projects on local storage, under his development folder, in
relevant subfolders (JAN-100, 7 Nov 2026). Before that they were two flat
piles -- 34 files in ``serifxml/`` and 23 in ``legacy-ole2/`` -- split by
*format era*, which is a fact about Serif's software rather than about any
project of his. ``horrorSIG71.ppp`` sat between a juice label and a window
menu.

They are now laid out the way he thinks about them:

    ~/serif-archive/documents/<application>/<project>/<his file>

    documents/webwriter/idea-technology/IT-Ltd2013.wpp
    documents/pagepublisher/horror-sig/horrorSIG71.ppp
    documents/drawcreator/gblx-2001/child labour poster.Dpp
    documents/movieplus/darwin/darwinwithnarration.mvp

The first component is **our** application, except where there is no
application of ours -- his 30 MoviePlus projects are under ``movieplus``,
Serif's own product name, because naming them after something we have not
written would be the claim that we can open them. ``appnames.directory()``
is where that rule lives and is the only place that decides it.

**The format era deliberately did not survive into the path.** It is not
discarded -- ``serif.identify`` reads it out of the file's first eight bytes,
which is where it was all along -- but a directory called ``legacy-ole2`` is a
claim about a file that can be wrong, and was: the two ``.Dpp`` drawings found
on 7 Nov 2026 landed in it by extension before anything had opened them. Asked
of the bytes, the same question cannot go stale.

This module exists so that nothing else has to know the layout. Six test
modules each had ``Path("/home/jan/serif-archive/serifxml")`` written into
them, which is why this reorganisation was a 40-line change to the tests
rather than a one-line change here. Now it is the one-line change.

Nothing here writes to the archive. It is Jan's only copy of 20 years of work
and everything in this project treats it as read-only input.
"""

from __future__ import annotations

import os
from pathlib import Path

from serif import appnames

#: The default location. Overridable with ``SERIF_ARCHIVE`` so a test or a
#: second machine can point somewhere else; not read from a config file,
#: because Jan's session sets ``XDG_CONFIG_HOME`` somewhere an installer would
#: not guess (JAN-78).
DEFAULT_ROOT = Path("/home/jan/serif-archive")

#: Everything under ``documents/`` that is one of Jan's Serif documents. The
#: archive also holds ``tools/``, ``fonts/``, ``svg/`` and reports, which are
#: ours rather than his and stay at the top level.
DOCUMENT_SUFFIXES = (
    ".ppp", ".ppx", ".ppb",     # PagePlus
    ".wpp", ".wpx",             # WebPlus
    ".spp", ".spz",             # PhotoPlus
    ".dpp", ".dpx", ".dpa",     # DrawPlus
    # MoviePlus, added with the 30 projects themselves (JAN-106). Note what is
    # *not* here: ``.mpl``, which was never a Serif extension. It is the string
    # four sweeps searched for, and finding none of it is the entire reason the
    # archive spent three days recording that Jan had no video projects.
    ".mvp",
)


class NotFound(LookupError):
    """No document of that name in the archive."""


class Ambiguous(LookupError):
    """More than one document of that name, in different projects."""


def root() -> Path:
    override = os.environ.get("SERIF_ARCHIVE")
    return Path(override).expanduser() if override else DEFAULT_ROOT


def documents_root() -> Path:
    return root() / "documents"


def available() -> bool:
    """Whether Jan's archive is on this machine at all.

    The corpus tests skip on this rather than fail: the code has to be
    testable on a machine that does not hold his documents.
    """
    return documents_root().is_dir()


def project_root(app: appnames.AppName | str, project: str) -> Path:
    """``documents/webwriter/panto``, from the application or its command."""
    command = app.command if isinstance(app, appnames.AppName) else app
    return documents_root() / command / project


def document(app: appnames.AppName | str, project: str, name: str) -> Path:
    """One document's path, built rather than looked up.

    For a module-level constant, where ``find`` would have to touch the disk
    at import time and raise on a machine that does not hold the archive.
    """
    return project_root(app, project) / name


def documents(
    app: appnames.AppName | str | None = None,
    *,
    suffix: str | None = None,
    project: str | None = None,
    era: str | None = None,
) -> list[Path]:
    """Jan's documents, sorted by path, filtered by whatever is given.

    ``app`` is our application or its command (``"webwriter"``), not Serif's
    product -- the layout is by which of our applications opens the file.

    ``era`` is ``"serifxml"`` or ``"ole2"``, and is answered by opening each
    file rather than by looking at where it sits. That costs a ZIP directory
    read per document and is worth it: the era decides whether a reader can
    open the file at all, and it is the one thing a path must not be trusted
    for -- the archive's old ``legacy-ole2/`` directory had a SerifXML
    document in it for three days.
    """
    if app is None:
        base = documents_root()
    else:
        command = app.command if isinstance(app, appnames.AppName) else app
        base = documents_root() / command
    if project is not None:
        base = base / project
    if not base.is_dir():
        return []
    suffixes = (suffix.lower(),) if suffix else DOCUMENT_SUFFIXES
    found = sorted(
        path
        for path in base.rglob("*")
        if path.is_file() and path.suffix.lower() in suffixes
    )
    if era is None:
        return found
    from serif.identify import identify

    return [path for path in found if identify(path).era == era]


def projects(app: appnames.AppName | str) -> list[str]:
    command = app.command if isinstance(app, appnames.AppName) else app
    base = documents_root() / command
    if not base.is_dir():
        return []
    return sorted(child.name for child in base.iterdir() if child.is_dir())


def find(name: str) -> Path:
    """One document by filename, e.g. ``find("valposter.ppp")``.

    Raises rather than picking one when the name is not unique. Jan has two
    files called ``My Designs.wpp`` -- one pre-X3, one not -- and silently
    returning whichever sorted first would make a test pass against the wrong
    document.
    """
    matches = [path for path in documents() if path.name == name]
    if not matches:
        raise NotFound(f"no {name} under {documents_root()}")
    if len(matches) > 1:
        shown = ", ".join(str(p.relative_to(documents_root())) for p in matches)
        raise Ambiguous(f"{name} is in more than one project: {shown}")
    return matches[0]
