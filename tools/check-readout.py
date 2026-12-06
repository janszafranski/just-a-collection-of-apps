#!/usr/bin/env python3
"""Does every canvas still say how big the box being dragged is, and where the
box being moved is going?

JAN-355. Jan, on JAN-252:

    "Something I noticed on the serif apps that is missing on the new apps is
    when the sizing box is being placed, on serif there are vertical and
    horizontal co-ordinates along both the right and bottom sides, in a small
    font. Can you ad this feature"

JAN-409 is the other half of that, and Jan asked for it by name on JAN-391:

    "Yes -- show X / Y on the edges while moving as well."

Serif's guide calls the readout's moment "positioning and scaling" (p. 18, quoted
in full below), so the original said both things on the same two edges. A gesture
that only *moves* an object changes no length, so JAN-355 drew nothing during one
and the edges went blank exactly while you were placing something. They now carry
the object's position instead: **X along the bottom, Y down the right**, matching
the axis each edge already reports when the box is being sized, so the two modes
do not swap the axes on the user.

    tools/check-readout.py            # non-zero if an app lost the kit or stopped calling it
    tools/check-readout.py --live     # also render a box offscreen and read the labels back
    tools/check-readout.py --gesture  # drive a real drag in each app: press, move, move, release
    tools/check-readout.py --origin   # pin which point X / Y report, in each app's own units
    tools/check-readout.py --write    # stamp the sizing readout kit into the apps

Four jobs. The first three are the three `check-flat.py` has, and for the same
reasons; the fourth is here because of what review said about the other three.

**One copy of the drawing.** The readout is a shared canvas behaviour, so it
travels as a stamped kit -- one canonical block here, written into each app by
`--write` -- rather than as three hand-copied versions that drift apart the
first time one of them gets a fix.

**A kit nobody calls is not a feature.** The failure this is really watching for
is not a changed block, it is an app that carries the block and never paints it:
that is invisible in a diff and invisible in a screenshot of a window sitting
still. So each app is also required to *call* `draw_sizing_readout` from its
canvas paint path, and the call sites are counted below.

**And the drawing has to draw.** `--live` paints a box offscreen and reads the
pixels back on both edges, because "the label is there" is the one claim that a
static check cannot make and that a person would otherwise only find out about
by dragging something.

**And a drag is not a box.** `--live` builds its own box and hands it straight
to the kit, so it proves the kit draws and proves nothing at all about the three
canvases that are supposed to call it. Review (JAN-355) named that gap and named
the shape of the fix:

    A readout that appears during a drag needs a test that drives press -> move
    -> move -> release and asserts the text is present *and gone afterwards*

That is `--gesture`. It starts each real application, selects a tool, posts real
`QMouseEvent`s through the real handlers, and photographs the canvas three
times: idle, mid-drag, and after the button comes up. Four things have to hold
in those three frames, and each of them is a bug that every other check in this
file would pass:

  * nothing is painted when nothing is being dragged;
  * mid-drag the canvas hands the kit a box, and that box agrees with the drag
    that was actually performed -- which is the coordinate-space error that the
    first PAINTcanvas screenshot turned up, and that no static check can see;
  * the pixels past the right edge and below the bottom edge change when the
    drag starts;
  * and they go back to exactly what they were when the button comes up.

The gesture chosen in each app is its marquee rather than its shape tool, so
that releasing commits as little as possible and "back to what it was" is a
fair question to ask of the pixels.

It runs on Jan's live session when one is reachable, and says so when it is not.
Review was pointed about that too: this suite has shipped a tear-off that passed
for months under `QT_QPA_PLATFORM=offscreen`, so "the test is green" is worth
only as much as the platform it was green on.

## Why the readout says what it says

The behavioural specification for the Serif side of this suite is Serif's own
published documentation -- `docs/CLEAN-ROOM.md` in the GRAPHICartist repository
is explicit that it is, and the DrawPlus X8 user guide is checked in beside it.
On rulers, p. 18:

    Ruler units used by DrawPlus determine the units displayed on the rulers
    and the reported units shown when positioning and scaling objects (either
    around the object or on the Hintline).

That is the whole feature in Serif's words, and it settles the three things that
were open: the readout is in **ruler units** and not pixels; it appears while
**positioning and scaling**, which is during the gesture and not after it; and
"around the object" is what it is -- the on-canvas alternative to walking your
eye down to the status bar. Which edge carries which, and that the font is
small, is Jan's own first-hand reading of the real application, quoted above.

DrawPlus was not installed on the machine this was written on, so it was not
watched running. It did not need to be: the guide is the specification by rule,
and the only part the guide does not state is the part Jan had already stated.

## Which point X / Y report

"Position" is ambiguous -- a box has four corners and a centre -- so the choice
is written down here, asserted by `--origin`, and the same in all three apps:

    X / Y are the **top-left corner of the box being moved**, in the same
    coordinate space and the same unit the app's rulers and status bar already
    use, with the origin where those put it.

Per app that is: GRAPHICartist, canvas coordinates off the page's top-left,
through `UNIT_PER_PX`; PAGEdesigner, *scene* coordinates, which is exactly where
`Ruler.paintEvent` zeroes (`view.mapFromScene(QPointF(0, 0))`) and exactly the
rect it shades for the selection extent, through `px_to_unit`; PAINTcanvas, image
pixels off the picture's top-left, which is the only coordinate it has.

Top-left rather than the centre because that is the number the rest of each
application already quotes -- the object's `x`/`y`, the Properties panel's X/Y,
the ruler's selection shading -- so the readout agrees with the panel beside it.
Negative values are therefore possible and are shown: an object dragged off the
top-left of the page is at a negative coordinate, and saying so is the point.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: The apps with a sizing box on a canvas. DIGITALartist was named on JAN-355
#: and is deliberately not here: its Canvas paints brush strokes and pans, and
#: has no selection, no rubber band and no handles -- there is no box for a
#: readout to sit on, and giving it one would be a new selection tool rather
#: than this feature. That was flagged rather than decided quietly, and the
#: answer came back on JAN-355 on 5 Dec 2026: leave it out, and raise giving
#: DIGITALartist a selection tool separately if it is ever wanted. So this list
#: is three apps on purpose, not three apps because the fourth was forgotten.
#: MOVIEeditor, WEBcreator and CREATORsuite have no canvas.
APPS = [
    "draw",
    "pagecreator",
    "paint",
]

#: How many places in each app hand a live box to each half of the kit. One
#: each: every app funnels its gestures through a single `_readout_box()` that
#: answers "what is being sized right now" and a single `_readout_move_box()`
#: that answers "what is being moved right now", so there is one call per half
#: and one place to add the next gesture to. Exact numbers rather than ">= 1" so
#: that a second, divergent call site has to be declared here instead of
#: appearing quietly.
CALLS = {
    "draw": 1,
    "pagecreator": 1,
    "paint": 1,
}

#: The same, for `draw_position_readout` (JAN-409).
MOVE_CALLS = {
    "draw": 1,
    "pagecreator": 1,
    "paint": 1,
}

BEGIN = "# --- sizing readout kit -- generated by tools/check-readout.py --write --------"
END = "# --- end sizing readout kit ---------------------------------------------------"

# =============================================================================
# The kit. Change it here and run --write; there is nowhere else to change it.
#
# It takes its own imports under private names, the way the flat chrome kit and
# the desktop theme kit do, so that it is the same text in every app regardless
# of what each one happens to import at the top.
# =============================================================================
KIT = '''\
# The sizing readout (JAN-355, JAN-409) -- what a box being dragged says about
# itself: how big it is while it is being sized, where it is while it is only
# being moved.
#
# Serif, DrawPlus X8 user guide p. 18: "Ruler units used by DrawPlus determine
# the units displayed on the rulers and the reported units shown when
# positioning and scaling objects (either around the object or on the
# Hintline)." So the unit is the ruler's, the moment is the gesture, and "around
# the object" is the placement. Jan supplied the half the guide leaves out: the
# vertical length down the right edge, the horizontal along the bottom, small.
#
# "Positioning *and* scaling" is two readouts on one widget, not two widgets.
# `draw_sizing_readout` is the scaling half and `draw_position_readout` the
# positioning half (JAN-409); they share every pixel of the drawing below, and a
# gesture is one or the other, never both -- a move changes no length and a
# resize is not where the object is going.
#
# Two things about how it is drawn.
#
# It is drawn in *device* space, with the painter's transform reset. A canvas
# painter is usually scaled by the zoom, and a label that scaled with it would
# be a smear at 25% and would cover the drawing at 800%. The caller therefore
# passes the box already in widget pixels.
#
# And the caller passes the two lengths already converted. Each app has its own
# unit table and its own idea of what the page is -- GRAPHICartist has px/mm/cm
# off a 96 dpi page, PAINTcanvas is raster pixels and nothing else -- so the
# conversion belongs to the app and the wording belongs here, which is what
# keeps three apps saying "48.0 mm" the same way.
from PySide6.QtCore import QRectF as _RdRectF, Qt as _RdQt
from PySide6.QtGui import (QColor as _RdColor, QFont as _RdFont,
                           QFontMetricsF as _RdMetrics, QPainter as _RdPainter,
                           QPalette as _RdPalette)

#: Points below the app's own font. "Small font" is Jan's word for it, and a
#: fixed 7pt would stop being small on the day the desktop font changes.
READOUT_PT_DROP = 2.0
#: Below this it stops being legible rather than small.
READOUT_PT_MIN = 7.0
#: Breathing room inside the chip, and between the chip and the box edge.
READOUT_PAD = 3.0
READOUT_GAP = 2.0
#: A box smaller than this in both directions is a click, not a drag, and a
#: click should not flash "0 x 0" at you.
READOUT_MIN_PX = 3.0


def readout_length(value, unit):
    """One length, worded the way the status bar words it: whole pixels, and one
    decimal for a real-world unit, where tenths are the smallest step anyone
    drags to on purpose."""
    return f"{value:.0f} {unit}" if unit == "px" else f"{value:.1f} {unit}"


def readout_font(widget):
    """The app's own font, two points down and never under seven."""
    f = _RdFont(widget.font())
    pt = f.pointSizeF()
    if pt <= 0:                      # a pixel-sized font has no point size
        pt = READOUT_PT_MIN + READOUT_PT_DROP
    f.setPointSizeF(max(READOUT_PT_MIN, pt - READOUT_PT_DROP))
    f.setBold(False)
    f.setItalic(False)
    return f


