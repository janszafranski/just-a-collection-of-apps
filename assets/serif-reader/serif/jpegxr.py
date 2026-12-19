"""JPEG XR, which is Microsoft's, and which Serif wrote into Jan's files anyway.

Serif adopted JPEG XR -- ``.wdp``, ``.hdp``, ``.jxr`` -- around the X6/X8 era
and almost nobody else did. No browser has ever decoded one, Pillow does not
register the extensions, ``vips`` calls it "not a known file format" and
``ffmpeg`` reports invalid data (measured 9 Nov 2026, JAN-92, JAN-98, JAN-115).
For three years of this project that was the end of the sentence, and four
source files said so as a flat fact.

**What changed is the machine, not the format.** ImageMagick already carries a
JPEG XR delegate; it simply shells out to ``JxrDecApp``, and ``JxrDecApp``
ships in ``jxrlib``, which is in Arch's official repositories as
``extra/jxrlib``. So the whole gap is one package:

    sudo pacman -S jxrlib

which needs Jan's password and is therefore his to run, not ours (JAN-100,
JAN-115). This module is the join: ask :func:`available` whether the decoder
is on the machine *now*, and the answer changes the day the package lands with
no code change anywhere else.

Three rules, all of them about not damaging a 2014 file off a backup drive
with a 2013 codec:

* **Never in place, and never over Jan's originals.** The bytes come in as
  bytes -- read out of the ZIP container, not off the disk -- and the PNG goes
  into a cache directory. Nothing here opens one of Jan's files for writing.
* **Build time, not page view.** The PNG is cached beside the built site and
  the cache is keyed on the mtime of the container it came out of, which is
  the same staleness rule ``bin/webwriter``, ``bin/drawcreator`` and
  ``bin/photoeditor`` already use for the builds themselves.
* **A failure is a return value, not an exception.** A picture this codec
  cannot read must come back as ``None`` so the caller draws its labelled box.
  Four times this project has shipped something that reported success and
  showed Jan nothing; a decoder that raises in the middle of an export would
  be the fifth.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

__all__ = [
    "CACHE_DIR_NAME",
    "INSTALL_COMMAND",
    "SUFFIXES",
    "available",
    "cache_name",
    "cache_path",
    "decode",
    "decode_png",
    "is_jpegxr",
    "unavailable_reason",
]

#: The three extensions Serif wrote JPEG XR under. ``.wdp`` is what is
#: actually in Jan's documents -- all 242 of the members counted across his
#: archive on 3 Dec 2026 are ``.wdp`` -- but the asset packs on his install
#: media use ``.jxr`` as well, and ``.hdp`` was the format's first name.
SUFFIXES = (".wdp", ".hdp", ".jxr")

#: Where the decoded PNGs go, relative to the directory being built. Hidden,
#: because it is a cache and not part of the site: a built directory is
#: something Jan can copy to a USB stick and open, and a second copy of every
#: picture at the top of it is noise.
CACHE_DIR_NAME = ".jpegxr-cache"

#: The one step that is not ours. Quoted verbatim wherever a caller has to
#: tell Jan why a picture is a box, so the sentence he reads is a command he
#: can paste rather than a description of a problem.
INSTALL_COMMAND = "sudo pacman -S jxrlib"

#: PNG's own first eight bytes. Checked on the decoder's output rather than
#: trusted, because ``magick`` can exit 0 having written a file it then
#: truncated, and a zero-byte PNG in the cache would be a silent white box
#: that *also* survives every later build.
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

#: Seconds before a conversion is abandoned. ``jxrlib`` is a 2013 codec being
#: handed files it has never seen; one that loops is a build that never
#: finishes, and a build that never finishes is indistinguishable from a
#: crash on the start screen.
_TIMEOUT = 60


def is_jpegxr(name: str) -> bool:
    """Is this container member or filename a JPEG XR picture, by extension?

    By extension and not by magic bytes, because the callers are deciding what
    to *do* with a member of a ZIP index -- in ``--check``'s case without
    reading its bytes at all, which is what lets ``--check`` promise it decodes
    nothing.
    """
    return Path(name.replace("\\", "/")).suffix.lower() in SUFFIXES


def unavailable_reason() -> str:
    """Empty if a JPEG XR can be decoded here, or the sentence saying why not.

    A sentence rather than a raise, for the reason ``serif.newsite.available``
    gives one: this text is drawn on a panel and written into an export
    report, and a picture that is missing without saying why is the failure
    this project keeps auditing itself for.
    """
    if shutil.which("JxrDecApp") is None:
        return (
            "JPEG XR needs jxrlib, which is not installed: ImageMagick's own "
            "JPEG XR delegate shells out to JxrDecApp and there is no "
            f"JxrDecApp on this machine. {INSTALL_COMMAND}"
        )
    if shutil.which("magick") is None:
        return (
            "JPEG XR is decoded through ImageMagick, and magick is not on this "
            "machine. sudo pacman -S imagemagick"
        )
    return ""


def available() -> bool:
    """Can a JPEG XR be decoded on this machine right now?

    Asked every time rather than cached in a module global: the point of the
    whole arrangement is that installing the package is enough, and a value
    frozen at import would mean a running ``webwriter`` still drawing boxes
    after ``pacman`` had finished.
    """
    return not unavailable_reason()


def cache_path(out_dir: Path) -> Path:
    """The cache belonging to one built directory. See :data:`CACHE_DIR_NAME`."""
    return Path(out_dir) / CACHE_DIR_NAME


def cache_name(member: str) -> str:
    """``images/00000005.wdp`` -> ``00000005.png``.

    The basename, which is the same flattening ``serif.htmlexport`` already
    applies when it writes a container member into ``images/`` -- so the
    cached file and the file served to the browser carry one name between
    them rather than two.
    """
    return Path(member.replace("\\", "/")).stem + ".png"


def decode_png(member: str, payload: bytes) -> bytes | None:
    """One JPEG XR as PNG bytes, or ``None`` if it could not be read.

    The same conversion :func:`decode` performs, without the cache: nothing is
    written anywhere that outlives the call. That is what a *document reader*
    needs -- ``serif.photoplus`` opening an X3-or-later ``.spp`` has 442 of
    these to decode across Jan's asset packs and no built directory to cache
    them beside, and asking it to invent one would put a ``.jpegxr-cache``
    next to files it has no business writing near.

    *member* is only used to pick the extension ImageMagick dispatches its
    JPEG XR delegate on; no file of that name is opened.
    """
    with tempfile.TemporaryDirectory(prefix="serif-jpegxr-") as work:
        return _convert(Path(work), member, payload)


def _convert(work: Path, member: str, payload: bytes) -> bytes | None:
    """The conversion itself: bytes in, PNG bytes out, inside *work*.

    ``None`` covers every way this can fail -- no ``jxrlib``, a codec that
    exits non-zero, a conversion that hangs, an output that is not a PNG --
    because to a caller they are one case: draw the labelled box.
    """
    if not available():
        return None
    suffix = Path(member.replace("\\", "/")).suffix.lower() or ".jxr"
    # The bytes are written to a temporary with their own extension, because
    # ImageMagick picks the JPEG XR delegate by extension and will not guess
    # it from the content. The temporary is in its own directory and is gone
    # before this returns: nothing is written beside Jan's document.
    source = work / f"picture{suffix}"
    source.write_bytes(payload)
    staged = work / "out.png"
    try:
        done = subprocess.run(
            ["magick", str(source), str(staged)],
            capture_output=True,
            timeout=_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0 or not staged.is_file():
        return None
    out = staged.read_bytes()
    if out[:8] != _PNG_MAGIC:
        return None
    return out


def decode(
    member: str,
    payload: bytes,
    *,
    cache_dir: Path,
    source_mtime: float,
) -> Path | None:
    """One JPEG XR as a PNG in the cache, or ``None`` if it could not be read.

    *member* names the picture (a container member path, used for the cache
    file's name), *payload* is its bytes as they came out of the container,
    and *source_mtime* is the mtime of the **container**: a cached PNG at
    least as new as the document it came out of is reused, and one older than
    it is decoded again. That is ``bin/webwriter``'s own staleness rule, moved
    down one level.

    ``None`` covers every way this can fail -- see :func:`_convert`, which is
    the conversion both this and :func:`decode_png` run.
    """
    target = Path(cache_dir) / cache_name(member)
    if target.is_file() and target.stat().st_size and target.stat().st_mtime >= source_mtime:
        return target

    with tempfile.TemporaryDirectory(prefix="serif-jpegxr-") as work:
        out = _convert(Path(work), member, payload)
        if out is None:
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        # Put in place with a rename, so that a build interrupted half way
        # through a conversion cannot leave a truncated PNG in the cache for
        # every later build to reuse. The intermediate is inside the cache
        # directory so the rename is on one filesystem and so atomic.
        partial = target.with_name(target.name + ".part")
        partial.write_bytes(out)
        os.replace(partial, target)
    return target
