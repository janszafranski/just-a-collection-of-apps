"""The files Serif installed with itself, which Jan's documents only name.

A Serif publication stores a picture one of two ways. One of Jan's own is
*embedded*: the bytes are a part of the ZIP and the document is self-contained.
One of Serif's -- a theme background, a social-media icon, a placeholder -- is
*linked*: the document records ``Embedded="0"`` and an absolute Windows path
into the install directory, and nothing else. The pixels were never in the file
and no amount of reading it harder will produce them.

``ITLtd2015.wpp`` is the case that made this matter. Its home page is six
background bands, all six linked, so the page read as white where Serif's own
thumbnail shows it striped (JAN-88). Every export said so in an HTML comment,
which was honest and still not the page.

Jan's own WebPlus X8 install media turned up on his Seagate drive (JAN-107),
and the loose ``Images/`` tree on it *is* the directory those paths point at.
This module is the join: given the path a document names, it finds the file in
a local copy of that tree, or says it cannot.

The layout under the root is one directory per installed product, named
``<product>-<version>`` in lower case, holding that product's own tree
verbatim:

    theme-assets/webplus-x8/Images/MR10005.smf
    theme-assets/webplus-x8/Images/Alleberry_facebook.png

so ``C:\\Program Files\\Serif\\WebPlus\\X8\\Images\\MR10005.smf`` resolves by
rule rather than by a hand-written table. Nothing is installed and nothing is
executed: these are files copied out of an archive with ``7z``.

**Only what Jan's documents ask for is kept.** The media's full ``Images``
trees are 437 MB of Serif's stock photography across the two X8 packages, and
that is Serif's property and not Jan's work. Scanning every document in the
archive for install-tree paths gives 14 files; those 14 are what is here. See
``theme-assets/README.md`` in the archive for the reasoning and for the full
index of what was *not* kept, so a later question about the media can be
answered without the drive.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from . import archive

__all__ = ["available", "find", "key_for", "relative_path", "root"]

#: ``...\Serif\WebPlus\X8\Images\MR10005.smf`` -> product, version, remainder.
#:
#: Anchored on ``Program Files``, and that anchor is the whole point of the
#: pattern rather than decoration. Matching on the ``Serif`` component alone
#: also matches ``C:\Users\Jan\Documents\Serif\WebPlus\Art\Beka.jpg`` -- which
#: is Jan's own painting, in his own documents folder, and reading it as
#: install media would send the export looking for his art in a copy of
#: Serif's. ``(x86)`` is admitted because his machine is 64-bit and WebPlus is
#: a 32-bit application.
_INSTALL_PATH = re.compile(
    r"(?:^|/)Program Files(?: \(x86\))?/Serif/"
    r"(?P<product>[^/]+)/(?P<version>[^/]+)/(?P<rest>.+)$",
    re.IGNORECASE,
)


def root() -> Path:
    """Where the local copy of the install trees lives.

    Beside Jan's documents by default, because it came off his own media and
    belongs with the rest of the archive. ``SERIF_THEME_ASSETS`` overrides it,
    for a test or a machine that holds one and not the other.
    """
    override = os.environ.get("SERIF_THEME_ASSETS")
    if override:
        return Path(override).expanduser()
    return archive.root() / "theme-assets"


def available() -> bool:
    return root().is_dir()


def relative_path(filename: str | None) -> str | None:
    """The path a document names, as a path under :func:`root`.

    ``None`` when the name is not an install-tree path at all -- which is the
    common case, because most linked pictures point into Jan's own
    ``Documents`` folder and are his files, not Serif's.
    """
    if not filename:
        return None
    match = _INSTALL_PATH.search(filename.replace("\\", "/"))
    if match is None:
        return None
    product = match.group("product").lower()
    version = match.group("version").lower()
    rest = match.group("rest").strip("/")
    if not rest:
        return None
    return f"{product}-{version}/{rest}"


def find(filename: str | None) -> Path | None:
    """The local file a document's install-tree path refers to, if it is here.

    ``None`` covers three different situations on purpose -- not an install
    path, no local copy of the trees at all, and a path into a product whose
    media has not been mined -- because the caller does the same thing in all
    three: say the picture is named but absent.
    """
    relative = relative_path(filename)
    if relative is None:
        return None
    candidate = root() / relative
    try:
        if candidate.is_file():
            return candidate
    except OSError:
        return None
    return None


def key_for(filename: str | None) -> str | None:
    """A stable lookup key for one install-tree picture.

    The export keys its pictures by container member name, and these have no
    container member -- that is the whole point of them. So they get a key in
    a namespace of their own, which cannot collide with a ZIP entry because no
    Serif part name starts with ``theme-assets/``.
    """
    relative = relative_path(filename)
    return f"theme-assets/{relative}" if relative else None