def _readout_chip(fm, text, cx, cy, bounds):
    """Where one label goes: centred on (cx, cy), then nudged back inside
    `bounds` if that put it off the edge of the widget -- a readout you have to
    scroll the window to see is worse than no readout."""
    w = fm.horizontalAdvance(text) + READOUT_PAD * 2
    h = fm.height() + READOUT_PAD
    r = _RdRectF(cx - w / 2, cy - h / 2, w, h)
    if r.right() > bounds.right():
        r.moveRight(bounds.right())
    if r.left() < bounds.left():
        r.moveLeft(bounds.left())
    if r.bottom() > bounds.bottom():
        r.moveBottom(bounds.bottom())
    if r.top() < bounds.top():
        r.moveTop(bounds.top())
    return r


def draw_sizing_readout(p, widget, box, across, down, unit):
    """Put the two lengths of a live sizing box on its right and bottom edges.

    `box` is the box in *widget* pixels; `across` and `down` are its width and
    height already in ruler units. Call it from the canvas paintEvent while a
    gesture is in flight and not otherwise -- the readout going away when the
    drag ends is part of what Jan described.
    """
    _readout_edges(p, widget, box, readout_length(across, unit),
                   readout_length(down, unit))


def draw_position_readout(p, widget, box, x, y, unit):
    """Put the position of a live *moving* box on its right and bottom edges:
    X along the bottom, Y down the right (JAN-409).

    Same two edges, same font, same chip, same lifecycle as the sizing readout --
    each edge keeps the axis it already reports when the box is being sized, so
    switching gesture does not switch the axes under the user.

    `box` is the box in *widget* pixels; `x` and `y` are its **top-left corner**
    in ruler units, already converted, with the origin the app's own rulers use.
    Which corner is a decision and not an accident: see "Which point X / Y
    report" in tools/check-readout.py, and `--origin`, which asserts it.
    """
    _readout_edges(p, widget, box, readout_length(x, unit),
                   readout_length(y, unit))


