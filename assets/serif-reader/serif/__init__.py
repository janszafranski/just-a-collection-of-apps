"""Serif for Linux -- offline recreations of PagePlus and WebPlus.

Nothing in this package touches the network, and nothing in it reads, patches
or circumvents a Serif binary.

The layers, bottom up:

``identify``   which app and which format era a file is, from its container
``serifxml``   the SerifXML container and Serif's scalar encodings
``pageplus``   a PagePlus/WebPlus publication as pages, objects and text
``webobjects`` the WebPlus-only classes: navbars, rollovers, forms, hotspots
``webplus``    the *site*: page names, file names, the tree, backgrounds
``htmlexport`` a WebPlus publication written back out as a website
``svgexport``  one SVG per page
``report``     how much of an archive the reader actually places
``survey``     the archive inventory, and the ``serif-inspect`` CLI
``theme``      the one palette: which view, which colours, and the contrast
               floors they have to clear, for everything the four draw
"""

from .identify import ERA_OLE2, ERA_SERIFXML, ERA_UNKNOWN, Identification, identify

__all__ = ["identify", "Identification", "ERA_SERIFXML", "ERA_OLE2", "ERA_UNKNOWN"]

__version__ = "0.5.0"
