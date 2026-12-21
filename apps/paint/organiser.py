#!/usr/bin/env python3
"""PAINTcanvas's organiser mode — the name the rest of the app imports.

The organiser is two modules beside this one and one sentence of part 5 of
``docs/ORGANISER-DESIGN.md``:

* :mod:`organiser_store` — the catalogue, the scanner, what the user puts on a
  photo, the EXIF and IPTC reader and writer, Import and Include, the archive,
  the edit history, Share without its dialog, and the thumbnail cache on disk.
* :mod:`organiser_view` — the Library's arithmetic, the map's arithmetic, and
  the Qt widgets that paint them.

It was one file until it was 11,164 lines, which is where part 5 said to split
it: *"If organiser.py passes roughly 3,000 lines it splits again on the same
rule."* This file is what keeps that from being a rewrite — ``paint.py`` and
``test_parity.py`` still say ``import organiser`` and still reach every name
through it, exactly as they did before, so the split is a move and not a
rename of three hundred call sites.

**The names are re-exported by copying, not by listing.** Every module-level
name of both halves is bound here, private ones included, because a
hand-maintained ``__all__`` would be a third place to remember a name and this
repository has already shown what happens to those — ``tools/check-all.py``
globs its guards rather than listing them for exactly this reason. A name added
to either half is reachable through ``organiser`` the moment it is written.

**And writing one here writes it through**, which is the part that is not
decoration. A re-exported name has more than one binding: ``email_photos`` is
defined in :mod:`organiser_store`, imported by name into :mod:`organiser_view`
so ``ShareDialog.share`` can call it, and copied here. When there was one module
there was one binding, and ``mock.patch.object(organiser, 'email_photos')`` in
``test_parity.py`` therefore patched what the dialog actually called. Copies
alone would quietly break that — the test would patch this module's copy, the
dialog would call the original, and the case would fail having proved nothing
about the code. So :class:`_Organiser` below sets the name on *every* half that
holds it, and ``mock.patch`` means what it has always meant. Three cases rest on
this (``_free_name``, ``email_photos``, ``shutil``); the mechanism is here
rather than in them because the next one should not have to know either.

**Importing this still needs no PySide6**, which is the promise the whole split
was arranged around: neither half imports Qt at module scope, the widgets are
built on first use, and
``test_the_catalogue_is_the_design_notes_schema_and_needs_no_qt`` drives
``import organiser`` in a subprocess with ``sys.modules['PySide6'] = None`` to
prove it.
"""

import os
import sys
import types

# Loaded both as a script and -- by the guards in tools/ -- through importlib
# from its path, in which case this directory is not on sys.path and `import
# organiser_store` fails. paint.py does the same two lines before it imports
# this module; doing them here as well is what makes the halves reachable when
# something imports `organiser` by its path instead of by its name.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import organiser_store as _store                             # noqa: E402
import organiser_view as _view                                # noqa: E402

_HALVES = (_store, _view)

for _half in _HALVES:
    globals().update({_k: _v for _k, _v in vars(_half).items()
                      if not _k.startswith('__')})
del _half


class _Organiser(types.ModuleType):
    """This module, with its two halves kept in step. See the note above.

    Only the writing side is unusual. Reads are ordinary ``__dict__`` lookups
    against the copies made above, except for the widgets, which have always
    resolved lazily so that importing the organiser needs no Qt.
    """

    def __getattr__(self, name):                             # PEP 562
        if name in _view._WIDGET_NAMES:
            return getattr(_view, name)
        raise AttributeError('module %r has no attribute %r'
                             % (__name__, name))

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        for half in _HALVES:
            if name in vars(half):
                setattr(half, name, value)

    def __delattr__(self, name):
        super().__delattr__(name)
        for half in _HALVES:
            if name in vars(half):
                delattr(half, name)


sys.modules[__name__].__class__ = _Organiser