def _readout_edges(p, widget, box, along, beside):
    """The drawing both readouts are: `along` on the bottom edge of `box`,
    `beside` down its right edge, in device space and in the small font."""
    r = _RdRectF(box).normalized()
    if r.width() < READOUT_MIN_PX and r.height() < READOUT_MIN_PX:
        return
    pal = widget.palette()
    ink = pal.color(_RdPalette.HighlightedText)
    chip = _RdColor(pal.color(_RdPalette.Highlight))
    chip.setAlpha(230)
    font = readout_font(widget)
    fm = _RdMetrics(font)
    # What counts as "on screen". A canvas is usually one widget the size of the
    # whole document sitting inside a scroll area, so its own rect is mostly the
    # part you cannot see: clamping a label to that puts it behind the scroll
    # area the moment you drag a box near the right-hand edge of the view. The
    # parent's rect, brought into this widget's coordinates, is the part of the
    # canvas actually on screen.
    bounds = _RdRectF(widget.rect())
    parent = widget.parentWidget()
    if parent is not None:
        seen = _RdRectF(parent.rect()).translated(-widget.x(), -widget.y())
        if seen.intersects(bounds):
            bounds = bounds.intersected(seen)
    p.save()
    p.resetTransform()
    p.setRenderHint(_RdPainter.Antialiasing, True)
    p.setFont(font)
    p.setClipping(False)
    # The horizontal reading along the bottom edge, the vertical down the right:
    # each label sits outside the edge whose axis it is reporting.
    places = (
        (along, _readout_chip(fm, along, r.center().x(),
                              r.bottom() + READOUT_GAP + (fm.height() + READOUT_PAD) / 2,
                              bounds)),
        (beside, _readout_chip(fm, beside,
                               r.right() + READOUT_GAP
                               + (fm.horizontalAdvance(beside) + READOUT_PAD * 2) / 2,
                               r.center().y(), bounds)),
    )
    for text, chip_rect in places:
        p.setPen(_RdQt.NoPen)
        p.setBrush(chip)
        p.drawRoundedRect(chip_rect, 2, 2)
        p.setPen(ink)
        p.drawText(chip_rect, _RdQt.AlignCenter, text)
    p.restore()
'''


def stamped(app: str) -> str | None:
    """The app's copy of the kit, or None if it has not been stamped in."""
    text = (ROOT / "apps" / app / f"{app}.py").read_text(encoding="utf-8")
    if BEGIN not in text or END not in text:
        return None
    return text.split(BEGIN, 1)[1].split(END, 1)[0].strip("\n") + "\n"


def call_sites(app: str, fn: str = "draw_sizing_readout") -> list[int]:
    """Lines that hand a live box to `fn`, outside the kit's own text."""
    text = (ROOT / "apps" / app / f"{app}.py").read_text(encoding="utf-8")
    body = text.split(END, 1)[1] if END in text else text
    offset = text[: text.index(body)].count("\n") if END in text else 0
    return [offset + i for i, ln in enumerate(body.splitlines(), 1)
            if re.search(r"\b%s\s*\(" % fn, ln)]


def live() -> list[str]:
    """Paint a box offscreen and read both labels back out of the pixels, for
    each half of the kit."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QImage, QPainter
        from PySide6.QtWidgets import QApplication, QWidget
    except ImportError as exc:                       # pragma: no cover
        return [f"live: PySide6 is not importable here ({exc})"]

    ns: dict = {}
    exec(KIT, ns)                                    # the kit, exactly as stamped
    app = QApplication.instance() or QApplication([])
    w = QWidget()
    w.resize(400, 300)
    faults = []
    box = QRectF(40, 40, 160, 120)

    # Both halves draw on the same two edges, so both are asked the same two
    # questions. `draw_position_readout` is JAN-409's half and would otherwise be
    # reachable only through a held drag in a real window.
    for half, args in (("draw_sizing_readout", (160.0, 120.0)),
                       ("draw_position_readout", (40.0, 40.0))):
        img = QImage(400, 300, QImage.Format_RGB32)
        img.fill(QColor("#ffffff"))
        p = QPainter(img)
        p.scale(4.0, 4.0)                            # a zoomed canvas, as in the apps
        ns[half](p, w, QRectF(box), args[0], args[1], "px")
        p.end()
        right = [(x, y) for x in range(int(box.right()) + 1, 340)
                 for y in range(int(box.center().y()) - 10, int(box.center().y()) + 10)
                 if QColor(img.pixel(x, y)) != QColor("#ffffff")]
        below = [(x, y) for y in range(int(box.bottom()) + 1, 280)
                 for x in range(int(box.center().x()) - 40, int(box.center().x()) + 40)
                 if QColor(img.pixel(x, y)) != QColor("#ffffff")]
        if not right:
            faults.append(f"live: {half} painted nothing past the right edge of the box")
        if not below:
            faults.append(f"live: {half} painted nothing below the bottom edge of the box")

    # A click must not leave a label behind.
    img2 = QImage(400, 300, QImage.Format_RGB32)
    img2.fill(QColor("#ffffff"))
    p2 = QPainter(img2)
    ns["draw_sizing_readout"](p2, w, QRectF(40, 40, 1, 1), 1.0, 1.0, "px")
    p2.end()
    if any(QColor(img2.pixel(x, y)) != QColor("#ffffff")
           for x in range(0, 400, 3) for y in range(0, 300, 3)):
        faults.append("live: a click-sized box still drew a readout")

    # The wording, which is the part three apps have to agree on.
    if ns["readout_length"](160.0, "px") != "160 px":
        faults.append("live: a pixel length is not whole")
    if ns["readout_length"](42.34, "mm") != "42.3 mm":
        faults.append("live: a real-world length is not to one decimal")
    if ns["readout_length"](-18.0, "px") != "-18 px":
        faults.append("live: a negative coordinate is not reported as one -- an object "
                      "dragged off the top-left of the page is at a negative X / Y and "
                      "saying so is the point")

    # Which edge carries which axis. Both halves put the *horizontal* reading
    # along the bottom and the *vertical* down the right; a move that swapped
    # them would still paint two labels in two bands and pass every check above,
    # so the two values are made tellable apart and the chips are read back.
    #
    # `_readout_chip` is replaced in the kit's own namespace, which is where
    # `_readout_edges` looks it up, so this watches the real placement.
    for half, (across_or_x, down_or_y) in (("draw_sizing_readout", (12.0, 345.0)),
                                           ("draw_position_readout", (12.0, 345.0))):
        chips: list = []
        real_chip = ns["_readout_chip"]

        def spy(fm, text, cx, cy, bounds, _real=real_chip, _seen=chips):
            _seen.append((text, cx, cy))
            return _real(fm, text, cx, cy, bounds)

        ns["_readout_chip"] = spy
        try:
            img3 = QImage(400, 300, QImage.Format_RGB32)
            p3 = QPainter(img3)
            ns[half](p3, w, QRectF(box), across_or_x, down_or_y, "px")
            p3.end()
        finally:
            ns["_readout_chip"] = real_chip
        bottom = [t for t, cx, cy in chips if cy > box.bottom()]
        beside = [t for t, cx, cy in chips if cx > box.right()]
        if bottom != ["12 px"]:
            faults.append(f"live: {half} put {bottom} along the bottom edge, "
                          f"expected ['12 px'] -- the bottom edge is the horizontal one")
        if beside != ["345 px"]:
            faults.append(f"live: {half} put {beside} down the right edge, "
                          f"expected ['345 px'] -- the right edge is the vertical one")
    return faults


# =============================================================================
# --gesture: the drag, in the real application, through the real handlers.
# =============================================================================

#: One drag per app. `tool` is deliberately each app's *marquee* and not its
#: shape tool: a marquee is the one sizing gesture that commits almost nothing
#: when the button comes up, which is what makes "the pixels went back to what
#: they were" a fair question of the pixels.
GESTURES = {
    "draw": dict(cls="Main", canvas="canvas", viewport=False, tool="select",
                 gesture="rubber-band select"),
    "paint": dict(cls="Main", canvas="canvas", viewport=False, tool="mrect",
                  gesture="rectangular marquee"),
    "pagecreator": dict(cls="MainWindow", canvas="view", viewport=True,
                        tool="pointer", gesture="marquee select"),
}

GESTURE_PROBE = r'''
"""Run one app, perform one drag, and report what the canvas did about it.

Prints a single JSON object on stdout; everything it knows is in `faults`.

Two things about how it is driven, both of them learned the hard way.

**It runs inside a real event loop.** PAGEdesigner puts a modal message box up
a moment after its window maps, and a modal dialog spins its own nested event
loop -- so a probe written as a `processEvents()` loop never reaches its own
next line and hangs until something kills it. The dialog sweep is therefore a
`QTimer`, which fires inside the nested loop and lets it return.

**The drag is a fixed shape, not a fraction of the window.** Hyprland tiles the
window into whatever slot the workspace has going and ignores `resize()`, so a
drag written as a fraction of the canvas is a different drag on every run: one
early run on the session dragged out 41x400 because the slot was a narrow
column. The box is a fixed size instead, clamped to what room there is, and if
there is not room this says so rather than quietly measuring something else.
"""
import importlib.util, json, sys
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QDialog

