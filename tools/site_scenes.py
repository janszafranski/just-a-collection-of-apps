#!/usr/bin/env python3
"""The scenes behind the site's app screenshots -- one recipe per published PNG.

`tools/shoot-site.py` starts an app and grabs its window; what it grabs is
whatever this module has put in it first. The two are split because they fail
for different reasons and get fixed by different people: the driver breaks when
the capture environment moves (a scheme file, a Qt platform), a scene breaks
when the app it poses moves a method out from under it.

**Why there are scenes at all.** None of the published caps is a window that has
just opened. `shot-paint.png` has a drawing on the canvas and a named layer
stack beside it; `shot-draw-illustration.png` is, in build-site.py's own words,
"a finished illustration -- QuickShapes, a gradient-filled star and circle, a
Bezier spiral, text running along a curve and flowing frame text". Those were
composed by hand in November and committed as binaries, with nothing recorded
about how. Shooting an empty window instead would be a different picture of a
different thing, so each cap gets a recipe here, and a cap with no recipe is
reported by `shoot-site.py --check` rather than quietly shot empty.

A scene is called as `scene(mod, win, app)` inside the capture subprocess, after
the palette is resolved and the window is shown, and before the grab:

    mod   the app module, already imported (`apps/paint/paint.py` etc.)
    win   its main window, constructed, resized and shown
    app   the QApplication

It poses the window and returns. It must not call `grab()`, `exec()` or exit --
the driver owns all three. Qt classes are imported from PySide6 directly rather
than reached for through `mod`, because which names an app happens to have
pulled into its own namespace is its business and changes without notice.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen


class NoScene(NotImplementedError):
    """Raised by a cap that is still waiting for its recipe.

    Deliberately not a silent skip: a missing scene means that cap cannot be
    regenerated yet, and `shoot-site.py --check` is how that is meant to be
    found out -- before a publish run, not after it.
    """


# --------------------------------------------------------------- PAINTcanvas

def paint_canvas(mod, win, app):
    """PAINTcanvas with a drawing on it and a real layer stack -- `shot-paint.png`.

    The three shapes are the ones in the committed November cap (a blue ellipse,
    an amber rounded rectangle, a red zig-zag), so this reads as the same
    picture taken again on the current chrome rather than as a new one. They are
    painted straight onto the Background image: going through the brush tools
    would be a test of the tools, and what is wanted here is a canvas that is
    not empty.

    The Samples dock -- the stickers browser that opens down the left -- is
    hidden, because the published shot shows the tool palette against the canvas
    and that dock covers a third of the window.
    """
    if hasattr(win, "d_samples"):
        win.d_samples.hide()

    cv = win.canvas
    cv.new_image(1000, 700, Qt.white)

    q = QPainter(cv.layers[0].img)
    q.setRenderHint(QPainter.Antialiasing, True)
    q.setPen(Qt.NoPen)
    q.setBrush(QBrush(QColor("#4a90d9")))
    q.drawEllipse(QRectF(90, 120, 300, 200))
    q.setBrush(QBrush(QColor("#e8a33d")))
    q.drawRoundedRect(QRectF(330, 230, 330, 210), 10, 10)
    q.setBrush(Qt.NoBrush)
    q.setPen(QPen(QColor("#d6455b"), 18, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    path = QPainterPath(QPointF(60, 400))
    for pt in ((230, 270), (330, 450), (470, 300), (640, 470)):
        path.lineTo(QPointF(*pt))
    q.drawPath(path)
    q.end()

    # A one-layer stack says nothing about a layers panel. These are empty on
    # purpose -- the panel is the subject, not whatever would be painted on them.
    for name in ("Sketch", "Flat colour", "Shading", "Highlights"):
        empty = QImage(cv.layers[0].img.size(), QImage.Format_ARGB32)
        empty.fill(Qt.transparent)
        cv.layers.append(mod.Layer(empty, name))
    cv.active = len(cv.layers) - 1
    win.refresh_layers()

    if hasattr(win, "d_layers"):
        win.d_layers.raise_()      # it opens tabbed behind Colour
    # At 1:1 a 1000x700 document is wider than the viewport and the page runs off
    # all four edges, which loses the one thing the published cap shows about the
    # desk: that the page sits *on* something. Zoomed out it floats, as it does
    # in the November shot.
    cv.set_zoom(0.6)
    cv.update()
    app.processEvents()


# ------------------------------------------------- still to be worked out
#
# Each of these needs the same treatment as paint_canvas: find the app's own
# document API, build the scene its caption already promises, pose the panels.
# They are named rather than omitted so that --check can list them.

def _todo(what):
    def scene(mod, win, app):
        raise NoScene(what)
    return scene


page_layout = _todo(
    "PAGEdesigner: a laid-out page with rulers, guides and the Pages/Layers/"
    "Transform panels. See also the two-implementations note in shoot-site.py -- "
    "which PAGEdesigner this is meant to be is not yet settled.")
page_start = _todo(
    "PAGEdesigner: the Startup Assistant on its paper-size list.")
draw_illustration = _todo(
    "GRAPHICartist: the finished illustration -- QuickShapes, a gradient-filled "
    "star and circle, a Bezier spiral, text on a curve, flowing frame text.")
draw_canvas = _todo(
    "GRAPHICartist: a fresh canvas -- rulers, tool palette, Colour/Brushes/Layers.")
draw_stencils = _todo(
    "GRAPHICartist: the Stencils panel open on a set of frame shapes, with the "
    "Transparency and Arrange studio tabs.")
movie_timeline = _todo(
    "MOVIEeditor: a real recording on the multi-track timeline, Media bin left, "
    "preview above. Needs a clip to edit -- see what tools/fixtures has.")
hub = _todo(
    "CREATORsuite: apps down one side, files down the other, Recent populated.")
webcreator_window = _todo(
    "WEBcreator: menu bar, toolbar, tool palette, canvas and the Site tree. "
    "Note build-site.py copies this one from apps/webcreator/assets/screenshot.png "
    "rather than shooting it, so that copy is what would have to be replaced.")
webcreator_chooser = _todo(
    "WEBcreator: the Startup Assistant. build-site.py already shoots this one "
    "itself, in grab_chooser() -- this entry exists so --check can say so.")