path, g = json.loads(sys.argv[1])
app = QApplication(["jan355-gesture"])

spec = importlib.util.spec_from_file_location("appmod", path)
mod = importlib.util.module_from_spec(spec)
sys.modules["appmod"] = mod
spec.loader.exec_module(mod)
if hasattr(mod, "theme_follow_desktop"):
    mod.theme_follow_desktop(app)       # the real palette: the chip is a Highlight colour

# Stand in front of the kit so that every frame records what the canvas asked
# for, and then let the real kit paint it. Both halves matter: the box is how
# this knows where to look in the pixels, and the pixels are how it knows the
# box was not merely computed and then dropped.
seen = []
real = mod.draw_sizing_readout
def spy(p, widget, box, across, down, unit):
    seen.append(dict(box=[box.x(), box.y(), box.width(), box.height()],
                     across=across, down=down, unit=unit))
    return real(p, widget, box, across, down, unit)
mod.draw_sizing_readout = spy


def sweep():
    """Close whatever the app opened over its own window. PAGEdesigner comes up
    on one; this is the dialog a person dismisses before they draw anything."""
    for w in QApplication.topLevelWidgets():
        if isinstance(w, QDialog) and w.isVisible():
            w.close()


#: Room the two labels need past the box before they get clamped back over it.
#: Clamping is correct behaviour at the edge of the view, but it would move the
#: labels out of the bands this looks in, so the drag is kept clear of it.
ROOM_RIGHT, ROOM_BELOW = 130, 70
#: The box to drag out, when there is room for it.
WANT_W, WANT_H = 220.0, 150.0
MARGIN = 24.0


def perform():
    faults = []
    win = getattr(mod, g["cls"])()
    # Laid out and painted, on the real platform plugin, but never handed to the
    # compositor. Hyprland tiles a new window into whatever slot the workspace
    # has left and ignores `resize()`: on a busy workspace that is a column
    # ~100px wide, which has no room beside the box for the label to sit in, so
    # the labels clamp back over the box -- correct behaviour, and a test that
    # cannot tell it apart from the feature being broken. 0.56 will not take a
    # float rule from `hyprctl keyword` either, and resizing Jan's layout out
    # from under him to get a test to pass is not a trade worth making.
    #
    # So the geometry is ours and everything else is still his: the wayland
    # plugin, his fonts, his palette, his display scale. What this gives up is
    # the compositor itself -- which is exactly what `shoot-readout.py` does
    # not give up, and that is the half of JAN-355 that has Jan's eyes on it.
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    win.resize(1100, 760)
    win.show()
    sweep()

    win.set_tool(g["tool"])
    holder = getattr(win, g["canvas"])
    if hasattr(holder, "set_zoom"):
        holder.set_zoom(1.0)            # a readout is still right at 37%, but unreadable
    target = holder.viewport() if g["viewport"] else holder
    vis = target.parentWidget() or target
    QApplication.processEvents()

    room_w = vis.width() - MARGIN - ROOM_RIGHT
    room_h = vis.height() - MARGIN - ROOM_BELOW
    if room_w < 60 or room_h < 50:
        return (["the canvas came up %dx%d, which has no room to drag a box and read "
                 "the labels beside it" % (vis.width(), vis.height())], None, None, "")
    a = QPointF(MARGIN, MARGIN)
    b = QPointF(MARGIN + min(WANT_W, room_w), MARGIN + min(WANT_H, room_h))
    drag = QRectF(a, b).normalized()
    origin = target.mapToGlobal(QPoint(0, 0))

    def send(kind, pos, buttons):
        QApplication.sendEvent(target, QMouseEvent(
            kind, pos, QPointF(origin.x() + pos.x(), origin.y() + pos.y()),
            Qt.LeftButton, buttons, Qt.NoModifier))

    # What gets photographed: the drag, plus room past its right and bottom
    # edges for the two labels to sit in.
    roi = QRect(0, 0, int(drag.right()) + ROOM_RIGHT,
                int(drag.bottom()) + ROOM_BELOW).intersected(target.rect())

    def frame():
        """One repaint of the canvas, and what the kit was handed during it.
        `grab` renders through the widget's real paint path, so the boxes
        collected here are this frame's and not some earlier frame's."""
        QApplication.processEvents()
        del seen[:]
        shot = target.grab(roi)
        return shot.toImage(), shot.devicePixelRatio(), list(seen)

    def differing(p, q, band):
        """How many pixels of `band` differ between two frames. The band starts
        5px clear of the box edge so that an outline left behind by the release
        cannot be mistaken for a label.

        `band` is in the widget's own coordinates and the image is in device
        pixels, and on a scaled display those are not the same thing. Jan's is
        scaled: looking in the unscaled place reported a blank band beside a
        label that was plainly there, which is a test that fails on the one
        machine the feature has to work on."""
        s = QRect(QPoint(int(band.left() * dpr), int(band.top() * dpr)),
                  QPoint(int(band.right() * dpr), int(band.bottom() * dpr)))
        r = s.translated(-roi.topLeft() * dpr).intersected(
            QRect(0, 0, p.width(), p.height()))
        if r.isEmpty():
            return None
        return sum(1 for x in range(r.left(), r.right() + 1)
                     for y in range(r.top(), r.bottom() + 1)
                   if p.pixel(x, y) != q.pixel(x, y))

    idle, dpr, idle_calls = frame()
    if idle_calls:
        faults.append("the readout was painted with nothing being dragged "
                      "(%d call(s) on an idle canvas)" % len(idle_calls))

    send(QEvent.MouseButtonPress, a, Qt.LeftButton)
    # Several steps rather than one jump: some canvases only begin the drag on
    # the second move, and a real hand never teleports either.
    for i in range(1, 6):
        t = i / 5.0
        send(QEvent.MouseMove, QPointF(a.x() + (b.x() - a.x()) * t,
                                       a.y() + (b.y() - a.y()) * t), Qt.LeftButton)
    held, _, held_calls = frame()

    send(QEvent.MouseButtonRelease, b, Qt.NoButton)
    after, _, after_calls = frame()

    box = reads = None
    if len(held_calls) != 1:
        faults.append("mid-drag the canvas handed the kit %d box(es), expected 1"
                      % len(held_calls))
    else:
        c = held_calls[0]
        box = QRectF(*c["box"])
        # Worded by the app's own copy of the kit, so a green line quotes the
        # two labels as the canvas actually drew them.
        reads = "%s along the bottom, %s down the right" % (
            mod.readout_length(c["across"], c["unit"]),
            mod.readout_length(c["down"], c["unit"]))
        if box.width() < 3 and box.height() < 3:
            faults.append("mid-drag the box handed to the kit is click-sized (%s)"
                          % (c["box"],))
        # The box is specified to be in widget pixels, and the drag was
        # performed in the same coordinates, so the two have to agree. When they
        # do not, the labels are drawn somewhere other than on the box -- the
        # error the first PAINTcanvas screenshot turned up, and one that a
        # screenshot of the wrong corner of the window would happily miss.
        slip = max(abs(box.left() - drag.left()), abs(box.top() - drag.top()),
                   abs(box.right() - drag.right()), abs(box.bottom() - drag.bottom()))
        if slip > 6.0:
            faults.append("the box handed to the kit is %.0fpx off the drag that was "
                          "performed -- kit box %s, drag %s; the kit takes widget pixels"
                          % (slip, [round(v) for v in c["box"]],
                             [round(drag.x()), round(drag.y()),
                              round(drag.width()), round(drag.height())]))
        if c["across"] <= 0 or c["down"] <= 0:
            faults.append("mid-drag the lengths reported are not positive (%s x %s %s)"
                          % (c["across"], c["down"], c["unit"]))

    if after_calls:
        faults.append("the readout was still painted after the button came up "
                      "(%d call(s)) -- it is supposed to go when the drag does"
                      % len(after_calls))

    if box is not None:
        bands = {
            "past the right edge":
                QRect(int(box.right()) + 5, int(box.center().y()) - 9, 110, 18),
            "below the bottom edge":
                QRect(int(box.center().x()) - 55, int(box.bottom()) + 5, 110, 30),
        }
        for where, band in bands.items():
            appeared = differing(held, idle, band)
            if appeared is None:
                faults.append("%s fell outside the photograph" % where)
                continue
            if appeared < 20:
                faults.append("nothing appeared %s when the drag started "
                              "(%d pixels changed)" % (where, appeared))
            left_over = differing(after, idle, band)
            if left_over and left_over > 20:
                faults.append("something is still drawn %s after the button came up "
                              "(%d pixels differ from the idle canvas)"
                              % (where, left_over))

    # Said on every run, pass or fail: a drag of 220x150 on a 473-wide canvas at
    # 1.5x is a different test from the same call on a 1920-wide one at 1x, and
    # the next person to read a green line deserves to know which they got.
    seat = "%dx%d canvas at %gx" % (vis.width(), vis.height(), dpr)
    return faults, box, reads, seat


def run():
    try:
        faults, box, reads, seat = perform()
    except BaseException as exc:                     # a fault, not a traceback
        faults, box, reads, seat = (
            ["the drag could not be performed: %r" % (exc,)], None, None, "")
    print(json.dumps(dict(
        faults=faults, reads=reads, seat=seat,
        box=[round(v, 1) for v in (box.x(), box.y(), box.width(), box.height())]
            if box is not None else None)), flush=True)
    app.quit()


keep = QTimer()
keep.setInterval(200)
keep.timeout.connect(sweep)
keep.start()
QTimer.singleShot(1500, run)
sys.exit(app.exec())
'''


# =============================================================================
# --gesture / --origin: the *move*, in the real application (JAN-409).
# =============================================================================

#: The move each app is asked to perform, in that app's own words.
MOVES = {
    "draw": "a rectangle dragged by its middle with the Pointer",
    "pagecreator": "a frame dragged by its middle with the Pointer",
    "paint": "the crop frame dragged by its inside",
}

MOVE_PROBE = r'''
"""Run one app, move something that is already on its canvas, and report both
what the canvas drew about it and *which point* it called the position.

Prints a single JSON object on stdout. `faults` is the lifecycle and the pixels,
the same three frames the sizing probe reads. `origin` is the separate question
the sizing probe never has to ask: a box has four corners and a centre, and
"position" on its own does not say which of them X and Y report. Here the five
candidates are computed from the application's own model, independently of the
kit, and the one the kit was handed has to be the top-left and no other.

The two hard-won rules from the sizing probe next door apply unchanged: this runs
inside a real event loop, because PAGEdesigner puts a modal dialog over its own
window and a `processEvents()` loop never returns from one; and the geometry is
ours (`WA_DontShowOnScreen` plus an explicit resize) because Hyprland tiles a
real window into whatever slot the workspace has going, which makes a drag
written as a fraction of the canvas a different drag on every run.
"""
import importlib.util, json, sys
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QDialog

path, name = json.loads(sys.argv[1])
app = QApplication(["jan409-move"])

spec = importlib.util.spec_from_file_location("appmod", path)
mod = importlib.util.module_from_spec(spec)
sys.modules["appmod"] = mod
spec.loader.exec_module(mod)
if hasattr(mod, "theme_follow_desktop"):
    mod.theme_follow_desktop(app)

# Both halves of the kit are watched. The position half is what this is about;
# the sizing half is watched so that a canvas which reports a *length* during a
# move -- the thing JAN-355 deliberately did not do -- is a fault and not a pass.
moves, sizes = [], []
_real_pos, _real_size = mod.draw_position_readout, mod.draw_sizing_readout


def pos_spy(p, widget, box, x, y, unit):
    moves.append(dict(box=[box.x(), box.y(), box.width(), box.height()],
                      x=x, y=y, unit=unit))
    return _real_pos(p, widget, box, x, y, unit)


def size_spy(p, widget, box, across, down, unit):
    sizes.append(dict(across=across, down=down, unit=unit))
    return _real_size(p, widget, box, across, down, unit)


mod.draw_position_readout = pos_spy
mod.draw_sizing_readout = size_spy


def sweep():
    for w in QApplication.topLevelWidgets():
        if isinstance(w, QDialog) and w.isVisible():
            w.close()


class Paints(QObject):
    """How many times the canvas has repainted itself.

    This is here because of the one lifecycle fault the three-frame comparison
    below physically cannot see: `QWidget.grab()` repaints the widget on the way
    to photographing it, so "nothing is drawn after the button came up" is still
    true of a canvas that merely *forgot to ask* for a repaint when the gesture
    ended. On a real screen that canvas keeps both labels until something else
    happens to repaint it -- a mouse move, a scroll, another window going past.
    Counting paint events across the release is the only way to tell the two
    apart, and the fault was real: GRAPHICartist's move release cleared its drag
    state and asked for nothing (JAN-409)."""

    def __init__(self):
        super().__init__()
        self.n = 0

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Paint:
            self.n += 1
        return False


WINDOW = {"draw": ("Main", "canvas", False),
          "paint": ("Main", "canvas", False),
          "pagecreator": ("MainWindow", "view", True)}

#: How far the object is moved, in widget pixels. Both components non-zero and
#: different from each other, so a readout that reported dx for both, or swapped
#: the axes, cannot come out looking right.
MOVE_DX, MOVE_DY = 90.0, 55.0


def corners(br, conv):
    """The five points "position" could honestly mean, in ruler units."""
    return dict(
        topleft=(conv(br.left()), conv(br.top())),
        topright=(conv(br.right()), conv(br.top())),
        bottomleft=(conv(br.left()), conv(br.bottom())),
        bottomright=(conv(br.right()), conv(br.bottom())),
        centre=(conv(br.center().x()), conv(br.center().y())))


def perform():
    faults, origin = [], []
    cls, holder_name, viewport = WINDOW[name]
    win = getattr(mod, cls)()
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    win.resize(1100, 760)
    win.show()
    sweep()
    holder = getattr(win, holder_name)
    if hasattr(holder, "set_zoom"):
        holder.set_zoom(1.0)     # so a widget pixel is a model unit while setting up
    target = holder.viewport() if viewport else holder
    vis = target.parentWidget() or target
    QApplication.processEvents()

    gorigin = target.mapToGlobal(QPoint(0, 0))

    def send(kind, pos, buttons):
        QApplication.sendEvent(target, QMouseEvent(
            kind, pos, QPointF(gorigin.x() + pos.x(), gorigin.y() + pos.y()),
            Qt.LeftButton, buttons, Qt.NoModifier))

    def drag(a, b, steps=5):
        send(QEvent.MouseButtonPress, a, Qt.LeftButton)
        for i in range(1, steps + 1):
            t = i / float(steps)
            send(QEvent.MouseMove,
                 QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t),
                 Qt.LeftButton)
        send(QEvent.MouseButtonRelease, b, Qt.NoButton)
        QApplication.processEvents()

    # ---- put something on the canvas and work out where to grab it ----------
    if name == "draw":
        # Drawing a rectangle leaves it selected, which is the state a move
        # starts from. Then the Pointer, and the grab is its middle.
        win.set_tool("rect")
        drag(QPointF(60, 60), QPointF(260, 200))
        win.set_tool("select")
        canvas = win.canvas

        def model():
            sel = canvas._selection()
            if not sel:
                return None, None
            br = mod.obj_bounds(sel[0])
            for o in sel[1:]:
                br = br.united(mod.obj_bounds(o))
            k = mod.UNIT_PER_PX.get(canvas.unit, 1.0)
            return corners(br, lambda v: v * k), canvas.unit

        grab = QPointF(160, 130)
    elif name == "paint":
        # The crop frame is PAINTcanvas's one positioning gesture: dragged out
        # with the tool, then dragged about by its inside.
        win.set_tool("crop")
        drag(QPointF(40, 40), QPointF(240, 180))
        canvas = win.canvas

        def model():
            if canvas.crop is None:
                return None, None
            return corners(QRectF(canvas.crop["rect"]), lambda v: v), "px"

        grab = QPointF(140, 110)
    else:
        # PAGEdesigner's canvas is a QGraphicsView, so every point goes through
        # mapFromScene: the page is centred in the viewport and scrolled, and a
        # scene coordinate is not a viewport one.
        view = win.view
        win.set_tool("rect")
        a = view.mapFromScene(QPointF(40, 40))
        b = view.mapFromScene(QPointF(240, 180))
        if not target.rect().contains(a) or not target.rect().contains(b):
            return (["the page did not come up inside the viewport, so there was "
                     "nowhere to drag a frame out (%s..%s in a %dx%d viewport)"
                     % ((a.x(), a.y()), (b.x(), b.y()),
                        target.width(), target.height())], [], "")
        drag(QPointF(a), QPointF(b))      # create_object selects it and returns the Pointer

        def model():
            sel = win.sel_items()
            if not sel:
                return None, None
            br = sel[0].sceneBoundingRect()
            for it in sel[1:]:
                br = br.united(it.sceneBoundingRect())
            unit = win.site.get("units", "px")
            return corners(br, lambda v: mod.px_to_unit(v, unit)), unit

        c = view.mapFromScene(QPointF(140, 110))
        grab = QPointF(c)

    QApplication.processEvents()
    before, _ = model()
    if before is None:
        return (["nothing ended up on the canvas to move"], [], "")

    # ---- three frames: idle, mid-move, and after the button comes up --------
    # The whole canvas, unlike the sizing probe's cropped window. A move takes
    # the box somewhere the box was not, and the two labels follow it there, so
    # a region sized from where the gesture *started* is the wrong region --
    # which showed up as "past the right edge fell outside the photograph" and
    # not as the fault it would have been hiding.
    roi = QRect(target.rect())

    def frame():
        QApplication.processEvents()
        del moves[:]
        del sizes[:]
        shot = target.grab(roi)
        return shot.toImage(), shot.devicePixelRatio(), list(moves), list(sizes)

    def differing(p, q, band):
        s = QRect(QPoint(int(band.left() * dpr), int(band.top() * dpr)),
                  QPoint(int(band.right() * dpr), int(band.bottom() * dpr)))
        r = s.translated(-roi.topLeft() * dpr).intersected(
            QRect(0, 0, p.width(), p.height()))
        if r.isEmpty():
            return None
        return sum(1 for x in range(r.left(), r.right() + 1)
                     for y in range(r.top(), r.bottom() + 1)
                   if p.pixel(x, y) != q.pixel(x, y))

    idle, dpr, idle_moves, _ = frame()
    if idle_moves:
        faults.append("a position was painted with nothing being moved "
                      "(%d call(s) on an idle canvas)" % len(idle_moves))

    send(QEvent.MouseButtonPress, grab, Qt.LeftButton)
    for i in range(1, 6):
        t = i / 5.0
        send(QEvent.MouseMove, QPointF(grab.x() + MOVE_DX * t,
                                       grab.y() + MOVE_DY * t), Qt.LeftButton)
    held, _, held_moves, held_sizes = frame()

    paints = Paints()
    target.installEventFilter(paints)
    send(QEvent.MouseButtonRelease,
         QPointF(grab.x() + MOVE_DX, grab.y() + MOVE_DY), Qt.NoButton)
    QApplication.processEvents()
    target.removeEventFilter(paints)
    if paints.n == 0:
        faults.append("the canvas asked for no repaint when the button came up, so on a "
                      "real screen both labels stay where they are until something else "
                      "repaints it")
    after, _, after_moves, _ = frame()

    box = reads = None
    if len(held_moves) != 1:
        faults.append("mid-move the canvas handed the kit %d position(s), expected 1"
                      % len(held_moves))
        # Said on this channel too, or `--origin` reports a pass it never made:
        # an unasked question is not an answered one.
        origin.append("no position was painted during the move, so which point X / Y "
                      "report could not be checked -- see --gesture")
    else:
        c = held_moves[0]
        box = QRectF(*c["box"])
        reads = "%s along the bottom, %s down the right" % (
            mod.readout_length(c["x"], c["unit"]), mod.readout_length(c["y"], c["unit"]))
        # Which point. The five candidates come from the model *now*, mid-move,
        # which is also how this knows the readout tracks the drag rather than
        # reporting where the object started.
        want, unit = model()
        if want is None:
            faults.append("mid-move the selection went away")
            origin.append("the selection went away, so which point X / Y report "
                          "could not be checked")
        else:
            got = (c["x"], c["y"])
            near = [k for k, v in want.items()
                    if abs(v[0] - got[0]) < 0.6 and abs(v[1] - got[1]) < 0.6]
            if "topleft" not in near:
                origin.append("X / Y report %s %s, which is none of this box's "
                              "corners -- the top-left is %s %s. X / Y are the "
                              "top-left of the box being moved, in the unit the "
                              "rulers use" % (
                                  mod.readout_length(got[0], unit),
                                  mod.readout_length(got[1], unit),
                                  mod.readout_length(want["topleft"][0], unit),
                                  mod.readout_length(want["topleft"][1], unit)))
            elif near != ["topleft"]:
                # A square box moved to a symmetric place could satisfy two
                # readings at once; say so rather than passing by luck.
                origin.append("this move cannot tell the top-left apart from %s, so "
                              "it does not pin the origin -- move the object "
                              "somewhere less symmetric" % near)
        if before == want:
            faults.append("mid-move the object has not actually moved, so the readout "
                          "proves nothing about tracking the drag")
    if held_sizes:
        faults.append("mid-move the canvas also reported a *length* (%d call(s)) -- a "
                      "move changes no length, and the two readouts share the two edges"
                      % len(held_sizes))
    if after_moves:
        faults.append("the position was still painted after the button came up "
                      "(%d call(s)) -- it is supposed to go when the move does"
                      % len(after_moves))

    if box is not None:
        bands = {
            "past the right edge":
                QRect(int(box.right()) + 5, int(box.center().y()) - 9, 110, 18),
            "below the bottom edge":
                QRect(int(box.center().x()) - 55, int(box.bottom()) + 5, 110, 30),
        }
        for where, band in bands.items():
            appeared = differing(held, idle, band)
            if appeared is None:
                faults.append("%s fell outside the photograph" % where)
                continue
            if appeared < 20:
                faults.append("nothing appeared %s when the move started "
                              "(%d pixels changed)" % (where, appeared))
            left_over = differing(after, idle, band)
            if left_over and left_over > 20:
                faults.append("something is still drawn %s after the button came up "
                              "(%d pixels differ from the idle canvas)"
                              % (where, left_over))

    seat = "%dx%d canvas at %gx" % (vis.width(), vis.height(), dpr)
    if reads:
        seat = "%s -- %s" % (seat, reads)
    return faults, origin, seat


def run():
    try:
        faults, origin, seat = perform()
    except BaseException as exc:                     # a fault, not a traceback
        faults, origin, seat = (["the move could not be performed: %r" % (exc,)], [], "")
    print(json.dumps(dict(faults=faults, origin=origin, seat=seat)), flush=True)
    app.quit()


keep = QTimer()
keep.setInterval(200)
keep.timeout.connect(sweep)
keep.start()
QTimer.singleShot(1500, run)
sys.exit(app.exec())
'''


def session_env() -> tuple[dict, str]:
    """Jan's live session if one answers, so the drag runs on the real platform
    plugin, the real fonts and the real palette. `offscreen` otherwise, said out
    loud: this suite has already shipped a tear-off that passed for months
    under `offscreen` and was broken on the session the whole time."""
    import os
    try:
        spec = importlib.util.spec_from_file_location(
            "shoot_readout", ROOT / "tools" / "shoot-readout.py")
        shoot = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(shoot)
        return shoot.hypr_env(), "Jan's Hyprland session"
    except BaseException:                # SystemExit when no instance answers
        return {**os.environ, "QT_QPA_PLATFORM": "offscreen"}, "offscreen (no session answered)"


def gesture() -> list[str]:
    """Drive press -> move -> move -> release in each app and check all three
    frames of it, once for a box being *sized* and once for one being *moved*."""
    import json
    import subprocess

    env, where = session_env()
    print(f"gesture: driving a real drag on {where}")
    faults = []
    for app, g in GESTURES.items():
        path = str(ROOT / "apps" / app / f"{app}.py")
        run = subprocess.run([sys.executable, "-c", GESTURE_PROBE, json.dumps([path, g])],
                             capture_output=True, text=True, env=env, timeout=240)
        tail = (run.stderr or "").strip().splitlines()
        if run.returncode != 0 or not run.stdout.strip():
            faults.append(f"{app}: the {g['gesture']} drag could not be performed "
                          f"({tail[-1] if tail else 'no output'})")
            continue
        got = json.loads(run.stdout.strip().splitlines()[-1])
        for f in got["faults"]:
            faults.append(f"{app}: {f} [{got['seat']}]")
        if not got["faults"]:
            print(f"  {app}: {g['gesture']} on a {got['seat']} -- "
                  f"{got['reads']}, both gone on release")

    for app, got in moved(env).items():
        for f in got.get("faults", []):
            faults.append(f"{app}: {f} [{got['seat']}]")
        if not got.get("faults"):
            print(f"  {app}: {MOVES[app]} on a {got['seat']}, both gone on release")
    return faults


_MOVED: dict = {}


def moved(env: dict) -> dict:
    """Run the move probe once per app, and remember it: `--gesture` and
    `--origin` read two different answers out of the same drag."""
    import json
    import subprocess

    if _MOVED:
        return _MOVED
    for app in APPS:
        path = str(ROOT / "apps" / app / f"{app}.py")
        run = subprocess.run([sys.executable, "-c", MOVE_PROBE, json.dumps([path, app])],
                             capture_output=True, text=True, env=env, timeout=240)
        tail = (run.stderr or "").strip().splitlines()
        if run.returncode != 0 or not run.stdout.strip():
            _MOVED[app] = dict(
                faults=[f"the move ({MOVES[app]}) could not be performed "
                        f"({tail[-1] if tail else 'no output'})"],
                origin=[], seat="")
            continue
        _MOVED[app] = json.loads(run.stdout.strip().splitlines()[-1])
    return _MOVED


def origin() -> list[str]:
    """Pin which point X / Y report. "Position" is ambiguous -- a box has four
    corners and a centre -- so the answer is asserted against the application's
    own model rather than left in a comment for someone to re-litigate."""
    env, where = session_env()
    print(f"origin: X / Y are the top-left of the box being moved, checked on {where}")
    faults = []
    for app, got in moved(env).items():
        for f in got.get("origin", []):
            faults.append(f"{app}: {f} [{got['seat']}]")
        # A move that could not be performed has no origin to report, and
        # --gesture is where that is said; here it would be a second voice on
        # the same fault. But a silent pass would be worse than either.
        if not got.get("origin") and not got.get("seat"):
            faults.append(f"{app}: the move could not be performed, so which point "
                          f"X / Y report was not checked -- see --gesture")
        elif not got.get("origin"):
            print(f"  {app}: {MOVES[app]} -- X / Y are its top-left, "
                  f"and no other corner of it")
    return faults


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true",
                    help="stamp KIT into every app with a canvas")
    ap.add_argument("--live", action="store_true",
                    help="also render a box offscreen and read the labels back")
    ap.add_argument("--gesture", action="store_true",
                    help="also drive a real drag in each app: press, move, move, release")
    ap.add_argument("--origin", action="store_true",
                    help="also pin which point X / Y report, in each app's own units")
    args = ap.parse_args()

    if args.write:
        return write()

    faults: list[str] = []
    for app in APPS:
        mine = stamped(app)
        if mine is None:
            faults.append(f"{app}: no sizing readout kit -- run tools/check-readout.py --write")
            continue
        if mine != KIT:
            faults.append(f"{app}: its sizing readout kit has drifted from "
                          f"tools/check-readout.py -- run --write")
        for fn, want in (("draw_sizing_readout", CALLS[app]),
                         ("draw_position_readout", MOVE_CALLS[app])):
            sites = call_sites(app, fn)
            if len(sites) != want:
                faults.append(f"{app}: {len(sites)} call site(s) for {fn}, "
                              f"expected {want}"
                              + (f" (at lines {', '.join(map(str, sites))})" if sites else
                                 " -- the kit is stamped in and nothing paints it"))

    if args.live:
        faults += live()
    if args.gesture:
        faults += gesture()
    if args.origin:
        faults += origin()

    if faults:
        print(f"{len(faults)} fault(s):", file=sys.stderr)
        for f in faults:
            print(f"  {f}", file=sys.stderr)
        print("\nThe readout is JAN-355 and JAN-409: while a box is being sized its"
              "\nvertical length sits on the right edge and its horizontal length on"
              "\nthe bottom; while it is only being moved those same two edges carry"
              "\nits position, Y on the right and X on the bottom, reporting the box's"
              "\ntop-left corner. Ruler units and a small font both times, and both"
              "\nlabels go when the drag does. DrawPlus X8 user guide p. 18 is the"
              "\nspecification.", file=sys.stderr)
        return 1

    total = sum(CALLS[a] + MOVE_CALLS[a] for a in APPS)
    print(f"readout: OK -- {len(APPS)} apps carry the same kit, "
          f"{total} gestures through it")
    return 0


def write() -> int:
    """Stamp KIT into every app, after its VERSION line or over the old copy."""
    for app in APPS:
        path = ROOT / "apps" / app / f"{app}.py"
        text = path.read_text(encoding="utf-8")
        new = f"{BEGIN}\n{KIT}{END}\n"
        if BEGIN in text and END in text:
            head, rest = text.split(BEGIN, 1)
            tail = rest.split(END, 1)[1].lstrip("\n")
            out = head + new + "\n" + tail
        else:
            lines = text.splitlines(keepends=True)
            at = next((i for i, ln in enumerate(lines) if ln.startswith("VERSION")), None)
            if at is None:
                print(f"{app}: no VERSION line to stamp the kit after", file=sys.stderr)
                return 1
            out = "".join(lines[:at + 1]) + "\n\n" + new + "".join(lines[at + 1:])
        if out != text:
            path.write_text(out, encoding="utf-8")
            print(f"{app}: kit written")
        else:
            print(f"{app}: kit already current")
    return 0


if __name__ == "__main__":
    sys.exit(main())
